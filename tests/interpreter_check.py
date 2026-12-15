#!/usr/bin/env python3
"""통역기 점검 — 4개 허브와 통합 미니앱에서 통역기가 국가·언어에 맞게 도는지 본다.

  1) 4개 허브: 통역기 버튼 → 모달이 열리고, 언어쌍·방향 버튼·회화 칩이 페이지에 맞게 뜬다
  2) 칩을 누르면 상대 언어 큰 글씨가 0초에 뜨고, 방향을 바꾸면 상대가 하는 말 세트로 바뀐다
  3) 실제 무료 번역(MyMemory)이 4개 언어쌍 모두 응답한다 (네트워크 열린 상태)
  4) 390px에서 가로 넘침 0px, 콘솔 에러 0건
  5) 미니앱: 앱과 같은 조건(바깥 요청 차단)에서도 백엔드(api/translate) 경로로 번역이 된다

    python3 tests/interpreter_check.py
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
    "/workspace/.libs/usr/lib/x86_64-linux-gnu:" + os.environ.get("LD_LIBRARY_PATH", "")
)
from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]        # the repo: the four live hubs
WORK = ROOT.parent                                 # /workspace: the in-app mini-app copy
PORT = 8801
MINI_PORT = 8802

PAGES = [
    ("/apps/china/xian-shanghai/", "ko-cn", "🇰🇷 한국어 ↔ 🇨🇳 중국어", "한국어 → 중국어", "请带我去这里。", "여기로 가 주세요"),
    ("/apps/japan/kagoshima/", "ko-jp", "🇰🇷 한국어 ↔ 🇯🇵 일본어", "한국어 → 일본어", "ここへ行ってください。", "여기로 가 주세요"),
    ("/en/apps/china/xian-shanghai/", "en-cn", "🇺🇸 English ↔ 🇨🇳 Chinese", "English → Chinese", "请带我去这里。", "Please take me here"),
    ("/en/apps/japan/kagoshima/", "en-jp", "🇺🇸 English ↔ 🇯🇵 Japanese", "English → Japanese", "ここへ行ってください。", "Please take me here"),
]

PROBE = """() => {
  const dl = document.querySelector('#itrDlg');
  const q = s => document.querySelector(s);
  const big = q('#itrBig'), small = q('#itrSmall');
  return {
    open: !!(dl && dl.open),
    pair: (q('#itrPair') || {}).textContent || '',
    modes: Array.from(document.querySelectorAll('#itrDlg [data-itr-mode]')).map(b => b.textContent),
    onMode: (q('#itrDlg [data-itr-mode].on') || {}).getAttribute ? q('#itrDlg [data-itr-mode].on').getAttribute('data-itr-mode') : null,
    chips: document.querySelectorAll('#itrChips [data-itr-ph]').length,
    chip0: q('#itrChips [data-itr-ph="0"] b') ? q('#itrChips [data-itr-ph="0"] b').textContent : '',
    big: big ? big.textContent : '',
    bigEmpty: big ? big.classList.contains('empty') : null,
    small: small ? small.textContent : '',
    showcase: dl ? dl.classList.contains('showcase') : null,
    overflow: document.documentElement.scrollWidth - innerWidth,
    bigFont: big ? parseFloat(getComputedStyle(big).fontSize) : 0,
    errors: window.__errs || []
  };
}"""

fails: list[str] = []
notes: list[str] = []


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def check(cond, msg):
    if not cond:
        fails.append(msg)


def main() -> int:
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", PORT), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    mini_httpd = socketserver.ThreadingTCPServer(("127.0.0.1", MINI_PORT), functools.partial(Quiet, directory=str(WORK)))
    threading.Thread(target=mini_httpd.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            for width in (390, 1280):
                for path, name, pair, outlabel, local0, meaning0 in PAGES:
                    ctx = b.new_context(viewport={"width": width, "height": 900})
                    page = ctx.new_page()
                    errs: list[str] = []
                    page.on("pageerror", lambda e: errs.append(str(e)))
                    page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
                    page.goto(f"http://127.0.0.1:{PORT}{path}", wait_until="load")
                    page.wait_for_selector("#itrOpen", timeout=15000)
                    check(page.locator("#itrOpen").count() == 1, f"{width} {name} 통역기 버튼 없음")
                    page.click("#itrOpen")
                    page.wait_for_timeout(250)
                    d = page.evaluate(PROBE)
                    check(d["open"], f"{width} {name} 모달이 열리지 않음")
                    check(d["pair"] == pair, f"{width} {name} 언어쌍 {d['pair']!r} != {pair!r}")
                    check(d["modes"][0] == outlabel, f"{width} {name} 방향 버튼 {d['modes']}")
                    check(d["chips"] == 14, f"{width} {name} 회화 칩 {d['chips']}개 (14 기대)")
                    check(d["bigEmpty"] is True, f"{width} {name} 처음부터 결과가 차 있음")
                    check(d["overflow"] == 0, f"{width} {name} 가로 넘침 {d['overflow']}px")

                    # 칩을 누르면 큰 글씨가 바로 (네트워크 없이) 뜬다
                    page.click('#itrChips [data-itr-ph="0"]')
                    page.wait_for_timeout(200)
                    d = page.evaluate(PROBE)
                    check(d["big"] == local0, f"{width} {name} 칩 결과 {d['big']!r} != {local0!r}")
                    check(meaning0 in d["small"], f"{width} {name} 칩 뜻 {d['small']!r}")
                    check(d["bigFont"] >= 23, f"{width} {name} 큰 글씨 {d['bigFont']}px")

                    # 크게 보기
                    page.click("#itrShow")
                    page.wait_for_timeout(150)
                    check(page.evaluate("() => document.querySelector('#itrDlg').classList.contains('showcase')"),
                          f"{width} {name} 크게 보기가 안 됨")
                    page.click("#itrShow")
                    page.wait_for_timeout(120)

                    # 방향 전환 → 상대가 하는 말 세트
                    page.click('#itrDlg [data-itr-mode="in"]')
                    page.wait_for_timeout(200)
                    d = page.evaluate(PROBE)
                    check(d["onMode"] == "in", f"{width} {name} 방향 전환 안 됨")
                    check(d["chips"] == 6, f"{width} {name} 듣기 세트 {d['chips']}개 (6 기대)")
                    page.click('#itrChips [data-itr-ph="0"]')
                    page.wait_for_timeout(150)
                    d = page.evaluate(PROBE)
                    expect = "到了。" if "cn" in name else "着きました。"
                    check(expect in d["small"], f"{width} {name} 듣기 칩 원문 {d['small']!r} != {expect!r}")

                    check(not errs, f"{width} {name} 콘솔 에러 {errs[:2]}")
                    ctx.close()

            # 실제 번역 응답 (네트워크 열린 상태) — 네 언어쌍을 모두 한 번씩
            for path, name, pair, outlabel, local0, meaning0 in PAGES:
                ctx = b.new_context(viewport={"width": 390, "height": 844})
                page = ctx.new_page()
                errs: list[str] = []
                page.on("pageerror", lambda e: errs.append(str(e)))
                page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
                page.goto(f"http://127.0.0.1:{PORT}{path}", wait_until="load")
                page.wait_for_selector("#itrOpen", timeout=15000)
                page.click("#itrOpen")
                page.wait_for_timeout(200)
                line = "영수증 주세요" if name.startswith("ko") else "Could I have a receipt, please?"
                page.fill("#itrText", line)
                page.click("#itrGo")
                got = ""
                for _ in range(40):                     # 최대 8초
                    page.wait_for_timeout(200)
                    d = page.evaluate(PROBE)
                    if not d["bigEmpty"] and d["big"] not in ("", "여기에 크게 나옵니다", "Your translation appears here"):
                        got = d["big"]
                        break
                msg = page.evaluate("() => (document.querySelector('#itrMsg') || {}).textContent || ''")
                check(bool(got), f"{name} 실제 번역 실패 (안내: {msg!r})")
                if got:
                    want = "zh" if "cn" in name else "ja"
                    ok = any("\u4e00" <= ch <= "\u9fff" for ch in got) if want == "ja" else any("\u4e00" <= ch <= "\u9fff" for ch in got)
                    check(ok, f"{name} 번역 결과가 상대 언어가 아님: {got!r}")
                    notes.append(f"{name}: {line} → {got}")
                check(not errs, f"{name} 번역 중 콘솔 에러 {errs[:2]}")
                ctx.close()

            # 미니앱: 바깥 요청을 모두 막고, 앱이 넣어 주는 백엔드 경로만 응답하게 해서 확인
            ctx = b.new_context(viewport={"width": 390, "height": 844})
            page = ctx.new_page()
            errs: list[str] = []
            page.on("pageerror", lambda e: errs.append(str(e)))
            page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
            outside: list[str] = []

            def route(r):
                u = r.request.url
                if "/api/translate" in u:
                    q = r.request.url.split("q=")[1].split("&")[0] if "q=" in u else ""
                    r.fulfill(status=200, content_type="application/json",
                              body=json.dumps({"ok": True, "text": "请给我发票。" if "zh" in u else "レシートをください。"}))
                elif "127.0.0.1" in u:
                    r.continue_()
                else:
                    outside.append(u)
                    r.abort()

            page.route("**/*", route)
            page.goto(f"http://127.0.0.1:{MINI_PORT}/mini-apps/global-hub/index.html", wait_until="load")
            page.wait_for_selector("#itrOpen", timeout=15000)
            page.click("#itrOpen")
            page.wait_for_timeout(200)
            page.fill("#itrText", "영수증 주세요")
            page.click("#itrGo")
            page.wait_for_timeout(700)
            d = page.evaluate(PROBE)
            check(d["big"] == "请给我发票。", f"미니앱 백엔드 경로 번역 {d['big']!r}")
            check(not outside, f"미니앱이 바깥으로 요청함 {outside[:3]}")
            page.click('#itrDlg [data-itr-mode="in"]')
            page.wait_for_timeout(200)
            page.click('#itrDlg .dlg-x')            # 모달을 닫은 뒤 국가를 바꾼다
            page.wait_for_timeout(200)
            page.click('.fn-country[data-country="jp"]')
            page.wait_for_timeout(700)
            page.click("#itrOpen")
            page.wait_for_timeout(250)
            d = page.evaluate(PROBE)
            check("🇯🇵" in d["pair"], f"미니앱 국가 전환 뒤 언어쌍 {d['pair']!r}")
            check(d["chips"] == 14, f"미니앱 일본 회화 {d['chips']}개")
            check(not errs, f"미니앱 콘솔 에러 {errs[:2]}")
            ctx.close()
            b.close()
    finally:
        httpd.shutdown()
        httpd.server_close()
        mini_httpd.shutdown()
        mini_httpd.server_close()

    for n in notes:
        print(" ·", n)
    if fails:
        print("FAILURES")
        for f in fails:
            print(" -", f)
        return 1
    print("==== 통역기 점검 통과 (4개 허브 · 미니앱 · 실제 번역) ====")
    return 0


if __name__ == "__main__":
    sys.exit(main())
