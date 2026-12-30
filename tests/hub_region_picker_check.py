#!/usr/bin/env python3
"""필드노트 v2.3.0 — «지역 선택» 팝업 전면 고도화 점검 (2026-12-27).

    python3 tests/hub_region_picker_check.py

9가지 확정 요구사항 (+ 미저장 닫기 확인) 을 390×844 · KO/EN · 콘솔 에러 0 · 가로 넘침 0px 로 본다.
  ① × 옆 «저장» 버튼 — 팝업 안 선택/해제는 초안(draft)에만, «저장» 때 한 번에 메인 적용
     · × · 바깥 · Esc 로 미저장 상태에서 닫으려 하면 저장하고 닫기 / 저장 안 하고 닫기 / 계속 선택
  ② 국가 클릭 = 즉시 확대 이동 · 지역 한 번 = 선택/해제 · 두 번 = 하위 확대
     · 미저장 변경(또는 다수 선택) 상태에서 두 번 클릭 → 저장하고 이동 / 저장 안 하고 이동 / 취소
  ③ 재진입 상태 유지 · 3단계 색(미선택 연한 색 · 일부 선택 빗금 pattern · 전체 선택 진한 색) · 일부 선택 하위 나열
  ④ 지도 자체 viewBox 확대(중간 프레임 확인) · hover 이름 툴팁 · zoom 버튼
  ⑤ 메인 상단 바 계층 칩 — 칩 클릭 즉시 제외, 탭 이동 뒤에도 취소된 칩 없음
  ⑥ 팝업 하단 = 선택 지역 목록(계층·가나다 정렬) — × 취소, 이름 클릭 = 지도에서 강조/이동
  ⑦ 검색 = 지역 전용(장소 제외) · 빈 칸 hover/click = 이 단계에서 고를 수 있는 지역 목록 · 즉시 추가
  ⑧ 헤더 «지역 선택» 옆 국가 배지(중국 · 일본) · 옛 안내 문구 삭제
  ⑨ 빈 값 기본값 = 중국
  + 계층 필터 «가장 구체적 노드 우선 + 형제 합집합» 단계별 장소 수 (889→326→500→354→382, 56, 282 · 베이징 22·청두 22·충칭 22·항저우 22 포함)
  + 스크린샷 3장: /workspace/tmp/hub_v23_popup_world_390.png
                  /workspace/tmp/hub_v23_popup_zoom_cn_390.png
                  /workspace/tmp/hub_v23_main_bar_390.png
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
        "regionBtn": "지역 선택", "title": "지역 선택", "save": "저장", "reset": "초기화",
        "cn": "중국", "jp": "일본", "world": "세계",
        "shaanxi": "산시성", "shandong": "산둥성", "xian": "시안시", "sh": "상하이시",
        "huangpu": "황푸구", "pudong": "푸둥신구", "xianShort": "시안", "shShort": "상하이",
        "kgPref": "가고시마현", "kgCity": "가고시마시", "kgCityDistrict": "가고시마시·시내·긴코만",
        "search": "황푸", "placeSearch": "병마용", "noHit": "일치하는 지역이 없습니다",
        "levelList": "이 단계에서 선택할 수 있는 지역",
        "hintOld": "두 번 눌러 들어가세요",
        "saveMove": "저장하고 이동", "discardMove": "저장 안 하고 이동", "cancel": "취소",
        "saveClose": "저장하고 닫기", "discardClose": "저장 안 하고 닫기", "keep": "계속 선택",
        "partial": "일부 선택", "guides42": "지역 가이드 42편",
    },
    "en": {
        "regionBtn": "Regions", "title": "Choose regions", "save": "Save", "reset": "Reset",
        "cn": "China", "jp": "Japan", "world": "World",
        "shaanxi": "Shaanxi", "shandong": "Shandong", "xian": "Xi'an", "sh": "Shanghai",
        "huangpu": "Huangpu District", "pudong": "Pudong New Area", "xianShort": "Xi'an", "shShort": "Shanghai",
        "kgPref": "Kagoshima Prefecture", "kgCity": "Kagoshima", "kgCityDistrict": "Kagoshima·City & Kinko Bay",
        "search": "Huangpu", "placeSearch": "Terracotta", "noHit": "No matching region",
        "levelList": "Regions you can pick at this level",
        "hintOld": "Double-tap China or Japan",
        "saveMove": "Save and go", "discardMove": "Go without saving", "cancel": "Cancel",
        "saveClose": "Save and close", "discardClose": "Close without saving", "keep": "Keep choosing",
        "partial": "partly selected", "guides42": "Local guides · 42",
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
  const svg = q('#admSvg');
  const map = q('#admMap');
  return {
    tabs: qa('.tab').length,
    panels: qa('.panel').length,
    p4adm: qa('#panel-4 .adwrap, #panel-4 .adstage, #panel-4 #admStage').length,
    spots: qa('#spotList .spot').length,
    p4spots: qa('#panel-4 #spotList .spot').length,
    guideTotal: qa('#guideList details.guide').length,
    barOrder: q('#regionbar') ? [...q('#regionbar').children].map(e => e.id || e.className) : [],
    regionBtn: txt(q('#regionOpen')),
    toggleOn: (qa('.fn-countries .fn-country.on')[0] || {}).dataset ? qa('.fn-countries .fn-country.on')[0].dataset.country : '',
    toggles: qa('.fn-countries .fn-country').map(b => b.dataset.country),
    levels: levels ? txt(levels) : null,
    levelsChips: levels ? [...levels.querySelectorAll('.fn-lchip')].map(txt) : [],
    lvGroups: levels ? [...levels.querySelectorAll('.fn-lv')].map(g => ({lv: g.dataset.lv, chips: [...g.querySelectorAll('.fn-lchip')].map(txt)})) : [],
    bars: levels ? levels.querySelectorAll('.fn-bar').length : 0,
    dlg: q('#adminDlg') ? q('#adminDlg').open : null,
    header: txt(q('#adminDlg .dlg-h')),
    countries: qa('#admCountries [data-country-pick]').map(b => ({k: b.dataset.countryPick, t: txt(b), on: b.classList.contains('on'), part: b.classList.contains('part')})),
    saveBtn: txt(q('#adminSave')), closeBtn: txt(q('#adminClose')),
    hintOld: !!q('#adminDlg .adhint'),
    dlgText: txt(q('#adminDlg')),
    path: map ? map.dataset.path : null,
    vb: svg ? svg.getAttribute('viewBox') : null,
    crumb: txt(q('#admCrumb')),
    polys: qa('#admGeo path[data-admin-node]').map(e => ({k: e.dataset.adminNode, cls: (e.className.baseVal || e.className), fill: e.getAttribute('fill')})),
    marks: qa('#admGeo .admark').map(e => ({k: e.dataset.adminNode, cls: (e.className.baseVal || e.className), fill: (e.querySelector('.adfill') || {}).getAttribute ? e.querySelector('.adfill').getAttribute('fill') : ''})),
    patterns: qa('#admDefs pattern').length,
    sel: qa('#admSel .adselrow').map(r => ({name: txt(r.querySelector('.adselname')), k: r.dataset.adsel, x: txt(r.querySelector('.adselx'))})),
    parts: qa('#admSel .adpart').map(r => txt(r)),
    tip: q('#admTip') && !q('#admTip').hidden ? txt(q('#admTip')) : '',
    res: qa('#admRes .adresrow').map(r => ({t: txt(r), k: r.dataset.adminAdd || '', sel: r.classList.contains('sel')})),
    resHidden: q('#admRes') ? q('#admRes').hidden : null,
    resHead: txt(q('#admRes .adrhead')), resText: txt(q('#admRes')),
    qval: q('#admQ') ? q('#admQ').value : null,
    confirm: q('#admConfirm') && !q('#admConfirm').hidden ? txt(q('#admConfirm')) : '',
    confirmBtns: q('#admConfirm') && !q('#admConfirm').hidden ? qa('#admConfirm button').map(txt) : [],
    guide: q('#regionGuide') && !q('#regionGuide').hidden ? txt(q('#regionGuide')) : '',
    guideCards: qa('#regionGuide .adgcard').length,
    overflow: document.documentElement.scrollWidth - innerWidth,
    dlgOverflow: q('#adminDlg') ? q('#adminDlg').scrollWidth - q('#adminDlg').clientWidth : 0,
  };
}"""

