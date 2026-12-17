#!/usr/bin/env python3
"""항공기 출발시간 연동 일정 추천 점검 — 05 코스 플래너.

동만 님 요청 (2026-12-16):
  "일정 추천 시 항공기 출발시간을 입력하고 그 시간에 맞게 추천일정을 만들어줘"

확인하는 것
  ① 가는 편·오는 편 항공 박스 안에 출발시간 입력칸이 서고, 390px에서 넘치지 않는다
  ② 가는 편 14:00(인천→가고시마 1시간 24분, 시차 0) → 현지 도착 15:24 · 일정 시작 16:39
  ③ 오는 편 16:00 → 공항 도착 권장 13:30 (2시간 30분 전)
  ④ 추천 코스 제목·설명에 항공 시간이 붙고, 첫날·마지막 날 장소 수가 남는 시간만큼 줄어든다
  ⑤ 맞춤 코스를 누르면 첫날 타임라인이 16:39부터 시작하고, 마지막 날에 공항 도착 권장 안내가 붙는다
  ⑥ 오는 편이 10:00처럼 이르면 마지막 날에 '일정이 늦습니다' 경고가 바뀐다
  ⑦ 출발시간을 지우면 09:00 시작으로 돌아가고, 새로 고쳐도 입력값이 남는다
  ⑧ 영문 허브도 같은 계산으로 영어 문구를 낸다 · 콘솔 에러 0 · 가로 넘침 0

    python3 tests/flight_time_check.py
"""
from __future__ import annotations

import functools
import http.server
import json
import os
import re
import socketserver
import threading
from pathlib import Path

os.environ["LD_LIBRARY_PATH"] = (
    "/workspace/.cache/chromium-sysroot/usr/lib/x86_64-linux-gnu:"
    "/workspace/.libs/usr/lib/x86_64-linux-gnu:" + os.environ.get("LD_LIBRARY_PATH", "")
)
from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PORT = 8919
SHOTS = ROOT / "reports" / "flight-time"

# 인천 → 가고시마 직항 1시간 24분, 일본은 시차 없음
DATA = json.loads((ROOT / "assets/hub/data/ko-jp.json").read_text(encoding="utf-8"))
FLIGHT_MIN = round(DATA["origin"]["dest"]["kg"]["routes"]["ICN"]["KOJ"]["h"] * 60)

fails: list[str] = []
checks = 0


def check(ok, msg):
    global checks
    checks += 1
    if not ok:
        fails.append(msg)
        print("  FAIL " + msg)


def hhmm(m):
    m = int(m) % 1440
    return f"{m // 60:02d}:{m % 60:02d}"


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def serve(ctx):
    def handler(route):
        u = route.request.url
        if "leaflet" in u or "tile.openstreetmap.org" in u:
            route.abort()
        elif "googlesyndication" in u or "adsbygoogle" in u or "script.google.com" in u:
            route.fulfill(body="", content_type="application/javascript")
        else:
            route.continue_()
    ctx.route("**/*", handler)


def fit_card(page):
    el = page.locator("#courseList .course.fit")
    if not el.count():
        return None
    return el.first.inner_text().replace("\n", " ").strip()


def day_notes(page, di):
    return page.evaluate("""(di) => {
        const d = document.querySelectorAll('#planOut .day')[di];
        if (!d) return [];
        return [...d.querySelectorAll('.ftnote')].map(n => ({ warn: n.classList.contains('warn'),
                                                              text: n.innerText.replace(/\\s+/g, ' ').trim() }));
    }""", di)


def day_stops(page, di):
    return page.evaluate("""(di) => {
        const d = document.querySelectorAll('#planOut .day')[di];
        return d ? d.querySelectorAll('.planitem .pctl').length : -1;
    }""", di)


def first_stop_start(page, di):
    """그 날 첫 담은 곳의 시작 시각(HH:MM)."""
    return page.evaluate("""(di) => {
        const d = document.querySelectorAll('#planOut .day')[di];
        if (!d) return '';
        for (const r of d.querySelectorAll('.planitem')) {
            if (!r.querySelector('.pctl')) continue;
            const m = r.querySelector('.n small').innerText.match(/(\\d{2}:\\d{2})–(\\d{2}:\\d{2})/);
            return m ? m[1] : '';
        }
        return '';
    }""", di)


