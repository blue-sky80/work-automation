#!/usr/bin/env python3
"""필드노트 v2.24.0 — 국가/지역별 분할 로딩(Lazy Loading) 구조 검증.

사용자 지시: `[#40069] ⚡ 지역별 분할 로딩 구조부터 잡기`

구조(사이트):
  · 가벼운 공통 쉘 apps/global/index.html · en/apps/global/index.html — 나라별 장소 JSON 을 인라인하지 않는다.
  · 쉘에 인라인하는 hub-meta = 세 나라 건수·도시·청크 주소 + «행정구역 인덱스»(지역 선택 팝업용).
  · 나라별 장소 JSON 청크 = assets/hub/data/<lang>-<cc>.json (build_hub_data.py 산출물 그대로, ?v=sha1[:8]).
  · hub.js: 첫 진입은 ?c= 나라(없으면 기본 cn) 하나만 fetch → 메모리 캐시(STORE) · 진행 중 Promise 중복 방지(INFLIGHT).
    다른 나라는 국가 칩 · 지역 선택 팝업 저장 때 그때 fetch. 로딩 상태(aria-busy·#hubStatus) · 실패 시 «다시 시도».
  · 미니앱(통합 global-hub)은 지금처럼 hub-data 3개를 인라인 — 오프라인 100% 호환.

검사 항목
  A. 정적: 사이트 페이지에 나라 JSON 인라인 없음(가벼운 쉘) · hub-meta 건수/도시/청크 = 소스 · 청크 파일 = 소스 ·
     행정구역 인덱스가 소스의 모든 장소/지역/도시/구역과 일치 · noscript·sitemap·정적 가이드 유지 ·
     미니앱 인라인 3종 유지(오프라인) · 개인정보 0건 · 공개 금지어 0건 · 쉘 용량(Before 대비).
  B. 브라우저 첫 진입: cn 1개 청크만 요청(jp·kr 0) · 시안 356 → 전체 도시 943 · 제목 합계 2,322/109 ·
     국가 전환 jp(1,008)·kr(371) fetch 1회씩 + 캐시 왕복 추가 요청 0건 · 건수 정확.
  C. 딥링크 ?c=cn/jp/kr: 그 나라 청크 1개만 요청 · 그 나라 첫 화면 · 합계 2,322 표시.
  D. 로딩 상태(지연 응답 중 #hubStatus · aria-busy · .loading) · 전환 실패 안내 + «다시 시도» 복구 ·
     첫 진입 실패 화면 + «다시 시도» 복구.
  E. 행정구역 인덱스: 다른 나라 청크 없이 지역 선택 팝업(세계 지도 3개국 · 전국 검색 1,008곳) → 저장 때 그 나라 청크 fetch·전환.
  F. 기존 기능: 04 전체/장소검색 칩 · 🔎 검색 · 상세 팝업 · 추천(함께 가면 좋은 곳) · 05 코스 플래너 · 06 동선 지도.
  G. PC(1440)·모바일(390) × 한·영: 콘솔 에러 0 · 가로 넘침 0 · 스크린샷(--shots → /workspace/downloads/v2240_*.png).

    python3 tests/hub_v2240_lazy_load_check.py
    python3 tests/hub_v2240_lazy_load_check.py --shots
"""
from __future__ import annotations

import functools
import gzip
import hashlib
import html as html_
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
VIEWS = [("PC", {"width": 1440, "height": 900}, False), ("M", {"width": 390, "height": 844}, True)]
COUNTRIES = ("cn", "jp", "kr")
EXPECT_PLACES = {"cn": 943, "jp": 1008, "kr": 371}
EXPECT_GUIDES = {"cn": 93, "jp": 14, "kr": 2}
EXPECT_TOTAL = (2322, 109)
FIRST_CITY = {"cn": ("xian", 356), "jp": ("kg", 1008), "kr": ("seoul", 159)}
PRIVATE = ["신동만", "3006-0247", "30060247", "1980-10-29", "19801029", "hermetic1980", "lfinkl00", "shindongman"]
BANNED = re.compile(r"트립닷컴|Trip\.com|trip\.com|아고다|(?<![A-Za-z])Agoda(?![A-Za-z])|승인 전까지 숨김|hidden until approval", re.I)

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


def sha0(s: str) -> str:
    return hashlib.sha1(s.encode("utf-8")).hexdigest()[:10]