# 폴리곤 안의 한 점(라벨 점 = 도형 안쪽 보장)을 화면 좌표로
JS_PT = """(key) => {
  const svg = document.querySelector('#admSvg');
  if (!svg) return null;
  const el = svg.querySelector('#admGeo [data-admin-node="' + key + '"]');
  if (!el) return null;
  const lx = parseFloat(el.getAttribute('data-lx')), ly = parseFloat(el.getAttribute('data-ly'));
  const pt = svg.createSVGPoint(); pt.x = lx; pt.y = ly;
  const sp = pt.matrixTransform(svg.getScreenCTM());
  return [sp.x, sp.y];
}"""


def probe(page):
    return page.evaluate(PROBE)


def open_page(b, base, path, seed=None):
    ctx = b.new_context(viewport={"width": 390, "height": 844})
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    page.goto(base + path, wait_until="load")
    page.wait_for_timeout(900)
    if seed is not None:
        page.evaluate("s => { for (const k in s) localStorage.setItem(k, s[k]); }", seed)
        page.reload(wait_until="load")
        page.wait_for_timeout(900)
    return ctx, page, errs


def pt(page, key):
    p = page.evaluate(JS_PT, key)
    assert p, f"no polygon for {key}"
    return p


def click_key(page, key, wait=260, dbl=False):
    xy = pt(page, key)
    page.mouse.click(xy[0], xy[1])
    if dbl:
        page.wait_for_timeout(90)
        page.mouse.click(xy[0], xy[1])
    page.wait_for_timeout(wait)


def open_popup(page, wait=420):
    page.click("#regionOpen")
    page.wait_for_timeout(wait)


def vb_nums(vb):
    try:
        return [float(x) for x in vb.split()]
    except Exception:
        return []


def cls_of(p, key):
    for x in p["polys"]:
        if x["k"] == key:
            return x["cls"]
    for x in p["marks"]:
        if x["k"] == key:
            return x["cls"]
    return ""


def state_of(p, key):
    c = cls_of(p, key)
    for s in ("s-full", "s-part", "s-none"):
        if s in c:
            return s
    return ""


def grp(p, lv):
    for g in p["lvGroups"]:
        if g["lv"] == lv:
            return g["chips"]
    return []