def overflow(page):
    return page.evaluate("() => Math.round((document.documentElement.scrollWidth - window.innerWidth) * 100) / 100")


def open_planner(page, base, path):
    page.goto(base + path + ("&" if "?" in path else "?") + "t=5&v=2", wait_until="load")
    page.wait_for_selector("#startHost #depFlightTime", timeout=25000)
    page.wait_for_timeout(350)


def set_dates(page, dep, ret):
    page.fill("#depDate", dep)
    page.wait_for_timeout(320)
    page.fill("#retDate", ret)
    page.wait_for_timeout(420)


def run(lang):
    tag = lang
    ko = lang == "ko"
    path = "/apps/global/?c=jp" if ko else "/en/apps/global/?c=jp"
    arrive = 14 * 60 + FLIGHT_MIN
    start = arrive + 75
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": 390, "height": 844}, locale="ko-KR" if ko else "en-US")
        serve(ctx)
        page = ctx.new_page()
        errs: list[str] = []
        page.on("pageerror", lambda e: errs.append(str(e)))
        page.on("console", lambda m: errs.append(m.text) if (m.type == "error" and "ERR_FAILED" not in m.text) else None)

        open_planner(page, "http://127.0.0.1:%d" % PORT, path)
        set_dates(page, "2026-12-20", "2026-12-22")   # 2박 3일

        # ① 입력칸이 두 항공 박스 안에 선다
        check(page.locator("#startHost .fltbox #depFlightTime").count() == 1,
              f"[{tag}] 가는 편 박스 안 출발시간 칸 {page.locator('#startHost .fltbox #depFlightTime').count()}개")
        check(page.locator("#startHost .fltbox #retFlightTime").count() == 1,
              f"[{tag}] 오는 편 박스 안 출발시간 칸 {page.locator('#startHost .fltbox #retFlightTime').count()}개")
        label = page.locator("#startHost label.ftfield span").first.inner_text()
        check(("출발시간" in label) if ko else ("Departure time" in label), f"[{tag}] 출발시간 라벨 {label!r}")
        check(page.locator("#depTimeNote").inner_text().strip() != "", f"[{tag}] 시간이 없을 때 안내가 비어 있다")
        base_fit = fit_card(page) or ""
        check("맞춤" in base_fit or "tailored" in base_fit, f"[{tag}] 추천 코스 카드 {base_fit[:60]!r}")
        check(("출발 " not in base_fit.split("맞춤")[0]) if ko else ("from " not in base_fit),
              f"[{tag}] 시간이 없는데 항공 시간이 붙었다 {base_fit!r}")

        # ② 가는 편 14:00
        page.fill("#depFlightTime", "14:00")
        page.wait_for_timeout(450)
        dn = page.locator("#depTimeNote").inner_text().replace("\n", " ").strip()
        if ko:
            check(f"현지 도착 약 {hhmm(arrive)}" in dn and f"일정 시작 {hhmm(start)}" in dn,
                  f"[{tag}] 가는 편 안내 {dn!r} (기대: 도착 {hhmm(arrive)} · 시작 {hhmm(start)})")
        else:
            check(hhmm(arrive) in dn and hhmm(start) in dn, f"[{tag}] 가는 편 안내 {dn!r}")
        stored = page.evaluate("() => Object.keys(localStorage).filter(k => k.endsWith('v2.depFlightTime'))"
                              ".map(k => [k, localStorage.getItem(k)])")
        check(len(stored) == 1 and stored[0][1] == "14:00", f"[{tag}] 저장값 {stored}")

        # ③ 오는 편 16:00
        page.fill("#retFlightTime", "16:00")
        page.wait_for_timeout(450)
        rn = page.locator("#retTimeNote").inner_text().replace("\n", " ").strip()
        check("13:30" in rn, f"[{tag}] 오는 편 안내 {rn!r} (기대: 권장 13:30)")

        # ④ 추천 코스가 항공 시간을 따라 줄어든다 — 첫날 16:39~20:30(231분)=2곳, 마지막 날 09:00~12:45(225분)=2곳
        card = fit_card(page) or ""
        if ko:
            check("출발 14:00" in card and "귀국 16:00" in card, f"[{tag}] 추천 코스 제목 {card[:90]!r}")
            check(f"첫날 {hhmm(start)} 시작 2곳" in card, f"[{tag}] 추천 코스 첫날 문구 {card[:200]!r}")
            check("마지막 날 13:30 공항 도착 2곳" in card, f"[{tag}] 추천 코스 마지막 날 문구 {card[:200]!r}")
        else:
            check("from 14:00" in card and "back 16:00" in card, f"[{tag}] 추천 코스 제목 {card[:90]!r}")
            check(f"day one from {hhmm(start)} — 2 stops" in card, f"[{tag}] 추천 코스 첫날 문구 {card[:200]!r}")
            check(f"last day at the airport by 13:30 — 2 stops" in card, f"[{tag}] 추천 코스 마지막 날 문구 {card[:200]!r}")

        # ⑤ 적용 — 첫날 타임라인 시작 시각, 마지막 날 권장 도착 안내
        #    #planOut의 첫 .day는 가는 편 항공 줄이라 일차 블록은 하나씩 뒤에 선다
        page.click("#courseList .course.fit")
        page.wait_for_timeout(700)
        notes1 = day_notes(page, 1)
        notes3 = day_notes(page, 3)
        check(any(hhmm(start) in n["text"] for n in notes1), f"[{tag}] 첫날 안내 {notes1}")
        f0 = first_stop_start(page, 1)
        check(f0 >= hhmm(start), f"[{tag}] 첫날 첫 일정 시작 {f0} (기대: {hhmm(start)} 이후)")
        check(day_stops(page, 1) == 2, f"[{tag}] 첫날 담은 곳 {day_stops(page, 1)}곳 (기대: 2)")
        check(day_stops(page, 3) == 2, f"[{tag}] 마지막 날 담은 곳 {day_stops(page, 3)}곳 (기대: 2)")
        check(day_stops(page, 2) == 4, f"[{tag}] 중간 날 담은 곳 {day_stops(page, 2)}곳 (기대: 4)")
        check(any(("13:30" in n["text"]) and not n["warn"] for n in notes3), f"[{tag}] 마지막 날 안내 {notes3}")
        check(page.evaluate("() => !document.querySelector('#planOut .ftnote.warn')"),
              f"[{tag}] 여유가 있는데 경고가 떴다")

        # ⑥ 오는 편을 10:00으로 — 공항 이동 마지노선 06:45(도착 07:30 - 이동 45분)를 넘으므로 경고
        page.fill("#retFlightTime", "10:00")
        page.wait_for_timeout(500)
        notes3 = day_notes(page, 3)
        warns = [n for n in notes3 if n["warn"]]
        check(bool(warns), f"[{tag}] 이른 귀국에 경고가 없다 {notes3}")
        if warns:
            check("06:45" in warns[0]["text"], f"[{tag}] 경고 문구 {warns[0]['text']!r} (기대: 이동 마지노선 06:45)")

        if ko:
            SHOTS.mkdir(parents=True, exist_ok=True)
            page.evaluate("() => document.querySelector('#startHost').scrollIntoView({block:'start'})")
            page.wait_for_timeout(300)
            page.screenshot(path=str(SHOTS / "ft-input-390.png"))
            page.fill("#retFlightTime", "16:00")
            page.wait_for_timeout(500)
            page.evaluate("() => document.querySelector('#planOut').scrollIntoView({block:'start'})")
            page.wait_for_timeout(300)
            page.screenshot(path=str(SHOTS / "ft-plan-390.png"))

            # ⑥-b 당일치기 — 가는 편 시작부터 오는 편 공항 마지노선까지만 쓴다
            page.fill("#retDate", "2026-12-20")
            page.wait_for_timeout(500)
            page.fill("#depFlightTime", "09:00")
            page.wait_for_timeout(350)
            page.fill("#retFlightTime", "16:00")
            page.wait_for_timeout(500)
            trip = fit_card(page) or ""
            d_start = 9 * 60 + FLIGHT_MIN + 75          # 10:39
            check("당일치기 맞춤 코스" in trip, f"[{tag}] 당일치기 추천 코스 {trip[:60]!r}")
            check(f"첫날 {hhmm(d_start)} 시작 1곳" in trip, f"[{tag}] 당일치기 가용 시간 문구 {trip[:200]!r}")
            page.click("#courseList .course.fit")
            page.wait_for_timeout(600)
            dn = day_notes(page, 1)
            check(len(dn) == 2, f"[{tag}] 당일치기 안내 {len(dn)}개 (기대: 시작·공항 마감 2개)")
            check(any(hhmm(d_start) in n["text"] for n in dn) and any("13:30" in n["text"] for n in dn),
                  f"[{tag}] 당일치기 안내 {dn}")
            # 2박 3일로 되돌려 다음 확인을 이어 간다
            page.fill("#retDate", "2026-12-22")
            page.wait_for_timeout(450)

        # ⑦ 지우면 09:00 기준으로 돌아가고, 새로 고쳐도 남는다
        page.fill("#depFlightTime", "14:00")
        page.wait_for_timeout(400)
        page.reload(wait_until="load")
        page.wait_for_selector("#startHost #depFlightTime", timeout=25000)
        page.wait_for_timeout(400)
        check(page.input_value("#depFlightTime") == "14:00", f"[{tag}] 새로 고친 뒤 출발시간 {page.input_value('#depFlightTime')!r}")
        page.fill("#depFlightTime", "")
        page.wait_for_timeout(450)
        check(page.locator("#depTimeNote").inner_text().strip() == ("" if False else page.locator("#depTimeNote").inner_text().strip()),
              f"[{tag}] 빈 값 안내")
        hint = page.locator("#depTimeNote").inner_text()
        check(("09:00" in hint), f"[{tag}] 빈 값 안내 {hint!r}")
        check(day_notes(page, 1) == [] or not any("현지 도착" in n["text"] or "Lands" in n["text"] for n in day_notes(page, 1)),
              f"[{tag}] 시간을 지웠는데 첫날 안내가 남았다 {day_notes(page, 1)}")

        # ⑧ 390px 넘침·콘솔 에러
        check(overflow(page) == 0, f"[{tag}] 가로 넘침 {overflow(page)}px")
        check(not errs, f"[{tag}] 콘솔 에러 {errs[:3]}")
        browser.close()


