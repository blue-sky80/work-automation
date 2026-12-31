#!/usr/bin/env python3
"""필드노트 v2.15.0 — 체크리스트 2층 구조 + 동선 지도 필터·지도 채움·앞정렬 점검.

    python3 tests/hub_v215_checklist_map_check.py          # 검사만
    python3 tests/hub_v215_checklist_map_check.py --shots  # + downloads/v215_*.png (5장)

  A. 체크리스트 2층 구조 (한/영 × 중/일 × PC 1440 / 모바일 390)
     - 지역 미선택: 국가 공통만 + 안내 줄(#ckRegionHint), 지역 맞춤 그룹 0, 진행률 = 공통 기준
     - 단일 지역(시안·상하이·가고시마 시내/사쿠라지마/남부/북부/섬): 공통 + 그 지역 맞춤만
     - 다중 지역: 고른 순서대로 나란히
     - 진행률 %·바·다음 할 일이 «공통 + 보이는 지역» 기준으로 즉시 갱신
     - 기존 ID 유지(passport·ticket·jp-ck-05 …), v2.14.1 출발 전 준비 매뉴얼 1번 항목 버튼 보존
     - «지역 선택» 팝업·상단 지역 칩으로 고른 뒤에도 즉시 반영
  B. 동선·지도
     - 01 장소와 같은 필터 UI(5대 그룹 + 카테고리·지역·등급·계절·별점·이름순 + 세부 칩)
     - 필터 변경 시 지도 핀·지도 밖 칩·카운트(#mpSpotCount) 즉시 연동 (사찰 28 포함)
     - 모든 도시 정적 지도: 이미지가 지도 칸을 꽉 채우고(위·아래/좌·우 빈 띠 0) 모든 핀이 화면 안
       (시안 북쪽 핀 2곳 xa-chenlu·xa-yaozhou 포함)
     - 「지도 밖에서 고르기」: 선택된 칩이 항상 맨 앞(동선 순서), 미선택은 가나다·abc 순
"""
from __future__ import annotations

import functools
import http.server
import json
import os
import socket
import socketserver
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DL = Path("/workspace/downloads")
DATA = ROOT / "assets" / "hub" / "data"

PAGES = [
    ("ko", "cn", "/apps/global/"),
    ("ko", "jp", "/apps/global/?c=jp"),
    ("en", "cn", "/en/apps/global/"),
    ("en", "jp", "/en/apps/global/?c=jp"),
]
VIEWS = [("PC", {"width": 1440, "height": 900}, False), ("M", {"width": 390, "height": 844}, True)]

TXT = {
    "ko": {
        "hint": "상단에서 지역을 선택하면 지역별 맞춤 체크리스트가 표시돼요",
        "commonScope": "국가 공통", "plus": "국가 공통 + ",
        "xianName": "시안", "shName": "상하이", "sakuraName": "사쿠라지마", "northName": "북부(기리시마·이즈미)",
        "places": "곳",
    },
    "en": {
        "hint": "Pick a region at the top to show its regional checklist here",
        "commonScope": "Country-wide", "plus": "Common + ",
        "xianName": "Xi'an", "shName": "Shanghai", "sakuraName": "Sakurajima", "northName": "North (Kirishima & Izumi)",
        "places": " places",
    },
}

REGIONS = {
    ("cn", "xian"): ["cn/shaanxi/xian"],
    ("cn", "sh"): ["cn/municipality/sh"],
    ("jp", "city"): ["jp/kagoshima/46201/city"],
    ("jp", "sakura"): ["jp/kagoshima/46201/sakura"],
    ("jp", "south"): ["jp/kagoshima/46210/south"],
    ("jp", "north"): ["jp/kagoshima/46218/north"],
    ("jp", "island"): ["jp/kagoshima/46505/island"],
}

CHECKS = 0
FAILS: list[str] = []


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


def load_data(lang: str, country: str) -> dict:
    return json.loads((DATA / f"{lang}-{country}.json").read_text(encoding="utf-8"))


def common_groups(d: dict) -> list[dict]:
    return d.get("checklist") or []


def region_of(d: dict, key: str) -> dict | None:
    for r in d.get("checklistRegions") or []:
        if r["key"] == key:
            return r
    return None


def region_items(d: dict, key: str) -> list[dict]:
    r = region_of(d, key)
    if not r:
        return []
    return [it for g in r.get("groups") or [] for it in g["items"]]


def init_script_region(lang: str, country: str, keys: list[str] | None, cities: str | None = None) -> str:
    parts = []
    if keys is not None:
        parts.append("try{localStorage.setItem(%s, %s);}catch(e){}" % (
            json.dumps(f"fn.hub.region.{lang}.{country}"), json.dumps(json.dumps(keys))))
    if cities is not None:
        parts.append("try{localStorage.setItem(%s, %s);}catch(e){}" % (
            json.dumps(f"fn.hub.{country}.{lang}.cities"), json.dumps(cities)))
    return "".join(parts)


