#!/usr/bin/env python3
"""동선 지도 검증 — 지도를 끌거나 확대해도 장소 핀과 동선이 지도 위 좌표에 붙어 함께 움직이는가.

동만 님이 제보한 "지도이동 시 장소는 고정" 버그의 회귀 검사다. 실제 OSM 타일과 Leaflet
CDN은 이 환경에서 받지 않고, Leaflet 1.9.4와 1×1 타일 한 장을 가로채 로컬에서 내려 준다
(타일이 한 장이라도 오면 map-live가 켜지는 조건은 실제 사이트와 같다).

확인하는 것
  ① map-live: 모든 핀 중심 == map.latLngToContainerPoint(장소 좌표)   (오차 1.5px 이내)
  ② 동선 polyline의 각 점 == 그 장소의 화면 좌표                     (SVG getScreenCTM 기준)
  ③ 마우스로 끌기: 지도 중심·핀이 같은 방향으로 움직이고 ①을 계속 만족
  ④ 휠 확대 / 더블클릭 확대: 줌이 오르고 ①을 계속 만족
  ⑤ 핀을 누르면 상세창이 열리고 지도는 움직이지 않는다(드래그로 오인되지 않음)
  ⑥ 드래그·줌이 켜져 있다(touchZoom·scrollWheelZoom·doubleClickZoom)
  ⑦ 타일이 없을 때(도면 폴백)도 핀·동선이 배경과 함께 움직인다

    python3 tests/hub_map_pin_sync_check.py
"""
from __future__ import annotations

import functools, json, math, os, re, socketserver, sys, threading, urllib.request
import http.server
from pathlib import Path

os.environ["LD_LIBRARY_PATH"] = (
    "/workspace/.cache/chromium-sysroot/usr/lib/x86_64-linux-gnu:"
    "/workspace/.libs/usr/lib/x86_64-linux-gnu:" + os.environ.get("LD_LIBRARY_PATH", "")
)
from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CACHE = Path("/workspace/.cache/leaflet-1.9.4")
PORT = 8846
PAGE = "/apps/global/?r=xian&t=5"
CDN = "https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/"
PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360000002000001e221bc330000000049454e44ae426082"
)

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
    """Leaflet 1.9.4 한 벌 — 처음 한 번만 내려 받아 캐시에 둔다."""
    CACHE.mkdir(parents=True, exist_ok=True)
    out = {}
    for name in ("leaflet.js", "leaflet.css"):
        p = CACHE / name
        if not p.exists() or p.stat().st_size < 1000:
            with urllib.request.urlopen(CDN + name, timeout=30) as r:
                p.write_bytes(r.read())
        out[name] = p
    return out


def serve_routes(ctx, libs, tiles: bool):
    def handler(route):
        url = route.request.url
        if "leaflet.js" in url:
            route.fulfill(path=str(libs["leaflet.js"]), content_type="application/javascript",
                          headers={"access-control-allow-origin": "*"})
        elif "leaflet.css" in url:
            route.fulfill(path=str(libs["leaflet.css"]), content_type="text/css",
                          headers={"access-control-allow-origin": "*"})
        elif "tile.openstreetmap.org" in url:
            if tiles:
                route.fulfill(body=PNG, content_type="image/png",
                              headers={"access-control-allow-origin": "*"})
            else:
                route.abort()
        else:
            route.continue_()
    ctx.route("**/*", handler)


