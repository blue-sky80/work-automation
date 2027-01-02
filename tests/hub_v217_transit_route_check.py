#!/usr/bin/env python3
"""필드노트 v2.17.0 — 대중교통·도보·택시 길찾기 + 내 위치 → 목적지 점선·거리·시간·가까운 역.

동만 님 요청: "혹시 동선지도에서 동선까지 표시가 되도록 할수 있어?? 예를 들어 현재 위치에서
목적지까지 갈때 정류장이나 버스를 알려주도록 할수 있어?" → 확정 제안(v2.17.0).

확인 항목 (한/영 × 중국/일본 × PC 1440 / 모바일 390 = 8조합, 각 조합 2상태: GPS 있음 · GPS 없음)
  A. GPS 없음(권한 거부 스텁) — 장소 세부 팝업에 대중교통·도보·택시 3칩이 있고
     중국은 Amap(to 만, mode=bus/walk/car) · 일본은 Google Maps(destination 만, travelmode=transit/walking/driving)
     로 열린다 — 출발지(from/origin)는 비워 외부 앱이 현재 위치를 쓰게 한다
  B. 지도탭에서 「내 위치」를 누르면(권한 거부) 안내만 뜨고 점·점선상자 없이 링크는 그대로 동작
  C. GPS 있음(시안 종루 · 가고시마 추오역 앞) — 「내 위치」를 누르면
       · 상태 상자(#mpMeRoute): 목적지(1번 + 고르기 select) · 직선거리 · 어림 이동시간(도보/택시/대중교통, 참고값 명시)
         · 데이터에 적힌 가까운 역·정류장(access) · 800m 안이면 노선도 데이터의 가까운 역 이름·노선·거리
       · 길찾기 3링크: 중국 Amap from=내위치lon,lat,이름 & to=목적지 & mode / 일본 Google origin=내위치lat,lon & destination & travelmode
       · 지도 위 내 위치 → 목적지 점선(#mpMeLine, 코스 점선과 다른 색·대시)이 내 위치 점과 목적지 핀을 잇고 화면 안에 들어온다
  D. 목적지 select 를 2번으로 바꾸면 거리·시간·가까운 역·링크·점선이 모두 그 목적지로 바뀐다
  E. 동선 지도 구간 목록(#mpLegs .hopdirs)에 구간마다 3모드 링크 — 중국 Amap from/to & mode, 일본 Google origin/destination & travelmode
  F. GPS 가 잡힌 뒤 장소 세부 팝업을 열면 길찾기 링크가 내 위치에서 출발한다(from/origin 포함)
  G. 콘솔·페이지 에러 0, 가로 넘침 0px

    python3 tests/hub_v217_transit_route_check.py           # 검사만
    python3 tests/hub_v217_transit_route_check.py --shots   # + downloads/v217_*.png
"""
from __future__ import annotations

import functools
import http.server
import math
import os
import re
import socket
import socketserver
import sys
import threading
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
DL = Path("/workspace/downloads")

PAGES = [
    ("ko", "cn", "/apps/global/"),
    ("ko", "jp", "/apps/global/?c=jp"),
    ("en", "cn", "/en/apps/global/"),
    ("en", "jp", "/en/apps/global/?c=jp"),
]
VIEWS = [("PC", {"width": 1440, "height": 900}, False), ("M", {"width": 390, "height": 844}, True)]

# 국가별 시나리오 — GPS 는 시안 종루(34.261, 108.942) · 가고시마 추오역 앞 전차 정류장(31.5837356, 130.5436328)
CASE = {
    "cn": {"plan": [["wall", "bmy"]], "geo": (34.261, 108.942), "dest1": "wall", "dest2": "bmy",
           "metro1": {"ko": "융닝먼", "en": "Yongningmen"},
           "metro2": None},                       # bmy 는 가장 가까운 역도 4km 밖 — 지어내면 안 된다
    "jp": {"plan": [["senganen", "tsurumaru"]], "geo": (31.5837356, 130.5436328), "dest1": "senganen", "dest2": "tsurumaru",
           "metro1": None,                        # senganen 은 노선도 자료의 가장 가까운 역도 2.1km — 표시 안 함
           "metro2": {"ko": "스이조쿠칸구치", "en": "Suizokukanguchi"}},
}

L = {
    "ko": {"transit": "대중교통", "walk": "도보", "drive": "택시", "my": "내 위치",
           "dirTitle": "여기까지 길찾기", "denied": "위치 권한이 거부되었습니다",
           "straight": "직선거리", "eta": "어림 이동시간", "near": "가까운 역·정류장 안내",
           "etaNote": "참고값", "auto": "지도 앱이 지금 있는 곳", "fromMe": "내 위치에서 출발"},
    "en": {"transit": "Transit", "walk": "Walk", "drive": "Taxi", "my": "My location",
           "dirTitle": "Directions here", "denied": "Location permission was refused",
           "straight": "Straight line", "eta": "Rough travel time", "near": "Nearest station / stop",
           "etaNote": "rough guide", "auto": "current location", "fromMe": "Starting from your location"},
}
ICON = {"transit": "🚇", "walk": "🚶", "drive": "🚕"}

