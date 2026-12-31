#!/usr/bin/env python3
"""시안 '사찰' 카테고리 신설·유명 사찰 추가 점검 (v2.13.0, 2026-12-31 요청 #36399).

동만 님 요청: "시안에 유명사찰 추가해줘. 카테고리도 사찰 추가해줘."

검사 항목 (한/영 · PC 1440 / 모바일 390)
  A. 04 티켓 목록의 세부 카테고리 칩에 '🛕 사찰'(영문 Temples)이 뜨고,
     옛 이름 '사찰·종교'는 사라졌다. '🛐 종교·사당'(영문 Shrines & faiths)이 따로 있다.
     최상위 5대 그룹(명소·식당·카페·쇼핑·숙소·교통)은 그대로다.
  B. '사찰' 필터 → 시안 사찰 28곳(기존 23 + 신규 5)만 남는다.
     신규 5곳(청량사·지상사·극락사·귀원사·대당감업사)과 이름을 보강한 대자은사·대안탑이 보이고,
     모스크·도교(화각항 청진대사·팔선궁·누관대)는 섞이지 않는다.
  C. '종교·사당' 필터 → 시안 17곳(기존 13 + 신규 4)만 남는다.
  D. 사찰 카드(청량사) 클릭 → 세부 팝업만(동선 0곳) → 팝업의 '＋ 동선에 담기' → 1곳 추가.
  E. 콘솔·페이지 에러 0, 가로 넘침 0px.

    python3 tests/xian_temple_category_check.py           # 검사만
    python3 tests/xian_temple_category_check.py --shots   # + downloads/xian_temples_*.png
"""
from __future__ import annotations

import functools
import http.server
import os
import socket
import socketserver
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DL = Path("/workspace/downloads")

PAGES = [("ko", "/apps/global/"), ("en", "/en/apps/global/")]
VIEWS = [("PC", {"width": 1440, "height": 900}, False), ("M", {"width": 390, "height": 844}, True)]
TXT = {
    "ko": {
        "temple": "사찰", "old": "사찰·종교", "religion": "종교·사당",
        "temple_n": 28, "religion_n": 17,
        "new": ["청량사(清凉寺)", "지상사(至相寺)", "극락사(极乐寺)", "귀원사(归元寺)", "대당감업사(感业寺)"],
        "famous": ["대자은사·대안탑", "대흥선사", "청룡사", "와룡선사(卧龙禅寺)", "법문사",
                   "흥교사(兴教寺)", "향적사(香积寺)", "초당사(草堂寺)", "화엄사(호현사)", "고관음선사(천년 은행나무)"],
        "not_temple": ["화각항 청진대사", "만수팔선궁(八仙庵)", "누관대(楼观台)", "시안 성황묘"],
        "religion_has": ["화각항 청진대사", "만수팔선궁(八仙庵)", "누관대(楼观台)", "대진사(大秦寺塔)",
                         "조공명 재신묘(赵公明财神庙)", "여산 노모궁(骊山老母宫)", "종성궁(宗圣宫)"],
        "religion_not": ["대흥선사", "청량사(清凉寺)"],
        "card": "xa-qingliangsi", "dlg_title": "청량사",
        "add": "＋ 동선에 담기", "on": "✓ 동선에 있음",
    },
    "en": {
        "temple": "Temples", "old": "Temples & faith", "religion": "Shrines & faiths",
        "temple_n": 28, "religion_n": 17,
        "new": ["Qingliang Temple", "Zhixiang Temple", "Jile Temple", "Guiyuan Temple", "Ganye Temple"],
        "famous": ["Daci'en Temple & Giant Wild Goose Pagoda", "Daxingshan Temple", "Qinglong Temple",
                   "Wolong Temple", "Famen Temple", "Xingjiao Temple", "Xiangji Temple",
                   "Caotang Temple", "Huayan Temple (Shaolingyuan)", "Guanyin Zen Temple (1,400-year ginkgo)"],
        "not_temple": ["Great Mosque", "Wanshou Baxian Temple (Eight Immortals)", "Louguantai", "Xi'an City God Temple"],
        "religion_has": ["Great Mosque", "Wanshou Baxian Temple (Eight Immortals)", "Louguantai",
                         "Daqin Pagoda (Daqin Temple)", "Zhao Gongming Caishen Temple",
                         "Laomu Palace on Mount Li", "Zongsheng Palace"],
        "religion_not": ["Daxingshan Temple", "Qingliang Temple"],
        "card": "xa-qingliangsi", "dlg_title": "Qingliang",
        "add": "＋ Add to route", "on": "✓ On your route",
    },
}

