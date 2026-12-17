#!/usr/bin/env python3
"""숙소만 등록해도 06 동선 지도에 🏨·✈ 핀과 일자별 버튼이 서는지 점검.

동만 님 요청 (2026-12-17):
  "06 동선지도에서 숙소 핀이 표시가 안되고 있어" — 코스에 장소를 한 곳도 담지 않고
  숙소만 등록하면 지도에 🏨가 서지 않던 문제
  + "호텔이 등록이 안되도 일정 버튼은 보이도록 해줘" — 전체·1일차·2일차 버튼을
  숙소·담은 곳과 상관없이 일정이 있으면 늘 보이게

확인하는 것
  ① 담은 곳 0곳 · 숙소 0곳이어도 일정이 있으면 전체·1일차·2일차 버튼이 보인다
  ② 그런 날(세울 것이 하나도 없는 날)을 골라도 에러 없이 지도가 서고, 빈 상태 카드가 이유를 말한다
  ③ 숙소만 등록하면 06에 ✈·🏨 핀과 ✈ → 🏨 구간이 서고, 일자별 버튼도 그대로다
  ④ 1일차 버튼을 누르면 그날 숙소·공항으로 지도가 맞춰진다 (전체 보기보다 가깝게)
  ⑤ 영문 허브도 같은 버튼을 보여 준다
  ⑥ 통합 미니앱에서도 숙소만 등록한 상태로 🏨 핀이 선다
  ⑦ 390px 가로 넘침 0 · 콘솔 에러 0

    python3 tests/map_day_stay_check.py
"""
from __future__ import annotations

import functools
import http.server
import json
import math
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
OUT = ROOT / "reports" / "map-stay"
PORT = 8902
GEO = {"lat": "31.5966", "lon": "130.5570", "display_name": "Tenmonkan, Kagoshima"}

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
            route.fulfill(path="/workspace/.cache/leaflet-1.9.4/leaflet.css", content_type="text/css",
                          headers={"access-control-allow-origin": "*"})
        elif "tile.openstreetmap.org" in u:
            route.abort()
        elif "nominatim.openstreetmap.org" in u:
            route.fulfill(body=json.dumps([GEO], ensure_ascii=False), content_type="application/json",
                          headers={"access-control-allow-origin": "*"})
        elif "googlesyndication" in u or "adsbygoogle" in u or "script.google.com" in u:
            route.fulfill(body="", content_type="application/javascript")
        else:
            route.continue_()
    ctx.route("**/*", handler)


def watch(page):
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("console", lambda m: errs.append(m.text) if (m.type == "error" and "ERR_FAILED" not in m.text) else None)
    return errs


def day_chips(page):
    return page.evaluate("""() => [...document.querySelectorAll('#mpDayChips [data-mapday]')]
        .map(b => ({ label: b.textContent.trim(), on: b.getAttribute('aria-pressed') === 'true' }))""")


def state_of(page):
    return page.evaluate("""() => {
        const g = k => { const key = Object.keys(localStorage).find(x => x.endsWith(k));
                         return key ? JSON.parse(localStorage.getItem(key)) : null; };
        return { planDays: g('planDays') || [], stays: g('dayStays') || {} };
    }""")


def map_info(page):
    return page.evaluate("""() => {
        const stage = document.querySelector('#mpStage').getBoundingClientRect();
        const pins = {};
        [...document.querySelectorAll('#mpStage .vpin')].forEach(v => {
            const r = v.getBoundingClientRect();
            pins[v.textContent.trim()] = { x: r.left + r.width / 2 - stage.left,
                                           y: r.top + r.height / 2 - stage.top };
        });
        return {
            vpins: Object.keys(pins), pins: pins,
            stage: { w: stage.width, h: stage.height },
            rows: [...document.querySelectorAll('#mpLegs .row')].map(r => ({
                n: r.querySelector('.n').textContent.replace(/\\s+/g, ' ').trim(),
                stat: (r.querySelector('.legstat') || {}).textContent || '' })),
            days: [...document.querySelectorAll('#mpLegs .legday')].map(b => b.innerText.replace(/\\s+/g, ' ').trim()),
            empty: (() => { const e = document.querySelector('#mpEmpty');
                            return e ? e.innerText.replace(/\\s+/g, ' ').trim() : ''; })(),
            legsHint: (document.querySelector('#mpLegs') || {}).innerText || '',
        };
    }""")


