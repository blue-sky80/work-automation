#!/usr/bin/env python3
"""내 위치 점검 — 동선 지도의 「📍 내 위치」 버튼이 파란 점을 찍고 지도와 함께 움직이는가.

동만 님이 요청한 기능의 회귀 검사다. 위치는 브라우저의 Geolocation을 그대로 쓴다.
  · 성공은 Playwright가 넣어 주는 실제 geolocation 좌표(시안 종루 34.261, 108.942)로
  · 거부·미지원·시간 초과는 코드 1/2/3을 돌려주는 스텁으로

확인하는 것
  ① 4개 허브(ko/en × 중국/일본)와 통합 미니앱에 버튼이 있고, 언어에 맞는 이름이 붙는다
  ② 실지도(map-live): 누르면 파란 점이 좌표에 찍히고(오차 1.5px 이내) 지도가 그곳으로 이동(줌 14~16)
  ③ 드래그·휠 줌·＋버튼 뒤에도 파란 점이 latLngToContainerPoint와 0px대로 붙어 있다
  ④ 다시 누르면 이동해 있던 지도가 내 위치로 돌아온다
  ⑤ 도면 폴백(미니앱·중국 망): 같은 자리의 장소 핀과 겹쳐 찍히고, 확대·끌기에 똑같이 따라온다
  ⑥ 권한 거부 / 미지원 / 시간 초과 → 깨지지 않고 안내 문구가 뜨며 콘솔 에러 0건
  ⑦ 390px 모바일: 가로 넘침 0px, 버튼이 줌 버튼·통역기 버튼과 겹치지 않는다
  ⑧ 스크린샷을 남긴다

    python3 tests/my_location_check.py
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
import urllib.request
from pathlib import Path

os.environ["LD_LIBRARY_PATH"] = (
    "/workspace/.cache/chromium-sysroot/usr/lib/x86_64-linux-gnu:"
    "/workspace/.libs/usr/lib/x86_64-linux-gnu:" + os.environ.get("LD_LIBRARY_PATH", "")
)
from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT.parent
SHOTS = Path("/workspace/handoffs/📍-동선-지도에-내-위치로-가기-추가/shots")
PORT = 8847
MINI_PORT = 8848
CDN = "https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/"
CACHE = Path("/workspace/.cache/leaflet-1.9.4")
PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360000002000001e221bc330000000049454e44ae426082"
)

# 시안 종루 — data(ko-cn.json)의 place id 'tower'와 같은 WGS84 좌표
LAT, LON = 34.261, 108.942

fails: list[str] = []
notes: list[str] = []


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def check(cond, msg):
    if not cond:
        fails.append(msg)
    return cond


def leaflet_files():
    CACHE.mkdir(parents=True, exist_ok=True)
    out = {}
    for name in ("leaflet.js", "leaflet.css"):
        p = CACHE / name
        if not p.exists() or p.stat().st_size < 1000:
            with urllib.request.urlopen(CDN + name, timeout=30) as r:
                p.write_bytes(r.read())
        out[name] = p
    return out


def serve_routes(ctx, libs, tiles=True):
    """tiles=True: Leaflet and a 1×1 tile are served locally (map-live). tiles=False: the
    library comes back empty, so no map is built at all (the drawn-map fallback of the
    mini-app and of a blocked network) without a failed request of its own."""
    def handler(route):
        url = route.request.url
        if "leaflet.js" in url:
            if tiles:
                route.fulfill(path=str(libs["leaflet.js"]), content_type="application/javascript",
                              headers={"access-control-allow-origin": "*"})
            else:
                route.fulfill(body="", content_type="application/javascript")
        elif "leaflet.css" in url:
            if tiles:
                route.fulfill(path=str(libs["leaflet.css"]), content_type="text/css",
                              headers={"access-control-allow-origin": "*"})
            else:
                route.fulfill(body="", content_type="text/css")
        elif "tile.openstreetmap.org" in url:
            if tiles:
                route.fulfill(body=PNG, content_type="image/png",
                              headers={"access-control-allow-origin": "*"})
            else:
                route.abort()
        elif "googlesyndication" in url or "adsbygoogle" in url:
            route.fulfill(body="", content_type="application/javascript")
        else:
            route.continue_()
    ctx.route("**/*", handler)


MEASURE = r"""
(arg) => {
  const LAT = arg.LAT, LON = arg.LON;
  const stage = document.getElementById('mpStage');
  const dot = document.getElementById('mpMeDot');
  const map = window.MPT && window.MPT.map;
  const btn = document.getElementById('mpMeBtn');
  const tower = document.querySelector('.pin[data-pin="tower"]');
  const rect = el => { const q = el.getBoundingClientRect();
                       return { x: q.left, y: q.top, w: q.width, h: q.height }; };
  const msgs = document.getElementById('mpMeMsg');
  return {
    live: document.documentElement.classList.contains('map-live'),
    hasBtn: !!btn,
    btnText: btn ? btn.textContent.trim() : '',
    btnRect: btn ? rect(btn) : null,
    msg: msgs ? msgs.textContent : '',
    msgRole: msgs ? (msgs.getAttribute('role') || '') : '',
    dot: dot ? { x: dot.offsetLeft, y: dot.offsetTop, z: getComputedStyle(dot).zIndex } : null,
    core: dot ? getComputedStyle(dot.querySelector('.me-core')).backgroundColor : null,
    tower: tower ? { x: tower.offsetLeft, y: tower.offsetTop } : null,
    expect: map ? (() => { const q = map.latLngToContainerPoint([LAT, LON]);
                           return { x: q.x, y: q.y }; })() : null,
    center: map ? [map.getCenter().lat, map.getCenter().lng] : null,
    zoom: map ? map.getZoom() : null,
    zoomRect: (() => { const z = document.querySelector('.mpzoom'); return z ? rect(z) : null; })(),
    fabRect: (() => { const f = document.getElementById('itrOpen'); return f ? rect(f) : null; })(),
    stageRect: stage ? rect(stage) : null,
    overflow: document.documentElement.scrollWidth - innerWidth
  };
}
"""


def probe(page):
    return page.evaluate(MEASURE, {"LAT": LAT, "LON": LON})


def intersect(a, b):
    if not a or not b:
        return 0.0
    w = min(a["x"] + a["w"], b["x"] + b["w"]) - max(a["x"], b["x"])
    h = min(a["y"] + a["h"], b["y"] + b["h"]) - max(a["y"], b["y"])
    return max(0.0, w) * max(0.0, h)


def km(a, b):
    return math.dist(a, b) * 111000


def open_map(page, base, path, ids=None):
    page.goto(base + path, wait_until="load")
    if ids:
        sel = json.dumps({i: True for i in ids})
        order = ",".join(ids)
        page.evaluate("([sel, order]) => { const k = document.documentElement.dataset.country === 'jp' ? 'jp' : 'cn';"
                      " const lg = document.documentElement.lang;"
                      " localStorage.setItem('fn.hub.' + k + '.' + lg + '.sel', sel);"
                      " localStorage.setItem('fn.hub.' + k + '.' + lg + '.selOrder', order);"
                      " localStorage.setItem('fn.hub.' + k + '.' + lg + '.tab', '5'); }", [sel, order])
        page.goto(base + path, wait_until="load")
    page.wait_for_selector("#mpMeBtn", timeout=20000)
    page.wait_for_timeout(400)


def drag(page, dx, dy, steps=10):
    box = page.locator("#mpStage").bounding_box()
    p = page.evaluate("""() => {
      const st = document.getElementById('mpStage').getBoundingClientRect();
      for (const [fx, fy] of [[0.2,0.8],[0.8,0.25],[0.5,0.55]]) {
        const x = st.left + st.width * fx, y = st.top + st.height * fy;
        const el = document.elementFromPoint(x, y);
        if (el && el.closest('#mpStage') && !el.closest('.pin,.mpzoom,#mpMeBtn')) return { x, y };
      }
      return null;
    }""")
    if not p:
        return False
    page.mouse.move(p["x"], p["y"])
    page.mouse.down()
    for i in range(1, steps + 1):
        page.mouse.move(p["x"] + dx * i / steps, p["y"] + dy * i / steps)
    page.mouse.up()
    page.wait_for_timeout(700)
    return True


def run_live(browser, libs, base):
    ctx = browser.new_context(viewport={"width": 1280, "height": 1000}, locale="ko-KR",
                              geolocation={"latitude": LAT, "longitude": LON, "accuracy": 8},
                              permissions=["geolocation"])
    serve_routes(ctx, libs, tiles=True)
    page = ctx.new_page()
    errs = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    open_map(page, base, "/apps/china/xian-shanghai/?r=xian&t=5", ids=["tower", "bmy", "huaqing"])
    page.wait_for_function("() => document.documentElement.classList.contains('map-live')", timeout=20000)
    page.wait_for_timeout(500)

    m0 = probe(page)
    check(m0["hasBtn"], "[live] 「내 위치」 버튼이 없다")
    check(m0["btnText"].endswith("내 위치"), f"[live] 버튼 이름 {m0['btnText']!r}")
    check(m0["dot"] is None, "[live] 누르기 전에 파란 점이 이미 떠 있다")
    check(m0["msgRole"] == "status", f"[live] 안내 문구 role={m0['msgRole']!r}")

    page.click("#mpMeBtn")
    page.wait_for_function("() => !!document.getElementById('mpMeDot')", timeout=15000)
    page.wait_for_timeout(900)
    m1 = probe(page)
    check(m1["dot"] is not None, "[live] 버튼을 눌러도 파란 점이 안 뜬다")
    if m1["dot"]:
        d = math.hypot(m1["dot"]["x"] - m1["expect"]["x"], m1["dot"]["y"] - m1["expect"]["y"])
        notes.append(f"[live] 파란 점 오차 {d:.2f}px · 줌 {m1['zoom']} · 중심-내위치 {km(m1['center'], [LAT, LON]):.0f}m")
        check(d <= 1.5, f"[live] 파란 점이 좌표에서 {d:.1f}px 벗어남")
        check(int(m1["dot"]["z"]) > 4, f"[live] 파란 점 z-index {m1['dot']['z']} — 핀 아래에 깔린다")
        check("47, 109, 246" in (m1["core"] or "") or "rgb(47, 109, 246)" in (m1["core"] or ""),
              f"[live] 파란 점 색 {m1['core']!r}")
    check(14 <= (m1["zoom"] or 0) <= 16, f"[live] 내 위치로 갈 때 줌 {m1['zoom']} (14~16 기대)")
    check(km(m1["center"], [LAT, LON]) < 60, f"[live] 지도 중심이 내 위치에서 {km(m1['center'], [LAT, LON]):.0f}m")
    check("내 위치" in m1["msg"], f"[live] 안내 문구 {m1['msg']!r}")

    # 드래그 → 점이 좌표를 따라간다
    check(drag(page, -170, -90), "[live] 끌 지점을 찾지 못했다")
    m2 = probe(page)
    if m2["dot"]:
        d = math.hypot(m2["dot"]["x"] - m2["expect"]["x"], m2["dot"]["y"] - m2["expect"]["y"])
        notes.append(f"[live] 끌기(-170,-90) → 중심 {km(m1['center'], m2['center']):.0f}m 이동, 점 오차 {d:.2f}px")
        check(d <= 1.5, f"[live] 끌고 난 뒤 파란 점이 좌표에서 {d:.1f}px 벗어남")
        check(m2["dot"]["x"] < m1["dot"]["x"] - 20, "[live] 끌었는데 점이 따라오지 않는다")

    # 휠 줌
    z0 = m2["zoom"]
    box = page.locator("#mpStage").bounding_box()
    page.mouse.move(box["x"] + box["width"] * 0.5, box["y"] + box["height"] * 0.45)
    page.mouse.wheel(0, -400)
    page.wait_for_timeout(800)
    m3 = probe(page)
    if m3["dot"]:
        d = math.hypot(m3["dot"]["x"] - m3["expect"]["x"], m3["dot"]["y"] - m3["expect"]["y"])
        notes.append(f"[live] 휠 줌 {z0}→{m3['zoom']} · 점 오차 {d:.2f}px")
        check(m3["zoom"] > z0, f"[live] 휠 확대가 안 된다 {z0}→{m3['zoom']}")
        check(d <= 1.5, f"[live] 확대 뒤 파란 점이 좌표에서 {d:.1f}px 벗어남")

    # ＋버튼
    page.click("#mpIn")
    page.wait_for_timeout(700)
    m4 = probe(page)
    if m4["dot"]:
        d = math.hypot(m4["dot"]["x"] - m4["expect"]["x"], m4["dot"]["y"] - m4["expect"]["y"])
        check(d <= 1.5, f"[live] ＋ 확대 뒤 파란 점이 좌표에서 {d:.1f}px 벗어남")

    # 다시 누르면 내 위치로 복귀
    page.click("#mpMeBtn")
    page.wait_for_timeout(1200)
    m5 = probe(page)
    notes.append(f"[live] 다시 누름 → 중심-내위치 {km(m5['center'], [LAT, LON]):.0f}m · 줌 {m5['zoom']}")
    check(km(m5["center"], [LAT, LON]) < 60, f"[live] 다시 눌러도 내 위치로 돌아오지 않는다 ({km(m5['center'], [LAT, LON]):.0f}m)")

    # 전체 보기 뒤에도 점은 자기 좌표에 있다
    page.click("#mpFit")
    page.wait_for_timeout(900)
    m6 = probe(page)
    if m6["dot"]:
        d = math.hypot(m6["dot"]["x"] - m6["expect"]["x"], m6["dot"]["y"] - m6["expect"]["y"])
        check(d <= 1.5, f"[live] 전체 보기 뒤 파란 점이 좌표에서 {d:.1f}px 벗어남")

    page.locator("#mpStage").screenshot(path=str(SHOTS / "live-1280-map.png"))
    check(not errs, f"[live] 콘솔/페이지 에러 {errs[:3]}")
    ctx.close()


def run_fallback(browser, libs, base):
    """도면 폴백(타일 없음·미니앱) — 같은 자리의 핀과 겹쳐 찍히고 함께 움직이는가."""
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, locale="ko-KR",
                              geolocation={"latitude": LAT, "longitude": LON, "accuracy": 12},
                              permissions=["geolocation"])
    serve_routes(ctx, libs, tiles=False)
    page = ctx.new_page()
    errs = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    open_map(page, base, "/apps/china/xian-shanghai/?r=xian&t=5", ids=["tower", "bmy", "huaqing"])
    page.wait_for_timeout(1200)

    m0 = probe(page)
    check(not m0["live"], "[fallback] 타일이 없는데 map-live가 켜졌다")
    check(m0["overflow"] == 0, f"[fallback] 390px 가로 넘침 {m0['overflow']}px")
    page.click("#mpMeBtn")
    page.wait_for_function("() => !!document.getElementById('mpMeDot')", timeout=15000)
    page.wait_for_timeout(700)
    m1 = probe(page)
    check(m1["dot"] is not None, "[fallback] 버튼을 눌러도 파란 점이 안 뜬다")
    if m1["dot"] and m1["tower"]:
        d = math.hypot(m1["dot"]["x"] - m1["tower"]["x"], m1["dot"]["y"] - m1["tower"]["y"])
        notes.append(f"[fallback] 점-종루 핀 오차 {d:.2f}px · 지도 안 {m1['dot']['x']:.0f},{m1['dot']['y']:.0f}")
        check(d <= 1.0, f"[fallback] 같은 좌표의 핀과 {d:.1f}px 어긋난다")
    check(m1["overflow"] == 0, f"[fallback] 내 위치 뒤 390px 가로 넘침 {m1['overflow']}px")

    # 확대 → 점과 핀이 같은 비율로 벌어진다(둘 다 같은 투영을 쓴다)
    page.click("#mpIn")
    page.wait_for_timeout(400)
    m2 = probe(page)
    if m2["dot"] and m2["tower"]:
        d = math.hypot(m2["dot"]["x"] - m2["tower"]["x"], m2["dot"]["y"] - m2["tower"]["y"])
        check(d <= 1.0, f"[fallback] 확대 뒤 점이 핀에서 {d:.1f}px 벗어남")
        notes.append(f"[fallback] ＋ 확대 뒤 점-핀 오차 {d:.2f}px")

    # 끌기 → 점과 핀의 변위가 같다
    before = m2
    check(drag(page, -80, -50), "[fallback] 끌 지점을 찾지 못했다")
    m3 = probe(page)
    if m3["dot"] and m3["tower"] and before["dot"] and before["tower"]:
        dd = (m3["dot"]["x"] - before["dot"]["x"], m3["dot"]["y"] - before["dot"]["y"])
        dt = (m3["tower"]["x"] - before["tower"]["x"], m3["tower"]["y"] - before["tower"]["y"])
        notes.append(f"[fallback] 끌기(-80,-50) 변위 점 {dd[0]:.0f},{dd[1]:.0f} · 핀 {dt[0]:.0f},{dt[1]:.0f}")
        check(abs(dd[0] - dt[0]) <= 1 and abs(dd[1] - dt[1]) <= 1,
              f"[fallback] 점과 핀의 변위가 다르다 {dd} vs {dt}")
        check(dd[0] < -40, f"[fallback] 끌어도 점이 따라오지 않는다 {dd}")

    page.screenshot(path=str(SHOTS / "fallback-390-map.png"), full_page=False)
    check(not errs, f"[fallback] 콘솔/페이지 에러 {errs[:3]}")
    ctx.close()


STUB_DENY = """
Object.defineProperty(navigator, 'geolocation', { configurable: true, value: {
  getCurrentPosition: function (ok, err) { setTimeout(function () { err({ code: 1, message: 'User denied Geolocation' }); }, 30); },
  watchPosition: function () { return 1; }, clearWatch: function () {}
} });
"""
STUB_NONE = """
Object.defineProperty(navigator, 'geolocation', { configurable: true, value: undefined });
"""
STUB_TIMEOUT = """
Object.defineProperty(navigator, 'geolocation', { configurable: true, value: {
  getCurrentPosition: function (ok, err) { setTimeout(function () { err({ code: 3, message: 'Timeout' }); }, 30); },
  watchPosition: function () { return 1; }, clearWatch: function () {}
} });
"""


def run_errors(browser, libs, base):
    cases = [
        ("/apps/china/xian-shanghai/?r=xian&t=5", "ko", STUB_DENY, "권한"),
        ("/apps/china/xian-shanghai/?r=xian&t=5", "ko", STUB_NONE, "브라우저"),
        ("/apps/china/xian-shanghai/?r=xian&t=5", "ko", STUB_TIMEOUT, "확인하지 못했습니다"),
        ("/en/apps/japan/kagoshima/?t=5", "en", STUB_DENY, "permission"),
    ]
    for path, lg, stub, want in cases:
        ctx = browser.new_context(viewport={"width": 390, "height": 844}, locale="en-US" if lg == "en" else "ko-KR")
        ctx.add_init_script(stub)
        serve_routes(ctx, libs, tiles=False)
        page = ctx.new_page()
        errs = []
        page.on("pageerror", lambda e: errs.append(str(e)))
        page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
        open_map(page, base, path)
        page.click("#mpMeBtn")
        page.wait_for_timeout(500)
        m = probe(page)
        notes.append(f"[{lg}/{want}] 안내 {m['msg']!r}")
        check(want.lower() in m["msg"].lower(), f"[{lg}/{want}] 안내 문구 {m['msg']!r}")
        check(m["dot"] is None, f"[{lg}/{want}] 위치를 못 받았는데 점이 떴다")
        check(m["overflow"] == 0, f"[{lg}/{want}] 가로 넘침 {m['overflow']}px")
        check(page.evaluate("() => !document.getElementById('mpMeBtn').disabled"),
              f"[{lg}/{want}] 실패 뒤 버튼이 비활성으로 남았다")
        check(not errs, f"[{lg}/{want}] 콘솔 에러 {errs[:2]}")
        ctx.close()
    # 언어별 버튼 이름
    for path, want in [("/apps/china/xian-shanghai/?t=5", "내 위치"),
                       ("/apps/japan/kagoshima/?t=5", "내 위치"),
                       ("/en/apps/china/xian-shanghai/?t=5", "My location"),
                       ("/en/apps/japan/kagoshima/?t=5", "My location")]:
        ctx = browser.new_context(viewport={"width": 390, "height": 844})
        serve_routes(ctx, libs, tiles=False)
        page = ctx.new_page()
        open_map(page, base, path)
        m = probe(page)
        check(want in m["btnText"], f"{path} 버튼 이름 {m['btnText']!r} != {want!r}")
        check(intersect(m["btnRect"], m["zoomRect"]) == 0, f"{path} 버튼이 줌 컨트롤과 겹친다")
        check(intersect(m["btnRect"], m["fabRect"]) == 0, f"{path} 버튼이 통역기 버튼과 겹친다")
        r = m["btnRect"]
        check(r["x"] >= 0 and r["x"] + r["w"] <= 390, f"{path} 버튼이 화면 밖 {r}")
        ctx.close()


def run_japan(browser, libs, base):
    """일본 허브 — 가고시마 센간엔 좌표로 눌러 그 자리 핀과 겹쳐 찍히는가(WGS84 그대로)."""
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, locale="ko-KR",
                              geolocation={"latitude": 31.6167, "longitude": 130.5769, "accuracy": 9},
                              permissions=["geolocation"])
    serve_routes(ctx, libs, tiles=False)
    page = ctx.new_page()
    errs = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    open_map(page, base, "/apps/japan/kagoshima/?t=5")
    page.click("#mpMeBtn")
    page.wait_for_function("() => !!document.getElementById('mpMeDot')", timeout=15000)
    page.wait_for_timeout(600)
    m = page.evaluate("""() => {
      const dot = document.getElementById('mpMeDot');
      const pin = document.querySelector('.pin[data-pin=\"senganen\"]');
      const st = document.getElementById('mpStage');
      return { dot: dot ? {x: dot.offsetLeft, y: dot.offsetTop} : null,
               pin: pin ? {x: pin.offsetLeft, y: pin.offsetTop} : null,
               w: st.clientWidth, h: st.clientHeight,
               msg: (document.getElementById('mpMeMsg')||{}).textContent || '',
               overflow: document.documentElement.scrollWidth - innerWidth };
    }""")
    check(m["dot"] is not None and m["pin"] is not None, "[jp] 점 또는 센간엔 핀이 없다")
    if m["dot"] and m["pin"]:
        d = math.hypot(m["dot"]["x"] - m["pin"]["x"], m["dot"]["y"] - m["pin"]["y"])
        notes.append(f"[jp] 가고시마 센간엔 — 점-핀 오차 {d:.2f}px · 화면 가운데에서 "
                     f"({m['dot']['x'] - m['w']/2:.0f},{m['dot']['y'] - m['h']/2:.0f})px")
        check(d <= 1.0, f"[jp] 같은 좌표의 핀과 {d:.1f}px 어긋난다")
        check(abs(m["dot"]["x"] - m["w"] / 2) <= 12 and abs(m["dot"]["y"] - m["h"] / 2) <= 12,
              f"[jp] 내 위치로 지도가 이동하지 않았다 {m['dot']} (지도 {m['w']}×{m['h']})")
    check("내 위치" in m["msg"], f"[jp] 안내 문구 {m['msg']!r}")
    check(m["overflow"] == 0, f"[jp] 가로 넘침 {m['overflow']}px")
    check(not errs, f"[jp] 콘솔 에러 {errs[:2]}")
    ctx.close()


def run_miniapp(browser, mini_base):
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, locale="ko-KR",
                              geolocation={"latitude": LAT, "longitude": LON, "accuracy": 15},
                              permissions=["geolocation"])
    page = ctx.new_page()
    errs = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    page.goto(mini_base + "/mini-apps/global-hub/index.html?t=5&r=xian", wait_until="load")
    page.wait_for_selector("#mpMeBtn", timeout=20000)
    page.wait_for_timeout(700)
    page.click("#mpMeBtn")
    page.wait_for_function("() => !!document.getElementById('mpMeDot')", timeout=15000)
    page.wait_for_timeout(600)
    m = probe(page)
    check(m["dot"] is not None, "[mini] 버튼을 눌러도 파란 점이 안 뜬다")
    if m["dot"] and m["tower"]:
        d = math.hypot(m["dot"]["x"] - m["tower"]["x"], m["dot"]["y"] - m["tower"]["y"])
        notes.append(f"[mini] 점-종루 핀 오차 {d:.2f}px · 안내 {m['msg']!r}")
        check(d <= 1.0, f"[mini] 같은 좌표의 핀과 {d:.1f}px 어긋난다")
    check(m["overflow"] == 0, f"[mini] 가로 넘침 {m['overflow']}px")
    page.screenshot(path=str(SHOTS / "miniapp-390-map.png"))
    check(not errs, f"[mini] 콘솔 에러 {errs[:3]}")
    ctx.close()


def main() -> int:
    SHOTS.mkdir(parents=True, exist_ok=True)
    libs = leaflet_files()
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", PORT), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    mini = socketserver.ThreadingTCPServer(("127.0.0.1", MINI_PORT), functools.partial(Quiet, directory=str(WORK)))
    threading.Thread(target=mini.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{PORT}"
    mini_base = f"http://127.0.0.1:{MINI_PORT}"
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            run_live(b, libs, base)
            run_fallback(b, libs, base)
            run_japan(b, libs, base)
            run_errors(b, libs, base)
            run_miniapp(b, mini_base)
            b.close()
    finally:
        httpd.shutdown()
        mini.shutdown()
    for n in notes:
        print("  " + n)
    if fails:
        print("\nFAIL")
        for f in fails:
            print("  - " + f)
        return 1
    print("\nOK — 내 위치 버튼·파란 점이 지도와 함께 움직인다")
    return 0


if __name__ == "__main__":
    sys.exit(main())