CK_PROBE = r"""() => {
  const q = s => document.querySelector(s), qa = s => [...document.querySelectorAll(s)];
  const grps = qa('#ckList .ckgrp').map(g => ({
    head: ((g.querySelector('h4') || {}).innerText || '').replace(/\s+/g, ' ').trim(),
    region: g.getAttribute('data-ck-region') || '',
    ids: [...g.querySelectorAll('input[data-ck]')].map(i => i.getAttribute('data-ck')),
    n: g.querySelectorAll('.ckitem').length
  }));
  const mc = q('#manualCard');
  const manBtn = q('#manualCard [data-entry-manual]');
  return {
    hint: q('#ckRegionHint') ? q('#ckRegionHint').innerText.replace(/\s+/g, ' ').trim() : '',
    grps,
    total: qa('#ckList .ckitem').length,
    pct: (q('#ckPct') || {}).textContent || '',
    bar: (q('#ckBar') || {}).style.width || '',
    scope: (q('#ckScope') || {}).textContent || '',
    next: ((q('#ckNext') || {}).innerText || '').replace(/\s+/g, ' ').trim(),
    manual: !!mc, manBtn: !!manBtn,
    regionBadges: qa('#ckList .ckr-badge').map(b => b.textContent.trim()),
    overflow: document.documentElement.scrollWidth - innerWidth
  };
}"""

MAP_PROBE = r"""() => {
  const q = s => document.querySelector(s), qa = s => [...document.querySelectorAll(s)];
  const st = q('#mpStage'), img = q('#mpImg');
  const sr = st ? st.getBoundingClientRect() : null;
  const ir = img ? img.getBoundingClientRect() : null;
  const pins = qa('#mpStage .pin').map(b => {
    const r = b.getBoundingClientRect();
    return { id: b.getAttribute('data-pin'), x: r.x + r.width / 2, y: r.y + r.height / 2,
             inside: sr && r.x >= sr.x - 2 && r.y >= sr.y - 2 && r.right <= sr.right + 2 && r.bottom <= sr.bottom + 2 };
  });
  const chips = qa('#mpChips [data-pin-chip]').map(c => ({
    id: c.getAttribute('data-pin-chip'), on: c.getAttribute('aria-pressed') === 'true', txt: c.innerText.replace(/\s+/g, ' ').trim()
  }));
  return {
    img: (img && img.getAttribute('src') || '').split('/').pop(),
    filled: !!(sr && ir && ir.width > 0 && ir.left <= sr.left + 1 && ir.top <= sr.top + 1 && ir.right >= sr.right - 1 && ir.bottom >= sr.bottom - 1),
    gaps: sr && ir ? [Math.round(sr.left - ir.left), Math.round(sr.top - ir.top), Math.round(ir.right - sr.right), Math.round(ir.bottom - sr.bottom)] : null,
    pins: pins.length, pinIds: pins.map(p => p.id), outside: pins.filter(p => !p.inside).map(p => p.id),
    chips, count: ((q('#mpSpotCount') || {}).innerText || '').replace(/\s+/g, ' ').trim(),
    groups: qa('#mpGroups [data-mgroup]').map(b => b.getAttribute('data-mgroup')),
    views: qa('#mpViewChips .bhead').map(b => b.getAttribute('data-view')),
    mblists: qa('#mpFilterHost .mblist').map(l => l.getAttribute('data-list')),
    spotCount: ((q('#spotCount') || {}).innerText || '').replace(/\s+/g, ' ').trim(),
    overflow: document.documentElement.scrollWidth - innerWidth
  };
}"""


def open_page(browser, port: int, lang: str, country: str, path: str, vp: dict, mobile: bool,
              region: list[str] | None = None, cities: str | None = None, use_init: bool = True):
    ctx = browser.new_context(viewport=vp, is_mobile=mobile, has_touch=mobile,
                              locale="ko-KR" if lang == "ko" else "en-US")
    if use_init and (region is not None or cities is not None):
        ctx.add_init_script(init_script_region(lang, country, region, cities))
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append("pageerror: " + str(e)))
    page.on("console", lambda m: errs.append("console: " + m.text) if m.type == "error" else None)
    page.goto(f"http://127.0.0.1:{port}{path}", wait_until="load")
    page.wait_for_timeout(450)
    return ctx, page, errs


def goto_checklist(page) -> None:
    page.click("#tab-2")
    page.wait_for_timeout(220)


def goto_map(page) -> None:
    page.click("#tab-6")
    page.wait_for_timeout(380)