# ---------------------------------------------------------------- A. 정적
def static_checks():
    big_chunk = 0
    for lang, route in PAGES:
        p = ROOT / (route.strip("/") + "/index.html")
        s = p.read_text(encoding="utf-8")
        rawb = p.read_bytes()
        raw = len(rawb)
        gz = len(gzip.compress(rawb, 6))
        d = {cc: load(f"assets/hub/data/{lang}-{cc}.json") for cc in COUNTRIES}
        # 1) 가벼운 쉘 — 나라 JSON 인라인 없음
        check('id="hub-data"' not in s and 'id="hub-data-2"' not in s and 'id="hub-data-3"' not in s,
              f"[{lang}] 사이트 페이지에 나라 JSON 이 인라인돼 있음")
        check(rawb.index(b'<script id="hub-meta"') < rawb.index(b"window.HUB_BOOT"), f"[{lang}] hub-meta 가 부트보다 뒤")
        # 2) hub-meta
        m = re.search(r'<script id="hub-meta" type="application/json">(.*?)</script>', s, re.S)
        check(bool(m), f"[{lang}] hub-meta 없음")
        if not m:
            continue
        meta = json.loads(m.group(1).replace("<\\/", "</"))
        check(meta.get("lazy") is True and meta.get("lang") == lang, f"[{lang}] meta lazy/lang")
        check(meta["total"] == {"places": EXPECT_TOTAL[0], "guides": EXPECT_TOTAL[1]}, f"[{lang}] meta 합계 {meta.get('total')}")
        boot = json.loads(re.search(r"window\.HUB_BOOT = (\{.*?\});", s).group(1))
        check(boot.get("lazy") is True, f"[{lang}] HUB_BOOT.lazy")
        check(set(boot.get("chunks") or {}) == set(COUNTRIES), f"[{lang}] HUB_BOOT.chunks {boot.get('chunks')}")
        for cc in COUNTRIES:
            mc = meta["countries"][cc]
            dd = d[cc]
            check(mc["places"] == EXPECT_PLACES[cc] == len(dd["places"]), f"[{lang}] meta {cc} 장소 {mc.get('places')}")
            check(mc["guides"] == EXPECT_GUIDES[cc] == len(dd["guides"]), f"[{lang}] meta {cc} 가이드 {mc.get('guides')}")
            check(mc["flag"] == dd["meta"]["flag"] and mc["name"] == dd["meta"]["name"], f"[{lang}] meta {cc} 이름/깃발")
            want_cities = [[c["key"], c["name"], sum(1 for x in dd["places"] if x.get("city") == c["key"])] for c in dd["cities"]]
            got_cities = [[c["key"], c["name"], c["places"]] for c in mc["cities"]]
            check(got_cities == want_cities, f"[{lang}] meta {cc} 도시 목록/건수")
            url = mc["chunk"]
            check(url == (boot["chunks"][cc]), f"[{lang}] meta/boot {cc} 청크 주소 다름")
            check(url.startswith(f"/assets/hub/data/{lang}-{cc}.json?v="), f"[{lang}] {cc} 청크 주소 {url}")
            fp = ROOT / url.split("?", 1)[0].lstrip("/")
            check(fp.is_file(), f"[{lang}] {cc} 청크 파일 없음 {fp}")
            if fp.is_file():
                rawc = fp.read_bytes()
                big_chunk += len(rawc) if cc == "cn" else 0
                check(json.loads(rawc.decode("utf-8")) == dd, f"[{lang}] {cc} 청크 != assets/hub/data (내용 변질)")
                check(url.endswith("?v=" + hashlib.sha1(rawc).hexdigest()[:8]), f"[{lang}] {cc} 청크 ?v= 버전")
        # 3) 행정구역 인덱스 = 소스의 모든 장소·지역·도시·구역
        for cc in COUNTRIES:
            adm = meta["admin"][cc]
            dd = d[cc]
            check(len(adm["places"]) == len(dd["places"]), f"[{lang}] admin index {cc} 장소 수")
            check(adm["cities"] == [[c["key"], c["name"]] for c in dd["cities"]], f"[{lang}] admin index {cc} 도시 목록")
            bad = 0
            want_regions, want_cities_n, want_districts = set(), set(), set()
            for pl in dd["places"]:
                a = pl["admin"]
                rk, ck, dk = a["regionKey"], a["cityKey"], a["districtKey"]
                want_regions.add(rk); want_cities_n.add((rk, ck)); want_districts.add((rk, ck, dk))
                rec = adm["places"].get(pl["id"])
                if rec != [rk, ck, dk, pl["name"]]:
                    bad += 1
                    continue
                r = adm["regions"][rk]
                c = r["c"][ck]
                dd_ = c["d"][dk]
                if (r["t"] != a["adminType"] or r["l"] != [a["region"], a["regionLocal"]]
                        or c["l"] != [a["city"], a["cityLocal"]] or dd_ != [a["district"], a["districtLocal"]]):
                    bad += 1
            check(bad == 0, f"[{lang}] admin index {cc} 소스와 불일치 {bad}건")
            check(len(adm["regions"]) == len(want_regions), f"[{lang}] admin index {cc} 지역 수")
            check(sum(len(r["c"]) for r in adm["regions"].values()) == len(want_cities_n), f"[{lang}] admin index {cc} 도시 수")
            check(sum(len(c["d"]) for r in adm["regions"].values() for c in r["c"].values()) == len(want_districts),
                  f"[{lang}] admin index {cc} 구역 수")
        meta_gz = len(gzip.compress(m.group(1).encode("utf-8"), 6))
        check(meta_gz < 100_000, f"[{lang}] hub-meta gzip {meta_gz} — 행정 인덱스가 너무 큼")
        # 4) 쉘 용량 — 이전(국가 3개 인라인) 대비 크게 가벼움
        check(raw < 900_000, f"[{lang}] 쉘 원본 {raw} — 인라인 데이터가 남았나")
        check(gz < 300_000, f"[{lang}] 쉘 gzip {gz} — 너무 무거움")
        check(big_chunk > raw * 2, f"[{lang}] cn 청크({big_chunk}B)가 쉘({raw}B)보다 크지 않음 — 분할 아님")
        # 5) noscript 색인 유지 (자바스크립트 없이도 도시 건수·가이드 링크)
        ns = re.findall(r"<noscript>(.*?)</noscript>", s, re.S)
        check(len(ns) == 3, f"[{lang}] noscript {len(ns)} != 3")
        body = html_.unescape("".join(ns))
        unit = " places" if lang == "en" else "곳"
        for cc in COUNTRIES:
            for c in d[cc]["cities"][:4]:
                cnt = sum(1 for x in d[cc]["places"] if x.get("city") == c["key"])
                check(f"{cnt:,}{unit}" in body and c["name"] in body, f"[{lang}] noscript 도시 {c['key']}")
            g0 = d[cc]["guides"][0]
            check(g0["page"] in body, f"[{lang}] noscript 가이드 링크 {g0['id']}")
        # 6) 개인정보 0건 · 공개 금지어 0건 (쉘·메타·청크)
        for bad_s in PRIVATE:
            check(bad_s not in s, f"[{lang}] 페이지에 개인정보 {bad_s}")
            for cc in COUNTRIES:
                check(bad_s not in json.dumps(d[cc], ensure_ascii=False), f"[{lang}/{cc}] 청크에 개인정보 {bad_s}")
        check(not BANNED.search(m.group(1)), f"[{lang}] hub-meta 에 금지어")
        # v2.23.0 에서 공개 문구를 정리한 한국(kr) 데이터는 0건 유지. cn·jp 원문 문구는 이번 작업에서 100% 무변경(소스와 동일성은 위에서 확인).
        hits = [x["id"] for x in d["kr"]["places"] if BANNED.search(json.dumps({k: v for k, v in x.items() if k != "tags"}, ensure_ascii=False))]
        check(not hits, f"[{lang}/kr] 공개 문구 금지어 {hits[:4]}")
        for cc in COUNTRIES:
            bs = d[cc]["affiliate"]
            check(bs["agoda"]["approved"] is False and bs["trip"]["approved"] is False and bs["klook"]["approved"] is True,
                  f"[{lang}/{cc}] 예매 승인 규칙 변경됨")
    # 7) 사이트맵·정적 가이드 유지
    sm = (ROOT / "sitemap.xml").read_text(encoding="utf-8")
    check("https://opennoteworks.com/apps/global/" in sm and "https://opennoteworks.com/en/apps/global/" in sm, "사이트맵 허브 주소")
    check((ROOT / "apps/china/xian-shanghai/guides/g-air-quality/index.html").is_file(), "정적 가이드 페이지 유지")
    # 8) 통합 미니앱 — 인라인 3종 유지(오프라인 100%)
    mini = WS / "mini-apps/global-hub/index.html"
    check(mini.is_file(), "미니앱 페이지 없음")
    if mini.is_file():
        ms = mini.read_text(encoding="utf-8")
        for sid in ("hub-data", "hub-data-2", "hub-data-3"):
            check(f'id="{sid}"' in ms, f"미니앱 {sid} 인라인 없음")
        check('id="hub-meta"' not in ms, "미니앱에 hub-meta 가 섞임")
        mb = json.loads(re.search(r"window\.HUB_BOOT = (\{.*?\});", ms).group(1))
        check(mb.get("offline") is True and "chunks" not in mb and not mb.get("lazy"), "미니앱 BOOT 이 지연 로딩으로 바뀜")
        check("hub.js?v=" not in ms, "미니앱이 바깥 hub.js 를 부름")
        check(len(re.findall(r'<script[^>]+src="https?://', ms)) == 0, "미니앱에 바깥 스크립트")
    # 9) 엔진·스타일 구조물
    js = (ROOT / "assets/hub/hub.js").read_text(encoding="utf-8")
    for needle in ("function loadCountry", "INFLIGHT[cc]", "function chunkUrl", "function showHubBootError", "showHubStatusError",
                   'data-hub-retry-country', "window.HUB_LAZY", "function adminIndexDataset", "function startHubLoad",
                   "function bootWith", "chunkUrl(want)"):
        check(needle in js, f"[js] {needle} 없음")
    css = (ROOT / "assets/hub/hub.css").read_text(encoding="utf-8")
    for needle in (".hubboot", ".hubload-sp", ".hubstatus", ".hubstatus-err", ".fn-country.loading", "@keyframes hubspin"):
        check(needle in css, f"[css] {needle} 없음")
    bpages = (ROOT / "scripts/build_hub_pages.py").read_text(encoding="utf-8")
    for needle in ("def chunk_info", "def admin_index", "def hub_meta", 'id="hub-meta"', 'b["lazy"] = True', 'b["chunks"]'):
        check(needle in bpages, f"[build_hub_pages] {needle} 없음")
    print("  [A] 정적: 가벼운 쉘 · hub-meta/청크/행정 인덱스 = 소스 · noscript·가이드·미니앱 인라인 유지")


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


