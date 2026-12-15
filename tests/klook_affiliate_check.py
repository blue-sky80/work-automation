#!/usr/bin/env python3
"""클룩 제휴 링크(AID 147698)와 대가성 문구를 허브 4종에서 검증한다.

    python3 tests/klook_affiliate_check.py            # 데이터·파일 + 화면(Playwright)
    python3 tests/klook_affiliate_check.py --static   # 파일만

검사 항목
  A. 데이터: 네 벌(ko/en × cn/jp)의 affiliate.klook 에 aid=147698 과 언어별 검색 URL·도시 링크
  B. 화면: 티켓 탭의 클룩 카드가 한·영 모두 뜨고, 그 안의 모든 링크에 aid=147698 이 붙는지
     (장소 상세의 ‘클룩에서 찾기’도 같은 규칙), 도시 링크는 선택한 도시를 따라가는지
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
    ("/apps/china/xian-shanghai/", "ko"),
    ("/apps/japan/kagoshima/", "ko"),
    ("/en/apps/china/xian-shanghai/", "en"),
    ("/en/apps/japan/kagoshima/", "en"),
]
NOTE = {
    "ko": "이 링크를 통해 예약하시면 운영자에게 소정의 제휴 수수료가 지급됩니다.",
    "en": "If you book through this link, the operator receives a small affiliate commission.",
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
  const link = dlg.querySelector('a[href*="klook.com"]');
  return {
    open: dlg.hasAttribute('open'),
    href: link ? link.getAttribute('href') : null,
    label: link ? link.innerText.trim() : null,
    body: dlg.querySelector('#placeDlgBody').innerText.replace(/\\s+/g, ' ').trim()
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

                # 장소 상세의 클룩 버튼 — 장소 목록은 그룹별로 접혀 있으니 먼저 모두 펼친다
                page.click("#grpBtns [data-grp=open]")
                page.wait_for_timeout(250)
                opener = page.query_selector("#spotList [data-open]")
                if not opener:
                    fail(f"{name}: 장소 카드가 없다")
                else:
                    opener.click()
                    page.wait_for_timeout(350)
                    dlg = page.evaluate(DIALOG)
                    if not dlg["open"]:
                        fail(f"{name}: 장소 상세가 열리지 않았다")
                    if not dlg["href"]:
                        fail(f"{name}: 장소 상세에 클룩 링크가 없다")
                    elif f"aid={AID}" not in dlg["href"]:
                        fail(f"{name}: 장소 상세 클룩 링크에 aid 가 없다 {dlg['href']}")
                    elif "search/result/?query=" not in dlg["href"]:
                        fail(f"{name}: 장소 상세 클룩 링크가 검색 URL 이 아니다 {dlg['href']}")
                    if NOTE[lang] not in (dlg["body"] or ""):
                        fail(f"{name}: 장소 상세에 대가성 문구가 없다")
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
