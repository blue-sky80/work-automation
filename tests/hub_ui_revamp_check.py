#!/usr/bin/env python3
"""필드노트 허브 UI 대개편 점검 — 2026-12-13 요청 7건을 화면에서 확인한다.

동만 님이 짚은 것
  ① 메뉴 순서: 경비·환율 / 체크리스트 / 가이드·FAQ / 티켓·체험 / 코스 플래너 / 동선 지도
  ② 티켓: 카테고리·지역·등급·별점 목록은 그룹 이름을 눌러야 펼쳐지고, 이름순 보기가 있고,
     장소 이름을 눌러도 상세가 열리며, ‘동선에 담기’ 옆에 클룩 예약 링크가 있다
  ③ 상세: 장소 위치 미니 지도가 있고, ‘클룩에서 찾기’가 하단 닫기 왼쪽에 있다
  ④ 지하철 역은 실제 마우스 클릭으로도 역 주변 지도가 열린다 (데스크톱·390px·미니앱)
  ⑤ 체크리스트 eSIM 항목에 구매 사이트 링크가 있다
  ⑥ 의견·제보와 장소 검색이 통역기와 같은 플로팅 묶음에 있어 어느 탭에서든 열린다
  ⑦ 대가성 문구의 주어가 분명하다 (운영자가 수수료를 받고, 구매자는 추가 부담 없음)

    python3 tests/hub_ui_revamp_check.py
"""
from __future__ import annotations

import functools
import http.server
import json
import os
import re
import socketserver
import sys
import threading
from pathlib import Path

os.environ["LD_LIBRARY_PATH"] = (
    "/workspace/.cache/chromium-sysroot/usr/lib/x86_64-linux-gnu:"
    "/workspace/.libs/usr/lib/x86_64-linux-gnu:" + os.environ.get("LD_LIBRARY_PATH", ""))
from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT.parent
PORT = 8879
MINI_PORT = 8880
SHOTS = Path("/workspace/handoffs/🛠️-필드노트-허브-미니앱-ui-대개편-및-버그-수정/shots")

PAGES = [
    ("ko", "cn", "/apps/china/xian-shanghai/"),
    ("ko", "jp", "/apps/japan/kagoshima/"),
    ("en", "cn", "/en/apps/china/xian-shanghai/"),
    ("en", "jp", "/en/apps/japan/kagoshima/"),
]
TABS = {
    "ko": ["경비·환율", "체크리스트", "가이드·FAQ", "티켓·체험", "코스 플래너", "동선 지도"],
    "en": ["Money", "Checklist", "Guides & FAQ", "Tickets", "Courses", "Route map"],
}
AFF_NOTE = {
    "ko": "이 링크를 통해 예약하시면 운영자에게 소정의 제휴 수수료가 지급됩니다.",
    "en": "If you book through this link, the operator receives a small affiliate commission.",
}
KLOOK_FIND = {"ko": "클룩에서 찾기", "en": "Find on Klook"}
BOOK = {"ko": "클룩 예약", "en": "Book on Klook"}
ESIM = {"ko": "https://www.airalo.com/ko", "en": "https://www.airalo.com/"}
CJK = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff]")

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


PROBE = """() => {
  const q = s => document.querySelector(s), qa = s => [...document.querySelectorAll(s)];
  const tab = t => (q(t) || {}).textContent || '';
  return {
    tabs: qa('.tab').map(t => t.textContent.replace(/\\s+/g, ' ').trim()),
    panels: [1,2,3,4,5,6].map(n => qa('#panel-' + n).length),
    heads: qa('#viewChips .bhead').map(b => ({v: b.dataset.view, exp: b.getAttribute('aria-expanded')})),
    lists: qa('.blist').map(l => ({k: l.dataset.list, hidden: l.hidden})),
    hint: !!q('.browse-hint'),
    catChips: qa('.blist[data-list=cat] .chip').length,
    spots: qa('#spotList .spot').length,
    dock: !!q('#fabDock'), fabb: qa('#fabDock .fab').length,
    searchHidden: q('#qPanel') ? q('#qPanel').hidden : null,
    overflow: document.documentElement.scrollWidth - innerWidth
  };
}"""


def open_page(b, base, path):
    ctx = b.new_context(viewport={"width": 390, "height": 844})
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    page.goto(base + path, wait_until="load")
    page.wait_for_timeout(800)
    return ctx, page, errs


