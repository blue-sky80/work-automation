#!/usr/bin/env python3
"""Check Field Note pages in a headless Chromium: console errors, horizontal overflow,
language/hreflang wiring, and optional per-page assertions.

Usage (from repo root):
    python3 tests/en_pages_check.py                     # default: en static + ko home
    python3 tests/en_pages_check.py --pages /en/ /en/apps/
    python3 tests/en_pages_check.py --screenshots reports/en_home_m390.png
"""
from __future__ import annotations

import argparse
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
    "/workspace/.libs/usr/lib/x86_64-linux-gnu:"
    + os.environ.get("LD_LIBRARY_PATH", "")
)

from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PORT = 8765


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):  # silence request logs
        pass


def serve():
    handler = functools.partial(QuietHandler, directory=str(ROOT))
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", PORT), handler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd


def check(page, path: str, viewport: str) -> dict:
    page.goto(f"http://127.0.0.1:{PORT}{path}", wait_until="load")
    page.wait_for_timeout(700)
    res = page.evaluate(
        """() => ({
            w: document.documentElement.scrollWidth, iw: window.innerWidth,
            lang: document.documentElement.lang,
            hreflang: [...document.querySelectorAll('link[rel=alternate][hreflang]')].map(l => l.hreflang + '=' + l.getAttribute('href')),
            langSwitch: [...document.querySelectorAll('.langswitch a, .fn-langs a')].map(a => (a.getAttribute('href') || '') + '|' + a.textContent.trim()),
            title: document.title,
            hangul: (() => { const c = document.body.cloneNode(true); c.querySelectorAll('.langswitch, .fn-langs, [hreflang=ko]').forEach(e => e.remove()); return (c.innerText.match(/[\\uac00-\\ud7a3]/g) || []).length; })()
        })"""
    )
    res["path"] = path
    res["viewport"] = viewport
    res["overflow_px"] = max(0, res["w"] - res["iw"])
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", nargs="*", default=["/en/", "/en/apps/", "/en/about/", "/en/privacy/", "/", "/apps/"])
    ap.add_argument("--screenshots", nargs="*", default=[])
    args = ap.parse_args()

    httpd = serve()
    failures = []
    out = []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            for path in args.pages:
                for label, vp in (("m390", {"width": 390, "height": 844}), ("d1280", {"width": 1280, "height": 900})):
                    ctx = browser.new_context(viewport=vp, locale="en-US" if path.startswith("/en/") else "ko-KR")
                    page = ctx.new_page()
                    errs = []
                    page.on("pageerror", lambda e: errs.append("pageerror: " + str(e)))
                    page.on("console", lambda m: errs.append("console: " + m.text) if m.type == "error" else None)
                    r = check(page, path, label)
                    r["errors"] = errs
                    out.append(r)
                    if errs:
                        failures.append(f"{path} [{label}] console errors: {errs}")
                    if r["overflow_px"] > 0:
                        failures.append(f"{path} [{label}] horizontal overflow {r['overflow_px']}px")
                    if path.startswith("/en/") and r["lang"] != "en":
                        failures.append(f"{path} [{label}] lang={r['lang']}")
                    if path.startswith("/en/") and r["hangul"]:
                        failures.append(f"{path} [{label}] {r['hangul']} Korean characters left")
                    if len(r["hreflang"]) < 3:
                        failures.append(f"{path} [{label}] hreflang pairs missing: {r['hreflang']}")
                    if r["langSwitch"] and len(r["langSwitch"]) != 2:
                        failures.append(f"{path} [{label}] language switch has {len(r['langSwitch'])} links")
                    ctx.close()
            for shot in args.screenshots:
                name, _, spec = shot.partition("=")
                path, _, vw = spec.partition("@")
                vw = int(vw or 390)
                ctx = browser.new_context(viewport={"width": vw, "height": 900 if vw > 500 else 844})
                page = ctx.new_page()
                page.goto(f"http://127.0.0.1:{PORT}{path or '/en/'}", wait_until="load")
                page.wait_for_timeout(900)
                out_path = ROOT.parent / "reports" / name
                out_path.parent.mkdir(exist_ok=True)
                page.screenshot(path=str(out_path), full_page=False)
                print("screenshot", out_path)
                ctx.close()
            browser.close()
    finally:
        httpd.shutdown()

    for r in out:
        print(json.dumps({k: r[k] for k in ("path", "viewport", "overflow_px", "lang", "hangul", "title", "errors")}, ensure_ascii=False))
    print("\nFAILURES:" if failures else "\nALL PASS")
    for f in failures:
        print(" -", f)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
