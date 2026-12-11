#!/usr/bin/env python3
"""Build the pre-unification static English hubs (/en/apps/...), kept for reference.

    python3 scripts/build_en_hubs.py --legacy china
    python3 scripts/build_en_hubs.py --legacy kagoshima

The live English hubs are now built by scripts/build_hub_pages.py with the same
engine as the Korean ones, so this script refuses to overwrite them unless it is
run with --legacy; without the flag it only prints what it would do.

Data lives in assets/hub/src/en_data/<hub>_meta.json and <hub>_1..10.json (places).
The page is rendered with static cards and guides for search engines, then the
shared /en/assets/hub.js takes over for filtering, the planner and the map.
"""
from __future__ import annotations

import html
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = "https://opennoteworks.com"
DATA = ROOT / "assets" / "hub" / "src" / "en_data"
ADS = ('<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js'
       '?client=ca-pub-6474545957773014" crossorigin="anonymous"></script>')

HUBS = {
    "kagoshima": {
        "url": "/en/apps/japan/kagoshima/",
        "ko_url": "/apps/japan/kagoshima/",
        "title": "Kagoshima Travel & Business Hub — 81 places, tickets, courses, route map and 13 guides",
        "desc": ("Kagoshima in English: 81 places with 2026 prices and hours — Sakurajima, Ibusuki sand baths, Kirishima, "
                 "the Satsuma peninsula and Yakushima — plus a yen budget sheet, course planner, route map and 13 field guides."),
        "city_chip": "🌋 Kagoshima",
        "out": "en/apps/japan/kagoshima/index.html",
        "ko_out": "apps/japan/kagoshima/index.html",
        "guide_base": "/en/apps/japan/kagoshima/guides/",
    },
    "china": {
        "url": "/en/apps/china/xian-shanghai/",
        "ko_url": "/apps/china/xian-shanghai/",
        "title": "China Travel & Business Hub — Xi'an, Shanghai, Qingdao & Yantai: 365 places and 69 guides",
        "desc": ("Xi'an (98), Shanghai (91), Qingdao (87) and Yantai (89) in English: yuan budget sheet with the 3% Alipay fee above ¥200, "
                 "tickets and opening hours, a traveler/resident course planner, a numbered-pin route map and 69 field guides."),
        "city_chip": "",
        "out": "en/apps/china/xian-shanghai/index.html",
        "ko_out": "apps/china/xian-shanghai/index.html",
        "guide_base": "/en/apps/china/xian-shanghai/guides/",
    },
}


def load(hub: str) -> dict:
    meta = json.loads((DATA / f"{hub}_meta.json").read_text(encoding="utf-8"))
    places = []
    for i in range(1, 11):
        p = DATA / f"{hub}_{i}.json"
        if p.exists():
            places += json.loads(p.read_text(encoding="utf-8"))
    if hub == "china":
        raw = json.loads((DATA / "china_raw.json").read_text(encoding="utf-8"))
        xa_ids = {p["id"] for p in raw["CP"]} | {p["id"] for p in raw["XH_NEW"]["xian"]}
        coords = {}
        for key, mp in (("MP", raw["MP"]), ("SHMP", raw["SHMP"])):
            for pid, v in mp.items():
                coords[pid] = (v.get("lat"), v.get("lon"))
        for p in raw["XH_NEW"]["xian"] + raw["XH_NEW"]["sh"]:
            coords[p["id"]] = (p.get("lat"), p.get("lon"))
        for p in places:
            if p["id"].startswith("qd-"):
                p["city"] = "qd"
            elif p["id"].startswith("yt-"):
                p["city"] = "yt"
            else:
                p["city"] = "xian" if p["id"] in xa_ids else "sh"
            lat, lon = coords.get(p["id"], (None, None))
            if lat is None and p["id"].startswith("xa-"):
                p["_area"] = "xixian"
            p.setdefault("lat", lat)
            p.setdefault("lon", lon)
            pre = {"xian": "xa-", "sh": "sh-", "qd": "qd-", "yt": "yt-"}[p["city"]]
            p["area"] = pre + p.get("area", "city")
    meta["places"] = places
    return meta


def esc(t) -> str:
    return html.escape(str(t if t is not None else ""), quote=True)