MEASURE = r"""
async () => {
  /* v2.24.0 — 사이트는 나라별 청크 지연 로딩: 지금 화면의 나라 데이터를 로더 어댑터로 받는다 */
  const data = await window.HUB_LAZY.load(document.body.dataset.country);
  const by = {}; data.places.forEach(p => { by[p.id] = p; });
  const stage = document.getElementById('mpStage');
  const svg = document.getElementById('mpSvg');
  const map = window.MPT && window.MPT.map;
  const pins = {};
  let badParent = null;
  [...stage.querySelectorAll('.pin')].forEach(b => {
    /* offsetLeft/offsetTop are the pixels the engine wrote, unaffected by page scrolling */
    pins[b.getAttribute('data-pin')] = { x: b.offsetLeft, y: b.offsetTop };
    if (b.offsetParent !== stage) badParent = (b.parentElement && b.parentElement.id) || '?';
  });
  const out = {
    live: document.documentElement.classList.contains('map-live'),
    nPins: Object.keys(pins).length, hasMap: !!map, badParent: badParent,
    zoom: map ? map.getZoom() : null,
    center: map ? [map.getCenter().lat, map.getCenter().lng] : null,
    flags: map ? {
      dragging: map.dragging.enabled(), touchZoom: map.touchZoom.enabled(),
      scrollWheelZoom: map.scrollWheelZoom.enabled(), doubleClickZoom: map.doubleClickZoom.enabled()
    } : null,
    svg: (() => { const r = svg.getBoundingClientRect(); const cs = getComputedStyle(svg);
                  return { w: r.width, h: r.height, z: cs.zIndex, opacity: cs.opacity, pe: cs.pointerEvents }; })(),
    mapBox: map ? (() => { const r = map.getContainer().getBoundingClientRect(); return { w: r.width, h: r.height }; })() : null,
    pins: pins, worst: 0, worstId: null, poly: []
  };
  /* ① 핀 자리 vs Leaflet이 말하는 그 좌표의 화면 위치 */
  if (map && out.live) {
    Object.keys(pins).forEach(id => {
      const p = by[id]; if (!p) return;
      const q = map.latLngToContainerPoint([p.lat, p.lon]);
      const d = Math.hypot(q.x - pins[id].x, q.y - pins[id].y);
      if (d > out.worst) { out.worst = d; out.worstId = id; }
    });
  }
  /* ② 동선 polyline의 점을 화면 좌표로 (SVG getScreenCTM: 도면 모드의 확대·이동까지 반영) */
  /* live 모드에서는 흰 밑줄이 먼저, 빨간 점선이 그 위에 있다 — 동선 자체는 마지막 polyline */
  const poly = [...document.querySelectorAll('#mpWorld polyline')].pop();
  if (poly) {
    const ctm = poly.getScreenCTM();
    const origin = stage.getBoundingClientRect();
    const ox = origin.left + stage.clientLeft, oy = origin.top + stage.clientTop;
    const nums = poly.getAttribute('points').trim().split(/\s+/).map(s => s.split(',').map(Number));
    out.poly = nums.map(([x, y]) => { const q = new DOMPoint(x, y).matrixTransform(ctm);
                                      return { x: q.x - ox, y: q.y - oy }; });
  }
  return out;
}
"""


def pinch(order_ids, m):
    """동선 순서대로 장소를 짚어 polyline 점과 핀 위치를 맞춰 본다."""
    gap = []
    for i, pid in enumerate(order_ids):
        if i >= len(m["poly"]) or pid not in m["pins"]:
            continue
        a, b = m["poly"][i], m["pins"][pid]
        gap.append(math.hypot(a["x"] - b["x"], a["y"] - b["y"]))
    return max(gap) if gap else None


def measure(page):
    return page.evaluate(MEASURE)


ROUTE = (139, 43, 32)     # var(--red2) — the dotted route


def red_along(img, a, b, scale):
    """세그먼트를 따라 동선 색(짙은 빨강)이 있는 표본점이 몇 개인지.

    동선은 2.8px 짜리 점선이라 1px 어긋나면 한 줄 표본으로는 거의 잡히지 않는다.
    그래서 점마다 선에 수직으로 ±2px 띠를 보고, 그 안에 동선 색이 하나라도 있으면
    '그 자리에 선이 있다'로 센다(표본점 101개 기준). 그림 밖으로 나간 표본은 세지 않는다."""
    hits = 0
    n = 100
    w, h = img.size
    for i in range(n + 1):
        x = a["x"] + (b["x"] - a["x"]) * i / n
        y = a["y"] + (b["y"] - a["y"]) * i / n
        for d in (-2, -1, 0, 1, 2):
            ix, iy = int(x * scale), int((y + d) * scale)
            if ix < 1 or iy < 1 or ix >= w - 1 or iy >= h - 1:
                continue
            px = img.getpixel((ix, iy))
            if all(abs(px[k] - ROUTE[k]) < 40 for k in range(3)):
                hits += 1
                break
    return hits


