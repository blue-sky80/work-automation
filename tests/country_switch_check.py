#!/usr/bin/env python3
"""중국 ↔ 일본 국가 전환 회귀 검증 (2026-12-20).

동만 님 제보: "아직도 중국화면으로 넘어가는것에 문제가 있는데 화면 전환이 안됨"

잡은 원인 2가지
  1) ?c=jp 로 바로 연 페이지(미니앱이 일본을 기억할 때 포함)에서는 HUB_DATA_OTHER 에
     일본만 들어 있어 kCountry("cn") 이 null 이었다 → 중국 버튼을 눌러도 아무 일도 없었다.
  2) 사이트에서도 저장된 fn.hub.country(jp) 가 주소의 ?c= 보다 먼저 쓰여,
     대문의 중국 링크(/apps/global/?r=xian…)와 옛 /apps/china/… 리다이렉트가
     일본 화면으로 열렸다.

검사 항목
  A. /apps/global/?c=jp (한·영, 데스크톱·390px) 에서 중국 버튼 클릭 → 화면이 중국으로 바뀐다
  B. 중국 → 일본 → 중국 왕복, 6개 탭 각각에서 전환해도 오류 없음
  C. 중국 도시 칩(상하이·칭다오·옌타이·시안·전체) 클릭이 장소를 늘리고 오류가 없다
  D. 저장값 fn.hub.country=jp 상태에서 대문의 중국 링크·옛 중국 주소·/apps/global/ 이 중국으로 열린다
  E. 미니앱(오프라인 페이지): 일본을 저장한 채 다시 열어도 일본이 열리고, 거기서 중국으로 넘어간다

    python3 tests/country_switch_check.py
"""
from __future__ import annotations

import functools
import http.server
import os
import socketserver
import threading
from pathlib import Path

os.environ["LD_LIBRARY_PATH"] = (
    "/workspace/.cache/chromium-sysroot/usr/lib/x86_64-linux-gnu:"
    "/workspace/.libs/usr/lib/x86_64-linux-gnu:" + os.environ.get("LD_LIBRARY_PATH", "")
)
from playwright.sync_api import sync_playwright  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
WORKSPACE = REPO.parent
PORT = 8796
MINI_PORT = 8795

fails: list[str] = []


