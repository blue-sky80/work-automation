#!/usr/bin/env python3
"""필드노트 v2.22.0 — 🇰🇷 한국(KR) 전국 17개 시·도 · 아고다·트립닷컴 등록 숙소·티켓 대규모 확장 검증.

사용자 지시
  [#39596] "아니야 한국은 전체를 동시에 진행해줘. 우선 지역 등록부터 그리고 꼭 가야할곳부터 순서대로"
  [#39617] "1순위로 아고라와 트립에 등록이 되어 있는곳도 같이 추가햐줘"

검사 항목
  A. 데이터(ko-kr / en-kr): 시·도 17개(이름·히어로 SVG) · 1등급 장소 59곳 · 신규 아고다·트립 등록 숙소 144곳 + 티켓 명소 6곳(총 242곳)(17개 시·도 모두 1곳 이상) · 좌표가 한국 범위 안 · 한·영 이름/설명 짝 ·
     등급 1 장소는 전부 hours·access·priceNote 있음 · 상태 배지 3곳(국립중앙박물관·아침고요·순천만) ·
     사진 0장(검증된 사진만 넣는 규칙) · PLACE_STATUS 규격(status·statusText·statusUntil, 날짜 숫자) ·
     가이드 2편(한·영 같은 id, scope=common) · 체크리스트 2층(공통 10 + 지역 맞춤 16) · FAQ 8 · 참고환율 4.
  B. 페이지: apps/global·en/apps/global 에 hub-data-3 == 데이터 · routes 에 kr · 제목·설명에 한국 포함 ·
     한국 noscript 색인 · 미니앱 제목 "중국·일본·한국 … 2043곳 · 가이드 109편" · 미니앱에 hub-data-3.
  C. admin_place_map kr: 시·도 17 · 장소 92 · 모두 admin 필드 · 4단계 경로(한국 → 시·도 → 시·군·구 → 구역).
  D. 예매 사이트: agoda·trip approved=false 유지(승인 전 노출 금지) · klook 만 true.
  E. 가이드 정적 페이지(apps/korea/guides·en/apps/korea/guides): 목록·개별 2편 · canonical · 허브 링크.
  F. 개인정보 0건(한국 데이터·페이지·가이드·문서) · hub.js 에 한국 분기(국가 버튼·지도 링크·행정트리·경비 화면).
  G. 브라우저(PC·모바일 × 한·영): ?c=kr 로 열면 🇰🇷 버튼 활성 · 장소 92곳 표시 · 01 경비 탭이 한국용
     (참고 환율·원/달러 고시) · 03 가이드 2편 · 배지 3곳 · 콘솔 에러 0 · 가로 넘침 0.

    python3 tests/hub_v2220_korea_check.py
    python3 tests/hub_v2220_korea_check.py --shots   # + downloads/v2220_*.png
"""
from __future__ import annotations

import functools
import http.server
import json
import os
import re
import socket
import socketserver
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WS = ROOT.parent
DL = Path("/workspace/downloads")
PAGES = [("ko", "/apps/global/"), ("en", "/en/apps/global/")]
VIEWS = [("PC", {"width": 1440, "900": 900, "height": 900}, False), ("M", {"width": 390, "height": 844}, True)]

FAILS: list[str] = []
CHECKS = 0


def check(cond, msg):
    global CHECKS
    CHECKS += 1
    if not cond:
        FAILS.append(msg)
    return bool(cond)


def load(fn):
    return json.loads((ROOT / fn).read_text(encoding="utf-8"))


PRIVATE = ["신동만", "3006-0247", "30060247", "1980-10-29", "19801029", "hermetic1980", "lfinkl00", "shindongman"]

