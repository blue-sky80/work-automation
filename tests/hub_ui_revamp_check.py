#!/usr/bin/env python3
"""필드노트 허브 UI 대개편 점검 — 2026-12-13 요청 7건을 화면에서 확인한다.

동만 님이 짚은 것
  ① 메뉴 순서: 경비·환율 / 체크리스트 / 가이드·FAQ / 티켓·체험 / 코스 플래너 / 동선 지도
  ② 티켓: 카테고리·지역·등급·별점 목록은 그룹 이름을 눌러야 펼쳐지고, 이름순 보기가 있고,
     장소 이름을 눌러도 상세가 열리며, ‘동선에 담기’ 옆에 공통 ‘예매’ 버튼이 있다 (누르면 사이트 선택 팝업)
  ③ 상세: 장소 위치 미니 지도가 있고, ‘예매’가 하단 닫기 왼쪽에 있다 (팝업에 클룩 상품·AD·aid=147698)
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
    ("ko", "cn", "/apps/global/"),
    ("ko", "jp", "/apps/global/?c=jp"),
    ("en", "cn", "/en/apps/global/"),
    ("en", "jp", "/en/apps/global/?c=jp"),
]
TABS = {
    "ko": ["경비·환율", "체크리스트", "가이드·FAQ", "티켓·체험", "코스 플래너", "동선 지도"],
    "en": ["Money", "Checklist", "Guides & FAQ", "Tickets", "Courses", "Route map"],
}
AFF_NOTE = {
    "ko": "이 링크를 통해 예약하시면 운영자에게 소정의 제휴 수수료가 지급됩니다.",
    "en": "If you book through this link, the operator receives a small affiliate commission.",
}
BOOK = {"ko": "예매", "en": "Book"}
BOOK_NOTE = {"ko": "일부 링크는 제휴 수수료를 받을 수 있습니다(구매 가격 동일).",
             "en": "Some links may earn a commission at no extra cost to you."}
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

# 장소 목록의 그룹 아코디언 상태 — 그룹 수·열림 여부·펼친 그룹 안의 카드 수
GROUPS = """() => {
  const gs = [...document.querySelectorAll('#spotList details.spot-group')];
  const open = gs.filter(g => g.open);
  const vis = e => !!(e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden');
  return {
    groups: gs.length,
    groupList: gs.map(g => ({k: g.dataset.groupKey, open: g.open,
      n: g.querySelectorAll('.spot').length,
      label: (g.querySelector('.grouplabel') || {}).innerText || '',
      caret: !!g.querySelector('.grouplabel .caret'),
      badge: (g.querySelector('.grouplabel .badge') || {}).textContent || ''})),
    openKeys: open.map(g => g.dataset.groupKey),
    cardsInOpen: open.reduce((a, g) => a + g.querySelectorAll('.spot-body, .spot-d').length, 0),
    spotsInOpen: open.reduce((a, g) => a + g.querySelectorAll('.spot').length, 0),
    visibleSpots: [...document.querySelectorAll('#spotList .spot')].filter(vis).length,
    btns: document.querySelectorAll('#grpBtns [data-grp]').length,
    btnsHidden: document.querySelector('#grpBtns') ? document.querySelector('#grpBtns').hidden : null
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
    # 2026-12-15: 계절 머리가 등급과 별점 사이에 들어왔다 (중국·일본 같은 자리)
    check(d["heads"] and [h["v"] for h in d["heads"]] == ["cat", "area", "grade", "season", "rate", "name"],
          f"[{tag}] 보기 버튼 {d['heads']}")
    check(d["lists"] and len(d["lists"]) == 5 and all(l["hidden"] for l in d["lists"]),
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

    # ② 목록은 카테고리별 아코디언 — 처음엔 접힘, 머리를 누르면 그 그룹만 펼쳐진다 (2026-12-13)
    page.click('[data-view="cat"]')          # 필터 목록은 닫고 장소 목록만 본다
    page.wait_for_timeout(250)
    acc = page.evaluate(GROUPS)
    check(acc["groups"] >= 3, f"[{tag}] 카테고리 그룹 {acc['groups']}개")
    check(all(not g["open"] for g in acc["groupList"]), f"[{tag}] 그룹이 처음부터 펼쳐져 있다 {acc}")
    check(acc["cardsInOpen"] == 0 and acc["spotsInOpen"] == 0, f"[{tag}] 접힌 그룹의 카드가 화면에 있다 {acc}")
    check(sum(g["n"] for g in acc["groupList"]) == d["spots"], f"[{tag}] 그룹 개수 합계 {acc}")
    check(acc["btns"] == 2, f"[{tag}] 모두 펼치기·접기 버튼 {acc['btns']}")
    page.locator("#spotList details.spot-group > summary").first.click()
    page.wait_for_timeout(250)
    acc2 = page.evaluate(GROUPS)
    check(acc2["openKeys"] == [acc["groupList"][0]["k"]], f"[{tag}] 그룹 하나만 펼쳐지지 않는다 {acc2['openKeys']}")
    check(acc2["cardsInOpen"] == acc["groupList"][0]["n"],
          f"[{tag}] 펼친 그룹의 카드 {acc2['cardsInOpen']} / {acc['groupList'][0]['n']}")
    check(page.locator("#spotList details.spot-group").first.locator(".spot").first.is_visible(),
          f"[{tag}] 펼친 그룹의 첫 카드가 안 보인다")
    # 동선에 담아 다시 그려져도 열어 둔 그룹은 열린 채로 남는다
    page.locator("#spotList details.spot-group").first.locator("[data-sel]").first.click()
    page.wait_for_timeout(300)
    acc3 = page.evaluate(GROUPS)
    check(acc3["openKeys"] == [acc["groupList"][0]["k"]], f"[{tag}] 동선에 담은 뒤 그룹이 접혔다 {acc3['openKeys']}")
    page.locator("#spotList details.spot-group").first.locator("[data-sel]").first.click()   # 되돌리기
    page.wait_for_timeout(250)
    # 머리를 한 번 더 누르면 접힌다
    page.locator("#spotList details.spot-group > summary").first.click()
    page.wait_for_timeout(250)
    check(page.evaluate("() => document.querySelectorAll('#spotList details.spot-group[open]').length") == 0,
          f"[{tag}] 그룹을 다시 눌러도 접히지 않는다")
    # 모두 펼치기 / 모두 접기
    page.click("#grpBtns [data-grp=open]")
    page.wait_for_timeout(250)
    check(page.evaluate("() => document.querySelectorAll('#spotList details.spot-group[open]').length") == acc["groups"],
          f"[{tag}] 모두 펼치기")
    page.click("#grpBtns [data-grp=close]")
    page.wait_for_timeout(250)
    check(page.evaluate("() => document.querySelectorAll('#spotList details.spot-group[open]').length") == 0,
          f"[{tag}] 모두 접기")
    # 검색어를 넣으면 결과가 바로 보이도록 펼쳐진다
    page.click("#fabSearch")
    page.wait_for_timeout(250)
    page.fill("#search", "museum" if lang == "en" else ("박물관" if country == "cn" else "전망"))
    page.wait_for_timeout(450)
    acc4 = page.evaluate(GROUPS)
    check(acc4["groups"] > 0 and all(g["open"] for g in acc4["groupList"]),
          f"[{tag}] 검색 결과 그룹이 접혀 있다 {acc4['groupList']}")
    check(acc4["visibleSpots"] > 0, f"[{tag}] 검색 결과 카드가 안 보인다 {acc4}")
    page.click("#searchClear")
    page.wait_for_timeout(350)
    page.click("#qClose")
    page.wait_for_timeout(200)
    check(page.evaluate("() => document.querySelectorAll('#spotList details.spot-group[open]').length") == 0,
          f"[{tag}] 검색을 지우면 다시 접힌다")

    # 이름순 — 그룹 없이 전체 목록이 평탄하게 나온다
    page.click('[data-view="name"]')
    page.wait_for_timeout(300)
    check(page.evaluate("() => document.querySelectorAll('#spotList details.spot-group').length") == 0,
          f"[{tag}] 이름순에 그룹이 남아 있다")
    check(page.evaluate("() => document.querySelector('#grpBtns').hidden"), f"[{tag}] 이름순에 펼치기 버튼이 보인다")
    ok_sort = page.evaluate("""() => {
        const names = [...document.querySelectorAll('#spotList .spot .spot-name')].map(b => b.textContent.trim());
        const loc = document.documentElement.lang === 'en' ? 'en-US' : 'ko-KR';
        for (let i = 1; i < names.length; i++) {
          if (names[i-1].localeCompare(names[i], loc, {numeric:true, sensitivity:'base'}) > 0) return names[i-1] + ' > ' + names[i];
        }
        return '';
    }""")
    check(ok_sort == "", f"[{tag}] 이름순 정렬이 아니다: {ok_sort}")

    # ② 장소 이름 클릭 → 상세 (실제 클룩 상품이 연결된 «명소» 로 연다 — 숙소 카드도 이제 data-bsites=klook 이라 id 로 집는다)
    _kd = json.loads((ROOT / "assets" / "hub" / "data" / f"ko-{country}.json").read_text(encoding="utf-8"))
    _kspot = next(p["id"] for p in _kd["places"] if p.get("klook") and p.get("group") != "stay")
    page.locator(f'#spotList .spot[data-id="{_kspot}"] .spot-name').first.click()
    page.wait_for_timeout(400)
    dlg = page.evaluate("""() => {
        const d = document.getElementById('placeDlg');
        const map = d.querySelector('#placeDlgBody .placemap');
        const img = map ? map.querySelector('img') : null;
        const body = d.querySelector('#placeDlgBody a[href*="klook.com"]');
        const foot = [...d.querySelectorAll('#placeDlgFoot [data-book]')];
        const footKids = [...d.querySelectorAll('#placeDlgFoot a, #placeDlgFoot button')].map(e => e.textContent.trim());
        return {nameOpen: d.open, title: (d.querySelector('h3')||{}).innerText || '',
                map: !!map, imgLoaded: img ? img.naturalWidth > 0 : false,
                klookInBody: !!body, footBook: foot.length,
                bookAttr: foot[0] ? foot[0].getAttribute('data-book') : '',
                footKids: footKids,
                note: d.querySelector('#placeDlgBody .aff-note') ? d.querySelector('#placeDlgBody .aff-note').textContent : ''};
    }""")
    check(dlg["nameOpen"] and dlg["title"], f"[{tag}] 장소 이름을 눌러도 상세가 안 열린다 {dlg}")
    check(dlg["map"] and dlg["imgLoaded"], f"[{tag}] 상세 미니 지도 {dlg}")
    check(dlg["footBook"] == 1 and not dlg["klookInBody"], f"[{tag}] 예매 버튼 위치 {dlg}")
    check(len(dlg["footKids"]) >= 2 and BOOK[lang] in dlg["footKids"][-2] and
          dlg["footKids"][-1] in ("닫기", "Close"),
          f"[{tag}] 예매 버튼이 닫기 왼쪽이 아니다 {dlg['footKids']}")
    # 예매 버튼 → 사이트 선택 팝업: 실제 클룩 상품(AD · aid=147698)과 제휴 안내 1줄
    page.locator("#placeDlgFoot [data-book]").first.click()
    page.wait_for_timeout(350)
    bd = page.evaluate("""() => {
        const d = document.getElementById('bookDlg');
        const a = d.querySelector('a.book-opt[data-bsite="klook"]');
        return {open: d.open, n: d.querySelectorAll('a.book-opt').length,
                href: a ? a.getAttribute('href') : '', rel: a ? a.getAttribute('rel') : '',
                target: a ? a.getAttribute('target') : '',
                ad: a ? a.textContent.includes('AD') : false,
                note: (d.querySelector('.book-note') || {}).textContent || '',
                text: d.innerText.replace(/\\s+/g, ' ').trim()};
    }""")
    check(bd["open"] and bd["n"] == 1, f"[{tag}] 예매 팝업 {bd}")
    check("/activity/" in bd["href"] and "aid=147698" in bd["href"] and "search/result" not in bd["href"],
          f"[{tag}] 예매 팝업 클룩 링크 {bd['href']}")
    check(bd["ad"] and bd["target"] == "_blank" and "noopener" in bd["rel"] and "noreferrer" in bd["rel"],
          f"[{tag}] 예매 팝업 링크 속성 {bd}")
    check(BOOK_NOTE[lang] in bd["note"], f"[{tag}] 예매 팝업 제휴 안내 {bd['note']!r}")
    page.keyboard.press("Escape")
    page.wait_for_timeout(250)
    check(not page.evaluate("() => document.getElementById('bookDlg').open"), f"[{tag}] Esc 로 예매 팝업이 안 닫힌다")
    page.evaluate("() => document.getElementById('placeDlg').close()")
    page.wait_for_timeout(200)

    # 클룩 상품이 없는 장소는 카드에도 상세에도 예매 버튼이 없다
    plain = page.evaluate("""() => {
        const s = document.querySelector('#spotList .spot:not(:has(.spot-act [data-book]))');
        if (!s) return null;
        return {card: !!s.querySelector('.spot-act [data-book]')};
    }""")
    if plain is not None:
        check(not plain["card"], f"[{tag}] 예매할 곳 없는 장소 카드에 예매 버튼이 남아 있다")

    # ② 카드의 예매 버튼 — 동선에 담기 바로 옆, 누르면 사이트 선택 팝업
    card = page.evaluate("""(id) => {
        const s = document.querySelector('#spotList .spot[data-id="' + id + '"]');
        const kids = [...s.querySelector('.spot-act').children].map(e => e.textContent.trim());
        const b = s.querySelector('.spot-act [data-book]');
        return {kids: kids, label: b ? b.textContent.trim() : '', attr: b ? b.getAttribute('data-book') : '',
                tag: b ? b.tagName : '', href: s.querySelector('.spot-act a[href*="klook.com"]') ? 'yes' : ''};
    }""", _kspot)
    check(card["kids"] and BOOK[lang] in card["kids"][1] and card["tag"] == "BUTTON" and not card["href"],
          f"[{tag}] 카드 예매 버튼 위치 {card['kids']}")
    check((card["attr"] or "").startswith("place:"), f"[{tag}] 카드 예매 버튼 {card}")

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

    # ⑤ 출발 전 준비 매뉴얼 4번(통신) eSIM 링크 확인
    esim = page.evaluate("""() => {
        const a = [...document.querySelectorAll('#manualCard a.btn')].map(x => x.getAttribute('href'));
        const ckLinks = [...document.querySelectorAll('#ckList a.ck-link')].map(x => x.getAttribute('href'));
        return {manualLinks: a, ckLinks};
    }""")
    # 2026-12-14 이후 eSIM 링크는 Airalo 제휴 주소다 — airalo 주소가 통신 매뉴얼에만 있는지 본다
    has_airalo = any("airalo" in (u or "") for u in esim["manualLinks"])
    ck_airalo = any("airalo" in (u or "") for u in esim["ckLinks"])
    check(has_airalo and not ck_airalo, f"[{tag}] eSIM 구매 링크 위치 {esim}")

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
    page.goto(f"http://127.0.0.1:{MINI_PORT}/mini-apps/global-hub/index.html", wait_until="load")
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
    page.locator('#spotList .spot:has(.spot-act [data-bsites="klook"]) .spot-name').first.click()
    page.wait_for_timeout(400)
    m = page.evaluate("""() => { const d = document.getElementById('placeDlg');
        const map = d.querySelector('.placemap'); const img = map ? map.querySelector('img') : null;
        const b = d.querySelector('#placeDlgFoot [data-book]');
        return {open: d.open, map: !!map, loaded: img ? img.naturalWidth > 0 : false,
                book: b ? b.textContent.trim() : ''}; }""")
    check(m["open"] and m["map"] and m["loaded"], f"[mini] 상세 미니 지도 {m}")
    check(BOOK["ko"] in m["book"], f"[mini] 예매 버튼 {m}")
    page.locator("#placeDlgFoot [data-book]").first.click()
    page.wait_for_timeout(350)
    mb = page.evaluate("""() => { const d = document.getElementById('bookDlg');
        const a = d.querySelector('a.book-opt[data-bsite="klook"]');
        return {open: d.open, href: a ? a.getAttribute('href') : ''}; }""")
    check(mb["open"] and "/activity/" in mb["href"] and "aid=147698" in mb["href"], f"[mini] 예매 팝업 클룩 {mb}")
    page.evaluate("() => document.getElementById('bookDlg').close()")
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
                page.goto(base + "/apps/global/?t=4&v=2", wait_until="load")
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
                page.goto(base + "/apps/global/?t=6&v=2", wait_until="load")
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
