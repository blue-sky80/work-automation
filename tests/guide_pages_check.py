#!/usr/bin/env python3
"""가이드 개별 페이지 · 가이드 목록 · 소개/개인정보 · sitemap 검증.

저장소 루트에서:
    python3 tests/guide_pages_check.py            # 파일·구조 검증
    python3 tests/guide_pages_check.py --live     # + 실제 URL 전수 HTTP 200 확인

pytest 대상이 아니라 단독 실행 스크립트다(허브 검증 스크립트와 같은 방식).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://opennoteworks.com"
ADS_CLIENT = "ca-pub-6474545957773014"

REGIONS = [
    {"key": "china", "dir": "apps/china/xian-shanghai", "guides": 93, "name": "중국"},
    {"key": "japan", "dir": "apps/japan/kagoshima", "guides": 14, "name": "가고시마"},
]

FAILS: list[str] = []
COUNT = 0


def ck(name: str, cond: bool, detail: str = "") -> bool:
    global COUNT
    COUNT += 1
    ok = bool(cond)
    if not ok:
        FAILS.append(name + (f" | {detail}" if detail else ""))
        print(("PASS " if ok else "FAIL ") + name + (f" | {detail}" if detail else ""))
    return ok


def eq(name: str, got, want) -> bool:
    return ck(name, got == want, f"got={got!r} want={want!r}")


TAG_RE = re.compile(r"<[^>]+>")


def plain(fragment: str) -> str:
    import html as _h

    return re.sub(r"\s+", " ", _h.unescape(TAG_RE.sub(" ", fragment))).strip()


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def json_guides(region: dict) -> list[dict]:
    import json as _json

    p = ROOT / region["dir"] / "guides.json"
    if not p.exists():
        return []
    return _json.loads(p.read_text(encoding="utf-8"))


def web_to_file(url: str) -> Path | None:
    if not url.startswith(SITE):
        return None
    rel = url[len(SITE):].lstrip("/")
    p = ROOT / rel
    if url.endswith("/"):
        p = p / "index.html"
    return p


def guide_ids(region: dict) -> set[str]:
    """The hub now renders its guide list from assets/hub/data, so the ids come
    from that data file (plus any guide added straight to the folder's guides.json)."""
    import json as _json

    slug = "cn" if region["key"] == "china" else "jp"
    data = _json.loads((ROOT / "assets" / "hub" / "data" / f"ko-{slug}.json").read_text(encoding="utf-8"))
    ids = {g["id"] for g in data["guides"]}
    ids |= {g["id"] for g in json_guides(region)}
    return ids


def check_guide_page(path: Path, url: str, title_hint: str) -> dict:
    s = read(path)
    ck(f"{path.parent.name} 파일 존재", path.is_file())
    ck(f"{path.parent.name} 본문 길이", len(plain(s)) > 600, str(len(plain(s))))
    title = re.search(r"<title>(.*?)</title>", s, re.S)
    ck(f"{path.parent.name} title", bool(title) and len(title.group(1).strip()) > 5)
    desc = re.search(r'<meta name="description" content="([^"]+)"', s)
    ck(f"{path.parent.name} description", bool(desc) and len(desc.group(1)) > 20)
    canon = re.search(r'<link rel="canonical" href="([^"]+)"', s)
    eq(f"{path.parent.name} canonical", canon.group(1) if canon else None, url)
    ck(
        f"{path.parent.name} AdSense 스크립트",
        'pagead2.googlesyndication.com/pagead/js/adsbygoogle.js' in s and ADS_CLIENT in s,
    )
    ck(f"{path.parent.name} og:title", 'property="og:title"' in s)
    ck(f"{path.parent.name} og:url", f'property="og:url" content="{url}"' in s)
    ck(f"{path.parent.name} og:description", 'property="og:description"' in s)

    lds = []
    for m in re.finditer(r'<script type="application/ld\+json">(.*?)</script>', s, re.S):
        try:
            lds.append(json.loads(m.group(1)))
        except json.JSONDecodeError as exc:  # noqa: PERF203
            ck(f"{path.parent.name} JSON-LD 파싱", False, str(exc))
    types = {d.get("@type") for d in lds}
    ck(f"{path.parent.name} Article 스키마", "Article" in types, str(types))
    ck(f"{path.parent.name} BreadcrumbList 스키마", "BreadcrumbList" in types, str(types))
    article = next((d for d in lds if d.get("@type") == "Article"), {})
    ck(f"{path.parent.name} Article headline", bool(article.get("headline")))
    ck(f"{path.parent.name} Article datePublished", bool(article.get("datePublished")))

    # 허브 전용 인터랙션·깨진 경로가 남지 않았는지
    ck(f"{path.parent.name} 버튼 없음", "<button" not in s)
    ck(f"{path.parent.name} 상대 이미지 경로", 'src="img/' not in s)
    missing = [src for src in re.findall(r'src="((?:\.\./)+img/[^"]+)"', s) if not (path.parent / src).exists()]
    ck(f"{path.parent.name} 이미지 파일 존재", not missing, str(missing[:3]))

    # 하단 연결
    ck(f"{path.parent.name} 사이트 소개 링크", f'href="{SITE}/about/"' in s)
    ck(f"{path.parent.name} 개인정보 링크", f'href="{SITE}/privacy/"' in s)
    ck(f"{path.parent.name} 관련 가이드 3+", s.count('class="rel"') >= 3, str(s.count('class="rel"')))
    ck(f"{path.parent.name} 허브 이동 버튼", "허브 열기" in s)
    return article


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true", help="sitemap URL 전수 HTTP 200 확인")
    ap.add_argument("--delay", type=float, default=0.25)
    args = ap.parse_args(argv)

    expected_urls: set[str] = {f"{SITE}/", f"{SITE}/apps/", f"{SITE}/about/", f"{SITE}/privacy/",
                               f"{SITE}/terms/", f"{SITE}/apps/global/"}

    # 한국(KR) 가이드 — v2.21.0. 앱/일본 가이드와 같은 규격이되 자기 폴더(apps/korea/guides/)를 쓴다
    kr_data = json.loads((ROOT / "assets" / "hub" / "data" / "ko-kr.json").read_text(encoding="utf-8"))
    kr_ids = {g["id"] for g in kr_data["guides"]}
    for lang_prefix, folder in (("", "apps/korea"), ("en/", "en/apps/korea")):
        gdir = ROOT / folder / "guides"
        pages = {q.parent.name for q in gdir.glob("*/index.html")}
        eq(f"korea {lang_prefix or 'ko'} 개별 페이지 = 데이터", pages, kr_ids)
        idx = gdir / "index.html"
        ck(f"korea {lang_prefix or 'ko'} 목록 페이지", idx.is_file())
        linked = set(re.findall(r'href="[^"]*guides/([a-z0-9-]+)/"', read(idx) if idx.is_file() else ""))
        ck(f"korea {lang_prefix or 'ko'} 목록 링크 = 데이터", kr_ids <= linked, str(sorted(kr_ids - linked)[:3]))
        if not lang_prefix:
            expected_urls.add(f"{SITE}/{folder}/guides/")
        for gid in kr_ids:
            if not lang_prefix:
                expected_urls.add(f"{SITE}/{folder}/guides/{gid}/")
            gp = gdir / gid / "index.html"
            ck(f"korea {gid} 페이지", gp.is_file())
            if gp.is_file():
                gs = read(gp)
                ck(f"korea {gid} canonical", f'<link rel="canonical" href="{SITE}/{folder}/guides/{gid}/"' in gs)
                ck(f"korea {gid} hreflang en", 'hreflang="en"' in gs)
                ck(f"korea {gid} 허브 링크", "apps/global/" in gs)
                ck(f"korea {gid} AdSense", ADS_CLIENT in gs)

    # 허브 본체는 2026-12-17 통합 뒤 /apps/global/ 하나 — 두 나라 목록이 그 안에 있다
    hub = read(ROOT / "apps" / "global" / "index.html")
    for region in REGIONS:
        base = ROOT / region["dir"]
        ids = guide_ids(region)
        eq(f"{region['key']} 허브 가이드 수", len(ids), region["guides"])

        guides_dir = base / "guides"
        ck(f"{region['key']} guides 디렉터리", guides_dir.is_dir())
        pages = sorted(p for p in guides_dir.glob("*/index.html"))
        eq(f"{region['key']} 개별 페이지 수", len(pages), region["guides"])
        eq(f"{region['key']} 페이지 id 일치", {p.parent.name for p in pages}, ids)

        for page in pages:
            url = f"{SITE}/{region['dir']}/guides/{page.parent.name}/"
            expected_urls.add(url)
            check_guide_page(page, url, page.parent.name)

        idx = guides_dir / "index.html"
        ck(f"{region['key']} 목록 페이지 존재", idx.is_file())
        is_html = read(idx)
        expected_urls.add(f"{SITE}/{region['dir']}/guides/")
        ck(f"{region['key']} 목록 canonical", f'<link rel="canonical" href="{SITE}/{region["dir"]}/guides/"' in is_html)
        linked = set(re.findall(r'class="gi" href="([a-z0-9-]+)/"', is_html))
        eq(f"{region['key']} 목록 링크 전수", linked, ids)
        ck(f"{region['key']} 목록에 전체 제목", all(plain(x) in plain(is_html) for x in re.findall(r"<b>(.*?)</b>", is_html)[:5]))

        # 허브에 개별 페이지로 가는 링크가 붙어 있는지
        ck(f"{region['key']} 허브 가이드 링크", "/guides/" in hub)
        engine = read(ROOT / "assets" / "hub" / "hub.js")
        ck(f"{region['key']} 허브 사이트 소개 링크", "/about/" in engine)
        ck(f"{region['key']} 허브 개인정보 링크", "/privacy/" in engine)

    # 소개 · 개인정보 · 이용약관
    about = read(ROOT / "about" / "index.html")
    privacy = read(ROOT / "privacy" / "index.html")
    terms = read(ROOT / "terms" / "index.html")
    for name, s, url in [
        ("about", about, f"{SITE}/about/"),
        ("privacy", privacy, f"{SITE}/privacy/"),
        ("terms", terms, f"{SITE}/terms/"),
    ]:
        ck(f"{name} canonical", f'<link rel="canonical" href="{url}"' in s)
        ck(f"{name} AdSense", "adsbygoogle.js" in s and ADS_CLIENT in s, None)
        ck(f"{name} JSON-LD", s.count("application/ld+json") >= 1)
        ck(f"{name} 하단 링크", f'href="{SITE}/about/"' in s and f'href="{SITE}/privacy/"' in s)
        ck(f"{name} 본문 길이", len(plain(s)) > 900, str(len(plain(s))))
        ck(f"{name} 이메일 미노출", "@gmail.com" not in s and "mailto:" not in s)

    for phrase in ["localStorage", "AdSense", "DART", "비공개", "시행일"]:
        ck(f"privacy 문구 {phrase}", phrase in privacy)
    for phrase in ["시안", "상하이", "칭다오", "옌타이", "가고시마", "면책", "제보"]:
        ck(f"about 문구 {phrase}", phrase in about)
    for phrase in ["이용약관", "책임", "저작권", "광고", "문의"]:
        ck(f"terms 문구 {phrase}", phrase in terms)

    # sitemap
    sm_path = ROOT / "sitemap.xml"
    ck("sitemap 존재", sm_path.is_file())
    tree = ET.parse(sm_path)
    ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    locs = [el.text.strip() for el in tree.getroot().findall("sm:url/sm:loc", ns)]
    eq("sitemap 중복 없음", len(locs), len(set(locs)))
    ko_locs = {u for u in locs if "/en/" not in u}
    eq("sitemap 한국어 URL 집합", ko_locs, expected_urls)
    en_locs = [u for u in locs if "/en/" in u]
    ck("sitemap 영어 URL 포함", len(en_locs) >= 60, str(len(en_locs)))
    ck("sitemap 전부 https", all(u.startswith("https://opennoteworks.com/") for u in locs))
    missing_files = [u for u in locs if web_to_file(u) is None or not (web_to_file(u)).is_file()]
    ck("sitemap 모든 URL의 파일 존재", not missing_files, str(missing_files[:3]))
    eq("sitemap 한국어 가이드 수", len([u for u in ko_locs if "/guides/" in u and not u.endswith("/guides/")]), 107 + len(kr_ids))
    eq("sitemap 영어 가이드 수", len([u for u in en_locs if "/guides/" in u and not u.endswith("/guides/")]), 107 + len(kr_ids))
    bad_lastmod = [
        el.findtext("sm:lastmod", namespaces=ns)
        for el in tree.getroot().findall("sm:url", ns)
        if not re.fullmatch(r"20\d\d-\d\d-\d\d", el.findtext("sm:lastmod", default="", namespaces=ns) or "")
    ]
    ck("sitemap lastmod 형식", not bad_lastmod, str(bad_lastmod[:3]))

    # 라이브
    if args.live:
        for u in locs:
            status, note = http_status(u)
            ck(f"live 200 {u}", status == 200, str(note))
            time.sleep(args.delay)

    print(f"\n==== {COUNT} checks, {len(FAILS)} failed ====")
    for f in FAILS:
        print("  - " + f)
    return 1 if FAILS else 0


def http_status(url: str) -> tuple[int | str, str]:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 fieldnote-check"})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return r.status, ""
    except urllib.error.HTTPError as exc:
        return exc.code, str(exc)
    except Exception as exc:  # noqa: BLE001
        return "ERR", str(exc)


if __name__ == "__main__":
    raise SystemExit(main())
