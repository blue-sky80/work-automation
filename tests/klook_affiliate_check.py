#!/usr/bin/env python3
"""클룩 제휴 링크(AID 147698)와 대가성 문구를 허브 4종에서 검증한다.

    python3 tests/klook_affiliate_check.py            # 데이터·파일 + 화면(Playwright)
    python3 tests/klook_affiliate_check.py --static   # 파일만

검사 항목
  A. 데이터: 네 벌(ko/en × cn/jp)의 affiliate.klook 에 aid=147698 과 언어별 검색 URL·도시 링크
  B. 화면: 티켓 탭의 클룩 카드가 한·영 모두 뜨고, 그 안의 모든 링크에 aid=147698 이 붙는지
     (장소 카드·상세의 ‘예매’ 버튼 → 사이트 선택 팝업의 클룩 링크도 같은 규칙), 도시 링크는 선택한 도시를 따라가는지
  C. 대가성 문구(표시광고법·FTC)가 티켓 탭 카드·장소 상세·페이지 하단에 한·영 모두 있는지
  D. 390px 화면에서 가로 넘침·콘솔 에러가 없는지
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
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AID = "147698"

DATA = ["ko-cn", "ko-jp", "en-cn", "en-jp"]
PAGES = [
    ("/apps/global/", "ko"),
    ("/apps/global/?c=jp", "ko"),
    ("/en/apps/global/", "en"),
    ("/en/apps/global/?c=jp", "en"),
]
NOTE = {
    "ko": "이 링크를 통해 예약하시면 운영자에게 소정의 제휴 수수료가 지급됩니다.",
    "en": "If you book through this link, the operator receives a small affiliate commission.",
}
BOOK_NOTE = {
    "ko": "일부 링크는 제휴 수수료를 받을 수 있습니다(구매 가격 동일).",
    "en": "Some links may earn a commission at no extra cost to you.",
}

FAILS: list[str] = []


def fail(msg: str) -> None:
    FAILS.append(msg)


# ---------------------------------------------------------------- A. data/files
def check_data() -> None:
    for name in DATA:
        d = json.loads((ROOT / "assets" / "hub" / "data" / f"{name}.json").read_text(encoding="utf-8"))
        kl = (d.get("affiliate") or {}).get("klook") or {}
        if kl.get("aid") != AID:
            fail(f"{name}: affiliate.klook.aid={kl.get('aid')!r}")
        lang = name.split("-")[0]
        host = "https://www.klook.com/ko/" if lang == "ko" else "https://www.klook.com/en-US/"
        if not (kl.get("search") or "").startswith(host + "search/result/?query="):
            fail(f"{name}: search URL {kl.get('search')!r}")
        want = [c["key"] for c in d["cities"]]
        got = list((kl.get("city") or {}).keys())
        if want != got:
            fail(f"{name}: city links {got} != {want}")
        for k, u in (kl.get("city") or {}).items():
            if not u.startswith(host + "search/result/?query="):
                fail(f"{name}: city {k} {u!r}")

    js = (ROOT / "assets" / "hub" / "hub.js").read_text(encoding="utf-8")
    for needle in ('"aid=" + encodeURIComponent', "klookPlaceUrl", "klookCityUrl", "T.aff.note"):
        if needle not in js:
            fail(f"hub.js 에 {needle} 가 없다")

    # 장소별 클룩 링크 — 실제 상품이 확인된 장소만 상품 상세 페이지로, 나머지는 링크 없음
    products_path = ROOT / "assets" / "hub" / "src" / "klook_products.json"
    if not products_path.exists():
        fail("assets/hub/src/klook_products.json 이 없다")
    else:
        products = json.loads(products_path.read_text(encoding="utf-8"))
        if not products:
            fail("klook_products.json 이 비어 있다")
        for pid, row in products.items():
            for lang in ("ko", "en"):
                url = (row or {}).get(lang) or ""
                host = "https://www.klook.com/ko/" if lang == "ko" else "https://www.klook.com/en-US/"
                if not url.startswith(host) or "/activity/" not in url and "/hotels/detail/" not in url:
                    fail(f"klook_products {pid}:{lang} 상품 URL 이 아니다 {url!r}")
                if "search/result" in url or "aid=" in url:
                    fail(f"klook_products {pid}:{lang} 검색 URL 이거나 aid 가 미리 붙어 있다 {url!r}")
        for name in DATA:
            d = json.loads((ROOT / "assets" / "hub" / "data" / f"{name}.json").read_text(encoding="utf-8"))
            lang = name.split("-")[0]
            attached = {p["id"] for p in d["places"] if p.get("klook")}
            ids = {p["id"] for p in d["places"]}
            want = {pid for pid in products if pid in ids and (products[pid] or {}).get(lang)}
            if attached != want:
                fail(f"{name}: klook 이 붙은 장소 {len(attached)}곳 != 매핑 {len(want)}곳")
            for p in d["places"]:
                if p.get("klook") and p["klook"] != products.get(p["id"], {}).get(lang):
                    fail(f"{name}: {p['id']} klook URL 불일치 {p.get('klook')!r}")
    for lang, note in NOTE.items():
        if note not in js:
            fail(f"hub.js 에 {lang} 대가성 문구가 없다")

    # 사이트 소개·개인정보 페이지도 제휴 사실을 밝히고 있는지
    for page, word in (("about/index.html", "제휴"), ("en/about/index.html", "affiliate"),
                       ("privacy/index.html", "제휴"), ("en/privacy/index.html", "affiliate")):
        text = (ROOT / page).read_text(encoding="utf-8").lower()
        if word.lower() not in text:
            fail(f"{page} 에 {word} 안내가 없다")

    # 통합 미니앱(앱 안 화면)도 같은 페이지·같은 데이터를 쓰는지
    mini = ROOT.parent / "mini-apps" / "global-hub" / "index.html"
    if not mini.exists():
        fail("통합 미니앱 페이지가 없다: mini-apps/global-hub/index.html")
    else:
        page = mini.read_text(encoding="utf-8")
        for needle in ('"klook":{"aid":"147698"', "klookPlaceBlock", "klookCityUrl", NOTE["ko"], NOTE["en"]):
            if needle not in page:
                fail(f"통합 미니앱 페이지에 {needle} 가 없다")


# ---------------------------------------------------------------- B/C/D. 화면
MEASURE = """() => {
  const txt = el => el ? el.innerText.replace(/\\s+/g, ' ').trim() : null;
  const card = document.querySelector('#klookCard');
  const klinks = card ? Array.from(card.querySelectorAll('a')).map(a => a.getAttribute('href')) : [];
  const all = Array.from(document.querySelectorAll('a[href*="klook.com"]')).map(a => a.getAttribute('href'));
  /* the Klook card follows the cities switched on, so count those */
  const cities = Array.from(document.querySelectorAll('#rgSwitch [data-city][aria-pressed="true"]'))
      .map(b => b.getAttribute('data-city')).filter(k => k !== '*');
  return {
    card: txt(card),
    klink: klinks,
    allKlook: all,
    cities: cities,
    footer: txt(document.querySelector('.sitefoot')),
    overflow: document.documentElement.scrollWidth - innerWidth
  };
}"""

DIALOG = """() => {
  const dlg = document.querySelector('#placeDlg');
  const book = dlg.querySelector('#placeDlgFoot [data-book]');
  const link = dlg.querySelector('a[href*="klook.com"]');
  return {
    open: dlg.hasAttribute('open'),
    book: book ? book.innerText.trim() : null,
    href: link ? link.getAttribute('href') : null,
    body: dlg.querySelector('#placeDlgBody').innerText.replace(/\\s+/g, ' ').trim()
  };
}"""

BOOKDLG = """() => {
  const d = document.querySelector('#bookDlg');
  const link = d.querySelector('a.book-opt[data-bsite="klook"]');
  return {
    open: d.hasAttribute('open'),
    href: link ? link.getAttribute('href') : null,
    label: link ? link.innerText.replace(/\\s+/g, ' ').trim() : null,
    note: (d.querySelector('.book-note') || {}).textContent || '',
    all: [...d.querySelectorAll('a.book-opt')].map(a => a.getAttribute('href'))
  };
}"""


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def run_ui() -> None:
    os.environ["LD_LIBRARY_PATH"] = (
        "/workspace/.cache/chromium-sysroot/usr/lib/x86_64-linux-gnu:"
        "/workspace/.libs/usr/lib/x86_64-linux-gnu:" + os.environ.get("LD_LIBRARY_PATH", "")
    )
    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:  # pragma: no cover
        fail(f"Playwright 를 쓸 수 없다: {exc}")
        return

    port = free_port()
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.ThreadingTCPServer(
        ("127.0.0.1", port), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            for path, lang in PAGES:
                ctx = b.new_context(viewport={"width": 390, "height": 900})
                page = ctx.new_page()
                errs: list[str] = []
                page.on("pageerror", lambda e: errs.append(str(e)))
                page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
                page.goto(f"http://127.0.0.1:{port}{path}", wait_until="load")
                page.wait_for_timeout(600)
                page.click("#tab-4")
                page.wait_for_timeout(400)
                d = page.evaluate(MEASURE)
                name = path.strip("/")

                if not d["card"]:
                    fail(f"{name}: 티켓 탭에 클룩 카드가 없다")
                if d["card"] and NOTE[lang] not in d["card"]:
                    fail(f"{name}: 클룩 카드에 대가성 문구가 없다")
                if NOTE[lang] not in (d["footer"] or ""):
                    fail(f"{name}: 페이지 하단에 대가성 문구가 없다")
                if ("AD" not in (d["card"] or "")):
                    fail(f"{name}: 클룩 카드에 AD 표시가 없다")
                if not d["klink"]:
                    fail(f"{name}: 클룩 카드에 도시 링크가 없다")
                if len(d["klink"]) != len(d["cities"]):
                    fail(f"{name}: 도시 링크 {len(d['klink'])}개 != 도시 {len(d['cities'])}개")
                for href in d["allKlook"]:
                    if f"aid={AID}" not in (href or ""):
                        fail(f"{name}: aid 없는 클룩 링크 {href}")
                if d["overflow"] > 0:
                    fail(f"{name}: 390px 가로 넘침 {d['overflow']}px")
                if errs:
                    fail(f"{name}: 콘솔 에러 {errs[:2]}")

                # 장소의 예매 버튼 — 장소 목록은 그룹별로 접혀 있으니 먼저 모두 펼친다
                page.click("#grpBtns [data-grp=open]")
                page.wait_for_timeout(250)
                # 실제 클룩 상품이 확인된 장소: 카드는 예매 버튼, 상세 → 예매 팝업 → 클룩 상품 상세 페이지
                opener = page.query_selector('#spotList .spot:has(.spot-act [data-bsites="klook"]) [data-open]')
                if not opener:
                    fail(f"{name}: 클룩 상품이 연결된 장소 카드에 예매 버튼이 없다")
                else:
                    card_links = page.evaluate("""(el) => el.closest('.spot').querySelectorAll('.spot-act a[href*="klook.com"]').length""", opener)
                    if card_links:
                        fail(f"{name}: 장소 카드에 클룩 직접 링크가 남아 있다")
                    opener.click()
                    page.wait_for_timeout(350)
                    dlg = page.evaluate(DIALOG)
                    if not dlg["open"]:
                        fail(f"{name}: 장소 상세가 열리지 않았다")
                    if dlg["href"]:
                        fail(f"{name}: 장소 상세에 클룩 직접 링크가 남아 있다 {dlg['href']}")
                    if not dlg["book"]:
                        fail(f"{name}: 장소 상세에 예매 버튼이 없다")
                    else:
                        page.locator("#placeDlgFoot [data-book]").first.click()
                        page.wait_for_timeout(350)
                        bd = page.evaluate(BOOKDLG)
                        if not bd["open"]:
                            fail(f"{name}: 예매 버튼을 눌러도 사이트 선택 팝업이 안 열린다")
                        if not bd["href"]:
                            fail(f"{name}: 예매 팝업에 클룩 링크가 없다")
                        elif f"aid={AID}" not in bd["href"]:
                            fail(f"{name}: 예매 팝업 클룩 링크에 aid 가 없다 {bd['href']}")
                        elif "/activity/" not in bd["href"] or "search/result" in bd["href"]:
                            fail(f"{name}: 예매 팝업 클룩 링크가 상품 URL 이 아니다 {bd['href']}")
                        elif "AD" not in (bd["label"] or ""):
                            fail(f"{name}: 예매 팝업 클룩 링크에 AD 표시가 없다 {bd['label']}")
                        if BOOK_NOTE[lang] not in (bd["note"] or ""):
                            fail(f"{name}: 예매 팝업에 제휴 안내가 없다 {bd['note']!r}")
                        page.keyboard.press("Escape")
                        page.wait_for_timeout(200)
                    page.evaluate("() => document.getElementById('placeDlg').close()")
                    page.wait_for_timeout(200)
                # 클룩 상품이 없는 명소: 카드에도 상세에도 예매 버튼·클룩 링크가 없어야 한다
                plain = page.query_selector('#spotList .spot:not(:has(.spot-act [data-book])) [data-open]')
                if not plain:
                    fail(f"{name}: 예매 버튼 없는 장소 카드가 없다")
                else:
                    has_card_link = page.evaluate("""(el) => !!el.closest('.spot').querySelector('.spot-act a[href*="klook.com"], .spot-act [data-book]')""", plain)
                    plain.click()
                    page.wait_for_timeout(350)
                    dlg = page.evaluate(DIALOG)
                    if has_card_link or dlg["href"] or dlg["book"]:
                        fail(f"{name}: 클룩 상품 없는 명소에 예매 버튼·클룩 링크가 남아 있다 {dlg}")
                    if NOTE[lang] in (dlg["body"] or ""):
                        fail(f"{name}: 클룩 상품 없는 장소 상세에 대가성 문구가 남아 있다")
                    page.evaluate("() => document.getElementById('placeDlg').close()")
                ctx.close()
            b.close()
    finally:
        httpd.shutdown()
        httpd.server_close()


def main() -> int:
    check_data()
    if "--static" not in sys.argv:
        run_ui()
    if FAILS:
        print("FAIL")
        for f in FAILS:
            print(" -", f)
        return 1
    print("OK — 클룩 AID 147698 연결과 한·영 대가성 문구 확인")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
