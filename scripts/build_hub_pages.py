#!/usr/bin/env python3
"""Build the unified hub — one page per language — and the redirect stubs of the old
addresses, from one template.

Every page is the same engine (assets/hub/hub.js + hub.css); the two countries' data are
both embedded, and the country toggle switches in place (`?c=jp`). Since 2026-12-17 there
is one address per language, so nothing is duplicated and canonical never disagrees:

    /apps/global/          Korean   (China by default, Japan behind the toggle)
    /en/apps/global/       English

The 2026-12-11~12-17 addresses (/apps/china/xian-shanghai/, /apps/japan/kagoshima/ and
their /en/ twins) are now light redirect pages, so old links and search traffic land on
the one hub. Only two hub bodies are ever built.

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

# 한 언어에 한 주소 — 두 나라 데이터를 모두 담고 ?c=jp 로 나라를 바꾼다
HUB = {"ko": "/apps/global/", "en": "/en/apps/global/"}
COUNTRIES = ("cn", "jp", "kr")
ROUTES = {(lang, country): HUB[lang] for lang in ("ko", "en") for country in COUNTRIES}
# 페이지가 처음 열릴 때의 나라(주소에 ?c= 가 없을 때)
DEFAULT_COUNTRY = "cn"
# 2026-12-17 통합 이전 주소 — 무거운 복제본 대신 가벼운 리다이렉트 페이지만 둔다
OLD_ROUTES = [
    # (옛 주소, 통합 후 같은 화면을 열기 위해 붙일 나라)
    ("/apps/china/xian-shanghai/", "cn"),
    ("/apps/japan/kagoshima/", "jp"),
    ("/en/apps/china/xian-shanghai/", "cn"),
    ("/en/apps/japan/kagoshima/", "jp"),
    # 2026-12-09 의 첫 시안 허브 주소
    ("/apps/xian-hub/", "cn"),
]

# titles carry the counts of the data they are built from, so a data rebuild never
# leaves a stale number in the page head
def titles(lang, cn, jp, kr=None):
    """The one hub page covers China, Japan and Korea (v2.21.0), so its title and description count all three."""
    n_cn, n_jp = len(cn["places"]), len(jp["places"])
    n_kr = len(kr["places"]) if kr else 0
    n_total = n_cn + n_jp + n_kr
    g_total = len(cn["guides"]) + len(jp["guides"]) + (len(kr["guides"]) if kr else 0)
    if lang == "ko":
        return ("중국·일본·한국 여행·출장 허브",
                f"중국 여행·출장 수첩 — 시안·상하이·칭다오·옌타이·베이징·청두·충칭·항저우와 산시성 8개 도시(바오지·웨이난·옌안·한중·위린·셴양·퉁촨·상뤄) {n_cn}곳과 가고시마 {n_jp:,}곳, 한국 17개 시·도 {n_kr}곳, 모두 {n_total:,}곳의 요금과 운영시간, 위안·엔·원 경비 계산(수수료 포함), 티켓·체험, 출발 전 준비 매뉴얼, 준비 체크리스트, 코스 플래너, 동선 지도, 실전 가이드 {g_total}편.")
    return ("China & Japan & Korea Travel & Business Hub",
            f"China, Japan and Korea travel and business hub in English: {n_cn} places across Xi'an, Shanghai, Qingdao, Yantai, Beijing, Chengdu, Chongqing, Hangzhou and eight Shaanxi cities (Baoji, Weinan, Yan'an, Hanzhong, Yulin, Xianyang, Tongchuan, Shangluo), {n_jp:,} in Kagoshima and {n_kr} across all 17 provinces and cities of Korea — {n_total:,} places with prices and hours, a yuan/yen/won budget sheet, tickets, a pre-flight manual, a checklist, a course planner, a route map and {g_total} field guides.")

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
    for name in ("hub.js", "hub.css", "manual.js", "entry-manual.js", "fn-ratings.js", "fn-visits.js"):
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
        parts.append(f'<h2 style="font-family:sans-serif;font-size:18px;margin:20px 0 6px">{html.escape(c["name"])} · {len(rows):,}{L["sp"]}{L["places"]}</h2>')
        parts.append('<ul style="font-size:13px;line-height:1.7;padding-left:18px">')
        for p in rows[:400]:
            desc = (p.get("desc") or "")[:90]
            parts.append(f'<li><b>{html.escape(p["name"])}</b> {html.escape(p.get("local") or "")} — '
                         f'{html.escape(desc)}</li>')
        parts.append("</ul>")
    guides = [g for g in d["guides"]]
    if guides:
        parts.append(f'<h2 style="font-family:sans-serif;font-size:18px;margin:20px 0 6px">{L["guidesH"]} {len(guides):,}{L["sp"]}{L["guides"]}</h2><ul style="font-size:13px;line-height:1.7;padding-left:18px">')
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


def page(lang, country=DEFAULT_COUNTRY, mini=False, mini_title=None):
    d = load(lang, country)
    L = LABELS[lang]
    routes = {lg: {c: ROUTES[(lg, c)] for c in COUNTRIES} for lg in ("ko", "en")}
    url = SITE + ROUTES[(lang, country)]
    cn, jp, kr = load(lang, "cn"), load(lang, "jp"), load(lang, "kr")
    others = [load(lang, c) for c in COUNTRIES if c != country]
    n_places = len(d["places"])
    n_guides = len(d["guides"])
    n_total = len(cn["places"]) + len(jp["places"]) + len(kr["places"])
    g_total = len(cn["guides"]) + len(jp["guides"]) + len(kr["guides"])
    title, desc = titles(lang, cn, jp, kr)
    # in the app the page's <title> is the mini-app's name in the tab list; the merged copy
    # carries both countries, so it gets a both-country name. On the site the one hub page
    # names both countries too, and hub.js keeps that title on a country switch.
    plain_title = (mini_title if (mini and mini_title) else
                   (f"{title} — {n_total:,}곳 · 가이드 {g_total}편" if mini else
                    (f"{title} — {n_total:,}곳 · 가이드 {g_total}편 · Field Note" if lang == "ko" else
                     f"{title} — {n_total:,} places · {g_total} guides · Field Note")))
    head_title = html.escape(plain_title)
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
                p.pop("img", None)   # 앱 폴더에 없는 사이트 경로는 남기지 않는다(접촉판이 있는 곳만 imgSheet)
                # 1~5장 갤러리(imgs)는 앱 폴더에 낱개 파일을 올릴 수 없어(80개 제한) 뺀다 — 앱에서는 기존처럼 접촉판 1장
                p.pop("imgs", None)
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

    ops = []
    for od in others:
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
                    p.pop("img", None)   # 앱 폴더에 없는 사이트 경로는 남기지 않는다(접촉판이 있는 곳만 imgSheet)
                    p.pop("imgs", None)  # 갤러리 목록도 앱에서는 접촉판 1장만 (v2.16.0)
        ops.append(json.dumps(od, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"))
    b = {"lang": lang, "country": country, "city": default_city, "routes": routes, "site": SITE,
         "manual": True, "planner2": True}
    if mini:
        b["offline"] = True          # no CDN map library inside the app; the drawn map is the map
        if mini_title:
            b["miniTitle"] = mini_title   # the merged app keeps one name on both countries
    else:
        b["pageTitle"] = plain_title   # 사이트 허브는 나라를 바꿔도 제목이 두 나라를 함께 가리킨다
    boot = json.dumps(b, ensure_ascii=False)
    manual_js = open(os.path.join(ROOT, "assets", "hub", "manual.js"), encoding="utf-8").read()
    # 입국 서류 매뉴얼 (v2.14.0) — 출발 전 준비 매뉴얼 항목의 버튼(data-entry-manual)이 여는 내용. 앱에서는 인라인한다
    entry_manual_js = open(os.path.join(ROOT, "assets", "hub", "entry-manual.js"), encoding="utf-8").read()
    # the subway map data: a separate cacheable file on the site, inlined in the mini-app
    if mini:
        mjs = "<script>" + metro_blob("cn") + metro_blob("jp") + "</script>\n"
    else:
        # 한 페이지에서 나라를 바꾸므로 두 나라 노선도·숙소 목록을 모두 불러 둔다
        mjs = "".join('<script src="/assets/hub/metro-%s.js?v=%s" defer></script>\n' % (c, asset_version())
                      for c in ("cn", "jp"))
    # 숙소 목록(stays-cn/jp.json)은 관광지 목록과 따로 둔다 — 사이트는 파일로, 앱은 인라인으로
    if mini:
        mjs += "<script>" + stay_catalog_blob() + "</script>\n"
    else:
        mjs += "".join('<script src="/assets/hub/stays-%s.js?v=%s" defer></script>\n' % (c, asset_version())
                       for c in ("cn", "jp"))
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
    entrym = (f"<script>{entry_manual_js}</script>\n" if mini else
              '<script src="/assets/hub/entry-manual.js?v=' + asset_version() + '" defer></script>\n')
    other_tags = "".join(f'<script id="hub-data-{i + 2}" type="application/json">{op}</script>\n'
                         for i, op in enumerate(ops))
    scripts = (f'<script id="hub-data" type="application/json">{payload}</script>\n'
               + other_tags +
               f'<script>window.HUB_BOOT = {boot};</script>\n' + manual + entrym + mjs + engine + ratings + visits)

    # 한 페이지에 두 나라가 있으므로 색인 목록도 두 나라를 함께 담는다(합계·순번은 이어서)
    listed = cn["places"][:40] + jp["places"][:40] + kr["places"][:40]
    items = ",".join(json.dumps({"@type": "ListItem", "position": i + 1, "name": p["name"]}, ensure_ascii=False)
                     for i, p in enumerate(listed))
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
<link rel="alternate" hreflang="ko" href="{SITE + HUB['ko']}">
<link rel="alternate" hreflang="en" href="{SITE + HUB['en']}">
<link rel="alternate" hreflang="x-default" href="{SITE + HUB['ko']}">"""}
<meta property="og:type" content="website">
<meta property="og:site_name" content="Field Note">
<meta property="og:title" content="{html.escape(title)} — {n_total:,}{' ' if lang == 'en' else ''}{L['places']}, {g_total}{' ' if lang == 'en' else ''}{L['guides']}">
<meta property="og:description" content="{html.escape(desc)}">
<meta property="og:url" content="{url}">
<meta property="og:locale" content="{'ko_KR' if lang == 'ko' else 'en_US'}">
<meta property="og:locale:alternate" content="{'en_US' if lang == 'ko' else 'ko_KR'}">
<meta name="twitter:card" content="summary">
<meta name="twitter:title" content="{html.escape(title)}">
<meta name="twitter:description" content="{html.escape(desc)}">
{assets}
<script type="application/ld+json">{{"@context":"https://schema.org","@type":"WebSite","name":"Field Note","url":"{SITE}/","inLanguage":"{lang}"}}</script>
<script type="application/ld+json">{{"@context":"https://schema.org","@type":"ItemList","name":"{html.escape(title)}","numberOfItems":{n_total},"itemListElement":[{items}]}}</script>
</head>
<body data-city="{default_city}" data-country="{country}">
<div id="app"></div>
{'' if mini else noscript(cn, L) + noscript(jp, L) + noscript(kr, L)}
{scripts}
</body>
</html>
"""
    return head


def redirect_page(lang, target, country=None, note=None):
    """옛 주소는 이제 통합 허브로 보내는 표지판만 남긴다.

    무겁게 복제하던 허브 HTML을 지우고(이중 관리·이중 색인의 원인) meta refresh + JS 로
    옮긴다. 색인은 canonical 로 통합 주소에 모으고, ?t= 같은 나머지 파라미터는 그대로
    넘겨 예전에 공유된 링크가 같은 탭을 열게 한다. 나라가 기본값이 아니면 ?c= 를 붙인다.
    """
    home = "/" if lang == "ko" else "/en/"
    label = "통합 허브로 이동" if lang == "ko" else "Open the live hub"
    if note is None:
        note = ("이 주소는 통합 허브로 옮겼습니다. 중국과 일본을 한 화면에서 봅니다."
                if lang == "ko" else
                "This address moved to the unified hub — China and Japan in one screen.")
    q = ("?c=" + country) if country and country != DEFAULT_COUNTRY else ""
    href = target + q
    if q:
        # 넘겨받은 query 에서 옛 ?c= 는 나라 값으로 바꿔 중복을 막는다
        set_country = ("var p=new URLSearchParams(location.search);p.set('c','%s');"
                       "location.replace('%s'+(p.toString()?'?'+p.toString():'')+location.hash);"
                       % (country, target))
        js = set_country
    else:
        js = ("var p=new URLSearchParams(location.search);p.delete('c');"
              "location.replace('%s'+(p.toString()?'?'+p.toString():'')+location.hash);" % target)
    return f"""<!DOCTYPE html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(note)}</title>
