#!/usr/bin/env python3
"""장소 상세 팝업의 사진 점검 — 2026-12-21 (대표(fallback) 사진 전면 제거 뒤).

동만 님의 지적 (2026-12-21)
  "해당 장소의 사진이 아닌 경우 사진 넣지 말아줘. 해당 장소가 어떤 곳인지 확인하려고
   사진을 넣은 건데 엉뚱한 장소의 사진을 넣으면 사진 생각하고 갔는데 없으면 안 되잖아.
   시안 근처 하얏트 호텔을 봤는데 전혀 엉뚱한 사진이 배치된 거 보고 물어본 거야."
  → 권역·테마 대표 사진(source == "fallback")을 전부 뺐다. 시안 하얏트 리젠시·그랜드
    하얏트에는 실제로는 다른 호텔(서안위징제국대호텔) 사진이 붙어 있었다.

규칙
  · 사진은 그 장소의 실제 사진(source == "1:1")만 보여 준다. 대표 사진·폴백 사진은 0장.
  · 1:1 사진이 없는 곳은 사진 자리에 엉뚱한 사진·빈 상자·깨진 이미지 대신
    '📷 등록된 실제 사진이 없습니다'(en '📷 No verified photo available yet') 자리 표시 상자만 보여 준다.
  · 사진 파일·출처·라이선스·원본 주소가 비어 있지 않다.
  · 미니앱은 80개 파일 제한 때문에 기존 1:1 83곳만 접촉판(sheet) 한 칸으로 보여 주고,
    나머지(접촉판 없는 1:1 포함)는 자리 표시 상자를 보여 준다.

확인하는 것
  ① 데이터: 중국 922곳 중 1:1 사진 405곳, 가고시마 1,008곳 중 1:1 사진 244곳.
     사진표에는 source == "1:1"만 있고, 파일이 있으며 출처·라이선스·원본 주소가 있다.
     사진 없는 곳에는 img 관련 필드가 없고, 사진 폴더에 1:1 외 파일이 남아 있지 않다.
  ② 한·영 페이지 390px·1280px: 1:1 사진 있는 곳은 img 실제 로드(complete && naturalWidth>0),
     출처 캡션 있음, 가로 넘침 0, 콘솔 에러 0
  ③ 사진 없는 곳(가고시마 다마테바코 온천, 시안 하얏트 리젠시·그랜드 하얏트·서안반점)은
     상세창 사진 자리에 '📷 등록된 실제 사진이 없습니다'(en 'No verified photo available yet')
     자리 표시 상자만 있고 장소 사진 img 는 없다 (시안 하얏트가 엉뚱한 사진을 보여 주던 회귀 방지)
  ④ 사진 요청이 실패하면 영역이 display:none 으로 숨는다
  ⑤ 통합 미니앱(오프라인): 접촉판 83곳은 상대 경로로 뜨고, 사진 없는 곳·접촉판 없는 1:1
     장소는 자리 표시 상자를 보여 준다 · 외부 요청 0
  ⑥ 검수용 스크린샷을 repo/reports/spot-photos/ 에 남긴다

    python3 tests/spot_photo_check.py
    python3 -m pytest tests/spot_photo_check.py
"""
from __future__ import annotations

import functools
import http.server
import json
import os
import socketserver
import sys
import threading
from pathlib import Path

os.environ["LD_LIBRARY_PATH"] = (
    "/workspace/.cache/chromium-sysroot/usr/lib/x86_64-linux-gnu:"
    "/workspace/.libs/usr/lib/x86_64-linux-gnu:" + os.environ.get("LD_LIBRARY_PATH", "")
)
from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT.parent
PORT = 8831
MINI_PORT = 8832
DATA = ROOT / "assets" / "hub" / "data"
SRC = ROOT / "assets" / "hub" / "src"
IMG = ROOT / "assets" / "hub" / "img" / "places" / "kg"
IMG_CN = ROOT / "assets" / "hub" / "img" / "places" / "cn"
MINI_IMG = WORK / "mini-apps" / "global-hub" / "img" / "places" / "kg"
SHOTS = ROOT / "reports" / "spot-photos"

N_JP, N_CN = 1008, 922
N_PHOTO_JP, N_PHOTO_CN = 244, 405

