"""시안 허브 — 로컬 8곳+외곽 6곳·5카테고리 세분화·양방향 연동·근교 동선 검증 (2026-12-07, 6탭 재편)."""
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

def money(txt, label):
    m = re.search(label + r"\s*¥([\d,]+)", txt)
    return int(m.group(1).replace(",", "")) if m else None

LOCALS = ["laocaichang", "defuxiang", "shunchengxiang", "taiyangmiaomen", "dahua1935", "xicang", "xiying", "yongxingfang"]
OUTER = ["yuanjiacun", "nanwutai", "cuihuashan", "qinlingzoo", "famensi", "qianling"]
CATTITLES = ["대표 유적·박물관", "시내 산·공연·테마", "카페거리·골목 산책", "예술구·로컬시장·야식", "시안 외곽·근교"]
EXPECT = {
    "south": ["라오차이창 창의거리", "순청항·서원문 골목", "성벽 일몰 자전거 1시간", "더푸샹·샹쯔먀오제 카페거리"],
    "market": ["시창 시장·문창공원", "타이양먀오먼 카페골목"],
    "qujiang": ["섬서역사박물관 상설관", "대자은사·대안탑", "시잉 영화단지"],
    "north": ["다화1935 예술거리", "융싱팡·사금교 로컬 미식"],
    "west": ["09:00 건릉 주묘(무자비)", "13:30 건릉 → 법문사", "14:30 법문사 문화경구"],
}

CAT_OF = {
    "bmy":"heritage","wall":"heritage","tower":"heritage","museum":"heritage","indoor":"heritage",
    "hq":"nature","pagoda":"nature","furong":"nature","huashan":"nature",
    "laocaichang":"cafe","defuxiang":"cafe","shunchengxiang":"cafe","taiyangmiaomen":"cafe",
    "dahua1935":"art","xicang":"art","xiying":"art","yongxingfang":"art",
    "yuanjiacun":"outer","nanwutai":"outer","cuihuashan":"outer","qinlingzoo":"outer","famensi":"outer","qianling":"outer",
}

async def open_tkcat(page, cid):
    d = page.locator(f'.tkg-cat[data-cat="{cid}"]')
    if await d.get_attribute("open") is None:
        await d.locator("summary").first.click()
        await page.wait_for_timeout(160)

async def open_group(page, key):
    await open_tkcat(page, CAT_OF.get(key, "heritage"))
    d = page.locator(f'.tkg[data-key="{key}"]')
    if await d.get_attribute("open") is None:
        await d.locator("summary").click()
        await page.wait_for_timeout(180)

async def chip(page, pid, want):
    catmap = {"bmy":"heritage","wall":"heritage","tower":"heritage","museum":"heritage","indoor":"heritage",
              "hq":"nature","pagoda":"nature","furong":"nature","huashan":"nature",
              "laocaichang":"cafe","defuxiang":"cafe","shunchengxiang":"cafe","taiyangmiaomen":"cafe",
              "dahua1935":"art","xicang":"art","xiying":"art","yongxingfang":"art",
              "yuanjiacun":"outer","nanwutai":"outer","cuihuashan":"outer","qinlingzoo":"outer","famensi":"outer","qianling":"outer"}
    cid = catmap.get(pid, "heritage")
    tab = page.locator(f'.cp-cat-tab[data-cpcat="{cid}"]')
    if (await tab.get_attribute("aria-pressed")) != "true":
        await tab.click()
        await page.wait_for_timeout(120)
    el = page.locator(f'.cp-chip[data-cp="{pid}"]')
    on = (await el.get_attribute("aria-pressed")) == "true"
    if on != want:
        await el.click()
        await page.wait_for_timeout(120)

async def plan_days(page):
    return await page.evaluate("""() => [...document.querySelectorAll('#coursePlan .day')].map(d => ({
        title: d.querySelector('h4').textContent,
        meta: d.querySelector('.day-meta').textContent,
        rows: [...d.querySelectorAll('.tl li')].map(li =>
          li.querySelector('.tnum').textContent + ' ' + li.querySelector('.tl-title').textContent)
    }))""")

