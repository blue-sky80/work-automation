#!/usr/bin/env python3
"""동선 편집 점검 — 티켓·코스 플래너·동선 지도가 같은 동선을 읽는지.

동만 님 요청:
  "#11609" 티켓에서 담으면 지도 밖에서 고르기에 표시가 안 되고, 동선 비우기가
          티켓 선택을 지우지 않던 문제 — 한 상태(state.planDays)로 통일
  "#11609" "선택한 장소를 추천동선으로 변경을 하거나 개인이 이동 동선을 변경할 수 있도록
           했었는데 없어졌어. 그리고 출발 장소 선택하는 기능도 없어졌어 동선의 1번인데"
  "#11621" "이동방법에 대한 선택부분도" — 코스 플래너와 동선 지도의 이동수단이 어긋나지 않게

확인하는 것
  ① 티켓 탭에서 담은 곳이 지도 핀·지도 밖에서 고르기(번호 포함)·코스 플래너에 같이 나타난다
  ② ▲ ▼로 순서를 바꾸면 플래너·지도 번호가 함께 바뀐다
  ③ 🚩을 누르면 그 곳이 동선 1번(출발)이 되고 배지가 붙는다
  ④ 추천 동선으로 정리 → 되돌리기, 담은 곳은 그대로
  ⑤ 이동수단(대중교통·도보·차)을 코스 플래너에서 바꾸면 지도 쪽 버튼과 이동 시간이 함께 바뀐다
  ⑥ 한 구간만 이동수단을 바꾸면 그 구간만 바뀐다
  ⑦ 동선 비우기 → 티켓·플래너·지도가 한꺼번에 비고, 새로 고쳐도 그대로다
  ⑧ 390px 가로 넘침 0·콘솔 에러 0

    python3 tests/plan_edit_check.py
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
    "/workspace/.libs/usr/lib/x86_64-linux-gnu:" + os.environ.get("LD_LIBRARY_PATH", "")
)
from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PORT = 8879
CACHE = Path("/workspace/.cache/leaflet-1.9.4")
PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360000002000001e221bc330000000049454e44ae426082"
)
PAGES = [
    ("ko", "/apps/global/", (1280, 1000)),
    ("en", "/en/apps/global/?c=jp", (390, 844)),
]
TXT = {
    "ko": {"add": "담기", "on": "있음", "start": "출발", "undo": "되돌리기", "rec": "추천", "empty": "아직 담은 곳이 없습니다"},
    "en": {"add": "Add", "on": "On", "start": "Start", "undo": "Undo", "rec": "Sort", "empty": "Nothing here yet"},
}
fails: list[str] = []
checks = 0


def check(ok, msg):
    global checks
    checks += 1
    if not ok:
        fails.append(msg)
        print("  FAIL " + msg)


def serve_routes(ctx):
    def handler(route):
        u = route.request.url
        if "leaflet.js" in u:
            route.fulfill(path=str(CACHE / "leaflet.js"), content_type="application/javascript",
                          headers={"access-control-allow-origin": "*"})
        elif "leaflet.css" in u:
            route.fulfill(path=str(CACHE / "leaflet.css"), content_type="text/css",
                          headers={"access-control-allow-origin": "*"})
        elif "tile.openstreetmap.org" in u:
            route.fulfill(body=PNG, content_type="image/png", headers={"access-control-allow-origin": "*"})
        elif "googlesyndication" in u or "adsbygoogle" in u:
            route.fulfill(body="", content_type="application/javascript")
        else:
            route.continue_()
    ctx.route("**/*", handler)


def rows(page):
    return page.evaluate("""() => [...document.querySelectorAll('#planOut .planitem')]
        .filter(r => r.querySelector('.pctl'))
        .map(r => ({name: r.querySelector('.n b').innerText.replace(/\\s+/g, ' ').trim(),
                    start: !!r.querySelector('.pstart'),
                    up: !r.querySelector('[data-plan-up]').disabled,
                    down: !r.querySelector('[data-plan-down]').disabled}))""")


def chips(page):
    return page.evaluate("""() => [...document.querySelectorAll('#mpChips [data-pin-chip]')]
        .filter(b => b.getAttribute('aria-pressed') === 'true')
        .map(b => ({id: b.getAttribute('data-pin-chip'),
                    ord: (b.querySelector('.ord') || {}).textContent || '',
                    name: b.innerText.replace(/\\s+/g, ' ').trim()}))
        .sort((a, b) => Number(a.ord) - Number(b.ord))""")


def tickets(page):
    return page.evaluate("""() => [...document.querySelectorAll('#spotList article.spot')]
        .map(a => ({id: a.getAttribute('data-id'),
                    on: a.querySelector('[data-sel]').getAttribute('aria-pressed') === 'true',
                    label: a.querySelector('[data-sel]').innerText.trim()}))""")


def legs(page):
    # 이동수단·시간·거리는 .legstat 안에 들어 있고 선택박스는 밖에 있다 (2026-12-14 정렬 수정)
    return page.evaluate("""() => [...document.querySelectorAll('#mpLegs .row .v')].map(v => {
        const st = v.querySelector('.legstat');
        return (st ? st.textContent : v.textContent).replace(/\\s+/g, ' ').trim();
    })""")


def plan_state(page):
    return page.evaluate(r"""() => {
        const L = document.querySelector('html').lang || 'ko';
        for (let i = 0; i < localStorage.length; i++) {
            const k = localStorage.key(i);
            if (/\.planDays$/.test(k)) { try { return JSON.parse(localStorage.getItem(k)); } catch (e) {} }
        }
        return [];
    }""")


def plan_order(page):
    return [i for d in plan_state(page) for i in d]


def run_page(browser, base, lang, path, size):
    tag = f"{lang}/{path.split('/')[2]}{'' if size[0] > 900 else '/390'}"
    t = TXT[lang]
    ctx = browser.new_context(viewport={"width": size[0], "height": size[1]}, locale="ko-KR" if lang == "ko" else "en-US")
    serve_routes(ctx)
    page = ctx.new_page()
    errs = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)

    # ① 티켓 탭에서 네 곳 담기 — 목록은 카테고리별로 접혀 있으니 모두 펼친 뒤 고른다
    page.goto(base + path + ("&" if "?" in path else "?") + "t=4&v=2", wait_until="load")
    page.wait_for_selector("#spotList details.spot-group", timeout=25000)
    page.wait_for_timeout(500)
    page.click("#grpBtns [data-grp=open]")
    page.wait_for_timeout(300)
    page.wait_for_selector("#spotList [data-sel]", timeout=25000)
    all_rows = tickets(page)
    check(len(all_rows) > 30, f"[{tag}] 티켓 목록 {len(all_rows)}곳")
    picks = [0, 6, 14, 23]
    ids = [all_rows[i]["id"] for i in picks]
    for i in picks:
        page.locator("#spotList article.spot").nth(i).locator("[data-sel]").click()
        page.wait_for_timeout(250)
    got = [r for r in tickets(page) if r["on"]]
    check(sorted(r["id"] for r in got) == sorted(ids), f"[{tag}] 담은 곳 {[r['id'] for r in got]} / 기대 {ids}")
    check(t["on"] in got[0]["label"] if got else False, f"[{tag}] 담은 카드 버튼 글자 {got[0]['label'] if got else ''!r}")
    bar = page.inner_text("#selBar")
    check("4" in bar, f"[{tag}] 고른 곳 바 {bar[:60]!r}")

    # ② 지도: 핀·지도 밖에서 고르기·번호
    page.goto(base + path + ("&" if "?" in path else "?") + "t=6&v=2", wait_until="load")
    page.wait_for_selector("#mpChips [data-pin-chip]", timeout=25000)
    page.wait_for_timeout(1200)
    ch = chips(page)
    check([c["id"] for c in ch] == ids, f"[{tag}] 지도 밖에서 고르기 선택 {[c['id'] for c in ch]} / 기대 {ids}")
    check([c["ord"] for c in ch] == ["1", "2", "3", "4"], f"[{tag}] 고르기 번호 {[c['ord'] for c in ch]}")
    pins = page.evaluate("""() => [...document.querySelectorAll('#mpStage .pin')].map(p => p.textContent.trim()).filter(Boolean).sort()""")
    check(pins == ["1", "2", "3", "4"], f"[{tag}] 지도 핀 번호 {pins}")
    check(len(legs(page)) >= 3, f"[{tag}] 구간별 이동 {len(legs(page))}줄")

    # ③ 플래너: 순서·출발·이동수단
    page.goto(base + path + ("&" if "?" in path else "?") + "t=5&v=2", wait_until="load")
    page.wait_for_selector("#planOut .planitem .pctl", timeout=25000)
    page.wait_for_timeout(600)
    r0 = rows(page)
    check(len(r0) == 4, f"[{tag}] 플래너 항목 {len(r0)}")
    check(not r0[0]["up"] and not r0[-1]["down"] and r0[0]["start"],
          f"[{tag}] 첫 항목 ▲막힘·출발 배지 {r0[0]}")

    # ② ▲ ▼ — 첫 항목을 아래로
    before = plan_order(page)
    page.locator("#planOut .planitem .pctl [data-plan-down]").first.click()
    page.wait_for_timeout(500)
    after = plan_order(page)
    check(after[:2] == [before[1], before[0]], f"[{tag}] ▼ 뒤 순서 {after[:3]} / 이전 {before[:3]}")
    check([r["start"] for r in rows(page)][0] is True, f"[{tag}] ▼ 뒤에도 출발 배지는 1번 {rows(page)[0]}")
    ch = chips(page)

    # ③ 🚩 — 마지막 항목을 출발(1번)으로
    btn = page.locator("#planOut .planitem .pctl [data-plan-start]").last
    target = btn.get_attribute("data-plan-start")
    btn.click()
    page.wait_for_timeout(600)
    r1 = rows(page)
    check(r1[0]["start"], f"[{tag}] 출발 배지가 첫 항목에 {r1[0]}")
    flat = plan_order(page)
    check(bool(flat) and flat[0] == target, f"[{tag}] 1번 {flat[:3]} / 기대 {target}")

    # ④ 추천 동선 → 되돌리기
    keep = [r["name"] for r in rows(page)]
    page.click("#planRec")
    page.wait_for_timeout(700)
    msg = page.inner_text("#planMsg")
    check(t["rec"].lower() in msg.lower() or "이동" in msg or "move" in msg.lower(), f"[{tag}] 정리 안내 {msg[:70]!r}")
    check(len(rows(page)) == 4, f"[{tag}] 정리 뒤 항목 {len(rows(page))}")
    check(rows(page)[0]["start"], f"[{tag}] 정리해도 출발이 1번 {rows(page)[0]}")
    check(page.locator("#planUndo").count() == 1, f"[{tag}] 되돌리기 버튼")
    page.click("#planUndo")
    page.wait_for_timeout(600)
    check([r["name"] for r in rows(page)] == keep, f"[{tag}] 되돌리기 뒤 순서")
    check(len(plan_order(page)) == 4, f"[{tag}] 되돌린 뒤 담은 곳 {len(plan_order(page))}")

    # ⑤ 이동수단 — 플래너에서 바꾸면 지도 버튼·이동 시간이 따라온다
    page.goto(base + path + ("&" if "?" in path else "?") + "t=6&v=2", wait_until="load")
    page.wait_for_selector("#mpLegs .row", timeout=25000)
    page.wait_for_timeout(1200)
    leg_before = legs(page)
    page.goto(base + path + ("&" if "?" in path else "?") + "t=5&v=2", wait_until="load")
    page.wait_for_selector("#planEdit [data-trans]", timeout=25000)
    page.click('#planEdit [data-trans="walk"]')
    page.wait_for_timeout(600)
    check(page.get_attribute('#planEdit [data-trans="walk"]', "aria-pressed") == "true", f"[{tag}] 플래너 도보 눌림")
    page.goto(base + path + ("&" if "?" in path else "?") + "t=6&v=2", wait_until="load")
    page.wait_for_timeout(1200)
    check(page.get_attribute('#mvRouteTop [data-trans="walk"]', "aria-pressed") == "true",
          f"[{tag}] 지도 쪽 도보 버튼도 눌림")
    leg_walk = legs(page)
    check(leg_before != leg_walk, f"[{tag}] 도보로 바꿔도 이동 시간이 같다 {leg_before[:2]}")

    # ⑥ 한 구간만 차로
    sel = page.locator("#mpLegs select[data-legfrom]").first
    if sel.count():
        sel.select_option("drive")
        page.wait_for_timeout(700)
        leg_drive = legs(page)
        check(leg_drive[0] != leg_walk[0] or len(leg_drive) == 1,
              f"[{tag}] 한 구간만 바꿨는데 그 구간이 그대로 {leg_drive[:2]}")
        check(page.input_value("#mpLegs select[data-legfrom]") == "drive", f"[{tag}] 구간 선택 유지")
        for i in range(1, min(len(leg_drive), len(leg_walk))):
            check(leg_drive[i] == leg_walk[i], f"[{tag}] 다른 구간까지 바뀌었다 {leg_drive[i]} / {leg_walk[i]}")

    # ⑦ 동선 비우기 — 티켓·플래너·지도가 함께 빈다
    page.click("#mpReset")
    page.wait_for_timeout(700)
    check(len(legs(page)) == 0, f"[{tag}] 비운 뒤 구간 {legs(page)[:2]}")
    check(len(chips(page)) == 0, f"[{tag}] 비운 뒤 고르기 선택")
    page.goto(base + path + ("&" if "?" in path else "?") + "t=4&v=2", wait_until="load")
    page.wait_for_selector("#spotList details.spot-group", state="attached", timeout=25000)
    page.wait_for_timeout(500)
    left = [r for r in tickets(page) if r["on"]]
    check(not left, f"[{tag}] 비운 뒤 티켓에 남은 선택 {[r['id'] for r in left]}")
    check("0" in page.inner_text("#selBar"), f"[{tag}] 비운 뒤 고른 곳 바 {page.inner_text('#selBar')[:40]!r}")
    page.goto(base + path + ("&" if "?" in path else "?") + "t=5&v=2", wait_until="load")
    page.wait_for_timeout(900)
    check(rows(page) == [], f"[{tag}] 비운 뒤 플래너 {[r['name'] for r in rows(page)]}")
    check(t["empty"] in page.inner_text("#planOut"), f"[{tag}] 비운 뒤 안내 문구")

    # ⑧ 새로 고쳐도 그대로
    page.reload(wait_until="load")
    page.wait_for_timeout(900)
    check(rows(page) == [], f"[{tag}] 새로 고친 뒤 플래너")
    ov = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
    check(ov <= 0, f"[{tag}] 가로 넘침 {ov}px")
    check(not errs, f"[{tag}] 콘솔 에러 {errs[:3]}")
    ctx.close()


def main() -> int:
    socketserver.TCPServer.allow_reuse_address = True
    srv = socketserver.ThreadingTCPServer(
        ("127.0.0.1", PORT), functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT)))
    srv.RequestHandlerClass.log_message = lambda *a, **k: None
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{PORT}"
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            for lang, path, size in PAGES:
                run_page(browser, base, lang, path, size)
            browser.close()
    finally:
        srv.shutdown()
    if fails:
        print(f"\n!! {len(fails)} / {checks} 실패")
        for f in fails[:20]:
            print("  -", f)
        return 1
    print(f"\n==== 동선 편집·동기화 점검 통과 — {checks}개 확인 ====")
    return 0


if __name__ == "__main__":
    sys.exit(main())