WITH_PHOTO = "senganen"        # 1:1 사진 있음 (센간엔 정원) · 미니앱 접촉판도 있음
NO_PHOTO = "tamatebako"        # 1:1 사진 없음 (예전 권역 대표 사진) → 사진 영역 없음
MINI_NO_SHEET = "bansei"       # 1:1 사진은 있지만 미니앱 접촉판은 없음 → 미니앱에서 사진 영역 없음
CN_PLACE = "bmy"               # 중국 명소 — 1:1 실사
CN_NO_PHOTO = ["xa-hyatt-regency", "xa-grand-hyatt", "xa-xianrestaurant"]  # 시안 하얏트 2곳 포함 — 사진 없음

fails: list[str] = []
checks = 0
notes: list[str] = []


def check(cond, msg):
    global checks
    checks += 1
    if not cond:
        fails.append(msg)
    return cond


def load(lang, country):
    return json.loads((DATA / f"{lang}-{country}.json").read_text(encoding="utf-8"))


# ---------------------------------------------------------------- ① data
def data_checks() -> None:
    ko = load("ko", "jp")
    en = load("en", "jp")
    photos = json.loads((SRC / "place_photos_jp.json").read_text(encoding="utf-8"))
    sheets = json.loads((SRC / "place_photo_sheets.json").read_text(encoding="utf-8"))
    ids = {p["id"] for p in ko["places"]}
    img_ko = {p["id"]: p for p in ko["places"] if p.get("img")}
    img_en = {p["id"]: p for p in en["places"] if p.get("img")}
    check(len(ko["places"]) == N_JP and len(en["places"]) == N_JP,
          f"[data] 가고시마 장소 수 ko={len(ko['places'])} en={len(en['places'])}")
    notes.append(f"[data] 가고시마 1:1 사진 {len(img_ko)}곳 / 전체 {len(ko['places'])}곳")

    # 사진표 — 1:1만, 폴백 0장
    check(len(photos) == N_PHOTO_JP, f"[data] 가고시마 사진표 {len(photos)}개(1:1 {N_PHOTO_JP}곳이어야 한다)")
    bad_src = sorted(k for k, v in photos.items() if v.get("source") != "1:1")
    check(not bad_src, f"[data] 1:1 아닌 사진이 남았다 {bad_src[:4]}")
    check(set(photos) <= ids, f"[data] 사진표에 없는 장소 id {sorted(set(photos) - ids)[:4]}")
    check(len(img_ko) == N_PHOTO_JP, f"[data] 가고시마 img 있는 곳 {len(img_ko)}곳(1:1 {N_PHOTO_JP}곳)")
    check(set(img_ko) == set(photos), f"[data] 가고시마 사진표와 img 목록 불일치 "
          f"{sorted(set(img_ko).symmetric_difference(set(photos)))[:4]}")
    check(set(img_en) == set(img_ko), "[data] 한·영 사진 목록 불일치")

    for pid, ph in photos.items():
        check(ph.get("file") == pid + ".jpg", f"[data] 사진 파일명 {pid} {ph.get('file')}")
        f = IMG / ph["file"]
        check(f.exists(), f"[data] 사진 파일 없음 {pid} {ph['file']}")
        check(f.exists() and f.stat().st_size > 8000, f"[data] 사진 파일이 너무 작다 {pid}")
        check(bool(ph.get("credit")), f"[data] 출처 없음 {pid}")
        check(bool(ph.get("license")), f"[data] 라이선스 없음 {pid}")
        check((ph.get("page") or "").startswith("https://commons.wikimedia.org/"),
              f"[data] 출처 주소 {pid} {ph.get('page')!r}")
        check((ph.get("alt_ko") or "").endswith("사진") and "대표" not in (ph.get("alt_ko") or ""),
              f"[data] 1:1 ko alt {pid} {ph.get('alt_ko')!r}")
        check((ph.get("alt_en") or "").endswith(" photo")
              and "representative" not in (ph.get("alt_en") or "").lower(),
              f"[data] 1:1 en alt {pid} {ph.get('alt_en')!r}")
        # v2.16.0 갤러리(1~5장): photos 배열이 있으면 첫 칸은 대표 1장과 같고, 전부 1:1 실사·파일 존재·출처 있음
        if "photos" in ph:
            gal = ph["photos"]
            check(isinstance(gal, list) and 2 <= len(gal) <= 5, f"[data] 갤러리 장수 {pid} {len(gal) if isinstance(gal, list) else gal}")
            check(gal[0].get("file") == ph["file"] and gal[0].get("page") == ph["page"],
                  f"[data] 갤러리 첫 칸이 대표 1장과 다르다 {pid}")
            for g in gal:
                check(g.get("source") == "1:1", f"[data] 갤러리 1:1 아님 {pid} {g.get('file')}")
                check((IMG / g["file"]).exists() and (IMG / g["file"]).stat().st_size > 8000,
                      f"[data] 갤러리 파일 없음/작음 {pid} {g.get('file')}")
                check(bool(g.get("credit")) and bool(g.get("license")), f"[data] 갤러리 출처 없음 {pid} {g.get('file')}")
                check((g.get("page") or "").startswith("https://commons.wikimedia.org/"),
                      f"[data] 갤러리 출처 주소 {pid} {g.get('file')}")
                check(bool(g.get("alt_ko")) and bool(g.get("alt_en")) and "대표" not in (g.get("alt_ko") or ""),
                      f"[data] 갤러리 alt {pid} {g.get('file')}")

    # 1:1 외의 사진 파일(예전 폴백)이 폴더에 남아 있지 않다 — 갤러리 추가 사진까지 포함해 모두 쓰이는 파일이어야 한다
    kg_files = {f.name for f in IMG.iterdir() if f.is_file()}
    want_kg = {ph["file"] for ph in photos.values()} | {g["file"] for ph in photos.values() for g in (ph.get("photos") or [])}
    check(kg_files == want_kg, f"[data] 가고시마 사진 폴더에 1:1 외 파일 {sorted(kg_files - want_kg)[:4]}")

    # 사진 없는 곳은 img 관련 필드가 아예 없다 (폴백을 다시 넣지 않는다)
    for lang, doc in (("ko", ko), ("en", en)):
        for p in doc["places"]:
            if p["id"] in photos:
                continue
            stray = [k for k in ("img", "imgCred", "imgSrc", "imgAlt") if p.get(k)]
            check(not stray, f"[data] {lang} 사진 없는 곳에 {stray} {p['id']}")
    for pid in (NO_PHOTO,):
        check(not next(p for p in ko["places"] if p["id"] == pid).get("img"),
              f"[data] 사진 없어야 하는 곳에 사진이 있다 {pid}")

    for pid, p in img_en.items():
        check(p["imgAlt"].endswith(" photo"), f"[data] 영문 alt {pid} {p['imgAlt']!r}")
        check(bool(p.get("imgCred")) and bool(p.get("imgSrc")), f"[data] 영문 출처 {pid}")
    for pid, p in img_ko.items():
        check(bool(p.get("imgCred")) and bool(p.get("imgAlt")), f"[data] 한글 출처 {pid}")
        check((p.get("imgSrc") or "").startswith("https://commons.wikimedia.org/"), f"[data] imgSrc {pid}")
        check(p["img"] == "/assets/hub/img/places/kg/" + pid + ".jpg", f"[data] 사진 경로 {pid} {p['img']}")
        check((IMG / os.path.basename(p["img"])).exists(), f"[data] 경로의 파일이 없다 {pid}")

    # 미니앱 접촉판 — 모두 1:1 사진에서만, 기존 83곳(10장)만
    check(set(sheets) <= set(photos), f"[data] 접촉판 배치표에 1:1 아닌 장소 {sorted(set(sheets) - set(photos))[:4]}")
    check(len(sheets) == 83, f"[data] 접촉판 배치표 {len(sheets)}곳(기존 83곳이어야 한다)")
    for pid, sh in sheets.items():
        p = MINI_IMG.parent / sh["sheet"]
        check(p.exists(), f"[data] 미니앱 폴더에 접촉판 없음 {pid} {sh['sheet']}")
        check(0 <= sh["col"] < sh["cols"] and 0 <= sh["row"] < sh["rows"], f"[data] 칸 좌표 {pid} {sh}")
    # 2026-12-27: 앱에 함께 올라가는 것은 페이지(index.html)와 백엔드(app.py)를 뺀
    # «폴더의 파일»(mini-app update 결과의 files 목록)이다 — 그 수가 80개 한도이고
    # 실제 갱신 결과도 «79 files from its folder» + backend 1개로 모두 올라갔다.
    mini_files = [f for f in WORK.joinpath("mini-apps/global-hub").rglob("*") if f.is_file()]
    nfiles = len([f for f in mini_files if f.name not in ("index.html", "app.py")])
    check(nfiles <= 80, f"[data] 미니앱 업로드 파일 {nfiles}개 — 앱은 80개까지만 올린다")
    notes.append(f"[data] 미니앱 폴더 {len(mini_files)}개 파일 중 업로드 {nfiles}개(접촉판 {len(set(s['sheet'] for s in sheets.values()))}장 포함)")

    # 중국 692곳 — 1:1 실사 308곳만, 대표 사진 0장
    photos_cn = json.loads((SRC / "place_photos_cn.json").read_text(encoding="utf-8"))
    check(len(photos_cn) == N_PHOTO_CN, f"[data] 중국 사진표 {len(photos_cn)}개(1:1 {N_PHOTO_CN}곳이어야 한다)")
    bad_cn = sorted(k for k, v in photos_cn.items() if v.get("source") != "1:1")
    check(not bad_cn, f"[data] 중국 1:1 아닌 사진이 남았다 {bad_cn[:4]}")
    for lang in ("ko", "en"):
        cn = load(lang, "cn")
        check(len(cn["places"]) == N_CN, f"[data] {lang} 중국 장소 {len(cn['places'])}곳")
        cn_img = {p["id"]: p for p in cn["places"] if p.get("img")}
        check(len(cn_img) == N_PHOTO_CN, f"[data] {lang} 중국 img 있는 곳 {len(cn_img)}곳(1:1 {N_PHOTO_CN}곳)")
        check(set(cn_img) == set(photos_cn), f"[data] {lang} 중국 사진표와 img 목록 불일치")
        for pid in CN_NO_PHOTO:
            p = next((x for x in cn["places"] if x["id"] == pid), None)
            check(p is not None, f"[data] {lang} 중국 장소 없음 {pid}")
            check(p is not None and not any(p.get(k) for k in ("img", "imgCred", "imgSrc", "imgAlt")),
                  f"[data] {lang} 사진 없어야 하는 곳에 사진이 있다 {pid}")
        for p in cn["places"]:
            if p["id"] in photos_cn:
                check(p["img"] == "/assets/hub/img/places/cn/" + p["id"] + ".jpg",
                      f"[data] 중국 사진 경로 {p['id']} {p['img']}")
                check(bool(p.get("imgCred")), f"[data] 중국 imgCred 없음 {p['id']}")
                check(bool(p.get("imgAlt")), f"[data] 중국 imgAlt 없음 {p['id']}")
                check("대표" not in (p.get("imgAlt") or "") and "representative" not in (p.get("imgAlt") or "").lower(),
                      f"[data] 중국 imgAlt 대표 표시 {p['id']} {p.get('imgAlt')!r}")
                check((p.get("imgSrc") or "").startswith("https://commons.wikimedia.org/"),
                      f"[data] 중국 imgSrc {p['id']}")
                f = IMG_CN / (p["id"] + ".jpg")
                check(f.exists() and f.stat().st_size > 8000, f"[data] 중국 사진 파일 없음/작음 {p['id']}")
            else:
                stray = [k for k in ("img", "imgCred", "imgSrc", "imgAlt") if p.get(k)]
                check(not stray, f"[data] {lang} 중국 사진 없는 곳에 {stray} {p['id']}")
    for pid, ph in photos_cn.items():
        f = IMG_CN / ph["file"]
        check(f.exists(), f"[data] 중국 사진 파일 없음 {pid} {ph['file']}")
        check(f.exists() and f.stat().st_size > 8000, f"[data] 중국 사진 파일이 너무 작다 {pid}")
        check(bool(ph.get("credit")), f"[data] 중국 출처 없음 {pid}")
        check(bool(ph.get("license")), f"[data] 중국 라이선스 없음 {pid}")
        check((ph.get("page") or "").startswith("https://commons.wikimedia.org/"),
              f"[data] 중국 출처 주소 {pid} {ph.get('page')!r}")
        check((ph.get("alt_ko") or "").endswith("사진") and "대표" not in (ph.get("alt_ko") or ""),
              f"[data] 중국 1:1 ko alt {pid} {ph.get('alt_ko')!r}")
        check((ph.get("alt_en") or "").endswith(" photo")
              and "representative" not in (ph.get("alt_en") or "").lower(),
              f"[data] 중국 1:1 en alt {pid} {ph.get('alt_en')!r}")
        if "photos" in ph:
            gal = ph["photos"]
            check(isinstance(gal, list) and 2 <= len(gal) <= 5, f"[data] 중국 갤러리 장수 {pid} {len(gal) if isinstance(gal, list) else gal}")
            check(gal[0].get("file") == ph["file"] and gal[0].get("page") == ph["page"],
                  f"[data] 중국 갤러리 첫 칸이 대표 1장과 다르다 {pid}")
            for g in gal:
                check(g.get("source") == "1:1", f"[data] 중국 갤러리 1:1 아님 {pid} {g.get('file')}")
                check((IMG_CN / g["file"]).exists() and (IMG_CN / g["file"]).stat().st_size > 8000,
                      f"[data] 중국 갤러리 파일 없음/작음 {pid} {g.get('file')}")
                check(bool(g.get("credit")) and bool(g.get("license")), f"[data] 중국 갤러리 출처 없음 {pid} {g.get('file')}")
                check((g.get("page") or "").startswith("https://commons.wikimedia.org/"),
                      f"[data] 중국 갤러리 출처 주소 {pid} {g.get('file')}")
                check(bool(g.get("alt_ko")) and bool(g.get("alt_en")) and "대표" not in (g.get("alt_ko") or ""),
                      f"[data] 중국 갤러리 alt {pid} {g.get('file')}")
    cn_files = {f.name for f in IMG_CN.iterdir() if f.is_file()}
    want_cn = {ph["file"] for ph in photos_cn.values()} | {g["file"] for ph in photos_cn.values() for g in (ph.get("photos") or [])}
    check(cn_files == want_cn, f"[data] 중국 사진 폴더에 1:1 외 파일 {sorted(cn_files - want_cn)[:4]}")
    notes.append(f"[data] 한·영 사진 목록 일치 · 중국 1:1 사진 {len(photos_cn)}곳 / 전체 {N_CN}곳 · 대표 사진 0장")


