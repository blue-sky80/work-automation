#!/usr/bin/env python3
"""일자별 숙소·공항 경로 점검 — 05 코스 플래너와 06 동선 지도.

동만 님 요청 (2026-12-15):
  "코스플레너에 일자별 숙소를 등록할수 있도록 해줘. 숙소가 없을경우에는 주소로 등록이
   가능하도록해줘. 첫날 경로는 공항에서 숙소 이동 후 시작 하거니 공항에서 출발선택가능,
   마지막 날은 숙소 경유 공항으로 가거나 바로 공항으로 가는 경로로 만들어줘"

확인하는 것
  ① 숙소 칸은 지내는 밤이 있는 날에만 — 1박 2일이면 첫날 하나뿐이고 마지막 날에는 없다
     (동만 님 정정 2026-12-15: "마지막 날에는 숙소 등록이 있으면 안되지")
  ② 숙소를 등록하면 첫날 경로가 '공항 → 숙소 → 첫 일정'이 되고 공항·숙소 구간이 생긴다
     '공항 → 첫 일정 (바로)'로 바꿔도 그날 마지막 일정 뒤에 '숙소 도착'이 남는다
  ③ 이름과 주소로 등록 — 주소는 Nominatim에서 좌표를 찾고, 못 찾아도 이름·주소는 저장된다
  ④ 허브 숙소에서 고르면 좌표 조회 없이 그 숙소 좌표를 쓴다
  ⑤ 마지막 날은 전날 숙소에서 출발하고, '숙소 → 공항'이면 체크아웃 뒤 공항으로 간다
  ⑥ 중간 날은 전날 숙소에서 출발해 그날 숙소로 돌아온다 (1박 3일)
  ⑦ 06 동선 지도: ✈·🏨 구간이 서고 지도에 ✈·🏨 핀이 서며, 담은 곳 번호는 그대로다
  ⑧ 06 일자별 보기: 전체·1일차·2일차 칩으로 그 날 동선만 보고, 05 플래너와 순서가 같다
  ⑨ 추천 코스가 출발일·귀국일·숙소에 맞춰 목록 맨 앞에 서고, 눌러도 날짜·숙소는 그대로다
  ⑩ 새로 고쳐도 남는다 · 390px 가로 넘침 0 · 콘솔 에러 0

    python3 tests/stay_route_check.py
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

ROOT = Path(__file__).resolve().parents[1]
PORT = 8899
PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c636000000002000001e221bc330000000049454e44ae426082"
)
GEO = {"lat": "34.2564", "lon": "108.9422", "display_name": "Jiaochang Road, Yanta, Xi'an"}

fails: list[str] = []
checks = 0
geo_hits = 0


def check(ok, msg):
    global checks
    checks += 1
    if not ok:
        fails.append(msg)
        print("  FAIL " + msg)


def serve(ctx, geocode="ok"):
    def handler(route):
        global geo_hits
        u = route.request.url
        if "leaflet.js" in u:
            route.fulfill(path="/workspace/.cache/leaflet-1.9.4/leaflet.js",
                          content_type="application/javascript",
                          headers={"access-control-allow-origin": "*"})
        elif "leaflet.css" in u:
            route.fulfill(path="/workspace/.cache/leaflet-1.9.4/leaflet.css", content_type="text/css",
                          headers={"access-control-allow-origin": "*"})
        elif "tile.openstreetmap.org" in u:
            route.abort()
        elif "nominatim.openstreetmap.org" in u:
            geo_hits += 1
            body = json.dumps([GEO], ensure_ascii=False) if geocode == "ok" else "[]"
            route.fulfill(body=body, content_type="application/json",
                          headers={"access-control-allow-origin": "*"})
        elif "googlesyndication" in u or "adsbygoogle" in u or "script.google.com" in u:
            route.fulfill(body="", content_type="application/javascript")
        else:
            route.continue_()
    ctx.route("**/*", handler)


def codes(page):
    """담은 곳 번호 — .pctl 이 있는 줄만 담은 곳이다."""
    return page.evaluate("""() => [...document.querySelectorAll('#planOut .planitem')]
        .filter(r => r.querySelector('.pctl'))
        .map(r => ({ no: r.querySelector('.no').textContent.trim(),
                     name: r.querySelector('.n b').textContent.trim(),
                     start: !!r.querySelector('.pstart') }))""")


def stays(page, di):
    return page.evaluate("""(di) => {
        const day = document.querySelectorAll('#planOut .day')[di];
        if (!day) return null;
        const bar = day.querySelector('.staybar');
        return { hasBar: !!bar, on: !!bar && bar.classList.contains('on'),
                 text: bar ? bar.innerText.replace(/\\s+/g, ' ').trim() : '',
                 rows: [...day.querySelectorAll('.planitem.vnode.stay')].map(r => r.innerText.replace(/\\s+/g, ' ').trim()),
                 legs: day.querySelectorAll('.legrow').length,
                 route: (sel) => null };
    }""", di)


def day_rows(page, di):
    """한 날의 줄 순서 — 담은 곳(stop)·🏨 숙소(stay)·그 밖(항공 줄, other)."""
    return page.evaluate("""(di) => {
        const d = document.querySelectorAll('#planOut .day')[di];
        if (!d) return [];
        return [...d.querySelectorAll('.planitem')].map(r => ({
            kind: r.querySelector('.pctl') ? 'stop' : (r.classList.contains('stay') ? 'stay' : 'other'),
            text: r.innerText.replace(/\\s+/g, ' ').trim() }));
    }""", di)


def route_value(page, kind):
    sel = page.locator(f"select[data-stayroute={kind}]")
    return sel.input_value() if sel.count() else None


def day_legs(page, di):
    """그 날의 구간 줄 수."""
    return page.evaluate("""(di) => {
        const d = document.querySelectorAll('#planOut .day')[di];
        return d ? d.querySelectorAll('.legrow').length : -1;
    }""", di)


def day_text(page, di):
    return page.evaluate("""(di) => {
        const d = document.querySelectorAll('#planOut .day')[di];
        return d ? d.innerText.replace(/\\s+/g, ' ').trim() : '';
    }""", di)


def map_info(page):
    return page.evaluate("""() => ({
        legs: [...document.querySelectorAll('#mpLegs .row')].map(r => ({
            n: r.querySelector('.n').textContent.replace(/\\s+/g, ' ').trim(),
            stat: (r.querySelector('.legstat') || {}).textContent || '',
            from: (r.querySelector('select.legsel') || {}).getAttribute ? r.querySelector('select.legsel').getAttribute('data-legfrom') : null,
            to: (r.querySelector('select.legsel') || {}).getAttribute ? r.querySelector('select.legsel').getAttribute('data-legto') : null })),
        vpins: [...document.querySelectorAll('#mpStage .vpin')].map(v => v.textContent.trim()),
        pins: [...document.querySelectorAll('#mpStage .pin')].map(p => p.textContent.trim()).filter(Boolean).sort(),
        poly: (() => { const p = [...document.querySelectorAll('#mpWorld polyline')].pop();
                       return p ? p.getAttribute('points').trim().split(/\\s+/).length : 0; })(),
    })""")


def mp_chains(page):
    """#mpLegs를 날짜 블록별 노드 체인으로 — [{'title':…, 'chain': ['✈','🏨','1',…]}]"""
    blocks = page.evaluate("""() => {
        const out = [];
        [...document.querySelectorAll('#mpLegs .legday, #mpLegs .row')].forEach(el => {
            if (el.classList.contains('legday')) out.push({ title: el.innerText.replace(/\\s+/g, ' ').trim(), rows: [] });
            else if (out.length) {
                const n = el.querySelector('.n');
                const t = [...(n ? n.childNodes : [])].filter(x => x.nodeType === 3)
                    .map(x => x.textContent).join('').replace(/\\s+/g, ' ').trim();
                out[out.length - 1].rows.push(t);
            }
        });
        return out;
    }""")
    res = []
    for b in blocks:
        chain = []
        for r in b["rows"]:
            a, _, c = r.partition("→")
            if not chain:
                chain.append(a.strip())
            chain.append(c.strip())
        res.append({"title": b["title"], "chain": chain, "rows": b["rows"]})
    return res


