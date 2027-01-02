#!/usr/bin/env python3
"""Build the unified Field Note hub data files.

Reads the raw extracts in assets/hub/src/ (taken from the four original hub
pages before the rebuild) and writes one data file per language and country:

    assets/hub/data/ko-cn.json  en-cn.json  ko-jp.json  en-jp.json

The single engine (assets/hub/hub.js) renders every page from these files, so
all countries, cities and languages share exactly one form.
"""
import json, os, re, html
from urllib.parse import quote

import en_text

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "assets", "hub", "src")
OUT = os.path.join(ROOT, "assets", "hub", "data")

# English text for the ticket options, keyed the same way the Korean options are
OPT_EN = {"cn": {"labels": {}, "notes": {}}, "jp": {"labels": {}, "notes": {}}}

# 장소 사진 — 위키미디어 공용에서 '그 장소'로 확인한 1:1 실사(source == "1:1")만 담은 표
# (place_photos_jp.json). 2026-12-21: 권역·테마 대표(폴백) 사진은 엉뚱한 장소로 오해하게
# 만들어 전부 뺐다 — 사진이 없는 곳은 img 없이 두고 상세창이 사진 영역을 숨긴다.
PLACE_PHOTOS_PATH = os.path.join(SRC, "place_photos_jp.json")
PLACE_PHOTOS = {}
if os.path.exists(PLACE_PHOTOS_PATH):
    with open(PLACE_PHOTOS_PATH, encoding="utf-8") as f:
        PLACE_PHOTOS = {k: v for k, v in json.load(f).items() if v.get("source") == "1:1"}

# 중국 4도시(시안·상하이·칭다오·옌타이) 장소 사진 — Wikimedia Commons 에서 확인한 1:1 실사 표.
# 대표(폴백) 사진은 넣지 않는다. 출처·라이선스는 원본 그대로 둔다.
PLACE_PHOTOS_CN_PATH = os.path.join(SRC, "place_photos_cn.json")
PLACE_PHOTOS_CN = {}
if os.path.exists(PLACE_PHOTOS_CN_PATH):
    with open(PLACE_PHOTOS_CN_PATH, encoding="utf-8") as f:
        PLACE_PHOTOS_CN = {k: v for k, v in json.load(f).items() if v.get("source") == "1:1"}