def route_drawn(page, ids):
    """지도 위에 동선이 실제로 칠해졌는가 — 같은 길이의 옆 선(대조군)과 비교한다.

    기준점은 화면에 실제로 놓인 핀이다. SVG 안의 좌표를 getScreenCTM 으로 옮기면
    지도 라이브러리가 다시 그리는 순간과 어긋날 수 있어, 사용자가 보는 '핀과 핀 사이의
    빨간 점선'을 그대로 따라가며 센다."""
    from PIL import Image
    import io, math
    box = page.locator("#mpStage").bounding_box()
    img = Image.open(io.BytesIO(page.locator("#mpStage").screenshot())).convert("RGB")
    scale = img.width / box["width"]
    pts = page.evaluate("""(ids) => ids.map(id => {
      const b = document.querySelector('#mpStage .pin[data-pin="' + id + '"]');
      if (!b) return null;
      /* 핀은 translate(-50%,-50%) 로 가운데를 좌표에 맞춘다 — offsetLeft/Top 이 곧 중심이다 */
      return { x: b.offsetLeft, y: b.offsetTop };
    }).filter(Boolean)""", ids)
    out = []
    for i in range(len(pts) - 1):
        a, b = pts[i], pts[i + 1]
        n = red_along(img, a, b, scale)
        dx, dy = b["x"] - a["x"], b["y"] - a["y"]
        L = math.hypot(dx, dy) or 1
        off = {"x": 30 * -dy / L, "y": 30 * dx / L}
        ctrl = red_along(img, {"x": a["x"] + off["x"], "y": a["y"] + off["y"]},
                            {"x": b["x"] + off["x"], "y": b["y"] + off["y"]}, scale)
        out.append({"len": round(L), "on": n, "off": ctrl})
    return out


def empty_point(page, need_map=True):
    """핀이 없는 지도 위 지점(끌기 시작점)."""
    return page.evaluate("""
    (needMap) => {
      const st = document.getElementById('mpStage').getBoundingClientRect();
      const cands = [[0.12,0.15],[0.85,0.85],[0.5,0.1],[0.1,0.8],[0.9,0.2],[0.5,0.5],
                     [0.3,0.25],[0.7,0.6],[0.2,0.5],[0.8,0.35]];
      for (const [fx, fy] of cands) {
        const x = st.left + st.width * fx, y = st.top + st.height * fy;
        const el = document.elementFromPoint(x, y);
        if (el && (needMap ? el.closest('.leaflet-container') : el.closest('#mpStage')) && !el.closest('.pin')) return { x, y };
      }
      return null;
    }""", need_map)


def drag(page, dx, dy, steps=10, need_map=True):
    p = empty_point(page, need_map)
    if not p:
        return None
    page.mouse.move(p["x"], p["y"])
    page.mouse.down()
    for i in range(1, steps + 1):
        page.mouse.move(p["x"] + dx * i / steps, p["y"] + dy * i / steps)
    page.mouse.up()
    page.wait_for_timeout(700)
    return p