def run_ui(b, base, lang, country, path):
    tag = f"{lang}/{country}"
    ctx, page, errs = open_page(b, base, path)

    d = page.evaluate(PROBE)
    want = TABS[lang]
    got = [re.sub(r"^\d\d", "", t) for t in d["tabs"]]
    check(got == want, f"[{tag}] 메뉴 순서 {got} != {want}")
    check(all(d["panels"]), f"[{tag}] 6개 패널 {d['panels']}")
    check(d["heads"] and [h["v"] for h in d["heads"]] == ["cat", "area", "grade", "rate", "name"],
          f"[{tag}] 보기 버튼 {d['heads']}")
    check(d["lists"] and len(d["lists"]) == 4 and all(l["hidden"] for l in d["lists"]),
          f"[{tag}] 그룹 목록이 처음부터 펼쳐져 있다 {d['lists']}")
    check(all(h["exp"] != "true" for h in d["heads"]), f"[{tag}] 접힌 그룹의 aria-expanded")
    check(d["dock"] and d["fabb"] == 3, f"[{tag}] 플로팅 묶음 {d['dock']}/{d['fabb']}")
    check(d["searchHidden"] is True, f"[{tag}] 장소 검색이 처음부터 열려 있다")
    check(d["overflow"] == 0, f"[{tag}] 390px 가로 넘침 {d['overflow']}")

    # ② 티켓 탭: 그룹을 눌러야 펼쳐진다
    page.click("#tab-4")
    page.wait_for_timeout(300)
    check(page.evaluate("() => document.querySelector('#panel-4').classList.contains('on')"),
          f"[{tag}] 04 티켓 탭이 안 열린다")
    page.click('[data-view="cat"]')
    page.wait_for_timeout(200)
    st = page.evaluate("""() => ({
        exp: document.querySelector('[data-view=cat]').getAttribute('aria-expanded'),
        open: [...document.querySelectorAll('.blist')].filter(l => !l.hidden).map(l => l.dataset.list),
        chips: document.querySelectorAll('.blist[data-list=cat] .chip').length })""")
    check(st["exp"] == "true" and st["open"] == ["cat"], f"[{tag}] 카테고리 펼침 {st}")
    check(st["chips"] >= 3, f"[{tag}] 카테고리 칩 {st['chips']}")
    # 다른 그룹을 누르면 그쪽만 열린다
    page.click('[data-view="area"]')
    page.wait_for_timeout(200)
    st2 = page.evaluate("() => [...document.querySelectorAll('.blist')].filter(l => !l.hidden).map(l => l.dataset.list)")
    check(st2 == ["area"], f"[{tag}] 그룹 하나만 펼쳐지지 않는다 {st2}")
    page.click('[data-view="area"]')          # 한 번 더 누르면 접힌다
    page.wait_for_timeout(200)
    st3 = page.evaluate("() => [...document.querySelectorAll('.blist')].filter(l => !l.hidden).length")
    check(st3 == 0, f"[{tag}] 그룹을 다시 눌러도 접히지 않는다 {st3}")

    # 카테고리 하나를 골라 그 카테고리만 남는지
    page.click('[data-view="cat"]')
    page.wait_for_timeout(200)
    page.locator(".blist[data-list=cat] .chip").nth(1).click()
    page.wait_for_timeout(300)
    cat = page.evaluate("""() => {
        const c = document.querySelector('.blist[data-list=cat] .chip.on');
        const want = c ? c.textContent.trim().replace(/\\s+/g, ' ') : '';
        const names = [...document.querySelectorAll('#spotList .spot')].map(s => s.querySelector('.badge:nth-of-type(2)') ? '' : '');
        return {want: want, n: document.querySelectorAll('#spotList .spot').length,
                cats: [...new Set([...document.querySelectorAll('#spotList .spot-meta .badge')].map(b => b.textContent.trim()))]};
    }""")
    check(cat["n"] > 0 and cat["n"] < d["spots"], f"[{tag}] 카테고리 필터 {cat}")
    page.locator(".blist[data-list=cat] .chip").first.click()
    page.wait_for_timeout(250)
    check(page.locator("#spotList .spot").count() == d["spots"], f"[{tag}] 카테고리 전체로 되돌리기")

    # ② 이름순 — 실제로 정렬되는지 (페이지의 collation 으로)
    page.click('[data-view="name"]')
    page.wait_for_timeout(300)
    ok_sort = page.evaluate("""() => {
        const names = [...document.querySelectorAll('#spotList .spot .spot-name')].map(b => b.textContent.trim());
        const loc = document.documentElement.lang === 'en' ? 'en-US' : 'ko-KR';
        for (let i = 1; i < names.length; i++) {
          if (names[i-1].localeCompare(names[i], loc, {numeric:true, sensitivity:'base'}) > 0) return names[i-1] + ' > ' + names[i];
        }
        return '';
    }""")
    check(ok_sort == "", f"[{tag}] 이름순 정렬이 아니다: {ok_sort}")

    # ② 장소 이름 클릭 → 상세
    page.locator("#spotList .spot .spot-name").first.click()
    page.wait_for_timeout(400)
    dlg = page.evaluate("""() => {
        const d = document.getElementById('placeDlg');
        const map = d.querySelector('#placeDlgBody .placemap');
        const img = map ? map.querySelector('img') : null;
        const body = d.querySelector('#placeDlgBody a[href*="klook.com"]');
        const foot = [...d.querySelectorAll('#placeDlgFoot a[href*="klook.com"]')];
        const footKids = [...d.querySelectorAll('#placeDlgFoot a, #placeDlgFoot button')].map(e => e.textContent.trim());
        return {nameOpen: d.open, title: (d.querySelector('h3')||{}).innerText || '',
                map: !!map, imgLoaded: img ? img.naturalWidth > 0 : false,
                klookInBody: !!body, footKlook: foot.length,
                href: foot[0] ? foot[0].href : '',
                footKids: footKids,
                note: d.querySelector('#placeDlgBody .aff-note') ? d.querySelector('#placeDlgBody .aff-note').textContent : ''};
    }""")
    check(dlg["nameOpen"] and dlg["title"], f"[{tag}] 장소 이름을 눌러도 상세가 안 열린다 {dlg}")
    check(dlg["map"] and dlg["imgLoaded"], f"[{tag}] 상세 미니 지도 {dlg}")
    check(dlg["footKlook"] == 1 and not dlg["klookInBody"], f"[{tag}] 클룩 버튼 위치 {dlg}")
    check(bool(dlg["href"]) and "aid=147698" in dlg["href"], f"[{tag}] 클룩 링크 aid {dlg['href']}")
    check(len(dlg["footKids"]) >= 2 and KLOOK_FIND[lang] in dlg["footKids"][-2] and
          dlg["footKids"][-1] in ("닫기", "Close"),
          f"[{tag}] 클룩 버튼이 닫기 왼쪽이 아니다 {dlg['footKids']}")
    q = page.evaluate("() => decodeURIComponent(new URL(document.querySelector('#placeDlgFoot a[href*=\"klook.com\"]').href).searchParams.get('query'))")
    if lang == "ko":
        check(not CJK.search(q), f"[{tag}] 한국어 클룩 검색어에 한자·가나 {q!r}")
    check(AFF_NOTE[lang] in (dlg["note"] or ""), f"[{tag}] 상세 대가성 문구 {dlg['note']!r}")
    page.evaluate("() => document.getElementById('placeDlg').close()")
    page.wait_for_timeout(200)

    # ② 카드의 클룩 예약 링크 — 동선에 담기 바로 옆
    card = page.evaluate("""() => {
        const s = document.querySelector('#spotList .spot');
        const kids = [...s.querySelector('.spot-act').children].map(e => e.textContent.trim());
        const a = s.querySelector('.spot-act a[href*="klook.com"]');
        return {kids: kids, href: a ? a.href : '', ad: a ? a.textContent.includes('AD') : false};
    }""")
    check(card["kids"] and BOOK[lang] in card["kids"][1], f"[{tag}] 카드 예약 버튼 위치 {card['kids']}")
    check(bool(card["href"]) and "aid=147698" in card["href"] and card["ad"], f"[{tag}] 카드 클룩 링크 {card}")

    # ⑥ 플로팅 장소 검색 — 어느 탭에서든
    page.click("#tab-3")            # 가이드 탭에서도 열린다
    page.wait_for_timeout(250)
    page.click("#fabSearch")
    page.wait_for_timeout(200)
    check(page.evaluate("() => !document.querySelector('#qPanel').hidden"), f"[{tag}] 장소 검색이 안 열린다")
    term = "museum" if lang == "en" else ("박물관" if country == "cn" else "전망")
    page.fill("#search", term)
    page.wait_for_timeout(400)
    sr = page.evaluate("() => ({rows: document.querySelectorAll('#qResults .qrow').length, go: document.querySelector('#qGo').textContent,\n                               guideOn: document.querySelector('#panel-3').classList.contains('on')})")
    check(sr["rows"] > 0 and sr["guideOn"], f"[{tag}] 플로팅 검색 결과 {sr}")
    page.click("#qResults .qrow")
    page.wait_for_timeout(400)
    check(page.evaluate("() => document.getElementById('placeDlg').open"), f"[{tag}] 검색 결과를 눌러도 상세가 안 열린다")
    page.evaluate("() => document.getElementById('placeDlg').close()")
    page.click("#searchClear")
    page.wait_for_timeout(200)
    check(page.locator("#spotList .spot").count() == d["spots"], f"[{tag}] 검색 지우기가 목록을 되돌리지 않는다")
    page.click("#qClose")
    page.wait_for_timeout(150)
    check(page.evaluate("() => document.querySelector('#qPanel').hidden"), f"[{tag}] 검색 닫기")

    # ⑥ 의견·제보도 플로팅 묶음에서, 어느 탭에서든
    page.click("#tab-2")
    page.wait_for_timeout(200)
    page.click("#bbFb")
    page.wait_for_timeout(250)
    check(page.evaluate("() => document.getElementById('fbDlg').open"), f"[{tag}] 플로팅 제보 버튼이 안 열린다")
    page.evaluate("() => document.getElementById('fbDlg').close()")

    # ⑤ 체크리스트 eSIM 링크
    esim = page.evaluate("""() => {
        const a = [...document.querySelectorAll('#ckList a.ck-link')].map(x => x.getAttribute('href'));
        const it = [...document.querySelectorAll('#ckList .ck')].find(l => /eSIM|이심/i.test(l.textContent));
        return {links: a, hasItem: !!it, itemText: it ? it.textContent.slice(0, 60) : ''};
    }""")
    check(esim["hasItem"] and ESIM[lang] in esim["links"], f"[{tag}] eSIM 구매 링크 {esim}")

    # ⑦ 대가성 문구 — 페이지 하단과 클룩 카드
    foot = page.evaluate("() => document.querySelector('.sitefoot').innerText.replace(/\\s+/g,' ')")
    check(AFF_NOTE[lang] in foot, f"[{tag}] 하단 대가성 문구")
    page.click("#tab-4")
    page.wait_for_timeout(250)
    cardnote = page.evaluate("() => (document.querySelector('#klookCard') || {}).innerText || ''")
    check(AFF_NOTE[lang] in cardnote.replace("\n", " "), f"[{tag}] 클룩 카드 대가성 문구")

    # ④ 지하철 역 — 실제 클릭
    page.click("#tab-6")
    page.wait_for_timeout(500)
    page.click('[data-mview="metro"]')
    page.wait_for_timeout(700)
    for _ in range(3):
        page.click("#mpIn")
        page.wait_for_timeout(250)
    spot = page.evaluate("""() => {
        const st = document.querySelector('#mpStage');
        const s = st.getBoundingClientRect();
        for (const c of document.querySelectorAll('#mpWorld circle.mst')) {
          c.scrollIntoView({block:'center'});
          const r = c.getBoundingClientRect();
          const x = r.x + r.width/2, y = r.y + r.height/2;
          if (!r.width) continue;
          const top = document.elementFromPoint(x, y);
          if (top && top.getAttribute('data-st') === c.getAttribute('data-st')) return {st: c.dataset.st, x: x, y: y};
        }
        return null;
    }""")
    if check(spot is not None, f"[{tag}] 누를 수 있는 역이 없다"):
        page.mouse.click(spot["x"], spot["y"])
        page.wait_for_timeout(600)
        check(page.evaluate("() => !!document.getElementById('mStopDlg').open"), f"[{tag}] 역을 눌러도 역 카드가 안 열린다")
        page.click("#msX")
        page.wait_for_timeout(200)

    if errs:
        fails.append(f"[{tag}] 콘솔 에러 {errs[:3]}")
    ctx.close()