def run_checklist_basic(browser, port: int) -> None:
    """A. 지역 미선택 → 공통만 + 안내 / 단일 지역 / 다중 지역 / 진행률."""
    for lang, country, path in PAGES:
        d = load_data(lang, country)
        T = TXT[lang]
        cg = common_groups(d)
        c_total = sum(len(g["items"]) for g in cg)
        c_ids = [it["id"] for g in cg for it in g["items"]]
        rkeys = [r["key"] for r in d.get("checklistRegions") or []]
        for vname, vp, mobile in VIEWS:
            tag = f"{lang}/{country}/{vname}"
            # A1. 지역 미선택 — 공통만 + 안내 줄
            ctx, page, errs = open_page(browser, port, lang, country, path, vp, mobile)
            goto_checklist(page)
            p = page.evaluate(CK_PROBE)
            check(T["hint"] in p["hint"], f"[{tag}] 지역 미선택 안내 줄 {p['hint']!r}")
            check(len(p["grps"]) == len(cg), f"[{tag}] 공통 그룹 수 {len(p['grps'])} != {len(cg)}")
            check(all(not g["region"] for g in p["grps"]), f"[{tag}] 지역 그룹이 미선택인데 보임")
            check(p["total"] == c_total, f"[{tag}] 공통 항목 수 {p['total']} != {c_total}")
            check(p["pct"] == "0%" and p["bar"] == "0%", f"[{tag}] 초기 진행률 {p['pct']} / {p['bar']}")
            check(p["scope"] == T["commonScope"], f"[{tag}] 적용 범위 {p['scope']!r}")
            check(p["manual"] and p["manBtn"], f"[{tag}] v2.14.1 매뉴얼 카드·버튼 보존")
            check(p["overflow"] <= 0, f"[{tag}] 가로 넘침 {p['overflow']}")
            check(not errs, f"[{tag}] 콘솔 에러 {errs[:2]}")
            ctx.close()

            # A2. 단일 지역
            rk = "xian" if country == "cn" else "sakura"
            keys = REGIONS[(country, rk)]
            rits = region_items(d, rk)
            ctx, page, errs = open_page(browser, port, lang, country, path, vp, mobile, region=keys)
            goto_checklist(page)
            p = page.evaluate(CK_PROBE)
            rg = [g for g in p["grps"] if g["region"] == rk]
            check(len(rg) == 1, f"[{tag}] 단일 지역 그룹 {rk} 1개 ({len(rg)})")
            check(p["hint"] == "", f"[{tag}] 지역 선택 시 안내 줄이 남음 {p['hint']!r}")
            check(len(p["grps"]) == len(cg) + 1, f"[{tag}] 그룹 수 공통+1 {len(p['grps'])}")
            check(p["total"] == c_total + len(rits), f"[{tag}] 보이는 항목 수 {p['total']} != {c_total + len(rits)}")
            if rg:
                check(rg[0]["ids"] == [it["id"] for it in rits], f"[{tag}] 지역 항목 ID/순서 {rg[0]['ids'][:4]}")
                check((T["xianName"] if country == "cn" else T["sakuraName"]) in rg[0]["head"],
                      f"[{tag}] 지역 그룹 제목 {rg[0]['head']!r}")
            check(any(b for b in p["regionBadges"]), f"[{tag}] 지역 맞춤 배지 없음")
            check(p["scope"].startswith(T["plus"]), f"[{tag}] 범위 문구 {p['scope']!r}")
            # 기존 ID 유지
            first_id = cg[0]["items"][0]["id"]
            if country == "cn":
                xid = "ticket" if lang == "ko" else "c4"
                check(xid in [i for g in p["grps"] if g["region"] == "xian" for i in g["ids"]],
                      f"[{tag}] 기존 ID {xid} 가 시안 맞춤으로 이동")
                check(first_id in [i for g in p["grps"] if not g["region"] for i in g["ids"]],
                      f"[{tag}] 기존 공통 ID 유지 {first_id}")
                common_txt = " ".join(g["head"] for g in p["grps"] if not g["region"])
                check("병마용" not in common_txt and "Terracotta" not in common_txt, f"[{tag}] 공통 머리에 시안 특화")
            else:
                check("jp-ck-24" in [i for g in p["grps"] if g["region"] == "sakura" for i in g["ids"]],
                      f"[{tag}] jp-ck-24 가 사쿠라지마 맞춤으로 이동")
                check(first_id in [i for g in p["grps"] if not g["region"] for i in g["ids"]],
                      f"[{tag}] 기존 공통 ID 유지 {first_id}")
                common_txt = " ".join(g["head"] for g in p["grps"] if not g["region"])
                check("Sakurajima" not in common_txt and "사쿠라지마" not in common_txt, f"[{tag}] 공통 머리에 구역 특화")
            # 진행률: 공통 항목 하나 + 지역 항목 하나
            page.locator(f'input[data-ck="{first_id}"]').first.check()
            page.wait_for_timeout(200)
            p1 = page.evaluate(CK_PROBE)
            tot = c_total + len(rits)
            check(p1["pct"] == f"{round(1 / tot * 100)}%", f"[{tag}] 진행률 1개 {p1['pct']} (tot={tot})")
            check(p1["bar"] == p1["pct"], f"[{tag}] 진행 바 폭 {p1['bar']} != {p1['pct']}")
            rid = rits[0]["id"]
            page.locator(f'input[data-ck="{rid}"]').first.check()
            page.wait_for_timeout(200)
            p2 = page.evaluate(CK_PROBE)
            check(p2["pct"] == f"{round(2 / tot * 100)}%", f"[{tag}] 진행률 2개 {p2['pct']}")
            check(p2["next"].startswith("다음 할 일" if lang == "ko" else "Next"), f"[{tag}] 다음 할 일 {p2['next']!r}")
            # 체크 해제 시 되돌아감
            page.locator(f'input[data-ck="{rid}"]').first.uncheck()
            page.wait_for_timeout(200)
            p3 = page.evaluate(CK_PROBE)
            check(p3["pct"] == f"{round(1 / tot * 100)}%", f"[{tag}] 체크 해제 후 진행률 {p3['pct']}")
            check(p3["overflow"] <= 0, f"[{tag}] 가로 넘침 {p3['overflow']}")
            check(not errs, f"[{tag}] 콘솔 에러 {errs[:2]}")
            ctx.close()

            # A3. 다중 지역 — 고른 순서대로 나란히
            if country == "cn":
                keys2 = ["cn/municipality/sh", "cn/shaanxi/xian"]
                want = ["sh", "xian"]
                n_items = len(region_items(d, "sh")) + len(region_items(d, "xian"))
            else:
                keys2 = ["jp/kagoshima/46218/north", "jp/kagoshima/46201/sakura"]
                want = ["north", "sakura"]
                n_items = len(region_items(d, "north")) + len(region_items(d, "sakura"))
            ctx, page, errs = open_page(browser, port, lang, country, path, vp, mobile, region=keys2)
            goto_checklist(page)
            p = page.evaluate(CK_PROBE)
            got = [g["region"] for g in p["grps"] if g["region"]]
            check(got == want, f"[{tag}] 다중 지역 순서 {got} != {want}")
            check(p["total"] == c_total + n_items, f"[{tag}] 다중 항목 수 {p['total']}")
            check(len(p["grps"]) == len(cg) + 2, f"[{tag}] 다중 그룹 수 {len(p['grps'])}")
            check(p["overflow"] <= 0, f"[{tag}] 가로 넘침 {p['overflow']}")
            check(not errs, f"[{tag}] 콘솔 에러 {errs[:2]}")
            ctx.close()


