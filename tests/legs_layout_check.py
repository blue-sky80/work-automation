#!/usr/bin/env python3
"""구간별 이동 점검 — 추천 이동수단 자동 선택·구간 변경·PC/모바일 정렬.

동만 님 요청 (2026-12-14):
  "구간별 이동"에서 197 m·465 m 같은 도보 구간까지 전부 `대중교통`으로 나오고,
  PC에서 시간·거리 글자와 [대중교통 ▾] 선택박스가 여백 없이 붙어 행마다 들쭉날쭉하다.

확인하는 것
  ① 짧은 구간(1.2km 이하)은 도보, 먼 구간은 대중교통이 기본 선택된다
  ② 가고시마 20km 이상 구간도 차량 없음(기본)이면 대중교통이다 — 차는 '차량 있음'에서만
     (동만 님 지적 2026-12-15: "차량이 없음인데 이동수단으로 차가 선택이 되고 있고")
  ③ 한 구간을 다른 이동수단으로 바꾸면 그 구간만 바뀌고, 새로 고쳐도 유지된다
     (추천값으로 되돌리면 저장값이 지워진다)
  ④ PC·모바일 모두 모든 행의 선택박스 왼쪽·오른쪽 끝이 같은 x에 선다
  ⑤ 390px 가로 넘침 0·콘솔 에러 0

    python3 tests/legs_layout_check.py                 # 저장소를 로컬에서 연다
    python3 tests/legs_layout_check.py --base https://opennoteworks.com --shots ../reports/legs-fix
"""
from __future__ import annotations

import argparse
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
PORT = 8881
CACHE = Path("/workspace/.cache/leaflet-1.9.4")
PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360000002000001e221bc330000000049454e44ae426082"
)

# 한 동선에 아주 짧은 구간과 먼 구간이 섞이게 고른 곳 (시안: 72m · 33.8km · 31.8km · 157m)
RUNS = [
    {"tag": "ko/china/1280", "path": "/apps/global/", "data": "ko-cn", "key": "cn",
     "plan": ["mosque", "xa-dapiyuan", "bmy", "dxj", "xa-geming"], "size": (1280, 800), "lang": "ko"},
    {"tag": "ko/china/390", "path": "/apps/global/", "data": "ko-cn", "key": "cn",
     "plan": ["mosque", "xa-dapiyuan", "bmy", "dxj", "xa-geming"], "size": (390, 844), "lang": "ko"},
    {"tag": "ko/japan/1280", "path": "/apps/global/?c=jp", "data": "ko-jp", "key": "jp",
     "plan": ["visitor", "islandview", "chirantokkou", "flowerpark"], "size": (1280, 800), "lang": "ko"},
]
TXT = {
    "ko": {"walk": "도보", "transit": "대중교통", "drive": "차량·택시", "min": "분"},
}

fails: list[str] = []
checks = 0


def check(ok, msg):
    global checks
    checks += 1
    if not ok:
        fails.append(msg)
        print("  FAIL " + msg)


def places_of(name):
    d = json.loads((ROOT / "assets" / "hub" / "data" / (name + ".json")).read_text())
    return {p["id"]: p for p in d["places"]}