FAILS: list[str] = []
CHECKS = 0
LOG: list[str] = []


def check(cond, msg: str) -> None:
    global CHECKS
    CHECKS += 1
    if not cond:
        FAILS.append(msg)


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def serve_offline(ctx):
    """바깥 요청을 막아 도면 지도(정적 그림 위 SVG)로 도는 결정적 환경 — 타일·CDN·광고 없음."""
    def handler(route):
        u = route.request.url
        if "127.0.0.1" in u:
            route.continue_()
        elif "tile.openstreetmap.org" in u:
            route.abort()
        else:
            route.fulfill(body="", content_type="application/javascript",
                          headers={"access-control-allow-origin": "*"})
    ctx.route("**/*", handler)


STUB_DENY = """
Object.defineProperty(navigator, 'geolocation', { configurable: true, value: {
  getCurrentPosition: function (ok, err) { setTimeout(function () { err({ code: 1, message: 'User denied Geolocation' }); }, 30); },
  watchPosition: function () { return 1; }, clearWatch: function () {}
} });
"""

# ---------------------------------------------------------------- page probes

META_JS = """async (ids) => {
  const out = {};
  /* v2.24.0 — 사이트는 나라 데이터를 청크로 지연 로딩한다(미니앱은 인라인). 로더 어댑터로 받아 본다. */
  for (const cc of ['cn', 'jp']) {
    let d = null;
    try { d = await window.HUB_LAZY.load(cc); } catch (e) { d = null; }
    if (!d) continue;
    (d.places || []).forEach(p => {
      if (ids.indexOf(p.id) >= 0) out[p.id] = {name: p.name, lat: p.lat, lon: p.lon, access: p.access || ''};
    });
  }
  return out;
}"""

BOX_JS = """() => {
  const box = document.getElementById('mpMeRoute');
  if (!box) return {missing: true};
  const txt = el => el ? (el.innerText || el.textContent || '').replace(/\\s+/g, ' ').trim() : '';
  const sel = document.getElementById('mpMeDest');
  const d = box.querySelector('.mer-d');
  const db = d ? d.querySelector('b') : null;
  return {
    hidden: !!box.hidden,
    text: txt(box),
    sel: sel ? {value: sel.value, opts: Array.from(sel.options).map(o => ({v: o.value, t: o.textContent.trim()}))} : null,
    destName: sel ? (sel.options[sel.selectedIndex] || {}).textContent : txt(box.querySelector('.mer-h b')),
    dist: db ? db.textContent.trim() : '',
    etas: Array.from(box.querySelectorAll('.mer-eta')).map(e => ({k: e.getAttribute('data-eta'), t: txt(e)})),
    note: txt(box.querySelector('.mer-note')),
    near: txt(box.querySelector('.mer-near')),
    metro: txt(box.querySelector('.mer-metro')),
    links: Array.from(box.querySelectorAll('.mer-links a.dirchip')).map(a => ({
      d: a.getAttribute('data-dir'), href: a.getAttribute('href') || '',
      target: a.getAttribute('target'), rel: a.getAttribute('rel') || '', text: txt(a)})),
    overflow: box.scrollWidth - box.clientWidth
  };
}"""

LINE_JS = """() => {
  const line = document.getElementById('mpMeLine');
  const svg = document.getElementById('mpSvg');
  const out = {exists: !!line};
  if (!line || !svg) return out;
  out.dash = line.getAttribute('stroke-dasharray') || '';
  out.stroke = line.getAttribute('stroke') || '';
  const r = svg.getBoundingClientRect(), vb = svg.viewBox.baseVal;
  const pts = line.getAttribute('points').trim().split(/\\s+/).map(s => s.split(',').map(Number));
  const px = pts.map(([x, y]) => [r.left + (x - vb.x) / vb.width * r.width, r.top + (y - vb.y) / vb.height * r.height]);
  out.endpoints = px;
  out.inside = px.every(([x, y]) => x >= r.left - 1 && x <= r.right + 1 && y >= r.top - 1 && y <= r.bottom + 1);
  out.stage = [r.left, r.top, r.right, r.bottom];
  const dot = document.getElementById('mpMeDot');
  if (dot) { const q = dot.getBoundingClientRect(); out.dot = [q.left + q.width / 2, q.top + q.height / 2]; }
  const others = Array.from(document.querySelectorAll('#mpWorld polyline')).filter(p => p.id !== 'mpMeLine' && p.id !== 'mpMeLineBg');
  out.routeDash = others.length ? (others[others.length - 1].getAttribute('stroke-dasharray') || '') : '';
  return out;
}"""