def run_mini(b):
    ctx = b.new_context(viewport={"width": 390, "height": 844})
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.goto(f"http://127.0.0.1:{MINI_PORT}/mini-apps/xian-hub/index.html", wait_until="load")
    page.wait_for_timeout(900)
    d = page.evaluate(PROBE)
    check([re.sub(r"^\d\d", "", t) for t in d["tabs"]] == TABS["ko"], f"[mini] 메뉴 순서 {d['tabs']}")
    check(all(l["hidden"] for l in d["lists"]), f"[mini] 그룹 접힘 {d['lists']}")
    page.click("#tab-4")
    page.wait_for_timeout(300)
    page.click('[data-view="cat"]')
    page.wait_for_timeout(250)
    check(page.evaluate("() => !document.querySelector('.blist[data-list=cat]').hidden"), "[mini] 카테고리 펼침")
    page.click('[data-view="name"]')
    page.wait_for_timeout(300)
    ok = page.evaluate("""() => {
        const n = [...document.querySelectorAll('#spotList .spot-name')].map(b => b.textContent.trim());
        for (let i = 1; i < n.length; i++) if (n[i-1].localeCompare(n[i], 'ko-KR', {numeric:true}) > 0) return n[i-1] + ' > ' + n[i];
        return '';
    }""")
    check(ok == "", f"[mini] 이름순 {ok}")
    page.locator("#spotList .spot-name").first.click()
    page.wait_for_timeout(400)
    m = page.evaluate("""() => { const d = document.getElementById('placeDlg');
        const map = d.querySelector('.placemap'); const img = map ? map.querySelector('img') : null;
        return {open: d.open, map: !!map, loaded: img ? img.naturalWidth > 0 : false,
                klook: [...d.querySelectorAll('#placeDlgFoot a[href*="klook.com"]')].length}; }""")
    check(m["open"] and m["map"] and m["loaded"], f"[mini] 상세 미니 지도 {m}")
    check(m["klook"] == 1, f"[mini] 클룩 버튼 {m}")
    page.evaluate("() => document.getElementById('placeDlg').close()")
    page.click("#tab-6")
    page.wait_for_timeout(400)
    page.click('[data-mview="metro"]')
    page.wait_for_timeout(700)
    for _ in range(3):
        page.click("#mpIn")
        page.wait_for_timeout(250)
    spot = page.evaluate("""() => {
        for (const c of document.querySelectorAll('#mpWorld circle.mst')) {
          c.scrollIntoView({block:'center'});
          const r = c.getBoundingClientRect();
          if (!r.width) continue;
          const x = r.x + r.width/2, y = r.y + r.height/2;
          const top = document.elementFromPoint(x, y);
          if (top && top.getAttribute('data-st') === c.getAttribute('data-st')) return {x: x, y: y};
        }
        return null;
    }""")
    if check(spot is not None, "[mini] 누를 수 있는 역이 없다"):
        page.mouse.click(spot["x"], spot["y"])
        page.wait_for_timeout(600)
        check(page.evaluate("() => !!document.getElementById('mStopDlg').open"), "[mini] 역 클릭이 안 열린다")
        check(page.evaluate("() => !document.getElementById('msMap').classList.contains('ms-live')"),
              "[mini] 미니앱인데 실지도로 표시된다")
    if errs:
        fails.append(f"[mini] 콘솔 에러 {errs[:3]}")
    ctx.close()


