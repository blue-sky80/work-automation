#!/usr/bin/env python3
"""숙소 목록(stays-cn.json · stays-jp.json) 만들기 — 여행지 근처의 실제 숙박집.

동만 님 요청 (2026-12-15):
  "숙박 장소가 워낙 많기 때문에 모든 숙소를 관리 할수는 없고 별도로 저장을 하고 있다가
   숙소 조회로 목록을 보여주고 선택하도록 해줘. 지도에 해당 위치로 적용"
  "라온데 근처 장소의 숙박집을 리스트화 해서 보관해줘"
  "이름 주소 전화번호 / 위치"

OpenStreetMap(Overpass)의 tourism=hotel·guest_house·hostel 을 도시 경계 안에서 받아,
허브에 이미 들어 있는 장소(관광지·식당)에서 2.5km 안에 있는 것만 남기고
가까운 장소 이름을 '동네'로 붙인다. 좌표·주소·전화번호는 OSM 태그 그대로 쓴다.

    python3 scripts/build_stays.py            # 캐시가 있으면 그대로 쓴다
    python3 scripts/build_stays.py --fetch    # OSM에서 다시 받는다
"""
import json, math, os, sys, time, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "assets", "hub", "data")
OUT = os.path.join(ROOT, "assets", "hub")
CACHE = os.path.join(ROOT, "assets", "hub", "src")
MIRRORS = ["https://z.overpass-api.de/api/interpreter",
           "https://overpass-api.de/api/interpreter",
           "https://overpass.kumi.systems/api/interpreter"]

# 도시별 경계(남,서,북,동)과 목표 개수 — 관광지 근처만 남기므로 경계는 도시 전체보다 조금 넓게
CITIES = {
    "cn": {
        "xian": {"bbox": (34.16, 108.80, 34.44, 109.10), "want": 26},
        "sh":   {"bbox": (31.10, 121.30, 31.35, 121.60), "want": 26},
        "qd":   {"bbox": (35.98, 120.24, 36.20, 120.52), "want": 24},
        "yt":   {"bbox": (37.33, 121.12, 37.66, 121.66), "want": 22},
    },
    "jp": {
        "kg": {"bbox": (30.20, 130.30, 31.85, 130.85), "want": 42},
    },
}
KINDS = {"cn": ["hotel"], "jp": ["hotel", "guest_house", "hostel"]}
NEAR_KM = {"cn": 2.5, "jp": 4.0}
# 가고시마는 관문별로 골고루 — 시내(추오역·텐몬칸)만 남으면 온천 쪽 숙소를 고를 수 없다
JP_REGIONS = [("추오역·텐몬칸", 31.585, 130.545, 20), ("사쿠라지마", 31.585, 130.655, 6),
              ("이부스키", 31.250, 130.630, 11), ("기리시마", 31.740, 130.760, 6),
              ("야쿠시마", 30.340, 130.450, 4)]
REV_CACHE = os.path.join(CACHE_ := os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                               "assets", "hub", "src"), "nominatim-rev.json")