# ---------------------------------------------------------------- ①③④⑥⑦⑧⑨ main flow (KO · EN)
def run_main_flow(b, base, lang, path):
    tag = f"[{lang}]"
    S_ = S[lang]
    ctx, page, errs = open_page(b, base, path)
    p = probe(page)

    check(p["tabs"] == 6 and p["panels"] == 6, f"{tag} 6탭이 아니다 {p['tabs']}/{p['panels']}")
    check(p["p4adm"] == 0, f"{tag} 04 본문에 행정구역 박스 {p['p4adm']}")
    check(p["overflow"] == 0, f"{tag} 메인 390px 가로 넘침 {p['overflow']}")
    check(p["spots"] == 326, f"{tag} 기본 장소 목록(시안 326) {p['spots']}")
    check(S_["regionBtn"] in p["regionBtn"], f"{tag} 지역 선택 버튼 {p['regionBtn']!r}")
    check(p["barOrder"] and p["barOrder"][0] == "regionOpen", f"{tag} 지역 선택 버튼 자리 {p['barOrder']}")
    check(p["levels"] is None, f"{tag} 기본 상태에 계층 칩 {p['levels']!r}")
    check(p["dlg"] is False, f"{tag} 팝업이 처음부터 열려 있다")

    # ---------- ⑨ 빈 값 기본값 = 중국
    open_popup(page)
    p = probe(page)
    check(p["dlg"] is True, f"{tag} 팝업 열림")
    check(p["path"] == "cn", f"{tag} 빈 값 기본값이 중국이 아니다 {p['path']!r}")
    check(S_["cn"] in p["crumb"] and S_["world"] in p["crumb"], f"{tag} 기본 브레드크럼 {p['crumb']!r}")
    cn_keys = sorted(x["k"] for x in p["polys"])
    check(cn_keys == ["cn/municipality/bj", "cn/municipality/cq", "cn/municipality/sh", "cn/shaanxi", "cn/shandong", "cn/sichuan", "cn/zhejiang"], f"{tag} 중국 단계 폴리곤 {cn_keys}")
    check(all(state_of(p, k) == "s-none" for k in cn_keys), f"{tag} 기본은 모두 미선택 {[(x['k'], x['cls']) for x in p['polys']]}")
    check(len(p["sel"]) == 0, f"{tag} 기본 선택 목록 {p['sel']}")
    check(p["overflow"] == 0 and p["dlgOverflow"] == 0, f"{tag} 팝업 가로 넘침 {p['overflow']}/{p['dlgOverflow']}")
    cn_vb = vb_nums(p["vb"])
    check(len(cn_vb) == 4 and cn_vb[2] < 30, f"{tag} 중국 확대 viewBox {p['vb']}")

    # ---------- ⑧ 헤더: 국가 배지 · 저장 버튼(× 옆) · 옛 안내 삭제
    check(p["saveBtn"] == S_["save"], f"{tag} 저장 버튼 글자 {p['saveBtn']!r}")
    check("✕" in p["closeBtn"], f"{tag} 닫기 버튼 {p['closeBtn']!r}")
    cty = p["countries"]
    check(len(cty) == 2 and cty[0]["k"] == "cn" and cty[1]["k"] == "jp", f"{tag} 국가 배지 {cty}")
    check(S_["cn"] in cty[0]["t"] and S_["jp"] in cty[1]["t"], f"{tag} 국가 배지 이름 {cty}")
    check(S_["title"] in p["header"] and cty[0]["t"] in p["header"] and cty[1]["t"] in p["header"],
          f"{tag} 헤더(제목 옆 국가 목록) {p['header']!r}")
    hdr = page.evaluate("""() => {
      const s = document.querySelector('#adminSave').getBoundingClientRect();
      const x = document.querySelector('#adminClose').getBoundingClientRect();
      const d = document.querySelector('#adminDlg .dlg-h').getBoundingClientRect();
      return {saveL: s.left, saveR: s.right, closeL: x.left, closeR: x.right, dlgR: d.right, sameRow: Math.abs(s.top - x.top) < 14};
    }""")
    check(hdr["saveR"] <= hdr["closeL"] + 1 and hdr["sameRow"], f"{tag} 저장 버튼이 × 왼쪽 같은 줄이 아니다 {hdr}")
    check(p["hintOld"] is False and S_["hintOld"] not in p["dlgText"], f"{tag} 옛 안내 문구가 남아 있다")
    check(p["patterns"] >= 3, f"{tag} 빗금용 SVG pattern {p['patterns']}")

    # ---------- ④ 세계지도 → 국가 클릭 즉시 확대(viewBox 애니메이션) + hover 라벨
    page.click('#admCrumb [data-admin-jump=""]')
    page.wait_for_timeout(650)
    p = probe(page)
    check(p["path"] == "", f"{tag} 세계 단계 이동 {p['path']!r} crumb {p['crumb']!r}")
    check(sorted(x["k"] for x in p["polys"]) == ["cn", "jp"], f"{tag} 세계지도 폴리곤 {[x['k'] for x in p['polys']]}")
    xy = pt(page, "cn")
    page.mouse.move(xy[0], xy[1])
    page.wait_for_timeout(200)
    p = probe(page)
    check(S_["cn"] in p["tip"], f"{tag} 국가 hover 툴팁 {p['tip']!r}")

    # 국가 클릭 = 즉시 확대 이동 (두 번 누를 필요 없음)
    page.mouse.click(xy[0], xy[1])
    page.wait_for_timeout(70)
    mid1 = vb_nums(probe(page)["vb"])
    page.wait_for_timeout(140)
    mid2 = vb_nums(probe(page)["vb"])
    page.wait_for_timeout(500)
    p = probe(page)
    end_vb = vb_nums(p["vb"])
    check(p["path"] == "cn", f"{tag} 국가 한 번 클릭으로 중국 확대 이동 {p['path']!r}")
    check(mid1 and mid1 != [0.0, -45.0, 360.0, 300.0] and mid1 != end_vb,
          f"{tag} viewBox 가 부드럽게 확대되지 않는다 mid1={mid1} end={end_vb}")
    check(mid2 and mid2 != end_vb, f"{tag} 확대 중간 프레임이 최종과 같다 mid2={mid2} end={end_vb}")
    check(all(abs(a - b2) < 0.02 for a, b2 in zip(end_vb, cn_vb)), f"{tag} 중국 최종 viewBox {end_vb} vs {cn_vb}")

    # 지역 hover 라벨
    xy = pt(page, "cn/shaanxi")
    page.mouse.move(xy[0], xy[1])
    page.wait_for_timeout(200)
    p = probe(page)
    check(S_["shaanxi"] in p["tip"], f"{tag} 지역 hover 툴팁 {p['tip']!r}")
    page.mouse.move(4, 4)
    page.wait_for_timeout(200)
    check(probe(page)["tip"] == "", f"{tag} 지도 밖으로 나가면 툴팁이 사라진다")

    # zoom 버튼 (④ 보조)
    vb0 = vb_nums(probe(page)["vb"])
    page.click('[data-adzoom="in"]')
    page.wait_for_timeout(120)
    vbz = vb_nums(probe(page)["vb"])
    check(vbz and vbz[2] < vb0[2] * 0.9, f"{tag} 확대 버튼 {vb0} -> {vbz}")
    page.click('[data-adzoom="out"]')
    page.wait_for_timeout(120)
    check(abs(vb_nums(probe(page)["vb"])[2] - vb0[2]) < 0.05, f"{tag} 축소 버튼 복귀")

    # ---------- ① 초안(draft) — 저장 전에는 메인이 그대로
    click_key(page, "cn/shandong")
    p = probe(page)
    check(state_of(p, "cn/shandong") == "s-full", f"{tag} 한 번 클릭 = 선택(진한 색) {cls_of(p, 'cn/shandong')}")
    check(state_of(p, "cn/shaanxi") == "s-none", f"{tag} 안 고른 지역 {cls_of(p, 'cn/shaanxi')}")
    check(len(p["sel"]) == 1 and S_["shandong"] in p["sel"][0]["name"], f"{tag} 초안 선택 목록 {p['sel']}")
    check(p["spots"] == 326 and p["levels"] is None, f"{tag} 저장 전 메인이 바뀌었다 spots={p['spots']} levels={p['levels']!r}")
    check(S_["cn"] in p["tip"] or S_["shandong"] in p["tip"], f"{tag} 선택 뒤 툴팁 {p['tip']!r}")

    # 같은 지역 다시 한 번 = 해제
    page.wait_for_timeout(380)
    click_key(page, "cn/shandong")
    p = probe(page)
    check(state_of(p, "cn/shandong") == "s-none" and len(p["sel"]) == 0, f"{tag} 재클릭 해제 {p['sel']}")

    # 다시 선택하고 × 로 닫기 → 미저장 확인 (저장하고 닫기 / 저장 안 하고 닫기 / 계속 선택)
    page.wait_for_timeout(380)
    click_key(page, "cn/shandong")
    page.click("#adminClose")
    page.wait_for_timeout(200)
    p = probe(page)
    check(p["confirm"] != "" and S_["saveClose"] in p["confirmBtns"] and S_["discardClose"] in p["confirmBtns"] and S_["keep"] in p["confirmBtns"],
          f"{tag} × 닫기 미저장 확인창 {p['confirmBtns']}")
    check(p["dlg"] is True, f"{tag} 확인 중 팝업이 닫혔다")
    page.click("#admConfCancel")
    page.wait_for_timeout(200)
    p = probe(page)
    check(p["confirm"] == "" and p["dlg"] is True and len(p["sel"]) == 1, f"{tag} 계속 선택 → 팝업 유지 {p['sel']}")

    # Esc 로 닫기 → 확인 → 저장 안 하고 닫기
    page.keyboard.press("Escape")
    page.wait_for_timeout(250)
    p = probe(page)
    check(p["confirm"] != "" and S_["discardClose"] in p["confirmBtns"], f"{tag} Esc 미저장 확인창 {p['confirm']!r}")
    page.click("#admConfDiscard")
    page.wait_for_timeout(300)
    p = probe(page)
    check(p["dlg"] is False, f"{tag} 저장 안 하고 닫기 → 닫힘")
    check(p["spots"] == 326 and p["levels"] is None, f"{tag} 저장 안 하고 닫은 뒤 메인 유지 spots={p['spots']}")

    # 바깥(백드롭) 클릭으로 닫기 → 확인 → 저장하고 닫기
    open_popup(page)
    p = probe(page)
    check(len(p["sel"]) == 0 and p["path"] == "cn", f"{tag} 닫았다 다시 열면 초안이 저장본에서 시작 {p['sel']} {p['path']}")
    click_key(page, "cn/shandong")
    page.mouse.click(4, 4)          # dialog 바깥
    page.wait_for_timeout(250)
    p = probe(page)
    check(p["confirm"] != "" and p["dlg"] is True, f"{tag} 바깥 클릭 미저장 확인창 {p['confirm']!r}")
    page.click("#admConfSave")
    page.wait_for_timeout(500)
    p = probe(page)
    check(p["dlg"] is False, f"{tag} 저장하고 닫기 → 닫힘")
    check(p["spots"] == 301, f"{tag} 산둥성 저장 → 301곳 ({p['spots']})")
    check(p["toggleOn"] == "cn" and p["levels"] and S_["shandong"] in p["levels"], f"{tag} 저장 뒤 상단 바 {p['levels']!r} toggle={p['toggleOn']!r}")
    check(p["toggles"] == ["cn", "jp"], f"{tag} 저장 뒤에도 국가 버튼 중국·일본 그대로 {p['toggles']}")
    check(p["levelsChips"] and any(S_["shandong"] in c for c in p["levelsChips"]), f"{tag} 상단 바 산둥성 칩 {p['levelsChips']}")

    # ---------- ③ 재진입: 저장 상태가 지도에 그대로 (산둥성 전체 선택 = 진한 색)
    open_popup(page)
    p = probe(page)
    check(p["path"] == "cn", f"{tag} 재진입 단계 {p['path']}")
    check(state_of(p, "cn/shandong") == "s-full", f"{tag} 재진입 산둥성 상태 {cls_of(p, 'cn/shandong')}")
    check(len(p["sel"]) == 1 and S_["shandong"] in p["sel"][0]["name"], f"{tag} 재진입 선택 목록 {p['sel']}")
    check(any(c["part"] or c["on"] for c in p["countries"]), f"{tag} 헤더 국가 배지 상태 {p['countries']}")

    # ---------- ⑦ 검색: 지역 전용 (장소는 안 나온다)
    page.fill("#admQ", S_["placeSearch"])
    page.wait_for_timeout(300)
    p = probe(page)
    check(len(p["res"]) == 0 and S_["noHit"] in p["resText"], f"{tag} 장소 검색이 결과에 나온다 {p['res'][:3]}")
    page.fill("#admQ", S_["search"])
    page.wait_for_timeout(300)
    p = probe(page)
    check(any(r["k"] == "cn/municipality/sh/huangpu" for r in p["res"]), f"{tag} 지역 검색 결과 {p['res'][:4]}")
    check(all(r["k"].count("/") >= 2 for r in p["res"]), f"{tag} 검색 결과에 장소가 섞였다 {p['res'][:4]}")
    row = page.locator('#admRes .adresrow[data-admin-add="cn/municipality/sh/huangpu"]').first
    row.click()
    page.wait_for_timeout(750)
    p = probe(page)
    check(len(p["sel"]) == 2 and any(S_["huangpu"] in r["name"] for r in p["sel"]), f"{tag} 검색 선택 = 초안 즉시 추가 {p['sel']}")
    check(p["path"] == "cn/municipality/sh", f"{tag} 검색 선택 뒤 지도 이동 {p['path']}")
    check(state_of(p, "cn/municipality/sh/huangpu") == "s-full", f"{tag} 검색 선택 지역 상태 {cls_of(p, 'cn/municipality/sh/huangpu')}")
    check(p["spots"] == 301, f"{tag} 검색 선택만으로 메인이 바뀌면 안 된다 {p['spots']}")
    check(p["qval"] == "" and p["resHidden"] is True, f"{tag} 선택 뒤 검색창 정리 {p['qval']!r}")

    # ---------- ⑥ 하단 목록: 계층 정렬 · × 취소 · 이름 클릭 = 지도 강조/이동
    names = [r["name"] for r in p["sel"]]
    check(S_["shandong"] in names[0] and S_["huangpu"] in names[1], f"{tag} 하단 목록 계층 정렬 {names}")
    check(p["parts"] and any(S_["shShort"] in t and S_["huangpu"] in t for t in p["parts"]), f"{tag} 일부 선택 지역 아래 하위 목록 {p['parts']}")
    # 이름 클릭 → 지도에서 그 지역을 강조/이동 (산둥성 = 현재 단계에 없음 → 중국 단계로 이동 + 확대)
    page.locator('#admSel .adselname', has_text=S_["shandong"]).first.click()
    page.wait_for_timeout(750)
    p = probe(page)
    check(p["path"] == "cn", f"{tag} 목록 이름 클릭 → 그 지역 단계로 이동 {p['path']}")
    check("focus" in cls_of(p, "cn/shandong"), f"{tag} 목록 이름 클릭 → 지도 강조 {cls_of(p, 'cn/shandong')}")
    check(S_["shandong"] in p["tip"], f"{tag} 강조 지역 라벨 {p['tip']!r}")
    # 부분 선택(상하이시) 은 빗금(pattern) — ③
    check(state_of(p, "cn/municipality/sh") == "s-part", f"{tag} 상하이시 일부 선택 상태 {cls_of(p, 'cn/municipality/sh')}")
    sh_fill = [x["fill"] for x in p["polys"] if x["k"] == "cn/municipality/sh"][0]
    check("url(#adph" in sh_fill, f"{tag} 일부 선택 fill 이 빗금 pattern 이 아니다 {sh_fill}")
    check(state_of(p, "cn/shandong") == "s-full", f"{tag} 산둥성 전체 선택 유지 {cls_of(p, 'cn/shandong')}")
    # 중국 단계 전체 보기로 돌아와 상하이시(일부 선택 = 빗금) 에 hover → 하위 선택 나열
    page.click('#admCrumb [data-admin-jump="cn"]')
    page.wait_for_timeout(650)
    page.mouse.move(4, 4)
    page.wait_for_timeout(200)
    p = probe(page)
    check(state_of(p, "cn/municipality/sh") == "s-part", f"{tag} 중국 단계 상하이시 일부 선택 {cls_of(p, 'cn/municipality/sh')}")
    sh_fill = [x["fill"] for x in p["polys"] if x["k"] == "cn/municipality/sh"][0]
    check("url(#adph" in sh_fill, f"{tag} 일부 선택 fill 이 빗금 pattern 이 아니다 {sh_fill}")
    xy = pt(page, "cn/municipality/sh")
    page.mouse.move(xy[0], xy[1])
    page.wait_for_timeout(250)
    p = probe(page)
    check(S_["huangpu"] in p["tip"], f"{tag} 일부 선택 지역 툴팁에 하위 선택 나열 {p['tip']!r}")
    page.mouse.move(4, 4)
    page.wait_for_timeout(150)

    # 스크린샷 — 중국 확대 + 3단계 색/빗금 + 하단 선택 목록 (ko)
    if lang == "ko":
        page.wait_for_timeout(150)
        page.screenshot(path=str(TMP / "hub_v23_popup_zoom_cn_390.png"))

    # 목록 × 취소 → 초안에서 즉시 제거 (메인은 그대로)
    page.locator('#admSel .adselrow', has_text=S_["shandong"]).locator(".adselx").click()
    page.wait_for_timeout(350)
    p = probe(page)
    check(len(p["sel"]) == 1 and S_["huangpu"] in p["sel"][0]["name"], f"{tag} 목록 × 취소 {p['sel']}")
    check(state_of(p, "cn/shandong") == "s-none", f"{tag} × 취소 지도 반영 {cls_of(p, 'cn/shandong')}")
    check(p["spots"] == 301, f"{tag} × 취소도 저장 전 메인 미변경 {p['spots']}")
    # 되돌리기: 산둥성 다시 추가 (검색으로: '산둥'/'Shandong')
    page.fill("#admQ", S_["shandong"])
    page.wait_for_timeout(280)
    page.locator('#admRes .adresrow', has_text=S_["shandong"]).first.click()
    page.wait_for_timeout(650)

    # ---------- 빈 입력 검색창: hover / click → 이 단계에서 고를 수 있는 지역 목록
    page.fill("#admQ", "")
    page.wait_for_timeout(200)
    page.mouse.move(4, 4)
    page.wait_for_timeout(200)
    page.hover("#admSearch")
    page.wait_for_timeout(300)
    p = probe(page)
    check(p["resHidden"] is False and len(p["res"]) >= 1, f"{tag} 빈 검색창 hover 목록 {p['resHidden']} {p['res']}")
    check(S_["levelList"] in p["resHead"], f"{tag} 빈 검색창 목록 제목 {p['resHead']!r}")
    check(p["overflow"] == 0 and p["dlgOverflow"] == 0, f"{tag} 검색 목록 뒤 가로 넘침 {p['overflow']}/{p['dlgOverflow']}")
    page.click("#admQ")
    page.wait_for_timeout(250)
    p = probe(page)
    check(p["resHidden"] is False and len(p["res"]) >= 1, f"{tag} 빈 검색창 클릭 목록 {p['res']}")
    page.mouse.move(4, 4)
    page.wait_for_timeout(250)
    check(probe(page)["resHidden"] is True, f"{tag} 검색창 밖으로 나가면 빈 목록이 닫힌다")
    # 목록에서 고르기 = 즉시 초안 추가 (이 단계의 지역)
    page.click("#admQ")
    page.wait_for_timeout(250)
    check(probe(page)["resHidden"] is False, f"{tag} 빈 검색창 다시 클릭 → 목록")
    before = len(probe(page)["sel"])
    page.locator('#admRes .adresrow').first.click()
    page.wait_for_timeout(650)
    p = probe(page)
    check(len(p["sel"]) == before + 1, f"{tag} 빈 목록에서 고르면 초안에 추가 {before} -> {len(p['sel'])}")

    # ---------- ① 저장 → 메인 한 번에 적용
    page.click("#adminSave")
    page.wait_for_timeout(650)
    p = probe(page)
    check(p["dlg"] is False, f"{tag} 저장 → 팝업 닫힘")
    check(p["levels"] is not None, f"{tag} 저장 → 상단 바 계층 칩 {p['levels']!r}")
    check(p["spots"] > 0, f"{tag} 저장 뒤 목록 {p['spots']}")
    if lang == "ko":
        page.evaluate("() => window.scrollTo(0, 0)")
        page.wait_for_timeout(250)
        page.screenshot(path=str(TMP / "hub_v23_main_bar_390.png"))
    check(p["overflow"] == 0, f"{tag} 저장 뒤 메인 가로 넘침 {p['overflow']}")
    if errs:
        fails.append(f"{tag} 콘솔 에러 {errs[:3]}")
    ctx.close()


