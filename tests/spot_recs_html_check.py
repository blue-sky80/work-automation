#!/usr/bin/env python3
"""장소 상세창의 「함께 가면 좋은 추천 코스」(2~3곳 · 바로 추가)와
페이지 어디에도 HTML 코드(`<br>`, `<b>` …)가 글자로 보이지 않는지 전수 검사한다.

    python3 tests/spot_recs_html_check.py
    python3 -m pytest tests/spot_recs_html_check.py

검사 항목
  1) 네 본 페이지(한·영 × 중·일)와 통합 미니앱의 인라인 데이터에 태그가 없다 (city.hero 그림 제외)
  2) 01~06 탭과 가이드·자주 묻는 질문을 모두 펼친 화면의 텍스트에 `<br`, `<b>`, `</` 가 없다
  3) 모든 장소(2322곳: 중국 943 + 일본 1008 + 한국 371)의 상세창: 태그 노출 없음, 추천 2~3곳, 각 줄에 ‘+ 담기’ 버튼
  4) ‘+ 담기’가 실제 동선·경비에 반영되고 버튼이 `✓ 담김`으로 바뀐다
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
WS = ROOT.parent
PORT = 8811

PAGES = [
    ("/apps/global/", "ko-cn", 943),
    ("/apps/global/?c=jp", "ko-jp", 1008),
    ("/en/apps/global/", "en-cn", 943),
    ("/en/apps/global/?c=jp", "en-jp", 1008),
    ("/apps/global/?c=kr", "ko-kr", 371),
    ("/en/apps/global/?c=kr", "en-kr", 371),
]
MINI = ("/mini-apps/global-hub/index.html", "mini")

TAG_TEXT = r"<\s*/?\s*(br|b|i|span|p|strong|em|small|div|u)\b"

SCAN_TEXT = """() => {
  const bad = /<\\s*\\/?\\s*(br|b|i|span|p|strong|em|small|div|u)\\b[^>]*>/i;
  const hits = [];
  const skip = /^(SCRIPT|STYLE|NOSCRIPT|TEMPLATE)$/;
  const walk = (root) => {
    const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    let n;
    while ((n = w.nextNode())) {
      let up = n.parentElement, hidden = false;
      while (up) { if (skip.test(up.tagName)) { hidden = true; break; } up = up.parentElement; }
      if (hidden) continue;               /* noscript 안의 HTML은 화면에 안 나온다 */
      const v = n.nodeValue || '';
      if (bad.test(v)) hits.push(v.trim().slice(0, 90));
    }
  };
  walk(document.body);
  return hits;
}"""

DATA_SCAN = """async () => {
  const bad = /<\\s*\\/?\\s*(br|b|i|span|p|strong|em|small|div|u)\\b[^>]*>/i;
  const out = [];
  const seen = new Set();
  const walk = (o, path) => {
    if (typeof o === 'string') {
      if (bad.test(o) && !/\\/hero$/.test(path)) out.push(path + ' :: ' + o.slice(0, 80));
    } else if (o && typeof o === 'object') {
      for (const k in o) walk(o[k], path + '/' + k);
    }
  };
  /* v2.24.0 — 사이트 페이지는 나라 데이터를 청크로 지연 로딩한다. 테스트는 로더 어댑터로 받아 본다
     (미니앱은 인라인 데이터라 HUB_LAZY.load 가 그대로 돌려준다). */
  for (const cc of ['cn', 'jp']) {
    let d = null;
    try { d = await window.HUB_LAZY.load(cc); } catch (e) { d = null; }
    if (!d) continue;
    if (seen.has(d.country + d.lang)) continue;
    seen.add(d.country + d.lang);
    walk(d, 'chunk:' + d.lang + '-' + d.country);
  }
  return out;
}"""

ALL_MODALS = """() => {
  const bad = /<\\s*\\/?\\s*(br|b|i|span|p|strong|em|small|div|u)\\b[^>]*>/i;
  const res = { total: 0, tagHits: [], short: [], noBtn: [], rows: 0, emptyName: [] };
  const body = document.querySelector('#placeDlgBody');
  const close = () => { const x = document.querySelector('#placeDlg [data-close]'); if (x) x.click(); };
  /* 카드마다 상세를 여는 요소가 둘(이름·상세 버튼)이므로 카드 하나만 눌러 본다 */
  [...document.querySelectorAll('#spotList .spot')].forEach(card => {
    const btn = card.querySelector('[data-open]');
    if (!btn) { res.noBtn.push(card.dataset.id); return; }
    btn.click();
    const pid = btn.getAttribute('data-open');
    const txt = body.innerText || '';
    if (bad.test(txt)) res.tagHits.push(pid);
    const rows = body.querySelectorAll('#placeRecs .rec');
    res.total++;
    res.rows += rows.length;
    if (rows.length < 2 || rows.length > 3) res.short.push([pid, rows.length]);
    rows.forEach(r => {
      const b = r.querySelector('[data-recsel]');
      if (!b) res.noBtn.push(pid);
      const name = r.querySelector('b');
      if (!name || !name.textContent.trim()) res.emptyName.push(pid);
    });
    close();
  });
  return res;
}"""

TOGGLE = """() => {
  const out = { steps: [] };
  const open = (id) => {
    const b = document.querySelector('#spotList [data-open="' + id + '"]');
    if (!b) return false;
    b.click();
    return true;
  };
  const close = () => { const x = document.querySelector('#placeDlg [data-close]'); if (x) x.click(); };
  // 병마용 상세창에서 첫 추천(화청궁)을 바로 추가
  if (!open('bmy')) return { error: 'bmy 없음' };
  const row = document.querySelector('#placeRecs .rec [data-recsel]');
  const rid = row.getAttribute('data-recsel');
  const before = row.getAttribute('aria-pressed');
  row.click();
  const after = document.querySelector('#placeRecs .rec [data-recsel="' + rid + '"]').getAttribute('aria-pressed');
  const label = document.querySelector('#placeRecs .rec [data-recsel="' + rid + '"]').textContent.trim();
  close();
  // 코스 플래너·동선 지도·경비에 반영됐는지
  const onCard = document.querySelector('#spotList .spot[data-id="' + rid + '"] [data-sel]');
  out.steps.push({ rid: rid, before: before, after: after, label: label,
                   card: onCard ? onCard.getAttribute('aria-pressed') : null,
                   selBar: (document.querySelector('#selBar') || {}).innerText || '' });
  return out;
}"""

RESIDENT = """() => {
  // 거주자 코스에서도 담기/빼기가 도는지
  const m = document.querySelector('[data-mode="resident"]');
  if (m) { m.click(); }
  const b = document.querySelector('#spotList [data-open="bmy"]');
  if (!b) return { error: 'bmy 없음' };
  b.click();
  const row = document.querySelector('#placeRecs .rec [data-recsel]');
  const rid = row.getAttribute('data-recsel');
  const start = row.getAttribute('aria-pressed');
  row.click();
  const added = document.querySelector('#placeRecs .rec [data-recsel="' + rid + '"]').getAttribute('aria-pressed');
  row.click();
  const removed = document.querySelector('#placeRecs .rec [data-recsel="' + rid + '"]').getAttribute('aria-pressed');
  const t = document.querySelector('#placeRecs .rec [data-open]');
  t.click();     // 추천 항목 이름 → 그 장소 상세창으로 이동
  const title = document.querySelector('#placeDlg h3').innerText.split('\\n')[0];
  const moved = !!document.querySelector('#placeRecs');
  document.querySelector('#placeDlg [data-close]').click();
  return { rid: rid, start: start, added: added, removed: removed, title: title, moved: moved };
}"""


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def serve(directory: Path, port: int) -> socketserver.ThreadingTCPServer:
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.ThreadingTCPServer((str("127.0.0.1"), port), functools.partial(Quiet, directory=str(directory)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def run() -> int:
    fails: list[str] = []
    notes: list[str] = []
    # 페이지가 늘고 무거워져 한 번에 5분을 넘길 때가 있어, 검사 중인 페이지를 골라 돌릴 수 있게 한다
    # (SPOT_RECS_ONLY=ko-cn,en-cn · 비어 있으면 전부 + 미니앱)
    only = [x.strip() for x in os.environ.get("SPOT_RECS_ONLY", "").split(",") if x.strip()]
    pages = [x for x in PAGES if not only or x[1] in only]
    do_mini = (not only) or ("mini" in only)
    repo_srv = serve(ROOT, PORT)
    ws_srv = serve(WS, PORT + 1)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            for path, name, expect in pages:
                ctx = b.new_context(viewport={"width": 390, "height": 900})
                page = ctx.new_page()
                errs: list[str] = []
                page.on("pageerror", lambda e: errs.append(str(e)))
                page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
                page.goto(f"http://127.0.0.1:{PORT}{path}", wait_until="load")
                page.wait_for_timeout(800)

                bad_data = page.evaluate(DATA_SCAN)
                if bad_data:
                    fails.append(f"{name}: 데이터에 태그 {bad_data[:3]}")

                # 01~06 탭 + 가이드·FAQ 펼친 화면
                for n in range(1, 7):
                    page.click(f"#tab-{n}")
                    page.wait_for_timeout(120)
                    page.evaluate("() => document.querySelectorAll('details').forEach(d => d.open = true)")
                    hits = page.evaluate(SCAN_TEXT)
                    if hits:
                        fails.append(f"{name} 탭{n:02d}: 태그 노출 {hits[:3]}")
                if errs:
                    fails.append(f"{name}: 콘솔 에러 {errs[:3]}")

                # 모든 장소 상세창 (전 도시)
                page.click("#tab-4")
                allchip = page.query_selector('#rgSwitch [data-city="*"]')
                if allchip:
                    allchip.click()
                page.wait_for_timeout(300)
                # 카드에는 상세를 여는 요소가 둘(장소 이름 · 상세 버튼)이므로 카드 수로 센다
                n_cards = page.evaluate("() => document.querySelectorAll('#spotList .spot').length")
                n_open = page.evaluate("() => [...document.querySelectorAll('#spotList .spot')].filter(s => s.querySelector('[data-open]')).length")
                if n_open != n_cards:
                    fails.append(f"{name}: 상세를 여는 요소가 없는 카드 {n_cards - n_open}개")
                mod = page.evaluate(ALL_MODALS)
                if n_cards != expect or mod["total"] != expect:
                    fails.append(f"{name}: 카드 {n_cards} · 상세 {mod['total']} (기대 {expect})")
                if mod["tagHits"]:
                    fails.append(f"{name}: 상세창 태그 노출 {mod['tagHits'][:4]}")
                if mod["short"]:
                    fails.append(f"{name}: 추천 2~3곳 아님 {mod['short'][:4]}")
                if mod["noBtn"] or mod["emptyName"]:
                    fails.append(f"{name}: 추천 줄 버튼/이름 없음 {mod['noBtn'][:3]} {mod['emptyName'][:3]}")
                notes.append(f"{name}: {mod['total']}곳 · 추천 줄 {mod['rows']}개")

                if name == "ko-cn":
                    tg = page.evaluate(TOGGLE)
                    if tg.get("error"):
                        fails.append(f"{name}: 담기 검사 {tg['error']}")
                    else:
                        s = tg["steps"][0]
                        if s["before"] != "false" or s["after"] != "true" or "✓" not in s["label"]:
                            fails.append(f"{name}: 담기 토글 실패 {s}")
                        if s["card"] != "true":
                            fails.append(f"{name}: 카드 상태 미반영 {s['card']}")
                        if not s["selBar"]:
                            fails.append(f"{name}: 경비·동선 표시 없음")
                        notes.append(f"{name}: {s['rid']} 담기 {s['before']}→{s['after']} · 카드 {s['card']}")
                    rs = page.evaluate(RESIDENT)
                    if rs.get("error") or rs.get("added") == rs.get("start") or rs.get("removed") != rs.get("start"):
                        fails.append(f"{name}: 거주자 담기 실패 {rs}")
                    elif not rs.get("moved") or not rs.get("title"):
                        fails.append(f"{name}: 추천 → 상세 이동 실패 {rs}")
                    else:
                        notes.append(f"{name}: 거주자 담기/빼기 ok · 추천에서 '{rs['title']}'로 이동")

                ctx.close()

            # 통합 미니앱 (오프라인·단일 파일)
            if not do_mini:
                b.close()
                for n in notes:
                    print("· " + n)
                if fails:
                    print(f"\n==== 실패 {len(fails)} ====")
                    for f in fails:
                        print(" - " + f)
                    return 1
                print("\n==== 통과 (선택한 페이지만) ====")
                return 0
            ctx = b.new_context(viewport={"width": 390, "height": 900})
            page = ctx.new_page()
            errs = []
            page.on("pageerror", lambda e: errs.append(str(e)))
            page.goto(f"http://127.0.0.1:{PORT + 1}{MINI[0]}", wait_until="load")
            page.wait_for_timeout(900)
            bad_data = page.evaluate(DATA_SCAN)
            if bad_data:
                fails.append(f"mini: 데이터에 태그 {bad_data[:3]}")
            page.click("#tab-4")
            page.wait_for_timeout(200)
            allchip = page.query_selector('#rgSwitch [data-city="*"]')
            if allchip:
                allchip.click()
            page.wait_for_timeout(400)
            mod = page.evaluate(ALL_MODALS)
            total, rows = mod["total"], mod["rows"]
            taghits, short = list(mod["tagHits"]), list(mod["short"])
            page.click('[data-country="jp"]')      # 통합 미니앱은 중국·일본·한국을 함께 담는다
            page.wait_for_timeout(600)
            page.click("#tab-4")
            page.wait_for_timeout(200)
            allchip = page.query_selector('#rgSwitch [data-city="*"]')
            if allchip:
                allchip.click()
            page.wait_for_timeout(300)
            mod2 = page.evaluate(ALL_MODALS)
            total += mod2["total"]; rows += mod2["rows"]
            taghits += mod2["tagHits"]; short += mod2["short"]
            page.click('[data-country="kr"]')      # v2.23.0 — 한국 371곳
            page.wait_for_timeout(600)
            page.click("#tab-4")
            page.wait_for_timeout(200)
            allchip = page.query_selector('#rgSwitch [data-city="*"]')
            if allchip:
                allchip.click()
            page.wait_for_timeout(300)
            mod3 = page.evaluate(ALL_MODALS)
            total += mod3["total"]; rows += mod3["rows"]
            taghits += mod3["tagHits"]; short += mod3["short"]
            if total != 2322:
                fails.append(f"mini: 상세 {total} (기대 2322)")
            if taghits or short:
                fails.append(f"mini: 태그 {taghits[:3]} / 추천 {short[:3]}")
            if errs:
                fails.append(f"mini: 콘솔 에러 {errs[:3]}")
            notes.append(f"mini: {total}곳 · 추천 줄 {rows}개")
            ctx.close()
            b.close()
    finally:
        repo_srv.shutdown()
        ws_srv.shutdown()

    for n in notes:
        print("· " + n)
    if fails:
        print(f"\n==== 실패 {len(fails)} ====")
        for f in fails:
            print(" - " + f)
        return 1
    print("\n==== 추천 코스·HTML 노출 전수 검사 통과 ====")
    return 0


def test_spot_recs_html() -> None:
    assert run() == 0


if __name__ == "__main__":
    sys.exit(run())
