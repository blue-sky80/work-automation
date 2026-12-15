#!/usr/bin/env python3
"""Airalo eSIM 제휴 링크(Impact 계정 8439579)가 허브 02 탭과 eSIM 가이드에 연결됐는지 검증한다.

    python3 tests/esim_affiliate_check.py            # 데이터·파일 + 화면(Playwright) + 스크린샷
    python3 tests/esim_affiliate_check.py --static   # 파일만
    python3 tests/esim_affiliate_check.py --shots    # 화면 + 스크린샷만 다시

검사 항목
  A. 데이터: 네 벌(ko/en × cn/jp)의 affiliate.esim 에 계정 8439579 링크, 국가별 링크, 코드 NEWTOAIRALO15
  B. 화면: 02 체크리스트 맨 위 eSIM 카드 — AD 배지, 대가성 문구, rel="noopener sponsored",
     중국 허브는 중국 eSIM(딥링크)·일본 허브는 일본 eSIM 링크, 15% 할인 링크
  C. 가이드: 중국 g-esim·sh-g-esim, 일본 g-pay (한·영) 본문에 같은 카드
  D. 390px·1280px: 가로 넘침 없음, 콘솔 에러 없음. 스크린샷은 reports/airalo/ 아래에 남긴다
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
SHOTS = ROOT.parent / "reports" / "airalo"
ACCOUNT = "8439579"
CODE = "NEWTOAIRALO15"
CN_U = "https://airalo.pxf.io/c/8439579/1818044/15608?u=https%3A%2F%2Fwww.airalo.com%2Fchina-esim"
JP_U = "https://airalo.pxf.io/c/8439579/1386718/15608"
PROMO = "https://airalo.pxf.io/c/8439579/2071037/15608"

DATA = ["ko-cn", "ko-jp", "en-cn", "en-jp"]
PAGES = [
    ("/apps/china/xian-shanghai/", "ko", "cn"),
    ("/apps/japan/kagoshima/", "ko", "jp"),
    ("/en/apps/china/xian-shanghai/", "en", "cn"),
    ("/en/apps/japan/kagoshima/", "en", "jp"),
]
GUIDE_PAGES = [
    "apps/china/xian-shanghai/guides/g-esim/index.html",
    "apps/china/xian-shanghai/guides/sh-g-esim/index.html",
    "apps/japan/kagoshima/guides/g-pay/index.html",
    "en/apps/china/xian-shanghai/guides/g-esim/index.html",
    "en/apps/china/xian-shanghai/guides/sh-g-esim/index.html",
    "en/apps/japan/kagoshima/guides/g-pay/index.html",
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
        es = (d.get("affiliate") or {}).get("esim") or {}
        country = name.split("-")[1]
        want = CN_U if country == "cn" else JP_U
        if es.get("u") != want:
            fail(f"{name}: affiliate.esim.u={es.get('u')!r}")
        if es.get("promo") != PROMO:
            fail(f"{name}: affiliate.esim.promo={es.get('promo')!r}")
        if es.get("code") != CODE:
            fail(f"{name}: affiliate.esim.code={es.get('code')!r}")
        if ACCOUNT not in (es.get("u") or ""):
            fail(f"{name}: 계정 {ACCOUNT} 이 링크에 없다")

    js = (ROOT / "assets" / "hub" / "hub.js").read_text(encoding="utf-8")
    for needle in ("function esimCard", "esimCard() + (D.checklist", "rel=\"noopener sponsored\""):
        if needle not in js:
            fail(f"hub.js 에 {needle} 가 없다")
    css = (ROOT / "assets" / "hub" / "hub.css").read_text(encoding="utf-8")
    for needle in (".esim-ad{", ".esim-bd{", ".esim-cta{"):
        if needle not in css:
            fail(f"hub.css 에 {needle} 가 없다")

    for page in GUIDE_PAGES:
        s = (ROOT / page).read_text(encoding="utf-8")
        if 'class="esim-ad"' not in s:
            fail(f"{page}: eSIM 카드가 없다")
            continue
        if 'rel="noopener sponsored"' not in s:
            fail(f"{page}: sponsored 표기가 없다")
        if CODE not in s:
            fail(f"{page}: 할인 코드 안내가 없다")
        lang = "en" if page.startswith("en/") else "ko"
        if NOTE[lang] not in s:
            fail(f"{page}: 대가성 문구가 없다")

    # 다른 가이드에는 카드가 붙지 않았는지(범위를 넘지 않았는지)
    for region in ("apps/china/xian-shanghai/guides", "apps/japan/kagoshima/guides",
                   "en/apps/china/xian-shanghai/guides", "en/apps/japan/kagoshima/guides"):
        for p in (ROOT / region).glob("*/index.html"):
            has = 'class="esim-ad"' in p.read_text(encoding="utf-8")
            want = str(p.relative_to(ROOT)) in GUIDE_PAGES
            if has != want:
                fail(f"{p.relative_to(ROOT)}: 카드 {has} (기대 {want})")

    # 통합 미니앱도 같은 카드·같은 링크를 쓰는지
    mini = ROOT.parent / "mini-apps" / "global-hub" / "index.html"
    if not mini.exists():
        fail("통합 미니앱 페이지가 없다")
    else:
        s = mini.read_text(encoding="utf-8")
        for needle in ("function esimCard", CN_U, JP_U, CODE):
            if needle not in s:
                fail(f"통합 미니앱에 {needle[:40]} 가 없다")


# ---------------------------------------------------------------- B/D. 화면
MEASURE = """() => {
  const txt = el => el ? el.innerText.replace(/\\s+/g, ' ').trim() : null;
  const card = document.querySelector('#ckList .esim-ad');
  const links = card ? Array.from(card.querySelectorAll('a')).map(a => ({
      href: a.getAttribute('href'), rel: a.getAttribute('rel') })) : [];
  const box = card ? card.getBoundingClientRect() : null;
  return {
    card: txt(card),
    links: links,
    top: box ? Math.round(box.top) : null,
    width: box ? Math.round(box.width) : null,
    firstGroup: txt(document.querySelector('#ckList .ckgrp')),
    items: document.querySelectorAll('#ckList .ckitem').length,
    overflow: document.documentElement.scrollWidth - innerWidth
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

    SHOTS.mkdir(parents=True, exist_ok=True)
    port = free_port()
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.ThreadingTCPServer(
        ("127.0.0.1", port), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            for path, lang, country in PAGES:
                name = path.strip("/").replace("/", "_")
                want_u = CN_U if country == "cn" else JP_U
                for width, tag in ((390, "m390"), (1280, "d1280")):
                    ctx = b.new_context(viewport={"width": width, "height": 900 if width == 390 else 1000})
                    page = ctx.new_page()
                    errs: list[str] = []
                    page.on("pageerror", lambda e: errs.append(str(e)))
                    page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
                    page.goto(f"http://127.0.0.1:{port}{path}", wait_until="load")
                    page.wait_for_timeout(700)
                    page.click("#tab-2")
                    page.wait_for_timeout(500)
                    d = page.evaluate(MEASURE)
                    label = f"{name} {tag}"

                    if not d["card"]:
                        fail(f"{label}: 02 탭에 eSIM 카드가 없다")
                    else:
                        if "AD" not in d["card"]:
                            fail(f"{label}: AD 배지가 없다")
                        if NOTE[lang] not in d["card"]:
                            fail(f"{label}: 대가성 문구가 없다")
                        if CODE not in d["card"]:
                            fail(f"{label}: 할인 코드가 없다")
                        hrefs = [l["href"] for l in d["links"]]
                        if want_u not in hrefs:
                            fail(f"{label}: 국가 링크 {want_u} 가 없다 ({hrefs})")
                        if PROMO not in hrefs:
                            fail(f"{label}: 15% 할인 링크가 없다 ({hrefs})")
                        for l in d["links"]:
                            if "sponsored" not in (l["rel"] or ""):
                                fail(f"{label}: sponsored 없는 링크 {l['href']}")
                        if not d["items"]:
                            fail(f"{label}: 체크리스트 항목이 사라졌다")
                    if d["overflow"] > 0:
                        fail(f"{label}: 가로 넘침 {d['overflow']}px")
                    if errs:
                        fail(f"{label}: 콘솔 에러 {errs[:2]}")

                    # 카드가 보이도록 체크리스트로 스크롤한 뒤 촬영(상단 고정 바에 가리지 않게)
                    if d["card"]:
                        page.evaluate("document.querySelector('#ckList .esim-ad').scrollIntoView({block:'center'})")
                        page.wait_for_timeout(350)
                        page.screenshot(path=str(SHOTS / f"hub_{name}_{tag}.png"))
                    ctx.close()

            # 가이드 페이지 — 카드 위치와 레이아웃
            for rel in GUIDE_PAGES:
                lang = "en" if rel.startswith("en/") else "ko"
                name = rel.replace("/index.html", "").replace("/", "_")
                for width, tag in ((390, "m390"), (1280, "d1280")):
                    ctx = b.new_context(viewport={"width": width, "height": 900 if width == 390 else 1000})
                    page = ctx.new_page()
                    errs: list[str] = []
                    page.on("pageerror", lambda e: errs.append(str(e)))
                    page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
                    page.goto(f"http://127.0.0.1:{port}/{rel}", wait_until="load")
                    page.wait_for_timeout(500)
                    d = page.evaluate("""() => {
                      const card = document.querySelector('article .esim-ad');
                      const r = card ? card.getBoundingClientRect() : null;
                      return {
                        text: card ? card.innerText.replace(/\\s+/g,' ').trim() : null,
                        links: card ? Array.from(card.querySelectorAll('a')).map(a => a.getAttribute('rel')) : [],
                        w: r ? Math.round(r.width) : null,
                        overflow: document.documentElement.scrollWidth - innerWidth
                      };
                    }""")
                    label = f"{name} {tag}"
                    if not d["text"]:
                        fail(f"{label}: eSIM 카드가 없다")
                    else:
                        if NOTE[lang] not in d["text"]:
                            fail(f"{label}: 대가성 문구가 없다")
                        if CODE not in d["text"]:
                            fail(f"{label}: 할인 코드가 없다")
                        for relattr in d["links"]:
                            if "sponsored" not in (relattr or ""):
                                fail(f"{label}: sponsored 없는 링크")
                    if d["overflow"] > 0:
                        fail(f"{label}: 가로 넘침 {d['overflow']}px")
                    if errs:
                        fail(f"{label}: 콘솔 에러 {errs[:2]}")
                    if d["text"]:
                        page.evaluate("document.querySelector('article .esim-ad').scrollIntoView({block:'center'})")
                        page.wait_for_timeout(300)
                        page.screenshot(path=str(SHOTS / f"guide_{name}_{tag}.png"))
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
    print(f"OK — Airalo eSIM 카드(계정 {ACCOUNT}) 가 허브 4종·가이드 6편에 연결됨")
    print(f"     스크린샷: {SHOTS}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
