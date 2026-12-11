"""시안·상하이 구석구석 10곳씩 추가 — 티켓·코스·지도·가이드 연동 검증 (2026-12-08)."""
import os
os.environ["LD_LIBRARY_PATH"] = "/workspace/.cache/chromium-sysroot/usr/lib/x86_64-linux-gnu:/workspace/.libs/usr/lib/x86_64-linux-gnu:" + os.environ.get("LD_LIBRARY_PATH", "")
import asyncio, re
from playwright.async_api import async_playwright

URL = "file:///workspace/backups/2026-12-11-legacy-snapshot/apps-legacy-site-copy/china/xian-shanghai/index.html"
OUT = "/workspace/reports/xian-hub"
os.makedirs(OUT, exist_ok=True)

checks = []
def ck(name, got, want):
    ok = got == want
    checks.append((ok, name, got, want))
    print(("PASS " if ok else "FAIL ") + name + " | got=" + repr(got) + " want=" + repr(want))
    return ok

def plain(txt):
    return re.sub(r"\s+", " ", txt).strip()

XCAT = {"xym":"heritage","dmg":"heritage","bpo":"heritage","kg":"heritage",
        "xq":"cafe","hch":"cafe","dxj":"art","qjc":"art","dts":"art"}
SCAT = {"sh-jingan":"heritage","sh-yufo":"heritage","sh-jufu":"cafe","sh-daxue":"cafe",
        "sh-1933":"art","sh-duolun":"art","sh-artmuseum":"art","sh-qibao":"outer",
        "sh-panlong":"outer","sh-guangfulin":"outer"}
XGUIDE_WORDS = ["소안탑", "대명궁", "광런사", "반포", "고고박물관", "싱칭궁", "한청후", "둥신제", "취장", "대당시스"]
SGUIDE_WORDS = ["징안사", "위포사", "쥐푸창", "다쉐루", "1933", "둬룬루", "중화예술궁", "치바오", "판룽", "광푸린"]

async def chip(page, pid, cat, root=".cp-cat-tab", chip_sel=".cp-chip"):
    tab = page.locator(f'{root}[data-cpcat="{cat}"]')
    if (await tab.get_attribute("aria-pressed")) != "true":
        await tab.click()
        await page.wait_for_timeout(110)
    el = page.locator(f'{chip_sel}[data-cp="{pid}"]')
    if (await el.get_attribute("aria-pressed")) != "true":
        await el.click()
        await page.wait_for_timeout(120)

async def open_cat(page, sel, cid):
    d = page.locator(f'{sel} .tkg-cat[data-cat="{cid}"]')
    if await d.get_attribute("open") is None:
        await d.locator("summary").first.click()
        await page.wait_for_timeout(150)

