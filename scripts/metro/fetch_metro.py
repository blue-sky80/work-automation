#!/usr/bin/env python3
"""Fetch real metro / tram line geometry and stations for the four hub cities.

Data source: OpenStreetMap route relations (the relation id comes from Wikidata's
P402 "OSM relation ID" on each metro line item), read through the public OSM API.
Colours come from the relation's `colour` tag, else Wikidata's P465 hex triplet.

    python3 scripts/metro/fetch_metro.py            # fetch everything (cached)
    python3 scripts/metro/fetch_metro.py xian       # one city

Writes scripts/metro/cache/<city>.json (raw, one object per line relation).
Run build_metro_json.py afterwards to make the runtime data.

© OpenStreetMap contributors, ODbL — the maps credit the same source.
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "cache")
UA = "FieldNoteHub/1.0 (opennoteworks.com; contact@opennoteworks.com)"
OSM = "https://api.openstreetmap.org/api/0.6/relation/{}/full.json"
SPARQL = "https://query.wikidata.org/sparql"

CITIES = {
    "xian": {
        "country": "cn", "system": "Q555733", "name": {"ko": "시안", "en": "Xi'an", "zh": "西安"},
        "refs": ["1", "2", "3", "4", "5", "6", "8", "9", "10", "14", "15", "16"],
    },
    "shanghai": {
        "country": "cn", "system": "Q462201", "name": {"ko": "상하이", "en": "Shanghai", "zh": "上海"},
        "refs": [str(n) for n in range(1, 19)],
    },
    "qingdao": {
        "country": "cn", "system": "Q2620251", "name": {"ko": "칭다오", "en": "Qingdao", "zh": "青岛"},
        "refs": ["1", "2", "3", "4", "6", "8", "11", "13"],
    },
    "kagoshima": {
        "country": "jp", "system": "Q27577026", "name": {"ko": "가고시마", "en": "Kagoshima", "ja": "鹿児島"},
        "refs": ["1", "2"],
    },
}

QUERY = """
SELECT ?line ?lineLabelEn ?lineLabelZh ?lineLabelJa ?ref ?hex ?osm WHERE {
  VALUES ?sys { wd:%s }
  { ?line wdt:P361 ?sys } UNION { ?sys wdt:P527 ?line }
  ?line wdt:P402 ?osm .
  OPTIONAL { ?line wdt:P465 ?hex }
  OPTIONAL { ?line wdt:P1671 ?ref }
  OPTIONAL { ?line rdfs:label ?lineLabelEn FILTER(lang(?lineLabelEn) = "en") }
  OPTIONAL { ?line rdfs:label ?lineLabelZh FILTER(lang(?lineLabelZh) = "zh") }
  OPTIONAL { ?line rdfs:label ?lineLabelJa FILTER(lang(?lineLabelJa) = "ja") }
}
"""


def get(url, data=None, timeout=90, tries=3):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, data=data, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:                                    # noqa: BLE001
            last = e
            time.sleep(2 + 3 * i)
    raise RuntimeError(f"{url}: {last}")


def lines_of(system):
    body = urllib.parse.urlencode({"query": QUERY % system, "format": "json"}).encode()
    doc = json.loads(get(SPARQL, data=body))
    out = {}
    for b in doc["results"]["bindings"]:
        g = lambda k: (b.get(k) or {}).get("value", "")          # noqa: E731
        osm = g("osm")
        if not osm.isdigit():
            continue
        ref = g("ref").strip()
        row = out.setdefault(osm, {"osm": int(osm), "ref": ref, "hex": g("hex").lower(),
                                   "en": g("lineLabelEn"), "zh": g("lineLabelZh"), "ja": g("lineLabelJa")})
        for k in ("ref", "hex", "en", "zh", "ja"):
            if not row.get(k):
                row[k] = {"ref": g("ref").strip(), "hex": g("hex").lower(), "en": g("lineLabelEn"),
                          "zh": g("lineLabelZh"), "ja": g("lineLabelJa")}[k]
    return out


def norm_colour(c, fallback):
    if c and c.startswith("#") and len(c) == 7:
        return c.upper()
    named = {"red": "#D6001C", "blue": "#0033A0", "green": "#00843D", "yellow": "#FFD100",
             "orange": "#F07F26", "purple": "#6A2C91", "brown": "#8B5A2B", "grey": "#808080",
             "gray": "#808080", "black": "#222222", "pink": "#F5A0C0"}
    if c and c.lower() in named:
        return named[c.lower()]
    if fallback and fallback.startswith("#"):
        return fallback.upper()
    return "#666666"


def pick_route(elements, want_ids):
    """The relation among `elements` that carries the most ordered stops."""
    best, best_n = None, -1
    for e in elements:
        if e["type"] != "relation" or e["id"] not in want_ids:
            continue
        stops = [m for m in e.get("members", []) if m["type"] == "node" and m.get("role", "").startswith("stop")]
        if len(stops) > best_n:
            best, best_n = e, len(stops)
    return best


def stitch(ways, nodes, stop_order):
    """Chain the member ways into one polyline by shared node ids.

    Member order in these relations is not the track order (and one relation may hold
    two parallel tracks), so ways are joined end to end — exactly where they share a
    node — and the chains are then ordered by the stations they pass.
    """
    segs = []
    for w in ways:
        ids = [n for n in w.get("nodes", []) if n in nodes]
        if len(ids) >= 2:
            segs.append(ids)
    used = [False] * len(segs)
    chains = []
    for i in range(len(segs)):
        if used[i]:
            continue
        used[i] = True
        chain = list(segs[i])
        again = True
        while again:
            again = False
            for j, s in enumerate(segs):
                if used[j]:
                    continue
                if s[0] == chain[-1]:
                    chain += s[1:]
                elif s[-1] == chain[-1]:
                    chain += list(reversed(s))[1:]
                elif s[-1] == chain[0]:
                    chain = s[:-1] + chain
                elif s[0] == chain[0]:
                    chain = list(reversed(s))[:-1] + chain
                else:
                    continue
                used[j] = True
                again = True
        chains.append(chain)
    chains.sort(key=lambda c: min([stop_order.get(n, 10 ** 6) for n in c] or [10 ** 6]))
    line = []
    for ch in chains:
        pts = [[nodes[n]["lat"], nodes[n]["lon"]] for n in ch]
        if not line:
            line = pts
            continue
        d1 = (line[-1][0] - pts[0][0]) ** 2 + (line[-1][1] - pts[0][1]) ** 2
        d2 = (line[-1][0] - pts[-1][0]) ** 2 + (line[-1][1] - pts[-1][1]) ** 2
        line += pts if d1 <= d2 else list(reversed(pts))
    return line, len(chains)


def simplify(pts, tol=0.00028):
    """Douglas–Peucker on lon/lat (tol ≈ 30 m) so the page stays small."""
    if len(pts) < 3:
        return pts

    def dp(lo, hi, keep):
        x0, y0 = pts[lo]
        x1, y1 = pts[hi]
        dx, dy = x1 - x0, y1 - y0
        norm = (dx * dx + dy * dy) ** 0.5
        best, bi = -1.0, None
        for i in range(lo + 1, hi):
            px, py = pts[i]
            if norm == 0:
                dist = ((px - x0) ** 2 + (py - y0) ** 2) ** 0.5
            else:
                dist = abs(dy * px - dx * py + x1 * y0 - y1 * x0) / norm
            if dist > best:
                best, bi = dist, i
        if bi is not None and best > tol:
            keep.add(bi)
            dp(lo, bi, keep)
            dp(bi, hi, keep)

    keep = {0, len(pts) - 1}
    dp(0, len(pts) - 1, keep)
    return [pts[i] for i in sorted(keep)]


def fetch_city(key, cfg):
    lines = lines_of(cfg["system"])
    todo = [l for l in lines.values() if l["ref"] in cfg["refs"]]
    # a line without a ref in Wikidata (Pujiang) is not in the ref list: skip it
    todo.sort(key=lambda l: (len(l["ref"]), l["ref"]))
    out = []
    for ln in todo:
        print(f"  {key} line {ln['ref']:>2}  rel {ln['osm']}  {ln.get('en','')}", flush=True)
        try:
            doc = json.loads(get(OSM.format(ln["osm"])))
        except Exception as e:                                   # noqa: BLE001
            print(f"    ! {ln['osm']}: {e}", flush=True)
            continue
        els = doc["elements"]
        rel = [e for e in els if e["type"] == "relation" and e["id"] == ln["osm"]]
        if not rel:
            continue
        rel = rel[0]
        tags = rel.get("tags", {})
        kids = [m["ref"] for m in rel.get("members", []) if m["type"] == "relation"]
        routes = []
        for k in kids:
            try:
                kd = json.loads(get(OSM.format(k)))
            except Exception as e:                               # noqa: BLE001
                print(f"    ! child {k}: {e}", flush=True)
                continue
            for e in kd["elements"]:
                if e["type"] == "relation":
                    routes.append((e, {n["id"]: n for n in kd["elements"] if n["type"] == "node"},
                                   [w for w in kd["elements"] if w["type"] == "way"]))
        if not routes:                      # the relation is itself a single direction
            routes = [(rel, {n["id"]: n for n in els if n["type"] == "node"},
                       [w for w in els if w["type"] == "way"])]
        best = max(routes, key=lambda r: len([m for m in r[0]["members"] if m["type"] == "node"
                                              and m.get("role", "").startswith("stop")]))
        r, nodes, ways = best
        rtags = r.get("tags", {})
        members = r["members"]
        stops = []
        for m in members:
            if m["type"] == "node" and m.get("role", "").startswith("stop") and m["ref"] in nodes:
                n = nodes[m["ref"]]
                t = n.get("tags", {})
                stops.append({"id": m["ref"], "ll": [n["lat"], n["lon"]],
                              "n": t.get("name") or t.get("name:zh") or t.get("name:ja") or "",
                              "e": t.get("name:en", ""), "ja": t.get("name:ja", ""),
                              "ko": t.get("name:ko", ""), "h": t.get("name:ja-Hira", "")})
        # node tags for names live in the child document only; refetch tags from members we kept
        way_objs = [w for w in ways if w["id"] in {m["ref"] for m in members if m["type"] == "way"}]
        order = {s["id"]: i for i, s in enumerate(stops)}
        geom, nchains = stitch(way_objs, nodes, order)
        if len(geom) < 2:
            geom = [s["ll"] for s in stops]
        out.append({
            "ref": ln["ref"],
            "name": {"en": rtags.get("name:en") or tags.get("name:en") or ln.get("en", ""),
                     "zh": rtags.get("name:zh") or tags.get("name:zh") or ln.get("zh", ""),
                     "ja": rtags.get("name:ja") or tags.get("name:ja") or ln.get("ja", "")},
            "wikidata": rtags.get("wikidata") or tags.get("wikidata", ""),
            "colour": norm_colour(rtags.get("colour") or tags.get("colour"),
                                  "#" + (ln.get("hex") or "") if len(ln.get("hex") or "") == 6 else ""),
            "from": rtags.get("from", ""), "to": rtags.get("to", ""),
            "stops": stops,
            "geom": [[round(p[0], 5), round(p[1], 5)] for p in simplify(geom)],
            "chains": nchains,
        })
        time.sleep(0.6)
    os.makedirs(CACHE, exist_ok=True)
    with open(os.path.join(CACHE, key + ".json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    print(f"{key}: {len(out)} lines → scripts/metro/cache/{key}.json")


def main():
    want = sys.argv[1:] or list(CITIES)
    for key in want:
        print(f"== {key}")
        fetch_city(key, CITIES[key])


if __name__ == "__main__":
    main()
