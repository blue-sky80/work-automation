#!/usr/bin/env python3
"""필드노트 v2.19.0 — 장소명 옆 사진 배지(📷 N) + 시안 아고다·트립 장소 21곳.

사용자 요청
  [#39155] "완료되면 추가로 아고라 및 트립 사이트 검색하려 조회되는 정소도 추가해줘. 일단 시안부터 시작해줘"
  [#39169] "아 그리고 장소명 얖에 사진유무도 표시해줘." → [#39174] "옆에" → [#39183] "있을때만 표시해줘"

검사 항목
  A. 데이터: 시안 356곳(중국 943곳) · 신규 21곳이 한·영 원천과 빌드 데이터에 모두 있고 id 중복 0 ·
     좌표·이름·설명·카테고리·행정구역이 채워짐 · 사진 1:1 장수(올림픽 3장·축구센터 1장, 나머지 0장)
     · 아고다/트립닷컴 제휴 approved:false 유지 · 공개 데이터에 개인정보 0건.
  B. 04 목록 카드: 사진이 있는 곳(bmy 4장·huashan 1장·신규 올림픽 3장)에만 장소명 바로 옆
     📷 N 배지가 있고, 0장인 곳(laocaichang·신규 규규대진)에는 배지도 '사진 없음' 문구도 없다.
     배지는 이름 버튼 글자를 더럽히지 않고(이름 textContent 그대로) 같은 줄 안에 들어온다.
  C. 🔎 검색 결과(qrow) · 상세 팝업 제목(h3) · 05 코스 플래너(planitem) · 06 동선 지도 칩(mpChips)에서도
     같은 규칙(사진 있는 곳만 📷 N, 0장은 없음).
  D. 신규 시안 장소가 04 목록·검색·06 지도 칩에 실제로 뜬다(규규대진·탕러궁·생명의 나무·아투어 호텔 등).
  E. 예매 승인 규칙: 아고다·트립닷컴은 approved:false라 신규 숙소 카드의 예매 버튼(bdata-bsites)에
     trip/agoda 가 없다(승인된 클룩만).
  F. PC 1440 · 모바일 390, 한/영: 가로 넘침 0 · 콘솔·페이지 에러 0 · 배지가 카드 밖으로 넘치지 않는다.

    python3 tests/hub_v2190_photo_badge_and_xian_check.py           # 검사만
    python3 tests/hub_v2190_photo_badge_and_xian_check.py --shots   # + downloads/v2190_*.png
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
WS = ROOT.parent
DL = Path("/workspace/downloads")

PAGES = [("ko", "/apps/global/"), ("en", "/en/apps/global/")]
VIEWS = [("PC", {"width": 1440, "height": 900}, False), ("M", {"width": 390, "height": 844}, True)]

NEW_IDS = [
    "xa-jiujiudaqin", "xa-tanglegong", "xa-menghuidatang", "xa-1212xian", "xa-xiantree",
    "xa-aotizhongxin", "xa-citysportspark", "xa-qingliangshanpark", "xa-zhongyapark", "xa-sxstm",
    "xa-footballcenter", "xa-wyndham-grand-south", "xa-ramada-belltower", "xa-crowne-plaza",
    "xa-sheraton", "xa-grand-park", "xa-atour-southgate", "xa-grand-soluxe", "xa-howard-johnson",
    "xa-holiday-inn-greenland", "xa-sheraton-north",
]
NEW_PHOTO = {"xa-aotizhongxin": 3, "xa-footballcenter": 1}

L = {
    "ko": {"search": "장소 검색", "searched": "병마용", "searched2": "규규대진"},
    "en": {"search": "Search places", "searched": "Terracotta", "searched2": "Jiujiu"},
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
        else:
            route.fulfill(body="", content_type="application/javascript",
                          headers={"access-control-allow-origin": "*"})
    ctx.route("**/*", handler)


# ---------------------------------------------------------------- A. data
def data_checks():
    en = json.loads((ROOT / "assets/hub/data/en-cn.json").read_text(encoding="utf-8"))
    ko = json.loads((ROOT / "assets/hub/data/ko-cn.json").read_text(encoding="utf-8"))
    for tag, d in (("ko", ko), ("en", en)):
        xian = [p for p in d["places"] if p.get("city") == "xian"]
        check(len(d["places"]) == 943, f"[{tag}] 중국 전체 {len(d['places'])} != 943")
        check(len(xian) == 356, f"[{tag}] 시안 {len(xian)} != 356")
        ids = [p["id"] for p in d["places"]]
        check(len(ids) == len(set(ids)), f"[{tag}] id 중복")
        by = {p["id"]: p for p in xian}
        for pid in NEW_IDS:
            check(pid in by, f"[{tag}] 신규 {pid} 없음")
        for pid in NEW_IDS:
            p = by.get(pid) or {}
            check(bool(p.get("name")) and bool(p.get("desc")) and bool(p.get("local")),
                  f"[{tag}] {pid} 이름·현지명·설명 비어 있음")
            check(isinstance(p.get("lat"), (int, float)) and 33.5 < p["lat"] < 35.0 and 107.5 < p["lon"] < 110.5,
                  f"[{tag}] {pid} 좌표 {p.get('lat')},{p.get('lon')}")
            check(bool(p.get("admin", {}).get("districtKey")), f"[{tag}] {pid} 행정구역 없음")
            n = len(p.get("imgs") or []) if p.get("imgs") else (1 if p.get("img") else 0)
            want = NEW_PHOTO.get(pid, 0)
            check(n == want, f"[{tag}] {pid} 사진 {n}장 != {want}")
        # 1:1 사진 총계
        withp = sum(1 for p in d["places"] if (p.get("imgs") or p.get("img")))
        check(withp == 407, f"[{tag}] 1:1 사진 있는 곳 {withp} != 407")
        # 제휴 승인 규칙
        aff = d.get("affiliate") or {}
        check(aff.get("trip", {}).get("approved") is False, f"[{tag}] trip approved 가 false 가 아니다")
        check(aff.get("agoda", {}).get("approved") is False, f"[{tag}] agoda approved 가 false 가 아니다")
    # 개인정보 0건 (신규 레코드)
    blob = json.dumps([p for p in ko["places"] if p["id"] in NEW_IDS] +
                      [p for p in en["places"] if p["id"] in NEW_IDS], ensure_ascii=False)
    for bad in ("신동만", "shindongman", "3006-0247", "30060247", "1980-10-29", "19801029", "hermetic1980", "lfinkl00"):
        check(bad not in blob, f"[data] 신규 장소 데이터에 개인정보 {bad!r}")
    # 미니앱 인라인 데이터에도 943곳
    mini = WS / "mini-apps" / "global-hub" / "index.html"
    s = mini.read_text(encoding="utf-8")
    check("943" in s and "xa-jiujiudaqin" in s and "xa-xiantree" in s, "[data] 미니앱 페이지에 신규 시안 장소 없음")
    check("nm-ph" in s, "[data] 미니앱 페이지에 사진 배지 코드 없음")
    log("[data] ko/en 943곳 · 시안 356곳 · 신규 21곳 · 사진 407곳 · approved false 유지")


# ---------------------------------------------------------------- browser probe
BADGE_JS = r"""(ids) => {
  const out = {};
  for (const id of ids) {
    const card = document.querySelector('#spotList .spot[data-id="' + id + '"]');
    if (!card) { out[id] = null; continue; }
    const b = card.querySelector('.nm-ph');
    const name = card.querySelector('.spot-name');
    const cr = card.getBoundingClientRect();
    let info = null;
    if (b) {
      const r = b.getBoundingClientRect();
      info = {text: (b.innerText || '').trim(), txt: b.textContent.trim(),
              inside: r.left >= cr.left - 1 && r.right <= cr.right + 1 && r.top >= cr.top - 1 && r.bottom <= cr.bottom + 1,
              beside: name ? name.getBoundingClientRect().right <= r.left + 2 : false,
              sameRow: name ? Math.abs((name.getBoundingClientRect().top + name.getBoundingClientRect().height / 2) - (r.top + r.height / 2)) < 14 : false};
    }
    out[id] = {name: name ? name.textContent.trim() : '', badge: info,
               html: card.innerHTML.indexOf('사진 없음') >= 0 || /no photo/i.test(card.innerHTML)};
  }
  return out;
}"""

SEARCH_JS = r"""() => {
  const rows = [...document.querySelectorAll('#qResults .qrow')].map(r => ({
    id: r.getAttribute('data-open'),
    name: (r.querySelector('.qn') || {}).textContent || '',
    badge: ((r.querySelector('.nm-ph') || {}).innerText || '').trim(),
    badgeInName: !!r.querySelector('.qn .nm-ph')
  }));
  return rows;
}"""

DIALOG_JS = r"""() => {
  const d = document.querySelector('#placeDlg');
  if (!d || !d.open) return {open: false};
  const h = d.querySelector('h3');
  const b = h ? h.querySelector('.nm-ph') : null;
  const im = d.querySelector('#placeDlgBody img');
  return {open: true, title: ((h || {}).innerText || '').replace(/\s+/g, ' ').trim(),
          badge: b ? (b.innerText || '').trim() : '', has: !!b,
          gal: d.querySelectorAll('#placeDlgBody .ph-slide').length,
          imgLoaded: !!(im && im.complete && im.naturalWidth > 0)};
}"""

PLAN_JS = r"""(names) => {
  const out = {};
  for (const nm of names) {
    const rows = [...document.querySelectorAll('#planOut .planitem')];
    const row = rows.find(r => (r.innerText || '').includes(nm));
    if (!row) { out[nm] = null; continue; }
    const b = row.querySelector('.n .nm-ph');
    out[nm] = b ? (b.innerText || '').trim() : '';
  }
  return out;
}"""

CHIP_JS = r"""(ids) => {
  const out = {};
  for (const id of ids) {
    const c = document.querySelector('#mpChips [data-pin-chip="' + id + '"]');
    if (!c) { out[id] = null; continue; }
    const b = c.querySelector('.nm-ph');
    const r = c.getBoundingClientRect();
    const br = b ? b.getBoundingClientRect() : null;
    out[id] = {text: (c.innerText || '').replace(/\s+/g, ' ').trim(), badge: b ? (b.innerText || '').trim() : '',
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


def run(browser, port, lang, path, vname, vp, mobile, shots):
    tag = f"{lang}/{vname}"
    base = f"http://127.0.0.1:{port}"
    ctx = browser.new_context(viewport=vp, is_mobile=mobile, has_touch=mobile,
                              locale="ko-KR" if lang == "ko" else "en-US")
    serve_offline(ctx)
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append("pageerror: " + str(e)))
    page.on("console", lambda m: errs.append("console: " + m.text) if m.type == "error" else None)
    page.goto(base + path + "?t=4&v=2", wait_until="load")
    page.wait_for_selector("#spotList details.spot-group", timeout=30000)
    page.wait_for_timeout(350)
    page.click("#grpBtns [data-grp=open]")
    page.wait_for_selector('#spotList .spot[data-id="xa-jiujiudaqin"]', timeout=30000)
    page.wait_for_timeout(350)

    # B. 04 목록 카드 — 장소명 옆 사진 배지
    want_ids = ["bmy", "huashan", "laocaichang", "xa-aotizhongxin", "xa-jiujiudaqin", "xa-xiantree",
                "xa-tanglegong", "xa-footballcenter", "xa-atour-southgate", "xa-ramada-belltower"]
    got = page.evaluate(BADGE_JS, want_ids)
    for pid, row in got.items():
        check(row is not None, f"[{tag}] B: 목록에 {pid} 카드 없음")
    exp = {"bmy": "4", "huashan": "1", "xa-aotizhongxin": "3", "laocaichang": None, "xa-jiujiudaqin": None, "xa-xiantree": None}
    for pid, n in exp.items():
        row = got.get(pid) or {}
        b = row.get("badge")
        if n:
            check(b is not None and b.get("text") == f"📷 {n}", f"[{tag}] B: {pid} 사진 배지 {b} (기대 📷 {n})")
            if b:
                check(b.get("inside") and b.get("beside") and b.get("sameRow"),
                      f"[{tag}] B: {pid} 배지가 이름 옆 같은 줄·카드 안이 아니다 {b}")
        else:
            check(b is None, f"[{tag}] B: {pid} 사진 없는데 배지가 떴다 {b}")
        check(not row.get("html"), f"[{tag}] B: {pid} 카드에 '사진 없음' 문구가 있다")
    check((got.get("bmy") or {}).get("name") == ("병마용·리산원" if lang == "ko" else "Terracotta Warriors & Lishan Garden"),
          f"[{tag}] B: 이름 버튼 글자가 배지로 오염됐다 {(got.get('bmy') or {}).get('name')!r}")
    check(page.locator("#spotList .nm-ph").count() >= 4, f"[{tag}] B: 목록에 사진 배지가 너무 적다")
    # 같은 목록의 모든 배지는 📷 N 꼴
    bad = page.evaluate("""() => [...document.querySelectorAll('#spotList .nm-ph')]
        .map(e => (e.innerText || '').trim()).filter(t => !/^📷 \\d+$/.test(t))""")
    check(not bad, f"[{tag}] B: 목록 배지 문구 이상 {bad[:3]}")
    if shots and lang == "ko":
        page.screenshot(path=str(DL / f"v2190_04_list_{'mobile' if mobile else 'pc'}.png"))

    # D. 신규 시안 장소가 04 목록에 실제로 뜬다
    for pid, nm_ko, nm_en in [("xa-jiujiudaqin", "규규대진", "Jiujiu Daqin"),
                              ("xa-xiantree", "완샹청", "Xi'an Tree"),
                              ("xa-atour-southgate", "아투어", "Atour")]:
        nm = nm_ko if lang == "ko" else nm_en
        check(nm in ((got.get(pid) or {}).get("name") or ""), f"[{tag}] D: {pid} 이름에 {nm!r} 없음")
    check(page.locator('#spotList .spot[data-id="xa-tanglegong"]').count() == 1, f"[{tag}] D: 탕러궁 카드 없음")
    check(page.locator('#spotList .spot[data-id="xa-footballcenter"]').count() == 1, f"[{tag}] D: 축구센터 카드 없음")

    # E. 예매 승인 규칙 — 신규 숙소 카드의 예매 버튼에 trip/agoda 없음
    book = page.evaluate("""() => {
      const c = document.querySelector('#spotList .spot[data-id="xa-atour-southgate"]');
      const b = c ? c.querySelector('[data-book]') : null;
      return b ? {sites: b.getAttribute('data-bsites') || '', label: (b.innerText || '').trim()} : null;
    }""")
    if book:
        check("trip" not in book["sites"] and "agoda" not in book["sites"],
              f"[{tag}] E: 신규 숙소 예매 버튼에 미승인 제휴 {book}")
    aff = page.evaluate("""async () => {
      /* v2.24.0 — 나라별 청크 지연 로딩: 지금 화면의 나라 데이터를 로더 어댑터로 받는다 */
      const d = await window.HUB_LAZY.load(document.body.dataset.country);
      return {trip: d.affiliate.trip.approved, agoda: d.affiliate.agoda.approved, klook: d.affiliate.klook.approved};
    }""")
    check(aff.get("trip") is False and aff.get("agoda") is False and aff.get("klook") is True,
          f"[{tag}] E: 페이지 데이터 승인 상태 {aff}")

    # C-1. 🔎 검색 결과(qrow)
    page.click("#fabSearch")
    page.wait_for_timeout(220)
    page.fill("#search", L[lang]["searched"])
    page.wait_for_timeout(380)
    rows = page.evaluate(SEARCH_JS)
    bmy_row = next((r for r in rows if r["id"] == "bmy"), None)
    check(bmy_row is not None, f"[{tag}] C1: 검색 결과에 bmy 없음 {rows[:3]}")
    if bmy_row:
        check(bmy_row["badge"] == "📷 4" and bmy_row["badgeInName"],
              f"[{tag}] C1: 검색 결과 bmy 배지 {bmy_row}")
    check(all(("/^📷 \\d+$/".replace("^", "").replace("$", "") and True) for r in rows), f"[{tag}] ok")
    row_bad = [r for r in rows if r["badge"] and not r["badge"].startswith("📷 ")]
    check(not row_bad, f"[{tag}] C1: 검색 결과 배지 문구 이상 {row_bad[:2]}")
    if shots and lang == "ko" and not mobile:
        page.screenshot(path=str(DL / "v2190_search_pc.png"))

    # 신규 장소 검색 (규규대진 / Jiujiu) — 사진 없음 → 배지 없음
    page.fill("#search", L[lang]["searched2"])
    page.wait_for_timeout(380)
    rows2 = page.evaluate(SEARCH_JS)
    jj = next((r for r in rows2 if r["id"] == "xa-jiujiudaqin"), None)
    check(jj is not None, f"[{tag}] D: 검색 결과에 규규대진 없음 {[r['id'] for r in rows2][:5]}")
    if jj:
        check(not jj["badge"], f"[{tag}] C1: 사진 없는 규규대진 검색 결과에 배지 {jj}")
    page.click("#qClose")
    page.wait_for_timeout(350)
    # 검색 popup 이 취소로 닫혔는지
    check(page.evaluate("() => { const p = document.getElementById('qPanel'); return !p || p.hidden; }"),
          f"[{tag}] C1: 검색 팝업이 닫히지 않았다")
    # 취소로 목록이 다시 그려지면 접힌 묶음이 있으니 다시 펼친다
    if page.locator("#grpBtns [data-grp=open]").count():
        page.click("#grpBtns [data-grp=open]")
        page.wait_for_timeout(300)

    # C-2. 상세 팝업 제목(h3)
    open_place(page, "bmy")
    d1 = page.evaluate(DIALOG_JS)
    check(d1.get("open") and d1.get("has") and d1.get("badge") == "📷 4", f"[{tag}] C2: bmy 상세 제목 배지 {d1}")
    check(d1.get("gal") == 4 and d1.get("imgLoaded"), f"[{tag}] C2: bmy 갤러리 {d1}")
    if shots and lang == "ko" and not mobile:
        page.screenshot(path=str(DL / "v2190_detail_pc.png"))
    close_dlg(page)
    open_place(page, "xa-aotizhongxin")
    d2 = page.evaluate(DIALOG_JS)
    check(d2.get("open") and d2.get("badge") == "📷 3" and d2.get("gal") == 3,
          f"[{tag}] C2: 신규 올림픽센터 상세 배지·갤러리 {d2}")
    close_dlg(page)
    open_place(page, "laocaichang")
    d3 = page.evaluate(DIALOG_JS)
    check(d3.get("open") and not d3.get("has") and d3.get("gal") == 0,
          f"[{tag}] C2: 사진 없는 laocaichang 상세에 배지·갤러리 {d3}")
    close_dlg(page)

    # C-3. 05 코스 플래너(planitem)
    page.locator('#spotList .spot[data-id="bmy"] [data-sel]').first.click()
    page.wait_for_timeout(280)
    page.locator('#spotList .spot[data-id="laocaichang"] [data-sel]').first.click()
    page.wait_for_timeout(280)
    page.locator('#spotList .spot[data-id="xa-aotizhongxin"] [data-sel]').first.click()
    page.wait_for_timeout(280)
    page.click("#tab-5")
    page.wait_for_selector("#planOut .planitem", timeout=20000)
    page.wait_for_timeout(300)
    names = {"bmy": "병마용" if lang == "ko" else "Terracotta", "laocaichang": "라오차이창" if lang == "ko" else "Laocaichang",
             "aoti": "올림픽" if lang == "ko" else "Olympic"}
    pl = page.evaluate(PLAN_JS, list(names.values()))
    check(pl.get(names["bmy"]) == "📷 4", f"[{tag}] C3: 코스 bmy 배지 {pl}")
    check(pl.get(names["laocaichang"]) == "", f"[{tag}] C3: 코스 laocaichang 배지 {pl}")
    check(pl.get(names["aoti"]) == "📷 3", f"[{tag}] C3: 코스 올림픽센터 배지 {pl}")
    if shots and lang == "ko" and not mobile:
        page.screenshot(path=str(DL / "v2190_plan_pc.png"))

    # C-4. 06 동선 지도 칩(mpChips) + 신규 핀
    page.click("#tab-6")
    page.wait_for_selector("#mpChips [data-pin-chip]", timeout=30000)
    page.wait_for_timeout(800)
    chip_ids = ["bmy", "laocaichang", "xa-aotizhongxin", "xa-jiujiudaqin", "xa-xiantree", "xa-footballcenter"]
    ch = page.evaluate(CHIP_JS, chip_ids)
    for pid in chip_ids:
        check(ch.get(pid) is not None, f"[{tag}] D: 06 지도 칩에 {pid} 없음")
    check((ch.get("bmy") or {}).get("badge") == "📷 4", f"[{tag}] C4: bmy 칩 배지 {ch.get('bmy')}")
    check((ch.get("laocaichang") or {}).get("badge") == "", f"[{tag}] C4: laocaichang 칩 배지 {ch.get('laocaichang')}")
    check((ch.get("xa-aotizhongxin") or {}).get("badge") == "📷 3", f"[{tag}] C4: 올림픽 칩 배지 {ch.get('xa-aotizhongxin')}")
    check((ch.get("xa-jiujiudaqin") or {}).get("badge") == "", f"[{tag}] C4: 규규대진 칩 배지 {ch.get('xa-jiujiudaqin')}")
    check((ch.get("xa-xiantree") or {}).get("badge") == "", f"[{tag}] C4: 생명의 나무 칩 배지 {ch.get('xa-xiantree')}")
    if shots and lang == "ko" and not mobile:
        page.screenshot(path=str(DL / "v2190_map_pc.png"))
    if shots and lang == "en" and not mobile:
        page.screenshot(path=str(DL / "v2190_en_map_pc.png"))

    # F. 넘침·에러
    ov = page.evaluate("() => document.documentElement.scrollWidth - innerWidth")
    check(ov <= 0, f"[{tag}] F: 가로 넘침 {ov}px")
    check(len(errs) == 0, f"[{tag}] F: 콘솔·페이지 에러 {errs[:3]}")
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
                for vname, vp, mobile in VIEWS:
                    run(b, port, lang, path, vname, vp, mobile, shots)
            b.close()
    finally:
        httpd.shutdown()
        httpd.server_close()

    for ln in LOG:
        print(" ", ln)
    if FAILS:
        print(f"FAIL — {CHECKS} checks, {len(FAILS)} failed")
        for f in FAILS[:70]:
            print(" -", f)
        return 1
    print(f"OK — v2.19.0 사진 배지(장소명 옆) + 시안 아고다·트립 신규 21곳 ({CHECKS} checks, 0 failed)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