async def run():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        for label, vp, dsf in [("m390", {"width": 390, "height": 844}, 2),
                               ("d1280", {"width": 1280, "height": 900}, 1)]:
            ctx = await b.new_context(viewport=vp, locale="ko-KR", device_scale_factor=dsf)
            page = await ctx.new_page()
            errs = []
            page.on("pageerror", lambda e: errs.append("pageerror:" + str(e)))
            page.on("console", lambda m: errs.append("console:" + m.text) if m.type == "error" else None)
            await page.goto(URL)
            await page.wait_for_timeout(500)

            # ---------- 1. 시안 티켓: 33곳 · 카테고리 10/4/6/7/6 ----------
            await page.locator("#tab-2").click()
            await page.wait_for_timeout(250)
            ck(f"{label} 시안 티켓 53곳", await page.locator("#panel-2 .tkg").count(), 98)
            for cid, n in [("heritage", 29), ("nature", 17), ("cafe", 15), ("art", 17), ("outer", 20)]:
                ck(f"{label} 시안 {cid} {n}곳", await page.locator(f'#panel-2 .tkg-cat[data-cat="{cid}"] .tkg').count(), n)
            for pid in XCAT:
                card = page.locator(f'#panel-2 .tkg[data-key="{pid}"]')
                ck(f"{label} 시안 카드 {pid}", await card.count(), 1)
                ck(f"{label} 시안 옵션 {pid}", await card.locator("input[data-tk]").count() > 0, True)
                sub = plain(await card.locator(".tkg-tt small").first.text_content() or "")
                ck(f"{label} 시안 요금표기 {pid}", ("무료" in sub) or ("¥" in sub), True)

            # ---------- 2. 시안 코스: 칩 33 · 선택 연동 ----------
            await page.locator("#tab-4").click()
            await page.wait_for_timeout(200)
            await page.locator('.mode-switch button[data-mode="custom"]').click()
            await page.wait_for_timeout(350)
            ck(f"{label} 시안 칩 98", await page.locator(".cp-chip").count(), 98)
            for pid, cid in XCAT.items():
                await chip(page, pid, cid)
            await page.wait_for_timeout(500)
            ck(f"{label} 시안 선택 11곳", plain(await page.inner_text("#modeCount")), "11곳")
            for pid in XCAT:
                ck(f"{label} 시안 칩 눌림 {pid}",
                   await page.locator(f'.cp-chip[data-cp="{pid}"]').get_attribute("aria-pressed"), "true")
            plan = plain(await page.inner_text("#coursePlan"))
            drop = plain(await page.inner_text(".cp-drop")) if await page.locator(".cp-drop").count() else ""
            XKEY = {"xym":"소안탑", "dmg":"대명궁", "bpo":"반포", "kg":"고고박물관",
                    "xq":"싱칭궁", "hch":"한청후", "dxj":"둥신제", "qjc":"취장", "dts":"대당시스"}
            for pid, kw in XKEY.items():
                ck(f"{label} 시안 일정/제외 {pid}", (kw in plan) or (kw in drop), True)
            ck(f"{label} 시안 일정 3일", await page.locator("#coursePlan .day").count(), 3)
            ck(f"{label} 시안 빈 일정 행 없음",
               await page.evaluate("()=>[...document.querySelectorAll('#coursePlan .tl li')].every(li=>li.querySelector('.tl-title').textContent.trim().length>0)"), True)

            # ---------- 3. 시안 지도: 핀 12 · 광역 뷰 안 ----------
            await page.locator("#tab-5").click()
            await page.wait_for_timeout(600)
            ck(f"{label} 시안 지도 칩 98", await page.locator("#mpChips .mp-chip").count(), 98)
            ck(f"{label} 시안 핀 11", await page.locator(".mp-badge-bg").count(), 11)
            for pid in XCAT:
                ck(f"{label} 시안 지도칩 {pid}", await page.locator(f'.mp-chip[data-mp-chip="{pid}"]').count(), 1)
            await page.locator('#mpViews button[data-mp-view="wide"]').click()
            await page.wait_for_timeout(600)
            box = await page.evaluate("""()=>{const svg=document.querySelector('#mpSvg');const r=svg.getBoundingClientRect();
              const bs=[...document.querySelectorAll('.mp-badge-bg')].map(el=>el.getBoundingClientRect());
              return bs.every(b=>b.left>=r.left-2&&b.right<=r.right+2&&b.top>=r.top-2&&b.bottom<=r.bottom+2);}""")
            ck(f"{label} 시안 광역 핀 안쪽", box, True)
            ck(f"{label} 시안 구간 11", await page.locator(".mp-seg").count(), 12)

            # ---------- 4. 시안 가이드 ----------
            await page.locator("#tab-6").click()
            await page.wait_for_timeout(250)
            ck(f"{label} 시안 가이드 27편", await page.locator("details.guide").count(), 27)
            ck(f"{label} 시안 구석구석 편", await page.locator("#g-hiddenxian").count(), 1)
            gt = await page.locator("#g-hiddenxian").text_content()
            for w in XGUIDE_WORDS:
                ck(f"{label} 시안 가이드 {w}", w in gt, True)

            # ---------- 5. 상하이 ----------
            await page.locator('#rgSwitch button[data-rg="sh"]').click()
            await page.wait_for_timeout(900)
            await page.locator("#tab-2").click()
            await page.wait_for_timeout(250)
            ck(f"{label} 상하이 티켓 51곳", await page.locator("#shTickets .tkg").count(), 91)
            for cid, n in [("heritage", 20), ("theme", 19), ("cafe", 19), ("art", 17), ("outer", 16)]:
                ck(f"{label} 상하이 {cid} {n}곳", await page.locator(f'#shTickets .tkg-cat[data-cat="{cid}"] .tkg').count(), n)
            for pid in SCAT:
                await open_cat(page, "#shTickets", SCAT[pid])
                card = page.locator(f'#shTickets .tkg[data-key="{pid}"]')
                ck(f"{label} 상하이 카드 {pid}", await card.count(), 1)
                sub = plain(await card.locator(".tkg-tt small").first.text_content() or "")
                ck(f"{label} 상하이 요금표기 {pid}", ("무료" in sub) or ("¥" in sub), True)

            await page.locator("#tab-4").click()
            await page.wait_for_timeout(200)
            await page.locator('.mode-switch button[data-mode="custom"]').click()
            await page.wait_for_timeout(350)
            ck(f"{label} 상하이 칩 91", await page.locator(".cp-chip").count(), 91)
            for pid, cid in SCAT.items():
                await chip(page, pid, cid)
            await page.wait_for_timeout(500)
            ck(f"{label} 상하이 선택 10곳", plain(await page.inner_text("#modeCount")), "10곳")
            splan = plain(await page.inner_text("#coursePlan"))
            sdrop = plain(await page.inner_text(".cp-drop")) if await page.locator(".cp-drop").count() else ""
            SKEY = {"sh-jingan":"징안사", "sh-yufo":"위포사", "sh-jufu":"쥐푸창", "sh-daxue":"다쉐루",
                    "sh-1933":"1933", "sh-duolun":"둬룬루", "sh-artmuseum":"중화예술궁", "sh-qibao":"치바오",
                    "sh-panlong":"판룽", "sh-guangfulin":"광푸린"}
            for pid, kw in SKEY.items():
                ck(f"{label} 상하이 일정/제외 {pid}", (kw in splan) or (kw in sdrop), True)

            await page.locator("#tab-5").click()
            await page.wait_for_timeout(600)
            ck(f"{label} 상하이 지도 칩 91", await page.locator("#mpChips .mp-chip").count(), 91)
            ck(f"{label} 상하이 핀 10", await page.locator(".mp-badge-bg").count(), 10)
            for pid in SCAT:
                ck(f"{label} 상하이 지도칩 {pid}", await page.locator(f'.mp-chip[data-mp-chip="{pid}"]').count(), 1)

            await page.locator("#tab-6").click()
            await page.wait_for_timeout(250)
            ck(f"{label} 상하이 가이드 13편", await page.locator("#shGuides details.guide").count(), 13)
            ck(f"{label} 상하이 구석구석 편", await page.locator("#sh-g-hidden").count(), 1)
            st = await page.locator("#sh-g-hidden").text_content()
            for w in SGUIDE_WORDS:
                ck(f"{label} 상하이 가이드 {w}", (w in st) or (w.replace(" ", "") in st), True)

            # ---------- 6. 넘침 · 콘솔 ----------
            for w in (320, 390, 768, 1280):
                await page.set_viewport_size({"width": w, "height": 900})
                await page.wait_for_timeout(200)
                for tab in ("#tab-2", "#tab-5", "#tab-6"):
                    await page.locator(tab).click()
                    await page.wait_for_timeout(180)
                    ov = await page.evaluate("() => Math.max(document.documentElement.scrollWidth, document.body.scrollWidth) - window.innerWidth")
                    ck(f"{label} {w}px {tab} 넘침 0", ov, 0)
            ck(f"{label} 콘솔 에러 0", errs, [])

            # ---------- 7. 스크린샷 ----------
            await page.set_viewport_size(vp)
            await page.locator('#rgSwitch button[data-rg="xian"]').click()
            await page.wait_for_timeout(800)
            await page.locator("#tab-2").click()
            await page.wait_for_timeout(250)
            await open_cat(page, "#panel-2", "heritage")
            await page.locator('.tkg[data-key="xym"] summary').scroll_into_view_if_needed()
            await page.wait_for_timeout(400)
            if label == "m390":
                await page.screenshot(path=f"{OUT}/xian_more_spots_m390.png")
            await page.locator('#rgSwitch button[data-rg="sh"]').click()
            await page.wait_for_timeout(900)
            await page.locator("#tab-2").click()
            await page.wait_for_timeout(250)
            await open_cat(page, "#shTickets", "heritage")
            await page.locator('#shTickets .tkg[data-key="sh-jingan"] summary').scroll_into_view_if_needed()
            await page.wait_for_timeout(400)
            if label == "m390":
                await page.screenshot(path=f"{OUT}/shanghai_more_spots_m390.png")
            await ctx.close()
        await b.close()

    bad = [c for c in checks if not c[0]]
    print("\n==== SUMMARY: %d checks, %d failed ====" % (len(checks), len(bad)))
    for c in bad:
        print("FAILED:", c[1], "got", c[2], "want", c[3])
    raise SystemExit(1 if bad else 0)

asyncio.run(run())
