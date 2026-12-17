#!/usr/bin/env python3
"""가고시마 숙소 100곳 확장 · 한·영·일 검색 점검 (390px 모바일).

동만 님 요청 (2026-12-16):
  "한글버전인데 숙소명은 일본어로만 나오네. 한글 숙소명을 추가해주고(일본어는 유지)
   검색시 한글 영어 모두 조회가능 그리고 숙소는 더 많이 추가해줘 100곳"

확인하는 것
  ① stays-jp.json 102곳 — 모든 항목에 nameKo·name·nameEn·addr·tel·lat·lon·area 가 있다
  ② 390px 한국어 허브 숙소 조회 — 한글 이름이 크게, 일본어 원문이 보조로 함께 보인다
  ③ 한글(리치몬드·썬 로얄)·영어(Richmond·Sheraton·Sun Royal)·일본어(天文館)·주소(船津町)·전화번호 검색
  ④ 숙소를 고르면 코스 플래너의 숙소 칸(한글+일본어)과 06 동선 지도 🏨 핀·구간에 반영된다
  ⑤ 영문 허브: nameEn 이 크게, 일본어 원문이 보조로 — 영문 검색도 된다
  ⑥ 중국 숙소(stays-cn) 검색이 그대로 동작한다
  ⑦ 미니앱 인라인 목록에도 102곳이 들어 있고 가로 넘침 0 · 콘솔 에러 0

    python3 tests/stays_jp_100_check.py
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
PORT = 8877
OUT = ROOT / "reports" / "kg-stays-100"
fails: list[str] = []
checks = 0


def check(ok, msg):
    global checks
    checks += 1
    if not ok:
        fails.append(msg)
        print("  FAIL " + msg)


def serve(ctx):
    def handler(route):
        u = route.request.url
        if "leaflet.js" in u:
            route.fulfill(path="/workspace/.cache/leaflet-1.9.4/leaflet.js",
                          content_type="application/javascript",
                          headers={"access-control-allow-origin": "*"})
        elif "leaflet.css" in u:
            route.fulfill(path="/workspace/.cache/leaflet-1.9.4/leaflet.css",
                          content_type="text/css",
                          headers={"access-control-allow-origin": "*"})
        elif "tile.openstreetmap.org" in u or "googlesyndication" in u or "adsbygoogle" in u or "script.google.com" in u:
            route.fulfill(body="", content_type="application/javascript")
        elif "nominatim.openstreetmap.org" in u:
            route.fulfill(body="[]", content_type="application/json",
                          headers={"access-control-allow-origin": "*"})
        else:
            route.continue_()
    ctx.route("**/*", handler)


def add_places(page, base, url, picks=(0, 5, 9)):
    page.goto(base + url + ("&" if "?" in url else "?") + "t=4&v=2", wait_until="load")
    page.wait_for_selector("#spotList details.spot-group", timeout=25000)
    page.click("#grpBtns [data-grp=open]")
    page.wait_for_timeout(400)
    page.wait_for_selector("#spotList [data-sel]", timeout=25000)
    rows = page.locator("#spotList article.spot")
    for i in picks:
        rows.nth(i).locator("[data-sel]").click()
        page.wait_for_timeout(160)


def result_texts(page, di=0):
    return page.evaluate("""(di) => [...document.querySelectorAll('#stayResults' + di + ' [data-stay-take]')]
        .map(b => ({ b: b.querySelector('b').textContent.trim(),
                     loc: (b.querySelector('small.loc') || {}).textContent || '',
                     all: b.innerText.replace(/\\s+/g, ' ').trim() }))""", di)


def search(page, di, q):
    page.fill(f"#stayQ{di}", q)
    page.wait_for_timeout(400)
    return result_texts(page, di)


def run_ko(browser, base):
    tag = "ko/390"
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, locale="ko-KR")
    serve(ctx)
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("console", lambda m: errs.append(m.text) if (m.type == "error" and "ERR_FAILED" not in m.text) else None)

    add_places(page, base, "/apps/global/?c=jp")
    page.goto(base + "/apps/global/?c=jp&t=5&v=2", wait_until="load")
    page.wait_for_selector("#planOut .planitem .pctl", timeout=25000)
    page.wait_for_timeout(400)

    # ① 숙소 목록 102곳 · 필수 필드
    cat = page.evaluate("() => (window.STAY_CATALOG && window.STAY_CATALOG.jp && window.STAY_CATALOG.jp.stays) || []")
    check(len(cat) >= 100, f"[{tag}] 일본 숙소 목록 {len(cat)}곳 / 100곳 이상이어야 한다")
    req = ("id", "city", "area", "name", "nameKo", "nameEn", "addr", "tel", "lat", "lon", "kind")
    miss = [s.get("name") for s in cat if any(not s.get(k) for k in req)]
    check(not miss, f"[{tag}] 필드 빠진 숙소 {miss[:5]}")
    check(all(any("\uac00" <= ch <= "\ud7a3" for ch in s.get("nameKo", "")) for s in cat),
          f"[{tag}] nameKo 가 한글이 아닌 항목이 있다")
    check(len({s["name"] for s in cat}) == len(cat) and len({s["id"] for s in cat}) == len(cat),
          f"[{tag}] 숙소 이름·id 중복")
    # 동네(권역) 분포 — 시내(텐몬칸·추오역·요지로·키샤바·시로야마·항) + 이부스키 + 기리시마 + 사쿠라지마
    areas = " ".join(s["area"] for s in cat)
    for kw in ("텐몬칸", "가고시마추오역", "요지로", "키샤바", "시로야마", "가고시마항", "이부스키", "기리시마", "사쿠라지마"):
        check(kw in areas, f"[{tag}] 권역 {kw} 숙소가 없다")

    # ② 숙소 조회 열기 — 한글 제목 + 일본어 보조
    page.locator("[data-stay-edit='0']").first.click()
    page.wait_for_timeout(450)
    check(page.locator("[data-stayform='0']").count() == 1, f"[{tag}] 숙소 입력칸이 열리지 않는다")
    rows = result_texts(page)
    check(len(rows) >= 5, f"[{tag}] 처음 목록 {len(rows)}곳")
    check(all(r["b"] and r["loc"] for r in rows[:5]), f"[{tag}] 한글명·일본어명 동시 표기 {rows[:2]}")
    check(all(any("\uac00" <= ch <= "\ud7a3" for ch in r["b"]) for r in rows[:5]),
          f"[{tag}] 주 제목이 한글이 아니다 {rows[:2]}")
    check(all(any("\u3040" <= ch <= "\u30ff" or "\u4e00" <= ch <= "\u9fff" for ch in r["loc"]) for r in rows[:5]),
          f"[{tag}] 보조 줄이 일본어가 아니다 {rows[:2]}")

    # ③ 검색 — 한글·영어·일본어·주소·전화번호
    ko1 = search(page, 0, "리치몬드")
    check(any("리치몬드 호텔 가고시마 텐몬칸" == r["b"] and "リッチモンドホテル鹿児島天文館" == r["loc"] for r in ko1),
          f"[{tag}] '리치몬드' 검색 {ko1[:2]}")
    check(len(ko1) >= 2, f"[{tag}] '리치몬드' 결과 {len(ko1)}곳")
    ko2 = search(page, 0, "썬 로얄")
    check(any("가고시마 썬 로얄 호텔" == r["b"] for r in ko2), f"[{tag}] '썬 로얄' 검색 {ko2[:2]}")
    ko3 = search(page, 0, "썬로얄")
    check(any("가고시마 썬 로얄 호텔" == r["b"] for r in ko3), f"[{tag}] '썬로얄'(공백 없이) 검색 {ko3[:2]}")
    en1 = search(page, 0, "Richmond")
    check(len(en1) >= 2 and any("리치몬드" in r["b"] for r in en1), f"[{tag}] 'Richmond' 검색 {en1[:2]}")
    en2 = search(page, 0, "richmond")  # 소문자
    check(len(en2) == len(en1), f"[{tag}] 영문 대소문자 무시 {len(en2)} vs {len(en1)}")
    en3 = search(page, 0, "Sheraton")
    check(any(r["b"] == "쉐라톤 가고시마" for r in en3), f"[{tag}] 'Sheraton' 검색 {en3[:2]}")
    en4 = search(page, 0, "Sun Royal")
    check(any(r["b"] == "가고시마 썬 로얄 호텔" for r in en4), f"[{tag}] 'Sun Royal' 검색 {en4[:2]}")
    jp1 = search(page, 0, "天文館")
    check(len(jp1) >= 5, f"[{tag}] '天文館' 일본어 검색 {len(jp1)}곳")
    check(any("リッチモンドホテル鹿児島天文館" == r["loc"] for r in jp1), f"[{tag}] '天文館' 결과에 리치몬드 없다")
    ad1 = search(page, 0, "船津町")
    check(len(ad1) >= 2, f"[{tag}] 주소 '船津町' 검색 {len(ad1)}곳")
    tl1 = search(page, 0, "099-239-0055")
    check(any(r["b"] == "리치몬드 호텔 가고시마 텐몬칸" for r in tl1), f"[{tag}] 전화번호 검색 {tl1[:2]}")
    nm = search(page, 0, "없는숙소이름xyz")
    check(not nm, f"[{tag}] 없는 검색어인데 결과가 나온다 {nm[:2]}")

    # 스크린샷 1 — 한글 검색 결과(한글명+일본어명)
    search(page, 0, "리치몬드")
    page.wait_for_timeout(300)
    check(page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 0,
          f"[{tag}] 숙소 조회 결과 가로 넘침")
    page.screenshot(path=str(OUT / "stay-ko-search-390.png"), full_page=False)

    # ④ 숙소 고르기 → 숙소 칸·지도 반영 (검색 결과 중 리치몬드 텐몬칸 줄을 고른다)
    search(page, 0, "리치몬드")
    row = page.locator("#stayResults0 [data-stay-take]").filter(has_text="리치몬드 호텔 가고시마 텐몬칸").first
    check(row.count() == 1, f"[{tag}] 리치몬드 텐몬칸 줄을 찾지 못했다")
    row.click()
    page.wait_for_timeout(900)
    saved = page.evaluate("""() => { const k = Object.keys(localStorage).find(k => /dayStays$/.test(k));
                                    return k ? JSON.parse(localStorage.getItem(k)) : {}; }""")
    rec = saved.get("0") or {}
    check(rec.get("name") == "리치몬드 호텔 가고시마 텐몬칸", f"[{tag}] 저장된 숙소 이름 {rec.get('name')!r}")
    check(rec.get("nameLocal") == "リッチモンドホテル鹿児島天文館", f"[{tag}] 저장된 일본어 원문 {rec.get('nameLocal')!r}")
    bar = page.locator(".staybar.on").first.inner_text().replace("\n", " ")
    check("리치몬드 호텔 가고시마 텐몬칸" in bar and "リッチモンドホテル鹿児島天文館" in bar,
          f"[{tag}] 숙소 칸 한글+일본어 {bar[:120]!r}")
    mine = page.evaluate("""() => { const k = Object.keys(localStorage).find(k => /savedStays$/.test(k));
                                   return k ? JSON.parse(localStorage.getItem(k)) : []; }""")
    check(any(s.get("name") == "리치몬드 호텔 가고시마 텐몬칸" and s.get("nameKo") for s in mine),
          f"[{tag}] 내 저장 숙소 {mine[:1]}")
    # 다시 열었을 때 저장본과 목록본이 중복으로 두 줄 보이지 않는다
    page.locator("[data-stay-edit='0']").first.click()
    page.wait_for_timeout(400)
    again = result_texts(page)
    dup = [r for r in again if r["b"] == "리치몬드 호텔 가고시마 텐몬칸"]
    check(len(dup) == 1, f"[{tag}] 저장 뒤 같은 숙소가 {len(dup)}번 보인다")
    plan_stay = page.locator("#planOut .planitem.vnode.stay").first.inner_text().replace("\n", " ")
    check("리치몬드 호텔 가고시마 텐몬칸" in plan_stay and "リッチモンドホテル鹿児島天文館" in plan_stay,
          f"[{tag}] 코스 플래너 숙소 줄 한글+일본어 {plan_stay[:120]!r}")

    page.goto(base + "/apps/global/?c=jp&t=6&v=2", wait_until="load")
    page.wait_for_selector("#mpLegs .row", timeout=25000)
    page.wait_for_timeout(900)
    m = page.evaluate("""() => ({
        vpins: [...document.querySelectorAll('#mpStage .vpin')].map(v => v.textContent.trim()),
        legs: [...document.querySelectorAll('#mpLegs .row .n')].map(n => n.textContent.replace(/\\s+/g, ' ').trim()),
        pins: [...document.querySelectorAll('#mpStage .pin')].map(p => p.textContent.trim()).filter(Boolean).sort() })""")
    check("🏨" in m["vpins"], f"[{tag}] 지도에 숙소 핀이 없다 {m['vpins']}")
    check(any("리치몬드 호텔 가고시마 텐몬칸" in t for t in m["legs"]),
          f"[{tag}] 지도 구간에 한글 숙소명이 없다 {[t for t in m['legs'] if '🏨' in t][:3]}")
    check(not errs, f"[{tag}] 콘솔 에러 {errs[:3]}")
    ctx.close()


def run_en(browser, base):
    tag = "en/390"
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, locale="en-US")
    serve(ctx)
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("console", lambda m: errs.append(m.text) if (m.type == "error" and "ERR_FAILED" not in m.text) else None)
    add_places(page, base, "/en/apps/global/?c=jp")
    page.goto(base + "/en/apps/global/?c=jp&t=5&v=2", wait_until="load")
    page.wait_for_selector("#planOut .planitem .pctl", timeout=25000)
    page.wait_for_timeout(400)
    page.locator("[data-stay-edit='0']").first.click()
    page.wait_for_timeout(450)
    rows = result_texts(page)
    check(len(rows) >= 5, f"[{tag}] 처음 목록 {len(rows)}곳")
    check(all(r["b"] and r["loc"] for r in rows[:5]), f"[{tag}] 영문명·일본어명 동시 표기 {rows[:2]}")
    check(all(not any("\uac00" <= ch <= "\ud7a3" for ch in r["b"]) for r in rows[:5]),
          f"[{tag}] 영문 허브 주 제목에 한글이 나온다 {rows[:2]}")
    en1 = search(page, 0, "Richmond")
    check(any(r["b"] == "Richmond Hotel Kagoshima Tenmonkan" and r["loc"] == "リッチモンドホテル鹿児島天文館" for r in en1),
          f"[{tag}] 'Richmond' 검색 {en1[:2]}")
    ko1 = search(page, 0, "리치몬드")
    check(any(r["b"] == "Richmond Hotel Kagoshima Tenmonkan" for r in ko1), f"[{tag}] 한글 '리치몬드'도 조회 {ko1[:2]}")
    jp1 = search(page, 0, "天文館")
    check(len(jp1) >= 5, f"[{tag}] 일본어 '天文館' 조회 {len(jp1)}")
    en2 = search(page, 0, "Sheraton")
    check(any(r["b"] == "Sheraton Kagoshima" for r in en2), f"[{tag}] 'Sheraton' 검색 {en2[:2]}")
    en3 = search(page, 0, "Sun Royal")
    check(any(r["b"] == "Kagoshima Sun Royal Hotel" for r in en3), f"[{tag}] 'Sun Royal' 검색 {en3[:2]}")
    search(page, 0, "Richmond")
    page.wait_for_timeout(300)
    check(page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 0,
          f"[{tag}] 가로 넘침")
    page.screenshot(path=str(OUT / "stay-en-search-390.png"), full_page=False)
    # 영문 허브에서도 고르면 영문 이름이 저장된다
    row = page.locator("#stayResults0 [data-stay-take]").filter(has_text="Richmond Hotel Kagoshima Tenmonkan").first
    check(row.count() == 1, f"[{tag}] Richmond 텐몬칸 줄을 찾지 못했다")
    row.click()
    page.wait_for_timeout(800)
    saved = page.evaluate("""() => { const k = Object.keys(localStorage).find(k => /dayStays$/.test(k));
                                    return k ? JSON.parse(localStorage.getItem(k)) : {}; }""")
    rec = saved.get("0") or {}
    check(rec.get("name") == "Richmond Hotel Kagoshima Tenmonkan", f"[{tag}] 저장된 숙소 이름 {rec.get('name')!r}")
    bar = page.locator(".staybar.on").first.inner_text().replace("\n", " ")
    check("Richmond Hotel Kagoshima Tenmonkan" in bar and "リッチモンドホテル鹿児島天文館" in bar,
          f"[{tag}] 숙소 칸 영문+일본어 {bar[:120]!r}")
    check(not errs, f"[{tag}] 콘솔 에러 {errs[:3]}")
    ctx.close()


def run_cn(browser, base):
    tag = "ko/cn"
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, locale="ko-KR")
    serve(ctx)
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("console", lambda m: errs.append(m.text) if (m.type == "error" and "ERR_FAILED" not in m.text) else None)
    add_places(page, base, "/apps/global/")
    page.goto(base + "/apps/global/?t=5&v=2", wait_until="load")
    page.wait_for_selector("#planOut .planitem .pctl", timeout=25000)
    page.wait_for_timeout(400)
    page.locator("[data-stay-edit='0']").first.click()
    page.wait_for_timeout(400)
    cat = page.evaluate("() => (window.STAY_CATALOG && window.STAY_CATALOG.cn && window.STAY_CATALOG.cn.stays) || []")
    check(len(cat) >= 60, f"[{tag}] 중국 숙소 {len(cat)}곳")
    r1 = search(page, 0, "希尔顿")
    check(len(r1) >= 1, f"[{tag}] 중국어 '希尔顿' 검색 {r1[:2]}")
    r2 = search(page, 0, "Hilton")
    check(any("希尔顿" in r["b"] or "Hilton" in r["b"] for r in r2), f"[{tag}] 영어 'Hilton' 검색 {r2[:2]}")
    check(not errs, f"[{tag}] 콘솔 에러 {errs[:3]}")
    ctx.close()


def run_miniapp(browser, base_ws):
    tag = "mini"
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, locale="ko-KR")
    serve(ctx)
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("console", lambda m: errs.append(m.text) if (m.type == "error" and "ERR_FAILED" not in m.text) else None)
    url = base_ws + "/mini-apps/global-hub/index.html"
    page.goto(url + ("&" if "?" in url else "?") + "t=4", wait_until="load")
    page.wait_for_selector(".tabbar #tab-4", timeout=25000)
    page.wait_for_timeout(700)
    page.click(".fn-countries [data-country='jp']")
    page.wait_for_timeout(1000)
    cat = page.evaluate("() => ((window.STAY_CATALOG || {}).jp || {}).stays || []")
    check(len(cat) >= 100, f"[{tag}] 미니앱 일본 숙소 {len(cat)}곳")
    check(all(s.get("nameKo") for s in cat), f"[{tag}] 미니앱 목록에 nameKo 빠짐")
    add_places(page, base_ws, "/mini-apps/global-hub/index.html", (0, 5))
    page.goto(url + ("&" if "?" in url else "?") + "t=5&v=2", wait_until="load")
    page.wait_for_selector("#planOut .planitem .pctl", timeout=25000)
    page.wait_for_timeout(500)
    page.locator("[data-stay-edit='0']").first.click()
    page.wait_for_timeout(400)
    r = search(page, 0, "리치몬드")
    check(any(x["b"] == "리치몬드 호텔 가고시마 텐몬칸" and x["loc"] == "リッチモンドホテル鹿児島天文館" for x in r),
          f"[{tag}] 미니앱 한글/일본어 표시·검색 {r[:2]}")
    check(not errs, f"[{tag}] 콘솔 에러 {errs[:3]}")
    ctx.close()


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    socketserver.TCPServer.allow_reuse_address = True
    srv = socketserver.ThreadingTCPServer(
        ("127.0.0.1", PORT), functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT)))
    srv.RequestHandlerClass.log_message = lambda *a, **k: None
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    srv2 = socketserver.ThreadingTCPServer(
        ("127.0.0.1", PORT + 1), functools.partial(http.server.SimpleHTTPRequestHandler, directory="/workspace"))
    srv2.RequestHandlerClass.log_message = lambda *a, **k: None
    threading.Thread(target=srv2.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{PORT}"
    base_ws = f"http://127.0.0.1:{PORT + 1}"
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            run_ko(browser, base)
            run_en(browser, base)
            run_cn(browser, base)
            run_miniapp(browser, base_ws)
            browser.close()
    finally:
        srv.shutdown()
        srv2.shutdown()
    if fails:
        print(f"\n!! {len(fails)} / {checks} 실패")
        for f in fails[:20]:
            print("  -", f)
        return 1
    print(f"\n==== 가고시마 숙소 100곳·한·영·일 검색 점검 통과 — {checks}개 확인 ====")
    return 0


if __name__ == "__main__":
    sys.exit(main())
