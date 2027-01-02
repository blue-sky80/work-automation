#!/usr/bin/env python3
"""필드노트 v2.20.0 — 폐업·변경 상태 배지(⛔ 폐업 / 🚫 휴관 / ⚠️ 변경) + 상세 팝업 제목 옆 날짜·변경 사유.

사용자 요청
  [#39527] "폐업신고나 변경점이 있는 장소는 이름 옆에 표시해줘"
  [#39539] "세부 장소 들어가면 제목 옆에 날짜와 변경 사유 표사(표시)"

검사 항목
  A. 데이터: 원천 4종(ko/en × cn/jp)의 PLACE_STATUS → 빌드 데이터의 status·statusText·statusUntil.
     중국 10곳(휴관 6 · 변경 4) · 가고시마 13곳(휴관 11 · 변경 2) · 폐업 0 · 평상시 장소(ioworld·bmy·huashan·
     senganen 등)에는 상태 필드 자체가 없다 · meta.statusChecked = 2027-01-02 · 한·영 같은 id·같은 종류·
     같은 until · 모든 statusText에 날짜(숫자)와 사유가 있음 · HTML 태그 0 · 개인정보 0건 · 라벨 3종(한·영) ·
     미니앱 페이지에 상태 코드·데이터 포함.
  B. 04 목록 카드: 상태가 있는 곳에만 장소명 옆 짧은 배지(⚠️ 변경 / 🚫 휴관), 사진 배지(📷 N)와 나란히 공존,
     카드 안·이름과 같은 줄 · 상태 없는 곳(bmy·huashan·senganen·ioworld)에는 배지 없음 · 목록의 모든 상태 배지는
     `⛔ 폐업`/`🚫 휴관`/`⚠️ 변경`(EN: ⛔ Closed / 🚫 Temp. closed / ⚠️ Updated) 중 하나.
  C. 🔎 검색 결과(qrow) · 05 코스 플래너(planitem) · 06 동선 지도 칩(mpChips)에서도 같은 짧은 배지.
  D. 상세 팝업(h3): 제목 옆에 상태 배지 + 날짜·변경 사유(.st-head) · 본문 맨 위에 안내 상자(#placeStatus,
     확인일 2027-01-02 기준 포함) · 상태 없는 곳은 제목 옆 배지도 상자도 없고 사진이 본문 맨 위(회귀).
  E. 레이아웃: PC 1440에서 제목 옆 같은 줄(wall) · 모바일 390에서는 제목 아래 줄로 깔끔히 wrap ·
     ✕ 닫기 버튼·제목과 겹침 0 · 상세창·문서 가로 넘침 0 · 콘솔·페이지 에러 0.
  F. 개인정보 0건(상태 문구·페이지 데이터) · 한/영 동일 규칙.

    python3 tests/hub_v2200_status_badge_check.py           # 검사만
    python3 tests/hub_v2200_status_badge_check.py --shots   # + downloads/v2200_*.png
"""
from __future__ import annotations

import functools
import http.server
import json
import os
import re
import socket
import socketserver
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WS = ROOT.parent
DL = Path("/workspace/downloads")

PAGES = [("ko", "/apps/global/"), ("en", "/en/apps/global/")]
COUNTRIES = ["cn", "jp"]
VIEWS = [("PC", {"width": 1440, "height": 900}, False), ("M", {"width": 390, "height": 844}, True)]

LABELS = {
    "ko": {"closed": "⛔ 폐업", "temp_closed": "🚫 휴관", "changed": "⚠️ 변경"},
    "en": {"closed": "⛔ Closed", "temp_closed": "🚫 Temp. closed", "changed": "⚠️ Updated"},
}

