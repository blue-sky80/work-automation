#!/usr/bin/env python3
"""동선·지도(06) 점검 — 모바일에서 지도를 끌고 두 손가락으로 확대·축소할 때
페이지가 함께 움직이지 않는가.

동만 님 요청 (2026-12-17):
  "모바일에서 지도 확대/축소(모션) 할때 화면과 지도가 동시에 움직이는 현상이 있어서
   지도 확대가 어려워."

확인하는 것
  ① 지도 칸(#mpStage)과 그 안의 그림(#mpSvg)이 손가락을 붙잡는다 (touch-action: none)
     — 실제 타일 지도에서는 Leaflet 컨테이너도 none (라이브러리의 pinch-zoom 을 덮는다)
  ② 한 손가락으로 끌면 지도만 움직이고 window.scrollY 는 그대로다
  ③ 두 손가락으로 벌리면 확대, 오므리면 축소되고, 페이지 확대(visualViewport.scale)와
     스크롤은 그대로다 — 배율은 0.8~4.0 안에서 멈춘다
  ④ 핀은 지도와 함께 움직인다 (핀 사이 거리가 배율만큼 정확히 늘고 준다)
  ⑤ 실제 타일 지도(Leaflet)에서도 두 손가락 확대가 되고 페이지는 움직이지 않는다
  ⑥ 지도 밖에서는 페이지가 여전히 스크롤된다 (지도 칸만 잠갔는가)
  ⑦ +/− 단추·원래대로·핀 누르기가 그대로 동작한다
  ⑧ 앱 안에서 여는 통합 미니앱 페이지(같은 엔진을 인라인한 판)도 같다
  ⑨ 390px 가로 넘침 0 · 콘솔 에러 0

    python3 tests/map_pinch_check.py
"""
from __future__ import annotations

import functools
import http.server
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
OUT = ROOT / "reports" / "map-pinch"
PORT = 8902
PAGE = "/apps/china/xian-shanghai/?t=6&v=2"
PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c636000000002000001e221bc330000000049454e44ae426082"
)

fails: list[str] = []
checks = 0


def check(ok, msg):
    global checks
    checks += 1
    if not ok:
        fails.append(msg)
        print("  FAIL " + msg)


def serve(ctx, tiles=False):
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
            if tiles:
                route.fulfill(body=PNG, content_type="image/png",
                              headers={"access-control-allow-origin": "*"})
            else:
                route.abort()
        elif "googlesyndication" in u or "script.google" in u or "nominatim" in u:
            route.fulfill(body="[]", content_type="application/json",
                          headers={"access-control-allow-origin": "*"})
        else:
            route.continue_()
    ctx.route("**/*", handler)


def open_map(page, base):
    page.goto(base + PAGE, wait_until="load")
    page.wait_for_selector("#mpStage", timeout=30000)
    page.locator("#mpStage").scroll_into_view_if_needed()
    page.wait_for_timeout(900)
    return page.locator("#mpStage .pin").count()


def view(page):
    """그려진 지도의 배율·이동 — #mpInner 의 변환 행렬 그대로."""
    return page.evaluate("""() => {
        const el = document.getElementById('mpInner');
        const t = getComputedStyle(el).transform;
        if (!t || t === 'none') return {scale: 1, tx: 0, ty: 0};
        const m = new DOMMatrixReadOnly(t);
        return {scale: m.a, tx: m.e, ty: m.f};
    }""")


def page_state(page):
    return page.evaluate("""() => ({
        y: window.scrollY,
        zoom: (window.visualViewport && window.visualViewport.scale) || 1
    })""")


def pins(page):
    return page.evaluate("""() => [...document.querySelectorAll('#mpStage .pin')].map(b => {
        const r = b.getBoundingClientRect();
        return {id: b.getAttribute('data-pin'), x: r.x + r.width / 2, y: r.y + r.height / 2};
    })""")


def spread(pts):
    """가장 멀리 떨어진 두 핀의 거리 — 배율을 재는 자."""
    best = 0.0
    for i, a in enumerate(pts):
        for b in pts[i + 1:]:
            best = max(best, math.hypot(a["x"] - b["x"], a["y"] - b["y"]))
    return best


def cdp_touch(ctx, page):
    cdp = ctx.new_cdp_session(page)

    def touch(kind, pts):
        cdp.send("Input.dispatchTouchEvent", {
            "type": kind,
            "touchPoints": [{"x": x, "y": y, "id": i} for i, (x, y) in enumerate(pts)]})
    return touch