PIN_JS = """(id) => {
  const el = document.querySelector('#mpStage .pin[data-pin="' + id + '"]');
  if (!el) return null;
  const q = el.getBoundingClientRect();
  return [q.left + q.width / 2, q.top + q.height / 2];
}"""

HOPS_JS = """() => Array.from(document.querySelectorAll('#mpLegs .hopdirs')).map(h => ({
  key: h.getAttribute('data-hopdir'),
  links: Array.from(h.querySelectorAll('a.dirchip')).map(a => ({d: a.getAttribute('data-dir'), href: a.getAttribute('href') || '',
    target: a.getAttribute('target'), rel: a.getAttribute('rel') || '', text: (a.innerText || a.textContent || '').replace(/\\s+/g, ' ').trim()}))
}))"""

DLG_JS = """() => {
  const dlg = document.getElementById('placeDlg');
  const dir = document.getElementById('placeDir');
  const body = document.getElementById('placeDlgBody');
  const txt = el => el ? (el.innerText || el.textContent || '').replace(/\\s+/g, ' ').trim() : '';
  return {
    open: !!(dlg && dlg.open),
    hasDir: !!dir,
    title: txt(dir ? dir.querySelector('h4') : null),
    hint: txt(dir ? dir.querySelector('.dirhint') : null),
    chips: dir ? Array.from(dir.querySelectorAll('a.dirchip')).map(a => ({
      d: a.getAttribute('data-dir'), href: a.getAttribute('href') || '',
      target: a.getAttribute('target'), rel: a.getAttribute('rel') || '', text: txt(a)})) : [],
    bodyOverflow: body ? body.scrollWidth - body.clientWidth : 0,
    docOverflow: document.documentElement.scrollWidth - innerWidth
  };
}"""


# ---------------------------------------------------------------- url parsing

def amap(href: str) -> dict:
    pr = urlsplit(href)
    q = parse_qs(pr.query)
    def pos(key):
        v = (q.get(key) or [None])[0]
        if v is None:
            return None
        parts = v.split(",", 2)
        return {"lon": parts[0], "lat": parts[1] if len(parts) > 1 else "", "name": parts[2] if len(parts) > 2 else ""}
    return {"host": pr.netloc, "path": pr.path, "from": pos("from"), "to": pos("to"),
            "mode": (q.get("mode") or [""])[0]}


def gmaps(href: str) -> dict:
    pr = urlsplit(href)
    q = parse_qs(pr.query)
    return {"host": pr.netloc, "path": pr.path, "api": (q.get("api") or [""])[0],
            "origin": (q.get("origin") or [None])[0], "destination": (q.get("destination") or [None])[0],
            "travelmode": (q.get("travelmode") or [""])[0]}


AMAP_MODE = {"transit": "bus", "walk": "walk", "drive": "car"}
G_TM = {"transit": "transit", "walk": "walking", "drive": "driving"}


def num_str(v) -> str:
    """JS Number → String for the coordinate values in the fixture."""
    return repr(float(v)).rstrip("0").rstrip(".") if "." in repr(float(v)) else str(v)


