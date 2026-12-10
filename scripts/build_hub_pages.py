#!/usr/bin/env python3
"""Build the four hub pages (and the two in-app mini-app copies) from one template.

Every page is the same engine (assets/hub/hub.js + hub.css); only the boot block
and the data block differ, so the form is literally identical everywhere.

    /apps/china/xian-shanghai/        Korean, China     (default: Xi'an)
    /apps/japan/kagoshima/            Korean, Japan     (default: Kagoshima)
    /en/apps/china/xian-shanghai/     English, China
    /en/apps/japan/kagoshima/         English, Japan

Run:  python3 scripts/build_hub_pages.py
"""
import json, os, re, html, hashlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "assets", "hub", "data")
SITE = "https://opennoteworks.com"
ADS = "ca-pub-6474545957773014"

ROUTES = {
    ("ko", "cn"): "/apps/china/xian-shanghai/",
    ("ko", "jp"): "/apps/japan/kagoshima/",
    ("en", "cn"): "/en/apps/china/xian-shanghai/",
    ("en", "jp"): "/en/apps/japan/kagoshima/",
}

TITLES = {
    ("ko", "cn"): ("중국 여행·출장 허브", "중국 여행·출장 수첩 — 시안·상하이·칭다오·옌타이 365곳의 2026년 12월 요금과 운영시간, 위안 경비 계산(3% 수수료 포함), 티켓·체험, 준비 체크리스트, 코스 플래너, 동선 지도, 실전 가이드 70편."),
    ("ko", "jp"): ("가고시마 여행·출장 허브", "가고시마 여행·출장 수첩 — 2026년 12월 엔화 환율, 81곳 티켓·체험 요금과 운영시간, 준비 체크리스트, 권역별 코스 플래너, 동선 지도, 실전 가이드 13편."),
    ("en", "cn"): ("China Travel & Business Hub", "China travel and business hub in English: 365 places across Xi'an, Shanghai, Qingdao and Yantai with December 2026 prices and hours, a yuan budget sheet, tickets, a checklist, course planner, route map and 70 field guides."),
    ("en", "jp"): ("Kagoshima Travel & Business Hub", "Kagoshima in English: 81 places with 2026 prices and hours — Sakurajima, Ibusuki sand baths, Kirishima and Yakushima — plus a yen budget sheet, course planner, route map and 13 field guides."),
}

LABELS = {
    "ko": {"brand": "여행·출장 허브", "menu": "메뉴", "where": "국가·지역", "city": "지역",
           "places": "곳", "guides": "편", "guidesH": "실전 가이드", "faq": "자주 묻는 질문",
           "open": "허브 열기", "index": "전체 목록", "noscript": "자바스크립트를 켜면 지도·계산기·코스 플래너가 함께 열립니다. 아래는 이 페이지의 전체 목록입니다."},
    "en": {"brand": "Travel & Business", "menu": "Menu", "where": "Country & region", "city": "City",
           "places": "places", "guides": "guides", "guidesH": "Field guides", "faq": "Questions",
           "open": "Open the hub", "index": "Full index", "noscript": "Turn JavaScript on for the map, the calculators and the course planner. Below is the full index for this page."},
}


def asset_version():
    """short fingerprint of the shared engine, so a rebuilt page never serves a cached hub.js"""
    h = hashlib.sha1()
    for name in ("hub.js", "hub.css"):
        with open(os.path.join(ROOT, "assets", "hub", name), "rb") as f:
            h.update(f.read())
    return h.hexdigest()[:8]


def load(lang, country):
    with open(os.path.join(DATA, f"{lang}-{country}.json"), encoding="utf-8") as f:
        return json.load(f)


