#!/usr/bin/env python3
"""식당·숙소 카테고리와 상세창의 「근처 추천」 점검 — 2026-12-13 요청.

동만 님이 요청한 것
  · 티켓·체험 목록에 🍽️ 식당·맛집 / ☕ 카페·골목 / 🏨 숙소·호텔 분류
  · 장소 상세창에 ‘근처 추천(명소 · 식당 · 숙소)’ — 같은 도시의 다른 장소를
    좌표 거리순으로, 이름·분류·거리와 ‘+ 담기’까지
  · 아직 식당·숙소가 없는 도시는 그 소제목·빈 상자를 숨김
  · 390px 가로 넘침 0px

확인하는 것
  ① 데이터: 가고시마에 식당 5곳·카페 1곳·숙소 5곳이 분류와 함께 들어 있고,
     좌표·요금·운영시간이 비어 있지 않다 (한·영 같은 id)
  ② 04 탭 분류 칩: 가고시마에 🍽️ 식당·맛집·☕ 카페·골목·🏨 숙소·호텔이 있고,
     중국 4개 도시에는 식당·숙소 칩이 없다 (등록된 곳이 없으므로)
  ③ 상세창 #placeNear: 세 묶음이 명소 → 식당 → 숙소 순, 각 3곳 이하, 거리 오름차순
  ④ 거리 값이 데이터(하버사인)와 맞고 표기 형식은 320m / 1.2km
  ⑤ 이름을 누르면 그 장소 상세로 바뀌고, 그 장소의 근처 추천이 다시 계산된다
  ⑥ ‘+ 담기’가 동선·카드와 함께 바뀐다
  ⑦ 식당·숙소가 없는 도시(중국)는 명소 묶음만 그린다 — 빈 소제목 없음
  ⑧ 한·영 문구, 390px·1280px 넘침 0, 통합 미니앱(오프라인)에서도 같은 동작
  ⑨ 콘솔 에러 0

    python3 tests/spot_nearby_check.py
    python3 -m pytest tests/spot_nearby_check.py
"""
from __future__ import annotations

import functools
import http.server
import json
import math
import os
import re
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
WORK = ROOT.parent
PORT = 8807
MINI_PORT = 8808
DATA = ROOT / "assets" / "hub" / "data"

TEXT = {
    "ko": {
        "near": "근처 추천",
        "sight": "근처 갈 만한 곳",
        "food": "근처 추천 식당",
        "stay": "근처 추천 숙소",
        "add": "+ 담기",
        "added": "✓ 담김",
        "catFood": "식당·맛집",
        "catCafe": "카페·골목",
        "catStay": "숙소·호텔",
    },
    "en": {
        "near": "Nearby",
        "sight": "Also nearby",
        "food": "Nearby restaurants",
        "stay": "Nearby stays",
        "add": "+ Add",
        "added": "✓ Added",
        "catFood": "Food & Dining",
        "catCafe": "Cafés & Alleys",
        "catStay": "Stays & Hotels",
    },
}

fails: list[str] = []
checks = 0
notes: list[str] = []


def check(cond, msg):
    global checks
    checks += 1
    if not cond:
        fails.append(msg)
    return cond


def load(lang, country):
    return json.loads((DATA / f"{lang}-{country}.json").read_text(encoding="utf-8"))