# 빌드 데이터와 일치해야 하는 상태 목록 (id → (종류, until 있음))
EXPECT = {
    "cn": {
        "wall": ("changed", True), "furong": ("changed", True), "xym": ("temp_closed", True),
        "expo": ("temp_closed", False), "kg": ("changed", False), "xa-taibai": ("changed", True),
        "qd-beer": ("temp_closed", False), "yt-xipaotai": ("temp_closed", False),
        "yt-south": ("temp_closed", True), "yt-luoshan": ("temp_closed", False),
    },
    "jp": {
        "kg2-kiire-yahata": ("temp_closed", True), "kg-plaza-tenmonkan": ("temp_closed", True),
        "kg-shiroyama-hotel": ("temp_closed", True), "ishin": ("temp_closed", True),
        "reimeikan": ("temp_closed", True), "saraku": ("changed", True),
        "kg1-uenohara": ("temp_closed", False), "chihiro": ("temp_closed", True),
        "kg2-kenko-mori": ("temp_closed", True), "yunohira": ("changed", False),
        "kg-frespo-jungle": ("temp_closed", False), "kg-okoba-yojiro": ("temp_closed", False),
        "kg6-kammuridake-en": ("temp_closed", False),
    },
}
# 04 목록에 실제로 뜨고 화면 검사에 쓸 장소 (도시 필터: 중국=시안 6곳, 일본=전체 13곳)
LIST_IDS = {
    "cn": ["wall", "furong", "xym", "expo", "kg", "xa-taibai"],
    "jp": ["kg2-kiire-yahata", "kg-plaza-tenmonkan", "kg-shiroyama-hotel", "ishin", "reimeikan", "saraku",
           "kg1-uenohara", "chihiro", "kg2-kenko-mori", "yunohira", "kg-frespo-jungle", "kg-okoba-yojiro",
           "kg6-kammuridake-en"],
}
NORMAL_IDS = {"cn": ["bmy", "huashan", "laocaichang"], "jp": ["senganen", "ioworld", "tamatebako"]}
SEARCH = {
    ("ko", "cn"): {"hit": ("등회", "wall"), "miss": ("병마용", "bmy")},
    ("en", "cn"): {"hit": ("lantern", "wall"), "miss": ("Terracotta", "bmy")},
    ("ko", "jp"): {"hit": ("유신후루사토관", "ishin"), "miss": ("센간엔", "senganen")},
    ("en", "jp"): {"hit": ("Meiji Restoration", "ishin"), "miss": ("Sengan-en", "senganen")},
}
DETAIL = {
    "cn": {"hit": ["wall", "xym"], "normal": "bmy"},
    "jp": {"hit": ["ishin", "kg-shiroyama-hotel", "saraku"], "normal": "senganen"},
}
PLAN = {"cn": {"hit": "wall", "normal": "bmy"}, "jp": {"hit": "ishin", "normal": "senganen"}}

FAILS: list[str] = []
CHECKS = 0
LOG: list[str] = []


def check(cond, msg: str) -> None:
    global CHECKS
    CHECKS += 1
    if not cond:
        FAILS.append(msg)


def log(msg: str) -> None:
    LOG.append(msg)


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
    def handler(route):
        u = route.request.url
        if "127.0.0.1" in u:
            route.continue_()
        else:
            route.fulfill(body="", content_type="application/javascript",
                          headers={"access-control-allow-origin": "*"})
    ctx.route("**/*", handler)