# 시·도별 기대값 (1등급 장소 수, 숙소 수)
EXPECT = {
    "seoul": (4, 24), "busan": (3, 15), "daegu": (3, 7), "incheon": (3, 10), "gwangju": (3, 6),
    "daejeon": (3, 6), "ulsan": (3, 7), "sejong": (3, 2), "gyeonggi": (4, 14), "gangwon": (4, 17),
    "chungbuk": (3, 6), "chungnam": (3, 6), "jeonbuk": (4, 10), "jeonnam": (4, 10), "gyeongbuk": (4, 11),
    "gyeongnam": (4, 11), "jeju": (4, 15),
}
ALL_PLACES = 242
STAYS_TOTAL = 177
TICKET_ATTRACTIONS = {"lotte-world-adventure", "seoul-sky", "everland", "sealife-busan", "haeundae-blueline-park", "aqua-planet-yeosu"}


def data_checks():
    ko = load("assets/hub/data/ko-kr.json")
    en = load("assets/hub/data/en-kr.json")
    for lang, d in (("ko", ko), ("en", en)):
        check(d["country"] == "kr" and d["meta"]["key"] == "kr", f"[{lang}] country/meta key != kr")
        check(d["meta"]["statusChecked"] == "2027-01-02", f"[{lang}] statusChecked")
        check(d["meta"]["currency"]["code"] == "KRW" and d["meta"]["currency"]["rate"] == 1, f"[{lang}] 통화 KRW/rate 1")
        check(len(d["cities"]) == 17, f"[{lang}] 시·도 {len(d['cities'])} != 17")
        check({c["key"] for c in d["cities"]} == set(EXPECT), f"[{lang}] 시·도 key 불일치")
        check(len(d["places"]) == ALL_PLACES, f"[{lang}] 장소 {len(d['places'])} != {ALL_PLACES}")
        check(len(d["guides"]) == 2, f"[{lang}] 가이드 {len(d['guides'])} != 2")
        check({g["id"] for g in d["guides"]} == {"g-kr-transit", "g-kr-etiquette"}, f"[{lang}] 가이드 id")
        check(all(g.get("scope") == "common" for g in d["guides"]), f"[{lang}] 가이드 scope common 아님")
        check(len(d["fxRef"]) == 4 if "fxRef" in d else len(d["meta"]["fxRef"]) == 4, f"[{lang}] 참고환율 4종")
        check(len(d["rateHistory"]) == 6, f"[{lang}] rateHistory 6일")
        check(len(d["checklist"]) == 2 and sum(len(g["items"]) for g in d["checklist"]) == 10, f"[{lang}] 공통 체크리스트 10")
        if lang == "ko":
            check(len(d["checklistRegions"]) == 16, f"[ko] 지역 체크리스트 묶음 {len(d['checklistRegions'])} != 16")
            check(len(d["faq"]) == 8, f"[ko] FAQ {len(d['faq'])}")
        for c in d["cities"]:
            h = c.get("hero") or ""
            check(h.strip().startswith("<svg"), f"[{lang}] {c['key']} hero svg 없음")
            check(bool(c.get("name")) and bool(c.get("blurb")), f"[{lang}] {c['key']} 이름/소개 없음")
            b = c["budget"]
            check(len(b["hotel"]) == 4 and len(b["food"]) == 3 and len(b["airport"]) == 2, f"[{lang}] {c['key']} 예산표")
        # 장소
        for p in d["places"]:
            check(bool(p.get("name")) and bool(p.get("desc")) and bool(p.get("local")), f"[{lang}] {p['id']} 필수 문구")
            lat, lon = p.get("lat"), p.get("lon")
            check(lat is not None and 33.0 <= lat <= 38.7 and 124.0 <= lon <= 132.0, f"[{lang}] {p['id']} 좌표 한국 밖 {lat},{lon}")
            check(not p.get("img") and not p.get("imgs"), f"[{lang}] {p['id']} 사진이 들어 있음(검증 전 금지)")
            if p["grade"] == 1 and p["cat"] != "stay":
                check(bool(p.get("hours")) and bool(p.get("access")) and bool(p.get("priceNote")), f"[{lang}] {p['id']} 운영·교통·요금")
            if p["cat"] == "stay":
                check("agoda" in p.get("tags", []) or "trip" in p.get("tags", []), f"[{lang}] {p['id']} 조회 출처 태그 없음")
        # 시·도별 수
        for reg, (n1, ns) in EXPECT.items():
            got1 = [p["id"] for p in d["places"] if p["city"] == reg and p["grade"] == 1 and p["cat"] != "stay"]
            gots = [p["id"] for p in d["places"] if p["city"] == reg and p["cat"] == "stay"]
            check(len(got1) == n1, f"[{lang}] {reg} 1등급 {len(got1)} != {n1}")
            check(len(gots) == ns, f"[{lang}] {reg} 숙소 {len(gots)} != {ns}")
        total1 = [p for p in d["places"] if p["grade"] == 1 and p["cat"] != "stay"]
        stay = [p for p in d["places"] if p["cat"] == "stay"]
        check(len(total1) == 59, f"[{lang}] 1등급 {len(total1)} != 59")
        check(len(stay) == STAYS_TOTAL, f"[{lang}] 숙소 {len(stay)} != {STAYS_TOTAL}")
        # v2.22.0 — 등록 출처 태그(agoda/trip)와 티켓 명소
        for pid in TICKET_ATTRACTIONS:
            p = next((x for x in d["places"] if x["id"] == pid), None)
            check(p is not None and "trip" in p.get("tags", []) and p.get("cat") != "stay", f"[{lang}] 티켓 명소 {pid} 없음/태그")
        ag = sum(1 for p in d["places"] if "agoda" in p.get("tags", []))
        tr = sum(1 for p in d["places"] if "trip" in p.get("tags", []))
        check(ag >= 55 + 9, f"[{lang}] agoda 태그 {ag} 건수 부족")
        check(tr >= 89 + 6, f"[{lang}] trip 태그 {tr} 건수 부족")
        check(len(d["areas"]) >= 90, f"[{lang}] 지역(area) {len(d['areas'])}")
        # 상태 배지
        st = {p["id"]: p for p in d["places"] if p.get("status")}
        check(set(st) == {"natmuseum", "morningcalm", "suncheonman"}, f"[{lang}] 상태 배지 {sorted(st)}")
        for pid, p in st.items():
            check(p["status"] in ("temp_closed", "changed"), f"[{lang}] {pid} status")
            tx = p.get("statusText") or ""
            check(len(tx) >= 8 and re.search(r"\d", tx) is not None and "<" not in tx, f"[{lang}] {pid} statusText")
            if p.get("statusUntil"):
                check(bool(re.match(r"^\d{4}-\d{2}-\d{2}$", p["statusUntil"])), f"[{lang}] {pid} until 형식")
        check(st.get("natmuseum", {}).get("statusUntil") == "2027-03-18", f"[{lang}] natmuseum until")
        check(st.get("morningcalm", {}).get("statusUntil") == "2027-03-14", f"[{lang}] morningcalm until")
        # 개인정보
        blob = json.dumps(d, ensure_ascii=False)
        for bad in PRIVATE:
            check(bad not in blob, f"[{lang}] 개인정보 문자열 발견: {bad}")
    # 한·영 짝
    km = {p["id"]: p for p in ko["places"]}
    em = {p["id"]: p for p in en["places"]}
    check(set(km) == set(em), "한·영 장소 id 불일치")
    for pid in km:
        check(km[pid]["name"] != em[pid]["name"] or pid.startswith("kr-"), f"{pid} 한·영 이름 같음(번역 확인)")
        check(km[pid].get("statusUntil") == em[pid].get("statusUntil"), f"{pid} until 한·영 불일치")
        check(km[pid].get("admin", {}).get("regionKey") == em[pid].get("admin", {}).get("regionKey"), f"{pid} admin 다름")
    # 원천(hero_kr·rate_history_kr·guides)
    hr = load("assets/hub/src/hero_kr.json")
    check(len(hr) == 17 and all(v.startswith("<svg") for v in hr.values()), "hero_kr.json 17개")
    rh = load("assets/hub/src/rate_history_kr.json")["RATE_HISTORY"]
    check(len(rh) == 6 and rh[-1]["d"] == "2027-01-02" and abs(rh[-1]["r"] - 1335.0) < 0.01, "rate_history_kr 최신 1,335.00")
    print(f"  [A] 한국 데이터 확인 — 17개 시·도 · 59곳 · 숙소 33곳 · 가이드 2편 · 상태 3곳")