def km_between(a, b):
    import math
    R = 6371
    dlat = (b["lat"] - a["lat"]) * math.pi / 180
    dlon = (b["lon"] - a["lon"]) * math.pi / 180
    la1, la2 = a["lat"] * math.pi / 180, b["lat"] * math.pi / 180
    h = math.sin(dlat / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin(dlon / 2) ** 2
    return 2 * R * math.asin(math.sqrt(h))


def expected_mode(a, b, km, trans):
    if km <= 1.2:
        return "walk"
    if trans == "walk":
        return "walk"
    if trans == "drive":
        return "drive"
    # 가고시마 20km 이상을 차로 잡던 옛 규칙은 2026-12-15에 걷어냄 —
    # 차량 없음(기본)이면 멀어도 대중교통이다 (동만 님: "차량이 없음인데 차가 선택이 되고")
    return "transit"


def serve_routes(ctx):
    def handler(route):
        u = route.request.url
        if "leaflet.js" in u:
            route.fulfill(path=str(CACHE / "leaflet.js"), content_type="application/javascript",
                          headers={"access-control-allow-origin": "*"})
        elif "leaflet.css" in u:
            route.fulfill(path=str(CACHE / "leaflet.css"), content_type="text/css",
                          headers={"access-control-allow-origin": "*"})
        elif "tile.openstreetmap.org" in u:
            route.fulfill(body=PNG, content_type="image/png", headers={"access-control-allow-origin": "*"})
        elif "googlesyndication" in u or "adsbygoogle" in u:
            route.fulfill(body="", content_type="application/javascript")
        else:
            route.continue_()
    ctx.route("**/*", handler)


def rows_of(page):
    return page.evaluate("""() => [...document.querySelectorAll('#mpLegs .row')].map(r => {
        const v = r.querySelector('.v'), sel = r.querySelector('select.legsel');
        const st = r.querySelector('.legstat');
        const stat = st ? st.textContent.replace(/\\s+/g, ' ').trim() : '';
        const box = sel ? sel.getBoundingClientRect() : null;
        const stb = st ? st.getBoundingClientRect() : null;
        return {stat: stat, name: (r.querySelector('.n small') || {}).textContent || '',
                mode: sel ? sel.value : null,
                from: sel ? sel.getAttribute('data-legfrom') : null,
                to: sel ? sel.getAttribute('data-legto') : null,
                left: box ? box.left : null, right: box ? box.right : null,
                width: box ? box.width : null, statRight: stb ? stb.right : null};
    })""")


def km_of(stat):
    """'🚶 6 분 · 465 m' / '🚇 26 분 · 5.0 km' → 0.465 / 5.0"""
    tail = stat.split("·")[-1].strip()
    num = tail.replace(",", "").split(" ")[0]
    try:
        val = float(num)
    except ValueError:
        return None
    return val / 1000 if tail.endswith(" m") else val


def seed(page, base, run):
    page.goto(base + run["path"] + ("&" if "?" in run["path"] else "?") + "p=" + ",".join(run["plan"]) + "&v=2", wait_until="load")
    page.wait_for_timeout(900)


def run_one(browser, base, run, shots):
    tag = run["tag"]
    t = TXT["ko"]
    keep = places_of(run["data"])
    ctx = browser.new_context(viewport={"width": run["size"][0], "height": run["size"][1]}, locale="ko-KR")
    serve_routes(ctx)
    page = ctx.new_page()
    errs = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)

    seed(page, base, run)
    page.goto(base + run["path"] + ("&" if "?" in run["path"] else "?") + "t=6&v=2&r=kg", wait_until="load")
    page.wait_for_selector("#mpLegs .row", timeout=25000)
    page.wait_for_timeout(1200)

    rows = rows_of(page)
    # 2026-12-15: 하루의 동선에 공항(✈)과 숙소(🏨) 구간이 함께 들어간다 — 담은 곳끼리의
    # 구간은 그대로 (n-1)줄이어야 하고, 그 밖의 줄은 공항·숙소 이름을 단 구간이다
    def is_place(i):
        return bool(i) and i in keep
    place_rows = [r for r in rows if is_place(r["from"]) and is_place(r["to"])]
    virtual = [r for r in rows if not (is_place(r["from"]) and is_place(r["to"]))]
    check(len(place_rows) == len(run["plan"]) - 1,
          f"[{tag}] 담은 곳 사이 구간 {len(place_rows)}줄 / 기대 {len(run['plan']) - 1}")
    check(all(v["from"] and v["to"] for v in virtual), f"[{tag}] 이름 없는 구간 {virtual}")
    check(all(r["mode"] for r in rows), f"[{tag}] 선택박스 없는 줄 {[r for r in rows if not r['mode']]}")

    # ① ② 추천값
    for r in rows:
        km = km_of(r["stat"])
        if km is None or not (r["from"] and r["to"]) or not is_place(r["from"]) or not is_place(r["to"]):
            continue
        exp = expected_mode(keep[r["from"]], keep[r["to"]], km, "transit")
        check(r["mode"] == exp, f"[{tag}] {r['name'].strip()} {r['stat']} → {r['mode']} (기대 {exp})")
    short = [r for r in rows if (km_of(r["stat"]) if km_of(r["stat"]) is not None else 99) <= 1.2]
    long_ = [r for r in rows if (km_of(r["stat"]) or 0) > 1.2]
    check(short and all(r["mode"] == "walk" for r in short),
          f"[{tag}] 짧은 구간 기본 도보 {[(r['stat'], r['mode']) for r in short]}")
    for r in long_:
        if not (is_place(r["from"]) and is_place(r["to"])):
            continue
        exp = expected_mode(keep[r["from"]], keep[r["to"]], km_of(r["stat"]), "transit")
        check(r["mode"] == exp, f"[{tag}] 먼 구간 {r['stat']} → {r['mode']} (기대 {exp})")

    # ④ 정렬 — 선택박스 왼쪽·오른쪽 끝이 같은 x
    boxes = [r for r in rows if r["left"] is not None]
    lefts = [round(r["left"], 1) for r in boxes]
    rights = [round(r["right"], 1) for r in boxes]
    check(max(lefts) - min(lefts) <= 1.0, f"[{tag}] 선택박스 왼쪽 끝 어긋남 {lefts}")
    check(max(rights) - min(rights) <= 1.0, f"[{tag}] 선택박스 오른쪽 끝 어긋남 {rights}")
    check(all(r["statRight"] <= r["left"] - 4 for r in boxes if r["statRight"] is not None),
          f"[{tag}] 글자와 선택박스가 붙어 있다 {[(round(r['statRight'], 1), round(r['left'], 1)) for r in boxes]}")
    check(all(80 <= r["width"] <= 120 for r in boxes), f"[{tag}] 선택박스 폭 {[round(r['width'], 1) for r in boxes]}")

    if shots:
        page.locator("#mvSide").screenshot(path=str(shots / f"legs-{tag.replace('/', '-')}.png"))
        page.screenshot(path=str(shots / f"full-{tag.replace('/', '-')}.png"))

    # ③ 한 구간만 바꾸기 → 그 구간만, 새로 고쳐도 유지
    if short:
        idx = rows.index(short[0])
        sel = page.locator("#mpLegs select.legsel").nth(idx)
        sel.select_option("transit")
        page.wait_for_timeout(600)
        after = rows_of(page)
        check(after[idx]["mode"] == "transit", f"[{tag}] 짧은 구간을 대중교통으로 바꿨는데 {after[idx]['mode']}")
        for j, r in enumerate(after):
            if j != idx:
                check(r["mode"] == rows[j]["mode"], f"[{tag}] 다른 구간까지 바뀌었다 {r['mode']} / {rows[j]['mode']}")
        page.reload(wait_until="load")
        page.wait_for_selector("#mpLegs .row", timeout=25000)
        page.wait_for_timeout(1000)
        again = rows_of(page)
        check(again[idx]["mode"] == "transit", f"[{tag}] 새로 고친 뒤 대중교통이 풀렸다 {again[idx]['mode']}")
        # 추천값으로 되돌리면 저장값이 지워진다
        page.locator("#mpLegs select.legsel").nth(idx).select_option("walk")
        page.wait_for_timeout(600)
        over = page.evaluate("""() => {
            const k = Object.keys(localStorage).find(k => /legMode$/.test(k));
            return k ? JSON.parse(localStorage.getItem(k)) : {};
        }""")
        check(not over, f"[{tag}] 추천값으로 되돌렸는데 저장값이 남았다 {over}")
        page.reload(wait_until="load")
        page.wait_for_selector("#mpLegs .row", timeout=25000)
        page.wait_for_timeout(900)
        check(rows_of(page)[idx]["mode"] == "walk", f"[{tag}] 도보로 되돌린 값이 풀렸다")

    # 차 버튼 — 먼 구간이 차량·택시로, 짧은 구간은 그대로 도보
    if run["key"] == "cn":
        page.click('#mvRouteTop [data-trans="drive"]')
        page.wait_for_timeout(800)
        drv = rows_of(page)
        check(all(r["mode"] == "drive" for r in drv if (km_of(r["stat"]) or 0) > 1.2),
              f"[{tag}] 차 선택 뒤 먼 구간 {[(r['stat'], r['mode']) for r in drv]}")
        check(all(r["mode"] == "walk" for r in drv if (km_of(r["stat"]) if km_of(r["stat"]) is not None else 99) <= 1.2),
              f"[{tag}] 차 선택에도 짧은 구간이 차가 됐다 {[(r['stat'], r['mode']) for r in drv]}")
        if shots:
            page.locator("#mvSide").screenshot(path=str(shots / f"legs-{tag.replace('/', '-')}-drive.png"))
        page.click('#mvRouteTop [data-trans="transit"]')
        page.wait_for_timeout(600)

    ov = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
    check(ov <= 0, f"[{tag}] 가로 넘침 {ov}px")
    check(not errs, f"[{tag}] 콘솔 에러 {errs[:3]}")
    ctx.close()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="")
    ap.add_argument("--shots", default="")
    args = ap.parse_args()
    shots = Path(args.shots).resolve() if args.shots else None
    if shots:
        shots.mkdir(parents=True, exist_ok=True)
    srv = None
    base = args.base.rstrip("/")
    if not base:
        socketserver.TCPServer.allow_reuse_address = True
        srv = socketserver.ThreadingTCPServer(
            ("127.0.0.1", PORT), functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT)))
        srv.RequestHandlerClass.log_message = lambda *a, **k: None
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{PORT}"
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            # 다크 모드 색 변수도 한 번 확인한다
            ctx = browser.new_context(viewport={"width": 1280, "height": 800}, locale="ko-KR",
                                      color_scheme="dark")
            serve_routes(ctx)
            page = ctx.new_page()
            seed(page, base, RUNS[0])
            page.goto(base + RUNS[0]["path"] + ("&" if "?" in RUNS[0]["path"] else "?") + "t=6&v=2&r=kg", wait_until="load")
            page.wait_for_selector("#mpLegs .row", timeout=25000)
            page.wait_for_timeout(1000)
            if shots:
                page.locator("#mvSide").screenshot(path=str(shots / "legs-dark-1280.png"))
            ctx.close()
            for run in RUNS:
                run_one(browser, base, run, shots)
            browser.close()
    finally:
        if srv:
            srv.shutdown()
    if fails:
        print(f"\n!! {len(fails)} / {checks} 실패")
        for f in fails[:20]:
            print("  -", f)
        return 1
    print(f"\n==== 구간별 이동 점검 통과 — {checks}개 확인 ====")
    return 0


if __name__ == "__main__":
    sys.exit(main())
