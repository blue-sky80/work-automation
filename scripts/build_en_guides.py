#!/usr/bin/env python3
"""Build the English guide pages: /en/apps/<hub>/guides/ and each guide.

    python3 scripts/build_en_guides.py            # both hubs
    python3 scripts/build_en_guides.py china

Each page carries the English title, summary and body, the related places with
their price and hours from the hub data, and a link to the full Korean guide.
"""
from __future__ import annotations

import html
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from esim_aff import CSS as ESIM_CSS, card as esim_card  # noqa: E402

import hashlib
from pathlib import Path as _Path

_VISITS_JS = _Path(__file__).resolve().parents[1] / "assets" / "hub" / "fn-visits.js"
VISITS_TAG = ('<script>window.FN_VISITS_ENDPOINT=\'https://script.google.com/macros/s/'
              'AKfycbzy6eb42LvUh2YarVsm6QoyMSWhsAqdO-P7jXxKmnFD6aci2KCC1sX_eEVniyARH-BZ/exec\';</script>\n'
              '<script src="/assets/hub/fn-visits.js?v=%s" defer></script>'
              % hashlib.sha1(_VISITS_JS.read_bytes()).hexdigest()[:8])


ROOT = Path(__file__).resolve().parents[1]
# English guide source (meta + place files) lives inside the repo, so a fresh clone
# can rebuild every English guide page without anything from the workspace
DATA = ROOT / "assets" / "hub" / "src" / "en_data"
SITE = "https://opennoteworks.com"
ADS = ('<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js'
       '?client=ca-pub-6474545957773014" crossorigin="anonymous"></script>')

HUBS = {
    "kagoshima": {
        "city": "Kagoshima", "local": "鹿児島",
        "en_base": "/en/apps/japan/kagoshima",
        "ko_base": "/apps/japan/kagoshima",
        # 2026-12-17 통합: 허브로 돌아가는 링크만 통합 주소로 (가이드 주소는 그대로 둔다)
        "hub_home": "/en/apps/global/?c=jp", "hub_places": "/en/apps/global/?c=jp&t=2",
        "meta": "kagoshima_meta.json",
    },
    "china": {
        "city": "China", "local": "西安 · 上海 · 青岛 · 烟台",
        "en_base": "/en/apps/china/xian-shanghai",
        "ko_base": "/apps/china/xian-shanghai",
        "hub_home": "/en/apps/global/", "hub_places": "/en/apps/global/?t=2",
        "meta": "china_meta.json",
    },
}


def esc(t) -> str:
    return html.escape(str(t or ""), quote=True)


# --- guide expansion (lead image, fact table, checklist, tips, FAQ) -----------
EXPAND = ROOT / "assets" / "hub" / "src" / "guide_expand"
IMG = "/assets/hub/img"


def load_images() -> dict:
    p = EXPAND / "images.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def load_expand(cc: str) -> dict:
    folder = EXPAND / f"en-{cc}"
    out: dict = {}
    if folder.is_dir():
        for p in sorted(folder.glob("*.json")):
            part = json.loads(p.read_text(encoding="utf-8"))
            for gid, entry in part.items():
                merged = out.setdefault(gid, {})
                for key, value in entry.items():
                    if key in ("more", "more2", "facts", "facts_extra", "check", "check_extra",
                               "tips", "tips_extra", "faq", "faq_extra") and isinstance(value, list):
                        merged[key] = (merged.get(key) or []) + value
                    else:
                        merged[key] = value
    return out


def figure_block(e: dict, imgs: dict) -> str:
    meta = imgs.get(e.get("img", "")) or {}
    if not meta:
        return ""
    cap = e.get("cap") or meta.get("cap_en", "")
    alt = e.get("alt") or meta.get("alt_en", "")
    return (f'<figure class="lead-fig"><img src="{IMG}/{esc(meta["file"])}" alt="{esc(alt)}" '
            f'width="{meta.get("w", 1100)}" height="{meta.get("h", 733)}" loading="eager" decoding="async">'
            f'<figcaption>{esc(cap)} · Field Note original image</figcaption></figure>')


