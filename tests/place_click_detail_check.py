#!/usr/bin/env python3
"""장소 카드·지도 핀·지도 밖 칩 클릭은 세부 팝업만 연다 (v2.12.1, 2026-12-31 요청 #36353).

동만 님 요청: "장소 세부내용 확인하기위해 버튼을 누르면 선택이 되는 현상이 있어.
세부내용에서 동선에 담기버튼을 누를때 추가되도록 해줘."

검사 항목 (한/영 · 중국/일본 · PC 1440 / 모바일 390)
  A. 미선택 상태에서 장소 카드 본문(.spot-d)·제목(.spot-name)·‘상세’ [data-open] 클릭
     → 세부 팝업이 열리고 동선/선택은 늘지 않는다 (0곳)
  B. 세부 팝업의 ‘＋ 동선에 담기’ 버튼 → ‘✓ 동선에 있음’으로 바뀌고 동선 1곳 추가
     (다시 누르면 해제 → ‘＋ 동선에 담기’로 돌아오고 0곳)
  C. 이미 선택된 장소 카드를 눌러도 세부 팝업만 열리고 선택 수는 그대로
  D. 지도 핀(.pin) 클릭 → 세부 팝업만 열리고 번호 핀/선택 수 변화 없음
  E. 지도 밖에서 고르기 칩([data-pin-chip]) 클릭 → 세부 팝업만 열리고 선택 수 변화 없음,
     팝업의 ‘＋ 동선에 담기’로 추가/해제
  F. 콘솔·페이지 에러 0, 가로 넘침 0px

    python3 tests/place_click_detail_check.py           # 검사만
    python3 tests/place_click_detail_check.py --shots   # + downloads/place_detail_*.png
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
TXT = {
    "ko": {"add": "＋ 동선에 담기", "on": "✓ 동선에 있음"},
    "en": {"add": "＋ Add to route", "on": "✓ On your route"},
}
VIEWS = [("PC", {"width": 1440, "height": 900}, False), ("M", {"width": 390, "height": 844}, True)]

FAILS: list[str] = []
CHECKS = 0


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


STATE = """() => {
  const q = s => document.querySelector(s), qa = s => [...document.querySelectorAll(s)];
  const d = q('#placeDlg');
  const addBtn = q('#placeDlgFoot [data-sel]');
  return {
    dlg: !!(d && d.open),
    title: d && d.open ? ((q('#placeDlg h3') || {}).innerText || '').replace(/\\s+/g, ' ').trim() : '',
    footLabel: addBtn ? addBtn.textContent.trim() : '',
    sel: qa('#spotList [data-sel][aria-pressed="true"]').length,
    numbered: qa('#mpStage .pin:not(.unnumbered)').length,
    chips: qa('#mpChips [data-pin-chip][aria-pressed="true"]').length,
    bar: ((q('#selBar') || {}).innerText || '').replace(/\\s+/g, ' ').trim(),
    overflow: document.documentElement.scrollWidth - innerWidth
  };
}"""

# 화면에서 실제로 누를 수 있는 핀 하나의 중심 좌표 (다른 핀·단추에 안 가리는 곳)
PIN_POINT = """(needUnnumbered) => {
  const st = document.getElementById('mpStage');
  if (!st) return null;
  const r0 = st.getBoundingClientRect();
  const list = [...st.querySelectorAll('.pin')].filter(b => !needUnnumbered || b.classList.contains('unnumbered'));
  for (const b of list) {
    const r = b.getBoundingClientRect();
    if (!r.width || !r.height) continue;
    const x = r.x + r.width / 2, y = r.y + r.height / 2;
    if (x < r0.x + 4 || y < r0.y + 4 || x > r0.right - 4 || y > r0.bottom - 4) continue;
    const top = document.elementFromPoint(x, y);
    if (top === b) return { x, y, id: b.getAttribute('data-pin') };
  }
  return null;
}"""


def close_dlg(page) -> None:
    page.keyboard.press("Escape")
    page.wait_for_timeout(180)
    if page.evaluate("() => { const d = document.getElementById('placeDlg'); if (d && d.open) { d.close(); return true; } return false; }"):
        page.wait_for_timeout(150)


def run_page(browser, port: int, lang: str, country: str, path: str, vname: str, vp: dict, mobile: bool, shots: bool) -> None:
    tag = f"{lang}/{country}/{vname}"
    t = TXT[lang]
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
    page.wait_for_timeout(350)

    s0 = page.evaluate(STATE)
    check(s0["sel"] == 0 and s0["numbered"] == 0 and s0["chips"] == 0, f"[{tag}] 처음부터 선택된 곳이 있다 {s0}")

    # A-1. 카드 본문(설명 글) 클릭 → 세부 팝업만
    page.locator("#spotList .spot .spot-d").first.click()
    page.wait_for_timeout(300)
    s = page.evaluate(STATE)
    check(s["dlg"], f"[{tag}] 카드 본문을 눌러도 세부 팝업이 안 열린다")
    check(s["sel"] == 0 and s["numbered"] == 0, f"[{tag}] 카드 본문 클릭으로 동선에 담겼다 {s}")
    check(t["add"] in s["footLabel"], f"[{tag}] 세부 팝업의 동선 담기 버튼 글자 {s['footLabel']!r}")
    if shots and lang == "ko" and country == "cn" and vname in ("PC", "M"):
        DL.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(DL / f"place_detail_open_{'pc' if vname == 'PC' else 'mobile'}.png"))
    close_dlg(page)

    # A-2. 카드 제목 클릭
    page.locator("#spotList .spot .spot-name").first.click()
    page.wait_for_timeout(300)
    s = page.evaluate(STATE)
    check(s["dlg"] and s["sel"] == 0, f"[{tag}] 제목 클릭이 팝업만 열지 않는다 {s}")
    close_dlg(page)

    # A-3. ‘상세’ 버튼([data-open]) 클릭
    page.locator("#spotList .spot-act [data-open]").first.click()
    page.wait_for_timeout(300)
    s = page.evaluate(STATE)
    check(s["dlg"] and s["sel"] == 0, f"[{tag}] 상세 버튼이 팝업만 열지 않는다 {s}")
    close_dlg(page)

    # B. 세부 팝업의 ‘＋ 동선에 담기’ → 추가, 다시 누르면 해제
    page.locator("#spotList .spot .spot-name").first.click()
    page.wait_for_timeout(300)
    sel_id = page.evaluate("() => { const d = document.getElementById('placeDlgFoot [data-sel]'); return d ? d.getAttribute('data-sel') : ''; }")
    page.locator("#placeDlgFoot [data-sel]").click()
    page.wait_for_timeout(350)
    s = page.evaluate(STATE)
    check(s["dlg"] and t["on"] in s["footLabel"], f"[{tag}] 팝업 ‘동선에 담기’ 뒤 버튼이 ‘있음’으로 안 바뀐다 {s['footLabel']!r}")
    check(s["sel"] == 1, f"[{tag}] 팝업 ‘동선에 담기’ 뒤 선택 수 {s['sel']}")
    if shots and lang == "ko" and country == "cn" and vname in ("PC", "M"):
        page.screenshot(path=str(DL / f"place_detail_added_{'pc' if vname == 'PC' else 'mobile'}.png"))
    page.locator("#placeDlgFoot [data-sel]").click()
    page.wait_for_timeout(350)
    s = page.evaluate(STATE)
    check(s["dlg"] and t["add"] in s["footLabel"] and s["sel"] == 0, f"[{tag}] 팝업에서 다시 눌러 해제가 안 된다 {s}")
    close_dlg(page)

    # C. 선택된 상태의 카드 클릭도 팝업만 열고 선택 수 유지
    page.locator("#spotList .spot .spot-name").first.click()
    page.wait_for_timeout(250)
    page.locator("#placeDlgFoot [data-sel]").click()
    page.wait_for_timeout(300)
    close_dlg(page)
    before = page.evaluate(STATE)
    check(before["sel"] == 1, f"[{tag}] 선택 상태 준비 실패 {before}")
    page.locator("#spotList .spot .spot-d").first.click()
    page.wait_for_timeout(300)
    s = page.evaluate(STATE)
    check(s["dlg"] and s["sel"] == 1, f"[{tag}] 선택된 카드를 눌렀을 때 동선이 풀리거나 늘었다 {s}")
    close_dlg(page)

    # D. 지도 핀 클릭 → 세부 팝업만, 번호 핀·선택 수 변화 없음
    page.click("#tab-6")
    page.wait_for_selector("#mpChips [data-pin-chip]", timeout=30000)
    page.wait_for_timeout(1000)
    page.locator("#mpStage").scroll_into_view_if_needed()
    page.wait_for_timeout(300)
    base = page.evaluate(STATE)
    pt = page.evaluate(PIN_POINT, True)
    check(pt is not None, f"[{tag}] 누를 수 있는 미선택 핀이 없다")
    if pt:
        page.mouse.click(pt["x"], pt["y"])
        page.wait_for_timeout(400)
        s = page.evaluate(STATE)
        check(s["dlg"], f"[{tag}] 지도 핀을 눌러도 세부 팝업이 안 열린다 id={pt['id']}")
        check(s["numbered"] == base["numbered"] and s["sel"] == base["sel"] and s["chips"] == base["chips"],
              f"[{tag}] 지도 핀 클릭으로 동선에 담겼다 {base} → {s}")
        if shots and lang == "ko" and country == "cn" and vname == "M":
            page.screenshot(path=str(DL / "place_map_pin_detail_mobile.png"))
        close_dlg(page)

    # E. 지도 밖에서 고르기 칩 → 세부 팝업만, 팝업의 담기 버튼으로 추가/해제
    #    (D에서 이미 1곳이 담겨 있으므로 초기화 뒤 확인한다)
    page.locator("#mpReset").click()
    page.wait_for_timeout(300)
    base = page.evaluate(STATE)
    check(base["numbered"] == 0 and base["chips"] == 0 and base["sel"] == 0, f"[{tag}] 동선 비우기 실패 {base}")
    chip = page.locator("#mpChips [data-pin-chip]").first
    chip.scroll_into_view_if_needed()
    chip_id = chip.get_attribute("data-pin-chip")
    chip.click()
    page.wait_for_timeout(350)
    s = page.evaluate(STATE)
    check(s["dlg"], f"[{tag}] 지도 밖 칩을 눌러도 세부 팝업이 안 열린다 id={chip_id}")
    check(s["numbered"] == 0 and s["chips"] == 0 and s["sel"] == 0, f"[{tag}] 지도 밖 칩 클릭으로 동선에 담겼다 {s}")
    check(t["add"] in s["footLabel"], f"[{tag}] 지도 밖 칩 팝업의 담기 버튼 {s['footLabel']!r}")
    page.locator("#placeDlgFoot [data-sel]").click()
    page.wait_for_timeout(400)
    s = page.evaluate(STATE)
    check(s["dlg"] and t["on"] in s["footLabel"], f"[{tag}] 지도 밖 칩 팝업에서 담기 뒤 버튼 글자 {s['footLabel']!r}")
    check(s["numbered"] == 1 and s["chips"] == 1 and s["sel"] == 1, f"[{tag}] 지도 밖 칩 팝업에서 담기 뒤 상태 {s}")
    page.locator("#placeDlgFoot [data-sel]").click()
    page.wait_for_timeout(400)
    s = page.evaluate(STATE)
    check(s["dlg"] and t["add"] in s["footLabel"] and s["numbered"] == 0 and s["chips"] == 0 and s["sel"] == 0,
          f"[{tag}] 지도 밖 칩 팝업에서 해제 뒤 상태 {s}")
    close_dlg(page)

    # F. 넘침·에러
    s = page.evaluate(STATE)
    check(s["overflow"] <= 0, f"[{tag}] 가로 넘침 {s['overflow']}px")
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
                    if vname == "PC" and not (lang == "ko" and country == "cn"):
                        continue  # PC 대표 1화면, 모바일은 4화면 모두 (영어 PC는 en/cn만 추가 확인)
                    run_page(b, port, lang, country, path, vname, vp, mobile, shots)
                    if lang == "en" and country == "cn" and vname == "PC":
                        pass
            # 영어 PC 화면도 따로 확인 (PC 1440 · en/cn)
            run_page(b, port, "en", "cn", "/en/apps/global/", "PC", {"width": 1440, "height": 900}, False, shots)
            b.close()
    finally:
        httpd.shutdown()
        httpd.server_close()

    if FAILS:
        print(f"FAIL — {CHECKS} checks, {len(FAILS)} failed")
        for f in FAILS:
            print(" -", f)
        return 1
    print(f"OK — 장소 클릭은 세부 팝업만 · 동선 추가는 팝업 버튼으로 ({CHECKS} checks, 0 failed)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