def inside(pin, stage, pad=6):
    return (pin is not None and -pad <= pin["x"] <= stage["w"] + pad and -pad <= pin["y"] <= stage["h"] + pad)


def run_no_stay(browser, base):
    """담은 곳 0곳 · 숙소 0곳 — 일정 버튼은 보이고, 빈 날을 골라도 에러가 없다."""
    tag = "jp/숙소없음/390"
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, locale="ko-KR")
    serve(ctx)
    page = ctx.new_page()
    errs = watch(page)
    page.goto(base + "/apps/global/?c=jp&t=6&v=2", wait_until="load")
    page.wait_for_selector("#mpDayChips [data-mapday]", timeout=25000)
    page.wait_for_timeout(900)
    chips = day_chips(page)
    check([c["label"] for c in chips] == ["전체", "1일차", "2일차"],
          f"[{tag}] 숙소·장소가 없을 때 일자별 버튼 {[c['label'] for c in chips]}")
    check(chips and chips[0]["on"], f"[{tag}] 처음에 '전체'가 선택돼 있지 않다 {chips}")
    st = state_of(page)
    check(st["planDays"] == [[], []], f"[{tag}] 일정 저장값 {st['planDays']}")
    check(not st["stays"], f"[{tag}] 숙소가 없는데 저장값이 있다 {st['stays']}")
    m = map_info(page)
    check(not m["vpins"], f"[{tag}] 등록한 숙소가 없는데 🏨·✈ 핀이 있다 {m['vpins']}")
    check(not m["empty"], f"[{tag}] 아직 '전체'인데 빈 상태 카드가 떠 있다 {m['empty']!r}")

    # ①② 빈 날을 골라도 지도는 서고 이유를 말한다
    page.click("#mpDayChips [data-mapday='0']")
    page.wait_for_timeout(900)
    m = map_info(page)
    check("동선이 없습니다" in m["empty"], f"[{tag}] 담은 곳도 숙소도 없는 날 빈 상태 카드 {m['empty'][:80]!r}")
    check(day_chips(page)[1]["on"], f"[{tag}] 1일차 버튼이 선택 표시되지 않는다 {day_chips(page)}")
    check(not errs, f"[{tag}] 빈 날 선택 콘솔 에러 {errs[:3]}")

    page.click("#mpDayChips [data-mapday='1']")
    page.wait_for_timeout(800)
    m2 = map_info(page)
    check("동선이 없습니다" in m2["empty"], f"[{tag}] 2일차 빈 상태 카드 {m2['empty'][:80]!r}")
    page.click("#mpDayChips [data-mapday='-1']")
    page.wait_for_timeout(800)
    check(not map_info(page)["empty"], f"[{tag}] '전체'로 돌아왔는데 빈 상태 카드가 남는다")
    ov = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
    check(ov <= 0, f"[{tag}] 가로 넘침 {ov}px")
    check(not errs, f"[{tag}] 콘솔 에러 {errs[:3]}")
    ctx.close()


def register_stay_only(page, base, path):
    """05 코스 플래너에서 장소는 한 곳도 담지 않고 숙소만 등록한다."""
    tag = path
    page.goto(base + path + ("&" if "?" in path else "?") + "t=5&v=2", wait_until="load")
    page.wait_for_selector(".staybar [data-stay-edit]", timeout=25000)
    page.wait_for_timeout(600)
    check(page.locator(".staybar").count() == 1,
          f"[{tag}] 1박 2일 숙소 칸 {page.locator('.staybar').count()}개")
    page.locator("[data-stay-edit='0']").first.click()
    page.wait_for_timeout(500)
    rows = page.locator("#stayResults0 [data-stay-take]")
    check(rows.count() >= 5, f"[{tag}] 숙소 조회 목록 {rows.count()}곳")
    rows.first.click()
    page.wait_for_timeout(1000)
    st = state_of(page)
    rec = (st["stays"] or {}).get("0") or {}
    check(bool(rec.get("name")), f"[{tag}] 숙소가 저장되지 않았다 {st['stays']}")
    check(rec.get("lat") is not None and rec.get("lon") is not None,
          f"[{tag}] 숙소 좌표 {rec.get('lat')}, {rec.get('lon')}")
    check(all(not d for d in st["planDays"]), f"[{tag}] 담은 곳이 있는데 0곳이 아니다 {st['planDays']}")
    return rec


