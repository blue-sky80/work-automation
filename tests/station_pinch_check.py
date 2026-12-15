#!/usr/bin/env python3
"""역 주변 지도 점검 — 반경 2km 와 손가락 확대·축소.

동만 님 요청 (2026-12-15):
  "노선도에서 역 선택 시 팝업 지도에서 반경 1.5에서 2로 늘려줘. 그리고 핸드폰에서
   손가락으로 축소 확대 가능하도록 해줘"

확인하는 것
  ① 반경이 2km — 안내 글자, 그려진 지도의 거리 원(500m·1km·2km), 목록의 거리
  ② 그려진 지도(미니앱과 같은 방식): 두 손가락으로 벌리면 확대, 오므리면 축소, 한계에서 멈춘다
  ③ 실제 타일 지도: 역 표시 위에서 시작한 두 손가락이 지도까지 닿고(포인터 통과) 줌이 오른다
  ④ 장소 핀은 그대로 눌린다(핀의 누름 영역을 줄이면서 탭이 죽지 않았는가)
  ⑤ 390px 가로 넘침 0 · 콘솔 에러 0

    python3 tests/station_pinch_check.py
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
PORT = 8900
PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c636000000002000001e221bc330000000049454e44ae426082"
)
PAGE = "/apps/china/xian-shanghai/?t=6&v=2"
MS_R = 2000        # hub.js 의 MS_R 과 같아야 한다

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


def open_station(page, base, want_rows=0):
    """want_rows 를 주면 그만큼 주변 장소가 있는 역을 찾아 연다 (스크린샷·핀 점검용)."""
    page.goto(base + PAGE, wait_until="load")
    page.wait_for_selector('[data-mview="metro"]', timeout=25000)
    page.click('[data-mview="metro"]')
    page.wait_for_timeout(900)
    page.locator("#mpStage").scroll_into_view_if_needed()
    page.wait_for_timeout(400)
    n = page.locator("#mpWorld circle.mst").count()
    for i in range(min(n, 40)):
        pt = page.evaluate("""(i) => {
            const c = document.querySelector('#mpWorld circle.mst[data-st="'+i+'"]');
            const st = document.querySelector('#mpStage');
            if (!c || !st) return null;
            const r = c.getBoundingClientRect(), s = st.getBoundingClientRect();
            if (!r.width || r.x < s.x || r.y < s.y || r.right > s.right || r.bottom > s.bottom) return null;
            const x = r.x + r.width/2, y = r.y + r.height/2;
            const top = document.elementFromPoint(x, y);
            if (!top || top.getAttribute('data-st') !== String(i)) return null;
            return {x, y};
        }""", i)
        if not pt:
            continue
        page.mouse.click(pt["x"], pt["y"])
        page.wait_for_timeout(350)
        if page.evaluate("() => !!document.getElementById('mStopDlg').open"):
            if page.locator("#msNear .msrow").count() >= want_rows:
                return True
            page.keyboard.press("Escape")
            page.wait_for_timeout(250)
            continue
    return page.evaluate("() => !!document.getElementById('mStopDlg').open")


def pinch_touch(ctx, page, sel, factor=1.9):
    """CDP 터치 두 점 — 그려진 지도(포인터 이벤트)에 실제 손가락과 같은 입력을 준다."""
    page.locator(sel).scroll_into_view_if_needed()
    page.wait_for_timeout(250)
    box = page.locator(sel).bounding_box()
    cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    cdp = ctx.new_cdp_session(page)

    def touch(kind, pts):
        cdp.send("Input.dispatchTouchEvent", {"type": kind,
            "touchPoints": [{"x": x, "y": y, "id": i} for i, (x, y) in enumerate(pts)]})

    d0 = 18
    touch("touchStart", [(cx - d0, cy), (cx + d0, cy)])
    for step in range(1, 10):
        d = d0 + step * (d0 * (factor - 1) / 9)
        touch("touchMove", [(cx - d, cy), (cx + d, cy)])
        page.wait_for_timeout(35)
    touch("touchEnd", [])
    page.wait_for_timeout(450)


def drawn_scale(page):
    return page.evaluate("""() => { const im = document.querySelector('#msSvg image');
        return im ? Number(im.getAttribute('width')) : null; }""")


def synth_pinch(page, factor=1.8):
    """실제 폰이 보내는 모양 그대로의 터치 이벤트 — 두 손가락 touchstart."""
    return page.evaluate("""(factor) => {
        const c = document.querySelector('#msMap .leaflet-container');
        if (!c) return {err: 'no leaflet'};
        const r = c.getBoundingClientRect();
        const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
        const el = document.elementFromPoint(cx, cy);
        const mk = (id, x, y) => new Touch({identifier: id, target: el, clientX: x, clientY: y});
        const fire = (type, touches) => el.dispatchEvent(new TouchEvent(type, {touches, targetTouches: touches,
            changedTouches: touches, bubbles: true, cancelable: true, view: window}));
        const z0 = window.FN_MS_MAP ? window.FN_MS_MAP.getZoom() : null;
        let a = mk(1, cx - 18, cy), b = mk(2, cx + 18, cy);
        fire('touchstart', [a, b]);
        for (let k = 1; k <= 8; k++) {
            a = mk(1, cx - 18 - k * 6, cy); b = mk(2, cx + 18 + k * 6, cy);
            fire('touchmove', [a, b]);
        }
        fire('touchend', []);
        return {target: (el && el.className || '') + '', z0: z0,
                z1: window.FN_MS_MAP ? window.FN_MS_MAP.getZoom() : null};
    }""", factor)


def run_drawn(browser, base):
    tag = "그려진 지도/390"
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, locale="ko-KR",
                              has_touch=True, is_mobile=True)
    serve(ctx, tiles=False)
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append(str(e) + " | " + (getattr(e, "stack", "") or "")[:1400]))
    page.on("console", lambda m: errs.append(m.text) if (m.type == "error" and "ERR_FAILED" not in m.text) else None)
    check(open_station(page, base, want_rows=2), f"[{tag}] 역 카드가 열리지 않는다")

    # ① 반경 2km
    radius_txt = page.locator(".msacts .tiny").first.inner_text()
    check("2km" in radius_txt, f"[{tag}] 반경 안내 {radius_txt!r}")
    hint = page.locator(".msnear-hint").first.inner_text()
    check("2km" in hint, f"[{tag}] 목록 안내 {hint!r}")
    rings = page.evaluate("""() => [...document.querySelectorAll('#msWorld circle')].map(c => +c.getAttribute('r'))""")
    want = [500, 1000, 2000]
    check(len(rings) == 3 and all(abs(a - b * 0.132) < 1.0 for a, b in zip(rings, want)),
          f"[{tag}] 거리 원 {rings} / 기대 {[b * 0.132 for b in want]}")
    far = page.evaluate(r"""() => [...document.querySelectorAll('#msNear .msrow small')]
        .map(s => s.textContent)
        .map(t => { const m = t.match(/([\d.]+)\s*km/); return m ? Number(m[1]) : 0; })""")
    check(all(v <= MS_R / 1000 + 0.05 for v in far), f"[{tag}] 반경 밖 장소가 목록에 있다 {far}")

    # ② 두 손가락 확대·축소
    s0 = drawn_scale(page)
    check(s0 is not None, f"[{tag}] 그려진 지도 그림이 없다")
    pinch_touch(ctx, page, "#msMap", 1.9)
    s1 = drawn_scale(page)
    check(s1 and s0 and s1 > s0 * 1.4, f"[{tag}] 벌려도 확대되지 않는다 {s0} → {s1}")
    page.locator("#msMap").screenshot(path=str(OUT / "station-2km-pinched.png"))
    pinch_touch(ctx, page, "#msMap", 0.35)
    s2 = drawn_scale(page)
    check(s2 and s2 <= s1 * 0.8, f"[{tag}] 오므려도 축소되지 않는다 {s1} → {s2}")
    # 더 오므려도 처음 배율 아래로는 내려가지 않는다
    pinch_touch(ctx, page, "#msMap", 0.3)
    s3 = drawn_scale(page)
    check(s3 and abs(s3 - s0) < max(2.0, s0 * 0.01), f"[{tag}] 한계 배율을 넘어 줄었다 {s0} → {s3}")

    # ④ 장소 핀은 그대로 눌린다
    pins = page.locator("#msNear .msrow-t")
    check(pins.count() >= 2, f"[{tag}] 주변 장소가 있는 역을 열지 못했다")
    if pins.count():
        pins.first.click()
        page.wait_for_timeout(400)
        check(page.evaluate("() => !!document.querySelector('#placeDlg[open]')"),
              f"[{tag}] 역 카드의 장소를 눌러도 상세가 안 열린다")
        page.keyboard.press("Escape")
        page.wait_for_timeout(250)
    ov = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
    check(ov <= 0, f"[{tag}] 가로 넘침 {ov}px")
    page.screenshot(path=str(OUT / "station-2km-390.png"))
    check(not errs, f"[{tag}] 콘솔 에러 {errs[:3]}")
    ctx.close()


def run_live(browser, base):
    tag = "타일 지도/390"
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, locale="ko-KR",
                              has_touch=True, is_mobile=True)
    serve(ctx, tiles=True)
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append(str(e) + " | " + (getattr(e, "stack", "") or "")[:1400]))
    page.on("console", lambda m: errs.append(m.text) if (m.type == "error" and "ERR_FAILED" not in m.text) else None)
    check(open_station(page, base), f"[{tag}] 역 카드가 열리지 않는다")
    page.wait_for_timeout(1600)
    info = page.evaluate("""() => {
        const box = document.querySelector('#msMap');
        const c = box && box.querySelector('.leaflet-container');
        return { live: !!box && box.classList.contains('ms-live'),
                 cls: c ? c.className : '',
                 touch: c ? getComputedStyle(c).touchAction : null,
                 zoom: window.FN_MS_MAP ? window.FN_MS_MAP.getZoom() : null,
                 pinch: window.FN_MS_MAP ? window.FN_MS_MAP.touchZoom.enabled() : null };
    }""")
    check(info["live"], f"[{tag}] 타일 지도가 켜지지 않았다 {info}")
    check("leaflet-touch-zoom" in (info["cls"] or ""), f"[{tag}] 터치 확대 클래스 없음 {info['cls']!r}")
    check(info["pinch"] is True, f"[{tag}] touchZoom 이 꺼져 있다 {info['pinch']}")
    check(info["touch"] in ("none", "pan-x pan-y", "pan-y"), f"[{tag}] touch-action {info['touch']!r}")

    # ③ 두 손가락이 역 표시(지도 한가운데)에서 시작 — 포인터가 지도까지 닿는가
    res = synth_pinch(page, 1.8)
    check("leaflet-container" in (res.get("target") or ""),
          f"[{tag}] 두 손가락이 지도에 닿지 않는다 (target={res.get('target')!r})")
    check(res.get("z1") and res.get("z0") and res["z1"] > res["z0"] + 0.3,
          f"[{tag}] 두 손가락으로 확대되지 않는다 {res.get('z0')} → {res.get('z1')}")
    page.wait_for_timeout(600)
    page.locator("#msMap").screenshot(path=str(OUT / "station-live-pinched.png"))
    ov = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
    check(ov <= 0, f"[{tag}] 가로 넘침 {ov}px")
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
            run_drawn(browser, base)
            run_live(browser, base)
            browser.close()
    finally:
        srv.shutdown()
    if fails:
        print(f"\n!! {len(fails)} / {checks} 실패")
        for f in fails[:20]:
            print("  -", f)
        return 1
    print(f"\n==== 역 주변 지도 반경 2km·손가락 확대 점검 통과 — {checks}개 확인 ====")
    return 0


if __name__ == "__main__":
    sys.exit(main())