# ---------------------------------------------------------------- ② 두 번 클릭 확대 + 확인창
def run_double_confirm(b, base, lang, path):
    tag = f"[{lang}/dbl]"
    S_ = S[lang]
    ctx, page, errs = open_page(b, base, path)
    open_popup(page)

    # 초안: 산둥성 하나 선택 (미저장)
    click_key(page, "cn/shandong")
    # 상하이를 두 번 클릭 → 첫 클릭 선택은 되돌리고 확인창
    click_key(page, "cn/municipality/sh", wait=260, dbl=True)
    p = probe(page)
    check(p["confirm"] != "" and S_["saveMove"] in p["confirmBtns"] and S_["discardMove"] in p["confirmBtns"] and S_["cancel"] in p["confirmBtns"],
          f"{tag} 두 번 클릭 미저장 확인창 {p['confirmBtns']}")
    check(len(p["sel"]) == 1 and S_["shandong"] in p["sel"][0]["name"] and state_of(p, "cn/municipality/sh") == "s-none",
          f"{tag} 두 번 클릭은 선택을 남기지 않는다 {p['sel']} {cls_of(p, 'cn/municipality/sh')}")
    check(p["path"] == "cn", f"{tag} 확인 중에는 이동하지 않는다 {p['path']}")
    page.click("#admConfCancel")
    page.wait_for_timeout(200)
    p = probe(page)
    check(p["confirm"] == "" and p["path"] == "cn" and len(p["sel"]) == 1, f"{tag} 취소 → 그 자리 유지 {p['sel']}")

    # 다시 두 번 클릭 → 저장하고 이동 (지금 초안 = 산둥성만 저장)
    page.wait_for_timeout(400)
    click_key(page, "cn/municipality/sh", wait=260, dbl=True)
    check(probe(page)["confirm"] != "", f"{tag} 두 번째 확인창")
    page.click("#admConfSave")
    page.wait_for_timeout(900)
    p = probe(page)
    check(p["dlg"] is True and p["path"] == "cn/municipality/sh", f"{tag} 저장하고 이동 → 상하이 확대 {(p['dlg'], p['path'])}")
    check(S_["sh"] in p["crumb"], f"{tag} 브레드크럼 {p['crumb']!r}")
    check(len(p["polys"]) == 16, f"{tag} 상하이 구 폴리곤 {len(p['polys'])}")
    check(p["spots"] == 301, f"{tag} 저장하고 이동 → 초안(산둥성) 저장 301곳 ({p['spots']})")
    check(len(p["sel"]) == 1 and S_["shandong"] in p["sel"][0]["name"], f"{tag} 저장 뒤 선택 목록 {p['sel']}")

    # 초안을 바꿔(다수 + 미저장) 두고, 산둥성을 두 번 클릭 → 확인창 → 저장 안 하고 이동
    click_key(page, "cn/municipality/sh/huangpu")
    page.wait_for_timeout(200)
    page.click('#admCrumb [data-admin-jump="cn"]')
    page.wait_for_timeout(650)
    page.wait_for_timeout(400)
    click_key(page, "cn/shandong", wait=260, dbl=True)
    p = probe(page)
    check(p["confirm"] != "" and S_["discardMove"] in p["confirmBtns"], f"{tag} 다수·미저장 두 번 클릭 확인창 {p['confirm']!r}")
    page.click("#admConfDiscard")
    page.wait_for_timeout(800)
    p = probe(page)
    check(p["path"] == "cn/shandong", f"{tag} 저장 안 하고 이동 → 산둥성 확대 {p['path']}")
    check(sorted(x["k"] for x in p["polys"]) == ["cn/shandong/qd", "cn/shandong/yt"], f"{tag} 산둥성 시 폴리곤 {[x['k'] for x in p['polys']]}")
    check(p["spots"] == 301 and len(p["sel"]) == 2, f"{tag} 저장 안 하고 이동 → 메인 유지·초안 유지 {p['spots']} {p['sel']}")

    # 초안에 미저장 변경이 있으니 × 는 확인창을 띄운다 → 저장 안 하고 닫기 → 메인 유지
    page.click("#adminClose")
    page.wait_for_timeout(250)
    p = probe(page)
    check(p["confirm"] != "" and S_["discardClose"] in p["confirmBtns"], f"{tag} 미저장 상태 × 확인창 {p['confirmBtns']}")
    page.click("#admConfDiscard")
    page.wait_for_timeout(300)
    p = probe(page)
    check(p["dlg"] is False and p["spots"] == 301, f"{tag} 저장 안 하고 닫기 → 메인 유지 {p['spots']}")

    # 다시 열면 저장본(산둥성 1개) 그대로 → 변경 없이 × → 확인창 없이 바로 닫힘
    open_popup(page)
    p = probe(page)
    check(len(p["sel"]) == 1 and S_["shandong"] in p["sel"][0]["name"], f"{tag} 재열기 초안=저장본 {p['sel']}")
    page.click("#adminClose")
    page.wait_for_timeout(250)
    p = probe(page)
    check(p["dlg"] is False and p["confirm"] == "", f"{tag} 변경 없으면 확인창 없이 닫힘 {p['confirm']!r}")
    if errs:
        fails.append(f"{tag} 콘솔 에러 {errs[:3]}")
    ctx.close()


