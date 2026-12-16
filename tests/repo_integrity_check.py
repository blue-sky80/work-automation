#!/usr/bin/env python3
"""통합(단일 폼) 이후 저장소에 빠진 것이 없는지 전수 점검한다.

    python3 tests/repo_integrity_check.py              # 저장소 안 점검
    python3 tests/repo_integrity_check.py --workspace  # + 워크스페이스 백업 찌꺼기 점검

화면 조작은 하지 않고 파일·데이터만 본다(화면 검사는 unified_form_check.py 등이 맡는다).
검사 항목
  A. 사이트 페이지 존재·제목·canonical·hreflang·애드센스
  B. 허브 4종: 페이지에 박힌 데이터가 소스(assets/hub/data)와 같은지, 장소·가이드 수,
     도시별 히어로 일러스트·정적 지도 파일, 국가 전환용 반대편 데이터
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

HUBS = [
    # (route, lang, country, places, guides)
    ("apps/china/xian-shanghai", "ko", "cn", 371, 71),
    ("apps/japan/kagoshima", "ko", "jp", 185, 14),
    ("en/apps/china/xian-shanghai", "en", "cn", 371, 71),
    ("en/apps/japan/kagoshima", "en", "jp", 185, 14),
]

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


# ---------------------------------------------------------------- A. 페이지
def check_pages() -> None:
    pages = {
        "index.html": ("/", True),
        "apps/index.html": ("/apps/", True),
        "en/index.html": ("/en/", True),
        "en/apps/index.html": ("/en/apps/", True),
        "about/index.html": ("/about/", True),
        "privacy/index.html": ("/privacy/", True),
        "en/about/index.html": ("/en/about/", True),
        "en/privacy/index.html": ("/en/privacy/", True),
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

    # 대문·앱 목록이 4개 허브를 모두 가리키는지
    for rel in ("index.html", "apps/index.html", "en/index.html", "en/apps/index.html"):
        s = read(ROOT / rel)
        for target in ("china/xian-shanghai/", "japan/kagoshima/"):
            ck(f"A {rel} 링크 {target}", bool(re.search(rf'href="[^"]*{re.escape(target)}"', s)))

    # 옛 숫자가 남아 있지 않은지(통합 전 485/404/204/101곳 — 119는 2026-12-16 오전 값, 185는 같은 날 주변 확장 후 값)
    stale = re.compile(r"(485|404|204|101)\s*(곳|places)")
    for rel in [r for r in pages] + [f"{h[0]}/index.html" for h in HUBS]:
        s = read(ROOT / rel)
        found = sorted({m.group(0) for m in stale.finditer(s)})
        ck(f"A {rel} 옛 장소 수 없음", not found, str(found))


# ---------------------------------------------------------------- B. 허브
def check_hubs() -> None:
    for route, lang, country, n_places, n_guides in HUBS:
        rel = f"{route}/index.html"
        p = ROOT / rel
        ck(f"B {rel} 존재", p.is_file())
        if not p.is_file():
            continue
        s = read(p)
        data = json.loads(read(ROOT / "assets" / "hub" / "data" / f"{lang}-{country}.json"))

        eq(f"B {route} 장소 수", len(data["places"]), n_places)
        ck(f"B {route} 가이드 수", len(data["guides"]) >= n_guides, str(len(data["guides"])))
        ck(f"B {route} 페이지 데이터 = 소스", embedded(s, "hub-data") == data,
           "페이지에 박힌 데이터가 assets/hub/data와 다름")
        other = "jp" if country == "cn" else "cn"
        other_data = json.loads(read(ROOT / "assets" / "hub" / "data" / f"{lang}-{other}.json"))
        ck(f"B {route} 반대 국가 데이터", embedded(s, "hub-data-2") == other_data,
           f"{other} 데이터가 페이지에 없거나 다름")

        b = boot(s)
        eq(f"B {route} 부트 국가", b.get("country"), country)
        eq(f"B {route} 부트 언어", b.get("lang"), lang)
        eq(f"B {route} 매뉴얼 부트값", b.get("manual"), True)
        eq(f"B {route} 코스 플래너 부트값", b.get("planner2"), True)
        ck(f"B {route} 국가 경로 2개", set((b.get("routes") or {}).get(lang, {})) == {"cn", "jp"},
           str(b.get("routes")))

        # 같은 엔진(hub.js) 한 벌을 쓰는지
        v = re.search(r'hub\.js\?v=([0-9a-f]+)', s)
        ck(f"B {route} 엔진 버전", bool(v), "hub.js?v= 없음")
        ck(f"B {route} 매뉴얼 스크립트", "manual.js" in s)
        ck(f"B {route} 애드센스", "adsbygoogle.js" in s and ADS_CLIENT in s)
        ck(f"B {route} canonical", f'<link rel="canonical" href="{SITE}/{route}/"' in s)
        ko_route = route[3:] if lang == "en" else route
        en_route = route if lang == "en" else "en/" + route
        ck(f"B {route} hreflang ko", f'hreflang="ko" href="{SITE}/{ko_route}/"' in s)
        ck(f"B {route} hreflang en", f'hreflang="en" href="{SITE}/{en_route}/"' in s)

        # 도시: 히어로 일러스트 · 정적 지도
        for c in data["cities"]:
            hero = c.get("hero") or ""
            ck(f"B {route} {c['key']} 히어로 일러스트", hero.strip().startswith("<svg>") or hero.strip().startswith("<svg "),
               "hero svg 없음")
            imgs = ((c.get("map") or {}).get("img") or [])
            ck(f"B {route} {c['key']} 정적 지도", bool(imgs), "map img 없음")
            for im in imgs:
                f = im.get("file", "")
                target = ROOT / f.lstrip("/")
                ck(f"B {route} 지도 파일 {os.path.basename(f)}", target.is_file(), str(f))

        # 장소 id 중복 없음, 필수 필드
        ids = [x.get("id") for x in data["places"]]
        eq(f"B {route} 장소 id 중복 없음", len(ids), len(set(ids)))
        bad = [x.get("id") for x in data["places"] if not (x.get("name") and x.get("city"))]
        ck(f"B {route} 장소 필수 필드", not bad, str(bad[:3]))

        # noscript 목록(자바스크립트 없이도 읽히는 색인)
        ns = re.search(r"<noscript>(.*?)</noscript>", s, re.S)
        ck(f"B {route} noscript 색인", bool(ns))
        if ns:
            body = ns.group(1)
            for c in data["cities"]:
                cnt = len([x for x in data["places"] if x.get("city") == c["key"]])
                unit = " places" if lang == "en" else "곳"
                ck(f"B {route} noscript {c['key']} {cnt}{unit}", f"{cnt}{unit}" in body,
                   f"{cnt}{unit} 없음")
            for g in data["guides"]:
                ck(f"B {route} noscript 가이드 {g['id']}", g["page"] in body)


# ---------------------------------------------------------------- C. 가이드
def check_guides() -> None:
    for route, lang, country, _, n_guides in HUBS:
        data = json.loads(read(ROOT / "assets" / "hub" / "data" / f"{lang}-{country}.json"))
        ids = {g["id"] for g in data["guides"]}
        ck(f"C {route} 가이드 id {n_guides}", len(ids) >= n_guides, str(len(ids)))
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
            ck(f"C {route} {g['id']} 링크 경로", g["page"] == f"/{route}/guides/{g['id']}/",
               g["page"])

    ko = {h[2]: {g["id"] for g in json.loads(read(ROOT / "assets" / "hub" / "data" / f"ko-{h[2]}.json"))["guides"]}
          for h in HUBS if h[1] == "ko"}
    en = {h[2]: {g["id"] for g in json.loads(read(ROOT / "assets" / "hub" / "data" / f"en-{h[2]}.json"))["guides"]}
          for h in HUBS if h[1] == "en"}
    for country in ("cn", "jp"):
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
        eq("D 미니앱 제목", re.search(r"<title>(.*?)</title>", s, re.S).group(1),
           f"중국·일본 여행·출장 허브 — {len(cn['places'])+len(jp['places'])}곳 · 가이드 {len(cn['guides'])+len(jp['guides'])}편")
        eq("D 미니앱 중국 장소", len(embedded(s, "hub-data")["places"]), 371)
        eq("D 미니앱 중국 가이드", len(embedded(s, "hub-data")["guides"]), len(cn["guides"]))
        eq("D 미니앱 일본 장소", len(embedded(s, "hub-data-2")["places"]), 185)
        eq("D 미니앱 일본 가이드", len(embedded(s, "hub-data-2")["guides"]), len(jp["guides"]))
        b = boot(s)
        eq("D 미니앱 offline", b.get("offline"), True)
        eq("D 미니앱 통합 이름", b.get("miniTitle"),
           f"중국·일본 여행·출장 허브 — {len(cn['places'])+len(jp['places'])}곳 · 가이드 {len(cn['guides'])+len(jp['guides'])}편")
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
    ck("E 허브 4종 사이트맵 포함", all(f"{SITE}/{h[0]}/" in locs for h in HUBS))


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
