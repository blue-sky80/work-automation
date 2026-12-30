#!/usr/bin/env python3
"""통합 예매 버튼·사이트 선택 팝업 점검 (v2.10.0, 2026-12-30 요청 #34824).

동만 님 요청: "트립예약이라고 하지 말고 예매버튼을 만들고 클릭하면 구매할수 있는사이트를
표시하고 사이트를 선택하면 이동이 되도록 해줘" · "문제가 안되도록 꼼꼼허게 체크해줘"

검사 항목
  A. 사이트별 이름이 박힌 예매 버튼이 남아 있지 않다 — 카드·상세의 버튼은 모두 ‘예매’(Book)
  B. 명소(클룩 직결 상품): 예매 → 팝업에 클룩 1곳(상품 URL · aid=147698 · AD · _blank ·
     noopener noreferrer) + 하단 제휴 안내 1줄. 버튼 하나만 있는 곳도 팝업을 거친다.
  C. 숙소: 예매 → 팝업에 **승인된 클룩 1곳만** (호텔 검색 · aid=147698 · AD).
     승인 전인 트립닷컴·아고다는 booking_sites.json 에 템플릿은 있어도 화면에 절대 안 나온다 (승인 규칙 #35072).
  D. 항공·기차(플래너): 승인된 사이트가 0곳이므로 예매 버튼 자체가 없고(빈 팝업 없음),
     직접 예약 링크도 없다. 트립닷컴이 승인되면(approved:true) 그 때 전체에 나타난다.
  E. 팝업은 × 버튼 · Escape · 바깥 클릭으로 닫히고, PC(1280)·모바일(390) 가로 넘침 0px,
     콘솔·페이지 에러 0.
  F. 데이터: 네 벌(ko/en × cn/jp) affiliate 에 trip·agoda·hotelSearch 중앙 설정과 각 사이트의
     approved 값(klook true / trip false / agoda false)이 그대로 들어 있다.

    python3 tests/book_selector_check.py            # 검사만
    python3 tests/book_selector_check.py --shots    # + downloads/book_popup_*.png
"""
from __future__ import annotations

import functools
import http.server
import json
import os
import socket
import socketserver
import sys
import threading
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DL = Path("/workspace/downloads")
AID = "147698"
NOTE = {
    "ko": "일부 링크는 제휴 수수료를 받을 수 있습니다(구매 가격 동일).",
    "en": "Some links may earn a commission at no extra cost to you.",
}
BOOK = {"ko": "예매", "en": "Book"}
PAGES = [
    ("ko", "cn", "/apps/global/"),
    ("ko", "jp", "/apps/global/?c=jp"),
    ("en", "cn", "/en/apps/global/"),
    ("en", "jp", "/en/apps/global/?c=jp"),
]

FAILS: list[str] = []


def fail(msg: str) -> None:
    FAILS.append(msg)


def check(cond, msg: str) -> None:
    if not cond:
        fail(msg)


