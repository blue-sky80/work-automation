#!/usr/bin/env python3
"""대문·앱 목록의 숫자와 허브 링크를 데이터에서 다시 계산해 맞춘다.

    python3 scripts/sync_front_pages.py            # 네 페이지(한·영 대문/앱 목록) 고치기
    python3 scripts/sync_front_pages.py --check     # 고치지 않고 어긋난 곳만 보고(0=맞음, 1=어긋남)

왜 필요한가
  2026-12-17 통합 전에는 `index.html`·`apps/index.html`이 "중국 365곳 · 가고시마 119곳 ·
  가이드 87편"처럼 사람이 손으로 적은 숫자를 들고 있었고, 데이터가 늘어날 때마다 실제 값과
  어긋났습니다(통합 시점 실제 값 372 / 1,000 / 1,372 / 91). 이 스크립트는
  `assets/hub/data/ko-{cn,jp}.json`을 유일한 출처로 삼아 그 자리들을 다시 씁니다.
  같은 값을 다시 쓰는 방식이라 여러 번 돌려도 결과가 같습니다(멱등).

무엇을 고치나
  1) 장소·가이드 수 — 중국 합계·도시별, 가고시마, 전체 합계, 가이드 합계·도시별
  2) 허브 링크 — /apps/china/…·/apps/japan/… → /apps/global/ (일본은 ?c=jp, 나머지 쿼리는 유지)
     가이드 목록·개별 가이드 주소는 그대로 둔다(색인된 주소라 옮기지 않는다).
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "assets" / "hub" / "data"
PAGES = [("ko", "index.html"), ("ko", "apps/index.html"), ("en", "en/index.html"), ("en", "en/apps/index.html")]
CITY_KEYS = ["xian", "sh", "qd", "yt", "bj", "cd", "cq", "hz",
             "baoji", "weinan", "yanan", "hanzhong", "yulin", "xianyang", "tongchuan", "shangluo"]
CITY_MARK = {"xian": "r=xian", "sh": "r=sh", "qd": "r=qd", "yt": "r=yt", "bj": "r=bj", "cd": "r=cd", "cq": "r=cq", "hz": "r=hz",
             "baoji": "r=baoji", "weinan": "r=weinan", "yanan": "r=yanan", "hanzhong": "r=hanzhong", "yulin": "r=yulin",
             "xianyang": "r=xianyang", "tongchuan": "r=tongchuan", "shangluo": "r=shangluo", "kg": "kagoshima"}
NUM = r"[\d,]+"
# 2026-12-26: 5대 상위 카테고리 — key, 한국어, English, 지도 핀 기본 색 (build_hub_data.GROUPS 와 같은 값)
GROUPS = [("spot", "명소", "Attractions", "#2563EB"), ("food", "식당·카페", "Food & Cafe", "#EA580C"),
          ("shop", "쇼핑", "Shopping", "#9333EA"), ("stay", "숙소", "Stay", "#0D9488"),
          ("transit", "교통", "Transit", "#475569")]


def n(v: int) -> str:
    """1,000 처럼 세 자리마다 쉼표 (한국어·영어 같은 표기)."""
    return f"{v:,}"


def counts() -> dict:
    cn = json.loads((DATA / "ko-cn.json").read_text(encoding="utf-8"))
    jp = json.loads((DATA / "ko-jp.json").read_text(encoding="utf-8"))
    c = {"cn": len(cn["places"]), "jp": len(jp["places"]),
         "guides": len(cn["guides"]) + len(jp["guides"]),
         "cn_guides": len(cn["guides"]), "jp_guides": len(jp["guides"])}
    c["total"] = c["cn"] + c["jp"]
    c["group"] = {k: 0 for k, *_ in GROUPS}
    for p in cn["places"] + jp["places"]:
        if p.get("group") in c["group"]:
            c["group"][p["group"]] += 1
    for key in CITY_KEYS:
        c[key] = sum(1 for p in cn["places"] if p.get("city") == key)
        c[key + "_g"] = sum(1 for g in cn["guides"] if g.get("city") == key)
    c["kg"], c["kg_g"] = c["jp"], c["jp_guides"]
    return c


def city_of(text: str) -> str:
    """카드 안에서 지역 표시(?r=xian, kagoshima …)를 찾아 도시를 가린다."""
    for key, mark in CITY_MARK.items():
        if mark in text:
            return key
    return ""


# ---------------------------------------------------------------- 카드(도시별)
def fix_cards(text: str, c: dict, lang: str) -> str:
    """<div class="count">…</div> + 그 카드의 '가이드 N편' 링크를 도시별 값으로.

    어느 도시인지는 카드 아래 링크의 `?r=xian` 또는 `kagoshima` 표시로 알아낸다.
    """
    place_unit, guide_unit = ("곳", "편") if lang == "ko" else (" places", " guides")

    def one(m):
        block = m.group(0)
        # 카드 안의 링크(?r=xian … 또는 …/kagoshima/guides/)로 먼저 가리고,
        # 없을 때만 뒤쪽 글에서 찾는다 — 뒤 카드의 ?r= 링크에 잘못 이어 붙지 않게
        city = city_of(block) or city_of(block + text[m.end(): m.end() + 1200])
        if not city:
            return block
        out = re.sub(rf'(<span>){NUM}({place_unit}</span>)', lambda x: f"{x.group(1)}{n(c[city])}{x.group(2)}",
                     block, count=1)
        out = re.sub(rf'({guide_unit.rstrip()}(?:<!-- -->)? ?)(\d+)({guide_unit})$', r"\1", out)  # no-op guard
        out = re.sub(rf'(\D){NUM}({guide_unit}</span>)', lambda x: f"{x.group(1)}{c[city + '_g']}{x.group(2)}",
                     out, count=1)
        if lang == "ko":
            out = re.sub(rf'(가이드 ){NUM}({guide_unit}</a>)', lambda x: f"{x.group(1)}{c[city + '_g']}{x.group(2)}",
                         out, count=1)
        else:
            out = re.sub(rf'(>){NUM}({guide_unit}</a>)', lambda x: f"{x.group(1)}{c[city + '_g']}{x.group(2)}",
                         out, count=1)
        return out

    # 카운트 상자부터 그 카드의 가이드 링크까지를 한 덩어리로 본다
    pat = re.compile(rf'<div class="count">.*?{guide_unit}</a>', re.S)
    return pat.sub(one, text)


def fix_nums_rows(text: str, c: dict, lang: str) -> str:
    """대문 위쪽 두 카드의 '<span>N곳</span><span>가이드 M편</span>' 줄.

    2026-12-30(v2.11.0): 카드에 `data-region="cn"|"jp"` 를 달면 그 값으로 나라를 가린다.
    표시가 없으면 예전처럼 뒤쪽 문구(허브 열기)로 가린다.
    """
    if lang == "ko":
        pat = re.compile(r'<div class="nums"[^>]*><span>[\d,]+곳</span><span>가이드 [\d,]+편</span>')
        unit, gunit = "곳", "편"
    else:
        pat = re.compile(r'<div class="nums"[^>]*><span>[\d,]+ places</span><span>[\d,]+ guides</span>')
        unit, gunit = " places", " guides"

    def one(m):
        block = m.group(0)
        head = block[: block.index(">") + 1]
        region = re.search(r'data-region="(cn|jp)"', head)
        if region:
            city = region.group(1)
        else:
            # 이 두 카드는 도시가 아니라 나라를 가리킨다 — 바로 뒤 카드 문구(허브 열기)로 가른다
            near = text[m.end(): m.end() + 600]
            jp_card = ("가고시마 허브 열기" in near) or ("Open the Kagoshima hub" in near)
            city = "jp" if jp_card else "cn"
        places = c["jp"] if city == "jp" else c["cn"]
        guides = c["jp_guides"] if city == "jp" else c["cn_guides"]
        return head + (f'<span>{n(places)}{unit}</span><span>가이드 {guides}{gunit}</span>' \
            if lang == "ko" else \
            f'<span>{n(places)}{unit}</span><span>{guides}{gunit}</span>')

    return pat.sub(one, text)


# ---------------------------------------------------------------- 유형별 구성 줄
def fix_group_sum(text: str, c: dict, lang: str) -> str:
    """대문 합계 줄 바로 아래의 ‘유형별 구성 — 명소 ○ · 식당·카페 ○ · 쇼핑 ○ · 숙소 ○ · 교통 ○’ 줄을
    데이터(groups)에서 다시 쓴다. id가 붙은 줄만 건드리므로 다른 페이지는 그대로다."""
    pat = re.compile(r'<p class="sum gsum" id="group-sum">.*?</p>', re.S)

    def one(m):
        parts = []
        for k, ko, en, col in GROUPS:
            nm = ko if lang == "ko" else en.replace("&", "&amp;")
            parts.append(f'<span><i style="background:{col}"></i>{nm} <b>{n(c["group"][k])}</b></span>')
        head = "유형별 구성 — " if lang == "ko" else "By type — "
        tail = f' ({n(c["total"])}곳)' if lang == "ko" else f' ({n(c["total"])} places)'
        return f'<p class="sum gsum" id="group-sum">{head}' + " · ".join(parts) + tail + "</p>"

    return pat.sub(one, text)


# ---------------------------------------------------------------- 숫자 규칙
def rules_ko(c: dict) -> list:
    R = []
    add = R.append
    # 2026-12-30(v2.12.0) 16개 도시 리드 — "중국 16개 도시 913곳(시안 326 · … · 상뤄 2)과 가고시마 1,008곳 — 모두 1,921곳을"
    add((re.compile(rf"(중국 16개 도시 ){NUM}(곳</b>\(시안 ){NUM}( · 상하이 ){NUM}( · 칭다오 ){NUM}( · 옌타이 ){NUM}( · 베이징 ){NUM}( · 청두 ){NUM}( · 충칭 ){NUM}( · 항저우 ){NUM}( · 바오지 ){NUM}( · 웨이난 ){NUM}( · 옌안 ){NUM}( · 한중 ){NUM}( · 위린 ){NUM}( · 셴양 ){NUM}( · 퉁촨 ){NUM}( · 상뤄 ){NUM}(\)과 <b>가고시마 ){NUM}(곳</b> — 모두 <b>){NUM}(곳</b>을)"),
         lambda m: "".join([m.group(1), n(c["cn"]), m.group(2), n(c["xian"]),
                            m.group(3), n(c["sh"]), m.group(4), n(c["qd"]), m.group(5), n(c["yt"]),
                            m.group(6), n(c["bj"]), m.group(7), n(c["cd"]), m.group(8), n(c["cq"]),
                            m.group(9), n(c["hz"]), m.group(10), n(c["baoji"]), m.group(11), n(c["weinan"]),
                            m.group(12), n(c["yanan"]), m.group(13), n(c["hanzhong"]), m.group(14), n(c["yulin"]),
                            m.group(15), n(c["xianyang"]), m.group(16), n(c["tongchuan"]), m.group(17), n(c["shangluo"]),
                            m.group(18), n(c["jp"]), m.group(19), n(c["total"]), m.group(20)])))
    # 16개 도시 합계 — "중국 16개 도시 913곳" / "가고시마 1,008곳" / "모두 1,921곳" / "교통 <b>1,921곳</b>을 카테고리"
    add((re.compile(rf"(중국 16개 도시 ){NUM}(곳)"), lambda m: f"{m.group(1)}{n(c['cn'])}{m.group(2)}"))
    add((re.compile(rf"(중국 8개 도시 ){NUM}(곳)"), lambda m: f"{m.group(1)}{n(c['cn'])}{m.group(2)}"))
    add((re.compile(rf"(가고시마 ){NUM}(곳)"), lambda m: f"{m.group(1)}{n(c['jp'])}{m.group(2)}"))
    add((re.compile(rf"(모두 ){NUM}(곳)"), lambda m: f"{m.group(1)}{n(c['total'])}{m.group(2)}"))
    add((re.compile(rf"(교통 <b>){NUM}(곳</b>을 카테고리)"), lambda m: f"{m.group(1)}{n(c['total'])}{m.group(2)}"))
    # 도시별 가이드 — "중국 가이드 90편" / "가고시마 가이드 14편"
    add((re.compile(rf"(중국 가이드 ){NUM}(편)"), lambda m: f"{m.group(1)}{c['cn_guides']}{m.group(2)}"))
    add((re.compile(rf"(가고시마 가이드 ){NUM}(편)"), lambda m: f"{m.group(1)}{c['jp_guides']}{m.group(2)}"))
    # 제목·og:제목 — "중국 372곳 · 가고시마 1,000곳 · 가이드 91편"
    add((re.compile(rf"(중국 ){NUM}(곳 · 가고시마 ){NUM}(곳 · 가이드 ){NUM}(편)"),
         lambda m: f"{m.group(1)}{n(c['cn'])}{m.group(2)}{n(c['jp'])}{m.group(3)}{c['guides']}{m.group(4)}"))
    # 설명 — "시안 105곳·상하이 91곳·칭다오 87곳·옌타이 89곳·가고시마 1,000곳"
    add((re.compile(rf"(시안 ){NUM}(곳·상하이 ){NUM}(곳·칭다오 ){NUM}(곳·옌타이 ){NUM}(곳·가고시마 ){NUM}(곳)"),
         lambda m: "".join([m.group(1), n(c["xian"]), m.group(2), n(c["sh"]), m.group(3),
                            n(c["qd"]), m.group(4), n(c["yt"]), m.group(5), n(c["jp"]), m.group(6)])))
    # "모두 1,372곳을" / "1,372곳을 돈 계산" / "가이드 91편으로"
    add((re.compile(rf"(모두 ){NUM}(곳을)"), lambda m: f"{m.group(1)}{n(c['total'])}{m.group(2)}"))
    add((re.compile(rf"(가이드 ){NUM}(편으로)"), lambda m: f"{m.group(1)}{c['guides']}{m.group(2)}"))
    add((re.compile(rf"{NUM}(곳을 돈 계산)"), lambda m: f"{n(c['total'])}{m.group(1)}"))
    # 트위터 — "시안 105 · 상하이 91 · 칭다오 87 · 옌타이 89 · 가고시마 1,000곳 · 가이드 91편"
    add((re.compile(rf"(시안 ){NUM}( · 상하이 ){NUM}( · 칭다오 ){NUM}( · 옌타이 ){NUM}( · 가고시마 ){NUM}(곳 · 가이드 ){NUM}(편)"),
         lambda m: "".join([m.group(1), n(c["xian"]), m.group(2), n(c["sh"]), m.group(3), n(c["qd"]),
                            m.group(4), n(c["yt"]), m.group(5), n(c["jp"]), m.group(6),
                            str(c["guides"]), m.group(7)])))
    # 리드 — "<b>중국 372곳</b>(시안 105·상하이 91·칭다오 87·옌타이 89)과 <b>가고시마 1,000곳</b> — 모두 <b>1,372곳</b>을"
    add((re.compile(rf"(<b>중국 ){NUM}(곳</b>\(시안 ){NUM}(·상하이 ){NUM}(·칭다오 ){NUM}(·옌타이 ){NUM}(\)과 <b>가고시마 ){NUM}(곳</b> — 모두 <b>){NUM}(곳</b>을)"),
         lambda m: "".join([m.group(1), n(c["cn"]), m.group(2), n(c["xian"]), m.group(3), n(c["sh"]),
                            m.group(4), n(c["qd"]), m.group(5), n(c["yt"]), m.group(6), n(c["jp"]),
                            m.group(7), n(c["total"]), m.group(8)])))
    add((re.compile(rf"(\(모두 ){NUM}(곳\))"), lambda m: f"{m.group(1)}{n(c['total'])}{m.group(2)}"))
    add((re.compile(rf"(현지 실전 가이드 ){NUM}(편\")"), lambda m: f"{m.group(1)}{c['guides']}{m.group(2)}"))
    # "현지 가이드 91편"(리드·JSON-LD) · "가이드 91편 전체"(푸터)
    add((re.compile(rf"(현지 가이드 ){NUM}(편)"), lambda m: f"{m.group(1)}{c['guides']}{m.group(2)}"))
    add((re.compile(rf"(가이드 ){NUM}(편 전체)"), lambda m: f"{m.group(1)}{c['guides']}{m.group(2)}"))
    # 절 제목 두 개
    add((re.compile(rf"(현지 실전 가이드 ){NUM}(편 <em>){NUM}( GUIDES</em>)"),
         lambda m: f"{m.group(1)}{c['guides']}{m.group(2)}{c['guides']}{m.group(3)}"))
    add((re.compile(rf"{NUM}(곳을 4가지 기준으로 찾기 <em>){NUM}( SPOTS</em>)"),
         lambda m: f"{n(c['total'])}{m.group(1)}{n(c['total'])}{m.group(2)}"))
    # "<b>가이드 91편</b>(시안 34 · 상하이 13 · 칭다오 15 · 옌타이 15 · 가고시마 14)"
    add((re.compile(rf"(<b>가이드 ){NUM}(편</b>\(시안 ){NUM}( · 상하이 ){NUM}( · 칭다오 ){NUM}( · 옌타이 ){NUM}( · 가고시마 ){NUM}(\))"),
         lambda m: "".join([m.group(1), str(c["guides"]), m.group(2), str(c["xian_g"]), m.group(3),
                            str(c["sh_g"]), m.group(4), str(c["qd_g"]), m.group(5), str(c["yt_g"]),
                            m.group(6), str(c["jp_guides"]), m.group(7)])))
    # 합계 줄 — "<b>1,372곳 = 시안 105 + 상하이 91 + 칭다오 87 + 옌타이 89 + 가고시마 1,000</b>, 가이드 <b>91편</b>"
    add((re.compile(rf"(<b>){NUM}(곳 = 시안 ){NUM}( \+ 상하이 ){NUM}( \+ 칭다오 ){NUM}( \+ 옌타이 ){NUM}( \+ 가고시마 ){NUM}(</b>, 가이드 <b>){NUM}(편</b>)"),
         lambda m: "".join([m.group(1), n(c["total"]), m.group(2), n(c["xian"]), m.group(3), n(c["sh"]),
                            m.group(4), n(c["qd"]), m.group(5), n(c["yt"]), m.group(6), n(c["jp"]),
                            m.group(7), str(c["guides"]), m.group(8)])))
    # 소개 문단 — "시안·상하이·칭다오·옌타이·가고시마 1,372곳을"
    add((re.compile(rf"(시안·상하이·칭다오·옌타이·가고시마 ){NUM}(곳을)"),
         lambda m: f"{m.group(1)}{n(c['total'])}{m.group(2)}"))
    # 카드의 SPOTS 표기 — 첫 카드는 중국, 둘째 카드는 가고시마
    idx = {"i": 0}

    def spots(m):
        i = idx["i"]
        idx["i"] += 1
        return f'<span class="en" style="font-size:9.5px">{n(c["cn"] if i % 2 == 0 else c["jp"])} SPOTS</span>'

    add((re.compile(r'<span class="en" style="font-size:9.5px">[\d,]+ SPOTS</span>'), spots))
    return R


def rules_en(c: dict) -> list:
    R = []
    add = R.append
    # 2026-12-30(v2.12.0) 16개 도시 리드 — "<b>913 places across sixteen Chinese cities</b> (Xi'an 326 · … · Shangluo 2) and <b>1,008 in Kagoshima</b> — all <b>1,921</b>"
    add((re.compile(rf"(<b>){NUM}( places across sixteen Chinese cities</b> \(Xi'an ){NUM}( · Shanghai ){NUM}( · Qingdao ){NUM}( · Yantai ){NUM}( · Beijing ){NUM}( · Chengdu ){NUM}( · Chongqing ){NUM}( · Hangzhou ){NUM}( · Baoji ){NUM}( · Weinan ){NUM}( · Yan'an ){NUM}( · Hanzhong ){NUM}( · Yulin ){NUM}( · Xianyang ){NUM}( · Tongchuan ){NUM}( · Shangluo ){NUM}(\) and <b>){NUM}( in Kagoshima</b> — all <b>){NUM}(</b>)"),
         lambda m: "".join([m.group(1), n(c["cn"]), m.group(2), n(c["xian"]),
                            m.group(3), n(c["sh"]), m.group(4), n(c["qd"]), m.group(5), n(c["yt"]),
                            m.group(6), n(c["bj"]), m.group(7), n(c["cd"]), m.group(8), n(c["cq"]),
                            m.group(9), n(c["hz"]), m.group(10), n(c["baoji"]), m.group(11), n(c["weinan"]),
                            m.group(12), n(c["yanan"]), m.group(13), n(c["hanzhong"]), m.group(14), n(c["yulin"]),
                            m.group(15), n(c["xianyang"]), m.group(16), n(c["tongchuan"]), m.group(17), n(c["shangluo"]),
                            m.group(18), n(c["jp"]), m.group(19), n(c["total"]), m.group(20)])))
    # 16개 도시 합계 — "all 913 places across sixteen" / "—— 913 places across sixteen Chinese cities and 1,008 in Kagoshima, 1,921 in all, and 104 field guides"
    add((re.compile(rf"(all ){NUM}( places across sixteen)"), lambda m: f"{m.group(1)}{n(c['cn'])}{m.group(2)}"))
    add((re.compile(rf"(— ){NUM}( places across sixteen Chinese cities and ){NUM}( in Kagoshima, ){NUM}( in all, and ){NUM}( field guides)"),
         lambda m: f"{m.group(1)}{n(c['cn'])}{m.group(2)}{n(c['jp'])}{m.group(3)}{n(c['total'])}{m.group(4)}{c['guides']}{m.group(5)}"))
    add((re.compile(rf"(all ){NUM}( places across eight)"), lambda m: f"{m.group(1)}{n(c['cn'])}{m.group(2)}"))
    add((re.compile(rf"(— ){NUM}( places across eight Chinese cities and ){NUM}( in Kagoshima, ){NUM}( in all, and ){NUM}( field guides)"),
         lambda m: f"{m.group(1)}{n(c['cn'])}{m.group(2)}{n(c['jp'])}{m.group(3)}{n(c['total'])}{m.group(4)}{c['guides']}{m.group(5)}"))
    add((re.compile(rf"(Browse <b>){NUM}( places</b> by)"), lambda m: f"{m.group(1)}{n(c['total'])}{m.group(2)}"))
    # 도시별 가이드 — "China's 90 guides" / "Kagoshima's 14 guides" · twitter "· Kagoshima 1,008 places"
    add((re.compile(rf"(China's ){NUM}( guides)"), lambda m: f"{m.group(1)}{c['cn_guides']}{m.group(2)}"))
    add((re.compile(rf"(Kagoshima's ){NUM}( guides)"), lambda m: f"{m.group(1)}{c['jp_guides']}{m.group(2)}"))
    add((re.compile(rf"(· Kagoshima ){NUM}( places)"), lambda m: f"{m.group(1)}{n(c['jp'])}{m.group(2)}"))
    # "104 field guides" — 대문에서 이 단위가 붙는 숫자는 전체 가이드 수뿐이다
    add((re.compile(rf"{NUM}( field guides)"), lambda m: f"{c['guides']}{m.group(1)}"))
    # 제목·og:제목 — "China 372 places (…) · Kagoshima 1,000 · 91 guides" / "(4 cities)"
    add((re.compile(rf"(China ){NUM}( places)"), lambda m: f"{m.group(1)}{n(c['cn'])}{m.group(2)}"))
    add((re.compile(rf"(· Kagoshima ){NUM}( · ){NUM}( guides)"),
         lambda m: f"{m.group(1)}{n(c['jp'])}{m.group(2)}{c['guides']}{m.group(3)}"))
    add((re.compile(rf"(· Kagoshima ){NUM}(?=[<\/\"])"), lambda m: f"{m.group(1)}{n(c['jp'])}"))
    # 설명 — "1,372 places across Xi'an (105), Shanghai (91), Qingdao (87), Yantai (89) and Kagoshima (1,000)"
    add((re.compile(rf"{NUM}( places across Xi'an \(){NUM}(\))"),
         lambda m: f"{n(c['total'])}{m.group(1)}{n(c['xian'])}{m.group(2)}"))
    add((re.compile(rf"(, Shanghai \(){NUM}(\))"), lambda m: f"{m.group(1)}{n(c['sh'])}{m.group(2)}"))
    add((re.compile(rf"(, Qingdao \(){NUM}(\))"), lambda m: f"{m.group(1)}{n(c['qd'])}{m.group(2)}"))
    add((re.compile(rf"(, Yantai \(){NUM}(\))"), lambda m: f"{m.group(1)}{n(c['yt'])}{m.group(2)}"))
    add((re.compile(rf"(and Kagoshima \(){NUM}(\))"), lambda m: f"{m.group(1)}{n(c['jp'])}{m.group(2)}"))
    add((re.compile(rf"{NUM}( places in Xi'an \({NUM}\), Shanghai \({NUM}\), Qingdao \({NUM}\), Yantai \({NUM}\) and Kagoshima \({NUM}\))"),
         lambda m: (f"{n(c['total'])} places in Xi'an ({n(c['xian'])}), Shanghai ({n(c['sh'])}), "
                    f"Qingdao ({n(c['qd'])}), Yantai ({n(c['yt'])}) and Kagoshima ({n(c['jp'])})")))
    add((re.compile(rf"(and ){NUM}( field guides)"), lambda m: f"{m.group(1)}{c['guides']}{m.group(2)}"))
    add((re.compile(rf"{NUM}( places linked into)"), lambda m: f"{n(c['total'])}{m.group(1)}"))
    add((re.compile(rf"(strings ){NUM}( places)"), lambda m: f"{m.group(1)}{n(c['total'])}{m.group(2)}"))
    # 리드 — "<b>372 places in Xi'an, Shanghai, Qingdao and Yantai</b> and <b>1,000 in Kagoshima</b> — all <b>1,372</b>"
    add((re.compile(rf"(<b>){NUM}( places in Xi'an, Shanghai, Qingdao and Yantai</b> and <b>){NUM}( in Kagoshima</b> — all <b>){NUM}(</b>)"),
         lambda m: f"{m.group(1)}{n(c['cn'])}{m.group(2)}{n(c['jp'])}{m.group(3)}{n(c['total'])}{m.group(4)}"))
    # 트위터 — "Xi'an 105 · Shanghai 91 · Qingdao 87 · Yantai 89 · Kagoshima 1,000 places · 91 guides"
    add((re.compile(rf"(Xi'an ){NUM}( · Shanghai ){NUM}( · Qingdao ){NUM}( · Yantai ){NUM}( · Kagoshima ){NUM}( places · ){NUM}( guides)"),
         lambda m: "".join([m.group(1), n(c["xian"]), m.group(2), n(c["sh"]), m.group(3), n(c["qd"]),
                            m.group(4), n(c["yt"]), m.group(5), n(c["jp"]), m.group(6),
                            str(c["guides"]), m.group(7)])))
    # 절 제목
    add((re.compile(rf"{NUM}( places, four ways to browse <em>){NUM}( SPOTS</em>)"),
         lambda m: f"{n(c['total'])}{m.group(1)}{n(c['total'])}{m.group(2)}"))
    add((re.compile(rf"{NUM}( field guides <em>){NUM}( GUIDES</em>)"),
         lambda m: f"{c['guides']}{m.group(1)}{c['guides']}{m.group(2)}"))
    # "<b>91 guides</b> (Xi'an 34 · Shanghai 13 · Qingdao 15 · Yantai 15 · Kagoshima 14)"
    add((re.compile(rf"(<b>){NUM}( guides</b> \(Xi'an ){NUM}( · Shanghai ){NUM}( · Qingdao ){NUM}( · Yantai ){NUM}( · Kagoshima ){NUM}(\))"),
         lambda m: "".join([m.group(1), str(c["guides"]), m.group(2), str(c["xian_g"]), m.group(3),
                            str(c["sh_g"]), m.group(4), str(c["qd_g"]), m.group(5), str(c["yt_g"]),
                            m.group(6), str(c["jp_guides"]), m.group(7)])))
    # 합계 줄
    add((re.compile(rf"(<b>){NUM}( places = Xi'an ){NUM}( \+ Shanghai ){NUM}( \+ Qingdao ){NUM}( \+ Yantai ){NUM}( \+ Kagoshima ){NUM}(</b>, <b>){NUM}( guides</b>)"),
         lambda m: "".join([m.group(1), n(c["total"]), m.group(2), n(c["xian"]), m.group(3), n(c["sh"]),
                            m.group(4), n(c["qd"]), m.group(5), n(c["yt"]), m.group(6), n(c["jp"]),
                            m.group(7), str(c["guides"]), m.group(8)])))
    add((re.compile(rf"(All ){NUM}( guides)"), lambda m: f"{m.group(1)}{c['guides']}{m.group(2)}"))
    idx = {"i": 0}

    def spots(m):
        i = idx["i"]
        idx["i"] += 1
        return f'<span class="en" style="font-size:9.5px">{n(c["cn"] if i % 2 == 0 else c["jp"])} SPOTS</span>'

    add((re.compile(r'<span class="en" style="font-size:9.5px">[\d,]+ SPOTS</span>'), spots))
    return R


# ---------------------------------------------------------------- 허브 링크
HUB_LINK = re.compile(r'(href=")((?:\.\./)*)((?:/)?(?:en/)?apps/(?:china/xian-shanghai|japan/kagoshima)/)([^"]*)(")')


# JSON-LD 안의 절대 주소(hasPart 등)도 통합 주소로
ABS_HUB = re.compile(r'https://opennoteworks\.com/(en/)?apps/(china/xian-shanghai|japan/kagoshima)/"')


def fix_abs_hub(s: str) -> str:
    def repl(m):
        en, which = m.group(1) or "", m.group(2)
        base = f"https://opennoteworks.com/{en}apps/global/"
        return base + ('?c=jp"' if "japan" in which else '"')

    return ABS_HUB.sub(repl, s)


def fix_hub_links(s: str) -> str:
    def repl(m):
        pre, up, path, rest, post = m.groups()
        if rest.startswith(("guides/", "favicon", "apple-touch", "map/", "img/")):
            return m.group(0)          # 가이드 페이지·아이콘은 그대로 둔다
        jp = "japan/kagoshima" in path
        root = "/" if path.startswith("/") else ""
        new = up + root + ("en/" if "en/apps/" in path else "") + "apps/global/"
        if rest.startswith("?"):
            rest = ("?c=jp&amp;" + rest[1:]) if jp else rest
        elif jp:
            rest = "?c=jp"
        return pre + new + rest + post

    out = fix_abs_hub(HUB_LINK.sub(repl, s))
    # href 안의 & 는 &amp; 로 (HTML 유효성)
    return re.sub(r'(href="[^"]*apps/global/\?c=jp)&(?![a-z]+;)', r"\1&amp;", out)


def sync_page(path: Path, lang: str, c: dict, check: bool) -> list[str]:
    text = path.read_text(encoding="utf-8")
    new = fix_cards(text, c, lang)
    new = fix_nums_rows(new, c, lang)
    new = fix_group_sum(new, c, lang)
    # 대문에는 반대 언어의 JSON-LD 설명도 들어 있어, 두 언어 규칙을 모두 적용한다
    for pat, fn in rules_ko(c) + rules_en(c):
        new = pat.sub(fn, new)
    new = fix_hub_links(new)

    # 남은 수치가 실제 값 집합 밖이면 알린다(조용한 어긋남 방지)
    allowed = {n(c[k]) for k in ("cn", "jp", "total")}
    allowed |= {str(c[k]) for k in ("guides", "cn_guides", "jp_guides")}
    allowed |= {n(c[k]) for k in CITY_KEYS} | {str(c[k + "_g"]) for k in CITY_KEYS}
    problems = []
    for m in re.finditer(r"([\d,]{2,})\s*(곳|편|places|guides|SPOTS|GUIDES)", new):
        if m.group(1) not in allowed:
            a = max(0, m.start() - 40)
            problems.append(f"{path.name}: …{new[a:m.end() + 10].strip()}…")

    if not check and new != text:
        path.write_text(new, encoding="utf-8")
    return problems


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="고치지 않고 검사만")
    args = ap.parse_args(argv)
    c = counts()
    changed, problems = [], []
    for lang, rel in PAGES:
        p = ROOT / rel
        before = p.read_text(encoding="utf-8")
        problems += sync_page(p, lang, c, args.check)
        if p.read_text(encoding="utf-8") != before:
            changed.append(rel)
    print(f"숫자 출처: 중국 {c['cn']} · 가고시마 {c['jp']} · 합계 {c['total']} · 가이드 {c['guides']}"
          f"(중국 {c['cn_guides']}·일본 {c['jp_guides']})")
    print(f"시안 {c['xian']}({c['xian_g']}편) · 상하이 {c['sh']}({c['sh_g']}) · 칭다오 {c['qd']}({c['qd_g']})"
          f" · 옌타이 {c['yt']}({c['yt_g']}) · 베이징 {c['bj']} · 청두 {c['cd']} · 충칭 {c['cq']} · 항저우 {c['hz']}"
          f" · 바오지 {c['baoji']} · 웨이난 {c['weinan']} · 옌안 {c['yanan']} · 한중 {c['hanzhong']} · 위린 {c['yulin']} · 셴양 {c['xianyang']} · 퉁촨 {c['tongchuan']} · 상뤄 {c['shangluo']}"
          f" · 가고시마 {c['kg']}({c['kg_g']})")
    print("유형별 구성: " + " · ".join(f"{ko} {c['group'][k]}" for k, ko, en, col in GROUPS))
    print("고친 파일: " + ", ".join(changed) if changed else "고칠 곳 없음(이미 데이터와 일치)")
    if problems:
        print(f"\n확인 필요 {len(problems)}건 — 실제 값과 다른 수치가 남아 있습니다:")
        for p in problems:
            print("  - " + p)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