# ---------------------------------------------------------------- page probes
PROBE = """() => {
  const dlg = document.getElementById('placeDlg');
  const fig = dlg.querySelector('.ph');
  const im = fig ? fig.querySelector('img') : null;
  return {
    open: dlg.open,
    title: (dlg.querySelector('h3') || {}).innerText || '',
    has: !!fig,
    shown: fig ? getComputedStyle(fig).display !== 'none' : false,
    src: im ? im.getAttribute('src') : '',
    loaded: im ? (im.complete && im.naturalWidth > 0) : false,
    nat: im ? im.naturalWidth : 0,
    alt: im ? im.getAttribute('alt') : '',
    cap: fig ? (fig.querySelector('figcaption') || {}).innerText || '' : '',
    empty: !!fig && fig.classList.contains('ph-empty'),
    emptyTxt: (dlg.querySelector('.ph-empty-box') || {}).innerText || '',
    placeImgs: dlg.querySelectorAll('img[src*="/places/"]').length,
    first: dlg.querySelector('.dlg-body').firstElementChild
             ? dlg.querySelector('.dlg-body').firstElementChild.className : '',
    pageOverflow: document.documentElement.scrollWidth - innerWidth,
    dlgOverflow: dlg.scrollWidth - dlg.clientWidth
  };
}"""