def check(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL " + msg)


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def state(page):
    return page.evaluate(
        """() => ({
          country: document.documentElement.getAttribute('data-country'),
          bodyCountry: document.body.getAttribute('data-country'),
          city: document.body.getAttribute('data-city'),
          h1: (document.querySelector('h1') || {}).textContent || '',
          countryOn: (document.querySelector('.fn-country.on') || {}).getAttribute
            ? document.querySelector('.fn-country.on').getAttribute('data-country') : '',
          cities: [...document.querySelectorAll('#rgSwitch [data-city]')]
            .filter(e => e.getAttribute('aria-pressed') === 'true' && e.getAttribute('data-city') !== '*')
            .map(e => e.getAttribute('data-city')),
          allOn: !!document.querySelector('#rgSwitch [data-city="*"].on'),
          tab: (document.querySelector('.tab[aria-selected="true"]') || {}).id || '',
          spots: document.querySelectorAll('.spot').length,
          url: location.href,
          saved: (() => { try { return localStorage.getItem('fn.hub.country'); } catch (e) { return null; } })()
        })"""
    )


def watch(page, errs):
    page.on("pageerror", lambda e: errs.append("pageerror: " + str(e)))
    page.on("console", lambda m: errs.append("console: " + m.text) if m.type == "error" else None)


def web_runs(b):
    """A~D: 사이트 페이지."""
    base = f"http://127.0.0.1:{PORT}"
    for lang, prefix in (("ko", "/apps/global/"), ("en", "/en/apps/global/")):
        for vw in ({"width": 1280, "height": 900}, {"width": 390, "height": 844}):
            tag = f"{lang} {vw['width']}px"
            ctx = b.new_context(viewport=vw, locale="ko-KR" if lang == "ko" else "en-US")
            page = ctx.new_page()
            errs: list[str] = []
            watch(page, errs)

            # A. ?c=jp 로 바로 열고 → 중국 버튼 클릭
            page.goto(base + prefix + "?c=jp", wait_until="load")
            page.wait_for_timeout(900)
            s = state(page)
            check(s["country"] == "jp", f"A {tag}: ?c=jp 첫 화면이 일본이 아님 {s['country']}")
            page.click('.fn-countries [data-country="cn"]')
            page.wait_for_timeout(900)
            s = state(page)
            check(s["country"] == "cn" and s["bodyCountry"] == "cn" and s["countryOn"] == "cn",
                  f"A {tag}: 일본→중국 버튼이 안 먹힘 {s['country']}/{s['countryOn']}")
            check(("중국" in s["h1"]) if lang == "ko" else ("China" in s["h1"]),
                  f"A {tag}: 중국 제목 아님 {s['h1'][:40]}")
            check("c=jp" not in s["url"], f"A {tag}: 주소에 c=jp 남음 {s['url']}")
            check(s["spots"] > 0, f"A {tag}: 중국 장소 0")
            check(not errs, f"A {tag}: 콘솔 오류 {errs[:2]}")

            # B. 중국 → 일본 → 중국 왕복, 6개 탭 각각
            page.goto(base + prefix, wait_until="load")
            page.wait_for_timeout(800)
            for tab in range(1, 7):
                errs.clear()
                page.click(f"#tab-{tab}")
                page.wait_for_timeout(250)
                page.click('.fn-countries [data-country="jp"]')
                page.wait_for_timeout(700)
                s1 = state(page)
                page.click('.fn-countries [data-country="cn"]')
                page.wait_for_timeout(700)
                s2 = state(page)
                check(s1["country"] == "jp" and ("일본" in s1["h1"] or "Japan" in s1["h1"]),
                      f"B {tag} tab{tab}: →일본 실패 {s1['country']} {s1['h1'][:30]}")
                check(s2["country"] == "cn" and ("중국" in s2["h1"] or "China" in s2["h1"]),
                      f"B {tag} tab{tab}: →중국 실패 {s2['country']} {s2['h1'][:30]}")
                check(s2["tab"] == f"tab-{tab}", f"B {tag} tab{tab}: 탭 유지 안 됨 {s2['tab']}")
                check(not errs, f"B {tag} tab{tab}: 콘솔 오류 {errs[:2]}")

            # C. 중국 4개 도시 칩 + 전체
            errs.clear()
            page.goto(base + prefix, wait_until="load")
            page.wait_for_timeout(800)
            prev = state(page)["spots"]
            for c in ("sh", "qd", "yt"):
                page.click(f'#rgSwitch [data-city="{c}"]')
                page.wait_for_timeout(500)
                s = state(page)
                check(not errs, f"C {tag} 도시 {c}: 콘솔 오류 {errs[:2]}")
                check(s["city"] in ("xian", "sh", "qd", "yt"), f"C {tag} 도시 {c}: data-city {s['city']}")
            allon = state(page)
            check(len(allon["cities"]) == 4, f"C {tag}: 4개 도시 켜짐 아님 {allon['cities']}")
            check(allon["spots"] > prev, f"C {tag}: 도시 추가 후 장소 {prev} → {allon['spots']}")
            page.click('#rgSwitch [data-city="*"]')
            page.wait_for_timeout(400)
            n_all = page.evaluate("() => document.querySelectorAll('#rgSwitch [data-city]:not([data-city=\"*\"])').length")
            check(len(state(page)["cities"]) == n_all and state(page)["allOn"], f"C {tag}: 전체 버튼")
            ctx.close()

    # D. 저장값 fn.hub.country=jp 가 중국 주소를 가로채지 않는다
    ctx = b.new_context(viewport={"width": 390, "height": 844}, locale="ko-KR")
    page = ctx.new_page()
    errs: list[str] = []
    watch(page, errs)
    page.goto(base + "/apps/global/", wait_until="load")
    page.wait_for_timeout(600)
    page.evaluate("() => localStorage.setItem('fn.hub.country', 'jp')")
    for path, want_spot in (
        ("/apps/global/?r=xian&t=4&v=2", "xian"),
        ("/apps/global/", None),
        ("/apps/china/xian-shanghai/", None),
        ("/en/apps/global/?r=sh&t=4&v=2", "sh"),
        ("/en/apps/china/xian-shanghai/", None),
    ):
        page.goto(base + path, wait_until="load")
        page.wait_for_timeout(1300 if "china" in path else 900)
        s = state(page)
        check(s["country"] == "cn", f"D {path}: 저장값 jp 가 가로챔 → {s['country']} {s['h1'][:30]}")
        if want_spot:
            check(want_spot in s["cities"], f"D {path}: 지역 {want_spot} 없음 {s['cities']}")
    # 대문에서 중국 링크 클릭
    page.goto(base + "/", wait_until="load")
    page.wait_for_timeout(600)
    page.evaluate("() => localStorage.setItem('fn.hub.country', 'jp')")
    link = page.locator('a[href*="r=sh"][href*="t=4"]').first
    if link.count():
        link.click()
        page.wait_for_load_state("load")
        page.wait_for_timeout(900)
        s = state(page)
        check(s["country"] == "cn" and "sh" in s["cities"], f"D 대문 상하이 링크 → {s['country']} {s['cities']}")
    check(not errs, f"D 콘솔 오류 {errs[:2]}")
    ctx.close()


def mini_runs(b):
    """E. 미니앱 오프라인 페이지 — 일본 저장 상태로 다시 열기."""
    url = f"http://127.0.0.1:{MINI_PORT}/mini-apps/global-hub/index.html"
    ctx = b.new_context(viewport={"width": 390, "height": 844}, locale="ko-KR")
    page = ctx.new_page()
    errs: list[str] = []
    watch(page, errs)
    page.goto(url, wait_until="load")
    page.wait_for_timeout(900)
    page.evaluate("() => localStorage.setItem('fn.hub.country', 'jp')")
    page.reload(wait_until="load")
    page.wait_for_timeout(900)
    s = state(page)
    check(s["country"] == "jp", f"E 미니앱: 저장한 일본으로 다시 열리지 않음 {s['country']}")
    page.click('.fn-countries [data-country="cn"]')
    page.wait_for_timeout(900)
    s = state(page)
    check(s["country"] == "cn" and "중국" in s["h1"], f"E 미니앱: 일본 저장 상태에서 중국 전환 실패 {s['country']}")
    check(not errs, f"E 콘솔 오류(허용 목록 밖) {errs[:3]}")
    ctx.close()


def main() -> int:
    socketserver.TCPServer.allow_reuse_address = True
    web = socketserver.ThreadingTCPServer((("127.0.0.1"), PORT), functools.partial(Quiet, directory=str(REPO)))
    threading.Thread(target=web.serve_forever, daemon=True).start()
    mini = socketserver.ThreadingTCPServer(("127.0.0.1", MINI_PORT), functools.partial(Quiet, directory=str(WORKSPACE)))
    threading.Thread(target=mini.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            web_runs(b)
            mini_runs(b)
            b.close()
    finally:
        web.shutdown(); web.server_close()
        mini.shutdown(); mini.server_close()
    if fails:
        print(f"FAILURES {len(fails)}")
        return 1
    print("==== 국가 전환(일본→중국·도시·저장값·미니앱) 회귀 검사 통과 ====")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
