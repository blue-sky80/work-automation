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
import json, os, re, html, hashlib, shutil

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "assets", "hub", "data")
SITE = "https://opennoteworks.com"
ADS = "ca-pub-6474545957773014"
# 장소별 별점·후기 API (Apps Script 웹 앱) — assets/hub/fn-ratings.js 가 읽고 쓴다
RATINGS_ENDPOINT = ("https://script.google.com/macros/s/"
                    "AKfycbzy6eb42LvUh2YarVsm6QoyMSWhsAqdO-P7jXxKmnFD6aci2KCC1sX_eEVniyARH-BZ/exec")
# 방문 기록·비공개 접속 통계 — 같은 웹 앱의 action=visit / visit_count (공개 집계 숫자만)
VISITS_ENDPOINT = RATINGS_ENDPOINT

ROUTES = {
    ("ko", "cn"): "/apps/china/xian-shanghai/",
    ("ko", "jp"): "/apps/japan/kagoshima/",
    ("en", "cn"): "/en/apps/china/xian-shanghai/",
    ("en", "jp"): "/en/apps/japan/kagoshima/",
}

# titles carry the counts of the data they are built from, so a data rebuild never
# leaves a stale number in the page head
def titles(lang, country, n_places, n_guides):
    if lang == "ko" and country == "cn":
        return ("중국 여행·출장 허브",
                f"중국 여행·출장 수첩 — 시안·상하이·칭다오·옌타이 {n_places}곳의 2026년 12월 요금과 운영시간, 위안 경비 계산(3% 수수료 포함), 티켓·체험, 출발 전 준비 매뉴얼, 준비 체크리스트, 코스 플래너, 동선 지도, 실전 가이드 {n_guides}편.")
    if lang == "ko" and country == "jp":
        return ("가고시마 여행·출장 허브",
                f"가고시마 여행·출장 수첩 — 2026년 12월 엔화 환율, {n_places}곳 티켓·체험 요금과 운영시간, 출발 전 준비 매뉴얼, 준비 체크리스트, 권역별 코스 플래너, 동선 지도, 실전 가이드 {n_guides}편.")
    if lang == "en" and country == "cn":
        return ("China Travel & Business Hub",
                f"China travel and business hub in English: {n_places} places across Xi'an, Shanghai, Qingdao and Yantai with December 2026 prices and hours, a yuan budget sheet, tickets, a pre-flight manual, a checklist, course planner, route map and {n_guides} field guides.")
    return ("Kagoshima Travel & Business Hub",
            f"Kagoshima in English: {n_places} places with 2026 prices and hours — Sakurajima, Ibusuki sand baths, Kirishima and Yakushima — plus a yen budget sheet, a pre-flight manual, course planner, route map and {n_guides} field guides.")

LABELS = {
    "ko": {"brand": "여행·출장 허브", "menu": "메뉴", "where": "국가·지역", "city": "지역",
           "places": "곳", "guides": "편", "sp": "", "guidesH": "실전 가이드", "faq": "자주 묻는 질문",
           "open": "허브 열기", "index": "전체 목록", "noscript": "자바스크립트를 켜면 지도·계산기·코스 플래너가 함께 열립니다. 아래는 이 페이지의 전체 목록입니다."},
    "en": {"brand": "Travel & Business", "menu": "Menu", "where": "Country & region", "city": "City",
           "places": "places", "guides": "guides", "sp": " ", "guidesH": "Field guides", "faq": "Questions",
           "open": "Open the hub", "index": "Full index", "noscript": "Turn JavaScript on for the map, the calculators and the course planner. Below is the full index for this page."},
}


def asset_version():
    """short fingerprint of the shared engine, so a rebuilt page never serves a cached hub.js"""
    h = hashlib.sha1()
    for name in ("hub.js", "hub.css", "manual.js", "fn-ratings.js", "fn-visits.js"):
        with open(os.path.join(ROOT, "assets", "hub", name), "rb") as f:
            h.update(f.read())
    return h.hexdigest()[:8]


def stay_catalog_blob():
    """window.STAY_CATALOG = {cn: [...], jp: [...]} — 앱 안에서는 밖으로 나갈 수 없어 인라인한다."""
    parts = []
    for c in ("cn", "jp"):
        p = os.path.join(ROOT, "assets", "hub", "stays-%s.json" % c)
        with open(p, encoding="utf-8") as f:
            parts.append('%s:%s' % (c, f.read()))
    return "window.STAY_CATALOG={" + ",".join(parts) + "};".replace("</", "<\\/")