# ---------------------------------------------------------------- 필터 단계별 수 (v2.2 회귀) + ⑤ 상단 바
def run_filter_steps(b, base):
    tag = "[ko/filter]"
    S_ = S["ko"]
    ctx, page, errs = open_page(b, base, "/apps/global/")
    open_popup(page)

    # 1) 국가 배지로 중국 전체 → 저장 → 889
    page.click('#admCountries [data-country-pick="cn"]')
    page.wait_for_timeout(250)
    p = probe(page)
    check(len(p["sel"]) == 1 and S_["cn"] in p["sel"][0]["name"], f"{tag} 국가 배지 선택 {p['sel']}")
    page.click("#adminSave")
    page.wait_for_timeout(600)
    p = probe(page)
    check(p["spots"] == 889, f"{tag} 중국 전체 889 ({p['spots']})")
    check(p["toggleOn"] == "cn" and p["toggles"] == ["cn", "jp"], f"{tag} 상단 바 국가 버튼 {p['toggleOn']!r} {p['toggles']}")

    # 2) 다시 열면 세계(중국 선택 상태) → 중국 확대 → 산시성 두 번 → 드롭다운에서 시안시 → 저장 → 326
    open_popup(page)
    p = probe(page)
    check(p["path"] == "" and state_of(p, "cn") == "s-full", f"{tag} 국가만 선택 시 재진입 지도 {p['path']} {cls_of(p, 'cn')}")
    click_key(page, "cn", wait=650)
    p = probe(page)
    check(p["path"] == "cn", f"{tag} 세계에서 중국 클릭 → 확대 {p['path']}")
    click_key(page, "cn/shaanxi", wait=250, dbl=True)      # draft == saved [cn], 1개 → 확인창 없이 이동
    p = probe(page)
    check(p["confirm"] == "" and p["path"] == "cn/shaanxi", f"{tag} 산시성 확대 {p['path']} conf={p['confirm']!r}")
    check([x["k"] for x in p["polys"]] == ["cn/shaanxi/xian"], f"{tag} 산시성 단계 폴리곤 {[x['k'] for x in p['polys']]}")
    page.click("#admQ")
    page.wait_for_timeout(250)
    p = probe(page)
    check(any(r["k"] == "cn/shaanxi/xian" for r in p["res"]), f"{tag} 빈 검색 목록에 시안시 {p['res']}")
    page.locator('#admRes .adresrow[data-admin-add="cn/shaanxi/xian"]').first.click()
    page.wait_for_timeout(700)
    page.click("#adminSave")
    page.wait_for_timeout(600)
    p = probe(page)
    check(p["spots"] == 326, f"{tag} 시안 326 ({p['spots']})")
    check(grp(p, "city") == [S_["xianShort"]], f"{tag} 326 상단 시 칩 {p['lvGroups']}")

    # 3) + 상하이시 → 500
    open_popup(page)
    page.click('#admCrumb [data-admin-jump="cn"]')
    page.wait_for_timeout(650)
    click_key(page, "cn/municipality/sh")
    page.wait_for_timeout(200)
    page.click("#adminSave")
    page.wait_for_timeout(600)
    p = probe(page)
    check(p["spots"] == 500, f"{tag} 시안+상하이 500 ({p['spots']})")
    check(grp(p, "city") == [S_["xianShort"], S_["shShort"]], f"{tag} 500 상단 시 칩 {grp(p, 'city')}")

    # 4) 상하이 두 번(다수 선택 → 확인창) → 저장 안 하고 이동 → 황푸구 → 354
    open_popup(page)
    page.click('#admCrumb [data-admin-jump="cn"]')
    page.wait_for_timeout(650)
    page.wait_for_timeout(400)
    click_key(page, "cn/municipality/sh", wait=250, dbl=True)
    check(probe(page)["confirm"] != "", f"{tag} 상하이 두 번 확인창")
    page.click("#admConfDiscard")
    page.wait_for_timeout(800)
    click_key(page, "cn/municipality/sh/huangpu")
    page.wait_for_timeout(200)
    page.click("#adminSave")
    page.wait_for_timeout(600)
    p = probe(page)
    check(p["spots"] == 354, f"{tag} 시안+상하이·황푸구 354 ({p['spots']})")
    check(grp(p, "district") == [S_["shShort"] + "·" + S_["huangpu"]], f"{tag} 354 구 칩 {grp(p, 'district')}")

    # 5) + 푸둥신구 → 382
    open_popup(page)
    p = probe(page)
    check(p["path"] == "cn/municipality/sh", f"{tag} 최심 선택(황푸구)의 부모 단계로 재진입 {p['path']}")
    click_key(page, "cn/municipality/sh/pudong")
    page.wait_for_timeout(200)
    page.click("#adminSave")
    page.wait_for_timeout(600)
    p = probe(page)
    check(p["spots"] == 382, f"{tag} +푸둥신구 382 ({p['spots']})")
    check(grp(p, "district") == [S_["shShort"] + "·" + S_["huangpu"], S_["shShort"] + "·" + S_["pudong"]], f"{tag} 382 구 칩 {grp(p, 'district')}")
    check(p["bars"] == 1 and [g["lv"] for g in p["lvGroups"]] == ["city", "district"], f"{tag} 상단 바 계층 {p['lvGroups']}")
    check(p["toggleOn"] == "cn" and p["toggles"] == ["cn", "jp"], f"{tag} 상단 바 국가 버튼 {p['toggleOn']!r} {p['toggles']}")
    check(p["guide"] != "" and "📚" in p["guide"] and "가이드" in p["guide"], f"{tag} 지역 가이드 칩 {p['guide']!r}")
    check(p["guideCards"] == 0, f"{tag} 지역 가이드 기본 접힘")

    # ---------- ⑤ 상단 바: 칩 클릭 즉시 제외
    page.locator('#regionLevels [data-region-unsel="cn/shaanxi/xian"]').click()
    page.wait_for_timeout(350)
    p = probe(page)
    check(p["spots"] == 56, f"{tag} 상단 바 «시안» 칩 즉시 제외 → 56 ({p['spots']})")
    check(not any(S_["xianShort"] in c and S_["shShort"] not in c for c in p["levelsChips"]), f"{tag} 제외된 시안 칩 제거 {p['levelsChips']}")
    check(grp(p, "district") == [S_["shShort"] + "·" + S_["huangpu"], S_["shShort"] + "·" + S_["pudong"]], f"{tag} 남은 선택 유지 {grp(p, 'district')}")

    # 탭을 옮겨도 취소된 칩이 없고 남은 선택은 그대로
    page.click("#tab-4")
    page.wait_for_timeout(500)
    p = probe(page)
    check(p["p4spots"] == 56, f"{tag} 04 목록 56 ({p['p4spots']})")
    check(p["levels"] and not any(c.strip().startswith(S_["xianShort"]) for c in p["levelsChips"]), f"{tag} 탭 이동 뒤 상단 바 {p['levelsChips']}")
    check(grp(p, "district") == [S_["shShort"] + "·" + S_["huangpu"], S_["shShort"] + "·" + S_["pudong"]], f"{tag} 탭 이동 뒤 남은 선택 {grp(p, 'district')}")
    page.click("#tab-6")
    page.wait_for_timeout(500)
    p = probe(page)
    check(p["spots"] == 56 and not any(c.strip().startswith(S_["xianShort"]) for c in p["levelsChips"]), f"{tag} 동선 지도 탭 유지 {p['levelsChips']}")
    page.click("#tab-3")
    page.wait_for_timeout(450)
    check(probe(page)["guideTotal"] == 90, f"{tag} 가이드·FAQ 통합 90편 {probe(page)['guideTotal']}")
    if errs:
        fails.append(f"{tag} 콘솔 에러 {errs[:3]}")
    ctx.close()


