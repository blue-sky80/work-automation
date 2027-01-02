#!/usr/bin/env python3
"""필드노트 v2.16.0 — 장소 사진 1~5장 갤러리(2~5장: 스와이프·화살표·점·장수·캡션 / 1장: 기존 단일 / 0장: 안내).

사용자 요청: "장소별 대표사진이 한장인데, 대표하지 않는 사진도 많은거 같아. 사진은 1장에서 5장까지 배치해줘."

검사 항목 (한/영 × 중국/일본 × PC 1440 / 모바일 390 = 8조합)
  A. 목록 카드: v2.19.0부터 장소명 옆에 사진 배지(📷 N) — 2장 이상은 그 장수, 1장은 📷 1, 0장은 없다
  B. 갤러리(2~5장): #placeDlg 에 .ph-gal · 장수만큼 .ph-slide/.ph-dot · 카운터 "1/N" · 이전 화살표 비활성
  C. 다음(›) 화살표로 N장까지 넘기면 카운터 "i/N" · 점 활성 · scrollLeft 가 (i-1)*너비 · 캡션/출처가 그 사진의 것
     · 그 사진의 naturalWidth > 0 (깨진 사진 0)
  D. 이전(‹) 화살표로 되돌아가고, 스와이프(가로 scroll)에 맞춰 카운터·점이 따라온다
  E. 팝업을 스크롤하고 2번 사진으로 넘긴 뒤 닫고 다른 장소를 열면 scrollTop == 0 이고
     갤러리도 1번 사진(scrollLeft == 0, "1/N")으로 돌아간다 (v2.15.1 초기화 유지)
  F. 1장 장소: 기존처럼 단일 사진(.ph, .ph-gal 없음) · 이미지 로드 · 캡션 있음
  G. 0장 장소: "등록된 실제 사진이 없습니다"(en "No verified photo available yet") 자리 표시만, 사진 img 없음
  H. 콘솔·페이지 에러 0, 문서·팝업 본문 가로 넘침 0px

    python3 tests/hub_v216_gallery_check.py           # 검사만
    python3 tests/hub_v216_gallery_check.py --shots   # + downloads/v216_gallery_*.png
"""
from __future__ import annotations

import functools
import http.server
import os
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

# 조합별 검사 장소 — 갤러리 2곳 / 1장 1곳 / 0장 1곳
PICKS = {
    "cn": {"g1": "bmy", "g2": "wall", "one": "huashan", "zero": "laocaichang"},
    "jp": {"g1": "senganen", "g2": "shiroyama", "one": "amuran", "zero": "tamatebako"},
}
NO_PHOTO = {"ko": "등록된 실제 사진이 없습니다", "en": "No verified photo available yet"}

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


PLACES_JS = """async (ids) => {
  const out = {};
  /* v2.24.0 — 사이트는 나라 데이터를 청크로 지연 로딩한다(미니앱은 인라인). 로더 어댑터로 받아 본다. */
  for (const cc of ['cn', 'jp']) {
    let d = null;
    try { d = await window.HUB_LAZY.load(cc); } catch (e) { d = null; }
    if (!d) continue;
    (d.places || []).forEach(p => { if (ids.indexOf(p.id) >= 0) out[p.id] = {name: p.name, imgs: p.imgs || null, img: p.img || null, imgCred: p.imgCred || '', imgSrc: p.imgSrc || ''}; });
  }
  return out;
}"""

