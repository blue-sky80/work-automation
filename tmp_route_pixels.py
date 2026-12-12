#!/usr/bin/env python3
"""route visible on the tiles: pixel check along the dashed line"""
import os, math, io
os.environ["LD_LIBRARY_PATH"] = ("/workspace/.cache/chromium-sysroot/usr/lib/x86_64-linux-gnu:"
                                 "/workspace/.libs/usr/lib/x86_64-linux-gnu:" + os.environ.get("LD_LIBRARY_PATH", ""))
from playwright.sync_api import sync_playwright
from PIL import Image

URL = "https://opennoteworks.com/apps/china/xian-shanghai/?r=xian&t=5"
with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 1280, "height": 1000}, locale="ko-KR", device_scale_factor=2)
    page = ctx.new_page()
    page.goto(URL, wait_until="load")
    ids = page.evaluate("() => { const d = JSON.parse(document.getElementById('hub-data').textContent);"
                        " const ps = d.places.filter(p => p.city === 'xian' && p.lat);"
                        " return [ps[0].id, ps[10].id, ps[40].id]; }")
    page.evaluate("([ids]) => { localStorage.setItem('fn.hub.cn.ko.sel', JSON.stringify(Object.fromEntries(ids.map(i => [i, true]))));"
                  " localStorage.setItem('fn.hub.cn.ko.selOrder', ids.join(',')); localStorage.setItem('fn.hub.cn.ko.tab', '5'); }", [ids])
    page.goto(URL, wait_until="load")
    page.wait_for_function("() => document.documentElement.classList.contains('map-live')", timeout=30000)
    page.wait_for_timeout(1000)
    # view exactly what the map fit for the selection
    page.wait_for_timeout(500)
    box = page.locator("#mpStage").bounding_box()
    png = page.locator("#mpStage").screenshot()
    img = Image.open(io.BytesIO(png)).convert("RGB")
    scale = img.width / box["width"]
    pts = page.evaluate("""() => {
      const poly = document.querySelector('#mpWorld polyline');
      const r = poly.getBoundingClientRect();
      const st = document.getElementById('mpStage').getBoundingClientRect();
      return poly.getAttribute('points').trim().split(/\\s+/).map(s => s.split(',').map(Number))
        .map(([x, y]) => { const q = new DOMPoint(x, y).matrixTransform(poly.getScreenCTM());
                           return [ (q.x - st.left) * 1, (q.y - st.top) * 1 ]; });
    }""")
    print("route points (stage px):", [[round(a), round(b)] for a, b in pts])

    def red_along(a, c):
        hits = tot = 0
        n = 120
        for i in range(n + 1):
            x = a[0] + (c[0] - a[0]) * i / n
            y = a[1] + (c[1] - a[1]) * i / n
            for dy in (-1, 0, 1):
                tot += 1
                px = img.getpixel((int(x * scale), int((y + dy) * scale)))
                if abs(px[0] - 139) < 60 and abs(px[1] - 43) < 55 and abs(px[2] - 32) < 55:
                    hits += 1
        return hits, tot

    for i in range(len(pts) - 1):
        print(f"segment {i+1}→{i+2}: dark-red pixels {red_along(pts[i], pts[i+1])}")
    img.save("/workspace/reports/hub-map-route-pixels.png")
    b.close()
