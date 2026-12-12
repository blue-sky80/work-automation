#!/usr/bin/env python3
"""Turn the fetched OSM route relations into the runtime metro data.

    python3 scripts/metro/build_metro_json.py

Reads scripts/metro/cache/<city>.json, writes
  assets/hub/metro-cn.json / metro-jp.json   (data)
  assets/hub/metro-cn.js   / metro-jp.js     (window.METRO_DATA["cn"|"jp"] = …)
Interchange stations (same place on two lines) are merged into one stop that lists
every line it serves, so the drawn map shows one dot and one label per station.
"""
from __future__ import annotations

import json
import math
import os
import re

from pinyin_hangul import name_to_hangul

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
CACHE = os.path.join(HERE, "cache")
OUT = os.path.join(ROOT, "assets", "hub")

# the keys are the hub data's own city keys (xian / sh / qd / kg), so the region
# picker and the subway map name the same city the same way
ORDER = {"cn": ["xian", "shanghai", "qingdao"], "jp": ["kagoshima"]}
KEY = {"xian": "xian", "shanghai": "sh", "qingdao": "qd", "kagoshima": "kg"}
META = {
    "xian": {"ko": "시안", "en": "Xi'an"},
    "shanghai": {"ko": "상하이", "en": "Shanghai"},
    "qingdao": {"ko": "칭다오", "en": "Qingdao"},
    "kagoshima": {"ko": "가고시마", "en": "Kagoshima"},
}
# stations the hub pages already name this way, so the map and the place cards agree
KO_FIX = {
    "钟楼": "종루", "大雁塔": "대안탑", "小寨": "샤오자이", "永宁门": "융닝먼", "南稍门": "난사오먼",
    "玉祥门": "위샹먼", "五路口": "우루커우", "半坡": "반포", "纺织城": "팡즈청", "华清池": "화칭츠",
    "北池头": "북지터우", "大明宫西": "대명궁서", "凤城五路": "펑청우루", "黄渠头": "황취터우",
    "大雁塔": "대안탑", "会展中心": "후이잔중신", "临潼": "린퉁", "秦陵西": "친링시",
    "人民广场": "런민광창", "南京东路": "난징동루", "陆家嘴": "루자쭈이", "静安寺": "징안스",
    "徐家汇": "쉬자후이", "豫园": "위위안", "南京西路": "난징시루", "新天地": "신톈디",
    "上海火车站": "상하이훠처잔", "虹桥火车站": "홍차오훠처잔", "虹桥2号航站楼": "홍차오2하오항잔러우",
    "浦东国际机场": "푸동궈지지창", "世纪大道": "스지다다오", "中山公园": "종산공위안",
    "青岛北站": "칭다오베이잔", "青岛站": "칭다오잔", "五四广场": "우쓰광창", "栈桥": "잔차오",
    "西安北站": "시안베이잔", "北大街": "베이다지에", "钟楼": "종루", "洒金桥": "싸진챠오",
    "安远门": "안위안먼", "朝阳门": "차오양먼", "康复路": "캉푸루", "通化门": "퉁화먼",
}
# Kagoshima City Tram — Japanese stop name → Korean
KO_JP = {
    "谷山": "다니야마", "上塩屋": "가미시오야", "笹貫": "사사누키", "脇田": "와키다",
    "宇宿一丁目": "우스키잇초메", "二軒茶屋": "니켄자야", "南鹿児島駅前": "미나미가고시마에키마에",
    "涙橋": "나미다바시", "郡元": "고리모토", "郡元 (南側)": "고리모토", "鴨池": "가모이케",
    "騎射場": "기샤바", "荒田八幡": "아라타하치만", "二中通": "니추도리", "武之橋": "다케노하시",
    "新屋敷": "신야시키", "甲東中学校前": "고토추갓코마에", "高見馬場": "다카미바바",
    "天文館通": "덴몬칸도리", "いづろ通": "이즈로도리", "朝日通": "아사히도리", "市役所前": "시야쿠쇼마에",
    "水族館口": "스이조쿠칸구치", "桜島桟橋通": "사쿠라지마산바시도리", "鹿児島駅前": "가고시마에키마에",
    "中郡": "나카고리", "純心学園前": "준신가쿠엔마에", "工学部前": "고가쿠부마에", "唐湊": "도소",
    "神田（交通局前）": "신덴(교통국앞)", "市立病院前": "시리쓰뵤인마에", "中洲通": "나카스도리",
    "都通": "미야코도리", "鹿児島中央駅前": "가고시마추오에키마에", "高見橋": "다카미바시",
    "加治屋町": "가지야초", "新屋敷": "신야시키",
}


