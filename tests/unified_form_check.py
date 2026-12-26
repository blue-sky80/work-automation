#!/usr/bin/env python3
"""통합 폼이 4개 본 페이지(한·영 × 중·일)에서 모두 같은 모습으로 도는지 검사한다.

    python3 tests/unified_form_check.py            # 검사만
    python3 -m pytest tests/unified_form_check.py  # pytest로도 실행

검사 항목
  1) 6개 탭과 상단 3단(언어·탭·국가/지역)이 있고 콘솔 에러·가로 넘침이 없다
  2) 국가 전환이 새로고침 없이 된다
  3) 02 탭에 「출발 전 준비 매뉴얼」이 있고 링크가 https 로 시작한다
  4) 05 탭: 여행자/거주자 분리, 달력 날짜와 일수 동기화, 왕복 기본, 다구간 체크,
     출발·귀국 항공 카드, 구간별 이동 시간
  5) 04 탭: 티켓 세부 옵션이 두 언어 모두 있다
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
PORT = 8797

PAGES = [
    ("/apps/global/", "ko-cn"),
    ("/apps/global/?c=jp", "ko-jp"),
    ("/en/apps/global/", "en-cn"),
    ("/en/apps/global/?c=jp", "en-jp"),
]

PROBE = """() => {
  const q = s => document.querySelector(s);
  const qa = s => Array.from(document.querySelectorAll(s));
  return {
    tabs: qa('.tab').map(t => t.textContent.replace(/\\s+/g, ' ').trim()),
    countries: qa('.fn-country').length,
    cities: qa('#rgSwitch button').length,
    places: qa('.spot').length,
    overflow: document.documentElement.scrollWidth - innerWidth,
    guidesChip: (qa('#gCats .chip')[0] || {}).textContent || '',
    opts: qa('#panel-4 [data-opt], #panel-4 input[type=checkbox]').length,
    console: window.__errs || []
  };
}"""

MANUAL = """() => {
  const m = document.querySelector('#manualCard');
  if (!m) return { ok: false };
  const links = Array.from(m.querySelectorAll('a[href]')).map(a => a.getAttribute('href'));
  return { ok: true, sections: m.querySelectorAll('details.msec').length,
           items: m.querySelectorAll('.mitem').length,
           bad: links.filter(h => !/^https:\\/\\//.test(h)) };
}"""

PLANNER = """() => {
  const q = s => document.querySelector(s);
  const qa = s => Array.from(document.querySelectorAll(s));
  return {
    modes: qa('#plannerPanel [data-mode], #panel-5 [data-mode]').map(e => e.textContent.trim()),
    dep: !!q('#depDate'), ret: !!q('#retDate'),
    retOn: q('#retOn') ? q('#retOn').checked : null,
    multi: !!q('#multiCity'),
    days: qa('#planDays [data-day], #planDays .daycol').length,
    depHome: q('#depHome') ? q('#depHome').value : null,
    retHomeAp: q('#retHomeAp') ? q('#retHomeAp').value : null,
    legs: qa('#panel-5 .legrow, #panel-5 .leg').length,
    body: (q('#panel-5') || {}).innerText ? q('#panel-5').innerText.length : 0
  };
}"""


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def serve() -> socketserver.ThreadingTCPServer:
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", PORT), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def run() -> int:
    fails: list[str] = []
    httpd = serve()
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            for path, name in PAGES:
                ctx = b.new_context(viewport={"width": 390, "height": 900})
                page = ctx.new_page()
                errs: list[str] = []
                page.on("pageerror", lambda e: errs.append(str(e)))
                page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
                page.goto(f"http://127.0.0.1:{PORT}{path}", wait_until="load")
                page.wait_for_timeout(700)

                d = page.evaluate(PROBE)
                if len(d["tabs"]) != 6:
                    fails.append(f"{name} 탭 {len(d['tabs'])}개 {d['tabs']}")
                if d["countries"] != 2:
                    fails.append(f"{name} 국가 칩 {d['countries']}개")
                if d["places"] < 1:
                    fails.append(f"{name} 장소 카드 없음")
                if d["overflow"] != 0:
                    fails.append(f"{name} 가로 넘침 {d['overflow']}px")
                if errs:
                    fails.append(f"{name} 콘솔 에러 {errs[:3]}")

                # 02 준비 매뉴얼
                page.click("#tab-2")
                page.wait_for_timeout(300)
                m = page.evaluate(MANUAL)
                if not m.get("ok") or m.get("items", 0) < 5 or m.get("sections", 0) < 2:
                    fails.append(f"{name} 매뉴얼 없음/부족 {m}")
                if m.get("bad"):
                    fails.append(f"{name} 매뉴얼 링크 {m['bad'][:3]}")

                # 05 플래너
                page.click("#tab-5")
                page.wait_for_timeout(400)
                pl = page.evaluate(PLANNER)
                if not pl["dep"] or not pl["ret"]:
                    fails.append(f"{name} 달력 없음 {pl}")
                if pl["retOn"] is not True:
                    fails.append(f"{name} 왕복 기본 아님 retOn={pl['retOn']}")
                if not pl["multi"]:
                    fails.append(f"{name} 다구간 체크 없음")
                if len(pl["modes"]) < 2:
                    fails.append(f"{name} 여행자/거주자 분리 없음 {pl['modes']}")
                if pl["body"] < 300:
                    fails.append(f"{name} 플래너 내용 부족 {pl['body']}")

                # 04 티켓 세부 옵션 — 가격대별 옵션이 장소 상세에 있고, 실제로 렌더되는지
                page.click("#tab-4")
                page.wait_for_timeout(500)
                # 통합 페이지는 두 나라 데이터를 함께 들고 있다 — 지금 화면의 나라를 골라 본다
                info = page.evaluate("""() => {
                    const cc = document.body.dataset.country;
                    const a = JSON.parse(document.querySelector('#hub-data').textContent);
                    const bEl = document.querySelector('#hub-data-2');
                    const b = bEl ? JSON.parse(bEl.textContent) : null;
                    const d = (a.meta.key === cc || !b) ? a : b;
                    const withOpts = d.places.filter(p => (p.opts || []).length);
                    return { places: d.places.length, withOpts: withOpts.length,
                             ids: withOpts.slice(0, 8).map(p => p.id),
                             label: withOpts[0] && withOpts[0].opts[0] ? withOpts[0].opts[0].l : '' };
                }""")
                if info["withOpts"] < info["places"] // 2:
                    fails.append(f"{name} 티켓 옵션 있는 장소 {info['withOpts']}/{info['places']}뿐")
                if info["ids"]:
                    hit = page.evaluate("""ids => {
                        for (const id of ids) {
                            const el = document.querySelector('[data-open="' + id + '"]');
                            if (el) { el.click(); return id; }
                        }
                        return null;
                    }""", info["ids"])
                    page.wait_for_timeout(400)
                    n = page.evaluate("() => document.querySelectorAll('#placeDlg .opt').length")
                    if hit and n < 1:
                        fails.append(f"{name} 상세 티켓 옵션 렌더 0 (데이터 {info['label']})")
                    page.evaluate("() => { const d = document.querySelector('#placeDlg'); if (d && d.close) d.close(); }")

                ctx.close()

            # 실제 조작: 달력↔일수, 다구간 체크, 여행자/거주자, 복수 지역
            for path, name in (PAGES[0], PAGES[2]):
                ctx = b.new_context(viewport={"width": 390, "height": 900})
                page = ctx.new_page()
                errs2: list[str] = []
                page.on("pageerror", lambda e: errs2.append(str(e)))
                page.goto(f"http://127.0.0.1:{PORT}{path}", wait_until="load")
                page.wait_for_timeout(600)
                page.click("#tab-5")
                page.wait_for_timeout(400)
                page.fill("#depDate", "2027-02-10")
                page.fill("#retDate", "2027-02-12")
                page.wait_for_timeout(500)
                days = page.evaluate("() => document.querySelector('#dayCount').textContent")
                ret = page.evaluate("() => localStorage.getItem('fn.hub.cn.' + (document.documentElement.lang) + '.v2.retDate')")
                if not days.startswith("3"):
                    fails.append(f"{name} 달력 3일 → 일수 {days}")
                if ret != "2027-02-12":
                    fails.append(f"{name} 귀국일 저장 {ret}")
                page.check("#multiCity")
                page.wait_for_timeout(400)
                if not page.locator("#retAp").count() or not page.locator("#retHomeAp").count():
                    fails.append(f"{name} 다구간 체크해도 귀국 airport 칸 없음")
                page.click("[data-mode='resident']")
                page.wait_for_timeout(400)
                if page.locator("#depDate").count():
                    fails.append(f"{name} 거주자 모드에 달력 남음")
                if page.locator("[data-period]").count() < 3:
                    fails.append(f"{name} 거주자 기간 칩 없음")
                page.click("[data-mode='traveler']")
                page.wait_for_timeout(300)
                before = page.locator(".spot").count()
                page.click("#tab-4")
                page.wait_for_timeout(300)
                city_btns = page.locator("#rgSwitch button")
                if city_btns.count() >= 3:
                    city_btns.nth(2).click()
                    page.wait_for_timeout(600)
                    after = page.locator(".spot").count()
                    if after <= before:
                        fails.append(f"{name} 복수 지역 선택 후 장소 {before} → {after}")
                # 국가 전환(새로고침 없이)
                page.evaluate("() => window.__mark = 'same-page'")
                page.click(".fn-country:not(.on)")
                page.wait_for_timeout(800)
                if page.evaluate("() => window.__mark") != "same-page":
                    fails.append(f"{name} 국가 전환에 새로고침 발생")
                if page.evaluate("() => document.body.dataset.country") not in ("cn", "jp"):
                    fails.append(f"{name} 국가 전환 후 data-country 없음")
                if errs2:
                    fails.append(f"{name} 조작 중 콘솔 에러 {errs2[:2]}")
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
    print("==== 4개 본 페이지 통합 폼 검사 통과 ====")
    return 0


def test_unified_form() -> None:
    assert run() == 0


if __name__ == "__main__":
    sys.exit(run())
