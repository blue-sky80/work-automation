#!/usr/bin/env python3
"""지하철 노선도 위 동선 표시(✈ 공항 · 🏨 숙소) 동기화 점검.

동만 님 제보 (2026-12-20):
  "지하철 노선도에 동선지도에서 선택한 장소가 고정이 되는 현상이 발생. 선택된 장소가
   노출이되는건 좋은 기능인데 지하철지도와 따로 움직임."

원인: 동선 지도에서 만든 ✈·🏨 핀(.vpin)을 지하철 노선도 탭이 지우지도, 노선도의
투영·확대/이동에 맞춰 다시 놓지도 않았다(placePins 가 노선도 보기에서 일찍 빠져나감).
그래서 노선도를 끌거나 확대해도 ✈·🏨 가 처음 자리에 얼어붙어 있었다.

확인하는 것
  ① 노선도 탭에 동선의 ✈·🏨 표시가 그대로 보인다 (동선 번호 핀 .pin 은 숨김)
  ② 그 표시가 노선도의 실제 좌표에 놓인다 — 도면 지도: 도시 경계 투영 + #mpSvg 의 변환,
     실제 타일 지도: Leaflet 의 latLngToContainerPoint 와 2px 안으로 일치
  ③ 확대(+ 버튼) · 한 손가락 끌기 · 두 손가락 핀치 뒤에도 같은 좌표에 그대로 있고,
     노선도와 함께 움직인다 (화면에 고정되지 않는다)
  ④ 지역(도시)을 바꾸면 그 도시의 노선도 좌표계로 다시 놓인다
  ⑤ 숙소(🏨)와 공항(✈)이 같은 규칙으로 함께 움직인다 (가고시마)
  ⑥ 한·영, 중국·일본, 390px 모바일과 넓은 화면 모두에서 같다
  ⑦ 390px 가로 넘침 0 · 콘솔 에러 0

    python3 tests/metro_route_marker_check.py
"""
from __future__ import annotations

import functools
import http.server
import json
import math
import os
import re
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
OUT = ROOT / "reports" / "metro-route-marker"
PORT = 8911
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


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def serve_site():
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", PORT), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def serve_routes(ctx, tiles=False):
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
        elif "tile.openstreetmap.org" in u:
            if tiles:
                route.fulfill(body=PNG, content_type="image/png",
                              headers={"access-control-allow-origin": "*"})
            else:
                route.abort()
        elif "googlesyndication" in u or "adsbygoogle" in u or "script.google" in u or "nominatim" in u:
            route.fulfill(body="", content_type="application/javascript")
        else:
            route.continue_()
    ctx.route("**/*", handler)


def watch(page):
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("console", lambda m: errs.append(m.text) if (m.type == "error" and "ERR_FAILED" not in m.text) else None)
    return errs


PROBE = r"""() => {
  const stage = document.getElementById('mpStage');
  const svg = document.getElementById('mpSvg');
  const sr = stage.getBoundingClientRect(), vr = svg.getBoundingClientRect();
  const live = document.documentElement.classList.contains('map-live');
  const act = document.querySelector('#mcCities .chip[aria-pressed="true"]');
  return {
    live,
    stage: { x: sr.left, y: sr.top, w: sr.width, h: sr.height },
    svg: { x: vr.left, y: vr.top, w: vr.width, h: vr.height },
    city: act ? act.getAttribute('data-mcity') : null,
    pins: document.querySelectorAll('#mpStage .pin').length,
    vpins: [...document.querySelectorAll('#mpStage .vpin')].map(v => {
      const r = v.getBoundingClientRect();
      return { node: v.getAttribute('data-node'), text: v.textContent.trim(),
               cx: r.left + r.width / 2, cy: r.top + r.height / 2,
               left: parseFloat(v.style.left), top: parseFloat(v.style.top) };
    }),
    stops: document.querySelectorAll('#mpWorld circle.mst').length,
    transform: getComputedStyle(document.getElementById('mpInner')).transform,
    overflow: document.documentElement.scrollWidth - innerWidth
  };
}"""