def run_stay_only(browser, base):
    """장소 0곳 + 숙소만 등록 — 06에 🏨·✈ 핀과 일자별 버튼, 1일차에 지도가 그날로 맞춰진다."""
    tag = "jp/숙소만/390"
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, locale="ko-KR")
    serve(ctx)
    page = ctx.new_page()
    errs = watch(page)
    rec = register_stay_only(page, base, "/apps/global/?c=jp")

    page.goto(base + "/apps/global/?c=jp&t=6&v=2", wait_until="load")
    page.wait_for_selector("#mpStage .vpin", timeout=25000)
    page.wait_for_timeout(1300)
    chips = day_chips(page)
    check([c["label"] for c in chips] == ["전체", "1일차", "2일차"],
          f"[{tag}] 숙소만 등록했을 때 일자별 버튼 {[c['label'] for c in chips]}")
    m = map_info(page)
    check(sorted(m["vpins"]) == ["✈", "🏨"], f"[{tag}] 지도 핀 {m['vpins']} / 숙소만 등록")
    check(any("✈ → 🏨" in r["n"] for r in m["rows"]), f"[{tag}] ✈ → 🏨 구간 {[r['n'] for r in m['rows']]}")
    check(any("🏨 → ✈" in r["n"] for r in m["rows"]), f"[{tag}] 🏨 → ✈ 구간(마지막 날) {[r['n'] for r in m['rows']]}")
    check(m["days"] and "0 곳" not in " ".join(m["days"]),
          f"[{tag}] 일자 머리글에 담은 곳 0곳이 적혀 있다 {m['days']}")
    check(not m["empty"], f"[{tag}] 핀이 서는데 빈 상태 카드가 떠 있다 {m['empty']!r}")
    all_pins = dict(m["pins"])
    check(inside(all_pins.get("✈"), m["stage"]) and inside(all_pins.get("🏨"), m["stage"]),
          f"[{tag}] 전체 보기 핀이 지도 밖 {all_pins} / {m['stage']}")
    d_all = math.dist((all_pins["✈"]["x"], all_pins["✈"]["y"]), (all_pins["🏨"]["x"], all_pins["🏨"]["y"])) \
        if len(all_pins) == 2 else 0
    page.screenshot(path=str(OUT / "stay-pin-390.png"), full_page=True)

    # ④ 1일차 — 그날 숙소·공항으로 지도가 맞춰진다
    page.click("#mpDayChips [data-mapday='0']")
    page.wait_for_timeout(1000)
    m1 = map_info(page)
    p1 = dict(m1["pins"])
    check(sorted(m1["vpins"]) == ["✈", "🏨"], f"[{tag}] 1일차 핀 {m1['vpins']}")
    check(inside(p1.get("✈"), m1["stage"]) and inside(p1.get("🏨"), m1["stage"]),
          f"[{tag}] 1일차 핀이 지도 밖 {p1} / {m1['stage']}")
    d_day = math.dist((p1["✈"]["x"], p1["✈"]["y"]), (p1["🏨"]["x"], p1["🏨"]["y"])) if len(p1) == 2 else 0
    check(d_day > d_all * 1.4, f"[{tag}] 1일차가 그날로 확대되지 않았다 전체 {d_all:.0f}px → 1일차 {d_day:.0f}px")
    check(any("✈ → 🏨" in r["n"] for r in m1["rows"]), f"[{tag}] 1일차 구간 {[r['n'] for r in m1['rows']]}")
    check(not m1["empty"], f"[{tag}] 1일차에 빈 상태 카드 {m1['empty']!r}")
    page.screenshot(path=str(OUT / "stay-day1-390.png"), full_page=True)

    # 마지막 날 — 전날 숙소에서 공항으로
    page.click("#mpDayChips [data-mapday='1']")
    page.wait_for_timeout(900)
    m2 = map_info(page)
    check(sorted(m2["vpins"]) == ["✈", "🏨"], f"[{tag}] 마지막 날 핀 {m2['vpins']}")
    check(any("🏨 → ✈" in r["n"] for r in m2["rows"]), f"[{tag}] 마지막 날 구간 {[r['n'] for r in m2['rows']]}")
    page.click("#mpDayChips [data-mapday='-1']")
    page.wait_for_timeout(700)
    check(sorted(map_info(page)["vpins"]) == ["✈", "🏨"], f"[{tag}] '전체'로 돌아오기")

    # 새로 고쳐도 그대로
    page.reload(wait_until="load")
    page.wait_for_selector("#mpStage .vpin", timeout=25000)
    page.wait_for_timeout(1200)
    check(sorted(map_info(page)["vpins"]) == ["✈", "🏨"], f"[{tag}] 새로 고친 뒤 핀 {map_info(page)['vpins']}")
    check([c["label"] for c in day_chips(page)] == ["전체", "1일차", "2일차"], f"[{tag}] 새로 고친 뒤 버튼")
    ov = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
    check(ov <= 0, f"[{tag}] 가로 넘침 {ov}px")
    check(not errs, f"[{tag}] 콘솔 에러 {errs[:3]}")
    ctx.close()


