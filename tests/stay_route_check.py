#!/usr/bin/env python3
"""일자별 숙소·공항 경로 점검 — 05 코스 플래너와 06 동선 지도.

동만 님 요청 (2026-12-15):
  "코스플레너에 일자별 숙소를 등록할수 있도록 해줘. 숙소가 없을경우에는 주소로 등록이
   가능하도록해줘. 첫날 경로는 공항에서 숙소 이동 후 시작 하거니 공항에서 출발선택가능,
   마지막 날은 숙소 경유 공항으로 가거나 바로 공항으로 가는 경로로 만들어줘"

확인하는 것
  ① 날마다 숙소 칸이 있고, 첫날·마지막 날 경로 선택이 그 날 카드에 붙는다
  ② 숙소를 등록하면 첫날 경로가 '공항 → 숙소 → 첫 일정'이 되고 공항·숙소 구간이 생긴다
  ③ 이름과 주소로 등록 — 주소는 Nominatim에서 좌표를 찾고, 못 찾아도 이름·주소는 저장된다
  ④ 허브 숙소에서 고르면 좌표 조회 없이 그 숙소 좌표를 쓴다
  ⑤ '이전 날 숙소 그대로' → 마지막 날 경로를 '바로 공항'으로 바꾸면 숙소를 거치지 않는다
  ⑥ 06 동선 지도: ✈·🏨 구간이 서고 지도에 ✈·🏨 핀이 서며, 담은 곳 번호는 그대로다
  ⑦ 새로 고쳐도 남는다 · 390px 가로 넘침 0 · 콘솔 에러 0

    python3 tests/stay_route_check.py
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
PORT = 8899
PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c636000000002000001e221bc330000000049454e44ae426082"
)
GEO = {"lat": "34.2564", "lon": "108.9422", "display_name": "Jiaochang Road, Yanta, Xi'an"}

fails: list[str] = []
checks = 0
geo_hits = 0


def check(ok, msg):
    global checks
    checks += 1
    if not ok:
        fails.append(msg)
        print("  FAIL " + msg)


def serve(ctx, geocode="ok"):
    def handler(route):
        global geo_hits
        u = route.request.url
        if "leaflet.js" in u:
            route.fulfill(path="/workspace/.cache/leaflet-1.9.4/leaflet.js",
                          content_type="application/javascript",
                          headers={"access-control-allow-origin": "*"})
        elif "leaflet.css" in u:
            route.fulfill(path="/workspace/.cache/leaflet-1.9.4/leaflet.css", content_type="text/css",
                          headers={"access-control-allow-origin": "*"})
        elif "tile.openstreetmap.org" in u:
            route.abort()
        elif "nominatim.openstreetmap.org" in u:
            geo_hits += 1
            body = json.dumps([GEO], ensure_ascii=False) if geocode == "ok" else "[]"
            route.fulfill(body=body, content_type="application/json",
                          headers={"access-control-allow-origin": "*"})
        elif "googlesyndication" in u or "adsbygoogle" in u or "script.google.com" in u:
            route.fulfill(body="", content_type="application/javascript")
        else:
            route.continue_()
    ctx.route("**/*", handler)


def codes(page):
    """담은 곳 번호 — .pctl 이 있는 줄만 담은 곳이다."""
    return page.evaluate("""() => [...document.querySelectorAll('#planOut .planitem')]
        .filter(r => r.querySelector('.pctl'))
        .map(r => ({ no: r.querySelector('.no').textContent.trim(),
                     name: r.querySelector('.n b').textContent.trim(),
                     start: !!r.querySelector('.pstart') }))""")


def stays(page, di):
    return page.evaluate("""(di) => {
        const day = document.querySelectorAll('#planOut .day')[di];
        if (!day) return null;
        const bar = day.querySelector('.staybar');
        return { hasBar: !!bar, on: !!bar && bar.classList.contains('on'),
                 text: bar ? bar.innerText.replace(/\\s+/g, ' ').trim() : '',
                 rows: [...day.querySelectorAll('.planitem.vnode.stay')].map(r => r.innerText.replace(/\\s+/g, ' ').trim()),
                 legs: day.querySelectorAll('.legrow').length,
                 route: (sel) => null };
    }""", di)


def route_value(page, kind):
    sel = page.locator(f"select[data-stayroute={kind}]")
    return sel.input_value() if sel.count() else None


def day_text(page, di):
    return page.evaluate("""(di) => {
        const d = document.querySelectorAll('#planOut .day')[di];
        return d ? d.innerText.replace(/\\s+/g, ' ').trim() : '';
    }""", di)


def map_info(page):
    return page.evaluate("""() => ({
        legs: [...document.querySelectorAll('#mpLegs .row')].map(r => ({
            n: r.querySelector('.n').textContent.replace(/\\s+/g, ' ').trim(),
            stat: (r.querySelector('.legstat') || {}).textContent || '',
            from: (r.querySelector('select.legsel') || {}).getAttribute ? r.querySelector('select.legsel').getAttribute('data-legfrom') : null,
            to: (r.querySelector('select.legsel') || {}).getAttribute ? r.querySelector('select.legsel').getAttribute('data-legto') : null })),
        vpins: [...document.querySelectorAll('#mpStage .vpin')].map(v => v.textContent.trim()),
        pins: [...document.querySelectorAll('#mpStage .pin')].map(p => p.textContent.trim()).filter(Boolean).sort(),
        poly: (() => { const p = [...document.querySelectorAll('#mpWorld polyline')].pop();
                       return p ? p.getAttribute('points').trim().split(/\\s+/).length : 0; })(),
    })""")


def add_places(page, base, path, picks):
    page.goto(base + path + "?t=4&v=2", wait_until="load")
    page.wait_for_selector("#spotList details.spot-group", timeout=25000)
    page.click("#grpBtns [data-grp=open]")
    page.wait_for_timeout(400)
    page.wait_for_selector("#spotList [data-sel]", timeout=25000)
    rows = page.locator("#spotList article.spot")
    for i in picks:
        rows.nth(i).locator("[data-sel]").click()
        page.wait_for_timeout(180)


def run_cn(browser, base):
    tag = "ko/cn/1280"
    ctx = browser.new_context(viewport={"width": 1280, "height": 1000}, locale="ko-KR")
    serve(ctx, "ok")
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("console", lambda m: errs.append(m.text) if (m.type == "error" and "ERR_FAILED" not in m.text) else None)

    add_places(page, base, "/apps/china/xian-shanghai/", [0, 6, 14, 23])
    page.goto(base + "/apps/china/xian-shanghai/?t=5&v=2", wait_until="load")
    page.wait_for_selector("#planOut .planitem .pctl", timeout=25000)
    page.wait_for_timeout(500)

    # ① 날마다 숙소 칸, 첫날 경로 선택
    check(page.locator(".staybar").count() == 2, f"[{tag}] 숙소 칸 {page.locator('.staybar').count()}개 / 날 2개")
    check(route_value(page, "first") == "direct", f"[{tag}] 처음 첫날 경로 {route_value(page, 'first')!r}")
    check(page.evaluate("""() => { const o = document.querySelector('select[data-stayroute=first] option[value=stay]');
                                  return !!o && o.disabled; }"""), f"[{tag}] 숙소 없이 숙소 경유를 고를 수 있다")
    before = stays(page, 1)
    base_legs = page.locator("#planOut .legrow").count()

    # ② 이름 + 주소로 숙소 등록 (주소 → 좌표)
    page.locator("[data-stay-edit='0']").first.click()
    page.wait_for_timeout(300)
    check(page.locator("[data-stayform='0']").count() == 1, f"[{tag}] 숙소 입력칸이 열리지 않는다")
    page.fill("#stayName0", "시안 중심가 호텔")
    page.fill("#stayAddr0", "Jiaochang Road, Yanta, Xi'an")
    page.click("[data-stay-save='0']")
    page.wait_for_timeout(1500)
    saved = page.evaluate("""() => { const k = Object.keys(localStorage).find(k => /dayStays$/.test(k));
                                    return k ? JSON.parse(localStorage.getItem(k)) : null; }""")
    rec = (saved or {}).get("0") or {}
    check(rec.get("name") == "시안 중심가 호텔", f"[{tag}] 저장된 숙소 이름 {rec.get('name')!r}")
    check(abs((rec.get("lat") or 0) - 34.2564) < 0.01 and abs((rec.get("lon") or 0) - 108.9422) < 0.01,
          f"[{tag}] 주소 좌표 {rec.get('lat')}, {rec.get('lon')}")
    check(geo_hits >= 1, f"[{tag}] 주소 조회 요청 {geo_hits}건")
    check(route_value(page, "first") == "stay", f"[{tag}] 숙소를 넣었는데 첫날 경로 {route_value(page, 'first')!r}")
    day1 = day_text(page, 1)
    check("🏨" in day1 and "시안 중심가 호텔" in day1, f"[{tag}] 첫날에 숙소가 안 보인다 {day1[:120]!r}")
    check("공항 → 숙소" in page.evaluate("""() => { const s = document.querySelector('select[data-stayroute=first]');
            return s.options[s.selectedIndex].textContent; }"""), f"[{tag}] 첫날 경로 글자")
    # 공항→첫 일정 한 구간이 공항→숙소·숙소→첫 일정 두 구간이 되고, 저녁에 마지막 일정→숙소가 더 붙는다
    check(page.locator("#planOut .legrow").count() == base_legs + 2,
          f"[{tag}] 공항·숙소 구간 {page.locator('#planOut .legrow').count()}줄 / 이전 {base_legs}줄 (+2)")
    c = codes(page)
    check([x["no"] for x in c] == ["1", "2", "3", "4"], f"[{tag}] 담은 곳 번호 {[x['no'] for x in c]}")
    check(c and c[0]["start"], f"[{tag}] 🚩 출발이 첫 담은 곳에 없다 {c[:1]}")
    st1 = stays(page, 1)
    check(st1["on"] and "체크인" in " ".join(st1["rows"]), f"[{tag}] 첫날 숙소 줄 {st1['rows']}")

    # ③ 새로 고쳐도 그대로
    page.reload(wait_until="load")
    page.wait_for_selector("#planOut .planitem .pctl", timeout=25000)
    page.wait_for_timeout(600)
    check(route_value(page, "first") == "stay", f"[{tag}] 새로 고친 뒤 첫날 경로 {route_value(page, 'first')!r}")
    check(stays(page, 1)["on"], f"[{tag}] 새로 고친 뒤 숙소 칸")

    # ④ 06 동선 지도 — ✈·🏨 구간과 핀
    page.goto(base + "/apps/china/xian-shanghai/?t=6&v=2", wait_until="load")
    page.wait_for_selector("#mpLegs .row", timeout=25000)
    page.wait_for_timeout(1200)
    m = map_info(page)
    airports = [r for r in m["legs"] if (r["from"] or "").startswith("__ap__")]
    stays_leg = [r for r in m["legs"] if (r["from"] or "").startswith("__stay")]
    check(len(airports) == 1, f"[{tag}] 공항 구간 {[r['n'] for r in m['legs']]}")
    check(airports and "✈" in airports[0]["n"] and "🏨" in airports[0]["n"],
          f"[{tag}] 공항 구간 이름 {airports[0]['n'] if airports else None!r}")
    check(stays_leg, f"[{tag}] 숙소 구간이 없다 {[r['n'] for r in m['legs']]}")
    check(sorted(m["vpins"]) == ["✈", "🏨"], f"[{tag}] 지도 공항·숙소 핀 {m['vpins']}")
    check(m["pins"] == ["1", "2", "3", "4"], f"[{tag}] 지도 담은 곳 번호 {m['pins']}")
    check(m["poly"] >= 6, f"[{tag}] 동선 점 {m['poly']}개")

    # ⑤ 마지막 날 — 이전 숙소 그대로, 경로 두 가지
    page.goto(base + "/apps/china/xian-shanghai/?t=5&v=2", wait_until="load")
    page.wait_for_timeout(600)
    copy = page.locator("[data-stay-copy='1']")
    check(copy.count() == 1, f"[{tag}] '이전 날 숙소 그대로' 버튼 {copy.count()}개")
    copy.first.click()
    page.wait_for_timeout(700)
    check(stays(page, 2)["on"], f"[{tag}] 둘째 날 숙소가 복사되지 않았다")
    check(route_value(page, "last") == "stay", f"[{tag}] 마지막 날 경로 {route_value(page, 'last')!r}")
    day2_stay = day_text(page, 2)
    check("숙소" in day2_stay and "공항" in day2_stay, f"[{tag}] 마지막 날 숙소 경유 {day2_stay[:160]!r}")
    page.select_option("select[data-stayroute=last]", "direct")
    page.wait_for_timeout(700)
    day2_direct = day_text(page, 2)
    check(not stays(page, 2)["rows"], f"[{tag}] '바로 공항'인데 숙소를 거친다 {stays(page, 2)['rows']}")
    check("✈" in day2_direct, f"[{tag}] 마지막 날 귀국 항공 줄이 없다 {day2_direct[:160]!r}")
    check(route_value(page, "last") == "direct", f"[{tag}] 마지막 날 경로 저장 {route_value(page, 'last')!r}")

    # ⑥ 숙소 지우기 → 첫날도 공항에서 바로
    page.locator("[data-stay-clear='0']").first.click()
    page.wait_for_timeout(600)
    check(not stays(page, 1)["on"], f"[{tag}] 숙소를 지웠는데 남아 있다")
    check(page.locator("#planOut .legrow").count() == base_legs, f"[{tag}] 지운 뒤 구간 수")
    ov = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
    check(ov <= 0, f"[{tag}] 가로 넘침 {ov}px")
    check(not errs, f"[{tag}] 콘솔 에러 {errs[:3]}")
    ctx.close()


def run_jp_mobile(browser, base):
    tag = "ko/jp/390"
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, locale="ko-KR")
    serve(ctx, "ok")
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("console", lambda m: errs.append(m.text) if (m.type == "error" and "ERR_FAILED" not in m.text) else None)
    add_places(page, base, "/apps/japan/kagoshima/", [0, 5, 9])
    page.goto(base + "/apps/japan/kagoshima/?t=5&v=2", wait_until="load")
    page.wait_for_selector("#planOut .planitem .pctl", timeout=25000)
    page.wait_for_timeout(500)

    # ④ 허브 숙소에서 고르기 — 주소 조회 없이 그 숙소 좌표
    hits0 = geo_hits
    page.locator("[data-stay-edit='0']").first.click()
    page.wait_for_timeout(300)
    picks = page.locator("[data-stay-pick]")
    check(picks.count() >= 3, f"[{tag}] 허브 숙소 목록 {picks.count()}개")
    name = picks.first.inner_text().strip()
    picks.first.click()
    page.wait_for_timeout(200)
    page.click("[data-stay-save='0']")
    page.wait_for_timeout(900)
    saved = page.evaluate("""() => { const k = Object.keys(localStorage).find(k => /dayStays$/.test(k));
                                    return k ? JSON.parse(localStorage.getItem(k)) : null; }""")
    rec = (saved or {}).get("0") or {}
    check(rec.get("placeId"), f"[{tag}] 고른 허브 숙소 id {rec.get('placeId')!r}")
    check(rec.get("name") == name, f"[{tag}] 고른 숙소 이름 {rec.get('name')!r} / 목록 {name!r}")
    check(geo_hits == hits0, f"[{tag}] 허브 숙소인데 주소 조회를 했다 ({geo_hits - hits0}건)")
    check(stays(page, 1)["on"], f"[{tag}] 허브 숙소가 등록되지 않았다")
    check(page.locator("#planOut .legrow").count() >= 2, f"[{tag}] 공항·숙소 구간")
    ov = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
    check(ov <= 0, f"[{tag}] 가로 넘침 {ov}px")
    page.screenshot(path=str(OUT / "stay-kg-390.png"), full_page=True)
    check(not errs, f"[{tag}] 콘솔 에러 {errs[:3]}")
    ctx.close()


def run_geo_fail(browser, base):
    tag = "ko/cn/지오실패"
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, locale="ko-KR")
    serve(ctx, "fail")
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("console", lambda m: errs.append(m.text) if (m.type == "error" and "ERR_FAILED" not in m.text) else None)
    add_places(page, base, "/apps/china/xian-shanghai/", [0, 6])
    page.goto(base + "/apps/china/xian-shanghai/?t=5&v=2", wait_until="load")
    page.wait_for_selector("#planOut .planitem .pctl", timeout=25000)
    page.wait_for_timeout(500)
    legs0 = page.locator("#planOut .legrow").count()
    page.locator("[data-stay-edit='0']").first.click()
    page.wait_for_timeout(300)
    page.fill("#stayName0", "좌표 없는 숙소")
    page.fill("#stayAddr0", "없는 주소 123")
    page.click("[data-stay-save='0']")
    page.wait_for_timeout(1600)
    msg = page.inner_text("#stayMsg0") if page.locator("#stayMsg0").count() else ""
    check("찾지 못했" in msg, f"[{tag}] 안내 문구 {msg[:60]!r}")
    saved = page.evaluate("""() => { const k = Object.keys(localStorage).find(k => /dayStays$/.test(k));
                                    return k ? JSON.parse(localStorage.getItem(k)) : null; }""")
    rec = (saved or {}).get("0") or {}
    check(rec.get("name") == "좌표 없는 숙소" and rec.get("addr") == "없는 주소 123",
          f"[{tag}] 좌표를 못 찾아도 이름·주소는 저장 {rec}")
    check("lat" not in rec, f"[{tag}] 좌표가 없는데 lat 이 있다 {rec}")
    check(page.locator("#planOut .legrow").count() == legs0,
          f"[{tag}] 좌표 없는 숙소 때문에 구간이 사라졌다 {page.locator('#planOut .legrow').count()} / {legs0}")
    check("좌표 없음" in stays(page, 1)["text"] or any("좌표 없음" in r for r in stays(page, 1)["rows"]),
          f"[{tag}] 좌표 없음 표시 {stays(page, 1)}")
    check(stays(page, 1)["on"], f"[{tag}] 좌표를 못 찾아도 숙소 칸은 남는다")
    ov = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
    check(ov <= 0, f"[{tag}] 가로 넘침 {ov}px")
    check(not errs, f"[{tag}] 콘솔 에러 {errs[:3]}")
    ctx.close()


def run_en(browser, base):
    tag = "en/cn/390"
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, locale="en-US")
    serve(ctx, "ok")
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("console", lambda m: errs.append(m.text) if (m.type == "error" and "ERR_FAILED" not in m.text) else None)
    add_places(page, base, "/en/apps/china/xian-shanghai/", [0, 6])
    page.goto(base + "/en/apps/china/xian-shanghai/?t=5&v=2", wait_until="load")
    page.wait_for_selector("#planOut .planitem .pctl", timeout=25000)
    page.wait_for_timeout(500)
    check(page.locator(".staybar [data-stay-edit]").first.inner_text().strip().startswith("🏨"),
          f"[{tag}] 숙소 등록 버튼 글자 {page.locator('.staybar [data-stay-edit]').first.inner_text()!r}")
    opts = page.evaluate("""() => [...document.querySelectorAll('select[data-stayroute=first] option')].map(o => o.textContent)""")
    check(any("Airport" in o for o in opts), f"[{tag}] 첫날 경로 영어 {opts}")
    page.locator("[data-stay-edit='0']").first.click()
    page.wait_for_timeout(300)
    page.fill("#stayName0", "Central Hotel")
    page.fill("#stayAddr0", "Jiaochang Road, Xi'an")
    page.click("[data-stay-save='0']")
    page.wait_for_timeout(1500)
    d = day_text(page, 1)
    check("Check in" in d or "check in" in d.lower(), f"[{tag}] 영어 숙소 줄 {d[:140]!r}")
    ov = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
    check(ov <= 0, f"[{tag}] 가로 넘침 {ov}px")
    page.screenshot(path=str(OUT / "stay-en-390.png"), full_page=True)
    check(not errs, f"[{tag}] 콘솔 에러 {errs[:3]}")
    ctx.close()


OUT = ROOT / "reports" / "planner-stay"


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    socketserver.TCPServer.allow_reuse_address = True
    srv = socketserver.ThreadingTCPServer(
        ("127.0.0.1", PORT), functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT)))
    srv.RequestHandlerClass.log_message = lambda *a, **k: None
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{PORT}"
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            run_cn(browser, base)
            run_jp_mobile(browser, base)
            run_geo_fail(browser, base)
            run_en(browser, base)
            browser.close()
    finally:
        srv.shutdown()
    if fails:
        print(f"\n!! {len(fails)} / {checks} 실패")
        for f in fails[:20]:
            print("  -", f)
        return 1
    print(f"\n==== 일자별 숙소·공항 경로 점검 통과 — {checks}개 확인 ====")
    return 0


if __name__ == "__main__":
    sys.exit(main())