def probe(page):
    return page.evaluate(PROBE)


def merc(lat):
    return math.log(math.tan(math.pi / 4 + lat * math.pi / 360))


def drawn_expected(bounds, lat, lon, svg):
    """hub.js 의 도면 노선도 투영(mpProj)을 그대로 옮긴 기대 화면 좌표."""
    lat0, lon0, lat1, lon1 = bounds
    mx0, mx1 = merc(lat1), merc(lat0)
    X = (lon - lon0) / (lon1 - lon0) * 600
    Y = (mx0 - merc(lat)) / (mx0 - mx1) * 420
    return svg["x"] + X / 600 * svg["w"], svg["y"] + Y / 420 * svg["h"]


def live_expected(page, svg, pts):
    got = page.evaluate(
        """(pts) => pts.map(([lat, lon]) => {
               const q = window.MPT.map.latLngToContainerPoint([lat, lon]);
               return [q.x, q.y]; })""",
        [[lat, lon] for lat, lon in pts],
    )
    return [(svg["x"] + q[0], svg["y"] + q[1]) for q in got]


def load_json(rel):
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def node_lls(page, nodes, country, city, lang="ko"):
    """✈·🏨 노드의 위도·경도를 데이터에서 찾는다."""
    data = load_json(f"assets/hub/data/{lang}-{country}.json")
    dest = (data.get("origin") or {}).get("dest") or {}
    airports = []
    for k in dest:
        airports += dest[k].get("airports") or []
    places = {p["id"]: p for p in data["places"]}
    stays = page.evaluate(
        """() => { const key = Object.keys(localStorage).find(x => x.endsWith('dayStays'));
                   return key ? JSON.parse(localStorage.getItem(key)) : {}; }"""
    )
    out = {}
    for nd in nodes:
        if nd.startswith("__ap__"):
            code = nd[6:]
            a = next((x for x in airports if x.get("code") == code), None)
            if a is not None and a.get("lat") is not None:
                out[nd] = (float(a["lat"]), float(a["lon"]))
        m = re.match(r"__stay(\d+)__$", nd)
        if m:
            rec = stays.get(m.group(1)) or {}
            if rec.get("placeId") and rec["placeId"] in places:
                b = places[rec["placeId"]]
                out[nd] = (float(b["lat"]), float(b["lon"]))
            elif rec.get("lat") is not None:
                out[nd] = (float(rec["lat"]), float(rec["lon"]))
    return out


def expected_positions(page, pr, country):
    """지금 노선도 화면에서 각 ✈·🏨 가 놓여야 할 화면 좌표."""
    metro = load_json(f"assets/hub/metro-{country}.json")
    city = pr["city"]
    bounds = metro["cities"][city]["b"]
    lls = node_lls(page, [v["node"] for v in pr["vpins"]], country, city)
    if pr["live"]:
        pts = [lls[v["node"]] for v in pr["vpins"]]
        ex = live_expected(page, pr["svg"], pts) if pts else []
    else:
        ex = [drawn_expected(bounds, lls[v["node"]][0], lls[v["node"]][1], pr["svg"]) for v in pr["vpins"]]
    return {v["node"]: (e[0], e[1]) for v, e in zip(pr["vpins"], ex)}, lls


def assert_on_coords(tag, page, pr, country, tol=2.2):
    exp, lls = expected_positions(page, pr, country)
    check(len(pr["vpins"]) > 0, f"[{tag}] 노선도에 ✈·🏨 표시가 없다")
    for v in pr["vpins"]:
        e = exp.get(v["node"])
        if not e:
            check(False, f"[{tag}] {v['node']} 좌표를 찾지 못했다")
            continue
        d = math.hypot(v["cx"] - e[0], v["cy"] - e[1])
        check(d <= tol,
              f"[{tag}] {v['text']} 표시가 노선도 좌표에서 벗어났다 {d:.1f}px "
              f"(화면 {v['cx']:.1f},{v['cy']:.1f} / 기대 {e[0]:.1f},{e[1]:.1f})")
    return exp


