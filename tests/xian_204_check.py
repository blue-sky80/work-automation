"""「시안 여행·출장 허브」 — 신규 각 50곳(시안 103·상하이 101) 및 상세·가이드 보강 검증 (2026-12-08).

검증 항목
  1) 시안 103곳·상하이 101곳 — id/이름 중복 0, 카테고리 합계 일치, 등급 1~3
  2) 신규 장소 카드: 요약·옵션·운영 메모, 상세 모달 5개 섹션 + 실전 정보 6행
  3) 기존 장소 모달 보강: ‘더 알아보기’ 문단 + 실전 정보 표
  4) 02 → 01 → 04 → 05 양방향 연동(신규 장소 선택 시 경비·칩·핀 반영)
  5) 좌표: 시/도 범위, 중복 0, 지도 밖 칩 동작
  6) UI 카운트 문구(103곳·101곳)
  7) 320·390·1280 가로 넘침 0px, 콘솔/페이지 에러 0
  8) 스크린샷 3장 저장
"""
import os
os.environ["LD_LIBRARY_PATH"] = "/workspace/.cache/chromium-sysroot/usr/lib/x86_64-linux-gnu:/workspace/.libs/usr/lib/x86_64-linux-gnu:" + os.environ.get("LD_LIBRARY_PATH", "")
import asyncio, re
from playwright.async_api import async_playwright

URL = "file:///workspace/apps/china/xian-shanghai/index.html"
OUT = "/workspace/reports/xian-hub"
os.makedirs(OUT, exist_ok=True)

checks = []
def ck(name, got, want):
    ok = got == want
    checks.append((ok, name, got, want))
    print(("PASS " if ok else "FAIL ") + name + " | got=" + repr(got) + " want=" + repr(want))
    return ok

def plain(t):
    return re.sub(r"\s+", " ", t).strip()

async def no_overflow(page, label):
    res = await page.evaluate("""() => {
      const d = document.documentElement;
      return {doc: d.scrollWidth - d.clientWidth};
    }""")
    ck(f"{label} 가로 넘침 0px", res["doc"] <= 0, True)

XIAN_NEW = ["xa-huimin", "xa-lishan", "xa-chenghuang", "xa-weiyang", "xa-yisushe", "xa-xiangji", "xa-taibai"]
SH_NEW = ["sh-chenghuang", "sh-library-east", "sh-zoo", "sh-yongkang", "sh-moca", "sh-fengjing", "sh-jinmao"]

async def open_cat(page, host, cat):
    await page.locator(f'{host} .tkc-tab[data-tkcat="{cat}"]').click()
    await page.wait_for_timeout(220)

