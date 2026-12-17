#!/usr/bin/env python3
"""차량 없음/있음과 차량 노선 점검 — 05 코스 플래너 · 06 동선 지도 · 통합 미니앱.

동만 님 지적 (2026-12-15):
  "차량이 없음인데 이동수단으로 차가 선택이 되고 있고, 차량 노선도 같이 알려줘"

확인하는 것
  ① 가고시마 `차량 없음`(기본)이면 20km가 넘는 구간도 `대중교통`이다 — `차`가 아니다
  ② `차량 있음`을 고르면 그날의 1.2km 초과 구간이 모두 `차`가 되고, 05·06 두 곳 모두
     🗺️ 차량 노선 버튼이 붙는다 (일본 → 구글 지도 차량 길찾기, 중국 → 高德/Amap)
  ③ 온라인이면 OSRM이 돌려준 주요 도로명·실거리·예상 시간이 구간 아래에 한 줄로 붙고,
     06 동선 지도에 실제 도로 모양(polyline)이 그려진다 — 점선 동선은 그대로 마지막 줄
  ④ OSRM이 안 되면(중국 망·앱 안) 조용히 접는다: 길찾기 버튼만 남고 콘솔 에러 0
  ⑤ `차량 없음`으로 되돌리면 그날의 구간이 모두 대중교통으로 돌아오고, 그날 구간에
     남아 있던 손수 고른 이동수단(legMode)도 함께 비워진다
  ⑥ 한·영 모두 같은 폼·같은 규칙, 390px 가로 넘침 0

    python3 tests/car_route_check.py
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
CACHE = Path("/workspace/.cache/leaflet-1.9.4")
PORT = 8893
OUT = ROOT / "reports" / "car-route"

# 가고시마: 공항(KOJ) → 센간엔 24.7km · 센간엔 → 시로야마 3.6km (모두 1.2km 초과)
JP_PLAN = [["senganen", "shiroyama"], ["ioworld"]]
# 시안: 두 곳 모두 1.2km 초과
CN_PLAN = [["mosque", "bmy"], ["xa-dapiyuan"]]

OSRM_OK = {
    "code": "Ok",
    "routes": [{
        "distance": 25100.0, "duration": 2400.0,
        "geometry": {"type": "LineString", "coordinates": [
            [130.7189, 31.8033], [130.6701, 31.7412], [130.6198, 31.6802], [130.5769, 31.6167]]},
        "legs": [{"distance": 25100.0, "duration": 2400.0, "steps": [
            {"name": "", "ref": "E3", "distance": 18000.0},
            {"name": "国道226号", "ref": "", "distance": 5000.0},
            {"name": "鹿児島市道", "ref": "", "distance": 2100.0}]}],
    }],
    "waypoints": [{"name": "a"}, {"name": "b"}],
}

fails: list[str] = []
checks = 0
osrm_hits = 0


def check(ok, msg):
    global checks
    checks += 1
    if not ok:
        fails.append(msg)
        print("  FAIL " + msg)


def serve(ctx, osrm="ok"):
    def handler(route):
        global osrm_hits
        u = route.request.url
        if "leaflet.js" in u:
            route.fulfill(path=str(CACHE / "leaflet.js"), content_type="application/javascript",
                          headers={"access-control-allow-origin": "*"})
        elif "leaflet.css" in u:
            route.fulfill(path=str(CACHE / "leaflet.css"), content_type="text/css",
                          headers={"access-control-allow-origin": "*"})
        elif "tile.openstreetmap.org" in u:
            route.abort()
        elif "router.project-osrm.org" in u:
            osrm_hits += 1
            if osrm == "ok":
                route.fulfill(body=json.dumps(OSRM_OK), content_type="application/json",
                              headers={"access-control-allow-origin": "*"})
            else:
                route.abort()          # 중국 망·앱 안처럼 바깥 요청이 막힌 경우
        elif "googlesyndication" in u or "adsbygoogle" in u or "script.google.com" in u:
            route.fulfill(body="", content_type="application/javascript")
        else:
            route.continue_()
    ctx.route("**/*", handler)


def seed(page, path, country, lang, plan, dep="2026-12-20", ret="2026-12-21"):
    """담을 곳·날짜를 그 나라·언어의 열쇠에 직접 넣고 새로 연다 (빈 차로 시작)."""
    page.goto(BASE + path + ("&" if "?" in path else "?") + "t=5&v=2", wait_until="load")
    page.evaluate("""([c, lg, plan, dep, ret]) => {
        const p = 'fn.hub.' + c + '.' + lg + '.';
        localStorage.setItem(p + 'planDays', JSON.stringify(plan));
        localStorage.setItem(p + 'days', String(plan.length));
        localStorage.setItem(p + 'v2.depDate', dep);
        localStorage.setItem(p + 'v2.retDate', ret);
        localStorage.setItem(p + 'legMode', '{}');
        localStorage.setItem(p + 'dayCar', '{}');
        localStorage.setItem(p + 'trans', 'transit');
    }""", [country, lang, plan, dep, ret])
    page.reload(wait_until="load")
    page.wait_for_selector("#planOut .planitem", timeout=25000)
    page.wait_for_timeout(700)


def leg_rows(page, scope="#planOut"):
    return page.evaluate("""(scope) => [...document.querySelectorAll(scope + ' .legrow')].map(r => {
        const sel = r.querySelector('select.legsel');
        const box = sel ? sel.getBoundingClientRect() : null;
        const nx = r.nextElementSibling;
        return { mode: sel ? sel.value : null,
                 text: r.innerText.replace(/\\s+/g, ' ').trim(),
                 driveRow: !!nx && nx.classList.contains('driverow'),
                 left: box ? Math.round(box.left * 10) / 10 : null,
                 right: box ? Math.round(box.right * 10) / 10 : null };
    })""", scope)


def drive_rows(page, scope="#planOut"):
    return page.evaluate("""(scope) => [...document.querySelectorAll(scope + ' .driverow')].map(el => ({
        href: (el.querySelector('a.drivego') || {}).href || '',
        label: (el.querySelector('a.drivego') || {}).textContent.trim(),
        target: (el.querySelector('a.drivego') || {}).getAttribute
                ? el.querySelector('a.drivego').getAttribute('target') : null,
        rel: (el.querySelector('a.drivego') || {}).getAttribute
             ? el.querySelector('a.drivego').getAttribute('rel') : null,
        info: (el.querySelector('.drivetxt') || {}).textContent || '' }))""", scope)


def map_state(page):
    return page.evaluate("""() => {
        const polys = [...document.querySelectorAll('#mpWorld polyline')];
        const road = polys.filter(p => /sea|2f6d8a/i.test(p.getAttribute('stroke') || ''));
        const last = polys[polys.length - 1];
        return { rows: [...document.querySelectorAll('#mpLegs .row')].map(r => ({
                    stat: (r.querySelector('.legstat') || {}).textContent || '',
                    mode: (r.querySelector('select.legsel') || {}).value || null })),
                 driveRows: [...document.querySelectorAll('#mpLegs .driverow')].length,
                 roadLines: road.length,
                 roadPts: road.length ? road[0].getAttribute('points').trim().split(/\\s+/).length : 0,
                 lastDashed: !!last && !!last.getAttribute('stroke-dasharray'),
                 lastPts: last ? last.getAttribute('points').trim().split(/\\s+/).length : 0 };
    }""")


def wait_drive_info(page, scope="#planOut"):
    try:
        page.wait_for_function(
            """(scope) => [...document.querySelectorAll(scope + ' .driverow .drivetxt')]
                          .some(e => e.textContent.trim().length > 3)""",
            arg=scope, timeout=6000)
    except Exception:
        pass


def run_jp_ko(browser, size=(1280, 1000)):
    tag = "ko/jp/%d" % size[0]
    ctx = browser.new_context(viewport={"width": size[0], "height": size[1]}, locale="ko-KR")
    serve(ctx)
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("console", lambda m: errs.append(m.text) if (m.type == "error" and "ERR_FAILED" not in m.text) else None)

    seed(page, "/apps/global/?c=jp", "jp", "ko", JP_PLAN)
    page.goto(BASE + "/apps/global/?c=jp&t=5&v=2", wait_until="load")
    page.wait_for_selector("#planOut .planitem", timeout=25000)
    page.wait_for_timeout(700)

    # ① 차량 없음(기본) — 20km 넘는 공항 구간도 대중교통
    rows = leg_rows(page)
    check(len(rows) >= 3, f"[{tag}] 구간 줄 {len(rows)}개")
    check(all(r["mode"] != "drive" for r in rows),
          f"[{tag}] 차량 없음인데 차로 잡힌 구간이 있다 {[(r['text'], r['mode']) for r in rows]}")
    long_rows = [r for r in rows if r["mode"] != "walk"]
    check(long_rows and all(r["mode"] == "transit" for r in long_rows),
          f"[{tag}] 차량 없음 장거리 구간 {[(r['text'], r['mode']) for r in long_rows]}")
    check(any("대중교통" in r["text"] for r in rows), f"[{tag}] 대중교통 글자 {[r['text'] for r in rows]}")
    check("km" in rows[0]["text"], f"[{tag}] 공항 구간 거리 {rows[0]['text']!r}")
    check(page.locator("#planOut .driverow").count() == 0, f"[{tag}] 차량 없음인데 차량 노선 줄이 있다")
    check(page.locator("[data-car='0:no'][aria-pressed='true']").count() == 1,
          f"[{tag}] 차량 없음이 선택 표시되지 않는다")

    # ② 차량 있음 — 그날 구간이 차로, 🗺️ 차량 노선 버튼
    page.click("[data-car='0:yes']")
    page.wait_for_timeout(900)
    rows = leg_rows(page)
    day0 = page.evaluate("""(di) => {
        const bar = document.querySelector('#planOut .carbar[data-carday="' + di + '"]');
        const sec = bar ? bar.closest('.day') : null;
        return sec ? [...sec.querySelectorAll('.legrow')].map(r => r.querySelector('select.legsel').value) : [];
    }""", 0)
    check(day0 and all(m == "drive" for m in day0), f"[{tag}] 차량 있음 1일차 구간 {day0}")
    check(all(r["mode"] == "drive" for r in rows[:len(day0)]), f"[{tag}] 1일차 구간 이동수단 {[r['mode'] for r in rows]}")
    check(rows[len(day0)]["mode"] == "transit",
          f"[{tag}] 2일차는 대중교통이어야 한다 {rows[len(day0)]['mode']!r}")
    check(all(r["driveRow"] for r in rows[:len(day0)]), f"[{tag}] 차 구간에 차량 노선 줄 {[r['driveRow'] for r in rows]}")
    drv = drive_rows(page)
    check(len(drv) == len(day0), f"[{tag}] 05 차량 노선 줄 {len(drv)}개 / 기대 {len(day0)}")
    check(all(d["href"].startswith("https://www.google.com/maps/dir/?api=1") and "travelmode=driving" in d["href"]
              for d in drv), f"[{tag}] 일본 차량 노선 주소 {[d['href'] for d in drv]}")
    check(all("차량 노선" in d["label"] for d in drv), f"[{tag}] 버튼 글자 {[d['label'] for d in drv]}")
    check(all(d["target"] == "_blank" and "noopener" in (d["rel"] or "") for d in drv),
          f"[{tag}] 새 창·noopener {[(d['target'], d['rel']) for d in drv]}")
    # ③ 실제 도로 — OSRM이 준 주요 도로명·실거리·시간
    wait_drive_info(page)
    drv = drive_rows(page)
    check(any("E3" in d["info"] and "国道226号" in d["info"] for d in drv),
          f"[{tag}] 주요 도로명 {[d['info'] for d in drv]}")
    check(any("25.1" in d["info"] and "40" in d["info"] for d in drv),
          f"[{tag}] 실거리·예상 시간 {[d['info'] for d in drv]}")
    check(osrm_hits >= 1, f"[{tag}] OSRM 요청 {osrm_hits}건")
    check(page.locator("[data-car='0:yes'][aria-pressed='true']").count() == 1,
          f"[{tag}] 차량 있음이 선택 표시되지 않는다")
    car_store = page.evaluate("""() => { const k = Object.keys(localStorage).find(k => /dayCar$/.test(k));
                                       return k ? JSON.parse(localStorage.getItem(k)) : null; }""")
    check(car_store == {"0": "car"}, f"[{tag}] 저장된 차량 유무 {car_store}")

    # ⑥ 정렬 — 선택박스 오른쪽 끝은 그대로 (차량 노선 줄은 행 아래 한 줄)
    boxes = [r for r in rows if r["left"] is not None]
    lefts = sorted(set(r["left"] for r in boxes))
    check(max(lefts) - min(lefts) <= 1.0, f"[{tag}] 선택박스 왼쪽 끝 {lefts}")

    # ④ 06 동선 지도 — 같은 구간에 차량 노선, 지도에 실제 도로
    page.goto(BASE + "/apps/global/?c=jp&t=6&v=2", wait_until="load")
    page.wait_for_selector("#mpLegs .row", timeout=25000)
    page.wait_for_timeout(2200)
    wait_drive_info(page, "#mpLegs")
    m = map_state(page)
    drive_rows_map = [r for r in m["rows"] if r["mode"] == "drive"]
    check(len(drive_rows_map) == len(day0), f"[{tag}] 06 차로 가는 구간 {len(drive_rows_map)}줄 / 기대 {len(day0)}")
    check(m["driveRows"] == len(drive_rows_map), f"[{tag}] 06 차량 노선 줄 {m['driveRows']}개 / 차 구간 {len(drive_rows_map)}")
    check(m["roadLines"] >= 2, f"[{tag}] 지도 도로 선 {m['roadLines']}개")
    check(m["roadPts"] >= 4, f"[{tag}] 지도 도로 점 {m['roadPts']}개")
    check(m["lastDashed"] and m["lastPts"] >= 4,
          f"[{tag}] 점선 동선이 마지막 줄이 아니다 (dashed={m['lastDashed']}, {m['lastPts']}점)")
    info = page.evaluate("""() => [...document.querySelectorAll('#mpLegs .driverow .drivetxt')]
        .map(e => e.textContent.trim())""")
    check(any("E3" in t for t in info), f"[{tag}] 06 도로명 {info}")

    # ② 모든 일차에도 적용 → 둘째 날도 차
    page.goto(BASE + "/apps/global/?c=jp&t=5&v=2", wait_until="load")
    page.wait_for_selector("#planOut .legsel", timeout=25000)
    page.wait_for_timeout(700)
    check(page.locator("[data-car-all='1']").count() == 1, f"[{tag}] 모든 일차에도 적용 버튼이 없다")
    page.click("[data-car-all='1']")
    page.wait_for_timeout(900)
    rows = leg_rows(page)
    check(all(r["mode"] == "drive" for r in rows), f"[{tag}] 모든 일차 적용 뒤 {[r['mode'] for r in rows]}")

    # ⑤ 차량 없음으로 되돌리기 — 구간이 대중교통으로, 손수 고른 값도 비운다
    page.select_option("#planOut .legrow select.legsel >> nth=0", "walk")
    page.wait_for_timeout(500)
    over = page.evaluate("""() => { const k = Object.keys(localStorage).find(k => /legMode$/.test(k));
                                   return k ? JSON.parse(localStorage.getItem(k)) : null; }""")
    check(bool(over), f"[{tag}] 구간 손수 고른 값이 저장되지 않았다 {over}")
    page.click("[data-car='0:no']")
    page.wait_for_timeout(900)
    rows = leg_rows(page)
    day0 = page.evaluate("""(di) => {
        const bar = document.querySelector('#planOut .carbar[data-carday="' + di + '"]');
        const sec = bar ? bar.closest('.day') : null;
        return sec ? [...sec.querySelectorAll('.legrow')].map(r => r.querySelector('select.legsel').value) : [];
    }""", 0)
    day1 = page.evaluate("""(di) => {
        const bar = document.querySelector('#planOut .carbar[data-carday="' + di + '"]');
        const sec = bar ? bar.closest('.day') : null;
        return sec ? [...sec.querySelectorAll('.legrow')].map(r => r.querySelector('select.legsel').value) : [];
    }""", 1)
    check(day0 and all(m != "drive" for m in day0), f"[{tag}] 1일차를 차량 없음으로 되돌렸는데 차가 남는다 {day0}")
    check(day0[0] == "transit", f"[{tag}] 되돌린 뒤 공항 구간 {day0[0]!r}")
    check(all(m == "drive" for m in day1), f"[{tag}] 하루씩 고르는 값 — 2일차는 그대로 차여야 한다 {day1}")
    over = page.evaluate("""() => { const k = Object.keys(localStorage).find(k => /legMode$/.test(k));
                                   return k ? JSON.parse(localStorage.getItem(k)) : {}; }""")
    check(not over, f"[{tag}] 차량 없음으로 바꿨는데 손수 고른 값이 남았다 {over}")
    check(page.evaluate("""() => document.querySelectorAll('#planOut .driverow').length""") == len(day1),
          f"[{tag}] 차량 노선 줄이 2일차 것만 남아야 한다")
    page.click("[data-car='1:no']")
    page.wait_for_timeout(800)
    rows = leg_rows(page)
    check(all(r["mode"] != "drive" for r in rows), f"[{tag}] 모두 차량 없음인데 차가 남는다 {[r['mode'] for r in rows]}")
    check(page.locator("#planOut .driverow").count() == 0, f"[{tag}] 차량 없음인데 차량 노선 줄이 남는다")
    ov = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
    check(ov <= 0, f"[{tag}] 가로 넘침 {ov}px")
    if size[0] == 390:
        page.screenshot(path=str(OUT / "car-route-jp-390.png"), full_page=True)
    check(not errs, f"[{tag}] 콘솔 에러 {errs[:3]}")
    ctx.close()


def run_cn(browser):
    """중국 — 高德(Amap) 길찾기, OSRM이 막혀도 조용히 접는다."""
    tag = "ko/cn/1280"
    ctx = browser.new_context(viewport={"width": 1280, "height": 1000}, locale="ko-KR")
    serve(ctx, "fail")
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("console", lambda m: errs.append(m.text) if (m.type == "error" and "ERR_FAILED" not in m.text) else None)

    seed(page, "/apps/global/", "cn", "ko", CN_PLAN)
    page.click("[data-car='0:yes']")
    page.wait_for_timeout(1200)
    rows = leg_rows(page)
    check(any(r["mode"] == "drive" for r in rows), f"[{tag}] 차량 있음인데 차 구간이 없다 {[r['mode'] for r in rows]}")
    drv = drive_rows(page)
    check(len(drv) >= 1, f"[{tag}] 중국 차량 노선 버튼이 없다")
    check(all(d["href"].startswith("https://uri.amap.com/navigation?") for d in drv),
          f"[{tag}] 중국 차량 노선 주소 {[d['href'] for d in drv]}")
    check(all("mode=car" in d["href"] for d in drv), f"[{tag}] Amap 차량 모드 {[d['href'] for d in drv]}")
    check(all(not d["info"].strip() for d in drv),
          f"[{tag}] OSRM이 막혔는데 도로 정보가 붙었다 {[d['info'] for d in drv]}")

    page.goto(BASE + "/apps/global/?t=6&v=2", wait_until="load")
    page.wait_for_selector("#mpLegs .row", timeout=25000)
    page.wait_for_timeout(1500)
    m = map_state(page)
    check(m["driveRows"] >= 1, f"[{tag}] 06 중국 차량 노선 줄 {m['driveRows']}")
    check(m["roadLines"] == 0, f"[{tag}] OSRM 없이 도로 선이 그려졌다 {m['roadLines']}")
    check(m["lastDashed"] and m["lastPts"] >= 4, f"[{tag}] 점선 동선 {m['lastDashed']}/{m['lastPts']}")
    ov = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
    check(ov <= 0, f"[{tag}] 가로 넘침 {ov}px")
    check(not errs, f"[{tag}] 콘솔 에러 {errs[:3]}")
    ctx.close()


def run_en(browser):
    tag = "en/jp/390"
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, locale="en-US")
    serve(ctx)
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("console", lambda m: errs.append(m.text) if (m.type == "error" and "ERR_FAILED" not in m.text) else None)

    seed(page, "/en/apps/global/?c=jp", "jp", "en", JP_PLAN)
    page.click("[data-car='0:yes']")
    page.wait_for_timeout(900)
    rows = leg_rows(page)
    check(any(r["mode"] == "drive" for r in rows), f"[{tag}] 영어판 차 구간 {[r['mode'] for r in rows]}")
    drv = drive_rows(page)
    check(drv and all(d["label"].strip() == "🗺️ Route" for d in drv), f"[{tag}] 영어 버튼 글자 {[d['label'] for d in drv]}")
    wait_drive_info(page)
    drv = drive_rows(page)
    check(any("E3" in d["info"] for d in drv), f"[{tag}] 영어 도로 정보 {[d['info'] for d in drv]}")
    check(page.locator("[data-car='0:no'][aria-pressed='true']").count() == 0, f"[{tag}] 영어 차량 있음 표시")
    ov = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
    check(ov <= 0, f"[{tag}] 가로 넘침 {ov}px")
    page.screenshot(path=str(OUT / "car-route-en-390.png"), full_page=True)
    check(not errs, f"[{tag}] 콘솔 에러 {errs[:3]}")
    ctx.close()


def run_miniapp(browser, base_ws):
    """앱 안 미니앱 — 바깥 요청이 없으니 길찾기 링크만, OSRM 요청 0건·콘솔 에러 0."""
    global osrm_hits
    tag = "mini"
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, locale="ko-KR")
    serve(ctx)
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("console", lambda m: errs.append(m.text) if (m.type == "error" and "ERR_FAILED" not in m.text) else None)
    hits0 = osrm_hits
    url = base_ws + "/mini-apps/global-hub/index.html"
    page.goto(url + ("&" if "?" in url else "?") + "c=jp&t=5&v=2&p=senganen,shiroyama", wait_until="load")
    page.wait_for_selector("#planOut .legsel", timeout=25000)
    page.wait_for_timeout(900)
    check(page.evaluate("() => document.documentElement.getAttribute('data-country')") == "jp",
          f"[{tag}] 일본 페이지가 아니다")
    rows = leg_rows(page)
    check(all(r["mode"] != "drive" for r in rows), f"[{tag}] 차량 없음인데 차 {[r['mode'] for r in rows]}")
    page.click("[data-car='0:yes']")
    page.wait_for_timeout(900)
    rows = leg_rows(page)
    check(any(r["mode"] == "drive" for r in rows), f"[{tag}] 미니앱 차 구간 {[r['mode'] for r in rows]}")
    drv = drive_rows(page)
    check(len(drv) >= 1, f"[{tag}] 미니앱 차량 노선 버튼이 없다")
    check(all(d["href"].startswith("https://www.google.com/maps/dir/") for d in drv),
          f"[{tag}] 미니앱 길찾기 주소 {[d['href'] for d in drv]}")
    check(all(not d["info"].strip() for d in drv), f"[{tag}] 앱 안인데 도로 정보가 붙었다 {[d['info'] for d in drv]}")
    check(osrm_hits == hits0, f"[{tag}] 앱 안에서 바깥 요청을 했다 ({osrm_hits - hits0}건)")
    ov = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
    check(ov <= 0, f"[{tag}] 가로 넘침 {ov}px")
    page.screenshot(path=str(OUT / "car-route-mini-390.png"), full_page=True)
    check(not errs, f"[{tag}] 콘솔 에러 {errs[:3]}")
    ctx.close()


BASE = ""


def main() -> int:
    global BASE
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
    BASE = f"http://127.0.0.1:{PORT}"
    base_ws = f"http://127.0.0.1:{PORT + 1}"
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            run_jp_ko(browser)
            run_jp_ko(browser, (390, 844))
            run_cn(browser)
            run_en(browser)
            run_miniapp(browser, base_ws)
            browser.close()
    finally:
        srv.shutdown()
        srv2.shutdown()
    if fails:
        print(f"\n!! {len(fails)} / {checks} 실패")
        for f in fails[:25]:
            print("  -", f)
        return 1
    print(f"\n==== 차량 없음/있음 · 차량 노선 점검 통과 — {checks}개 확인 ====")
    return 0


if __name__ == "__main__":
    sys.exit(main())