FAILS: list[str] = []
CHECKS = 0


def check(cond, msg: str) -> None:
    global CHECKS
    CHECKS += 1
    if not cond:
        FAILS.append(msg)


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


STATE = """() => {
  const q = s => document.querySelector(s), qa = s => [...document.querySelectorAll(s)];
  const d = q('#placeDlg');
  const addBtn = q('#placeDlgFoot [data-sel]');
  const chips = qa('#filterHost .blist[data-list=cat] .chip').map(c => c.textContent.replace(/\\s+/g, ' ').trim());
  const tops = qa('#groupChips .chip').map(c => c.textContent.replace(/\\s+/g, ' ').trim());
  return {
    tops: tops,
    chips: chips,
    topN: qa('#groupChips .chip').length,
    spots: qa('#spotList .spot').length,
    names: qa('#spotList .spot .spot-name').map(b => b.textContent.trim()),
    ids: qa('#spotList .spot').map(a => a.getAttribute('data-id')),
    catOn: (q('[data-cat][aria-pressed="true"]') || {}).getAttribute ? q('[data-cat][aria-pressed="true"]').getAttribute('data-cat') : null,
    dlg: !!(d && d.open),
    title: d && d.open ? ((q('#placeDlg h3') || {}).innerText || '').replace(/\\s+/g, ' ').trim() : '',
    footLabel: addBtn ? addBtn.textContent.trim() : '',
    sel: qa('#spotList [data-sel][aria-pressed="true"]').length,
    overflow: document.documentElement.scrollWidth - innerWidth
  };
}"""


def close_dlg(page) -> None:
    page.keyboard.press("Escape")
    page.wait_for_timeout(180)
    if page.evaluate("() => { const d = document.getElementById('placeDlg'); if (d && d.open) { d.close(); return true; } return false; }"):
        page.wait_for_timeout(150)