def hav_km(a, b):
    R = 6371.0
    dlat = math.radians(b["lat"] - a["lat"])
    dlon = math.radians(b["lon"] - a["lon"])
    la1, la2 = math.radians(a["lat"]), math.radians(b["lat"])
    h = math.sin(dlat / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin(dlon / 2) ** 2
    return 2 * R * math.asin(math.sqrt(h))


def km_of(txt: str) -> float | None:
    """'320m' · '1.2km' → km"""
    m = re.fullmatch(r"(\d+(?:\.\d+)?)(m|km)", (txt or "").strip())
    if not m:
        return None
    v = float(m.group(1))
    return v / 1000 if m.group(2) == "m" else v


# ---------------------------------------------------------------- ① data
def data_checks() -> None:
    ko = load("ko", "jp")
    en = load("en", "jp")
    cats = {c["key"]: c for c in ko["cats"]}
    for key, label in (("food", TEXT["ko"]["catFood"]), ("cafe", TEXT["ko"]["catCafe"]),
                       ("stay", TEXT["ko"]["catStay"])):
        check(key in cats, f"[data] 가고시마 분류 {key} 없음")
        if key in cats:
            check(label in cats[key]["name"], f"[data] {key} 이름 {cats[key]['name']!r}")

    by_cat: dict[str, list[dict]] = {}
    for p in ko["places"]:
        by_cat.setdefault(p["cat"], []).append(p)
    check(len(by_cat.get("food", [])) >= 5, f"[data] 식당 {len(by_cat.get('food', []))}곳")
    check(len(by_cat.get("cafe", [])) >= 1, f"[data] 카페 {len(by_cat.get('cafe', []))}곳")
    check(len(by_cat.get("stay", [])) >= 5, f"[data] 숙소 {len(by_cat.get('stay', []))}곳")

    ko_ids = {p["id"] for p in ko["places"]}
    en_ids = {p["id"] for p in en["places"]}
    check(ko_ids == en_ids, "[data] 한·영 장소 id 불일치")
    for p in by_cat.get("food", []) + by_cat.get("cafe", []) + by_cat.get("stay", []):
        check(p.get("lat") and p.get("lon"), f"[data] {p['id']} 좌표 없음")
        check(p.get("hours"), f"[data] {p['id']} 운영시간 없음")
        # 거리·시장처럼 무료로 지나가는 기존 4곳(tenmonkan 등)은 요금이 0이다
        if p["id"].startswith("kg-"):
            check(p.get("price"), f"[data] {p['id']} 요금 없음")
        check(2 <= len(p.get("recs") or []) <= 3, f"[data] {p['id']} 추천 코스 {len(p.get('recs') or [])}")
    notes.append(f"[data] 가고시마 식당 {len(by_cat.get('food', []))} · "
                 f"카페 {len(by_cat.get('cafe', []))} · 숙소 {len(by_cat.get('stay', []))}")

    # 중국은 분류 정의만 있고 장소는 아직 없다 → 칩도 뜨지 않는다
    cn = load("ko", "cn")
    check(not [c for c in cn["cats"] if c["key"] in ("food", "stay")],
          "[data] 중국에 식당·숙소 칩이 떴다 (등록된 곳이 없다)")


# ---------------------------------------------------------------- page probes
CAT_CHIPS = """() => [...document.querySelectorAll('.blist[data-list=cat] .chip')].map(c => c.textContent.replace(/\\s+/g,' ').trim())"""

NEAR = """() => {
  const n = document.querySelector('#placeNear');
  if (!n) return null;
  const dlg = document.getElementById('placeDlg');
  return {
    open: dlg.open,
    title: (n.querySelector('h4') || {}).innerText || '',
    groups: [...n.querySelectorAll('.near-grp')].map(g => ({
      k: g.dataset.near,
      h: (g.querySelector('h5') || {}).innerText || '',
      rows: [...g.querySelectorAll('.rec')].map(r => ({
        name: (r.querySelector('b') || {}).innerText || '',
        sub: (r.querySelector('small') || {}).innerText || '',
        d: (r.querySelector('.near-d') || {}).innerText || '',
        id: (r.querySelector('[data-open]') || {}).getAttribute
              ? r.querySelector('[data-open]').getAttribute('data-open') : '',
        btn: (r.querySelector('[data-recsel]') || {}).innerText || '',
        pressed: r.querySelector('[data-recsel]').getAttribute('aria-pressed')
      }))
    })),
    overflow: n.scrollWidth - n.clientWidth,
    pageOverflow: document.documentElement.scrollWidth - innerWidth,
    box: (() => { const b = dlg.getBoundingClientRect();
                  return {x: b.x, w: b.width, dlgOverflow: dlg.scrollWidth - dlg.clientWidth}; })()
  };
}"""


def open_place(page, pid):
    page.evaluate("(id) => document.querySelector('[data-open=\"' + id + '\"]').click()", pid)
    page.wait_for_timeout(450)


def check_near(block, tag, lang, data, pid):
    T = TEXT[lang]
    if not check(block is not None, f"[{tag}] 근처 추천 블록이 없다"):
        return
    check(T["near"] in block["title"], f"[{tag}] 제목 {block['title']!r}")
    groups = block["groups"]
    keys = [g["k"] for g in groups]
    check(keys == ["sight", "food", "stay"], f"[{tag}] 묶음 {keys}")
    want_h = {"sight": T["sight"], "food": T["food"], "stay": T["stay"]}
    by_id = {p["id"]: p for p in data["places"]}
    me = by_id[pid]
    for g in groups:
        check(want_h[g["k"]] in g["h"], f"[{tag}] {g['k']} 소제목 {g['h']!r}")
        check(1 <= len(g["rows"]) <= 3, f"[{tag}] {g['k']} {len(g['rows'])}줄")
        kms = []
        for r in g["rows"]:
            check(bool(r["name"]), f"[{tag}] {g['k']} 이름 없음")
            check(r["id"] != pid, f"[{tag}] 자기 자신을 추천 ({pid})")
            other = by_id.get(r["id"])
            if other:
                check(other["city"] == me["city"], f"[{tag}] 다른 도시 추천 {r['name']}")
                want_cat = "food" if g["k"] == "food" else ("stay" if g["k"] == "stay" else None)
                if want_cat:
                    check(other["cat"] == want_cat, f"[{tag}] {g['k']}에 {other['cat']} ({r['name']})")
                else:
                    check(other["cat"] not in ("food", "stay"), f"[{tag}] 명소 묶음에 {other['cat']} ({r['name']})")
                km = km_of(r["d"])
                check(km is not None, f"[{tag}] 거리 표기 {r['d']!r}")
                if km is not None:
                    real = hav_km(me, other)
                    # 표기는 1.2km(소수 한 자리) 또는 10m 단위 — 반올림 폭을 허용한다
                    check(abs(km - real) <= max(0.055, real * 0.02),
                          f"[{tag}] {r['name']} 거리 {r['d']} / 실제 {real:.2f}km")
                    kms.append(km)
            check(r["btn"].strip() in (T["add"], T["added"]), f"[{tag}] 담기 버튼 {r['btn']!r}")
            check(r["pressed"] in ("true", "false"), f"[{tag}] aria-pressed {r['pressed']!r}")
        check(kms == sorted(kms), f"[{tag}] {g['k']} 거리순 아님 {kms}")
    check(block["overflow"] == 0, f"[{tag}] 근처 추천 가로 넘침 {block['overflow']}")
    check(block["pageOverflow"] == 0, f"[{tag}] 페이지 가로 넘침 {block['pageOverflow']}")
    check(block["box"]["dlgOverflow"] == 0, f"[{tag}] 상세창 가로 넘침 {block['box']['dlgOverflow']}")


def run_page(b, base, lang, country, path, width):
    tag = f"{lang}/{country}/{width}"
    T = TEXT[lang]
    data = load(lang, country)
    ctx = b.new_context(viewport={"width": width, "height": 900})
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    page.goto(base + path, wait_until="load")
    page.wait_for_timeout(800)

    # ② 분류 칩
    page.click("#tab-4")
    page.wait_for_timeout(250)
    page.click('[data-view="cat"]')
    page.wait_for_timeout(250)
    chips = page.evaluate(CAT_CHIPS)
    if country == "jp":
        for key in ("catFood", "catCafe", "catStay"):
            check(any(T[key] in c for c in chips), f"[{tag}] 분류 칩 {T[key]} 없음 {chips}")
    else:
        check(not any(T["catFood"] in c or T["catStay"] in c for c in chips),
              f"[{tag}] 식당·숙소 칩이 떴다 {chips}")
    page.click('[data-view="cat"]')          # 필터 목록은 다시 접는다
    page.wait_for_timeout(200)

    # ③④ 장소 상세창 — 가고시마는 식당 한 곳, 중국은 명소 한 곳
    pid = "kg-shiroyama-hotel" if country == "jp" else "bmy"
    open_place(page, pid)
    block = page.evaluate(NEAR)
    if country == "jp":
        check_near(block, tag, lang, data, pid)
    else:
        if check(block is not None, f"[{tag}] 근처 추천 블록이 없다 (명소만이라도 있어야)"):
            keys = [g["k"] for g in block["groups"]]
            check(keys == ["sight"], f"[{tag}] 식당·숙소가 없는데 묶음 {keys}")
            check(all(g["rows"] for g in block["groups"]), f"[{tag}] 빈 묶음이 남았다 {block['groups']}")
            check(block["pageOverflow"] == 0 and block["overflow"] == 0, f"[{tag}] 가로 넘침 {block}")
            notes.append(f"[{tag}] 중국은 명소 묶음만 {len(block['groups'][0]['rows'])}곳")

    # ⑤ 이름을 누르면 그 장소로 — 새 장소의 근처 추천이 다시 계산된다
    first = page.evaluate("""() => { const r = document.querySelector('#placeNear .rec-t');
        return {id: r.getAttribute('data-open'), name: r.querySelector('b').innerText}; }""")
    page.evaluate("() => document.querySelector('#placeNear .rec-t').click()")
    page.wait_for_timeout(500)
    title = page.evaluate("() => document.querySelector('#placeDlg h3').innerText.split('\\n')[0]")
    check(first["name"] in title, f"[{tag}] 근처 추천을 눌러도 상세가 안 바뀐다 {title!r}")
    again = page.evaluate(NEAR)
    check(again is not None and again["open"], f"[{tag}] 바뀐 상세창에 근처 추천이 없다")
    if again:
        ids = [r["id"] for g in again["groups"] for r in g["rows"]]
        check(first["id"] not in ids, f"[{tag}] 바뀐 장소가 자기 자신을 추천 {first['id']}")

    # ⑥ + 담기
    state = page.evaluate("""() => { const b = document.querySelector('#placeNear [data-recsel]');
        const id = b.getAttribute('data-recsel'); const before = b.getAttribute('aria-pressed');
        b.click();
        const nb = document.querySelector('#placeDlg [data-recsel="' + id + '"]');
        const card = document.querySelector('#spotList .spot[data-id="' + id + '"] [data-sel]');
        return {id, before, after: nb.getAttribute('aria-pressed'), label: nb.textContent.trim(),
                card: card ? card.getAttribute('aria-pressed') : null}; }""")
    check(state["before"] in ("true", "false"), f"[{tag}] 담기 전 상태 {state}")
    check(state["after"] != state["before"], f"[{tag}] + 담기가 안 먹는다 {state}")
    check(("✓" in state["label"]) == (state["after"] == "true"), f"[{tag}] 담기 버튼 글자 {state}")
    if state["card"] is not None:
        check(state["card"] == state["after"], f"[{tag}] 목록 카드 상태 {state}")
    page.evaluate("() => document.querySelector('#placeDlg [data-close]').click()")
    page.wait_for_timeout(250)

    # ⑦ 스크린샷용 상태 남기기
    gs = (block or {}).get("groups", [])
    notes.append(f"[{tag}] 근처 추천 " + " / ".join(g["k"] + ":" + str(len(g["rows"])) for g in gs))
    if errs:
        fails.append(f"[{tag}] 콘솔 에러 {errs[:3]}")
    ctx.close()


def run_mini(b):
    data = load("ko", "jp")
    ctx = b.new_context(viewport={"width": 390, "height": 844})
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.goto(f"http://127.0.0.1:{MINI_PORT}/mini-apps/global-hub/index.html", wait_until="load")
    page.wait_for_timeout(900)
    page.click('.fn-country[data-country="jp"]')      # 통합 미니앱은 중국으로 열린다
    page.wait_for_timeout(800)
    page.click('#tab-4')
    page.wait_for_timeout(300)
    open_place(page, "kg-ajimori")
    block = page.evaluate(NEAR)
    check_near(block, "mini", "ko", data, "kg-ajimori")
    if errs:
        fails.append(f"[mini] 콘솔 에러 {errs[:3]}")
    notes.append("[mini] 통합 미니앱 근처 추천 통과")
    ctx.close()


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def main() -> int:
    data_checks()
    socketserver.TCPServer.allow_reuse_address = True
    site = socketserver.ThreadingTCPServer(("127.0.0.1", PORT), functools.partial(Quiet, directory=str(ROOT)))
    mini = socketserver.ThreadingTCPServer(("127.0.0.1", MINI_PORT), functools.partial(Quiet, directory=str(WORK)))
    threading.Thread(target=site.serve_forever, daemon=True).start()
    threading.Thread(target=mini.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{PORT}"
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            for width in (390, 1280):
                for lang, country, path in (
                    ("ko", "jp", "/apps/japan/kagoshima/"),
                    ("en", "jp", "/en/apps/japan/kagoshima/"),
                    ("ko", "cn", "/apps/china/xian-shanghai/"),
                ):
                    run_page(b, base, lang, country, path, width)
            run_mini(b)
            b.close()
    finally:
        site.shutdown()
        mini.shutdown()

    for n in notes:
        print("· " + n)
    if fails:
        print(f"\n==== 실패 {len(fails)} / 확인 {checks} ====")
        for f in fails:
            print(" - " + f)
        return 1
    print(f"\n==== 식당·숙소 분류·근처 추천 검사 통과 — {checks}개 확인 ====")
    return 0


def test_spot_nearby() -> None:
    assert main() == 0


if __name__ == "__main__":
    sys.exit(main())