# ---------------------------------------------------------------- F. data
def check_data() -> None:
    for name in ("ko-cn", "ko-jp", "en-cn", "en-jp"):
        d = json.loads((ROOT / "assets" / "hub" / "data" / f"{name}.json").read_text(encoding="utf-8"))
        aff = d.get("affiliate") or {}
        trip = aff.get("trip") or {}
        agoda = aff.get("agoda") or {}
        hs = aff.get("hotelSearch") or {}
        if aff.get("klook", {}).get("aid") != AID:
            fail(f"{name}: affiliate.klook.aid != {AID}")
        if aff.get("klook", {}).get("approved") is not True:
            fail(f"{name}: affiliate.klook.approved 가 true 가 아니다 {aff.get('klook', {}).get('approved')!r}")
        if trip.get("allianceid") != "" or trip.get("sid") != "fieldnote-hub":
            fail(f"{name}: affiliate.trip 승인 전 값이 아니다 {trip}")
        if trip.get("approved") is not False:
            fail(f"{name}: affiliate.trip.approved 가 false 가 아니다 {trip.get('approved')!r}")
        if agoda.get("extra") != "":
            fail(f"{name}: affiliate.agoda.extra 승인 전 값이 아니다 {agoda}")
        if agoda.get("approved") is not False:
            fail(f"{name}: affiliate.agoda.approved 가 false 가 아니다 {agoda.get('approved')!r}")
        for site in ("trip", "agoda"):
            if "{q}" not in (hs.get(site) or ""):
                fail(f"{name}: affiliate.hotelSearch.{site} 검색 템플릿 없음 {hs.get(site)!r}")
        lang = name.split("-")[0]
        host = "https://www.agoda.com/ko-kr/" if lang == "ko" else "https://www.agoda.com/en-us/"
        if not (hs.get("agoda") or "").startswith(host):
            fail(f"{name}: agoda hotelSearch host {hs.get('agoda')!r}")
        if not (hs.get("trip") or "").startswith("https://www.trip.com/hotels/list?searchWord="):
            fail(f"{name}: trip hotelSearch {hs.get('trip')!r}")
    src = json.loads((ROOT / "assets" / "hub" / "src" / "booking_sites.json").read_text(encoding="utf-8"))
    if src.get("klook", {}).get("aid") != AID:
        fail("booking_sites.json: klook.aid")
    if src.get("klook", {}).get("approved") is not True:
        fail("booking_sites.json: klook.approved")
    if src.get("trip", {}).get("approved") is not False or src.get("agoda", {}).get("approved") is not False:
        fail("booking_sites.json: trip/agoda.approved 는 승인 전 false")
    # 승인 규칙: hub.js 는 approved===true 인 사이트만 낸다
    hub_js = (ROOT / "assets" / "hub" / "hub.js").read_text(encoding="utf-8")
    for needle in ("siteApproved(\"trip\")", "siteApproved(\"agoda\")", "siteApproved(\"klook\")", '.approved === true'):
        if needle not in hub_js:
            fail(f"hub.js 에 승인 필터 {needle} 가 없다")


MODAL = """() => {
  const d = document.getElementById('bookDlg');
  const a = d ? [...d.querySelectorAll('a.book-opt')].map(x => ({
    site: x.getAttribute('data-bsite'), href: x.getAttribute('href'),
    target: x.getAttribute('target'), rel: x.getAttribute('rel'),
    text: x.innerText.replace(/\\s+/g, ' ').trim(),
    ad: !!x.querySelector('.ad-tag')
  })) : [];
  return {open: d ? d.open : null,
          sub: (document.getElementById('bookDlgSub') || {}).textContent || '',
          note: ((d || {}).querySelector ? (d.querySelector('.book-note') || {}).textContent : '') || '',
          text: d ? d.innerText.replace(/\\s+/g, ' ').trim() : '',
          links: a,
          w: d ? d.getBoundingClientRect().width : 0,
          sw: d ? d.scrollWidth : 0,
          overflow: document.documentElement.scrollWidth - innerWidth};
}"""


def qs(href: str):
    u = urllib.parse.urlparse(href or "")
    return u, urllib.parse.parse_qs(u.query)


def check_spot_modal(tag: str, lang: str, m: dict) -> None:
    check(m["open"] is True, f"[{tag}] 명소 예매 팝업 안 열림")
    links = m["links"]
    check(len(links) == 1 and links[0]["site"] == "klook", f"[{tag}] 명소 팝업 옵션 {links}")
    if not links:
        return
    lk = links[0]
    u, q = qs(lk["href"])
    check("www.klook.com" in lk["href"] and "/activity/" in u.path and q.get("aid") == [AID] and "search/result" not in lk["href"],
          f"[{tag}] 명소 클룩 상품 링크 {lk['href']}")
    check(lk["target"] == "_blank" and lk["rel"] == "noopener noreferrer", f"[{tag}] 명소 링크 속성 {lk}")
    check(lk["ad"] is True, f"[{tag}] 명소 클룩 AD 없음")
    check(NOTE[lang] in m["note"], f"[{tag}] 명소 팝업 제휴 안내 {m['note']!r}")
    check(m["overflow"] == 0 and m["sw"] <= m["w"] + 1, f"[{tag}] 명소 팝업 넘침 {m['overflow']}/{m['sw']}>{m['w']}")