def crypto_key(pr):
    return [(v["node"], round(v["cx"], 1), round(v["cy"], 1)) for v in pr["vpins"]]


def cdp_touch(ctx, page):
    cdp = ctx.new_cdp_session(page)

    def touch(kind, pts):
        cdp.send("Input.dispatchTouchEvent", {
            "type": kind,
            "touchPoints": [{"x": x, "y": y, "id": i} for i, (x, y) in enumerate(pts)]})
    return touch


def stage_center(page):
    page.locator("#mpStage").scroll_into_view_if_needed()
    page.wait_for_timeout(200)
    box = page.locator("#mpStage").bounding_box()
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def touch_drag(ctx, page, dx, dy, steps=8):
    touch = cdp_touch(ctx, page)
    cx, cy = stage_center(page)
    touch("touchStart", [(cx, cy)])
    for i in range(1, steps + 1):
        touch("touchMove", [(cx + dx * i / steps, cy + dy * i / steps)])
        page.wait_for_timeout(25)
    touch("touchEnd", [])
    page.wait_for_timeout(450)


def touch_pinch(ctx, page, factor=1.5, steps=8):
    touch = cdp_touch(ctx, page)
    cx, cy = stage_center(page)
    d0 = 22
    touch("touchStart", [(cx - d0, cy), (cx + d0, cy)])
    for i in range(1, steps + 1):
        d = d0 + d0 * (factor - 1) * i / steps
        touch("touchMove", [(cx - d, cy), (cx + d, cy)])
        page.wait_for_timeout(28)
    touch("touchEnd", [])
    page.wait_for_timeout(450)


def select_places(page, n=3):
    chips = page.locator("#mpChips .chip")
    for i in range(n):
        chips.nth(i).click()
        page.wait_for_timeout(220)
        if page.locator("#placeDlg[open]").count():
            page.locator("#placeDlg .dlg-x").first.click()
            page.wait_for_timeout(160)


def register_stay(page, base, path):
    page.goto(base + path + ("&" if "?" in path else "?") + "t=5&v=2", wait_until="load")
    page.wait_for_selector(".staybar [data-stay-edit]", timeout=30000)
    page.wait_for_timeout(500)
    page.locator("[data-stay-edit='0']").first.click()
    page.wait_for_timeout(450)
    page.locator("#stayResults0 [data-stay-take]").first.click()
    page.wait_for_timeout(800)


def open_metro(page, base, url, tiles=False, expect_live=False):
    page.goto(base + url, wait_until="load")
    page.wait_for_selector("#mpStage", timeout=30000)
    if expect_live:
        page.wait_for_function("() => document.documentElement.classList.contains('map-live')", timeout=20000)
    else:
        # 타일이 막히면 도면 지도로 내려앉는다 (MPT.map === null, map-live 없음)
        page.wait_for_function("() => !!window.MPT && !window.MPT.map && !document.documentElement.classList.contains('map-live')",
                               timeout=20000)
    page.wait_for_timeout(700)
    page.locator("#mpStage").scroll_into_view_if_needed()
    page.wait_for_timeout(250)


