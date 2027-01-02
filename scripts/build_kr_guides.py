#!/usr/bin/env python3
"""Build the static pages for the Korea (KR) field guides (v2.21.0).

The unified hub page is one page per language (apps/global/, en/apps/global/), and the
guide cards there link to the guide's own page. China and Japan guides keep their old
folders; Korea's get a fresh, lighter folder:

    apps/korea/guides/index.html            list (Korean)
    apps/korea/guides/<id>/index.html       one guide (Korean)
    en/apps/korea/guides/index.html         list (English)
    en/apps/korea/guides/<id>/index.html    one guide (English)

It also appends the new addresses to sitemap.xml (idempotent).

Run:  python3 scripts/build_kr_guides.py
"""
import html
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE = "https://opennoteworks.com"
ADS = "ca-pub-6474545957773014"
DATA = os.path.join(ROOT, "assets", "hub", "data")
KO_DIR = "apps/korea/guides"
EN_DIR = "en/apps/korea/guides"

CSS = """
*,*::before,*::after{box-sizing:border-box}
:root{--paper:#f1e8d8;--card:#fbf6ec;--ink:#231b13;--ink2:#463a2c;--muted:#7c6b55;--line:#d7c6a7;--red2:#8b2b20;--gold:#a3781f;--jade:#2b6659}
@media (prefers-color-scheme:dark){:root{--paper:#171310;--card:#221c16;--ink:#f0e6d5;--ink2:#cfc3b0;--muted:#9b8a74;--line:#3b3127;--red2:#f08a76;--gold:#d6a94c;--jade:#62c3a7}}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--paper);color:var(--ink);font-family:Pretendard,-apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Malgun Gothic",sans-serif;font-size:16px;line-height:1.72;word-break:keep-all;overflow-wrap:break-word}
a{color:var(--red2);text-decoration:none}a:hover{text-decoration:underline}
.wrap{max-width:780px;margin:0 auto;padding:0 18px}
.top{border-bottom:1px solid var(--line);position:sticky;top:0;background:var(--paper);z-index:5}
.bar{display:flex;justify-content:space-between;align-items:center;gap:10px;padding:9px 0;flex-wrap:wrap}
.brand{display:inline-flex;align-items:center;gap:8px;font-weight:700;color:var(--ink)}
.seal{display:inline-grid;place-items:center;width:30px;height:30px;border-radius:7px;background:var(--red2);color:#fff6ea;font-size:10px;line-height:1.05;text-align:center}
.nav{display:flex;gap:4px;flex-wrap:wrap;font-size:12.5px}
.nav a{padding:5px 9px;border-radius:999px;color:var(--ink2);font-weight:600}
.nav a[aria-current]{background:var(--card);border:1px solid var(--line);color:var(--red2)}
.crumb{display:flex;gap:6px;flex-wrap:wrap;margin:16px 0 0;font-family:ui-monospace,monospace;font-size:10.5px;color:var(--muted)}
.crumb a{color:var(--muted)}
.note{margin:12px 0 0;padding:20px 17px 24px;border:1px solid var(--line);border-radius:18px;background:var(--card);box-shadow:0 1px 0 rgba(35,27,19,.05),0 28px 52px -42px rgba(35,27,19,.7)}
@media (min-width:720px){.note{padding:30px 36px 34px}}
.eyebrow{margin:0;font-family:ui-monospace,monospace;font-size:10.5px;letter-spacing:.14em;text-transform:uppercase;color:var(--red2)}
h1{font-size:clamp(22px,6vw,32px);line-height:1.3;margin:6px 0 6px;letter-spacing:-.01em}
.sub{margin:0 0 16px;color:var(--muted);font-size:13.5px}
.body p{margin:0 0 14px;font-size:15.5px;line-height:1.85;color:var(--ink2)}
.callout{margin:16px 0;padding:12px 14px;border-left:4px solid var(--gold);border-radius:10px;background:color-mix(in srgb,var(--gold) 12%,var(--card));font-size:13.5px;color:var(--ink2)}
.cta{margin:26px 0 0;padding:16px 18px;border:1px solid var(--line);border-radius:14px;background:var(--card)}
.cta h2{margin:0 0 6px;font-size:17px}
.cta a.btn{display:inline-block;margin-top:6px;padding:9px 14px;border-radius:999px;background:var(--red2);color:#fff6ea;font-weight:700;font-size:13.5px}
.related{margin:22px 0 0}
.related h2{font-size:16px;margin:0 0 8px}
.rel-list{display:grid;gap:9px}
@media (min-width:640px){.rel-list{grid-template-columns:1fr 1fr}}
.rel{display:block;padding:12px 13px;border:1px solid var(--line);border-radius:13px;background:var(--card)}
.rel b{display:block;font-size:14px}.rel small{display:block;color:var(--muted);font-size:12px;line-height:1.6}
.foot{margin:26px 0 40px;font-size:11.5px;color:var(--muted);line-height:1.7}
.tiny{font-size:11.5px;color:var(--muted)}
"""


