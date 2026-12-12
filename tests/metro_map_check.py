#!/usr/bin/env python3
"""지하철 노선도 점검 — 동선 지도(TAB 05) 안의 🚇 지하철 노선도 탭.

동만 님이 요청한 기능의 회귀 검사다.
  "지하철 노선도도 동선지도에 별도탭으로 추가해줘 / 추가된 지역에 지하철 노선이 있으면
   지역별로 선택 할수 있도록 / 호선별로 체크박스를 만들어서 선택된 노선은 진하게
   선택안된노선은 흐리게"

확인하는 것
  ① 데이터: 도시별 노선·역·좌표·공식 색이 실제 범위 안에 있고, 역은 노선에 속한다
  ② 한·영 4개 허브와 통합 미니앱에 🗺️/🚇 서브 탭이 있고 서로 전환된다
  ③ 지역(시안·상하이·칭다오 / 가고시마)별 선택 → 그 도시의 호선 체크박스가 그려진다
  ④ 체크 해제 → 그 노선이 실제로 흐려지고(opacity 0.18·굵기 1.6) 역·역명이 빠진다
     체크 → 진해지고(opacity 1·굵기 4.4 이상) 다시 그려진다
  ⑤ 전체 선택 / 전체 해제, 역 클릭 → 역명(현지어·영어)·지나는 노선 팝업
  ⑥ 지도 탭으로 돌아오면 기존 동선 지도(핀·동선)가 그대로 살아 있다
  ⑦ 390px 가로 넘침 0px, 서브 탭·호선 체크가 지도와 겹치지 않는다, 콘솔 에러 0건
  ⑧ 스크린샷을 남긴다

    python3 tests/metro_map_check.py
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
import urllib.request
from pathlib import Path

os.environ["LD_LIBRARY_PATH"] = (
    "/workspace/.cache/chromium-sysroot/usr/lib/x86_64-linux-gnu:"
    "/workspace/.libs/usr/lib/x86_64-linux-gnu:" + os.environ.get("LD_LIBRARY_PATH", "")
)
from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT.parent
SHOTS = Path("/workspace/handoffs/🚇-동선-지도에-지역-호선별-지하철-노선도-탭-추가/shots")
PORT = 8873
MINI_PORT = 8874
CDN = "https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/"
CACHE = Path("/workspace/.cache/leaflet-1.9.4")
PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360000002000001e221bc330000000049454e44ae426082"
)

PAGES = [
    ("ko", "cn", "/apps/china/xian-shanghai/"),
    ("ko", "jp", "/apps/japan/kagoshima/"),
    ("en", "cn", "/en/apps/china/xian-shanghai/"),
    ("en", "jp", "/en/apps/japan/kagoshima/"),
]
# 시·도시 범위(대략) — 역·선로 좌표가 엉뚱한 곳에 찍히지 않았는지 보는 거친 울타리
BOX = {
    "xian": (33.9, 34.7, 108.4, 109.4),
    "sh": (30.6, 31.7, 120.7, 122.2),
    "qd": (35.4, 36.7, 119.4, 121.0),
    "kg": (31.4, 31.7, 130.3, 130.7),
}

fails: list[str] = []
notes: list[str] = []
checks = 0


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def check(cond, msg):
    global checks
    checks += 1
    if not cond:
        fails.append(msg)
    return cond


def load_data(country):
    path = ROOT / "assets" / "hub" / f"metro-{country}.json"
    return json.loads(path.read_text(encoding="utf-8"))


def data_checks():
    """① 노선 데이터 자체 — 좌표·색·소속"""
    total_lines = total_stops = 0
    for country, cities in (("cn", ["xian", "sh", "qd"]), ("jp", ["kg"])):
        d = load_data(country)
        check(set(cities).issubset(d["cities"].keys()), f"[data] {country} 도시 누락 {list(d['cities'])}")
        for key in cities:
            c = d["cities"][key]
            box = BOX[key]
            check(len(c["lines"]) >= 2, f"[data] {key} 노선 {len(c['lines'])}개")
            check(len(c["stops"]) >= 15, f"[data] {key} 역 {len(c['stops'])}개")
            total_lines += len(c["lines"])
            total_stops += len(c["stops"])
            for ln in c["lines"]:
                check(re.fullmatch(r"#[0-9A-F]{6}", ln["c"]) is not None, f"[data] {key} {ln['r']} 색 {ln['c']!r}")
                check(len(ln["g"]) >= 2, f"[data] {key} {ln['r']} 선로 점 {len(ln['g'])}개")
                check(len(ln["s"]) >= 5, f"[data] {key} {ln['r']} 정차역 {len(ln['s'])}개")
                for lat, lon in ln["g"]:
                    if not (box[0] <= lat <= box[1] and box[2] <= lon <= box[3]):
                        check(False, f"[data] {key} {ln['r']} 선로가 범위 밖 ({lat},{lon})")
                        break
                for i in ln["s"]:
                    if not (0 <= i < len(c["stops"])):
                        check(False, f"[data] {key} {ln['r']} 역 번호 {i} 가 목록 밖")
                        break
            served = set()
            for st in c["stops"]:
                served.update(st["l"])
                check(st["n"] and st["k"], f"[data] {key} 역 이름 {st}")
                if not (box[0] <= st["ll"][0] <= box[1] and box[2] <= st["ll"][1] <= box[3]):
                    check(False, f"[data] {key} 역 {st['n']} 좌표가 범위 밖 {st['ll']}")
                for li in st["l"]:
                    if not (0 <= li < len(c["lines"])):
                        check(False, f"[data] {key} 역 {st['n']} 노선 번호 {li} 가 목록 밖")
            check(len(served) == len(c["lines"]), f"[data] {key} 어느 역에도 없는 노선이 있다")
            # all geometry inside the city bounds the page fits to
            b = c["b"]
            check(b[0] < b[2] and b[1] < b[3], f"[data] {key} 경계 {b}")
    notes.append(f"[data] 노선 {total_lines}개 · 역 {total_stops}개 (중국 3도시 + 가고시마)")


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
    def handler(route):
        url = route.request.url
        if "leaflet.js" in url:
            route.fulfill(path=str(libs["leaflet.js"]), content_type="application/javascript",
                          headers={"access-control-allow-origin": "*"}) if tiles else route.abort()
        elif "leaflet.css" in url:
            route.fulfill(path=str(libs["leaflet.css"]), content_type="text/css",
                          headers={"access-control-allow-origin": "*"}) if tiles else route.abort()
        elif "tile.openstreetmap.org" in url:
            route.fulfill(body=PNG, content_type="image/png",
                          headers={"access-control-allow-origin": "*"}) if tiles else route.abort()
        elif "googlesyndication" in url or "adsbygoogle" in url:
            route.fulfill(body="", content_type="application/javascript")
        else:
            route.continue_()
    ctx.route("**/*", handler)


PROBE = r"""
() => {
  const stage = document.getElementById('mpStage');
  const rect = el => { const q = el.getBoundingClientRect();
                       return { x: q.left, y: q.top, w: q.width, h: q.height }; };
  const world = document.getElementById('mpWorld');
  const lines = [...world.querySelectorAll('path.mline')].map(p => ({
    ref: p.getAttribute('data-line'), sel: p.classList.contains('msel'),
    op: parseFloat(p.getAttribute('stroke-opacity')), w: parseFloat(p.getAttribute('stroke-width')),
    color: p.getAttribute('stroke'), d: (p.getAttribute('d') || '').length
  }));
  const pop = document.getElementById('mStopPop');
  return {
    live: document.documentElement.classList.contains('map-live'),
    mtab: [...document.querySelectorAll('.mtab')].map(b => [b.textContent.trim(), b.getAttribute('aria-selected')]),
    topHidden: document.getElementById('mvRouteTop').hidden,
    metroHidden: document.getElementById('mvMetroTop').hidden,
    sideHidden: document.getElementById('mvSide').hidden,
    cities: [...document.querySelectorAll('#mcCities .chip')].map(b => [b.textContent.trim(), b.getAttribute('aria-pressed')]),
    chips: [...document.querySelectorAll('.mlchip')].map(b => [b.getAttribute('data-mline'),
              b.getAttribute('aria-checked'), b.getAttribute('aria-label')]),
    count: (document.getElementById('mcCount') || {}).textContent || '',
    note: (document.getElementById('mcNote') || {}).textContent || '',
    lines, stops: world.querySelectorAll('circle.mst').length,
    labels: [...world.querySelectorAll('text.mlabel')].map(t => t.textContent),
    pins: document.querySelectorAll('#mpStage .pin').length,
    routes: world.querySelectorAll('polyline').length,
    pop: pop ? { hidden: pop.hidden, text: pop.textContent, lines: pop.querySelectorAll('.mspop-l').length } : null,
    popRect: pop && !pop.hidden ? rect(pop) : null,
    stageRect: stage ? rect(stage) : null,
    barRect: (() => { const b = document.querySelector('#mvMetroTop .mlinebar'); return b ? rect(b) : null; })(),
    chipsRect: (() => { const b = document.getElementById('mcLines'); return b ? rect(b) : null; })(),
    tabRect: (() => { const b = document.querySelector('.mtabs'); return b ? rect(b) : null; })(),
    overflow: document.documentElement.scrollWidth - innerWidth
  };
}
"""


def probe(page):
    return page.evaluate(PROBE)


def intersect(a, b):
    if not a or not b:
        return 0.0
    w = min(a["x"] + a["w"], b["x"] + b["w"]) - max(a["x"], b["x"])
    h = min(a["y"] + a["h"], b["y"] + b["h"]) - max(a["y"], b["y"])
    return max(0.0, w) * max(0.0, h)


def line_of(p, ref):
    for ln in p["lines"]:
        if ln["ref"] == ref:
            return ln
    return None


def run_page(browser, libs, lang, country, path, wide):
    d = load_data(country)
    keys = list(d["cities"].keys())
    tag = f"{lang}/{country}{'/390' if wide[0] < 900 else ''}"
    ctx = browser.new_context(viewport={"width": wide[0], "height": wide[1]}, locale="ko-KR" if lang == "ko" else "en-US")
    serve_routes(ctx, libs, tiles=True)
    page = ctx.new_page()
    errs = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    page.goto(BASE + path + "?t=5", wait_until="load")
    page.wait_for_selector(".mtab", timeout=25000)
    page.wait_for_function("() => document.documentElement.classList.contains('map-live')", timeout=25000)
    page.wait_for_timeout(600)

    p0 = probe(page)
    check(len(p0["mtab"]) == 2, f"[{tag}] 서브 탭 {len(p0['mtab'])}개")
    want_route = "동선 지도" if lang == "ko" else "Route map"
    want_metro = "지하철 노선도" if lang == "ko" else "Subway map"
    if p0["mtab"]:
        check(want_route in p0["mtab"][0][0], f"[{tag}] 첫 탭 {p0['mtab'][0][0]!r}")
        check(want_metro in p0["mtab"][1][0], f"[{tag}] 둘째 탭 {p0['mtab'][1][0]!r}")
        check(p0["mtab"][0][1] == "true", f"[{tag}] 처음 보기가 동선 지도가 아니다 {p0['mtab']}")
    check(p0["pins"] > 0, f"[{tag}] 동선 지도 핀이 없다")
    check(p0["metroHidden"], f"[{tag}] 지하철 노선도가 처음부터 열려 있다")

    # ② 지하철 탭으로 (한 단계 확대해 역·역명이 함께 나오는 상태에서 본다)
    page.click('[data-mview="metro"]')
    page.wait_for_timeout(900)
    for _ in range(2 if wide[0] >= 900 else 3):
        page.click("#mpIn"); page.wait_for_timeout(400)
    page.wait_for_timeout(500)
    p1 = probe(page)
    check(not p1["metroHidden"], f"[{tag}] 지하철 탭을 눌러도 열리지 않는다")
    check(p1["topHidden"], f"[{tag}] 동선 지도 위쪽 칩이 그대로 보인다")
    check(p1["sideHidden"], f"[{tag}] 동선 지도 옆 목록이 그대로 보인다")
    check(p1["mtab"][1][1] == "true", f"[{tag}] 탭 표시가 안 바뀐다")
    check(p1["pins"] == 0, f"[{tag}] 지하철 화면에 장소 핀이 남아 있다")
    check(len(p1["lines"]) == len(d["cities"][keys[0]]["lines"]),
          f"[{tag}] 노선 선 {len(p1['lines'])}개 / 데이터 {len(d['cities'][keys[0]]['lines'])}개")
    check(all(ln["sel"] and ln["op"] == 1 for ln in p1["lines"]), f"[{tag}] 처음에 모든 노선이 진하지 않다")
    check(all(ln["color"].startswith("#") for ln in p1["lines"]), f"[{tag}] 노선 색이 비었다")
    check(p1["stops"] > 0, f"[{tag}] 역 표시가 없다")
    check(len(p1["cities"]) == len(keys), f"[{tag}] 지역 버튼 {len(p1['cities'])}개 / 도시 {len(keys)}개")
    check(p1["cities"][0][1] == "true", f"[{tag}] 첫 지역이 선택돼 있지 않다")
    check(len(p1["chips"]) == len(d["cities"][keys[0]]["lines"]), f"[{tag}] 호선 체크박스 수 {len(p1['chips'])}")
    check(all(c[1] == "true" for c in p1["chips"]), f"[{tag}] 호선이 처음부터 체크돼 있지 않다")
    check(int(re.sub(r"\D", "", p1["count"]) or 0) > 0, f"[{tag}] 노선·역 수 표시 {p1['count']!r}")
    if country == "cn":
        check("옌타이" in p1["note"] or "Yantai" in p1["note"], f"[{tag}] 지하철 없는 지역 안내 {p1['note']!r}")

    # ⑦ 겹침·넘침
    check(p1["overflow"] == 0, f"[{tag}] 가로 넘침 {p1['overflow']}px")
    for name, r in (("탭", p1["tabRect"]), ("노선 버튼줄", p1["barRect"]), ("호선 체크", p1["chipsRect"])):
        if r and p1["stageRect"]:
            check(intersect(r, p1["stageRect"]) == 0, f"[{tag}] {name}이 지도와 겹친다")

    # ④ 체크 해제 → 흐리게
    first = p1["chips"][0][0]
    page.click(f'.mlchip[data-mline="{first}"]')
    page.wait_for_timeout(500)
    p2 = probe(page)
    ln = line_of(p2, first)
    check(ln is not None and not ln["sel"], f"[{tag}] {first} 해제가 안 된다")
    if ln:
        check(ln["op"] <= 0.25, f"[{tag}] 해제한 노선 불투명도 {ln['op']}")
        check(ln["w"] <= 2.0, f"[{tag}] 해제한 노선 굵기 {ln['w']}")
    bold = [l for l in p2["lines"] if l["sel"]]
    check(len(bold) == len(p1["lines"]) - 1, f"[{tag}] 남은 진한 노선 {len(bold)}")
    check(all(l["op"] == 1 and l["w"] >= 4.4 for l in bold), f"[{tag}] 진한 노선 굵기/불투명도 {[(l['op'], l['w']) for l in bold][:3]}")
    # 화면에 보이는 역은 그 노선만의 역이 아닐 수 있으니 늘지 않는 것만 본다
    check(p2["stops"] <= p1["stops"], f"[{tag}] 해제했는데 역 표시가 늘었다 {p1['stops']}→{p2['stops']}")
    check(len([c for c in p2["chips"] if c[1] == "false"]) == 1, f"[{tag}] 체크 표시가 안 바뀐다")

    # 다시 체크 → 진하게
    page.click(f'.mlchip[data-mline="{first}"]')
    page.wait_for_timeout(500)
    p3 = probe(page)
    ln = line_of(p3, first)
    check(ln is not None and ln["sel"] and ln["op"] == 1 and ln["w"] >= 4.4, f"[{tag}] 다시 체크해도 진해지지 않는다 {ln}")
    check(p3["stops"] >= p2["stops"], f"[{tag}] 다시 체크한 역 수 {p3['stops']} / {p2['stops']}")

    # ⑤ 전체 해제 / 전체 선택
    page.click("#mcNone")
    page.wait_for_timeout(500)
    p4 = probe(page)
    check(all(l["op"] <= 0.25 for l in p4["lines"]), f"[{tag}] 전체 해제가 안 된다")
    check(p4["stops"] == 0 and len(p4["labels"]) == 0, f"[{tag}] 전체 해제에도 역·역명이 남는다")
    page.click("#mcAll")
    page.wait_for_timeout(500)
    p5 = probe(page)
    check(all(l["sel"] and l["op"] == 1 for l in p5["lines"]), f"[{tag}] 전체 선택이 안 된다")

    # ③ 지역 전환
    if len(keys) > 1:
        other = keys[1]
        page.click(f'[data-mcity="{other}"]')
        page.wait_for_timeout(900)
        p6 = probe(page)
        city = d["cities"][other]
        check(p6["cities"][1][1] == "true", f"[{tag}] {other} 지역 표시가 안 바뀐다")
        check(len(p6["lines"]) == len(city["lines"]), f"[{tag}] {other} 노선 선 {len(p6['lines'])} / {len(city['lines'])}")
        check(len(p6["chips"]) == len(city["lines"]), f"[{tag}] {other} 호선 체크 {len(p6['chips'])}")
        check(all(c[1] == "true" for c in p6["chips"]), f"[{tag}] {other} 호선이 모두 체크돼 있지 않다")
        check(p6["stops"] > 0, f"[{tag}] {other} 역 표시 없음")
        page.click(f'[data-mcity="{keys[0]}"]')
        page.wait_for_timeout(800)

    # ⑤ 역 클릭 → 팝업 (줌 버튼·출처 표시에 가리지 않은 역을 골라 실제로 누른다)
    pt = page.evaluate("""() => {
      for (const c of document.querySelectorAll('#mpWorld circle.mst')) {
        const r = c.getBoundingClientRect();
        const el = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
        if (el && el.classList && el.classList.contains('mst')) {
          return { x: r.left + r.width / 2, y: r.top + r.height / 2 };
        }
      }
      return null;
    }""")
    check(pt is not None, f"[{tag}] 누를 수 있는 역 표시를 찾지 못했다")
    if pt:
        page.mouse.click(pt["x"], pt["y"])
    page.wait_for_timeout(400)
    p7 = probe(page)
    check(p7["pop"] is not None and not p7["pop"]["hidden"], f"[{tag}] 역을 눌러도 팝업이 안 뜬다")
    if p7["pop"] and not p7["pop"]["hidden"]:
        check(p7["pop"]["lines"] >= 1, f"[{tag}] 팝업에 노선 표시가 없다")
        check(any(l["ref"] in p7["pop"]["text"] for l in p1["lines"]) or "호선" in p7["pop"]["text"]
              or "Line" in p7["pop"]["text"] or "계통" in p7["pop"]["text"] or "Route" in p7["pop"]["text"],
              f"[{tag}] 팝업에 노선 이름이 없다 {p7['pop']['text'][:60]!r}")
        if p7["popRect"] and p7["stageRect"]:
            st = p7["stageRect"]
            pr = p7["popRect"]
            inside = pr["x"] >= st["x"] - 2 and pr["y"] >= st["y"] - 2 and \
                pr["x"] + pr["w"] <= st["x"] + st["w"] + 2 and pr["y"] + pr["h"] <= st["y"] + st["h"] + 2
            check(inside, f"[{tag}] 팝업이 지도 밖으로 나간다 {pr} vs {st}")

    # ⑥ 동선 지도로 복귀
    page.click('[data-mview="route"]')
    page.wait_for_timeout(900)
    p8 = probe(page)
    check(p8["pins"] > 0, f"[{tag}] 동선 지도로 돌아와도 핀이 없다")
    check(p8["routes"] >= 0 and len(p8["lines"]) == 0, f"[{tag}] 지하철 선이 남아 있다")
    check(not p8["topHidden"] and p8["metroHidden"], f"[{tag}] 동선 지도 위쪽 칩이 안 돌아온다")

    page.click('[data-mview="metro"]')
    page.wait_for_timeout(700)
    SHOTS.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(SHOTS / f"metro-{lang}-{country}-{wide[0]}.png"))
    page.locator("#mpStage").screenshot(path=str(SHOTS / f"metro-{lang}-{country}-{wide[0]}-map.png"))
    check(not errs, f"[{tag}] 콘솔 에러 {errs[:3]}")
    ctx.close()


def run_miniapp(browser, mini_base, libs):
    """통합 미니앱 — 바깥 타일 없이 그려진 지도에서도 노선도가 뜨고 확대하면 역명이 나온다"""
    ctx = browser.new_context(viewport={"width": 390, "height": 900}, locale="ko-KR")
    page = ctx.new_page()
    errs = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    page.goto(mini_base + "/mini-apps/xian-hub/index.html?t=5&r=xian", wait_until="load")
    page.wait_for_selector(".mtab", timeout=25000)
    page.wait_for_timeout(800)
    page.click('[data-mview="metro"]')
    page.wait_for_timeout(900)
    p = probe(page)
    check(len(p["lines"]) == 12, f"[mini] 시안 노선 {len(p['lines'])}개")
    check(p["stops"] > 0, "[mini] 역 표시가 없다")
    check(p["overflow"] == 0, f"[mini] 가로 넘침 {p['overflow']}px")
    check(not p["live"], "[mini] 미니앱인데 실지도가 떠 있다")
    page.click("#mpIn"); page.wait_for_timeout(300)
    page.click("#mpIn"); page.wait_for_timeout(300)
    page.click("#mpIn"); page.wait_for_timeout(500)
    p2 = probe(page)
    check(len(p2["labels"]) > 0, f"[mini] 확대해도 역명이 나오지 않는다 (역 {p2['stops']}개)")
    check(p2["stops"] > p["stops"], f"[mini] 확대해도 역 표시가 늘지 않는다 {p['stops']}→{p2['stops']}")
    SHOTS.mkdir(parents=True, exist_ok=True)
    page.locator("#mpStage").screenshot(path=str(SHOTS / "metro-mini-390-map.png"))
    # 국가 전환 → 지역 목록이 일본으로 바뀐다
    page.click('.fn-country[data-country="jp"]')
    page.wait_for_timeout(1200)
    page.click('[data-mview="metro"]')       # 보기 기억은 나라별이라 일본 쪽은 동선 지도로 시작한다
    page.wait_for_timeout(900)
    p3 = probe(page)
    check(p3["cities"] and ("가고시마" in p3["cities"][0][0] or "Kagoshima" in p3["cities"][0][0]),
          f"[mini] 일본으로 바꿔도 지역이 그대로 {p3['cities']}")
    check(len(p3["lines"]) == 2, f"[mini] 일본 노선 {len(p3['lines'])}개")
    page.screenshot(path=str(SHOTS / "metro-mini-jp-390.png"))
    check(not errs, f"[mini] 콘솔 에러 {errs[:3]}")
    ctx.close()


BASE = f"http://127.0.0.1:{PORT}"


def main() -> int:
    data_checks()
    socketserver.TCPServer.allow_reuse_address = True
    serve = socketserver.ThreadingTCPServer(("127.0.0.1", PORT), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=serve.serve_forever, daemon=True).start()
    mini = socketserver.ThreadingTCPServer(("127.0.0.1", MINI_PORT), functools.partial(Quiet, directory=str(WORK)))
    threading.Thread(target=mini.serve_forever, daemon=True).start()
    mini_base = f"http://127.0.0.1:{MINI_PORT}"
    libs = leaflet_files()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            for lang, country, path in PAGES:
                run_page(browser, libs, lang, country, path, (1280, 1000))
                notes.append(f"[{lang}/{country}] 1280px 통과")
            run_page(browser, libs, "ko", "cn", "/apps/china/xian-shanghai/", (390, 844))
            run_page(browser, libs, "en", "jp", "/en/apps/japan/kagoshima/", (390, 844))
            notes.append("[390px] 중국·일본 허브 넘침 0 · 겹침 0")
            run_miniapp(browser, mini_base, libs)
            notes.append("[mini] 통합 미니앱 · 국가 전환 통과")
            browser.close()
    finally:
        serve.shutdown()
        mini.shutdown()

    for n in notes:
        print(" ·", n)
    if fails:
        print(f"\n!! {len(fails)} / {checks} 실패")
        for f in fails[:25]:
            print("  -", f)
        return 1
    print(f"\n==== 지하철 노선도 점검 통과 — {checks}개 확인 ====")
    return 0


if __name__ == "__main__":
    sys.exit(main())
