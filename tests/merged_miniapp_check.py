#!/usr/bin/env python3
"""통합 미니앱(중국+일본 한 개)이 한 페이지에서 두 나라를 모두 여는지 확인한다.

2026-12-11에 두 미니앱(중국 9bc2bc88…, 일본 ba76e2a2…)을 하나로 합치면서,
중국 미니앱 페이지(mini-apps/global-hub/index.html)가
  - <title>에 두 나라 이름과 합계(장소·가이드 수)를 달고,
  - 상단 국가 토글로 중국 ↔ 일본을 새로고침 없이 오가며,
  - 두 나라의 저장값(fn.hub.cn.* / fn.hub.jp.*)을 같은 페이지에서 각각 읽는지
를 네트워크를 끊은 상태(앱과 같은 조건)에서 본다.
"""
from __future__ import annotations

import functools, http.server, json, os, socketserver, sys, threading
from pathlib import Path

os.environ["LD_LIBRARY_PATH"] = (
    "/workspace/.cache/chromium-sysroot/usr/lib/x86_64-linux-gnu:"
    "/workspace/.libs/usr/lib/x86_64-linux-gnu:" + os.environ.get("LD_LIBRARY_PATH", "")
)
from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = Path("/workspace")
PAGE = "mini-apps/global-hub/index.html"
PORT = 8798


def expected_title() -> str:
    """The page name is built from the two data files, and a guide is added every
    morning, so the expected name is read from the data rather than written here."""
    data = ROOT / "repo/assets/hub/data"
    cn = json.loads((data / "ko-cn.json").read_text(encoding="utf-8"))
    jp = json.loads((data / "ko-jp.json").read_text(encoding="utf-8"))
    kr = json.loads((data / "ko-kr.json").read_text(encoding="utf-8"))
    return (f"중국·일본·한국 여행·출장 허브 — {len(cn['places']) + len(jp['places']) + len(kr['places'])}곳 · "
            f"가이드 {len(cn['guides']) + len(jp['guides']) + len(kr['guides'])}편")


TITLE = expected_title()

# the merged page keeps one namespace per country in the same mini-app storage
SEED = {
    "fn.hub.cn.ko.tab": "2",
    "fn.hub.cn.ko.days": "3",
    "fn.hub.cn.ko.budget": json.dumps({"hotel": 450, "food": 180, "move": 40, "airport": 16, "people": 2, "nights": 2}),
    "fn.hub.jp.ko.country": "jp",
    "fn.hub.jp.ko.tab": "2",
    "fn.hub.jp.ko.days": "2",
    "fn.hub.jp.ko.budget": json.dumps({"hotel": 14000, "food": 4000, "move": 1500, "airport": 1300, "people": 2, "nights": 2}),
    "kgh.mode": "preset",
    "kgh.preset": "d34",
}

fails: list[str] = []


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def check(cond, msg):
    if not cond:
        fails.append(msg)