def run_drawn_cn(browser, base, lang, path, wide, moving):
    """그려진 노선도 — 중국(시안), 390 모바일(터치 끌기·핀치) 또는 넓은 화면."""
    tag = f"{lang}/cn/그림/{wide[0]}"
    ctx = browser.new_context(
        viewport={"width": wide[0], "height": wide[1]},
        locale="ko-KR" if lang == "ko" else "en-US",
        has_touch=(wide[0] < 900), is_mobile=(wide[0] < 900), device_scale_factor=2,
    )
    serve_routes(ctx, tiles=False)
    page = ctx.new_page()
    errs = watch(page)
    open_metro(page, base, path + "?t=6&v=2", tiles=False, expect_live=False)
    select_places(page, 3)
    r0 = probe(page)
    check(any(v["node"].startswith("__ap__") for v in r0["vpins"]),
          f"[{tag}] 동선 지도에 공항 ✈ 표시가 없다 {[(v['node'], v['text']) for v in r0['vpins']]}")

    page.click('[data-mview="metro"]')
    page.wait_for_timeout(900)
    p0 = probe(page)
    check(p0["pins"] == 0, f"[{tag}] 노선도에 동선 번호 핀이 남아 있다 {p0['pins']}개")
    vp = [v for v in p0["vpins"] if v["text"] == "✈"]
    check(len(vp) == 1, f"[{tag}] 노선도에서 ✈ 표시가 보이지 않는다 {[(v['node'], v['text']) for v in p0['vpins']]}")
    if not vp:
        ctx.close()
        return
    # ① 시안 도시 화면 안에 공항 표시가 실제 좌표로 놓인다
    e0 = assert_on_coords(tag + "/처음", page, p0, "cn")
    v0 = p0["vpins"][0]
    check(p0["stage"]["x"] <= v0["cx"] <= p0["stage"]["x"] + p0["stage"]["w"] and
          p0["stage"]["y"] <= v0["cy"] <= p0["stage"]["y"] + p0["stage"]["h"],
          f"[{tag}] 처음 화면에서 ✈ 가 지도 밖 {v0}")

    # ② + 버튼으로 두 번 확대 — 표시가 노선도와 함께 움직인다
    for _ in range(2):
        page.click("#mpIn")
        page.wait_for_timeout(420)
    p1 = probe(page)
    e1 = assert_on_coords(tag + "/확대", page, p1, "cn")
    check(abs(p1["vpins"][0]["cx"] - v0["cx"]) + abs(p1["vpins"][0]["cy"] - v0["cy"]) > 8,
          f"[{tag}] 확대해도 ✈ 표시가 제자리다 (고정)")

    # ③ 한 손가락 끌기
    if moving == "touch":
        touch_drag(ctx, page, -34, 20)
    else:
        cx, cy = stage_center(page)
        page.mouse.move(cx, cy)
        page.mouse.down()
        page.mouse.move(cx - 70, cy + 40, steps=10)
        page.mouse.up()
        page.wait_for_timeout(450)
    p2 = probe(page)
    assert_on_coords(tag + "/끌기", page, p2, "cn")
    check(abs(p2["vpins"][0]["cx"] - p1["vpins"][0]["cx"]) + abs(p2["vpins"][0]["cy"] - p1["vpins"][0]["cy"]) > 6,
          f"[{tag}] 끌어도 ✈ 표시가 따라오지 않는다 {crypto_key(p1)} → {crypto_key(p2)}")

    # ④ 두 손가락 핀치 (모바일)
    if moving == "touch":
        touch_pinch(ctx, page, 1.6)
        p3 = probe(page)
        assert_on_coords(tag + "/핀치", page, p3, "cn")
        check(abs(p3["vpins"][0]["cx"] - p2["vpins"][0]["cx"]) + abs(p3["vpins"][0]["cy"] - p2["vpins"][0]["cy"]) > 4,
              f"[{tag}] 핀치에도 ✈ 표시가 따라오지 않는다")

    # ⑤ 도시를 바꾸면 그 도시 노선도 좌표계로 다시 놓인다 (상하이)
    page.locator('#rgSwitch button[data-city="*"]').click()
    page.wait_for_timeout(700)
    page.locator('[data-mcity="sh"]').click()
    page.wait_for_timeout(900)
    ps = probe(page)
    check(ps["city"] == "sh", f"[{tag}] 도시 전환이 안 된다 {ps['city']}")
    check(len(ps["vpins"]) == 1, f"[{tag}] 도시를 바꾸니 ✈ 표시가 사라졌다 {len(ps['vpins'])}")
    assert_on_coords(tag + "/상하이", page, ps, "cn")

    # ⑥ 동선 지도로 돌아갔다가 다시 와도 그대로다
    page.locator('[data-mcity="xian"]').click()
    page.wait_for_timeout(700)
    page.click('[data-mview="route"]')
    page.wait_for_timeout(800)
    pr = probe(page)
    check(pr["pins"] > 0 and len(pr["vpins"]) == 1, f"[{tag}] 동선 지도로 돌아오니 핀 {pr['pins']} · 표시 {len(pr['vpins'])}")
    page.click('[data-mview="metro"]')
    page.wait_for_timeout(800)
    pb = probe(page)
    assert_on_coords(tag + "/복귀", page, pb, "cn")

    check(pb["overflow"] <= 0, f"[{tag}] 가로 넘침 {pb['overflow']}px")
    check(not errs, f"[{tag}] 콘솔 에러 {errs[:3]}")
    OUT.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(OUT / f"metro-marker-{lang}-cn-{wide[0]}.png"))
    ctx.close()