# ---------------------------------------------------------------- A. data
def data_checks():
    for country in COUNTRIES:
        for lang in ("ko", "en"):
            fn = f"assets/hub/data/{lang}-{country}.json"
            d = json.loads((ROOT / fn).read_text(encoding="utf-8"))
            by = {p["id"]: p for p in d["places"]}
            want = EXPECT[country]
            got = {p["id"]: p for p in d["places"] if p.get("status")}
            check(set(got) == set(want), f"[{lang}/{country}] 상태 장소 집합 불일치 {sorted(set(got) ^ set(want))}")
            for pid, (kind, has_until) in want.items():
                p = by.get(pid) or {}
                check(p.get("status") == kind, f"[{lang}/{country}] {pid} status {p.get('status')!r} != {kind}")
                tx = (p.get("statusText") or "").strip()
                check(bool(tx) and len(tx) >= 8, f"[{lang}/{country}] {pid} statusText 비었음 {tx!r}")
                check(re.search(r"\d", tx) is not None, f"[{lang}/{country}] {pid} statusText 에 날짜 없음 {tx!r}")
                check(bool(p.get("statusUntil")) == has_until,
                      f"[{lang}/{country}] {pid} statusUntil {p.get('statusUntil')!r} (기대 있음={has_until})")
                if has_until:
                    check(bool(re.match(r"^\d{4}-\d{2}-\d{2}$", p.get("statusUntil") or "")),
                          f"[{lang}/{country}] {pid} statusUntil 형식 {p.get('statusUntil')!r}")
                check("<" not in tx and ">" not in tx, f"[{lang}/{country}] {pid} statusText 에 태그 {tx!r}")
            # 상태 없는 장소에는 상태 필드 자체가 없다
            for pid in NORMAL_IDS[country]:
                p = by.get(pid) or {}
                check("status" not in p and "statusText" not in p and "statusUntil" not in p,
                      f"[{lang}/{country}] 평상시 장소 {pid} 에 상태 필드 {p.get('status')!r}")
            check((d.get("meta") or {}).get("statusChecked") == "2027-01-02",
                  f"[{lang}/{country}] meta.statusChecked {(d.get('meta') or {}).get('statusChecked')!r}")
            from collections import Counter
            c = Counter(p["status"] for p in got.values())
            tot = {"cn": 10, "jp": 13}[country]
            check(len(got) == tot, f"[{lang}/{country}] 상태 장소 {len(got)} != {tot}")
            check(c.get("closed", 0) == 0, f"[{lang}/{country}] 폐업 {c.get('closed', 0)}곳(현재 0곳이어야 함)")
            blob = json.dumps(got, ensure_ascii=False)
            for bad in ("신동만", "shindongman", "3006-0247", "30060247", "1980-10-29", "19801029",
                        "hermetic1980", "lfinkl00"):
                check(bad not in blob, f"[{lang}/{country}] 상태 데이터에 개인정보 {bad!r}")
            log(f"[data] {lang}-{country}: {len(got)}곳 (휴관 {c.get('temp_closed', 0)} · 변경 {c.get('changed', 0)}) · checked "
                f"{(d.get('meta') or {}).get('statusChecked')}")
        # 한·영이 같은 id·같은 종류·같은 until
        ko = {p["id"]: p for p in json.loads((ROOT / f"assets/hub/data/ko-{country}.json").read_text(encoding="utf-8"))["places"]
              if p.get("status")}
        en = {p["id"]: p for p in json.loads((ROOT / f"assets/hub/data/en-{country}.json").read_text(encoding="utf-8"))["places"]
              if p.get("status")}
        check(set(ko) == set(en), f"[{country}] 한·영 상태 장소 불일치")
        for pid in ko:
            if pid in en:
                check(ko[pid]["status"] == en[pid]["status"], f"[{country}] {pid} 한·영 종류 불일치")
                check(ko[pid].get("statusUntil") == en[pid].get("statusUntil"), f"[{country}] {pid} 한·영 until 불일치")
                check(ko[pid]["statusText"] != en[pid]["statusText"], f"[{country}] {pid} 한·영 문구가 같다(번역 안 됨)")
    # 원천 JSON 의 PLACE_STATUS → 빌드 연결
    for fname, country in (("ko_cn.json", "cn"), ("en_cn.json", "cn"), ("ko_jp.json", "jp"), ("en_jp.json", "jp")):
        s = json.loads((ROOT / "assets/hub/src" / fname).read_text(encoding="utf-8"))
        ps = s.get("PLACE_STATUS") or {}
        check(set(ps) == set(EXPECT[country]), f"[src] {fname} PLACE_STATUS {len(ps)}곳 != {len(EXPECT[country])}")
    # hub.js 라벨 3종(한·영) · hub.css 클래스 · 미니앱 페이지
    js = (ROOT / "assets/hub/hub.js").read_text(encoding="utf-8")
    css = (ROOT / "assets/hub/hub.css").read_text(encoding="utf-8")
    for lang in ("ko", "en"):
        for kind, lab in LABELS[lang].items():
            check(lab in js, f"[js] {lang} {kind} 라벨 {lab!r} 없음")
    for cls in (".badge.st-badge", ".st-head", ".st-call", ".st-call-m", "st-temp_closed", "st-changed", "st-closed"):
        check(cls in css, f"[css] {cls} 없음")
    for fn in ("statusKind", "statusBadge", "statusHead", "statusCallout"):
        check(fn in js, f"[js] {fn} 없음")
    mini = WS / "mini-apps" / "global-hub" / "index.html"
    ms = mini.read_text(encoding="utf-8")
    check('"statusChecked":"2027-01-02"' in ms, "[mini] data 에 statusChecked 없음")
    check('"status":"temp_closed"' in ms and 'st-badge' in ms, "[mini] 상태 배지 코드·데이터 없음")
    check("statusLabels" in ms and "🚫 휴관" in ms and "⚠️ 변경" in ms, "[mini] 상태 라벨 없음")
    log("[data] 원천 PLACE_STATUS·라벨 3종·CSS·미니앱 페이지 확인")


