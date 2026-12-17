#!/usr/bin/env python3
"""Functional check of the English hubs: tabs, search, four view modes, ratings,
planner, map pins, checklist, guides and deep links.

    python3 tests/en_hub_check.py /en/apps/japan/kagoshima/ --places 92 --guides 13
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
PORT = 8766


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def run(base: str, path: str, places: int, guides: int, screenshots: list[str], term: str = "temple") -> list[str]:
    fails: list[str] = []
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", PORT), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{PORT}{path}"
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            ctx = b.new_context(viewport={"width": 390, "height": 844}, locale="en-US")
            page = ctx.new_page()
            errs: list[str] = []
            page.on("pageerror", lambda e: errs.append(str(e)))
            page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
            page.goto(url, wait_until="load")
            page.wait_for_timeout(700)
            page.click("#tab-4")
            page.wait_for_timeout(300)

            cards = page.locator("#spotList .spot").count()
            if cards != places:
                fails.append(f"places rendered {cards} != {places}")

            # five view modes (the four groups + name order); each group stays folded
            for v in ("cat", "area", "grade", "rate", "name"):
                page.click(f'[data-view="{v}"]')
                page.wait_for_timeout(120)
                if page.locator("#spotList .spot").count() != places:
                    fails.append(f"view {v} lost cards")

            # category filter + search
            page.click('[data-view="cat"]')      # the list opens on its header
            page.wait_for_timeout(150)
            # the place list is folded by category: a count badge and a caret on each group
            acc = page.evaluate("""() => {
                const gs = [...document.querySelectorAll('#spotList details.spot-group')];
                return {n: gs.length, open: gs.filter(g => g.open).length,
                        sum: gs.reduce((a, g) => a + g.querySelectorAll('.spot').length, 0),
                        badge: gs.every(g => (g.querySelector('.grouplabel .badge') || {}).textContent),
                        caret: gs.every(g => !!g.querySelector('.grouplabel .caret'))};
            }""")
            if acc["n"] < 3 or acc["open"] or acc["sum"] != places or not acc["badge"] or not acc["caret"]:
                fails.append(f"category accordion {acc}")
            page.locator("#spotList details.spot-group > summary").first.click()
            page.wait_for_timeout(200)
            if page.evaluate("() => document.querySelectorAll('#spotList details.spot-group[open]').length") != 1:
                fails.append("one tap on a group does not open exactly that group")
            if not page.locator("#spotList details.spot-group[open] .spot").first.is_visible():
                fails.append("the opened group shows no place card")
            page.locator("#spotList details.spot-group > summary").first.click()
            page.wait_for_timeout(150)
            page.locator(".blist[data-list=cat] [data-cat]").nth(1).click()
            page.wait_for_timeout(120)
            n_city = page.locator("#spotList .spot").count()
            if n_city == 0 or n_city == places:
                fails.append(f"category filter returned {n_city}")
            page.click('.blist[data-list=cat] [data-cat="all"]')
            page.click("#fabSearch")
            page.fill("#search", term)
            page.wait_for_timeout(200)
            n_s = page.locator("#spotList .spot").count()
            if n_s == 0:
                fails.append(f"search {term!r} returned nothing")
            page.click("#searchClear")
            page.wait_for_timeout(150)
            page.click("#qClose")
            if page.locator("#spotList .spot").count() != places:
                fails.append("search clear did not restore")

            # detail modal — the list folds by group, so open them all before tapping a card
            page.click("#grpBtns [data-grp=open]")
            page.wait_for_timeout(250)
            page.locator("#spotList .spot [data-open]").first.click()
            page.wait_for_timeout(250)
            dlg_open = page.evaluate("!!document.querySelector('#placeDlg') && document.querySelector('#placeDlg').open")
            if not dlg_open:
                fails.append("detail dialog did not open")
            body = page.locator("#placeDlgBody").inner_text()
            if len(body) < 60:
                fails.append("detail dialog too short")
            page.locator("#placeDlgFoot [data-sel]").first.click()
            page.wait_for_timeout(150)
            page.locator("#placeDlg .dlg-x").first.click()
            page.wait_for_timeout(150)

            # add two more to route, check map
            page.locator("#spotList .spot [data-sel]").nth(1).click()
            page.locator("#spotList .spot [data-sel]").nth(2).click()
            page.wait_for_timeout(200)
            page.click("#tab-6")
            page.wait_for_timeout(400)
            pins = page.locator("#mpStage .pin").count()
            numbered = page.locator("#mpStage .pin:not(.unnumbered)").count()
            if pins < places:
                fails.append(f"map pins {pins} < places {places}")
            if numbered != 3:
                fails.append(f"numbered pins {numbered} != 3")
            legs = page.locator("#mpLegs .row").count()
            if legs < 2:
                fails.append(f"legs rendered {legs}")

            # planner
            page.click("#tab-5")
            page.wait_for_timeout(300)
            courses = page.locator("#courseList [data-course]").count()
            if courses == 0:
                fails.append("no courses in planner")
            else:
                page.locator("#courseList [data-course]").first.click()
                page.wait_for_timeout(300)
                if page.locator("#planOut .day").count() == 0:
                    fails.append("preset produced no days")

            # checklist
            page.click("#tab-2")
            page.wait_for_timeout(200)
            boxes = page.locator("#ckList input[type=checkbox]").count()
            if boxes == 0:
                fails.append("no checklist items")
            else:
                page.locator("#ckList input[type=checkbox]").first.check()
                page.wait_for_timeout(150)
                pct = page.locator("#ckPct").inner_text()
                if pct in ("0%", ""):
                    fails.append("checklist progress did not move")

            # guides
            page.click("#tab-3")
            page.wait_for_timeout(200)
            gcount = page.locator("#guideList details.guide").count()
            if gcount != guides:
                fails.append(f"guides {gcount} != {guides}")
            if page.locator("#faqList details.faq").count() == 0:
                fails.append("no FAQ entries")

            # deep link + language + SOS + feedback
            # deep link: an old ?t=2 link (before the 2026-12-13 menu change) still opens places
            page.goto(url + ("&" if "?" in url else "?") + "t=2", wait_until="load")
            page.wait_for_timeout(400)
            if not page.evaluate("document.querySelector('#panel-4').classList.contains('on')"):
                fails.append("old deep link ?t=2 did not open places")
            page.goto(url + ("&" if "?" in url else "?") + "t=4&v=2", wait_until="load")
            page.wait_for_timeout(400)
            if not page.evaluate("document.querySelector('#panel-4').classList.contains('on')"):
                fails.append("deep link ?t=4&v=2 did not open places")
            page.click("#tab-3")
            page.wait_for_timeout(200)
            page.click("#sosOpen")
            page.wait_for_timeout(200)
            if page.locator("#sosBody .emg").count() == 0:
                fails.append("SOS card empty")
            page.locator("#sosDlg .dlg-x").first.click()
            page.click("[data-fb-open]")
            page.wait_for_timeout(150)
            if not page.evaluate("document.querySelector('#fbDlg').open"):
                fails.append("feedback dialog did not open")

            for shot in screenshots:
                name, _, spec = shot.partition("=")
                pth, _, vw = spec.partition("@")
                vw = int(vw or 390)
                c2 = b.new_context(viewport={"width": vw, "height": 900 if vw > 500 else 844}, locale="en-US")
                pg = c2.new_page()
                pg.goto(f"http://127.0.0.1:{PORT}{pth or path}", wait_until="load")
                pg.wait_for_timeout(800)
                outp = ROOT.parent / "reports" / name
                outp.parent.mkdir(exist_ok=True)
                pg.screenshot(path=str(outp))
                print("screenshot", outp)
                c2.close()

            if errs:
                fails.append(f"console errors: {errs}")
            b.close()
    finally:
        httpd.shutdown()
    return fails


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--places", type=int, required=True)
    ap.add_argument("--guides", type=int, required=True)
    ap.add_argument("--screenshots", nargs="*", default=[])
    ap.add_argument("--term", default="temple")
    a = ap.parse_args()
    fails = run("", a.path, a.places, a.guides, a.screenshots, a.term)
    if fails:
        print("FAILURES")
        for f in fails:
            print(" -", f)
        return 1
    print("ALL PASS", a.path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
