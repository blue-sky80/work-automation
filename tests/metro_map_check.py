#!/usr/bin/env python3
"""지하철 노선도 점검 — 동선 지도(TAB 05) 안의 🚇 지하철 노선도 탭.

동만 님이 요청한 기능의 회귀 검사다.
  "지하철 노선도도 동선지도에 별도탭으로 추가해줘 / 추가된 지역에 지하철 노선이 있으면
   지역별로 선택 할수 있도록 / 호선별로 체크박스를 만들어서 선택된 노선은 진하게
   선택안된노선은 흐리게"
  그리고 2026-12-12 고도화 요청:
   "체크된 호선 선로 위에 노선명·번호 배지를 / 역을 누르면 역 주변 지도 팝업 —
    역 마커, 반경 2km 허브 장소 핀과 거리 목록, 내 위치 파란 점까지"

확인하는 것
  ① 데이터: 도시별 노선·역·좌표·공식 색이 실제 범위 안에 있고, 역은 노선에 속한다
  ② 한·영 4개 허브와 통합 미니앱에 🗺️/🚇 서브 탭이 있고 서로 전환된다
  ③ 지역(시안·상하이·칭다오 / 가고시마)별 선택 → 그 도시의 호선 체크박스가 그려진다
  ④ 체크 해제 → 그 노선이 실제로 흐려지고(opacity 0.18·굵기 1.6) 역·역명이 빠진다
     체크 → 진해지고(opacity 1·굵기 4.4 이상) 다시 그려진다
  ⑤ 노선 배지: 체크된 노선마다 공식 색 캡슐에 노선 번호가 선로 위에 붙고,
     체크를 풀면 그 배지가 사라지며, 다시 체크하면 돌아온다 (역명과 겹치지 않는다)
  ⑥ 역 클릭 → 역 주변 지도 모달: 역명(한글 읽기+현지어·영어)과 정차 노선 배지,
     역 마커가 지도 한가운데, 반경 2km 허브 장소 핀이 등급 색으로, 목록은 거리순
  ⑦ 목록의 장소를 누르면 그 장소 상세가 위에 열리고, + 담기로 동선에 담긴다
  ⑧ 내 위치: 메인 지도에서 잡아 둔 파란 점이 모달에도 그대로 뜨고, 모달 안 버튼으로
     다시 잡으면 오차 안내와 함께 파란 점이 따라온다 (모달 지도 좌표와 함께 움직인다)
  ⑨ 확대·드래그해도 역 마커·장소 핀·파란 점이 같은 좌표계로 함께 움직인다
  ⑩ 지도 탭으로 돌아오면 기존 동선 지도(핀·동선)가 그대로 살아 있다
  ⑪ 390px 가로 넘침 0px, 서브 탭·호선 체크가 지도와 겹치지 않는다, 콘솔 에러 0건
  ⑫ 스크린샷을 남긴다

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
SHOTS = Path("/workspace/handoffs/🗺️-지하철-노선명-표시-및-역-주변-지도-팝업-구현/shots")
PORT = 8873
MINI_PORT = 8874
CDN = "https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/"
CACHE = Path("/workspace/.cache/leaflet-1.9.4")
PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360000002000001e221bc330000000049454e44ae426082"
)
NEAR_R = 2000          # 역 주변 반경(m) — hub.js 의 MS_R 과 같아야 한다 (2026-12-15: 1.5km → 2km)
NEAR_MAX = 12          # 목록에 올리는 최대 곳 — hub.js 의 MS_MAX 와 같아야 한다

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


def load_places(lang, country):
    path = ROOT / "assets" / "hub" / "data" / f"{lang}-{country}.json"
    return json.loads(path.read_text(encoding="utf-8"))


def hv_m(a, b):
    """두 좌표 사이 거리(m) — hub.js 의 haversine 과 같은 식"""
    R = 6371000
    dlat = math.radians(b[0] - a[0])
    dlon = math.radians(b[1] - a[1])
    la1, la2 = math.radians(a[0]), math.radians(b[0])
    h = math.sin(dlat / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin(dlon / 2) ** 2
    return 2 * R * math.asin(math.sqrt(h))


def nearby_of(places, ll, city_key, radius=NEAR_R, limit=NEAR_MAX):
    """역에서 반경 안에 있는 허브 장소를 가까운 순으로 — 페이지가 그리는 목록과 같다"""
    out = []
    for p in places["places"]:
        if p.get("city") != city_key or not p.get("lat"):
            continue
        d = hv_m(ll, [p["lat"], p["lon"]])
        if d <= radius:
            out.append((d, p["name"]))
    out.sort(key=lambda t: t[0])
    return out[:limit]


def best_stop(metro, places, city_key):
    """허브 장소가 가장 많은 역 — 역 주변 지도에 핀이 여러 개 찍히는 곳"""
    best = (-1, 0, None)
    for i, st in enumerate(metro["cities"][city_key]["stops"]):
        n = len(nearby_of(places, st["ll"], city_key))
        if n > best[0]:
            best = (n, i, st)
    return best[1], best[2], best[0]


def badge_label(ln, lang):
    """페이지가 배지에 쓰는 글자 — 한글은 '1호선'→'1', 영문은 'Line 1'→'L1'"""
    nm = (ln["nm"].get("en") or ln["nm"].get("ko")) if lang == "en" else (ln["nm"].get("ko") or ln["nm"].get("en"))
    num = (re.search(r"(\d+)", nm or "") or [None, str(ln["r"])])[1]
    if lang == "en":
        return ("R" if re.search(r"(route|계통|gou|system)", nm or "", re.I) else "L") + num
    return num if "호선" in (nm or "") else nm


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


def serve_routes(ctx):
    def handler(route):
        url = route.request.url
        if "leaflet.js" in url:
            route.fulfill(path=str(LIBS["leaflet.js"]), content_type="application/javascript",
                          headers={"access-control-allow-origin": "*"})
        elif "leaflet.css" in url:
            route.fulfill(path=str(LIBS["leaflet.css"]), content_type="text/css",
                          headers={"access-control-allow-origin": "*"})
        elif "tile.openstreetmap.org" in url:
            route.fulfill(body=PNG, content_type="image/png",
                          headers={"access-control-allow-origin": "*"})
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
  const badges = [...world.querySelectorAll('g.mbadge')].map(g => {
    const r = g.querySelector('rect'), t = g.querySelector('text');
    return { ref: g.getAttribute('data-line'), text: (t.textContent || '').trim(),
             fill: r.getAttribute('fill'),
             box: { x: +r.getAttribute('x'), y: +r.getAttribute('y'),
                    w: +r.getAttribute('width'), h: +r.getAttribute('height') } };
  });
  const dlg = document.getElementById('mStopDlg');
  const msMap = document.getElementById('msMap');
  const pin = b => ({ id: b.getAttribute('data-open'), left: parseFloat(b.style.left),
                      top: parseFloat(b.style.top), title: b.getAttribute('title') || '',
                      label: !!b.querySelector('span') });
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
    lines, stops: world.querySelectorAll('circle.mst').length, badges,
    labels: [...world.querySelectorAll('text.mlabel')].map(t => t.textContent),
    pins: document.querySelectorAll('#mpStage .pin').length,
    routes: world.querySelectorAll('polyline').length,
    stageRect: stage ? rect(stage) : null,
    barRect: (() => { const b = document.querySelector('#mvMetroTop .mlinebar'); return b ? rect(b) : null; })(),
    chipsRect: (() => { const b = document.getElementById('mcLines'); return b ? rect(b) : null; })(),
    tabRect: (() => { const b = document.querySelector('.mtabs'); return b ? rect(b) : null; })(),
    overflow: document.documentElement.scrollWidth - innerWidth,
    modal: dlg && dlg.open ? {
      k: document.getElementById('msK').innerText,
      h: document.getElementById('msH').innerText,
      lines: document.querySelectorAll('#msK .msline').length,
      transfer: !!document.querySelector('#msK .ms-tr'),
      map: msMap ? rect(msMap) : null,
      live: !!(msMap && msMap.classList.contains('ms-live')),
      st: (() => { const s = document.querySelector('#msPins .ms-st');
                   return s ? { text: s.innerText, left: parseFloat(s.style.left),
                                top: parseFloat(s.style.top) } : null; })(),
      pins: [...document.querySelectorAll('#msPins .ms-pin')].map(pin),
      labelled: document.querySelectorAll('#msPins .ms-pin span').length,
      rows: [...document.querySelectorAll('#msNear .msrow')].map(r => ({
        id: r.querySelector('[data-msadd]').getAttribute('data-msadd'),
        name: r.querySelector('b').innerText, sub: r.querySelector('small').innerText,
        pressed: r.querySelector('[data-msadd]').getAttribute('aria-pressed'),
        btn: r.querySelector('[data-msadd]').innerText })),
      empty: !!document.getElementById('msNearEmpty'),
      emptyText: (document.getElementById('msNearEmpty') || {}).innerText || '',
      me: (() => { const d = document.getElementById('msMeDot');
                   return d ? { left: parseFloat(d.style.left), top: parseFloat(d.style.top) } : null; })(),
      msg: document.getElementById('msMeMsg').innerText,
      meDotFor: document.querySelectorAll('#msPins .ms-pin').length,
      box: rect(dlg),
      bodyOverflow: document.documentElement.scrollWidth - innerWidth
    } : null
  };
}
"""