def planner_chain(page, di, ap_in=False, ap_out=False):
    """05 코스 플래너의 그 날 짜임을 06과 같은 노드 체인으로 (✈·🏨·1·2…)."""
    seq, n = [], 0
    for r in day_rows(page, di):
        if r["kind"] == "stay":
            seq.append("🏨")
        elif r["kind"] == "stop":
            n += 1
            seq.append(str(n))
    if ap_in:
        seq = ["✈"] + seq
    if ap_out:
        seq = seq + ["✈"]
    return seq


def add_places(page, base, path, picks):
    page.goto(base + path + ("&" if "?" in path else "?") + "t=4&v=2", wait_until="load")
    page.wait_for_selector("#spotList details.spot-group", timeout=25000)
    page.click("#grpBtns [data-grp=open]")
    page.wait_for_timeout(400)
    page.wait_for_selector("#spotList [data-sel]", timeout=25000)
    rows = page.locator("#spotList article.spot")
    for i in picks:
        rows.nth(i).locator("[data-sel]").click()
        page.wait_for_timeout(180)


def run_cn(browser, base):
    tag = "ko/cn/1280"
    ctx = browser.new_context(viewport={"width": 1280, "height": 1000}, locale="ko-KR")
    serve(ctx, "ok")
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("console", lambda m: errs.append(m.text) if (m.type == "error" and "ERR_FAILED" not in m.text) else None)

    add_places(page, base, "/apps/global/", [0, 6, 14, 23])
    page.goto(base + "/apps/global/?t=5&v=2", wait_until="load")
    page.wait_for_selector("#planOut .planitem .pctl", timeout=25000)
    page.wait_for_timeout(500)

    # ① 숙소 칸은 지내는 밤이 있는 날에만 — 1박 2일이면 첫날 하나, 마지막 날에는 없다
    check(page.locator(".staybar").count() == 1,
          f"[{tag}] 숙소 칸 {page.locator('.staybar').count()}개 / 1박 2일은 1개여야 한다")
    check(page.locator("[data-stay-edit='1']").count() == 0, f"[{tag}] 마지막 날에 숙소 등록 버튼이 있다")
    check(page.locator("select[data-stayroute=first]").count() == 1 and
          page.locator("select[data-stayroute=last]").count() == 1,
          f"[{tag}] 첫날·마지막 날 경로 선택 {page.locator('select[data-stayroute=first]').count()}"
          f"/{page.locator('select[data-stayroute=last]').count()}")
    check(route_value(page, "first") == "direct", f"[{tag}] 처음 첫날 경로 {route_value(page, 'first')!r}")
    check(page.evaluate("""() => { const o = document.querySelector('select[data-stayroute=first] option[value=stay]');
                                  return !!o && o.disabled; }"""), f"[{tag}] 숙소 없이 숙소 경유를 고를 수 있다")
    check(route_value(page, "last") == "direct" and page.evaluate("""() => {
            const o = document.querySelector('select[data-stayroute=last] option[value=stay]');
            return !!o && o.disabled; }"""), f"[{tag}] 숙소 없이 마지막 날 숙소 경유를 고를 수 있다")
    before = stays(page, 1)
    base_legs = page.locator("#planOut .legrow").count()
    base_d1, base_last = day_legs(page, 1), day_legs(page, 2)
    check(base_last == 0, f"[{tag}] 숙소 없이 마지막 날 구간 {base_last}줄")

    # ② 이름 + 주소로 숙소 등록 (주소 → 좌표)
    page.locator("[data-stay-edit='0']").first.click()
    page.wait_for_timeout(300)
    check(page.locator("[data-stayform='0']").count() == 1, f"[{tag}] 숙소 입력칸이 열리지 않는다")
    # 허브에 숙소가 한 곳도 없어도(중국) 조회칸과 근처 숙소 목록이 있어야 한다
    check(page.locator("#stayQ0").count() == 1, f"[{tag}] 숙소 조회 입력칸이 없다")
    cat = page.evaluate("() => (window.STAY_CATALOG && window.STAY_CATALOG.cn && window.STAY_CATALOG.cn.stays) || []")
    check(len(cat) >= 60, f"[{tag}] 숙소 목록(중국) {len(cat)}곳")
    check(len(set(s["city"] for s in cat)) == 4, f"[{tag}] 숙소 목록 도시 {sorted(set(s['city'] for s in cat))}")
    check(page.locator("#stayResults0 [data-stay-take]").count() >= 5,
          f"[{tag}] 열었을 때 가까운 숙소 {page.locator('#stayResults0 [data-stay-take]').count()}곳")
    page.fill("#stayName0", "시안 중심가 호텔")
    page.fill("#stayAddr0", "Jiaochang Road, Yanta, Xi'an")
    page.fill("#stayTel0", "+86 29 1234 5678")
    page.click("[data-stay-save='0']")
    page.wait_for_timeout(1500)
    saved = page.evaluate("""() => { const k = Object.keys(localStorage).find(k => /dayStays$/.test(k));
                                    return k ? JSON.parse(localStorage.getItem(k)) : null; }""")
    rec = (saved or {}).get("0") or {}
    check(rec.get("name") == "시안 중심가 호텔", f"[{tag}] 저장된 숙소 이름 {rec.get('name')!r}")
    check(abs((rec.get("lat") or 0) - 34.2564) < 0.01 and abs((rec.get("lon") or 0) - 108.9422) < 0.01,
          f"[{tag}] 주소 좌표 {rec.get('lat')}, {rec.get('lon')}")
    check(rec.get("tel") == "+86 29 1234 5678", f"[{tag}] 직접 등록한 숙소 전화번호 {rec.get('tel')!r}")
    check(geo_hits >= 1, f"[{tag}] 주소 조회 요청 {geo_hits}건")
    check(route_value(page, "first") == "stay", f"[{tag}] 숙소를 넣었는데 첫날 경로 {route_value(page, 'first')!r}")
    day1 = day_text(page, 1)
    check("🏨" in day1 and "시안 중심가 호텔" in day1, f"[{tag}] 첫날에 숙소가 안 보인다 {day1[:120]!r}")
    check("공항 → 숙소" in page.evaluate("""() => { const s = document.querySelector('select[data-stayroute=first]');
            return s.options[s.selectedIndex].textContent; }"""), f"[{tag}] 첫날 경로 글자")
    # 공항→첫 일정 한 구간이 공항→숙소·숙소→첫 일정 두 구간이 되고, 저녁에 마지막 일정→숙소가 더 붙는다
    check(day_legs(page, 1) == base_d1 + 2,
          f"[{tag}] 첫날 공항·숙소 구간 {day_legs(page, 1)}줄 / 이전 {base_d1}줄 (+2)")
    check(day_legs(page, 2) == 1,
          f"[{tag}] 마지막 날 전날 숙소→공항 구간 {day_legs(page, 2)}줄")
    check(page.locator("#planOut .legrow").count() == base_legs + 3,
          f"[{tag}] 전체 구간 {page.locator('#planOut .legrow').count()}줄 / 이전 {base_legs}줄 (+3)")
    c = codes(page)
    check([x["no"] for x in c] == ["1", "2", "3", "4"], f"[{tag}] 담은 곳 번호 {[x['no'] for x in c]}")
    check(c and c[0]["start"], f"[{tag}] 🚩 출발이 첫 담은 곳에 없다 {c[:1]}")
    st1 = stays(page, 1)
    check(st1["on"] and "체크인" in " ".join(st1["rows"]), f"[{tag}] 첫날 숙소 줄 {st1['rows']}")

    # ②' '공항 → 첫 일정 (바로)'로 바꿔도 첫날은 그날 숙소에서 끝난다
    page.select_option("select[data-stayroute=first]", "direct")
    page.wait_for_timeout(700)
    rows1 = day_rows(page, 1)
    check([r["kind"] for r in rows1] == ["stop"] * 4 + ["stay"],
          f"[{tag}] 첫날 '공항 → 첫 일정 (바로)'인데 숙소 도착 줄이 없다 {[r['kind'] for r in rows1]}")
    check("숙소 도착" in rows1[-1]["text"], f"[{tag}] 첫날 마지막 줄 {rows1[-1]['text']!r}")
    check(not any("체크인" in r["text"] for r in rows1),
          f"[{tag}] '바로'인데 첫날에 체크인 줄이 있다 {[r['text'] for r in rows1]}")
    check(day_legs(page, 1) == base_d1 + 1,
          f"[{tag}] '바로' 구간 {day_legs(page, 1)}줄 / 이전 {base_d1}줄 (+1)")
    check(route_value(page, "first") == "direct", f"[{tag}] '바로' 선택이 저장되지 않았다")
    page.select_option("select[data-stayroute=first]", "stay")
    page.wait_for_timeout(700)
    check(day_legs(page, 1) == base_d1 + 2, f"[{tag}] 숙소 경유로 되돌리기 {day_legs(page, 1)}줄")

    # ③ 새로 고쳐도 그대로
    page.reload(wait_until="load")
    page.wait_for_selector("#planOut .planitem .pctl", timeout=25000)
    page.wait_for_timeout(600)
    check(route_value(page, "first") == "stay", f"[{tag}] 새로 고친 뒤 첫날 경로 {route_value(page, 'first')!r}")
    check(stays(page, 1)["on"], f"[{tag}] 새로 고친 뒤 숙소 칸")

    # ④ 06 동선 지도 — ✈·🏨 구간과 핀
    page.goto(base + "/apps/global/?t=6&v=2", wait_until="load")
    page.wait_for_selector("#mpLegs .row", timeout=25000)
    page.wait_for_timeout(1200)
    m = map_info(page)
    airports = [r for r in m["legs"] if (r["from"] or "").startswith("__ap__")]
    stays_leg = [r for r in m["legs"] if (r["from"] or "").startswith("__stay")]
    check(len(airports) == 1, f"[{tag}] 공항 구간 {[r['n'] for r in m['legs']]}")
    check(airports and "✈" in airports[0]["n"] and "🏨" in airports[0]["n"],
          f"[{tag}] 공항 구간 이름 {airports[0]['n'] if airports else None!r}")
    check(stays_leg, f"[{tag}] 숙소 구간이 없다 {[r['n'] for r in m['legs']]}")
    check(sorted(m["vpins"]) == ["✈", "🏨"], f"[{tag}] 지도 공항·숙소 핀 {m['vpins']}")
    check(m["pins"] == ["1", "2", "3", "4"], f"[{tag}] 지도 담은 곳 번호 {m['pins']}")
    check(m["poly"] >= 6, f"[{tag}] 동선 점 {m['poly']}개")
    # 05 플래너와 06 동선 지도의 날별 순서가 같은가 (✈·🏨 포함)
    page.goto(base + "/apps/global/?t=6&v=2", wait_until="load")
    page.wait_for_selector("#mpLegs .row", timeout=25000)
    page.wait_for_timeout(600)
    chains = [b["chain"] for b in mp_chains(page)]
    # 2026-12-17: 담은 곳이 없는 마지막 날도 전날 숙소 → 공항 구간이 06에 선다 (05 플래너와 같게)
    check(chains == [["✈", "🏨", "1", "2", "3", "4", "🏨"], ["🏨", "✈"]],
          f"[{tag}] 06 날별 구간 체인 {chains}")
    page.goto(base + "/apps/global/?t=5&v=2", wait_until="load")
    page.wait_for_selector("#planOut .planitem .pctl", timeout=25000)
    page.wait_for_timeout(500)
    plan_chain = planner_chain(page, 1, ap_in=True)
    check(plan_chain == chains[0],
          f"[{tag}] 05 플래너 {plan_chain} / 06 지도 {chains[0] if chains else None} — 코스가 다르다")

    # ⑥' 06 일자별 보기 — 전체 · 1일차 · 2일차
    page.goto(base + "/apps/global/?t=6&v=2", wait_until="load")
    page.wait_for_selector("#mpDayChips [data-mapday]", timeout=25000)
    page.wait_for_timeout(700)
    labels = page.evaluate("""() => [...document.querySelectorAll('#mpDayChips [data-mapday]')]
        .map(b => b.textContent.trim())""")
    check(labels == ["전체", "1일차", "2일차"], f"[{tag}] 일자별 칩 {labels}")
    full = [b["chain"] for b in mp_chains(page)]          # 전체 보기 — 두 날 모두
    page.click("#mpDayChips [data-mapday='0']")
    page.wait_for_timeout(800)
    chains = [b["chain"] for b in mp_chains(page)]
    check(chains == [["✈", "🏨", "1", "2", "3", "4", "🏨"]], f"[{tag}] 1일차만 보기 {chains}")
    page.click("#mpDayChips [data-mapday='1']")
    page.wait_for_timeout(800)
    chains = [b["chain"] for b in mp_chains(page)]
    check(chains == [["🏨", "✈"]], f"[{tag}] 2일차만 보기 — 전날 숙소→공항 {chains}")
    check(page.evaluate("""() => document.querySelector('#mpDayChips [data-mapday=\"1\"]')
        .getAttribute('aria-pressed')""") == "true", f"[{tag}] 2일차 칩이 선택 표시되지 않는다")
    page.click("#mpDayChips [data-mapday='-1']")
    page.wait_for_timeout(800)
    check([b["chain"] for b in mp_chains(page)] == full, f"[{tag}] 전체로 돌아오기 {mp_chains(page)}")

    # ⑤ 마지막 날 — 숙소 등록 없이, 전날 숙소에서 출발 (경로 두 가지)
    page.goto(base + "/apps/global/?t=5&v=2", wait_until="load")
    page.wait_for_timeout(600)
    check(page.locator(".staybar").count() == 1, f"[{tag}] 마지막 날 숙소 칸 {page.locator('.staybar').count()}개")
    check(page.locator("[data-stay-copy='1']").count() == 0, f"[{tag}] 마지막 날에 숙소 등록 버튼이 있다")
    check(route_value(page, "last") == "stay", f"[{tag}] 마지막 날 경로 {route_value(page, 'last')!r}")
    d2 = day_rows(page, 2)
    check(d2 and d2[0]["kind"] == "stay" and "체크아웃" in d2[0]["text"],
          f"[{tag}] 마지막 날 숙소 경유 줄 {[r['text'] for r in d2]}")
    check("시안 중심가 호텔" in d2[0]["text"], f"[{tag}] 마지막 날이 전날 숙소를 안 쓴다 {d2[0]['text']!r}")
    check(any("✈" in r["text"] for r in d2), f"[{tag}] 마지막 날 귀국 항공 줄이 없다 {[r['text'] for r in d2]}")
    page.select_option("select[data-stayroute=last]", "direct")
    page.wait_for_timeout(700)
    d2 = day_rows(page, 2)
    check(d2 and "숙소에서 출발" in d2[0]["text"], f"[{tag}] '바로 공항'인데 출발 줄 {[r['text'] for r in d2]}")
    check(not any("체크아웃" in r["text"] for r in d2),
          f"[{tag}] '바로 공항'인데 숙소로 돌아간다 {[r['text'] for r in d2]}")
    check(any("✈" in r["text"] for r in d2), f"[{tag}] 마지막 날 귀국 항공 줄이 없다 {[r['text'] for r in d2]}")
    check(route_value(page, "last") == "direct", f"[{tag}] 마지막 날 경로 저장 {route_value(page, 'last')!r}")

    # ⑥ 숙소 지우기 → 첫날도 마지막 날도 공항에서 바로
    page.locator("[data-stay-clear='0']").first.click()
    page.wait_for_timeout(600)
    check(not stays(page, 1)["on"], f"[{tag}] 숙소를 지웠는데 남아 있다")
    check(day_legs(page, 1) == base_d1, f"[{tag}] 지운 뒤 첫날 구간 {day_legs(page, 1)}줄")
    check(day_legs(page, 2) == 0, f"[{tag}] 지운 뒤 마지막 날 구간 {day_legs(page, 2)}줄")
    check(not day_rows(page, 2) or not any(r["kind"] == "stay" for r in day_rows(page, 2)),
          f"[{tag}] 숙소를 지웠는데 마지막 날에 숙소 줄이 남는다 {day_rows(page, 2)}")
    ov = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
    check(ov <= 0, f"[{tag}] 가로 넘침 {ov}px")
    check(not errs, f"[{tag}] 콘솔 에러 {errs[:3]}")
    ctx.close()