async def scenario(page, on_ids, duration="d3"):
    await page.locator('#durSeg button[data-dur="%s"]' % duration).click()
    await page.wait_for_timeout(150)
    for pid in LOCALS + OUTER + ["wall", "bmy", "hq", "pagoda", "museum", "furong", "huashan", "tower", "indoor"]:
        await chip(page, pid, pid in on_ids)
    await page.wait_for_timeout(350)
    return await plan_days(page)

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
            await page.wait_for_timeout(400)

            # ---------- 1. 탭 02: 5카테고리 · 23곳 ----------
            await page.locator("#tab-2").click()
            await page.wait_for_timeout(200)
            ck(f"{label} 카테고리 5개", await page.locator(".tkg-cat").count(), 5)
            cats = [plain(x) for x in await page.locator(".tkg-cat > summary .tkc-tt b").all_inner_texts()]
            ck(f"{label} 카테고리 이름", cats, CATTITLES)
            ck(f"{label} 장소 53곳", await page.locator(".tkg").count(), 98)
            for cid, n in [("heritage", 29), ("nature", 17), ("cafe", 15), ("art", 17), ("outer", 20)]:
                got = await page.locator(f'.tkg-cat[data-cat="{cid}"] .tkg').count()
                ck(f"{label} {cid} {n}곳", got, n)
            ck(f"{label} 기본 합계", plain(await page.inner_text("#tkSum")), "2곳 · ¥219")
            ck(f"{label} 기본 예산", money(await page.inner_text("#budgetOut"), "총 예상 경비"), 1225)
            for key in LOCALS:
                sm = plain(await page.locator(f'.tkg[data-key="{key}"] .tkg-tt small').first.text_content() or "")
                ck(f"{label} {key} 무료 표기", "무료" in sm, True)
                badge = plain(await page.locator(f'.tkg[data-key="{key}"] [data-tkg-badge]').first.text_content() or "")
                ck(f"{label} {key} 배지 0", badge, "0")

            # ---------- 2. 탭 02 → 탭 04 (칩 23 · 카테고리 5) ----------
            await page.locator("#tab-4").click()
            await page.wait_for_timeout(150)
            await page.locator('.mode-switch button[data-mode="custom"]').click()
            await page.wait_for_timeout(300)
            ck(f"{label} 칩 53개", await page.locator(".cp-chip").count(), 98)
            ck(f"{label} 칩 카테고리 5개", await page.locator(".cp-cat").count(), 5)
            cpcats = plain(" ".join([(x or "") for x in await page.locator(".cp-cat-h").all_text_contents()]))
            for kw in ["대표 유적·박물관", "시내 산·공연·테마", "카페거리·골목 산책", "예술구·로컬시장·야식", "시안 외곽·근교"]:
                ck(f"{label} 칩 카테고리 {kw}", kw in cpcats, True)

            # ---------- 3. 칩 → 탭 02 동기화 (무료 로컬) ----------
            await chip(page, "laocaichang", True)
            await page.wait_for_timeout(250)
            ck(f"{label} 로컬 칩 켜짐", await page.locator('.cp-chip[data-cp="laocaichang"]').get_attribute("aria-pressed"), "true")
            await page.locator("#tab-2").click()
            await page.wait_for_timeout(200)
            ck(f"{label} 탭02 무료 체크", await page.locator('input[data-tk="lc-laocaichang"]').is_checked(), True)
            ck(f"{label} 무료 배지", plain(await page.locator('.tkg[data-key="laocaichang"] [data-tkg-badge]').first.text_content() or ""), "무료")
            ck(f"{label} 무료 합계 3곳", plain(await page.inner_text("#tkSum")), "3곳 · ¥219")
            ck(f"{label} 무료는 예산 불변", money(await page.inner_text("#budgetOut"), "총 예상 경비"), 1225)
            ck(f"{label} 카페 카테고리 카운트", plain(await page.inner_text('.tkc-n[data-cat-sum="cafe"]')), "1/15곳")
            ck(f"{label} 원장에 무료 줄 없음", "라오차이창" in (await page.inner_text("#budgetOut")), False)

            # 유료 옵션 얹기 → 배지·예산 반영
            await open_group(page, "laocaichang")
            await page.locator('.tkg[data-key="laocaichang"] label.opt:has(input[data-tk="lc-laocaichang-coffee"])').click()
            await page.wait_for_timeout(200)
            ck(f"{label} 카페 옵션 배지", plain(await page.locator('.tkg[data-key="laocaichang"] [data-tkg-badge]').first.text_content() or ""), "¥35")
            ck(f"{label} 카페 옵션 예산", money(await page.inner_text("#budgetOut"), "총 예상 경비"), 1260)
            await page.locator('.tkg[data-key="laocaichang"] label.opt:has(input[data-tk="lc-laocaichang-coffee"])').click()
            await page.wait_for_timeout(150)

            # 외곽 요금(탭 02) — 확인 뒤 되돌림
            await open_group(page, "qianling")
            await page.locator('.tkg[data-key="qianling"] label.opt:has(input[data-tk="lc-qianling"])').click()
            await page.wait_for_timeout(200)
            ck(f"{label} 건릉 배지 ¥80", plain(await page.locator('.tkg[data-key="qianling"] [data-tkg-badge]').first.text_content() or ""), "¥80")
            ck(f"{label} 외곽 체크 후 합계", plain(await page.inner_text("#tkSum")), "4곳 · ¥299")
            await page.locator('.tkg[data-key="qianling"] label.opt:has(input[data-tk="lc-qianling"])').click()
            await page.wait_for_timeout(150)
            await open_group(page, "famensi")
            await page.locator('.tkg[data-key="famensi"] label.opt:has(input[data-tk="lc-famensi"])').click()
            await page.locator('.tkg[data-key="famensi"] label.opt:has(input[data-tk="lc-famensi-shuttle"])').click()
            await page.wait_for_timeout(200)
            ck(f"{label} 법문사 58+20 배지", plain(await page.locator('.tkg[data-key="famensi"] [data-tkg-badge]').first.text_content() or ""), "¥78")
            await page.locator('.tkg[data-key="famensi"] label.opt:has(input[data-tk="lc-famensi"])').click()
            await page.locator('.tkg[data-key="famensi"] label.opt:has(input[data-tk="lc-famensi-shuttle"])').click()
            await page.wait_for_timeout(150)
            ck(f"{label} 외곽 되돌린 합계", plain(await page.inner_text("#tkSum")), "3곳 · ¥219")

            # ---------- 4. 탭 02 → 탭 04 (역방향) ----------
            await open_group(page, "xicang")
            await page.locator('.tkg[data-key="xicang"] label.opt:has(input[data-tk="lc-xicang"])').click()
            await page.wait_for_timeout(250)
            await page.locator("#tab-4").click()
            await page.wait_for_timeout(250)
            ck(f"{label} 탭02→칩 시창", await page.locator('.cp-chip[data-cp="xicang"]').get_attribute("aria-pressed"), "true")
            ck(f"{label} 칩 배지 4곳", plain(await page.inner_text("#modeCount")), "4곳")

            # ---------- 5. 새로고침 유지 ----------
            await page.reload()
            await page.wait_for_timeout(500)
            await page.locator("#tab-4").click()
            await page.wait_for_timeout(250)
            ck(f"{label} 새로고침 칩 유지", await page.locator('.cp-chip[data-cp="laocaichang"]').get_attribute("aria-pressed"), "true")
            ck(f"{label} 새로고침 시창 유지", await page.locator('.cp-chip[data-cp="xicang"]').get_attribute("aria-pressed"), "true")

            # ---------- 6. 도보 동선 편성 4규칙 ----------
            days = await scenario(page, ["wall", "laocaichang", "shunchengxiang", "defuxiang"])
            rows = [r for d in days for r in d["rows"]]
            idx = [next((i for i, r in enumerate(rows) if t in r), -1) for t in EXPECT["south"]]
            ck(f"{label} 남부 동선 순서", idx, sorted(idx))
            ck(f"{label} 남부 동선 모두 편성", -1 in idx, False)
            same = any(all(any(t in r for r in d["rows"]) for t in EXPECT["south"]) for d in days)
            ck(f"{label} 남부 동선 하루", same, True)

            days = await scenario(page, ["xicang", "taiyangmiaomen"])
            same = any(all(any(t in r for r in d["rows"]) for t in EXPECT["market"]) for d in days)
            ck(f"{label} 시창→타이양먀오먼 하루", same, True)
            row = [r for d in days for r in d["rows"] if "시창" in r or "타이양먀오먼" in r]
            ck(f"{label} 오전 시창·오후 카페", row, ["08:30 시창 시장·문창공원", "14:20 타이양먀오먼 카페골목"])

            days = await scenario(page, ["pagoda", "museum", "xiying"])
            same = any(all(any(t in r for r in d["rows"]) for t in EXPECT["qujiang"]) for d in days)
            ck(f"{label} 곡강 권역 하루", same, True)

            days = await scenario(page, ["dahua1935", "yongxingfang"])
            row = sorted(r for d in days for r in d["rows"] if "다화1935" in r or "융싱팡" in r)
            ck(f"{label} 다화 오후·융싱팡 저녁", row, ["14:00 다화1935 예술거리", "18:30 융싱팡·사금교 로컬 미식"])
            ck(f"{label} 북부·야간 못 담김 없음", await page.locator(".cp-drop").count(), 0)

            # ---------- 6b. 외곽·근교 편성 ----------
            days = await scenario(page, ["qianling", "famensi"], "d4")
            west = [d for d in days if "서부 근교" in d["title"]]
            ck(f"{label} 서부 근교 하루", len(west), 1)
            wr = west[0]["rows"] if west else []
            ck(f"{label} 서부 출발", wr[0] if wr else "", "07:30 호텔 출발 · 서북 방면")
            ck(f"{label} 건릉 배장묘", "11:20 영태공주묘·의덕태자묘" in wr, True)
            widx = [next((i for i, r in enumerate(wr) if t in r), -1) for t in
                    ("09:00 건릉 주묘", "13:30 건릉 → 법문사", "14:30 법문사 문화경구")]
            ck(f"{label} 건릉→법문사 순서", widx, sorted(widx))
            ck(f"{label} 건릉→법문사 모두 있음", -1 in widx, False)
            ck(f"{label} 서부 입장료 138", "입장 ¥138" in (west[0]["meta"] if west else ""), True)

            days = await scenario(page, ["nanwutai", "cuihuashan"], "d4")
            titles = [d["title"] for d in days]
            ck(f"{label} 남오대 당일치기", "남오대 당일치기" in titles, True)
            ck(f"{label} 취화산 당일치기", "취화산 당일치기" in titles, True)
            ck(f"{label} 남부는 다른 날", titles.index("남오대 당일치기") != titles.index("취화산 당일치기"), True)

            days = await scenario(page, ["yuanjiacun"], "d4")
            ck(f"{label} 위안자춘 당일치기", any("위안자춘" in d["title"] for d in days), True)
            ck(f"{label} 위안자춘 무료 코스", money(await page.inner_text("#courseSummary"), "이 코스 입장료 약"), 0)

            await scenario(page, OUTER, "half")
            droptxt = plain(" ".join(await page.locator(".cp-drop").all_inner_texts()))
            for word in ["건릉", "법문사", "위안자춘", "남오대", "취화산", "진령 동물원"]:
                ck(f"{label} 반나절 {word} 미편성", word in droptxt, True)
            ck(f"{label} 반나절 미편성 사유", "반나절엔 무리" in droptxt, True)

            # 무료 로컬 코스 입장료 0
            await scenario(page, ["laocaichang", "shunchengxiang", "defuxiang", "xicang"])
            ck(f"{label} 로컬만 코스 입장료 0", money(await page.inner_text("#courseSummary"), "이 코스 입장료 약"), 0)
            ck(f"{label} 코스 무료 태그", await page.locator("#coursePlan .tag:has-text('무료')").count() > 0, True)

            # ---------- 7. 가이드 23편 · 신규 카드 ----------
            await page.locator("#tab-6").click()
            await page.wait_for_timeout(200)
            ck(f"{label} 가이드 27편", await page.locator("details.guide").count(), 27)
            ck(f"{label} 신규 가이드", await page.locator("#g-localwalk").count(), 1)
            gtxt = await page.locator("#g-localwalk").text_content()
            for word in ["라오차이창", "더푸샹", "순청항", "타이양먀오먼", "다화1935", "시창", "융싱팡"]:
                ck(f"{label} 가이드 {word}", word in gtxt, True)
            ghtml = await page.locator("#g-localwalk").inner_html()
            ck(f"{label} 외부 이미지 0", (ghtml.count("<img") + ghtml.count("http")), 0)
            ck(f"{label} 외곽 가이드", await page.locator("#g-outer").count(), 1)
            ogtxt = await page.locator("#g-outer").text_content()
            for word in ["위안자춘", "건릉", "법문사", "남오대", "취화산", "진령"]:
                ck(f"{label} 외곽 가이드 {word}", word in ogtxt, True)
            oghtml = await page.locator("#g-outer").inner_html()
            ck(f"{label} 외곽 가이드 외부 이미지 0", (oghtml.count("<img") + oghtml.count("http")), 0)
            await page.locator('.g-chip[data-filter="transit"]').click()
            await page.wait_for_timeout(200)
            ck(f"{label} 교통 필터 7편", await page.locator("details.guide:visible").count(), 7)
            ck(f"{label} 외곽 가이드 필터 포함", await page.locator("#g-outer").is_visible(), True)
            await page.locator('.g-chip[data-filter="sight"]').click()
            await page.wait_for_timeout(200)
            ck(f"{label} 명소 필터 8편", await page.locator("details.guide:visible").count(), 8)
            ck(f"{label} 신규 가이드 필터 포함", await page.locator("#g-localwalk").is_visible(), True)
            await page.locator('.g-chip[data-filter="all"]').click()
            await page.wait_for_timeout(150)

            # ---------- 8. 넘침 · 콘솔 ----------
            for w in (320, 390, 768, 1280):
                await page.set_viewport_size({"width": w, "height": 900})
                await page.wait_for_timeout(200)
                ov = await page.evaluate("() => Math.max(document.documentElement.scrollWidth, document.body.scrollWidth) - window.innerWidth")
                ck(f"{label} {w}px 넘침 0", ov, 0)
            ck(f"{label} 콘솔 에러 0", errs, [])

            # ---------- 스크린샷 ----------
            await page.set_viewport_size(vp)
            await page.locator("#tab-4").click()
            await page.wait_for_timeout(200)
            await scenario(page, ["wall", "laocaichang", "shunchengxiang", "defuxiang", "xicang", "taiyangmiaomen"])
            await page.locator(".mode-switch").scroll_into_view_if_needed()
            await page.wait_for_timeout(300)
            shot = f"{OUT}/local_spots_m390.png" if label == "m390" else f"{OUT}/local_spots_d1280.png"
            if label == "m390":
                await page.locator("#customPanel").screenshot(path=shot)
            else:
                await page.screenshot(path=shot)
            await page.locator("#customPanel").screenshot(path=f"{OUT}/local_spots_panel_{label}.png")
            await ctx.close()
        await b.close()

    bad = [c for c in checks if not c[0]]
    print("\n==== SUMMARY: %d checks, %d failed ====" % (len(checks), len(bad)))
    for c in bad:
        print("FAILED:", c[1], "got", c[2], "want", c[3])
    raise SystemExit(1 if bad else 0)

asyncio.run(run())