def probe(page):
    return page.evaluate(PROBE)


def tap_station(page, idx, tries=25):
    """역 표시를 진짜 마우스로 누른다 — 화면 좌표로 눌러야 실제 사용자와 같다.

    합성 click 을 dispatch 하면 좌표·겹침·포인터 캡처를 모두 건너뛰게 되어,
    동만 님이 겪은 “역을 눌러도 안 열린다”를 잡지 못한다. 그래서 역 중심의 화면
    좌표를 구해 page.mouse.click 으로 누르고, 그 자리에서 가장 위에 있는 요소가
    그 역의 클릭 영역인지까지 확인한 뒤 팝업이 열렸는지 본다.
    """
    for _ in range(tries):
        page.evaluate(
            """(i) => { const c = document.querySelector('#mpWorld circle.mst[data-st="' + i + '"]');
                        if (c && c.scrollIntoView) c.scrollIntoView({ block: 'center', inline: 'center' }); }""",
            idx,
        )
        page.wait_for_timeout(120)
        pt = page.evaluate(
            """(i) => {
                const c = document.querySelector('#mpWorld circle.mst[data-st="' + i + '"]');
                const st = document.querySelector('#mpStage');
                if (!c || !st) return null;
                const r = c.getBoundingClientRect(), s = st.getBoundingClientRect();
                if (!r.width || r.x < s.x || r.y < s.y || r.right > s.right || r.bottom > s.bottom) return null;
                const x = r.x + r.width / 2, y = r.y + r.height / 2;
                const top = document.elementFromPoint(x, y);
                if (!top || top.getAttribute('data-st') !== String(i)) return null;
                return { x: x, y: y, tag: top.tagName + '.' + (top.getAttribute('class') || '') };
            }""",
            idx,
        )
        if pt:
            page.mouse.click(pt["x"], pt["y"])
            page.wait_for_timeout(300)
            if page.evaluate("() => !!document.getElementById('mStopDlg').open"):
                return True
        page.wait_for_timeout(200)
    return False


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