def run_three_days(browser, base):
    """1박 3일 — 중간 날은 전날 숙소에서 출발해 그날 숙소로 돌아온다."""
    tag = "ko/jp/1박3일"
    ctx = browser.new_context(viewport={"width": 1280, "height": 1000}, locale="ko-KR")
    serve(ctx, "ok")
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("console", lambda m: errs.append(m.text) if (m.type == "error" and "ERR_FAILED" not in m.text) else None)
    url = "/apps/global/?c=jp"
    add_places(page, base, url, [0, 5, 9, 12])
    # 담은 곳을 3일에 나눠 싣는다 (첫날 2곳 · 둘째 날 1곳 · 마지막 날 1곳)
    ids = page.evaluate("""() => { const k = Object.keys(localStorage).find(k => /planDays$/.test(k));
                                  return k ? JSON.parse(localStorage.getItem(k)) : []; }""")
    flat = [i for day in ids for i in day]
    check(len(flat) == 4, f"[{tag}] 담은 곳 {flat}")
    page.evaluate("""(d) => {
        const k = Object.keys(localStorage).find(k => /planDays$/.test(k));
        localStorage.setItem(k, JSON.stringify(d));
        localStorage.setItem(k.replace(/planDays$/, 'days'), '3');
        localStorage.setItem(k.replace(/planDays$/, 'v2.depDate'), '2026-12-20');
        localStorage.setItem(k.replace(/planDays$/, 'v2.retDate'), '2026-12-22');
    }""", [flat[:2], flat[2:3], flat[3:]])
    page.goto(base + url + ("&" if "?" in url else "?") + "t=5&v=2", wait_until="load")
    page.wait_for_selector("#planOut .planitem .pctl", timeout=25000)
    page.wait_for_timeout(600)

    check(page.locator(".staybar").count() == 2, f"[{tag}] 숙소 칸 {page.locator('.staybar').count()}개 / 1박 3일은 2개")
    check(page.locator("[data-stay-edit='2']").count() == 0, f"[{tag}] 마지막 날 숙소 등록 버튼이 있다")
    check(page.locator("select[data-stayroute=last]").count() == 1, f"[{tag}] 마지막 날 경로 선택이 없다")

    def pick_stay(di, idx):
        page.locator("[data-stay-edit='%d']" % di).first.click()
        page.wait_for_timeout(450)
        rows = page.locator("#stayResults%d [data-stay-take]" % di)
        name = rows.nth(idx).locator("b").inner_text().strip()
        rows.nth(idx).click()
        page.wait_for_timeout(900)
        return name

    a = pick_stay(0, 0)
    b = pick_stay(1, 1)
    check(a and b and a != b, f"[{tag}] 숙소 두 곳 {a!r} / {b!r}")

    d1, d2, d3 = day_rows(page, 1), day_rows(page, 2), day_rows(page, 3)
    check([r["kind"] for r in d1] == ["stay", "stop", "stop", "stay"],
          f"[{tag}] 첫날 줄 {[r['kind'] for r in d1]} / {[r['text'] for r in d1]}")
    check("체크인" in d1[0]["text"] and "숙소 도착" in d1[-1]["text"],
          f"[{tag}] 첫날 숙소 줄 {[r['text'] for r in d1]}")
    check([r["kind"] for r in d2] == ["stay", "stop", "stay"],
          f"[{tag}] 둘째 날 줄 {[r['kind'] for r in d2]} / {[r['text'] for r in d2]}")
    check(a in d2[0]["text"] and "숙소에서 출발" in d2[0]["text"],
          f"[{tag}] 둘째 날 출발이 전날 숙소가 아니다 {d2[0]['text']!r} / {a!r}")
    check(b in d2[-1]["text"] and "숙소 도착" in d2[-1]["text"],
          f"[{tag}] 둘째 날 도착이 그날 숙소가 아니다 {d2[-1]['text']!r} / {b!r}")
    check([r["kind"] for r in d3] == ["stay", "stop", "stay", "other"],
          f"[{tag}] 마지막 날 줄 {[r['kind'] for r in d3]} / {[r['text'] for r in d3]}")
    check(b in d3[0]["text"] and "숙소에서 출발" in d3[0]["text"],
          f"[{tag}] 마지막 날 출발 {d3[0]['text']!r} / {b!r}")
    check(b in d3[2]["text"] and "체크아웃" in d3[2]["text"],
          f"[{tag}] 마지막 날 체크아웃 {d3[2]['text']!r} / {b!r}")
    page.select_option("select[data-stayroute=last]", "direct")
    page.wait_for_timeout(700)
    d3 = day_rows(page, 3)
    check([r["kind"] for r in d3] == ["stay", "stop", "other"],
          f"[{tag}] '바로 공항' 마지막 날 줄 {[r['kind'] for r in d3]} / {[r['text'] for r in d3]}")
    check(b in d3[0]["text"] and "숙소에서 출발" in d3[0]["text"],
          f"[{tag}] '바로 공항' 마지막 날 출발 {d3[0]['text']!r}")
    # 06 동선 지도 — 사흘 내내 숙소 두 곳을 지나는 선
    page.goto(base + url + ("&" if "?" in url else "?") + "t=6&v=2", wait_until="load")
    page.wait_for_selector("#mpLegs .row", timeout=25000)
    page.wait_for_timeout(1200)
    m = map_info(page)
    check(sorted(m["vpins"]) == ["✈", "🏨", "🏨"], f"[{tag}] 지도 핀 {m['vpins']} / 숙소 두 곳")
    check(m["pins"] == ["1", "2", "3", "4"], f"[{tag}] 지도 담은 곳 번호 {m['pins']}")
    # 05 플래너와 06 지도가 날마다 같은 순서인가 (일본 · 숙소 두 곳)
    chains = [b["chain"] for b in mp_chains(page)]
    check(chains == [["✈", "🏨", "1", "2", "🏨"], ["🏨", "1", "🏨"], ["🏨", "1", "✈"]],
          f"[{tag}] 06 날별 구간 체인 {chains}")
    # ⑤' 일자별 보기 — 전체 · 1일차 · 2일차 · 3일차
    labels = page.evaluate("""() => [...document.querySelectorAll('#mpDayChips [data-mapday]')]
        .map(b => b.textContent.trim())""")
    check(labels == ["전체", "1일차", "2일차", "3일차"], f"[{tag}] 일자별 칩 {labels}")
    page.click("#mpDayChips [data-mapday='1']")
    page.wait_for_timeout(800)
    one = [b["chain"] for b in mp_chains(page)]
    check(one == [["🏨", "1", "🏨"]], f"[{tag}] 2일차만 보기 {one}")
    page.click("#mpDayChips [data-mapday='2']")
    page.wait_for_timeout(800)
    three = [b["chain"] for b in mp_chains(page)]
    check(three == [["🏨", "1", "✈"]], f"[{tag}] 3일차(바로 공항)만 보기 {three}")
    page.click("#mpDayChips [data-mapday='-1']")
    page.wait_for_timeout(800)
    check([b["chain"] for b in mp_chains(page)] == chains, f"[{tag}] 전체로 돌아오기 {mp_chains(page)}")

    # ⑥' 맞춤 코스 — 출발일·귀국일·숙소에 맞춰 목록 맨 앞에
    page.goto(base + url + ("&" if "?" in url else "?") + "t=5&v=2", wait_until="load")
    page.wait_for_selector("#courseList .course.fit", timeout=25000)
    page.wait_for_timeout(600)
    first = page.locator("#courseList .course").first
    check("fit" in (first.get_attribute("class") or ""), f"[{tag}] 맞춤 코스가 맨 앞이 아니다")
    fit_txt = first.inner_text().replace("\n", " ").strip()
    check("2박 3일 맞춤 코스" in fit_txt and "숙소 기준" in fit_txt, f"[{tag}] 맞춤 코스 글자 {fit_txt!r}")
    check("3 일" in fit_txt or "3일" in fit_txt, f"[{tag}] 맞춤 코스 일수 {fit_txt!r}")
    check(page.locator("#courseList .course").count() > 1, f"[{tag}] 기존 추천 코스가 사라졌다")
    # 날짜를 1박 2일로 바꾸면 카드도 따라온다
    page.fill("#retDate", "2026-12-21")
    page.dispatch_event("#retDate", "change")
    page.wait_for_timeout(800)
    fit_txt = page.locator("#courseList .course.fit").first.inner_text().replace("\n", " ")
    check("1박 2일 맞춤 코스" in fit_txt, f"[{tag}] 날짜를 바꿨는데 맞춤 코스 {fit_txt!r}")
    check(page.locator(".staybar").count() == 1, f"[{tag}] 1박 2일 숙소 칸 {page.locator('.staybar').count()}개")
    page.fill("#retDate", "2026-12-22")
    page.dispatch_event("#retDate", "change")
    page.wait_for_timeout(800)
    fit_txt = page.locator("#courseList .course.fit").first.inner_text().replace("\n", " ")
    check("2박 3일 맞춤 코스" in fit_txt, f"[{tag}] 날짜를 되돌렸는데 맞춤 코스 {fit_txt!r}")
    # 누르면 날짜·숙소는 그대로 두고 사흘을 모두 채운다
    before = page.evaluate("""() => ({
        stays: JSON.parse(localStorage.getItem(Object.keys(localStorage).find(k => /dayStays$/.test(k))) || '{}'),
        dep: document.querySelector('#depDate').value,
        ret: document.querySelector('#retDate').value })""")
    page.click("#courseList .course.fit")
    page.wait_for_timeout(1200)
    after = page.evaluate("""() => ({
        stays: JSON.parse(localStorage.getItem(Object.keys(localStorage).find(k => /dayStays$/.test(k))) || '{}'),
        dep: document.querySelector('#depDate').value,
        ret: document.querySelector('#retDate').value })""")
    check(after["dep"] == before["dep"] and after["ret"] == before["ret"],
          f"[{tag}] 맞춤 코스가 날짜를 건드렸다 {before['dep']}~{before['ret']} → {after['dep']}~{after['ret']}")
    check(after["stays"] == before["stays"],
          f"[{tag}] 맞춤 코스가 숙소를 건드렸다 {before['stays']} → {after['stays']}")
    filled = [len([r for r in day_rows(page, i) if r["kind"] == "stop"]) for i in (1, 2, 3)]
    check(all(n >= 2 for n in filled), f"[{tag}] 맞춤 코스가 채운 날별 담은 곳 {filled}")
    check(page.locator("#planOut .planitem.vnode.stay").count() >= 3,
          f"[{tag}] 맞춤 코스 뒤에도 숙소 줄이 남아야 한다 {page.locator('#planOut .planitem.vnode.stay').count()}")
    ov = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
    check(ov <= 0, f"[{tag}] 가로 넘침 {ov}px")
    check(not errs, f"[{tag}] 콘솔 에러 {errs[:3]}")
    ctx.close()