def offline_external(ctx):
    """바깥(광고·평점 API) 요청은 빈 응답으로 — 로컬만 실제로 내려준다(기존 검사들과 같은 조건)."""
    def handler(route):
        u = route.request.url
        if "127.0.0.1" in u:
            route.continue_()
        else:
            route.fulfill(body="", content_type="application/javascript", headers={"access-control-allow-origin": "*"})
    ctx.route("**/*", handler)


def chunk_reqs(reqs: list[str]) -> list[str]:
    return [u.split("127.0.0.1", 1)[-1].split("/", 1)[-1] for u in reqs if "/assets/hub/data/" in u]


def page_info(page):
    return page.evaluate("""() => ({
        country: document.documentElement.getAttribute('data-country'),
        bodyCountry: document.body.getAttribute('data-country'),
        on: (document.querySelector('.fn-country.on') || {}).getAttribute ? document.querySelector('.fn-country.on').getAttribute('data-country') : '',
        hero: (document.querySelector('#heroMeta') || {}).innerText || '',
        spots: document.querySelectorAll('#spotList .spot').length,
        title: document.title,
        loaded: window.HUB_LAZY ? window.HUB_LAZY.loaded().sort() : [],
        pending: window.HUB_LAZY ? window.HUB_LAZY.pending() : [],
        metaTotal: window.HUB_LAZY && window.HUB_LAZY.meta() ? window.HUB_LAZY.meta().total : null,
        overflow: document.documentElement.scrollWidth - innerWidth,
        status: document.querySelector('#hubStatus') ? {hidden: document.querySelector('#hubStatus').hidden, text: document.querySelector('#hubStatus').innerText.trim(), cls: document.querySelector('#hubStatus').className} : null
    })""")


