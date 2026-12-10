#!/usr/bin/env python3
"""중국 허브 — 4개 도시(시안·상하이·칭다오·옌타이) 전환·새로고침·딥링크 회귀 검증.

qd/yt로 저장된 상태에서 새로고침해도 스크립트가 멈추지 않고(콘솔/페이지 에러 0)
본문이 다시 렌더링되며, 이어서 다른 도시로 전환되는지 확인한다.

    python3 tests/xian_city_switch_check.py
"""
import os

os.environ["LD_LIBRARY_PATH"] = (
    "/workspace/.cache/chromium-sysroot/usr/lib/x86_64-linux-gnu:"
    "/workspace/.libs/usr/lib/x86_64-linux-gnu:"
    + os.environ.get("LD_LIBRARY_PATH", "")
)
import functools
import http.server
import socketserver
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = Path("/workspace/repo")
PORT = 8777
BASE = f"http://127.0.0.1:{PORT}/apps/china/xian-shanghai/"

CITIES = [("xian", "시안"), ("sh", "상하이"), ("qd", "칭다오"), ("yt", "옌타이")]

checks = []


def ck(name, ok, detail=""):
    checks.append((bool(ok), name, detail))
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else " | " + str(detail)))


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def body_ready(page):
    """현재 지역의 본문이 실제로 그려졌는지."""
    return page.evaluate(
        """() => {
          const vis = [...document.querySelectorAll('.panel')].filter(p => p.offsetParent !== null);
          return {html: document.documentElement.innerHTML.length,
                  tk: document.querySelectorAll('.tkg').length,
                  shHost: (document.querySelector('#shHost1') || {}).innerHTML?.length || 0,
                  xianHost: (document.querySelector('#xianTickets') || {}).innerHTML?.length || 0,
                  panels: vis.length,
                  title: document.title};
        }"""
    )


def run() -> None:
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", PORT), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, locale="ko-KR")
            page = ctx.new_page()
            errs = []
            page.on("pageerror", lambda e: errs.append("pageerror: " + str(e)))
            page.on("console", lambda m: errs.append("console: " + m.text) if m.type == "error" else None)

            # ---------- ① 도시 선택 → 새로고침 → 재전환 ----------
            for key, name in CITIES:
                errs.clear()
                page.goto(BASE, wait_until="load")
                page.wait_for_timeout(500)
                page.click(f'#rgSwitch [data-rg="{key}"]')
                page.wait_for_timeout(700)
                ck(f"{name} 선택 → 제목", name in page.title(), page.title())
                page.reload(wait_until="load")
                page.wait_for_timeout(900)
                d = body_ready(page)
                ck(f"{name} 새로고침 페이지 에러 0", len(errs) == 0, errs[:3])
                ck(f"{name} 새로고침 본문 렌더", d["tk"] > 0 and d["html"] > 20000, d)
                ck(f"{name} 새로고침 지역 유지", name in d["title"], d["title"])
                if key == "xian":
                    ck(f"{name} 시안 티켓 DOM", d["xianHost"] > 1000, d["xianHost"])
                else:
                    ck(f"{name} 지역 본문 DOM", d["shHost"] > 1000, d["shHost"])
                # 이어서 다른 도시로 전환
                other_key, other_name = [c for c in CITIES if c[0] != key][0]
                page.click(f'#rgSwitch [data-rg="{other_key}"]')
                page.wait_for_timeout(800)
                d2 = body_ready(page)
                ck(f"{name} → {other_name} 전환", other_name in d2["title"] and d2["tk"] > 0, d2["title"])
                ck(f"{name} → {other_name} 에러 0", len(errs) == 0, errs[:3])

            # ---------- ② 딥링크 ?r=qd / ?r=yt ----------
            for key, name in [("qd", "칭다오"), ("yt", "옌타이")]:
                errs.clear()
                page.goto(BASE + f"?r={key}", wait_until="load")
                page.wait_for_timeout(1100)
                d = body_ready(page)
                ck(f"?r={key} 페이지 에러 0", len(errs) == 0, errs[:3])
                ck(f"?r={key} 지역 제목", name in d["title"], d["title"])
                ck(f"?r={key} 본문 렌더", d["shHost"] > 1000 and d["tk"] > 0, d)
                page.click('#rgSwitch [data-rg="sh"]')
                page.wait_for_timeout(800)
                ck(f"?r={key} → 상하이 전환", "상하이" in page.title(), page.title())

            b.close()
    finally:
        httpd.shutdown()

    bad = [c for c in checks if not c[0]]
    print(f"\n==== SUMMARY: {len(checks)} checks, {len(bad)} failed ====")
    for c in bad:
        print("FAILED:", c[1], c[2])
    raise SystemExit(1 if bad else 0)


if __name__ == "__main__":
    run()
