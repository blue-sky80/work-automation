#!/usr/bin/env python3
"""통합 미니앱 페이지(자가 포함)가 네트워크 없이 두 나라 모두 뜨는지 확인한다.

앱 안에서는 바깥 요청이 모두 막히므로, http://127.0.0.1 밖으로 나가는 요청을
전부 끊고 7탭·지도(정적/도식)·매뉴얼·달력이 중국·일본 양쪽에서 그대로 도는지 본다.
(2026-12-11에 옛 일본 전용 미니앱을 통합본으로 합쳐, 이제 페이지는 하나다.)
"""
from __future__ import annotations

import functools, http.server, os, socketserver, sys, threading
from pathlib import Path

os.environ["LD_LIBRARY_PATH"] = (
    "/workspace/.cache/chromium-sysroot/usr/lib/x86_64-linux-gnu:"
    "/workspace/.libs/usr/lib/x86_64-linux-gnu:" + os.environ.get("LD_LIBRARY_PATH", "")
)
from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = Path("/workspace")
PORT = 8799
PAGE = "mini-apps/global-hub/index.html"


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def main() -> int:
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", PORT), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    fails = []
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            for name in ("cn", "jp"):
                ctx = b.new_context(viewport={"width": 390, "height": 844})
                page = ctx.new_page()
                errs = []
                page.on("pageerror", lambda e: errs.append(str(e)))
                page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
                blocked = []

                def route(r):
                    if "127.0.0.1" in r.request.url:
                        r.continue_()
                    else:
                        blocked.append(r.request.url)
                        r.abort()

                page.route("**/*", route)
                page.goto(f"http://127.0.0.1:{PORT}/{PAGE}", wait_until="load")
                page.wait_for_timeout(900)
                if name == "jp":
                    page.click('.fn-country[data-country="jp"]')
                    page.wait_for_timeout(700)
                d = page.evaluate("""() => ({
                    tabs: document.querySelectorAll('.tab').length,
                    spots: document.querySelectorAll('.spot').length,
                    overflow: document.documentElement.scrollWidth - innerWidth,
                    offline: (window.HUB_BOOT || {}).offline === true
                })""")
                want_spots = 81 if name == "jp" else 80
                if d["tabs"] != 7 or d["spots"] < want_spots:
                    fails.append(f"{name} 렌더 {d}")
                if d["overflow"] != 0:
                    fails.append(f"{name} 가로 넘침 {d['overflow']}")
                if not d["offline"]:
                    fails.append(f"{name} offline 플래그 없음")
                if errs:
                    fails.append(f"{name} 콘솔 에러 {errs[:3]}")
                # 02 매뉴얼
                page.click("#tab-2")
                page.wait_for_timeout(300)
                if page.locator("#manualCard .mitem").count() < 5:
                    fails.append(f"{name} 매뉴얼 없음")
                # 06 지도 — 정적 그림/도식이 그려지는지
                page.click("#tab-6")
                page.wait_for_timeout(600)
                mp = page.evaluate("""() => {
                    const im = document.querySelector('#mpStage img');
                    return { pins: document.querySelectorAll('#mpStage .pin').length,
                             imgs: document.querySelectorAll('#mpStage img').length,
                             loaded: im ? im.naturalWidth : 0,
                             src: im ? im.getAttribute('src') : null };
                }""")
                if mp["pins"] < 1:
                    fails.append(f"{name} 지도 핀 없음 {mp}")
                if not mp["loaded"]:
                    fails.append(f"{name} 정적 지도 그림이 뜨지 않음 {mp}")
                # 05 달력
                page.click("#tab-5")
                page.wait_for_timeout(400)
                page.fill("#depDate", "2027-03-01")
                page.fill("#retDate", "2027-03-04")
                page.wait_for_timeout(400)
                days = page.evaluate("() => document.querySelector('#dayCount').textContent")
                if not days.startswith("4"):
                    fails.append(f"{name} 미니앱 달력 4일 → {days}")
                print(f"{name}: blocked 외부 요청 {len(set(blocked))}개 {sorted(set(blocked))[:3]}")
                ctx.close()
            b.close()
    finally:
        httpd.shutdown()
        httpd.server_close()
    if fails:
        print("FAILURES")
        for f in fails:
            print(" -", f)
        return 1
    print("==== 통합 미니앱(중국·일본) 오프라인 동작 확인 ====")
    return 0


if __name__ == "__main__":
    sys.exit(main())