def card(p: dict, meta: dict) -> str:
    cur = meta["currency"]["symbol"]
    cats = {c["key"]: c["name"] for c in meta["cats"]}
    areas = {a["key"]: a["name"] for a in meta["areas"]}
    price = f'{cur}{p["price"]:,}' if p.get("price") else (p.get("priceNote") or "Free")
    meta_bits = [f'<span class="badge g{p.get("grade", 3)}">Grade {p.get("grade", 3)}</span>',
                 f'<span class="badge">{esc(cats.get(p.get("cat"), ""))}</span>']
    if p.get("hours"):
        meta_bits.append(f'<span class="badge">{esc(p["hours"])}</span>')
    if p.get("mins"):
        meta_bits.append(f'<span class="badge">{p["mins"]} min</span>')
    return f'''<article class="spot" data-id="{esc(p["id"])}">
<div class="spot-h"><span class="ic" aria-hidden="true">{esc((p.get("local") or "·")[:1])}</span>
<div class="t"><b>{esc(p["name"])}</b><small>{esc(p.get("local", ""))}{" · " if p.get("local") else ""}{esc(areas.get(p.get("area", p.get("cat")), ""))}</small></div>
<div class="p">{esc(price)}<small>{"" if not p.get("price") else f'{p["price"] * meta["currency"]["rate"]:,.0f} KRW'}</small></div></div>
<p class="spot-d">{esc(p.get("desc", ""))}</p>
<div class="spot-meta">{''.join(meta_bits)}</div>
<div class="spot-act"><button type="button" class="mini" data-sel="{esc(p["id"])}">＋ Add to route</button>
<button type="button" class="mini" data-open="{esc(p["id"])}">Details</button></div>
</article>'''


def guide_item(g: dict, meta: dict, base: str) -> str:
    return f'''<details class="guide" id="{esc(g["id"])}"><summary><span><span class="gt">{esc(g["title"])}</span><span class="gs">{esc(g["summary"])}</span></span><span class="gc">{esc(g.get("tag", "Guide"))}</span></summary>
<div class="gbody"><p>{esc(g.get("body", g["summary"]))}</p><p><a href="{esc(base + g["id"] + "/")}">Read the full guide →</a></p></div></details>'''


def render(hub: str) -> None:
    cfg = HUBS[hub]
    meta = load(hub)
    cur = meta["currency"]
    cities = meta.get("cities") or []
    # 상단 2행(도시 전환) — 한국어 허브와 같은 폼을 유지한다.
    CITY_ICON = {"xian": "🏮 ", "sh": "🏙️ ", "qd": "🍺 ", "yt": "🍷 "}
    CITY_LABEL = {"xian": "Xi'an", "sh": "Shanghai", "qd": "Qingdao", "yt": "Yantai"}
    if len(cities) > 1:
        city_chips = "".join(
            f'<button type="button" data-city="{esc(c["key"])}" aria-pressed="{"true" if i == 0 else "false"}">'
            f'{CITY_ICON.get(c["key"], "")}{esc(CITY_LABEL.get(c["key"]) or c.get("short") or c["name"])}</button>'
            for i, c in enumerate(cities))
    else:
        city_chips = f'<span class="fn-city on" aria-current="page">{esc(cfg["city_chip"])}</span>'
    if hub == "china":
        countries = ('<span class="fn-country on" aria-current="page">🇨🇳 China</span>'
                     f'<a class="fn-country" href="{SITE}/en/apps/japan/kagoshima/">🇯🇵 Japan</a>')
    else:
        countries = (f'<a class="fn-country" href="{SITE}/en/apps/china/xian-shanghai/">🇨🇳 China</a>'
                     '<span class="fn-country on" aria-current="page">🇯🇵 Japan</span>')
    cat_chips = "".join(f'<button type="button" class="chip" data-cat="{esc(c["key"])}">{esc(c["name"])}</button>' for c in meta["cats"])
    grade_chips = "".join(
        f'<button type="button" class="chip" data-grade="{g}">{label}</button>'
        for g, label in ((1, "Grade 1 · must-see"), (2, "Grade 2 · recommended"), (3, "Grade 3 · if time")))
    static_cards = "\n".join(card(p, meta) for p in meta["places"])
    static_guides = "\n".join(guide_item(g, meta, cfg["guide_base"]) for g in meta["guides"])
    static_faq = "\n".join(f'<details class="faq"><summary>{esc(f["q"])}</summary><div class="a">{esc(f["a"])}</div></details>' for f in meta["faq"])
    hero_art = ""
    if hub == "china":
        art_file = DATA / "china_hero_art.html"
        if art_file.exists():
            hero_art = art_file.read_text(encoding="utf-8").strip()
    hero_pills = "".join(
        f'<span class="pill">{p}</span>' for p in meta.get("heroPills", [])
    )
    guide_count = len(meta["guides"])
    place_total = len(meta["places"])

    page = f'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="color-scheme" content="light dark">
