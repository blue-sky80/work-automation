#!/usr/bin/env python3
"""live check on opennoteworks.com — pins/route follow the real OSM map."""
import os, math, json
os.environ["LD_LIBRARY_PATH"] = ("/workspace/.cache/chromium-sysroot/usr/lib/x86_64-linux-gnu:"
                                 "/workspace/.libs/usr/lib/x86_64-linux-gnu:" + os.environ.get("LD_LIBRARY_PATH", ""))
from playwright.sync_api import sync_playwright

URL = "https://opennoteworks.com/apps/china/xian-shanghai/?r=xian&t=5"
MEASURE = r"""
() => {
  const data = JSON.parse(document.getElementById('hub-data').textContent);
  const by = {}; data.places.forEach(p => { by[p.id] = p; });
  const stage = document.getElementById('mpStage');
  const svg = document.getElementById('mpSvg');
  const map = window.MPT && window.MPT.map;
  const pins = {};
  [...stage.querySelectorAll('.pin')].forEach(b => { pins[b.getAttribute('data-pin')] = { x: b.offsetLeft, y: b.offsetTop }; });
  const out = { live: document.documentElement.classList.contains('map-live'), n: Object.keys(pins).length,
                z: map ? map.getZoom() : null, c: map ? [map.getCenter().lat, map.getCenter().lng] : null,
                pins: pins, worst: 0, poly: [], flags: map ? {d: map.dragging.enabled(), t: map.touchZoom.enabled(),
                w: map.scrollWheelZoom.enabled(), b: map.doubleClickZoom.enabled()} : null,
                zsvg: getComputedStyle(svg).zIndex, op: getComputedStyle(svg).opacity };
  if (map && out.live) Object.keys(pins).forEach(id => {
    const p = by[id]; if (!p) return;
    const q = map.latLngToContainerPoint([p.lat, p.lon]);
    out.worst = Math.max(out.worst, Math.hypot(q.x - pins[id].x, q.y - pins[id].y));
  });
  const poly = document.querySelector('#mpWorld polyline');
  if (poly) {
    const ctm = poly.getScreenCTM(), r = stage.getBoundingClientRect();
    const ox = r.left + stage.clientLeft, oy = r.top + stage.clientTop;
    out.poly = poly.getAttribute('points').trim().split(/\s+/).map(s => s.split(',').map(Number))
      .map(([x, y]) => { const q = new DOMPoint(x, y).matrixTransform(ctm); return { x: q.x - ox, y: q.y - oy }; });
  }
  out.route = [...stage.querySelectorAll('.pin[aria-pressed="true"]')].map(b => b.getAttribute('data-pin'));
  return out;
}"""
with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 1280, "height": 1000}, locale="ko-KR")
    page = ctx.new_page()
    page.on("pageerror", lambda e: print("PAGEERROR:", e))
    page.goto(URL, wait_until="load")
    ids = page.evaluate("() => { const d = JSON.parse(document.getElementById('hub-data').textContent);"
                        " return d.places.filter(p => p.city === 'xian' && p.lat).slice(0, 3).map(p => p.id); }")
    page.evaluate("([ids]) => { localStorage.setItem('fn.hub.cn.ko.sel', JSON.stringify(Object.fromEntries(ids.map(i => [i, true]))));"
                  " localStorage.setItem('fn.hub.cn.ko.selOrder', ids.join(',')); localStorage.setItem('fn.hub.cn.ko.tab', '5'); }", [ids])
    page.goto(URL, wait_until="load")
    page.wait_for_function("() => document.documentElement.classList.contains('map-live')", timeout=30000)
    page.wait_for_timeout(1200)
    m0 = page.evaluate(MEASURE)
    print("boot:", {k: m0[k] for k in ("live", "n", "z", "worst", "flags", "zsvg", "op")})
    gaps = [math.hypot(m0["poly"][i]["x"] - m0["pins"][pid]["x"], m0["poly"][i]["y"] - m0["pins"][pid]["y"])
            for i, pid in enumerate(m0["route"]) if i < len(m0["poly"])]
    page.locator("#mpStage").screenshot(path="/workspace/reports/hub-map-live-pins.png")
    print("route pts:", len(m0["poly"]), "poly-pin gap max:", round(max(gaps), 2) if gaps else None)
    pt = page.evaluate("""() => { const st = document.getElementById('mpStage').getBoundingClientRect();
      for (const [fx,fy] of [[0.1,0.12],[0.9,0.88],[0.5,0.08],[0.08,0.7]]) {
        const x = st.left + st.width*fx, y = st.top + st.height*fy; const el = document.elementFromPoint(x,y);
        if (el && el.closest('.leaflet-container') && !el.closest('.pin')) return {x,y}; } return null; }""")
    page.mouse.move(pt["x"], pt["y"]); page.mouse.down()
    for i in range(1, 11): page.mouse.move(pt["x"] - 14 * i, pt["y"] - 7 * i)
    page.mouse.up(); page.wait_for_timeout(900)
    m1 = page.evaluate(MEASURE)
    one = m0["route"][0]
    print("drag:", {"dz": round(m1["z"] - m0["z"], 3), "worst": round(m1["worst"], 2),
                    "pin_dx": m1["pins"][one]["x"] - m0["pins"][one]["x"],
                    "pin_dy": m1["pins"][one]["y"] - m0["pins"][one]["y"],
                    "center_moved_m": round(math.hypot(m1["c"][0] - m0["c"][0], m1["c"][1] - m0["c"][1]) * 111000)})
    page.mouse.move(pt["x"], pt["y"]); page.mouse.wheel(0, -350); page.wait_for_timeout(900)
    m2 = page.evaluate(MEASURE)
    print("wheel:", {"z": round(m2["z"], 2), "worst": round(m2["worst"], 2)})
    page.locator("#mpIn").click(); page.wait_for_timeout(700)
    m3 = page.evaluate(MEASURE)
    print("plus button:", {"z": round(m3["z"], 2), "worst": round(m3["worst"], 2)})
    b.close()