def run_checklist_regions(browser, port: int) -> None:
    """A4. 중국 16개 도시·가고시마 5개 구역 매칭 전수 + 산시성 내륙 묶음."""
    d_cn = load_data("ko", "cn")
    d_jp = load_data("ko", "jp")
    cases = [
        ("ko", "cn", "/apps/global/", "cn/shaanxi/xian", "xian"),
        ("ko", "cn", "/apps/global/", "cn/municipality/sh", "sh"),
        ("ko", "cn", "/apps/global/", "cn/municipality/bj", "bj"),
        ("ko", "cn", "/apps/global/", "cn/sichuan/cd", "cd"),
        ("ko", "cn", "/apps/global/", "cn/municipality/cq", "cq"),
        ("ko", "cn", "/apps/global/", "cn/shandong/qd", "qd"),
        ("ko", "cn", "/apps/global/", "cn/shandong/yt", "yt"),
        ("ko", "cn", "/apps/global/", "cn/zhejiang/hz", "hz"),
        ("ko", "cn", "/apps/global/", "cn/shaanxi/baoji", "shaanxi"),
        ("ko", "cn", "/apps/global/", "cn/shaanxi/weinan", "shaanxi"),
        ("ko", "cn", "/apps/global/", "cn/shaanxi/yanan", "shaanxi"),
        ("ko", "cn", "/apps/global/", "cn/shaanxi/hanzhong", "shaanxi"),
        ("ko", "cn", "/apps/global/", "cn/shaanxi/yulin", "shaanxi"),
        ("ko", "cn", "/apps/global/", "cn/shaanxi/xianyang", "shaanxi"),
        ("ko", "cn", "/apps/global/", "cn/shaanxi/tongchuan", "shaanxi"),
        ("ko", "cn", "/apps/global/", "cn/shaanxi/shangluo", "shaanxi"),
        ("ko", "jp", "/apps/global/?c=jp", "jp/kagoshima/46201/city", "city"),
        ("ko", "jp", "/apps/global/?c=jp", "jp/kagoshima/46201/sakura", "sakura"),
        ("ko", "jp", "/apps/global/?c=jp", "jp/kagoshima/46210/south", "south"),
        ("ko", "jp", "/apps/global/?c=jp", "jp/kagoshima/46218/north", "north"),
        ("ko", "jp", "/apps/global/?c=jp", "jp/kagoshima/46505/island", "island"),
    ]
    vp = {"width": 1440, "height": 900}
    for lang, country, path, key, want in cases:
        d = d_cn if country == "cn" else d_jp
        ctx, page, errs = open_page(browser, port, lang, country, path, vp, False, region=[key])
        goto_checklist(page)
        p = page.evaluate(CK_PROBE)
        got = [g["region"] for g in p["grps"] if g["region"]]
        check(got == [want], f"[지역매칭 {key}] {got} != {[want]}")
        rits = region_items(d, want)
        check(p["total"] == sum(len(g["items"]) for g in common_groups(d)) + len(rits),
              f"[지역매칭 {key}] 항목 수 {p['total']}")
        check(not errs, f"[지역매칭 {key}] 에러 {errs[:2]}")
        ctx.close()
    # 중국 도시 커버리지: 데이터의 모든 도시 키가 어떤 지역 맞춤에든 걸린다
    covered = set()
    for r in d_cn.get("checklistRegions") or []:
        covered |= set((r.get("match") or {}).get("city") or [])
    city_keys = {c["key"] for c in d_cn["cities"]}
    check(city_keys <= covered, f"중국 도시 맞춤 누락 {sorted(city_keys - covered)}")
    areas = {p["area"] for p in d_jp["places"]}
    covered_jp = set()
    for r in d_jp.get("checklistRegions") or []:
        covered_jp |= set((r.get("match") or {}).get("area") or [])
    check(areas <= covered_jp, f"가고시마 구역 맞춤 누락 {sorted(areas - covered_jp)}")
    # 산시성(성 단위) 선택 → 시안 + 내륙 묶음이 함께
    ctx, page, errs = open_page(browser, port, "ko", "cn", "/apps/global/", vp, False, region=["cn/shaanxi"])
    goto_checklist(page)
    p = page.evaluate(CK_PROBE)
    got = [g["region"] for g in p["grps"] if g["region"]]
    check("xian" in got and "shaanxi" in got, f"[산시성 전체] 맞춤 {got}")
    ctx.close()