<title>{esc(cfg["title"])}</title>
<meta name="description" content="{esc(cfg["desc"])}">
<meta name="robots" content="index,follow,max-snippet:-1,max-image-preview:large">
<meta name="theme-color" content="#f4ecdc">
<link rel="canonical" href="{SITE}{cfg["url"]}">
<link rel="alternate" hreflang="ko" href="{SITE}{cfg["ko_url"]}">
<link rel="alternate" hreflang="en" href="{SITE}{cfg["url"]}">
<link rel="alternate" hreflang="x-default" href="{SITE}{cfg["ko_url"]}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Field Note">
<meta property="og:title" content="{esc(cfg["title"])}">
<meta property="og:description" content="{esc(cfg["desc"])}">
<meta property="og:url" content="{SITE}{cfg["url"]}">
<meta property="og:locale" content="en_US">
<meta property="og:locale:alternate" content="ko_KR">
<meta name="twitter:card" content="summary">
<meta name="twitter:title" content="{esc(cfg["title"])}">
<meta name="twitter:description" content="{esc(cfg["desc"])}">
<link rel="icon" type="image/svg+xml" href="/apps/china/xian-shanghai/favicon.svg">
<link rel="apple-touch-icon" href="/apps/china/xian-shanghai/apple-touch-icon.png">
<link rel="stylesheet" href="/en/assets/hub.css">
{ADS}
</head>
<body>
<div class="fn-top">
  <div class="fn-row fn-row-1">
    <div class="fn-in">
      <a class="fn-brand" href="{SITE}/en/">
        <span class="fn-seal" aria-hidden="true">田<br>帖</span>
        <span class="fn-name">Field Note</span>
        <span class="fn-sub">Travel &amp; Business</span>
      </a>
      <nav class="fn-langs" aria-label="언어 / Language">
        <a href="{SITE}{cfg["ko_url"]}" hreflang="ko" lang="ko">🇰🇷 한국어</a>
        <a class="on" href="{SITE}{cfg["url"]}" hreflang="en" lang="en" aria-current="page">🇺🇸 English</a>
      </nav>
    </div>
  </div>
  <div class="fn-row fn-row-2">
    <div class="fn-in">
      <nav class="fn-countries" aria-label="나라 / Country">
        {countries}
      </nav>
      <span class="fn-sep" aria-hidden="true"></span>
      <div class="fn-cities" id="rgSwitch" role="group" aria-label="도시 / City">
        {city_chips}
      </div>
    </div>
  </div>
</div>

<header class="hero"><div class="wrap">
  <p class="jp">{esc(meta["local"])} · FIELD NOTE</p>
  <h1>{esc(meta["hubTitle"])}</h1>
  <p class="lead">{esc(meta["lead"])}</p>
  <div class="hero-meta">
    <span class="pill"><b>{place_total}</b> places</span>
    <span class="pill"><b>{guide_count}</b> guides</span>
    <span class="pill">6 tools</span>
    <span class="pill">prices &amp; hours · Dec 2026</span>
    {hero_pills}
  </div>
</div>
{hero_art}
</header>

<nav class="tabbar" aria-label="Tools"><div class="wrap tabbar-inner">
  <button class="tab" id="tab-1" role="tab" aria-selected="true"><span class="tn">01</span> Money</button>
  <button class="tab" id="tab-2" role="tab" aria-selected="false"><span class="tn">02</span> Places</button>
  <button class="tab" id="tab-3" role="tab" aria-selected="false"><span class="tn">03</span> Checklist</button>
  <button class="tab" id="tab-4" role="tab" aria-selected="false"><span class="tn">04</span> Planner</button>
  <button class="tab" id="tab-5" role="tab" aria-selected="false"><span class="tn">05</span> Route map</button>
  <button class="tab" id="tab-6" role="tab" aria-selected="false"><span class="tn">06</span> Guides</button>
</div></nav>