def stage_center(page, sel="#mpStage"):
    box = page.locator(sel).bounding_box()
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def pinch(ctx, page, factor=1.9, sel="#mpStage", steps=10):
    """두 손가락을 실제 폰처럼 벌리고 오므린다 (CDP 터치 → 포인터 이벤트)."""
    touch = cdp_touch(ctx, page)
    cx, cy = stage_center(page, sel)
    d0 = 20
    touch("touchStart", [(cx - d0, cy), (cx + d0, cy)])
    for step in range(1, steps + 1):
        d = d0 + (d0 * (factor - 1)) * step / steps
        touch("touchMove", [(cx - d, cy), (cx + d, cy)])
        page.wait_for_timeout(28)
    touch("touchEnd", [])
    page.wait_for_timeout(450)


def drag(ctx, page, dx=0, dy=0, sel="#mpStage", steps=8):
    touch = cdp_touch(ctx, page)
    cx, cy = stage_center(page, sel)
    touch("touchStart", [(cx, cy)])
    for step in range(1, steps + 1):
        touch("touchMove", [(cx + dx * step / steps, cy + dy * step / steps)])
        page.wait_for_timeout(25)
    touch("touchEnd", [])
    page.wait_for_timeout(350)


def run_drawn(browser, base):
    tag = "그려진 지도/390"
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, locale="ko-KR",
                              has_touch=True, is_mobile=True, device_scale_factor=2)
    serve(ctx, tiles=False)
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append(str(e) + " | " + (getattr(e, "stack", "") or "")[:1200]))
    page.on("console", lambda m: errs.append(m.text) if (m.type == "error" and "ERR_FAILED" not in m.text) else None)
    n = open_map(page, base)
    check(n > 20, f"[{tag}] 지도에 핀이 없다 ({n})")

    # ① 손가락을 붙잡는가
    act = page.evaluate("""() => ({
        stage: getComputedStyle(document.getElementById('mpStage')).touchAction,
        svg: getComputedStyle(document.getElementById('mpSvg')).touchAction,
        over: getComputedStyle(document.getElementById('mpStage')).overscrollBehavior
    })""")
    check(act["stage"] == "none", f"[{tag}] #mpStage touch-action {act['stage']!r}")
    check(act["svg"] == "none", f"[{tag}] #mpSvg touch-action {act['svg']!r}")
    check(act["over"] in ("contain", "none"), f"[{tag}] overscroll-behavior {act['over']!r}")

    # ② 한 손가락 끌기 — 지도만 움직인다
    v0, p0 = view(page), page_state(page)
    drag(ctx, page, dx=-60, dy=40)
    v1, p1 = view(page), page_state(page)
    check(abs(v1["tx"] - v0["tx"]) > 20 or abs(v1["ty"] - v0["ty"]) > 20,
          f"[{tag}] 끌어도 지도가 안 움직인다 {v0} → {v1}")
    check(abs(p1["y"] - p0["y"]) < 1, f"[{tag}] 끌 때 페이지가 함께 움직였다 scrollY {p0['y']} → {p1['y']}")

    # ③ 두 손가락 확대 — 페이지는 그대로
    page.evaluate("() => window.scrollTo(0, document.getElementById('mpStage').getBoundingClientRect().top + window.scrollY - 120)")
    page.wait_for_timeout(300)
    v0, p0 = view(page), page_state(page)
    d0 = spread(pins(page))
    pinch(ctx, page, 1.9)
    v1, p1 = view(page), page_state(page)
    d1 = spread(pins(page))
    check(v1["scale"] > v0["scale"] * 1.35, f"[{tag}] 벌려도 확대되지 않는다 {v0['scale']} → {v1['scale']}")
    check(abs(p1["y"] - p0["y"]) < 1, f"[{tag}] 확대할 때 페이지가 스크롤됐다 {p0['y']} → {p1['y']}")
    check(abs(p1["zoom"] - p0["zoom"]) < 0.01, f"[{tag}] 확대할 때 페이지가 함께 확대됐다 {p0['zoom']} → {p1['zoom']}")
    # ④ 핀은 지도와 함께 움직인다 — 핀 사이 거리가 배율만큼
    want = v1["scale"] / v0["scale"]
    got = d1 / d0 if d0 else 0
    check(abs(got - want) < max(0.05, want * 0.04),
          f"[{tag}] 핀이 지도와 따로 움직인다 거리비 {got:.3f} / 배율비 {want:.3f}")
    page.screenshot(path=str(OUT / "pinch-390.png"))

    # 오므리기
    pinch(ctx, page, 0.4)
    v2, p2 = view(page), page_state(page)
    check(v2["scale"] < v1["scale"] * 0.8, f"[{tag}] 오므려도 축소되지 않는다 {v1['scale']} → {v2['scale']}")
    check(abs(p2["y"] - p0["y"]) < 1, f"[{tag}] 축소할 때 페이지가 스크롤됐다 {p0['y']} → {p2['y']}")
    # 한계 (0.8 ~ 4.0)
    for _ in range(3):
        pinch(ctx, page, 0.35)
    v3 = view(page)
    check(v3["scale"] >= 0.79, f"[{tag}] 최소 배율 아래로 줄었다 {v3['scale']}")
    for _ in range(6):
        pinch(ctx, page, 2.6)
    v4 = view(page)
    check(v4["scale"] <= 4.01, f"[{tag}] 최대 배율을 넘었다 {v4['scale']}")

    # ⑦ 단추는 그대로 — 원래대로 → +/−
    page.locator("#mpFit").click()
    page.wait_for_timeout(400)
    v5 = view(page)
    check(abs(v5["scale"] - 1) < 0.01 and abs(v5["tx"]) < 0.6 and abs(v5["ty"]) < 0.6,
          f"[{tag}] 원래대로가 배율·위치를 되돌리지 않는다 {v5}")
    page.locator("#mpIn").click()
    page.wait_for_timeout(300)
    v6 = view(page)
    check(v6["scale"] > v5["scale"] * 1.2, f"[{tag}] ＋ 단추가 안 먹는다 {v5['scale']} → {v6['scale']}")
    page.locator("#mpOut").click()
    page.wait_for_timeout(300)
    v7 = view(page)
    check(v7["scale"] < v6["scale"], f"[{tag}] − 단추가 안 먹는다 {v6['scale']} → {v7['scale']}")

    # 핀 누르기 → 장소 상세
    pt = page.evaluate("""() => {
        const st = document.getElementById('mpStage').getBoundingClientRect();
        for (const b of document.querySelectorAll('#mpStage .pin')) {
            const r = b.getBoundingClientRect();
            const x = r.x + r.width / 2, y = r.y + r.height / 2;
            if (x < st.x + 30 || y < st.y + 30 || x > st.right - 50 || y > st.bottom - 30) continue;
            const top = document.elementFromPoint(x, y);
            if (!top || !top.classList.contains('pin')) continue;
            return {x, y};
        }
        return null;
    }""")
    check(pt is not None, f"[{tag}] 누를 수 있는 핀이 없다")
    if pt:
        page.mouse.click(pt["x"], pt["y"])
        page.wait_for_timeout(500)
        check(page.evaluate("() => !!document.querySelector('#placeDlg[open]')"),
              f"[{tag}] 핀을 눌러도 장소 상세가 안 열린다")
        page.keyboard.press("Escape")
        page.wait_for_timeout(300)

    # ⑥ 지도 밖에서는 페이지가 스크롤된다
    y0 = page.evaluate("() => window.scrollY")
    box = page.locator("#mpChips").bounding_box()
    touch = cdp_touch(ctx, page)
    sx, sy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    touch("touchStart", [(sx, sy)])
    for step in range(1, 9):
        touch("touchMove", [(sx, sy - 26 * step)])
        page.wait_for_timeout(25)
    touch("touchEnd", [])
    page.wait_for_timeout(400)
    y1 = page.evaluate("() => window.scrollY")
    check(abs(y1 - y0) > 40, f"[{tag}] 지도 밖에서 페이지가 스크롤되지 않는다 {y0} → {y1}")

    # 노선도(같은 지도 칸 안의 다른 보기)도 손가락으로 확대된다
    page.locator('[data-mview="metro"]').click()
    page.wait_for_timeout(900)
    page.locator("#mpStage").scroll_into_view_if_needed()
    page.wait_for_timeout(500)
    mv0, mp0 = view(page), page_state(page)
    pinch(ctx, page, 1.6)
    mv1, mp1 = view(page), page_state(page)
    check(mv1["scale"] > mv0["scale"] * 1.2, f"[{tag}] 노선도가 손가락으로 확대되지 않는다 {mv0['scale']} → {mv1['scale']}")
    check(abs(mp1["y"] - mp0["y"]) < 1, f"[{tag}] 노선도 확대할 때 페이지가 움직였다 {mp0['y']} → {mp1['y']}")
    page.locator("#mpStage").screenshot(path=str(OUT / "metro-pinch-390.png"))

    ov = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
    check(ov <= 0, f"[{tag}] 가로 넘침 {ov}px")
    check(not errs, f"[{tag}] 콘솔 에러 {errs[:3]}")
    ctx.close()