def run_jp_mobile(browser, base):
    tag = "ko/jp/390"
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, locale="ko-KR")
    serve(ctx, "ok")
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("console", lambda m: errs.append(m.text) if (m.type == "error" and "ERR_FAILED" not in m.text) else None)
    add_places(page, base, "/apps/global/?c=jp", [0, 5, 9])
    page.goto(base + "/apps/global/?c=jp&t=5&v=2", wait_until="load")
    page.wait_for_selector("#planOut .planitem .pctl", timeout=25000)
    page.wait_for_timeout(500)

    # ④ 숙소 목록에서 고르기 — 주소 조회 없이 그 숙소 좌표와 전화번호
    hits0 = geo_hits
    page.locator("[data-stay-edit='0']").first.click()
    page.wait_for_timeout(450)
    cat = page.evaluate("() => (window.STAY_CATALOG && window.STAY_CATALOG.jp && window.STAY_CATALOG.jp.stays) || []")
    check(len(cat) >= 25, f"[{tag}] 숙소 목록(일본) {len(cat)}곳")
    check(all(s.get("name") and s.get("lat") and s.get("lon") for s in cat), f"[{tag}] 숙소 목록에 이름·좌표가 빠졌다")
    check(all("addr" in s and "tel" in s for s in cat), f"[{tag}] 숙소 목록에 주소·전화번호 칸이 없다")
    rows = page.locator("#stayResults0 [data-stay-take]")
    check(rows.count() >= 5, f"[{tag}] 열었을 때 가까운 숙소 목록 {rows.count()}개")
    first = rows.first
    name = first.locator("b").inner_text().strip()
    first.click()
    page.wait_for_timeout(1000)
    saved = page.evaluate("""() => { const k = Object.keys(localStorage).find(k => /dayStays$/.test(k));
                                    return k ? JSON.parse(localStorage.getItem(k)) : null; }""")
    rec = (saved or {}).get("0") or {}
    check(rec.get("name") == name, f"[{tag}] 고른 숙소 이름 {rec.get('name')!r} / 목록 {name!r}")
    check(rec.get("lat") and rec.get("lon"), f"[{tag}] 고른 숙소 좌표 {rec.get('lat')}, {rec.get('lon')}")
    check("tel" in rec, f"[{tag}] 고른 숙소에 전화번호 칸이 없다 {rec}")
    check(geo_hits == hits0, f"[{tag}] 목록에서 골랐는데 주소 조회를 했다 ({geo_hits - hits0}건)")
    check(stays(page, 1)["on"], f"[{tag}] 숙소가 등록되지 않았다")
    check(page.locator("#planOut .legrow").count() >= 2, f"[{tag}] 공항·숙소 구간")
    # 내 저장 숙소에 남는다
    mine = page.evaluate("""() => { const k = Object.keys(localStorage).find(k => /savedStays$/.test(k));
                                   return k ? JSON.parse(localStorage.getItem(k)) : []; }""")
    check(any(s.get("name") == name for s in mine), f"[{tag}] 고른 숙소가 저장되지 않았다 {mine[:2]}")
    page.locator("[data-stay-edit='0']").first.click()
    page.wait_for_timeout(450)
    check(page.locator("#staySaved0 [data-stay-take]").count() >= 1, f"[{tag}] 내 저장 숙소 칩이 없다")
    # 검색어로 추리기
    page.fill("#stayQ0", name[:2])
    page.wait_for_timeout(500)
    check(page.locator("#stayResults0 [data-stay-take]").count() >= 1, f"[{tag}] 검색 결과가 없다 ({name[:2]})")
    # 지도에 🏨 핀과 구간이 서는가
    page.goto(base + "/apps/global/?c=jp&t=6&v=2", wait_until="load")
    page.wait_for_selector("#mpLegs .row", timeout=25000)
    page.wait_for_timeout(900)
    m = map_info(page)
    check("🏨" in m["vpins"], f"[{tag}] 지도에 숙소 핀이 없다 {m['vpins']}")
    check(any("🏨" in r["n"] for r in m["legs"]), f"[{tag}] 지도에 숙소 구간이 없다 {[r['n'] for r in m['legs']]}")
    ov = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
    check(ov <= 0, f"[{tag}] 가로 넘침 {ov}px")
    page.screenshot(path=str(OUT / "stay-kg-390.png"), full_page=True)
    # 모바일에서 숙소 조회 칸·결과 목록이 가로로 넘치지 않는가
    page.goto(base + "/apps/global/?c=jp&t=5&v=2", wait_until="load")
    page.wait_for_selector("#planOut .planitem .pctl", timeout=25000)
    page.wait_for_timeout(600)
    page.locator("[data-stay-edit='0']").first.click()
    page.wait_for_timeout(500)
    ov = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
    check(ov <= 0, f"[{tag}] 숙소 조회를 연 뒤 가로 넘침 {ov}px")
    page.screenshot(path=str(OUT / "stay-lookup-kg-390.png"), full_page=True)
    check(not errs, f"[{tag}] 콘솔 에러 {errs[:3]}")
    ctx.close()


