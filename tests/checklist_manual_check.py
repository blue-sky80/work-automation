#!/usr/bin/env python3
"""출발 전 준비 매뉴얼의 입국 매뉴얼 버튼과 팝업 (v2.14.0 → v2.14.1 이동, 2026-12-31).

동만 님 요청 (v2.14.0, #36860 · #36864): "일본 visit japan Web 및 중국입국카드 작성
메뉴얼을 만들어서 메뉴얼에 버튼을 눌러 확인할수 있도록 해줘" / "체크리스트에"
v2.14.1 정정: "해당내용 출발전 준비 메뉴얼 1. 여권/입국 항목의 온라인 입국카드나
Visit japan Web 등록에 넣어달라고" — 체크리스트(#ckList) 버튼은 없애고
#manualCard 의 1. 여권 · 입국 항목 안으로 옮겼다.

검사 항목 (한/영 · 중국/일본 · PC 1440 / 모바일 390)
  A. #manualCard 1. 여권·입국 섹션(펼쳐진 상태)의 해당 항목(온라인 입국카드 / Visit Japan Web)에
     매뉴얼 버튼(button.man-btn[data-entry-manual])이 있고, 외부 링크(.mil a.btn)와 같은 줄이다
  A2. #ckList 에는 중복 매뉴얼 버튼이 없다 (cdac · jp-ck-02 · c21 · c22 항목은 체크박스만 남는다)
  B. 버튼을 누르면 #entryDlg 팝업이 열리고 제목·본문(핵심 문구)이 언어·나라에 맞다
  C. 버튼을 눌러도 체크박스 상태·진행률이 하나도 바뀌지 않는다 (오작동 0건)
  D. 팝업은 화면 안에 들어오고 가로 넘침 0px, 본문이 끝까지 스크롤된다
  E. 닫기: × 버튼 · 아래 닫기 버튼 · 배경 클릭 · Esc 모두 닫힌다
  F. 콘솔·페이지 에러 0, 가로 넘침 0px
  G. 통합 미니앱(인라인 페이지)에서도 같은 버튼·팝업이 열린다

    python3 tests/checklist_manual_check.py           # 검사만
    python3 tests/checklist_manual_check.py --shots   # + downloads/manual_entry_*.png (3장)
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

PAGES = [
    ("ko", "cn", "/apps/global/"),
    ("ko", "jp", "/apps/global/?c=jp"),
    ("en", "cn", "/en/apps/global/"),
    ("en", "jp", "/en/apps/global/?c=jp"),
]
VIEWS = [("PC", {"width": 1440, "height": 900}, False), ("M", {"width": 390, "height": 844}, True)]

EXPECT = {
    ("ko", "cn"): {
        "btn": "📝 중국 입국카드 작성 매뉴얼", "key": "cn",
        "item": "cdac", "item_title": "온라인 입국카드 (2025년 11월 20일부터)",
        "sec": "여권 · 입국",
        "title": "중국 입국카드 작성 매뉴얼",
        "need": ["免簽 Visa-Free", "YYYY-MM-DD", "Surname", "Given names", "Passport No.",
                 "s.nia.gov.cn", "볼펜", "호텔 영문명", "지문", "세관", "서명"],
        "sections": 7,
    },
    ("en", "cn"): {
        "btn": "📝 China arrival card manual", "key": "cn",
        "item": "c21", "item_title": "Online arrival card (since 20 Nov 2025)",
        "sec": "Passport & entry",
        "title": "China arrival card manual",
        "need": ["免簽 Visa-Free", "YYYY-MM-DD", "Surname", "Given names", "Passport No.",
                 "s.nia.gov.cn", "pen", "hotel", "Fingerprints", "customs", "signature"],
        "sections": 7,
    },
    ("ko", "jp"): {
        "btn": "📱 Visit Japan Web · 세관 · 면세 매뉴얼", "key": "jp",
        "item": "jp-ck-02", "item_title": "Visit Japan Web 등록",
        "sec": "여권 · 입국",
        "title": "Visit Japan Web · 세관 · 면세 매뉴얼",
        "need": ["권장 사항", "여권 사진면", "2차원 코드", "외국인입국기록",
                 "육가공품", "2026년 11월 1일", "리펀드", "세전 합계 5,000엔", "90일",
                 "GREEN", "RED", "가고시마", "7개 공항", "키오스크", "체크인"],
        "sections": 6,
    },
    ("en", "jp"): {
        "btn": "📱 Visit Japan Web · customs · tax refund manual", "key": "jp",
        "item": "c22", "item_title": "Register on Visit Japan Web",
        "sec": "Passport & entry",
        "title": "Visit Japan Web · customs · tax refund manual",
        "need": ["recommended, not required", "passport photo page", "2D code",
                 "disembarkation card", "meat products", "1 November 2026", "refund",
                 "¥5,000 or more", "90 days", "GREEN", "RED", "Kagoshima", "seven airports",
                 "kiosk", "check-in"],
        "sections": 6,
    },
}

# 화면 상태를 읽는다 — 매뉴얼 카드의 버튼 + 체크리스트의 중복 버튼 유무 + 팝업
STATE = """() => {
  const q = s => document.querySelector(s), qa = s => [...document.querySelectorAll(s)];
  const d = q('#entryDlg'), b = q('#entryDlgBody');
  const r = d ? d.getBoundingClientRect() : null;
  const br = b ? b.getBoundingClientRect() : null;
  const cks = qa('#ckList input[type=checkbox]').map(x => (x.getAttribute('data-ck') || '') + ':' + (x.checked ? '1' : '0'));
  const man = q('#manualCard [data-entry-manual]');
  const item = man ? man.closest('.mitem') : null;
  const sec = man ? man.closest('details.msec') : null;
  const sum = sec ? sec.querySelector('summary') : null;
  const mimB = item ? item.querySelector('.mim b') : null;
  const mil = man ? man.closest('.mil') : null;
  const mr = man ? man.getBoundingClientRect() : null;
  const ckDup = qa('#ckList [data-entry-manual], #ckList [data-manual], #ckList .ck-man').length;
  return {
    open: !!(d && d.open),
    title: d && d.open ? ((q('#entryDlgH') || {}).textContent || '').trim() : '',
    kicker: d && d.open ? ((q('#entryDlgK') || {}).textContent || '').trim() : '',
    text: d && d.open && b ? (b.innerText || '').replace(/\\s+/g, ' ').trim() : '',
    secs: b ? b.querySelectorAll('.man-sec').length : 0,
    rows: b ? b.querySelectorAll('.man-row').length : 0,
    links: b ? qa('#entryDlgBody .man-links a').length : 0,
    hrefs: b ? qa('#entryDlgBody .man-links a').map(a => a.getAttribute('href') || '') : [],
    cks: cks,
    pct: ((q('#ckPct') || {}).textContent || '').trim(),
    ckDup: ckDup,
    manualCards: qa('#manualCard').length,
    man: man ? {
      label: (man.textContent || '').trim(),
      key: man.getAttribute('data-entry-manual'),
      tag: man.tagName,
      type: man.getAttribute('type'),
      inManualCard: !!man.closest('#manualCard'),
      itemTitle: mimB ? (mimB.textContent || '').trim() : '',
      secNo: sum && sum.querySelector('.mn') ? (sum.querySelector('.mn').textContent || '').trim() : '',
      secTitle: sum ? (sum.textContent || '').trim() : '',
      secOpen: !!(sec && sec.open),
      sameRow: !!mil && mil.contains(man),
      rowLinks: mil ? mil.querySelectorAll('a.btn').length : 0,
      w: mr ? Math.round(mr.width) : 0, h: mr ? Math.round(mr.height) : 0
    } : null,
    dlgBox: r ? {l: Math.round(r.left), r: Math.round(r.right), t: Math.round(r.top), b: Math.round(r.bottom),
                 w: Math.round(r.width), h: Math.round(r.height)} : null,
    body: b ? {sw: b.scrollWidth, cw: b.clientWidth, sh: b.scrollHeight, ch: b.clientHeight,
               st: Math.round(b.scrollTop), br: Math.round(br.top), bb: Math.round(br.bottom)} : null,
    footVisible: (() => { const f = q('#entryDlg .dlg-foot .btn[data-close]'); if (!f) return false;
      const fr = f.getBoundingClientRect(); return fr.width > 0 && fr.height > 0 && fr.bottom <= innerHeight + 1; })(),
    overflow: document.documentElement.scrollWidth - innerWidth,
    vw: innerWidth, vh: innerHeight
  };
}"""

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


def esc_click(page) -> None:
    page.keyboard.press("Escape")
    page.wait_for_timeout(180)
    if page.evaluate("() => { const d = document.getElementById('entryDlg'); if (d && d.open) { d.close(); return true; } return false; }"):
        page.wait_for_timeout(120)


def run_page(browser, port: int, lang: str, country: str, path: str, vname: str, vp: dict,
             mobile: bool, shots: bool) -> None:
    tag = f"{lang}/{country}/{vname}"
    ex = EXPECT[(lang, country)]
    ctx = browser.new_context(viewport=vp, is_mobile=mobile, has_touch=mobile,
                              locale="ko-KR" if lang == "ko" else "en-US")
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append("pageerror: " + str(e)))
    page.on("console", lambda m: errs.append("console: " + m.text) if m.type == "error" else None)

    page.goto(f"http://127.0.0.1:{port}{path}", wait_until="load")
    page.wait_for_selector("#tab-2", timeout=30000)
    page.wait_for_timeout(500)
    page.click("#tab-2")
    page.wait_for_selector("#manualCard details.msec", timeout=30000)
    page.wait_for_selector("#ckList .ckitem", timeout=30000)
    page.wait_for_timeout(450)

    s0 = page.evaluate(STATE)
    # A. 매뉴얼 카드 안 버튼 존재·자리
    check(s0["manualCards"] == 1, f"[{tag}] #manualCard 가 1개가 아니다 {s0['manualCards']}")
    check(s0["man"] is not None, f"[{tag}] 출발 전 준비 매뉴얼에 매뉴얼 버튼([data-entry-manual])이 없다")
    if s0["man"]:
        m = s0["man"]
        check(m["label"] == ex["btn"], f"[{tag}] 버튼 문구 {m['label']!r} != {ex['btn']!r}")
        check(m["key"] == ex["key"], f"[{tag}] 버튼 data-entry-manual {m['key']!r} != {ex['key']!r}")
        check(m["tag"] == "BUTTON" and m["type"] == "button", f"[{tag}] 버튼 태그/타입 {m['tag']}/{m['type']}")
        check(m["inManualCard"], f"[{tag}] 버튼이 #manualCard 밖에 있다")
        check(m["secNo"] == "1", f"[{tag}] 버튼이 1번 섹션이 아니다 {m['secNo']!r} {m['secTitle']!r}")
        check(ex["sec"] in m["secTitle"], f"[{tag}] 섹션 제목에 {ex['sec']!r} 없음 {m['secTitle']!r}")
        check(m["secOpen"], f"[{tag}] 1번 여권·입국 섹션이 펼쳐져 있지 않다")
        check(m["itemTitle"] == ex["item_title"], f"[{tag}] 버튼이 붙은 항목 {m['itemTitle']!r} != {ex['item_title']!r}")
        check(m["sameRow"] and m["rowLinks"] >= 1,
              f"[{tag}] 버튼이 외부 링크와 같은 줄(.mil)에 없다 sameRow={m['sameRow']} links={m['rowLinks']}")
        check(m["w"] > 40 and m["h"] >= 18, f"[{tag}] 버튼 크기 {m['w']}x{m['h']}")
    # A2. 체크리스트 쪽 중복 버튼 없음
    check(s0["ckDup"] == 0, f"[{tag}] #ckList 에 예전 매뉴얼 버튼이 아직 {s0['ckDup']}개 남아 있다")
    check(page.locator(f'#ckList .ckitem input[data-ck="{ex["item"]}"]').count() == 1,
          f"[{tag}] 체크리스트 항목 {ex['item']!r} 가 없다")
    check(heading_ok(page, ex["item"]), f"[{tag}] 체크리스트 항목 {ex['item']!r} 안에 다른 버튼이 남아 있다")
    check(len(s0["cks"]) > 0, f"[{tag}] 체크박스가 없다")
    check(s0["overflow"] <= 0, f"[{tag}] 처음 가로 넘침 {s0['overflow']}px")

    # 화면에 버튼이 보이게
    btn = page.locator("#manualCard [data-entry-manual]")
    btn.scroll_into_view_if_needed()
    page.wait_for_timeout(250)
    if shots and lang == "ko" and vname == "M":
        DL.mkdir(parents=True, exist_ok=True)
        name = "manual_entry_btn_cn_mobile.png" if country == "cn" else "manual_entry_btn_jp_mobile.png"
        page.screenshot(path=str(DL / name))

    before = page.evaluate(STATE)
    btn.click()
    page.wait_for_timeout(350)
    s = page.evaluate(STATE)

    # B. 팝업 내용
    check(s["open"], f"[{tag}] 버튼을 눌러도 #entryDlg 팝업이 안 열린다")
    check(s["title"] == ex["title"], f"[{tag}] 팝업 제목 {s['title']!r} != {ex['title']!r}")
    check(bool(s["kicker"]), f"[{tag}] 팝업 kicker 비어 있음")
    check(s["secs"] == ex["sections"], f"[{tag}] 매뉴얼 섹션 수 {s['secs']} != {ex['sections']}")
    check(s["links"] >= 2, f"[{tag}] 공식 링크 {s['links']}개")
    hrefs = " ".join(s["hrefs"])
    if country == "cn":
        check("s.nia.gov.cn" in hrefs and "nia.gov.cn" in hrefs, f"[{tag}] 중국 공식 링크 주소 {s['hrefs']}")
    else:
        check("services.digital.go.jp" in hrefs, f"[{tag}] VJW 공식 링크 주소 {s['hrefs']}")
        check("customs.go.jp" in hrefs, f"[{tag}] 세관 공식 링크 주소 {s['hrefs']}")
        check("koj-ab.co.jp" in hrefs, f"[{tag}] 가고시마 공항 링크 주소 {s['hrefs']}")
    for w in ex["need"]:
        check(w in s["text"], f"[{tag}] 팝업 본문에 {w!r} 없음")
    if country == "cn":
        check(s["rows"] >= 10, f"[{tag}] 중국 입국카드 칸별 표 행 {s['rows']}개")

    # C. 체크박스 오작동 0건
    check(s["cks"] == before["cks"], f"[{tag}] 버튼을 눌렀더니 체크 상태가 바뀌었다")
    check(s["pct"] == before["pct"], f"[{tag}] 버튼을 눌렀더니 진행률이 바뀌었다 {before['pct']} → {s['pct']}")

    # D. 화면 안·넘침·스크롤
    db = s["dlgBox"]
    check(db is not None and db["l"] >= 0 and db["r"] <= s["vw"], f"[{tag}] 팝업이 화면 밖으로 벗어난다 {db} vw={s['vw']}")
    check(db is not None and db["t"] >= -1 and db["b"] <= s["vh"] + 1, f"[{tag}] 팝업 높이가 화면을 벗어난다 {db} vh={s['vh']}")
    check(s["overflow"] <= 0, f"[{tag}] 팝업 열고 페이지 가로 넘침 {s['overflow']}px")
    b = s["body"]
    check(b is not None and b["sw"] <= b["cw"] + 1, f"[{tag}] 팝업 본문 가로 넘침 {b}")
    check(b is not None and b["sh"] > b["ch"], f"[{tag}] 팝업 본문이 스크롤되지 않는다(내용이 잘림) {b}")
    check(s["footVisible"], f"[{tag}] 팝업 닫기 버튼이 화면 안에 없다")
    # 끝까지 스크롤
    page.evaluate("() => { const b = document.getElementById('entryDlgBody'); b.scrollTop = b.scrollHeight; }")
    page.wait_for_timeout(200)
    s2 = page.evaluate(STATE)
    check(s2["body"]["st"] > 0, f"[{tag}] 팝업 본문 스크롤 Top 이 0 그대로 {s2['body']}")
    check("sources" in s2["text"].lower() or "출처" in s2["text"], f"[{tag}] 끝까지 스크롤해도 출처 문단이 없다")
    if shots and lang == "ko" and vname == "M":
        page.evaluate("() => { const b = document.getElementById('entryDlgBody'); b.scrollTop = 0; }")
        page.wait_for_timeout(200)
        if country == "cn":
            page.screenshot(path=str(DL / "manual_entry_dlg_open_mobile.png"))

    # E. 닫기 4가지
    page.locator("#entryDlg .dlg-x").click()
    page.wait_for_timeout(250)
    check(not page.evaluate("() => !!document.getElementById('entryDlg').open"), f"[{tag}] × 버튼으로 안 닫힌다")
    check(page.evaluate(STATE)["cks"] == before["cks"], f"[{tag}] 닫은 뒤 체크 상태가 바뀌었다")

    btn.click()
    page.wait_for_timeout(250)
    page.locator("#entryDlg .dlg-foot .btn[data-close]").click()
    page.wait_for_timeout(250)
    check(not page.evaluate("() => !!document.getElementById('entryDlg').open"), f"[{tag}] 아래 닫기 버튼으로 안 닫힌다")

    btn.click()
    page.wait_for_timeout(250)
    page.mouse.click(4, 4)      # 팝업 바깥 = 배경(::backdrop)
    page.wait_for_timeout(250)
    check(not page.evaluate("() => !!document.getElementById('entryDlg').open"), f"[{tag}] 배경을 눌러도 안 닫힌다")

    btn.click()
    page.wait_for_timeout(250)
    esc_click(page)
    check(not page.evaluate("() => !!document.getElementById('entryDlg').open"), f"[{tag}] Esc 로 안 닫힌다")

    s3 = page.evaluate(STATE)
    check(s3["cks"] == before["cks"] and s3["pct"] == before["pct"], f"[{tag}] 팝업을 여닫은 뒤 체크 상태가 바뀌었다")

    # F. 에러
    check(len(errs) == 0, f"[{tag}] 콘솔·페이지 에러 {errs[:3]}")
    ctx.close()


def heading_ok(page, item_id: str) -> bool:
    """체크리스트 항목(.ckitem) 안에 매뉴얼 버튼·링크 같은 다른 버튼이 없어야 한다."""
    return page.evaluate(
        """(id) => {
            const inp = document.querySelector('#ckList input[data-ck="' + id + '"]');
            const box = inp ? inp.closest('.ckitem') : null;
            if (!box) return false;
            return box.querySelectorAll('button, a, [data-entry-manual], [data-manual]').length === 0;
        }""", item_id)


def run_mini(browser, port: int) -> None:
    """통합 미니앱(한 페이지에 인라인된 hub.js + manual.js + entry-manual)에서도 버튼·팝업이 열린다."""
    tag = "mini/ko/cn"
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, locale="ko-KR")
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append("pageerror: " + str(e)))

    def route(r):
        if "127.0.0.1" in r.request.url:
            r.continue_()
        else:
            r.abort()

    page.route("**/*", route)
    page.goto(f"http://127.0.0.1:{port}/mini-apps/global-hub/index.html", wait_until="load")
    page.wait_for_selector("#tab-2", timeout=30000)
    page.wait_for_timeout(500)
    page.click("#tab-2")
    page.wait_for_selector("#manualCard details.msec", timeout=30000)
    page.wait_for_selector("#ckList .ckitem", timeout=30000)
    page.wait_for_timeout(500)
    s0 = page.evaluate(STATE)
    check(s0["man"] is not None, f"[{tag}] 미니앱 출발 전 준비 매뉴얼에 버튼이 없다")
    check(s0["ckDup"] == 0, f"[{tag}] 미니앱 체크리스트에 중복 버튼 {s0['ckDup']}개")
    if s0["man"]:
        ex = EXPECT[("ko", "cn")]
        check(s0["man"]["label"] == ex["btn"], f"[{tag}] 미니앱 버튼 문구 {s0['man']['label']!r}")
        check(s0["man"]["itemTitle"] == ex["item_title"], f"[{tag}] 미니앱 버튼 항목 {s0['man']['itemTitle']!r}")
        btn = page.locator("#manualCard [data-entry-manual]")
        btn.scroll_into_view_if_needed()
        page.wait_for_timeout(200)
        btn.click()
        page.wait_for_timeout(350)
        s = page.evaluate(STATE)
        check(s["open"] and s["title"] == ex["title"], f"[{tag}] 미니앱 팝업 {s['title']!r}")
        for w in ("免簽 Visa-Free", "YYYY-MM-DD", "s.nia.gov.cn", "지문"):
            check(w in s["text"], f"[{tag}] 미니앱 팝업 본문에 {w!r} 없음")
        check(any("s.nia.gov.cn" in h for h in s["hrefs"]), f"[{tag}] 미니앱 공식 링크 {s['hrefs']}")
        check(s["cks"] == s0["cks"], f"[{tag}] 미니앱 버튼 클릭으로 체크가 바뀌었다")
        check(s["overflow"] <= 0, f"[{tag}] 미니앱 가로 넘침 {s['overflow']}px")
        esc_click(page)
        # 일본으로 바꿔서 일본 매뉴얼도
        page.locator('.fn-country[data-country="jp"]').first.click()
        page.wait_for_timeout(700)
        if not page.locator("#manualCard details.msec").count():
            page.click("#tab-2")
            page.wait_for_timeout(400)
        s1 = page.evaluate(STATE)
        check(s1["man"] is not None and s1["man"]["key"] == "jp"
              and s1["man"]["itemTitle"] == EXPECT[("ko", "jp")]["item_title"],
              f"[{tag}] 미니앱 일본 버튼 {s1['man']}")
        check(s1["ckDup"] == 0, f"[{tag}] 미니앱 일본 체크리스트에 중복 버튼 {s1['ckDup']}개")
        if s1["man"]:
            b2 = page.locator("#manualCard [data-entry-manual]")
            b2.scroll_into_view_if_needed()
            page.wait_for_timeout(200)
            b2.click()
            page.wait_for_timeout(350)
            sj = page.evaluate(STATE)
            check(sj["open"] and sj["title"] == EXPECT[("ko", "jp")]["title"], f"[{tag}] 미니앱 일본 팝업 {sj['title']!r}")
            for w in ("2026년 11월 1일", "리펀드", "가고시마", "키오스크"):
                check(w in sj["text"], f"[{tag}] 미니앱 일본 팝업 본문에 {w!r} 없음")
            esc_click(page)
    check(len(errs) == 0, f"[{tag}] 페이지 에러 {errs[:3]}")
    ctx.close()


def main() -> int:
    shots = "--shots" in sys.argv
    os.environ["LD_LIBRARY_PATH"] = (
        "/workspace/.cache/chromium-sysroot/usr/lib/x86_64-linux-gnu:"
        "/workspace/.libs/usr/lib/x86_64-linux-gnu:" + os.environ.get("LD_LIBRARY_PATH", ""))
    from playwright.sync_api import sync_playwright

    port = free_port()
    mport = free_port()
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", port), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    mhttpd = socketserver.ThreadingTCPServer(("127.0.0.1", mport), functools.partial(Quiet, directory="/workspace"))
    threading.Thread(target=mhttpd.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(args=["--no-sandbox"])
            for lang, country, path in PAGES:
                for vname, vp, mobile in VIEWS:
                    run_page(b, port, lang, country, path, vname, vp, mobile, shots)
            run_mini(b, mport)
            b.close()
    finally:
        httpd.shutdown()
        httpd.server_close()
        mhttpd.shutdown()
        mhttpd.server_close()

    if FAILS:
        print(f"FAIL — {CHECKS} checks, {len(FAILS)} failed")
        for f in FAILS:
            print(" -", f)
        return 1
    print(f"OK — 출발 전 준비 매뉴얼 입국 매뉴얼 버튼·팝업 ({CHECKS} checks, 0 failed)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