def modal_checks(tag, p, metro, places, key, st_i, st, expect_near, expect_lines):
    """⑥⑦⑧⑨ 역 주변 지도 모달 — 좌표·목록·연결·내 위치·동기화"""
    m = p.get("modal")
    check(m is not None, f"[{tag}] 역을 눌러도 역 주변 지도가 열리지 않는다")
    if not m:
        return
    big = (st["e"] or st["n"]) if tag.startswith("en/") else (st["k"] or st["n"])
    check(big in m["h"], f"[{tag}] 모달 제목에 역명 {big!r} 이 없다 {m['h'][:60]!r}")
    check(st["n"] in m["h"], f"[{tag}] 모달에 현지어 역명 {st['n']!r} 이 없다 {m['h'][:60]!r}")
    check(m["lines"] == len(st["l"]), f"[{tag}] 모달 노선 배지 {m['lines']}개 / 정차 노선 {len(st['l'])}개")
    check(m["transfer"] == (len(st["l"]) > 1), f"[{tag}] 환승 표시 {m['transfer']} / 노선 {len(st['l'])}개")
    for ln in expect_lines:
        nm = (ln["nm"].get("en") if tag.startswith("en/") else ln["nm"].get("ko")) or ""
        check(nm in m["k"] or str(ln["r"]) in m["k"], f"[{tag}] 모달 노선 표시에 {nm!r} 가 없다 {m['k'][:80]!r}")
    # 지도 상자와 역 마커
    check(m["map"] and m["map"]["w"] > 200 and m["map"]["h"] > 150,
          f"[{tag}] 역 주변 지도 크기 {m['map']}")
    if m["map"]:
        w, h = m["map"]["w"], m["map"]["h"]
        check(1.15 <= w / h <= 2.0, f"[{tag}] 역 주변 지도 비율 {w:.0f}×{h:.0f}")
        check(m["st"] is not None, f"[{tag}] 역 마커가 없다")
        if m["st"]:
            check(big in m["st"]["text"], f"[{tag}] 역 마커 이름 {m['st']['text']!r}")
            check(abs(m["st"]["left"] - w / 2) <= 4 and abs(m["st"]["top"] - h / 2) <= 4,
                  f"[{tag}] 역 마커가 한가운데가 아니다 ({m['st']['left']:.0f},{m['st']['top']:.0f}) / ({w / 2:.0f},{h / 2:.0f})")
    # 반경 안 장소 핀과 거리순 목록
    check(len(m["pins"]) == len(expect_near),
          f"[{tag}] 지도 장소 핀 {len(m['pins'])}개 / 반경 {NEAR_R}m 안 {len(expect_near)}곳")
    check(len(m["rows"]) == len(expect_near),
          f"[{tag}] 목록 {len(m['rows'])}곳 / 반경 {NEAR_R}m 안 {len(expect_near)}곳")
    check(m["empty"] == (len(expect_near) == 0), f"[{tag}] 반경 안 장소 없음 안내 {m['empty']}")
    for i, (d_m, name) in enumerate(expect_near):
        if i >= len(m["rows"]):
            break
        row = m["rows"][i]
        check(row["name"] == name, f"[{tag}] 목록 {i + 1}번째 {row['name']!r} / 기대 {name!r}")
        check(re.search(r"\d", row["sub"]) is not None, f"[{tag}] {name} 거리 표시가 없다 {row['sub']!r}")
        want = (f"{round(d_m)} m" if d_m < 950 else f"{d_m / 1000:.1f} km")
        check(want in row["sub"], f"[{tag}] {name} 거리 {row['sub']!r} / 기대 {want!r}")
    if expect_near:
        check(len(m["pins"]) and all(pin["title"] for pin in m["pins"]), f"[{tag}] 장소 핀에 이름이 없다")
        # 이름은 겹치지 않는 자리에만 붙는다: 좁은 지도(폰)에서는 핀이 늘어난 만큼
        # (2026-12-15 반경 2km) 이름이 덜 붙고, 나머지는 핀 title 과 아래 목록이 맡는다
        need = max(3, (len(expect_near) + 1) // 2)
        if (m["map"] or {}).get("w", 999) < 420:
            need = min(need, 4)
        check(m["labelled"] >= need,
              f"[{tag}] 지도에 붙은 장소명 {m['labelled']}개 / 핀 {len(m['pins'])}개")
        dists = [pin for pin in m["pins"]]
        check(len({(round(pin["left"]), round(pin["top"])) for pin in dists}) >= min(3, len(dists)),
              f"[{tag}] 장소 핀이 모두 같은 자리 {dists[:3]}")


def zoom_sync(tag, before, after, factor):
    """⑨ 확대·드래그 — 역 마커는 한가운데, 장소 핀은 같은 비율로 함께 움직인다"""
    b, a = before["modal"], after["modal"]
    if not b or not a or not b["map"] or not a["map"]:
        return
    w, h = b["map"]["w"], b["map"]["h"]
    cx, cy = w / 2, h / 2
    if b["st"] and a["st"]:
        check(abs(a["st"]["left"] - cx) <= 5 and abs(a["st"]["top"] - cy) <= 5,
              f"[{tag}] 확대 뒤 역 마커가 한가운데가 아니다 ({a['st']['left']:.0f},{a['st']['top']:.0f})")
    pairs = []
    for pin_b in b["pins"]:
        for pin_a in a["pins"]:
            if pin_a["id"] == pin_b["id"]:
                pairs.append((pin_b, pin_a))
                break
    ratios = []
    for pin_b, pin_a in pairs:
        r1 = math.hypot(pin_b["left"] - cx, pin_b["top"] - cy)
        r2 = math.hypot(pin_a["left"] - cx, pin_a["top"] - cy)
        if r1 > 14:
            ratios.append(r2 / r1)
    check(bool(ratios), f"[{tag}] 확대 전후 비교할 장소 핀이 없다")
    for r in ratios:
        check(abs(r - factor) <= factor * 0.12 + 0.06,
              f"[{tag}] 확대 때 장소 핀이 따로 움직인다 (비율 {r:.2f} / 기대 {factor:.2f})")


def run_page(browser, lang, country, path, wide):
    d = load_data(country)
    keys = list(d["cities"].keys())
    key0 = keys[0]
    places = load_places(lang, country)
    st_i, st, n_near = best_stop(d, places, key0)
    expect_near = nearby_of(places, st["ll"], key0)
    expect_lines = [d["cities"][key0]["lines"][i] for i in st["l"]]
    tag = f"{lang}/{country}{'/390' if wide[0] < 900 else ''}"
    ctx = browser.new_context(
        viewport={"width": wide[0], "height": wide[1]},
        locale="ko-KR" if lang == "ko" else "en-US",
        geolocation={"latitude": st["ll"][0] + 0.0020, "longitude": st["ll"][1] + 0.0020, "accuracy": 28},
        permissions=["geolocation"],
    )
    serve_routes(ctx)
    page = ctx.new_page()
    errs = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    page.goto(BASE + path + "?t=6&v=2", wait_until="load")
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
    # 지역 버튼은 상단 여행지 선택을 따라간다 — 처음에는 한 곳만 켜져 있으니 한 곳만,
    # 상단에서 전체를 켜면 지하철이 있는 지역이 모두 나온다
    p_sel = probe(page)
    if country == "cn":
        check(1 <= len(p_sel["cities"]) < len(keys),
              f"[{tag}] 한 지역만 고른 상태의 지역 버튼 {len(p_sel['cities'])}개 / 도시 {len(keys)}개")
        page.click('#rgSwitch button[data-city="*"]')
        page.wait_for_timeout(700)
    # ⑤ 노선 배지 — 도시 전체가 보이는 처음 화면에서 체크된 노선마다 붙어 있다
    city0 = d["cities"][key0]
    sel0 = [ln["r"] for ln in city0["lines"]]
    pcity = probe(page)
    bcity = {b["ref"]: b for b in pcity["badges"]}
    check(len(bcity) >= len(sel0) - 1,
          f"[{tag}] 도시 전체 보기에서 노선 배지 {len(bcity)}개 / 체크된 노선 {len(sel0)}개")
    check(set(bcity).issubset(set(sel0)), f"[{tag}] 체크 안 된 노선의 배지가 있다 {set(bcity) - set(sel0)}")
    for ref, b in bcity.items():
        ln = next(x for x in city0["lines"] if x["r"] == ref)
        check(b["fill"].upper() == ln["c"].upper(), f"[{tag}] {ref} 배지 색 {b['fill']} / 노선 색 {ln['c']}")
        check(b["text"] == badge_label(ln, lang), f"[{tag}] {ref} 배지 글자 {b['text']!r} / 기대 {badge_label(ln, lang)!r}")
        check(b["box"]["w"] > 3 and b["box"]["h"] > 3, f"[{tag}] {ref} 배지 크기 {b['box']}")
    if pcity["stageRect"]:
        st_r = pcity["stageRect"]
        for ref, b in bcity.items():
            if b["box"]["x"] < -2 or b["box"]["y"] < -2:
                check(False, f"[{tag}] {ref} 배지가 지도 밖 {b['box']}")
                break
        for ref, b in bcity.items():
            for other, o in bcity.items():
                if other <= ref:
                    continue
                w = min(b["box"]["x"] + b["box"]["w"], o["box"]["x"] + o["box"]["w"]) - max(b["box"]["x"], o["box"]["x"])
                h = min(b["box"]["y"] + b["box"]["h"], o["box"]["y"] + o["box"]["h"]) - max(b["box"]["y"], o["box"]["y"])
                if w > 1 and h > 1:
                    check(False, f"[{tag}] 배지 {ref} 와 {other} 가 겹친다")
                    break
            else:
                continue
            break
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

    # ⑦(겹침·넘침)
    check(p1["overflow"] == 0, f"[{tag}] 가로 넘침 {p1['overflow']}px")
    for name, r in (("탭", p1["tabRect"]), ("노선 버튼줄", p1["barRect"]), ("호선 체크", p1["chipsRect"])):
        if r and p1["stageRect"]:
            check(intersect(r, p1["stageRect"]) == 0, f"[{tag}] {name}이 지도와 겹친다")

    # ⑤ 노선 배지 — 확대해도 보이는 노선에는 그대로, 체크를 풀면 사라진다
    bmap = {b["ref"]: b for b in p1["badges"]}
    check(len(bmap) >= 2, f"[{tag}] 확대한 화면에 노선 배지가 {len(bmap)}개뿐이다")
    check(set(bmap).issubset(set(sel0)), f"[{tag}] 체크 안 된 노선의 배지가 있다 {set(bmap) - set(sel0)}")
    for ref, b in bmap.items():
        ln = next(x for x in city0["lines"] if x["r"] == ref)
        check(b["fill"].upper() == ln["c"].upper(), f"[{tag}] {ref} 배지 색 {b['fill']} / 노선 색 {ln['c']}")
        check(b["text"] == badge_label(ln, lang), f"[{tag}] {ref} 배지 글자 {b['text']!r} / 기대 {badge_label(ln, lang)!r}")
        check(0 <= b["box"]["x"] and 0 <= b["box"]["y"], f"[{tag}] {ref} 배지가 지도 밖 {b['box']}")
    if bmap:
        ref = next(iter(bmap))
        page.click(f'.mlchip[data-mline="{ref}"]')
        page.wait_for_timeout(500)
        p_off = probe(page)
        off = {b["ref"] for b in p_off["badges"]}
        check(ref not in off, f"[{tag}] 체크를 푼 {ref} 의 배지가 남아 있다")
        check(len(off) == len(bmap) - 1, f"[{tag}] 배지 {len(off)}개 / 기대 {len(bmap) - 1}개")
        page.click(f'.mlchip[data-mline="{ref}"]')
        page.wait_for_timeout(500)
        on = {b["ref"] for b in probe(page)["badges"]}
        check(ref in on, f"[{tag}] 다시 체크해도 {ref} 배지가 돌아오지 않는다")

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
    check(first not in {b["ref"] for b in p2["badges"]}, f"[{tag}] 해제한 {first} 배지가 그대로다")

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
    check(len(p4["badges"]) == 0, f"[{tag}] 전체 해제에도 노선 배지가 남는다 {[b['ref'] for b in p4['badges']]}")
    page.click("#mcAll")
    page.wait_for_timeout(500)
    p5 = probe(page)
    check(all(l["sel"] and l["op"] == 1 for l in p5["lines"]), f"[{tag}] 전체 선택이 안 된다")
    check(len(p5["badges"]) >= len(bmap), f"[{tag}] 전체 선택 뒤 배지 {len(p5['badges'])}개 / 기대 {len(bmap)}개 이상")

    # ③ 지역 전환 — 상단 여행지를 전체로 켠 뒤 선택 가능한 지역만 나오는지 함께 확인
    if len(keys) > 1:
        if country == "cn":
            page.click('#rgSwitch button[data-city="*"]')
            page.wait_for_timeout(500)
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
        check(len(p6["badges"]) >= len(city["lines"]) - 1,
              f"[{tag}] {other} 노선 배지 {len(p6['badges'])}개 / 노선 {len(city['lines'])}개")
        if country == "cn":
            for ck in ("xian", "sh", "qd"):
                page.click(f'#rgSwitch button[data-city="{ck}"]')
            page.wait_for_timeout(500)
            py = probe(page)
            check(len(py["cities"]) == 0 and len(py["lines"]) == 0 and py["stops"] == 0,
                  f"[{tag}] 옌타이만 선택했는데 지하철이 남았다 {py['cities']} {len(py['lines'])}")
            page.click('#rgSwitch button[data-city="xian"]')
            page.click('#rgSwitch button[data-city="yt"]')
            page.wait_for_timeout(500)
        page.click(f'[data-mcity="{keys[0]}"]')
        page.wait_for_timeout(800)

    # ⑧ 메인 지도에서 내 위치 먼저 (모달이 그 점을 물려받는지 보려고)
    page.click("#mcMe")
    page.wait_for_timeout(1400)
    check(bool(probe(page)["modal"] is None), f"[{tag}] 내 위치를 잡자 모달이 열렸다")

    # ⑥ 역 클릭 → 역 주변 지도 모달 (역이 화면에 그려져 있으면 실제로 누른다)
    have = page.evaluate("() => [...document.querySelectorAll('#mpWorld circle.mst')].map(c => +c.getAttribute('data-st'))")
    pick = st_i if st_i in have else (have[0] if have else None)
    check(pick is not None, f"[{tag}] 누를 수 있는 역 표시를 찾지 못했다")
    if pick is None:
        ctx.close()
        return
    if pick != st_i:
        st_i, st = pick, d["cities"][key0]["stops"][pick]
        expect_near = nearby_of(places, st["ll"], key0)
        expect_lines = [d["cities"][key0]["lines"][i] for i in st["l"]]
    check(tap_station(page, st_i), f"[{tag}] 역 표시를 누르지 못했다 ({st_i})")
    page.wait_for_timeout(1400)
    p7 = probe(page)
    modal_checks(tag, p7, d, places, key0, st_i, st, expect_near, expect_lines)
    m7 = p7["modal"]
    check(m7 is not None and m7["box"]["w"] <= wide[0], f"[{tag}] 모달이 화면보다 넓다 {m7 and m7['box']}")
    if m7:
        check(m7["box"]["x"] >= -1 and m7["box"]["x"] + m7["box"]["w"] <= wide[0] + 1,
              f"[{tag}] 모달이 화면 밖으로 나간다 {m7['box']}")
        check(m7["live"], f"[{tag}] 타일이 떴는데 역 카드가 그려진 지도다")
        # ⑧ 메인 지도에서 잡아 둔 내 위치가 모달에도 그대로
        check(m7["me"] is not None, f"[{tag}] 메인 지도에서 잡은 내 위치가 모달에 없다")
        if m7["me"] and m7["map"]:
            inside = -2 <= m7["me"]["left"] <= m7["map"]["w"] + 2 and -2 <= m7["me"]["top"] <= m7["map"]["h"] + 2
            check(inside, f"[{tag}] 모달의 내 위치 점이 지도 밖 ({m7['me']})")

    if m7:
        # ⑦ 장소 핀 → 장소 상세가 위에 열리고, 역 카드는 뒤에 남는다
        if m7["pins"]:
            pid = m7["pins"][0]["id"]
            page.locator(f'#msPins .ms-pin[data-open="{pid}"]').dispatch_event("click")
            page.wait_for_timeout(700)
            opened = page.evaluate("() => { const d = document.getElementById('placeDlg'); return d && d.open ? d.querySelector('h3').innerText : null; }")
            want_pid_name = m7["pins"][0]["title"].split(" · ")[0]
            check(opened is not None and want_pid_name in opened, f"[{tag}] 장소 핀을 눌러도 상세가 안 열린다 {opened!r}")
            page.locator("#placeDlg .dlg-x").click()
            page.wait_for_timeout(400)
            check(page.evaluate("() => document.getElementById('mStopDlg').open"), f"[{tag}] 장소 상세를 닫자 역 카드도 닫혔다")
        # 목록 줄 → 상세
        if m7["rows"]:
            page.locator("#msNear .msrow-t").first.click()
            page.wait_for_timeout(700)
            opened = page.evaluate("() => { const d = document.getElementById('placeDlg'); return d && d.open ? d.querySelector('h3').innerText : null; }")
            check(opened is not None and m7["rows"][0]["name"] in opened, f"[{tag}] 목록을 눌러도 상세가 안 열린다 {opened!r}")
            page.locator("#placeDlg .dlg-x").click()
            page.wait_for_timeout(400)
            # + 담기
            before = page.locator("#msNear .msrow-a").first.get_attribute("aria-pressed")
            page.locator("#msNear .msrow-a").first.click()
            page.wait_for_timeout(500)
            after = page.locator("#msNear .msrow-a").first.get_attribute("aria-pressed")
            check(before == "false" and after == "true", f"[{tag}] + 담기가 동선에 담지 않는다 {before}→{after}")
            check("담" in page.locator("#msNear .msrow-a").first.inner_text() or "Add" in page.locator("#msNear .msrow-a").first.inner_text(),
                  f"[{tag}] 담은 뒤 버튼 글자 {page.locator('#msNear .msrow-a').first.inner_text()!r}")
            page.locator("#msNear .msrow-a").first.click()
            page.wait_for_timeout(400)

        # ⑨ 확대 — 역 마커는 한가운데, 장소 핀은 같은 비율로
        before_zoom = probe(page)
        page.click("#msIn")
        page.wait_for_timeout(1200)
        after_zoom = probe(page)
        factor = 2.0 if (m7["live"] and after_zoom["modal"] and after_zoom["modal"]["live"]) else 1.4
        zoom_sync(tag, before_zoom, after_zoom, factor)
        page.click("#msOut")
        page.wait_for_timeout(900)

        # ⑧ 모달 안 버튼으로 내 위치 다시 → 오차 안내 + 파란 점
        page.click("#msMeBtn")
        page.wait_for_timeout(1200)
        p8 = probe(page)
        m8 = p8["modal"]
        check(m8 is not None, f"[{tag}] 내 위치를 잡는 동안 모달이 닫혔다")
        if m8:
            check(m8["me"] is not None, f"[{tag}] 모달에서 내 위치를 잡아도 파란 점이 없다")
            check(re.search(r"\d", m8["msg"]) is not None, f"[{tag}] 내 위치 안내 문구 {m8['msg']!r}")

        # 닫기(×) — 그리고 다시 열면 새 역으로 바뀐다
        page.click("#msX")
        page.wait_for_timeout(400)
        check(page.evaluate("() => !document.getElementById('mStopDlg').open"), f"[{tag}] 닫기 버튼이 안 닫는다")

    # ⑥ 반경 안에 허브 장소가 하나도 없는 역 — 안내 문구가 뜨고 핀은 없다
    zeros = [i for i in have if len(nearby_of(places, d["cities"][key0]["stops"][i]["ll"], key0)) == 0]
    if not zeros:
        # 지도에 보이는 역에는 모두 주변 장소가 있다: 장소가 없는 역으로 지도를 옮겨 본다
        allzero = [i for i, x in enumerate(d["cities"][key0]["stops"])
                   if len(nearby_of(places, x["ll"], key0)) == 0 and len(x["l"]) > 1]
        if allzero:
            z0 = allzero[0]
            page.evaluate("(ll) => { if (window.MPT && window.MPT.map) window.MPT.map.setView(ll, 13); }",
                          d["cities"][key0]["stops"][z0]["ll"])
            page.wait_for_timeout(1200)
            now = page.evaluate("() => [...document.querySelectorAll('#mpWorld circle.mst')].map(c => +c.getAttribute('data-st'))")
            zeros = [z0] if z0 in now else []
    if zeros:
        z = zeros[0]
        if tap_station(page, z):
            page.wait_for_timeout(1300)
            pz = probe(page)
            mz = pz["modal"]
            check(mz is not None, f"[{tag}] 장소 없는 역을 눌러도 카드가 안 열린다")
            if mz:
                check(mz["empty"], f"[{tag}] 반경 안 장소가 없는데 안내가 없다")
                check(len(mz["pins"]) == 0, f"[{tag}] 반경 안 장소가 없는데 핀이 {len(mz['pins'])}개")
                check(bool(mz["emptyText"]), f"[{tag}] 장소 없음 안내 문구가 비었다")
                check(mz["rows"] == [], f"[{tag}] 장소 없음인데 목록이 {len(mz['rows'])}줄")
                if wide[0] >= 900 and lang == "ko" and country == "cn":
                    page.screenshot(path=str(SHOTS / "station-empty-ko-cn-1280.png"))
            page.click("#msX")
            page.wait_for_timeout(400)

    # ⑥ 동선 지도로 복귀
    page.click('[data-mview="route"]')
    page.wait_for_timeout(900)
    p9 = probe(page)
    check(p9["pins"] > 0, f"[{tag}] 동선 지도로 돌아와도 핀이 없다")
    check(p9["routes"] >= 0 and len(p9["lines"]) == 0, f"[{tag}] 지하철 선이 남아 있다")
    check(not p9["topHidden"] and p9["metroHidden"], f"[{tag}] 동선 지도 위쪽 칩이 안 돌아온다")

    page.click('[data-mview="metro"]')
    page.wait_for_timeout(700)
    SHOTS.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(SHOTS / f"metro-{lang}-{country}-{wide[0]}.png"))
    page.locator("#mpStage").screenshot(path=str(SHOTS / f"metro-{lang}-{country}-{wide[0]}-map.png"))
    # 역 카드 한 장
    if pick is not None and tap_station(page, st_i):
        try:
            page.wait_for_selector("#msMap", state="visible", timeout=8000)
            page.wait_for_timeout(1300)
            page.screenshot(path=str(SHOTS / f"station-{lang}-{country}-{wide[0]}.png"))
            page.locator("#msMap").screenshot(path=str(SHOTS / f"station-{lang}-{country}-{wide[0]}-map.png"))
        except Exception as e:                      # only the picture is missing, not the check
            notes.append(f"[{tag}] 역 카드 스크린샷 건너뜀 ({type(e).__name__})")
    check(not errs, f"[{tag}] 콘솔 에러 {errs[:3]}")
    ctx.close()