GAL_JS = """() => {
  const fig = document.querySelector('#placeDlgBody figure.ph');
  const dlg = document.getElementById('placeDlg');
  const body = document.getElementById('placeDlgBody');
  if (!fig) return {fig: null, open: !!(dlg && dlg.open)};
  const track = fig.querySelector('.ph-track');
  const slides = fig.querySelectorAll('.ph-slide');
  const dots = fig.querySelectorAll('.ph-dot');
  const prev = fig.querySelector('.ph-prev');
  const next = fig.querySelector('.ph-next');
  const count = fig.querySelector('.ph-count');
  const cap = fig.querySelector('.ph-cap') || fig.querySelector('figcaption');
  const capA = cap ? cap.querySelector('a') : null;
  const imgs = Array.from(fig.querySelectorAll('img')).map(im => ({src: im.getAttribute('src'), nw: im.naturalWidth, nh: im.naturalHeight, complete: im.complete}));
  const active = Array.from(dots).map((d, i) => d.classList.contains('on') ? i : -1).filter(i => i >= 0);
  return {
    open: !!(dlg && dlg.open),
    cls: fig.className,
    count: fig.getAttribute('data-count'),
    gal: fig.classList.contains('ph-gal'),
    empty: fig.classList.contains('ph-empty'),
    text: (fig.innerText || '').replace(/\\s+/g, ' ').trim(),
    nSlides: slides.length,
    nDots: dots.length,
    imgs: imgs,
    counter: count ? count.textContent.trim() : null,
    capText: cap ? (cap.innerText || '').trim() : null,
    capHref: capA ? capA.getAttribute('href') : null,
    active: active,
    prevDis: prev ? prev.disabled : null,
    nextDis: next ? next.disabled : null,
    scrollLeft: track ? track.scrollLeft : null,
    clientWidth: track ? track.clientWidth : null,
    scrollWidth: track ? track.scrollWidth : null,
    dlgScrollTop: dlg ? dlg.scrollTop : null,
    bodyScrollTop: body ? body.scrollTop : null,
    bodyOverflowX: body ? body.scrollWidth - body.clientWidth : 0,
    docOverflowX: document.documentElement.scrollWidth - innerWidth
  };
}"""

SCROLL_BODY_JS = """(y) => {
  const d = document.getElementById('placeDlg');
  const all = [d, ...d.querySelectorAll('*')];
  let best = null, bestRange = -1;
  for (const el of all) {
    const cs = getComputedStyle(el);
    const range = el.scrollHeight - el.clientHeight;
    if (range > 0 && /auto|scroll/.test(cs.overflowY) && range > bestRange) { best = el; bestRange = range; }
  }
  if (!best) return -1;
  best.scrollTop = Math.min(y, bestRange);
  return best.scrollTop;
}"""

SET_TRACK_JS = """(x) => {
  const track = document.querySelector('#placeDlgBody .ph-track');
  if (!track) return -1;
  track.scrollLeft = x;
  return track.scrollLeft;
}"""


def open_place(page, pid: str) -> None:
    loc = page.locator(f'#spotList .spot[data-id="{pid}"] .spot-name').first
    loc.scroll_into_view_if_needed()
    loc.click()
    page.wait_for_function("() => { const d = document.getElementById('placeDlg'); return !!(d && d.open); }", timeout=6000)
    page.wait_for_timeout(320)


def close_x(page) -> None:
    page.locator("#placeDlg .dlg-x").first.click()
    page.wait_for_timeout(230)


def wait_counter(page, want: str, tag: str, what: str) -> dict:
    try:
        page.wait_for_function(
            "(w) => { const c = document.querySelector('#placeDlgBody .ph-count'); return c && c.textContent.trim() === w; }",
            arg=want, timeout=3000)
    except Exception:
        pass
    g = page.evaluate(GAL_JS)
    check(g.get("counter") == want, f"[{tag}] {what}: 카운터 {g.get('counter')!r} != {want!r}")
    return g


