#!/usr/bin/env python3
"""필드노트 v2.15.1 — 장소 세부 팝업(및 다른 팝업)을 닫았다 다시 열면 스크롤이 맨 위(0)에서 시작.

동만 님 요청: "장소 세부 팝업을 확인 후에 닫고 다른장소를 클릭하면 이전에 종료시의 스크롤 위치가
저장이 되는 현상이 있어. 껏다가 다시 팝업을 키면 스크롤이 맨 위에 위치해야하는데"

원인: openPlace() 가 dlg.showModal() 전에(닫혀 있어 display:none 인 동안) body.scrollTop = 0 을
대입했는데, display:none 인 요소에는 그 대입이 먹지 않아 닫을 때의 스크롤 위치가 다음에 열 때
그대로 되살아났다.

검사 항목 (한/영 × 중국/일본 × PC 1440 / 모바일 390)
  A. 장소 A 열기 → 본문을 아래로 스크롤(scrollTop > 300 확인) → 닫기(✕) → 장소 B 열기
     → dialog 자신·본문(.dlg-body)·안쪽 스크롤 상자 모두 scrollTop == 0, 다른 장소(B)가 열림
  B. 같은 장소 A 를 스크롤 후 닫고(Esc) 다시 열어도 scrollTop == 0
  C. 아래 「닫기」 버튼으로 닫고 다시 열어도 scrollTop == 0
  D. 열린 팝업 안의 「함께 가면 좋은 곳」(data-open)으로 다른 장소로 전환해도 scrollTop == 0
  E. #entryDlg (입국 서류 매뉴얼): 스크롤 → 닫기 → 다시 열기 → scrollTop == 0
  F. #itrDlg (통역기): 스크롤 → 닫기 → 다시 열기 → scrollTop == 0
  G. 콘솔·페이지 에러 0, 가로 넘침 0px

    python3 tests/hub_v2151_dialog_scroll_check.py           # 검사만
    python3 tests/hub_v2151_dialog_scroll_check.py --shots   # + downloads/v2151_*.png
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


# dialog 와 그 안에서 실제로 세로 스크롤되는 모든 상자(overflow auto/scroll)의 scrollTop 을 읽는다
DIALOG_STATE = """(id) => {
  const d = document.getElementById(id);
  if (!d) return null;
  const all = [d, ...d.querySelectorAll('*')];
  const scrollers = [];
  for (const el of all) {
    const cs = getComputedStyle(el);
    if (el.scrollHeight > el.clientHeight + 2 && /auto|scroll/.test(cs.overflowY)) {
      scrollers.push({tag: el.tagName, id: el.id || '', cls: String(el.className || ''),
                      st: el.scrollTop, sh: el.scrollHeight, ch: el.clientHeight});
    }
  }
  return {
    open: !!d.open,
    dlgScrollTop: d.scrollTop,
    title: d.open ? ((d.querySelector('h3') || {}).innerText || '').replace(/\\s+/g, ' ').trim().slice(0, 80) : '',
    scrollers: scrollers,
    maxRange: scrollers.reduce((a, s) => Math.max(a, s.sh - s.ch), 0),
    overflow: document.documentElement.scrollWidth - innerWidth
  };
}"""

# dialog 안에서 가장 긴 세로 스크롤 상자를 찾아 y 로 내린다 → 실제 적용된 scrollTop 반환
SCROLL_DLG = """([id, y]) => {
  const d = document.getElementById(id);
  if (!d) return -1;
  const all = [d, ...d.querySelectorAll('*')];
  let best = null, bestRange = -1;
  for (const el of all) {
    const cs = getComputedStyle(el);
    const range = el.scrollHeight - el.clientHeight;
    if (range > 0 && /auto|scroll/.test(cs.overflowY) && range > bestRange) { best = el; bestRange = range; }
  }
  if (!best) return -1;
  best.scrollTop = y;
  return best.scrollTop;
}"""

CLOSED = "() => { const d = document.getElementById('placeDlg'); return !(d && d.open); }"


def all_zero(st: dict, tag: str, what: str) -> None:
    check(st is not None and st["open"], f"[{tag}] {what}: 팝업이 열려 있지 않다 {st}")
    if not st or not st["open"]:
        return
    check(st["dlgScrollTop"] == 0, f"[{tag}] {what}: dialog 자체 scrollTop {st['dlgScrollTop']} != 0")
    for sc in st["scrollers"]:
        check(sc["st"] == 0,
              f"[{tag}] {what}: 스크롤 상자 {sc['tag']}#{sc['id']}.{sc['cls']} scrollTop {sc['st']} != 0")


def open_card(page, idx: int) -> None:
    page.locator("#spotList .spot .spot-name").nth(idx).click()
    page.wait_for_timeout(320)
    page.wait_for_function("() => { const d = document.getElementById('placeDlg'); return !!(d && d.open); }", timeout=5000)


def close_x(page, dlg_id: str = "placeDlg") -> None:
    page.locator(f"#{dlg_id} .dlg-x").first.click()
    page.wait_for_timeout(230)


def run_page(browser, port: int, lang: str, country: str, path: str, vname: str, vp: dict, mobile: bool, shots: bool) -> None:
    tag = f"{lang}/{country}/{vname}"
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
    page.wait_for_selector("#spotList [data-sel]", timeout=30000)
    page.wait_for_timeout(320)

    n = page.locator("#spotList .spot").count()
    check(n >= 2, f"[{tag}] 장소 카드가 2개 미만이다 ({n})")

    # 스크롤할 내용이 충분히 긴 장소 A 를 첫 몇 장 안에서 찾는다
    ia = None
    for i in range(min(n, 14)):
        open_card(page, i)
        st = page.evaluate(DIALOG_STATE, "placeDlg")
        close_x(page)
        if st and st["maxRange"] >= 320:
            ia = i
            break
    check(ia is not None, f"[{tag}] scrollTop > 300 만큼 스크롤되는 장소를 찾지 못했다")
    if ia is None:
        ctx.close()
        return
    ib = (ia + 1) % n

    # A. 장소 A → 스크롤(400) → ✕ 닫기 → 장소 B 열기 → 0
    open_card(page, ia)
    sa = page.evaluate(DIALOG_STATE, "placeDlg")
    all_zero(sa, tag, "A 첫 열기")
    top_a = page.evaluate(SCROLL_DLG, ["placeDlg", 400])
    check(top_a > 300, f"[{tag}] A: 스크롤 전/후 값이 300 을 넘지 않는다 (scrollTop={top_a})")
    close_x(page)
    check(page.evaluate(CLOSED), f"[{tag}] A: ✕ 로 닫히지 않았다")
    open_card(page, ib)
    sb = page.evaluate(DIALOG_STATE, "placeDlg")
    page.wait_for_timeout(200)                 # 지연 초기화(rAF·타이머) 뒤에도 0 인지
    sb2 = page.evaluate(DIALOG_STATE, "placeDlg")
    check(sb["title"] != sa["title"], f"[{tag}] A→B: 다른 장소가 열리지 않았다 ({sa['title'][:24]!r} → {sb['title'][:24]!r})")
    all_zero(sb, tag, "A 스크롤 후 닫고 B 열기(직후)")
    all_zero(sb2, tag, "A 스크롤 후 닫고 B 열기(200ms 뒤)")
    LOG.append(f"[{tag}] A(x{ia}) scrollTop {top_a} → 닫기(✕) → B(x{ib}) scrollTop {sb2['dlgScrollTop']}"
               + (f" / scroller {[s['st'] for s in sb2['scrollers']]}" if sb2["scrollers"] else ""))
    if shots and lang == "ko" and country == "cn" and vname in ("PC", "M"):
        DL.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(DL / f"v2151_place_reopen_top_{'pc' if vname == 'PC' else 'mobile'}.png"))
    close_x(page)

    # B. 같은 장소 A → 스크롤 → Esc 닫기 → 다시 A → 0
    open_card(page, ia)
    top_b = page.evaluate(SCROLL_DLG, ["placeDlg", 400])
    check(top_b > 300, f"[{tag}] B: 스크롤 값 {top_b}")
    page.keyboard.press("Escape")
    page.wait_for_timeout(260)
    check(page.evaluate(CLOSED), f"[{tag}] B: Esc 로 닫히지 않았다")
    open_card(page, ia)
    sb3 = page.evaluate(DIALOG_STATE, "placeDlg")
    page.wait_for_timeout(200)
    sb4 = page.evaluate(DIALOG_STATE, "placeDlg")
    check(sb3["title"] == sa["title"], f"[{tag}] B: 같은 장소 A 가 다시 열리지 않았다")
    all_zero(sb3, tag, "B 같은 장소 A 다시 열기(직후)")
    all_zero(sb4, tag, "B 같은 장소 A 다시 열기(200ms 뒤)")
    LOG.append(f"[{tag}] A(x{ia}) scrollTop {top_b} → 닫기(Esc) → A 다시 열기 scrollTop {sb4['dlgScrollTop']}"
               + (f" / scroller {[s['st'] for s in sb4['scrollers']]}" if sb4["scrollers"] else ""))
    close_x(page)

    # C. 장소 A → 스크롤 → 아래 「닫기」 버튼 → 장소 B → 0
    open_card(page, ia)
    top_c = page.evaluate(SCROLL_DLG, ["placeDlg", 400])
    check(top_c > 300, f"[{tag}] C: 스크롤 값 {top_c}")
    page.locator("#placeDlgFoot [data-close]").click()
    page.wait_for_timeout(230)
    check(page.evaluate(CLOSED), f"[{tag}] C: 아래 닫기 버튼으로 닫히지 않았다")
    open_card(page, ib)
    sc = page.evaluate(DIALOG_STATE, "placeDlg")
    all_zero(sc, tag, "C 닫기 버튼 뒤 B 열기")
    close_x(page)

    # D. 열린 팝업 안 추천(data-open)으로 다른 장소로 전환 → 0
    open_card(page, ia)
    top_d = page.evaluate(SCROLL_DLG, ["placeDlg", 400])
    check(top_d > 300, f"[{tag}] D: 스크롤 값 {top_d}")
    rec = page.locator("#placeDlg [data-open]").first
    check(page.locator("#placeDlg [data-open]").count() > 0, f"[{tag}] D: 팝업 안 추천 장소 버튼이 없다")
    if page.locator("#placeDlg [data-open]").count() > 0:
        rec_title = page.evaluate("() => { const b = document.querySelector('#placeDlg [data-open]'); return (b.getAttribute('aria-label') || b.textContent || '').slice(0, 20); }")
        rec.click()
        page.wait_for_timeout(350)
        sd = page.evaluate(DIALOG_STATE, "placeDlg")
        check(sd["title"] != sa["title"], f"[{tag}] D: 추천({rec_title!r})을 눌러도 다른 장소로 바뀌지 않았다")
        all_zero(sd, tag, "D 팝업 안 추천으로 전환")
        LOG.append(f"[{tag}] A(x{ia}) scrollTop {top_d} → 팝업 안 추천 전환 scrollTop {sd['dlgScrollTop']}")
    close_x(page)

    # E. #entryDlg — 입국 서류 매뉴얼: 스크롤 → 닫기 → 다시 열기 → 0
    page.click("#tab-2")
    page.wait_for_selector("#manualCard [data-entry-manual]", timeout=30000)
    page.wait_for_timeout(400)
    man = page.locator("#manualCard [data-entry-manual]").first
    man.scroll_into_view_if_needed()
    page.wait_for_timeout(150)
    man.click()
    page.wait_for_timeout(320)
    e0 = page.evaluate(DIALOG_STATE, "entryDlg")
    check(e0 and e0["open"], f"[{tag}] E: #entryDlg 가 열리지 않았다")
    if e0 and e0["open"]:
        top_e = page.evaluate(SCROLL_DLG, ["entryDlg", 300])
        check(top_e > 100, f"[{tag}] E: #entryDlg 스크롤 값 {top_e}")
        close_x(page, "entryDlg")
        e1 = page.evaluate(DIALOG_STATE, "entryDlg")
        check(e1 is not None and not e1["open"], f"[{tag}] E: #entryDlg 가 ✕ 로 닫히지 않았다")
        man.scroll_into_view_if_needed()
        man.click()
        page.wait_for_timeout(300)
        e2 = page.evaluate(DIALOG_STATE, "entryDlg")
        page.wait_for_timeout(200)
        e3 = page.evaluate(DIALOG_STATE, "entryDlg")
        check(e2 and e2["title"] == e0["title"], f"[{tag}] E: 같은 매뉴얼이 다시 열리지 않았다")
        all_zero(e2, tag, "E #entryDlg 다시 열기(직후)")
        all_zero(e3, tag, "E #entryDlg 다시 열기(200ms 뒤)")
        LOG.append(f"[{tag}] #entryDlg scrollTop {top_e} → 닫기 → 다시 열기 scrollTop {e3['dlgScrollTop']}")
        page.keyboard.press("Escape")
        page.wait_for_timeout(220)
        check(not page.evaluate("() => document.getElementById('entryDlg').open"), f"[{tag}] E: #entryDlg Esc 닫기 실패")

    # F. #itrDlg — 통역기: 스크롤 → 닫기 → 다시 열기 → 0
    page.wait_for_selector("#itrOpen", timeout=15000)
    page.click("#itrOpen")
    page.wait_for_timeout(320)
    i0 = page.evaluate(DIALOG_STATE, "itrDlg")
    check(i0 and i0["open"], f"[{tag}] F: #itrDlg 가 열리지 않았다")
    if i0 and i0["open"]:
        top_i = page.evaluate(SCROLL_DLG, ["itrDlg", 200])
        if top_i > 0:
            check(top_i <= 200, f"[{tag}] F: #itrDlg 스크롤 값 {top_i}")
        close_x(page, "itrDlg")
        check(not page.evaluate("() => document.getElementById('itrDlg').open"), f"[{tag}] F: #itrDlg 가 ✕ 로 닫히지 않았다")
        page.click("#itrOpen")
        page.wait_for_timeout(300)
        i1 = page.evaluate(DIALOG_STATE, "itrDlg")
        page.wait_for_timeout(200)
        i2 = page.evaluate(DIALOG_STATE, "itrDlg")
        all_zero(i1, tag, "F #itrDlg 다시 열기(직후)")
        all_zero(i2, tag, "F #itrDlg 다시 열기(200ms 뒤)")
        LOG.append(f"[{tag}] #itrDlg scrollTop {top_i} → 닫기 → 다시 열기 scrollTop {i2['dlgScrollTop']}")
        close_x(page, "itrDlg")

    # G. 가로 넘침·에러
    ov = page.evaluate("() => document.documentElement.scrollWidth - innerWidth")
    check(ov <= 0, f"[{tag}] 가로 넘침 {ov}px")
    check(len(errs) == 0, f"[{tag}] 콘솔·페이지 에러 {errs[:3]}")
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
    print(f"OK — v2.15.1 팝업을 닫았다 다시 열면 스크롤이 맨 위(0) ({CHECKS} checks, 0 failed)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