def run_miniapp(browser, base):
    """앱 안 미니앱: 나라를 바꿔 둔 채 새로고침해도 그 나라가 남고, 숙소 목록과 🏨 핀이 그대로 뜨는가."""
    tag = "mini"
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, locale="ko-KR")
    serve(ctx, "ok")
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("console", lambda m: errs.append(m.text) if (m.type == "error" and "ERR_FAILED" not in m.text) else None)
    url = base + "/mini-apps/global-hub/index.html"
    page.goto(url + ("&" if "?" in url else "?") + "t=4", wait_until="load")
    page.wait_for_selector(".tabbar #tab-4", timeout=25000)
    page.wait_for_timeout(800)
    # 일본으로 바꾸고 새로고침(리셋)해도 일본 그대로
    page.click(".fn-countries [data-country='jp']")
    page.wait_for_timeout(1200)
    jp = page.evaluate("() => document.documentElement.getAttribute('data-country')")
    page.reload(wait_until="load")
    page.wait_for_selector(".tabbar #tab-4", timeout=25000)
    page.wait_for_timeout(900)
    jp2 = page.evaluate("() => document.documentElement.getAttribute('data-country')")
    check(jp == "jp" and jp2 == "jp", f"[{tag}] 나라 바꾸기 {jp!r} → 새로고침 뒤 {jp2!r} (일본으로 남아야 한다)")
    # 숙소 목록은 앱 안에 인라인되어 있어 인터넷 없이도 보인다
    cat = page.evaluate("""() => { const c = window.STAY_CATALOG || {};
        return Object.keys(c).map(k => [k, ((c[k] || {}).stays || []).length]); }""")
    check(dict(cat).get("jp", 0) >= 25 and dict(cat).get("cn", 0) >= 60, f"[{tag}] 숙소 목록 {cat}")
    # 플래너에서 숙소 목록으로 고르기 → 🏨 줄과 지도 핀 (담은 곳이 있어야 동선이 선다)
    add_places(page, base, "/mini-apps/global-hub/index.html", [0, 5])
    page.goto(url + ("&" if "?" in url else "?") + "t=5&v=2", wait_until="load")
    page.wait_for_selector("#planOut .planitem .pctl", timeout=25000)
    page.wait_for_timeout(700)
    jp3 = page.evaluate("() => document.documentElement.getAttribute('data-country')")
    check(jp3 == "jp", f"[{tag}] 새로 연 플래너가 일본이 아니다 {jp3!r}")
    page.locator("[data-stay-edit='0']").first.click()
    page.wait_for_timeout(500)
    rows = page.locator("#stayResults0 [data-stay-take]")
    check(rows.count() >= 5, f"[{tag}] 숙소 목록 {rows.count()}곳")
    rows.first.click()
    page.wait_for_timeout(900)
    check(page.locator("#planOut .planitem.vnode.stay").count() >= 1, f"[{tag}] 숙소 줄이 안 생겼다")
    page.goto(url + ("&" if "?" in url else "?") + "t=6&v=2", wait_until="load")
    page.wait_for_selector("#mpLegs .row", timeout=25000)
    page.wait_for_timeout(1200)
    vp = page.evaluate("() => [...document.querySelectorAll('#mpStage .vpin')].map(v => v.textContent)")
    check("🏨" in vp, f"[{tag}] 지도에 🏨 핀이 없다 {vp}")
    ov = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
    check(ov <= 0, f"[{tag}] 가로 넘침 {ov}px")
    page.screenshot(path=str(OUT / "mini-stay-390.png"), full_page=True)
    check(not errs, f"[{tag}] 콘솔 에러 {errs[:3]}")
    ctx.close()