def close_place(page):
    page.evaluate("() => { const b = document.querySelector('#placeDlg [data-close]'); if (b) b.click(); }")
    page.wait_for_timeout(250)


def open_place(page, pid):
    page.evaluate("(id) => { const b = document.querySelector('[data-open=\\\"' + id + '\\\"]');"
                  " if (b) b.click(); }", pid)
    page.wait_for_timeout(500)


SPRITE_PROBE = """() => {
  const dlg = document.getElementById('placeDlg');
  const fig = dlg.querySelector('.ph');
  const sp = fig ? fig.querySelector('.ph-sprite') : null;
  const bg = sp ? getComputedStyle(sp).backgroundImage : '';
  const m = bg.match(/url\\(\"?([^\"\\)]+)\"?\\)/);
  const r = sp ? sp.getBoundingClientRect() : {width: 0, height: 0};
  return {
    open: dlg.open,
    has: !!fig,
    shown: fig ? getComputedStyle(fig).display !== 'none' : false,
    first: dlg.querySelector('.dlg-body').firstElementChild
             ? dlg.querySelector('.dlg-body').firstElementChild.className : '',
    sprite: !!sp,
    url: m ? m[1] : '',
    w: Math.round(r.width), h: Math.round(r.height),
    cap: fig ? (fig.querySelector('figcaption') || {}).innerText || '' : '',
    empty: !!fig && fig.classList.contains('ph-empty'),
    emptyTxt: (dlg.querySelector('.ph-empty-box') || {}).innerText || '',
    placeImgs: dlg.querySelectorAll('img[src*="/places/"]').length,
    pageOverflow: document.documentElement.scrollWidth - innerWidth,
    dlgOverflow: dlg.scrollWidth - dlg.clientWidth
  };
}"""