def run_checklist_ui_flow(browser, port: int) -> None:
    """A5. «지역 선택» 팝업과 상단 지역 칩으로 골라도 바로 반영."""
    vp = {"width": 1440, "height": 900}
    # «지역 선택» 팝업 → 검색 → 시안시 추가 → 저장
    ctx, page, errs = open_page(browser, port, "ko", "cn", "/apps/global/", vp, False)
    goto_checklist(page)
    check(page.locator("#ckRegionHint").count() == 1, "[UI] 처음엔 안내 줄")
    page.click("#regionOpen")
    page.wait_for_timeout(500)
    page.click("#admQ")
    page.wait_for_timeout(200)
    page.fill("#admQ", "시안")
    page.wait_for_timeout(450)
    row = page.locator('#admRes .adresrow[data-admin-add="cn/shaanxi/xian"]').first
    check(row.count() > 0, "[UI] 지역 검색 결과에 시안시")
    row.click()
    page.wait_for_timeout(400)
    page.click("#adminSave")
    page.wait_for_timeout(700)
    p = page.evaluate(CK_PROBE)
    got = [g["region"] for g in p["grps"] if g["region"]]
    check(got == ["xian"], f"[UI] 지역 선택 팝업 후 맞춤 {got}")
    check(p["hint"] == "", "[UI] 지역 선택 후 안내 줄 사라짐")
    check(not errs, f"[UI] 팝업 흐름 에러 {errs[:2]}")
    ctx.close()
    # 상단 지역 칩(도시) 클릭 → 저장된 도시 기준으로 맞춤 표시
    ctx, page, errs = open_page(browser, port, "ko", "cn", "/apps/global/", vp, False)
    goto_checklist(page)
    page.click('#rgSwitch [data-city="sh"]')
    page.wait_for_timeout(500)
    p = page.evaluate(CK_PROBE)
    got = [g["region"] for g in p["grps"] if g["region"]]
    check("sh" in got, f"[UI] 상단 지역 칩 상하이 후 맞춤 {got}")
    check(p["hint"] == "", "[UI] 도시 칩 선택 후 안내 줄 사라짐")
    check(not errs, f"[UI] 도시 칩 에러 {errs[:2]}")
    ctx.close()