def run_live_cn(browser, base):
    """실제 타일 지도(Leaflet) — 넓은 화면, 영문. ✈ 표시가 Leaflet 좌표를 따른다."""
    tag = "en/cn/타일/1280"
    ctx = browser.new_context(viewport={"width": 1280, "height": 900}, locale="en-US")
    serve_routes(ctx, tiles=True)
    page = ctx.new_page()
    errs = watch(page)
    open_metro(page, base, "/en/apps/global/?t=6&v=2", tiles=True, expect_live=True)
    select_places(page, 2)
    page.click('[data-mview="metro"]')
    page.wait_for_timeout(1100)
    p0 = probe(page)
    check(p0["live"], f"[{tag}] 타일 지도가 떠 있지 않다")
    check(p0["pins"] == 0, f"[{tag}] 노선도에 동선 번호 핀이 남아 있다 {p0['pins']}개")
    vp = [v for v in p0["vpins"] if v["text"] == "✈"]
    check(len(vp) == 1, f"[{tag}] 노선도에서 ✈ 표시가 보이지 않는다 {p0['vpins']}")
    if not vp:
        ctx.close()
        return
    assert_on_coords(tag + "/처음", page, p0, "cn")

    page.click("#mpIn")
    page.wait_for_timeout(600)
    p1 = probe(page)
    assert_on_coords(tag + "/확대", page, p1, "cn")
    check(abs(p1["vpins"][0]["cx"] - p0["vpins"][0]["cx"]) + abs(p1["vpins"][0]["cy"] - p0["vpins"][0]["cy"]) > 8,
          f"[{tag}] 확대해도 ✈ 표시가 제자리다 (고정)")

    cx, cy = stage_center(page)
    page.mouse.move(cx, cy)
    page.mouse.down()
    page.mouse.move(cx + 90, cy - 55, steps=12)
    page.mouse.up()
    page.wait_for_timeout(700)
    p2 = probe(page)
    assert_on_coords(tag + "/끌기", page, p2, "cn")
    check(abs(p2["vpins"][0]["cx"] - p1["vpins"][0]["cx"]) + abs(p2["vpins"][0]["cy"] - p1["vpins"][0]["cy"]) > 10,
          f"[{tag}] 끌어도 ✈ 표시가 따라오지 않는다 {crypto_key(p1)} → {crypto_key(p2)}")

    check(p2["overflow"] <= 0, f"[{tag}] 가로 넘침 {p2['overflow']}px")
    check(not errs, f"[{tag}] 콘솔 에러 {errs[:3]}")
    OUT.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(OUT / "metro-marker-en-cn-1280.png"))
    ctx.close()