def run_page(b, base, tag, path, width, lang):
    ctx = b.new_context(viewport={"width": width, "height": 900})
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    page.goto(base + path, wait_until="load")
    page.wait_for_timeout(900)
    page.click("#tab-4")
    page.wait_for_timeout(300)

    # ② 사진 있는 곳 (1:1 실사)
    open_place(page, WITH_PHOTO)
    st = page.evaluate(PROBE)
    check(st["open"], f"[{tag}] 상세창이 안 열린다")
    check(st["has"], f"[{tag}] 사진 영역이 없다 ({WITH_PHOTO})")
    check(st["shown"], f"[{tag}] 사진 영역이 숨겨져 있다 ({WITH_PHOTO})")
    if check(st["loaded"], f"[{tag}] 사진이 실제로 안 떴다 ({WITH_PHOTO}) nw={st['nat']}"):
        notes.append(f"[{tag}] {WITH_PHOTO} 사진 {st['nat']}px 로드")
    check(bool(st["alt"]), f"[{tag}] alt 없음")
    check("대표" not in (st["alt"] or "") and "representative" not in (st["alt"] or "").lower(),
          f"[{tag}] 1:1 사진인데 alt에 대표 표시 {st['alt']!r}")
    check("Wikimedia" in st["cap"] or "·" in st["cap"], f"[{tag}] 출처 캡션 {st['cap']!r}")
    check("ph" in (st["first"] or "").split(), f"[{tag}] 사진이 본문 맨 위가 아니다 ({st['first']!r})")
    check(st["pageOverflow"] == 0, f"[{tag}] 페이지 가로 넘침 {st['pageOverflow']}")
    check(st["dlgOverflow"] == 0, f"[{tag}] 상세창 가로 넘침 {st['dlgOverflow']}")
    if width == 390:
        page.screenshot(path=str(SHOTS / f"kg-photo-390-{lang}.png"))
    else:
        page.screenshot(path=str(SHOTS / f"kg-photo-1280-{lang}.png"))
    close_place(page)

    # ③ 1:1 사진이 없는 곳 — 엉뚱한 사진 대신 '등록된 실제 사진이 없습니다' 자리 표시 상자만
    open_place(page, NO_PHOTO)
    st2 = page.evaluate(PROBE)
    check(st2["open"], f"[{tag}] 사진 없는 곳 상세창이 안 열린다 ({NO_PHOTO})")
    check(st2["has"] and st2["shown"], f"[{tag}] 사진 없는 곳에 사진 자리 표시 상자가 없다 ({NO_PHOTO})")
    check(st2["empty"], f"[{tag}] 사진 없는 곳이 자리 표시 상자가 아니다 ({NO_PHOTO})")
    check(st2["placeImgs"] == 0, f"[{tag}] 사진 없는 곳에 장소 사진 img 가 있다 ({NO_PHOTO})")
    want = "등록된 실제 사진이 없습니다" if lang == "ko" else "No verified photo available yet"
    check(want in (st2["emptyTxt"] or ""), f"[{tag}] 자리 표시 문구 {st2['emptyTxt']!r}")
    check("📷" in (st2["emptyTxt"] or ""), f"[{tag}] 자리 표시 아이콘 {st2['emptyTxt']!r}")
    check("ph" in (st2["first"] or "").split(), f"[{tag}] 사진 자리 표시가 본문 맨 위가 아니다 ({st2['first']!r})")
    check(st2["pageOverflow"] == 0 and st2["dlgOverflow"] == 0, f"[{tag}] 사진 없는 곳 넘침")
    if width == 390:
        page.screenshot(path=str(SHOTS / f"kg-nophoto-390-{lang}.png"))
    close_place(page)

    # ④ 사진 요청이 실패하면 영역이 숨는다  (일부러 끊는 요청이라 콘솔 기록은 따로 둔다)
    before = len(errs)
    page.route("**/places/kg/**", lambda route: route.abort())
    open_place(page, WITH_PHOTO)
    page.wait_for_timeout(700)
    st3 = page.evaluate(PROBE)
    check(not st3["shown"], f"[{tag}] 사진 로드 실패인데 영역이 남았다 (shown={st3['shown']})")
    close_place(page)
    page.unroute("**/places/kg/**")
    del errs[before:]        # 내가 끊은 요청의 실패 기록은 페이지의 에러가 아니다

    if errs:
        fails.append(f"[{tag}] 콘솔 에러 {errs[:3]}")
    ctx.close()


