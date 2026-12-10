#!/usr/bin/env python3
"""4개 허브(한국어 중국·일본 / 영어 중국·일본) 상단 메뉴가 같은 폼인지 검사한다.

같은 위치·같은 높이·같은 모양이어야 하고, 글자만 언어별로 달라야 한다.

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
    ("/apps/china/xian-shanghai/", "ko-cn", 4),
    ("/apps/japan/kagoshima/", "ko-jp", 1),
    ("/en/apps/china/xian-shanghai/", "en-cn", 2),
    ("/en/apps/japan/kagoshima/", "en-jp", 1),
]

PROPS = ("font-size", "font-weight", "padding-top", "padding-bottom", "padding-left", "padding-right",
         "border-top-width", "border-radius", "line-height", "background-color", "color")

MEASURE = """() => {
  const box = el => { if (!el) return null; const r = el.getBoundingClientRect();
    return {x: Math.round(r.x), y: Math.round(r.y + scrollY), w: Math.round(r.width), h: Math.round(r.height)}; };
  const top = document.querySelector('.fn-top');
  const rows = document.querySelectorAll('.fn-row');
  const cs = (el, props) => { if (!el) return null; const s = getComputedStyle(el); const o = {};
    props.forEach(p => o[p] = s.getPropertyValue(p)); return o; };
  const city = document.querySelector('.fn-cities .on') || document.querySelector('.fn-cities [aria-pressed="true"]');
  return {
    header: box(top),
    row1: box(rows[0]), row2: box(rows[1]),
    brand: box(document.querySelector('.fn-brand')),
    langs: box(document.querySelector('.fn-langs')),
    countries: box(document.querySelector('.fn-countries')),
    sep: box(document.querySelector('.fn-sep')),
    cities: box(document.querySelector('.fn-cities')),
    styleCountryOn: cs(document.querySelector('.fn-country.on'), %s),
    styleCountryOff: cs(document.querySelector('.fn-country:not(.on)'), %s),
    styleCityOn: cs(city, %s),
    styleLangOn: cs(document.querySelector('.fn-langs a.on') || document.querySelector('.fn-langs a'), %s),
    styleLangOff: cs(document.querySelector('.fn-langs a:not(.on)'), %s),
    labels: Array.from(document.querySelectorAll('.fn-country,.fn-cities>*,.fn-langs a'))
        .map(e => e.textContent.trim()),
    overflow: document.documentElement.scrollWidth - innerWidth,
    errors: window.__errs || []
  };
}""" % ((json.dumps(PROPS),) * 5)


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
    if True:
        with sync_playwright() as p:
            b = p.chromium.launch()
            for path, name, _ in PAGES:
                ctx = b.new_context(viewport={"width": width, "height": 900})
                page = ctx.new_page()
                errs: list[str] = []
                page.on("pageerror", lambda e: errs.append(str(e)))
                page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
                page.goto(f"http://127.0.0.1:{PORT}{path}", wait_until="load")
                page.wait_for_timeout(600)
                page.evaluate("errs => window.__errs = errs", errs)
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
        ref_name = "ko-cn"
        ref = data[ref_name]
        # 1) 헤더·줄 높이와 세로 위치가 4개 화면 모두 동일
        for name, d in data.items():
            for part in ("header", "row1", "row2"):
                if d[part] != ref[part]:
                    fails.append(f"{width} {name} {part} {d[part]} != {ref[part]}")
            if d["overflow"] != 0:
                fails.append(f"{width} {name} 가로 넘침 {d['overflow']}px")
            if d["errors"]:
                fails.append(f"{width} {name} 콘솔 에러 {d['errors'][:2]}")
        # 2) 좌우 정렬(브랜드 왼쪽 · 언어 알약 오른쪽 · 나라 왼쪽 · 도시 오른쪽)
        for name, d in data.items():
            for part, edge in (("brand", "x"), ("langs", "right"), ("countries", "x"), ("cities", "right")):
                got = d[part]["x"] if edge == "x" else d[part]["x"] + d[part]["w"]
                want = ref[part]["x"] if edge == "x" else ref[part]["x"] + ref[part]["w"]
                if got != want:
                    fails.append(f"{width} {name} {part} {edge}={got} != {want}")
            for part in ("countries", "sep", "cities", "langs"):
                if d[part]["y"] != ref[part]["y"] or d[part]["h"] != ref[part]["h"]:
                    fails.append(f"{width} {name} {part} y/h {d[part]['y']}/{d[part]['h']} != {ref[part]['y']}/{ref[part]['h']}")
        # 3) 버튼 모양(글꼴 크기·여백·테두리·색)이 4개 화면 모두 동일
        for name, d in data.items():
            for key in ("styleCountryOn", "styleCountryOff", "styleCityOn", "styleLangOn", "styleLangOff"):
                if d[key] != ref[key]:
                    diff = {k: (d[key][k], ref[key][k]) for k in d[key] if d[key][k] != ref[key][k]}
                    fails.append(f"{width} {name} {key} 다름 {diff}")
        # 4) 줄 구성: 나라 2개 + 도시(중국 2 / 일본 1) + 언어 2개
        for path, name, ncity in PAGES:
            d = data[name]
            labels = d["labels"]
            if len(labels) != 2 + ncity + 2:
                fails.append(f"{width} {name} 칩 개수 {len(labels)} != {2 + ncity + 2} ({labels})")
        print(f"[{width}px] 검사 완료 — 헤더 높이 {ref['header']['h']}px (1행 {ref['row1']['h']} + 2행 {ref['row2']['h']})")

    # 5) 나라·도시 전환이 실제로 동작하는지 (중국 허브 2개)
    if not any("칩 개수" in f for f in fails):
        with sync_playwright() as p:
            b = p.chromium.launch()
            for path, name, ncity in PAGES[:1] + PAGES[2:3]:
                ctx = b.new_context(viewport={"width": 390, "height": 900})
                page = ctx.new_page()
                page.goto(f"http://127.0.0.1:{PORT}{path}", wait_until="load")
                page.wait_for_timeout(600)
                btns = page.locator("#rgSwitch button")
                if btns.count() != ncity:
                    fails.append(f"{name} 도시 버튼 {btns.count()}개")
                else:
                    btns.nth(1).click()
                    page.wait_for_timeout(700)
                    pressed = btns.nth(1).get_attribute("aria-pressed")
                    on = btns.nth(1).evaluate("e => e.classList.contains('on')")
                    if not (pressed == "true" or on):
                        fails.append(f"{name} 상하이 전환 실패 aria-pressed={pressed} on={on}")
                    body = page.evaluate("() => document.body.className")
                    if "rg-sh" not in body and "sh" not in page.evaluate("() => location.search"):
                        fails.append(f"{name} 상하이 전환 흔적 없음")
                ctx.close()
            b.close()

    if fails:
        print("FAILURES")
        for f in fails:
            print(" -", f)
        return 1
    print("==== 4개 허브 상단 메뉴 동일 · 전환 동작 확인 ====")
    return 0


def test_topbar_unified():
    assert main() == 0


if __name__ == "__main__":
    sys.exit(main())