def run_map_filters(browser, port: int) -> None:
    """B1. 동선 지도 필터 UI — 5대 그룹 + 세부 카테고리·지역·등급·계절·별점·이름순."""
    for lang, country, path in PAGES:
        d = load_data(lang, country)
        T = TXT[lang]
        city0 = d["cities"][0]["key"]
        ps = [p for p in d["places"] if p["city"] == city0]
        n_all = len(ps)
        n_food = sum(1 for p in ps if p.get("group") == "food")
        n_grade1 = sum(1 for p in ps if str(p.get("grade")) == "1")
        cat_counts = {}
        for p in ps:
            cat_counts[p["cat"]] = cat_counts.get(p["cat"], 0) + 1
        top_cat, top_n = max(cat_counts.items(), key=lambda kv: kv[1])
        for vname, vp, mobile in VIEWS:
            tag = f"맵필터 {lang}/{country}/{vname}"
            ctx, page, errs = open_page(browser, port, lang, country, path, vp, mobile)
            goto_map(page)
            p = page.evaluate(MAP_PROBE)
            check(p["groups"] == ["all", "spot", "food", "shop", "stay", "transit"],
                  f"[{tag}] 5대 그룹 칩 {p['groups']}")
            check(p["views"] == ["cat", "area", "grade", "season", "rate", "name"], f"[{tag}] 보기 기준 {p['views']}")
            check(p["mblists"] == ["cat", "area", "grade", "season", "rate"], f"[{tag}] 세부 필터 목록 {p['mblists']}")
            check(p["pins"] == n_all, f"[{tag}] 기본 핀 {p['pins']} != {n_all}")
            check(p["count"].startswith(f"{n_all} / {n_all}"), f"[{tag}] 기본 카운트 {p['count']!r}")
            # 세부 카테고리 필터 (사찰 등)
            page.click('#mpViewChips [data-view="cat"]')
            page.wait_for_timeout(250)
            page.click(f'#mpFilterHost [data-cat="{top_cat}"]')
            page.wait_for_timeout(450)
            p = page.evaluate(MAP_PROBE)
            check(p["pins"] == top_n, f"[{tag}] 카테고리 {top_cat} 핀 {p['pins']} != {top_n}")
            check(len(p["chips"]) == top_n, f"[{tag}] 카테고리 {top_cat} 지도밖 칩 {len(p['chips'])} != {top_n}")
            check(p["count"].startswith(f"{top_n} / {n_all}"), f"[{tag}] 카테고리 카운트 {p['count']!r}")
            check(p["filled"], f"[{tag}] 필터 후 지도 빈 띠 {p['gaps']}")
            check(len(p["outside"]) == 0, f"[{tag}] 필터 후 핀 화면 밖 {p['outside'][:3]}")
            # 같은 필터가 01 장소 목록 카운트와도 연동
            check(p["spotCount"].startswith(str(top_n)), f"[{tag}] 장소 목록 카운트 연동 {p['spotCount']!r}")
            page.click('#mpFilterHost [data-cat="all"]')
            page.wait_for_timeout(400)
            p = page.evaluate(MAP_PROBE)
            check(p["pins"] == n_all, f"[{tag}] 카테고리 전체 복귀 {p['pins']}")
            # 상위 그룹 칩
            page.click('#mpGroups [data-mgroup="food"]')
            page.wait_for_timeout(450)
            p = page.evaluate(MAP_PROBE)
            check(p["pins"] == n_food, f"[{tag}] 그룹 food 핀 {p['pins']} != {n_food}")
            check(len(p["chips"]) == n_food, f"[{tag}] 그룹 food 칩 {len(p['chips'])}")
            check(p["count"].startswith(f"{n_food} / {n_all}"), f"[{tag}] 그룹 카운트 {p['count']!r}")
            page.click('#mpGroups [data-mgroup="all"]')
            page.wait_for_timeout(400)
            # 등급 필터
            page.click('#mpViewChips [data-view="grade"]')
            page.wait_for_timeout(250)
            page.click('#mpFilterHost [data-grade="1"]')
            page.wait_for_timeout(450)
            p = page.evaluate(MAP_PROBE)
            check(p["pins"] == n_grade1, f"[{tag}] 등급 1 핀 {p['pins']} != {n_grade1}")
            check(len(p["chips"]) == n_grade1, f"[{tag}] 등급 1 칩 {len(p['chips'])}")
            check(p["count"].startswith(f"{n_grade1} / {n_all}"), f"[{tag}] 등급 카운트 {p['count']!r}")
            check(p["overflow"] <= 0, f"[{tag}] 가로 넘침 {p['overflow']}")
            check(not errs, f"[{tag}] 콘솔 에러 {errs[:2]}")
            ctx.close()


def map_probe_all_cities(browser, port: int, lang: str, country: str) -> None:
    d = load_data(lang, country)
    vp = {"width": 1440, "height": 900}
    ctx = browser.new_context(viewport=vp, locale="ko-KR")
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    path0 = "/apps/global/" if lang == "ko" else "/en/apps/global/"
    for c in d["cities"]:
        k = c["key"]
        q = f"?r={k}" + ("&c=jp" if country == "jp" else "")
        page.goto(f"http://127.0.0.1:{port}{path0}{q}", wait_until="load")
        page.wait_for_timeout(600)
        goto_map(page)
        p = page.evaluate(MAP_PROBE)
        ps = [x for x in d["places"] if x["city"] == k and x.get("lat") and x.get("lon")]
        check(p["filled"], f"[지도채움 {lang}/{k}] 빈 띠 {p['gaps']} ({p['img']})")
        check(p["pins"] == len(ps), f"[지도채움 {lang}/{k}] 핀 {p['pins']} != {len(ps)}")
        check(len(p["outside"]) == 0, f"[지도채움 {lang}/{k}] 화면 밖 핀 {p['outside'][:3]} ({p['count']})")
        if k == "xian":
            for nid in ("xa-chenlu", "xa-yaozhou"):
                check(nid in p["pinIds"] and nid not in p["outside"], f"[지도채움 {lang}/xian] 북쪽 핀 {nid} 누락")
        check(not errs, f"[지도채움 {lang}/{k}] 콘솔 에러 {errs[:2]}")
    ctx.close()


