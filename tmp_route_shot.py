#!/usr/bin/env python3
"""route-on-tiles screenshot: zoom to the three picked stops and capture the stage."""
import os
os.environ["LD_LIBRARY_PATH"] = ("/workspace/.cache/chromium-sysroot/usr/lib/x86_64-linux-gnu:"
                                 "/workspace/.libs/usr/lib/x86_64-linux-gnu:" + os.environ.get("LD_LIBRARY_PATH", ""))
from playwright.sync_api import sync_playwright

URL = "https://opennoteworks.com/apps/china/xian-shanghai/?r=xian&t=5"
with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 1280, "height": 1000}, locale="ko-KR", device_scale_factor=2)
    page = ctx.new_page()
    page.goto(URL, wait_until="load")
    ids = page.evaluate("() => { const d = JSON.parse(document.getElementById('hub-data').textContent);"
                        " return d.places.filter(p => p.city === 'xian' && p.lat).slice(0, 3).map(p => p.id); }")
    page.evaluate("([ids]) => { localStorage.setItem('fn.hub.cn.ko.sel', JSON.stringify(Object.fromEntries(ids.map(i => [i, true]))));"
                  " localStorage.setItem('fn.hub.cn.ko.selOrder', ids.join(',')); localStorage.setItem('fn.hub.cn.ko.tab', '5'); }", [ids])
    page.goto(URL, wait_until="load")
    page.wait_for_function("() => document.documentElement.classList.contains('map-live')", timeout=30000)
    page.wait_for_timeout(1000)
    page.evaluate("""([ids]) => {
      const d = JSON.parse(document.getElementById('hub-data').textContent);
      const by = {}; d.places.forEach(p => by[p.id] = p);
      const pts = ids.map(i => [by[i].lat, by[i].lon]);
      const m = window.MPT.map;
      m.fitBounds(L.Bounds ? L.latLngBounds(pts) : pts, {padding: [40, 40]});
    }""", [ids])
    page.wait_for_timeout(1500)
    print(page.evaluate("""() => {
      const poly = document.querySelector('#mpWorld polyline');
      const q = poly ? poly.getBoundingClientRect() : null;
      const st = document.getElementById('mpStage').getBoundingClientRect();
      return { poly: q ? [Math.round(q.x - st.x), Math.round(q.y - st.y), Math.round(q.width), Math.round(q.height)] : null,
               worst1: (() => { const m = window.MPT.map, d = JSON.parse(document.getElementById('hub-data').textContent);
                 const by = {}; d.places.forEach(p => by[p.id] = p);
                 let w = 0; document.querySelectorAll('#mpStage .pin').forEach(b => {
                   const p = by[b.getAttribute('data-pin')]; if (!p) return;
                   const cp = m.latLngToContainerPoint([p.lat, p.lon]);
                   w = Math.max(w, Math.hypot(cp.x - b.offsetLeft, cp.y - b.offsetTop)); });
                 return +w.toFixed(2); })() };
    }"""))
    page.locator("#mpStage").screenshot(path="/workspace/reports/hub-map-route-on-tiles.png")
    b.close()
