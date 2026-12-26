#!/usr/bin/env python3
"""4단계 행정구역 「맵」 탭 + 「장소」 목록 드릴다운 점검 (2026-12-26).

    python3 tests/hub_admin_map_check.py

무엇을 확인하나 (390×844, KO·EN, 콘솔 에러 0, 가로 넘침 0px)
  ① 「동선 지도」 바로 옆에 「맵」 탭이 있고, 세계지도에 중국·일본이 강조·라벨·장소 수와 함께 뜬다
  ② 중국을 두 번 탭하면 일반 성(산시성·산둥성)과 직할시(상하이시)가 구분되어 뜬다
  ③ 상하이시를 두 번 탭하면 바로 구(황푸구·푸둥신구 …)로 내려간다 (직할시 1곳일 때 직행)
  ④ 일본 → 가고시마현 → 시·정·촌(가고시마시·기리시마시 …) 드릴다운
  ⑤ 한 번 탭 = 선택(테두리 + 상단 칩), 칩 1탭 = 해제, 다른 탭 갔다 오면 선택 초기화
  ⑥ 검색 → 결과 목록 → 누르면 해당 지역/장소로 즉시 이동
  ⑦ 「장소」 탭 목록형 드릴다운도 같은 규칙(싱글 선택 / 더블 이동 / 칩 / 검색 / 탭 전환 초기화)
  ⑧ 최하위 장소 행은 두 번 탭하면 상세 시트가 열린다
  ⑨ 스크린샷 4장 저장 (/workspace/tmp/hub_admin_{world,cn,sh,list}_390.png)
"""
from __future__ import annotations

import functools
import http.server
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
PORT = 8893

PAGES = [("ko", "/apps/global/"), ("en", "/en/apps/global/")]
S = {
    "ko": {
        "mapTab": "맵", "routeTab": "동선 지도",
        "world": "세계", "cn": "중국", "jp": "일본",
        "cn_tiles": ["산시성", "산둥성", "상하이시"],
        "sh_tiles": ["황푸구", "푸둥신구"],
        "jp_region": "가고시마현", "jp_cities": ["가고시마시", "기리시마시"],
        "search_region": "황푸", "search_place": "병마용",
        "provinces": "일반 성", "munis": "직할시",
        "district_crumb": "황푸구",
    },
    "en": {
        "mapTab": "Region Map", "routeTab": "Route map",
        "world": "World", "cn": "China", "jp": "Japan",
        "cn_tiles": ["Shaanxi", "Shandong", "Shanghai"],
        "sh_tiles": ["Huangpu", "Pudong"],
        "jp_region": "Kagoshima Prefecture", "jp_cities": ["Kagoshima", "Kirishima"],
        "search_region": "Huangpu", "search_place": "Terracotta",
        "provinces": "Provinces", "munis": "Municipalities",
        "district_crumb": "Huangpu",
    },
}

fails: list[str] = []
checks = 0


def check(cond, msg):
    global checks
    checks += 1
    if not cond:
        fails.append(msg)
    return cond


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def serve():
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", PORT), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def txt(page, sel):
    return page.evaluate(
        "s => { const e = document.querySelector(s); return e ? e.textContent.replace(/\\s+/g, ' ').trim() : ''; }", sel)


def alltxt(page, sel):
    return page.evaluate(
        "s => [...document.querySelectorAll(s)].map(e => e.textContent.replace(/\\s+/g, ' ').trim())", sel)


def single(page, locator, wait=420):
    locator.click()
    page.wait_for_timeout(wait)


def double(page, locator, wait=450):
    locator.click()
    page.wait_for_timeout(90)
    locator.click()
    page.wait_for_timeout(wait)


def shot(page, name, wrap="#admWrap-map"):
    try:
        page.evaluate("sel => { const e = document.querySelector(sel); if (e) e.scrollIntoView({block:'start'}); }", wrap)
        page.wait_for_timeout(250)
    except Exception:
        pass
    page.screenshot(path=str(TMP / name))