def run_page(browser, port: int, lang: str, country: str, path: str, vname: str, vp: dict, mobile: bool, shots: bool) -> None:
    tag = f"{lang}/{country}/{vname}"
    pk = PICKS[country]
    ctx = browser.new_context(viewport=vp, is_mobile=mobile, has_touch=mobile,
                              locale="ko-KR" if lang == "ko" else "en-US")
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append("pageerror: " + str(e)))
    page.on("console", lambda m: errs.append("console: " + m.text) if m.type == "error" else None)

    page.goto(f"http://127.0.0.1:{port}{path}" + ("&" if "?" in path else "?") + "t=4&v=2", wait_until="load")
    page.wait_for_selector("#spotList details.spot-group", timeout=30000)
    page.wait_for_timeout(400)
    page.click("#grpBtns [data-grp=open]")
    page.wait_for_selector(f'#spotList .spot[data-id="{pk["g1"]}"]', timeout=30000)
    page.wait_for_timeout(320)

    meta = page.evaluate(PLACES_JS, [pk["g1"], pk["g2"], pk["one"], pk["zero"]])
    g1, g2 = meta.get(pk["g1"]) or {}, meta.get(pk["g2"]) or {}
    check(bool(g1.get("imgs")) and len(g1["imgs"]) >= 3, f"[{tag}] 데이터: {pk['g1']} 갤러리 사진 {len(g1.get('imgs') or [])}장")
    check(bool(g2.get("imgs")) and len(g2["imgs"]) >= 2, f"[{tag}] 데이터: {pk['g2']} 갤러리 사진 {len(g2.get('imgs') or [])}장")
    n1 = len(g1.get("imgs") or [])
    n2 = len(g2.get("imgs") or [])

    # A. 목록 카드 사진 배지 — v2.19.0부터 장소명 옆, 사진 1장 이상인 곳에만(장수 일치)
    b1 = page.locator(f'#spotList .spot[data-id="{pk["g1"]}"] .nm-ph.ph-badge')
    check(b1.count() == 1, f"[{tag}] A: {pk['g1']} 카드에 장수 배지 {b1.count()}개 (1개여야 함)")
    if b1.count():
        t = (b1.first.inner_text() or "").strip()
        check(str(n1) in t, f"[{tag}] A: {pk['g1']} 배지 {t!r} 에 {n1} 없음")
    b_one = page.locator(f'#spotList .spot[data-id="{pk["one"]}"] .nm-ph.ph-badge')
    check(b_one.count() == 1 and "1" in (b_one.first.inner_text() or "") if b_one.count() else False,
          f"[{tag}] A: 1장인 {pk['one']} 카드에 📷 1 배지가 있어야 한다 ({b_one.count()})")
    nb = page.locator(f'#spotList .spot[data-id="{pk["zero"]}"] .nm-ph.ph-badge').count()
    check(nb == 0, f"[{tag}] A: 0장인 {pk['zero']} 카드에 배지가 있으면 안 된다 ({nb})")

    # B. 갤러리 열기
    open_place(page, pk["g1"])
    g = page.evaluate(GAL_JS)
    check(g.get("open") and g.get("gal"), f"[{tag}] B: {pk['g1']} 갤러리(.ph-gal)가 열리지 않았다 {g.get('cls')!r}")
    check(g.get("count") == str(n1), f"[{tag}] B: data-count {g.get('count')!r} != {n1}")
    check(g.get("nSlides") == n1, f"[{tag}] B: 슬라이드 {g.get('nSlides')}장 != {n1}")
    check(g.get("nDots") == n1, f"[{tag}] B: 점 {g.get('nDots')}개 != {n1}")
    check(g.get("counter") == f"1/{n1}", f"[{tag}] B: 첫 카운터 {g.get('counter')!r} != 1/{n1}")
    check(g.get("prevDis") is True, f"[{tag}] B: 첫 장에서 이전 화살표가 비활성이 아니다")
    check(g.get("nextDis") is False, f"[{tag}] B: 첫 장에서 다음 화살표가 비활성이다")
    check(g.get("active") == [0], f"[{tag}] B: 첫 점 활성 {g.get('active')}")
    check(g.get("scrollLeft") == 0, f"[{tag}] B: 첫 scrollLeft {g.get('scrollLeft')} != 0")
    check(g.get("capHref") == g1["imgs"][0].get("page"), f"[{tag}] B: 첫 캡션 출처 {g.get('capHref')!r}")
    check(g.get("imgs") and g["imgs"][0]["nw"] > 0, f"[{tag}] B: 첫 사진 naturalWidth {g['imgs'][0]['nw'] if g.get('imgs') else None}")

    # C. 다음 화살표로 끝까지
    for i in range(2, n1 + 1):
        page.locator("#placeDlgBody .ph-next").click()
        g = wait_counter(page, f"{i}/{n1}", tag, f"C 다음→{i}/{n1}")
        page.wait_for_function(
            "() => { const s = document.querySelectorAll('#placeDlgBody .ph-slide img'); return Array.from(s).every(im => im.complete && im.naturalWidth > 0); }",
            timeout=4000)
        g = page.evaluate(GAL_JS)
        check(g.get("active") == [i - 1], f"[{tag}] C: {i}/{n1} 점 활성 {g.get('active')}")
        w = g.get("clientWidth") or 0
        check(w > 0 and abs((g.get("scrollLeft") or 0) - (i - 1) * w) <= max(2, w * 0.03),
              f"[{tag}] C: {i}/{n1} scrollLeft {g.get('scrollLeft')} != {(i - 1) * w}")
        check(g.get("capHref") == g1["imgs"][i - 1].get("page"), f"[{tag}] C: {i}/{n1} 캡션 출처 {g.get('capHref')!r}")
        check(g["imgs"][i - 1]["nw"] > 0, f"[{tag}] C: {i}/{n1} 사진 naturalWidth 0 (깨짐)")
        check(g.get("nextDis") is (i == n1), f"[{tag}] C: {i}/{n1} 다음 화살표 비활성 {g.get('nextDis')}")
        if shots and lang == "ko" and country == "cn" and vname == "M" and i == 2:
            DL.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(DL / "v216_gallery_slide2_mobile.png"))
        LOG.append(f"[{tag}] {pk['g1']} {i}/{n1} scrollLeft {g.get('scrollLeft')} nw {[x['nw'] for x in g['imgs']]}") if i == 2 else None
    # 깨진 사진 0 (모든 슬라이드)
    check(all(x["nw"] > 0 for x in g.get("imgs") or []), f"[{tag}] C: 깨진 사진 있음 {[x['nw'] for x in g.get('imgs') or []]}")

    # D. 이전 화살표 → n1-1, 스와이프(scroll) → 카운터 따라옴
    page.locator("#placeDlgBody .ph-prev").click()
    g = wait_counter(page, f"{n1 - 1}/{n1}", tag, "D 이전 화살표")
    page.evaluate(SET_TRACK_JS, 0)
    page.wait_for_timeout(220)
    g = page.evaluate(GAL_JS)
    check(g.get("counter") == f"1/{n1}", f"[{tag}] D: 스와이프 0 → 카운터 {g.get('counter')!r} != 1/{n1}")
    check(g.get("active") == [0], f"[{tag}] D: 스와이프 0 → 점 활성 {g.get('active')}")
    page.evaluate(SET_TRACK_JS, (g.get("clientWidth") or 1))
    page.wait_for_timeout(220)
    g = page.evaluate(GAL_JS)
    check(g.get("counter") == f"2/{n1}", f"[{tag}] D: 스와이프 1칸 → 카운터 {g.get('counter')!r} != 2/{n1}")
    check(g.get("active") == [1], f"[{tag}] D: 스와이프 1칸 → 점 활성 {g.get('active')}")

    # E. 스크롤 + 2번 사진 → 닫고 다른 장소 → scrollTop 0 · scrollLeft 0 · 1/N
    if shots and lang == "ko" and country == "cn" and vname == "PC":
        DL.mkdir(parents=True, exist_ok=True)
        page.evaluate(SET_TRACK_JS, 0)
        page.wait_for_timeout(150)
        page.screenshot(path=str(DL / "v216_gallery_pc.png"))
    if shots and lang == "ko" and country == "cn" and vname == "M":
        page.evaluate(SET_TRACK_JS, 0)
        page.wait_for_timeout(150)
        page.screenshot(path=str(DL / "v216_gallery_mobile.png"))
        page.evaluate(SET_TRACK_JS, (page.evaluate(GAL_JS).get("clientWidth") or 1))
        page.wait_for_timeout(200)
    top = page.evaluate(SCROLL_BODY_JS, 400)
    check(top >= 0, f"[{tag}] E: 팝업 본문 스크롤 상자를 찾지 못했다")
    close_x(page)
    check(not page.evaluate("() => document.getElementById('placeDlg').open"), f"[{tag}] E: ✕ 로 닫히지 않았다")
    open_place(page, pk["g2"])
    g = page.evaluate(GAL_JS)
    page.wait_for_timeout(220)
    g2s = page.evaluate(GAL_JS)
    check(g.get("count") == str(n2) and g.get("nSlides") == n2, f"[{tag}] E: {pk['g2']} 갤러리 {g.get('nSlides')}장 != {n2}")
    check(g2s.get("dlgScrollTop") == 0 and g2s.get("bodyScrollTop") == 0,
          f"[{tag}] E: 다시 연 팝업 scrollTop dlg={g2s.get('dlgScrollTop')} body={g2s.get('bodyScrollTop')} (0이어야 함)")
    check(g2s.get("scrollLeft") == 0, f"[{tag}] E: 다시 연 갤러리 scrollLeft {g2s.get('scrollLeft')} != 0")
    check(g2s.get("counter") == f"1/{n2}", f"[{tag}] E: 다시 연 갤러리 카운터 {g2s.get('counter')!r} != 1/{n2}")
    check(g2s.get("active") == [0], f"[{tag}] E: 다시 연 갤러리 점 활성 {g2s.get('active')}")
    check(g2s.get("prevDis") is True, f"[{tag}] E: 다시 연 갤러리 이전 화살표가 비활성이 아니다")
    LOG.append(f"[{tag}] {pk['g1']} scroll {top} → 닫기 → {pk['g2']} scrollTop {g2s.get('bodyScrollTop')} scrollLeft {g2s.get('scrollLeft')} {g2s.get('counter')}")
    close_x(page)

    # F. 1장 장소 — 기존 단일 사진
    open_place(page, pk["one"])
    g = page.evaluate(GAL_JS)
    check(g.get("open") and not g.get("gal") and not g.get("empty"), f"[{tag}] F: 1장 장소가 단일 사진이 아니다 cls={g.get('cls')!r}")
    check(len(g.get("imgs") or []) == 1, f"[{tag}] F: 1장 장소 사진 {len(g.get('imgs') or [])}장")
    check(g.get("imgs") and g["imgs"][0]["nw"] > 0, f"[{tag}] F: 1장 장소 사진 naturalWidth 0")
    check(bool(g.get("capText")), f"[{tag}] F: 1장 장소 캡션 없음")
    close_x(page)

    # G. 0장 장소 — 자리 표시
    open_place(page, pk["zero"])
    g = page.evaluate(GAL_JS)
    check(g.get("open") and g.get("empty") and not g.get("gal"), f"[{tag}] G: 0장 장소가 자리 표시가 아니다 cls={g.get('cls')!r}")
    check(NO_PHOTO[lang] in (g.get("text") or ""), f"[{tag}] G: 0장 장소 문구 {g.get('text')!r}")
    check(len(g.get("imgs") or []) == 0, f"[{tag}] G: 0장 장소에 사진 img 가 있다")
    check((g.get("docOverflowX") or 0) <= 0, f"[{tag}] G: 문서 가로 넘침 {g.get('docOverflowX')}px")
    check(abs(g.get("bodyOverflowX") or 0) <= 1, f"[{tag}] G: 팝업 본문 가로 넘침 {g.get('bodyOverflowX')}px")
    close_x(page)

    # H. 에러·가로 넘침
    ov = page.evaluate("() => document.documentElement.scrollWidth - innerWidth")
    check(ov <= 0, f"[{tag}] H: 가로 넘침 {ov}px")
    check(len(errs) == 0, f"[{tag}] H: 콘솔·페이지 에러 {errs[:3]}")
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
                    run_page(b, port, lang, country, path, vname, vp, mobile, shots)
            b.close()
    finally:
        httpd.shutdown()
        httpd.server_close()

    for ln in LOG:
        print(" ", ln)
    if FAILS:
        print(f"FAIL — {CHECKS} checks, {len(FAILS)} failed")
        for f in FAILS:
            print(" -", f)
        return 1
    print(f"OK — v2.16.0 장소 사진 1~5장 갤러리 ({CHECKS} checks, 0 failed)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