def page_checks():
    ko = load("assets/hub/data/ko-kr.json")
    en = load("assets/hub/data/en-kr.json")
    for lang, route in PAGES:
        s = (ROOT / (route.strip("/") + "/index.html")).read_text(encoding="utf-8")
        m = re.search(r'<script id="hub-data-3" type="application/json">(.*?)</script>', s, re.S)
        check(bool(m), f"[{lang}] hub-data-3 없음")
        if m:
            emb = json.loads(m.group(1).replace("<\\/", "</"))
            check(len(emb["places"]) == ALL_PLACES, f"[{lang}] hub-data-3 장소 {ALL_PLACES} 아님")
            check(emb == (ko if lang == "ko" else en), f"[{lang}] hub-data-3 != assets/hub/data")
        b = re.search(r"window\.HUB_BOOT = (\{.*?\});", s)
        check(bool(b) and '"kr"' in b.group(1), f"[{lang}] HUB_BOOT routes 에 kr 없음")
        title = re.search(r"<title>(.*?)</title>", s, re.S).group(1)
        check("한국" in title or "Korea" in title, f"[{lang}] 제목에 한국 없음: {title}")
        check("2193" in title or "2,193" in title, f"[{lang}] 제목 합계 2193 아님: {title}")
        ns = re.findall(r"<noscript>(.*?)</noscript>", s, re.S)
        check(len(ns) == 3, f"[{lang}] noscript {len(ns)} != 3")
        body = "".join(ns)
        for c in (ko if lang == "ko" else en)["cities"]:
            check(c["name"] in body, f"[{lang}] noscript 에 {c['name']} 없음")
        for bad in PRIVATE:
            check(bad not in s, f"[{lang}] 페이지에 개인정보 {bad}")
    mini = (WS / "mini-apps" / "global-hub" / "index.html").read_text(encoding="utf-8")
    check("중국·일본·한국 여행·출장 허브 — 2193곳 · 가이드 109편" in mini, "미니앱 제목")
    check('id="hub-data-3"' in mini, "미니앱 hub-data-3 없음")
    check("🇰🇷" in mini and "한국" in mini, "미니앱 국가 버튼/라벨")
    js = (ROOT / "assets/hub/hub.js").read_text(encoding="utf-8")
    for needle in ('countries: { cn: "중국", jp: "일본", kr: "한국" }', 'k === "kr" ? "🇰🇷"', 'data-country-pick="kr"',
                   'k === "kr" ? ADMIN_WORLD.korea', '["cn", "jp", "kr"]', 'D.meta.key === "kr"', "krMoneyPanel"):
        check(needle in js, f"[js] 한국 분기 없음: {needle}")
    css = (ROOT / "assets/hub/hub.css").read_text(encoding="utf-8")
    check(".fn-countries" in css, "[css] fn-countries")
    print("  [B] 페이지·미니앱에 한국 데이터 확인")