def hav_km(a, b) -> float:
    R = 6371.0
    dlat = math.radians(b[0] - a[0])
    dlon = math.radians(b[1] - a[1])
    la1 = math.radians(a[0])
    la2 = math.radians(b[0])
    h = math.sin(dlat / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin(dlon / 2) ** 2
    return 2 * R * math.asin(math.sqrt(h))


def js_round(x: float) -> int:
    return int(math.floor(x + 0.5))


def leg_min(km: float, mode: str) -> int:
    """hub.js legTime() 그대로 — 도보 4.6km/h · 차 24km/h+4분 · 대중교통 17km/h+8분(1.3km 미만은 도보 속도 4.8)"""
    if mode == "walk":
        return max(2, js_round(km / 4.6 * 60))
    if mode == "drive":
        return max(4, js_round(km / 24.0 * 60 + 4))
    if km < 1.3:
        return max(2, js_round(km / 4.8 * 60))
    return max(6, js_round(km / 17.0 * 60 + 8))


def dist_m(text: str):
    t = (text or "").strip()
    try:
        if t.endswith(" km"):
            return float(t[:-3].replace(",", "")) * 1000.0
        if t.endswith(" m"):
            return float(t[:-2].replace(",", ""))
    except ValueError:
        return None
    return None


def eta_minutes(text: str, lang: str):
    if lang == "ko":
        m = re.search(r"(?:(\d+)시간\s*)?(?:(\d+)분)", text)
        if not m:
            return None
        return int(m.group(1) or 0) * 60 + int(m.group(2) or 0)
    m = re.search(r"(?:(\d+)h\s*)?(?:(\d+)m)", text)
    if not m:
        return None
    return int(m.group(1) or 0) * 60 + int(m.group(2) or 0)


def px_dist(a, b) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


# ---------------------------------------------------------------- flows

def with_q(path: str, qs: str) -> str:
    return path + ("&" if "?" in path else "?") + qs


def seed_plan(page, base, path, country, lang, plan):
    page.goto(base + with_q(path, "v=2"), wait_until="load")
    page.evaluate("""([c, lg, plan]) => {
      const p = 'fn.hub.' + c + '.' + lg + '.';
      Object.keys(localStorage).forEach(k => { if (k.indexOf('fn.hub.' + c) === 0) localStorage.removeItem(k); });
      localStorage.setItem(p + 'planDays', JSON.stringify(plan));
      localStorage.setItem(p + 'days', String(plan.length));
      localStorage.setItem(p + 'trans', 'transit');
      localStorage.setItem(p + 'legMode', '{}');
      localStorage.setItem(p + 'dayCar', '{}');
      localStorage.setItem(p + 'mapDay', '-1');
    }""", [country, lang, plan])


def open_place_from_list(page, pid: str):
    page.locator(f'#spotList .spot[data-id="{pid}"] .spot-name').first.scroll_into_view_if_needed()
    page.locator(f'#spotList .spot[data-id="{pid}"] .spot-name').first.click()
    page.wait_for_function("() => { const d = document.getElementById('placeDlg'); return !!(d && d.open); }", timeout=6000)
    page.wait_for_timeout(320)


def close_place(page):
    page.locator("#placeDlg .dlg-x").first.click()
    page.wait_for_timeout(230)


def check_links(tag, what, links, country, lang, dest, a_node=None):
    """links: [{d, href, target, rel, text}] — 세 모드가 dest 까지의 길찾기 링크인지."""
    check(len(links) == 3, f"[{tag}] {what}: 길찾기 칩 {len(links)}개 (3개여야 함)")
    got = {x["d"]: x for x in links}
    check(set(got) == {"transit", "walk", "drive"}, f"[{tag}] {what}: 모드 {sorted(got)}")
    for k in ("transit", "walk", "drive"):
        x = got.get(k)
        if not x:
            continue
        check(x["target"] == "_blank", f"[{tag}] {what}: {k} target {x['target']!r}")
        check("noopener" in (x["rel"] or ""), f"[{tag}] {what}: {k} rel {x['rel']!r}")
        check(L[lang][k] in x["text"] and ICON[k] in x["text"], f"[{tag}] {what}: {k} 칩 글자 {x['text']!r}")
        href = x["href"]
        if country == "cn":
            u = amap(href)
            check(u["host"] == "uri.amap.com" and u["path"] == "/navigation", f"[{tag}] {what}: {k} Amap 주소 {href[:80]!r}")
            check(u["mode"] == AMAP_MODE[k], f"[{tag}] {what}: {k} mode {u['mode']!r} != {AMAP_MODE[k]!r}")
            check(u["to"] is not None and u["to"]["lon"] == num_str(dest["lon"]) and u["to"]["lat"] == num_str(dest["lat"]),
                  f"[{tag}] {what}: {k} to {u['to']} != {dest['lon']},{dest['lat']}")
            check(u["to"] is not None and u["to"]["name"] == dest["name"], f"[{tag}] {what}: {k} to 이름 {u['to']} != {dest['name']!r}")
            if a_node is None:
                check(u["from"] is None, f"[{tag}] {what}: {k} GPS 없는데 from 이 붙었다 {u['from']}")
            else:
                check(u["from"] is not None and u["from"]["lon"] == num_str(a_node["lon"]) and u["from"]["lat"] == num_str(a_node["lat"]),
                      f"[{tag}] {what}: {k} from {u['from']} != {a_node['lon']},{a_node['lat']}")
                check(u["from"] is not None and u["from"]["name"] == a_node["name"], f"[{tag}] {what}: {k} from 이름 {u['from']} != {a_node['name']!r}")
        else:
            u = gmaps(href)
            check(u["host"] == "www.google.com" and u["path"] == "/maps/dir/" and u["api"] == "1", f"[{tag}] {what}: {k} Google 주소 {href[:80]!r}")
            check(u["travelmode"] == G_TM[k], f"[{tag}] {what}: {k} travelmode {u['travelmode']!r} != {G_TM[k]!r}")
            check(u["destination"] == f"{dest['lat']},{dest['lon']}", f"[{tag}] {what}: {k} destination {u['destination']!r} != {dest['lat']},{dest['lon']}")
            if a_node is None:
                check(u["origin"] is None, f"[{tag}] {what}: {k} GPS 없는데 origin 이 붙었다 {u['origin']}")
            else:
                check(u["origin"] == f"{a_node['lat']},{a_node['lon']}", f"[{tag}] {what}: {k} origin {u['origin']!r} != {a_node['lat']},{a_node['lon']}")


def run_gps(browser, port, lang, country, path, vname, vp, mobile, shots):
    tag = f"{lang}/{country}/{vname}"
    case = CASE[country]
    lg = L[lang]
    base = f"http://127.0.0.1:{port}"
    ctx = browser.new_context(viewport=vp, is_mobile=mobile, has_touch=mobile,
                              locale="ko-KR" if lang == "ko" else "en-US",
                              geolocation={"latitude": case["geo"][0], "longitude": case["geo"][1], "accuracy": 12},
                              permissions=["geolocation"])
    serve_offline(ctx)
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append("pageerror: " + str(e)))
    page.on("console", lambda m: errs.append("console: " + m.text) if m.type == "error" else None)

    seed_plan(page, base, path, country, lang, case["plan"])
    page.goto(base + with_q(path, "t=6&v=2"), wait_until="load")
    page.wait_for_selector("#mpMeBtn", timeout=30000)
    page.wait_for_timeout(600)

    meta = page.evaluate(META_JS, list({case["dest1"], case["dest2"]}))
    d1, d2 = meta.get(case["dest1"]) or {}, meta.get(case["dest2"]) or {}
    check(bool(d1) and bool(d2), f"[{tag}] 데이터: 목적지 {case['dest1']}/{case['dest2']} 를 못 찾았다")

    me = {"lat": num_str(case["geo"][0]), "lon": num_str(case["geo"][1]), "name": lg["my"]}

    # A. 누르기 전 — 상자·점선 없음
    pre = page.evaluate(BOX_JS)
    check(pre.get("hidden") is True, f"[{tag}] A: 내 위치 전인데 상자가 떠 있다 {pre.get('hidden')}")
    check(not page.evaluate("() => !!document.getElementById('mpMeLine')"), f"[{tag}] A: 내 위치 전인데 점선이 있다")
    check(not page.evaluate("() => !!document.getElementById('mpMeDot')"), f"[{tag}] A: 내 위치 전인데 점이 있다")

    # B. 「내 위치」 → 상자·점선
    page.click("#mpMeBtn")
    page.wait_for_function("() => !!document.getElementById('mpMeDot')", timeout=15000)
    page.wait_for_timeout(800)
    box = page.evaluate(BOX_JS)
    line = page.evaluate(LINE_JS)
    check(box.get("hidden") is False, f"[{tag}] B: 내 위치 뒤에도 상자가 숨겨져 있다")
    check(box.get("overflow", 0) <= 1, f"[{tag}] B: 상자 가로 넘침 {box.get('overflow')}px")

    # B1. 목적지 = 1번 + 고르기 select
    sel = box.get("sel")
    check(sel is not None and sel["value"] == case["dest1"], f"[{tag}] B1: 목적지 select {sel}")
    if sel:
        check([o["t"] for o in sel["opts"]] == [f"1. {d1['name']}", f"2. {d2['name']}"], f"[{tag}] B1: select 항목 {[o['t'] for o in sel['opts']]}")
    check(f"1. {d1['name']}" in (box.get("destName") or ""), f"[{tag}] B1: 목적지 이름 {box.get('destName')!r}")
    check(lg["my"] in (box.get("text") or ""), f"[{tag}] B1: 상자에 내 위치 없음 {box.get('text','')[:80]!r}")

    # B2. 직선거리 (haversine, km/m 표기)
    km1 = hav_km(case["geo"], (d1["lat"], d1["lon"]))
    dm = dist_m(box.get("dist"))
    check(dm is not None and abs(dm - km1 * 1000) <= max(60.0, km1 * 1000 * 0.02),
          f"[{tag}] B2: 직선거리 {box.get('dist')!r} vs 기대 {km1*1000:.0f}m")
    check(lg["straight"] in (box.get("text") or ""), f"[{tag}] B2: '직선거리' 표시 없음")

    # B3. 어림 이동시간 — 도보·택시·대중교통 3개, 참고값임을 밝힌다
    etas = box.get("etas") or []
    check(len(etas) == 3 and {e["k"] for e in etas} == {"transit", "walk", "drive"}, f"[{tag}] B3: 이동시간 칸 {etas}")
    for e in etas:
        want = leg_min(km1, e["k"])
        got = eta_minutes(e["t"], lang)
        check(e["t"].startswith(ICON[e["k"]]), f"[{tag}] B3: {e['k']} 아이콘 {e['t']!r}")
        check(got is not None and abs(got - want) <= 1, f"[{tag}] B3: {e['k']} 시간 {e['t']!r} vs 기대 {want}분")
    check(lg["eta"] in (box.get("text") or ""), f"[{tag}] B3: 어림 이동시간 라벨 없음")
    check(lg["etaNote"] in (box.get("note") or ""), f"[{tag}] B3: 참고값 안내 없음 {box.get('note')!r}")

    # B4. 가까운 역·정류장 — 데이터의 access 그대로 + 800m 안이면 노선도 자료의 역
    check(d1["access"] and d1["access"] in (box.get("near") or ""), f"[{tag}] B4: access 안내 {box.get('near')!r} 에 {d1['access']!r} 없음")
    check(lg["near"] in (box.get("near") or ""), f"[{tag}] B4: 가까운 역 라벨 없음 {box.get('near')!r}")
    m1 = case["metro1"]
    if m1 is None:
        check(not (box.get("metro") or "").strip(), f"[{tag}] B4: 800m 밖인데 지하철역을 지어냈다 {box.get('metro')!r}")
    else:
        check(m1[lang] in (box.get("metro") or ""), f"[{tag}] B4: 가까운 역 이름 {box.get('metro')!r} 에 {m1[lang]!r} 없음")

    # B5. 길찾기 3링크 — 내 위치에서 출발
    check_links(tag, "B5 상자", box.get("links") or [], country, lang, {"name": d1["name"], "lat": d1["lat"], "lon": d1["lon"]}, me)

    # B6. 점선 — 코스 점선과 다른 색·대시, 내 위치 점 ↔ 목적지 핀, 화면 안
    check(line.get("exists"), f"[{tag}] B6: #mpMeLine 점선이 없다")
    if line.get("exists"):
        check(line["dash"] != (line.get("routeDash") or ""), f"[{tag}] B6: 코스 점선과 대시가 같다 {line['dash']!r}")
        check(line["stroke"] == "#1f6feb", f"[{tag}] B6: 점선 색 {line['stroke']!r}")
        check(line.get("inside"), f"[{tag}] B6: 점선이 화면 밖으로 나갔다 {line.get('endpoints')} stage {line.get('stage')}")
        pin1 = page.evaluate(PIN_JS, case["dest1"])
        eps = line.get("endpoints") or []
        if eps and line.get("dot"):
            check(px_dist(eps[0], line["dot"]) <= 3.0, f"[{tag}] B6: 점선 시작이 내 위치 점에서 {px_dist(eps[0], line['dot']):.1f}px")
            if pin1:
                check(px_dist(eps[-1], pin1) <= 3.0, f"[{tag}] B6: 점선 끝이 {case['dest1']} 핀에서 {px_dist(eps[-1], pin1):.1f}px")
            else:
                check(False, f"[{tag}] B6: 목적지 핀 {case['dest1']} 이 없다")
        LOG.append(f"[{tag}] 내 위치→{case['dest1']} {km1:.3f}km dist {box.get('dist')} eta {[e['t'] for e in etas]} "
                   f"metro {(box.get('metro') or '')[:40]!r} line {line['dash']!r}")

    if shots and lang == "ko" and country == "cn" and vname == "PC":
        DL.mkdir(parents=True, exist_ok=True)
        page.evaluate("document.getElementById('mpStage').scrollIntoView({block:'start'})")
        page.wait_for_timeout(250)
        page.screenshot(path=str(DL / "v217_me_route_pc.png"))
    if shots and lang == "ko" and country == "cn" and vname == "M":
        DL.mkdir(parents=True, exist_ok=True)
        page.evaluate("document.getElementById('mpStage').scrollIntoView({block:'start'})")
        page.wait_for_timeout(250)
        page.screenshot(path=str(DL / "v217_me_route_mobile.png"))

    # C. 목적지 select → 2번
    page.select_option("#mpMeDest", case["dest2"])
    page.wait_for_timeout(900)
    box2 = page.evaluate(BOX_JS)
    line2 = page.evaluate(LINE_JS)
    check((box2.get("sel") or {}).get("value") == case["dest2"], f"[{tag}] C: select 뒤 목적지 {(box2.get('sel') or {}).get('value')!r}")
    km2 = hav_km(case["geo"], (d2["lat"], d2["lon"]))
    dm2 = dist_m(box2.get("dist"))
    check(dm2 is not None and abs(dm2 - km2 * 1000) <= max(60.0, km2 * 1000 * 0.02),
          f"[{tag}] C: 직선거리 {box2.get('dist')!r} vs 기대 {km2*1000:.0f}m")
    check(d2["access"] in (box2.get("near") or ""), f"[{tag}] C: access {box2.get('near')!r}")
    m2 = case["metro2"]
    if m2 is None:
        check(not (box2.get("metro") or "").strip(), f"[{tag}] C: 800m 밖인데 지하철역을 지어냈다 {box2.get('metro')!r}")
    else:
        check(m2[lang] in (box2.get("metro") or ""), f"[{tag}] C: 가까운 역 이름 {box2.get('metro')!r} 에 {m2[lang]!r} 없음")
    check_links(tag, "C 상자(2번)", box2.get("links") or [], country, lang, {"name": d2["name"], "lat": d2["lat"], "lon": d2["lon"]}, me)
    check(line2.get("exists"), f"[{tag}] C: 2번 목적지 점선이 없다")
    if line2.get("exists"):
        pin2 = page.evaluate(PIN_JS, case["dest2"])
        eps2 = line2.get("endpoints") or []
        check(line2.get("inside"), f"[{tag}] C: 2번 점선이 화면 밖 {line2.get('endpoints')}")
        if eps2 and pin2 and line2.get("dot"):
            check(px_dist(eps2[0], line2["dot"]) <= 3.0, f"[{tag}] C: 2번 점선 시작이 내 위치 점에서 {px_dist(eps2[0], line2['dot']):.1f}px")
            check(px_dist(eps2[-1], pin2) <= 3.0, f"[{tag}] C: 2번 점선 끝이 목적지 핀에서 {px_dist(eps2[-1], pin2):.1f}px")
        else:
            check(False, f"[{tag}] C: 2번 목적지 핀/점이 없다 pin={pin2}")
    LOG.append(f"[{tag}] 2번 목적지 {case['dest2']} {km2:.3f}km dist {box2.get('dist')} metro {(box2.get('metro') or '')[:40]!r}")

    # D. 동선 지도 구간 목록의 3모드 링크 (장소 → 장소)
    hops = page.evaluate(HOPS_JS)
    key = f"{case['dest1']}|{case['dest2']}"
    hop = next((h for h in hops if h["key"] == key), None)
    check(hop is not None, f"[{tag}] D: 구간 {key} 길찾기 칩이 없다 ({[h['key'] for h in hops]})")
    if hop:
        check_links(tag, f"D 구간 {key}", hop["links"], country, lang,
                    {"name": d2["name"], "lat": d2["lat"], "lon": d2["lon"]},
                    {"name": d1["name"], "lat": d1["lat"], "lon": d1["lon"]})

    # E. GPS 가 잡힌 뒤 장소 세부 팝업 → 내 위치에서 출발하는 길찾기
    page.click("#tab-4")
    page.wait_for_selector("#spotList details.spot-group", timeout=20000)
    page.wait_for_timeout(500)
    page.click("#grpBtns [data-grp=open]")
    page.wait_for_selector(f'#spotList .spot[data-id="{case["dest1"]}"]', timeout=20000)
    page.wait_for_timeout(300)
    open_place_from_list(page, case["dest1"])
    dlg = page.evaluate(DLG_JS)
    check(dlg["open"] and dlg["hasDir"], f"[{tag}] E: 장소 세부 팝업에 #placeDir 가 없다")
    check(lg["dirTitle"] in (dlg.get("title") or ""), f"[{tag}] E: 길찾기 제목 {dlg.get('title')!r}")
    check(lg["fromMe"] in (dlg.get("hint") or ""), f"[{tag}] E: 내 위치 출발 안내 {dlg.get('hint')!r}")
    check_links(tag, "E 장소 팝업", dlg.get("chips") or [], country, lang, {"name": d1["name"], "lat": d1["lat"], "lon": d1["lon"]}, me)
    check(dlg.get("bodyOverflow", 0) <= 1, f"[{tag}] E: 팝업 본문 가로 넘침 {dlg.get('bodyOverflow')}px")
    check(dlg.get("docOverflow", 0) <= 0, f"[{tag}] E: 문서 가로 넘침 {dlg.get('docOverflow')}px")
    if shots and lang == "ko" and country == "cn" and vname == "M":
        page.evaluate("document.querySelector('#placeDlgBody #placeDir').scrollIntoView({block:'center'})")
        page.wait_for_timeout(250)
        page.screenshot(path=str(DL / "v217_transit_place_mobile.png"))
    close_place(page)

    # F. 에러·가로 넘침
    ov = page.evaluate("() => document.documentElement.scrollWidth - innerWidth")
    check(ov <= 0, f"[{tag}] F: 가로 넘침 {ov}px")
    check(len(errs) == 0, f"[{tag}] F: 콘솔·페이지 에러 {errs[:3]}")
    ctx.close()


