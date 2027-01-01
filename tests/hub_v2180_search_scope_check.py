#!/usr/bin/env python3
"""필드노트 v2.18.0 — 검색 범위 토글(전체 / 장소검색 (검색 단어)) + 확인/취소 검색 팝업.

동만 님 요청: "장소검색을 입력시 장소검색에 따라 조회 결과가 달라짐. 티켓체험고르기 및
동선지도 등에 조건을 추가해줘 전체/장소검색(검색 단어). 검색위치 중 맨위"
확정 규칙(#39130):
  · 전체를 누르면 — 검색어와 상관없이 전체가 적용(검색 필터 미적용). 이전 검색어는 버리지 않고
    「장소검색 (이전 검색어)」 칩에 그대로 남긴다.
  · 장소검색 (검색 단어) 버튼을 누르면 — 이전 검색어가 있으면 즉시 그 검색어로 필터를 재적용하고,
    이전 단어가 그대로 적힌 검색 팝업을 함께 띄운다.
    팝업에서 수정 후 「확인」 → 수정한 내용으로 즉시 적용 + 팝업 닫힘.
    「취소」/× 로 닫으면 → 방금 재적용된 이전 검색어 필터가 그대로 유지된다.
    이전 검색어가 비어 있으면 빈 입력창의 팝업이 열리고, 확인 시 적용(빈 값으로 확인하면 전체 유지).

확인 항목 (한/영 × 중국/일본 × PC 1440 / 모바일 390 = 8조합)
  A. 04 맨 위 #qScope04 (상위 카테고리 칩·보기 기준보다 위) · 06 맨 위 #qScopeMap (#mpGroups 보다 위) ·
     검색 팝업 맨 위 #qScopeDock. 05 코스 플래너에는 없음.
     검색어 없음: 「전체」 눌림 + 「장소검색 (검색어 없음)」.
  B. 전역 🔎 검색 팝업 — 입력하는 동안 바로 미리 보기(기존 UX 유지), 「확인」으로 저장·적용.
     입력만 한 동안에는 저장되지 않는다.
  C. 「전체」 클릭 → 목록·건수·지도가 전부 전체 기준(검색어 미적용), 이전 검색어는 칩·입력창에 유지,
     「검색어 미적용」 안내 + 검색창 흐림.
  D. 「장소검색 (이전 단어)」 클릭 → 즉시 이전 단어로 재적용 + 이전 단어가 적힌 팝업 자동 오픈.
     수정만 하고 「취소」 → 직전 재적용된 이전 단어 필터 유지, 입력창도 이전 단어로 복원.
  E. 다시 「장소검색」 → 팝업(이전 단어) → 수정 후 「확인」 → 수정한 단어로 적용 + 팝업 닫힘.
     팝업의 × 는 초안만 지우고(적용 중 검색어 유지), 빈 값으로 확인하면 전체로 돌아간다.
  F. 검색어 없음 칩 클릭 → 빈 입력창 팝업 → 입력 후 확인(또는 Enter)으로 적용.
  G. 보통 팝업에서 「취소」 → 입력 중이던 미리보기를 버리고 직전 적용 상태로 복원.
     「04 탭에서 N곳 보기」(#qGo) → 그 검색어로 좁힌 04 탭.
  H. 06 동선 지도에서 전체/장소검색 전환 시 핀·칩 목록·건수 전환, 장소검색으로 적용한 새 단어가
     지도에 반영. 탭 간 같은 검색 범위를 공유, 새로고침 유지.
  I. 긴 검색어 말줄임·가로 넘침 0, 콘솔·페이지 에러 0.

    python3 tests/hub_v2180_search_scope_check.py           # 검사만
    python3 tests/hub_v2180_search_scope_check.py --shots   # + downloads/v2180_*.png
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
DL = Path("/workspace/downloads")

PAGES = [
    ("ko", "cn", "/apps/global/"),
    ("ko", "jp", "/apps/global/?c=jp"),
    ("en", "cn", "/en/apps/global/"),
    ("en", "jp", "/en/apps/global/?c=jp"),
]
VIEWS = [("PC", {"width": 1440, "height": 900}, False), ("M", {"width": 390, "height": 844}, True)]

# 검색어 2종 — 기본 도시(중국 시안 · 일본 가고시마) 안에서 각각 다른 수의 결과가 나오는 단어
TERMS = {
    ("ko", "cn"): ("전망대", "성벽"),
    ("ko", "jp"): ("전망대", "박물관"),
    ("en", "cn"): ("castle", "wall"),
    ("en", "jp"): ("observatory", "museum"),
}

L = {
    "ko": {"scope": "검색 범위", "all": "전체", "search": lambda q: f"장소검색 ({q})",
           "empty": "장소검색 (검색어 없음)", "off": "검색어 미적용",
           "count": lambda n, m: f"{n:,} / {m:,}곳", "found": lambda n: f"{n:,}곳이 맞습니다.",
           "apply": "확인", "cancel": "취소", "draft": "확인"},
    "en": {"scope": "Search scope", "all": "All", "search": lambda q: f"Search ({q})",
           "empty": "Search (no keyword)", "off": "Keyword not applied",
           "count": lambda n, m: f"{n:,} of {m:,} places", "found": lambda n: f"{n:,} matches.",
           "apply": "Apply", "cancel": "Cancel", "draft": "Apply"},
}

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
        elif "tile.openstreetmap.org" in u:
            route.abort()
        else:
            route.fulfill(body="", content_type="application/javascript",
                          headers={"access-control-allow-origin": "*"})
    ctx.route("**/*", handler)


# ---------------------------------------------------------------- expected data

def _hay(p: dict) -> str:
    tags = p.get("tags") or []
    tags = " ".join((",".join(map(str, x)) if isinstance(x, list) else str(x)) for x in tags)
    parts = [p.get("name"), p.get("local"), p.get("desc"), p.get("tip"), p.get("area"), p.get("cat"),
             tags, p.get("priceNote")]
    return " ".join("" if x is None else str(x) for x in parts).lower()


def _hits(pool, term):
    words = term.lower().split()
    return [p for p in pool if all(w in _hay(p) for w in words)]


def expected(lang: str, country: str, term1: str, term2: str) -> dict:
    d = json.loads((ROOT / "assets" / "hub" / "data" / f"{lang}-{country}.json").read_text(encoding="utf-8"))
    city = d["cities"][0]["key"]
    pool = [p for p in d["places"] if p.get("city") == city]
    h1 = _hits(pool, term1)
    h2 = _hits(pool, term2)
    coords = lambda lst: sum(1 for p in lst if p.get("lat") and p.get("lon"))
    return {"total": len(pool), "h1": len(h1), "h2": len(h2),
            "total_pins": coords(pool), "p1": coords(h1), "p2": coords(h2), "city": city}


# ---------------------------------------------------------------- page probe

STATE_JS = """() => {
  const txt = el => el ? (el.innerText || el.textContent || '').replace(/\\s+/g, ' ').trim() : '';
  const q = sel => document.querySelector(sel);
  const chip = (root, scope) => {
    const el = root ? root.querySelector('[data-qscope="' + scope + '"]') : null;
    if (!el) return null;
    return {text: txt(el), pressed: el.getAttribute('aria-pressed'), cls: el.className,
            hasSl: !!el.querySelector('.qsl')};
  };
  const bar = sel => {
    const el = q(sel);
    if (!el) return null;
    const r = el.getBoundingClientRect();
    return {text: txt(el), cls: el.className, visible: r.width > 0 && r.height > 0,
            top: Math.round(r.top), bottom: Math.round(r.bottom), left: Math.round(r.left), right: Math.round(r.right),
            w: Math.round(r.width), overflow: el.scrollWidth - el.clientWidth,
            all: chip(el, 'all'), search: chip(el, 'search'),
            note: txt(el.querySelector('.qnote')), hasNote: !!el.querySelector('.qnote'),
            label: txt(el.querySelector('.qslabel'))};
  };
  const cnt = sel => { const t = txt(q(sel)); const m = t.match(/[\\d,]+/); return {text: t, n: m ? parseInt(m[0].replace(/,/g, ''), 10) : null}; };
  const a = q('#qScope04'), b = q('#groupChips');
  const m = q('#qScopeMap'), mg = q('#mpGroups');
  const p = q('#qPanel');
  return {
    b04: bar('#qScope04'), bMap: bar('#qScopeMap'), bDock: bar('#qScopeDock'),
    above04: !!(a && b && (a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING)),
    aboveMap: !!(m && mg && (m.compareDocumentPosition(mg) & Node.DOCUMENT_POSITION_FOLLOWING)),
    dockFirst: !!(p && p.firstElementChild && p.firstElementChild.id === 'qScopeDock'),
    spots: document.querySelectorAll('#spotList .spot').length,
    spotCount: cnt('#spotCount'),
    mapCount: cnt('#mpSpotCount'),
    pins: document.querySelectorAll('#mpStage .pin').length,
    mchips: document.querySelectorAll('#mpChips .chip').length,
    searchVal: q('#search') ? q('#search').value : null,
    dockHidden: p ? !!p.hidden : null,
    mode: p ? p.getAttribute('data-mode') : null,
    applyText: txt(q('#qApply')), cancelText: txt(q('#qClose')),
    applyAttn: !!(q('#qApply') && q('#qApply').classList.contains('attn')),
    draftHidden: q('#qDraftHint') ? !!q('#qDraftHint').hidden : null,
    draftText: txt(q('#qDraftHint')),
    findboxOff: !!(q('.qpanel .findbox') && q('.qpanel .findbox').classList.contains('q-off')),
    qcount: txt(q('#qResults .qcount')),
    qcountOff: !!(q('#qResults .qcount') && q('#qResults .qcount').classList.contains('qcnt-off')),
    qrows: document.querySelectorAll('#qResults .qrow').length,
    active: document.activeElement ? document.activeElement.id : '',
    docOverflow: document.documentElement.scrollWidth - innerWidth,
    planBars: document.querySelectorAll('#panel-5 [data-qscope]').length,
    allBars: document.querySelectorAll('.qscope').length
  };
}"""


def digits_after(text: str, label: str) -> str:
    return re.sub(r"\D", "", text.replace(label, ""))


def read_state(page, lang, country):
    st = page.evaluate(STATE_JS)
    kq, ks = f"fn.hub.{country}.{lang}.q", f"fn.hub.{country}.{lang}.qScope"
    st["localQ"] = page.evaluate("(k) => localStorage.getItem(k)", kq)
    st["localScope"] = page.evaluate("(k) => localStorage.getItem(k)", ks)
    return st


# ---------------------------------------------------------------- flow

def run(browser, port, lang, country, path, vname, vp, mobile, shots):
    tag = f"{lang}/{country}/{vname}"
    lg = L[lang]
    term1, term2 = TERMS[(lang, country)]
    lab1, lab2 = lg["search"](term1), lg["search"](term2)
    exp = expected(lang, country, term1, term2)
    T, H1, H2 = exp["total"], exp["h1"], exp["h2"]
    check(0 < H1 < T and 0 < H2 < T and H1 != H2, f"[{tag}] 준비: 검색어 기대값 이상 {exp}")
    base = f"http://127.0.0.1:{port}"
    url = base + path + ("&" if "?" in path else "?") + "t=4&v=2"
    ctx = browser.new_context(viewport=vp, is_mobile=mobile, has_touch=mobile,
                              locale="ko-KR" if lang == "ko" else "en-US")
    serve_offline(ctx)
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append("pageerror: " + str(e)))
    page.on("console", lambda m: errs.append("console: " + m.text) if m.type == "error" else None)
    page.goto(url, wait_until="load")
    page.wait_for_selector("#spotList details.spot-group", timeout=30000)
    page.wait_for_timeout(500)

    # A. 04·06·팝업 맨 위 검색 범위 줄 — 검색어 없음 상태
    st = read_state(page, lang, country)
    b = st["b04"]
    check(b is not None, f"[{tag}] A: #qScope04 가 없다")
    if not b:
        ctx.close(); return
    check(st["above04"], f"[{tag}] A: #qScope04 가 #groupChips 보다 위에 있지 않다")
    check(st["aboveMap"], f"[{tag}] A: #qScopeMap 이 #mpGroups 보다 위에 있지 않다")
    check(st["dockFirst"], f"[{tag}] A: 검색 팝업 맨 위에 #qScopeDock 이 없다")
    check(b["label"] == lg["scope"] and st["b04"]["label"] == lg["scope"], f"[{tag}] A: 라벨 {b['label']!r}")
    check(b["all"] and b["all"]["pressed"] == "true", f"[{tag}] A: 검색어 없을 때 「전체」가 눌려 있지 않다 {b['all']}")
    check(lg["all"] in b["all"]["text"], f"[{tag}] A: 전체 칩 문구 {b['all']['text']!r}")
    check(b["search"] and b["search"]["pressed"] == "false", f"[{tag}] A: 검색어 없을 때 장소검색 칩이 눌려 있다")
    check(b["search"] and lg["empty"] in b["search"]["text"] and "sc-empty" in b["search"]["cls"], f"[{tag}] A: 빈 검색어 칩 {b['search']}")
    check(not b["hasNote"], f"[{tag}] A: 검색어 없는데 미적용 안내가 떴다")
    check(st["spots"] == T and st["spotCount"]["n"] == T, f"[{tag}] A: 초기 카드 {st['spots']} / {T}")
    check(st["spotCount"]["text"] == lg["count"](T, T), f"[{tag}] A: spotCount 문구 {st['spotCount']['text']!r}")
    check(st["allBars"] == 3, f"[{tag}] A: 검색 범위 줄이 3곳(04·06·팝업)이 아니다 {st['allBars']}")
    check(st["planBars"] == 0, f"[{tag}] A: 05 코스 플래너에 검색 범위 칩이 생겼다 {st['planBars']}")
    check(st["applyText"] == lg["apply"] and st["cancelText"] == lg["cancel"], f"[{tag}] A: 팝업 버튼 {st['applyText']!r}/{st['cancelText']!r}")
    check(st["docOverflow"] <= 0, f"[{tag}] A: 가로 넘침 {st['docOverflow']}px")
    if shots and lang == "ko" and country == "cn":
        page.screenshot(path=str(DL / f"v2180_04_initial_{'mobile' if mobile else 'pc'}.png"))

    # B. 전역 🔎 검색 팝업 — 입력 중 미리 보기(기존 UX), 「확인」으로 저장·적용
    page.click("#fabSearch")
    page.wait_for_timeout(200)
    st = read_state(page, lang, country)
    check(st["dockHidden"] is False and st["mode"] == "live", f"[{tag}] B: 팝업 열기/live 모드 {st['dockHidden']}/{st['mode']}")
    check(st["active"] == "search" and st["searchVal"] == "", f"[{tag}] B: 팝업 열 때 포커스·빈 입력 {st['active']!r}/{st['searchVal']!r}")
    page.fill("#search", term1)
    page.wait_for_timeout(450)
    st = read_state(page, lang, country)
    b = st["b04"]
    check(b["search"]["pressed"] == "true" and lab1 in b["search"]["text"], f"[{tag}] B: 입력 중 미리보기 칩 {b['search']}")
    check(st["spots"] == H1 and st["spotCount"]["n"] == H1, f"[{tag}] B: 입력 중 미리보기 카드 {st['spots']} / {H1}")
    check(digits_after(b["search"]["text"], lab1) == str(H1), f"[{tag}] B: 검색 칩 건수 {b['search']['text']!r} != {H1}")
    check(st["localQ"] in (None, "") and st["localScope"] in (None, ""), f"[{tag}] B: 확인 전에 저장됐다 {st['localQ']!r}/{st['localScope']!r}")
    check(st["qcount"].startswith(lg["found"](H1)) and not st["qcountOff"], f"[{tag}] B: 팝업 결과 수 {st['qcount']!r}")
    check(st["draftHidden"] is True, f"[{tag}] B: live 모드에서 초안 안내가 떴다")
    if shots and lang == "ko" and country == "cn":
        page.screenshot(path=str(DL / f"v2180_04_search_{'mobile' if mobile else 'pc'}.png"))
        if mobile:
            page.screenshot(path=str(DL / "v2180_dock_search_mobile.png"))
    if shots and lang == "en" and country == "cn" and not mobile:
        page.screenshot(path=str(DL / "v2180_en_search_pc.png"))
    page.click("#qApply")
    page.wait_for_timeout(450)
    st = read_state(page, lang, country)
    b = st["b04"]
    check(st["dockHidden"] is True, f"[{tag}] B: 확인 후 팝업이 닫히지 않았다")
    check(st["localQ"] == term1 and st["localScope"] == "search", f"[{tag}] B: 확인 후 저장값 q={st['localQ']!r} qScope={st['localScope']!r}")
    check(st["spots"] == H1 and st["spotCount"]["text"] == lg["count"](H1, T), f"[{tag}] B: 확인 후 카드 {st['spots']} / 문구 {st['spotCount']['text']!r}")
    check(b["search"]["pressed"] == "true" and b["all"]["pressed"] == "false", f"[{tag}] B: 확인 후 칩 상태")
    check(digits_after(b["all"]["text"], lg["all"]) == str(T), f"[{tag}] B: 전체 칩 건수 {b['all']['text']!r} != {T}")

    # C. 「전체」 — 검색어와 상관없이 전체 적용, 이전 검색어는 칩·입력창에 그대로
    page.click("#qScope04 [data-qscope=all]")
    page.wait_for_timeout(450)
    st = read_state(page, lang, country)
    b = st["b04"]
    check(b["all"]["pressed"] == "true" and b["search"]["pressed"] == "false", f"[{tag}] C: 전체 클릭 후 칩 상태 {b['all']} / {b['search']}")
    check(st["spots"] == T and st["spotCount"]["n"] == T, f"[{tag}] C: 전체 클릭 후 카드 {st['spots']} != {T}")
    check(st["searchVal"] == term1 and st["localQ"] == term1, f"[{tag}] C: 이전 검색어 유지 실패 {st['searchVal']!r}/{st['localQ']!r}")
    check(st["localScope"] == "all", f"[{tag}] C: qScope 저장값 {st['localScope']!r}")
    check(lab1 in b["search"]["text"], f"[{tag}] C: 전체 상태에서도 이전 검색어 칩 라벨 유지 {b['search']['text']!r}")
    check(b["hasNote"] and lg["off"] in b["note"] and "off" in b["cls"], f"[{tag}] C: 미적용 안내 {b['note']!r} / {b['cls']!r}")
    check(st["findboxOff"], f"[{tag}] C: 미적용인데 검색창이 흐려지지 않았다")
    check(st["bMap"]["all"]["pressed"] == "true" and st["bMap"]["hasNote"], f"[{tag}] C: 06 지도 칩이 함께 전체로 바뀌지 않았다")
    check(st["bDock"]["hasNote"] and st["bDock"]["all"]["pressed"] == "true", f"[{tag}] C: 팝업 칩 상태")
    check(st["docOverflow"] <= 0, f"[{tag}] C: 가로 넘침 {st['docOverflow']}px")
    if shots and lang == "ko" and country == "cn":
        page.screenshot(path=str(DL / f"v2180_04_all_{'mobile' if mobile else 'pc'}.png"))

    # D. 「장소검색 (이전 단어)」 — 즉시 재적용 + 이전 단어가 적힌 팝업 자동 오픈, 수정→취소 시 이전 단어 유지
    page.click("#qScope04 [data-qscope=search]")
    page.wait_for_timeout(450)
    st = read_state(page, lang, country)
    b = st["b04"]
    check(st["spots"] == H1 and st["spotCount"]["n"] == H1, f"[{tag}] D: 장소검색 클릭 즉시 재적용 카드 {st['spots']} != {H1}")
    check(b["search"]["pressed"] == "true" and st["localScope"] == "search", f"[{tag}] D: 재적용 칩/저장값 {b['search']} / {st['localScope']!r}")
    check(st["dockHidden"] is False and st["mode"] == "scope", f"[{tag}] D: 검색 팝업 자동 오픈/mode {st['dockHidden']}/{st['mode']}")
    check(st["searchVal"] == term1 and st["active"] == "search", f"[{tag}] D: 팝업 입력창에 이전 단어 {st['searchVal']!r} focus={st['active']!r}")
    check(st["draftHidden"] is True, f"[{tag}] D: 수정 전인데 초안 안내가 떴다")
    if shots and lang == "ko" and country == "cn":
        page.screenshot(path=str(DL / f"v2180_scope_popup_{'mobile' if mobile else 'pc'}.png"))
    page.fill("#search", term2)
    page.wait_for_timeout(350)
    st = read_state(page, lang, country)
    b = st["b04"]
    check(st["spots"] == H1, f"[{tag}] D: 확인 전인데 수정한 단어가 적용됐다 {st['spots']} != {H1}")
    check(lab1 in b["search"]["text"] and b["search"]["pressed"] == "true", f"[{tag}] D: 확인 전 칩이 바뀌었다 {b['search']!r}")
    check(st["draftHidden"] is False and lg["draft"] in st["draftText"], f"[{tag}] D: 초안 안내 {st['draftText']!r}")
    check(st["applyAttn"], f"[{tag}] D: 초안 수정 시 확인 버튼 강조 없음")
    check(st["qcount"].startswith(lg["found"](H1)), f"[{tag}] D: 초안 입력 중 팝업 결과는 적용 중 검색어 기준 {st['qcount']!r}")
    if shots and lang == "ko" and country == "cn" and not mobile:
        page.screenshot(path=str(DL / "v2180_scope_draft_pc.png"))
    page.click("#qClose")
    page.wait_for_timeout(350)
    st = read_state(page, lang, country)
    b = st["b04"]
    check(st["dockHidden"] is True, f"[{tag}] D: 취소 후 팝업이 닫히지 않았다")
    check(st["spots"] == H1 and st["spotCount"]["n"] == H1, f"[{tag}] D: 취소 후 이전 검색어 필터 유지 실패 {st['spots']} != {H1}")
    check(lab1 in b["search"]["text"] and b["search"]["pressed"] == "true", f"[{tag}] D: 취소 후 칩 {b['search']!r}")
    check(st["searchVal"] == term1 and st["localQ"] == term1 and st["localScope"] == "search", f"[{tag}] D: 취소 후 검색어/저장값 {st['searchVal']!r}/{st['localQ']!r}/{st['localScope']!r}")
    check(st["draftHidden"] is True, f"[{tag}] D: 취소 후 초안 안내가 남았다")

    # E. 다시 「장소검색」 → 팝업(이전 단어) → 수정 후 「확인」 → 수정 단어로 적용 + 닫힘
    page.click("#qScope04 [data-qscope=search]")
    page.wait_for_timeout(350)
    st = read_state(page, lang, country)
    check(st["dockHidden"] is False and st["searchVal"] == term1, f"[{tag}] E: 다시 연 팝업 입력값 {st['searchVal']!r}")
    page.fill("#search", term2)
    page.wait_for_timeout(250)
    page.click("#qApply")
    page.wait_for_timeout(450)
    st = read_state(page, lang, country)
    b = st["b04"]
    check(st["dockHidden"] is True, f"[{tag}] E: 확인 후 팝업이 닫히지 않았다")
    check(st["spots"] == H2 and st["spotCount"]["n"] == H2 and st["spotCount"]["text"] == lg["count"](H2, T), f"[{tag}] E: 확인 후 카드 {st['spots']} != {H2}")
    check(lab2 in b["search"]["text"] and b["search"]["pressed"] == "true", f"[{tag}] E: 확인 후 칩 {b['search']!r}")
    check(digits_after(b["search"]["text"], lab2) == str(H2), f"[{tag}] E: 확인 후 검색 칩 건수 {b['search']['text']!r}")
    check(st["localQ"] == term2 and st["localScope"] == "search", f"[{tag}] E: 확인 후 저장값 {st['localQ']!r}/{st['localScope']!r}")
    check(st["qcount"].startswith(lg["found"](H2)) and not st["qcountOff"], f"[{tag}] E: 팝업 결과 수 {st['qcount']!r}")
    check(st["searchVal"] == term2, f"[{tag}] E: 확정 후 입력값 {st['searchVal']!r}")

    # E-2. 팝업의 × 는 초안만 지운다 → 빈 값으로 확인하면 전체 유지
    page.click("#qScope04 [data-qscope=search]")
    page.wait_for_timeout(350)
    page.fill("#search", term1)
    page.wait_for_timeout(200)
    page.click("#searchClear")
    page.wait_for_timeout(300)
    st = read_state(page, lang, country)
    check(st["searchVal"] == "", f"[{tag}] E2: × 후 입력값 {st['searchVal']!r}")
    check(st["spots"] == H2, f"[{tag}] E2: × 로 초안만 지웠는데 적용 결과가 바뀌었다 {st['spots']} != {H2}")
    check(st["draftHidden"] is False, f"[{tag}] E2: × 후 초안 안내가 없다")
    page.click("#qApply")
    page.wait_for_timeout(450)
    st = read_state(page, lang, country)
    b = st["b04"]
    check(st["dockHidden"] is True and st["spots"] == T, f"[{tag}] E2: 빈 값 확인 후 전체 유지 {st['spots']} != {T}")
    check(b["all"]["pressed"] == "true" and lg["empty"] in b["search"]["text"], f"[{tag}] E2: 빈 값 확인 후 칩 {b['all']} / {b['search']}")
    check(st["localQ"] == "" and st["localScope"] == "all", f"[{tag}] E2: 빈 값 확인 저장값 {st['localQ']!r}/{st['localScope']!r}")

    # F. 검색어 없음 칩 → 빈 입력창 팝업 → 입력 후 Enter(확인)로 적용
    page.click("#qScope04 [data-qscope=search]")
    page.wait_for_timeout(300)
    st = read_state(page, lang, country)
    check(st["dockHidden"] is False and st["searchVal"] == "" and st["mode"] == "scope", f"[{tag}] F: 빈 입력창 팝업 {st['dockHidden']}/{st['searchVal']!r}/{st['mode']}")
    check(st["spots"] == T, f"[{tag}] F: 빈 팝업에서 결과가 바뀌었다 {st['spots']}")
    page.fill("#search", term1)
    page.wait_for_timeout(200)
    st = read_state(page, lang, country)
    check(st["spots"] == T, f"[{tag}] F: 확인 전 입력이 적용됐다 {st['spots']}")
    page.press("#search", "Enter")
    page.wait_for_timeout(450)
    st = read_state(page, lang, country)
    check(st["dockHidden"] is True and st["spots"] == H1 and st["localQ"] == term1, f"[{tag}] F: Enter 확인 후 {st['spots']}/{st['localQ']!r}")
    check(lab1 in st["b04"]["search"]["text"] and st["b04"]["search"]["pressed"] == "true", f"[{tag}] F: Enter 확인 후 칩 {st['b04']['search']!r}")

    # G. 보통 팝업의 「취소」는 미리보기를 버리고 직전 적용 상태 복원 / #qGo 는 그 검색어로 04 탭
    page.click("#fabSearch")
    page.wait_for_timeout(200)
    page.fill("#search", term2)
    page.wait_for_timeout(350)
    st = read_state(page, lang, country)
    check(st["spots"] == H2, f"[{tag}] G: live 미리보기 {st['spots']} != {H2}")
    page.click("#qClose")
    page.wait_for_timeout(400)
    st = read_state(page, lang, country)
    check(st["dockHidden"] is True and st["spots"] == H1, f"[{tag}] G: 취소 후 직전 적용 복원 실패 {st['spots']} != {H1}")
    check(lab1 in st["b04"]["search"]["text"] and st["localQ"] == term1 and st["searchVal"] == term1, f"[{tag}] G: 취소 후 검색어 복원 {st['searchVal']!r}/{st['localQ']!r}")
    page.click("#fabSearch")
    page.wait_for_timeout(200)
    page.fill("#search", term2)
    page.wait_for_timeout(300)
    page.click("#qGo")
    page.wait_for_timeout(500)
    st = read_state(page, lang, country)
    check(st["dockHidden"] is True, f"[{tag}] G: qGo 후 팝업 닫힘")
    check(st["spots"] == H2 and st["localQ"] == term2 and st["localScope"] == "search", f"[{tag}] G: qGo 적용 {st['spots']}/{st['localQ']!r}/{st['localScope']!r}")
    check(lab2 in st["b04"]["search"]["text"] and st["b04"]["search"]["pressed"] == "true", f"[{tag}] G: qGo 후 칩 {st['b04']['search']!r}")

    # H. 06 동선 지도 — 맨 위 칩, 전체/장소검색 전환, 수정 적용, 탭 간 공유
    page.click("#tab-6")
    page.wait_for_timeout(700)
    st = read_state(page, lang, country)
    m = st["bMap"]
    check(m and m["visible"], f"[{tag}] H: #qScopeMap 이 보이지 않는다")
    check(m["search"]["pressed"] == "true" and lab2 in m["search"]["text"], f"[{tag}] H: 지도 칩 {m['search']!r}")
    check(st["pins"] == exp["p2"] and st["mchips"] == H2 and st["mapCount"]["n"] == H2, f"[{tag}] H: 검색 시 지도 핀 {st['pins']}/{exp['p2']} 칩 {st['mchips']}/{H2} 건수 {st['mapCount']['text']!r}")
    if shots and lang == "ko" and country == "cn":
        page.screenshot(path=str(DL / f"v2180_06_search_{'mobile' if mobile else 'pc'}.png"))
    page.click("#qScopeMap [data-qscope=all]")
    page.wait_for_timeout(700)
    st = read_state(page, lang, country)
    m = st["bMap"]
    check(m["all"]["pressed"] == "true" and m["search"]["pressed"] == "false", f"[{tag}] H: 지도 전체 클릭 칩 상태")
    check(st["pins"] == exp["total_pins"] and st["mchips"] == T and st["mapCount"]["n"] == T, f"[{tag}] H: 지도 전체 핀 {st['pins']}/{exp['total_pins']} 칩 {st['mchips']}/{T}")
    check(m["hasNote"] and lg["off"] in m["note"], f"[{tag}] H: 지도 미적용 안내 {m['note']!r}")
    check(st["docOverflow"] <= 0, f"[{tag}] H: 지도 가로 넘침 {st['docOverflow']}px")
    if shots and lang == "ko" and country == "cn":
        page.screenshot(path=str(DL / f"v2180_06_all_{'mobile' if mobile else 'pc'}.png"))
    page.click("#qScopeMap [data-qscope=search]")
    page.wait_for_timeout(700)
    st = read_state(page, lang, country)
    check(st["dockHidden"] is False and st["searchVal"] == term2, f"[{tag}] H: 지도에서 장소검색 클릭 시 팝업 {st['dockHidden']}/{st['searchVal']!r}")
    check(st["pins"] == exp["p2"] and st["mchips"] == H2, f"[{tag}] H: 지도 재적용 핀 {st['pins']}/{exp['p2']} 칩 {st['mchips']}/{H2}")
    page.fill("#search", term1)
    page.wait_for_timeout(250)
    page.click("#qApply")
    page.wait_for_timeout(700)
    st = read_state(page, lang, country)
    check(st["dockHidden"] is True and st["pins"] == exp["p1"] and st["mchips"] == H1 and st["mapCount"]["n"] == H1, f"[{tag}] H: 지도에서 수정 확인 후 핀 {st['pins']}/{exp['p1']} 칩 {st['mchips']}/{H1} 건수 {st['mapCount']['text']!r}")
    check(lab1 in st["bMap"]["search"]["text"] and st["bMap"]["search"]["pressed"] == "true", f"[{tag}] H: 지도 칩 {st['bMap']['search']!r}")
    page.click("#tab-4")
    page.wait_for_timeout(500)
    st = read_state(page, lang, country)
    check(st["spots"] == H1 and lab1 in st["b04"]["search"]["text"], f"[{tag}] H: 06 에서 적용한 검색어가 04 에 공유되지 않았다 {st['spots']}/{st['b04']['search']!r}")

    # F-2. 새로고침 유지
    page.reload(wait_until="load")
    page.wait_for_selector("#spotList details.spot-group", timeout=30000)
    page.wait_for_timeout(500)
    st = read_state(page, lang, country)
    check(st["spots"] == H1 and st["b04"]["search"]["pressed"] == "true" and st["searchVal"] == term1, f"[{tag}] H: 새로고침 후 유지 실패 {st['spots']}/{st['searchVal']!r}")
    page.click("#qScope04 [data-qscope=all]")
    page.wait_for_timeout(350)
    page.reload(wait_until="load")
    page.wait_for_selector("#spotList details.spot-group", timeout=30000)
    page.wait_for_timeout(500)
    st = read_state(page, lang, country)
    check(st["spots"] == T and st["b04"]["all"]["pressed"] == "true" and st["searchVal"] == term1, f"[{tag}] H: 전체 상태 새로고침 {st['spots']}/{st['searchVal']!r}")
    check(st["b04"]["hasNote"] and st["findboxOff"] and lab1 in st["b04"]["search"]["text"], f"[{tag}] H: 새로고침 후 미적용 표시/이전 단어 {st['b04']['note']!r}")

    # I. 검색어 지우기(보통 팝업) + 긴 검색어 말줄임·넘침
    page.click("#fabSearch")
    page.wait_for_timeout(200)
    page.click("#searchClear")
    page.wait_for_timeout(300)
    st = read_state(page, lang, country)
    check(st["searchVal"] == "" and st["spots"] == T, f"[{tag}] I: 지우기 미리보기 {st['searchVal']!r}/{st['spots']}")
    page.click("#qApply")
    page.wait_for_timeout(350)
    st = read_state(page, lang, country)
    check(st["localQ"] == "" and st["localScope"] == "all" and lg["empty"] in st["b04"]["search"]["text"] and st["b04"]["all"]["pressed"] == "true", f"[{tag}] I: 지우기 확인 후 {st['localQ']!r}/{st['localScope']!r}/{st['b04']['search']!r}")
    longterm = ("아주긴검색어" * 8) if lang == "ko" else ("verylongsearchkeyword" * 6)
    page.click("#fabSearch")
    page.wait_for_timeout(150)
    page.fill("#search", longterm)
    page.wait_for_timeout(300)
    page.click("#qApply")
    page.wait_for_timeout(400)
    st = read_state(page, lang, country)
    b = st["b04"]
    check(b["search"] and b["search"]["hasSl"], f"[{tag}] I: 긴 검색어 칩 구조 {b['search']}")
    check(st["docOverflow"] <= 0 and b["overflow"] <= 0, f"[{tag}] I: 긴 검색어 넘침 doc={st['docOverflow']} bar={b['overflow']}")
    trunc = page.evaluate("""() => {
      const el = document.querySelector('#qScope04 [data-qscope="search"] .qsl');
      const bar = document.getElementById('qScope04');
      if (!el || !bar) return null;
      const r = el.getBoundingClientRect(), br = bar.getBoundingClientRect();
      return {slw: el.scrollWidth, cw: el.clientWidth, inside: r.right <= br.right + 1};
    }""")
    check(trunc and trunc["inside"], f"[{tag}] I: 긴 검색어 칩이 줄 밖으로 넘쳤다 {trunc}")
    check(trunc and trunc["slw"] > trunc["cw"], f"[{tag}] I: 긴 검색어가 말줄임되지 않았다 {trunc}")

    # J. 에러
    check(len(errs) == 0, f"[{tag}] J: 콘솔·페이지 에러 {errs[:3]}")
    if lang == "ko" and country == "cn" and vname == "PC":
        log(f"[{tag}] 기대값 total={T} h1({term1})={H1} h2({term2})={H2} pins={exp['total_pins']}/{exp['p1']}/{exp['p2']} city={exp['city']}")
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
                    run(b, port, lang, country, path, vname, vp, mobile, shots)
            b.close()
    finally:
        httpd.shutdown()
        httpd.server_close()

    for ln in LOG:
        print(" ", ln)
    if FAILS:
        print(f"FAIL — {CHECKS} checks, {len(FAILS)} failed")
        for f in FAILS[:60]:
            print(" -", f)
        return 1
    print(f"OK — v2.18.0 검색 범위 토글(전체 / 장소검색 (검색 단어)) + 확인/취소 팝업 ({CHECKS} checks, 0 failed)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