def run_live(browser, base):
    tag = "타일 지도/390"
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, locale="ko-KR",
                              has_touch=True, is_mobile=True, device_scale_factor=2)
    serve(ctx, tiles=True)
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append(str(e) + " | " + (getattr(e, "stack", "") or "")[:1200]))
    page.on("console", lambda m: errs.append(m.text) if (m.type == "error" and "ERR_FAILED" not in m.text) else None)
    open_map(page, base)
    page.wait_for_timeout(2000)
    info = page.evaluate("""() => {
        const st = document.getElementById('mpStage');
        const c = st && st.querySelector('.leaflet-container');
        return {live: document.documentElement.classList.contains('map-live'),
                cls: c ? c.className : '',
                touch: c ? getComputedStyle(c).touchAction : null,
                zoom: (window.MPT && window.MPT.map) ? window.MPT.map.getZoom() : null,
                pinch: (window.MPT && window.MPT.map) ? window.MPT.map.touchZoom.enabled() : null};
    }""")
    check(info["live"], f"[{tag}] 타일 지도가 켜지지 않았다 {info}")
    check(info["pinch"] is True, f"[{tag}] Leaflet touchZoom 이 꺼져 있다 {info}")
    check(info["touch"] == "none", f"[{tag}] Leaflet 컨테이너 touch-action {info['touch']!r}")

    p0 = page_state(page)
    pinch(ctx, page, 1.9)
    page.wait_for_timeout(700)
    z1 = page.evaluate("() => window.MPT.map.getZoom()")
    p1 = page_state(page)
    check(z1 > (info["zoom"] or 0) + 0.4, f"[{tag}] 두 손가락으로 확대되지 않는다 {info['zoom']} → {z1}")
    check(abs(p1["y"] - p0["y"]) < 1, f"[{tag}] 확대할 때 페이지가 스크롤됐다 {p0['y']} → {p1['y']}")
    check(abs(p1["zoom"] - p0["zoom"]) < 0.01, f"[{tag}] 확대할 때 페이지가 함께 확대됐다 {p0['zoom']} → {p1['zoom']}")
    page.screenshot(path=str(OUT / "pinch-live-390.png"))
    ov = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
    check(ov <= 0, f"[{tag}] 가로 넘침 {ov}px")
    check(not errs, f"[{tag}] 콘솔 에러 {errs[:3]}")
    ctx.close()