def load_opts_en():
    global OPT_EN
    path = os.path.join(SRC, "opts_en.json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            OPT_EN = json.load(f)


# ---------------------------------------------------------------- 4단계 행정구역 (2026-12-26)
# 모든 장소에 표준 admin 필드: { country, adminType, region, city, district, path }.
# 원천 지도(assets/hub/src/admin_place_map.json)는 실제 행정경계 GeoJSON(별첨 생성 스크립트)으로
# 각 장소의 lat/lon을 점-다각형 판별해 만든 표다. 해안·교량·섬처럼 경계 밖으로 떨어진 소수만
# 주소·이름 근거로 직접 채웠다. 라벨은 한국어·영어 데이터 파일에 각각 그 언어로 들어간다.
ADMIN_MAP_PATH = os.path.join(SRC, "admin_place_map.json")
ADMIN_MAP = {}
if os.path.exists(ADMIN_MAP_PATH):
    with open(ADMIN_MAP_PATH, encoding="utf-8") as f:
        ADMIN_MAP = json.load(f)

COUNTRY_LOCAL = {"cn": "中国", "jp": "日本", "kr": "대한민국"}


def admin_of(data, pid):
    """One place's 4-level admin record, or None when no mapping exists."""
    lang = data["lang"]
    cc = data["country"]
    am = ADMIN_MAP.get(cc) or {}
    entry = (am.get("place") or {}).get(pid)
    if not entry:
        return None
    rk, ck, dk = entry
    reg = (am.get("regions") or {}).get(rk) or {}
    city = (am.get("cities") or {}).get(ck) or {}
    dist = (am.get("districts") or {}).get(dk) or {}
    country = data["meta"]["name"]
    return {
        "country": country,
        "countryCode": cc,
        "adminType": reg.get("adminType", "province"),
        "region": reg.get(lang, ""),
        "regionLocal": reg.get("local", ""),
        "regionKey": rk,
        "city": city.get(lang, ""),
        "cityLocal": city.get("local", ""),
        "cityKey": ck,
        "district": dist.get(lang, ""),
        "districtLocal": dist.get("local", ""),
        "districtKey": dk,
        "path": [country, reg.get(lang, ""), city.get(lang, ""), dist.get(lang, "")],
        "pathLocal": [COUNTRY_LOCAL.get(cc, ""), reg.get("local", ""), city.get("local", ""), dist.get("local", "")],
    }


def add_admin(data):
    """Inject the standard admin field into every place of one data file."""
    for p in data.get("places") or []:
        a = admin_of(data, p["id"])
        if a:
            p["admin"] = a
    return data


def load(name):
    with open(os.path.join(SRC, name), encoding="utf-8") as f:
        return json.load(f)


# ---------------------------------------------------------------- seasons
# 계절 추천 — 2026-12-15 요청. 표에 적힌 곳만 '그 계절에 특히 좋은 곳'으로 두고,
# 나머지는 사계절(all)이다. 목록에 없는 곳에 계절을 지어내지 않는다.
SEASON_OK = ("spring", "summer", "autumn", "winter", "all")


def load_seasons():
    path = os.path.join(SRC, "seasons.json")
    if not os.path.exists(path):
        return {"cn": {}, "jp": {}}
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    out = {}
    for country in ("cn", "jp"):
        table = {}
        for pid, tags in (raw.get(country) or {}).items():
            keep = [t for t in tags if t in SEASON_OK]
            if keep:
                table[pid] = keep
        out[country] = table
    return out


SEASONS = load_seasons()


def season_of(country, pid):
    return list(SEASONS.get(country, {}).get(pid) or ["all"])


def en_opts(opts, tr):
    """The ticket options were read off the Korean hub pages; the English hub shows
    the same priced options with their English text from src/opts_en.json."""
    out = []
    for o in opts or []:
        n = dict(o)
        n["l"] = tr["labels"].get(o.get("l") or "", o.get("l") or "")
        note = o.get("note") or ""
        n["note"] = tr["notes"].get(note, note)
        out.append(n)
    return out


def strip_html(s):
    if not s:
        return ""
    s = re.sub(r"<br\s*/?>", " ", s)
    s = re.sub(r"<[^>]+>", "", s)
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def ck_items(ck, prefix, start=1):
    """Checklist rows in the shape the engine stores them.

    The engine keeps one tick per `items[].id` (state.ck[it.id]), so every row needs
    its own stable id: an empty id made all 28 Kagoshima rows share one tick, and one
    press filled the bar to 100%. The Japanese source also had each row's note pasted
    onto the end of its label, which the page then printed twice (title + note), so the
    title is split off its note here as well.
    """
    out, seen = [], set()
    for i, it in enumerate(ck or []):
        iid = (it.get("id") or "").strip()
        label = strip_html(it.get("label") or "")
        note = strip_html(it.get("note") or "")
        if note and label.endswith(note):
            label = label[: -len(note)].strip()
        if not iid or iid in seen:
            iid = f"{prefix}-ck-{start + i:02d}"
            n = 2
            while iid in seen:
                iid = f"{prefix}-ck-{start + i:02d}-{n}"
                n += 1
        seen.add(iid)
        out.append({"id": iid, "label": label, "note": note})
    return out


def clean_tree(obj, key=""):
    """Data never carries markup: every string that reaches the page is plain text,
    so a <b> or <br> in the source can only ever show as the words it emphasised.
    city.hero is the one exception — it is the drawn page-top illustration (SVG)."""
    if isinstance(obj, str):
        if key == "hero":
            return obj
        return strip_html(obj)
    if isinstance(obj, list):
        return [clean_tree(v, key) for v in obj]
    if isinstance(obj, dict):
        return {k: clean_tree(v, k) for k, v in obj.items()}
    return obj


def _km(a, b):
    """straight-line distance in km between two place records"""
    import math
    try:
        la1, lo1, la2, lo2 = float(a["lat"]), float(a["lon"]), float(b["lat"]), float(b["lon"])
    except (TypeError, ValueError, KeyError):
        return None
    R = 6371.0
    dlat = math.radians(la2 - la1)
    dlon = math.radians(lo2 - lo1)
    h = math.sin(dlat / 2) ** 2 + math.cos(math.radians(la1)) * math.cos(math.radians(la2)) * math.sin(dlon / 2) ** 2
    return 2 * R * math.asin(math.sqrt(h))


def _car_min(km):
    """city driving under 25 km, highway above it — a 200 km pairing is not '545 min'"""
    m = max(3, int(round(km / 24.0 * 60 + 4))) if km < 25 else int(round(km / 70.0 * 60 + 12))
    if m >= 60:
        return int(round(m / 10.0)) * 10
    return int(round(m / 5.0)) * 5 if m >= 10 else m


def _walk_min(km):
    return max(2, int(round(km / 4.5 * 60)))


def _reason(lang, area, km):
    """'같은 권역 · 2.4km · 차로 10분' — the same shape in both languages."""
    dist = ("%.1f" % km) if km < 10 else str(int(round(km)))
    if km < 1.2:
        mins = _walk_min(km)
        move_ko, move_en = "도보 " + str(mins) + "분", str(mins) + " min walk"
    else:
        mins = _car_min(km)
        h, m = mins // 60, mins % 60
        move_ko = ("차로 " + (str(h) + "시간 " if h else "") + (str(m) + "분" if m else "")) if h else "차로 " + str(mins) + "분"
        move_en = ("by car " + (str(h) + "h " if h else "") + (str(m) + "m" if m else "")).strip() if h else "by car " + str(mins) + " min"
    if lang == "en":
        where = ("same area — " + area + " · ") if area else ""
        return where + dist + " km · " + move_en
    where = ("같은 " + area + " 권역 · ") if area else ""
    return where + dist + ("km · " if km >= 1.2 else "km · ") + move_ko


def add_recs(data):
    """Every place gets 2–3 'go together' pairings: the hand-picked ones first,
    then the nearest well-matched places in the same city (never itself)."""
    lang = data["lang"]
    places = data["places"]
    by_id = {p["id"]: p for p in places}
    areas = {a["key"]: a["name"] for a in data.get("areas") or []}
    short = lambda k: (areas.get(k) or "").split(" · ")[-1].split(" ·")[-1]
    by_city = {}
    for p in places:
        by_city.setdefault(p["city"], []).append(p)
    for p in places:
        out, taken = [], set()
        for rid, ko_txt, en_txt in REC_CURATED.get(p["id"], []):
            q = by_id.get(rid)
            if not q or q["id"] == p["id"] or q["city"] != p["city"] or rid in taken:
                continue
            out.append({"id": rid, "why": ko_txt if lang == "ko" else en_txt})
            taken.add(rid)
        # fill up to three with the closest well-matched neighbours in the same city
        if len(out) < 3:
            ranked = []
            for q in by_city[p["city"]]:
                if q["id"] == p["id"] or q["id"] in taken:
                    continue
                km = _km(p, q)
                if km is None:
                    continue
                score = (60 if q.get("area") == p.get("area") else 0)
                score += (4 - int(q.get("grade") or 3)) * 8
                score += 5 if q.get("cat") != p.get("cat") else 0
                score -= min(km, 60) * 1.6
                ranked.append((score, km, q))
            ranked.sort(key=lambda r: (-r[0], r[1]))
            for score, km, q in ranked:
                if len(out) >= 3:
                    break
                area = short(q.get("area")) if q.get("area") == p.get("area") else ""
                out.append({"id": q["id"], "why": _reason(lang, area, km)})
                taken.add(q["id"])
        # 2026-12-30 (v2.12.0): 산시성 소규모 도시(장소 1~2곳)는 같은 도시 풀만으로 추천 2곳을 못 채운다 —
        # 같은 성(region)의 가까운 곳에서 채우고 '산시성 다른 도시'로 표시한다.
        a = admin_of(data, p["id"]) if data.get("country") == "cn" else None
        if len(out) < 2 and a:
            reg = a.get("regionKey")
            extra = []
            for q in places:
                if q["id"] == p["id"] or q["id"] in taken or q["city"] == p["city"]:
                    continue
                qa = admin_of(data, q["id"])
                if not qa or qa.get("regionKey") != reg:
                    continue
                km = _km(p, q)
                if km is None:
                    continue
                score = (4 - int(q.get("grade") or 3)) * 8 + (5 if q.get("cat") != p.get("cat") else 0)
                score -= min(km, 120) * 1.2
                extra.append((score, km, q))
            extra.sort(key=lambda r: (-r[0], r[1]))
            for score, km, q in extra:
                if len(out) >= 2:
                    break
                why = _reason(lang, "", km)
                why = ("산시성 다른 도시 · " + why) if lang == "ko" else ("Elsewhere in Shaanxi · " + why)
                out.append({"id": q["id"], "why": why})
                taken.add(q["id"])
        p["recs"] = out
    return data


def dedupe_sents(s):
    """drop sentences that repeat earlier ones (some source records repeat the lead)."""
    if not s:
        return ""
    parts = re.split(r"(?<=[.!?。])\s+", s)
    seen, out = set(), []
    for p in parts:
        k = p.strip()
        if not k or [x for x in seen if x == k]:
            continue
        seen.add(k)
        out.append(k)
    return " ".join(out)


# ---------------------------------------------------------------- pairings
# "함께 가면 좋은 곳" — 손으로 고른 대표 조합. 두 방향을 모두 적어 어느 쪽 상세창에서
# 열어도 같은 짝이 뜬다. 나머지 장소는 아래 add_recs()가 도시·권역·거리로 채운다.
REC_CURATED = {
    # ---- 시안
    "bmy": [
        ("hq", "같은 린퉁 권역 · 차로 10분 — 오전 병마용, 오후 화청궁이 동선의 정석",
               "Same Lintong district · 10 min by car — the army in the morning, Huaqing Palace after lunch"),
        ("xa-lishan", "병마용에서 차로 10분 · 화청궁 뒤 능선, 봉화대까지 2시간",
                      "10 min by car · the ridge behind Huaqing Palace, 2 h up to the beacon tower"),
    ],
    "hq": [
        ("bmy", "같은 린퉁 권역 · 차로 10분 — 오전 병마용, 오후 화청궁이 동선의 정석",
                "Same Lintong district · 10 min by car — the army in the morning, the palace after lunch"),
        ("xa-lishan", "화청궁 바로 뒤 · 케이블카로 여산 봉화대",
                      "Right behind the palace · cable car up to the Lishan beacon tower"),
    ],
    "xa-lishan": [
        ("hq", "바로 아래 화청궁 · 오후에 내려와 온천지",
               "Huaqing Palace at the foot · come down for the hot springs in the afternoon"),
        ("bmy", "같은 린퉁 권역 · 차로 10분", "Same Lintong district · 10 min by car"),
    ],
    "wall": [
        ("tower", "성안 한가운데 · 남문에서 종루까지 도보 15분",
                  "Middle of the old city · 15 min on foot from the South Gate to the Bell Tower"),
        ("xa-huimin", "북문 밖 회민거리 — 성벽 자전거 뒤 저녁 코스",
                      "Just outside the North Gate — ride the wall, then eat on Muslim Street"),
    ],
    "tower": [
        ("wall", "종루에서 남문까지 성벽 위로 이어 걷기",
                 "Walk the wall from the Bell Tower down to the South Gate"),
        ("xa-huimin", "종루에서 도보 10분 · 저녁 먹거리 골목",
                      "10 min on foot · the evening food lanes"),
        ("mosque", "종루에서 도보 5분 · 화각항 안 청진대사",
                   "5 min on foot · the Great Mosque inside Huajue Lane"),
    ],
    "xa-huimin": [
        ("tower", "회민거리에서 도보 10분 · 종루 야경", "10 min on foot · the Bell Tower at night"),
        ("wall", "북문으로 올라가 성벽 자전거", "Up at the North Gate for the wall bike loop"),
    ],
    "pagoda": [
        ("bunye", "탑에서 남쪽으로 대당불야성 — 저녁 야경 코스",
                  "Tang Paradise night market just south of the pagoda — an evening pairing"),
        ("furong", "같은 곡강 권역 · 차로 8분 · 대당부용원 정원 야경",
                   "Same Qujiang district · 8 min by car · the Tang gardens lit at night"),
        ("museum", "같은 곡강 권역 · 차로 10분 — 오전 박물관, 오후 대안탑",
                   "Same Qujiang district · 10 min by car — museum first, pagoda after"),
    ],
    "bunye": [
        ("pagoda", "바로 북쪽 대안탑 · 탑 등탑 뒤 야경", "The pagoda is just north — climb it, then come back for the lights"),
        ("furong", "같은 곡강 권역 · 차로 6분 · 정원 야경을 이어서",
                   "Same Qujiang district · 6 min by car · two lit gardens in one evening"),
    ],
    "furong": [
        ("bunye", "같은 곡강 권역 · 차로 6분 · 야경 코스", "Same Qujiang district · 6 min by car · night views"),
        ("pagoda", "대당부용원에서 대안탑까지 차로 8분", "8 min by car from the gardens to the pagoda"),
    ],
    "museum": [
        ("pagoda", "같은 곡강 권역 · 차로 10분 — 박물관 뒤 대안탑",
                   "Same Qujiang district · 10 min by car — the pagoda after the museum"),
    ],
    "dmg": [("dahua1935", "같은 성북 권역 · 차로 10분 · 옛 방직공장 카페거리",
                           "Same north district · 10 min by car · the old mill café quarter")],
    "dahua1935": [("dmg", "같은 성북 권역 · 차로 10분 · 대명궁 유적공원",
                           "Same north district · 10 min by car · Daming Palace ruins")],
    "yongxingfang": [("wall", "서문 안 · 성벽과 이어 걷는 야시장", "Inside the West Gate · an evening market to pair with the wall")],
    "qinglong": [("pagoda", "같은 곡강 권역 · 차로 10분 · 대안탑과 한 동선",
                             "Same Qujiang district · 10 min by car · one route with the pagoda")],
    # ---- 상하이
    "sh-waidan": [
        ("sh-nanjinglu", "와이탄에서 난징동루까지 이어 걷는 야경 코스",
                         "Walk straight from the Bund into Nanjing Road — the classic night loop"),
        ("sh-yuyuan", "와이탄에서 차로 10분 · 예원과 위위안루",
                      "10 min by car · Yu Garden and Yu Garden Bazaar"),
    ],
    "sh-nanjinglu": [
        ("sh-waidan", "난징동루 끝에서 와이탄으로 바로 이어짐", "Nanjing Road ends at the Bund — no transfer needed"),
        ("sh-yuyuan", "난징동루에서 도보 15분 · 예원", "15 min on foot from Nanjing Road to Yu Garden"),
    ],
    "sh-yuyuan": [
        ("sh-waidan", "예원에서 차로 10분 · 와이탄 야경", "10 min by car · the Bund at night"),
        ("sh-nanjinglu", "위위안루에서 난징동루까지 도보 15분", "15 min on foot from Yuyuan Bazaar to Nanjing Road"),
    ],
    "sh-pearl": [
        ("sh-tower", "루자쭈이 같은 권역 · 도보 10분 · 전망대 두 곳",
                     "Same Lujiazui block · 10 min on foot · two observation decks"),
        ("sh-lujiazui", "동방명주 아래 루자쭈이 · 도보 5분", "5 min on foot, right under the tower"),
    ],
    "sh-tower": [
        ("sh-pearl", "루자쭈이 같은 권역 · 도보 10분", "Same Lujiazui block · 10 min on foot"),
        ("sh-lujiazui", "상하이타워에서 루자쭈이까지 도보 10분", "10 min on foot from the tower to Lujiazui"),
    ],
    "sh-lujiazui": [
        ("sh-pearl", "루자쭈이 안 · 도보 5분", "Inside Lujiazui · 5 min on foot"),
        ("sh-tower", "루자쭈이에서 상하이타워까지 도보 10분", "10 min on foot to Shanghai Tower"),
    ],
    "sh-tianzifang": [("sh-xintiandi", "같은 프랑스조계 · 차로 10분 · 골목과 카페 잇기",
                                        "Same French Concession · 10 min by car · lanes and cafés")],
    "sh-xintiandi": [("sh-tianzifang", "같은 프랑스조계 · 차로 10분 · 톈즈팡 골목",
                                        "Same French Concession · 10 min by car · Tianzifang lanes")],
    "sh-wukang": [("sh-yuyuanlu", "같은 프랑스조계 · 도보 10분 · 카페 골목 잇기",
                                   "Same French Concession · 10 min on foot · café lanes")],
    "sh-westbund": [("sh-m50", "같은 웨스트번드 · 도보 15분 · 미술관 두 곳",
                               "Same West Bund · 15 min on foot · two museums")],
    "sh-m50": [("sh-westbund", "같은 웨스트번드 · 도보 15분", "Same West Bund · 15 min on foot")],
    "sh-museum": [("sh-histmus", "인민광장 안 · 도보 10분 · 역사박물관", "Both on People's Square · 10 min on foot")],
    # ---- 칭다오
    "qd-zhanqiao": [
        ("qd-cathedral", "잔교에서 도보 15분 · 성미카엘 대성당", "15 min on foot from the pier · St Michael's Cathedral"),
        ("qd-xinhaoshan", "잔교 바로 옆 · 신호산 전망대", "Right beside the pier · the Signal Hill lookout"),
    ],
    "qd-cathedral": [("qd-zhanqiao", "대성당에서 도보 15분 · 잔교", "15 min on foot down to the pier"),
                     ("qd-zhongshan", "대성당에서 도보 10분 · 중산로 쇼핑", "10 min on foot · Zhongshan Road shops")],
    "qd-xinhaoshan": [("qd-zhanqiao", "신호산에서 내려와 잔교까지 도보 10분", "10 min downhill to the pier"),
                      ("qd-zhongshan", "구시가 같은 권역 · 중산로까지 도보 12분", "Same old town · 12 min on foot to Zhongshan Road")],
    "qd-badaguan": [("qd-beach1", "팔대관 끝 · 제1해수욕장으로 이어지는 산책", "Badaguan ends at No.1 Beach — one long walk"),
                    ("qd-taipingshan", "팔대관 안 · 타이핑산 전망", "Inside Badaguan · the Taiping Hill lookout")],
    "qd-may4": [("qd-aofan", "같은 5·4광장 권역 · 도보 15분 · 요트센터 야경", "Same May Fourth Square area · 15 min on foot · marina at night"),
                ("qd-shilaoren", "차로 10분 · 스라오런 해변", "10 min by car · Shilaoren beach")],
    "qd-aofan": [("qd-may4", "요트센터에서 5·4광장까지 도보 15분", "15 min on foot to May Fourth Square")],
    "qd-laoshan": [("qd-taiqing", "라오산 안 · 태청궁까지 차로 20분", "Inside Laoshan · 20 min by car to Taiqing Palace"),
                   ("qd-yangkou", "같은 라오산 권역 · 앙구", "Same Laoshan area · Yangkou")],
    "qd-beer": [("qd-taidong", "맥주박물관에서 도보 15분 · 타이둥 야시장", "15 min on foot · Taidong night market")],
    "qd-jinshatan": [("qd-yinshatan", "황다오 같은 해안 · 차로 10분", "Same Huangdao coast · 10 min by car")],
    # ---- 옌타이
    "yt-yantaishan": [("yt-chaoyang", "옌타이산 아래 · 차오양제 근대거리 도보 10분", "Below the hill · 10 min on foot to the Chaoyang modern lanes"),
                      ("yt-dongpaotai", "즈푸 해안 · 둥파오타이 포대", "On the Zhifu shore · the East Battery")],
    "yt-chaoyang": [("yt-yantaishan", "차오양제에서 옌타이산까지 도보 10분", "10 min on foot up to Yantai Hill"),
                    ("yt-suocheng", "즈푸 구시가 · 쒀청리 옛 성", "Same old town · the Suocheng walled quarter")],
    "yt-penglai": [("yt-baxian", "봉래각 바로 옆 · 팔선과해 전망", "Next to the pavilion · the Eight Immortals outlook"),
                   ("yt-penglai-oldtown", "펑라이 고성 안 · 도보 10분", "Inside Penglai old town · 10 min on foot")],
    "yt-changdao": [("yt-jiuzhangya", "장도 안 · 구장애 절벽까지 차로 20분", "On Changdao · 20 min by car to the Jiuzhang cliffs"),
                    ("yt-yueyawan", "장도 안 · 월아만 해변", "On Changdao · Yueya Bay beach")],
    "yt-yangmadao": [("yt-kunyu", "양마도 건너 곤륜산 · 차로 25분", "Across from Yangma Island · 25 min by car to Kunyu")],
    "yt-wine-museum": [("yt-castel", "장위 와이너리 두 곳 · 시음 코스", "Two Changyu cellars · a tasting route")],
    "yt-moushi": [("yt-taixugong", "치샤 같은 권역 · 도보 10분 · 태허궁", "Same Qixia area · 10 min on foot · Taixu Palace")],
    # ---- 가고시마
    "senganen": [("shiroyama", "센간엔에서 도보 20분 · 시로야마 전망대 노을", "20 min on foot · sunset from Shiroyama lookout")],
    "shiroyama": [("senganen", "시로야마에서 내려와 센간엔 정원", "Down from the lookout to Sengan-en garden")],
    "ferry": [("yunohira", "페리 15분 + 섬 버스 · 유노히라 전망대", "15 min ferry plus the island bus · Yunohira lookout")],
    "yunohira": [("ferry", "유노히라에서 페리 터미널까지 섬 버스", "Island bus back down to the ferry"),
                 ("nagisa", "사쿠라지마 해안 · 용암나기사 족욕", "On the Sakurajima shore · the lava nagisa foot bath")],
    "saraku": [("nagasakibana", "이부스키 같은 권역 · 차로 15분 · 나가사키바나 곶", "Same Ibusuki area · 15 min by car · Cape Nagasakibana"),
               ("ikedako", "차로 15분 · 이케다호 산책", "15 min by car · a walk around Lake Ikeda")],
    "jingu": [("maruo", "기리시마 신궁에서 차로 10분 · 마루오 폭포", "10 min by car · Maruo Falls")],
    "maruo": [("jingu", "마루오 폭포에서 신궁까지 차로 10분", "10 min by car to Kirishima Shrine")],
    "chiranbuke": [("chirantokkou", "지란 같은 마을 · 도보 10분 · 특공평화회관", "Same Chiran village · 10 min on foot · the peace museum")],
    "chirantokkou": [("chiranbuke", "특공회관에서 무가저택 정원까지 도보 10분", "10 min on foot to the samurai gardens")],
    "tenmonkan": [("saigo", "덴몬칸에서 사이고 동상까지 도보 15분", "15 min on foot · the Saigo statue")],
}

# ---------------------------------------------------------------- authoring
AREA_KO = {
    "xa-city": "시안 · 성안", "xa-qujiang": "시안 · 곡강", "xa-north": "시안 · 성북·대명궁",
    "xa-east": "시안 · 동부·린퉁", "xa-south": "시안 · 남부·친링", "xa-west": "시안 · 서부·후시안",
    "xa-yuan": "시안 · 서북", "xa-dongbei": "시안 · 동북", "xa-xixian": "시안 · 웨이허·시셴",
    "xa-far": "시안 · 원거리(화산·타이바이)",
    "sh-bund": "상하이 · 와이탄·예원", "sh-center": "상하이 · 인민광장·프랑스조계",
    "sh-pudong": "상하이 · 루자쭈이·푸동", "sh-west": "상하이 · 웨스트번드",
    "sh-disney": "상하이 · 디즈니", "sh-water": "상하이 · 수향마을", "sh-near": "상하이 · 근교 도시",
    "sh-biz": "상하이 · 훙차오·비즈니스", "sh-far2": "상하이 · 링강", "sh-jingan": "상하이 · 징안",
    "sh-hongkou": "상하이 · 훙커우·둬룬로", "sh-yangpu": "상하이 · 양푸",
    "sh-minhang": "상하이 · 민항·치바오", "sh-qingpu": "상하이 · 칭푸·판룽",
    "sh-songjiang": "상하이 · 쑹장", "sh-zhabei": "상하이 · 자베이·쑤저우허",
    "sh-xujiahui": "상하이 · 쉬자후이", "sh-changning": "상하이 · 창닝",
    "sh-nanpu": "상하이 · 남황푸", "sh-nanhui": "상하이 · 푸동 남부",
    "sh-nanxiang": "상하이 · 난샹", "sh-xinchang": "상하이 · 신창",
    "sh-putuo": "상하이 · 푸퉈", "sh-jiading": "상하이 · 자딩",
    "qd-oldtown": "칭다오 · 노성", "qd-badaguan": "칭다오 · 팔대관", "qd-east": "칭다오 · 5·4광장",
    "qd-laoshan": "칭다오 · 라오산", "qd-sibei": "칭다오 · 스베이·북부", "qd-huangdao": "칭다오 · 황다오",
    "qd-jiaodong": "칭다오 · 자오둥 공항·자오저우",
    "yt-zhifu": "옌타이 · 즈푸", "yt-laishan": "옌타이 · 라이산", "yt-kaifa": "옌타이 · 개발구",
    "yt-mouping": "옌타이 · 무핑", "yt-penglai": "옌타이 · 펑라이", "yt-changdao": "옌타이 · 창다오",
    "yt-qixia": "옌타이 · 치샤", "yt-longkou": "옌타이 · 룽커우", "yt-zhaoyuan": "옌타이 · 자오위안",
    "yt-laizhou": "옌타이 · 라이저우", "yt-haiyang": "옌타이 · 하이양",
    "yt-fushan": "옌타이 · 푸산", "yt-laiyang": "옌타이 · 라이양",
    "bj-huangcheng": "베이징 · 황궁·중심축", "bj-tiantan": "베이징 · 톈탄·첸먼",
    "bj-hutong": "베이징 · 스차하이·융허궁", "bj-haidian": "베이징 · 하이뎬·이화위안",
    "bj-chaoyang": "베이징 · 차오양·798·싼리툰", "bj-xicheng": "베이징 · 서청·금융가",
    "bj-outer": "베이징 · 옌칭·창청",
    "cd-panda": "청두 · 성화·판다기지", "cd-center": "청두 · 칭양·천부광장·콴자이샹쯔",
    "cd-west": "청두 · 문수원·칭양궁·두보초당", "cd-jinjiang": "청두 · 춘시루·타이구리",
    "cd-night": "청두 · 안순랑차오·주옌차오", "cd-wuhou": "청두 · 우허우츠·진리·위린",
    "cd-dujiangyan": "청두 · 두장옌·칭청산", "cd-guanghan": "청두 · 광한·싼싱두이",
    "cq-hongyadong": "충칭 · 홍야둥·차오톈먼", "cq-jiefangbei": "충칭 · 해방비·스바티",
    "cq-liziba": "충칭 · 리쯔바·어링", "cq-dalitang": "충칭 · 인민대례당·싼샤박물관",
    "cq-nanshan": "충칭 · 난산·난빈루", "cq-ciqikou": "충칭 · 츠치커우",
    "cq-wulong": "충칭 · 톈성싼차오", "cq-dazu": "충칭 · 스커", "cq-jiangbei": "충칭 · 관인차오",
    "hz-westlake": "항저우 · 시후구 서호 북안·백제·양공제", "hz-leifeng": "항저우 · 시후구 뇌봉탑·남산로",
    "hz-lingyin": "항저우 · 시후구 링인사·법운", "hz-longjing": "항저우 · 시후구 룽징차 마을",
    "hz-xixi": "항저우 · 시후구 시시 습지", "hz-zhijiang": "항저우 · 시후구 즈장·쏭청·육화탑",
    "hz-liangzhu": "항저우 · 위항구 량주 고성", "hz-hubin": "항저우 · 상청구 호빈·in77",
    "hz-hefang": "항저우 · 상청구 하방제·남송어제", "hz-canal": "항저우 · 궁수구 대운하·공천교",
    "hz-east": "항저우 · 상청구 항저우둥역",
    # 산시성 시안 외 8개 도시 1차 엄선 (2026-12-30)
    "baoji-bronze": "바오지 · 웨이빈구 석구산·청동기박물원", "baoji-city": "바오지 · 진타이구 시내·서부옛거리",
    "baoji-guanshan": "바오지 · 룽현 관산초원", "weinan-hancheng": "웨이난 · 한청 고성",
    "weinan-simaqian": "웨이난 · 한청 지촨진 사마천사당", "weinan-dangjiacun": "웨이난 · 한청 당가촌",
    "yanan-city": "옌안 · 바오타구 시내·보탑산", "yanan-huangdi": "옌안 · 황링현 황제릉",
    "yanan-hukou": "옌안 · 이촨현 호구폭포", "hanzhong-city": "한중 · 한타이구 시내·고한대",
    "hanzhong-xinghan": "한중 · 한타이구 흥한신구", "hanzhong-mianxian": "한중 · 몐현 무후사",
    "yulin-city": "위린 · 위양구 시내·진북대", "yulin-jingbian": "위린 · 징볜현 룽저우 보랑구",
    "xianyang-binzhou": "셴양 · 빈저우시 대불사석굴", "tongchuan-yaozhou": "퉁촨 · 야오저우구 약왕산",
    "shangluo-jinsixia": "상뤄 · 상난현 금사협", "shangluo-zhashui": "상뤄 · 자수현 차수용동",
    "city": "시내·긴코만", "sakura": "사쿠라지마·오스미", "south": "이부스키·사쓰마반도",
    "north": "기리시마·북부·이즈미", "island": "야쿠시마·섬",
}

# ---------------------------------------------------------------- categories
# 2026-12-13: the six broad groups left the ticket list lopsided (China had 97
# heritage against 19 theme), so the two biggest groups were split by what the
# place actually is. The rule reads the place's own tags and the old group, and
# the same keys are written for both languages, so the Korean and English hubs
# always list a place under the same subject.
CAT_CN = [
    ("heritage", "유적·고궁", "Heritage & palaces", "🏯"),
    ("museum", "박물관·전시", "Museums & exhibits", "🏛"),
    # 2026-12-31 (#36399): '사찰·종교'를 불교 사찰('사찰', temple)과 모스크·도교·민간 사당
    # ('종교·사당', religion)으로 나눈다 — 동만 님 "유명사찰 추가, 카테고리도 사찰 추가".
    ("temple", "사찰", "Temples", "🛕"),
    ("religion", "종교·사당", "Shrines & faiths", "🛐"),
    ("nature", "산·호수·자연", "Mountains, lakes & nature", "⛰"),
    ("park", "공원·정원", "Parks & gardens", "🌳"),
    ("show", "공연·야경", "Shows & night views", "🎭"),
    ("art", "예술·창작", "Art & design", "🎨"),
    ("market", "시장·거리", "Markets & streets", "🏮"),
    ("cafe", "카페·골목", "Cafés & lanes", "☕"),
    ("theme", "테마파크·가족", "Theme parks & family", "🎡"),
    ("outer", "근교·당일치기", "Day trips & nearby", "🚄"),
    # 2026-12-13: 여행의 나머지 절반 — 먹고 자는 곳. 중국 4개 도시에는 아직
    # 등록된 식당·숙소가 없어 목록에 칩이 뜨지 않지만(빌더가 실제 장소가 있는
    # 분류만 그린다), 데이터를 더하면 그대로 목록에 나타난다.
    ("food", "식당·맛집", "Food & Dining", "🍽️"),
    ("stay", "숙소·호텔", "Stays & Hotels", "🏨"),
    # 2026-12-18: 중국 4개 도시에도 공항·기차역·항만 같은 교통 거점을 넣는다(일본의 move와 같은 칩).
    ("move", "교통·거점", "Transport & hubs", "🚉"),
]
CAT_JP = [
    ("volcano", "화산·자연", "Volcanoes & nature", "🌋"),
    ("view", "전망·절경", "Lookouts & views", "🌅"),
    ("onsen", "온천·휴양", "Onsen & hot springs", "♨"),
    ("history", "역사·유적", "History & heritage", "🏯"),
    ("museum", "박물관·전시", "Museums & exhibits", "🏛"),
    # 2026-12-13: '미식·시장'을 식당 중심으로 정리하고 카페·숙소를 더했다.
    # 시장·거리 성격이 강한 기존 4곳(덴몬칸 거리·미치노에키·마쿠라자키 어시장 등)은
    # 그대로 food에 남는다 — 여행자가 '먹으러 가는 곳'이라는 점은 같다.
    ("food", "식당·맛집", "Food & Dining", "🍽️"),
    ("cafe", "카페·골목", "Cafés & Alleys", "☕"),
    ("stay", "숙소·호텔", "Stays & Hotels", "🏨"),
    # 2026-12-26: 5대 상위 그룹 도입 — '교통·체험'에 섞여 있던 체험·레저(수족관·동물원·낚시공원·SUP·
    # 글라스보트 등)와 쇼핑몰·백화점을 제자리 세부 분류로 나누고, move는 진짜 교통 거점만 남긴다.
    ("experience", "체험·레저", "Experiences & leisure", "🎟"),
    ("shop", "쇼핑·기념품", "Shopping & souvenirs", "🛍"),
    ("move", "교통·거점", "Transport & hubs", "⛴"),
]


# ---------------------------------------------------------------- 5 top groups (2026-12-26)
# 동만 님 승인(2026-12-26, #28661·#28668·#28675): 중국·일본 1,742곳을 목적별 다섯 상위 그룹으로
# 통일한다. 세부 cat 은 그대로 두어 기존 필터·아이콘·추천을 유지하고, 각 장소에 group 값을
# 하나씩 붙인다. 색은 지도 핀의 기본 색(그룹을 고르면 그 색의 점이 범례 역할도 한다).
GROUPS = [
    ("spot", "명소", "Attractions", "#2563EB"),
    ("food", "식당·카페", "Food & Cafe", "#EA580C"),
    ("shop", "쇼핑", "Shopping", "#9333EA"),
    ("stay", "숙소", "Stay", "#0D9488"),
    ("transit", "교통", "Transit", "#475569"),
]
CN_GROUP_BY_CAT = {
    "heritage": "spot", "museum": "spot", "temple": "spot", "religion": "spot",
    "nature": "spot", "park": "spot",
    "show": "spot", "art": "spot", "outer": "spot", "theme": "spot",
    "cafe": "food", "food": "food", "stay": "stay", "move": "transit",
}
# 2026-12-31 (#36399): temple 버킷(옛 '사찰·종교')에서 모스크·도교·민간 사당을 '종교·사당'(religion)으로
# 덜어 낸다. 사찰(temple)에는 불교 사찰만 남긴다. cat_cn 은 'heritage' 등에서 temple 로 보내는
# 규칙만 있으니 선별한 곳은 여기서 최종 분류를 덮어쓴다.
CN_RELIGION_IDS = {
    # 시안 — 모스크·도교·민간 사당
    "mosque", "xa-chenghuang", "xa-daxuexi", "xa-louguantai", "xa-zhongyang", "xa-baxian",
    "xa-dongyuemiao", "xa-xiaopiyuan", "xa-dapiyuan-mosque", "xa-xiangzimiao",
    "xa-jinxianguan", "xa-huayangmiao", "xa-sanyuan-chenghuang",
    # 타 도시
    "sh-tianhougong", "yt-fujian-huiguan", "yt-yangzhumiao", "cd-qingyang", "tongchuan-yaowangshan",
}
# temple 버킷에 태그(temple)만 있어 함께 묶였던 비종교 장소 — 상하이 근교 고진 3곳은 근교(outer)로.
CN_OUTER_FIX_IDS = {"sh-hangzhou", "sh-luodian", "sh-jinze"}
# 중국 market 29곳 — 하나하나 실제 성격을 읽고 분류(2026-12-26). 전부 이 표에 있어야 한다.
CN_MARKET_GROUP = {
    # 먹자골목·야시장·아침시장 — 먹는 곳
    "yongxingfang": "food", "dxj": "food", "xa-huimin": "food", "xa-sajinqiao": "food",
    "xa-xiaonanmen": "food", "xa-damaishi": "food", "xa-weiqu": "food",
    "xa-dongcangmen": "food", "xa-dongmen-zaoshi": "food", "qd-haipohe": "food",
    "qd-beer-street": "food",
    # 시장·골동품·서예·상업/문화 거리 — 사고 거니는 곳
    "laocaichang": "shop", "xicang": "shop", "sh-nanjinglu": "shop", "xa-shuyuanmen": "shop",
    "xa-luomashi": "shop", "xa-jiefang-antique": "shop", "xa-saige": "shop",
    "xa-baxian-guwu": "shop", "sh-wuzhong": "shop", "xa-sanxuejie": "shop",
    # 옌타이 1차(2026-12-28) 상업·시장 3곳
    "yt-sanzhan": "shop", "yt-hongli": "shop", "yt-zhenhua": "shop",
    # 옌타이 2차(2026-12-28) 상업·시장 5곳
    "yt-jindu-songhua": "shop", "yt-wenhualu-market": "shop", "yt-dongkou-yushi": "shop",
    "yt-fushan-daji": "shop", "yt-penglai-xishan": "shop",
    # 베이징 1차(2026-12-29) 상업·보행 거리 3곳
    "bj-sanlitun": "shop", "bj-wangfujing": "shop", "bj-qianmen": "shop",
    # 청두 1차(2026-12-29) 상업·보행 거리 1곳 (춘시루·타이구리)
    "cd-taikooli": "shop",
    # 충칭 1차(2026-12-29) 먹자골목 (관인차오 하오츠제)
    "cq-guanyinqiao": "food",
    # 충칭 1차(2026-12-29) 보행거리·복합몰 — 보고 걷는 곳
    "cq-jiefangbei": "spot", "cq-raffles": "spot",
    # 항저우 1차(2026-12-29) 보행거리·복합몰 (호빈步行街·in77)
    "hz-hubin": "shop",
    # 옛 거리·역사/예술 거리·산책 골목 — 보는 곳
    "qjc": "spot", "dts": "spot", "xa-kunzhongxiang": "spot", "xa-bingjiaoxiang": "spot",
    "xa-jianguolu": "spot", "xa-xiamaling": "spot", "xa-qinzhen": "spot", "hyde": "spot",
    # v2.19.0 시안 — 복합몰·랜드마크 (완샹청 생명의 나무)
    "xa-xiantree": "spot",
}
JP_GROUP_BY_CAT = {
    "volcano": "spot", "view": "spot", "onsen": "spot", "history": "spot", "museum": "spot",
    "experience": "spot", "shop": "shop", "food": "food", "cafe": "food",
    "stay": "stay", "move": "transit",
}
# 가고시마 move 39곳 전수 분류 — (세부 cat, 상위 group). 진짜 교통 거점 10곳은 move 그대로,
# 쇼핑몰·백화점 6곳은 shop, 명소·체험 시설 23곳은 제자리 세부 분류로 옮긴다.
JP_MOVED = {
    # 교통 거점 (transit) — 공항·기차역·항구·페리·순환 관광버스·관광안내소
    "ferry": ("move", "transit"), "islandview": ("move", "transit"), "cityview": ("move", "transit"),
    "nishioyama": ("move", "transit"), "kg1-kareigawa": ("move", "transit"),
    "kg3-yokogawa-eki": ("move", "transit"), "kg5-kamoike-tarumi-ferry": ("move", "transit"),
    "kg7-nankyu-ferry": ("move", "transit"), "kg8-makurazaki-eki": ("move", "transit"),
    "kg8-bounotsu-annai": ("move", "transit"),
    # 쇼핑몰·백화점·물산관 (shop)
    "kg-frespo-jungle": ("shop", "shop"), "kg-across-yojiro": ("shop", "shop"),
    "kg500-yamakataya": ("shop", "shop"), "kg500-amu": ("shop", "shop"),
    "kg500-maruya": ("shop", "shop"), "kg1-yokado": ("shop", "shop"),
    # 명소·체험 시설 (spot)
    "amuran": ("view", "spot"), "kg2-kenko-mori": ("view", "spot"),
    "kg3-kirishima-mingeimura": ("history", "spot"),
    "uchinoura": ("museum", "spot"), "tnsc": ("museum", "spot"),
    "kg3-yamagawa-geo": ("museum", "spot"), "kg3-takachiho-vc": ("museum", "spot"),
    "kg3-mandarin": ("museum", "spot"),
    "ioworld": ("experience", "spot"), "hirakawa": ("experience", "spot"),
    "kg2-tsurikoen": ("experience", "spot"), "kg2-greenfarm-kiire": ("experience", "spot"),
    "kg3-reimei-cruise": ("experience", "spot"), "kg3-gyusha": ("experience", "spot"),
    "kg3-kanoko": ("experience", "spot"), "kg6-sakurajima-fishing-park": ("experience", "spot"),
    "kg6-glass-boat-nagashima": ("experience", "spot"), "kg6-sup-wagtail": ("experience", "spot"),
    "kg7-mugiuda": ("experience", "spot"), "kg7-shichihou": ("experience", "spot"),
    "kg8-bonotsu-bg": ("experience", "spot"), "kg8-peri-garden": ("experience", "spot"),
    "kg8-ibusuki-tsuri": ("experience", "spot"),
}


def place_group(country, p):
    """the top group (spot / food / shop / stay / transit) of one place."""
    if country == "cn":
        if p.get("cat") == "market":
            g = CN_MARKET_GROUP.get(p.get("id"))
            if not g:
                raise SystemExit(f"CN market place has no group: {p.get('id')}")
            return g
        return CN_GROUP_BY_CAT.get(p.get("cat"), "spot")
    return JP_GROUP_BY_CAT.get(p.get("cat"), "spot")


def groups_for(lang):
    return [{"key": k, "name": n if lang == "ko" else en_, "color": col} for k, n, en_, col in GROUPS]


def _has(tags, *names):
    return bool(set(tags or []) & set(names))


# ---------------------------------------------------------------- guide topics
# 2026-12-17: 03 가이드·FAQ 카테고리 칩이 30개까지 벌어졌다 (대소문자만 다른 money/Money,
# 일회성 태그 warriors·Disney·Mount Hua). 가이드마다 붙던 자유 태그 대신 열두 개의 공통
# 분류 하나로 모은다 — 한국어판과 영문판이 같은 가이드를 같은 칩에 넣는다.
GUIDE_CATS = [
    ("airport", "공항·입국", "Airports & arrival"),
    ("transport", "교통·이동", "Getting around"),
    ("money", "결제·환전", "Money & payment"),
    ("connect", "통신·인터넷", "SIM & data"),
    ("stay", "숙소", "Stays"),
    ("food", "미식·시장", "Food & markets"),
    ("sight", "명소·자연", "Sights & nature"),
    ("onsen", "온천·휴양", "Onsen & wellness"),
    ("culture", "생활·문화", "Local life"),
    ("safety", "안전", "Safety"),
    ("business", "비즈니스", "Business"),
    ("plan", "일정·코스", "Plans & day trips"),
]
GUIDE_CAT_BY_ID = {
    "g-airport": "airport", "g-bizhotel": "stay", "g-bmy": "sight", "g-changhen": "culture",
    "g-chengdu": "plan", "g-delivery": "culture", "g-didi": "transport", "g-esim": "connect",
    "g-exit": "airport", "g-food": "food", "g-hiddenxian": "sight", "g-hotels": "stay",
    "g-hotspring": "onsen", "g-huashan": "sight", "g-localwalk": "culture", "g-luoyang": "plan",
    "g-metro": "transport", "g-museum": "sight", "g-night": "culture", "g-outer": "plan",
    "g-pay": "money", "g-scam": "safety", "g-shopping": "culture", "g-tangnight": "culture",
    "g-wall": "sight", "g-winter": "plan", "g-work": "business",
    "g-qd-2n3d": "plan", "g-qd-airport": "airport", "g-qd-badaguan": "sight", "g-qd-beer": "food",
    "g-qd-business": "business", "g-qd-hotel": "stay", "g-qd-huangdao": "sight", "g-qd-laoshan": "sight",
    "g-qd-metro": "transport", "g-qd-nightmarket": "food", "g-qd-oldtown": "sight",
    "g-qd-seafood": "food", "g-qd-snacks": "food", "g-qd-stations": "transport", "g-qd-winter": "plan",
    "g-yt-2n3d": "plan", "g-yt-airport": "airport", "g-yt-business": "business", "g-yt-changdao": "plan",
    "g-yt-city": "transport", "g-yt-golf-onsen": "onsen", "g-yt-hotel": "stay",
    "g-yt-nightmarket": "food", "g-yt-penglai": "sight", "g-yt-penglai-go": "transport",
    "g-yt-seafood": "food", "g-yt-wine": "food", "g-yt-winter": "plan", "g-yt-yangmadao": "sight",
    "g-yt-zhifu": "sight",
    "sh-g-bund": "sight", "sh-g-disney": "sight", "sh-g-esim": "connect", "sh-g-french": "culture",
    "sh-g-hidden": "sight", "sh-g-metro": "transport", "sh-g-museum": "sight", "sh-g-pay": "money",
    "sh-g-pvg": "airport", "sh-g-rail": "transport", "sh-g-stay": "stay", "sh-g-taxi": "transport",
    "sh-g-work": "business",
    "g-entry": "airport", "g-rail": "transport", "g-wechat-book": "sight", "g-banquet": "business",
    "g-fapiao": "business",
    "g-lost-passport": "safety",
    "g-hanfu": "culture",
    "g-security-battery": "airport",
    "g-domestic-flight": "airport",
    "g-2027-holidays": "plan",
    "g-air-quality": "safety",
    "g-changan-lantern": "culture",
    "g-taxi": "transport", "g-bmy-tips": "sight", "g-pay-limit": "money",
    "g-budget": "money", "g-car": "transport", "g-ibusuki": "onsen", "g-onsen": "onsen",
    "g-sakura": "sight", "g-shiden": "transport", "g-volcano": "safety", "g-yakushima": "plan",
    "g-stay-areas": "stay",
    "g-kr-transit": "transport", "g-kr-etiquette": "culture",
}
# a guide added later (the morning job adds one nearly every day) has no row above yet:
# its free tag is read against these words, then its title, before it lands in 명소·자연.
GUIDE_CAT_WORDS = [
    ("airport", "airport arrival departure flight 터미널 공항 입국 도착 출국 비행기"),
    ("transport", "taxi didi metro bus tram train rail tram station transport driving car ferry "
                  "택시 디디 지하철 버스 전철 기차 철도 렌터카 운전 페리 교통 이동"),
    ("money", "money pay payment cash card budget fee exchange atm 결제 환전 현금 카드 수수료 예산"),
    ("connect", "esim sim data phone wifi internet roaming 통신 데이터 유심 로밍 인터넷"),
    ("stay", "stay hotel hostel ryokan guesthouse 숙소 호텔 료칸 게스트하우스 묵을"),
    ("food", "food eat restaurant market seafood beer wine cafe snack breakfast dinner "
             "미식 맛집 식당 시장 해산물 맥주 와인 카페 야시장 아침"),
    ("onsen", "onsen hot spring sand bath spa wellness 온천 휴양 모래찜질 노천탕"),
    ("safety", "safety scam volcano typhoon earthquake emergency 안전 사기 화산 태풍 지진 재해"),
    ("business", "business work invoice fapiao banquet meeting 출장 비즈니스 회의 영수증 회식 접대"),
    ("plan", "itinerary plan course day trip season weather december january winter spring summer "
             "autumn 일정 코스 당일치기 계절 날씨 겨울 봄 여름 가을"),
    ("culture", "daily shopping life night walk hidden culture living 생활 쇼핑 야경 산책 골목"),
]


def guide_cat(gid, tag, lang="ko"):
    """one of the twelve guide topics, as the page's own label plus a stable key."""
    key = GUIDE_CAT_BY_ID.get(gid)
    if not key:
        hay = " ".join(x for x in (str(tag or ""), str(gid or ""))).lower()
        for k, words in GUIDE_CAT_WORDS:
            if any(w and w in hay for w in words.split()):
                key = k
                break
    if not key:
        key = "sight"
    row = next((r for r in GUIDE_CATS if r[0] == key), GUIDE_CATS[6])
    return key, (row[1] if lang == "ko" else row[2])


def cat_cn(old, tags):
    """one of the eleven China groups a place belongs in."""
    if old == "theme":
        if _has(tags, "theme park", "disney", "zoo", "aquarium"):
            return "theme"
        if _has(tags, "cruise", "show"):
            return "show"
        return "park" if _has(tags, "park") else "theme"
    if old == "outer":
        if _has(tags, "temple"):
            return "temple"
        if _has(tags, "museum"):
            return "museum"
        if _has(tags, "mountain", "hike", "lake"):
            return "nature"
        return "outer"
    if old == "heritage":
        if _has(tags, "temple", "mosque", "taoism"):
            return "temple"
        if _has(tags, "museum") and not _has(tags, "palace", "wall", "tomb", "archaeology", "ruins"):
            return "museum"
        return "heritage"
    if old == "nature":
        if _has(tags, "show"):
            return "show"
        if _has(tags, "garden", "park") and not _has(tags, "mountain", "lake", "hike", "nature"):
            return "park"
        if _has(tags, "temple"):
            return "temple"
        return "nature"
    if old == "art":
        if _has(tags, "market", "street food", "night market", "shopping"):
            return "market"
        if _has(tags, "museum") and not _has(tags, "art"):
            return "museum"
        return "art"
    if old == "cafe":
        if _has(tags, "market", "street food"):
            return "market"
        if _has(tags, "park", "garden"):
            return "park"
        return "cafe"
    return old


def cat_jp(old, tags):
    """one of the Kagoshima groups a place belongs in."""
    if old in ("onsen", "food", "cafe", "stay", "move"):
        return old
    if old == "history":
        if _has(tags, "museum") and not _has(tags, "shrine", "statue", "tomb", "history"):
            return "museum"
        return "history"
    if old == "volcano":
        if _has(tags, "museum"):
            return "museum"
        if _has(tags, "view", "sunset", "night view") and not _has(tags, "volcano", "hike", "waterfall", "nature"):
            return "view"
        return "volcano"
    return old


def refine_cats(places, country):
    """rewrite every place's cat key with the finer group, give every place its top
    group, and keep only the categories that actually hold a place."""
    fn = cat_cn if country == "cn" else cat_jp
    for p in places:
        pid = p.get("id")
        if country == "jp" and pid in JP_MOVED:
            p["cat"] = JP_MOVED[pid][0]
        else:
            p["cat"] = fn(p.get("cat") or "", p.get("tags"))
        if country == "cn":
            if pid in CN_RELIGION_IDS:
                p["cat"] = "religion"
            elif pid in CN_OUTER_FIX_IDS:
                p["cat"] = "outer"
        p["group"] = place_group(country, p)
    if country == "jp":
        left = sorted(p["id"] for p in places if p["cat"] == "move" and p["id"] not in JP_MOVED)
        if left:
            raise SystemExit(f"JP move place missing from JP_MOVED: {left}")
        gone = sorted(i for i in JP_MOVED if i not in {p["id"] for p in places})
        if gone:
            raise SystemExit(f"JP_MOVED names a place that is not in the data: {gone}")
    if country == "cn":
        left = sorted(p["id"] for p in places if p["cat"] == "market" and p["id"] not in CN_MARKET_GROUP)
        if left:
            raise SystemExit(f"CN market place missing from CN_MARKET_GROUP: {left}")
        gone = sorted(i for i in CN_MARKET_GROUP if i not in {p["id"] for p in places})
        if gone:
            raise SystemExit(f"CN_MARKET_GROUP names a place that is not in the data: {gone}")
    cats = sorted({p["cat"] for p in places})
    return cats


# ---------------------------------------------------------------- klook search words
# The Korean hub used to send the Chinese/Japanese characters of a place
# (`p.local`) to Klook's Korean search, which finds almost nothing: Klook titles
# its Korean inventory in Korean ("시안 병마용 입장권", "상하이 예원 입장권").
# The query is now the place name in the page's own language, with the city in
# front so a generic name (성벽·예원·수족관) does not pull the wrong city.
# These overrides were read off klook.com's Korean city pages on 2026-12-13 where
# Klook titles the place differently from the hub (checked: 시안·상하이·가고시마).
KLOOK_QUERY = {
    "museum": {"ko": "시안 산시성 역사박물관", "en": "Shaanxi History Museum Xi'an"},
    "bmy": {"ko": "시안 병마용", "en": "Xi'an Terracotta Army"},
    "sh-tower": {"ko": "상하이 타워 전망대", "en": "Shanghai Tower observation deck"},
    "sh-pearl": {"ko": "상하이 동방명주탑", "en": "Oriental Pearl Tower Shanghai"},
    "sh-cruise": {"ko": "상하이 황푸강 유람선", "en": "Huangpu River cruise Shanghai"},
    "sh-era": {"ko": "상하이 ERA 아크로바틱", "en": "ERA acrobatics show Shanghai"},
    "sh-yuyuan": {"ko": "상하이 예원 입장권", "en": "Yu Garden Shanghai ticket"},
    "sh-disney": {"ko": "상하이 디즈니랜드 티켓", "en": "Shanghai Disneyland ticket"},
    "ioworld": {"ko": "가고시마 아쿠아리움", "en": "Kagoshima aquarium"},
    "senganen": {"ko": "가고시마 센간엔", "en": "Sengan-en Kagoshima"},
    "ferry": {"ko": "가고시마 사쿠라지마 페리", "en": "Sakurajima ferry Kagoshima"},
    "saraku": {"ko": "이부스키 사라쿠 모래찜질", "en": "Ibusuki sand bath"},
}


def klook_query(lang, pid, name, city):
    """the words Klook's search box gets for one place."""
    override = KLOOK_QUERY.get(pid, {}).get(lang)
    if override:
        return override
    nm = re.split(r"[·(/]", name or "")[0]
    nm = re.sub(r"\s+", " ", nm).strip(" -")
    if not nm:
        return city or ""
    if city and city not in nm:
        return city + " " + nm
    return nm


CITY_CN = [
    {"key": "xian", "ko": "시안", "en": "Xi'an", "local": "西安", "chip_ko": "🏮 시안", "chip_en": "🏮 Xi'an",
     "blurb_ko": "성벽 안쪽, 곡강, 린퉁과 친링 기슭.",
     "blurb_en": "Inside the wall, Qujiang, Lintong and the Qinling foothills."},
    {"key": "sh", "ko": "상하이", "en": "Shanghai", "local": "上海", "chip_ko": "🏙️ 상하이", "chip_en": "🏙️ Shanghai",
     "blurb_ko": "와이탄, 루자쭈이, 프랑스조계와 수향마을.",
     "blurb_en": "The Bund, Lujiazui, the French Concession and the water towns."},
    {"key": "qd", "ko": "칭다오", "en": "Qingdao", "local": "青岛", "chip_ko": "🍺 칭다오", "chip_en": "🍺 Qingdao",
     "blurb_ko": "노성과 잔교, 팔대관, 라오산과 황다오 해변.",
     "blurb_en": "The old town and pier, Badaguan, Laoshan and the Huangdao beaches."},
    {"key": "yt", "ko": "옌타이", "en": "Yantai", "local": "烟台", "chip_ko": "🍷 옌타이", "chip_en": "🍷 Yantai",
     "blurb_ko": "옌타이산, 펑라이각, 와이너리, 양마도와 창다오.",
     "blurb_en": "Yantai Hill, Penglai Pavilion, wineries, Yangma Island and Changdao."},
    {"key": "bj", "ko": "베이징", "en": "Beijing", "local": "北京", "chip_ko": "🏯 베이징", "chip_en": "🏯 Beijing",
     "blurb_ko": "자금성과 천안문, 천단·이화원, 후통과 798, 만리장성.",
     "blurb_en": "The Forbidden City and Tiananmen, the Temple of Heaven and Summer Palace, hutongs, 798 and the Great Wall."},
    {"key": "cd", "ko": "청두", "en": "Chengdu", "local": "成都", "chip_ko": "🐼 청두", "chip_en": "🐼 Chengdu",
     "blurb_ko": "판다기지, 두장옌·칭청산, 우허우츠·두보초당, 콴자이샹쯔와 훠궈.",
     "blurb_en": "The Panda Base, Dujiangyan and Mount Qingcheng, Wuhou Shrine and Du Fu Cottage, Kuanzhai Alley and hot pot."},
    {"key": "cq", "ko": "충칭", "en": "Chongqing", "local": "重庆", "chip_ko": "🌉 충칭", "chip_en": "🌉 Chongqing",
     "blurb_ko": "홍야둥과 장강 케이블카, 해방비·스바티, 대족석각·무룽 천생삼교, 훠궈와 샤오몐.",
     "blurb_en": "Hongyadong and the Yangtze cableway, Jiefangbei and Shibati, Dazu Rock Carvings and Wulong, hot pot and xiaomian noodles."},
    {"key": "hz", "ko": "항저우", "en": "Hangzhou", "local": "杭州", "chip_ko": "🍃 항저우", "chip_en": "🍃 Hangzhou",
     "blurb_ko": "서호와 뇌봉탑, 링인사·룽징차밭, 하방제·대운하, 항저우 미식과 차.",
     "blurb_en": "West Lake and Leifeng Pagoda, Lingyin Temple and Longjing tea terraces, Hefang Street, the Grand Canal, Hangzhou cuisine and tea."},
    # 산시성 시안 외 8개 지급시 1차 엄선 (2026-12-30, v2.12.0)
    {"key": "baoji", "ko": "바오지", "en": "Baoji", "local": "宝鸡", "chip_ko": "🟋 바오지", "chip_en": "🟋 Baoji",
     "blurb_ko": "청동기박물원과 석고산, 관산초원, 서부 옛거리 간식.",
     "blurb_en": "The Bronze Ware Museum and Shigu Hill, Guanshan Grassland and the snacks of Xifu Old Street."},
    {"key": "weinan", "ko": "웨이난", "en": "Weinan", "local": "渭南", "chip_ko": "🏯 웨이난", "chip_en": "🏯 Weinan",
     "blurb_ko": "한청 고성과 사마천 사당, 당가촌의 명청 사합원.",
     "blurb_en": "Hancheng Old Town, the shrine of Sima Qian and the Ming–Qing courtyards of Dangjia Village."},
    {"key": "yanan", "ko": "옌안", "en": "Yan'an", "local": "延安", "chip_ko": "🗿 옌안", "chip_en": "🗿 Yan'an",
     "blurb_ko": "황제릉, 보탑산, 호구폭포와 붉은 관광지.",
     "blurb_en": "The Yellow Emperor's Mausoleum, Baota Hill, Hukou Waterfall and the revolutionary sites."},
    {"key": "hanzhong", "ko": "한중", "en": "Hanzhong", "local": "汉中", "chip_ko": "🌾 한중", "chip_en": "🌾 Hanzhong",
     "blurb_ko": "고한대와 무후사, 흥한승경의 한 문화, 한강 강변.",
     "blurb_en": "Guhantai and the Wuhou Shrine in Mian County, Han culture at Xinghan Shengjing and the Han River."},
    {"key": "yulin", "ko": "위린", "en": "Yulin", "local": "榆林", "chip_ko": "🧱 위린", "chip_en": "🧱 Yulin",
     "blurb_ko": "징볜 보랑구의 붉은 단하, 진북대와 홍석협.",
     "blurb_en": "The red Danxia of Jingbian Wave Valley, the Great Wall fortress of Zhenbeitai and Hongshixia."},
    {"key": "xianyang", "ko": "셴양", "en": "Xianyang", "local": "咸阳", "chip_ko": "🛕 셴양", "chip_en": "🛕 Xianyang",
     "blurb_ko": "빈저우 대불사석굴 — 세계유산 실크로드의 당대 석굴.",
     "blurb_en": "The Tang grottoes of Binzhou Dafo Temple, a Silk Road World Heritage point."},
    {"key": "tongchuan", "ko": "퉁촨", "en": "Tongchuan", "local": "铜川", "chip_ko": "⛰️ 퉁촨", "chip_en": "⛰️ Tongchuan",
     "blurb_ko": "손사막의 약왕산과 야오저우의 자기를 잇는 비석·석굴.",
     "blurb_en": "Yaowang Mountain, home of the Tang physician Sun Simiao, and the steles of Yaozhou."},
    {"key": "shangluo", "ko": "상뤄", "en": "Shangluo", "local": "商洛", "chip_ko": "💧 상뤄", "chip_en": "💧 Shangluo",
     "blurb_ko": "금사협 13단 폭포와 친링 산간, 자수 차수용동.",
     "blurb_en": "The thirteen cascades of Jinsixia Gorge and the limestone caves of Zhashui in the Qinling hills."},
]
# ---------------------------------------------------------------- affiliate
def esim_affiliate(country, lang):
    """Airalo (Impact) eSIM links for one country and language.

    The links and the card wording live in assets/hub/src/esim_aff.json, which the
    guide page builders read too, so the hub card and the guide card never drift apart.
    """
    cfg = load("esim_aff.json")
    links = cfg["countries"][country]
    text = cfg["text"][lang]
    return {"u": links["u"], "promo": links["promo"], "code": cfg["code"],
            "title": text[country]["title"], "sub": text[country]["sub"],
            "cta": text[country]["cta"], "promoLabel": text[country]["promo"],
            "codeLabel": text["code"]}


def klook_affiliate(lang, cities):
    """Klook partner links for one language.

    Fieldnote (opennoteworks.com) holds one Klook Affiliate ID per site: 147698.
    Klook credits a booking from the `aid` query parameter on any klook.com URL,
    so every link this builds carries it. A place link opens Klook's search for
    that place's local name — the same form the partner portal's text-link tool
    makes when no single activity page is chosen.
    """
    q = KLOOK_SEARCH[lang]
    return {"aid": KLOOK_AID, "home": KLOOK_HOME[lang], "search": q,
            "city": {c["key"]: q + quote(c[lang]) for c in cities},
            "approved": BOOKING_SITES["klook"].get("approved") is True}


# 예매 사이트 중앙 설정 (2026-12-30, #34824) — assets/hub/src/booking_sites.json 한 곳만
# 고치면 트립닷컴·아고다·클룩의 제휴 파라미터와 호텔 검색 URL 이 네 벌 데이터에 모두 붙는다.
# 승인 규칙 (#35072, 2026-12-30): approved 가 true 인 사이트만 화면에 나온다. 승인 전에는
# allianceid / agoda.extra 가 비어 있고 approved:false 라, hub.js 가 그 사이트(와 예매 버튼)를
# 아예 그리지 않는다. 승인되면 이 파일에서 approved:true + ID 만 채우고 재빌드하면 끝.
BOOKING_SITES_PATH = os.path.join(SRC, "booking_sites.json")
with open(BOOKING_SITES_PATH, encoding="utf-8") as f:
    BOOKING_SITES = json.load(f)

KLOOK_AID = BOOKING_SITES["klook"]["aid"]


def booking_affiliate(lang):
    """Trip.com / Agoda / hotel-search settings for one language (central file).
    Each site dict carries its own `approved` flag straight from booking_sites.json."""
    return {"trip": dict(BOOKING_SITES["trip"]),
            "agoda": dict(BOOKING_SITES["agoda"]),
            "hotelSearch": dict(BOOKING_SITES["hotelSearch"][lang])}

KLOOK_SEARCH = {
    "ko": "https://www.klook.com/ko/search/result/?query=",
    "en": "https://www.klook.com/en-US/search/result/?query=",
}
KLOOK_HOME = {"ko": "https://www.klook.com/ko/", "en": "https://www.klook.com/en-US/"}

# 실제 클룩 상품이 확인된 장소만 상품 상세 페이지로 바로 연결한다(2026-12-16 전수 확인).
# 장소 id → {"ko": 한국어 상품 URL, "en": 영문 상품 URL}. 여기 없는 장소는 클룩 버튼을
# 아예 보여 주지 않는다 — 검색 결과 페이지로 보내면 대부분 0건이 떴다.
KLOOK_PRODUCTS_PATH = os.path.join(SRC, "klook_products.json")
KLOOK_PRODUCTS = {}
if os.path.exists(KLOOK_PRODUCTS_PATH):
    with open(KLOOK_PRODUCTS_PATH, encoding="utf-8") as f:
        KLOOK_PRODUCTS = json.load(f)


def klook_product_url(lang, pid):
    row = KLOOK_PRODUCTS.get(pid) or {}
    return row.get(lang) or ""

CITY_JP = [
    {"key": "kg", "ko": "가고시마", "en": "Kagoshima", "local": "鹿児島", "chip_ko": "🌋 가고시마", "chip_en": "🌋 Kagoshima",
     "blurb_ko": "긴코만 건너 사쿠라지마, 이부스키·사쓰마반도, 기리시마와 야쿠시마.",
     "blurb_en": "Sakurajima across Kinko Bay, Ibusuki and the Satsuma peninsula, Kirishima and Yakushima."},
]

# per-city budget options (taken from the original Korean pages, 2026-12 prices)
BUDGET = {
    "xian": {"hotel": [[150, "이코노미·게스트하우스"], [300, "3성·비즈니스"], [450, "4성"], [750, "5성·럭셔리"]],
             "food": [[50, "간단하게"], [100, "현지식당 보통"], [180, "한 끼는 제대로"]],
             "move": 30, "airport": [[16, "지하철 14호선"], [300, "택시·디디"]], "nights": 2},
    "sh": {"hotel": [[250, "이코노미·게스트하우스"], [450, "3성·비즈니스"], [600, "4성"], [900, "5성·럭셔리"]],
           "food": [[120, "간단하게"], [180, "현지식당 보통"], [260, "한 끼는 제대로"]],
           "move": 40, "airport": [[16, "2호선 지하철"], [100, "자기부상+지하철"]], "nights": 2},
    "qd": {"hotel": [[220, "이코노미·게스트하우스"], [360, "3성·비즈니스"], [520, "4성"], [800, "5성·해변 리조트"]],
           "food": [[100, "간단하게"], [160, "현지식당 보통"], [240, "해산물 한 상"]],
           "move": 30, "airport": [[7, "지하철 8호선"], [260, "택시·디디"]], "nights": 2},
    "yt": {"hotel": [[200, "이코노미·게스트하우스"], [320, "3성·비즈니스"], [480, "4성"], [760, "5성·해변 리조트"]],
           "food": [[100, "간단하게"], [150, "현지식당 보통"], [230, "해산물 한 상"]],
           "move": 35, "airport": [[20, "공항버스"], [250, "택시·디디"]], "nights": 2},
    "bj": {"hotel": [[280, "이코노미·게스트하우스"], [480, "3성·비즈니스"], [720, "4성"], [1200, "5성·럭셔리"]],
           "food": [[100, "간단하게"], [180, "현지식당 보통"], [300, "한 끼는 제대로"]],
           "move": 40, "airport": [[25, "공항철도 (首都공항선)"], [120, "택시·디디"]], "nights": 2},
    "cd": {"hotel": [[220, "이코노미·게스트하우스"], [380, "3성·비즈니스"], [600, "4성"], [1000, "5성·럭셔리"]],
           "food": [[60, "간단하게"], [120, "현지식당 보통"], [220, "한 끼는 제대로"]],
           "move": 35, "airport": [[20, "공항철도 (10·18호선)"], [120, "택시·디디"]], "nights": 2},
    "cq": {"hotel": [[260, "이코노미·게스트하우스"], [420, "3성·비즈니스"], [650, "4성"], [1100, "5성·럭셔리"]],
           "food": [[60, "간단하게"], [110, "현지식당 보통"], [200, "한 끼는 제대로"]],
           "move": 35, "airport": [[7, "공항철도 (10호선)"], [100, "택시·디디"]], "nights": 2},
    "hz": {"hotel": [[260, "이코노미·게스트하우스"], [450, "3성·비즈니스"], [750, "4성"], [1400, "5성·럭셔리"]],
           "food": [[60, "간단하게"], [110, "현지식당 보통"], [200, "한 끼는 제대로"]],
           "move": 30, "airport": [[9, "공항철도 (19호선 机场快线)"], [150, "택시·디디"]], "nights": 2},
    # 산시성 시안 외 8개 도시 1차 (2026-12-30, ¥ 기준)
    "baoji": {"hotel": [[220, "이코노미·게스트하우스"], [380, "3성·비즈니스"], [560, "4성"], [900, "5성·럭셔리"]],
              "food": [[50, "간단하게"], [90, "현지식당 보통"], [160, "한 끼는 제대로"]],
              "move": 30, "airport": [[60, "공항철도+高铁 (약 1시간 40분)"], [320, "택시·전세차"]], "nights": 2},
    "weinan": {"hotel": [[200, "이코노미·게스트하우스"], [330, "3성·비즈니스"], [500, "4성"], [800, "5성·럭셔리"]],
               "food": [[50, "간단하게"], [90, "현지식당 보통"], [150, "한 끼는 제대로"]],
               "move": 30, "airport": [[35, "공항버스·高铁 (약 1시간)"], [220, "택시·디디"]], "nights": 2},
    "yanan": {"hotel": [[200, "이코노미·게스트하우스"], [320, "3성·비즈니스"], [480, "4성"], [800, "5성·럭셔리"]],
              "food": [[45, "간단하게"], [80, "현지식당 보통"], [140, "한 끼는 제대로"]],
              "move": 30, "airport": [[25, "공항버스"], [120, "택시·디디"]], "nights": 2},
    "hanzhong": {"hotel": [[190, "이코노미·게스트하우스"], [300, "3성·비즈니스"], [460, "4성"], [850, "5성·리조트"]],
                 "food": [[40, "간단하게"], [75, "현지식당 보통"], [130, "한 끼는 제대로"]],
                 "move": 30, "airport": [[20, "공항버스"], [100, "택시·디디"]], "nights": 2},
    "yulin": {"hotel": [[180, "이코노미·게스트하우스"], [290, "3성·비즈니스"], [440, "4성"], [750, "5성·럭셔리"]],
              "food": [[45, "간단하게"], [80, "현지식당 보통"], [140, "한 끼는 제대로"]],
              "move": 30, "airport": [[20, "공항버스"], [100, "택시·디디"]], "nights": 2},
    "xianyang": {"hotel": [[200, "이코노미·게스트하우스"], [340, "3성·비즈니스"], [520, "4성"], [850, "5성·럭셔리"]],
                 "food": [[45, "간단하게"], [85, "현지식당 보통"], [150, "한 끼는 제대로"]],
                 "move": 30, "airport": [[15, "공항철도 14호선·공항버스"], [100, "택시·디디"]], "nights": 2},
    "tongchuan": {"hotel": [[180, "이코노미·게스트하우스"], [290, "3성·비즈니스"], [440, "4성"], [750, "5성·럭셔리"]],
                  "food": [[40, "간단하게"], [75, "현지식당 보통"], [130, "한 끼는 제대로"]],
                  "move": 28, "airport": [[45, "공항철도+高铁 (약 1시간 30분)"], [260, "택시·전세차"]], "nights": 2},
    "shangluo": {"hotel": [[180, "이코노미·게스트하우스"], [290, "3성·비즈니스"], [450, "4성"], [750, "5성·럭셔리"]],
                 "food": [[40, "간단하게"], [75, "현지식당 보통"], [130, "한 끼는 제대로"]],
                 "move": 30, "airport": [[50, "공항철도+高铁·버스"], [280, "택시·전세차"]], "nights": 2},
    "kg": {"hotel": [[9000, "비즈니스 호텔"], [14000, "3~4성"], [22000, "온천 료칸"], [35000, "프리미엄 료칸"]],
           "food": [[2500, "간단하게"], [4000, "현지식당 보통"], [7000, "한 끼는 제대로"]],
           "move": 1500, "airport": [[1300, "공항 리무진"], [12000, "택시"]], "nights": 2},
}

# The same price options in English. The English hub used to print the Korean labels
# straight into its budget dropdowns, so it gets its own table here, keyed the same way.
BUDGET_EN = {
    "xian": {"hotel": [[150, "Economy · guesthouse"], [300, "3-star · business"], [450, "4-star"], [750, "5-star · luxury"]],
             "food": [[50, "Quick bite"], [100, "Local restaurant"], [180, "A proper dinner"]],
             "airport": [[16, "Metro line 14"], [300, "Taxi · DiDi"]]},
    "sh": {"hotel": [[250, "Economy · guesthouse"], [450, "3-star · business"], [600, "4-star"], [900, "5-star · luxury"]],
           "food": [[120, "Quick bite"], [180, "Local restaurant"], [260, "A proper dinner"]],
           "airport": [[16, "Metro line 2"], [100, "Maglev + metro"]]},
    "qd": {"hotel": [[220, "Economy · guesthouse"], [360, "3-star · business"], [520, "4-star"], [800, "5-star · beach resort"]],
           "food": [[100, "Quick bite"], [160, "Local restaurant"], [240, "Seafood dinner"]],
           "airport": [[7, "Metro line 8"], [260, "Taxi · DiDi"]]},
    "yt": {"hotel": [[200, "Economy · guesthouse"], [320, "3-star · business"], [480, "4-star"], [760, "5-star · beach resort"]],
           "food": [[100, "Quick bite"], [150, "Local restaurant"], [230, "Seafood dinner"]],
           "airport": [[20, "Airport bus"], [250, "Taxi · DiDi"]]},
    "bj": {"hotel": [[280, "Economy · guesthouse"], [480, "3-star · business"], [720, "4-star"], [1200, "5-star · luxury"]],
           "food": [[100, "Quick bite"], [180, "Local restaurant"], [300, "A proper dinner"]],
           "airport": [[25, "Airport Express (Capital)"], [120, "Taxi · DiDi"]]},
    "cd": {"hotel": [[220, "Economy · guesthouse"], [380, "3-star · business"], [600, "4-star"], [1000, "5-star · luxury"]],
           "food": [[60, "Quick bite"], [120, "Local restaurant"], [220, "A proper dinner"]],
           "airport": [[20, "Airport metro (Lines 10 / 18)"], [120, "Taxi · DiDi"]]},
    "cq": {"hotel": [[260, "Economy · guesthouse"], [420, "3-star · business"], [650, "4-star"], [1100, "5-star · luxury"]],
           "food": [[60, "Quick bite"], [110, "Local restaurant"], [200, "A proper dinner"]],
           "airport": [[7, "Airport metro (Line 10)"], [100, "Taxi · DiDi"]]},
    "hz": {"hotel": [[260, "Economy · guesthouse"], [450, "3-star · business"], [750, "4-star"], [1400, "5-star · luxury"]],
           "food": [[60, "Quick bite"], [110, "Local restaurant"], [200, "A proper dinner"]],
           "airport": [[9, "Airport metro (Line 19 express)"], [150, "Taxi · DiDi"]]},
    "baoji": {"hotel": [[220, "Economy · guesthouse"], [380, "3-star · business"], [560, "4-star"], [900, "5-star · luxury"]],
              "food": [[50, "Quick bite"], [90, "Local restaurant"], [160, "A proper dinner"]],
              "airport": [[60, "Airport rail + HSR (~1 h 40 min)"], [320, "Taxi · private car"]]},
    "weinan": {"hotel": [[200, "Economy · guesthouse"], [330, "3-star · business"], [500, "4-star"], [800, "5-star · luxury"]],
               "food": [[50, "Quick bite"], [90, "Local restaurant"], [150, "A proper dinner"]],
               "airport": [[35, "Airport bus + HSR (~1 h)"], [220, "Taxi · DiDi"]]},
    "yanan": {"hotel": [[200, "Economy · guesthouse"], [320, "3-star · business"], [480, "4-star"], [800, "5-star · luxury"]],
              "food": [[45, "Quick bite"], [80, "Local restaurant"], [140, "A proper dinner"]],
              "airport": [[25, "Airport bus"], [120, "Taxi · DiDi"]]},
    "hanzhong": {"hotel": [[190, "Economy · guesthouse"], [300, "3-star · business"], [460, "4-star"], [850, "5-star · resort"]],
                 "food": [[40, "Quick bite"], [75, "Local restaurant"], [130, "A proper dinner"]],
                 "airport": [[20, "Airport bus"], [100, "Taxi · DiDi"]]},
    "yulin": {"hotel": [[180, "Economy · guesthouse"], [290, "3-star · business"], [440, "4-star"], [750, "5-star · luxury"]],
              "food": [[45, "Quick bite"], [80, "Local restaurant"], [140, "A proper dinner"]],
              "airport": [[20, "Airport bus"], [100, "Taxi · DiDi"]]},
    "xianyang": {"hotel": [[200, "Economy · guesthouse"], [340, "3-star · business"], [520, "4-star"], [850, "5-star · luxury"]],
                 "food": [[45, "Quick bite"], [85, "Local restaurant"], [150, "A proper dinner"]],
                 "airport": [[15, "Airport metro Line 14 · bus"], [100, "Taxi · DiDi"]]},
    "tongchuan": {"hotel": [[180, "Economy · guesthouse"], [290, "3-star · business"], [440, "4-star"], [750, "5-star · luxury"]],
                  "food": [[40, "Quick bite"], [75, "Local restaurant"], [130, "A proper dinner"]],
                  "airport": [[45, "Airport rail + HSR (~1 h 30 min)"], [260, "Taxi · private car"]]},
    "shangluo": {"hotel": [[180, "Economy · guesthouse"], [290, "3-star · business"], [450, "4-star"], [750, "5-star · luxury"]],
                 "food": [[40, "Quick bite"], [75, "Local restaurant"], [130, "A proper dinner"]],
                 "airport": [[50, "Airport rail + HSR · bus"], [280, "Taxi · private car"]]},
    "kg": {"hotel": [[9000, "Business hotel"], [14000, "3–4 star"], [22000, "Onsen ryokan"], [35000, "Premium ryokan"]],
           "food": [[2500, "Quick bite"], [4000, "Local restaurant"], [7000, "A proper dinner"]],
           "airport": [[1300, "Airport limousine bus"], [12000, "Taxi"]]},
}


def budget_of(lang, city_key):
    """one city's budget block in the page's own language."""
    b = BUDGET[city_key]
    if lang != "en":
        return {"hotel": b["hotel"], "food": b["food"], "move": b["move"],
                "airport": b["airport"], "nights": b["nights"]}
    e = BUDGET_EN[city_key]
    return {"hotel": e["hotel"], "food": e["food"], "move": b["move"],
            "airport": e["airport"], "nights": b["nights"]}

MAP_BOUNDS_CN = {
    "xian": [("map/xian-wide.jpg", 107.40784, 33.62034, 110.45242, 35.2187),
             ("map/xian-mid.jpg", 108.53000, 34.03000, 109.36000, 34.47000),
             ("map/xian-city.jpg", 108.79768, 34.14253, 109.08732, 34.35237)],
    "sh": [("map/sh-wide.jpg", 119.75021, 29.79234, 122.31979, 31.58501),
           ("map/sh-mid.jpg", 121.07000, 31.02000, 121.91000, 31.46000),
           ("map/sh-city.jpg", 121.31154, 31.10634, 121.67346, 31.37353)],
    "qd": [("map/qd-wide.jpg", 119.01057, 35.38987, 121.78943, 37.20676),
           ("map/qd-mid.jpg", 119.95500, 35.85500, 120.79500, 36.29500),
           ("map/qd-city.jpg", 120.21118, 35.96651, 120.53882, 36.18337)],
    "yt": [("map/yt-wide.jpg", 119.62051, 36.45774, 122.07047, 38.36858),
           ("map/yt-mid.jpg", 120.99500, 37.27500, 121.83500, 37.71500),
           ("map/yt-city.jpg", 121.21445, 37.36335, 121.61555, 37.63649)],
    "bj": [("map/bj-wide.jpg", 115.30014, 39.35023, 117.64984, 41.15022),
           ("map/bj-mid.jpg", 116.00000, 39.64998, 116.79995, 40.25005),
           ("map/bj-city.jpg", 116.29998, 39.85000, 116.51997, 40.01000)],
    "cd": [("map/cd-wide.jpg", 103.46752, 30.56315, 104.31999, 31.0644),
           ("map/cd-mid.jpg", 103.88002, 30.51998, 104.38007, 30.85994),
           ("map/cd-city.jpg", 103.99499, 30.62499, 104.10001, 30.69502)],
    "cq": [("map/cq-wide.jpg", 105.19958, 28.10106, 110.20111, 32.19886),
           ("map/cq-mid.jpg", 106.29993, 29.41986, 106.75003, 29.64987),
           ("map/cq-city.jpg", 106.52000, 29.52298, 106.61502, 29.60003)],
    "hz": [("map/hz-wide.jpg", 118.29941, 29.14976, 120.74936, 30.60009),
           ("map/hz-mid.jpg", 119.91989, 30.11989, 120.35007, 30.41996),
           ("map/hz-city.jpg", 120.10001, 30.22500, 120.18498, 30.27200)],
    # 산시성 시안 외 8개 도시 1차 (2026-12-30) — wide(스팟 전체 포함) + detail(중심부 확대)
    "baoji": [("map/baoji-wide.jpg", 106.49529, 34.28871, 107.28836, 34.78448),
           ("map/baoji-detail.jpg", 106.87946, 34.36228, 107.17712, 34.54856)],
    "weinan": [("map/weinan-wide.jpg", 110.26497, 35.27814, 110.61893, 35.63219),
           ("map/weinan-detail.jpg", 110.36556, 35.38513, 110.51422, 35.53376)],
    "yanan": [("map/yanan-wide.jpg", 109.08119, 35.42207, 110.63713, 36.77354),
           ("map/yanan-detail.jpg", 109.34006, 36.04743, 109.92405, 36.55488)],
    "hanzhong": [("map/hanzhong-wide.jpg", 106.56738, 33.02622, 107.09267, 33.18239),
           ("map/hanzhong-detail.jpg", 106.82384, 33.02349, 107.02126, 33.17219)],
    "yulin": [("map/yulin-wide.jpg", 108.87863, 37.3898, 109.88388, 38.46703),
           ("map/yulin-detail.jpg", 109.36306, 37.90385, 109.74037, 38.30826)],
    "xianyang": [("map/xianyang-wide.jpg", 107.81502, 34.89607, 108.16898, 35.25011),
           ("map/xianyang-detail.jpg", 107.91767, 34.99864, 108.06633, 35.14728)],
    "tongchuan": [("map/tongchuan-wide.jpg", 108.82439, 34.72835, 109.17835, 35.08255),
           ("map/tongchuan-detail.jpg", 108.92687, 34.83114, 109.07553, 34.9798)],
    "shangluo": [("map/shangluo-wide.jpg", 108.93631, 33.42571, 110.79025, 33.59746),
           ("map/shangluo-detail.jpg", 109.51584, 33.43689, 110.21175, 33.58574)],
}
# 중국 전체 지도 — 여러 도시를 같이 켜거나 하루 동선이 도시 경계를 넘을 때 화면을 꽉 채우는 배경
MAP_BOUNDS_CN_ALL = [("map/cn-all.jpg", 100.63477, 27.68353, 124.85962, 42.09822)]
MAP_BOUNDS_JP = {"kg": [("map/kagoshima-city-detail.jpg", 130.390034, 31.499970, 130.719967, 31.719990),
                      ("map/kagoshima-all.jpg", 129.44641, 29.90614, 131.37863, 32.60352)]}

PRESET_KO = {
    "xa-2d": ("시안 1박 2일", "성벽과 회민거리, 다음 날 병마용", ["성안", "린퉁"]),
    "xa-3d": ("시안 2박 3일", "섬서역사박물관과 화산까지", ["성벽과 시내", "린퉁", "화산"]),
    "sh-2d": ("상하이 1박 2일", "와이탄·푸동, 다음 날 옛 조계", ["와이탄·푸동", "옛 도심"]),
    "sh-3d": ("상하이 2박 3일", "수향마을과 웨스트번드 미술관까지", ["와이탄", "조계", "수향마을"]),
    "xa-wk": ("주말 · 조용한 시안", "사찰과 골목, 대당 야경", ["성안"]),
    "sh-wk": ("주말 · 프랑스조계", "커피와 골목, 웨스트번드", ["조계와 강변"]),
    "qd-2d": ("칭다오 1박 2일", "노성과 맥주박물관, 다음 날 해변", ["노성", "팔대관과 맥주"]),
    "qd-3d": ("칭다오 2박 3일", "시내, 라오산, 해안", ["노성", "라오산", "동부 해안"]),
    "yt-2d": ("옌타이 1박 2일", "즈푸, 다음 날 펑라이", ["즈푸", "펑라이"]),
    "yt-3d": ("옌타이 2박 3일", "시내, 펑라이, 양마도", ["즈푸", "펑라이", "양마도"]),
    "kg-1d": ("가고시마 당일치기", "시내·정원·사쿠라지마를 순환버스와 페리로", ["시내·사쿠라지마"]),
    "kg-2d": ("1박 2일 · 시내와 화산", "첫날은 역사와 미식, 둘째 날은 섬", ["성하마을", "사쿠라지마"]),
    "kg-3d": ("2박 3일 · 이부스키까지", "셋째 날 모래찜질과 가이몬다케, 지란", ["시내", "사쿠라지마", "이부스키·지란"]),
    "kg-wk": ("주말 · 기리시마 온천", "신궁과 폭포, 긴 온천 한 번", ["기리시마"]),
    "kg-drive": ("주말 드라이브 · 남부 해안", "가이몬다케와 지란, 노마의 노을", ["사쓰마반도"]),
}

QUICK_KO = {
    "cn": [["종루행 공항버스", 25], ["병마용 입장권", 120], ["성벽 + 자전거", 99],
           ["3성 호텔 1박", 300], ["지하철 1회", 3], ["대안탑", 50]],
    "jp": [["사쿠라지마 페리(편도)", 250], ["아일랜드뷰 1일권", 500], ["시티뷰 1일권", 700],
           ["사라쿠 모래찜질", 1500], ["흑돼지 정식", 2000], ["쇼추 한 잔", 500]],
}

PHRASE_KO = {
    "cn": ["안녕하세요", "이거 얼마예요?", "안 맵게 해주세요", "지하철역이 어디예요?", "도와주세요"],
    "jp": ["실례합니다", "이거 얼마예요?", "이거 주세요", "영어 메뉴 있어요?", "도와주세요"],
}

SOS_KO = {
    "cn": [("110", "경찰", "영어 지원이 제한적입니다. 호텔에 통역을 부탁하세요."),
           ("120", "구급차", "응급 의료는 ‘jijiu(急救)’라고 말하면 통합니다."),
           ("119", "소방·구조", "구조 요청도 119로 받습니다."),
           ("12308", "중국 영사보호 핫라인", "여권 분실·사건사고 때 24시간 한국어 상담.")],
    "jp": [("110", "경찰", "영어 지원이 제한적입니다. 관광 안내소에 통역을 부탁하세요."),
           ("119", "구급·소방", "구급차는 ‘큐큐(救急)’라고 말하면 됩니다."),
           ("118", "해상보안청", "바다·페리에서 생긴 사고."),
           ("050-3816-2787", "재팬 비지터 핫라인(JNTO)", "24시간 · 영어·중국어·한국어.")],
}

FAQ_KO = {
    "cn": [
        ("시안과 상하이는 며칠씩 필요하나요?",
         "시안은 시내·린퉁·산악 일정으로 3일, 상하이는 와이탄·푸동·조계로 2~3일입니다. 두 도시는 고속철로 5~6시간 거리입니다."),
        ("비자가 필요한가요?",
         "한국 여권은 관광·비즈니스 목적이면 30일까지 무비자입니다. 제도가 바뀌니 예약 전에 꼭 확인하세요."),
        ("알리페이 3% 수수료는 정말 붙나요?",
         "건당 200위안을 넘는 금액에만 붙습니다. 300위안이면 3위안, 150위안이면 0원입니다."),
        ("병마용은 당일 예약 없이 갈 수 있나요?",
         "그날 표가 남아 있을 때만 가능합니다. 여권으로 시간대 예약을 며칠 전에 잡으세요. 연휴에는 조기 매진됩니다."),
        ("중국에서 구글 지도를 쓸 수 있나요?",
         "거의 안 됩니다. 고덕지도(Amap)나 애플 지도를 쓰고 오프라인 지도를 저장하세요. 해외 eSIM이면 구글도 열립니다."),
        ("12월은 얼마나 추운가요?",
         "시안은 0~8도로 건조하고, 상하이는 5~12도로 습합니다. 두 도시 모두 두꺼운 외투가 필요하고, 시안 화산은 장갑까지 챙기세요."),
        ("어느 도시를 먼저 가는 게 좋나요?",
         "시안에 들어가 고속철로 상하이에서 나오는 편이 돌아오는 구간을 줄이고 여정이 자연스럽습니다."),
        ("수돗물을 마셔도 되나요?",
         "식수로는 안 됩니다. 호텔 생수를 쓰고, 편의점에서 2~3위안에 살 수 있습니다."),
        ("칭다오와 옌타이는 며칠씩 필요하나요?",
         "각각 2~3일입니다. 칭다오는 노성·라오산·황다오 해변, 옌타이는 즈푸·펑라이각, 1박을 더하면 창다오까지입니다."),
        ("칭다오와 옌타이에 지하철이 있나요?",
         "칭다오는 1·2·3·4·8·11·13호선이 있습니다. 옌타이는 지하철이 없어 버스와 디디를 씁니다."),
    ],
    "jp": [
        ("가고시마는 2일이 좋은가요, 3일이 좋은가요?",
         "2일이면 시내와 사쿠라지마를 넉넉히 봅니다. 이부스키·지란을 넣거나 야쿠시마를 가려면 하루를 더하세요."),
        ("렌터카가 필요한가요?",
         "시내와 사쿠라지마는 필요 없습니다. 사타곶, 오가와 폭포, 구로카미 도리이, 이즈미, 다네가시마는 차가 있어야 편합니다."),
        ("사쿠라지마는 안전한가요?",
         "경보 레벨 1~2(평상시)면 안전합니다. 레벨 3이면 분화구 2km 구역이 통제되고 페리와 마을은 정상 운영됩니다. 매일 아침 항구에서 레벨을 확인하세요."),
        ("겨울에도 모래찜질을 할 수 있나요?",
         "할 수 있고 오히려 겨울이 좋습니다. 모래가 따뜻하고 해변이 한산합니다. 사라쿠는 12/14~12/18 정비 휴무입니다."),
        ("야쿠시마는 어떻게 가나요?",
         "가고시마항에서 고속선 2.5시간(왕복 약 1만 엔) 또는 40분 비행기입니다. 연휴에는 배를 미리 예약하세요."),
        ("꼭 봐야 할 것은 무엇인가요?",
         "노을 질 때 시로야마, 센간엔, 사쿠라지마행 페리, 모래찜질 한 번입니다. 나머지는 시간이 정합니다."),
        ("영어가 통하나요?",
         "호텔과 주요 관광지에서는 대체로 통합니다. 그 밖에는 적습니다. 오프라인 지도와 번역 앱을 준비하세요."),
        ("숙소는 어디가 좋나요?",
         "미식과 노면전차는 덴몬칸, 이동은 가고시마추오, 온천 1박은 이부스키나 기리시마입니다."),
    ],
}


# ---------------------------------------------------------------- helpers
def cn_ko_records(ko):
    """id -> korean record for the four Chinese cities."""
    rec = {}
    for city, lst in ko["XH_CPDATA"].items():
        for p in lst:
            rec[p["id"]] = dict(p, city=city)
    for p in ko["XH_NEW"].get("xian", []) + ko["XH_NEW"].get("sh", []):
        base = rec.setdefault(p["id"], {})
        base.update({k: v for k, v in p.items() if v not in (None, "")})
    for city in ("qd", "yt", "bj", "cd", "cq", "hz", "baoji", "weinan", "yanan", "hanzhong", "yulin", "xianyang", "tongchuan", "shangluo"):
        c4 = ko["XH4"][city]
        for p in c4["spots"]:
            base = rec.setdefault(p["id"], {})
            base.update({k: v for k, v in p.items() if v not in (None, "")})
            base["city"] = city
    return rec


def parse_opts(dom):
    """ticket option blocks -> {placeId: [ {id,label,note,fee} ]}"""
    out = {}
    for city, blocks in dom.items():
        for pid, block in (blocks or {}).items():
            if pid in out:
                continue
            opts = []
            for m in re.finditer(
                    r'<input[^>]*data-tk="([^"]+)"[^>]*data-fee="([^"]*)"[^>]*>'
                    r'<span class="box"></span><span class="opt-txt"><b>(.*?)</b>(?:<small>(.*?)</small>)?</span>'
                    r'<span class="opt-fee">(.*?)</span>', block, re.S):
                opt_id, fee, label, note, fee_txt = m.groups()
                opts.append({
                    "id": opt_id,
                    "l": strip_html(label),
                    "note": strip_html(note or ""),
                    "f": float(fee) if fee else 0,
                    "feeText": strip_html(fee_txt or ""),
                })
            if opts:
                out[pid] = opts
    return out



COMMON_TOPIC = {
    "결제": "pay", "pay": "pay", "money": "pay",
    "안전": "safety", "safety": "safety",
    "통신": "phone", "phone": "phone", "esim": "phone",
}

# a guide's id ends in the subject it covers, and the same subject is spelt with a
# different category in each language. Mapping by id keeps the two hubs listing the
# same guides under the same subject.
GUIDE_TOPIC = {"esim": "phone", "phone": "phone", "pay": "pay", "money": "pay", "safety": "safety"}
TOPIC_CAT = {"ko": {"phone": "통신", "pay": "결제", "safety": "안전"},
             "en": {"phone": "phone", "pay": "money", "safety": "safety"}}
CITY_PREFIX = ("sh-", "qd-", "yt-", "kgh-", "koj-")


# ---------------------------------------------------------------- guide scope (2026-12-26, #29444)
# 사용자 지시: "현재 작성이 되어있는 가이드의 경우에는 통합적으로 운영해주고 지역 내용의
# 경우 각 지역 조회 시 상단에 표시". 100편(중국 86·일본 14)을 제목·id·내용 기준으로 나눈다.
#   · common — 나라 전체에 두루 적용되는 통합·공통 주제(결제·eSIM·입국·철도 예매·택배·
#              택스리펀드·发票·지도 앱 등). `가이드·FAQ`(탭 03)에서 통합 목록으로 보인다.
#   · region — 특정 성·직할시·시·구/현 전용. `regionKeys` 는 맵·장소 탭의 4단계 행정구역
#              트리 노드 키(adminBuildTree)와 같다: 국가(cc) / 성·현(cc/regionKey) /
#              시(cc/regionKey/cityKey) / 구·현(cc/regionKey/cityKey/districtKey).
#              지역 조회 시 그 노드(또는 하위·상위 노드)에 걸리는 지역 가이드만 상단에 뜬다.
GUIDE_COMMON = {
    "kr": {"g-kr-transit", "g-kr-etiquette"},
    "cn": {
        "g-amap", "g-courier-sf", "g-delivery", "g-didi", "g-entry", "g-esim", "g-esim-vpn",
        "g-fapiao", "g-lost-passport", "g-pay", "g-pay-limit", "g-rail", "g-tax-refund", "g-security-battery", "g-domestic-flight", "g-2027-holidays", "sh-g-esim", "sh-g-pay",
    },
    "jp": set(),
}
GUIDE_REGION_NODE = {
    "cn": {
        # 시안 — 시안시(산시성)
        "g-airport": ["cn/shaanxi/xian"], "g-bizhotel": ["cn/shaanxi/xian"],
        "g-chengdu": ["cn/shaanxi/xian"], "g-exit": ["cn/shaanxi/xian"],
        "g-food": ["cn/shaanxi/xian"], "g-hiddenxian": ["cn/shaanxi/xian"],
        "g-hotels": ["cn/shaanxi/xian"], "g-localwalk": ["cn/shaanxi/xian"],
        "g-luoyang": ["cn/shaanxi/xian"], "g-metro": ["cn/shaanxi/xian"],
        "g-museum": ["cn/shaanxi/xian"], "g-night": ["cn/shaanxi/xian"],
        "g-outer": ["cn/shaanxi/xian"], "g-shopping": ["cn/shaanxi/xian"],
        "g-tangnight": ["cn/shaanxi/xian"], "g-wall": ["cn/shaanxi/xian"],
        "g-winter": ["cn/shaanxi/xian"], "g-work": ["cn/shaanxi/xian"],
        "g-wechat-book": ["cn/shaanxi/xian"], "g-banquet": ["cn/shaanxi/xian"],
        "g-taxi": ["cn/shaanxi/xian"], "g-medical": ["cn/shaanxi/xian"],
        "g-t5-terminal": ["cn/shaanxi/xian"], "g-cash-atm": ["cn/shaanxi/xian"],
        "g-hotel-checkin": ["cn/shaanxi/xian"], "g-hanfu": ["cn/shaanxi/xian"],
        "g-air-quality": ["cn/shaanxi/xian"],
        "g-changan-lantern": ["cn/shaanxi/xian"],
        # 시안 — 구·현 단위(린퉁구 병마용·화청궁 / 화인시 화산)
        "g-bmy": ["cn/shaanxi/xian/lintong"], "g-changhen": ["cn/shaanxi/xian/lintong"],
        "g-hotspring": ["cn/shaanxi/xian/lintong"], "g-scam": ["cn/shaanxi/xian/lintong"],
        "g-bmy-tips": ["cn/shaanxi/xian/lintong"],
        "g-huashan": ["cn/shaanxi/xian/huayin"],
        # 상하이 — 직할시(상하이시)
        "sh-g-bund": ["cn/municipality/sh"], "sh-g-disney": ["cn/municipality/sh"],
        "sh-g-french": ["cn/municipality/sh"], "sh-g-hidden": ["cn/municipality/sh"],
        "sh-g-metro": ["cn/municipality/sh"], "sh-g-museum": ["cn/municipality/sh"],
        "sh-g-pvg": ["cn/municipality/sh"], "sh-g-rail": ["cn/municipality/sh"],
        "sh-g-stay": ["cn/municipality/sh"], "sh-g-taxi": ["cn/municipality/sh"],
        "sh-g-work": ["cn/municipality/sh"],
        # 칭다오 — 칭다오시(산둥성)
        "g-qd-2n3d": ["cn/shandong/qd"], "g-qd-airport": ["cn/shandong/qd"],
        "g-qd-badaguan": ["cn/shandong/qd"], "g-qd-beer": ["cn/shandong/qd"],
        "g-qd-business": ["cn/shandong/qd"], "g-qd-hotel": ["cn/shandong/qd"],
        "g-qd-huangdao": ["cn/shandong/qd"], "g-qd-laoshan": ["cn/shandong/qd"],
        "g-qd-metro": ["cn/shandong/qd"], "g-qd-nightmarket": ["cn/shandong/qd"],
        "g-qd-oldtown": ["cn/shandong/qd"], "g-qd-seafood": ["cn/shandong/qd"],
        "g-qd-snacks": ["cn/shandong/qd"], "g-qd-stations": ["cn/shandong/qd"],
        "g-qd-winter": ["cn/shandong/qd"],
        # 옌타이 — 옌타이시(산둥성)
        "g-yt-2n3d": ["cn/shandong/yt"], "g-yt-airport": ["cn/shandong/yt"],
        "g-yt-business": ["cn/shandong/yt"], "g-yt-changdao": ["cn/shandong/yt"],
        "g-yt-city": ["cn/shandong/yt"], "g-yt-golf-onsen": ["cn/shandong/yt"],
        "g-yt-hotel": ["cn/shandong/yt"], "g-yt-nightmarket": ["cn/shandong/yt"],
        "g-yt-penglai": ["cn/shandong/yt"], "g-yt-penglai-go": ["cn/shandong/yt"],
        "g-yt-seafood": ["cn/shandong/yt"], "g-yt-wine": ["cn/shandong/yt"],
        "g-yt-winter": ["cn/shandong/yt"], "g-yt-yangmadao": ["cn/shandong/yt"],
        "g-yt-zhifu": ["cn/shandong/yt"],
    },
    "jp": {
        # 가고시마현 전체에 걸리는 주제
        "g-budget": ["jp/kagoshima"], "g-car": ["jp/kagoshima"], "g-onsen": ["jp/kagoshima"],
        "g-pay": ["jp/kagoshima"], "g-volcano": ["jp/kagoshima"], "g-winter": ["jp/kagoshima"],
        "g-stay-areas": ["jp/kagoshima"],
        # 가고시마시
        "g-airport": ["jp/kagoshima/46201"], "g-food": ["jp/kagoshima/46201"],
        "g-sakura": ["jp/kagoshima/46201"], "g-shiden": ["jp/kagoshima/46201"],
        "g-shopping": ["jp/kagoshima/46201"],
        # 이부스키시 · 야쿠시마정
        "g-ibusuki": ["jp/kagoshima/46210"], "g-yakushima": ["jp/kagoshima/46505"],
    },
}
# 표에 아직 없는 새 가이드(아침 작업이 하루에 한 편씩 추가)는 기존 도시 귀속으로 거둔다.
GUIDE_CITY_NODE = {"xian": "cn/shaanxi/xian", "sh": "cn/municipality/sh",
                   "qd": "cn/shandong/qd", "yt": "cn/shandong/yt", "kg": "jp/kagoshima"}


def guide_scope(guides, cities, lang="ko", country="cn"):
    """Tag each guide as common (country-wide) or region (a place in the admin tree).
    Every guide page the site publishes keeps its card in both languages."""
    common = GUIDE_COMMON.get(country, set())
    nodes = GUIDE_REGION_NODE.get(country, {})
    for g in guides:
        gid = g["id"]
        g["alts"] = []
        if gid in common:
            g["scope"] = "common"
            g["regionKeys"] = []
        else:
            keys = nodes.get(gid) or [GUIDE_CITY_NODE.get(g.get("city"), "")]
            keys = [k for k in keys if k]
            if not keys:
                raise SystemExit(f"guide has no region node: {country} {gid}")
            g["scope"] = "region"
            g["regionKeys"] = keys
    return guides

# ---------------------------------------------------------------- city-to-city travel
# Verified 2026-12-10 against Ctrip/Qunar timetables and gaotie.net fares (2026-12-11 departures).
# Hours are fastest-typical ranges; fares are second class one way. Flights: airport codes,
# typical block time, and a reference fare band — confirm on Trip.com for the travel date.
LINKS = [
    {"a": "xian", "b": "sh",
     "rail": {"ko": {"dep": "시안북역", "arr": "상하이홍차오역", "h": [5.8, 8.5], "fare": [750, 890], "n": "하루 35편 · G96 5시간50분이 최단"},
              "en": {"dep": "Xi'an North", "arr": "Shanghai Hongqiao", "h": [5.8, 8.5], "fare": [750, 890], "n": "35 a day · G96 is fastest at 5h50m"}},
     "air": {"ko": {"dep": "XIY 시안셴양", "arr": "SHA 홍차오 · PVG 푸동", "h": [2.0, 2.3], "fare": [450, 1300], "n": "직항 약 2시간 · 공항 이동 왕복 4시간을 더 잡으세요"},
             "en": {"dep": "XIY Xianyang", "arr": "SHA Hongqiao · PVG Pudong", "h": [2.0, 2.3], "fare": [450, 1300], "n": "about 2h in the air; add 4h for the two airport transfers"}},
     "url": {"rail": "xian-to-shanghai-hongqiao", "air": "xian-to-shanghai", "code": "xiy-sha"}},
    {"a": "xian", "b": "qd",
     "rail": {"ko": {"dep": "시안북역", "arr": "칭다오역·칭다오북역", "h": [5.5, 8.2], "fare": [630, 760], "n": "하루 20편 · 최단 5시간28분(칭다오서)"},
              "en": {"dep": "Xi'an North", "arr": "Qingdao / Qingdao North", "h": [5.5, 8.2], "fare": [630, 760], "n": "20 a day · fastest 5h28m to Qingdao West"}},
     "air": {"ko": {"dep": "XIY 시안셴양", "arr": "TAO 칭다오자오둥", "h": [2.0, 2.2], "fare": [450, 1200], "n": "직항 약 2시간 · 자오둥공항은 8호선으로 시내 50분"},
             "en": {"dep": "XIY Xianyang", "arr": "TAO Jiaodong", "h": [2.0, 2.2], "fare": [450, 1200], "n": "about 2h; Jiaodong airport is 50 min from town on Line 8"}},
     "url": {"rail": "xian-to-qingdao", "air": "xian-to-qingdao", "code": "xiy-tao"}},
    {"a": "xian", "b": "yt",
     "rail": {"ko": {"dep": "시안북역", "arr": "옌타이역", "h": [8.4, 10.7], "fare": [550, 750], "n": "하루 6편뿐 · 최단 8시간24분"},
              "en": {"dep": "Xi'an North", "arr": "Yantai", "h": [8.4, 10.7], "fare": [550, 750], "n": "only 6 a day · fastest 8h24m"}},
     "air": {"ko": {"dep": "XIY 시안셴양", "arr": "YNT 옌타이펑라이", "h": [2.1, 2.4], "fare": [500, 1300], "n": "직항 약 2시간 20분 · 기차보다 반나절을 아낍니다"},
             "en": {"dep": "XIY Xianyang", "arr": "YNT Penglai", "h": [2.1, 2.4], "fare": [500, 1300], "n": "about 2h20m — saves half a day over the train"}},
     "url": {"rail": "xian-to-yantai", "air": "xian-to-yantai", "code": "xiy-ynt"}},
    {"a": "sh", "b": "qd",
     "rail": {"ko": {"dep": "상하이홍차오역", "arr": "칭다오북역·칭다오서역", "h": [4.3, 6.5], "fare": [280, 590], "n": "하루 28편 · 최단 4시간16분(칭다오서)"},
              "en": {"dep": "Shanghai Hongqiao", "arr": "Qingdao North / West", "h": [4.3, 6.5], "fare": [280, 590], "n": "28 a day · fastest 4h16m to Qingdao West"}},
     "air": {"ko": {"dep": "SHA 홍차오 · PVG 푸동", "arr": "TAO 칭다오자오둥", "h": [1.6, 1.9], "fare": [400, 1100], "n": "직항 약 1시간 40분 · 기차와 비슷한 문에서 문까지"},
             "en": {"dep": "SHA Hongqiao · PVG Pudong", "arr": "TAO Jiaodong", "h": [1.6, 1.9], "fare": [400, 1100], "n": "about 1h40m — door to door it ties with the train"}},
     "url": {"rail": "shanghai-hongqiao-to-qingdao", "air": "shanghai-to-qingdao", "code": "sha-tao"}},
    {"a": "sh", "b": "yt",
     "rail": {"ko": {"dep": "상하이홍차오역", "arr": "옌타이역", "h": [6.5, 7.5], "fare": [360, 430], "n": "하루 4편 · 최단 6시간32분"},
              "en": {"dep": "Shanghai Hongqiao", "arr": "Yantai", "h": [6.5, 7.5], "fare": [360, 430], "n": "4 a day · fastest 6h32m"}},
     "air": {"ko": {"dep": "SHA 홍차오 · PVG 푸동", "arr": "YNT 옌타이펑라이", "h": [1.7, 2.0], "fare": [450, 1200], "n": "직항 약 1시간 50분"},
             "en": {"dep": "SHA Hongqiao · PVG Pudong", "arr": "YNT Penglai", "h": [1.7, 2.0], "fare": [450, 1200], "n": "about 1h50m"}},
     "url": {"rail": "shanghai-hongqiao-to-yantai", "air": "shanghai-to-yantai", "code": "sha-ynt"}},
    {"a": "qd", "b": "yt",
     "rail": {"ko": {"dep": "칭다오북역", "arr": "옌타이역·즈푸역", "h": [1.0, 1.9], "fare": [62, 130], "n": "하루 38편 · 최단 1시간1분 · 기차가 압도적으로 편합니다"},
              "en": {"dep": "Qingdao North", "arr": "Yantai / Zhifu", "h": [1.0, 1.9], "fare": [62, 130], "n": "38 a day · fastest 1h01m — the train wins outright"}},
     "air": None, "url": {"rail": "qingdao-to-yantai", "air": "", "code": ""}},
]

def link_rows(lang, cities):
    rows = []
    for L in LINKS:
        rail = L["rail"][lang] if L.get("rail") else None
        air = (L["air"][lang] if L.get("air") else None)
        rows.append({
            "a": L["a"], "b": L["b"],
            "rail": rail,
            "air": air,
            "url": {
                "rail": ("https://www.trip.com/trains/china/route/%s/" % L["url"]["rail"]) if L["url"]["rail"] else "",
                "air": ("https://www.trip.com/flights/%s/tickets-%s/" % (L["url"]["air"], L["url"]["code"])) if L["url"].get("air") else "",
            },
        })
    return rows


# ---------------------------------------------------------------- departure origin
# The draft is built for a Korean departure (Incheon / Gimpo). The key is here so another
# origin can be added later without touching the engine.
ORIGIN = {
    "key": "ko", "ko": "한국 출발 (인천 ICN · 김포 GMP)", "en": "Departing Korea (ICN Incheon · GMP Gimpo)",
    "airportCodes": ["ICN", "GMP"],
}
ENTRY = {
    # city -> nonstop flight from ICN, reference block time, and the Trip.com search pair
    "xian": {"ko": {"arr": "XIY 시안셴양", "h": 2.5, "n": "직항 약 2시간 30분 · 하루 여러 편"},
             "en": {"arr": "XIY Xianyang", "h": 2.5, "n": "nonstop about 2h30m, several a day"},
             "url": "seoul-to-xian", "code": "icn-xiy"},
    "sh": {"ko": {"arr": "PVG 푸동 · SHA 홍차오", "h": 2.1, "n": "직항 약 2시간 · 김포–홍차오도 있습니다"},
           "en": {"arr": "PVG Pudong · SHA Hongqiao", "h": 2.1, "n": "nonstop about 2h; Gimpo–Hongqiao also flies"},
           "url": "seoul-to-shanghai", "code": "icn-pvg"},
    "qd": {"ko": {"arr": "TAO 칭다오자오둥", "h": 1.5, "n": "직항 약 1시간 30분"},
           "en": {"arr": "TAO Jiaodong", "h": 1.5, "n": "nonstop about 1h30m"},
           "url": "seoul-to-qingdao", "code": "icn-tao"},
    "yt": {"ko": {"arr": "YNT 옌타이펑라이", "h": 1.4, "n": "직항 약 1시간 25분"},
           "en": {"arr": "YNT Penglai", "h": 1.4, "n": "nonstop about 1h25m"},
           "url": "seoul-to-yantai", "code": "icn-ynt"},
    "bj": {"ko": {"arr": "PEK 베이징서우두 · PKX 다싱", "h": 2.0, "n": "직항 약 2시간 · 김포–서우두 직항도 있습니다"},
           "en": {"arr": "PEK Capital · PKX Daxing", "h": 2.0, "n": "nonstop about 2h; Gimpo–Capital also flies"},
           "url": "seoul-to-beijing", "code": "icn-pek"},
    "cd": {"ko": {"arr": "CTU 청두솽류 · TFU 톈푸", "h": 3.2, "n": "직항 약 3시간 15분 · 공항철도 10·18호선"},
           "en": {"arr": "CTU Shuangliu · TFU Tianfu", "h": 3.2, "n": "nonstop about 3h15m; airport metro Lines 10 and 18"},
           "url": "seoul-to-chengdu", "code": "icn-ctu"},
    "cq": {"ko": {"arr": "CKG 충칭 장베이", "h": 3.9, "n": "직항 약 3시간 55분 · 공항 지하철 10호선으로 重庆北站 30분"},
           "en": {"arr": "CKG Chongqing Jiangbei", "h": 3.9, "n": "nonstop about 3h55m; airport metro Line 10 to Chongqing North in 30 min"},
           "url": "seoul-to-chongqing", "code": "icn-ckg"},
    "hz": {"ko": {"arr": "HGH 항저우 샤오산", "h": 2.4, "n": "직항 약 2시간 20분 · 공항 지하철 19호선(机场快线)으로 杭州东站 29분"},
           "en": {"arr": "HGH Hangzhou Xiaoshan", "h": 2.4, "n": "nonstop about 2h20m; airport metro Line 19 express to Hangzhou East in 29 min"},
           "url": "seoul-to-hangzhou", "code": "icn-hgh"},
    # 산시성 시안 외 8개 도시 (2026-12-30) — 시안셴양(XIY) 경유 또는 지역 공항
    "baoji": {"ko": {"arr": "XIY 시안셴양 경유", "h": 5.5, "n": "직항 없음 · 시안셴양 공항에서 西宝高铁로 宝鸡南 약 1시간 10분"},
              "en": {"arr": "via XIY Xianyang", "h": 5.5, "n": "no nonstop; from Xianyang Airport take the Xi'an–Baoji HSR to Baoji South in about 1 h 10 min"},
              "url": "seoul-to-xian", "code": "icn-xiy"},
    "weinan": {"ko": {"arr": "XIY 시안셴양 경유", "h": 5.0, "n": "직항 없음 · 西安北→渭南北 高铁 약 30~40분"},
               "en": {"arr": "via XIY Xianyang", "h": 5.0, "n": "no nonstop; Xi'an North to Weinan North by HSR in 30–40 min"},
               "url": "seoul-to-xian", "code": "icn-xiy"},
    "yanan": {"ko": {"arr": "ENY 옌안 난니완 경유", "h": 5.6, "n": "직항 미확인 · 시안·베이징 환승 또는 西安北→延安 高铁 약 2시간"},
              "en": {"arr": "via ENY Yan'an Nanniwan", "h": 5.6, "n": "no confirmed nonstop; connect via Xi'an or Beijing, or take the HSR Xi'an North–Yan'an in about 2 h"},
              "url": "seoul-to-xian", "code": "icn-xiy"},
    "hanzhong": {"ko": {"arr": "HZG 한중청구 경유", "h": 5.5, "n": "직항 미확인 · 시안·베이징 환승 또는 西安北→汉中 高铁 약 1시간 20분"},
                 "en": {"arr": "via HZG Hanzhong Chenggu", "h": 5.5, "n": "no confirmed nonstop; connect via Xi'an or Beijing, or take the HSR Xi'an North–Hanzhong in about 1 h 20 min"},
                 "url": "seoul-to-xian", "code": "icn-xiy"},
    "yulin": {"ko": {"arr": "UYN 위린위양 경유", "h": 6.2, "n": "직항 미확인 · 시안·베이징 환승 또는 西安北→榆林 动车 약 3시간"},
              "en": {"arr": "via UYN Yulin Yuyang", "h": 6.2, "n": "no confirmed nonstop; connect via Xi'an or Beijing, or the train Xi'an North–Yulin in about 3 h"},
              "url": "seoul-to-xian", "code": "icn-xiy"},
    "xianyang": {"ko": {"arr": "XIY 시안셴양", "h": 2.6, "n": "직항 약 2시간 30분 · 공항이 셴양시 안에 있습니다"},
                 "en": {"arr": "XIY Xianyang", "h": 2.6, "n": "nonstop about 2 h 30 min; the airport sits inside Xianyang"},
                 "url": "seoul-to-xian", "code": "icn-xiy"},
    "tongchuan": {"ko": {"arr": "XIY 시안셴양 경유", "h": 5.2, "n": "직항 없음 · 西安北→铜川 高铁 약 45분"},
                  "en": {"arr": "via XIY Xianyang", "h": 5.2, "n": "no nonstop; Xi'an North to Tongchuan by HSR in about 45 min"},
                  "url": "seoul-to-xian", "code": "icn-xiy"},
    "shangluo": {"ko": {"arr": "XIY 시안셴양 경유", "h": 5.8, "n": "직항 없음 · 시안에서 商洛·柞水까지 고속버스·차로 약 1시간 30분"},
                 "en": {"arr": "via XIY Xianyang", "h": 5.8, "n": "no nonstop; from Xi'an to Shangluo and Zhashui by express bus or car in about 1 h 30 min"},
                 "url": "seoul-to-xian", "code": "icn-xiy"},
    "kg": {"ko": {"arr": "KOJ 가고시마", "h": 1.4, "n": "직항 약 1시간 20분"},
           "en": {"arr": "KOJ Kagoshima", "h": 1.4, "n": "nonstop about 1h20m"},
           "url": "seoul-to-kagoshima", "code": "icn-koj"},
}

def entry_rows(lang, cities):
    out = {}
    for c in cities:
        e = ENTRY.get(c["key"])
        if not e:
            continue
        out[c["key"]] = {"arr": e[lang]["arr"], "h": e[lang]["h"], "n": e[lang]["n"],
                         "url": "https://www.trip.com/flights/%s/tickets-%s/" % (e["url"], e["code"])}
    return out


# ---------------------------------------------------------------- airports and routes
# The draft planner splits the trip into an outbound leg (home airport -> destination airport)
# and a return leg (destination airport -> home airport), so the page needs every destination
# airport per city and the flight that serves each home-airport pair. Durations are references.
HOME_NAMES = {"ko": {"ICN": "인천", "GMP": "김포"},
              "en": {"ICN": "Incheon", "GMP": "Gimpo"}}
DEST = {
    "cn": {
        "xian": {
            "slug": "xian",
            "airports": [{"code": "XIY", "local": "西安咸阳", "ko": "시안셴양", "en": "Xianyang", "lat": 34.4469, "lon": 108.7511}],
            "routes": {
                "ICN": {"XIY": {"h": 2.5, "direct": True,
                                 "ko": "직항 약 2시간 30분 · 하루 여러 편",
                                 "en": "nonstop about 2h30m, several a day"}},
                "GMP": {"XIY": {"h": 4.5, "direct": False,
                                 "ko": "김포 직항 없음 · 다른 공항에서 갈아타 4시간 30분 안팎",
                                 "en": "no nonstop from Gimpo — one change, about 4h30m"}},
            },
        },
        "sh": {
            "slug": "shanghai",
            "airports": [{"code": "PVG", "local": "浦东", "ko": "푸동", "en": "Pudong", "lat": 31.1433, "lon": 121.8053},
                         {"code": "SHA", "local": "虹桥", "ko": "홍차오", "en": "Hongqiao", "lat": 31.1981, "lon": 121.3364}],
            "routes": {
                "ICN": {"PVG": {"h": 2.1, "direct": True,
                                 "ko": "직항 약 2시간 · 푸동은 자기부상열차·2호선으로 시내 45분",
                                 "en": "nonstop about 2h; Pudong is 45 min from town by maglev and Line 2"},
                        "SHA": {"h": 2.0, "direct": True,
                                "ko": "직항 약 2시간 · 홍차오는 시내까지 20분으로 가장 가깝습니다",
                                "en": "nonstop about 2h; Hongqiao is the closest to the centre, 20 min"}},
                "GMP": {"PVG": {"h": 5.0, "direct": False,
                                 "ko": "김포 직항 없음 · 제주·베이징 등에서 갈아타 5시간 안팎",
                                 "en": "no nonstop from Gimpo — via Jeju, Beijing and others, about 5h"},
                        "SHA": {"h": 1.9, "direct": True,
                                "ko": "김포–홍차오 직항 약 1시간 55분 · 시내 접근이 가장 좋습니다",
                                "en": "Gimpo–Hongqiao nonstop about 1h55m, the easiest into town"}},
            },
        },
        "qd": {
            "slug": "qingdao",
            "airports": [{"code": "TAO", "local": "胶东", "ko": "칭다오자오둥", "en": "Jiaodong", "lat": 36.3611, "lon": 120.0883}],
            "routes": {
                "ICN": {"TAO": {"h": 1.5, "direct": True,
                                 "ko": "직항 약 1시간 30분", "en": "nonstop about 1h30m"}},
                "GMP": {"TAO": {"h": 4.5, "direct": False,
                                 "ko": "김포 직항 없음 · 다른 공항에서 갈아타 4시간 30분 안팎",
                                 "en": "no nonstop from Gimpo — one change, about 4h30m"}},
            },
        },
        "yt": {
            "slug": "yantai",
            "airports": [{"code": "YNT", "local": "蓬莱", "ko": "옌타이펑라이", "en": "Penglai", "lat": 37.6572, "lon": 120.9786}],
            "routes": {
                "ICN": {"YNT": {"h": 1.4, "direct": True,
                                 "ko": "직항 약 1시간 25분", "en": "nonstop about 1h25m"}},
                "GMP": {"YNT": {"h": 4.5, "direct": False,
                                 "ko": "김포 직항 없음 · 다른 공항에서 갈아타 4시간 30분 안팎",
                                 "en": "no nonstop from Gimpo — one change, about 4h30m"}},
            },
        },
        "bj": {
            "slug": "beijing",
            "airports": [{"code": "PEK", "local": "首都", "ko": "서우두(수도)", "en": "Capital", "lat": 40.0799, "lon": 116.6031},
                         {"code": "PKX", "local": "大兴", "ko": "다싱", "en": "Daxing", "lat": 39.5098, "lon": 116.4105}],
            "routes": {
                "ICN": {"PEK": {"h": 2.0, "direct": True,
                                 "ko": "직항 약 2시간 · 서우두는 공항철도로 시내 30분", "en": "nonstop about 2h; Capital is 30 min from town by Airport Express"},
                        "PKX": {"h": 2.1, "direct": True,
                                "ko": "직항 약 2시간 · 다싱은 다싱공항선으로 시내 20분", "en": "nonstop about 2h; Daxing is 20 min from town by Airport Line"}},
                "GMP": {"PEK": {"h": 2.1, "direct": True,
                                "ko": "김포–서우두 직항 약 2시간", "en": "Gimpo–Capital nonstop about 2h"},
                        "PKX": {"h": 4.5, "direct": False,
                                "ko": "김포 직항 없음 · 다른 공항에서 갈아타 4시간 30분 안팎",
                                "en": "no nonstop from Gimpo — one change, about 4h30m"}},
            },
        },
        "cd": {
            "slug": "chengdu",
            "airports": [{"code": "CTU", "local": "双流", "ko": "솽류", "en": "Shuangliu", "lat": 30.5785, "lon": 103.9471},
                         {"code": "TFU", "local": "天府", "ko": "톈푸", "en": "Tianfu", "lat": 30.3125, "lon": 104.4413}],
            "routes": {
                "ICN": {"CTU": {"h": 3.2, "direct": True,
                                 "ko": "직항 약 3시간 15분 · 솽류는 지하철 10호선으로 시내 25분", "en": "nonstop about 3h15m; Shuangliu is 25 min from town on Line 10"},
                        "TFU": {"h": 3.3, "direct": True,
                                "ko": "직항 약 3시간 20분 · 톈푸는 지하철 18호선으로 시내 50분", "en": "nonstop about 3h20m; Tianfu is 50 min from town on Line 18"}},
                "GMP": {"CTU": {"h": 3.4, "direct": True,
                                "ko": "김포–솽류 직항 약 3시간 25분", "en": "Gimpo–Shuangliu nonstop about 3h25m"},
                        "TFU": {"h": 5.5, "direct": False,
                                "ko": "김포 직항 없음 · 다른 공항에서 갈아타 5시간 30분 안팎",
                                "en": "no nonstop from Gimpo — one change, about 5h30m"}},
            },
        },
        "cq": {
            "slug": "chongqing",
            "airports": [{"code": "CKG", "local": "江北", "ko": "장베이", "en": "Jiangbei", "lat": 29.7192, "lon": 106.6417}],
            "routes": {
                "ICN": {"CKG": {"h": 3.9, "direct": True,
                                 "ko": "직항 약 3시간 55분 · 공항 지하철 10호선으로 重庆北站 30분", "en": "nonstop about 3h55m; airport metro Line 10 to Chongqing North in 30 min"}},
                "GMP": {"CKG": {"h": 5.5, "direct": False,
                                "ko": "김포 직항 없음 · 다른 공항에서 갈아타 5시간 30분 안팎",
                                "en": "no nonstop from Gimpo — one change, about 5h30m"}},
            },
        },
        "hz": {
            "slug": "hangzhou",
            "airports": [{"code": "HGH", "local": "萧山", "ko": "샤오산", "en": "Xiaoshan", "lat": 30.2295, "lon": 120.4344}],
            "routes": {
                "ICN": {"HGH": {"h": 2.4, "direct": True,
                                 "ko": "직항 약 2시간 20분 · 공항 지하철 19호선(机场快线)으로 杭州东站 29분", "en": "nonstop about 2h20m; airport metro Line 19 express to Hangzhou East in 29 min"}},
                "GMP": {"HGH": {"h": 5.5, "direct": False,
                                "ko": "김포 직항 없음 · 다른 공항에서 갈아타 5시간 30분 안팎",
                                "en": "no nonstop from Gimpo — one change, about 5h30m"}},
            },
        },        # 산시성 시안 외 8개 도시 (2026-12-30) — XIY 관문 5곳 + 지역 공항 3곳
        "baoji": {"slug": "baoji",
            "airports": [{"code": "XIY", "local": "西安咸阳", "ko": "시안셴양", "en": "Xianyang", "lat": 34.4469, "lon": 108.7511}],
            "routes": {
                "ICN": {"XIY": {"h": 2.5, "direct": True, "ko": "직항 약 2시간 30분 · 공항에서 西宝高铁로 宝鸡南 약 1시간 10분", "en": "nonstop about 2h30m; then the Xi'an–Baoji HSR to Baoji South in about 1 h 10 min"}},
                "GMP": {"XIY": {"h": 4.5, "direct": False, "ko": "김포 직항 없음 · 다른 공항에서 갈아타 4시간 30분 안팎", "en": "no nonstop from Gimpo — one change, about 4h30m"}}}},
        "weinan": {"slug": "weinan",
            "airports": [{"code": "XIY", "local": "西安咸阳", "ko": "시안셴양", "en": "Xianyang", "lat": 34.4469, "lon": 108.7511}],
            "routes": {
                "ICN": {"XIY": {"h": 2.5, "direct": True, "ko": "직항 약 2시간 30분 · 西安北→渭南北 高铁 약 30~40분", "en": "nonstop about 2h30m; Xi'an North to Weinan North by HSR in 30–40 min"}},
                "GMP": {"XIY": {"h": 4.5, "direct": False, "ko": "김포 직항 없음 · 다른 공항에서 갈아타 4시간 30분 안팎", "en": "no nonstop from Gimpo — one change, about 4h30m"}}}},
        "yanan": {"slug": "yanan",
            "airports": [{"code": "ENY", "local": "南泥湾", "ko": "난니완", "en": "Nanniwan", "lat": 36.4813, "lon": 109.4639}],
            "routes": {
                "ICN": {"ENY": {"h": 6.0, "direct": False, "ko": "직항 미확인 · 시안·베이징 환승 약 6시간 · 또는 西安北→延安 高铁 약 2시간", "en": "no confirmed nonstop — connect via Xi'an or Beijing, about 6 h; or HSR Xi'an North–Yan'an in about 2 h"}},
                "GMP": {"ENY": {"h": 7.0, "direct": False, "ko": "김포 직항 없음 · 환승 7시간 안팎", "en": "no nonstop from Gimpo — one change, about 7 h"}}}},
        "hanzhong": {"slug": "hanzhong",
            "airports": [{"code": "HZG", "local": "城固", "ko": "청구", "en": "Chenggu", "lat": 33.1318, "lon": 107.1972}],
            "routes": {
                "ICN": {"HZG": {"h": 6.0, "direct": False, "ko": "직항 미확인 · 시안·베이징 환승 약 6시간 · 또는 西安北→汉中 高铁 약 1시간 20분", "en": "no confirmed nonstop — connect via Xi'an or Beijing, about 6 h; or HSR Xi'an North–Hanzhong in about 1 h 20 min"}},
                "GMP": {"HZG": {"h": 7.0, "direct": False, "ko": "김포 직항 없음 · 환승 7시간 안팎", "en": "no nonstop from Gimpo — one change, about 7 h"}}}},
        "yulin": {"slug": "yulin",
            "airports": [{"code": "UYN", "local": "榆阳", "ko": "위양", "en": "Yuyang", "lat": 38.3598, "lon": 109.5958}],
            "routes": {
                "ICN": {"UYN": {"h": 6.5, "direct": False, "ko": "직항 미확인 · 시안·베이징 환승 약 6시간 30분 · 또는 西安北→榆林 动车 약 3시간", "en": "no confirmed nonstop — connect via Xi'an or Beijing, about 6 h 30 min; or train Xi'an North–Yulin in about 3 h"}},
                "GMP": {"UYN": {"h": 7.5, "direct": False, "ko": "김포 직항 없음 · 환승 7시간 30분 안팎", "en": "no nonstop from Gimpo — one change, about 7 h 30 min"}}}},
        "xianyang": {"slug": "xianyang",
            "airports": [{"code": "XIY", "local": "西安咸阳", "ko": "시안셴양", "en": "Xianyang", "lat": 34.4469, "lon": 108.7511}],
            "routes": {
                "ICN": {"XIY": {"h": 2.5, "direct": True, "ko": "직항 약 2시간 30분 · 공항이 셴양시 안에 있습니다", "en": "nonstop about 2h30m; the airport is inside Xianyang"}},
                "GMP": {"XIY": {"h": 4.5, "direct": False, "ko": "김포 직항 없음 · 다른 공항에서 갈아타 4시간 30분 안팎", "en": "no nonstop from Gimpo — one change, about 4h30m"}}}},
        "tongchuan": {"slug": "tongchuan",
            "airports": [{"code": "XIY", "local": "西安咸阳", "ko": "시안셴양", "en": "Xianyang", "lat": 34.4469, "lon": 108.7511}],
            "routes": {
                "ICN": {"XIY": {"h": 2.5, "direct": True, "ko": "직항 약 2시간 30분 · 西安北→铜川 高铁 약 45분", "en": "nonstop about 2h30m; Xi'an North to Tongchuan by HSR in about 45 min"}},
                "GMP": {"XIY": {"h": 4.5, "direct": False, "ko": "김포 직항 없음 · 다른 공항에서 갈아타 4시간 30분 안팎", "en": "no nonstop from Gimpo — one change, about 4h30m"}}}},
        "shangluo": {"slug": "shangluo",
            "airports": [{"code": "XIY", "local": "西安咸阳", "ko": "시안셴양", "en": "Xianyang", "lat": 34.4469, "lon": 108.7511}],
            "routes": {
                "ICN": {"XIY": {"h": 2.5, "direct": True, "ko": "직항 약 2시간 30분 · 시안에서 商洛·柞水까지 버스·차로 약 1시간 30분", "en": "nonstop about 2h30m; then bus or car from Xi'an to Shangluo / Zhashui in about 1 h 30 min"}},
                "GMP": {"XIY": {"h": 4.5, "direct": False, "ko": "김포 직항 없음 · 다른 공항에서 갈아타 4시간 30분 안팎", "en": "no nonstop from Gimpo — one change, about 4h30m"}}}},
    },
    "jp": {
        "kg": {
            "slug": "kagoshima",
            "airports": [{"code": "KOJ", "local": "鹿児島", "ko": "가고시마", "en": "Kagoshima", "lat": 31.8033, "lon": 130.7189}],
            "routes": {
                "ICN": {"KOJ": {"h": 1.4, "direct": True,
                                 "ko": "직항 약 1시간 20분 · 하루 여러 편",
                                 "en": "nonstop about 1h20m, several a day"}},
                "GMP": {"KOJ": {"h": 4.5, "direct": False,
                                 "ko": "김포 직항 없음 · 다른 공항에서 갈아타 4시간 30분 안팎",
                                 "en": "no nonstop from Gimpo — one change, about 4h30m"}},
            },
        },
    },
}


def dest_rows(lang, country, cities):
    out = {}
    for c in cities:
        d = DEST[country].get(c["key"])
        if not d:
            continue
        out[c["key"]] = {
            "slug": d["slug"],
            "airports": [{"code": a["code"], "label": a[lang], "local": a["local"],
                              "lat": a["lat"], "lon": a["lon"]} for a in d["airports"]],
            "routes": {home: {code: {"h": r["h"], "direct": r["direct"], "n": r[lang]}
                              for code, r in by_arr.items()}
                       for home, by_arr in d["routes"].items()},
        }
    return out

def words_min(text):
    n = len(re.findall(r"[가-힣A-Za-z0-9]+", text or ""))
    return max(1, round(n / 260))


def load_guide_expand(lang, country):
    """가이드 보강 데이터(대표 이미지·문단·FAQ) — 개별 페이지와 같은 원본."""
    folder = os.path.join(SRC, "guide_expand", f"{lang}-{country}")
    out = {}
    if os.path.isdir(folder):
        for name in sorted(os.listdir(folder)):
            if not name.endswith(".json"):
                continue
            with open(os.path.join(folder, name), encoding="utf-8") as fh:
                for gid, entry in json.load(fh).items():
                    merged = out.setdefault(gid, {})
                    for key, value in entry.items():
                        if key in ("more", "more2", "facts", "facts_extra", "check", "check_extra",
                                   "tips", "tips_extra", "faq", "faq_extra") and isinstance(value, list):
                            merged[key] = (merged.get(key) or []) + value
                        else:
                            merged[key] = value
    return out


IMAGES_MANIFEST = os.path.join(SRC, "guide_expand", "images.json")


def build_guides(raw, lang, country, cities):
    """guide entries with city attribution and category label."""
    expand = load_guide_expand(lang, country)
    try:
        with open(IMAGES_MANIFEST, encoding="utf-8") as fh:
            images = json.load(fh)
    except (OSError, ValueError):
        images = {}

    items = raw.get(f"{lang}-{country}", [])
    en_items = {g["id"]: g for g in raw.get(f"en-{country}", [])}
    ko_items = {g["id"]: g for g in raw.get(f"ko-{country}", [])}
    city_names_en = {c["en"].split()[0].lower(): c["key"] for c in cities}
    out = []
    for g in items:
        gid = g["id"]
        city = None
        tag_en = (en_items.get(gid) or {}).get("tag", "")
        for k, key in city_names_en.items():
            if tag_en.lower().startswith(k):
                city = key
        if not city:
            if gid.startswith("sh-"):
                city = "sh"
            elif gid.startswith("g-qd") or gid.startswith("qd-"):
                city = "qd"
            elif gid.startswith("g-yt") or gid.startswith("yt-"):
                city = "yt"
            else:
                city = cities[0]["key"]
        tag = g.get("tag", "")
        raw_cat = ""
        if "·" in tag:
            raw_cat = tag.split("·")[-1].strip()
        elif tag:
            raw_cat = tag.strip()
        cat_key, cat = guide_cat(gid, raw_cat, lang)
        ex = expand.get(gid) or {}
        paras = (g.get("paras") or []) + (ex.get("more") or []) + (ex.get("more2") or [])
        body = " ".join(paras)[:700]
        img_meta = images.get(ex.get("img", "")) or {}
        img = "/assets/hub/img/" + img_meta["file"] if img_meta else ""
        img_alt = img_meta.get(f"alt_{lang}", "") if img_meta else ""
        title = re.sub(r"\s+[—-]\s+(China|Japan|Kagoshima)\s*$", "", g["title"])
        summary = g["desc"] or (g.get("paras") or [""])[0][:160]
        summary = re.sub(r"\s*(중국|일본|가고시마|시안|상하이|칭다오|옌타이)?\s*실전 가이드\s*·.*$", "", summary).strip()
        summary = re.sub(r"\s*(China|Japan|Kagoshima) guide\s*·.*$", "", summary).strip()
        out.append({
            "id": gid,
            "city": city,
            "cat": cat,
            "catKey": cat_key,
            "title": title,
            "summary": summary,
            "body": body,
            "img": img,
            "imgAlt": img_alt,
            "page": "/" + g["page"].replace("index.html", ""),
            "date": (g.get("published") or "")[:7].replace("-", "."),
            "read": words_min(g["desc"] + " " + body),
        })
    return out


def city_map(city, bounds, root):
    """정적 지도 파일 — 경계 표의 이름은 예전 폴더 기준("map/x.jpg")이라 앞의 map/만 떼어
    root(assets/hub/map) 아래에 붙인다. 통합 허브는 나라별 주소가 없어 그림도 공용 폴더에 둔다."""
    return {"img": [
        {"file": "/" + root + "/" + b[0][len("map/"):] if b[0].startswith("map/") else "/" + root + "/" + b[0],
         "lon0": b[1], "lat0": b[2], "lon1": b[3], "lat1": b[4]}
        for b in bounds
    ]}


# ---------------------------------------------------------------- checklist regions (v2.15.0)
# 02 체크리스트 2층 구조 — 1층 «국가 공통»(data["checklist"], 늘 표시)과 2층 «선택 지역 맞춤»
# (data["checklistRegions"], 상단 지역 선택에 따라 표시). match 의 city/area 키는 장소 데이터의
# 중국 도시 키(city)와 가고시마 구역 키(area: city/sakura/south/north/island)에 정확히 붙는다.
# 기존 항목 ID(passport, visa, jp-ck-01 …)는 그대로 둬 이미 체크한 상태가 이어지게 한다.

def cn_checklist_regions_ko(fk):
    """중국 16개 도시 — 시안·상하이·칭다오·옌타이는 원천 체크리스트(ko_faq_ck)의 도시별 항목을 쓰고,
    나머지 도시는 도시 특징에 맞춘 항목을 새로 둔다. 산시성 내륙 8개 도시는 한 그룹으로 묶는다."""
    def reg(key, name, cities, items):
        return {"key": key, "name": name, "match": {"city": cities},
                "groups": [{"group": name + " · 지역 맞춤", "items": items}]}
    xian = [
        {"id": "ticket", "label": "병마용·장한가·섬서역사박물관 실명 예약",
         "note": "병마용·섬서역사박물관은 공식 채널(위챗·공식 누리집)에서 여권 정보로 사전 예약. 장한가는 12월 1일부터 휴연."},
        {"id": "xian-wall", "label": "성벽·화산 걷기 — 편한 신발·겉옷",
         "note": "성벽 자전거 13.7km, 화산 서봉 케이블카·계단. 12월 바람을 막을 겉옷과 미끄럼 없는 신발."},
        {"id": "xian-mask", "label": "미세먼지 마스크",
         "note": "12~1월 건조하고 먼지 많은 날이 있습니다. N95·KF94 한두 장."},
        {"id": "xian-airport", "label": "시안 공항(T5) → 시내: 지하철 14호선+2호선(종루) 또는 공항버스 ¥25",
         "note": "국제선은 T5. 도착층에서 지하철 14호선 표지판을 따라가면 됩니다."},
    ]
    out = [reg("xian", "시안", ["xian"], xian)]
    # 상하이·칭다오·옌타이 — 원천의 도시별 항목(25번 이후). 25~33번은 공통과 겹치는 항목이라 덜어 낸다.
    sh_items = ck_items(fk["sh"]["ck"][34:], "sh", 34)
    out.append(reg("sh", "상하이", ["sh"], sh_items))
    out.append(reg("bj", "베이징", ["bj"], [
        {"id": "bj-reserve", "label": "자금성·천안문·국가박물관 사전 예약",
         "note": "자금성은 7일 전부터 공식 위챗(故宫博物院)에서 여권 실명 예약, 월요일 휴관. 천안문 광장·국가박물관도 사전 예약과 여권 확인."},
        {"id": "bj-cold", "label": "방한·건조 대비",
         "note": "12월 베이징은 영하권이고 난방으로 건조합니다. 패딩·장갑·목도리, 보습제·립밤."},
    ]))
    out.append(reg("cd", "청두", ["cd"], [
        {"id": "cd-reserve", "label": "판다기지·삼성퇴·무후사 예약",
         "note": "판다번식연구기지(판다기지)는 공식 위챗에서 실명 예약 권장, 오전이 활동적입니다. 삼성퇴박물관·무후사도 예약과 여권 지참."},
        {"id": "cd-food", "label": "매운 음식 — 소화제·우산",
         "note": "훠궈 등 매운 음식이 많습니다. 소화제·지사제와 접이식 우산(흐린 날·비가 잦음)."},
    ]))
    out.append(reg("cq", "충칭", ["cq"], [
        {"id": "cq-shoes", "label": "언덕·계단 — 편한 신발",
         "note": "충칭은 산성 도시. 홍야동·산책로에 계단이 많아 미끄럼 없는 편한 신발이 필수입니다."},
        {"id": "cq-rain", "label": "우산·방풍 겉옷",
         "note": "12월 안개·비가 잦고 강바람이 붑니다."},
        {"id": "cq-night", "label": "야경·케이블카 시간 확인",
         "note": "홍야동 야경은 일몰 뒤, 양쯔강 케이블카(长江索道)는 예약·운행시간 확인. 야간에는 인파가 많습니다."},
    ]))
    out.append(reg("qd", "칭다오", ["qd"], ck_items(fk["qd"]["ck"][34:], "qd", 34)))
    out.append(reg("yt", "옌타이", ["yt"], ck_items(fk["yt"]["ck"][34:], "yt", 34)))
    out.append(reg("hz", "항저우", ["hz"], [
        {"id": "hz-reserve", "label": "서호·영은사 예약과 교통",
         "note": "영은사(링인사)는 위챗 예약 권장. 서호 유람선·전기차와 지하철 1호선 동선을 미리 정하세요."},
        {"id": "hz-rain", "label": "우비·편한 신발",
         "note": "서호 호숫가와 사찰 돌계단이 많습니다. 접이식 우산·우비와 미끄럼 없는 신발."},
    ]))
    shx = ["baoji", "weinan", "yanan", "hanzhong", "yulin", "xianyang", "tongchuan", "shangluo"]
    out.append(reg("shaanxi", "산시성 내륙 도시", shx, [
        {"id": "sx-train", "label": "장거리 열차·버스 예매",
         "note": "시안북역에서 고속철로 1~3시간. 옌안·위린·바오지·한중행 표는 12306·위챗에서 여권으로 미리 예매하세요."},
        {"id": "sx-cold", "label": "고산·내륙 일교차 — 방풍 겉옷",
         "note": "내륙·고원은 아침저녁 기온 차가 큽니다. 겹쳐 입을 겉옷과 장갑."},
        {"id": "sx-cash", "label": "현금·오프라인 지도",
         "note": "작은 상점·시골 버스는 QR결제가 안 되거나 현금만 받는 곳이 있습니다. 소액 현금과 오프라인 지도를 준비하세요."},
    ]))
    return out


JP_CK_REGION_ITEMS = {
    "city": [
        {"id": "jp-ck-06", "label": "큐슈 레일패스 종류 확인",
         "note": "가고시마는 '전 큐슈' 패스만 포함됩니다. '북부 큐슈' 패스는 사쿠라지마·이부스키 구간이 안 됩니다."},
        {"id": "jp-ck-12", "label": "라피카·CUTE·시티뷰 1일권 중 무엇을 살지 결정",
         "note": "시내+사쿠라지마를 하루에 돌면 CUTE 1일권(1,400엔)이 이득입니다."},
        {"id": "jp-ck-29", "label": "시티뷰·CUTE 1일권으로 사쿠라지마 페리 연계",
         "note": "시티뷰 1일권은 시내 순환버스·노선버스, CUTE 1일권은 사쿠라지마 페리 할인까지 붙습니다. 페리 승선 전 매표소에서 권종을 확인하세요."},
    ],
    "sakura": [
        {"id": "jp-ck-21", "label": "마스크",
         "note": "사쿠라지마 분화로 화산재가 날리는 날이 있습니다."},
        {"id": "jp-ck-24", "label": "사쿠라지마 페리 운항 시간 확인",
         "note": "4:00~23:30 운항(2025-10-01부터 24시간 운항 종료), 편도 250엔·15분."},
        {"id": "jp-ck-25", "label": "아일랜드뷰 1일권(500엔) 구매",
         "note": "桜島港 승선 전 매표소에서 사면 페리·시설 할인도 붙습니다."},
        {"id": "jp-ck-30", "label": "화산재 안약·분화 정보 확인",
         "note": "분화 활동이 있으면 화산재가 날립니다. 안약·마스크를 챙기고 방문 전날 분화 정보를 확인하세요."},
    ],
    "south": [
        {"id": "jp-ck-07", "label": "이부타마·야쿠시마 교통편 예약",
         "note": "이부타마는 전차 지정석, 승차 1개월 전 10시부터 발매. JAC는 좌석이 적습니다."},
        {"id": "jp-ck-20", "label": "모래찜질용 속옷·세면도구",
         "note": "사라쿠는浴衣를 입고 들어가며, 렌탈 이너는 별도입니다."},
        {"id": "jp-ck-31", "label": "모래찜질용 큰 수건·여벌 속옷",
         "note": "사라쿠 모래찜질은 큰 수건과 여벌 속옷을 따로 챙기면 대여비를 아낍니다."},
    ],
    "north": [
        {"id": "jp-ck-05", "label": "여행자보험 가입 — 화산·등산 특약 확인",
         "note": "야쿠시마 산행·모래찜질은 제외되는 상품이 있습니다."},
        {"id": "jp-ck-17", "label": "얇은 장갑·목도리",
         "note": "기리시마·에비노 고원 아침은 0도 가까이 내려갑니다."},
        {"id": "jp-ck-26", "label": "온천 입욕세·문신 규정 확인",
         "note": "가고시마시 150엔, 이부스키 100~150엔, 기리시마 80~150엔. 문신은 사전 확인 필요."},
        {"id": "jp-ck-28", "label": "화산 정보 확인 (사쿠라지마·신모에다케)",
         "note": "기리시마 에비노 고원 일대는 신모에다케 화구 2km 규제가 발표된 상태입니다."},
        {"id": "jp-ck-32", "label": "산악 겉옷·등산화",
         "note": "기리시마·에비노 고원은 12월 아침 0도 안팎. 방풍·방수 겉옷과 미끄럼 없는 등산화."},
    ],
    "island": [
        {"id": "jp-ck-33", "label": "고속선·페리 예약 (야쿠시마·다네가시마)",
         "note": "가고시마항·가고시마공항에서 야쿠시마·다네가시마로 가는 고속선·페리·항공편은 좌석이 적습니다. 출발 1개월 전부터 예약."},
        {"id": "jp-ck-34", "label": "야쿠시마 아라카와 셔틀 예약",
         "note": "아라카와 산책로 셔틀버스는 시즌·날씨에 따라 운행합니다. 출발 전 예약·운행 여부 확인."},
        {"id": "jp-ck-35", "label": "방수 우의·등산화·멀미약",
         "note": "야쿠시마는 비가 잦고 계단·돌길이 많습니다. 우의(우산보다 유용), 등산화, 배 멀미약."},
    ],
}


JP_CK_REGION_NAMES = {"city": "가고시마 시내", "sakura": "사쿠라지마",
                      "south": "남부(이부스키·지란)", "north": "북부(기리시마·이즈미)",
                      "island": "섬(야쿠시마·다네가시마)"}


def jp_checklist_regions_ko():
    out = []
    for k in ("city", "sakura", "south", "north", "island"):
        out.append({"key": k, "name": JP_CK_REGION_NAMES[k], "match": {"area": [k]},
                    "groups": [{"group": JP_CK_REGION_NAMES[k] + " · 지역 맞춤", "items": JP_CK_REGION_ITEMS[k]}]})
    return out


def attach_photos(base, ph, img_prefix, lang):
    """장소 사진을 붙인다 (v2.16.0 — 1~5장 갤러리).

    · 대표 1장은 기존 그대로 img/imgCred/imgSrc/imgAlt 에 넣는다 (예전 1장 구조와 100% 하위 호환).
    · place_photos_*.json 항목에 photos 배열이 있고 실사(source == "1:1")가 2장 이상이면
      순서대로 [{src, alt, cred, page}] 를 imgs 에 싣는다. 첫 칸은 대표 1장과 같은 사진이다.
      photos 배열이 없는 항목은 기존과 똑같이 1장짜리로 남는다.
    """
    if not (ph and ph.get("file") and ph.get("source") == "1:1"):
        return
    alt_key = "alt_ko" if lang == "ko" else "alt_en"
    fallback = base["name"] + (" 사진" if lang == "ko" else " photo")
    base["img"] = img_prefix + ph["file"]
    base["imgCred"] = ph.get("credit", "")
    base["imgSrc"] = ph.get("page", "")
    base["imgAlt"] = ph.get(alt_key) or fallback
    items = []
    for x in (ph.get("photos") or []):
        if not (x.get("file") and x.get("source") == "1:1"):
            continue
        items.append({"src": img_prefix + x["file"], "alt": x.get(alt_key) or base["imgAlt"],
                      "cred": x.get("credit", ""), "page": x.get("page", "")})
    if len(items) >= 2 and items[0]["src"] == base["img"]:
        base["imgs"] = items


# ---------------------------------------------------------------- status badges (v2.20.0)
# 동만 님 요청 [#39527]: "폐업신고나 변경점이 있는 장소는 이름 옆에 표시해줘"
#                    [#39539]: "세부 장소 들어가면 제목 옆에 날짜와 변경 사유 표시"
# 원천 JSON(ko_cn·en_cn·ko_jp·en_jp)의 선택 필드 PLACE_STATUS = {장소 id: {status, text, until?}}.
#   status : closed(폐업) | temp_closed(휴관·부분 휴관·통행 불가) | changed(운영·요금·행사 변경)
# 평상시 장소에는 필드 자체가 없고, 빌드 결과에도 아무것도 넣지 않는다.
STATUS_KINDS = ("closed", "temp_closed", "changed")
STATUS_CHECKED = "2027-01-02"      # 이번 주간 폐업·변경 점검으로 확인한 날짜


def apply_status(base, rec):
    """선택 상태 필드를 빌드 장소 레코드에 옮긴다(없거나 형태가 어긋나면 아무것도 하지 않는다)."""
    if not isinstance(rec, dict):
        return
    kind = rec.get("status") or ""
    text = (rec.get("text") or "").strip()
    if kind not in STATUS_KINDS or not text:
        return
    base["status"] = kind
    base["statusText"] = text
    until = (rec.get("until") or "").strip()
    if until:
        base["statusUntil"] = until


def build_cn(lang):
    en = load("en_cn.json")
    ko = load("ko_cn.json")
    status_src = (ko if lang == "ko" else en).get("PLACE_STATUS") or {}
    xh = ko.get("XH_INFO", {}).get("info", {})
    enr = ko.get("XH_ENRICH", {})
    cnd = ko.get("XH_CN_DETAIL", {})
    grade = ko.get("SPOT_GRADE", {})
    dom = load("opts_dom.json") if os.path.exists(os.path.join(SRC, "opts_dom.json")) else {}
    opts = parse_opts(dom)
    rec = cn_ko_records(ko)
    hero = load("hero_cn.json")
    fk = load("ko_faq_ck.json")["cn"]
    cities = []
    for c in CITY_CN:
        faq_items = []
        if lang == "ko":
            seen = set()
            for r in ("xian", "sh", "qd", "yt"):
                for f in fk.get(r, {}).get("faqs", []):
                    q = strip_html(f["q"])
                    if q in seen:
                        continue
                    seen.add(q)
                    faq_items.append({"q": q, "a": f["a"]})
        cities.append({
            "key": c["key"],
            "name": c[lang],
            "local": c["local"],
            "chip": c["chip_" + lang],
            "blurb": c["blurb_" + lang],
            "hero": hero.get(c["key"], ""),
            "map": city_map(c["key"], MAP_BOUNDS_CN[c["key"]] + MAP_BOUNDS_CN_ALL, "assets/hub/map"),
            "budget": budget_of(lang, c["key"]),
            "faq": [],
        })
    prefix = {"xian": "xa-", "sh": "sh-", "qd": "qd-", "yt": "yt-", "bj": "bj-", "cd": "cd-", "cq": "cq-", "hz": "hz-",
              "baoji": "", "weinan": "", "yanan": "", "hanzhong": "", "yulin": "", "xianyang": "", "tongchuan": "", "shangluo": ""}
    places = []
    for p in en["places"]:
        pid = p["id"]
        kr = rec.get(pid, {})
        city_key = kr.get("city") or p.get("city") or "xian"
        area_key = (prefix[city_key] + kr["area"]) if kr.get("area") else (p.get("area") or "")
        base = {
            "id": pid, "city": city_key,
            "cat": p["cat"], "area": area_key, "grade": p.get("grade", 3),
            "price": p.get("price") or 0, "priceNote": "",
            "hours": p.get("hours", ""), "closed": p.get("closed", ""),
            "access": p.get("access", ""), "mins": p.get("mins") or 0,
            "desc": p.get("desc", ""), "tip": p.get("tip", ""), "view": [],
            "best": "", "booking": "", "note": "",
            "tags": p.get("tags") or [], "lat": p.get("lat"), "lon": p.get("lon"),
            "closedDows": p.get("closedDows") or [], "opts": [],
            "name": p["name"], "local": p.get("local", ""),
        }
        if lang == "ko":
            r = rec.get(pid, {})
            info = xh.get(pid) or {}
            e = enr.get(pid) or {}
            prac = r.get("prac") or e.get("prac") or {}
            sub = r.get("sub") or ""
            mm = re.search(r"(\d+)분", sub)
            base.update({
                "name": r.get("name") or base["name"],
                "grade": r.get("grade") or grade.get(pid) or base["grade"],
                "priceNote": r.get("hint") or "",
                "hours": prac.get("open") or r.get("hours") or "",
                "closed": prac.get("closed") or r.get("closed") or "",
                "access": prac.get("exit") or r.get("access") or r.get("walk") or "",
                "best": prac.get("best") or "",
                "booking": prac.get("book") or "",
                "view": r.get("view") or e.get("view") or [],
                "desc": dedupe_sents(r.get("see") or info.get("see") or ""),
                "tip": dedupe_sents(r.get("tip") or info.get("tip") or ""),
                "note": dedupe_sents(strip_html(r.get("note") or "")),
                "mins": int(mm.group(1)) if mm else (base["mins"] or 0),
                "opts": opts.get(pid, []),
            })
            # 2026-12-18: 기존 중국 372곳은 설명을 한 줄 요약(desc)과 '무엇을 보나'(view) 목록으로 나눠 보여 준다.
            dv = cnd.get(pid)
            if dv:
                base["desc"] = dv.get("desc", base["desc"])
                base["view"] = dv.get("view") or []
        else:
            base["mins"] = base["mins"] or 0
            base["desc"] = dedupe_sents(base["desc"])
            base["opts"] = en_opts(opts.get(pid, []), OPT_EN["cn"])
            # 2026-12-18: 영문 상세창에도 view·best·booking·note를 보여 준다(전에는 비어 있었다).
            base["view"] = p.get("view") or []
            base["best"] = p.get("best") or ""
            base["booking"] = p.get("booking") or ""
            base["note"] = p.get("note") or ""
        base["season"] = season_of("cn", pid)
        attach_photos(base, PLACE_PHOTOS_CN.get(pid), "/assets/hub/img/places/cn/", lang)
        base["kq"] = klook_query(lang, pid, base["name"], base.get("city") and
                                 next(c[lang] for c in CITY_CN if c["key"] == base["city"]))
        kurl = klook_product_url(lang, pid)
        if kurl:
            base["klook"] = kurl
        apply_status(base, status_src.get(pid))
        places.append(base)
    refine_cats(places, "cn")
    # the daily rate job only appends to RATE_HISTORY; the hub's rate follows its
    # latest point, so no number has to be edited here by hand
    rh = ko.get("RATE_HISTORY") or []
    cny_rate = round(float(rh[-1]["r"]), 1) if rh else 197.4
    data = {
        "lang": lang, "country": "cn",   # noqa: E501
        "meta": {"key": "cn", "flag": "🇨🇳", "name": "중국" if lang == "ko" else "China",
                 "currency": {"code": "CNY", "symbol": "¥", "rate": cny_rate, "label": "위안" if lang == "ko" else "yuan"},
                 "fee": {"mode": "platform", "threshold": 200, "rate": 0.03},
                 "title": "중국 여행·출장 허브" if lang == "ko" else "China Travel & Business Hub",
                 "local": "西安 · 上海 · 青岛 · 烟台 · 北京 · 成都 · 重庆 · 杭州 · 宝鸡 · 渭南 · 延安 · 汉中 · 榆林 · 咸阳 · 铜川 · 商洛 旅帖",
                 "statusChecked": STATUS_CHECKED},
        "cities": cities,
        "groups": groups_for(lang),
        "cats": [{"key": k, "name": n if lang == "ko" else en_, "ic": ic}
                 for k, n, en_, ic in CAT_CN if k in {p["cat"] for p in places}],
        "areas": [{"key": a["key"], "name": AREA_KO.get(a["key"], a["name"]) if lang == "ko" else a["name"]}
                  for a in en["areas"]],
        "grades": {"1": "1등급 · 꼭 가야 할 곳" if lang == "ko" else "Grade 1 · must see",
                   "2": "2등급 · 추천" if lang == "ko" else "Grade 2 · recommended",
                   "3": "3등급 · 여유·취향" if lang == "ko" else "Grade 3 · spare time"},
        "places": places,
        "quick": QUICK_KO["cn"] if lang == "ko" else en["quick"],
        "checklist": [],
        "checklistRegions": [],
        "presets": [],
        "guides": guide_scope(build_guides(load("guides.json"), lang, "cn", CITY_CN), CITY_CN, lang, "cn"),
        "faq": [] if lang == "ko" else en["faq"],
        "sos": [],
        "phrases": [],
        "rateHistory": [],
        "links": link_rows(lang, CITY_CN),
        "origin": {"key": ORIGIN["key"], "label": ORIGIN[lang], "airports": ORIGIN["airportCodes"],
                   "airportNames": HOME_NAMES[lang],
                   "entry": entry_rows(lang, CITY_CN), "dest": dest_rows(lang, "cn", CITY_CN)},
        "affiliate": {"klook": klook_affiliate(lang, CITY_CN),
                      "esim": esim_affiliate("cn", lang),
                      **booking_affiliate(lang)},
    }
    # checklist — 1층 국가 공통(어느 도시를 가도 공통인 항목만) + 2층 지역 맞춤(checklistRegions)
    if lang == "ko":
        groups = []
        ck = fk["xian"]["ck"]
        names = ["출발 전 D-7 ~ D-1", "공항·입국 D-DAY", "도착 후 D+0 ~ D+1"]
        per = {0: (0, 15), 1: (15, 20), 2: (20, 25)}
        for gi, nm in enumerate(names):
            a, b = per[gi]
            items = ck_items(ck[a:b], "cn")
            if gi == 0:
                # 시안 특화 항목(병마용·장한가 실명 예약)은 공통에서 빼고 시안 맞춤으로 보낸다
                items = [it for it in items if it["id"] != "ticket"]
                # 기본 상비약 — 어느 도시를 가도 공통
                items.append({"id": "meds", "label": "기본 상비약·개인 복용약",
                              "note": "두통약·소화제·밴드와 정기 복용약. 처방약은 원래 상자 그대로."})
            if gi == 1:
                # 복사 대신 도시 공통 문구로 (국제선 T5·14호선은 시안 맞춤 항목으로)
                for it in items:
                    if it["id"] == "luggage":
                        it["note"] = "짐 찾는 곳·환전·교통 표지판 확인. 국제선 도착층에서 공항철도·지하철 표지판을 따라가면 됩니다."
            if gi == 2:
                for it in items:
                    if it["id"] == "metro":
                        it["note"] = "공항에서 시내까지 지하철·공항버스·택시. 앱으로 노선과 요금을 미리 확인하세요."
            groups.append({"group": nm, "items": items})
        data["checklist"] = groups
        data["checklistRegions"] = cn_checklist_regions_ko(fk)
        data["sos"] = [{"number": n, "label": l, "note": nt} for n, l, nt in SOS_KO["cn"]]
        data["phrases"] = [{"local": p["local"], "say": p["say"], "meaning": QUICK_KO and PHRASE_KO["cn"][i]}
                           for i, p in enumerate(en["phrases"])]
        data["faq"] = [{"q": q, "a": a} for q, a in FAQ_KO["cn"]]
        data["rateHistory"] = [{"d": r["d"], "r": r["r"]} for r in ko["RATE_HISTORY"]]
    else:
        data["checklist"] = en["checklist"]
        data["checklistRegions"] = en.get("checklistRegions") or []
        data["sos"] = en["sos"]
        data["phrases"] = [{"local": p["local"], "say": p["say"], "meaning": p["en"]} for p in en["phrases"]]
        data["faq"] = en["faq"]
        data["rateHistory"] = [{"d": r["d"], "r": r["r"]} for r in ko["RATE_HISTORY"]]
    # presets
    for p in en["presets"]:
        if lang == "ko":
            t, sub, days = PRESET_KO[p["id"]]
            data["presets"].append({
                "id": p["id"], "mode": p["mode"], "city": p.get("city"),
                "title": t, "sub": sub,
                "days": [{"title": days[i] if i < len(days) else d["title"], "items": d["items"]}
                         for i, d in enumerate(p["days"])],
            })
        else:
            data["presets"].append(p)
    return data


def build_jp(lang):
    en = load("en_jp.json")
    ko = load("ko_jp.json")
    status_src = (ko if lang == "ko" else en).get("PLACE_STATUS") or {}
    rj = load("rate_history_jp.json").get("RATE_HISTORY") or []
    photos = PLACE_PHOTOS
    tickets = {t["id"]: t for t in ko["KGTICKETS"]}
    pd = ko.get("KGPD", {})
    pdv = ko.get("KGPDV", {})
    grade = ko.get("KGGRADE", {})
    hero = load("hero_jp.json")
    fk = load("ko_faq_ck.json")["jp"]["main"]
    c = CITY_JP[0]
    city = {
        "key": "kg", "name": c[lang], "local": c["local"], "chip": c["chip_" + lang],
        "blurb": c["blurb_" + lang], "hero": hero.get("kg", ""),
        "map": city_map("kg", MAP_BOUNDS_JP["kg"], "assets/hub/map"),
        "budget": budget_of(lang, "kg"),
        "faq": [],
    }
    places = []
    for p in en["places"]:
        pid = p["id"]
        t = tickets.get(pid, {})
        base = {
            "id": pid, "city": "kg",
            "cat": (t.get("c2") or "etc"), "area": p.get("cat", "city"), "grade": p.get("grade", 3),
            "price": p.get("price") or 0, "priceNote": "",
            "hours": p.get("hours", ""), "closed": p.get("closed", ""), "access": p.get("access", ""),
            "mins": p.get("mins") or 0, "desc": p.get("desc", ""), "tip": p.get("tip", ""),
            "view": [], "best": "", "booking": "", "note": "",
            "tags": p.get("tags") or [], "lat": p.get("lat"), "lon": p.get("lon"),
            "closedDows": p.get("closedDows") or [], "opts": [],
            "name": p["name"], "local": p.get("local", ""),
        }
        if pid in grade:
            base["grade"] = grade[pid][0]
        if lang == "ko":
            d = pd.get(pid, {})
            v = pdv.get(pid, {})
            base.update({
                "name": t.get("name") or base["name"],
                "priceNote": "무료" if not (t.get("fee") or base["price"]) else "",
                "hours": t.get("hours") or base["hours"],
                "closed": t.get("closed") or base["closed"],
                "access": t.get("access") or base["access"],
                "desc": t.get("desc") or base["desc"],
                "tip": d.get("tip") or base["tip"],
                "view": d.get("view") or [],
                "best": v.get("t") or "",
                "booking": v.get("b") or "",
                "note": d.get("watch") or "",
                "mins": t.get("dwell") or base["mins"],
                "opts": [{"id": pid + "-" + str(i), "l": o.get("l", ""), "note": "", "f": o.get("f", 0),
                          "feeText": ""} for i, o in enumerate(t.get("opts") or [])],
            })
        else:
            base["mins"] = base["mins"] or (t.get("dwell") or 0)
            base["opts"] = en_opts([{"id": pid + "-" + str(i), "l": o.get("l", ""), "note": "",
                                     "f": o.get("f", 0), "feeText": ""}
                                    for i, o in enumerate(t.get("opts") or [])], OPT_EN["jp"])
            base["view"] = p.get("view") or []
            base["best"] = p.get("best") or ""
            base["booking"] = p.get("booking") or ""
            base["note"] = p.get("note") or ""
        base["season"] = season_of("jp", pid)
        # 장소 사진 — 공용(Wikimedia)에서 실제 그 장소로 확인한 1:1 사진만. 없으면 비워 두고 팝업에서 숨긴다.
        attach_photos(base, photos.get(pid), "/assets/hub/img/places/kg/", lang)
        base["kq"] = klook_query(lang, pid, base["name"], c[lang])
        kurl = klook_product_url(lang, pid)
        if kurl:
            base["klook"] = kurl
        apply_status(base, status_src.get(pid))
        places.append(base)
    refine_cats(places, "jp")
    data = {
        "lang": lang, "country": "jp",
        "meta": {"key": "jp", "flag": "🇯🇵", "name": "일본" if lang == "ko" else "Japan",
                 "currency": {"code": "JPY", "symbol": "¥",
                              "rate": round(rj[-1]["r"] / 100, 2) if rj else 8.35,
                              "per": 100, "label": "엔" if lang == "ko" else "yen"},
                 "fee": {"mode": "card", "threshold": 0, "rate": 0.015},
                 "title": "일본 여행·출장 허브" if lang == "ko" else "Japan Travel & Business Hub",
                 "local": "鹿児島 旅帖", "statusChecked": STATUS_CHECKED},
        "cities": [city],
        "groups": groups_for(lang),
        "cats": [{"key": k, "name": n if lang == "ko" else en_, "ic": ic}
                 for k, n, en_, ic in CAT_JP if k in {p["cat"] for p in places}],
        "areas": [{"key": a, "name": AREA_KO[a]} for a in ("city", "sakura", "south", "north", "island")]
                 if lang == "ko" else
                 [{"key": a, "name": n} for a, n in (("city", "City & Kinko Bay"), ("sakura", "Sakurajima & Osumi"),
                                                     ("south", "Ibusuki & Satsuma peninsula"), ("north", "Kirishima & the north"),
                                                     ("island", "Yakushima & the islands"))],
        "grades": {"1": "1등급 · 꼭 가야 할 곳" if lang == "ko" else "Grade 1 · must see",
                   "2": "2등급 · 추천" if lang == "ko" else "Grade 2 · recommended",
                   "3": "3등급 · 여유·취향" if lang == "ko" else "Grade 3 · spare time"},
        "places": places,
        "quick": QUICK_KO["jp"] if lang == "ko" else en["quick"],
        "checklist": [],
        "checklistRegions": [],
        "presets": [],
        "guides": guide_scope(build_guides(load("guides.json"), lang, "jp", CITY_JP), CITY_JP, lang, "jp"),
        "faq": [],
        "sos": [],
        "phrases": [],
        "rateHistory": [{"d": r["d"], "r": r["r"]} for r in rj],
        "links": [],   # 일본은 도시가 하나 — 도시 간 이동 표는 없다(중국 구간이 섞여 들어오던 것 제거)
        "origin": {"key": ORIGIN["key"], "label": ORIGIN[lang], "airports": ORIGIN["airportCodes"],
                   "airportNames": HOME_NAMES[lang],
                   "entry": entry_rows(lang, CITY_JP), "dest": dest_rows(lang, "jp", CITY_JP)},
        "affiliate": {"klook": klook_affiliate(lang, CITY_JP),
                      "esim": esim_affiliate("jp", lang),
                      **booking_affiliate(lang)},
    }
    if lang == "ko":
        ck = fk["ck"]
        # 1층 국가 공통 — 어느 구역을 가도 공통인 항목만. 구역 특화(화산·등산 특약·큐슈 레일패스·
        # 이부타마·모래찜질·사쿠라지마 페리·아일랜드뷰·화산 정보 등)는 checklistRegions 로 보낸다.
        region_ids = {it["id"] for items in JP_CK_REGION_ITEMS.values() for it in items}
        dep = [it for it in ck_items(ck[:22], "jp", 1) if it["id"] not in region_ids]
        arr = [it for it in ck_items(ck[22:], "jp", 23) if it["id"] not in region_ids]
        data["checklist"] = [{"group": "출발 전", "items": dep}, {"group": "도착 후", "items": arr}]
        data["checklistRegions"] = jp_checklist_regions_ko()
        data["sos"] = [{"number": n, "label": l, "note": nt} for n, l, nt in SOS_KO["jp"]]
        data["phrases"] = [{"local": p["local"], "say": p["say"], "meaning": PHRASE_KO["jp"][i]}
                           for i, p in enumerate(en["phrases"])]
        data["faq"] = [{"q": q, "a": a} for q, a in FAQ_KO["jp"]]
    else:
        data["checklist"] = en["checklist"]
        data["checklistRegions"] = en.get("checklistRegions") or []
        data["sos"] = en["sos"]
        data["phrases"] = [{"local": p["local"], "say": p["say"], "meaning": p["en"]} for p in en["phrases"]]
        data["faq"] = en["faq"]
    for p in en["presets"]:
        if lang == "ko":
            t, sub, days = PRESET_KO[p["id"]]
            data["presets"].append({
                "id": p["id"], "mode": p["mode"], "city": None, "title": t, "sub": sub,
                "days": [{"title": days[i] if i < len(days) else d["title"], "items": d["items"]}
                         for i, d in enumerate(p["days"])],
            })
        else:
            data["presets"].append(p)
    return data



def build_kr(lang):
    """한국(KR) — 17개 시·도 · 1등급 장소 + 아고다·트립 조회 숙소.
    원천(assets/hub/src/{lang}_kr.json)이 이미 허브 데이터 모양(장소·도시·체크리스트·FAQ)으로
    조립되어 있고, 여기서는 가이드(guides.json 의 ko-kr/en-kr)와 기존 단계(추천·정리·행정구역)만
    붙인다. en_clean 은 러시아어가 섞일 여지가 없어 건너뛴다(원문이 영어)."""
    data = json.loads(json.dumps(load("ko_kr.json" if lang == "ko" else "en_kr.json")))
    en_src = load("en_kr.json")
    kr_cities = [{"key": c["key"], "en": c["name"], "ko": c["name"]} for c in en_src["cities"]]
    guides = build_guides(load("guides.json"), lang, "kr", kr_cities)
    for g in guides:
        g["city"] = ""      # 한국 가이드는 나라 전체 공통 — 도시별로 걸리지 않는다
    data["guides"] = guide_scope(guides, kr_cities, lang, "kr")
    return data

def add_check_links(data):
    """a checklist line that tells you to buy an eSIM should open the shop."""
    ko = data["lang"] == "ko"
    groups = list(data.get("checklist") or [])
    for reg in data.get("checklistRegions") or []:
        groups.extend(reg.get("groups") or [])
    for g in groups:
        for it in g.get("items") or []:
            hay = ((it.get("label") or "") + " " + (it.get("note") or "")).lower()
            if "esim" in hay or "이심" in hay:
                if not it.get("links"):
                    it["links"] = [{"u": "https://www.airalo.com/ko" if ko else "https://www.airalo.com/",
                                    "l": "에어알로 eSIM 요금 보기" if ko else "See Airalo eSIM plans"}]
    return data


# 입국·면세 매뉴얼 버튼 (v2.14.0 → v2.14.1에서 출발 전 준비 매뉴얼 1. 여권·입국 항목으로 이동)
# 체크리스트 항목이 아니라 assets/hub/manual.js 의 해당 항목(manual: "cn" | "jp")에 붙는다.
# 02 체크리스트 데이터에는 매뉴얼 표시가 없다(중복 버튼 제거).


def en_clean(data):
    """Every line an English reader can see, in English.

    The English pages are built from sources that carry Korean hours, closing days and
    directions (see en_text), and some of it used to reach the page as it was. This pass
    runs on both English data files, so nothing Korean is left from whatever branch
    filled the field in.
    """
    HERO_ALT = {"긴코만 건너 보이는 사쿠라지마 화산": "Sakurajima seen across Kinko Bay"}
    for c in data["cities"]:
        for ko, en in HERO_ALT.items():
            c["hero"] = (c.get("hero") or "").replace(f'aria-label="{ko}"', f'aria-label="{en}"')
        # the drawings keep Korean notes for whoever edits them; they are not visible
        c["hero"] = re.sub(r"<!--.*?-->", "", c.get("hero") or "")
    for p in data["places"]:
        p["hours"] = en_text.hours(p.get("hours") or "")
        p["closed"] = en_text.closed(p.get("closed") or "")
        p["access"] = en_text.access(p.get("access") or "")
        if p["id"] in en_text.PLACE_DESC:
            p["desc"] = en_text.PLACE_DESC[p["id"]]
        if p.get("desc"):
            p["desc"] = en_text.plain(p["desc"])
        if p.get("tip"):
            p["tip"] = en_text.plain(p["tip"])
        for o in p.get("opts") or []:
            o["l"] = en_text.option(o.get("l") or "")
            if o.get("feeText"):
                o["feeText"] = en_text.option(o["feeText"])
    return data


def main():
    os.makedirs(OUT, exist_ok=True)
    for lang in ("ko", "en"):
        for country, fn in (("cn", build_cn), ("jp", build_jp), ("kr", build_kr)):
            data = fn(lang)
            if lang == "en" and country != "kr":
                data = en_clean(data)
            add_recs(data)
            data = clean_tree(data)
            add_admin(data)
            path = os.path.join(OUT, f"{lang}-{country}.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
            n_places = len(data["places"])
            n_guides = len(data["guides"])
            n_admin = sum(1 for p in data["places"] if p.get("admin"))
            print(f"{lang}-{country}: {n_places} places ({n_admin} with admin), {n_guides} guides, "
                  f"{len(data['checklist'])} checklist groups, {len(data['presets'])} presets, "
                  f"{os.path.getsize(path)//1024}KB")


if __name__ == "__main__":
    load_opts_en()
    main()