def run_geo_fail(browser, base):
    tag = "ko/cn/지오실패"
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, locale="ko-KR")
    serve(ctx, "fail")
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("console", lambda m: errs.append(m.text) if (m.type == "error" and "ERR_FAILED" not in m.text) else None)
    add_places(page, base, "/apps/global/", [0, 6])
    page.goto(base + "/apps/global/?t=5&v=2", wait_until="load")
    page.wait_for_selector("#planOut .planitem .pctl", timeout=25000)
    page.wait_for_timeout(500)
    legs0 = page.locator("#planOut .legrow").count()
    page.locator("[data-stay-edit='0']").first.click()
    page.wait_for_timeout(300)
    page.fill("#stayName0", "좌표 없는 숙소")
    page.fill("#stayAddr0", "없는 주소 123")
    page.click("[data-stay-save='0']")
    page.wait_for_timeout(1600)
    msg = page.inner_text("#stayMsg0") if page.locator("#stayMsg0").count() else ""
    check("찾지 못했" in msg, f"[{tag}] 안내 문구 {msg[:60]!r}")
    saved = page.evaluate("""() => { const k = Object.keys(localStorage).find(k => /dayStays$/.test(k));
                                    return k ? JSON.parse(localStorage.getItem(k)) : null; }""")
    rec = (saved or {}).get("0") or {}
    check(rec.get("name") == "좌표 없는 숙소" and rec.get("addr") == "없는 주소 123",
          f"[{tag}] 좌표를 못 찾아도 이름·주소는 저장 {rec}")
    check("lat" not in rec, f"[{tag}] 좌표가 없는데 lat 이 있다 {rec}")
    check(page.locator("#planOut .legrow").count() == legs0,
          f"[{tag}] 좌표 없는 숙소 때문에 구간이 사라졌다 {page.locator('#planOut .legrow').count()} / {legs0}")
    check("좌표 없음" in stays(page, 1)["text"] or any("좌표 없음" in r for r in stays(page, 1)["rows"]),
          f"[{tag}] 좌표 없음 표시 {stays(page, 1)}")
    check(stays(page, 1)["on"], f"[{tag}] 좌표를 못 찾아도 숙소 칸은 남는다")
    ov = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
    check(ov <= 0, f"[{tag}] 가로 넘침 {ov}px")
    check(not errs, f"[{tag}] 콘솔 에러 {errs[:3]}")
    ctx.close()


