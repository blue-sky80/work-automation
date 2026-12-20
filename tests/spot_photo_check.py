#!/usr/bin/env python3
"""장소 상세 팝업의 사진 점검 — 2026-12-16.

동만 님이 승인한 것
  · 상세 팝업(openPlace) 맨 위에 그 장소의 실제 사진
  · 가고시마 1,008곳도 2026-12-19에 1:1 실사·권역 대표 사진을 모두 채움
    (미니앱은 80개 파일 제한 때문에 기존 83곳만 접촉판으로 두고, 나머지는 사진 영역을 숨김)
  · 중국 525곳은 2026-12-19에 1:1 실사·도시 대표 사진을 모두 채움
  · 사진을 못 불러와도(onerror) 빈 상자를 남기지 않음
  · 한·영·중국·미니앱까지 같은 폼

확인하는 것
  ① 데이터: 가고시마 1,008곳·중국 525곳 모두 각자 {id}.jpg 사진 파일이 있고
     출처·라이선스·원본 주소가 비어 있지 않다 · 대표 사진은 alt에 '대표 사진'/'representative'
  ② 한·영 페이지 390px·1280px: 사진 있는 곳은 img 실제 로드(complete && naturalWidth>0),
     출처 캡션 있음, 가로 넘침 0, 콘솔 에러 0
  ③ 가고시마 권역 대표 사진(tamatebako)도 팝업에 실제로 뜨고 alt에 대표 사진 표시가 있다
  ④ 사진 요청이 실패하면 영역이 display:none 으로 숨는다
  ⑤ 중국 상세 팝업에도 사진(1:1 실사 + 대표 사진)이 실제로 뜨고 출처 캡션이 있다
  ⑥ 통합 미니앱(오프라인)에서 접촉판이 있는 곳은 상대 경로로 뜨고, 없는 곳은 영역이 없다 · 외부 요청 0
  ⑦ 검수용 스크린샷을 repo/reports/spot-photos/ 에 남긴다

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

WITH_PHOTO = "senganen"        # 1:1 사진 있음 (센간엔 정원) · 미니앱 접촉판도 있음
NO_PHOTO = "tamatebako"        # 웹은 권역 대표 사진 · 미니앱은 접촉판 없음(사진 영역 숨김)
CN_PLACE = "bmy"               # 중국 명소 — 1:1 실사
CN_FALLBACK = "xa-xianrestaurant"   # 중국 식당 — 도시 대표 음식 사진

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
    with_img = [p for p in ko["places"] if p.get("img")]
    check(len(ko["places"]) == 1008 and len(en["places"]) == 1008,
          f"[data] 가고시마 장소 수 ko={len(ko['places'])} en={len(en['places'])}")
    notes.append(f"[data] 가고시마 사진 {len(with_img)}곳 / 전체 {len(ko['places'])}곳")
    check(len(with_img) == 1008, f"[data] 가고시마에 사진 없는 곳이 있다 ({len(with_img)}/1008)")
    check(len(photos) == 1008, f"[data] 사진표 {len(photos)}개")
    check(set(photos) == ids, f"[data] 사진표 id 불일치 {sorted(ids.symmetric_difference(set(photos)))[:4]}")
    for pid, ph in photos.items():
        f = IMG / ph["file"]
        check(f.exists(), f"[data] 사진 파일 없음 {pid} {ph['file']}")
        check(f.exists() and f.stat().st_size > 8000, f"[data] 사진 파일이 너무 작다 {pid}")
        check(bool(ph.get("credit")), f"[data] 출처 없음 {pid}")
        check(bool(ph.get("license")), f"[data] 라이선스 없음 {pid}")
        check((ph.get("page") or "").startswith("https://commons.wikimedia.org/"),
              f"[data] 출처 주소 {pid} {ph.get('page')!r}")
        if ph.get("source") == "fallback":
            check("대표 사진" in (ph.get("alt_ko") or ""), f"[data] 대표 사진 ko alt {pid} {ph.get('alt_ko')!r}")
            check("representative" in (ph.get("alt_en") or "").lower(), f"[data] 대표 사진 en alt {pid} {ph.get('alt_en')!r}")
    n11_jp = sum(1 for v in photos.values() if v.get("source") == "1:1")
    notes.append(f"[data] 가고시마 1,008곳 사진(1:1 {n11_jp} · 권역 대표 {1008 - n11_jp})")
    # 미니앱은 폴더 파일 80개 제한 — 기존 83곳만 9칸짜리 접촉판 한 칸을 잘라 쓴다
    check(set(sheets) <= ids, f"[data] 접촉판 배치표에 없는 장소 id {sorted(set(sheets) - ids)[:4]}")
    check(len(sheets) == 83, f"[data] 접촉판 배치표 {len(sheets)}곳(기존 83곳이어야 한다)")
    for pid, sh in sheets.items():
        p = MINI_IMG.parent / sh["sheet"]
        check(p.exists(), f"[data] 미니앱 폴더에 접촉판 없음 {pid} {sh['sheet']}")
        check(0 <= sh["col"] < sh["cols"] and 0 <= sh["row"] < sh["rows"], f"[data] 칸 좌표 {pid} {sh}")
    nfiles = len([f for f in WORK.joinpath("mini-apps/global-hub").rglob("*") if f.is_file()])
    check(nfiles <= 80, f"[data] 미니앱 폴더 파일 {nfiles}개 — 앱은 80개까지만 올린다")
    notes.append(f"[data] 미니앱 폴더 {nfiles}개 파일(접촉판 {len(set(s['sheet'] for s in sheets.values()))}장 포함)")
    for p in ko["places"]:
        check(bool(p.get("img")), f"[data] 사진 없음 {p['id']}")
        if p.get("img"):
            check(p["img"] == "/assets/hub/img/places/kg/" + p["id"] + ".jpg",
                  f"[data] 사진 경로 {p['id']} {p['img']}")
            check(bool(p.get("imgCred")), f"[data] imgCred 없음 {p['id']}")
            check(bool(p.get("imgAlt")), f"[data] imgAlt 없음 {p['id']}")
            check((p.get("imgSrc") or "").startswith("https://commons.wikimedia.org/"), f"[data] imgSrc {p['id']}")
            check((IMG / os.path.basename(p["img"])).exists(), f"[data] 경로의 파일이 없다 {p['id']}")
    en_img = {p["id"]: p for p in en["places"] if p.get("img")}
    check(set(en_img) == {p["id"] for p in with_img} and len(en_img) == 1008, "[data] 한·영 사진 목록 불일치")
    for pid, p in en_img.items():
        check(p["imgAlt"].endswith(" photo"), f"[data] 영문 alt {pid} {p['imgAlt']!r}")
        check(bool(p.get("imgCred")) and bool(p.get("imgSrc")), f"[data] 영문 출처 {pid}")
    # 중국 525곳 — 모두 사진이 있고(1:1 실사 + 도시·카테고리 대표 사진), 파일·출처가 갖춰져 있다
    photos_cn = json.loads((SRC / "place_photos_cn.json").read_text(encoding="utf-8"))
    for lang in ("ko", "en"):
        cn = load(lang, "cn")
        check(len(cn["places"]) == 525, f"[data] {lang} 중국 장소 {len(cn['places'])}곳")
        check(all(p.get("img") for p in cn["places"]), f"[data] {lang} 중국에 사진 없는 곳이 있다")
        for p in cn["places"]:
            check(p["img"] == "/assets/hub/img/places/cn/" + p["id"] + ".jpg", f"[data] 중국 사진 경로 {p['id']} {p['img']}")
            check(bool(p.get("imgCred")), f"[data] 중국 imgCred 없음 {p['id']}")
            check(bool(p.get("imgAlt")), f"[data] 중국 imgAlt 없음 {p['id']}")
            check((p.get("imgSrc") or "").startswith("https://commons.wikimedia.org/"), f"[data] 중국 imgSrc {p['id']}")
            f = IMG_CN / (p["id"] + ".jpg")
            check(f.exists() and f.stat().st_size > 8000, f"[data] 중국 사진 파일 없음/작음 {p['id']}")
    check(len(photos_cn) == 525, f"[data] 중국 사진표 {len(photos_cn)}개")
    check(set(photos_cn) == {p["id"] for p in load("ko", "cn")["places"]}, "[data] 중국 사진표 id 불일치")
    n11 = sum(1 for v in photos_cn.values() if v.get("source") == "1:1")
    notes.append(f"[data] 한·영 사진 목록 일치 · 중국 525곳 사진(1:1 {n11} · 대표 {525 - n11})")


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
    page.evaluate("(id) => { const b = document.querySelector('[data-open=\"' + id + '\"]');"
                  " if (b) b.click(); }", pid)
    page.wait_for_timeout(500)


SPRITE_PROBE = """() => {
  const dlg = document.getElementById('placeDlg');
  const fig = dlg.querySelector('.ph');
  const sp = fig ? fig.querySelector('.ph-sprite') : null;
  const bg = sp ? getComputedStyle(sp).backgroundImage : '';
  const m = bg.match(/url\\("?([^"\\)]+)"?\\)/);
  const r = sp ? sp.getBoundingClientRect() : {width: 0, height: 0};
  return {
    open: dlg.open,
    has: !!fig,
    first: dlg.querySelector('.dlg-body').firstElementChild
             ? dlg.querySelector('.dlg-body').firstElementChild.className : '',
    sprite: !!sp,
    url: m ? m[1] : '',
    w: Math.round(r.width), h: Math.round(r.height),
    cap: fig ? (fig.querySelector('figcaption') || {}).innerText || '' : '',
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

    # ② 사진 있는 곳
    open_place(page, WITH_PHOTO)
    st = page.evaluate(PROBE)
    check(st["open"], f"[{tag}] 상세창이 안 열린다")
    check(st["has"], f"[{tag}] 사진 영역이 없다 ({WITH_PHOTO})")
    check(st["shown"], f"[{tag}] 사진 영역이 숨겨져 있다 ({WITH_PHOTO})")
    if check(st["loaded"], f"[{tag}] 사진이 실제로 안 떴다 ({WITH_PHOTO}) nw={st['nat']}"):
        notes.append(f"[{tag}] {WITH_PHOTO} 사진 {st['nat']}px 로드")
    check(bool(st["alt"]), f"[{tag}] alt 없음")
    check("Wikimedia" in st["cap"] or "·" in st["cap"], f"[{tag}] 출처 캡션 {st['cap']!r}")
    check(st["first"] == "ph", f"[{tag}] 사진이 본문 맨 위가 아니다 ({st['first']!r})")
    check(st["pageOverflow"] == 0, f"[{tag}] 페이지 가로 넘침 {st['pageOverflow']}")
    check(st["dlgOverflow"] == 0, f"[{tag}] 상세창 가로 넘침 {st['dlgOverflow']}")
    if width == 390:
        page.screenshot(path=str(SHOTS / f"kg-photo-390-{lang}.png"))
    else:
        page.screenshot(path=str(SHOTS / f"kg-photo-1280-{lang}.png"))
    close_place(page)

    # ③ 가고시마 권역 대표 사진 — 웹에서는 모든 곳에 사진이 뜨고, 대표 사진은 alt에 표시가 있다
    open_place(page, NO_PHOTO)
    st2 = page.evaluate(PROBE)
    check(st2["open"], f"[{tag}] 권역 대표 사진 상세창이 안 열린다")
    check(st2["has"] and st2["shown"], f"[{tag}] 권역 대표 사진 영역이 없다 ({NO_PHOTO})")
    if check(st2["loaded"], f"[{tag}] 권역 대표 사진이 실제로 안 떴다 ({NO_PHOTO}) nw={st2['nat']}"):
        notes.append(f"[{tag}] {NO_PHOTO} 대표 사진 {st2['nat']}px 로드")
    want = "대표 사진" if lang == "ko" else "representative"
    check(want in (st2["alt"] or "").lower() or want in (st2["alt"] or ""),
          f"[{tag}] 권역 대표 사진 alt 표시 {st2['alt']!r}")
    check(st2["pageOverflow"] == 0 and st2["dlgOverflow"] == 0, f"[{tag}] 권역 대표 사진 넘침")
    if width == 390:
        page.screenshot(path=str(SHOTS / f"kg-fallback-390-{lang}.png"))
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
    open_place(page, CN_PLACE)
    st = page.evaluate(PROBE)
    check(st["open"], f"[{tag}] 중국 상세창이 안 열린다")
    check(st["has"], f"[{tag}] 중국 상세창에 사진 영역이 없다")
    check(st["shown"], f"[{tag}] 중국 상세창 사진 영역이 숨겨져 있다")
    if check(st["loaded"], f"[{tag}] 중국 사진이 실제로 안 떴다 ({CN_PLACE}) nw={st['nat']}"):
        notes.append(f"[{tag}] {CN_PLACE} 사진 {st['nat']}px 로드")
    check(st["first"] == "ph", f"[{tag}] 중국 사진이 본문 맨 위가 아니다 ({st['first']!r})")
    check(("Wikimedia" in st["cap"]) or ("·" in st["cap"]), f"[{tag}] 중국 출처 캡션 {st['cap']!r}")
    check(st["pageOverflow"] == 0 and st["dlgOverflow"] == 0, f"[{tag}] 중국 상세창 가로 넘침")
    if width == 390:
        page.screenshot(path=str(SHOTS / "cn-photo-390.png"))
    close_place(page)
    # 대표 사진(폴백) — 작은 식당에도 도시 대표 음식 사진이 뜬다
    open_place(page, CN_FALLBACK)
    st2 = page.evaluate(PROBE)
    check(st2["open"], f"[{tag}] 중국 대표사진 상세창이 안 열린다")
    check(st2["has"] and st2["shown"], f"[{tag}] 중국 대표사진 영역이 없다 ({CN_FALLBACK})")
    check(st2["loaded"], f"[{tag}] 중국 대표사진이 실제로 안 떴다 ({CN_FALLBACK}) nw={st2['nat']}")
    check(st2["alt"] != "", f"[{tag}] 중국 대표사진 alt 없음")
    check(st2["pageOverflow"] == 0 and st2["dlgOverflow"] == 0, f"[{tag}] 중국 대표사진 넘침")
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
    open_place(page, NO_PHOTO)
    st2 = page.evaluate(PROBE)
    check(not st2["has"], "[mini] 사진 없는 곳에 빈 영역이 남았다")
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