def wait_boot(page):
    page.wait_for_selector("#app .fn-country.on", timeout=25000)
    page.wait_for_selector("#spotList .spot", state="attached", timeout=25000)
    page.wait_for_timeout(350)


def main_flow(b, base, lang, path, vname, vp, mobile, shots):
    tag = f"{lang}-{vname}"
    ctx = b.new_context(viewport=vp, is_mobile=mobile, has_touch=mobile, locale="ko-KR" if lang == "ko" else "en-US")
    offline_external(ctx)
    page = ctx.new_page()
    errs: list[str] = []
    reqs: list[str] = []
    page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("request", lambda r: reqs.append(r.url))

    # B. 첫 진입 — 기본 나라(중국) 청크 1개만
    page.goto(base + path, wait_until="load")
    wait_boot(page)
    cr = chunk_reqs(reqs)
    check(len(cr) == 1 and f"{lang}-cn.json" in cr[0], f"[{tag}] 첫 진입 청크 요청 {cr}")
    check(not any("jp.json" in u or "kr.json" in u for u in cr), f"[{tag}] 첫 진입에 비선택 국가 청크 로드됨 {cr}")
    i = page_info(page)
    check(i["country"] == "cn" and i["on"] == "cn" and i["bodyCountry"] == "cn", f"[{tag}] 첫 나라 중국 아님 {i['country']}")
    check("356" in i["hero"], f"[{tag}] 첫 화면 시안 356곳 아님 {i['hero']!r}")
    check(i["spots"] == FIRST_CITY["cn"][1] == 356, f"[{tag}] 첫 목록 카드 {i['spots']} != 356")
    check(i["loaded"] == ["cn"] and i["pending"] == [], f"[{tag}] 캐시 상태 {i['loaded']} / {i['pending']}")
    check(i["metaTotal"] == {"places": 2322, "guides": 109}, f"[{tag}] 메타 합계 {i['metaTotal']}")
    check("2,322" in i["title"] and "109" in i["title"], f"[{tag}] 제목 합계 {i['title']!r}")
    check(i["overflow"] <= 0, f"[{tag}] 첫 화면 가로 넘침 {i['overflow']}")
    if shots:
        page.screenshot(path=str(DL / f"v2240_{tag}_cn.png"), full_page=False)

    # 전체 도시 선택 → 중국 전체 943곳 정확
    page.evaluate("() => { const b = document.querySelector('#rgSwitch [data-city=\"*\"]'); if (b) b.click(); }")
    page.wait_for_timeout(500)
    i = page_info(page)
    check(i["spots"] == 943 and "943" in i["hero"], f"[{tag}] 전체 도시 943곳 아님 spots={i['spots']} hero={i['hero']!r}")

    # 국가 전환 jp — 그때 1회 fetch
    page.click('.fn-countries [data-country="jp"]')
    page.wait_for_selector('.fn-country.on[data-country="jp"]', timeout=25000)
    page.wait_for_selector("#spotList .spot", state="attached", timeout=25000)
    page.wait_for_timeout(450)
    cr = chunk_reqs(reqs)
    jp_r = [u for u in cr if f"{lang}-jp.json" in u]
    check(len(jp_r) == 1 and len([u for u in cr if f"{lang}-kr.json" in u]) == 0, f"[{tag}] jp 전환 청크 요청 {cr}")
    i = page_info(page)
    check(i["country"] == "jp" and i["on"] == "jp", f"[{tag}] jp 전환 실패 {i['country']}")
    check("1,008" in i["hero"] and i["spots"] == 1008, f"[{tag}] jp 1,008곳 아님 spots={i['spots']} hero={i['hero']!r}")
    check(i["loaded"] == ["cn", "jp"] and i["pending"] == [], f"[{tag}] jp 캐시 {i['loaded']}")
    check("c=jp" in page.url, f"[{tag}] 주소에 c=jp 없음 {page.url}")
    if shots:
        page.screenshot(path=str(DL / f"v2240_{tag}_jp.png"), full_page=False)

    # 왕복 캐시 — 다시 cn·jp 를 눌러도 추가 요청 0건
    page.click('.fn-countries [data-country="cn"]')
    page.wait_for_selector('.fn-country.on[data-country="cn"]', timeout=15000)
    page.wait_for_timeout(450)
    i = page_info(page)
    check(i["country"] == "cn" and i["spots"] == 943, f"[{tag}] jp→cn 캐시 전환 {i['country']} {i['spots']}")
    page.click('.fn-countries [data-country="jp"]')
    page.wait_for_selector('.fn-country.on[data-country="jp"]', timeout=15000)
    page.wait_for_timeout(350)
    cr = chunk_reqs(reqs)
    check(len(cr) == 2, f"[{tag}] 왕복 뒤 중복 fetch 발생 {cr}")
    i = page_info(page)
    check(i["country"] == "jp" and i["spots"] == 1008, f"[{tag}] jp 재전환 {i['country']} {i['spots']}")

    # kr — 세 번째 나라도 fetch 1회 · 371곳(서울 159)
    page.click('.fn-countries [data-country="kr"]')
    page.wait_for_selector('.fn-country.on[data-country="kr"]', timeout=25000)
    page.wait_for_selector("#spotList .spot", state="attached", timeout=25000)
    page.wait_for_timeout(450)
    cr = chunk_reqs(reqs)
    check(len([u for u in cr if f"{lang}-kr.json" in u]) == 1 and len(cr) == 3, f"[{tag}] kr 청크 요청 {cr}")
    i = page_info(page)
    check(i["country"] == "kr" and i["spots"] == 159 and "159" in i["hero"],
          f"[{tag}] kr 서울 159곳 아님 spots={i['spots']} hero={i['hero']!r}")
    page.evaluate("() => { const b = document.querySelector('#rgSwitch [data-city=\"*\"]'); if (b) b.click(); }")
    page.wait_for_timeout(450)
    i = page_info(page)
    check(i["spots"] == 371 and "371" in i["hero"], f"[{tag}] kr 전체 371곳 아님 spots={i['spots']}")
    check(i["loaded"] == ["cn", "jp", "kr"], f"[{tag}] 세 나라 캐시 {i['loaded']}")
    check(i["overflow"] <= 0, f"[{tag}] kr 화면 가로 넘침 {i['overflow']}")

    # F. 기존 기능 — ?r=xian&t=4 로 시안 화면에서 검색·상세·추천·코스·지도
    page.goto(base + path + "?r=xian&t=4&v=2", wait_until="load")
    wait_boot(page)
    check(page.evaluate("() => !!document.querySelector('#qScope04') && document.querySelector('#panel-4').classList.contains('on') !== false")
          or page.evaluate("() => !!document.querySelector('#qScope04 .qchip')"), f"[{tag}] 04 전체/장소검색 칩 없음")
    qtxt = page.evaluate("() => (document.querySelector('#qScope04') || {}).innerText || ''")
    check(("전체" in qtxt) if lang == "ko" else ("All" in qtxt), f"[{tag}] 검색 범위 전체 칩 {qtxt!r}")
    term = "병마용" if lang == "ko" else "Terracotta"
    page.click("#fabSearch")
    page.wait_for_timeout(200)
    page.fill("#search", term)
    page.wait_for_timeout(420)
    rows = page.evaluate("() => [...document.querySelectorAll('#qResults .qrow')].map(r => r.innerText.replace(/\\s+/g,' ').trim())")
    check(len(rows) > 0 and any(term.lower() in r.lower() for r in rows), f"[{tag}] 검색 결과 없음 {term!r} {rows[:2]}")
    if shots and vname == "M" and lang == "ko":
        page.screenshot(path=str(DL / "v2240_ko-M_search.png"), full_page=False)
    page.click("#qClose")
    page.wait_for_timeout(200)
    # 상세 팝업 + 추천
    page.evaluate("() => { const b = document.querySelector('#spotList .spot [data-open]'); if (b) b.click(); }")
    page.wait_for_selector("#placeDlg[open]", timeout=8000)
    page.wait_for_timeout(350)
    det = page.evaluate("""() => ({
        h3: (document.querySelector('#placeDlg h3') || {}).innerText || '',
        recs: document.querySelectorAll('#placeRecs .rec').length,
        recBtn: document.querySelectorAll('#placeRecs [data-recsel]').length,
        txt: (document.querySelector('#placeDlgBody') || {}).innerText || ''
    })""")
    check(len(det["h3"].strip()) > 0 and det["recs"] >= 2 and det["recBtn"] >= 2,
          f"[{tag}] 상세/추천 {det['h3']!r} recs={det['recs']} btns={det['recBtn']}")
    if shots and vname == "M" and lang == "ko":
        page.screenshot(path=str(DL / "v2240_ko-M_detail_recs.png"), full_page=False)
    page.keyboard.press("Escape")
    page.wait_for_timeout(250)
    # 05 코스 플래너
    page.click("#tab-5")
    page.wait_for_timeout(400)
    pl = page.evaluate("""() => ({on: (document.querySelector('#tab-5') || {}).getAttribute('aria-selected'), len: (document.querySelector('#panel-5') || {}).innerText.length || 0, seg: document.querySelectorAll('#panel-5 .btn, #panel-5 button').length})""")
    check(pl["on"] == "true" and pl["len"] > 150 and pl["seg"] > 3, f"[{tag}] 코스 플래너 {pl}")
    # 06 동선 지도 — 핀·칩 렌더
    page.click("#tab-6")
    page.wait_for_timeout(650)
    mp = page.evaluate("""() => ({pins: document.querySelectorAll('#mpStage .pin').length, chips: document.querySelectorAll('#mpChips .mpchip, #mpChips button').length, stage: !!document.querySelector('#mpStage')})""")
    check(mp["stage"] and mp["pins"] > 0, f"[{tag}] 동선 지도 핀 없음 {mp}")
    if shots and vname == "M" and lang == "ko":
        page.screenshot(path=str(DL / "v2240_ko-M_map.png"), full_page=False)
    check(not errs, f"[{tag}] 콘솔 에러 {errs[:3]}")
    page.evaluate("() => window.scrollTo(0, 0)")
    ctx.close()
    return len(chunk_reqs(reqs))