def metro_blob(country):
    """the subway data as a <script> body: window.METRO_DATA[<country>] = …"""
    with open(os.path.join(ROOT, "assets", "hub", "metro-%s.js" % country), encoding="utf-8") as f:
        return f.read()


def load(lang, country):
    with open(os.path.join(DATA, f"{lang}-{country}.json"), encoding="utf-8") as f:
        return json.load(f)


def load_sheets():
    """미니앱용 장소 사진 접촉판 배치 — build_place_photo_sheets.py 가 만든 표"""
    p = os.path.join(ROOT, "assets", "hub", "src", "place_photo_sheets.json")
    if not os.path.exists(p):
        return {}
    with open(p, encoding="utf-8") as f:
        return json.load(f)


SHEETS = load_sheets()


def noscript(d, L):
    places = [p for p in d["places"]]
    by_city = {}
    for p in places:
        by_city.setdefault(p["city"], []).append(p)
    parts = ['<noscript><div style="max-width:760px;margin:0 auto;padding:16px">',
             f'<p style="font-size:13px;color:#6b5d49">{html.escape(L["noscript"])}</p>']
    for c in d["cities"]:
        rows = by_city.get(c["key"], [])
        parts.append(f'<h2 style="font-family:sans-serif;font-size:18px;margin:20px 0 6px">{html.escape(c["name"])} · {len(rows)}{L["sp"]}{L["places"]}</h2>')
        parts.append('<ul style="font-size:13px;line-height:1.7;padding-left:18px">')
        for p in rows[:400]:
            desc = (p.get("desc") or "")[:90]
            parts.append(f'<li><b>{html.escape(p["name"])}</b> {html.escape(p.get("local") or "")} — '
                         f'{html.escape(desc)}</li>')
        parts.append("</ul>")
    guides = [g for g in d["guides"]]
    if guides:
        parts.append(f'<h2 style="font-family:sans-serif;font-size:18px;margin:20px 0 6px">{L["guidesH"]} {len(guides)}{L["sp"]}{L["guides"]}</h2><ul style="font-size:13px;line-height:1.7;padding-left:18px">')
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