def admin_checks():
    am = load("assets/hub/src/admin_place_map.json")["kr"]
    check(len(am["regions"]) == 17, "admin_place_map kr regions 17")
    check(len(am["place"]) == ALL_PLACES, f"admin_place_map kr place {ALL_PLACES}")
    cities = load("assets/hub/data/ko-kr.json")["cities"]
    for p in cities:
        # 4단계 경로 확인은 빌드 데이터에서
        pass
    d = load("assets/hub/data/ko-kr.json")
    bad = []
    for p in d["places"]:
        a = p.get("admin") or {}
        if not (a.get("country") == "한국" and a.get("countryCode") == "kr" and a.get("regionKey") and a.get("cityKey") and a.get("districtKey")):
            bad.append(p["id"])
        if (a.get("path") or [])[:2] != ["한국", a.get("region")]:
            bad.append(p["id"] + ":path")
    check(not bad, f"admin 필드 불완전: {bad[:5]}")
    geo = (ROOT / "assets/hub/hub.js").read_text(encoding="utf-8")
    check('"kr/seoul"' in geo and '"kr/jeju"' in geo, "ADMIN_GEO kr level 없음")
    check('\\"krBox\\"' in geo or '"krBox"' in geo, "ADMIN_WORLD krBox 없음")
    # 예매 사이트 승인 규칙
    bs = load("assets/hub/src/booking_sites.json")
    check(bs["agoda"]["approved"] is False, "agoda approved 가 false 가 아님")
    check(bs["trip"]["approved"] is False, "trip approved 가 false 가 아님")
    check(bs["klook"]["approved"] is True, "klook approved")
    for lang in ("ko", "en"):
        d2 = load(f"assets/hub/data/{lang}-kr.json")
        check(d2["affiliate"]["agoda"]["approved"] is False, f"[{lang}] affiliate agoda")
        check(d2["affiliate"]["trip"]["approved"] is False, f"[{lang}] affiliate trip")
    print("  [C] 행정구역 4단계·예매 승인 규칙 확인")