def run_en(browser, base):
    tag = "en/cn/390"
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, locale="en-US")
    serve(ctx, "ok")
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("console", lambda m: errs.append(m.text) if (m.type == "error" and "ERR_FAILED" not in m.text) else None)
    add_places(page, base, "/en/apps/global/", [0, 6])
    page.goto(base + "/en/apps/global/?t=5&v=2", wait_until="load")
    page.wait_for_selector("#planOut .planitem .pctl", timeout=25000)
    page.wait_for_timeout(500)
    check(page.locator(".staybar [data-stay-edit]").first.inner_text().strip().startswith("🏨"),
          f"[{tag}] 숙소 등록 버튼 글자 {page.locator('.staybar [data-stay-edit]').first.inner_text()!r}")
    opts = page.evaluate("""() => [...document.querySelectorAll('select[data-stayroute=first] option')].map(o => o.textContent)""")
    check(any("Airport" in o for o in opts), f"[{tag}] 첫날 경로 영어 {opts}")
    page.locator("[data-stay-edit='0']").first.click()
    page.wait_for_timeout(300)
    page.fill("#stayName0", "Central Hotel")
    page.fill("#stayAddr0", "Jiaochang Road, Xi'an")
    page.click("[data-stay-save='0']")
    page.wait_for_timeout(1500)
    d = day_text(page, 1)
    check("Check in" in d or "check in" in d.lower(), f"[{tag}] 영어 숙소 줄 {d[:140]!r}")
    ov = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
    check(ov <= 0, f"[{tag}] 가로 넘침 {ov}px")
    page.screenshot(path=str(OUT / "stay-en-390.png"), full_page=True)
    check(not errs, f"[{tag}] 콘솔 에러 {errs[:3]}")
    ctx.close()