# ---------------------------------------------------------------- 브리프 시나리오: 황푸구+푸둥신구만 56
def run_brief_scenario(b, base, lang, path):
    tag = f"[{lang}/56]"
    S_ = S[lang]
    ctx, page, errs = open_page(b, base, path)
    open_popup(page)
    # 상하이 두 번 → 구 화면 (초안 비어 있음 → 확인창 없음)
    click_key(page, "cn/municipality/sh", wait=650, dbl=True)
    p = probe(page)
    check(p["confirm"] == "" and p["path"] == "cn/municipality/sh", f"{tag} 상하이 구 화면 {p['path']} conf={p['confirm']!r}")
    click_key(page, "cn/municipality/sh/huangpu")
    click_key(page, "cn/municipality/sh/pudong")
    p = probe(page)
    check(p["spots"] == 326 and len(p["sel"]) == 2, f"{tag} 저장 전 메인 유지 {p['spots']} {len(p['sel'])}")
    page.click("#adminSave")
    page.wait_for_timeout(650)
    p = probe(page)
    check(p["spots"] == 56, f"{tag} 황푸구+푸둥신구만 56곳 ({p['spots']})")
    check(p["toggleOn"] == "cn" and grp(p, "city") == [S_["shShort"]] and
          grp(p, "district") == [S_["shShort"] + "·" + S_["huangpu"], S_["shShort"] + "·" + S_["pudong"]],
          f"{tag} 상단 바 toggle={p['toggleOn']!r} {p['lvGroups']}")
    check(p["guide"] != "" and "📚" in p["guide"], f"{tag} 지역 가이드 칩 {p['guide']!r}")
    # 다시 열면 선택 상태 그대로
    open_popup(page)
    p = probe(page)
    check(state_of(p, "cn/municipality/sh/huangpu") == "s-full" and state_of(p, "cn/municipality/sh/pudong") == "s-full",
          f"{tag} 재진입 지도 상태 {[(x['k'].split('/')[-1], x['cls']) for x in p['polys'] if 's-part' in x['cls'] or 's-full' in x['cls']]}")
    check(len(p["sel"]) == 2 and p["parts"] and S_["shShort"] in p["parts"][0] and S_["huangpu"] in p["parts"][0],
          f"{tag} 재진입 목록 {p['sel']} {p['parts']}")
    if errs:
        fails.append(f"{tag} 콘솔 에러 {errs[:3]}")
    ctx.close()