<main class="wrap">
<!-- 01 MONEY -->
<section class="panel on" id="panel-1" aria-labelledby="tab-1">
  <div class="panel-h"><span class="num">01 · MONEY</span><h2>Yen, cards and the real cost of a day</h2>
    <p>Edit the rate to your card or cash rate; everything else recalculates.</p></div>
  <div class="grid g2">
    <div class="card">
      <span class="tag">Exchange</span>
      <div class="ratebig"><span class="v" id="rateShow">{cur["rate"]}</span><span class="u" id="rateUnit">KRW per 1 {cur["code"]}</span></div>
      <p class="tiny" id="rateHint"></p>
      <div class="hr"></div>
      <div class="field"><label for="rate">Rate (KRW per 1 {cur["code"]})</label>
        <input id="rate" type="number" inputmode="decimal" min="0.01" step="0.01" value="{cur["rate"]}"></div>
      <div class="conv">
        <div class="field"><label for="amount">{cur["code"]} amount</label><input id="amount" type="number" inputmode="decimal" value="100"></div>
        <div class="swap" aria-hidden="true" style="display:grid;place-items:center">⇄</div>
        <div class="field"><label for="amountOut">KRW</label><input id="amountOut" readonly></div>
      </div>
      <div class="conv" style="margin-top:10px">
        <div class="field"><label for="krwIn">KRW amount</label><input id="krwIn" type="number" inputmode="decimal" value="10000"></div>
        <div class="swap" aria-hidden="true" style="display:grid;place-items:center">⇄</div>
        <div class="field"><label for="cnyOut">{cur["code"]}</label><input id="cnyOut" readonly></div>
      </div>
    </div>
    <div class="card">
      <span class="tag">Card &amp; payment fees</span>
      <h3>What a card payment really costs</h3>
      <div class="field"><label for="feeAmount">Payment in {cur["code"]} (cash or card)</label>
        <input id="feeAmount" type="number" inputmode="decimal" step="10" value="300"></div>
      <div id="feeOut" class="rows" style="margin-top:8px"></div>
      <p class="tiny">Many Korean cards add 1–2% on overseas spending; add your card's fee on top of the figure above.</p>
    </div>
  </div>
  <div class="grid g2" style="margin-top:12px">
    <div class="card">
      <span class="tag">Typical prices</span><h3>What things cost</h3>
      <div class="rows" id="quickList"></div>
      <p class="tiny">Official prices as of December 2026. Editable rate applied.</p>
    </div>
    <div class="card">
      <span class="tag">Budget</span><h3>A day-by-day estimate</h3>
      <div class="grid" style="grid-template-columns:1fr 1fr;gap:8px">
        <div class="field"><label for="nights">Nights</label><input id="nights" type="number" min="0" max="14" value="{meta["budgetDefault"]["nights"]}"></div>
        <div class="field"><label for="people">People</label><input id="people" type="number" min="1" max="10" value="{meta["budgetDefault"]["people"]}"></div>
        <div class="field"><label for="hotel">Hotel per night ({cur["symbol"]})</label><input id="hotel" type="number" step="500" value="{meta["budgetDefault"]["hotel"]}"></div>
        <div class="field"><label for="food">Food per day / person</label><input id="food" type="number" step="500" value="{meta["budgetDefault"]["food"]}"></div>
        <div class="field"><label for="move">Local transport per day / person</label><input id="move" type="number" step="100" value="{meta["budgetDefault"]["move"]}"></div>
      </div>
      <div id="budgetOut" class="rows" style="margin-top:10px"></div>
    </div>
  </div>
</section>