def hav(a, b):
    R = 6371.0
    dlat = math.radians(b[0] - a[0])
    dlon = math.radians(b[1] - a[1])
    la1, la2 = math.radians(a[0]), math.radians(b[0])
    h = math.sin(dlat / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin(dlon / 2) ** 2
    return 2 * R * math.asin(math.sqrt(h))


def query(bbox, kinds):
    s, w, n, e = bbox
    parts = []
    for k in kinds:
        parts.append('node["tourism"="%s"](%s);' % (k, ",".join(str(x) for x in (s, w, n, e))))
        parts.append('way["tourism"="%s"](%s);' % (k, ",".join(str(x) for x in (s, w, n, e))))
    q = "[out:json][timeout:180];(" + "".join(parts) + ");out center tags;"
    body = urllib.parse.urlencode({"data": q}).encode()
    last = None
    for m in MIRRORS:
        for attempt in range(4):
            try:
                req = urllib.request.Request(m, data=body, headers={
                    "User-Agent": "fieldnote-stay-catalog/1.0 (https://opennoteworks.com)"})
                with urllib.request.urlopen(req, timeout=200) as r:
                    raw = r.read().decode("utf-8", "replace")
                if raw.lstrip().startswith("{"):
                    return json.loads(raw)["elements"]
                last = raw[:200]
            except Exception as ex:          # noqa: BLE001 - mirror trouble is expected
                last = repr(ex)
            time.sleep(8)
    raise SystemExit("overpass 실패: " + str(last))


def fetch(country, key, cfg):
    path = os.path.join(CACHE, "osm-stays-%s-%s.json" % (country, key))
    if "--fetch" not in sys.argv and os.path.exists(path):
        return json.load(open(path, encoding="utf-8"))
    els = query(cfg["bbox"], KINDS[country])
    json.dump(els, open(path, "w", encoding="utf-8"))
    print("  %s/%s OSM %d곳" % (country, key, len(els)))
    return els


def addr_of(t):
    if t.get("addr:full"):
        return t["addr:full"]
    bits = [t.get("addr:province") or t.get("addr:state"), t.get("addr:city") or t.get("addr:district"),
            t.get("addr:street"), t.get("addr:housenumber")]
    s = " ".join(b for b in bits if b)
    return s


def enrich(rows, country):
    """주소·전화번호가 OSM 태그에 없는 숙소는 Nominatim 역조회로 찾아 본다(한 번 찾으면 캐시)."""
    cache = {}
    if os.path.exists(REV_CACHE):
        try:
            cache = json.load(open(REV_CACHE, encoding="utf-8"))
        except Exception:                     # noqa: BLE001
            cache = {}
    lang = "ko,zh" if country == "cn" else "ko,ja"
    hits = 0
    for r in rows:
        if r["addr"] and r["tel"]:
            continue
        if r["id"] in cache:
            got = cache[r["id"]]
        else:
            url = ("https://nominatim.openstreetmap.org/reverse?format=json&addressdetails=1&extratags=1"
                   "&zoom=18&accept-language=%s&lat=%.6f&lon=%.6f" % (lang, r["lat"], r["lon"]))
            got = {}
            try:
                req = urllib.request.Request(url, headers={
                    "User-Agent": "fieldnote-stay-catalog/1.0 (https://opennoteworks.com)"})
                with urllib.request.urlopen(req, timeout=25) as resp:
                    j = json.loads(resp.read().decode("utf-8", "replace"))
                a = j.get("address") or {}
                bits = [a.get("province") or a.get("state"), a.get("city") or a.get("town"),
                        a.get("city_district") or a.get("district") or a.get("suburb"),
                        a.get("road"), a.get("house_number")]
                got = {"addr": " ".join(b for b in bits if b), "tel": (j.get("extratags") or {}).get("phone") or ""}
            except Exception:                 # noqa: BLE001 - 못 찾으면 비워 둔다
                got = {}
            cache[r["id"]] = got
            time.sleep(1.1)                   # Nominatim: 초당 한 번
        if not r["addr"] and got.get("addr"):
            r["addr"] = got["addr"]
            hits += 1
        if not r["tel"] and got.get("tel"):
            r["tel"] = got["tel"]
    json.dump(cache, open(REV_CACHE, "w", encoding="utf-8"), ensure_ascii=False)
    print("  %s 주소 보충 %d곳 (전화 %d곳)" % (country, hits, sum(1 for r in rows if r["tel"])))


# 공식 홈페이지에서 직접 확인한 전화번호(src/stays_tel.json) — OSM에 태그가 없을 때만 채운다.
# 지어낸 번호는 넣지 않는다. 2026-12-15 확인분.
TEL_PATH = os.path.join(CACHE, "stays_tel.json")


def apply_phones(rows, country):
    if not os.path.exists(TEL_PATH):
        return 0
    with open(TEL_PATH, encoding="utf-8") as f:
        table = (json.load(f) or {}).get(country) or {}
    n = 0
    for r in rows:
        if r.get("tel"):
            continue
        got = table.get(r.get("name"))
        if got:
            r["tel"] = got
            n += 1
    return n


def main():
    os.makedirs(CACHE, exist_ok=True)
    catalogs = {}
    # 가고시마 숙소는 2026-12-16 직접 정리한 목록(src/stays-jp-curated.json, 102곳 — 한글·영문·일본어 이름,
    # 주소·전화번호·좌표를 かごしま市観光ナビ·공식 사이트·OSM 으로 확인)을 그대로 쓴다.
    CURATED_JP = os.path.join(CACHE, "stays-jp-curated.json")
    for country, cities in CITIES.items():
        if country == "jp" and os.path.exists(CURATED_JP):
            cur = json.load(open(CURATED_JP, encoding="utf-8"))
            catalogs[country] = cur["stays"]
            print("jp  curated %d곳 (%s)" % (len(cur["stays"]), CURATED_JP))
            continue
        d = json.load(open(os.path.join(DATA, "ko-%s.json" % country), encoding="utf-8"))
        places = [p for p in d["places"] if p.get("lat") and p.get("lon")]
        out = []
        for key, cfg in cities.items():
            country_places = [p for p in places if p["city"] == key]
            els = fetch(country, key, cfg)
            rows = []
            for el in els:
                t = el.get("tags") or {}
                name = (t.get("name") or t.get("name:ko") or "").strip()
                if not name:
                    continue
                c = el.get("center") or el
                lat, lon = c.get("lat"), c.get("lon")
                if lat is None or lon is None:
                    continue
                best = min(country_places, key=lambda p: hav((lat, lon), (p["lat"], p["lon"])))
                km = hav((lat, lon), (best["lat"], best["lon"]))
                if km > NEAR_KM[country]:
                    continue
                rows.append({
                    "id": "%s-h%s" % (key, (el.get("id") or "")),
                    "city": key,
                    "area": best["name"],
                    "near": best["id"],
                    "km": round(km, 2),
                    "name": name,
                    "nameEn": (t.get("name:en") or "").strip(),
                    "addr": addr_of(t),
                    "tel": (t.get("phone") or t.get("contact:phone") or t.get("contact:mobile") or "").strip(),
                    "lat": round(float(lat), 6),
                    "lon": round(float(lon), 6),
                    "kind": t.get("tourism") or "",
                    "stars": t.get("stars") or "",
                })
            # 이름이 같은 숙소는 한 번만, 등급·전화번호·가까운 순서로
            seen, uniq = set(), []
            for r in sorted(rows, key=lambda r: (-(float(r["stars"]) if str(r["stars"].replace(".", "")).isdigit() else 0),
                                                0 if r["tel"] else 1, r["km"])):
                k = r["name"].replace(" ", "").lower()
                if k in seen:
                    continue
                seen.add(k)
                uniq.append(r)
            keep = uniq[:cfg["want"]]
            if country == "jp" and key == "kg":
                # 관문별 쿼터 — 가까운 곳·등급 높은 곳부터
                keep, seen_r = [], set()
                for label, rlat, rlon, quota in JP_REGIONS:
                    pool = [r for r in uniq if min(JP_REGIONS, key=lambda g: hav((r["lat"], r["lon"]), (g[1], g[2])))[0] == label]
                    keep.extend(pool[:quota])
                print("  jp/kg 관문별:", {g[0]: sum(1 for r in keep if min(JP_REGIONS, key=lambda q: hav((r["lat"], r["lon"]), (q[1], q[2])))[0] == g[0]) for g in JP_REGIONS})
            print("%s/%s: OSM %d → 근처 %d → %d곳 (tel %d개)" %
                  (country, key, len(els), len(uniq), len(keep), sum(1 for r in keep if r["tel"])))
            out.extend(keep)
        catalogs[country] = out
        enrich(out, country)
        print("  %s 공식 홈페이지 전화번호 %d곳 보충" % (country, apply_phones(out, country)))
    for country, rows in catalogs.items():
        p = os.path.join(OUT, "stays-%s.json" % country)
        payload = {"meta": {"country": country, "count": len(rows), "source": "OpenStreetMap (ODbL)",
                             "built": time.strftime("%Y-%m-%d")}, "stays": rows}
        js = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        json.dump(payload, open(p, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
        # 사이트 페이지는 이 파일을 <script>로 불러온다 (미니앱은 빌드 때 그대로 인라인)
        with open(os.path.join(OUT, "stays-%s.js" % country), "w", encoding="utf-8") as f:
            f.write("window.STAY_CATALOG=window.STAY_CATALOG||{};"
                    "window.STAY_CATALOG[\"%s\"]=%s;\n" % (country, js.replace("</", "<\\/")))
        print("%s  %d곳  %.0fKB" % (p, len(rows), os.path.getsize(p) / 1024))


if __name__ == "__main__":
    main()
