#!/usr/bin/env python3
"""가이드 개별 페이지 브라우저 점검 — 390px/1280px 넘침 0, 이미지 로딩, 콘솔 에러 0.

    python3 tests/guide_visual_check.py            # 표본 8페이지
    python3 tests/guide_visual_check.py --all      # 전체 172페이지
"""
from __future__ import annotations

import argparse
import functools
import http.server
import socketserver
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
PORT = 8791

SAMPLES = [
    "/apps/china/xian-shanghai/guides/g-bmy/",
    "/apps/china/xian-shanghai/guides/g-qd-oldtown/",
    "/apps/china/xian-shanghai/guides/g-yt-penglai/",
    "/apps/china/xian-shanghai/guides/sh-g-bund/",
    "/apps/japan/kagoshima/guides/g-sakura/",
    "/apps/japan/kagoshima/guides/g-ibusuki/",
    "/en/apps/china/xian-shanghai/guides/g-wall/",
    "/en/apps/japan/kagoshima/guides/g-shiden/",
]

FAILS: list[str] = []
COUNT = 0


def ck(name: str, cond: bool, detail: str = "") -> None:
    global COUNT
    COUNT += 1
    if not cond:
        FAILS.append(f"{name} | {detail}")
        print("FAIL", name, detail)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true")
    args = ap.parse_args()
    routes = SAMPLES
    if args.all:
        routes = sorted(
            "/" + p.relative_to(ROOT).parent.as_posix() + "/"
            for p in list(ROOT.glob("apps/*/*/guides/*/index.html")) + list(ROOT.glob("en/apps/*/*/guides/*/index.html"))
        )

    socketserver.TCPServer.allow_reuse_address = True
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT))
    srv = socketserver.ThreadingTCPServer(("127.0.0.1", PORT), handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            for route in routes:
                for label, width, height in [("m390", 390, 844), ("d1280", 1280, 900)]:
                    page = browser.new_page(viewport={"width": width, "height": height})
                    errors: list[str] = []
                    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
                    page.on("pageerror", lambda e: errors.append(str(e)))
                    page.goto(f"http://127.0.0.1:{PORT}{route}", wait_until="load")
                    page.wait_for_timeout(350)
                    overflow = page.evaluate(
                        "() => Math.max(0, document.documentElement.scrollWidth - window.innerWidth)"
                    )
                    imgs = page.evaluate(
                        "() => Array.from(document.images).map(i => ({src: i.currentSrc || i.src, w: i.naturalWidth}))"
                    )
                    broken = [i["src"] for i in imgs if i["w"] == 0]
                    lead = page.evaluate(
                        "() => { const i = document.querySelector('.lead-fig img'); return i ? i.naturalWidth : 0; }"
                    )
                    ck(f"{route} {label} overflow", overflow <= 0, f"{overflow}px")
                    ck(f"{route} {label} images", not broken, str(broken[:2]))
                    ck(f"{route} {label} lead image", lead > 0, str(lead))
                    ck(f"{route} {label} console", not errors, str(errors[:2]))
                    page.close()
            browser.close()
    finally:
        srv.shutdown()

    print(f"\n==== 가이드 페이지 시각 점검 {COUNT}건, 실패 {len(FAILS)} ====")
    for f in FAILS:
        print(" -", f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