def run_miniapp(browser, mini_base):
    """통합 미니앱 — 바깥 타일 없이 그려진 지도에서도 노선도·역 주변 지도가 뜬다"""
    d = load_data("cn")
    places = load_places("ko", "cn")
    key0 = "xian"
    st_i, st, _ = best_stop(d, places, key0)
    expect_near = nearby_of(places, st["ll"], key0)
    ctx = browser.new_context(
        viewport={"width": 390, "height": 900}, locale="ko-KR",
        geolocation={"latitude": st["ll"][0] + 0.0020, "longitude": st["ll"][1] + 0.0020, "accuracy": 28},
        permissions=["geolocation"],
    )
    page = ctx.new_page()
    errs = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    page.goto(mini_base + "/mini-apps/global-hub/index.html?t=5&r=xian", wait_until="load")
    page.wait_for_selector(".mtab", timeout=25000)
    page.wait_for_timeout(800)
    page.click('[data-mview="metro"]')
    page.wait_for_timeout(900)
    p = probe(page)
    check(len(p["lines"]) == 12, f"[mini] 시안 노선 {len(p['lines'])}개")
    check(p["stops"] > 0, "[mini] 역 표시가 없다")
    check(p["overflow"] == 0, f"[mini] 가로 넘침 {p['overflow']}px")
    check(not p["live"], "[mini] 미니앱인데 실지도가 떠 있다")
    check(len(p["badges"]) >= 11, f"[mini] 노선 배지 {len(p['badges'])}개 / 노선 12개")
    page.click("#mpIn"); page.wait_for_timeout(300)
    page.click("#mpIn"); page.wait_for_timeout(300)
    page.click("#mpIn"); page.wait_for_timeout(500)
    p2 = probe(page)
    check(len(p2["labels"]) > 0, f"[mini] 확대해도 역명이 나오지 않는다 (역 {p2['stops']}개)")
    check(p2["stops"] > p["stops"], f"[mini] 확대해도 역 표시가 늘지 않는다 {p['stops']}→{p2['stops']}")
    check(len(p2["badges"]) >= 2, f"[mini] 확대 뒤 노선 배지 {len(p2['badges'])}개")
    SHOTS.mkdir(parents=True, exist_ok=True)
    page.locator("#mpStage").screenshot(path=str(SHOTS / "metro-mini-390-map.png"))

    # 내 위치를 메인 지도에서 먼저 (역 카드가 그 파란 점을 물려받는지)
    page.click("#mcMe")
    page.wait_for_timeout(1200)
    # 역 주변 지도 — 타일 없이 그려진 도면에서도 역·주변 장소·내 위치가 같은 좌표로
    have = page.evaluate("() => [...document.querySelectorAll('#mpWorld circle.mst')].map(c => +c.getAttribute('data-st'))")
    check(bool(have), "[mini] 역 표시를 찾지 못했다")
    if not have:
        ctx.close()
        return
    if st_i not in have:
        st_i = have[0]
        st = d["cities"][key0]["stops"][st_i]
        expect_near = nearby_of(places, st["ll"], key0)
    check(tap_station(page, st_i), f"[mini] 역 표시를 누르지 못했다 ({st_i})")
    page.wait_for_timeout(1200)
    p3 = probe(page)
    modal_checks("mini", p3, d, places, key0, st_i, st, expect_near,
                 [d["cities"][key0]["lines"][i] for i in st["l"]])
    m3 = p3["modal"]
    check(m3 is not None and not m3["live"], "[mini] 그려진 지도인데 실지도로 표시된다")
    check(m3 is not None and m3["map"] is not None and m3["map"]["w"] <= 390,
          f"[mini] 역 카드 지도가 화면보다 넓다 {m3 and m3['map']}")
    if m3:
        check(m3["me"] is not None, "[mini] 내 위치 점이 없다")
        page.locator("#msMap").screenshot(path=str(SHOTS / "station-mini-390-map.png"))
        page.screenshot(path=str(SHOTS / "station-mini-390.png"))
        # 그려진 지도에서는 확대가 1.4배 — 역 마커는 한가운데, 핀은 함께 움직인다
        before_zoom = probe(page)
        page.click("#msIn")
        page.wait_for_timeout(700)
        after_zoom = probe(page)
        zoom_sync("mini", before_zoom, after_zoom, 1.4)
        # 드래그 — 모든 핀이 같은 픽셀만큼 함께 움직인다
        box = after_zoom["modal"]["map"]
        cx, cy = box["x"] + box["w"] / 2, box["y"] + box["h"] / 2
        page.mouse.move(cx, cy)
        page.mouse.down()
        page.mouse.move(cx + 36, cy + 24, steps=6)
        page.mouse.up()
        page.wait_for_timeout(500)
        dragged = probe(page)
        moved = []
        for a in after_zoom["modal"]["pins"]:
            for b in dragged["modal"]["pins"]:
                if b["id"] == a["id"]:
                    moved.append((b["left"] - a["left"], b["top"] - a["top"]))
        check(bool(moved), "[mini] 드래그 전후 비교할 핀이 없다")
        check(all(abs(dx - 36) <= 3 and abs(dy - 24) <= 3 for dx, dy in moved),
              f"[mini] 드래그 때 핀이 따로 움직인다 {moved[:3]}")
        page.click("#msX")
        page.wait_for_timeout(400)

    # 국가 전환 → 지역 목록이 일본으로 바뀐다
    page.click('.fn-country[data-country="jp"]')
    page.wait_for_timeout(1200)
    page.click('[data-mview="metro"]')       # 보기 기억은 나라별이라 일본 쪽은 동선 지도로 시작한다
    page.wait_for_timeout(900)
    p4 = probe(page)
    check(p4["cities"] and ("가고시마" in p4["cities"][0][0] or "Kagoshima" in p4["cities"][0][0]),
          f"[mini] 일본으로 바꿔도 지역이 그대로 {p4['cities']}")
    check(len(p4["lines"]) == 2, f"[mini] 일본 노선 {len(p4['lines'])}개")
    check(len(p4["badges"]) == 2, f"[mini] 일본 노선 배지 {len(p4['badges'])}개")
    # 가고시마 천문관통 — 역 주변 장소가 그려진 지도에도
    jp = load_data("jp")
    jp_places = load_places("ko", "jp")
    kg = next(i for i, s in enumerate(jp["cities"]["kg"]["stops"]) if "天文館" in s["n"])
    check(tap_station(page, kg), f"[mini/jp] 천문관통 역을 누르지 못했다 ({kg})")
    page.wait_for_timeout(1200)
    p5 = probe(page)
    modal_checks("mini/jp", p5, jp, jp_places, "kg", kg, jp["cities"]["kg"]["stops"][kg],
                 nearby_of(jp_places, jp["cities"]["kg"]["stops"][kg]["ll"], "kg"),
                 [jp["cities"]["kg"]["lines"][i] for i in jp["cities"]["kg"]["stops"][kg]["l"]])
    page.screenshot(path=str(SHOTS / "station-mini-jp-390.png"))
    # 나라를 바꾸면 페이지 뼈대가 새로 그려진다: 그 뒤에도 바깥을 눌러 닫혀야 한다
    page.mouse.click(4, 4)
    page.wait_for_timeout(500)
    check(page.evaluate("() => !document.getElementById('mStopDlg').open"),
          "[mini/jp] 나라를 바꾼 뒤 역 카드가 바깥을 눌러도 닫히지 않는다")
    check(not errs, f"[mini] 콘솔 에러 {errs[:3]}")
    ctx.close()


