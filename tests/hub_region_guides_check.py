#!/usr/bin/env python3
"""필드노트 v2.1.0 — 통합·지역 가이드 분리 표시 점검 (2026-12-26, #29444).

    python3 tests/hub_region_guides_check.py

무엇을 확인하나 (390×844, KO·EN, 콘솔 에러 0, 가로 넘침 0px)
  ① 데이터: 가이드 100편(중국 86·일본 14) 모두 scope(common|region)와 regionKeys 를 갖고,
     한·영 분류가 같다 (중국 common 14 · region 72 / 일본 region 14)
  ② 세계 최상단(맵·장소 탭)에는 지역 가이드 카드가 없고, 한 줄 통합 안내와 「가이드·FAQ 보기」만 있다
  ③ 시안시 조회(맵·장소 탭): 상단에 시안(시안시·린퉁구·화인시) 전용 가이드만 6장까지 + 더 보기로 31편 전체
     — 상하이·칭다오·옌타이 가이드가 하나도 섞이지 않는다
  ④ 상하이시 조회(맵·장소 탭): 상하이 전용 11편만, 다른 도시 가이드 0건
  ⑤ 가고시마현 조회(맵·장소 탭): 가고시마현 전용 14편만
  ⑥ 가이드·FAQ 탭: 지역 선택과 무관하게 그 나라 가이드 전체(중국 86 + 일본 14 = 100편)가 통합 목록으로 남는다
  ⑦ 7탭 · 5대 상위 카테고리 · v2.0.0 드릴다운/탭 전환 초기화 유지, 고정 「5도시」 문구 0건
  ⑧ 스크린샷 2장: /workspace/tmp/hub_v21_xian_guides_390.png, /workspace/tmp/hub_v21_sh_guides_390.png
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
PORT = 8894

PAGES = [("ko", "/apps/global/"), ("en", "/en/apps/global/")]
S = {
    "ko": {
        "mapTab": "맵",
        "world": "세계", "cn": "중국", "jp": "일본",
        "shaanxi": "산시성", "xian": "시안시", "sh": "상하이시", "kg": "가고시마현",
        "xianGuides": 31, "shGuides": 11, "kgGuides": 14,
        "common": 14, "cnTotal": 86, "jpTotal": 14,
        "more": "더 보기", "less": "접기", "worldNote": "가이드·FAQ 탭", "go": "가이드·FAQ 보기",
    },
    "en": {
        "mapTab": "Region Map",
        "world": "World", "cn": "China", "jp": "Japan",
        "shaanxi": "Shaanxi", "xian": "Xi'an", "sh": "Shanghai", "kg": "Kagoshima Prefecture",
        "xianGuides": 31, "shGuides": 11, "kgGuides": 14,
        "common": 14, "cnTotal": 86, "jpTotal": 14,
        "more": "Show more", "less": "Show less", "worldNote": "Guides & FAQ", "go": "Open Guides & FAQ",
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


def double(page, locator, wait=520):
    locator.click()
    page.wait_for_timeout(90)
    locator.click()
    page.wait_for_timeout(wait)


def card_hrefs(page, mode):
    return page.evaluate(
        "m => [...document.querySelectorAll('#admGuides-' + m + ' a.adgcard')].map(a => a.getAttribute('href'))", mode)


def card_ids(hrefs):
    out = set()
    for h in hrefs:
        parts = [x for x in h.split("/") if x]
        if parts:
            out.add(parts[-1])
    return out


def guide_ids(country):
    d = json.loads((ROOT / "assets" / "hub" / "data" / f"ko-{country}.json").read_text(encoding="utf-8"))
    return d["guides"]


def allowed_ids(country, prefixes):
    """지역 전용 가이드 id — regionKeys 가 해당 지역 노드 하나에라도 걸린 것."""
    out = set()
    for g in guide_ids(country):
        if g.get("scope") != "region":
            continue
        if any(k == p or k.startswith(p + "/") for k in g.get("regionKeys") or [] for p in prefixes):
            out.add(g["id"])
    return out


def check_data():
    for cc, total in (("cn", 86), ("jp", 14)):
        ko = guide_ids(cc)
        en = json.loads((ROOT / "assets" / "hub" / "data" / f"en-{cc}.json").read_text(encoding="utf-8"))["guides"]
        check(len(ko) == total, f"[data] {cc} 가이드 {len(ko)} != {total}")
        check({g["id"] for g in ko} == {g["id"] for g in en}, f"[data] {cc} 한·영 id 불일치")
        check(all(g.get("scope") in ("common", "region") for g in ko), f"[data] {cc} scope 누락")
        check(all(isinstance(g.get("regionKeys"), list) for g in ko), f"[data] {cc} regionKeys 누락")
        common = [g for g in ko if g["scope"] == "common"]
        check(all(not g["regionKeys"] for g in common), f"[data] {cc} common 에 regionKeys")
        check(all(g["regionKeys"] for g in ko if g["scope"] == "region"), f"[data] {cc} region 에 regionKeys 없음")
        kmap = {g["id"]: (g["scope"], g["regionKeys"]) for g in ko}
        emap = {g["id"]: (g["scope"], g["regionKeys"]) for g in en}
        check(kmap == emap, f"[data] {cc} 한·영 분류 불일치")
    cn = guide_ids("cn")
    jp = guide_ids("jp")
    check(sum(1 for g in cn if g["scope"] == "common") == 14, "[data] 중국 common 14편 아님")
    check(sum(1 for g in cn if g["scope"] == "region") == 72, "[data] 중국 region 72편 아님")
    check(all(g["scope"] == "region" for g in jp), "[data] 일본 region 14편 아님")
    check(len({("cn", g["id"]) for g in cn} | {("jp", g["id"]) for g in jp}) == 100, "[data] 통합 100편 아님")


def shot(page, name):
    try:
        page.evaluate("() => { const e = document.querySelector('.adgbox'); if (e) e.scrollIntoView({block:'start'}); }")
        page.wait_for_timeout(250)
    except Exception:
        pass
    page.screenshot(path=str(TMP / name))


def run(b, base, lang, path):
    T = S[lang]
    tag = f"[{lang}]"
    ALLOW = {
        "xian": allowed_ids("cn", ["cn/shaanxi/xian"]),
        "sh": allowed_ids("cn", ["cn/municipality/sh"]),
        "kg": allowed_ids("jp", ["jp/kagoshima"]),
    }
    OTHER = {
        "xian": allowed_ids("cn", ["cn/municipality/sh", "cn/shandong/qd", "cn/shandong/yt"]),
        "sh": allowed_ids("cn", ["cn/shaanxi/xian", "cn/shandong/qd", "cn/shandong/yt"]),
        "kg": set(),
    }
    ctx = b.new_context(viewport={"width": 390, "height": 844})
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append("PAGEERR " + str(e)))
    page.on("console", lambda m: errs.append("CONSOLE " + m.text) if m.type == "error" else None)
    page.goto(base + path, wait_until="load")
    page.wait_for_timeout(800)

    # ⑦ 7탭 · 고정 숫자 문구 없음 · 5대 상위 카테고리
    tabs = alltxt(page, ".tab")
    check(len(tabs) == 7, f"{tag} 탭 7개 아님 {tabs}")
    html = page.content()
    for bad in ("5도시", "5개 도시", "5 cities", "five cities"):
        check(bad not in html, f"{tag} 고정 숫자 문구 '{bad}' 남아 있음")
    check(page.locator("#groupChips .gchip").count() >= 5, f"{tag} 5대 상위 카테고리 칩 없음")
    check(page.evaluate("() => document.documentElement.scrollWidth - innerWidth") == 0, f"{tag} 초기 가로 넘침")

    # ② 세계 최상단 — 지역 카드 없음 + 최소 통합 안내
    page.click("#tab-7")
    page.wait_for_timeout(450)
    check(page.evaluate("() => document.querySelector('#panel-7').classList.contains('on')"), f"{tag} 맵 탭 안 열림")
    check(page.locator("#admGuides-map a.adgcard").count() == 0, f"{tag} 세계에서 지역 가이드 카드가 보임")
    wnote = txt(page, "#admGuides-map")
    check(T["worldNote"] in wnote and T["go"] in wnote, f"{tag} 세계 통합 안내 없음: {wnote}")
    box = page.evaluate("""() => {
        const g = document.querySelector('#admGuides-map .adgworld');
        const st = document.querySelector('#admStage-map .adwsvg');
        if (!g || !st) return null;
        return g.getBoundingClientRect().bottom <= st.getBoundingClientRect().top + 1;
    }""")
    check(box is True, f"{tag} 세계 안내가 그리드 위에 있지 않음")
    page.locator("#admGuides-map [data-adggo]").first.click()
    page.wait_for_timeout(450)
    check(page.evaluate("() => document.querySelector('#panel-3').classList.contains('on')"), f"{tag} 가이드·FAQ 보기 버튼 탭 이동 실패")
    page.click("#tab-7")
    page.wait_for_timeout(450)

    # ③ 시안시 — 중국 → 산시성 → 시안시
    cn_tile = page.locator('#admStage-map .adwkids .adnode[data-admin-node="cn"]')
    double(page, cn_tile, wait=600)
    double(page, page.locator('#admStage-map .adnode[data-admin-node="cn/shaanxi"]'), wait=600)
    check(T["shaanxi"] in txt(page, "#admCrumb-map"), f"{tag} 산시성 진입 실패 {txt(page, '#admCrumb-map')}")
    sha = card_hrefs(page, "map")
    check(len(sha) == 6, f"{tag} 산시성 상단 카드 6장 아님 {len(sha)}")
    check(card_ids(sha) <= ALLOW["xian"], f"{tag} 산시성 카드에 다른 지역 섞임 {sorted(card_ids(sha) - ALLOW['xian'])}")
    double(page, page.locator('#admStage-map .adnode[data-admin-node="cn/shaanxi/xian"]'), wait=600)
    check(T["xian"] in txt(page, "#admCrumb-map"), f"{tag} 시안시 진입 실패 {txt(page, '#admCrumb-map')}")
    xh = card_hrefs(page, "map")
    check(len(xh) == 6, f"{tag} 시안시 상단 카드 6장 아님 {len(xh)}")
    xids = card_ids(xh)
    check(xids <= ALLOW["xian"] and not (xids & OTHER["xian"]), f"{tag} 시안시 카드 섞임 {sorted(xids - ALLOW['xian'])}")
    check(not page.evaluate("() => document.querySelector('#admGuides-map .adgbox').hidden"), f"{tag} 시안시 가이드 배너 숨김")
    # 배너 위치 — 검색·칩 바 아래, 그리드(스테이지) 위
    above = page.evaluate("""() => {
        const b = document.querySelector('#admGuides-map .adgbox');
        const st = document.querySelector('#admStage-map .adsec');
        const sr = document.querySelector('#admQ-map').getBoundingClientRect();
        if (!b || !st) return null;
        return b.getBoundingClientRect().top >= sr.bottom - 1 && b.getBoundingClientRect().bottom <= st.getBoundingClientRect().top + 1;
    }""")
    check(above is True, f"{tag} 시안시 배너가 검색 바 아래·그리드 위에 있지 않음")
    cnt = txt(page, "#admGuides-map .adghead")
    check(T["xian"] in cnt and str(T["xianGuides"]) in cnt, f"{tag} 시안시 배너 머리글 {cnt}")
    check(T["more"] in txt(page, "#admGuides-map .adgmore"), f"{tag} 더 보기 버튼 없음")
    # 더 보기 → 31편 전체 → 접기 → 6장
    page.locator("#admGuides-map .adgmore").click()
    page.wait_for_timeout(250)
    xall = card_hrefs(page, "map")
    check(len(xall) == T["xianGuides"], f"{tag} 더 보기 후 시안 카드 {len(xall)} != {T['xianGuides']}")
    check(card_ids(xall) == ALLOW["xian"], f"{tag} 시안 전체 카드가 시안 전용과 다름")
    check(T["less"] in txt(page, "#admGuides-map .adgmore"), f"{tag} 접기 라벨 없음")
    page.locator("#admGuides-map .adgmore").click()
    page.wait_for_timeout(250)
    check(len(card_hrefs(page, "map")) == 6, f"{tag} 접기 후 카드 6장 아님")
    if lang == "ko":
        TMP.mkdir(parents=True, exist_ok=True)
        shot(page, "hub_v21_xian_guides_390.png")

    # 「장소」 목록 탭에서도 같은 지역 가이드 (같은 규칙으로 드릴다운)
    page.click("#tab-4")
    page.wait_for_timeout(450)
    l_world = txt(page, "#admGuides-list")
    check(page.locator("#admGuides-list a.adgcard").count() == 0 and T["worldNote"] in l_world,
          f"{tag} 장소 탭 세계 안내 없음: {l_world}")
    double(page, page.locator('#admStage-list .adnode-row[data-admin-node="cn"]'), wait=600)
    double(page, page.locator('#admStage-list .adnode-row[data-admin-node="cn/shaanxi"]'), wait=600)
    double(page, page.locator('#admStage-list .adnode-row[data-admin-node="cn/shaanxi/xian"]'), wait=600)
    check(T["xian"] in txt(page, "#admCrumb-list"), f"{tag} 목록 탭 시안시 진입 실패")
    lx = card_ids(card_hrefs(page, "list"))
    check(len(lx) == 6 and lx <= ALLOW["xian"], f"{tag} 목록 탭 시안 카드 섞임 {sorted(lx - ALLOW['xian'])}")
    page.locator("#admGuides-list .adgmore").click()
    page.wait_for_timeout(250)
    check(card_ids(card_hrefs(page, "list")) == ALLOW["xian"], f"{tag} 목록 탭 시안 전체 카드 불일치")

    # ④ 상하이시 — 맵 탭: 중국 → 직할시(그룹) → 상하이시
    page.click("#tab-7")
    page.wait_for_timeout(450)
    # 시안시 → 세계 → 중국 → 직할시
    page.locator('#admCrumb-map .adcr[data-admin-jump=""]').first.click()
    page.wait_for_timeout(350)
    double(page, page.locator('#admStage-map .adwkids .adnode[data-admin-node="cn"]'), wait=600)
    double(page, page.locator('#admStage-map .adnode[data-admin-node="cn/municipality"]'), wait=650)
    check(T["sh"] in txt(page, "#admCrumb-map"), f"{tag} 상하이시 진입 실패 {txt(page, '#admCrumb-map')}")
    sh = card_ids(card_hrefs(page, "map"))
    check(len(sh) == 6 and sh <= ALLOW["sh"] and not (sh & OTHER["sh"]),
          f"{tag} 상하이 카드 섞임 {sorted(sh - ALLOW['sh'])}")
    shcnt = txt(page, "#admGuides-map .adghead")
    check(T["sh"] in shcnt and str(T["shGuides"]) in shcnt, f"{tag} 상하이 배너 머리글 {shcnt}")
    page.locator("#admGuides-map .adgmore").click()
    page.wait_for_timeout(250)
    check(card_ids(card_hrefs(page, "map")) == ALLOW["sh"], f"{tag} 상하이 전체 카드가 상하이 전용과 다름")
    if lang == "ko":
        shot(page, "hub_v21_sh_guides_390.png")
    # 장소 탭 상하이시 (목록 탭은 시안시에 남아 있으니 세계로 돌아간 뒤)
    page.click("#tab-4")
    page.wait_for_timeout(450)
    page.locator('#admCrumb-list .adcr[data-admin-jump=""]').first.click()
    page.wait_for_timeout(350)
    double(page, page.locator('#admStage-list .adnode-row[data-admin-node="cn"]'), wait=600)
    double(page, page.locator('#admStage-list .adnode-row[data-admin-node="cn/municipality"]'), wait=650)
    check(T["sh"] in txt(page, "#admCrumb-list"), f"{tag} 목록 탭 상하이 진입 실패")
    lsh = card_ids(card_hrefs(page, "list"))
    check(len(lsh) == 6 and lsh <= ALLOW["sh"] and not (lsh & OTHER["sh"]),
          f"{tag} 목록 탭 상하이 카드 섞임 {sorted(lsh - ALLOW['sh'])}")

    # ⑤ 가고시마현 — 목록 탭에서 세계 → 일본 → 가고시마현
    page.locator('#admCrumb-list .adcr[data-admin-jump=""]').first.click()
    page.wait_for_timeout(350)
    double(page, page.locator('#admStage-list .adnode-row[data-admin-node="jp"]'), wait=700)
    double(page, page.locator('#admStage-list .adnode-row[data-admin-node="jp/kagoshima"]'), wait=700)
    check(T["kg"] in txt(page, "#admCrumb-list"), f"{tag} 목록 탭 가고시마현 진입 실패 {txt(page, '#admCrumb-list')}")
    kg = card_ids(card_hrefs(page, "list"))
    check(len(kg) == 6 and kg <= ALLOW["kg"], f"{tag} 목록 탭 가고시마현 카드 문제 {kg}")
    page.locator("#admGuides-list .adgmore").click()
    page.wait_for_timeout(250)
    check(card_ids(card_hrefs(page, "list")) == ALLOW["kg"], f"{tag} 목록 탭 가고시마현 전체 카드 불일치")
    kgcnt = txt(page, "#admGuides-list .adghead")
    check(T["kg"] in kgcnt and str(T["kgGuides"]) in kgcnt, f"{tag} 가고시마현 배너 머리글 {kgcnt}")
    # 맵 탭 가고시마현 (맵 탭은 상하이시에 남아 있으니 세계로 돌아간 뒤)
    page.click("#tab-7")
    page.wait_for_timeout(450)
    page.locator('#admCrumb-map .adcr[data-admin-jump=""]').first.click()
    page.wait_for_timeout(350)
    double(page, page.locator('#admStage-map .adwkids .adnode[data-admin-node="jp"]'), wait=700)
    double(page, page.locator('#admStage-map .adnode[data-admin-node="jp/kagoshima"]'), wait=700)
    check(T["kg"] in txt(page, "#admCrumb-map"), f"{tag} 맵 탭 가고시마현 진입 실패")
    kgm = card_ids(card_hrefs(page, "map"))
    check(len(kgm) == 6 and kgm <= ALLOW["kg"], f"{tag} 맵 탭 가고시마현 카드 문제 {kgm}")

    # ⑥ 가이드·FAQ 탭 — 나라 전체 가이드 통합 (중국 86 / 일본 14 → 합 100편)
    page.click("#tab-3")
    page.wait_for_timeout(500)
    g_ids_ko = {g["id"] for g in guide_ids("jp")}
    jp_list = page.evaluate("""() => [...document.querySelectorAll('#guideList details.guide')].map(d => d.id)""")
    check(len(jp_list) == T["jpTotal"], f"{tag} 일본 가이드·FAQ {len(jp_list)}편 != {T['jpTotal']}")
    check(set(jp_list) == g_ids_ko, f"{tag} 일본 가이드·FAQ id 불일치")
    page.locator('.fn-country[data-country="cn"]').first.click()
    page.wait_for_timeout(700)
    cn_ids_ko = {g["id"] for g in guide_ids("cn")}
    cn_list = page.evaluate("""() => [...document.querySelectorAll('#guideList details.guide')].map(d => d.id)""")
    check(len(cn_list) == T["cnTotal"], f"{tag} 중국 가이드·FAQ {len(cn_list)}편 != {T['cnTotal']}")
    check(set(cn_list) == cn_ids_ko, f"{tag} 중국 가이드·FAQ id 불일치")
    # 공통·지역 라벨이 붙는다 (공통 14편에 공통 라벨)
    commons = [g["id"] for g in guide_ids("cn") if g["scope"] == "common"]
    labs = page.evaluate("""() => [...document.querySelectorAll('#guideList details.guide')]
        .reduce((o, d) => { o[d.id] = (d.querySelector('.gc') || {}).textContent || ''; return o; }, {})""")
    common_word = "공통" if lang == "ko" else "Country-wide"
    check(all(common_word in labs.get(g, "") for g in commons), f"{tag} 공통 라벨 누락")
    check(len(cn_list) + len(jp_list) == 100, f"{tag} 통합 목록 100편 아님 {len(cn_list)}+{len(jp_list)}")
    # 카테고리 칩 「전체 86」
    check(str(T["cnTotal"]) in txt(page, "#gCats .chip"), f"{tag} 가이드·FAQ 전체 칩 {txt(page, '#gCats')[:60]}")

    # ⑦ 다른 탭 갔다 오면 v2.0.0 선택 초기화 규칙 유지
    page.click("#tab-7")
    page.wait_for_timeout(400)
    page.locator('#admStage-map .adnode').first.click()
    page.wait_for_timeout(120)
    page.locator('#admStage-map .adnode').first.click()
    page.wait_for_timeout(500)
    page.click("#tab-1")
    page.wait_for_timeout(250)
    page.click("#tab-7")
    page.wait_for_timeout(400)
    check(page.evaluate("() => document.querySelector('#admChips-map').hidden"), f"{tag} 탭 전환 뒤 선택 남음")

    check(page.evaluate("() => document.documentElement.scrollWidth - innerWidth") == 0, f"{tag} 최종 가로 넘침")
    check(not errs, f"{tag} 콘솔 에러 {errs[:3]}")
    ctx.close()


def main() -> int:
    TMP.mkdir(parents=True, exist_ok=True)
    check_data()
    httpd = serve()
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            for lang, path in PAGES:
                run(b, f"http://127.0.0.1:{PORT}", lang, path)
            b.close()
    finally:
        httpd.shutdown()
        httpd.server_close()
    print(f"\n==== 지역 전용 가이드 상단 표시 점검 {checks} checks, {len(fails)} failed ====")
    for f in fails:
        print("  - " + f)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