def load(lang):
    with open(os.path.join(DATA, f"{lang}-kr.json"), encoding="utf-8") as f:
        return json.load(f)


def shell(lang, path_ko, path_en, title, desc, body):
    ko = lang == "ko"
    canon = f"{SITE}/{path_ko if ko else path_en}"
    alt_ko = f"{SITE}/{path_ko}"
    alt_en = f"{SITE}/{path_en}"
    hub = "/apps/global/" if ko else "/en/apps/global/"
    other = f"/{path_en}" if ko else f"/{path_ko}"
    home = "/" if ko else "/en/"
    label_hub = "통합 허브 열기 — 중국·일본·한국" if ko else "Open the unified hub — China · Japan · Korea"
    label_list = "한국 가이드 전체" if ko else "All Korea guides"
    lang_sw = "English" if ko else "한국어"
    brand = "필드노트 Field Note"
    seal = "필드<br>노트" if ko else "FN"
    nav = (
        f'<a href="/">대문</a><a href="/apps/global/?c=kr">한국 허브</a>'
        f'<a href="/apps/korea/guides/" aria-current="page">한국 가이드</a>'
        if ko else
        f'<a href="/en/">Home</a><a href="/en/apps/global/?c=kr">Korea hub</a>'
        f'<a href="/en/apps/korea/guides/" aria-current="page">Korea guides</a>'
    )
    return f"""<!DOCTYPE html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="color-scheme" content="light dark">
<title>{html.escape(title)} · 필드노트</title>
<meta name="description" content="{html.escape(desc)}">
<meta name="robots" content="index,follow,max-snippet:-1,max-image-preview:large,max-video-preview:-1">
<meta name="author" content="Field Note">
<meta name="theme-color" content="#f1e8d8">
<link rel="canonical" href="{canon}">
<link rel="alternate" hreflang="ko" href="{alt_ko}">
<link rel="alternate" hreflang="en" href="{alt_en}">
<link rel="alternate" hreflang="x-default" href="{alt_ko}">
<link rel="icon" type="image/svg+xml" href="/assets/hub/favicon.svg">
<meta property="og:type" content="article">
<meta property="og:site_name" content="Field Note">
<meta property="og:title" content="{html.escape(title)}">
<meta property="og:description" content="{html.escape(desc)}">
<meta property="og:url" content="{canon}">
<meta property="og:locale" content="{'ko_KR' if ko else 'en_US'}">
<meta name="twitter:card" content="summary">
<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client={ADS}" crossorigin="anonymous"></script>
<style>{CSS}</style>
</head>
<body>
<header class="top"><div class="wrap bar">
<a class="brand" href="{home}"><span class="seal">{seal}</span>{brand}</a>
<nav class="nav">{nav}<a href="{other}" hreflang="{'en' if ko else 'ko'}">{lang_sw}</a></nav>
</div></header>
<main class="wrap">
{body}
</main>
<footer class="wrap foot">
<p><a href="{hub}">{label_hub}</a> · <a href="{label_list and ('/apps/korea/guides/' if ko else '/en/apps/korea/guides/')}">{label_list}</a> · <a href="{home}">{'대문' if ko else 'Home'}</a></p>
<p class="tiny">Field Note · opennoteworks.com</p>
</footer>
</body>
</html>
"""


def guide_page(lang, g, all_g):
    ko = lang == "ko"
    dirid = KO_DIR if ko else EN_DIR
    path = f"{dirid}/{g['id']}/"
    paras = ""
    for p in g["paras"]:
        if p.startswith("출처") or p.startswith("Sources"):
            paras += f'<p class="tiny">{html.escape(p)}</p>'
        else:
            paras += f"<p>{html.escape(p)}</p>"
    related = "".join(
        f'<a class="rel" href="/{dirid}/{x["id"]}/"><b>{html.escape(x["title"])}</b>'
        f'<small>{html.escape(x["summary"])}</small></a>' for x in all_g if x["id"] != g["id"])
    body = f"""
<div class="crumb"><a href="{('/' if ko else '/en/')}">{'대문' if ko else 'Home'}</a><span>/</span>
<a href="{('/apps/global/?c=kr' if ko else '/en/apps/global/?c=kr')}">{'한국 허브' if ko else 'Korea hub'}</a><span>/</span>
<a href="/{dirid}/">{'가이드' if ko else 'Guides'}</a><span>/</span><span>{html.escape(g['id'])}</span></div>
<article class="note">
<p class="eyebrow">{html.escape(g.get('catKey', '') and (g['cat'] + ' · ' if False else ''))}한국 · {html.escape(g['cat'])}</p>
<h1>{html.escape(g['title'])}</h1>
<p class="sub">{html.escape(g['summary'])}</p>
<div class="body">{paras}</div>
</article>
<section class="cta"><h2>{'통합 허브에서 이어 보기' if ko else 'Keep going on the hub'}</h2>
<p class="tiny">{'한국 17개 시·도 92곳의 장소·경비 계산·코스·지도·체크리스트가 한 화면에 있습니다.' if ko else 'All 92 places across Korea, the budget sheet, courses, map and checklist in one screen.'}</p>
<a class="btn" href="{('/apps/global/?c=kr' if ko else '/en/apps/global/?c=kr')}">{'한국 허브 열기 →' if ko else 'Open the Korea hub →'}</a></section>
<section class="related"><h2>{'다른 한국 가이드' if ko else 'Other Korea guides'}</h2><div class="rel-list">{related}</div></section>
"""
    return shell(lang, path, path if not ko else f"en/{path}", g["title"], g["summary"], body) if False else \
        shell(lang, f"{KO_DIR}/{g['id']}/", f"{EN_DIR}/{g['id']}/", g["title"], g["summary"], body)


