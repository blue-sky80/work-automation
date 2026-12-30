#!/usr/bin/env python3
"""통합 예매 버튼·사이트 선택 팝업 점검 (v2.10.0, 2026-12-30 요청 #34824).

동만 님 요청: "트립예약이라고 하지 말고 예매버튼을 만들고 클릭하면 구매할수 있는사이트를
표시하고 사이트를 선택하면 이동이 되도록 해줘" · "문제가 안되도록 꼼꼼허게 체크해줘"

검사 항목
  A. 사이트별 이름이 박힌 예매 버튼이 남아 있지 않다 — 카드·상세의 버튼은 모두 ‘예매’(Book)
  B. 명소(클룩 직결 상품): 예매 → 팝업에 클룩 1곳(상품 URL · aid=147698 · AD · _blank ·
     noopener noreferrer) + 하단 제휴 안내 1줄. 버튼 하나만 있는 곳도 팝업을 거친다.
  C. 숙소: 예매 → 팝업에 트립닷컴·아고다·클룩 호텔 검색 3곳. 승인 전인 트립·아고다에는
     가짜 제휴 파라미터·AD 표시가 없고, 클룩만 aid=147698·AD 가 붙는다.
  D. 항공·기차(플래너): 트립닷컴 직접 링크가 사라지고 예매 → 팝업(트립닷컴)만 남는다.
  E. 팝업은 × 버튼 · Escape · 바깥 클릭으로 닫히고, PC(1280)·모바일(390) 가로 넘침 0px,
     콘솔·페이지 에러 0.
  F. 데이터: 네 벌(ko/en × cn/jp) affiliate 에 trip·agoda·hotelSearch 중앙 설정이 들어 있다.

    python3 tests/book_selector_check.py            # 검사만
    python3 tests/book_selector_check.py --shots    # + downloads/book_popup_*.png 4장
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
        if trip.get("allianceid") != "" or trip.get("sid") != "fieldnote-hub":
            fail(f"{name}: affiliate.trip 승인 전 값이 아니다 {trip}")
        if agoda.get("extra") != "":
            fail(f"{name}: affiliate.agoda.extra 승인 전 값이 아니다 {agoda}")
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
    check([x["site"] for x in links] == ["trip", "agoda", "klook"], f"[{tag}] 숙소 사이트 목록 {[x['site'] for x in links]}")
    for x in links:
        u, q = qs(x["href"])
        check(x["target"] == "_blank" and x["rel"] == "noopener noreferrer", f"[{tag}] 숙소 링크 속성 {x}")
        if x["site"] == "trip":
            check(u.netloc == "www.trip.com" and u.path == "/hotels/list" and q.get("searchWord"), f"[{tag}] 트립 호텔 링크 {x['href']}")
            check("allianceid" not in q and set(q) <= {"searchWord", "sid"}, f"[{tag}] 트립 가짜 제휴 파라미터 {x['href']}")
            check(x["ad"] is False, f"[{tag}] 트립(미승인)에 AD 표시 {x}")
        elif x["site"] == "agoda":
            check(u.netloc == "www.agoda.com" and q.get("textToSearch"), f"[{tag}] 아고다 호텔 링크 {x['href']}")
            check(set(q) <= {"textToSearch"}, f"[{tag}] 아고다 가짜 제휴 파라미터 {x['href']}")
            check(x["ad"] is False, f"[{tag}] 아고다(미승인)에 AD 표시 {x}")
        elif x["site"] == "klook":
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

                    # B. 클룩 직결 명소 → 팝업
                    spot = page.locator('#spotList .spot:has(.spot-act [data-bsites="klook"]) [data-book]').first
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
                    page.locator('#spotList .spot:has(.spot-act [data-bsites="klook"]) .spot-name').first.click()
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

                    # C. 숙소 → 3곳 팝업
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
                            page.screenshot(path=str(DL / f"book_popup_hotel_{'pc' if vname == 'PC' else 'mobile'}.png"))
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

                    # D. 플래너(항공·기차): 직접 링크 없이 예매 → 팝업(트립닷컴)
                    if country == "cn":
                        # 두 도시를 켜야 도시 간 이동(기차·항공) 카드가 나온다
                        page.locator('button[data-city="sh"]').first.click()
                        page.wait_for_timeout(400)
                        page.click("#tab-5")
                        page.wait_for_timeout(600)
                        direct = page.evaluate("() => document.querySelectorAll('#panel-5 a[href*=\"trip.com\"], #panel-5 a[href*=\"klook.com\"], #panel-5 a[href*=\"agoda.com\"]').length")
                        check(direct == 0, f"[{tag}] 플래너에 직접 예약 링크가 남아 있다 {direct}")
                        jb = page.locator("#panel-5 [data-book]")
                        check(jb.count() >= 2, f"[{tag}] 플래너 예매 버튼 {jb.count()}")
                        check(set(jb.evaluate_all("els => els.map(e => e.textContent.trim())")) == {BOOK[lang]},
                              f"[{tag}] 플래너 버튼 라벨 {jb.evaluate_all('els => els.map(e => e.textContent.trim())')}")
                        if jb.count():
                            kinds = jb.evaluate_all("els => els.map(e => e.getAttribute('data-bkind'))")
                            check("flight" in kinds and "train" in kinds, f"[{tag}] 플래너 항공·기차 버튼 {kinds}")
                            jb.first.click()
                            page.wait_for_timeout(350)
                            j = page.evaluate(MODAL)
                            check(j["open"] and len(j["links"]) == 1 and j["links"][0]["site"] == "trip", f"[{tag}] 플래너 팝업 {j['links']}")
                            if j["links"]:
                                u, q = qs(j["links"][0]["href"])
                                check(u.netloc == "www.trip.com" and ("/flights/" in u.path or "/trains/" in u.path)
                                      and "allianceid" not in q and NOTE[lang] in j["note"], f"[{tag}] 플래너 팝업 트립 링크 {j['links'][0]['href']}")
                            page.keyboard.press("Escape")
                            page.wait_for_timeout(200)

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