def deep_link_checks(b, base, shots):
    for lang, path in PAGES:
        for cc in COUNTRIES:
            ctx = b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True,
                                locale="ko-KR" if lang == "ko" else "en-US")
            offline_external(ctx)
            page = ctx.new_page()
            errs: list[str] = []
            reqs: list[str] = []
            page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: errs.append(str(e)))
            page.on("request", lambda r: reqs.append(r.url))
            page.goto(f"{base}{path}?c={cc}&t=4&v=2", wait_until="load")
            wait_boot(page)
            cr = chunk_reqs(reqs)
            check(len(cr) == 1 and f"{lang}-{cc}.json" in cr[0], f"[{lang}?c={cc}] 딥링크 청크 요청 {cr}")
            i = page_info(page)
            city, n0 = FIRST_CITY[cc]
            check(i["country"] == cc and i["on"] == cc and i["loaded"] == [cc], f"[{lang}?c={cc}] 첫 화면 {i['country']} loaded={i['loaded']}")
            check(i["spots"] == n0 and f"{n0:,}" in i["hero"], f"[{lang}?c={cc}] 첫 도시 {n0}곳 아님 spots={i['spots']} hero={i['hero']!r}")
            check("2,322" in i["title"], f"[{lang}?c={cc}] 제목 합계 {i['title']!r}")
            if cc == "kr":
                check(cc == "kr" and (("원" in i["hero"]) or ("KRW" in i["hero"])), f"[{lang}?c=kr] 원화 표시 {i['hero']!r}")
                page.evaluate("() => { const b = document.querySelector('#rgSwitch [data-city=\"*\"]'); if (b) b.click(); }")
                page.wait_for_timeout(450)
                i2 = page_info(page)
                check(i2["spots"] == 371, f"[{lang}?c=kr] 전체 371곳 {i2['spots']}")
            if cc == "cn":
                page.evaluate("() => { const b = document.querySelector('#rgSwitch [data-city=\"*\"]'); if (b) b.click(); }")
                page.wait_for_timeout(450)
                check(page_info(page)["spots"] == 943, f"[{lang}?c=cn] 전체 943곳")
            check(not errs, f"[{lang}?c={cc}] 콘솔 에러 {errs[:2]}")
            if shots and lang == "ko" and cc == "kr":
                page.screenshot(path=str(DL / "v2240_ko-M_kr_deeplink.png"), full_page=False)
            ctx.close()
    print("  [C] 딥링크 ?c=cn/jp/kr — 그 나라 청크 1개만 · 그 나라 첫 화면 · 합계 2,322")