def run_live(browser, libs, base, ids):
    ctx = browser.new_context(viewport={"width": 1280, "height": 1000}, locale="ko-KR")
    serve_routes(ctx, libs, tiles=True)
    page = ctx.new_page()
    errs = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.goto(base + PAGE, wait_until="load")
    order = ",".join(ids)
    sel = json.dumps({i: True for i in ids})
    page.evaluate("([sel, order]) => { localStorage.setItem('fn.hub.cn.ko.sel', sel);"
                  " localStorage.setItem('fn.hub.cn.ko.selOrder', order);"
                  " localStorage.setItem('fn.hub.cn.ko.tab', '5'); }", [sel, order])
    page.goto(base + PAGE, wait_until="load")
    page.wait_for_function("() => document.documentElement.classList.contains('map-live')", timeout=20000)
    page.wait_for_timeout(600)

    check(not errs, f"[live] 페이지 스크립트 오류: {errs[:2]}")
    m0 = measure(page)
    notes.append(f"[live] 핀 {m0['nPins']}개 · zoom {m0['zoom']} · 동선점 {len(m0['poly'])}개 · "
                 f"핀 오차 {m0['worst']:.2f}px · 동선-핀 오차 {pinch(ids, m0)} px")
    check(m0["live"] and m0["hasMap"], "[live] Leaflet 지도가 켜지지 않았다")
    check(m0["nPins"] > 50, f"[live] 핀이 너무 적다: {m0['nPins']}")
    check(not m0["badParent"], f"[live] 핀의 기준 상자가 #mpStage가 아니다: {m0['badParent']}")
    check(m0["worst"] <= 1.5, f"[live] 처음부터 핀이 좌표에서 {m0['worst']:.1f}px 벗어남")
    drawn = route_drawn(page, ids)
    notes.append(f"[live] 동선 픽셀 검사 {drawn}")
    far = [d for d in drawn if d["len"] >= 15] or drawn
    check(far and all(d["on"] >= 40 and d["on"] > d["off"] + 30 for d in far),
          f"[live] 지도 위에 동선이 그려지지 않았다: {drawn}")
    g0 = pinch(ids, m0)
    check(g0 is not None and g0 <= 1.5, f"[live] 동선이 핀과 {g0}px 어긋남")
    check(m0["svg"]["z"] == "3" and m0["svg"]["opacity"] == "1",
          f"[live] 동선 레이어가 지도 위에 보이지 않는다 z={m0['svg']['z']} opacity={m0['svg']['opacity']}")
    check(abs(m0["svg"]["w"] - m0["mapBox"]["w"]) < 1.5 and abs(m0["svg"]["h"] - m0["mapBox"]["h"]) < 1.5,
          f"[live] 동선 레이어 크기가 지도와 다르다 {m0['svg']} vs {m0['mapBox']}")
    f = m0["flags"] or {}
    check(all(f.get(k) for k in ("dragging", "touchZoom", "scrollWheelZoom", "doubleClickZoom")),
          f"[live] 지도 조작이 꺼져 있다: {f}")

    # ③ 끌기 — 지도 중심이 움직이고, 핀이 같은 방향으로 함께 움직이며, 여전히 좌표에 붙어 있다
    drag(page, -160, -80)
    m1 = measure(page)
    moved = math.hypot(m1["center"][0] - m0["center"][0], m1["center"][1] - m0["center"][1])
    note = next(iter(ids))
    dpx = (m1["pins"][note]["x"] - m0["pins"][note]["x"], m1["pins"][note]["y"] - m0["pins"][note]["y"])
    notes.append(f"[live] 끌기(-160,-80) → 중심 {moved*111000:.0f}m 이동, 핀 변위 {dpx[0]:.0f},{dpx[1]:.0f}px, "
                 f"핀 오차 {m1['worst']:.2f}px")
    check(moved * 111000 > 60, f"[live] 끌어도 지도가 움직이지 않았다({moved*111000:.0f}m)")
    check(dpx[0] < -20 and dpx[1] < -10, f"[live] 끌었는데 핀이 따라오지 않았다: {dpx}")
    check(m1["worst"] <= 1.5, f"[live] 끌고 난 뒤 핀이 좌표에서 {m1['worst']:.1f}px 벗어남")
    g1 = pinch(ids, m1)
    check(g1 is not None and g1 <= 1.5, f"[live] 끌고 난 뒤 동선이 핀과 {g1}px 어긋남")

    # ④ 휠 확대
    p = empty_point(page)
    page.mouse.move(p["x"], p["y"])
    page.mouse.wheel(0, -400)
    page.wait_for_timeout(700)
    m2 = measure(page)
    notes.append(f"[live] 휠 줌 → zoom {m1['zoom']}→{m2['zoom']}, 핀 오차 {m2['worst']:.2f}px")
    check(m2["zoom"] > m1["zoom"], f"[live] 휠 확대가 안 된다({m1['zoom']}→{m2['zoom']})")
    check(m2["worst"] <= 1.5, f"[live] 확대 뒤 핀이 좌표에서 {m2['worst']:.1f}px 벗어남")
    g2 = pinch(ids, m2)
    check(g2 is not None and g2 <= 1.5, f"[live] 확대 뒤 동선이 핀과 {g2}px 어긋남")

    # ④b 더블클릭 확대
    p = empty_point(page)
    page.mouse.dblclick(p["x"], p["y"])
    page.wait_for_timeout(700)
    m3 = measure(page)
    notes.append(f"[live] 더블클릭 → zoom {m2['zoom']}→{m3['zoom']}, 핀 오차 {m3['worst']:.2f}px")
    check(m3["zoom"] > m2["zoom"], f"[live] 더블클릭 확대가 안 된다({m2['zoom']}→{m3['zoom']})")
    check(m3["worst"] <= 1.5, f"[live] 더블클릭 뒤 핀이 좌표에서 {m3['worst']:.1f}px 벗어남")

    # ⑤ 핀 클릭 → 상세창이 열리고 지도는 그대로
    before = measure(page)["center"]
    page.locator("#mpStage .pin").nth(3).click()
    page.wait_for_timeout(300)
    opened = page.evaluate("() => !!document.querySelector('#placeDlg[open]')")
    after = measure(page)
    check(opened, "[live] 핀을 눌러도 장소 상세창이 열리지 않는다")
    check(abs(after["center"][0] - before[0]) < 1e-6, "[live] 핀을 눌렀을 때 지도가 끌렸다")
    page.keyboard.press("Escape")
    page.wait_for_timeout(200)

    # 도시 점프(fit) 후에도 좌표에 붙어 있는가
    page.locator("#mpFit").click()
    page.wait_for_timeout(700)
    m4 = measure(page)
    notes.append(f"[live] 전체 보기 뒤 핀 오차 {m4['worst']:.2f}px (zoom {m4['zoom']})")
    check(m4["worst"] <= 1.5, f"[live] 전체 보기 뒤 핀이 좌표에서 {m4['worst']:.1f}px 벗어남")
    check(not errs, f"[live] 페이지 스크립트 오류: {errs[:2]}")
    ctx.close()