# ---------------------------------------------------------------- 일본 흐름
def run_jp(b, base):
    tag = "[ko/jp]"
    ctx, page, errs = open_page(b, base, "/apps/global/?c=jp")
    open_popup(page)
    p = probe(page)
    check(p["path"] == "cn", f"{tag} 빈 값 기본값 중국 {p['path']}")
    page.click('#admCrumb [data-admin-jump=""]')
    page.wait_for_timeout(650)
    p = probe(page)
    check(p["path"] == "" and sorted(x["k"] for x in p["polys"]) == ["cn", "jp"], f"{tag} 세계 {p['path']}")
    click_key(page, "jp", wait=650)
    p = probe(page)
    # 2026-12-29 v2.8.0 — 일본은 중국의 성 묶음과 같은 구조: «가고시마현» 하나의 통합 폴리곤으로 보인다
    # (예전에는 jp/kagoshima 폴리곤 29개를 reuse 해 29개 시·정·촌으로 쪼개져 보였다)
    check(p["path"] == "jp" and len(p["polys"]) == 1 and p["polys"][0]["k"] == "jp/kagoshima",
          f"{tag} 일본 클릭 → 가고시마현 단일 묶음 {p['path']} n={len(p['polys'])} {[x['k'] for x in p['polys']][:3]}")
    check(len(p["marks"]) == 0, f"{tag} 가고시마현 단계에 개별 마커 {len(p['marks'])}")
    jp_vb = vb_nums(p["vb"])
    check(len(jp_vb) == 4 and abs(jp_vb[2] - 3.99) < 0.05, f"{tag} 가고시마현 확대 viewBox {p['vb']}")
    check(S["ko"]["jp"] in p["crumb"], f"{tag} 브레드크럼 {p['crumb']!r}")
    # hover = «현 · 가고시마현 · 1,008곳» — 중국의 «성 · 산시성» 처럼 현 단위 하나로 읽힌다
    jxy = pt(page, "jp/kagoshima")
    page.mouse.move(jxy[0], jxy[1])
    page.wait_for_timeout(250)
    p = probe(page)
    check(S["ko"]["kgPref"] in p["tip"] and "1,008" in p["tip"] and p["tip"].count("가고시마현") == 1,
          f"{tag} 가고시마현 툴팁 {p['tip']!r}")
    page.mouse.move(4, 4)
    page.wait_for_timeout(150)
    # 한 번 누르면 가고시마현 전체(1,008곳)가 한 묶음으로 선택된다
    click_key(page, "jp/kagoshima")
    p = probe(page)
    check(len(p["sel"]) == 1 and S["ko"]["kgPref"] in p["sel"][0]["name"], f"{tag} 가고시마현 한 번 클릭 = 전체 선택 {p['sel']}")
    check(state_of(p, "jp/kagoshima") == "s-full", f"{tag} 가고시마현 선택 상태 {cls_of(p, 'jp/kagoshima')}")
    # 다시 누르면 해제 → 초안이 깨끗한 상태에서 두 번 클릭 = 시·정·촌으로 확대
    page.wait_for_timeout(380)
    click_key(page, "jp/kagoshima")
    p = probe(page)
    check(len(p["sel"]) == 0 and state_of(p, "jp/kagoshima") == "s-none", f"{tag} 가고시마현 재클릭 해제 {p['sel']}")
    page.wait_for_timeout(380)
    click_key(page, "jp/kagoshima", wait=250, dbl=True)
    p = probe(page)
    check(p["confirm"] == "" and p["path"] == "jp/kagoshima" and len(p["polys"]) == 29
          and len(set(x["k"] for x in p["polys"])) == 29,
          f"{tag} 가고시마현 두 번 → 시·정·촌 29개로 확대 {p['path']} {len(p['polys'])} conf={p['confirm']!r}")
    page.wait_for_timeout(350)
    click_key(page, "jp/kagoshima/46201", wait=250, dbl=True)
    p = probe(page)
    check(p["path"] == "jp/kagoshima/46201" and sorted(m["k"] for m in p["marks"]) ==
          ["jp/kagoshima/46201/city", "jp/kagoshima/46201/sakura", "jp/kagoshima/46201/south"],
          f"{tag} 가고시마시 지구·동네 마커 {[m['k'] for m in p['marks']]}")
    page.wait_for_timeout(400)
    click_key(page, "jp/kagoshima/46201/city")
    p = probe(page)
    check(len(p["sel"]) == 1 and S["ko"]["kgCityDistrict"] in p["sel"][0]["name"], f"{tag} 지구 선택 {p['sel']}")
    page.click("#adminSave")
    page.wait_for_timeout(650)
    p = probe(page)
    check(p["spots"] == 282, f"{tag} 가고시마시·시내·긴코만 282 ({p['spots']})")
    check(p["toggleOn"] == "jp" and p["levels"] and S["ko"]["kgCity"] in p["levels"] and S["ko"]["kgCityDistrict"] in p["levels"],
          f"{tag} 상단 바 toggle={p['toggleOn']!r} {p['levels']!r}")
    open_popup(page)
    p = probe(page)
    check(p["path"] == "jp/kagoshima/46201" and state_of(p, "jp/kagoshima/46201/city") == "s-full",
          f"{tag} 재진입 {p['path']} {[(m['k'], m['cls']) for m in p['marks']]}")
    if errs:
        fails.append(f"{tag} 콘솔 에러 {errs[:3]}")
    ctx.close()


# ---------------------------------------------------------------- 일본 통합 묶음 — 중국 성 묶음과 같은 구조 (v2.8.0)
def run_jp_unified(b, base, lang, path):
    tag = f"[{lang}/jp-unified]"
    S_ = S[lang]
    ctx, page, errs = open_page(b, base, path)
    open_popup(page)
    page.click('#admCrumb [data-admin-jump=""]')
    page.wait_for_timeout(650)
    click_key(page, "jp", wait=650)
    p = probe(page)
    check(p["path"] == "jp" and len(p["polys"]) == 1 and p["polys"][0]["k"] == "jp/kagoshima",
          f"{tag} 일본 → 가고시마현 단일 폴리곤 {p['path']} {len(p['polys'])}")
    # 이 단계에서 고를 수 있는 지역 목록도 «가고시마현» 한 줄 (중국 단계의 성 목록과 같은 모양)
    page.click("#admQ")
    page.wait_for_timeout(250)
    p = probe(page)
    check(len(p["res"]) == 1 and S_["kgPref"] in p["res"][0]["t"], f"{tag} 이 단계 목록 {p['res']}")
    page.mouse.move(4, 4)
    page.wait_for_timeout(200)
    click_key(page, "jp/kagoshima")      # 한 번 = 가고시마현 전체 선택
    p = probe(page)
    check(len(p["sel"]) == 1 and S_["kgPref"] in p["sel"][0]["name"], f"{tag} 선택 목록 {p['sel']}")
    page.click("#adminSave")
    page.wait_for_timeout(700)
    p = probe(page)
    check(p["dlg"] is False and p["spots"] == 1008, f"{tag} 가고시마현 전체 저장 → 1,008곳 ({p['spots']})")
    check(p["toggleOn"] == "jp" and p["levels"] and S_["kgPref"] in p["levels"], f"{tag} 상단 바 toggle={p['toggleOn']!r} {p['levels']!r}")
    check(p["overflow"] == 0, f"{tag} 가로 넘침 {p['overflow']}")
    if errs:
        fails.append(f"{tag} 콘솔 에러 {errs[:3]}")
    ctx.close()