def run_nogps(browser, port, lang, country, path, vname, vp, mobile):
    tag = f"{lang}/{country}/{vname}/noGPS"
    case = CASE[country]
    lg = L[lang]
    base = f"http://127.0.0.1:{port}"
    ctx = browser.new_context(viewport=vp, is_mobile=mobile, has_touch=mobile,
                              locale="ko-KR" if lang == "ko" else "en-US")
    ctx.add_init_script(STUB_DENY)
    serve_offline(ctx)
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append("pageerror: " + str(e)))
    page.on("console", lambda m: errs.append("console: " + m.text) if m.type == "error" else None)

    seed_plan(page, base, path, country, lang, case["plan"])
    page.goto(base + with_q(path, "t=4&v=2"), wait_until="load")
    page.wait_for_selector("#spotList details.spot-group", timeout=30000)
    page.wait_for_timeout(400)
    meta = page.evaluate(META_JS, [case["dest1"], case["dest2"]])
    d1, d2 = meta.get(case["dest1"]) or {}, meta.get(case["dest2"]) or {}
    page.click("#grpBtns [data-grp=open]")
    page.wait_for_selector(f'#spotList .spot[data-id="{case["dest1"]}"]', timeout=30000)
    page.wait_for_timeout(300)

    # A. GPS 없음 — 장소 팝업 칩은 목적지만(출발지 비움)
    open_place_from_list(page, case["dest1"])
    dlg = page.evaluate(DLG_JS)
    check(dlg["open"] and dlg["hasDir"], f"[{tag}] A: #placeDir 없다")
    check(lg["auto"] in (dlg.get("hint") or ""), f"[{tag}] A: GPS 없을 때 안내 {dlg.get('hint')!r}")
    check_links(tag, "A 장소 팝업", dlg.get("chips") or [], country, lang, {"name": d1["name"], "lat": d1["lat"], "lon": d1["lon"]}, None)
    check(dlg.get("bodyOverflow", 0) <= 1, f"[{tag}] A: 팝업 본문 가로 넘침 {dlg.get('bodyOverflow')}px")
    close_place(page)

    # B. 권한 거부 — 안내만, 점·점선·상자 없음
    page.click("#tab-6")
    page.wait_for_selector("#mpMeBtn", timeout=20000)
    page.wait_for_timeout(500)
    page.click("#mpMeBtn")
    page.wait_for_timeout(700)
    st = page.evaluate("""() => {
      const box = document.getElementById('mpMeRoute');
      return {msg: (document.getElementById('mpMeMsg') || {}).textContent || '',
              dot: !!document.getElementById('mpMeDot'), line: !!document.getElementById('mpMeLine'),
              hidden: box ? !!box.hidden : null,
              hops: document.querySelectorAll('#mpLegs .hopdirs').length,
              firstHop: (() => { const h = document.querySelector('#mpLegs .hopdirs a.dirchip');
                                 return h ? h.getAttribute('href') : ''; })()};
    }""")
    check(lg["denied"] in (st.get("msg") or ""), f"[{tag}] B: 거부 안내 {st.get('msg')!r}")
    check(not st.get("dot"), f"[{tag}] B: 위치를 못 받았는데 점이 떴다")
    check(not st.get("line"), f"[{tag}] B: 위치를 못 받았는데 점선이 그려졌다")
    check(st.get("hidden") is True, f"[{tag}] B: 위치를 못 받았는데 상자가 떴다")
    check(st.get("hops", 0) >= 1 and st.get("firstHop"), f"[{tag}] B: 구간 길찾기 칩이 없다 {st.get('hops')}")
    if st.get("firstHop"):
        u = amap(st["firstHop"]) if country == "cn" else gmaps(st["firstHop"])
        check((u.get("from") or u.get("origin")), f"[{tag}] B: 구간 링크에 출발지가 없다 {st.get('firstHop')[:90]!r}")
    ov = page.evaluate("() => document.documentElement.scrollWidth - innerWidth")
    check(ov <= 0, f"[{tag}] B: 가로 넘침 {ov}px")
    check(len(errs) == 0, f"[{tag}] B: 콘솔·페이지 에러 {errs[:3]}")
    ctx.close()


def main() -> int:
    shots = "--shots" in sys.argv
    os.environ["LD_LIBRARY_PATH"] = (
        "/workspace/.cache/chromium-sysroot/usr/lib/x86_64-linux-gnu:"
        "/workspace/.libs/usr/lib/x86_64-linux-gnu:" + os.environ.get("LD_LIBRARY_PATH", ""))
    from playwright.sync_api import sync_playwright

    port = free_port()
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", port), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(args=["--no-sandbox"])
            for lang, country, path in PAGES:
                for vname, vp, mobile in VIEWS:
                    run_gps(b, port, lang, country, path, vname, vp, mobile, shots)
                    run_nogps(b, port, lang, country, path, vname, vp, mobile)
            b.close()
    finally:
        httpd.shutdown()
        httpd.server_close()

    for ln in LOG:
        print(" ", ln)
    if FAILS:
        print(f"FAIL — {CHECKS} checks, {len(FAILS)} failed")
        for f in FAILS[:40]:
            print(" -", f)
        return 1
    print(f"OK — v2.17.0 대중교통·도보·택시 길찾기 + 내 위치 → 목적지 ({CHECKS} checks, 0 failed)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
