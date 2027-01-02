/* Field Note — one engine for every hub.
   The four pages (ko-cn, ko-jp, en-cn, en-jp) carry no markup of their own except
   the shell; this file builds the identical 6-tab form for every language,
   country and city from the data block the page inlines. */
(function () {
  "use strict";

  /* ---------------------------------------------------------------- utils */
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  /* Text that reaches the screen is text only. Any markup left in a data string
     (a stray <b>, <br> from an older extract) is dropped here, so a tag can never
     be read as a tag nor printed as the letters "<b>". */
  var deTag = function (t) {
    return String(t == null ? "" : t)
      .replace(/<\s*br\s*\/?\s*>/gi, " ")
      .replace(/<\s*\/?\s*(?:b|i|u|em|strong|span|small|p|div|sup|sub|mark)\b[^>]*>/gi, "");
  };
  var esc = function (t) {
    return deTag(t).replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  };
  var BOOT = window.HUB_BOOT || {};
  var LANG = BOOT.lang === "en" ? "en" : "ko";
  /* the draft pages split traveller and resident setup, split outbound/return and
     take the dates from a calendar; the live hubs keep the earlier planner */
  var V2 = !!BOOT.planner2;
  var OFFLINE = !!BOOT.offline;   /* in the app nothing outside the page loads: skip the CDN map */
  /* the affiliate banner shows the shop's own logo: the site serves it from /assets,
     the mini-app carries it in its own folder (relative to the page) */
  var AD_LOGO = (OFFLINE ? "img/" : "/assets/hub/img/") + "reborngift-logo.png";
  var MAX_DAYS = 30;       /* the calendar decides the length, so the counter follows it up here */
  var LOCALE = LANG === "en" ? "en-US" : "ko-KR";
  var nf = function (n, d) {
    var v = Number(n) || 0;
    return v.toLocaleString(LOCALE, { minimumFractionDigits: d || 0, maximumFractionDigits: d || 0 });
  };
  var clamp = function (v, a, b, f) { v = parseFloat(v); if (!isFinite(v)) return f; return Math.min(b, Math.max(a, v)); };

  var D = null;            /* active country data */
  var STORE = {};          /* loaded countries by key */

  /* ---------------------------------------------------------------- v2.24.0 분할 로딩
     사이트 허브는 나라별 장소 JSON(/assets/hub/data/<lang>-<cc>.json)을 그 나라를 열 때 fetch 한다.
     페이지에 hub-data 가 인라인돼 있으면(미니앱) 예전처럼 그 데이터를 그대로 쓴다 — 오프라인 100% 호환.
     hub-meta 에는 세 나라 건수·도시·청크 주소와 «행정구역 인덱스»만 들어 있다. */
  var META = null;
  try { var metaEl = document.getElementById("hub-meta"); if (metaEl) META = JSON.parse(metaEl.textContent); } catch (e) { META = null; }
  var CHUNK_URLS = BOOT.chunks || {};
  var INFLIGHT = {};             /* cc -> fetch Promise (같은 나라를 두 번 부르지 않는다) */
  var ADMIN_INDEX_CACHE = {};    /* cc -> 행정구역 인덱스로 만든 가벼운 데이터셋 */
  var SWITCH_SEQ = 0;            /* 나라 전환 연타 — 마지막으로 누른 나라만 적용한다 */

  /* ---------------------------------------------------------------- strings */
  var I18N = {
    ko: {
      brandSub: "여행·출장 허브",
      langKo: "한국어", langEn: "English",
      countries: { cn: "중국", jp: "일본", kr: "한국" },
      tabs: ["경비·환율", "체크리스트", "가이드·FAQ", "티켓·체험", "코스 플래너", "동선 지도"],
      tabNums: ["01", "02", "03", "04", "05", "06"],
      han: ["經費", "準備", "指南", "票券", "行程", "地圖"],
      tabHeads: ["경비·환율 계산기", "출발 전 체크리스트", "가이드·FAQ", "티켓·체험 고르기", "코스 플래너", "동선 지도"],
      tabLeads: {
        money: function (d, c, opt) {
          opt = opt || {};
          var who = opt.all ? "전국" : (opt.label || c.name);
          if (d.meta && d.meta.key === "kr") return "<b>원(₩)</b> 기준 국내 여행 경비 — 숙박·식비·이동·공항과 고른 티켓을 한 장부에 모았습니다. " +
            who + " " + nf(d.countPlaces) + "곳의 입장료가 04 탭과 그대로 연결되고, 참고 환율(USD·CNY·JPY → KRW)도 함께 봅니다.";
          return "<b>" + d.meta.currency.code + "</b> 환율과 " +
            (d.meta.fee && d.meta.fee.mode === "platform" ? "200위안 기준 결제 수수료" : "카드 해외이용 수수료") +
            ", 숙박·식비·고른 티켓을 한 장부에 모았습니다. " +
            who + " " + nf(d.countPlaces) + "곳의 입장료가 04 탭과 그대로 연결됩니다.";
        },
        tickets: function (d, c) {
          return c.name + " " + d.countPlaces + "곳을 카테고리·지역·등급·별점·이름순 5가지로 보고, 고른 곳은 경비 계산서·코스·동선 지도에 바로 반영됩니다.";
        },
        check: function () { return "출발 전과 도착 후, 순서대로 확인하세요. 체크한 상태는 이 기기에 남습니다."; },
        planner: function (d, c) { return c.name + "을 여행자 코스 또는 거주자 주말 코스로 짜 봅니다. 고른 곳은 지도와 경비에 함께 반영됩니다."; },
        map: function () { return "핀을 누르거나 아래 칩을 눌러 순서대로 담으면 번호와 이동 시간이 붙습니다. 지도는 실제 도로(OpenStreetMap)로 뜨고, 안 뜨면 정적 지도로 대신합니다."; },
        guides: function (d, c) { return c.name + " 실전 가이드 " + d.countGuides + "편과 자주 묻는 질문, 현장 연락처를 한곳에 모았습니다."; }
      },
      money: {
        rateTitle: "환율 환산", rateSub: "CNY ↔ KRW, 어느 칸에 넣어도 반대쪽이 바뀝니다",
        rateLabel: "적용 환율 (원 / 1 단위)", rateHint: function (c, r) { return "1 " + c.code + " = <b>" + r + " 원</b> · 참고값이니 카드 명세와 비교하세요."; },
        localLabel: "현지 통화", krwLabel: "원화",
        quickTitle: "빠른 금액",
        feeTitle: "결제 수수료", feeSub: "해외카드로 낼 때 실제 청구액",
        feePlatform: "200위안 초과분의 3%", feeCard: "카드사 해외이용수수료",
        feeAmount: "결제 금액", feeRate: "수수료율 (%)",
        feeRows: function (a, f, cur, krw) {
          return '<div class="row"><span class="n">' + T.money.feeAmount + '</span><span class="v">' + cur + nf(a) + '</span></div>' +
            '<div class="row"><span class="n">' + (D.meta.fee.mode === "platform" ? T.money.feePlatform : T.money.feeCard) + '</span><span class="v">' + cur + nf(f, 1) + '</span></div>' +
            '<div class="row"><span class="n">청구 합계</span><span class="v">' + cur + nf(a + f, 1) + " · " + nf((a + f) * rate) + " 원</span></div>" +
            '<p class="tiny" style="margin:6px 0 0">' + krw + "</p>";
        },
        feeNotePlatform: "200위안 이하는 0원, 넘는 금액에만 3%가 붙습니다. 알리페이·위챗페이 모두 같습니다.",
        feeNoteCard: "일본은 플랫폼 수수료가 없습니다. 카드사 해외이용수수료(보통 1.5% 안팎)만 청구되니 명세서로 확인하세요.",
        budgetTitle: "1인 경비 계산기", budgetSub: "항공권 제외 · 고른 티켓 포함",
        hotel: "숙박 등급 (1박)", nights: "숙박 일수", food: "식비 (1일)", move: "교통 (1일)", people: "인원", airport: "공항 이동 (왕복)",
        lodging: "숙박", eating: "식비", localMove: "시내 교통", tickets: "고른 티켓", total: "총 경비",
        ticketPickHint: "04 탭에서 고른 티켓이 여기 더해집니다.", nightsUnit: "박",
        pricesFrom: function (all, main) { return "물가 참고값은 " + main + " 기준이며, " + all + " 중 어느 도시든 04 탭에서 고른 티켓은 그대로 합산됩니다."; },
        trendTitle: "최근 환율 추이", trendSub: "최근 10영업일", trendNote: "하나은행 고시 매매기준율 참고값입니다.",
        quickNoData: "값이 없습니다.",
        cities: "지역", allCities: "전체", pickCities: "지역은 여러 곳을 함께 켤 수 있습니다",
        multiNote: function (n, c) { return c + " " + n + "개 지역 통합"; },
        jump: "도시로 바로 가기",
        startTitle: "여행 시작·끝", startAirport: "출발·귀국 공항", startInclude: "출발 항공 포함",
        returnInclude: "귀국 항공 포함", departRow: "출발", returnRow: "귀국", arriveNote: "도착 후 시내 이동·체크인",
        returnNote: "출국 3시간 전 공항 도착 기준",
        originTitle: "출발·도착 기준", originNote: "이 허브는 한국 출발 기준입니다 — 첫날은 인천(ICN)·김포(GMP) 출발과 현지 도착일, 마지막 날은 출국 3시간 전 공항 도착 기준으로 일정을 짭니다.",
        intoCity: "한국 → 도시", outCity: "도시 → 한국", entryFlight: "입국 항공",
        linkTitle: "🚄·✈️ 도시 간 이동", linkHint: "선택한 도시 사이를 기차와 비행기로 비교합니다. 요금은 참고값입니다.",
        rail: "고속철", air: "항공", best: "추천", fastest: "최단", fareRef: "2등석 참고",
        flightRef: "편도 참고",
        noAir: "항공편이 거의 없어 기차를 권합니다", convenience: "역에서 역까지", doorToDoor: "공항 이동 포함 문에서 문까지",
        includeLink: "도시 간 이동비 반영", linkRow: "도시 간 이동"
      },
      places: {
        search: "장소·키워드 검색", clear: "지우기",
        views: { cat: "카테고리", area: "지역", grade: "등급", season: "계절", rate: "별점", name: "이름순" },
        all: "전체", free: "무료만",
        /* v2.18.0 — 검색 범위 칩(전체 / 장소검색 (검색 단어)). 04·06·검색 팝업 맨 위 */
        scopeLabel: "검색 범위", scopeAria: "검색 범위 — 전체 또는 장소검색",
        scopeSearch: function (q) { return "장소검색 (" + q + ")"; },
        scopeSearchEmpty: "장소검색 (검색어 없음)",
        scopeOff: "검색어 미적용 — 전체를 보고 있습니다",
        scopeEmptyHint: "장소를 검색할 단어를 입력하세요",
        /* 5대 상위 카테고리 (2026-12-26) — 명소·식당·카페·쇼핑·숙소·교통 */
        groupAria: "상위 카테고리", groupHint: "하나를 고르면 그 안의 세부 카테고리만 아래에 보입니다.",
        /* 계절 추천 — 2026-12-15 요청 */
        seasons: { all: "사계절", spring: "봄", summer: "여름", autumn: "가을", winter: "겨울" },
        seasonIcons: { all: "🗓", spring: "🌸", summer: "☀️", autumn: "🍂", winter: "❄️" },
        seasonHint: "그 계절에 특히 좋은 곳만 골라 봅니다. 계절 표시가 없는 곳은 사계절 언제나 좋습니다.",
        browseHint: "그룹 이름을 누르면 그 목록이 펼쳐지고, 아래 장소 목록은 카테고리별로 접혀 있습니다. 그룹을 누르면 그 장소들이 펼쳐집니다.",
        expandAll: "모두 펼치기", collapseAll: "모두 접기",
        rate4: "★4 이상", rate3: "★3 이상",
        detailMap: "위치", mapOpen: "지도 앱에서 열기",
        detailDir: "여기까지 길찾기",
        detailDirMe: "📍 내 위치에서 출발합니다 — 누르면 지도 앱 길찾기가 열립니다.",
        detailDirAuto: "출발지는 지도 앱이 지금 있는 곳으로 자동으로 잡습니다. 06 동선 지도에서 📍 내 위치를 누르면 내 위치에서 출발하는 길찾기로 바뀝니다.",
        count: function (n, m) { return nf(n) + " / " + nf(m) + "곳"; },
        empty: "조건에 맞는 곳이 없습니다. 필터를 풀거나 다른 단어로 찾아보세요.",
        addRoute: "＋ 동선에 담기", onRoute: "✓ 동선에 있음", rec: "👍 추천", recOn: "👍 추천함", detail: "상세",
        grade: function (g) { return "등급 " + g; },
        freePrice: "무료", min: "분", won: "원", perPerson: "1인",
        selected: function (n, fee, cur, krw) { return "<b>" + n + "곳</b> · " + cur + nf(fee) + " · " + nf(krw) + " 원"; },
        selBar: "고른 곳", goPlanner: "코스로", goMap: "지도로", clearSel: "비우기",
        optTitle: "티켓 옵션", optHint: "필요한 것만 체크하면 금액이 합산됩니다.",
        revTitle: "내 별점·후기", revPh: "한 줄 후기 (이 기기에만 저장됩니다)", revSave: "저장", revEmpty: "아직 후기가 없습니다.",
        detailWhat: "무엇인가", detailView: "무엇을 보나", detailTip: "현장 팁", detailPractical: "실전 정보",
        photo: "사진",
        noPhoto: "등록된 실제 사진이 없습니다",
        galPrev: "이전 사진", galNext: "다음 사진",
        galOf: function (i, n) { return "사진 " + i + " / " + n; },
        photoCount: function (n) { return "사진 " + n + "장"; },
        /* v2.20.0 — 폐업·휴관·변경 상태 배지(있을 때만). 평상시 장소에는 아무것도 표시하지 않는다 */
        statusLabels: { closed: "⛔ 폐업", temp_closed: "🚫 휴관", changed: "⚠️ 변경" },
        statusChecked: function (d) { return d + " 기준 확인 · 방문 전 공식 공지로 다시 확인하세요"; },
        hours: "운영", closed: "휴무", access: "가는 길", allow: "권장 시간", booking: "예약", best: "추천 시간", note: "메모",
        openMaps: "지도 앱에서 열기", bookmark: "클룩·트립닷컴", close: "닫기",
        recTitle: "🧭 함께 가면 좋은 추천 코스",
        recHint: "이곳과 같은 날 묶으면 동선이 좋은 곳입니다. ‘+ 담기’를 누르면 코스·동선 지도·경비에 바로 들어갑니다.",
        nearTitle: "📍 근처 추천 (명소 · 식당 · 숙소)",
        nearHint: "같은 도시에서 이곳에 가까운 순서입니다. 이름을 누르면 그 장소의 상세로 넘어갑니다.",
        nearSight: "근처 갈 만한 곳",
        nearFood: "근처 추천 식당",
        nearStay: "근처 추천 숙소",
        recAdd: "+ 담기", recAdded: "✓ 담김",
        recOpen: "상세 보기",
        affiliatePending: "제휴 링크는 준비 중입니다."
      },
      /* 제휴(어필리에이트) 고지 — 표시광고법상 경제적 이해관계를 링크 옆에 밝힌다 */
      aff: {
        label: "AD",
        note: "이 링크를 통해 예약하시면 운영자에게 소정의 제휴 수수료가 지급됩니다. (구매자 추가 부담·가격 차이 없음)",
        klookTitle: "클룩에서 티켓·투어 예매",
        klookSub: function (c, n) {
          return c + " " + n + "곳 가운데 입장권·투어·패스가 있는 곳은 클룩에서 예약합니다. 도시를 고르거나, 아래 장소 목록에서 ‘상세’를 열어 ‘예매’를 누르세요.";
        },
        klookCity: function (c) { return "클룩 " + c; },
        klookFind: "클룩에서 찾기",
        klookHint: "이 장소에서 실제로 예약할 수 있는 클룩 상품 페이지가 열립니다. 요금·재고·일정은 클룩에서 확인하세요."
      },
      /* 예매 사이트 선택 팝업 (2026-12-30, #34824) — 모든 예매 버튼이 이 팝업을 연다 */
      book: {
        label: "예매",
        kicker: "예매 · BOOK",
        title: "어디서 예매할까요?",
        sub: "사이트를 고르면 새 창에서 열립니다. 지금 예매할 수 있는 사이트만 보여 드립니다.",
        note: "일부 링크는 제휴 수수료를 받을 수 있습니다(구매 가격 동일).",
        close: "닫기",
        kinds: { ticket: "티켓·투어", hotel: "호텔 검색", flight: "항공권", train: "기차표" },
        sites: { trip: "트립닷컴", agoda: "아고다", klook: "클룩" }
      },
      /* 크몽 전자책 2종 — 02 체크리스트 맨 위 한 줄(자사 상품 · 외부 판매 페이지) */
      books: {
        aria: "필드노트 전자책 · 크몽",
        title: "출발 전 준비, PDF 한 권으로도",
        sub: "2027 중국·일본 가이드 2종 · 외부 판매 페이지(크몽 · 한국어)",
        cn: "중국편 42쪽", jp: "일본편 44쪽"
      },
      check: {
        progress: "진행률", next: "다음 할 일", allDone: "모두 완료 — 여권과 결제 수단만 다시 확인하세요.",
        reset: "체크 초기화", resetAsk: "체크를 모두 지울까요?", resetAsk2: "한 번 더 누르면 지웁니다", done: "완료",
        regional: "지역 맞춤",
        regionHint: "상단에서 지역을 선택하면 지역별 맞춤 체크리스트가 표시돼요"
      },
      planner: {
        modeTraveler: "여행자 코스", modeResident: "거주자·주말",
        startDay: "첫날 요일", days: "일수", presets: "추천 코스", myPlan: "내 일정",
        addHint: "04 탭에서 ‘＋ 동선에 담기’를 누르면 여기에 쌓입니다.",
        empty: "아직 담은 곳이 없습니다. 위 코스를 고르거나 04 탭에서 장소를 담아 보세요.",
        stops: "곳", day: "일차", movingTime: "이동 시간", movingDist: "이동 거리", move: "이동", entryTotal: "입장료 합계",
        interCity: "도시 간 이동", rail: "기차", air: "항공",
        share: "공유 링크 복사", shareText: "텍스트로 복사", clear: "비우기", copied: "복사했습니다",
        closedWarn: function (d, t) { return "⚠ " + d + "요일 휴무 가능 — " + t; },
        remove: "빼기",
        editTitle: "동선 순서·이동수단",
        editHint: "▲ ▼로 순서를 바꾸고, 🚩을 누르면 그 곳이 동선 1번(출발)이 됩니다.",
        rec: "추천 동선으로 정리", wantRec: "최단 순서로 다시 정리",
        moveUp: "위로", moveDown: "아래로", makeStart: "출발(1번)으로",
        startBadge: "출발", legMode: "이 구간 이동수단",
        planStartSet: "이 곳을 동선 1번(출발)으로 옮겼습니다.",
        planRecNeed: "세 곳 이상 담으면 추천 순서로 정리할 수 있습니다.",
        planRecDone: function (a, b) { return "추천 순서로 정리했습니다 — 이동 " + a + " → " + b; },
        planRecUndone: "정리 전 순서로 되돌렸습니다.",
        planUndo: "되돌리기", planNoUndo: "",
        transHint: "이동수단을 바꾸면 아래 이동 시간과 코스 플래너가 함께 바뀝니다.", transLabel: "이동수단",
        trTitle: "여행자 설정", resTitle: "거주자 설정",
        trSub: "출발일·귀국일과 공항을 고르면 항공편 안내와 코스 일차가 함께 맞춰집니다.",
        resSub: "현지 출발 기준입니다. 기간만 고르면 출입국 항공편 없이 코스를 바로 짤 수 있습니다.",
        resHint: "기간을 고르면 그만큼 일차 칸이 만들어집니다. 04 탭에서 장소를 담아 채우세요.",
        depDate: "출발일", retDate: "귀국일",
        dateHint: "날짜를 고르면 당일치기·1박 2일처럼 기간이 자동으로 계산됩니다.",
        periodNote: function (p) {
          return p.nights ? p.nights + "박 " + p.days + "일 코스 — Day 1부터 Day " + p.days + "까지 날짜가 붙습니다."
                         : "당일치기 코스 — 하루 일정으로 짜집니다.";
        },
        outTitle: "가는 편 (출발)", outSub: "출발지 → 도착지",
        inTitle: "오는 편 (귀국)", inSub: "도착지 → 귀국지",
        depHomeL: "출발 공항", arrL: "도착 공항", retFromL: "출발 도시 공항", retHomeL: "귀국 공항",
        retOn: "귀국 항공 포함", retOff: "귀국 항공을 뺐습니다 — 마지막 날 일정만 짭니다.",
        multiOn: "다른 도시·공항에서 귀국 (다구간)",
        multiHint: "체크하면 오는 편 출발 공항과 귀국 공항을 따로 고를 수 있습니다. 해제하면 가는 편과 같은 공항 왕복으로 돌아갑니다.",
        rtBadge: "왕복",
        rtNote: "가는 편과 같은 공항으로 돌아옵니다 — 가는 편을 바꾸면 자동으로 따라갑니다.",
        daysHint: "일수를 바꾸면 귀국일이 함께 바뀝니다.",
        direct: "직항", transfer: "환승",
        noRoute: "이 조합의 직항 정보가 없습니다. 검색에서 확인하세요.",
        dayTrip: "당일치기", dayTripDay: "당일 일정",
        returnLeg: "귀국", dateUnknown: "날짜 미지정",
        /* 일자별 숙소 — 2026-12-15 요청 */
        stayAdd: "🏨 숙소 등록", stayChange: "변경", stayClear: "숙소 지우기",
        stayCopy: "이전 날 숙소 그대로",
        stayName: "숙소 이름", stayNamePh: "예: 시로야마 호텔 가고시마",
        stayAddr: "주소 (호텔명·도로명)", stayAddrPh: "예: 시안시 옌타구 자오창로 12호",
        stayPickTitle: "허브 숙소에서 고르기", staySearch: "숙소명·지역 입력 후 조회 (예: 힐튼, 텐몬칸)",
        stayLookup: "숙소 조회", stayLookupHint: "가까운 숙소부터 보여 줍니다 — 목록에서 고르면 바로 지도에 적용됩니다.",
        staySearchBtn: "숙소 조회", staySavedTitle: "내 저장 숙소",
        staySearching: "숙소를 찾는 중…",
        stayNoResult: "찾은 숙소가 없습니다 — 아래에 이름과 주소로 등록하세요.",
        staySrcSaved: "저장됨", staySrcNear: "추천", staySrcHub: "추천", staySrcSearch: "검색",
        stayForget: "저장한 숙소 지우기",
        stayManual: "목록에 없으면 직접 등록하세요.",
        stayTel: "전화번호", stayTelPh: "예: +81-99-224-2211",
        stayNone: "허브 목록에 숙소가 없으면 아래에 이름과 주소로 등록하세요.",
        stayHint: "주소로 등록하면 좌표를 찾아 이동 시간과 06 동선 지도에 함께 넣습니다.",
        staySave: "저장", stayCancel: "취소",
        stayGeo: "주소를 찾는 중…",
        stayGeoNone: "주소를 찾지 못했습니다 — 이름과 주소는 저장하고, 지도·이동 시간에는 넣지 않습니다.",
        stayGeoOff: "앱 안에서는 주소 검색이 되지 않습니다 — 이름과 주소만 저장합니다.",
        staySaved: "숙소를 저장했습니다.", stayCleared: "숙소를 지웠습니다.",
        stayCopied: "이전 날 숙소를 그대로 가져왔습니다.",
        stayNeed: "숙소 이름이나 주소를 넣어 주세요.",
        stayNoCoord: "좌표 없음",
        checkIn: "체크인 · 짐 맡기기", checkOut: "체크아웃 · 짐 찾기",
        leaveStay: "숙소에서 출발", arriveStay: "숙소 도착",
        /* 🚗 차량 유무 — 2026-12-15 요청 */
        carLabel: "차량", carNo: "없음 · 대중교통", carYes: "있음 · 자차·렌터카", carAll: "모든 일차에도 적용",
        firstRoute: "첫날 경로", lastRoute: "마지막 날 경로",
        firstStay: "공항 → 숙소 → 첫 일정", firstDirect: "공항 → 첫 일정 (바로)",
        lastStay: "마지막 일정 → 숙소 → 공항", lastDirect: "마지막 일정 → 공항 (바로)",
        routeNeedStay: "숙소를 등록하면 숙소 경유를 고를 수 있습니다.",
        /* 추천 코스 — 지금 고른 여행기간·숙소에 맞춘 한 벌 (2026-12-15 요청) */
        fitTitle: function (p, byStay, ft) {
          var name = !p || p.days === 1 ? "당일치기 맞춤 코스" : p.nights + "박 " + p.days + "일 맞춤 코스";
          var t = [];
          if (ft && ft.dep) t.push("출발 " + ft.dep);
          if (ft && ft.ret) t.push("귀국 " + ft.ret);
          return "✨ " + name + (byStay ? " · 숙소 기준" : "") + (t.length ? " · " + t.join("·") + " 맞춤" : "");
        },
        fitSub: function (byStay, p, ft) {
          var span = p && p.days > 1 ? "출발일·귀국일" : "고른 기간";
          var base = byStay ? "등록한 숙소에서 가까운 곳부터 " + span + "에 맞춰 골랐습니다 — 누르면 날짜·숙소는 그대로 일정만 채웁니다."
                            : span + "에 맞춰 날마다 가까운 곳끼리 골랐습니다 — 누르면 일정을 채웁니다.";
          if (!ft) return base;
          var bits = [];
          if (ft.startTxt) bits.push("첫날 " + ft.startTxt + " 시작 " + (ft.first ? ft.first + "곳" : "체크인만"));
          if (ft.arriveByTxt && ft.last != null) bits.push("마지막 날 " + ft.arriveByTxt + " 공항 도착 " + (ft.last ? ft.last + "곳" : "이동만"));
          return bits.length ? base + " 항공 시간에 맞춰 " + bits.join(" · ") + "입니다." : base;
        },
        fitDone: "맞춤 코스를 일정에 채웠습니다.",
        /* 항공기 출발시간 — 2026-12-16 요청: "일정 추천 시 항공기 출발시간을 입력하고
           그 시간에 맞게 추천일정을 만들어줘" */
        depTimeL: "출발시간 (선택)", retTimeL: "귀국 출발시간 (선택)",
        timeHint: "비워 두면 09:00 시작 기준으로 짭니다.",
        depTimeNote: function (arrive, start) { return "현지 도착 약 " + arrive + " · 일정 시작 " + start + " 기준"; },
        retTimeNote: function (by) { return "공항 도착 권장 " + by + " (출발 2시간 30분 전)"; },
        planStartNote: function (arrive, start) {
          return "✈ 현지 도착 약 " + arrive + " · 일정은 " + start + "부터 (입국·수하물·이동 여유 75분 포함)";
        },
        retOk: function (by, end) { return "✈ 공항 도착 권장 " + by + " — 일정이 " + end + "에 끝나 여유가 있습니다."; },
        retLate: function (leaveBy, by) {
          return "⚠ 일정이 늦습니다 — 공항 이동은 " + leaveBy + "까지 시작해야 합니다 (도착 권장 " + by + "). 마지막 날 일정을 줄여 주세요.";
        }
      },
      map: {
        trans: { transit: "대중교통", walk: "도보", drive: "차" },
        pins: "지도 핀", chips: "지도 밖에서 고르기", legs: "구간별 이동",
        dayFilter: "일자별", allDays: "전체",
        dayN: function (i) { return (i + 1) + "일차"; },
        dayEmpty: "이 날은 아직 동선이 없습니다",
        dayEmptyHint: "05 코스 플래너에서 장소를 담거나 숙소를 등록하면 이 지도에 ✈·🏨와 함께 그려집니다.",
        addTwo: "두 곳 이상 담으면 구간 이동 시간이 나옵니다. 담은 순서가 동선 순서입니다.",
        recBtn: "추천 동선으로 정리", orderBtn: "순서·출발 바꾸기",
        totalMove: "총 이동 시간", reset: "동선 비우기", fit: "전체 보기",
        /* 차로 가는 구간의 노선 안내 — 2026-12-15 요청 */
        driveRoute: "차량 노선", driveAria: "지도 앱에서 차량 길찾기 열기",
        km: "km", m: "m", min: "분", zoomIn: "확대", zoomOut: "축소",
        originLabel: "출발", openInMaps: "지도 앱에서 열기",
        me: "내 위치", meAria: "내 위치로 지도 이동", meLocating: "내 위치를 확인하는 중…",
        meDenied: "위치 권한이 거부되었습니다. 브라우저 주소창의 위치 허용을 켜 주세요.",
        meUnsupported: "이 브라우저에서는 위치를 받을 수 없습니다. 지도 앱의 내 위치를 이용해 주세요.",
        meUnavailable: "위치 정보를 받을 수 없습니다. 기기 위치 서비스가 켜져 있는지 확인해 주세요.",
        meFailed: "위치를 확인하지 못했습니다. 야외에서 다시 눌러 주세요.",
        meDone: function (d) { return d ? "내 위치 표시 · 오차 약 " + d + "m" : "내 위치를 표시했습니다."; },
        /* 길찾기 모드(대중교통·도보·택시)와 내 위치 → 목적지 (v2.17.0) */
        dir: { transit: "대중교통", walk: "도보", drive: "택시" },
        dirAria: function (m, to) { return m + " 길찾기" + (to ? " — " + to : "") + " · 지도 앱에서 열기"; },
        mrFrom: "내 위치 →",
        mrDestAria: "목적지 고르기",
        mrStraight: "직선거리",
        mrEta: "어림 이동시간",
        mrApprox: function (t) { return "약 " + t; },
        mrEtaNote: "직선거리와 평균 속도(도보 4.6km/h · 차 24km/h · 대중교통 17km/h+대기 8분)로 낸 참고값입니다. 실제 노선·정류장·환승은 지도 앱에서 확인하세요.",
        mrFarNote: "40km가 넘는 장거리라 이동시간 어림값은 접었습니다 — 이 수치는 직선거리입니다. 실제 경로는 지도 앱에서 확인하세요.",
        mrNear: "가까운 역·정류장 안내",
        mrMetro: "지하철·전차역",
        mrFromDest: function (d) { return "목적지에서 " + d; },
        mrNoTarget: "동선에 목적지를 담으면 내 위치에서 가는 길을 여기에 알려 줍니다.",
        /* 지도 안 상위 카테고리 필터 (2026-12-26) */
        groupLabel: "카테고리",
        groupEmpty: function (n) { return "이 지역에는 ‘" + n + "’ 장소가 없습니다."; },
        groupEmptyHint: "다른 카테고리나 지역을 골라 보세요.",
        filterEmpty: "고른 필터에 맞는 장소가 이 지역에 없습니다.",
      },
      metro: {
        tabRoute: "🗺️ 동선 지도", tabMetro: "🚇 지하철 노선도", views: "동선 지도 보기",
        city: "지역", lines: "노선", all: "전체 선택", none: "전체 해제", fit: "도시 전체",
        count: function (l, s) { return l + "개 노선 · " + s + "개 역"; },
        note: "체크한 노선만 진하게 보이고 노선 번호가 선로 위에 붙습니다. 역 표시를 누르면 역 주변 지도와 가까운 허브 장소가 열립니다.",
        zoomHint: "확대하면 역명이 함께 나옵니다.",
        transfer: "환승",
        missing: function (n) { return n + "에는 지하철이 없어 버스·BRT로 이동합니다."; },
        missingHint: "위에서 다른 여행지를 함께 고르면 그 도시의 노선도가 나옵니다.",
        src: "노선·역 데이터 © OpenStreetMap 기여자 · 노선 색은 각 도시 공식 색",
        close: "닫기", empty: "노선 정보를 불러오지 못했습니다.",
        stopMap: function (n) { return n + " 역 주변 지도"; },
        stopNear: "역 주변 장소", stopNearHint: "반경 2km · 가까운 순",
        stopNone: "반경 2km 안에 허브에 등록된 장소가 없습니다. 지도를 옮겨 주변을 살펴보세요.",
        stopRadius: "반경 2km", stopCenter: "🚇 역 중심",
        stopAdd: "+ 담기", stopAdded: "✓ 담김"
      },
      guides: {
        all: "전체", read: "전문 읽기", faq: "자주 묻는 질문", sos: "🆘 현장 긴급 연락처",
        common: "공통", altVersions: "도시별 안내:",
        feedback: "의견·오류 제보", fbBody: "남길 내용", fbSend: "비공개로 보내기",
        fbDone: "접수되었습니다. 확인 후 반영하겠습니다.", fbEmpty: "내용을 먼저 적어 주세요.",
        phrases: "한마디", empty: "이 도시의 가이드가 아직 없습니다."
      },
      itr: {
        fab: "통역기", title: "실전 통역기", dirLabel: "통역 방향",
        modeOut: function (u, l) { return u + " → " + l; },
        modeIn: function (l, u) { return l + " → " + u; },
        inputOut: "내가 할 말", inputIn: "상대가 한 말",
        phOut: "예: 가장 가까운 지하철역이 어디예요?", phIn: "예: 到了",
        go: "번역", micSay: "🎤 말하기", micListen: "🎤 듣기",
        big: "여기에 크게 나옵니다", bigHint: "원터치 회화를 누르거나, 아래에 문장을 넣어 번역하세요.",
        speak: "🔊 발음", speakFirst: "먼저 문장을 고르거나 번역해 주세요.",
        show: "🔎 크게", showBack: "↩ 작게",
        chipsOut: "원터치 회화 — 누르면 상대 언어로 크게 뜨고 발음이 나옵니다",
        chipsIn: "상대가 자주 하는 말 — 눌러서 뜻과 발음을 확인하세요",
        loading: "번역 중…", empty: "문장을 먼저 넣어 주세요.",
        noMic: "이 브라우저는 음성인식을 지원하지 않습니다. 아래에 직접 입력하거나 원터치 회화를 눌러 주세요.",
        micDenied: "마이크 사용이 막혀 있습니다. 주소창의 마이크 권한을 허용하거나 직접 입력해 주세요.",
        micOn: "듣는 중… 말씀하세요.",
        errNet: "번역 서버에 닿지 않습니다. 인터넷을 확인하거나 아래 원터치 회화를 그대로 쓰세요.",
        errQuota: "오늘 무료 번역 한도를 다 썼습니다. 원터치 회화와 발음은 그대로 되고, 내일 다시 열립니다.",
        errApi: "번역 서버가 잠시 응답하지 않습니다. 잠시 뒤 다시 눌러 주세요.",
        note: "무료 번역(MyMemory)이라 1~2초 걸리고 하루 사용 한도가 있습니다. 원터치 회화와 발음 듣기는 인터넷 없이도 됩니다."
      },
      dock: {
        search: "장소 검색", feedback: "의견·제보",
        searchTitle: "어느 탭에서든 장소 찾기",
        empty: "이름·지역·태그로 바로 찾습니다.",
        none: "맞는 곳이 없습니다. 다른 단어로 찾아보세요.",
        found: function (n) { return n + "곳이 맞습니다."; },
        foundOff: function (n) { return "검색 결과 " + n + "곳 — 검색어 미적용 중(목록·지도에 적용 안 됨)"; },
        seeAll: function (n) { return "04 탭에서 " + n + "곳 보기"; },
        more: function (n) { return "외 " + nf(n) + "곳"; },
        apply: "확인", close: "취소",
        draftHint: "수정한 검색어는 「확인」을 누르면 이 내용으로 적용됩니다."
      },
      load: {
        boot: "허브를 불러오는 중…",
        loading: function (name) { return name + " 장소 데이터를 불러오는 중…"; },
        switching: function (name) { return name + " 데이터를 불러오는 중…"; },
        errorTitle: function (name) { return name + " 장소 데이터를 불러오지 못했습니다"; },
        errorBody: "네트워크 연결을 확인한 뒤 다시 시도해 주세요. 인터넷이 끊겨 있어도 이미 불러온 나라는 그대로 볼 수 있습니다.",
        switchError: function (name) { return name + " 데이터를 불러오지 못했습니다. 연결을 확인하고 다시 시도해 주세요."; },
        retry: "다시 시도", retrying: "다시 불러오는 중…",
        loadingAria: "불러오는 중"
      },
      foot: {
        line1: "필드노트 · 여행·출장 허브 — 요금과 운영시간은 2026년 12월 현지 안내 기준 참고값입니다. 방문 전 공식 안내를 다시 확인하세요.",
        line2: "지도 데이터 © OpenStreetMap 기여자 · 정적 지도는 같은 데이터로 미리 그린 그림입니다.",
        credit: "만든 곳: 필드노트 (Field Note)"
      },
      units: { yen: "엔", yuan: "위안" },
      admin: {
        world: "세계",
        worldAria: "세계지도 — 등록된 국가 중국 · 일본",
        worldHint: "",
        provinces: "일반 성",
        municipalities: "직할시",
        prefectures: "현",
        level: { country: "국가", province: "성", municipality: "직할시", prefecture: "현", city: "시", cityJp: "시·정·촌", district: "구·현", districtJp: "지구·동네", place: "장소" },
        placesUnit: "곳",
        searchPh: "성·직할시·시·구·현 검색 (예: 산시성, 황푸구)",
        searchAria: "지역 검색",
        clear: "지우기",
        noHit: "일치하는 지역이 없습니다.",
        hitRegions: "지역",
        selected: "선택한 지역",
        clearSel: "모두 해제",
        unsel: function (l) { return l + " 선택 해제"; },
        crumbAria: "행정구역 경로",
        wholeLevel: "이 단계 전체 보기",
        btn: "지역 선택",
        title: "지역 선택",
        kicker: "FIELD NOTE · REGIONS",
        close: "닫기",
        reset: "초기화",
        save: "저장",
        tip: "한 번 누르면 선택 · 두 번 누르면 그 안으로 확대 · 저장을 눌러 적용합니다.",
        mapAria: "지역 지도 — 지도를 눌러 지역을 고릅니다",
        zoomAria: "지도 확대·축소",
        zoomIn: "확대",
        zoomOut: "축소",
        countriesAria: "선택할 수 있는 국가",
        countryPick: function (l) { return l + " 전체 선택"; },
        levelList: "이 단계에서 선택할 수 있는 지역",
        noSelection: "선택한 지역이 없습니다. 지도에서 지역을 눌러 보세요.",
        partial: "일부 선택",
        confirm: {
          title: "저장하지 않은 변경이 있습니다.",
          drillSub: "지금 선택을 저장하고 안으로 들어갈까요?",
          closeSub: "저장하지 않고 닫으면 바꾼 선택은 적용되지 않습니다.",
          saveMove: "저장하고 이동",
          discardMove: "저장 안 하고 이동",
          cancel: "취소",
          saveClose: "저장하고 닫기",
          discardClose: "저장 안 하고 닫기",
          keep: "계속 선택"
        },
        guides: {
          chip: function (n) { return "지역 가이드 " + n + "편"; }
        }
      }
    },
    en: {
      brandSub: "Travel & Business",
      langKo: "한국어", langEn: "English",
      countries: { cn: "China", jp: "Japan", kr: "Korea" },
      tabs: ["Money", "Checklist", "Guides & FAQ", "Tickets", "Courses", "Route map"],
      tabNums: ["01", "02", "03", "04", "05", "06"],
      han: ["經費", "準備", "指南", "票券", "行程", "地圖"],
      tabHeads: ["Money & exchange", "Before you fly", "Guides & FAQ", "Tickets & experiences", "Course planner", "Route map"],
      tabLeads: {
        money: function (d, c, opt) {
          opt = opt || {};
          if (d.meta && d.meta.key === "kr") {
            if (opt.all) return "<b>Korean won (₩)</b> travel budget — lodging, food, transport, airport transfer and the tickets you pick in one ledger. All " +
              nf(d.countPlaces) + " places across Korea feed straight in from tab 04, with reference rates (USD·CNY·JPY → KRW).";
            return "<b>Korean won (₩)</b> travel budget — lodging, food, transport, airport transfer and the tickets you pick in one ledger. " +
              c.name + "'s " + nf(d.countPlaces) + " places feed straight in from tab 04, with reference rates (USD·CNY·JPY → KRW).";
          }
          if (opt.all) return "Exchange rate, the card fee rules, lodging and food, and the tickets you pick — all in one ledger. All " +
            nf(d.countPlaces) + " places across the country feed straight into it from tab 04.";
          return "Exchange rate, the card fee rules, lodging and food, and the tickets you pick — all in one ledger. " +
            c.name + "'s " + nf(d.countPlaces) + " places feed straight into it from tab 04.";
        },
        tickets: function (d, c) {
          return "All " + d.countPlaces + " places in " + c.name + ", sorted five ways — category, area, grade, rating or name. Anything you pick lands on the budget sheet, the course and the map.";
        },
        check: function () { return "Before you fly and after you land, in order. Your ticks stay on this device."; },
        planner: function (d, c) { return "Build " + c.name + " as a traveller's course or a resident's weekend. Picked stops flow into the map and the budget."; },
        map: function () { return "Tap a pin or a chip to add stops in order and the numbers, legs and times follow. The map draws on real OpenStreetMap roads, and falls back to a printed-style map when tiles cannot load."; },
        guides: function (d, c) { return c.name + "'s " + d.countGuides + " field guides, the questions people ask most, and the numbers to call on the ground."; }
      },
      money: {
        rateTitle: "Exchange rate", rateSub: "Type in either box and the other follows",
        rateLabel: "Rate (KRW per unit)", rateHint: function (c, r) { return "1 " + c.code + " = <b>" + r + " KRW</b> · a reference value, check your card statement."; },
        localLabel: "Local", krwLabel: "KRW",
        quickTitle: "Quick amounts",
        feeTitle: "Payment fee", feeSub: "What the card is actually charged",
        feePlatform: "3% of the amount above ¥200", feeCard: "Card issuer's overseas fee",
        feeAmount: "Payment amount", feeRate: "Fee rate (%)",
        feeRows: function (a, f, cur, krw) {
          return '<div class="row"><span class="n">' + T.money.feeAmount + '</span><span class="v">' + cur + nf(a) + '</span></div>' +
            '<div class="row"><span class="n">' + (D.meta.fee.mode === "platform" ? T.money.feePlatform : T.money.feeCard) + '</span><span class="v">' + cur + nf(f, 1) + '</span></div>' +
            '<div class="row"><span class="n">Charged in total</span><span class="v">' + cur + nf(a + f, 1) + " · " + nf((a + f) * rate) + " KRW</span></div>" +
            '<p class="tiny" style="margin:6px 0 0">' + krw + "</p>";
        },
        feeNotePlatform: "Nothing up to ¥200; 3% applies only to the part above it. Alipay and WeChat Pay are the same.",
        feeNoteCard: "Japan has no platform fee. Only the card issuer's overseas fee applies (usually around 1.5%) — check your statement.",
        budgetTitle: "Budget for one person", budgetSub: "excludes flights · includes picked tickets",
        hotel: "Lodging (per night)", nights: "Nights", food: "Food (per day)", move: "Transport (per day)", people: "People", airport: "Airport transfer (return)",
        lodging: "Lodging", eating: "Food", localMove: "Local transport", tickets: "Picked tickets", total: "Total",
        ticketPickHint: "Tickets picked in tab 04 are added here.", nightsUnit: "nights",
        pricesFrom: function (all, main) { return "Prices are " + main + " references; tickets picked anywhere in " + all + " still add up here."; },
        trendTitle: "Recent rate", trendSub: "Last 10 business days", trendNote: "Reference: Hana Bank quoted base rate.",
        quickNoData: "No values.",
        cities: "Regions", allCities: "All", pickCities: "Turn on as many regions as you like",
        multiNote: function (n, c) { return n + " regions combined · " + c; },
        jump: "Jump to a city",
        startTitle: "Trip start & end", startAirport: "Departure / return airport", startInclude: "Include outbound flight",
        returnInclude: "Include return flight", departRow: "Outbound", returnRow: "Return", arriveNote: "transfer and check-in after landing",
        returnNote: "be at the airport 3 hours before departure",
        originTitle: "Where you fly from", originNote: "This hub assumes a Korean departure — day one counts from an ICN/GMP flight and arrival that day; the last day leaves time to be at the airport three hours before the flight.",
        intoCity: "Korea → city", outCity: "city → Korea", entryFlight: "Inbound flight",
        linkTitle: "🚄·✈️ Getting between cities", linkHint: "Compare rail and air between the regions you picked. Fares are references.",
        rail: "High-speed rail", air: "Flight", best: "Best", fastest: "Fastest", fareRef: "2nd class, reference",
        flightRef: "one way, reference",
        noAir: "Almost no flights — take the train", convenience: "station to station", doorToDoor: "door to door, airport transfers included",
        includeLink: "Add inter-city travel", linkRow: "Between cities"
      },
      places: {
        search: "Search places or keywords", clear: "Clear",
        views: { cat: "Category", area: "Area", grade: "Grade", season: "Season", rate: "Rating", name: "A–Z" },
        all: "All", free: "Free only",
        /* v2.18.0 — search scope chips (All / Search (keyword)), top of tabs 04·06 and the search panel */
        scopeLabel: "Search scope", scopeAria: "Search scope — all or search",
        scopeSearch: function (q) { return "Search (" + q + ")"; },
        scopeSearchEmpty: "Search (no keyword)",
        scopeOff: "Keyword not applied — showing all",
        scopeEmptyHint: "Type a keyword to search places",
        /* five top groups (2026-12-26) — attractions, food & cafe, shopping, stay, transit */
        groupAria: "Top category", groupHint: "Pick one to see only its sub-categories below.",
        /* best season — requested 2026-12-15 */
        seasons: { all: "All year", spring: "Spring", summer: "Summer", autumn: "Autumn", winter: "Winter" },
        seasonIcons: { all: "🗓", spring: "🌸", summer: "☀️", autumn: "🍂", winter: "❄️" },
        seasonHint: "Show only the places at their best in that season. A place with no season badge is good all year.",
        browseHint: "Tap a group to open its filters. In the list below, each place group stays folded — tap one to open its places.",
        expandAll: "Expand all", collapseAll: "Collapse all",
        rate4: "★4 and up", rate3: "★3 and up",
        detailMap: "Where it is", mapOpen: "Open in maps",
        detailDir: "Directions here",
        detailDirMe: "📍 Starting from your location — opens directions in a map app.",
        detailDirAuto: "The map app starts from your current location. Tap 📍 My location on the 06 route map and these links will start from your exact position.",
        count: function (n, m) { return nf(n) + " of " + nf(m) + " places"; },
        empty: "Nothing matches. Clear the filters or try another word.",
        addRoute: "＋ Add to route", onRoute: "✓ On your route", rec: "👍 Recommend", recOn: "👍 Recommended", detail: "Details",
        grade: function (g) { return "Grade " + g; },
        freePrice: "Free", min: "min", won: "KRW", perPerson: "per person",
        selected: function (n, fee, cur, krw) { return "<b>" + n + "</b> stops · " + cur + nf(fee) + " · " + nf(krw) + " KRW"; },
        selBar: "Picked", goPlanner: "Make a course", goMap: "See on map", clearSel: "Clear",
        optTitle: "Ticket options", optHint: "Tick what you need and the total follows.",
        revTitle: "Your rating & note", revPh: "One line, stored on this device only", revSave: "Save", revEmpty: "No notes yet.",
        detailWhat: "What it is", detailView: "What to see", detailTip: "Local tip", detailPractical: "Practical",
        photo: "Photo",
        noPhoto: "No verified photo available yet",
        galPrev: "Previous photo", galNext: "Next photo",
        galOf: function (i, n) { return "Photo " + i + " of " + n; },
        photoCount: function (n) { return n + " photos"; },
        /* v2.20.0 — closed / temporarily closed / changed status badge (shown only when present) */
        statusLabels: { closed: "⛔ Closed", temp_closed: "🚫 Temp. closed", changed: "⚠️ Updated" },
        statusChecked: function (d) { return "Checked " + d + " · confirm with the official notice before visiting"; },
        hours: "Hours", closed: "Closed", access: "Getting there", allow: "Allow", booking: "Booking", best: "Best time", note: "Note",
        openMaps: "Open in maps", bookmark: "Klook · Trip.com", close: "Close",
        recTitle: "🧭 Recommended Pairings / Add to Route",
        recHint: "Places that work well on the same day. “+ Add” puts one straight into the course, the route map and the budget.",
        nearTitle: "📍 Nearby (sights · food · stays)",
        nearHint: "Closest first, in the same city. Tap a name to open that place.",
        nearSight: "Also nearby",
        nearFood: "Nearby restaurants",
        nearStay: "Nearby stays",
        recAdd: "+ Add", recAdded: "✓ Added",
        recOpen: "Details",
        affiliatePending: "Affiliate links are being set up."
      },
      /* affiliate notice — the commission has to be stated next to the link */
      aff: {
        label: "AD",
        note: "If you book through this link, the operator receives a small affiliate commission. You pay no extra — the price is the same.",
        klookTitle: "Tickets and tours on Klook",
        klookSub: function (c, n) {
          return "Of the " + n + " places in " + c + ", the ones with tickets, tours and passes are booked on Klook. Pick a city here, or open a place below and tap “Book”.";
        },
        klookCity: function (c) { return "Klook " + c; },
        klookFind: "Find on Klook",
        klookHint: "Opens the Klook product page for this place. Prices, availability and schedules are confirmed on Klook."
      },
      /* booking site selector (2026-12-30, #34824) — every Book button opens this sheet */
      book: {
        label: "Book",
        kicker: "BOOK",
        title: "Where would you like to book?",
        sub: "Pick a site to open it in a new tab. Only the sites that actually offer it are shown.",
        note: "Some links may earn a commission at no extra cost to you.",
        close: "Close",
        kinds: { ticket: "Tickets & tours", hotel: "Hotel search", flight: "Flights", train: "Train tickets" },
        sites: { trip: "Trip.com", agoda: "Agoda", klook: "Klook" }
      },
      /* Kmong e-books (Korean PDF) — one row at the top of the checklist tab */
      books: {
        aria: "Field Note e-books · Kmong",
        title: "Take the checklist offline",
        sub: "2027 China & Japan guide PDFs · Kmong (external, Korean)",
        cn: "China edition 42p", jp: "Japan edition 44p"
      },
      check: {
        progress: "Progress", next: "Next", allDone: "All done — check your passport and payment once more.",
        reset: "Reset ticks", resetAsk: "Clear every tick?", resetAsk2: "Tap again to clear", done: "done",
        regional: "Regional",
        regionHint: "Pick a region at the top to show its regional checklist here"
      },
      planner: {
        modeTraveler: "Traveller", modeResident: "Resident & weekends",
        startDay: "First day", days: "Days", presets: "Suggested courses", myPlan: "My plan",
        addHint: "Tap ‘＋ Add to route’ in tab 04 and stops gather here.",
        empty: "No stops yet. Pick a course above, or add places from tab 04.",
        stops: "stops", day: "Day", movingTime: "Moving time", movingDist: "Distance", move: "move", entryTotal: "Entry total",
        interCity: "between cities", rail: "rail", air: "flight",
        share: "Copy share link", shareText: "Copy as text", clear: "Clear", copied: "Copied",
        closedWarn: function (d, t) { return "⚠ Likely closed on " + d + " — " + t; },
        remove: "Remove",
        editTitle: "Order & transport",
        editHint: "▲ ▼ move a stop; 🚩 makes it stop 1 (the start) of the course.",
        rec: "Sort into the best order", wantRec: "Re-sort by shortest",
        moveUp: "Move up", moveDown: "Move down", makeStart: "Make it stop 1",
        startBadge: "Start", legMode: "Transport for this leg",
        planStartSet: "Moved here — this is now stop 1 (the start).",
        planRecNeed: "Add three or more places to sort them into a suggested order.",
        planRecDone: function (a, b) { return "Re-ordered by the shortest path — " + a + " → " + b + " to move."; },
        planRecUndone: "Back to the order you had before.",
        planUndo: "Undo", planNoUndo: "",
        transHint: "Changing the transport updates the leg times and the course planner.", transLabel: "Transport",
        trTitle: "Traveller setup", resTitle: "Resident setup",
        trSub: "Pick your dates and airports — the flight notes and the day numbers follow.",
        resSub: "Starting locally: choose a length and build the course, with no international flights.",
        resHint: "Choose a length and that many days are laid out. Fill them from tab 04.",
        depDate: "Departure", retDate: "Return",
        dateHint: "Pick both dates and the length (day trip, 1 night, 2 nights…) is worked out for you.",
        periodNote: function (p) {
          return p.nights ? p.nights + (p.nights === 1 ? " night" : " nights") + " · " + p.days +
            " days — every day carries its date." : "Day trip — a single day's course.";
        },
        outTitle: "Outbound", outSub: "home → destination",
        inTitle: "Return", inSub: "destination → home",
        depHomeL: "Departure airport", arrL: "Arrival airport", retFromL: "Return from", retHomeL: "Return airport",
        retOn: "Include the return flight", retOff: "Return flight left out — only the days are planned.",
        multiOn: "Return from another city or airport (multi-city)",
        multiHint: "Tick this to choose a different return airport. Untick it and the return locks to the same airport as the outbound.",
        rtBadge: "Round trip",
        rtNote: "Comes back through the same airport — it follows the outbound leg.",
        daysHint: "Changing the days moves the return date with it.",
        direct: "Nonstop", transfer: "1 stop",
        noRoute: "No nonstop data for this pair — check the search.",
        dayTrip: "Day trip", dayTripDay: "Day trip",
        returnLeg: "Return", dateUnknown: "no date yet",
        /* a stay per day — requested 2026-12-15 */
        stayAdd: "🏨 Add a stay", stayChange: "Change", stayClear: "Remove stay",
        stayCopy: "Same as the day before",
        stayName: "Stay name", stayNamePh: "e.g. SHIROYAMA HOTEL Kagoshima",
        stayAddr: "Address (hotel or street)", stayAddrPh: "e.g. 12 Jiaochang Road, Yanta, Xi'an",
        stayPickTitle: "Pick from the hub stays", staySearch: "Search hotel or area (e.g. Hilton, Tenmonkan)",
        stayLookup: "Find a stay", stayLookupHint: "Nearest stays first — pick one and it lands on the map at once.",
        staySearchBtn: "Search stays", staySavedTitle: "My saved stays",
        staySearching: "Looking for stays…",
        stayNoResult: "No stay found — register it below by name and address.",
        staySrcSaved: "saved", staySrcNear: "nearby", staySrcHub: "hub", staySrcSearch: "web",
        stayForget: "Remove this saved stay",
        stayManual: "Not in the list? Add it yourself.",
        stayTel: "Phone", stayTelPh: "e.g. +81-99-224-2211",
        stayNone: "No stay in the hub list? Register it below by name and address.",
        stayHint: "An address is looked up once, so its distance and time reach the route and the map.",
        staySave: "Save", stayCancel: "Cancel",
        stayGeo: "Looking up the address…",
        stayGeoNone: "Address not found — the name and address are saved, but no pin or travel time is added.",
        stayGeoOff: "Address lookup does not work inside the app — only the name and address are saved.",
        staySaved: "Stay saved.", stayCleared: "Stay removed.",
        stayCopied: "Copied the previous day's stay.",
        stayNeed: "Enter a stay name or an address.",
        stayNoCoord: "no coordinates",
        checkIn: "Check in · drop bags", checkOut: "Check out · collect bags",
        leaveStay: "Leave the stay", arriveStay: "Back at the stay",
        /* car availability — requested 2026-12-15 */
        carLabel: "Car", carNo: "No car · transit", carYes: "Car · rental", carAll: "Apply to all days",
        firstRoute: "Day 1 route", lastRoute: "Last day route",
        firstStay: "Airport → stay → first stop", firstDirect: "Airport → first stop",
        lastStay: "Last stop → stay → airport", lastDirect: "Last stop → airport",
        routeNeedStay: "Add a stay to route through it.",
        fitTitle: function (p, byStay, ft) {
          var name = !p || p.days === 1 ? "Day trip tailored" : p.nights + "N " + p.days + "D tailored";
          var t = [];
          if (ft && ft.dep) t.push("from " + ft.dep);
          if (ft && ft.ret) t.push("back " + ft.ret);
          return "✨ " + name + (byStay ? " · by stay" : "") + (t.length ? " · " + t.join(" / ") + " fit" : "");
        },
        fitSub: function (byStay, p, ft) {
          var span = p && p.days > 1 ? "your dates" : "your length";
          var base = byStay ? "Picked by " + span + ", nearest to the stay first — tapping fills the days and keeps the dates and the stay."
                            : "Picked by " + span + ", a cluster of nearby places each day — tapping fills the days.";
          if (!ft) return base;
          var bits = [];
          if (ft.startTxt) bits.push("day one from " + ft.startTxt + " — " + (ft.first ? ft.first + " stops" : "check-in only"));
          if (ft.arriveByTxt && ft.last != null) bits.push("last day at the airport by " + ft.arriveByTxt + " — " + (ft.last ? ft.last + " stops" : "travel only"));
          return bits.length ? base + " Fitted to your flight: " + bits.join("; ") + "." : base;
        },
        fitDone: "The tailored course is in your days.",
        /* flight departure time — requested 2026-12-16 */
        depTimeL: "Departure time (optional)", retTimeL: "Return departure time (optional)",
        timeHint: "Leave it empty and the plan starts at 09:00.",
        depTimeNote: function (arrive, start) { return "Lands about " + arrive + " · plans start " + start; },
        retTimeNote: function (by) { return "Be at the airport by " + by + " (2h 30m before departure)"; },
        planStartNote: function (arrive, start) {
          return "✈ Lands about " + arrive + " · the day starts at " + start + " (75 min for immigration, bags and the ride in)";
        },
        retOk: function (by, end) { return "✈ Be at the airport by " + by + " — the day ends at " + end + ", so there is room."; },
        retLate: function (leaveBy, by) {
          return "⚠ The day runs late — leave for the airport by " + leaveBy + " (be there by " + by + "). Trim the last day.";
        }
      },
      map: {
        trans: { transit: "Transit", walk: "Walk", drive: "Car" },
        pins: "Map pins", chips: "Pick away from the map", legs: "Legs",
        dayFilter: "By day", allDays: "All",
        dayN: function (i) { return "Day " + (i + 1); },
        dayEmpty: "This day has no route yet",
        dayEmptyHint: "Add places in the 05 course planner, or register a stay, and the route appears here with ✈ and 🏨.",
        addTwo: "Add two or more places to see leg times. The order you add them is the route.",
        recBtn: "Sort into the best order", orderBtn: "Change order & start",
        totalMove: "Moving time", reset: "Clear route", fit: "Fit all",
        /* driving route for car legs — requested 2026-12-15 */
        driveRoute: "Route", driveAria: "Open the driving route in a map app",
        km: "km", m: "m", min: "min", zoomIn: "Zoom in", zoomOut: "Zoom out",
        originLabel: "Start", openInMaps: "Open in maps",
        me: "My location", meAria: "Move the map to my location", meLocating: "Finding your location…",
        meDenied: "Location permission was refused. Allow location for this site in your browser.",
        meUnsupported: "This browser cannot give a location. Use the location of your map app instead.",
        meUnavailable: "No location is available. Check that location services are turned on.",
        meFailed: "Could not get your location. Try again outdoors.",
        meDone: function (d) { return d ? "Your location · within about " + d + " m" : "Your location is shown."; },
        /* directions modes (transit · walk · taxi) and my location → destination (v2.17.0) */
        dir: { transit: "Transit", walk: "Walk", drive: "Taxi" },
        dirAria: function (m, to) { return m + " directions" + (to ? " — " + to : "") + " · opens a map app"; },
        mrFrom: "My location →",
        mrDestAria: "Choose a destination",
        mrStraight: "Straight line",
        mrEta: "Rough travel time",
        mrApprox: function (t) { return "~" + t; },
        mrEtaNote: "A rough guide from the straight-line distance and average speeds (walk 4.6 km/h · car 24 km/h · transit 17 km/h + 8 min wait). Check real routes, stops and transfers in the map app.",
        mrFarNote: "Over 40 km straight line, so no travel-time guess is shown — this figure is the straight-line distance. Check the map app for the real route.",
        mrNear: "Nearest station / stop",
        mrMetro: "Metro / tram stop",
        mrFromDest: function (d) { return d + " from the destination"; },
        mrNoTarget: "Add a destination to your route and the way from your location appears here.",
        /* top-group filter inside the map (2026-12-26) */
        groupLabel: "Category",
        groupEmpty: function (n) { return "No " + n + " places in this region."; },
        groupEmptyHint: "Pick another category or region.",
        filterEmpty: "No places match these filters in this region.",
      },
      metro: {
        tabRoute: "🗺️ Route map", tabMetro: "🚇 Subway map", views: "Map view",
        city: "City", lines: "Lines", all: "Select all", none: "Clear all", fit: "Whole city",
        count: function (l, s) { return l + " lines · " + s + " stations"; },
        note: "Checked lines are bold with their number on the track; unchecked ones stay faint. Tap a station to open the map around it and the hub places nearby.",
        zoomHint: "Zoom in for station names.",
        transfer: "Interchange",
        missing: function (n) { return "No metro in " + n + " — buses and BRT cover the city."; },
        missingHint: "Turn on another city above to see its subway map.",
        src: "Lines & stations © OpenStreetMap contributors · colours are each city's official line colours",
        close: "Close", empty: "The line data did not load.",
        stopMap: function (n) { return "Map around " + n + " station"; },
        stopNear: "Places around the station", stopNearHint: "within 2 km · nearest first",
        stopNone: "No hub places are registered within 2 km of this station. Move the map to look around.",
        stopRadius: "2 km radius", stopCenter: "🚇 Centre on station",
        stopAdd: "+ Add", stopAdded: "✓ Added"
      },
      guides: {
        all: "All", read: "Read the full guide", faq: "Questions", sos: "🆘 On the ground",
        common: "Country-wide", altVersions: "Other cities:",
        feedback: "Feedback & corrections", fbBody: "What to send", fbSend: "Send privately",
        fbDone: "Received privately. Thank you — we will review and update it.", fbEmpty: "Write a line first.",
        phrases: "Phrase", empty: "No guides for this city yet."
      },
      itr: {
        fab: "Interpreter", title: "Pocket interpreter", dirLabel: "Direction",
        modeOut: function (u, l) { return u + " → " + l; },
        modeIn: function (l, u) { return l + " → " + u; },
        inputOut: "What I want to say", inputIn: "What they said",
        phOut: "e.g. Where is the nearest subway station?", phIn: "e.g. 到了",
        go: "Translate", micSay: "🎤 Speak", micListen: "🎤 Listen",
        big: "Your translation appears here", bigHint: "Tap a phrase below, or type a line and translate.",
        speak: "🔊 Say it", speakFirst: "Pick or translate a line first.",
        show: "🔎 Full screen", showBack: "↩ Back",
        chipsOut: "One-tap phrases — tap to show it big in their language and hear it",
        chipsIn: "What they often say — tap to see the meaning and hear it",
        loading: "Translating…", empty: "Type a line first.",
        noMic: "This browser has no speech recognition. Type below or tap a phrase instead.",
        micDenied: "The microphone is blocked. Allow it in the address bar or type instead.",
        micOn: "Listening… go ahead.",
        errNet: "The translation server is out of reach. Check the connection or use the one-tap phrases.",
        errQuota: "The free daily translation limit is used up. One-tap phrases and audio still work; it resets tomorrow.",
        errApi: "The translation server did not answer. Try again in a moment.",
        note: "Free translation (MyMemory) takes a second or two and has a daily limit. One-tap phrases and audio work without a connection."
      },
      dock: {
        search: "Find a place", feedback: "Feedback",
        searchTitle: "Search places from any tab",
        empty: "Search by name, area or tag.",
        none: "Nothing matches. Try another word.",
        found: function (n) { return n + " matches."; },
        foundOff: function (n) { return n + " matches — keyword not applied to lists or map"; },
        seeAll: function (n) { return "See all " + n + " in tab 04"; },
        more: function (n) { return n + " more"; },
        apply: "Apply", close: "Cancel",
        draftHint: "Press Apply to use the edited keyword."
      },
      load: {
        boot: "Loading the hub…",
        loading: function (name) { return "Loading " + name + " places…"; },
        switching: function (name) { return "Loading " + name + "…"; },
        errorTitle: function (name) { return "Could not load " + name + " places"; },
        errorBody: "Check your connection and try again. Countries already loaded stay readable even offline.",
        switchError: function (name) { return "Could not load " + name + ". Check your connection and try again."; },
        retry: "Try again", retrying: "Loading again…",
        loadingAria: "Loading"
      },
      foot: {
        line1: "Field Note — travel & business hubs. Prices and hours are December 2026 references; check the official notice before you go.",
        line2: "Map data © OpenStreetMap contributors · the static map is a pre-drawn picture of the same data.",
        credit: "Field Note"
      },
      units: { yen: "yen", yuan: "yuan" },
      admin: {
        world: "World",
        worldAria: "World map — China and Japan",
        worldHint: "",
        provinces: "Provinces",
        municipalities: "Municipalities",
        prefectures: "Prefectures",
        level: { country: "Country", province: "Province", municipality: "Municipality", prefecture: "Prefecture", city: "City", cityJp: "City / town", district: "District", districtJp: "Area", place: "Place" },
        placesUnit: "places",
        searchPh: "Search province, city or district (e.g. Shaanxi, Huangpu)",
        searchAria: "Search regions",
        clear: "Clear",
        noHit: "No matching region.",
        hitRegions: "Regions",
        selected: "Selected regions",
        clearSel: "Clear all",
        unsel: function (l) { return "Remove " + l; },
        crumbAria: "Region path",
        wholeLevel: "Show this level whole",
        btn: "Regions",
        title: "Choose regions",
        kicker: "FIELD NOTE · REGIONS",
        close: "Close",
        reset: "Reset",
        save: "Save",
        tip: "Tap once to select, tap twice to zoom inside — press Save to apply.",
        mapAria: "Region map — tap the map to pick regions",
        zoomAria: "Zoom map",
        zoomIn: "Zoom in",
        zoomOut: "Zoom out",
        countriesAria: "Countries you can pick",
        countryPick: function (l) { return "Select all of " + l; },
        levelList: "Regions you can pick at this level",
        noSelection: "No region selected yet. Tap a region on the map.",
        partial: "partly selected",
        confirm: {
          title: "You have unsaved changes.",
          drillSub: "Save your selection and go inside?",
          closeSub: "If you close without saving, your changes will not be applied.",
          saveMove: "Save and go",
          discardMove: "Go without saving",
          cancel: "Cancel",
          saveClose: "Save and close",
          discardClose: "Close without saving",
          keep: "Keep choosing"
        },
        guides: {
          chip: function (n) { return "Local guides · " + n; }
        }
      }
    }
  };
  var T = I18N[LANG];
  /* top-level aliases for the region-picker strings */
  T.cities = T.money.cities; T.allCities = T.money.allCities; T.pickCities = T.money.pickCities;
  T.multiNote = T.money.multiNote; T.jump = T.money.jump;
  T.linkTitle = T.money.linkTitle; T.linkHint = T.money.linkHint;
  var DOW = LANG === "en"
    ? ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
    : ["일", "월", "화", "수", "목", "금", "토"];

  /* ---------------------------------------------------------------- storage */
  function lsGet(k, d) {
    try { var v = localStorage.getItem("fn.hub." + D.meta.key + "." + LANG + "." + k); return v === null ? d : v; }
    catch (e) { return d; }
  }
  function lsSet(k, v) {
    try { localStorage.setItem("fn.hub." + D.meta.key + "." + LANG + "." + k, v); } catch (e) {}
  }
  function lsJson(k, d) { try { return JSON.parse(lsGet(k, d)); } catch (e) { return JSON.parse(d); } }
  function legacy(keys) {
    for (var i = 0; i < keys.length; i++) {
      try { var v = localStorage.getItem(keys[i]); if (v !== null) return v; } catch (e) {}
    }
    return null;
  }

  var state = {};
  function readState() {
    var key = D.meta.key;
    var known = function (k) { return D.cities.some(function (c) { return c.key === k; }); };
    var picked = (state.cities && state.cities.length ? state.cities : (lsGet("cities", "") || "").split(",")).filter(known);
    if (!picked.length) {
      var one = lsGet("city", "");
      if (!one) {
        var lc = legacy(["fn." + key + ".city", key === "cn" ? "xh.region" : "kgh.city"]);
        if (key === "cn" && (lc === "sh" || lc === "qd" || lc === "yt" || lc === "xian")) one = lc;
        if (key === "jp") one = "kg";
      }
      if (known(one)) picked = [one];
    }
    if (!picked.length) picked = [BOOT.city && known(BOOT.city) ? BOOT.city : D.cities[0].key];
    state.cities = picked;
    var city = picked[0];
    state.city = city;
    state.tab = parseInt(lsGet("tab", legacy(["fn." + key + ".tab"])) || "1", 10) || 1;
    var rateL = lsGet("rate", legacy(["fn." + key + ".rate", key === "cn" ? "xh.rate" : ""]));
    state.rate = clamp(rateL, 0.01, 100000, D.meta.currency.rate);
    state.sel = lsJson("sel", legacy(["fn." + key + ".sel"]) || "{}");
    var order = lsGet("selOrder", legacy(["fn." + key + ".selOrder"]) || "");
    state.order = order ? order.split(",").filter(Boolean) : Object.keys(state.sel);
    state.opt = lsJson("opt", "{}");
    state.rating = lsJson("rating", legacy(["fn." + key + ".rating"]) || "{}");
    state.rec = lsJson("rec", legacy(["fn." + key + ".rec"]) || "{}");
    state.note = lsJson("note", legacy(["fn." + key + ".note"]) || "{}");
    if (key === "cn") {   /* old Korean hub kept one short review per place */
      Object.keys(state.rating).forEach(function (id) {});
      try {
        for (var i = 0; i < localStorage.length; i++) {
          var k = localStorage.key(i);
          if (k && k.indexOf("xh_spot_review:") === 0) {
            var pid = k.slice(15);
            if (!state.note[pid]) state.note[pid] = localStorage.getItem(k);
          }
        }
      } catch (e) {}
    }
    state.ck = lsJson("ck", legacy(["fn." + key + ".ck"]) || "{}");
    state.mode = lsGet("mode", "traveler");
    state.view = lsGet("view", "cat");
    /* 상위 카테고리 (2026-12-26) — 기본 전체. 모르는 값이면 전체로 */
    state.group = lsGet("group", "all");
    if (state.group !== "all" && !groups().some(function (g) { return g.key === state.group; })) state.group = "all";
    state.cat = lsGet("cat", "all");
    state.area = lsGet("area", "all");
    state.grade = lsGet("grade", "all");
    /* 계절 필터 — 2026-12-15 요청. 데이터에 적힌 계절만 고를 수 있고 기본은 전체 */
    state.season = lsGet("season", "all");
    if (["all", "spring", "summer", "autumn", "winter", "year"].indexOf(state.season) < 0) state.season = "all";
    state.rateMin = parseInt(lsGet("rateMin", "0"), 10) || 0;
    state.openGroup = "";        /* every filter list starts folded */
    state.openGroups = {};       /* which place groups the reader opened (tab 04) */
    state.grpSig = "";           /* the conditions those open groups belong to */
    state.q = lsGet("q", "");
    /* v2.18.0 — 검색 범위: "search" = 입력한 검색어로 조회 결과를 좁힘, "all" = 검색어는 남겨 두고 전체 조회.
       저장값이 없으면 예전처럼 검색어가 있을 때만 "search" 로 시작한다. */
    state.qScope = lsGet("qScope", "");
    if (state.qScope !== "all" && state.qScope !== "search") state.qScope = (state.q || "").trim() ? "search" : "all";
    if (!(state.q || "").trim()) state.qScope = "all";
    state.trans = lsGet("trans", "transit");
    /* tab 06 has two views: the dotted route map and the subway map */
    state.mview = lsGet("mview", "route") === "metro" ? "metro" : "route";
    state.mcity = lsGet("mcity", "");
    state.mlines = lsJson("mlines", "{}");
    state.includeLink = lsGet("includeLink", "") === "1";
    state.depAirport = lsGet("depAirport", (D.origin && D.origin.airports && D.origin.airports[0]) || "ICN");
    state.depStart = lsGet("depStart", "1") === "1";
    state.retHome = lsGet("retHome", "1") === "1";
    state.dow = parseInt(lsGet("dow", "1"), 10) || 0;
    var saved = lsJson("planDays", "[]");
    if (!Array.isArray(saved) || !saved.length) {
      var flat = (lsGet("plan", legacy(["fn." + key + ".plan"]) || "") || "").split(",").filter(Boolean);
      saved = flat.length ? [flat] : [[]];
    }
    state.planDays = saved;
    state.days = Math.max(1, parseInt(lsGet("days", String(saved.length || 2)), 10) || 2);
    while (state.planDays.length < state.days) state.planDays.push([]);
    /* a single hop may be walked or driven even when the course is by transit */
    state.legMode = lsJson("legMode", "{}");
    /* 일자별 차량 유무 — 2026-12-15 요청. {"0":"car"} 처럼 그날만 기억하고 기본은 없음(대중교통) */
    state.car = lsJson("dayCar", "{}");
    if (!state.car || typeof state.car !== "object" || Array.isArray(state.car)) state.car = {};
    /* 일자별 숙소 — one record per day index, and whether day 1 / the last day route
       through it (동만 님 요청 2026-12-15: "코스플레너에 일자별 숙소를 등록할 수 있도록") */
    state.stays = lsJson("dayStays", "{}");
    if (!state.stays || typeof state.stays !== "object" || Array.isArray(state.stays)) state.stays = {};
    /* 내 저장 숙소 — 숙소 목록(stays-*.json)에서 고른 곳도, 주소로 등록한 곳도 여기에 모인다 */
    state.savedStays = lsJson("savedStays", "[]");
    if (!Array.isArray(state.savedStays)) state.savedStays = [];
    state.day1Route = lsGet("day1Route", "") === "direct" ? "direct" : (lsGet("day1Route", "") === "stay" ? "stay" : "");
    state.lastDayRoute = lsGet("lastDayRoute", "") === "direct" ? "direct" : (lsGet("lastDayRoute", "") === "stay" ? "stay" : "");
    state.stayEdit = null;        /* the day whose stay form is open (not saved) */
    /* 06 동선 지도 — 어느 날의 동선만 볼지. -1 = 전체 (2026-12-15 요청) */
    state.mapDay = -1;
    state.cityData = D.cities.filter(function (c) { return c.key === state.city; })[0] || D.cities[0];
    /* 지역 선택(«지역 선택» 팝업) 필터 — 저장된 선택을 읽어 지금 나라에 맞으면 좁힌다.
       탭을 옮겨도 유지되고, 사용자가 해제하거나 초기화할 때만 사라진다. */
    state.region = regionLoad(D.meta.key);
    REGION.eff = regionEffective(state.region);
    if (state.region.length) {
      var rcs = regionCities();
      if (rcs.length) state.cities = rcs;
      state.city = state.cities[0];
      state.cityData = D.cities.filter(function (c) { return c.key === state.city; })[0] || D.cities[0];
    }
    state.places = D.places.filter(function (p) { return state.cities.indexOf(p.city) >= 0 && regionMatch(p); });
    if (state.group !== "all" && state.cat !== "all" &&
        !state.places.some(function (p) { return p.group === state.group && p.cat === state.cat; })) state.cat = "all";
    /* 대중교통·도보·차 중 하나만 — 예전 검사식이 도보·차를 몰라 새로 고칠 때마다 대중교통으로 돌렸다 */
    if (["transit", "walk", "drive"].indexOf(state.trans) < 0) state.trans = "transit";
    state.budget = lsJson("budget", "{}");
    /* draft planner: home airports, one airport per leg, and the calendar dates */
    state.depHome = lsGet("v2.depHome", (D.origin && D.origin.airports && D.origin.airports[0]) || "ICN");
    state.retHomeAp = lsGet("v2.retHomeAp", state.depHome);
    state.arrAp = lsGet("v2.arrAp", "");
    state.retAp = lsGet("v2.retAp", "");
    state.retOn = lsGet("v2.retOn", "1") === "1";
    state.multi = lsGet("v2.multi", "0") === "1";
    state.datesManual = lsGet("v2.datesManual", "0") === "1";
    state.depDate = lsGet("v2.depDate", "");
    state.retDate = lsGet("v2.retDate", "");
    /* 항공기 출발시간 — "HH:MM", 비어 있으면 09:00 시작 기준 (2026-12-16 요청) */
    state.depFlightTime = lsGet("v2.depFlightTime", "");
    state.retFlightTime = lsGet("v2.retFlightTime", "");
    if (V2) {
      var homes = homeList().map(function (h) { return h.code; });
      if (homes.indexOf(state.depHome) < 0) state.depHome = homes[0];
      if (homes.indexOf(state.retHomeAp) < 0) state.retHomeAp = homes[0];
      /* a round trip is the default: the return leg mirrors the outbound one */
      if (!state.multi) { state.retAp = state.arrAp; state.retHomeAp = state.depHome; }
      normalizeTrip();
    }
  }
  function migrateTickets() {
    /* the old hubs saved ticket boxes under xh.tk.<id> (China) and kgh.tk.<placeId> (Japan).
       Carry those picks over once, so a rebuilt page opens with the same boxes ticked. */
    if (lsGet("migrated", "")) return;
    var optMap = {};
    D.places.forEach(function (p) { (p.opts || []).forEach(function (o) { optMap[o.id] = p.id; }); });
    var picked = [];
    try {
      for (var i = 0; i < localStorage.length; i++) {
        var k = localStorage.key(i), v = localStorage.getItem(k);
        if (!k || v !== "1") continue;
        var pid = null, okey = null;
        if (k.indexOf("xh.tk.r.") === 0) { okey = k.slice(9); pid = optMap[okey]; }
        else if (k.indexOf("xh.tk.") === 0) { okey = k.slice(6); pid = optMap[okey]; }
        else if (k.indexOf("kgh.tk.") === 0 && byId[k.slice(7)]) { pid = k.slice(7); okey = k.slice(7); }
        if (!pid) continue;
        var place = byId[pid];
        if (!place || place.city !== state.city) continue;
        if (!state.sel[pid]) { state.sel[pid] = true; state.order.push(pid); }
        if (state.opt[pid] == null) state.opt[pid] = {};
        if (optMap[okey] === pid) state.opt[pid][okey] = true;
        picked.push(pid);
      }
    } catch (e) {}
    if (picked.length) {
      lsSet("sel", JSON.stringify(state.sel));
      lsSet("selOrder", state.order.join(","));
      lsSet("opt", JSON.stringify(state.opt));
    }
    lsSet("migrated", "1");
  }

  function savePlan() { lsSet("planDays", JSON.stringify(state.planDays)); lsSet("days", String(state.planDays.length)); }

  var byId = {};
  var catName = function (k) { var c = (D.cats || []).filter(function (x) { return x.key === k; })[0]; return c ? c.name : k; };
  var catIcon = function (k) { var c = (D.cats || []).filter(function (x) { return x.key === k; })[0]; return c ? c.ic : "·"; };
  var areaName = function (k) { var a = (D.areas || []).filter(function (x) { return x.key === k; })[0]; return a ? a.name : (k || ""); };
  var cityName = function (k) { var c = (D.cities || []).filter(function (x) { return x.key === k; })[0]; return c ? c.name : (k || ""); };
  /* 5대 상위 카테고리 (2026-12-26) — 명소 / 식당·카페 / 쇼핑 / 숙소 / 교통.
     이름·색은 데이터(D.groups)에 있고, 색은 지도 핀의 기본 색과 같다. */
  var GROUP_COLOR = { spot: "#2563EB", food: "#EA580C", shop: "#9333EA", stay: "#0D9488", transit: "#475569" };
  function groups() { return D.groups || []; }
  function groupName(k) {
    if (k === "all") return T.places.all;
    var g = groups().filter(function (x) { return x.key === k; })[0];
    return g ? g.name : k;
  }
  function groupColor(k) {
    var g = groups().filter(function (x) { return x.key === k; })[0];
    return (g && g.color) || GROUP_COLOR[k] || "#475569";
  }
  function inGroup(p) { return state.group === "all" || p.group === state.group; }
  function money(n) { return D.meta.currency.symbol + nf(n); }
  function krw(n) { return nf(Math.round(n * rate())) + " " + (LANG === "en" ? "KRW" : "원"); }
  function rate() { return state.rate; }

  /* ---------------------------------------------------------------- affiliate */
  /* Klook partner: Fieldnote holds Affiliate ID 147698 for opennoteworks.com, and
     Klook credits a booking from the `aid` parameter on any klook.com URL, so every
     booking link built here carries it. Trip.com gets its Alliance ID the same way
     once the partner account is approved. */
  function affKlook() { return (D.affiliate && D.affiliate.klook) || {}; }
  function affTrip() { return (D.affiliate && D.affiliate.trip) || {}; }
  function withAid(url, aid) {
    if (!url) return "";
    if (!aid) return url;
    return url + (url.indexOf("?") >= 0 ? "&" : "?") + "aid=" + encodeURIComponent(aid);
  }
  function klookReady() { var a = affKlook(); return siteApproved("klook") && !!(a.aid && a.search); }
  function klookCityUrl(key) {
    if (!siteApproved("klook")) return "";
    var a = affKlook();
    var url = (a.city || {})[key] || (a.search ? a.search + encodeURIComponent(cityName(key)) : "");
    return withAid(url, a.aid);
  }
  /* Only places with a verified Klook product (ticket, tour, pass…) carry a
     booking link, and it goes straight to that product page. The build writes
     the checked product URL into p.klook; places without one get no button at all
     rather than a search page that returns zero results. */
  function klookPlaceUrl(p) {
    var a = affKlook();
    if (!siteApproved("klook") || !a.aid || !p.klook) return "";
    return withAid(p.klook, a.aid);
  }
  /* ---------------------------------------------------------------- booking selector
     Unified 예매 (2026-12-30, #34824): every booking button opens one sheet that lists
     only the sites that really work for that place or journey. Partner settings live in
     one file — assets/hub/src/booking_sites.json → data affiliate.trip / .agoda / .hotelSearch. */
  function affAgoda() { return (D.affiliate && D.affiliate.agoda) || {}; }
  /* 승인 규칙 (2026-12-30, #35072): booking_sites.json 에서 approved:true 가 된 사이트만 화면에 낸다.
     코드에 URL 템플릿·ID 가 들어 있어도 승인 전에는 기능이 켜지지 않는다 — 승인되면
     booking_sites.json 한 곳에서 approved:true + ID 만 넣고 재빌드하면 전체에 한 번에 붙는다. */
  function siteApproved(site) {
    if (site === "trip") return affTrip().approved === true;
    if (site === "agoda") return affAgoda().approved === true;
    if (site === "klook") return affKlook().approved === true;
    return false;
  }
  function hotelSearchTpl(site) { return ((D.affiliate && D.affiliate.hotelSearch) || {})[site] || ""; }
  function agodaUrl(url) {
    var extra = String(affAgoda().extra || "").replace(/^[?&]/, "");
    if (!url || !extra) return url;
    return url + (url.indexOf("?") >= 0 ? "&" : "?") + extra;
  }
  function isAdSite(site) {
    if (!siteApproved(site)) return false;
    if (site === "trip") return !!affTrip().allianceid;
    if (site === "agoda") return !!String(affAgoda().extra || "");
    if (site === "klook") return !!affKlook().aid;
    return false;
  }
  function stayQuery(p) { return p.local || p.kq || p.name || ""; }
  function klookQuery(p) { return String(p.kq || p.name || "").split("|")[0].trim(); }
  /* only the sites that can really take this place AND are approved (approved:true):
     a verified Klook product for sights, Klook hotel search for stays;
     Trip.com · Agoda stay listed in booking_sites.json but hidden until approved */
  function placeBookOptions(p) {
    var out = [];
    if (!p) return out;
    if (p.group === "stay") {
      var q = stayQuery(p);
      var tt = hotelSearchTpl("trip"), ta = hotelSearchTpl("agoda");
      if (siteApproved("trip") && tt && q) out.push({ site: "trip", kind: "hotel", url: tripUrl(tt.replace("{q}", encodeURIComponent(q))) });
      if (siteApproved("agoda") && ta && q) out.push({ site: "agoda", kind: "hotel", url: agodaUrl(ta.replace("{q}", encodeURIComponent(q))) });
      var kq = klookQuery(p);
      if (siteApproved("klook") && klookReady() && kq) out.push({ site: "klook", kind: "hotel", url: withAid(affKlook().search + encodeURIComponent(kq), affKlook().aid) });
      return out.filter(function (o) { return !!o.url; });
    }
    var ku = klookPlaceUrl(p);
    if (ku) out.push({ site: "klook", kind: "ticket", url: ku });
    return out;
  }
  function journeyBookOptions(url, kind) {
    if (!url || !siteApproved("trip")) return [];      /* 승인 전에는 항공·기차 예매를 내지 않는다 */
    return [{ site: "trip", kind: kind || "flight", url: tripUrl(url) }];
  }
  /* the one booking button — the same 예매 / Book label everywhere */
  function bookBtnPlace(p, cls) {
    var opts = placeBookOptions(p);
    if (!opts.length) return "";
    var sites = opts.map(function (o) { return o.site; }).join(",");
    return '<button type="button" class="' + cls + '" data-book="place:' + esc(p.id) + '" data-bsites="' + esc(sites) +
      '" aria-haspopup="dialog">' + esc(T.book.label) + "</button>";
  }
  function bookBtnJourney(url, kind, title, cls) {
    if (!journeyBookOptions(url, kind).length) return "";     /* 승인된 사이트가 없으면 버튼도 없다 — 빈 팝업 방지 */
    return '<button type="button" class="' + cls + '" data-book="journey" data-bsites="trip" data-bkind="' + esc(kind) + '" data-burl="' + esc(url) +
      '" data-btitle="' + esc(title || "") + '" aria-haspopup="dialog">' + esc(T.book.label) + "</button>";
  }
  function openBook(opts, sub) {
    var dlg = $("#bookDlg");
    if (!dlg || !opts || !opts.length) return;
    var subEl = $("#bookDlgSub"); if (subEl) subEl.textContent = sub || "";
    $("#bookDlgBody").innerHTML = '<p class="tiny book-lead">' + esc(T.book.sub) + "</p>" +
      '<ul class="book-list">' + opts.map(function (o) {
        var name = (T.book.sites && T.book.sites[o.site]) || o.site;
        var kind = (T.book.kinds && T.book.kinds[o.kind]) || "";
        return '<li><a class="book-opt" href="' + esc(o.url) + '" target="_blank" rel="noopener noreferrer" data-bsite="' + esc(o.site) + '">' +
          '<span class="bo-tx"><b>' + esc(name) + (isAdSite(o.site) ? ' <i class="ad-tag">' + esc(T.aff.label) + "</i>" : "") + "</b>" +
          (kind ? "<small>" + esc(kind) + "</small>" : "") + "</span>" +
          '<span class="bo-go" aria-hidden="true">↗</span></a></li>';
      }).join("") + "</ul>";
    if (typeof dlg.showModal === "function") { if (!dlg.open) dlg.showModal(); } else dlg.setAttribute("open", "");
    resetDlgScrollNow(dlg);
  }
  function affNote() { return '<p class="tiny aff-note">' + esc(T.aff.note) + "</p>"; }
  function affEsim() { return (D.affiliate && D.affiliate.esim) || {}; }
  /* eSIM — a one-row affiliate card at the top of the checklist list (02, under the e-book bar).
     Airalo (Impact account 8439579) pays 10–15% after a 30-day cookie; the links and the
     wording are built from assets/hub/src/esim_aff.json so the guide pages carry the same card. */
  function esimCard() {
    var e = affEsim();
    if (!e.u) return "";
    return '<aside class="esim-ad" aria-label="' + esc(T.aff.label + " · " + (e.sub || "eSIM")) + '">' +
      '<div class="esim-in"><span class="esim-bd">' + esc(T.aff.label) + "</span>" +
        '<span class="esim-tx"><b>' + esc(e.title || "") + "</b>" +
          '<small>' + esc(e.sub || "") + " · " + esc((e.codeLabel || "") + " " + (e.code || "")) + "</small></span>" +
        '<a class="esim-cta" href="' + esc(e.u) + '" target="_blank" rel="noopener sponsored">' +
          esc(e.cta || "eSIM") + ' ↗</a>' +
      "</div>" +
      '<p class="esim-note">' + esc(T.aff.note) +
        (e.promo ? ' <a href="' + esc(e.promo) + '" target="_blank" rel="noopener sponsored">' +
          esc(e.promoLabel || "") + " ↗</a>" : "") +
      "</p></aside>";
  }
  /* one place, one Klook link: the search for its local name, carrying aid=147698 */
  function klookPlaceBlock(p) {
    var url = klookPlaceUrl(p);
    if (!url) return "";
    return '<div class="aff-box"><h4>' + esc(T.aff.klookTitle) + ' <span class="h3-sub">KLOOK · ' + esc(T.aff.label) + '</span></h4>' +
      '<a class="btn sm" href="' + esc(url) + '" target="_blank" rel="noopener sponsored">' +
        esc(T.aff.klookFind) + ' ↗</a>' +
      '<p class="tiny" style="margin:6px 0 0">' + esc(T.aff.klookHint) + '</p>' + affNote() + "</div>";
  }

  /* 제휴 배너 — 리본기프트(판촉물·기념품). 한국어 허브에만, 공통 푸터 바로 위에 한 번.
     링크는 www 붙은 주소만 열린다(reborngift.com 은 502). */
  function ribbonAd() {
    if (LANG !== "ko") return "";
    return '<aside class="fnad" aria-label="광고 · 리본기프트">' +
      '<a class="fnad-in" href="https://www.reborngift.com/" target="_blank" rel="noopener sponsored">' +
        '<span class="fnad-logo"><img src="' + AD_LOGO + '" alt="리본기프트" width="105" height="32" decoding="async"></span>' +
        '<span class="fnad-tx"><span class="fnad-row"><span class="fnad-bd">AD</span>' +
          '<b class="fnad-h">기업·관공서 판촉물·기념품 맞춤 제작</b></span>' +
          '<span class="fnad-s">VIP 선물제작·전자기기·생활용품 등 친절상담<br><span class="fnad-tel">Tel:070-4246-5300</span></span></span>' +
        '<span class="fnad-cta">구경하기<span aria-hidden="true"> ↗</span></span>' +
      "</a></aside>";
  }

  /* 두 언어의 주소가 하나로 합쳐져(/apps/global/ ↔ /en/apps/global/) 언어를 바꿔도 나라를 잃지 않는다.
     지금 보는 나라가 그 페이지의 기본 나라가 아니면 ?c= 를 붙여 그 나라로 열리게 한다. */
  function langHref(lang, country) {
    var href = (BOOT.routes[lang] || {})[country] || "/";
    if (country && country !== BOOT.country) {
      href += (href.indexOf("?") >= 0 ? "&" : "?") + "c=" + encodeURIComponent(country);
    }
    return href;
  }

  /* ---------------------------------------------------------------- shell */
  function renderShell() {
    PM.teardown();                  /* the shell is rebuilt: a place tile map from the old one must go */
    var m = D.meta;
    document.documentElement.lang = LANG;
    /* the merged mini-app carries both countries, so its name stays the same on either side;
       the unified site page names both countries too, so its title does not flip on a switch */
    document.title = BOOT.miniTitle || BOOT.pageTitle || (m.title + " · " + state.cityData.name);
    document.documentElement.setAttribute("data-country", m.key);
    document.body.setAttribute("data-country", m.key);
    var app = $("#app");
    app.innerHTML =
      '<div class="fn-top"><div class="fn-row-1"><div class="fn-in">' +
        '<a class="fn-brand" href="' + (LANG === "en" ? "/en/" : "/") + '">' +
          '<span class="fn-seal" aria-hidden="true">田<br>帖</span>' +
          '<span class="fn-name">Field Note</span><span class="fn-sub">' + esc(T.brandSub) + '</span></a>' +
        '<nav class="fn-langs" aria-label="' + (LANG === "en" ? "Language" : "언어") + '">' +
          '<a href="' + esc(langHref("ko", m.key)) + '"' + (LANG === "ko" ? ' class="on" aria-current="page"' : "") + '>🇰🇷 ' + T.langKo + '</a>' +
          '<a href="' + esc(langHref("en", m.key)) + '"' + (LANG === "en" ? ' class="on" aria-current="page"' : "") + '>🇺🇸 ' + T.langEn + '</a>' +
        "</nav></div></div></div>" +
      '<div class="fn-sticky">' +
        '<nav class="tabbar" role="tablist" aria-label="' + (m.title) + '">' +
          '<div class="tabbar-inner">' +
            T.tabs.map(function (t, i) {
              return '<button class="tab" id="tab-' + (i + 1) + '" role="tab" aria-controls="panel-' + (i + 1) +
                '" aria-selected="false" tabindex="-1" type="button"><span class="tn">' + T.tabNums[i] + "</span>" + t + "</button>";
            }).join("") +
          "</div></nav>" +
        '<div class="regionbar' + (regionActive() ? " fn-has-path" : "") + '" id="regionbar">' + regionBarHtml() + "</div>" +
      "</div>" +
      '<header class="hero"><div class="wrap" style="padding:0">' +
        '<p class="eyebrow">' + esc(m.local) + " · FIELD NOTE</p>" +
        "<h1>" + esc(m.title) + "<small>" + esc(state.cityData.local) + " · " + esc(state.cityData.name) + "</small></h1>" +
        '<p class="lead" id="heroLead"></p>' +
        '<div class="hero-meta" id="heroMeta"></div>' +
        '<div class="hero-groups" id="heroGroups" aria-label="' + esc(T.places.groupAria) + '"></div>' +
      '</div><div class="hero-art" id="heroArt" aria-hidden="true"></div></header>' +
      '<main class="wrap">' + panels() + "</main>" +
      ribbonAd() +
      '<footer class="sitefoot"><div class="wrap">' +
        "<p><span class=\"seal2\">田帖</span>" + esc(T.foot.line1) + "</p>" +
        "<p>" + esc(T.foot.line2) + "</p>" +
        (klookReady() ? "<p>" + esc(T.aff.note) + "</p>" : "") +
        '<p><a href="' + (LANG === "en" ? "/en/privacy/" : "/privacy/") + '">' + (LANG === "en" ? "Privacy" : "개인정보 처리방침") + "</a> · " +
        '<a href="' + (LANG === "en" ? "/en/about/" : "/about/") + '">' + (LANG === "en" ? "About" : "소개") + "</a></p>" +
      "</div></footer>" +
      '<div class="fabdock" id="fabDock">' +
        '<div class="qpanel" id="qPanel" role="search" hidden>' +
          '<div class="qscope qscope-dock" id="qScopeDock" role="group" aria-label="' + esc(T.places.scopeAria) + '"></div>' +
          '<p class="qtitle">' + esc(T.dock.searchTitle) + '</p>' +
          '<div class="findbox"><span class="mag" aria-hidden="true">⌕</span>' +
            '<input type="search" id="search" autocomplete="off" placeholder="' + esc(T.places.search) + '" aria-label="' + esc(T.places.search) + '">' +
            '<button type="button" class="sx" id="searchClear" aria-label="' + esc(T.places.clear) + '">✕</button></div>' +
          '<div class="qres" id="qResults"></div>' +
          '<p class="tiny" id="qHint"></p>' +
          '<p class="tiny qdraft" id="qDraftHint" hidden></p>' +
          '<div class="qfoot"><button type="button" class="btn sm primary" id="qGo"></button>' +
            '<button type="button" class="btn sm primary" id="qApply">' + esc(T.dock.apply) + "</button>" +
            '<button type="button" class="btn sm" id="qClose">' + esc(T.dock.close) + "</button></div>" +
        "</div>" +
        '<div class="fabb">' +
          '<button class="fab" id="fabSearch" type="button" aria-expanded="false" aria-controls="qPanel"><span class="ic" aria-hidden="true">🔎</span><span class="lb">' + esc(T.dock.search) + "</span></button>" +
          '<button class="fab" id="bbFb" type="button" data-fb-open><span class="ic" aria-hidden="true">✉️</span><span class="lb">' + esc(T.dock.feedback) + "</span></button>" +
          (D.meta.key === "kr" ? "" : '<button class="fab itr-fab" id="itrOpen" type="button" aria-haspopup="dialog"><span class="ic" aria-hidden="true">🗣️</span><span class="lb">' + esc(T.itr.fab) + "</span></button>") +
        "</div></div>" +
      '<button class="totop" id="totop" type="button" aria-label="TOP">↑</button>' +
      dialogs();
    var pd = $("#placeDlg");
    /* Esc or a tap on the backdrop closes the dialog without closeDlg(): the tile map
       inside has to be taken down there too */
    if (pd) pd.addEventListener("close", function () { PM.teardown(); });
    /* 모든 팝업: Esc(cancel)·close 어느 길로 닫혀도 스크롤을 맨 위로 되돌려 둔다 (v2.15.1) */
    $$("dialog").forEach(function (dl) {
      dl.addEventListener("cancel", function () { resetDlgScroll(dl); });
      dl.addEventListener("close", function () { resetDlgScroll(dl); });
    });
    /* 예매 팝업 — 바깥(배경)을 누르면 닫히고, 사이트를 고르면 새 창이 열리며 팝업은 닫힌다 */
    var bd = $("#bookDlg");
    if (bd) bd.addEventListener("click", function (e) {
      if (e.target === bd) { closeDlg(bd); return; }
      var bo = e.target.closest ? e.target.closest("a.book-opt") : null;
      if (bo) closeDlg(bd);
    });
    /* 입국 서류 매뉴얼 — 바깥(배경)을 누르면 닫힌다. Esc·✕·닫기 버튼은 dialog 기본 동작과 data-close 가 맡는다 */
    var ed = $("#entryDlg");
    if (ed) ed.addEventListener("click", function (e) { if (e.target === ed) closeDlg(ed); });
    paintRegion();
    paintHero();
    paintRegionGuide();
    $$(".tab").forEach(function (t, i) { t.addEventListener("click", function () { goTab(i + 1); }); });
    bindShell();
    itrBoot();
  }

  function countryRow() {
    var keys = Object.keys(T.countries);
    return '<div class="fn-countries">' + keys.map(function (k) {
      var on = k === D.meta.key;
      var flag = k === "cn" ? "🇨🇳" : (k === "kr" ? "🇰🇷" : "🇯🇵");
      return '<button type="button" class="fn-country' + (on ? " on" : "") + '" data-country="' + k + '"' +
        (on ? ' aria-current="true"' : "") + ' aria-pressed="' + (on ? "true" : "false") + '">' +
        flag + " " + T.countries[k] + "</button>";
    }).join("") + "</div>";
  }
  function cityRow() {
    if (D.cities.length === 1) {
      return '<div class="fn-sep" aria-hidden="true"></div><div class="fn-cities" id="rgSwitch" role="group" aria-label="' +
        T.cities + '">' + D.cities.map(function (c) {
          return '<button type="button" data-city="' + c.key + '" aria-pressed="true" class="on">' + esc(c.chip) + "</button>";
        }).join("") + "</div>";
    }
    var allOn = state.cities.length === D.cities.length;
    return '<div class="fn-sep" aria-hidden="true"></div><div class="fn-cities" id="rgSwitch" role="group" aria-label="' +
      T.cities + '" title="' + esc(T.pickCities) + '">' +
      '<button type="button" class="fn-city-all' + (allOn ? " on" : "") + '" data-city="*" aria-pressed="' + (allOn ? "true" : "false") + '">' +
        T.allCities + "</button>" +
      D.cities.map(function (c) {
        var on = state.cities.indexOf(c.key) >= 0;
        return '<button type="button" data-city="' + c.key + '" aria-pressed="' + (on ? "true" : "false") + '"' + (on ? ' class="on"' : "") + ">" +
          esc(c.chip) + "</button>";
      }).join("") + "</div>";
  }
  function paintRegion() {
    var all = D.cities.length > 1 && state.cities.length === D.cities.length;
    $$("#rgSwitch [data-city]").forEach(function (b) {
      var k = b.getAttribute("data-city");
      var on = k === "*" ? all : state.cities.indexOf(k) >= 0;
      b.setAttribute("aria-pressed", on ? "true" : "false");
      b.classList.toggle("on", on);
    });
    document.body.setAttribute("data-city", state.city);
    var hint = $("#cityHint");
    if (hint) {
      hint.textContent = state.cities.length > 1
        ? T.multiNote(state.cities.length, state.cities.map(function (k) {
            var c = D.cities.filter(function (x) { return x.key === k; })[0]; return c ? c.name : k;
          }).join("·"))
        : "";
    }
  }
  function paintHero() {
    var c = state.cityData;
    var n = state.places.length;
    var g = D.meta.key === "kr" ? D.guides.length : D.guides.filter(function (x) { return state.cities.indexOf(x.city) >= 0; }).length;
    var cityLabel = state.cities.map(function (k) {
      var c = D.cities.filter(function (x) { return x.key === k; })[0]; return c ? c.name : k;
    }).join(" · ");
    var allOn = D.cities.length > 1 && state.cities.length === D.cities.length;
    $("#heroLead").innerHTML = T.tabLeads.money(
      { meta: D.meta, countPlaces: n, countGuides: g }, c, { all: allOn, label: cityLabel }).replace(/^﻿/, "");
    $("#heroMeta").innerHTML =
      '<span class="pill">' + esc(cityLabel) + "</span>" +
      '<span class="pill"><b>' + nf(n) + "</b> " + (LANG === "en" ? "places" : "곳") + "</span>" +
      '<span class="pill"><b>' + g + "</b> " + (LANG === "en" ? "guides" : "편") + "</span>" +
      '<span class="pill">' + (LANG === "en" ? "6 tools" : "6가지 도구") + "</span>" +
      (D.meta.key === "kr"
        ? '<span class="pill">' + (LANG === "en" ? "KRW · reference rates" : "원(₩) · 참고 환율") + "</span>"
        : '<span class="pill">' + D.meta.currency.code + " " + nf(rate(), 1) + " KRW</span>");
    /* 지금 고른 지역의 다섯 상위 카테고리 구성 — ‘N곳’ 아래 한 줄 */
    var hg = $("#heroGroups");
    if (hg) {
      var gc = {};
      groups().forEach(function (g) { gc[g.key] = 0; });
      state.places.forEach(function (p) { if (gc.hasOwnProperty(p.group)) gc[p.group]++; });
      hg.innerHTML = groups().map(function (g) {
        return '<span class="hg"><i style="background:' + groupColor(g.key) + '" aria-hidden="true"></i>' + esc(g.name) +
          " <b>" + nf(gc[g.key] || 0) + "</b></span>";
      }).join("");
    }
    var art = $("#heroArt");
    art.innerHTML = D.cities.map(function (x) { return x.hero || ""; }).join("");
    $$("svg", art).forEach(function (s, i) { s.classList.toggle("on", i === D.cities.findIndex(function (x) { return x.key === state.city; })); });
    $$("#regionbar").forEach(function (r) {
      var active = $('#rgSwitch button[aria-pressed="true"]');
      if (active && active.scrollIntoView) { try { active.scrollIntoView({ block: "nearest", inline: "nearest" }); } catch (e) {} }
    });
  }

  function panels() {
    var H = function (i, lead) {
      return '<div class="panel-head panel-h"><span class="han" aria-hidden="true">' + T.han[i] + "</span><div>" +
        '<p class="num">TAB ' + T.tabNums[i] + " · " + T.tabs[i].toUpperCase() + "</p>" +
        "<h2>" + T.tabHeads[i] + "</h2><p>" + lead + "</p></div></div>";
    };
    var d = { meta: D.meta, countPlaces: state.places.length, countGuides: 0 };
    return [
      '<section class="panel on" id="panel-1" role="tabpanel" aria-labelledby="tab-1" tabindex="0">' +
        H(0, "") + moneyPanel() + "</section>",
      '<section class="panel" id="panel-2" role="tabpanel" aria-labelledby="tab-2" tabindex="0">' +
        H(1, "") + checkPanel() + "</section>",
      '<section class="panel" id="panel-3" role="tabpanel" aria-labelledby="tab-3" tabindex="0">' +
        H(2, "") + guidesPanel() + "</section>",
      '<section class="panel" id="panel-4" role="tabpanel" aria-labelledby="tab-4" tabindex="0">' +
        H(3, "") + ticketsPanel() + "</section>",
      '<section class="panel" id="panel-5" role="tabpanel" aria-labelledby="tab-5" tabindex="0">' +
        H(4, "") + plannerPanel() + "</section>",
      '<section class="panel" id="panel-6" role="tabpanel" aria-labelledby="tab-6" tabindex="0">' +
        H(5, "") + mapPanel() + "</section>"
    ].join("");
  }

  /* ---------------------------------------------------------------- tab 1 */
  /* 한국(KR) — 국내 여행이라 환산할 통화가 원(₩) 하나다. 기준 환율 카드·카드 수수료·경비 장부·
     원/달러 최근 고시로 바꿔 그린다(v2.21.0). */
  function krMoneyPanel() {
    var ko = LANG === "ko";
    return '<div class="grid g2">' +
      '<section class="card" aria-labelledby="krFxH">' +
        '<h3 id="krFxH">' + (ko ? "참고 환율" : "Reference rates") + ' <span class="h3-sub">→ KRW</span></h3>' +
        '<p class="sub">' + (ko ? "국내 여행은 원(₩)으로 계산합니다. 해외카드 결제·다음 해외 여행을 준비할 때 보는 참고 환율입니다."
                                : "Domestic travel is counted in Korean won. These reference rates are for foreign-card payments or your next trip abroad.") + "</p>" +
        '<div class="ledger" id="krFxRows"></div>' +
        '<p class="tiny" style="margin:6px 0 0">' + (ko ? "2026-12-28~2027-01-02 고시 기준 — 실제 결제 금액은 카드사·환전소 수수료에 따라 다릅니다."
                                                      : "Quotes of Dec 28, 2026 – Jan 2, 2027. What you pay depends on card and exchange fees.") + "</p>" +
      "</section>" +
      '<section class="card" aria-labelledby="feeH">' +
        '<h3 id="feeH">' + T.money.feeTitle + ' <span class="h3-sub">CARD FX FEE</span></h3>' +
        '<p class="sub">' + (ko ? "해외에서 발급한 카드로 한국에서 결제할 때 붙는 해외이용 수수료."
                                : "The overseas-card fee when paying in Korea with a card issued abroad.") + "</p>" +
        '<div class="field"><span>' + T.money.feeAmount + ' (KRW)</span><input id="feeAmount" type="text" inputmode="decimal" value="50000"></div>' +
        '<div class="field mt" style="margin-top:8px"><span>' + T.money.feeRate + '</span><input id="feeRate" type="number" step="0.1" min="0" max="10" value="1.5"></div>' +
        '<div class="mt" id="feeOut" style="margin-top:10px"></div>' +
      "</section></div>" +
      '<section class="card mt" aria-labelledby="budH">' +
        '<h3 id="budH">' + T.money.budgetTitle + ' <span class="h3-sub">' + T.money.budgetSub + "</span></h3>" +
        '<div class="grid g3 mt" id="budgetForm"></div>' +
        '<div class="hr"></div><div id="budgetOut"></div>' +
      "</section>" +
      '<section class="card mt" id="trendCard" aria-labelledby="trendH">' +
        '<h3 id="trendH">' + (ko ? "원/달러 최근 고시" : "USD/KRW recent quotes") + ' <span class="h3-sub"></span></h3>' +
        '<div class="rt-now" id="rtNow"></div><div class="rt-stats" id="rtStats"></div>' +
        '<svg class="rt-svg mt" id="rtSvg" viewBox="0 0 340 130" role="img" aria-label="' + (ko ? "원/달러 환율" : "USD KRW rate") + '"></svg>' +
        '<p class="tiny" style="margin:6px 0 0">' + (ko ? "서울외국환중개 고시(12-28~12-31)와 하나은행 고시(01-01·01-02) 매매기준율. 참고값입니다."
                                                        : "Base rates from Seoul Money Brokerage (Dec 28–31) and Hana Bank quotes (Jan 1–2). Reference only.") + "</p>" +
      "</section>";
  }
  function paintKrMoney() {
    var ko = LANG === "ko";
    var rows = $("#krFxRows");
    if (rows) {
      rows.innerHTML = (D.meta.fxRef || []).map(function (f) {
        var unit = Number(f.unit) > 1 ? "100" : "1";
        return '<div class="row"><span class="n">' + esc(f.code) + " " + unit + " " + esc(ko ? f.ko : f.en) +
          '<small>' + esc(f.asOf) + " · " + esc(f.src) + "</small></span>" +
          '<span class="v">₩' + nf(f.krw, 2) + "</span></div>";
      }).join("");
    }
    krFeeOut();
    paintBudget();
    paintTrend();
  }
  function krFeeOut() {
    var ko = LANG === "ko";
    var el = $("#feeAmount"), out = $("#feeOut"), fr = $("#feeRate");
    if (!el || !out) return;
    if (!el.__krbound) { el.addEventListener("input", krFeeOut); el.__krbound = 1; }
    if (fr && !fr.__krbound) { fr.addEventListener("input", krFeeOut); fr.__krbound = 1; }
    var a = parseFloat(String(el.value).replace(/[^0-9.]/g, "")) || 0;
    var pct = fr ? clamp(fr.value, 0, 10, 1.5) : 1.5;
    var f = a * pct / 100;
    out.innerHTML = '<div class="ledger">' +
      '<div class="row"><span class="n">' + (ko ? "결제 금액" : "Amount paid") + '</span><span class="v">₩' + nf(a) + "</span></div>" +
      '<div class="row"><span class="n">' + (ko ? "카드 해외이용수수료" : "Overseas card fee") + " (" + pct + '%)</span><span class="v">₩' + nf(f, 1) + "</span></div>" +
      '<div class="row"><span class="n">' + (ko ? "청구 합계" : "Charged in total") + '</span><span class="v">₩' + nf(a + f, 1) + "</span></div></div>" +
      '<p class="tiny" style="margin:6px 0 0">' + (ko ? "원(₩)으로 청구됩니다. 카드사가 적용하는 환율·수수료에 따라 달라질 수 있습니다."
                                                      : "Charged in won (₩). The final amount depends on the issuer's rate and fee.") + "</p>";
  }
  function moneyPanel() {
    if (D.meta.key === "kr") return krMoneyPanel();
    return '<div class="grid g2">' +
      '<section class="card" aria-labelledby="fxH">' +
        '<h3 id="fxH">' + T.money.rateTitle + ' <span class="h3-sub">' + D.meta.currency.code + " ↔ KRW</span></h3>" +
        '<p class="sub">' + T.money.rateSub.replace("CNY", D.meta.currency.code) + "</p>" +
        '<div class="field"><span>' + T.money.rateLabel + '</span><input id="rate" type="number" inputmode="decimal" min="0.01" step="0.1"></div>' +
        '<p class="tiny" id="rateHint" style="margin:6px 0 0"></p>' +
        '<div class="conv">' +
          '<div class="field"><span>' + T.money.localLabel + " (" + D.meta.currency.code + ')</span><input id="amount" type="text" inputmode="decimal" value="100"></div>' +
          '<button class="swap" id="swap" type="button" aria-label="⇅">⇅</button>' +
          '<div class="field"><span>' + T.money.krwLabel + ' (KRW)</span><input id="amountOut" type="text" inputmode="numeric"></div>' +
        "</div>" +
        '<div class="chips" id="quickAmt" style="margin-top:9px"></div>' +
        '<div class="quick mt" id="quickList" style="margin-top:10px"></div>' +
      "</section>" +
      '<section class="card" aria-labelledby="feeH">' +
        '<h3 id="feeH">' + T.money.feeTitle + ' <span class="h3-sub">' + (D.meta.fee.mode === "platform" ? "3% OVER ¥200" : "CARD FX FEE") + "</span></h3>" +
        '<p class="sub">' + T.money.feeSub + "</p>" +
        '<div class="field"><span>' + T.money.feeAmount + " (" + D.meta.currency.code + ')</span><input id="feeAmount" type="text" inputmode="decimal" value="' + (D.meta.key === "cn" ? 268 : 5000) + '"></div>' +
        (D.meta.fee.mode === "card"
          ? '<div class="field mt" style="margin-top:8px"><span>' + T.money.feeRate + '</span><input id="feeRate" type="number" step="0.1" min="0" max="10" value="1.5"></div>'
          : "") +
        '<div class="mt" id="feeOut" style="margin-top:10px"></div>' +
      "</section></div>" +
      '<section class="card mt" aria-labelledby="budH">' +
        '<h3 id="budH">' + T.money.budgetTitle + ' <span class="h3-sub">' + T.money.budgetSub + "</span></h3>" +
        '<div class="grid g3 mt" id="budgetForm"></div>' +
        '<div class="hr"></div><div id="budgetOut"></div>' +
      "</section>" +
      '<section class="card mt" id="trendCard" aria-labelledby="trendH">' +
        '<h3 id="trendH">' + T.money.trendTitle + ' <span class="h3-sub">' + T.money.trendSub + "</span></h3>" +
        '<div class="rt-now" id="rtNow"></div><div class="rt-stats" id="rtStats"></div>' +
        '<svg class="rt-svg mt" id="rtSvg" viewBox="0 0 340 130" role="img" aria-label="' + T.money.trendTitle + '"></svg>' +
        '<p class="tiny" style="margin:6px 0 0">' + T.money.trendNote + "</p>" +
      "</section>";
  }

  function paintMoney() {
    if (D.meta.key === "kr") { paintKrMoney(); return; }
    var cur = D.meta.currency;
    var rEl = $("#rate");
    if (rEl) {
      rEl.value = state.rate;
      if (!rEl.__bound) {
        rEl.addEventListener("input", function () {
          state.rate = clamp(this.value, 0.01, 100000, cur.rate); lsSet("rate", String(state.rate));
          paintMoney();
        });
        rEl.__bound = 1;
      }
    }
    var hint = $("#rateHint");
    if (hint) {
      var per100 = D.meta.key === "jp" ? " · 100" + (LANG === "en" ? " yen" : "엔") + " = " + nf(state.rate * 100, 0) + " " + (LANG === "en" ? "KRW" : "원") : "";
      hint.innerHTML = T.money.rateHint(cur, nf(state.rate, 2)) + per100;
    }
    var amt = $("#amount"), out = $("#amountOut");
    if (amt) {
      if (!amt.__bound) {
        amt.addEventListener("input", paintMoney);
        out.addEventListener("input", function () {
          var v = parseFloat(out.value.replace(/[^0-9.]/g, "")) || 0;
          amt.value = v ? String(Math.round(v / state.rate)) : "";
          lsSet("amt", amt.value);
        });
        $("#swap").addEventListener("click", function () { out.focus(); });
        amt.__bound = 1;
      }
      var a = parseFloat(amt.value.replace(/[^0-9.]/g, "")) || 0;
      out.value = a ? nf(a * state.rate) : "";
    }
    var q = $("#quickAmt");
    if (q && !q.__done) {
      q.innerHTML = [50, 100, 500, 1000, 3000].map(function (n) {
        return '<button type="button" class="chip" data-amt="' + n + '">' + cur.symbol + nf(n) + "</button>";
      }).join("");
      q.__done = 1;
    }
    var ql = $("#quickList");
    if (ql) {
      ql.innerHTML = '<h3 style="font-size:13px;margin:0 0 4px">' + T.money.quickTitle + "</h3>" +
        (D.quick || []).map(function (it) {
          return '<div class="row"><span class="n">' + esc(it[0]) + '</span><span class="v">' + cur.symbol + nf(it[1]) + " · " + krw(it[1]) + "</span></div>";
        }).join("");
    }
    krFeeOut();
    paintBudget();
    paintTrend();
  }
  function krFeeOut() {
    var ko = LANG === "ko";
    var el = $("#feeAmount"), out = $("#feeOut"), fr = $("#feeRate");
    if (!el || !out) return;
    if (!el.__krbound) { el.addEventListener("input", krFeeOut); el.__krbound = 1; }
    if (fr && !fr.__krbound) { fr.addEventListener("input", krFeeOut); fr.__krbound = 1; }
    var a = parseFloat(String(el.value).replace(/[^0-9.]/g, "")) || 0;
    var pct = fr ? clamp(fr.value, 0, 10, 1.5) : 1.5;
    var f = a * pct / 100;
    out.innerHTML = '<div class="ledger">' +
      '<div class="row"><span class="n">' + (ko ? "결제 금액" : "Amount paid") + '</span><span class="v">₩' + nf(a) + "</span></div>" +
      '<div class="row"><span class="n">' + (ko ? "카드 해외이용수수료" : "Overseas card fee") + " (" + pct + '%)</span><span class="v">₩' + nf(f, 1) + "</span></div>" +
      '<div class="row"><span class="n">' + (ko ? "청구 합계" : "Charged in total") + '</span><span class="v">₩' + nf(a + f, 1) + "</span></div></div>" +
      '<p class="tiny" style="margin:6px 0 0">' + (ko ? "원(₩)으로 청구됩니다. 카드사가 적용하는 환율·수수료에 따라 달라질 수 있습니다."
                                                      : "Charged in won (₩). The final amount depends on the issuer's rate and fee.") + "</p>";
  }

  function paintFee() {
    var el = $("#feeAmount"), out = $("#feeOut");
    if (!el || !out) return;
    if (!el.__bound) { el.addEventListener("input", paintFee); el.__bound = 1; }
    var ratePct = 1.5;
    var fr = $("#feeRate");
    if (fr) {
      if (!fr.__bound) { fr.addEventListener("input", paintFee); fr.__bound = 1; }
      ratePct = clamp(fr.value, 0, 10, 1.5);
    }
    var a = parseFloat(el.value.replace(/[^0-9.]/g, "")) || 0;
    var f = D.meta.fee.mode === "platform"
      ? (a > D.meta.fee.threshold ? (a - D.meta.fee.threshold) * D.meta.fee.rate : 0)
      : a * ratePct / 100;
    var note = D.meta.fee.mode === "platform" ? T.money.feeNotePlatform : T.money.feeNoteCard;
    out.innerHTML = '<div class="ledger">' + T.money.feeRows(a, f, D.meta.currency.symbol, note) + "</div>";
  }

  function paintBudget() {
    var form = $("#budgetForm"), out = $("#budgetOut");
    if (!form) return;
    var b = state.cityData.budget || {};
    if (!form.__done) {
      form.innerHTML =
        '<label class="field"><span>' + T.money.hotel + '</span><select id="bHotel">' +
          (b.hotel || [[0, "—"]]).map(function (o, i) { return '<option value="' + o[0] + '"' + (i === 1 ? " selected" : "") + ">" + esc(o[1]) + " · " + money(o[0]) + "</option>"; }).join("") +
        "</select></label>" +
        '<div class="field"><span>' + T.money.nights + '</span><span class="step"><button type="button" id="bMinus">−</button><output id="bNights"></output><button type="button" id="bPlus">+</button></span></div>' +
        '<label class="field"><span>' + T.money.food + '</span><select id="bFood">' +
          (b.food || [[0, "—"]]).map(function (o, i) { return '<option value="' + o[0] + '"' + (i === 1 ? " selected" : "") + ">" + esc(o[1]) + " · " + money(o[0]) + "</option>"; }).join("") +
        "</select></label>" +
        '<label class="field"><span>' + T.money.move + '</span><input id="bMove" type="number" min="0" step="1" value="' + (b.move || 0) + '"></label>' +
        '<label class="field"><span>' + T.money.airport + '</span><select id="bAirport">' +
          (b.airport || [[0, "—"]]).map(function (o) { return '<option value="' + o[0] + '">' + esc(o[1]) + " · " + money(o[0]) + "</option>"; }).join("") +
        "</select></label>" +
        '<label class="field"><span>' + T.money.people + '</span><input id="bPeople" type="number" min="1" max="10" step="1" value="2"></label>' +
        '<p class="tiny" style="grid-column:1/-1;margin:2px 0 0">' + T.money.ticketPickHint +
          (state.cities.length > 1 ? " " + T.money.pricesFrom(state.cities.map(cityName).join("·"), cityName(state.city)) : "") + "</p>";
      form.__done = 1;
      var nights = state.budget.nights != null ? state.budget.nights : (b.nights || 2);
      state.budget.nights = nights;
      ["bHotel", "bFood", "bMove", "bAirport", "bPeople"].forEach(function (id) {
        var el = $("#" + id); if (el) el.addEventListener("input", paintBudget);
      });
      $("#bMinus").addEventListener("click", function () { state.budget.nights = Math.max(0, state.budget.nights - 1); paintBudget(); });
      $("#bPlus").addEventListener("click", function () { state.budget.nights = Math.min(30, state.budget.nights + 1); paintBudget(); });
    }
    if (state.budget.hotel) $("#bHotel").value = String(state.budget.hotel);
    if (state.budget.food) $("#bFood").value = String(state.budget.food);
    if (state.budget.airport) $("#bAirport").value = String(state.budget.airport);
    if (state.budget.move != null) $("#bMove").value = state.budget.move;
    if (state.budget.people) $("#bPeople").value = state.budget.people;
    $("#bNights").textContent = state.budget.nights + (LANG === "en" ? " n" : "박");
    var hotel = parseFloat($("#bHotel").value) || 0, food = parseFloat($("#bFood").value) || 0;
    var move = parseFloat($("#bMove").value) || 0, air = parseFloat($("#bAirport").value) || 0;
    var people = Math.max(1, parseInt($("#bPeople").value, 10) || 1);
    var nightsN = state.budget.nights;
    var rooms = Math.ceil(people / 2);
    var stay = hotel * nightsN * rooms;
    var eat = food * (nightsN + 1) * people;
    var trans = move * (nightsN + 1) * people;
    var tick = selTotal() * people;
    var linkCost = 0;
    if (state.cities.length > 1) {
      var cs = D.cities.filter(function (c) { return state.cities.indexOf(c.key) >= 0; });
      for (var li = 1; li < cs.length; li++) {
        var lk = linkBetween(cs[li - 1].key, cs[li].key);
        if (!lk) continue;
        var mode = bestMode(lk);
        var src = (mode === "air" && lk.air) ? lk.air : lk.rail;
        linkCost += (src.fare[0] + src.fare[1]) / 2;
      }
      linkCost = Math.round(linkCost);
    }
    if (state.includeLink) state.linkCost = linkCost; else state.linkCost = 0;
    var sum = stay + eat + trans + air + tick + state.linkCost;
    state.budget = { hotel: hotel, food: food, move: move, airport: air, people: people, nights: nightsN };
    lsSet("budget", JSON.stringify(state.budget));
    out.innerHTML = '<div class="ledger">' +
      '<div class="row"><span class="n">' + T.money.lodging + '<small>' + money(hotel) + " × " + nightsN + " × " + rooms + '</small></span><span class="v">' + money(stay) + "</span></div>" +
      '<div class="row"><span class="n">' + T.money.eating + '<small>' + money(food) + " × " + (nightsN + 1) + " × " + people + '</small></span><span class="v">' + money(eat) + "</span></div>" +
      '<div class="row"><span class="n">' + T.money.localMove + '<small>' + money(move) + " × " + (nightsN + 1) + " × " + people + '</small></span><span class="v">' + money(trans) + "</span></div>" +
      '<div class="row"><span class="n">' + T.money.airport + '</span><span class="v">' + money(air) + "</span></div>" +
      '<div class="row"><span class="n">' + T.money.tickets + '<small>' + nf(pickedIds().length) + " × " + people + '</small></span><span class="v">' + money(tick) + "</span></div>" +
      (state.cities.length > 1 ? '<div class="row"><span class="n">' + T.money.linkRow + '<small>' + T.money.includeLink + '</small></span><span class="v">' +
        '<label class="tiny" style="display:inline-flex;gap:5px;align-items:center"><input type="checkbox" id="includeLink"' + (state.includeLink ? " checked" : "") + "> " + money(linkCost) + "</label></span></div>" : "") +
      "</div>" +
      '<div class="totalrow"><span>' + T.money.total + ' <span class="small">(' + (nightsN + 1) + (LANG === "en" ? " days" : "일") + ")</span></span><b>" + money(sum) + "</b></div>" +
      (D.meta.key === "kr" ? "" : '<div class="totalrow"><span class="small">≈ ' + nf(sum * rate()) + " " + (LANG === "en" ? "KRW" : "원") + "</span><b>" + nf(sum * rate()) + "</b></div>");
  }

  function paintTrend() {
    var card = $("#trendCard");
    if (!card) return;
    var hist = D.rateHistory || [];
    if (!hist.length) { card.style.display = "none"; return; }
    card.style.display = "";
    var vals = hist.map(function (h) { return h.r; });
    var last = vals[vals.length - 1], first = vals[0];
    var min = Math.min.apply(null, vals), max = Math.max.apply(null, vals);
    var diff = last - first;
    /* 엔화는 100엔당 원화로 고시되므로 그 단위를 값 옆에 적는다 */
    var cur = D.meta.currency || {}, per = cur.per || 1;
    var unit = per > 1
      ? (LANG === "en" ? " KRW / 100 " + (cur.label || "units") : "원 / 100" + (cur.label || ""))
      : (D.meta.key === "kr" ? (LANG === "en" ? " KRW / USD" : "원 / 달러") : (LANG === "en" ? " KRW" : "원"));
    var sub = card.querySelector(".h3-sub");
    if (sub) sub.textContent = D.meta.key === "kr"
      ? (LANG === "en" ? "Last " + hist.length + " quoted days" : "확인된 고시 " + hist.length + "일")
      : (LANG === "en" ? "Last " + hist.length + " business days" : "최근 " + hist.length + "영업일");
    $("#rtNow").innerHTML = "<b>" + nf(last, 2) + "<em style=\"font-size:12px\">" + unit + "</em></b>" +
      '<span class="rt-delta ' + (diff < 0 ? "dn" : "up") + '">' + (diff < 0 ? "▼" : "▲") + " " + nf(Math.abs(diff), 2) + " (" + nf(Math.abs(diff / first * 100), 2) + "%)</span>";
    $("#rtStats").innerHTML =
      '<div class="rt-stat"><dt>' + (LANG === "en" ? "Low" : "최저") + "</dt><dd>" + nf(min, 2) + "</dd></div>" +
      '<div class="rt-stat"><dt>' + (LANG === "en" ? "High" : "최고") + "</dt><dd>" + nf(max, 2) + "</dd></div>" +
      '<div class="rt-stat"><dt>' + (LANG === "en" ? "Range" : "기간 변동") + "</dt><dd>" + nf(diff, 2) + "</dd></div>";
    var W = 340, H = 130, P = 26;
    var x = function (i) { return P + i * (W - P * 2) / Math.max(1, vals.length - 1); };
    var y = function (v) { return H - 24 - (v - min) / Math.max(0.01, max - min) * (H - 50); };
    var pts = vals.map(function (v, i) { return x(i) + "," + y(v); }).join(" ");
    var area = "M" + x(0) + "," + (H - 24) + " L" + pts.replace(/ /g, " L") + " L" + x(vals.length - 1) + "," + (H - 24) + " Z";
    var dots = vals.map(function (v, i) {
      return '<circle cx="' + x(i) + '" cy="' + y(v) + '" r="2.2" fill="var(--red2)"><title>' + esc(hist[i].d) + " · " + nf(v, 2) + "</title></circle>";
    }).join("");
    $("#rtSvg").innerHTML =
      '<path d="' + area + '" fill="var(--red-soft)" opacity=".7"></path>' +
      '<polyline points="' + pts + '" fill="none" stroke="var(--red2)" stroke-width="1.6"></polyline>' + dots +
      '<text x="' + P + '" y="' + (H - 8) + '" font-size="9" fill="var(--muted)" font-family="monospace">' + esc(hist[0].d.slice(5)) + "</text>" +
      '<text x="' + (W - P) + '" y="' + (H - 8) + '" font-size="9" fill="var(--muted)" text-anchor="end" font-family="monospace">' + esc(hist[hist.length - 1].d.slice(5)) + "</text>";
  }

  /* ---------------------------------------------------------------- tab 2 */
  /* The ticket tab is where a booking starts, so the Klook partner card and its
     commission notice sit at its top: city search links (aid=147698) plus the line
     표시광고법 asks for. The same notice is repeated in the place dialog and the footer. */
  function klookCard() {
    if (!klookReady()) return "";
    return '<section class="card mt" id="klookCard" aria-labelledby="klookH">' +
      '<h3 id="klookH">' + esc(T.aff.klookTitle) + ' <span class="h3-sub">KLOOK · ' + esc(T.aff.label) + '</span></h3>' +
      '<div id="klookCardBody"></div></section>';
  }
  /* the card follows the cities switched on, so it is painted again whenever they change */
  function paintKlook() {
    var host = $("#klookCardBody");
    if (!host) return;
    var cities = D.cities.filter(function (c) { return state.cities.indexOf(c.key) >= 0; });
    if (!cities.length || !klookReady()) { host.innerHTML = ""; return; }
    var names = cities.map(function (c) { return c.name; }).join("·");
    host.innerHTML = '<p class="sub">' + esc(T.aff.klookSub(names, state.places.length)) + '</p>' +
      '<div class="chips">' + cities.map(function (c) {
        return '<a class="chip" href="' + esc(klookCityUrl(c.key)) + '" target="_blank" rel="noopener sponsored">' +
          esc(T.aff.klookCity(c.name)) + ' ↗</a>';
      }).join("") + '</div>' +
      affNote();
  }

  /* The ticket list groups four ways and also reads A–Z. Each of the four group
     names is a header that stays closed until it is pressed, so the page no longer
     opens on a wall of every category, area, grade and rating at once. */
  /* 보기 기준 머리줄 — 04 장소 목록과 06 동선 지도가 같은 벌을 쓴다(v2.15.0). */
  function browseRowHtml(rowId) {
    return '<div class="browse-row"' + (rowId ? ' id="' + rowId + '"' : "") + ' role="group" aria-label="' +
      (LANG === "en" ? "How to list" : "보기 기준") + '">' +
      BROWSE_GROUPS.map(function (k) {
        return '<button type="button" class="bhead" data-view="' + k + '" data-group="' + k +
          '" aria-pressed="false" aria-expanded="false"><span class="bl">' + T.places.views[k] +
          '</span><span class="bv"></span><span class="caret" aria-hidden="true">▾</span></button>';
      }).join("") +
      '<button type="button" class="bhead bname" data-view="name" aria-pressed="false"><span class="bl">' +
        T.places.views.name + "</span></button>" +
      "</div>";
  }
  function ticketsPanel() {
    /* v2.18.0 — 검색 범위 칩은 검색·필터 영역 맨 위(상위 카테고리 칩 위) */
    return '<div class="qscope" id="qScope04" role="group" aria-label="' + esc(T.places.scopeAria) + '"></div>' +
        '<div class="grouptabs" id="groupChips" role="group" aria-label="' + esc(T.places.groupAria) + '"></div>' +
        '<div class="rguide" id="regionGuide" hidden></div>' +
        '<div class="browse" id="browse">' +
        browseRowHtml("viewChips") +
        '<p class="tiny browse-hint">' + esc(T.places.browseHint) + "</p>" +
        '<div class="browse-lists" id="filterHost"></div>' +
      "</div>" +
        '<div class="metabar"><span id="spotCount"></span>' +
          '<span class="grpbtns" id="grpBtns" hidden>' +
            '<button type="button" class="btn sm" data-grp="open">' + esc(T.places.expandAll) + "</button>" +
            '<button type="button" class="btn sm" data-grp="close">' + esc(T.places.collapseAll) + "</button>" +
          "</span>" +
          '<span class="tiny">' + (LANG === "en" ? "Dec 2026 prices · adult, one person" : "2026년 12월 요금 · 성인 1인") + "</span></div>" +
      '<div id="spotList"></div>' +
      '<div class="selbar" id="selBar"></div>' +
      klookCard();
  }

  /* a place's seasons are the ones the data lists; "all" means good any time of year */
  function seasonsOf(p) {
    var arr = p && p.season;
    if (!arr || !arr.length) return ["all"];
    return arr;
  }
  function seasonOk(p) {
    if (state.season === "all") return true;
    var arr = seasonsOf(p);
    if (state.season === "year") return arr.indexOf("all") >= 0;
    return arr.indexOf(state.season) >= 0;
  }
  /* v2.18.0 — 검색 범위가 "장소검색"일 때만 검색어가 결과에 적용된다.
     "전체"를 고른 동안에는 입력한 검색어가 남아 있어도 목록·지도에 적용하지 않는다. */
  function scopeQ() { return state.qScope === "search" ? (state.q || "").trim() : ""; }
  function qMatch(p, q) {
    var hay = [p.name, p.local, p.desc, p.tip, p.area, p.cat, (p.tags || []).join(" "), p.priceNote].join(" ").toLowerCase();
    return String(q || "").toLowerCase().split(/\s+/).filter(Boolean).every(function (w) { return hay.indexOf(w) >= 0; });
  }
  /* 검색어를 빼고 나머지 조건(상위·세부 카테고리·지역·등급·계절·별점)만 본다 — 검색 범위 칩 건수용 */
  function filterMatch(p) {
    if (!inGroup(p)) return false;
    if (state.cat !== "all" && p.cat !== state.cat) return false;
    if (state.area !== "all" && p.area !== state.area) return false;
    if (state.grade !== "all" && String(p.grade) !== state.grade) return false;
    if (!seasonOk(p)) return false;
    if (state.rateMin && (state.rating[p.id] || 0) < state.rateMin) return false;
    return true;
  }
  function matches(p) {
    if (!filterMatch(p)) return false;
    var q = scopeQ();
    if (!q) return true;
    return qMatch(p, q);
  }
  /* 검색 범위 줄 — 04 티켓·체험 고르기, 06 동선 지도, 검색 팝업 맨 위에 같은 벌을 그린다 */
  function qScopeHtml() {
    var q = (state.q || "").trim();
    var on = !!q && state.qScope === "search";
    var pool = (state.places || []).filter(filterMatch);
    var hits = q ? pool.filter(function (p) { return qMatch(p, q); }).length : 0;
    var html = '<span class="qslabel">' + esc(T.places.scopeLabel) + "</span>" +
      '<button type="button" class="chip qchip" data-qscope="all" aria-pressed="' + (!on ? "true" : "false") + '">' +
        esc(T.places.all) + ' <i class="cn">' + nf(pool.length) + "</i></button>";
    if (q) {
      html += '<button type="button" class="chip qchip" data-qscope="search" aria-pressed="' + (on ? "true" : "false") +
        '" title="' + esc(T.places.scopeSearch(q)) + '"><span class="qsl">' + esc(T.places.scopeSearch(q)) +
        '</span><i class="cn">' + nf(hits) + "</i></button>";
    } else {
      html += '<button type="button" class="chip qchip sc-empty" data-qscope="search" data-empty="1" aria-pressed="false" title="' +
        esc(T.places.scopeEmptyHint) + '"><span class="qsl">' + esc(T.places.scopeSearchEmpty) + "</span></button>";
    }
    if (q && !on) html += '<span class="qnote tiny" role="status">' + esc(T.places.scopeOff) + "</span>";
    return html;
  }
  function paintQScope() {
    var q = (state.q || "").trim();
    var off = !!q && state.qScope !== "search";
    ["#qScope04", "#qScopeMap", "#qScopeDock"].forEach(function (sel) {
      var el = $(sel);
      if (!el) return;
      var sig = q + "|" + state.qScope + "|" + (state.places || []).length + "|" + state.group + "|" + state.cat + "|" + state.area + "|" + state.grade + "|" + state.season + "|" + state.rateMin + "|" + Object.keys(state.rating || {}).length;
      if (el.__sig === sig) return;
      el.__sig = sig;
      el.innerHTML = qScopeHtml();
      el.classList.toggle("off", off);
    });
    /* "전체"(검색어 미적용) 상태면 검색창을 살짝 흐리게 — 지워지지 않고 남아 있음을 보여 준다 */
    var fb = $(".qpanel .findbox");
    if (fb) fb.classList.toggle("q-off", off);
  }
  /* the name the reader sees, in the language of the page: Korean sorts by 가나다,
     English by abc, and a Chinese-only record falls back to its local name */
  function sortName(p) {
    return LANG === "en" ? (p.name || p.local || "") : (p.name || p.local || "");
  }
  function sorted(list) {
    var arr = list.slice();
    var byName = function (a, b) {
      return sortName(a).localeCompare(sortName(b), LOCALE, { numeric: true, sensitivity: "base" }) ||
        String(a.local || "").localeCompare(String(b.local || ""));
    };
    if (state.view === "grade") arr.sort(function (a, b) { return (a.grade || 9) - (b.grade || 9) || a.price - b.price; });
    else if (state.view === "rate") arr.sort(function (a, b) {
      return (state.rating[b.id] || 0) - (state.rating[a.id] || 0) ||
        (state.rec[b.id] ? 1 : 0) - (state.rec[a.id] ? 1 : 0) || (a.grade || 9) - (b.grade || 9);
    });
    else if (state.view === "area") arr.sort(function (a, b) { return areaName(a.area).localeCompare(areaName(b.area), LOCALE) || byName(a, b); });
    else if (state.view === "name") arr.sort(byName);
    else arr.sort(function (a, b) { return catName(a.cat).localeCompare(catName(b.cat), LOCALE) || byName(a, b); });
    return arr;
  }
  function stars(id) {
    var v = state.rating[id] || 0;
    return '<span class="stars" role="group" aria-label="' + (LANG === "en" ? "Your rating" : "내 별점") + '">' +
      [1, 2, 3, 4, 5].map(function (n) {
        return '<button type="button" data-star="' + esc(id) + '" data-v="' + n + '" class="' + (n <= v ? "on" : "") + '" aria-label="' + n + '">★</button>';
      }).join("") + "</span>";
  }
  /* 계절 표시 — 사계절(all)만인 곳에는 붙이지 않는다(카드가 지저분해진다) */
  function seasonBadges(p) {
    var arr = seasonsOf(p).filter(function (k) { return k !== "all" && T.places.seasons[k]; });
    return arr.map(function (k) {
      return '<span class="badge season">' + T.places.seasonIcons[k] + " " + esc(T.places.seasons[k]) + "</span>";
    }).join("");
  }
  function priceText(p) {
    if (p.price) return money(p.price);
    if (p.priceNote) return p.priceNote;
    return T.places.freePrice;
  }
  /* v2.19.0 — 장소명 옆 사진 배지. 실제 사진이 1장 이상 있는 곳에만 붙이고(갤러리 장수와 일치),
     0장인 곳에는 아무것도 그리지 않는다. 미니앱은 접촉판 1칸이 있는 곳만 사진이 보인다. */
  function photoN(p) {
    if (!p) return 0;
    if (p.imgs && p.imgs.length) return p.imgs.length;
    if (p.img) return 1;
    if (p.imgSheet) return 1;
    return 0;
  }
  function namePh(p) {
    var n = photoN(p);
    if (!n) return "";
    return ' <span class="badge ph-badge nm-ph" aria-label="' + esc(T.places.photoCount(n)) + '">📷 ' + n + "</span>";
  }
  /* v2.20.0 — 폐업·휴관·변경 상태 배지. 데이터에 status·statusText 가 있는 곳에만 붙이고(평상시 장소는 필드 없음 → 아무것도 그리지 않는다),
     목록·검색·코스·지도 칩에는 짧은 배지(⛔ 폐업 / 🚫 휴관 / ⚠️ 변경)만, 상세 팝업 제목에는 배지와 날짜·변경 사유를 함께 보여 준다. */
  var STATUS_KINDS = { closed: 1, temp_closed: 1, changed: 1 };
  function statusKind(p) {
    if (!p || !p.status || !STATUS_KINDS[p.status]) return "";
    if (!String(p.statusText || "").trim()) return "";
    return p.status;
  }
  function statusLabel(kind) { return ((T.places.statusLabels || {})[kind]) || ""; }
  function statusBadgeHtml(k, tx) {
    return ' <span class="badge st-badge st-' + k + '" aria-label="' + esc(statusLabel(k) + (tx ? " · " + tx : "")) + '">' + esc(statusLabel(k)) + "</span>";
  }
  function statusBadge(p) {
    var k = statusKind(p);
    return k ? statusBadgeHtml(k, String(p.statusText || "").trim()) : "";
  }
  function statusHead(p) {
    var k = statusKind(p);
    if (!k) return "";
    return '<span class="st-head st-' + k + '"><span class="badge st-badge st-' + k + '">' + esc(statusLabel(k)) +
      '</span><span class="st-head-tx">' + esc(String(p.statusText || "").trim()) + "</span></span>";
  }
  function statusCallout(p) {
    var k = statusKind(p);
    if (!k) return "";
    var ck = p.statusChecked || (D.meta && D.meta.statusChecked) || "";
    return '<div class="st-call st-' + k + '" id="placeStatus" role="note">' +
      '<div class="st-call-h"><span class="st-call-b">' + esc(statusLabel(k)) + '</span>' +
        '<b class="st-call-tx">' + esc(String(p.statusText || "").trim()) + "</b></div>" +
      (ck ? '<p class="st-call-m">' + esc(T.places.statusChecked(ck)) + "</p>" : "") + "</div>";
  }
  function spotCard(p) {
    var isSel = V2 ? planIds().indexOf(p.id) >= 0 : !!state.sel[p.id];
    return '<article class="spot" data-id="' + esc(p.id) + '" data-open="' + esc(p.id) + '">' +
      '<div class="spot-h"><span class="ic" aria-hidden="true">' + esc(catIcon(p.cat)) + "</span>" +
        '<div class="t"><b><button type="button" class="spot-name" data-open="' + esc(p.id) + '">' + esc(p.name) + "</button>" + namePh(p) + statusBadge(p) + "</b>" +
        "<small>" + esc(p.local || "") + (p.local ? " · " : "") + esc(areaName(p.area)) + "</small></div>" +
        '<div class="p">' + esc(priceText(p)) + "<small>" + (p.price ? krw(p.price) : "") + "</small></div></div>" +
      '<p class="spot-d">' + esc(p.desc) + "</p>" +
      '<div class="spot-meta">' +
        (state.cities.length > 1 ? '<span class="badge city">' + esc(cityName(p.city)) + "</span>" : "") +
        '<span class="badge g' + (p.grade || 3) + '">' + esc(D.grades[p.grade] || "") + "</span>" +
        '<span class="badge">' + esc(catName(p.cat)) + "</span>" +
        seasonBadges(p) +
        (p.hours ? '<span class="badge">' + esc(p.hours) + "</span>" : "") +
        (p.mins ? '<span class="badge">' + p.mins + " " + T.places.min + "</span>" : "") +
        (p.closed && !/^(없음|무휴|None|none|-)$/i.test(p.closed) ? '<span class="badge">' + esc(p.closed) + "</span>" : "") +
      "</div>" +
      '<div class="spot-act">' +
        '<button type="button" class="mini" data-sel="' + esc(p.id) + '" aria-pressed="' + (isSel ? "true" : "false") + '">' + (isSel ? T.places.onRoute : T.places.addRoute) + "</button>" +
        bookingLink(p) +
        '<button type="button" class="mini" data-rec="' + esc(p.id) + '" aria-pressed="' + (state.rec[p.id] ? "true" : "false") + '">' + (state.rec[p.id] ? T.places.recOn : T.places.rec) + "</button>" +
        '<button type="button" class="mini" data-open="' + esc(p.id) + '">' + T.places.detail + "</button>" +
        stars(p.id) +
      "</div></article>";
  }

  /* a booking button sits right beside “add to route”: the one 예매 button opens the
     site selector sheet with only the sites that really take this place */
  function bookingLink(p) { return bookBtnPlace(p, "mini mini-book"); }
  var BROWSE_GROUPS = ["cat", "area", "grade", "season", "rate"];
  /* what the closed header shows on its right: the filter it is holding */
  function groupValue(k) {
    if (k === "cat") return (state.group === "all" ? "" : groupName(state.group) + (state.cat === "all" ? "" : " · ")) +
      (state.cat === "all" ? (state.group === "all" ? T.places.all : "") : catName(state.cat));
    if (k === "area") return state.area === "all" ? T.places.all : areaName(state.area);
    if (k === "grade") return state.grade === "all" ? T.places.all : String(state.grade) + "";
    if (k === "season") return state.season === "all" ? T.places.all
      : T.places.seasonIcons[state.season === "year" ? "all" : state.season] + " " +
        T.places.seasons[state.season === "year" ? "all" : state.season];
    if (state.rateMin === 4) return T.places.rate4;
    if (state.rateMin === 3) return T.places.rate3;
    return T.places.all;
  }

  /* 상위 카테고리 칩 — 장소 탐색 맨 위와 지도 안에 같은 벌을 그린다(현재 지역 기준 실시간 건수). */
  function groupChipHtml(attr, pool) {
    var counts = {};
    groups().forEach(function (g) { counts[g.key] = 0; });
    pool.forEach(function (p) { if (counts.hasOwnProperty(p.group)) counts[p.group]++; });
    var one = function (key, name, n) {
      var on = state.group === key;
      var dot = key === "all" ? "" : '<i class="gdot" style="background:' + groupColor(key) + '" aria-hidden="true"></i>';
      return '<button type="button" class="chip gchip" ' + attr + '="' + esc(key) + '" aria-pressed="' + (on ? "true" : "false") + '">' +
        dot + esc(name) + ' <i class="cn">' + n + '</i></button>';
    };
    var html = one("all", T.places.all, pool.length);
    groups().forEach(function (g) { html += one(g.key, g.name, counts[g.key] || 0); });
    return html;
  }
  function paintGroupUI() {
    var pool = state.places || [];
    var host = $("#groupChips");
    if (host) host.innerHTML = groupChipHtml("data-topgroup", pool);
    var mhost = $("#mpGroups");
    if (mhost) mhost.innerHTML = '<span class="tiny grouplabel-inline">' + esc(T.map.groupLabel) + '</span>' + groupChipHtml("data-mgroup", pool);
  }
  /* 상위 카테고리 고르기 — 목록과 지도가 같은 값을 본다. 그룹에 없는 세부 분류가 걸려 있으면 푼다. */
  function setGroup(g) {
    if (g !== "all" && !groups().some(function (x) { return x.key === g; })) g = "all";
    state.group = g;
    lsSet("group", g);
    if (state.cat !== "all" && g !== "all") {
      var hit = false;
      state.places.forEach(function (p) { if (p.group === g && p.cat === state.cat) hit = true; });
      if (!hit) { state.cat = "all"; lsSet("cat", "all"); }
    }
    paintGroupUI();
    paintBrowse();
    renderSpots();
    renderMap(true);
  }

  function paintBrowse() {
    paintGroupUI();
    $$("[data-view]").forEach(function (b) {
      var k = b.getAttribute("data-view");
      var on = k === state.view;
      b.classList.toggle("on", on);
      b.setAttribute("aria-pressed", on ? "true" : "false");
      if (b.hasAttribute("data-group")) {
        var open = state.openGroup === k;
        b.setAttribute("aria-expanded", open ? "true" : "false");
        b.classList.toggle("open", open);
        var bv = b.querySelector(".bv");
        if (bv) bv.textContent = groupValue(k) === T.places.all ? "" : groupValue(k);
      }
    });
    var host = $("#filterHost"), mhost = $("#mpFilterHost");
    if (!host && !mhost) return;
    var chip = function (attr, val, label, n, on) {
      return '<button type="button" class="chip' + (on ? " on" : "") + '" ' + attr + '="' + esc(val) +
        '" aria-pressed="' + (on ? "true" : "false") + '">' + esc(label) +
        (n == null ? "" : ' <i class="cn">' + n + "</i>") + "</button>";
    };
    var pool = state.places;
    /* 상위 카테고리를 고르면 그 안의 세부 분류만 · 건수도 그 안에서 센다 */
    var gpool = pool.filter(inGroup);
    var html = "";
    BROWSE_GROUPS.forEach(function (k) {
      var chips = "", i;
      if (k === "cat") {
        chips = chip("data-cat", "all", T.places.all, gpool.length, state.cat === "all");
        (D.cats || []).forEach(function (c, ci) {
          var n = gpool.filter(function (p) { return p.cat === c.key; }).length;
          if (n) chips += chip("data-cat", c.key, c.ic + " " + c.name, n, state.cat === c.key);
        });
      } else if (k === "area") {
        chips = chip("data-area", "all", T.places.all, gpool.length, state.area === "all");
        var seen = {};
        var areas = [];
        gpool.forEach(function (p) { if (!seen[p.area]) { seen[p.area] = 0; areas.push(p.area); } seen[p.area]++; });
        areas.sort(function (a, b) { return areaName(a).localeCompare(areaName(b), LOCALE); });
        areas.forEach(function (a) { chips += chip("data-area", a, areaName(a), seen[a], state.area === a); });
      } else if (k === "grade") {
        chips = chip("data-grade", "all", T.places.all, gpool.length, state.grade === "all");
        ["1", "2", "3"].forEach(function (g) {
          var n = gpool.filter(function (p) { return String(p.grade) === g; }).length;
          if (n) chips += chip("data-grade", g, D.grades[g], n, state.grade === g);
        });
      } else if (k === "season") {
        /* 전체 · 🌸 봄 · ☀️ 여름 · 🍂 가을 · ❄️ 겨울 · 🗓 사계절 — 중국·일본 같은 줄 */
        chips = chip("data-season", "all", T.places.all, gpool.length, state.season === "all");
        ["spring", "summer", "autumn", "winter", "year"].forEach(function (s) {
          var key = s === "year" ? "all" : s;
          var n = gpool.filter(function (p) {
            var arr = seasonsOf(p);
            return s === "year" ? arr.indexOf("all") >= 0 : arr.indexOf(s) >= 0;
          }).length;
          if (n) chips += chip("data-season", s, T.places.seasonIcons[key] + " " + T.places.seasons[key], n, state.season === s);
        });
      } else {
        chips = chip("data-rate", "0", T.places.all, null, !state.rateMin);
        chips += chip("data-rate", "4", T.places.rate4, gpool.filter(function (p) { return (state.rating[p.id] || 0) >= 4; }).length, state.rateMin === 4);
        chips += chip("data-rate", "3", T.places.rate3, gpool.filter(function (p) { return (state.rating[p.id] || 0) >= 3; }).length, state.rateMin === 3);
      }
      html += '<div class="__L__" data-list="' + k + '"' + (state.openGroup === k ? "" : " hidden") +
        '><div class="chips">' + chips + "</div></div>";
    });
    /* 04 목록 쪽은 .blist, 06 지도 쪽은 .mblist — 같은 칩을 두 자리에 그린다(검사·스타일 구분) */
    if (host) host.innerHTML = html.replace(/__L__/g, "blist");
    if (mhost) mhost.innerHTML = html.replace(/__L__/g, "mblist");
  }
  /* ---------------------------------------------------------------- accordion list */
  /* 200곳이 넘는 목록을 한 번에 펼쳐 두면 찾기가 어렵다(2026-12-13 요청). 그래서
     카테고리·지역·등급으로 보는 목록은 그룹 머리만 늘어놓고, 머리를 누른 그룹만
     장소 카드를 펼친다. 그룹 이름·개수는 지금 걸린 조건의 목록에서 매번 세므로
     장소를 추가하면 개수도 저절로 따라온다. */
  function spotGroupKey(p) {
    if (state.view === "cat") return p.cat;
    if (state.view === "area") return p.area;
    if (state.view === "grade") return String(p.grade);
    if (state.view === "season") return seasonsOf(p)[0] || "all";
    return "";
  }
  function spotGroupName(k) {
    if (state.view === "cat") return catName(k);
    if (state.view === "area") return areaName(k);
    if (state.view === "grade") return D.grades[k] || (T.places.grade(k));
    if (state.view === "season") return T.places.seasons[k] || T.places.seasons.all;
    return "";
  }
  function spotGroupIcon(k) {
    if (state.view === "cat") return catIcon(k);
    if (state.view === "grade") return "★";
    if (state.view === "season") return T.places.seasonIcons[k] || "";
    return "";
  }
  /* 검색어·필터·보기가 바뀌면 그 전에 접고 펼친 기억은 버린다 — 새 결과는
     바로 보여야 하고, 같은 목록을 다시 그릴 때(동선 담기·별점)만 기억을 쓴다 */
  function groupSig() {
    return [state.view, scopeQ(), state.group, state.cat, state.area, state.grade, state.season, state.rateMin].join("|");
  }
  function openGroupsRemembered(k) {
    return Object.prototype.hasOwnProperty.call(state.openGroups, k) ? state.openGroups[k] : null;
  }
  function paintGroupButtons(grouped) {
    var box = $("#grpBtns");
    if (box) box.hidden = !grouped;
  }
  function setAllGroups(open) {
    $$("#spotList details.spot-group").forEach(function (d) {
      d.open = open;
      state.openGroups[d.getAttribute("data-group-key")] = open;
    });
  }
  function renderSpots() {
    var host = $("#spotList");
    if (!host) return;
    var list = sorted(state.places.filter(matches));
    var grouped = state.view === "cat" || state.view === "area" || state.view === "grade" || state.view === "season";
    var sig = groupSig();
    if (state.grpSig !== sig) { state.grpSig = sig; state.openGroups = {}; }
    var html = "";
    if (grouped) {
      /* 걸러 낸 목록에 실제로 있는 그룹만, 정렬된 순서대로 */
      var keys = [], byKey = {};
      list.forEach(function (p) {
        var k = spotGroupKey(p);
        if (!byKey[k]) { byKey[k] = []; keys.push(k); }
        byKey[k].push(p);
      });
      var forceOpen = !!scopeQ() || state.group !== "all" || state.cat !== "all" ||
        state.area !== "all" || state.grade !== "all" || state.season !== "all" || !!state.rateMin;
      keys.forEach(function (k) {
        var remembered = openGroupsRemembered(k);
        var open = remembered === null ? forceOpen : remembered;
        html += '<details class="spot-group" data-group-key="' + esc(k) + '"' + (open ? " open" : "") + ">" +
          '<summary class="grouplabel">' +
            '<span class="gic" aria-hidden="true">' + esc(spotGroupIcon(k)) + "</span>" +
            '<span class="gname">' + esc(spotGroupName(k)) + "</span>" +
            '<span class="badge">' + byKey[k].length + "</span>" +
            '<span class="caret" aria-hidden="true">▾</span>' +
          "</summary>" +
          '<div class="spot-group-body">' + byKey[k].map(spotCard).join("") + "</div></details>";
      });
    } else {
      html = list.map(spotCard).join("");
    }
    host.innerHTML = html || '<div class="emptyhint">' + T.places.empty + "</div>";
    /* 접고 펼친 상태를 기억한다 — 다시 그려도 열어 둔 그룹은 열린 채로 남는다 */
    $$("#spotList details.spot-group").forEach(function (d) {
      d.addEventListener("toggle", function () {
        state.openGroups[d.getAttribute("data-group-key")] = d.open;
      });
    });
    paintGroupButtons(grouped);
    paintQScope();
    $("#spotCount").textContent = T.places.count(list.length, state.places.length);
    paintSelBar();
    /* 평균 별점 배지(장소별 별점·후기 API) — fn-ratings.js 가 없으면 그냥 넘어간다 */
    if (window.FN_RATINGS) FN_RATINGS.refresh();
  }

  /* ---------------------------------------------------------------- floating search */
  /* The keyword box rides with the interpreter in the bottom-right dock, so a place
     can be found from any tab. Where it sits, the results open right there: a tap
     opens the place card, and “see all” hands the same query to the ticket tab. */
  function qHits(q) {
    var words = String(q || "").toLowerCase().split(/\s+/).filter(Boolean);
    if (!words.length) return [];
    return state.places.filter(function (p) {
      var hay = [p.name, p.local, p.desc, p.tip, p.area, p.cat, (p.tags || []).join(" "), p.priceNote,
        cityName(p.city)].join(" ").toLowerCase();
      return words.every(function (w) { return hay.indexOf(w) >= 0; });
    });
  }
  function paintSearch() {
    var res = $("#qResults"), hint = $("#qHint"), go = $("#qGo");
    if (!res) return;
    var q = (state.q || "").trim();
    var rows = q ? sorted(qHits(q)) : [];
    if (q && res.__q !== q) { res.__q = q; }
    if (go) {
      go.hidden = !q;
      go.disabled = !rows.length;
      go.textContent = T.dock.seeAll(rows.length);
    }
    if (!q) { res.innerHTML = ""; if (hint) hint.textContent = T.dock.empty; return; }
    if (!rows.length) { res.innerHTML = ""; if (hint) hint.textContent = T.dock.none; return; }
    var top = rows.slice(0, 6);
    var applied = state.qScope === "search";
    res.innerHTML = '<p class="tiny qcount' + (applied ? "" : " qcnt-off") + '">' +
      esc(applied ? T.dock.found(rows.length) : T.dock.foundOff(rows.length)) + "</p>" +
      top.map(function (p) {
        return '<button type="button" class="qrow" data-open="' + esc(p.id) + '"><span class="qn">' + esc(p.name) +
          namePh(p) + statusBadge(p) + '</span><small>' + esc(catName(p.cat)) + " · " + esc(areaName(p.area)) + "</small></button>";
      }).join("") +
      (rows.length > top.length ? '<p class="tiny qmore">' + esc(T.dock.more(rows.length - top.length)) + "</p>" : "");
    if (hint) hint.textContent = "";
  }
  /* v2.18.0 — 검색 팝업의 두 모드 (확정 규칙)
     live  : 🔎 전역 장소 검색으로 연 보통 팝업 — 입력하는 동안 바로 미리 보여 주고,
             「확인」은 저장·적용, 「취소」는 연 때의 검색어·범위로 되돌린다.
     scope : 「장소검색 (단어)」 칩으로 연 팝업 — 이전 검색어가 이미 재적용된 채 열리고, 입력은 초안다.
             「확인」을 눌러야 그 내용으로 적용되고, 「취소」/× 로 닫으면 재적용된 이전 검색어가 그대로 남는다. */
  var SEARCH = { mode: "live", baseQ: null, baseScope: null };
  function paintDraftHint() {
    var p = $("#qPanel"), h = $("#qDraftHint"), inp = $("#search");
    if (!h) return;
    var open = !!(p && !p.hidden);
    var draft = inp ? inp.value.trim() : "";
    var diff = !!(open && SEARCH.mode === "scope" && draft !== (state.q || "").trim());
    h.hidden = !diff;
    h.textContent = diff ? T.dock.draftHint : "";
    var ap = $("#qApply");
    if (ap) ap.classList.toggle("attn", diff);
    if (p) p.setAttribute("data-mode", SEARCH.mode);
  }
  function applySearch() {
    var inp = $("#search");
    var v = inp ? inp.value.trim() : "";
    state.q = v;
    state.qScope = v ? "search" : "all";
    lsSet("q", state.q); lsSet("qScope", state.qScope);
    SEARCH.baseQ = state.q; SEARCH.baseScope = state.qScope;
    toggleSearch(false);
    paintSearch(); paintQScope(); renderSpots(); renderMap(true);
  }
  function cancelSearch() {
    var p = $("#qPanel");
    if (p && !p.hidden && SEARCH.baseQ !== null && SEARCH.baseQ !== undefined) {
      state.q = SEARCH.baseQ;
      state.qScope = SEARCH.baseScope || "all";
      if ($("#search")) $("#search").value = state.q;
    }
    toggleSearch(false);
    paintSearch(); paintQScope(); renderSpots(); renderMap(true);
  }
  function toggleSearch(force, opts) {
    var p = $("#qPanel"), b = $("#fabSearch");
    if (!p) return;
    var open = typeof force === "boolean" ? force : p.hidden;
    if (!open) {
      p.hidden = true;
      if (b) b.setAttribute("aria-expanded", "false");
      paintDraftHint();
      return;
    }
    var wasHidden = p.hidden;
    if (wasHidden) {
      SEARCH.baseQ = state.q || "";
      SEARCH.baseScope = state.qScope;
      SEARCH.mode = (opts && opts.mode === "scope") ? "scope" : "live";
    } else if (opts && opts.mode) {
      SEARCH.mode = opts.mode;
      SEARCH.baseQ = state.q || "";
      SEARCH.baseScope = state.qScope;
    }
    p.setAttribute("data-mode", SEARCH.mode);
    var inp = $("#search");
    if (inp && (wasHidden || (opts && opts.mode))) inp.value = state.q || "";
    p.hidden = false;
    if (b) b.setAttribute("aria-expanded", "true");
    paintSearch(); paintQScope(); paintDraftHint();
    if (inp) {
      inp.focus();
      try { inp.select(); } catch (e) {}
    }
  }


  function paintSelBar() {
    var bar = $("#selBar");
    if (!bar) return;
    var ids = pickedIds(), n = ids.length, fee = selTotal(ids);
    bar.innerHTML = '<span>' + T.places.selBar + ": " + T.places.selected(n, fee, D.meta.currency.symbol, fee * rate()) + "</span>" +
      '<span style="flex:1"></span>' +
      '<button type="button" class="btn sm" id="selPlanner">' + T.places.goPlanner + "</button>" +
      '<button type="button" class="btn sm" id="selMap">' + T.places.goMap + "</button>" +
      '<button type="button" class="btn sm" id="selClear">' + T.places.clearSel + "</button>";
    $("#selPlanner").addEventListener("click", function () { goTab(5); });
    $("#selMap").addEventListener("click", function () { goTab(6); });
    $("#selClear").addEventListener("click", clearPlanAll);
  }
  function placeFee(p) {
    var o = state.opt[p.id];
    if (o && Object.keys(o).length) {
      var sum = 0;
      (p.opts || []).forEach(function (op) { if (o[op.id]) sum += Number(op.f) || 0; });
      return sum;
    }
    return Number(p.price) || 0;
  }
  /* the places on the course: in the draft that is one list (state.planDays),
     so the ticket bar and the budget can never count something the map does not show */
  function pickedIds() { return V2 ? planIds() : state.order; }
  function selTotal(ids) {
    return (ids || pickedIds()).reduce(function (a, id) { var p = byId[id]; return a + (p ? placeFee(p) : 0); }, 0);
  }
  function toggleSel(id) {
    if (state.sel[id]) {
      delete state.sel[id];
      state.order = state.order.filter(function (x) { return x !== id; });
    } else {
      state.sel[id] = true;
      state.order.push(id);
      var p = byId[id];
      if (p && p.opts && p.opts.length && !state.opt[id]) {
        state.opt[id] = {}; state.opt[id][p.opts[0].id] = true; lsSet("opt", JSON.stringify(state.opt));
      }
    }
    lsSet("sel", JSON.stringify(state.sel)); lsSet("selOrder", state.order.join(","));
    renderSpots(); renderMap(); paintBudget();
  }

  /* ---------------------------------------------------------------- detail dialog */
  function dialogs() {
    return '<dialog id="placeDlg"><div class="dlg-h"><div class="t"><span class="k"></span><h3></h3></div>' +
      '<button class="dlg-x" data-close type="button" aria-label="' + T.places.close + '">✕</button></div>' +
      '<div class="dlg-body" id="placeDlgBody"></div><div class="dlg-foot" id="placeDlgFoot"></div></dialog>' +
      '<dialog id="sosDlg"><div class="dlg-h"><div class="t"><span class="k">SOS</span><h3>' + T.guides.sos + "</h3></div>" +
      '<button class="dlg-x" data-close type="button" aria-label="' + T.places.close + '">✕</button></div>' +
      '<div class="dlg-body" id="sosBody"></div></dialog>' +
      '<dialog id="fbDlg"><div class="dlg-h"><div class="t"><span class="k">FIELD NOTE</span><h3>' + T.guides.feedback + "</h3></div>" +
      '<button class="dlg-x" data-close type="button" aria-label="' + T.places.close + '">✕</button></div>' +
      '<div class="dlg-body"><label class="field"><span>' + T.guides.fbBody + '</span><textarea id="fbBody" rows="4"></textarea></label>' +
      '<p class="tiny" id="fbMsg" style="margin-top:6px"></p></div>' +
      '<div class="dlg-foot"><button class="btn primary" id="fbSend" type="button">' + T.guides.fbSend + "</button>" +
      '<button class="btn" data-close type="button">' + T.places.close + "</button></div></dialog>" +
      /* the subway's station card: a close-up map of the station and the hub places around it */
      '<dialog id="mStopDlg"><div class="dlg-h"><div class="t">' +
        '<span class="k" id="msK"></span><h3 id="msH"></h3></div>' +
        '<button class="dlg-x" type="button" id="msX" aria-label="' + esc(T.metro.close) + '">✕</button></div>' +
        '<div class="dlg-body" id="msBody"></div></dialog>' +
      /* «지역 선택» 팝업 — 4단계 행정구역(SVG 세계지도 → 국가 → 성·직할시 → 시 → 구·현) */
      '<dialog id="adminDlg" class="addlg" aria-labelledby="adminDlgH"><div class="dlg-h"><div class="t">' +
        '<span class="k">' + esc(T.admin.kicker) + '</span>' +
        '<h3 id="adminDlgH"><span>' + esc(T.admin.title) + '</span>' +
          '<span class="adcty" id="admCountries" role="group" aria-label="' + esc(T.admin.countriesAria) + '">' +
            '<button type="button" class="adcty-b" data-country-pick="cn" aria-pressed="false" title="' + esc(T.admin.countryPick(T.countries.cn)) + '">🇨🇳 ' + esc(T.countries.cn) + '</button>' +
            '<span class="adcty-sep" aria-hidden="true">·</span>' +
            '<button type="button" class="adcty-b" data-country-pick="jp" aria-pressed="false" title="' + esc(T.admin.countryPick(T.countries.jp)) + '">🇯🇵 ' + esc(T.countries.jp) + '</button>' +
            (T.countries.kr ? '<span class="adcty-sep" aria-hidden="true">·</span>' +
            '<button type="button" class="adcty-b" data-country-pick="kr" aria-pressed="false" title="' + esc(T.admin.countryPick(T.countries.kr)) + '">🇰🇷 ' + esc(T.countries.kr) + '</button>' : '') +
          '</span></h3></div>' +
        '<div class="dlg-acts">' +
          '<button type="button" class="btn primary ad-save" id="adminSave" data-admin-save="1">' + esc(T.admin.save) + '</button>' +
          '<button class="dlg-x" type="button" id="adminClose" data-admin-close="1" aria-label="' + esc(T.admin.close) + '">✕</button>' +
        '</div></div>' +
        '<div class="dlg-body" id="adminDlgBody">' + adminBrowserHtml() + "</div>" +
        '<div class="dlg-foot admin-foot"><button type="button" class="btn" id="adminReset">' + esc(T.admin.reset) + "</button>" +
        '<span class="tiny admin-tip">' + esc(T.admin.tip) + "</span></div>" +
        '<div class="adconf" id="admConfirm" hidden></div></dialog>' +
      /* 예매 사이트 선택 팝업 (2026-12-30, #34824) — 모든 예매 버튼이 여기로 모인다 */
      '<dialog id="bookDlg" class="bookdlg" aria-labelledby="bookDlgH"><div class="dlg-h"><div class="t">' +
        '<span class="k">' + esc(T.book.kicker) + '</span>' +
        '<h3 id="bookDlgH">' + esc(T.book.title) + '<small id="bookDlgSub"></small></h3></div>' +
        '<button class="dlg-x" data-close type="button" aria-label="' + esc(T.book.close) + '">✕</button></div>' +
        '<div class="dlg-body" id="bookDlgBody"></div>' +
        '<div class="dlg-foot book-foot"><p class="tiny book-note">' + esc(T.book.note) + '</p>' +
        '<button type="button" class="btn" data-close>' + esc(T.book.close) + '</button></div></dialog>' +
      /* 입국 서류 매뉴얼 팝업 (v2.14.0, v2.14.1부터 출발 전 준비 매뉴얼 1. 여권·입국 항목 버튼이 연다) */
      '<dialog id="entryDlg" class="entrydlg" aria-labelledby="entryDlgH"><div class="dlg-h"><div class="t">' +
        '<span class="k" id="entryDlgK"></span><h3 id="entryDlgH"></h3></div>' +
        '<button class="dlg-x" data-close type="button" aria-label="' + esc(T.places.close) + '">✕</button></div>' +
        '<div class="dlg-body" id="entryDlgBody"></div>' +
        '<div class="dlg-foot"><button type="button" class="btn" data-close>' + esc(T.places.close) + '</button></div></dialog>' +
      itrDialog();
  }
  /* “함께 가면 좋은 곳” — the pairings come baked into the data (curated pairs first,
     then the nearest well-matched places in the same city), so every place
     has 2–3. Each row adds to the course in one tap and opens the partner. */
  function onRoute(id) { return V2 ? planIds().indexOf(id) >= 0 : !!state.sel[id]; }
  function recsBlock(p) {
    var recs = (p.recs || []).filter(function (r) { return byId[r.id]; });
    if (!recs.length) return "";
    return '<div class="recs" id="placeRecs"><h4>' + T.places.recTitle + '</h4>' +
      '<p class="tiny">' + T.places.recHint + "</p>" +
      recs.map(function (r) {
        var q = byId[r.id], on = onRoute(q.id);
        return '<div class="rec">' +
          '<button type="button" class="rec-t" data-open="' + esc(q.id) + '" aria-label="' + esc(q.name) + " " + esc(T.places.recOpen) + '">' +
            '<span class="ic" aria-hidden="true">' + esc(catIcon(q.cat)) + "</span>" +
            '<span class="tt"><b>' + esc(q.name) + namePh(q) + statusBadge(q) + "</b><small>" + esc(r.why || "") + "</small></span></button>" +
          '<button type="button" class="btn sm rec-a" data-recsel="' + esc(q.id) + '" aria-pressed="' + (on ? "true" : "false") + '">' +
            (on ? T.places.recAdded : T.places.recAdd) + "</button></div>";
      }).join("") + "</div>";
  }
  /* keep every “+ 담기 / ✓ 담김” in the open dialog in step with the course */
  function paintRecs() {
    $$("#placeDlg [data-recsel]").forEach(function (b) {
      var on = onRoute(b.getAttribute("data-recsel"));
      b.setAttribute("aria-pressed", on ? "true" : "false");
      b.textContent = on ? T.places.recAdded : T.places.recAdd;
    });
  }
  /* ---------------------------------------------------------------- nearby, by distance */
  /* “근처 추천” — 2026-12-13 요청. 같은 도시의 다른 장소를 좌표(하버사인) 거리순으로
     세 묶음(명소 / 식당 / 숙소)으로 나눠 보여 준다. 식당·숙소가 아직 없는 도시는
     그 묶음을 통째로 그리지 않으므로 빈 제목과 빈 상자가 남지 않는다. */
  function kmBetween(a, b) {
    if (!a || !b) return null;
    if (a.lat == null || a.lon == null || b.lat == null || b.lon == null) return null;
    var R = 6371, rad = Math.PI / 180;
    var dLat = (b.lat - a.lat) * rad, dLon = (b.lon - a.lon) * rad;
    var h = Math.sin(dLat / 2) * Math.sin(dLat / 2) +
      Math.cos(a.lat * rad) * Math.cos(b.lat * rad) * Math.sin(dLon / 2) * Math.sin(dLon / 2);
    return 2 * R * Math.asin(Math.min(1, Math.sqrt(h)));
  }
  /* 320m · 1.2km — 상세창의 근처 추천은 이동수단 줄(distText)과 달리 붙여 쓴다 */
  function nearDist(km) {
    if (km == null) return "";
    if (km < 1) {
      var m = Math.round(km * 1000);
      if (m >= 100) m = Math.round(m / 10) * 10;      /* 617m → 620m */
      return Math.max(10, m) + "m";
    }
    return (km < 10 ? km.toFixed(1) : String(Math.round(km))) + "km";
  }
  function nearbyGroups(p) {
    var out = { sight: [], food: [], stay: [] };
    if (!p || p.lat == null || p.lon == null) return out;
    var rows = [];
    (D.places || []).forEach(function (q) {
      if (q.id === p.id || q.city !== p.city) return;
      var km = kmBetween(p, q);
      if (km != null) rows.push({ p: q, km: km });
    });
    rows.sort(function (a, b) { return a.km - b.km; });
    rows.forEach(function (r) {
      if (r.p.cat === "food") { if (out.food.length < 3) out.food.push(r); }
      else if (r.p.cat === "stay") { if (out.stay.length < 3) out.stay.push(r); }
      else if (out.sight.length < 3) out.sight.push(r);
    });
    return out;
  }
  function nearRow(r) {
    var q = r.p, on = onRoute(q.id);
    var sub = catName(q.cat) + (q.area ? " · " + areaName(q.area) : "");
    return '<div class="rec">' +
      '<button type="button" class="rec-t" data-open="' + esc(q.id) + '" aria-label="' + esc(q.name) + " " + esc(T.places.recOpen) + '">' +
        '<span class="ic" aria-hidden="true">' + esc(catIcon(q.cat)) + "</span>" +
        '<span class="tt"><b>' + esc(q.name) + namePh(q) + statusBadge(q) + "</b><small>" + esc(sub) + "</small></span>" +
        '<i class="near-d">' + esc(nearDist(r.km)) + "</i></button>" +
      '<button type="button" class="btn sm rec-a" data-recsel="' + esc(q.id) + '" aria-pressed="' + (on ? "true" : "false") + '">' +
        (on ? T.places.recAdded : T.places.recAdd) + "</button></div>";
  }
  function nearBlock(p) {
    var g = nearbyGroups(p);
    var groups = [["sight", T.places.nearSight, g.sight],
                  ["food", T.places.nearFood, g.food],
                  ["stay", T.places.nearStay, g.stay]];
    var html = "";
    groups.forEach(function (grp) {
      if (!grp[2].length) return;            /* 그 도시에 없는 묶음은 숨긴다 */
      html += '<div class="near-grp" data-near="' + grp[0] + '"><h5>' + grp[1] + "</h5>" +
        grp[2].map(nearRow).join("") + "</div>";
    });
    if (!html) return "";
    return '<div class="near" id="placeNear"><h4>' + T.places.nearTitle + "</h4>" +
      '<p class="tiny">' + T.places.nearHint + "</p>" + html + "</div>";
  }
  /* ---- the place card's small map (2026-12-26) ----
     On the site it is a live OpenStreetMap tile map (Leaflet, zoom 16, 2x tiles on a
     high-density screen, the place in its top-category colour). In China the tile
     server can be blocked or slow, and the in-app copy has no network at all, so the
     baked city picture stays underneath until tiles have really arrived (the same
     tileload/tileerror pattern as the 06 route map); a run of errors or a timeout
     leaves the picture in charge — never an empty grey box. */
  var PM = (function () {
    var TILE = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
    var ATTR = '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> contributors';
    var P = { seq: 0, map: null, el: null, pick: null, p: null, timer: 0 };
    P.teardown = function () {
      P.seq++;
      if (P.timer) { clearTimeout(P.timer); P.timer = 0; }
      if (P.map) {
        try { P.map.dragging.disable(); } catch (e) {}
        try { P.map.touchZoom.disable(); } catch (e) {}
        try { P.map.scrollWheelZoom.disable(); } catch (e) {}
        try { P.map.remove(); } catch (e) {}
      }
      if (P.el) {
        P.el.classList.remove("pm-live");
        var bx = P.el.querySelector(".pm-tiles");
        if (bx && bx.parentNode) bx.parentNode.removeChild(bx);
      }
      P.map = null; P.el = null; P.pick = null; P.p = null;
      window.FN_PM_MAP = null;
    };
    /* the baked picture, centred on the place with one scale for x and y: a window about
       7.5 km across around the place (it used to be a 5 km cut of a 26 km city picture,
       stretched unevenly to the box), shrunk rather than blown up wherever the picture
       has the pixels for it. */
    P.fit = function () {
      var el = P.el, im = P.pick, p = P.p;
      if (!el || !im || !p) return;
      var img = el.querySelector(".pm-img");
      if (!img) return;
      var W = el.clientWidth, H = el.clientHeight;
      if (W < 20 || H < 20) return;
      var put = function () {
        var nw = img.naturalWidth, nh = img.naturalHeight;
        if (!nw || !nh) return;
        var mx = (im.lon1 - im.lon0) * 111320 * Math.cos(p.lat * Math.PI / 180) / nw;   /* metres per source px */
        var my = (im.lat1 - im.lat0) * 110574 / nh;
        var m = Math.max(mx, my) || mx;
        var k = W * m / 7500;                 /* CSS px per source px for a ~7.5 km wide window */
        if (k > 0.9) k = 0.9;                 /* never blow a picture up past its own pixels */
        if (k < 0.3) k = 0.3;
        var w = nw * k, h = nh * k;
        var fx = (p.lon - im.lon0) / (im.lon1 - im.lon0);
        var fy = (im.lat1 - p.lat) / (im.lat1 - im.lat0);
        img.style.width = w.toFixed(1) + "px";
        img.style.height = h.toFixed(1) + "px";
        img.style.left = (W / 2 - fx * w).toFixed(1) + "px";
        img.style.top = (H / 2 - fy * h).toFixed(1) + "px";
        img.classList.add("pm-show");
      };
      if (img.complete && img.naturalWidth) put();
      else img.addEventListener("load", put, { once: true });
    };
    P.live = function () {
      if (OFFLINE || !P.el || !P.p) return;
      var el = P.el, p = P.p, seq = ++P.seq;
      MPT.ready(function () {
        if (seq !== P.seq || !window.L || P.el !== el || !el.isConnected) return;
        var box = document.createElement("div");
        box.className = "pm-tiles";
        box.setAttribute("aria-hidden", "true");
        el.insertBefore(box, el.querySelector(".pm-open"));
        var map;
        try {
          map = L.map(box, {
            zoomControl: true, attributionControl: true, zoomSnap: 1, zoomDelta: 1,
            minZoom: 13, maxZoom: 18, dragging: true, touchZoom: true, scrollWheelZoom: false,
            doubleClickZoom: true, boxZoom: false, keyboard: false, inertia: true,
            zoomAnimation: false, fadeAnimation: false, markerZoomAnimation: false
          });
        } catch (e) { if (box.parentNode) box.parentNode.removeChild(box); return; }
        P.map = map;
        if (map.attributionControl) { map.attributionControl.setPrefix(""); map.attributionControl.setPosition("bottomleft"); }
        var col = groupColor(p.group || "");
        try {
          /* the place in its top-category colour: a dot with a soft ring, like the route map pins */
          L.circleMarker([p.lat, p.lon], { radius: 16, weight: 2, color: col, opacity: 0.35, fill: false, interactive: false }).addTo(map);
          L.circleMarker([p.lat, p.lon], { radius: 7, weight: 3, color: "#ffffff", opacity: 1,
            fillColor: col, fillOpacity: 1, interactive: false }).addTo(map);
        } catch (e) {}
        var tl = L.tileLayer(TILE, { maxZoom: 19, attribution: ATTR, crossOrigin: true, detectRetina: true });
        var loads = 0, errs = 0;
        function dead() {            /* the tiles are not coming: hand the card back to the picture */
          if (P.map !== map) return;
          if (P.timer) { clearTimeout(P.timer); P.timer = 0; }
          try { map.dragging.disable(); } catch (e) {}
          try { map.touchZoom.disable(); } catch (e) {}
          try { map.scrollWheelZoom.disable(); } catch (e) {}
          try { map.remove(); } catch (e) {}
          if (box.parentNode) box.parentNode.removeChild(box);
          P.map = null; window.FN_PM_MAP = null;
          el.classList.remove("pm-live");
        }
        function live() {
          if (P.map !== map || el.classList.contains("pm-live")) return;
          el.classList.add("pm-live");
          if (P.timer) { clearTimeout(P.timer); P.timer = 0; }
          map.invalidateSize({ animate: false, pan: false });
          window.FN_PM_MAP = map;
        }
        tl.on("tileload", function () { loads++; if (loads >= 2 || (loads >= 1 && errs === 0)) live(); });
        tl.on("tileerror", function () { errs++; if (errs >= 3 && loads < 2) dead(); });
        tl.addTo(map);
        map.setView([p.lat, p.lon], 16, { animate: false });
        P.timer = setTimeout(function () { if (P.map === map && !el.classList.contains("pm-live")) dead(); }, 3500);
        setTimeout(function () { if (P.map === map) map.invalidateSize({ animate: false, pan: false }); }, 80);
      });
    };
    return P;
  })();
  window.addEventListener("resize", function () {
    if (!PM.el) return;
    if (PM.map) { try { PM.map.invalidateSize({ animate: false, pan: false }); } catch (e) {} }
    PM.fit();
  });

  /* a small map at the top of the place card: the baked city picture (cut sharp and
     centred on the place) with the category pin, and on the site the live tile map
     layered over it by PM.live(). The open-in-maps link is a button over the map, so
     dragging and pinching the map never triggers it. */
  function placeMapBlock(p) {
    if (!p.lat || !p.lon) return "";
    var city = D.cities.filter(function (c) { return c.key === p.city; })[0] || state.cityData;
    var imgs = (city && city.map && city.map.img) || [];
    var pick = null;
    imgs.forEach(function (im) {
      if (im.lon0 <= p.lon && im.lon1 >= p.lon && im.lat0 <= p.lat && im.lat1 >= p.lat) {
        var area = (im.lon1 - im.lon0) * (im.lat1 - im.lat0);
        if (!pick || area < pick.area) pick = { im: im, area: area };
      }
    });
    PM.pick = pick ? pick.im : null;
    var inner = pick
      ? '<img class="pm-img" alt="" aria-hidden="true" src="' + esc(pick.im.file) + '">'
      : '<span class="pm-none">' + esc(areaName(p.area)) + "</span>";
    return '<h4>' + T.places.detailMap + '</h4>' +
      '<div class="placemap" id="placeMap" style="--pm-c:' + esc(groupColor(p.group || "")) + '">' +
        inner + '<span class="pm-pin" aria-hidden="true"></span>' +
        '<a class="pm-open" href="' + esc(mapLink(p)) + '" target="_blank" rel="noopener">' + esc(T.places.mapOpen) + " ↗</a></div>";
  }

  function openPlace(id) {
    var p = byId[id], dlg = $("#placeDlg");
    if (!p || !dlg) return;
    PM.teardown();                  /* an earlier place's tile map must go before the card is rebuilt */
    var opts = (p.opts || []);
    var chosen = state.opt[id] || {};
    $("#placeDlg .k").textContent = catName(p.cat) + " · " + areaName(p.area);
    $("#placeDlg h3").innerHTML = '<span class="h3-nm">' + esc(p.name) + "</span>" + namePh(p) + statusHead(p) + "<small>" + esc(p.local || "") + "</small>";
    $("#placeDlgBody").innerHTML =
      statusCallout(p) +
      photoBlock(p) +
      '<p><span class="badge g' + (p.grade || 3) + '">' + esc(D.grades[p.grade] || "") + "</span> <b>" + esc(priceText(p)) +
        (p.price ? " · " + krw(p.price) : "") + "</b></p>" +
      "<h4>" + T.places.detailWhat + "</h4><p>" + esc(p.desc) + "</p>" +
      ((p.view || []).length ? "<h4>" + T.places.detailView + '</h4><ul class="bul">' + p.view.map(function (v) { return "<li>" + esc(v) + "</li>"; }).join("") + "</ul>" : "") +
      (p.tip ? "<h4>" + T.places.detailTip + "</h4><p>" + esc(p.tip) + "</p>" : "") +
      "<h4>" + T.places.detailPractical + '</h4><dl class="kv">' +
        (p.hours ? "<dt>" + T.places.hours + "</dt><dd>" + esc(p.hours) + "</dd>" : "") +
        (p.closed ? "<dt>" + T.places.closed + "</dt><dd>" + esc(p.closed) + "</dd>" : "") +
        (p.access ? "<dt>" + T.places.access + "</dt><dd>" + esc(p.access) + "</dd>" : "") +
        (p.mins ? "<dt>" + T.places.allow + "</dt><dd>" + p.mins + " " + T.places.min + "</dd>" : "") +
        (p.best ? "<dt>" + T.places.best + "</dt><dd>" + esc(p.best) + "</dd>" : "") +
        (p.booking ? "<dt>" + T.places.booking + "</dt><dd>" + esc(p.booking) + "</dd>" : "") +
      "</dl>" +
      (p.note ? "<h4>" + T.places.note + "</h4><p>" + esc(p.note) + "</p>" : "") +
      placeMapBlock(p) +
      placeDirBlock(p) +
      nearBlock(p) +
      (opts.length ? "<h4>" + T.places.optTitle + '</h4><p class="tiny">' + T.places.optHint + "</p>" +
        opts.map(function (op) {
          return '<label class="opt"><input type="checkbox" data-opt="' + esc(op.id) + '" data-place="' + esc(p.id) + '"' + (chosen[op.id] ? " checked" : "") + ">" +
            "<span><b>" + esc(op.l) + "</b>" + (op.note ? "<small>" + esc(op.note) + "</small>" : "") + "</span>" +
            '<span class="fee">' + (Number(op.f) ? money(op.f) : T.places.freePrice) + "</span></label>";
        }).join("") : "") +
      '<div class="rev"><h4>' + T.places.revTitle + "</h4>" + stars(p.id) +
        '<div class="chips" style="margin-top:6px"><input id="revBox" type="text" maxlength="120" placeholder="' + esc(T.places.revPh) + '" value="' + esc(state.note[p.id] || "") + '">' +
        '<button class="btn sm" id="revSave" type="button">' + T.places.revSave + "</button></div></div>" +
      recsBlock(p);
    /* the 예매 button sits in the footer, next to 닫기 — it opens the site selector sheet */
    var bookBtn = bookBtnPlace(p, "btn");
    $("#placeDlgFoot").innerHTML =
      '<button type="button" class="btn primary" data-sel="' + esc(p.id) + '">' + ((V2 ? planIds().indexOf(p.id) >= 0 : state.sel[p.id]) ? T.places.onRoute : T.places.addRoute) + "</button>" +
      '<a class="btn" href="' + mapLink(p) + '" target="_blank" rel="noopener">' + T.places.openMaps + "</a>" +
      bookBtn +
      '<button type="button" class="btn" data-close>' + T.places.close + "</button>";
    $("#revSave").addEventListener("click", function () {
      var v = $("#revBox").value.trim();
      if (v) state.note[p.id] = v; else delete state.note[p.id];
      lsSet("note", JSON.stringify(state.note));
      try { localStorage.setItem("xh_spot_review:" + p.id, v); } catch (e) {}
      this.textContent = "✓";
    });
    hideBrokenPhoto();
    initGallery(p);
    /* 장소별 별점·후기 API 가 이 팝업의 평균 배지를 붙일 수 있게 장소 id 를 남긴다 */
    dlg.setAttribute("data-fn-place", p.id);
    PM.el = $("#placeDlgBody .placemap"); PM.p = p;
    if (typeof dlg.showModal === "function") { if (!dlg.open) dlg.showModal(); } else dlg.setAttribute("open", "");
    /* 보인 뒤에 맨 위로 — 닫혀 있을 때(display:none)는 scrollTop 대입이 먹지 않아 이전 위치가 되살아난다 (v2.15.1) */
    resetDlgScrollNow(dlg);
    PM.fit();
    PM.live();
    if (window.FN_RATINGS) FN_RATINGS.refresh();
  }
  /* 팝업 스크롤 맨 위로 (v2.15.1)
     장소 세부 팝업을 닫고 다른 장소를 열면 닫을 때의 스크롤 위치가 그대로 남던 문제(2026-12-31 요청).
     dialog 가 닫혀 있는 동안에는 display:none 이라 scrollTop 대입이 먹지 않으므로 «열린 뒤»에 되돌려야 한다.
     dialog 자신과 그 안의 모든 스크롤 상자(.dlg-body·내부 목록 포함)를 0 으로 맞추고, 모바일 Safari /
     iOS WebView 의 지연 레이아웃까지 덮도록 다음 두 프레임과 잠시 뒤에 한 번 더 확인한다. */
  function resetDlgScroll(d) {
    if (!d) return;
    try { d.scrollTop = 0; d.scrollLeft = 0; } catch (e) {}
    var all = d.getElementsByTagName("*");
    for (var i = 0; i < all.length; i++) { try { all[i].scrollTop = 0; all[i].scrollLeft = 0; } catch (e) {} }
  }
  function resetDlgScrollNow(d) {
    if (!d) return;
    resetDlgScroll(d);
    var isOpen = function () { return !!(d.open || (d.hasAttribute && d.hasAttribute("open"))); };
    if (typeof requestAnimationFrame === "function") {
      requestAnimationFrame(function () {
        if (!isOpen()) return;
        resetDlgScroll(d);
        requestAnimationFrame(function () { if (isOpen()) resetDlgScroll(d); });
      });
    }
    setTimeout(function () { if (isOpen()) resetDlgScroll(d); }, 80);
  }
  function mapLink(p) {
    if (D.meta.key === "jp" || D.meta.key === "kr") {
      return "https://www.google.com/maps/search/?api=1&query=" + p.lat + "," + p.lon;
    }
    return "https://uri.amap.com/marker?position=" + p.lon + "," + p.lat +
      "&name=" + encodeURIComponent(p.name) + "&coordinate=gaode&callnative=0";
  }

  /* ------------------------------------------------------------ 길찾기 모드 (v2.17.0)
     API 키·비용 없이 지도 앱의 공개 링크만으로 대중교통·도보·택시 길찾기를 연다.
       중국(高德/Amap): https://uri.amap.com/navigation?from=lon,lat,이름&to=lon,lat,이름&mode=bus|walk|car
         · from 을 비우면 앱이 지금 있는 곳을 출발지로 쓴다(공식 URI 규칙)
         · 좌표·이름 인코딩은 mapLink·driveMapUrl 과 같은 규칙(lon,lat,지역어 이름)
       일본(Google Maps): https://www.google.com/maps/dir/?api=1&origin=lat,lon&destination=lat,lon&travelmode=transit|walking|driving
         · origin 을 비우면 앱이 지금 있는 곳을 출발지로 쓴다
     출발지(a)가 없으면 목적지(b)만 넘겨 외부 앱이 현재 위치에서 출발하게 한다. */
  var DIR_MODES = ["transit", "walk", "drive"];
  var DIR_ICON = { transit: "🚇", walk: "🚶", drive: "🚕" };
  function dirUrl(a, b, mode) {
    if (!b || !hasCoords(b)) return "";
    if (D.meta.key === "cn") {
      var am = mode === "walk" ? "walk" : mode === "drive" ? "car" : "bus";
      var u = "https://uri.amap.com/navigation?";
      if (a && hasCoords(a)) u += "from=" + a.lon + "," + a.lat + "," + encodeURIComponent(a.name || "") + "&";
      return u + "to=" + b.lon + "," + b.lat + "," + encodeURIComponent(b.name || "") + "&mode=" + am;
    }
    var tm = mode === "walk" ? "walking" : mode === "drive" ? "driving" : "transit";
    var g = "https://www.google.com/maps/dir/?api=1";
    if (a && hasCoords(a)) g += "&origin=" + a.lat + "," + a.lon;
    return g + "&destination=" + b.lat + "," + b.lon + "&travelmode=" + tm;
  }
  /* 세 모드 칩 — 장소 세부 팝업과 내 위치 상자, 구간 줄이 같은 링크 규칙을 쓴다 */
  function dirChipsHtml(a, b) {
    if (!b || !hasCoords(b)) return "";
    return DIR_MODES.map(function (k) {
      return '<a class="dirchip" data-dir="' + k + '" href="' + esc(dirUrl(a, b, k)) + '" target="_blank" rel="noopener"' +
        ' aria-label="' + esc(T.map.dirAria(T.map.dir[k], b.name || "")) + '">' +
        '<i aria-hidden="true">' + DIR_ICON[k] + "</i>" + esc(T.map.dir[k]) + "</a>";
    }).join("");
  }
  /* 두 곳 사이 구간의 세 모드 칩 — 도시 사이(항공·철도) 구간에는 두지 않는다 */
  function hopDirRow(a, b) {
    if (!a || !b || !hasCoords(a) || !hasCoords(b)) return "";
    if (a.city && b.city && a.city !== b.city) return "";
    return '<div class="hopdirs" data-hopdir="' + esc(a.id + "|" + b.id) + '"><span class="dirchips">' +
      dirChipsHtml(a, b) + "</span></div>";
  }
  /* 장소 세부 팝업의 「여기까지 길찾기」 — 내 위치(GPS 를 잡았으면) 또는 지도 앱이 아는 현재 위치에서 출발 */
  function placeDirBlock(p) {
    if (!hasCoords(p)) return "";
    var from = meNode();
    return '<div class="dirbox" id="placeDir"><h4>' + esc(T.places.detailDir) + '</h4>' +
      '<div class="dirchips" role="group" aria-label="' + esc(T.places.detailDir) + '">' + dirChipsHtml(from, p) + "</div>" +
      '<p class="tiny dirhint">' + esc(from ? T.places.detailDirMe : T.places.detailDirAuto) + "</p></div>";
  }
  function closeDlg(d) {
    if (!d) return;
    resetDlgScroll(d);            /* 닫기 직전에 맨 위로 — 다음에 열 때 이전 위치가 되살아나지 않게 (v2.15.1) */
    if (d.id === "placeDlg") PM.teardown();
    if (typeof d.close === "function") d.close(); else d.removeAttribute("open");
  }
  /* 장소 사진 — 데이터에 img 가 있는 곳만(= 그 장소의 1:1 실사가 있는 곳). 1:1 사진이 없으면
     엉뚱한 대표 사진 대신 '등록된 실제 사진이 없습니다' 자리 표시 상자를 보여 준다.
     사진을 못 불러오면(onerror) 영역째로 조용히 사라진다.
     앱 안에서는 사진 한 장을 낱개 파일로 올릴 수 없어(80개 제한) 접촉판(imgSheet) 한 칸을 잘라 쓴다. */
  function photoBlock(p) {
    if (!p.img && !p.imgSheet) {
      return '<figure class="ph ph-empty"><div class="ph-empty-box"><span class="ph-empty-ic" aria-hidden="true">📷</span><span>' +
        esc(T.places.noPhoto) + "</span></div></figure>";
    }
    var alt = p.imgAlt || p.name;
    var cred = p.imgCred || "";
    var cap = T.places.photo + (cred ? " · " + cred : "");
    var src = p.imgSrc
      ? '<a href="' + esc(p.imgSrc) + '" target="_blank" rel="noopener nofollow">' + esc(cap) + "</a>"
      : esc(cap);
    var media;
    if (p.imgSheet) {
      var s = p.imgSheet;
      var style = "background-image:url('" + esc(s.f) + "');" +
        "background-size:" + (s.cols * 100) + "% " + (s.rows * 100) + "%;" +
        "background-position:" + (s.cols > 1 ? (s.c * 100 / (s.cols - 1)) : 0) + "% " +
        (s.rows > 1 ? (s.r * 100 / (s.rows - 1)) : 0) + "%";
      media = '<div class="ph-sprite" role="img" aria-label="' + esc(alt) + '" style="' + style + '"></div>';
      return '<figure class="ph">' + media + '<figcaption>' + src + "</figcaption></figure>";
    }
    if (p.imgs && p.imgs.length > 1) {
      /* 1~5장 갤러리 (v2.16.0) — 가로 스와이프(scroll-snap) + 좌/우 화살표 + 점·장수 표시.
         캡션·출처는 지금 보고 있는 사진의 것으로 바뀐다. */
      var gim = p.imgs, gn = gim.length;
      var slides = gim.map(function (im, i) {
        return '<div class="ph-slide" data-i="' + i + '"><img src="' + esc(im.src) + '" alt="' + esc(im.alt || alt) + '"' +
          (i === 0 ? "" : ' loading="lazy"') + ' decoding="async"></div>';
      }).join("");
      var dots = gim.map(function (im, i) {
        return '<button type="button" class="ph-dot' + (i === 0 ? " on" : "") + '" data-i="' + i +
          '" aria-label="' + esc(T.places.galOf(i + 1, gn)) + '" aria-current="' + (i === 0 ? "true" : "false") + '"></button>';
      }).join("");
      return '<figure class="ph ph-gal" data-count="' + gn + '">' +
        '<div class="ph-view">' +
          '<div class="ph-track" tabindex="0" role="group" aria-label="' + esc(T.places.galOf(1, gn)) + '">' + slides + "</div>" +
          '<button type="button" class="ph-nav ph-prev" aria-label="' + esc(T.places.galPrev) + '">‹</button>' +
          '<button type="button" class="ph-nav ph-next" aria-label="' + esc(T.places.galNext) + '">›</button>' +
          '<span class="ph-count" aria-live="polite">1/' + gn + "</span>" +
        "</div>" +
        '<div class="ph-dots" role="group" aria-label="' + esc(T.places.galOf(1, gn)) + '">' + dots + "</div>" +
        '<figcaption class="ph-cap">' + src + "</figcaption>" +
      "</figure>";
    }
    media = '<img src="' + esc(p.img) + '" alt="' + esc(alt) + '" loading="lazy" decoding="async">';
    return '<figure class="ph">' + media + '<figcaption>' + src + "</figcaption></figure>";
  }
  /* 갤러리(2~5장) 조작 — 화살표·점·키보드로 사진을 넘기고, 스와이프(scroll)에 맞춰 장수·점·캡션을 맞춘다.
     화살표는 scrollLeft 를 바로 옮긴다(스크롤 스냅이 칸에 맞춰 준다). */
  function initGallery(p) {
    var fig = $("#placeDlgBody .ph-gal");
    if (!fig || !p || !p.imgs || p.imgs.length < 2) return;
    var imgs = p.imgs, n = imgs.length;
    var track = fig.querySelector(".ph-track");
    var dots = fig.querySelectorAll(".ph-dot");
    var prev = fig.querySelector(".ph-prev");
    var next = fig.querySelector(".ph-next");
    var count = fig.querySelector(".ph-count");
    var cap = fig.querySelector(".ph-cap");
    if (!track) return;
    var idx = 0;
    function paint(i, scroll) {
      i = Math.max(0, Math.min(n - 1, i));
      idx = i;
      if (count) count.textContent = (i + 1) + "/" + n;
      for (var k = 0; k < dots.length; k++) {
        var on = k === i;
        dots[k].classList.toggle("on", on);
        dots[k].setAttribute("aria-current", on ? "true" : "false");
      }
      if (cap && imgs[i]) {
        var label = T.places.photo + (imgs[i].cred ? " · " + imgs[i].cred : "");
        cap.innerHTML = imgs[i].page
          ? '<a href="' + esc(imgs[i].page) + '" target="_blank" rel="noopener nofollow">' + esc(label) + "</a>"
          : esc(label);
      }
      if (prev) prev.disabled = i === 0;
      if (next) next.disabled = i === n - 1;
      if (scroll) track.scrollLeft = i * (track.clientWidth || 1);
    }
    function cur() {
      var w = track.clientWidth || 1;
      return Math.max(0, Math.min(n - 1, Math.round(track.scrollLeft / w)));
    }
    var raf = 0;
    track.addEventListener("scroll", function () {
      if (raf) return;
      raf = requestAnimationFrame(function () { raf = 0; var i = cur(); if (i !== idx) paint(i, false); });
    }, { passive: true });
    if (prev) prev.addEventListener("click", function () { paint(idx - 1, true); });
    if (next) next.addEventListener("click", function () { paint(idx + 1, true); });
    for (var d = 0; d < dots.length; d++) {
      (function (b) {
        b.addEventListener("click", function () { paint(Number(b.getAttribute("data-i")) || 0, true); });
      })(dots[d]);
    }
    track.addEventListener("keydown", function (e) {
      if (e.key === "ArrowRight") { e.preventDefault(); paint(idx + 1, true); }
      else if (e.key === "ArrowLeft") { e.preventDefault(); paint(idx - 1, true); }
    });
    /* 창 너비가 바뀌어도 보고 있던 사진을 유지한다 */
    if (window.__phGalResize) window.removeEventListener("resize", window.__phGalResize);
    window.__phGalResize = function () { if (document.body.contains(track)) paint(idx, true); };
    window.addEventListener("resize", window.__phGalResize);
    track.scrollLeft = 0;
    paint(0, true);
  }
  function hideBrokenPhoto() {
    var figs = $$("#placeDlgBody .ph");
    for (var f = 0; f < figs.length; f++) {
      (function (fig) {
        var ims = fig.querySelectorAll("img");
        if (!ims.length) return;                      /* 접촉판 배경은 브라우저가 알아서 비운다 */
        var hide = function () { fig.style.display = "none"; };
        for (var k = 0; k < ims.length; k++) {
          (function (im) {
            im.addEventListener("error", hide);
            if (im.complete && im.naturalWidth === 0) hide();
          })(ims[k]);
        }
      })(figs[f]);
    }
  }
  function openFeedback() {
    var d = $("#fbDlg");
    if (!d) return;
    if (typeof d.showModal === "function") { if (!d.open) d.showModal(); } else d.setAttribute("open", "");
    resetDlgScrollNow(d);
  }

  /* ---------------------------------------------------------------- city-to-city travel */
  function linkBetween(a, b) {
    return (D.links || []).filter(function (l) {
      return (l.a === a && l.b === b) || (l.a === b && l.b === a);
    })[0] || null;
  }
  function linkPairs() {
    var out = [];
    var cs = D.cities.filter(function (c) { return state.cities.indexOf(c.key) >= 0; });
    for (var i = 0; i < cs.length; i++) {
      for (var j = i + 1; j < cs.length; j++) {
        var l = linkBetween(cs[i].key, cs[j].key);
        if (l) out.push({ l: l, a: cs[i], b: cs[j] });
      }
    }
    return out;
  }
  function tripUrl(url) {
    var aff = (D.affiliate && D.affiliate.trip) || {};
    if (!url) return "";
    var q = [];
    if (aff.allianceid) q.push("allianceid=" + encodeURIComponent(aff.allianceid));
    if (aff.sid) q.push("sid=" + encodeURIComponent(aff.sid));
    return url + (q.length ? (url.indexOf("?") >= 0 ? "&" : "?") + q.join("&") : "");
  }
  function railDoor(l) { return (l.rail.h[0] + l.rail.h[1]) / 2 + 0.5; }
  function airDoor(l) { return l.air ? (l.air.h[0] + l.air.h[1]) / 2 + 2.5 : 99; }
  function bestMode(l) {
    if (!l.air) return "rail";
    return railDoor(l) <= airDoor(l) ? "rail" : "air";
  }
  function hm(h) { return nf(h, 1) + (LANG === "en" ? " h" : "시간"); }
  function modeRow(kind, d, best, url) {
    var badge = best === kind ? '<span class="badge g1">' + T.money.best + " </span>" : "";
    var btn = bookBtnJourney(url, kind === "rail" ? "train" : "flight", d.dep + " → " + d.arr, "btn sm");
    return '<div class="row"><span class="n"><b>' + T.money[kind] + "</b> " + esc(d.dep) + " → " + esc(d.arr) +
      "<small>" + hm(d.h[0]) + "~" + hm(d.h[1]) + " · " + money(d.fare[0]) + "~" + money(d.fare[1]) +
      " · " + esc(d.n) + "</small></span><span class=\"v\">" + badge + btn + "</span></div>";
  }
  function linkCard(pair) {
    var l = pair.l, best = bestMode(l);
    var html = '<div class="card mt"><h3>' + esc(pair.a.name) + " ↔ " + esc(pair.b.name) + "</h3>";
    html += modeRow("rail", l.rail, best, l.url.rail);
    if (l.air) html += modeRow("air", l.air, best, l.url.air);
    else html += '<div class="row"><span class="n">' + T.money.air + "<small>" + T.money.noAir + "</small></span><span class=\"v\"></span></div>";
    return html + "</div>";
  }
  function originCard() {
    if (V2) return "";      /* the traveller card carries the flight now */
    var o = D.origin || {};
    var rows = Object.keys(o.entry || {}).filter(function (k) { return state.cities.indexOf(k) >= 0; }).map(function (k) {
      var e = o.entry[k];
      return '<div class="row"><span class="n"><b>' + T.money.intoCity + "</b> " + esc(o.label || "") + " → " + esc(e.arr) +
        "<small>" + esc(e.n) + "</small></span><span class=\"v\">" + bookBtnJourney(e.url, "flight", e.arr, "btn sm") + "</span></div>";
    }).join("");
    return '<section class="card mt"><h3>' + T.money.originTitle + '<span class="h3-sub">' + (o.key || "ko").toUpperCase() + '</span></h3>' +
      '<p class="sub">' + T.money.originNote + "</p>" + rows + "</section>";
  }
  function renderLinks() {
    var pairs = linkPairs();
    ["#planLinks", "#mapLinks"].forEach(function (sel) {
      var host = $(sel);
      if (!host) return;
      if (!pairs.length) { host.innerHTML = sel === "#planLinks" ? originCard() : ""; return; }
      host.innerHTML = (sel === "#planLinks" ? originCard() : "") +
        '<section class="card mt"><h3>' + T.linkTitle + '<span class="h3-sub">TRIP.COM' +
          (affTrip().allianceid ? ' · ' + esc(T.aff.label) : "") + '</span></h3>' +
        '<p class="sub">' + T.linkHint + "</p>" + (affTrip().allianceid ? affNote() : "") +
        pairs.map(linkCard).join("") + "</section>";
    });
    paintBudget();
  }

  /* ---------------------------------------------------------------- tab 3 */
  /* the pre-flight manual: drawn only when assets/hub/manual.js is loaded
     (draft pages only), so the live hubs keep the checklist tab as it was */
  function manualCard() {
    var ALL = window.HUB_MANUAL, M = ALL && ALL[LANG] && ALL[LANG][D.meta.key];
    if (!M || !M.sections || !M.sections.length) return "";
    var openLabel = LANG === "en" ? "Open" : "열기";
    return '<section class="card manual" id="manualCard"><h3>' + esc(M.title) +
      '<span class="h3-sub">BEFORE YOU FLY</span></h3>' +
      (M.sub ? '<p class="sub">' + esc(M.sub) + "</p>" : "") +
      M.sections.map(function (s, si) {
        return '<details class="msec"' + (si === 0 ? " open" : "") + '><summary><span class="mn">' +
          esc(s.no || (si + 1)) + "</span>" + esc(s.t) + '<span class="mc">' + s.items.length +
          (LANG === "en" ? " items" : "항목") + "</span></summary>" +
          '<div class="mitems">' + s.items.map(function (it) {
            var rel = "noopener" + (it.ad ? " sponsored" : "");
            var links = (it.links || []).map(function (k) {
              return '<a class="btn sm" href="' + esc(k.u) + '" target="_blank" rel="' + rel + '">' + esc(k.l || openLabel) + "</a>";
            }).join("");
            /* 입국·면세 매뉴얼 (v2.14.1) — 온라인 입국카드·Visit Japan Web 항목에 매뉴얼 버튼을 링크와 같은 줄에 둔다 */
            var man = it.manual ? entryManualOf(it.manual) : null;
            var manBtn = man ? '<button type="button" class="btn sm man-btn" data-entry-manual="' + esc(it.manual) +
              '" aria-haspopup="dialog">' + esc(man.btn || "") + "</button>" : "";
            return '<div class="mitem"><div class="mim"><b>' + esc(it.t) + "</b>" +
              (it.d ? "<p>" + esc(it.d) + "</p>" : "") +
              (it.u ? '<span class="mi-url">' + esc(it.u) + "</span>" : "") +
              "</div>" + ((manBtn || links) ? '<div class="mil">' + manBtn + links + "</div>" : "") + "</div>";
          }).join("") + "</div></details>";
      }).join("") +
      (M.note ? '<p class="tiny" style="margin:9px 0 0">' + esc(M.note) + "</p>" : "") +
      "</section>";
  }
  /* 전자책 2종 — 02 체크리스트 맨 위 한 줄. 자사 상품이지만 외부 판매 페이지(크몽 · 한국어)임을
     한 줄로 밝히고, 링크 주소는 대문의 전자책 카드와 같다. */
  var BOOK_LINKS = [
    { key: "cn", u: "https://kmong.com/gig/967628" },
    { key: "jp", u: "https://kmong.com/gig/967697" }
  ];
  function bookBar() {
    var B = T.books;
    if (!B || (D.meta && D.meta.key === "kr")) return "";
    return '<aside class="bookbar" aria-label="' + esc(B.aria) + '">' +
      '<span class="bookbar-bd">PDF</span>' +
      '<span class="bookbar-tx"><b>' + esc(B.title) + '</b><small>' + esc(B.sub) + '</small></span>' +
      '<span class="bookbar-links">' + BOOK_LINKS.map(function (b) {
        return '<a class="bookbar-a" href="' + b.u + '" target="_blank" rel="noopener noreferrer">' + esc(B[b.key]) + ' ↗</a>';
      }).join("") + '</span></aside>';
  }
  /* 입국 서류 매뉴얼 (v2.14.0, v2.14.1에서 출발 전 준비 매뉴얼의 1번 여권·입국 항목으로 이동) —
     그 항목의 버튼(data-entry-manual)이 연다. 내용은 assets/hub/entry-manual.js (window.HUB_ENTRY_MANUAL),
     언어·나라는 지금 화면의 것. */
  function entryManualOf(key) {
    var ALL = window.HUB_ENTRY_MANUAL;
    var G = ALL && ALL[LANG] && ALL[LANG][key || (D && D.meta && D.meta.key)];
    return (G && G.sections && G.sections.length) ? G : null;
  }
  function entryManualHtml(M) {
    return (M.sub ? '<p class="man-sub">' + esc(M.sub) + "</p>" : "") +
      (M.updated ? '<p class="man-upd">' + esc(M.updated) + "</p>" : "") +
      M.sections.map(function (s, si) {
        return '<section class="man-sec"><h4><span class="mn">' + esc(s.no || (si + 1)) + "</span>" + esc(s.t) + "</h4>" +
          (s.lead ? '<p class="man-lead">' + esc(s.lead) + "</p>" : "") +
          (s.list && s.list.length ? '<ul class="bul">' + s.list.map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("") + "</ul>" : "") +
          (s.rows && s.rows.length ? '<dl class="man-tbl">' + s.rows.map(function (r) {
            return '<div class="man-row"><dt>' + esc(r[0]) + "</dt><dd>" + esc(r[1]) + "</dd></div>";
          }).join("") + "</dl>" : "") +
          (s.note ? '<p class="man-note">' + esc(s.note) + "</p>" : "") +
          "</section>";
      }).join("") +
      (M.links && M.links.length ? '<div class="man-links">' + M.links.map(function (k) {
        return '<a class="btn sm" href="' + esc(k.u) + '" target="_blank" rel="noopener noreferrer">' + esc(k.l) + " ↗</a>";
      }).join("") + "</div>" : "") +
      (M.source ? '<p class="man-src">' + esc(M.source) + "</p>" : "");
  }
  function openEntryManual(key) {
    var M = entryManualOf(key), dlg = $("#entryDlg");
    if (!M || !dlg) return;
    var k = $("#entryDlgK"), h = $("#entryDlgH"), b = $("#entryDlgBody");
    if (k) k.textContent = M.kicker || "";
    if (h) h.textContent = M.title || "";
    if (b) b.innerHTML = entryManualHtml(M);
    if (typeof dlg.showModal === "function") { if (!dlg.open) dlg.showModal(); } else dlg.setAttribute("open", "");
    resetDlgScrollNow(dlg);
  }
  function checkPanel() {
    return bookBar() + manualCard() + '<section class="card"><div class="ckprog"><span class="badge" style="font-size:11px">' + T.check.progress + '</span>' +
      '<span class="bar"><i id="ckBar"></i></span><b class="mono" id="ckPct">0%</b></div>' +
      '<p class="tiny" id="ckNext" style="margin:0 0 8px"></p>' +
      '<div class="chips"><button class="btn sm" id="ckReset" type="button">' + T.check.reset + "</button>" +
        '<span class="badge" id="ckScope"></span></div></section>' +
      '<div id="ckList"></div>';
  }
  /* 02 체크리스트 2층 구조 (v2.15.0)
     — 1층 «국가 공통»(D.checklist, 늘 표시) / 2층 «선택 지역 맞춤»(D.checklistRegions,
     상단 지역 선택에 따라 표시). 행정구역 노드(또는 장소) 아래 장소들의 city/area 키로 정확히 맞춘다. */
  function ckPlaceKeys(cc, nodeKey) {
    var src = cc === D.meta.key ? D : kCountry(cc);
    var out = { cities: [], areas: [] };
    if (!src || !src.places) return out;
    var isPlace = nodeKey.indexOf("p:") === 0;
    var pid = isPlace ? nodeKey.slice(cc.length + 3) : "";
    src.places.forEach(function (p) {
      var hit;
      if (isPlace) hit = p.id === pid;
      else {
        var a = p.admin;
        if (!a) return;
        var path = cc + "/" + a.regionKey + "/" + a.cityKey + "/" + a.districtKey;
        hit = path === nodeKey || path.indexOf(nodeKey + "/") === 0;
      }
      if (!hit) return;
      if (p.city && out.cities.indexOf(p.city) < 0) out.cities.push(p.city);
      if (p.area && out.areas.indexOf(p.area) < 0) out.areas.push(p.area);
    });
    return out;
  }
  function ckRegionHit(r, ks) {
    var m = r.match || {};
    return (m.city || []).some(function (c) { return ks.cities.indexOf(c) >= 0; }) ||
           (m.area || []).some(function (a) { return ks.areas.indexOf(a) >= 0; });
  }
  function selectedCkRegions() {
    var regs = D.checklistRegions || [];
    if (!regs.length) return [];
    var out = [], seen = {};
    var sel = state.region || [];
    if (sel.length) {
      sel.forEach(function (nodeKey) {
        var cc = regionCc(nodeKey);
        if (cc !== D.meta.key) return;
        var ks = ckPlaceKeys(cc, nodeKey);
        regs.forEach(function (r) {
          if (seen[r.key] || !ckRegionHit(r, ks)) return;
          seen[r.key] = 1; out.push(r);
        });
      });
      return out;
    }
    /* 행정구역 선택이 없을 때 — 사용자가 상단 «지역» 칩으로 고른 도시가 저장돼 있으면 그 도시 기준.
       아무것도 고르지 않았으면(첫 방문) 빈 목록 → 공통 항목과 선택 안내만 보여 준다. */
    if (!lsGet("cities", "")) return [];
    (state.cities || []).forEach(function (c) {
      var ks = { cities: [c], areas: [] };
      regs.forEach(function (r) {
        if (seen[r.key] || !ckRegionHit(r, ks)) return;
        seen[r.key] = 1; out.push(r);
      });
    });
    return out;
  }
  function visibleCkGroups() {
    var out = (D.checklist || []).slice();
    selectedCkRegions().forEach(function (r) {
      (r.groups || []).forEach(function (g) { out.push(g); });
    });
    return out;
  }
  function ckGroupHtml(g, reg) {
    var done = g.items.filter(function (it) { return state.ck[it.id]; }).length;
    return '<section class="ckgrp' + (reg ? " ck-region" : "") + '"' + (reg ? ' data-ck-region="' + esc(reg.key) + '"' : "") +
      '><h4>' + (reg ? '<span class="ckr-h"><span class="ckr-badge">' + esc(T.check.regional) + "</span>" + esc(g.group) + "</span>" : esc(g.group)) +
      "<small>" + done + " / " + g.items.length + "</small></h4>" +
      g.items.map(function (it) {
        /* 입국 매뉴얼 버튼은 v2.14.1에서 출발 전 준비 매뉴얼 1. 여권·입국 항목으로 옮겼다(여기 중복 버튼 없음) */
        var links = (it.links || []).map(function (k) {
          return '<a class="ck-link" href="' + esc(k.u) + '" target="_blank" rel="noopener sponsored">' + esc(k.l || "↗") + " ↗</a>";
        }).join("");
        return '<div class="ckitem"><label class="ck' + (state.ck[it.id] ? " done" : "") + '"><input type="checkbox" data-ck="' + esc(it.id) + '"' +
          (state.ck[it.id] ? " checked" : "") + "><span><b>" + esc(it.label) + "</b>" +
          (it.note ? "<small>" + esc(it.note) + "</small>" : "") + "</span></label>" +
          (links ? '<div class="ck-links">' + links + "</div>" : "") + "</div>";
      }).join("") + "</section>";
  }
  function renderCheck() {
    var host = $("#ckList");
    if (!host) return;
    var regs = selectedCkRegions();
    var parts = [esimCard()];
    if (!regs.length && (D.checklistRegions || []).length) {
      parts.push('<p class="ck-region-hint" id="ckRegionHint" role="note">' +
        '<span class="ckr-ic" aria-hidden="true">📍</span>' + esc(T.check.regionHint) + "</p>");
    }
    (D.checklist || []).forEach(function (g) { parts.push(ckGroupHtml(g)); });
    regs.forEach(function (r) {
      (r.groups || []).forEach(function (g) { parts.push(ckGroupHtml(g, r)); });
    });
    host.innerHTML = parts.join("");
    paintCheckProgress();
  }

  function paintCheckProgress() {
    var vis = visibleCkGroups();
    var total = vis.reduce(function (a, g) { return a + g.items.length; }, 0);
    var done = 0, next = "";
    vis.forEach(function (g) {
      g.items.forEach(function (it) { if (state.ck[it.id]) done++; else if (!next) next = it.label; });
    });
    var pct = total ? Math.round(done / total * 100) : 0;
    if ($("#ckBar")) $("#ckBar").style.width = pct + "%";
    if ($("#ckPct")) $("#ckPct").textContent = pct + "%";
    var scope = $("#ckScope");
    if (scope) {
      var regs = selectedCkRegions();
      scope.textContent = regs.length
        ? (LANG === "en" ? "Common + " : "국가 공통 + ") + regs.map(function (r) { return r.name; }).join("·")
        : (LANG === "en" ? "Country-wide" : "국가 공통");
    }
    if ($("#ckNext")) $("#ckNext").innerHTML = next ? T.check.next + " · <b>" + esc(next) + "</b>" : "<b>" + T.check.allDone + "</b>";
    $$(".ckgrp").forEach(function (grp, gi) {
      var g = vis[gi]; if (!g) return;
      var d = g.items.filter(function (it) { return state.ck[it.id]; }).length;
      var sm = grp.querySelector("h4 small"); if (sm) sm.textContent = d + " / " + g.items.length;
    });
  }

  /* ---------------------------------------------------------------- tab 4 */
  function plannerPanel() {
    var modeRow = '<div class="chips" style="justify-content:space-between">' +
        '<span class="seg" role="group">' +
          '<button type="button" data-mode="traveler" aria-pressed="' + (state.mode === "traveler") + '">' + T.planner.modeTraveler + "</button>" +
          '<button type="button" data-mode="resident" aria-pressed="' + (state.mode === "resident") + '">' + T.planner.modeResident + "</button>" +
        "</span>" +
        '<span class="chips"><label class="tiny" style="display:flex;gap:5px;align-items:center">' + T.planner.days +
          '<span class="step"><button type="button" id="dayMinus">−</button><output id="dayCount"></output><button type="button" id="dayPlus">+</button></span></label></span>' +
      "</div>" +
      '<div class="chips" id="dowRow" style="margin-top:8px">' +
        '<label class="tiny" style="display:flex;gap:5px;align-items:center">' + T.planner.startDay +
        '<select id="daySelect" style="width:auto;min-width:110px"></select></label>' +
      "</div>";
    if (!V2) {
      return startCard() + '<div class="card mt">' + modeRow +
        '<h3 style="margin-top:12px">' + T.planner.presets + "</h3>" +
        '<div class="courseList" id="courseList"></div>' +
        '<p class="tiny" style="margin:8px 0 0">' + T.planner.addHint + "</p></div>" +
        '<div id="planLinks"></div>' +
        '<div id="planOut"></div>';
    }
    return '<div class="card mt" id="planHead">' + modeRow + "</div>" +
      '<div id="startHost"></div>' +
      '<div class="card mt"><h3>' + T.planner.presets + "</h3>" +
      '<div class="courseList" id="courseList"></div>' +
      '<p class="tiny" style="margin:8px 0 0">' + T.planner.addHint + "</p></div>" +
      '<div class="card mt" id="planEdit"><h3>' + esc(T.planner.editTitle) + '</h3>' +
        '<div class="chips" role="group" aria-label="' + esc(T.planner.transLabel) + '">' +
          transChips() + "</div>" +
        '<p class="tiny" style="margin:6px 0 0">' + esc(T.planner.transHint) + "</p>" +
        '<div class="chips" style="margin-top:9px"><button class="btn sm" id="planRec" type="button">' + esc(T.planner.rec) + "</button></div>" +
        '<p class="tiny" style="margin:6px 0 0">' + esc(T.planner.editHint) + "</p>" +
        '<p class="tiny" id="planMsg" role="status" aria-live="polite" style="margin:6px 0 0"></p>' +
      "</div>" +
      '<div id="planLinks"></div>' +
      '<div id="planOut"></div>';
  }
  function startAirports() {
    return (D.origin && D.origin.airports) || ["ICN"];
  }
  function startCard() {
    var ap = startAirports();
    return '<section class="card" id="startCard"><h3>' + T.money.startTitle + '<span class="h3-sub">' + esc((D.origin && D.origin.key || "ko").toUpperCase()) + "</h3>" +
      '<label class="field" style="margin-top:6px"><span>' + T.money.startAirport + '</span><select id="depAirport">' +
      ap.map(function (a) {
        return '<option value="' + a + '"' + (state.depAirport === a ? " selected" : "") + ">" + a + (a === "ICN" ? " 인천" : a === "GMP" ? " 김포" : "") + "</option>";
      }).join("") + "</select></label>" +
      '<div class="chips" style="margin-top:8px">' +
        '<span class="chip" style="display:inline-flex;gap:6px;align-items:center"><input type="checkbox" id="depStart"' + (state.depStart ? " checked" : "") + '><label for="depStart">' + T.money.startInclude + "</label></span>" +
        '<span class="chip" style="display:inline-flex;gap:6px;align-items:center"><input type="checkbox" id="retHome"' + (state.retHome ? " checked" : "") + '><label for="retHome">' + T.money.returnInclude + "</label></span>" +
      "</div>" +
      '<p class="tiny" style="margin:8px 0 0">' + esc(D.origin ? D.origin.label : "") + "</p></section>";
  }

  /* ------------------------------------------------ traveller / resident setup (draft) */
  function homeList() {
    var names = (D.origin && D.origin.airportNames) || {};
    return ((D.origin && D.origin.airports) || ["ICN"]).map(function (c) {
      return { code: c, name: names[c] || c };
    });
  }
  function homeLabel(code) {
    var names = (D.origin && D.origin.airportNames) || {};
    return names[code] ? names[code] + " " + code : code;
  }
  function destInfo(k) { return (D.origin && D.origin.dest && D.origin.dest[k]) || null; }
  function airportList() {
    var out = [];
    state.cities.forEach(function (k) {
      var di = destInfo(k);
      var c = D.cities.filter(function (x) { return x.key === k; })[0];
      if (!di) return;
      (di.airports || []).forEach(function (a) {
        out.push({ city: k, cityName: c ? c.name : k, code: a.code, label: a.label,
                   local: a.local || "", key: k + ":" + a.code,
                   lat: a.lat == null ? null : Number(a.lat), lon: a.lon == null ? null : Number(a.lon) });
      });
    });
    if (out.length || !D.origin || !D.origin.entry) return out;
    /* payload built before the per-airport data: fall back to one airport per city */
    state.cities.forEach(function (k) {
      var e = D.origin.entry[k];
      if (!e) return;
      var code = String(e.arr || "").split(" ")[0];
      var c = D.cities.filter(function (x) { return x.key === k; })[0];
      out.push({ city: k, cityName: c ? c.name : k, code: code,
                 label: String(e.arr || "").slice(code.length).trim(), local: "", key: k + ":" + code });
    });
    return out;
  }
  function airportOf(key, last) {
    var list = airportList();
    if (!list.length) return null;
    for (var i = 0; i < list.length; i++) if (list[i].key === key) return list[i];
    return last ? list[list.length - 1] : list[0];
  }
  function routeOf(homeCode, ap) {
    if (!ap) return null;
    var di = destInfo(ap.city);
    if (!di || !di.routes) return null;
    var byHome = di.routes[homeCode] || {};
    return byHome[ap.code] || null;
  }
  function flightSearch(homeCode, ap, back) {
    if (!ap) return "";
    var di = destInfo(ap.city), slug = (di && di.slug) || ap.city;
    var a = String(homeCode).toLowerCase(), b = String(ap.code).toLowerCase();
    return back ? "https://www.trip.com/flights/" + slug + "-to-seoul/tickets-" + b + "-" + a + "/"
                : "https://www.trip.com/flights/seoul-to-" + slug + "/tickets-" + a + "-" + b + "/";
  }
  /* ------------------------------------------------------- flight times
     동만 님 요청 (2026-12-16): "일정 추천 시 항공기 출발시간을 입력하고 그 시간에 맞게
     추천일정을 만들어줘" — 입력한 출발시간 하나로 현지 도착·일정 시작 시각과 마지막 날
     공항 마감 시간을 구해 추천 코스의 장소 수와 타임라인을 실제 시각에 맞춘다. */
  var FT_ARRIVE_BUF = 75;      /* 입국심사·수하물·시내 이동 여유 (분) */
  var FT_AIRPORT_LEAD = 150;   /* 국제선은 출발 2시간 30분 전 공항 도착 */
  var FT_AIRPORT_HOP = 45;     /* 공항 ↔ 시내 이동 (분) */
  var FT_DAY_END = 20 * 60 + 30;   /* 저녁 20:30 이후에는 일정을 넣지 않는다 */
  function parseClock(s) {
    var m = /^(\d{1,2}):(\d{2})$/.exec(String(s || "").trim());
    if (!m) return null;
    var h = parseInt(m[1], 10), mi = parseInt(m[2], 10);
    return (h > 23 || mi > 59) ? null : h * 60 + mi;
  }
  /* 값은 늘 "HH:MM" 아니면 ""로 — <input type="time">이 주는 형식을 그대로 저장한다 */
  function clockText(s) { var t = parseClock(s); return t == null ? "" : hhmm(t); }
  /* 가는 편: 출발시각 + 비행시간 + 시차(중국 -1시간) + 입국·이동 여유 75분 */
  function outFlight() {
    if (!V2 || state.mode !== "traveler") return null;
    var dep = parseClock(state.depFlightTime);
    if (dep == null) return null;
    var out = airportOf(state.arrAp, false);
    var r = out ? routeOf(state.depHome, out) : null;
    var flight = Math.round((r && r.h ? r.h : 2) * 60);   /* 노선 정보가 없으면 2시간으로 본다 */
    var tz = (D.meta && D.meta.key === "cn") ? -60 : 0;   /* 중국은 한국보다 1시간 느리다 */
    var arrive = dep + flight + tz;
    return { dep: dep, flight: flight, tz: tz, arrive: arrive, start: arrive + FT_ARRIVE_BUF, ap: out };
  }
  /* 오는 편: 출발 2시간 30분 전 공항 도착, 이동 45분을 더 빼면 공항 이동 마지노선 */
  function retFlight() {
    var dep = parseClock(state.retFlightTime);
    if (dep == null) return null;
    return { dep: dep, arriveBy: dep - FT_AIRPORT_LEAD, leaveBy: dep - FT_AIRPORT_LEAD - FT_AIRPORT_HOP };
  }
  /* 남은 시간만큼만 장소를 넣는다 — 하루에 너무 많이 넣으면 여행이 아니라 이동만 남는다 */
  function stopsInDay(min) { return min <= 60 ? 0 : min <= 150 ? 1 : min <= 260 ? 2 : min <= 380 ? 3 : 4; }
  function stopsOnLastDay(min) { return min <= 45 ? 0 : min <= 150 ? 1 : min <= 270 ? 2 : min <= 390 ? 3 : 4; }
  function parseDay(s) {
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(s || ""));
    if (!m) return null;
    var d = new Date(+m[1], +m[2] - 1, +m[3]);
    return isNaN(d.getTime()) ? null : d;
  }
  function isoDay(d) {
    var p2 = function (n) { return (n < 10 ? "0" : "") + n; };
    return d.getFullYear() + "-" + p2(d.getMonth() + 1) + "-" + p2(d.getDate());
  }
  function tripPeriod() {
    var a = parseDay(state.depDate), b = parseDay(state.retDate);
    if (!a || !b || b.getTime() < a.getTime()) return null;
    var nights = Math.round((b.getTime() - a.getTime()) / 86400000);
    return { dep: a, ret: b, nights: nights, days: nights + 1 };
  }
  /* a resident plans by length only, so the calendar stays a traveller's tool */
  function activePeriod() { return (!V2 || state.mode === "traveler") ? tripPeriod() : null; }
  function periodText(p) {
    if (!p) return "";
    if (p.days === 1) return LANG === "en" ? "Day trip" : "당일치기";
    if (LANG === "en") return p.nights + (p.nights === 1 ? " night" : " nights") + " · " + p.days + " days";
    return p.nights + "박 " + p.days + "일";
  }
  function dayLabel(i) {
    var p = activePeriod();
    if (!p) return "";
    var d = new Date(p.dep.getFullYear(), p.dep.getMonth(), p.dep.getDate() + i);
    var wd = DOW[d.getDay()];
    return (d.getMonth() + 1) + "/" + d.getDate() + (LANG === "en" ? " (" + wd.slice(0, 3) + ")" : " (" + wd + ")");
  }
  function resizeDays(n, force) {
    /* the + button stops at MAX_DAYS; a calendar can still be longer, and then the
       day count has to follow it — the two may never disagree */
    var cap = force ? 400 : (V2 ? MAX_DAYS : 8);
    n = Math.max(1, Math.min(cap, n || 1));
    while (state.planDays.length < n) state.planDays.push([]);
    if (state.planDays.length > n) {
      var dropped = state.planDays.slice(n - 1);
      state.planDays = state.planDays.slice(0, n);
      /* nothing is thrown away: places from days that no longer exist move to the last day */
      dropped.forEach(function (day) {
        day.forEach(function (id) { if (state.planDays[n - 1].indexOf(id) < 0) state.planDays[n - 1].push(id); });
      });
    }
    savePlan();
    /* a day that no longer exists keeps no stay either */
    if (state.stays) {
      Object.keys(state.stays).forEach(function (k) {
        if (parseInt(k, 10) >= state.planDays.length) delete state.stays[k];
      });
      saveStays();
    }
  }
  /* the calendar and the day count are one value: retDate is always depDate + days - 1.
     Every entry point (days −/+, either date, a suggested course) goes through these. */
  function saveDates() { lsSet("v2.depDate", state.depDate); lsSet("v2.retDate", state.retDate); }
  function markDatesManual() { state.datesManual = true; lsSet("v2.datesManual", "1"); }
  function setDays(n) {
    n = Math.max(1, Math.min(MAX_DAYS, n || 1));
    if (!state.depDate) state.depDate = isoDay(new Date());
    var a = parseDay(state.depDate) || new Date();
    state.retDate = isoDay(new Date(a.getFullYear(), a.getMonth(), a.getDate() + n - 1));
    saveDates();
    resizeDays(n);
  }
  function setDeparture(v) {
    var a = parseDay(v);
    if (!a) return;
    var old = parseDay(state.depDate), b = parseDay(state.retDate);
    var span = (old && b && b.getTime() >= old.getTime()) ? Math.round((b.getTime() - old.getTime()) / 86400000)
                                                          : Math.max(0, state.planDays.length - 1);
    state.depDate = v;
    state.retDate = isoDay(new Date(a.getFullYear(), a.getMonth(), a.getDate() + span));
    saveDates();
    markDatesManual();
    var per = tripPeriod();
    if (per) resizeDays(per.days, true);
  }
  function setReturn(v) {
    var b = parseDay(v);
    if (!b) return;
    if (!state.depDate) state.depDate = isoDay(b);
    var a = parseDay(state.depDate);
    if (a && b.getTime() < a.getTime()) { state.depDate = v; }   /* same day is a day trip, not an error */
    state.retDate = v;
    saveDates();
    markDatesManual();
    var per = tripPeriod();
    if (per) resizeDays(per.days, true);
  }
  /* keep depDate/retDate filled and the day count equal to the calendar span */
  function normalizeTrip() {
    if (!V2 || state.mode !== "traveler") return;
    var a = parseDay(state.depDate);
    if (!a) {
      state.depDate = isoDay(new Date());
      if (!state.retDate && state.planDays.length <= 1) setDays(2);   /* a fresh page starts as 1박 2일 */
      a = parseDay(state.depDate);
    }
    var b = parseDay(state.retDate);
    if (!b || b.getTime() < a.getTime()) {
      state.retDate = isoDay(new Date(a.getFullYear(), a.getMonth(), a.getDate() + Math.max(0, state.planDays.length - 1)));
    }
    saveDates();
    var per = tripPeriod();
    if (per) resizeDays(per.days, true);
  }
  function airportSelect(id, list, cur, multi) {
    var opt = function (a) {
      return '<option value="' + esc(a.key) + '"' + (a.key === cur ? " selected" : "") + ">" +
        esc(a.code + " " + a.label) + "</option>";
    };
    if (!multi) return '<select id="' + id + '">' + list.map(opt).join("") + "</select>";
    var order = [], byCity = {};
    list.forEach(function (a) {
      if (!byCity[a.city]) { byCity[a.city] = []; order.push(a.city); }
      byCity[a.city].push(a);
    });
    return '<select id="' + id + '">' + order.map(function (k) {
      return '<optgroup label="' + esc(byCity[k][0].cityName) + '">' + byCity[k].map(opt).join("") + "</optgroup>";
    }).join("") + "</select>";
  }
  function homeSelect(id, cur) {
    return '<select id="' + id + '">' + homeList().map(function (h) {
      return '<option value="' + esc(h.code) + '"' + (h.code === cur ? " selected" : "") + ">" +
        esc(h.name + " " + h.code) + "</option>";
    }).join("") + "</select>";
  }
  function flightBox(homeCode, ap, back, off) {
    if (off) return '<div class="fltbox off"><span class="tiny">' + esc(T.planner.retOff) + "</span></div>";
    if (!ap) return "";
    var r = routeOf(homeCode, ap);
    /* 항공 시간 — 2026-12-16 요청: 출발시간을 넣으면 이 박스 안에서 현지 도착·공항 마감을 계산한다 */
    var ft = back ? retFlight() : outFlight();
    var timeTxt = ft ? (back ? T.planner.retTimeNote(hhmm(ft.arriveBy))
                             : T.planner.depTimeNote(hhmm(ft.arrive), hhmm(ft.start)))
                     : T.planner.timeHint;
    var timePart = '<div class="ftrow"><label class="field ftfield"><span>' +
        esc(back ? T.planner.retTimeL : T.planner.depTimeL) + '</span><input type="time" id="' +
        (back ? "retFlightTime" : "depFlightTime") + '" value="' +
        esc(back ? state.retFlightTime : state.depFlightTime) + '"></label></div>' +
      '<p class="ftnote" id="' + (back ? "retTimeNote" : "depTimeNote") + '">' + esc(timeTxt) + "</p>";
    /* the return leg reads in the direction it is flown: SHA 홍차오 → 인천 ICN */
    var apTxt = esc(ap.code + " " + ap.label) + (ap.local ? ' <span class="loc">' + esc(ap.local) + "</span>" : "");
    var head = back ? apTxt + " → " + esc(homeCode) : esc(homeCode) + " → " + apTxt;
    var headTxt = back ? ap.code + " " + ap.label + " → " + homeCode : homeCode + " → " + ap.code + " " + ap.label;
    var link = bookBtnJourney(flightSearch(homeCode, ap, back), "flight", headTxt, "btn sm");
    if (!r) {
      return '<div class="fltbox"><div class="fh"><b>' + head + "</b></div>" +
        '<p class="tiny" style="margin:4px 0 6px">' + esc(T.planner.noRoute) + "</p>" + link + timePart + "</div>";
    }
    return '<div class="fltbox"><div class="fh"><b>' + head + "</b>" +
      '<span class="badge ' + (r.direct ? "g1" : "g3") + '">' + (r.direct ? T.planner.direct : T.planner.transfer) + "</span></div>" +
      '<p class="tiny" style="margin:4px 0 1px"><b class="mono">' + esc(HMath(Math.round(r.h * 60))) + "</b></p>" +
      '<p class="tiny" style="margin:0 0 6px">' + esc(r.n) + "</p>" + link + timePart + "</div>";
  }
  function travelerCard() {
    var p = tripPeriod();
    var list = airportList();
    var multi = list.length > 1;
    var out = airportOf(state.arrAp, false);
    var ret = airportOf(state.retAp, true);
    return '<section class="card mt" id="startCard"><h3>🧳 ' + esc(T.planner.trTitle) +
        '<span class="h3-sub">TRAVELLER</span>' +
        (p ? '<span class="badge g1">' + esc(periodText(p)) + "</span>" : "") + "</h3>" +
      '<p class="sub">' + esc(T.planner.trSub) + "</p>" +
      '<div class="twodate">' +
        '<label class="field"><span>' + esc(T.planner.depDate) + '</span><input type="date" id="depDate" value="' + esc(state.depDate) + '"></label>' +
        '<label class="field"><span>' + esc(T.planner.retDate) + '</span><input type="date" id="retDate" value="' + esc(state.retDate) + '"></label>' +
      "</div>" +
      '<p class="tiny" style="margin:6px 0 0">' + esc(p ? T.planner.periodNote(p) : T.planner.dateHint) + "</p>" +
      '<hr class="hr">' +
      '<h4 class="leg-h">🛫 ' + esc(T.planner.outTitle) + '<span class="tiny">' + esc(T.planner.outSub) + "</span></h4>" +
      '<div class="airrow">' +
        '<label class="field"><span>' + esc(T.planner.depHomeL) + "</span>" + homeSelect("depHome", state.depHome) + "</label>" +
        '<span class="arrow" aria-hidden="true">→</span>' +
        '<label class="field"><span>' + esc(T.planner.arrL) + "</span>" + airportSelect("arrAp", list, out ? out.key : "", multi) + "</label>" +
      "</div>" + flightBox(state.depHome, out, false, false) +
      '<hr class="hr">' +
      '<h4 class="leg-h">🛬 ' + esc(T.planner.inTitle) +
        '<label class="ret-on"><input type="checkbox" id="retOn"' + (state.retOn ? " checked" : "") + ">" + esc(T.planner.retOn) + "</label></h4>" +
      '<label class="multi-on"><input type="checkbox" id="multiCity"' + (state.multi ? " checked" : "") + ">" + esc(T.planner.multiOn) + "</label>" +
      (state.multi ?
        '<p class="tiny" style="margin:0 0 7px">' + esc(T.planner.multiHint) + "</p>" +
        '<div class="airrow">' +
          '<label class="field"><span>' + esc(T.planner.retFromL) + "</span>" + airportSelect("retAp", list, ret ? ret.key : "", multi) + "</label>" +
          '<span class="arrow" aria-hidden="true">→</span>' +
          '<label class="field"><span>' + esc(T.planner.retHomeL) + "</span>" + homeSelect("retHomeAp", state.retHomeAp) + "</label>" +
        "</div>" :
        '<div class="rtline"><span class="badge g1">' + esc(T.planner.rtBadge) + "</span>" +
          '<b>' + esc(ret ? ret.code + " " + ret.label : "—") + "</b>" +
          '<span aria-hidden="true">→</span><b>' + esc(homeLabel(state.retHomeAp)) + "</b>" +
          '<span class="tiny" style="flex-basis:100%">' + esc(T.planner.rtNote) + "</span></div>") +
      flightBox(state.retHomeAp, ret, true, !state.retOn) +
      "</section>";
  }
  function residentCard() {
    var now = state.planDays.length;
    return '<section class="card mt" id="startCard"><h3>🏠 ' + esc(T.planner.resTitle) +
        '<span class="h3-sub">RESIDENT</span><span class="badge">' +
        esc(periodText({ nights: Math.max(0, now - 1), days: now })) + "</span></h3>" +
      '<p class="sub">' + esc(T.planner.resSub) + "</p>" +
      '<div class="chips">' + [1, 2, 3, 4, 5].map(function (n) {
        return '<button type="button" class="chip" data-period="' + n + '" aria-pressed="' + (now === n) + '">' +
          esc(periodText({ nights: n - 1, days: n })) + "</button>";
      }).join("") + "</div>" +
      '<p class="tiny" style="margin:8px 0 0">' + esc(T.planner.resHint) + "</p></section>";
  }
  function entryOf(cityKey) {
    return (D.origin && D.origin.entry && D.origin.entry[cityKey]) || null;
  }
  function presetList() {
    return (D.presets || []).filter(function (p) {
      return p.mode === state.mode && (!p.city || state.cities.indexOf(p.city) >= 0);
    });
  }
  /* 추천 코스 — 지금 고른 출발일·귀국일(일수)과 등록한 숙소에 맞춘 한 별.
     동만 님 요청 (2026-12-15): "추천 코스에 여행기간 추가해줘 — 출발일 귀국일 선택하면
     해당 일자에 맞는 추천코스를 만들어줘. 숙소가 등록이 되면 숙소를 기준으로 해서" */
  function fitCourse() {
    var days = state.planDays.length;
    var pool = (state.places || []).filter(function (p) { return p.cat !== "stay" && hasCoords(p); });
    if (!days || !pool.length) return null;
    var rank = function (p) { var g = parseInt(p.grade, 10); return g >= 1 && g <= 3 ? g : 4; };
    var left = pool.slice().sort(function (a, b) { return rank(a) - rank(b); });
    var traveller = !V2 || state.mode === "traveler";
    var apIn = traveller ? airportNode(airportOf(state.arrAp, false)) : null;
    var apOut = (traveller && state.retOn) ? airportNode(airportOf(state.retAp, true)) : null;
    var per = activePeriod(), dow0 = per ? per.dep.getDay() : (state.dow || 0);
    /* a resident has no calendar, so the day count itself is the period named on the card */
    var period = per || { nights: Math.max(0, days - 1), days: days };
    var baseWant = days <= 4 ? 4 : 3;      /* 하루에 너무 많이 넣으면 여행이 아니라 이동만 남는다 */
    /* 항공 시간이 들어오면 그날 실제로 쓸 수 있는 시간만큼만 장소를 고른다 (2026-12-16 요청) */
    var oFt = traveller ? outFlight() : null;
    var rFt = (traveller && state.retOn) ? retFlight() : null;
    var firstStart = oFt ? oFt.start : 9 * 60;
    var firstEnd = (days === 1 && rFt) ? rFt.leaveBy : FT_DAY_END;
    var firstWant = (oFt || (days === 1 && rFt)) ? stopsInDay(firstEnd - firstStart) : baseWant;
    var lastWant = rFt ? stopsOnLastDay(rFt.leaveBy - 9 * 60) : baseWant;
    var wantAt = function (di) {
      if (days === 1 && (oFt || rFt)) return firstWant;
      if (di === 0 && oFt) return firstWant;
      if (di === days - 1 && rFt) return lastWant;
      return baseWant;
    };
    var outDays = [], used = {}, stops = 0, byStay = false, firstStops = 0;
    for (var di = 0; di < days; di++) {
      var isFirst = di === 0, isLast = di === days - 1;
      var tonight = nightStay(di), lastNight = di > 0 ? nightStay(di - 1) : null;
      var from = null, to = null;
      if (!traveller) { from = tonight; to = tonight; }
      else if (isFirst) { from = (tonight && routeChoice("first") === "stay") ? tonight : (apIn || tonight); to = tonight || apOut; }
      else if (isLast) { from = lastNight || tonight; to = routeChoice("last") === "stay" ? lastNight : (apOut || lastNight); }
      else { from = lastNight || tonight; to = tonight; }
      if (from && !hasCoords(from)) from = null;
      if (to && !hasCoords(to)) to = null;
      if ((from && from.stay) || (to && to.stay)) byStay = true;
      /* the day starts where the traveller starts it and walks to the nearest place that is
         open that weekday, then to the nearest of what is left: one tight cluster a day */
      var dow = (dow0 + di) % 7, picked = [], cur = from || to, guard = 0;
      while (picked.length < wantAt(di) && guard++ < 60) {
        var best = null, bd = Infinity;
        for (var i = 0; i < left.length; i++) {
          var p = left[i];
          if (used[p.id] || isClosed(p, dow)) continue;
          var d = cur ? haversine(cur, p) : 0;
          if (d < bd) { bd = d; best = p; }
        }
        if (!best) break;
        used[best.id] = 1; picked.push(best.id); cur = best;
      }
      stops += picked.length;
      if (di === 0) firstStops = picked.length;
      outDays.push(picked);
    }
    if (!stops) return null;
    return { id: "__custom_fit__", days: outDays, stops: stops, byStay: byStay, period: period,
             ft: { dep: oFt ? hhmm(oFt.dep) : "", ret: rFt ? hhmm(rFt.dep) : "",
                   startTxt: oFt ? hhmm(oFt.start) : "", arriveByTxt: rFt ? hhmm(rFt.arriveBy) : "",
                   first: firstStops,
                   last: (outDays.length > 1 && rFt) ? outDays[outDays.length - 1].length : null } };
  }
  function fitCardHtml() {
    var c = fitCourse();
    if (!c) return "";
    return '<button type="button" class="course fit" data-course="' + c.id + '"><b>' +
      esc(T.planner.fitTitle(c.period, c.byStay, c.ft)) + "</b><small>" + esc(T.planner.fitSub(c.byStay, c.period, c.ft)) + "</small>" +
      '<span class="cf">' + c.days.length + " " + T.planner.day + " · " + c.stops + " " + T.planner.stops + "</span></button>";
  }
  /* 출발시간만 바꿨을 때는 입력 칸을 다시 그리지 않고 안내·추천 카드·타임라인만 새로 칠한다
     (입력 중에 커서를 잃지 않도록) */
  function syncFlightTimes() {
    var o = outFlight(), r = retFlight();
    var nd = $("#depTimeNote"), nr = $("#retTimeNote");
    if (nd) nd.textContent = o ? T.planner.depTimeNote(hhmm(o.arrive), hhmm(o.start)) : T.planner.timeHint;
    if (nr) nr.textContent = r ? T.planner.retTimeNote(hhmm(r.arriveBy)) : T.planner.timeHint;
    var host = $("#courseList");
    if (host) host.innerHTML = courseListHtml();
    renderPlan();
  }
  /* the course list — the tailored course first, then the hub's own presets */
  function courseListHtml() {
    var head = fitCardHtml();
    var cards = presetList().map(function (p) {
      var stops = p.days.reduce(function (a, d) { return a + d.items.filter(function (id) { return byId[id]; }).length; }, 0);
      return '<button type="button" class="course" data-course="' + esc(p.id) + '"><b>' + esc(p.title) + "</b><small>" + esc(p.sub) + "</small>" +
        '<span class="cf">' + p.days.length + " " + T.planner.day + " · " + stops + " " + T.planner.stops + "</span></button>";
    }).join("");
    if (!head && !cards) return '<div class="emptyhint">' + T.guides.empty + "</div>";
    return head + cards;
  }
  function renderPlanner() {
    $$("[data-mode]").forEach(function (b) { b.setAttribute("aria-pressed", b.getAttribute("data-mode") === state.mode ? "true" : "false"); });
    if (V2) {
      normalizeTrip();
      var alist = airportList();
      if (alist.length) {
        var known = function (k) { return alist.some(function (a) { return a.key === k; }); };
        if (!known(state.arrAp)) state.arrAp = alist[0].key;
        /* round trip (the default) keeps the return on the outbound airports */
        if (!state.multi) { state.retAp = state.arrAp; state.retHomeAp = state.depHome; }
        else if (!known(state.retAp)) state.retAp = state.arrAp;
      }
      var startHost = $("#startHost");
      if (startHost) startHost.innerHTML = state.mode === "resident" ? residentCard() : travelerCard();
      var dowRow = $("#dowRow");
      if (dowRow) dowRow.style.display = activePeriod() ? "none" : "";
    }
    var host = $("#courseList");
    if (host) host.innerHTML = courseListHtml();
    var sel = $("#daySelect");
    if (sel) {
      var per = activePeriod();
      var dowCur = per ? per.dep.getDay() : state.dow;
      sel.innerHTML = [0, 1, 2, 3, 4, 5, 6].map(function (d) {
        return '<option value="' + d + '"' + (d === dowCur ? " selected" : "") + ">" + DOW[d] + "</option>";
      }).join("");
    }
    var dc = $("#dayCount");
    if (dc) dc.textContent = state.planDays.length + (LANG === "en" ? " d" : "일");
    renderPlan();
    renderLinks();
  }
  function planIds() {
    var out = [];
    state.planDays.forEach(function (d) { d.forEach(function (id) { if (out.indexOf(id) < 0) out.push(id); }); });
    return out;
  }
  /* the map and the leg list follow the course; without one they follow the picks */
  function routeIds() {
    if (!V2) return state.order.slice();
    var ids = planIds();
    return ids.length ? ids : state.order.slice();
  }
  function haversine(a, b) {
    var R = 6371, dLat = (b.lat - a.lat) * Math.PI / 180, dLon = (b.lon - a.lon) * Math.PI / 180;
    var la1 = a.lat * Math.PI / 180, la2 = b.lat * Math.PI / 180;
    var h = Math.sin(dLat / 2) * Math.sin(dLat / 2) + Math.cos(la1) * Math.cos(la2) * Math.sin(dLon / 2) * Math.sin(dLon / 2);
    return 2 * R * Math.asin(Math.sqrt(h));
  }
  function legTime(km, mode) {
    mode = mode || state.trans;
    if (mode === "walk") return Math.max(2, Math.round(km / 4.6 * 60));
    if (mode === "drive") return Math.max(4, Math.round(km / 24 * 60 + 4));
    return km < 1.3 ? Math.max(2, Math.round(km / 4.8 * 60)) : Math.max(6, Math.round(km / 17 * 60 + 8));
  }
  /* how to get from a to b: the hop's own choice if it has one, else what the distance
     suggests — a 465 m hop is walked, a cross-town hop is ridden, and the course-wide
     대중교통/도보/차 chip still speaks for everything it can (동만 님 요청 2026-12-14) */
  function legKey(a, b) { return a.id + "|" + b.id; }
  /* 🚗 그날 차가 있는가 — 없으면(기본) 대중교통, 있으면 가까운 곳만 걷고 나머지는 차로 간다.
     동만 님 요청 (2026-12-15): "차량 있음/없음 선택에 따라 이동수단이 자동으로" */
  function carOn(di) {
    /* 하루씩 고른 값이 기준이고, 날이 없는(예전 저장값) 동선은 첫날 값을 따른다 */
    var k = di == null ? "0" : String(di);
    return String((state.car || {})[k]) === "car";
  }
  /* 차량 유무를 바꾸면 그날 구간에 남아 있던 손수 고른 이동수단도 함께 지운다 —
     예전에 "차"로 고쳐 둔 구간이 남아 "차량 없음"인데 차로 보이는 일이 없게.
     (동만 님 지적 2026-12-15: "차량이 없음인데 이동수단으로 차가 선택이 되고 있고") */
  function clearLegModeForDay(di) {
    if (!state.legMode || typeof state.legMode !== "object") return;
    var valid = ((state.planDays || [])[di] || []).filter(function (id) { return byId[id]; });
    var toks = dayTokens(di, valid).filter(function (tk) { return hasCoords(tk.node); });
    for (var k = 1; k < toks.length; k++) {
      delete state.legMode[legKey(toks[k - 1].node, toks[k].node)];
    }
    lsSet("legMode", JSON.stringify(state.legMode));
  }
  function setCarDay(di, on) {
    if (!state.car || typeof state.car !== "object") state.car = {};
    if (on) state.car[String(di)] = "car";
    else delete state.car[String(di)];
    lsSet("dayCar", JSON.stringify(state.car));
    clearLegModeForDay(di);
    syncPlanViews();
  }
  function setCarAll(on) {
    if (!state.car || typeof state.car !== "object") state.car = {};
    for (var i = 0; i < state.planDays.length; i++) {
      if (on) state.car[String(i)] = "car";
      else delete state.car[String(i)];
    }
    lsSet("dayCar", JSON.stringify(state.car));
    state.legMode = {};                 /* 모든 일차에 적용 — 구간별 손수 고른 값도 함께 비운다 */
    lsSet("legMode", "{}");
    syncPlanViews();
  }
  function recommendedLegMode(a, b, km, di) {
    if (km <= 1.2) return "walk";
    /* 그날 차가 있으면 1.2km 넘는 구간은 차로 — 개별 구간 선택은 그대로 이긴다 */
    if (carOn(di)) return "drive";
    if (state.trans === "walk") return "walk";
    if (state.trans === "drive") return "drive";
    /* 차량 없음(기본)이면 멀어도 대중교통이다. 가고시마 20km 이상을 차로 잡던 옛 규칙은
       2026-12-15에 걷어냈다 — "차량 없음"인데 구간이 차로 뜨던 원인. */
    return "transit";
  }
  function legModeOf(a, b, di) {
    var m = (state.legMode || {})[legKey(a, b)];
    if (m === "walk" || m === "drive" || m === "transit") return m;
    return recommendedLegMode(a, b, haversine(a, b), di);
  }
  function setLegMode(idA, idB, mode, di) {
    var a = nodeOf(idA), b = nodeOf(idB);
    if (!a || !b || !hasCoords(a) || !hasCoords(b)) return;
    if (!state.legMode) state.legMode = {};
    /* only a choice that differs from what the distance recommends is remembered, so a hop
       whose recommendation is 도보 stays 대중교통 once the traveller picks it */
    var rec = recommendedLegMode(a, b, haversine(a, b), di);
    if (mode === rec) delete state.legMode[legKey(a, b)];
    else state.legMode[legKey(a, b)] = mode;
    lsSet("legMode", JSON.stringify(state.legMode));
    syncPlanViews();
  }
  function hhmm(min) {
    var h = Math.floor(min / 60), m = Math.round(min % 60);
    return (h < 10 ? "0" : "") + h + ":" + (m < 10 ? "0" : "") + m;
  }
  /* ------------------------------------------------------------ one leg
     A → B inside a day: how far, how long, and by what. A pair in two different
     cities is a rail/flight hop, so it uses the inter-city numbers instead of
     the in-town walking speed. */
  function hText(hours) {
    var h = Math.floor(hours), m = Math.round((hours - h) * 60);
    if (LANG === "en") return (h ? h + "h " : "") + (m ? m + "m" : "").trim();
    return (h ? h + "시간 " : "") + (m ? m + "분" : "").trim();
  }
  function linkBetween(a, b) {
    return (D.links || []).filter(function (x) {
      return (x.a === a && x.b === b) || (x.a === b && x.b === a);
    })[0] || null;
  }
  function legInfo(a, b, di) {
    if (!hasCoords(a) || !hasCoords(b)) return null;
    var km = haversine(a, b);
    if (a.city !== b.city) {
      var l = linkBetween(a.city, b.city);
      var rail = l && l.rail, air = l && l.air;
      var mins = rail ? Math.round(rail.h[0] * 60)
               : air ? Math.round(air.h[0] * 60)
               : Math.max(90, Math.round(km / 200 * 60 + 60));
      return { km: km, mins: mins, mode: "inter", inter: true,
               from: cityName(a.city), to: cityName(b.city),
               rail: rail ? hText(rail.h[0]) + "~" + hText(rail.h[1]) : "",
               air: air ? hText(air.h[0]) : "" };
    }
    var mode = legModeOf(a, b, di);
    return { km: km, mins: legTime(km, mode), mode: mode };
  }
  function distText(km) {
    if (km < 1) return Math.round(km * 1000) + " " + T.map.m;
    return Number(km).toLocaleString(LOCALE, { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + " " + T.map.km;
  }
  function legIcon(mode) { return mode === "walk" ? "🚶" : mode === "drive" ? "🚕" : mode === "inter" ? "🚄" : "🚇"; }
  /* the small line that sits between two stops in the day list */
  function legRow(l, fromId, toId, di) {
    if (l.inter) {
      var by = [];
      if (l.rail) by.push(T.planner.rail + " " + l.rail);
      if (l.air) by.push(T.planner.air + " " + l.air);
      return '<div class="legrow inter"><span class="li" aria-hidden="true">🚄</span>' +
        '<span class="ln"><b>' + esc(l.from) + " → " + esc(l.to) + "</b> · " + esc(T.planner.interCity) + "</span>" +
        '<b class="lv">' + esc(by.join(" · ")) + "</b></div>";
    }
    return '<div class="legrow"><span class="li" aria-hidden="true">' + legIcon(l.mode) + "</span>" +
      '<span class="ln">' + esc(T.map.trans[l.mode]) + "</span>" +
      '<b class="lv">' + esc(distText(l.km)) + " · " + l.mins + " " + T.map.min + "</b>" +
      (fromId && toId ? legModeSelect(fromId, toId, l.mode, di) : "") + "</div>" +
      (l.mode === "drive" ? driveRowHtml(nodeOf(fromId), nodeOf(toId)) : "") +
      hopDirRow(nodeOf(fromId), nodeOf(toId));     /* 대중교통·도보·택시 길찾기 칩 (v2.17.0) */
  }
  /* a hop can be walked or driven even when the course is by transit */
  function legModeSelect(fromId, toId, mode, di) {
    return '<select class="legsel" data-legfrom="' + esc(fromId) + '" data-legto="' + esc(toId) +
      '"' + (di == null ? "" : ' data-legday="' + di + '"') +
      ' aria-label="' + esc(T.planner.legMode) + '">' +
      ["transit", "walk", "drive"].map(function (k) {
        return '<option value="' + k + '"' + (mode === k ? " selected" : "") + ">" + esc(T.map.trans[k]) + "</option>";
      }).join("") + "</select>";
  }
  function isClosed(p, dow) { return (p.closedDows || []).indexOf(dow) >= 0; }

  /* ------------------------------------------------------------ 차량 노선
     🚕 차로 가는 구간에는 실제 도로 경로를 붙인다. 지도 앱 길찾기 버튼은 늘 있고
     (일본 Google 지도 · 중국 高德/Amap), 인터넷이 되면 OSRM(OpenStreetMap 길찾기)이
     돌려준 주요 도로명·실거리·예상 시간을 한 줄로 보여 주고 06 동선 지도에 도로 모양을
     그대로 그린다. 안 되면 조용히 접고 점선·직선 거리만 남긴다(중국 망·앱 안).
     (동만 님 요청 2026-12-15: "차량 노선도 같이 알려줘") */
  var driveRouteCache = {};      /* legKey → { km, min, roads, geom } */
  var driveRouteBusy = {};
  var DRIVE_MS = 3500;
  function driveMapUrl(a, b) { return dirUrl(a, b, "drive"); }   /* 택시·자동차 모드 = 기존 차량 노선 링크 */
  function driveInfoText(c) {
    var parts = [];
    if (c.roads && c.roads.length) parts.push(c.roads.slice(0, 3).join(" · "));
    parts.push(distText(c.km));
    parts.push(c.min + " " + T.map.min);
    return "🛣️ " + parts.join(" · ");
  }
  /* the small line under a car hop: the map-app route button and, once OSRM answers,
     what roads the drive really takes */
  function driveRowHtml(a, b) {
    if (!a || !b || !hasCoords(a) || !hasCoords(b)) return "";
    var key = legKey(a, b), c = driveRouteCache[key];
    return '<div class="driverow" data-drive="' + esc(key) + '">' +
      '<a class="drivego" href="' + esc(driveMapUrl(a, b)) + '" target="_blank" rel="noopener" aria-label="' +
        esc(T.map.driveAria) + '"><span aria-hidden="true">🗺️</span> ' + esc(T.map.driveRoute) + "</a>" +
      '<span class="drivetxt">' + (c ? esc(driveInfoText(c)) : "") + "</span></div>";
  }
  /* every car hop on screen asks for its road once; the answer lands in the cache and
     repaints the words and the map, never a console error when it does not come */
  function hydrateDriveRoutes() {
    if (OFFLINE) return;        /* 앱 안에서는 바깥 요청이 막힌다 — 길찾기 버튼만 쓴다 */
    $$("[data-drive]").forEach(function (el) {
      var key = el.getAttribute("data-drive");
      if (!key || driveRouteCache[key] || driveRouteBusy[key]) return;
      var parts = key.split("|");
      var a = nodeOf(parts[0]), b = nodeOf(parts[1]);
      if (!a || !b || !hasCoords(a) || !hasCoords(b)) return;
      driveRouteFetch(a, b);
    });
  }
  function driveRouteFetch(a, b, attempt) {
    var key = legKey(a, b);
    if (driveRouteCache[key] || driveRouteBusy[key]) return;
    driveRouteBusy[key] = 1;
    var url = "https://router.project-osrm.org/route/v1/driving/" + a.lon + "," + a.lat + ";" + b.lon + "," + b.lat +
      "?overview=simplified&geometries=geojson&steps=true";
    var done = false, timer = null, ctl = null;
    var finish = function (res) {
      if (done) return;
      done = true;
      if (timer) clearTimeout(timer);
      if (!res && !attempt) {
        /* 한 번은 다시 물어본다 — 공용 OSRM이 잠깐 느리거나 한 요청만 막힐 때가 있다.
           그동안은 busy 로 표시해 다른 재렌더가 같은 요청을 또 보내지 않게 한다 */
        setTimeout(function () { delete driveRouteBusy[key]; driveRouteFetch(a, b, 1); }, 1500);
        return;
      }
      delete driveRouteBusy[key];
      if (!res) return;             /* 조용히 접는다: 점선과 직선 거리 추정만 남는다 */
      driveRouteCache[key] = res;
      refreshDriveRoutes();
    };
    try {
      if (window.AbortController) {
        ctl = new AbortController();
        timer = setTimeout(function () { try { ctl.abort(); } catch (e) {} finish(null); }, DRIVE_MS);
      } else {
        timer = setTimeout(function () { finish(null); }, DRIVE_MS);
      }
      fetch(url, ctl ? { signal: ctl.signal } : {}).then(function (r) { return r && r.ok ? r.json() : null; })
        .then(function (j) {
          if (!j || j.code !== "Ok" || !j.routes || !j.routes.length) { finish(null); return; }
          var r0 = j.routes[0], refs = [], names = [];
          (r0.legs || []).forEach(function (lg) {
            (lg.steps || []).forEach(function (st) {
              var ref = String(st.ref || "").trim(), nm = String(st.name || "").trim();
              if (ref && refs.indexOf(ref) < 0) refs.push(ref);
              if (nm && names.indexOf(nm) < 0) names.push(nm);
            });
          });
          var roads = refs.slice(0, 2);        /* 고속도로·국도 번호 먼저, 그다음 큰길 이름 */
          for (var i = 0; i < names.length && roads.length < 3; i++) {
            if (roads.indexOf(names[i]) < 0) roads.push(names[i]);
          }
          finish({ km: Math.max(0.1, Math.round((r0.distance || 0) / 100) / 10),
                   min: Math.max(1, Math.round((r0.duration || 0) / 60)),
                   roads: roads,
                   geom: (r0.geometry && r0.geometry.coordinates) || [] });
        })
        .catch(function () { finish(null); });
    } catch (e) { finish(null); }
  }
  function refreshDriveRoutes() {
    $$("[data-drive]").forEach(function (el) {
      var c = driveRouteCache[el.getAttribute("data-drive")];
      var txt = el.querySelector(".drivetxt");
      if (c && txt && !txt.textContent) txt.textContent = driveInfoText(c);
    });
    var t6 = document.getElementById("tab-6");
    if (t6 && t6.classList.contains("on")) { try { paintWorld(); } catch (e) {} }
  }
  /* the real roads of every car hop on screen, drawn in the map's own pixels — the dotted
     route is drawn after this, so it stays the last line of #mpWorld */
  function drivePolylines(project) {
    if (!(V2 && (planIds().length || hasAnyStay()))) return "";
    var out = "", only = (state.mapDay >= 0 && state.mapDay < state.planDays.length) ? state.mapDay : -1;
    state.planDays.forEach(function (ids, di) {
      if (only >= 0 && di !== only) return;
      var valid = ids.filter(function (id) { return byId[id]; });
      if (!valid.length && di !== only) return;
      var toks = dayTokens(di, valid).filter(function (tk) { return hasCoords(tk.node); });
      for (var k = 1; k < toks.length; k++) {
        var a = toks[k - 1].node, b = toks[k].node;
        if (a.city !== b.city) continue;
        if (legModeOf(a, b, di) !== "drive") continue;
        var c = driveRouteCache[legKey(a, b)];
        if (!c || !c.geom || c.geom.length < 2) continue;
        var pts = c.geom.map(function (g) { return project(g[1], g[0]); }).join(" ");
        out += '<polyline points="' + pts + '" fill="none" stroke="#fff" stroke-width="4.6" stroke-linejoin="round" ' +
          'stroke-linecap="round" opacity=".7"/>';
        out += '<polyline points="' + pts + '" fill="none" stroke="var(--sea)" stroke-width="2.4" stroke-linejoin="round" ' +
          'stroke-linecap="round" opacity=".95"/>';
      }
    });
    return out;
  }

  /* ------------------------------------------------------------ per-day stay
     Each day of the course may carry one accommodation — a place from the hub, or a
     name and address looked up once with OpenStreetMap Nominatim. A stay is a virtual
     node: it is not a stop, so the numbering, 🚩 출발 and the entrance fees stay exactly
     as they were, while the hops to and from it count in the day's moving time and on
     06 동선 지도. (동만 님 요청 2026-12-15) */
  function hasCoords(p) {
    return !!p && p.lat != null && p.lon != null && isFinite(Number(p.lat)) && isFinite(Number(p.lon));
  }
  function stayOf(di) {
    var s = state.stays ? state.stays[String(di)] : null;
    if (!s || typeof s !== "object") return null;
    return (s.name || s.addr) ? s : null;
  }
  function saveStays() { lsSet("dayStays", JSON.stringify(state.stays || {})); }
  /* ------------------------------------------------ 숙소 목록과 내 저장 숙소
     숙소는 관광지처럼 D.places 에 섮지 않는다: 지도 데이터(OSM)에서 뽑아 둔 목록을 따로 두고
     (assets/hub/stays-cn.json · stays-jp.json), 고른 숙소는 이 기기에 저장해 둔다.
     동만 님 요청 (2026-12-15): "근처 장소의 숙박집을 리스트화 해서 보관해줘" */
  function stayCatalog() {
    var all = window.STAY_CATALOG || {};
    var d = all[D.meta.key];
    return (d && d.stays) || [];
  }
  function savedStays() {
    if (!Array.isArray(state.savedStays)) state.savedStays = [];
    return state.savedStays;
  }
  function saveSavedStays() { lsSet("savedStays", JSON.stringify(savedStays().slice(0, 50))); }
  function upsertSaved(rec) {
    if (!rec || !rec.name || rec.lat == null || rec.lon == null) return;
    var lat = Number(rec.lat), lon = Number(rec.lon);
    if (!isFinite(lat) || !isFinite(lon)) return;
    var loc = rec.nameLocal || rec.name || "";
    var list = savedStays().filter(function (s) {
      return !(String(s.nameLocal || s.name) === String(loc) && Math.abs(Number(s.lat) - lat) < 0.0002 &&
               Math.abs(Number(s.lon) - lon) < 0.0002);
    });
    list.unshift({ id: rec.id || ("mine-" + Date.now().toString(36)), name: rec.name, nameKo: rec.nameKo || "",
                   nameEn: rec.nameEn || "", nameLocal: loc, addr: rec.addr || "",
                   tel: rec.tel || "", lat: lat, lon: lon, city: rec.city || "", country: D.meta.key });
    state.savedStays = list.slice(0, 50);
    saveSavedStays();
  }
  function forgetSaved(id) {
    state.savedStays = savedStays().filter(function (s) { return String(s.id) !== String(id); });
    saveSavedStays();
  }
  /* 숙소를 고를 때의 기준점 — 그 날 첫 담은 곳, 없으면 그 날 숙소, 그것도 없으면 도시 중심 */
  function stayAnchor(di) {
    var ids = (state.planDays[di] || []).filter(function (id) { return byId[id]; });
    var first = ids.length ? byId[ids[0]] : null;
    if (first && hasCoords(first)) return first;
    var night = stayNode(di) || (di > 0 ? stayNode(di - 1) : null);
    if (night && hasCoords(night)) return night;
    return cityCentroid(state.cities[0] || state.city);
  }
  /* 숙소 이름 표기 — 한국어 허브는 nameKo(한글)를 크게, 일본어 원문은 보조로; 영문 허브는 nameEn(영문)을 크게, 일본어 원문은 보조로.
     중국 숙소처럼 nameKo/nameEn 이 없는 항목은 기존처럼 name 을 그대로 쓴다. */
  function stayPrimary(r) {
    if (!r) return "";
    if (LANG === "ko" && r.nameKo) return String(r.nameKo);
    if (LANG === "en" && r.nameEn) return String(r.nameEn);
    return String(r.name || "");
  }
  function staySub(r) {
    if (!r) return "";
    var p = stayPrimary(r);
    var local = r.nameLocal || (String(r.name || "") !== p ? r.name : "");
    return (local && String(local) !== p) ? String(local) : "";
  }
  var STAY_HIT = {};        /* data-stay-take="<di>:<n>" → 숙소 기록 (다시 그릴 때마다 새로 채운다) */
  function stayHits(di, q, extra) {
    var ql = String(q || "").trim().toLowerCase(), anchor = stayAnchor(di), out = [], seen = {};
    var qn = ql.replace(/\s+/g, ""), qt = ql.replace(/[^0-9]/g, "");
    var add = function (r, src) {
      var name = String((r && (r.name || r.nameKo || r.nameEn)) || "").trim();
      if (!name) return;
      /* 한글·영어·일본어·주소·권역·전화번호 어느 것으로도 찾는다 — 띄어쓰기 유무와 대소문자는 가리지 않는다 */
      var hay = [r.name, r.nameKo, r.nameEn, r.nameLocal, r.addr, r.area, r.tel, r.city].join(" ").toLowerCase();
      var hayNs = hay.replace(/\s+/g, ""), hayTel = hay.replace(/[^0-9]/g, "");
      if (ql && hay.indexOf(ql) < 0 && hayNs.indexOf(qn) < 0 && !(qt.length >= 3 && hayTel.indexOf(qt) >= 0)) return;
      var localName = String(r.nameLocal || r.name || "").replace(/\s+/g, "").toLowerCase();
      var key = (localName || name.replace(/\s+/g, "").toLowerCase()) + "|" + (r.lat != null ? Math.round(Number(r.lat) * 1000) : "");
      if (seen[key]) return;
      seen[key] = 1;
      out.push({ rec: r, src: src });
    };
    savedStays().forEach(function (s) { if (!s.country || s.country === D.meta.key) add(s, "saved"); });
    var catStays = [];
    stayCatalog().forEach(function (s) { if (state.cities.indexOf(s.city) >= 0) { catStays.push(s); add(s, "near"); } });
    stayPlaces().forEach(function (p) {
      /* 이미 숙소 목록(stays-*.json)에 있는 호텔을 허브 장소로 한 번 더 보여 주지 않는다 (80m 안이면 같은 숙소) */
      var same = catStays.some(function (s) {
        return s.lat != null && s.lon != null && p.lat != null && p.lon != null &&
               haversine({ lat: Number(s.lat), lon: Number(s.lon) }, { lat: Number(p.lat), lon: Number(p.lon) }) < 0.08;
      });
      if (same) return;
      add({ id: p.id, name: p.name, nameLocal: p.local || "", addr: p.access || p.local || "", tel: "", lat: p.lat, lon: p.lon,
            city: p.city, area: cityName(p.city) }, "hub");
    });
    (extra || []).forEach(function (s) { add(s, "search"); });
    var rank = { saved: 0, near: 1, hub: 2, search: 3 };
    var dist = function (r) {
      return (anchor && r.lat != null && r.lon != null) ? haversine(anchor, { lat: Number(r.lat), lon: Number(r.lon) }) : 9999;
    };
    out.sort(function (a, b) { return (rank[a.src] - rank[b.src]) || (dist(a.rec) - dist(b.rec)); });
    return out;
  }
  function stayRowHtml(di, hit, idx) {
    var r = hit.rec;
    STAY_HIT[di + ":" + idx] = r;
    var tag = hit.src === "saved" ? T.planner.staySrcSaved : hit.src === "search" ? T.planner.staySrcSearch
            : hit.src === "hub" ? T.planner.staySrcHub : T.planner.staySrcNear;
    var nm = stayPrimary(r), sub = staySub(r);
    return '<button type="button" class="stayrow" data-stay-take="' + di + ":" + idx + '">' +
      '<span class="srn"><b>' + esc(nm) + "</b>" +
        (sub ? '<small class="loc">' + esc(sub) + "</small>" : "") +
        (r.addr ? "<small>" + esc(r.addr) + "</small>" : "") +
        (r.tel ? '<small class="tel">📞 ' + esc(r.tel) + "</small>" : "") + "</span>" +
      '<span class="tag t-' + hit.src + '">' + esc(tag) + "</span></button>";
  }
  function stayRowsHtml(di, q, extra) {
    Object.keys(STAY_HIT).forEach(function (k) { if (k.indexOf(di + ":") === 0) delete STAY_HIT[k]; });
    var hits = stayHits(di, q, extra).slice(0, 14);
    if (!hits.length) return '<p class="tiny" style="margin:3px 0 0">' + esc(T.planner.stayNoResult) + "</p>";
    return hits.map(function (h, i) { return stayRowHtml(di, h, i); }).join("");
  }
  /* 목록에서 고른 숙소를 그 날의 숙소로 — 좌표가 있어야 지도와 이동 시간에 들어간다 */
  function takeStay(di, rec) {
    if (!rec) return;
    var lat = rec.lat == null ? null : Number(rec.lat), lon = rec.lon == null ? null : Number(rec.lon);
    var ok = lat != null && lon != null && isFinite(lat) && isFinite(lon);
    var disp = stayPrimary(rec) || rec.name || "", local = rec.nameLocal || rec.name || "";
    var r = { name: disp, nameKo: rec.nameKo || "", nameEn: rec.nameEn || "", nameLocal: local,
              addr: rec.addr || "", tel: rec.tel || "",
              placeId: rec.placeId && byId[rec.placeId] ? rec.placeId : "",
              lat: ok ? lat : null, lon: ok ? lon : null, city: rec.city || "" };
    finishStay(di, r);
    if (ok) upsertSaved({ id: rec.id, name: disp, nameKo: rec.nameKo, nameEn: rec.nameEn, nameLocal: local,
                          addr: r.addr, tel: r.tel, lat: lat, lon: lon, city: r.city });
  }
  /* 이름·지역으로 찾기 — 목록·저장·허브에 없으면 Nominatim에도 물어본다(앱 안에서는 안 된다) */
  function stayLookup(di) {
    var q = $("#stayQ" + di), box = $("#stayResults" + di);
    var qv = q ? String(q.value || "").trim() : "";
    if (box) box.innerHTML = '<p class="tiny" style="margin:3px 0 0">' + esc(T.planner.staySearching) + "</p>";
    if (OFFLINE || !qv) { if (box) box.innerHTML = stayRowsHtml(di, qv); return; }
    var anchor = stayAnchor(di);
    var url = "https://nominatim.openstreetmap.org/search?format=json&addressdetails=1&extratags=1&limit=8" +
      "&accept-language=" + (LANG === "en" ? "en" : "ko") +
      "&countrycodes=" + (D.meta.key === "jp" ? "jp" : (D.meta.key === "kr" ? "kr" : "cn")) + "&q=" + encodeURIComponent(qv);
    if (anchor) url += "&viewbox=" + [anchor.lon - 0.12, anchor.lat + 0.12, anchor.lon + 0.12, anchor.lat - 0.12].join(",");
    fetch(url, { headers: { Accept: "application/json" }, mode: "cors" })
      .then(function (r) { return r && r.ok ? r.json() : []; })
      .then(function (list) {
        var extra = (list || []).map(function (j) {
          var a = j.address || {};
          return { id: "nom-" + j.osm_type + (j.osm_id || ""),
                   name: String(j.name || (j.display_name || "").split(",")[0] || "").trim(),
                   addr: j.display_name || [a.city || a.town, a.road, a.house_number].filter(Boolean).join(" "),
                   tel: (j.extratags && j.extratags.phone) || "",
                   lat: Number(j.lat), lon: Number(j.lon), city: state.cities[0] || state.city };
        }).filter(function (r) { return r.name && isFinite(r.lat) && isFinite(r.lon); });
        var el = $("#stayResults" + di);
        if (el) el.innerHTML = stayRowsHtml(di, qv, extra);
      })
      .catch(function () {
        var el = $("#stayResults" + di);
        if (el) el.innerHTML = stayRowsHtml(di, qv);
      });
  }
  function cityCentroid(k) {
    var pts = D.places.filter(function (p) { return p.city === k && hasCoords(p); });
    if (!pts.length) return null;
    var s = pts.reduce(function (a, p) { return { lat: a.lat + Number(p.lat), lon: a.lon + Number(p.lon) }; }, { lat: 0, lon: 0 });
    return { lat: s.lat / pts.length, lon: s.lon / pts.length };
  }
  function nearestCity(lat, lon) {
    if (lat == null || lon == null || !isFinite(lat) || !isFinite(lon)) return state.city;
    var best = state.city, bd = Infinity, me = { lat: lat, lon: lon };
    D.cities.filter(function (c) { return state.cities.indexOf(c.key) >= 0; }).forEach(function (c) {
      var q = cityCentroid(c.key);
      if (!q) return;
      var d = haversine(me, q);
      if (d < bd) { bd = d; best = c.key; }
    });
    return best;
  }
  /* the stay as a node the leg code can measure against */
  function stayNode(di) {
    var s = stayOf(di);
    if (!s) return null;
    var base = s.placeId && byId[s.placeId] ? byId[s.placeId] : null;
    var lat = base ? Number(base.lat) : (s.lat == null || s.lat === "" ? null : Number(s.lat));
    var lon = base ? Number(base.lon) : (s.lon == null || s.lon === "" ? null : Number(s.lon));
    var ok = hasCoords({ lat: lat, lon: lon });
    return { id: "__stay" + di + "__", kind: "stay", stay: true, virtual: true, day: di,
             name: s.name || (base && base.name) || s.addr || "",
             nameLocal: s.nameLocal || "",
             addr: base ? "" : (s.addr || ""), placeId: s.placeId || "",
             tel: s.tel || "",
             city: base ? base.city : (s.city || nearestCity(ok ? lat : null, ok ? lon : null)),
             lat: ok ? lat : null, lon: ok ? lon : null };
  }
  function stayAddrText(s) {
    if (!s) return "";
    var base = s.placeId && byId[s.placeId] ? byId[s.placeId] : null;
    if (base) return base.access || base.local || "";
    return s.addr || "";
  }
  function nodeAddrText(n) {
    if (!n) return "";
    if (n.placeId && byId[n.placeId]) { var b = byId[n.placeId]; return b.access || b.local || ""; }
    return n.addr || (hasCoords(n) ? "" : T.planner.stayNoCoord);
  }
  /* the airport as a node — real coordinates come from the hub data */
  function airportNode(ap) {
    if (!ap) return null;
    var ok = hasCoords(ap);
    return { id: "__ap__" + ap.code, kind: "ap", air: true, virtual: true, code: ap.code,
             name: ap.code + (ap.label ? " " + ap.label : ""), local: ap.local || "",
             city: ap.city, lat: ok ? Number(ap.lat) : null, lon: ok ? Number(ap.lon) : null };
  }
  /* an id from the page (a hop's select, a pin) may be a place or a virtual node */
  function nodeOf(id) {
    if (!id) return null;
    if (byId[id]) return byId[id];
    var m = /^__stay(\d+)__$/.exec(id);
    if (m) return stayNode(parseInt(m[1], 10));
    m = /^__ap__(.+)$/.exec(id);
    if (m) {
      var found = airportList().filter(function (a) { return a.code === m[1]; })[0];
      return found ? airportNode(found) : null;
    }
    return null;
  }
  /* a trip of D days holds D-1 nights: the night of day di is the bed the traveller
     checks into that day, and the last day has no night of its own — it ends at the
     airport (or at home, for a resident). A day trip (D=1) books no night at all. */
  function hasNight(di) {
    if (!V2) return false;
    if (state.mode !== "traveler") return true;   /* a resident sleeps at home every night */
    return state.planDays.length > 1 && di >= 0 && di < state.planDays.length - 1;
  }
  /* the bed of a given night (null on the last day, and on a day trip) */
  function nightStay(di) { return hasNight(di) ? stayNode(di) : null; }
  /* 숙소를 한 곳이라도 등록했는가 — 담은 곳이 0곳이어도 06 동선 지도에 🏨·✈ 핀과 일자별
     구간이 서도록 하는 조건 (동만 님 요청 2026-12-17) */
  function hasAnyStay() {
    if (!V2) return false;
    var days = (state.planDays || []).length;
    for (var di = 0; di < days; di++) {
      var n = nightStay(di);
      if (n && hasCoords(n)) return true;
    }
    return false;
  }
  /* the stay the first / last day's route choice is about: the first night's bed, and
     on the way home the bed of the night before — the last day has no stay of its own */
  function routeStay(kind) {
    if (state.planDays.length <= 1) return null;
    return stayOf(kind === "first" ? 0 : state.planDays.length - 2);
  }
  /* what the traveller picked on day 1 / the last day; with nothing picked the
     registered stay decides, so adding a stay is enough to route through it */
  function routeChoice(kind) {
    if (kind === "first") return state.day1Route || (routeStay("first") ? "stay" : "direct");
    return state.lastDayRoute || (routeStay("last") ? "stay" : "direct");
  }
  /* what the stay row says: checking in, arriving for the night, leaving in the
     morning, or checking out to catch the flight */
  function stayRoleLabel(role) {
    if (role === "checkIn") return T.planner.checkIn;
    if (role === "checkOut") return T.planner.checkOut;
    if (role === "leave") return T.planner.leaveStay;
    return T.planner.arriveStay;
  }
  function stayTok(side, role, node) { return { k: "stay", side: side, role: role, node: node }; }
  /* one day as the nodes its route runs through:
     [airport in] [bed of last night] stops… [bed of tonight] [airport out] */
  function dayTokens(di, valid) {
    var out = [], days = state.planDays.length;
    var isFirst = di === 0, isLast = di === days - 1;
    var traveller = !V2 || state.mode === "traveler";
    var apIn = (V2 && traveller && isFirst) ? airportNode(airportOf(state.arrAp, false)) : null;
    var apOut = (V2 && traveller && isLast && state.retOn) ? airportNode(airportOf(state.retAp, true)) : null;
    var tonight = nightStay(di);                        /* where this day ends */
    var lastNight = di > 0 ? nightStay(di - 1) : null;  /* where it starts */
    var from = null, to = null;
    if (!V2) {
      /* v1 keeps its plain stop list */
    } else if (!traveller) {
      /* a resident lives here: no check-in, no flight — the day leaves home and returns */
      if (tonight) { from = stayTok("start", "leave", tonight); to = stayTok("end", "arrive", tonight); }
    } else if (isFirst) {
      /* day 1: the route choice settles only airport → stay → first stop; the day still
         ends at the bed of its night */
      if (tonight && routeChoice("first") === "stay") from = stayTok("start", "checkIn", tonight);
      if (tonight) to = stayTok("end", "arrive", tonight);
    } else if (isLast) {
      /* the last day starts at the bed of the night before and has no night of its own;
         routing through it again before the airport is the traveller's choice */
      if (lastNight) from = stayTok("start", "leave", lastNight);
      if (lastNight && routeChoice("last") === "stay") to = stayTok("end", "checkOut", lastNight);
    } else {
      if (lastNight || tonight) from = stayTok("start", "leave", lastNight || tonight);
      if (tonight) to = stayTok("end", "arrive", tonight);
    }
    if (apIn) out.push({ k: "ap", side: "start", node: apIn });
    if (from) out.push(from);
    (valid || []).forEach(function (id) { if (byId[id]) out.push({ k: "stop", id: id, node: byId[id] }); });
    if (to) out.push(to);
    if (apOut) out.push({ k: "ap", side: "end", node: apOut });
    /* a day with no stops yet has its stay once, and no hop from a node to itself */
    var clean = [];
    out.forEach(function (tk) {
      var last = clean[clean.length - 1];
      if (last && last.node.id === tk.node.id) {
        if (tk.k === "stay" && tk.side === "end") clean[clean.length - 1] = tk;
        return;
      }
      clean.push(tk);
    });
    return clean;
  }
  /* the node sequence of the whole course, for the map's line and its pins */
  function routeNodes() {
    /* 담은 곳이 0곳이어도 숙소를 등록했으면 동선을 세운다 — 전체 보기에서도 🏨·✈가 지도에 선다
       (동만 님 요청 2026-12-17) */
    if (V2 && (planIds().length || hasAnyStay())) {
      var out = [];
      var only = (state.mapDay >= 0 && state.mapDay < state.planDays.length) ? state.mapDay : -1;
      state.planDays.forEach(function (ids, di) {
        if (only >= 0 && di !== only) return;
        var valid = ids.filter(function (id) { return byId[id]; });
        /* 담은 곳이 없어도 그날 숙소·공항은 dayTokens가 돌려준다 — 세울 것이 없을 때만 건너뛴다 */
        var toks = dayTokens(di, valid);
        if (!toks.length) return;
        toks.forEach(function (tk) {
          if (!hasCoords(tk.node)) return;
          var last = out[out.length - 1];
          if (last && last.id === tk.node.id) return;
          out.push(tk.node);
        });
      });
      return out;
    }
    return routeIds().map(function (id) { return byId[id]; })
      .filter(function (p) { return p && hasCoords(p); });
  }
  /* hub stays the picker may offer (China hubs have none yet, so the address form matters) */
  function stayPlaces() {
    return D.places.filter(function (p) {
      return state.cities.indexOf(p.city) >= 0 && p.cat === "stay";
    });
  }
  function routeSelect(kind, label) {
    var has = !!routeStay(kind);
    var cur = routeChoice(kind);
    if (!has) cur = "direct";
    return '<label class="stayroute"><span class="tiny">' + esc(label) + "</span>" +
      '<select data-stayroute="' + kind + '">' +
        '<option value="stay"' + (cur === "stay" ? " selected" : "") + (has ? "" : " disabled") + ">" +
          esc(kind === "first" ? T.planner.firstStay : T.planner.lastStay) + "</option>" +
        '<option value="direct"' + (cur === "direct" ? " selected" : "") + ">" +
          esc(kind === "first" ? T.planner.firstDirect : T.planner.lastDirect) + "</option>" +
      "</select>" + (has ? "" : '<span class="tiny">' + esc(T.planner.routeNeedStay) + "</span>") + "</label>";
  }
  function stayForm(di) {
    var s = stayOf(di) || {};
    var rows = stayRowsHtml(di, "");
    var mine = savedStays().filter(function (x) { return !x.country || x.country === D.meta.key; });
    var chips = "";
    if (mine.length) {
      chips = '<div class="chips saverow" id="staySaved' + di + '">' +
        '<span class="tiny" style="flex:none">' + esc(T.planner.staySavedTitle) + "</span>" +
        mine.slice(0, 8).map(function (x, i) {
          STAY_HIT[di + ":s" + i] = x;
          return '<span class="savedpick"><button type="button" data-stay-take="' + di + ":s" + i + '">' +
            esc(x.name) + '</button><button type="button" class="sf" data-stay-forget="' + esc(x.id || "") +
            '" aria-label="' + esc(T.planner.stayForget) + '">✕</button></span>';
        }).join("") + "</div>";
    }
    return '<div class="stayedit" data-stayform="' + di + '" data-place-id="' + esc(s.placeId || "") + '">' +
      '<p class="tiny" style="margin:0 0 5px"><b>🔍 ' + esc(T.planner.stayLookup) + '</b> <span class="tiny">' +
        esc(T.planner.stayLookupHint) + "</span></p>" +
      '<div class="stayq-row"><input class="stayq" id="stayQ' + di + '" type="search" autocomplete="off" placeholder="' +
        esc(T.planner.staySearch) + '"><button type="button" class="btn sm primary" data-stay-lookup="' + di + '">' +
        esc(T.planner.staySearchBtn) + "</button></div>" +
      chips +
      '<div class="staylist" id="stayResults' + di + '">' + rows + "</div>" +
      '<p class="tiny" style="margin:8px 0 0">' + esc(T.planner.stayManual) + "</p>" +
      '<label class="field" style="margin-top:6px"><span>' + esc(T.planner.stayName) + "</span>" +
        '<input class="stayname" id="stayName' + di + '" type="text" autocomplete="off" placeholder="' + esc(T.planner.stayNamePh) + '" value="' + esc(s.name || "") + '"></label>' +
      '<label class="field" style="margin-top:6px"><span>' + esc(T.planner.stayAddr) + "</span>" +
        '<input class="stayaddr" id="stayAddr' + di + '" type="text" autocomplete="off" placeholder="' + esc(T.planner.stayAddrPh) + '" value="' + esc(s.addr || "") + '"></label>' +
      '<label class="field" style="margin-top:6px"><span>' + esc(T.planner.stayTel) + "</span>" +
        '<input class="staytel" id="stayTel' + di + '" type="tel" autocomplete="off" placeholder="' + esc(T.planner.stayTelPh) + '" value="' + esc(s.tel || "") + '"></label>' +
      '<p class="tiny stayhint">' + esc(OFFLINE ? T.planner.stayGeoOff : T.planner.stayHint) + "</p>" +
      '<div class="chips"><button type="button" class="btn sm primary" data-stay-save="' + di + '">' + esc(T.planner.staySave) + "</button>" +
        '<button type="button" class="btn sm" data-stay-cancel="' + di + '">' + esc(T.planner.stayCancel) + "</button></div>" +
      '<p class="tiny" id="stayMsg' + di + '" role="status" aria-live="polite"></p>' +
      "</div>";
  }
  /* one day's stay bar — the row that shows the registered stay (or registers one) */
  function stayBar(di) {
    var s = stayOf(di), node = stayNode(di);
    var html = '<div class="staybar' + (s ? " on" : " none") + '" data-day="' + di + '">';
    if (s) {
      var addr = stayAddrText(s), noPos = node && !hasCoords(node), tel = s.tel || "";
      html += '<span class="sic" aria-hidden="true">🏨</span><span class="sn"><b>' + esc(s.name || s.addr) + "</b>" +
        (staySub(s) ? '<small class="loc">' + esc(staySub(s)) + "</small>" : "") +
        (addr ? "<small>" + esc(addr) + "</small>" : (noPos ? "<small>" + esc(T.planner.stayNoCoord) + "</small>" : "")) +
        (tel ? '<small class="tel">📞 ' + esc(tel) + "</small>" : "") + "</span>" +
        (noPos ? '<span class="badge g3">' + esc(T.planner.stayNoCoord) + "</span>" : "") +
        '<span class="sb">' +
        '<button type="button" class="btn sm" data-stay-edit="' + di + '">' + esc(T.planner.stayChange) + "</button>" +
        '<button type="button" class="btn sm sx" data-stay-clear="' + di + '" aria-label="' + esc(T.planner.stayClear) + '">✕</button>' +
        "</span>";
    } else {
      html += '<button type="button" class="btn sm" data-stay-edit="' + di + '">' + esc(T.planner.stayAdd) + "</button>";
      if (di > 0 && stayOf(di - 1)) {
        html += '<button type="button" class="btn sm" data-stay-copy="' + di + '">' + esc(T.planner.stayCopy) + "</button>";
      }
    }
    html += "</div>";
    if (state.stayEdit === di) html += stayForm(di);
    if (V2 && state.mode === "traveler" && di === 0) html += routeSelect("first", T.planner.firstRoute);
    return html;
  }
  /* 🚗 차량 유무 — 그날 자차·렌터카가 있는지만 고르면 05의 구간 이동수단과 06의 구간·합계가
     함께 바뀐다. 기본은 없음(대중교통)이고, 날마다 따로 기억한다. (동만 님 요청 2026-12-15) */
  function carBar(di) {
    var on = carOn(di), many = state.planDays.length > 1;
    return '<div class="carbar" data-carday="' + di + '">' +
      '<span class="carl"><span aria-hidden="true">🚗</span> ' + esc(T.planner.carLabel) + "</span>" +
      '<button type="button" class="chip' + (on ? "" : " on") + '" data-car="' + di + ':no" aria-pressed="' + (on ? "false" : "true") + '">' +
        esc(T.planner.carNo) + "</button>" +
      '<button type="button" class="chip' + (on ? " on" : "") + '" data-car="' + di + ':yes" aria-pressed="' + (on ? "true" : "false") + '">' +
        esc(T.planner.carYes) + "</button>" +
      (many && on ? '<button type="button" class="carbtn" data-car-all="1">' + esc(T.planner.carAll) + "</button>" : "") +
      "</div>";
  }
  /* the stay line above a day's rows: a night's bed on every day that has one, and on
     the last day only the choice of how the way home runs (nothing to book that night) */
  function stayUi(di) {
    var html = carBar(di);
    if (hasNight(di)) html += stayBar(di);
    if (V2 && state.mode === "traveler" && state.planDays.length > 1 && di === state.planDays.length - 1) {
      html += routeSelect("last", T.planner.lastRoute);
    }
    return html;
  }
  /* 주소 → 좌표: Nominatim (OpenStreetMap). In the app nothing outside the page loads,
     so there the stay is kept by name and address alone. */
  function geocode(q, cb) {
    var done = false, finish = function (v) { if (done) return; done = true; cb(v); };
    if (!q || OFFLINE) { finish(null); return; }
    var to = setTimeout(function () { finish(null); }, 9000);
    try {
      fetch("https://nominatim.openstreetmap.org/search?format=json&limit=1&q=" + encodeURIComponent(q),
            { headers: { Accept: "application/json" }, mode: "cors" })
        .then(function (r) { return r && r.ok ? r.json() : null; })
        .then(function (j) {
          clearTimeout(to);
          var hit = j && j.length ? j[0] : null;
          var lat = hit ? Number(hit.lat) : null, lon = hit ? Number(hit.lon) : null;
          finish(hasCoords({ lat: lat, lon: lon }) ? { lat: lat, lon: lon, label: hit.display_name || "" } : null);
        })
        .catch(function () { clearTimeout(to); finish(null); });
    } catch (e) { clearTimeout(to); finish(null); }
  }

  function renderPlan() {
    var host = $("#planOut");
    if (!host) return;
    var any = planIds().length;
    var html = "", totalTime = 0, totalMove = 0, entry = 0, totalKm = 0;
    var firstCity = state.cities[0], lastCity = state.cities[state.cities.length - 1];
    var entryInfo = entryOf(firstCity), exitInfo = entryOf(lastCity);
    var per = activePeriod();
    var dowBase = per ? per.dep.getDay() : state.dow;
    var traveller = !V2 || state.mode === "traveler";
    var outAp = (V2 && traveller) ? airportOf(state.arrAp, false) : null;
    var outRoute = outAp ? routeOf(state.depHome, outAp) : null;
    /* 항공기 시간 — 있으면 첫날 시작 시각과 마지막 날 공항 마감을 타임라인에 반영한다 */
    var oFt = (V2 && traveller) ? outFlight() : null;
    var rFt = (V2 && traveller && state.retOn) ? retFlight() : null;
    if (V2) {
      if (traveller && outAp) {
        html += '<section class="day"><div class="day-h"><h4>' + T.money.departRow + " · " + esc(homeLabel(state.depHome)) + " → " + esc(outAp.code) +
          "</h4><small>" + (per ? esc(dayLabel(0)) + " · " : "") + esc(outAp.label) + (outAp.local ? " " + esc(outAp.local) : "") +
          (outRoute ? " · " + esc(HMath(Math.round(outRoute.h * 60))) : "") + "</small></div>" +
          '<div class="planitem"><span class="no">✈</span><div class="n"><b>' + esc(homeLabel(state.depHome)) + " → " + esc(outAp.code + " " + outAp.label) + "</b><small>" +
          (outRoute ? esc(outRoute.n) + " · " : "") + T.money.arriveNote + "</small></div>" +
          bookBtnJourney(flightSearch(state.depHome, outAp, false), "flight", homeLabel(state.depHome) + " → " + outAp.code + " " + outAp.label, "btn sm") + "</div></section>";
      }
    } else if (state.depStart && entryInfo) {
      html += '<section class="day"><div class="day-h"><h4>' + T.money.departRow + "</h4><small>" +
        esc(state.depAirport) + " → " + esc(entryInfo.arr) + " · " + hm(entryInfo.h) + "</small></div>" +
        '<div class="planitem"><span class="no">✈</span><div class="n"><b>' + esc(state.depAirport) + " → " + esc(entryInfo.arr) + "</b><small>" +
        esc(entryInfo.n) + " · " + T.money.arriveNote + "</small></div>" + bookBtnJourney(entryInfo.url, "flight", entryInfo.arr, "btn sm") + "</div></section>";
    }
    if (!any && !per && state.planDays.length <= 1) {
      host.innerHTML = html + '<div class="emptyhint">' + T.planner.empty + "</div>";
      return;
    }
    state.planDays.forEach(function (ids, di) {
      var valid = ids.filter(function (id) { return byId[id]; });
      if (!valid.length && !per && !(V2 && state.planDays.length > 1)) return;
      var dow = (dowBase + di) % 7;
      var isLast = di === state.planDays.length - 1;
      /* 첫날은 비행기가 닿은 뒤부터 시작한다 — 출발시간을 넣었을 때만 */
      var clock = (di === 0 && oFt) ? oFt.start : 9 * 60;
      var prev = null, dayMins = 0, moveMins = 0, dayFee = 0, dayKm = 0, rows = "";
      var tokens = V2 ? dayTokens(di, valid)
                      : valid.map(function (id) { return { k: "stop", id: id, node: byId[id] }; });
      var stopIdx = 0;
      tokens.forEach(function (tk) {
        var p = tk.node;
        if (!p) return;
        if (prev && hasCoords(prev) && hasCoords(p)) {
          var l = V2 ? legInfo(prev, p, di)
                     : { km: haversine(prev, p), mins: legTime(haversine(prev, p)), mode: state.trans };
          if (l) {
            clock += l.mins; dayMins += l.mins; moveMins += l.mins; dayKm += l.km;
            if (V2) rows += legRow(l, prev.id, p.id, di);   /* A → B: distance, minutes and how you get there */
          }
        }
        /* a stay without coordinates is still shown, but it is not measured: the next hop
           is counted from the last node that has a position */
        if (tk.k !== "stop" && hasCoords(p)) prev = p;
        if (tk.k === "stay") {
          /* 숙소 — a lodging, not a stop: no number, no entrance fee, no dwell time */
          var stAddr = nodeAddrText(p);
          rows += '<div class="planitem vnode stay"><span class="no" aria-hidden="true">🏨</span><div class="n"><b>' +
            esc(p.name) + '</b><small>' + (staySub(p) ? esc(staySub(p)) + " · " : "") +
            hhmm(clock) + " · " + esc(stayRoleLabel(tk.role)) +
            (stAddr ? " · " + esc(stAddr) : "") + (p.tel ? " · 📞 " + esc(p.tel) : "") + "</small></div></div>";
          return;
        }
        if (tk.k === "ap") return;   /* the flight row above/below already names the airport */
        var id = tk.id, i = stopIdx;
        var start = clock;
        clock += (p.mins || 45);
        dayMins += (p.mins || 45);
        var fee = Number(p.price) || 0;
        dayFee += fee;
        var w = isClosed(p, dow) ? '<span class="warn">' + esc(T.planner.closedWarn(DOW[dow], p.closed || "")) + "</span>" : "";
        var isStart = (di === 0 && i === 0);
        prev = p; stopIdx++;
        rows += '<div class="planitem"><span class="no">' + (i + 1) + '</span><div class="n"><b>' + esc(p.name) + namePh(p) + statusBadge(p) +
          (isStart ? ' <span class="badge pstart">🚩 ' + esc(T.planner.startBadge) + "</span>" : "") + "</b><small>" +
          (state.cities.length > 1 ? esc(cityName(p.city)) + " · " : "") + hhmm(start) + "–" + hhmm(clock) + " · " + esc(catName(p.cat)) +
          (p.mins ? " · " + p.mins + " " + T.places.min : "") + (fee ? " · " + money(fee) : "") + "</small>" + w + "</div>" +
          (V2 ? '<span class="pctl">' +
            '<button type="button" class="mv" data-plan-up="' + esc(id) + '" aria-label="' + esc(T.planner.moveUp) + '"' + (i === 0 ? " disabled" : "") + ">▲</button>" +
            '<button type="button" class="mv" data-plan-down="' + esc(id) + '" aria-label="' + esc(T.planner.moveDown) + '"' + (i === valid.length - 1 ? " disabled" : "") + ">▼</button>" +
            '<button type="button" class="mv st" data-plan-start="' + esc(id) + '" aria-label="' + esc(T.planner.makeStart) + '"' +
              (isStart ? ' aria-pressed="true" disabled' : "") + ">🚩</button>" +
          "</span>" : "") +
          '<button type="button" class="x" data-plan-x="' + esc(id) + '" aria-label="' + esc(T.planner.remove) + '">✕</button></div>';
      });
      totalTime += dayMins; totalMove += moveMins; entry += dayFee; totalKm += dayKm;
      if (!rows) rows = '<p class="tiny" style="margin:2px 0 0">' + (LANG === "en" ? "Nothing here yet — add stops from tab 04." : "아직 담은 곳이 없습니다 — 04 탭에서 담아 보세요.") + "</p>";
      /* 항공 시간 안내: 첫날 시작 시각, 마지막 날 공항 마감과의 여유·경고 (2026-12-16 요청) */
      var ftNote = "";
      if (di === 0 && oFt) {
        ftNote += '<p class="ftnote">' + esc(T.planner.planStartNote(hhmm(oFt.arrive), hhmm(oFt.start))) + "</p>";
      }
      if (isLast && rFt) {
        var late = clock > rFt.leaveBy;
        ftNote += '<p class="ftnote' + (late ? " warn" : "") + '">' +
          esc(late ? T.planner.retLate(hhmm(rFt.leaveBy), hhmm(rFt.arriveBy))
                   : T.planner.retOk(hhmm(rFt.arriveBy), hhmm(clock))) + "</p>";
      }
      var ret = "";
      if (isLast && traveller) {
        if (V2) {
          var retAp = airportOf(state.retAp, true), retRoute = retAp ? routeOf(state.retHomeAp, retAp) : null;
          if (state.retOn && retAp) {
            ret = '<div class="planitem"><span class="no">✈</span><div class="n"><b>' + T.money.returnRow + " · " +
              esc(retAp.code + " " + retAp.label) + " → " + esc(homeLabel(state.retHomeAp)) + "</b><small>" +
              (retRoute ? esc(retRoute.n) + " · " : "") + T.money.returnNote + "</small></div>" +
              bookBtnJourney(flightSearch(state.retHomeAp, retAp, true), "flight", retAp.code + " " + retAp.label + " → " + homeLabel(state.retHomeAp), "btn sm") + "</div>";
          }
        } else if (state.retHome && exitInfo) {
          ret = '<div class="planitem"><span class="no">✈</span><div class="n"><b>' + T.money.returnRow + " · " +
            esc(exitInfo.arr) + " → " + esc(state.depAirport) + "</b><small>" + T.money.returnNote + "</small></div>" + bookBtnJourney(exitInfo.url, "flight", exitInfo.arr, "btn sm") + "</div>";
        }
      }
      var dayNo = (per && per.days === 1) ? T.planner.dayTripDay : T.planner.day + " " + (di + 1);
      var moveTxt = V2 ? (moveMins ? " · " + esc(T.planner.move) + " " + HMath(moveMins) + (dayKm ? " · " + esc(distText(dayKm)) : "") : "")
                       : " · " + HMath(dayMins);
      html += '<section class="day"><div class="day-h"><h4>' + dayNo + "</h4><small>" +
        (per ? esc(dayLabel(di)) : DOW[dow]) + " · " + valid.length + " " + T.planner.stops +
        moveTxt + "</small></div>" + (V2 ? stayUi(di) : "") + ftNote + rows + ret + "</section>";
    });
    html += '<div class="card mt"><div class="totalrow"><span>' + T.planner.entryTotal + " (" + planIds().length + " " + T.planner.stops + ')</span><b>' + money(entry) + " · " + krw(entry) + "</b></div>" +
      '<div class="totalrow"><span>' + T.planner.movingTime + "</span><b>" + HMath(V2 ? totalMove : totalTime) + "</b></div>" +
      (V2 && totalKm ? '<div class="totalrow sub"><span>' + T.planner.movingDist + "</span><b>" + esc(distText(totalKm)) + "</b></div>" : "") +
      '<div class="chips" style="margin-top:8px"><button class="btn sm" id="planShare" type="button">' + T.planner.share + "</button>" +
      '<button class="btn sm" id="planText" type="button">' + T.planner.shareText + "</button>" +
      '<button class="btn sm" id="planClear" type="button">' + T.planner.clear + "</button></div>" +
      '<textarea class="sharebox mt" id="planShareOut" rows="3" readonly></textarea></div>';
    host.innerHTML = html;
    bindStay(host);
    hydrateDriveRoutes();      /* 차 구간에 도로명·실거리·예상 시간을 붙인다 */
    $("#planShare").addEventListener("click", function () {
      var link = "";
      try {
        var u = new URL(location.href);
        u.searchParams.set("p", planIds().join(","));
        u.searchParams.set("t", "4");
        u.searchParams.set("r", state.city);
        link = u.toString();
      } catch (e) { link = ""; }
      $("#planShareOut").value = link;
      copyText(link);
      this.textContent = T.planner.copied;
    });
    $("#planText").addEventListener("click", function () {
      var lines = ["Field Note — " + state.cityData.name + (per ? " · " + periodText(per) : ""), ""];
      if (V2 && traveller) {
        if (outAp) lines.push(T.money.departRow + ": " + homeLabel(state.depHome) + " → " + outAp.code + (per ? " (" + dayLabel(0) + ")" : ""));
        var rAp = airportOf(state.retAp, true);
        if (state.retOn && rAp) lines.push(T.money.returnRow + ": " + rAp.code + " → " + homeLabel(state.retHomeAp) + (per ? " (" + dayLabel(per.days - 1) + ")" : ""));
        lines.push("");
      } else {
        if (state.depStart && entryInfo) lines.push(T.money.departRow + ": " + state.depAirport + " → " + entryInfo.arr + " (" + hm(entryInfo.h) + ")", "");
        if (state.retHome && exitInfo) lines.push("");
      }
      state.planDays.forEach(function (ids, di) {
        var valid = ids.filter(function (id) { return byId[id]; });
        if (!valid.length) return;
        lines.push(((per && per.days === 1) ? T.planner.dayTripDay : T.planner.day + " " + (di + 1)) +
          " (" + (per ? dayLabel(di) : DOW[(dowBase + di) % 7]) + ")");
        var tokens = V2 ? dayTokens(di, valid)
                        : valid.map(function (id) { return { k: "stop", id: id, node: byId[id] }; });
        var prev = null, n = 0;
        tokens.forEach(function (tk) {
          var p = tk.node;
          if (!p) return;
          if (V2 && prev && hasCoords(prev) && hasCoords(p)) {
            var lp = legInfo(prev, p, di);
            if (lp) lines.push("     ↓ " + (lp.inter ? lp.from + " → " + lp.to + (lp.rail ? " · " + T.planner.rail + " " + lp.rail : "")
                                                    : T.map.trans[lp.mode] + " " + lp.mins + " " + T.map.min + " · " + distText(lp.km)));
          }
          if (hasCoords(p)) prev = p;   /* a stay without coordinates is named, not measured */
          if (tk.k === "stop") {
            n++;
            lines.push("  " + n + ". " + p.name + (p.price ? " — " + money(p.price) : ""));
          } else if (tk.k === "stay") {
            lines.push("  🏨 " + p.name + (nodeAddrText(p) ? " — " + nodeAddrText(p) : "") +
              " (" + stayRoleLabel(tk.role) + ")");
          } else if (tk.k === "ap") {
            lines.push("  ✈ " + p.name);
          }
        });
        lines.push("");
      });
      $("#planShareOut").value = lines.join("\n");
      copyText(lines.join("\n"));
      this.textContent = T.planner.copied;
    });
    $("#planClear").addEventListener("click", clearPlanAll);
    var prec = $("#planRec");
    if (prec) prec.addEventListener("click", recommendPlanOrder);
    paintPlanTools();
  }
  /* ------------------------------------------------------ stay form events
     The planner is rebuilt on every change, so these listen once on the host and
     work out which day and which control the tap belongs to. */
  function bindStay(host) {
    if (host.__stayBound) return;
    host.__stayBound = true;
    host.addEventListener("click", function (e) {
      var t = e.target, b;
      if (!t || !t.closest) return;
      if ((b = t.closest("[data-stay-edit]"))) {
        var di = parseInt(b.getAttribute("data-stay-edit"), 10) || 0;
        state.stayEdit = (state.stayEdit === di) ? null : di;
        renderPlan();
        var f = $("#stayName" + di);
        if (f && state.stayEdit === di) { try { f.focus(); } catch (err) {} }
        return;
      }
      if ((b = t.closest("[data-stay-clear]"))) { clearStay(parseInt(b.getAttribute("data-stay-clear"), 10) || 0); return; }
      if ((b = t.closest("[data-stay-copy]"))) { copyStay(parseInt(b.getAttribute("data-stay-copy"), 10) || 0); return; }
      if ((b = t.closest("[data-stay-cancel]"))) { state.stayEdit = null; renderPlan(); return; }
      if ((b = t.closest("[data-stay-take]"))) {
        var tk = b.getAttribute("data-stay-take"), rec = STAY_HIT[tk];
        if (rec) takeStay(parseInt(tk.split(":")[0], 10) || 0, rec);
        return;
      }
      if ((b = t.closest("[data-stay-forget]"))) {
        forgetSaved(b.getAttribute("data-stay-forget"));
        renderPlan();
        return;
      }
      if ((b = t.closest("[data-stay-lookup]"))) {
        stayLookup(parseInt(b.getAttribute("data-stay-lookup"), 10) || 0);
        return;
      }
      if ((b = t.closest("[data-stay-save]"))) {
        saveStayForm(parseInt(b.getAttribute("data-stay-save"), 10) || 0, b.closest("[data-stayform]"));
        return;
      }
    });
    host.addEventListener("keydown", function (e) {
      var t = e.target;
      if (!t || !t.classList || !t.classList.contains("stayq") || e.key !== "Enter") return;
      var form = t.closest("[data-stayform]");
      if (!form) return;
      e.preventDefault();
      stayLookup(parseInt(form.getAttribute("data-stayform"), 10) || 0);
    });
    host.addEventListener("input", function (e) {
      var t = e.target;
      if (!t || !t.classList) return;
      var form = t.closest && t.closest("[data-stayform]");
      if (!form) return;
      var di = parseInt(form.getAttribute("data-stayform"), 10) || 0;
      if (t.classList.contains("stayq")) {
        var list = $("#stayResults" + di);
        if (list) list.innerHTML = stayRowsHtml(di, t.value);
      } else if (t.classList.contains("stayaddr")) {
        /* a typed address is not a stay picked from the list any more */
        form.setAttribute("data-place-id", "");
      }
    });
    host.addEventListener("change", function (e) {
      var t = e.target;
      if (!t || !t.getAttribute || !t.getAttribute("data-stayroute")) return;
      var kind = t.getAttribute("data-stayroute");
      if (kind === "first") { state.day1Route = t.value === "stay" ? "stay" : "direct"; lsSet("day1Route", state.day1Route); }
      else { state.lastDayRoute = t.value === "stay" ? "stay" : "direct"; lsSet("lastDayRoute", state.lastDayRoute); }
      renderPlan();
      renderMap();
    });
  }
  function clearStay(di) {
    if (state.stays) delete state.stays[String(di)];
    state.stayEdit = null;
    saveStays();
    syncPlanViews();
    planNote(T.planner.stayCleared);
  }
  function copyStay(di) {
    var s = stayOf(di - 1);
    if (!s) return;
    state.stays[String(di)] = JSON.parse(JSON.stringify(s));
    saveStays();
    syncPlanViews();
    planNote(T.planner.stayCopied);
  }
  function saveStayForm(di, form) {
    var nameEl = form ? form.querySelector(".stayname") : null;
    var addrEl = form ? form.querySelector(".stayaddr") : null;
    var telEl = form ? form.querySelector(".staytel") : null;
    var name = nameEl ? String(nameEl.value || "").trim() : "";
    var addr = addrEl ? String(addrEl.value || "").trim() : "";
    var tel = telEl ? String(telEl.value || "").trim() : "";
    var pid = form ? (form.getAttribute("data-place-id") || "") : "";
    var msg = $("#stayMsg" + di);
    if (!name && !addr) { if (msg) msg.textContent = T.planner.stayNeed; return; }
    var prev = stayOf(di) || {};
    var rec = { name: name || addr, addr: addr, tel: tel, placeId: pid && byId[pid] ? pid : "" };
    if (rec.placeId) {
      var base = byId[rec.placeId];
      rec.city = base.city;
      finishStay(di, rec);
      return;
    }
    /* the same address as last time keeps the coordinates it already resolved to */
    var reuse = prev.lat != null && String(prev.addr || "") === addr && !pid;
    if (reuse) { rec.lat = prev.lat; rec.lon = prev.lon; rec.city = prev.city; finishStay(di, rec); return; }
    if (!addr) { finishStay(di, rec); return; }
    if (msg) msg.textContent = T.planner.stayGeo;
    var btn = form ? form.querySelector("[data-stay-save]") : null;
    if (btn) { btn.disabled = true; btn.setAttribute("aria-busy", "true"); }
    geocode(addr, function (hit) {
      if (hit) {
        rec.lat = hit.lat; rec.lon = hit.lon;
        rec.city = nearestCity(hit.lat, hit.lon);
        finishStay(di, rec);
      } else {
        finishStay(di, rec, T.planner.stayGeoNone);
      }
    });
  }
  function finishStay(di, rec, note) {
    if (!state.stays) state.stays = {};
    state.stays[String(di)] = rec;
    saveStays();
    /* 고른 숙소는 다음에 또 쓰도록 저장해 둔다 (좌표가 있는 것만) */
    if (rec && rec.lat != null && rec.lon != null) upsertSaved(rec);
    if (!note) state.stayEdit = null;
    syncPlanViews();
    if (note) {
      var m = $("#stayMsg" + di);
      if (m) m.textContent = note;
    } else {
      planNote(T.planner.staySaved);
    }
  }
  function HMath(mins) {
    var h = Math.floor(mins / 60), m = Math.round(mins % 60);
    return h ? h + (LANG === "en" ? "h " : "시간 ") + (m ? m + (LANG === "en" ? "m" : "분") : "") : m + (LANG === "en" ? "m" : "분");
  }
  function addToPlan(id) {
    /* a new stop joins the course on day 1, so the number it gets is the number it shows */
    if (planIds().indexOf(id) < 0) state.planDays[0].push(id);
    savePlan();
    if (!state.sel[id]) toggleSel(id); else renderMap();
    renderPlan(); paintPlannerCount(); paintSelBar(); paintPlanTools();
  }
  function paintPlannerCount() { var dc = $("#dayCount"); if (dc) dc.textContent = state.planDays.length + (LANG === "en" ? " d" : "일"); }
  /* the edit card above the course: transport, suggested order, and what just happened */
  function paintPlanTools() {
    paintTrans();
    var rec = $("#planRec");
    if (rec) rec.disabled = planIds().length < 3;
  }
  function removeFromPlan(id) {
    state.planDays = state.planDays.map(function (d) { return d.filter(function (x) { return x !== id; }); });
    savePlan(); renderPlan();
  }
  /* the draft keeps one list: a place that is on the course is also the picked one,
     so the map, the legs, the budget and tab 04 all say the same thing */
  function togglePlan(id) {
    if (planIds().indexOf(id) >= 0) {
      removeFromPlan(id);
      if (state.sel[id]) toggleSel(id);
    } else addToPlan(id);
    paintPlannerCount(); paintSelBar(); paintPlanTools();
  }
  /* every view of the course — ticket tab, planner, map pins, picked-place chips,
     legs and the budget — reads and writes state.planDays, and is repainted together */
  function syncPlanViews() {
    renderPlan(); renderMap(); renderSpots(); paintBudget();
    paintPlannerCount(); paintSelBar(); paintPlanTools();
    /* 날짜·일수·숙소가 바뀌면 맞춤 코스도 다시 골라야 한다 */
    var cl = $("#courseList");
    if (cl) cl.innerHTML = courseListHtml();
  }
  /* 동선 비우기 — the ticket tab, the planner and the map all read state.planDays,
     so one clear empties every one of them */
  function clearPlanAll() {
    var keep = Math.max(1, state.planDays.length);   /* the days stay, only the stops go */
    state.planDays = [];
    for (var i = 0; i < keep; i++) state.planDays.push([]);
    state.days = keep;
    state.sel = {}; state.order = []; state.legMode = {}; state.car = {};
    planUndo = null;
    savePlan();
    lsSet("sel", "{}"); lsSet("selOrder", ""); lsSet("legMode", "{}"); lsSet("dayCar", "{}");
    renderPlan(); renderMap(); renderSpots(); paintBudget();
    paintPlannerCount(); paintSelBar(); paintPlanTools();
    planNote("");
  }
  function planDayIndex(id) {
    for (var i = 0; i < state.planDays.length; i++) {
      if (state.planDays[i].indexOf(id) >= 0) return i;
    }
    return -1;
  }
  /* ▲ ▼ inside the day the place sits on */
  function movePlanItem(id, dir) {
    var di = planDayIndex(id);
    if (di < 0) return;
    var arr = state.planDays[di], i = arr.indexOf(id), j = i + dir;
    if (j < 0 || j >= arr.length) return;
    arr.splice(i, 1); arr.splice(j, 0, id);
    savePlan(); syncPlanViews();
  }
  /* 출발 장소 — the place picked becomes stop 1 of the whole course (day 1, first) */
  function setPlanStart(id) {
    var di = planDayIndex(id);
    if (di < 0) return;
    state.planDays.forEach(function (d) {
      var k = d.indexOf(id); if (k >= 0) d.splice(k, 1);
    });
    state.planDays[0].unshift(id);
    savePlan(); syncPlanViews();
    planNote(T.planner.planStartSet);
  }
  /* 추천 순서 — nearest neighbour, then 2-opt, from each day's first stop.
     The start the traveller set stays where it is; only the rest is reordered. */
  function planDistance(ids) {
    var km = 0;
    for (var i = 1; i < ids.length; i++) {
      var a = byId[ids[i - 1]], b = byId[ids[i]];
      if (a && b && a.lat != null && b.lat != null) km += haversine(a, b);
    }
    return km;
  }
  function nnOrder(list, startId) {
    var rest = list.filter(function (id) { return id !== startId; }), out = [startId];
    while (rest.length) {
      var c = byId[out[out.length - 1]], best = 0, bd = Infinity;
      rest.forEach(function (id, i) {
        var p = byId[id];
        if (!c || !p || c.lat == null || p.lat == null) return;
        var d = haversine(c, p);
        if (d < bd) { bd = d; best = i; }
      });
      out.push(rest.splice(best, 1)[0]);
    }
    return out;
  }
  function twoOpt(ids) {
    var out = ids.slice(), n = out.length, improved = true, guard = 0;
    var d = function (x, y) {
      var a = byId[x], b = byId[y];
      return (a && b && a.lat != null && b.lat != null) ? haversine(a, b) : 0;
    };
    while (improved && guard++ < 80) {
      improved = false;
      for (var i = 1; i < n - 1; i++) {
        for (var k = i + 1; k < n; k++) {
          var a = out[i - 1], b = out[i], c = out[k], e = out[k + 1];
          var before = d(a, b) + (e ? d(c, e) : 0);
          var after = d(a, c) + (e ? d(b, e) : 0);
          if (after + 1e-9 < before) {
            out = out.slice(0, i).concat(out.slice(i, k + 1).reverse(), out.slice(k + 1));
            improved = true;
          }
        }
      }
    }
    return out;
  }
  var planUndo = null;            /* the order before “추천 순서”, for 되돌리기 */
  function recommendPlanOrder() {
    if (planIds().length < 3) { planNote(T.planner.planRecNeed); return; }
    var before = planDistance(planIds());
    var next = state.planDays.map(function (day) {
      var valid = day.filter(function (id) { return byId[id]; });
      if (valid.length < 3) return day.slice();
      return twoOpt(nnOrder(valid, valid[0]));
    });
    planUndo = state.planDays.map(function (d) { return d.slice(); });
    state.planDays = next;
    savePlan(); syncPlanViews();
    var after = planDistance(planIds());
    planNote(T.planner.planRecDone(distText(before), distText(after)), true);
  }
  function undoPlanOrder() {
    if (!planUndo) return;
    state.planDays = planUndo.map(function (d) { return d.slice(); });
    planUndo = null;
    savePlan(); syncPlanViews();
    planNote(T.planner.planRecUndone);
  }
  function planNote(msg, undoable) {
    var n = $("#planMsg");
    if (!n) return;
    n.innerHTML = esc(msg) + (undoable && planUndo ? ' <button type="button" class="btn sm" id="planUndo">' + esc(T.planner.planUndo) + "</button>" : "");
    var u = $("#planUndo");
    if (u) u.addEventListener("click", undoPlanOrder);
  }
  /* the 이동수단 buttons live in both the planner and the map, and never disagree */
  function paintTrans() {
    $$("[data-trans]").forEach(function (b) {
      var on = b.getAttribute("data-trans") === state.trans;
      b.setAttribute("aria-pressed", on ? "true" : "false");
      b.classList.toggle("on", on);
    });
  }
  function transChips() {
    return ["transit", "walk", "drive"].map(function (k) {
      return '<button type="button" class="chip" data-trans="' + k + '" aria-pressed="' + (state.trans === k) + '">' +
        T.map.trans[k] + "</button>";
    }).join("");
  }
  function addPlanToSel() {
    planIds().forEach(function (id) {
      if (!state.sel[id]) { state.sel[id] = true; state.order.push(id); }
    });
    lsSet("sel", JSON.stringify(state.sel)); lsSet("selOrder", state.order.join(","));
  }
  function copyText(t) {
    /* in the app the clipboard API is refused, so fall back to a selected textarea
       and execCommand; the share box keeps the text either way for a long-press copy */
    var fallback = function () {
      var a = document.createElement("textarea");
      a.value = t; a.style.position = "fixed"; a.style.top = "0"; a.style.opacity = "0";
      document.body.appendChild(a); a.select();
      try { document.execCommand("copy"); } catch (e) {}
      a.remove();
    };
    if (!OFFLINE && navigator.clipboard && navigator.clipboard.writeText) {
      try { navigator.clipboard.writeText(t).then(function () {}, fallback); return; } catch (e) { fallback(); return; }
    }
    fallback();
  }

  /* ---------------------------------------------------------------- tab 5 */
  function mapPanel() {
    var hasMetro = !!metroData();
    return '<div class="card">' +
      (hasMetro ? '<div class="mtabs" role="tablist" aria-label="' + esc(T.metro.views) + '">' +
        '<button type="button" class="mtab' + (state.mview === "metro" ? "" : " on") + '" data-mview="route" role="tab" aria-selected="' +
          (state.mview === "metro" ? "false" : "true") + '">' + T.metro.tabRoute + "</button>" +
        '<button type="button" class="mtab' + (state.mview === "metro" ? " on" : "") + '" data-mview="metro" role="tab" aria-selected="' +
          (state.mview === "metro" ? "true" : "false") + '">' + T.metro.tabMetro + "</button>" +
      "</div>" : "") +
      '<div id="mvRouteTop"><div class="qscope" id="qScopeMap" role="group" aria-label="' + esc(T.places.scopeAria) + '"></div>' +
      '<div class="chips grouptabs mapgroups" id="mpGroups" role="group" aria-label="' + esc(T.places.groupAria) + '"></div>' +
      /* 01 장소 목록과 같은 필터 UI — 보기 기준(카테고리·지역·등급·계절·별점·이름순) + 세부 칩 */
      '<div class="browse map-browse" id="mpBrowse">' + browseRowHtml("mpViewChips") +
        '<p class="tiny browse-hint">' + esc(T.places.browseHint) + "</p>" +
        '<div class="browse-lists" id="mpFilterHost"></div></div>' +
      '<div class="metabar map-meta"><span id="mpSpotCount"></span></div>' +
      '<div class="chips" style="margin-bottom:8px">' +
        ["transit", "walk", "drive"].map(function (k) {
          return '<button type="button" class="chip" data-trans="' + k + '" aria-pressed="' + (state.trans === k) + '">' + T.map.trans[k] + "</button>";
        }).join("") +
        '<span style="flex:1"></span>' +
        '<button type="button" class="btn sm" id="mpMeBtn" aria-label="' + esc(T.map.meAria) + '">📍 ' + esc(T.map.me) + "</button>" +
        '<button type="button" class="btn sm" id="mpFit">' + T.map.fit + "</button>" +
        '<button type="button" class="btn sm" id="mpReset">' + T.map.reset + "</button>" +
      "</div>" +
      '<div class="chips" id="mpJumps" style="margin:0 0 8px"></div>' +
      '<div class="chips" id="mpDayChips" style="margin:0 0 8px"></div></div>' +
      (hasMetro ? '<div id="mvMetroTop"' + (state.mview === "metro" ? "" : " hidden") + '>' +
        '<div class="chips" id="mcCities" role="group" aria-label="' + esc(T.metro.city) + '"></div>' +
        '<div class="mlinebar"><span class="tiny" id="mcCount"></span><span style="flex:1"></span>' +
          '<button type="button" class="btn sm" id="mcMe" aria-label="' + esc(T.map.meAria) + '">📍 ' + esc(T.map.me) + "</button>" +
          '<button type="button" class="btn sm" id="mcFit">' + esc(T.metro.fit) + "</button>" +
          '<button type="button" class="btn sm" id="mcAll">' + esc(T.metro.all) + "</button>" +
          '<button type="button" class="btn sm" id="mcNone">' + esc(T.metro.none) + "</button></div>" +
        '<div class="mlines" id="mcLines" role="group" aria-label="' + esc(T.metro.lines) + '"></div>' +
        '<p class="tiny mc-note" id="mcNote"></p>' +
      "</div>" : "") +
      '<div class="maplayout"><div><div class="mpstage" id="mpStage">' +
        '<div id="mpInner" style="position:absolute;inset:0;transform-origin:0 0">' +
          '<img class="mp-img" id="mpImg" alt="" aria-hidden="true">' +
          '<svg id="mpSvg" viewBox="0 0 600 420" role="img" aria-label="' + esc(T.map.pins) + '"><g id="mpWorld"></g></svg>' +
        "</div>" +
        '<div class="mpzoom"><button type="button" id="mpIn" aria-label="' + esc(T.map.zoomIn) + '">＋</button>' +
        '<button type="button" id="mpOut" aria-label="' + esc(T.map.zoomOut) + '">−</button></div>' +
      "</div>" +
      '<p class="mp-me-msg" id="mpMeMsg" role="status" aria-live="polite"></p>' +
      '<div class="meroute" id="mpMeRoute" hidden></div>' +
      '<p class="mp-credit">' + esc(T.foot.line2) + "</p>" +
      (hasMetro ? '<p class="mp-credit">' + esc(T.metro.src) + "</p>" : "") + "</div>" +
      '<div id="mvSide"' + (state.mview === "metro" ? " hidden" : "") + '><h4 style="margin:0 0 5px;font-size:12.5px">' + T.map.chips + "</h4>" +
        '<div class="spotlist" id="mpChips"></div>' +
        '<h4 style="margin:14px 0 5px;font-size:12.5px">' + T.map.legs + "</h4>" +
        '<div id="mpLegs"></div>' +
        '<div class="chips" style="margin-top:7px">' +
          '<button type="button" class="btn sm" id="mpRec">' + esc(T.map.recBtn) + "</button>" +
          '<button type="button" class="btn sm" id="mpOrder">' + esc(T.map.orderBtn) + "</button>" +
        "</div>" +
        '<div id="mapLinks"></div>' +
        '<div class="legend" id="mapLegend">' + groups().map(function (g) {
          return '<span><i style="background:' + groupColor(g.key) + '"></i>' + esc(g.name) + "</span>";
        }).join("") + "</div>" +
      "</div></div></div>";
  }

  var mpView = { scale: 1, tx: 0, ty: 0 };
  var mpBounds = null;
  var mpViewport = null;          /* null = fit every selected region */
  var mpProj = null;              /* the linear projection the drawn map uses */

  function padBounds(list, frac) {
    var lat0 = Math.min.apply(null, list.map(function (p) { return p.lat; }));
    var lat1 = Math.max.apply(null, list.map(function (p) { return p.lat; }));
    var lon0 = Math.min.apply(null, list.map(function (p) { return p.lon; }));
    var lon1 = Math.max.apply(null, list.map(function (p) { return p.lon; }));
    /* 여백은 보는 범위의 비율 — 날 하나만 볼 때는 넓게 둬 핀이 화면 가장자리의
       ＋/－·통역기 단추 밑에 깔리지 않게 한다 (동만 님 요청 2026-12-17) */
    var f = frac == null ? 0.12 : frac;
    var padX = Math.max(0.02, (lon1 - lon0) * f), padY = Math.max(0.02, (lat1 - lat0) * f);
    return { lat0: lat0 - padY, lat1: lat1 + padY, lon0: lon0 - padX, lon1: lon1 + padX };
  }
  function jumpToCity(k) {
    var list = D.places.filter(function (p) { return p.city === k && p.lat && p.lon; });
    if (!list.length) return;
    mpViewport = padBounds(list);
    mpViewport.city = k;
    mpView = { scale: 1, tx: 0, ty: 0 };
    renderMap(true);
  }
  function fitAll() {
    mpViewport = null;
    mpView = { scale: 1, tx: 0, ty: 0 };
    renderMap(true);
  }

  /* ------------------------------------------------------ my location (blue dot) */
  /* Where the user is, held only in this page's memory; nothing is saved. The
     real OSM tiles and every pin are WGS84 (the GCJ-02 data was corrected to
     WGS84 on 2026-12-10), so the browser's own coordinates go on the map as they
     are, with no datum shift. */
  var me = null;                  /* { lat, lon, acc } */
  var meDestId = null;            /* 내 위치에서 갈 목적지 — 동선 번호 핀 중 고른 곳(없으면 1번) */

  function meMsg(t) {
    var el = $("#mpMeMsg");
    if (el) el.textContent = t || "";
  }
  /* ------------------------------------------------ my location → destination (v2.17.0)
     내 위치를 잡았을 때 "지금 여기서 동선의 첫 목적지(또는 고른 목적지)까지"를 잰다.
     동선 핀과 같은 번호·순서(일자별 보기면 그 날의 핀)를 쓰고, 담은 곳이 없으면 숙소·공항 같은
     동선 노드를 쓴다. 거리는 직선거리(haversine), 시간은 앱이 구간마다 쓰는 legTime 어림식 그대로다. */
  function meNode() {
    if (!me || !isFinite(me.lat) || !isFinite(me.lon)) return null;
    return { id: "__me__", virtual: true, name: T.map.me, lat: me.lat, lon: me.lon };
  }
  function meTargetList() {
    var out = [], seen = {};
    var push = function (n, no) {
      if (!n || !hasCoords(n) || seen[n.id]) return;
      seen[n.id] = 1;
      out.push({ id: n.id, no: no || 0, node: n });
    };
    var ids = (V2 && state.mapDay >= 0 && state.planDays[state.mapDay]) ? state.planDays[state.mapDay] : routeIds();
    (ids || []).forEach(function (id, i) { if (byId[id]) push(byId[id], i + 1); });
    if (!out.length) routeNodes().forEach(function (n) { push(n, 0); });
    return out;
  }
  function meTarget() {
    var list = meTargetList();
    if (!list.length) return null;
    for (var i = 0; i < list.length; i++) if (list[i].id === meDestId) return list[i];
    return list[0];
  }
  function meTargetLabel(it) { return (it.no ? it.no + ". " : "") + (it.node.name || ""); }
  function meRouteInfo() {
    if (!me) return null;
    var t = meTarget();
    if (!t) return null;
    return { target: t, km: haversine(me, t.node) };
  }
  function meRouteBounds() {
    var pts = [{ lat: me.lat, lon: me.lon }];
    var t = meTarget();
    if (t) pts.push({ lat: t.node.lat, lon: t.node.lon });
    var la0 = Math.min.apply(null, pts.map(function (p) { return p.lat; }));
    var la1 = Math.max.apply(null, pts.map(function (p) { return p.lat; }));
    var lo0 = Math.min.apply(null, pts.map(function (p) { return p.lon; }));
    var lo1 = Math.max.apply(null, pts.map(function (p) { return p.lon; }));
    /* 여백은 두 점 사이 간격의 25% 쯤 — padBounds 의 최소 0.02°(약 2km)는 1km 짝에 너무 넓어
       도시 전체가 보이므로 여기서는 작게(0.004°, 약 400m) 둔다 */
    var dLat = Math.max(0.004, (la1 - la0) * 0.25), dLon = Math.max(0.004, (lo1 - lo0) * 0.25);
    return { lat0: la0 - dLat, lat1: la1 + dLat, lon0: lo0 - dLon, lon1: lo1 + dLon, city: null };
  }
  /* 점선 — 코스의 빨간 점선(stroke-dasharray 6 5)과 달리 파랑(#1f6feb) 촘촘한 점선으로 그린다 */
  function meLineSvg(project) {
    var info = meRouteInfo();
    if (!info) return "";
    var b = info.target.node;
    if (haversine(me, b) * 1000 < 15) return "";      /* 이미 그 자리면 그을 선이 없다 */
    var pts = project(me.lat, me.lon) + " " + project(b.lat, b.lon);
    return '<polyline id="mpMeLineBg" points="' + pts + '" fill="none" stroke="#fff" stroke-width="5" stroke-linecap="round" opacity=".7"/>' +
      '<polyline id="mpMeLine" class="meroute-line" data-dir="me" points="' + pts + '" fill="none" stroke="#1f6feb" stroke-width="2.6" stroke-dasharray="2 7" stroke-linecap="round" opacity=".95"/>';
  }
  /* 목적지 데이터에 적힌 가장 가까운 지하철·전차역 — 앱이 가진 노선도 데이터(METRO_DATA)를 그대로 쓴다.
     그 도시의 노선 데이터가 없거나 800m 보다 멀면 아무것도 말하지 않는다(지어내지 않는다). */
  function nearestMetroStop(p, maxM) {
    if (!p || !hasCoords(p)) return null;
    var d = metroData();
    var city = d && d.cities ? d.cities[p.city] : null;
    if (!city || !city.stops || !city.stops.length) return null;
    var best = null, bd = Infinity;
    city.stops.forEach(function (st) {
      if (!st.ll) return;
      var m = haversine(p, { lat: st.ll[0], lon: st.ll[1] }) * 1000;
      if (m < bd) { bd = m; best = st; }
    });
    if (!best || bd > (maxM || 800)) return null;
    var lines = (best.l || []).map(function (li) {
      var ln = city.lines[li];
      return (ln && ln.nm) ? ((LANG === "en" ? (ln.nm.en || ln.nm.ko) : ln.nm.ko) || "") : "";
    }).filter(Boolean);
    return { name: LANG === "en" ? (best.e || best.n) : (best.k || best.n), lines: lines, m: bd };
  }
  function paintMeRoute() {
    var el = $("#mpMeRoute");
    if (!el) return;
    if (!me || state.mview === "metro") { el.hidden = true; el.innerHTML = ""; return; }
    el.hidden = false;
    var list = meTargetList(), t = meTarget();
    if (!t) { el.innerHTML = '<p class="mer-note">' + esc(T.map.mrNoTarget) + "</p>"; return; }
    var node = t.node, km = haversine(me, node), from = meNode();
    var head = list.length > 1
      ? '<select id="mpMeDest" class="mer-sel" aria-label="' + esc(T.map.mrDestAria) + '">' + list.map(function (it) {
          return '<option value="' + esc(it.id) + '"' + (it.id === t.id ? " selected" : "") + ">" + esc(meTargetLabel(it)) + "</option>";
        }).join("") + "</select>"
      : "<b>" + esc(meTargetLabel(t)) + "</b>";
    var eta;
    if (km <= 40) {
      eta = '<p class="mer-d"><span class="mer-k">' + esc(T.map.mrStraight) + "</span> <b>" + esc(distText(km)) + "</b> · " +
        '<span class="mer-k">' + esc(T.map.mrEta) + "</span> " + DIR_MODES.map(function (k) {
          return '<span class="mer-eta" data-eta="' + k + '">' + DIR_ICON[k] + " " + esc(T.map.mrApprox(HMath(legTime(km, k)))) + "</span>";
        }).join(" · ") + "</p>" +
        '<p class="mer-note">' + esc(T.map.mrEtaNote) + "</p>";
    } else {
      eta = '<p class="mer-d"><span class="mer-k">' + esc(T.map.mrStraight) + "</span> <b>" + esc(distText(km)) + "</b></p>" +
        '<p class="mer-note">' + esc(T.map.mrFarNote) + "</p>";
    }
    var near = "";
    if (node.access) near += '<p class="mer-n mer-near"><span class="mer-k">🚏 ' + esc(T.map.mrNear) + "</span> " + esc(node.access) + "</p>";
    var st = nearestMetroStop(node, 800);
    if (st) near += '<p class="mer-n mer-metro"><span class="mer-k">🚇 ' + esc(T.map.mrMetro) + "</span> " + esc(st.name) +
      (st.lines.length ? " (" + esc(st.lines.join("·")) + ")" : "") + " · " + esc(T.map.mrFromDest(distText(st.m / 1000))) + "</p>";
    el.innerHTML = '<p class="mer-h"><span aria-hidden="true">📍</span> ' + esc(T.map.mrFrom) + " " + head + "</p>" + eta + near +
      '<div class="mer-links">' + dirChipsHtml(from, node) + "</div>";
    var sel = $("#mpMeDest");
    if (sel) sel.addEventListener("change", function () { meDestId = sel.value; fitMeRoute(); });
  }
  /* 목적지를 바꾸면 내 위치와 그 목적지가 함께 보이도록 다시 맞춘다 */
  function fitMeRoute() {
    if (!me) return;
    var t = meTarget();
    var d = t ? haversine(me, t.node) : 0;
    mpViewport = (t && d > 0.05 && d <= 80) ? meRouteBounds() : locViewport(me.lat, me.lon);
    mpView = { scale: 1, tx: 0, ty: 0 };
    renderMap(true);
    paintMeRoute();
  }
  /* zoom-15 box around one point: the drawn map (mini-app, blocked network) has
     fixed bounds, so going to a location means handing it new bounds */
  function locViewport(lat, lon) {
    var mpp = 156543.03392 * Math.cos(lat * Math.PI / 180) / Math.pow(2, 15);
    var halfH = 210 * mpp, halfW = 300 * mpp;          /* the stage is 600 × 420 */
    var dLat = halfH / 110574, dLon = halfW / (111320 * Math.cos(lat * Math.PI / 180));
    return { lat0: lat - dLat, lat1: lat + dLat, lon0: lon - dLon, lon1: lon + dLon, city: null };
  }
  function meDot() {
    var stage = $("#mpStage");
    if (!stage || !me) return null;
    var dot = $("#mpMeDot");
    if (!dot) {
      dot = document.createElement("div");
      dot.className = "me-pin"; dot.id = "mpMeDot"; dot.setAttribute("aria-hidden", "true");
      dot.innerHTML = '<i class="me-halo"></i><i class="me-core"></i>';
      stage.appendChild(dot);
    }
    return dot;
  }
  /* the dot rides the same coordinates as the pins: with tiles the pixel Leaflet
     gives, on the drawn map the same projection and transform the pins use */
  function placeMe() {
    var stage = $("#mpStage");
    if (!me || !stage) return;
    var dot = meDot();
    if (!dot) return;
    if (mapLive()) {
      var q = window.MPT.map.latLngToContainerPoint([me.lat, me.lon]);
      dot.style.left = q.x.toFixed(1) + "px";
      dot.style.top = q.y.toFixed(1) + "px";
      return;
    }
    if (!mpProj || !mpBounds) return;
    var sc = mpView.scale || 1;
    var svg = $("#mpSvg");
    var sr = svg ? svg.getBoundingClientRect() : null;
    var w = sr && sr.width ? sr.width / sc : stage.clientWidth;
    var h = sr && sr.height ? sr.height / sc : stage.clientHeight;
    if (w < 2 || h < 2) return;
    dot.style.left = (mpProj.X(me.lon) / mpProj.W * w * sc + mpView.tx).toFixed(1) + "px";
    dot.style.top = (mpProj.Y(me.lat) / mpProj.H * h * sc + mpView.ty).toFixed(1) + "px";
  }
  function gotMe(lat, lon, acc) {
    me = { lat: lat, lon: lon, acc: acc || 0 };
    meDestId = null;                    /* 새 위치 — 목적지는 기본(1번)부터 */
    var t = meTarget();
    var d = t ? haversine(me, t.node) : 0;
    /* 목적지가 350m 밖(같은 자리가 아니고) 80km 안이면 내 위치와 목적지가 함께 보이게 맞춘다.
       같은 자리면 늘 하던 대로 내 위치를 가운데 두고 걸을 만한 줌(15)으로 둔다. */
    mpViewport = (t && d > 0.35 && d <= 80) ? meRouteBounds() : locViewport(lat, lon);
    mpView = { scale: 1, tx: 0, ty: 0 };
    renderMap(true);
    placeMe();
    meMsg(T.map.meDone(acc ? Math.round(acc) : 0));
    paintMeRoute();
  }
  function findMe() {
    var btn = $("#mpMeBtn");
    var geo = navigator.geolocation;
    if (!geo || !geo.getCurrentPosition) { meMsg(T.map.meUnsupported); return; }
    meMsg(T.map.meLocating);
    if (btn) { btn.disabled = true; btn.setAttribute("aria-busy", "true"); }
    var done = function () { if (btn) { btn.disabled = false; btn.removeAttribute("aria-busy"); } };
    try {
      geo.getCurrentPosition(function (pos) {
        done();
        var c = (pos && pos.coords) || {};
        var lat = Number(c.latitude), lon = Number(c.longitude);
        if (!isFinite(lat) || !isFinite(lon) || (lat === 0 && lon === 0)) { meMsg(T.map.meFailed); return; }
        gotMe(lat, lon, c.accuracy);
      }, function (err) {
        done();
        var code = err && err.code;
        meMsg(code === 1 ? T.map.meDenied : code === 2 ? T.map.meUnavailable : T.map.meFailed);
      }, { enableHighAccuracy: true, timeout: 12000, maximumAge: 20000 });
    } catch (e) { done(); meMsg(T.map.meUnavailable); }
  }

  /* 동선의 가상 노드(✈ 공항 · 🏨 숙소) — 동선 지도와 지하철 노선도 둘 다에 선다.
     노선도에서도 같은 좌표계(노선도의 투영·확대·이동)로 다시 자리를 잡도록 한곳에서 만든다. */
  function virtualRouteNodes() {
    var out = [], seen = {};
    routeNodes().forEach(function (p) {
      if (!p || !p.virtual || !hasCoords(p) || seen[p.id]) return;
      seen[p.id] = 1;
      out.push(p);
    });
    return out;
  }
  function paintVPins(stage) {
    if (!stage) return;
    $$(".vpin", stage).forEach(function (p) { p.remove(); });
    virtualRouteNodes().forEach(function (p) {
      var d = document.createElement("div");
      d.className = "vpin " + (p.kind === "ap" ? "ap" : "stay");
      d.setAttribute("data-node", p.id);
      d.setAttribute("aria-hidden", "true");
      d.title = p.name;
      d.textContent = p.kind === "ap" ? "✈" : "🏨";
      stage.appendChild(d);
    });
  }

  function renderMap(force) {
    if (state.mview === "metro") { renderMetro(force); return; }
    var stage = $("#mpStage");
    if (!stage) return;
    paintQScope();
    if (state.mapDay >= state.planDays.length) state.mapDay = -1;   /* 일수가 줄었다 */
    /* 지역(위 지역 바)과 필터(상위 카테고리·세부 카테고리·지역·등급·계절·별점·검색)에 맞는 곳만 — 04 장소 목록과 같은 규칙 */
    var list = state.places.filter(function (p) { return p.lat && p.lon && matches(p); });
    var cnt = $("#mpSpotCount");
    if (cnt) cnt.innerHTML = '<b>' + list.length + '</b> / ' + state.places.length + (LANG === "en" ? " places" : "곳");
    if (!list.length) {
      $$(".pin", stage).forEach(function (p) { p.remove(); });
      $$(".vpin", stage).forEach(function (p) { p.remove(); });
      var em0 = $("#mpEmpty");
      if (!em0) {
        em0 = document.createElement("div");
        em0.id = "mpEmpty"; em0.className = "mp-empty"; em0.setAttribute("role", "status");
        stage.appendChild(em0);
      }
      var otherFlt = state.cat !== "all" || state.area !== "all" || state.grade !== "all" ||
        state.season !== "all" || !!state.rateMin || !!scopeQ();
      em0.innerHTML = '<span class="emic" aria-hidden="true">🗺️</span><b>' +
        esc(otherFlt ? T.map.filterEmpty : T.map.groupEmpty(groupName(state.group))) +
        "</b><span>" + esc(T.map.groupEmptyHint) + "</span>";
      var ch0 = $("#mpChips"); if (ch0) ch0.innerHTML = "";
      renderLegs();
      paintGroupUI();
      paintMeRoute();
      return;
    }
    var order = routeIds();
    var nodeSeq = routeNodes();
    var sel = order.map(function (id) { return byId[id]; }).filter(Boolean)
      .filter(function (p) { return p.lat && p.lon; });
    var vsel = [], seenV = {};
    nodeSeq.forEach(function (p) {
      if (!p || !p.virtual || !hasCoords(p) || seenV[p.id]) return;
      seenV[p.id] = 1;
      vsel.push(p);
    });
    var vb;
    if (state.mapDay >= 0 && nodeSeq.length) vb = padBounds(nodeSeq, 0.3);   /* 그 날만 크게 — 핀이 단추 밑에 깔리지 않게 여백을 넓게 */
    else if (mpViewport) vb = mpViewport;
    else if (sel.length === 1 && vsel.length) vb = padBounds(list.concat(sel, vsel));
    else if (sel.length === 1) vb = padBounds(list.concat(sel));
    else if (!sel.length && vsel.length) vb = padBounds(list.concat(vsel));   /* 담은 곳 0곳 — 숙소·공항이 들어오게 */
    else vb = padBounds(list);
    /* v2.15.0 — 정적 지도가 화면을 꽉 채우게: 고른 그림이 보이는 범위를 다 덮지 못하면(예: 새로 추가된
       북쪽 핀 때문에 여백이 그림 밖으로 나가는 경우) 핀을 모두 감싸는 가장 좁은 그림을 고르고
       보이는 범위를 그 그림 안쪽으로 맞춘다. 그러면 위·아래·좌·우 빈 회색 띠가 생기지 않는다. */
    var needNodes = list.slice();
    if (state.mapDay >= 0 && nodeSeq.length) needNodes = needNodes.concat(nodeSeq);
    else { needNodes = needNodes.concat(sel); needNodes = needNodes.concat(vsel); }
    var pool = mapImagePool();
    var tight = pickImageCoveringNodes(pool, needNodes);
    if (tight) {
      /* 핀을 모두 감싸는 가장 좁은 그림 안으로 보이는 범위를 맞춘다 — 이미 범위가 그림 안이면 그대로 */
      vb = { lat0: Math.max(vb.lat0, tight.lat0), lat1: Math.min(vb.lat1, tight.lat1),
             lon0: Math.max(vb.lon0, tight.lon0), lon1: Math.min(vb.lon1, tight.lon1),
             city: vb.city || null };
    }
    var lat0 = vb.lat0, lat1 = vb.lat1, lon0 = vb.lon0, lon1 = vb.lon1;
    mpBounds = { lat0: lat0, lat1: lat1, lon0: lon0, lon1: lon1, city: vb.city || null };
    var W = 600, H = 420;
    var merc = function (lat) { return Math.log(Math.tan(Math.PI / 4 + lat * Math.PI / 360)); };
    var mx0 = merc(lat1), mx1 = merc(lat0);
    var X = function (lon) { return (lon - lon0) / (lon1 - lon0) * W; };
    var Y = function (lat) { return (mx0 - merc(lat)) / (mx0 - mx1) * H; };
    mpProj = { W: W, H: H, X: X, Y: Y };   /* the drawn map's own projection */
    /* pins for every selected region */
    $$(".pin", stage).forEach(function (p) { p.remove(); });
    /* 일자별 보기: 그 날의 담은 곳만 1·2·3 으로 번호를 달고, 나머지는 번호 없이 남긴다 */
    var numOf = {};
    if (V2 && state.mapDay >= 0 && state.planDays[state.mapDay]) {
      state.planDays[state.mapDay].forEach(function (id, i) { if (byId[id]) numOf[id] = i + 1; });
    } else {
      order.forEach(function (id, i) { numOf[id] = i + 1; });
    }
    list.forEach(function (p) {
      var b = document.createElement("button");
      var no = numOf[p.id] || 0;
      b.type = "button";
      b.className = "pin" + (no ? "" : " unnumbered");
      b.setAttribute("data-grade", p.grade || 3);
      b.setAttribute("data-group", p.group || "spot");
      b.setAttribute("data-cat", p.cat || "");
      b.setAttribute("data-pin", p.id);
      b.setAttribute("aria-pressed", no ? "true" : "false");
      b.setAttribute("aria-label", p.name);
      b.textContent = no ? String(no) : "";
      /* 지도 핀은 세부내용만 연다 — 동선 추가는 세부 팝업의 ‘＋ 동선에 담기’ 버튼에서만
         (2026-12-31 v2.12.1, #36353: 세부내용 보려고 누르면 선택되던 현상) */
      b.addEventListener("click", function (e) {
        e.stopPropagation();   /* 핀의 data-cat·data-grade 를 문서 클릭 처리(필터 칩)가 다시 읽지 않게 */
        openPlace(p.id);
      });
      stage.appendChild(b);
    });
    /* the airport and the stays of the course: their own pins, outside the numbering */
    paintVPins(stage);
    /* 그날 세울 것이 하나도 없을 때 — 빈 지도 대신 이유를 말한다 */
    var emCard = $("#mpEmpty");
    if (V2 && state.mapDay >= 0 && !nodeSeq.length) {
      if (!emCard) {
        emCard = document.createElement("div");
        emCard.id = "mpEmpty";
        emCard.className = "mp-empty";
        emCard.setAttribute("role", "status");
        stage.appendChild(emCard);
      }
      emCard.innerHTML = '<span class="emic" aria-hidden="true">🗺️</span>' + "<b>" + esc(T.map.dayEmpty) +
        "</b><span>" + esc(T.map.dayEmptyHint) + "</span>";
    } else if (emCard) emCard.remove();
    /* 일자별 동선 고르기 — 전체 · 1일차 · 2일차 …  일정이 있으면 숙소·담은 곳이 없어도 늘 보여 준다
       (동만 님 요청 2026-12-17: "호텔이 등록이 안되도 일정 버튼은 보이도록 해줘") */
    var dchips = $("#mpDayChips");
    if (dchips) {
      if (!V2 || !state.planDays.length) dchips.innerHTML = "";
      else dchips.innerHTML = '<span class="tiny" style="flex:none">' + esc(T.map.dayFilter) + "</span>" +
        '<button type="button" class="chip" data-mapday="-1" aria-pressed="' + (state.mapDay < 0) + '">' +
          esc(T.map.allDays) + "</button>" +
        state.planDays.map(function (ids, di) {
          return '<button type="button" class="chip" data-mapday="' + di + '" aria-pressed="' +
            (state.mapDay === di) + '">' + esc(T.map.dayN(di)) + "</button>";
        }).join("");
    }
    /* quick jumps: whole selection, then each city */
    var jumps = $("#mpJumps");
    if (jumps) {
      jumps.innerHTML = '<span class="tiny" style="flex:none">' + T.jump + "</span>" +
        '<button type="button" class="chip" id="mpJumpAll" aria-pressed="' + (mpViewport ? "false" : "true") + '">' + T.allCities + "</button>" +
        D.cities.filter(function (c) { return state.cities.indexOf(c.key) >= 0; }).map(function (c) {
          return '<button type="button" class="chip" data-jump="' + c.key + '" aria-pressed="' +
            (mpViewport && mpViewport.city === c.key ? "true" : "false") + '">' + esc(c.chip) + "</button>";
        }).join("");
      var jAll = $("#mpJumpAll");
      if (jAll) jAll.addEventListener("click", fitAll);
      $$("[data-jump]", jumps).forEach(function (b) {
        b.addEventListener("click", function () { jumpToCity(b.getAttribute("data-jump")); });
      });
    }
    var chips = $("#mpChips");
    if (chips) {
      /* 지도 밖에서 고르기 — 선택된(동선에 담긴) 칩을 항상 맨 앞쪽에 동선 순서대로, 그 뒤에
         미선택 칩을 기존 순서(가나다/abc)대로. 선택·해제 때마다 즉시 재정렬된다(v2.15.0). */
      var onRoute = planIds();            /* the same list the pins, legs and ticket tab use */
      var chipIdx = function (p) { return V2 ? onRoute.indexOf(p.id) : state.order.indexOf(p.id); };
      var byName = function (a, b) {
        return sortName(a).localeCompare(sortName(b), LOCALE, { numeric: true, sensitivity: "base" }) ||
          String(a.local || "").localeCompare(String(b.local || ""));
      };
      var ordered = state.places.filter(matches).slice().sort(function (a, b) {
        var ia = chipIdx(a), ib = chipIdx(b);
        var oa = ia >= 0 ? 0 : 1, ob = ib >= 0 ? 0 : 1;
        if (oa !== ob) return oa - ob;
        if (oa === 0) return ia - ib;
        return byName(a, b);
      });
      chips.innerHTML = ordered.map(function (p) {
        var idx = chipIdx(p);
        var on = idx >= 0;
        return '<button type="button" class="chip' + (on ? " on" : "") + '" data-pin-chip="' + esc(p.id) + '" aria-pressed="' + (on ? "true" : "false") + '">' +
          (on ? '<b class="ord">' + (idx + 1) + "</b> " : "") +
          (state.cities.length > 1 ? '<span class="tiny">' + esc(cityName(p.city)) + "</span> " : "") + esc(p.name) + namePh(p) + statusBadge(p) + "</button>";
      }).join("");
    }
    renderLegs();
    renderLinks();
    applyTransform();
    if (window.MPT) window.MPT.show(mpBounds, !!force);
    paintWorld();
    paintGroupUI();
    placePins();
    paintMeRoute();
  }

  /* real OSM tiles are on screen: Leaflet is loaded and a tile has arrived */
  function mapLive() {
    return !!(window.MPT && window.MPT.map && document.documentElement.classList.contains("map-live"));
  }
  /* the stops of the dotted route, in the order they were picked */
  function routePoints() {
    /* the line follows the whole route: airport, stays and stops in the order they run */
    return routeNodes();
  }

  /* Draw the drawn map: background, grid, dotted route, and the baked picture of
     the region. With real tiles the drawn map is not shown any more (CSS hides it),
     so only the route is kept — and it is drawn in the pixels of the Leaflet
     container, which is what keeps it on the road under it. */
  function paintWorld() {
    if (state.mview === "metro") { paintMetro(); return; }
    var svg = $("#mpSvg"), world = $("#mpWorld");
    if (!svg || !world || !mpProj) return;
    var pts = routePoints();
    if (mapLive()) {
      var m = window.MPT.map, size = m.getSize();
      svg.setAttribute("viewBox", "0 0 " + size.x + " " + size.y);
      svg.setAttribute("preserveAspectRatio", "none");
      /* the road map is busy, so the dotted route gets a pale under-stroke to be
         readable over tiles of any colour */
      var line = pts.length >= 2 ? pts.map(function (p) {
        var q = m.latLngToContainerPoint([p.lat, p.lon]);
        return q.x.toFixed(1) + "," + q.y.toFixed(1);
      }).join(" ") : "";
      /* 차량 노선(실제 도로)은 점선 동선보다 먼저 그린다 — 점선은 늘 마지막 줄 */
      var roads = drivePolylines(function (lat, lon) {
        var q = m.latLngToContainerPoint([lat, lon]);
        return q.x.toFixed(1) + "," + q.y.toFixed(1);
      });
      /* 내 위치 → 목적지 점선(v2.17.0)은 코스 점선 뒤에 그린다 — 내 위치를 잡았을 때만 있다 */
      var meLine = meLineSvg(function (lat, lon) {
        var q = m.latLngToContainerPoint([lat, lon]);
        return q.x.toFixed(1) + "," + q.y.toFixed(1);
      });
      world.innerHTML = roads + (line ? '<polyline points="' + line + '" fill="none" stroke="#fff" stroke-width="5.4" stroke-linejoin="round" stroke-linecap="round" opacity=".75"/>' +
        '<polyline points="' + line + '" fill="none" stroke="var(--red2)" stroke-width="2.8" stroke-dasharray="8 7" stroke-linecap="round" opacity=".95"/>' : "") + meLine;
      return;
    }
    var W = mpProj.W, H = mpProj.H, X = mpProj.X, Y = mpProj.Y;
    svg.setAttribute("viewBox", "0 0 " + W + " " + H);
    svg.removeAttribute("preserveAspectRatio");
    var grid = "";
    for (var gx = 0; gx <= 6; gx++) grid += '<line x1="' + (gx * W / 6) + '" y1="0" x2="' + (gx * W / 6) + '" y2="' + H + '" stroke="rgba(60,80,80,.13)"/>';
    for (var gy = 0; gy <= 4; gy++) grid += '<line x1="0" y1="' + (gy * H / 4) + '" x2="' + W + '" y2="' + (gy * H / 4) + '" stroke="rgba(60,80,80,.13)"/>';
    var route = "";
    if (pts.length >= 2) {
      route = '<polyline points="' + pts.map(function (p) { return X(p.lon) + "," + Y(p.lat); }).join(" ") +
        '" fill="none" stroke="var(--red2)" stroke-width="2.2" stroke-dasharray="6 5" opacity=".85"/>';
    }
    /* 차량 노선도 도면 모드에서 같은 투영으로 그린다 */
    var drawnRoads = drivePolylines(function (lat, lon) { return X(lon) + "," + Y(lat); });
    /* 내 위치 → 목적지 점선(v2.17.0) — 같은 투영, 코스 점선과 다른 색·대시 */
    var meLineDrawn = meLineSvg(function (lat, lon) { return X(lon) + "," + Y(lat); });
    world.innerHTML = '<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="rgba(210,226,224,.55)"/>' + grid + drawnRoads + route + meLineDrawn;
    /* static picture: the region we are looking at, when one exists for it */
    var img = $("#mpImg");
    var pick = pickMapImage();
    if (pick) {
      img.src = pick.file;
      img.style.objectFit = "fill";
      var r = { x0: X(pick.lon0), x1: X(pick.lon1), y0: Y(pick.lat1), y1: Y(pick.lat0) };
      img.style.inset = "auto";
      img.style.left = (r.x0 / W * 100) + "%";
      img.style.top = (r.y0 / H * 100) + "%";
      img.style.width = ((r.x1 - r.x0) / W * 100) + "%";
      img.style.height = ((r.y1 - r.y0) / H * 100) + "%";
    } else {
      img.removeAttribute("src");
    }
  }

  /* Put every pin on its place. With tiles: the pixel Leaflet gives for that
     lat/lon, so a drag, a pinch or a zoom moves the pin together with the road.
     Drawn map: the same projection the picture uses, moved and scaled by the
     drag/zoom of the drawn map — so the background and the pins move as one. */
  function placePins() {
    var stage = $("#mpStage");
    if (!stage) return;
    placeMe();                 /* the blue dot follows the map with the pins */
    /* place pins and the airport/stay pins (two different markers, same coordinates).
       지하철 노선도에서는 동선의 번호 핀(.pin)은 숨기고 ✈·🏨(.vpin)만 노선도의
       좌표계(Leaflet 픽셀 또는 도면 투영 + 확대·이동)를 따라 자리를 잡는다. */
    var pins = $$(state.mview === "metro" ? ".vpin" : ".pin, .vpin", stage);
    if (!pins.length) return;
    var nodeOfPin = function (b) {
      var id = b.getAttribute("data-pin");
      return id ? byId[id] : nodeOf(b.getAttribute("data-node"));
    };
    if (mapLive()) {
      var m = window.MPT.map;
      pins.forEach(function (b) {
        var p = nodeOfPin(b);
        if (!p || p.lat == null || p.lon == null) return;
        var q = m.latLngToContainerPoint([p.lat, p.lon]);
        b.style.left = q.x.toFixed(1) + "px";
        b.style.top = q.y.toFixed(1) + "px";
      });
      return;
    }
    if (!mpProj) return;
    /* the SVG fills the stage's padding box; getBoundingClientRect already carries
       the drawn map's scale, so take the scale back out before applying it once */
    var sc = mpView.scale || 1;
    var svg = $("#mpSvg");
    var sr = svg ? svg.getBoundingClientRect() : null;
    var w = sr && sr.width ? sr.width / sc : stage.clientWidth;
    var h = sr && sr.height ? sr.height / sc : stage.clientHeight;
    if (w < 2 || h < 2) return;       /* the tab is still hidden: place them when it is shown */
    pins.forEach(function (b) {
      var p = nodeOfPin(b);
      if (!p || p.lat == null || p.lon == null) return;
      b.style.left = (mpProj.X(p.lon) / mpProj.W * w * sc + mpView.tx).toFixed(1) + "px";
      b.style.top = (mpProj.Y(p.lat) / mpProj.H * h * sc + mpView.ty).toFixed(1) + "px";
    });
  }
  /* the map moved: put the route and every pin back on its coordinates */
  function syncOverlay() {
    applyTransform();     /* with tiles the drawn map's translate/scale must be off: it would
                             also scale the route layer and lift it into its own stacking order */
    paintWorld();
    placePins();
  }
  /* 그리는 그림 고르기 — 고른 도시들의 정적 지도 풀에서 이 화면(bounds)을 다 덮는 가장 좁은 그림,
     없으면 가장 넓은 그림(국가 전체 지도 포함)을 돌려준다. 덮지 못하는 세부 그림을 억지로 깔아
     빈 회색 띠가 생기던 문제를 막는다(v2.15.0). */
  function mapImagePool() {
    var pool = [];
    D.cities.forEach(function (c) {
      if (state.cities.indexOf(c.key) < 0) return;
      (c.map && c.map.img || []).forEach(function (im) { pool.push(im); });
    });
    return pool;
  }
  function smallestCovering(pool, b) {
    if (!b || !pool.length) return null;
    var cover = null;
    pool.forEach(function (im) {
      if (im.lon0 <= b.lon0 + 1e-6 && im.lon1 >= b.lon1 - 1e-6 &&
          im.lat0 <= b.lat0 + 1e-6 && im.lat1 >= b.lat1 - 1e-6) {
        var area = (im.lon1 - im.lon0) * (im.lat1 - im.lat0);
        if (!cover || area < cover.__area) { cover = im; cover.__area = area; }
      }
    });
    return cover;
  }
  function widestOf(pool) {
    var widest = null, wideArea = 0;
    pool.forEach(function (im) {
      var area = (im.lon1 - im.lon0) * (im.lat1 - im.lat0);
      if (area > wideArea) { widest = im; wideArea = area; }
    });
    return widest;
  }
  /* 모든 노드(핀·공항·숙소)를 감싸는 가장 좁은 그림 — 보이는 범위를 그림 안쪽으로 맞출 때 쓴다 */
  function pickImageCoveringNodes(pool, nodes) {
    var best = null;
    pool.forEach(function (im) {
      if (!nodes.every(function (p) {
        return p.lon >= im.lon0 && p.lon <= im.lon1 && p.lat >= im.lat0 && p.lat <= im.lat1;
      })) return;
      var area = (im.lon1 - im.lon0) * (im.lat1 - im.lat0);
      if (!best || area < best.__area) { best = im; best.__area = area; }
    });
    return best;
  }
  function pickMapImage() {
    var pool = mapImagePool();
    return smallestCovering(pool, mpBounds) || widestOf(pool);
  }
  function imageRect(im, X, Y) {
    /* picture drawn in map space; mercator handled through Y of its own corners */
    return { x0: X(im.lon0), x1: X(im.lon1), y0: Y(im.lat1), y1: Y(im.lat0) };
  }
  function applyTransform() {
    var inner = $("#mpInner");
    if (!inner) return;
    if (document.documentElement.classList.contains("map-live")) { inner.style.transform = ""; return; }
    inner.style.transform = "translate(" + mpView.tx + "px," + mpView.ty + "px) scale(" + mpView.scale + ")";
  }
  function renderLegs() {
    var host = $("#mpLegs");
    if (!host) return;
    var order = routeIds();
    var stops = order.map(function (id) { return byId[id]; }).filter(Boolean);
    var html = "", total = 0, totalKm = 0, rowsOut = 0, modeUsed = {};
    if (V2 && (planIds().length || hasAnyStay())) {
      /* one block per day, each hop with its distance, minutes and transport.
         A day's route runs through its stay and the airport too when they are on it,
         so those hops are listed here as well (a stand-in id names the node). */
      var per = activePeriod();
      state.planDays.forEach(function (ids, di) {
        if (state.mapDay >= 0 && di !== state.mapDay) return;   /* 일자별 보기 */
        var valid = ids.filter(function (id) { return byId[id]; });
        /* 숙소를 좌표 없이 등록했다면 그 노드는 잴 수 없다 — 그대로 이어 붙이면 양쪽 담은 곳 사이의
           구간이 사라지므로, 좌표 있는 노드만으로 줄을 잇는다 (routeNodes()가 선을 그리는 것과 같게) */
        var tokens = dayTokens(di, valid).filter(function (tk) { return hasCoords(tk.node); });
        /* 담은 곳이 0곳이어도 그날 숙소·공항 구간은 남긴다 (동만 님 요청 2026-12-17) */
        if (!tokens.length) return;
        var nums = {}, n = 0;
        tokens.forEach(function (tk) {
          if (tk.k === "stop") { n++; nums[tk.node.id] = String(n); }
          else if (tk.k === "stay") nums[tk.node.id] = "🏨";
          else nums[tk.node.id] = "✈";
        });
        var block = "", use = {};
        for (var k = 1; k < tokens.length; k++) {
          var a = tokens[k - 1], b = tokens[k];
          var l = legInfo(a.node, b.node, di);
          if (!l) continue;
          total += l.mins; totalKm += l.km;
          rowsOut++;
          block += '<div class="row"><span class="n">' + nums[a.node.id] + " → " + nums[b.node.id] + " <small>" +
            esc(a.node.name + " → " + b.node.name) + "</small></span>" +
            '<span class="v">' + (l.inter
              ? '<span class="legstat inter">' + "🚄 " + esc(l.rail ? T.planner.rail + " " + l.rail : T.planner.air + " " + l.air) + "</span>"
              : '<span class="legstat">' + legIcon(l.mode) + " " + l.mins + " " + T.map.min + " · " + esc(distText(l.km)) + "</span>" +
                legModeSelect(a.node.id, b.node.id, l.mode, di)) + "</span></div>";
          if (!l.inter && l.mode === "drive") block += driveRowHtml(a.node, b.node);
          if (!l.inter) block += hopDirRow(a.node, b.node);     /* 대중교통·도보·택시 길찾기 (v2.17.0) */
          use[l.mode] = 1;
        }
        if (!block) return;
        html += '<div class="legday"><b>' + ((per && per.days === 1) ? T.planner.dayTripDay : T.planner.day + " " + (di + 1)) + "</b>" +
          '<span class="tiny">' + (per ? esc(dayLabel(di)) : "") + (valid.length ? " · " + valid.length + " " + T.planner.stops : "") + "</span></div>" + block;
        Object.keys(use).forEach(function (m) { modeUsed[m] = 1; });
      });
    } else {
      for (var i = 1; i < stops.length; i++) {
        var l2 = V2 ? legInfo(stops[i - 1], stops[i])
                    : { km: haversine(stops[i - 1], stops[i]), mins: legTime(haversine(stops[i - 1], stops[i])), mode: state.trans };
        total += l2.mins; totalKm += l2.km;
        html += '<div class="row"><span class="n">' + i + " → " + (i + 1) + " <small>" + esc(stops[i - 1].name) + " → " + esc(stops[i].name) +
          '</small></span><span class="v">' + (V2
            ? '<span class="legstat">' + legIcon(l2.mode) + " " + l2.mins + " " + T.map.min + " · " + esc(distText(l2.km)) + "</span>" +
              legModeSelect(stops[i - 1].id, stops[i].id, l2.mode)
            : '<span class="legstat">' + esc(distText(l2.km)) + " · " + l2.mins + " " + T.map.min + "</span>") + "</span></div>" +
          (!l2.inter && l2.mode === "drive" ? driveRowHtml(stops[i - 1], stops[i]) : "") +
          (!l2.inter ? hopDirRow(stops[i - 1], stops[i]) : "");
        modeUsed[l2.mode] = 1;
        rowsOut++;
      }
    }
    if (!rowsOut && V2) {
      /* the stops sit on different days, so there is no next stop in the same day:
         still list the hops between the last stop of one day and the first of the next */
      for (var j = 1; j < stops.length; j++) {
        var l3 = legInfo(stops[j - 1], stops[j]);
        total += l3.mins; totalKm += l3.km;
        html += '<div class="row"><span class="n">' + j + " → " + (j + 1) + " <small>" + esc(stops[j - 1].name) + " → " + esc(stops[j].name) +
          '</small></span><span class="v">' + (l3.inter
            ? '<span class="legstat inter">' + "🚄 " + esc(l3.from) + " → " + esc(l3.to) + "</span>"
            : '<span class="legstat">' + legIcon(l3.mode) + " " + l3.mins + " " + T.map.min + " · " + esc(distText(l3.km)) + "</span>" +
              legModeSelect(stops[j - 1].id, stops[j].id, l3.mode)) + "</span></div>" +
          (!l3.inter && l3.mode === "drive" ? driveRowHtml(stops[j - 1], stops[j]) : "") +
          (!l3.inter ? hopDirRow(stops[j - 1], stops[j]) : "");
        modeUsed[l3.mode] = 1;
        rowsOut++;
      }
    }
    if (!rowsOut) { host.innerHTML = '<p class="tiny">' + T.map.addTwo + "</p>"; return; }
    html += '<div class="totalrow"><span>' + T.map.totalMove + "</span><b>" + HMath(total) + "</b></div>";
    if (V2) {
      /* the hops are no longer all one mode, so the line under the total names the ones used */
      var usedModes = ["transit", "walk", "drive"].filter(function (k) { return modeUsed[k]; })
        .map(function (k) { return T.map.trans[k]; });
      html += '<p class="tiny" style="margin:4px 0 0">' + esc(distText(totalKm)) +
        (usedModes.length ? " · " + esc(usedModes.join(" · ")) : "") + "</p>";
    }
    host.innerHTML = html;
    hydrateDriveRoutes();      /* 차 구간에 도로명·실거리·예상 시간을 붙인다 */
  }

  /* ---------------------------------------------------------------- metro (tab 5, second view) */
  /* Line geometry and station positions are OpenStreetMap route relations, baked by
     scripts/metro/ into assets/hub/metro-<country>.js (window.METRO_DATA). The subway
     map is drawn on the same stage as the route map — same zoom, same drag, same
     📍 my location — so only the layer inside #mpWorld changes. */
  var METROS = {};

  function metroData() {
    var k = D.meta.key;
    if (METROS[k]) return METROS[k];
    var all = window.METRO_DATA || {};
    var d = all[k];
    if (!d) {
      var el = document.getElementById("metro-data");
      if (el) {
        try {
          var p = JSON.parse(el.textContent);
          if (p[k]) { all[k] = p[k]; window.METRO_DATA = all; d = p[k]; }
        } catch (e) {}
      }
    }
    if (d && Object.keys(d.cities).length) METROS[k] = d;
    return d && Object.keys(d.cities).length ? d : null;
  }

  function metroVisibleCities() {
    var d = metroData();
    if (!d) return [];
    return state.cities.filter(function (c) { return !!d.cities[c]; });
  }

  function metroCityKey() {
    var avail = metroVisibleCities();
    if (!avail.length) { state.mcity = null; return null; }
    var k = state.mcity;
    if (!k || avail.indexOf(k) < 0) k = avail[0];
    state.mcity = k;
    return k;
  }

  /* lines ticked for one city; every line starts ticked, and an empty list stays empty */
  function metroSel(k) {
    if (!state.mlines) state.mlines = {};
    if (!state.mlines[k]) {
      var d = metroData();
      var city = d && d.cities[k];
      state.mlines[k] = city ? city.lines.map(function (l) { return l.r; }) : [];
    }
    return state.mlines[k];
  }

  function metroCityChips() {
    var d = metroData();
    var avail = metroVisibleCities();
    if (!d || !avail.length) return "";
    var cur = metroCityKey();
    return avail.map(function (key) {
      var c = d.cities[key];
      var nm = (LANG === "en" ? c.name.en : c.name.ko) || key;
      return '<button type="button" class="chip" data-mcity="' + esc(key) + '" aria-pressed="' +
        (key === cur ? "true" : "false") + '">' + esc(nm) + "</button>";
    }).join("");
  }

  function metroLineChips() {
    var d = metroData();
    var k = metroCityKey();
    var city = d && k && d.cities[k];
    if (!city) return "";
    var sel = metroSel(k);
    return city.lines.map(function (ln) {
      var on = sel.indexOf(ln.r) >= 0;
      var nm = LANG === "en" ? ln.nm.en : ln.nm.ko;
      return '<button type="button" class="mlchip" role="checkbox" aria-checked="' + (on ? "true" : "false") +
        '" data-mline="' + esc(ln.r) + '" aria-label="' + esc(nm) + '"><i style="background:' + esc(ln.c) + '"></i>' +
        esc(nm) + "</button>";
    }).join("");
  }

  function paintMetroUI() {
    var has = !!metroData();
    $$("[data-mview]").forEach(function (b) {
      var on = b.getAttribute("data-mview") === state.mview;
      b.setAttribute("aria-selected", on ? "true" : "false");
      b.classList.toggle("on", on);
    });
    var top = $("#mvRouteTop"), mt = $("#mvMetroTop"), side = $("#mvSide");
    if (top) top.hidden = state.mview === "metro";
    if (mt) mt.hidden = state.mview !== "metro";
    if (side) side.hidden = state.mview === "metro";
    var layout = $(".maplayout");
    if (layout) layout.classList.toggle("solo", state.mview === "metro");
    if (state.mview !== "metro") { var em0 = $("#mpEmpty"); if (em0) em0.remove(); }
    if (!has || state.mview !== "metro") return;
    var d = metroData();
    var k = metroCityKey(), city = k ? d.cities[k] : null;
    var cs = $("#mcCities"), ls = $("#mcLines"), cnt = $("#mcCount"), no = $("#mcNote");
    if (cs) cs.innerHTML = metroCityChips();
    if (ls) ls.innerHTML = metroLineChips();
    [$("#mcAll"), $("#mcNone"), $("#mcFit")].forEach(function (b) { if (b) b.hidden = !city; });
    if (cnt) cnt.textContent = city ? T.metro.count(city.lines.length, city.stops.length) : "";
    if (no) {
      var out = D.cities.filter(function (c) { return state.cities.indexOf(c.key) >= 0 && !d.cities[c.key]; }).map(function (c) { return c.name; });
      if (!city) {
        /* 빈 상태는 지도 위 카드(#mpEmpty)가 맡는다 — 글줄을 두 번 보이지 않게 */
        no.textContent = "";
      } else {
        no.textContent = T.metro.note + (out.length ? " " + T.metro.missing(out.join("·")) : "");
      }
    }
  }

  /* 지하철이 없는 지역만 골랐을 때 지도 위에 놓는 빈 상태 카드 */
  function paintMetroEmpty(stage) {
    var em = $("#mpEmpty");
    if (!em) {
      em = document.createElement("div");
      em.id = "mpEmpty";
      em.className = "mp-empty";
      em.setAttribute("role", "status");
      stage.appendChild(em);
    }
    var names = D.cities.filter(function (c) { return state.cities.indexOf(c.key) >= 0; })
      .map(function (c) { return c.name; }).join(" · ");
    em.innerHTML = '<span class="emic" aria-hidden="true">🚇</span>' +
      "<b>" + esc(T.metro.missing(names)) + "</b>" +
      "<span>" + esc(T.metro.missingHint) + "</span>";
  }

  function setMView(v) {
    state.mview = v === "metro" ? "metro" : "route";
    lsSet("mview", state.mview);
    closeStop();
    mpView = { scale: 1, tx: 0, ty: 0 };
    mpViewport = null;
    if (state.mview === "metro" && !metroData()) { state.mview = "route"; lsSet("mview", "route"); }
    if (state.mview === "metro") renderMetro(true); else renderMap(true);
    paintMetroUI();
    /* the card just changed width: let the map re-measure and fit again */
    setTimeout(function () { if (window.MPT && window.MPT.resize) window.MPT.resize(); }, 90);
  }

  function setMCity(k) {
    var d = metroData();
    if (!d || !d.cities[k]) return;
    state.mcity = k;
    lsSet("mcity", k);
    mpViewport = null;
    mpView = { scale: 1, tx: 0, ty: 0 };
    closeStop();
    renderMetro(true);
  }

  function toggleMLine(ref) {
    var k = metroCityKey();
    var sel = metroSel(k).slice();
    var i = sel.indexOf(ref);
    if (i >= 0) sel.splice(i, 1); else sel.push(ref);
    state.mlines[k] = sel;
    lsSet("mlines", JSON.stringify(state.mlines));
    renderMetro(false);
  }

  function setAllMLines(on) {
    var d = metroData(), k = metroCityKey(), city = d && d.cities[k];
    if (!city) return;
    state.mlines[k] = on ? city.lines.map(function (l) { return l.r; }) : [];
    lsSet("mlines", JSON.stringify(state.mlines));
    renderMetro(false);
  }

  /* the subway map uses the drawn map's own projection when the tiles are not there */
  function renderMetro(force) {
    var d = metroData();
    var k = metroCityKey();
    var city = d && k ? d.cities[k] : null;
    var stage = $("#mpStage");
    paintMetroUI();
    if (!stage) return;
    $$(".pin", stage).forEach(function (p) { p.remove(); });
    if (!city) {
      $$(".vpin", stage).forEach(function (p) { p.remove(); });
      paintMetro();
      paintMetroEmpty(stage);
      var fallbackList = state.places.filter(function (p) { return p.lat && p.lon; });
      if (fallbackList.length && window.MPT) window.MPT.show(padBounds(fallbackList), !!force);
      return;
    }
    var em = $("#mpEmpty"); if (em) em.remove();
    paintVPins(stage);
    var b = city.b;                                     /* [lat0, lon0, lat1, lon1] */
    var vb = mpViewport || { lat0: b[0], lon0: b[1], lat1: b[2], lon1: b[3] };
    mpBounds = { lat0: vb.lat0, lat1: vb.lat1, lon0: vb.lon0, lon1: vb.lon1, city: null };
    var merc = function (lat) { return Math.log(Math.tan(Math.PI / 4 + lat * Math.PI / 360)); };
    var mx0 = merc(vb.lat1), mx1 = merc(vb.lat0);
    mpProj = {
      W: 600, H: 420,
      X: function (lon) { return (lon - vb.lon0) / (vb.lon1 - vb.lon0) * 600; },
      Y: function (lat) { return (mx0 - merc(lat)) / (mx0 - mx1) * 420; }
    };
    paintMetro();
    if (window.MPT) window.MPT.show(mpBounds, !!force);
  }

  /* the station card keeps its place while the course changes underneath it */

  var mRects = [];                                      /* label boxes placed in this paint */

  /* Hangul and Han characters are about one em wide, Latin about half */
  function textW(s, fs) {
    var w = 0;
    for (var i = 0; i < (s || "").length; i++) {
      var c = s.charCodeAt(i);
      w += (c > 0x2e80 && c < 0xfb00) ? fs : fs * 0.55;
    }
    return w;
  }

  function paintMetro() {
    var d = metroData();
    var k = metroCityKey();
    var city = d && d.cities[k];
    var svg = $("#mpSvg"), world = $("#mpWorld");
    if (!svg || !world) return;
    /* the drawn subway rides the same #mpInner transform as the route map: keep the
       CSS transform in step with mpView here too, so a city switch or a view switch
       (which resets mpView or adopts the city's projection) never leaves a stale
       zoom/pan on the SVG — ✈·🏨 and the lines stay in one coordinate system */
    applyTransform();
    if (!city) { world.innerHTML = ""; return; }
    var live = mapLive(), m = live ? window.MPT.map : null;
    var W, H;
    if (live) {
      var size = m.getSize();
      svg.setAttribute("viewBox", "0 0 " + size.x + " " + size.y);
      svg.setAttribute("preserveAspectRatio", "none");
      W = size.x; H = size.y;
    } else {
      if (!mpProj) return;
      svg.setAttribute("viewBox", "0 0 " + mpProj.W + " " + mpProj.H);
      svg.removeAttribute("preserveAspectRatio");
      W = mpProj.W; H = mpProj.H;
    }
    var at = function (lat, lon) {
      if (live) { var q = m.latLngToContainerPoint([lat, lon]); return [q.x, q.y]; }
      return [mpProj.X(lon), mpProj.Y(lat)];
    };
    var sel = metroSel(k), on = {};
    sel.forEach(function (r) { on[r] = 1; });
    /* the whole network at city scale is a knot, so lines and stops thin out when far;
       on the drawn map every size is divided by its zoom so marks keep their screen size */
    var sc = live ? 1 : (mpView.scale || 1);
    var zoom = live ? m.getZoom() : (10.2 + Math.log(sc) / Math.LN2);
    /* screen pixels per SVG unit: the drawn map is a 600-unit box stretched to the
       stage, and then scaled again by the zoom buttons */
    var upx = 1;
    if (!live) {
      /* the stage is not transformed, so its width is the SVG's layout width */
      var st0 = $("#mpStage");
      var lw = st0 ? st0.clientWidth : 0;
      upx = (lw > 0 && W > 0 ? lw / W : 1) * sc;
    }
    var wide = zoom >= 11.6 ? 4.6 : (zoom >= 10.6 ? 3.4 : 2.7);
    /* a station dot has to be big enough to hit with a finger: ~7 px on screen at
       city scale, and every dot carries an invisible hit circle of ≥11 px radius */
    var rNorm = (zoom >= 11.6 ? 4.2 : (zoom >= 10.6 ? 3.6 : 3.0)) / upx;
    var rInter = rNorm + 1.4 / upx;
    var hitR = 11 / upx;
    var dim = [], bold = [], boldLn = [];
    city.lines.forEach(function (ln) {
      var pts = ln.g, d2 = "", scr = [];
      for (var i = 0; i < pts.length; i++) {
        var p = at(pts[i][0], pts[i][1]);
        scr.push(p);
        d2 += (i ? "L" : "M") + p[0].toFixed(1) + " " + p[1].toFixed(1);
      }
      if (!d2) return;
      if (on[ln.r]) { bold.push('<path d="' + d2 + '" fill="none" stroke="#ffffff" stroke-opacity=".85" stroke-width="' +
        (wide + (wide >= 3.4 ? 2.4 : 1.8)) + '" stroke-linecap="round" stroke-linejoin="round" vector-effect="non-scaling-stroke"/>' +
        '<path class="mline msel" data-line="' + esc(ln.r) + '" d="' + d2 + '" fill="none" stroke="' + esc(ln.c) +
        '" stroke-width="' + wide + '" stroke-opacity="1" stroke-linecap="round" stroke-linejoin="round" vector-effect="non-scaling-stroke"/>');
        boldLn.push({ ln: ln, pts: scr });
      } else dim.push('<path class="mline mdim" data-line="' + esc(ln.r) + '" d="' + d2 + '" fill="none" stroke="' + esc(ln.c) +
        '" stroke-width="1.6" stroke-opacity=".18" stroke-linecap="round" stroke-linejoin="round" vector-effect="non-scaling-stroke"/>');
    });
    /* on the drawn map (mini-app, blocked network) the drawn map's own scale stands in
       for the zoom level, so names arrive as the picture is scaled up */
    var showAll = live ? zoom >= 11.9 : sc >= 1.45;
    var showInter = live ? zoom >= 10.6 : sc >= 1.08;
    var dotsOn = live ? zoom >= 10.9 : sc >= 1.15;
    var fs = (live ? 10 : 9.8) / upx;
    var marks = [], hits = [], labels = [];
    mRects = [];
    /* the line numbers get the first pick of the track — the station names then step
       around them, so a ticked line always says which one it is */
    var badges = lineBadges(boldLn, W, H, upx);
    city.stops.forEach(function (st, i) {
      var mine = st.l.filter(function (li) { return on[city.lines[li].r]; });
      if (!mine.length) return;
      var p = at(st.ll[0], st.ll[1]);
      if (p[0] < -12 || p[1] < -12 || p[0] > W + 12 || p[1] > H + 12) return;
      var inter = st.l.length > 1;
      var col = city.lines[mine[0]].c;
      /* a whole network at city scale reads better as coloured lines; stops come
         back as soon as the view is close enough to use them */
      if (!inter && !dotsOn) return;
      marks.push('<circle class="mst" data-st="' + i + '" cx="' + p[0].toFixed(1) + '" cy="' + p[1].toFixed(1) + '" r="' +
        (inter ? rInter : rNorm) + '" fill="#fff" stroke="' + esc(col) + '" stroke-width="' + (inter ? 2.2 : 1.6) +
        '" vector-effect="non-scaling-stroke"/>');
      /* the dot is small on purpose, so the tap goes to a much bigger invisible
         circle on top of it — otherwise a finger misses the 3 px dot */
      hits.push('<circle class="msthit" data-st="' + i + '" cx="' + p[0].toFixed(1) + '" cy="' + p[1].toFixed(1) +
        '" r="' + Math.max(hitR, (inter ? rInter : rNorm) + 7 / upx).toFixed(2) + '"/>');
      if (inter ? showInter : showAll) labels.push({ i: i, p: p, inter: inter,
        t: (LANG === "en" ? (st.e || st.n) : st.n).replace(/\s+/g, " ") });
    });
    labels.sort(function (a, b) { return (b.inter ? 1 : 0) - (a.inter ? 1 : 0); });
    var texts = "";
    labels.forEach(function (L) {
      var t = L.t.length > 13 ? L.t.slice(0, 12) + "…" : L.t;
      var w = textW(t, fs) + 8 / upx, h = fs * 1.05 + 4 / upx;
      var x = L.p[0] + (L.p[0] > W * 0.78 ? -w - 6 / upx : 6 / upx);
      var y = L.p[1] - h / 2;
      for (var j = 0; j < mRects.length; j++) {
        var r = mRects[j];
        if (x < r.x + r.w && x + w > r.x && y < r.y + r.h && y + h > r.y) return;
      }
      mRects.push({ x: x, y: y, w: w, h: h });
      texts += '<text class="mlabel" x="' + (x + 3 / upx).toFixed(2) + '" y="' + (y + h - 4 / upx).toFixed(2) + '" font-size="' + fs.toFixed(2) + '">' + esc(t) + "</text>";
    });
    world.innerHTML = dim.join("") + bold.join("") + marks.join("") + hits.join("") + texts + badges;
    if (!live) {
      var img = $("#mpImg"), pick = pickMapImage();
      if (pick) {
        img.src = pick.file;
        img.style.objectFit = "fill";
        var r0 = { x0: mpProj.X(pick.lon0), x1: mpProj.X(pick.lon1), y0: mpProj.Y(pick.lat1), y1: mpProj.Y(pick.lat0) };
        img.style.inset = "auto";
        img.style.left = (r0.x0 / W * 100) + "%";
        img.style.top = (r0.y0 / H * 100) + "%";
        img.style.width = ((r0.x1 - r0.x0) / W * 100) + "%";
        img.style.height = ((r0.y1 - r0.y0) / H * 100) + "%";
      } else {
        img.removeAttribute("src");
      }
    }
    placePins();
  }

  /* the checked lines carry their number on the track: a capsule in the line's own colour,
     put where it covers no station name and no other line's number. A line that is
     unchecked has no capsule at all, so the map only names what is drawn boldly. */
  function badgeInk(hex) {
    var h = String(hex || "").replace("#", "");
    if (h.length !== 6) return "#ffffff";
    var r = parseInt(h.slice(0, 2), 16), g = parseInt(h.slice(2, 4), 16), b = parseInt(h.slice(4, 6), 16);
    /* a pale line (the lime of line 5, the yellow of line 3) needs dark letters on it */
    return (0.299 * r + 0.587 * g + 0.114 * b) > 152 ? "#1b1612" : "#ffffff";
  }
  function badgeLabel(ln) {
    var nm = (LANG === "en" ? (ln.nm.en || ln.nm.ko) : (ln.nm.ko || ln.nm.en)) || String(ln.r);
    var num = (/(\d+)/.exec(nm) || [])[1] || String(ln.r);
    if (LANG === "en") return (/(route|계통|gou|system)/i.test(nm) ? "R" : "L") + num;
    return /호선/.test(nm) ? num : nm;          /* 1호선 → 1 · 1계통 stays 1계통 */
  }
  function lineBadges(list, W, H, upx) {
    var out = "", boxes = [];
    var fs = 10 / upx;
    list.forEach(function (L) {
      var t = badgeLabel(L.ln);
      var bw = textW(t, fs) + 11 / upx, bh = fs * 1.62 + 4 / upx;
      var pts = L.pts, segs = [], total = 0;
      for (var i = 1; i < pts.length; i++) {
        var dx = pts[i][0] - pts[i - 1][0], dy = pts[i][1] - pts[i - 1][1];
        var d = Math.sqrt(dx * dx + dy * dy);
        segs.push({ a: pts[i - 1], b: pts[i], d: d });
        total += d;
      }
      if (total < 26 / upx) return;               /* too short on screen to hold a capsule */
      var fr = [0.5, 0.42, 0.58, 0.34, 0.66, 0.26, 0.74, 0.18, 0.82];
      var offs = [0, 1, -1, 2, -2];
      var spot = null;
      for (var oi = 0; oi < offs.length && !spot; oi++) {
        for (var fi = 0; fi < fr.length && !spot; fi++) {
          var target = total * fr[fi], acc = 0, q = null, nx = 0, ny = 0;
          for (var si = 0; si < segs.length; si++) {
            var sgm = segs[si];
            if (acc + sgm.d >= target || si === segs.length - 1) {
              var u = sgm.d > 0 ? (target - acc) / sgm.d : 0;
              u = Math.min(1, Math.max(0, u));
              q = [sgm.a[0] + (sgm.b[0] - sgm.a[0]) * u, sgm.a[1] + (sgm.b[1] - sgm.a[1]) * u];
              var len = sgm.d || 1;
              nx = (sgm.b[1] - sgm.a[1]) / len;   /* a step off the track to find a free spot */
              ny = -(sgm.b[0] - sgm.a[0]) / len;
              break;
            }
            acc += sgm.d;
          }
          if (!q) continue;
          var x = q[0] - bw / 2 + nx * offs[oi] * bh * 0.8;
          var y = q[1] - bh / 2 + ny * offs[oi] * bh * 0.8;
          if (x < 3 || y < 3 || x + bw > W - 3 || y + bh > H - 3) continue;
          var hit = false;
          for (var j = 0; j < mRects.length && !hit; j++) {
            var r = mRects[j];
            if (x < r.x + r.w && x + bw > r.x && y < r.y + r.h && y + bh > r.y) hit = true;
          }
          for (var k2 = 0; k2 < boxes.length && !hit; k2++) {
            var r2 = boxes[k2];
            if (x < r2.x + r2.w && x + bw > r2.x && y < r2.y + r2.h && y + bh > r2.y) hit = true;
          }
          if (!hit) spot = { x: x, y: y };
        }
      }
      if (!spot) return;
      boxes.push({ x: spot.x, y: spot.y, w: bw, h: bh });
      mRects.push({ x: spot.x, y: spot.y, w: bw + 2 / upx, h: bh + 2 / upx });
      var rad = Math.min(bh / 2, 9 / upx);
      out += '<g class="mbadge" data-line="' + esc(L.ln.r) + '"><rect x="' + spot.x.toFixed(1) + '" y="' + spot.y.toFixed(1) +
        '" width="' + bw.toFixed(1) + '" height="' + bh.toFixed(1) + '" rx="' + rad.toFixed(1) + '" fill="' + esc(L.ln.c) +
        '" stroke="#ffffff" stroke-width="1.4" vector-effect="non-scaling-stroke"/>' +
        '<text x="' + (spot.x + bw / 2).toFixed(1) + '" y="' + (spot.y + bh / 2 + fs * 0.35).toFixed(1) + '" font-size="' +
        fs.toFixed(2) + '" fill="' + badgeInk(L.ln.c) + '" text-anchor="middle">' + esc(t) + "</text></g>";
    });
    return out;
  }

  /* ------------------------------------------------------------ station card (modal) */
  /* A tap on a station opens a close-up of it instead of a balloon: the station in the
     middle, the hub places within 2 km on the map in their grade colours and the same
     places listed by distance underneath, each opening its own card or joining the
     course. Real OSM tiles when they arrive; the baked city picture with distance rings
     when they do not (the in-app copy runs with no network at all). My location comes
     along from the main map and can be fetched again from inside the card. */
  var MS = { i: -1, st: null, city: null, key: null, near: [], live: false, map: null, ring: null,
             view: { scale: 1, tx: 0, ty: 0 }, ctr: null, dlgEl: null, msg: "" };
  var MS_R = 2000, MS_MAX = 12;              /* 2 km around the station (2026-12-15 요청) */
  var MS_UNIT = 0.132;                       /* SVG units per metre: 2 km = 264 of 600 × 420 */

  function closeStop() {
    var dlg = $("#mStopDlg");
    if (!dlg || !dlg.open) return;
    if (typeof dlg.close === "function") { try { dlg.close(); return; } catch (e) {} }
    dlg.removeAttribute("open");
  }

  function msTeardown() {
    if (MS.map) {
      try { MS.map.dragging.disable(); } catch (e) {}
      try { MS.map.touchZoom.disable(); } catch (e) {}
      try { MS.map.remove(); } catch (e) {}
    }
    MS.map = null; MS.ring = null; MS.live = false;
    window.FN_MS_MAP = null;
  }

  /* metres between the station and a place */
  function msMeters(a, b) { return haversine({ lat: a[0], lon: a[1] }, { lat: b[0], lon: b[1] }) * 1000; }
  function msDist(m) {
    if (m < 950) return Math.round(m) + " " + T.map.m;
    return Number(m / 1000).toLocaleString(LOCALE, { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + " " + T.map.km;
  }

  function nearbySpots(st, key) {
    var out = [];
    (D.places || []).forEach(function (p) {
      if (!p.lat || !p.lon) return;
      if (key && p.city !== key) return;
      var m = msMeters(st.ll, [p.lat, p.lon]);
      if (m > MS_R) return;
      out.push({ id: p.id, name: p.name, cat: p.cat, grade: p.grade, lat: p.lat, lon: p.lon, m: m, ph: photoN(p),
                 st: statusKind(p), stx: String(p.statusText || "").trim() });
    });
    out.sort(function (a, b) { return a.m - b.m; });
    return out.slice(0, MS_MAX);
  }

  function msNearRows(near) {
    if (!near.length) return '<p class="tiny msnear-empty" id="msNearEmpty">' + esc(T.metro.stopNone) + "</p>";
    return near.map(function (p) {
      var on = onRoute(p.id);
      return '<div class="msrow"><button type="button" class="msrow-t" data-open="' + esc(p.id) + '">' +
          '<i class="msdot g' + (p.grade || 3) + '"></i>' +
          '<span class="msrow-n"><b>' + esc(p.name) + (p.ph ? ' <span class="badge ph-badge nm-ph" aria-label="' + esc(T.places.photoCount(p.ph)) + '">📷 ' + p.ph + "</span>" : "") + (p.st ? statusBadgeHtml(p.st, p.stx) : "") + "</b><small>" + esc(catName(p.cat)) + " · " + esc(msDist(p.m)) + "</small></span></button>" +
        '<button type="button" class="btn sm msrow-a" data-msadd="' + esc(p.id) + '" aria-pressed="' + (on ? "true" : "false") + '">' +
          (on ? T.metro.stopAdded : T.metro.stopAdd) + "</button></div>";
    }).join("");
  }

  function stopChips(st, city) {
    return st.l.map(function (li) {
      var ln = city.lines[li];
      if (!ln) return "";
      return '<span class="msline"><i style="background:' + esc(ln.c) + '"></i>' +
        esc(LANG === "en" ? ln.nm.en : ln.nm.ko) + "</span>";
    }).join("");
  }

  function stopBody(st) {
    var nm = LANG === "en" ? (st.e || st.n) : (st.k || st.n);
    return '<div class="msmap" id="msMap" role="group" aria-label="' + esc(T.metro.stopMap(nm)) + '">' +
        '<svg id="msSvg" viewBox="0 0 600 420" preserveAspectRatio="none" aria-hidden="true"><g id="msWorld"></g></svg>' +
        '<div id="msPins"></div>' +
        '<span class="ms-n" aria-hidden="true">N ↑</span>' +
        '<div class="mpzoom"><button type="button" id="msIn" aria-label="' + esc(T.map.zoomIn) + '">＋</button>' +
          '<button type="button" id="msOut" aria-label="' + esc(T.map.zoomOut) + '">−</button></div>' +
      "</div>" +
      '<p class="mp-me-msg" id="msMeMsg" role="status" aria-live="polite">' + esc(MS.msg || "") + "</p>" +
      '<div class="chips msacts"><button type="button" class="btn sm" id="msMeBtn">📍 ' + esc(T.map.me) + "</button>" +
        '<button type="button" class="btn sm" id="msCenter">' + esc(T.metro.stopCenter) + "</button>" +
        '<span class="tiny">' + esc(T.metro.stopRadius) + "</span></div>" +
      "<h4>" + esc(T.metro.stopNear) + ' <span class="tiny msnear-hint">' + esc(T.metro.stopNearHint) + "</span></h4>" +
      '<div class="msnear" id="msNear"></div>';
  }

  function openStop(i) {
    var d = metroData(), key = metroCityKey();
    var city = d && d.cities[key], st = city && city.stops[i];
    var dlg = $("#mStopDlg");
    if (!st || !city || !dlg) return;
    msTeardown();
    MS.i = i; MS.st = st; MS.city = city; MS.key = key; MS.msg = "";
    MS.near = nearbySpots(st, key);
    MS.ctr = { lat: st.ll[0], lon: st.ll[1] };
    MS.view = { scale: 1, tx: 0, ty: 0 };
    var big = LANG === "en" ? (st.e || st.n) : (st.k || st.n);
    var sub = LANG === "en" ? [st.n, st.k].filter(Boolean).join(" · ")
                             : [st.n, st.e].filter(Boolean).join(" · ");
    $("#msK").innerHTML = (st.l.length > 1 ? '<em class="ms-tr">' + esc(T.metro.transfer) + "</em>" : "") + stopChips(st, city);
    $("#msH").innerHTML = esc(big) + "<small>" + esc(sub) + "</small>";
    $("#msBody").innerHTML = stopBody(st);
    $("#msNear").innerHTML = msNearRows(MS.near);
    if (!dlg.open) {
      if (typeof dlg.showModal === "function") dlg.showModal(); else dlg.setAttribute("open", "");
    }
    resetDlgScrollNow(dlg);
    bindStopModal();
    msBuildMap();
  }

  function bindStopModal() {
    var dlg = $("#mStopDlg");
    if (!dlg) return;
    var zin = $("#msIn"), zout = $("#msOut"), meb = $("#msMeBtn"), cen = $("#msCenter"), x = $("#msX");
    if (zin) zin.addEventListener("click", function () { msZoomBy(1.4); });
    if (zout) zout.addEventListener("click", function () { msZoomBy(1 / 1.4); });
    if (meb) meb.addEventListener("click", msFindMe);
    if (cen) cen.addEventListener("click", msCenterStation);
    if (x) x.addEventListener("click", closeStop);
    var map = $("#msMap");
    if (map) {
      /* one finger drags, two fingers pinch — on the drawn map the same way a phone's
         map app does (동만 님 요청 2026-12-15: "핸드폰에서 손가락으로 축소 확대") */
      var down = null, pinch = null, live = {};
      var W = function () { return map.clientWidth || 600; };
      var H = function () { return map.clientHeight || 420; };
      var gap = function (a, b) { return Math.hypot(a.x - b.x, a.y - b.y); };
      var mid = function (a, b) { return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 }; };
      var two = function () {
        var ids = Object.keys(live);
        return ids.length >= 2 ? [live[ids[0]], live[ids[1]]] : null;
      };
      map.addEventListener("pointerdown", function (e) {
        if (MS.live) return;                        /* real tiles: Leaflet owns the gestures */
        if (e.target.closest && e.target.closest(".mpzoom")) return;
        live[e.pointerId] = { x: e.clientX, y: e.clientY };
        try { map.setPointerCapture(e.pointerId); } catch (err) {}
        var q = two();
        if (q) {
          pinch = { d: Math.max(1, gap(q[0], q[1])), scale: MS.view.scale, tx: MS.view.tx, ty: MS.view.ty,
                    mid: mid(q[0], q[1]) };
          down = null;
        } else {
          down = { x: e.clientX, y: e.clientY, tx: MS.view.tx, ty: MS.view.ty };
        }
      });
      map.addEventListener("pointermove", function (e) {
        if (MS.live || !live[e.pointerId]) return;
        live[e.pointerId] = { x: e.clientX, y: e.clientY };
        var q = two();
        if (q && pinch) {
          /* scale about the two fingers' midpoint, and follow that midpoint */
          var d = Math.max(1, gap(q[0], q[1]));
          var sc = clamp(pinch.scale * (d / pinch.d), 1, 3.4, 1);
          var k = sc / pinch.scale;
          var r = map.getBoundingClientRect();
          var px = (pinch.mid.x - r.left) * 600 / W();
          var py = (pinch.mid.y - r.top) * 420 / H();
          var m2 = mid(q[0], q[1]);
          MS.view.scale = sc;
          MS.view.tx = px * (1 - k) + pinch.tx * k + (m2.x - pinch.mid.x) * 600 / W();
          MS.view.ty = py * (1 - k) + pinch.ty * k + (m2.y - pinch.mid.y) * 420 / H();
          msPaintSoon();
          return;
        }
        if (!down) return;
        MS.view.tx = down.tx + (e.clientX - down.x) * 600 / W();
        MS.view.ty = down.ty + (e.clientY - down.y) * 420 / H();
        msPaintSoon();
      });
      var lift = function (e) {
        delete live[e.pointerId];
        pinch = null;
        var ids = Object.keys(live);
        if (ids.length === 1) {
          /* a finger stays down after a pinch: it carries on as a drag from here */
          var p = live[ids[0]];
          down = { x: p.x, y: p.y, tx: MS.view.tx, ty: MS.view.ty };
        } else {
          down = null;
        }
      };
      map.addEventListener("pointerup", lift);
      map.addEventListener("pointercancel", lift);
      map.addEventListener("pointerleave", function (e) { if (live[e.pointerId] && !MS.live) lift(e); });
    }
    /* the shell (and with it this dialog) is rebuilt when the country changes,
       so the listeners follow whichever element is on the page now */
    if (MS.dlgEl !== dlg) {
      MS.dlgEl = dlg;
      dlg.addEventListener("close", msTeardown);
      dlg.addEventListener("click", function (e) { if (e.target === dlg) closeStop(); });
    }
  }

  function msXY(lat, lon) {
    var c = MS.ctr || { lat: 0, lon: 0 };
    var mx = 111320 * Math.cos(c.lat * Math.PI / 180), my = 110574;
    var s = MS_UNIT * (MS.view.scale || 1);
    return [300 + (lon - c.lon) * mx * s + MS.view.tx,
            210 - (lat - c.lat) * my * s + MS.view.ty];
  }
  function msPoint(lat, lon) {
    var map = $("#msMap");
    var W = map ? map.clientWidth : 600, H = map ? map.clientHeight : 420;
    if (!W) W = 600;
    if (!H) H = 420;
    if (MS.live && MS.map) {
      var q = MS.map.latLngToContainerPoint([lat, lon]);
      return [q.x, q.y];
    }
    var p = msXY(lat, lon);
    return [p[0] / 600 * W, p[1] / 420 * H];
  }
  /* the ground the drawn close-up covers, so the right baked picture can go under it */
  function msBox() {
    var c = MS.ctr || { lat: 0, lon: 0 };
    var s = MS_UNIT * (MS.view.scale || 1);
    var my = 110574, mx = 111320 * Math.cos(c.lat * Math.PI / 180);
    return { lat0: c.lat + (MS.view.ty - 210) / (my * s), lat1: c.lat + (MS.view.ty + 210) / (my * s),
             lon0: c.lon + (-300 - MS.view.tx) / (mx * s), lon1: c.lon + (300 - MS.view.tx) / (mx * s) };
  }
  function msImage() {
    var city = D.cities.filter(function (c) { return c.key === MS.key; })[0];
    var imgs = (city && city.map && city.map.img) || [];
    if (!imgs.length) return null;
    var b = msBox(), best = null;
    imgs.forEach(function (im) {
      if (im.lon0 <= b.lon0 && im.lon1 >= b.lon1 && im.lat0 <= b.lat0 && im.lat1 >= b.lat1) {
        var area = (im.lon1 - im.lon0) * (im.lat1 - im.lat0);
        if (!best || area < best.area) best = { im: im, area: area };
      }
    });
    return best ? best.im : null;
  }
  /* how far in the tiles go: every pin of the 2 km list inside, the station in the middle */
  function msFitZoom() {
    var map = $("#msMap"), st = MS.st;
    if (!st) return 15;
    var W = (map && map.clientWidth) || 360, H = (map && map.clientHeight) || 250;
    var md = 380;
    MS.near.forEach(function (p) { if (p.m > md) md = p.m; });
    var mpp = (md * 2.25) / Math.max(120, Math.min(W, H));
    var z = Math.log(156543.03392 * Math.cos(st.ll[0] * Math.PI / 180) / mpp) / Math.LN2;
    return Math.max(13.2, Math.min(16, z));
  }
  function msZoomBy(f) {
    if (MS.live && MS.map) { MS.map.setZoom(MS.map.getZoom() + (f > 1 ? 1 : -1)); return; }
    MS.view.scale = clamp(MS.view.scale * f, 1, 3.4, 1);
    msPaint();
  }
  function msCenterStation() {
    var st = MS.st;
    if (!st) return;
    MS.ctr = { lat: st.ll[0], lon: st.ll[1] };
    MS.view = { scale: 1, tx: 0, ty: 0 };
    MS.msg = "";
    if (MS.live && MS.map) { MS.map.setView([st.ll[0], st.ll[1]], msFitZoom(), { animate: true }); }
    msPaint();
  }
  function msMeMsg(t) {
    MS.msg = t || "";
    var el = $("#msMeMsg");
    if (el) el.textContent = MS.msg;
  }
  function msFindMe() {
    var btn = $("#msMeBtn");
    var geo = navigator.geolocation;
    if (!geo || !geo.getCurrentPosition) { msMeMsg(T.map.meUnsupported); return; }
    msMeMsg(T.map.meLocating);
    if (btn) { btn.disabled = true; btn.setAttribute("aria-busy", "true"); }
    var done = function () { if (btn) { btn.disabled = false; btn.removeAttribute("aria-busy"); } };
    try {
      geo.getCurrentPosition(function (pos) {
        done();
        var c = (pos && pos.coords) || {};
        var lat = Number(c.latitude), lon = Number(c.longitude);
        if (!isFinite(lat) || !isFinite(lon) || (lat === 0 && lon === 0)) { msMeMsg(T.map.meFailed); return; }
        me = { lat: lat, lon: lon, acc: c.accuracy || 0 };   /* the main map's dot follows too */
        placeMe();
        msMeMsg(T.map.meDone(c.accuracy ? Math.round(c.accuracy) : 0));
        if (MS.live && MS.map) {
          MS.map.setView([lat, lon], Math.max(15, MS.map.getZoom()), { animate: true });
        } else {
          MS.ctr = { lat: lat, lon: lon };
        }
        msPaint();
      }, function (err) {
        done();
        var code = err && err.code;
        msMeMsg(code === 1 ? T.map.meDenied : code === 2 ? T.map.meUnavailable : T.map.meFailed);
      }, { enableHighAccuracy: true, timeout: 12000, maximumAge: 20000 });
    } catch (e) { done(); msMeMsg(T.map.meUnavailable); }
  }

  /* the station map's tiles can be blocked too (China): the drawn map stays until they
     really arrive, and a run of errors hands the stage back to it instead of a grey box */
  function msGoDrawn(m, map) {
    if (MS.live || MS.map !== m) return;
    /* hand the gestures back before the map goes: a touch still in flight would
       otherwise move a removed map (reading a pane that no longer exists) */
    try { m.dragging.disable(); } catch (e) {}
    try { m.touchZoom.disable(); } catch (e) {}
    try { m.scrollWheelZoom.disable(); } catch (e) {}
    try { m.remove(); } catch (e) {}
    MS.map = null; MS.ring = null;
    window.FN_MS_MAP = null;
    if (map) map.classList.remove("ms-live");
    msPaint();
  }

  function msGoLive(m, map, st) {
    if (MS.live || MS.map !== m) return;
    MS.live = true;
    map.classList.add("ms-live");
    m.invalidateSize({ animate: false, pan: false });
    MS.ring = L.circle([st.ll[0], st.ll[1]], { radius: MS_R, color: "#35504a", weight: 1,
      opacity: 0.55, dashArray: "5 6", fill: false }).addTo(m);
    m.setView([st.ll[0], st.ll[1]], msFitZoom(), { animate: false });
    msPaint();
  }

  function msBuildMap() {
    var map = $("#msMap");
    if (!map || !MS.st) return;
    var st = MS.st;
    if (window.L && !OFFLINE) {
      try {
        var box = document.createElement("div");
        box.className = "mp-map ms-tiles";
        box.setAttribute("aria-hidden", "true");
        map.insertBefore(box, map.firstChild);
        var m = L.map(box, {
          zoomControl: false, attributionControl: true, zoomSnap: 0, zoomDelta: 0.25,
          dragging: true, touchZoom: true, scrollWheelZoom: true, doubleClickZoom: true,
          boxZoom: false, keyboard: false, inertia: true,
          zoomAnimation: false, fadeAnimation: false, markerZoomAnimation: false,
          minZoom: 3, maxZoom: 18
        });
        if (m.attributionControl) m.attributionControl.setPrefix("");
        var tl = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
          maxZoom: 19, crossOrigin: true,
          attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> contributors'
        });
        var loads = 0, errs = 0;
        tl.on("tileload", function () {
          loads++;
          if (MS.live) return;
          if (loads >= 2 || (loads >= 1 && errs === 0)) msGoLive(m, map, st);
        });
        tl.on("tileerror", function () {
          errs++;
          if (errs >= 3 && loads < 2) msGoDrawn(m, map);
        });
        tl.addTo(m);
        MS.map = m;
        window.FN_MS_MAP = m;      /* the station map, so a check can ask it its zoom */
        m.setView([st.ll[0], st.ll[1]], msFitZoom(), { animate: false });
        m.on("move zoom resize", msPaintSoon);
        setTimeout(function () {
          if (!MS.live) msGoDrawn(m, map);
        }, 2600);
      } catch (e) { MS.map = null; }
    }
    msPaint();
  }

  var msRAF = 0;
  function msPaintSoon() {
    if (msRAF) return;
    msRAF = (window.requestAnimationFrame || function (f) { return setTimeout(f, 16); })(function () {
      msRAF = 0;
      msPaint();
    });
  }

  function msPaint() {
    var map = $("#msMap"), world = $("#msWorld"), pins = $("#msPins");
    var st = MS.st;
    if (!map || !world || !pins || !st) return;
    var W = map.clientWidth, H = map.clientHeight;
    if (W < 20 || H < 20) return;
    var c = MS.ctr || { lat: st.ll[0], lon: st.ll[1] };
    if (!MS.live) {
      var svg = '<rect x="0" y="0" width="600" height="420" fill="rgba(210,226,224,.62)"/>';
      var im = msImage();
      if (im) {
        var a = msXY(im.lat0, im.lon0), b = msXY(im.lat1, im.lon1);
        svg += '<image href="' + esc(im.file) + '" x="' + Math.min(a[0], b[0]).toFixed(1) + '" y="' + Math.min(a[1], b[1]).toFixed(1) +
          '" width="' + Math.abs(b[0] - a[0]).toFixed(1) + '" height="' + Math.abs(b[1] - a[1]).toFixed(1) +
          '" preserveAspectRatio="none" opacity=".92"/>';
      }
      var cp = msXY(c.lat, c.lon);
      [500, 1000, 2000].forEach(function (m) {
        var r = m * MS_UNIT * (MS.view.scale || 1);
        svg += '<circle cx="' + cp[0].toFixed(1) + '" cy="' + cp[1].toFixed(1) + '" r="' + r.toFixed(1) +
          '" fill="none" stroke="rgba(46,68,64,.4)" stroke-width="1" stroke-dasharray="4 5"/>';
        if (cp[1] - r > 10) {
          svg += '<text class="ms-ringl" x="' + (cp[0] + 3).toFixed(1) + '" y="' + (cp[1] - r - 3).toFixed(1) + '">' +
            (m < 1000 ? m + "m" : (m / 1000) + "km") + "</text>";
        }
      });
      world.innerHTML = svg;
    } else if (world.innerHTML) {
      world.innerHTML = "";
    }
    var nm = LANG === "en" ? (st.e || st.n) : (st.k || st.n);
    var sp = msPoint(st.ll[0], st.ll[1]);
    var out = '<div class="ms-st" id="msSt" style="left:' + sp[0].toFixed(1) + "px;top:" + sp[1].toFixed(1) + 'px">' +
      '<i></i><span>' + esc(nm) + "</span></div>";
    /* the names would pile up on each other around a busy station: the nearest gets the
       room right of its dot, the next tries left, then above and below, and a name with
       no clear room keeps its dot and its title only */
    var taken = [{ x: sp[0] + 19, y: sp[1] - 10, w: textW(nm, 11) + 12, h: 20 }];
    MS.near.forEach(function (p) {
      var q = msPoint(p.lat, p.lon);
      var lbl = p.name.length > 10 ? p.name.slice(0, 9) + "…" : p.name;
      var w = Math.min(96, textW(lbl, 10) + 8), h = 14;
      var cands = [[13, 0], [-w - 13, 0], [13, 10], [-w - 13, 10], [13, -10], [-w - 13, -10]];
      var spot = null;
      for (var ci = 0; ci < cands.length && !spot; ci++) {
        var x = q[0] + cands[ci][0], y = q[1] + cands[ci][1] - h / 2;
        if (x < 1 || y < 1 || x + w > W - 1 || y + h > H - 1) continue;
        var hit = false;
        for (var j = 0; j < taken.length && !hit; j++) {
          var r = taken[j];
          if (x < r.x + r.w && x + w > r.x && y < r.y + r.h && y + h > r.y) hit = true;
        }
        if (!hit) spot = { x: x, y: y };
      }
      if (spot) taken.push({ x: spot.x, y: spot.y, w: w, h: h });
      out += '<button type="button" class="ms-pin g' + (p.grade || 3) + '" data-open="' + esc(p.id) + '" style="left:' + q[0].toFixed(1) +
        "px;top:" + q[1].toFixed(1) + 'px" title="' + esc(p.name) + " · " + esc(msDist(p.m)) + '" aria-label="' + esc(p.name) + ' — ' + esc(msDist(p.m)) + '">' +
        '<i></i>' +
        (spot ? '<span style="left:' + (spot.x - q[0] + 5.5).toFixed(1) + "px;top:" + (spot.y - q[1] + 5.5).toFixed(1) + 'px">' + esc(lbl) + "</span>" : "") +
        "</button>";
    });
    if (me) {
      var mp = msPoint(me.lat, me.lon);
      out += '<div class="me-pin ms-me" id="msMeDot" aria-hidden="true" style="left:' + mp[0].toFixed(1) + "px;top:" +
        mp[1].toFixed(1) + 'px"><i class="me-halo"></i><i class="me-core"></i></div>';
    }
    pins.innerHTML = out;
  }

  /* ---------------------------------------------------------------- tab 6 */
  function guidesPanel() {
    return '<div class="card">' +
      '<div class="gtabs" id="gCats"></div>' +
      '<div id="guideList"></div></div>' +
      '<section class="card mt"><h3>' + T.guides.faq + '</h3><div id="faqList"></div></section>' +
      '<section class="card mt"><h3>' + T.guides.sos + "</h3>" +
        '<div class="chips" style="margin-top:4px"><button class="btn" id="sosOpen" type="button">' + T.guides.sos + "</button>" +
        '<button class="btn" type="button" data-fb-open>' + T.guides.feedback + "</button></div>" +
        '<div id="sosInline" style="margin-top:8px"></div></section>';
  }
  var gCat = "all";
  function renderGuides() {
    var host = $("#guideList");
    if (!host) return;
    /* 2026-12-26 (#29444): 가이드·FAQ 탭은 지역 선택과 상관없이 그 나라의 전체 가이드를
       통합 목록으로 둔다. 지역 전용 가이드는 «지역 선택» 시 장소 목록 위 «지역 가이드 N편» 칩에 뜬다. */
    var list = (D.guides || []).slice();
    var cats = [];
    list.forEach(function (g) { if (g.cat && cats.indexOf(g.cat) < 0) cats.push(g.cat); });
    var tabs = $("#gCats");
    if (tabs) {
      tabs.innerHTML = '<button type="button" class="chip" data-gcat="all" aria-pressed="' + (gCat === "all") + '">' + T.guides.all + " " + list.length + "</button>" +
        cats.map(function (c) {
          var n = list.filter(function (g) { return g.cat === c; }).length;
          return '<button type="button" class="chip" data-gcat="' + esc(c) + '" aria-pressed="' + (gCat === c) + '">' + esc(c) + " " + n + "</button>";
        }).join("");
    }
    var show = list.filter(function (g) { return gCat === "all" || g.cat === gCat; });
    host.innerHTML = show.map(function (g) {
      return '<details class="guide" id="' + esc(g.id) + '"><summary><span><span class="gt">' + esc(g.title) + '</span><span class="gs">' + esc(g.summary) + "</span></span>" +
        '<span class="gc">' + (g.scope === "common" ? T.guides.common + " · " : (cityName(g.city) ? esc(cityName(g.city)) + " · " : "")) + esc(g.cat || "") + "</span></summary>" +
        '<div class="gbody">' + (g.img ? '<img class="gthumb" src="' + esc(g.img) + '" alt="' + esc(g.imgAlt || g.title) + '" width="1100" height="733" loading="lazy" decoding="async" onerror="this.style.display=&quot;none&quot;">' : '') + '<p>' + esc(g.body) + '</p><p><a href="' + esc(g.page) + '">' + T.guides.read + " →</a></p>" +
        ((g.alts || []).length ? '<p class="tiny">' + T.guides.altVersions + " " + g.alts.map(function (a) {
          return '<a href="' + esc(a.page) + '">' + esc(cityName(a.city)) + "</a>";
        }).join(" · ") + "</p>" : "") + "</div></details>";
    }).join("") || '<div class="emptyhint">' + T.guides.empty + "</div>";
    var faq = $("#faqList");
    var faqs = (state.cityData.faq && state.cityData.faq.length) ? state.cityData.faq : (D.faq || []);
    if (faq) {
      faq.innerHTML = faqs.map(function (f) {
        return '<details class="faq"><summary>' + esc(f.q) + '</summary><div class="a">' + esc(f.a) + "</div></details>";
      }).join("");
    }
    var inline = $("#sosInline");
    if (inline) {
      inline.innerHTML = (D.sos || []).slice(0, 2).map(function (s) {
        return '<div class="emg"><div><b>' + esc(s.number) + "</b> <span>" + esc(s.label) + "</span></div></div>";
      }).join("");
    }
  }
  function openSos() {
    var dlg = $("#sosDlg");
    $("#sosBody").innerHTML = (D.sos || []).map(function (s) {
      return '<div class="emg"><div><b>' + esc(s.number) + "</b> <span>" + esc(s.label) + '</span><br><span class="tiny">' + esc(s.note || "") + "</span></div></div>";
    }).join("") +
      "<h4>" + T.guides.phrases + "</h4>" + (D.phrases || []).map(function (p) {
        return '<div class="row"><span class="n">' + esc(p.meaning) + '<small>' + esc(p.local) + '</small></span><span class="v">' + esc(p.say) + "</span></div>";
      }).join("");
    if (typeof dlg.showModal === "function") { if (!dlg.open) dlg.showModal(); } else dlg.setAttribute("open", "");
    resetDlgScrollNow(dlg);
  }

  /* ---------------------------------------------------------------- interpreter */
  /* 실전 대면 통역기. 페이지의 언어(한/영)와 국가(중/일)에서 언어쌍을 스스로 잡는다:
     ko↔zh-CN, en↔zh-CN, ko↔ja, en↔ja. 번역은 키 없이 부를 수 있고 CORS를 열어 둔
     무료 MyMemory로 하고, 앱 안(offline)에서는 같은 일을 대신 해 주는 미니앱
     백엔드(api/translate)를 거친다. 원터치 회화는 페이지에 미리 들어 있어
     인터넷이 없어도 큰 글씨와 발음이 바로 나온다. */
  var ITR_API = "https://api.mymemory.translated.net/get";
  var ITR_PH = {
    cn: {
      out: [
        { ko: "여기로 가 주세요", en: "Please take me here", local: "请带我去这里。" },
        { ko: "이 주소로 가 주세요", en: "Please take me to this address", local: "请带我去这个地址。" },
        { ko: "여기서 세워 주세요", en: "Please stop here", local: "请在这里停车。" },
        { ko: "얼마예요?", en: "How much is it?", local: "多少钱？" },
        { ko: "카드 되나요?", en: "Can I pay by card?", local: "可以刷卡吗？" },
        { ko: "영수증 주세요", en: "A receipt, please", local: "请给我发票。" },
        { ko: "계산서 주세요", en: "The bill, please", local: "请买单。" },
        { ko: "덜 맵게 해 주세요", en: "Not too spicy, please", local: "请少放辣。" },
        { ko: "이거 추천해 주세요", en: "What do you recommend?", local: "请推荐一下。" },
        { ko: "가장 가까운 지하철역이 어디예요?", en: "Where is the nearest subway station?", local: "最近的地铁站在哪里？" },
        { ko: "화장실이 어디예요?", en: "Where is the restroom?", local: "洗手间在哪里？" },
        { ko: "물 한 병 주세요", en: "A bottle of water, please", local: "请给我一瓶水。" },
        { ko: "천천히 말해 주세요", en: "Please speak slowly", local: "请说慢一点。" },
        { ko: "사진 찍어 주세요", en: "Could you take a photo?", local: "请帮我拍张照片。" }
      ],
      in: [
        { ko: "도착했어요", en: "We have arrived", local: "到了。" },
        { ko: "현금이에요, 카드예요?", en: "Cash or card?", local: "现金还是刷卡？" },
        { ko: "카드는 안 됩니다", en: "Cards are not accepted", local: "不能刷卡。" },
        { ko: "영수증 필요하세요?", en: "Do you need a receipt?", local: "要发票吗？" },
        { ko: "차가 막혀서 늦어요", en: "Traffic is heavy", local: "堵车了。" },
        { ko: "잠시만 기다려 주세요", en: "One moment, please", local: "请稍等。" }
      ]
    },
    jp: {
      out: [
        { ko: "여기로 가 주세요", en: "Please take me here", local: "ここへ行ってください。" },
        { ko: "이 주소로 가 주세요", en: "Please take me to this address", local: "この住所へ行ってください。" },
        { ko: "여기서 세워 주세요", en: "Please stop here", local: "ここで止めてください。" },
        { ko: "얼마예요?", en: "How much is it?", local: "いくらですか？" },
        { ko: "카드 되나요?", en: "Can I pay by card?", local: "カードは使えますか？" },
        { ko: "영수증 주세요", en: "A receipt, please", local: "レシートをください。" },
        { ko: "계산서 주세요", en: "The bill, please", local: "お会計をお願いします。" },
        { ko: "덜 맵게 해 주세요", en: "Not too spicy, please", local: "辛さは控えめにしてください。" },
        { ko: "이거 추천해 주세요", en: "What do you recommend?", local: "おすすめは何ですか？" },
        { ko: "가장 가까운 역이 어디예요?", en: "Where is the nearest station?", local: "一番近い駅はどこですか？" },
        { ko: "화장실이 어디예요?", en: "Where is the restroom?", local: "トイレはどこですか？" },
        { ko: "물 한 병 주세요", en: "A bottle of water, please", local: "お水を一本ください。" },
        { ko: "천천히 말해 주세요", en: "Please speak slowly", local: "ゆっくり話してください。" },
        { ko: "사진 찍어 주세요", en: "Could you take a photo?", local: "写真を撮ってもらえますか？" }
      ],
      in: [
        { ko: "도착했어요", en: "We have arrived", local: "着きました。" },
        { ko: "현금이에요, 카드예요?", en: "Cash or card?", local: "現金ですか、カードですか？" },
        { ko: "카드는 안 됩니다", en: "Cards are not accepted", local: "カードは使えません。" },
        { ko: "영수증 필요하세요?", en: "Do you need a receipt?", local: "レシートは必要ですか？" },
        { ko: "차가 막혀서 늦어요", en: "Traffic is heavy", local: "渋滞しています。" },
        { ko: "잠시만 기다려 주세요", en: "One moment, please", local: "少々お待ちください。" }
      ]
    }
  };
  var itrCache = {};
  var itrState = { mode: "out", big: "", small: "", spoken: "", spokenLang: "", showing: false, busy: false, rec: null };

  function itrUserLang() {
    return LANG === "en"
      ? { code: "en", speak: "en-US", name: "English", flag: "🇺🇸" }
      : { code: "ko", speak: "ko-KR", name: "한국어", flag: "🇰🇷" };
  }
  function itrLocalLang() {
    if (D.meta.key === "kr") return { code: "ko", speak: "ko-KR", name: LANG === "en" ? "Korean" : "한국어", flag: "🇰🇷" };
    return D.meta.key === "jp"
      ? { code: "ja", speak: "ja-JP", name: LANG === "en" ? "Japanese" : "일본어", flag: "🇯🇵" }
      : { code: "zh-CN", speak: "zh-CN", name: LANG === "en" ? "Chinese" : "중국어", flag: "🇨🇳" };
  }
  function itrPair() {
    var u = itrUserLang(), l = itrLocalLang();
    return itrState.mode === "out" ? u.code + "|" + l.code : l.code + "|" + u.code;
  }
  function itrPhrases() { return ((ITR_PH[D.meta.key] || ITR_PH.cn)[itrState.mode]) || []; }
  function itrClean(t) {
    return String(t == null ? "" : t)
      .replace(/&quot;/g, '"').replace(/&#0?39;/g, "'").replace(/&apos;/g, "'")
      .replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&amp;/g, "&")
      .replace(/\s+/g, " ").trim();
  }

  function itrDialog() {
    return '<dialog id="itrDlg" aria-label="' + esc(T.itr.title) + '">' +
      '<div class="dlg-h"><div class="t"><span class="k">FIELD NOTE · INTERPRETER</span><h3>' + esc(T.itr.title) +
        ' <small id="itrPair"></small></h3></div>' +
      '<button class="dlg-x" data-close type="button" aria-label="' + esc(T.places.close) + '">✕</button></div>' +
      '<div class="dlg-body itr-body">' +
        '<div class="itr-mode" role="group" aria-label="' + esc(T.itr.dirLabel) + '">' +
          '<button type="button" data-itr-mode="out" aria-pressed="true"></button>' +
          '<button type="button" data-itr-mode="in" aria-pressed="false"></button>' +
        '</div>' +
        '<div class="itr-stage">' +
          '<p class="itr-big" id="itrBig"></p>' +
          '<p class="itr-small" id="itrSmall"></p>' +
          '<div class="itr-acts">' +
            '<button class="btn sm" id="itrSpeak" type="button"></button>' +
            '<button class="btn sm" id="itrShow" type="button"></button>' +
          '</div>' +
        '</div>' +
        '<h4 id="itrPhH"></h4>' +
        '<div class="itr-ph" id="itrChips"></div>' +
        '<div class="itr-in">' +
          '<label class="field"><span id="itrInLabel"></span><textarea id="itrText" rows="2"></textarea></label>' +
          '<div class="chips">' +
            '<button class="btn" id="itrMic" type="button"></button>' +
            '<button class="btn primary" id="itrGo" type="button"></button>' +
          '</div>' +
          '<p class="tiny" id="itrMsg" role="status"></p>' +
        '</div>' +
        '<p class="tiny itr-note" id="itrNote"></p>' +
      '</div></dialog>';
  }

  function itrBoot() {
    if (D.meta && D.meta.key === "kr") return;   /* 한국 안에서는 통역기가 할 일이 없다 */
    itrState = { mode: "out", big: "", small: "", spoken: "", spokenLang: "", showing: false, busy: false, rec: null };
    var dlg = $("#itrDlg");
    if (dlg) { dlg.classList.remove("showcase"); closeDlg(dlg); }
    itrPaint();
    bindItr();
  }

  function itrPaint() {
    var dlg = $("#itrDlg");
    if (!dlg) return;
    var u = itrUserLang(), l = itrLocalLang();
    var out = itrState.mode === "out";
    dd("#itrPair", u.flag + " " + u.name + " ↔ " + l.flag + " " + l.name);
    $$("#itrDlg [data-itr-mode]").forEach(function (b) {
      var on = b.getAttribute("data-itr-mode") === itrState.mode;
      b.classList.toggle("on", on);
      b.setAttribute("aria-pressed", on ? "true" : "false");
      b.textContent = b.getAttribute("data-itr-mode") === "out" ? T.itr.modeOut(u.name, l.name) : T.itr.modeIn(l.name, u.name);
    });
    dd("#itrInLabel", (out ? T.itr.inputOut : T.itr.inputIn) + " · " + (out ? u.name : l.name));
    var tx = $("#itrText");
    if (tx) tx.setAttribute("placeholder", out ? T.itr.phOut : T.itr.phIn);
    dd("#itrMic", out ? T.itr.micSay : T.itr.micListen);
    dd("#itrGo", T.itr.go);
    dd("#itrPhH", out ? T.itr.chipsOut : T.itr.chipsIn);
    dd("#itrNote", T.itr.note);
    dd("#itrSpeak", T.itr.speak);
    dd("#itrShow", itrState.showing ? T.itr.showBack : T.itr.show);
    var big = $("#itrBig"), small = $("#itrSmall");
    if (big) {
      big.textContent = itrState.big || T.itr.big;
      big.classList.toggle("empty", !itrState.big);
      big.setAttribute("lang", itrState.big ? (out ? l.speak : u.speak) : LANG);
    }
    if (small) small.textContent = itrState.big ? (itrState.small ? (out ? u.name : l.name) + " · " + itrState.small : "") : T.itr.bigHint;
    var host = $("#itrChips");
    if (host) {
      host.innerHTML = itrPhrases().map(function (p, i) {
        var meaning = LANG === "en" ? p.en : p.ko;
        return '<button type="button" class="itr-chip" data-itr-ph="' + i + '">' +
          '<b>' + esc(out ? p.local : meaning) + '</b><small>' + esc(out ? meaning : p.local) + "</small></button>";
      }).join("");
    }
  }
  function dd(sel, text) {
    var el = $(sel);
    if (el) el.textContent = text;
  }

  function bindItr() {
    var open = $("#itrOpen");
    if (open) open.addEventListener("click", function () {
      var d = $("#itrDlg");
      if (!d) return;
      if (typeof d.showModal === "function") { if (!d.open) d.showModal(); } else d.setAttribute("open", "");
      resetDlgScrollNow(d);
    });
    $$("#itrDlg [data-itr-mode]").forEach(function (b) {
      b.addEventListener("click", function () { itrMode(b.getAttribute("data-itr-mode")); });
    });
    var go = $("#itrGo"); if (go) go.addEventListener("click", itrRun);
    var mic = $("#itrMic"); if (mic) mic.addEventListener("click", itrMic);
    var sp = $("#itrSpeak");
    if (sp) sp.addEventListener("click", function () {
      var msg = $("#itrMsg");
      if (!itrState.spoken) { if (msg) msg.textContent = T.itr.speakFirst; return; }
      itrSay(itrState.spoken, itrState.spokenLang);
    });
    var sh = $("#itrShow"); if (sh) sh.addEventListener("click", function () { itrShowcase(!itrState.showing); });
    var chips = $("#itrChips");
    if (chips) chips.addEventListener("click", function (e) {
      var b = e.target.closest ? e.target.closest("[data-itr-ph]") : null;
      if (b) itrPick(parseInt(b.getAttribute("data-itr-ph"), 10) || 0);
    });
    var tx = $("#itrText");
    if (tx) tx.addEventListener("keydown", function (e) {
      if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); itrRun(); }
    });
  }

  function itrMode(m) {
    if (m !== "in") m = "out";
    if (itrState.mode === m) return;
    itrState.mode = m; itrState.big = ""; itrState.small = ""; itrState.spoken = "";
    var tx = $("#itrText"); if (tx) tx.value = "";
    var msg = $("#itrMsg"); if (msg) msg.textContent = "";
    if (itrState.rec) { try { itrState.rec.stop(); } catch (e) {} itrState.rec = null; }
    itrPaint();
  }

  function itrPick(i) {
    var p = itrPhrases()[i];
    if (!p) return;
    var u = itrUserLang(), l = itrLocalLang();
    var meaning = LANG === "en" ? p.en : p.ko;
    itrState.spoken = p.local; itrState.spokenLang = l.speak;
    if (itrState.mode === "out") { itrState.big = p.local; itrState.small = meaning; }
    else { itrState.big = meaning; itrState.small = p.local; }
    var msg = $("#itrMsg"); if (msg) msg.textContent = "";
    itrPaint();
    itrSay(p.local, l.speak);
  }

  function itrShowcase(on) {
    itrState.showing = !!on;
    var d = $("#itrDlg");
    if (d) d.classList.toggle("showcase", itrState.showing);
    dd("#itrShow", itrState.showing ? T.itr.showBack : T.itr.show);
  }

  function itrSay(text, lang) {
    if (!text || !window.speechSynthesis || !window.SpeechSynthesisUtterance) return;
    try {
      window.speechSynthesis.cancel();
      var u = new SpeechSynthesisUtterance(text);
      u.lang = lang || itrLocalLang().speak;
      u.rate = 0.92;
      var vs = window.speechSynthesis.getVoices() || [];
      var want = String(u.lang).split("-")[0].toLowerCase();
      var v = vs.filter(function (x) { return String(x.lang || "").toLowerCase().indexOf(want) === 0; })[0];
      if (v) u.voice = v;
      window.speechSynthesis.speak(u);
    } catch (e) {}
  }

  function itrTranslate(text, cb) {
    var lp = itrPair();
    var key = lp + "|" + text;
    if (itrCache[key]) { cb(null, itrCache[key]); return; }
    /* the app blocks every request but its own backend, so the same lookup goes
       through api/translate there; the open web calls MyMemory directly */
    var url = OFFLINE
      ? "api/translate?q=" + encodeURIComponent(text) + "&lp=" + encodeURIComponent(lp)
      : ITR_API + "?q=" + encodeURIComponent(text) + "&langpair=" + encodeURIComponent(lp);
    var opts = {}, timer = null, ctl = null;
    if (window.AbortController) {
      ctl = new AbortController();
      opts.signal = ctl.signal;
      timer = setTimeout(function () { try { ctl.abort(); } catch (e) {} }, 9000);
    }
    fetch(url, opts).then(function (r) { return r.json(); }).then(function (d) {
      if (timer) clearTimeout(timer);
      if (OFFLINE) {
        if (d && d.ok && d.text) { itrCache[key] = itrClean(d.text); cb(null, itrCache[key]); return; }
        cb(d && d.error === "quota" ? "quota" : (d && d.error === "network" ? "network" : "api"));
        return;
      }
      var t = itrClean(d && d.responseData && d.responseData.translatedText);
      if (d && (d.quotaFinished || /MYMEMORY WARNING/i.test(t))) { cb("quota"); return; }
      if (!t || (d && d.responseStatus && Number(d.responseStatus) !== 200)) { cb("api"); return; }
      itrCache[key] = t;
      cb(null, t);
    }).catch(function () {
      if (timer) clearTimeout(timer);
      cb("network");
    });
  }

  function itrRun() {
    if (itrState.busy) return;
    var box = $("#itrText"), msg = $("#itrMsg");
    var text = ((box && box.value) || "").trim();
    if (!text) { if (msg) msg.textContent = T.itr.empty; return; }
    var mode = itrState.mode;
    itrState.busy = true;
    var go = $("#itrGo"); if (go) go.disabled = true;
    if (msg) msg.textContent = T.itr.loading;
    itrTranslate(text, function (err, outText) {
      itrState.busy = false;
      var g = $("#itrGo"); if (g) g.disabled = false;
      var m = $("#itrMsg");
      if (err) {
        if (m) m.textContent = err === "quota" ? T.itr.errQuota : (err === "network" ? T.itr.errNet : T.itr.errApi);
        return;
      }
      if (m) m.textContent = "";
      itrState.big = outText;
      itrState.small = text;
      itrState.spoken = mode === "out" ? outText : text;
      itrState.spokenLang = itrLocalLang().speak;
      itrPaint();
      var body = $("#itrDlg .itr-body");
      if (body) body.scrollTop = 0;                 /* 번역 결과가 큰 글씨 자리에 보이도록 */
      itrSay(itrState.spoken, itrState.spokenLang);
    });
  }

  function itrMic() {
    var msg = $("#itrMsg");
    var SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    var btn = $("#itrMic");
    if (!SR) { if (msg) msg.textContent = T.itr.noMic; return; }
    if (itrState.rec) {
      try { itrState.rec.stop(); } catch (e) {}
      itrState.rec = null;
      if (btn) btn.classList.remove("on");
      return;
    }
    var u = itrUserLang(), l = itrLocalLang();
    var rec;
    try { rec = new SR(); } catch (e) { if (msg) msg.textContent = T.itr.noMic; return; }
    rec.lang = itrState.mode === "out" ? u.speak : l.speak;
    rec.interimResults = true;
    rec.continuous = false;
    rec.maxAlternatives = 1;
    itrState.rec = rec;
    if (btn) btn.classList.add("on");
    if (msg) msg.textContent = T.itr.micOn;
    rec.onresult = function (e) {
      var t = "", fin = false;
      for (var i = 0; i < e.results.length; i++) {
        t += e.results[i][0].transcript;
        if (e.results[i].isFinal) fin = true;
      }
      var box = $("#itrText");
      if (box) box.value = t;
      if (fin) itrRun();
    };
    rec.onerror = function (ev) {
      var m = $("#itrMsg");
      if (m) m.textContent = (ev && ev.error === "not-allowed") ? T.itr.micDenied : T.itr.noMic;
    };
    rec.onend = function () {
      itrState.rec = null;
      var b = $("#itrMic"); if (b) b.classList.remove("on");
    };
    try { rec.start(); } catch (e) { if (msg) msg.textContent = T.itr.noMic; }
  }

  /* ---------------------------------------------------------------- region picker (2026-12-27 v2.3.0) */
  /* 상단 «지역 선택» 팝업 — 지도 자체가 고른 국가·성·시로 부드럽게 확대(viewBox)되고, 다음 단계의
     지역 폴리곤이 그 위에 나타난다. 팝업 안에서 고르고 해제하는 것은 «초안(draft)» 에만 반영되고,
     헤더의 «저장» 을 누를 때 한 번에 메인 화면(상단 바·장소 목록·지도)에 적용된다.
       · 국가(중국·일본) 클릭 = 즉시 그 나라 안으로 확대 이동 (헤더의 국가 배지 = 나라 전체 선택)
       · 지역 한 번 = 초안에서 선택/해제 · 두 번 = 하위로 확대 (미저장 변경이 있으면 저장 확인)
       · 3단계 색 — 미선택: 연한 자기 색 · 일부 선택(하위 일부만): 빗금 · 전체 선택: 진한 자기 색
       · × · 바깥 · Esc 로 닫을 때 초안에 저장하지 않은 변경이 있으면 먼저 묻는다
       · 하단 = 지금까지 고른 지역 목록 (× 로 취소, 이름을 누르면 지도에서 그 지역을 강조·이동)
       · 검색 = 지역만(장소 제외) · 빈 칸을 누르거나 마우스를 올리면 이 단계에서 고를 수 있는 목록
     폴리곤·빗금 패턴·세계지도는 모두 hub.js 안에 인라인 — CDN·미니앱에서도 끊기지 않는다. */

  var ADMIN_COLS = ["#c8553d", "#2f7a55", "#3b6ea5", "#b07a1f", "#7a4f9e", "#2a8a8a",
    "#a3467a", "#587a2c", "#9a5b2c", "#445e7e", "#8a6b16", "#2e7d6b"];

  var ADMIN = {
    tree: null,
    path: "",
    q: "",
    open: false,
    focusKey: "",
    hoverKey: "",
    draft: [],
    drop: "",
    confirm: null,
    vb: null,
    vbPrev: null,
    anim: null,
    lastClick: null,
    timer: null,
    suppress: 0,
    dragged: false
  };

  var ADMIN_WORLD = {"view":[360,210],"land":"M360,148 360,149 359,149 359,149 360,148ZM358,150 359,150 359,151 357,151 358,150 358,150ZM214,126 218,129 219,131 219,133 219,134 219,137 220,139 217,142 215,141 214,138 211,137 209,133 209,131 211,129 210,126 214,126ZM171,83 171,86 168,86 168,90 167,90 167,93 163,93 163,93 163,93 165,92 166,89 167,88 169,84 171,84 171,83ZM57,52 53,49 52,47 51,46 51,45 49,44 50,42 48,41 45,36 43,37 41,35 39,35 39,21 43,22 46,21 50,20 51,21 52,20 54,21 56,20 56,22 59,21 65,22 66,23 65,24 67,24 70,24 71,25 72,24 71,23 72,23 74,22 76,24 79,24 82,24 81,23 82,23 84,23 84,25 85,24 85,24 86,22 84,21 84,19 85,18 87,19 88,20 88,21 89,21 89,23 91,22 92,23 92,24 93,25 94,23 94,21 97,21 99,22 98,23 99,25 97,26 94,26 93,28 89,30 89,31 88,31 86,34 85,37 87,37 88,40 89,40 95,42 98,43 98,45 100,48 101,46 100,43 102,43 103,41 103,38 101,37 103,36 102,32 106,32 109,34 110,34 111,37 112,38 114,37 115,35 119,40 118,41 123,43 123,45 124,45 124,47 120,50 114,50 109,55 111,53 115,51 116,52 115,53 116,56 117,57 118,56 119,55 120,56 119,57 114,60 114,58 116,57 113,57 112,57 112,55 111,54 108,58 105,58 103,60 101,60 101,61 98,63 97,62 98,60 97,57 92,53 88,53 86,52 85,51 85,52 57,52ZM96,32 98,31 97,32 96,32ZM100,17 99,15 102,15 104,17 100,17ZM86,13 86,14 83,13 85,12 86,13ZM83,8 84,8 84,9 82,9 81,8 83,8ZM92,14 88,14 87,12 86,11 83,11 83,10 88,11 89,11 89,12 91,12 99,12 100,13 98,14 92,14ZM69,9 70,9 68,10 66,9 69,9ZM69,8 70,8 67,8 69,8ZM124,48 123,51 124,50 125,50 124,51 127,51 126,52 127,52 127,54 127,55 126,55 126,54 125,55 124,55 125,54 124,54 121,54 121,52 123,49 124,48 124,48ZM96,28 100,30 99,30 97,29 94,31 94,30 93,30 94,30 94,27 96,28ZM101,17 102,17 106,18 106,19 108,18 111,20 113,22 111,23 115,24 117,25 118,25 116,28 113,26 112,26 112,27 115,29 115,30 115,32 111,30 114,33 109,31 105,29 102,29 101,29 102,28 106,27 106,26 107,25 107,24 103,22 104,22 101,20 99,21 91,20 90,20 92,19 90,19 90,17 92,15 94,15 93,16 94,17 95,16 98,15 99,17 99,18 101,17ZM85,15 89,15 86,18 85,18 84,16 85,15ZM57,12 61,10 64,9 63,11 59,12 57,12ZM47,44 48,44 48,46 49,47 47,45 47,44 47,44ZM75,7 79,8 80,9 75,8 76,8 75,7ZM56,52 54,52 52,50 52,49 54,50 56,52ZM58,14 62,15 64,16 61,17 60,19 57,19 54,18 56,15 55,14 58,14ZM72,12 74,12 74,13 74,13 68,14 66,14 68,13 62,13 65,11 71,13 70,11 70,11 71,11 72,12ZM73,16 75,17 76,19 79,21 79,21 77,21 78,22 78,23 74,22 67,23 66,22 64,22 63,21 68,20 62,20 62,19 64,19 61,18 62,17 65,16 66,16 65,17 68,16 69,17 70,16 72,18 72,18 72,16 73,16ZM80,17 78,16 80,15 83,15 82,16 83,17 83,18 81,19 78,17 78,17 80,17ZM73,15 76,16 75,17 73,15ZM82,11 82,11 82,13 80,13 79,13 79,12 77,12 77,11 82,11ZM84,5 86,4 85,4 88,4 92,5 94,7 91,8 87,8 86,8 87,7 85,7 83,6 84,5ZM88,3 94,2 97,2 98,2 101,1 118,2 112,4 115,4 109,6 103,7 104,7 104,7 105,8 100,10 102,11 99,12 91,11 90,10 92,10 92,9 95,10 92,8 95,7 93,6 98,5 92,5 88,3ZM105,24 103,25 103,24 104,23 105,24 105,24ZM84,21 84,22 84,23 80,22 82,20 84,21ZM116,55 116,55 118,56 117,56 116,56 116,55ZM57,52 85,52 85,51 86,52 88,53 92,53 97,57 98,60 97,62 97,63 101,61 101,60 103,60 105,58 108,58 111,54 112,55 112,57 113,58 110,60 109,62 110,63 106,64 108,64 106,64 105,67 104,66 105,67 104,69 104,66 104,68 103,68 104,68 104,72 99,78 100,84 100,87 99,87 98,86 96,80 95,80 94,79 90,80 91,81 87,80 85,81 83,83 82,86 81,85 79,81 78,80 77,81 76,81 73,77 69,78 65,76 63,76 61,74 59,73 56,65 56,57 55,53 57,53 57,55 57,52ZM25,95 25,95 24,96 24,95 24,94 25,95ZM14,35 14,36 13,35 14,35ZM27,38 28,39 26,40 25,39 27,38ZM39,21 39,35 41,35 43,37 45,36 48,41 50,42 49,43 48,42 46,38 43,38 40,36 33,34 32,34 32,36 28,37 29,34 30,34 29,34 26,36 27,37 26,38 22,41 15,44 22,39 23,37 21,38 20,37 18,37 18,36 17,36 16,36 15,35 14,33 14,32 15,31 17,31 19,30 18,29 19,28 15,29 12,27 16,26 16,26 16,27 18,26 13,23 14,22 16,22 18,20 23,19 26,20 39,21ZM8,30 11,31 10,31 8,31 8,30ZM267,51 266,53 265,55 263,54 262,57 260,58 261,60 260,62 259,61 254,60 253,61 251,61 249,64 247,63 246,61 245,60 242,60 239,57 236,58 236,63 234,62 233,62 233,61 231,60 230,58 231,58 231,57 233,57 233,55 231,55 229,56 228,54 226,53 228,50 229,50 229,49 231,48 232,48 236,49 237,49 240,49 241,49 242,48 240,47 242,46 241,45 241,44 245,44 249,42 251,43 251,44 254,44 253,45 257,44 257,44 260,49 261,48 262,49 263,49 266,51 267,51 267,51ZM236,63 236,58 239,57 242,60 245,60 246,61 247,63 248,63 248,64 251,62 250,63 253,64 252,65 251,65 251,64 249,64 249,66 248,66 248,68 248,69 247,69 247,68 244,67 242,65 242,63 240,63 240,62 239,61 237,62 237,63 236,63ZM321,128 325,130 326,132 328,133 327,135 331,140 328,139 326,136 325,136 323,136 323,138 323,138 321,138 321,128ZM333,130 333,131 331,128 333,130ZM331,133 330,134 328,133 330,132 330,132 330,132 331,132 332,130 332,130 332,131 331,133ZM335,132 336,134 336,134 335,132 335,132ZM321,128 321,138 320,136 318,137 319,135 318,132 314,129 313,130 312,128 314,128 312,127 311,126 312,125 314,125 314,128 315,129 317,127 321,128ZM305,137 304,139 304,140 304,138 305,137ZM298,118 297,119 299,123 298,123 298,125 297,126 296,130 296,130 295,130 293,129 292,129 292,129 290,129 289,124 290,121 291,123 293,122 294,122 295,122 296,118 298,118ZM309,128 310,129 311,130 308,129 308,128 309,128ZM307,130 306,129 307,129 307,130ZM308,121 309,123 308,126 307,123 308,121ZM303,123 305,122 304,124 300,124 300,125 301,126 303,125 302,127 303,132 303,133 302,132 303,131 301,131 301,128 300,129 300,132 300,133 299,129 299,128 300,124 301,122 303,123ZM300,139 299,138 300,138 301,139 300,139ZM301,137 303,136 303,137 300,137 301,136 301,137ZM298,137 299,137 297,138 298,136 298,137ZM288,134 289,134 291,134 291,134 293,134 293,135 296,137 295,137 285,134 286,133 288,134ZM284,126 285,128 286,129 286,133 285,133 283,130 279,122 275,116 277,116 281,121 282,121 282,122 284,124 283,125 284,126ZM111,202 112,204 115,205 114,206 111,205 111,202ZM122,169 122,175 123,176 123,179 122,181 121,181 118,182 118,184 117,185 115,185 115,186 116,187 116,186 117,187 115,189 114,191 113,192 112,193 114,194 114,195 111,199 112,202 108,201 108,199 107,199 107,197 108,196 109,190 108,187 109,182 109,181 109,178 110,175 109,171 110,166 112,164 112,160 113,160 114,157 115,157 116,158 116,157 117,157 119,160 122,161 121,164 124,165 126,162 126,164 122,169ZM111,202 111,205 113,205 112,206 109,206 105,202 109,204 110,203 111,202ZM110,150 112,153 111,154 112,158 113,158 113,160 112,160 112,164 110,166 109,171 110,175 109,178 109,181 109,182 108,187 109,190 108,196 107,197 107,199 108,199 108,201 111,202 109,202 109,204 105,202 104,196 106,194 104,193 105,192 106,189 107,190 107,187 107,187 106,188 106,188 107,182 106,179 109,172 109,167 110,156 110,151 110,150ZM209,131 211,137 209,137 208,142 210,142 210,144 209,144 207,141 207,142 204,140 202,141 202,135 200,134 199,136 197,136 196,133 192,133 192,133 194,131 195,132 196,129 196,127 198,125 199,118 199,117 202,118 203,117 206,116 207,116 208,118 210,117 211,121 210,123 209,128 209,131ZM222,127 221,125 221,120 222,118 225,117 229,110 229,107 231,106 231,111 229,116 222,127ZM219,131 218,129 214,126 215,121 214,118 215,116 216,118 218,119 220,119 221,118 222,118 221,120 221,125 222,127 220,128 219,131ZM205,112 203,111 204,109 202,106 203,101 204,101 204,95 205,95 205,92 217,92 217,97 218,98 217,99 216,104 214,109 214,111 213,106 212,107 212,108 211,110 210,109 209,110 207,110 206,109 205,109 204,111 205,112ZM204,95 204,101 203,101 202,106 203,108 201,110 199,111 198,113 195,113 195,111 194,110 194,109 195,109 195,105 194,104 194,103 194,101 195,100 196,94 195,90 196,90 204,95ZM108,95 108,98 106,97 108,97 107,95 108,95ZM108,98 108,95 110,95 112,97 111,97 109,97 109,98 108,98ZM359,19 360,18 360,19 359,19ZM229,56 227,58 229,62 228,63 225,61 220,60 217,57 218,56 218,55 219,55 218,55 218,54 220,53 220,51 215,49 214,47 212,47 211,46 213,45 211,43 211,42 208,41 207,39 207,37 209,35 208,35 212,31 210,30 210,29 210,28 210,27 209,25 210,24 208,23 209,22 212,21 217,22 221,24 221,25 218,27 213,26 215,27 215,29 217,30 217,28 217,28 220,29 220,28 220,27 222,26 224,27 225,26 223,23 226,23 227,24 226,24 226,25 226,26 234,22 234,22 233,23 239,22 240,23 241,22 240,21 241,21 244,21 249,24 249,23 248,22 247,22 247,19 250,16 253,17 253,17 252,19 253,20 253,22 254,23 251,26 252,26 255,24 254,23 255,22 254,22 254,21 254,20 253,19 255,18 255,17 256,17 255,19 256,19 256,18 258,17 260,17 262,18 261,15 267,15 266,14 267,13 273,12 277,12 281,11 282,10 284,9 286,10 285,10 287,10 287,11 291,11 294,12 294,13 289,15 293,15 294,16 296,15 303,16 303,15 307,15 309,16 309,17 308,18 311,20 312,18 314,19 320,19 319,17 320,16 330,17 333,19 339,19 340,20 340,21 341,22 348,21 350,23 351,22 350,21 350,21 356,21 360,22 360,28 357,29 359,31 359,32 357,32 354,33 350,36 349,35 346,36 346,35 344,36 342,38 343,39 343,41 342,41 342,42 342,43 340,44 340,46 339,46 338,47 337,49 335,42 336,40 337,39 338,38 344,34 344,32 343,32 343,33 340,35 339,33 337,33 334,36 335,37 331,37 331,36 330,36 329,37 322,37 315,43 317,43 318,45 319,44 320,44 321,46 320,53 315,60 314,61 312,60 311,62 311,58 313,57 315,53 311,54 309,51 308,51 306,46 304,45 301,45 300,46 301,47 299,50 298,51 294,50 291,52 288,51 287,50 284,50 282,50 282,48 279,47 277,51 272,49 267,51 267,51 266,51 263,49 262,49 261,48 260,49 257,44 257,44 253,45 254,44 251,44 251,43 249,42 245,44 241,44 241,45 242,46 240,47 242,48 241,49 240,49 237,49 236,49 232,48 231,48 229,49 229,50 228,50 226,53 228,54 229,56ZM274,4 276,4 278,5 280,6 280,8 275,7 271,5 274,4ZM283,7 285,8 285,8 279,9 281,7 283,7ZM319,12 325,12 324,14 319,14 317,13 318,12 319,12ZM328,13 331,13 330,14 326,13 328,13ZM320,16 322,15 324,16 320,16ZM225,5 232,5 228,6 227,6 227,5 225,5ZM203,44 200,44 201,43 203,43 203,44ZM234,15 236,14 236,13 241,11 248,10 249,11 238,14 235,17 236,18 238,20 234,20 233,19 232,19 231,18 232,17 232,17 234,15 234,15ZM323,45 325,52 323,51 323,53 324,56 323,55 322,56 322,45 323,44 323,45ZM5,25 5,26 6,26 5,25 8,25 10,27 7,27 7,29 4,28 4,28 2,28 1,26 0,27 1,28 0,28 0,22 5,25ZM1,19 0,19 0,18 2,19 1,19ZM213,56 217,57 214,59 214,58 212,57 213,56ZM119,201 121,200 122,200 121,201 120,201 119,202 119,201ZM195,6 197,6 202,7 199,8 197,11 196,11 194,10 195,9 191,8 190,6 193,6 195,6ZM211,21 209,22 209,21 208,20 206,21 205,23 201,22 200,22 200,23 198,23 198,24 197,24 194,28 194,30 193,29 192,31 193,34 192,35 191,37 190,36 188,38 187,38 186,38 185,33 191,29 195,24 199,21 203,20 205,19 208,19 211,20 210,20 211,21ZM207,6 206,7 203,7 197,5 203,5 207,6ZM205,9 202,10 201,9 201,9 201,8 203,8 205,9ZM133,2 141,1 153,1 159,2 148,3 155,3 157,3 158,3 157,4 164,3 167,3 168,4 160,6 162,6 160,8 160,9 162,10 158,11 160,12 160,13 159,13 161,14 158,14 160,15 159,16 156,16 158,17 155,17 158,19 158,20 156,20 154,19 155,20 154,20 158,21 152,23 148,23 146,26 140,27 139,30 137,32 138,33 137,35 135,35 134,34 132,34 128,30 126,25 127,23 129,23 129,21 127,22 125,21 126,19 129,20 126,18 124,18 125,17 121,13 119,12 111,12 109,10 113,10 107,9 107,8 114,7 115,6 112,6 118,4 117,3 123,3 127,3 130,2 135,3 133,3 133,2ZM249,196 251,197 250,198 249,198 249,196ZM305,137 307,137 305,138 305,137ZM196,166 197,166 198,167 200,166 200,161 201,164 202,164 203,162 204,162 206,162 207,159 209,157 211,157 212,162 211,162 211,164 211,165 213,164 212,166 208,173 206,174 203,174 200,176 199,175 198,172 198,171 196,166ZM209,167 209,169 208,170 207,168 208,167 209,167ZM63,76 65,76 69,78 73,77 76,81 77,81 78,80 79,81 81,85 83,86 82,92 84,96 86,97 89,96 90,93 93,92 92,97 92,97 91,98 89,98 89,99 90,100 88,100 88,103 86,101 85,100 83,101 76,97 75,96 74,91 68,81 67,78 65,77 65,80 68,85 69,88 71,90 70,90 68,88 68,86 65,83 66,82 64,81 63,76ZM122,169 124,170 127,173 126,175 125,176 122,175 122,174 122,169ZM127,174 126,172 123,169 122,169 126,164 126,163 126,162 125,162 126,160 125,160 124,157 122,157 123,151 122,148 120,148 119,145 116,143 115,141 115,139 113,139 112,141 109,141 110,138 108,139 107,138 106,135 107,132 109,131 110,131 111,126 110,123 111,123 110,122 112,121 113,123 114,123 117,121 116,121 115,118 117,119 120,116 120,118 120,120 121,122 123,121 124,122 124,121 127,121 129,118 130,122 130,124 131,125 131,126 132,125 135,127 135,128 137,128 140,128 143,131 144,132 145,135 145,138 141,144 141,151 139,157 138,158 135,159 132,161 132,162 131,167 127,174ZM110,140 112,141 113,139 115,139 115,141 116,143 119,145 120,148 122,148 123,151 122,154 121,153 118,153 117,157 116,157 116,158 115,157 114,157 112,158 111,154 112,153 110,150 111,143 110,140ZM110,131 109,131 107,132 106,135 107,138 108,139 110,138 109,141 110,140 111,143 111,146 111,149 110,151 104,146 100,135 99,133 99,131 100,129 100,131 101,132 101,131 102,129 104,127 105,124 107,128 109,128 110,128 109,130 110,131ZM113,122 112,121 110,122 111,123 110,123 111,126 110,131 109,130 110,128 109,128 107,128 105,124 103,124 101,122 103,119 102,114 103,112 104,110 105,108 107,108 108,106 109,106 107,109 107,111 108,114 110,114 111,115 113,115 112,120 113,122ZM103,111 102,114 101,111 100,112 100,113 99,114 98,112 97,112 97,110 99,111 101,110 103,111ZM97,110 97,112 95,109 95,110 94,110 94,108 94,108 96,108 97,110ZM96,108 94,108 92,105 95,102 97,102 96,108ZM97,102 95,102 93,105 92,104 91,103 92,101 95,101 97,102ZM91,103 92,104 92,105 90,104 91,103ZM88,103 88,100 90,100 89,99 89,98 91,98 91,101 92,101 91,103 90,104 88,103ZM91,98 92,97 91,101 91,98ZM119,117 119,118 117,119 115,118 116,121 117,121 114,123 112,120 113,115 111,115 110,114 108,114 108,113 108,112 107,111 108,107 109,107 108,107 108,111 109,110 109,108 110,107 110,106 112,109 114,108 115,109 116,108 118,108 117,109 118,110 120,112 119,115 119,117ZM123,121 121,122 120,122 120,117 119,115 120,112 123,115 122,118 123,121ZM125,121 124,121 124,122 123,121 122,119 122,118 123,115 126,116 125,121ZM128,118 127,121 125,121 126,116 128,118ZM186,51 188,52 187,54 186,55 187,60 187,60 183,61 183,61 182,62 178,61 179,56 177,54 176,53 175,52 178,52 178,51 179,51 181,50 182,49 183,49 184,50 186,51ZM189,61 189,61 189,63 189,61ZM105,124 104,127 102,129 101,131 101,132 100,131 100,128 100,128 100,128 99,128 99,126 100,123 101,122 105,124ZM114,97 114,98 113,98 113,97 114,97ZM102,97 104,98 102,98 102,97 102,97ZM98,90 102,91 106,95 102,95 103,94 101,92 98,91 98,91 95,92 98,90ZM211,157 208,156 205,150 207,151 209,148 210,147 213,149 213,154 211,157ZM209,157 207,159 206,162 204,162 203,162 201,164 200,161 200,157 201,156 201,151 203,151 204,151 205,150 208,156 209,157ZM200,161 200,166 198,167 197,166 196,166 195,164 194,157 192,150 193,149 194,150 198,150 199,151 201,151 204,150 205,150 204,151 203,151 201,151 201,156 200,157 200,161ZM163,104 162,102 164,100 165,100 168,103 168,106 163,106 163,105 166,104 165,104 163,104ZM168,106 168,103 168,101 174,101 174,87 175,87 183,95 183,96 184,96 184,101 179,102 177,104 176,104 174,109 174,109 172,109 171,106 170,107 168,106ZM163,93 163,93 167,93 167,90 168,90 168,86 171,86 171,84 175,87 174,87 174,101 168,101 168,103 165,100 164,100 164,95 163,93ZM183,115 182,115 182,111 181,109 181,107 183,106 184,108 183,112 183,115ZM195,90 196,94 195,100 194,101 194,103 194,104 195,105 194,106 193,104 192,105 191,104 189,105 188,104 187,105 185,104 184,104 184,107 183,106 182,107 182,106 181,105 180,102 184,101 184,96 192,90 194,91 195,90ZM183,115 183,112 184,109 184,106 184,104 185,104 187,105 188,104 189,105 191,104 192,105 193,104 195,106 192,114 191,114 190,114 189,117 187,118 186,118 184,115 183,115ZM194,105 195,109 194,109 194,110 195,113 194,117 196,120 196,122 194,121 190,121 190,120 188,118 189,115 190,114 191,114 192,114 194,107 194,105ZM181,108 182,115 181,115 180,108 181,108ZM180,108 181,115 178,117 177,117 177,115 177,112 177,108 180,108ZM172,109 174,109 176,110 177,110 177,117 175,117 172,118 172,116 171,115 172,109ZM166,106 170,107 171,106 171,106 172,112 171,113 170,112 169,112 169,109 168,110 167,111 165,109 165,108 166,107 166,106ZM163,106 166,106 166,107 165,108 163,106ZM172,113 172,118 169,114 170,112 170,112 171,113 172,113ZM167,111 168,110 169,109 170,112 169,114 167,113 167,111ZM175,109 176,104 177,104 179,102 180,102 181,105 182,106 182,107 181,108 177,108 177,110 176,110 175,109ZM207,116 204,117 203,117 202,118 199,117 198,119 197,119 196,121 194,117 195,115 195,113 198,113 199,111 201,110 203,108 203,111 207,116ZM198,119 198,125 196,127 196,129 195,132 194,131 193,131 193,131 192,132 191,130 192,129 191,128 193,127 194,128 194,126 194,124 194,122 193,122 193,121 196,122 197,119 198,119ZM191,121 193,121 193,122 194,122 194,124 194,126 194,128 193,127 191,128 192,129 191,130 189,126 189,123 191,123 191,121ZM190,121 191,121 191,123 189,123 190,121ZM211,137 213,139 213,145 213,145 210,146 210,147 209,148 207,151 205,150 203,150 202,148 202,143 204,143 204,140 206,142 207,141 209,144 210,144 210,142 208,142 208,138 209,137 211,137ZM213,138 214,138 214,139 215,144 216,146 216,148 215,149 214,148 214,146 213,145 213,140 213,138ZM215,141 217,141 220,139 221,146 219,149 217,150 215,153 215,160 213,162 213,164 212,164 211,157 213,154 213,149 210,148 210,146 213,145 214,146 214,148 215,149 216,148 216,146 215,144 215,141ZM212,164 211,165 211,164 211,162 212,162 212,164ZM193,131 192,133 192,132 193,131 193,131ZM192,133 196,133 197,136 199,136 200,134 202,135 202,141 203,140 204,141 204,143 202,143 202,148 203,150 201,151 199,151 198,150 194,150 193,149 192,150 192,146 194,141 192,133ZM210,128 211,129 209,131 209,128 210,128ZM216,76 215,77 215,78 215,81 214,78 215,75 216,75 216,76ZM216,75 215,75 216,73 216,75ZM230,143 230,147 230,147 227,161 225,162 224,161 223,158 224,153 224,150 224,148 226,148 228,146 229,142 230,143ZM163,104 165,104 166,104 163,105 163,104ZM189,79 189,77 188,74 188,70 190,69 190,69 190,70 191,69 191,73 190,73 191,75 189,79ZM171,84 171,82 175,80 176,79 176,77 179,77 178,72 179,71 181,70 188,70 188,74 189,77 190,81 189,86 190,88 191,88 192,90 186,95 183,96 183,95 171,84ZM216,76 216,76 217,76 219,75 219,77 217,78 218,79 216,81 215,81 216,76ZM232,88 234,89 236,86 236,87 236,87 235,91 232,90 232,88ZM231,88 231,86 232,87 231,88 231,88ZM228,80 228,82 228,82 227,81 227,80 228,80ZM219,77 219,75 221,73 221,70 223,69 225,69 226,71 225,74 227,76 229,80 227,80 227,81 225,81 222,78 219,77ZM235,91 236,87 236,87 240,91 238,94 238,96 235,99 233,100 232,96 235,95 236,92 235,91ZM283,106 282,104 283,103 284,103 286,104 286,103 287,103 287,106 286,107 286,108 283,109 283,106ZM285,103 283,103 282,104 283,106 281,106 281,104 280,104 279,111 280,111 280,113 282,115 281,116 278,112 280,107 278,102 279,100 277,97 278,95 280,94 281,94 281,95 281,95 281,98 282,97 284,97 286,101 285,103ZM287,103 286,103 286,104 285,103 286,101 284,97 282,97 281,98 281,95 281,95 280,94 281,93 282,93 282,91 282,91 283,94 284,94 285,95 284,96 285,97 287,101 287,103ZM280,94 278,95 277,97 279,100 278,102 280,107 279,110 279,105 277,99 275,101 274,101 274,97 272,92 273,91 273,89 274,89 275,85 276,84 277,84 277,82 278,82 279,84 279,86 278,87 278,89 279,89 280,90 279,92 280,92 281,92 280,94ZM284,109 286,108 286,107 287,106 288,102 285,97 284,96 285,95 284,94 283,94 282,91 285,90 288,92 286,96 289,102 289,107 285,112 285,110 284,109ZM311,62 310,64 308,65 308,67 305,69 305,68 305,66 304,65 307,62 308,63 308,62 310,61 311,62ZM306,68 308,67 309,70 309,72 307,73 306,73 306,70 307,70 306,68ZM268,51 272,49 277,51 279,47 282,48 282,50 284,50 287,50 288,51 291,52 294,50 297,50 296,54 298,53 300,55 300,55 297,55 293,58 292,58 291,58 292,60 290,61 285,63 281,61 276,61 275,59 271,57 271,55 270,54 268,52 268,51ZM277,82 277,84 276,84 275,85 273,92 272,89 272,90 271,89 272,87 270,87 270,86 269,85 268,86 269,87 268,88 269,88 269,92 267,92 266,94 265,95 262,100 260,101 260,109 258,112 257,111 254,101 253,93 250,93 248,89 249,88 251,88 250,84 251,83 252,83 255,77 254,73 254,73 257,73 258,72 259,73 259,78 261,80 260,82 265,85 268,85 268,83 269,83 269,84 270,85 272,85 272,83 275,81 275,81 276,81 276,82 277,82ZM273,92 272,94 271,91 270,90 270,92 269,92 269,88 268,88 269,87 268,86 269,85 270,86 270,87 272,87 271,89 272,90 272,89 273,92ZM272,83 272,85 269,84 270,82 272,83ZM268,83 268,85 267,85 263,84 260,82 262,79 266,83 268,83ZM258,72 257,73 254,73 254,73 255,77 252,83 251,83 250,84 251,88 249,88 248,89 246,87 241,87 242,85 243,85 243,82 241,80 243,81 246,80 247,78 249,77 250,75 250,74 251,74 252,70 255,69 256,71 258,72ZM247,69 249,69 251,67 252,70 253,69 255,69 251,71 252,72 251,74 250,74 250,75 249,77 247,78 246,80 243,81 241,80 242,79 241,75 241,72 243,72 245,71 245,69 246,69 247,69ZM248,69 248,68 247,66 248,66 249,66 249,64 251,64 251,65 250,65 249,66 254,66 254,67 255,67 255,69 253,69 252,70 251,67 249,69 248,69ZM251,62 252,61 253,61 254,60 259,61 260,62 258,63 257,63 257,64 255,64 254,66 252,66 249,66 250,65 252,65 253,64 250,63 251,62ZM233,62 234,62 235,63 237,63 237,62 239,61 240,62 240,63 242,63 242,65 244,67 247,68 247,69 246,69 245,71 242,72 241,72 241,70 237,68 236,68 234,69 234,67 233,66 233,65 233,65 233,64 235,64 234,62 233,62 233,63 233,62ZM229,80 227,76 225,74 226,71 224,68 224,66 225,65 226,67 228,66 228,67 229,69 231,70 234,70 237,68 241,70 241,75 242,79 241,80 243,82 243,85 242,85 241,87 237,86 236,84 235,85 233,85 232,83 230,80 229,79 229,80ZM216,76 217,74 216,72 217,70 222,69 221,70 221,73 217,76 216,76ZM227,67 224,65 224,63 225,63 226,64 227,67ZM191,37 193,34 192,31 193,29 194,30 194,28 197,24 198,24 198,23 200,23 200,22 201,22 204,24 204,27 202,27 201,28 201,29 198,31 197,34 199,35 198,37 197,37 196,41 195,41 194,42 193,42 191,37ZM208,41 211,42 211,43 213,45 211,46 212,47 211,47 211,48 205,47 204,48 203,44 206,44 206,42 208,41ZM212,47 214,47 215,49 220,51 220,53 215,56 215,57 212,56 212,55 211,55 210,57 209,57 208,57 209,56 210,56 209,53 208,53 205,54 203,53 202,53 203,51 204,50 204,48 205,47 211,48 211,47 212,47ZM203,44 204,46 203,47 204,49 203,51 203,52 202,51 200,51 198,50 196,50 195,49 194,46 194,45 198,43 203,44ZM197,53 196,55 195,56 192,55 191,55 189,55 190,54 193,54 194,52 196,52 197,53ZM202,53 203,53 201,56 198,57 196,55 197,53 198,54 201,52 202,53ZM207,53 209,53 210,55 209,56 208,57 208,55 207,53ZM208,57 210,57 209,58 209,60 207,59 206,60 203,59 203,58 202,58 200,56 203,53 205,54 207,53 208,55 208,57ZM206,42 206,44 203,44 203,43 201,43 201,41 205,41 206,42ZM207,39 208,41 206,42 205,41 201,41 202,39 203,39 203,40 204,40 204,39 205,38 207,39ZM208,36 207,39 204,39 204,38 203,38 203,37 205,36 208,36ZM194,45 195,49 192,50 194,52 193,54 187,54 188,52 187,51 186,50 186,48 187,47 187,45 188,45 189,44 189,43 190,43 191,44 193,44 194,45ZM203,59 203,59 206,60 207,59 209,60 208,61 208,62 206,62 206,63 203,63 202,62 203,60 203,59ZM206,72 205,73 204,72 204,71 206,72ZM203,63 207,63 206,64 204,64 204,65 203,65 204,69 203,68 203,70 202,70 202,70 200,66 201,64 203,63ZM225,69 217,70 216,71 216,70 215,70 214,71 213,71 211,70 210,71 208,70 206,68 207,67 206,66 207,64 209,64 209,63 211,63 214,62 215,62 218,64 223,63 225,65 224,66 225,69ZM206,62 208,62 209,63 206,65 206,62ZM201,64 200,66 199,64 200,61 201,64ZM197,55 199,56 199,57 199,58 196,57 196,58 198,61 196,60 195,58 194,57 194,58 194,57 194,57 195,57 197,55ZM190,54 189,55 190,55 190,56 187,57 186,56 187,54 190,54ZM186,49 186,51 183,49 185,48 186,49ZM187,45 187,47 186,48 186,49 185,48 183,48 185,46 187,45ZM171,62 172,62 174,63 173,66 173,68 172,70 171,70 171,68 170,67 171,62ZM173,69 173,66 174,63 172,62 171,62 171,61 172,60 178,60 180,61 183,61 182,63 181,64 180,66 180,67 178,70 176,70 175,71 173,69ZM174,45 173,47 171,48 170,48 171,46 170,45 172,43 172,44 174,45ZM346,155 347,157 347,157 344,154 346,155ZM357,183 355,186 355,185 355,183 354,183 355,180 353,175 354,176 356,180 357,180 359,180 357,183ZM350,189 353,184 353,185 354,185 354,186 353,188 353,189 351,190 351,192 349,193 347,193 347,191 350,189ZM328,185 328,185 328,188 328,188 327,189 326,189 325,184 326,185 328,185ZM306,172 304,173 304,174 300,174 298,176 297,176 295,175 296,171 293,163 294,163 293,162 294,163 293,160 294,156 294,158 297,155 301,153 303,148 303,150 306,145 307,145 308,146 310,146 311,143 313,142 312,141 312,141 315,142 316,142 317,142 316,146 320,150 321,148 323,140 324,146 325,145 325,146 326,152 329,154 330,157 331,157 331,159 333,163 334,166 333,171 330,177 330,180 326,182 325,181 325,180 324,182 321,180 320,178 318,177 318,175 317,176 318,173 316,176 314,172 311,171 306,172ZM262,113 262,115 260,115 260,112 260,110 262,113ZM302,88 301,92 300,89 301,87 302,88ZM190,55 192,55 194,55 194,57 192,57 193,59 195,62 196,62 196,63 198,65 198,65 197,64 196,65 197,67 196,68 195,65 191,62 190,59 189,59 187,60 187,59 187,56 189,56 190,55ZM195,68 196,68 195,70 192,69 193,68 195,68ZM189,64 189,63 190,64 190,66 189,67 188,64 189,64ZM190,43 189,43 188,41 191,39 190,40 191,41 190,42 190,43ZM192,41 192,43 191,42 192,41ZM174,45 172,44 172,43 174,44 174,45ZM177,45 176,43 175,43 175,42 174,42 174,40 175,38 177,38 176,39 178,39 177,41 178,42 180,46 182,46 181,48 181,48 181,49 177,49 175,50 174,50 177,48 175,47 176,47 175,45 177,45ZM165,26 165,27 166,28 165,29 161,30 157,30 158,29 156,28 158,28 156,27 156,26 158,26 159,27 161,26 162,27 165,26ZM226,62 228,63 229,62 230,65 230,65 229,68 228,67 228,66 227,67 226,66 226,65 225,63 227,63 226,62ZM220,60 225,61 227,63 222,63 221,61 220,60ZM301,105 300,104 302,105 301,106 301,105ZM303,109 303,108 303,108 303,109 304,108 303,111 303,109ZM306,112 307,114 306,115 306,113 305,114 305,116 304,115 304,113 302,114 302,112 305,111 305,110 306,112ZM299,110 297,112 300,107 300,109 299,110ZM302,97 302,103 304,104 304,106 303,104 303,105 302,104 301,104 301,103 301,103 300,101 301,97 302,97ZM302,107 302,107 303,107 302,109 302,107ZM306,106 306,108 305,107 305,109 304,106 306,106ZM280,115 281,115 281,116 282,115 283,116 284,122 284,122 281,120 280,115ZM298,118 296,118 295,122 293,122 291,123 290,122 290,121 291,121 291,120 293,120 294,118 295,118 295,118 295,116 297,114 299,116 298,118ZM295,116 295,118 295,118 294,118 295,116ZM194,55 196,55 197,55 195,57 194,57 194,55ZM209,22 208,23 210,24 209,25 210,27 210,28 210,29 210,30 212,31 208,35 203,36 201,34 201,32 202,30 205,28 204,26 204,24 201,22 201,22 205,23 206,21 208,20 209,21 209,22ZM203,52 202,53 201,52 198,54 197,53 197,52 199,51 203,52ZM195,49 199,51 197,52 195,52 194,52 193,51 192,50 195,49ZM216,103 217,99 218,98 219,101 223,105 222,106 220,103 219,103 218,102 218,103 216,103ZM122,154 122,157 124,157 125,160 126,160 125,164 124,165 121,164 122,161 119,160 117,157 118,153 121,153 122,154ZM232,96 233,100 232,101 225,105 223,106 223,102 223,98 227,99 229,97 232,96ZM215,81 216,81 218,80 218,79 217,78 219,77 222,78 225,81 227,81 230,85 232,90 235,91 236,92 235,95 229,97 227,99 223,98 223,100 219,93 218,89 215,83 215,81ZM213,72 214,72 213,73 212,72 213,72ZM178,72 179,77 176,77 176,79 175,80 171,82 171,84 169,84 167,88 166,89 165,92 163,93 166,85 170,80 170,78 171,75 173,74 174,71 178,72ZM217,92 205,92 205,78 209,79 211,78 212,78 214,78 215,81 214,83 212,80 216,89 216,90 217,92ZM205,92 205,95 204,95 204,95 196,90 194,91 191,88 190,88 189,86 189,79 191,75 195,77 196,78 199,79 201,76 203,76 205,77 205,92ZM228,112 225,117 224,117 222,118 221,118 220,119 216,118 215,114 213,113 214,112 214,109 216,106 216,103 218,103 218,102 219,103 220,103 222,104 222,106 222,108 223,108 224,111 228,112ZM222,106 223,106 223,108 222,108 222,106ZM229,107 229,110 228,112 224,111 223,109 223,107 224,109 229,107ZM214,126 210,126 210,123 211,121 211,119 214,118 215,121 214,126ZM210,126 211,128 209,128 209,127 210,126ZM199,61 196,59 196,57 199,58 199,60 199,61ZM202,62 203,63 201,64 201,62 202,62ZM199,56 200,56 202,58 203,58 203,60 202,62 202,62 202,61 201,60 200,61 199,60 200,59 199,56ZM200,61 199,62 198,61 199,60 199,60 200,61 200,61ZM201,62 200,61 201,60 202,61 201,62ZM118,108 119,108 119,109 118,109 118,108ZM211,119 210,117 208,118 204,111 205,109 206,109 207,110 209,110 210,109 211,110 212,108 212,107 213,106 214,110 214,112 213,113 215,116 213,119 211,119Z","china":"M289.5,97.3 288.7,96.9 288.6,95.6 289.1,94.9 290.8,94.5 291.0,95.1 290.3,96.6 289.5,97.3ZM260.3,61.6 260.2,60.8 260.9,60.4 260.0,57.8 262.5,56.9 263.2,54.2 265.2,54.7 265.7,54.0 265.8,52.6 266.6,52.4 267.8,51.3 268.0,52.4 270.3,53.7 271.0,54.9 270.6,56.6 270.9,57.3 273.5,57.7 275.3,58.8 276.3,61.0 280.8,61.1 283.3,62.2 284.5,62.2 285.0,62.7 286.1,61.9 289.2,61.3 291.8,59.5 291.3,58.5 291.9,57.5 293.5,58.0 296.0,56.6 297.4,55.2 299.7,55.2 299.8,54.6 298.1,53.1 297.3,53.7 295.7,53.6 295.5,53.0 296.7,50.4 297.9,51.0 299.3,50.1 299.3,49.4 300.7,47.4 300.7,46.6 300.2,46.2 301.0,45.5 302.2,45.2 303.6,45.2 305.9,46.2 307.7,50.6 309.4,51.1 310.6,52.2 311.0,53.5 312.5,53.6 315.0,52.5 313.1,57.5 311.9,57.2 311.0,57.7 311.1,60.7 310.6,60.8 310.6,61.5 310.0,60.7 309.6,61.5 308.1,62.1 308.2,62.9 307.3,62.8 306.9,62.4 304.3,65.2 301.1,66.7 301.6,66.0 301.4,65.4 302.2,64.4 301.6,63.7 299.6,65.2 299.0,66.2 298.0,66.2 297.5,66.9 298.1,67.9 298.9,68.2 298.9,68.8 299.7,69.3 300.8,68.2 302.4,68.8 302.5,69.6 301.1,70.0 299.2,72.6 300.2,73.4 301.9,77.4 301.9,78.5 301.3,78.9 302.1,80.1 301.7,82.5 301.1,82.6 298.7,87.9 295.9,90.5 294.8,90.7 294.2,91.4 293.8,90.9 293.2,91.6 290.8,92.6 290.4,94.1 289.9,94.2 289.9,92.6 287.0,92.0 286.6,91.4 286.7,90.5 285.3,89.7 284.5,90.5 282.7,90.6 281.7,91.2 281.8,92.9 281.3,92.9 281.2,91.9 280.4,92.3 279.2,91.5 279.5,90.3 278.9,90.0 278.7,88.6 277.6,88.9 277.7,87.1 278.7,85.9 278.7,83.5 277.9,82.3 276.2,82.2 276.6,81.6 276.1,80.7 275.4,81.3 274.6,80.9 272.5,83.0 271.7,83.2 270.0,82.4 268.8,83.9 268.7,82.7 268.1,83.0 265.8,82.5 264.2,81.6 263.9,80.9 262.3,79.7 261.5,79.2 261.1,79.6 258.7,77.6 258.5,76.0 259.2,76.2 259.2,75.4 258.8,74.7 258.9,73.5 257.8,71.7 256.2,71.1 255.9,70.0 255.0,68.9 254.9,67.5 253.9,67.3 253.7,65.9 253.8,65.2 254.8,64.5 255.5,64.2 256.5,64.4 256.9,63.5 258.2,63.3 260.3,61.6Z","japan":"M321.9,66.3 321.0,67.8 321.0,69.3 320.6,70.5 320.8,71.2 320.3,72.3 319.0,73.0 317.2,73.0 315.8,74.7 315.1,74.2 315.1,73.1 313.3,73.4 312.2,74.1 311.0,74.1 312.0,75.2 311.3,77.7 310.7,78.3 310.2,77.8 310.4,76.4 309.8,76.0 309.4,75.0 310.4,74.5 310.9,73.6 311.9,72.8 312.6,71.8 314.6,71.4 315.7,71.7 316.7,69.1 317.4,69.8 319.4,67.7 320.1,65.9 319.9,64.2 320.3,63.3 321.4,63.0 321.9,65.1 321.9,66.3ZM324.6,59.2 325.3,58.6 325.5,60.2 324.1,60.7 323.2,62.1 321.6,61.1 321.1,62.7 320.0,62.7 319.8,61.3 320.3,60.1 321.4,60.1 322.0,56.9 323.1,58.4 324.6,59.2ZM312.4,74.7 312.9,73.9 313.5,74.0 313.9,73.4 314.6,73.7 314.8,74.2 314.2,75.1 313.8,74.7 313.3,75.0 313.0,75.9 312.4,75.4 312.4,74.7Z","cnLabel":[285.8,70.2],"jpLabel":[317.2,69.2],"cnBox":[245.7,37.2,77.4,68.1],"jpBox":[303.4,50.9,28.1,33.5],"korea":"M306.77,68.68 L306.81,68.61 L306.85,68.65 L306.88,68.64 L306.90,68.62 L306.91,68.55 L306.95,68.52 L306.98,68.57 L306.98,68.53 L307.02,68.46 L307.05,68.48 L307.10,68.48 L307.09,68.54 L307.11,68.55 L307.12,68.61 L307.10,68.67 L307.18,68.64 L307.18,68.69 L307.14,68.75 L307.16,68.76 L307.15,68.79 L307.07,68.86 L307.04,68.85 L307.04,68.82 L307.01,68.83 L307.01,68.81 L306.97,68.85 L306.93,68.84 L306.90,68.86 L306.87,68.77 L306.82,68.80 L306.82,68.70 L306.77,68.69 L306.77,68.68ZM309.31,71.96 L309.27,71.98 L309.23,72.18 L309.20,72.19 L309.20,72.21 L309.14,72.22 L309.12,72.25 L309.12,72.30 L309.05,72.27 L309.04,72.29 L309.10,72.36 L309.09,72.38 L309.04,72.32 L308.97,72.40 L308.95,72.33 L308.84,72.33 L308.84,72.43 L308.81,72.42 L308.80,72.37 L308.83,72.34 L308.84,72.29 L308.80,72.22 L308.85,72.22 L308.89,72.13 L309.00,72.10 L309.01,72.05 L309.05,72.04 L309.06,72.01 L309.08,72.02 L309.11,71.99 L309.15,71.91 L309.18,71.93 L309.20,71.92 L309.21,71.88 L309.27,71.88 L309.29,71.91 L309.28,71.95 L309.31,71.96ZM308.53,71.44 L308.51,71.45 L308.51,71.51 L308.45,71.51 L308.37,71.55 L308.39,71.55 L308.41,71.50 L308.38,71.48 L308.35,71.41 L308.42,71.43 L308.44,71.41 L308.39,71.35 L308.39,71.32 L308.42,71.26 L308.47,71.26 L308.48,71.23 L308.43,71.19 L308.39,71.19 L308.42,71.09 L308.44,71.07 L308.48,71.07 L308.47,71.11 L308.49,71.13 L308.53,71.10 L308.53,71.01 L308.59,71.01 L308.62,70.96 L308.69,70.95 L308.73,70.97 L308.75,71.02 L308.74,71.08 L308.77,71.15 L308.71,71.23 L308.72,71.26 L308.68,71.28 L308.70,71.33 L308.69,71.38 L308.63,71.41 L308.61,71.38 L308.62,71.36 L308.58,71.36 L308.55,71.39 L308.53,71.44ZM306.29,69.10 L306.32,69.11 L306.31,69.12 L306.28,69.11 L306.29,69.10ZM306.11,69.09 L306.16,69.15 L306.12,69.19 L306.09,69.16 L306.09,69.13 L306.11,69.09ZM306.47,69.07 L306.49,69.08 L306.50,69.12 L306.46,69.16 L306.43,69.15 L306.44,69.09 L306.47,69.07ZM306.41,68.89 L306.44,68.95 L306.42,68.96 L306.40,68.91 L306.41,68.89ZM306.58,68.76 L306.59,68.77 L306.57,68.79 L306.51,68.81 L306.50,68.84 L306.44,68.88 L306.42,68.88 L306.40,68.84 L306.37,68.84 L306.36,68.81 L306.43,68.75 L306.49,68.75 L306.50,68.71 L306.57,68.74 L306.58,68.76ZM306.46,68.69 L306.48,68.70 L306.47,68.74 L306.43,68.72 L306.46,68.69ZM306.31,68.67 L306.36,68.71 L306.33,68.72 L306.33,68.70 L306.31,68.67ZM306.80,68.64 L306.74,68.78 L306.77,68.80 L306.77,68.87 L306.66,68.99 L306.62,68.99 L306.60,68.93 L306.61,68.68 L306.57,68.63 L306.63,68.60 L306.66,68.56 L306.75,68.62 L306.80,68.64ZM306.23,68.53 L306.26,68.53 L306.25,68.57 L306.23,68.54 L306.23,68.53ZM306.33,68.39 L306.32,68.44 L306.37,68.47 L306.38,68.51 L306.34,68.55 L306.32,68.49 L306.27,68.45 L306.29,68.44 L306.29,68.40 L306.33,68.39ZM306.27,68.29 L306.34,68.32 L306.29,68.37 L306.27,68.36 L306.23,68.39 L306.21,68.36 L306.24,68.29 L306.27,68.29ZM306.53,68.41 L306.53,68.55 L306.55,68.60 L306.52,68.64 L306.38,68.60 L306.37,68.56 L306.41,68.54 L306.39,68.48 L306.35,68.46 L306.35,68.33 L306.40,68.28 L306.44,68.27 L306.51,68.34 L306.51,68.37 L306.53,68.41ZM304.71,68.25 L304.71,68.31 L304.69,68.31 L304.68,68.28 L304.71,68.25ZM304.69,68.05 L304.73,68.05 L304.70,68.15 L304.64,68.13 L304.61,68.08 L304.62,68.06 L304.64,68.07 L304.69,68.05ZM306.91,72.07 L307.02,72.20 L306.99,72.31 L306.95,72.34 L306.92,72.32 L306.86,72.33 L306.82,72.37 L306.78,72.37 L306.74,72.29 L306.68,72.29 L306.65,72.27 L306.67,72.20 L306.66,72.17 L306.69,72.13 L306.72,72.14 L306.74,72.08 L306.77,72.07 L306.76,72.10 L306.81,72.13 L306.88,72.08 L306.89,72.09 L306.91,72.07ZM307.49,70.62 L307.44,70.69 L307.41,70.66 L307.39,70.58 L307.37,70.57 L307.37,70.65 L307.34,70.69 L307.32,70.65 L307.28,70.63 L307.28,70.58 L307.25,70.56 L307.28,70.46 L307.28,70.36 L307.33,70.35 L307.38,70.24 L307.41,70.26 L307.40,70.30 L307.48,70.30 L307.50,70.31 L307.50,70.37 L307.54,70.35 L307.56,70.38 L307.53,70.40 L307.50,70.48 L307.49,70.59 L307.49,70.62ZM309.45,71.49 L309.44,71.52 L309.47,71.59 L309.44,71.73 L309.35,71.79 L309.37,71.80 L309.35,71.89 L309.36,71.93 L309.32,71.94 L309.31,71.96 L309.28,71.95 L309.29,71.91 L309.27,71.88 L309.21,71.88 L309.22,71.85 L309.20,71.80 L309.16,71.81 L309.11,71.72 L309.00,71.67 L308.97,71.62 L309.02,71.59 L309.03,71.56 L309.01,71.53 L309.05,71.49 L309.08,71.51 L309.07,71.45 L309.09,71.41 L309.14,71.40 L309.15,71.38 L309.21,71.38 L309.26,71.41 L309.26,71.48 L309.31,71.49 L309.36,71.45 L309.41,71.47 L309.45,71.49ZM307.29,69.95 L307.31,69.97 L307.28,70.04 L307.31,70.11 L307.40,70.17 L307.41,70.24 L307.36,70.26 L307.36,70.31 L307.33,70.35 L307.26,70.37 L307.20,70.32 L307.21,70.30 L307.17,70.22 L307.20,70.12 L307.16,70.08 L307.17,69.97 L307.14,69.93 L307.17,69.89 L307.21,69.90 L307.25,69.95 L307.29,69.95ZM306.61,69.04 L306.57,69.08 L306.61,69.11 L306.62,69.15 L306.65,69.16 L306.65,69.19 L306.61,69.17 L306.61,69.19 L306.59,69.17 L306.57,69.20 L306.55,69.19 L306.54,69.17 L306.57,69.12 L306.55,69.08 L306.58,69.06 L306.61,69.04ZM307.75,69.18 L307.69,69.30 L307.64,69.29 L307.63,69.36 L307.57,69.40 L307.57,69.43 L307.52,69.41 L307.50,69.43 L307.46,69.43 L307.46,69.47 L307.40,69.50 L307.40,69.55 L307.31,69.60 L307.29,69.65 L307.15,69.54 L307.12,69.54 L307.08,69.59 L307.00,69.59 L306.91,69.64 L306.91,69.61 L306.89,69.59 L306.87,69.60 L306.79,69.45 L306.75,69.45 L306.76,69.33 L306.77,69.31 L306.80,69.31 L306.81,69.27 L306.79,69.24 L306.75,69.25 L306.69,69.33 L306.66,69.26 L306.69,69.11 L306.79,69.14 L306.79,69.10 L306.83,69.07 L306.77,69.07 L306.69,69.00 L306.78,68.83 L306.74,68.78 L306.75,68.74 L306.77,68.68 L306.83,68.72 L306.82,68.80 L306.87,68.77 L306.90,68.86 L306.93,68.84 L306.97,68.85 L307.01,68.81 L307.01,68.83 L307.04,68.82 L307.04,68.85 L307.07,68.86 L307.15,68.79 L307.16,68.76 L307.14,68.75 L307.18,68.69 L307.18,68.64 L307.10,68.67 L307.12,68.61 L307.11,68.55 L307.09,68.54 L307.10,68.48 L307.05,68.48 L307.02,68.46 L306.98,68.53 L306.99,68.56 L306.98,68.57 L306.95,68.52 L306.91,68.55 L306.90,68.62 L306.88,68.64 L306.85,68.65 L306.81,68.61 L306.80,68.64 L306.73,68.62 L306.66,68.56 L306.63,68.60 L306.57,68.63 L306.52,68.45 L306.52,68.37 L306.56,68.36 L306.57,68.38 L306.61,68.39 L306.66,68.33 L306.68,68.27 L306.66,68.26 L306.69,68.22 L306.67,68.19 L306.68,68.09 L306.72,68.11 L306.75,68.09 L306.74,68.06 L306.83,68.03 L306.83,67.97 L306.86,67.97 L306.87,67.99 L306.89,67.95 L306.90,67.91 L306.85,67.88 L306.83,67.91 L306.82,67.89 L306.80,67.90 L306.75,67.83 L306.77,67.79 L306.88,67.69 L306.90,67.72 L306.95,67.71 L306.97,67.73 L306.99,67.71 L306.99,67.67 L307.11,67.59 L307.11,67.66 L307.13,67.68 L307.15,67.66 L307.19,67.78 L307.23,67.80 L307.27,67.75 L307.29,67.76 L307.28,67.82 L307.32,67.88 L307.39,67.85 L307.41,67.85 L307.41,67.87 L307.43,67.85 L307.46,68.00 L307.54,68.02 L307.55,68.07 L307.61,68.09 L307.62,68.11 L307.60,68.21 L307.59,68.20 L307.53,68.25 L307.54,68.30 L307.52,68.33 L307.55,68.38 L307.51,68.42 L307.54,68.44 L307.56,68.43 L307.54,68.55 L307.56,68.57 L307.60,68.54 L307.63,68.55 L307.71,68.63 L307.79,68.63 L307.85,68.68 L307.78,68.75 L307.81,68.86 L307.78,68.95 L307.76,68.96 L307.77,69.04 L307.75,69.13 L307.75,69.18ZM309.37,69.28 L309.34,69.28 L309.30,69.33 L309.27,69.32 L309.27,69.35 L309.23,69.39 L309.23,69.43 L309.20,69.44 L309.10,69.35 L309.08,69.36 L309.07,69.40 L308.92,69.36 L308.90,69.43 L308.85,69.42 L308.83,69.38 L308.79,69.37 L308.75,69.41 L308.75,69.46 L308.74,69.44 L308.70,69.44 L308.69,69.42 L308.54,69.36 L308.49,69.32 L308.47,69.34 L308.43,69.33 L308.40,69.31 L308.40,69.28 L308.34,69.26 L308.30,69.29 L308.28,69.28 L308.28,69.24 L308.33,69.21 L308.34,69.18 L308.32,69.17 L308.27,69.19 L308.20,69.13 L308.18,69.17 L308.13,69.17 L308.04,69.22 L308.02,69.14 L307.99,69.12 L307.95,69.13 L307.92,69.16 L307.94,69.22 L307.90,69.27 L307.87,69.25 L307.86,69.27 L307.82,69.28 L307.77,69.27 L307.75,69.19 L307.77,69.04 L307.76,68.96 L307.78,68.95 L307.81,68.86 L307.78,68.75 L307.85,68.68 L307.79,68.63 L307.71,68.63 L307.63,68.55 L307.60,68.54 L307.56,68.57 L307.54,68.55 L307.56,68.43 L307.54,68.44 L307.51,68.42 L307.55,68.38 L307.52,68.33 L307.54,68.30 L307.53,68.25 L307.59,68.20 L307.60,68.21 L307.62,68.11 L307.61,68.09 L307.55,68.07 L307.54,68.02 L307.46,68.00 L307.43,67.85 L307.41,67.87 L307.41,67.85 L307.39,67.85 L307.32,67.88 L307.28,67.82 L307.29,67.76 L307.27,67.75 L307.23,67.80 L307.19,67.78 L307.15,67.66 L307.13,67.68 L307.11,67.66 L307.11,67.59 L307.16,67.53 L307.20,67.55 L307.25,67.52 L307.31,67.55 L307.39,67.52 L307.51,67.57 L307.59,67.52 L307.64,67.54 L307.69,67.53 L307.70,67.51 L307.73,67.52 L307.78,67.50 L307.80,67.54 L307.89,67.51 L307.98,67.55 L308.07,67.56 L308.22,67.46 L308.28,67.38 L308.32,67.12 L308.35,67.12 L308.43,67.25 L308.44,67.32 L308.47,67.35 L308.47,67.42 L308.52,67.47 L308.59,67.66 L308.61,67.80 L308.79,68.12 L308.84,68.17 L308.83,68.19 L308.88,68.27 L309.06,68.50 L309.05,68.55 L309.12,68.65 L309.12,68.73 L309.19,68.82 L309.20,68.88 L309.25,68.94 L309.27,69.02 L309.33,69.08 L309.36,69.15 L309.34,69.16 L309.34,69.24 L309.37,69.28ZM308.65,69.40 L308.63,69.44 L308.59,69.43 L308.55,69.51 L308.44,69.60 L308.43,69.68 L308.45,69.72 L308.42,69.78 L308.38,69.77 L308.37,69.79 L308.32,69.77 L308.28,69.71 L308.24,69.69 L308.24,69.72 L308.22,69.72 L308.22,69.77 L308.14,69.74 L308.09,69.79 L308.06,69.77 L308.03,69.87 L308.07,69.93 L308.02,69.90 L308.00,69.92 L307.96,69.89 L307.93,69.95 L307.89,69.95 L307.94,70.01 L307.93,70.06 L307.89,70.04 L307.88,70.01 L307.85,70.04 L307.85,70.07 L307.80,70.10 L307.88,70.15 L307.91,70.22 L307.88,70.26 L307.89,70.45 L307.84,70.52 L307.85,70.57 L307.88,70.57 L307.89,70.54 L307.97,70.60 L308.01,70.57 L308.05,70.59 L308.03,70.62 L308.05,70.68 L307.99,70.68 L307.98,70.70 L308.00,70.75 L307.96,70.83 L307.96,70.87 L307.88,70.94 L307.86,70.92 L307.80,70.93 L307.79,70.95 L307.71,70.92 L307.69,70.88 L307.66,70.92 L307.66,70.89 L307.59,70.78 L307.60,70.65 L307.53,70.61 L307.49,70.62 L307.50,70.48 L307.53,70.40 L307.56,70.38 L307.54,70.35 L307.50,70.37 L307.50,70.31 L307.48,70.30 L307.40,70.30 L307.40,70.17 L307.31,70.11 L307.28,70.04 L307.31,69.97 L307.29,69.95 L307.34,69.89 L307.34,69.86 L307.41,69.86 L307.40,69.80 L307.36,69.75 L307.34,69.75 L307.34,69.71 L307.31,69.70 L307.29,69.65 L307.31,69.60 L307.40,69.55 L307.40,69.50 L307.46,69.47 L307.46,69.43 L307.50,69.43 L307.52,69.41 L307.57,69.43 L307.57,69.40 L307.63,69.36 L307.64,69.29 L307.69,69.30 L307.75,69.18 L307.77,69.27 L307.82,69.28 L307.86,69.27 L307.87,69.25 L307.90,69.27 L307.94,69.22 L307.92,69.16 L307.99,69.12 L308.04,69.18 L308.04,69.22 L308.13,69.17 L308.18,69.17 L308.20,69.13 L308.27,69.19 L308.32,69.17 L308.34,69.18 L308.33,69.21 L308.28,69.24 L308.28,69.28 L308.30,69.29 L308.34,69.26 L308.40,69.28 L308.40,69.31 L308.43,69.33 L308.47,69.34 L308.49,69.32 L308.54,69.36 L308.63,69.39 L308.65,69.40ZM306.43,70.40 L306.46,70.45 L306.40,70.43 L306.39,70.41 L306.43,70.40ZM306.36,70.07 L306.39,70.08 L306.40,70.11 L306.39,70.16 L306.44,70.36 L306.42,70.38 L306.41,70.36 L306.37,70.37 L306.34,70.33 L306.31,70.13 L306.34,70.08 L306.36,70.07ZM306.91,69.64 L307.00,69.59 L307.08,69.59 L307.12,69.54 L307.15,69.54 L307.31,69.67 L307.31,69.70 L307.34,69.71 L307.34,69.75 L307.36,69.75 L307.40,69.80 L307.41,69.86 L307.34,69.86 L307.34,69.89 L307.29,69.95 L307.25,69.95 L307.21,69.90 L307.17,69.89 L307.14,69.93 L307.17,69.97 L307.16,70.08 L307.20,70.12 L307.17,70.18 L307.17,70.22 L307.21,70.30 L307.20,70.32 L307.26,70.37 L307.28,70.36 L307.28,70.46 L307.25,70.56 L307.28,70.58 L307.28,70.63 L307.32,70.65 L307.34,70.69 L307.37,70.65 L307.37,70.57 L307.39,70.58 L307.41,70.66 L307.44,70.69 L307.49,70.62 L307.53,70.61 L307.60,70.65 L307.59,70.78 L307.64,70.87 L307.62,70.96 L307.54,70.93 L307.54,70.99 L307.49,71.01 L307.47,70.99 L307.46,71.00 L307.43,70.93 L307.40,70.96 L307.36,70.90 L307.36,70.81 L307.34,70.78 L307.30,70.81 L307.25,70.81 L307.25,70.83 L307.21,70.83 L307.20,70.85 L307.18,70.83 L307.17,70.85 L307.14,70.85 L307.14,70.87 L307.06,70.84 L307.05,70.76 L307.03,70.77 L306.96,70.74 L306.93,70.77 L306.89,70.77 L306.87,70.88 L306.75,70.94 L306.74,70.97 L306.66,70.96 L306.67,70.93 L306.65,70.89 L306.63,70.89 L306.64,70.84 L306.58,70.77 L306.56,70.78 L306.51,70.75 L306.54,70.68 L306.53,70.62 L306.55,70.58 L306.50,70.49 L306.55,70.46 L306.51,70.41 L306.48,70.41 L306.50,70.34 L306.48,70.31 L306.49,70.21 L306.46,70.18 L306.45,70.11 L306.45,70.09 L306.48,70.08 L306.46,70.05 L306.47,70.01 L306.44,69.99 L306.45,70.02 L306.43,70.09 L306.37,70.05 L306.36,69.99 L306.34,69.99 L306.36,70.05 L306.29,70.11 L306.28,70.09 L306.30,70.04 L306.26,69.94 L306.27,69.90 L306.23,69.95 L306.21,69.95 L306.20,69.98 L306.17,69.97 L306.13,69.99 L306.13,69.96 L306.15,69.96 L306.17,69.91 L306.21,69.93 L306.22,69.91 L306.20,69.90 L306.19,69.86 L306.15,69.87 L306.14,69.91 L306.12,69.90 L306.14,69.88 L306.10,69.83 L306.13,69.83 L306.14,69.81 L306.16,69.75 L306.15,69.73 L306.17,69.72 L306.18,69.74 L306.20,69.72 L306.19,69.69 L306.21,69.64 L306.25,69.63 L306.22,69.67 L306.24,69.70 L306.27,69.67 L306.30,69.60 L306.29,69.55 L306.31,69.54 L306.32,69.56 L306.30,69.61 L306.32,69.66 L306.30,69.73 L306.32,69.74 L306.28,69.77 L306.34,69.77 L306.32,69.74 L306.33,69.71 L306.37,69.72 L306.37,69.68 L306.41,69.63 L306.38,69.58 L306.34,69.56 L306.33,69.51 L306.38,69.48 L306.43,69.48 L306.48,69.54 L306.49,69.52 L306.46,69.46 L306.50,69.40 L306.64,69.50 L306.71,69.50 L306.78,69.53 L306.83,69.70 L306.88,69.66 L306.91,69.66 L306.91,69.64ZM306.31,71.53 L306.31,71.57 L306.26,71.61 L306.25,71.58 L306.29,71.56 L306.31,71.53ZM307.64,70.87 L307.66,70.92 L307.69,70.88 L307.71,70.92 L307.79,70.95 L307.80,70.93 L307.86,70.92 L307.88,70.94 L307.91,71.06 L307.88,71.08 L307.89,71.10 L307.84,71.17 L307.75,71.21 L307.72,71.27 L307.66,71.33 L307.66,71.40 L307.62,71.50 L307.63,71.54 L307.61,71.55 L307.59,71.62 L307.63,71.66 L307.65,71.73 L307.64,71.77 L307.67,71.79 L307.61,71.91 L307.62,71.96 L307.58,71.99 L307.47,71.91 L307.43,71.92 L307.39,72.00 L307.36,71.98 L307.31,72.00 L307.26,71.99 L307.22,71.95 L307.22,71.98 L307.17,71.96 L307.12,72.01 L307.05,71.98 L307.07,71.91 L307.06,71.88 L307.05,71.89 L307.03,71.87 L307.05,71.81 L307.04,71.76 L306.97,71.82 L306.97,71.87 L306.93,71.87 L306.90,71.81 L306.91,71.80 L306.83,71.73 L306.82,71.76 L306.77,71.76 L306.72,71.91 L306.67,71.93 L306.65,71.98 L306.61,71.95 L306.58,71.97 L306.59,72.00 L306.53,72.00 L306.52,71.93 L306.48,71.88 L306.48,71.82 L306.43,71.80 L306.49,71.68 L306.52,71.66 L306.54,71.67 L306.56,71.65 L306.61,71.65 L306.62,71.61 L306.67,71.63 L306.67,71.59 L306.64,71.57 L306.62,71.59 L306.49,71.59 L306.47,71.56 L306.47,71.51 L306.63,71.35 L306.62,71.29 L306.65,71.27 L306.70,71.27 L306.77,71.30 L306.78,71.27 L306.69,71.19 L306.80,71.16 L306.79,71.12 L306.77,71.14 L306.62,71.14 L306.62,71.06 L306.53,71.06 L306.52,71.02 L306.67,71.00 L306.68,70.97 L306.73,70.98 L306.75,70.94 L306.87,70.88 L306.89,70.77 L306.93,70.77 L306.96,70.74 L307.03,70.77 L307.05,70.76 L307.06,70.84 L307.14,70.87 L307.14,70.85 L307.17,70.85 L307.18,70.83 L307.20,70.85 L307.21,70.83 L307.25,70.83 L307.25,70.81 L307.30,70.81 L307.34,70.78 L307.36,70.81 L307.36,70.90 L307.40,70.96 L307.43,70.93 L307.46,71.00 L307.47,70.99 L307.49,71.01 L307.54,70.99 L307.54,70.93 L307.62,70.96 L307.63,70.88 L307.64,70.87ZM305.10,73.78 L305.15,73.85 L305.12,73.85 L305.10,73.82 L305.10,73.78ZM306.55,73.66 L306.59,73.67 L306.58,73.71 L306.53,73.75 L306.51,73.72 L306.54,73.66 L306.55,73.66ZM306.66,73.64 L306.68,73.65 L306.68,73.72 L306.67,73.76 L306.64,73.74 L306.63,73.71 L306.65,73.68 L306.65,73.63 L306.66,73.64ZM306.89,73.61 L306.93,73.67 L306.92,73.70 L306.85,73.67 L306.87,73.62 L306.89,73.61ZM306.57,73.58 L306.63,73.63 L306.61,73.64 L306.62,73.66 L306.56,73.66 L306.57,73.60 L306.57,73.58ZM307.26,73.56 L307.26,73.62 L307.23,73.61 L307.24,73.58 L307.26,73.56ZM306.62,73.56 L306.63,73.57 L306.60,73.58 L306.61,73.56 L306.62,73.56ZM306.04,73.46 L306.06,73.48 L306.08,73.47 L306.10,73.52 L306.03,73.51 L306.02,73.48 L306.04,73.46ZM306.99,73.42 L307.02,73.44 L307.01,73.46 L306.97,73.48 L306.96,73.44 L306.99,73.42ZM306.84,73.40 L306.90,73.44 L306.89,73.47 L306.87,73.46 L306.85,73.49 L306.83,73.45 L306.81,73.44 L306.80,73.46 L306.78,73.44 L306.79,73.41 L306.80,73.43 L306.82,73.41 L306.84,73.40ZM307.04,73.37 L307.09,73.40 L307.10,73.43 L307.05,73.44 L307.01,73.40 L307.01,73.37 L307.04,73.37ZM306.69,73.33 L306.73,73.37 L306.75,73.45 L306.77,73.46 L306.76,73.49 L306.70,73.49 L306.65,73.43 L306.65,73.35 L306.69,73.33ZM306.95,73.32 L306.92,73.40 L306.87,73.38 L306.87,73.34 L306.91,73.33 L306.93,73.35 L306.95,73.32ZM307.25,73.32 L307.27,73.36 L307.25,73.36 L307.26,73.33 L307.25,73.32ZM306.84,73.27 L306.87,73.35 L306.79,73.36 L306.78,73.40 L306.78,73.36 L306.76,73.36 L306.80,73.29 L306.84,73.27ZM307.05,73.25 L307.08,73.29 L307.07,73.33 L307.03,73.26 L307.05,73.25ZM307.81,73.25 L307.81,73.31 L307.79,73.31 L307.80,73.26 L307.81,73.25ZM307.47,73.23 L307.51,73.23 L307.54,73.26 L307.54,73.29 L307.49,73.32 L307.46,73.25 L307.47,73.23ZM307.23,73.20 L307.24,73.23 L307.22,73.29 L307.13,73.29 L307.10,73.24 L307.13,73.20 L307.14,73.23 L307.19,73.20 L307.20,73.21 L307.23,73.20ZM306.06,73.19 L306.07,73.22 L306.04,73.25 L306.04,73.22 L306.06,73.19ZM307.14,73.16 L307.13,73.18 L307.10,73.17 L307.12,73.16 L307.14,73.16ZM307.46,73.12 L307.48,73.13 L307.46,73.17 L307.50,73.20 L307.45,73.22 L307.46,73.18 L307.44,73.16 L307.46,73.12ZM307.74,73.11 L307.76,73.11 L307.76,73.14 L307.80,73.20 L307.77,73.21 L307.72,73.13 L307.74,73.11ZM307.66,73.06 L307.68,73.09 L307.66,73.11 L307.64,73.08 L307.66,73.06ZM306.25,73.06 L306.31,73.08 L306.31,73.11 L306.34,73.12 L306.38,73.18 L306.36,73.25 L306.37,73.27 L306.32,73.33 L306.29,73.32 L306.26,73.37 L306.18,73.41 L306.14,73.40 L306.14,73.37 L306.09,73.31 L306.10,73.27 L306.23,73.14 L306.26,73.13 L306.24,73.09 L306.25,73.06ZM307.55,73.01 L307.57,73.02 L307.55,73.05 L307.53,73.04 L307.55,73.01ZM306.07,72.99 L306.11,73.03 L306.11,73.06 L306.10,73.11 L306.05,73.15 L306.05,73.09 L306.07,73.10 L306.08,73.07 L306.05,73.00 L306.07,72.99ZM306.05,72.95 L306.04,73.02 L306.07,73.06 L306.06,73.09 L306.02,73.09 L306.01,72.99 L306.03,72.99 L306.03,72.97 L306.05,72.95ZM306.15,72.93 L306.19,72.95 L306.19,72.99 L306.16,73.02 L306.13,73.01 L306.11,72.97 L306.12,72.95 L306.15,72.93ZM306.20,72.88 L306.20,72.92 L306.18,72.93 L306.16,72.90 L306.20,72.88ZM305.44,72.89 L305.47,72.90 L305.45,72.95 L305.43,72.95 L305.42,73.01 L305.39,73.00 L305.41,72.90 L305.44,72.89ZM305.21,72.88 L305.21,72.92 L305.18,72.93 L305.20,72.89 L305.21,72.88ZM307.75,72.84 L307.79,72.87 L307.79,73.02 L307.81,73.06 L307.75,73.05 L307.71,73.01 L307.75,72.94 L307.76,72.87 L307.75,72.84ZM305.97,72.85 L306.02,72.88 L306.01,72.92 L305.97,72.96 L305.92,72.93 L305.92,72.88 L305.96,72.84 L305.97,72.85ZM306.08,72.78 L306.13,72.78 L306.14,72.81 L306.16,72.81 L306.20,72.86 L306.12,72.92 L306.07,72.87 L306.07,72.79 L306.08,72.78ZM306.00,72.74 L306.00,72.80 L305.98,72.82 L305.94,72.82 L305.95,72.84 L305.92,72.87 L305.89,72.80 L305.98,72.74 L306.00,72.74ZM306.33,72.72 L306.34,72.75 L306.32,72.75 L306.32,72.73 L306.33,72.72ZM306.17,72.74 L306.18,72.80 L306.10,72.78 L306.10,72.76 L306.16,72.71 L306.17,72.74ZM307.64,72.67 L307.62,72.66 L307.64,72.64 L307.65,72.66 L307.64,72.67ZM306.12,72.62 L306.14,72.63 L306.15,72.68 L306.10,72.75 L306.06,72.67 L306.10,72.67 L306.12,72.62ZM307.72,72.60 L307.75,72.61 L307.75,72.64 L307.72,72.65 L307.69,72.62 L307.72,72.60ZM306.30,72.57 L306.34,72.58 L306.35,72.61 L306.33,72.61 L306.33,72.65 L306.36,72.65 L306.36,72.72 L306.33,72.72 L306.34,72.67 L306.28,72.66 L306.26,72.69 L306.23,72.67 L306.28,72.65 L306.30,72.61 L306.28,72.58 L306.30,72.57ZM306.23,72.54 L306.26,72.55 L306.24,72.58 L306.22,72.56 L306.23,72.54ZM306.06,72.55 L306.09,72.56 L306.11,72.60 L306.09,72.65 L306.05,72.67 L305.99,72.63 L306.02,72.58 L306.06,72.57 L306.06,72.55ZM307.74,72.53 L307.74,72.55 L307.79,72.57 L307.79,72.62 L307.76,72.61 L307.76,72.59 L307.71,72.58 L307.73,72.53 L307.74,72.53ZM307.76,72.51 L307.77,72.55 L307.75,72.55 L307.74,72.52 L307.76,72.51ZM306.14,72.41 L306.16,72.41 L306.19,72.47 L306.18,72.53 L306.16,72.54 L306.13,72.52 L306.14,72.45 L306.10,72.45 L306.12,72.42 L306.14,72.41ZM306.15,72.36 L306.20,72.39 L306.20,72.41 L306.15,72.40 L306.14,72.37 L306.15,72.36ZM306.16,72.24 L306.13,72.28 L306.12,72.36 L306.09,72.37 L306.05,72.36 L306.04,72.32 L306.05,72.30 L306.09,72.29 L306.12,72.24 L306.16,72.24ZM307.58,71.99 L307.62,72.10 L307.62,72.17 L307.70,72.26 L307.70,72.30 L307.74,72.33 L307.74,72.36 L307.79,72.42 L307.76,72.50 L307.64,72.62 L307.62,72.57 L307.59,72.57 L307.62,72.61 L307.59,72.63 L307.65,72.70 L307.70,72.66 L307.78,72.66 L307.75,72.84 L307.71,72.86 L307.66,72.81 L307.63,72.89 L307.64,72.97 L307.62,72.98 L307.59,72.96 L307.57,72.98 L307.55,72.91 L307.59,72.81 L307.56,72.74 L307.53,72.73 L307.54,72.70 L307.52,72.63 L307.50,72.64 L307.47,72.68 L307.40,72.71 L307.42,72.73 L307.38,72.83 L307.39,72.88 L307.45,72.90 L307.45,72.94 L307.48,72.93 L307.51,73.05 L307.49,73.07 L307.46,73.06 L307.45,73.08 L307.40,73.07 L307.41,73.10 L307.44,73.11 L307.40,73.18 L307.38,73.18 L307.38,73.21 L307.33,73.23 L307.34,73.27 L307.32,73.27 L307.27,73.21 L307.29,73.19 L307.26,73.16 L307.21,73.16 L307.20,73.14 L307.17,73.16 L307.12,73.15 L307.11,73.12 L307.17,73.05 L307.17,73.00 L307.20,72.97 L307.21,73.00 L307.23,72.98 L307.25,72.88 L307.28,72.86 L307.28,72.93 L307.32,72.94 L307.34,72.88 L307.33,72.82 L307.29,72.85 L307.27,72.83 L307.26,72.85 L307.24,72.79 L307.18,72.90 L307.13,72.89 L307.11,72.93 L307.00,73.02 L307.01,73.03 L306.98,73.08 L306.99,73.13 L306.97,73.12 L306.96,73.14 L306.98,73.16 L306.96,73.19 L306.98,73.21 L306.94,73.26 L306.88,73.25 L306.89,73.29 L306.79,73.24 L306.79,73.08 L306.77,73.04 L306.76,73.20 L306.74,73.21 L306.75,73.23 L306.73,73.27 L306.62,73.33 L306.61,73.45 L306.56,73.45 L306.55,73.48 L306.52,73.49 L306.52,73.39 L306.48,73.40 L306.48,73.36 L306.50,73.35 L306.49,73.33 L306.52,73.31 L306.49,73.28 L306.48,73.30 L306.46,73.26 L306.46,73.14 L306.43,73.11 L306.40,73.12 L306.34,73.08 L306.32,73.09 L306.31,73.05 L306.28,73.05 L306.29,73.00 L306.27,72.99 L306.26,72.95 L306.26,72.90 L306.30,72.80 L306.34,72.84 L306.34,72.93 L306.38,73.01 L306.44,73.05 L306.38,72.98 L306.35,72.91 L306.39,72.85 L306.37,72.84 L306.38,72.79 L306.45,72.77 L306.44,72.75 L306.40,72.77 L306.36,72.76 L306.41,72.67 L306.39,72.61 L306.41,72.58 L306.39,72.57 L306.40,72.51 L306.38,72.49 L306.37,72.56 L306.35,72.58 L306.30,72.50 L306.31,72.47 L306.34,72.49 L306.36,72.47 L306.35,72.45 L306.39,72.41 L306.38,72.38 L306.35,72.39 L306.33,72.32 L306.30,72.38 L306.29,72.36 L306.26,72.37 L306.28,72.39 L306.26,72.43 L306.23,72.42 L306.24,72.38 L306.22,72.36 L306.16,72.35 L306.19,72.28 L306.23,72.30 L306.25,72.29 L306.27,72.23 L306.33,72.25 L306.35,72.23 L306.34,72.31 L306.37,72.34 L306.40,72.34 L306.40,72.40 L306.44,72.37 L306.44,72.33 L306.46,72.31 L306.45,72.29 L306.42,72.29 L306.41,72.25 L306.34,72.17 L306.31,72.19 L306.30,72.11 L306.31,72.07 L306.33,72.08 L306.33,72.02 L306.38,72.00 L306.42,71.82 L306.48,71.82 L306.48,71.88 L306.52,71.93 L306.53,72.00 L306.59,72.00 L306.58,71.97 L306.61,71.95 L306.65,71.98 L306.67,71.93 L306.72,71.91 L306.77,71.76 L306.82,71.76 L306.83,71.73 L306.91,71.80 L306.90,71.81 L306.93,71.87 L306.97,71.87 L306.97,71.82 L307.04,71.76 L307.05,71.81 L307.03,71.87 L307.05,71.89 L307.06,71.88 L307.07,71.91 L307.05,71.98 L307.12,72.01 L307.17,71.96 L307.22,71.98 L307.22,71.95 L307.26,71.99 L307.31,72.00 L307.36,71.98 L307.39,72.00 L307.43,71.92 L307.47,71.91 L307.53,71.95 L307.58,71.99ZM309.45,71.49 L309.36,71.45 L309.31,71.49 L309.26,71.48 L309.26,71.41 L309.21,71.38 L309.15,71.38 L309.14,71.40 L309.09,71.41 L309.07,71.45 L309.08,71.51 L309.05,71.49 L308.98,71.55 L308.94,71.51 L308.91,71.51 L308.87,71.53 L308.86,71.57 L308.80,71.58 L308.79,71.61 L308.73,71.59 L308.71,71.60 L308.69,71.57 L308.59,71.58 L308.54,71.53 L308.53,71.44 L308.55,71.39 L308.58,71.36 L308.62,71.36 L308.61,71.38 L308.63,71.41 L308.69,71.38 L308.70,71.33 L308.68,71.28 L308.72,71.26 L308.71,71.23 L308.77,71.15 L308.74,71.08 L308.75,71.02 L308.73,70.97 L308.69,70.95 L308.62,70.96 L308.59,71.01 L308.53,71.01 L308.53,71.10 L308.49,71.13 L308.47,71.11 L308.48,71.07 L308.44,71.07 L308.42,71.09 L308.39,71.19 L308.43,71.19 L308.48,71.23 L308.47,71.26 L308.42,71.26 L308.39,71.32 L308.39,71.35 L308.44,71.41 L308.42,71.43 L308.35,71.41 L308.38,71.48 L308.41,71.50 L308.39,71.55 L308.37,71.55 L308.36,71.50 L308.31,71.48 L308.26,71.50 L308.25,71.48 L308.24,71.50 L308.20,71.50 L308.19,71.48 L308.17,71.49 L308.17,71.46 L308.20,71.44 L308.20,71.38 L308.19,71.34 L308.13,71.28 L308.13,71.24 L308.07,71.21 L308.05,71.23 L308.01,71.23 L307.99,71.18 L307.93,71.19 L307.93,71.15 L307.92,71.13 L307.89,71.13 L307.88,71.08 L307.91,71.06 L307.88,70.94 L307.96,70.87 L307.96,70.83 L308.00,70.75 L307.98,70.70 L308.02,70.67 L308.04,70.69 L308.05,70.68 L308.03,70.62 L308.05,70.59 L308.01,70.57 L307.97,70.60 L307.89,70.54 L307.88,70.57 L307.85,70.57 L307.84,70.52 L307.89,70.45 L307.88,70.26 L307.91,70.22 L307.88,70.15 L307.80,70.10 L307.85,70.07 L307.85,70.04 L307.88,70.01 L307.89,70.04 L307.93,70.06 L307.94,70.01 L307.89,69.95 L307.93,69.95 L307.96,69.89 L308.00,69.92 L308.02,69.90 L308.07,69.93 L308.03,69.87 L308.06,69.77 L308.09,69.79 L308.14,69.74 L308.22,69.77 L308.22,69.72 L308.24,69.72 L308.24,69.69 L308.28,69.71 L308.32,69.77 L308.37,69.79 L308.38,69.77 L308.42,69.78 L308.45,69.72 L308.43,69.68 L308.44,69.60 L308.55,69.51 L308.59,69.43 L308.63,69.44 L308.65,69.40 L308.70,69.44 L308.74,69.44 L308.75,69.46 L308.75,69.41 L308.79,69.37 L308.83,69.38 L308.85,69.42 L308.90,69.43 L308.92,69.36 L309.07,69.40 L309.08,69.36 L309.10,69.35 L309.20,69.44 L309.23,69.43 L309.23,69.39 L309.27,69.35 L309.27,69.32 L309.30,69.33 L309.34,69.28 L309.37,69.28 L309.38,69.35 L309.43,69.40 L309.41,69.46 L309.42,69.66 L309.48,69.84 L309.48,69.94 L309.41,70.05 L309.45,70.23 L309.44,70.34 L309.38,70.48 L309.39,70.66 L309.37,70.67 L309.40,70.71 L309.40,70.77 L309.44,70.83 L309.38,70.88 L309.38,70.90 L309.45,70.99 L309.51,70.94 L309.55,70.85 L309.57,70.86 L309.59,70.94 L309.54,71.07 L309.52,71.08 L309.53,71.18 L309.51,71.23 L309.52,71.25 L309.49,71.29 L309.48,71.44 L309.45,71.49ZM310.91,68.69 L310.92,68.79 L310.87,68.82 L310.83,68.81 L310.80,68.78 L310.81,68.75 L310.79,68.74 L310.89,68.70 L310.91,68.69ZM308.24,72.97 L308.27,72.97 L308.28,73.01 L308.24,73.01 L308.23,72.99 L308.24,72.97ZM308.49,72.72 L308.51,72.79 L308.49,72.81 L308.47,72.80 L308.48,72.78 L308.46,72.76 L308.49,72.72ZM308.24,72.69 L308.27,72.72 L308.25,72.75 L308.20,72.71 L308.22,72.69 L308.24,72.69ZM308.20,72.66 L308.20,72.70 L308.18,72.71 L308.17,72.67 L308.20,72.66ZM308.04,72.57 L308.07,72.64 L308.07,72.70 L307.97,72.68 L307.96,72.64 L308.01,72.57 L308.04,72.57ZM307.90,72.53 L307.92,72.54 L307.93,72.58 L307.90,72.64 L307.96,72.74 L307.99,72.70 L308.06,72.71 L308.06,72.83 L307.99,72.88 L307.96,72.88 L307.95,72.78 L307.91,72.80 L307.91,72.84 L307.89,72.86 L307.84,72.82 L307.85,72.79 L307.81,72.66 L307.87,72.54 L307.90,72.53ZM308.68,72.39 L308.72,72.42 L308.70,72.44 L308.70,72.48 L308.73,72.53 L308.73,72.58 L308.70,72.61 L308.72,72.63 L308.74,72.61 L308.75,72.65 L308.70,72.69 L308.74,72.76 L308.71,72.75 L308.71,72.73 L308.68,72.73 L308.68,72.77 L308.64,72.80 L308.69,72.84 L308.63,72.85 L308.64,72.87 L308.61,72.89 L308.58,72.87 L308.61,72.84 L308.58,72.83 L308.54,72.76 L308.59,72.74 L308.58,72.67 L308.52,72.73 L308.48,72.69 L308.47,72.63 L308.53,72.56 L308.55,72.59 L308.59,72.58 L308.61,72.60 L308.59,72.53 L308.65,72.51 L308.65,72.48 L308.62,72.47 L308.65,72.42 L308.66,72.47 L308.67,72.44 L308.68,72.39ZM308.37,71.55 L308.45,71.51 L308.51,71.51 L308.51,71.45 L308.53,71.44 L308.54,71.53 L308.61,71.59 L308.69,71.57 L308.71,71.60 L308.73,71.59 L308.79,71.61 L308.80,71.58 L308.86,71.57 L308.87,71.53 L308.91,71.51 L308.94,71.51 L308.98,71.55 L309.01,71.53 L309.03,71.56 L309.02,71.59 L308.97,71.62 L309.00,71.67 L309.11,71.72 L309.14,71.79 L309.16,71.81 L309.20,71.80 L309.22,71.85 L309.20,71.92 L309.18,71.93 L309.15,71.91 L309.11,71.99 L309.08,72.02 L309.06,72.01 L309.05,72.04 L309.01,72.05 L309.00,72.10 L308.89,72.13 L308.85,72.22 L308.80,72.22 L308.84,72.29 L308.80,72.32 L308.78,72.30 L308.71,72.30 L308.69,72.23 L308.67,72.26 L308.64,72.23 L308.62,72.24 L308.59,72.14 L308.57,72.18 L308.64,72.35 L308.58,72.37 L308.54,72.28 L308.52,72.31 L308.49,72.29 L308.43,72.37 L308.41,72.36 L308.38,72.38 L308.39,72.40 L308.45,72.37 L308.45,72.35 L308.49,72.36 L308.47,72.39 L308.51,72.43 L308.47,72.47 L308.44,72.46 L308.42,72.61 L308.43,72.63 L308.45,72.57 L308.47,72.62 L308.43,72.70 L308.43,72.80 L308.41,72.80 L308.38,72.72 L308.34,72.70 L308.36,72.69 L308.38,72.71 L308.38,72.67 L308.40,72.65 L308.32,72.62 L308.30,72.59 L308.36,72.58 L308.34,72.53 L308.30,72.54 L308.29,72.59 L308.24,72.53 L308.20,72.54 L308.20,72.61 L308.12,72.59 L308.06,72.56 L308.03,72.51 L308.05,72.48 L308.05,72.43 L308.03,72.40 L308.01,72.41 L308.02,72.46 L307.95,72.48 L307.93,72.43 L307.91,72.51 L307.88,72.53 L307.84,72.52 L307.79,72.54 L307.77,72.49 L307.79,72.42 L307.74,72.36 L307.74,72.33 L307.70,72.30 L307.70,72.26 L307.62,72.17 L307.62,72.10 L307.58,71.99 L307.62,71.96 L307.61,71.91 L307.67,71.79 L307.64,71.77 L307.65,71.73 L307.63,71.66 L307.59,71.63 L307.61,71.55 L307.63,71.54 L307.62,71.50 L307.66,71.40 L307.66,71.33 L307.72,71.27 L307.75,71.21 L307.84,71.17 L307.89,71.10 L307.89,71.13 L307.92,71.13 L307.93,71.15 L307.93,71.19 L307.99,71.18 L308.01,71.23 L308.05,71.23 L308.07,71.21 L308.13,71.24 L308.13,71.28 L308.19,71.34 L308.20,71.38 L308.20,71.44 L308.17,71.46 L308.17,71.49 L308.19,71.48 L308.20,71.50 L308.24,71.50 L308.25,71.48 L308.26,71.50 L308.31,71.48 L308.36,71.50 L308.37,71.55ZM306.78,74.57 L306.83,74.58 L306.83,74.60 L306.90,74.63 L306.92,74.66 L306.91,74.70 L306.94,74.70 L306.91,74.83 L306.89,74.83 L306.84,74.95 L306.78,74.95 L306.75,74.99 L306.69,75.01 L306.66,75.00 L306.62,75.05 L306.59,75.04 L306.47,75.07 L306.41,75.04 L306.39,75.06 L306.32,75.05 L306.27,75.12 L306.18,75.02 L306.16,74.97 L306.17,74.89 L306.22,74.82 L306.24,74.82 L306.26,74.76 L306.31,74.74 L306.31,74.71 L306.40,74.69 L306.50,74.63 L306.52,74.64 L306.54,74.62 L306.63,74.61 L306.65,74.58 L306.76,74.58 L306.78,74.57Z","krLabel":[312.5,72.1],"krBox":[304.11,66.62,7.91,9.4]};;

  var ADMIN_GEO = {"view":[360.0,210.0],"aspect":1.2,"levels":{"cn":{"vb":[275.906,62.8376,28.2423,23.5353],"bg":"M297.35,64.21 297.51,64.09 296.96,64.02 296.65,63.5 296.34,63.7 296.45,63.94 295.76,64.27 295.97,64.68 295.45,65.03 295.52,65.67 296.2,65.68 296.43,65.89 296.52,65.67 296.79,65.67 296.95,65.4 296.78,65.02 297.35,64.87 297.35,64.21ZM297.77,65.96 297.93,65.7 297.65,65.7 297.51,65.22 297.78,64.98 297.42,64.7 297.19,64.97 297.18,65.6 296.81,65.64 296.75,66.91 297.25,67.21 297.73,67.02 297.65,66.8 297.85,66.76 298.06,66.21 297.52,66.02 297.77,65.96ZM297.47,64.11 297.23,64.52 297.78,64.98 297.51,65.15 297.65,65.7 297.93,65.7 297.81,66.02 298.54,66.68 298.58,66.36 298.93,66.37 299.32,65.94 299.37,65.46 299.87,65.13 299.56,64.26 299.26,64.27 298.85,63.85 299.24,63.13 298.35,63.08 298.13,62.51 298.3,62.03 298.12,62.06 297.78,61.2 296.92,61.52 296.8,62.15 296.31,62.12 296.1,62.44 295.83,62.2 295.2,62.75 294.86,62.7 294.86,61.97 294.56,61.92 294.2,62.42 294.23,62.83 293.88,62.95 294.02,63.25 293.82,63.45 294.31,64.52 294.53,64.56 293.91,65.05 294.4,65.27 294.57,65.7 294.35,66.44 293.9,66.45 293.56,67.2 293.54,67.63 293.83,67.78 294.14,68.51 293.77,69.72 293.47,69.94 293.73,70.45 294.91,70.91 295.13,70.68 295.48,70.77 295.27,70.25 295.98,69.01 296.24,68.97 296.34,68.65 296.43,68.81 296.8,68.25 297.44,68.24 297.77,67.83 297.96,67.47 297.64,67.1 297.25,67.21 296.75,66.91 296.81,65.64 296.43,65.89 296.2,65.68 295.75,65.79 295.44,65.44 295.45,65.03 295.97,64.68 295.76,64.27 296.45,63.94 296.34,63.7 296.62,63.51 296.96,64.02 297.47,64.11ZM297.21,64.95 296.78,65.02 296.96,65.6 297.18,65.6 297.21,64.95ZM290.38,73.06 291.57,72.7 291.81,72.37 292.06,72.38 292.06,72.05 292.77,72.16 293.63,71.53 293.73,70.45 293.47,69.94 293.77,69.72 294.14,68.51 293.83,67.78 293.54,67.63 293.56,67.2 293.9,66.45 294.35,66.44 294.57,65.7 294.4,65.27 293.91,65.05 294.53,64.56 294.31,64.52 294.13,63.98 294.06,64.29 293.56,64.56 293.03,64.52 292.74,64.82 292.31,64.69 291.94,65.63 291.5,65.57 291.14,65.95 290.87,67.36 290.51,67.74 290.8,68.68 290.38,69.47 290.61,71.53 290.23,72.64 290.38,73.06ZM277.17,60.94 277.85,62.62 277.63,62.94 278.33,63.71 278.34,64.23 278.67,63.93 278.8,64.17 279.17,63.8 280.11,63.78 280.17,64.66 279.44,65.24 280.25,65.54 280.5,65.96 280.84,65.95 280.97,66.63 281.23,66.52 281.33,66.88 281.78,67.05 282.08,66.71 281.9,66.38 282.45,66.17 283.01,66.4 283.34,66.06 284.09,65.93 284.2,66.57 283.42,67.43 283.53,67.8 283.36,67.97 284.18,68.91 285.76,68.32 285.97,66.68 286.6,65.99 286.78,66 286.97,66.51 286.48,67.56 287.19,67.8 288.03,68.55 288.78,68.5 288.8,67.96 288.93,68.14 289.07,67.99 289.05,67.39 289.92,66.39 289.9,66.15 290.22,66.13 290.15,65.88 290.63,66.15 291.14,65.68 291.09,65.99 291.34,65.93 291.5,65.57 291.94,65.63 292.31,64.69 292.74,64.82 293.03,64.52 293.5,64.58 294.06,64.29 293.87,62.98 294.23,62.83 294.2,62.42 294.56,61.92 294.86,61.97 294.86,62.7 295.2,62.75 295.83,62.2 296.1,62.44 296.31,62.12 296.8,62.15 296.92,61.52 297.78,61.2 298.12,62.06 298.3,62.03 298.13,62.51 298.38,63.13 299.2,63.17 299.42,62.75 299.24,61.82 299.5,61.54 299.84,61.79 300.1,62.56 300.47,61.96 301.39,61.41 301.7,61.46 301.94,61.09 302.4,61.1 302.44,60.87 302.85,61.06 303.23,60.88 303.26,60.64 303.57,60.63 303.7,60.09 303.32,59.91 303.54,59.7 303.39,58.92 303.12,58.4 302.27,58.78 302.05,57.8 302.24,57.27 301.97,56.65 301.64,56.56 301.84,56.16 302.74,56.63 302.79,56.09 303.18,55.83 303,55.35 303.6,55.18 303.61,54.88 303.3,54.72 303.37,54.96 303,55.12 302.85,54.61 302.42,54.2 304.26,52.45 304.42,53.11 304.53,53.02 304.81,51.59 305.22,51.48 305.26,50.13 305.83,49.45 305.76,49.18 306.06,48.74 305.13,47.83 304.86,48.24 304.41,48.4 303.71,48.21 303,48.34 302.63,47.22 302.79,46.95 302.17,46.56 301.95,46.88 301.71,46.85 301.18,46.44 301.79,45.82 301.68,45.49 300.82,45.45 300.03,46.18 300.08,46.46 300.73,46.53 300.79,47.09 300.66,47.43 300.09,47.8 299.13,49.71 299.36,49.75 299.35,50.04 297.81,50.99 296.72,50.51 295.8,52.48 295.82,52.86 295.53,53.01 295.94,53.71 296.27,53.42 296.79,53.39 297.38,53.77 297.81,53.22 298.57,53.25 299.72,54.43 299.91,55.21 299.37,55.3 298.91,55.05 297.75,55.43 297.42,55.34 297.37,55.66 296.59,55.76 296.17,56.66 295.36,57.1 294.55,57.1 293.63,58.05 292.85,57.91 292.44,57.57 291.9,57.6 291.42,58.63 291.95,59.61 291.02,60.15 290.44,60.96 289.54,61.41 287.47,61.43 285.01,62.73 284.52,62.61 284.53,62.3 283.42,62.29 282.07,61.77 281.8,61.37 280.86,61.12 279.51,61.27 277.17,60.94ZM303.53,65.38 304.15,65.45 304.74,64.52 305.69,63.93 305.79,63.34 305.29,62.37 305.49,61.91 305.31,61.9 304.87,60.94 304.88,60.44 304.47,60.86 304.28,60.29 303.8,59.91 303.57,60.63 303.26,60.64 303.23,60.88 302.85,61.06 302.44,60.87 302.4,61.1 301.94,61.09 301.7,61.46 301.39,61.41 300.47,61.96 300.1,62.56 299.84,61.79 299.5,61.54 299.28,61.73 299.4,62.89 298.85,63.85 299.26,64.27 299.56,64.26 299.85,65.09 300.49,64.77 301.13,63.79 301.82,63.75 302.25,64.3 301.23,65.73 301.27,66 301.72,66.01 301.63,66.43 301.09,66.66 301.14,66.96 301.71,66.74 301.67,66.53 301.92,66.59 302.41,65.94 303.53,65.38ZM309.6,61.5 309.9,60.63 310.28,60.79 310.26,61.06 310.65,61.48 310.41,61.03 311.15,60.73 311.32,59.9 310.86,59.99 310.41,59.67 310.37,59.09 310.08,59.4 309.95,59.11 309.25,59.42 309.23,59.76 308.88,59.84 308.37,58.39 308.05,58.64 308.09,58.96 307.78,59.05 307.56,58.3 307.05,58.32 306.96,57.48 306.57,57.3 306,57.44 305.69,56.92 305.36,57.1 304.91,56.88 304.4,57.02 304,56.54 303.96,55.77 303.25,55.79 302.79,56.09 302.74,56.63 302.45,56.32 302.25,56.5 301.76,56.2 301.64,56.56 301.97,56.65 302.24,57.27 302.05,57.8 302.27,58.78 303.12,58.4 303.52,59.59 303.3,59.82 303.42,60.03 303.86,59.95 304.28,60.29 304.47,60.86 304.88,60.44 304.87,60.94 305.31,61.9 305.49,61.91 305.32,62.59 305.79,63.34 305.58,63.75 306.04,63.7 306.54,63.05 306.61,62.6 306.93,62.39 307.25,62.87 308.11,63.05 308.32,62.74 308.03,62.11 308.95,62.07 309.37,61.43 309.6,61.5ZM303.57,55.87 303.96,55.77 304,56.54 304.4,57.02 304.91,56.88 305.36,57.1 305.69,56.92 306,57.44 306.57,57.3 306.96,57.48 307.05,58.32 307.56,58.3 307.78,59.05 308.09,58.96 308.05,58.64 308.37,58.39 308.88,59.84 309.23,59.76 309.25,59.42 309.95,59.11 310.08,59.4 310.37,59.09 310.41,59.67 311.14,60 311.31,59.09 310.97,57.9 311.5,57.71 311.89,57.17 312.95,57.64 313.14,57.49 313.14,57.04 313.91,55.82 314.18,54.24 314.78,53.66 314.55,53.27 314.68,52.86 315.1,52.59 313.13,53.04 312.66,53.32 312.56,53.66 311.03,53.69 310.67,53.08 310.85,52.8 310.54,52.33 310.68,51.94 310.24,51.95 309.52,51.13 309.08,51.23 308.74,50.88 307.82,50.88 307.53,50.54 307.6,49.93 307.33,49.78 307.3,49.16 306.92,48.71 306.98,48.33 306.82,48.39 306.91,48.2 306.46,47.4 306.56,47.12 305.97,46.39 306.12,46.19 305.68,46.05 305.61,45.72 305.14,45.54 304.87,45.7 303.52,45.02 301.7,45.26 301.5,45.35 301.82,45.75 301.18,46.44 301.84,46.91 302.17,46.56 302.79,46.95 302.63,47.22 303,48.34 303.71,48.21 304.41,48.4 304.86,48.24 305.13,47.83 306.06,48.74 305.76,49.18 305.83,49.45 305.26,50.13 305.22,51.48 304.81,51.59 304.53,53.02 304.42,53.11 304.26,52.45 302.42,54.2 303.03,55.13 303.37,54.96 303.3,54.72 303.61,54.88 303.6,55.18 303,55.35 303.18,55.83 303.57,55.87ZM300.9,78.35 301.27,78.86 301.97,78.69 301.95,78.28 301.34,77.62 300.9,78.35ZM301.97,77.47 301.32,77.1 301.12,77.26 301.82,77.73 301.97,77.47ZM297.31,73.11 297.17,73.3 296.79,72.5 296.41,72.69 296.37,73 296.97,73.37 297.05,73.72 297.63,73.9 297.75,74.37 298.16,74.33 297.94,75.09 298.22,75.14 298.38,75.84 298.76,75.81 298.85,75.49 299.18,75.68 299.08,76.23 298.57,76.04 298.7,76.42 298.39,76.79 298.48,77.23 298.86,77.46 298.73,77.96 299.92,78.13 300.5,78.74 301.37,77.56 301.2,77.15 301.97,77.47 301.97,77.32 301.46,76.64 301.43,76.26 300.96,76 300.31,73.49 299.24,72.76 299.25,72.28 298.86,72.43 298.78,72.87 298.46,72.97 298.38,73.33 298.18,73.38 297.95,72.94 297.59,73.26 297.31,73.11ZM298.43,82.39 298.8,82.46 298.91,83.61 299.27,83.67 299.61,83.3 299.77,83.84 300.26,83.66 300.49,84.09 300.78,83.15 300.94,82.97 301.19,83.08 301.06,82.67 301.26,82.77 301.49,82.37 301.63,82.44 301.54,81.85 301.77,81.54 301.61,81.09 301.97,81.26 302,80.48 301.83,80.37 302.14,80 301.72,79.87 301.09,79.1 301.27,78.79 300.99,78.62 300.99,78.36 300.5,78.74 299.92,78.13 299.62,78.19 299.44,78.9 299.24,78.96 299.4,79.31 298.88,79.39 298.74,80.25 298.04,81.03 298.43,81.81 298.43,82.39ZM302.16,79.88 302.32,79.95 302.29,79.71 301.96,79.59 302.16,79.88ZM296.6,73.92 296.63,74.11 296.16,74.37 295.96,73.93 295.66,73.85 295.64,74.56 295.35,74.68 295.29,75.23 294.9,75.23 295.2,76.03 295.63,76.3 295.91,76.06 295.91,77.18 295.5,77.38 295.37,77.86 296.06,78.36 295.76,78.85 296.14,80.13 296.67,79.75 296.9,79.93 296.72,80.5 297.22,79.97 297.54,80.47 298,80.48 298.19,80.75 298.89,79.95 298.88,79.39 299.4,79.31 299.24,78.96 299.63,78.35 299.35,77.94 298.79,78.04 298.86,77.46 298.36,77 298.7,76.42 298.57,76.04 299.08,76.23 299.18,75.68 298.85,75.49 298.76,75.81 298.38,75.84 298.22,75.14 297.94,75.09 298.16,74.33 297.75,74.37 297.63,73.9 297.19,73.84 296.97,73.37 296.43,72.98 296.16,73.26 296.58,73.55 296.6,73.92ZM299,87.3 298.92,86.87 299.12,87.23 299.13,86.92 299.38,86.88 299.22,86.56 299.45,86.52 299.6,86.76 299.87,86.58 299.79,86.27 299.68,86.55 299.48,86.32 299.72,85.76 299.6,85.52 299.95,85.25 299.58,84.85 299.94,84.61 299.83,85 300.14,84.83 300.05,84.5 300.46,84.09 300.26,83.66 299.77,83.84 299.61,83.3 299.27,83.67 298.91,83.61 298.72,82.36 298.42,82.39 298.36,82.68 297.74,83.11 297.52,82.84 297.04,83.3 297.17,83.87 296.55,84.53 296.6,85.22 296.13,85.98 295.87,87.31 296.24,87.56 296.4,87.43 296.53,87.84 296.82,87.76 296.98,88.95 297.3,89.4 298.16,88.33 298.12,87.89 298.61,87.96 298.79,87.58 298.65,87.48 299,87.3ZM298.19,80.75 298,80.48 297.54,80.47 297.22,79.97 296.72,80.5 296.9,79.93 296.67,79.75 296.28,80.17 295.51,80.1 295.29,80.42 295.11,80.33 295.15,80.58 294.31,80.8 293.95,81.2 294.25,82.34 293.75,82.92 293.58,83.49 293.62,83.78 293.87,83.73 293.86,84.79 294.11,84.93 293.96,85.55 294.24,85.55 293.92,86.16 294.02,86.85 294.54,86.64 294.74,86.85 294.17,87.71 294.43,88.01 295.41,87.56 295.84,87.9 295.86,86.94 296.64,85.07 296.55,84.53 297.17,83.87 297,83.37 297.52,82.84 297.74,83.11 298.36,82.68 298.48,82.33 298.36,81.61 298.04,81.19 298.19,80.75ZM296.37,73 296.45,72.62 296.79,72.5 297.17,73.3 297.37,73.08 297.8,73.18 297.95,72.94 298.18,73.38 298.38,73.33 298.46,72.97 298.78,72.87 298.86,72.43 299.37,72.35 299.66,71.59 300.31,71.03 300.18,70.68 300.36,70.7 300.29,70.92 300.71,70.8 300.69,70.41 300.97,70.3 300.85,70.07 301.57,69.76 301.65,69.92 302.01,69.56 302.17,69.74 302.53,69.65 302.7,68.89 302.17,68.86 302.15,68.68 301.57,68.85 300.73,68.27 300.23,68.48 299.74,69.31 299.33,69.34 298.94,68.73 299.26,68.53 299.29,68.22 299.16,68.3 298.91,67.82 298.55,67.95 297.9,67.58 297.44,68.24 296.8,68.25 296.43,68.81 296.34,68.65 296.24,68.97 295.98,69.01 295.68,69.79 295.36,70.06 295.48,70.8 295.34,71.29 296.1,70.82 294.82,72.39 295.22,72.52 295.55,73.1 296.37,73ZM292.72,76.37 293.21,76.26 293.43,76.5 293.74,76.29 293.85,77.13 294.59,77.25 294.56,77.55 294.83,77.7 295.16,77.49 295.3,77.81 295.5,77.38 295.89,77.23 295.91,76.06 295.63,76.3 295.2,76.03 294.9,75.23 295.3,75.2 295.35,74.68 295.64,74.56 295.61,73.9 295.96,73.93 296.26,74.34 296.64,74.1 296.58,73.55 296.37,73.55 296.1,73.05 295.52,73.08 295.22,72.52 294.82,72.39 296.1,70.82 295.36,71.31 295.47,70.73 295.31,70.86 295.13,70.68 294.91,70.91 293.73,70.45 293.63,71.53 293.13,71.97 292.77,72.16 292.06,72.05 292.06,72.38 291.81,72.37 291.57,72.7 290.38,73.06 290.59,74.11 291,74.57 291.26,75.59 292.16,76.34 292.72,76.37ZM291.05,75.17 290.96,75.05 290.7,75.28 290.58,75.05 290.22,75.18 289.62,75.02 289.44,75.2 290.16,75.77 290.02,76.09 289.63,76.01 289.5,76.46 289.59,77.31 290.12,77.77 290.2,78.15 290.08,78.68 289.89,78.53 289.35,79.14 289.04,78.89 288.81,79.13 288.69,78.99 288.43,79.13 288.58,79.48 288.37,80.09 288.5,80.29 288.66,80.07 289.14,81.09 289.27,81.16 289.43,80.55 289.78,80.22 290.56,80.28 290.5,79.78 290.85,79.67 291.81,80.01 292.29,80.57 292.9,80.17 292.95,80.64 293.15,80.67 293.57,80.08 293.76,80.68 293.61,80.97 293.9,81.29 294.31,80.8 295.15,80.58 295.11,80.33 295.29,80.42 295.51,80.1 295.91,80.27 296.14,80.13 295.76,78.85 296.07,78.44 295.87,78.16 295.59,78.17 295.16,77.49 294.83,77.7 294.56,77.55 294.59,77.25 294.19,77.12 293.99,77.27 293.74,76.29 293.43,76.5 293.21,76.26 292.33,76.43 291.58,76.02 291.05,75.17ZM292.02,87.64 292.19,86.98 292.66,87.06 292.87,87.41 293.03,86.96 292.85,86.75 293.25,86.49 293.58,86.8 293.94,86.6 294.01,85.75 294.24,85.55 293.96,85.55 294.11,84.93 293.86,84.79 293.87,83.73 293.62,83.78 293.58,83.49 294.25,82.23 294.15,81.59 293.61,80.97 293.76,80.68 293.57,80.08 293.15,80.67 292.95,80.64 292.89,80.18 292.29,80.57 291.81,80.01 290.85,79.67 290.5,79.78 290.56,80.28 290.37,80.4 289.87,80.19 289.43,80.55 289.19,81.88 289.46,83.46 288.79,84.17 289.47,84.1 289.6,84.66 289.28,84.74 289.27,85.29 289.47,85.31 289.69,85.95 289.97,85.49 290.26,85.83 290.61,85.28 291.28,85.37 291.19,85.84 291.49,85.98 290.97,87.29 291.27,87.03 291.47,87.22 291.45,87.75 292.02,87.64ZM293.56,91.38 293.68,90.62 293.89,91.04 294.38,90.8 294.61,90.98 294.52,90.72 294.71,90.53 294.89,90.89 295.19,90.48 295.58,90.73 295.65,90.41 295.83,90.6 296.51,90.31 296.89,89.47 297.19,89.28 296.82,87.76 296.53,87.84 296.4,87.43 295.82,87.39 295.84,87.9 295.41,87.56 294.43,88.01 294.17,87.71 294.74,87.07 294.71,86.79 294.54,86.64 294.04,86.88 294,86.6 293.58,86.8 293.25,86.49 292.85,86.75 292.99,87.36 292.19,86.98 291.94,87.72 291.94,88.75 291.4,89.52 291.36,90.37 290.75,90.87 290.68,91.43 290.35,91.4 290.39,91.85 290,91.87 289.74,92.26 289.9,92.53 289.66,93.27 289.93,94.33 290.54,94.03 290.18,93.33 290.42,92.89 291.97,92.28 292.14,91.99 292.35,92.12 292.79,91.81 292.93,91.93 293.09,91.5 293.27,91.88 293.56,91.38ZM289.48,85.73 289.34,86.17 288.9,86.2 289.08,86.19 289.02,86.5 288.69,86.33 288.63,86.8 288.35,86.46 288.12,86.94 287.76,87.07 287.66,86.79 287.47,86.94 287.21,86.35 286.98,86.91 286.15,87.32 286.02,87.8 285.21,87.26 284.73,87.82 284.49,87.77 284.71,88.26 284.77,88.05 285.11,88.12 285.26,88.64 286.05,88.6 286.14,89.37 285.64,89.61 285.57,90.11 286.84,90.5 286.56,91.02 286.7,91.75 287,91.77 287.39,92.29 287.86,92.21 288.11,92.42 288.24,92.28 288.23,92.44 288.63,92.16 289.14,92.33 289.14,92.59 289.61,92.35 289.79,92.49 289.95,91.92 290.39,91.85 290.35,91.4 290.68,91.43 290.75,90.87 291.36,90.37 291.4,89.52 291.94,88.75 292.02,87.64 291.45,87.75 291.47,87.22 291.27,87.03 290.97,87.29 291.49,85.98 291.19,85.84 291.28,85.37 290.61,85.28 290.26,85.83 289.97,85.49 289.78,85.97 289.48,85.73ZM290.11,94.61 289.26,94.8 288.61,95.72 288.64,96.89 289.58,97.39 290.5,96.64 290.73,95.57 291.07,95.2 290.97,94.62 290.69,94.41 290.11,94.61ZM293.9,112.98 294.37,112.93 294.54,112.47 293.9,112.98ZM286.37,82.04 286.47,81.59 286.56,82.1 286.75,82.13 286.85,81.66 287.33,81.62 287.57,81.02 287.87,81.4 288.31,81.22 288.33,81.81 288.64,81.9 288.58,82.31 288.71,82.08 288.77,82.5 289.09,82.54 289.27,82.09 289.31,81.24 289.06,80.74 288.92,80.86 288.66,80.07 288.5,80.29 288.37,80.09 288.58,79.48 288.43,79.13 288.69,78.99 288.81,79.13 289.04,78.89 289.35,79.14 289.89,78.53 290.08,78.68 290.2,78.15 289.73,77.34 289.28,77.32 288.51,76.6 288.26,76.95 288.55,77.4 288.19,77.65 287.85,78.69 287.48,78.62 287.06,79.8 286.73,79.82 286.56,79.39 286.23,79.58 285.83,79.21 285.55,79.59 285.74,80.02 285.33,80.69 285.7,80.91 285.8,81.43 286.21,81.48 286.37,82.04ZM281.17,84 281.63,85.44 281.84,85.71 282.11,85.67 282.57,85.24 282.71,85.46 283,85.22 282.88,83.85 283.49,83.12 283.57,82.48 283.88,82.35 283.85,81.83 284.43,81.89 284.26,82.02 284.46,82.46 284.3,82.74 284.57,83.05 285.06,82.67 285.31,83.25 286.31,83.1 286.21,82.62 285.9,82.64 285.64,82.34 285.62,82.05 285.97,81.69 286.38,82.11 286.21,81.48 285.8,81.43 285.7,80.91 285.33,80.69 285.74,80.02 285.54,79.63 285.83,79.21 286.23,79.58 286.56,79.39 286.73,79.82 287.06,79.8 287.48,78.62 287.85,78.69 288.19,77.65 288.55,77.4 288.26,76.95 288.51,76.54 287.98,76.69 287.44,76.12 287.21,76.27 287.07,75.85 286.42,75.99 286.04,75.62 285.6,75.87 285.47,75.53 285.19,75.99 284.64,75.92 284.29,75.67 284.42,74.94 284.18,74.54 283.17,74.23 283.18,73.83 282.91,73.48 282.65,73.82 282.14,74 282.48,74.62 282.2,75.09 281.83,75.25 281.84,74.53 281.63,75.27 281.12,75.1 281.16,75.92 280.69,75.9 280.65,76.12 280.4,75.78 280.21,76 279.88,75.36 279.72,75.82 278.86,75.2 278.4,73.82 277.81,73.64 277.37,74.18 277.42,74.53 277.75,74.82 277.35,75.58 277.48,75.93 278.22,76.39 278.41,77.15 278.89,77.83 278.6,78.1 278.96,78.73 279.16,82.19 279.37,82.55 279.4,82.01 279.72,81.57 280.18,82.34 280.02,82.6 280.31,83.23 280.68,82.93 281.17,84ZM289.27,82.09 289.09,82.54 288.77,82.5 288.71,82.08 288.58,82.31 288.64,81.9 288.33,81.81 288.31,81.22 287.87,81.4 287.75,81.04 287.44,81.04 287.38,81.56 287.25,81.69 287.02,81.51 286.71,82.15 286.47,81.59 286.38,82.11 285.97,81.69 285.62,82.05 285.9,82.64 286.27,82.72 286.24,83.16 285.35,83.19 285.18,83.75 284.87,83.87 284.36,83.6 284.17,83.91 283.93,83.64 283.6,84.2 283.76,84.91 284.07,85.01 284.42,84.73 284.68,85.22 284.31,86.3 284.83,86.91 284.62,87.16 284.63,87.75 285.21,87.26 286.02,87.8 286.15,87.32 286.98,86.91 287.21,86.35 287.47,86.94 287.66,86.79 287.84,87.08 288.31,86.48 288.63,86.8 288.69,86.33 289.02,86.5 289.08,86.19 288.9,86.2 289.34,86.17 289.51,85.59 289.27,85.29 289.28,84.74 289.49,84.65 289.52,84.21 288.79,84.17 289.46,83.46 289.27,82.09ZM285.31,83.25 285.06,82.67 284.89,82.94 284.51,83 284.25,82.22 284.43,81.89 283.85,81.83 283.88,82.35 283.57,82.48 283.49,83.12 282.88,83.85 282.98,85.27 282.71,85.46 282.57,85.24 281.84,85.71 280.68,82.93 280.31,83.23 280.02,82.6 280.18,82.34 279.72,81.57 279.4,82.01 279.37,82.55 279.16,82.19 279.11,81.01 278.97,81.59 278.62,81.4 278.71,82.48 278.39,82.65 278.21,82.29 278.13,82.83 278.32,83.53 278.44,83.31 278.71,83.48 278.71,85.99 278.31,86.45 278.17,86.34 278.14,86.69 277.72,87.13 277.8,87.48 277.55,87.64 277.53,88.08 277.75,88.49 277.53,88.84 277.65,88.97 278.09,88.61 278.88,88.51 278.67,89.03 278.88,89.29 278.89,89.9 279.53,90.11 279.56,90.32 279.16,91.45 279.97,91.61 280.17,92.45 280.58,92.5 281.12,92.03 281.22,92.82 281.76,92.95 281.83,92.26 281.55,91.34 281.67,90.99 282.27,91.07 282.51,90.54 283.03,91.04 283.32,90.5 283.53,90.81 283.64,90.51 283.96,90.95 284.12,90.49 284.38,90.67 284.74,90.47 284.88,89.97 285.33,89.63 285.54,89.94 285.64,89.61 286.14,89.37 286,88.55 285.26,88.64 285.11,88.12 284.77,88.05 284.71,88.26 284.58,88.1 284.49,87.77 284.83,86.91 284.31,86.3 284.67,85.13 284.42,84.73 283.82,84.99 283.6,84.2 283.93,83.64 284.17,83.91 284.36,83.6 284.61,83.84 285.18,83.75 285.31,83.25ZM269.71,70.85 268.47,70.27 267.43,70.36 266.28,70.73 266.05,71.22 265.61,71.5 265.05,71.35 264.16,71.93 263.13,71.88 262.97,71.48 262.47,71.4 261.69,72.12 260.43,71.8 259.8,73.24 259.04,73.32 258.93,73.71 258.66,73.82 258.68,74.45 259.15,75.15 259.3,75.82 258.97,76.41 258.74,75.86 258.4,76.12 259.01,78.32 259.67,78.41 260.04,78.97 261.03,79.49 261.13,79.84 261.42,79.24 262.1,79.35 262.18,79.76 263.27,80.49 263.6,81.08 264.12,80.91 264.48,81.73 264.86,81.98 265.13,81.82 265.11,82.31 265.6,82.44 265.72,82.27 266,82.95 266.19,82.57 266.41,82.96 266.7,82.67 267.23,83.09 268.76,82.72 268.98,83.99 269.24,83.12 269.79,82.46 270.7,82.7 271.03,83.03 271.31,82.73 271.46,82.81 271.59,83.5 272.06,83.72 272.11,84.51 273.82,84.26 274.28,83.44 274.89,83.2 275.83,82.38 276.43,82.58 277.06,83.2 277.39,82.99 277.57,82.02 278.14,82.61 278.3,82.25 278.39,82.65 278.63,82.57 278.62,81.4 278.97,81.59 279.11,81.01 279.07,79.96 278.96,78.73 278.6,78.1 278.89,77.83 278.41,77.15 278.22,76.39 277.36,76.07 277.31,76.79 276.72,76.88 276.78,77.38 276.19,77.04 276.16,77.49 275.98,77.17 275.82,77.37 275.51,77.27 275.44,76.67 275.08,76.49 275.22,76.31 274.91,76.29 274.61,75.91 274.14,76.26 273.72,76.05 273.52,76.2 273.02,75.81 272.26,75.84 271.54,75.27 270.9,75.3 270.41,75.04 269.64,73.87 269.87,73.46 269.73,72.97 269.87,72.74 269.58,72.62 269.45,72.13 269.76,71.75 269.8,71.21 269.4,70.96 269.71,70.85ZM290.38,73.06 290.23,72.64 290.61,71.53 290.38,69.47 290.8,68.68 290.51,67.74 290.91,67.26 291.25,66.1 291.06,65.96 291.14,65.68 290.7,66.14 290.15,65.88 290.22,66.13 289.9,66.15 289.92,66.39 289.05,67.39 289.07,67.99 288.93,68.14 288.8,67.96 288.78,68.5 288.13,68.59 287.68,68.19 287.31,68.61 287.31,69.64 288.65,70.42 288.61,71.98 287.75,72 287.86,72.47 287.52,72.6 286.54,72.34 286.58,72.81 286.31,73.09 286.72,73.4 286.41,74.08 286.58,74.57 285.9,74.6 285.71,74.86 285.97,75.12 285.92,75.43 285.5,75.55 285.56,75.83 286.04,75.62 286.42,75.99 287.07,75.85 287.26,76.31 287.44,76.12 287.98,76.69 288.47,76.5 289.28,77.32 289.59,77.31 289.63,76.01 290.21,75.96 289.51,75.07 290.54,75.04 290.7,75.28 291.03,74.93 291,74.57 290.59,74.11 290.38,73.06ZM286.51,71.37 286.36,72.11 286.17,71.82 285.89,71.85 286.05,71.73 285.85,71.74 285.76,71.39 285.38,71.29 285.52,70.77 285.17,69.51 284.64,69.21 284.68,68.9 284.18,68.91 283.41,68.23 283.42,67.43 284.2,66.57 284.09,65.93 283.34,66.06 283.01,66.4 282.45,66.17 281.9,66.38 282.08,66.71 281.78,67.05 281.33,66.88 281.23,66.52 280.97,66.63 280.84,65.95 280.5,65.96 280.25,65.54 279.44,65.24 280.17,64.66 280.11,63.78 279.17,63.8 278.8,64.17 278.67,63.93 278.34,64.23 278.33,63.71 277.63,62.94 277.85,62.62 277.17,60.94 276.1,61.22 276.05,62.21 275.3,62.75 275.14,62.45 274.53,62.84 273.76,64.09 272.93,64.22 272.37,66.46 273.12,66.28 273.18,66.66 273.73,66.66 273.89,66.96 274.37,66.9 274.56,67.51 274.97,67.39 275.46,67.6 275.7,67.44 276.26,67.81 276.38,67.62 276.67,67.69 276.79,67.13 277.06,67.15 276.96,66.26 277.35,66.3 278.09,66.87 278.28,66.51 278.58,66.65 278.82,66.42 280.13,67.69 280.06,67.26 280.91,67.76 280.9,68.01 281.2,68.25 281.6,68.28 281.82,68.54 282,68.43 282.64,69.36 282.45,69.55 283.07,70.67 282.94,71.24 282.69,71.32 282.74,71.73 282.5,71.6 282.29,71.84 282.4,72.2 281.92,72.65 281.93,73.08 282.26,73.42 281.96,73.78 280.95,73.38 280.76,73.68 281.17,74.45 281.58,74.43 281.62,74.68 281.88,74.57 281.87,75.27 282.46,74.76 282.14,74 282.65,73.82 282.91,73.48 283.18,73.83 283.17,74.23 284.18,74.54 284.42,74.94 284.29,75.67 284.64,75.92 285.11,76.02 285.45,75.82 285.41,75.54 285.86,75.51 285.97,75.12 285.71,74.86 285.9,74.6 286.58,74.57 286.41,74.08 286.72,73.4 286.31,73.09 286.58,72.81 286.54,72.34 286.9,72.32 287.25,72.64 287.84,72.5 287.75,72 288.58,72.03 288.62,70.34 287.31,69.64 287.18,69.3 286.62,69.31 286.64,69.92 286.37,70.17 286.5,70.59 286.96,70.85 286.9,71.34 286.51,71.37ZM282.83,70.45 282.45,69.55 282.6,69.25 282,68.43 281.82,68.54 281.6,68.28 281.2,68.25 280.9,68.01 280.91,67.76 280.06,67.26 280.13,67.69 278.82,66.42 278.58,66.65 278.28,66.51 278.09,66.87 277.35,66.3 276.96,66.26 277.06,67.15 276.79,67.13 276.67,67.69 276.38,67.62 276.26,67.81 275.7,67.44 275.46,67.6 274.97,67.39 274.56,67.51 274.37,66.9 273.89,66.96 273.73,66.66 273.18,66.66 273.12,66.28 272.55,66.38 270.11,67.32 270.28,67.68 270.53,67.56 270.52,68.43 271.07,68.8 271.3,69.49 270.73,69.76 270.74,70.12 271.04,70.2 271.08,70.86 270.85,70.96 270,70.57 269.94,70.89 269.42,70.92 269.43,71.11 269.8,71.21 269.76,71.75 269.45,72.13 269.58,72.62 269.87,72.74 269.73,72.97 269.87,73.46 269.64,73.87 270.11,74.74 270.7,75.22 271.54,75.27 272.26,75.84 273.02,75.81 273.52,76.2 273.72,76.05 274.14,76.26 274.61,75.91 274.91,76.29 275.22,76.31 275.08,76.49 275.44,76.67 275.51,77.27 275.82,77.37 275.98,77.17 276.21,77.49 276.25,77.01 276.78,77.38 276.72,76.88 277.31,76.79 277.33,76.1 277.73,76.12 277.35,75.58 277.75,74.82 277.42,74.53 277.37,74.18 277.81,73.64 278.4,73.82 278.76,75.01 279.27,75.6 279.72,75.82 279.88,75.36 280.21,76 280.4,75.78 280.65,76.12 280.69,75.9 281.16,75.92 281.12,75.1 281.63,75.27 281.78,74.63 281.5,74.38 281.17,74.45 280.82,73.47 281.19,73.45 281.74,73.82 282.26,73.42 281.93,73.08 281.92,72.65 282.4,72.2 282.29,71.84 282.5,71.6 282.81,71.64 282.69,71.32 282.94,71.24 283.07,70.67 282.83,70.45ZM287.27,69.36 287.31,68.61 287.66,68.26 287.19,67.8 286.48,67.56 286.97,66.51 286.78,66 286.6,65.99 285.97,66.68 285.76,68.32 284.29,68.87 284.68,68.9 284.64,69.21 285.17,69.51 285.52,70.77 285.38,71.29 285.76,71.39 285.85,71.74 286.08,71.71 286.36,72.11 286.43,71.45 286.93,71.27 286.93,70.78 286.5,70.59 286.36,70.13 286.64,69.92 286.61,69.32 287.27,69.36ZM276.39,61.04 275.53,59.14 275.33,59.11 275.41,58.71 274.72,58.65 273.51,57.72 270.88,57.39 270.68,56.81 271.03,56.16 271.05,55.14 270.38,53.77 269.57,53.18 269.08,53.26 268.52,52.64 267.97,52.39 268.09,52.17 267.74,51.94 267.91,51.79 267.82,51.5 266.89,51.57 266.58,52.44 265.79,52.62 265.59,52.96 265.7,54.29 265.55,54.63 264.96,54.92 264.75,54.7 263.93,54.76 263.03,54.4 262.27,56.76 262.56,57.37 261.92,57.33 261.79,57.11 259.89,57.81 260.4,58.23 260.39,58.97 260.8,60.37 260.38,60.59 260.6,60.79 260.26,60.89 260.14,62.06 258.16,63.02 257.78,63.56 256.89,63.55 256.33,64.56 256.28,64.42 255.71,64.65 255.6,64.09 255.24,64.41 254.84,64.3 254.91,64.57 253.94,65.05 253.95,65.66 253.5,65.98 253.84,66.54 253.8,67.12 254.01,67.25 254.15,67.03 254.42,67.07 254.86,67.31 254.89,68.52 255.15,68.89 254.91,69.16 254.51,69.15 254.5,69.4 255.41,69.57 255.46,69.92 255.87,70 256.16,71.25 256.56,71.1 256.77,71.5 257.2,71.7 258.14,71.73 258.02,72.13 258.28,73.02 259.04,73.45 259.8,73.24 260.43,71.8 261.69,72.12 262.47,71.4 262.97,71.48 263.13,71.88 264.16,71.93 265.05,71.35 265.57,71.52 265.95,71.31 266.39,70.68 268.36,70.28 269.77,70.88 269.94,70.89 270,70.57 270.92,70.94 271.12,70.82 271.04,70.2 270.74,70.12 270.73,69.76 271.3,69.49 271.28,69.26 271.07,68.8 270.52,68.43 270.53,67.56 270.28,67.68 270.11,67.32 272.42,66.53 272.34,66.2 272.64,65.79 272.93,64.22 273.76,64.09 274.53,62.84 275.14,62.45 275.3,62.75 276.05,62.21 276.18,61.79 275.98,61.47 276.39,61.04ZM300.44,91.04 300.85,91.86 302.01,87.25 301.59,86.8 301.02,87.19 300.1,89.17 300.02,90.1 300.44,91.04ZM294.03,90.94 293.85,91.41 294.07,91.21 294.27,91.39 294.41,91.05 294.03,90.94Z","polys":[["cn/shaanxi","M290.43,73.34 290.36,73.18 290.38,73.06 290.24,72.95 290.23,72.64 290.37,72.27 290.37,72.09 290.61,71.53 290.45,70.79 290.5,70.13 290.39,69.98 290.45,69.91 290.38,69.84 290.43,69.57 290.38,69.49 290.44,69.5 290.69,69.08 290.63,68.92 290.74,68.84 290.79,68.67 290.8,68.53 290.7,68.44 290.76,68.39 290.52,68.09 290.51,67.75 290.58,67.59 290.67,67.56 290.91,67.26 290.88,67.1 291.01,66.78 290.98,66.59 291.14,66.45 291.25,66.1 291.06,65.96 291.14,65.68 290.89,65.8 290.69,66.15 290.6,66.13 290.52,65.98 290.43,65.99 290.39,66.09 290.28,65.93 290.15,65.88 290.21,66.13 290.01,66.24 289.9,66.15 289.87,66.18 289.96,66.27 289.89,66.34 289.92,66.39 289.86,66.37 289.67,66.55 289.62,66.76 289.55,66.84 289.51,66.8 289.34,66.99 289.33,67.14 289.28,67.11 289.05,67.39 288.94,67.72 289.06,67.88 289.07,67.99 288.94,68.14 288.8,67.96 288.78,68.5 288.63,68.54 288.53,68.49 288.33,68.57 288.25,68.52 288.13,68.59 288.03,68.55 287.98,68.34 287.68,68.19 287.62,68.36 287.5,68.37 287.47,68.48 287.39,68.48 287.42,68.55 287.31,68.6 287.37,68.65 287.26,69.01 287.34,69.28 287.27,69.36 287.31,69.64 287.48,69.64 287.54,69.76 287.67,69.75 287.91,69.87 287.94,70.01 288,69.98 288.05,70.1 288.14,70.15 288.22,70.05 288.22,70.14 288.36,70.18 288.4,70.32 288.5,70.36 288.51,70.28 288.65,70.42 288.69,70.95 288.66,71.06 288.5,71.17 288.54,71.57 288.62,71.67 288.62,71.97 288.49,72.06 288.35,72.02 288.24,72.09 288.19,72.01 287.98,72.1 287.72,72.02 287.74,72.07 287.65,72.11 287.86,72.47 287.64,72.58 287.57,72.51 287.52,72.6 287.32,72.56 287.22,72.64 286.99,72.36 286.54,72.34 286.48,72.49 286.58,72.8 286.46,72.9 286.47,73 286.42,72.98 286.31,73.09 286.33,73.18 286.49,73.17 286.72,73.4 286.66,73.58 286.53,73.51 286.5,73.57 286.58,73.72 286.5,73.79 286.41,74.08 286.49,74.17 286.48,74.38 286.58,74.57 286.54,74.66 286.46,74.63 286.43,74.51 286.19,74.61 286.09,74.51 285.96,74.53 285.84,74.7 285.83,74.86 285.71,74.86 285.79,75.03 285.97,75.13 285.97,75.19 285.93,75.13 285.9,75.21 285.92,75.43 285.86,75.51 285.64,75.6 285.49,75.56 285.56,75.83 285.63,75.86 285.82,75.76 285.83,75.68 286.02,75.63 286.09,75.68 286.12,75.84 286.35,75.91 286.42,75.99 286.45,75.93 286.73,75.81 286.78,75.87 287.07,75.85 287.08,76.1 287.23,76.29 287.38,76.1 287.44,76.12 287.46,76.28 287.53,76.34 287.68,76.31 287.84,76.57 287.98,76.69 288.03,76.57 288.18,76.57 288.25,76.49 288.31,76.56 288.47,76.5 288.55,76.64 289.17,77.09 289.27,77.2 289.28,77.32 289.59,77.31 289.64,77.18 289.58,77.05 289.62,76.74 289.59,76.58 289.5,76.46 289.62,76.02 289.91,76.02 290.03,76.09 290.09,75.99 290.17,76.02 290.21,75.97 290.11,75.68 289.99,75.59 289.76,75.56 289.79,75.32 289.44,75.2 289.51,75.07 289.61,75.07 289.62,75.02 290.33,75.19 290.47,75.17 290.54,75.04 290.7,75.28 290.83,75.12 291,75.05 291.03,74.93 291,74.57 290.84,74.44 290.78,74.25 290.59,74.11 290.68,74.02 290.59,73.91 290.64,73.71 290.44,73.59 290.5,73.43 290.43,73.34Z",288.8871,72.0749,285.4935,65.6812,291.2475,77.3201],["cn/shandong","M296.41,72.68 296.62,72.55 296.78,72.59 296.82,72.52 296.98,72.66 296.93,72.7 297.07,72.89 297.17,73.3 297.25,73.28 297.27,73.12 297.35,73.08 297.49,73.25 297.59,73.26 297.68,73.13 297.8,73.18 297.79,72.98 297.96,72.94 298.1,72.99 298.08,73.1 298.18,73.14 298.13,73.23 298.17,73.38 298.38,73.33 298.47,72.95 298.53,72.89 298.69,72.94 298.78,72.88 298.72,72.81 298.86,72.55 298.87,72.42 299.11,72.38 299.24,72.28 299.38,72.36 299.43,72.3 299.41,72.12 299.59,71.93 299.66,71.59 299.75,71.55 299.79,71.61 299.82,71.51 299.87,71.56 299.93,71.52 299.92,71.34 300.01,71.41 300.08,71.15 300.21,71.06 300.2,71.15 300.31,71.03 300.31,70.97 300.2,70.99 300.24,70.9 300.12,70.83 300.18,70.68 300.31,70.71 300.32,70.64 300.36,70.69 300.3,70.92 300.71,70.8 300.65,70.57 300.66,70.5 300.74,70.5 300.69,70.41 300.83,70.3 300.87,70.44 300.97,70.28 300.98,70.18 300.85,70.07 301.03,70.14 301.29,69.95 301.39,69.95 301.57,69.76 301.48,69.84 301.65,69.92 301.63,69.81 301.98,69.57 302.04,69.7 302.14,69.59 302.17,69.74 302.34,69.76 302.46,69.7 302.43,69.63 302.52,69.67 302.59,69.44 302.46,69.45 302.48,69.32 302.62,69.22 302.57,69.07 302.7,68.89 302.31,68.89 302.24,68.81 302.18,68.87 302.13,68.77 302.17,68.71 302.07,68.67 301.92,68.81 301.63,68.78 301.57,68.86 301.46,68.78 301.39,68.58 301.22,68.64 301.15,68.59 301.15,68.44 301.04,68.44 300.94,68.29 300.75,68.27 300.37,68.47 300.22,68.49 300.27,68.54 300.21,68.59 300.25,68.68 299.84,68.95 299.89,69.12 299.74,69.31 299.48,69.28 299.33,69.34 299.3,69.2 299.19,69.21 299.2,69.09 299.14,69.17 299.16,69.08 299.05,69.13 298.94,68.73 299.02,68.56 299.26,68.53 299.29,68.22 299.14,68.28 298.97,67.89 298.88,67.81 298.63,67.82 298.55,67.95 298.48,67.85 298.02,67.73 297.9,67.58 297.73,67.89 297.56,67.94 297.44,68.24 296.79,68.25 296.43,68.81 296.37,68.67 296.3,68.66 296.28,68.82 296.22,68.8 296.28,68.91 296.23,68.97 296.17,68.94 295.98,69.01 295.77,69.64 295.68,69.78 295.48,69.86 295.27,70.25 295.37,70.53 295.42,70.51 295.48,70.62 295.45,70.97 295.36,71.05 295.36,71.31 295.49,71.12 295.64,71.1 296.1,70.85 296.05,71.03 295.91,71.04 295.87,71.2 295.73,71.23 295.69,71.35 295.49,71.41 295.35,71.65 295.36,71.74 295.04,71.91 294.93,72.17 294.84,72.23 294.88,72.32 294.83,72.45 294.88,72.43 294.92,72.51 295.13,72.46 295.22,72.52 295.24,72.69 295.43,72.75 295.52,73.08 295.67,73.12 295.7,73.06 295.83,73.12 296,73.03 296.25,73.13 296.37,73.01 296.41,72.68Z",298.1878,70.4297,294.8271,67.5821,302.7043,73.3797],["cn/municipality/sh","M301.15,77.97 301.06,77.98 301.07,78.16 300.86,78.22 300.91,78.36 300.99,78.36 300.99,78.64 301.12,78.6 301.12,78.71 301.22,78.7 301.27,78.86 301.65,78.65 301.97,78.69 301.96,78.31 301.72,77.93 301.34,77.62 301.15,77.72 301.11,77.84 301.15,77.97ZM301.98,77.47 301.58,77.33 301.31,77.09 301.12,77.26 301.37,77.56 301.43,77.51 301.85,77.74 301.99,77.68 301.98,77.47ZM301.78,77.92 301.77,77.8 301.51,77.65 301.78,77.92ZM301.8,77.85 301.84,77.94 302.11,77.99 302.12,77.91 301.8,77.85ZM301.94,78.06 302,78.14 302.01,78.05 301.94,78.06Z",301.4387,78.273,300.8579,77.09,302.1167,78.8574],["cn/municipality/bj","M297.22,64.52 297.26,64.42 297.22,64.31 297.31,64.22 297.42,64.23 297.5,64.08 296.97,64.03 296.71,63.72 296.65,63.5 296.6,63.63 296.46,63.62 296.47,63.75 296.36,63.68 296.33,63.73 296.47,63.93 296.31,63.96 296.25,63.9 296.12,64.14 295.98,64.21 295.91,64.16 295.76,64.27 295.77,64.41 295.97,64.68 295.85,64.85 295.77,64.81 295.45,65.03 295.43,65.14 295.57,65.35 295.43,65.41 295.49,65.46 295.52,65.67 295.67,65.64 295.75,65.79 295.83,65.8 295.91,65.66 295.96,65.72 295.98,65.67 296.2,65.68 296.26,65.81 296.43,65.89 296.4,65.77 296.44,65.8 296.57,65.63 296.79,65.67 296.95,65.39 296.92,65.3 296.79,65.24 296.78,65.02 297.2,64.97 297.41,64.79 297.22,64.52Z",296.4199,64.7895,295.4252,63.5037,297.5029,65.8945],["cn/municipality/cq","M288.31,81.34 288.39,81.65 288.33,81.81 288.47,81.89 288.63,81.87 288.58,82.31 288.68,82.31 288.64,82.14 288.71,82.08 288.78,82.18 288.73,82.4 288.76,82.53 288.82,82.45 288.99,82.58 289.03,82.49 289.09,82.54 289.15,82.2 289.32,81.96 289.3,81.89 289.18,81.9 289.29,81.75 289.23,81.54 289.32,81.28 289.12,81.06 289.08,80.76 288.92,80.86 288.94,80.73 288.87,80.64 288.91,80.46 288.83,80.35 288.79,80.4 288.79,80.32 288.75,80.38 288.68,80.31 288.66,80.08 288.58,80.09 288.51,80.29 288.4,80.1 288.37,80.13 288.43,80.04 288.52,80.06 288.58,79.48 288.4,79.3 288.41,79.16 288.51,79.12 288.57,79.16 288.67,78.99 288.72,79.11 288.81,79.13 289.05,78.89 289.12,78.92 289.14,79.08 289.33,78.95 289.35,79.14 289.46,78.95 289.53,78.88 289.57,78.9 289.66,78.73 289.89,78.53 290.01,78.55 290.08,78.68 290.17,78.41 290.12,78.25 290.2,78.15 290.14,77.8 289.94,77.68 289.98,77.62 289.72,77.56 289.76,77.49 289.73,77.34 289.28,77.32 289.27,77.2 289.04,76.96 288.9,76.92 288.51,76.6 288.37,76.65 288.45,76.79 288.34,76.8 288.37,76.92 288.26,76.95 288.34,77.1 288.54,77.26 288.55,77.39 288.42,77.46 288.32,77.64 288.19,77.65 288.18,77.9 288.02,78.02 288.09,78.08 288.01,78.22 288.05,78.32 287.94,78.4 287.99,78.52 287.95,78.57 287.85,78.69 287.72,78.55 287.63,78.65 287.48,78.62 287.43,78.75 287.52,78.91 287.08,79.78 287.02,79.8 286.99,79.73 286.91,79.82 286.73,79.82 286.63,79.47 286.56,79.39 286.44,79.4 286.43,79.48 286.3,79.51 286.24,79.6 286.16,79.4 285.91,79.26 285.85,79.28 285.82,79.21 285.71,79.38 285.74,79.47 285.62,79.45 285.66,79.55 285.54,79.62 285.75,79.83 285.73,80.07 285.62,80.09 285.54,80.31 285.49,80.27 285.48,80.34 285.39,80.34 285.29,80.52 285.32,80.67 285.44,80.75 285.46,80.91 285.67,80.96 285.72,80.91 285.8,81.43 285.91,81.49 285.98,81.37 286.05,81.48 286.21,81.48 286.36,82.04 286.4,81.97 286.5,82.03 286.47,81.93 286.52,81.96 286.47,81.58 286.65,81.86 286.57,82.1 286.63,82.07 286.71,82.15 286.76,81.91 286.81,81.95 286.87,81.89 286.82,81.7 286.92,81.62 286.99,81.67 287.02,81.51 287.19,81.5 287.25,81.69 287.38,81.56 287.44,81.42 287.37,81.35 287.37,81.2 287.44,81.04 287.47,81.09 287.57,81.01 287.59,81.12 287.7,81.13 287.75,81.04 287.84,81.39 288.07,81.21 288.24,81.3 288.29,81.21 288.31,81.34Z",287.8839,79.7596,285.2898,76.6039,290.1989,82.5783],["cn/sichuan","M281.84,85.65 281.84,85.71 281.92,85.61 282.11,85.67 282.26,85.45 282.55,85.24 282.63,85.28 282.6,85.41 282.67,85.47 282.88,85.23 282.98,85.27 282.99,85.06 283.06,84.99 282.9,84.43 282.88,83.86 282.94,83.7 282.99,83.75 283.14,83.67 283.22,83.46 283.29,83.46 283.28,83.38 283.49,83.12 283.56,82.85 283.52,82.87 283.43,82.76 283.45,82.63 283.63,82.43 283.72,82.52 283.87,82.37 283.78,82.04 283.85,81.83 283.94,81.93 284.1,81.92 284.24,81.84 284.31,81.91 284.37,81.86 284.43,81.89 284.25,82.04 284.29,82.35 284.38,82.33 284.46,82.46 284.4,82.52 284.45,82.64 284.3,82.75 284.58,83.05 284.87,82.96 285.06,82.67 285.18,82.72 285.18,82.82 285.27,82.82 285.24,83.08 285.31,83.08 285.31,83.25 285.48,83.15 285.64,83.32 286.06,83.15 286.22,83.17 286.34,83.08 286.33,82.88 286.25,82.8 286.21,82.62 286.12,82.57 286.04,82.65 285.9,82.64 285.82,82.36 285.79,82.32 285.73,82.41 285.64,82.34 285.63,82.07 285.75,81.91 285.91,81.91 285.97,81.69 286.38,82.11 286.21,81.48 286.05,81.48 286,81.38 285.91,81.49 285.8,81.43 285.72,80.91 285.67,80.96 285.48,80.93 285.42,80.87 285.43,80.72 285.32,80.67 285.32,80.44 285.39,80.34 285.48,80.34 285.48,80.28 285.54,80.31 285.61,80.1 285.74,80.06 285.75,79.81 285.6,79.7 285.6,79.63 285.54,79.63 285.56,79.57 285.64,79.58 285.63,79.45 285.72,79.48 285.71,79.38 285.82,79.21 285.85,79.28 286.03,79.31 286.17,79.41 286.25,79.57 286.45,79.42 286.61,79.43 286.73,79.82 286.91,79.82 286.98,79.73 287.06,79.8 287.52,78.91 287.42,78.76 287.48,78.62 287.63,78.65 287.72,78.55 287.85,78.69 287.96,78.57 287.94,78.4 288.05,78.32 288.01,78.22 288.09,78.08 288.02,78.02 288.19,77.88 288.19,77.65 288.34,77.62 288.4,77.49 288.55,77.39 288.54,77.26 288.34,77.1 288.26,76.95 288.37,76.92 288.34,76.81 288.45,76.79 288.37,76.65 288.48,76.63 288.51,76.54 288.47,76.5 288.31,76.56 288.25,76.5 288.18,76.57 288.02,76.59 287.98,76.69 287.84,76.57 287.68,76.31 287.46,76.28 287.44,76.12 287.38,76.1 287.23,76.29 287.08,76.1 287.07,75.85 286.78,75.86 286.73,75.81 286.42,75.99 286.35,75.91 286.12,75.84 286.06,75.77 286.09,75.68 286.02,75.63 285.83,75.68 285.82,75.76 285.6,75.87 285.46,75.52 285.38,75.6 285.45,75.82 285.3,75.93 285.22,75.92 285.14,76.01 285.03,75.94 284.88,76.01 284.82,75.92 284.74,75.96 284.64,75.91 284.29,75.67 284.29,75.51 284.43,75.41 284.34,75.37 284.38,75.26 284.3,74.97 284.42,74.94 284.3,74.93 284.22,74.82 284.17,74.52 284.05,74.41 283.78,74.45 283.63,74.36 283.52,74.42 283.51,74.22 283.35,74.32 283.25,74.22 283.16,74.23 283.12,73.89 283.18,73.82 283.1,73.67 282.97,73.64 282.91,73.48 282.6,73.73 282.65,73.83 282.44,73.81 282.39,73.99 282.14,74 282.25,74.15 282.24,74.26 282.32,74.31 282.28,74.35 282.34,74.36 282.34,74.53 282.48,74.62 282.46,74.76 282.37,74.84 282.26,74.81 282.19,74.93 282.2,75.09 282.11,75 282.09,75.12 281.94,75.15 281.87,75.27 281.83,75.25 281.84,75.14 281.77,75.03 281.88,74.96 281.95,74.77 281.84,74.53 281.77,74.62 281.78,74.75 281.66,74.86 281.65,74.94 281.74,75.02 281.63,75.27 281.49,75.09 281.4,75.09 281.38,75.19 281.3,75.03 281.18,75.02 281.13,75.09 281.18,75.45 281.13,75.44 281.12,75.56 281.24,75.68 281.16,75.92 281.11,75.96 281.08,75.89 280.93,76.01 280.69,75.9 280.72,75.99 280.67,75.98 280.65,76.12 280.54,76.06 280.42,75.82 280.38,75.87 280.4,75.78 280.33,75.84 280.26,75.8 280.21,76.01 280.09,75.91 280.12,75.66 279.96,75.5 279.9,75.35 279.85,75.51 279.78,75.49 279.72,75.82 279.38,75.57 279.27,75.6 279.18,75.36 278.86,75.2 278.76,75.01 278.78,74.87 278.65,74.61 278.66,74.47 278.41,74.14 278.4,73.81 278.21,73.83 278.03,73.76 277.94,73.65 277.81,73.64 277.67,73.75 277.7,73.89 277.63,74.06 277.4,74.11 277.37,74.18 277.42,74.53 277.53,74.57 277.55,74.73 277.75,74.83 277.62,74.93 277.49,75.17 277.52,75.44 277.38,75.49 277.35,75.56 277.48,75.94 278.22,76.4 278.22,76.56 278.43,76.89 278.42,77.15 278.89,77.83 278.78,78.01 278.63,77.89 278.6,78.11 278.81,78.39 278.78,78.54 278.96,78.78 278.91,78.85 279.07,79.96 278.99,80.36 279.12,80.98 279.1,81.61 279.18,81.95 279.18,82.22 279.4,82.59 279.4,82.01 279.54,81.89 279.63,81.61 279.72,81.57 279.73,81.75 279.96,81.99 280.07,82.19 280.05,82.26 280.17,82.34 280.17,82.49 280.02,82.6 280.2,82.91 280.17,82.95 280.31,83.03 280.3,83.21 280.37,83.18 280.44,83.01 280.55,83.1 280.68,82.93 281.06,84 281.17,84.01 281.14,84.26 281.26,84.36 281.27,84.44 281.37,84.47 281.39,84.71 281.46,84.7 281.47,84.61 281.51,84.64 281.41,84.95 281.64,85.19 281.66,85.31 281.59,85.39 281.74,85.45 281.84,85.65Z",282.6935,78.8616,277.3501,73.4816,288.5465,85.7068],["cn/zhejiang","M298.34,80.63 298.31,80.6 298.32,80.71 298.19,80.75 298.18,80.9 298.07,80.91 298.04,81.19 298.1,81.35 298.13,81.31 298.22,81.42 298.2,81.48 298.27,81.46 298.3,81.58 298.38,81.65 298.42,82.08 298.48,82.12 298.44,82.43 298.49,82.46 298.55,82.39 298.62,82.44 298.71,82.35 298.81,82.48 298.76,82.57 298.8,82.64 298.72,82.75 298.9,83.23 298.91,83.45 298.86,83.53 298.9,83.61 298.96,83.63 298.99,83.55 299.12,83.58 299.15,83.67 299.27,83.67 299.38,83.5 299.47,83.52 299.5,83.33 299.61,83.3 299.77,83.84 299.94,83.83 299.99,83.73 300.05,83.79 300.14,83.67 300.25,83.65 300.27,83.72 300.35,83.73 300.43,84.04 300.52,84.09 300.7,83.61 300.63,83.44 300.78,83.15 300.84,83.17 300.94,82.97 301.15,83.09 301.13,83.13 301.2,83.06 301.16,82.95 301.08,82.97 300.99,82.89 301.07,82.65 301.11,82.61 301.15,82.78 301.26,82.77 301.49,82.37 301.58,82.46 301.65,82.41 301.69,82.2 301.54,81.85 301.68,81.78 301.66,81.53 301.78,81.52 301.61,81.09 301.72,81.15 301.77,81.09 301.78,81.18 301.9,81.18 301.97,81.26 301.99,81.12 301.94,81.07 302,80.93 301.94,80.92 301.93,80.82 302,80.46 301.92,80.37 301.83,80.37 302.14,80 302.01,80.02 301.97,79.92 301.92,79.98 301.72,79.87 301.37,79.31 301.23,79.26 301.12,79.13 301.06,79.03 301.23,78.91 301.27,78.79 301.22,78.7 301.12,78.71 301.11,78.6 300.99,78.64 300.99,78.36 300.7,78.42 300.7,78.58 300.59,78.6 300.5,78.74 300.42,78.49 300.36,78.56 300.37,78.46 300.14,78.47 300,78.34 299.92,78.13 299.68,78.13 299.62,78.19 299.58,78.63 299.48,78.72 299.45,78.89 299.39,78.85 299.24,78.96 299.24,79.08 299.33,79.07 299.4,79.32 299.25,79.36 299.23,79.43 298.96,79.33 298.88,79.39 298.93,79.56 298.85,79.63 298.9,79.64 298.89,79.95 298.76,80.09 298.74,80.25 298.65,80.39 298.57,80.39 298.5,80.57 298.34,80.63ZM302.26,79.76 302.29,79.71 301.94,79.61 302.03,79.87 302.32,79.95 302.34,79.83 302.26,79.76ZM302.16,79.37 302.05,79.42 302.23,79.52 302.25,79.41 302.16,79.37ZM302.33,79.95 302.42,80.11 302.42,79.94 302.33,79.95ZM302.43,79.25 302.37,79.15 302.28,79.16 302.29,79.24 302.43,79.25ZM302.26,80.09 302.22,80.1 302.31,80.2 302.32,80.12 302.26,80.09ZM301.94,78.71 302,78.88 302.13,78.98 301.94,78.71ZM302.18,80.38 302.2,80.29 302.08,80.18 302.05,80.28 302.18,80.38ZM301.89,79.72 301.84,79.79 301.87,79.91 301.93,79.87 301.89,79.72Z",300.1099,81.0697,298.038,78.1283,302.4304,84.0855]]},"cn/shaanxi":{"vb":[281.0271,65.3898,14.6868,12.239],"bg":"M289.44,75.2 289.34,75.22 289.22,75.14 289.12,75.19 289.06,75.11 288.93,75.24 288.81,75.06 288.74,75 288.69,75.02 288.66,74.94 288.58,74.98 288.63,74.63 288.75,74.63 288.83,74.51 288.8,74.45 288.88,74.39 288.92,74.41 288.95,74.35 288.84,74.22 288.78,74.24 288.76,74.18 288.65,74.18 288.58,74.29 288.48,74.23 288.4,74.29 288.35,74.25 288.23,74.35 288.05,74.37 288.06,74.65 288.16,74.78 288.09,74.83 288.02,75.04 288.07,75.12 288.11,75.11 288.09,75.28 288.14,75.41 288.08,75.6 288.13,75.75 288.24,75.84 288.27,75.99 288.19,76 288.28,76.13 288.18,76.27 288.12,76.26 288.16,76.55 288.18,76.57 288.25,76.49 288.31,76.56 288.47,76.5 288.55,76.64 289.17,77.09 289.2,77.17 289.27,77.2 289.28,77.32 289.39,77.34 289.59,77.31 289.59,77.21 289.64,77.18 289.58,77.05 289.63,76.96 289.59,76.86 289.6,76.61 289.5,76.46 289.53,76.26 289.64,76.1 289.62,76.02 289.91,76.02 290.03,76.09 290.09,75.99 290.17,76.02 290.21,75.97 290.11,75.68 289.99,75.59 289.86,75.56 289.81,75.6 289.76,75.56 289.79,75.32 289.69,75.25 289.58,75.26 289.44,75.2Z","polys":[["cn/shaanxi/xian","M289.755,73.63 289.74,73.622 289.731,73.594 289.691,73.584 289.669,73.591 289.659,73.58 289.628,73.589 289.576,73.555 289.524,73.565 289.478,73.508 289.456,73.503 289.451,73.46 289.462,73.361 289.446,73.356 289.443,73.331 289.424,73.317 289.413,73.262 289.391,73.251 289.4,73.205 289.391,73.161 289.45,73.125 289.423,72.939 289.431,72.926 289.421,72.898 289.43,72.888 289.411,72.845 289.365,72.85 289.341,72.91 289.287,72.927 289.28,72.912 289.254,72.91 289.244,72.927 289.203,72.912 289.173,72.92 289.156,72.99 289.139,72.998 289.139,73.073 289.109,73.089 289.093,73.073 289.061,73.066 289.012,73.077 288.955,73.107 288.974,73.143 288.976,73.284 288.956,73.286 288.961,73.315 288.93,73.346 288.913,73.343 288.893,73.366 288.86,73.369 288.828,73.402 288.803,73.412 288.797,73.505 288.75,73.506 288.745,73.534 288.701,73.539 288.692,73.59 288.67,73.583 288.65,73.551 288.564,73.604 288.53,73.6 288.468,73.639 288.457,73.634 288.426,73.647 288.375,73.637 288.329,73.654 288.293,73.633 288.265,73.649 288.238,73.648 288.202,73.616 288.157,73.611 288.144,73.62 288.087,73.602 288.028,73.606 288.03,73.635 288.003,73.713 288.001,73.79 287.973,73.852 287.943,73.881 287.95,73.965 287.916,73.964 287.908,73.945 287.878,73.953 287.847,73.98 287.81,73.951 287.784,73.972 287.767,74.011 287.714,74.051 287.709,74.17 287.697,74.213 287.679,74.227 287.686,74.244 287.666,74.299 287.688,74.321 287.696,74.352 287.764,74.358 287.854,74.396 287.903,74.315 287.932,74.341 287.952,74.32 287.966,74.336 288.008,74.344 288.054,74.373 288.074,74.353 288.098,74.353 288.114,74.369 288.132,74.355 288.149,74.369 288.18,74.37 288.192,74.35 288.233,74.348 288.259,74.306 288.288,74.288 288.307,74.294 288.346,74.249 288.369,74.249 288.405,74.294 288.484,74.233 288.545,74.257 288.56,74.291 288.584,74.292 288.618,74.201 288.65,74.178 288.698,74.198 288.741,74.178 288.756,74.182 288.756,74.221 288.778,74.242 288.806,74.214 288.84,74.216 288.854,74.2 288.875,74.203 288.913,74.167 288.922,74.137 288.944,74.141 289.008,74.116 289.052,74.057 289.071,74.082 289.108,74.08 289.121,74.126 289.185,74.13 289.207,74.14 289.252,74.12 289.289,74.136 289.3,74.156 289.317,74.159 289.356,74.139 289.399,74.172 289.509,74.168 289.537,74.148 289.54,74.128 289.576,74.095 289.593,74.096 289.604,74.031 289.533,73.97 289.567,73.848 289.634,73.832 289.659,73.788 289.67,73.796 289.695,73.782 289.74,73.799 289.742,73.763 289.781,73.707 289.79,73.729 289.822,73.713 289.801,73.706 289.778,73.672 289.745,73.666 289.755,73.63Z",288.7974,73.7859,287.6658,72.8447,289.8222,74.3961],["cn/shaanxi/tongchuan","M288.869,71.955 288.873,71.983 288.825,71.997 288.808,72.02 288.798,72.012 288.751,72.031 288.74,72.068 288.697,72.135 288.671,72.154 288.677,72.174 288.657,72.177 288.655,72.201 288.633,72.222 288.656,72.233 288.663,72.275 288.616,72.291 288.591,72.314 288.627,72.317 288.584,72.4 288.599,72.432 288.62,72.447 288.689,72.641 288.727,72.662 288.766,72.654 288.814,72.715 288.823,72.753 288.856,72.728 288.902,72.746 288.899,72.726 288.918,72.709 288.974,72.728 288.967,72.642 289.034,72.611 289.062,72.629 289.062,72.6 289.095,72.584 289.085,72.53 289.105,72.507 289.128,72.502 289.144,72.477 289.164,72.489 289.177,72.462 289.213,72.459 289.207,72.437 289.224,72.394 289.262,72.39 289.283,72.339 289.274,72.318 289.291,72.318 289.297,72.337 289.36,72.315 289.408,72.329 289.415,72.358 289.427,72.362 289.444,72.333 289.445,72.245 289.434,72.217 289.382,72.232 289.362,72.222 289.344,72.184 289.319,72.169 289.304,72.1 289.284,72.094 289.319,72.059 289.369,72.042 289.398,71.978 289.412,71.988 289.444,71.957 289.476,71.962 289.496,71.936 289.494,71.879 289.467,71.841 289.474,71.795 289.459,71.793 289.478,71.764 289.467,71.712 289.448,71.708 289.431,71.724 289.406,71.708 289.406,71.695 289.244,71.69 289.204,71.607 289.116,71.628 289.092,71.661 289.052,71.653 288.993,71.765 288.979,71.802 288.987,71.819 288.923,71.928 288.869,71.955Z",289.0384,72.1749,288.5835,71.6068,289.4956,72.7533],["cn/shaanxi/baoji","M288.028,73.606 287.99,73.615 287.995,73.551 287.974,73.546 287.968,73.52 287.951,73.518 287.954,73.468 287.988,73.48 287.996,73.451 288.009,73.475 288.036,73.476 288.053,73.462 288.029,73.395 288.028,73.374 288.042,73.367 288.012,73.266 288.018,73.235 287.998,73.223 288.002,73.127 287.98,73.092 287.996,73.038 288.032,73.017 288.015,72.87 287.992,72.786 287.963,72.763 287.95,72.729 287.952,72.667 287.908,72.697 287.858,72.695 287.82,72.504 287.8,72.514 287.805,72.529 287.779,72.517 287.742,72.534 287.674,72.537 287.654,72.563 287.638,72.563 287.64,72.585 287.626,72.585 287.633,72.533 287.62,72.517 287.606,72.526 287.572,72.507 287.538,72.565 287.537,72.59 287.524,72.598 287.393,72.565 287.372,72.586 287.35,72.562 287.322,72.556 287.287,72.566 287.283,72.595 287.262,72.602 287.253,72.641 287.231,72.625 287.223,72.645 287.201,72.64 287.19,72.623 287.18,72.571 287.162,72.547 287.136,72.545 287.103,72.524 287.09,72.499 287.096,72.45 287.083,72.429 287.048,72.423 287.051,72.405 287.031,72.422 287.012,72.421 286.991,72.363 286.95,72.366 286.944,72.346 286.913,72.347 286.902,72.325 286.857,72.33 286.838,72.347 286.714,72.309 286.706,72.344 286.666,72.351 286.662,72.362 286.615,72.36 286.576,72.333 286.544,72.339 286.546,72.36 286.521,72.424 286.504,72.415 286.489,72.433 286.502,72.471 286.483,72.494 286.518,72.624 286.528,72.647 286.556,72.67 286.554,72.74 286.578,72.777 286.575,72.805 286.549,72.817 286.54,72.841 286.506,72.839 286.487,72.886 286.46,72.9 286.441,72.936 286.471,72.977 286.467,72.996 286.449,73.003 286.422,72.975 286.419,72.992 286.314,73.088 286.341,73.104 286.334,73.178 286.366,73.186 286.379,73.174 286.401,73.188 286.408,73.17 286.454,73.158 286.488,73.17 286.536,73.215 286.544,73.236 286.552,73.22 286.568,73.241 286.599,73.255 286.592,73.269 286.614,73.284 286.637,73.364 286.717,73.398 286.711,73.434 286.69,73.45 286.705,73.501 286.684,73.559 286.664,73.584 286.634,73.559 286.589,73.568 286.577,73.528 286.526,73.512 286.497,73.566 286.496,73.591 286.513,73.59 286.532,73.568 286.551,73.585 286.585,73.723 286.561,73.776 286.502,73.789 286.505,73.86 286.472,73.908 286.476,73.982 286.411,74.078 286.428,74.141 286.475,74.127 286.493,74.171 286.491,74.188 286.469,74.21 286.462,74.255 286.48,74.268 286.488,74.301 286.483,74.376 286.535,74.395 286.576,74.488 286.581,74.549 286.597,74.566 286.618,74.547 286.647,74.484 286.642,74.448 286.687,74.438 286.706,74.421 286.675,74.385 286.714,74.385 286.789,74.421 286.797,74.413 286.806,74.225 286.818,74.188 286.839,74.199 286.854,74.167 286.856,74.129 286.889,74.149 286.89,74.168 286.91,74.169 286.978,74.238 287.028,74.247 287.043,74.232 287.045,74.13 287.063,74.135 287.066,74.182 287.08,74.207 287.137,74.219 287.128,74.273 287.145,74.248 287.163,74.257 287.187,74.311 287.213,74.314 287.277,74.238 287.299,74.25 287.323,74.212 287.342,74.219 287.322,74.277 287.306,74.288 287.304,74.338 287.314,74.345 287.306,74.372 287.336,74.403 287.377,74.413 287.4,74.459 287.424,74.462 287.468,74.446 287.493,74.417 287.517,74.419 287.563,74.383 287.587,74.391 287.629,74.366 287.651,74.386 287.674,74.388 287.696,74.352 287.688,74.321 287.666,74.299 287.686,74.244 287.679,74.227 287.697,74.213 287.709,74.17 287.714,74.051 287.767,74.011 287.784,73.972 287.81,73.951 287.847,73.98 287.878,73.953 287.908,73.945 287.916,73.964 287.95,73.965 287.943,73.881 287.973,73.852 288.001,73.79 288.003,73.713 288.03,73.635 288.028,73.606Z",287.2052,73.3816,286.314,72.3086,288.0531,74.5657],["cn/shaanxi/xianyang","M287.82,72.504 287.858,72.695 287.908,72.697 287.952,72.667 287.95,72.729 287.963,72.763 287.992,72.786 288.015,72.87 288.032,73.017 287.996,73.038 287.98,73.092 288.002,73.127 287.998,73.223 288.018,73.235 288.012,73.266 288.042,73.367 288.028,73.374 288.029,73.395 288.053,73.462 288.036,73.476 288.009,73.475 287.996,73.451 287.988,73.48 287.954,73.468 287.951,73.518 287.968,73.52 287.974,73.546 287.995,73.551 287.99,73.615 288.087,73.602 288.144,73.62 288.157,73.611 288.202,73.616 288.238,73.648 288.265,73.649 288.293,73.633 288.329,73.654 288.375,73.637 288.426,73.647 288.457,73.634 288.468,73.639 288.53,73.6 288.564,73.604 288.65,73.551 288.67,73.583 288.692,73.59 288.701,73.539 288.745,73.534 288.75,73.506 288.797,73.505 288.803,73.412 288.828,73.402 288.86,73.369 288.893,73.366 288.913,73.343 288.93,73.346 288.961,73.315 288.956,73.286 288.976,73.284 288.974,73.143 288.955,73.107 289.012,73.077 289.061,73.066 289.093,73.073 289.109,73.089 289.139,73.073 289.139,72.998 289.156,72.99 289.168,72.958 289.173,72.9 289.09,72.907 289.069,72.889 289.046,72.928 289.029,72.901 289.045,72.831 288.998,72.748 288.974,72.728 288.918,72.709 288.899,72.726 288.902,72.746 288.856,72.728 288.823,72.753 288.814,72.715 288.766,72.654 288.727,72.662 288.689,72.641 288.62,72.447 288.599,72.432 288.584,72.4 288.627,72.317 288.591,72.314 288.616,72.291 288.663,72.275 288.656,72.233 288.633,72.222 288.655,72.201 288.657,72.177 288.677,72.174 288.671,72.154 288.697,72.135 288.74,72.068 288.751,72.031 288.798,72.012 288.808,72.02 288.825,71.997 288.873,71.983 288.869,71.955 288.846,71.947 288.836,71.902 288.804,71.904 288.808,71.884 288.767,71.745 288.742,71.738 288.727,71.717 288.703,71.709 288.69,71.717 288.659,71.669 288.623,71.665 288.606,71.721 288.631,71.846 288.611,71.938 288.615,71.974 288.603,72.003 288.568,72.035 288.543,72.015 288.489,72.058 288.449,72.06 288.353,72.042 288.345,72.02 288.298,72.068 288.257,72.069 288.239,72.086 288.221,72.026 288.194,72.011 288.124,72.048 288.095,72.051 288.049,72.089 287.95,72.102 287.961,72.078 287.938,72.069 287.936,72.089 287.905,72.079 287.866,72.086 287.842,72.056 287.83,72.061 287.746,72.004 287.717,72.018 287.737,72.027 287.737,72.069 287.72,72.067 287.692,72.093 287.663,72.087 287.652,72.11 287.67,72.148 287.687,72.144 287.716,72.216 287.729,72.277 287.723,72.295 287.762,72.34 287.759,72.359 287.802,72.417 287.828,72.432 287.848,72.429 287.844,72.461 287.863,72.466 287.859,72.484 287.82,72.504Z",288.3946,72.7817,287.6519,71.665,289.1732,73.6539],["cn/shaanxi/weinan","M290.431,73.338 290.409,73.32 290.361,73.179 290.373,73.139 290.404,73.119 290.367,73.106 290.379,73.056 290.296,73.04 290.237,72.952 290.23,72.919 290.243,72.87 290.247,72.777 290.231,72.641 290.262,72.547 290.275,72.543 290.321,72.457 290.321,72.408 290.333,72.398 290.374,72.266 290.365,72.257 290.364,72.172 290.378,72.153 290.375,72.092 290.45,71.98 290.478,71.853 290.513,71.75 290.532,71.708 290.568,71.667 290.609,71.53 290.578,71.427 290.567,71.253 290.549,71.202 290.51,71.214 290.487,71.24 290.411,71.267 290.37,71.345 290.329,71.352 290.282,71.412 290.222,71.398 290.163,71.415 290.133,71.466 290.173,71.492 290.194,71.494 290.23,71.526 290.235,71.553 290.257,71.581 290.251,71.597 290.283,71.626 290.274,71.668 290.222,71.656 290.23,71.71 290.213,71.721 290.184,71.771 290.139,71.79 290.117,71.836 290.102,71.839 290.087,71.863 290.052,71.848 290.014,71.86 289.997,71.822 289.984,71.858 289.902,71.856 289.882,71.842 289.876,71.821 289.853,71.84 289.84,71.826 289.822,71.829 289.814,71.809 289.753,71.822 289.721,71.857 289.698,71.86 289.616,71.81 289.547,71.808 289.521,71.836 289.513,71.894 289.476,71.962 289.444,71.957 289.412,71.988 289.398,71.978 289.369,72.042 289.319,72.059 289.284,72.094 289.304,72.1 289.319,72.169 289.344,72.184 289.362,72.222 289.382,72.232 289.434,72.217 289.445,72.245 289.444,72.333 289.427,72.362 289.415,72.358 289.408,72.329 289.36,72.315 289.297,72.337 289.291,72.318 289.274,72.318 289.283,72.339 289.262,72.39 289.224,72.394 289.207,72.437 289.213,72.459 289.177,72.462 289.164,72.489 289.144,72.477 289.128,72.502 289.105,72.507 289.085,72.53 289.095,72.584 289.062,72.6 289.062,72.629 289.034,72.611 288.967,72.642 288.974,72.728 288.998,72.748 289.045,72.831 289.029,72.901 289.046,72.928 289.069,72.889 289.09,72.907 289.173,72.9 289.173,72.92 289.203,72.912 289.244,72.927 289.254,72.91 289.28,72.912 289.287,72.927 289.341,72.91 289.365,72.85 289.411,72.845 289.43,72.888 289.421,72.898 289.431,72.926 289.423,72.939 289.45,73.125 289.391,73.161 289.4,73.205 289.391,73.251 289.413,73.262 289.424,73.317 289.443,73.331 289.446,73.356 289.462,73.361 289.451,73.46 289.456,73.503 289.478,73.508 289.524,73.565 289.576,73.555 289.628,73.589 289.659,73.58 289.669,73.591 289.691,73.584 289.731,73.594 289.74,73.622 289.755,73.63 289.744,73.588 289.757,73.57 289.776,73.571 289.802,73.612 289.792,73.555 289.826,73.517 289.853,73.55 289.874,73.543 289.884,73.578 289.92,73.603 289.956,73.583 289.949,73.619 289.964,73.633 290.024,73.588 290.007,73.495 290.031,73.497 290.041,73.464 290.007,73.399 290.037,73.385 290.058,73.357 290.06,73.333 290.103,73.309 290.162,73.305 290.194,73.33 290.252,73.342 290.284,73.365 290.431,73.338Z",289.8562,72.5373,288.9673,71.2017,290.6094,73.6335],["cn/shaanxi/yanan","M290.549,71.202 290.551,71.17 290.512,71.164 290.517,71.102 290.503,71.07 290.514,71.022 290.493,70.992 290.492,70.935 290.45,70.79 290.454,70.655 290.474,70.619 290.476,70.573 290.474,70.527 290.46,70.501 290.492,70.36 290.473,70.316 290.503,70.264 290.502,70.201 290.49,70.171 290.498,70.131 290.447,70.067 290.422,70.007 290.394,69.985 290.393,69.962 290.409,69.956 290.433,69.981 290.437,69.934 290.452,69.911 290.44,69.896 290.421,69.919 290.415,69.908 290.432,69.88 290.42,69.861 290.388,69.855 290.384,69.839 290.406,69.841 290.42,69.805 290.423,69.774 290.407,69.766 290.425,69.721 290.414,69.706 290.383,69.699 290.376,69.681 290.409,69.666 290.426,69.57 290.419,69.546 290.388,69.568 290.376,69.563 290.362,69.59 290.352,69.544 290.324,69.529 290.295,69.558 290.279,69.554 290.27,69.523 290.243,69.502 290.191,69.487 290.171,69.524 290.116,69.547 290.088,69.529 290.066,69.491 290.032,69.463 290.011,69.366 290.025,69.312 290.014,69.291 289.991,69.314 289.978,69.283 289.982,69.242 289.955,69.202 289.969,69.191 289.988,69.212 290.013,69.204 290.028,69.115 290.011,69.102 289.988,69.108 289.927,69.074 289.919,69.043 289.898,69.071 289.906,69.096 289.879,69.106 289.841,69.094 289.812,69.126 289.762,69.107 289.784,69.048 289.812,69.056 289.804,68.993 289.784,68.999 289.773,68.925 289.735,68.915 289.739,68.879 289.718,68.863 289.635,68.887 289.576,68.859 289.564,68.827 289.537,68.8 289.509,68.795 289.493,68.77 289.469,68.786 289.453,68.826 289.435,68.827 289.386,68.859 289.35,68.945 289.33,68.955 289.343,68.993 289.308,68.983 289.301,68.998 289.249,69.009 289.243,69.036 289.231,69.02 289.205,69.032 289.179,69.023 289.174,69.057 289.118,69.03 289.111,69.053 289.078,69.046 289.057,69.085 289.049,69.07 289.014,69.058 289.014,69.088 289.002,69.084 288.985,69.112 288.964,69.118 288.951,69.162 288.895,69.16 288.89,69.178 288.862,69.117 288.869,69.149 288.853,69.203 288.862,69.241 288.883,69.245 288.883,69.284 288.853,69.278 288.834,69.305 288.82,69.3 288.798,69.342 288.778,69.327 288.773,69.34 288.751,69.338 288.758,69.36 288.741,69.387 288.771,69.405 288.783,69.432 288.809,69.443 288.816,69.463 288.804,69.472 288.805,69.503 288.768,69.544 288.758,69.523 288.737,69.533 288.688,69.512 288.651,69.448 288.621,69.468 288.611,69.463 288.599,69.5 288.558,69.527 288.536,69.523 288.518,69.502 288.501,69.505 288.488,69.467 288.51,69.473 288.542,69.448 288.537,69.418 288.552,69.376 288.536,69.334 288.548,69.265 288.513,69.205 288.515,69.165 288.487,69.162 288.453,69.132 288.474,69.12 288.486,69.085 288.439,69.042 288.432,68.933 288.419,68.905 288.407,68.906 288.407,68.943 288.361,68.933 288.362,68.908 288.343,68.954 288.32,68.976 288.237,69.004 288.217,69.026 288.249,69.066 288.246,69.088 288.282,69.12 288.276,69.159 288.252,69.16 288.26,69.186 288.213,69.253 288.175,69.264 288.174,69.218 288.137,69.224 288.124,69.205 288.116,69.286 288.102,69.315 288.032,69.319 287.983,69.344 287.959,69.386 287.943,69.386 287.931,69.368 287.889,69.383 287.887,69.311 287.851,69.18 287.82,69.181 287.821,69.147 287.798,69.143 287.784,69.166 287.771,69.166 287.748,69.2 287.749,69.246 287.724,69.265 287.745,69.279 287.734,69.305 287.704,69.296 287.676,69.327 287.692,69.324 287.7,69.372 287.72,69.398 287.697,69.433 287.67,69.411 287.66,69.42 287.695,69.512 287.702,69.48 287.725,69.483 287.753,69.505 287.748,69.527 287.693,69.545 287.723,69.625 287.723,69.715 287.672,69.754 287.721,69.799 287.745,69.786 287.768,69.813 287.82,69.837 287.827,69.824 287.866,69.851 287.882,69.881 287.907,69.873 287.906,69.891 287.941,69.958 287.937,70.012 287.974,70.001 287.981,70.02 287.986,69.988 288.005,69.976 288.023,69.996 288.023,70.027 288.002,70.043 288.046,70.104 288.062,70.11 288.08,70.079 288.095,70.092 288.093,70.117 288.139,70.133 288.141,70.154 288.164,70.152 288.198,70.054 288.223,70.053 288.205,70.089 288.217,70.141 288.245,70.141 288.262,70.174 288.27,70.147 288.287,70.168 288.306,70.156 288.341,70.159 288.36,70.177 288.365,70.217 288.392,70.239 288.408,70.306 288.401,70.325 288.419,70.322 288.461,70.36 288.486,70.351 288.497,70.361 288.515,70.327 288.511,70.284 288.563,70.337 288.619,70.344 288.651,70.417 288.642,70.455 288.655,70.581 288.646,70.61 288.712,70.781 288.698,70.812 288.707,70.824 288.683,70.905 288.689,70.955 288.662,70.995 288.657,71.055 288.634,71.068 288.589,71.059 288.569,71.075 288.563,71.102 288.519,71.126 288.5,71.175 288.528,71.246 288.523,71.342 288.534,71.361 288.517,71.406 288.53,71.458 288.523,71.487 288.54,71.569 288.564,71.58 288.568,71.599 288.618,71.641 288.623,71.665 288.659,71.669 288.69,71.717 288.703,71.709 288.727,71.717 288.742,71.738 288.767,71.745 288.808,71.884 288.804,71.904 288.836,71.902 288.846,71.947 288.869,71.955 288.923,71.928 288.987,71.819 288.979,71.802 288.993,71.765 289.052,71.653 289.092,71.661 289.116,71.628 289.18,71.606 289.204,71.607 289.244,71.69 289.406,71.695 289.406,71.708 289.431,71.724 289.448,71.708 289.467,71.712 289.478,71.764 289.459,71.793 289.474,71.795 289.467,71.841 289.494,71.879 289.496,71.936 289.521,71.836 289.547,71.808 289.616,71.81 289.698,71.86 289.721,71.857 289.753,71.822 289.814,71.809 289.822,71.829 289.84,71.826 289.853,71.84 289.876,71.821 289.882,71.842 289.902,71.856 289.984,71.858 289.997,71.822 290.014,71.86 290.052,71.848 290.087,71.863 290.102,71.839 290.117,71.836 290.139,71.79 290.184,71.771 290.213,71.721 290.23,71.71 290.222,71.656 290.274,71.668 290.283,71.626 290.251,71.597 290.257,71.581 290.235,71.553 290.23,71.526 290.194,71.494 290.173,71.492 290.133,71.466 290.163,71.415 290.222,71.398 290.282,71.412 290.329,71.352 290.37,71.345 290.411,71.267 290.487,71.24 290.51,71.214 290.549,71.202Z",289.3194,70.3317,287.6599,68.7699,290.5512,71.9551],["cn/shaanxi/hanzhong","M288.054,74.373 288.008,74.344 287.966,74.336 287.952,74.32 287.932,74.341 287.903,74.315 287.854,74.396 287.764,74.358 287.696,74.352 287.674,74.388 287.651,74.386 287.629,74.366 287.587,74.391 287.563,74.383 287.517,74.419 287.493,74.417 287.468,74.446 287.424,74.462 287.4,74.459 287.377,74.413 287.336,74.403 287.306,74.372 287.314,74.345 287.304,74.338 287.306,74.288 287.322,74.277 287.342,74.219 287.323,74.212 287.299,74.25 287.277,74.238 287.213,74.314 287.187,74.311 287.163,74.257 287.145,74.248 287.128,74.273 287.137,74.219 287.08,74.207 287.066,74.182 287.063,74.135 287.045,74.13 287.043,74.232 287.028,74.247 286.978,74.238 286.91,74.169 286.89,74.168 286.889,74.149 286.856,74.129 286.854,74.167 286.839,74.199 286.818,74.188 286.806,74.225 286.797,74.413 286.789,74.421 286.714,74.385 286.675,74.385 286.706,74.421 286.687,74.438 286.642,74.448 286.647,74.484 286.618,74.547 286.597,74.566 286.581,74.549 286.581,74.571 286.56,74.578 286.563,74.619 286.541,74.664 286.494,74.638 286.477,74.654 286.456,74.627 286.447,74.516 286.431,74.507 286.385,74.517 286.351,74.554 286.335,74.554 286.303,74.529 286.277,74.54 286.237,74.588 286.187,74.614 286.144,74.587 286.148,74.562 286.133,74.577 286.108,74.58 286.111,74.547 286.131,74.539 286.087,74.51 286.064,74.529 286.046,74.521 286.028,74.542 286.019,74.521 285.999,74.529 285.98,74.517 285.962,74.526 285.954,74.554 285.919,74.602 285.903,74.6 285.868,74.669 285.842,74.698 285.831,74.748 285.838,74.815 285.83,74.856 285.803,74.862 285.733,74.844 285.709,74.86 285.755,74.936 285.748,74.981 285.767,75.005 285.791,75.011 285.793,75.034 285.829,75.047 285.863,75.076 285.921,75.073 285.967,75.126 285.968,75.195 285.947,75.196 285.946,75.144 285.928,75.129 285.917,75.16 285.925,75.175 285.896,75.212 285.923,75.204 285.92,75.227 285.937,75.255 285.919,75.267 285.933,75.309 285.915,75.325 285.913,75.344 285.928,75.361 285.917,75.432 285.862,75.513 285.827,75.495 285.735,75.563 285.657,75.577 285.645,75.596 285.591,75.605 285.566,75.56 285.514,75.542 285.494,75.562 285.496,75.61 285.525,75.648 285.536,75.733 285.556,75.73 285.555,75.757 285.568,75.779 285.558,75.788 285.564,75.829 285.585,75.823 285.596,75.867 285.625,75.863 285.678,75.827 285.719,75.778 285.736,75.786 285.751,75.766 285.769,75.766 285.78,75.792 285.811,75.759 285.823,75.762 285.817,75.733 285.831,75.68 285.851,75.692 285.858,75.678 285.887,75.666 285.941,75.674 285.969,75.646 285.995,75.677 286.012,75.674 286.022,75.633 286.047,75.641 286.07,75.683 286.094,75.683 286.095,75.724 286.064,75.745 286.072,75.78 286.12,75.837 286.145,75.836 286.154,75.858 286.169,75.851 286.174,75.87 286.256,75.876 286.279,75.91 286.301,75.896 286.351,75.908 286.383,75.945 286.389,75.975 286.421,75.99 286.451,75.955 286.452,75.925 286.498,75.941 286.519,75.913 286.567,75.902 286.589,75.883 286.629,75.894 286.663,75.88 286.732,75.809 286.779,75.811 286.784,75.87 286.793,75.848 286.823,75.858 286.846,75.835 286.873,75.828 286.903,75.835 286.917,75.861 286.965,75.841 286.988,75.849 287.013,75.834 287.03,75.848 287.067,75.853 287.06,75.887 287.068,75.911 287.088,75.914 287.099,75.941 287.108,76.013 287.08,76.099 287.127,76.188 287.19,76.209 287.21,76.263 287.231,76.286 287.264,76.305 287.314,76.176 287.357,76.152 287.378,76.104 287.436,76.118 287.429,76.16 287.439,76.212 287.458,76.223 287.462,76.249 287.45,76.264 287.457,76.284 287.49,76.272 287.503,76.316 287.525,76.336 287.598,76.293 287.636,76.301 287.65,76.291 287.679,76.312 287.717,76.415 287.755,76.401 287.836,76.572 287.868,76.602 287.891,76.584 287.925,76.61 287.979,76.685 287.996,76.684 288.024,76.639 288.019,76.588 288.088,76.556 288.123,76.578 288.142,76.578 288.181,76.518 288.109,76.351 288.117,76.329 288.136,76.335 288.116,76.261 288.121,76.251 288.156,76.251 288.176,76.268 288.279,76.166 288.278,76.133 288.252,76.095 288.249,76.057 288.212,76.013 288.188,76.002 288.197,75.983 288.259,76.006 288.266,75.991 288.255,75.887 288.229,75.875 288.241,75.842 288.189,75.768 288.151,75.766 288.15,75.745 288.129,75.752 288.121,75.718 288.13,75.707 288.113,75.689 288.103,75.644 288.078,75.604 288.078,75.567 288.125,75.505 288.127,75.44 288.138,75.409 288.09,75.284 288.104,75.224 288.098,75.141 288.107,75.111 288.071,75.121 288.078,75.108 288.047,75.087 288.049,75.071 288.022,75.041 288.033,75.037 288.053,74.983 288.043,74.943 288.056,74.906 288.096,74.87 288.104,74.844 288.093,74.83 288.118,74.806 288.144,74.823 288.159,74.783 288.152,74.736 288.06,74.653 288.06,74.567 288.07,74.532 288.058,74.507 288.065,74.459 288.052,74.417 288.054,74.373Z",287.1067,75.2881,285.4935,74.1294,288.2791,76.6855],["cn/shaanxi/yulin","M290.419,69.546 290.377,69.492 290.383,69.475 290.413,69.479 290.441,69.498 290.45,69.483 290.424,69.472 290.426,69.447 290.46,69.441 290.496,69.379 290.536,69.337 290.54,69.293 290.65,69.131 290.662,69.09 290.69,69.083 290.679,69.037 290.694,69.025 290.695,68.99 290.634,68.966 290.632,68.917 290.648,68.859 290.745,68.84 290.758,68.81 290.771,68.711 290.795,68.67 290.772,68.631 290.764,68.561 290.793,68.545 290.796,68.526 290.775,68.5 290.707,68.464 290.704,68.444 290.751,68.418 290.756,68.39 290.736,68.368 290.68,68.339 290.588,68.137 290.522,68.095 290.517,68.071 290.528,68.042 290.508,68.009 290.501,67.97 290.509,67.937 290.502,67.883 290.521,67.844 290.508,67.755 290.524,67.717 290.558,67.717 290.567,67.706 290.577,67.589 290.601,67.572 290.639,67.578 290.669,67.564 290.702,67.506 290.75,67.482 290.778,67.376 290.797,67.358 290.841,67.377 290.874,67.357 290.87,67.276 290.908,67.258 290.92,67.167 290.897,67.158 290.881,67.101 290.916,67.031 290.915,66.987 290.965,66.911 290.956,66.879 290.979,66.863 291.01,66.784 290.996,66.744 291.012,66.729 291.01,66.649 290.98,66.59 290.998,66.551 291.038,66.52 291.089,66.509 291.138,66.454 291.147,66.401 291.163,66.389 291.174,66.349 291.163,66.324 291.219,66.186 291.214,66.169 291.227,66.129 291.247,66.102 291.214,66.104 291.188,66.084 291.179,66.066 291.194,66.046 291.188,66.03 291.162,66.053 291.155,66.005 291.126,66.007 291.108,66.022 291.087,65.987 291.098,65.951 291.087,65.939 291.064,65.956 291.058,65.887 291.109,65.848 291.1,65.835 291.107,65.811 291.149,65.762 291.155,65.708 291.137,65.681 291.101,65.722 291.044,65.729 291.041,65.71 290.959,65.781 290.891,65.797 290.807,65.941 290.738,66.034 290.733,66.093 290.688,66.154 290.67,66.141 290.626,66.155 290.597,66.131 290.567,66.078 290.559,66.029 290.522,65.983 290.499,66.016 290.483,66.016 290.469,65.994 290.435,65.986 290.417,66.034 290.429,66.043 290.385,66.09 290.37,66.062 290.341,66.044 290.258,65.947 290.277,65.928 290.243,65.923 290.217,65.894 290.206,65.902 290.152,65.878 290.133,65.886 290.126,65.933 290.137,65.97 290.159,65.973 290.185,66.027 290.211,66.133 290.193,66.134 290.011,66.241 289.963,66.236 289.903,66.147 289.869,66.18 289.882,66.205 289.897,66.203 289.96,66.273 289.894,66.34 289.922,66.391 289.891,66.395 289.882,66.377 289.86,66.365 289.762,66.464 289.725,66.522 289.705,66.524 289.691,66.56 289.672,66.554 289.665,66.576 289.685,66.596 289.684,66.645 289.624,66.764 289.55,66.837 289.511,66.795 289.451,66.862 289.413,66.923 289.404,66.962 289.339,66.991 289.329,67.051 289.367,67.095 289.331,67.144 289.277,67.107 289.197,67.211 289.179,67.258 289.147,67.28 289.129,67.318 289.054,67.386 289.06,67.424 289.051,67.458 289.008,67.497 288.962,67.636 288.977,67.659 288.939,67.721 288.947,67.776 288.964,67.799 289.064,67.88 289.069,67.893 289.051,67.947 289.07,67.994 289.038,67.996 289.017,68.073 288.98,68.088 288.974,68.129 288.936,68.144 288.917,68.088 288.894,68.06 288.883,68.008 288.831,67.955 288.798,67.957 288.827,68.035 288.798,68.126 288.793,68.3 288.801,68.335 288.785,68.376 288.792,68.471 288.778,68.496 288.713,68.5 288.7,68.517 288.628,68.543 288.533,68.486 288.422,68.548 288.351,68.559 288.333,68.571 288.301,68.559 288.293,68.535 288.247,68.522 288.206,68.537 288.194,68.563 288.134,68.587 288.06,68.543 288.025,68.546 288.013,68.523 288.024,68.474 288.014,68.434 287.994,68.42 287.982,68.343 287.937,68.331 287.895,68.304 287.885,68.312 287.843,68.281 287.741,68.257 287.683,68.194 287.65,68.228 287.659,68.259 287.646,68.316 287.621,68.36 287.599,68.337 287.571,68.358 287.499,68.375 287.485,68.462 287.465,68.485 287.431,68.495 287.407,68.482 287.387,68.485 287.39,68.514 287.422,68.524 287.42,68.545 287.397,68.542 287.361,68.6 287.313,68.605 287.33,68.643 287.369,68.638 287.372,68.649 287.346,68.74 287.284,68.794 287.284,68.855 287.261,68.959 287.258,69.009 287.273,69.076 287.293,69.097 287.309,69.154 287.291,69.15 287.27,69.168 287.318,69.211 287.338,69.279 287.307,69.358 287.278,69.317 287.278,69.356 287.269,69.36 287.304,69.578 287.295,69.611 287.312,69.636 287.333,69.617 287.371,69.648 287.447,69.656 287.478,69.642 287.534,69.703 287.528,69.723 287.54,69.76 287.591,69.749 287.604,69.765 287.64,69.775 287.723,69.715 287.723,69.625 287.693,69.545 287.748,69.527 287.753,69.505 287.725,69.483 287.702,69.48 287.695,69.512 287.66,69.42 287.67,69.411 287.697,69.433 287.72,69.398 287.7,69.372 287.692,69.324 287.676,69.327 287.704,69.296 287.734,69.305 287.745,69.279 287.724,69.265 287.749,69.246 287.748,69.2 287.798,69.143 287.821,69.147 287.82,69.181 287.851,69.18 287.859,69.193 287.867,69.265 287.887,69.311 287.889,69.383 287.931,69.368 287.943,69.386 287.959,69.386 287.983,69.344 288.032,69.319 288.102,69.315 288.116,69.286 288.124,69.205 288.137,69.224 288.174,69.218 288.175,69.264 288.213,69.253 288.26,69.186 288.252,69.16 288.276,69.159 288.282,69.12 288.246,69.088 288.249,69.066 288.217,69.026 288.237,69.004 288.32,68.976 288.343,68.954 288.362,68.908 288.361,68.933 288.407,68.943 288.407,68.906 288.419,68.905 288.432,68.933 288.439,69.042 288.486,69.085 288.474,69.12 288.453,69.132 288.487,69.162 288.515,69.165 288.513,69.205 288.548,69.265 288.536,69.334 288.552,69.376 288.537,69.418 288.542,69.448 288.51,69.473 288.488,69.467 288.501,69.505 288.518,69.502 288.536,69.523 288.558,69.527 288.599,69.5 288.611,69.463 288.621,69.468 288.651,69.448 288.688,69.512 288.737,69.533 288.758,69.523 288.768,69.544 288.805,69.503 288.804,69.472 288.816,69.463 288.809,69.443 288.783,69.432 288.771,69.405 288.741,69.387 288.758,69.36 288.751,69.338 288.773,69.34 288.778,69.327 288.798,69.342 288.82,69.3 288.834,69.305 288.853,69.278 288.883,69.284 288.883,69.245 288.862,69.241 288.853,69.203 288.869,69.149 288.862,69.117 288.89,69.178 288.895,69.16 288.951,69.162 288.964,69.118 288.985,69.112 289.002,69.084 289.014,69.088 289.014,69.058 289.049,69.07 289.057,69.085 289.078,69.046 289.111,69.053 289.118,69.03 289.174,69.057 289.179,69.023 289.205,69.032 289.231,69.02 289.243,69.036 289.249,69.009 289.301,68.998 289.308,68.983 289.343,68.993 289.33,68.955 289.35,68.945 289.386,68.859 289.435,68.827 289.453,68.826 289.469,68.786 289.493,68.77 289.509,68.795 289.537,68.8 289.564,68.827 289.576,68.859 289.635,68.887 289.718,68.863 289.739,68.879 289.735,68.915 289.773,68.925 289.773,68.969 289.784,68.999 289.804,68.993 289.812,69.056 289.784,69.048 289.762,69.107 289.812,69.126 289.841,69.094 289.879,69.106 289.906,69.096 289.898,69.071 289.919,69.043 289.927,69.074 289.988,69.108 290.011,69.102 290.028,69.115 290.013,69.204 289.988,69.212 289.969,69.191 289.955,69.202 289.982,69.242 289.978,69.283 289.991,69.314 290.014,69.291 290.025,69.312 290.011,69.366 290.032,69.463 290.066,69.491 290.088,69.529 290.116,69.547 290.171,69.524 290.191,69.487 290.243,69.502 290.27,69.523 290.279,69.554 290.295,69.558 290.324,69.529 290.352,69.544 290.362,69.59 290.376,69.563 290.388,69.568 290.419,69.546Z",289.5771,67.9569,287.2579,65.6812,291.2475,69.7754],["cn/shaanxi/shangluo","M289.186,74.221 289.154,74.253 289.147,74.24 289.162,74.221 289.164,74.134 289.121,74.126 289.108,74.08 289.071,74.082 289.052,74.057 289.008,74.116 288.944,74.141 288.922,74.137 288.913,74.167 288.875,74.203 288.854,74.2 288.84,74.216 288.836,74.251 288.847,74.272 288.903,74.267 288.923,74.277 288.945,74.348 288.923,74.41 288.902,74.419 288.879,74.39 288.826,74.462 288.799,74.454 288.792,74.472 288.829,74.509 288.806,74.527 288.797,74.559 288.751,74.629 288.725,74.638 288.654,74.612 288.625,74.634 288.633,74.681 288.588,74.743 288.597,74.82 288.574,74.87 288.57,74.951 288.583,74.981 288.662,74.944 288.691,74.991 288.687,75.016 288.711,75.023 288.741,75.003 288.807,75.06 288.817,75.089 288.864,75.137 288.901,75.204 288.919,75.199 288.931,75.238 288.973,75.219 288.971,75.185 288.989,75.161 289.005,75.173 289.06,75.106 289.124,75.186 289.175,75.184 289.219,75.137 289.232,75.138 289.258,75.174 289.295,75.165 289.313,75.175 289.339,75.222 289.374,75.205 289.439,75.198 289.482,75.126 289.498,75.116 289.514,75.071 289.55,75.064 289.588,75.083 289.607,75.073 289.616,75.017 289.648,75.026 289.65,75.05 289.693,75.046 289.701,75.066 289.732,75.08 289.813,75.073 289.845,75.057 289.917,75.083 289.974,75.121 289.999,75.108 290.04,75.14 290.078,75.124 290.165,75.113 290.218,75.181 290.25,75.186 290.297,75.17 290.334,75.186 290.362,75.154 290.422,75.171 290.452,75.157 290.471,75.169 290.471,75.149 290.528,75.082 290.541,75.045 290.578,75.052 290.594,75.116 290.594,75.173 290.616,75.207 290.651,75.19 290.702,75.279 290.72,75.275 290.728,75.225 290.766,75.197 290.795,75.201 290.824,75.186 290.817,75.16 290.831,75.123 290.865,75.106 290.922,75.121 290.966,75.044 290.997,75.046 290.983,75.023 291.008,74.973 291,74.943 291.026,74.934 291.026,74.867 290.997,74.778 291.021,74.756 291.027,74.731 291.019,74.652 291.004,74.634 291.004,74.567 290.967,74.522 290.879,74.484 290.842,74.442 290.823,74.398 290.832,74.368 290.816,74.309 290.782,74.245 290.741,74.241 290.713,74.19 290.685,74.182 290.668,74.162 290.645,74.173 290.613,74.164 290.613,74.14 290.587,74.111 290.592,74.091 290.626,74.08 290.626,74.055 290.676,74.023 290.671,73.993 290.653,73.989 290.624,73.894 290.612,73.908 290.587,73.908 290.592,73.793 290.614,73.776 290.642,73.706 290.622,73.681 290.588,73.679 290.589,73.662 290.557,73.658 290.551,73.629 290.508,73.622 290.49,73.6 290.441,73.585 290.426,73.535 290.433,73.514 290.449,73.513 290.475,73.465 290.498,73.47 290.503,73.433 290.489,73.418 290.476,73.339 290.458,73.349 290.431,73.338 290.389,73.34 290.378,73.355 290.284,73.365 290.252,73.342 290.194,73.33 290.162,73.305 290.103,73.309 290.06,73.333 290.058,73.357 290.037,73.385 290.007,73.399 290.041,73.464 290.031,73.497 290.007,73.495 290.024,73.588 289.998,73.616 289.964,73.633 289.949,73.619 289.956,73.583 289.92,73.603 289.884,73.578 289.874,73.543 289.853,73.55 289.826,73.517 289.792,73.555 289.802,73.612 289.776,73.571 289.757,73.57 289.744,73.588 289.755,73.63 289.745,73.666 289.778,73.672 289.801,73.706 289.822,73.713 289.79,73.729 289.781,73.707 289.742,73.763 289.74,73.799 289.695,73.782 289.67,73.796 289.659,73.788 289.634,73.832 289.567,73.848 289.533,73.97 289.604,74.031 289.593,74.096 289.576,74.095 289.54,74.128 289.537,74.148 289.509,74.168 289.47,74.163 289.443,74.175 289.399,74.172 289.356,74.139 289.317,74.159 289.3,74.156 289.289,74.136 289.252,74.12 289.207,74.14 289.186,74.221ZM289.186,74.221 289.207,74.14 289.185,74.13 289.164,74.134 289.162,74.221 289.186,74.221Z",289.9072,74.4648,288.5699,73.3046,291.0268,75.2789]]},"cn/shandong":{"vb":[294.6301,67.0224,8.2711,6.8926],"bg":"M296.55,70.38 296.48,70.49 296.32,70.56 296.23,70.73 296.29,70.94 296.36,70.86 296.43,70.93 296.57,70.83 296.47,70.67 296.51,70.61 296.77,70.52 296.98,70.63 297.07,70.55 297.09,70.47 297.18,70.46 297.29,70.28 297.35,70.3 297.39,70.66 297.45,70.66 297.49,70.75 297.45,70.86 297.53,70.82 297.74,70.93 297.76,71 297.9,70.96 297.95,70.99 297.9,70.73 297.97,70.67 297.97,70.59 297.93,70.58 297.93,70.48 297.89,70.48 297.83,70.33 297.76,70.33 297.77,70.23 297.69,70.14 297.75,69.88 297.58,69.73 297.55,69.54 297.39,69.58 297.32,69.48 297.34,69.4 297.46,69.34 297.4,69.17 297.44,69.14 297.42,68.97 297.35,68.84 297.3,68.84 297.32,68.77 297.27,68.72 297.11,68.8 297.09,68.86 297.02,68.86 296.99,69.01 297.06,69.3 296.92,69.37 296.95,69.45 296.88,69.51 296.93,69.57 296.96,69.74 296.89,69.75 296.89,69.88 296.66,70.13 296.59,70.27 296.62,70.35 296.55,70.38ZM297.99,71.06 298.11,70.94 298.2,70.98 298.26,71.1 298.39,71 298.46,71.06 298.51,71.04 298.47,70.95 298.52,70.92 298.48,70.88 298.49,70.8 298.4,70.79 298.39,70.63 298.31,70.61 298.18,70.12 298.23,69.91 298.28,69.92 298.3,69.84 298.44,69.79 298.49,69.59 298.29,69.55 298.27,69.5 298.21,69.56 298.16,69.53 298.16,69.41 298.12,69.36 298.05,69.36 298.07,69.21 297.97,69.19 297.99,69.12 297.84,69.09 297.76,69.14 297.66,69.1 297.55,69.29 297.58,69.38 297.85,69.41 297.87,69.53 297.96,69.62 297.92,69.7 297.83,69.72 297.85,69.88 297.7,69.97 297.69,70.09 297.77,70.23 297.76,70.33 297.83,70.33 297.89,70.48 297.93,70.48 297.93,70.58 297.97,70.59 297.97,70.67 297.9,70.73 297.95,70.85 297.94,71.01 297.99,71.06ZM297.39,73.09 297.49,73.25 297.59,73.26 297.68,73.13 297.8,73.18 297.83,72.82 297.7,72.58 297.74,72.43 297.45,72.12 297.4,72.01 297.32,71.99 297.27,72.08 297.03,72.14 296.94,72.21 296.9,72.18 296.81,72.2 296.97,72.54 297.1,72.56 297.19,72.74 297.16,72.79 297.31,72.88 297.41,73.02 297.39,73.09ZM298.25,67.81 298.23,67.97 298.42,67.95 298.42,67.99 298.22,68.03 298.24,68.22 298.26,68.26 298.33,68.23 298.36,68.34 298.28,68.53 298.17,68.55 298.13,68.65 298.18,68.68 298.11,68.86 298.16,68.89 298.16,68.97 298.26,68.95 298.37,69.1 298.35,69.16 298.39,69.24 298.29,69.55 298.55,69.6 298.55,69.51 298.59,69.51 298.55,69.45 298.67,69.39 298.63,69.25 298.68,69.17 298.78,69.09 299.04,69.06 298.99,69 299.01,68.95 298.98,68.94 298.95,68.68 299.02,68.56 299.26,68.53 299.3,68.26 299.26,68.2 299.14,68.28 298.97,67.89 298.88,67.81 298.63,67.82 298.55,67.95 298.48,67.85 298.43,67.87 298.25,67.81ZM298.51,70.88 298.51,70.82 298.62,70.72 298.73,70.78 298.77,70.68 298.84,70.69 298.88,70.86 298.94,70.81 299.07,70.87 299.02,71.02 299.18,71.03 299.18,71.11 299.14,71.14 299.22,71.16 299.29,71.12 299.36,71.16 299.37,71.32 299.46,71.27 299.53,71.4 299.62,71.41 299.61,71.26 299.74,71.19 299.68,70.97 299.72,70.92 299.63,70.89 299.64,70.8 299.67,70.72 299.75,70.75 299.83,70.72 299.82,70.61 299.9,70.42 299.95,70.42 299.95,70.33 300.01,70.31 300.01,70.23 299.92,70.25 299.92,70.21 299.73,70.15 299.63,70.04 299.53,69.85 299.6,69.72 299.58,69.32 299.48,69.28 299.49,69.31 299.33,69.34 299.3,69.2 299.22,69.17 299.19,69.21 299.2,69.09 299.14,69.17 299.16,69.08 299.08,69.15 299.04,69.06 298.86,69.07 298.68,69.17 298.63,69.25 298.67,69.39 298.56,69.41 298.55,69.47 298.59,69.51 298.55,69.51 298.55,69.6 298.47,69.59 298.48,69.72 298.23,69.92 298.18,70.12 298.24,70.43 298.3,70.49 298.31,70.61 298.39,70.63 298.4,70.79 298.49,70.79 298.51,70.88ZM296.41,72.68 296.46,72.61 296.62,72.55 296.78,72.59 296.79,72.5 296.8,72.57 296.82,72.52 296.82,72.57 296.98,72.66 296.93,72.7 296.97,72.69 296.97,72.8 297.07,72.89 297.17,73.3 297.25,73.28 297.3,73.14 297.27,73.12 297.39,73.09 297.41,73.02 297.31,72.88 297.16,72.79 297.19,72.74 297.1,72.56 296.97,72.54 296.81,72.2 296.9,72.18 296.94,72.21 297.03,72.14 297.27,72.08 297.32,71.99 297.42,72.06 297.46,72.04 297.44,71.93 297.47,71.87 297.43,71.79 297.52,71.7 297.5,71.65 297.58,71.65 297.6,71.53 297.42,71.32 297.31,71.28 297.14,71.33 297.1,71.28 296.99,71.27 296.95,71.4 296.86,71.46 296.81,71.42 296.78,71.46 296.69,71.39 296.62,71.42 296.62,71.35 296.69,71.28 296.61,71.18 296.67,71.07 296.43,71.29 296.31,71.32 296.23,71.15 296.09,71.13 296.05,71.01 295.91,71.04 295.88,71.27 296.12,71.47 296.13,71.76 296.16,71.8 296.21,71.78 296.2,72.01 296.29,72.11 296.27,72.18 296.21,72.17 296.12,72.43 296.2,72.58 296.41,72.68ZM297.94,70.99 297.9,70.96 297.76,71 297.74,70.93 297.53,70.82 297.45,70.86 297.49,70.75 297.45,70.66 297.39,70.66 297.35,70.3 297.29,70.28 297.18,70.46 297.09,70.47 297.07,70.55 296.98,70.63 296.77,70.52 296.51,70.61 296.47,70.67 296.57,70.83 296.43,70.93 296.39,70.85 296.29,70.94 296.23,70.73 296.17,70.73 296.1,70.82 296.05,71.06 296.13,71.15 296.23,71.15 296.31,71.32 296.43,71.29 296.67,71.07 296.61,71.18 296.69,71.28 296.62,71.35 296.62,71.42 296.69,71.39 296.78,71.46 296.81,71.42 296.86,71.46 296.95,71.4 296.99,71.27 297.1,71.28 297.14,71.33 297.31,71.28 297.42,71.32 297.6,71.53 297.63,71.42 297.84,71.37 297.83,71.24 297.88,71.16 297.98,71.15 297.99,71.03 297.95,71.04 297.94,70.99ZM301.92,68.81 301.87,69.01 301.75,69.15 301.73,69.32 301.68,69.3 301.67,69.34 301.59,69.29 301.58,69.35 301.45,69.32 301.39,69.36 301.31,69.3 301.19,69.4 301.18,69.52 301.31,69.65 301.36,69.62 301.4,69.81 301.48,69.85 301.57,69.76 301.48,69.83 301.53,69.9 301.57,69.85 301.65,69.92 301.63,69.81 301.98,69.57 302.04,69.7 302.14,69.59 302.12,69.67 302.18,69.66 302.17,69.74 302.25,69.75 302.34,69.76 302.46,69.7 302.43,69.63 302.5,69.68 302.54,69.63 302.59,69.44 302.46,69.45 302.48,69.32 302.62,69.22 302.57,69.07 302.61,68.96 302.69,68.95 302.7,68.89 302.31,68.89 302.24,68.81 302.18,68.87 302.13,68.77 302.17,68.71 302.13,68.67 302.07,68.67 302.08,68.71 301.92,68.81ZM299.66,71.59 299.54,71.59 299.49,71.3 299.46,71.27 299.37,71.32 299.36,71.16 299.29,71.12 299.16,71.16 299.18,71.03 299.02,71.02 299,70.93 298.9,70.98 298.88,71.05 298.81,71.06 298.72,71.23 298.71,71.37 298.81,71.4 298.7,71.68 298.72,71.77 298.63,71.8 298.61,71.89 298.74,71.93 298.87,71.89 298.93,71.97 299,71.89 299.08,71.92 299.18,72.04 299.14,72.18 299.16,72.25 299.38,72.36 299.43,72.3 299.39,72.25 299.41,72.12 299.5,71.99 299.54,72.03 299.59,71.93 299.66,71.59ZM299.2,72.3 299.14,72.18 299.19,72.08 299.15,71.97 299.1,71.98 299.02,71.89 298.93,71.97 298.87,71.89 298.74,71.93 298.61,71.89 298.63,71.8 298.73,71.75 298.7,71.68 298.81,71.4 298.71,71.37 298.7,71.29 298.78,71.11 298.89,71.04 298.9,70.98 299.05,70.95 299.07,70.87 298.94,70.81 298.88,70.86 298.84,70.69 298.77,70.68 298.73,70.78 298.62,70.72 298.51,70.82 298.52,70.95 298.47,70.95 298.5,71.04 298.39,71 298.26,71.1 298.18,70.96 298.08,70.96 297.96,71.18 297.88,71.16 297.84,71.22 297.84,71.37 297.63,71.42 297.59,71.63 297.5,71.65 297.52,71.7 297.43,71.79 297.48,72 297.43,72.08 297.74,72.43 297.7,72.58 297.8,72.72 297.81,72.99 297.9,72.99 297.96,72.94 298.1,72.99 298.08,73.1 298.18,73.14 298.13,73.23 298.18,73.27 298.18,73.38 298.29,73.32 298.4,73.31 298.42,73.07 298.53,72.89 298.69,72.94 298.78,72.88 298.72,72.81 298.86,72.55 298.87,72.42 299.11,72.38 299.2,72.3ZM297.27,68.72 297.35,68.46 297.37,68.55 297.41,68.5 297.48,68.54 297.56,68.45 297.52,68.39 297.61,68.26 297.54,68.19 297.55,68.01 297.41,68.26 296.79,68.25 296.74,68.39 296.43,68.81 296.32,68.65 296.28,68.82 296.22,68.8 296.23,68.88 296.28,68.91 296.23,68.97 296.17,68.94 295.98,69.01 295.97,69.15 295.91,69.2 295.76,69.62 296.1,69.68 296.21,69.56 296.23,69.46 296.32,69.55 296.47,69.59 296.38,69.81 296.4,70.2 296.55,70.38 296.62,70.35 296.59,70.27 296.66,70.13 296.89,69.88 296.89,69.75 296.96,69.74 296.93,69.57 296.88,69.51 296.95,69.45 296.92,69.37 297.06,69.3 296.99,69.01 297.02,68.86 297.09,68.86 297.11,68.8 297.27,68.72ZM296.55,70.38 296.4,70.2 296.38,69.81 296.47,69.59 296.32,69.55 296.23,69.46 296.21,69.56 296.1,69.68 295.77,69.62 295.68,69.78 295.48,69.86 295.27,70.25 295.37,70.53 295.42,70.51 295.48,70.62 295.48,70.8 295.45,70.97 295.36,71.03 295.33,71.29 295.36,71.31 295.41,71.27 295.51,71.11 295.51,71.15 295.64,71.1 295.8,70.98 295.99,70.92 296.16,70.74 296.23,70.73 296.33,70.56 296.48,70.49 296.55,70.38ZM297.27,68.72 297.32,68.77 297.3,68.84 297.35,68.84 297.42,68.97 297.44,69.14 297.4,69.17 297.46,69.34 297.34,69.4 297.32,69.48 297.39,69.58 297.55,69.54 297.58,69.73 297.75,69.88 297.72,69.95 297.78,69.96 297.83,69.86 297.85,69.88 297.83,69.72 297.92,69.7 297.96,69.62 297.87,69.53 297.85,69.41 297.58,69.38 297.55,69.29 297.64,69.11 297.99,69.12 297.97,69.19 298.04,69.18 298.08,69.23 298.05,69.36 298.13,69.37 298.14,69.5 298.21,69.56 298.33,69.45 298.39,69.24 298.32,68.99 298.22,68.94 298.16,68.97 298.16,68.89 298.11,68.86 298.18,68.68 298.13,68.65 298.17,68.55 298.28,68.53 298.36,68.34 298.33,68.23 298.26,68.26 298.24,68.22 298.25,67.81 298.11,67.72 298,67.71 297.9,67.58 297.73,67.89 297.56,67.94 297.57,68.09 297.53,68.13 297.61,68.26 297.52,68.39 297.56,68.45 297.48,68.54 297.41,68.5 297.37,68.55 297.35,68.46 297.27,68.72ZM295.88,71.18 295.73,71.23 295.69,71.35 295.51,71.39 295.35,71.65 295.36,71.74 295.24,71.84 295.09,71.85 295.04,71.91 294.93,72.1 294.93,72.17 294.84,72.23 294.88,72.32 294.83,72.36 294.83,72.45 294.88,72.43 294.92,72.51 295.13,72.46 295.16,72.53 295.22,72.52 295.24,72.69 295.32,72.67 295.43,72.75 295.46,73 295.54,73.1 295.68,73.12 295.71,73.06 295.83,73.12 295.97,73.08 296,73.03 296.04,73.07 296.1,73.05 296.15,73.13 296.2,73.09 296.25,73.13 296.29,73.04 296.37,73.01 296.41,72.68 296.16,72.54 296.12,72.39 296.29,72.11 296.2,72.01 296.21,71.78 296.16,71.8 296.13,71.76 296.12,71.47 295.88,71.27 295.88,71.18Z","polys":[["cn/shandong/qd","M300.85,70.08 300.786,70.114 300.752,70.076 300.726,70.062 300.708,70.067 300.703,70.101 300.638,70.137 300.645,70.059 300.657,70.059 300.661,70.028 300.652,70.005 300.627,70.01 300.631,69.99 300.617,69.966 300.59,69.959 300.597,69.939 300.584,69.899 300.546,69.885 300.541,69.85 300.563,69.798 300.602,69.795 300.612,69.76 300.59,69.745 300.596,69.725 300.58,69.716 300.577,69.685 300.623,69.668 300.623,69.644 300.593,69.637 300.575,69.615 300.56,69.565 300.576,69.508 300.594,69.52 300.614,69.472 300.606,69.437 300.587,69.435 300.584,69.421 300.55,69.446 300.533,69.427 300.548,69.34 300.543,69.317 300.517,69.287 300.507,69.287 300.493,69.32 300.463,69.337 300.44,69.326 300.439,69.334 300.407,69.34 300.409,69.366 300.37,69.352 300.349,69.393 300.332,69.341 300.321,69.349 300.3,69.33 300.303,69.315 300.281,69.313 300.264,69.337 300.237,69.321 300.205,69.45 300.173,69.456 300.16,69.487 300.138,69.474 300.102,69.486 300.049,69.477 300.035,69.509 299.98,69.48 299.923,69.516 299.82,69.508 299.805,69.487 299.731,69.524 299.717,69.496 299.682,69.509 299.629,69.483 299.61,69.486 299.584,69.58 299.6,69.624 299.598,69.718 299.568,69.794 299.551,69.79 299.533,69.832 299.535,69.887 299.547,69.913 299.58,69.934 299.625,70.041 299.73,70.127 299.728,70.154 299.747,70.14 299.827,70.186 299.918,70.208 299.923,70.253 299.937,70.252 299.936,70.229 299.972,70.213 299.998,70.24 300.01,70.233 300.004,70.28 300.013,70.294 300.012,70.314 299.997,70.326 299.95,70.326 299.925,70.366 299.926,70.389 299.945,70.417 299.904,70.422 299.892,70.514 299.854,70.539 299.834,70.574 299.808,70.642 299.829,70.674 299.832,70.719 299.821,70.733 299.792,70.732 299.748,70.751 299.723,70.726 299.671,70.723 299.644,70.798 299.657,70.837 299.632,70.851 299.634,70.886 299.676,70.891 299.717,70.921 299.681,70.968 299.701,71.099 299.716,71.093 299.737,71.188 299.722,71.185 299.718,71.203 299.704,71.187 299.687,71.19 299.676,71.219 299.65,71.215 299.612,71.263 299.618,71.297 299.612,71.316 299.596,71.321 299.592,71.351 299.628,71.397 299.625,71.411 299.577,71.411 299.545,71.39 299.527,71.395 299.525,71.384 299.518,71.394 299.515,71.433 299.528,71.468 299.518,71.555 299.537,71.569 299.538,71.593 299.578,71.598 299.592,71.576 299.601,71.592 299.609,71.589 299.615,71.568 299.651,71.594 299.682,71.592 299.718,71.554 299.751,71.551 299.753,71.594 299.762,71.609 299.78,71.6 299.786,71.613 299.801,71.604 299.793,71.587 299.803,71.564 299.793,71.555 299.824,71.509 299.831,71.55 299.845,71.543 299.868,71.564 299.878,71.561 299.895,71.535 299.925,71.522 299.928,71.503 299.912,71.488 299.911,71.468 299.924,71.435 299.953,71.41 299.949,71.385 299.93,71.387 299.921,71.374 299.925,71.343 299.937,71.336 299.96,71.342 299.986,71.386 299.981,71.407 300.002,71.4 300.011,71.41 300.049,71.308 300.033,71.273 300.036,71.245 300.079,71.155 300.084,71.163 300.118,71.151 300.125,71.124 300.143,71.12 300.142,71.105 300.148,71.122 300.157,71.12 300.179,71.08 300.208,71.064 300.211,71.077 300.194,71.083 300.169,71.151 300.202,71.146 300.209,71.108 300.252,71.046 300.305,71.028 300.317,70.983 300.309,70.965 300.291,70.96 300.275,70.979 300.279,70.991 300.266,70.984 300.255,71.014 300.249,70.998 300.266,70.965 300.257,70.949 300.199,70.992 300.235,70.941 300.231,70.919 300.241,70.915 300.241,70.897 300.182,70.888 300.152,70.845 300.117,70.834 300.109,70.797 300.128,70.794 300.143,70.774 300.14,70.73 300.182,70.684 300.217,70.673 300.224,70.703 300.261,70.692 300.263,70.716 300.31,70.712 300.313,70.696 300.298,70.685 300.293,70.662 300.32,70.642 300.359,70.69 300.37,70.723 300.358,70.727 300.29,70.896 300.286,70.916 300.298,70.919 300.296,70.908 300.308,70.912 300.325,70.898 300.325,70.91 300.343,70.91 300.338,70.92 300.358,70.914 300.365,70.925 300.37,70.907 300.389,70.898 300.388,70.909 300.404,70.91 300.442,70.892 300.48,70.85 300.498,70.858 300.547,70.85 300.547,70.824 300.567,70.829 300.573,70.817 300.579,70.832 300.6,70.835 300.612,70.812 300.632,70.818 300.673,70.794 300.712,70.799 300.72,70.787 300.716,70.776 300.705,70.779 300.698,70.751 300.707,70.742 300.697,70.737 300.697,70.684 300.681,70.633 300.69,70.614 300.686,70.573 300.66,70.579 300.655,70.572 300.666,70.546 300.656,70.509 300.663,70.495 300.692,70.504 300.744,70.501 300.727,70.454 300.7,70.437 300.694,70.409 300.737,70.346 300.76,70.343 300.759,70.302 300.828,70.296 300.843,70.309 300.838,70.34 300.859,70.358 300.855,70.421 300.874,70.434 300.872,70.443 300.896,70.43 300.892,70.41 300.903,70.385 300.918,70.367 300.928,70.38 300.935,70.363 300.919,70.357 300.908,70.326 300.92,70.313 300.947,70.321 300.968,70.279 300.955,70.262 300.954,70.235 300.983,70.179 300.962,70.154 300.924,70.14 300.913,70.145 300.893,70.129 300.885,70.096 300.85,70.08ZM300.159,71.333 300.159,71.363 300.173,71.368 300.188,71.358 300.181,71.298 300.159,71.333Z",300.1509,70.3186,299.5148,69.2867,300.9833,71.6128],["cn/shandong/yt","M299.577,69.318 299.569,69.359 299.576,69.378 299.56,69.401 299.563,69.421 299.613,69.457 299.61,69.486 299.629,69.483 299.682,69.509 299.717,69.496 299.731,69.524 299.805,69.487 299.82,69.508 299.923,69.516 299.98,69.48 300.035,69.509 300.049,69.477 300.102,69.486 300.138,69.474 300.16,69.487 300.173,69.456 300.205,69.45 300.237,69.321 300.264,69.337 300.281,69.313 300.303,69.315 300.3,69.33 300.321,69.349 300.332,69.341 300.349,69.393 300.37,69.352 300.409,69.366 300.407,69.34 300.439,69.334 300.44,69.326 300.463,69.337 300.493,69.32 300.507,69.287 300.517,69.287 300.543,69.317 300.548,69.34 300.533,69.427 300.55,69.446 300.584,69.421 300.587,69.435 300.606,69.437 300.614,69.472 300.594,69.52 300.576,69.508 300.56,69.565 300.575,69.615 300.593,69.637 300.623,69.644 300.623,69.668 300.577,69.685 300.58,69.716 300.596,69.725 300.59,69.745 300.612,69.76 300.602,69.795 300.563,69.798 300.541,69.85 300.546,69.885 300.584,69.899 300.597,69.939 300.59,69.959 300.617,69.966 300.631,69.99 300.627,70.01 300.652,70.005 300.661,70.028 300.657,70.059 300.645,70.059 300.638,70.137 300.703,70.101 300.708,70.067 300.726,70.062 300.752,70.076 300.786,70.114 300.882,70.059 300.926,70.078 300.929,70.114 300.956,70.134 301.029,70.138 301.161,70.023 301.195,70.02 301.221,69.993 301.252,69.993 301.286,69.951 301.358,69.931 301.375,69.951 301.394,69.952 301.41,69.929 301.404,69.912 301.39,69.908 301.394,69.895 301.413,69.88 301.454,69.873 301.478,69.846 301.45,69.818 301.396,69.811 301.373,69.743 301.362,69.742 301.357,69.725 301.364,69.697 301.385,69.688 301.365,69.659 301.361,69.623 301.308,69.647 301.304,69.628 301.263,69.616 301.249,69.576 301.234,69.571 301.223,69.527 301.182,69.515 301.181,69.483 301.195,69.478 301.191,69.401 301.243,69.371 301.262,69.333 301.307,69.297 301.341,69.319 301.358,69.3 301.364,69.316 301.351,69.319 301.37,69.343 301.383,69.341 301.391,69.362 301.427,69.358 301.448,69.325 301.499,69.353 301.58,69.349 301.591,69.294 301.612,69.321 301.639,69.301 301.669,69.343 301.689,69.31 301.683,69.297 301.694,69.298 301.699,69.321 301.734,69.321 301.768,69.254 301.749,69.246 301.761,69.243 301.769,69.217 301.762,69.185 301.755,69.193 301.749,69.177 301.748,69.15 301.775,69.14 301.795,69.058 301.815,69.063 301.859,69.02 301.87,68.961 301.908,68.914 301.934,68.838 301.924,68.807 301.748,68.816 301.666,68.807 301.654,68.778 301.633,68.778 301.576,68.826 301.565,68.856 301.537,68.84 301.532,68.823 301.479,68.805 301.46,68.777 301.46,68.734 301.401,68.682 301.396,68.635 301.386,68.633 301.39,68.624 301.427,68.633 301.44,68.625 301.386,68.579 301.349,68.568 301.344,68.579 301.362,68.618 301.305,68.645 301.216,68.645 301.17,68.619 301.15,68.59 301.162,68.551 301.143,68.529 301.16,68.473 301.149,68.443 301.075,68.446 301.068,68.435 301.065,68.447 301.038,68.444 300.996,68.385 300.976,68.38 300.943,68.345 300.946,68.304 300.936,68.291 300.865,68.275 300.812,68.291 300.763,68.28 300.754,68.268 300.657,68.334 300.622,68.337 300.58,68.382 300.528,68.387 300.518,68.397 300.448,68.391 300.368,68.475 300.227,68.481 300.216,68.492 300.22,68.513 300.245,68.534 300.269,68.533 300.274,68.544 300.266,68.577 300.21,68.595 300.218,68.614 300.208,68.637 300.247,68.684 300.222,68.719 300.199,68.731 300.195,68.748 300.144,68.794 300.086,68.819 300.065,68.843 300.013,68.852 299.986,68.878 299.95,68.886 299.927,68.935 299.844,68.95 299.838,69 299.883,69.047 299.892,69.117 299.861,69.119 299.859,69.132 299.886,69.134 299.877,69.151 299.822,69.182 299.74,69.309 299.725,69.295 299.687,69.294 299.679,69.273 299.577,69.318ZM300.73,68.107 300.722,68.13 300.732,68.145 300.722,68.151 300.761,68.19 300.765,68.142 300.746,68.1 300.738,68.094 300.73,68.107ZM300.692,68.052 300.706,68.077 300.733,68.085 300.725,68.047 300.697,68.035 300.686,68.041 300.692,68.052ZM300.751,67.806 300.76,67.792 300.787,67.793 300.778,67.773 300.76,67.767 300.748,67.728 300.738,67.789 300.751,67.806ZM300.627,68.108 300.632,68.059 300.614,68.051 300.598,68.072 300.605,68.092 300.627,68.108ZM300.802,67.608 300.843,67.584 300.85,67.569 300.835,67.555 300.808,67.567 300.802,67.608Z",300.8047,69.1494,299.5596,67.5548,301.9339,70.1382]]},"cn/sichuan":{"vb":[275.2526,73.1764,15.4032,12.836],"bg":"M284.18,81.05 284.19,80.99 284.26,81.02 284.25,80.95 284.44,80.99 284.54,81.13 284.62,81.03 284.69,81.04 284.72,81.34 284.86,81.33 284.88,81.26 284.94,81.25 284.94,81.31 285.07,81.43 285.27,81.43 285.27,81.32 285.19,81.3 285.27,81.06 285.13,80.96 285.04,80.77 285.08,80.71 285.04,80.63 284.96,80.72 284.87,80.64 284.83,80.7 284.75,80.67 284.76,80.78 284.71,80.8 284.62,80.68 284.54,80.72 284.47,80.44 284.39,80.42 284.34,80.5 284.27,80.4 284.21,80.43 284.18,80.4 284.14,80.47 284.15,80.64 284.13,80.6 284.05,80.66 284.06,80.71 284.1,80.69 284.1,80.77 284.16,80.78 284.08,80.86 284.14,80.88 284.11,80.98 284.14,80.96 284.18,81.05ZM281.84,85.65 281.84,85.54 281.91,85.49 281.93,85.15 281.98,85.1 282.03,85.13 282.04,84.93 281.98,84.83 281.98,84.69 281.92,84.83 281.91,84.7 281.86,84.7 281.71,84.48 281.7,84.38 281.77,84.31 281.82,84.15 281.68,84.07 281.66,83.83 281.6,83.79 281.51,83.96 281.42,83.98 281.39,84.08 281.32,84 281.17,84.05 281.14,84.26 281.26,84.36 281.27,84.44 281.37,84.47 281.39,84.71 281.46,84.7 281.47,84.61 281.51,84.64 281.41,84.95 281.64,85.19 281.66,85.31 281.6,85.33 281.59,85.39 281.63,85.44 281.74,85.45 281.84,85.65ZM282.18,84.57 282.16,84.52 282.2,84.51 282.24,84.14 282.16,84.03 282.03,84.18 281.97,84.11 281.94,84.14 281.9,83.9 281.87,84.1 281.7,84.38 281.73,84.54 281.92,84.73 281.98,84.69 282,84.74 282.05,84.68 282.11,84.84 282.2,84.67 282.18,84.57ZM285.42,80.87 285.32,80.95 285.19,81.25 285.19,81.3 285.27,81.32 285.27,81.43 285.15,81.42 285.2,81.49 285.24,81.67 285.17,81.86 285.24,82.04 285.19,82.16 285.32,82.18 285.29,82.27 285.34,82.35 285.36,82.59 285.22,82.67 285.17,82.78 285.18,82.82 285.27,82.82 285.28,82.92 285.23,82.97 285.24,83.08 285.31,83.08 285.27,83.12 285.29,83.24 285.48,83.15 285.6,83.24 285.64,83.32 285.72,83.25 285.84,83.25 286.06,83.15 286.22,83.17 286.34,83.08 286.33,82.88 286.25,82.8 286.27,82.72 286.21,82.62 286.12,82.57 286.04,82.65 285.98,82.66 285.95,82.6 285.9,82.64 285.86,82.58 285.89,82.46 285.82,82.36 285.79,82.32 285.73,82.41 285.64,82.34 285.61,82.12 285.69,81.95 285.75,81.91 285.76,81.94 285.88,81.94 285.89,81.83 285.94,81.81 285.97,81.69 286.33,82.1 286.38,82.11 286.37,82.04 286.25,81.65 286.26,81.57 286.21,81.48 286.05,81.48 286,81.38 285.91,81.49 285.88,81.44 285.8,81.43 285.7,81.08 285.72,80.91 285.61,80.96 285.42,80.87ZM285.46,77.6 285.4,77.55 285.39,77.47 285.33,77.45 285.32,77.32 285.25,77.33 285.31,77.24 285.21,77.14 285.22,77.08 285.18,77.03 285.17,76.9 285.24,76.88 285.25,76.93 285.29,76.74 285.25,76.43 285.11,76.44 285,76.54 284.97,76.41 284.91,76.42 284.77,76.31 284.75,76.12 284.62,76.01 284.64,75.91 284.58,75.83 284.46,75.79 284.29,75.67 284.28,75.58 284.25,75.6 284.11,75.42 283.99,75.37 283.97,75.66 284,75.7 284.1,75.65 284.18,75.92 284.17,76.12 284.14,76.2 284.1,76.21 284.13,76.12 284.07,75.97 283.89,75.96 283.84,76.04 283.91,76.15 283.89,76.36 284.03,76.53 284.13,76.57 284.18,76.44 284.21,76.46 284.26,76.58 284.18,76.61 284.15,76.72 283.99,76.73 283.85,76.66 283.76,76.98 283.88,77.02 283.92,76.99 283.98,77.11 284.15,77.17 284.17,77.3 284.09,77.35 284.16,77.61 284.38,77.83 284.48,77.81 284.52,77.73 284.59,77.85 284.66,77.89 284.68,77.99 284.75,77.97 284.72,78.14 284.79,78.19 284.84,78.46 284.93,78.46 285,78.67 285.16,78.81 285.27,78.75 285.18,78.44 285.22,78.22 285.3,78.22 285.38,78.15 285.41,78.27 285.6,78.42 285.71,78.32 285.72,78.16 285.67,78.13 285.67,78.01 285.59,77.94 285.64,77.8 285.5,77.79 285.5,77.71 285.44,77.67 285.46,77.6ZM285.46,77.6 285.5,77.53 285.6,77.52 285.62,77.56 285.72,77.4 285.73,77.31 285.77,77.29 285.87,77.47 285.88,77.42 285.91,77.45 285.93,77.4 286.08,77.35 286.13,77.15 286.2,77.17 286.21,77.24 286.26,77.24 286.34,77.13 286.41,77.18 286.45,76.94 286.56,76.78 286.56,76.56 286.78,76.46 286.69,76.39 286.64,75.88 286.45,75.93 286.42,75.99 286.35,75.91 286.12,75.84 286.06,75.77 286.09,75.68 286.02,75.63 286.01,75.67 285.83,75.68 285.82,75.76 285.6,75.87 285.46,75.52 285.38,75.6 285.45,75.82 285.3,75.93 285.22,75.92 285.14,76.01 285.03,75.94 284.88,76.01 284.82,75.92 284.74,75.96 284.7,75.91 284.64,75.91 284.62,76.01 284.75,76.12 284.77,76.31 284.91,76.42 284.97,76.41 285,76.54 285.11,76.44 285.25,76.43 285.29,76.74 285.25,76.93 285.24,76.88 285.17,76.9 285.18,77.03 285.22,77.08 285.21,77.14 285.31,77.24 285.25,77.33 285.32,77.32 285.33,77.45 285.39,77.47 285.4,77.55 285.46,77.6ZM285.07,79.07 285.07,79.26 285.13,79.35 285.26,79.44 285.41,79.42 285.58,79.6 285.64,79.58 285.63,79.45 285.72,79.48 285.71,79.38 285.79,79.23 286,79.3 285.95,79.1 285.89,79.18 285.88,79.13 285.85,79.13 285.88,79.05 285.81,78.93 285.8,78.67 285.73,78.52 285.41,78.27 285.35,78.14 285.3,78.22 285.22,78.22 285.17,78.31 285.27,78.75 285.17,78.81 285.07,79.07ZM284.47,79.81 284.5,80.14 284.44,80.25 284.4,80.23 284.32,80.29 284.28,80.43 284.34,80.5 284.39,80.42 284.49,80.45 284.54,80.72 284.62,80.68 284.71,80.8 284.76,80.78 284.75,80.67 284.83,80.7 284.87,80.64 284.96,80.72 285.04,80.63 285.08,80.71 285.04,80.77 285.13,80.96 285.28,81.06 285.32,80.95 285.42,80.87 285.44,80.75 285.37,80.72 285.39,80.66 285.32,80.67 285.29,80.52 285.42,80.32 285.37,80.12 285.25,80.16 285.22,80.09 285.13,80.11 285.07,79.94 284.98,79.87 284.91,80.01 284.79,80.08 284.73,79.94 284.69,79.91 284.67,80 284.64,79.92 284.61,79.96 284.57,79.87 284.47,79.81ZM284.18,81.05 284.14,80.96 284.11,80.98 284.14,80.88 284.08,80.86 284.16,80.78 284.1,80.77 284.1,80.69 284.06,80.71 284.05,80.66 284.13,80.6 284.15,80.64 284.14,80.47 284.18,80.4 284.25,80.42 284.23,80.34 284.09,80.24 284.05,80.05 283.93,80.12 283.89,80.24 283.7,80.28 283.73,80.08 283.68,79.98 283.59,79.98 283.58,80.04 283.51,80.04 283.53,80.09 283.43,80.12 283.44,80.2 283.39,80.15 283.32,80.2 283.3,80.31 283.34,80.34 283.35,80.3 283.36,80.36 283.27,80.46 283.28,80.62 283.19,80.64 283.18,80.7 283.01,80.68 282.98,80.72 282.98,80.86 283.03,80.92 283.02,80.97 282.96,80.97 282.93,81.15 282.97,81.24 282.91,81.31 282.96,81.81 283.05,81.83 283.15,81.59 283.27,81.62 283.33,81.75 283.25,82 283.39,82.19 283.43,82.15 283.43,82.03 283.53,81.91 283.61,81.93 283.69,81.88 283.76,81.61 283.83,81.57 283.94,81.69 283.98,81.65 284.08,81.46 284.06,81.39 284.12,81.39 284.18,81.05ZM286.96,78.01 286.82,77.57 286.79,77.59 286.77,77.54 286.65,77.51 286.61,77.63 286.54,77.53 286.46,77.51 286.44,77.41 286.37,77.35 286.42,77.26 286.36,77.13 286.27,77.18 286.26,77.24 286.21,77.24 286.2,77.17 286.13,77.15 286.08,77.35 285.93,77.4 285.91,77.45 285.88,77.42 285.87,77.47 285.77,77.29 285.73,77.31 285.72,77.4 285.62,77.56 285.6,77.52 285.5,77.53 285.44,77.67 285.5,77.71 285.48,77.75 285.52,77.8 285.64,77.8 285.59,77.94 285.67,78.01 285.73,78.22 285.71,78.32 285.61,78.39 285.66,78.5 285.73,78.52 285.8,78.67 285.81,78.93 285.87,79.03 285.85,79.13 285.88,79.13 285.89,79.18 285.93,79.09 285.97,79.15 286.02,79.15 286.04,79.09 286.11,79.11 286.19,78.95 286.17,78.9 286.24,78.84 286.21,78.79 286.3,78.84 286.35,78.79 286.39,78.85 286.49,78.69 286.53,78.78 286.59,78.77 286.62,78.63 286.68,78.62 286.67,78.51 286.94,78.21 286.96,78.01ZM282.98,80.75 283.01,80.68 283.16,80.71 283.2,80.62 283.28,80.62 283.27,80.46 283.36,80.36 283.35,80.3 283.34,80.34 283.3,80.31 283.32,80.2 283.39,80.15 283.44,80.2 283.43,80.12 283.49,80.13 283.51,80.04 283.58,80.04 283.59,79.98 283.68,79.98 283.73,80.08 283.7,80.28 283.89,80.24 283.93,80.12 284,80.05 284.05,80.05 284.09,80.13 284.09,80.24 284.19,80.3 284.25,80.4 284.36,80.25 284.44,80.25 284.5,80.14 284.46,79.86 284.48,79.73 284.43,79.73 284.36,79.58 284.24,79.5 284.23,79.4 284.19,79.37 284.12,79.52 284,79.47 283.94,79.33 283.89,79.37 283.79,79.35 283.68,79.46 283.65,79.56 283.53,79.6 283.49,79.71 283.45,79.66 283.46,79.72 283.44,79.68 283.37,79.74 283.3,79.73 283.23,79.9 283.09,80.03 283.17,80.2 283.15,80.34 283.05,80.34 283.01,80.27 282.93,80.29 282.91,80.52 282.82,80.65 282.88,80.72 282.98,80.75ZM283.78,82.04 283.85,81.83 283.94,81.93 284.06,81.89 284.1,81.92 284.24,81.84 284.31,81.91 284.37,81.86 284.43,81.89 284.36,82 284.25,82.04 284.29,82.35 284.38,82.33 284.46,82.46 284.4,82.52 284.45,82.56 284.45,82.64 284.38,82.74 284.3,82.75 284.58,83.05 284.74,82.96 284.87,82.96 284.98,82.72 285.06,82.67 285.18,82.72 285.36,82.59 285.34,82.35 285.29,82.27 285.32,82.18 285.19,82.16 285.24,82.04 285.17,81.86 285.24,81.67 285.2,81.49 285.15,81.42 285.07,81.43 284.94,81.31 284.94,81.25 284.88,81.26 284.86,81.33 284.72,81.34 284.69,81.04 284.62,81.03 284.54,81.13 284.44,80.99 284.25,80.95 284.23,81.03 284.19,80.99 284.12,81.39 284.06,81.39 284.08,81.46 283.98,81.65 283.94,81.69 283.83,81.57 283.76,81.61 283.69,81.88 283.61,81.91 283.71,82 283.69,82.08 283.72,82.12 283.78,82.04ZM286.98,79.74 287.02,79.8 287.06,79.8 287.26,79.47 287.22,79.21 287.16,79.18 287.2,79.08 287.17,79.12 287.11,79.08 287.14,79.16 287.08,79.1 286.98,79.12 287.04,78.91 286.95,78.92 286.89,78.83 286.95,78.81 286.84,78.77 286.73,78.63 286.62,78.63 286.59,78.77 286.53,78.78 286.49,78.69 286.39,78.85 286.35,78.79 286.3,78.84 286.21,78.79 286.24,78.84 286.17,78.9 286.19,78.95 286.11,79.11 286.04,79.09 285.95,79.21 286,79.3 286.17,79.41 286.19,79.54 286.28,79.57 286.3,79.51 286.4,79.5 286.43,79.43 286.56,79.39 286.63,79.47 286.61,79.52 286.73,79.82 286.84,79.79 286.91,79.82 286.98,79.74ZM287.3,79.33 287.52,78.91 287.42,78.76 287.5,78.66 287.48,78.62 287.58,78.6 287.63,78.65 287.72,78.55 287.76,78.65 287.85,78.69 287.96,78.57 287.99,78.52 287.95,78.49 287.94,78.4 288.05,78.32 288.01,78.22 288.09,78.08 288.02,78.02 288.19,77.88 288.15,77.83 288.22,77.72 288.19,77.65 288.34,77.62 288.4,77.49 288.55,77.39 288.51,77.3 288.54,77.26 288.34,77.1 288.26,76.95 288.31,76.91 288.37,76.92 288.34,76.81 288.45,76.79 288.37,76.65 288.51,76.6 288.47,76.5 288.31,76.56 288.25,76.5 288.18,76.57 288.07,76.56 287.98,76.69 287.84,76.57 287.75,76.4 287.72,76.42 287.63,76.68 287.76,76.8 287.68,76.89 287.58,76.9 287.52,77.01 287.55,77.05 287.5,77.1 287.57,77.15 287.54,77.29 287.49,77.3 287.53,77.37 287.49,77.5 287.35,77.57 287.26,77.72 287.24,77.69 287.17,77.75 287.12,77.89 287.07,77.83 286.94,78.07 286.94,78.21 286.67,78.51 286.69,78.63 286.95,78.81 286.89,78.83 286.9,78.88 286.95,78.92 287.04,78.91 286.98,79.12 287.08,79.1 287.14,79.16 287.1,79.11 287.11,79.08 287.17,79.12 287.18,79.07 287.21,79.12 287.16,79.18 287.22,79.21 287.22,79.35 287.27,79.38 287.27,79.31 287.3,79.33ZM283.4,79.72 283.37,79.52 283.31,79.47 283.22,79.55 283.18,79.49 283.15,79.55 283.08,79.53 283.06,79.41 283.19,79.1 283.13,78.89 283.07,78.8 283.03,78.82 282.99,78.71 282.9,78.73 282.86,78.68 282.88,78.49 282.71,78.51 282.68,78.59 282.59,78.61 282.47,78.72 282.49,78.8 282.43,78.98 282.4,79.51 282.27,79.74 282.3,79.93 282.27,80.03 282.35,80.21 282.28,80.45 282.31,80.55 282.2,80.66 282.17,80.55 282.09,80.6 281.94,80.6 281.98,80.71 281.96,80.87 282.1,80.94 282.12,81.01 282.06,81.08 282.13,81.08 282.16,81.27 282.25,81.49 282.35,81.55 282.43,81.57 282.45,81.52 282.52,81.17 282.59,81.05 282.64,81.03 282.67,81.1 282.77,81.1 282.8,80.97 282.88,81.03 282.94,80.89 283,80.91 282.98,80.75 282.88,80.72 282.82,80.65 282.91,80.52 282.93,80.29 283.01,80.27 283.05,80.34 283.15,80.34 283.17,80.2 283.11,79.98 283.23,79.9 283.3,79.73 283.4,79.72ZM286.96,78.01 287.07,77.83 287.12,77.89 287.17,77.75 287.24,77.69 287.26,77.72 287.35,77.57 287.49,77.5 287.53,77.37 287.49,77.3 287.54,77.29 287.57,77.15 287.5,77.1 287.55,77.05 287.52,77.01 287.58,76.9 287.68,76.89 287.76,76.8 287.63,76.68 287.72,76.42 287.68,76.31 287.51,76.33 287.46,76.28 287.41,76.1 287.31,76.18 287.26,76.31 287.08,76.1 287.11,76.01 287.07,75.85 286.87,75.83 286.78,75.86 286.78,75.81 286.73,75.81 286.64,75.88 286.65,76.16 286.69,76.39 286.78,76.46 286.56,76.56 286.56,76.78 286.45,76.94 286.4,77.19 286.42,77.26 286.37,77.35 286.57,77.61 286.63,77.62 286.65,77.51 286.77,77.54 286.79,77.59 286.82,77.57 286.96,78.01ZM284.9,80 284.95,79.87 285.02,79.89 285.13,80.11 285.22,80.09 285.25,80.16 285.36,80.1 285.42,80.32 285.48,80.34 285.48,80.28 285.54,80.31 285.57,80.26 285.58,80.13 285.74,80.06 285.7,79.97 285.75,79.83 285.6,79.7 285.6,79.63 285.54,79.63 285.55,79.54 285.48,79.53 285.41,79.42 285.26,79.44 285.13,79.35 285.07,79.26 285.07,79.07 284.98,79.08 284.91,78.93 284.86,78.96 284.9,79.29 284.84,79.32 284.85,79.41 284.8,79.45 284.72,79.4 284.69,79.45 284.64,79.44 284.65,79.5 284.6,79.5 284.57,79.57 284.48,79.59 284.44,79.7 284.48,79.73 284.47,79.82 284.52,79.82 284.61,79.96 284.64,79.92 284.67,80 284.69,79.91 284.73,79.94 284.79,80.08 284.9,80ZM280.67,76.13 280.54,76.32 280.53,76.42 280.6,76.56 280.72,76.63 280.7,76.7 280.8,76.83 280.8,76.91 280.87,76.96 280.95,76.92 281.01,76.98 280.99,77.1 280.85,77.26 280.93,77.27 280.97,77.37 281.06,77.45 281.08,77.65 281.11,77.69 281.22,77.59 281.26,77.69 281.25,77.79 281.3,77.85 281.45,77.74 281.45,77.94 281.48,77.84 281.55,77.82 281.57,77.88 281.63,77.81 281.72,77.95 281.77,77.92 281.76,77.96 281.86,77.99 281.88,78.14 281.97,78.12 282.03,78.27 282.15,78.17 282.2,78.51 282.07,78.57 282.05,78.88 282.1,78.89 282.18,78.98 282.18,78.93 282.25,78.94 282.35,78.82 282.45,78.85 282.49,78.69 282.8,78.48 282.89,78.53 282.86,78.68 282.9,78.73 283.08,78.66 283.12,78.69 283.17,78.61 283.31,78.66 283.52,78.42 283.5,78.32 283.58,78.1 283.57,77.88 283.8,77.74 283.8,77.68 283.86,77.58 283.9,77.62 283.93,77.43 283.99,77.37 284.17,77.3 284.15,77.17 283.98,77.11 283.92,76.99 283.85,77.02 283.75,76.95 283.85,76.66 283.99,76.73 284.15,76.72 284.18,76.61 284.26,76.58 284.18,76.44 284.13,76.57 283.92,76.43 283.91,76.15 283.84,76.04 283.89,75.96 284.04,75.94 284.13,76.12 284.1,76.21 284.14,76.2 284.18,75.92 284.1,75.65 284,75.7 283.97,75.66 283.97,75.41 284.01,75.36 284.11,75.42 284.25,75.6 284.31,75.49 284.38,75.49 284.43,75.41 284.34,75.37 284.38,75.26 284.3,74.97 284.4,74.98 284.42,74.94 284.3,74.93 284.27,74.84 284.22,74.82 284.17,74.52 284.05,74.41 283.78,74.45 283.63,74.36 283.55,74.43 283.52,74.23 283.46,74.24 283.43,74.31 283.35,74.32 283.25,74.22 283.16,74.23 283.18,74.09 283.12,74.03 283.16,73.95 283.12,73.89 283.18,73.82 283.1,73.67 283.01,73.67 282.94,73.5 282.88,73.48 282.86,73.54 282.81,73.54 282.6,73.73 282.65,73.83 282.44,73.81 282.39,73.99 282.31,73.99 282.32,73.95 282.14,74 282.25,74.15 282.24,74.26 282.32,74.31 282.28,74.35 282.34,74.36 282.34,74.53 282.48,74.62 282.46,74.76 282.37,74.84 282.26,74.81 282.19,74.93 282.2,75.09 282.11,75 282.09,75.12 281.94,75.15 281.87,75.27 281.83,75.25 281.84,75.14 281.77,75.03 281.88,74.96 281.95,74.77 281.84,74.53 281.83,74.6 281.77,74.62 281.78,74.75 281.7,74.78 281.66,74.86 281.65,74.94 281.74,75.02 281.63,75.27 281.49,75.09 281.4,75.09 281.38,75.19 281.3,75.03 281.18,75.02 281.13,75.09 281.18,75.45 281.13,75.44 281.12,75.56 281.24,75.68 281.19,75.89 281.11,75.96 281.08,75.89 280.93,76.01 280.69,75.9 280.72,75.99 280.67,75.98 280.67,76.13ZM280.06,82.69 280.26,82.87 280.3,82.8 280.42,82.81 280.37,82.45 280.41,82.39 280.42,82.18 280.53,81.97 280.52,81.82 280.47,81.77 280.59,81.72 280.52,81.41 280.61,81.41 280.65,81.31 280.82,81.35 280.83,81.26 280.77,81.21 280.88,81.12 280.93,81.25 281.06,81.09 281.1,81.12 281.18,81.42 281.2,81.85 281.36,81.83 281.37,81.89 281.49,81.89 281.62,82.02 281.59,82.11 281.41,82.05 281.37,82.12 281.44,82.12 281.48,82.35 281.72,82.25 281.75,82.03 281.92,81.91 282.02,81.76 281.96,81.6 281.99,81.5 282.17,81.28 282.13,81.08 282.06,81.08 282.12,80.99 281.96,80.87 281.98,80.71 281.94,80.6 282.09,80.6 282.17,80.55 282.2,80.66 282.31,80.55 282.28,80.45 282.35,80.21 282.27,80.03 282.3,79.93 282.27,79.74 282.4,79.51 282.42,79.08 282.49,78.76 282.47,78.72 282.48,78.83 282.35,78.82 282.25,78.94 282.18,78.93 282.18,78.98 282.1,78.89 282.05,78.88 282.07,78.57 282.2,78.51 282.15,78.17 282.03,78.27 281.97,78.12 281.88,78.14 281.86,77.99 281.76,77.96 281.77,77.92 281.72,77.95 281.63,77.81 281.57,77.88 281.55,77.82 281.48,77.84 281.45,77.94 281.45,77.74 281.3,77.85 281.25,77.79 281.26,77.69 281.22,77.59 281.11,77.69 281.08,77.65 281.06,77.45 280.97,77.37 280.93,77.27 280.85,77.26 280.99,77.1 281.01,76.98 280.95,76.92 280.87,76.96 280.8,76.91 280.8,76.83 280.7,76.7 280.72,76.63 280.55,76.48 280.54,76.32 280.67,76.13 280.54,76.06 280.42,75.82 280.38,75.87 280.4,75.78 280.33,75.84 280.26,75.8 280.21,76.01 280.11,75.96 280.12,75.66 280.03,75.58 280.04,75.53 279.96,75.5 279.9,75.35 279.85,75.51 279.78,75.49 279.74,75.82 279.38,75.57 279.27,75.6 279.18,75.36 278.9,75.24 278.83,75.15 278.81,75.03 278.76,75.01 278.78,74.87 278.72,74.67 278.65,74.61 278.62,74.48 278.66,74.47 278.41,74.14 278.44,73.97 278.4,73.81 278.21,73.83 278.03,73.76 277.94,73.65 277.81,73.64 277.67,73.75 277.7,73.89 277.63,74.06 277.4,74.11 277.37,74.18 277.42,74.31 277.42,74.53 277.53,74.57 277.55,74.73 277.75,74.83 277.62,74.93 277.58,75.1 277.49,75.17 277.54,75.37 277.5,75.39 277.52,75.44 277.36,75.51 277.39,75.75 277.48,75.94 277.61,75.99 277.7,76.11 278.02,76.23 278.22,76.4 278.22,76.56 278.43,76.89 278.42,77.15 278.62,77.51 278.89,77.83 278.78,78.01 278.69,77.89 278.63,77.89 278.6,78.11 278.68,78.15 278.81,78.39 278.78,78.54 278.96,78.78 278.91,78.85 278.98,79.59 279.07,79.96 278.99,80.36 279.05,80.5 279.07,80.9 279.12,80.98 279.1,81.61 279.18,81.95 279.18,82.22 279.4,82.59 279.39,82.35 279.44,82.23 279.4,82.01 279.46,82 279.54,81.89 279.53,81.81 279.62,81.72 279.63,81.61 279.72,81.57 279.73,81.75 279.96,81.99 279.99,82.11 280.07,82.19 280.05,82.26 280.17,82.34 280.17,82.49 280.03,82.54 280.06,82.69ZM283.61,81.93 283.53,81.91 283.43,82.03 283.43,82.15 283.39,82.19 283.25,82 283.33,81.75 283.27,81.62 283.15,81.59 283.05,81.83 282.96,81.81 282.91,81.31 282.97,81.24 282.93,81.15 282.96,80.97 283.02,80.97 283.03,80.92 282.96,80.89 282.88,81.03 282.78,80.99 282.77,81.1 282.67,81.1 282.64,81.03 282.59,81.05 282.43,81.57 282.25,81.49 282.15,81.29 281.99,81.5 281.96,81.6 282.02,81.76 281.92,81.91 281.75,82.03 281.72,82.25 281.67,82.3 281.62,82.26 281.51,82.35 281.43,82.09 281.37,82.12 281.41,82.05 281.59,82.11 281.62,82.02 281.49,81.89 281.37,81.89 281.36,81.83 281.2,81.85 281.18,81.42 281.1,81.12 281.06,81.09 280.93,81.25 280.88,81.12 280.77,81.21 280.83,81.26 280.82,81.35 280.65,81.31 280.61,81.41 280.52,81.41 280.59,81.72 280.47,81.77 280.52,81.82 280.53,81.97 280.42,82.18 280.37,82.51 280.43,82.79 280.3,82.8 280.26,82.87 280.06,82.69 280.2,82.91 280.17,82.95 280.31,83.03 280.3,83.21 280.33,83.23 280.37,83.18 280.44,83.01 280.55,83.1 280.68,82.93 280.71,83.11 280.79,83.28 280.85,83.3 280.83,83.39 280.91,83.52 280.9,83.63 280.94,83.6 281.02,83.79 281.06,84 281.17,84.01 281.17,84.05 281.32,84 281.39,84.08 281.42,83.98 281.51,83.96 281.58,83.8 281.64,83.79 281.71,84.1 281.82,84.15 281.87,84.1 281.9,83.9 281.94,84.14 281.97,84.11 282.03,84.18 282.16,84.03 282.24,84.14 282.2,84.67 282.13,84.83 282.07,84.8 282.05,84.68 282,84.74 282.05,85.04 282.02,85.15 281.94,85.11 281.91,85.49 281.84,85.54 281.84,85.71 281.92,85.61 282.11,85.67 282.26,85.45 282.55,85.24 282.63,85.28 282.6,85.41 282.67,85.47 282.88,85.23 282.93,85.28 283,85.22 282.99,85.06 283.06,84.99 282.99,84.63 282.9,84.43 282.88,83.86 282.94,83.7 282.99,83.75 283.14,83.67 283.22,83.46 283.29,83.46 283.28,83.38 283.49,83.12 283.5,82.95 283.56,82.85 283.52,82.87 283.49,82.77 283.43,82.76 283.45,82.63 283.63,82.43 283.72,82.52 283.87,82.37 283.81,82.08 283.76,82.04 283.72,82.12 283.69,82.08 283.71,82 283.61,81.93Z","polys":[["cn/sichuan/cd","M283.959,79.385 283.998,79.468 284.047,79.459 284.117,79.523 284.151,79.496 284.179,79.388 284.193,79.371 284.202,79.391 284.232,79.395 284.232,79.444 284.243,79.464 284.231,79.48 284.243,79.498 284.265,79.502 284.273,79.537 284.282,79.532 284.315,79.562 284.327,79.557 284.365,79.584 284.358,79.602 284.386,79.62 284.399,79.675 284.41,79.674 284.428,79.726 284.45,79.71 284.437,79.7 284.458,79.681 284.449,79.663 284.468,79.627 284.485,79.628 284.484,79.591 284.534,79.573 284.542,79.587 284.569,79.568 284.6,79.533 284.6,79.498 284.653,79.504 284.638,79.463 284.644,79.441 284.692,79.452 284.704,79.413 284.724,79.403 284.739,79.43 284.775,79.413 284.795,79.446 284.807,79.42 284.823,79.425 284.849,79.405 284.85,79.358 284.837,79.324 284.855,79.346 284.861,79.32 284.881,79.326 284.896,79.294 284.882,79.277 284.875,79.213 284.876,79.1 284.893,79.058 284.859,78.998 284.819,79.001 284.82,78.974 284.847,78.926 284.843,78.899 284.821,78.907 284.818,78.877 284.801,78.837 284.789,78.833 284.789,78.792 284.768,78.797 284.751,78.784 284.732,78.708 284.718,78.718 284.698,78.638 284.64,78.62 284.63,78.598 284.614,78.605 284.596,78.581 284.521,78.554 284.533,78.502 284.512,78.475 284.496,78.476 284.465,78.453 284.445,78.468 284.396,78.466 284.39,78.49 284.367,78.478 284.352,78.525 284.322,78.54 284.289,78.524 284.216,78.531 284.202,78.509 284.169,78.501 284.15,78.509 284.143,78.49 284.166,78.452 284.167,78.39 284.143,78.363 284.117,78.354 284.107,78.333 284.095,78.332 284.061,78.285 284.058,78.265 284.02,78.227 284.015,78.132 283.983,78.083 283.929,78.034 283.928,77.977 283.892,77.925 283.894,77.898 283.928,77.855 283.898,77.765 283.868,77.758 283.829,77.77 283.816,77.742 283.787,77.738 283.75,77.76 283.74,77.79 283.701,77.802 283.669,77.856 283.627,77.871 283.607,77.861 283.57,77.88 283.58,77.95 283.569,77.993 283.581,78.016 283.583,78.097 283.565,78.121 283.526,78.231 283.505,78.32 283.517,78.336 283.516,78.422 283.465,78.467 283.451,78.539 283.409,78.58 283.355,78.601 283.338,78.64 283.305,78.661 283.258,78.613 283.229,78.622 283.199,78.608 283.166,78.614 283.124,78.687 283.084,78.657 283.038,78.673 282.993,78.708 283.005,78.755 283.034,78.796 283.031,78.819 283.069,78.8 283.103,78.864 283.119,78.867 283.132,78.891 283.127,78.981 283.148,78.993 283.166,79.037 283.158,79.075 283.181,79.082 283.186,79.102 283.162,79.16 283.142,79.163 283.126,79.192 283.116,79.297 283.128,79.316 283.062,79.412 283.061,79.459 283.072,79.473 283.077,79.533 283.147,79.553 283.184,79.492 283.212,79.515 283.216,79.55 283.233,79.543 283.243,79.5 283.282,79.469 283.314,79.474 283.32,79.512 283.35,79.51 283.37,79.522 283.361,79.611 283.372,79.64 283.361,79.657 283.395,79.719 283.444,79.682 283.451,79.716 283.462,79.717 283.468,79.69 283.451,79.664 283.475,79.665 283.486,79.705 283.544,79.621 283.534,79.596 283.597,79.558 283.617,79.57 283.628,79.541 283.65,79.564 283.648,79.52 283.693,79.496 283.682,79.46 283.705,79.461 283.718,79.44 283.737,79.436 283.728,79.409 283.751,79.404 283.77,79.368 283.795,79.348 283.874,79.344 283.888,79.373 283.91,79.37 283.914,79.336 283.942,79.33 283.936,79.347 283.959,79.385Z",283.9318,78.8944,282.9929,77.7378,284.8959,79.7265],["cn/sichuan/dy","M285.169,78.814 285.158,78.815 285.157,78.776 285.118,78.75 285.116,78.736 285.081,78.741 285.071,78.718 285.025,78.703 284.999,78.667 284.987,78.612 284.992,78.572 284.96,78.58 284.967,78.536 284.945,78.532 284.932,78.46 284.876,78.477 284.87,78.459 284.841,78.459 284.855,78.44 284.846,78.408 284.826,78.384 284.838,78.36 284.826,78.345 284.82,78.285 284.807,78.281 284.775,78.233 284.792,78.205 284.789,78.188 284.762,78.185 284.744,78.133 284.72,78.14 284.714,78.061 284.742,78.036 284.749,77.973 284.732,77.964 284.725,77.979 284.697,77.975 284.677,77.986 284.657,77.891 284.586,77.851 284.585,77.785 284.524,77.726 284.497,77.777 284.477,77.78 284.479,77.811 284.418,77.826 284.387,77.814 284.376,77.828 284.358,77.809 284.347,77.816 284.311,77.748 284.286,77.735 284.271,77.701 284.236,77.695 284.203,77.619 284.186,77.611 284.171,77.623 284.156,77.613 284.161,77.558 284.146,77.545 284.133,77.485 284.103,77.448 284.098,77.421 284.117,77.378 284.094,77.355 284.086,77.363 284.041,77.348 284.016,77.377 283.989,77.371 283.963,77.409 283.928,77.434 283.907,77.546 283.915,77.584 283.898,77.622 283.858,77.584 283.842,77.625 283.796,77.683 283.803,77.744 283.816,77.742 283.829,77.77 283.868,77.758 283.898,77.765 283.928,77.855 283.894,77.898 283.892,77.925 283.928,77.977 283.929,78.034 283.983,78.083 284.015,78.132 284.02,78.227 284.058,78.265 284.061,78.285 284.095,78.332 284.107,78.333 284.117,78.354 284.143,78.363 284.167,78.39 284.166,78.452 284.143,78.49 284.15,78.509 284.169,78.501 284.202,78.509 284.216,78.531 284.289,78.524 284.322,78.54 284.352,78.525 284.367,78.478 284.39,78.49 284.396,78.466 284.445,78.468 284.465,78.453 284.496,78.476 284.512,78.475 284.533,78.502 284.521,78.554 284.596,78.581 284.614,78.605 284.63,78.598 284.64,78.62 284.698,78.638 284.718,78.718 284.732,78.708 284.751,78.784 284.768,78.797 284.789,78.792 284.789,78.833 284.801,78.837 284.818,78.877 284.821,78.907 284.843,78.899 284.847,78.926 284.82,78.974 284.819,79.001 284.859,78.998 284.859,78.955 284.879,78.945 284.886,78.958 284.911,78.934 284.932,78.947 284.93,78.97 284.953,78.953 284.97,78.992 284.963,79.02 284.984,79.076 285.025,79.075 285.023,79.052 285.048,79.053 285.067,79.067 285.079,79.056 285.095,78.995 285.154,78.912 285.143,78.893 285.175,78.827 285.169,78.814Z",284.4368,78.1899,283.7958,77.3485,285.1745,79.0764]]},"cn/zhejiang":{"vb":[296.4275,77.9791,7.5173,6.2644],"bg":"M300.87,79.46 300.99,79.82 301.09,79.88 301.02,80.01 301.1,80.15 301.02,80.21 300.99,80.34 301.06,80.33 301.11,80.52 301.23,80.58 301.23,80.8 301.16,81.03 301.23,81.05 301.3,81.2 301.38,81.04 301.41,81.11 301.53,81.14 301.56,81.08 301.72,81.15 301.77,81.09 301.78,81.18 301.9,81.18 301.9,81.24 301.97,81.26 301.99,81.12 301.94,81.07 302,80.93 301.94,80.92 301.93,80.82 301.99,80.68 302,80.46 301.92,80.37 301.83,80.37 302.14,80 302.01,80.02 301.97,79.92 301.92,79.98 301.72,79.87 301.37,79.31 301.23,79.26 301.12,79.13 301.03,79.36 300.87,79.46ZM301.11,82.61 301.26,82.21 301.16,82.05 301.1,82.02 301.08,82.1 301,82.12 300.96,82.06 300.87,82.09 300.74,81.91 300.64,81.96 300.62,82.03 300.45,81.95 300.37,82.21 300.34,82.18 300.33,82.21 300.44,82.47 300.34,82.86 300.26,82.87 300.23,82.92 300.17,82.85 299.97,82.91 299.96,82.85 299.89,82.89 299.88,82.86 299.83,82.95 299.79,82.95 299.79,83.12 299.65,83.24 299.63,83.43 299.71,83.54 299.69,83.65 299.77,83.84 299.94,83.83 299.99,83.73 300.05,83.79 300.14,83.67 300.25,83.65 300.27,83.72 300.34,83.7 300.43,83.91 300.4,83.94 300.44,84.06 300.49,84.09 300.55,84.06 300.57,83.84 300.67,83.76 300.7,83.59 300.63,83.44 300.78,83.15 300.84,83.17 300.94,82.97 301.03,83.06 301.15,83.09 301.13,83.13 301.2,83.06 301.16,82.95 301.08,82.97 300.99,82.89 301.11,82.61ZM300.72,79.44 300.83,79.47 301.01,79.38 301.12,79.13 301.06,79.03 301.27,78.86 301.22,78.7 301.12,78.71 301.12,78.61 300.99,78.64 301,78.42 300.95,78.34 300.7,78.42 300.7,78.58 300.59,78.6 300.5,78.74 300.47,78.73 300.46,78.85 300.34,78.88 300.3,78.96 300.32,79.3 300.4,79.29 300.41,79.39 300.46,79.29 300.69,79.3 300.72,79.44ZM300.49,78.73 300.42,78.49 300.36,78.56 300.37,78.46 300.14,78.47 300,78.34 299.92,78.13 299.66,78.13 299.56,78.53 299.58,78.63 299.48,78.72 299.43,78.91 299.39,78.85 299.31,78.94 299.25,78.94 299.24,79.08 299.27,79.1 299.33,79.07 299.35,79.25 299.4,79.31 299.57,79.2 299.59,79.24 299.65,79.21 299.63,79.27 299.67,79.27 299.71,79.22 299.71,79.02 299.87,79.18 300.06,79.22 300.07,79.12 300.15,79.17 300.2,79.1 300.29,79.11 300.34,78.88 300.46,78.85 300.49,78.73ZM299.97,80.34 300.04,80.36 300.01,80.49 300.09,80.54 300.08,80.59 300.13,80.61 300.2,80.53 300.28,80.61 300.29,80.81 300.37,80.68 300.47,80.61 300.57,80.83 300.67,80.86 300.7,80.82 300.71,80.89 300.77,80.89 300.78,81.01 300.9,80.98 300.92,80.89 300.96,80.92 301.01,80.87 301.12,80.89 301.12,80.84 301.19,80.86 301.23,80.8 301.23,80.55 301.11,80.52 301.06,80.33 300.99,80.34 301.02,80.21 301.1,80.15 301.02,80.01 301.09,79.88 300.99,79.82 300.87,79.46 300.72,79.44 300.59,79.64 300.48,79.6 300.45,79.66 300.37,79.63 300.3,79.67 300.36,79.89 300.31,79.97 300.22,79.94 300.17,79.98 300.1,80.13 300.04,80.12 300.01,80.22 299.89,80.21 299.97,80.34ZM299.32,81.63 299.35,81.7 299.39,81.65 299.42,81.71 299.47,81.69 299.5,82.01 299.7,82.03 299.77,81.95 299.75,81.88 299.79,81.88 299.92,81.64 300.03,81.7 300.2,81.66 300.27,81.41 300.39,81.59 300.4,81.55 300.48,81.59 300.51,81.5 300.56,81.54 300.65,81.49 300.67,81.38 300.73,81.37 300.69,81.21 300.78,81.04 300.77,80.89 300.71,80.89 300.7,80.82 300.67,80.86 300.57,80.83 300.47,80.61 300.37,80.68 300.29,80.81 300.28,80.61 300.2,80.53 300.09,80.6 300.01,80.49 300.04,80.36 299.82,80.34 299.72,80.54 299.71,80.7 299.64,80.7 299.62,80.79 299.54,80.79 299.49,80.85 299.44,80.71 299.34,80.73 299.35,80.87 299.23,81.05 299.33,81.23 299.32,81.63ZM299.32,81.63 299.33,81.23 299.25,81.13 299.23,80.92 299.19,81.03 299.12,80.99 299,81.03 298.9,80.85 298.71,81.06 298.64,81.05 298.6,80.85 298.46,80.8 298.31,80.6 298.32,80.71 298.22,80.72 298.18,80.9 298.07,80.91 298.03,81.09 298.1,81.35 298.13,81.31 298.22,81.42 298.2,81.48 298.27,81.46 298.3,81.58 298.38,81.65 298.43,81.82 298.42,82.08 298.48,82.12 298.43,82.23 298.49,82.33 298.45,82.44 298.49,82.46 298.55,82.39 298.6,82.44 298.67,82.42 298.76,82.21 298.72,82.21 298.75,82.04 298.82,82.01 298.88,82.04 298.93,81.87 299.06,81.73 299.32,81.63ZM302.26,79.76 302.29,79.71 301.94,79.61 302.03,79.87 302.11,79.85 302.32,79.95 302.34,79.83 302.26,79.76ZM302.16,79.37 302.05,79.42 302.23,79.52 302.25,79.41 302.18,79.34 302.16,79.37ZM302.18,80.38 302.2,80.29 302.13,80.17 302.08,80.18 302.05,80.28 302.11,80.28 302.18,80.38ZM301.89,79.72 301.85,79.71 301.84,79.79 301.87,79.91 301.93,79.87 301.89,79.72ZM301.61,81.09 301.53,81.14 301.41,81.11 301.38,81.04 301.3,81.2 301.23,81.05 301.16,81.03 301.19,80.86 301.01,80.87 300.96,80.92 300.92,80.89 300.9,80.98 300.78,81.01 300.71,81.13 300.75,81.16 300.69,81.21 300.73,81.37 300.67,81.38 300.65,81.49 300.56,81.54 300.51,81.5 300.48,81.59 300.43,81.59 300.32,81.8 300.38,81.96 300.32,81.97 300.29,82.06 300.38,82.08 300.4,82.13 300.45,81.95 300.62,82.03 300.71,81.91 300.8,81.95 300.89,82.1 300.96,82.06 301.03,82.12 301.1,82.02 301.16,82.05 301.26,82.21 301.11,82.61 301.15,82.78 301.26,82.77 301.49,82.37 301.56,82.39 301.58,82.46 301.65,82.41 301.67,82.3 301.64,82.29 301.69,82.2 301.63,81.98 301.54,81.85 301.68,81.78 301.7,81.6 301.66,81.53 301.76,81.55 301.78,81.52 301.61,81.09ZM300.43,81.59 300.36,81.58 300.27,81.41 300.2,81.66 300.03,81.7 299.92,81.64 299.79,81.88 299.75,81.88 299.77,81.95 299.7,82.03 299.57,82.04 299.49,82 299.47,81.69 299.42,81.71 299.39,81.65 299.35,81.7 299.31,81.62 299.25,81.69 299.06,81.73 298.93,81.87 298.88,82.04 298.82,82.01 298.75,82.04 298.72,82.21 298.76,82.21 298.7,82.36 298.81,82.48 298.76,82.57 298.8,82.57 298.8,82.64 298.72,82.72 298.73,82.86 298.82,82.94 298.84,83.14 298.9,83.23 298.91,83.45 298.86,83.53 298.9,83.61 298.96,83.63 298.99,83.55 299.07,83.61 299.12,83.58 299.15,83.67 299.27,83.67 299.38,83.5 299.47,83.52 299.5,83.33 299.64,83.31 299.68,83.2 299.79,83.12 299.79,82.95 299.83,82.95 299.83,82.88 299.96,82.85 299.97,82.91 300.02,82.91 300.12,82.84 300.23,82.92 300.26,82.87 300.34,82.86 300.44,82.47 300.33,82.27 300.38,82.08 300.29,82.06 300.29,82.02 300.38,81.96 300.32,81.8 300.43,81.59Z","polys":[["cn/zhejiang/hz","M300.722,79.436 300.706,79.402 300.704,79.318 300.693,79.3 300.634,79.283 300.499,79.284 300.46,79.293 300.439,79.307 300.414,79.388 300.378,79.349 300.398,79.29 300.343,79.31 300.319,79.296 300.306,79.273 300.34,79.217 300.341,79.161 300.329,79.166 300.318,79.088 300.3,79.09 300.277,79.113 300.205,79.111 300.202,79.098 300.174,79.131 300.175,79.154 300.15,79.168 300.146,79.145 300.111,79.155 300.097,79.139 300.099,79.126 300.068,79.125 300.059,79.159 300.065,79.223 300.046,79.227 299.983,79.201 299.965,79.221 299.922,79.175 299.909,79.184 299.873,79.175 299.881,79.155 299.867,79.153 299.851,79.117 299.836,79.125 299.816,79.104 299.794,79.111 299.766,79.099 299.769,79.044 299.729,79.043 299.712,79.021 299.692,79.037 299.709,79.107 299.695,79.19 299.709,79.217 299.668,79.268 299.656,79.26 299.647,79.277 299.633,79.275 299.632,79.231 299.651,79.208 299.636,79.206 299.628,79.221 299.595,79.236 299.582,79.233 299.566,79.203 299.535,79.232 299.533,79.254 299.513,79.265 299.45,79.252 299.441,79.279 299.376,79.334 299.349,79.343 299.327,79.309 299.301,79.321 299.278,79.354 299.247,79.355 299.225,79.432 299.223,79.416 299.206,79.413 299.201,79.429 299.188,79.428 299.129,79.409 299.09,79.38 299.063,79.408 299.051,79.406 298.988,79.366 298.988,79.343 298.959,79.346 298.955,79.328 298.88,79.393 298.89,79.483 298.882,79.493 298.903,79.537 298.925,79.543 298.93,79.558 298.911,79.582 298.853,79.613 298.846,79.628 298.856,79.64 298.897,79.64 298.887,79.685 298.872,79.692 298.869,79.709 298.903,79.816 298.89,79.841 298.899,79.887 298.895,79.949 298.872,79.938 298.864,79.952 298.848,79.946 298.839,79.956 298.841,80.02 298.779,80.093 298.767,80.083 298.756,80.088 298.751,80.108 298.766,80.121 298.74,80.135 298.737,80.172 298.749,80.212 298.745,80.245 298.719,80.289 298.701,80.293 298.647,80.387 298.62,80.371 298.574,80.394 298.535,80.465 298.5,80.49 298.496,80.57 298.46,80.59 298.449,80.579 298.431,80.593 298.383,80.584 298.359,80.632 298.345,80.635 298.353,80.668 298.366,80.672 298.39,80.711 298.413,80.716 298.405,80.734 298.456,80.797 298.47,80.805 298.489,80.795 298.506,80.807 298.518,80.8 298.519,80.829 298.596,80.849 298.634,80.934 298.633,80.949 298.611,80.925 298.608,80.984 298.62,81.014 298.632,81.013 298.627,81.049 298.638,81.054 298.685,81.038 298.709,81.059 298.765,81.012 298.764,80.971 298.786,80.944 298.827,80.924 298.861,80.872 298.9,80.846 298.927,80.879 298.962,80.9 298.95,80.921 298.988,80.978 298.987,81.004 299.003,81.031 299.085,80.997 299.106,81.002 299.124,80.988 299.138,81.012 299.152,81.001 299.19,81.035 299.19,81.002 299.214,81.005 299.215,80.973 299.192,80.956 299.2,80.909 299.229,80.918 299.238,80.967 299.261,80.972 299.288,80.94 299.286,80.925 299.318,80.924 299.324,80.883 299.349,80.866 299.333,80.813 299.34,80.773 299.329,80.756 299.337,80.73 299.368,80.723 299.378,80.702 299.389,80.703 299.405,80.745 299.427,80.738 299.428,80.714 299.437,80.711 299.461,80.819 299.48,80.846 299.51,80.845 299.536,80.786 299.545,80.795 299.582,80.777 299.616,80.793 299.618,80.776 299.606,80.764 299.643,80.698 299.676,80.718 299.689,80.714 299.691,80.689 299.707,80.697 299.719,80.591 299.745,80.574 299.723,80.535 299.764,80.514 299.765,80.459 299.779,80.445 299.777,80.411 299.791,80.369 299.835,80.335 299.896,80.361 299.973,80.34 299.967,80.31 299.938,80.292 299.923,80.306 299.915,80.296 299.89,80.21 299.927,80.237 299.973,80.205 299.992,80.224 300.011,80.218 300.03,80.199 300.038,80.121 300.074,80.115 300.096,80.13 300.11,80.087 300.145,80.045 300.15,80 300.166,79.981 300.185,80 300.205,79.971 300.2,79.963 300.221,79.945 300.251,79.953 300.255,79.943 300.274,79.978 300.291,79.954 300.312,79.966 300.325,79.95 300.346,79.898 300.364,79.891 300.363,79.862 300.344,79.808 300.325,79.787 300.338,79.769 300.334,79.718 300.313,79.701 300.299,79.715 300.287,79.701 300.3,79.684 300.298,79.67 300.312,79.656 300.328,79.674 300.34,79.649 300.353,79.649 300.352,79.636 300.373,79.629 300.388,79.628 300.399,79.658 300.411,79.663 300.411,79.638 300.421,79.633 300.423,79.658 300.447,79.659 300.461,79.611 300.484,79.604 300.518,79.629 300.593,79.642 300.609,79.633 300.643,79.538 300.722,79.436Z",299.4765,80.0086,298.345,79.0213,300.7219,81.0589]]},"cn/shaanxi/xian":{"vb":[287.3293,71.8291,3.1988,2.6657],"bg":"M289.13,73.09 289.05,73.07 288.96,73.1 288.96,73.32 289.07,73.27 289.13,73.32 289.17,73.3 289.13,73.09ZM288.63,73.56 288.65,73.55 288.69,73.59 288.7,73.54 288.79,73.51 288.81,73.4 288.72,73.45 288.68,73.41 288.71,73.3 288.64,73.22 288.6,73.29 288.62,73.31 288.57,73.3 288.57,73.33 288.62,73.44 288.6,73.47 288.63,73.56ZM288.02,73.24 288.06,73.11 288.14,73.15 288.16,73.09 288.11,73.01 288.06,73.05 288.03,73.02 288,73.04 287.98,73.1 288.02,73.24ZM288.02,72.94 288.1,72.94 288.1,72.98 288.12,72.95 288.14,72.98 288.22,72.94 288.21,72.9 288.28,72.83 288.31,72.86 288.32,72.74 288.36,72.71 288.23,72.6 288.18,72.52 288.11,72.58 288.05,72.58 287.95,72.67 288.02,72.94ZM287.86,72.47 287.89,72.41 287.91,72.43 287.97,72.34 287.93,72.21 287.97,72.14 287.94,72.12 287.96,72.08 287.87,72.08 287.74,72 287.71,72.03 287.74,72.03 287.72,72.1 287.67,72.08 287.65,72.11 287.76,72.36 287.86,72.47ZM288.13,72.04 288.16,72.14 288.23,72.18 288.19,72.41 288.26,72.49 288.36,72.54 288.4,72.48 288.45,72.5 288.49,72.42 288.58,72.4 288.63,72.32 288.59,72.31 288.66,72.28 288.63,72.22 288.75,72.03 288.87,71.97 288.83,71.9 288.8,71.9 288.77,71.74 288.63,71.66 288.61,71.72 288.63,71.85 288.62,71.97 288.58,72.03 288.55,72.01 288.45,72.06 288.36,72.05 288.35,72.02 288.24,72.09 288.19,72.01 288.13,72.04ZM288.58,72.4 288.49,72.42 288.45,72.5 288.4,72.48 288.31,72.67 288.4,72.73 288.41,72.77 288.45,72.76 288.45,72.8 288.47,72.77 288.46,72.81 288.49,72.79 288.51,72.86 288.77,72.88 288.78,72.78 288.82,72.76 288.82,72.71 288.77,72.65 288.69,72.64 288.58,72.4ZM288.33,73.43 288.31,73.4 288.23,73.4 288.21,73.43 288.2,73.4 288.16,73.42 288.16,73.4 288.12,73.39 288.11,73.29 288.02,73.3 288.07,73.49 288.13,73.51 288.13,73.62 288.31,73.64 288.33,73.43ZM287.95,72.67 288.05,72.58 288.11,72.58 288.18,72.52 288.31,72.66 288.36,72.54 288.26,72.49 288.19,72.41 288.23,72.18 288.16,72.14 288.13,72.04 287.95,72.11 287.97,72.14 287.93,72.21 287.96,72.35 287.82,72.5 287.86,72.69 287.95,72.67ZM289.69,73.58 289.67,73.51 289.64,73.47 289.63,73.49 289.61,73.34 289.64,73.11 289.72,73.08 289.77,72.78 289.66,72.78 289.59,72.84 289.48,72.77 289.41,72.81 289.45,73.12 289.39,73.15 289.39,73.25 289.46,73.37 289.46,73.5 289.52,73.57 289.69,73.58ZM290.16,73.31 290.28,73.36 290.43,73.34 290.36,73.18 290.4,73.12 290.37,73.11 290.38,73.06 290.24,73.04 290.18,73 290.21,73.17 290.16,73.31ZM290.28,72.53 290.27,72.5 290.18,72.48 290.17,72.43 290.13,72.42 290.03,72.5 290.01,72.55 289.88,72.59 289.83,72.57 289.73,72.64 289.73,72.68 289.78,72.71 289.72,72.96 289.72,73.1 289.76,73.08 289.77,73.04 289.8,73.06 289.8,73.03 289.83,73.07 289.86,73.03 289.88,73.08 289.93,73.03 289.92,72.99 290.06,73.01 290.1,72.97 290.12,72.99 290.12,72.95 290.15,73 290.28,73.04 290.23,72.92 290.23,72.64 290.28,72.53ZM290.28,72.53 290.37,72.27 290.37,72.09 290.44,71.99 290.32,72 290.24,71.96 290.13,71.82 290.09,71.86 290.01,71.86 289.99,72.04 290.04,72.13 290.01,72.19 290.05,72.26 289.98,72.35 290.07,72.43 290.16,72.42 290.18,72.48 290.27,72.5 290.28,72.53ZM289.74,71.83 289.74,71.9 289.69,72.06 289.75,72.2 289.82,72.23 289.85,72.33 289.89,72.29 289.84,72.36 289.84,72.43 289.91,72.39 289.9,72.54 289.98,72.56 290.04,72.49 290.1,72.47 290.04,72.38 289.98,72.35 290.05,72.26 290.01,72.19 290.04,72.13 289.99,72.04 290.01,71.84 289.9,71.86 289.81,71.81 289.74,71.83ZM289.41,72.81 289.48,72.77 289.59,72.84 289.66,72.78 289.73,72.8 289.78,72.71 289.73,72.68 289.73,72.64 289.83,72.57 289.91,72.57 289.91,72.4 289.83,72.42 289.89,72.3 289.85,72.33 289.82,72.23 289.77,72.2 289.74,72.37 289.68,72.25 289.63,72.24 289.61,72.28 289.55,72.22 289.44,72.24 289.45,72.51 289.4,72.53 289.35,72.63 289.41,72.81ZM289.74,71.83 289.7,71.86 289.62,71.81 289.55,71.81 289.49,71.95 289.4,71.98 289.37,72.04 289.28,72.08 289.36,72.22 289.43,72.22 289.44,72.24 289.55,72.22 289.61,72.28 289.63,72.24 289.68,72.25 289.74,72.37 289.77,72.2 289.69,72.06 289.74,71.9 289.74,71.83ZM289.43,72.36 289.39,72.32 289.3,72.34 289.28,72.31 289.21,72.46 289.09,72.53 289.1,72.58 289.06,72.63 288.97,72.63 288.97,72.73 289.04,72.82 289.05,72.93 289.07,72.88 289.09,72.91 289.3,72.93 289.35,72.9 289.37,72.85 289.41,72.85 289.39,72.72 289.35,72.7 289.35,72.63 289.4,72.53 289.45,72.51 289.43,72.36ZM290.44,71.99 290.61,71.53 290.55,71.2 290.41,71.27 290.37,71.34 290.28,71.41 290.18,71.41 290.13,71.46 290.23,71.53 290.28,71.63 290.27,71.67 290.22,71.66 290.23,71.71 290.13,71.83 290.25,71.96 290.44,71.99ZM289.08,72.53 289,72.47 289,72.42 289.05,72.39 289,72.27 289.05,72.28 289,72.2 288.97,72.22 288.94,72.19 288.95,72.07 288.93,72.12 288.91,72.07 288.88,72.07 288.86,71.99 288.75,72.03 288.63,72.22 288.66,72.27 288.59,72.31 288.63,72.32 288.58,72.41 288.69,72.64 288.77,72.66 288.82,72.75 288.86,72.73 288.9,72.75 288.92,72.71 288.97,72.73 288.97,72.64 289.03,72.61 289.06,72.63 289.1,72.58 289.08,72.53ZM288.92,71.93 288.97,71.94 288.93,71.97 288.95,72.04 289.03,72.09 289.04,72.07 289.08,72.18 289.11,72.18 289.1,72.26 289.14,72.23 289.18,72.26 289.2,72.22 289.23,72.23 289.21,72.14 289.26,72.17 289.26,72.07 289.29,72.08 289.37,72.04 289.4,71.98 289.5,71.94 289.46,71.79 289.47,71.72 289.25,71.69 289.21,71.61 289.13,71.62 289.09,71.66 289.05,71.65 288.92,71.93ZM286.92,73.24 286.95,73.35 286.91,73.39 286.9,73.51 286.95,73.58 287.01,73.62 287.09,73.78 287.12,73.71 287.24,73.73 287.29,73.7 287.33,73.51 287.31,73.43 287.06,73.39 287.01,73.3 286.95,73.24 286.92,73.24ZM287.29,73.42 287.24,73.32 287.16,73.29 287.12,73.22 287.08,73.26 287.04,73.17 286.95,73.16 286.91,73.18 286.9,73.23 286.95,73.24 287.06,73.39 287.29,73.42ZM287.21,73.11 287.13,73.11 286.91,72.84 286.84,72.91 286.84,73.08 286.8,73.04 286.75,73.05 286.71,72.98 286.68,73.05 286.62,73.02 286.56,73.04 286.5,72.97 286.47,73.01 286.42,72.98 286.31,73.08 286.34,73.12 286.33,73.18 286.4,73.19 286.47,73.16 286.6,73.26 286.64,73.36 286.72,73.4 286.69,73.45 286.74,73.54 286.77,73.5 286.85,73.53 286.9,73.5 286.91,73.39 286.95,73.35 286.9,73.23 286.91,73.18 286.95,73.16 287.04,73.17 287.08,73.26 287.12,73.22 287.16,73.29 287.24,73.32 287.33,73.47 287.29,73.7 287.39,73.7 287.45,73.76 287.53,73.71 287.59,73.53 287.58,73.43 287.5,73.41 287.46,73.31 287.41,73.3 287.35,73.34 287.33,73.31 287.31,73.33 287.28,73.29 287.25,73.3 287.18,73.16 287.21,73.11ZM287.58,73.43 287.57,73.22 287.62,73.14 287.58,73.08 287.63,73.06 287.65,72.96 287.56,72.83 287.48,72.86 287.41,72.84 287.38,72.88 287.37,72.85 287.33,72.88 287.32,72.84 287.28,72.96 287.21,73.07 287.18,73.16 287.2,73.21 287.31,73.33 287.41,73.3 287.46,73.31 287.5,73.41 287.58,73.43ZM287.81,73.12 287.82,73.09 287.74,73.07 287.73,73.04 287.69,73.08 287.66,73.04 287.58,73.08 287.62,73.15 287.57,73.22 287.59,73.53 287.53,73.71 287.58,73.7 287.59,73.75 287.64,73.74 287.68,73.65 287.66,73.49 287.76,73.47 287.79,73.34 287.85,73.37 287.88,73.35 287.81,73.12ZM287.14,72.55 287.09,72.5 287.09,72.43 287.04,72.4 287.01,72.42 286.99,72.36 286.9,72.33 286.84,72.35 286.71,72.31 286.66,72.36 286.54,72.34 286.48,72.49 286.58,72.79 286.55,72.84 286.5,72.84 286.45,72.95 286.52,72.98 286.56,73.04 286.62,73.02 286.68,73.05 286.71,72.98 286.75,73.05 286.8,73.04 286.84,73.08 286.84,72.91 286.9,72.84 286.96,72.87 286.98,72.81 287.04,72.78 287.07,72.6 287.11,72.61 287.14,72.55ZM287.37,72.59 287.29,72.56 287.25,72.64 287.21,72.65 287.14,72.54 287.11,72.61 287.07,72.6 287.04,72.78 286.96,72.84 286.98,72.95 287.14,73.11 287.16,73.09 287.21,73.11 287.21,73.06 287.28,72.96 287.36,72.75 287.37,72.59ZM287.37,72.59 287.33,72.88 287.35,72.85 287.38,72.88 287.41,72.84 287.48,72.86 287.56,72.83 287.65,72.97 287.63,73.06 287.66,73.04 287.69,73.08 287.73,73.04 287.74,73.07 287.82,73.09 287.81,73.12 287.89,73.04 288.03,73.02 287.95,72.67 287.86,72.69 287.82,72.5 287.8,72.53 287.67,72.54 287.64,72.58 287.63,72.52 287.57,72.51 287.53,72.6 287.4,72.56 287.37,72.59ZM287.06,74.13 287.07,74.07 287.12,74.02 287.07,74.03 287.12,74 287.1,73.92 287.11,73.81 287,73.6 286.95,73.58 286.9,73.51 286.85,73.53 286.77,73.5 286.74,73.54 286.7,73.51 286.66,73.58 286.59,73.57 286.58,73.53 286.53,73.51 286.49,73.59 286.55,73.58 286.58,73.72 286.56,73.78 286.5,73.79 286.48,73.98 286.41,74.08 286.42,74.14 286.46,74.12 286.49,74.16 286.46,74.25 286.48,74.38 286.54,74.4 286.58,74.56 286.62,74.55 286.64,74.45 286.71,74.42 286.68,74.38 286.8,74.41 286.81,74.21 286.84,74.2 286.86,74.13 287.02,74.25 287.06,74.13ZM287.65,73.71 287.63,73.75 287.59,73.75 287.58,73.7 287.45,73.76 287.39,73.7 287.36,73.72 287.28,73.69 287.24,73.73 287.13,73.71 287.11,73.73 287.1,73.92 287.12,74 287.07,74.03 287.12,74.02 287.07,74.07 287.07,74.18 287.14,74.21 287.13,74.27 287.15,74.25 287.21,74.31 287.28,74.24 287.34,74.22 287.31,74.37 287.41,74.46 287.61,74.37 287.67,74.39 287.7,74.35 287.66,74.29 287.71,74.05 287.78,73.97 287.7,73.86 287.7,73.74 287.65,73.71Z","polys":[["cn/shaanxi/xian/xincheng","M288.953,73.511 288.948,73.56 288.972,73.56 288.972,73.548 288.999,73.547 288.997,73.572 289.031,73.599 289.031,73.572 289.018,73.556 289.027,73.551 289.023,73.516 288.98,73.505 288.953,73.511Z",288.9917,73.5415,288.9476,73.5047,289.031,73.5992],["cn/shaanxi/xian/beilin","M289.006,73.585 289.006,73.572 288.997,73.572 289.002,73.55 288.972,73.548 288.972,73.56 288.937,73.561 288.936,73.573 288.915,73.577 288.909,73.59 288.93,73.603 288.954,73.603 288.957,73.597 288.965,73.603 289.006,73.585Z",288.9609,73.5785,288.9095,73.5479,289.0063,73.6034],["cn/shaanxi/xian/lianhu","M288.953,73.511 288.855,73.511 288.855,73.571 288.882,73.571 288.888,73.581 288.89,73.571 288.909,73.59 288.91,73.581 288.948,73.56 288.953,73.511Z",288.9012,73.5434,288.8546,73.5109,288.9534,73.5897],["cn/shaanxi/xian/baqiao","M289.031,73.572 289.048,73.572 289.048,73.647 289.068,73.696 289.086,73.677 289.083,73.66 289.1,73.664 289.115,73.683 289.137,73.678 289.163,73.687 289.169,73.671 289.183,73.665 289.165,73.648 289.187,73.633 289.154,73.606 289.152,73.569 289.191,73.522 289.202,73.517 289.211,73.528 289.222,73.509 289.277,73.471 289.274,73.462 289.255,73.475 289.252,73.466 289.236,73.47 289.216,73.494 289.197,73.491 289.196,73.505 289.187,73.494 289.138,73.482 289.133,73.465 289.141,73.448 289.131,73.437 289.103,73.434 289.11,73.399 289.099,73.378 289.119,73.36 289.132,73.319 289.123,73.304 289.086,73.301 289.068,73.272 289.026,73.297 289.013,73.325 289.013,73.438 289.044,73.467 289.04,73.482 288.996,73.509 289.003,73.517 289.023,73.516 289.027,73.551 289.018,73.556 289.031,73.572Z",289.0937,73.4941,288.9958,73.2725,289.2774,73.6956],["cn/shaanxi/xian/weiyang","M288.996,73.509 289.04,73.482 289.044,73.467 289.011,73.43 289.013,73.325 289.026,73.297 289.001,73.293 288.93,73.346 288.91,73.344 288.893,73.366 288.86,73.369 288.833,73.4 288.812,73.401 288.79,73.486 288.804,73.534 288.817,73.536 288.811,73.576 288.827,73.578 288.855,73.567 288.855,73.511 288.996,73.509Z",288.915,73.4359,288.7904,73.293,289.0443,73.578],["cn/shaanxi/xian/yanta","M288.909,73.59 288.89,73.571 288.888,73.581 288.882,73.571 288.855,73.567 288.831,73.578 288.811,73.576 288.818,73.631 288.833,73.633 288.826,73.656 288.841,73.657 288.849,73.676 288.88,73.681 288.883,73.701 288.927,73.689 288.928,73.68 288.953,73.687 288.96,73.674 288.987,73.694 289.056,73.67 289.047,73.64 289.048,73.572 289.031,73.572 289.031,73.599 289.016,73.584 288.996,73.585 288.965,73.603 288.957,73.597 288.954,73.603 288.93,73.603 288.909,73.59Z",288.9331,73.6327,288.811,73.567,289.0564,73.7008],["cn/shaanxi/xian/yanliang","M289.427,72.974 289.423,72.939 289.431,72.926 289.421,72.898 289.431,72.886 289.411,72.845 289.365,72.85 289.346,72.906 289.299,72.927 289.287,72.927 289.277,72.911 289.263,72.918 289.254,72.91 289.244,72.927 289.212,72.921 289.207,72.908 289.181,72.91 289.156,72.978 289.156,72.99 289.172,72.991 289.194,73.023 289.212,73.067 289.228,73.075 289.298,73.069 289.35,73.047 289.353,73.056 289.368,73.03 289.358,73.028 289.362,72.994 289.427,72.974Z",289.2977,72.9701,289.1555,72.845,289.4308,73.0747],["cn/shaanxi/xian/lintong","M289.427,72.974 289.362,72.994 289.358,73.028 289.368,73.03 289.353,73.056 289.35,73.047 289.27,73.072 289.228,73.075 289.212,73.067 289.172,72.991 289.139,72.998 289.139,73.073 289.131,73.085 289.141,73.119 289.161,73.144 289.177,73.293 289.171,73.305 289.157,73.293 289.126,73.325 289.119,73.36 289.099,73.378 289.11,73.399 289.103,73.434 289.131,73.437 289.141,73.448 289.134,73.473 289.147,73.488 289.176,73.49 289.196,73.505 289.197,73.491 289.216,73.494 289.236,73.47 289.252,73.466 289.255,73.475 289.274,73.462 289.297,73.517 289.346,73.521 289.359,73.534 289.39,73.448 289.41,73.461 289.423,73.49 289.451,73.47 289.464,73.366 289.446,73.356 289.443,73.331 289.425,73.32 289.413,73.262 289.395,73.255 289.389,73.237 289.4,73.205 289.411,73.2 289.396,73.192 289.395,73.152 289.418,73.15 289.429,73.131 289.45,73.125 289.427,72.974Z",289.2881,73.2684,289.099,72.9735,289.4638,73.5344],["cn/shaanxi/xian/changan","M288.811,73.576 288.817,73.536 288.806,73.536 288.793,73.509 288.75,73.506 288.748,73.535 288.736,73.523 288.725,73.535 288.701,73.539 288.702,73.568 288.692,73.569 288.687,73.592 288.67,73.583 288.654,73.55 288.642,73.555 288.663,73.598 288.687,73.597 288.666,73.627 288.682,73.683 288.714,73.702 288.716,73.75 288.729,73.754 288.737,73.773 288.756,73.773 288.762,73.793 288.74,73.818 288.747,73.827 288.743,73.865 288.761,73.886 288.773,74.036 288.763,74.071 288.749,74.085 288.722,74.074 288.727,74.089 288.754,74.098 288.745,74.099 288.75,74.118 288.721,74.145 288.698,74.198 288.741,74.178 288.756,74.182 288.756,74.221 288.779,74.242 288.782,74.229 288.795,74.229 288.806,74.214 288.814,74.22 288.83,74.209 288.843,74.217 288.854,74.2 288.873,74.205 288.906,74.178 288.917,74.139 288.944,74.141 288.964,74.126 288.978,74.13 289.008,74.116 289.052,74.057 289.071,74.082 289.108,74.08 289.117,74.092 289.121,74.126 289.219,74.139 289.232,74.124 289.225,74.094 289.208,74.082 289.215,74.004 289.179,73.948 289.167,73.874 289.13,73.806 289.143,73.796 289.172,73.813 289.21,73.791 289.207,73.77 289.167,73.737 289.178,73.711 289.168,73.691 289.137,73.678 289.115,73.683 289.1,73.664 289.083,73.66 289.086,73.677 289.073,73.695 289.052,73.667 289.031,73.684 289.01,73.681 288.995,73.692 288.963,73.673 288.953,73.687 288.928,73.68 288.927,73.689 288.883,73.701 288.88,73.681 288.849,73.676 288.841,73.657 288.826,73.656 288.833,73.633 288.818,73.631 288.811,73.576ZM289.174,74.227 289.153,74.225 289.147,74.24 289.154,74.253 289.174,74.227Z",288.9347,73.8905,288.642,73.5056,289.2315,74.2525],["cn/shaanxi/xian/huyi","M288.511,73.611 288.507,73.627 288.517,73.661 288.495,73.658 288.485,73.668 288.482,73.719 288.456,73.809 288.464,73.877 288.453,73.889 288.451,73.929 288.429,73.981 288.428,74.026 288.439,74.039 288.443,74.076 288.425,74.104 288.414,74.153 288.384,74.196 288.371,74.25 288.405,74.294 288.466,74.239 288.484,74.233 288.545,74.257 288.56,74.291 288.584,74.292 288.585,74.269 288.603,74.252 288.618,74.201 288.65,74.178 288.699,74.193 288.733,74.126 288.75,74.118 288.745,74.099 288.754,74.098 288.727,74.089 288.722,74.074 288.749,74.085 288.763,74.071 288.773,74.036 288.761,73.886 288.743,73.865 288.747,73.827 288.74,73.818 288.762,73.793 288.756,73.773 288.737,73.773 288.729,73.754 288.716,73.75 288.714,73.702 288.68,73.679 288.666,73.627 288.687,73.597 288.663,73.598 288.642,73.555 288.619,73.562 288.593,73.59 288.564,73.604 288.544,73.597 288.511,73.611Z",288.5856,73.9467,288.3706,73.5554,288.7731,74.2937],["cn/shaanxi/xian/lantian","M289.451,73.47 289.423,73.49 289.41,73.461 289.39,73.448 289.359,73.534 289.346,73.521 289.297,73.517 289.274,73.476 289.222,73.509 289.211,73.528 289.202,73.517 289.174,73.539 289.15,73.578 289.156,73.609 289.187,73.633 289.165,73.648 289.183,73.665 289.169,73.671 289.163,73.687 289.178,73.711 289.167,73.737 289.207,73.77 289.212,73.786 289.172,73.813 289.143,73.796 289.13,73.806 289.167,73.874 289.179,73.948 289.215,74.004 289.208,74.082 289.225,74.094 289.232,74.124 289.279,74.129 289.3,74.156 289.317,74.159 289.356,74.139 289.401,74.173 289.449,74.182 289.47,74.163 289.509,74.168 289.514,74.156 289.536,74.149 289.54,74.128 289.563,74.103 289.594,74.095 289.604,74.031 289.533,73.972 289.546,73.904 289.561,73.894 289.555,73.868 289.567,73.848 289.584,73.837 289.634,73.832 289.659,73.788 289.673,73.796 289.699,73.775 289.706,73.79 289.736,73.801 289.742,73.763 289.759,73.751 289.781,73.707 289.794,73.706 289.79,73.729 289.805,73.717 289.816,73.725 289.822,73.713 289.811,73.698 289.799,73.706 289.778,73.672 289.745,73.666 289.761,73.631 289.742,73.625 289.73,73.594 289.694,73.585 289.669,73.591 289.655,73.578 289.635,73.591 289.576,73.555 289.525,73.566 289.496,73.542 289.478,73.508 289.456,73.503 289.451,73.47Z",289.4169,73.8035,289.1304,73.4477,289.8222,74.1822],["cn/shaanxi/xian/zhouzhi","M288.511,73.611 288.472,73.639 288.454,73.634 288.426,73.647 288.383,73.635 288.335,73.655 288.291,73.633 288.265,73.649 288.238,73.648 288.183,73.61 288.137,73.621 288.087,73.602 288.028,73.606 288.035,73.631 288.025,73.677 287.998,73.726 288.001,73.795 287.972,73.832 287.97,73.857 287.943,73.881 287.95,73.965 287.921,73.967 287.902,73.944 287.847,73.98 287.81,73.951 287.784,73.972 287.77,74.014 287.714,74.051 287.705,74.185 287.697,74.213 287.679,74.227 287.685,74.254 287.664,74.287 287.688,74.321 287.696,74.352 287.719,74.349 287.737,74.361 287.766,74.357 287.804,74.374 287.813,74.369 287.833,74.393 287.854,74.396 287.902,74.314 287.921,74.339 287.932,74.341 287.953,74.32 287.966,74.336 288.008,74.344 288.057,74.373 288.083,74.35 288.114,74.369 288.132,74.355 288.149,74.369 288.18,74.37 288.192,74.35 288.211,74.356 288.217,74.344 288.24,74.345 288.259,74.306 288.283,74.289 288.311,74.293 288.344,74.261 288.346,74.248 288.371,74.25 288.384,74.196 288.414,74.153 288.425,74.104 288.443,74.076 288.439,74.039 288.428,74.026 288.429,73.981 288.451,73.929 288.453,73.889 288.464,73.877 288.456,73.809 288.482,73.719 288.485,73.668 288.495,73.658 288.517,73.661 288.507,73.627 288.511,73.611Z",288.114,74.0183,287.6638,73.602,288.5171,74.396],["cn/shaanxi/xian/yangling","M288.053,73.465 288.031,73.478 288.022,73.468 288.009,73.475 287.998,73.45 287.988,73.48 287.97,73.466 287.954,73.468 287.946,73.493 287.951,73.518 287.978,73.527 287.974,73.546 287.998,73.557 287.99,73.565 287.99,73.615 288.061,73.602 288.111,73.61 288.121,73.573 288.139,73.562 288.126,73.541 288.126,73.509 288.099,73.484 288.08,73.486 288.069,73.497 288.053,73.465Z",288.0443,73.5371,287.946,73.4501,288.1387,73.6152],["cn/shaanxi/xian/weicheng","M288.812,73.401 288.833,73.4 288.86,73.369 288.893,73.366 288.91,73.344 288.935,73.342 288.961,73.315 288.956,73.288 288.926,73.288 288.91,73.261 288.889,73.252 288.887,73.264 288.873,73.268 288.864,73.25 288.855,73.252 288.841,73.237 288.801,73.234 288.797,73.223 288.768,73.245 288.717,73.24 288.699,73.227 288.691,73.241 288.673,73.243 288.674,73.253 288.663,73.256 288.68,73.262 288.709,73.304 288.698,73.339 288.68,73.35 288.681,73.415 288.709,73.424 288.725,73.46 288.77,73.421 288.812,73.401Z",288.795,73.3254,288.6633,73.2225,288.961,73.4596],["cn/shaanxi/xian/sanyuan","M288.956,73.105 289.046,73.067 289.091,73.072 289.109,73.089 289.131,73.085 289.139,73.073 289.139,72.998 289.156,72.99 289.178,72.905 289.099,72.909 289.074,72.884 289.046,72.928 289.029,72.901 289.031,72.867 289.043,72.854 289.04,72.811 289.015,72.787 288.987,72.732 288.918,72.709 288.913,72.723 288.899,72.726 288.902,72.746 288.856,72.728 288.827,72.749 288.821,72.765 288.781,72.776 288.783,72.839 288.799,72.868 288.852,72.885 288.861,72.91 288.87,72.901 288.894,72.908 288.895,72.888 288.914,72.903 288.917,72.956 288.887,72.964 288.875,73.025 288.896,73.067 288.906,73.071 288.905,73.09 288.912,73.078 288.94,73.077 288.956,73.105Z",288.9737,72.9126,288.7815,72.7094,289.1777,73.1046],["cn/shaanxi/xian/jingyang","M288.956,73.105 288.94,73.077 288.912,73.078 288.905,73.09 288.906,73.071 288.896,73.067 288.875,73.025 288.887,72.964 288.917,72.956 288.914,72.903 288.897,72.888 288.894,72.908 288.87,72.901 288.861,72.91 288.844,72.879 288.816,72.875 288.788,72.857 288.759,72.879 288.73,72.87 288.691,72.885 288.639,72.88 288.625,72.868 288.612,72.876 288.594,72.862 288.54,72.865 288.525,72.854 288.502,72.866 288.514,72.919 288.522,72.906 288.538,72.915 288.538,72.935 288.56,72.92 288.559,72.94 288.584,72.941 288.576,72.948 288.585,72.96 288.576,72.963 288.58,72.982 288.602,73.009 288.604,73.034 288.628,73.054 288.648,73.09 288.685,73.09 288.695,73.174 288.679,73.203 288.688,73.203 288.699,73.227 288.717,73.24 288.768,73.245 288.797,73.223 288.801,73.234 288.841,73.237 288.855,73.252 288.864,73.25 288.873,73.268 288.887,73.264 288.889,73.252 288.908,73.26 288.926,73.288 288.956,73.288 288.965,73.279 288.974,73.288 288.974,73.143 288.964,73.136 288.956,73.105Z",288.7732,73.0519,288.5016,72.854,288.9741,73.2884],["cn/shaanxi/xian/qianxian","M288.306,72.861 288.276,72.832 288.278,72.848 288.259,72.846 288.211,72.896 288.224,72.942 288.18,72.964 288.152,72.963 288.144,72.976 288.129,72.975 288.115,72.954 288.101,72.976 288.097,72.942 288.087,72.954 288.046,72.929 288.022,72.941 288.024,73.004 288.045,73.036 288.064,73.047 288.074,73.025 288.099,73.022 288.105,73.01 288.131,73.067 288.157,73.089 288.149,73.114 288.131,73.118 288.138,73.152 288.127,73.158 288.084,73.128 288.083,73.139 288.071,73.133 288.07,73.109 288.062,73.107 288.054,73.144 288.018,73.22 288.011,73.295 288.044,73.318 288.054,73.3 288.075,73.301 288.086,73.313 288.091,73.297 288.102,73.307 288.114,73.291 288.102,73.329 288.105,73.351 288.124,73.371 288.116,73.389 288.164,73.396 288.165,73.423 288.189,73.424 288.187,73.407 288.197,73.4 288.205,73.408 288.2,73.428 288.21,73.43 288.218,73.406 288.234,73.397 288.268,73.416 288.307,73.401 288.326,73.418 288.308,73.414 288.308,73.432 288.327,73.429 288.369,73.461 288.369,73.409 288.383,73.386 288.382,73.325 288.394,73.315 288.373,73.285 288.394,73.278 288.405,73.236 288.395,73.208 288.406,73.185 288.402,73.161 288.383,73.166 288.357,73.15 288.349,73.096 288.333,73.079 288.336,72.979 288.345,72.975 288.333,72.949 288.34,72.938 288.334,72.923 288.314,72.921 288.306,72.861Z",288.2219,73.1707,288.0109,72.8316,288.406,73.4613],["cn/shaanxi/xian/liquan","M288.57,73.301 288.592,73.307 288.604,73.324 288.62,73.313 288.602,73.292 288.619,73.276 288.612,73.246 288.618,73.228 288.644,73.225 288.653,73.26 288.674,73.253 288.673,73.243 288.691,73.241 288.699,73.227 288.695,73.21 288.678,73.197 288.695,73.174 288.685,73.09 288.648,73.09 288.628,73.054 288.604,73.034 288.602,73.009 288.576,72.972 288.584,72.941 288.559,72.94 288.56,72.92 288.538,72.935 288.538,72.915 288.522,72.906 288.519,72.918 288.512,72.916 288.5,72.871 288.511,72.847 288.489,72.816 288.491,72.795 288.462,72.807 288.474,72.771 288.466,72.77 288.463,72.787 288.446,72.8 288.459,72.782 288.454,72.761 288.448,72.776 288.409,72.772 288.413,72.754 288.398,72.729 288.384,72.74 288.357,72.707 288.318,72.744 288.3,72.824 288.301,72.843 288.31,72.851 288.314,72.921 288.334,72.923 288.34,72.938 288.333,72.949 288.345,72.975 288.336,72.979 288.333,73.079 288.349,73.096 288.357,73.15 288.383,73.166 288.402,73.161 288.406,73.185 288.395,73.208 288.405,73.236 288.394,73.278 288.373,73.285 288.394,73.315 288.382,73.325 288.383,73.386 288.369,73.409 288.375,73.43 288.392,73.426 288.411,73.384 288.448,73.37 288.455,73.392 288.491,73.374 288.494,73.356 288.508,73.351 288.505,73.298 288.55,73.283 288.57,73.301Z",288.4751,73.0682,288.2995,72.7075,288.699,73.4299],["cn/shaanxi/xian/xingping","M288.57,73.301 288.55,73.283 288.505,73.298 288.508,73.351 288.494,73.356 288.491,73.374 288.455,73.392 288.448,73.37 288.411,73.384 288.392,73.426 288.375,73.43 288.369,73.461 288.329,73.431 288.308,73.533 288.311,73.574 288.302,73.586 288.314,73.599 288.312,73.64 288.329,73.654 288.352,73.653 288.383,73.635 288.426,73.647 288.454,73.634 288.472,73.639 288.53,73.6 288.564,73.604 288.593,73.59 288.626,73.56 288.614,73.519 288.619,73.494 288.603,73.488 288.602,73.473 288.624,73.439 288.581,73.386 288.568,73.332 288.57,73.301Z",288.4689,73.4977,288.3024,73.2834,288.6257,73.6539],["cn/shaanxi/xian/huazhou","M290.007,73.399 289.99,73.398 289.968,73.379 289.919,73.382 289.916,73.359 289.951,73.316 289.945,73.298 289.967,73.285 289.946,73.262 289.916,73.271 289.906,73.253 289.897,73.127 289.905,73.116 289.901,73.064 289.911,73.04 289.888,73.045 289.877,73.075 289.856,73.029 289.841,73.034 289.831,73.065 289.798,73.028 289.797,73.058 289.785,73.036 289.764,73.038 289.765,73.076 289.727,73.099 289.716,73.077 289.707,73.089 289.68,73.087 289.684,73.073 289.673,73.077 289.669,73.092 289.653,73.087 289.636,73.158 289.642,73.208 289.616,73.251 289.607,73.344 289.611,73.386 289.643,73.459 289.629,73.486 289.634,73.492 289.644,73.47 289.649,73.493 289.673,73.508 289.675,73.544 289.691,73.584 289.731,73.594 289.74,73.622 289.755,73.63 289.742,73.592 289.757,73.57 289.772,73.568 289.802,73.612 289.793,73.549 289.83,73.518 289.855,73.551 289.874,73.543 289.884,73.578 289.92,73.603 289.956,73.583 289.949,73.619 289.973,73.632 290.014,73.597 290.02,73.602 290.025,73.589 290.016,73.583 290.009,73.491 290.031,73.497 290.041,73.487 290.041,73.464 290.007,73.399Z",289.8034,73.3421,289.6071,73.0278,290.0407,73.632],["cn/shaanxi/xian/huayin","M290.182,72.996 290.15,72.997 290.122,72.954 290.113,72.963 290.116,72.988 290.103,72.97 290.098,72.995 290.083,72.993 290.058,73.011 290.038,72.994 290.029,72.994 290.011,73.019 289.987,73.001 289.962,73.014 289.938,72.994 289.919,72.997 289.932,73.02 289.901,73.064 289.902,73.229 289.916,73.271 289.946,73.262 289.967,73.285 289.945,73.298 289.951,73.316 289.916,73.359 289.921,73.385 289.968,73.379 289.99,73.398 290.007,73.399 290.023,73.384 290.037,73.385 290.058,73.357 290.06,73.332 290.075,73.332 290.103,73.309 290.165,73.307 290.182,73.283 290.198,73.253 290.186,73.237 290.19,73.213 290.209,73.171 290.207,73.113 290.189,73.075 290.2,73.049 290.193,73.041 290.192,73.049 290.182,73.045 290.182,72.996Z",290.048,73.1706,289.9007,72.9538,290.2092,73.3986],["cn/shaanxi/xian/wangyi","M289.138,72.482 289.11,72.474 289.108,72.465 289.132,72.445 289.121,72.423 289.099,72.411 289.116,72.381 289.125,72.392 289.149,72.386 289.145,72.332 289.118,72.324 289.087,72.352 289.05,72.272 289.041,72.213 289.028,72.22 289.023,72.191 288.986,72.187 288.972,72.173 288.964,72.19 288.953,72.191 288.963,72.218 288.972,72.219 288.976,72.202 288.991,72.196 289.032,72.238 289.047,72.28 289.032,72.296 289.014,72.272 289.002,72.272 289.015,72.31 289.032,72.312 289.053,72.388 289.048,72.405 289.017,72.408 289.002,72.42 289.013,72.458 289.002,72.466 289.006,72.477 289.018,72.495 289.034,72.491 289.041,72.509 289.069,72.512 289.084,72.526 289.094,72.525 289.107,72.505 289.127,72.503 289.138,72.482Z",289.0667,72.391,288.9528,72.1731,289.1487,72.5262],["cn/shaanxi/xian/yintai","M288.923,71.928 288.898,71.947 288.871,71.95 288.874,71.981 288.857,71.999 288.864,72.028 288.89,72.038 288.879,72.071 288.897,72.089 288.906,72.069 288.926,72.117 288.929,72.07 288.944,72.061 288.952,72.067 288.959,72.127 288.939,72.165 288.94,72.185 288.964,72.19 288.974,72.173 288.986,72.187 289.023,72.191 289.028,72.22 289.041,72.213 289.05,72.272 289.08,72.345 289.089,72.352 289.118,72.324 289.145,72.332 289.149,72.386 289.125,72.392 289.116,72.381 289.099,72.411 289.121,72.423 289.132,72.445 289.108,72.465 289.11,72.474 289.146,72.477 289.166,72.489 289.177,72.462 289.213,72.459 289.211,72.415 289.224,72.394 289.262,72.39 289.284,72.337 289.277,72.312 289.291,72.318 289.298,72.338 289.357,72.315 289.375,72.324 289.385,72.317 289.408,72.329 289.414,72.357 289.428,72.362 289.444,72.333 289.445,72.245 289.434,72.239 289.437,72.222 289.428,72.216 289.407,72.231 289.382,72.233 289.362,72.222 289.344,72.184 289.319,72.169 289.304,72.1 289.284,72.094 289.268,72.065 289.26,72.073 289.268,72.099 289.258,72.174 289.242,72.168 289.235,72.143 289.23,72.161 289.21,72.144 289.229,72.235 289.2,72.223 289.18,72.259 289.136,72.233 289.128,72.259 289.104,72.264 289.097,72.227 289.107,72.176 289.09,72.189 289.078,72.181 289.073,72.15 289.056,72.139 289.058,72.117 289.039,72.074 289.026,72.093 288.998,72.072 288.991,72.045 288.977,72.052 288.947,72.039 288.931,71.973 288.968,71.944 288.937,71.94 288.923,71.928Z",289.1008,72.2993,288.8573,71.9278,289.4448,72.4889],["cn/shaanxi/xian/fufeng","M287.99,73.615 287.99,73.565 287.998,73.557 287.974,73.546 287.978,73.527 287.951,73.518 287.946,73.493 287.954,73.467 287.97,73.466 287.988,73.48 287.998,73.45 288.009,73.475 288.022,73.468 288.027,73.478 288.053,73.462 288.051,73.436 288.029,73.395 288.03,73.372 288.042,73.367 288.031,73.36 288.025,73.321 288.012,73.301 288.018,73.235 287.998,73.223 287.994,73.209 288.005,73.197 288.01,73.153 287.98,73.092 287.996,73.038 287.974,73.034 287.971,73.01 287.953,73.039 287.92,73.031 287.887,73.043 287.845,73.106 287.813,73.121 287.81,73.141 287.836,73.205 287.834,73.179 287.848,73.199 287.854,73.239 287.844,73.257 287.881,73.319 287.88,73.34 287.846,73.367 287.826,73.342 287.79,73.345 287.789,73.364 287.769,73.371 287.772,73.399 287.756,73.455 287.766,73.486 287.805,73.497 287.815,73.509 287.849,73.511 287.865,73.607 287.885,73.602 287.893,73.62 287.917,73.627 287.99,73.615Z",287.9147,73.3334,287.7556,73.0101,288.0531,73.6275],["cn/shaanxi/xian/meixian","M287.783,73.974 287.81,73.951 287.85,73.98 287.878,73.953 287.902,73.944 287.921,73.967 287.95,73.965 287.943,73.881 287.97,73.857 287.972,73.832 288.001,73.795 287.998,73.726 288.023,73.682 288.035,73.631 288.028,73.606 287.962,73.622 287.9,73.624 287.885,73.602 287.863,73.605 287.849,73.511 287.815,73.509 287.756,73.473 287.746,73.486 287.723,73.465 287.721,73.473 287.689,73.469 287.682,73.494 287.663,73.494 287.657,73.512 287.68,73.624 287.648,73.714 287.671,73.723 287.691,73.746 287.703,73.745 287.707,73.771 287.694,73.833 287.7,73.86 287.743,73.951 287.783,73.974Z",287.8261,73.7294,287.6481,73.4655,288.0351,73.9802]],"marks":[["cn/shaanxi/xian/xixian",288.8106,73.4388]]},"cn/shandong/qd":{"vb":[298.7523,69.1939,3.0144,2.512],"bg":"","polys":[["cn/shandong/qd/shinan","M300.42,70.851 300.374,70.857 300.364,70.885 300.333,70.877 300.319,70.882 300.305,70.87 300.291,70.895 300.289,70.922 300.297,70.922 300.295,70.911 300.313,70.91 300.315,70.898 300.324,70.897 300.325,70.91 300.343,70.909 300.34,70.924 300.358,70.914 300.368,70.923 300.37,70.907 300.385,70.898 300.388,70.909 300.397,70.911 300.427,70.902 300.414,70.875 300.422,70.871 300.42,70.851Z",300.3645,70.8888,300.2886,70.8514,300.4267,70.9235],["cn/shandong/qd/shibei","M300.42,70.851 300.434,70.842 300.411,70.797 300.42,70.787 300.404,70.779 300.394,70.757 300.371,70.76 300.352,70.748 300.305,70.87 300.319,70.882 300.333,70.877 300.364,70.885 300.374,70.857 300.42,70.851Z",300.3669,70.8205,300.305,70.748,300.4343,70.8848],["cn/shandong/qd/huangdao","M299.717,70.924 299.681,70.968 299.701,71.099 299.716,71.099 299.734,71.145 299.737,71.188 299.722,71.185 299.718,71.203 299.704,71.187 299.687,71.19 299.676,71.219 299.65,71.215 299.612,71.263 299.609,71.283 299.618,71.297 299.612,71.316 299.596,71.32 299.592,71.351 299.626,71.391 299.625,71.411 299.577,71.411 299.545,71.39 299.527,71.395 299.522,71.383 299.515,71.433 299.528,71.468 299.518,71.555 299.537,71.569 299.538,71.593 299.557,71.589 299.578,71.598 299.575,71.589 299.592,71.576 299.601,71.592 299.609,71.589 299.619,71.567 299.651,71.594 299.678,71.594 299.73,71.549 299.751,71.551 299.753,71.594 299.762,71.61 299.78,71.6 299.786,71.613 299.795,71.611 299.801,71.604 299.793,71.587 299.803,71.564 299.793,71.555 299.824,71.509 299.831,71.55 299.845,71.543 299.868,71.564 299.878,71.561 299.902,71.529 299.923,71.525 299.928,71.503 299.912,71.488 299.911,71.468 299.924,71.435 299.953,71.41 299.949,71.385 299.93,71.387 299.921,71.374 299.925,71.343 299.937,71.336 299.96,71.342 299.968,71.37 299.978,71.371 299.986,71.386 299.981,71.407 300.001,71.4 300.011,71.41 300.049,71.308 300.033,71.257 300.071,71.161 300.112,71.156 300.125,71.124 300.143,71.12 300.138,71.107 300.148,71.122 300.157,71.12 300.179,71.08 300.208,71.064 300.211,71.077 300.194,71.084 300.168,71.145 300.185,71.152 300.202,71.146 300.204,71.118 300.238,71.065 300.262,71.037 300.305,71.028 300.317,70.983 300.31,70.965 300.285,70.962 300.275,70.979 300.279,70.991 300.259,70.988 300.25,71.016 300.249,70.998 300.266,70.965 300.257,70.949 300.199,70.992 300.235,70.941 300.231,70.919 300.241,70.915 300.241,70.897 300.182,70.888 300.152,70.845 300.117,70.834 300.109,70.797 300.071,70.779 300.028,70.781 300.019,70.771 300.008,70.788 300.01,70.817 300,70.822 300.012,70.849 300,70.862 299.979,70.853 299.986,70.867 299.975,70.891 299.97,70.878 299.875,70.92 299.865,70.9 299.852,70.899 299.821,70.912 299.814,70.946 299.788,70.939 299.781,70.969 299.773,70.971 299.763,70.97 299.756,70.954 299.743,70.957 299.717,70.924ZM299.927,71.534 299.93,71.543 299.935,71.522 299.927,71.534ZM299.735,71.584 299.742,71.601 299.739,71.578 299.735,71.584ZM300.159,71.333 300.159,71.363 300.173,71.368 300.188,71.358 300.193,71.345 300.181,71.298 300.159,71.333Z",299.8833,71.1944,299.5148,70.7708,300.3165,71.6129],["cn/shandong/qd/laoshan","M300.484,70.667 300.511,70.677 300.503,70.721 300.483,70.752 300.453,70.773 300.43,70.773 300.411,70.797 300.434,70.842 300.42,70.846 300.422,70.871 300.414,70.875 300.432,70.909 300.433,70.893 300.48,70.85 300.498,70.858 300.548,70.849 300.552,70.821 300.567,70.829 300.577,70.816 300.579,70.832 300.6,70.835 300.616,70.808 300.643,70.816 300.673,70.794 300.696,70.803 300.72,70.787 300.718,70.777 300.705,70.779 300.698,70.758 300.709,70.744 300.697,70.737 300.697,70.684 300.682,70.634 300.69,70.612 300.686,70.573 300.66,70.579 300.655,70.572 300.666,70.528 300.66,70.512 300.637,70.511 300.634,70.483 300.625,70.481 300.619,70.51 300.571,70.502 300.58,70.559 300.573,70.589 300.563,70.606 300.509,70.612 300.484,70.667ZM300.584,70.844 300.58,70.851 300.595,70.852 300.59,70.84 300.584,70.844ZM300.877,71.143 300.875,71.151 300.889,71.138 300.877,71.143ZM300.775,70.634 300.768,70.645 300.777,70.657 300.775,70.634Z",300.58,70.7062,300.411,70.4809,300.8888,71.1509],["cn/shandong/qd/licang","M300.343,70.678 300.359,70.69 300.369,70.715 300.352,70.748 300.371,70.76 300.394,70.757 300.404,70.779 300.42,70.787 300.43,70.773 300.453,70.773 300.483,70.752 300.503,70.721 300.511,70.677 300.484,70.667 300.465,70.689 300.454,70.69 300.443,70.678 300.426,70.684 300.426,70.662 300.41,70.643 300.391,70.644 300.385,70.633 300.369,70.64 300.365,70.655 300.349,70.654 300.343,70.678Z",300.422,70.7115,300.3434,70.6333,300.5113,70.7872],["cn/shandong/qd/chengyang","M300.571,70.502 300.547,70.483 300.544,70.507 300.519,70.485 300.508,70.489 300.509,70.5 300.478,70.506 300.463,70.474 300.447,70.489 300.419,70.479 300.417,70.464 300.396,70.446 300.395,70.465 300.406,70.471 300.399,70.493 300.36,70.527 300.359,70.511 300.341,70.499 300.341,70.48 300.303,70.478 300.304,70.492 300.296,70.49 300.278,70.459 300.26,70.456 300.25,70.442 300.256,70.442 300.252,70.409 300.224,70.406 300.224,70.395 300.215,70.402 300.221,70.445 300.212,70.484 300.204,70.483 300.165,70.554 300.151,70.554 300.143,70.571 300.116,70.586 300.126,70.594 300.121,70.61 300.114,70.604 300.108,70.611 300.115,70.654 300.107,70.655 300.125,70.663 300.117,70.684 300.135,70.69 300.118,70.704 300.14,70.73 300.182,70.684 300.217,70.673 300.229,70.708 300.245,70.691 300.261,70.692 300.263,70.716 300.278,70.712 300.285,70.72 300.314,70.707 300.294,70.673 300.297,70.652 300.32,70.642 300.343,70.678 300.349,70.654 300.365,70.655 300.369,70.64 300.385,70.633 300.391,70.644 300.41,70.643 300.426,70.662 300.426,70.684 300.443,70.678 300.454,70.69 300.465,70.689 300.484,70.667 300.509,70.612 300.563,70.606 300.573,70.589 300.58,70.559 300.571,70.502Z",300.3298,70.5795,300.1072,70.3952,300.5803,70.7296],["cn/shandong/qd/jimo","M300.656,70.509 300.667,70.494 300.692,70.504 300.738,70.507 300.744,70.501 300.727,70.454 300.696,70.43 300.694,70.409 300.726,70.374 300.732,70.349 300.76,70.343 300.759,70.302 300.828,70.296 300.841,70.302 300.838,70.34 300.862,70.366 300.849,70.39 300.855,70.421 300.874,70.434 300.872,70.443 300.896,70.43 300.892,70.41 300.903,70.385 300.918,70.367 300.928,70.379 300.936,70.367 300.919,70.357 300.909,70.32 300.932,70.312 300.938,70.323 300.947,70.321 300.969,70.284 300.955,70.262 300.954,70.235 300.984,70.186 300.969,70.158 300.924,70.14 300.913,70.145 300.893,70.129 300.885,70.097 300.859,70.083 300.85,70.08 300.786,70.114 300.777,70.098 300.758,70.09 300.752,70.076 300.733,70.075 300.727,70.063 300.708,70.067 300.703,70.101 300.654,70.13 300.638,70.137 300.627,70.111 300.617,70.122 300.596,70.116 300.591,70.094 300.58,70.097 300.577,70.128 300.558,70.14 300.542,70.135 300.536,70.068 300.523,70.072 300.511,70.056 300.485,70.082 300.462,70.088 300.459,70.074 300.421,70.078 300.401,70.058 300.385,70.063 300.38,70.075 300.369,70.071 300.367,70.052 300.364,70.068 300.343,70.066 300.338,70.057 300.325,70.066 300.315,70.06 300.3,70.073 300.273,70.066 300.266,70.073 300.244,70.052 300.213,70.066 300.205,70.077 300.207,70.102 300.188,70.12 300.162,70.127 300.143,70.184 300.159,70.209 300.157,70.235 300.178,70.275 300.175,70.287 300.158,70.284 300.154,70.306 300.137,70.315 300.136,70.331 300.16,70.335 300.165,70.345 300.148,70.388 300.159,70.418 300.216,70.456 300.215,70.402 300.224,70.395 300.224,70.406 300.252,70.409 300.256,70.442 300.25,70.442 300.26,70.456 300.278,70.459 300.296,70.49 300.304,70.492 300.303,70.478 300.341,70.48 300.341,70.499 300.359,70.511 300.36,70.527 300.399,70.493 300.406,70.471 300.395,70.465 300.396,70.446 300.417,70.464 300.419,70.479 300.447,70.489 300.463,70.474 300.478,70.506 300.509,70.5 300.508,70.489 300.519,70.485 300.544,70.507 300.547,70.483 300.566,70.501 300.619,70.51 300.625,70.481 300.634,70.483 300.637,70.511 300.656,70.509ZM300.99,70.375 300.993,70.365 300.97,70.348 300.949,70.363 300.95,70.373 300.99,70.375ZM301.004,70.264 300.988,70.26 300.989,70.268 301.004,70.264Z",300.5248,70.2724,300.1358,70.0517,301.0043,70.5268],["cn/shandong/qd/jiaozhou","M299.717,70.924 299.743,70.957 299.756,70.954 299.763,70.97 299.781,70.969 299.788,70.939 299.814,70.946 299.821,70.912 299.852,70.899 299.865,70.9 299.875,70.92 299.97,70.878 299.975,70.891 299.986,70.867 299.979,70.853 300,70.862 300.012,70.849 300,70.822 300.014,70.803 300.012,70.772 300.028,70.781 300.071,70.779 300.109,70.797 300.136,70.787 300.14,70.73 300.118,70.704 300.135,70.69 300.117,70.684 300.125,70.663 300.107,70.655 300.115,70.654 300.108,70.611 300.114,70.604 300.121,70.61 300.12,70.58 300.174,70.541 300.204,70.483 300.212,70.484 300.216,70.456 300.154,70.412 300.151,70.365 300.165,70.345 300.16,70.335 300.136,70.331 300.158,70.284 300.171,70.288 300.161,70.272 300.126,70.258 300.116,70.271 300.078,70.264 300.054,70.28 300.04,70.261 300.032,70.274 300.007,70.248 300.012,70.314 300.002,70.326 299.994,70.32 299.949,70.326 299.924,70.376 299.945,70.417 299.904,70.422 299.892,70.514 299.854,70.539 299.834,70.574 299.83,70.601 299.819,70.606 299.821,70.624 299.808,70.642 299.82,70.673 299.829,70.674 299.823,70.692 299.832,70.719 299.821,70.733 299.813,70.727 299.813,70.738 299.792,70.732 299.748,70.751 299.734,70.744 299.729,70.727 299.692,70.725 299.682,70.714 299.671,70.723 299.644,70.798 299.657,70.837 299.632,70.851 299.634,70.886 299.711,70.907 299.717,70.924Z",299.9533,70.6303,299.6322,70.248,300.216,70.9697],["cn/shandong/qd/pingdu","M300.008,70.249 300.032,70.274 300.04,70.261 300.054,70.28 300.078,70.264 300.116,70.271 300.13,70.258 300.129,70.264 300.161,70.272 300.175,70.287 300.178,70.275 300.157,70.235 300.159,70.209 300.143,70.184 300.156,70.138 300.162,70.127 300.203,70.107 300.213,70.066 300.235,70.052 300.261,70.059 300.27,70.041 300.293,70.033 300.298,69.999 300.274,69.961 300.275,69.878 300.262,69.807 300.295,69.665 300.28,69.633 300.303,69.611 300.32,69.569 300.305,69.53 300.324,69.501 300.305,69.494 300.283,69.502 300.273,69.491 300.277,69.476 300.298,69.462 300.278,69.448 300.242,69.461 300.23,69.438 300.209,69.442 300.193,69.456 300.173,69.456 300.157,69.488 300.138,69.474 300.102,69.486 300.049,69.477 300.032,69.51 299.985,69.481 299.976,69.491 299.95,69.491 299.923,69.516 299.886,69.506 299.82,69.508 299.811,69.491 299.797,69.486 299.772,69.497 299.763,69.517 299.731,69.524 299.717,69.496 299.682,69.509 299.65,69.489 299.614,69.481 299.584,69.577 299.6,69.624 299.598,69.718 299.568,69.794 299.54,69.792 299.549,69.799 299.539,69.803 299.533,69.832 299.535,69.887 299.547,69.913 299.58,69.934 299.625,70.041 299.701,70.095 299.73,70.127 299.728,70.154 299.748,70.14 299.827,70.186 299.918,70.208 299.923,70.253 299.937,70.252 299.936,70.229 299.953,70.212 299.972,70.213 299.999,70.241 300.01,70.233 300.008,70.249Z",299.9445,69.8292,299.5328,69.4377,300.3244,70.2868],["cn/shandong/qd/laixi","M300.634,70.115 300.645,70.059 300.659,70.054 300.661,70.028 300.649,70.016 300.652,70.005 300.642,70.001 300.627,70.01 300.631,69.992 300.617,69.966 300.59,69.959 300.597,69.939 300.584,69.899 300.546,69.885 300.541,69.85 300.559,69.826 300.563,69.798 300.602,69.795 300.612,69.76 300.59,69.745 300.596,69.725 300.58,69.716 300.577,69.685 300.623,69.668 300.62,69.635 300.593,69.637 300.575,69.615 300.574,69.591 300.563,69.578 300.576,69.508 300.582,69.504 300.601,69.519 300.602,69.488 300.614,69.472 300.606,69.437 300.587,69.435 300.584,69.421 300.571,69.438 300.55,69.446 300.533,69.427 300.542,69.397 300.539,69.353 300.548,69.34 300.543,69.311 300.528,69.305 300.52,69.288 300.507,69.287 300.493,69.32 300.463,69.337 300.444,69.324 300.433,69.337 300.407,69.34 300.409,69.366 300.37,69.352 300.349,69.393 300.332,69.341 300.321,69.349 300.315,69.34 300.302,69.344 300.302,69.311 300.284,69.321 300.282,69.313 300.264,69.337 300.237,69.321 300.209,69.442 300.23,69.438 300.242,69.461 300.278,69.448 300.291,69.454 300.294,69.472 300.277,69.476 300.273,69.491 300.283,69.502 300.305,69.494 300.324,69.501 300.305,69.53 300.32,69.569 300.303,69.611 300.28,69.633 300.295,69.665 300.262,69.807 300.275,69.878 300.274,69.961 300.298,70.005 300.293,70.033 300.27,70.041 300.261,70.059 300.253,70.057 300.266,70.073 300.273,70.066 300.3,70.073 300.315,70.06 300.325,70.066 300.338,70.057 300.343,70.066 300.364,70.068 300.367,70.052 300.369,70.071 300.38,70.075 300.385,70.063 300.401,70.058 300.421,70.078 300.459,70.074 300.462,70.088 300.485,70.082 300.504,70.055 300.523,70.072 300.536,70.068 300.544,70.139 300.577,70.128 300.58,70.097 300.591,70.094 300.596,70.116 300.617,70.122 300.621,70.113 300.634,70.115Z",300.4358,69.7164,300.2091,69.2869,300.6606,70.1393]]},"cn/shandong/yt":{"vb":[298.698,67.3081,4.0963,3.4136],"bg":"","polys":[["cn/shandong/yt/zhifu","M301.453,68.727 301.401,68.682 301.396,68.635 301.386,68.633 301.39,68.624 301.427,68.633 301.44,68.625 301.437,68.619 301.386,68.579 301.349,68.568 301.344,68.579 301.358,68.595 301.362,68.618 301.305,68.645 301.294,68.699 301.281,68.718 301.294,68.733 301.286,68.78 301.296,68.78 301.31,68.846 301.326,68.852 301.335,68.885 301.366,68.893 301.386,68.878 301.397,68.847 301.385,68.825 301.394,68.766 301.407,68.765 301.417,68.79 301.443,68.792 301.441,68.769 301.414,68.756 301.413,68.738 301.417,68.726 301.433,68.735 301.453,68.727ZM301.509,68.69 301.527,68.675 301.511,68.674 301.509,68.69Z",301.358,68.7323,301.2805,68.5676,301.5266,68.8926],["cn/shandong/yt/fushan","M301.305,68.645 301.217,68.645 301.17,68.619 301.15,68.59 301.16,68.542 301.143,68.529 301.16,68.473 301.156,68.453 301.14,68.438 301.075,68.446 301.068,68.435 301.065,68.446 301.035,68.442 301.019,68.468 301.028,68.478 301.014,68.484 301.02,68.527 301.042,68.542 301.06,68.576 301.065,68.571 301.093,68.583 301.084,68.607 301.091,68.612 301.073,68.638 301.062,68.688 301.038,68.716 301.044,68.761 301.016,68.76 301.012,68.738 300.997,68.736 300.99,68.711 300.955,68.712 300.938,68.73 300.908,68.73 300.899,68.72 300.888,68.73 300.881,68.701 300.868,68.696 300.848,68.743 300.873,68.777 300.862,68.777 300.844,68.808 300.856,68.856 300.893,68.863 300.924,68.892 300.942,68.869 300.952,68.903 300.946,68.924 300.973,68.906 300.982,68.872 301.024,68.851 301.045,68.858 301.061,68.905 301.095,68.865 301.111,68.864 301.137,68.928 301.125,68.934 301.098,69.019 301.118,69.029 301.151,68.973 301.178,68.961 301.191,68.967 301.223,69.01 301.229,69.037 301.252,69.042 301.268,69.072 301.261,69.089 301.268,69.107 301.248,69.128 301.268,69.161 301.301,69.142 301.334,69.098 301.342,69.058 301.32,69.028 301.338,69.017 301.331,68.985 301.351,68.919 301.367,68.898 301.358,68.885 301.335,68.885 301.326,68.852 301.31,68.846 301.296,68.78 301.286,68.78 301.294,68.733 301.281,68.718 301.294,68.699 301.305,68.645Z",301.1397,68.791,300.8436,68.4346,301.3674,69.1606],["cn/shandong/yt/mouping","M301.191,69.401 301.243,69.371 301.262,69.333 301.307,69.297 301.327,69.318 301.341,69.319 301.358,69.3 301.364,69.316 301.354,69.316 301.354,69.326 301.37,69.343 301.377,69.336 301.396,69.364 301.41,69.352 301.414,69.36 301.427,69.358 301.448,69.325 301.499,69.353 301.58,69.349 301.591,69.294 301.603,69.295 301.612,69.321 301.639,69.301 301.645,69.319 301.667,69.328 301.669,69.343 301.689,69.31 301.686,69.292 301.699,69.321 301.734,69.321 301.738,69.306 301.752,69.301 301.753,69.277 301.768,69.254 301.765,69.244 301.754,69.252 301.749,69.246 301.749,69.237 301.761,69.243 301.76,69.223 301.769,69.217 301.768,69.205 301.761,69.205 301.764,69.185 301.755,69.193 301.749,69.177 301.748,69.15 301.775,69.14 301.795,69.058 301.815,69.063 301.865,69.009 301.87,68.961 301.908,68.914 301.934,68.845 301.924,68.807 301.773,68.817 301.682,68.809 301.666,68.807 301.654,68.778 301.633,68.778 301.576,68.826 301.562,68.889 301.507,68.955 301.474,69.012 301.465,69.054 301.424,69.069 301.428,69.097 301.407,69.132 301.377,69.143 301.379,69.13 301.343,69.12 301.334,69.098 301.284,69.156 301.265,69.159 301.253,69.13 301.233,69.128 301.213,69.158 301.213,69.213 301.195,69.216 301.194,69.246 301.156,69.269 301.175,69.313 301.168,69.354 301.191,69.401Z",301.5747,69.1021,301.1557,68.7777,301.9341,69.4005],["cn/shandong/yt/laishan","M301.366,68.893 301.331,68.985 301.338,69.017 301.32,69.028 301.342,69.058 301.337,69.116 301.379,69.13 301.377,69.143 301.407,69.132 301.419,69.117 301.43,69.062 301.444,69.066 301.465,69.054 301.474,69.012 301.507,68.955 301.562,68.889 301.565,68.856 301.537,68.84 301.532,68.823 301.515,68.824 301.477,68.803 301.457,68.764 301.458,68.729 301.433,68.735 301.417,68.726 301.412,68.752 301.441,68.769 301.443,68.792 301.417,68.79 301.407,68.765 301.396,68.762 301.385,68.825 301.397,68.847 301.386,68.878 301.366,68.893Z",301.431,68.9382,301.3204,68.7264,301.5653,69.1429],["cn/shandong/yt/penglai","M300.735,68.793 300.745,68.809 300.73,68.878 300.74,68.892 300.784,68.877 300.806,68.854 300.841,68.849 300.857,68.86 300.844,68.808 300.862,68.777 300.873,68.777 300.848,68.743 300.868,68.696 300.881,68.701 300.888,68.73 300.899,68.72 300.908,68.73 300.938,68.73 300.955,68.712 300.99,68.711 300.997,68.736 301.012,68.738 301.016,68.76 301.044,68.761 301.038,68.716 301.062,68.688 301.073,68.638 301.091,68.612 301.084,68.607 301.093,68.583 301.065,68.571 301.06,68.576 301.042,68.542 301.02,68.527 301.014,68.484 301.028,68.478 301.019,68.468 301.035,68.442 301.007,68.395 300.976,68.38 300.946,68.349 300.949,68.313 300.936,68.291 300.922,68.294 300.9,68.289 300.89,68.275 300.865,68.275 300.822,68.293 300.786,68.279 300.763,68.28 300.748,68.268 300.657,68.334 300.634,68.329 300.622,68.337 300.584,68.38 300.609,68.45 300.602,68.503 300.671,68.51 300.682,68.553 300.671,68.572 300.74,68.61 300.751,68.629 300.722,68.743 300.735,68.793ZM300.76,68.156 300.765,68.142 300.738,68.094 300.722,68.109 300.732,68.145 300.722,68.157 300.741,68.163 300.761,68.19 300.76,68.156ZM300.692,68.052 300.706,68.077 300.733,68.085 300.737,68.071 300.725,68.047 300.697,68.035 300.686,68.041 300.692,68.052ZM300.653,68.058 300.65,68.083 300.659,68.064 300.653,68.058ZM300.683,68.134 300.69,68.097 300.674,68.125 300.683,68.134ZM300.751,67.806 300.754,67.794 300.787,67.794 300.778,67.773 300.76,67.767 300.748,67.728 300.738,67.789 300.751,67.806ZM300.919,67.518 300.915,67.476 300.9,67.478 300.895,67.491 300.919,67.518ZM300.841,67.532 300.857,67.521 300.843,67.502 300.841,67.532ZM300.903,67.464 300.932,67.463 300.921,67.434 300.899,67.452 300.903,67.464ZM300.627,68.108 300.632,68.059 300.614,68.051 300.602,68.06 300.6,68.083 300.627,68.108ZM300.802,67.608 300.824,67.588 300.843,67.584 300.847,67.562 300.817,67.558 300.798,67.595 300.802,67.608ZM300.944,67.999 300.948,67.98 300.932,67.973 300.944,67.999ZM300.646,67.833 300.654,67.819 300.647,67.807 300.638,67.822 300.646,67.833ZM300.645,67.947 300.653,67.941 300.65,67.923 300.645,67.947Z",300.8391,68.5339,300.5836,67.4345,301.0932,68.8917],["cn/shandong/yt/longkou","M300.584,68.38 300.528,68.387 300.518,68.397 300.455,68.387 300.362,68.477 300.221,68.483 300.22,68.513 300.245,68.534 300.269,68.533 300.272,68.565 300.249,68.584 300.215,68.588 300.218,68.614 300.21,68.628 300.255,68.683 300.252,68.694 300.274,68.728 300.284,68.733 300.291,68.721 300.294,68.727 300.331,68.712 300.369,68.711 300.403,68.738 300.423,68.727 300.466,68.737 300.492,68.756 300.486,68.794 300.497,68.82 300.514,68.819 300.553,68.786 300.59,68.815 300.612,68.816 300.653,68.772 300.699,68.821 300.714,68.823 300.724,68.797 300.735,68.793 300.722,68.743 300.751,68.629 300.74,68.61 300.671,68.572 300.682,68.553 300.671,68.51 300.602,68.503 300.609,68.45 300.584,68.38ZM300.453,68.37 300.463,68.345 300.436,68.344 300.453,68.37Z",300.4932,68.6076,300.2096,68.3438,300.7512,68.8233],["cn/shandong/yt/laiyang","M300.525,69.295 300.543,69.311 300.548,69.34 300.539,69.353 300.537,69.436 300.55,69.446 300.571,69.438 300.581,69.42 300.586,69.435 300.606,69.437 300.61,69.448 300.606,69.505 300.594,69.52 300.582,69.504 300.576,69.508 300.56,69.565 300.574,69.591 300.575,69.615 300.593,69.637 300.62,69.635 300.623,69.644 300.623,69.668 300.577,69.685 300.58,69.716 300.596,69.725 300.59,69.745 300.612,69.76 300.602,69.795 300.563,69.798 300.559,69.826 300.541,69.85 300.546,69.885 300.584,69.899 300.597,69.939 300.59,69.959 300.617,69.966 300.631,69.992 300.627,70.01 300.642,70.001 300.652,70.005 300.649,70.016 300.661,70.028 300.657,70.059 300.645,70.059 300.638,70.137 300.703,70.101 300.708,70.067 300.726,70.062 300.733,70.075 300.752,70.076 300.758,70.09 300.777,70.098 300.786,70.114 300.85,70.08 300.847,70.071 300.882,70.059 300.84,69.964 300.859,69.959 300.863,69.947 300.872,69.908 300.869,69.866 300.893,69.792 300.917,69.777 300.909,69.739 300.897,69.724 300.916,69.695 300.927,69.69 300.935,69.698 300.949,69.671 300.939,69.645 300.965,69.627 300.958,69.615 300.965,69.594 300.951,69.566 300.962,69.551 300.958,69.519 300.991,69.477 300.984,69.464 300.992,69.448 300.945,69.438 300.923,69.387 300.907,69.381 300.893,69.348 300.878,69.347 300.864,69.363 300.824,69.351 300.825,69.302 300.809,69.305 300.787,69.291 300.747,69.3 300.736,69.284 300.698,69.27 300.668,69.293 300.654,69.282 300.634,69.288 300.623,69.303 300.589,69.268 300.544,69.278 300.525,69.295Z",300.745,69.66,300.5251,69.2679,300.992,70.1367],["cn/shandong/yt/laizhou","M300.151,68.789 300.086,68.819 300.065,68.843 300.013,68.852 299.986,68.877 299.95,68.886 299.933,68.932 299.844,68.95 299.838,69 299.853,69.025 299.883,69.047 299.882,69.092 299.896,69.1 299.892,69.117 299.861,69.119 299.859,69.132 299.886,69.134 299.865,69.161 299.822,69.182 299.808,69.217 299.745,69.307 299.725,69.295 299.687,69.294 299.686,69.276 299.679,69.273 299.577,69.318 299.569,69.359 299.576,69.378 299.558,69.409 299.613,69.457 299.61,69.486 299.64,69.486 299.689,69.51 299.717,69.496 299.731,69.524 299.763,69.517 299.772,69.497 299.797,69.486 299.811,69.491 299.82,69.508 299.886,69.506 299.923,69.516 299.95,69.491 299.976,69.491 299.985,69.481 300.032,69.51 300.049,69.477 300.099,69.486 300.138,69.474 300.142,69.484 300.16,69.487 300.173,69.456 300.205,69.45 300.217,69.423 300.217,69.388 300.23,69.375 300.237,69.321 300.246,69.331 300.263,69.331 300.247,69.252 300.276,69.236 300.305,69.142 300.301,69.128 300.28,69.126 300.265,69.081 300.251,69.087 300.242,69.074 300.209,68.984 300.203,68.978 300.179,68.992 300.16,68.977 300.15,68.95 300.148,68.883 300.156,68.863 300.178,68.869 300.173,68.855 300.159,68.851 300.151,68.789Z",299.9823,69.2276,299.5582,68.7894,300.305,69.5241],["cn/shandong/yt/zhaoyuan","M300.21,68.628 300.208,68.636 300.247,68.684 300.151,68.789 300.159,68.851 300.173,68.855 300.178,68.869 300.156,68.863 300.148,68.883 300.15,68.95 300.167,68.987 300.209,68.984 300.242,69.074 300.251,69.087 300.265,69.081 300.28,69.126 300.301,69.128 300.303,69.165 300.285,69.217 300.27,69.245 300.247,69.252 300.261,69.309 300.257,69.334 300.264,69.337 300.282,69.313 300.284,69.321 300.302,69.311 300.302,69.344 300.315,69.34 300.321,69.349 300.332,69.341 300.349,69.393 300.37,69.352 300.409,69.366 300.407,69.341 300.439,69.334 300.444,69.324 300.463,69.337 300.493,69.32 300.507,69.287 300.525,69.295 300.537,69.281 300.569,69.272 300.564,69.227 300.552,69.216 300.585,69.154 300.583,69.091 300.601,69.036 300.583,68.975 300.611,68.904 300.624,68.899 300.622,68.879 300.606,68.864 300.634,68.856 300.637,68.822 300.617,68.808 300.612,68.816 300.59,68.815 300.553,68.786 300.514,68.819 300.497,68.82 300.486,68.794 300.487,68.75 300.433,68.728 300.403,68.738 300.369,68.711 300.331,68.712 300.294,68.727 300.291,68.721 300.284,68.733 300.26,68.71 300.255,68.683 300.21,68.628Z",300.3915,69.0059,300.1483,68.6275,300.6368,69.393],["cn/shandong/yt/qixia","M300.856,68.856 300.833,68.849 300.806,68.854 300.784,68.877 300.74,68.892 300.73,68.878 300.745,68.809 300.735,68.793 300.705,68.827 300.664,68.776 300.644,68.775 300.624,68.795 300.617,68.808 300.637,68.822 300.634,68.856 300.606,68.864 300.622,68.879 300.624,68.899 300.611,68.904 300.583,68.975 300.601,69.036 300.583,69.091 300.585,69.154 300.552,69.216 300.564,69.227 300.569,69.272 300.599,69.273 300.613,69.3 300.654,69.282 300.668,69.293 300.698,69.27 300.736,69.284 300.747,69.3 300.787,69.291 300.809,69.305 300.825,69.302 300.824,69.351 300.864,69.363 300.878,69.347 300.893,69.348 300.907,69.381 300.96,69.333 300.96,69.29 300.987,69.29 301.021,69.313 301.041,69.284 301.039,69.301 301.051,69.317 301.078,69.29 301.074,69.268 301.097,69.248 301.134,69.27 301.156,69.269 301.194,69.246 301.191,69.222 301.213,69.213 301.213,69.158 301.233,69.128 301.238,69.135 301.268,69.107 301.261,69.089 301.268,69.072 301.252,69.042 301.229,69.037 301.21,68.988 301.178,68.961 301.144,68.981 301.118,69.029 301.098,69.019 301.125,68.934 301.137,68.928 301.111,68.864 301.095,68.865 301.061,68.905 301.045,68.858 301.024,68.851 300.982,68.872 300.973,68.906 300.95,68.926 300.942,68.869 300.924,68.892 300.893,68.863 300.856,68.856Z",300.8847,69.0863,300.5519,68.7752,301.2679,69.3808],["cn/shandong/yt/haiyang","M301.156,69.269 301.134,69.27 301.097,69.248 301.074,69.268 301.078,69.29 301.051,69.317 301.039,69.301 301.041,69.284 301.021,69.313 300.987,69.29 300.96,69.29 300.96,69.333 300.907,69.381 300.923,69.387 300.945,69.438 300.992,69.448 300.984,69.464 300.991,69.477 300.958,69.519 300.962,69.551 300.951,69.566 300.965,69.594 300.958,69.615 300.965,69.627 300.939,69.645 300.949,69.671 300.935,69.698 300.927,69.69 300.916,69.695 300.897,69.724 300.909,69.739 300.917,69.777 300.893,69.792 300.869,69.866 300.872,69.908 300.863,69.947 300.84,69.974 300.882,70.059 300.921,70.073 300.929,70.114 300.956,70.134 301.036,70.136 301.078,70.087 301.161,70.023 301.2,70.018 301.221,69.993 301.246,69.997 301.286,69.951 301.358,69.931 301.375,69.951 301.394,69.952 301.41,69.929 301.404,69.912 301.39,69.908 301.394,69.895 301.413,69.88 301.454,69.873 301.478,69.846 301.45,69.818 301.396,69.811 301.375,69.745 301.36,69.739 301.357,69.708 301.385,69.688 301.365,69.659 301.361,69.623 301.308,69.647 301.304,69.628 301.263,69.616 301.249,69.576 301.234,69.571 301.223,69.527 301.209,69.529 301.178,69.51 301.181,69.483 301.195,69.478 301.191,69.401 301.168,69.354 301.175,69.313 301.156,69.269ZM301.389,70.592 301.397,70.595 301.391,70.584 301.389,70.592Z",301.1086,69.7391,300.8403,69.2478,301.4782,70.5952]],"marks":[["cn/shandong/yt/yt-kaifa",301.1911,68.6562],["cn/shandong/yt/changdao",300.6981,68.084]]},"cn/municipality/bj":{"vb":[295.2495,63.8413,1.8822,1.5685],"bg":"M296.26,65.22 296.21,65.26 296.16,65.23 296.07,65.27 296.05,65.3 296.09,65.32 296.09,65.39 296.13,65.39 296.12,65.42 296.2,65.4 296.23,65.33 296.31,65.41 296.34,65.35 296.39,65.42 296.43,65.37 296.42,65.32 296.47,65.28 296.44,65.26 296.4,65.28 296.32,65.25 296.33,65.22 296.26,65.22ZM296.17,65.23 296.21,65.26 296.26,65.22 296.25,65.19 296.21,65.19 296.21,65.15 296.15,65.08 296.11,65.1 296.11,65.15 296.17,65.23ZM296.15,65.08 296.16,65.05 296.08,65.02 296.05,64.95 295.97,64.96 295.92,64.87 295.81,64.84 295.79,64.81 295.74,64.87 295.6,64.89 295.59,64.93 295.51,64.97 295.45,65.03 295.42,65.14 295.52,65.21 295.51,65.31 295.58,65.35 295.63,65.26 295.77,65.18 295.85,65.22 295.94,65.19 295.93,65.25 296,65.26 295.99,65.31 296.05,65.3 296.07,65.26 296.17,65.23 296.11,65.15 296.11,65.1 296.15,65.08ZM296.05,65.3 295.99,65.31 296,65.26 295.93,65.25 295.94,65.19 295.85,65.22 295.77,65.18 295.63,65.26 295.55,65.37 295.43,65.39 295.44,65.44 295.49,65.46 295.48,65.59 295.52,65.6 295.52,65.67 295.55,65.63 295.59,65.68 295.67,65.64 295.75,65.79 295.83,65.8 295.82,65.76 295.89,65.73 295.91,65.66 295.96,65.72 295.98,65.67 296.03,65.7 296.22,65.69 296.25,65.35 296.21,65.33 296.2,65.4 296.12,65.42 296.13,65.39 296.09,65.39 296.09,65.32 296.05,65.3ZM296.73,65.63 296.78,65.67 296.84,65.64 296.85,65.56 296.91,65.55 296.88,65.49 296.92,65.47 296.9,65.42 296.95,65.39 296.92,65.3 296.9,65.32 296.79,65.24 296.76,65.13 296.77,65.05 296.71,65.03 296.69,65.06 296.61,65.02 296.6,65.04 296.64,65.09 296.63,65.28 296.6,65.33 296.53,65.32 296.53,65.49 296.64,65.48 296.73,65.63ZM296.77,65.05 296.83,64.99 296.95,65.01 296.98,64.97 296.94,64.74 296.89,64.73 296.85,64.61 296.77,64.68 296.74,64.65 296.68,64.72 296.67,64.68 296.6,64.7 296.54,64.66 296.48,64.71 296.49,64.91 296.47,64.94 296.55,64.98 296.57,64.91 296.58,64.94 296.6,64.92 296.62,65.04 296.77,65.05ZM296.58,64.96 296.55,65 296.6,65.04 296.58,64.96ZM296.39,65.01 296.46,64.98 296.49,64.91 296.47,64.74 296.51,64.68 296.45,64.65 296.44,64.58 296.37,64.58 296.36,64.52 296.29,64.49 296.28,64.52 296.15,64.54 296.13,64.61 296.07,64.57 296.04,64.61 296.02,64.58 295.97,64.6 295.98,64.66 295.9,64.72 295.85,64.8 295.85,64.85 295.92,64.87 295.97,64.96 296.02,64.96 296.08,64.89 296.17,64.89 296.2,64.83 296.3,64.98 296.38,64.97 296.39,65.01ZM296.73,65.63 296.64,65.48 296.53,65.49 296.53,65.32 296.47,65.35 296.42,65.32 296.43,65.37 296.4,65.39 296.4,65.42 296.36,65.36 296.31,65.41 296.3,65.37 296.25,65.38 296.22,65.69 296.26,65.81 296.33,65.87 296.45,65.89 296.4,65.77 296.44,65.8 296.57,65.63 296.61,65.63 296.62,65.66 296.71,65.68 296.73,65.67 296.7,65.63 296.73,65.63ZM296.29,64.49 296.36,64.52 296.37,64.58 296.44,64.58 296.45,64.65 296.51,64.69 296.57,64.66 296.6,64.7 296.67,64.68 296.68,64.72 296.77,64.6 296.71,64.52 296.74,64.46 296.69,64.37 296.72,64.29 296.67,64.25 296.71,64.23 296.71,64.06 296.78,64.03 296.78,63.95 296.83,63.96 296.89,63.89 296.71,63.72 296.68,63.63 296.69,63.53 296.65,63.5 296.62,63.51 296.6,63.63 296.56,63.6 296.46,63.62 296.47,63.75 296.4,63.73 296.37,63.67 296.33,63.71 296.51,63.97 296.49,64.07 296.57,64.14 296.54,64.15 296.46,64.29 296.52,64.34 296.39,64.37 296.37,64.33 296.32,64.33 296.29,64.35 296.29,64.49ZM296.96,64.99 297.02,65.03 297.09,64.96 297.14,64.98 297.19,64.95 297.2,64.97 297.24,64.91 297.35,64.87 297.35,64.82 297.4,64.8 297.39,64.73 297.35,64.72 297.33,64.64 297.3,64.66 297.24,64.52 297.16,64.52 297.03,64.57 296.95,64.68 296.97,64.71 296.93,64.76 296.98,64.85 296.99,64.95 296.96,64.99ZM297.22,64.52 297.26,64.42 297.21,64.33 297.26,64.31 297.25,64.26 297.31,64.22 297.42,64.23 297.41,64.18 297.45,64.11 297.49,64.13 297.51,64.09 297.41,64.05 297.29,64.09 297.11,64.02 297.01,64.04 296.87,63.89 296.83,63.96 296.78,63.95 296.78,64.03 296.71,64.06 296.71,64.23 296.67,64.25 296.72,64.29 296.69,64.37 296.74,64.46 296.71,64.52 296.77,64.6 296.74,64.66 296.77,64.68 296.85,64.61 296.92,64.74 296.97,64.71 296.95,64.68 297.02,64.57 297.22,64.52Z","polys":[["cn/municipality/bj/dongcheng","M296.444,65.258 296.451,65.227 296.449,65.214 296.436,65.215 296.434,65.176 296.444,65.176 296.446,65.15 296.429,65.144 296.408,65.109 296.408,65.126 296.389,65.125 296.387,65.134 296.393,65.133 296.399,65.183 296.392,65.185 296.399,65.259 296.381,65.261 296.381,65.269 296.412,65.279 296.414,65.261 296.444,65.258Z",296.4167,65.1992,296.3806,65.1089,296.4509,65.279],["cn/municipality/bj/xicheng","M296.326,65.223 296.321,65.255 296.342,65.254 296.351,65.265 296.399,65.259 296.392,65.185 296.399,65.183 296.393,65.133 296.387,65.134 296.394,65.111 296.37,65.118 296.372,65.146 296.356,65.153 296.352,65.143 296.352,65.153 296.328,65.156 296.337,65.222 296.326,65.223Z",296.3657,65.2005,296.3213,65.1106,296.3995,65.2646],["cn/municipality/bj/chaoyang","M296.596,65.045 296.547,64.998 296.548,64.978 296.543,64.983 296.526,64.965 296.514,64.966 296.467,64.937 296.459,64.982 296.433,64.978 296.41,64.988 296.405,65.013 296.391,65.009 296.395,65.022 296.351,65.031 296.377,65.081 296.381,65.111 296.394,65.111 296.388,65.128 296.408,65.126 296.408,65.109 296.429,65.144 296.446,65.15 296.444,65.176 296.434,65.176 296.436,65.215 296.449,65.214 296.451,65.227 296.443,65.268 296.468,65.283 296.46,65.294 296.451,65.289 296.425,65.319 296.474,65.352 296.506,65.34 296.516,65.322 296.535,65.329 296.533,65.318 296.543,65.322 296.544,65.314 296.599,65.328 296.604,65.292 296.627,65.276 296.62,65.264 296.628,65.232 296.616,65.233 296.615,65.225 296.623,65.212 296.621,65.184 296.631,65.186 296.624,65.174 296.632,65.144 296.645,65.15 296.634,65.091 296.644,65.086 296.643,65.075 296.62,65.053 296.596,65.045ZM296.604,64.992 296.598,64.917 296.596,64.937 296.58,64.94 296.574,64.911 296.592,65.007 296.6,65.009 296.604,64.992Z",296.5137,65.1428,296.3509,64.911,296.6453,65.3517],["cn/municipality/bj/haidian","M296.326,65.223 296.337,65.222 296.328,65.156 296.352,65.153 296.352,65.143 296.356,65.153 296.372,65.146 296.37,65.118 296.38,65.117 296.377,65.081 296.351,65.031 296.395,65.022 296.391,65.009 296.37,65.001 296.382,64.972 296.363,64.968 296.34,64.989 296.331,64.977 296.326,64.989 296.318,64.979 296.303,64.981 296.29,64.947 296.28,64.952 296.273,64.929 296.258,64.92 296.263,64.907 296.256,64.916 296.24,64.911 296.247,64.869 296.206,64.859 296.202,64.832 296.183,64.837 296.18,64.853 296.168,64.861 296.17,64.886 296.133,64.891 296.132,64.9 296.084,64.893 296.049,64.944 296.071,64.979 296.078,65.022 296.14,65.028 296.175,65.061 296.152,65.08 296.158,65.094 296.167,65.089 296.171,65.104 296.179,65.088 296.187,65.094 296.186,65.114 296.213,65.146 296.216,65.178 296.208,65.18 296.207,65.194 296.251,65.189 296.253,65.223 296.295,65.223 296.295,65.238 296.326,65.223Z",296.2333,65.0306,296.0489,64.8323,296.3951,65.2378],["cn/municipality/bj/yanqing","M295.967,64.678 295.982,64.661 295.979,64.642 295.99,64.628 295.973,64.599 295.993,64.584 295.999,64.589 296.017,64.576 296.031,64.608 296.04,64.608 296.057,64.594 296.062,64.572 296.078,64.569 296.086,64.581 296.11,64.581 296.122,64.608 296.133,64.609 296.142,64.602 296.138,64.56 296.145,64.555 296.145,64.573 296.156,64.56 296.146,64.551 296.148,64.535 296.209,64.514 296.211,64.506 296.232,64.516 296.244,64.509 296.248,64.517 296.258,64.504 296.271,64.504 296.283,64.515 296.291,64.504 296.289,64.452 296.297,64.448 296.29,64.418 296.307,64.381 296.292,64.353 296.304,64.352 296.323,64.331 296.37,64.331 296.394,64.372 296.406,64.358 296.456,64.359 296.458,64.348 296.492,64.359 296.519,64.343 296.498,64.304 296.476,64.31 296.461,64.295 296.532,64.196 296.539,64.145 296.569,64.145 296.574,64.129 296.551,64.12 296.54,64.099 296.518,64.093 296.513,64.076 296.483,64.066 296.489,64.047 296.503,64.039 296.514,63.974 296.502,63.966 296.5,63.945 296.48,63.929 296.425,63.935 296.408,63.916 296.368,63.93 296.33,63.926 296.313,63.931 296.308,63.958 296.291,63.941 296.273,63.942 296.27,63.921 296.248,63.899 296.235,63.912 296.234,63.947 296.22,63.969 296.205,63.976 296.178,64.024 296.163,64.091 296.137,64.083 296.113,64.111 296.118,64.142 296.099,64.138 296.07,64.168 296.03,64.187 296.025,64.173 296.005,64.207 295.982,64.214 295.967,64.174 295.908,64.158 295.885,64.19 295.827,64.202 295.82,64.243 295.792,64.24 295.755,64.272 295.736,64.325 295.743,64.338 295.768,64.333 295.782,64.343 295.77,64.414 295.797,64.431 295.837,64.507 295.862,64.518 295.86,64.535 295.918,64.547 295.923,64.588 295.944,64.611 295.946,64.643 295.967,64.678Z",296.164,64.2718,295.736,63.8994,296.5739,64.6776]]},"cn/municipality/cq":{"vb":[285.369,79.5015,2.8194,2.3495],"bg":"M288.03,79.01 288.13,78.99 288.23,79.15 288.22,79.24 288.26,79.28 288.3,79.27 288.4,79.05 288.42,79.14 288.51,79.12 288.56,79.17 288.65,79.06 288.64,79.01 288.69,78.99 288.74,79.13 288.79,79.1 288.81,79.13 288.84,79.12 288.91,79 288.87,78.96 288.9,78.86 288.88,78.83 288.78,78.85 288.74,78.66 288.7,78.66 288.65,78.54 288.63,78.56 288.62,78.48 288.55,78.51 288.53,78.39 288.46,78.43 288.44,78.38 288.34,78.43 288.36,78.48 288.26,78.57 288.24,78.54 288.18,78.64 288.11,78.63 288.1,78.56 288.07,78.54 288.04,78.57 288,78.51 287.9,78.62 287.88,78.66 287.96,78.8 288.09,78.8 288.08,78.88 288.04,78.88 288.02,78.93 288.03,79.01ZM287.7,80.43 287.72,80.37 287.63,80.3 287.64,80.14 287.61,80.14 287.6,80.1 287.63,80.04 287.57,79.93 287.52,79.89 287.5,79.92 287.45,79.86 287.31,80.09 287.21,80.1 287.19,80.16 287,80.28 286.95,80.6 287,80.64 287.02,80.62 287.03,80.74 287.07,80.8 287.11,80.8 287.11,80.76 287.15,80.75 287.16,80.71 287.21,80.75 287.21,80.8 287.24,80.8 287.23,80.72 287.31,80.65 287.33,80.58 287.39,80.55 287.43,80.62 287.48,80.59 287.53,80.71 287.62,80.62 287.61,80.55 287.7,80.43ZM286.42,80.71 286.4,80.69 286.4,80.83 286.49,80.75 286.53,80.76 286.5,80.68 286.52,80.62 286.47,80.6 286.46,80.72 286.42,80.71ZM286.25,80.55 286.26,80.67 286.33,80.73 286.26,80.84 286.31,80.96 286.39,80.9 286.4,80.69 286.45,80.73 286.47,80.6 286.54,80.64 286.55,80.62 286.5,80.53 286.44,80.61 286.41,80.61 286.41,80.54 286.38,80.54 286.36,80.51 286.25,80.55ZM286.65,79.73 286.59,79.79 286.54,79.95 286.51,79.96 286.47,80.05 286.44,80.03 286.46,79.97 286.42,80.03 286.38,79.97 286.31,80.03 286.34,80.13 286.37,80.13 286.31,80.25 286.44,80.24 286.42,80.37 286.45,80.37 286.47,80.31 286.51,80.31 286.54,80.27 286.52,80.2 286.53,80.23 286.6,80.2 286.59,80.14 286.68,80.01 286.68,79.77 286.65,79.73ZM287.06,81.49 286.99,81.27 286.95,81.23 286.94,81.28 286.91,81.26 286.91,81.17 286.87,81.11 286.82,81.12 286.81,81.07 286.73,81.1 286.69,81.06 286.67,81.1 286.64,81.08 286.6,81.15 286.57,81.15 286.59,81.33 286.58,81.3 286.55,81.33 286.49,81.21 286.48,81.32 286.44,81.26 286.39,81.29 286.42,81.52 286.65,81.86 286.62,81.86 286.64,81.91 286.61,81.94 286.62,82 286.56,82.06 286.57,82.1 286.59,82.06 286.65,82.11 286.69,82.1 286.71,82.15 286.75,82.13 286.72,82.03 286.78,81.98 286.76,81.91 286.78,81.89 286.81,81.95 286.83,81.9 286.87,81.89 286.88,81.79 286.85,81.79 286.82,81.7 286.92,81.62 286.95,81.68 286.99,81.67 286.98,81.56 287.02,81.54 287.02,81.51 287.06,81.53 287.06,81.49ZM286.89,80.37 286.97,80.21 286.94,80.08 286.98,79.96 286.93,79.9 286.87,79.89 286.84,79.79 286.79,79.83 286.73,79.82 286.7,79.68 286.67,79.68 286.65,79.73 286.68,79.77 286.68,80.01 286.59,80.14 286.61,80.16 286.59,80.22 286.53,80.23 286.52,80.2 286.54,80.27 286.51,80.32 286.46,80.32 286.45,80.42 286.51,80.49 286.56,80.47 286.6,80.39 286.69,80.42 286.73,80.35 286.75,80.37 286.79,80.33 286.87,80.38 286.89,80.37ZM286.55,80.62 286.5,80.63 286.53,80.76 286.47,80.76 286.44,80.82 286.48,80.81 286.56,81.14 286.6,81.15 286.69,81.06 286.73,81.1 286.81,81.07 286.82,81.12 286.85,81.11 286.89,81.14 286.9,81.06 286.95,81.07 286.97,81.02 286.92,80.92 286.92,80.74 287,80.28 286.99,80.2 286.85,80.49 286.8,80.47 286.74,80.62 286.69,80.61 286.67,80.66 286.55,80.62ZM288.56,81.13 288.6,81.21 288.62,81.18 288.62,81.23 288.66,81.23 288.67,81.18 288.73,81.22 288.8,81.15 288.85,81.18 288.95,80.94 288.9,80.9 288.94,80.73 288.87,80.64 288.91,80.46 288.87,80.45 288.89,80.41 288.83,80.35 288.82,80.4 288.79,80.4 288.79,80.32 288.75,80.32 288.78,80.37 288.75,80.38 288.71,80.3 288.68,80.31 288.67,80.09 288.62,80.06 288.53,80.17 288.55,80.24 288.5,80.26 288.53,80.31 288.49,80.42 288.55,80.51 288.51,80.54 288.5,80.6 288.59,80.63 288.59,80.68 288.55,80.77 288.55,80.87 288.58,80.92 288.55,81.03 288.56,81.13ZM286.97,80.21 287.01,80.28 287.07,80.22 287.19,80.16 287.21,80.1 287.31,80.09 287.45,79.86 287.44,79.81 287.37,79.9 287.33,79.9 287.29,79.86 287.31,79.81 287.25,79.75 287.29,79.71 287.29,79.61 287.23,79.53 287.1,79.73 287.08,79.72 287.08,79.78 287.02,79.8 286.99,79.73 286.95,79.8 286.86,79.82 286.87,79.89 286.93,79.9 286.98,79.96 286.94,80.08 286.97,80.21ZM285.83,81.42 285.91,81.49 285.98,81.37 286.04,81.41 286.05,81.48 286.07,81.46 286.15,81.48 286.17,81.46 286.21,81.48 286.27,81.56 286.24,81.61 286.32,81.83 286.34,82.03 286.37,82.04 286.4,81.97 286.5,82.03 286.47,81.95 286.51,81.98 286.52,81.96 286.49,81.91 286.53,81.82 286.45,81.67 286.47,81.59 286.42,81.52 286.39,81.29 286.44,81.26 286.48,81.32 286.49,81.21 286.55,81.33 286.61,81.32 286.48,80.81 286.4,80.84 286.38,80.92 286.3,80.96 286.26,80.84 286.33,80.73 286.26,80.67 286.22,80.81 286.15,80.9 286.12,80.93 286.04,80.86 286.03,80.96 285.83,81.42ZM286.65,79.73 286.68,79.63 286.61,79.51 286.64,79.49 286.56,79.39 286.51,79.43 286.44,79.4 286.43,79.45 286.41,79.45 286.43,79.48 286.34,79.52 286.3,79.51 286.3,79.56 286.26,79.54 286.24,79.6 286.23,79.54 286.2,79.55 286.18,79.51 286.16,79.4 286.12,79.38 286.13,79.41 286.03,79.31 285.98,79.31 285.97,79.4 286.01,79.46 285.98,79.51 286.02,79.56 285.99,79.6 285.97,79.58 285.99,79.81 286.05,79.84 286.03,79.87 286.12,79.86 286.13,79.97 286.2,79.95 286.28,80.01 286.27,80.09 286.38,79.97 286.42,80.03 286.46,79.97 286.44,80.03 286.47,80.05 286.51,79.96 286.54,79.95 286.59,79.79 286.65,79.73ZM285.67,80.93 285.72,80.91 285.7,80.91 285.71,81.08 285.75,81.15 285.73,81.18 285.76,81.24 285.74,81.28 285.81,81.4 285.8,81.43 285.83,81.42 285.86,81.3 285.92,81.26 285.91,81.2 286.03,80.96 286.09,80.53 286.01,80.57 286,80.54 285.91,80.54 285.89,80.49 285.83,80.58 285.77,80.78 285.73,80.77 285.65,80.82 285.64,80.9 285.67,80.93ZM287.06,81.49 287.07,81.54 287.1,81.5 287.19,81.5 287.2,81.58 287.23,81.58 287.22,81.67 287.25,81.69 287.26,81.64 287.33,81.62 287.33,81.57 287.4,81.54 287.44,81.4 287.36,81.32 287.4,81.28 287.37,81.2 287.41,81.2 287.43,81.15 287.4,81.03 287.42,80.93 287.37,80.9 287.39,80.85 287.37,80.83 287.29,80.82 287.26,80.77 287.21,80.8 287.21,80.75 287.16,80.71 287.15,80.75 287.11,80.76 287.11,80.8 287.07,80.8 287.03,80.74 287.02,80.62 287,80.64 286.95,80.6 286.92,80.89 286.97,81.02 286.95,81.07 286.9,81.06 286.91,81.26 286.94,81.28 286.95,81.23 286.98,81.26 287.06,81.49ZM286.25,80.55 286.28,80.3 286.37,80.13 286.34,80.13 286.31,80.03 286.16,80.21 286.17,80.34 286.09,80.52 286.04,80.86 286.12,80.93 286.22,80.81 286.26,80.67 286.25,80.55ZM285.98,79.77 285.96,79.75 285.94,79.77 285.92,79.72 285.9,79.79 285.87,79.79 285.87,79.84 285.92,79.87 285.94,79.95 285.93,80.05 285.85,80.01 285.78,80.14 285.83,80.22 285.87,80.22 285.89,80.15 285.94,80.19 285.99,80.18 286,80.23 286.03,80.23 286,80.36 285.89,80.49 285.91,80.54 286,80.54 286.01,80.57 286.09,80.53 286.17,80.34 286.16,80.21 286.27,80.09 286.28,80.01 286.2,79.95 286.13,79.97 286.12,79.86 286.03,79.87 286.05,79.84 286,79.82 285.98,79.77ZM285.73,80.07 285.72,80.17 285.78,80.15 285.85,80.01 285.93,80.05 285.94,79.95 285.92,79.87 285.87,79.84 285.87,79.79 285.9,79.79 285.92,79.72 285.94,79.77 285.96,79.75 285.98,79.77 286,79.69 285.97,79.58 285.99,79.6 286.02,79.56 285.98,79.51 286.01,79.46 285.97,79.4 285.98,79.31 285.9,79.29 285.91,79.26 285.85,79.28 285.82,79.21 285.77,79.26 285.74,79.39 285.71,79.38 285.74,79.47 285.67,79.49 285.62,79.45 285.62,79.51 285.66,79.55 285.64,79.58 285.54,79.62 285.56,79.65 285.6,79.63 285.57,79.66 285.6,79.7 285.64,79.71 285.69,79.8 285.75,79.83 285.7,79.97 285.73,80.07ZM285.67,80.93 285.64,80.86 285.74,80.75 285.74,80.68 285.71,80.65 285.69,80.68 285.66,80.66 285.66,80.6 285.64,80.59 285.64,80.64 285.6,80.59 285.59,80.46 285.55,80.49 285.52,80.47 285.49,80.34 285.42,80.32 285.29,80.52 285.32,80.67 285.37,80.66 285.4,80.69 285.37,80.72 285.43,80.72 285.42,80.87 285.47,80.86 285.46,80.91 285.51,80.92 285.52,80.95 285.61,80.93 285.61,80.96 285.63,80.92 285.67,80.96 285.67,80.93ZM288.54,77.38 288.47,77.47 288.44,77.44 288.42,77.46 288.38,77.54 288.39,77.57 288.35,77.57 288.32,77.64 288.19,77.65 288.23,77.71 288.2,77.8 288.15,77.83 288.18,77.9 288.02,78.02 288.04,78.06 288.08,78.04 288.09,78.08 288.01,78.22 288.06,78.3 288,78.34 287.98,78.4 287.94,78.4 287.94,78.47 288.04,78.57 288.07,78.54 288.1,78.56 288.11,78.63 288.18,78.64 288.24,78.54 288.26,78.57 288.36,78.48 288.34,78.43 288.47,78.35 288.48,78.3 288.54,78.24 288.56,78.25 288.57,78.17 288.6,78.14 288.58,78.11 288.6,78.04 288.66,77.94 288.64,77.89 288.7,77.87 288.69,77.81 288.73,77.8 288.76,77.74 288.7,77.69 288.69,77.64 288.76,77.64 288.8,77.53 288.89,77.48 288.9,77.41 288.86,77.37 288.78,77.36 288.74,77.44 288.65,77.46 288.62,77.42 288.54,77.38ZM287.88,78.66 287.85,78.69 287.76,78.65 287.76,78.58 287.72,78.55 287.63,78.65 287.58,78.6 287.48,78.62 287.5,78.66 287.43,78.75 287.46,78.85 287.52,78.91 287.4,79.1 287.48,79.15 287.55,79.11 287.57,79.15 287.64,79.14 287.67,79.17 287.66,79.24 287.75,79.09 287.82,79.16 287.83,79.04 287.89,79.05 287.89,79.1 287.94,79.14 287.96,79.07 288.03,79.03 288.02,78.93 288.04,78.88 288.08,78.88 288.09,78.8 287.96,78.8 287.88,78.66ZM289.28,77.32 289.25,77.25 289.27,77.2 289.2,77.17 289.19,77.11 289.04,76.96 288.9,76.92 288.84,76.84 288.78,76.82 288.75,76.75 288.67,76.75 288.51,76.6 288.48,76.63 288.41,76.61 288.37,76.65 288.45,76.79 288.34,76.8 288.36,76.85 288.33,76.87 288.37,76.92 288.35,76.94 288.31,76.91 288.26,76.95 288.34,77.1 288.54,77.26 288.51,77.29 288.53,77.38 288.68,77.46 288.74,77.44 288.78,77.36 288.86,77.37 288.89,77.41 288.99,77.41 289,77.36 289.06,77.34 289.22,77.36 289.23,77.31 289.28,77.32ZM287.7,80.43 287.73,80.47 287.77,80.45 287.83,80.53 287.86,80.35 287.93,80.37 287.95,80.45 287.98,80.41 288.15,80.45 288.18,80.41 288.14,80.36 288.18,80.3 288.17,80.24 288.22,80.19 288.17,80.1 288.08,80.1 288.06,80.07 288.07,80.04 287.99,79.91 288.03,79.87 288.02,79.8 287.94,79.76 287.9,79.68 287.87,79.71 287.82,79.69 287.85,79.62 287.77,79.57 287.77,79.51 287.7,79.54 287.71,79.51 287.67,79.52 287.66,79.47 287.57,79.61 287.58,79.68 287.47,79.87 287.5,79.92 287.52,79.89 287.57,79.93 287.63,80.04 287.6,80.1 287.61,80.14 287.64,80.14 287.63,80.3 287.72,80.37 287.7,80.43ZM287.45,79.86 287.48,79.87 287.53,79.74 287.58,79.68 287.57,79.61 287.6,79.58 287.58,79.53 287.55,79.57 287.54,79.53 287.6,79.42 287.57,79.38 287.67,79.19 287.63,79.14 287.57,79.15 287.55,79.11 287.48,79.15 287.4,79.1 287.23,79.53 287.29,79.61 287.29,79.71 287.25,79.75 287.31,79.81 287.29,79.86 287.33,79.9 287.37,79.9 287.44,79.81 287.45,79.86ZM288.22,79.24 288.23,79.15 288.11,78.98 288.1,79.01 288.03,79.01 287.96,79.07 287.94,79.14 287.89,79.1 287.89,79.05 287.83,79.04 287.82,79.16 287.74,79.09 287.57,79.38 287.6,79.42 287.55,79.57 287.58,79.53 287.6,79.57 287.63,79.55 287.66,79.47 287.67,79.52 287.71,79.51 287.7,79.54 287.76,79.5 287.77,79.57 287.85,79.62 287.82,79.69 287.87,79.71 287.9,79.68 287.99,79.79 288.03,79.73 288.06,79.75 288.09,79.67 288.06,79.63 288.13,79.55 288.09,79.48 288.13,79.51 288.13,79.42 288.16,79.38 288.08,79.34 288.22,79.24ZM288.91,79 289.02,78.91 289.05,78.59 289.14,78.58 289.16,78.47 289.22,78.5 289.25,78.34 289.19,78.28 289.1,78.29 289.1,78.2 289.06,78.18 289.05,78.14 289.05,78.1 289.09,78.1 289.07,77.98 289.03,77.95 289.05,77.84 288.9,77.81 288.89,77.88 288.84,77.87 288.81,77.76 288.76,77.73 288.74,77.8 288.69,77.81 288.7,77.87 288.64,77.89 288.66,77.94 288.6,78.04 288.58,78.11 288.6,78.14 288.57,78.17 288.56,78.25 288.49,78.28 288.47,78.35 288.41,78.38 288.46,78.39 288.46,78.43 288.53,78.39 288.55,78.51 288.62,78.48 288.63,78.56 288.65,78.54 288.7,78.66 288.74,78.66 288.78,78.85 288.9,78.85 288.87,78.96 288.91,79ZM289.1,79.02 289.15,79.08 289.3,78.93 289.36,79.04 289.35,79.14 289.46,78.95 289.53,78.88 289.54,78.92 289.57,78.9 289.59,78.83 289.66,78.77 289.62,78.58 289.56,78.54 289.61,78.52 289.6,78.36 289.72,78.27 289.77,78.14 289.65,78.12 289.63,78.05 289.59,78.05 289.56,78.01 289.39,78.02 289.32,77.87 289.12,77.83 289.05,77.84 289.03,77.95 289.09,78.07 289.09,78.1 289.05,78.1 289.06,78.18 289.1,78.2 289.1,78.29 289.19,78.28 289.25,78.34 289.22,78.5 289.16,78.47 289.15,78.56 289.05,78.59 289.04,78.63 289.06,78.73 289.02,78.8 289.02,78.9 289.11,78.9 289.1,79.02ZM289.1,79 289.11,78.96 289.08,78.97 289.1,79ZM289.66,78.73 289.89,78.53 290.01,78.55 290.02,78.63 290.08,78.68 290.15,78.51 290.17,78.4 290.14,78.4 290.12,78.25 290.2,78.15 290.15,77.82 290.12,77.77 290.05,77.77 289.99,77.68 289.94,77.68 289.92,77.8 289.82,77.81 289.76,77.87 289.73,77.85 289.71,77.94 289.64,77.92 289.57,78.02 289.59,78.05 289.63,78.05 289.65,78.12 289.77,78.14 289.72,78.27 289.6,78.36 289.61,78.52 289.56,78.54 289.62,78.58 289.66,78.73ZM289.94,77.68 289.98,77.62 289.89,77.61 289.84,77.56 289.8,77.58 289.72,77.56 289.76,77.49 289.73,77.34 289.55,77.3 289.39,77.34 289.23,77.31 289.22,77.36 289.13,77.34 289.01,77.36 288.99,77.41 288.91,77.4 288.89,77.48 288.8,77.53 288.76,77.64 288.69,77.64 288.7,77.69 288.81,77.76 288.84,77.87 288.89,77.88 288.89,77.81 288.94,77.8 289.07,77.84 289.27,77.85 289.32,77.87 289.39,78.01 289.44,78.04 289.46,78.01 289.57,78.02 289.64,77.92 289.71,77.94 289.73,77.85 289.76,77.87 289.82,77.81 289.92,77.8 289.94,77.68ZM288.42,79.14 288.4,79.05 288.3,79.27 288.26,79.28 288.22,79.24 288.19,79.25 288.08,79.34 288.16,79.38 288.13,79.42 288.13,79.51 288.09,79.48 288.13,79.55 288.06,79.63 288.09,79.67 288.06,79.75 288.03,79.73 288,79.78 288.03,79.87 287.99,79.91 288.07,80.04 288.06,80.07 288.08,80.1 288.17,80.1 288.22,80.19 288.17,80.24 288.16,80.38 288.21,80.32 288.23,80.23 288.37,80.28 288.39,80.07 288.43,80.04 288.52,80.06 288.54,79.86 288.52,79.76 288.58,79.48 288.46,79.33 288.4,79.3 288.42,79.14ZM288.72,82.09 288.78,82.18 288.77,82.35 288.73,82.4 288.76,82.53 288.82,82.45 288.84,82.51 288.92,82.49 288.99,82.58 289.03,82.49 289.09,82.54 289.08,82.45 289.14,82.34 289.15,82.2 289.19,82.12 289.27,82.09 289.27,82.02 289.32,81.96 289.3,81.89 289.2,81.93 289.18,81.9 289.27,81.82 289.25,81.79 289.3,81.72 289.24,81.67 289.24,81.51 289.09,81.61 288.95,81.91 288.88,81.9 288.82,81.93 288.72,82.09ZM289.24,81.51 289.31,81.24 289.24,81.21 289.18,81.08 289.14,81.09 289.11,81.02 289.14,80.94 289.11,80.91 289.11,80.8 289.06,80.74 289.03,80.81 289,80.8 288.99,80.84 288.91,80.88 288.95,80.94 288.85,81.18 288.8,81.15 288.73,81.22 288.67,81.18 288.66,81.23 288.62,81.23 288.62,81.18 288.6,81.21 288.56,81.13 288.31,81.34 288.35,81.44 288.35,81.61 288.39,81.65 288.33,81.81 288.47,81.89 288.56,81.84 288.63,81.87 288.61,82.02 288.57,82.04 288.61,82.17 288.58,82.31 288.61,82.34 288.67,82.32 288.66,82.25 288.7,82.22 288.65,82.12 288.72,82.09 288.82,81.93 288.88,81.9 288.95,81.91 289.09,81.61 289.24,81.51ZM288.31,81.34 288.52,81.19 288.57,81.1 288.55,81.03 288.58,80.92 288.55,80.87 288.55,80.77 288.59,80.68 288.59,80.63 288.49,80.58 288.55,80.53 288.49,80.42 288.53,80.31 288.44,80.24 288.44,80.19 288.42,80.19 288.42,80.13 288.39,80.1 288.37,80.28 288.23,80.23 288.16,80.45 288.07,80.43 288.07,80.53 288.02,80.59 287.98,80.8 288.01,81 287.94,81.07 287.9,81.07 287.89,81.21 287.82,81.29 287.81,81.36 287.87,81.4 287.89,81.33 287.93,81.29 288.02,81.28 288.07,81.21 288.13,81.26 288.2,81.23 288.24,81.3 288.29,81.21 288.31,81.34Z","polys":[["cn/municipality/cq/yuzhong","M286.588,80.493 286.572,80.506 286.545,80.5 286.53,80.521 286.502,80.514 286.483,80.527 286.496,80.529 286.501,80.555 286.532,80.556 286.539,80.539 286.584,80.528 286.588,80.493Z",286.5404,80.5257,286.4828,80.4932,286.5882,80.5562],["cn/municipality/cq/jiangbei","M286.462,80.439 286.452,80.471 286.488,80.517 286.53,80.521 286.545,80.5 286.572,80.506 286.588,80.493 286.58,80.465 286.59,80.437 286.602,80.428 286.623,80.429 286.633,80.463 286.642,80.47 286.656,80.463 286.673,80.501 286.684,80.507 286.741,80.466 286.749,80.439 286.767,80.435 286.792,80.445 286.801,80.467 286.821,80.463 286.85,80.487 286.894,80.366 286.878,80.363 286.866,80.381 286.851,80.362 286.826,80.363 286.822,80.345 286.793,80.334 286.783,80.358 286.754,80.374 286.745,80.347 286.741,80.359 286.735,80.351 286.724,80.391 286.713,80.381 286.709,80.404 286.687,80.416 286.648,80.396 286.596,80.394 286.573,80.421 286.562,80.466 286.55,80.478 286.53,80.469 286.507,80.491 286.486,80.472 286.492,80.452 286.482,80.431 286.462,80.439Z",286.707,80.4311,286.4519,80.3345,286.8937,80.5211],["cn/municipality/cq/shapingba","M286.483,80.527 286.494,80.518 286.452,80.471 286.463,80.427 286.453,80.421 286.452,80.403 286.468,80.383 286.47,80.365 286.458,80.349 286.449,80.374 286.424,80.366 286.443,80.238 286.418,80.229 286.409,80.245 286.367,80.233 286.365,80.25 286.327,80.261 286.318,80.246 286.306,80.249 286.297,80.293 286.286,80.306 286.28,80.298 286.279,80.337 286.288,80.357 286.279,80.373 286.288,80.398 286.279,80.395 286.273,80.405 286.282,80.411 286.26,80.462 286.253,80.55 286.264,80.561 286.294,80.552 286.297,80.536 286.306,80.542 286.313,80.532 286.334,80.533 286.356,80.51 286.38,80.529 286.379,80.544 286.395,80.528 286.404,80.541 286.414,80.538 286.408,80.609 286.427,80.602 286.443,80.607 286.46,80.551 286.483,80.541 286.483,80.527Z",286.3682,80.4145,286.2534,80.2286,286.494,80.6091],["cn/municipality/cq/nanan","M286.801,80.467 286.792,80.445 286.767,80.435 286.749,80.439 286.741,80.466 286.684,80.507 286.673,80.501 286.656,80.463 286.642,80.47 286.633,80.463 286.623,80.429 286.602,80.428 286.59,80.437 286.58,80.465 286.59,80.515 286.584,80.528 286.539,80.539 286.534,80.591 286.552,80.617 286.57,80.621 286.579,80.643 286.587,80.638 286.596,80.652 286.607,80.637 286.628,80.649 286.643,80.643 286.655,80.654 286.659,80.646 286.673,80.66 286.689,80.645 286.683,80.633 286.693,80.615 286.705,80.625 286.739,80.618 286.801,80.467Z",286.6606,80.5461,286.5342,80.4277,286.8012,80.6601],["cn/municipality/cq/dazu","M285.483,80.334 285.509,80.395 285.506,80.437 285.518,80.471 285.537,80.464 285.55,80.492 285.561,80.467 285.591,80.465 285.602,80.495 285.583,80.576 285.593,80.572 285.596,80.592 285.62,80.591 285.637,80.638 285.646,80.619 285.641,80.59 285.648,80.607 285.663,80.599 285.653,80.621 285.657,80.646 285.687,80.678 285.715,80.651 285.735,80.68 285.728,80.713 285.734,80.721 285.723,80.75 285.741,80.75 285.729,80.769 285.748,80.787 285.768,80.777 285.771,80.734 285.803,80.692 285.835,80.557 285.855,80.539 285.877,80.537 285.874,80.521 285.924,80.457 285.97,80.382 285.983,80.344 285.997,80.355 286.037,80.263 286.026,80.251 286.028,80.23 286.001,80.231 285.991,80.183 285.977,80.177 285.944,80.19 285.922,80.172 285.905,80.176 285.907,80.161 285.894,80.151 285.888,80.192 285.869,80.219 285.831,80.217 285.821,80.194 285.807,80.197 285.808,80.179 285.789,80.164 285.778,80.138 285.764,80.165 285.746,80.153 285.714,80.171 285.736,80.126 285.725,80.107 285.738,80.087 285.733,80.065 285.719,80.071 285.709,80.095 285.678,80.075 285.662,80.095 285.656,80.089 285.641,80.1 285.618,80.087 285.604,80.13 285.588,80.121 285.58,80.169 285.588,80.177 285.572,80.201 285.575,80.237 285.564,80.247 285.566,80.267 285.549,80.247 285.543,80.264 285.55,80.27 285.53,80.292 285.539,80.31 285.528,80.314 285.52,80.298 285.499,80.289 285.49,80.273 285.482,80.276 285.473,80.292 285.483,80.334Z",285.7427,80.3768,285.4734,80.0652,286.0368,80.7872],["cn/municipality/cq/wulong","M287.402,81.065 287.428,81.055 287.441,81.036 287.464,81.049 287.462,81.076 287.473,81.085 287.515,81.051 287.532,81.049 287.553,81.015 287.566,81.011 287.589,81.116 287.601,81.119 287.607,81.093 287.63,81.093 287.659,81.097 287.664,81.12 287.699,81.129 287.708,81.11 287.719,81.107 287.725,81.069 287.752,81.043 287.76,81.075 287.811,81.133 287.785,81.268 287.824,81.287 287.85,81.28 287.875,81.254 287.873,81.227 287.889,81.212 287.884,81.181 287.895,81.165 287.899,81.066 287.912,81.057 287.943,81.074 287.97,81.044 287.998,80.988 288.006,80.999 288.01,80.972 287.997,80.95 288.003,80.872 287.977,80.801 287.993,80.75 287.99,80.722 288.013,80.674 288.015,80.592 288.074,80.526 288.066,80.487 288.084,80.467 288.068,80.43 288.056,80.419 288.024,80.422 287.98,80.41 287.95,80.448 287.934,80.368 287.857,80.351 287.843,80.371 287.845,80.408 287.832,80.462 287.839,80.495 287.826,80.532 287.819,80.518 287.807,80.518 287.804,80.505 287.792,80.508 287.796,80.498 287.769,80.481 287.781,80.477 287.768,80.454 287.757,80.447 287.732,80.472 287.702,80.428 287.651,80.52 287.608,80.551 287.621,80.623 287.596,80.627 287.574,80.669 287.553,80.676 287.533,80.712 287.514,80.656 287.476,80.589 287.432,80.623 287.427,80.59 287.392,80.553 287.329,80.585 287.306,80.65 287.261,80.704 287.228,80.72 287.227,80.736 287.242,80.777 287.263,80.771 287.272,80.808 287.31,80.828 287.318,80.824 287.323,80.836 287.35,80.825 287.392,80.855 287.373,80.896 287.392,80.91 287.389,80.922 287.404,80.92 287.422,80.932 287.401,80.97 287.395,81.034 287.402,81.065Z",287.7096,80.7862,287.2267,80.3507,288.084,81.2874]]},"cn/sichuan/cd":{"vb":[283.0327,77.7886,1.6038,1.3365],"bg":"M284.05,78.75 284.04,78.78 284,78.74 284,78.79 283.95,78.8 284.05,78.88 284.06,78.85 284.09,78.87 284.07,78.8 284.14,78.75 284.09,78.67 284.06,78.7 284.1,78.74 284.07,78.77 284.05,78.75ZM284.24,78.84 284.15,78.87 284.16,78.94 284.14,78.95 284.2,79.15 284.25,79.17 284.29,79.11 284.33,79.13 284.33,79.1 284.34,79.15 284.39,79.14 284.41,78.98 284.45,78.92 284.45,78.89 284.43,78.92 284.44,78.85 284.41,78.86 284.32,78.79 284.27,78.8 284.24,78.84ZM284.19,78.51 284.16,78.58 284.24,78.6 284.27,78.76 284.32,78.76 284.4,78.85 284.48,78.88 284.47,78.71 284.38,78.7 284.35,78.63 284.38,78.56 284.35,78.52 284.32,78.54 284.19,78.51ZM284.14,78.76 284.23,78.81 284.24,78.86 284.27,78.8 284.33,78.79 284.32,78.76 284.26,78.75 284.23,78.59 284.17,78.59 284.19,78.51 284.08,78.5 284.05,78.43 283.96,78.5 283.9,78.49 283.94,78.52 283.94,78.6 284.04,78.7 284.03,78.73 284.08,78.76 284.1,78.73 284.06,78.69 284.09,78.67 284.14,78.76ZM283.72,78.59 283.69,78.55 283.76,78.88 283.79,78.94 283.84,78.95 283.87,78.88 283.89,78.9 283.93,78.88 283.9,78.85 283.95,78.79 283.8,78.7 283.72,78.59ZM283.95,78.89 283.9,78.88 283.88,78.9 283.87,78.88 283.85,78.94 283.79,78.94 283.82,79.07 283.83,79.11 283.91,79.14 283.93,79.25 283.92,79.33 284,79.47 284.05,79.46 284.13,79.52 284.27,79.18 284.2,79.15 284.14,79.02 284.11,79.05 284.09,79.02 284.08,79.06 284.02,79.07 284.03,79.01 283.97,79.01 283.95,78.89ZM284,78.74 283.94,78.71 283.98,78.64 283.94,78.58 283.94,78.52 283.77,78.44 283.76,78.55 283.72,78.59 283.73,78.62 283.8,78.7 283.95,78.79 284,78.79 284,78.74ZM283.96,78.7 284.04,78.78 284.05,78.7 284.02,78.65 283.98,78.64 283.96,78.7ZM283.92,79.33 283.93,79.25 283.91,79.14 283.8,79.09 283.8,79.12 283.74,79.13 283.71,79.22 283.76,79.33 283.73,79.37 283.87,79.33 283.91,79.37 283.92,79.33ZM284.88,79.11 284.89,79.04 284.86,78.99 284.82,79.01 284.85,78.91 284.82,78.91 284.79,78.79 284.75,78.78 284.73,78.71 284.71,78.72 284.7,78.64 284.52,78.55 284.51,78.48 284.47,78.45 284.39,78.49 284.37,78.47 284.35,78.53 284.39,78.58 284.35,78.63 284.38,78.7 284.47,78.71 284.49,78.85 284.48,78.88 284.44,78.87 284.43,78.92 284.45,78.89 284.45,78.92 284.42,78.97 284.49,78.98 284.58,78.91 284.7,78.98 284.69,79.04 284.77,79.14 284.81,79.11 284.88,79.11ZM283.12,78.68 283.07,78.66 282.99,78.72 283.03,78.82 283.07,78.8 283.12,78.87 283.16,79.08 283.25,79.12 283.35,79.04 283.43,79.08 283.46,79.14 283.52,79.15 283.56,79.22 283.63,79.23 283.62,79.19 283.66,79.16 283.72,79.21 283.76,79.12 283.75,79.07 283.72,79.03 283.63,79.11 283.63,79.05 283.56,79.07 283.55,78.86 283.52,78.82 283.41,78.77 283.36,78.77 283.34,78.81 283.32,78.78 283.27,78.8 283.24,78.74 283.2,78.77 283.17,78.76 283.12,78.68ZM283.44,79.69 283.46,79.72 283.45,79.66 283.47,79.67 283.48,79.71 283.54,79.63 283.53,79.6 283.61,79.57 283.63,79.54 283.65,79.56 283.69,79.44 283.65,79.39 283.57,79.4 283.56,79.36 283.43,79.37 283.33,79.43 283.32,79.51 283.37,79.53 283.36,79.66 283.4,79.72 283.44,79.69ZM284.15,78.51 284.17,78.39 284.02,78.23 284.01,78.12 283.95,78.08 283.89,77.93 283.93,77.86 283.9,77.76 283.83,77.77 283.79,77.74 283.68,77.84 283.72,77.97 283.68,78.07 283.79,78.26 283.73,78.28 283.78,78.44 283.83,78.49 283.95,78.51 284.05,78.43 284.08,78.5 284.15,78.51ZM283.68,79.46 283.77,79.39 283.73,79.37 283.76,79.33 283.7,79.19 283.65,79.16 283.63,79.23 283.56,79.22 283.52,79.15 283.46,79.14 283.43,79.08 283.35,79.04 283.25,79.12 283.18,79.08 283.12,79.22 283.13,79.32 283.06,79.41 283.08,79.53 283.15,79.55 283.18,79.49 283.22,79.55 283.25,79.5 283.43,79.37 283.56,79.36 283.57,79.4 283.66,79.4 283.68,79.46ZM283.43,78.56 283.31,78.66 283.26,78.61 283.18,78.61 283.12,78.71 283.2,78.77 283.24,78.74 283.27,78.8 283.32,78.78 283.34,78.81 283.37,78.77 283.5,78.8 283.55,78.86 283.56,79.07 283.63,79.05 283.63,79.11 283.72,79.03 283.76,79.12 283.8,79.12 283.82,79.01 283.73,78.75 283.68,78.71 283.61,78.73 283.6,78.66 283.43,78.56ZM284.23,79.44 284.27,79.54 284.36,79.58 284.43,79.73 284.49,79.58 284.56,79.57 284.6,79.5 284.65,79.5 284.65,79.44 284.69,79.45 284.72,79.4 284.8,79.45 284.85,79.41 284.83,79.32 284.85,79.35 284.9,79.3 284.87,79.29 284.88,79.11 284.81,79.11 284.77,79.14 284.69,79.04 284.7,78.98 284.58,78.91 284.49,78.98 284.42,78.97 284.39,79.14 284.34,79.15 284.33,79.1 284.33,79.13 284.29,79.11 284.26,79.15 284.27,79.19 284.19,79.37 284.23,79.4 284.23,79.44Z","polys":[["cn/sichuan/cd/jinjiang","M284.06,78.902 284.088,78.911 284.094,78.927 284.085,78.937 284.087,78.967 284.074,79.015 284.109,79.017 284.11,79.051 284.127,79.049 284.125,79.029 284.138,79.021 284.149,79.03 284.164,79.026 284.168,79.012 284.163,79.017 284.159,79.007 284.172,78.985 284.157,78.983 284.159,78.966 284.124,78.94 284.128,78.921 284.089,78.893 284.092,78.87 284.069,78.881 284.06,78.902Z",284.1151,78.9701,284.06,78.87,284.1716,79.051],["cn/sichuan/cd/qingyang","M284.09,78.868 284.063,78.85 284.047,78.879 284.034,78.869 284.033,78.854 284.005,78.845 284.009,78.825 283.99,78.818 283.991,78.83 283.981,78.835 283.971,78.808 283.944,78.789 283.937,78.799 283.931,78.794 283.931,78.812 283.896,78.854 283.924,78.871 283.928,78.884 283.953,78.885 283.959,78.877 283.97,78.88 283.969,78.889 283.991,78.882 283.994,78.891 284,78.882 284.008,78.894 284.019,78.887 284.022,78.896 284.06,78.902 284.069,78.881 284.09,78.868Z",283.9813,78.8541,283.8962,78.7887,284.0896,78.9023],["cn/sichuan/cd/wuhou","M283.95,78.885 283.962,78.935 283.956,78.956 283.967,78.962 283.966,78.996 283.957,78.99 283.966,79.009 283.978,79.013 283.987,78.994 284.006,79.006 284.007,78.993 284.016,78.994 284.035,79.012 284.011,79.06 284.02,79.075 284.044,79.075 284.053,79.066 284.064,79.076 284.08,79.065 284.075,79.049 284.085,79.037 284.074,79.011 284.087,78.967 284.085,78.937 284.094,78.927 284.088,78.911 284.054,78.895 284.022,78.896 284.019,78.887 284.008,78.894 284,78.882 283.994,78.891 283.991,78.882 283.969,78.889 283.97,78.88 283.959,78.877 283.95,78.885Z",284.0256,78.9648,283.9498,78.8771,284.0942,79.0756],["cn/sichuan/cd/chenghua","M284.09,78.868 284.096,78.876 284.089,78.893 284.128,78.921 284.129,78.944 284.162,78.944 284.164,78.914 284.149,78.873 284.159,78.881 284.164,78.863 284.174,78.869 284.199,78.847 284.236,78.843 284.223,78.815 284.229,78.806 284.215,78.804 284.21,78.814 284.189,78.805 284.188,78.786 284.181,78.791 284.177,78.779 284.166,78.788 284.164,78.77 284.137,78.771 284.14,78.759 284.127,78.751 284.127,78.765 284.115,78.779 284.104,78.778 284.089,78.804 284.072,78.804 284.072,78.797 284.072,78.827 284.093,78.828 284.09,78.868Z",284.144,78.8411,284.0717,78.751,284.2363,78.9444],["cn/sichuan/cd/dujiangyan","M283.433,78.56 283.471,78.576 283.479,78.594 283.497,78.593 283.504,78.612 283.542,78.623 283.549,78.647 283.563,78.642 283.596,78.663 283.61,78.692 283.604,78.717 283.611,78.732 283.681,78.714 283.704,78.725 283.717,78.752 283.73,78.751 283.715,78.653 283.688,78.554 283.694,78.552 283.716,78.585 283.731,78.578 283.736,78.561 283.76,78.554 283.748,78.531 283.767,78.494 283.767,78.448 283.783,78.437 283.783,78.41 283.751,78.36 283.754,78.337 283.74,78.292 283.727,78.279 283.785,78.258 283.767,78.254 283.764,78.229 283.748,78.211 283.735,78.165 283.74,78.137 283.721,78.131 283.685,78.07 283.696,78.021 283.721,77.984 283.723,77.966 283.709,77.932 283.711,77.91 283.695,77.88 283.697,77.865 283.679,77.838 283.657,77.862 283.644,77.858 283.627,77.871 283.607,77.861 283.595,77.874 283.57,77.88 283.58,77.95 283.569,77.993 283.581,78.016 283.583,78.097 283.565,78.121 283.526,78.231 283.52,78.286 283.505,78.32 283.517,78.336 283.519,78.416 283.465,78.467 283.451,78.539 283.433,78.56Z",283.6308,78.3314,283.4329,77.8381,283.7852,78.7518]]},"cn/sichuan/dy":{"vb":[284.0624,78.1457,0.4919,0.4099],"bg":"M284.58,78.08 284.49,78.04 284.35,77.86 284.25,78.06 284.28,78.17 284.41,78.36 284.5,78.33 284.52,78.23 284.57,78.2 284.54,78.15 284.58,78.08ZM284.34,77.81 284.33,77.83 284.37,77.9 284.41,77.91 284.53,78.08 284.55,78.06 284.58,78.08 284.59,78.02 284.64,78.06 284.71,78 284.71,77.98 284.68,77.98 284.65,77.89 284.59,77.85 284.59,77.79 284.53,77.73 284.46,77.82 284.34,77.81ZM284.5,78.47 284.53,78.5 284.52,78.55 284.7,78.64 284.71,78.72 284.73,78.71 284.75,78.78 284.79,78.79 284.82,78.91 284.85,78.91 284.82,79.01 284.86,79 284.88,78.93 284.89,78.97 284.92,78.93 284.93,78.97 284.96,78.96 284.98,79.08 285.08,79.06 285.18,78.83 285.11,78.74 285.01,78.68 284.99,78.57 284.97,78.61 284.93,78.46 284.84,78.46 284.82,78.29 284.78,78.24 284.79,78.19 284.72,78.14 284.74,77.97 284.64,78.06 284.59,78.02 284.59,78.09 284.54,78.15 284.57,78.2 284.52,78.23 284.5,78.34 284.45,78.34 284.5,78.47ZM283.92,77.58 283.9,77.62 283.85,77.58 283.8,77.68 283.8,77.74 283.83,77.77 283.9,77.76 283.93,77.86 283.89,77.93 283.93,77.98 283.93,78.04 284.01,78.12 284.02,78.23 284.09,78.32 284.16,78.34 284.14,78.29 284.19,78.28 284.23,78.18 284.28,78.16 284.04,77.99 284.03,77.76 284,77.73 283.99,77.66 283.94,77.65 283.92,77.58ZM283.92,77.58 283.94,77.65 283.99,77.66 284,77.73 284.03,77.76 284.04,77.99 284.27,78.16 284.25,78.06 284.32,77.94 284.34,77.81 284.2,77.62 284.16,77.61 284.16,77.56 284.1,77.44 284.12,77.37 284.04,77.35 283.93,77.43 283.92,77.58Z","polys":[["cn/sichuan/dy/guanghan","M284.122,78.336 284.117,78.354 284.154,78.373 284.169,78.401 284.166,78.452 284.143,78.491 284.15,78.509 284.168,78.501 284.188,78.514 284.202,78.509 284.229,78.536 284.26,78.52 284.267,78.53 284.289,78.524 284.321,78.54 284.347,78.52 284.352,78.525 284.371,78.473 284.388,78.492 284.396,78.466 284.403,78.473 284.427,78.464 284.445,78.468 284.466,78.453 284.499,78.474 284.477,78.377 284.467,78.371 284.448,78.381 284.451,78.333 284.421,78.342 284.414,78.356 284.402,78.32 284.384,78.321 284.369,78.302 284.36,78.304 284.354,78.279 284.276,78.161 284.275,78.173 284.253,78.184 284.233,78.18 284.229,78.219 284.195,78.255 284.189,78.278 284.177,78.284 284.166,78.277 284.143,78.295 284.17,78.339 284.122,78.336Z",284.2925,78.379,284.1174,78.1609,284.4992,78.5404]]},"cn/zhejiang/hz":{"vb":[299.5195,78.9925,0.9358,0.7798],"bg":"M300.22,79.51 300.13,79.58 300.15,79.66 300.18,79.63 300.22,79.65 300.22,79.51ZM300.66,79.53 300.57,79.52 300.56,79.47 300.5,79.5 300.44,79.42 300.36,79.49 300.29,79.43 300.25,79.45 300.22,79.51 300.22,79.65 300.18,79.63 300.15,79.66 300.18,79.7 300.14,79.74 300.13,79.84 300.1,79.89 300.08,80.02 300.1,80.09 300.17,79.98 300.19,80 300.22,79.94 300.27,79.98 300.31,79.97 300.36,79.9 300.33,79.72 300.29,79.71 300.3,79.66 300.33,79.67 300.38,79.63 300.4,79.67 300.42,79.63 300.45,79.66 300.48,79.6 300.59,79.64 300.66,79.53ZM300,79.59 299.94,79.62 299.93,79.58 299.86,79.59 299.77,79.74 299.7,79.72 299.66,79.67 299.62,79.68 299.57,79.57 299.5,79.65 299.44,79.66 299.46,79.68 299.44,79.73 299.51,79.76 299.5,79.83 299.54,79.85 299.54,79.89 299.6,79.9 299.63,79.97 299.67,79.97 299.71,80.07 299.82,80.04 299.85,80.09 299.89,80.09 299.86,80.18 299.93,80.24 299.98,80.2 300.01,80.22 300.04,80.12 300.1,80.13 300.11,80.09 300.08,80.02 300.15,79.73 300.08,79.74 300.03,79.72 300,79.69 300.02,79.61 300,79.59ZM299.24,79.93 299.26,79.95 299.25,79.86 299.29,79.84 299.31,79.87 299.33,79.85 299.43,79.87 299.42,79.77 299.46,79.69 299.44,79.66 299.5,79.65 299.56,79.57 299.62,79.68 299.66,79.67 299.7,79.72 299.78,79.74 299.83,79.66 299.87,79.46 299.83,79.46 299.83,79.4 299.8,79.42 299.8,79.35 299.75,79.28 299.68,79.25 299.63,79.27 299.65,79.2 299.59,79.24 299.55,79.21 299.51,79.27 299.45,79.25 299.36,79.34 299.33,79.31 299.3,79.32 299.25,79.36 299.23,79.43 299.09,79.38 299.06,79.41 298.95,79.33 298.88,79.39 298.88,79.49 298.93,79.56 298.85,79.63 298.9,79.64 298.87,79.71 298.9,79.84 299.03,79.81 299.04,79.84 299.11,79.84 299.12,79.89 299.24,79.93ZM300.29,79.43 300.35,79.49 300.44,79.42 300.5,79.5 300.56,79.47 300.57,79.52 300.66,79.53 300.72,79.44 300.7,79.3 300.63,79.28 300.45,79.3 300.41,79.39 300.38,79.35 300.4,79.29 300.36,79.31 300.3,79.35 300.29,79.43ZM300.34,79.31 300.31,79.27 300.34,79.22 300.32,79.09 300.28,79.11 300.2,79.1 300.15,79.17 300.13,79.29 300.17,79.31 300.19,79.27 300.23,79.28 300.23,79.36 300.29,79.39 300.3,79.35 300.34,79.31ZM299.44,79.73 299.43,79.87 299.33,79.85 299.31,79.87 299.29,79.84 299.25,79.86 299.26,79.95 299.18,79.94 299.23,79.99 299.18,80.08 299.27,80.11 299.29,80.26 299.35,80.28 299.38,80.2 299.4,80.24 299.42,80.22 299.49,80.27 299.57,80.23 299.62,80.37 299.67,80.37 299.7,80.47 299.73,80.43 299.77,80.45 299.79,80.37 299.84,80.33 299.9,80.36 299.97,80.35 299.86,80.18 299.89,80.09 299.85,80.09 299.82,80.04 299.71,80.06 299.67,79.97 299.63,79.97 299.61,79.91 299.55,79.9 299.54,79.85 299.51,79.84 299.51,79.76 299.44,79.73ZM298.9,79.83 298.89,79.95 298.84,79.95 298.84,80.02 298.75,80.09 298.72,80.29 298.65,80.39 298.57,80.4 298.5,80.49 298.5,80.57 298.38,80.58 298.34,80.63 298.46,80.81 298.52,80.8 298.52,80.83 298.6,80.85 298.64,80.94 298.61,80.92 298.63,81.05 298.72,81.06 298.87,80.86 299.03,80.78 299.11,80.68 299.18,80.67 299.2,80.56 299.23,80.57 299.29,80.5 299.23,80.48 299.25,80.41 299.31,80.37 299.35,80.28 299.29,80.26 299.27,80.11 299.25,80.12 299.18,80.08 299.23,79.99 299.18,79.94 299.23,79.92 299.12,79.89 299.11,79.85 299.04,79.84 299.03,79.81 298.9,79.83ZM299.77,80.46 299.73,80.43 299.7,80.47 299.67,80.37 299.62,80.37 299.57,80.23 299.49,80.27 299.42,80.22 299.4,80.24 299.38,80.2 299.31,80.37 299.25,80.41 299.23,80.48 299.29,80.5 299.23,80.57 299.2,80.56 299.19,80.65 299.11,80.68 299.03,80.78 298.9,80.85 298.96,80.9 299,81.03 299.13,80.99 299.19,81.03 299.19,81 299.21,81 299.2,80.91 299.24,80.97 299.27,80.97 299.35,80.87 299.33,80.75 299.38,80.7 299.41,80.75 299.44,80.71 299.48,80.85 299.51,80.84 299.54,80.79 299.62,80.79 299.64,80.7 299.68,80.72 299.71,80.7 299.72,80.59 299.75,80.57 299.72,80.54 299.76,80.51 299.77,80.46Z","polys":[["cn/zhejiang/hz/hz-shangcheng","M300.293,79.393 300.273,79.385 300.282,79.373 300.278,79.359 300.264,79.376 300.261,79.36 300.244,79.35 300.235,79.355 300.247,79.323 300.235,79.302 300.24,79.286 300.229,79.277 300.209,79.302 300.215,79.325 300.2,79.34 300.212,79.348 300.212,79.365 300.198,79.383 300.207,79.386 300.2,79.398 300.188,79.403 300.188,79.478 300.157,79.478 300.16,79.523 300.147,79.548 300.139,79.548 300.14,79.574 300.197,79.539 300.253,79.451 300.294,79.431 300.293,79.393Z",300.2191,79.4318,300.1394,79.2772,300.2938,79.574],["cn/zhejiang/hz/hz-gongshu","M300.086,79.369 300.096,79.378 300.107,79.427 300.141,79.425 300.157,79.478 300.188,79.478 300.188,79.403 300.207,79.386 300.197,79.386 300.211,79.368 300.212,79.348 300.2,79.34 300.215,79.325 300.209,79.302 300.221,79.287 300.192,79.273 300.168,79.31 300.153,79.296 300.146,79.304 300.129,79.293 300.137,79.351 300.124,79.362 300.106,79.351 300.086,79.369Z",300.1609,79.3728,300.0858,79.2733,300.2213,79.4779],["cn/zhejiang/hz/hz-xihu","M299.996,79.591 300.013,79.591 300.019,79.615 300,79.688 300.016,79.688 300.045,79.731 300.06,79.722 300.085,79.743 300.109,79.74 300.13,79.712 300.147,79.728 300.182,79.704 300.178,79.686 300.139,79.649 300.125,79.612 300.127,79.589 300.14,79.574 300.139,79.548 300.147,79.548 300.16,79.523 300.154,79.451 300.141,79.425 300.107,79.427 300.096,79.378 300.067,79.333 300.024,79.344 300.022,79.398 300.031,79.416 300.042,79.409 300.054,79.417 300.05,79.454 300.056,79.455 300.059,79.485 300.041,79.515 300.017,79.527 300.018,79.539 300.007,79.533 300.017,79.546 300.007,79.55 300.009,79.57 299.996,79.591Z",300.0836,79.5622,299.9963,79.3335,300.1822,79.7434],["cn/zhejiang/hz/hz-yuhang","M300.129,79.293 300.131,79.238 300.15,79.2 300.146,79.145 300.111,79.155 300.097,79.139 300.099,79.126 300.068,79.125 300.059,79.159 300.065,79.223 300.046,79.227 300.042,79.218 300.012,79.214 300.004,79.202 299.987,79.199 299.96,79.22 299.951,79.202 299.932,79.195 299.925,79.176 299.909,79.184 299.874,79.178 299.881,79.155 299.867,79.153 299.849,79.115 299.836,79.125 299.818,79.105 299.794,79.111 299.766,79.099 299.769,79.044 299.729,79.043 299.712,79.021 299.694,79.033 299.709,79.107 299.695,79.19 299.709,79.217 299.681,79.255 299.723,79.285 299.736,79.274 299.756,79.284 299.75,79.295 299.771,79.303 299.805,79.353 299.8,79.419 299.808,79.422 299.833,79.405 299.829,79.462 299.865,79.455 299.868,79.49 299.836,79.566 299.853,79.6 299.895,79.573 299.904,79.582 299.93,79.581 299.939,79.624 299.965,79.604 299.988,79.6 300.009,79.57 300.007,79.55 300.017,79.546 300.007,79.533 300.018,79.539 300.017,79.527 300.041,79.515 300.059,79.485 300.056,79.455 300.05,79.454 300.054,79.417 300.042,79.409 300.031,79.416 300.022,79.398 300.024,79.344 300.067,79.333 300.086,79.369 300.106,79.351 300.124,79.362 300.137,79.351 300.129,79.293Z",299.9147,79.3161,299.6811,79.0213,300.1498,79.6245]]},"cn/shaanxi/baoji":{"vb":[285.9355,72.2499,1.903,1.5858],"bg":"M287.21,73.11 287.13,73.11 286.91,72.84 286.84,72.91 286.84,73.08 286.8,73.04 286.75,73.05 286.71,72.98 286.68,73.05 286.62,73.02 286.56,73.04 286.5,72.97 286.47,73.01 286.42,72.98 286.31,73.08 286.34,73.12 286.33,73.18 286.4,73.19 286.47,73.16 286.6,73.26 286.64,73.36 286.72,73.4 286.69,73.45 286.74,73.54 286.77,73.5 286.85,73.53 286.9,73.5 286.91,73.39 286.95,73.35 286.9,73.23 286.91,73.18 286.95,73.16 287.04,73.17 287.08,73.26 287.12,73.22 287.16,73.29 287.24,73.32 287.33,73.47 287.29,73.7 287.39,73.7 287.45,73.76 287.53,73.71 287.59,73.53 287.58,73.43 287.5,73.41 287.46,73.31 287.41,73.3 287.35,73.34 287.33,73.31 287.31,73.33 287.28,73.29 287.25,73.3 287.18,73.16 287.21,73.11ZM287.58,73.43 287.57,73.22 287.62,73.14 287.58,73.08 287.63,73.06 287.65,72.96 287.56,72.83 287.48,72.86 287.41,72.84 287.38,72.88 287.37,72.85 287.33,72.88 287.32,72.84 287.28,72.96 287.21,73.07 287.18,73.16 287.2,73.21 287.31,73.33 287.41,73.3 287.46,73.31 287.5,73.41 287.58,73.43ZM287.81,73.12 287.82,73.09 287.74,73.07 287.73,73.04 287.69,73.08 287.66,73.04 287.58,73.08 287.62,73.15 287.57,73.22 287.59,73.53 287.53,73.71 287.58,73.7 287.59,73.75 287.64,73.74 287.68,73.65 287.66,73.49 287.76,73.47 287.79,73.34 287.85,73.37 287.88,73.35 287.81,73.12ZM287.99,73.62 288,73.56 287.95,73.52 287.95,73.47 288.05,73.46 287.97,73.01 287.89,73.04 287.81,73.12 287.88,73.34 287.85,73.37 287.79,73.34 287.76,73.45 287.77,73.49 287.85,73.51 287.87,73.61 287.99,73.62ZM287.78,73.97 287.81,73.95 287.85,73.98 287.9,73.94 287.95,73.97 287.94,73.88 288,73.8 288.04,73.63 288.03,73.61 287.9,73.62 287.86,73.6 287.85,73.51 287.69,73.47 287.66,73.51 287.68,73.62 287.65,73.71 287.7,73.74 287.7,73.86 287.78,73.97ZM287.37,72.59 287.29,72.56 287.25,72.64 287.21,72.65 287.14,72.54 287.11,72.61 287.07,72.6 287.04,72.78 286.96,72.84 286.98,72.95 287.14,73.11 287.16,73.09 287.21,73.11 287.21,73.06 287.28,72.96 287.36,72.75 287.37,72.59ZM287.37,72.59 287.33,72.88 287.35,72.85 287.38,72.88 287.41,72.84 287.48,72.86 287.56,72.83 287.65,72.97 287.63,73.06 287.66,73.04 287.69,73.08 287.73,73.04 287.74,73.07 287.82,73.09 287.81,73.12 287.89,73.04 288.03,73.02 287.95,72.67 287.86,72.69 287.82,72.5 287.8,72.53 287.67,72.54 287.64,72.58 287.63,72.52 287.57,72.51 287.53,72.6 287.4,72.56 287.37,72.59ZM287.06,74.13 287.07,74.07 287.12,74.02 287.07,74.03 287.12,74 287.1,73.92 287.11,73.81 287,73.6 286.95,73.58 286.9,73.51 286.85,73.53 286.77,73.5 286.74,73.54 286.7,73.51 286.66,73.58 286.59,73.57 286.58,73.53 286.53,73.51 286.49,73.59 286.55,73.58 286.58,73.72 286.56,73.78 286.5,73.79 286.48,73.98 286.41,74.08 286.42,74.14 286.46,74.12 286.49,74.16 286.46,74.25 286.48,74.38 286.54,74.4 286.58,74.56 286.62,74.55 286.64,74.45 286.71,74.42 286.68,74.38 286.8,74.41 286.81,74.21 286.84,74.2 286.86,74.13 287.02,74.25 287.06,74.13ZM287.65,73.71 287.63,73.75 287.59,73.75 287.58,73.7 287.45,73.76 287.39,73.7 287.36,73.72 287.28,73.69 287.24,73.73 287.13,73.71 287.11,73.73 287.1,73.92 287.12,74 287.07,74.03 287.12,74.02 287.07,74.07 287.07,74.18 287.14,74.21 287.13,74.27 287.15,74.25 287.21,74.31 287.28,74.24 287.34,74.22 287.31,74.37 287.41,74.46 287.61,74.37 287.67,74.39 287.7,74.35 287.66,74.29 287.71,74.05 287.78,73.97 287.7,73.86 287.7,73.74 287.65,73.71Z","polys":[["cn/shaanxi/baoji/weibin","M286.919,73.243 286.929,73.294 286.922,73.311 286.932,73.341 286.945,73.341 286.949,73.351 286.911,73.392 286.917,73.405 286.908,73.42 286.914,73.426 286.905,73.424 286.915,73.435 286.906,73.435 286.897,73.46 286.905,73.481 286.901,73.506 286.937,73.538 286.948,73.584 286.997,73.599 287.014,73.619 287.047,73.693 287.062,73.703 287.067,73.741 287.088,73.777 287.1,73.775 287.121,73.709 287.135,73.706 287.238,73.734 287.274,73.695 287.291,73.698 287.315,73.614 287.296,73.596 287.314,73.592 287.319,73.573 287.306,73.574 287.315,73.561 287.31,73.542 287.328,73.505 287.326,73.467 287.321,73.454 287.31,73.453 287.309,73.427 287.226,73.414 287.178,73.428 287.161,73.411 287.166,73.393 287.131,73.39 287.122,73.403 287.105,73.39 287.061,73.393 287.029,73.356 287.012,73.301 286.994,73.308 286.969,73.275 286.968,73.283 286.949,73.236 286.928,73.233 286.919,73.243Z",287.1116,73.5263,286.8968,73.2327,287.3282,73.777],["cn/shaanxi/baoji/jintai","M287.292,73.424 287.292,73.404 287.269,73.389 287.238,73.325 287.211,73.323 287.207,73.306 287.198,73.306 287.199,73.292 287.164,73.288 287.121,73.218 287.084,73.262 287.039,73.174 287.031,73.181 287.019,73.174 287.012,73.185 287.01,73.175 286.996,73.18 286.972,73.163 286.948,73.16 286.927,73.186 286.908,73.184 286.896,73.234 286.914,73.245 286.928,73.233 286.953,73.239 286.959,73.274 286.968,73.283 286.972,73.276 286.994,73.308 287.012,73.301 287.029,73.356 287.061,73.393 287.105,73.39 287.122,73.403 287.131,73.39 287.166,73.393 287.161,73.411 287.178,73.428 287.226,73.414 287.292,73.424Z",287.0901,73.301,286.8959,73.1597,287.2923,73.4285],["cn/shaanxi/baoji/longxian","M287.137,72.546 287.106,72.527 287.09,72.499 287.098,72.457 287.089,72.434 287.048,72.423 287.052,72.406 287.043,72.403 287.033,72.42 287.01,72.421 286.999,72.381 286.983,72.377 286.991,72.364 286.959,72.37 286.941,72.344 286.933,72.342 286.931,72.354 286.913,72.347 286.901,72.325 286.888,72.334 286.883,72.327 286.857,72.33 286.838,72.347 286.754,72.318 286.72,72.319 286.715,72.309 286.706,72.344 286.666,72.352 286.662,72.362 286.646,72.349 286.64,72.359 286.615,72.36 286.576,72.333 286.572,72.348 286.56,72.332 286.544,72.339 286.546,72.36 286.526,72.421 286.504,72.415 286.489,72.433 286.498,72.44 286.495,72.463 286.502,72.471 286.483,72.494 286.521,72.634 286.558,72.675 286.554,72.739 286.565,72.747 286.579,72.792 286.575,72.805 286.549,72.817 286.547,72.839 286.501,72.844 286.487,72.886 286.447,72.916 286.446,72.954 286.474,72.985 286.478,72.972 286.521,72.983 286.556,73.012 286.549,73.024 286.564,73.042 286.591,73.017 286.616,73.017 286.65,73.045 286.669,73.029 286.68,73.048 286.696,73.032 286.689,72.989 286.704,72.99 286.713,72.98 286.735,73.009 286.747,73.05 286.763,73.044 286.768,73.064 286.775,73.046 286.802,73.037 286.837,73.079 286.845,73.024 286.825,72.993 286.842,72.911 286.859,72.89 286.887,72.875 286.902,72.838 286.916,72.843 286.933,72.874 286.958,72.87 286.964,72.852 286.954,72.849 286.978,72.805 286.994,72.807 286.997,72.79 287.035,72.776 287.03,72.766 287.052,72.718 287.066,72.604 287.076,72.597 287.112,72.608 287.137,72.546Z",286.7686,72.6558,286.4457,72.3086,287.1374,73.0794]]},"cn/shaanxi/weinan":{"vb":[289.8538,71.17,1.0283,0.8569],"bg":"M289.69,73.58 289.67,73.51 289.64,73.47 289.63,73.49 289.61,73.34 289.64,73.11 289.72,73.08 289.77,72.78 289.66,72.78 289.59,72.84 289.48,72.77 289.41,72.81 289.45,73.12 289.39,73.15 289.39,73.25 289.46,73.37 289.46,73.5 289.52,73.57 289.69,73.58ZM290.01,73.4 289.92,73.38 289.97,73.28 289.91,73.25 289.91,73.04 289.88,73.08 289.86,73.03 289.83,73.07 289.8,73.03 289.8,73.06 289.76,73.04 289.76,73.08 289.73,73.1 289.65,73.09 289.61,73.34 289.63,73.49 289.64,73.47 289.67,73.51 289.69,73.58 289.75,73.63 289.74,73.59 289.77,73.57 289.8,73.61 289.79,73.55 289.83,73.52 289.92,73.6 289.96,73.58 289.97,73.63 290.02,73.6 290.01,73.49 290.04,73.49 290.01,73.4ZM290.16,73.31 290.28,73.36 290.43,73.34 290.36,73.18 290.4,73.12 290.37,73.11 290.38,73.06 290.24,73.04 290.18,73 290.21,73.17 290.16,73.31ZM290.28,72.53 290.27,72.5 290.18,72.48 290.17,72.43 290.13,72.42 290.03,72.5 290.01,72.55 289.88,72.59 289.83,72.57 289.73,72.64 289.73,72.68 289.78,72.71 289.72,72.96 289.72,73.1 289.76,73.08 289.77,73.04 289.8,73.06 289.8,73.03 289.83,73.07 289.86,73.03 289.88,73.08 289.93,73.03 289.92,72.99 290.06,73.01 290.1,72.97 290.12,72.99 290.12,72.95 290.15,73 290.28,73.04 290.23,72.92 290.23,72.64 290.28,72.53ZM290.28,72.53 290.37,72.27 290.37,72.09 290.44,71.99 290.32,72 290.24,71.96 290.13,71.82 290.09,71.86 290.01,71.86 289.99,72.04 290.04,72.13 290.01,72.19 290.05,72.26 289.98,72.35 290.07,72.43 290.16,72.42 290.18,72.48 290.27,72.5 290.28,72.53ZM289.74,71.83 289.74,71.9 289.69,72.06 289.75,72.2 289.82,72.23 289.85,72.33 289.89,72.29 289.84,72.36 289.84,72.43 289.91,72.39 289.9,72.54 289.98,72.56 290.04,72.49 290.1,72.47 290.04,72.38 289.98,72.35 290.05,72.26 290.01,72.19 290.04,72.13 289.99,72.04 290.01,71.84 289.9,71.86 289.81,71.81 289.74,71.83ZM289.41,72.81 289.48,72.77 289.59,72.84 289.66,72.78 289.73,72.8 289.78,72.71 289.73,72.68 289.73,72.64 289.83,72.57 289.91,72.57 289.91,72.4 289.83,72.42 289.89,72.3 289.85,72.33 289.82,72.23 289.77,72.2 289.74,72.37 289.68,72.25 289.63,72.24 289.61,72.28 289.55,72.22 289.44,72.24 289.45,72.51 289.4,72.53 289.35,72.63 289.41,72.81ZM289.74,71.83 289.7,71.86 289.62,71.81 289.55,71.81 289.49,71.95 289.4,71.98 289.37,72.04 289.28,72.08 289.36,72.22 289.43,72.22 289.44,72.24 289.55,72.22 289.61,72.28 289.63,72.24 289.68,72.25 289.74,72.37 289.77,72.2 289.69,72.06 289.74,71.9 289.74,71.83ZM289.43,72.36 289.39,72.32 289.3,72.34 289.28,72.31 289.21,72.46 289.09,72.53 289.1,72.58 289.06,72.63 288.97,72.63 288.97,72.73 289.04,72.82 289.05,72.93 289.07,72.88 289.09,72.91 289.3,72.93 289.35,72.9 289.37,72.85 289.41,72.85 289.39,72.72 289.35,72.7 289.35,72.63 289.4,72.53 289.45,72.51 289.43,72.36ZM290.18,73 290.12,72.95 290.12,72.99 290.1,72.97 290.06,73.01 289.92,73 289.9,73.23 289.92,73.27 289.97,73.28 289.92,73.39 290.01,73.4 290.06,73.33 290.18,73.28 290.21,73.17 290.18,73Z","polys":[["cn/shaanxi/weinan/hancheng","M290.439,71.995 290.454,71.969 290.478,71.853 290.513,71.75 290.532,71.708 290.567,71.667 290.589,71.574 290.609,71.53 290.604,71.492 290.592,71.484 290.592,71.456 290.578,71.427 290.576,71.337 290.564,71.3 290.57,71.262 290.551,71.225 290.549,71.202 290.508,71.215 290.469,71.249 290.411,71.267 290.37,71.345 290.354,71.354 290.329,71.352 290.282,71.412 290.233,71.407 290.222,71.398 290.178,71.408 290.163,71.415 290.132,71.455 290.149,71.48 290.194,71.494 290.211,71.518 290.23,71.528 290.227,71.539 290.257,71.581 290.253,71.605 290.283,71.626 290.274,71.668 290.223,71.656 290.23,71.71 290.213,71.721 290.206,71.747 290.185,71.771 290.139,71.79 290.127,71.832 290.141,71.852 290.18,71.869 290.198,71.897 290.199,71.919 290.247,71.963 290.33,71.977 290.324,71.995 290.347,71.985 290.374,71.993 290.391,71.978 290.439,71.995Z",290.3865,71.6156,290.1266,71.2017,290.6093,71.9952]]},"cn/shaanxi/yanan":{"vb":[287.9029,69.3387,3.2592,2.716],"bg":"M288.88,69.24 288.93,69.22 288.98,69.28 288.93,69.32 288.96,69.36 288.95,69.43 288.92,69.43 289.06,69.6 289.05,69.67 289.02,69.66 288.99,69.7 288.98,69.83 288.94,69.85 288.95,69.91 288.88,69.99 288.89,70.07 288.95,70.07 289.07,70.12 289.12,70.21 289.24,70.22 289.29,70.14 289.35,70.14 289.33,70.06 289.3,70.06 289.28,69.96 289.45,69.89 289.39,69.56 289.42,69.47 289.36,69.3 289.21,69.09 289.21,69.03 289.18,69.02 289.17,69.06 289.12,69.03 289.05,69.09 289.01,69.06 288.95,69.16 288.89,69.18 288.86,69.12 288.85,69.2 288.88,69.24ZM290.43,70.03 290.41,70.05 290.35,70.03 290.31,70.06 290.23,69.91 290.16,69.94 290.05,69.86 289.96,69.89 289.92,69.84 289.73,70.06 289.69,70.14 289.7,70.22 289.78,70.29 289.83,70.27 289.92,70.35 289.95,70.33 289.98,70.37 290.08,70.37 290.1,70.45 290.14,70.39 290.17,70.47 290.26,70.48 290.37,70.58 290.47,70.53 290.5,70.13 290.43,70.03ZM290.01,69.37 289.9,69.46 289.84,69.42 289.83,69.48 289.76,69.44 289.61,69.48 289.66,69.68 289.7,69.66 289.81,69.76 289.87,69.77 289.96,69.89 290.02,69.85 290.16,69.94 290.23,69.91 290.31,70.06 290.38,70.02 290.41,70.05 290.43,70.03 290.39,69.96 290.43,69.98 290.45,69.9 290.42,69.92 290.43,69.87 290.38,69.85 290.42,69.81 290.42,69.72 290.38,69.69 290.41,69.67 290.42,69.55 290.36,69.59 290.34,69.53 290.29,69.56 290.19,69.49 290.12,69.55 290.03,69.46 290.01,69.37ZM288.65,70.42 288.76,70.45 288.87,70.2 288.93,70.22 288.88,69.99 288.95,69.91 288.94,69.85 288.98,69.83 288.99,69.7 289.02,69.66 289.05,69.67 289.06,69.6 288.98,69.48 288.92,69.45 288.96,69.36 288.93,69.32 288.98,69.29 288.93,69.22 288.88,69.24 288.88,69.28 288.85,69.28 288.8,69.34 288.75,69.34 288.74,69.39 288.82,69.46 288.77,69.54 288.68,69.51 288.65,69.45 288.61,69.46 288.6,69.52 288.5,69.51 288.49,69.56 288.52,69.55 288.52,69.59 288.45,69.56 288.41,69.66 288.36,69.68 288.35,69.65 288.28,69.7 288.32,69.82 288.21,70.13 288.26,70.17 288.27,70.15 288.35,70.16 288.4,70.32 288.5,70.36 288.51,70.28 288.56,70.34 288.62,70.34 288.65,70.42ZM288.22,70.05 288.24,70.07 288.23,70.01 288.27,70.01 288.31,69.87 288.29,69.68 288.33,69.69 288.39,69.64 288.4,69.66 288.45,69.56 288.49,69.6 288.52,69.59 288.52,69.55 288.49,69.56 288.49,69.47 288.54,69.45 288.55,69.27 288.52,69.17 288.45,69.13 288.49,69.09 288.44,69.04 288.41,68.9 288.4,68.95 288.36,68.93 288.37,68.9 288.33,68.97 288.22,69.02 288.29,69.13 288.21,69.25 288.17,69.26 288.17,69.21 288.14,69.23 288.13,69.2 288.1,69.31 288.02,69.32 287.96,69.39 287.91,69.36 287.9,69.39 287.86,69.19 287.8,69.14 287.74,69.2 287.73,69.3 287.7,69.29 287.68,69.32 287.72,69.4 287.7,69.43 287.66,69.41 287.7,69.51 287.7,69.48 287.75,69.51 287.7,69.53 287.73,69.7 287.68,69.76 287.91,69.88 287.94,70.02 287.99,70.02 288.01,69.98 288.01,70.07 288.05,70.1 288.08,70.08 288.15,70.16 288.22,70.05ZM289.24,70.21 289.12,70.21 289.07,70.12 288.91,70.06 288.93,70.22 288.87,70.2 288.77,70.44 288.96,70.53 289.07,70.75 289.17,70.81 289.23,70.77 289.37,70.81 289.56,70.65 289.56,70.52 289.53,70.42 289.29,70.29 289.24,70.21ZM288.65,70.42 288.65,70.61 288.71,70.82 288.65,71.06 288.58,71.06 288.5,71.16 288.53,71.36 288.6,71.35 288.63,71.38 288.81,71.32 288.91,71.25 289.12,71.38 289.14,71.32 289.15,71.35 289.18,71.32 289.2,71.36 289.27,71.38 289.35,71.23 289.39,71.23 289.38,71.2 289.44,71.2 289.53,70.91 289.57,70.93 289.66,70.89 289.68,70.91 289.71,70.87 289.71,70.72 289.68,70.7 289.62,70.71 289.56,70.64 289.39,70.81 289.23,70.77 289.17,70.81 289.06,70.75 288.96,70.53 288.65,70.42ZM289.45,71.71 289.47,71.72 289.46,71.79 289.5,71.94 289.55,71.81 289.72,71.85 289.66,71.79 289.7,71.63 289.68,71.46 289.73,71.42 289.69,71.35 289.73,71.34 289.68,71.34 289.65,71.29 289.69,71.15 289.77,71.1 289.76,70.98 289.71,70.87 289.68,70.91 289.66,70.89 289.57,70.93 289.53,70.91 289.44,71.2 289.38,71.2 289.39,71.23 289.35,71.23 289.32,71.32 289.35,71.39 289.35,71.56 289.38,71.57 289.41,71.65 289.44,71.65 289.45,71.71ZM289.72,71.85 289.82,71.81 289.9,71.86 289.98,71.86 290,71.82 290.01,71.86 290.09,71.86 290.23,71.71 290.22,71.66 290.27,71.67 290.28,71.63 290.23,71.53 290.13,71.47 290.22,71.39 290.14,71.28 290.17,71.17 290.11,71.15 290.06,71 290,70.94 289.92,70.95 289.83,70.99 289.76,70.98 289.77,71.1 289.68,71.16 289.66,71.31 289.73,71.34 289.69,71.35 289.73,71.4 289.68,71.46 289.7,71.63 289.66,71.79 289.72,71.85ZM289.21,69.03 289.21,69.09 289.36,69.3 289.42,69.47 289.49,69.44 289.59,69.51 289.6,69.48 289.76,69.44 289.83,69.48 289.84,69.42 289.9,69.46 290.01,69.37 290.03,69.3 289.99,69.31 289.95,69.2 290.01,69.2 290.03,69.11 289.96,69.1 289.92,69.03 289.9,69.11 289.89,69.09 289.81,69.13 289.76,69.11 289.81,69.04 289.73,68.87 289.63,68.89 289.48,68.77 289.46,68.82 289.39,68.86 289.33,68.96 289.34,68.99 289.21,69.03Z","polys":[["cn/shaanxi/yanan/baota","M289.611,69.485 289.587,69.514 289.552,69.464 289.502,69.466 289.485,69.439 289.472,69.464 289.444,69.461 289.42,69.472 289.39,69.56 289.418,69.623 289.411,69.808 289.416,69.822 289.436,69.829 289.441,69.852 289.431,69.87 289.445,69.893 289.442,69.909 289.404,69.93 289.346,69.947 289.331,69.937 289.322,69.948 289.282,69.958 289.3,70.01 289.287,70.025 289.296,70.06 289.326,70.063 289.321,70.078 289.338,70.127 289.354,70.136 289.345,70.146 289.327,70.136 289.302,70.151 289.292,70.144 289.27,70.176 289.257,70.179 289.241,70.214 289.291,70.294 289.332,70.309 289.383,70.357 289.387,70.337 289.41,70.339 289.448,70.377 289.482,70.384 289.515,70.423 289.525,70.416 289.533,70.422 289.542,70.478 289.567,70.546 289.561,70.642 289.589,70.679 289.624,70.71 289.685,70.697 289.707,70.723 289.741,70.696 289.784,70.725 289.845,70.677 289.902,70.659 289.928,70.625 289.964,70.628 289.993,70.656 290.001,70.642 290.019,70.643 290.037,70.607 290.093,70.549 290.085,70.521 290.097,70.444 290.09,70.384 290.074,70.364 290.026,70.377 290.002,70.357 289.98,70.365 289.955,70.329 289.918,70.348 289.906,70.326 289.856,70.311 289.852,70.288 289.829,70.271 289.805,70.279 289.79,70.269 289.782,70.294 289.714,70.251 289.7,70.223 289.715,70.198 289.701,70.19 289.692,70.146 289.713,70.107 289.725,70.058 289.743,70.037 289.782,70.02 289.803,69.973 289.859,69.913 289.89,69.901 289.923,69.842 289.904,69.799 289.859,69.761 289.824,69.765 289.807,69.757 289.75,69.685 289.721,69.685 289.703,69.664 289.685,69.69 289.66,69.678 289.653,69.652 289.663,69.634 289.655,69.625 289.665,69.622 289.66,69.6 289.611,69.485Z",289.6428,70.1415,289.2408,69.4393,290.0971,70.725],["cn/shaanxi/yanan/yichuan","M290.467,70.551 290.413,70.554 290.368,70.579 290.319,70.527 290.257,70.483 290.201,70.485 290.188,70.471 290.17,70.468 290.138,70.39 290.109,70.404 290.114,70.42 290.122,70.414 290.127,70.422 290.123,70.446 290.11,70.442 290.092,70.455 290.094,70.489 290.085,70.521 290.093,70.549 290.037,70.607 290.019,70.643 290.001,70.642 289.993,70.656 289.964,70.628 289.928,70.625 289.902,70.659 289.845,70.677 289.784,70.725 289.741,70.696 289.707,70.723 289.718,70.75 289.706,70.872 289.75,70.936 289.765,70.975 289.786,70.983 289.797,70.962 289.833,70.99 289.853,70.973 289.905,70.971 289.916,70.946 289.964,70.959 289.98,70.938 290.009,70.946 290.044,70.989 290.062,70.996 290.073,71.039 290.071,71.077 290.108,71.121 290.108,71.145 290.158,71.149 290.169,71.169 290.162,71.17 290.159,71.195 290.14,71.211 290.135,71.284 290.155,71.297 290.194,71.363 290.215,71.378 290.217,71.395 290.204,71.403 290.222,71.398 290.233,71.407 290.282,71.412 290.329,71.352 290.354,71.354 290.37,71.345 290.411,71.267 290.465,71.251 290.508,71.215 290.549,71.202 290.549,71.167 290.512,71.164 290.517,71.102 290.503,71.07 290.517,71.03 290.493,70.997 290.5,70.974 290.492,70.935 290.468,70.876 290.47,70.846 290.45,70.79 290.447,70.743 290.46,70.698 290.453,70.662 290.477,70.605 290.467,70.551ZM290.121,70.419 290.109,70.429 290.11,70.442 290.118,70.444 290.121,70.419Z",290.1855,70.8899,289.7061,70.39,290.5494,71.4122],["cn/shaanxi/yanan/huangling","M289.448,71.708 289.44,71.705 289.452,71.696 289.444,71.685 289.459,71.68 289.441,71.677 289.452,71.669 289.441,71.646 289.427,71.647 289.423,71.634 289.407,71.646 289.407,71.616 289.394,71.614 289.372,71.586 289.384,71.565 289.369,71.552 289.356,71.564 289.353,71.556 289.367,71.519 289.348,71.511 289.355,71.499 289.344,71.453 289.348,71.383 289.316,71.318 289.296,71.311 289.28,71.322 289.271,71.377 289.198,71.36 289.181,71.349 289.176,71.324 289.168,71.347 289.149,71.35 289.161,71.324 289.144,71.318 289.128,71.328 289.117,71.382 289.071,71.336 289.045,71.341 289.042,71.316 288.994,71.282 288.946,71.256 288.903,71.246 288.86,71.274 288.814,71.323 288.659,71.35 288.634,71.376 288.604,71.347 288.586,71.364 288.564,71.344 288.533,71.358 288.516,71.399 288.525,71.413 288.518,71.436 288.53,71.458 288.523,71.487 288.54,71.569 288.564,71.58 288.568,71.599 288.618,71.641 288.623,71.665 288.645,71.661 288.65,71.678 288.659,71.669 288.668,71.675 288.667,71.685 288.678,71.692 288.677,71.713 288.69,71.717 288.703,71.709 288.727,71.717 288.742,71.738 288.767,71.745 288.808,71.884 288.804,71.904 288.836,71.902 288.846,71.947 288.861,71.954 288.898,71.947 288.923,71.928 288.987,71.818 288.979,71.802 288.997,71.753 289.013,71.733 289.016,71.711 289.036,71.698 289.033,71.681 289.051,71.655 289.092,71.661 289.134,71.618 289.204,71.607 289.244,71.69 289.303,71.699 289.406,71.695 289.407,71.709 289.431,71.724 289.448,71.708Z",288.9456,71.5437,288.5157,71.2461,289.4585,71.9541]]},"cn/shaanxi/hanzhong":{"vb":[286.0478,74.4396,1.4297,1.1914],"bg":"M287.18,75.27 287.08,75.39 287.04,75.34 287,75.35 286.91,75.24 286.77,75.3 286.72,75.43 286.74,75.5 286.72,75.57 286.66,75.58 286.59,75.54 286.51,75.6 286.51,75.7 286.56,75.79 286.52,75.86 286.53,75.91 286.63,75.89 286.73,75.81 286.78,75.81 286.79,75.87 286.87,75.83 286.92,75.86 287.01,75.83 287.07,75.85 287.11,76.01 287.09,76.12 287.26,76.31 287.3,76.19 287.38,76.1 287.36,75.97 287.27,75.89 287.32,75.79 287.21,75.73 287.16,75.6 287.18,75.54 287.13,75.59 287.18,75.49 287.15,75.45 287.19,75.38 287.2,75.26 287.18,75.27ZM287.32,75.79 287.4,75.77 287.33,75.53 287.38,75.46 287.42,75.53 287.5,75.37 287.48,75.33 287.44,75.34 287.44,75.26 287.37,75.19 287.35,75.07 287.36,74.93 287.33,74.79 287.36,74.67 287.43,74.62 287.34,74.52 287.22,74.51 287.19,74.44 287.05,74.65 287.09,74.85 287.04,75 287.08,74.98 287.11,75.01 287.17,75.26 287.2,75.26 287.19,75.38 287.15,75.45 287.18,75.49 287.13,75.59 287.18,75.54 287.16,75.6 287.21,75.73 287.32,75.79ZM287.31,74.38 287.19,74.44 287.22,74.51 287.34,74.52 287.43,74.62 287.36,74.67 287.33,74.81 287.36,74.93 287.34,75.01 287.37,75.19 287.44,75.26 287.44,75.34 287.48,75.33 287.5,75.37 287.64,75.3 287.69,75.32 287.85,75.17 287.97,75.19 288.01,75.13 288.03,75.16 288.05,75.07 288.01,75.02 287.98,75.04 287.97,74.94 287.91,74.8 287.73,74.72 287.74,74.5 287.68,74.46 287.68,74.39 287.61,74.37 287.41,74.46 287.31,74.38ZM288.05,75.08 288.03,75.16 288.01,75.13 287.97,75.19 287.85,75.17 287.72,75.31 287.64,75.3 287.59,75.35 287.5,75.37 287.42,75.53 287.38,75.46 287.33,75.52 287.4,75.77 287.32,75.78 287.27,75.89 287.36,75.97 287.38,76.1 287.43,76.12 287.5,76.08 287.49,76 287.63,75.88 287.73,75.68 287.76,75.78 287.86,75.76 287.9,75.79 288,75.66 288.03,75.81 288.1,75.94 288.15,75.91 288.19,75.93 288.18,75.89 288.23,75.88 288.2,75.78 288.13,75.76 288.08,75.6 288.14,75.41 288.09,75.28 288.11,75.11 288.08,75.13 288.05,75.08ZM286.37,75.22 286.25,75.11 286.15,75.15 286.05,75.25 286.06,75.26 286,75.26 285.99,75.2 285.93,75.2 285.92,75.17 285.9,75.21 285.93,75.21 285.93,75.38 285.86,75.51 285.83,75.5 285.61,75.61 285.52,75.54 285.49,75.56 285.56,75.83 285.63,75.86 285.72,75.78 285.77,75.77 285.78,75.79 285.82,75.76 285.83,75.68 285.93,75.68 285.97,75.65 286.01,75.67 286.04,75.62 286.09,75.68 286.06,75.77 286.09,75.76 286.07,75.78 286.11,75.83 286.26,75.88 286.27,75.91 286.35,75.91 286.4,75.99 286.45,75.93 286.5,75.94 286.53,75.91 286.56,75.79 286.51,75.68 286.52,75.51 286.58,75.43 286.48,75.4 286.43,75.32 286.39,75.35 286.35,75.33 286.37,75.22ZM286.48,74.65 286.43,74.51 286.35,74.55 286.29,74.53 286.19,74.61 286.14,74.59 286.15,74.56 286.11,74.58 286.13,74.53 286.09,74.51 286.03,74.54 285.96,74.52 285.84,74.7 285.83,74.86 285.71,74.86 285.76,74.94 285.75,74.98 285.85,75.08 285.91,75.07 285.96,75.12 286,75.26 286.06,75.26 286.05,75.25 286.15,75.15 286.25,75.11 286.37,75.22 286.44,75.2 286.45,75.12 286.49,75.1 286.47,75.01 286.52,74.89 286.48,74.65ZM285.92,75.17 285.95,75.19 285.93,75.13 285.92,75.17ZM287.43,76.12 287.46,76.28 287.49,76.27 287.53,76.34 287.65,76.29 287.71,76.41 287.75,76.4 287.84,76.57 287.91,76.59 288,76.68 288.03,76.57 288.09,76.56 288.14,76.58 288.18,76.52 288.11,76.35 288.14,76.34 288.12,76.26 288.19,76.27 288.28,76.17 288.25,76.06 288.18,75.99 288.27,76 288.26,75.89 288.2,75.88 288.19,75.93 288.15,75.91 288.1,75.94 288.03,75.81 288,75.66 287.9,75.79 287.86,75.76 287.76,75.78 287.73,75.68 287.63,75.88 287.49,76 287.5,76.08 287.43,76.12ZM286.65,74.48 286.68,74.53 286.66,74.71 286.78,74.64 286.84,74.75 286.82,74.79 286.88,74.88 286.87,74.98 286.91,75.01 286.99,74.98 287.02,74.9 287.09,74.85 287.05,74.65 287.11,74.61 287.17,74.45 287.31,74.38 287.3,74.3 287.34,74.22 287.19,74.31 287.16,74.26 287.13,74.27 287.14,74.21 287.08,74.21 287.06,74.13 287.02,74.25 286.86,74.13 286.81,74.22 286.8,74.41 286.68,74.38 286.71,74.42 286.64,74.45 286.65,74.48ZM288.02,75.04 288.09,74.83 288.12,74.81 288.14,74.82 288.16,74.77 288.06,74.65 288.05,74.37 287.9,74.31 287.85,74.4 287.69,74.35 287.68,74.44 287.74,74.5 287.73,74.72 287.91,74.8 287.97,74.94 287.98,75.04 288.02,75.04Z","polys":[["cn/shaanxi/hanzhong/hantai","M287.07,74.883 287.02,74.896 287,74.933 286.988,74.985 286.941,74.981 286.914,75.008 286.876,74.981 286.862,75.019 286.886,75.051 286.919,75.05 286.937,75.073 286.963,75.085 286.957,75.152 286.934,75.185 286.923,75.245 286.981,75.303 287.001,75.348 287.018,75.358 287.044,75.343 287.078,75.385 287.099,75.362 287.109,75.333 287.129,75.332 287.16,75.313 287.177,75.24 287.158,75.223 287.159,75.184 287.143,75.173 287.149,75.16 287.131,75.147 287.134,75.131 287.145,75.124 287.143,75.102 287.113,75.051 287.109,75.007 287.09,75.005 287.083,74.975 287.057,75.002 287.044,75 287.07,74.883Z",287.0382,75.1518,286.8618,74.8832,287.1774,75.3853],["cn/shaanxi/hanzhong/mianxian","M286.522,75.587 286.54,75.567 286.589,75.543 286.615,75.545 286.663,75.58 286.69,75.576 286.696,75.562 286.718,75.566 286.729,75.538 286.718,75.535 286.726,75.52 286.738,75.523 286.74,75.496 286.717,75.486 286.73,75.453 286.715,75.425 286.759,75.37 286.744,75.351 286.769,75.329 286.774,75.304 286.795,75.303 286.827,75.275 286.853,75.276 286.867,75.26 286.912,75.244 286.914,75.235 286.94,75.265 286.933,75.247 286.923,75.245 286.934,75.185 286.957,75.152 286.966,75.108 286.954,75.077 286.937,75.073 286.919,75.05 286.886,75.051 286.865,75.031 286.872,74.983 286.863,74.908 286.878,74.879 286.817,74.791 286.815,74.781 286.833,74.77 286.838,74.755 286.815,74.73 286.809,74.699 286.793,74.681 286.778,74.635 286.675,74.71 286.659,74.695 286.65,74.676 286.664,74.662 286.68,74.53 286.671,74.504 286.647,74.484 286.63,74.506 286.618,74.547 286.597,74.566 286.581,74.549 286.581,74.571 286.56,74.578 286.563,74.619 286.541,74.664 286.522,74.656 286.515,74.664 286.494,74.638 286.477,74.654 286.494,74.785 286.508,74.816 286.519,74.887 286.515,74.914 286.467,75.014 286.467,75.069 286.493,75.098 286.466,75.108 286.473,75.124 286.452,75.118 286.462,75.141 286.447,75.19 286.399,75.197 286.374,75.223 286.367,75.255 286.379,75.278 286.367,75.295 286.371,75.306 286.359,75.311 286.367,75.323 286.356,75.304 286.348,75.314 286.387,75.353 286.418,75.345 286.434,75.325 286.476,75.401 286.502,75.395 286.545,75.417 286.581,75.423 286.583,75.437 286.554,75.455 286.552,75.479 286.52,75.507 286.522,75.587Z",286.658,75.0694,286.3478,74.4837,286.9659,75.5869]]},"cn/shaanxi/yulin":{"vb":[287.4783,66.54,3.7437,3.1198],"bg":"M289.05,67.87 289.07,67.99 289.04,68 289.02,68.07 288.95,68.15 288.97,68.2 289.07,68.16 289.08,68.21 289.15,68.22 289.1,68.28 289.11,68.38 289.05,68.52 289.11,68.52 289.25,68.64 289.3,68.83 289.29,68.9 289.34,68.95 289.47,68.77 289.6,68.71 289.59,68.6 289.65,68.6 289.65,68.49 289.69,68.51 289.75,68.42 289.72,68.33 289.84,68.35 289.83,68.29 289.89,68.22 289.95,68.22 289.95,68.26 289.96,68.2 290.05,68.17 289.99,68.1 289.88,68.09 289.78,68 289.83,67.96 289.71,67.77 289.75,67.7 289.73,67.66 289.66,67.69 289.65,67.75 289.59,67.81 289.51,67.73 289.43,67.73 289.39,67.77 289.38,67.97 289.22,67.92 289.2,67.97 289.13,67.89 289.05,67.87ZM290.93,66.97 291.01,66.78 290.98,66.58 291.14,66.45 291.25,66.1 291.19,66.08 291.2,66.04 291.16,66.05 291.16,66 291.1,66.02 291.1,65.95 291.06,65.94 291.06,65.89 291.15,65.76 291.14,65.68 291.09,65.73 291.03,65.71 290.96,65.78 290.87,65.82 290.69,66.15 290.6,66.14 290.52,65.98 290.49,66.02 290.43,65.99 290.43,66.05 290.39,66.09 290.41,66.23 290.53,66.31 290.54,66.39 290.58,66.39 290.57,66.44 290.67,66.51 290.65,66.57 290.7,66.66 290.84,66.74 290.86,66.87 290.83,66.91 290.93,66.97ZM288.31,68.57 288.25,68.52 288.15,68.59 288.03,68.55 287.98,68.34 287.74,68.26 287.69,68.19 287.65,68.23 287.62,68.36 287.59,68.33 287.59,68.35 287.5,68.37 287.47,68.48 287.39,68.48 287.42,68.54 287.35,68.61 287.31,68.6 287.33,68.64 287.37,68.65 287.35,68.74 287.28,68.79 287.26,68.96 287.31,69.15 287.27,69.17 287.34,69.28 287.31,69.36 287.28,69.32 287.27,69.34 287.31,69.63 287.48,69.64 287.53,69.7 287.54,69.76 287.59,69.75 287.63,69.78 287.73,69.7 287.69,69.55 287.75,69.51 287.7,69.48 287.7,69.51 287.66,69.41 287.7,69.43 287.72,69.4 287.68,69.32 287.7,69.29 287.73,69.3 287.77,69.17 287.8,69.14 287.85,69.18 287.9,69.39 287.91,69.36 287.96,69.39 288.02,69.32 288.1,69.31 288.13,69.2 288.14,69.23 288.17,69.21 288.17,69.26 288.22,69.25 288.29,69.13 288.22,69.03 288.33,68.97 288.37,68.9 288.34,68.72 288.3,68.63 288.31,68.57ZM290.55,68.45 290.5,68.44 290.47,68.39 290.37,68.49 290.27,68.46 290.23,68.53 290.16,68.46 290.12,68.47 290.1,68.55 290.12,68.75 290.08,68.81 290.11,68.82 290.14,68.94 290.16,68.9 290.19,68.93 290.29,68.9 290.28,69.05 290.32,68.99 290.4,69.06 290.55,69.09 290.58,69.05 290.57,69.01 290.65,69.05 290.66,69.09 290.69,69.08 290.7,69 290.63,68.96 290.66,68.86 290.62,68.83 290.62,68.79 290.65,68.77 290.59,68.65 290.62,68.58 290.58,68.55 290.55,68.45ZM290.13,67.89 290.12,67.96 290.09,67.96 290.15,67.98 290.12,68.01 290.16,68.03 290.1,68.04 290.12,68.01 290.09,67.99 290.12,68.07 290.08,68.13 290.15,68.22 290.15,68.3 290.05,68.23 290.05,68.17 289.96,68.2 289.95,68.26 289.95,68.22 289.89,68.22 289.83,68.31 289.85,68.36 289.89,68.34 289.91,68.38 289.95,68.37 289.99,68.46 290.16,68.46 290.23,68.53 290.27,68.46 290.37,68.49 290.5,68.37 290.46,68.34 290.46,68.29 290.35,68.2 290.33,68.1 290.3,68.13 290.28,68.1 290.21,68.08 290.13,67.89ZM290.52,67.72 290.46,67.63 290.48,67.59 290.4,67.45 290.33,67.52 290.28,67.52 290.26,67.48 290.23,67.55 290.17,67.52 290.15,67.57 290.09,67.54 290.08,67.61 290.05,67.62 290.07,67.8 290.12,67.85 290.21,68.08 290.28,68.1 290.3,68.13 290.33,68.1 290.35,68.2 290.46,68.29 290.5,68.44 290.65,68.48 290.76,68.4 290.67,68.32 290.59,68.14 290.52,68.08 290.52,67.72ZM290.7,68.45 290.59,68.47 290.55,68.45 290.58,68.55 290.62,68.58 290.59,68.65 290.65,68.77 290.62,68.79 290.62,68.83 290.66,68.86 290.75,68.84 290.79,68.68 290.76,68.56 290.8,68.53 290.7,68.45ZM290.01,69.1 290.01,69.2 289.95,69.2 289.99,69.31 290.03,69.3 290.04,69.47 290.12,69.55 290.19,69.49 290.29,69.56 290.34,69.53 290.36,69.59 290.42,69.55 290.38,69.48 290.45,69.49 290.42,69.46 290.53,69.35 290.66,69.09 290.65,69.05 290.57,69.01 290.58,69.05 290.55,69.09 290.4,69.06 290.32,68.99 290.27,69.05 290.3,68.93 290.26,68.89 290.19,68.93 290.16,68.9 290.11,68.94 290.06,69.09 290.01,69.1ZM290.01,69.1 290.05,69.1 290.11,68.94 290.14,68.94 290.11,68.82 290.08,68.81 290.12,68.75 290.1,68.55 290.12,68.48 289.99,68.46 289.95,68.37 289.91,68.38 289.89,68.34 289.85,68.36 289.78,68.32 289.76,68.35 289.72,68.33 289.75,68.42 289.69,68.51 289.65,68.49 289.65,68.6 289.59,68.6 289.6,68.71 289.49,68.77 289.6,68.87 289.73,68.87 289.81,69.04 289.76,69.11 289.81,69.13 289.89,69.09 289.9,69.11 289.92,69.03 289.96,69.1 290.01,69.1ZM290.39,66.09 290.26,65.95 290.28,65.92 290.15,65.87 290.13,65.93 290.22,66.14 290.01,66.24 289.96,66.24 289.91,66.15 289.89,66.16 289.88,66.2 289.96,66.27 289.89,66.33 289.92,66.39 289.85,66.37 289.67,66.55 289.67,66.66 289.87,66.9 289.76,66.91 289.76,66.99 289.86,67.06 289.93,67.15 290.11,67.15 290.12,67.22 290.19,67.28 290.34,67.28 290.34,67.34 290.48,67.59 290.46,67.63 290.52,67.72 290.56,67.72 290.58,67.58 290.66,67.57 290.74,67.49 290.79,67.36 290.87,67.36 290.87,67.27 290.91,67.26 290.92,67.17 290.88,67.1 290.93,66.97 290.83,66.91 290.86,66.87 290.84,66.74 290.7,66.66 290.65,66.57 290.67,66.51 290.57,66.44 290.58,66.39 290.54,66.39 290.53,66.31 290.41,66.23 290.39,66.09ZM289.83,67.06 289.8,67.06 289.82,67.1 289.83,67.06Z","polys":[["cn/shaanxi/yulin/yuyang","M290.047,68.17 290.056,68.195 290.034,68.211 290.048,68.234 290.069,68.25 290.088,68.244 290.139,68.302 290.153,68.303 290.159,68.278 290.141,68.246 290.155,68.216 290.121,68.19 290.115,68.162 290.083,68.132 290.086,68.093 290.117,68.065 290.091,68.034 290.087,67.994 290.115,68.009 290.101,68.038 290.118,68.037 290.115,68.025 290.124,68.025 290.149,68.042 290.157,68.027 290.146,68.009 290.124,68.011 290.146,67.983 290.115,67.964 290.093,67.97 290.087,67.958 290.099,67.948 290.117,67.962 290.123,67.928 290.115,67.912 290.129,67.895 290.117,67.881 290.124,67.863 290.117,67.85 290.07,67.804 290.05,67.713 290.052,67.605 290.059,67.597 290.078,67.608 290.093,67.536 290.101,67.533 290.148,67.569 290.165,67.548 290.16,67.531 290.172,67.522 290.198,67.524 290.222,67.551 290.232,67.548 290.232,67.538 290.221,67.536 290.227,67.525 290.24,67.531 290.255,67.515 290.25,67.488 290.261,67.479 290.281,67.521 290.291,67.504 290.335,67.521 290.382,67.485 290.401,67.446 290.384,67.43 290.379,67.391 290.336,67.34 290.34,67.28 290.294,67.28 290.277,67.295 290.194,67.281 290.181,67.258 290.119,67.217 290.113,67.153 290.014,67.131 289.926,67.147 289.903,67.13 289.863,67.058 289.84,67.048 289.835,67.092 289.819,67.104 289.811,67.1 289.802,67.063 289.811,67.05 289.827,67.052 289.83,67.03 289.802,67.004 289.778,67.006 289.762,66.988 289.753,66.92 289.758,66.909 289.8,66.887 289.827,66.894 289.841,66.909 289.866,66.912 289.872,66.901 289.857,66.861 289.722,66.73 289.672,66.656 289.626,66.775 289.608,66.771 289.55,66.837 289.511,66.795 289.444,66.87 289.443,66.888 289.407,66.934 289.402,66.969 289.339,66.991 289.326,67.037 289.367,67.1 289.363,67.108 289.327,67.145 289.277,67.107 289.197,67.211 289.176,67.261 289.152,67.274 289.12,67.329 289.054,67.386 289.057,67.445 289.008,67.497 288.99,67.568 288.964,67.625 288.976,67.666 288.938,67.721 288.943,67.767 288.964,67.799 289.047,67.869 289.061,67.862 289.134,67.891 289.18,67.957 289.214,67.962 289.219,67.919 289.257,67.934 289.288,67.924 289.3,67.941 289.341,67.936 289.383,67.966 289.396,67.878 289.393,67.771 289.413,67.765 289.43,67.734 289.483,67.746 289.514,67.732 289.556,67.762 289.595,67.806 289.612,67.77 289.644,67.764 289.655,67.751 289.662,67.693 289.73,67.656 289.745,67.705 289.711,67.768 289.737,67.806 289.749,67.841 289.757,67.852 289.771,67.852 289.774,67.878 289.805,67.907 289.825,67.962 289.802,67.96 289.782,68.004 289.813,68.043 289.862,68.071 289.879,68.089 289.932,68.085 289.95,68.098 289.969,68.087 289.994,68.098 290.019,68.117 290.047,68.17ZM289.84,67.048 289.83,67.03 289.827,67.052 289.834,67.058 289.84,67.048Z",289.6425,67.4603,288.9385,66.6556,290.401,68.3033],["cn/shaanxi/yulin/jingbian","M288.37,68.904 288.361,68.933 288.389,68.94 288.4,68.953 288.407,68.943 288.407,68.906 288.419,68.905 288.432,68.933 288.439,69.042 288.487,69.089 288.474,69.12 288.466,69.117 288.453,69.132 288.487,69.162 288.515,69.165 288.513,69.205 288.548,69.265 288.536,69.334 288.552,69.377 288.548,69.405 288.537,69.417 288.542,69.448 288.514,69.473 288.495,69.466 288.487,69.474 288.501,69.505 288.517,69.502 288.536,69.523 288.546,69.517 288.559,69.527 288.566,69.513 288.573,69.523 288.585,69.511 288.6,69.515 288.611,69.463 288.621,69.468 288.651,69.448 288.684,69.511 288.702,69.5 288.71,69.52 288.737,69.533 288.758,69.523 288.768,69.544 288.792,69.524 288.805,69.503 288.813,69.449 288.783,69.432 288.771,69.405 288.746,69.399 288.741,69.387 288.757,69.365 288.751,69.338 288.771,69.343 288.778,69.327 288.798,69.342 288.817,69.302 288.834,69.305 288.85,69.279 288.883,69.284 288.883,69.245 288.862,69.241 288.863,69.216 288.853,69.203 288.869,69.147 288.862,69.117 288.876,69.133 288.89,69.178 288.895,69.16 288.921,69.155 288.925,69.165 288.939,69.157 288.951,69.162 288.964,69.118 288.985,69.112 289.003,69.084 289.015,69.088 289.014,69.058 289.046,69.066 289.053,69.087 289.082,69.043 289.111,69.053 289.118,69.03 289.174,69.057 289.179,69.023 289.205,69.032 289.231,69.02 289.243,69.036 289.249,69.009 289.26,69.002 289.269,69.007 289.283,68.995 289.301,68.998 289.308,68.983 289.343,68.993 289.33,68.955 289.29,68.913 289.285,68.896 289.298,68.832 289.261,68.728 289.261,68.675 289.248,68.64 289.224,68.632 289.218,68.613 289.133,68.555 289.127,68.535 289.107,68.518 289.081,68.533 289.048,68.521 289.057,68.474 289.073,68.45 289.074,68.413 289.105,68.384 289.109,68.332 289.099,68.321 289.113,68.299 289.103,68.28 289.12,68.261 289.145,68.255 289.147,68.219 289.128,68.207 289.106,68.207 289.091,68.219 289.082,68.213 289.067,68.158 289.055,68.159 289.049,68.176 289.023,68.183 288.99,68.178 288.966,68.2 288.947,68.143 288.936,68.144 288.917,68.088 288.894,68.06 288.883,68.008 288.831,67.955 288.798,67.957 288.827,68.044 288.798,68.126 288.793,68.283 288.801,68.335 288.783,68.386 288.793,68.46 288.786,68.488 288.768,68.5 288.72,68.496 288.699,68.517 288.619,68.543 288.533,68.486 288.485,68.504 288.422,68.547 288.36,68.555 288.333,68.571 288.314,68.569 288.305,68.58 288.299,68.628 288.345,68.716 288.342,68.817 288.367,68.846 288.355,68.886 288.37,68.904Z",288.806,68.7981,288.2994,67.9545,289.343,69.5443]]},"cn/shaanxi/xianyang":{"vb":[287.6613,72.0136,0.8539,0.7115],"bg":"M288.63,73.56 288.65,73.55 288.69,73.59 288.7,73.54 288.79,73.51 288.81,73.4 288.72,73.45 288.68,73.41 288.71,73.3 288.64,73.22 288.6,73.29 288.62,73.31 288.57,73.3 288.57,73.33 288.62,73.44 288.6,73.47 288.63,73.56ZM288.05,73.47 287.95,73.47 287.95,73.52 288,73.56 287.99,73.62 288.11,73.61 288.14,73.56 288.13,73.51 288.05,73.47ZM288.81,73.4 288.93,73.34 288.96,73.29 288.8,73.22 288.67,73.24 288.71,73.3 288.68,73.42 288.73,73.46 288.81,73.4ZM288.96,73.1 289.05,73.07 289.13,73.09 289.18,72.91 289.07,72.88 289.05,72.93 289.04,72.81 288.99,72.73 288.92,72.71 288.9,72.75 288.86,72.73 288.78,72.78 288.78,72.84 288.86,72.91 288.91,72.9 288.88,73.02 288.9,73.09 288.94,73.08 288.96,73.1ZM288.96,73.1 288.94,73.08 288.9,73.09 288.88,73.02 288.89,72.96 288.92,72.96 288.9,72.89 288.86,72.91 288.79,72.86 288.69,72.89 288.5,72.87 288.51,72.92 288.58,72.94 288.65,73.09 288.69,73.09 288.68,73.2 288.72,73.24 288.8,73.22 288.97,73.29 288.96,73.1ZM288.31,72.86 288.28,72.83 288.21,72.9 288.22,72.94 288.14,72.98 288.12,72.95 288.1,72.98 288.1,72.94 288.02,72.94 288.05,73.04 288.11,73.01 288.16,73.09 288.13,73.16 288.06,73.11 288.01,73.29 288.04,73.32 288.11,73.29 288.12,73.39 288.16,73.4 288.16,73.42 288.31,73.4 288.31,73.43 288.37,73.46 288.41,73.18 288.36,73.15 288.33,73.08 288.34,72.97 288.31,72.86ZM288.57,73.3 288.62,73.31 288.62,73.23 288.65,73.26 288.7,73.23 288.69,73.09 288.65,73.09 288.6,73.03 288.58,72.94 288.51,72.92 288.49,72.79 288.46,72.81 288.47,72.77 288.45,72.8 288.45,72.76 288.41,72.77 288.36,72.71 288.3,72.82 288.34,72.97 288.33,73.08 288.36,73.15 288.41,73.18 288.37,73.28 288.39,73.32 288.37,73.43 288.41,73.38 288.49,73.37 288.5,73.3 288.57,73.3ZM288.02,73.24 288.06,73.11 288.14,73.15 288.16,73.09 288.11,73.01 288.06,73.05 288.03,73.02 288,73.04 287.98,73.1 288.02,73.24ZM288.02,72.94 288.1,72.94 288.1,72.98 288.12,72.95 288.14,72.98 288.22,72.94 288.21,72.9 288.28,72.83 288.31,72.86 288.32,72.74 288.36,72.71 288.23,72.6 288.18,72.52 288.11,72.58 288.05,72.58 287.95,72.67 288.02,72.94ZM287.86,72.47 287.89,72.41 287.91,72.43 287.97,72.34 287.93,72.21 287.97,72.14 287.94,72.12 287.96,72.08 287.87,72.08 287.74,72 287.71,72.03 287.74,72.03 287.72,72.1 287.67,72.08 287.65,72.11 287.76,72.36 287.86,72.47ZM288.13,72.04 288.16,72.14 288.23,72.18 288.19,72.41 288.26,72.49 288.36,72.54 288.4,72.48 288.45,72.5 288.49,72.42 288.58,72.4 288.63,72.32 288.59,72.31 288.66,72.28 288.63,72.22 288.75,72.03 288.87,71.97 288.83,71.9 288.8,71.9 288.77,71.74 288.63,71.66 288.61,71.72 288.63,71.85 288.62,71.97 288.58,72.03 288.55,72.01 288.45,72.06 288.36,72.05 288.35,72.02 288.24,72.09 288.19,72.01 288.13,72.04ZM288.58,72.4 288.49,72.42 288.45,72.5 288.4,72.48 288.31,72.67 288.4,72.73 288.41,72.77 288.45,72.76 288.45,72.8 288.47,72.77 288.46,72.81 288.49,72.79 288.51,72.86 288.77,72.88 288.78,72.78 288.82,72.76 288.82,72.71 288.77,72.65 288.69,72.64 288.58,72.4ZM288.33,73.43 288.31,73.4 288.23,73.4 288.21,73.43 288.2,73.4 288.16,73.42 288.16,73.4 288.12,73.39 288.11,73.29 288.02,73.3 288.07,73.49 288.13,73.51 288.13,73.62 288.31,73.64 288.33,73.43ZM288.57,73.3 288.5,73.3 288.49,73.37 288.41,73.38 288.37,73.46 288.33,73.43 288.3,73.59 288.33,73.65 288.47,73.64 288.63,73.56 288.6,73.47 288.62,73.44 288.58,73.39 288.57,73.3Z","polys":[["cn/shaanxi/xianyang/binzhou","M287.954,72.671 287.998,72.646 288.047,72.581 288.084,72.586 288.109,72.577 288.152,72.553 288.168,72.528 288.185,72.521 288.213,72.564 288.222,72.546 288.232,72.601 288.243,72.598 288.25,72.612 288.256,72.598 288.262,72.619 288.282,72.618 288.268,72.633 288.306,72.658 288.319,72.65 288.356,72.54 288.33,72.514 288.29,72.507 288.281,72.494 288.257,72.489 288.243,72.478 288.237,72.455 288.228,72.444 288.216,72.447 288.217,72.438 288.191,72.412 288.199,72.397 288.18,72.385 288.201,72.261 288.227,72.184 288.207,72.156 288.195,72.164 288.16,72.135 288.15,72.094 288.159,72.085 288.141,72.075 288.128,72.04 288.124,72.048 288.094,72.051 288.049,72.089 287.947,72.105 287.944,72.116 287.968,72.131 287.971,72.144 287.966,72.156 287.941,72.162 287.95,72.181 287.934,72.212 287.951,72.235 287.941,72.292 287.966,72.336 287.962,72.352 287.906,72.435 287.894,72.435 287.896,72.397 287.886,72.405 287.867,72.45 287.866,72.466 287.874,72.467 287.869,72.474 287.864,72.468 287.853,72.489 287.84,72.488 287.842,72.496 287.82,72.504 287.85,72.618 287.84,72.644 287.849,72.643 287.856,72.662 287.858,72.695 287.871,72.697 287.873,72.677 287.884,72.699 287.908,72.697 287.949,72.667 287.954,72.671Z",288.0617,72.398,287.82,72.04,288.3564,72.6988]]},"cn/shaanxi/tongchuan":{"vb":[288.3446,71.9582,0.9909,0.8258],"bg":"M289.14,72.48 289.11,72.47 289.13,72.44 289.1,72.41 289.15,72.39 289.14,72.33 289.09,72.35 289.04,72.21 288.97,72.17 288.96,72.22 288.99,72.2 289.05,72.28 289,72.27 289.05,72.39 289,72.42 289.01,72.48 289.08,72.53 289.14,72.48ZM288.92,71.93 288.87,71.95 288.86,72.03 288.93,72.12 288.95,72.07 288.94,72.19 289.02,72.19 289.08,72.34 289.14,72.33 289.15,72.39 289.1,72.41 289.13,72.44 289.11,72.47 289.17,72.49 289.21,72.46 289.28,72.31 289.3,72.34 289.39,72.32 289.43,72.36 289.44,72.22 289.36,72.22 289.27,72.07 289.26,72.17 289.21,72.14 289.23,72.23 289.2,72.22 289.18,72.26 289.14,72.23 289.1,72.26 289.11,72.18 289.08,72.18 289.04,72.07 289.03,72.09 288.95,72.04 288.93,71.97 288.97,71.94 288.92,71.93ZM288.92,71.93 288.97,71.94 288.93,71.97 288.95,72.04 289.03,72.09 289.04,72.07 289.08,72.18 289.11,72.18 289.1,72.26 289.14,72.23 289.18,72.26 289.2,72.22 289.23,72.23 289.21,72.14 289.26,72.17 289.26,72.07 289.29,72.08 289.37,72.04 289.4,71.98 289.5,71.94 289.46,71.79 289.47,71.72 289.25,71.69 289.21,71.61 289.13,71.62 289.09,71.66 289.05,71.65 288.92,71.93Z","polys":[["cn/shaanxi/tongchuan/yaozhou","M289.084,72.526 289.069,72.512 289.041,72.509 289.031,72.488 289.018,72.495 289.004,72.474 289.013,72.458 289.002,72.42 289.017,72.408 289.048,72.405 289.053,72.388 289.032,72.312 289.015,72.31 289.002,72.272 289.014,72.272 289.032,72.296 289.047,72.28 289.032,72.238 288.999,72.202 288.986,72.194 288.965,72.22 288.953,72.191 288.94,72.185 288.939,72.165 288.959,72.127 288.952,72.067 288.944,72.061 288.929,72.07 288.926,72.117 288.906,72.069 288.897,72.089 288.879,72.071 288.891,72.04 288.866,72.032 288.861,71.989 288.825,71.997 288.808,72.02 288.796,72.012 288.751,72.031 288.74,72.068 288.72,72.088 288.707,72.122 288.672,72.149 288.677,72.174 288.662,72.171 288.655,72.201 288.633,72.222 288.641,72.238 288.657,72.233 288.663,72.275 288.645,72.288 288.616,72.291 288.591,72.314 288.601,72.325 288.61,72.314 288.627,72.317 288.585,72.407 288.599,72.432 288.62,72.447 288.688,72.64 288.696,72.637 288.722,72.661 288.77,72.656 288.786,72.691 288.818,72.713 288.823,72.753 288.856,72.728 288.901,72.747 288.899,72.726 288.913,72.723 288.918,72.709 288.974,72.728 288.968,72.639 289.034,72.611 289.06,72.631 289.064,72.599 289.095,72.584 289.084,72.526Z",288.8359,72.3872,288.5846,71.9888,289.0955,72.7534]]},"cn/shaanxi/shangluo":{"vb":[288.7465,73.6811,2.3713,1.976],"bg":"M289.81,73.7 289.82,73.72 289.78,73.71 289.74,73.8 289.66,73.79 289.55,73.87 289.53,73.97 289.6,74.03 289.6,74.08 289.51,74.17 289.53,74.23 289.59,74.25 289.59,74.41 289.65,74.42 289.77,74.38 289.79,74.44 289.83,74.43 289.83,74.49 289.86,74.45 289.91,74.48 289.97,74.39 290.06,74.39 290.14,74.44 290.19,74.29 290.18,74.22 290.22,74.2 290.25,74.09 290.24,73.98 290.2,73.99 290.16,73.96 290.07,74.02 290.01,73.84 289.93,73.72 289.85,73.66 289.81,73.7ZM290.25,74.09 290.29,74.1 290.33,74.01 290.44,74.02 290.54,74.05 290.55,74.15 290.6,74.13 290.59,74.09 290.68,74.02 290.62,73.89 290.59,73.91 290.58,73.88 290.64,73.71 290.44,73.58 290.43,73.52 290.5,73.47 290.48,73.34 290.28,73.36 290.16,73.3 290.11,73.31 290.01,73.4 290.04,73.47 290.01,73.5 290.02,73.6 289.96,73.63 289.96,73.58 289.92,73.6 289.83,73.52 289.79,73.55 289.8,73.61 289.77,73.57 289.74,73.59 289.75,73.67 289.8,73.71 289.85,73.66 289.93,73.71 290.01,73.84 290.07,74.02 290.16,73.96 290.2,73.99 290.24,73.98 290.25,74.09ZM290.6,74.13 290.55,74.15 290.54,74.05 290.33,74.01 290.29,74.1 290.24,74.1 290.22,74.2 290.18,74.22 290.19,74.29 290.14,74.46 290.18,74.6 290.28,74.75 290.3,74.69 290.31,74.87 290.34,74.84 290.37,74.88 290.4,74.86 290.42,74.89 290.48,74.89 290.48,74.74 290.51,74.68 290.54,74.71 290.58,74.68 290.6,74.72 290.7,74.64 290.66,74.62 290.69,74.59 290.66,74.56 290.69,74.52 290.66,74.46 290.69,74.39 290.72,74.34 290.82,74.31 290.78,74.25 290.6,74.13ZM290.49,75.12 290.45,75.03 290.4,75.05 290.46,74.99 290.45,74.9 290.48,74.89 290.42,74.89 290.4,74.86 290.37,74.88 290.34,74.84 290.31,74.87 290.3,74.69 290.28,74.75 290.18,74.6 290.16,74.48 290.08,74.4 289.95,74.39 289.91,74.48 289.86,74.45 289.83,74.49 289.83,74.43 289.79,74.44 289.77,74.38 289.73,74.38 289.61,74.42 289.57,74.47 289.56,74.64 289.61,74.71 289.55,74.83 289.54,74.86 289.57,74.85 289.54,74.89 289.58,74.99 289.65,75.05 289.69,75.05 289.73,75.08 289.85,75.06 290.03,75.14 290.17,75.11 290.23,75.19 290.34,75.19 290.37,75.15 290.47,75.17 290.49,75.12ZM289.62,75.02 289.54,74.89 289.55,74.78 289.49,74.8 289.38,74.73 289.32,74.74 289.31,74.68 289.24,74.6 289.2,74.62 289.1,74.59 289.08,74.54 288.91,74.47 288.89,74.39 288.83,74.46 288.79,74.46 288.83,74.51 288.75,74.63 288.64,74.62 288.59,74.74 288.58,74.98 288.67,74.95 288.69,75.02 288.74,75 288.8,75.05 288.93,75.24 289.06,75.11 289.12,75.19 289.17,75.19 289.23,75.14 289.26,75.17 289.31,75.17 289.35,75.22 289.44,75.2 289.51,75.07 289.6,75.08 289.62,75.02Z","polys":[["cn/shaanxi/shangluo/shangnan","M290.494,75.122 290.528,75.082 290.534,75.049 290.578,75.052 290.601,75.194 290.624,75.21 290.651,75.19 290.657,75.194 290.687,75.258 290.711,75.281 290.72,75.275 290.722,75.237 290.746,75.205 290.766,75.197 290.795,75.201 290.809,75.184 290.814,75.197 290.822,75.194 290.817,75.16 290.831,75.123 290.855,75.119 290.865,75.106 290.922,75.121 290.96,75.047 290.997,75.046 290.983,75.023 290.998,74.977 291.008,74.973 290.997,74.952 291.026,74.934 291.03,74.921 291.026,74.867 290.997,74.778 291.021,74.756 291.027,74.731 291.018,74.717 291.026,74.715 291.025,74.676 291.004,74.634 291.01,74.591 291.004,74.567 290.967,74.522 290.951,74.522 290.941,74.506 290.879,74.484 290.858,74.45 290.842,74.442 290.823,74.403 290.831,74.364 290.817,74.332 290.795,74.321 290.712,74.34 290.69,74.388 290.685,74.454 290.663,74.464 290.688,74.515 290.659,74.546 290.687,74.593 290.663,74.621 290.698,74.632 290.694,74.649 290.662,74.652 290.629,74.703 290.61,74.717 290.595,74.714 290.567,74.674 290.54,74.706 290.515,74.68 290.48,74.729 290.474,74.811 290.487,74.841 290.478,74.854 290.475,74.907 290.457,74.898 290.451,74.903 290.465,74.966 290.46,74.993 290.404,75.046 290.407,75.055 290.416,75.052 290.454,75.028 290.458,75.044 290.465,75.041 290.469,75.077 290.49,75.093 290.494,75.122Z",290.7578,74.8217,290.4043,74.3209,291.03,75.281],["cn/shaanxi/shangluo/zhashui","M289.186,74.221 289.154,74.253 289.147,74.24 289.162,74.221 289.164,74.134 289.121,74.126 289.117,74.092 289.108,74.08 289.071,74.082 289.052,74.057 289.008,74.116 288.978,74.13 288.964,74.126 288.944,74.141 288.917,74.139 288.906,74.178 288.873,74.205 288.854,74.2 288.834,74.234 288.847,74.272 288.914,74.268 288.942,74.317 288.945,74.348 288.934,74.384 288.923,74.41 288.907,74.42 288.9,74.415 288.913,74.471 288.962,74.487 288.995,74.486 289.014,74.522 289.025,74.528 289.042,74.519 289.068,74.545 289.084,74.54 289.089,74.577 289.104,74.594 289.166,74.602 289.195,74.618 289.224,74.594 289.242,74.597 289.264,74.633 289.299,74.657 289.315,74.679 289.314,74.727 289.349,74.755 289.379,74.731 289.415,74.764 289.442,74.767 289.462,74.79 289.472,74.784 289.479,74.795 289.497,74.796 289.502,74.781 289.516,74.778 289.535,74.791 289.54,74.773 289.559,74.788 289.583,74.765 289.608,74.708 289.575,74.667 289.559,74.62 289.584,74.569 289.565,74.476 289.601,74.427 289.591,74.403 289.602,74.367 289.582,74.291 289.593,74.249 289.586,74.24 289.566,74.249 289.533,74.227 289.506,74.168 289.47,74.163 289.449,74.182 289.401,74.173 289.356,74.139 289.317,74.159 289.3,74.156 289.289,74.136 289.252,74.12 289.207,74.14 289.186,74.221ZM289.186,74.221 289.207,74.14 289.173,74.129 289.164,74.134 289.162,74.221 289.186,74.221Z",289.2742,74.4046,288.8344,74.0573,289.6083,74.7955]]},"cn/municipality/sh":{"vb":[300.6351,77.5736,1.5998,1.3332],"bg":"M301.57,78.38 301.5,78.38 301.49,78.36 301.36,78.41 301.38,78.62 301.44,78.65 301.48,78.74 301.65,78.65 301.79,78.65 301.76,78.46 301.69,78.4 301.57,78.38ZM301.98,77.47 301.58,77.33 301.43,77.24 301.39,77.15 301.31,77.09 301.2,77.15 301.12,77.26 301.37,77.56 301.4,77.51 301.43,77.51 301.61,77.63 301.85,77.74 301.92,77.74 301.99,77.68 301.98,77.47ZM301.78,77.92 301.8,77.87 301.77,77.8 301.51,77.65 301.78,77.92ZM301.8,77.85 301.84,77.94 302.11,77.99 302.12,77.91 301.95,77.88 301.82,77.82 301.79,77.82 301.8,77.85Z","polys":[["cn/municipality/sh/huangpu","M301.458,78.055 301.47,78.097 301.495,78.095 301.51,78.063 301.495,78.022 301.463,78.023 301.467,78.049 301.458,78.055Z",301.4836,78.0609,301.4577,78.0221,301.5099,78.0974],["cn/municipality/sh/xuhui","M301.458,78.055 301.439,78.063 301.438,78.079 301.413,78.098 301.415,78.109 301.394,78.117 301.392,78.131 301.405,78.147 301.397,78.154 301.405,78.149 301.422,78.192 301.436,78.189 301.436,78.212 301.451,78.21 301.446,78.224 301.455,78.231 301.469,78.205 301.457,78.164 301.468,78.146 301.466,78.112 301.476,78.102 301.458,78.055Z",301.4394,78.1392,301.3915,78.0546,301.476,78.2313],["cn/municipality/sh/changning","M301.439,78.063 301.428,78.041 301.4,78.057 301.373,78.055 301.345,78.02 301.332,78.1 301.341,78.115 301.391,78.096 301.42,78.098 301.438,78.079 301.439,78.063Z",301.3809,78.0736,301.3318,78.0201,301.4395,78.1149],["cn/municipality/sh/jingan","M301.458,78.055 301.467,78.049 301.463,78.023 301.483,78.023 301.48,77.998 301.461,77.968 301.468,77.907 301.434,77.906 301.431,77.931 301.419,77.948 301.425,77.98 301.43,77.974 301.443,77.985 301.451,78.008 301.428,78.049 301.435,78.047 301.439,78.063 301.458,78.055Z",301.4507,77.9798,301.4186,77.9058,301.483,78.0631],["cn/municipality/sh/putuo","M301.354,78.03 301.373,78.055 301.4,78.057 301.45,78.02 301.451,78.001 301.43,77.974 301.416,77.987 301.4,77.969 301.404,77.957 301.395,77.944 301.37,77.953 301.359,77.946 301.364,77.933 301.353,77.934 301.327,77.959 301.338,77.977 301.367,77.982 301.359,77.99 301.366,77.999 301.381,77.999 301.376,78.019 301.368,78.014 301.354,78.03Z",301.392,77.9989,301.3273,77.9326,301.451,78.0568],["cn/municipality/sh/hongkou","M301.485,77.92 301.468,77.913 301.46,77.952 301.483,78.023 301.516,78.015 301.518,78.008 301.497,77.972 301.503,77.952 301.501,77.943 301.49,77.948 301.485,77.92Z",301.4854,77.9712,301.4601,77.9129,301.5176,78.0225],["cn/municipality/sh/yangpu","M301.516,78.015 301.542,78.008 301.57,77.967 301.559,77.89 301.525,77.867 301.518,77.876 301.506,77.869 301.494,77.892 301.497,77.92 301.485,77.92 301.49,77.948 301.501,77.943 301.497,77.972 301.516,78.015Z",301.5293,77.9391,301.4854,77.8674,301.5695,78.0151],["cn/municipality/sh/minhang","M301.359,78.413 301.424,78.388 301.441,78.372 301.489,78.358 301.496,78.383 301.517,78.369 301.52,78.381 301.553,78.397 301.57,78.383 301.566,78.363 301.575,78.349 301.572,78.341 301.554,78.353 301.562,78.316 301.555,78.305 301.541,78.312 301.541,78.303 301.558,78.272 301.575,78.262 301.551,78.258 301.552,78.247 301.567,78.242 301.555,78.21 301.548,78.218 301.535,78.206 301.515,78.21 301.511,78.201 301.502,78.211 301.486,78.196 301.481,78.217 301.465,78.215 301.463,78.23 301.453,78.231 301.451,78.21 301.436,78.212 301.436,78.189 301.422,78.192 301.405,78.149 301.397,78.154 301.405,78.147 301.403,78.14 301.395,78.144 301.394,78.117 301.415,78.109 301.413,78.098 301.338,78.114 301.332,78.1 301.344,78.034 301.338,78.029 301.315,78.044 301.297,78.039 301.284,78.008 301.254,77.996 301.24,78.024 301.257,78.039 301.263,78.076 301.277,78.094 301.298,78.082 301.356,78.214 301.351,78.233 301.363,78.233 301.372,78.262 301.353,78.29 301.335,78.291 301.333,78.361 301.344,78.36 301.326,78.405 301.359,78.413Z",301.4189,78.2513,301.2399,77.9963,301.5753,78.413],["cn/municipality/sh/baoshan","M301.425,77.98 301.419,77.948 301.431,77.931 301.434,77.906 301.465,77.905 301.497,77.92 301.494,77.892 301.506,77.869 301.523,77.873 301.504,77.841 301.521,77.796 301.507,77.78 301.517,77.779 301.502,77.769 301.506,77.778 301.404,77.672 301.405,77.66 301.376,77.639 301.343,77.623 301.324,77.641 301.32,77.632 301.315,77.639 301.306,77.633 301.301,77.646 301.316,77.669 301.319,77.705 301.337,77.741 301.333,77.773 301.314,77.778 301.34,77.847 301.333,77.867 301.344,77.875 301.349,77.905 301.331,77.934 301.339,77.947 301.364,77.933 301.359,77.946 301.37,77.953 301.395,77.944 301.405,77.976 301.419,77.988 301.425,77.98Z",301.4049,77.8004,301.3009,77.623,301.5229,77.988],["cn/municipality/sh/jiading","M301.154,77.971 301.152,77.984 301.163,77.982 301.171,78.003 301.196,78.009 301.206,77.996 301.214,78.004 301.229,77.992 301.264,77.997 301.284,78.008 301.293,78.036 301.315,78.044 301.334,78.037 301.345,78.02 301.354,78.03 301.368,78.014 301.376,78.019 301.381,77.999 301.359,77.99 301.367,77.982 301.338,77.977 301.327,77.959 301.349,77.905 301.344,77.875 301.333,77.867 301.34,77.847 301.323,77.795 301.315,77.791 301.314,77.778 301.333,77.773 301.337,77.741 301.305,77.647 301.247,77.675 301.241,77.65 301.235,77.652 301.23,77.674 301.214,77.672 301.181,77.713 301.147,77.724 301.148,77.735 301.164,77.748 301.146,77.758 301.159,77.774 301.144,77.8 301.148,77.81 301.114,77.827 301.12,77.835 301.107,77.841 301.108,77.862 301.13,77.871 301.13,77.933 301.144,77.922 301.161,77.96 301.154,77.971Z",301.2444,77.8506,301.1067,77.6471,301.3809,78.0443],["cn/municipality/sh/pudong","M301.57,78.383 301.615,78.378 301.621,78.391 301.693,78.396 301.759,78.455 301.781,78.502 301.769,78.601 301.794,78.651 301.915,78.657 301.944,78.71 301.97,78.692 301.955,78.638 301.994,78.583 301.998,78.528 301.991,78.427 301.963,78.31 301.81,78.089 301.723,77.931 301.603,77.829 301.521,77.796 301.504,77.841 301.515,77.86 301.559,77.89 301.57,77.967 301.542,78.008 301.495,78.022 301.508,78.069 301.495,78.095 301.466,78.112 301.469,78.14 301.457,78.17 301.47,78.196 301.465,78.215 301.481,78.217 301.486,78.196 301.502,78.211 301.511,78.201 301.515,78.21 301.531,78.205 301.548,78.218 301.56,78.215 301.567,78.242 301.549,78.252 301.554,78.262 301.575,78.262 301.558,78.272 301.541,78.303 301.541,78.312 301.555,78.305 301.562,78.316 301.554,78.353 301.572,78.341 301.57,78.383ZM301.943,78.062 301.945,78.104 301.96,78.145 301.996,78.142 302.012,78.096 302.009,78.053 301.957,78.04 301.943,78.062ZM301.883,78.024 301.889,78.062 301.909,78.092 301.919,78.093 301.924,78.034 301.883,78.024Z",301.7422,78.2563,301.4575,77.7964,302.012,78.7099],["cn/municipality/sh/jinshan","M300.997,78.454 301.005,78.518 300.99,78.534 301.022,78.565 301.015,78.597 300.99,78.625 300.991,78.642 301.014,78.623 301.03,78.634 301.038,78.656 301.045,78.653 301.04,78.636 301.049,78.639 301.067,78.604 301.098,78.592 301.105,78.603 301.113,78.596 301.121,78.602 301.118,78.624 301.132,78.623 301.137,78.632 301.127,78.692 301.117,78.697 301.123,78.707 301.153,78.707 301.161,78.716 301.171,78.71 301.175,78.717 301.191,78.704 301.197,78.715 301.2,78.701 301.218,78.698 301.232,78.741 301.271,78.776 301.266,78.81 301.275,78.857 301.362,78.854 301.407,78.797 301.479,78.741 301.437,78.649 301.415,78.653 301.401,78.636 301.404,78.626 301.392,78.635 301.384,78.626 301.382,78.559 301.363,78.547 301.352,78.509 301.337,78.518 301.302,78.516 301.295,78.501 301.288,78.534 301.28,78.536 301.267,78.519 301.247,78.514 301.241,78.491 301.223,78.483 301.186,78.505 301.158,78.498 301.157,78.513 301.139,78.499 301.141,78.526 301.113,78.532 301.121,78.499 301.105,78.498 301.1,78.489 301.089,78.506 301.097,78.523 301.042,78.529 301.025,78.515 301.03,78.462 301.018,78.47 301.015,78.457 300.997,78.454Z",301.2551,78.6481,300.99,78.4538,301.4788,78.8574],["cn/municipality/sh/songjiang","M301.324,78.139 301.278,78.155 301.277,78.167 301.287,78.173 301.281,78.183 301.266,78.179 301.258,78.192 301.247,78.182 301.239,78.188 301.245,78.195 301.224,78.21 301.228,78.175 301.208,78.18 301.182,78.168 301.184,78.205 301.174,78.206 301.165,78.23 301.154,78.23 301.155,78.246 301.113,78.215 301.098,78.233 301.101,78.261 301.118,78.268 301.128,78.292 301.101,78.301 301.088,78.285 301.081,78.296 301.1,78.331 301.086,78.343 301.104,78.368 301.097,78.431 301.065,78.447 301.043,78.425 301.044,78.443 301.028,78.46 301.025,78.511 301.034,78.524 301.097,78.523 301.089,78.506 301.1,78.489 301.105,78.498 301.121,78.499 301.111,78.529 301.132,78.529 301.141,78.526 301.139,78.499 301.157,78.513 301.158,78.498 301.186,78.505 301.223,78.483 301.241,78.491 301.247,78.514 301.267,78.519 301.28,78.536 301.288,78.534 301.295,78.501 301.302,78.516 301.351,78.511 301.351,78.483 301.363,78.477 301.365,78.458 301.36,78.415 301.327,78.409 301.327,78.388 301.344,78.36 301.333,78.361 301.335,78.291 301.353,78.29 301.372,78.262 301.363,78.233 301.351,78.233 301.349,78.223 301.357,78.217 301.324,78.139Z",301.2202,78.3578,301.0249,78.1393,301.372,78.5364],["cn/municipality/sh/qingpu","M301.154,77.971 301.12,77.957 301.105,77.976 301.087,77.949 301.082,77.979 301.063,77.984 301.058,78.015 301.064,78.016 301.077,78.137 301.069,78.16 301.045,78.152 301.042,78.175 301.027,78.168 301.018,78.182 300.984,78.186 300.93,78.171 300.881,78.181 300.858,78.22 300.86,78.232 300.891,78.237 300.902,78.254 300.895,78.301 300.901,78.354 300.911,78.365 300.938,78.367 300.936,78.355 300.95,78.354 300.952,78.336 300.963,78.356 300.99,78.359 301.002,78.413 300.991,78.427 300.993,78.447 301.003,78.459 301.015,78.457 301.018,78.47 301.044,78.443 301.043,78.425 301.065,78.447 301.097,78.431 301.104,78.368 301.086,78.343 301.1,78.331 301.081,78.296 301.088,78.285 301.101,78.301 301.128,78.292 301.118,78.268 301.101,78.261 301.098,78.233 301.113,78.215 301.155,78.246 301.154,78.23 301.165,78.23 301.174,78.206 301.184,78.205 301.182,78.168 301.208,78.18 301.228,78.175 301.224,78.21 301.245,78.195 301.239,78.188 301.247,78.182 301.258,78.192 301.266,78.179 301.281,78.183 301.287,78.173 301.277,78.167 301.278,78.155 301.324,78.139 301.298,78.082 301.277,78.094 301.265,78.08 301.257,78.039 301.24,78.024 301.254,77.998 301.229,77.992 301.214,78.004 301.21,77.995 301.196,78.009 301.184,78.007 301.169,78.001 301.163,77.982 301.152,77.984 301.154,77.971Z",301.0852,78.1959,300.8579,77.9489,301.3239,78.4702],["cn/municipality/sh/suzhou","M300.207,77.874 300.11,77.99 299.92,78.128 299.94,78.169 299.946,78.223 299.989,78.293 300.002,78.34 300.052,78.372 300.135,78.466 300.251,78.489 300.371,78.456 300.358,78.501 300.365,78.557 300.423,78.524 300.42,78.487 300.435,78.497 300.434,78.546 300.452,78.57 300.441,78.593 300.46,78.617 300.455,78.651 300.476,78.67 300.489,78.73 300.504,78.738 300.559,78.629 300.589,78.596 300.609,78.605 300.641,78.594 300.655,78.606 300.659,78.58 300.683,78.554 300.704,78.571 300.713,78.499 300.706,78.468 300.684,78.447 300.698,78.423 300.746,78.436 300.77,78.414 300.77,78.385 300.803,78.372 300.821,78.371 300.847,78.396 300.891,78.375 300.905,78.261 300.893,78.238 300.857,78.228 300.876,78.186 300.93,78.171 301.018,78.182 301.027,78.168 301.042,78.175 301.045,78.152 301.069,78.16 301.077,78.137 301.058,78.015 301.063,77.984 301.082,77.979 301.087,77.949 301.105,77.976 301.115,77.958 301.143,77.973 301.161,77.96 301.144,77.922 301.13,77.933 301.13,77.871 301.107,77.856 301.107,77.838 301.12,77.835 301.114,77.827 301.148,77.81 301.159,77.774 301.146,77.758 301.164,77.748 301.147,77.724 301.181,77.713 301.214,77.672 301.23,77.674 301.235,77.652 301.255,77.674 301.299,77.653 301.306,77.633 301.324,77.641 301.372,77.562 301.289,77.469 301.145,77.265 301.101,77.253 301.061,77.222 300.96,77.222 300.917,77.207 300.782,76.878 300.762,76.871 300.628,76.9 300.466,76.834 300.371,76.915 300.374,76.981 300.391,77.007 300.38,77.031 300.466,77.064 300.469,77.079 300.491,77.092 300.503,77.136 300.531,77.156 300.523,77.188 300.532,77.215 300.555,77.206 300.558,77.218 300.571,77.206 300.584,77.224 300.6,77.279 300.582,77.314 300.601,77.332 300.566,77.367 300.559,77.406 300.592,77.419 300.601,77.468 300.577,77.472 300.566,77.49 300.543,77.49 300.55,77.53 300.573,77.526 300.574,77.514 300.595,77.528 300.606,77.604 300.599,77.617 300.59,77.601 300.555,77.63 300.554,77.676 300.524,77.688 300.514,77.706 300.501,77.704 300.496,77.718 300.432,77.717 300.435,77.726 300.419,77.717 300.207,77.874Z",300.6608,77.8141,299.92,76.8336,301.3722,78.7382],["cn/municipality/sh/hangzhou","M300.655,79.527 300.722,79.436 300.706,79.402 300.698,79.305 300.634,79.283 300.46,79.293 300.438,79.308 300.414,79.388 300.378,79.349 300.4,79.291 300.344,79.315 300.306,79.273 300.333,79.242 300.341,79.206 300.341,79.161 300.329,79.166 300.315,79.087 300.277,79.113 300.205,79.111 300.2,79.098 300.174,79.132 300.175,79.154 300.15,79.168 300.146,79.145 300.111,79.155 300.099,79.126 300.068,79.125 300.065,79.223 300.046,79.227 299.987,79.199 299.965,79.221 299.925,79.176 299.909,79.184 299.874,79.178 299.881,79.155 299.867,79.153 299.849,79.115 299.836,79.125 299.818,79.105 299.794,79.111 299.766,79.099 299.771,79.046 299.729,79.043 299.712,79.021 299.692,79.037 299.709,79.107 299.695,79.19 299.709,79.217 299.668,79.269 299.656,79.26 299.658,79.27 299.633,79.275 299.632,79.231 299.649,79.204 299.592,79.236 299.566,79.203 299.517,79.264 299.452,79.25 299.431,79.291 299.376,79.334 299.349,79.343 299.327,79.309 299.301,79.321 299.278,79.354 299.247,79.355 299.225,79.432 299.218,79.414 299.188,79.428 299.126,79.408 299.09,79.38 299.057,79.41 298.989,79.368 298.988,79.344 298.959,79.346 298.954,79.326 298.879,79.397 298.882,79.493 298.929,79.561 298.846,79.628 298.856,79.64 298.897,79.64 298.887,79.685 298.874,79.689 298.869,79.709 298.903,79.816 298.89,79.843 298.895,79.951 298.872,79.938 298.864,79.952 298.841,79.948 298.841,80.02 298.782,80.092 298.767,80.083 298.754,80.09 298.751,80.108 298.766,80.121 298.74,80.135 298.746,80.243 298.719,80.289 298.693,80.304 298.653,80.379 298.641,80.389 298.62,80.371 298.569,80.398 298.535,80.465 298.5,80.49 298.495,80.571 298.464,80.59 298.449,80.579 298.431,80.593 298.383,80.584 298.359,80.633 298.345,80.635 298.351,80.665 298.39,80.711 298.413,80.716 298.407,80.738 298.465,80.805 298.489,80.795 298.506,80.807 298.517,80.8 298.519,80.829 298.601,80.853 298.636,80.943 298.611,80.925 298.608,80.986 298.62,81.014 298.632,81.013 298.629,81.054 298.685,81.039 298.715,81.057 298.765,81.012 298.764,80.971 298.786,80.944 298.827,80.924 298.87,80.861 298.9,80.846 298.962,80.9 298.95,80.921 298.979,80.955 299.003,81.031 299.126,80.987 299.132,81.011 299.152,81.001 299.19,81.035 299.191,81 299.214,81.005 299.215,80.973 299.192,80.951 299.204,80.932 299.2,80.909 299.229,80.918 299.238,80.967 299.261,80.972 299.287,80.942 299.288,80.922 299.323,80.917 299.324,80.883 299.349,80.866 299.333,80.815 299.34,80.773 299.328,80.751 299.338,80.729 299.368,80.723 299.382,80.699 299.406,80.747 299.427,80.738 299.428,80.714 299.439,80.712 299.455,80.798 299.48,80.846 299.51,80.845 299.536,80.786 299.551,80.795 299.589,80.778 299.616,80.793 299.606,80.757 299.642,80.698 299.679,80.72 299.691,80.689 299.71,80.696 299.719,80.591 299.746,80.571 299.723,80.535 299.764,80.514 299.765,80.456 299.779,80.445 299.777,80.411 299.791,80.369 299.835,80.329 299.853,80.349 299.896,80.361 299.973,80.343 299.967,80.31 299.938,80.292 299.932,80.308 299.92,80.303 299.891,80.209 299.927,80.237 299.977,80.205 299.992,80.224 300.011,80.218 300.03,80.198 300.038,80.121 300.077,80.113 300.096,80.13 300.166,79.982 300.187,80 300.202,79.96 300.221,79.945 300.246,79.954 300.255,79.942 300.274,79.978 300.291,79.954 300.315,79.964 300.346,79.898 300.364,79.891 300.344,79.808 300.326,79.793 300.338,79.771 300.334,79.718 300.313,79.701 300.299,79.715 300.289,79.71 300.303,79.662 300.312,79.656 300.328,79.674 300.352,79.636 300.385,79.627 300.405,79.668 300.419,79.633 300.424,79.662 300.447,79.659 300.461,79.611 300.484,79.604 300.518,79.629 300.593,79.642 300.609,79.633 300.655,79.527Z",299.4765,80.0086,298.345,79.0213,300.7219,81.0572]]},"jp":{"vb":[308.3244,76.3226,3.99,3.325],"bg":"","polys":[["jp/kagoshima","M310.476,76.72 310.454,76.734 310.403,76.724 310.387,76.683 310.361,76.651 310.363,76.676 310.352,76.701 310.327,76.716 310.332,76.72 310.31,76.742 310.284,76.739 310.271,76.729 310.271,76.712 310.262,76.713 310.264,76.725 310.251,76.712 310.227,76.711 310.176,76.745 310.171,76.786 310.184,76.797 310.181,76.784 310.193,76.776 310.208,76.814 310.203,76.845 310.188,76.861 310.193,76.87 310.186,76.862 310.193,76.878 310.189,76.871 310.179,76.88 310.182,76.912 310.173,76.913 310.187,76.907 310.191,76.921 310.198,76.915 310.204,76.926 310.198,76.929 310.212,76.954 310.224,77.034 310.211,77.089 310.202,77.102 310.195,77.098 310.198,77.122 310.182,77.115 310.198,77.123 310.18,77.147 310.187,77.143 310.167,77.21 310.185,77.24 310.189,77.276 310.212,77.262 310.236,77.293 310.251,77.298 310.25,77.317 310.261,77.314 310.255,77.329 310.264,77.323 310.263,77.333 310.252,77.33 310.275,77.337 310.299,77.403 310.317,77.407 310.332,77.47 310.334,77.548 310.307,77.673 310.271,77.749 310.255,77.758 310.255,77.749 310.254,77.762 310.255,77.748 310.251,77.771 310.251,77.763 310.226,77.79 310.194,77.776 310.193,77.745 310.187,77.773 310.16,77.729 310.136,77.769 310.116,77.753 310.107,77.772 310.121,77.764 310.132,77.771 310.164,77.826 310.175,77.838 310.189,77.836 310.19,77.855 310.2,77.85 310.21,77.866 310.204,77.885 310.173,77.901 310.206,77.916 310.207,77.904 310.214,77.905 310.217,77.923 310.226,77.924 310.222,77.938 310.217,77.932 310.199,77.944 310.201,77.963 310.216,77.951 310.215,77.963 310.229,77.964 310.214,77.975 310.229,77.984 310.214,77.994 310.216,78.013 310.237,77.996 310.243,78.008 310.258,77.999 310.278,78.017 310.284,77.985 310.293,77.994 310.288,77.982 310.297,77.984 310.292,77.998 310.308,77.986 310.319,78.002 310.336,77.999 310.354,78.011 310.362,78.002 310.366,78.009 310.391,78.009 310.391,78.002 310.401,78.01 310.402,78.003 310.434,78.017 310.436,78.005 310.459,78.009 310.486,78.03 310.508,78.064 310.516,78.087 310.506,78.117 310.518,78.135 310.542,78.133 310.554,78.116 310.587,78.151 310.597,78.141 310.588,78.131 310.595,78.115 310.626,78.113 310.64,78.1 310.647,78.074 310.646,78.081 310.636,78.069 310.632,78.083 310.63,78.069 310.657,78.055 310.65,78.019 310.668,77.985 310.622,77.972 310.565,77.903 310.546,77.827 310.552,77.822 310.542,77.811 310.548,77.819 310.558,77.809 310.55,77.794 310.538,77.801 310.525,77.774 310.513,77.696 310.514,77.689 310.532,77.697 310.534,77.68 310.546,77.672 310.533,77.685 310.519,77.683 310.515,77.65 310.531,77.664 310.538,77.638 310.52,77.632 310.535,77.633 310.546,77.591 310.539,77.599 310.537,77.591 310.548,77.582 310.548,77.568 310.559,77.572 310.563,77.563 310.571,77.52 310.565,77.52 310.571,77.517 310.565,77.508 310.563,77.514 310.563,77.497 310.577,77.468 310.601,77.448 310.606,77.419 310.619,77.407 310.61,77.371 310.628,77.324 310.636,77.328 310.66,77.303 310.689,77.294 310.706,77.308 310.717,77.304 310.725,77.319 310.731,77.309 310.734,77.334 310.797,77.344 310.796,77.362 310.817,77.382 310.822,77.415 310.801,77.446 310.786,77.489 310.787,77.514 310.766,77.548 310.707,77.556 310.724,77.549 310.71,77.541 310.716,77.531 310.708,77.519 310.719,77.506 310.71,77.493 310.717,77.489 310.697,77.457 310.685,77.461 310.679,77.449 310.625,77.464 310.591,77.509 310.592,77.521 310.638,77.574 310.665,77.562 310.673,77.569 310.676,77.561 310.68,77.576 310.685,77.562 310.698,77.559 310.707,77.589 310.698,77.597 310.698,77.649 310.688,77.673 310.696,77.674 310.703,77.703 310.732,77.714 310.756,77.751 310.778,77.831 310.803,77.883 310.79,77.928 310.79,78.008 310.753,78.068 310.767,78.113 310.744,78.185 310.731,78.208 310.714,78.21 310.653,78.276 310.678,78.289 310.677,78.33 310.655,78.377 310.66,78.389 310.669,78.367 310.683,78.375 310.684,78.343 310.694,78.347 310.708,78.334 310.717,78.341 310.716,78.313 310.743,78.303 310.748,78.29 310.761,78.298 310.765,78.285 310.792,78.272 310.793,78.259 310.807,78.262 310.811,78.249 310.874,78.24 310.901,78.213 310.916,78.213 310.921,78.196 310.963,78.176 310.979,78.156 310.973,78.134 310.995,78.13 310.985,78.115 311.003,78.101 311.007,78.059 311.017,78.043 311.065,78.044 311.086,78.01 311.13,77.971 311.131,77.959 311.123,77.956 311.108,77.972 311.083,77.968 311.077,77.979 311.084,77.974 311.073,77.949 311.105,77.92 311.109,77.891 311.017,77.852 311.017,77.812 311.056,77.725 311.078,77.703 311.091,77.717 311.084,77.701 311.097,77.702 311.109,77.676 311.109,77.692 311.121,77.678 311.138,77.699 311.144,77.688 311.16,77.697 311.17,77.641 311.2,77.618 311.189,77.556 311.205,77.523 311.186,77.485 311.188,77.457 311.165,77.435 311.128,77.454 311.079,77.404 311.054,77.444 311.045,77.413 311.026,77.394 311.029,77.35 311.013,77.326 311.017,77.275 310.979,77.269 310.99,77.23 310.971,77.22 310.931,77.218 310.917,77.191 310.901,77.196 310.884,77.188 310.875,77.134 310.888,77.125 310.895,77.082 310.914,77.07 310.897,77.067 310.882,77.018 310.866,76.999 310.842,76.986 310.816,76.988 310.8,76.976 310.795,76.941 310.782,76.926 310.777,76.878 310.737,76.831 310.703,76.815 310.703,76.788 310.721,76.753 310.699,76.743 310.655,76.701 310.652,76.678 310.623,76.671 310.61,76.625 310.592,76.626 310.597,76.641 310.583,76.672 310.542,76.68 310.54,76.699 310.506,76.693 310.492,76.704 310.477,76.696 310.476,76.72ZM310.599,79.489 310.665,79.393 310.656,79.397 310.663,79.391 310.672,79.303 310.648,79.273 310.599,79.253 310.581,79.225 310.573,79.229 310.57,79.22 310.577,79.22 310.544,79.198 310.529,79.196 310.527,79.203 310.514,79.185 310.499,79.19 310.497,79.165 310.494,79.187 310.471,79.177 310.464,79.183 310.462,79.217 310.447,79.224 310.42,79.273 310.378,79.279 310.381,79.34 310.393,79.389 310.403,79.392 310.413,79.42 310.413,79.466 310.419,79.46 310.443,79.51 310.477,79.513 310.493,79.524 310.502,79.514 310.522,79.524 310.531,79.513 310.538,79.522 310.556,79.517 310.599,79.489ZM311.033,78.989 311.055,78.965 311.052,78.883 311.065,78.839 311.079,78.829 311.072,78.73 311.083,78.692 311.071,78.68 311.073,78.658 311.066,78.658 311.056,78.617 311.046,78.64 311.033,78.64 311.031,78.657 311.003,78.698 311.009,78.727 310.989,78.767 310.993,78.786 310.979,78.786 310.959,78.844 310.94,78.87 310.948,78.875 310.942,78.9 310.953,78.982 310.944,79.02 310.874,79.168 310.864,79.174 310.849,79.168 310.866,79.252 310.857,79.311 310.872,79.349 310.884,79.351 310.896,79.328 310.937,79.304 310.96,79.313 310.968,79.308 310.965,79.279 310.981,79.269 310.968,79.235 310.979,79.211 310.959,79.181 310.969,79.174 310.963,79.149 310.999,79.048 311.028,79.039 311.033,78.989ZM310.125,76.729 310.148,76.747 310.149,76.763 310.163,76.768 310.178,76.727 310.171,76.704 310.177,76.712 310.18,76.698 310.209,76.674 310.205,76.65 310.195,76.648 310.194,76.658 310.186,76.658 310.188,76.621 310.201,76.609 310.191,76.609 310.175,76.562 310.164,76.587 310.156,76.564 310.154,76.585 310.146,76.58 310.159,76.599 310.155,76.61 310.131,76.581 310.129,76.59 310.107,76.584 310.106,76.6 310.122,76.605 310.107,76.607 310.114,76.615 310.098,76.614 310.109,76.623 310.095,76.622 310.091,76.633 310.11,76.65 310.117,76.68 310.111,76.715 310.125,76.729ZM309.726,77.394 309.744,77.364 309.738,77.34 309.748,77.32 309.756,77.319 309.758,77.33 309.769,77.326 309.778,77.28 309.801,77.254 309.793,77.231 309.805,77.224 309.786,77.21 309.781,77.234 309.789,77.243 309.783,77.259 309.776,77.258 309.776,77.284 309.767,77.28 309.756,77.294 309.749,77.289 309.706,77.311 309.697,77.321 309.702,77.335 309.688,77.34 309.693,77.356 309.677,77.394 309.682,77.4 309.658,77.405 309.665,77.442 309.681,77.444 309.684,77.46 309.697,77.459 309.706,77.438 309.714,77.46 309.712,77.444 309.738,77.41 309.726,77.394ZM309.862,77.148 309.855,77.16 309.873,77.167 309.872,77.196 309.898,77.178 309.904,77.16 309.925,77.168 309.931,77.142 309.92,77.131 309.931,77.123 309.923,77.103 309.939,77.093 309.905,77.096 309.919,77.121 309.911,77.134 309.882,77.112 309.862,77.08 309.835,77.076 309.817,77.106 309.821,77.133 309.835,77.141 309.844,77.093 309.843,77.113 309.853,77.117 309.865,77.109 309.859,77.12 309.841,77.119 309.845,77.153 309.859,77.141 309.862,77.148ZM310.251,79.211 310.264,79.217 310.265,79.196 310.235,79.164 310.213,79.16 310.2,79.146 310.191,79.161 310.181,79.143 310.166,79.146 310.167,79.134 310.156,79.142 310.143,79.135 310.167,79.165 310.169,79.184 310.195,79.176 310.191,79.206 310.21,79.235 310.231,79.233 310.234,79.216 310.251,79.211ZM310.251,76.499 310.26,76.496 310.259,76.486 310.269,76.488 310.267,76.464 310.253,76.455 310.257,76.446 310.229,76.46 310.235,76.471 310.22,76.47 310.21,76.525 310.215,76.532 310.23,76.512 310.242,76.527 310.235,76.513 310.251,76.499ZM310.863,78.75 310.857,78.727 310.841,78.75 310.837,78.784 310.861,78.785 310.868,78.764 310.863,78.75ZM309.816,77.226 309.83,77.233 309.825,77.212 309.845,77.199 309.836,77.189 309.84,77.169 309.821,77.176 309.811,77.198 309.816,77.226ZM310.178,76.531 310.188,76.504 310.178,76.524 310.171,76.523 310.168,76.547 310.159,76.539 310.161,76.564 310.169,76.567 310.178,76.531ZM310.191,76.573 310.198,76.592 310.197,76.58 310.208,76.587 310.205,76.599 310.211,76.575 310.205,76.579 310.209,76.569 310.195,76.54 310.191,76.573ZM309.434,78.118 309.45,78.118 309.453,78.085 309.445,78.085 309.434,78.118ZM311.022,77.842 311.035,77.836 311.032,77.822 311.022,77.823 311.022,77.842Z",310.9923,77.5071,309.4336,76.4457,311.2054,79.5244]]},"jp/kagoshima":{"vb":[308.3244,76.3226,3.99,3.325],"bg":"M309.34,82.46 309.35,82.43 309.38,82.42 309.36,82.38 309.4,82.37 309.41,82.33 309.43,82.33 309.42,82.27 309.39,82.25 309.45,82.25 309.46,82.21 309.48,82.23 309.49,82.21 309.5,82.25 309.52,82.22 309.52,82.17 309.54,82.14 309.54,82.22 309.56,82.23 309.52,82.29 309.57,82.3 309.57,82.32 309.53,82.33 309.54,82.36 309.49,82.39 309.46,82.38 309.44,82.45 309.41,82.45 309.45,82.48 309.46,82.47 309.48,82.51 309.43,82.53 309.4,82.49 309.37,82.52 309.34,82.46ZM309.7,82.2 309.66,82.23 309.63,82.22 309.65,82.21 309.64,82.18 309.65,82.19 309.66,82.18 309.65,82.12 309.67,82.16 309.65,82.07 309.69,82.03 309.69,82.09 309.72,82.14 309.7,82.2ZM309.96,78.63 309.93,78.66 309.9,78.62 309.94,78.6 309.96,78.63ZM310.27,78.71 310.27,78.69 310.3,78.66 310.32,78.68 310.31,78.7 310.27,78.71ZM310.4,78.66 310.43,78.65 310.45,78.66 310.44,78.68 310.4,78.66ZM309.19,81.12 309.22,81.1 309.22,81.15 309.19,81.12ZM309.59,80.66 309.6,80.63 309.62,80.67 309.6,80.68 309.59,80.66ZM309.74,80.35 309.73,80.41 309.7,80.45 309.68,80.37 309.74,80.35ZM309.53,80.01 309.54,79.98 309.55,80.01 309.53,80.01ZM309.88,80.13 309.84,80.07 309.85,80.03 309.89,80.05 309.92,80.12 309.88,80.13ZM309.92,79.86 309.95,79.91 309.93,79.93 309.9,79.89 309.92,79.86ZM309.31,82.32 309.34,82.27 309.37,82.29 309.39,82.26 309.4,82.29 309.41,82.28 309.39,82.25 309.42,82.27 309.43,82.33 309.41,82.33 309.4,82.37 309.36,82.4 309.3,82.36 309.26,82.36 309.26,82.34 309.31,82.32ZM309.16,82.45 309.13,82.44 309.16,82.44 309.18,82.42 309.21,82.44 309.23,82.41 309.25,82.44 309.28,82.41 309.3,82.41 309.29,82.4 309.27,82.39 309.25,82.41 309.21,82.37 309.26,82.34 309.26,82.36 309.3,82.36 309.38,82.42 309.33,82.47 309.29,82.45 309.23,82.47 309.16,82.45ZM309.18,82.38 309.18,82.36 309.2,82.37 309.22,82.4 309.18,82.38ZM309.15,82.79 309.15,82.74 309.17,82.71 309.17,82.79 309.15,82.79ZM309.23,82.69 309.22,82.7 309.21,82.69 309.22,82.67 309.22,82.61 309.2,82.6 309.18,82.55 309.21,82.52 309.24,82.54 309.2,82.55 309.22,82.58 309.24,82.59 309.26,82.56 309.26,82.58 309.27,82.57 309.27,82.59 309.24,82.6 309.26,82.6 309.24,82.61 309.25,82.64 309.28,82.61 309.26,82.64 309.29,82.63 309.29,82.66 309.3,82.64 309.32,82.67 309.34,82.64 309.35,82.66 309.32,82.73 309.32,82.67 309.29,82.68 309.28,82.72 309.25,82.65 309.23,82.69ZM309.25,82.79 309.21,82.78 309.21,82.74 309.23,82.77 309.27,82.76 309.26,82.81 309.25,82.79ZM309.29,82.57 309.28,82.52 309.27,82.55 309.26,82.54 309.29,82.49 309.26,82.5 309.28,82.47 309.26,82.48 309.25,82.47 309.25,82.52 309.22,82.48 309.21,82.49 309.18,82.49 309.17,82.46 309.15,82.47 309.13,82.44 309.23,82.47 309.28,82.45 309.31,82.47 309.34,82.46 309.37,82.52 309.4,82.49 309.43,82.53 309.4,82.53 309.4,82.59 309.34,82.57 309.36,82.59 309.38,82.66 309.36,82.62 309.33,82.63 309.3,82.6 309.29,82.57ZM309.59,82.2 309.62,82.15 309.62,82.2 309.64,82.2 309.64,82.18 309.65,82.21 309.61,82.22 309.57,82.3 309.53,82.3 309.56,82.23 309.54,82.22 309.54,82.14 309.56,82.15 309.58,82.13 309.62,82.11 309.59,82.2ZM309.96,82.32 310.01,82.26 310.03,82.26 310.03,82.29 310,82.32 309.98,82.39 309.94,82.41 309.91,82.36 309.96,82.32ZM308.95,83.2 308.98,83.14 308.92,83.09 308.92,83.05 308.93,83.03 308.91,83.01 308.91,82.98 308.97,82.98 308.98,83.01 308.96,83.02 308.97,83.03 308.97,83.09 309.04,83.16 309,83.27 308.97,83.23 308.95,83.23 308.95,83.2ZM308.97,83.19 308.95,83.2 308.9,83.18 308.88,83.07 308.9,82.97 308.93,83.03 308.92,83.05 308.92,83.09 308.98,83.14 308.97,83.19ZM308.96,83.31 308.92,83.31 308.92,83.27 308.88,83.23 308.9,83.18 308.96,83.2 308.95,83.23 308.97,83.23 309,83.27 308.99,83.3 308.96,83.31ZM308.62,83.76 308.6,83.73 308.58,83.74 308.58,83.7 308.6,83.71 308.71,83.65 308.62,83.76ZM308.58,83.8 308.56,83.81 308.52,83.76 308.53,83.7 308.58,83.7 308.58,83.74 308.6,83.73 308.62,83.76 308.58,83.8ZM308.4,84.24 308.4,84.22 308.41,84.22 308.43,84.2 308.46,84.26 308.42,84.26 308.4,84.24Z","polys":[["jp/kagoshima/46201","M310.561,77.887 310.584,77.93 310.571,77.941 310.54,77.945 310.528,77.903 310.518,77.89 310.502,77.888 310.49,77.869 310.506,77.84 310.509,77.784 310.488,77.754 310.484,77.698 310.472,77.703 310.452,77.691 310.433,77.65 310.448,77.626 310.447,77.596 310.428,77.583 310.411,77.545 310.387,77.524 310.402,77.497 310.413,77.502 310.428,77.485 310.424,77.459 310.438,77.448 310.467,77.453 310.471,77.439 310.459,77.412 310.442,77.411 310.443,77.371 310.437,77.374 310.435,77.35 310.42,77.346 310.413,77.32 310.433,77.297 310.455,77.291 310.498,77.311 310.506,77.302 310.502,77.28 310.536,77.267 310.585,77.286 310.586,77.304 310.574,77.303 310.572,77.314 310.563,77.317 310.565,77.333 310.599,77.36 310.598,77.377 310.62,77.405 310.606,77.419 310.602,77.447 310.577,77.468 310.563,77.497 310.563,77.514 310.565,77.508 310.571,77.517 310.565,77.52 310.571,77.52 310.563,77.563 310.559,77.572 310.548,77.568 310.548,77.582 310.537,77.591 310.539,77.599 310.546,77.591 310.535,77.633 310.521,77.627 310.519,77.635 310.538,77.638 310.531,77.664 310.514,77.654 310.519,77.683 310.533,77.685 310.546,77.672 310.534,77.68 310.532,77.697 310.514,77.689 310.513,77.696 310.525,77.774 310.538,77.801 310.55,77.794 310.558,77.809 310.548,77.819 310.542,77.811 310.552,77.822 310.546,77.826 310.561,77.887ZM310.625,77.562 310.608,77.531 310.592,77.521 310.598,77.498 310.606,77.497 310.628,77.462 310.678,77.449 310.685,77.461 310.696,77.456 310.717,77.489 310.71,77.493 310.719,77.506 310.708,77.519 310.716,77.531 310.71,77.541 310.724,77.549 310.685,77.562 310.68,77.576 310.676,77.561 310.673,77.569 310.665,77.562 310.639,77.574 310.628,77.556 310.625,77.562Z",310.4928,77.607,310.3867,77.2674,310.7239,77.945],["jp/kagoshima/46203","M310.929,78.041 310.917,78.039 310.899,78.008 310.889,78.011 310.874,77.981 310.861,77.978 310.868,77.95 310.862,77.938 310.812,77.922 310.792,77.942 310.803,77.883 310.761,77.783 310.759,77.758 310.78,77.74 310.794,77.744 310.818,77.674 310.812,77.642 310.794,77.624 310.807,77.599 310.803,77.582 310.817,77.573 310.823,77.486 310.847,77.48 310.856,77.468 310.89,77.495 310.929,77.549 310.916,77.577 310.924,77.624 310.915,77.637 310.903,77.637 310.901,77.663 310.916,77.688 310.945,77.694 310.962,77.817 310.972,77.818 310.964,77.844 310.959,77.836 310.952,77.846 310.946,77.838 310.944,77.848 310.929,77.85 310.908,77.829 310.908,77.803 310.896,77.794 310.897,77.828 310.914,77.85 310.917,77.911 310.931,77.956 310.925,77.966 310.939,78.019 310.929,78.041Z",310.8576,77.7556,310.7591,77.4679,310.9721,78.0413],["jp/kagoshima/46204","M310.247,77.917 310.269,77.915 310.302,77.878 310.331,77.923 310.363,77.919 310.37,77.908 310.376,77.925 310.363,77.943 310.369,78.008 310.319,78.002 310.308,77.986 310.292,77.998 310.297,77.984 310.288,77.982 310.293,77.994 310.284,77.985 310.278,78.017 310.253,77.977 310.267,77.947 310.243,77.929 310.247,77.917Z",310.3154,77.9473,310.2429,77.878,310.3761,78.0167],["jp/kagoshima/46206","M310.221,77.007 310.198,76.915 310.191,76.921 310.187,76.907 310.173,76.913 310.182,76.912 310.179,76.88 310.189,76.871 310.193,76.878 310.186,76.862 310.193,76.87 310.188,76.861 310.203,76.845 310.207,76.809 310.199,76.787 310.191,76.786 310.193,76.776 310.181,76.784 310.184,76.797 310.171,76.782 310.181,76.738 310.227,76.711 310.233,76.713 310.224,76.75 310.237,76.778 310.233,76.798 310.251,76.816 310.245,76.862 310.297,76.899 310.312,76.935 310.296,76.972 310.287,76.973 310.267,76.95 310.263,77.008 310.242,77 310.221,77.007Z",310.1885,76.8593,310.1708,76.7109,310.3123,77.0076],["jp/kagoshima/46208","M310.314,76.934 310.298,76.915 310.297,76.899 310.245,76.862 310.251,76.816 310.233,76.798 310.237,76.778 310.224,76.749 310.233,76.712 310.242,76.711 310.262,76.716 310.264,76.725 310.262,76.713 310.271,76.712 310.271,76.729 310.284,76.739 310.31,76.742 310.332,76.72 310.327,76.716 310.352,76.701 310.363,76.676 310.361,76.651 310.387,76.683 310.403,76.724 310.454,76.734 310.476,76.72 310.484,76.726 310.514,76.806 310.505,76.806 310.479,76.854 310.461,76.858 310.457,76.888 310.416,76.89 310.409,76.912 310.368,76.919 310.368,76.93 310.354,76.927 310.343,76.945 310.314,76.934Z",310.3718,76.7987,310.2245,76.6515,310.5135,76.9451],["jp/kagoshima/46210","M310.539,78.134 310.522,78.137 310.506,78.117 310.516,78.087 310.509,78.065 310.532,78.043 310.544,77.988 310.539,77.944 310.571,77.941 310.586,77.93 310.624,77.974 310.668,77.985 310.65,78.019 310.658,78.054 310.63,78.069 310.632,78.083 310.636,78.069 310.648,78.079 310.635,78.107 310.591,78.12 310.597,78.141 310.587,78.151 310.56,78.118 310.539,78.134Z",310.5923,78.0405,310.5062,77.9302,310.6677,78.1508],["jp/kagoshima/46213","M310.949,78.919 310.942,78.865 310.959,78.844 310.979,78.786 310.993,78.786 310.989,78.767 311.009,78.727 311.003,78.698 311.031,78.657 311.033,78.64 311.046,78.64 311.057,78.617 311.083,78.701 311.072,78.73 311.079,78.829 311.066,78.838 311.054,78.874 311.049,78.902 311.059,78.912 311.048,78.979 311.029,78.99 310.985,78.95 310.978,78.907 310.949,78.919ZM310.863,78.75 310.868,78.764 310.861,78.785 310.837,78.784 310.841,78.75 310.857,78.727 310.863,78.75Z",311.0247,78.8037,310.837,78.6171,311.0834,78.9899],["jp/kagoshima/46214","M310.76,77.764 310.732,77.714 310.703,77.703 310.696,77.674 310.688,77.673 310.698,77.649 310.698,77.597 310.707,77.589 310.698,77.558 310.767,77.547 310.787,77.514 310.786,77.489 310.801,77.446 310.814,77.454 310.811,77.476 310.828,77.496 310.812,77.555 310.817,77.573 310.803,77.582 310.807,77.599 310.794,77.624 310.812,77.642 310.818,77.674 310.794,77.744 310.773,77.744 310.76,77.764Z",310.751,77.6068,310.6882,77.4457,310.8279,77.7641],["jp/kagoshima/46215","M309.726,77.394 309.738,77.41 309.712,77.444 309.714,77.46 309.706,77.438 309.697,77.459 309.684,77.46 309.681,77.444 309.665,77.442 309.658,77.405 309.682,77.4 309.677,77.394 309.693,77.356 309.688,77.34 309.702,77.335 309.697,77.321 309.706,77.311 309.749,77.289 309.756,77.294 309.767,77.28 309.776,77.284 309.776,77.258 309.783,77.259 309.789,77.243 309.781,77.234 309.786,77.21 309.805,77.224 309.793,77.231 309.801,77.254 309.778,77.28 309.769,77.326 309.758,77.33 309.756,77.319 309.748,77.32 309.738,77.34 309.744,77.364 309.726,77.394ZM309.816,77.226 309.811,77.198 309.821,77.176 309.84,77.169 309.836,77.189 309.845,77.199 309.825,77.212 309.83,77.233 309.816,77.226ZM309.864,77.148 309.859,77.141 309.845,77.153 309.841,77.119 309.859,77.12 309.865,77.109 309.853,77.117 309.843,77.113 309.844,77.093 309.835,77.141 309.821,77.133 309.817,77.106 309.835,77.076 309.862,77.08 309.882,77.112 309.911,77.134 309.919,77.121 309.905,77.096 309.939,77.093 309.923,77.103 309.931,77.123 309.92,77.131 309.931,77.142 309.925,77.168 309.904,77.16 309.898,77.178 309.872,77.196 309.873,77.167 309.855,77.16 309.864,77.148ZM310.375,77.285 310.362,77.282 310.353,77.26 310.324,77.273 310.312,77.251 310.284,77.263 310.252,77.231 310.24,77.231 310.236,77.215 310.198,77.211 310.18,77.229 310.167,77.21 310.187,77.143 310.18,77.147 310.198,77.123 310.182,77.115 310.198,77.122 310.195,77.098 310.202,77.102 310.209,77.092 310.221,77.056 310.22,77.007 310.242,77 310.263,77.008 310.267,76.95 310.287,76.973 310.296,76.972 310.315,76.933 310.343,76.945 310.338,76.961 310.348,76.997 310.378,77.01 310.4,77.038 310.4,77.107 310.415,77.132 310.449,77.14 310.457,77.169 310.465,77.156 310.46,77.116 310.469,77.114 310.476,77.06 310.486,77.056 310.498,77.067 310.508,77.063 310.507,77.044 310.516,77.045 310.534,77.058 310.569,77.058 310.59,77.081 310.575,77.113 310.555,77.114 310.525,77.151 310.518,77.197 310.501,77.21 310.503,77.256 310.483,77.274 310.474,77.3 310.455,77.291 310.433,77.297 310.415,77.321 310.411,77.298 310.378,77.3 310.375,77.285Z",310.3056,77.1269,309.6581,76.9332,310.59,77.4604],["jp/kagoshima/46216","M310.313,77.655 310.335,77.524 310.315,77.4 310.324,77.392 310.33,77.349 310.377,77.333 310.378,77.3 310.397,77.295 310.405,77.304 310.41,77.297 310.42,77.346 310.435,77.35 310.437,77.374 310.443,77.371 310.442,77.411 310.459,77.412 310.471,77.439 310.467,77.453 310.438,77.448 310.424,77.459 310.428,77.485 310.413,77.502 310.402,77.497 310.387,77.524 310.411,77.545 310.428,77.583 310.447,77.596 310.448,77.626 310.433,77.655 310.386,77.678 310.357,77.677 310.348,77.662 310.313,77.655Z",310.3794,77.4863,310.3134,77.295,310.471,77.6777],["jp/kagoshima/46217","M310.955,77.586 310.937,77.58 310.926,77.565 310.929,77.549 310.894,77.5 310.855,77.469 310.86,77.453 310.864,77.462 310.884,77.459 310.879,77.424 310.866,77.416 310.869,77.396 310.903,77.404 310.911,77.394 310.898,77.348 310.899,77.3 310.887,77.293 310.901,77.268 310.875,77.243 310.887,77.187 310.901,77.196 310.917,77.191 310.931,77.218 310.971,77.22 310.99,77.23 310.979,77.269 311.017,77.275 311.013,77.326 311.029,77.35 311.026,77.394 311.045,77.413 311.054,77.444 311.079,77.404 311.128,77.454 311.164,77.435 311.17,77.442 311.156,77.475 311.124,77.484 311.109,77.508 311.03,77.48 311.015,77.503 311.04,77.535 311.039,77.545 311.019,77.561 311.024,77.584 311.003,77.598 310.985,77.58 310.968,77.583 310.969,77.595 310.961,77.595 310.963,77.581 310.955,77.586Z",310.9687,77.3924,310.8549,77.187,311.1701,77.5978],["jp/kagoshima/46218","M310.808,77.45 310.801,77.446 310.818,77.426 310.823,77.404 310.811,77.369 310.796,77.362 310.797,77.344 310.734,77.334 310.731,77.309 310.725,77.319 310.717,77.304 310.706,77.308 310.69,77.294 310.672,77.304 310.69,77.265 310.701,77.273 310.709,77.262 310.713,77.273 310.723,77.258 310.689,77.252 310.701,77.235 310.691,77.235 310.696,77.207 310.657,77.194 310.636,77.162 310.626,77.1 310.614,77.099 310.606,77.082 310.589,77.079 310.619,77.065 310.608,77.05 310.62,77.02 310.637,77.011 310.661,77.02 310.676,77.009 310.691,77.013 310.729,77.044 310.782,77.006 310.842,76.986 310.882,77.018 310.897,77.067 310.914,77.07 310.895,77.082 310.888,77.125 310.875,77.134 310.885,77.189 310.875,77.243 310.901,77.268 310.887,77.293 310.9,77.305 310.898,77.348 310.911,77.399 310.869,77.396 310.866,77.416 310.879,77.424 310.883,77.46 310.864,77.462 310.86,77.453 310.847,77.48 310.823,77.486 310.813,77.48 310.808,77.45Z",310.6963,77.236,310.5895,76.9861,310.914,77.4859],["jp/kagoshima/46219","M310.316,77.4 310.314,77.407 310.299,77.403 310.275,77.337 310.252,77.33 310.263,77.333 310.264,77.323 310.255,77.329 310.261,77.314 310.25,77.317 310.251,77.298 310.236,77.293 310.212,77.262 310.186,77.272 310.179,77.229 310.196,77.212 310.236,77.215 310.24,77.231 310.252,77.231 310.284,77.263 310.312,77.251 310.324,77.273 310.356,77.26 310.362,77.282 310.378,77.286 310.377,77.333 310.33,77.349 310.316,77.4Z",310.3147,77.3087,310.1791,77.2124,310.3777,77.4066],["jp/kagoshima/46220","M309.433,78.117 309.445,78.085 309.453,78.085 309.45,78.118 309.433,78.117ZM310.217,78.011 310.214,77.994 310.229,77.984 310.214,77.975 310.229,77.964 310.215,77.963 310.216,77.951 310.201,77.963 310.199,77.944 310.217,77.932 310.222,77.938 310.226,77.924 310.217,77.923 310.214,77.905 310.207,77.904 310.206,77.916 310.173,77.901 310.204,77.885 310.21,77.866 310.2,77.85 310.19,77.855 310.189,77.836 310.175,77.838 310.164,77.826 310.132,77.771 310.119,77.764 310.108,77.776 310.11,77.757 310.122,77.754 310.135,77.77 310.16,77.729 310.187,77.773 310.193,77.745 310.193,77.776 310.226,77.79 310.251,77.763 310.251,77.771 310.255,77.748 310.254,77.762 310.255,77.749 310.255,77.758 310.271,77.749 310.313,77.654 310.348,77.662 310.357,77.677 310.386,77.678 310.435,77.652 310.446,77.677 310.422,77.691 310.381,77.771 310.36,77.771 310.341,77.798 310.327,77.869 310.312,77.885 310.296,77.881 310.262,77.919 310.246,77.918 310.243,77.929 310.267,77.947 310.251,77.971 310.262,78.001 310.243,78.008 310.237,77.996 310.217,78.011Z",310.2552,77.8325,309.4333,77.6518,310.4459,78.1178],["jp/kagoshima/46221","M310.965,77.68 310.972,77.645 310.969,77.636 310.956,77.636 310.976,77.626 310.974,77.582 310.985,77.58 311.01,77.596 311.026,77.578 311.02,77.56 311.039,77.545 311.038,77.531 311.015,77.504 311.03,77.48 311.109,77.508 311.124,77.484 311.156,77.475 311.17,77.443 311.188,77.457 311.186,77.485 311.205,77.523 311.189,77.556 311.201,77.615 311.17,77.641 311.16,77.697 311.144,77.688 311.138,77.699 311.121,77.678 311.109,77.692 311.109,77.676 311.097,77.702 311.084,77.701 311.091,77.717 311.078,77.703 311.05,77.723 311.054,77.706 311.032,77.7 311.02,77.681 311.001,77.71 310.965,77.68Z",310.9746,77.5834,310.9565,77.4434,311.2054,77.7234],["jp/kagoshima/46223","M310.513,78.06 310.509,78.065 310.486,78.03 310.459,78.009 310.436,78.005 310.434,78.017 310.402,78.003 310.401,78.01 310.391,78.002 310.389,78.009 310.369,78.008 310.363,77.943 310.376,77.925 310.37,77.908 310.363,77.919 310.331,77.923 310.312,77.885 310.338,77.84 310.341,77.798 310.36,77.771 310.381,77.771 310.422,77.691 310.443,77.677 310.458,77.697 310.484,77.699 310.487,77.752 310.511,77.8 310.506,77.84 310.49,77.869 310.502,77.888 310.518,77.89 310.528,77.903 310.54,77.939 310.544,77.988 310.532,78.043 310.513,78.06Z",310.4059,77.8707,310.3116,77.6767,310.5441,78.0647],["jp/kagoshima/46224","M310.533,76.905 310.54,76.893 310.529,76.883 310.499,76.901 310.478,76.855 310.505,76.806 310.514,76.806 310.507,76.776 310.476,76.72 310.477,76.696 310.492,76.704 310.506,76.693 310.54,76.699 310.542,76.68 310.583,76.672 310.597,76.641 310.592,76.626 310.609,76.624 310.623,76.671 310.652,76.678 310.655,76.701 310.721,76.753 310.703,76.788 310.706,76.904 310.691,76.91 310.675,76.936 310.662,76.976 310.626,76.998 310.613,76.97 310.595,76.981 310.59,76.971 310.572,76.969 310.533,76.905Z",310.6029,76.8109,310.4758,76.6243,310.721,76.9977],["jp/kagoshima/46225","M310.474,77.3 310.483,77.274 310.503,77.256 310.501,77.21 310.518,77.197 310.525,77.151 310.555,77.114 310.575,77.113 310.589,77.079 310.606,77.082 310.614,77.099 310.626,77.1 310.636,77.162 310.657,77.194 310.696,77.207 310.691,77.235 310.701,77.235 310.689,77.252 310.723,77.258 310.713,77.273 310.709,77.262 310.701,77.273 310.69,77.265 310.672,77.304 310.66,77.303 310.636,77.328 310.628,77.324 310.614,77.35 310.611,77.385 310.599,77.378 310.599,77.36 310.565,77.333 310.563,77.317 310.572,77.314 310.574,77.303 310.586,77.303 310.574,77.275 310.531,77.268 310.502,77.28 310.506,77.302 310.498,77.311 310.474,77.3Z",310.598,77.2321,310.4738,77.079,310.7232,77.3852],["jp/kagoshima/46392","M310.457,77.166 310.449,77.14 310.415,77.132 310.4,77.107 310.4,77.038 310.378,77.01 310.348,76.997 310.338,76.96 310.354,76.927 310.368,76.93 310.368,76.919 310.409,76.912 310.415,76.89 310.43,76.883 310.447,76.893 310.457,76.888 310.461,76.858 310.472,76.854 310.482,76.858 310.499,76.901 310.529,76.883 310.54,76.892 310.535,76.914 310.564,76.945 310.572,76.969 310.59,76.971 310.595,76.981 310.613,76.97 310.628,77 310.608,77.05 310.619,77.064 310.602,77.067 310.593,77.08 310.577,77.074 310.569,77.058 310.534,77.058 310.509,77.044 310.507,77.064 310.475,77.061 310.469,77.114 310.46,77.116 310.465,77.156 310.457,77.166Z",310.5007,77.0116,310.3376,76.8541,310.6278,77.1663],["jp/kagoshima/46404","M310.125,76.728 310.111,76.715 310.117,76.68 310.11,76.65 310.091,76.633 310.095,76.622 310.109,76.623 310.098,76.614 310.114,76.615 310.107,76.607 310.122,76.605 310.106,76.6 310.107,76.584 310.129,76.59 310.131,76.581 310.155,76.61 310.159,76.599 310.146,76.58 310.154,76.585 310.156,76.564 310.164,76.587 310.175,76.562 310.191,76.609 310.201,76.609 310.188,76.621 310.186,76.658 310.194,76.658 310.195,76.648 310.205,76.65 310.209,76.674 310.18,76.698 310.177,76.712 310.171,76.704 310.178,76.727 310.163,76.768 310.149,76.763 310.148,76.747 310.125,76.728ZM310.192,76.573 310.195,76.54 310.209,76.569 310.205,76.579 310.211,76.575 310.205,76.599 310.208,76.587 310.197,76.58 310.198,76.592 310.192,76.573ZM310.178,76.532 310.169,76.567 310.161,76.564 310.159,76.539 310.168,76.547 310.171,76.523 310.178,76.524 310.188,76.504 310.178,76.532ZM310.25,76.499 310.235,76.513 310.242,76.527 310.23,76.512 310.215,76.532 310.22,76.47 310.235,76.471 310.229,76.46 310.257,76.446 310.253,76.455 310.267,76.464 310.269,76.488 310.259,76.486 310.26,76.496 310.25,76.499Z",310.1601,76.6656,310.0911,76.4457,310.2689,76.7679],["jp/kagoshima/46452","M310.701,77.025 310.676,77.009 310.661,77.02 310.637,77.011 310.632,77.02 310.62,77.015 310.626,76.998 310.662,76.976 310.675,76.936 310.691,76.91 310.706,76.904 310.703,76.815 310.737,76.831 310.777,76.878 310.784,76.931 310.795,76.941 310.8,76.975 310.816,76.988 310.729,77.044 310.701,77.025Z",310.7324,76.9295,310.6203,76.8148,310.8164,77.0442],["jp/kagoshima/46468","M311,77.79 310.984,77.793 310.965,77.774 310.945,77.693 310.916,77.688 310.901,77.663 310.903,77.637 310.915,77.637 310.924,77.624 310.916,77.577 310.926,77.562 310.962,77.596 310.974,77.582 310.976,77.626 310.956,77.636 310.969,77.636 310.972,77.645 310.964,77.679 311.001,77.71 311.02,77.681 311.032,77.7 311.054,77.706 311.05,77.723 311.06,77.72 311.021,77.796 311,77.79Z",310.9366,77.6791,310.901,77.5618,311.0604,77.7964],["jp/kagoshima/46482","M310.963,77.764 310.984,77.793 311.021,77.796 311.017,77.849 310.987,77.852 310.98,77.863 310.976,77.847 310.971,77.857 310.977,77.838 310.973,77.843 310.965,77.828 310.972,77.818 310.962,77.817 310.957,77.733 310.963,77.764ZM311.02,77.84 311.022,77.823 311.032,77.822 311.035,77.836 311.023,77.846 311.02,77.84Z",310.9915,77.7977,310.9565,77.7328,311.0354,77.8626],["jp/kagoshima/46490","M310.875,78.19 310.863,78.2 310.834,78.184 310.846,78.15 310.836,78.152 310.843,78.146 310.835,78.145 310.833,78.126 310.807,78.088 310.808,78.075 310.825,78.085 310.831,78.066 310.85,78.062 310.838,78.025 310.825,78.023 310.818,78.05 310.803,78.032 310.768,78.047 310.79,78.008 310.793,77.943 310.811,77.922 310.835,77.924 310.867,77.945 310.861,77.978 310.874,77.981 310.888,78.01 310.899,78.008 310.926,78.043 310.911,78.085 310.945,78.106 310.907,78.15 310.91,78.159 310.875,78.19Z",310.8866,78.0609,310.7677,77.9216,310.9449,78.2003],["jp/kagoshima/46491","M310.667,78.38 310.66,78.389 310.655,78.377 310.677,78.33 310.678,78.289 310.653,78.276 310.714,78.21 310.731,78.208 310.744,78.185 310.767,78.113 310.754,78.084 310.754,78.067 310.763,78.061 310.757,78.057 310.802,78.032 310.819,78.05 310.83,78.02 310.85,78.062 310.831,78.066 310.825,78.085 310.808,78.075 310.807,78.088 310.833,78.126 310.835,78.145 310.843,78.146 310.835,78.151 310.846,78.15 310.832,78.178 310.863,78.2 310.882,78.188 310.899,78.217 310.874,78.24 310.847,78.249 310.83,78.242 310.808,78.251 310.807,78.262 310.793,78.259 310.793,78.271 310.766,78.284 310.761,78.298 310.748,78.29 310.743,78.303 310.716,78.313 310.717,78.341 310.708,78.334 310.694,78.347 310.684,78.343 310.683,78.375 310.67,78.367 310.667,78.38Z",310.8152,78.2041,310.6532,78.0198,310.8994,78.3887],["jp/kagoshima/46492","M310.882,78.188 310.945,78.106 310.91,78.085 310.939,78.017 310.917,77.911 310.914,77.85 310.897,77.828 310.897,77.794 310.908,77.803 310.908,77.829 310.929,77.85 310.944,77.848 310.946,77.838 310.952,77.846 310.959,77.836 310.963,77.844 310.977,77.837 310.97,77.849 310.973,77.858 310.979,77.85 310.979,77.862 311.01,77.846 311.063,77.876 311.106,77.887 311.105,77.92 311.073,77.949 311.084,77.974 311.077,77.979 311.083,77.968 311.108,77.972 311.123,77.956 311.132,77.964 311.065,78.044 311.017,78.043 311.007,78.059 311.003,78.101 310.985,78.115 310.995,78.13 310.973,78.134 310.979,78.156 310.963,78.176 310.921,78.196 310.915,78.213 310.901,78.213 310.882,78.188Z",311.0136,78.004,310.8822,77.7941,311.1322,78.2134],["jp/kagoshima/46501","M310.977,79.12 310.963,79.149 310.969,79.165 310.959,79.179 310.963,79.19 310.917,79.201 310.882,79.14 310.903,79.117 310.944,79.02 310.953,78.982 310.949,78.919 310.976,78.907 310.985,78.95 311.021,78.976 311.035,79.009 311.028,79.039 310.999,79.048 310.977,79.12Z",310.9637,79.055,310.8823,78.9069,311.0352,79.2007],["jp/kagoshima/46502","M310.875,79.348 310.857,79.311 310.866,79.252 310.849,79.172 310.869,79.173 310.881,79.147 310.917,79.201 310.963,79.19 310.975,79.199 310.979,79.22 310.968,79.235 310.981,79.269 310.965,79.279 310.968,79.308 310.96,79.313 310.937,79.304 310.896,79.328 310.884,79.351 310.875,79.348Z",310.9176,79.2488,310.8487,79.1469,310.9813,79.3506],["jp/kagoshima/46505","M310.599,79.489 310.556,79.517 310.538,79.522 310.531,79.513 310.522,79.524 310.502,79.514 310.493,79.524 310.477,79.513 310.443,79.51 310.419,79.46 310.413,79.466 310.413,79.42 310.403,79.392 310.393,79.389 310.381,79.34 310.378,79.279 310.42,79.273 310.447,79.224 310.462,79.217 310.464,79.183 310.471,79.177 310.494,79.187 310.497,79.165 310.499,79.19 310.514,79.185 310.527,79.203 310.529,79.196 310.544,79.198 310.577,79.22 310.57,79.22 310.573,79.229 310.581,79.225 310.599,79.253 310.648,79.273 310.672,79.303 310.663,79.391 310.656,79.397 310.665,79.393 310.599,79.489ZM310.25,79.211 310.234,79.216 310.231,79.233 310.21,79.235 310.191,79.206 310.195,79.176 310.169,79.184 310.167,79.165 310.143,79.135 310.156,79.142 310.167,79.134 310.166,79.146 310.181,79.143 310.191,79.161 310.2,79.146 310.213,79.16 310.235,79.164 310.265,79.196 310.264,79.217 310.25,79.211Z",310.5245,79.3446,310.143,79.1343,310.6717,79.5244]]},"jp/kagoshima/46201":{"vb":[310.0999,77.2267,0.9108,0.759],"bg":"","polys":[],"marks":[["jp/kagoshima/46201/city",310.5469,77.5155],["jp/kagoshima/46201/sakura",310.6214,77.5113],["jp/kagoshima/46201/south",310.5417,77.8298]]},"jp/kagoshima/46203":{"vb":[310.4802,77.4335,0.7707,0.6423],"bg":"","polys":[],"marks":[["jp/kagoshima/46203/sakura",310.8562,77.7841],["jp/kagoshima/46203/south",310.8487,77.789]]},"jp/kagoshima/46204":{"vb":[310.2162,77.8696,0.1865,0.1554],"bg":"","polys":[],"marks":[["jp/kagoshima/46204/south",310.2949,77.9766]]},"jp/kagoshima/46206":{"vb":[310.0421,76.6931,0.3988,0.3324],"bg":"","polys":[],"marks":[["jp/kagoshima/46206/north",310.2034,76.8731]]},"jp/kagoshima/46208":{"vb":[310.1717,76.6338,0.3946,0.3288],"bg":"","polys":[],"marks":[["jp/kagoshima/46208/north",310.3605,76.7714]]},"jp/kagoshima/46210":{"vb":[310.4387,77.917,0.2964,0.247],"bg":"","polys":[],"marks":[["jp/kagoshima/46210/south",310.6021,78.0467]]},"jp/kagoshima/46213":{"vb":[310.7097,78.5948,0.501,0.4175],"bg":"","polys":[],"marks":[["jp/kagoshima/46213/island",310.9973,78.7741]]},"jp/kagoshima/46214":{"vb":[310.5441,77.4266,0.4279,0.3566],"bg":"","polys":[],"marks":[["jp/kagoshima/46214/sakura",310.7415,77.6186]]},"jp/kagoshima/46215":{"vb":[309.6022,76.7619,1.0438,0.8698],"bg":"","polys":[],"marks":[["jp/kagoshima/46215/north",310.2608,77.1751],["jp/kagoshima/46215/island",309.7911,77.2608]]},"jp/kagoshima/46216":{"vb":[310.135,77.272,0.5144,0.4287],"bg":"","polys":[],"marks":[["jp/kagoshima/46216/south",310.3615,77.4299],["jp/kagoshima/46216/north",310.3524,77.4016],["jp/kagoshima/46216/city",310.3653,77.463]]},"jp/kagoshima/46217":{"vb":[310.7364,77.1624,0.552,0.46],"bg":"","polys":[],"marks":[["jp/kagoshima/46217/south",311.0064,77.395],["jp/kagoshima/46217/sakura",310.9738,77.3584]]},"jp/kagoshima/46218":{"vb":[310.4159,76.9561,0.6717,0.5598],"bg":"","polys":[],"marks":[["jp/kagoshima/46218/north",310.7834,77.1813]]},"jp/kagoshima/46219":{"vb":[310.1478,77.2007,0.2611,0.2176],"bg":"","polys":[],"marks":[["jp/kagoshima/46219/north",310.2847,77.3199],["jp/kagoshima/46219/city",310.2824,77.3051]]},"jp/kagoshima/46220":{"vb":[309.3726,77.4123,1.1341,0.9451],"bg":"","polys":[],"marks":[["jp/kagoshima/46220/south",310.2532,77.818]]},"jp/kagoshima/46221":{"vb":[310.8928,77.4266,0.3763,0.3135],"bg":"","polys":[],"marks":[["jp/kagoshima/46221/south",311.0885,77.6637],["jp/kagoshima/46221/sakura",311.0718,77.6444]]},"jp/kagoshima/46223":{"vb":[310.1671,77.6534,0.5215,0.4346],"bg":"","polys":[],"marks":[["jp/kagoshima/46223/south",310.4406,77.8729],["jp/kagoshima/46223/city",310.5269,77.9223]]},"jp/kagoshima/46224":{"vb":[310.3474,76.6019,0.5019,0.4183],"bg":"","polys":[],"marks":[["jp/kagoshima/46224/north",310.6182,76.8068]]},"jp/kagoshima/46225":{"vb":[310.3928,77.0607,0.4115,0.3429],"bg":"","polys":[],"marks":[["jp/kagoshima/46225/sakura",310.5719,77.3148],["jp/kagoshima/46225/north",310.618,77.2662]]},"jp/kagoshima/46392":{"vb":[310.2729,76.8354,0.4196,0.3496],"bg":"","polys":[],"marks":[["jp/kagoshima/46392/north",310.4581,77.0065]]},"jp/kagoshima/46404":{"vb":[309.9635,76.4264,0.4331,0.3609],"bg":"","polys":[],"marks":[["jp/kagoshima/46404/north",310.1592,76.6269],["jp/kagoshima/46404/island",310.2367,76.4928]]},"jp/kagoshima/46452":{"vb":[310.5643,76.8011,0.3082,0.2569],"bg":"","polys":[],"marks":[["jp/kagoshima/46452/north",310.7461,76.947]]},"jp/kagoshima/46468":{"vb":[310.823,77.5477,0.3153,0.2628],"bg":"","polys":[],"marks":[["jp/kagoshima/46468/sakura",310.993,77.7112]]},"jp/kagoshima/46482":{"vb":[310.9087,77.725,0.1745,0.1454],"bg":"","polys":[],"marks":[["jp/kagoshima/46482/sakura",311.0013,77.8341]]},"jp/kagoshima/46490":{"vb":[310.669,77.9049,0.3745,0.3121],"bg":"","polys":[],"marks":[["jp/kagoshima/46490/south",310.8211,78.0545],["jp/kagoshima/46490/sakura",310.8537,78.0993]]},"jp/kagoshima/46491":{"vb":[310.5284,77.9976,0.4959,0.4132],"bg":"","polys":[],"marks":[["jp/kagoshima/46491/sakura",310.7591,78.1311],["jp/kagoshima/46491/south",310.7271,78.15]]},"jp/kagoshima/46492":{"vb":[310.7254,77.7689,0.5636,0.4696],"bg":"","polys":[],"marks":[["jp/kagoshima/46492/sakura",311.0062,77.9551],["jp/kagoshima/46492/south",310.9651,77.8774]]},"jp/kagoshima/46501":{"vb":[310.7613,78.8893,0.3949,0.3291],"bg":"","polys":[],"marks":[["jp/kagoshima/46501/island",310.9586,78.9968]]},"jp/kagoshima/46502":{"vb":[310.7781,79.1346,0.2738,0.2282],"bg":"","polys":[],"marks":[["jp/kagoshima/46502/island",310.9555,79.248]]},"jp/kagoshima/46505":{"vb":[310.1113,79.0826,0.5921,0.4934],"bg":"","polys":[],"marks":[["jp/kagoshima/46505/island",310.4868,79.4133]]},"kr":{"vb":[304.01,66.52,7.51,9.2],"polys":[["kr/seoul","M306.77,68.68 L306.81,68.61 L306.85,68.65 L306.88,68.64 L306.90,68.62 L306.91,68.55 L306.95,68.52 L306.98,68.57 L306.98,68.53 L307.02,68.46 L307.05,68.48 L307.10,68.48 L307.09,68.54 L307.11,68.55 L307.12,68.61 L307.10,68.67 L307.18,68.64 L307.18,68.69 L307.14,68.75 L307.16,68.76 L307.15,68.79 L307.07,68.86 L307.04,68.85 L307.04,68.82 L307.01,68.83 L307.01,68.81 L306.97,68.85 L306.93,68.84 L306.90,68.86 L306.87,68.77 L306.82,68.80 L306.82,68.70 L306.77,68.69 L306.77,68.68Z",306.98,68.66,306.77,68.46,307.18,68.86],["kr/busan","M309.31,71.96 L309.27,71.98 L309.23,72.18 L309.20,72.19 L309.20,72.21 L309.14,72.22 L309.12,72.25 L309.12,72.30 L309.05,72.27 L309.04,72.29 L309.10,72.36 L309.09,72.38 L309.04,72.32 L308.97,72.40 L308.95,72.33 L308.84,72.33 L308.84,72.43 L308.81,72.42 L308.80,72.37 L308.83,72.34 L308.84,72.29 L308.80,72.22 L308.85,72.22 L308.89,72.13 L309.00,72.10 L309.01,72.05 L309.05,72.04 L309.06,72.01 L309.08,72.02 L309.11,71.99 L309.15,71.91 L309.18,71.93 L309.20,71.92 L309.21,71.88 L309.27,71.88 L309.29,71.91 L309.28,71.95 L309.31,71.96Z",309.06,72.16,308.8,71.88,309.31,72.43],["kr/daegu","M308.53,71.44 L308.51,71.45 L308.51,71.51 L308.45,71.51 L308.37,71.55 L308.39,71.55 L308.41,71.50 L308.38,71.48 L308.35,71.41 L308.42,71.43 L308.44,71.41 L308.39,71.35 L308.39,71.32 L308.42,71.26 L308.47,71.26 L308.48,71.23 L308.43,71.19 L308.39,71.19 L308.42,71.09 L308.44,71.07 L308.48,71.07 L308.47,71.11 L308.49,71.13 L308.53,71.10 L308.53,71.01 L308.59,71.01 L308.62,70.96 L308.69,70.95 L308.73,70.97 L308.75,71.02 L308.74,71.08 L308.77,71.15 L308.71,71.23 L308.72,71.26 L308.68,71.28 L308.70,71.33 L308.69,71.38 L308.63,71.41 L308.61,71.38 L308.62,71.36 L308.58,71.36 L308.55,71.39 L308.53,71.44Z",308.56,71.25,308.35,70.95,308.77,71.55],["kr/incheon","M306.29,69.10 L306.32,69.11 L306.31,69.12 L306.28,69.11 L306.29,69.10ZM306.11,69.09 L306.16,69.15 L306.12,69.19 L306.09,69.16 L306.09,69.13 L306.11,69.09ZM306.47,69.07 L306.49,69.08 L306.50,69.12 L306.46,69.16 L306.43,69.15 L306.44,69.09 L306.47,69.07ZM306.41,68.89 L306.44,68.95 L306.42,68.96 L306.40,68.91 L306.41,68.89ZM306.58,68.76 L306.59,68.77 L306.57,68.79 L306.51,68.81 L306.50,68.84 L306.44,68.88 L306.42,68.88 L306.40,68.84 L306.37,68.84 L306.36,68.81 L306.43,68.75 L306.49,68.75 L306.50,68.71 L306.57,68.74 L306.58,68.76ZM306.46,68.69 L306.48,68.70 L306.47,68.74 L306.43,68.72 L306.46,68.69ZM306.31,68.67 L306.36,68.71 L306.33,68.72 L306.33,68.70 L306.31,68.67ZM306.80,68.64 L306.74,68.78 L306.77,68.80 L306.77,68.87 L306.66,68.99 L306.62,68.99 L306.60,68.93 L306.61,68.68 L306.57,68.63 L306.63,68.60 L306.66,68.56 L306.75,68.62 L306.80,68.64ZM306.23,68.53 L306.26,68.53 L306.25,68.57 L306.23,68.54 L306.23,68.53ZM306.33,68.39 L306.32,68.44 L306.37,68.47 L306.38,68.51 L306.34,68.55 L306.32,68.49 L306.27,68.45 L306.29,68.44 L306.29,68.40 L306.33,68.39ZM306.27,68.29 L306.34,68.32 L306.29,68.37 L306.27,68.36 L306.23,68.39 L306.21,68.36 L306.24,68.29 L306.27,68.29ZM306.53,68.41 L306.53,68.55 L306.55,68.60 L306.52,68.64 L306.38,68.60 L306.37,68.56 L306.41,68.54 L306.39,68.48 L306.35,68.46 L306.35,68.33 L306.40,68.28 L306.44,68.27 L306.51,68.34 L306.51,68.37 L306.53,68.41ZM304.71,68.25 L304.71,68.31 L304.69,68.31 L304.68,68.28 L304.71,68.25ZM304.69,68.05 L304.73,68.05 L304.70,68.15 L304.64,68.13 L304.61,68.08 L304.62,68.06 L304.64,68.07 L304.69,68.05Z",305.71,68.62,304.61,68.05,306.8,69.19],["kr/gwangju","M306.91,72.07 L307.02,72.20 L306.99,72.31 L306.95,72.34 L306.92,72.32 L306.86,72.33 L306.82,72.37 L306.78,72.37 L306.74,72.29 L306.68,72.29 L306.65,72.27 L306.67,72.20 L306.66,72.17 L306.69,72.13 L306.72,72.14 L306.74,72.08 L306.77,72.07 L306.76,72.10 L306.81,72.13 L306.88,72.08 L306.89,72.09 L306.91,72.07Z",306.83,72.22,306.65,72.07,307.02,72.37],["kr/daejeon","M307.49,70.62 L307.44,70.69 L307.41,70.66 L307.39,70.58 L307.37,70.57 L307.37,70.65 L307.34,70.69 L307.32,70.65 L307.28,70.63 L307.28,70.58 L307.25,70.56 L307.28,70.46 L307.28,70.36 L307.33,70.35 L307.38,70.24 L307.41,70.26 L307.40,70.30 L307.48,70.30 L307.50,70.31 L307.50,70.37 L307.54,70.35 L307.56,70.38 L307.53,70.40 L307.50,70.48 L307.49,70.59 L307.49,70.62Z",307.4,70.47,307.25,70.24,307.56,70.69],["kr/ulsan","M309.45,71.49 L309.44,71.52 L309.47,71.59 L309.44,71.73 L309.35,71.79 L309.37,71.80 L309.35,71.89 L309.36,71.93 L309.32,71.94 L309.31,71.96 L309.28,71.95 L309.29,71.91 L309.27,71.88 L309.21,71.88 L309.22,71.85 L309.20,71.80 L309.16,71.81 L309.11,71.72 L309.00,71.67 L308.97,71.62 L309.02,71.59 L309.03,71.56 L309.01,71.53 L309.05,71.49 L309.08,71.51 L309.07,71.45 L309.09,71.41 L309.14,71.40 L309.15,71.38 L309.21,71.38 L309.26,71.41 L309.26,71.48 L309.31,71.49 L309.36,71.45 L309.41,71.47 L309.45,71.49Z",309.22,71.67,308.97,71.38,309.47,71.96],["kr/sejong","M307.29,69.95 L307.31,69.97 L307.28,70.04 L307.31,70.11 L307.40,70.17 L307.41,70.24 L307.36,70.26 L307.36,70.31 L307.33,70.35 L307.26,70.37 L307.20,70.32 L307.21,70.30 L307.17,70.22 L307.20,70.12 L307.16,70.08 L307.17,69.97 L307.14,69.93 L307.17,69.89 L307.21,69.90 L307.25,69.95 L307.29,69.95Z",307.27,70.13,307.14,69.89,307.41,70.37],["kr/gyeonggi","M306.61,69.04 L306.57,69.08 L306.61,69.11 L306.62,69.15 L306.65,69.16 L306.65,69.19 L306.61,69.17 L306.61,69.19 L306.59,69.17 L306.57,69.20 L306.55,69.19 L306.54,69.17 L306.57,69.12 L306.55,69.08 L306.58,69.06 L306.61,69.04ZM307.75,69.18 L307.69,69.30 L307.64,69.29 L307.63,69.36 L307.57,69.40 L307.57,69.43 L307.52,69.41 L307.50,69.43 L307.46,69.43 L307.46,69.47 L307.40,69.50 L307.40,69.55 L307.31,69.60 L307.29,69.65 L307.15,69.54 L307.12,69.54 L307.08,69.59 L307.00,69.59 L306.91,69.64 L306.91,69.61 L306.89,69.59 L306.87,69.60 L306.79,69.45 L306.75,69.45 L306.76,69.33 L306.77,69.31 L306.80,69.31 L306.81,69.27 L306.79,69.24 L306.75,69.25 L306.69,69.33 L306.66,69.26 L306.69,69.11 L306.79,69.14 L306.79,69.10 L306.83,69.07 L306.77,69.07 L306.69,69.00 L306.78,68.83 L306.74,68.78 L306.75,68.74 L306.77,68.68 L306.83,68.72 L306.82,68.80 L306.87,68.77 L306.90,68.86 L306.93,68.84 L306.97,68.85 L307.01,68.81 L307.01,68.83 L307.04,68.82 L307.04,68.85 L307.07,68.86 L307.15,68.79 L307.16,68.76 L307.14,68.75 L307.18,68.69 L307.18,68.64 L307.10,68.67 L307.12,68.61 L307.11,68.55 L307.09,68.54 L307.10,68.48 L307.05,68.48 L307.02,68.46 L306.98,68.53 L306.99,68.56 L306.98,68.57 L306.95,68.52 L306.91,68.55 L306.90,68.62 L306.88,68.64 L306.85,68.65 L306.81,68.61 L306.80,68.64 L306.73,68.62 L306.66,68.56 L306.63,68.60 L306.57,68.63 L306.52,68.45 L306.52,68.37 L306.56,68.36 L306.57,68.38 L306.61,68.39 L306.66,68.33 L306.68,68.27 L306.66,68.26 L306.69,68.22 L306.67,68.19 L306.68,68.09 L306.72,68.11 L306.75,68.09 L306.74,68.06 L306.83,68.03 L306.83,67.97 L306.86,67.97 L306.87,67.99 L306.89,67.95 L306.90,67.91 L306.85,67.88 L306.83,67.91 L306.82,67.89 L306.80,67.90 L306.75,67.83 L306.77,67.79 L306.88,67.69 L306.90,67.72 L306.95,67.71 L306.97,67.73 L306.99,67.71 L306.99,67.67 L307.11,67.59 L307.11,67.66 L307.13,67.68 L307.15,67.66 L307.19,67.78 L307.23,67.80 L307.27,67.75 L307.29,67.76 L307.28,67.82 L307.32,67.88 L307.39,67.85 L307.41,67.85 L307.41,67.87 L307.43,67.85 L307.46,68.00 L307.54,68.02 L307.55,68.07 L307.61,68.09 L307.62,68.11 L307.60,68.21 L307.59,68.20 L307.53,68.25 L307.54,68.30 L307.52,68.33 L307.55,68.38 L307.51,68.42 L307.54,68.44 L307.56,68.43 L307.54,68.55 L307.56,68.57 L307.60,68.54 L307.63,68.55 L307.71,68.63 L307.79,68.63 L307.85,68.68 L307.78,68.75 L307.81,68.86 L307.78,68.95 L307.76,68.96 L307.77,69.04 L307.75,69.13 L307.75,69.18Z",307.19,68.62,306.52,67.59,307.85,69.65],["kr/gangwon","M309.37,69.28 L309.34,69.28 L309.30,69.33 L309.27,69.32 L309.27,69.35 L309.23,69.39 L309.23,69.43 L309.20,69.44 L309.10,69.35 L309.08,69.36 L309.07,69.40 L308.92,69.36 L308.90,69.43 L308.85,69.42 L308.83,69.38 L308.79,69.37 L308.75,69.41 L308.75,69.46 L308.74,69.44 L308.70,69.44 L308.69,69.42 L308.54,69.36 L308.49,69.32 L308.47,69.34 L308.43,69.33 L308.40,69.31 L308.40,69.28 L308.34,69.26 L308.30,69.29 L308.28,69.28 L308.28,69.24 L308.33,69.21 L308.34,69.18 L308.32,69.17 L308.27,69.19 L308.20,69.13 L308.18,69.17 L308.13,69.17 L308.04,69.22 L308.02,69.14 L307.99,69.12 L307.95,69.13 L307.92,69.16 L307.94,69.22 L307.90,69.27 L307.87,69.25 L307.86,69.27 L307.82,69.28 L307.77,69.27 L307.75,69.19 L307.77,69.04 L307.76,68.96 L307.78,68.95 L307.81,68.86 L307.78,68.75 L307.85,68.68 L307.79,68.63 L307.71,68.63 L307.63,68.55 L307.60,68.54 L307.56,68.57 L307.54,68.55 L307.56,68.43 L307.54,68.44 L307.51,68.42 L307.55,68.38 L307.52,68.33 L307.54,68.30 L307.53,68.25 L307.59,68.20 L307.60,68.21 L307.62,68.11 L307.61,68.09 L307.55,68.07 L307.54,68.02 L307.46,68.00 L307.43,67.85 L307.41,67.87 L307.41,67.85 L307.39,67.85 L307.32,67.88 L307.28,67.82 L307.29,67.76 L307.27,67.75 L307.23,67.80 L307.19,67.78 L307.15,67.66 L307.13,67.68 L307.11,67.66 L307.11,67.59 L307.16,67.53 L307.20,67.55 L307.25,67.52 L307.31,67.55 L307.39,67.52 L307.51,67.57 L307.59,67.52 L307.64,67.54 L307.69,67.53 L307.70,67.51 L307.73,67.52 L307.78,67.50 L307.80,67.54 L307.89,67.51 L307.98,67.55 L308.07,67.56 L308.22,67.46 L308.28,67.38 L308.32,67.12 L308.35,67.12 L308.43,67.25 L308.44,67.32 L308.47,67.35 L308.47,67.42 L308.52,67.47 L308.59,67.66 L308.61,67.80 L308.79,68.12 L308.84,68.17 L308.83,68.19 L308.88,68.27 L309.06,68.50 L309.05,68.55 L309.12,68.65 L309.12,68.73 L309.19,68.82 L309.20,68.88 L309.25,68.94 L309.27,69.02 L309.33,69.08 L309.36,69.15 L309.34,69.16 L309.34,69.24 L309.37,69.28Z",308.24,68.29,307.11,67.12,309.37,69.46],["kr/chungbuk","M308.65,69.40 L308.63,69.44 L308.59,69.43 L308.55,69.51 L308.44,69.60 L308.43,69.68 L308.45,69.72 L308.42,69.78 L308.38,69.77 L308.37,69.79 L308.32,69.77 L308.28,69.71 L308.24,69.69 L308.24,69.72 L308.22,69.72 L308.22,69.77 L308.14,69.74 L308.09,69.79 L308.06,69.77 L308.03,69.87 L308.07,69.93 L308.02,69.90 L308.00,69.92 L307.96,69.89 L307.93,69.95 L307.89,69.95 L307.94,70.01 L307.93,70.06 L307.89,70.04 L307.88,70.01 L307.85,70.04 L307.85,70.07 L307.80,70.10 L307.88,70.15 L307.91,70.22 L307.88,70.26 L307.89,70.45 L307.84,70.52 L307.85,70.57 L307.88,70.57 L307.89,70.54 L307.97,70.60 L308.01,70.57 L308.05,70.59 L308.03,70.62 L308.05,70.68 L307.99,70.68 L307.98,70.70 L308.00,70.75 L307.96,70.83 L307.96,70.87 L307.88,70.94 L307.86,70.92 L307.80,70.93 L307.79,70.95 L307.71,70.92 L307.69,70.88 L307.66,70.92 L307.66,70.89 L307.59,70.78 L307.60,70.65 L307.53,70.61 L307.49,70.62 L307.50,70.48 L307.53,70.40 L307.56,70.38 L307.54,70.35 L307.50,70.37 L307.50,70.31 L307.48,70.30 L307.40,70.30 L307.40,70.17 L307.31,70.11 L307.28,70.04 L307.31,69.97 L307.29,69.95 L307.34,69.89 L307.34,69.86 L307.41,69.86 L307.40,69.80 L307.36,69.75 L307.34,69.75 L307.34,69.71 L307.31,69.70 L307.29,69.65 L307.31,69.60 L307.40,69.55 L307.40,69.50 L307.46,69.47 L307.46,69.43 L307.50,69.43 L307.52,69.41 L307.57,69.43 L307.57,69.40 L307.63,69.36 L307.64,69.29 L307.69,69.30 L307.75,69.18 L307.77,69.27 L307.82,69.28 L307.86,69.27 L307.87,69.25 L307.90,69.27 L307.94,69.22 L307.92,69.16 L307.99,69.12 L308.04,69.18 L308.04,69.22 L308.13,69.17 L308.18,69.17 L308.20,69.13 L308.27,69.19 L308.32,69.17 L308.34,69.18 L308.33,69.21 L308.28,69.24 L308.28,69.28 L308.30,69.29 L308.34,69.26 L308.40,69.28 L308.40,69.31 L308.43,69.33 L308.47,69.34 L308.49,69.32 L308.54,69.36 L308.63,69.39 L308.65,69.40Z",307.96,70.03,307.28,69.12,308.65,70.95],["kr/chungnam","M306.43,70.40 L306.46,70.45 L306.40,70.43 L306.39,70.41 L306.43,70.40ZM306.36,70.07 L306.39,70.08 L306.40,70.11 L306.39,70.16 L306.44,70.36 L306.42,70.38 L306.41,70.36 L306.37,70.37 L306.34,70.33 L306.31,70.13 L306.34,70.08 L306.36,70.07ZM306.91,69.64 L307.00,69.59 L307.08,69.59 L307.12,69.54 L307.15,69.54 L307.31,69.67 L307.31,69.70 L307.34,69.71 L307.34,69.75 L307.36,69.75 L307.40,69.80 L307.41,69.86 L307.34,69.86 L307.34,69.89 L307.29,69.95 L307.25,69.95 L307.21,69.90 L307.17,69.89 L307.14,69.93 L307.17,69.97 L307.16,70.08 L307.20,70.12 L307.17,70.18 L307.17,70.22 L307.21,70.30 L307.20,70.32 L307.26,70.37 L307.28,70.36 L307.28,70.46 L307.25,70.56 L307.28,70.58 L307.28,70.63 L307.32,70.65 L307.34,70.69 L307.37,70.65 L307.37,70.57 L307.39,70.58 L307.41,70.66 L307.44,70.69 L307.49,70.62 L307.53,70.61 L307.60,70.65 L307.59,70.78 L307.64,70.87 L307.62,70.96 L307.54,70.93 L307.54,70.99 L307.49,71.01 L307.47,70.99 L307.46,71.00 L307.43,70.93 L307.40,70.96 L307.36,70.90 L307.36,70.81 L307.34,70.78 L307.30,70.81 L307.25,70.81 L307.25,70.83 L307.21,70.83 L307.20,70.85 L307.18,70.83 L307.17,70.85 L307.14,70.85 L307.14,70.87 L307.06,70.84 L307.05,70.76 L307.03,70.77 L306.96,70.74 L306.93,70.77 L306.89,70.77 L306.87,70.88 L306.75,70.94 L306.74,70.97 L306.66,70.96 L306.67,70.93 L306.65,70.89 L306.63,70.89 L306.64,70.84 L306.58,70.77 L306.56,70.78 L306.51,70.75 L306.54,70.68 L306.53,70.62 L306.55,70.58 L306.50,70.49 L306.55,70.46 L306.51,70.41 L306.48,70.41 L306.50,70.34 L306.48,70.31 L306.49,70.21 L306.46,70.18 L306.45,70.11 L306.45,70.09 L306.48,70.08 L306.46,70.05 L306.47,70.01 L306.44,69.99 L306.45,70.02 L306.43,70.09 L306.37,70.05 L306.36,69.99 L306.34,69.99 L306.36,70.05 L306.29,70.11 L306.28,70.09 L306.30,70.04 L306.26,69.94 L306.27,69.90 L306.23,69.95 L306.21,69.95 L306.20,69.98 L306.17,69.97 L306.13,69.99 L306.13,69.96 L306.15,69.96 L306.17,69.91 L306.21,69.93 L306.22,69.91 L306.20,69.90 L306.19,69.86 L306.15,69.87 L306.14,69.91 L306.12,69.90 L306.14,69.88 L306.10,69.83 L306.13,69.83 L306.14,69.81 L306.16,69.75 L306.15,69.73 L306.17,69.72 L306.18,69.74 L306.20,69.72 L306.19,69.69 L306.21,69.64 L306.25,69.63 L306.22,69.67 L306.24,69.70 L306.27,69.67 L306.30,69.60 L306.29,69.55 L306.31,69.54 L306.32,69.56 L306.30,69.61 L306.32,69.66 L306.30,69.73 L306.32,69.74 L306.28,69.77 L306.34,69.77 L306.32,69.74 L306.33,69.71 L306.37,69.72 L306.37,69.68 L306.41,69.63 L306.38,69.58 L306.34,69.56 L306.33,69.51 L306.38,69.48 L306.43,69.48 L306.48,69.54 L306.49,69.52 L306.46,69.46 L306.50,69.40 L306.64,69.50 L306.71,69.50 L306.78,69.53 L306.83,69.70 L306.88,69.66 L306.91,69.66 L306.91,69.64Z",306.87,70.21,306.1,69.4,307.64,71.01],["kr/jeonbuk","M306.31,71.53 L306.31,71.57 L306.26,71.61 L306.25,71.58 L306.29,71.56 L306.31,71.53ZM307.64,70.87 L307.66,70.92 L307.69,70.88 L307.71,70.92 L307.79,70.95 L307.80,70.93 L307.86,70.92 L307.88,70.94 L307.91,71.06 L307.88,71.08 L307.89,71.10 L307.84,71.17 L307.75,71.21 L307.72,71.27 L307.66,71.33 L307.66,71.40 L307.62,71.50 L307.63,71.54 L307.61,71.55 L307.59,71.62 L307.63,71.66 L307.65,71.73 L307.64,71.77 L307.67,71.79 L307.61,71.91 L307.62,71.96 L307.58,71.99 L307.47,71.91 L307.43,71.92 L307.39,72.00 L307.36,71.98 L307.31,72.00 L307.26,71.99 L307.22,71.95 L307.22,71.98 L307.17,71.96 L307.12,72.01 L307.05,71.98 L307.07,71.91 L307.06,71.88 L307.05,71.89 L307.03,71.87 L307.05,71.81 L307.04,71.76 L306.97,71.82 L306.97,71.87 L306.93,71.87 L306.90,71.81 L306.91,71.80 L306.83,71.73 L306.82,71.76 L306.77,71.76 L306.72,71.91 L306.67,71.93 L306.65,71.98 L306.61,71.95 L306.58,71.97 L306.59,72.00 L306.53,72.00 L306.52,71.93 L306.48,71.88 L306.48,71.82 L306.43,71.80 L306.49,71.68 L306.52,71.66 L306.54,71.67 L306.56,71.65 L306.61,71.65 L306.62,71.61 L306.67,71.63 L306.67,71.59 L306.64,71.57 L306.62,71.59 L306.49,71.59 L306.47,71.56 L306.47,71.51 L306.63,71.35 L306.62,71.29 L306.65,71.27 L306.70,71.27 L306.77,71.30 L306.78,71.27 L306.69,71.19 L306.80,71.16 L306.79,71.12 L306.77,71.14 L306.62,71.14 L306.62,71.06 L306.53,71.06 L306.52,71.02 L306.67,71.00 L306.68,70.97 L306.73,70.98 L306.75,70.94 L306.87,70.88 L306.89,70.77 L306.93,70.77 L306.96,70.74 L307.03,70.77 L307.05,70.76 L307.06,70.84 L307.14,70.87 L307.14,70.85 L307.17,70.85 L307.18,70.83 L307.20,70.85 L307.21,70.83 L307.25,70.83 L307.25,70.81 L307.30,70.81 L307.34,70.78 L307.36,70.81 L307.36,70.90 L307.40,70.96 L307.43,70.93 L307.46,71.00 L307.47,70.99 L307.49,71.01 L307.54,70.99 L307.54,70.93 L307.62,70.96 L307.63,70.88 L307.64,70.87Z",307.08,71.38,306.25,70.74,307.91,72.01],["kr/jeonnam","M305.10,73.78 L305.15,73.85 L305.12,73.85 L305.10,73.82 L305.10,73.78ZM306.55,73.66 L306.59,73.67 L306.58,73.71 L306.53,73.75 L306.51,73.72 L306.54,73.66 L306.55,73.66ZM306.66,73.64 L306.68,73.65 L306.68,73.72 L306.67,73.76 L306.64,73.74 L306.63,73.71 L306.65,73.68 L306.65,73.63 L306.66,73.64ZM306.89,73.61 L306.93,73.67 L306.92,73.70 L306.85,73.67 L306.87,73.62 L306.89,73.61ZM306.57,73.58 L306.63,73.63 L306.61,73.64 L306.62,73.66 L306.56,73.66 L306.57,73.60 L306.57,73.58ZM307.26,73.56 L307.26,73.62 L307.23,73.61 L307.24,73.58 L307.26,73.56ZM306.62,73.56 L306.63,73.57 L306.60,73.58 L306.61,73.56 L306.62,73.56ZM306.04,73.46 L306.06,73.48 L306.08,73.47 L306.10,73.52 L306.03,73.51 L306.02,73.48 L306.04,73.46ZM306.99,73.42 L307.02,73.44 L307.01,73.46 L306.97,73.48 L306.96,73.44 L306.99,73.42ZM306.84,73.40 L306.90,73.44 L306.89,73.47 L306.87,73.46 L306.85,73.49 L306.83,73.45 L306.81,73.44 L306.80,73.46 L306.78,73.44 L306.79,73.41 L306.80,73.43 L306.82,73.41 L306.84,73.40ZM307.04,73.37 L307.09,73.40 L307.10,73.43 L307.05,73.44 L307.01,73.40 L307.01,73.37 L307.04,73.37ZM306.69,73.33 L306.73,73.37 L306.75,73.45 L306.77,73.46 L306.76,73.49 L306.70,73.49 L306.65,73.43 L306.65,73.35 L306.69,73.33ZM306.95,73.32 L306.92,73.40 L306.87,73.38 L306.87,73.34 L306.91,73.33 L306.93,73.35 L306.95,73.32ZM307.25,73.32 L307.27,73.36 L307.25,73.36 L307.26,73.33 L307.25,73.32ZM306.84,73.27 L306.87,73.35 L306.79,73.36 L306.78,73.40 L306.78,73.36 L306.76,73.36 L306.80,73.29 L306.84,73.27ZM307.05,73.25 L307.08,73.29 L307.07,73.33 L307.03,73.26 L307.05,73.25ZM307.81,73.25 L307.81,73.31 L307.79,73.31 L307.80,73.26 L307.81,73.25ZM307.47,73.23 L307.51,73.23 L307.54,73.26 L307.54,73.29 L307.49,73.32 L307.46,73.25 L307.47,73.23ZM307.23,73.20 L307.24,73.23 L307.22,73.29 L307.13,73.29 L307.10,73.24 L307.13,73.20 L307.14,73.23 L307.19,73.20 L307.20,73.21 L307.23,73.20ZM306.06,73.19 L306.07,73.22 L306.04,73.25 L306.04,73.22 L306.06,73.19ZM307.14,73.16 L307.13,73.18 L307.10,73.17 L307.12,73.16 L307.14,73.16ZM307.46,73.12 L307.48,73.13 L307.46,73.17 L307.50,73.20 L307.45,73.22 L307.46,73.18 L307.44,73.16 L307.46,73.12ZM307.74,73.11 L307.76,73.11 L307.76,73.14 L307.80,73.20 L307.77,73.21 L307.72,73.13 L307.74,73.11ZM307.66,73.06 L307.68,73.09 L307.66,73.11 L307.64,73.08 L307.66,73.06ZM306.25,73.06 L306.31,73.08 L306.31,73.11 L306.34,73.12 L306.38,73.18 L306.36,73.25 L306.37,73.27 L306.32,73.33 L306.29,73.32 L306.26,73.37 L306.18,73.41 L306.14,73.40 L306.14,73.37 L306.09,73.31 L306.10,73.27 L306.23,73.14 L306.26,73.13 L306.24,73.09 L306.25,73.06ZM307.55,73.01 L307.57,73.02 L307.55,73.05 L307.53,73.04 L307.55,73.01ZM306.07,72.99 L306.11,73.03 L306.11,73.06 L306.10,73.11 L306.05,73.15 L306.05,73.09 L306.07,73.10 L306.08,73.07 L306.05,73.00 L306.07,72.99ZM306.05,72.95 L306.04,73.02 L306.07,73.06 L306.06,73.09 L306.02,73.09 L306.01,72.99 L306.03,72.99 L306.03,72.97 L306.05,72.95ZM306.15,72.93 L306.19,72.95 L306.19,72.99 L306.16,73.02 L306.13,73.01 L306.11,72.97 L306.12,72.95 L306.15,72.93ZM306.20,72.88 L306.20,72.92 L306.18,72.93 L306.16,72.90 L306.20,72.88ZM305.44,72.89 L305.47,72.90 L305.45,72.95 L305.43,72.95 L305.42,73.01 L305.39,73.00 L305.41,72.90 L305.44,72.89ZM305.21,72.88 L305.21,72.92 L305.18,72.93 L305.20,72.89 L305.21,72.88ZM307.75,72.84 L307.79,72.87 L307.79,73.02 L307.81,73.06 L307.75,73.05 L307.71,73.01 L307.75,72.94 L307.76,72.87 L307.75,72.84ZM305.97,72.85 L306.02,72.88 L306.01,72.92 L305.97,72.96 L305.92,72.93 L305.92,72.88 L305.96,72.84 L305.97,72.85ZM306.08,72.78 L306.13,72.78 L306.14,72.81 L306.16,72.81 L306.20,72.86 L306.12,72.92 L306.07,72.87 L306.07,72.79 L306.08,72.78ZM306.00,72.74 L306.00,72.80 L305.98,72.82 L305.94,72.82 L305.95,72.84 L305.92,72.87 L305.89,72.80 L305.98,72.74 L306.00,72.74ZM306.33,72.72 L306.34,72.75 L306.32,72.75 L306.32,72.73 L306.33,72.72ZM306.17,72.74 L306.18,72.80 L306.10,72.78 L306.10,72.76 L306.16,72.71 L306.17,72.74ZM307.64,72.67 L307.62,72.66 L307.64,72.64 L307.65,72.66 L307.64,72.67ZM306.12,72.62 L306.14,72.63 L306.15,72.68 L306.10,72.75 L306.06,72.67 L306.10,72.67 L306.12,72.62ZM307.72,72.60 L307.75,72.61 L307.75,72.64 L307.72,72.65 L307.69,72.62 L307.72,72.60ZM306.30,72.57 L306.34,72.58 L306.35,72.61 L306.33,72.61 L306.33,72.65 L306.36,72.65 L306.36,72.72 L306.33,72.72 L306.34,72.67 L306.28,72.66 L306.26,72.69 L306.23,72.67 L306.28,72.65 L306.30,72.61 L306.28,72.58 L306.30,72.57ZM306.23,72.54 L306.26,72.55 L306.24,72.58 L306.22,72.56 L306.23,72.54ZM306.06,72.55 L306.09,72.56 L306.11,72.60 L306.09,72.65 L306.05,72.67 L305.99,72.63 L306.02,72.58 L306.06,72.57 L306.06,72.55ZM307.74,72.53 L307.74,72.55 L307.79,72.57 L307.79,72.62 L307.76,72.61 L307.76,72.59 L307.71,72.58 L307.73,72.53 L307.74,72.53ZM307.76,72.51 L307.77,72.55 L307.75,72.55 L307.74,72.52 L307.76,72.51ZM306.14,72.41 L306.16,72.41 L306.19,72.47 L306.18,72.53 L306.16,72.54 L306.13,72.52 L306.14,72.45 L306.10,72.45 L306.12,72.42 L306.14,72.41ZM306.15,72.36 L306.20,72.39 L306.20,72.41 L306.15,72.40 L306.14,72.37 L306.15,72.36ZM306.16,72.24 L306.13,72.28 L306.12,72.36 L306.09,72.37 L306.05,72.36 L306.04,72.32 L306.05,72.30 L306.09,72.29 L306.12,72.24 L306.16,72.24ZM307.58,71.99 L307.62,72.10 L307.62,72.17 L307.70,72.26 L307.70,72.30 L307.74,72.33 L307.74,72.36 L307.79,72.42 L307.76,72.50 L307.64,72.62 L307.62,72.57 L307.59,72.57 L307.62,72.61 L307.59,72.63 L307.65,72.70 L307.70,72.66 L307.78,72.66 L307.75,72.84 L307.71,72.86 L307.66,72.81 L307.63,72.89 L307.64,72.97 L307.62,72.98 L307.59,72.96 L307.57,72.98 L307.55,72.91 L307.59,72.81 L307.56,72.74 L307.53,72.73 L307.54,72.70 L307.52,72.63 L307.50,72.64 L307.47,72.68 L307.40,72.71 L307.42,72.73 L307.38,72.83 L307.39,72.88 L307.45,72.90 L307.45,72.94 L307.48,72.93 L307.51,73.05 L307.49,73.07 L307.46,73.06 L307.45,73.08 L307.40,73.07 L307.41,73.10 L307.44,73.11 L307.40,73.18 L307.38,73.18 L307.38,73.21 L307.33,73.23 L307.34,73.27 L307.32,73.27 L307.27,73.21 L307.29,73.19 L307.26,73.16 L307.21,73.16 L307.20,73.14 L307.17,73.16 L307.12,73.15 L307.11,73.12 L307.17,73.05 L307.17,73.00 L307.20,72.97 L307.21,73.00 L307.23,72.98 L307.25,72.88 L307.28,72.86 L307.28,72.93 L307.32,72.94 L307.34,72.88 L307.33,72.82 L307.29,72.85 L307.27,72.83 L307.26,72.85 L307.24,72.79 L307.18,72.90 L307.13,72.89 L307.11,72.93 L307.00,73.02 L307.01,73.03 L306.98,73.08 L306.99,73.13 L306.97,73.12 L306.96,73.14 L306.98,73.16 L306.96,73.19 L306.98,73.21 L306.94,73.26 L306.88,73.25 L306.89,73.29 L306.79,73.24 L306.79,73.08 L306.77,73.04 L306.76,73.20 L306.74,73.21 L306.75,73.23 L306.73,73.27 L306.62,73.33 L306.61,73.45 L306.56,73.45 L306.55,73.48 L306.52,73.49 L306.52,73.39 L306.48,73.40 L306.48,73.36 L306.50,73.35 L306.49,73.33 L306.52,73.31 L306.49,73.28 L306.48,73.30 L306.46,73.26 L306.46,73.14 L306.43,73.11 L306.40,73.12 L306.34,73.08 L306.32,73.09 L306.31,73.05 L306.28,73.05 L306.29,73.00 L306.27,72.99 L306.26,72.95 L306.26,72.90 L306.30,72.80 L306.34,72.84 L306.34,72.93 L306.38,73.01 L306.44,73.05 L306.38,72.98 L306.35,72.91 L306.39,72.85 L306.37,72.84 L306.38,72.79 L306.45,72.77 L306.44,72.75 L306.40,72.77 L306.36,72.76 L306.41,72.67 L306.39,72.61 L306.41,72.58 L306.39,72.57 L306.40,72.51 L306.38,72.49 L306.37,72.56 L306.35,72.58 L306.30,72.50 L306.31,72.47 L306.34,72.49 L306.36,72.47 L306.35,72.45 L306.39,72.41 L306.38,72.38 L306.35,72.39 L306.33,72.32 L306.30,72.38 L306.29,72.36 L306.26,72.37 L306.28,72.39 L306.26,72.43 L306.23,72.42 L306.24,72.38 L306.22,72.36 L306.16,72.35 L306.19,72.28 L306.23,72.30 L306.25,72.29 L306.27,72.23 L306.33,72.25 L306.35,72.23 L306.34,72.31 L306.37,72.34 L306.40,72.34 L306.40,72.40 L306.44,72.37 L306.44,72.33 L306.46,72.31 L306.45,72.29 L306.42,72.29 L306.41,72.25 L306.34,72.17 L306.31,72.19 L306.30,72.11 L306.31,72.07 L306.33,72.08 L306.33,72.02 L306.38,72.00 L306.42,71.82 L306.48,71.82 L306.48,71.88 L306.52,71.93 L306.53,72.00 L306.59,72.00 L306.58,71.97 L306.61,71.95 L306.65,71.98 L306.67,71.93 L306.72,71.91 L306.77,71.76 L306.82,71.76 L306.83,71.73 L306.91,71.80 L306.90,71.81 L306.93,71.87 L306.97,71.87 L306.97,71.82 L307.04,71.76 L307.05,71.81 L307.03,71.87 L307.05,71.89 L307.06,71.88 L307.07,71.91 L307.05,71.98 L307.12,72.01 L307.17,71.96 L307.22,71.98 L307.22,71.95 L307.26,71.99 L307.31,72.00 L307.36,71.98 L307.39,72.00 L307.43,71.92 L307.47,71.91 L307.53,71.95 L307.58,71.99Z",306.46,72.79,305.1,71.73,307.81,73.85],["kr/gyeongbuk","M309.45,71.49 L309.36,71.45 L309.31,71.49 L309.26,71.48 L309.26,71.41 L309.21,71.38 L309.15,71.38 L309.14,71.40 L309.09,71.41 L309.07,71.45 L309.08,71.51 L309.05,71.49 L308.98,71.55 L308.94,71.51 L308.91,71.51 L308.87,71.53 L308.86,71.57 L308.80,71.58 L308.79,71.61 L308.73,71.59 L308.71,71.60 L308.69,71.57 L308.59,71.58 L308.54,71.53 L308.53,71.44 L308.55,71.39 L308.58,71.36 L308.62,71.36 L308.61,71.38 L308.63,71.41 L308.69,71.38 L308.70,71.33 L308.68,71.28 L308.72,71.26 L308.71,71.23 L308.77,71.15 L308.74,71.08 L308.75,71.02 L308.73,70.97 L308.69,70.95 L308.62,70.96 L308.59,71.01 L308.53,71.01 L308.53,71.10 L308.49,71.13 L308.47,71.11 L308.48,71.07 L308.44,71.07 L308.42,71.09 L308.39,71.19 L308.43,71.19 L308.48,71.23 L308.47,71.26 L308.42,71.26 L308.39,71.32 L308.39,71.35 L308.44,71.41 L308.42,71.43 L308.35,71.41 L308.38,71.48 L308.41,71.50 L308.39,71.55 L308.37,71.55 L308.36,71.50 L308.31,71.48 L308.26,71.50 L308.25,71.48 L308.24,71.50 L308.20,71.50 L308.19,71.48 L308.17,71.49 L308.17,71.46 L308.20,71.44 L308.20,71.38 L308.19,71.34 L308.13,71.28 L308.13,71.24 L308.07,71.21 L308.05,71.23 L308.01,71.23 L307.99,71.18 L307.93,71.19 L307.93,71.15 L307.92,71.13 L307.89,71.13 L307.88,71.08 L307.91,71.06 L307.88,70.94 L307.96,70.87 L307.96,70.83 L308.00,70.75 L307.98,70.70 L308.02,70.67 L308.04,70.69 L308.05,70.68 L308.03,70.62 L308.05,70.59 L308.01,70.57 L307.97,70.60 L307.89,70.54 L307.88,70.57 L307.85,70.57 L307.84,70.52 L307.89,70.45 L307.88,70.26 L307.91,70.22 L307.88,70.15 L307.80,70.10 L307.85,70.07 L307.85,70.04 L307.88,70.01 L307.89,70.04 L307.93,70.06 L307.94,70.01 L307.89,69.95 L307.93,69.95 L307.96,69.89 L308.00,69.92 L308.02,69.90 L308.07,69.93 L308.03,69.87 L308.06,69.77 L308.09,69.79 L308.14,69.74 L308.22,69.77 L308.22,69.72 L308.24,69.72 L308.24,69.69 L308.28,69.71 L308.32,69.77 L308.37,69.79 L308.38,69.77 L308.42,69.78 L308.45,69.72 L308.43,69.68 L308.44,69.60 L308.55,69.51 L308.59,69.43 L308.63,69.44 L308.65,69.40 L308.70,69.44 L308.74,69.44 L308.75,69.46 L308.75,69.41 L308.79,69.37 L308.83,69.38 L308.85,69.42 L308.90,69.43 L308.92,69.36 L309.07,69.40 L309.08,69.36 L309.10,69.35 L309.20,69.44 L309.23,69.43 L309.23,69.39 L309.27,69.35 L309.27,69.32 L309.30,69.33 L309.34,69.28 L309.37,69.28 L309.38,69.35 L309.43,69.40 L309.41,69.46 L309.42,69.66 L309.48,69.84 L309.48,69.94 L309.41,70.05 L309.45,70.23 L309.44,70.34 L309.38,70.48 L309.39,70.66 L309.37,70.67 L309.40,70.71 L309.40,70.77 L309.44,70.83 L309.38,70.88 L309.38,70.90 L309.45,70.99 L309.51,70.94 L309.55,70.85 L309.57,70.86 L309.59,70.94 L309.54,71.07 L309.52,71.08 L309.53,71.18 L309.51,71.23 L309.52,71.25 L309.49,71.29 L309.48,71.44 L309.45,71.49ZM310.91,68.69 L310.92,68.79 L310.87,68.82 L310.83,68.81 L310.80,68.78 L310.81,68.75 L310.79,68.74 L310.89,68.70 L310.91,68.69Z",309.36,70.15,307.8,68.69,310.92,71.61],["kr/gyeongnam","M308.24,72.97 L308.27,72.97 L308.28,73.01 L308.24,73.01 L308.23,72.99 L308.24,72.97ZM308.49,72.72 L308.51,72.79 L308.49,72.81 L308.47,72.80 L308.48,72.78 L308.46,72.76 L308.49,72.72ZM308.24,72.69 L308.27,72.72 L308.25,72.75 L308.20,72.71 L308.22,72.69 L308.24,72.69ZM308.20,72.66 L308.20,72.70 L308.18,72.71 L308.17,72.67 L308.20,72.66ZM308.04,72.57 L308.07,72.64 L308.07,72.70 L307.97,72.68 L307.96,72.64 L308.01,72.57 L308.04,72.57ZM307.90,72.53 L307.92,72.54 L307.93,72.58 L307.90,72.64 L307.96,72.74 L307.99,72.70 L308.06,72.71 L308.06,72.83 L307.99,72.88 L307.96,72.88 L307.95,72.78 L307.91,72.80 L307.91,72.84 L307.89,72.86 L307.84,72.82 L307.85,72.79 L307.81,72.66 L307.87,72.54 L307.90,72.53ZM308.68,72.39 L308.72,72.42 L308.70,72.44 L308.70,72.48 L308.73,72.53 L308.73,72.58 L308.70,72.61 L308.72,72.63 L308.74,72.61 L308.75,72.65 L308.70,72.69 L308.74,72.76 L308.71,72.75 L308.71,72.73 L308.68,72.73 L308.68,72.77 L308.64,72.80 L308.69,72.84 L308.63,72.85 L308.64,72.87 L308.61,72.89 L308.58,72.87 L308.61,72.84 L308.58,72.83 L308.54,72.76 L308.59,72.74 L308.58,72.67 L308.52,72.73 L308.48,72.69 L308.47,72.63 L308.53,72.56 L308.55,72.59 L308.59,72.58 L308.61,72.60 L308.59,72.53 L308.65,72.51 L308.65,72.48 L308.62,72.47 L308.65,72.42 L308.66,72.47 L308.67,72.44 L308.68,72.39ZM308.37,71.55 L308.45,71.51 L308.51,71.51 L308.51,71.45 L308.53,71.44 L308.54,71.53 L308.61,71.59 L308.69,71.57 L308.71,71.60 L308.73,71.59 L308.79,71.61 L308.80,71.58 L308.86,71.57 L308.87,71.53 L308.91,71.51 L308.94,71.51 L308.98,71.55 L309.01,71.53 L309.03,71.56 L309.02,71.59 L308.97,71.62 L309.00,71.67 L309.11,71.72 L309.14,71.79 L309.16,71.81 L309.20,71.80 L309.22,71.85 L309.20,71.92 L309.18,71.93 L309.15,71.91 L309.11,71.99 L309.08,72.02 L309.06,72.01 L309.05,72.04 L309.01,72.05 L309.00,72.10 L308.89,72.13 L308.85,72.22 L308.80,72.22 L308.84,72.29 L308.80,72.32 L308.78,72.30 L308.71,72.30 L308.69,72.23 L308.67,72.26 L308.64,72.23 L308.62,72.24 L308.59,72.14 L308.57,72.18 L308.64,72.35 L308.58,72.37 L308.54,72.28 L308.52,72.31 L308.49,72.29 L308.43,72.37 L308.41,72.36 L308.38,72.38 L308.39,72.40 L308.45,72.37 L308.45,72.35 L308.49,72.36 L308.47,72.39 L308.51,72.43 L308.47,72.47 L308.44,72.46 L308.42,72.61 L308.43,72.63 L308.45,72.57 L308.47,72.62 L308.43,72.70 L308.43,72.80 L308.41,72.80 L308.38,72.72 L308.34,72.70 L308.36,72.69 L308.38,72.71 L308.38,72.67 L308.40,72.65 L308.32,72.62 L308.30,72.59 L308.36,72.58 L308.34,72.53 L308.30,72.54 L308.29,72.59 L308.24,72.53 L308.20,72.54 L308.20,72.61 L308.12,72.59 L308.06,72.56 L308.03,72.51 L308.05,72.48 L308.05,72.43 L308.03,72.40 L308.01,72.41 L308.02,72.46 L307.95,72.48 L307.93,72.43 L307.91,72.51 L307.88,72.53 L307.84,72.52 L307.79,72.54 L307.77,72.49 L307.79,72.42 L307.74,72.36 L307.74,72.33 L307.70,72.30 L307.70,72.26 L307.62,72.17 L307.62,72.10 L307.58,71.99 L307.62,71.96 L307.61,71.91 L307.67,71.79 L307.64,71.77 L307.65,71.73 L307.63,71.66 L307.59,71.63 L307.61,71.55 L307.63,71.54 L307.62,71.50 L307.66,71.40 L307.66,71.33 L307.72,71.27 L307.75,71.21 L307.84,71.17 L307.89,71.10 L307.89,71.13 L307.92,71.13 L307.93,71.15 L307.93,71.19 L307.99,71.18 L308.01,71.23 L308.05,71.23 L308.07,71.21 L308.13,71.24 L308.13,71.28 L308.19,71.34 L308.20,71.38 L308.20,71.44 L308.17,71.46 L308.17,71.49 L308.19,71.48 L308.20,71.50 L308.24,71.50 L308.25,71.48 L308.26,71.50 L308.31,71.48 L308.36,71.50 L308.37,71.55Z",308.4,72.06,307.58,71.1,309.22,73.01],["kr/jeju","M306.78,74.57 L306.83,74.58 L306.83,74.60 L306.90,74.63 L306.92,74.66 L306.91,74.70 L306.94,74.70 L306.91,74.83 L306.89,74.83 L306.84,74.95 L306.78,74.95 L306.75,74.99 L306.69,75.01 L306.66,75.00 L306.62,75.05 L306.59,75.04 L306.47,75.07 L306.41,75.04 L306.39,75.06 L306.32,75.05 L306.27,75.12 L306.18,75.02 L306.16,74.97 L306.17,74.89 L306.22,74.82 L306.24,74.82 L306.26,74.76 L306.31,74.74 L306.31,74.71 L306.40,74.69 L306.50,74.63 L306.52,74.64 L306.54,74.62 L306.63,74.61 L306.65,74.58 L306.76,74.58 L306.78,74.57Z",306.55,74.84,306.16,74.57,306.94,75.12]]},"kr/seoul":{"vb":[306.62,68.31,0.71,0.7],"polys":[["kr/seoul/seoul-jongno","M306.97,68.56 L306.99,68.59 L306.99,68.62 L307.03,68.64 L307.03,68.65 L306.97,68.66 L306.95,68.58 L306.97,68.56Z",306.99,68.61,306.95,68.56,307.03,68.66],["kr/seoul/seoul-yongsan","M307.01,68.69 L307.02,68.71 L306.98,68.74 L306.95,68.73 L306.96,68.68 L306.99,68.68 L307.01,68.69Z",306.99,68.71,306.95,68.68,307.02,68.74],["kr/seoul/seoul-junggu","M307.03,68.65 L307.01,68.69 L306.96,68.68 L306.97,68.66 L307.03,68.65Z",307.0,68.67,306.96,68.65,307.03,68.69],["kr/seoul/seoul-gangnam","M307.06,68.72 L307.07,68.72 L307.07,68.75 L307.11,68.78 L307.12,68.81 L307.10,68.82 L307.09,68.80 L307.06,68.81 L307.01,68.72 L307.02,68.71 L307.06,68.72Z",307.06,68.76,307.01,68.71,307.12,68.82],["kr/seoul/seoul-songpa","M307.07,68.72 L307.10,68.72 L307.11,68.70 L307.12,68.72 L307.15,68.73 L307.16,68.76 L307.14,68.80 L307.12,68.81 L307.11,68.78 L307.07,68.75 L307.07,68.72Z",307.12,68.75,307.07,68.7,307.16,68.81],["kr/seoul/seoul-gwangjin","M307.08,68.65 L307.10,68.65 L307.12,68.67 L307.11,68.70 L307.10,68.72 L307.06,68.72 L307.07,68.67 L307.08,68.65Z",307.09,68.69,307.06,68.65,307.12,68.72],["kr/seoul/seoul-gangseo","M306.80,68.64 L306.81,68.61 L306.82,68.63 L306.86,68.65 L306.89,68.70 L306.87,68.68 L306.87,68.72 L306.84,68.72 L306.82,68.70 L306.77,68.69 L306.77,68.68 L306.80,68.64Z",306.83,68.66,306.77,68.61,306.89,68.72],["kr/seoul/seoul-mapo","M306.91,68.65 L306.94,68.68 L306.96,68.67 L306.95,68.72 L306.89,68.69 L306.86,68.65 L306.88,68.63 L306.91,68.65Z",306.91,68.67,306.86,68.63,306.96,68.72],["kr/seoul/seoul-seongdong","M307.03,68.65 L307.07,68.67 L307.06,68.72 L307.02,68.71 L307.01,68.69 L307.03,68.65Z",307.04,68.69,307.01,68.65,307.07,68.72],["kr/seoul/seoul-dongdaemun-gu","M307.03,68.64 L307.07,68.60 L307.08,68.65 L307.07,68.67 L307.03,68.65 L307.03,68.64Z",307.05,68.63,307.03,68.6,307.08,68.67],["kr/seoul/seoul-jungnang","M307.07,68.59 L307.11,68.58 L307.12,68.61 L307.10,68.65 L307.08,68.65 L307.07,68.60 L307.07,68.59Z",307.1,68.62,307.07,68.58,307.12,68.65],["kr/seoul/seoul-seongbuk","M306.98,68.57 L306.99,68.56 L307.01,68.59 L307.05,68.58 L307.07,68.59 L307.03,68.64 L306.99,68.62 L306.99,68.59 L306.98,68.57Z",307.02,68.6,306.98,68.56,307.07,68.64],["kr/seoul/seoul-gangbuk","M306.99,68.49 L307.01,68.49 L307.02,68.51 L307.01,68.53 L307.05,68.58 L307.01,68.59 L306.98,68.53 L306.99,68.49Z",307.01,68.54,306.98,68.49,307.05,68.59],["kr/seoul/seoul-dobong","M307.05,68.48 L307.06,68.54 L307.04,68.57 L307.01,68.53 L307.02,68.46 L307.05,68.48Z",307.03,68.51,307.01,68.46,307.06,68.57],["kr/seoul/seoul-nowon","M307.08,68.47 L307.10,68.48 L307.09,68.54 L307.11,68.55 L307.11,68.58 L307.07,68.59 L307.04,68.57 L307.06,68.54 L307.05,68.48 L307.08,68.47Z",307.08,68.53,307.04,68.47,307.11,68.59],["kr/seoul/seoul-eunpyeong","M306.97,68.56 L306.91,68.65 L306.88,68.63 L306.90,68.62 L306.91,68.55 L306.96,68.53 L306.97,68.56Z",306.93,68.59,306.88,68.53,306.97,68.65],["kr/seoul/seoul-seodaemun","M306.95,68.60 L306.97,68.66 L306.94,68.68 L306.91,68.65 L306.95,68.60Z",306.94,68.64,306.91,68.6,306.97,68.68],["kr/seoul/seoul-yangcheon","M306.82,68.70 L306.84,68.72 L306.87,68.72 L306.87,68.68 L306.89,68.70 L306.88,68.73 L306.83,68.75 L306.82,68.70Z",306.86,68.72,306.82,68.68,306.89,68.75],["kr/seoul/seoul-geumcheon","M306.90,68.79 L306.93,68.83 L306.90,68.85 L306.88,68.78 L306.90,68.79Z",306.9,68.81,306.88,68.78,306.93,68.85],["kr/seoul/seoul-yeongdeungpo","M306.89,68.69 L306.95,68.72 L306.91,68.78 L306.88,68.73 L306.89,68.70 L306.89,68.69Z",306.91,68.73,306.88,68.69,306.95,68.78],["kr/seoul/seoul-dongjak","M306.98,68.74 L306.98,68.79 L306.97,68.80 L306.95,68.77 L306.91,68.78 L306.93,68.74 L306.95,68.73 L306.98,68.74Z",306.95,68.77,306.91,68.73,306.98,68.8],["kr/seoul/seoul-gwanak","M306.98,68.79 L306.99,68.82 L306.97,68.85 L306.95,68.85 L306.90,68.79 L306.95,68.77 L306.97,68.80 L306.98,68.79Z",306.94,68.81,306.9,68.77,306.99,68.85],["kr/seoul/seoul-seocho","M307.01,68.72 L307.06,68.81 L307.09,68.80 L307.10,68.82 L307.07,68.86 L307.05,68.86 L307.04,68.82 L306.99,68.82 L306.98,68.74 L307.01,68.72Z",307.04,68.79,306.98,68.72,307.1,68.86],["kr/seoul/seoul-gangdong","M307.12,68.67 L307.17,68.64 L307.18,68.67 L307.15,68.73 L307.12,68.72 L307.11,68.70 L307.12,68.67Z",307.14,68.69,307.11,68.64,307.18,68.73]],"marks":[["kr/seoul/seoul-guro",306.88,68.77]]},"kr/busan":{"vb":[308.65,71.73,0.81,0.85],"polys":[["kr/busan/busan-haeundae","M309.11,72.14 L309.15,72.08 L309.17,72.12 L309.16,72.14 L309.21,72.16 L309.20,72.21 L309.13,72.23 L309.12,72.17 L309.11,72.14Z",309.16,72.16,309.11,72.08,309.21,72.23],["kr/busan/busan-saha","M309.00,72.27 L309.02,72.31 L309.00,72.38 L308.98,72.38 L308.97,72.40 L308.95,72.33 L308.92,72.32 L308.96,72.26 L308.98,72.28 L309.00,72.27Z",308.97,72.33,308.92,72.26,309.02,72.4],["kr/busan/busan-seogu","M309.01,72.25 L309.03,72.25 L309.02,72.36 L309.01,72.33 L309.02,72.31 L309.00,72.27 L309.01,72.25Z",309.01,72.31,309.0,72.25,309.03,72.36],["kr/busan/busan-busanjin","M309.05,72.16 L309.09,72.22 L309.07,72.24 L309.04,72.23 L309.03,72.25 L309.01,72.25 L309.02,72.17 L309.05,72.16Z",309.05,72.2,309.01,72.16,309.09,72.25],["kr/busan/busan-donggu","M309.03,72.25 L309.04,72.23 L309.07,72.24 L309.07,72.26 L309.04,72.29 L309.03,72.28 L309.03,72.25Z",309.05,72.26,309.03,72.23,309.07,72.29],["kr/busan/busan-gijang","M309.21,71.88 L309.22,71.89 L309.27,71.88 L309.29,71.91 L309.28,71.95 L309.31,71.96 L309.27,71.98 L309.25,72.06 L309.26,72.09 L309.23,72.18 L309.21,72.18 L309.21,72.16 L309.16,72.14 L309.17,72.12 L309.15,72.08 L309.12,72.06 L309.13,72.02 L309.11,72.00 L309.15,71.91 L309.18,71.93 L309.20,71.92 L309.21,71.88Z",309.21,72.03,309.11,71.88,309.31,72.18]],"marks":[["kr/busan/busan-yeongdo",309.04,72.31]]},"kr/daegu":{"vb":[308.2,70.8,0.72,0.9],"polys":[["kr/daegu/daegu-junggu","M308.58,71.15 L308.62,71.17 L308.61,71.19 L308.58,71.18 L308.58,71.15Z",308.6,71.17,308.58,71.15,308.62,71.19],["kr/daegu/daegu-donggu","M308.64,70.96 L308.70,70.95 L308.74,70.98 L308.75,71.02 L308.74,71.08 L308.76,71.10 L308.77,71.15 L308.75,71.18 L308.69,71.18 L308.68,71.16 L308.65,71.15 L308.63,71.17 L308.61,71.16 L308.64,71.10 L308.61,70.99 L308.62,70.96 L308.64,70.96Z",308.69,71.06,308.61,70.95,308.77,71.18],["kr/daegu/daegu-suseong","M308.73,71.18 L308.73,71.21 L308.71,71.23 L308.72,71.26 L308.68,71.28 L308.59,71.25 L308.61,71.23 L308.62,71.17 L308.65,71.15 L308.68,71.16 L308.69,71.18 L308.73,71.18Z",308.66,71.22,308.59,71.15,308.73,71.28],["kr/daegu/daegu-bukgu","M308.61,70.99 L308.64,71.10 L308.61,71.16 L308.58,71.15 L308.58,71.14 L308.51,71.14 L308.54,71.06 L308.53,71.01 L308.56,71.02 L308.59,71.01 L308.61,70.99Z",308.57,71.07,308.51,70.99,308.64,71.16]]},"kr/incheon":{"vb":[304.46,67.9,2.49,1.44],"polys":[["kr/incheon/incheon-junggu","M306.41,68.89 L306.44,68.93 L306.44,68.95 L306.42,68.96 L306.40,68.91 L306.41,68.89ZM306.62,68.78 L306.64,68.81 L306.63,68.83 L306.64,68.86 L306.59,68.85 L306.60,68.79 L306.62,68.78ZM306.58,68.76 L306.57,68.79 L306.54,68.79 L306.51,68.81 L306.50,68.84 L306.44,68.88 L306.42,68.88 L306.40,68.84 L306.37,68.84 L306.36,68.81 L306.43,68.75 L306.47,68.76 L306.49,68.75 L306.50,68.71 L306.57,68.74 L306.58,68.76Z",306.5,68.83,306.36,68.71,306.64,68.96],["kr/incheon/incheon-yeonsu","M306.70,68.85 L306.71,68.87 L306.68,68.92 L306.72,68.93 L306.66,68.99 L306.62,68.99 L306.60,68.93 L306.60,68.87 L306.66,68.85 L306.68,68.86 L306.70,68.85Z",306.66,68.92,306.6,68.85,306.72,68.99],["kr/incheon/incheon-donggu","M306.67,68.79 L306.66,68.78 L306.64,68.81 L306.62,68.78 L306.64,68.77 L306.67,68.79Z",306.64,68.79,306.62,68.77,306.67,68.81]]},"kr/gwangju":{"vb":[306.5,71.92,0.67,0.6],"polys":[["kr/gwangju/gwangju-donggu","M306.91,72.23 L306.92,72.21 L306.96,72.23 L306.97,72.25 L306.99,72.25 L307.00,72.28 L306.99,72.31 L306.95,72.34 L306.93,72.34 L306.92,72.31 L306.93,72.26 L306.91,72.23Z",306.96,72.28,306.91,72.21,307.0,72.34],["kr/gwangju/gwangju-gwangsan","M306.84,72.11 L306.86,72.18 L306.83,72.21 L306.81,72.31 L306.77,72.35 L306.74,72.29 L306.66,72.28 L306.66,72.21 L306.67,72.20 L306.66,72.17 L306.68,72.16 L306.69,72.13 L306.72,72.14 L306.74,72.08 L306.77,72.07 L306.76,72.10 L306.81,72.13 L306.84,72.11Z",306.76,72.21,306.66,72.07,306.86,72.35],["kr/gwangju/gwangju-seogu","M306.84,72.19 L306.89,72.20 L306.91,72.23 L306.89,72.23 L306.89,72.28 L306.82,72.32 L306.81,72.31 L306.83,72.21 L306.84,72.19Z",306.86,72.25,306.81,72.19,306.91,72.32]]},"kr/daejeon":{"vb":[307.1,70.09,0.61,0.76],"polys":[["kr/daejeon/daejeon-seogu","M307.40,70.42 L307.41,70.46 L307.36,70.58 L307.37,70.65 L307.33,70.70 L307.32,70.65 L307.28,70.61 L307.38,70.42 L307.40,70.42Z",307.35,70.56,307.28,70.42,307.41,70.7],["kr/daejeon/daejeon-junggu","M307.41,70.46 L307.46,70.53 L307.43,70.55 L307.44,70.62 L307.42,70.67 L307.39,70.58 L307.37,70.57 L307.39,70.50 L307.41,70.46Z",307.41,70.56,307.37,70.46,307.46,70.67],["kr/daejeon/daejeon-yuseong","M307.40,70.30 L307.39,70.32 L307.42,70.36 L307.41,70.41 L307.38,70.42 L307.35,70.46 L307.31,70.57 L307.29,70.58 L307.25,70.56 L307.26,70.49 L307.28,70.46 L307.28,70.36 L307.33,70.35 L307.36,70.31 L307.36,70.26 L307.38,70.24 L307.41,70.26 L307.40,70.30Z",307.34,70.41,307.25,70.24,307.42,70.58]]},"kr/ulsan":{"vb":[308.82,71.23,0.8,0.88],"polys":[["kr/ulsan/ulsan-junggu","M309.27,71.63 L309.26,71.60 L309.29,71.57 L309.31,71.58 L309.35,71.57 L309.36,71.64 L309.27,71.63Z",309.31,71.6,309.26,71.57,309.36,71.64],["kr/ulsan/ulsan-ulju","M309.30,71.50 L309.29,71.57 L309.26,71.60 L309.27,71.63 L309.24,71.66 L309.27,71.67 L309.30,71.72 L309.34,71.74 L309.35,71.79 L309.37,71.80 L309.37,71.84 L309.35,71.89 L309.36,71.93 L309.32,71.94 L309.31,71.96 L309.28,71.95 L309.29,71.91 L309.27,71.88 L309.22,71.89 L309.21,71.88 L309.22,71.85 L309.20,71.80 L309.16,71.81 L309.11,71.74 L309.11,71.72 L309.00,71.67 L308.97,71.62 L309.02,71.59 L309.02,71.54 L309.01,71.53 L309.07,71.48 L309.07,71.45 L309.09,71.41 L309.21,71.38 L309.26,71.43 L309.26,71.48 L309.30,71.50Z",309.17,71.67,308.97,71.38,309.37,71.96],["kr/ulsan/ulsan-donggu","M309.39,71.71 L309.39,71.68 L309.42,71.62 L309.46,71.60 L309.44,71.73 L309.41,71.75 L309.41,71.72 L309.39,71.71Z",309.42,71.67,309.39,71.6,309.46,71.75],["kr/ulsan/ulsan-namgu","M309.36,71.64 L309.39,71.68 L309.39,71.75 L309.36,71.77 L309.34,71.74 L309.30,71.72 L309.27,71.67 L309.24,71.66 L309.27,71.63 L309.36,71.64Z",309.31,71.7,309.24,71.63,309.39,71.77],["kr/ulsan/ulsan-bukgu","M309.45,71.49 L309.44,71.52 L309.47,71.56 L309.47,71.59 L309.42,71.62 L309.39,71.68 L309.36,71.64 L309.35,71.57 L309.31,71.58 L309.29,71.57 L309.30,71.50 L309.36,71.45 L309.45,71.49Z",309.38,71.56,309.29,71.45,309.47,71.68]]},"kr/sejong":{"vb":[306.99,69.74,0.57,0.78],"polys":[],"marks":[["kr/sejong/sejong",307.26,70.18]]},"kr/gyeonggi":{"vb":[306.37,67.44,1.63,2.36],"polys":[["kr/gyeonggi/gyeonggi-suwon","M307.04,69.06 L307.05,69.09 L307.04,69.12 L306.98,69.07 L307.01,69.08 L307.04,69.06Z",307.01,69.09,306.98,69.06,307.05,69.12],["kr/gyeonggi/gyeonggi-yongin","M307.09,69.06 L307.10,69.02 L307.14,69.02 L307.18,69.08 L307.18,69.12 L307.15,69.14 L307.15,69.17 L307.09,69.18 L307.07,69.14 L307.09,69.12 L307.07,69.10 L307.09,69.07 L307.09,69.06Z",307.12,69.1,307.07,69.02,307.18,69.18],["kr/gyeonggi/gyeonggi-gapyeong","M307.45,67.95 L307.47,68.01 L307.54,68.02 L307.55,68.07 L307.61,68.09 L307.62,68.11 L307.62,68.16 L307.60,68.21 L307.59,68.20 L307.53,68.25 L307.54,68.30 L307.52,68.33 L307.55,68.38 L307.51,68.42 L307.54,68.44 L307.56,68.42 L307.54,68.55 L307.57,68.59 L307.56,68.63 L307.52,68.63 L307.50,68.65 L307.48,68.65 L307.48,68.60 L307.43,68.51 L307.40,68.54 L307.37,68.54 L307.38,68.50 L307.36,68.46 L307.36,68.43 L307.32,68.36 L307.27,68.35 L307.29,68.21 L307.31,68.22 L307.33,68.21 L307.33,68.14 L307.36,68.14 L307.39,68.10 L307.38,68.08 L307.39,68.05 L307.42,68.02 L307.42,68.00 L307.45,67.95Z",307.44,68.3,307.27,67.95,307.62,68.65],["kr/gyeonggi/gyeonggi-paju","M306.80,68.03 L306.81,68.06 L306.84,68.07 L306.84,68.05 L306.86,68.04 L306.87,68.06 L306.90,68.06 L306.90,68.03 L306.94,68.05 L306.97,68.02 L307.02,68.03 L306.95,68.17 L306.94,68.25 L306.92,68.26 L306.91,68.33 L306.94,68.35 L306.93,68.39 L306.91,68.39 L306.89,68.43 L306.86,68.41 L306.82,68.43 L306.80,68.41 L306.78,68.46 L306.73,68.46 L306.69,68.48 L306.68,68.46 L306.69,68.43 L306.66,68.33 L306.68,68.27 L306.66,68.26 L306.69,68.22 L306.67,68.19 L306.68,68.09 L306.72,68.11 L306.75,68.09 L306.74,68.06 L306.77,68.04 L306.78,68.05 L306.80,68.03Z",306.84,68.25,306.66,68.02,307.02,68.48],["kr/gyeonggi/gyeonggi-goyang","M306.68,68.46 L306.69,68.48 L306.73,68.46 L306.78,68.46 L306.78,68.49 L306.74,68.53 L306.74,68.55 L306.67,68.50 L306.68,68.46Z",306.73,68.5,306.67,68.46,306.78,68.55],["kr/gyeonggi/gyeonggi-hwaseong","M306.93,69.09 L306.93,69.11 L306.95,69.12 L306.97,69.16 L307.02,69.17 L307.04,69.14 L307.07,69.14 L307.09,69.18 L307.15,69.17 L307.16,69.23 L307.13,69.25 L307.11,69.29 L307.10,69.26 L307.08,69.26 L307.07,69.20 L307.03,69.20 L307.00,69.24 L307.03,69.26 L307.04,69.30 L307.01,69.31 L306.99,69.39 L306.94,69.41 L306.90,69.39 L306.84,69.48 L306.80,69.48 L306.79,69.45 L306.75,69.45 L306.77,69.35 L306.76,69.33 L306.77,69.31 L306.80,69.31 L306.81,69.27 L306.79,69.24 L306.75,69.25 L306.73,69.29 L306.69,69.33 L306.68,69.28 L306.66,69.26 L306.68,69.17 L306.67,69.15 L306.69,69.11 L306.74,69.13 L306.76,69.12 L306.79,69.14 L306.79,69.10 L306.81,69.08 L306.85,69.10 L306.92,69.07 L306.93,69.09Z",306.91,69.28,306.66,69.07,307.16,69.48],["kr/gyeonggi/gyeonggi-seongnam","M307.18,68.90 L307.16,68.96 L307.14,68.97 L307.14,69.00 L307.12,69.01 L307.03,68.95 L307.05,68.90 L307.09,68.91 L307.12,68.88 L307.14,68.88 L307.18,68.90Z",307.11,68.94,307.03,68.88,307.18,69.01]]},"kr/gangwon":{"vb":[306.96,66.97,2.56,2.64],"polys":[["kr/gangwon/gangwon-sokcho","M308.44,67.72 L308.49,67.74 L308.50,67.72 L308.59,67.68 L308.61,67.78 L308.57,67.78 L308.53,67.82 L308.49,67.82 L308.47,67.84 L308.47,67.82 L308.44,67.80 L308.42,67.76 L308.44,67.72Z",308.51,67.76,308.42,67.68,308.61,67.84],["kr/gangwon/gangwon-chuncheon","M307.91,67.95 L307.91,67.98 L307.94,68.00 L307.96,67.96 L307.99,67.98 L307.99,68.00 L308.03,68.00 L307.99,68.04 L307.98,68.08 L308.00,68.11 L307.97,68.17 L307.98,68.19 L307.96,68.21 L307.95,68.26 L307.93,68.28 L307.91,68.23 L307.88,68.23 L307.87,68.26 L307.82,68.25 L307.83,68.32 L307.86,68.36 L307.83,68.41 L307.82,68.39 L307.80,68.41 L307.75,68.40 L307.71,68.42 L307.69,68.46 L307.66,68.46 L307.63,68.48 L307.60,68.46 L307.59,68.43 L307.56,68.42 L307.54,68.44 L307.51,68.42 L307.55,68.38 L307.52,68.33 L307.54,68.30 L307.53,68.25 L307.59,68.20 L307.60,68.21 L307.62,68.16 L307.61,68.09 L307.55,68.07 L307.54,68.02 L307.55,67.99 L307.57,67.99 L307.58,67.96 L307.57,67.90 L307.60,67.90 L307.63,67.95 L307.65,67.94 L307.65,67.99 L307.70,67.96 L307.72,67.99 L307.74,67.96 L307.77,67.98 L307.80,68.03 L307.83,68.02 L307.86,67.99 L307.86,67.95 L307.91,67.95Z",307.77,68.19,307.51,67.9,308.03,68.48],["kr/gangwon/gangwon-gangneung","M309.08,68.60 L309.04,68.69 L308.98,68.71 L308.96,68.69 L308.94,68.70 L308.91,68.68 L308.90,68.63 L308.88,68.63 L308.86,68.67 L308.85,68.74 L308.82,68.75 L308.80,68.73 L308.80,68.71 L308.75,68.69 L308.71,68.71 L308.68,68.68 L308.69,68.62 L308.71,68.63 L308.74,68.60 L308.73,68.56 L308.74,68.53 L308.77,68.51 L308.74,68.40 L308.71,68.36 L308.60,68.36 L308.60,68.31 L308.58,68.29 L308.59,68.23 L308.65,68.18 L308.81,68.15 L308.81,68.14 L308.84,68.17 L308.83,68.19 L308.88,68.27 L309.06,68.50 L309.05,68.55 L309.06,68.58 L309.08,68.60Z",308.83,68.44,308.58,68.14,309.08,68.75],["kr/gangwon/gangwon-pyeongchang","M308.58,68.29 L308.60,68.31 L308.60,68.36 L308.71,68.36 L308.74,68.40 L308.77,68.51 L308.74,68.53 L308.73,68.56 L308.74,68.60 L308.71,68.63 L308.69,68.62 L308.68,68.68 L308.63,68.68 L308.62,68.65 L308.59,68.67 L308.58,68.77 L308.56,68.78 L308.57,68.82 L308.53,68.81 L308.52,68.83 L308.51,68.90 L308.54,68.91 L308.57,69.02 L308.59,69.04 L308.58,69.06 L308.60,69.08 L308.58,69.10 L308.56,69.07 L308.52,69.07 L308.47,69.04 L308.47,69.02 L308.45,69.00 L308.42,68.99 L308.40,69.06 L308.37,69.07 L308.36,69.04 L308.33,69.05 L308.32,68.94 L308.30,68.91 L308.27,68.90 L308.25,68.84 L308.25,68.79 L308.30,68.74 L308.30,68.66 L308.28,68.58 L308.26,68.57 L308.28,68.55 L308.28,68.51 L308.31,68.48 L308.36,68.47 L308.42,68.48 L308.45,68.46 L308.46,68.42 L308.48,68.41 L308.52,68.42 L308.54,68.32 L308.57,68.31 L308.58,68.29Z",308.51,68.69,308.25,68.29,308.77,69.1],["kr/gangwon/gangwon-yangyang","M308.61,67.78 L308.61,67.80 L308.73,67.99 L308.81,68.15 L308.65,68.18 L308.59,68.23 L308.54,68.18 L308.51,68.20 L308.48,68.18 L308.48,68.13 L308.47,68.12 L308.48,68.08 L308.50,68.07 L308.51,68.01 L308.49,67.94 L308.47,67.95 L308.42,67.93 L308.41,67.88 L308.49,67.82 L308.53,67.82 L308.57,67.78 L308.61,67.78Z",308.61,68.0,308.41,67.78,308.81,68.23],["kr/gangwon/gangwon-donghae","M309.08,68.60 L309.12,68.65 L309.12,68.73 L309.16,68.79 L309.14,68.83 L309.10,68.81 L309.05,68.82 L309.01,68.86 L308.96,68.84 L308.99,68.80 L308.99,68.77 L308.96,68.74 L308.98,68.71 L309.04,68.69 L309.05,68.65 L309.08,68.60Z",309.06,68.73,308.96,68.6,309.16,68.86]]},"kr/chungbuk":{"vb":[307.13,68.97,1.67,2.13],"polys":[["kr/chungbuk/chungbuk-cheongju","M307.45,69.96 L307.48,69.91 L307.50,69.92 L307.50,69.96 L307.56,70.00 L307.55,70.08 L307.50,70.11 L307.50,70.07 L307.48,70.02 L307.45,69.96Z",307.5,70.01,307.45,69.91,307.56,70.11],["kr/chungbuk/chungbuk-danyang","M308.65,69.40 L308.63,69.44 L308.59,69.43 L308.57,69.45 L308.55,69.51 L308.52,69.52 L308.44,69.60 L308.43,69.68 L308.45,69.70 L308.45,69.72 L308.42,69.78 L308.38,69.77 L308.37,69.79 L308.32,69.77 L308.28,69.71 L308.24,69.69 L308.25,69.67 L308.24,69.60 L308.27,69.57 L308.26,69.48 L308.22,69.44 L308.23,69.41 L308.27,69.37 L308.26,69.35 L308.27,69.33 L308.30,69.35 L308.31,69.33 L308.30,69.30 L308.34,69.26 L308.40,69.28 L308.40,69.31 L308.43,69.33 L308.47,69.34 L308.49,69.32 L308.54,69.36 L308.63,69.39 L308.65,69.40Z",308.44,69.53,308.22,69.26,308.65,69.79],["kr/chungbuk/chungbuk-boeun","M307.77,70.08 L307.79,70.07 L307.81,70.12 L307.86,70.13 L307.91,70.22 L307.88,70.26 L307.89,70.41 L307.88,70.43 L307.79,70.40 L307.74,70.40 L307.68,70.35 L307.68,70.33 L307.65,70.32 L307.63,70.33 L307.61,70.38 L307.59,70.36 L307.56,70.39 L307.54,70.35 L307.52,70.35 L307.52,70.33 L307.55,70.31 L307.57,70.25 L307.58,70.21 L307.57,70.19 L307.61,70.16 L307.61,70.13 L307.65,70.08 L307.68,70.10 L307.73,70.08 L307.75,70.11 L307.77,70.10 L307.77,70.08Z",307.72,70.25,307.52,70.07,307.91,70.43],["kr/chungbuk/chungbuk-chungju","M307.75,69.18 L307.77,69.27 L307.79,69.28 L307.86,69.27 L307.87,69.25 L307.90,69.27 L307.91,69.25 L307.93,69.25 L307.97,69.27 L308.00,69.34 L308.02,69.33 L308.05,69.34 L308.09,69.39 L308.08,69.42 L308.09,69.57 L308.06,69.56 L308.05,69.57 L308.07,69.65 L308.04,69.71 L308.07,69.74 L308.09,69.72 L308.10,69.74 L308.14,69.75 L308.11,69.76 L308.11,69.78 L308.09,69.79 L308.04,69.76 L308.01,69.78 L307.99,69.77 L307.97,69.70 L307.94,69.66 L307.92,69.67 L307.84,69.63 L307.85,69.60 L307.82,69.58 L307.77,69.60 L307.76,69.56 L307.72,69.56 L307.69,69.52 L307.66,69.52 L307.66,69.47 L307.69,69.42 L307.70,69.35 L307.72,69.33 L307.70,69.27 L307.74,69.19 L307.75,69.18Z",307.9,69.49,307.66,69.18,308.14,69.79]]},"kr/chungnam":{"vb":[305.95,69.25,1.84,1.91],"polys":[["kr/chungnam/chungnam-gongju","M307.15,70.06 L307.18,70.09 L307.20,70.14 L307.17,70.18 L307.18,70.20 L307.17,70.22 L307.21,70.30 L307.20,70.32 L307.26,70.37 L307.28,70.36 L307.28,70.46 L307.26,70.49 L307.24,70.46 L307.21,70.46 L307.15,70.52 L307.11,70.48 L307.07,70.54 L307.07,70.56 L307.03,70.56 L306.98,70.48 L306.99,70.43 L307.03,70.38 L307.03,70.35 L307.00,70.29 L306.97,70.28 L306.93,70.30 L306.90,70.27 L306.89,70.22 L306.90,70.15 L306.93,70.11 L306.97,69.97 L306.98,70.01 L307.06,70.01 L307.08,70.03 L307.11,70.00 L307.14,70.02 L307.15,70.06Z",307.08,70.27,306.89,69.97,307.28,70.56],["kr/chungnam/chungnam-buyeo","M306.73,70.42 L306.75,70.45 L306.80,70.45 L306.81,70.42 L306.85,70.41 L306.84,70.43 L306.87,70.50 L306.91,70.49 L306.93,70.51 L306.98,70.48 L307.03,70.56 L307.07,70.56 L307.07,70.59 L307.04,70.61 L307.02,70.66 L307.00,70.66 L306.99,70.69 L307.01,70.75 L306.99,70.76 L306.96,70.74 L306.93,70.77 L306.89,70.77 L306.87,70.87 L306.84,70.86 L306.84,70.80 L306.80,70.75 L306.80,70.71 L306.78,70.70 L306.70,70.71 L306.69,70.69 L306.74,70.62 L306.74,70.60 L306.70,70.57 L306.70,70.53 L306.68,70.51 L306.69,70.48 L306.70,70.48 L306.71,70.43 L306.73,70.42Z",306.88,70.64,306.68,70.41,307.07,70.87],["kr/chungnam/chungnam-asan","M307.08,69.59 L307.10,69.63 L307.09,69.70 L307.11,69.71 L307.10,69.79 L307.12,69.84 L307.09,69.87 L307.08,69.93 L307.06,69.93 L307.03,69.96 L307.01,70.01 L306.98,70.01 L306.97,69.95 L306.95,69.93 L306.90,69.94 L306.89,69.89 L306.87,69.89 L306.84,69.86 L306.84,69.82 L306.86,69.81 L306.84,69.74 L306.85,69.68 L306.88,69.66 L306.91,69.66 L306.91,69.64 L307.00,69.59 L307.03,69.60 L307.08,69.59Z",306.98,69.8,306.84,69.59,307.12,70.01],["kr/chungnam/chungnam-boryeong","M306.43,70.40 L306.46,70.45 L306.40,70.43 L306.39,70.41 L306.43,70.40ZM306.68,70.29 L306.69,70.37 L306.71,70.38 L306.73,70.42 L306.71,70.43 L306.70,70.48 L306.69,70.48 L306.68,70.51 L306.70,70.53 L306.70,70.57 L306.74,70.60 L306.74,70.62 L306.72,70.64 L306.72,70.66 L306.67,70.71 L306.63,70.72 L306.54,70.68 L306.53,70.65 L306.53,70.62 L306.55,70.58 L306.50,70.49 L306.55,70.46 L306.51,70.41 L306.48,70.41 L306.50,70.34 L306.48,70.31 L306.48,70.23 L306.51,70.19 L306.57,70.23 L306.59,70.22 L306.60,70.27 L306.62,70.26 L306.64,70.29 L306.68,70.29Z",306.56,70.45,306.39,70.19,306.74,70.72],["kr/chungnam/chungnam-cheonan","M307.29,69.66 L307.31,69.67 L307.31,69.70 L307.34,69.71 L307.34,69.75 L307.36,69.75 L307.40,69.80 L307.42,69.86 L307.41,69.87 L307.39,69.85 L307.34,69.86 L307.34,69.89 L307.31,69.91 L307.31,69.93 L307.29,69.95 L307.25,69.95 L307.21,69.90 L307.17,69.89 L307.14,69.93 L307.17,69.97 L307.15,70.06 L307.14,70.02 L307.11,70.00 L307.08,70.03 L307.06,70.01 L307.01,70.01 L307.03,69.96 L307.06,69.93 L307.08,69.93 L307.09,69.87 L307.15,69.79 L307.15,69.76 L307.17,69.73 L307.23,69.72 L307.24,69.70 L307.29,69.66Z",307.22,69.86,307.01,69.66,307.42,70.06]]},"kr/jeonbuk":{"vb":[306.1,70.59,1.96,1.57],"polys":[["kr/jeonbuk/jeonbuk-jeonju","M307.06,71.21 L307.07,71.23 L307.11,71.21 L307.16,71.23 L307.18,71.26 L307.20,71.25 L307.22,71.27 L307.20,71.30 L307.16,71.29 L307.09,71.37 L307.06,71.32 L307.08,71.31 L307.07,71.24 L307.06,71.21Z",307.14,71.29,307.06,71.21,307.22,71.37],["kr/jeonbuk/jeonbuk-jinan","M307.53,71.00 L307.56,71.05 L307.55,71.07 L307.59,71.12 L307.58,71.15 L307.62,71.18 L307.62,71.21 L307.58,71.28 L307.52,71.25 L307.51,71.30 L307.52,71.34 L307.48,71.39 L307.46,71.46 L307.48,71.48 L307.46,71.54 L307.38,71.47 L307.33,71.47 L307.29,71.43 L307.30,71.39 L307.27,71.30 L307.31,71.27 L307.30,71.24 L307.32,71.18 L307.34,71.16 L307.33,71.11 L307.35,71.10 L307.35,71.00 L307.37,70.99 L307.36,70.96 L307.38,70.94 L307.40,70.96 L307.43,70.93 L307.46,71.00 L307.49,71.01 L307.53,71.00Z",307.44,71.24,307.27,70.93,307.62,71.54],["kr/jeonbuk/jeonbuk-jeongeup","M306.83,71.40 L306.85,71.38 L306.87,71.38 L306.90,71.34 L306.94,71.39 L306.95,71.38 L306.98,71.40 L306.99,71.43 L307.03,71.47 L307.07,71.45 L307.11,71.57 L307.09,71.59 L307.09,71.64 L307.12,71.65 L307.09,71.68 L307.09,71.70 L307.03,71.67 L307.02,71.64 L306.99,71.66 L306.98,71.63 L306.93,71.68 L306.94,71.74 L306.92,71.75 L306.86,71.74 L306.87,71.77 L306.83,71.73 L306.82,71.76 L306.77,71.76 L306.78,71.68 L306.76,71.66 L306.76,71.60 L306.72,71.60 L306.73,71.50 L306.75,71.47 L306.77,71.47 L306.77,71.44 L306.83,71.45 L306.84,71.42 L306.83,71.40Z",306.92,71.56,306.72,71.34,307.12,71.77],["kr/jeonbuk/jeonbuk-buan","M306.78,71.33 L306.84,71.42 L306.83,71.45 L306.77,71.44 L306.77,71.47 L306.75,71.47 L306.73,71.50 L306.72,71.60 L306.67,71.61 L306.67,71.59 L306.64,71.57 L306.62,71.59 L306.58,71.58 L306.49,71.59 L306.47,71.56 L306.47,71.51 L306.63,71.35 L306.62,71.29 L306.65,71.27 L306.70,71.27 L306.75,71.29 L306.78,71.33Z",306.65,71.44,306.47,71.27,306.84,71.61],["kr/jeonbuk/jeonbuk-gunsan","M306.86,71.10 L306.79,71.12 L306.77,71.14 L306.74,71.13 L306.73,71.14 L306.68,71.13 L306.67,71.15 L306.62,71.14 L306.61,71.10 L306.62,71.06 L306.60,71.05 L306.53,71.06 L306.52,71.02 L306.67,71.00 L306.68,70.97 L306.73,70.98 L306.75,70.94 L306.81,70.92 L306.87,70.88 L306.87,70.93 L306.92,70.97 L306.88,71.07 L306.86,71.10Z",306.72,71.02,306.52,70.88,306.92,71.15],["kr/jeonbuk/jeonbuk-muju","M307.88,70.94 L307.88,70.98 L307.90,71.00 L307.91,71.06 L307.88,71.08 L307.89,71.10 L307.81,71.19 L307.75,71.21 L307.70,71.29 L307.67,71.25 L307.63,71.25 L307.62,71.18 L307.58,71.15 L307.59,71.12 L307.55,71.07 L307.56,71.05 L307.53,71.00 L307.54,70.93 L307.59,70.94 L307.62,70.96 L307.64,70.87 L307.66,70.89 L307.66,70.92 L307.69,70.88 L307.71,70.92 L307.79,70.95 L307.80,70.93 L307.86,70.92 L307.88,70.94Z",307.72,71.08,307.53,70.87,307.91,71.29]]},"kr/jeonnam":{"vb":[304.95,71.58,3.01,2.42],"polys":[["kr/jeonnam/jeonnam-suncheon","M307.54,72.29 L307.53,72.34 L307.54,72.38 L307.56,72.40 L307.55,72.51 L307.58,72.54 L307.58,72.57 L307.60,72.60 L307.59,72.62 L307.55,72.61 L307.54,72.68 L307.52,72.67 L307.52,72.63 L307.49,72.66 L307.49,72.68 L307.42,72.70 L307.40,72.68 L307.38,72.68 L307.38,72.66 L307.34,72.64 L307.31,72.60 L307.25,72.62 L307.23,72.60 L307.23,72.54 L307.20,72.47 L307.18,72.48 L307.19,72.43 L307.18,72.31 L307.20,72.25 L307.22,72.25 L307.32,72.35 L307.35,72.30 L307.38,72.30 L307.41,72.23 L307.41,72.17 L307.52,72.27 L307.54,72.29Z",307.39,72.44,307.18,72.17,307.6,72.7],["kr/jeonnam/jeonnam-yeosu","M307.26,73.56 L307.26,73.62 L307.23,73.61 L307.24,73.58 L307.26,73.56ZM307.74,73.11 L307.76,73.11 L307.76,73.14 L307.80,73.20 L307.73,73.16 L307.72,73.13 L307.74,73.11ZM307.66,73.06 L307.68,73.09 L307.66,73.11 L307.64,73.08 L307.66,73.06ZM307.55,73.01 L307.57,73.02 L307.55,73.05 L307.53,73.04 L307.55,73.01ZM307.75,72.84 L307.79,72.87 L307.78,72.92 L307.80,72.95 L307.79,73.02 L307.81,73.06 L307.75,73.05 L307.71,73.01 L307.75,72.94 L307.76,72.87 L307.75,72.84ZM307.72,72.60 L307.75,72.61 L307.75,72.64 L307.72,72.65 L307.69,72.62 L307.72,72.60ZM307.54,72.68 L307.55,72.61 L307.59,72.62 L307.61,72.59 L307.62,72.61 L307.59,72.63 L307.61,72.67 L307.65,72.70 L307.70,72.66 L307.76,72.65 L307.78,72.66 L307.75,72.84 L307.71,72.86 L307.66,72.81 L307.63,72.89 L307.64,72.97 L307.62,72.98 L307.59,72.96 L307.57,72.98 L307.55,72.95 L307.55,72.91 L307.59,72.81 L307.56,72.74 L307.53,72.73 L307.54,72.68Z",307.52,73.11,307.23,72.59,307.81,73.62],["kr/jeonnam/jeonnam-boseong","M307.42,72.70 L307.40,72.72 L307.42,72.73 L307.39,72.76 L307.39,72.74 L307.35,72.71 L307.33,72.71 L307.32,72.73 L307.29,72.73 L307.28,72.76 L307.25,72.76 L307.20,72.88 L307.18,72.90 L307.13,72.89 L307.11,72.93 L307.07,72.95 L307.05,72.98 L307.02,72.92 L306.98,72.92 L306.97,72.88 L307.02,72.84 L307.01,72.79 L307.04,72.69 L307.09,72.64 L307.08,72.56 L307.13,72.50 L307.20,72.47 L307.23,72.54 L307.23,72.60 L307.25,72.62 L307.31,72.60 L307.34,72.64 L307.38,72.66 L307.38,72.68 L307.40,72.68 L307.42,72.70Z",307.2,72.72,306.97,72.47,307.42,72.98],["kr/jeonnam/jeonnam-damyang","M307.10,72.00 L307.09,72.02 L307.10,72.06 L307.08,72.08 L307.11,72.16 L307.12,72.16 L307.08,72.18 L307.07,72.21 L307.09,72.25 L307.07,72.28 L307.01,72.25 L307.02,72.20 L307.00,72.17 L306.98,72.17 L306.93,72.10 L306.93,72.08 L306.91,72.07 L306.88,72.08 L306.86,72.02 L306.87,71.97 L306.89,71.97 L306.88,71.94 L306.89,71.91 L306.92,71.88 L306.92,71.86 L306.97,71.87 L306.98,71.85 L306.97,71.82 L307.04,71.76 L307.04,71.81 L307.05,71.81 L307.03,71.87 L307.07,71.91 L307.06,71.98 L307.10,72.00Z",306.99,72.02,306.86,71.76,307.12,72.28],["kr/jeonnam/jeonnam-mokpo","M306.41,72.68 L306.44,72.69 L306.46,72.76 L306.44,72.75 L306.40,72.77 L306.36,72.76 L306.39,72.69 L306.41,72.68Z",306.41,72.72,306.36,72.68,306.46,72.77]]},"kr/gyeongbuk":{"vb":[307.65,68.54,3.42,3.22],"polys":[["kr/gyeongbuk/gyeongbuk-gyeongju","M309.29,70.88 L309.28,70.92 L309.31,70.98 L309.34,71.10 L309.33,71.12 L309.36,71.16 L309.41,71.18 L309.43,71.14 L309.45,71.20 L309.52,71.21 L309.52,71.25 L309.49,71.29 L309.50,71.31 L309.48,71.44 L309.45,71.49 L309.36,71.45 L309.30,71.50 L309.26,71.48 L309.26,71.43 L309.21,71.38 L309.09,71.41 L309.07,71.45 L309.07,71.48 L309.05,71.49 L309.04,71.45 L308.97,71.36 L308.98,71.31 L308.99,71.31 L308.99,71.27 L309.04,71.16 L309.03,71.11 L309.05,71.10 L309.07,71.06 L309.10,71.06 L309.12,71.09 L309.14,71.07 L309.11,70.97 L309.15,70.96 L309.14,70.92 L309.15,70.89 L309.20,70.91 L309.24,70.90 L309.25,70.87 L309.28,70.86 L309.29,70.88Z",309.25,71.18,308.97,70.86,309.52,71.5],["kr/gyeongbuk/gyeongbuk-andong","M308.75,69.80 L308.76,69.78 L308.78,69.79 L308.84,69.78 L308.87,69.79 L308.89,69.83 L308.92,69.84 L308.94,69.83 L308.96,69.84 L308.97,69.87 L308.99,69.87 L309.00,69.91 L308.99,69.98 L309.00,70.10 L308.98,70.14 L308.99,70.16 L308.97,70.19 L309.00,70.22 L309.00,70.24 L308.97,70.29 L308.99,70.37 L308.96,70.43 L308.96,70.47 L308.93,70.52 L308.89,70.53 L308.90,70.49 L308.88,70.42 L308.85,70.40 L308.83,70.31 L308.75,70.25 L308.73,70.27 L308.71,70.27 L308.71,70.31 L308.60,70.36 L308.60,70.33 L308.58,70.32 L308.55,70.25 L308.51,70.24 L308.49,70.21 L308.46,70.25 L308.44,70.23 L308.43,70.20 L308.46,70.18 L308.46,70.15 L308.49,70.13 L308.50,70.08 L308.53,70.09 L308.54,70.07 L308.53,70.05 L308.56,70.04 L308.58,70.01 L308.61,70.01 L308.60,69.94 L308.63,69.91 L308.67,69.92 L308.68,69.94 L308.70,69.93 L308.73,69.95 L308.75,69.86 L308.74,69.82 L308.75,69.80Z",308.72,70.16,308.43,69.78,309.0,70.53],["kr/gyeongbuk/gyeongbuk-mungyeong","M308.37,69.79 L308.36,69.88 L308.34,69.88 L308.33,69.91 L308.34,69.95 L308.32,69.97 L308.34,70.00 L308.29,70.04 L308.27,70.08 L308.30,70.12 L308.30,70.16 L308.27,70.16 L308.27,70.19 L308.24,70.19 L308.22,70.17 L308.22,70.13 L308.13,70.06 L308.11,70.08 L308.08,70.08 L308.06,70.11 L308.07,70.15 L308.06,70.17 L308.01,70.16 L307.98,70.17 L307.98,70.22 L307.93,70.18 L307.94,70.16 L307.92,70.08 L307.94,70.01 L307.89,69.95 L307.93,69.95 L307.93,69.93 L307.96,69.89 L307.99,69.91 L308.02,69.90 L308.05,69.93 L308.07,69.91 L308.03,69.87 L308.06,69.80 L308.06,69.77 L308.09,69.79 L308.11,69.78 L308.11,69.76 L308.14,69.75 L308.22,69.77 L308.22,69.72 L308.24,69.72 L308.24,69.69 L308.28,69.71 L308.32,69.77 L308.34,69.77 L308.37,69.79Z",308.13,69.95,307.89,69.69,308.37,70.22],["kr/gyeongbuk/gyeongbuk-pohang","M309.38,70.58 L309.39,70.62 L309.38,70.69 L309.40,70.73 L309.40,70.77 L309.44,70.83 L309.42,70.84 L309.42,70.86 L309.38,70.88 L309.37,70.93 L309.35,70.95 L309.33,70.91 L309.31,70.91 L309.28,70.86 L309.25,70.87 L309.24,70.90 L309.20,70.91 L309.15,70.89 L309.13,70.85 L309.10,70.84 L309.04,70.74 L308.99,70.73 L309.00,70.71 L309.03,70.70 L309.04,70.65 L309.08,70.63 L309.08,70.60 L309.06,70.58 L309.08,70.56 L309.13,70.59 L309.17,70.64 L309.22,70.57 L309.22,70.53 L309.25,70.50 L309.29,70.49 L309.30,70.50 L309.29,70.54 L309.31,70.58 L309.36,70.57 L309.38,70.58Z",309.22,70.72,308.99,70.49,309.44,70.95]]},"kr/gyeongnam":{"vb":[307.43,70.95,1.94,2.21],"polys":[["kr/gyeongnam/gyeongnam-jinju","M308.12,71.96 L308.16,71.93 L308.18,71.97 L308.17,71.99 L308.18,72.03 L308.20,72.06 L308.28,72.07 L308.33,72.14 L308.35,72.14 L308.37,72.16 L308.35,72.26 L308.31,72.27 L308.25,72.26 L308.19,72.30 L308.20,72.36 L308.19,72.38 L308.15,72.34 L308.18,72.31 L308.16,72.29 L308.14,72.28 L308.11,72.29 L308.07,72.26 L308.01,72.29 L308.00,72.28 L308.00,72.23 L307.94,72.22 L307.94,72.20 L307.90,72.16 L307.89,72.12 L307.91,72.12 L307.91,72.09 L307.94,72.08 L307.97,72.09 L308.02,72.00 L308.05,71.99 L308.06,71.96 L308.08,71.95 L308.12,71.96Z",308.13,72.16,307.89,71.93,308.37,72.38],["kr/gyeongnam/gyeongnam-tongyeong","M308.24,72.97 L308.27,72.97 L308.28,73.01 L308.24,73.01 L308.23,72.99 L308.24,72.97ZM308.49,72.72 L308.51,72.79 L308.49,72.81 L308.47,72.80 L308.48,72.78 L308.46,72.76 L308.49,72.72ZM308.24,72.69 L308.27,72.72 L308.25,72.75 L308.22,72.74 L308.20,72.71 L308.22,72.69 L308.24,72.69ZM308.20,72.66 L308.21,72.67 L308.20,72.70 L308.18,72.71 L308.17,72.67 L308.20,72.66ZM308.45,72.49 L308.43,72.51 L308.44,72.55 L308.42,72.61 L308.43,72.63 L308.45,72.57 L308.47,72.62 L308.44,72.71 L308.43,72.80 L308.41,72.80 L308.38,72.75 L308.38,72.72 L308.34,72.70 L308.40,72.65 L308.38,72.63 L308.37,72.64 L308.32,72.62 L308.31,72.58 L308.36,72.58 L308.35,72.54 L308.43,72.49 L308.45,72.49Z",308.34,72.75,308.17,72.49,308.51,73.01],["kr/gyeongnam/gyeongnam-geoje","M308.68,72.39 L308.71,72.40 L308.72,72.42 L308.70,72.44 L308.70,72.48 L308.73,72.53 L308.72,72.54 L308.73,72.58 L308.70,72.61 L308.72,72.63 L308.74,72.61 L308.75,72.65 L308.70,72.69 L308.74,72.76 L308.68,72.73 L308.68,72.77 L308.64,72.80 L308.66,72.83 L308.63,72.85 L308.64,72.87 L308.61,72.89 L308.58,72.87 L308.61,72.84 L308.58,72.83 L308.54,72.76 L308.58,72.75 L308.59,72.70 L308.58,72.67 L308.52,72.73 L308.48,72.69 L308.47,72.63 L308.53,72.56 L308.55,72.59 L308.59,72.58 L308.61,72.60 L308.59,72.53 L308.62,72.51 L308.65,72.51 L308.65,72.48 L308.62,72.47 L308.65,72.42 L308.67,72.44 L308.68,72.39Z",308.61,72.64,308.47,72.39,308.75,72.89],["kr/gyeongnam/gyeongnam-hapcheon","M308.17,71.30 L308.20,71.38 L308.20,71.44 L308.17,71.46 L308.17,71.49 L308.19,71.48 L308.20,71.50 L308.26,71.50 L308.31,71.48 L308.36,71.50 L308.35,71.66 L308.37,71.68 L308.37,71.71 L308.32,71.69 L308.27,71.70 L308.26,71.72 L308.21,71.74 L308.21,71.79 L308.19,71.83 L308.19,71.86 L308.13,71.88 L308.10,71.91 L308.08,71.90 L308.09,71.89 L308.06,71.85 L307.99,71.79 L307.96,71.71 L307.96,71.64 L307.98,71.62 L308.00,71.52 L308.05,71.47 L308.05,71.45 L308.09,71.44 L308.04,71.29 L308.09,71.22 L308.13,71.24 L308.13,71.28 L308.17,71.30Z",308.16,71.56,307.96,71.22,308.37,71.91],["kr/gyeongnam/gyeongnam-changwon","M308.74,72.20 L308.77,72.20 L308.80,72.22 L308.80,72.24 L308.83,72.26 L308.84,72.29 L308.80,72.32 L308.78,72.30 L308.74,72.31 L308.71,72.30 L308.69,72.23 L308.67,72.26 L308.64,72.23 L308.61,72.23 L308.64,72.19 L308.67,72.18 L308.74,72.22 L308.74,72.20Z",308.73,72.25,308.61,72.18,308.84,72.32],["kr/gyeongnam/gyeongnam-namhae","M308.04,72.57 L308.04,72.60 L308.07,72.64 L308.07,72.70 L307.97,72.68 L307.96,72.64 L307.98,72.63 L308.01,72.57 L308.04,72.57ZM307.90,72.53 L307.92,72.54 L307.93,72.58 L307.90,72.64 L307.96,72.74 L307.99,72.70 L308.06,72.71 L308.06,72.75 L308.05,72.75 L308.06,72.83 L307.99,72.88 L307.96,72.88 L307.95,72.78 L307.91,72.80 L307.91,72.84 L307.89,72.86 L307.84,72.82 L307.85,72.79 L307.84,72.74 L307.81,72.69 L307.81,72.66 L307.83,72.64 L307.83,72.60 L307.85,72.59 L307.87,72.54 L307.90,72.53Z",307.94,72.7,307.81,72.53,308.07,72.88]]},"kr/jeju":{"vb":[306.01,74.42,1.11,0.85],"polys":[["kr/jeju/jeju-jejusi","M306.96,74.63 L306.97,74.66 L306.95,74.68 L306.94,74.66 L306.96,74.63ZM306.91,74.69 L306.89,74.69 L306.79,74.75 L306.76,74.79 L306.73,74.77 L306.69,74.81 L306.66,74.81 L306.58,74.85 L306.55,74.85 L306.54,74.87 L306.49,74.88 L306.45,74.87 L306.44,74.90 L306.38,74.89 L306.34,74.90 L306.27,74.97 L306.23,74.98 L306.18,74.97 L306.17,74.99 L306.16,74.92 L306.17,74.89 L306.26,74.79 L306.26,74.76 L306.31,74.74 L306.31,74.71 L306.34,74.71 L306.39,74.68 L306.40,74.69 L306.50,74.63 L306.52,74.64 L306.54,74.62 L306.55,74.63 L306.63,74.61 L306.65,74.58 L306.66,74.59 L306.79,74.57 L306.83,74.58 L306.83,74.60 L306.90,74.63 L306.92,74.66 L306.91,74.69Z",306.57,74.78,306.16,74.57,306.97,74.99],["kr/jeju/jeju-seogwipo","M306.17,74.99 L306.18,74.97 L306.23,74.98 L306.27,74.97 L306.34,74.90 L306.38,74.89 L306.44,74.90 L306.45,74.87 L306.49,74.88 L306.54,74.87 L306.55,74.85 L306.58,74.85 L306.66,74.81 L306.69,74.81 L306.73,74.77 L306.76,74.79 L306.79,74.75 L306.89,74.69 L306.94,74.70 L306.91,74.83 L306.88,74.85 L306.84,74.95 L306.81,74.96 L306.78,74.95 L306.75,74.99 L306.69,75.01 L306.66,75.00 L306.64,75.01 L306.62,75.05 L306.59,75.04 L306.47,75.07 L306.45,75.05 L306.43,75.06 L306.41,75.04 L306.39,75.06 L306.32,75.05 L306.27,75.12 L306.23,75.06 L306.18,75.02 L306.17,74.99Z",306.56,74.91,306.17,74.69,306.94,75.12]]},"kr/seoul/seoul-jongno":{"vb":[306.83,68.52,0.31,0.25],"marks":[["kr/seoul/seoul-jongno/seoul-palace",306.98,68.64],["kr/seoul/seoul-jongno/seoul-bukchon",306.99,68.64],["kr/seoul/seoul-jongno/seoul-insadong",306.99,68.65]]},"kr/seoul/seoul-yongsan":{"vb":[306.82,68.58,0.33,0.24],"marks":[["kr/seoul/seoul-yongsan/seoul-yongsan",306.97,68.7],["kr/seoul/seoul-yongsan/seoul-itaewon",307.0,68.7]]},"kr/busan/busan-haeundae":{"vb":[308.98,72.08,0.33,0.25],"marks":[["kr/busan/busan-haeundae/busan-haeundae",309.16,72.21],["kr/busan/busan-haeundae/busan-centum",309.13,72.2]]},"kr/busan/busan-saha":{"vb":[308.41,71.88,1.2,0.84],"marks":[["kr/busan/busan-saha/busan-original",309.01,72.3]]},"kr/busan/busan-seogu":{"vb":[308.87,72.18,0.31,0.27],"marks":[["kr/busan/busan-seogu/busan-original",309.03,72.3],["kr/busan/busan-seogu/busan-songdo",309.02,72.33]]},"kr/daegu/daegu-junggu":{"vb":[307.99,70.75,1.2,0.84],"marks":[["kr/daegu/daegu-junggu/daegu-center",308.59,71.17]]},"kr/daegu/daegu-donggu":{"vb":[308.48,70.86,0.37,0.41],"marks":[["kr/daegu/daegu-donggu/daegu-palgong",308.7,70.98],["kr/daegu/daegu-donggu/daegu-dongdaegu",308.63,71.15]]},"kr/incheon/incheon-junggu":{"vb":[306.29,68.67,0.47,0.27],"marks":[["kr/incheon/incheon-junggu/incheon-oldtown",306.61,68.79],["kr/incheon/incheon-junggu/incheon-yeongjong",306.44,68.82]]},"kr/incheon/incheon-yeonsu":{"vb":[306.04,68.5,1.2,0.84],"marks":[["kr/incheon/incheon-yeonsu/incheon-songdo",306.64,68.92]]},"kr/gwangju/gwangju-donggu":{"vb":[306.77,72.11,0.33,0.25],"marks":[["kr/gwangju/gwangju-donggu/gwangju-mudeung",306.95,72.24],["kr/gwangju/gwangju-donggu/gwangju-center",306.92,72.23]]},"kr/gwangju/gwangju-gwangsan":{"vb":[306.19,71.82,1.2,0.84],"marks":[["kr/gwangju/gwangju-gwangsan/gwangju-songjeong",306.79,72.24]]},"kr/daejeon/daejeon-seogu":{"vb":[306.77,70.02,1.2,0.84],"marks":[["kr/daejeon/daejeon-seogu/daejeon-dunsan",307.37,70.44]]},"kr/daejeon/daejeon-junggu":{"vb":[306.83,70.06,1.2,0.84],"marks":[["kr/daejeon/daejeon-junggu/daejeon-center",307.43,70.48]]},"kr/ulsan/ulsan-junggu":{"vb":[308.71,71.21,1.2,0.84],"marks":[["kr/ulsan/ulsan-junggu/ulsan-city",309.31,71.63]]},"kr/ulsan/ulsan-ulju":{"vb":[308.76,71.5,1.2,0.84],"marks":[["kr/ulsan/ulsan-ulju/ulsan-east",309.36,71.92]]},"kr/ulsan/ulsan-donggu":{"vb":[308.84,71.28,1.2,0.84],"marks":[["kr/ulsan/ulsan-donggu/ulsan-east",309.44,71.7]]},"kr/sejong/sejong":{"vb":[307.06,69.86,0.36,0.49],"marks":[["kr/sejong/sejong/sejong-lake",307.27,70.23],["kr/sejong/sejong/sejong-bear",307.21,69.98]]},"kr/gyeonggi/gyeonggi-suwon":{"vb":[306.43,68.68,1.2,0.84],"marks":[["kr/gyeonggi/gyeonggi-suwon/gyeonggi-suwon",307.03,69.1]]},"kr/gyeonggi/gyeonggi-yongin":{"vb":[306.56,68.74,1.2,0.84],"marks":[["kr/gyeonggi/gyeonggi-yongin/gyeonggi-yongin",307.16,69.16]]},"kr/gyeonggi/gyeonggi-gapyeong":{"vb":[306.78,67.98,1.2,0.84],"marks":[["kr/gyeonggi/gyeonggi-gapyeong/gyeonggi-gapyeong",307.38,68.4]]},"kr/gyeonggi/gyeonggi-paju":{"vb":[306.1,67.91,1.2,0.84],"marks":[["kr/gyeonggi/gyeonggi-paju/gyeonggi-paju",306.7,68.33]]},"kr/gangwon/gangwon-sokcho":{"vb":[307.96,67.33,1.2,0.84],"marks":[["kr/gangwon/gangwon-sokcho/gangwon-sokcho",308.56,67.75]]},"kr/gangwon/gangwon-chuncheon":{"vb":[307.04,67.84,1.2,0.84],"marks":[["kr/gangwon/gangwon-chuncheon/gangwon-chuncheon",307.64,68.26]]},"kr/gangwon/gangwon-gangneung":{"vb":[308.68,68.06,0.39,0.38],"marks":[["kr/gangwon/gangwon-gangneung/gangwon-gangneung",308.92,68.32],["kr/gangwon/gangwon-gangneung/gangwon-gyeongpo",308.91,68.31],["kr/gangwon/gangwon-gangneung/gangwon-jumunjin",308.83,68.18]]},"kr/gangwon/gangwon-pyeongchang":{"vb":[307.98,68.1,1.2,0.84],"marks":[["kr/gangwon/gangwon-pyeongchang/gangwon-pyeongchang",308.58,68.52]]},"kr/chungbuk/chungbuk-cheongju":{"vb":[306.86,69.67,1.2,0.84],"marks":[["kr/chungbuk/chungbuk-cheongju/chungbuk-cheongju",307.46,70.09]]},"kr/chungbuk/chungbuk-danyang":{"vb":[307.75,69.09,1.2,0.84],"marks":[["kr/chungbuk/chungbuk-danyang/chungbuk-danyang",308.35,69.51]]},"kr/chungbuk/chungbuk-boeun":{"vb":[307.23,69.75,1.2,0.84],"marks":[["kr/chungbuk/chungbuk-boeun/chungbuk-boeun",307.83,70.17]]},"kr/chungnam/chungnam-gongju":{"vb":[306.53,69.86,1.2,0.84],"marks":[["kr/chungnam/chungnam-gongju/chungnam-gongju",307.13,70.28]]},"kr/chungnam/chungnam-buyeo":{"vb":[306.31,70.11,1.2,0.84],"marks":[["kr/chungnam/chungnam-buyeo/chungnam-buyeo",306.91,70.53]]},"kr/chungnam/chungnam-asan":{"vb":[306.42,69.38,1.2,0.84],"marks":[["kr/chungnam/chungnam-asan/chungnam-asan",307.02,69.8]]},"kr/jeonbuk/jeonbuk-jeonju":{"vb":[306.54,70.8,1.2,0.84],"marks":[["kr/jeonbuk/jeonbuk-jeonju/jeonbuk-jeonju",307.14,71.22]]},"kr/jeonbuk/jeonbuk-jinan":{"vb":[306.81,70.89,1.2,0.84],"marks":[["kr/jeonbuk/jeonbuk-jinan/jeonbuk-jinan",307.41,71.31]]},"kr/jeonbuk/jeonbuk-jeongeup":{"vb":[306.29,71.32,1.2,0.84],"marks":[["kr/jeonbuk/jeonbuk-jeongeup/jeonbuk-jeongeup",306.89,71.74]]},"kr/jeonbuk/jeonbuk-buan":{"vb":[305.87,71.1,1.2,0.84],"marks":[["kr/jeonbuk/jeonbuk-buan/jeonbuk-buan",306.47,71.52]]},"kr/jeonnam/jeonnam-suncheon":{"vb":[306.85,72.07,1.2,0.84],"marks":[["kr/jeonnam/jeonnam-suncheon/jeonnam-suncheon",307.45,72.49]]},"kr/jeonnam/jeonnam-yeosu":{"vb":[307.15,72.45,1.2,0.84],"marks":[["kr/jeonnam/jeonnam-yeosu/jeonnam-yeosu",307.75,72.87]]},"kr/jeonnam/jeonnam-boseong":{"vb":[306.48,72.45,1.2,0.84],"marks":[["kr/jeonnam/jeonnam-boseong/jeonnam-boseong",307.08,72.87]]},"kr/jeonnam/jeonnam-damyang":{"vb":[306.4,71.55,1.2,0.84],"marks":[["kr/jeonnam/jeonnam-damyang/jeonnam-damyang",307.0,71.97]]},"kr/gyeongbuk/gyeongbuk-gyeongju":{"vb":[309.07,71.09,0.57,0.34],"marks":[["kr/gyeongbuk/gyeongbuk-gyeongju/gyeongbuk-gyeongju-bul",309.33,71.28],["kr/gyeongbuk/gyeongbuk-gyeongju/gyeongbuk-gyeongju-center",309.22,71.21],["kr/gyeongbuk/gyeongbuk-gyeongju/gyeongbuk-bomun",309.29,71.21],["kr/gyeongbuk/gyeongbuk-gyeongju/gyeongbuk-gampo",309.49,71.31]]},"kr/gyeongbuk/gyeongbuk-andong":{"vb":[307.92,69.73,1.2,0.84],"marks":[["kr/gyeongbuk/gyeongbuk-andong/gyeongbuk-andong",308.52,70.15]]},"kr/gyeongnam/gyeongnam-jinju":{"vb":[307.49,71.75,1.2,0.84],"marks":[["kr/gyeongnam/gyeongnam-jinju/gyeongnam-jinju",308.09,72.17]]},"kr/gyeongnam/gyeongnam-tongyeong":{"vb":[307.84,72.29,1.2,0.84],"marks":[["kr/gyeongnam/gyeongnam-tongyeong/gyeongnam-tongyeong",308.44,72.71]]},"kr/gyeongnam/gyeongnam-geoje":{"vb":[308.08,72.22,1.2,0.84],"marks":[["kr/gyeongnam/gyeongnam-geoje/gyeongnam-geoje",308.68,72.64]]},"kr/gyeongnam/gyeongnam-hapcheon":{"vb":[307.5,70.84,1.2,0.84],"marks":[["kr/gyeongnam/gyeongnam-hapcheon/gyeongnam-hapcheon",308.1,71.26]]},"kr/jeju/jeju-jejusi":{"vb":[306.33,74.5,0.59,0.48],"marks":[["kr/jeju/jeju-jejusi/jeju-hallasan",306.53,74.86],["kr/jeju/jeju-jejusi/jeju-east",306.77,74.62],["kr/jeju/jeju-jejusi/jeju-city",306.48,74.67]]},"kr/jeju/jeju-seogwipo":{"vb":[306.26,74.6,0.83,0.55],"marks":[["kr/jeju/jeju-seogwipo/jeju-seongsan",306.94,74.72],["kr/jeju/jeju-seogwipo/jeju-seogwipo",306.57,75.03],["kr/jeju/jeju-seogwipo/jeju-jungmun",306.41,75.03],["kr/jeju/jeju-seogwipo/jeju-pyosun",306.84,74.92]]},"kr/seoul/seoul-junggu":{"vb":[306.83,68.53,0.33,0.26],"marks":[["kr/seoul/seoul-junggu/seoul-jeongdong",306.98,68.66],["kr/seoul/seoul-junggu/seoul-myeongdong",306.98,68.66],["kr/seoul/seoul-junggu/seoul-jangchung",307.0,68.67],["kr/seoul/seoul-junggu/seoul-dongdaemun",307.01,68.65]]},"kr/daegu/daegu-suseong":{"vb":[308.03,70.77,1.2,0.84],"marks":[["kr/daegu/daegu-suseong/daegu-suseong",308.63,71.19]]},"kr/gwangju/gwangju-seogu":{"vb":[306.25,71.8,1.2,0.84],"marks":[["kr/gwangju/gwangju-seogu/gwangju-sangmu",306.85,72.22]]},"kr/daejeon/daejeon-yuseong":{"vb":[307.19,70.29,0.35,0.27],"marks":[["kr/daejeon/daejeon-yuseong/daejeon-expo",307.39,70.41],["kr/daejeon/daejeon-yuseong/daejeon-dunsan",307.34,70.44]]},"kr/ulsan/ulsan-namgu":{"vb":[308.73,71.23,1.2,0.84],"marks":[["kr/ulsan/ulsan-namgu/ulsan-samsan",309.33,71.65]]},"kr/seoul/seoul-gangnam":{"vb":[306.45,68.32,1.2,0.84],"marks":[["kr/seoul/seoul-gangnam/seoul-gangnam",307.05,68.74]]},"kr/seoul/seoul-songpa":{"vb":[306.51,68.32,1.2,0.84],"marks":[["kr/seoul/seoul-songpa/seoul-jamsil",307.11,68.74]]},"kr/seoul/seoul-gwangjin":{"vb":[306.93,68.55,0.33,0.26],"marks":[["kr/seoul/seoul-gwangjin/seoul-kondae",307.08,68.69],["kr/seoul/seoul-gwangjin/seoul-walkerhill",307.11,68.67]]},"kr/seoul/seoul-gangseo":{"vb":[306.66,68.55,0.32,0.24],"marks":[["kr/seoul/seoul-gangseo/seoul-magok",306.83,68.67],["kr/seoul/seoul-gangseo/seoul-hwagok",306.81,68.67]]},"kr/seoul/seoul-mapo":{"vb":[306.74,68.51,0.34,0.29],"marks":[["kr/seoul/seoul-mapo/seoul-mapo",306.93,68.68],["kr/seoul/seoul-mapo/seoul-hongdae",306.92,68.67],["kr/seoul/seoul-mapo/seoul-sangam",306.89,68.63]]},"kr/busan/busan-busanjin":{"vb":[308.46,71.79,1.2,0.84],"marks":[["kr/busan/busan-busanjin/busan-seomyeon",309.06,72.21]]},"kr/busan/busan-donggu":{"vb":[308.44,71.86,1.2,0.84],"marks":[["kr/busan/busan-donggu/busan-station",309.04,72.28]]},"kr/busan/busan-yeongdo":{"vb":[308.44,71.89,1.2,0.84],"marks":[["kr/busan/busan-yeongdo/busan-yeongdo",309.04,72.31]]},"kr/busan/busan-gijang":{"vb":[308.63,71.73,1.2,0.84],"marks":[["kr/busan/busan-gijang/busan-osiria",309.23,72.15]]},"kr/incheon/incheon-donggu":{"vb":[306.02,68.38,1.2,0.84],"marks":[["kr/incheon/incheon-donggu/incheon-jemulpo",306.62,68.8]]},"kr/daegu/daegu-bukgu":{"vb":[308.01,70.69,1.2,0.84],"marks":[["kr/daegu/daegu-bukgu/daegu-exco",308.61,71.11]]},"kr/ulsan/ulsan-bukgu":{"vb":[308.84,71.1,1.2,0.84],"marks":[["kr/ulsan/ulsan-bukgu/ulsan-gangdong",309.44,71.52]]},"kr/gangwon/gangwon-yangyang":{"vb":[308.03,67.42,1.2,0.84],"marks":[["kr/gangwon/gangwon-yangyang/gangwon-yangyang",308.63,67.84]]},"kr/gangwon/gangwon-donghae":{"vb":[308.5,68.3,1.2,0.84],"marks":[["kr/gangwon/gangwon-donghae/gangwon-donghae",309.1,68.72]]},"kr/chungbuk/chungbuk-chungju":{"vb":[307.3,69.11,1.2,0.84],"marks":[["kr/chungbuk/chungbuk-chungju/chungbuk-chungju",307.9,69.53]]},"kr/chungnam/chungnam-boryeong":{"vb":[305.99,70.04,1.2,0.84],"marks":[["kr/chungnam/chungnam-boryeong/chungnam-boryeong",306.59,70.46]]},"kr/chungnam/chungnam-cheonan":{"vb":[306.58,69.38,1.2,0.84],"marks":[["kr/chungnam/chungnam-cheonan/chungnam-cheonan",307.18,69.8]]},"kr/jeonbuk/jeonbuk-gunsan":{"vb":[306.13,70.59,1.2,0.84],"marks":[["kr/jeonbuk/jeonbuk-gunsan/jeonbuk-gunsan",306.73,71.01]]},"kr/jeonbuk/jeonbuk-muju":{"vb":[307.13,70.71,1.2,0.84],"marks":[["kr/jeonbuk/jeonbuk-muju/jeonbuk-muju",307.73,71.13]]},"kr/jeonnam/jeonnam-mokpo":{"vb":[305.81,72.37,1.2,0.84],"marks":[["kr/jeonnam/jeonnam-mokpo/jeonnam-mokpo",306.41,72.79]]},"kr/gyeongbuk/gyeongbuk-mungyeong":{"vb":[307.36,69.71,1.2,0.84],"marks":[["kr/gyeongbuk/gyeongbuk-mungyeong/gyeongbuk-mungyeong",307.96,70.13]]},"kr/gyeongbuk/gyeongbuk-pohang":{"vb":[308.77,70.49,1.2,0.84],"marks":[["kr/gyeongbuk/gyeongbuk-pohang/gyeongbuk-pohang",309.37,70.91]]},"kr/gyeongnam/gyeongnam-changwon":{"vb":[308.05,71.67,1.2,0.84],"marks":[["kr/gyeongnam/gyeongnam-changwon/gyeongnam-changwon",308.65,72.09]]},"kr/gyeongnam/gyeongnam-namhae":{"vb":[307.33,72.41,1.2,0.84],"marks":[["kr/gyeongnam/gyeongnam-namhae/gyeongnam-namhae",307.93,72.83]]},"kr/gyeonggi/gyeonggi-goyang":{"vb":[306.15,68.09,1.2,0.84],"marks":[["kr/gyeonggi/gyeonggi-goyang/gyeonggi-goyang",306.75,68.51]]},"kr/gyeonggi/gyeonggi-hwaseong":{"vb":[306.47,68.77,1.2,0.84],"marks":[["kr/gyeonggi/gyeonggi-hwaseong/gyeonggi-dongtan",307.07,69.19]]},"kr/gyeonggi/gyeonggi-seongnam":{"vb":[306.5,68.48,1.2,0.84],"marks":[["kr/gyeonggi/gyeonggi-seongnam/gyeonggi-pangyo",307.1,68.9]]},"kr/seoul/seoul-seongdong":{"vb":[306.45,68.26,1.2,0.84],"marks":[["kr/seoul/seoul-seongdong/seoul-seongsu",307.05,68.68]]},"kr/seoul/seoul-dongdaemun-gu":{"vb":[306.45,68.23,1.2,0.84],"marks":[["kr/seoul/seoul-dongdaemun-gu/seoul-cheongnyangni",307.05,68.65]]},"kr/seoul/seoul-jungnang":{"vb":[306.49,68.2,1.2,0.84],"marks":[["kr/seoul/seoul-jungnang/seoul-jungnang",307.09,68.62]]},"kr/seoul/seoul-seongbuk":{"vb":[306.41,68.19,1.2,0.84],"marks":[["kr/seoul/seoul-seongbuk/seoul-seongbuk",307.01,68.61]]},"kr/seoul/seoul-gangbuk":{"vb":[306.42,68.14,1.2,0.84],"marks":[["kr/seoul/seoul-gangbuk/seoul-gangbuk",307.02,68.56]]},"kr/seoul/seoul-dobong":{"vb":[306.45,68.08,1.2,0.84],"marks":[["kr/seoul/seoul-dobong/seoul-dobong",307.05,68.5]]},"kr/seoul/seoul-nowon":{"vb":[306.47,68.12,1.2,0.84],"marks":[["kr/seoul/seoul-nowon/seoul-nowon",307.07,68.54]]},"kr/seoul/seoul-eunpyeong":{"vb":[306.33,68.15,1.2,0.84],"marks":[["kr/seoul/seoul-eunpyeong/seoul-eunpyeong",306.93,68.57]]},"kr/seoul/seoul-seodaemun":{"vb":[306.34,68.25,1.2,0.84],"marks":[["kr/seoul/seoul-seodaemun/seoul-sinchon",306.94,68.67]]},"kr/seoul/seoul-yangcheon":{"vb":[306.26,68.29,1.2,0.84],"marks":[["kr/seoul/seoul-yangcheon/seoul-yangcheon",306.86,68.71]]},"kr/seoul/seoul-guro":{"vb":[306.28,68.35,1.2,0.84],"marks":[["kr/seoul/seoul-guro/seoul-guro",306.88,68.77]]},"kr/seoul/seoul-geumcheon":{"vb":[306.3,68.38,1.2,0.84],"marks":[["kr/seoul/seoul-geumcheon/seoul-geumcheon",306.9,68.8]]},"kr/seoul/seoul-yeongdeungpo":{"vb":[306.76,68.6,0.32,0.25],"marks":[["kr/seoul/seoul-yeongdeungpo/seoul-yeouido",306.93,68.72],["kr/seoul/seoul-yeongdeungpo/seoul-yeongdeungpo",306.91,68.73]]},"kr/seoul/seoul-dongjak":{"vb":[306.36,68.34,1.2,0.84],"marks":[["kr/seoul/seoul-dongjak/seoul-dongjak",306.96,68.76]]},"kr/seoul/seoul-gwanak":{"vb":[306.34,68.37,1.2,0.84],"marks":[["kr/seoul/seoul-gwanak/seoul-gwanak",306.94,68.79]]},"kr/seoul/seoul-seocho":{"vb":[306.85,68.63,0.32,0.26],"marks":[["kr/seoul/seoul-seocho/seoul-seocho",307.02,68.77],["kr/seoul/seoul-seocho/seoul-banpo",307.0,68.75]]},"kr/seoul/seoul-gangdong":{"vb":[306.54,68.27,1.2,0.84],"marks":[["kr/seoul/seoul-gangdong/seoul-gangdong",307.14,68.69]]}}};

  /* 선택 필터 — state.region(저장된 선택 노드 키 목록)에서 계산한다.
     «가장 구체적 노드 우선 + 형제 합집합»: 선택된 상위 노드(중국·상하이…) 아래에 선택된 하위 노드가
     1개 이상 있으면 상위 노드는 통째가 아니라 하위 선택들의 합집합으로 좁혀진다(같은 규칙을 재귀 적용).
       중국 → 전국(734) · 시안 → 시안 전체(326) · 시안+상하이 → 326+174=500
       시안+상하이+황푸구 → 시안 전체 ∪ 상하이·황푸구 (354) · +푸둥신구 → 382 */
  var REGION = { eff: [], guideOpen: false };

  function regionActive() { return !!(state.region && state.region.length); }
  /* 저장 키는 나라별로 하나 — 나라를 바꿔도 그 나라의 최신 선택(지역 필터·도시 칩)이 그대로 남는다.
     (전에는 나라 구분 없이 한 키여서, 한 나라의 지역 선택이 다른 나라의 선택을 덮어썼다) */
  function regionStoreKey(cc) { return "fn.hub.region." + LANG + "." + (cc || D.meta.key); }
  function regionPrevStoreKey(cc) { return "fn.hub.regionPrev." + LANG + "." + (cc || D.meta.key); }
  function regionLegacyKey() { return "fn.hub.region." + LANG; }
  function regionStoreGet(k) {
    try { var a = JSON.parse(localStorage.getItem(k) || "[]"); return Array.isArray(a) ? a : []; } catch (e) { return []; }
  }
  function regionStoreSet(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
  /* 이전 버전은 나라 구분 없이 한 키(fn.hub.region.<lang>)에 저장했다 — 그 나라 것일 때만 이어받는다 */
  function regionLoad(cc) {
    cc = cc || D.meta.key;
    var key = regionStoreKey(cc);
    var raw = regionStoreGet(key).filter(function (x) { return typeof x === "string" && x && regionCc(x) === cc; });
    if (!raw.length) {
      var old = regionStoreGet(regionLegacyKey()).filter(function (x) { return typeof x === "string" && x && regionCc(x) === cc; });
      if (old.length) { regionStoreSet(key, JSON.stringify(old)); raw = old; }
    }
    return raw;
  }
  function regionSave() {
    var sel = state.region || [];
    var cc = sel.length ? regionCc(sel[0]) : D.meta.key;
    regionStoreSet(regionStoreKey(cc), JSON.stringify(sel));
    regionStoreSet(regionLegacyKey(), "");      /* 옛 공용 키가 빈 나라 키를 다시 채우지 않게 */
  }
  function regionCc(key) { return key.indexOf("p:") === 0 ? key.slice(2, 4) : key.slice(0, 2); }
  /* 다른 나라에 저장된 도시 칩 선택 — 그 나라로 건너갈 때 «그 나라의 최신 도시» 로 되살린다 */
  function regionCitiesOf(cc) {
    try { return (localStorage.getItem("fn.hub." + cc + "." + LANG + ".cities") || "").split(",").filter(Boolean); }
    catch (e) { return []; }
  }
  function regionPathOf(key) {
    if (key.indexOf("/") >= 0) return key;            /* 노드 키: cn/shaanxi/xian/lintong */
    var t = adminTree();
    var p = t.places[key.indexOf("p:") === 0 ? key.slice(2) : key];   /* p:cn:id 또는 cn:id */
    var a = p && p.admin;
    if (!a) return key;
    return a.countryCode + "/" + a.regionKey + "/" + a.cityKey + "/" + a.districtKey;
  }
  /* 상위 노드 중 «아래에 선택된 하위 노드가 있는» 것은 필터에서 뺀다 — 하위 선택의 합집합만 남는다 */
  function regionEffective(sel) {
    sel = sel || [];
    return sel.filter(function (k) {
      if (k.indexOf("p:") === 0) return true;
      var pre = k + "/";
      return !sel.some(function (o) { return o !== k && regionPathOf(o).indexOf(pre) === 0; });
    });
  }
  function regionMatch(p) {
    if (!regionActive()) return true;
    var a = p.admin;
    if (!a) return false;
    var path = D.meta.key + "/" + a.regionKey + "/" + a.cityKey + "/" + a.districtKey;
    var pkey = "p:" + D.meta.key + ":" + p.id;
    var eff = REGION.eff;
    for (var i = 0; i < eff.length; i++) {
      var k = eff[i];
      if (k.indexOf("p:") === 0) { if (k === pkey) return true; }
      else if (path === k || path.indexOf(k + "/") === 0) return true;
    }
    return false;
  }
  function regionCities() {
    var out = [];
    D.cities.forEach(function (c) {
      if (D.places.some(function (p) { return p.city === c.key && regionMatch(p); })) out.push(c.key);
    });
    return out;
  }
  function regionPlaces() {
    return D.places.filter(function (p) { return state.cities.indexOf(p.city) >= 0 && regionMatch(p); });
  }
  function regionHas(key) { return (state.region || []).indexOf(key) >= 0; }

  /* 선택이 바뀔 때의 공통 처리 — 상단 바 칩·저장 모두 같은 길로 흐른다 */
  function regionCommit(next) {
    next = (next || []).filter(function (k, i) { return k && next.indexOf(k) === i; });
    var was = regionActive();
    if (!next.length) {
      state.region = [];
      REGION.eff = [];
      regionSave();
      if (was) {
        var prev = regionStoreGet(regionPrevStoreKey(D.meta.key)).filter(function (k) { return D.cities.some(function (c) { return c.key === k; }); });
        state.cities = prev.length ? prev : D.cities.map(function (c) { return c.key; });
      }
      regionStoreSet(regionPrevStoreKey(D.meta.key), "");
      regionApply();
      return;
    }
    var cc = regionCc(next[0]);
    if (!was) {
      /* 필터를 걸기 전의 도시 칩 선택 — 그 나라 것으로 저장해 두었다가 필터를 풀 때 되살린다 */
      var prevNow = cc === D.meta.key ? (state.cities || []) : regionCitiesOf(cc);
      regionStoreSet(regionPrevStoreKey(cc), JSON.stringify(prevNow));
    }
    state.region = next;
    regionSave();
    if (cc !== D.meta.key) {
      /* 다른 나라의 지역을 골랐다 — 그 나라가 이미 있으면 바로, 없으면 청크를 fetch 한 뒤
         readState 가 저장된 선택을 읽어 다시 좁힌다. */
      if (kCountry(cc)) {
        switchCountry(cc);
        if (ADMIN.open) adminOpenDlg();
      } else {
        switchCountry(cc).then(function (ok) { if (ok && ADMIN.open) adminOpenDlg(); });
      }
      return;
    }
    regionApply();
  }
  function regionRemoveExact(key) {
    regionCommit((state.region || []).filter(function (k) { return k !== key; }));
  }
  /* 상단 바 칩 — 그 노드와 그 아래 선택을 모두 해제한다 */
  function regionRemoveSubtree(key) {
    var sel = state.region || [];
    var pre = key + "/";
    var next = sel.filter(function (k) { return k !== key && regionPathOf(k).indexOf(pre) !== 0; });
    if (next.length === sel.length) return;
    regionCommit(next);
  }
  function regionToggle(key) {
    if (regionHas(key)) { regionRemoveExact(key); return; }
    var sel = state.region || [];
    if (sel.length && regionCc(sel[0]) !== regionCc(key)) sel = [];      /* 다른 나라를 고르면 새 선택 */
    regionCommit(sel.concat([key]));
  }

  function regionApply() {
    REGION.eff = regionEffective(state.region || []);
    if (regionActive()) {
      var cs = regionCities();
      if (cs.length) state.cities = cs;
    }
    state.city = state.cities[0];
    state.cityData = D.cities.filter(function (c) { return c.key === state.city; })[0] || D.cities[0];
    lsSet("cities", state.cities.join(","));
    lsSet("city", state.city);
    state.places = regionPlaces();
    /* the subway follows the regions picked in the top bar, when they have a metro */
    var md = metroData();
    if (md) {
      var avail = state.cities.filter(function (c) { return md.cities[c]; });
      if (!avail.length) state.mcity = null;
      else if (avail.indexOf(state.mcity) < 0) state.mcity = avail[0];
    }
    paintRegionBar();
    paintRegion(); paintHero(); paintBrowse(); paintKlook();
    paintGroupUI();
    renderSpots(); renderCheck(); renderPlanner(); renderMap(); renderGuides();
    paintMoney(); paintSearch(); paintTrans();
    paintRegionGuide();
    paintAdmin();
    try {
      var u = new URL(location.href);
      if (state.cities.length > 1) u.searchParams.set("r", state.cities.join(","));
      else u.searchParams.set("r", state.city);
      /* 통합 페이지는 나라가 주소가 아니라 상태다 — 지금 보는 나라를 주소에 남겨 둔다 */
      if (D.meta.key !== BOOT.country) u.searchParams.set("c", D.meta.key);
      else u.searchParams.delete("c");
      history.replaceState(null, "", u.toString());
    } catch (e) { /* the app frame has no address bar to update */ }
  }

  /* ── 상단 바: «지역 선택» · 국가(중국/일본) · 선택 경로·계층 한 줄(브레드크럼) ──
     국가 버튼(중국·일본)은 지역을 골라도 그대로 남는다 — 누르면 그 나라로 전환하고, 그 나라에
     저장된 최신 지역·도시 선택을 그대로 보여 준다. (전에는 지역을 고르면 국가 버튼이 «국가 칩»
     하나로 바뀌어, 그걸 누르면 방금 고른 지역이 지워지고 이전 버튼들로 되돌아갔다)
     v2.11.1: 선택 결과를 분홍 테두리 개별 칩(.fn-lchip) 나열이 아니라 «경로·계층 한 줄»로 보여 준다 —
     adminTree 의 실제 행정 계층을 하나도 줄이지 않고 «국가 > 성 > 시 > 구» 로 잇는다. */
  function regionBarHtml() {
    var btn = '<button type="button" class="fn-region' + (regionActive() ? " on" : "") + '" id="regionOpen" aria-haspopup="dialog" aria-controls="adminDlg">' +
      '<span aria-hidden="true">🗺</span> ' + esc(T.admin.btn) + "</button>";
    if (!regionActive()) return btn + countryRow() + cityRow();
    return btn + countryRow() +
      '<div class="fn-sep" aria-hidden="true"></div><div class="fn-levels fn-path" id="regionLevels" role="group" aria-label="' + esc(T.admin.crumbAria) + '">' + regionPathHtml() + "</div>";
  }

  /* 선택한 지역 하나의 계층 사슬 — 나라(국가 노드)는 빼고 성·직할시·시·구 … 를 위에서 아래로.
     중간 계층은 절대 생략하지 않는다: 시안시 → [산시성, 시안시] · 옌타구 → [산시성, 시안시, 옌타구]
     장소(p:…)는 구 노드까지의 계층 뒤에 장소 이름을 잎으로 붙인다. */
  function regionPathChain(key, t) {
    var out = [];
    if (key.indexOf("p:") === 0) {
      var p = t.places[key.slice(2)];
      var dn = t.nodes[regionPathOf(key)];
      var anc = dn ? dn.key : "";
      while (anc) {
        var an = t.nodes[anc];
        if (!an || an.kind === "country" || an.kind === "world") break;
        out.unshift({ key: an.key, label: adminNodeName(an) });
        anc = an.parent;
      }
      out.push({ key: key, label: p ? p.name : regionLabel(key) });
      return out;
    }
    var n = t.nodes[key];
    if (!n) return [{ key: key, label: regionLabel(key) }];
    var cur = n;
    while (cur && cur.kind !== "country" && cur.kind !== "world") {
      out.unshift({ key: cur.key, label: adminNodeName(cur) });
      cur = cur.parent ? t.nodes[cur.parent] : null;
    }
    return out;
  }
  /* 경로·계층 한 줄: 나라 접두사는 한 번만, 계층은 « > », 같은 단계의 형제는 « · ».
       중국 > 산시성 > 시안시
       중국 > 산시성 > 시안시 · 직할시 > 상하이시
       중국 > 산둥성 > 칭다오시 · 옌타이시
       중국 > 산시성 > 시안시 > 옌타구
       일본 > 가고시마현 > 가고시마시
     선택된 노드만 버튼(data-region-unsel = 그 노드와 하위 선택 해제), 거쳐 가는 상위 계층은 글자로만 보여 준다. */
  function regionPathHtml() {
    var t = adminTree(), all = state.region || [];
    if (!all.length) return "";
    var cc = regionCc(all[0]);
    var sel = all.filter(function (k) { return regionCc(k) === cc; });
    var cnode = t.nodes[cc];
    var countryLabel = cnode ? adminNodeName(cnode) : cc.toUpperCase();
    var root = { key: "", kids: [], map: {} };
    sel.forEach(function (key) {
      var node = root;
      regionPathChain(key, t).forEach(function (step) {
        var kid = node.map[step.key];
        if (!kid) {
          kid = { key: step.key, label: step.label, kids: [], map: {} };
          node.map[step.key] = kid;
          node.kids.push(kid);
        }
        node = kid;
      });
    });
    var SEP_GT = '<span class="fn-psep" aria-hidden="true"> &gt; </span>';
    var SEP_DOT = '<span class="fn-psep fn-pdot" aria-hidden="true"> · </span>';
    function item(key, label) {
      if (!regionHas(key)) return '<span class="fn-pitem is-ctx">' + esc(label) + "</span>";
      var tip = esc(T.admin.unsel(label));
      return '<button type="button" class="fn-pitem is-sel" data-region-unsel="' + esc(key) + '" aria-pressed="true" aria-label="' + tip + '" title="' + tip + '">' + esc(label) + "</button>";
    }
    function seg(n) {
      var head = item(n.key, n.label);
      if (!n.kids.length) return head;
      return head + SEP_GT + n.kids.map(seg).join(SEP_DOT);
    }
    /* 국가 접두사는 국가만 선택했을 때만 해제 버튼 — 하위 지역을 골랐을 때는(팝업에서 국가 배지를 거쳐 온 경우 포함)
       거쳐 가는 계층 글자로 둔다(실수로 나라 전체를 지우지 않게) */
    var head = (!root.kids.length && regionHas(cc))
      ? item(cc, countryLabel)
      : '<span class="fn-pitem is-ctx is-country">' + esc(countryLabel) + "</span>";
    /* 갈래(성·직할시 하나)씩 묶어 두어 좁은 화면에서는 « · » 자리에서 줄이 바뀐다 */
    var branches = root.kids.map(function (n, i) {
      return '<span class="fn-pbranch">' + (i ? SEP_DOT : "") + seg(n) + "</span>";
    }).join("");
    return '<span class="fn-pathline" id="regionPath">' + head +
      (root.kids.length ? SEP_GT + branches : "") + "</span>";
  }
  function paintRegionBar() {
    var bar = $("#regionbar");
    if (!bar) return;
    bar.classList.toggle("fn-has-path", regionActive());   /* 좁은 화면에서만 경로를 다음 줄 전체로 — 기본 도시 칩 줄은 그대로 */
    bar.innerHTML = regionBarHtml();
    bindRegionBar();
  }
  function bindRegionBar() {
    var ro = $("#regionOpen");
    if (ro) ro.addEventListener("click", function (e) { e.preventDefault(); adminOpenDlg(); });
    $$("#rgSwitch button[data-city]").forEach(function (b) {
      b.addEventListener("click", function (e) { e.preventDefault(); toggleCity(b.getAttribute("data-city")); });
    });
    $$(".fn-countries [data-country]").forEach(function (a) {
      a.addEventListener("click", function (e) { e.preventDefault(); switchCountry(a.getAttribute("data-country")); });
    });
  }

  /* 상단 바·팝업 목록에 쓰는 이름 — 구·현은 어느 도시 소속인지 «도시·구» 로 적는다 */
  function regionLabel(key) {
    var t = adminTree();
    if (key.indexOf("p:") === 0) {
      var p = t.places[key.slice(2)];
      var dn = t.nodes[regionPathOf(key)];
      var cn = dn && dn.parent ? t.nodes[dn.parent] : null;
      return (cn && cn.kind === "city" ? adminCityShort(cn) + "·" : "") + (p ? p.name : key);
    }
    var n = t.nodes[key];
    if (!n) return key;
    var shown = adminDisplayNode(n);
    if (shown !== n) return regionLabel(shown.key);
    if (n.kind === "district") {
      var cnode = t.nodes[n.parent];
      return (cnode && cnode.kind === "city" ? adminCityShort(cnode) + "·" : "") + (n.label || "");
    }
    if (n.kind === "city") return adminCityShort(n);
    if (n.kind === "group") return T.admin.municipalities;
    return adminNodeName(n);
  }

  /* ── 행정구역 트리 ── */
  /* v2.24.0 — 아직 안 받은 나라 데이터는 hub-meta 의 «행정구역 인덱스»로 대신한다(지역 선택 팝업의
     세계지도·전국 검색·건수가 다른 나라 청크를 기다리지 않고 그대로 동작). 실제 데이터가 도착하면
     loadCountry 가 ADMIN.tree 를 비워 다음에 전체 데이터로 다시 만든다. */
  function adminIndexDataset(cc) {
    if (ADMIN_INDEX_CACHE[cc]) return ADMIN_INDEX_CACHE[cc];
    var ix = META && META.admin && META.admin[cc];
    if (!ix) return null;
    var places = [];
    Object.keys(ix.places || {}).forEach(function (id) {
      var rec = ix.places[id];
      var r = ix.regions && ix.regions[rec[0]];
      var c = r && r.c && r.c[rec[1]];
      var dd = c && c.d && c.d[rec[2]];
      if (!r || !c || !dd) return;
      places.push({ id: id, name: rec[3] || id, admin: {
        countryCode: cc, adminType: r.t, regionKey: rec[0], region: r.l[0], regionLocal: r.l[1],
        cityKey: rec[1], city: c.l[0], cityLocal: c.l[1],
        districtKey: rec[2], district: dd[0], districtLocal: dd[1]
      } });
    });
    var cities = (ix.cities || []).map(function (x) { return { key: x[0], name: x[1] }; });
    ADMIN_INDEX_CACHE[cc] = { meta: { key: cc, name: ix.name }, cities: cities, places: places, _index: true };
    return ADMIN_INDEX_CACHE[cc];
  }
  function adminDatasets() {
    var out = [];
    ["cn", "jp", "kr"].forEach(function (k) {
      var d = (D && D.meta.key === k) ? D : kCountry(k);
      if (!d || !d.places) d = adminIndexDataset(k);
      if (d && d.places) out.push(d);
    });
    return out;
  }

  function adminBuildTree() {
    var nodes = { "": { key: "", kind: "world", level: "world", children: [], count: 0, label: T.admin.world } };
    var places = {};
    function add(parentKey, key, props) {
      var n = nodes[key];
      if (!n) {
        n = { key: key, parent: parentKey, children: [], count: 0 };
        nodes[key] = n;
        if (parentKey !== null && nodes[parentKey].children.indexOf(key) < 0) nodes[parentKey].children.push(key);
      }
      for (var k in props) if (Object.prototype.hasOwnProperty.call(props, k)) n[k] = props[k];
      return n;
    }
    adminDatasets().forEach(function (d) {
      var cc = d.meta.key;
      var cnode = add("", cc, { kind: "country", level: "country", cc: cc,
        label: d.meta.name, local: cc === "cn" ? "中国" : (cc === "kr" ? "대한민국" : "日本"), count: 0 });
      d.places.forEach(function (p) {
        var a = p.admin;
        if (!a) return;
        var rKey = cc + "/" + a.regionKey;
        var cKey = rKey + "/" + a.cityKey;
        var dKey = cKey + "/" + a.districtKey;
        var isMuni = a.adminType === "municipality";
        var rn = add(cc, rKey, { kind: isMuni ? "group" : "region", level: "region", adminType: a.adminType,
          cc: cc, regionKey: a.regionKey, label: a.region, local: a.regionLocal });
        var cn = add(rKey, cKey, { kind: "city", level: "city", cc: cc, regionKey: a.regionKey, cityKey: a.cityKey,
          label: a.city, local: a.cityLocal });
        var dn = add(cKey, dKey, { kind: "district", level: "district", cc: cc, regionKey: a.regionKey,
          cityKey: a.cityKey, districtKey: a.districtKey, label: a.district, local: a.districtLocal });
        rn.count++; cn.count++; dn.count++; cnode.count++;
        dn.places = dn.places || [];
        dn.places.push(cc + ":" + p.id);
        places[cc + ":" + p.id] = p;
      });
    });
    Object.keys(nodes).forEach(function (k) {
      nodes[k].children.sort(function (x, y) {
        return (nodes[y].count - nodes[x].count) ||
          String(nodes[x].label).localeCompare(String(nodes[y].label), LOCALE);
      });
    });
    /* 지역별 고유 색 — 형제끼리 겹치지 않게 팔레트를 차례로 나눠 준다 */
    Object.keys(nodes).forEach(function (k) {
      nodes[k].children.forEach(function (ck, i) { nodes[ck].col = ADMIN_COLS[i % ADMIN_COLS.length]; });
    });
    if (nodes["cn"]) nodes["cn"].col = "#2f7a55";
    if (nodes["jp"]) nodes["jp"].col = "#c94f38";
    if (nodes["kr"]) nodes["kr"].col = "#2f5f9e";
    nodes[""].count = nodes[""].children.reduce(function (a, k) { return a + nodes[k].count; }, 0);
    ADMIN.tree = { nodes: nodes, places: places };
    return ADMIN.tree;
  }
  function adminTree() { return ADMIN.tree || adminBuildTree(); }

  function adminNodeName(n) { return n ? (n.label || n.key || "") : ""; }
  /* 직할시 그룹처럼 자식이 하나뿐인 묶음은 그 도시 노드 자체로 다룬다 */
  function adminDisplayNode(n) {
    if (n && n.kind === "group" && n.children.length === 1) {
      var c = adminTree().nodes[n.children[0]];
      if (c) return c;
    }
    return n;
  }
  function adminCountryData(cc) { return (D && D.meta.key === cc) ? D : (kCountry(cc) || adminIndexDataset(cc)); }
  function adminCityShort(node) {
    var d = node ? adminCountryData(node.cc) : null;
    if (d && d.cities) {
      for (var i = 0; i < d.cities.length; i++) if (d.cities[i].key === node.cityKey) return d.cities[i].name;
    }
    return node ? (node.label || "") : "";
  }
  function adminLevelLabel(n) {
    var L = T.admin.level;
    if (n.kind === "group") return L.municipality;
    if (n.kind === "country") return L.country;
    if (n.kind === "region") {
      if (n.adminType === "municipality") return L.municipality;
      if (n.adminType === "prefecture") return L.prefecture;
      return L.province;
    }
    if (n.kind === "city") return n.cc === "jp" ? L.cityJp : L.city;
    if (n.kind === "district") return n.cc === "jp" ? L.districtJp : L.district;
    return L.place;
  }
  function adminCountText(n) {
    return LANG === "en" ? nf(n.count) + " " + T.admin.placesUnit : nf(n.count) + T.admin.placesUnit;
  }

  /* ── 색 · 초안(draft) 상태 ── */
  function adminColorOf(key) {
    var t = adminTree();
    var k = key.indexOf("p:") === 0 ? regionPathOf(key) : key;
    var n = t.nodes[k];
    if (!n) return ADMIN_COLS[0];
    if (n.parent && t.nodes[n.parent] && t.nodes[n.parent].kind === "group") return t.nodes[n.parent].col || ADMIN_COLS[0];
    return n.col || ADMIN_COLS[0];
  }
  function adminDraftHas(k) { return (ADMIN.draft || []).indexOf(k) >= 0; }
  /* 초안 기준 노드 상태: full(전체 선택) · part(하위 일부만 선택 = 빗금) · none(미선택) */
  function adminSubState(n) {
    var draft = ADMIN.draft || [];
    var kids = n.children || [];
    var direct = draft.indexOf(n.key) >= 0;
    if (!kids.length) {
      if (direct) return "full";
      if (n.places) {
        for (var i = 0; i < n.places.length; i++) if (draft.indexOf("p:" + n.places[i]) >= 0) return "part";
      }
      return "none";
    }
    var allFull = true, any = false;
    for (var j = 0; j < kids.length; j++) {
      var c = adminSubState(ADMIN.tree.nodes[kids[j]]);
      if (c !== "full") allFull = false;
      if (c !== "none") any = true;
    }
    if (direct) return (allFull || !any) ? "full" : "part";
    if (allFull) return "full";
    return any ? "part" : "none";
  }
  function adminNodeState(key) {
    var t = adminTree();
    var n = t.nodes[key];
    if (!n) return "none";
    return adminSubState(n);
  }
  function adminDraftDirty() {
    var a = (ADMIN.draft || []).slice().sort();
    var b = (state.region || []).slice().sort();
    if (a.length !== b.length) return true;
    for (var i = 0; i < a.length; i++) if (a[i] !== b[i]) return true;
    return false;
  }
  function adminDraftToggle(key) {
    var d = (ADMIN.draft || []).slice();
    var i = d.indexOf(key);
    if (i >= 0) { d.splice(i, 1); ADMIN.draft = d; return false; }
    /* 한 나라만 — 다른 나라를 고르면 새 초안 */
    if (d.length && regionCc(regionPathOf(key)) !== regionCc(regionPathOf(d[0]))) d = [];
    d.push(key);
    ADMIN.draft = d;
    return true;
  }
  function adminDraftRemove(key) {
    ADMIN.draft = (ADMIN.draft || []).filter(function (k) { return k !== key; });
  }

  /* ── 지도 좌표 · 확대(viewBox) ── */
  function adminLevelVb(path) {
    if (!path) return [0, -45, 360, 300];
    var L = ADMIN_GEO.levels[path];
    if (L && L.vb) return L.vb.slice();
    return [0, -45, 360, 300];
  }
  function adminFitVb(bb, factor) {
    var cx = (bb[0] + bb[2]) / 2, cy = (bb[1] + bb[3]) / 2;
    var w = Math.max((bb[2] - bb[0]) * factor, 0.02), h = Math.max((bb[3] - bb[1]) * factor, 0.02);
    var asp = 1.2;
    if (w / h < asp) w = h * asp; else h = w / asp;
    return [cx - w / 2, cy - h / 2, w, h];
  }
  function adminAnimate(from, target) {
    var svg = $("#admSvg");
    if (!svg) return;
    if (ADMIN.anim) { try { cancelAnimationFrame(ADMIN.anim); } catch (e) {} ADMIN.anim = null; }
    if (!from || !target || from.join(",") === target.join(",") || typeof requestAnimationFrame === "undefined") {
      svg.setAttribute("viewBox", target.join(" "));
      return;
    }
    var t0 = (typeof performance !== "undefined" && performance.now) ? performance.now() : Date.now();
    var dur = 420;
    svg.setAttribute("viewBox", from.join(" "));
    function step(now) {
      var k = Math.min(1, (now - t0) / dur);
      var e = 1 - Math.pow(1 - k, 3);
      var cur = [0, 1, 2, 3].map(function (i) { return Math.round((from[i] + (target[i] - from[i]) * e) * 10000) / 10000; });
      svg.setAttribute("viewBox", cur.join(" "));
      if (k < 1) ADMIN.anim = requestAnimationFrame(step);
      else { ADMIN.anim = null; svg.setAttribute("viewBox", target.join(" ")); }
    }
    ADMIN.anim = requestAnimationFrame(step);
  }

  /* ── 팝업 안 화면 조각 ── */
  function adminCrumbHtml() {
    var t = adminTree();
    var node = t.nodes[ADMIN.path || ""] || t.nodes[""];
    var chain = [], k = node.key;
    while (k) { if (t.nodes[k].kind !== "group") chain.unshift(t.nodes[k]); k = t.nodes[k].parent; }
    var html = '<button type="button" class="adcr" data-admin-jump="">' + esc(T.admin.world) + "</button>";
    chain.forEach(function (n, i) {
      html += '<span class="adsep" aria-hidden="true">›</span>';
      if (i === chain.length - 1) html += '<button type="button" class="adcr cur" data-admin-jump="' + esc(n.key) + '" aria-current="true" title="' + esc(T.admin.wholeLevel) + '">' + esc(adminNodeName(n)) + "</button>";
      else html += '<button type="button" class="adcr" data-admin-jump="' + esc(n.key) + '">' + esc(adminNodeName(n)) + "</button>";
    });
    return html;
  }

  /* 지도 위 폴리곤·마커 — 현재 단계(ADMIN.path)의 것만 그린다. viewBox 는 ADMIN.vb */
  function adminStageHtml() {
    var path = ADMIN.path || "";
    var vb = ADMIN.vb || adminLevelVb(path);
    var tile = Math.max(vb[2] / 26, 0.0015);
    var defs = "", body = "", idx = 0;
    function pattern(key, id) {
      var col = adminColorOf(key);
      defs += '<pattern id="' + id + '" width="' + (Math.round(tile * 10000) / 10000) + '" height="' + (Math.round(tile * 10000) / 10000) +
        '" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">' +
        '<rect width="' + (Math.round(tile * 10000) / 10000) + '" height="' + (Math.round(tile * 10000) / 10000) + '" fill="' + col + '" fill-opacity=".2"/>' +
        '<line x1="0" y1="0" x2="0" y2="' + (Math.round(tile * 10000) / 10000) + '" stroke="' + col + '" stroke-width="' + (Math.round(tile * 2500) / 10000) + '"/></pattern>';
    }
    function polyHtml(key, d, lx, ly, bb) {
      var id = "adph" + (idx++);
      pattern(key, id);
      return '<path class="adpoly" data-admin-node="' + esc(key) + '" data-ph="' + id + '" data-lx="' + lx + '" data-ly="' + ly +
        '" data-bb="' + bb.join(",") + '" d="' + d + '"/>';
    }
    if (path === "") {
      body += '<path class="adland" d="' + ADMIN_WORLD.land + '"/>';
      ["cn", "jp", "kr"].forEach(function (k) {
        var d = k === "cn" ? ADMIN_WORLD.china : (k === "kr" ? ADMIN_WORLD.korea : ADMIN_WORLD.japan);
        var lb = k === "cn" ? ADMIN_WORLD.cnLabel : (k === "kr" ? ADMIN_WORLD.krLabel : ADMIN_WORLD.jpLabel);
        var t = adminTree();
        var n = t.nodes[k];
        var bb = k === "cn" ? ADMIN_WORLD.cnBox : (k === "kr" ? ADMIN_WORLD.krBox : ADMIN_WORLD.jpBox);
        body += polyHtml(k, d, lb[0], lb[1], [bb[0], bb[1], bb[0] + bb[2], bb[1] + bb[3]]);
      });
    } else {
      var L = ADMIN_GEO.levels[path] || {};
      if (L.reuse) {
        var src = ADMIN_GEO.levels[L.reuse] || {};
        (src.polys || []).forEach(function (p) { body += polyHtml(L.reuse, p[1], p[2], p[3], [p[4], p[5], p[6], p[7]]); });
      } else {
        if (L.bg) body += '<path class="adbg" d="' + L.bg + '"/>';
        var polys = L.polys || [];
        if (!polys.length) {
          /* 폴리곤이 없는 단계(일본의 지구·동네) — 부모 지역 모양을 바탕으로 깔고 위치 마커를 찍는다 */
          var pl = adminParentLevel(path);
          var pit = (ADMIN_GEO.levels[pl] || {}).polys || [];
          for (var q = 0; q < pit.length; q++) if (pit[q][0] === path) { body += '<path class="adbg" d="' + pit[q][1] + '"/>'; break; }
        }
        polys.forEach(function (p) { body += polyHtml(p[0], p[1], p[2], p[3], [p[4], p[5], p[6], p[7]]); });
      }
      var marks = L.marks || [];
      var F = vb[2] * 0.029, R = vb[2] * 0.014;
      marks.forEach(function (m, mi) {
        var id = "adph" + (idx++);
        pattern(m[0], id);
        var t = adminTree();
        var n = t.nodes[m[0]];
        var label = n ? String(n.label || "") : "";
        /* 이름표가 서로 겹치지 않게 한 줄씩 위·아래로 번갈아 놓는다 */
        var ty = (mi % 2 === 0) ? (R + F * 1.1) : -(R + F * 0.3);
        body += '<g class="admark" data-admin-node="' + esc(m[0]) + '" data-ph="' + id + '" data-lx="' + m[1] + '" data-ly="' + m[2] +
          '" data-bb="' + (m[1] - 0.05).toFixed(4) + "," + (m[2] - 0.05).toFixed(4) + "," + (m[1] + 0.05).toFixed(4) + "," + (m[2] + 0.05).toFixed(4) +
          '" transform="translate(' + m[1] + ',' + m[2] + ')">' +
          '<circle class="admark-hit" r="' + (R * 2.6).toFixed(4) + '"/>' +
          '<circle class="adfill admark-dot" r="' + R.toFixed(4) + '"/>' +
          '<text y="' + ty.toFixed(4) + '" font-size="' + F.toFixed(4) + '" text-anchor="middle" stroke-width="' + (F * 0.14).toFixed(4) + '">' + esc(label) + '</text></g>';
      });
    }
    return '<div class="admap" id="admMap" data-path="' + esc(path) + '">' +
      '<svg id="admSvg" class="admapsvg" viewBox="' + vb.join(" ") + '" preserveAspectRatio="xMidYMid meet" role="img" aria-label="' + esc(T.admin.mapAria) + '">' +
      '<defs id="admDefs">' + defs + '</defs>' +
      '<rect class="adsea" x="0" y="-100" width="360" height="320"/>' +
      '<g id="admGeo">' + body + '</g></svg>' +
      '<div class="adm-zoom" role="group" aria-label="' + esc(T.admin.zoomAria) + '">' +
        '<button type="button" data-adzoom="in" aria-label="' + esc(T.admin.zoomIn) + '">＋</button>' +
        '<button type="button" data-adzoom="out" aria-label="' + esc(T.admin.zoomOut) + '">－</button></div>' +
      '<div class="adm-tip" id="admTip" hidden></div></div>';
  }

  /* 단계(level) 의 부모 단계 — levels 에 있는 가장 가까운 위 단계 */
  function adminParentLevel(path) {
    var t = adminTree();
    var n = t.nodes[path];
    if (!n) return "";
    var k = n.parent || "";
    while (k && !ADMIN_GEO.levels[k]) { var pn = t.nodes[k]; k = pn ? (pn.parent || "") : ""; }
    return k;
  }

  /* 지도 확대/축소 — ＋/－ 버튼 · 두 손가락 핀치 · 끌어서 이동 · 휠 */
  function adminZoomBy(factor, wx, wy) {
    var lv = adminLevelVb(ADMIN.path);
    var vb = (ADMIN.vb || lv).slice();
    var w = Math.max(lv[2] / 20, Math.min(lv[2], vb[2] * factor));
    if (w === vb[2]) return;
    var k = w / vb[2];
    var cx = (wx != null) ? wx : vb[0] + vb[2] / 2;
    var cy = (wy != null) ? wy : vb[1] + vb[3] / 2;
    ADMIN.vb = [cx - (cx - vb[0]) * k, cy - (cy - vb[1]) * k, w, w / 1.2];
    var svg = $("#admSvg");
    if (svg) svg.setAttribute("viewBox", ADMIN.vb.map(function (v) { return Math.round(v * 10000) / 10000; }).join(" "));
  }
  function adminBindMap() {
    var svg = $("#admSvg");
    if (!svg || svg.getAttribute("data-mapbound")) return;
    svg.setAttribute("data-mapbound", "1");
    var ptrs = {}, start = null, moved = false;
    function worldOf(cx, cy) {
      var r = svg.getBoundingClientRect(), vb = ADMIN.vb || adminLevelVb(ADMIN.path);
      return [vb[0] + (cx - r.left) / r.width * vb[2], vb[1] + (cy - r.top) / r.height * vb[3]];
    }
    svg.addEventListener("pointerdown", function (e) {
      if (e.button && e.button !== 0) return;
      ptrs[e.pointerId] = { x: e.clientX, y: e.clientY };
      moved = false;
      var ids = Object.keys(ptrs);
      if (ids.length === 1) {
        start = { vb: (ADMIN.vb || []).slice(), cx: e.clientX, cy: e.clientY };
      } else if (ids.length === 2) {
        var a = ptrs[ids[0]], b = ptrs[ids[1]];
        start = { vb: (ADMIN.vb || []).slice(), d: Math.hypot(a.x - b.x, a.y - b.y) || 1,
                  wx: worldOf((a.x + b.x) / 2, (a.y + b.y) / 2)[0], wy: worldOf((a.x + b.x) / 2, (a.y + b.y) / 2)[1] };
      }
    });
    svg.addEventListener("pointermove", function (e) {
      if (!ptrs[e.pointerId] || !start) return;
      ptrs[e.pointerId] = { x: e.clientX, y: e.clientY };
      var ids = Object.keys(ptrs);
      if (ids.length >= 2) {
        var a = ptrs[ids[0]], b = ptrs[ids[1]];
        var d = Math.hypot(a.x - b.x, a.y - b.y) || 1;
        var lv = adminLevelVb(ADMIN.path);
        var w = Math.max(lv[2] / 20, Math.min(lv[2], start.vb[2] * (start.d / d)));
        var k = w / start.vb[2];
        ADMIN.vb = [start.wx - (start.wx - start.vb[0]) * k, start.wy - (start.wy - start.vb[1]) * k, w, w / 1.2];
        svg.setAttribute("viewBox", ADMIN.vb.map(function (v) { return Math.round(v * 10000) / 10000; }).join(" "));
        moved = true;
      } else {
        var dx = e.clientX - start.cx, dy = e.clientY - start.cy;
        if (!moved && Math.hypot(dx, dy) < 8) return;
        moved = true;
        var r = svg.getBoundingClientRect(), vb = ADMIN.vb;
        var sx = vb[2] / r.width, sy = vb[3] / r.height;
        ADMIN.vb = [start.vb[0] - dx * sx, start.vb[1] - dy * sy, start.vb[2], start.vb[3]];
        svg.setAttribute("viewBox", ADMIN.vb.map(function (v) { return Math.round(v * 10000) / 10000; }).join(" "));
      }
    });
    function up(e) {
      delete ptrs[e.pointerId];
      if (moved) {
        moved = false;
        ADMIN.dragged = true;
        start = null; ptrs = {};
        setTimeout(function () { ADMIN.dragged = false; }, 120);
      }
      if (!Object.keys(ptrs).length) start = null;
    }
    svg.addEventListener("pointerup", up);
    svg.addEventListener("pointercancel", up);
    svg.addEventListener("wheel", function (e) {
      if (!ADMIN.vb) return;
      e.preventDefault();
      var w = worldOf(e.clientX, e.clientY);
      adminZoomBy(e.deltaY < 0 ? 0.82 : 1.22, w[0], w[1]);
    }, { passive: false });
  }

  function adminPaintStates() {
    $$("#admGeo [data-admin-node]").forEach(function (el) {
      var key = el.getAttribute("data-admin-node");
      var s = adminNodeState(key);
      el.classList.remove("s-none", "s-part", "s-full");
      el.classList.add("s-" + s);
      if (ADMIN.focusKey === key) el.classList.add("focus"); else el.classList.remove("focus");
      var fillEl = el.classList.contains("admark") ? el.querySelector(".adfill") : el;
      if (fillEl) fillEl.setAttribute("fill", s === "part" ? "url(#" + el.getAttribute("data-ph") + ")" : adminColorOf(key));
    });
  }

  /* 하단 «선택한 지역» 목록 — 초안을 계층(국가→성→시→구) · 가나다 순으로 정렬 */
  function adminLevelRank(n) {
    if (n.kind === "country") return 0;
    if (n.kind === "region" || n.kind === "group") return 1;
    if (n.kind === "city") return 2;
    if (n.kind === "district") return 3;
    return 4;
  }
  function adminDraftNodes() {
    var t = adminTree(), out = [], seen = {};
    (ADMIN.draft || []).forEach(function (k) {
      if (seen[k]) return; seen[k] = 1;
      var path = regionPathOf(k);
      var n = t.nodes[path] || null;
      out.push({ key: k, node: n, label: regionLabel(k), local: n ? (n.local || "") : "" });
    });
    out.sort(function (a, b) {
      var ra = a.node ? adminLevelRank(a.node) : 4, rb = b.node ? adminLevelRank(b.node) : 4;
      if (ra !== rb) return ra - rb;
      var c = String(a.label || "").localeCompare(String(b.label || ""), LOCALE);
      if (c) return c;
      return a.key < b.key ? -1 : a.key > b.key ? 1 : 0;
    });
    return out;
  }
  function adminPartialNodes() {
    var t = adminTree(), out = [];
    Object.keys(t.nodes).forEach(function (k) {
      if (!k) return;
      var n = t.nodes[k];
      if (n.kind === "world" || n.kind === "group") return;
      if (adminSubState(n) === "part") out.push(n);
    });
    return out;
  }
  /* 가장 안쪽의 «일부 선택» 지역만 — 예: 황푸구만 골랐으면 «상하이시 ▸ 황푸구» */
  function adminPartialTop() {
    var all = adminPartialNodes();
    return all.filter(function (n) {
      return !all.some(function (o) { return o.key !== n.key && o.key.indexOf(n.key + "/") === 0; });
    }).sort(function (a, b) {
      var da = a.key.split("/").length - b.key.split("/").length;
      if (da) return da;
      return String(a.label || "").localeCompare(String(b.label || ""), LOCALE);
    });
  }
  function adminSelHtml() {
    var list = adminDraftNodes();
    var html = '<div class="adselbox" id="admSel">' +
      '<div class="adselhead"><span class="adselh">' + esc(T.admin.selected) + '</span>' +
      '<span class="badge">' + list.length + '</span>' +
      (list.length ? '<button type="button" class="btn sm adclr" data-region-clear="1">' + esc(T.admin.clearSel) + '</button>' : '') +
      '</div>';
    if (!list.length) {
      html += '<p class="tiny adselnone">' + esc(T.admin.noSelection) + '</p>';
    } else {
      html += '<div class="adsellist">' + list.map(function (it) {
        var nn = it.node && it.node.kind === "group" ? adminDisplayNode(it.node) : it.node;
        var kicker = nn ? adminLevelLabel(nn) : "";
        return '<div class="adselrow" data-adsel="' + esc(it.key) + '">' +
          '<button type="button" class="adselname" data-admin-focus="' + esc(it.key) + '">' +
            (kicker ? '<span class="adkicker">' + esc(kicker) + '</span>' : '') +
            '<b>' + esc(it.label) + '</b>' + (it.local ? '<small>' + esc(it.local) + '</small>' : '') +
          '</button>' +
          '<button type="button" class="adselx" data-draft-remove="' + esc(it.key) + '" aria-label="' + esc(T.admin.unsel(it.label)) + '">×</button>' +
        '</div>';
      }).join("") + '</div>';
    }
    var parts = adminPartialTop();
    if (parts.length) {
      html += '<div class="adparts">' + parts.map(function (n) {
        var subs = [], seen = {};
        (ADMIN.draft || []).forEach(function (k) {
          if (seen[k]) return;
          if (regionPathOf(k).indexOf(n.key + "/") === 0) { seen[k] = 1; subs.push(k); }
        });
        return '<div class="adpart" data-adpart="' + esc(n.key) + '">' +
          '<button type="button" class="adpart-h" data-admin-focus="' + esc(n.key) + '">' +
            '<i class="adpart-sw" style="background:' + adminColorOf(n.key) + '" aria-hidden="true"></i>' +
            '<b>' + esc(regionLabel(n.key)) + '</b><small>' + esc(T.admin.partial) + '</small></button>' +
          '<div class="adpart-subs">' + subs.map(function (k) {
            return '<button type="button" class="adsub" data-admin-focus="' + esc(k) + '">' + esc(regionLabel(k)) + '</button>';
          }).join("") + '</div></div>';
      }).join("") + '</div>';
    }
    html += '</div>';
    return html;
  }

  /* 검색 — 지역만(장소 제외). 입력이 없으면 이 단계에서 고를 수 있는 지역 목록 */
  function adminLevelChildren(node) {
    var t = adminTree(), out = [];
    (node.children || []).forEach(function (k) {
      var n = t.nodes[k];
      if (!n) return;
      var d = adminDisplayNode(n);
      if (out.some(function (x) { return x.key === d.key; })) return;
      out.push(d);
    });
    return out;
  }
  function adminSearchRows(nodes) {
    return nodes.map(function (n) {
      var sel = adminDraftHas(n.key);
      return '<button type="button" class="adresrow' + (sel ? " sel" : "") + '" data-admin-add="' + esc(n.key) + '" aria-pressed="' + (sel ? "true" : "false") + '">' +
        '<span class="adkicker">' + esc(adminLevelLabel(n)) + '</span>' +
        '<b>' + esc(n.label || n.key) + '</b>' +
        '<small>' + esc(n.local || "") + '</small>' +
        '<span class="adcount">' + esc(adminCountText(n)) + '</span>' +
        '<span class="adchk" aria-hidden="true">' + (sel ? "✓" : "+") + '</span></button>';
    }).join("");
  }
  function adminSearchHtml() {
    var q = (ADMIN.q || "").trim().toLowerCase();
    var t = adminTree();
    if (!q) {
      if (ADMIN.drop !== "level") return "";
      var cur = t.nodes[ADMIN.path || ""] || t.nodes[""];
      var kids = adminLevelChildren(cur);
      return '<p class="adrhead">' + esc(T.admin.levelList) + ' <span class="badge">' + kids.length + '</span></p>' +
        '<div class="adrlist">' + adminSearchRows(kids) + '</div>';
    }
    var words = q.split(/\s+/).filter(Boolean);
    var hit = function (hay) {
      hay = String(hay || "").toLowerCase();
      return words.every(function (w) { return hay.indexOf(w) >= 0; });
    };
    var nodes = [], seen = {};
    Object.keys(t.nodes).forEach(function (k) {
      var n = t.nodes[k];
      if (!k || n.kind === "world" || n.kind === "group") return;
      var dn = adminDisplayNode(n);
      if (seen[dn.key]) return;
      if (hit([dn.label, dn.local, adminLevelLabel(dn)].join(" "))) { seen[dn.key] = 1; nodes.push(dn); }
    });
    nodes.sort(function (a, b) {
      var ap = String(a.label || "").toLowerCase().indexOf(words[0]) === 0 ? 0 : 1;
      var bp = String(b.label || "").toLowerCase().indexOf(words[0]) === 0 ? 0 : 1;
      if (ap !== bp) return ap - bp;
      return (b.count - a.count) || String(a.label).localeCompare(String(b.label), LOCALE);
    });
    if (!nodes.length) return '<p class="tiny adnone">' + esc(T.admin.noHit) + '</p>';
    return '<p class="adrhead">' + esc(T.admin.hitRegions) + ' <span class="badge">' + nodes.length + '</span></p>' +
      '<div class="adrlist">' + adminSearchRows(nodes.slice(0, 12)) + '</div>';
  }
  function paintAdminRes() {
    var res = $("#admRes");
    if (!res) return;
    var rh = adminSearchHtml();
    res.innerHTML = rh;
    res.hidden = !rh;
  }
  function paintAdminCountries() {
    $$("#admCountries [data-country-pick]").forEach(function (b) {
      var k = b.getAttribute("data-country-pick");
      var on = adminDraftHas(k), part = adminNodeState(k) === "part";
      b.classList.toggle("on", on);
      b.classList.toggle("part", !on && part);
      b.setAttribute("aria-pressed", on ? "true" : "false");
    });
  }

  function adminBrowserHtml() {
    return '<div class="adwrap" id="admWrap">' +
      '<div class="adcrumb" id="admCrumb" aria-label="' + esc(T.admin.crumbAria) + '"></div>' +
      '<div class="adsearchwrap" id="admSearchWrap">' +
      '<div class="adsearch" id="admSearch"><span class="mag" aria-hidden="true">⌕</span>' +
        '<input type="search" id="admQ" data-adq="1" autocomplete="off" placeholder="' + esc(T.admin.searchPh) + '" aria-label="' + esc(T.admin.searchAria) + '">' +
        '<button type="button" class="adx" data-adqclear="1" aria-label="' + esc(T.admin.clear) + '">✕</button></div>' +
      '<div class="adres" id="admRes" hidden></div></div>' +
      '<div class="adstage" id="admStage"></div>' +
      '<div id="admSel"></div>' +
      '</div>';
  }

  function adminSearchPh() {
    var cc = (ADMIN.path || "").split("/")[0] || (D && D.meta && D.meta.key) || "cn";
    if (cc === "kr") return LANG === "en" ? "Search province, city or district (e.g. Seoul, Haeundae, Jeju)" : "시·도·시·군·구 검색 (예: 서울, 해운대, 제주)";
    if (cc === "jp") return LANG === "en" ? "Search prefecture, city or ward (e.g. Kagoshima, Shibuya)" : "현·시·구·정촌 검색 (예: 가고시마, 시부야)";
    return T.admin.searchPh;
  }

  function paintAdmin(forceStage) {
    var cr = $("#admCrumb");
    if (!cr) return;
    cr.innerHTML = adminCrumbHtml();
    var st = $("#admStage");
    if (st) {
      var cur = st.querySelector("#admMap");
      var want = ADMIN.path || "";
      if (forceStage || !cur || cur.getAttribute("data-path") !== want) {
        if (!ADMIN.vb) ADMIN.vb = adminLevelVb(want);
        st.innerHTML = adminStageHtml();
        adminBindMap();
      }
      adminPaintStates();
    }
    var sel = $("#admSel");
    if (sel) sel.innerHTML = adminSelHtml();
    paintAdminCountries();
    paintAdminRes();
    var inp = $("#admQ");
    if (inp) {
      if (inp.value !== (ADMIN.q || "")) inp.value = ADMIN.q || "";
      inp.setAttribute("placeholder", adminSearchPh());
    }
  }

  /* 지도 위 이름 툴팁 */
  function adminTipText(key) {
    var t = adminTree();
    var n = t.nodes[key];
    if (!n) return "";
    var nn = n.kind === "group" ? adminDisplayNode(n) : n;
    var txt = adminLevelLabel(nn) + " · " + adminNodeName(nn) + " · " + adminCountText(nn);
    if (adminNodeState(key) === "part") {
      var subs = [], seen = {};
      (ADMIN.draft || []).forEach(function (k) {
        if (seen[k]) return;
        if (regionPathOf(k).indexOf(key + "/") === 0) { seen[k] = 1; subs.push(regionLabel(k)); }
      });
      if (subs.length) txt += " — " + subs.slice(0, 5).join(", ") + (subs.length > 5 ? " …" : "");
    }
    return txt;
  }
  function adminShowTipFor(key) {
    var tip = $("#admTip"), svg = $("#admSvg"), map = $("#admMap");
    if (!tip || !svg || !map) return;
    var el = svg.querySelector('[data-admin-node="' + key + '"]');
    if (!el) { tip.hidden = true; return; }
    var lx = parseFloat(el.getAttribute("data-lx")), ly = parseFloat(el.getAttribute("data-ly"));
    var mr = map.getBoundingClientRect();
    var left = mr.width / 2, top = 12;
    try {
      var ctm = svg.getScreenCTM();
      if (ctm) {
        var pt = svg.createSVGPoint(); pt.x = lx; pt.y = ly;
        var sp = pt.matrixTransform(ctm);
        left = sp.x - mr.left; top = sp.y - mr.top;
      }
    } catch (e) {}
    tip.textContent = adminTipText(key);
    tip.hidden = false;
    var tw = tip.offsetWidth || 0, th = tip.offsetHeight || 0;
    var x = Math.max(4, Math.min(Math.max(4, mr.width - tw - 4), left - tw / 2));
    var y = top - th - 8;
    if (y < 4) y = Math.min(Math.max(4, mr.height - th - 4), top + 14);
    tip.style.left = x + "px"; tip.style.top = y + "px";
    ADMIN.hoverKey = key;
  }
  function adminHideTip() {
    var tip = $("#admTip");
    if (tip) tip.hidden = true;
    ADMIN.hoverKey = "";
    ADMIN.hoverKey = "";
  }

  /* ── 팝업 열기 / 닫기 / 이동 ── */
  function adminInitialPath() {
    var sel = state.region || [];
    if (!sel.length) return "cn";              /* 빈 값 기본값 = 중국 */
    var best = "", depth = -1;
    sel.forEach(function (k) {
      var p = regionPathOf(k).split("/");
      if (p.length > depth) { depth = p.length; best = k; }
    });
    var lvl = regionPathOf(best).split("/").slice(0, -1).join("/");
    while (lvl && !ADMIN_GEO.levels[lvl]) lvl = lvl.split("/").slice(0, -1).join("/");
    return lvl;
  }
  function adminOpenDlg() {
    var d = $("#adminDlg");
    if (!d) return;
    ADMIN.draft = (state.region || []).slice();
    ADMIN.q = "";
    ADMIN.drop = "";
    ADMIN.focusKey = "";
    ADMIN.hoverKey = "";
    ADMIN.lastClick = null;
    ADMIN.confirm = null;
    adminConfirmHide();
    ADMIN.path = adminInitialPath();
    ADMIN.vb = adminLevelVb(ADMIN.path);
    paintAdmin(true);
    if (typeof d.showModal === "function") { if (!d.open) d.showModal(); }
    else d.setAttribute("open", "");
    resetDlgScrollNow(d);
    ADMIN.open = true;
    var inp = $("#admQ"); if (inp) inp.value = "";
  }
  function adminCloseNow() {
    ADMIN.open = false;
    adminConfirmHide();
    ADMIN.drop = "";
    if (ADMIN.anim) { try { cancelAnimationFrame(ADMIN.anim); } catch (e) {} ADMIN.anim = null; }
    var d = $("#adminDlg");
    if (d && d.open) { if (typeof d.close === "function") { try { d.close(); } catch (e) { d.removeAttribute("open"); } } else d.removeAttribute("open"); }
  }
  function adminCloseDlg() { adminCloseNow(); }

  function adminGo(key, animate) {
    var t = adminTree();
    var n = t.nodes[key || ""] || t.nodes[""];
    var prev = ADMIN.vb ? ADMIN.vb.slice() : null;
    ADMIN.path = n.key;
    ADMIN.q = "";
    ADMIN.drop = "";
    ADMIN.focusKey = "";
    var inp = $("#admQ");
    if (inp) inp.value = "";
    ADMIN.vb = adminLevelVb(ADMIN.path);
    ADMIN.vbPrev = prev;
    paintAdmin(true);
    adminHideTip();
    if (animate && prev) adminAnimate(prev, ADMIN.vb);
    else { var svg = $("#admSvg"); if (svg) svg.setAttribute("viewBox", ADMIN.vb.join(" ")); }
  }
  function adminDrillNow(key) {
    var t = adminTree();
    var n = t.nodes[key];
    if (!n) return;
    adminGo(adminDisplayNode(n).key, true);
  }
  function adminTryDrill(key) {
    var t = adminTree();
    var n = t.nodes[key];
    if (!n) return;
    var dn = adminDisplayNode(n);
    if (!dn.children || !dn.children.length) return;      /* 최하위 지역 — 더 들어갈 곳이 없다 */
    if (adminDraftDirty() || (ADMIN.draft || []).length > 1) { adminAsk("drill", dn.key); return; }
    adminDrillNow(dn.key);
  }

  /* ── 저장 · 미저장 확인 ── */
  function adminApplyDraft() {
    regionCommit((ADMIN.draft || []).slice());
    ADMIN.draft = (state.region || []).slice();
  }
  function adminSaveAndClose() {
    adminApplyDraft();
    adminCloseNow();
  }
  function adminResetDraft() {
    ADMIN.draft = [];
    ADMIN.q = "";
    ADMIN.drop = "";
    ADMIN.focusKey = "";
    var inp = $("#admQ"); if (inp) inp.value = "";
    paintAdmin();
  }
  function adminConfirmHtml() {
    var c = ADMIN.confirm || {};
    var A = T.admin.confirm;
    var drill = c.kind === "drill";
    return '<div class="adconf-card" role="alertdialog" aria-modal="true" aria-labelledby="admConfMsg">' +
      '<p class="adconf-t" id="admConfMsg">' + esc(A.title) + '</p>' +
      '<p class="tiny adconf-s">' + esc(drill ? A.drillSub : A.closeSub) + '</p>' +
      '<div class="adconf-btns">' +
        '<button type="button" class="btn primary" id="admConfSave" data-adconf="save">' + esc(drill ? A.saveMove : A.saveClose) + '</button>' +
        '<button type="button" class="btn" id="admConfDiscard" data-adconf="discard">' + esc(drill ? A.discardMove : A.discardClose) + '</button>' +
        '<button type="button" class="btn" id="admConfCancel" data-adconf="cancel">' + esc(drill ? A.cancel : A.keep) + '</button>' +
      '</div></div>';
  }
  function adminAsk(kind, key) {
    ADMIN.confirm = { kind: kind, key: key || "" };
    var c = $("#admConfirm");
    if (!c) return;
    c.innerHTML = adminConfirmHtml();
    c.hidden = false;
  }
  function adminConfirmHide() {
    ADMIN.confirm = null;
    var c = $("#admConfirm");
    if (c) { c.hidden = true; c.innerHTML = ""; }
  }
  function adminRequestClose() {
    if (adminDraftDirty()) { adminAsk("close"); return; }
    adminCloseNow();
  }
  function adminConfirmAct(act) {
    var c = ADMIN.confirm;
    if (!c) return;
    var kind = c.kind, key = c.key;
    adminConfirmHide();
    if (kind === "drill") {
      if (act === "save") { adminApplyDraft(); adminDrillNow(key); }
      else if (act === "discard") { adminDrillNow(key); }
      return;
    }
    if (kind === "close") {
      if (act === "save") adminSaveAndClose();
      else if (act === "discard") { ADMIN.draft = (state.region || []).slice(); adminCloseNow(); }
    }
  }

  /* ── 목록·검색에서 고른 지역을 지도에서 강조/이동 ── */
  function adminFindGeomEl(key) {
    var svg = $("#admSvg");
    return svg ? svg.querySelector('[data-admin-node="' + key + '"]') : null;
  }
  function adminParentLevelOf(key) {
    var t = adminTree();
    var n = t.nodes[regionPathOf(key)];
    if (!n) return "";
    var k = n.parent || "";
    while (k && !ADMIN_GEO.levels[k]) { var pn = t.nodes[k]; k = pn ? (pn.parent || "") : ""; }
    return k;
  }
  function adminZoomToEl(el) {
    if (!el) return;
    var bb = (el.getAttribute("data-bb") || "").split(",").map(Number);
    if (bb.length !== 4 || !isFinite(bb[0])) return;
    var from = ADMIN.vb ? ADMIN.vb.slice() : null;
    var target = adminFitVb(bb, 1.9);
    ADMIN.vb = target;
    adminPaintStates();
    if (from) adminAnimate(from, target);
    else { var svg = $("#admSvg"); if (svg) svg.setAttribute("viewBox", target.join(" ")); }
  }
  /* 목록에서 이름 클릭 = 지도에서 그 지역을 즉시 강조·이동 */
  function adminFocusRegion(key) {
    var t = adminTree();
    var path = regionPathOf(key);
    if (!t.nodes[path]) return;
    var el = adminFindGeomEl(path);
    if (!el) {
      var lvl = adminParentLevelOf(path);
      var from = ADMIN.vb ? ADMIN.vb.slice() : null;
      ADMIN.path = lvl;
      ADMIN.q = ""; ADMIN.drop = "";
      var inp = $("#admQ"); if (inp) inp.value = "";
      ADMIN.vb = adminLevelVb(lvl);
      paintAdmin(true);
      adminHideTip();
      el = adminFindGeomEl(path);
      if (el && from) adminAnimate(from, ADMIN.vb);
    }
    ADMIN.focusKey = path;
    adminPaintStates();
    if (el) {
      adminZoomToEl(el);
      adminShowTipFor(path);
    }
  }
  /* 검색·빈칸 목록에서 고른 지역 — 초안에 넣고 지도에 보이게(현재 단계면 강조만) */
  function adminHighlightRegion(key) {
    var path = regionPathOf(key);
    var el = adminFindGeomEl(path);
    if (el) {
      ADMIN.focusKey = path;
      paintAdmin();                 /* 하단 선택 목록·국가 배지도 함께 갱신 */
      adminZoomToEl(el);
      adminShowTipFor(path);
    } else {
      adminFocusRegion(key);
    }
  }
  function adminListPick(key) {
    var was = adminDraftHas(key);
    adminDraftToggle(key);
    ADMIN.q = ""; ADMIN.drop = "";
    var inp = $("#admQ"); if (inp) inp.value = "";
    if (!was) adminHighlightRegion(key);
    else paintAdmin();
  }

  /* 지역 필터가 걸려 있을 때만 장소 목록 위에 얇게 한 줄 — «지역 가이드 N편 ▸» (기본 접힘) */
  function regionGuideList() {
    var sel = state.region || [];
    if (!sel.length) return [];
    var keys = sel.map(regionPathOf);
    var out = [], seen = {};
    (D.guides || []).forEach(function (g) {
      if (g.scope !== "region" || !g.regionKeys || seen[g.id]) return;
      var hit = false;
      g.regionKeys.forEach(function (rk) {
        if (!rk || hit) return;
        for (var i = 0; i < keys.length; i++) {
          var sk = keys[i];
          if (rk === sk || rk.indexOf(sk + "/") === 0 || sk.indexOf(rk + "/") === 0) { hit = true; break; }
        }
      });
      if (hit) { seen[g.id] = 1; out.push(g); }
    });
    return out;
  }
  function paintRegionGuide() {
    var host = $("#regionGuide");
    if (!host) return;
    var list = regionActive() ? regionGuideList() : [];
    if (!list.length) { host.innerHTML = ""; host.hidden = true; return; }
    host.hidden = false;
    var open = !!REGION.guideOpen;
    var html = '<button type="button" class="rgchip" data-rg-toggle="1" aria-expanded="' + (open ? "true" : "false") + '">' +
      '<span class="rgi" aria-hidden="true">📚</span>' + esc(T.admin.guides.chip(list.length)) +
      ' <span class="rgcaret" aria-hidden="true">' + (open ? "▾" : "▸") + "</span></button>";
    if (open) {
      html += '<div class="rgrow" role="list">' + list.map(function (g) {
        return '<a class="adgcard" href="' + esc(g.page) + '">' +
          '<span class="adgk">' + esc(g.cat || "") + '</span>' +
          '<span class="adgt">' + esc(g.title) + '</span>' +
          '<span class="adgs">' + esc(g.summary || "") + '</span>' +
          '<span class="adga" aria-hidden="true">→</span></a>';
      }).join("") + "</div>";
    }
    host.innerHTML = html;
  }

  function adminClick(e) {
    var tg = e.target;
    if (!tg || !tg.closest) return false;
    if (ADMIN.dragged) { ADMIN.dragged = false; return true; }     /* 지도를 끌어서 옮긴 뒤의 클릭은 무시 */
    var el = tg.closest("[data-region-unsel],[data-region-exact],[data-region-clear],[data-admin-node],[data-admin-add],[data-admin-jump],[data-draft-remove],[data-admin-focus],[data-adconf],[data-country-pick],[data-adqclear],[data-admin-save],[data-admin-close],[data-adzoom]");
    if (!el) return false;
    if (e.preventDefault) e.preventDefault();
    if (ADMIN.drop && !(tg.closest("#admSearchWrap"))) ADMIN.drop = "";
    if (el.hasAttribute("data-adzoom")) { adminZoomBy(el.getAttribute("data-adzoom") === "in" ? 0.62 : 1 / 0.62); return true; }
    if (el.hasAttribute("data-adconf")) { adminConfirmAct(el.getAttribute("data-adconf")); return true; }
    if (el.hasAttribute("data-admin-save")) { adminSaveAndClose(); return true; }
    if (el.hasAttribute("data-admin-close")) { adminRequestClose(); return true; }
    if (el.hasAttribute("data-country-pick")) {
      /* 헤더 국가 배지 = 그 나라 전체 선택(초안) — 다른 나라가 선택돼 있으면 그 나라로 갈아탄다 */
      var ck = el.getAttribute("data-country-pick");
      if (adminDraftHas(ck)) { adminDraftRemove(ck); paintAdmin(); return true; }
      ADMIN.draft = [ck];
      if ((ADMIN.path || "").slice(0, 2) === ck) {
        ADMIN.focusKey = ck;
        paintAdmin();
        var cel = adminFindGeomEl(ck);
        if (cel) adminShowTipFor(ck);
      } else {
        ADMIN.focusKey = "";
        adminGo(ck, true);
      }
      return true;
    }
    if (el.hasAttribute("data-region-unsel")) { regionRemoveSubtree(el.getAttribute("data-region-unsel")); return true; }
    if (el.hasAttribute("data-region-exact")) { regionRemoveExact(el.getAttribute("data-region-exact")); return true; }
    if (el.hasAttribute("data-region-clear")) {
      if (el.closest("#adminDlg")) { ADMIN.draft = []; ADMIN.focusKey = ""; paintAdmin(); }
      else regionCommit([]);
      return true;
    }
    if (el.hasAttribute("data-adqclear")) {
      ADMIN.q = "";
      var in0 = $("#admQ");
      if (in0) { in0.value = ""; in0.focus(); }
      ADMIN.drop = "level";
      paintAdminRes();
      return true;
    }
    if (el.hasAttribute("data-draft-remove")) {
      adminDraftRemove(el.getAttribute("data-draft-remove"));
      ADMIN.focusKey = "";
      paintAdmin();
      return true;
    }
    if (el.hasAttribute("data-admin-focus")) { adminFocusRegion(el.getAttribute("data-admin-focus")); return true; }
    if (el.hasAttribute("data-admin-add")) { adminListPick(el.getAttribute("data-admin-add")); return true; }
    if (el.hasAttribute("data-admin-jump")) { adminGo(el.getAttribute("data-admin-jump"), true); return true; }
    /* 지도 위 폴리곤·마커 */
    var key = el.getAttribute("data-admin-node");
    if (!key) return false;
    var now = (new Date()).getTime();
    if (now < ADMIN.suppress) return true;
    if (!ADMIN.path) {
      /* 세계지도 — 국가 클릭 = 즉시 그 나라 안으로 확대 이동 */
      ADMIN.suppress = now + 200;
      adminGo(key, true);
      return true;
    }
    var lc = ADMIN.lastClick;
    if (lc && lc.key === key && (now - lc.t) <= 320) {
      /* 두 번 = 하위로 확대 (첫 클릭의 선택/해제는 되돌린다) */
      ADMIN.lastClick = null;
      ADMIN.suppress = now + 320;
      if (ADMIN.timer) { clearTimeout(ADMIN.timer); ADMIN.timer = null; }
      adminDraftToggle(key);          /* 첫 클릭의 선택/해제를 되돌린다 */
      ADMIN.focusKey = "";
      paintAdmin();
      adminTryDrill(key);
      return true;
    }
    var toggled = adminDraftToggle(key);
    ADMIN.focusKey = key;
    ADMIN.lastClick = { key: key, t: now, toggled: toggled };
    paintAdmin();
    adminShowTipFor(key);
    return true;
  }

  /* ---------------------------------------------------------------- tabs / events */
  function goTab(n, push) {
    n = Math.max(1, Math.min(6, n | 0));
    /* 다른 탭으로 옮기면 지역 선택 팝업만 닫는다 — 고른 지역과 상단 바 칩은 그대로 남는다 */
    if (push !== false) {
      if (ADMIN.timer) { clearTimeout(ADMIN.timer); ADMIN.timer = null; }
      ADMIN.lastClick = null;
      adminCloseDlg();
      paintRegionBar();          /* 탭을 옮기면 취소된 지역 칩이 상단 바에 남지 않게 다시 그린다 */
    }
    $$(".tab").forEach(function (t, i) {
      t.setAttribute("aria-selected", i === n - 1 ? "true" : "false");
      t.setAttribute("tabindex", i === n - 1 ? "0" : "-1");
    });
    $$(".panel").forEach(function (p, i) { p.classList.toggle("on", i === n - 1); });
    state.tab = n; lsSet("tab", String(n));
    if (push !== false) {
      try {
        var u = new URL(location.href);
        u.searchParams.set("t", String(n));
        u.searchParams.set("v", "2");     /* the tab order changed on 2026-12-13; v=2 says so */
        u.searchParams.set("r", state.cities.join(","));
        history.replaceState(null, "", u.toString());
      } catch (e) { /* the app frame has no address bar to update */ }
    }
    window.scrollTo({ top: 0, behavior: "smooth" });
    /* the map is measured when it is on screen: a panel that was hidden has no size */
    if (n === 6) setTimeout(function () { renderMap(); }, 0);
  }
  function bindShell() {
    var search = $("#search");
    if (search) {
      search.value = state.q || "";
      search.addEventListener("input", function () {
        var v = this.value.trim();
        /* 장소검색 칩으로 연 팝업 — 입력은 초안이고 「확인」을 눌러야 적용된다 */
        if (SEARCH.mode === "scope" && $("#qPanel") && !$("#qPanel").hidden) { paintDraftHint(); return; }
        /* 보통 팝업 — 입력하는 동안 바로 미리 보기 (저장은 「확인」 때) */
        state.q = v;
        var sc = v ? "search" : "all";
        if (state.qScope !== sc) state.qScope = sc;
        paintSearch(); paintQScope(); renderSpots(); renderMap(true); paintDraftHint();
      });
      search.addEventListener("keydown", function (e) {
        if (e.key === "Enter") { e.preventDefault(); applySearch(); }
      });
    }
    var sc = $("#searchClear");
    if (sc) sc.addEventListener("click", function () {
      var p = $("#qPanel");
      if (p && !p.hidden && SEARCH.mode === "scope") {
        /* 수정 중인 초안 지우기 — 적용 중인 검색어는 그대로 */
        if ($("#search")) { $("#search").value = ""; $("#search").focus(); }
        paintDraftHint();
        return;
      }
      state.q = ""; if ($("#search")) $("#search").value = "";
      state.qScope = "all";
      paintSearch(); paintQScope(); renderSpots(); renderMap(true); paintDraftHint();
      if ($("#search")) $("#search").focus();
    });
    var fabS = $("#fabSearch");
    if (fabS) fabS.addEventListener("click", function () {
      var p = $("#qPanel");
      if (p && !p.hidden) cancelSearch(); else toggleSearch(true, { mode: "live" });
    });
    var qc = $("#qClose"); if (qc) qc.addEventListener("click", function () { cancelSearch(); });
    var qa = $("#qApply"); if (qa) qa.addEventListener("click", function () { applySearch(); });
    var qg = $("#qGo"); if (qg) qg.addEventListener("click", function () {
      /* 「04 탭에서 N곳 보기」는 그 검색어로 좁힌 결과를 바로 보여 준다 */
      if ((state.q || "").trim()) {
        state.qScope = "search"; lsSet("q", state.q); lsSet("qScope", "search");
        paintQScope(); renderSpots(); renderMap(true);
      }
      SEARCH.baseQ = state.q || ""; SEARCH.baseScope = state.qScope;
      toggleSearch(false); goTab(4);
    });
    var reset = $("#ckReset");
    if (reset) reset.addEventListener("click", function () {
      if (reset.getAttribute("data-armed") === "1") {
        state.ck = {}; lsSet("ck", "{}"); renderCheck();
        reset.removeAttribute("data-armed"); reset.textContent = T.check.reset;
        return;
      }
      reset.setAttribute("data-armed", "1");
      reset.textContent = T.check.resetAsk2;
      setTimeout(function () { reset.removeAttribute("data-armed"); reset.textContent = T.check.reset; }, 4000);
    });
    /* 상단 지역 바(국가·도시·지역 칩)와 «지역 선택» 팝업 */
    bindRegionBar();
    var ar = $("#adminReset");
    if (ar) ar.addEventListener("click", function () { adminResetDraft(); });
    var ad = $("#adminDlg");
    if (ad) {
      ad.addEventListener("close", function () { ADMIN.open = false; adminConfirmHide(); });
      ad.addEventListener("click", function (e) { if (e.target === ad) adminRequestClose(); });
      ad.addEventListener("cancel", function (e) {
        /* Esc — 확인창이 열려 있으면 확인창만 닫고, 초안에 미저장 변경이 있으면 먼저 묻는다 */
        if (ADMIN.confirm) { e.preventDefault(); adminConfirmHide(); return; }
        if (adminDraftDirty()) { e.preventDefault(); adminAsk("close"); }
      });
    }
    var admSearch = $("#admSearchWrap");
    if (admSearch) {
      admSearch.addEventListener("mouseenter", function () { if (!(ADMIN.q || "").trim()) { ADMIN.drop = "level"; paintAdminRes(); } });
      admSearch.addEventListener("mouseleave", function () { if (!(ADMIN.q || "").trim() && ADMIN.drop === "level") { ADMIN.drop = ""; paintAdminRes(); } });
    }
    var admQ = $("#admQ");
    if (admQ) {
      admQ.addEventListener("focus", function () { if (!(ADMIN.q || "").trim()) { ADMIN.drop = "level"; paintAdminRes(); } });
      admQ.addEventListener("click", function () { if (!(ADMIN.q || "").trim()) { ADMIN.drop = "level"; paintAdminRes(); } });
    }
    var dep = $("#depAirport");
    if (dep) dep.addEventListener("change", function () { state.depAirport = this.value; lsSet("depAirport", state.depAirport); renderPlan(); });
    var depStart = $("#depStart");
    if (depStart) depStart.addEventListener("change", function () { state.depStart = this.checked; lsSet("depStart", this.checked ? "1" : "0"); renderPlan(); });
    var retHome = $("#retHome");
    if (retHome) retHome.addEventListener("change", function () { state.retHome = this.checked; lsSet("retHome", this.checked ? "1" : "0"); renderPlan(); });
    var dd = $("#daySelect");
    if (dd) dd.addEventListener("change", function () { state.dow = parseInt(this.value, 10) || 0; lsSet("dow", String(state.dow)); renderPlan(); });
    var dMinus = $("#dayMinus"), dPlus = $("#dayPlus");
    if (dMinus) dMinus.addEventListener("click", function () {
      if (state.planDays.length <= 1) return;
      if (V2) setDays(state.planDays.length - 1);      /* the dates move with the day count */
      else { state.planDays.pop(); savePlan(); }
      renderPlanner();
    });
    if (dPlus) dPlus.addEventListener("click", function () {
      if (state.planDays.length >= (V2 ? MAX_DAYS : 8)) return;
      if (V2) setDays(state.planDays.length + 1);
      else { state.planDays.push([]); savePlan(); }
      renderPlanner();
    });
    var sosBtn = $("#sosOpen"); if (sosBtn) sosBtn.addEventListener("click", openSos);
    var fbOpen = $("#fbOpen"); if (fbOpen) fbOpen.addEventListener("click", function () {
      var d = $("#fbDlg");
      if (d) { if (typeof d.showModal === "function") { if (!d.open) d.showModal(); } else d.setAttribute("open", ""); resetDlgScrollNow(d); }
    });
    var fbSend = $("#fbSend");
    if (fbSend) fbSend.addEventListener("click", function () {
      var body = $("#fbBody").value.trim();
      if (!body) { $("#fbMsg").textContent = T.guides.fbEmpty; return; }
      fbSend.disabled = true;
      var formUrl = "https://docs.google.com/forms/d/e/1FAIpQLSd3ASedZ5aNKfvNultSFoSIdOiXMstrS4WNMUsnEi2kUS1HfQ/formResponse";
      var params = "entry.567031522=" + encodeURIComponent(body) + "&entry.1890049403=" + encodeURIComponent(location.href);
      try {
        var q = JSON.parse(localStorage.getItem("xh.fb.queue") || "[]");
        q.push({ at: new Date().toISOString(), body: body, url: location.href });
        localStorage.setItem("xh.fb.queue", JSON.stringify(q.slice(-20)));
      } catch (e) {}
      fetch(formUrl, {
        method: "POST",
        mode: "no-cors",
        headers: { "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8" },
        body: params
      }).then(function () {
        $("#fbBody").value = "";
        $("#fbMsg").textContent = T.guides.fbDone;
        fbSend.disabled = false;
      }).catch(function () {
        copyText(body + "\n\n— " + location.href);
        $("#fbMsg").textContent = T.guides.fbDone;
        fbSend.disabled = false;
      });
    });
    var fit = $("#mpFit"); if (fit) fit.addEventListener("click", function () { fitAll(); });
    var meb = $("#mpMeBtn"); if (meb) meb.addEventListener("click", findMe);
    var mAll = $("#mcAll"); if (mAll) mAll.addEventListener("click", function () { setAllMLines(true); });
    var mNone = $("#mcNone"); if (mNone) mNone.addEventListener("click", function () { setAllMLines(false); });
    var mMe = $("#mcMe"); if (mMe) mMe.addEventListener("click", findMe);
    var mFit = $("#mcFit"); if (mFit) mFit.addEventListener("click", function () {
      mpViewport = null; mpView = { scale: 1, tx: 0, ty: 0 }; closeStop(); renderMetro(true);
    });
    var mStage = $("#mpStage");
    if (mStage) mStage.addEventListener("click", function (e) {
      if (!e.target.closest || !e.target.closest(".mst,.msthit")) closeStop();
    });
    var rst = $("#mpReset"); if (rst) rst.addEventListener("click", function () {
      clearPlanAll();     /* one state: the ticket tab, the planner and the map empty together */
    });
    var rec = $("#mpRec"); if (rec) rec.addEventListener("click", recommendPlanOrder);
    var ord = $("#mpOrder"); if (ord) ord.addEventListener("click", function () {
      goTab(5);
      setTimeout(function () { var po = $("#planEdit"); if (po) po.scrollIntoView({ behavior: "smooth", block: "start" }); }, 60);
    });
    var zin = $("#mpIn"), zout = $("#mpOut");
    if (zin) zin.addEventListener("click", function () { zoomMap(1.3); });
    if (zout) zout.addEventListener("click", function () { zoomMap(1 / 1.3); });
    var tt = $("#totop"); if (tt) tt.addEventListener("click", function () { window.scrollTo({ top: 0, behavior: "smooth" }); });
    dragMap();
  }

  function setCities(list) {
    list = list.filter(function (k, i) { return D.cities.some(function (c) { return c.key === k; }) && list.indexOf(k) === i; });
    if (!list.length) return;
    /* keep the canonical city order of the data file */
    state.cities = D.cities.map(function (c) { return c.key; }).filter(function (k) { return list.indexOf(k) >= 0; });
    state.city = state.cities[0];
    lsSet("cities", state.cities.join(","));
    lsSet("city", state.city);
    state.cityData = D.cities.filter(function (c) { return c.key === state.city; })[0] || D.cities[0];
    state.places = D.places.filter(function (p) { return state.cities.indexOf(p.city) >= 0; });
    /* the subway follows the regions picked in the top bar, when they have a metro */
    var md = metroData();
    if (md) {
      var avail = state.cities.filter(function (c) { return md.cities[c]; });
      if (!avail.length) state.mcity = null;
      else if (avail.indexOf(state.mcity) < 0) state.mcity = avail[0];
    }
    paintRegion(); paintHero(); paintBrowse(); paintKlook();
    paintGroupUI();
    renderSpots(); renderCheck(); renderPlanner(); renderMap(); renderGuides();
    paintMoney(); paintSearch(); paintTrans();
    try {
      var u = new URL(location.href);
      if (state.cities.length > 1) u.searchParams.set("r", state.cities.join(","));
      else u.searchParams.set("r", state.city);
      /* 통합 페이지는 나라가 주소가 아니라 상태다 — 지금 보는 나라를 주소에 남겨 둔다 */
      if (D.meta.key !== BOOT.country) u.searchParams.set("c", D.meta.key);
      else u.searchParams.delete("c");
      history.replaceState(null, "", u.toString());
    } catch (e) { /* the app frame has no address bar to update */ }
  }
  function toggleCity(k) {
    if (k === "*") { setCities(D.cities.map(function (c) { return c.key; })); return; }
    var has = state.cities.indexOf(k) >= 0;
    if (has && state.cities.length === 1) return;      /* at least one region stays on */
    setCities(has ? state.cities.filter(function (x) { return x !== k; }) : state.cities.concat([k]));
  }

  /* ---------------------------------------------------------------- v2.24.0 나라 청크 로더
     fetch + 메모리 캐시(STORE) + 진행 중 Promise 중복 방지(INFLIGHT). 같은 나라를 여러 번 눌러도
     요청은 한 번이고, 받은 나라는 다시 받지 않는다. 실패하면 INFLIGHT 를 비워 «다시 시도» 가 다시 받게 한다. */
  function chunkUrl(cc) { return CHUNK_URLS[cc] || ""; }
  function countryLabel(cc) {
    if (T && T.countries && T.countries[cc]) return T.countries[cc];
    return (META && META.countries && META.countries[cc] && META.countries[cc].name) || cc;
  }
  function loadCountry(cc) {
    if (STORE[cc]) return Promise.resolve(STORE[cc]);
    if (INFLIGHT[cc]) return INFLIGHT[cc];
    var url = chunkUrl(cc);
    if (!url) return Promise.reject(new Error("no chunk: " + cc));
    if (typeof fetch !== "function") return Promise.reject(new Error("fetch unavailable"));
    var p = fetch(url, { credentials: "same-origin" }).then(function (res) {
      if (!res.ok) throw new Error("HTTP " + res.status);
      return res.json();
    }).then(function (d) {
      if (!d || !d.meta || d.meta.key !== cc || !d.places) throw new Error("bad chunk: " + cc);
      STORE[cc] = d;
      window.HUB_DATA_OTHER = window.HUB_DATA_OTHER || {};
      window.HUB_DATA_OTHER[cc] = d;
      /* 나라가 늘면 행정구역 트리를 실제 데이터로 다시 만들게 비운다 */
      ADMIN.tree = null;
      ADMIN_INDEX_CACHE[cc] = null;
      delete INFLIGHT[cc];
      return d;
    }).then(null, function (err) {
      delete INFLIGHT[cc];
      throw err;
    });
    INFLIGHT[cc] = p;
    return p;
  }
  function setCountryBusy(cc, on) {
    $$(".fn-countries [data-country]").forEach(function (b) {
      if (b.getAttribute("data-country") !== cc) return;
      b.classList.toggle("loading", !!on);
      if (on) b.setAttribute("aria-busy", "true"); else b.removeAttribute("aria-busy");
    });
  }
  function ensureHubStatus() {
    var el = $("#hubStatus");
    if (!el && document.body) {
      el = document.createElement("div");
      el.id = "hubStatus";
      el.className = "hubstatus";
      el.setAttribute("role", "status");
      el.setAttribute("aria-live", "polite");
      el.hidden = true;
      document.body.appendChild(el);
    }
    return el;
  }
  function showHubStatus(cc) {
    var el = ensureHubStatus();
    if (!el) return;
    el.className = "hubstatus";
    el.setAttribute("role", "status");
    el.innerHTML = '<span class="hubload-sp sm" aria-hidden="true"></span><span class="hubstatus-t">' +
      esc(T.load.switching(countryLabel(cc))) + "</span>";
    el.hidden = false;
  }
  function showHubStatusError(cc) {
    var el = ensureHubStatus();
    if (!el) return;
    el.className = "hubstatus hubstatus-err";
    el.setAttribute("role", "alert");
    el.innerHTML = '<span class="hubstatus-t">' + esc(T.load.switchError(countryLabel(cc))) + '</span>' +
      '<button type="button" class="btn sm hubretry" data-hub-retry-country="' + esc(cc) + '">' + esc(T.load.retry) + "</button>";
    el.hidden = false;
  }
  function hideHubStatus() {
    var el = $("#hubStatus");
    if (el) { el.hidden = true; el.className = "hubstatus"; el.innerHTML = ""; }
  }
  /* 처음 진입(쉘 → 나라 청크) 로딩 화면과 실패 화면 — #app 안에 그린다(hub.js 안의 .hubboot 스타일) */
  function hubBootHtml(cc) {
    return '<div id="hubBoot" class="hubboot" role="status" aria-live="polite">' +
      '<span class="hubload-sp" aria-hidden="true"></span>' +
      '<p class="hubboot-t" id="hubBootText">' + esc(T.load.loading(countryLabel(cc))) + '</p></div>';
  }
  function showHubBootLoading(cc) {
    var app = $("#app");
    if (app) app.innerHTML = hubBootHtml(cc);
  }
  function showHubBootError(cc) {
    var app = $("#app");
    if (!app) return;
    app.innerHTML = '<div id="hubBoot" class="hubboot hubboot-err" role="alert">' +
      '<span class="hubboot-ic" aria-hidden="true">⚠️</span>' +
      '<p class="hubboot-t" id="hubBootText">' + esc(T.load.errorTitle(countryLabel(cc))) + '</p>' +
      '<p class="hubboot-s">' + esc(T.load.errorBody) + '</p>' +
      '<button type="button" class="btn primary hubretry" id="hubBootRetry" data-hub-boot-retry="' + esc(cc) + '">' + esc(T.load.retry) + '</button></div>';
    var b = $("#hubBootRetry");
    if (b) b.addEventListener("click", function () { hideHubStatus(); startHubLoad(cc); });
  }
  function startHubLoad(cc) {
    showHubBootLoading(cc);
    loadCountry(cc).then(function (d) {
      bootWith(d);
    }, function () {
      showHubBootError(cc);
    });
  }

  /* v2.24.0 — 나라 전환: 이미 받은 나라(STORE)는 지금처럼 즉시, 아직 안 받은 나라는 청크를 fetch 해서
     전환한다. 로딩 중에는 상태 표시(aria-busy·하단 상태줄), 실패하면 «다시 시도» 안내를 보여 준다. */
  function switchCountry(k) {
    if (!k || k === D.meta.key) return Promise.resolve(true);
    if (kCountry(k)) { hideHubStatus(); doSwitchCountry(k); return Promise.resolve(true); }
    if (!chunkUrl(k)) return Promise.resolve(false);
    var seq = ++SWITCH_SEQ;
    showHubStatus(k);
    setCountryBusy(k, true);
    return loadCountry(k).then(function () {
      if (seq !== SWITCH_SEQ) return false;       /* 그 사이 다른 나라를 눌렀다 — 마지막으로 누른 쪽이 이긴다 */
      setCountryBusy(k, false);
      hideHubStatus();
      if (!kCountry(k) || k === D.meta.key) return false;
      doSwitchCountry(k);
      return true;
    }, function () {
      if (seq !== SWITCH_SEQ) return false;
      setCountryBusy(k, false);
      showHubStatusError(k);
      return false;
    });
  }
  function doSwitchCountry(k) {
    var next = kCountry(k);
    if (!next || k === D.meta.key) return;
    var keepTab = state.tab;
    /* keep the country we are leaving, so the toggle works back as well */
    window.HUB_DATA_OTHER = window.HUB_DATA_OTHER || {};
    window.HUB_DATA_OTHER[D.meta.key] = D;
    D = next;
    byId = {};
    D.places.forEach(function (p) { byId[p.id] = p; });
    state = { cities: (lsGet("cities", "") || "").split(",").filter(Boolean) };
    readState();
    state.tab = keepTab;
    /* 그 나라의 최신 도시 선택을 저장·동기화한다 — 새로고침·나라 왕복에도 같은 도시·지역이 남는다 */
    try { lsSet("cities", state.cities.join(",")); lsSet("city", state.city); } catch (e) {}
    try { lsSet("country", k); } catch (e) {}
    try { localStorage.setItem("fn.hub.country", k); } catch (e) {}
    try {
      var u = new URL(location.href);
      if (state.cities.length > 1) u.searchParams.set("r", state.cities.join(","));
      else u.searchParams.set("r", state.city);
      u.searchParams.set("t", String(keepTab));
      /* 기본 나라는 주소에 남기지 않고, 다른 나라는 ?c= 로 남겨 링크·새로고침에서도 유지한다 */
      if (k && k !== BOOT.country) u.searchParams.set("c", k);
      else u.searchParams.delete("c");
      history.replaceState(null, "", u.toString());
    } catch (e) {}
    renderShell();
    paintBrowse(); paintKlook();
    renderSpots(); renderCheck(); renderPlanner(); renderMap(); renderGuides();
    paintMoney(); paintSearch();
    goTab(keepTab, false);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }
  function kCountry(k) {
    if (D.meta.key === k) return D;
    return (window.HUB_DATA_OTHER && window.HUB_DATA_OTHER[k]) || null;
  }

  function bindDoc() {
    /* 지역 선택 팝업 — 검색 입력과 Enter 즉시 이동 */
    document.addEventListener("input", function (e) {
      var tg = e.target;
      if (tg && tg.getAttribute && tg.getAttribute("data-adq") != null) {
        ADMIN.q = tg.value;
        if ((ADMIN.q || "").trim()) ADMIN.drop = "";
        paintAdminRes();
      }
    });
    /* 지도 위에 마우스를 올리면 그 지역의 이름을 툴팁으로 보여 준다 */
    document.addEventListener("pointermove", function (e) {
      var svg = $("#admSvg");
      if (!svg || !svg.contains(e.target)) { if (ADMIN.hoverKey) adminHideTip(); return; }
      var el = e.target.closest ? e.target.closest("[data-admin-node]") : null;
      if (!el) { if (ADMIN.hoverKey) adminHideTip(); return; }
      var hk = el.getAttribute("data-admin-node");
      if (ADMIN.hoverKey !== hk) { ADMIN.hoverKey = hk; adminShowTipFor(hk); }
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Enter" && e.target && e.target.getAttribute && e.target.getAttribute("data-adq") != null) {
        var first = $("#admRes .adresrow");
        if (first) { e.preventDefault(); first.click(); }
      }
    });
    document.addEventListener("click", function (e) {
      /* v2.24.0 — 나라 청크 로딩 실패 안내의 «다시 시도» 버튼 */
      var rty = e.target.closest ? e.target.closest("[data-hub-retry-country]") : null;
      if (rty) {
        if (e.preventDefault) e.preventDefault();
        hideHubStatus();
        switchCountry(rty.getAttribute("data-hub-retry-country"));
        return;
      }
      if (adminClick(e)) return;
      /* 지역 가이드 칩 펼치기/접기 */
      var rg = e.target.closest ? e.target.closest("[data-rg-toggle]") : null;
      if (rg) { REGION.guideOpen = !REGION.guideOpen; paintRegionGuide(); if (e.preventDefault) e.preventDefault(); return; }
      var t = e.target.closest ? e.target.closest("[data-entry-manual],[data-manual],[data-book],[data-grp],[data-topgroup],[data-mgroup],[data-view],[data-cat],[data-area],[data-rate],[data-grade],[data-season],[data-sel],[data-recsel],[data-rec],[data-open],[data-star],[data-close],[data-plan-x],[data-plan-up],[data-plan-down],[data-plan-start],[data-course],[data-mode],[data-gcat],[data-pin-chip],[data-trans],[data-amt],[data-ck],[data-period],[data-mview],[data-mcity],[data-mline],[data-st],[data-mclose],[data-msadd],[data-fb-open],[data-mapday],[data-car],[data-car-all],[data-qscope]") : null;
      if (!t) return;
      if (t.hasAttribute("data-qscope")) {
        /* v2.18.0 — 확정 규칙
           전체      : 검색어와 상관없이 전체 결과(검색어는 그대로 장소검색 (단어) 칩에 남김)
           장소검색  : 이전 검색어가 있으면 즉시 그 검색어로 재적용하고, 이전 단어가 적힌 검색 팝업을 연다.
                      팝업에서 확인 → 수정한 내용으로 적용 / 취소·× → 재적용된 이전 검색어 유지 */
        var wantScope = t.getAttribute("data-qscope");
        var popOpen = !!($("#qPanel") && !$("#qPanel").hidden);
        if (wantScope === "search") {
          if ((state.q || "").trim()) {
            state.qScope = "search"; lsSet("qScope", "search"); lsSet("q", state.q);
            paintQScope(); paintSearch(); renderSpots(); renderMap(true);
            toggleSearch(true, { mode: "scope" });
          } else {
            /* 검색어 없음 — 빈 입력창의 검색 팝업을 연다 */
            toggleSearch(true, { mode: "scope" });
          }
          return;
        }
        state.qScope = "all"; lsSet("qScope", "all");
        if ((state.q || "").trim()) lsSet("q", state.q);
        if (popOpen) {
          SEARCH.baseQ = state.q || ""; SEARCH.baseScope = "all";
          if ($("#search")) $("#search").value = state.q || "";
        }
        paintSearch(); paintQScope(); renderSpots(); renderMap(true); paintDraftHint();
        return;
      }
      if (t.hasAttribute("data-book")) {
        var bk = t.getAttribute("data-book") || "";
        if (bk.indexOf("place:") === 0) {
          var bp = byId[bk.slice(6)];
          openBook(placeBookOptions(bp), bp ? bp.name : "");
        } else {
          openBook(journeyBookOptions(t.getAttribute("data-burl") || "", t.getAttribute("data-bkind") || "flight"), t.getAttribute("data-btitle") || "");
        }
        return;
      }
      if (t.hasAttribute("data-entry-manual")) { openEntryManual(t.getAttribute("data-entry-manual")); return; }
      if (t.hasAttribute("data-manual")) { openEntryManual(t.getAttribute("data-manual")); return; }
      if (t.hasAttribute("data-fb-open")) { openFeedback(); return; }
      if (t.hasAttribute("data-mview")) { setMView(t.getAttribute("data-mview")); return; }
      if (t.hasAttribute("data-mcity")) { setMCity(t.getAttribute("data-mcity")); return; }
      if (t.hasAttribute("data-mline")) { toggleMLine(t.getAttribute("data-mline")); return; }
      if (t.hasAttribute("data-mclose")) { closeStop(); return; }
      if (t.hasAttribute("data-msadd")) {
        var mid = t.getAttribute("data-msadd");
        if (V2) togglePlan(mid); else toggleSel(mid);
        var mon = onRoute(mid);
        t.setAttribute("aria-pressed", mon ? "true" : "false");
        t.textContent = mon ? T.metro.stopAdded : T.metro.stopAdd;
        return;
      }
      if (t.hasAttribute("data-st")) {
        openStop(parseInt(t.getAttribute("data-st"), 10));
        return;
      }
      if (t.hasAttribute("data-period")) {
        resizeDays(parseInt(t.getAttribute("data-period"), 10) || 1);
        renderPlanner();
        return;
      }
      if (t.hasAttribute("data-amt")) { var am = $("#amount"); if (am) { am.value = t.getAttribute("data-amt"); paintMoney(); } return; }
      if (t.hasAttribute("data-grp")) { setAllGroups(t.getAttribute("data-grp") === "open"); return; }
      if (t.hasAttribute("data-topgroup") || t.hasAttribute("data-mgroup")) {
        setGroup(t.getAttribute("data-topgroup") || t.getAttribute("data-mgroup"));
        return;
      }
      if (t.hasAttribute("data-view")) {
        if (t.hasAttribute("data-group")) {
          var grp = t.getAttribute("data-group");
          state.openGroup = state.openGroup === grp ? "" : grp;
          if (state.openGroup) { state.view = grp; lsSet("view", state.view); }
        } else {
          state.view = t.getAttribute("data-view"); state.openGroup = "";
          lsSet("view", state.view);
        }
        paintBrowse(); renderSpots(); renderMap(); return;
      }
      if (t.hasAttribute("data-cat")) { state.cat = t.getAttribute("data-cat"); lsSet("cat", state.cat); paintBrowse(); renderSpots(); renderMap(); return; }
      if (t.hasAttribute("data-area")) { state.area = t.getAttribute("data-area"); lsSet("area", state.area); paintBrowse(); renderSpots(); renderMap(); return; }
      if (t.hasAttribute("data-rate")) {
        state.rateMin = parseInt(t.getAttribute("data-rate"), 10) || 0;
        lsSet("rateMin", String(state.rateMin)); paintBrowse(); renderSpots(); renderMap(); return;
      }
      if (t.hasAttribute("data-grade")) { state.grade = t.getAttribute("data-grade"); lsSet("grade", state.grade); paintBrowse(); renderSpots(); renderMap(); return; }
      if (t.hasAttribute("data-season")) { state.season = t.getAttribute("data-season"); lsSet("season", state.season); paintBrowse(); renderSpots(); renderMap(); return; }
      if (t.hasAttribute("data-sel")) {
        var sid = t.getAttribute("data-sel");
        if (V2) togglePlan(sid); else toggleSel(sid);
        if (t.closest("#placeDlg")) { openPlace(sid); }
        return;
      }
      /* “+ 담기” on a pairing row: add the partner, keep this dialog open */
      if (t.hasAttribute("data-recsel")) {
        var rsel = t.getAttribute("data-recsel");
        if (V2) togglePlan(rsel); else toggleSel(rsel);
        paintRecs();
        return;
      }
      if (t.hasAttribute("data-rec")) { var rid = t.getAttribute("data-rec"); state.rec[rid] = !state.rec[rid]; lsSet("rec", JSON.stringify(state.rec)); renderSpots(); return; }
      if (t.hasAttribute("data-open")) { openPlace(t.getAttribute("data-open")); return; }
      if (t.hasAttribute("data-star")) {
        var sid = t.getAttribute("data-star"), v = parseInt(t.getAttribute("data-v"), 10);
        state.rating[sid] = state.rating[sid] === v ? 0 : v;
        lsSet("rating", JSON.stringify(state.rating));
        if (t.closest("#placeDlg")) { openPlace(sid); } else renderSpots();
        return;
      }
      if (t.hasAttribute("data-close")) { closeDlg(t.closest("dialog")); return; }
      if (t.hasAttribute("data-plan-x")) {
        var xid = t.getAttribute("data-plan-x");
        if (V2) togglePlan(xid); else removeFromPlan(xid);
        return;
      }
      if (t.hasAttribute("data-plan-up")) { movePlanItem(t.getAttribute("data-plan-up"), -1); return; }
      if (t.hasAttribute("data-plan-down")) { movePlanItem(t.getAttribute("data-plan-down"), 1); return; }
      if (t.hasAttribute("data-plan-start")) { setPlanStart(t.getAttribute("data-plan-start")); return; }
      if (t.hasAttribute("data-car")) {
        var carArg = t.getAttribute("data-car").split(":");
        setCarDay(parseInt(carArg[0], 10) || 0, carArg[1] === "yes");
        return;
      }
      if (t.hasAttribute("data-car-all")) { setCarAll(true); return; }
      if (t.hasAttribute("data-mapday")) {
        var md = parseInt(t.getAttribute("data-mapday"), 10);
        state.mapDay = isNaN(md) ? -1 : md;
        if (state.mapDay >= state.planDays.length) state.mapDay = -1;
        mpViewport = null;                    /* 보는 날에 맞춰 다시 맞춘다 */
        mpView = { scale: 1, tx: 0, ty: 0 };
        renderMap(true);
        return;
      }
      if (t.hasAttribute("data-course")) {
        var pid = t.getAttribute("data-course");
        /* 지금 고른 기간·숙소에 맞춘 코스: 날짜와 숙소는 그대로 두고 일정만 채운다 */
        if (pid === "__custom_fit__") {
          var fit = fitCourse();
          if (!fit) return;
          state.planDays = fit.days;
          state.days = fit.days.length;
          if (V2) addPlanToSel();
          savePlan(); renderPlanner(); renderMap();
          if (V2) paintBudget();
          planNote(T.planner.fitDone);
          var pfit = $("#planOut"); if (pfit) pfit.scrollIntoView({ behavior: "smooth", block: "start" });
          return;
        }
        var preset = (D.presets || []).filter(function (p) { return p.id === pid; })[0];
        if (!preset) return;
        var courseDays = preset.days.map(function (d) { return d.items.filter(function (id) { return byId[id]; }); });
        state.planDays = courseDays;
        state.days = courseDays.length;
        if (V2 && state.mode === "traveler") {
          /* until the traveller edits a date, a course sets the length and the calendar follows it;
             after that the calendar stays, and the course is fitted into it — a course that needs
             more days than the calendar has widens the return date rather than bunching the stops */
          if (!state.datesManual) setDays(courseDays.length);
          else {
            var per = tripPeriod();
            if (per && courseDays.length > per.days) setDays(courseDays.length);
            else if (per) resizeDays(per.days, true);
          }
        }
        if (V2) addPlanToSel();
        savePlan(); renderPlanner(); renderMap();
        if (V2) paintBudget();
        var po = $("#planOut"); if (po) po.scrollIntoView({ behavior: "smooth", block: "start" });
        return;
      }
      if (t.hasAttribute("data-mode")) {
        state.mode = t.getAttribute("data-mode"); lsSet("mode", state.mode);
        if (V2 && state.mode === "traveler") normalizeTrip();   /* back to the calendar: its dates set the length */
        renderPlanner(); return;
      }
      if (t.hasAttribute("data-gcat")) { gCat = t.getAttribute("data-gcat"); renderGuides(); return; }
      if (t.hasAttribute("data-pin-chip")) {
        /* 지도 밖에서 고르기 칩도 세부내용만 연다 — 선택은 세부 팝업의 ‘＋ 동선에 담기’로 */
        openPlace(t.getAttribute("data-pin-chip"));
        return;
      }
      if (t.hasAttribute("data-trans")) {
        state.trans = t.getAttribute("data-trans"); lsSet("trans", state.trans);
        syncPlanViews(); return;
      }
      if (t.hasAttribute("data-ck")) { return; }
    });
    document.addEventListener("change", function (e) {
      var el = e.target;
      /* 한 구간만 도보·차로 바꾸기 */
      if (el.matches && el.matches("select[data-legfrom]")) {
        var legDay = el.getAttribute("data-legday");
        setLegMode(el.getAttribute("data-legfrom"), el.getAttribute("data-legto"), el.value,
                   legDay == null ? undefined : parseInt(legDay, 10));
        return;
      }
      if (V2 && (el.id === "depDate" || el.id === "retDate")) {
        var v = el.value || "";
        if (!v) { renderPlanner(); return; }   /* the traveller mode always keeps a calendar */
        if (el.id === "depDate") setDeparture(v); else setReturn(v);
        renderPlanner();
        return;
      }
      if (V2 && (el.id === "depHome" || el.id === "arrAp" || el.id === "retAp" || el.id === "retHomeAp")) {
        var key = { depHome: "v2.depHome", arrAp: "v2.arrAp", retAp: "v2.retAp", retHomeAp: "v2.retHomeAp" }[el.id];
        state[el.id] = el.value; lsSet(key, el.value);
        if (!state.multi) {             /* round trip: the return follows the outbound */
          state.retAp = state.arrAp; state.retHomeAp = state.depHome;
          lsSet("v2.retAp", state.retAp); lsSet("v2.retHomeAp", state.retHomeAp);
        }
        renderPlanner();
        return;
      }
      if (V2 && el.id === "multiCity") {
        state.multi = el.checked; lsSet("v2.multi", el.checked ? "1" : "0");
        if (!state.multi) {             /* back to the round trip */
          state.retAp = state.arrAp; state.retHomeAp = state.depHome;
          lsSet("v2.retAp", state.retAp); lsSet("v2.retHomeAp", state.retHomeAp);
        }
        renderPlanner();
        return;
      }
      if (V2 && el.id === "retOn") {
        state.retOn = el.checked; lsSet("v2.retOn", el.checked ? "1" : "0");
        renderPlanner();
        return;
      }
      /* 항공기 출발시간 — 입력하는 즉시 박스 안내·추천 코스·타임라인이 함께 바뀐다 */
      if (V2 && (el.id === "depFlightTime" || el.id === "retFlightTime")) {
        var ftv = clockText(el.value);
        if (el.id === "depFlightTime") { state.depFlightTime = ftv; lsSet("v2.depFlightTime", ftv); }
        else { state.retFlightTime = ftv; lsSet("v2.retFlightTime", ftv); }
        syncFlightTimes();
        return;
      }
      if (el.matches("[data-ck]")) {
        state.ck[el.getAttribute("data-ck")] = el.checked;
        lsSet("ck", JSON.stringify(state.ck));
        el.closest(".ck").classList.toggle("done", el.checked);
        paintCheckProgress();
        return;
      }
      if (el.id === "includeLink") {
        state.includeLink = el.checked; lsSet("includeLink", el.checked ? "1" : "0");
        paintBudget();
        return;
      }
      if (el.matches("[data-opt]")) {
        var pid = el.getAttribute("data-place"), oid = el.getAttribute("data-opt");
        if (!state.opt[pid]) state.opt[pid] = {};
        if (el.checked) state.opt[pid][oid] = true; else delete state.opt[pid][oid];
        lsSet("opt", JSON.stringify(state.opt));
        if (state.sel[pid]) { paintBudget(); renderSpots(); }
        return;
      }
    });
  }

  function zoomMap(f) {
    if (mapLive()) {
      window.MPT.map.setZoom(window.MPT.map.getZoom() + (f > 1 ? 1 : -1));
      syncOverlay();
      return;
    }
    var ns = Math.min(4, Math.max(0.8, mpView.scale * f));
    var stage = $("#mpStage").getBoundingClientRect();
    var cx = stage.width / 2, cy = stage.height / 2;
    mpView.tx = cx - (cx - mpView.tx) * (ns / mpView.scale);
    mpView.ty = cy - (cy - mpView.ty) * (ns / mpView.scale);
    mpView.scale = ns;
    applyTransform();
    placePins();
    if (state.mview === "metro") paintMetro();
  }
  /* --------------------------------------------------- touch: drag and pinch */
  /* One finger drags, two fingers spread or pinch around their own midpoint —
     the way a phone's map app works. On a phone the page used to scroll and zoom
     together with the map, so zooming the map was impossible (동만 님 요청
     2026-12-17: "지도 확대/축소 할때 화면과 지도가 동시에 움직이는 현상").
     The page's own move is stopped in three places: CSS touch-action:none on the
     stage, iOS Safari's gesture events, and this handler which keeps two fingers
     to itself instead of letting them reach the page. */
  /* 단추·링크는 누르기 — 지도를 끌지 않는다. 핀과 역 표시는 끌 수 있고, 손가락이
     움직이면 그 핀의 누르기는 먹지 않는다(핀은 지도 위를 빽빽이 덮고 있어서,
     핀 위에서 시작한 끌기를 막으면 지도를 끌 수 있는 자리가 거의 없다) */
  var MAP_HARD = "button:not(.pin),a,input,select,label,.mpzoom,.mp-empty";
  var MAP_SOFT = ".pin,.vpin,.mst,.msthit";

  function dragMap() {
    var stage = $("#mpStage");
    if (!stage) return;
    var live = {};        /* pointerId → { x, y } — every finger on the stage */
    var down = null;      /* one finger: { x, y, tx, ty } */
    var pinch = null;     /* two fingers: { d, mid, scale, tx, ty } */
    var painting = 0;
    var press = null;     /* 핀 위에 내려앉은 손가락: 8px 넘게 움직이면 끌기가 된다 */
    var moved = 0;        /* 이번 손가락이 지도를 끌었나 — 그러면 핀의 누르기를 먹는다 */
    var gap = function (a, b) { return Math.hypot(a.x - b.x, a.y - b.y); };
    var midpoint = function (a, b) { return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 }; };
    var two = function () {
      var ids = Object.keys(live);
      return ids.length >= 2 ? [live[ids[0]], live[ids[1]]] : null;
    };
    /* the drawn map moves by its own transform; the subway network is redrawn at the
       new scale, once a frame, so its lines keep their weight */
    var paint = function () {
      applyTransform();
      placePins();
      if (state.mview !== "metro" || painting) return;
      painting = (window.requestAnimationFrame || function (f) { return setTimeout(f, 16); })(function () {
        painting = 0;
        paintMetro();
      });
    };
    var startPinch = function (q) {
      down = null;
      pinch = { d: Math.max(1, gap(q[0], q[1])), mid: midpoint(q[0], q[1]),
                scale: mpView.scale || 1, tx: mpView.tx, ty: mpView.ty };
    };
    var lift = function (e) {
      delete live[e.pointerId];
      pinch = null;
      if (press && press.id === e.pointerId) press = null;
      var ids = Object.keys(live);
      if (ids.length === 1) {
        /* a finger left down after a pinch carries on as a drag from here */
        var p = live[ids[0]];
        down = { x: p.x, y: p.y, tx: mpView.tx, ty: mpView.ty };
      } else {
        down = null;
      }
    };
    stage.addEventListener("pointerdown", function (e) {
      if (mapLive()) return;               /* real tiles: Leaflet owns the gestures */
      var el = e.target;
      moved = 0;
      press = null;
      live[e.pointerId] = { x: e.clientX, y: e.clientY };
      var q = two();
      if (q) { startPinch(q); return; }    /* the second finger turns it into a pinch */
      if (el.closest && el.closest(MAP_HARD)) return;   /* a button or a link is a tap */
      down = { x: e.clientX, y: e.clientY, tx: mpView.tx, ty: mpView.ty };
      if (el.closest && el.closest(MAP_SOFT)) {
        /* no capture yet: a plain tap must still reach the pin's own click */
        press = { id: e.pointerId, x: e.clientX, y: e.clientY };
        return;
      }
      try { stage.setPointerCapture(e.pointerId); } catch (err) {}
    });
    stage.addEventListener("pointermove", function (e) {
      if (!live[e.pointerId]) return;
      live[e.pointerId].x = e.clientX; live[e.pointerId].y = e.clientY;
      if (mapLive()) return;
      var q = two();
      if (q && pinch) {
        /* scale about the midpoint the fingers started on, then follow that midpoint */
        var d = Math.max(1, gap(q[0], q[1]));
        var ns = clamp(pinch.scale * (d / pinch.d), 0.8, 4, 1);
        var k = ns / pinch.scale;
        var r = stage.getBoundingClientRect();
        var m = midpoint(q[0], q[1]);
        var mx = pinch.mid.x - r.left, my = pinch.mid.y - r.top;
        mpView.scale = ns;
        mpView.tx = mx - (mx - pinch.tx) * k + (m.x - pinch.mid.x);
        mpView.ty = my - (my - pinch.ty) * k + (m.y - pinch.mid.y);
        paint();
        return;
      }
      if (!down) return;
      if (press && press.id === e.pointerId) {
        if (Math.hypot(e.clientX - press.x, e.clientY - press.y) < 8) return;
        press = null;
        moved = 1;                       /* 끌기로 바뀌었다: 손을 뗄 때 이 핀은 눌리지 않는다 */
        try { stage.setPointerCapture(e.pointerId); } catch (err) {}
      }
      mpView.tx = down.tx + (e.clientX - down.x);
      mpView.ty = down.ty + (e.clientY - down.y);
      paint();
    });
    /* 지도를 끈 손가락이 핀 위에서 끝나도 그 핀은 눌리지 않는다 */
    stage.addEventListener("click", function (e) {
      if (!moved) return;
      moved = 0;
      e.stopPropagation();
      e.preventDefault();
    }, true);
    /* a finger can lift outside the stage: the document sees it either way */
    document.addEventListener("pointerup", lift);
    document.addEventListener("pointercancel", lift);
    stage.addEventListener("pointerleave", function (e) { if (live[e.pointerId]) lift(e); });
    /* iOS Safari starts its own page zoom over the stage whatever touch-action says;
       its gesture events are the one place to stop it */
    ["gesturestart", "gesturechange", "gestureend"].forEach(function (t) {
      stage.addEventListener(t, function (e) { e.preventDefault(); }, { passive: false });
    });
    /* old browsers without touch-action: keep two fingers from zooming the page */
    stage.addEventListener("touchmove", function (e) {
      if (e.touches && e.touches.length > 1) e.preventDefault();
    }, { passive: false });
  }

  /* ---------------------------------------------------------------- leaflets */
  var MPT = (function () {
    var TILE = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
    var ATTR = '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> contributors';
    var LIBS = [["https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/leaflet.js", "https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/leaflet.css"],
                ["https://unpkg.com/leaflet@1.9.4/dist/leaflet.js", "https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"]];
    var map = null, box = null, pending = null, last = "";
    var syncing = 0, readyCbs = [], libDead = false;
    function flushReady() { var q = readyCbs; readyCbs = []; q.forEach(function (f) { try { f(); } catch (e) {} }); }
    /* a drag sends many move events in one frame: move the pins once per frame */
    function syncSoon() {
      if (syncing) return;
      syncing = (window.requestAnimationFrame || function (f) { return setTimeout(f, 16); })(function () {
        syncing = 0;
        try { syncOverlay(); } catch (e) {}
      });
    }
    function addCss(href) { var l = document.createElement("link"); l.rel = "stylesheet"; l.href = href; document.head.appendChild(l); }
    function addJs(src, ok, fail) { var s = document.createElement("script"); s.src = src; s.async = true; s.onload = ok; s.onerror = fail; document.head.appendChild(s); }
    function tryLib(i) {
      if (i >= LIBS.length) { libDead = true; readyCbs = []; return; }
      addJs(LIBS[i][0], function () { addCss(LIBS[i][1]); boot(); flushReady(); }, function () { tryLib(i + 1); });
    }
    /* wait for Leaflet: at once when it is here, after the CDN answers when it arrives,
       and never when both CDNs failed (the caller keeps its baked picture) */
    function ready(f) { if (window.L) { f(); return; } if (libDead) return; readyCbs.push(f); }
    function boot() {
      if (!window.L || map) return;
      var stage = $("#mpStage"); if (!stage) return;
      box = document.createElement("div");
      box.className = "mp-map"; box.id = "mpMap"; box.setAttribute("aria-hidden", "true");
      stage.insertBefore(box, stage.firstChild);
      try {
        map = L.map(box, {
          zoomControl: false, attributionControl: true, zoomSnap: 0, zoomDelta: 0.25,
          dragging: true, touchZoom: true, scrollWheelZoom: true, doubleClickZoom: true,
          boxZoom: false, keyboard: false, inertia: true, zoomAnimation: false,
          fadeAnimation: false, markerZoomAnimation: false, preferCanvas: true, minZoom: 3, maxZoom: 18
        });
        if (map.attributionControl) map.attributionControl.setPrefix("");
        /* every move of the map moves the pins and the route with it */
        map.on("move zoom resize viewreset", syncSoon);
        map.on("moveend zoomend", syncOverlay);
        var tl = L.tileLayer(TILE, { maxZoom: 19, attribution: ATTR, crossOrigin: true });
        tl.addTo(map);
        /* Tiles can be blocked or throttled (China): one load used to hide the drawn map
           for good and leave a grey box. Now the drawn map stays until tiles really
           arrive, and a run of errors hands the stage back to it. */
        var loads = 0, errs = 0, gone = false;
        function goDrawn() {
          if (gone || !map) return;
          gone = true;
          document.documentElement.classList.remove("map-live");
          try { map.dragging.disable(); } catch (e) {}
          try { map.touchZoom.disable(); } catch (e) {}
          try { map.scrollWheelZoom.disable(); } catch (e) {}
          try { map.remove(); } catch (e) {}
          map = null;
          applyTransform();
          syncOverlay();
        }
        function goLive() {
          if (gone || !map || document.documentElement.classList.contains("map-live")) return;
          document.documentElement.classList.add("map-live");
          applyTransform();                            /* drop the drawn map's transform for good */
          if (pending) show(pending, true);             /* the drawn map and the tiles are in step from here on */
          syncOverlay();
        }
        tl.on("tileload", function () {
          loads++;
          if (!document.documentElement.classList.contains("map-live")) {
            if (loads >= 2 || (loads >= 1 && errs === 0)) goLive();
            return;
          }
          applyTransform();
          syncOverlay();
        });
        tl.on("tileerror", function () {
          errs++;
          if (errs >= 3 && loads < 2) goDrawn();
        });
        setTimeout(function () {
          if (!document.documentElement.classList.contains("map-live")) goDrawn();
        }, 3500);
        if (pending) show(pending);
      } catch (e) { map = null; }
    }
    function show(b, force) {
      pending = b;
      if (!map) return;
      var size = map.getSize();
      if (size.x < 40 || size.y < 40) return;      /* hidden tab: fit it when it is shown */
      var key = b.lat0 + "," + b.lon0 + "," + b.lat1 + "," + b.lon1;
      if (!force && key === last) return;
      last = key;
      try { map.fitBounds([[b.lat0, b.lon0], [b.lat1, b.lon1]], { animate: false, padding: [0, 0] }); } catch (e) {}
      syncOverlay();
    }
    document.addEventListener("click", function (e) {
      var t = e.target;
      if (t && t.closest && t.closest("#tab-6") && pending) setTimeout(function () {
        if (!map) return;
        var hidden = map.getSize().x < 40 || map.getSize().y < 40;
        map.invalidateSize({ animate: false, pan: false });
        show(pending, hidden);
        syncOverlay();
      }, 80);
    }, true);
    var rt = 0;
    window.addEventListener("resize", function () {
      clearTimeout(rt);
      rt = setTimeout(function () {
        if (map) map.invalidateSize({ animate: false, pan: false });
        if (pending && map) show(pending);
        syncOverlay();
      }, 160);
    });
    /* the stage changes width when the subway view takes the whole card: Leaflet keeps
       the size it was made with, so every pixel it gives (pins, route, tiles) is off
       until it is told again */
    function resize() {
      if (!map) return;
      var hidden = map.getSize().x < 40 || map.getSize().y < 40;
      map.invalidateSize({ animate: false, pan: false });
      if (pending) show(pending, hidden || true);
      syncOverlay();
    }
    function start() { if (OFFLINE) return; setTimeout(function () { tryLib(0); }, 40); }
    if (document.readyState === "complete" || document.readyState === "interactive") start();
    else document.addEventListener("DOMContentLoaded", start);
    return { show: show, resize: resize, ready: ready, get map() { return map; } };
  })();
  window.MPT = MPT;

  /* ---------------------------------------------------------------- boot */
  var closeCountryData = false;
  function boot() {
    window.HUB_DATA_OTHER = window.HUB_DATA_OTHER || {};
    var el = document.getElementById("hub-data");
    if (el) {
      /* 미니앱·인라인 페이지: 세 나라 데이터가 페이지 안에 있다 — 지금처럼 즉시 부팅(오프라인 100%) */
      var base = JSON.parse(el.textContent);
      STORE = {}; STORE[base.meta.key] = base;
      window.HUB_DATA_OTHER = {};
      window.HUB_DATA_OTHER[base.meta.key] = base;
      ["hub-data-2", "hub-data-3"].forEach(function (hid) {
        var oel = document.getElementById(hid);
        if (oel) { try { var od = JSON.parse(oel.textContent); STORE[od.meta.key] = od; window.HUB_DATA_OTHER[od.meta.key] = od; } catch (e) {} }
      });
      D = base;
      var params = new URLSearchParams(location.search);
      /* 마지막으로 보던 나라 기억은 미니앱 안에서만 쓴다 — 앱에는 주소창이 없어 다시 열 때마다
         첫 화면(중국)으로 튀지 않게 하려는 것이다. 사이트에서는 주소에 ?c= 가 없으면 중국 화면이
         기본이어야 한다. 저장값을 여기서 쓰면, 일본을 본 뒤 대문의 시안·상하이 링크(?r=xian)나
         옛 /apps/china/ 주소가 일본 화면으로 열려 중국 화면으로 넘어가지 못한다. */
      var wantCountry = params.get("c") || "";
      if (!wantCountry && OFFLINE) {
        var lastCountry = "";
        try { lastCountry = localStorage.getItem("fn.hub.country") || ""; } catch (e) {}
        wantCountry = lastCountry || lsGet("country", "");
      }
      if (wantCountry && wantCountry !== D.meta.key && kCountry(wantCountry)) D = kCountry(wantCountry);
      bootWith(D);
      return;
    }
    /* 사이트(v2.24.0): 가벼운 공통 쉘 + 나라별 청크 지연 로딩 — ?c= 로 지정한 나라 하나만 먼저 받는다.
       나머지 나라는 사용자가 국가 칩이나 지역 선택 팝업에서 그 나라를 고를 때 fetch 한다. */
    var q = new URLSearchParams(location.search);
    var want = q.get("c") || "";
    startHubLoad((want && chunkUrl(want)) ? want : (BOOT.country || "cn"));
  }
  function bootWith(data) {
    D = data;
    byId = {};
    D.places.forEach(function (p) { byId[p.id] = p; });
    var params = new URLSearchParams(location.search);
    var rp = (params.get("r") || "").split(",").filter(function (k) { return D.cities.some(function (c) { return c.key === k; }); });
    if (rp.length) { state.cities = rp; state.city = rp[0]; }
    readState();
    migrateTickets();
    if (params.get("t")) {
      var tn = parseInt(params.get("t"), 10) || 1;
      /* links shared before the 2026-12-13 menu change carry no v; their tab
         numbers still mean the old order, so they are read the old way */
      if (!params.get("v")) {
        var OLD = { 2: 4, 3: 2, 4: 5, 5: 6, 6: 3 };
        tn = OLD[tn] || tn;
      }
      state.tab = tn;
    }
    if (params.get("p")) {
      var ids = params.get("p").split(",").filter(function (id) { return byId[id]; });
      if (ids.length) { state.planDays = [ids]; state.days = 1; savePlan(); state.tab = 5; }
    }
    bindDoc();
    renderShell();
    paintBrowse(); paintKlook();
    renderSpots(); renderCheck(); renderPlanner(); renderMap(); renderGuides();
    paintMoney(); paintSearch();
    goTab(state.tab, false);
  }
  /* v2.24.0 — 테스트·진단용 공개 핸들 (청크 주소·받은 나라·진행 중 요청) */
  window.HUB_LAZY = {
    chunkUrl: chunkUrl,
    loaded: function () { return Object.keys(STORE); },
    pending: function () { return Object.keys(INFLIGHT); },
    load: loadCountry,
    switchCountry: switchCountry,
    meta: function () { return META; }
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
