#!/usr/bin/env python3
"""필드노트 v2.2.0 — 상단 «지역 선택» 팝업 + 6탭 원상 복귀 + 계층 필터 점검 (2026-12-26).

    python3 tests/hub_region_picker_check.py

무엇을 확인하나 (390×844, KO·EN, 콘솔 에러 0, 가로 넘침 0px)
  A. 아래쪽 = 깔끔한 6탭(07 맵 없음). 04 티켓·체험 본문에 행정구역 트리 박스(adwrap/adstage) 없음
  B. 상단 바: «중국/일본» 버튼 왼쪽에 «🗺 지역 선택» 버튼(EN: Regions) — 기본 상태는 기존 국가/도시 칩
  C. 팝업(#adminDlg): 세계지도 → 중국 → 성/직할시 → 시 → 구 드릴다운(두 번 탭), 한 번 탭 = 선택/해제,
     검색 즉시 이동, 선택 목록 칩 1탭 해제 — «적용» 버튼 없이 고르는 즉시 반영(하단 초기화 + ✕ 닫기)
  D. 계층 필터 공식 «가장 구체적 노드 우선 + 형제 합집합» 단계별 실제 장소 수:
     중국 734 → +시안 326 → +상하이 500 → +상하이·황푸구 354 → +상하이·푸둥신구 382
     상단 바: 중국 | 시안 상하이 | 상하이·황푸구 상하이·푸둥신구 (구 칩에 소속 도시 표시)
  E. 브리프 시나리오: 중국 → 상하이시 → 황푸구·푸둥신구만 선택 → 정확히 56곳
  F. 재탭 즉시 해제(팝업 칩·팝업 타일·상단 바 칩), 상단 바 칩은 그 아래 선택까지 해제
  G. 탭을 옮겨도 선택 유지(팝업만 닫힘) · 새로고침 뒤에도 유지 · 「초기화」로 전체 해제
  H. 지역 가이드: 선택 시에만 장소 목록 위 한 줄 칩 «지역 가이드 N편 ▸» (기본 접힘 → 펼치면 카드)
     · 가이드·FAQ(03) 탭은 그 나라 전체 100편 통합 유지
  I. 일본 드릴다운(가고시마현 → 가고시마시 → 시내·긴코만) 동일 동작
  J. 스크린샷 3장: /workspace/tmp/hub_v22_clean_top_390.png · hub_v22_popup_390.png · hub_v22_filtered_390.png
"""
from __future__ import annotations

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
    "/workspace/.libs/usr/lib/x86_64-linux-gnu:" + os.environ.get("LD_LIBRARY_PATH", ""))
from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
TMP = Path("/workspace/tmp")
PORT = 8899

PAGES = [("ko", "/apps/global/"), ("en", "/en/apps/global/")]
S = {
    "ko": {
        "regionBtn": "지역 선택", "title": "지역 선택", "reset": "초기화",
        "cn": "중국", "jp": "일본", "shaanxi": "산시성", "shandong": "산둥성", "xian": "시안시",
        "sh": "상하이시", "huangpu": "황푸구", "pudong": "푸둥신구", "municipality": "직할시",
        "xianShort": "시안", "shShort": "상하이",
        "kgPref": "가고시마현", "kgCity": "가고시마시", "kgCityDistrict": "가고시마시·시내·긴코만",
        "guides42": "지역 가이드 42편", "guides56": "지역 가이드 56편", "guides282": "지역 가이드 12편",
        "search": "황푸", "noApply": "적용",
    },
    "en": {
        "regionBtn": "Regions", "title": "Choose regions", "reset": "Reset",
        "cn": "China", "jp": "Japan", "shaanxi": "Shaanxi", "shandong": "Shandong", "xian": "Xi'an",
        "sh": "Shanghai", "huangpu": "Huangpu District", "pudong": "Pudong New Area", "municipality": "Municipality",
        "xianShort": "Xi'an", "shShort": "Shanghai",
        "kgPref": "Kagoshima Prefecture", "kgCity": "Kagoshima", "kgCityDistrict": "Kagoshima·City & Kinko Bay",
        "guides42": "Local guides · 42", "guides56": "Local guides · 56", "guides282": "Local guides · 12",
        "search": "Huangpu", "noApply": "Apply",
    },
}

fails: list[str] = []
checks = 0