def run_cn(b, base, tag, width):
    ctx = b.new_context(viewport={"width": width, "height": 900})
    page = ctx.new_page()
    errs: list[str] = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    page.goto(base + "/apps/global/", wait_until="load")
    page.wait_for_timeout(900)
    page.click("#tab-4")
    page.wait_for_timeout(300)

    # 1:1 실사가 있는 곳 — 사진이 실제로 뜬다
    open_place(page, CN_PLACE)
    st = page.evaluate(PROBE)
    check(st["open"], f"[{tag}] 중국 상세창이 안 열린다")
    check(st["has"], f"[{tag}] 중국 상세창에 사진 영역이 없다")
    check(st["shown"], f"[{tag}] 중국 상세창 사진 영역이 숨겨져 있다")
    if check(st["loaded"], f"[{tag}] 중국 사진이 실제로 안 떴다 ({CN_PLACE}) nw={st['nat']}"):
        notes.append(f"[{tag}] {CN_PLACE} 사진 {st['nat']}px 로드")
    check("ph" in (st["first"] or "").split(), f"[{tag}] 중국 사진이 본문 맨 위가 아니다 ({st['first']!r})")
    check(("Wikimedia" in st["cap"]) or ("·" in st["cap"]), f"[{tag}] 중국 출처 캡션 {st['cap']!r}")
    check("대표" not in (st["alt"] or "") and "representative" not in (st["alt"] or "").lower(),
          f"[{tag}] 중국 1:1 사진인데 alt에 대표 표시 {st['alt']!r}")
    check(st["pageOverflow"] == 0 and st["dlgOverflow"] == 0, f"[{tag}] 중국 상세창 가로 넘침")
    if width == 390:
        page.screenshot(path=str(SHOTS / "cn-photo-390.png"))
    close_place(page)

    # 사진 없는 곳 — 시안 하얏트 리젠시·그랜드 하얏트(엉뚱한 호텔 사진을 보여 주던 곳) 등
    for pid in CN_NO_PHOTO:
        open_place(page, pid)
        st2 = page.evaluate(PROBE)
        check(st2["open"], f"[{tag}] 중국 사진 없는 곳 상세창이 안 열린다 ({pid})")
        check(st2["has"] and st2["shown"], f"[{tag}] 중국 사진 없는 곳에 사진 자리 표시 상자가 없다 ({pid})")
        check(st2["empty"], f"[{tag}] 중국 사진 없는 곳이 자리 표시 상자가 아니다 ({pid})")
        check(st2["placeImgs"] == 0, f"[{tag}] 중국 사진 없는 곳에 장소 사진 img 가 있다 ({pid})")
        check("등록된 실제 사진이 없습니다" in (st2["emptyTxt"] or ""),
              f"[{tag}] 중국 자리 표시 문구 {st2['emptyTxt']!r}")
        check("ph" in (st2["first"] or "").split(), f"[{tag}] 중국 사진 자리 표시가 본문 맨 위가 아니다 ({pid}, {st2['first']!r})")
        check(st2["pageOverflow"] == 0 and st2["dlgOverflow"] == 0, f"[{tag}] 중국 사진 없는 곳 넘침 ({pid})")
        if width == 390 and pid == CN_NO_PHOTO[0]:
            page.screenshot(path=str(SHOTS / "cn-nophoto-390.png"))
        close_place(page)
    if errs:
        fails.append(f"[{tag}] 콘솔 에러 {errs[:3]}")
    ctx.close()


