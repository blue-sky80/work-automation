#!/usr/bin/env python3
"""Build the English static pages (home is authored directly) — about, privacy, terms.

Reads the Korean about/privacy/terms pages for their CSS and shell, replaces the head
metadata and the whole body with English copy, adds hreflang pairs and the
KO/EN language switch. Writes repo/en/about/index.html, repo/en/privacy/index.html
and repo/en/terms/index.html.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = "https://opennoteworks.com"

import hashlib as _hashlib

_VISITS_JS = ROOT / "assets" / "hub" / "fn-visits.js"
VISITS_TAG = ('<script>window.FN_VISITS_ENDPOINT=\'https://script.google.com/macros/s/'
              'AKfycbzy6eb42LvUh2YarVsm6QoyMSWhsAqdO-P7jXxKmnFD6aci2KCC1sX_eEVniyARH-BZ/exec\';</script>\n'
              '<script src="/assets/hub/fn-visits.js?v=%s" defer></script>'
              % _hashlib.sha1(_VISITS_JS.read_bytes()).hexdigest()[:8])


LANG_SWITCH_CSS = """
.langswitch{display:inline-flex; gap:3px; border:1px solid var(--line); border-radius:999px; padding:3px; background:var(--card2); font-family:var(--mono); font-size:10.5px}
.langswitch a{padding:3px 8px; border-radius:999px; color:var(--ink2); line-height:1.4}
.langswitch a.on{background:var(--red); color:#fff6ea; font-weight:700}
.langswitch a:hover{text-decoration:none; color:var(--red2)}
.langswitch a.on:hover{color:#fff6ea}
"""

SWITCH_KO = '<a href="{ko}" hreflang="ko" lang="ko">🇰🇷 한국어</a>'
SWITCH_EN = '<a href="{en}" hreflang="en" lang="en" class="on" aria-current="page">🇺🇸 English</a>'


def head_replace(src: str, *, title: str, desc: str, canonical: str, ko: str, en: str, locale_alt: bool = True) -> str:
    src = re.sub(r"<title>.*?</title>", f"<title>{title}</title>", src, count=1, flags=re.S)
    src = re.sub(r'<meta name="description" content="[^"]*">', f'<meta name="description" content="{desc}">', src, count=1)
    src = re.sub(r'<html lang="ko">', '<html lang="en">', src, count=1)
    src = re.sub(r'<link rel="canonical" href="[^"]*">',
                 f'<link rel="canonical" href="{canonical}">\n'
                 f'<link rel="alternate" hreflang="ko" href="{ko}">\n'
                 f'<link rel="alternate" hreflang="en" href="{en}">\n'
                 f'<link rel="alternate" hreflang="x-default" href="{ko}">', src, count=1)
    src = re.sub(r'<meta property="og:title" content="[^"]*">', f'<meta property="og:title" content="{title}">', src, count=1)
    src = re.sub(r'<meta property="og:description" content="[^"]*">', f'<meta property="og:description" content="{desc}">', src, count=1)
    src = re.sub(r'<meta property="og:url" content="[^"]*">', f'<meta property="og:url" content="{canonical}">', src, count=1)
    src = re.sub(r'<meta property="og:site_name" content="[^"]*">', '<meta property="og:site_name" content="Field Note">', src, count=1)
    src = re.sub(r'<meta property="og:locale" content="[^"]*">',
                 '<meta property="og:locale" content="en_US">\n<meta property="og:locale:alternate" content="ko_KR">', src, count=1)
    src = re.sub(r'<meta name="twitter:title" content="[^"]*">', f'<meta name="twitter:title" content="{title}">', src, count=1)
    src = re.sub(r'<meta name="twitter:description" content="[^"]*">', f'<meta name="twitter:description" content="{desc}">', src, count=1)
    src = re.sub(r'<meta name="author" content="[^"]*">', '<meta name="author" content="Field Note">', src, count=1)
    src = src.replace("</style>", LANG_SWITCH_CSS + "</style>", 1)
    return src


def header_nav(ko_home: str, en_home: str, en_hub_cn: str, en_hub_jp: str, en_guides: str) -> str:
    return (
        '<header class="top"><div class="wrap bar">'
        f'<a class="brand" href="{en_home}"><span class="seal" aria-hidden="true">田<br>帖</span>Field Note</a>'
        f'<nav class="langswitch" aria-label="Language">{SWITCH_KO.format(ko=ko_home)}{SWITCH_EN.format(en=en_home)}</nav>'
        f'<nav class="nav" aria-label="Site">'
        f'<a href="{en_home}">Home</a>'
        f'<a href="{en_hub_cn}">China hub</a>'
        f'<a href="{en_hub_jp}">Japan hub</a>'
        f'<a href="{en_guides}">All guides</a>'
        "</nav></div></header>"
    )


FOOT = (
    '<footer class="foot"><div class="wrap">'
    '<p><span class="seal2">田帖</span>Field Note — field notes for travel and business in Xi\'an, Shanghai, Qingdao, Yantai and Kagoshima</p>'
    '<p>Prices, hours, closing days and policies change with local conditions. Check the official channel once more before booking or paying. '
    'This site organizes information; it does not take bookings or payments.</p>'
    f'<p class="flinks"><a href="{SITE}/en/about/">About</a><span>·</span><a href="{SITE}/en/privacy/">Privacy</a>'
    f'<span>·</span><a href="{SITE}/en/terms/">Terms</a><span>·</span><a href="{SITE}/en/about/#contact">Contact</a>'
    f'<span>·</span><a href="{SITE}/sitemap.xml">Sitemap</a><span>·</span><a href="{SITE}/" hreflang="ko" lang="ko">한국어</a></p>'
    '<p class="tiny" style="margin-top:9px">Advertorial and affiliate slots are marked AD; bookings through affiliate links may earn a commission. '
    'Prices follow official rates. © 2026 Field Note</p>'
    "</div></footer>"
)


ABOUT_BODY = """<body>
{header}
<main class="wrap">
<section class="list-head">
  <p class="eyebrow">ABOUT · FIELD NOTE</p>
  <h1>Field Note</h1>
  <p class="lead">Numbers-first notes for travel and business in Xi'an, Shanghai, Qingdao, Yantai and Kagoshima — the fares, transfers,
    fees and closing days you actually check on the ground, calculated on one screen and written out in {total_guides} guides, in Korean and English.</p>
</section>

<figure class="lead-fig">
  <img src="{SITE}/assets/hub/img/xian-wall.jpg" alt="Cyclists on the Xi'an city wall at sunset" width="1100" height="733" loading="lazy" decoding="async">
  <figcaption>The cycle path on the Xi'an wall — 13.7 km, with sunset at 17:40 in winter · Field Note original image</figcaption>
</figure>

<article class="note legal">
  <h4>What this site is</h4>
  <p>Field Note is one hub with two countries. China holds {cn_places} places — {xian} in Xi'an, {sh} in Shanghai, {qd} in Qingdao and {yt} in Yantai —
    with <b>{cn_guides} field guides</b>; Kagoshima in Japan holds {jp_places} places with <b>{jp_guides} guides</b>. Every guide exists in Korean and in English,
    and each one carries a lead image, a fact table, a pre-departure checklist, on-the-ground tips and a short FAQ.</p>
  <p>Each hub carries six tools: money and currency (including the 3% Alipay fee above ¥200), tickets and experiences,
    a preparation checklist, a course planner, a numbered-pin route map, and guides with an FAQ. Guides can be read inside a hub,
    or opened as their own <b>individual page</b> so one address can be shared or found again later.</p>

  <h4>Who it is for</h4>
  <p>Three readers: someone on a first three-day visit, someone flying to Xi'an or Qingdao every month or two for work, and someone
    coming back with family. That is why judgement comes before atmosphere. What time the last airport train leaves, whether that museum
    closes on Mondays, when the card fee starts, how the route changes with a child in tow.</p>
  <p>Routes are built from Korea (Incheon), and the four Chinese cities are compared by high-speed rail and domestic flight rather than
    by assumption. Kagoshima is split into the city, Sakurajima, Ibusuki, Kirishima and Yakushima, with each day shaped around the
    ferry and train timetable.</p>

  <h4 id="editorial">How the information is checked</h4>
  <ul>
    <li><b>Official channels first</b> — airport, metro, railway, venue and municipal notices and fare tables are checked before blogs or reviews.</li>
    <li><b>Two sources, not one</b> — fares and hours are compared between the official site and the local notice; where they disagree, both are noted.</li>
    <li><b>Checked-on dates</b> — every guide notes its sources and the month it was checked. When a figure changes, it is corrected on the spot.</li>
    <li><b>Sourced figures</b> — values from an official notice are kept apart from general guidance, and anything unverified is left out or marked as unconfirmed.</li>
    <li><b>Regular refreshes</b> — exchange rates daily, one new guide each day, and a weekly pass over places, fares and policies.</li>
    <li><b>Reader corrections</b> — if what you saw on site differs, send it through the private feedback box in each hub. It is verified, fixed and dated.</li>
  </ul>

  <h4>Images and maps</h4>
  <p>Lead images are either made for Field Note or openly licensed photographs with the source and licence credited in the caption.
    Places without a usable photograph are described with figures and tables instead. Maps are built on OpenStreetMap, and where
    external map tiles are blocked — in the mini app, for example — a pre-rendered static map takes over.</p>

  <h4>Disclaimer</h4>
  <p>Fares, exchange rates, opening hours, closing days and entry rules change without notice. Every figure on Field Note reflects the moment it was checked;
    always confirm again with the venue or authority before you visit, book or pay. This site organizes information. It does not act as a booking,
    payment, insurance or visa service and is not responsible for their outcomes.</p>

  <h4>Advertising and affiliates</h4>
  <p>The site is supported by Google AdSense advertising and affiliate links to Klook, Trip.com and Airalo (eSIM). Ad slots and affiliate links are marked <b>AD</b>.
    Booking through an affiliate link never changes the price you pay; the site receives a commission. Advertising and affiliates do not affect
    what a guide says or the order it says it in, and the non-affiliate option is always given alongside.</p>

  <h4 id="contact">Contact</h4>
  <p>Corrections, suggestions and partnership questions go through the <b>💬 private feedback</b> box at the bottom of each hub.
    Messages reach only the operator, and the checked-on date of the guide is updated when a correction lands.</p>
  <div class="box">
    <p style="margin:0 0 8px"><b>Shortcuts</b></p>
    <p style="margin:0"><a href="{SITE}/en/apps/global/">China hub</a> ·
      <a href="{SITE}/en/apps/global/?c=jp">Kagoshima hub</a> ·
      <a href="{SITE}/en/apps/china/xian-shanghai/guides/">{cn_guides} China guides</a> ·
      <a href="{SITE}/en/apps/japan/kagoshima/guides/">{jp_guides} Kagoshima guides</a> ·
      <a href="{SITE}/en/terms/">Terms of use</a></p>
  </div>
</article>
</main>{foot}
<script type="application/ld+json">{{"@context":"https://schema.org","@type":"AboutPage","name":"About Field Note","url":"{SITE}/en/about/","description":"Field Note organizes travel and business information for Xi'an, Shanghai, Qingdao, Yantai and Kagoshima into local, numbers-first notes. What it contains, how it is checked, disclaimer, advertising and contact.","inLanguage":"en","mainEntity":{{"@type":"Organization","name":"Field Note","url":"{SITE}/en/","description":"Practical travel and business information and calculators for Xi'an, Shanghai, Qingdao, Yantai and Kagoshima.","areaServed":["Xi'an","Shanghai","Qingdao","Yantai","Kagoshima"]}}}}</script>
<script type="application/ld+json">{{"@context":"https://schema.org","@type":"BreadcrumbList","itemListElement":[{{"@type":"ListItem","position":1,"name":"Home","item":"{SITE}/en/"}},{{"@type":"ListItem","position":2,"name":"About","item":"{SITE}/en/about/"}}]}}</script>
{VISITS_TAG}
</body>
</html>
"""

PRIVACY_BODY = """<body>
{header}
<main class="wrap">
<section class="list-head">
  <p class="eyebrow">PRIVACY · FIELD NOTE</p>
  <h1>Privacy policy</h1>
  <p class="lead">Field Note (opennoteworks.com) has no accounts and does not send what you type to a server. This page explains what the site
    stores, where, and how advertising and feedback are handled. Effective 9 December 2026.</p>
</section>

<article class="note legal">
  <h4>1. What is stored</h4>
  <p>The site has <b>no sign-up or login</b> and does not collect names, phone numbers or emails into a server. Checklist ticks, places chosen in the
    course planner, currency settings and guide filters are kept only in your <b>browser's local storage</b>.</p>
  <ul>
    <li>Where: on your device's browser (localStorage). Nothing is sent to a server.</li>
    <li>How long: until you clear your browser data or delete site data.</li>
    <li>Syncing: none. Another device or browser starts fresh.</li>
    <li>Can the operator see it: no. The values stay on your device.</li>
  </ul>
  <p>Clearing site data in your browser settings resets checklists, courses and currency settings.</p>

  <h4>2. Google AdSense and cookies</h4>
  <p>This site serves advertising through Google AdSense. <b>Third-party vendors, including Google, use cookies (such as the DART cookie)</b>
    to serve ads based on your prior visits to this and other sites.</p>
  <ul>
    <li>To opt out of personalized advertising, turn it off in <a href="https://adssettings.google.com/" target="_blank" rel="noopener">Google Ads Settings</a>.</li>
    <li>More on Google's ad technology and cookies is at <a href="https://policies.google.com/technologies/ads" target="_blank" rel="noopener">Google's advertising policies</a>.</li>
    <li>Third-party cookies can be refused in bulk at <a href="https://www.aboutads.info/choices/" target="_blank" rel="noopener">aboutads.info</a>,
      or limited with your browser's cookie settings.</li>
    <li>Blocking cookies leaves the guides and tools fully usable, though ads may become unrelated to your interests.</li>
  </ul>
  <p>The site does not separately collect your name or contact details for advertising, or pass them to advertisers. Once you follow an affiliate link
    (Klook, Trip.com, Airalo), the destination site's own privacy policy applies.</p>

  <h4>3. Feedback</h4>
  <p>What you send through the <b>💬 private feedback</b> box at the bottom of each hub (your message and, optionally, contact details) is used
    <b>only to improve the service and correct errors</b>. It is not sold or given to third parties for any other purpose. Until a receiving endpoint is
    connected, a message is not delivered and remains only temporarily in your browser. To have a message deleted, write again through the same box.</p>

  <h4>4. External services</h4>
  <p>Map and directions buttons open Amap, Apple Maps or Google Maps; booking buttons open Klook or Trip.com, and the eSIM card opens Airalo. On those sites their own policies govern
    cookies, accounts and payment data, and this site receives none of it.</p>

  <h4>5. Changes and contact</h4>
  <p>If this policy changes, the change and its effective date will be posted on this page. Questions, access or deletion requests go through the
    <b>private feedback box</b> in each hub.</p>
  <div class="box">
    <p style="margin:0 0 8px"><b>Where to write</b></p>
    <p style="margin:0"><a href="{SITE}/en/apps/global/">China hub</a>
      (💬 private feedback at the bottom) ·
      <a href="{SITE}/en/apps/global/?c=jp">Kagoshima hub</a>
      (💬 private feedback at the bottom)</p>
    <p style="margin:8px 0 0">Operated by Field Note — <a href="{SITE}/en/">opennoteworks.com</a></p>
  </div>
</article>
</main>{foot}
<script type="application/ld+json">{{"@context":"https://schema.org","@type":"WebPage","name":"Privacy policy — Field Note","url":"{SITE}/en/privacy/","description":"Field Note privacy policy: no accounts, browser local storage only, Google AdSense cookies and personalized-ad settings, and use of private feedback.","inLanguage":"en","datePublished":"2026-12-09","dateModified":"2026-12-09"}}</script>
<script type="application/ld+json">{{"@context":"https://schema.org","@type":"BreadcrumbList","itemListElement":[{{"@type":"ListItem","position":1,"name":"Home","item":"{SITE}/en/"}},{{"@type":"ListItem","position":2,"name":"Privacy","item":"{SITE}/en/privacy/"}}]}}</script>
{VISITS_TAG}
</body>
</html>
"""

TERMS_BODY = """<body>
{header}
<main class="wrap">
<section class="list-head">
  <p class="eyebrow">TERMS · FIELD NOTE</p>
  <h1>Terms of use</h1>
  <p class="lead">Field Note (opennoteworks.com) is a free information site with travel and business notes and planning tools.
    These are the terms to keep in mind when you use it. Effective 20 December 2026.</p>
</section>

<article class="note legal">
  <h4>1. What this service is</h4>
  <p>Field Note organizes fares, transport, opening hours and entry rules from publicly available official notices and sources, and provides tools such as a budget calculator, a course planner and a route map. The site only presents organized information: <b>it does not make bookings, take payments, or arrange insurance or visas</b>, and it is not a party to any reservation or contract.</p>

  <h4>2. Limits of the information</h4>
  <p>Fares, exchange rates, opening hours, closing days and entry rules change without notice. Every figure on Field Note reflects the moment it was written or checked; always confirm again with the venue or authority's official channel before you visit, book or pay. The operator is not responsible for decisions made using the information or tools on this site or for their outcomes, except where the operator acted intentionally or with gross negligence.</p>

  <h4>3. Using the content</h4>
  <p>The articles, tables, maps, photographs and databases on this site are the property of Field Note or their original sources. You may quote or share them personally with credit and a link. Please do not copy them in bulk or resell or redistribute them commercially without prior permission.</p>

  <h4>4. Advertising, affiliates and external links</h4>
  <p>The site is supported by Google AdSense advertising and affiliate links to Klook, Trip.com and Airalo (eSIM). Ad slots and affiliate links are marked <b>AD</b>; booking or buying through an affiliate link never changes the price you pay, and the site receives a commission. Transactions, terms and privacy on external sites you visit are governed by those sites' own policies.</p>

  <h4>5. Feedback and personal information</h4>
  <p>What you send through the <b>💬 private feedback</b> box at the bottom of each hub is used only to correct errors and improve the service. How personal information is collected, stored and kept is explained in the <a href="{SITE}/en/privacy/">privacy policy</a>.</p>

  <h4>6. Changes and contact</h4>
  <p>When these terms change, the change and its effective date will be posted on this page. For questions about using the site or sending a correction, see the <a href="{SITE}/en/about/#contact">contact section of the About page</a> and the private feedback box in each hub.</p>
  <div class="box">
    <p style="margin:0 0 8px"><b>Shortcuts</b></p>
    <p style="margin:0"><a href="{SITE}/en/about/">About</a> ·
      <a href="{SITE}/en/privacy/">Privacy policy</a> ·
      <a href="{SITE}/en/apps/global/">China hub</a> ·
      <a href="{SITE}/en/apps/global/?c=jp">Kagoshima hub</a></p>
  </div>
</article>
</main>{foot}
<script type="application/ld+json">{{"@context":"https://schema.org","@type":"WebPage","name":"Terms of use — Field Note","url":"{SITE}/en/terms/","description":"Field Note terms of use: information site, limits of fares and hours, content use, advertising and affiliates, feedback and contact.","inLanguage":"en","datePublished":"2026-12-20","dateModified":"2026-12-20"}}</script>
<script type="application/ld+json">{{"@context":"https://schema.org","@type":"BreadcrumbList","itemListElement":[{{"@type":"ListItem","position":1,"name":"Home","item":"{SITE}/en/"}},{{"@type":"ListItem","position":2,"name":"Terms of use","item":"{SITE}/en/terms/"}}]}}</script>
{VISITS_TAG}
</body>
</html>
"""


def build_page(kind: str) -> None:
    ko_src = (ROOT / kind / "index.html").read_text(encoding="utf-8")
    if kind == "about":
        title = "About — Field Note · travel &amp; business hub for Xi'an, Shanghai, Qingdao, Yantai and Kagoshima"
        desc = ("Field Note organizes travel and business information for Xi'an, Shanghai, Qingdao, Yantai and Kagoshima into numbers-first notes. "
                "What it contains, how it is checked, disclaimer, advertising and how to reach us.")
        body = ABOUT_BODY
    elif kind == "privacy":
        title = "Privacy policy — Field Note"
        desc = ("Field Note privacy policy: no accounts, browser local storage only, Google AdSense cookies and personalized-ad settings, "
                "and how private feedback is used.")
        body = PRIVACY_BODY
    else:
        title = "Terms of use — Field Note"
        desc = ("Field Note terms of use: what kind of information site this is, the limits of fares, hours and entry rules, "
                "how content may be used, advertising and affiliate links, feedback and contact.")
        body = TERMS_BODY
    canonical = f"{SITE}/en/{kind}/"
    src = head_replace(ko_src, title=title, desc=desc, canonical=canonical,
                       ko=f"{SITE}/{kind}/", en=canonical)
    header = header_nav(f"{SITE}/", f"{SITE}/en/", f"{SITE}/en/apps/global/",
                        f"{SITE}/en/apps/global/?c=jp", f"{SITE}/en/apps/china/xian-shanghai/guides/")
    shell_head = src[: src.index("<body>")]
    # 장소·가이드 수는 데이터에서 (통합 뒤 대문·소개 페이지가 낡은 숫자를 들지 않게)
    cn = json.loads((ROOT / "assets" / "hub" / "data" / "ko-cn.json").read_text(encoding="utf-8"))
    jp = json.loads((ROOT / "assets" / "hub" / "data" / "ko-jp.json").read_text(encoding="utf-8"))
    city = {k: sum(1 for x in cn["places"] if x.get("city") == k) for k in ("xian", "sh", "qd", "yt")}
    new = shell_head + body.format(header=header, foot=FOOT, SITE=SITE, VISITS_TAG=VISITS_TAG,
                                   cn_places=f"{len(cn['places']):,}", jp_places=f"{len(jp['places']):,}",
                                   cn_guides=len(cn["guides"]), jp_guides=len(jp["guides"]),
                                   total_guides=len(cn["guides"]) + len(jp["guides"]),
                                   xian=f"{city['xian']:,}", sh=f"{city['sh']:,}", qd=f"{city['qd']:,}", yt=f"{city['yt']:,}")
    out = ROOT / "en" / kind / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(new, encoding="utf-8")
    print("wrote", out)


if __name__ == "__main__":
    build_page("about")
    build_page("privacy")
    build_page("terms")