def check(cond, msg):
    global checks
    checks += 1
    if not cond:
        fails.append(msg)
    return bool(cond)


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def serve():
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", PORT), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


PROBE = """() => {
  const q = s => document.querySelector(s), qa = s => [...document.querySelectorAll(s)];
  const txt = e => e ? e.textContent.replace(/\\s+/g, ' ').trim() : '';
  const levels = q('#regionLevels');
  return {
    tabs: qa('.tab').map(t => txt(t)),
    tabCount: qa('.tab').length,
    panelCount: qa('.panel').length,
    panel7: qa('#panel-7').length,
    tab7: qa('#tab-7').length,
    p4adm: qa('#panel-4 .adwrap, #panel-4 .adstage, #panel-4 #admStage').length,
    p4spots: qa('#panel-4 #spotList .spot').length,
    spots: qa('#spotList .spot').length,
    spotCount: txt(q('#spotCount')),
    barFirst: q('#regionbar') ? q('#regionbar').firstElementChild.id : null,
    barOrder: q('#regionbar') ? [...q('#regionbar').children].map(e => e.id || e.className) : [],
    regionBtn: txt(q('#regionOpen')),
    countries: qa('.fn-countries .fn-country').length,
    cities: qa('#rgSwitch button').length,
    levels: levels ? txt(levels) : null,
    lvGroups: levels ? [...levels.querySelectorAll('.fn-lv')].map(g => ({lv: g.dataset.lv, chips: [...g.querySelectorAll('.fn-lchip')].map(txt)})) : [],
    bars: levels ? levels.querySelectorAll('.fn-bar').length : 0,
    dlg: q('#adminDlg') ? q('#adminDlg').open : null,
    world: qa('#adminDlg .adwsvg').length,
    crumb: txt(q('#admCrumb')),
    tiles: qa('#admStage .adnode').map(txt),
    selChips: qa('#admChips .adchip').map(txt),
    res: qa('#admRes .adresrow').map(txt),
    guide: q('#regionGuide') && !q('#regionGuide').hidden ? txt(q('#regionGuide')) : '',
    guideCards: qa('#regionGuide .adgcard').length,
    applyBtn: qa('#adminDlg button').map(txt).filter(t => t === '__APPLY__'),
    overflow: document.documentElement.scrollWidth - innerWidth,
    guideTotal: qa('#guideList details.guide').length
  };
}"""


def probe(page, lang):
    return page.evaluate(PROBE.replace("__APPLY__", S[lang]["noApply"]))


def grp(p, lv):
    """계층 칩 묶음 하나(국가/시/구)의 칩 글자 목록 — 없으면 빈 목록."""
    for g in p["lvGroups"]:
        if g["lv"] == lv:
            return g["chips"]
    return []


def open_page(b, base, path):
    ctx = b.new_context(viewport={"width": 390, "height": 844})
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    page.goto(base + path, wait_until="load")
    page.wait_for_timeout(900)
    return ctx, page, errs


def single(page, loc, wait=450):
    loc.first.click()
    page.wait_for_timeout(wait)


def double(page, loc, wait=480):
    loc.first.click()
    page.wait_for_timeout(80)
    loc.first.click()
    page.wait_for_timeout(wait)


def tile(page, key):
    """팝업 안 타일 버튼(지도 위 SVG 경로가 아니라 이름·개수가 적힌 카드)."""
    return page.locator(f'#admStage .adnode[data-admin-node="{key}"]')