def noscript(d, L):
    places = [p for p in d["places"]]
    by_city = {}
    for p in places:
        by_city.setdefault(p["city"], []).append(p)
    parts = ['<noscript><div style="max-width:760px;margin:0 auto;padding:16px">',
             f'<p style="font-size:13px;color:#6b5d49">{html.escape(L["noscript"])}</p>']
    for c in d["cities"]:
        rows = by_city.get(c["key"], [])
        parts.append(f'<h2 style="font-family:sans-serif;font-size:18px;margin:20px 0 6px">{html.escape(c["name"])} · {len(rows)}{L["places"]}</h2>')
        parts.append('<ul style="font-size:13px;line-height:1.7;padding-left:18px">')
        for p in rows[:400]:
            desc = (p.get("desc") or "")[:90]
            parts.append(f'<li><b>{html.escape(p["name"])}</b> {html.escape(p.get("local") or "")} — '
                         f'{html.escape(desc)}</li>')
        parts.append("</ul>")
    guides = [g for g in d["guides"]]
    if guides:
        parts.append(f'<h2 style="font-family:sans-serif;font-size:18px;margin:20px 0 6px">{L["guidesH"]} {len(guides)}{L["guides"]}</h2><ul style="font-size:13px;line-height:1.7;padding-left:18px">')
        for g in guides:
            parts.append(f'<li><a href="{SITE}{g["page"]}">{html.escape(g["title"])}</a> — {html.escape(g["summary"])}</li>')
        parts.append("</ul>")
    faqs = d.get("faq") or []
    if faqs:
        parts.append(f'<h2 style="font-family:sans-serif;font-size:18px;margin:20px 0 6px">{L["faq"]}</h2>')
        for f in faqs:
            a = re.sub(r"<[^>]+>", "", f["a"])
            parts.append(f'<p style="font-size:13px;line-height:1.7"><b>{html.escape(f["q"])}</b><br>{html.escape(a)}</p>')
    parts.append("</div></noscript>")
    return "".join(parts)