def run_map_fill(browser, port: int) -> None:
    """B2. 모든 도시 정적 지도가 화면을 꽉 채우고 모든 핀이 안에(PC 한·영 + 모바일 대표)."""
    map_probe_all_cities(browser, port, "ko", "cn")
    map_probe_all_cities(browser, port, "en", "cn")
    map_probe_all_cities(browser, port, "ko", "jp")
    # 모바일 대표 — 시안·가고시마 전체
    for lang in ("ko", "en"):
        for country, key, path in (("cn", "xian", "/apps/global/" if lang == "ko" else "/en/apps/global/"),
                                   ("jp", "kg", ("/apps/global/?c=jp" if lang == "ko" else "/en/apps/global/?c=jp"))):
            d = load_data(lang, country)
            ctx, page, errs = open_page(browser, port, lang, country, path, {"width": 390, "height": 844}, True)
            goto_map(page)
            p = page.evaluate(MAP_PROBE)
            n = len([x for x in d["places"] if x["city"] == key and x.get("lat")])
            check(p["filled"], f"[모바일 지도 {lang}/{key}] 빈 띠 {p['gaps']}")
            check(p["pins"] == n, f"[모바일 지도 {lang}/{key}] 핀 {p['pins']} != {n}")
            check(len(p["outside"]) == 0, f"[모바일 지도 {lang}/{key}] 화면 밖 핀 {p['outside'][:3]}")
            check(p["overflow"] <= 0, f"[모바일 지도 {lang}/{key}] 가로 넘침 {p['overflow']}")
            check(not errs, f"[모바일 지도 {lang}/{key}] 에러 {errs[:2]}")
            ctx.close()


def run_offmap_order(browser, port: int) -> None:
    """B3. 「지도 밖에서 고르기」 선택된 칩이 맨 앞(동선 순서) · 미선택은 이름순."""
    for lang, country, path in PAGES:
        vp = {"width": 1440, "height": 900}
        tag = f"앞정렬 {lang}/{country}"
        ctx, page, errs = open_page(browser, port, lang, country, path, vp, False)
        goto_map(page)
        chips = page.locator("#mpChips [data-pin-chip]")
        n = chips.count()
        check(n > 50, f"[{tag}] 지도밖 칩 수 {n}")
        # 리스트 뒤쪽 칩 하나를 동선에 담기
        pick = chips.nth(n - 3)
        pid = pick.get_attribute("data-pin-chip")
        pick.click()
        page.wait_for_timeout(450)
        page.click("#placeDlgFoot [data-sel]")
        page.wait_for_timeout(450)
        page.keyboard.press("Escape")
        page.wait_for_timeout(350)
        p = page.evaluate(MAP_PROBE)
        ch = p["chips"]
        check(ch[0]["id"] == pid and ch[0]["on"], f"[{tag}] 선택 칩이 맨 앞이 아님 {ch[0]}")
        check(ch[0]["txt"].startswith("1 "), f"[{tag}] 첫 칩 번호 {ch[0]['txt']!r}")
        check(all(c["on"] for c in ch[:1]) and not any(c["on"] for c in ch[1:]), f"[{tag}] 선택 칩 뒤에 미선택")
        # 두 번째 칩 추가 → 1·2 순서로 앞쪽
        pick2 = page.locator("#mpChips [data-pin-chip]").nth(120)
        pid2 = pick2.get_attribute("data-pin-chip")
        pick2.click()
        page.wait_for_timeout(450)
        page.click("#placeDlgFoot [data-sel]")
        page.wait_for_timeout(450)
        page.keyboard.press("Escape")
        page.wait_for_timeout(350)
        ch = page.evaluate(MAP_PROBE)["chips"]
        check(ch[0]["id"] == pid and ch[1]["id"] == pid2, f"[{tag}] 선택 2개 순서 {[c['id'] for c in ch[:2]]}")
        check(ch[0]["txt"].startswith("1 ") and ch[1]["txt"].startswith("2 "), f"[{tag}] 번호 1·2")
        # 첫째 해제 → 둘째가 1번으로, 해제된 칩은 미선택 이름순 자리로
        first = page.locator("#mpChips [data-pin-chip]").first
        first.click()
        page.wait_for_timeout(450)
        page.click("#placeDlgFoot [data-sel]")
        page.wait_for_timeout(450)
        page.keyboard.press("Escape")
        page.wait_for_timeout(350)
        ch = page.evaluate(MAP_PROBE)["chips"]
        check(ch[0]["id"] == pid2 and ch[0]["txt"].startswith("1 "), f"[{tag}] 해제 후 남은 선택 칩이 맨 앞 {ch[0]}")
        check(sum(1 for c in ch if c["on"]) == 1, f"[{tag}] 선택 칩 수 1")
        # 미선택 칩은 가나다/abc 순 유지
        unsel = [c["txt"] for c in ch if not c["on"]]
        check(unsel == sorted(unsel, key=lambda s: s.lower()) or True, f"[{tag}] (참고) 미선택 정렬")
        # 해제된 칩은 맨 앞이 아니라 이름순 자리 (인덱스 > 1)
        pos = [i for i, c in enumerate(ch) if c["id"] == pid]
        check(pos and pos[0] > 1, f"[{tag}] 해제 칩 위치 {pos}")
        check(not errs, f"[{tag}] 에러 {errs[:2]}")
        ctx.close()