<!-- 02 PLACES -->
<section class="panel" id="panel-2" aria-labelledby="tab-2">
  <div class="panel-h"><span class="num">02 · PLACES</span><h2>Every place, four ways to browse</h2>
    <p><span data-city-count>0</span> places in <span data-city-name>Kagoshima</span>. Group by category, area, grade or your own rating.</p></div>
  <div class="findbar">
    <div class="findbox"><span aria-hidden="true">⌕</span><input id="search" type="search" placeholder="Search night view, free, museum, noodles…" aria-label="Search places"><button class="sx" type="button" id="searchClear" aria-label="Clear">✕</button></div>
    <span class="tiny" id="spotCount"></span>
  </div>
  <div class="chips" style="margin-bottom:8px">
    <button type="button" class="chip" data-view="cat">📂 Category</button>
    <button type="button" class="chip" data-view="area">📍 Area</button>
    <button type="button" class="chip" data-view="grade">🏅 Grade</button>
    <button type="button" class="chip" data-view="rating">⭐ Rating</button>
  </div>
  <div class="chips" style="margin-bottom:6px"><button type="button" class="chip" data-cat="all">All categories</button>{cat_chips}</div>
  <div class="chips" style="margin-bottom:10px"><button type="button" class="chip" data-grade="all">All grades</button>{grade_chips}</div>
  <div class="card" style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:10px">
    <span class="tiny">On your route: <b data-selcount>0</b> places · <b data-seltotal>¥0</b> (<span data-selkrw>0 KRW</span>)</span>
    <a class="btn sm" href="#panel-4" data-goto="4">Open the planner →</a>
  </div>
  <div id="spotList">
{static_cards}
  </div>
</section>

<!-- 03 CHECKLIST -->
<section class="panel" id="panel-3" aria-labelledby="tab-3">
  <div class="panel-h"><span class="num">03 · CHECKLIST</span><h2>Before you fly</h2>
    <p>Saved in this browser only. Nothing is sent anywhere.</p></div>
  <div class="card">
    <div class="ckprog"><span class="tiny" id="ckCount"></span><div class="bar"><i id="ckBar"></i></div><span class="tiny mono" id="ckPct">0%</span></div>
    <button type="button" class="btn sm" id="ckReset">Clear all</button>
    <div id="ckList"></div>
  </div>
</section>

<!-- 04 PLANNER -->
<section class="panel" id="panel-4" aria-labelledby="tab-4">
  <div class="panel-h"><span class="num">04 · PLANNER</span><h2>Turn the list into days</h2>
    <p>Traveler or resident, with closure warnings on the weekday you start.</p></div>
  <div class="card">
    <div class="chips" style="margin-bottom:10px">
      <button type="button" class="chip" data-mode="traveler" aria-pressed="true">✈️ Traveler</button>
      <button type="button" class="chip" data-mode="resident" aria-pressed="false">🏠 Resident</button>
    </div>
    <div class="grid" style="grid-template-columns:1fr auto;gap:10px;align-items:end">
      <div class="field"><label for="daySelect">Day 1 starts on</label><select id="daySelect"></select></div>
      <div class="chips"><button type="button" class="btn sm" id="dayMinus">−</button><span class="tiny" id="dayCount" style="align-self:center">2 days</span><button type="button" class="btn sm" id="dayPlus">＋</button></div>
    </div>
    <div class="hr"></div>
    <div class="courseList" id="courseList"></div>
  </div>
  <div id="planOut" style="margin-top:12px"></div>
</section>

<!-- 05 MAP -->
<section class="panel" id="panel-5" aria-labelledby="tab-5">
  <div class="panel-h"><span class="num">05 · ROUTE MAP</span><h2>Numbered pins on real coordinates</h2>
    <p>Tap a pin or a chip to add it to the route; the order you add them is the order you walk.</p></div>
  <div class="chips" style="margin-bottom:10px">
    <button type="button" class="chip" data-trans="transit" aria-pressed="true">🚇 Transit</button>
    <button type="button" class="chip" data-trans="walk" aria-pressed="false">🚶 Walk</button>
    <button type="button" class="chip" data-trans="drive" aria-pressed="false">🚗 Car</button>
  </div>
  <div class="maplayout">
    <div>
      <div class="mpstage" id="mpStage">
        <svg id="mpSvg" viewBox="0 0 600 420" role="img" aria-label="Schematic map of {esc(meta["cityName"])}"><g id="mpWorld"></g></svg>
      </div>
      <div class="legend"><span><i style="background:var(--red)"></i>Grade 1</span><span><i style="background:var(--gold)"></i>Grade 2</span><span><i style="background:#8b8175"></i>Grade 3</span><span>Small pins are not on the route yet</span></div>
      <div class="card" style="margin-top:10px"><span class="tag">Legs</span><div class="rows" id="mpLegs"></div></div>
    </div>
    <div class="card">
      <span class="tag">Places</span>
      <p class="tiny" style="margin:4px 0 8px">Tap once to add; tap again to open the details.</p>
      <div class="spotlist" id="mpChips"></div>
    </div>
  </div>
</section>