def check_hotel_modal(tag: str, lang: str, m: dict) -> None:
    check(m["open"] is True, f"[{tag}] 숙소 예매 팝업 안 열림")
    links = m["links"]
    # 승인 규칙 #35072 — 승인된 클룩 1곳만. 트립닷컴·아고다는 승인 전이라 절대 안 나온다.
    check([x["site"] for x in links] == ["klook"], f"[{tag}] 숙소 사이트 목록(승인된 클룩만) {[x['site'] for x in links]}")
    check(not any(("trip.com" in (x["href"] or "")) or ("agoda.com" in (x["href"] or "")) for x in links),
          f"[{tag}] 숙소 팝업에 미승인 트립·아고다 링크 {[x['href'] for x in links]}")
    check("트립닷컴" not in m.get("text", "") and "아고다" not in m.get("text", "")
          and "Trip.com" not in m.get("text", "") and "Agoda" not in m.get("text", ""),
          f"[{tag}] 숙소 팝업 글자에 미승인 사이트 이름 {m.get('text', '')!r}")
    for x in links:
        u, q = qs(x["href"])
        check(x["target"] == "_blank" and x["rel"] == "noopener noreferrer", f"[{tag}] 숙소 링크 속성 {x}")
        if x["site"] == "klook":
            check(u.netloc == "www.klook.com" and "/search/result/" in u.path and q.get("aid") == [AID] and q.get("query"),
                  f"[{tag}] 클룩 호텔 검색 링크 {x['href']}")
            check(x["ad"] is True, f"[{tag}] 클룩 호텔 AD 없음 {x}")
    check(NOTE[lang] in m["note"], f"[{tag}] 숙소 팝업 제휴 안내")
    check(m["overflow"] == 0 and m["sw"] <= m["w"] + 1, f"[{tag}] 숙소 팝업 넘침 {m['overflow']}/{m['sw']}>{m['w']}")


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def run_ui(shots: bool) -> None:
    os.environ["LD_LIBRARY_PATH"] = (
        "/workspace/.cache/chromium-sysroot/usr/lib/x86_64-linux-gnu:"
        "/workspace/.libs/usr/lib/x86_64-linux-gnu:" + os.environ.get("LD_LIBRARY_PATH", ""))
    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:  # pragma: no cover
        fail(f"Playwright 를 쓸 수 없다: {exc}")
        return
    port = free_port()
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", port), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    views = [("PC", {"width": 1280, "height": 900}, False), ("M", {"width": 390, "height": 844}, True)]
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(args=["--no-sandbox"])
            shot_lang = {"ko", "en"}
            for lang, country, path in PAGES:
                for vname, vp, mobile in views:
                    if vname == "PC" and not (lang == "ko" and country == "cn"):
                        continue          # PC 는 대표 1화면, 모바일은 4화면 모두
                    tag = f"{lang}/{country}/{vname}"
                    ctx = b.new_context(viewport=vp, is_mobile=mobile, has_touch=mobile)
                    page = ctx.new_page()
                    errs: list[str] = []
                    page.on("pageerror", lambda e: errs.append("pageerror: " + str(e)))
                    page.on("console", lambda m: errs.append("console: " + m.text) if m.type == "error" else None)
                    page.goto(f"http://127.0.0.1:{port}{path}", wait_until="load")
                    page.wait_for_timeout(800)
                    page.click("#tab-4")
                    page.wait_for_timeout(350)
                    page.click("#grpBtns [data-grp=open]")
                    page.wait_for_timeout(450)

                    # A. 카드의 버튼은 모두 같은 라벨
                    labels = page.evaluate("() => [...new Set([...document.querySelectorAll('#spotList .spot-act [data-book]')].map(b => b.textContent.trim()))]")
                    check(labels == [BOOK[lang]], f"[{tag}] 카드 예매 버튼 라벨 {labels}")
                    check(page.locator('#spotList .spot-act a[href*="klook.com"]').count() == 0, f"[{tag}] 카드에 클룩 직접 링크가 남아 있다")

                    # B. 클룩 직결 명소 → 팝업 (숙소 카드도 이제 data-bsites=klook 이라, 클룩 상품이 있는 «명소» id 로 집는다)
                    kd = json.loads((ROOT / "assets" / "hub" / "data" / f"ko-{country}.json").read_text(encoding="utf-8"))
                    kspot = next(p["id"] for p in kd["places"] if p.get("klook") and p.get("group") != "stay")
                    spot = page.locator(f'#spotList .spot[data-id="{kspot}"] .spot-act [data-book]').first
                    check(spot.count() == 1 and spot.inner_text().strip() == BOOK[lang], f"[{tag}] 클룩 명소 예매 버튼")
                    if spot.count():
                        spot.click()
                        page.wait_for_timeout(450)
                        m = page.evaluate(MODAL)
                        check_spot_modal(tag, lang, m)
                        if shots and lang == "ko" and country == "cn" and vname in ("PC", "M"):
                            DL.mkdir(parents=True, exist_ok=True)
                            page.screenshot(path=str(DL / f"book_popup_spot_{'pc' if vname == 'PC' else 'mobile'}.png"))
                        # × 버튼으로 닫기
                        page.click("#bookDlg .dlg-x")
                        page.wait_for_timeout(250)
                        check(page.evaluate("() => document.getElementById('bookDlg').open") is False, f"[{tag}] × 닫기 실패")

                    # 상세 하단 예매 버튼 → 같은 팝업 (스택)
                    page.locator(f'#spotList .spot[data-id="{kspot}"] .spot-name').first.click()
                    page.wait_for_timeout(350)
                    foot = page.evaluate("""() => { const d = document.getElementById('placeDlg');
                        const kids = [...d.querySelectorAll('#placeDlgFoot a, #placeDlgFoot button')].map(e => e.textContent.trim());
                        return {open: d.open, kids: kids,
                                link: d.querySelectorAll('#placeDlgFoot a[href*="klook.com"]').length,
                                book: d.querySelectorAll('#placeDlgFoot [data-book]').length}; }""")
                    check(foot["open"] and foot["book"] == 1 and foot["link"] == 0 and len(foot["kids"]) >= 2
                          and foot["kids"][-2] == BOOK[lang], f"[{tag}] 상세 하단 예매 버튼 {foot}")
                    page.locator("#placeDlgFoot [data-book]").first.click()
                    page.wait_for_timeout(350)
                    check(page.evaluate("() => document.getElementById('bookDlg').open") is True, f"[{tag}] 상세에서 예매 팝업 안 열림")
                    page.keyboard.press("Escape")
                    page.wait_for_timeout(200)
                    check(page.evaluate("() => !document.getElementById('bookDlg').open && document.getElementById('placeDlg').open"),
                          f"[{tag}] Esc: 예매 팝업만 닫히고 상세는 남아야 한다")
                    page.evaluate("() => document.getElementById('placeDlg').close()")
                    page.wait_for_timeout(200)

                    # C. 숙소 → 승인된 클룩 1곳만 (트립닷컴·아고다는 승인 전이라 숨김)
                    page.click('#groupChips [data-topgroup="stay"]')
                    page.wait_for_timeout(450)
                    stay = page.locator('#spotList .spot [data-book]').first
                    check(stay.count() == 1 and stay.inner_text().strip() == BOOK[lang], f"[{tag}] 숙소 예매 버튼")
                    if stay.count():
                        stay.click()
                        page.wait_for_timeout(450)
                        h = page.evaluate(MODAL)
                        check_hotel_modal(tag, lang, h)
                        if shots and lang == "ko" and country == "cn" and vname in ("PC", "M"):
                            page.screenshot(path=str(DL / f"book_popup_hotel_approved_only_{'pc' if vname == 'PC' else 'mobile'}.png"))
                        # 바깥 클릭으로 닫기
                        page.mouse.click(4, 4)
                        page.wait_for_timeout(250)
                        check(page.evaluate("() => document.getElementById('bookDlg').open") is False, f"[{tag}] 바깥 클릭으로 안 닫힘")
                        # Escape 로 닫기
                        stay.click()
                        page.wait_for_timeout(300)
                        page.keyboard.press("Escape")
                        page.wait_for_timeout(250)
                        check(page.evaluate("() => document.getElementById('bookDlg').open") is False, f"[{tag}] Esc 로 안 닫힘")

                    # 페이지 어디에도 미승인 사이트(trip·agoda)를 가리키는 예매 버튼·링크가 없다
                    unapproved = page.evaluate("""() => ({
                        btns: [...document.querySelectorAll('[data-bsites]')]
                            .map(e => e.getAttribute('data-bsites')).filter(s => /trip|agoda/.test(s || '')),
                        links: [...document.querySelectorAll('#panel-4 a[href*="trip.com"], #panel-4 a[href*="agoda.com"]')].length
                    })""")
                    check(not unapproved["btns"] and unapproved["links"] == 0,
                          f"[{tag}] 미승인 트립·아고다 노출 {unapproved}")

                    # D. 플래너(항공·기차): 승인된 사이트 0곳 → 예매 버튼 자체가 없고 빈 팝업도 없다
                    if country == "cn":
                        # 두 도시를 켜야 도시 간 이동(기차·항공) 카드가 나온다
                        page.locator('button[data-city="sh"]').first.click()
                        page.wait_for_timeout(400)
                        page.click("#tab-5")
                        page.wait_for_timeout(600)
                        direct = page.evaluate("() => document.querySelectorAll('#panel-5 a[href*=\"trip.com\"], #panel-5 a[href*=\"klook.com\"], #panel-5 a[href*=\"agoda.com\"]').length")
                        check(direct == 0, f"[{tag}] 플래너에 직접 예약 링크가 남아 있다 {direct}")
                        jb = page.locator("#panel-5 [data-book]")
                        check(jb.count() == 0, f"[{tag}] 미승인 트립 예매 버튼이 플래너에 남아 있다 {jb.count()}")
                        # 항공·기차 정보 줄 자체는 그대로 있다(버튼만 없음)
                        rows = page.evaluate("() => document.querySelectorAll('#panel-5 .row, #panel-5 .planitem, #panel-5 .fltbox').length")
                        check(rows >= 1, f"[{tag}] 플래너 항공·기차 정보 {rows}")
                        # 빈 예매 팝업이 뜨지 않는지: data-book 이 없으니 열 것도 없다
                        check(page.evaluate("() => !document.getElementById('bookDlg').open"), f"[{tag}] 플래너에서 빈 예매 팝업")
                        # 카드의 클룩 승인 예매는 그대로 동작한다(04 탭으로 돌아와도 숙소 예매 버튼 있음)
                        page.click("#tab-4")
                        page.wait_for_timeout(400)
                        check(page.locator('#spotList .spot [data-book]').count() >= 1, f"[{tag}] 04 탭 복귀 뒤 승인 예매 버튼")

                    check(len(errs) == 0, f"[{tag}] 콘솔·페이지 에러 {errs[:3]}")
                    ctx.close()
            b.close()
    finally:
        httpd.shutdown()
        httpd.server_close()


def main() -> int:
    check_data()
    run_ui("--shots" in sys.argv)
    if FAILS:
        print("FAIL")
        for f in FAILS:
            print(" -", f)
        return 1
    print("OK — 예매 공통 버튼 · 사이트 선택 팝업 · 제휴 파라미터 검증 통과")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