<meta name="robots" content="noindex,follow">
<link rel="canonical" href="{SITE + target}">
<meta http-equiv="refresh" content="0; url={SITE + href}">
<script>{js}</script>
</head>
<body style="font-family:sans-serif;padding:24px;line-height:1.6">
<p>{html.escape(note)}</p>
<p><a href="{SITE + href}">{label} →</a> · <a href="{home}">Field Note</a></p>
</body>
</html>
"""


def main():
    written = []
    # 본체는 언어당 한 벌뿐 — 두 나라 데이터를 모두 담고 ?c= 로 나라를 바꾼다
    for lang, route in HUB.items():
        path = os.path.join(ROOT, route.strip("/"), "index.html")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(page(lang, DEFAULT_COUNTRY))
        written.append((route, os.path.getsize(path)))
    # 옛 주소 → 가벼운 리다이렉트 표지판(예전 링크·검색 유입 보호)
    for route, country in OLD_ROUTES:
        lang = "en" if route.startswith("/en/") else "ko"
        path = os.path.join(ROOT, route.strip("/"), "index.html")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(redirect_page(lang, HUB[lang], country))
        written.append((route, os.path.getsize(path)))
    # One mini-app carries both countries behind the country toggle, so only the
    # merged copy is written; the old Japan-only mini-app was retired 2026-12-11
    # and its source is kept in backups/2026-12-11-old-japan-miniapp/.
    cn, jp, kr = load("ko", "cn"), load("ko", "jp"), load("ko", "kr")
    merged_title = ("중국·일본·한국 여행·출장 허브 — "
                    f"{len(cn['places']) + len(jp['places']) + len(kr['places'])}곳 · 가이드 {len(cn['guides']) + len(jp['guides']) + len(kr['guides'])}편")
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