# ---------------------------------------------------------------- #34954 상단 국가 버튼(중국/일본) 왕복
# 동만 님 제보: "지역선택 후 중국이나 일본버튼을 클릭하면 이전 버튼으로 바뀌는 현상이 있어"
#  → 지역을 골라도 국가 버튼 중국·일본은 그대로 남고, 누르면 그 나라의 최신 선택(지역·도시)을
#     그대로 보여 준다. 방금 고른 지역이 지워지거나 이전 버튼들로 되돌아가지 않는다.
def run_country_toggle_roundtrip(b, base, lang, path):
    tag = f"[{lang}/toggle]"
    S_ = S[lang]
    ctx, page, errs = open_page(b, base, path)

    # 초기 중국 · 시안: 국가 버튼 중국·일본이 옆에 보인다
    p = probe(page)
    check(p["toggleOn"] == "cn" and p["toggles"] == ["cn", "jp"], f"{tag} 초기 국가 버튼 {p['toggleOn']!r} {p['toggles']}")
    check(p["spots"] == 326, f"{tag} 초기 326 ({p['spots']})")

    # 지역 선택 팝업: 日本 → 가고시마현 → 저장
    open_popup(page)
    page.click('#admCountries [data-country-pick="jp"]')
    page.wait_for_timeout(900)
    click_key(page, "jp/kagoshima")
    page.click("#adminSave")
    page.wait_for_timeout(700)
    p = probe(page)
    check(p["toggleOn"] == "jp" and p["toggles"] == ["cn", "jp"], f"{tag} 저장 뒤 국가 버튼 {p['toggleOn']!r} {p['toggles']}")
    check(p["levels"] and S_["kgPref"] in p["levels"] and p["levelsChips"] == [S_["kgPref"]], f"{tag} 저장 뒤 시·현 칩 {p['levelsChips']}")
    check(p["spots"] == 1008, f"{tag} 저장 뒤 1008 ({p['spots']})")

    # 국가 버튼을 눌러도 방금 고른 상태가 지워지거나 이전 버튼으로 돌아가지 않는다
    page.click('.fn-countries [data-country="jp"]')     # 이미 일본 — 아무 것도 안 바뀐다
    page.wait_for_timeout(500)
    p = probe(page)
    check(p["toggleOn"] == "jp" and p["levelsChips"] == [S_["kgPref"]] and p["spots"] == 1008,
          f"{tag} 제자리 일본 버튼 클릭 → 유지 {p['toggleOn']!r} {p['levelsChips']} {p['spots']}")
    page.click('.fn-countries [data-country="cn"]')
    page.wait_for_timeout(700)
    p = probe(page)
    check(p["toggleOn"] == "cn" and p["levels"] is None and p["spots"] == 326,
          f"{tag} 중국 버튼 → 중국(시안) {p['toggleOn']!r} {p['levels']!r} {p['spots']}")
    page.click('.fn-countries [data-country="jp"]')
    page.wait_for_timeout(700)
    p = probe(page)
    check(p["toggleOn"] == "jp" and p["levelsChips"] == [S_["kgPref"]] and p["spots"] == 1008,
          f"{tag} 일본 버튼 → 가고시마현 선택 유지 {p['toggleOn']!r} {p['levelsChips']} {p['spots']}")

    # 중국에서 도시 칩(칭다오)을 켜고 일본·중국 왕복 — 각 나라의 최신 선택이 남는다
    page.click('.fn-countries [data-country="cn"]')
    page.wait_for_timeout(700)
    page.click('#rgSwitch [data-city="qd"]')
    page.wait_for_timeout(600)
    p = probe(page)
    check(p["spots"] == 476, f"{tag} 시안+칭다오 476 ({p['spots']})")
    page.click('.fn-countries [data-country="jp"]')
    page.wait_for_timeout(700)
    p = probe(page)
    check(p["toggleOn"] == "jp" and p["levelsChips"] == [S_["kgPref"]] and p["spots"] == 1008,
          f"{tag} 일본 왕복 뒤 가고시마현 유지 {p['toggleOn']!r} {p['levelsChips']}")
    page.click('.fn-countries [data-country="cn"]')
    page.wait_for_timeout(700)
    p = probe(page)
    check(p["toggleOn"] == "cn" and p["spots"] == 476, f"{tag} 중국 왕복 뒤 시안+칭다오 유지 ({p['spots']})")

    # 새로고침 뒤에도 유지
    page.reload(wait_until="load")
    page.wait_for_timeout(900)
    p = probe(page)
    check(p["toggleOn"] == "cn" and p["spots"] == 476, f"{tag} 새로고침 뒤 중국 유지 {p['toggleOn']!r} {p['spots']}")
    page.click('.fn-countries [data-country="jp"]')
    page.wait_for_timeout(700)
    p = probe(page)
    check(p["toggleOn"] == "jp" and p["levelsChips"] == [S_["kgPref"]] and p["spots"] == 1008,
          f"{tag} 새로고침 뒤 일본 전환 → 가고시마현 {p['toggleOn']!r} {p['levelsChips']}")
    page.click('.fn-countries [data-country="cn"]')
    page.wait_for_timeout(700)
    p = probe(page)
    check(p["toggleOn"] == "cn" and p["levels"] is None, f"{tag} 중국 도시 칩 화면 {p['toggleOn']!r} {p['levels']!r}")
    check(p["overflow"] == 0, f"{tag} 가로 넘침 {p['overflow']}")
    if errs:
        fails.append(f"{tag} 콘솔 에러 {errs[:3]}")
    ctx.close()


# ---------------------------------------------------------------- 스크린샷 (world · main bar)
def run_shots(b, base):
    tag = "[ko/shot]"
    S_ = S["ko"]
    ctx, page, errs = open_page(b, base, "/apps/global/")
    open_popup(page)
    page.click('#admCrumb [data-admin-jump=""]')
    page.wait_for_timeout(700)
    p = probe(page)
    check(p["path"] == "" and len(p["polys"]) == 2, f"{tag} 세계 지도 화면")
    page.screenshot(path=str(TMP / "hub_v23_popup_world_390.png"))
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
                run_main_flow(b, base, lang, path)
            for lang, path in PAGES:
                run_double_confirm(b, base, lang, path)
            for lang, path in PAGES:
                run_brief_scenario(b, base, lang, path)
            run_filter_steps(b, base)
            run_jp(b, base)
            for lang, path in PAGES:
                run_jp_unified(b, base, lang, path)
            for lang, path in PAGES:
                run_country_toggle_roundtrip(b, base, lang, path)
            run_shots(b, base)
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
    print(f"==== 지역 선택 팝업 v2.3.0 점검 통과 — {checks} checks, 0 failed ====")
    return 0


if __name__ == "__main__":
    sys.exit(main())