def run(b, base, lang, path):
    T = S[lang]
    tag = f"[{lang}]"
    ctx = b.new_context(viewport={"width": 390, "height": 844})
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append("PAGEERR " + str(e)))
    page.on("console", lambda m: errs.append("CONSOLE " + m.text) if m.type == "error" else None)
    page.goto(base + path, wait_until="load")
    page.wait_for_timeout(800)

    # ① 탭 순서 — 「동선 지도」 바로 옆에 「맵」
    tabs = alltxt(page, ".tab")
    check(len(tabs) == 7, f"{tag} 탭 7개 아님 {tabs}")
    labels = [t.replace(t[:2], "", 1) if t[:2].isdigit() else t for t in tabs]
    check(labels[5] == T["routeTab"] and labels[6] == T["mapTab"], f"{tag} 맵 탭 위치 {labels}")
    check(page.evaluate("() => document.documentElement.scrollWidth - innerWidth") == 0,
          f"{tag} 초기 390px 가로 넘침")

    # ① 세계지도
    page.click("#tab-7")
    page.wait_for_timeout(450)
    check(page.evaluate("() => document.querySelector('#panel-7').classList.contains('on')"), f"{tag} 맵 탭 안 열림")
    w = page.evaluate("""() => ({
        svg: !!document.querySelector('#admStage-map svg.adwsvg'),
        hits: document.querySelectorAll('#admStage-map .adhit').length,
        tiles: [...document.querySelectorAll('#admStage-map .adwkids .adnode')].map(e => e.textContent.replace(/\\s+/g,' ').trim()),
        overflow: document.documentElement.scrollWidth - innerWidth
    })""")
    check(w["svg"] and w["hits"] == 2, f"{tag} 세계지도 렌더 {w}")
    check(any(T["cn"] in x and "734" in x for x in w["tiles"]) and any(T["jp"] in x and "1,008" in x for x in w["tiles"]),
          f"{tag} 세계지도 국가 타일/배지 {w['tiles']}")
    check(w["overflow"] == 0, f"{tag} 맵 탭 390px 가로 넘침 {w['overflow']}")
    if lang == "ko":
        TMP.mkdir(parents=True, exist_ok=True)
        shot(page, "hub_admin_world_390.png")

    cn_tile = page.locator('#admStage-map .adwkids .adnode[data-admin-node="cn"]')
    # ⑤ 한 번 탭 = 선택 → 칩 추가 → 칩 1탭 = 해제
    single(page, cn_tile)
    check(not page.evaluate("() => document.querySelector('#admChips-map').hidden"), f"{tag} 싱글 탭 후 칩 바 안 보임")
    check(T["cn"] in txt(page, "#admChips-map"), f"{tag} 칩에 국가 이름 없음: {txt(page, '#admChips-map')}")
    check("sel" in cn_tile.get_attribute("class"), f"{tag} 선택 테두리 강조 없음")
    page.locator("#admChips-map .adchip").first.click()
    page.wait_for_timeout(200)
    check(page.evaluate("() => document.querySelector('#admChips-map').hidden"), f"{tag} 칩 1탭 후에도 칩 남음")
    check("sel" not in cn_tile.get_attribute("class"), f"{tag} 선택 해제 후 테두리 남음")

    # ② 중국 더블 탭 → 일반 성 vs 직할시 구분
    double(page, cn_tile)
    crumb = txt(page, "#admCrumb-map")
    check(T["cn"] in crumb, f"{tag} 중국 진입 브레드크럼 {crumb}")
    heads = alltxt(page, "#admStage-map .adsec > h4")
    check(any(T["provinces"] in h for h in heads) and any(T["munis"] in h for h in heads), f"{tag} 성/직할시 구분 {heads}")
    tiles = alltxt(page, "#admStage-map .adnode")
    for want in T["cn_tiles"]:
        check(any(want in x for x in tiles), f"{tag} 중국 타일에 {want} 없음 {tiles}")
    check(any("326" in x for x in tiles) and any("234" in x for x in tiles) and any("174" in x for x in tiles),
          f"{tag} 성·직할시 장소 수 {tiles}")
    if lang == "ko":
        shot(page, "hub_admin_cn_390.png")

    # ③ 상하이(직할시 1곳) 더블 탭 → 바로 구로
    muni_tile = page.locator('#admStage-map .adnode[data-admin-node="cn/municipality"]')
    check(muni_tile.count() == 1, f"{tag} 직할시 타일 없음")
    double(page, muni_tile)
    crumb = txt(page, "#admCrumb-map")
    check(T["cn"] in crumb and "상하이" in crumb or lang == "en" and "Shanghai" in crumb, f"{tag} 상하이 브레드크럼 {crumb}")
    sh = alltxt(page, "#admStage-map .adnode")
    check(len(sh) >= 10, f"{tag} 상하이 구 타일 수 {len(sh)}")
    for want in T["sh_tiles"]:
        check(any(want in x for x in sh), f"{tag} 상하이 구 타일에 {want} 없음")
    check(not any(T["munis"] == x for x in sh), f"{tag} 상하이에서 직할시 중간 단계를 또 거침")

    # ⑤ 상하이 구 싱글 = 선택(칩) → 스크린샷
    dist_tile = page.locator('#admStage-map .adnode').filter(has_text=T["sh_tiles"][0]).first
    single(page, dist_tile)
    check(T["district_crumb"] in txt(page, "#admChips-map"), f"{tag} 구 선택 칩 {txt(page, '#admChips-map')}")
    if lang == "ko":
        shot(page, "hub_admin_sh_390.png")
    # 두 번째 구 선택 → 칩 2개 → 칩 클릭으로 하나씩 해제
    dist2 = page.locator('#admStage-map .adnode').filter(has_text=T["sh_tiles"][1]).first
    single(page, dist2)
    check(len(alltxt(page, "#admChips-map .adchip")) == 2, f"{tag} 칩 2개 아님 {alltxt(page, '#admChips-map .adchip')}")
    page.locator("#admChips-map .adchip").first.click()
    page.wait_for_timeout(180)
    check(len(alltxt(page, "#admChips-map .adchip")) == 1, f"{tag} 칩 하나만 해제 안 됨")

    # ⑤ 다른 탭 갔다 오면 선택 목록 초기화
    page.click("#tab-1")
    page.wait_for_timeout(250)
    page.click("#tab-7")
    page.wait_for_timeout(400)
    check(page.evaluate("() => document.querySelector('#admChips-map').hidden"), f"{tag} 탭 전환 뒤 선택이 남음")
    check(page.locator("#admStage-map .adnode.sel").count() == 0, f"{tag} 탭 전환 뒤 선택 테두리 남음")

    # ④ 세계로 돌아가 일본 → 가고시마현 → 시·정·촌
    page.locator('#admCrumb-map .adcr[data-admin-jump=""]').first.click()
    page.wait_for_timeout(350)
    check(txt(page, "#admCrumb-map") == T["world"], f"{tag} 세계 브레드크럼 복귀 {txt(page, '#admCrumb-map')}")
    jp_tile = page.locator('#admStage-map .adwkids .adnode[data-admin-node="jp"]')
    double(page, jp_tile, wait=650)
    check(T["jp"] in txt(page, "#admCrumb-map"), f"{tag} 일본 진입 {txt(page, '#admCrumb-map')}")
    check(any(T["jp_region"] in x for x in alltxt(page, "#admStage-map .adnode")), f"{tag} 가고시마현 타일 없음")
    page.locator('#admStage-map .adnode[data-admin-node="jp/kagoshima"]').first.click()
    page.wait_for_timeout(90)
    page.locator('#admStage-map .adnode[data-admin-node="jp/kagoshima"]').first.click()
    page.wait_for_timeout(500)
    check(T["jp_region"] in txt(page, "#admCrumb-map"), f"{tag} 가고시마현 진입 {txt(page, '#admCrumb-map')}")
    jp_cities = alltxt(page, "#admStage-map .adnode")
    check(len(jp_cities) >= 25, f"{tag} 시·정·촌 타일 수 {len(jp_cities)}")
    for want in T["jp_cities"]:
        check(any(want in x for x in jp_cities), f"{tag} 시·정·촌에 {want} 없음")

    # ⑥ 검색 → 결과 누르면 즉시 이동 (지역 검색)
    page.fill("#admQ-map", T["search_region"])
    page.wait_for_timeout(350)
    res = alltxt(page, "#admRes-map .adresrow")
    check(len(res) > 0, f"{tag} 지역 검색 결과 없음 ({T['search_region']})")
    page.locator("#admRes-map .adresrow").first.click()
    page.wait_for_timeout(600)
    check(T["district_crumb"] in txt(page, "#admCrumb-map"), f"{tag} 검색 지역 이동 실패 {txt(page, '#admCrumb-map')}")
    check(page.evaluate("() => document.querySelector('#admRes-map').hidden"), f"{tag} 이동 후 검색 결과가 남음")

    # ⑥ 검색 → 장소 검색 → 결과 누르면 그 장소가 있는 구로 이동 + 선택 칩
    page.fill("#admQ-map", T["search_place"])
    page.wait_for_timeout(350)
    prow = page.locator("#admRes-map .adresrow[data-admin-jump-place]")
    check(prow.count() > 0, f"{tag} 장소 검색 결과 없음 ({T['search_place']})")
    if prow.count() > 0:
        prow.first.click()
        page.wait_for_timeout(650)
        check(page.locator("#admStage-map .adplace").count() > 0, f"{tag} 장소 검색 이동 후 장소 목록 없음")
        check(not page.evaluate("() => document.querySelector('#admChips-map').hidden"), f"{tag} 장소 검색 후 선택 칩 없음")
        check(page.locator("#admStage-map .adplace.focus").count() == 1, f"{tag} 장소 검색 후 강조 행 없음")

    # ⑧ 최하위 장소 행 두 번 탭 → 상세 시트
    first_place = page.locator("#admStage-map .adplace").first
    if first_place.count():
        page.wait_for_timeout(350)
        first_place.click()
        page.wait_for_timeout(90)
        first_place.click()
        page.wait_for_timeout(500)
        check(page.evaluate("() => { const d = document.querySelector('#placeDlg'); return !!(d && d.open); }"),
              f"{tag} 장소 행 더블 탭에 상세 시트 안 열림")
        page.evaluate("() => { const d = document.querySelector('#placeDlg'); if (d && d.open) d.close(); }")
        page.wait_for_timeout(200)

    # ⑦ 「장소」 탭 목록형 드릴다운 — 같은 규칙
    page.click("#tab-4")
    page.wait_for_timeout(500)
    check(page.locator("#admStage-list .adrow").count() == 2, f"{tag} 장소 탭 세계 목록 {page.locator('#admStage-list .adrow').count()}")
    # 싱글 = 선택
    cn_row = page.locator('#admStage-list .adnode-row[data-admin-node="cn"]')
    single(page, cn_row)
    check(T["cn"] in txt(page, "#admChips-list"), f"{tag} 목록 탭 싱글 선택 칩 {txt(page, '#admChips-list')}")
    page.locator("#admChips-list .adchip").first.click()
    page.wait_for_timeout(200)
    check(page.evaluate("() => document.querySelector('#admChips-list').hidden"), f"{tag} 목록 탭 칩 해제 실패")
    # 더블 = 하위 그룹 이동
    double(page, cn_row, wait=650)
    check(T["cn"] in txt(page, "#admCrumb-list"), f"{tag} 목록 탭 중국 진입 {txt(page, '#admCrumb-list')}")
    rows = alltxt(page, "#admStage-list .adrow")
    for want in T["cn_tiles"]:
        check(any(want in x for x in rows), f"{tag} 목록 탭 중국 행에 {want} 없음 {rows}")
    # 직할시 → 상하이 구 → 구 행 싱글 → 장소 행(들)
    row_m = page.locator('#admStage-list .adnode-row[data-admin-node="cn/municipality"]')
    double(page, row_m)
    check("Shanghai" in txt(page, "#admCrumb-list") or "상하이" in txt(page, "#admCrumb-list"), f"{tag} 목록 탭 상하이 {txt(page, '#admCrumb-list')}")
    row_d = page.locator('#admStage-list .adnode-row').filter(has_text=T["sh_tiles"][0]).first
    double(page, row_d)
    check(T["district_crumb"] in txt(page, "#admCrumb-list"), f"{tag} 목록 탭 구 진입 {txt(page, '#admCrumb-list')}")
    check(page.locator("#admStage-list .adplace").count() > 0, f"{tag} 목록 탭 구의 장소 행 없음")
    # 싱글 선택 → 칩 + 스크린샷
    single(page, page.locator("#admStage-list .adplace").first)
    check(not page.evaluate("() => document.querySelector('#admChips-list').hidden"), f"{tag} 목록 탭 장소 선택 칩 없음")
    if lang == "ko":
        shot(page, "hub_admin_list_390.png", wrap="#admWrap-list")
    # 검색 (목록 탭)
    page.fill("#admQ-list", T["search_region"])
    page.wait_for_timeout(350)
    lres = page.locator("#admRes-list .adresrow")
    check(lres.count() > 0, f"{tag} 목록 탭 검색 결과 없음")
    lres.first.click()
    page.wait_for_timeout(450)
    check(T["district_crumb"] in txt(page, "#admCrumb-list"), f"{tag} 목록 탭 검색 이동 {txt(page, '#admCrumb-list')}")
    # 탭 전환 초기화 (목록 탭)
    page.click("#tab-2")
    page.wait_for_timeout(250)
    page.click("#tab-4")
    page.wait_for_timeout(400)
    check(page.evaluate("() => document.querySelector('#admChips-list').hidden"), f"{tag} 목록 탭 전환 뒤 선택이 남음")

    # 가로 넘침 · 콘솔 에러
    check(page.evaluate("() => document.documentElement.scrollWidth - innerWidth") == 0, f"{tag} 최종 가로 넘침")
    check(not errs, f"{tag} 콘솔 에러 {errs[:3]}")
    ctx.close()


def main() -> int:
    TMP.mkdir(parents=True, exist_ok=True)
    httpd = serve()
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            for lang, path in PAGES:
                run(b, f"http://127.0.0.1:{PORT}", lang, path)
            b.close()
    finally:
        httpd.shutdown()
    print(f"\n==== 행정구역 맵·장소 목록 드릴다운 점검 {checks} checks, {len(fails)} failed ====")
    for f in fails:
        print("  - " + f)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