OUT = ROOT / "reports" / "planner-stay"


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    socketserver.TCPServer.allow_reuse_address = True
    srv = socketserver.ThreadingTCPServer(
        ("127.0.0.1", PORT), functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT)))
    srv.RequestHandlerClass.log_message = lambda *a, **k: None
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    # 미니앱 페이지는 워크스페이스 쪽(mini-apps/)에 있다 — 두 번째 서버로 연다
    srv2 = socketserver.ThreadingTCPServer(
        ("127.0.0.1", PORT + 1), functools.partial(http.server.SimpleHTTPRequestHandler, directory="/workspace"))
    srv2.RequestHandlerClass.log_message = lambda *a, **k: None
    threading.Thread(target=srv2.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{PORT}"
    base_ws = f"http://127.0.0.1:{PORT + 1}"
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            run_cn(browser, base)
            run_three_days(browser, base)
            run_jp_mobile(browser, base)
            run_miniapp(browser, base_ws)
            run_geo_fail(browser, base)
            run_en(browser, base)
            browser.close()
    finally:
        srv.shutdown()
        srv2.shutdown()
    if fails:
        print(f"\n!! {len(fails)} / {checks} 실패")
        for f in fails[:20]:
            print("  -", f)
        return 1
    print(f"\n==== 일자별 숙소·공항 경로 점검 통과 — {checks}개 확인 ====")
    return 0


if __name__ == "__main__":
    sys.exit(main())