def run_fallback(browser, libs, base, ids):
    """타일·라이브러리를 못 받는 곳(미니앱·중국 망) — 도면과 핀이 함께 움직이는가."""
    ctx = browser.new_context(viewport={"width": 420, "height": 900}, locale="ko-KR")
    serve_routes(ctx, libs, tiles=False)
    page = ctx.new_page()
    errs = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.goto(base + PAGE, wait_until="load")
    order = ",".join(ids)
    sel = json.dumps({i: True for i in ids})
    page.evaluate("([sel, order]) => { localStorage.setItem('fn.hub.cn.ko.sel', sel);"
                  " localStorage.setItem('fn.hub.cn.ko.selOrder', order);"
                  " localStorage.setItem('fn.hub.cn.ko.tab', '5'); }", [sel, order])
    page.goto(base + PAGE, wait_until="load")
    page.wait_for_timeout(1200)
    m0 = measure(page)
    check(not m0["live"], "[fallback] 타일이 없는데 map-live가 켜졌다")
    check(m0["nPins"] > 50, f"[fallback] 핀이 너무 적다: {m0['nPins']}")
    drawn = route_drawn(page, ids)
    notes.append(f"[live] 동선 픽셀 검사 {drawn}")
    far = [d for d in drawn if d["len"] >= 15] or drawn
    check(far and all(d["on"] > 8 and d["on"] > d["off"] + 5 for d in far),
          f"[live] 지도 위에 동선이 그려지지 않았다: {drawn}")
    g0 = pinch(ids, m0)
    notes.append(f"[fallback] 핀 {m0['nPins']}개 · 동선-핀 오차 {g0} px")
    check(g0 is not None and g0 <= 1.5, f"[fallback] 처음부터 동선이 핀과 {g0}px 어긋남")
    a, b = ids[0], ids[1]
    d0 = math.dist((m0["pins"][a]["x"], m0["pins"][a]["y"]), (m0["pins"][b]["x"], m0["pins"][b]["y"]))
    # 확대(+) — 배경·동선·핀이 같은 배율로 커지고 서로 어긋나지 않는가
    page.locator("#mpIn").click()
    page.wait_for_timeout(400)
    m1 = measure(page)
    d1 = math.dist((m1["pins"][a]["x"], m1["pins"][a]["y"]), (m1["pins"][b]["x"], m1["pins"][b]["y"]))
    g1 = pinch(ids, m1)
    notes.append(f"[fallback] ＋ 확대 → 핀 사이 {d0:.0f}→{d1:.0f}px (x{d1/d0:.2f}), 동선-핀 오차 {g1} px")
    check(d1 > d0 * 1.2, f"[fallback] 확대해도 핀이 벌어지지 않는다({d0:.0f}→{d1:.0f})")
    check(g1 is not None and g1 <= 1.5, f"[fallback] 확대 뒤 동선이 핀과 {g1}px 어긋남")
    # 끌기 — 배경과 핀이 같은 양만큼
    drag(page, -90, -50, need_map=False)
    m2 = measure(page)
    dx = m2["pins"][a]["x"] - m1["pins"][a]["x"]
    dy = m2["pins"][a]["y"] - m1["pins"][a]["y"]
    g2 = pinch(ids, m2)
    notes.append(f"[fallback] 끌기(-90,-50) → 핀 변위 {dx:.0f},{dy:.0f}px, 동선-핀 오차 {g2} px")
    check(dx < -50 and dy < -25, f"[fallback] 끌어도 핀이 따라오지 않는다: {dx:.0f},{dy:.0f}")
    check(g2 is not None and g2 <= 1.5, f"[fallback] 끌고 난 뒤 동선이 핀과 {g2}px 어긋남")
    check(not errs, f"[fallback] 페이지 스크립트 오류: {errs[:2]}")
    ctx.close()


def main() -> int:
    ids = json.loads((ROOT / "assets/hub/data/ko-cn.json").read_text(encoding="utf-8"))
    # 서로 멀리 떨어진 세 곳: 서쪽 끝 · 동쪽 끝 · 북쪽 끝 (동선이 화면에서 길게 보이도록)
    spots = [p for p in ids["places"] if p.get("city") == "xian" and p.get("lat") and p.get("lon")]
    west = min(spots, key=lambda p: p["lon"])
    east = max(spots, key=lambda p: p["lon"])
    north = max(spots, key=lambda p: p["lat"])
    xian = [west["id"], east["id"], north["id"]]
    libs = leaflet_files()
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", PORT), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{PORT}"
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            run_live(b, libs, base, xian)
            run_fallback(b, libs, base, xian)
            b.close()
    finally:
        httpd.shutdown()
    for n in notes:
        print("  " + n)
    if fails:
        print("\nFAIL")
        for f in fails:
            print("  - " + f)
        return 1
    print("\nOK — 핀·동선이 지도와 함께 움직이고 좌표에 붙어 있다")
    return 0


if __name__ == "__main__":
    sys.exit(main())
