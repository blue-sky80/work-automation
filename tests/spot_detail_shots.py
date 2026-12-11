#!/usr/bin/env python3
"""모바일(390px) 스크린샷 — ① 병마용 상세창의 ‘함께 가면 좋은 추천 코스’ + 바로 담기
② 대안탑 상세창에서 <b> 태그가 글자로 보이지 않는 모습.

    python3 tests/spot_detail_shots.py
"""
import functools
import http.server
import os
import socketserver
import threading
from pathlib import Path

os.environ["LD_LIBRARY_PATH"] = (
    "/workspace/.cache/chromium-sysroot/usr/lib/x86_64-linux-gnu:"
    "/workspace/.libs/usr/lib/x86_64-linux-gnu:" + os.environ.get("LD_LIBRARY_PATH", "")
)
from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent / "reports"
PORT = 8831


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def main() -> int:
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", PORT), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": 390, "height": 844}, locale="ko-KR",
                            device_scale_factor=2, is_mobile=True, has_touch=True)
        page = ctx.new_page()
        page.goto(f"http://127.0.0.1:{PORT}/apps/china/xian-shanghai/", wait_until="load")
        page.wait_for_timeout(700)
        page.click("#tab-2")
        page.wait_for_timeout(300)

        # ① 병마용 — 추천 코스 섹션까지 스크롤
        page.evaluate("() => document.querySelector('#spotList [data-open=\"bmy\"]').click()")
        page.wait_for_timeout(350)
        page.evaluate("() => { const b = document.querySelector('#placeDlgBody'); b.scrollTop = b.scrollHeight; }")
        page.wait_for_timeout(250)
        page.screenshot(path=str(OUT / "spot_detail_recommend_m390.png"))
        print("shot:", OUT / "spot_detail_recommend_m390.png")

        # ② 대안탑 — 설명(desc) 부분에서 <b> 노출 확인
        page.evaluate("() => document.querySelector('#placeDlg [data-close]').click()")
        page.wait_for_timeout(200)
        page.evaluate("() => document.querySelector('#spotList [data-open=\"pagoda\"]').click()")
        page.wait_for_timeout(350)
        txt = page.inner_text("#placeDlgBody")
        page.evaluate("() => { const d = document.querySelector('#placeDlg'); d.scrollTop = 0;"
                      " const b = document.querySelector('#placeDlgBody'); b.scrollTop = 0; }")
        page.wait_for_timeout(250)
        page.screenshot(path=str(OUT / "spot_pagoda_clean_m390.png"))
        print("shot:", OUT / "spot_pagoda_clean_m390.png")
        bad = [t for t in txt.split("\n") if "<b" in t or "</" in t or "<br" in t]
        print("태그 노출:", bad or "없음")
        b.close()
    httpd.shutdown()
    return 0 if not bad else 1


if __name__ == "__main__":
    raise SystemExit(main())