# ---------------------------------------------------------------- browser probes
LIST_JS = r"""(ids) => {
  const out = {};
  for (const id of ids) {
    const card = document.querySelector('#spotList .spot[data-id="' + id + '"]');
    if (!card) { out[id] = null; continue; }
    const b = card.querySelector('.st-badge');
    const name = card.querySelector('.spot-name');
    const ph = card.querySelector('.nm-ph');
    const cr = card.getBoundingClientRect();
    let info = null;
    if (b) {
      const r = b.getBoundingClientRect();
      const nr = name ? name.getBoundingClientRect() : null;
      info = {text: (b.innerText || '').trim(),
              inside: r.left >= cr.left - 1 && r.right <= cr.right + 1 && r.top >= cr.top - 1 && r.bottom <= cr.bottom + 1,
              beside: nr ? nr.right <= r.left + 2 : false,
              sameRow: nr ? Math.abs((nr.top + Math.min(nr.height, 22) / 2) - (r.top + r.height / 2)) < 13 : false,
              overlap: nr ? !(nr.right <= r.left + 1 || nr.left >= r.right - 1 || nr.bottom <= r.top + 1 || nr.top >= r.bottom - 1) : false};
    }
    out[id] = {name: name ? name.textContent.trim() : '', badge: info,
               ph: ph ? (ph.innerText || '').trim() : '',
               html: card.innerHTML.indexOf('상태 없음') >= 0 || /no status/i.test(card.innerHTML)};
  }
  return out;
}"""

SEARCH_JS = r"""() => [...document.querySelectorAll('#qResults .qrow')].map(r => ({
  id: r.getAttribute('data-open'),
  badge: ((r.querySelector('.st-badge') || {}).innerText || '').trim(),
  badgeInName: !!r.querySelector('.qn .st-badge'),
  nm: ((r.querySelector('.qn .h3-nm') || r.querySelector('.qn') || {}).innerText || '').trim()
}))"""

DIALOG_JS = r"""() => {
  const d = document.querySelector('#placeDlg');
  if (!d || !d.open) return {open: false};
  const h = d.querySelector('h3');
  const head = h ? h.querySelector('.st-head') : null;
  const tx = head ? head.querySelector('.st-head-tx') : null;
  const nm = h ? h.querySelector('.h3-nm') : null;
  const x = d.querySelector('.dlg-x');
  const body = d.querySelector('#placeDlgBody');
  const call = d.querySelector('#placeStatus');
  const first = body.firstElementChild;
  const R = e => { if (!e) return null; const b = e.getBoundingClientRect();
    return {l: b.left, t: b.top, r: b.right, b: b.bottom, w: b.width, h: b.height}; };
  return {
    open: true,
    name: nm ? nm.textContent.trim() : '',
    head: !!head,
    badge: head ? ((head.querySelector('.st-badge') || {}).innerText || '').trim() : '',
    badgeCls: head && head.querySelector('.st-badge') ? head.querySelector('.st-badge').className : '',
    tx: tx ? tx.textContent.trim() : '',
    headCls: head ? head.className : '',
    rName: R(nm), rHead: R(head), rX: R(x), rH3: R(h),
    call: !!call,
    callBadge: call ? ((call.querySelector('.st-call-b') || {}).innerText || '').trim() : '',
    callTx: call ? ((call.querySelector('.st-call-tx') || {}).innerText || '').trim() : '',
    callMeta: call ? ((call.querySelector('.st-call-m') || {}).innerText || '').trim() : '',
    firstCls: first ? String(first.className) : '',
    dlgW: d.clientWidth, bodyOv: body.scrollWidth - body.clientWidth,
    docOv: document.documentElement.scrollWidth - innerWidth,
    gal: d.querySelectorAll('#placeDlgBody .ph-slide').length
  };
}"""

PLAN_JS = r"""(ids) => {
  const rows = [...document.querySelectorAll('#planOut .planitem')];
  const out = {};
  for (const id of ids) out[id] = null;
  for (const r of rows) {
    const b = r.querySelector('.st-badge');
    const nm = (r.querySelector('.n b') || {}).innerText || '';
    for (const id of ids) {
      const p = document.querySelector('#spotList .spot[data-id="' + id + '"] .spot-name');
      if (p && nm.indexOf(p.textContent.trim()) >= 0) out[id] = b ? (b.innerText || '').trim() : '';
    }
  }
  return out;
}"""