def run_mini(b):
    ctx = b.new_context(viewport={"width": 390, "height": 844})
    page = ctx.new_page()
    errs: list[str] = []
    outside: list[str] = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)

    def route_all(r):
        u = r.request.url
        if u.startswith("http://127.0.0.1:") or u.startswith("data:") or u.startswith("blob:"):
            r.continue_()
        else:
            outside.append(u)
            r.abort()

    page.route("**/*", route_all)
    page.goto(f"http://127.0.0.1:{MINI_PORT}/mini-apps/global-hub/index.html", wait_until="load")
    page.wait_for_timeout(1000)
    page.click('.fn-country[data-country="jp"]')
    page.wait_for_timeout(800)
    page.click("#tab-4")
    page.wait_for_timeout(300)
    open_place(page, WITH_PHOTO)
    st = page.evaluate(SPRITE_PROBE)
    check(st["open"], "[mini] 상세창이 안 열린다")
    check(st["has"], "[mini] 미니앱에 사진 영역이 없다")
    check(st["sprite"], f"[mini] 접촉판 사진 칸이 없다 ({st['first']!r})")
    check("/img/places/kg-" in st["url"], f"[mini] 사진 경로가 상대 경로가 아니다 {st['url']!r}")
    check(st["w"] > 200 and st["h"] > 120, f"[mini] 사진 칸 크기 {st['w']}x{st['h']}")
    # 접촉판 파일이 실제로 있는지 (앱 안 오프라인 서버에서 직접 확인)
    got = page.evaluate("""async (u) => { const r = await fetch(u); const b = await r.blob();
        return {s: r.status, n: b.size}; }""", st["url"])
    check(got["s"] == 200 and got["n"] > 20000, f"[mini] 접촉판 파일을 못 받는다 {got}")
    check(st["cap"].strip() != "", "[mini] 사진 출처 캡션이 없다")
    check(st["pageOverflow"] == 0 and st["dlgOverflow"] == 0, "[mini] 가로 넘침")
    page.screenshot(path=str(SHOTS / "mini-photo-390.png"))
    close_place(page)

    # 사진 없는 곳 (1:1 없음) → 자리 표시 상자만
    open_place(page, NO_PHOTO)
    st2 = page.evaluate(SPRITE_PROBE)
    check(st2["open"], f"[mini] 사진 없는 곳 상세창이 안 열린다 ({NO_PHOTO})")
    check(st2["has"] and st2["shown"] and not st2["sprite"],
          f"[mini] 사진 없는 곳이 자리 표시 상자가 아니다 ({NO_PHOTO})")
    check(st2["empty"] and "등록된 실제 사진이 없습니다" in (st2["emptyTxt"] or ""),
          f"[mini] 자리 표시 문구 {st2['emptyTxt']!r}")
    check(st2["placeImgs"] == 0, f"[mini] 사진 없는 곳에 장소 사진 img 가 있다 ({NO_PHOTO})")
    close_place(page)

    # 1:1 사진은 있지만 미니앱 접촉판은 없는 곳 → 미니앱에서는 자리 표시 상자
    open_place(page, MINI_NO_SHEET)
    st3 = page.evaluate(SPRITE_PROBE)
    check(st3["open"], f"[mini] 접촉판 없는 1:1 상세창이 안 열린다 ({MINI_NO_SHEET})")
    check(st3["has"] and st3["shown"] and not st3["sprite"],
          f"[mini] 접촉판 없는 1:1 장소가 자리 표시 상자가 아니다 ({MINI_NO_SHEET})")
    check(st3["empty"] and "등록된 실제 사진이 없습니다" in (st3["emptyTxt"] or ""),
          f"[mini] 접촉판 없는 1:1 자리 표시 문구 {st3['emptyTxt']!r}")
    close_place(page)

    check(not outside, f"[mini] 밖으로 나간 요청 {outside[:3]}")
    if errs:
        fails.append(f"[mini] 콘솔 에러 {errs[:3]}")
    notes.append(f"[mini] 접촉판 {st['url']} {got['n'] // 1024}KB · 칸 {st['w']}x{st['h']} · 외부 요청 0")
    ctx.close()


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def main() -> int:
    SHOTS.mkdir(parents=True, exist_ok=True)
    data_checks()
    socketserver.TCPServer.allow_reuse_address = True
    site = socketserver.ThreadingTCPServer(("127.0.0.1", PORT), functools.partial(Quiet, directory=str(ROOT)))
    mini = socketserver.ThreadingTCPServer(("127.0.0.1", MINI_PORT), functools.partial(Quiet, directory=str(WORK)))
    threading.Thread(target=site.serve_forever, daemon=True).start()
    threading.Thread(target=mini.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{PORT}"
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            for width in (390, 1280):
                run_page(b, base, f"ko/jp/{width}", "/apps/global/?c=jp", width, "ko")
                run_page(b, base, f"en/jp/{width}", "/en/apps/global/?c=jp", width, "en")
                run_cn(b, base, f"ko/cn/{width}", width)
            run_mini(b)
            b.close()
    finally:
        site.shutdown()
        mini.shutdown()

    for n in notes:
        print("· " + n)
    if fails:
        print(f"\n==== 실패 {len(fails)} / 확인 {checks} ====")
        for f in fails:
            print(" - " + f)
        return 1
    print(f"\n==== 장소 사진 검사 통과 — {checks}개 확인 ====")
    return 0


def test_spot_photo() -> None:
    assert main() == 0


if __name__ == "__main__":
    sys.exit(main())