def ko_name(local, en, ja, ko, country):
    if country == "jp":
        return KO_JP.get(ja or local) or KO_JP.get(local) or (en or local)
    if local in KO_FIX:
        return KO_FIX[local]
    return name_to_hangul(local) or en or local


def clean_en(s):
    """OSM's English labels are sometimes run together (BaoquanRoad) or typo'd."""
    s = (s or "").split("#")[0].strip()
    s = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", s)
    return (s.replace("Raliway", "Railway").replace("  ", " ")
             .replace(" Station Station", " Station").strip())


def dist(a, b):
    return math.dist(a, b) * 111000


def base(name):
    """郡元 (南側) is the same stop as 郡元 — ignore the platform note in the name"""
    return re.sub(r"\s*[\(（].*?[\)）]", "", name or "").strip()


def build(city):
    raw = json.load(open(os.path.join(CACHE, city + ".json"), encoding="utf-8"))
    country = "jp" if city == "kagoshima" else "cn"
    stops, lines = [], []
    for ln in raw:
        li = len(lines)
        ref = ln["ref"]
        col = ln["colour"]
        geom = ln["geom"] if len(ln["geom"]) >= 2 else [s["ll"] for s in ln["stops"]]
        idxs = []
        for s in ln["stops"]:
            hit = None
            name = s["n"] or s["ja"] or s["e"]
            for k, st in enumerate(stops):
                d = dist(st["ll"], s["ll"])
                same = st["n"] == name or (base(st["n"]) == base(name) and base(name))
                if (same and d < 900) or d < 120:
                    hit = k
                    break
            if hit is None:
                local = s["n"] or s["ja"] or s["e"]
                stops.append({"n": local, "e": clean_en(s["e"]), "ll": [s["ll"][0], s["ll"][1]],
                              "l": [li], "k": "", "j": s["ja"] or ""})
                hit = len(stops) - 1
            else:
                if base(stops[hit]["n"]) == base(name) and len(name) < len(stops[hit]["n"]):
                    stops[hit]["n"] = name          # 郡元 beats 郡元 (南側)
                if li not in stops[hit]["l"]:
                    stops[hit]["l"].append(li)
                if not stops[hit]["e"] and s["e"]:
                    stops[hit]["e"] = clean_en(s["e"])
            if hit not in idxs:
                idxs.append(hit)
        lines.append({"r": ref, "c": col, "s": idxs, "g": geom,
                      "nm": {"ko": ("%s계통" % ref) if country == "jp" else ("%s호선" % ref),
                             "en": ("Route %s" % ref) if country == "jp" else ("Line %s" % ref),
                             "ja": ("%s系統" % ref) if country == "jp" else ("%s号线" % ref)}})
    for st in stops:
        st["k"] = ko_name(st["n"], st["e"], st["j"], "", country)
        if not st["k"]:
            st["k"] = st["n"]
        st.pop("j", None)
    lats = [p[0] for l in lines for p in l["g"]]
    lons = [p[1] for l in lines for p in l["g"]]
    b = [min(lats), min(lons), max(lats), max(lons)]
    pad_lat = max(0.01, (b[2] - b[0]) * 0.03)
    pad_lon = max(0.01, (b[3] - b[1]) * 0.03)
    return {"name": META[city], "b": [round(b[0] - pad_lat, 5), round(b[1] - pad_lon, 5),
                                      round(b[2] + pad_lat, 5), round(b[3] + pad_lon, 5)],
            "lines": lines, "stops": stops}


def main():
    out = {"meta": {"src": "OpenStreetMap", "at": "2026-12", "license": "ODbL"},
           "cities": {}}
    for country, cities in ORDER.items():
        data = {"cities": {}}
        for city in cities:
            data["cities"][KEY[city]] = build(city)
        blob = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        with open(os.path.join(OUT, "metro-%s.json" % country), "w", encoding="utf-8") as f:
            f.write(blob)
        with open(os.path.join(OUT, "metro-%s.js" % country), "w", encoding="utf-8") as f:
            f.write("window.METRO_DATA=window.METRO_DATA||{};window.METRO_DATA[%s]=%s;\n"
                    % (json.dumps(country), blob))
        n_lines = sum(len(c["lines"]) for c in data["cities"].values())
        n_stops = sum(len(c["stops"]) for c in data["cities"].values())
        print("%s: %d cities, %d lines, %d stations, %.0fKB"
              % (country, len(cities), n_lines, n_stops, len(blob.encode()) / 1024))
    print("written to", OUT)


if __name__ == "__main__":
    main()