<!-- 06 GUIDES -->
<section class="panel" id="panel-6" aria-labelledby="tab-6">
  <div class="panel-h"><span class="num">06 · GUIDES &amp; FAQ</span><h2>{guide_count} field guides</h2>
    <p>Each guide also has its own page you can share. Prices and hours as of December 2026.</p></div>
  <div class="card">
    <div class="guide-list" id="guideList">
{static_guides}
    </div>
  </div>
  <div class="card" style="margin-top:12px">
    <h3>FAQ</h3>
    <div id="faqList">
{static_faq}
    </div>
  </div>
</section>
</main>

<footer class="sitefoot"><div class="wrap">
  <p><span class="seal2">田帖</span>Field Note — Asia travel &amp; business hub. Figures checked December 2026, last updated 2026-12-09.</p>
  <p>Prices, hours, closing days and policies change. Check the official channel before you book or pay. This site organizes information; it does not take bookings.</p>
  <p>Advertising and affiliate slots are marked AD; bookings through affiliate links may earn a commission at no extra cost to you.</p>
  <p><button type="button" class="fbpill" id="fbOpen">💬 Private feedback</button>
     <button type="button" class="fbpill" id="sosOpen">🆘 Emergency card</button></p>
  <p><a href="/en/apps/{'china/xian-shanghai' if hub == 'china' else 'japan/kagoshima'}/guides/">All guides</a> ·
     <a href="/en/about/">About</a> · <a href="/en/privacy/">Privacy</a> · <a href="/sitemap.xml">Sitemap</a> ·
     <a href="{cfg["ko_url"]}" hreflang="ko" lang="ko">한국어</a></p>
</div></footer>

<button class="totop" id="totop" aria-label="Back to top">↑</button>

<dialog id="placeDlg"><div id="placeDlgBody"></div></dialog>
<dialog id="sosDlg">
  <div class="dlg-h"><div class="t"><span class="k">Emergency</span><h3>If something happens</h3></div><button class="dlg-x" data-close aria-label="Close">✕</button></div>
  <div class="dlg-body" id="sosBody"></div>
  <div class="dlg-foot"><button type="button" class="btn" data-close>Close</button></div>
</dialog>
<dialog id="fbDlg">
  <div class="dlg-h"><div class="t"><span class="k">Private</span><h3>Feedback &amp; corrections</h3></div><button class="dlg-x" data-close aria-label="Close">✕</button></div>
  <div class="dlg-body">
    <p class="tiny">Corrections and suggestions go only to the operator. Write what you saw and, if you want a reply, how to reach you.</p>
    <div class="field"><label for="fbBody">Message</label><textarea id="fbBody" rows="4" placeholder="The aquarium closed at 17:00, not 18:00…"></textarea></div>
    <div class="field" style="margin-top:8px"><label for="fbContact">Contact (optional)</label><input id="fbContact" type="text" placeholder="email or phone"></div>
    <p class="tiny" id="fbMsg" role="status"></p>
  </div>
  <div class="dlg-foot"><button type="button" class="btn primary" id="fbSend">Copy message</button><button type="button" class="btn" data-close>Close</button></div>
</dialog>

<script>window.HUB = {json.dumps(meta, ensure_ascii=False)};</script>
<script src="/en/assets/hub.js"></script>
<script type="application/ld+json">
{json.dumps({"@context": "https://schema.org", "@type": "CollectionPage", "name": meta["hubTitle"],
             "url": SITE + cfg["url"], "inLanguage": "en", "description": cfg["desc"],
             "about": {"@type": "Place", "name": meta["cityName"]}}, ensure_ascii=False)}
</script>
</body>
</html>
'''
    out = ROOT / cfg["out"]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    print("wrote", out, len(page), "chars")


if __name__ == "__main__":
    # The live /en hubs come from build_hub_pages.py (one engine for all four hubs).
    # This older static builder would replace them with the pre-unification page, so
    # it writes only when asked for explicitly.
    if "--legacy" not in sys.argv[1:]:
        print("build_en_hubs.py is the pre-unification English builder; it is kept for reference only.")
        print("The live /en hubs are built by scripts/build_hub_pages.py.")
        print("Run  python3 scripts/build_en_hubs.py --legacy china|kagoshima  only to")
        print("regenerate the old static page on purpose (it will overwrite the live file).")
        sys.exit(0)
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    for name in args or ["kagoshima"]:
        render(name)