def main() -> int:
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", PORT), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            ctx = b.new_context(viewport={"width": 390, "height": 844})
            page = ctx.new_page()
            errs: list[str] = []
            blocked: list[str] = []
            page.on("pageerror", lambda e: errs.append(str(e)))
            page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)

            def route(r):
                if "127.0.0.1" in r.request.url:
                    r.continue_()
                else:
                    blocked.append(r.request.url)
                    r.abort()

            page.route("**/*", route)
            seed = "".join(f"localStorage.setItem({json.dumps(k)},{json.dumps(v)});" for k, v in SEED.items())
            page.add_init_script(seed)
            page.goto(f"http://127.0.0.1:{PORT}/{PAGE}", wait_until="load")
            page.wait_for_timeout(900)

            check(page.title() == TITLE, f"제목: {page.title()!r} != {TITLE!r}")
            d = page.evaluate("""() => ({
                tabs: document.querySelectorAll('.tab').length,
                spots: document.querySelectorAll('.spot').length,
                overflow: document.documentElement.scrollWidth - innerWidth,
                country: document.documentElement.getAttribute('data-country'),
                toggles: document.querySelectorAll('.fn-country').length,
                active: document.querySelector('#tab-2') ? document.querySelector('#tab-2').className : ''
            })""")
            check(d["tabs"] == 6, f"탭 6개 아님: {d['tabs']}")
            check(d["spots"] >= 80, f"중국 장소 렌더 부족: {d['spots']}")
            check(d["overflow"] == 0, f"중국 가로 넘침: {d['overflow']}")
            check(d["country"] == "cn", f"기본 국가: {d['country']}")
            check(d["toggles"] == 3, f"국가 토글 버튼 3개 아님: {d['toggles']}")

            page.screenshot(path=str(ROOT / "reports/merged_mini_cn_m390.png"))

            # 중국 쪽 저장값 확인 (탭 02 · 경비 hotel 450)
            page.click("#tab-1")
            page.wait_for_timeout(400)
            cn_hotel = page.evaluate("() => { const e = document.querySelector('#bHotel'); return e ? e.value : null; }")
            check(cn_hotel == "450", f"중국 경비 hotel: {cn_hotel}")

            # 국가 토글 → 일본
            page.click('.fn-country[data-country="jp"]')
            page.wait_for_timeout(700)
            jp = page.evaluate("""() => ({
                country: document.documentElement.getAttribute('data-country'),
                spots: document.querySelectorAll('.spot').length,
                hero: (document.querySelector('.fn-hero h1, .hero h1, #heroTitle') || {}).textContent || '',
                overflow: document.documentElement.scrollWidth - innerWidth,
                body: document.body.getAttribute('data-country'),
                jpCountryKey: localStorage.getItem('fn.hub.jp.ko.country')
            })""")
            check(jp["country"] == "jp" and jp["body"] == "jp", f"일본 전환 실패: {jp}")
            want_jp = len(json.loads((ROOT / "repo/assets/hub/data/ko-jp.json").read_text(encoding="utf-8"))["places"])
            check(jp["spots"] == want_jp, f"일본 장소 {want_jp}곳 아님: {jp['spots']}")
            check(jp["overflow"] == 0, f"일본 가로 넘침: {jp['overflow']}")
            check(jp["jpCountryKey"] == "jp", f"일본 국가 저장값: {jp['jpCountryKey']}")
            check("가고시마" in jp["hero"] or "Kagoshima" in jp["hero"], f"일본 상단 제목: {jp['hero']!r}")
            page.screenshot(path=str(ROOT / "reports/merged_mini_jp_m390.png"))

            # 일본 쪽 저장값 — 같은 페이지가 fn.hub.jp.* 를 읽어 경비 14,000엔으로 뜨는지
            jp_hotel = page.evaluate("() => { const e = document.querySelector('#bHotel'); return e ? e.value : null; }")
            nights = page.evaluate("() => { const e = document.querySelector('#bNights'); return e ? e.textContent : null; }")
            check(jp_hotel == "14000", f"일본 경비 hotel: {jp_hotel}")
            check(nights == "2박", f"일본 숙박: {nights}")

            # 다시 중국으로 — 새로고침 없이 한 페이지에서 왕복
            page.click('.fn-country[data-country="cn"]')
            page.wait_for_timeout(700)
            back = page.evaluate("() => ({ country: document.documentElement.getAttribute('data-country'), spots: document.querySelectorAll('.spot').length, overflow: document.documentElement.scrollWidth - innerWidth })")
            check(back["country"] == "cn", f"중국 복귀 실패: {back}")
            check(back["spots"] >= 80, f"중국 복귀 장소: {back['spots']}")
            check(back["overflow"] == 0, f"복귀 가로 넘침: {back['overflow']}")

            check(not errs, f"콘솔 에러: {errs[:3]}")
            check(not blocked, f"바깥 요청: {sorted(set(blocked))[:3]}")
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
    print(f"==== 통합 미니앱 확인 통과: {TITLE} · 중국↔일본 왕복 · 저장값 cn/jp 각각 읽힘 ====")
    return 0


if __name__ == "__main__":
    sys.exit(main())