def run_page(b, base, lang, path):
    tag = f"[{lang}]"
    S_ = S[lang]
    ctx, page, errs = open_page(b, base, path)
    p = probe(page, lang)

    # ---------- A. 깔끔한 6탭 · 04 본문에 행정구역 트리 없음
    check(p["tabCount"] == 6 and p["panelCount"] == 6, f"{tag} 6탭이 아니다 {p['tabCount']}/{p['panelCount']}")
    check(p["panel7"] == 0 and p["tab7"] == 0, f"{tag} 07 맵 탭이 남아 있다")
    check(p["p4adm"] == 0, f"{tag} 04 본문에 행정구역 박스가 남아 있다 {p['p4adm']}")
    check(p["overflow"] == 0, f"{tag} 390px 가로 넘침 {p['overflow']}")

    # ---------- B. 상단 «지역 선택» 버튼 — 중국/일본 왼쪽
    check(S_["regionBtn"] in p["regionBtn"], f"{tag} 지역 선택 버튼 이름 {p['regionBtn']!r}")
    check(p["barFirst"] == "regionOpen", f"{tag} 지역 선택 버튼이 상단 바 맨 왼쪽이 아니다 {p['barOrder']}")
    ordv = p["barOrder"]
    check("fn-countries" in ordv and ordv.index("regionOpen") < ordv.index("fn-countries"),
          f"{tag} 지역 선택 버튼이 국가 버튼 왼쪽이 아니다 {ordv}")
    check(p["countries"] == 2 and p["cities"] >= 1, f"{tag} 기본 국가/도시 칩 {p['countries']}/{p['cities']}")
    check(p["levels"] is None, f"{tag} 기본 상태인데 계층 칩이 보인다 {p['levels']}")
    check(p["dlg"] is False, f"{tag} 지역 선택 팝업은 처음에 닫혀 있어야 한다")
    check(p["guide"] == "", f"{tag} 지역 선택 전인데 지역 가이드 칩이 보인다")

    # 첫 화면 스크린샷(ko 만)
    if lang == "ko":
        page.screenshot(path=str(TMP / "hub_v22_clean_top_390.png"))

    # ---------- C/D. 팝업을 열고 5단계(734 → 326 → 500 → 354 → 382)
    single(page, page.locator("#regionOpen"), 350)
    p = probe(page, lang)
    check(p["dlg"] is True and p["world"] == 1, f"{tag} 지역 선택 팝업이 세계지도와 함께 열리지 않는다")
    check(p["applyBtn"] == [], f"{tag} 팝업에 «적용» 버튼이 남아 있다 {p['applyBtn']}")
    check(p["crumb"] == ("세계" if lang == "ko" else "World"), f"{tag} 팝업 첫 브레드크럼 {p['crumb']!r}")
    if lang == "ko":
        page.screenshot(path=str(TMP / "hub_v22_popup_390.png"))

    # 1) 중국 선택 → 전국 734
    single(page, tile(page, "cn"))
    p = probe(page, lang)
    check(p["spots"] == 734, f"{tag} 중국 선택 → 734곳이어야 한다 ({p['spots']})")
    check(any(S_["cn"] in c for c in grp(p, "country")), f"{tag} 중국 선택 뒤 상단 국가 칩 {p['lvGroups']}")
    check(len(p["selChips"]) == 1 and S_["cn"] in p["selChips"][0], f"{tag} 팝업 선택 칩 {p['selChips']}")

    # 2) 중국 두 번 탭 → 성/직할시 구분 → 산시성 → 시안시 → 326
    double(page, tile(page, "cn"))
    p = probe(page, lang)
    stage_txt = " ".join(p["tiles"])
    check(S_["shaanxi"] in stage_txt and S_["shandong"] in stage_txt and S_["sh"] in stage_txt and S_["municipality"] in stage_txt,
          f"{tag} 중국 화면에 성/직할시 구분이 없다 {p['tiles']}")
    double(page, tile(page, "cn/shaanxi"))
    p = probe(page, lang)
    check(any(S_["xian"] in t for t in p["tiles"]), f"{tag} 산시성 안에 시안시 타일이 없다 {p['tiles']}")
    single(page, tile(page, "cn/shaanxi/xian"))
    p = probe(page, lang)
    check(p["spots"] == 326, f"{tag} 시안 선택 → 326곳 ({p['spots']})")
    check(grp(p, "city") == [S_["xianShort"]], f"{tag} 시안 선택 뒤 상단 시 칩 {p['lvGroups']}")

    # 3) 중국으로 돌아가 상하이시 선택 → 500
    single(page, page.locator('#admCrumb [data-admin-jump="cn"]'), 350)
    single(page, tile(page, "cn/municipality/sh"))
    p = probe(page, lang)
    check(p["spots"] == 500, f"{tag} 시안 + 상하이 → 500곳 ({p['spots']})")
    cities = grp(p, "city")
    check(cities == [S_["xianShort"], S_["shShort"]], f"{tag} 상단 시 칩 두 개 {cities}")

    # 4) 상하이시 두 번 탭 → 구 → 황푸구 → 354 (상하이는 구로 좁혀짐)
    double(page, tile(page, "cn/municipality/sh"))
    p = probe(page, lang)
    check(any(S_["huangpu"] in t for t in p["tiles"]) and any(S_["pudong"] in t for t in p["tiles"]),
          f"{tag} 상하이 구 타일 {p['tiles'][:4]}")
    single(page, tile(page, "cn/municipality/sh/huangpu"))
    p = probe(page, lang)
    check(p["spots"] == 354, f"{tag} 시안 + 상하이·황푸구 → 354곳 ({p['spots']})")
    low = grp(p, "district")
    check(low == [S_["shShort"] + "·" + S_["huangpu"]], f"{tag} 구 칩에 도시 소속 표시 {low}")

    # 5) 푸둥신구 추가 → 382
    single(page, tile(page, "cn/municipality/sh/pudong"))
    p = probe(page, lang)
    check(p["spots"] == 382, f"{tag} +푸둥신구 → 382곳 ({p['spots']})")
    low = grp(p, "district")
    check(low == [S_["shShort"] + "·" + S_["huangpu"], S_["shShort"] + "·" + S_["pudong"]],
          f"{tag} 구 칩 두 개(도시·구) {low}")
    check(any(S_["cn"] in c for c in grp(p, "country")) and grp(p, "city") == [S_["xianShort"], S_["shShort"]],
          f"{tag} 상단 바 국가·시 칩 {p['lvGroups']}")
    check(p["bars"] == 2, f"{tag} 구분선(|) {p['bars']}개")
    check(p["lvGroups"] and [g["lv"] for g in p["lvGroups"]] == ["country", "city", "district"],
          f"{tag} 상단 바 계층 순서 {p['lvGroups']}")

    # ---------- F. 팝업 안 재탭 해제
    # 선택 칩 1탭 해제 — 즉시(대기 없이) 반영
    n0 = len(p["selChips"])
    chip = page.locator('#admChips .adchip', has_text=S_["pudong"]).first
    chip.click()
    page.wait_for_timeout(40)
    p = probe(page, lang)
    check(len(p["selChips"]) == n0 - 1 and p["spots"] == 354, f"{tag} 팝업 칩 1탭 해제가 즉시 반영되지 않는다 {p['selChips']} {p['spots']}")
    # 선택된 타일을 다시 1탭 → 즉시 해제(황푸구) → 시안만 326
    tile(page, "cn/municipality/sh/huangpu").click()
    page.wait_for_timeout(40)
    p = probe(page, lang)
    check(p["spots"] == 326, f"{tag} 선택된 타일 재탭 즉시 해제 {p['spots']}")
    check(grp(p, "city") == [S_["xianShort"]] and grp(p, "district") == [], f"{tag} 재탭 뒤 상단 바 {p['lvGroups']}")
    check(len(p["selChips"]) == 1 and S_["xianShort"] in p["selChips"][0], f"{tag} 재탭 뒤 선택 칩 {p['selChips']}")

    # 타일 다시 1탭(선택) → 354 — 적용 버튼 없이 즉시 반영(280ms 디바운스 뒤)
    page.wait_for_timeout(400)
    tile(page, "cn/municipality/sh/huangpu").click()
    page.wait_for_timeout(430)
    p = probe(page, lang)
    check(p["spots"] == 354, f"{tag} 타일 1탭 선택 반영 {p['spots']}")
    check(grp(p, "district") == [S_["shShort"] + "·" + S_["huangpu"]], f"{tag} 선택 뒤 구 칩 {p['lvGroups']}")
    LV354 = grp(p, "district")

    # ---------- 검색 즉시 이동 (팝업 안)
    page.fill("#admQ", S_["search"])
    page.wait_for_timeout(350)
    p = probe(page, lang)
    check(len(p["res"]) >= 1, f"{tag} 검색 결과 없음 {S_['search']!r}")
    page.locator("#admRes .adresrow").first.click()
    page.wait_for_timeout(350)
    p = probe(page, lang)
    check(S_["huangpu"] in p["crumb"] and p["res"] == [], f"{tag} 검색 즉시 이동 {p['crumb']!r} / 결과 {p['res']}")

    # ---------- 닫기(✕) — 선택 유지
    page.click("#adminClose")
    page.wait_for_timeout(300)
    p = probe(page, lang)
    check(p["dlg"] is False, f"{tag} ✕ 닫기")
    check(p["spots"] == 354 and p["levels"] and grp(p, "district") == LV354,
          f"{tag} 닫은 뒤 선택 유지 {p['spots']} {p['levels']!r}")

    # ---------- G. 탭 전환: 팝업은 닫히고 선택은 그대로
    page.click("#tab-4")
    page.wait_for_timeout(450)
    p = probe(page, lang)
    check(p["dlg"] is False and p["spots"] == 354, f"{tag} 탭 4로 이동해도 선택 유지(354) {p['spots']}")
    check(p["levels"] and grp(p, "district") == LV354 and grp(p, "city") == [S_["xianShort"], S_["shShort"]],
          f"{tag} 탭 4 상단 바 유지 {p['lvGroups']}")
    check(S_["guides42"].replace(" ", "") in p["guide"].replace(" ", ""), f"{tag} 지역 가이드 한 줄 칩 {p['guide']!r}")
    check(p["guideCards"] == 0, f"{tag} 지역 가이드 칩이 기본부터 펼쳐져 있다")
    page.click("#regionGuide .rgchip")
    page.wait_for_timeout(300)
    p = probe(page, lang)
    check(p["guideCards"] == 42, f"{tag} 지역 가이드 펼치면 42장 {p['guideCards']}")

    # 탭 6(동선 지도)로 이동 — 선택 유지
    page.click("#tab-6")
    page.wait_for_timeout(500)
    p = probe(page, lang)
    check(p["spots"] == 354 and any(S_["cn"] in c for c in grp(p, "country")),
          f"{tag} 동선 지도 탭에서도 선택 유지 {p['spots']} {p['lvGroups']}")
    # 가이드·FAQ 탭은 전체 100편(중국 86 / 일본 14) 통합 유지
    page.click("#tab-3")
    page.wait_for_timeout(400)
    p = probe(page, lang)
    check(p["guideTotal"] == (86 if p["levels"] else 0), f"{tag} 가이드·FAQ 통합 목록 {p['guideTotal']}")

    # 새로고침 뒤에도 유지
    page.reload(wait_until="load")
    page.wait_for_timeout(900)
    p = probe(page, lang)
    check(p["spots"] == 354 and p["levels"] and grp(p, "district") == LV354,
          f"{tag} 새로고침 뒤 선택 유지 {p['spots']} {p['levels']!r}")

    # ---------- F2. 상단 바 칩 재탭 — 그 아래 선택까지 해제
    page.locator('#regionLevels [data-region-unsel="cn/municipality/sh/huangpu"]').click()
    page.wait_for_timeout(350)
    p = probe(page, lang)
    check(p["spots"] == 326, f"{tag} 상단 바 «상하이·황푸구» 칩 재탭 → 시안만 326 {p['spots']}")
    check(grp(p, "city") == [S_["xianShort"]] and grp(p, "district") == [], f"{tag} 상단 바 칩 해제 뒤 {p['lvGroups']}")
    page.locator('#regionLevels [data-region-unsel="cn"]').click()
    page.wait_for_timeout(350)
    p = probe(page, lang)
    check(p["levels"] is None and p["countries"] == 2, f"{tag} «중국» 칩 재탭 → 기본 상태 복귀 {p['levels']} {p['countries']}")
    check(p["guide"] == "", f"{tag} 선택을 모두 해제하면 지역 가이드 칩도 사라진다 {p['guide']!r}")
    check(p["spots"] == 326, f"{tag} 해제 뒤 이전 도시(시안) 상태 복귀 {p['spots']}")

    # ---------- 「초기화」 버튼
    single(page, page.locator("#regionOpen"), 350)
    single(page, tile(page, "cn"))
    p = probe(page, lang)
    check(p["spots"] == 734, f"{tag} 팝업 다시 열기·중국 선택 {p['spots']}")
    page.click("#adminReset")
    page.wait_for_timeout(350)
    p = probe(page, lang)
    check(p["spots"] == 326 and p["levels"] is None and p["dlg"] is True,
          f"{tag} 초기화 → 전체 해제(팝업은 열린 채) {p['spots']} {p['levels']}")

    if errs:
        fails.append(f"{tag} 콘솔 에러 {errs[:3]}")
    ctx.close()


