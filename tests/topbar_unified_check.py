#!/usr/bin/env python3
"""4개 허브(한국어 중국·일본 / 영어 중국·일본)의 상단 3단이 같은 폼인지 검사한다.

1단 브랜드·언어 / 2단 6탭 / 3단 국가·지역이 네 화면에서 같은 위치·높이·모양이어야
하고, 글자만 언어별로 달라야 한다.

    python3 tests/topbar_unified_check.py            # 검사만
    python3 -m pytest tests/topbar_unified_check.py  # pytest로도 실행
"""
from __future__ import annotations

import functools
import http.server
import json
import os
import socketserver
import sys
import threading
from pathlib import Path

os.environ["LD_LIBRARY_PATH"] = (
    "/workspace/.cache/chromium-sysroot/usr/lib/x86_64-linux-gnu:"
    "/workspace/.libs/usr/lib/x86_64-linux-gnu:" + os.environ.get("LD_LIBRARY_PATH", "")
)
from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PORT = 8795

PAGES = [
    ("/apps/global/", "ko-cn", 17),
    ("/apps/global/?c=jp", "ko-jp", 1),
    ("/en/apps/global/", "en-cn", 17),
    ("/en/apps/global/?c=jp", "en-jp", 1),
]

PROPS = ("font-size", "font-weight", "padding-top", "padding-bottom", "padding-left", "padding-right",
         "border-top-width", "border-radius", "line-height", "background-color", "color")

MEASURE = """() => {
  const box = el => { if (!el) return null; const r = el.getBoundingClientRect();
    return {x: Math.round(r.x), y: Math.round(r.y + scrollY), w: Math.round(r.width), h: Math.round(r.height)}; };
  const cs = (el, props) => { if (!el) return null; const s = getComputedStyle(el); const o = {};
    props.forEach(p => o[p] = s.getPropertyValue(p)); return o; };
  return {
    top: box(document.querySelector('.fn-top')),
    tabs: box(document.querySelector('.tabbar')),
    region: box(document.querySelector('.regionbar')),
    brand: box(document.querySelector('.fn-brand')),
    langs: box(document.querySelector('.fn-langs')),
    countries: box(document.querySelector('.fn-countries')),
    cities: box(document.querySelector('.fn-cities')),
    tabOn: cs(document.querySelector('.tab[aria-selected="true"]'), %s),
    tabOff: cs(document.querySelector('.tab:not([aria-selected="true"])'), %s),
    countryOn: cs(document.querySelector('.fn-country.on'), %s),
    cityOn: cs(document.querySelector('#rgSwitch button[aria-pressed="true"]'), %s),
    labels: Array.from(document.querySelectorAll('.fn-country,.fn-cities>*,.fn-langs a'))
        .map(e => e.textContent.replace(/\\s+/g, ' ').trim()),
    tabLabels: Array.from(document.querySelectorAll('.tab')).map(e => e.textContent.replace(/\\s+/g, ' ').trim()),
    overflow: document.documentElement.scrollWidth - innerWidth,
    errors: window.__errs || []
  };
}""" % ((json.dumps(PROPS),) * 4)


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def serve() -> socketserver.ThreadingTCPServer:
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", PORT), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def collect(width: int) -> dict:
    out = {}
    with sync_playwright() as p:
        b = p.chromium.launch()
        for path, name, _ in PAGES:
            ctx = b.new_context(viewport={"width": width, "height": 900})
            page = ctx.new_page()
            errs: list[str] = []
            page.on("pageerror", lambda e: errs.append(str(e)))
            page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
            page.goto(f"http://127.0.0.1:{PORT}{path}", wait_until="load")
            page.wait_for_timeout(700)
            data = page.evaluate(MEASURE)
            data["errors"] = errs
            out[name] = data
            ctx.close()
        b.close()
    return out


def main() -> int:
    httpd = serve()
    try:
        return _main()
    finally:
        httpd.shutdown()
        httpd.server_close()


def _main() -> int:
    fails: list[str] = []
    for width in (390, 1280):
        data = collect(width)
        ref = data["ko-cn"]
        for name, d in data.items():
            for part in ("top", "tabs", "region"):
                if d[part] != ref[part]:
                    fails.append(f"{width} {name} {part} {d[part]} != {ref[part]}")
            if d["overflow"] != 0:
                fails.append(f"{width} {name} 가로 넘침 {d['overflow']}px")
            if d["errors"]:
                fails.append(f"{width} {name} 콘솔 에러 {d['errors'][:2]}")
            for key in ("tabOn", "tabOff", "countryOn", "cityOn"):
                if d[key] != ref[key]:
                    diff = {k: (d[key][k], ref[key][k]) for k in d[key] if d[key][k] != ref[key][k]}
                    fails.append(f"{width} {name} {key} 다름 {diff}")
            if len(d["tabLabels"]) != 6:
                fails.append(f"{width} {name} 탭 {len(d['tabLabels'])}개")
        for path, name, ncity in PAGES:
            d = data[name]
            if len(d["labels"]) != 3 + ncity + 2:   # v2.21.0: 언어 2 + 국가 3(중·일·한) + 도시 + 도구 2
                fails.append(f"{width} {name} 칩 개수 {len(d['labels'])} != {3 + ncity + 2} ({d['labels']})")
        # 1단·2단·3단의 세로 순서
        if not (ref["top"]["y"] < ref["tabs"]["y"] < ref["region"]["y"]):
            fails.append(f"{width} 상단 3단 순서 어긋남 {ref['top']['y']}/{ref['tabs']['y']}/{ref['region']['y']}")
        print(f"[{width}px] 상단 1단 {ref['top']['h']}px + 2단 {ref['tabs']['h']}px + 3단 {ref['region']['h']}px")

    if fails:
        print("FAILURES")
        for f in fails:
            print(" -", f)
        return 1
    print("==== 4개 허브 상단 3단 동일 ====")
    return 0


def test_topbar_unified() -> None:
    assert main() == 0


if __name__ == "__main__":
    sys.exit(main())