def extra_blocks(e: dict, base_text: str = "") -> str:
    out = ""
    facts = (e.get("facts") or []) + (e.get("facts_extra") or [])
    check = (e.get("check") or []) + (e.get("check_extra") or [])
    tips = [t for t in (e.get("tips") or []) + (e.get("tips_extra") or [])
            if str(t)[:18] not in base_text]
    faq = (e.get("faq") or []) + (e.get("faq_extra") or [])
    if facts:
        rows = "".join(f'<tr><th>{esc(str(k))}</th><td>{esc(str(v))}</td></tr>' for k, v in facts)
        out += f'<h4>At a glance</h4><table><tbody>{rows}</tbody></table>'
    if check:
        out += "<h4>Before you go</h4><ul>" + "".join(f"<li>{esc(str(x))}</li>" for x in check) + "</ul>"
    if tips:
        out += "<h4>Easy to miss</h4>" + "".join(f'<div class="callout">{esc(str(x))}</div>' for x in tips)
    if faq:
        items = "".join(f'<details class="faq"><summary>{esc(str(q))}</summary>'
                        f'<div class="a">{esc(str(a))}</div></details>' for q, a in faq)
        out += f'<h4>Common questions</h4><div class="details-faq">{items}</div>'
    return out


def head(title: str, desc: str, canonical: str, ko: str, en: str, city: str, image: str = "") -> str:
    og_image = f'<meta property="og:image" content="{esc(image)}">\n<meta name="twitter:image" content="{esc(image)}">\n' if image else ""
    return f'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="color-scheme" content="light dark">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="robots" content="index,follow,max-snippet:-1,max-image-preview:large">
<link rel="canonical" href="{canonical}">
<link rel="alternate" hreflang="ko" href="{ko}">
<link rel="alternate" hreflang="en" href="{en}">
<link rel="alternate" hreflang="x-default" href="{ko}">
<meta property="og:type" content="article">
<meta property="og:site_name" content="Field Note">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{canonical}">
<meta property="og:locale" content="en_US">
<meta property="og:locale:alternate" content="ko_KR">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(desc)}">
{og_image}<link rel="icon" type="image/svg+xml" href="/assets/hub/favicon.svg">
<link rel="stylesheet" href="/en/assets/hub.css">
<style>
.guidewrap{{max-width:760px;margin:0 auto;padding:0 15px}}
.ghero{{padding:26px 0 6px}}
.ghero .tag{{font-family:var(--mono);font-size:10px;letter-spacing:.16em;text-transform:uppercase;color:var(--muted)}}
.ghero h1{{font-family:var(--display);font-size:clamp(24px,5.6vw,32px);line-height:1.25;margin:6px 0 6px}}
.ghero p.lead{{font-size:14.5px;color:var(--ink2);margin:0 0 12px}}
.gbody{{font-size:15px;line-height:1.72;color:var(--ink2)}}
.gbody p{{margin:10px 0}}
.crumb{{font-family:var(--mono);font-size:10.5px;color:var(--muted);letter-spacing:.04em;padding:10px 0 0}}
.crumb a{{color:var(--muted)}}
.gcard{{border:1px solid var(--line);border-radius:12px;background:var(--card);padding:12px;margin-top:8px;box-shadow:var(--shadow)}}
.gcard b{{display:block;font-size:14px}}
.gcard small{{display:block;color:var(--muted);font-size:11.5px;margin-top:1px}}
.gcard .price{{font-family:var(--mono);font-weight:700;color:var(--red2);font-size:12px;float:right}}
.glist a{{display:block;padding:9px 0;border-top:1px dashed var(--line);font-size:13.5px}}
.glist a small{{display:block;color:var(--muted);font-size:11.5px;margin-top:1px}}
.lead-fig{{margin:14px 0 18px}}
.lead-fig img{{display:block;width:100%;height:auto;border:1px solid var(--line);border-radius:14px}}
.lead-fig figcaption{{margin:6px 2px 0;font-size:11.5px;line-height:1.55;color:var(--muted)}}
.gbody h4{{margin:22px 0 8px;padding-left:9px;border-left:3px solid var(--red);font-size:14px;font-weight:800;color:var(--ink)}}
.gbody table{{width:100%;border-collapse:collapse;font-size:12.8px;margin:0 0 14px}}
.gbody th,.gbody td{{padding:8px 9px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}}
.gbody th{{background:var(--card2);color:var(--muted);font-size:11.5px;font-weight:700}}
.callout{{margin:0 0 12px;padding:11px 13px;border-left:3px solid var(--gold);border-radius:0 10px 10px 0;background:var(--goldsoft);font-size:13.5px;line-height:1.66;color:var(--ink2)}}
.details-faq{{border-top:1px solid var(--line)}}
.gbody details.faq{{border-bottom:1px solid var(--line)}}
.gbody details.faq summary{{cursor:pointer;padding:9px 0;font-size:14px;font-weight:700;color:var(--ink)}}
.gbody details.faq .a{{padding:0 0 10px 16px;font-size:13.6px;line-height:1.7;color:var(--ink2)}}
.gbody ul{{padding-left:20px;margin:0 0 14px}}
.gbody li{{margin:0 0 6px}}
{ESIM_CSS}
</style>
{ADS}
</head>
<body>
<div class="topbar"><div class="wrap topbar-in">
  <a class="brand" href="/en/"><span class="seal" aria-hidden="true">田<br>帖</span>Field Note</a>
  <span class="crumb" style="padding:0">EN · {esc(city)}</span>
  <nav class="langswitch" aria-label="Language">
    <a href="{ko}" hreflang="ko" lang="ko">🇰🇷 한국어</a>
    <a href="{en}" hreflang="en" lang="en" class="on" aria-current="page">🇺🇸 English</a>
  </nav>