async def run():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        for label, vp, dsf in [("m390", {"width": 390, "height": 844}, 2), ("d1280", {"width": 1280, "height": 900}, 1)]:
            ctx = await b.new_context(viewport=vp, locale="ko-KR", device_scale_factor=dsf)
            page = await ctx.new_page()
            errs = []
            page.on("pageerror", lambda e: errs.append("pageerror:" + str(e)))
            page.on("console", lambda m: errs.append("console:" + m.text) if m.type == "error" else None)
            await page.goto(URL)
            await page.wait_for_timeout(700)

            # ---------- 1. 개수·중복 ----------
            ck(f"{label} 시안 티켓 103곳", await page.locator("#panel-2 .tkg").count(), 103)
            ck(f"{label} 시안 카테고리 합계", await page.evaluate(
                "()=>[...document.querySelectorAll('#xianTickets .tkg-cat')].reduce((a,c)=>a+c.querySelectorAll('.tkg').length,0)"), 103)
            keys = await page.evaluate("()=>[...document.querySelectorAll('#panel-2 .tkg')].map(e=>e.getAttribute('data-key'))")
            ck(f"{label} 시안 키 중복 0", len(keys) - len(set(keys)), 0)
            names = await page.evaluate("()=>[...document.querySelectorAll('#panel-2 .tkg')].map(e=>e.getAttribute('data-name'))")
            ck(f"{label} 시안 이름 중복 0", len(names) - len(set(names)), 0)
            ck(f"{label} 시안 등급 1~3만", await page.evaluate(
                "()=>[...new Set([...document.querySelectorAll('#panel-2 .tkg-grade')].map(e=>e.textContent.trim()))].sort().join('')"), "123")
            ck(f"{label} 신규 시안 카드 존재", [k for k in XIAN_NEW if k not in keys], [])

            gx = await page.evaluate("()=>window.XH_SPOTS.xian")
            ck(f"{label} 시안 CP 103", len(gx["cp"]), 103)
            ck(f"{label} 시안 좌표 103", len(gx["mp"]), 103)
            ck(f"{label} 시안 좌표 결손 0", [c["id"] for c in gx["cp"] if c["id"] not in gx["mp"]], [])
            ck(f"{label} 시안 좌표 범위밖 0", [k for k, v in gx["mp"].items() if not (33.4 <= v["lat"] <= 34.8 and 107.3 <= v["lon"] <= 110.6)], [])
            ck(f"{label} 시안 좌표 중복 0", len(gx["mp"]) - len(set((v["lat"], v["lon"]) for v in gx["mp"].values())), 0)

            await page.locator('#rgSwitch [data-rg="sh"]').click()
            await page.wait_for_timeout(800)
            ck(f"{label} 상하이 티켓 101곳", await page.locator("#shTickets .tkg").count(), 101)
            skeys = await page.evaluate("()=>[...document.querySelectorAll('#shTickets .tkg')].map(e=>e.getAttribute('data-key'))")
            ck(f"{label} 상하이 키 중복 0", len(skeys) - len(set(skeys)), 0)
            ck(f"{label} 신규 상하이 카드 존재", [k for k in SH_NEW if k not in skeys], [])
            gs = await page.evaluate("()=>window.XH_SPOTS.sh")
            ck(f"{label} 상하이 CP 101", len(gs["cp"]), 101)
            ck(f"{label} 상하이 좌표 101", len(gs["mp"]), 101)
            ck(f"{label} 상하이 좌표 범위밖 0", [k for k, v in gs["mp"].items() if not (30.1 <= v["lat"] <= 31.6 and 120.0 <= v["lon"] <= 122.1)], [])

            # UI 카운트 문구
            await page.locator('#rgSwitch [data-rg="xian"]').click()
            await page.wait_for_timeout(600)
            lead = plain(await page.inner_text("#xianTickets .panel-head .lead"))
            ck(f"{label} 문구 103곳", "103곳" in lead, True)
            await page.locator('#rgSwitch [data-rg="sh"]').click()
            await page.wait_for_timeout(600)
            lead2 = plain(await page.inner_text("#shTickets .panel-head"))
            ck(f"{label} 문구 101곳", "101곳" in lead2, True)

            # ---------- 2. 신규 장소 상세 ----------
            await page.locator("#tab-2").click()
            await page.wait_for_timeout(250)
            await open_cat(page, "#shTickets", "cafe")
            card = page.locator('.tkg[data-key="sh-library-east"]')
            await card.scroll_into_view_if_needed()
            await card.locator(".tkg-info").click()
            await page.wait_for_timeout(400)
            ck(f"{label} 신규 상세 열림", await page.locator("#xhInfo").is_visible(), True)
            body = await page.inner_text("#xhInfoBody")
            for sec in ("어떤 곳인가", "더 알아보기", "가는 길", "운영·예약·주의", "옵션별 차이", "실전 정보", "현지 팁"):
                ck(f"{label} 신규 상세 '{sec}'", sec in body, True)
            ck(f"{label} 실전 정보 6행", await page.locator("#xhInfoBody .xhi-prac-row").count(), 6)
            if label == "m390":
                await page.screenshot(path=os.path.join(OUT, "detail_rich_m390.png"))
            await page.locator(".xhi-x").click()
            await page.wait_for_timeout(250)

            # ---------- 3. 기존 장소 보강 ----------
            await page.locator("#tab-2").click()
            await open_cat(page, "#shTickets", "heritage")
            await page.locator('.tkg[data-key="sh-waidan"] .tkg-info').click()
            await page.wait_for_timeout(400)
            b2 = await page.inner_text("#xhInfoBody")
            ck(f"{label} 기존 보강 더 알아보기", "더 알아보기" in b2, True)
            ck(f"{label} 기존 보강 실전 정보", await page.locator("#xhInfoBody .xhi-prac-row").count(), 6)
            await page.locator(".xhi-x").click()
            await page.wait_for_timeout(200)

            # ---------- 4. 02 → 01 → 04 → 05 연동 (신규 장소) ----------
            await open_cat(page, "#shTickets", "cafe")
            card = page.locator('.tkg[data-key="sh-library-east"]')
            await card.scroll_into_view_if_needed()
            await card.locator("summary").click()
            await page.wait_for_timeout(200)
            await card.locator('input[data-tk="sh-library-east-free"]').check(force=True)
            await page.wait_for_timeout(400)
            ck(f"{label} 카드 배지 무료", plain(await card.locator("[data-tkg-badge]").text_content()), "무료")
            await page.locator("#tab-1").click()
            await page.wait_for_timeout(400)
            sump = plain(await page.inner_text("#shTkSum"))
            ck(f"{label} 티켓 합계에 무료 장소 포함", sump.startswith("1곳"), True)
            await page.locator("#tab-4").click()
            await page.wait_for_timeout(300)
            await page.locator('.mode-switch button[data-mode="custom"]').click()
            await page.wait_for_timeout(400)
            chip = page.locator('.cp-chip[data-cp="sh-library-east"]')
            ck(f"{label} 코스 칩 선택됨", await chip.get_attribute("aria-pressed"), "true")
            await page.locator("#tab-5").click()
            await page.wait_for_timeout(500)
            ck(f"{label} 지도 칩 선택됨", await page.locator('.mp-chip[data-mp-chip="sh-library-east"]').get_attribute("aria-pressed"), "true")
            ck(f"{label} 지도 구간에 반영", "상하이도서관 동관" in plain(await page.inner_text("#mpSegs")), True)
            # 되돌리기
            await page.locator('.mp-chip[data-mp-chip="sh-library-east"]').click()
            await page.wait_for_timeout(400)
            ck(f"{label} 지도에서 빼면 칩 해제", await page.locator('.cp-chip[data-cp="sh-library-east"]').get_attribute("aria-pressed"), "false")

            # ---------- 5. 스크린샷 · 넘침 ----------
            if label == "m390":
                await page.locator("#tab-2").click()
                await page.wait_for_timeout(250)
                await open_cat(page, "#shTickets", "cafe")
                c2 = page.locator('.tkg[data-key="sh-library-east"]')
                await c2.scroll_into_view_if_needed()
                await page.wait_for_timeout(250)
                await c2.screenshot(path=os.path.join(OUT, "shanghai_101spots_m390.png"))
                await page.locator('#rgSwitch [data-rg="xian"]').click()
                await page.wait_for_timeout(600)
                await open_cat(page, "#xianTickets", "cafe")
                c3 = page.locator('.tkg[data-key="xa-huimin"]')
                await c3.scroll_into_view_if_needed()
                await page.wait_for_timeout(250)
                await c3.screenshot(path=os.path.join(OUT, "xian_103spots_m390.png"))

            for w in (320, 390, 1280):
                await page.set_viewport_size({"width": w, "height": 900})
                await page.wait_for_timeout(250)
                for t in range(1, 7):
                    await page.locator(f"#tab-{t}").click()
                    await page.wait_for_timeout(130)
                    await no_overflow(page, f"{label}-{w}px 탭{t:02d}")
                for region in ("xian", "sh"):
                    await page.locator(f'#rgSwitch [data-rg="{region}"]').click()
                    await page.wait_for_timeout(300)
                    for t in range(1, 7):
                        await page.locator(f"#tab-{t}").click()
                        await page.wait_for_timeout(110)
                        await no_overflow(page, f"{label}-{w}px {region} 탭{t:02d}")
            await page.set_viewport_size(vp)
            await page.wait_for_timeout(150)

            # ---------- 6. 새로고침 유지 ----------
            await page.reload()
            await page.wait_for_timeout(800)
            ck(f"{label} 새로고침 뒤 지역 유지", "상하이" in (await page.title()), True)
            ck(f"{label} 콘솔/페이지 에러 0", errs, [])
            await ctx.close()

        print("\n==== SUMMARY: %d checks, %d failed ====" % (len(checks), sum(1 for c in checks if not c[0])))
        if sum(1 for c in checks if not c[0]):
            for ok, n, g, w in checks:
                if not ok:
                    print("FAILED:", n, g, "!=", w)
        await b.close()

asyncio.run(run())