def list_page(lang, guides):
    ko = lang == "ko"
    dirid = KO_DIR if ko else EN_DIR
    rows = "".join(
        f'<a class="rel" href="/{dirid}/{g["id"]}/"><b>{html.escape(g["title"])}</b><small>{html.escape(g["summary"])}</small></a>'
        for g in guides)
    body = f"""
<div class="crumb"><a href="{('/' if ko else '/en/')}">{'대문' if ko else 'Home'}</a><span>/</span>
<a href="{('/apps/global/?c=kr' if ko else '/en/apps/global/?c=kr')}">{'한국 허브' if ko else 'Korea hub'}</a><span>/</span><span>{'가이드' if ko else 'Guides'}</span></div>
<article class="note">
<p class="eyebrow">FIELD NOTE · 한국 · 실전 가이드</p>
<h1>{'한국 실전 가이드' if ko else 'Korea field guides'}</h1>
<p class="sub">{'한국 여행·출장에 필요한 교통·결제·문화 가이드입니다. 2027년 1월 기준 정리.' if ko else 'Transport, payment and culture guides for travelling in Korea. Checked January 2027.'}</p>
<div class="rel-list">{rows}</div>
</article>
<section class="cta"><h2>{'통합 허브에서 이어 보기' if ko else 'Keep going on the hub'}</h2>
<a class="btn" href="{('/apps/global/?c=kr' if ko else '/en/apps/global/?c=kr')}">{'한국 허브 열기 →' if ko else 'Open the Korea hub →'}</a></section>
"""
    return shell(lang, f"{KO_DIR}/", f"{EN_DIR}/", "한국 실전 가이드" if ko else "Korea field guides",
                 "한국 여행·출장 교통·결제·문화 실전 가이드" if ko else "Korea travel and business field guides: transport, payment, culture", body)


def add_sitemap(langs):
    p = os.path.join(ROOT, "sitemap.xml")
    s = open(p, encoding="utf-8").read()
    add = []
    for lang, gs in langs.items():
        dirid = KO_DIR if lang == "ko" else EN_DIR
        for path in [f"{dirid}/"] + [f"{dirid}/{g['id']}/" for g in gs]:
            u = f"{SITE}/{path}"
            if f"<loc>{u}</loc>" not in s:
                add.append(f'  <url><loc>{u}</loc><lastmod>2027-01-02</lastmod><changefreq>weekly</changefreq><priority>0.7</priority></url>')
    if add:
        s = s.replace("</urlset>", "\n".join(add) + "\n</urlset>")
        open(p, "w", encoding="utf-8").write(s)
    return len(add)


def main():
    langs = {}
    raw = json.load(open(os.path.join(ROOT, "assets", "hub", "src", "guides.json"), encoding="utf-8"))
    for lang in ("ko", "en"):
        d = load(lang)
        paras = {g["id"]: g["paras"] for g in raw.get(f"{lang}-kr", [])}
        gs = [dict(g, paras=paras.get(g["id"], [])) for g in d["guides"]]
        langs[lang] = gs
        dirid = KO_DIR if lang == "ko" else EN_DIR
        base = os.path.join(ROOT, dirid)
        os.makedirs(base, exist_ok=True)
        for g in gs:
            dd = os.path.join(base, g["id"])
            os.makedirs(dd, exist_ok=True)
            html_txt = guide_page(lang, g, gs)
            open(os.path.join(dd, "index.html"), "w", encoding="utf-8").write(html_txt)
            print(f"  {dirid}/{g['id']}/index.html  {len(html_txt)//1024}KB")
        lp = list_page(lang, gs)
        open(os.path.join(base, "index.html"), "w", encoding="utf-8").write(lp)
        print(f"  {dirid}/index.html  {len(lp)//1024}KB")
    print("  sitemap added", add_sitemap(langs))


if __name__ == "__main__":
    main()