def page(lang, country, mini=False, draft_routes=None, mini_title=None):
    d = load(lang, country)
    L = LABELS[lang]
    other_country = "jp" if country == "cn" else "cn"
    routes = {"ko": {"cn": ROUTES[("ko", "cn")], "jp": ROUTES[("ko", "jp")]},
              "en": {"cn": ROUTES[("en", "cn")], "jp": ROUTES[("en", "jp")]}}
    if draft_routes:
        routes = {"ko": {"cn": draft_routes["ko"], "jp": draft_routes["ko"]},
                  "en": {"cn": draft_routes["en"], "jp": draft_routes["en"]}}
    url = SITE + ROUTES[(lang, country)]
    n_places = len(d["places"])
    n_guides = len(d["guides"])
    title, desc = titles(lang, country, n_places, n_guides)
    # Korean units attach to the number (365곳); English ones stand apart
    default_city = d["cities"][0]["key"]
    payload = json.dumps(d, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")

    if mini:
        # in the app nothing may load from outside: the baked map pictures live in
        # the mini-app folder, so their paths point there and load locally
        d = json.loads(json.dumps(d))
        for c in d["cities"]:
            imgs = ((c.get("map") or {}).get("img") or [])
            for im in imgs:
                im["file"] = "map/" + os.path.basename(im["file"])
            c["map"] = {"img": imgs}
        # 장소 사진도 사이트 주소 대신 미니앱 폴더의 상대 경로로 (mini-apps/global-hub/img/places/)
        # 앱은 폴더 파일을 80개까지만 올려서, 장소 사진은 9칸짜리 접촉판(sheet) 한 칸을 잘라 쓴다.
        for p in d["places"]:
            if (p.get("img") or "").startswith("/assets/hub/img/"):
                sh = SHEETS.get(p["id"])
                if sh:
                    p["imgSheet"] = {"f": "img/places/" + sh["sheet"], "c": sh["col"],
                                     "r": sh["row"], "cols": sh["cols"], "rows": sh["rows"]}
                    p.pop("img", None)
        payload = json.dumps(d, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
        css = open(os.path.join(ROOT, "assets", "hub", "hub.css"), encoding="utf-8").read()
        js = open(os.path.join(ROOT, "assets", "hub", "hub.js"), encoding="utf-8").read()
        # the app refuses the clipboard API; the page copies through a selected textarea
        # instead, so drop the reference rather than leave a call that cannot work
        js = js.replace("navigator.clipboard", "undefined")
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
            imgs = ((c.get("map") or {}).get("img") or [])
            for im in imgs:
                im["file"] = "map/" + os.path.basename(im["file"])
            c["map"] = {"img": imgs}
        for p in od["places"]:
            if (p.get("img") or "").startswith("/assets/hub/img/"):
                sh = SHEETS.get(p["id"])
                if sh:
                    p["imgSheet"] = {"f": "img/places/" + sh["sheet"], "c": sh["col"],
                                     "r": sh["row"], "cols": sh["cols"], "rows": sh["rows"]}
                    p.pop("img", None)
    op = json.dumps(od, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    b = {"lang": lang, "country": country, "city": default_city, "routes": routes, "site": SITE,
         "manual": True, "planner2": True}
    if mini:
        b["offline"] = True          # no CDN map library inside the app; the drawn map is the map
        if mini_title:
            b["miniTitle"] = mini_title   # the merged app keeps one name on both countries
    boot = json.dumps(b, ensure_ascii=False)
    manual_js = open(os.path.join(ROOT, "assets", "hub", "manual.js"), encoding="utf-8").read()
    # the subway map data: a separate cacheable file on the site, inlined in the mini-app
    if mini:
        mjs = "<script>" + metro_blob("cn") + metro_blob("jp") + "</script>\n"
    else:
        mjs = '<script src="/assets/hub/metro-%s.js?v=%s" defer></script>\n' % (country, asset_version())
    # 숙소 목록(stays-cn/jp.json)은 관광지 목록과 따로 둔다 — 사이트는 파일로, 앱은 인라인으로
    if mini:
        mjs += "<script>" + stay_catalog_blob() + "</script>\n"
    else:
        mjs += '<script src="/assets/hub/stays-%s.js?v=%s" defer></script>\n' % (country, asset_version())
    if mini:
        engine = f"<script>{manual_js}</script>\n<script>{js}</script>"
    else:
        engine = (f'<script src="/assets/hub/hub.js?v={asset_version()}" defer></script>')
    # 장소별 별점·후기: 엔드포인트를 먼저 알려 주고 클라이언트를 engine 뒤에 붙인다.
    # 미니앱은 밖에서 아무것도 불러올 수 없으므로 소스를 그대로 인라인한다.
    ratings_js = open(os.path.join(ROOT, "assets", "hub", "fn-ratings.js"), encoding="utf-8").read()
    # 인라인할 때는 소스 안의 <\/script> (설명 주석에 들어 있다)가 태그를 닫지 않게 막아 둔다
    ratings_js = ratings_js.replace("</script", "<\\/script")
    ep_tag = f"<script>window.FN_RATINGS_ENDPOINT='{RATINGS_ENDPOINT}';</script>\n"
    if mini:
        ratings = ep_tag + f"<script>{ratings_js}</script>\n"
        visits = ""          # 앱 안 오프라인 미니앱은 바깥으로 요청할 수 없다
    else:
        ratings = ep_tag + '<script src="/assets/hub/fn-ratings.js?v=%s" defer></script>\n' % asset_version()
        visits = (f"<script>window.FN_VISITS_ENDPOINT='{VISITS_ENDPOINT}';</script>\n"
                  '<script src="/assets/hub/fn-visits.js?v=%s" defer></script>\n' % asset_version())
    # every page now carries the pre-flight manual (top of tab 02); hub.js draws it when it is loaded
    manual = f"<script>{manual_js}</script>\n" if mini else '<script src="/assets/hub/manual.js?v=' + asset_version() + '" defer></script>\n'
    scripts = (f'<script id="hub-data" type="application/json">{payload}</script>\n'
               f'<script id="hub-data-2" type="application/json">{op}</script>\n'
               f'<script>window.HUB_BOOT = {boot};</script>\n' + manual + mjs + engine + ratings + visits)

    items = ",".join(json.dumps({"@type": "ListItem", "position": i + 1, "name": p["name"]}, ensure_ascii=False)
                     for i, p in enumerate(d["places"][:60]))
    # in the app the page's <title> is the mini-app's name in the tab list; the China copy
    # is the one merged mini-app that carries both countries, so it gets a both-country name
    head_title = (mini_title if (mini and mini_title) else
                  (f"{title} — {n_places}곳 · 가이드 {n_guides}편" if mini else
                  f"{html.escape(title)} — {n_places}{' ' if lang == 'en' else ''}{L['places']} · {n_guides}{' ' if lang == 'en' else ''}{L['guides']} · Field Note"))
    head = f"""<!DOCTYPE html>
<html lang="{lang}" data-country="{country}"{" data-wide" if mini else ""}>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="color-scheme" content="light dark">
<title>{head_title}</title>
<meta name="description" content="{html.escape(desc)}">
<meta name="robots" content="index,follow,max-snippet:-1,max-image-preview:large,max-video-preview:-1">
<meta name="author" content="Field Note">
<meta name="theme-color" content="#f4ecdc">
{"" if mini else f"""<link rel="canonical" href="{url}">
<link rel="alternate" hreflang="ko" href="{SITE + ROUTES[('ko', country)]}">
<link rel="alternate" hreflang="en" href="{SITE + ROUTES[('en', country)]}">
<link rel="alternate" hreflang="x-default" href="{SITE + ROUTES[('ko', country)]}">"""}
<meta property="og:type" content="website">
<meta property="og:site_name" content="Field Note">
<meta property="og:title" content="{html.escape(title)} — {n_places}{' ' if lang == 'en' else ''}{L['places']}, {n_guides}{' ' if lang == 'en' else ''}{L['guides']}">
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


def redirect_page(lang, route, target):
    """The draft address was the review copy; now it points at the real hub so the
    two never drift apart and search engines keep one address per page."""
    home = "/" if lang == "ko" else "/en/"
    label = "본 사이트로 이동" if lang == "ko" else "Open the live hub"
    note = ("통합 폼 초안은 본 사이트에 그대로 반영되었습니다."
            if lang == "ko" else
            "The unified draft is now the live hub.")
    return f"""<!DOCTYPE html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(note)}</title>
<meta name="robots" content="noindex,follow">
<link rel="canonical" href="{SITE + target}">
<meta http-equiv="refresh" content="0; url={SITE + target}">
<script>location.replace("{SITE + target}" + location.search + location.hash);</script>
</head>
<body style="font-family:sans-serif;padding:24px;line-height:1.6">
<p>{html.escape(note)}</p>
<p><a href="{SITE + target}">{label} →</a> · <a href="{home}">Field Note</a></p>
</body>
</html>
"""


def main():
    written = []
    for (lang, country), route in ROUTES.items():
        path = os.path.join(ROOT, route.strip("/"), "index.html")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(page(lang, country))
        written.append((route, os.path.getsize(path)))
    for lang, route in DRAFTS.items():
        path = os.path.join(ROOT, route.strip("/"), "index.html")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(redirect_page(lang, route, ROUTES[(lang, "cn")]))
        written.append((route, os.path.getsize(path)))
    # One mini-app carries both countries behind the country toggle, so only the
    # merged copy is written; the old Japan-only mini-app was retired 2026-12-11
    # and its source is kept in backups/2026-12-11-old-japan-miniapp/.
    cn, jp = load("ko", "cn"), load("ko", "jp")
    merged_title = ("중국·일본 여행·출장 허브 — "
                    f"{len(cn['places']) + len(jp['places'])}곳 · 가이드 {len(cn['guides']) + len(jp['guides'])}편")
    mini = "/workspace/mini-apps/global-hub"
    if os.path.isdir(mini):
        d = os.path.join(mini, "index.html")
        with open(d, "w", encoding="utf-8") as f:
            f.write(page("ko", "cn", mini=True, mini_title=merged_title))
        written.append((d, os.path.getsize(d)))
        # 장소 사진도 앱 안에서 뜨도록 접촉판(sheet)을 미니앱 폴더로 복사한다
        src_img = os.path.join(ROOT, "assets", "hub", "img", "places", "kg", "sheets")
        if os.path.isdir(src_img):
            dst_img = os.path.join(mini, "img", "places")
            os.makedirs(dst_img, exist_ok=True)
            n = 0
            for name in sorted(os.listdir(src_img)):
                if name.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                    shutil.copy2(os.path.join(src_img, name), os.path.join(dst_img, name))
                    n += 1
            print(f"{dst_img}  {n} photo sheets")
    for p, n in written:
        print(f"{p}  {n//1024}KB")


if __name__ == "__main__":
    main()