def main() -> int:
    socketserver.TCPServer.allow_reuse_address = True
    serve = socketserver.ThreadingTCPServer(("127.0.0.1", PORT), functools.partial(Quiet, directory=str(ROOT)))
    mini = socketserver.ThreadingTCPServer(("127.0.0.1", MINI_PORT), functools.partial(Quiet, directory=str(WORK)))
    threading.Thread(target=serve.serve_forever, daemon=True).start()
    threading.Thread(target=mini.serve_forever, daemon=True).start()
    SHOTS.mkdir(parents=True, exist_ok=True)
    base = f"http://127.0.0.1:{PORT}"
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            for lang, country, path in PAGES:
                run_ui(b, base, lang, country, path)
            run_mini(b)
            # 스크린샷: 390px·1280px
            for width in (390, 1280):
                ctx = b.new_context(viewport={"width": width, "height": 900})
                page = ctx.new_page()
                page.goto(base + "/apps/china/xian-shanghai/?t=4&v=2", wait_until="load")
                page.wait_for_timeout(800)
                page.click('[data-view="cat"]')
                page.wait_for_timeout(300)
                page.screenshot(path=str(SHOTS / f"tickets-{width}.png"), full_page=(width == 390))
                page.click("[data-view=name]")
                page.wait_for_timeout(250)
                page.locator("#spotList .spot-name").first.click()
                page.wait_for_timeout(500)
                page.screenshot(path=str(SHOTS / f"place-{width}.png"))
                page.evaluate("() => document.getElementById('placeDlg').close()")
                page.goto(base + "/apps/china/xian-shanghai/?t=6&v=2", wait_until="load")
                page.wait_for_timeout(900)
                page.click('[data-mview="metro"]')
                page.wait_for_timeout(700)
                for _ in range(2):
                    page.click("#mpIn")
                    page.wait_for_timeout(250)
                page.screenshot(path=str(SHOTS / f"metro-{width}.png"), full_page=(width == 390))
                ctx.close()
            b.close()
    finally:
        serve.shutdown()
        serve.server_close()
        mini.shutdown()
        mini.server_close()

    if fails:
        print(f"FAIL — {len(fails)} / {checks}")
        for f in fails:
            print(" -", f)
        return 1
    print(f"==== 허브 UI 대개편 점검 통과 — {checks}개 확인 ====")
    return 0


if __name__ == "__main__":
    sys.exit(main())