def run_brief_scenario(b, base, lang, path):
    """브리프 시나리오 — 중국 → 상하이시 → 황푸구·푸둥신구만 선택 → 정확히 56곳."""
    tag = f"[{lang}/56]"
    S_ = S[lang]
    ctx, page, errs = open_page(b, base, path)
    single(page, page.locator("#regionOpen"), 350)
    double(page, tile(page, "cn"))
    double(page, tile(page, "cn/municipality/sh"))
    single(page, tile(page, "cn/municipality/sh/huangpu"))
    single(page, tile(page, "cn/municipality/sh/pudong"))
    p = probe(page, lang)
    check(p["spots"] == 56, f"{tag} 황푸구+푸둥신구만 56곳 ({p['spots']})")
    check(any(S_["cn"] in c for c in grp(p, "country")) and grp(p, "city") == [S_["shShort"]] and
          grp(p, "district") == [S_["shShort"] + "·" + S_["huangpu"], S_["shShort"] + "·" + S_["pudong"]],
          f"{tag} 상단 바 {p['lvGroups']}")
    check(p["bars"] == 2, f"{tag} 구분선(|) {p['bars']}개")
    page.keyboard.press("Escape")
    page.wait_for_timeout(300)
    p = probe(page, lang)
    check(p["dlg"] is False and p["spots"] == 56, f"{tag} Esc 닫기 뒤 선택 유지 {p['spots']}")
    page.click("#tab-4")
    page.wait_for_timeout(450)
    p = probe(page, lang)
    check(p["p4spots"] == 56, f"{tag} 04 목록 카드 56곳 ({p['p4spots']})")
    check(p["guide"] != "" and "📚" in p["guide"], f"{tag} 지역 가이드 칩 {p['guide']!r}")
    if lang == "ko":
        page.evaluate("() => window.scrollTo(0, 0)")
        page.wait_for_timeout(200)
        page.screenshot(path=str(TMP / "hub_v22_filtered_390.png"))
    if errs:
        fails.append(f"{tag} 콘솔 에러 {errs[:3]}")
    ctx.close()