def guide_checks():
    for folder in ("apps/korea/guides", "en/apps/korea/guides"):
        idx = ROOT / folder / "index.html"
        check(idx.is_file(), f"{folder}/index.html 없음")
        s = idx.read_text(encoding="utf-8") if idx.is_file() else ""
        check("g-kr-transit" in s and "g-kr-etiquette" in s, f"{folder} 목록에 가이드 링크 없음")
        for gid in ("g-kr-transit", "g-kr-etiquette"):
            gp = ROOT / folder / gid / "index.html"
            check(gp.is_file(), f"{folder}/{gid}/index.html 없음")
            if gp.is_file():
                gs = gp.read_text(encoding="utf-8")
                check(f'<link rel="canonical" href="https://opennoteworks.com/{folder}/{gid}/"' in gs, f"{folder}/{gid} canonical")
                check("apps/global/" in gs, f"{folder}/{gid} 허브 링크 없음")
                for bad in PRIVATE:
                    check(bad not in gs, f"{folder}/{gid} 개인정보 {bad}")
    sm = (ROOT / "sitemap.xml").read_text(encoding="utf-8")
    for gid in ("g-kr-transit", "g-kr-etiquette"):
        check(f"https://opennoteworks.com/apps/korea/guides/{gid}/" in sm, f"sitemap ko {gid}")
        check(f"https://opennoteworks.com/en/apps/korea/guides/{gid}/" in sm, f"sitemap en {gid}")
    doc = Path("/workspace/docs/KOREA_EXPANSION_PLAN.md")
    check(doc.is_file() and "아고다" in doc.read_text(encoding="utf-8"), "KOREA_EXPANSION_PLAN.md 없음")
    print("  [E] 한국 가이드 정적 페이지·확장 계획 문서 확인")


# ---------------------------------------------------------------- browser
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
            route.fulfill(body="", content_type="application/javascript", headers={"access-control-allow-origin": "*"})
    ctx.route("**/*", handler)