def run_jp_stay(browser, base, lang, path, wide):
    """일본(가고시마) — 숙소(🏨)와 공항(✈) 표시가 함께 노선도의 좌표를 따른다."""
    tag = f"{lang}/jp/숙소/그림/{wide[0]}"
    ctx = browser.new_context(
        viewport={"width": wide[0], "height": wide[1]},
        locale="ko-KR" if lang == "ko" else "en-US",
        has_touch=True, is_mobile=True, device_scale_factor=2,
    )
    serve_routes(ctx, tiles=False)
    page = ctx.new_page()
    errs = watch(page)
    register_stay(page, base, path)
    open_metro(page, base, path + ("&" if "?" in path else "?") + "t=6&v=2", tiles=False, expect_live=False)
    select_places(page, 1)
    r0 = probe(page)
    check(sorted(v["text"] for v in r0["vpins"]) == ["✈", "🏨"],
          f"[{tag}] 동선 지도에 ✈·🏨 가 없다 {[v['text'] for v in r0['vpins']]}")

    page.click('[data-mview="metro"]')
    page.wait_for_timeout(900)
    p0 = probe(page)
    check(p0["pins"] == 0, f"[{tag}] 노선도에 동선 번호 핀이 남아 있다 {p0['pins']}개")
    check(sorted(v["text"] for v in p0["vpins"]) == ["✈", "🏨"],
          f"[{tag}] 노선도에 ✈·🏨 표시가 보이지 않는다 {[v['text'] for v in p0['vpins']]}")
    if sorted(v["text"] for v in p0["vpins"]) != ["✈", "🏨"]:
        ctx.close()
        return
    assert_on_coords(tag + "/처음", page, p0, "jp")
    stay0 = next(v for v in p0["vpins"] if v["text"] == "🏨")
    check(p0["stage"]["x"] <= stay0["cx"] <= p0["stage"]["x"] + p0["stage"]["w"] and
          p0["stage"]["y"] <= stay0["cy"] <= p0["stage"]["y"] + p0["stage"]["h"],
          f"[{tag}] 처음 화면에서 🏨 가 지도 밖 {stay0}")

    page.click("#mpIn")
    page.wait_for_timeout(500)
    p1 = probe(page)
    assert_on_coords(tag + "/확대", page, p1, "jp")
    touch_drag(ctx, page, 24, -18)
    p2 = probe(page)
    assert_on_coords(tag + "/끌기", page, p2, "jp")
    touch_pinch(ctx, page, 1.5)
    p3 = probe(page)
    assert_on_coords(tag + "/핀치", page, p3, "jp")
    check(p3["overflow"] <= 0, f"[{tag}] 가로 넘침 {p3['overflow']}px")
    check(not errs, f"[{tag}] 콘솔 에러 {errs[:3]}")
    OUT.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(OUT / f"metro-marker-{lang}-jp-{wide[0]}.png"))
    ctx.close()


def main():
    httpd = serve_site()
    base = f"http://127.0.0.1:{PORT}"
    try:
        with sync_playwright() as pw:
            br = pw.chromium.launch()
            run_drawn_cn(br, base, "ko", "/apps/global/", (390, 844), "touch")
            run_drawn_cn(br, base, "ko", "/apps/global/", (1280, 900), "mouse")
            run_live_cn(br, base)
            run_jp_stay(br, base, "ko", "/apps/global/?c=jp", (390, 844))
            run_jp_stay(br, base, "en", "/en/apps/global/?c=jp", (390, 844))
            br.close()
    finally:
        httpd.shutdown()
    print(f"\n{checks} checks, {len(fails)} failed")
    if fails:
        print("FAILED:")
        for f in fails:
            print(" - " + f)
        return 1
    print("OK — 지하철 노선도의 ✈·🏨 동선 표시가 노선도와 함께 움직인다")
    return 0


if __name__ == "__main__":
    sys.exit(main())