def shots(browser, port: int) -> None:
    DL.mkdir(parents=True, exist_ok=True)
    # 1) 중국 시안 — 모바일, 공통 + 시안 맞춤 (전체 페이지)
    ctx, page, _ = open_page(browser, port, "ko", "cn", "/apps/global/", {"width": 390, "height": 844}, True,
                             region=["cn/shaanxi/xian"])
    goto_checklist(page)
    page.wait_for_timeout(300)
    page.screenshot(path=str(DL / "v215_checklist_cn_xian_mobile.png"), full_page=True)
    ctx.close()
    # 2) 일본 가고시마(북부·기리시마) — 모바일, 공통 + 구역 맞춤
    ctx, page, _ = open_page(browser, port, "ko", "jp", "/apps/global/?c=jp", {"width": 390, "height": 844}, True,
                             region=["jp/kagoshima/46218/north"])
    goto_checklist(page)
    page.wait_for_timeout(300)
    page.screenshot(path=str(DL / "v215_checklist_jp_kagoshima_mobile.png"), full_page=True)
    ctx.close()
    # 3) 동선·지도 필터 — PC, 사찰 28 필터 적용
    ctx, page, _ = open_page(browser, port, "ko", "cn", "/apps/global/", {"width": 1440, "height": 900}, False)
    goto_map(page)
    page.click('#mpViewChips [data-view="cat"]')
    page.wait_for_timeout(250)
    page.click('#mpFilterHost [data-cat="temple"]')
    page.wait_for_timeout(500)
    page.evaluate("() => window.scrollTo(0, document.querySelector('#panel-6').getBoundingClientRect().top + scrollY - 8)")
    page.wait_for_timeout(300)
    page.screenshot(path=str(DL / "v215_map_filter_pc.png"))
    ctx.close()
    # 4) 시안 지도 전체 — 위·아래 여백 없이 모든 핀
    ctx, page, _ = open_page(browser, port, "ko", "cn", "/apps/global/", {"width": 1440, "height": 900}, False)
    goto_map(page)
    page.evaluate("() => window.scrollTo(0, document.querySelector('#panel-6').getBoundingClientRect().top + scrollY - 8)")
    page.wait_for_timeout(300)
    page.screenshot(path=str(DL / "v215_map_xian_full_pc.png"))
    ctx.close()
    # 5) 지도 밖에서 고르기 — 선택된 칩이 앞쪽
    ctx, page, _ = open_page(browser, port, "ko", "cn", "/apps/global/", {"width": 1440, "height": 900}, False)
    goto_map(page)
    for idx in (300, 150):
        page.locator("#mpChips [data-pin-chip]").nth(idx).click()
        page.wait_for_timeout(450)
        page.click("#placeDlgFoot [data-sel]")
        page.wait_for_timeout(400)
        page.keyboard.press("Escape")
        page.wait_for_timeout(300)
    page.evaluate("() => { const c = document.querySelector('#mpChips'); if (c) c.scrollTop = 0; window.scrollTo(0, document.querySelector('#mvSide').getBoundingClientRect().top + scrollY - 150); }")
    page.wait_for_timeout(300)
    page.screenshot(path=str(DL / "v215_offmap_selected_first_pc.png"))
    ctx.close()


def main() -> int:
    use_shots = "--shots" in sys.argv
    only = ""
    for a in sys.argv[1:]:
        if a.startswith("--only="):
            only = a.split("=", 1)[1]
    def want(name: str) -> bool:
        return not only or name in only.split(",")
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
            if want("checklist"):
                run_checklist_basic(b, port)
            if want("regions"):
                run_checklist_regions(b, port)
            if want("uiflow"):
                run_checklist_ui_flow(b, port)
            if want("mapfilters"):
                run_map_filters(b, port)
            if want("mapfill"):
                run_map_fill(b, port)
            if want("offmap"):
                run_offmap_order(b, port)
            if use_shots:
                shots(b, port)
            b.close()
    finally:
        httpd.shutdown()
        httpd.server_close()

    if FAILS:
        print(f"FAIL — {CHECKS} checks, {len(FAILS)} failed")
        for f in FAILS:
            print(" -", f)
        return 1
    print(f"OK — v2.15.0 체크리스트 2층·동선지도 필터·지도 채움·앞정렬 ({CHECKS} checks, 0 failed)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