def run_page(browser, port: int, lang: str, path: str, vname: str, vp: dict, mobile: bool, shots: bool) -> None:
    tag = f"{lang}/{vname}"
    t = TXT[lang]
    ctx = browser.new_context(viewport=vp, is_mobile=mobile, has_touch=mobile,
                              locale="ko-KR" if lang == "ko" else "en-US")
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append("pageerror: " + str(e)))
    page.on("console", lambda m: errs.append("console: " + m.text) if m.type == "error" else None)

    page.goto(f"http://127.0.0.1:{port}{path}?t=4", wait_until="load")
    page.wait_for_timeout(700)
    page.click("#tab-4")
    page.wait_for_selector("#groupChips .chip", timeout=30000)
    page.wait_for_timeout(300)
    # 보기 기준 '카테고리' 펼치기
    page.click('[data-view="cat"]')
    page.wait_for_selector("#filterHost .blist[data-list=cat] .chip", timeout=30000)
    page.wait_for_timeout(200)

    s = page.evaluate(STATE)
    # A. 카테고리 칩
    check(s["topN"] == 6, f"[{tag}] 최상위 그룹 칩 수(전체+5) {s['topN']} {s['tops']}")
    check(any(("🛕" in c and t["temple"] in c) for c in s["chips"]),
          f"[{tag}] 카테고리 칩에 사찰이 없다 {s['chips']}")
    check(not any(t["old"] in c for c in s["chips"]), f"[{tag}] 옛 이름 사찰·종교가 남아 있다")
    check(any(("🛐" in c and t["religion"] in c) for c in s["chips"]),
          f"[{tag}] 카테고리 칩에 종교·사당이 없다 {s['chips']}")
    # 사찰 칩의 건수
    tc = [c for c in s["chips"] if "🛕" in c]
    check(tc and str(t["temple_n"]) in tc[0], f"[{tag}] 사찰 칩 건수 {tc}")
    rc = [c for c in s["chips"] if "🛐" in c]
    check(rc and str(t["religion_n"]) in rc[0], f"[{tag}] 종교·사당 칩 건수 {rc}")

    # B. 사찰 필터
    page.click('[data-cat="temple"]')
    page.wait_for_timeout(500)
    s = page.evaluate(STATE)
    check(s["catOn"] == "temple", f"[{tag}] 사찰 필터가 걸리지 않았다 {s['catOn']}")
    check(s["spots"] == t["temple_n"], f"[{tag}] 사찰 필터 결과 {s['spots']}곳 (기대 {t['temple_n']})")
    for nm in t["new"]:
        check(nm in s["names"], f"[{tag}] 신규 사찰 '{nm}' 이 사찰 목록에 없다")
    for nm in t["famous"]:
        check(nm in s["names"], f"[{tag}] 기존 유명 사찰 '{nm}' 이 사찰 목록에 없다")
    for nm in t["not_temple"]:
        check(nm not in s["names"], f"[{tag}] 사찰이 아닌 '{nm}' 이 사찰 목록에 섞였다")
    if shots and lang == "ko":
        DL.mkdir(parents=True, exist_ok=True)
        if vname != "PC":
            # 모바일: 필터 칩(카테고리=사찰)과 사찰 카드가 함께 보이도록 목록 머리로 내린다
            page.evaluate("() => { const el = document.querySelector('#spotList details.spot-group');"
                          " if (el) window.scrollTo(0, el.getBoundingClientRect().top + window.scrollY - 150); }")
        page.wait_for_timeout(300)
        page.screenshot(path=str(DL / f"xian_temples_filter_{'pc' if vname == 'PC' else 'mobile'}.png"))

    # C. 종교·사당 필터
    page.click('[data-cat="religion"]')
    page.wait_for_timeout(500)
    s = page.evaluate(STATE)
    check(s["catOn"] == "religion", f"[{tag}] 종교·사당 필터가 걸리지 않았다 {s['catOn']}")
    check(s["spots"] == t["religion_n"], f"[{tag}] 종교·사당 필터 결과 {s['spots']}곳 (기대 {t['religion_n']})")
    for nm in t["religion_has"]:
        check(nm in s["names"], f"[{tag}] 종교·사당 목록에 '{nm}' 이 없다")
    for nm in t["religion_not"]:
        check(nm not in s["names"], f"[{tag}] 사찰 '{nm}' 이 종교·사당 목록에 섞였다")

    # D. 다시 사찰 → 카드 클릭 → 세부 팝업만 → 팝업의 담기 버튼
    page.click('[data-cat="temple"]')
    page.wait_for_timeout(500)
    s = page.evaluate(STATE)
    check(s["card"] if False else (t["card"] in s["ids"]), f"[{tag}] 청량사 카드가 없다")
    page.locator(f'#spotList .spot[data-id="{t["card"]}"] .spot-name').click()
    page.wait_for_timeout(350)
    s = page.evaluate(STATE)
    check(s["dlg"], f"[{tag}] 사찰 카드를 눌러도 세부 팝업이 안 열린다")
    check(t["dlg_title"] in s["title"], f"[{tag}] 팝업 제목 {s['title']!r}")
    check(s["sel"] == 0, f"[{tag}] 카드 클릭만으로 동선에 담겼다 {s['sel']}")
    check(t["add"] in s["footLabel"], f"[{tag}] 팝업 담기 버튼 글자 {s['footLabel']!r}")
    if shots and lang == "ko" and vname == "M":
        page.screenshot(path=str(DL / "xian_temple_detail_mobile.png"))
    page.locator("#placeDlgFoot [data-sel]").click()
    page.wait_for_timeout(350)
    s = page.evaluate(STATE)
    check(s["dlg"] and t["on"] in s["footLabel"], f"[{tag}] 팝업 담기 뒤 버튼 글자 {s['footLabel']!r}")
    check(s["sel"] == 1, f"[{tag}] 팝업 담기 뒤 동선 수 {s['sel']}")
    close_dlg(page)

    # E. 넘침·에러
    s = page.evaluate(STATE)
    check(s["overflow"] <= 0, f"[{tag}] 가로 넘침 {s['overflow']}px")
    check(len(errs) == 0, f"[{tag}] 콘솔·페이지 에러 {errs[:3]}")
    ctx.close()


def main() -> int:
    shots = "--shots" in sys.argv
    os.environ["LD_LIBRARY_PATH"] = (
        "/workspace/.cache/chromium-sysroot/usr/lib/x86_64-linux-gnu:"
        "/workspace/.libs/usr/lib/x86_64-linux-gnu:" + os.environ.get("LD_LIBRARY_PATH", ""))
    from playwright.sync_api import sync_playwright

    port = free_port()
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", port), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(args=["--no-sandbox"])
            for lang, path in PAGES:
                for vname, vp, mobile in VIEWS:
                    run_page(b, port, lang, path, vname, vp, mobile, shots)
            b.close()
    finally:
        httpd.shutdown()
        httpd.server_close()

    if FAILS:
        print(f"FAIL — {CHECKS} checks, {len(FAILS)} failed")
        for f in FAILS:
            print(" -", f)
        return 1
    print(f"OK — 시안 사찰 카테고리·유명 사찰 ({CHECKS} checks, 0 failed)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
