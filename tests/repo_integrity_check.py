#!/usr/bin/env python3
"""통합(단일 폼) 이후 저장소에 빠진 것이 없는지 전수 점검한다.

    python3 tests/repo_integrity_check.py              # 저장소 안 점검
    python3 tests/repo_integrity_check.py --workspace  # + 워크스페이스 백업 찌꺼기 점검

화면 조작은 하지 않고 파일·데이터만 본다(화면 검사는 unified_form_check.py 등이 맡는다).
검사 항목
  A. 사이트 페이지 존재·제목·canonical·hreflang·애드센스
  B. 허브 4종: 사이트 페이지는 가벼운 공통 쉘(hub-meta — 건수·도시·청크 주소·행정구역 인덱스)만 두고
     나라별 장소 JSON 은 assets/hub/data/<lang>-<cc>.json 청크를 ?v=sha1[:8] 로 가리킨다(v2.24.0 분할 로딩).
     청크 파일 = 소스, 장소·가이드 수, 도시별 히어로 일러스트·정적 지도 파일, 메타의 청크·건수.
  C. 가이드: 한·영 84편의 개별 페이지·목록·데이터 id 일치, 고아 폴더 없음
  D. 통합 미니앱: 두 나라 데이터·오프라인 플래그·바깥 요청 없음·지도 파일 존재,
     옛 일본 미니앱 소스/생성 코드가 남아 있지 않은지
  E. 운영 파일: ads.txt·서치콘솔 인증·robots·CNAME
  F. (--workspace) backups/ 밖에 남은 백업·스냅샷·아카이브 파일
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKSPACE = ROOT.parent
SITE = "https://opennoteworks.com"
ADS_CLIENT = "ca-pub-6474545957773014"

# 2026-12-17 통합: 본체는 언어당 한 페이지(/apps/global/, /en/apps/global/)이고 두 나라 데이터를
# 모두 담는다. 그래서 (주소, 언어, 기본 나라, 중국 장소, 일본 장소, 가이드 하한)으로 적는다.
HUBS = [
    ("apps/global", "ko", "cn", 943, 1008, 91, 371),
    ("en/apps/global", "en", "cn", 943, 1008, 91, 371),
]
# 통합 전 주소 — 이제 가벼운 리다이렉트 표지판만 있어야 한다
REDIRECTS = [
    ("apps/china/xian-shanghai", "cn"),
    ("apps/japan/kagoshima", "jp"),
    ("en/apps/china/xian-shanghai", "cn"),
    ("en/apps/japan/kagoshima", "jp"),
    ("apps/xian-hub", "cn"),
]
# 가이드 페이지는 통합 뒤에도 옛 폴더 주소를 그대로 쓴다(색인된 URL 보호)
GUIDE_DIRS = {"cn": ("apps/china/xian-shanghai", "en/apps/china/xian-shanghai"),
              "jp": ("apps/japan/kagoshima", "en/apps/japan/kagoshima"),
              "kr": ("apps/korea", "en/apps/korea")}

FAILS: list[str] = []
COUNT = 0


def ck(name: str, cond, detail: str = "") -> bool:
    global COUNT
    COUNT += 1
    ok = bool(cond)
    if not ok:
        FAILS.append(f"{name} | {detail}" if detail else name)
        print(f"FAIL {name}" + (f" | {detail}" if detail else ""))
    return ok


def eq(name: str, got, want) -> bool:
    return ck(name, got == want, f"got={got!r} want={want!r}")


def read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def embedded(page: str, sid: str):
    """Read one <script id="...">application/json</script> block out of a page."""
    m = re.search(rf'<script id="{sid}" type="application/json">(.*?)</script>', page, re.S)
    if not m:
        return None
    return json.loads(m.group(1).replace("<\\/", "</"))


def boot(page: str) -> dict:
    m = re.search(r"window\.HUB_BOOT = (\{.*?\});", page, re.S)
    return json.loads(m.group(1)) if m else {}


def hub_meta(page: str):
    """v2.24.0 가벼운 공통 쉘의 hub-meta(건수·도시·청크 주소·행정구역 인덱스)를 읽는다."""
    m = re.search(r'<script id="hub-meta" type="application/json">(.*?)</script>', page, re.S)
    if not m:
        return None
    return json.loads(m.group(1).replace("<\\/", "</"))


# ---------------------------------------------------------------- A. 페이지
def check_pages() -> None:
    pages = {
        "index.html": ("/", True),
        "apps/index.html": ("/apps/", True),
        "en/index.html": ("/en/", True),
        "en/apps/index.html": ("/en/apps/", True),
        "about/index.html": ("/about/", True),
        "privacy/index.html": ("/privacy/", True),
        "terms/index.html": ("/terms/", True),
        "en/about/index.html": ("/en/about/", True),
        "en/privacy/index.html": ("/en/privacy/", True),
        "en/terms/index.html": ("/en/terms/", True),
    }
    for rel, (route, indexable) in pages.items():
        p = ROOT / rel
        ck(f"A {rel} 존재", p.is_file())
        if not p.is_file():
            continue
        s = read(p)
        ck(f"A {rel} 제목", bool(re.search(r"<title>.{5,}</title>", s)), "title 없음")
        if indexable:
            ck(f"A {rel} canonical", f'<link rel="canonical" href="{SITE}{route}"' in s)
            ck(f"A {rel} 애드센스", "adsbygoogle.js" in s and ADS_CLIENT in s)
        ck(f"A {rel} JSON-LD", "application/ld+json" in s)

    # 대문·앱 목록이 통합 허브를 가리키는지(중국·가고시마 카드 모두)
    for rel in ("index.html", "apps/index.html", "en/index.html", "en/apps/index.html"):
        s = read(ROOT / rel)
        ck(f"A {rel} 통합 허브 링크", bool(re.search(r'href="[^"]*apps/global/"', s)))
        ck(f"A {rel} 가고시마 화면 링크", bool(re.search(r'href="[^"]*apps/global/\?c=jp', s)))

    # 옛 숫자가 남아 있지 않은지(통합 전 404/204/101곳 — 119·185·285·385는 확장 단계 값)
    stale = re.compile(r"(585|485|484|385|404|365|204|119|101)\s*(곳|places)")
    for rel in [r for r in pages] + [f"{h[0]}/index.html" for h in HUBS]:
        s = read(ROOT / rel)
        found = sorted({m.group(0) for m in stale.finditer(s)})
        ck(f"A {rel} 옛 장소 수 없음", not found, str(found))


# ---------------------------------------------------------------- B. 허브
def check_hubs() -> None:
    for route, lang, country, n_cn, n_jp, n_guides, n_kr in HUBS:
        rel = f"{route}/index.html"
        p = ROOT / rel
        ck(f"B {rel} 존재", p.is_file())
        if not p.is_file():
            continue
        s = read(p)
        d = {c: json.loads(read(ROOT / "assets" / "hub" / "data" / f"{lang}-{c}.json"))
             for c in ("cn", "jp", "kr")}

        eq(f"B {route} 중국 장소 수", len(d["cn"]["places"]), n_cn)
        eq(f"B {route} 일본 장소 수", len(d["jp"]["places"]), n_jp)
        eq(f"B {route} 한국 장소 수", len(d["kr"]["places"]), n_kr)
        ck(f"B {route} 가이드 수", len(d["cn"]["guides"]) + len(d["jp"]["guides"]) + len(d["kr"]["guides"]) >= n_guides,
           str(len(d["cn"]["guides"]) + len(d["jp"]["guides"]) + len(d["kr"]["guides"])))
        # v2.24.0 분할 로딩 — 사이트 페이지에는 나라 데이터를 인라인하지 않고, 가벼운 공통 쉘(hub-meta:
        # 건수·도시·청크 주소·행정구역 인덱스)만 둔다. 나라별 장소 JSON 은 assets/hub/data/<lang>-<cc>.json
        # 청크를 그 나라를 열 때 hub.js 가 fetch 한다(청크 파일 = 소스, ?v= = 파일 sha1 앞 8자).
        # 미니앱은 지금처럼 hub-data·hub-data-2·hub-data-3 를 인라인한다(오프라인 100%, 아래 D 검사).
        meta = hub_meta(s)
        ck(f"B {route} hub-meta 있음", meta is not None, "hub-meta 없음")
        ck(f"B {route} 나라 JSON 인라인 없음(가벼운 쉘)",
           'id="hub-data"' not in s and "hub-data-2" not in s and "hub-data-3" not in s,
           "사이트 페이지에 나라 데이터가 인라인돼 있음")
        if meta:
            import hashlib as _hl
            b0 = boot(s)
            chunks = b0.get("chunks") or {}
            eq(f"B {route} 부트 lazy", b0.get("lazy"), True)
            eq(f"B {route} 메타 lazy", meta.get("lazy"), True)
            for cc in ("cn", "jp", "kr"):
                mc = (meta.get("countries") or {}).get(cc) or {}
                eq(f"B {route} 메타 {cc} 장소 수", mc.get("places"), len(d[cc]["places"]))
                eq(f"B {route} 메타 {cc} 가이드 수", mc.get("guides"), len(d[cc]["guides"]))
                url = chunks.get(cc) or ""
                ck(f"B {route} 청크 주소 {cc}", url.startswith(f"/assets/hub/data/{lang}-{cc}.json?v="), str(url))
                eq(f"B {route} 메타 청크 {cc} = 부트", mc.get("chunk"), url)
                fp = ROOT / url.split("?", 1)[0].lstrip("/")
                ck(f"B {route} 청크 파일 {cc}", fp.is_file(), str(fp))
                if fp.is_file():
                    raw = fp.read_bytes()
                    ck(f"B {route} 청크 내용 {cc} = 소스", json.loads(raw.decode("utf-8")) == d[cc],
                       "청크 파일이 assets/hub/data 와 다름")
                    ck(f"B {route} 청크 버전 {cc}", url.endswith("?v=" + _hl.sha1(raw).hexdigest()[:8]), url)
            eq(f"B {route} 메타 합계 장소", (meta.get("total") or {}).get("places"), n_cn + n_jp + n_kr)
            eq(f"B {route} 메타 합계 가이드", (meta.get("total") or {}).get("guides"),
               len(d["cn"]["guides"]) + len(d["jp"]["guides"]) + len(d["kr"]["guides"]))
            adm = meta.get("admin") or {}
            for cc in ("cn", "jp", "kr"):
                eq(f"B {route} 행정 인덱스 {cc} 장소 수", len(((adm.get(cc) or {}).get("places")) or {}), len(d[cc]["places"]))
                eq(f"B {route} 행정 인덱스 {cc} 지역 수",
                   len(((adm.get(cc) or {}).get("regions")) or {}),
                   len({p["admin"]["regionKey"] for p in d[cc]["places"] if p.get("admin")}))

        b = boot(s)
        eq(f"B {route} 부트 국가", b.get("country"), country)
        eq(f"B {route} 부트 언어", b.get("lang"), lang)
        eq(f"B {route} 매뉴얼 부트값", b.get("manual"), True)
        eq(f"B {route} 코스 플래너 부트값", b.get("planner2"), True)
        ck(f"B {route} 나라별 경로", set((b.get("routes") or {}).get(lang, {})) == {"cn", "jp", "kr"},
           str(b.get("routes")))
        # 통합 주소 하나 — 두 나라 모두 같은 페이지로 간다
        eq(f"B {route} 국가 전환 주소 동일", len(set((b.get("routes") or {}).get(lang, {}).values())), 1)
        ck(f"B {route} 제목(세 나라 합계)", str(b.get("pageTitle") or "").count(",") >= 1
           or f"{n_cn + n_jp + n_kr:,}" in str(b.get("pageTitle")), str(b.get("pageTitle")))

        # 같은 엔진(hub.js) 한 벌 + 두 나라 노선도·숙소 목록
        v = re.search(r'hub\.js\?v=([0-9a-f]+)', s)
        ck(f"B {route} 엔진 버전", bool(v), "hub.js?v= 없음")
        ck(f"B {route} 매뉴얼 스크립트", "manual.js" in s)
        ck(f"B {route} 입국 매뉴얼 스크립트", "entry-manual.js" in s)
        for asset in ("metro-cn.js", "metro-jp.js", "stays-cn.js", "stays-jp.js"):
            ck(f"B {route} {asset}", asset in s)
        ck(f"B {route} 애드센스", "adsbygoogle.js" in s and ADS_CLIENT in s)
        ck(f"B {route} canonical", f'<link rel="canonical" href="{SITE}/{route}/"' in s)
        ck(f"B {route} hreflang ko", f'hreflang="ko" href="{SITE}/apps/global/"' in s)
        ck(f"B {route} hreflang en", f'hreflang="en" href="{SITE}/en/apps/global/"' in s)
        ck(f"B {route} hreflang x-default", f'hreflang="x-default" href="{SITE}/apps/global/"' in s)

        # 도시: 히어로 일러스트 · 정적 지도 (중국·일본). 한국은 정적 지도 그림 없이 핀·경계만 쓴다(v2.21.0)
        for c in d["cn"]["cities"] + d["jp"]["cities"]:
            hero = c.get("hero") or ""
            ck(f"B {route} {c['key']} 히어로 일러스트",
               hero.strip().startswith("<svg>") or hero.strip().startswith("<svg "), "hero svg 없음")
            imgs = ((c.get("map") or {}).get("img") or [])
            ck(f"B {route} {c['key']} 정적 지도", bool(imgs), "map img 없음")
            for im in imgs:
                f = im.get("file", "")
                target = ROOT / f.lstrip("/")
                ck(f"B {route} 지도 파일 {os.path.basename(f)}", target.is_file(), str(f))

        for c in d["kr"]["cities"]:
            hero = c.get("hero") or ""
            ck(f"B {route} {c['key']} 히어로 일러스트",
               hero.strip().startswith("<svg>") or hero.strip().startswith("<svg "), "hero svg 없음")
        ck(f"B {route} 한국 시·도 17", len(d["kr"]["cities"]), 17)

        for cc in ("cn", "jp", "kr"):
            ids = [x.get("id") for x in d[cc]["places"]]
            eq(f"B {route} {cc} 장소 id 중복 없음", len(ids), len(set(ids)))
            bad = [x.get("id") for x in d[cc]["places"] if not (x.get("name") and x.get("city"))]
            ck(f"B {route} {cc} 장소 필수 필드", not bad, str(bad[:3]))

        # noscript 목록 — 두 나라 모두(자바스크립트 없이도 읽히는 색인)
        ns_all = re.findall(r"<noscript>(.*?)</noscript>", s, re.S)
        ck(f"B {route} noscript 색인", bool(ns_all))
        if ns_all:
            body = "".join(ns_all)      # 두 나라 목록이 각각 들어 있다
            for cc in ("cn", "jp", "kr"):
                for c in d[cc]["cities"]:
                    cnt = len([x for x in d[cc]["places"] if x.get("city") == c["key"]])
                    unit = " places" if lang == "en" else "곳"
                    label = f"{cnt:,}{unit}"
                    ck(f"B {route} noscript {c['key']} {label}", label in body, f"{label} 없음")
                for g in d[cc]["guides"]:
                    ck(f"B {route} noscript 가이드 {g['id']}", g["page"] in body)


# ---------------------------------------------------------------- B2. 옛 주소 표지판
def check_redirects() -> None:
    for route, country in REDIRECTS:
        rel = f"{route}/index.html"
        p = ROOT / rel
        ck(f"B2 {rel} 존재", p.is_file())
        if not p.is_file():
            continue
        s = read(p)
        ck(f"B2 {route} 가벼운 표지판", len(s) < 6000, f"{len(s)} bytes — 무거운 복제본이 남아 있음")
        ck(f"B2 {route} 허브 데이터 없음", 'id="hub-data"' not in s, "옛 허브 본문이 그대로 있음")
        ck(f"B2 {route} noindex", "noindex" in s)
        ck(f"B2 {route} canonical 통합 주소", f'<link rel="canonical" href="{SITE}/apps/global/"' in s
           or f'<link rel="canonical" href="{SITE}/en/apps/global/"' in s)
        want = f"{SITE}/apps/global/?c={country}" if country == "jp" else f"{SITE}/apps/global/"
        if route.startswith("en/"):
            want = want.replace(f"{SITE}/apps/global/", f"{SITE}/en/apps/global/")
        ck(f"B2 {route} 이동 주소 {want}", f'url={want}"' in s, s.split("refresh")[1][:80] if "refresh" in s else "refresh 없음")


# ---------------------------------------------------------------- C. 가이드
def check_guides() -> None:
    for country, dirs in GUIDE_DIRS.items():
        data = json.loads(read(ROOT / "assets" / "hub" / "data" / f"ko-{country}.json"))
        ids = {g["id"] for g in data["guides"]}
        for route in dirs:
            gdir = ROOT / route / "guides"
            pages = {p.parent.name for p in gdir.glob("*/index.html")}
            eq(f"C {route} 개별 페이지 = 데이터", pages, ids)
            idx_path = gdir / "index.html"
            eq(f"C {route} 목록 페이지", idx_path.is_file(), True)
            if idx_path.is_file():
                linked = set(re.findall(r'guides/([a-z0-9-]+)/"', read(idx_path)))
                ck(f"C {route} 목록 링크 = 데이터", ids <= linked, str(sorted(ids - linked)[:3]))
            for g in data["guides"]:
                ck(f"C {route} {g['id']} 페이지", (gdir / g["id"] / "index.html").is_file())
                ck(f"C {route} {g['id']} 링크 경로", g["page"] == f"/{dirs[0]}/guides/{g['id']}/",
                   g["page"])
                s = read(gdir / g["id"] / "index.html")
                # 가이드에서 허브로 돌아가는 링크는 통합 주소를 가리킨다
                ck(f"C {route} {g['id']} 허브 링크", f"apps/global/" in s, "통합 허브 링크 없음")

    ko = {c: {g["id"] for g in json.loads(read(ROOT / "assets" / "hub" / "data" / f"ko-{c}.json"))["guides"]}
          for c in ("cn", "jp", "kr")}
    en = {c: {g["id"] for g in json.loads(read(ROOT / "assets" / "hub" / "data" / f"en-{c}.json"))["guides"]}
          for c in ("cn", "jp", "kr")}
    for country in ("cn", "jp", "kr"):
        eq(f"C {country} 한·영 가이드 id 동일", en[country], ko[country])

    for g in (ROOT / "en/apps/china/xian-shanghai/guides").glob("*/index.html"):
        s = read(g)
        ck(f"C en {g.parent.name} canonical", '<link rel="canonical" href="https://opennoteworks.com/en/' in s)
        ck(f"C en {g.parent.name} hreflang ko", 'hreflang="ko"' in s)
        ck(f"C en {g.parent.name} 애드센스", ADS_CLIENT in s)


# ---------------------------------------------------------------- D. 미니앱
def check_mini() -> None:
    mini = WORKSPACE / "mini-apps" / "global-hub"
    page = mini / "index.html"
    ck("D 통합 미니앱 페이지", page.is_file())
    if page.is_file():
        s = read(page)
        cn = json.loads(read(ROOT / "assets" / "hub" / "data" / "ko-cn.json"))
        jp = json.loads(read(ROOT / "assets" / "hub" / "data" / "ko-jp.json"))
        kr = json.loads(read(ROOT / "assets" / "hub" / "data" / "ko-kr.json"))
        title_want = (f"중국·일본·한국 여행·출장 허브 — {len(cn['places'])+len(jp['places'])+len(kr['places'])}곳 · "
                      f"가이드 {len(cn['guides'])+len(jp['guides'])+len(kr['guides'])}편")
        eq("D 미니앱 제목", re.search(r"<title>(.*?)</title>", s, re.S).group(1), title_want)
        eq("D 미니앱 중국 장소", len(embedded(s, "hub-data")["places"]), 943)
        eq("D 미니앱 중국 가이드", len(embedded(s, "hub-data")["guides"]), len(cn["guides"]))
        eq("D 미니앱 일본 장소", len(embedded(s, "hub-data-2")["places"]), 1008)
        eq("D 미니앱 일본 가이드", len(embedded(s, "hub-data-2")["guides"]), len(jp["guides"]))
        eq("D 미니앱 한국 장소", len(embedded(s, "hub-data-3")["places"]), len(kr["places"]))
        eq("D 미니앱 한국 가이드", len(embedded(s, "hub-data-3")["guides"]), len(kr["guides"]))
        b = boot(s)
        eq("D 미니앱 offline", b.get("offline"), True)
        eq("D 미니앱 통합 이름", b.get("miniTitle"), title_want)
        eq("D 미니앱 매뉴얼", b.get("manual"), True)
        ck("D 미니앱 인라인 엔진", "hub.js?v=" not in s or "<script src=" not in s)
        ext = re.findall(r'<(?:script|img|link)[^>]+(?:src|href)="(https?://[^"]+)"', s)
        ck("D 미니앱 바깥 요청 없음", not ext, str(ext[:3]))
        ck("D 미니앱 애드센스 없음", "adsbygoogle" not in s)
        for c in cn["cities"] + jp["cities"]:
            for im in ((c.get("map") or {}).get("img") or []):
                rel = im["file"].split("/map/")[-1]
                ck(f"D 미니앱 지도 {rel}", (mini / "map" / rel).is_file())
        ck("D 미니앱 img 폴더", (mini / "img").is_dir())
        ck("D 미니앱 favicon", (mini / "favicon.svg").is_file())

    ck("D 옛 일본 미니앱 소스 폴더 없음", not (WORKSPACE / "mini-apps" / "japan-kagoshima").exists(),
       "mini-apps/japan-kagoshima 가 남아 있음")
    for script in ("build_hub_pages.py", "build_hub_data.py", "build_guide_pages.py"):
        ck(f"D {script} 옛 일본 미니앱 미생성", "japan-kagoshima" not in read(ROOT / "scripts" / script),
           f"{script} 가 아직 japan-kagoshima 를 가리킴")


# ---------------------------------------------------------------- E. 운영 파일
def check_ops() -> None:
    ads = read(ROOT / "ads.txt")
    ck("E ads.txt 소유자", "pub-6474545957773014" in ads, ads.strip())
    gsc = ROOT / "googlefd695c38e346956d.html"
    ck("E 서치콘솔 인증 파일", gsc.is_file())
    if gsc.is_file():
        ck("E 서치콘솔 토큰", "google-site-verification" in read(gsc))
    robots = read(ROOT / "robots.txt")
    ck("E robots 사이트맵", "Sitemap: https://opennoteworks.com/sitemap.xml" in robots)
    eq("E CNAME", read(ROOT / "CNAME").strip(), "opennoteworks.com")
    ck("E sitemap 존재", (ROOT / "sitemap.xml").is_file())
    locs = re.findall(r"<loc>([^<]+)</loc>", read(ROOT / "sitemap.xml"))
    ck("E sitemap URL 수", len(locs) >= 184, str(len(locs)))
    missing = []
    for u in locs:
        rel = u[len(SITE):].strip("/")
        f = ROOT / rel / "index.html"
        if not f.is_file():
            missing.append(u)
    ck("E sitemap 모든 URL 파일 존재", not missing, str(missing[:3]))
    ck("E 통합 허브 사이트맵 포함", f"{SITE}/apps/global/" in locs)
    ck("E 영문 통합 허브 사이트맵 포함", f"{SITE}/en/apps/global/" in locs)
    ck("E 옛 허브 주소 사이트맵 제외",
       not [u for u in locs if re.search(r"/apps/(china/xian-shanghai|japan/kagoshima)/$", u)],
       str([u for u in locs if re.search(r"/apps/(china/xian-shanghai|japan/kagoshima)/$", u)][:3]))


# ---------------------------------------------------------------- F. 워크스페이스
def check_workspace() -> None:
    skip = {
        "backups", "repo", "mini-apps", "reports", "downloads", "attachments", "memory",
        "handoffs", "scheduled-actions", "browser", "tool-results", ".cache", ".npm",
        ".libs", ".local", ".mini-apps", ".mini-apps-shared", "promo-ops", "sheets",
        "projects",
    }
    pat = re.compile(r"(\.bak\b|\.bak\.|\.tar\.gz$|\.tgz$|\.zip$|before|backup|snapshot|_pre\.)", re.I)
    found = []
    for cur, dirs, files in os.walk(WORKSPACE):
        rel = os.path.relpath(cur, WORKSPACE)
        top = rel.split(os.sep)[0]
        if top in skip:
            dirs[:] = []
            continue
        parts = [] if rel == "." else rel.split(os.sep)
        if any(part.startswith(".") for part in parts):
            dirs[:] = []
            continue
        for d in list(dirs):
            if rel == "." and d in skip:
                continue
            if pat.search(d):
                found.append(os.path.join(rel, d) + "/")
        for f in files:
            if pat.search(f):
                found.append(os.path.join(rel, f))
    ck("F backups/ 밖 백업·스냅샷 없음", not found, str(found[:6]))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workspace", action="store_true", help="워크스페이스 백업 찌꺼기까지 점검")
    args = ap.parse_args(argv)
    check_pages()
    check_hubs()
    check_redirects()
    check_guides()
    check_mini()
    check_ops()
    if args.workspace:
        check_workspace()
    print(f"\n==== 저장소 무결성 {COUNT} checks, {len(FAILS)} failed ====")
    for f in FAILS:
        print("  - " + f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