BASE = f"http://127.0.0.1:{PORT}"
LIBS = {}


def main() -> int:
    global LIBS
    data_checks()
    LIBS = leaflet_files()
    socketserver.TCPServer.allow_reuse_address = True
    serve = socketserver.ThreadingTCPServer(("127.0.0.1", PORT), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=serve.serve_forever, daemon=True).start()
    mini = socketserver.ThreadingTCPServer(("127.0.0.1", MINI_PORT), functools.partial(Quiet, directory=str(WORK)))
    threading.Thread(target=mini.serve_forever, daemon=True).start()
    mini_base = f"http://127.0.0.1:{MINI_PORT}"
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            for lang, country, path in PAGES:
                run_page(browser, lang, country, path, (1280, 1000))
                notes.append(f"[{lang}/{country}] 1280px 통과 · 역 주변 지도·노선 배지")
            run_page(browser, "ko", "cn", "/apps/china/xian-shanghai/", (390, 844))
            run_page(browser, "en", "jp", "/en/apps/japan/kagoshima/", (390, 844))
            notes.append("[390px] 중국·일본 허브 넘침 0 · 겹침 0 · 역 카드 화면 안")
            run_miniapp(browser, mini_base)
            notes.append("[mini] 통합 미니앱 · 그려진 역 주변 지도 · 국가 전환 통과")
            browser.close()
    finally:
        serve.shutdown()
        mini.shutdown()

    for n in notes:
        print(" ·", n)
    if fails:
        print(f"\n!! {len(fails)} / {checks} 실패")
        for f in fails[:30]:
            print("  -", f)
        return 1
    print(f"\n==== 지하철 노선도·역 주변 지도 점검 통과 — {checks}개 확인 ====")
    return 0


if __name__ == "__main__":
    sys.exit(main())