def page(lang, country, mini=False, inline_other=False, draft_routes=None):
    d = load(lang, country)
    L = LABELS[lang]
    other_country = "jp" if country == "cn" else "cn"
    routes = {"ko": {"cn": ROUTES[("ko", "cn")], "jp": ROUTES[("ko", "jp")]},
              "en": {"cn": ROUTES[("en", "cn")], "jp": ROUTES[("en", "jp")]}}
    if draft_routes:
        routes = {"ko": {"cn": draft_routes["ko"], "jp": draft_routes["ko"]},
                  "en": {"cn": draft_routes["en"], "jp": draft_routes["en"]}}
    title, desc = TITLES[(lang, country)]
    url = SITE + ROUTES[(lang, country)]
    n_places = len(d["places"])
    n_guides = len(d["guides"])
    default_city = d["cities"][0]["key"]
    payload = json.dumps(d, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")

    if mini:
        # in the app nothing may load from outside: no baked map pictures, and the
        # schematic SVG map is the fallback there
        d = json.loads(json.dumps(d))
        for c in d["cities"]:
            c["map"] = {"img": []}
        payload = json.dumps(d, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
        css = open(os.path.join(ROOT, "assets", "hub", "hub.css"), encoding="utf-8").read()
        js = open(os.path.join(ROOT, "assets", "hub", "hub.js"), encoding="utf-8").read()
        assets = f"<style>{css}</style>"
        scripts = ""
    else:
        v = asset_version()
        assets = (f'<link rel="stylesheet" href="/assets/hub/hub.css?v={v}">\n'
                  f'<link rel="icon" type="image/svg+xml" href="/assets/hub/favicon.svg">\n'
                  f'<link rel="apple-touch-icon" href="/assets/hub/apple-touch-icon.png">\n'
                  f'<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client={ADS}" crossorigin="anonymous"></script>')
        scripts = f'<script id="hub-data" type="application/json">{payload}</script>\n'

    od = load(lang, other_country)
    if mini:
        for c in od["cities"]:
            c["map"] = {"img": []}
    op = json.dumps(od, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    boot = json.dumps({"lang": lang, "country": country, "city": default_city, "routes": routes,
                       "site": SITE,
                       **({"manual": True, "planner2": True} if draft_routes else {})}, ensure_ascii=False)
    if mini:
        engine = f"<script>{js}</script>"
    else:
        engine = f'<script src="/assets/hub/hub.js?v={asset_version()}" defer></script>'
    # the pre-flight manual ships with the draft only; hub.js draws it when it is loaded
    manual = '<script src="/assets/hub/manual.js" defer></script>\n' if draft_routes else ""
    scripts = (f'<script id="hub-data" type="application/json">{payload}</script>\n'
               f'<script id="hub-data-2" type="application/json">{op}</script>\n'
               f'<script>window.HUB_BOOT = {boot};</script>\n' + manual + engine)

    items = ",".join(json.dumps({"@type": "ListItem", "position": i + 1, "name": p["name"]}, ensure_ascii=False)
                     for i, p in enumerate(d["places"][:60]))
    head = f"""<!DOCTYPE html>
<html lang="{lang}" data-country="{country}"{" data-wide" if mini else ""}>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="color-scheme" content="light dark">
<title>{html.escape(title)} — {n_places} {L['places']} · {n_guides} {L['guides']} · Field Note</title>
<meta name="description" content="{html.escape(desc)}">
<meta name="robots" content="index,follow,max-snippet:-1,max-image-preview:large,max-video-preview:-1">
<meta name="author" content="Field Note">
<meta name="theme-color" content="#f4ecdc">
<link rel="canonical" href="{url}">
<link rel="alternate" hreflang="ko" href="{SITE + ROUTES[('ko', country)]}">
<link rel="alternate" hreflang="en" href="{SITE + ROUTES[('en', country)]}">
<link rel="alternate" hreflang="x-default" href="{SITE + ROUTES[('ko', country)]}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Field Note">
<meta property="og:title" content="{html.escape(title)} — {n_places} {L['places']}, {n_guides} {L['guides']}">
<meta property="og:description" content="{html.escape(desc)}">
<meta property="og:url" content="{url}">
<meta property="og:locale" content="{'ko_KR' if lang == 'ko' else 'en_US'}">
<meta property="og:locale:alternate" content="{'en_US' if lang == 'ko' else 'ko_KR'}">
<meta name="twitter:card" content="summary">
<meta name="twitter:title" content="{html.escape(title)}">
<meta name="twitter:description" content="{html.escape(desc)}">
{assets}
<script type="application/ld+json">{{"@context":"https://schema.org","@type":"WebSite","name":"Field Note","url":"{SITE}/","inLanguage":"{lang}"}}</script>
<script type="application/ld+json">{{"@context":"https://schema.org","@type":"ItemList","name":"{html.escape(title)}","numberOfItems":{n_places},"itemListElement":[{items}]}}</script>
</head>
<body data-city="{default_city}" data-country="{country}">
<div id="app"></div>
{noscript(d, L) if not mini else ''}
{scripts}
</body>
</html>
"""
    return head


DRAFTS = {"ko": "/apps/unified-draft/", "en": "/en/apps/unified-draft/"}


def main(draft=False):
    written = []
    if draft:
        for lang, route in DRAFTS.items():
            path = os.path.join(ROOT, route.strip("/"), "index.html")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            country = "cn"
            with open(path, "w", encoding="utf-8") as f:
                f.write(page(lang, country, draft_routes=DRAFTS))
            written.append((route, os.path.getsize(path)))
    else:
        for (lang, country), route in ROUTES.items():
            path = os.path.join(ROOT, route.strip("/"), "index.html")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(page(lang, country))
            written.append((route, os.path.getsize(path)))
        for country, mini in (("cn", "/workspace/mini-apps/xian-hub"), ("jp", "/workspace/mini-apps/japan-kagoshima")):
            d = os.path.join(mini, "index.html")
            if not os.path.isdir(mini):
                continue
            with open(d, "w", encoding="utf-8") as f:
                f.write(page("ko", country, mini=True, inline_other=True))
            written.append((d, os.path.getsize(d)))
    for p, n in written:
        print(f"{p}  {n//1024}KB")


if __name__ == "__main__":
    import sys
    main(draft="--draft" in sys.argv)