def run_en(browser, base):
    """영문 허브도 숙소·장소가 없어도 일자별 버튼을 보여 준다."""
    tag = "en/jp/390"
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, locale="en-US")
    serve(ctx)
    page = ctx.new_page()
    errs = watch(page)
    page.goto(base + "/en/apps/global/?c=jp&t=6&v=2", wait_until="load")
    page.wait_for_selector("#mpDayChips [data-mapday]", timeout=25000)
    page.wait_for_timeout(800)
    labels = [c["label"] for c in day_chips(page)]
    check(labels == ["All", "Day 1", "Day 2"], f"[{tag}] 영어 일자별 버튼 {labels}")
    page.click("#mpDayChips [data-mapday='0']")
    page.wait_for_timeout(700)
    m = map_info(page)
    check("no route yet" in m["empty"], f"[{tag}] 영어 빈 상태 카드 {m['empty'][:80]!r}")
    ov = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
    check(ov <= 0, f"[{tag}] 가로 넘침 {ov}px")
    check(not errs, f"[{tag}] 콘솔 에러 {errs[:3]}")
    ctx.close()


def run_miniapp(browser, base):
    """통합 미니앱 — 장소 0곳에 숙소만 등록해도 🏨 핀이 서고 버튼이 보인다."""
    tag = "mini/숙소만"
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, locale="ko-KR")
    serve(ctx)
    page = ctx.new_page()
    errs = watch(page)
    url = base + "/mini-apps/global-hub/index.html"
    page.goto(url + ("&" if "?" in url else "?") + "t=4", wait_until="load")
    page.wait_for_selector(".tabbar #tab-4", timeout=25000)
    page.wait_for_timeout(600)
    page.click(".fn-countries [data-country='jp']")
    page.wait_for_timeout(1200)
    page.goto(url + ("&" if "?" in url else "?") + "t=6&v=2", wait_until="load")
    page.wait_for_selector("#mpDayChips [data-mapday]", timeout=25000)
    page.wait_for_timeout(900)
    check([c["label"] for c in day_chips(page)] == ["전체", "1일차", "2일차"],
          f"[{tag}] 미니앱 일자별 버튼 {[c['label'] for c in day_chips(page)]}")
    page.goto(url + ("&" if "?" in url else "?") + "t=5&v=2", wait_until="load")
    page.wait_for_selector(".staybar [data-stay-edit]", timeout=25000)
    page.wait_for_timeout(700)
    page.locator("[data-stay-edit='0']").first.click()
    page.wait_for_timeout(500)
    page.locator("#stayResults0 [data-stay-take]").first.click()
    page.wait_for_timeout(1000)
    page.goto(url + ("&" if "?" in url else "?") + "t=6&v=2", wait_until="load")
    page.wait_for_selector("#mpStage .vpin", timeout=25000)
    page.wait_for_timeout(1200)
    vp = sorted(map_info(page)["vpins"])
    check(vp == ["✈", "🏨"], f"[{tag}] 미니앱 지도 핀 {vp}")
    ov = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
    check(ov <= 0, f"[{tag}] 가로 넘침 {ov}px")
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
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            run_no_stay(browser, f"http://127.0.0.1:{PORT}")
            run_stay_only(browser, f"http://127.0.0.1:{PORT}")
            run_en(browser, f"http://127.0.0.1:{PORT}")
            run_miniapp(browser, f"http://127.0.0.1:{PORT + 1}")
            browser.close()
    finally:
        srv.shutdown()
        srv2.shutdown()
    if fails:
        print(f"\n!! {len(fails)} / {checks} 실패")
        for f in fails[:20]:
            print("  -", f)
        return 1
    print(f"\n==== 일자별 버튼·숙소 핀 점검 통과 — {checks}개 확인 ====")
    return 0


if __name__ == "__main__":
    sys.exit(main())