CHIP_JS = r"""(ids) => {
  const out = {};
  for (const id of ids) {
    const c = document.querySelector('#mpChips [data-pin-chip="' + id + '"]');
    if (!c) { out[id] = null; continue; }
    const b = c.querySelector('.st-badge');
    const r = c.getBoundingClientRect();
    const br = b ? b.getBoundingClientRect() : null;
    out[id] = {badge: b ? (b.innerText || '').trim() : '', text: (c.innerText || '').replace(/\s+/g, ' ').trim(),
               inside: br ? (br.right <= r.right + 1 && br.bottom <= r.bottom + 1) : true};
  }
  return out;
}"""


def open_place(page, pid):
    page.locator(f'#spotList .spot[data-id="{pid}"] .spot-name').first.click()
    page.wait_for_timeout(320)


def close_dlg(page):
    page.evaluate("() => { const d = document.getElementById('placeDlg'); if (d && d.open) d.close(); }")
    page.wait_for_timeout(180)


def run(browser, port, lang, path, country, vname, vp, mobile, shots):
    tag = f"{lang}/{country}/{vname}"
    base = f"http://127.0.0.1:{port}"
    url = base + path + (("&" if "?" in path else "?") + "t=4&v=2" if country == "cn"
                         else ("&" if "?" in path else "?") + "c=jp&t=4&v=2")
    ctx = browser.new_context(viewport=vp, is_mobile=mobile, has_touch=mobile,
                              locale="ko-KR" if lang == "ko" else "en-US")
    serve_offline(ctx)
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append("pageerror: " + str(e)))
    page.on("console", lambda m: errs.append("console: " + m.text) if m.type == "error" else None)
    page.goto(url, wait_until="load")
    page.wait_for_selector("#spotList details.spot-group", timeout=30000)
    page.wait_for_timeout(350)
    page.click("#grpBtns [data-grp=open]")
    page.wait_for_selector(f'#spotList .spot[data-id="{LIST_IDS[country][-1]}"]', timeout=30000)
    page.wait_for_timeout(350)

    expect = dict(EXPECT[country])
    expect_txt = {}
    for lg in ("ko", "en"):
        d = json.loads((ROOT / f"assets/hub/data/{lg}-{country}.json").read_text(encoding="utf-8"))
        for p in d["places"]:
            if p.get("status"):
                expect_txt.setdefault(lg, {})[p["id"]] = p["statusText"]
    photo_n = {}
    for p in json.loads((ROOT / f"assets/hub/data/{lang}-{country}.json").read_text(encoding="utf-8"))["places"]:
        photo_n[p["id"]] = len(p.get("imgs") or []) if p.get("imgs") else (1 if p.get("img") else 0)
    L = LABELS[lang]

    # B. 04 목록 카드 — 장소명 옆 짧은 상태 배지
    want_ids = LIST_IDS[country] + NORMAL_IDS[country]
    got = page.evaluate(LIST_JS, want_ids)
    for pid in want_ids:
        check(got.get(pid) is not None, f"[{tag}] B: 목록에 {pid} 카드 없음")
    for pid in LIST_IDS[country]:
        row = got.get(pid) or {}
        b = row.get("badge")
        kind = expect[pid][0]
        if not b:
            check(False, f"[{tag}] B: {pid} 상태 배지 없음")
            continue
        check(b.get("text") == L[kind], f"[{tag}] B: {pid} 배지 {b.get('text')!r} != {L[kind]!r}")
        check(b.get("inside"), f"[{tag}] B: {pid} 배지가 카드 밖 {b}")
        check(b.get("beside") and b.get("sameRow") and not b.get("overlap"),
              f"[{tag}] B: {pid} 배지가 이름 옆 같은 줄이 아니다 {b}")
        check(not row.get("html"), f"[{tag}] B: {pid} 카드에 상태 없음 문구")
        # 사진 배지와 공존(사진이 있는 곳은 📷 N 이 함께)
        nph = photo_n.get(pid, 0)
        if nph:
            check(row.get("ph") == f"📷 {nph}", f"[{tag}] B: {pid} 사진 배지 {row.get('ph')!r} (기대 📷 {nph})")
    for pid in NORMAL_IDS[country]:
        row = got.get(pid) or {}
        check(row.get("badge") is None, f"[{tag}] B: 상태 없는 {pid} 에 배지가 떴다 {row.get('badge')}")
    n_badges = page.locator("#spotList .st-badge").count()
    check(n_badges == len(LIST_IDS[country]), f"[{tag}] B: 목록 상태 배지 {n_badges}개 != {len(LIST_IDS[country])}")
    bad = page.evaluate("""(labs) => [...document.querySelectorAll('#spotList .st-badge')]
        .map(e => (e.innerText || '').trim()).filter(t => labs.indexOf(t) < 0)""", list(L.values()))
    check(not bad, f"[{tag}] B: 목록에 알 수 없는 상태 배지 {bad[:3]}")
    if shots and lang == "ko" and country == "cn":
        page.locator('#spotList .spot[data-id="wall"]').scroll_into_view_if_needed()
        page.wait_for_timeout(250)
        page.screenshot(path=str(DL / f"v2200_04_list_{'mobile' if mobile else 'pc'}.png"))
    if shots and lang == "ko" and country == "jp" and not mobile:
        page.locator('#spotList .spot[data-id="ishin"]').scroll_into_view_if_needed()
        page.wait_for_timeout(250)
        page.screenshot(path=str(DL / "v2200_04_list_jp_pc.png"))
    if shots and lang == "en" and country == "cn" and not mobile:
        page.locator('#spotList .spot[data-id="wall"]').scroll_into_view_if_needed()
        page.wait_for_timeout(250)
        page.screenshot(path=str(DL / "v2200_en_04_list_cn_pc.png"))

    # C-1. 🔎 검색 결과(qrow) — 같은 짧은 배지
    page.click("#fabSearch")
    page.wait_for_timeout(220)
    page.fill("#search", SEARCH[(lang, country)]["hit"][0])
    page.wait_for_timeout(380)
    rows = page.evaluate(SEARCH_JS)
    hit_id = SEARCH[(lang, country)]["hit"][1]
    hit = next((r for r in rows if r["id"] == hit_id), None)
    check(hit is not None, f"[{tag}] C1: 검색 결과에 {hit_id} 없음 {[r['id'] for r in rows][:5]}")
    if hit:
        check(hit["badge"] == L[expect[hit_id][0]] and hit["badgeInName"],
              f"[{tag}] C1: 검색 결과 {hit_id} 상태 배지 {hit}")
    if shots and lang == "ko" and country == "cn" and not mobile:
        page.screenshot(path=str(DL / "v2200_search_pc.png"))
    if shots and lang == "en" and country == "cn" and not mobile:
        page.screenshot(path=str(DL / "v2200_en_search_pc.png"))
    page.fill("#search", SEARCH[(lang, country)]["miss"][0])
    page.wait_for_timeout(380)
    rows2 = page.evaluate(SEARCH_JS)
    miss_id = SEARCH[(lang, country)]["miss"][1]
    miss = next((r for r in rows2 if r["id"] == miss_id), None)
    check(miss is not None, f"[{tag}] C1: 검색 결과에 {miss_id} 없음")
    if miss:
        check(not miss["badge"], f"[{tag}] C1: 상태 없는 {miss_id} 검색 결과에 배지 {miss}")
    page.click("#qClose")
    page.wait_for_timeout(350)
    if page.locator("#grpBtns [data-grp=open]").count():
        page.click("#grpBtns [data-grp=open]")
        page.wait_for_timeout(320)

    # D. 상세 팝업 — 제목 옆 상태 배지 + 날짜·사유, 본문 맨 위 안내 상자
    for i, pid in enumerate(DETAIL[country]["hit"]):
        open_place(page, pid)
        dlg = page.evaluate(DIALOG_JS)
        kind = expect[pid][0]
        tx = expect_txt[lang][pid]
        check(dlg.get("open"), f"[{tag}] D: {pid} 상세가 안 열렸다")
        if dlg.get("open"):
            check(dlg.get("head") and dlg.get("badge") == L[kind],
                  f"[{tag}] D: {pid} 제목 옆 상태 배지 {dlg.get('badge')!r} != {L[kind]!r}")
            check(dlg.get("tx") == tx, f"[{tag}] D: {pid} 제목 옆 사유 {dlg.get('tx')!r} != {tx!r}")
            check(f"st-{kind}" in (dlg.get("headCls") or "") and kind in (dlg.get("badgeCls") or ""),
                  f"[{tag}] D: {pid} 상태 클래스 {dlg.get('headCls')!r}/{dlg.get('badgeCls')!r}")
            check(dlg.get("call"), f"[{tag}] D: {pid} 상단 안내 상자 없음")
            check(dlg.get("callBadge") == L[kind], f"[{tag}] D: {pid} 상자 배지 {dlg.get('callBadge')!r}")
            check(dlg.get("callTx") == tx, f"[{tag}] D: {pid} 상자 사유 {dlg.get('callTx')!r}")
            check("2027-01-02" in (dlg.get("callMeta") or ""), f"[{tag}] D: {pid} 확인일 없음 {dlg.get('callMeta')!r}")
            check("st-call" in (dlg.get("firstCls") or ""), f"[{tag}] D: {pid} 안내 상자가 본문 맨 위가 아니다 {dlg.get('firstCls')!r}")
            # 제목(h3)과 ✕ 닫기 버튼 겹침 0 · h3 안에 들어옴
            rh, rx, r3 = dlg.get("rHead"), dlg.get("rX"), dlg.get("rH3")
            check(rh and r3 and rh["l"] >= r3["l"] - 1 and rh["r"] <= r3["r"] + 1 and rh["b"] <= r3["b"] + 1,
                  f"[{tag}] D: {pid} 상태 줄이 제목 범위 밖 {rh} vs {r3}")
            check(rh and rx and (rh["r"] <= rx["l"] + 1 or rh["t"] >= rx["b"] - 0.5),
                  f"[{tag}] D: {pid} 상태 줄이 ✕ 버튼과 겹친다 {rh} vs {rx}")
            rn = dlg.get("rName")
            if not mobile and lang == "ko" and country == "cn" and pid == "wall" and rn and rh:
                # PC: 짧은 제목(시안 성벽)은 제목 옆 같은 줄
                diff = abs((rn["t"] + rn["b"]) / 2 - (rh["t"] + rh["b"]) / 2)
                check(diff < 16, f"[{tag}] D: PC에서 제목과 상태 줄이 다른 줄 (diff={diff:.1f})")
            if mobile and rn and rh:
                # 모바일: 제목 아래 줄로 깔끔히 wrap (제목 오른쪽이나 ✕ 옆으로 삐져나가지 않음)
                check(rh["t"] >= rn["t"] and rh["r"] <= r3["r"] + 1,
                      f"[{tag}] D: 모바일 상태 줄 배치 {rh} / name {rn}")
            check(dlg.get("docOv", 1) <= 0, f"[{tag}] D: {pid} 문서 가로 넘침 {dlg.get('docOv')}")
            check(dlg.get("bodyOv", 1) <= 0, f"[{tag}] D: {pid} 상세 본문 가로 넘침 {dlg.get('bodyOv')}")
            check(dlg.get("name") and len(dlg.get("name")) > 0, f"[{tag}] D: {pid} 제목 이름 없음")
        if shots:
            if lang == "ko" and country == "cn" and pid == "wall":
                page.screenshot(path=str(DL / f"v2200_detail_wall_{'mobile' if mobile else 'pc'}.png"))
            elif lang == "en" and country == "cn" and pid == "wall":
                page.screenshot(path=str(DL / f"v2200_en_detail_wall_{'mobile' if mobile else 'pc'}.png"))
            elif lang == "ko" and country == "cn" and pid == "xym" and mobile:
                page.screenshot(path=str(DL / "v2200_detail_xym_mobile.png"))
            elif lang == "en" and country == "cn" and pid == "xym" and mobile:
                page.screenshot(path=str(DL / "v2200_en_detail_xym_mobile.png"))
            elif lang == "ko" and country == "jp" and pid == "ishin":
                page.screenshot(path=str(DL / f"v2200_detail_ishin_{'mobile' if mobile else 'pc'}.png"))
            elif lang == "en" and country == "jp" and pid == "ishin" and not mobile:
                page.screenshot(path=str(DL / "v2200_en_detail_ishin_pc.png"))
            elif lang == "ko" and country == "jp" and pid == "saraku" and not mobile:
                page.screenshot(path=str(DL / "v2200_detail_saraku_pc.png"))
            elif lang == "ko" and country == "jp" and pid == "kg-shiroyama-hotel" and not mobile:
                page.screenshot(path=str(DL / "v2200_detail_shiroyama_pc.png"))
        close_dlg(page)
    # 상태 없는 곳 — 제목 옆 배지·안내 상자 없음, 사진이 본문 맨 위(회귀)
    npid = DETAIL[country]["normal"]
    open_place(page, npid)
    dn = page.evaluate(DIALOG_JS)
    check(dn.get("open") and not dn.get("head") and not dn.get("call"),
          f"[{tag}] D: 상태 없는 {npid} 에 상태 배지·상자 {dn.get('badge')!r}/{dn.get('call')}")
    check("ph" in (dn.get("firstCls") or "").split(), f"[{tag}] D: 상태 없는 {npid} 사진이 본문 맨 위가 아니다 {dn.get('firstCls')!r}")
    close_dlg(page)

    # C-2. 05 코스 플래너(planitem)
    for pid in (PLAN[country]["hit"], PLAN[country]["normal"]):
        page.locator(f'#spotList .spot[data-id="{pid}"] [data-sel]').first.click()
        page.wait_for_timeout(260)
    page.click("#tab-5")
    page.wait_for_selector("#planOut .planitem", timeout=20000)
    page.wait_for_timeout(320)
    pl = page.evaluate(PLAN_JS, [PLAN[country]["hit"], PLAN[country]["normal"]])
    check(pl.get(PLAN[country]["hit"]) == L[expect[PLAN[country]["hit"]][0]],
          f"[{tag}] C2: 코스 {PLAN[country]['hit']} 상태 배지 {pl}")
    check(pl.get(PLAN[country]["normal"]) == "", f"[{tag}] C2: 코스 상태 없는 곳 배지 {pl}")
    if shots and lang == "ko" and not mobile:
        page.locator("#planOut .planitem").first.scroll_into_view_if_needed()
        page.wait_for_timeout(200)
        page.screenshot(path=str(DL / f"v2200_plan_{country}_pc.png"))
    if shots and lang == "en" and country == "cn" and not mobile:
        page.locator("#planOut .planitem").first.scroll_into_view_if_needed()
        page.wait_for_timeout(200)
        page.screenshot(path=str(DL / "v2200_en_plan_pc.png"))

    # C-3. 06 동선 지도 칩(mpChips)
    page.click("#tab-6")
    page.wait_for_selector("#mpChips [data-pin-chip]", timeout=30000)
    page.wait_for_timeout(800)
    ch_ids = [PLAN[country]["hit"], PLAN[country]["normal"]]
    ch = page.evaluate(CHIP_JS, ch_ids)
    for pid in ch_ids:
        check(ch.get(pid) is not None, f"[{tag}] C3: 06 지도 칩에 {pid} 없음")
    check((ch.get(ch_ids[0]) or {}).get("badge") == L[expect[ch_ids[0]][0]],
          f"[{tag}] C3: 지도 칩 {ch_ids[0]} 상태 배지 {ch.get(ch_ids[0])}")
    check((ch.get(ch_ids[1]) or {}).get("badge") == "", f"[{tag}] C3: 지도 칩 상태 없는 곳 배지 {ch.get(ch_ids[1])}")
    check(all((c or {}).get("inside", True) for c in ch.values()), f"[{tag}] C3: 지도 칩 배지가 칩 밖 {ch}")
    if shots and lang == "ko" and not mobile:
        page.locator("#mpChips").scroll_into_view_if_needed()
        page.wait_for_timeout(250)
        page.screenshot(path=str(DL / f"v2200_map_{country}_pc.png"))
    if shots and lang == "en" and country == "cn" and not mobile:
        page.locator("#mpChips").scroll_into_view_if_needed()
        page.wait_for_timeout(250)
        page.screenshot(path=str(DL / "v2200_en_map_pc.png"))

    # E. 넘침·에러
    ov = page.evaluate("() => document.documentElement.scrollWidth - innerWidth")
    check(ov <= 0, f"[{tag}] E: 가로 넘침 {ov}px")
    check(len(errs) == 0, f"[{tag}] E: 콘솔·페이지 에러 {errs[:3]}")
    ctx.close()


def main() -> int:
    shots = "--shots" in sys.argv
    data_checks()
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
            for lang, path in PAGES:
                for country in COUNTRIES:
                    for vname, vp, mobile in VIEWS:
                        run(b, port, lang, path, country, vname, vp, mobile, shots)
            b.close()
    finally:
        httpd.shutdown()
        httpd.server_close()

    for ln in LOG:
        print(" ", ln)
    if FAILS:
        print(f"FAIL — {CHECKS} checks, {len(FAILS)} failed")
        for f in FAILS[:80]:
            print(" -", f)
        return 1
    print(f"OK — v2.20.0 폐업·휴관·변경 상태 배지 + 상세 제목 옆 날짜·사유 ({CHECKS} checks, 0 failed)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