</div></div>
'''


def page(hub: str, cfg: dict, *, title: str, desc: str, canonical: str, ko: str, en: str, body: str, jsonld: dict, image: str = "") -> str:
    out = head(title, desc, canonical, ko, en, cfg["city"], image)
    out += f'<main class="guidewrap">\n{body}\n</main>\n'
    out += f'''<footer class="sitefoot"><div class="wrap">
<p><span class="seal2">田帖</span>Field Note — {esc(cfg["city"])} travel &amp; business hub. Figures checked December 2026, last updated 2026-12-20.</p>
<p>Prices, hours and policies change. Check the official channel before you book or pay.</p>
<p><a href="{cfg["hub_home"]}">The hub</a> · <a href="{cfg["en_base"]}/guides/">All guides</a> ·
<a href="{cfg["ko_base"]}/guides/" hreflang="ko" lang="ko">한국어 가이드</a> · <a href="/en/about/">About</a> · <a href="/en/about/#contact">Contact</a> · <a href="/en/privacy/">Privacy</a> · <a href="/en/terms/">Terms</a> · <a href="/sitemap.xml">Sitemap</a></p>
</div></footer>
<script type="application/ld+json">{json.dumps(jsonld, ensure_ascii=False)}</script>
{VISITS_TAG}
</body>
</html>'''
    return out


def paras(text: str) -> str:
    """One <p> per blank-line-separated block; an empty field keeps its empty <p>
    so a short guide still renders exactly as it did before."""
    blocks = [b.strip() for b in (text or "").split("\n\n") if b.strip()]
    if not blocks:
        return "<p></p>"
    return "".join(f"<p>{esc(b)}</p>" for b in blocks)


def build(hub: str) -> None:
    cfg = HUBS[hub]
    meta = json.loads((DATA / cfg["meta"]).read_text(encoding="utf-8"))
    places = {}
    for i in range(1, 9):
        p = DATA / f"{hub}_{i}.json"
        if p.exists():
            for row in json.loads(p.read_text(encoding="utf-8")):
                places[row["id"]] = row
    cur = meta["currency"]["symbol"]
    guides = meta["guides"]
    exp = load_expand("jp" if hub == "kagoshima" else "cn")
    imgs = load_images()
    outdir = ROOT / "en" / "apps" / ("japan/kagoshima" if hub == "kagoshima" else "china/xian-shanghai") / "guides"
    outdir.mkdir(parents=True, exist_ok=True)

    def place_cards(ids):
        out = ""
        for pid in ids:
            p = places.get(pid)
            if not p:
                continue
            price = f'{cur}{p["price"]:,}' if p.get("price") else "Free"
            out += (f'<div class="gcard"><span class="price">{esc(price)}</span><b>{esc(p["name"])}</b>'
                    f'<small>{esc(p.get("local", ""))}{" · " if p.get("local") else ""}{esc(p.get("hours", ""))}</small>'
                    f'<p style="margin:6px 0 0;font-size:12.6px;color:var(--ink2)">{esc(p.get("desc", ""))}</p></div>')
        return out

    # one page per guide
    for g in guides:
        title = f'{g["title"]} — {cfg["city"]} | Field Note'
        desc = g["summary"]
        e = exp.get(g["id"]) or {}
        cc = "jp" if hub == "kagoshima" else "cn"
        esim = esim_card(cc, "en", g["id"])
        figure = figure_block(e, imgs)
        more = "".join(f"<p>{esc(str(p))}</p>" for p in (e.get("more") or []) + (e.get("more2") or []))
        base = "" if e.get("replace") else paras(g.get("body", ""))
        og_image = f"{SITE}{IMG}/{imgs[e['img']]['file']}" if e.get("img") and imgs.get(e["img"]) else ""
        en_url = f'{SITE}{cfg["en_base"]}/guides/{g["id"]}/'
        ko_url = f'{SITE}{cfg["ko_base"]}/guides/{g["id"]}/'
        body = f'''<p class="crumb"><a href="/en/">Field Note</a> / <a href="{cfg["hub_home"]}">{esc(cfg["city"])}</a> / <a href="{cfg["en_base"]}/guides/">Guides</a> / {esc(g.get("tag", ""))}</p>