def run_mini(browser, base):
    """앱 안에서 여는 통합 미니앱 — 같은 엔진을 페이지에 인라인한 판."""
    tag = "미니앱/390"
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, locale="ko-KR",
                              has_touch=True, is_mobile=True, device_scale_factor=2)
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append(str(e) + " | " + (getattr(e, "stack", "") or "")[:1200]))
    page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)

    def handler(route):
        if route.request.url.startswith(base):
            route.continue_()
        else:
            route.abort()          # 앱처럼 바깥 요청은 없다
    page.route("**/*", handler)
    page.add_init_script("localStorage.setItem('fn.hub.cn.ko.tab','5');")
    page.goto(base + "/mini-apps/global-hub/index.html", wait_until="load")
    page.wait_for_selector(".tab", timeout=40000)
    page.click("#tab-6")                      # 06 동선·지도
    page.wait_for_selector("#mpStage", state="visible", timeout=20000)
    page.locator("#mpStage").scroll_into_view_if_needed()
    page.wait_for_timeout(1200)
    check(page.locator("#mpStage .pin").count() > 20, f"[{tag}] 미니앱 동선 지도에 핀이 없다")
    act = page.evaluate("() => getComputedStyle(document.getElementById('mpStage')).touchAction")
    check(act == "none", f"[{tag}] #mpStage touch-action {act!r}")
    v0, p0 = view(page), page_state(page)
    pinch(ctx, page, 1.9)
    v1, p1 = view(page), page_state(page)
    check(v1["scale"] > v0["scale"] * 1.35, f"[{tag}] 벌려도 확대되지 않는다 {v0['scale']} → {v1['scale']}")
    check(abs(p1["y"] - p0["y"]) < 1, f"[{tag}] 확대할 때 페이지가 스크롤됐다 {p0['y']} → {p1['y']}")
    page.screenshot(path=str(OUT / "pinch-mini-390.png"))
    check(not errs, f"[{tag}] 콘솔 에러 {errs[:3]}")
    ctx.close()


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    socketserver.TCPServer.allow_reuse_address = True
    srv = socketserver.ThreadingTCPServer(
        ("127.0.0.1", PORT), functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT)))
    srv.RequestHandlerClass.log_message = lambda *a, **k: None
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    # 미니앱 페이지는 /workspace/mini-apps/global-hub 에 있다
    mini = socketserver.ThreadingTCPServer(
        ("127.0.0.1", PORT + 1),
        functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT.parent)))
    mini.RequestHandlerClass.log_message = lambda *a, **k: None
    threading.Thread(target=mini.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{PORT}"
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            run_drawn(browser, base)
            run_live(browser, base)
            run_mini(browser, f"http://127.0.0.1:{PORT + 1}")
            browser.close()
    finally:
        srv.shutdown()
        mini.shutdown()
    if fails:
        print(f"\n!! {len(fails)} / {checks} 실패")
        for f in fails[:20]:
            print("  -", f)
        return 1
    print(f"\n==== 동선 지도 손가락 확대·페이지 잠금 점검 통과 — {checks}개 확인 ====")
    return 0


if __name__ == "__main__":
    sys.exit(main())