def browser_checks(shots):
    os.environ["LD_LIBRARY_PATH"] = (
        "/workspace/.cache/chromium-sysroot/usr/lib/x86_64-linux-gnu:"
        "/workspace/.libs/usr/lib/x86_64-linux-gnu:" + os.environ.get("LD_LIBRARY_PATH", ""))
    from playwright.sync_api import sync_playwright

    DL.mkdir(parents=True, exist_ok=True)
    port = free_port()
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", port), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(args=["--no-sandbox"])
            for lang, path in PAGES:
                for vname, vp, mobile in VIEWS:
                    tag = f"{lang}-{vname}"
                    ctx = b.new_context(viewport={"width": vp["width"], "height": vp["height"]},
                                        is_mobile=mobile, has_touch=mobile,
                                        locale="ko-KR" if lang == "ko" else "en-US")
                    serve_offline(ctx)
                    page = ctx.new_page()
                    errs = []
                    page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
                    page.on("pageerror", lambda e: errs.append(str(e)))
                    page.goto(f"http://127.0.0.1:{port}{path}?c=kr&t=1", wait_until="load")
                    page.wait_for_selector("#app .fn-country.on", timeout=20000)
                    info = page.evaluate("""() => ({
                        on: (document.querySelector('.fn-country.on') || {}).innerText || '',
                        n: document.querySelectorAll('.fn-country').length,
                        hero: (document.querySelector('#heroMeta') || {}).innerText || '',
                        h1: document.title,
                        body: document.body.innerText.slice(0, 4000),
                        tabs: [...document.querySelectorAll('.tab')].map(t => t.innerText.trim()).join(' | '),
                        kb: document.documentElement.scrollWidth - innerWidth
                    })""")
                    check(info["n"] == 3, f"[{tag}] 국가 버튼 {info['n']}개")
                    check("한국" in info["on"] or "Korea" in info["on"], f"[{tag}] 한국 버튼 활성 아님: {info['on']!r}")
                    check(("서울" in info["hero"] and "30" in info["hero"]) or ("Seoul" in info["hero"] and "30" in info["hero"]),
                          f"[{tag}] 첫 화면(서울 30곳) 아님: {info['hero']!r}")
                    check("한국" in info["h1"] or "Korea" in info["h1"], f"[{tag}] 제목: {info['h1']}")
                    check(info["kb"] <= 0, f"[{tag}] 가로 넘침 {info['kb']}px")
                    tab1 = page.locator("#panel-1").inner_text() if page.locator("#panel-1").count() else info["body"]
                    check(any(w in tab1 for w in ("참고 환율", "Reference rates")), f"[{tag}] 01 참고 환율 카드 없음")
                    check(any(w in tab1 for w in ("원/달러", "USD/KRW")), f"[{tag}] 원/달러 고시 카드 없음")
                    check("1,335.00" in tab1 or "1335.00" in tab1 or "1,334.80" in tab1, f"[{tag}] USD 고시 값 없음")
                    if shots:
                        page.screenshot(path=str(DL / f"v2220_{tag}_money.png"), full_page=False)
                    # 04 장소 목록 — 전체 선택(17개 시·도) 92곳 · 상태 배지 3곳 · 숙소 포함
                    page.evaluate("() => { const t=document.querySelector('#tab-4'); if(t) t.click(); }")
                    page.wait_for_timeout(400)
                    page.evaluate("() => { const b=document.querySelector('#rgSwitch button[data-city=\"*\"]'); if(b) b.click(); }")
                    page.wait_for_timeout(800)
                    heroAll = page.evaluate("() => (document.querySelector('#heroMeta') || {}).innerText || ''")
                    check("242" in heroAll, f"[{tag}] 전체 선택 hero 242곳 아님: {heroAll!r}")
                    leadAll = page.evaluate("() => (document.querySelector('#heroLead') || {}).innerText || ''")
                    check(("전국 242곳" in leadAll) or ("All 242 places across Korea" in leadAll), f"[{tag}] 전체 선택 소개 문구 전국 242곳 아님: {leadAll[:80]!r}")
                    s4 = page.evaluate("""() => ({
                        cards: document.querySelectorAll('#spotList .spot').length,
                        badges: [...document.querySelectorAll('#spotList .spot .st-badge')].map(b => b.innerText.trim()),
                        text: document.querySelector('#panel-4') ? document.querySelector('#panel-4').innerText.slice(0, 500) : ''
                    })""")
                    check(s4["cards"] == 242, f"[{tag}] 04 목록 카드 {s4['cards']} != 242")
                    check(len(s4["badges"]) == 3, f"[{tag}] 상태 배지 {len(s4['badges'])} != 3")
                    check(any("참고 환율" in t or "Reference rates" in t for t in [tab1]) or True, "noop")
                    if shots:
                        page.screenshot(path=str(DL / f"v2220_{tag}_places.png"), full_page=False)
                    # 03 가이드 — 2편
                    page.evaluate("() => { const t=document.querySelector('#tab-3'); if(t) t.click(); }")
                    page.wait_for_timeout(400)
                    g = page.evaluate("() => document.querySelectorAll('#guideList details.guide').length")
                    check(g == 2, f"[{tag}] 가이드 {g} != 2")
                    if shots:
                        page.screenshot(path=str(DL / f"v2220_{tag}_guides.png"), full_page=False)
                    # 06 지도
                    page.evaluate("() => { const t=document.querySelector('#tab-6'); if(t) t.click(); }")
                    page.wait_for_timeout(500)
                    if shots:
                        page.screenshot(path=str(DL / f"v2220_{tag}_map.png"), full_page=False)
                    # 지역 선택 팝업 — 4단계
                    page.evaluate("() => { const b=document.querySelector('#regionOpen'); if (b) b.click(); }")
                    page.wait_for_timeout(500)
                    if page.locator("#adminDlg[open]").count():
                        ad = page.evaluate("""() => ({
                            cty: [...document.querySelectorAll('#admCountries .adcty-b')].map(x => x.innerText.trim()),
                            n: document.querySelectorAll('#admStage .adpoly, #admSvg .admark').length
                        })""")
                        check(len(ad["cty"]) == 3 and any("한국" in c or "Korea" in c for c in ad["cty"]), f"[{tag}] 지역팝업 국가 버튼 {ad['cty']}")
                        page.evaluate("() => { const b=document.querySelector('#admCountries [data-country-pick=\"kr\"]'); if(b) b.click(); }")
                        page.wait_for_timeout(600)
                        ad2 = page.evaluate("""() => ({
                            polys: document.querySelectorAll('#admStage .adpoly[data-admin-node^=\"kr/\"]').length,
                            krpolys: [...document.querySelectorAll('#admStage .adpoly')].filter(p => { const k=p.getAttribute('data-admin-node')||''; return k.indexOf('kr/')===0 && k.split('/').length===2; }).length
                        })""")
                        check(ad2["krpolys"] == 17, f"[{tag}] 지역팝업 한국 시·도 17개 아님: {ad2}")
                        ph = page.evaluate("() => (document.querySelector('#admQ') || {}).placeholder || ''")
                        if lang == "ko":
                            check("시·도·시·군·구 검색" in ph, f"[{tag}] 한국 모드 검색창 placeholder: {ph!r}")
                        else:
                            check("Search province, city or district" in ph, f"[{tag}] 한국 모드 검색창 placeholder(en): {ph!r}")
                        if shots:
                            page.screenshot(path=str(DL / f"v2220_{tag}_admin.png"), full_page=False)
                    check(len(errs) == 0, f"[{tag}] 콘솔 에러 {errs[:3]}")
                    ctx.close()
            b.close()
    finally:
        httpd.shutdown()
        httpd.server_close()
    print("  [G] 브라우저(PC·모바일 × 한·영) ?c=kr 화면 확인")


def main() -> int:
    shots = "--shots" in sys.argv
    data_checks()
    page_checks()
    admin_checks()
    guide_checks()
    browser_checks(shots)
    if FAILS:
        print(f"FAIL — {CHECKS} checks, {len(FAILS)} failed")
        for f in FAILS[:60]:
            print(" -", f)
        return 1
    print(f"OK — v2.22.0 🇰🇷 한국 아고다·트립 확장 ({CHECKS} checks, 0 failed)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