def loading_and_error_checks(b, base, shots):
    lang = "ko"
    # D-1. 로딩 상태 — jp 청크 응답을 붙잡아 두고 상태줄·aria-busy 확인
    ctx = b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, locale="ko-KR")
    def router(route):
        u = route.request.url
        if "127.0.0.1" not in u:
            return route.fulfill(body="", content_type="application/javascript", headers={"access-control-allow-origin": "*"})
        if "-jp.json" in u:
            held["route"] = route      # 응답을 잠시 붙잡는다
            return
        return route.continue_()
    ctx.route("**/*", router)
    page = ctx.new_page()
    errs = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    reqs = []
    page.on("request", lambda r: reqs.append(r.url))
    held = {}
    try:
        page.goto(base + "/apps/global/", wait_until="load")
        wait_boot(page)
        page.click('.fn-countries [data-country="jp"]')
        page.wait_for_timeout(180)
        st = page_info(page)
        stt = st["status"] or {}
        busy = page.evaluate("() => { const b = document.querySelector('.fn-countries [data-country=\"jp\"]'); return b ? {cls: b.className, ab: b.getAttribute('aria-busy')} : null; }")
        check(stt.get("hidden") is False and "일본" in (stt.get("text") or "") and "불러오는 중" in (stt.get("text") or ""),
              f"[D1] 전환 로딩 상태줄 {stt}")
        check(busy and "loading" in busy["cls"] and busy["ab"] == "true", f"[D1] 국가 칩 로딩 표시 {busy}")
        check(st["country"] == "cn", f"[D1] 로딩 중 화면이 먼저 바뀜 {st['country']}")
        if shots:
            page.screenshot(path=str(DL / "v2240_ko-M_loading.png"), full_page=False)
        check("route" in held, "[D1] jp 청크 요청이 붙잡히지 않음")
        if "route" in held:
            held["route"].continue_()
        page.wait_for_selector('.fn-country.on[data-country="jp"]', timeout=25000)
        page.wait_for_timeout(450)
        st = page_info(page)
        stt = st["status"] or {}
        check(st["country"] == "jp" and stt.get("hidden") is True, f"[D1] 로딩 끝 뒤 상태 {st['country']} {stt}")
        busy2 = page.evaluate("() => (document.querySelector('.fn-countries [data-country=\"jp\"]') || {}).className || ''")
        check("on" in busy2 and "loading" not in busy2, f"[D1] 전환 뒤 칩 상태 {busy2}")
    except Exception as ex:  # noqa: BLE001
        FAILS.append(f"[D1] 로딩 상태 검사 예외: {ex}")
        if "route" in held:
            try:
                held["route"].continue_()
            except Exception:
                pass
    check(not [e for e in errs if "pageerror" in str(e)], f"[D1] 페이지 에러 {errs[:2]}")
    ctx.close()

    # D-2. 전환 실패 안내 + «다시 시도» 복구
    ctx = b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, locale="ko-KR")
    state = {"fail": True}
    def router2(route):
        u = route.request.url
        if "127.0.0.1" not in u:
            return route.fulfill(body="", content_type="application/javascript", headers={"access-control-allow-origin": "*"})
        if "-jp.json" in u and state["fail"]:
            state["fail"] = False
            return route.abort()
        return route.continue_()
    ctx.route("**/*", router2)
    page = ctx.new_page()
    errs = []
    page.on("pageerror", lambda e: errs.append("pageerror:" + str(e)))
    reqs = []
    page.on("request", lambda r: reqs.append(r.url))
    page.goto(base + "/apps/global/", wait_until="load")
    wait_boot(page)
    page.click('.fn-countries [data-country="jp"]')
    page.wait_for_selector("#hubStatus:not([hidden]) .hubretry", timeout=15000)
    st = page_info(page)
    stt = st["status"] or {}
    check("일본" in (stt.get("text") or "") and "다시 시도" in (stt.get("text") or ""), f"[D2] 실패 안내 문구 {stt}")
    check("hubstatus-err" in (stt.get("cls") or ""), f"[D2] 실패 스타일 {stt.get('cls')}")
    check(st["country"] == "cn" and st["loaded"] == ["cn"], f"[D2] 실패 뒤에도 원래 화면 유지 {st['country']} {st['loaded']}")
    busy = page.evaluate("() => (document.querySelector('.fn-countries [data-country=\"jp\"]') || {}).className || ''")
    check("loading" not in busy, f"[D2] 실패 뒤 로딩 표시 남음 {busy}")
    if shots:
        page.screenshot(path=str(DL / "v2240_ko-M_switch_error.png"), full_page=False)
    page.click("#hubStatus .hubretry")
    page.wait_for_selector('.fn-country.on[data-country="jp"]', timeout=25000)
    page.wait_for_timeout(450)
    st = page_info(page)
    check(st["country"] == "jp" and st["spots"] == 1008 and st["status"]["hidden"] is True, f"[D2] 다시 시도 복구 실패 {st['country']} {st['spots']}")
    jp_r = [u for u in chunk_reqs(reqs) if "-jp.json" in u]
    check(len(jp_r) == 2, f"[D2] 실패 1 + 성공 1 = 2회 요청이어야 함 {jp_r}")
    check(not errs, f"[D2] 페이지 에러 {errs[:2]}")
    ctx.close()

    # D-3. 첫 진입 실패 화면 + «다시 시도» 복구
    ctx = b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, locale="ko-KR")
    state = {"fail": True}
    def router3(route):
        u = route.request.url
        if "127.0.0.1" not in u:
            return route.fulfill(body="", content_type="application/javascript", headers={"access-control-allow-origin": "*"})
        if "-cn.json" in u and state["fail"]:
            return route.abort()
        return route.continue_()
    ctx.route("**/*", router3)
    page = ctx.new_page()
    errs = []
    page.on("pageerror", lambda e: errs.append("pageerror:" + str(e)))
    page.goto(base + "/apps/global/", wait_until="load")
    page.wait_for_selector("#hubBootRetry", timeout=15000)
    eb = page.evaluate("() => ({txt: document.querySelector('#hubBoot').innerText.replace(/\\s+/g,' ').trim(), cls: document.querySelector('#hubBoot').className, role: document.querySelector('#hubBoot').getAttribute('role'), shell: !!document.querySelector('.fn-country')})")
    check("중국" in eb["txt"] and "불러오지 못했" in eb["txt"] and "다시 시도" in eb["txt"], f"[D3] 첫 진입 실패 문구 {eb['txt']!r}")
    check("hubboot-err" in eb["cls"] and eb["role"] == "alert" and not eb["shell"], f"[D3] 실패 화면 구조 {eb}")
    if shots:
        page.screenshot(path=str(DL / "v2240_ko-M_boot_error.png"), full_page=False)
    state["fail"] = False
    page.click("#hubBootRetry")
    wait_boot(page)
    st = page_info(page)
    check(st["country"] == "cn" and st["spots"] == 356 and st["loaded"] == ["cn"], f"[D3] 첫 진입 재시도 복구 {st['country']} {st['spots']}")
    check(not errs, f"[D3] 페이지 에러 {errs[:2]}")
    ctx.close()
    print("  [D] 로딩 상태·전환 실패·첫 진입 실패 → «다시 시도» 복구 확인")