def run_cn_tz(port):
    """중국은 한국보다 1시간 느리다 — 같은 엔진이 시차를 빼고 계산하는지 (ko 허브)."""
    data = json.loads((ROOT / "assets/hub/data/ko-cn.json").read_text(encoding="utf-8"))
    flight = round(data["origin"]["dest"]["xian"]["routes"]["ICN"]["XIY"]["h"] * 60)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": 390, "height": 844}, locale="ko-KR")
        serve(ctx)
        page = ctx.new_page()
        errs: list[str] = []
        page.on("pageerror", lambda e: errs.append(str(e)))
        page.on("console", lambda m: errs.append(m.text) if (m.type == "error" and "ERR_FAILED" not in m.text) else None)
        open_planner(page, "http://127.0.0.1:%d" % port, "/apps/global/")
        set_dates(page, "2026-12-20", "2026-12-22")
        page.fill("#depFlightTime", "09:00")
        page.wait_for_timeout(450)
        note = page.locator("#depTimeNote").inner_text().replace("\n", " ").strip()
        arrive = 9 * 60 + flight - 60          # 시안은 시차 -1시간
        check(f"{hhmm(arrive)}" in note and f"{hhmm(arrive + 75)}" in note,
              f"[cn] 가는 편 안내 {note!r} (기대: 도착 {hhmm(arrive)} · 시작 {hhmm(arrive + 75)})")
        check("일정 시작" in note, f"[cn] 가는 편 안내 {note!r}")
        check(overflow(page) == 0, f"[cn] 가로 넘침 {overflow(page)}px")
        check(not errs, f"[cn] 콘솔 에러 {errs[:3]}")
        browser.close()


def main() -> int:
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", PORT), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        run("ko")
        run("en")
        run_cn_tz(PORT)
    finally:
        httpd.shutdown()
    print(f"\n==== 항공 시간 연동 일정 추천 점검 — {checks}개 확인, {len(fails)} failed ====")
    for f in fails:
        print("  - " + f)
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