<section class="ghero"><span class="tag">{esc(g.get("tag", "Guide"))}</span>
<h1>{esc(g["title"])}</h1>
<p class="lead">{esc(g["summary"])}</p></section>
<article class="card gbody">
{figure}
{esim}
{base}
{more}
{paras(g.get("more", ""))}
{extra_blocks(e, base)}
</article>
<h2 style="font-family:var(--display);font-size:19px;margin:18px 0 4px">Places in this guide</h2>
{place_cards(g.get("places", []))}
<div class="card" style="margin-top:14px"><p class="tiny" style="margin:0 0 6px">The full guide, with every table and phone number, is also on the Korean page.</p>
<a class="btn" href="{ko_url}" hreflang="ko" lang="ko">Read the full guide in Korean →</a>
<a class="btn" href="{cfg["hub_places"]}">Browse all places →</a></div>
<div class="glist" style="margin-top:16px"><a href="{cfg["en_base"]}/guides/">← All {len(guides)} guides</a></div>'''
        jsonld = {"@context": "https://schema.org", "@type": "Article", "headline": g["title"],
                  "description": g["summary"], "inLanguage": "en", "url": en_url,
                  "datePublished": "2026-12-09", "dateModified": "2026-12-09",
                  "author": {"@type": "Organization", "name": "Field Note"},
                  "isPartOf": {"@type": "WebSite", "name": 'Field Note travel & business hub', "url": SITE + "/en/apps/global/"}}
        htmlout = page(hub, cfg, title=title, desc=desc, canonical=en_url, ko=ko_url, en=en_url, body=body, jsonld=jsonld, image=og_image)
        d = outdir / g["id"]
        d.mkdir(parents=True, exist_ok=True)
        (d / "index.html").write_text(htmlout, encoding="utf-8")

    # index
    en_url = f'{SITE}{cfg["en_base"]}/guides/'
    ko_url = f'{SITE}{cfg["ko_base"]}/guides/'
    items = "".join(
        f'<a href="{cfg["en_base"]}/guides/{g["id"]}/">{esc(g["title"])}<small>{esc(g["summary"])}</small></a>'
        for g in guides)
    body = f'''<p class="crumb"><a href="/en/">Field Note</a> / <a href="{cfg["hub_home"]}">{esc(cfg["city"])}</a> / Guides</p>
<section class="ghero"><span class="tag">Field guides</span>
<h1>{len(guides)} guides to {esc(cfg["city"])}</h1>
<p class="lead">Money, transport, tickets and the practical things that decide a day — each on its own page, with the places it covers and their current prices and hours.</p></section>
<article class="card glist">{items}</article>
<div class="card" style="margin-top:14px"><a class="btn" href="{cfg["hub_home"]}">← Back to the hub</a>
<a class="btn" href="{ko_url}" hreflang="ko" lang="ko">한국어 가이드</a></div>'''
    jsonld = {"@context": "https://schema.org", "@type": "CollectionPage",
              "name": f'{len(guides)} guides to {cfg["city"]}', "url": en_url, "inLanguage": "en",
              "description": f'English field guides to {cfg["city"]}: money, transport, tickets and practical tips.'}
    (outdir / "index.html").write_text(page(hub, cfg, title=f'{len(guides)} guides to {cfg["city"]} — Field Note',
                                            desc=f'English field guides to {cfg["city"]}: money, transport, tickets and practical tips, each with the places it covers.',
                                            canonical=en_url, ko=ko_url, en=en_url, body=body, jsonld=jsonld), encoding="utf-8")
    print("built", hub, len(guides), "guides →", outdir)


if __name__ == "__main__":
    for h in sys.argv[1:] or ["kagoshima", "china"]:
        build(h)