def admin_index_checks(b, base, shots):
    ctx = b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, locale="ko-KR")
    offline_external(ctx)
    page = ctx.new_page()
    errs = []
    reqs = []
    page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("request", lambda r: reqs.append(r.url))
    page.goto(base + "/apps/global/", wait_until="load")
    wait_boot(page)
    # 팝업을 열어도 다른 나라 청크를 받지 않는다(행정구역 인덱스)
    page.evaluate("() => document.querySelector('#regionOpen').click()")
    page.wait_for_selector("#adminDlg[open]", timeout=8000)
    page.wait_for_timeout(400)
    # 세계지도 단계로 (기본 진입은 중국 단계)
    page.click('#admCrumb [data-admin-jump=""]')
    page.wait_for_timeout(650)
    ad = page.evaluate("""() => ({
        ctys: [...document.querySelectorAll('#admCountries .adcty-b')].map(x => x.innerText.trim()),
        world: ['cn', 'jp', 'kr'].map(k => !!document.querySelector('#admStage [data-admin-node="' + k + '"]')),
        sel: document.querySelectorAll('#admSel .adselrow').length
    })""")
    check(len(ad["ctys"]) == 3 and all(ad["world"]), f"[E] 세계 지도 3개국 {ad}")
    check(len(chunk_reqs(reqs)) == 1, f"[E] 팝업 여는 것만으로 다른 나라 청크를 받음 {chunk_reqs(reqs)}")
    if shots:
        page.screenshot(path=str(DL / "v2240_ko-M_admin_world.png"), full_page=False)
    # 전국 검색 — 가고시마현 1,008곳(일본 청크 없이 인덱스로)
    page.fill("#admQ", "가고시마")
    page.wait_for_timeout(350)
    res = page.evaluate("() => [...document.querySelectorAll('#admRes .adresrow')].map(r => r.innerText.replace(/\\s+/g,' ').trim())")
    check(len(res) >= 1 and any("가고시마현" in r and "1,008" in r for r in res), f"[E] 행정 인덱스 전국 검색 {res[:3]}")
    check(len(chunk_reqs(reqs)) == 1, f"[E] 검색만으로 다른 나라 청크를 받음 {chunk_reqs(reqs)}")
    # 검색 결과 선택 → 저장 → 그때 일본 청크 fetch + 전환
    page.click("#admRes .adresrow")
    page.wait_for_timeout(250)
    page.click("#adminSave")
    page.wait_for_selector('.fn-country.on[data-country="jp"]', timeout=25000)
    page.wait_for_selector("#spotList .spot", state="attached", timeout=25000)
    page.wait_for_timeout(500)
    st = page_info(page)
    check(st["country"] == "jp" and st["spots"] == 1008, f"[E] 지역 선택 저장 → 일본 전환 {st['country']} {st['spots']}")
    cr = chunk_reqs(reqs)
    check(len([u for u in cr if "-jp.json" in u]) == 1 and len(cr) == 2, f"[E] 저장 때 jp 청크 fetch {cr}")
    check(page.evaluate("() => !!document.querySelector('#adminDlg[open]')") is False, "[E] 저장 뒤 팝업이 남아 있음")
    check(not errs, f"[E] 콘솔 에러 {errs[:2]}")
    ctx.close()
    print("  [E] 행정구역 인덱스: 다른 나라 청크 없이 세계지도·전국 검색 → 저장 때 해당 나라 청크 fetch")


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
    base = f"http://127.0.0.1:{port}"
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(args=["--no-sandbox"])
            for lang, path in PAGES:
                for vname, vp, mobile in VIEWS:
                    main_flow(b, base, lang, path, vname, vp, mobile, shots)
            deep_link_checks(b, base, shots)
            loading_and_error_checks(b, base, shots)
            admin_index_checks(b, base, shots)
            b.close()
    finally:
        httpd.shutdown()
        httpd.server_close()
    print("  [B] 첫 진입 1청크 · 전환 fetch 1회 · 왕복 캐시 0요청 · 943/1,008/371/2,322 · 검색·상세·추천·코스·지도")
    print("  [F] 기존 기능 회귀 0 · PC/모바일 × 한·영 콘솔 0 · 가로 넘침 0")


def main() -> int:
    shots = "--shots" in sys.argv
    static_checks()
    browser_checks(shots)
    if FAILS:
        print(f"FAIL — {CHECKS} checks, {len(FAILS)} failed")
        for f in FAILS[:80]:
            print(" -", f)
        return 1
    print(f"OK — v2.24.0 국가별 분할 로딩(가벼운 쉘 + 나라 청크 + 행정 인덱스 + 미니앱 인라인) ({CHECKS} checks, 0 failed)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