def run_jp(b, base):
    """일본 드릴다운 — 가고시마현 → 가고시마시 → 시내·긴코만."""
    tag = "[ko/jp]"
    S_ = S["ko"]
    ctx, page, errs = open_page(b, base, "/apps/global/?c=jp")
    single(page, page.locator("#regionOpen"), 350)
    double(page, tile(page, "jp"))
    single(page, tile(page, "jp/kagoshima"))
    p = probe(page, "ko")
    check(p["spots"] == 1008, f"{tag} 가고시마현 → 1,008곳 ({p['spots']})")
    check(any(S_["jp"] in c for c in grp(p, "country")) and grp(p, "city") == [S_["kgPref"]], f"{tag} 상단 바 {p['lvGroups']}")
    double(page, tile(page, "jp/kagoshima"))
    double(page, tile(page, "jp/kagoshima/46201"))
    single(page, tile(page, "jp/kagoshima/46201/city"))
    p = probe(page, "ko")
    check(p["spots"] == 282, f"{tag} 가고시마시·시내·긴코만 → 282곳 ({p['spots']})")
    check(any(S_["jp"] in c for c in grp(p, "country")) and grp(p, "city") == [S_["kgCity"]] and
          grp(p, "district") == [S_["kgCityDistrict"]], f"{tag} 상단 바 {p['lvGroups']}")
    if errs:
        fails.append(f"{tag} 콘솔 에러 {errs[:3]}")
    ctx.close()


def main() -> int:
    TMP.mkdir(parents=True, exist_ok=True)
    httpd = serve()
    base = f"http://127.0.0.1:{PORT}"
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            for lang, path in PAGES:
                run_page(b, base, lang, path)
            for lang, path in PAGES:
                run_brief_scenario(b, base, lang, path)
            run_jp(b, base)
            b.close()
    except Exception:
        for f in fails:
            print(" -", f)
        raise
    finally:
        httpd.shutdown()
        httpd.server_close()

    if fails:
        print(f"FAIL — {len(fails)} / {checks}")
        for f in fails:
            print(" -", f)
        return 1
    print(f"==== 지역 선택 팝업·계층 필터 점검 통과 — {checks} checks, 0 failed ====")
    return 0


if __name__ == "__main__":
    sys.exit(main())
