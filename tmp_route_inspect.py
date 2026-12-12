#!/usr/bin/env python3
"""inspect the live route overlay"""
import os
os.environ["LD_LIBRARY_PATH"] = ("/workspace/.cache/chromium-sysroot/usr/lib/x86_64-linux-gnu:"
                                 "/workspace/.libs/usr/lib/x86_64-linux-gnu:" + os.environ.get("LD_LIBRARY_PATH", ""))
from playwright.sync_api import sync_playwright

URL = "https://opennoteworks.com/apps/china/xian-shanghai/?r=xian&t=5"
with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 1280, "height": 1000}, locale="ko-KR")
    page = ctx.new_page()
    page.goto(URL, wait_until="load")
    ids = page.evaluate("() => { const d = JSON.parse(document.getElementById('hub-data').textContent);"
                        " return d.places.filter(p => p.city === 'xian' && p.lat).slice(0, 3).map(p => p.id); }")
    page.evaluate("([ids]) => { localStorage.setItem('fn.hub.cn.ko.sel', JSON.stringify(Object.fromEntries(ids.map(i => [i, true]))));"
                  " localStorage.setItem('fn.hub.cn.ko.selOrder', ids.join(',')); localStorage.setItem('fn.hub.cn.ko.tab', '5'); }", [ids])
    page.goto(URL, wait_until="load")
    page.wait_for_function("() => document.documentElement.classList.contains('map-live')", timeout=30000)
    page.wait_for_timeout(1200)
    print(page.evaluate("""() => {
      const svg = document.getElementById('mpSvg');
      const poly = document.querySelector('#mpWorld polyline');
      const m = window.MPT.map;
      const st = document.getElementById('mpStage').getBoundingClientRect();
      const res = { viewBox: svg.getAttribute('viewBox'), par: svg.getAttribute('preserveAspectRatio'),
                    svgRect: [Math.round(svg.getBoundingClientRect().x - st.x), Math.round(svg.getBoundingClientRect().y - st.y),
                              Math.round(svg.getBoundingClientRect().width), Math.round(svg.getBoundingClientRect().height)],
                    svgStyle: (() => { const c = getComputedStyle(svg); return [c.position, c.zIndex, c.opacity, c.width, c.height]; })(),
                    inner: (() => { const c = getComputedStyle(document.getElementById('mpInner')); return [c.transform, c.position, c.zIndex]; })(),
                    points: poly ? poly.getAttribute('points') : null };
      if (poly) {
        const c = getComputedStyle(poly);
        res.poly = { stroke: c.stroke, sw: c.strokeWidth, dash: c.strokeDasharray, opacity: c.opacity,
                     len: poly.getTotalLength(), bbox: poly.getBBox(), rect: poly.getBoundingClientRect(),
                     cssVar: getComputedStyle(document.documentElement).getPropertyValue('--red2') };
        const r = poly.getBoundingClientRect();
        const mid = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
        res.midEl = mid ? (mid.id || mid.className || mid.tagName) : null;
      }
      return res;
    }"""))
    b.close()
