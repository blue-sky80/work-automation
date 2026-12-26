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

  /* ---------------------------------------------------------------- strings */
  var I18N = {
    ko: {
      brandSub: "여행·출장 허브",
      langKo: "한국어", langEn: "English",
      countries: { cn: "중국", jp: "일본" },
      tabs: ["경비·환율", "체크리스트", "가이드·FAQ", "티켓·체험", "코스 플래너", "동선 지도"],
      tabNums: ["01", "02", "03", "04", "05", "06"],
      han: ["經費", "準備", "指南", "票券", "行程", "地圖"],
      tabHeads: ["경비·환율 계산기", "출발 전 체크리스트", "가이드·FAQ", "티켓·체험 고르기", "코스 플래너", "동선 지도"],
      tabLeads: {
        money: function (d, c) {
          return "<b>" + d.meta.currency.code + "</b> 환율과 " +
            (d.meta.fee && d.meta.fee.mode === "platform" ? "200위안 기준 결제 수수료" : "카드 해외이용 수수료") +
            ", 숙박·식비·고른 티켓을 한 장부에 모았습니다. " +
            c.name + " " + nf(d.countPlaces) + "곳의 입장료가 04 탭과 그대로 연결됩니다.";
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
        returnNote: "출국 3시간 전 공항 도착 기준", flightLink: "항공권 검색",
        originTitle: "출발·도착 기준", originNote: "이 허브는 한국 출발 기준입니다 — 첫날은 인천(ICN)·김포(GMP) 출발과 현지 도착일, 마지막 날은 출국 3시간 전 공항 도착 기준으로 일정을 짭니다.",
        intoCity: "한국 → 도시", outCity: "도시 → 한국", entryFlight: "입국 항공", book: "트립닷컴",
        linkTitle: "🚄·✈️ 도시 간 이동", linkHint: "선택한 도시 사이를 기차와 비행기로 비교합니다. 요금은 참고값입니다.",
        rail: "고속철", air: "항공", best: "추천", fastest: "최단", fareRef: "2등석 참고",
        flightRef: "편도 참고", book: "트립닷컴 예매", bookRail: "트립닷컴 기차표", bookAir: "트립닷컴 항공권",
        noAir: "항공편이 거의 없어 기차를 권합니다", convenience: "역에서 역까지", doorToDoor: "공항 이동 포함 문에서 문까지",
        includeLink: "도시 간 이동비 반영", linkRow: "도시 간 이동"
      },
      places: {
        search: "장소·키워드 검색", clear: "지우기",
        views: { cat: "카테고리", area: "지역", grade: "등급", season: "계절", rate: "별점", name: "이름순" },
        all: "전체", free: "무료만",
        /* 5대 상위 카테고리 (2026-12-26) — 명소·식당·카페·쇼핑·숙소·교통 */
        groupAria: "상위 카테고리", groupHint: "하나를 고르면 그 안의 세부 카테고리만 아래에 보입니다.",
        /* 계절 추천 — 2026-12-15 요청 */
        seasons: { all: "사계절", spring: "봄", summer: "여름", autumn: "가을", winter: "겨울" },
        seasonIcons: { all: "🗓", spring: "🌸", summer: "☀️", autumn: "🍂", winter: "❄️" },
        seasonHint: "그 계절에 특히 좋은 곳만 골라 봅니다. 계절 표시가 없는 곳은 사계절 언제나 좋습니다.",
        browseHint: "그룹 이름을 누르면 그 목록이 펼쳐지고, 아래 장소 목록은 카테고리별로 접혀 있습니다. 그룹을 누르면 그 장소들이 펼쳐집니다.",
        expandAll: "모두 펼치기", collapseAll: "모두 접기",
        rate4: "★4 이상", rate3: "★3 이상",
        bookKlook: "클룩 예약", bookTrip: "트립닷컴 예약",
        detailMap: "위치", mapOpen: "지도 앱에서 열기",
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
          return c + " " + n + "곳 가운데 입장권·투어·패스가 있는 곳은 클룩에서 예약합니다. 도시를 고르거나, 아래 장소 목록에서 ‘상세’를 열어 ‘클룩에서 찾기’를 누르세요.";
        },
        klookCity: function (c) { return "클룩 " + c; },
        klookFind: "클룩에서 찾기",
        klookHint: "이 장소에서 실제로 예약할 수 있는 클룩 상품 페이지가 열립니다. 요금·재고·일정은 클룩에서 확인하세요."
      },
      check: {
        progress: "진행률", next: "다음 할 일", allDone: "모두 완료 — 여권과 결제 수단만 다시 확인하세요.",
        reset: "체크 초기화", resetAsk: "체크를 모두 지울까요?", resetAsk2: "한 번 더 누르면 지웁니다", done: "완료"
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
        /* 지도 안 상위 카테고리 필터 (2026-12-26) */
        groupLabel: "카테고리",
        groupEmpty: function (n) { return "이 지역에는 ‘" + n + "’ 장소가 없습니다."; },
        groupEmptyHint: "다른 카테고리나 지역을 골라 보세요."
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
        seeAll: function (n) { return "04 탭에서 " + n + "곳 보기"; },
        more: function (n) { return "외 " + nf(n) + "곳"; },
        close: "닫기"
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
        worldHint: "지도에서 중국이나 일본을 두 번 눌러 들어가세요.",
        provinces: "일반 성",
        municipalities: "직할시",
        prefectures: "현",
        level: { country: "국가", province: "성", municipality: "직할시", prefecture: "현", city: "시", cityJp: "시·정·촌", district: "구·현", districtJp: "지구·동네", place: "장소" },
        placesUnit: "곳",
        searchPh: "성·직할시·시·구·현·장소 검색 (예: 산시성, 황푸구, 병마용)",
        searchAria: "지역과 장소 검색",
        clear: "지우기",
        noHit: "일치하는 지역이나 장소가 없습니다.",
        hitRegions: "지역",
        hitPlaces: "장소",
        selected: "선택 목록",
        clearSel: "모두 해제",
        unsel: function (l) { return l + " 선택 해제"; },
        crumbAria: "행정구역 경로",
        placesHere: function (n) { return "이 지역의 장소 " + n + "곳"; },
        emptyPlaces: "이 지역에 등록된 장소가 없습니다.",
        btn: "지역 선택",
        title: "지역 선택",
        kicker: "FIELD NOTE · REGIONS",
        close: "닫기",
        reset: "초기화",
        tip: "한 번 누르면 선택 · 두 번 누르면 그 안으로 · 고르는 즉시 적용됩니다.",
        guides: {
          chip: function (n) { return "지역 가이드 " + n + "편"; }
        }
      }
    },
    en: {
      brandSub: "Travel & Business",
      langKo: "한국어", langEn: "English",
      countries: { cn: "China", jp: "Japan" },
      tabs: ["Money", "Checklist", "Guides & FAQ", "Tickets", "Courses", "Route map"],
      tabNums: ["01", "02", "03", "04", "05", "06"],
      han: ["經費", "準備", "指南", "票券", "行程", "地圖"],
      tabHeads: ["Money & exchange", "Before you fly", "Guides & FAQ", "Tickets & experiences", "Course planner", "Route map"],
      tabLeads: {
        money: function (d, c) {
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
        returnNote: "be at the airport 3 hours before departure", flightLink: "Find flights",
        originTitle: "Where you fly from", originNote: "This hub assumes a Korean departure — day one counts from an ICN/GMP flight and arrival that day; the last day leaves time to be at the airport three hours before the flight.",
        intoCity: "Korea → city", outCity: "city → Korea", entryFlight: "Inbound flight", book: "Trip.com",
        linkTitle: "🚄·✈️ Getting between cities", linkHint: "Compare rail and air between the regions you picked. Fares are references.",
        rail: "High-speed rail", air: "Flight", best: "Best", fastest: "Fastest", fareRef: "2nd class, reference",
        flightRef: "one way, reference", book: "Book on Trip.com", bookRail: "Trip.com trains", bookAir: "Trip.com flights",
        noAir: "Almost no flights — take the train", convenience: "station to station", doorToDoor: "door to door, airport transfers included",
        includeLink: "Add inter-city travel", linkRow: "Between cities"
      },
      places: {
        search: "Search places or keywords", clear: "Clear",
        views: { cat: "Category", area: "Area", grade: "Grade", season: "Season", rate: "Rating", name: "A–Z" },
        all: "All", free: "Free only",
        /* five top groups (2026-12-26) — attractions, food & cafe, shopping, stay, transit */
        groupAria: "Top category", groupHint: "Pick one to see only its sub-categories below.",
        /* best season — requested 2026-12-15 */
        seasons: { all: "All year", spring: "Spring", summer: "Summer", autumn: "Autumn", winter: "Winter" },
        seasonIcons: { all: "🗓", spring: "🌸", summer: "☀️", autumn: "🍂", winter: "❄️" },
        seasonHint: "Show only the places at their best in that season. A place with no season badge is good all year.",
        browseHint: "Tap a group to open its filters. In the list below, each place group stays folded — tap one to open its places.",
        expandAll: "Expand all", collapseAll: "Collapse all",
        rate4: "★4 and up", rate3: "★3 and up",
        bookKlook: "Book on Klook", bookTrip: "Book on Trip.com",
        detailMap: "Where it is", mapOpen: "Open in maps",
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
          return "Of the " + n + " places in " + c + ", the ones with tickets, tours and passes are booked on Klook. Pick a city here, or open a place below and use “Find on Klook”.";
        },
        klookCity: function (c) { return "Klook " + c; },
        klookFind: "Find on Klook",
        klookHint: "Opens the Klook product page for this place. Prices, availability and schedules are confirmed on Klook."
      },
      check: {
        progress: "Progress", next: "Next", allDone: "All done — check your passport and payment once more.",
        reset: "Reset ticks", resetAsk: "Clear every tick?", resetAsk2: "Tap again to clear", done: "done"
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
        /* top-group filter inside the map (2026-12-26) */
        groupLabel: "Category",
        groupEmpty: function (n) { return "No " + n + " places in this region."; },
        groupEmptyHint: "Pick another category or region."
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
        seeAll: function (n) { return "See all " + n + " in tab 04"; },
        more: function (n) { return n + " more"; },
        close: "Close"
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
        worldHint: "Double-tap China or Japan on the map to go inside.",
        provinces: "Provinces",
        municipalities: "Municipalities",
        prefectures: "Prefectures",
        level: { country: "Country", province: "Province", municipality: "Municipality", prefecture: "Prefecture", city: "City", cityJp: "City / town", district: "District", districtJp: "Area", place: "Place" },
        placesUnit: "places",
        searchPh: "Search province, city, district or place (e.g. Shaanxi, Huangpu, Terracotta)",
        searchAria: "Search regions and places",
        clear: "Clear",
        noHit: "No matching region or place.",
        hitRegions: "Regions",
        hitPlaces: "Places",
        selected: "Selected",
        clearSel: "Clear all",
        unsel: function (l) { return "Remove " + l; },
        crumbAria: "Region path",
        placesHere: function (n) { return n + " places here"; },
        emptyPlaces: "No places registered here.",
        btn: "Regions",
        title: "Choose regions",
        kicker: "FIELD NOTE · REGIONS",
        close: "Close",
        reset: "Reset",
        tip: "Tap once to select, tap twice to go inside — applies at once.",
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
    state.region = regionLoad();
    if (state.region.length && regionCc(state.region[0]) !== D.meta.key) state.region = [];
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
  function klookReady() { var a = affKlook(); return !!(a.aid && a.search); }
  function klookCityUrl(key) {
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
    if (!a.aid || !p.klook) return "";
    return withAid(p.klook, a.aid);
  }
  function affNote() { return '<p class="tiny aff-note">' + esc(T.aff.note) + "</p>"; }
  function affEsim() { return (D.affiliate && D.affiliate.esim) || {}; }
  /* eSIM — a one-row affiliate card at the top of the checklist tab (02).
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
        '<div class="regionbar" id="regionbar">' + regionBarHtml() + "</div>" +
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
          '<p class="qtitle">' + esc(T.dock.searchTitle) + '</p>' +
          '<div class="findbox"><span class="mag" aria-hidden="true">⌕</span>' +
            '<input type="search" id="search" autocomplete="off" placeholder="' + esc(T.places.search) + '" aria-label="' + esc(T.places.search) + '">' +
            '<button type="button" class="sx" id="searchClear" aria-label="' + esc(T.places.clear) + '">✕</button></div>' +
          '<div class="qres" id="qResults"></div>' +
          '<p class="tiny" id="qHint"></p>' +
          '<div class="qfoot"><button type="button" class="btn sm primary" id="qGo"></button>' +
            '<button type="button" class="btn sm" id="qClose">' + esc(T.dock.close) + "</button></div>" +
        "</div>" +
        '<div class="fabb">' +
          '<button class="fab" id="fabSearch" type="button" aria-expanded="false" aria-controls="qPanel"><span class="ic" aria-hidden="true">🔎</span><span class="lb">' + esc(T.dock.search) + "</span></button>" +
          '<button class="fab" id="bbFb" type="button" data-fb-open><span class="ic" aria-hidden="true">✉️</span><span class="lb">' + esc(T.dock.feedback) + "</span></button>" +
          '<button class="fab itr-fab" id="itrOpen" type="button" aria-haspopup="dialog"><span class="ic" aria-hidden="true">🗣️</span><span class="lb">' + esc(T.itr.fab) + "</span></button>" +
        "</div></div>" +
      '<button class="totop" id="totop" type="button" aria-label="TOP">↑</button>' +
      dialogs();
    var pd = $("#placeDlg");
    /* Esc or a tap on the backdrop closes the dialog without closeDlg(): the tile map
       inside has to be taken down there too */
    if (pd) pd.addEventListener("close", function () { PM.teardown(); });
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
      var flag = k === "cn" ? "🇨🇳" : "🇯🇵";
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
    var g = D.guides.filter(function (x) { return state.cities.indexOf(x.city) >= 0; }).length;
    var cityLabel = state.cities.map(function (k) {
      var c = D.cities.filter(function (x) { return x.key === k; })[0]; return c ? c.name : k;
    }).join(" · ");
    $("#heroLead").innerHTML = T.tabLeads.money(
      { meta: D.meta, countPlaces: n, countGuides: g }, c).replace(/^/, "");
    $("#heroMeta").innerHTML =
      '<span class="pill">' + esc(cityLabel) + "</span>" +
      '<span class="pill"><b>' + nf(n) + "</b> " + (LANG === "en" ? "places" : "곳") + "</span>" +
      '<span class="pill"><b>' + g + "</b> " + (LANG === "en" ? "guides" : "편") + "</span>" +
      '<span class="pill">' + (LANG === "en" ? "6 tools" : "6가지 도구") + "</span>" +
      '<span class="pill">' + D.meta.currency.code + " " + nf(rate(), 1) + " KRW</span>";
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
  function moneyPanel() {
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
    paintFee();
    paintBudget();
    paintTrend();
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
      '<div class="totalrow"><span class="small">≈ ' + nf(sum * rate()) + " " + (LANG === "en" ? "KRW" : "원") + "</span><b>" + nf(sum * rate()) + "</b></div>";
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
      : (LANG === "en" ? " KRW" : "원");
    var sub = card.querySelector(".h3-sub");
    if (sub) sub.textContent = LANG === "en" ? "Last " + hist.length + " business days" : "최근 " + hist.length + "영업일";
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
  function ticketsPanel() {
    return '<div class="grouptabs" id="groupChips" role="group" aria-label="' + esc(T.places.groupAria) + '"></div>' +
        '<div class="rguide" id="regionGuide" hidden></div>' +
        '<div class="browse" id="browse">' +
        '<div class="browse-row" id="viewChips" role="group" aria-label="' + (LANG === "en" ? "How to list" : "보기 기준") + '">' +
          BROWSE_GROUPS.map(function (k) {
            return '<button type="button" class="bhead" data-view="' + k + '" data-group="' + k +
              '" aria-pressed="false" aria-expanded="false"><span class="bl">' + T.places.views[k] +
              '</span><span class="bv"></span><span class="caret" aria-hidden="true">▾</span></button>';
          }).join("") +
          '<button type="button" class="bhead bname" data-view="name" aria-pressed="false"><span class="bl">' +
            T.places.views.name + "</span></button>" +
        "</div>" +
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
  function matches(p) {
    if (!inGroup(p)) return false;
    if (state.cat !== "all" && p.cat !== state.cat) return false;
    if (state.area !== "all" && p.area !== state.area) return false;
    if (state.grade !== "all" && String(p.grade) !== state.grade) return false;
    if (!seasonOk(p)) return false;
    if (state.rateMin && (state.rating[p.id] || 0) < state.rateMin) return false;
    if (!state.q) return true;
    var hay = [p.name, p.local, p.desc, p.tip, p.area, p.cat, (p.tags || []).join(" "), p.priceNote].join(" ").toLowerCase();
    return state.q.toLowerCase().split(/\s+/).every(function (w) { return hay.indexOf(w) >= 0; });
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
  function spotCard(p) {
    var isSel = V2 ? planIds().indexOf(p.id) >= 0 : !!state.sel[p.id];
    return '<article class="spot" data-id="' + esc(p.id) + '">' +
      '<div class="spot-h"><span class="ic" aria-hidden="true">' + esc(catIcon(p.cat)) + "</span>" +
        '<div class="t"><b><button type="button" class="spot-name" data-open="' + esc(p.id) + '">' + esc(p.name) + "</button></b>" +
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

  /* a booking link sits right beside “add to route”: Klook now, Trip.com once its
     partner ID arrives. Both carry the affiliate ID, and both say AD on the button. */
  function bookingLink(p) {
    var out = "";
    var kurl = klookPlaceUrl(p);
    if (kurl) {
      out += '<a class="mini mini-book" href="' + esc(kurl) + '" target="_blank" rel="noopener sponsored" title="' +
        esc(T.aff.klookHint) + '">' + esc(T.places.bookKlook) + ' ↗<i class="ad-tag">' + esc(T.aff.label) + "</i></a>";
    }
    var t = affTrip();
    if (t.allianceid && t.search) {
      var turl = t.search + encodeURIComponent(p.kq || p.name || "");
      out += '<a class="mini mini-book" href="' + esc(tripUrl(turl)) + '" target="_blank" rel="noopener sponsored" title="' +
        esc(T.places.bookTrip) + '">' + esc(T.places.bookTrip) + ' ↗<i class="ad-tag">' + esc(T.aff.label) + "</i></a>";
    }
    return out;
  }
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
    var host = $("#filterHost");
    if (!host) return;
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
      html += '<div class="blist" data-list="' + k + '"' + (state.openGroup === k ? "" : " hidden") +
        '><div class="chips">' + chips + "</div></div>";
    });
    host.innerHTML = html;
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
    return [state.view, state.q || "", state.group, state.cat, state.area, state.grade, state.season, state.rateMin].join("|");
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
      var forceOpen = !!(state.q && state.q.trim()) || state.group !== "all" || state.cat !== "all" ||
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
    res.innerHTML = '<p class="tiny qcount">' + esc(T.dock.found(rows.length)) + "</p>" +
      top.map(function (p) {
        return '<button type="button" class="qrow" data-open="' + esc(p.id) + '"><span class="qn">' + esc(p.name) +
          '</span><small>' + esc(catName(p.cat)) + " · " + esc(areaName(p.area)) + "</small></button>";
      }).join("") +
      (rows.length > top.length ? '<p class="tiny qmore">' + esc(T.dock.more(rows.length - top.length)) + "</p>" : "");
    if (hint) hint.textContent = "";
  }
  function toggleSearch(force) {
    var p = $("#qPanel"), b = $("#fabSearch");
    if (!p) return;
    var open = typeof force === "boolean" ? force : p.hidden;
    p.hidden = !open;
    if (b) b.setAttribute("aria-expanded", open ? "true" : "false");
    if (open) {
      paintSearch();
      if ($("#search")) $("#search").focus();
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
        '<span class="k">' + esc(T.admin.kicker) + '</span><h3 id="adminDlgH">' + esc(T.admin.title) + "</h3></div>" +
        '<button class="dlg-x" data-close type="button" id="adminClose" aria-label="' + esc(T.admin.close) + '">✕</button></div>' +
        '<div class="dlg-body" id="adminDlgBody">' + adminBrowserHtml() + "</div>" +
        '<div class="dlg-foot admin-foot"><button type="button" class="btn" id="adminReset">' + esc(T.admin.reset) + "</button>" +
        '<span class="tiny admin-tip">' + esc(T.admin.tip) + "</span></div></dialog>" +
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
            '<span class="tt"><b>' + esc(q.name) + "</b><small>" + esc(r.why || "") + "</small></span></button>" +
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
        '<span class="tt"><b>' + esc(q.name) + "</b><small>" + esc(sub) + "</small></span>" +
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
    $("#placeDlg h3").innerHTML = esc(p.name) + "<small>" + esc(p.local || "") + "</small>";
    $("#placeDlgBody").innerHTML =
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
      recsBlock(p) + (klookPlaceUrl(p) ? affNote() : "");
    var aff = "";   /* the booking link now sits in the footer, next to 닫기 */
    var kurl = klookPlaceUrl(p);
    $("#placeDlgFoot").innerHTML =
      '<button type="button" class="btn primary" data-sel="' + esc(p.id) + '">' + ((V2 ? planIds().indexOf(p.id) >= 0 : state.sel[p.id]) ? T.places.onRoute : T.places.addRoute) + "</button>" +
      '<a class="btn" href="' + mapLink(p) + '" target="_blank" rel="noopener">' + T.places.openMaps + "</a>" +
      (kurl ? '<a class="btn" href="' + esc(kurl) + '" target="_blank" rel="noopener sponsored" title="' + esc(T.aff.klookHint) + '">' +
        esc(T.aff.klookFind) + ' ↗<i class="ad-tag">' + esc(T.aff.label) + "</i></a>" : "") +
      aff +
      '<button type="button" class="btn" data-close>' + T.places.close + "</button>";
    $("#revSave").addEventListener("click", function () {
      var v = $("#revBox").value.trim();
      if (v) state.note[p.id] = v; else delete state.note[p.id];
      lsSet("note", JSON.stringify(state.note));
      try { localStorage.setItem("xh_spot_review:" + p.id, v); } catch (e) {}
      this.textContent = "✓";
    });
    /* a partner opened from the list starts at the top of the new record */
    var body = $("#placeDlgBody");
    if (body) body.scrollTop = 0;
    hideBrokenPhoto();
    /* 장소별 별점·후기 API 가 이 팝업의 평균 배지를 붙일 수 있게 장소 id 를 남긴다 */
    dlg.setAttribute("data-fn-place", p.id);
    PM.el = $("#placeDlgBody .placemap"); PM.p = p;
    if (typeof dlg.showModal === "function") dlg.showModal(); else dlg.setAttribute("open", "");
    PM.fit();
    PM.live();
    if (window.FN_RATINGS) FN_RATINGS.refresh();
  }
  function mapLink(p) {
    if (D.meta.key === "jp") {
      return "https://www.google.com/maps/search/?api=1&query=" + p.lat + "," + p.lon;
    }
    return "https://uri.amap.com/marker?position=" + p.lon + "," + p.lat +
      "&name=" + encodeURIComponent(p.name) + "&coordinate=gaode&callnative=0";
  }
  function closeDlg(d) {
    if (!d) return;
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
    } else {
      media = '<img src="' + esc(p.img) + '" alt="' + esc(alt) + '" loading="lazy" decoding="async">';
    }
    return '<figure class="ph">' + media + '<figcaption>' + src + "</figcaption></figure>";
  }
  function hideBrokenPhoto() {
    var fig = $("#placeDlgBody .ph");
    if (!fig) return;
    var im = fig.querySelector("img");
    if (!im) return;                      /* 접촉판 배경은 브라우저가 알아서 비운다 */
    var hide = function () { fig.style.display = "none"; };
    im.addEventListener("error", hide);
    if (im.complete && im.naturalWidth === 0) hide();
  }
  function openFeedback() {
    var d = $("#fbDlg");
    if (!d) return;
    if (typeof d.showModal === "function") d.showModal(); else d.setAttribute("open", "");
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
  function modeRow(kind, d, best, url, bookText) {
    var badge = best === kind ? '<span class="badge g1">' + T.money.best + " </span>" : "";
    var btn = url ? '<a class="btn sm" href="' + esc(tripUrl(url)) + '" target="_blank" rel="noopener sponsored">' + bookText + "</a>" : "";
    return '<div class="row"><span class="n"><b>' + T.money[kind] + "</b> " + esc(d.dep) + " → " + esc(d.arr) +
      "<small>" + hm(d.h[0]) + "~" + hm(d.h[1]) + " · " + money(d.fare[0]) + "~" + money(d.fare[1]) +
      " · " + esc(d.n) + "</small></span><span class=\"v\">" + badge + btn + "</span></div>";
  }
  function linkCard(pair) {
    var l = pair.l, best = bestMode(l);
    var html = '<div class="card mt"><h3>' + esc(pair.a.name) + " ↔ " + esc(pair.b.name) + "</h3>";
    html += modeRow("rail", l.rail, best, l.url.rail, T.money.bookRail);
    if (l.air) html += modeRow("air", l.air, best, l.url.air, T.money.bookAir);
    else html += '<div class="row"><span class="n">' + T.money.air + "<small>" + T.money.noAir + "</small></span><span class=\"v\"></span></div>";
    return html + "</div>";
  }
  function originCard() {
    if (V2) return "";      /* the traveller card carries the flight now */
    var o = D.origin || {};
    var rows = Object.keys(o.entry || {}).filter(function (k) { return state.cities.indexOf(k) >= 0; }).map(function (k) {
      var e = o.entry[k];
      return '<div class="row"><span class="n"><b>' + T.money.intoCity + "</b> " + esc(o.label || "") + " → " + esc(e.arr) +
        "<small>" + esc(e.n) + "</small></span><span class=\"v\"><a class=\"btn sm\" href=\"" + esc(tripUrl(e.url)) +
        '" target="_blank" rel="noopener sponsored">' + T.money.book + "</a></span></div>";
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
            return '<div class="mitem"><div class="mim"><b>' + esc(it.t) + "</b>" +
              (it.d ? "<p>" + esc(it.d) + "</p>" : "") +
              (it.u ? '<span class="mi-url">' + esc(it.u) + "</span>" : "") +
              "</div>" + (links ? '<div class="mil">' + links + "</div>" : "") + "</div>";
          }).join("") + "</div></details>";
      }).join("") +
      (M.note ? '<p class="tiny" style="margin:9px 0 0">' + esc(M.note) + "</p>" : "") +
      "</section>";
  }
  function checkPanel() {
    return manualCard() + '<section class="card"><div class="ckprog"><span class="badge" style="font-size:11px">' + T.check.progress + '</span>' +
      '<span class="bar"><i id="ckBar"></i></span><b class="mono" id="ckPct">0%</b></div>' +
      '<p class="tiny" id="ckNext" style="margin:0 0 8px"></p>' +
      '<div class="chips"><button class="btn sm" id="ckReset" type="button">' + T.check.reset + "</button>" +
        '<span class="badge" id="ckScope"></span></div></section>' +
      '<div id="ckList"></div>';
  }
  function renderCheck() {
    var host = $("#ckList");
    if (!host) return;
    host.innerHTML = esimCard() + (D.checklist || []).map(function (g) {
      var done = g.items.filter(function (it) { return state.ck[it.id]; }).length;
      return '<section class="ckgrp"><h4>' + esc(g.group) + "<small>" + done + " / " + g.items.length + "</small></h4>" +
        g.items.map(function (it) {
          var links = (it.links || []).map(function (k) {
            return '<a class="ck-link" href="' + esc(k.u) + '" target="_blank" rel="noopener sponsored">' + esc(k.l || "↗") + " ↗</a>";
          }).join("");
          return '<div class="ckitem"><label class="ck' + (state.ck[it.id] ? " done" : "") + '"><input type="checkbox" data-ck="' + esc(it.id) + '"' +
            (state.ck[it.id] ? " checked" : "") + "><span><b>" + esc(it.label) + "</b>" +
            (it.note ? "<small>" + esc(it.note) + "</small>" : "") + "</span></label>" +
            (links ? '<div class="ck-links">' + links + "</div>" : "") + "</div>";
        }).join("") + "</section>";
    }).join("");
    paintCheckProgress();
  }

  function paintCheckProgress() {
    var total = (D.checklist || []).reduce(function (a, g) { return a + g.items.length; }, 0);
    var done = 0, next = "";
    (D.checklist || []).forEach(function (g) {
      g.items.forEach(function (it) { if (state.ck[it.id]) done++; else if (!next) next = it.label; });
    });
    var pct = total ? Math.round(done / total * 100) : 0;
    if ($("#ckBar")) $("#ckBar").style.width = pct + "%";
    if ($("#ckPct")) $("#ckPct").textContent = pct + "%";
    var scope = $("#ckScope");
    if (scope) {
      scope.textContent = (LANG === "en" ? "Applied to " : "적용 지역 ") + state.cities.map(cityName).join("·");
    }
    if ($("#ckNext")) $("#ckNext").innerHTML = next ? T.check.next + " · <b>" + esc(next) + "</b>" : "<b>" + T.check.allDone + "</b>";
    $$(".ckgrp").forEach(function (grp, gi) {
      var g = (D.checklist || [])[gi]; if (!g) return;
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
    var link = '<a class="btn sm" href="' + esc(tripUrl(flightSearch(homeCode, ap, back))) +
      '" target="_blank" rel="noopener sponsored">' + T.money.bookAir + "</a>";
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
      (l.mode === "drive" ? driveRowHtml(nodeOf(fromId), nodeOf(toId)) : "");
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
  function driveMapUrl(a, b) {
    if (D.meta.key === "cn") {
      return "https://uri.amap.com/navigation?from=" + a.lon + "," + a.lat + "," + encodeURIComponent(a.name || "") +
        "&to=" + b.lon + "," + b.lat + "," + encodeURIComponent(b.name || "") + "&mode=car";
    }
    return "https://www.google.com/maps/dir/?api=1&origin=" + a.lat + "," + a.lon +
      "&destination=" + b.lat + "," + b.lon + "&travelmode=driving";
  }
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
      "&countrycodes=" + (D.meta.key === "jp" ? "jp" : "cn") + "&q=" + encodeURIComponent(qv);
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
          (outRoute ? esc(outRoute.n) + " · " : "") + T.money.arriveNote + '</small></div><a class="btn sm" href="' + esc(tripUrl(flightSearch(state.depHome, outAp, false))) +
          '" target="_blank" rel="noopener sponsored">' + T.money.flightLink + "</a></div></section>";
      }
    } else if (state.depStart && entryInfo) {
      html += '<section class="day"><div class="day-h"><h4>' + T.money.departRow + "</h4><small>" +
        esc(state.depAirport) + " → " + esc(entryInfo.arr) + " · " + hm(entryInfo.h) + "</small></div>" +
        '<div class="planitem"><span class="no">✈</span><div class="n"><b>' + esc(state.depAirport) + " → " + esc(entryInfo.arr) + "</b><small>" +
        esc(entryInfo.n) + " · " + T.money.arriveNote + '</small></div><a class="btn sm" href="' + esc(tripUrl(entryInfo.url)) +
        '" target="_blank" rel="noopener sponsored">' + T.money.flightLink + "</a></div></section>";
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
        rows += '<div class="planitem"><span class="no">' + (i + 1) + '</span><div class="n"><b>' + esc(p.name) +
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
              (retRoute ? esc(retRoute.n) + " · " : "") + T.money.returnNote + '</small></div><a class="btn sm" href="' +
              esc(tripUrl(flightSearch(state.retHomeAp, retAp, true))) + '" target="_blank" rel="noopener sponsored">' + T.money.flightLink + "</a></div>";
          }
        } else if (state.retHome && exitInfo) {
          ret = '<div class="planitem"><span class="no">✈</span><div class="n"><b>' + T.money.returnRow + " · " +
            esc(exitInfo.arr) + " → " + esc(state.depAirport) + "</b><small>" + T.money.returnNote + '</small></div><a class="btn sm" href="' +
            esc(tripUrl(exitInfo.url)) + '" target="_blank" rel="noopener sponsored">' + T.money.flightLink + "</a></div>";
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
      '<div id="mvRouteTop"><div class="chips grouptabs mapgroups" id="mpGroups" role="group" aria-label="' + esc(T.places.groupAria) + '"></div>' +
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

  function meMsg(t) {
    var el = $("#mpMeMsg");
    if (el) el.textContent = t || "";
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
    if (mapLive()) {
      var m = window.MPT.map, z = m.getZoom();
      if (z < 14.5 || z > 16) z = 15;     /* a walkable scale, unless they are already there */
      try { m.setView([lat, lon], z, { animate: false }); } catch (e) {}
    } else {
      mpViewport = locViewport(lat, lon);
      mpView = { scale: 1, tx: 0, ty: 0 };
      renderMap(true);
    }
    placeMe();
    meMsg(T.map.meDone(acc ? Math.round(acc) : 0));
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
    if (state.mapDay >= state.planDays.length) state.mapDay = -1;   /* 일수가 줄었다 */
    /* 지역(위 지역 바)과 상위 카테고리(지도 안 선택)에 맞는 곳만 · 좌표 있는 곳은 빠짐없이 */
    var list = state.places.filter(function (p) { return p.lat && p.lon && inGroup(p); });
    if (!list.length) {
      $$(".pin", stage).forEach(function (p) { p.remove(); });
      $$(".vpin", stage).forEach(function (p) { p.remove(); });
      var em0 = $("#mpEmpty");
      if (!em0) {
        em0 = document.createElement("div");
        em0.id = "mpEmpty"; em0.className = "mp-empty"; em0.setAttribute("role", "status");
        stage.appendChild(em0);
      }
      em0.innerHTML = '<span class="emic" aria-hidden="true">🗺️</span><b>' + esc(T.map.groupEmpty(groupName(state.group))) +
        "</b><span>" + esc(T.map.groupEmptyHint) + "</span>";
      var ch0 = $("#mpChips"); if (ch0) ch0.innerHTML = "";
      renderLegs();
      paintGroupUI();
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
      b.addEventListener("click", function () {
        if (V2) { if (planIds().indexOf(p.id) < 0) togglePlan(p.id); }
        else if (!state.sel[p.id]) toggleSel(p.id);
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
      /* 지도 밖에서 고르기 — 보기 기준과 상관없이 늘 이름순(가나다/abc) */
      var onRoute = planIds();            /* the same list the pins, legs and ticket tab use */
      chips.innerHTML = state.places.filter(inGroup).slice().sort(function (a, b) {
        return sortName(a).localeCompare(sortName(b), LOCALE, { numeric: true, sensitivity: "base" }) ||
          String(a.local || "").localeCompare(String(b.local || ""));
      }).map(function (p) {
        var idx = V2 ? onRoute.indexOf(p.id) : state.order.indexOf(p.id);
        var on = idx >= 0;
        return '<button type="button" class="chip" data-pin-chip="' + esc(p.id) + '" aria-pressed="' + (on ? "true" : "false") + '">' +
          (on ? '<b class="ord">' + (idx + 1) + "</b> " : "") +
          (state.cities.length > 1 ? '<span class="tiny">' + esc(cityName(p.city)) + "</span> " : "") + esc(p.name) + "</button>";
      }).join("");
    }
    renderLegs();
    renderLinks();
    applyTransform();
    if (window.MPT) window.MPT.show(mpBounds, !!force);
    paintWorld();
    paintGroupUI();
    placePins();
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
      world.innerHTML = roads + (line ? '<polyline points="' + line + '" fill="none" stroke="#fff" stroke-width="5.4" stroke-linejoin="round" stroke-linecap="round" opacity=".75"/>' +
        '<polyline points="' + line + '" fill="none" stroke="var(--red2)" stroke-width="2.8" stroke-dasharray="8 7" stroke-linecap="round" opacity=".95"/>' : "");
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
    world.innerHTML = '<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="rgba(210,226,224,.55)"/>' + grid + drawnRoads + route;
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
  function pickMapImage() {
    if (!mpBounds) return null;
    var pool = [];
    D.cities.forEach(function (c) {
      if (state.cities.indexOf(c.key) < 0) return;
      (c.map && c.map.img || []).forEach(function (im) { pool.push(im); });
    });
    if (!pool.length) return null;
    if (mpBounds.city) {
      var c = D.cities.filter(function (x) { return x.key === mpBounds.city; })[0];
      var own = (c && c.map && c.map.img) || [];
      if (own.length) {
        /* the tightest picture of that city that still covers the view */
        var best = null;
        own.forEach(function (im) {
          if (im.lon0 <= mpBounds.lon0 && im.lon1 >= mpBounds.lon1 && im.lat0 <= mpBounds.lat0 && im.lat1 >= mpBounds.lat1) {
            var area = (im.lon1 - im.lon0) * (im.lat1 - im.lat0);
            if (!best || area < best.__area) { best = im; best.__area = area; }
          }
        });
        return best || own[own.length - 1];
      }
    }
    var cover = null, widest = null, wideArea = 0;
    pool.forEach(function (im) {
      var area = (im.lon1 - im.lon0) * (im.lat1 - im.lat0);
      if (area > wideArea) { widest = im; wideArea = area; }
      if (im.lon0 <= mpBounds.lon0 + 1e-6 && im.lon1 >= mpBounds.lon1 - 1e-6 &&
          im.lat0 <= mpBounds.lat0 + 1e-6 && im.lat1 >= mpBounds.lat1 - 1e-6) {
        if (!cover || area < cover.__area) { cover = im; cover.__area = area; }
      }
    });
    /* 어떤 그림도 이 화면을 다 덮지 못하면(가고시마 1000곳처럼 섬까지 넓어진 권역에서)
       가장 넓은 그림을 제자리에 깔아 둔다 — 배경이 통째로 비는 것보다 낫다 */
    return cover || widest;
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
          (!l2.inter && l2.mode === "drive" ? driveRowHtml(stops[i - 1], stops[i]) : "");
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
          (!l3.inter && l3.mode === "drive" ? driveRowHtml(stops[j - 1], stops[j]) : "");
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
      out.push({ id: p.id, name: p.name, cat: p.cat, grade: p.grade, lat: p.lat, lon: p.lon, m: m });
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
          '<span class="msrow-n"><b>' + esc(p.name) + "</b><small>" + esc(catName(p.cat)) + " · " + esc(msDist(p.m)) + "</small></span></button>" +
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
    var body = $("#msBody");
    if (body) body.scrollTop = 0;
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
    if (typeof dlg.showModal === "function") dlg.showModal();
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
      if (typeof d.showModal === "function") d.showModal(); else d.setAttribute("open", "");
      var body = $("#itrDlg .itr-body"); if (body) body.scrollTop = 0;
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

  /* ---------------------------------------------------------------- region picker (2026-12-26 v2.2.0) */
  /* 4단계 행정구역(세계 → 국가 → 성·직할시 → 시 → 구·현/지구)을 상단 «지역 선택» 팝업에서 고른다.
       · 한 번 탭 = 선택 / 해제 토글 — 이미 선택된 것을 다시 누르면 기다리지 않고 즉시 해제
       · 두 번 탭 = 하위 그룹으로 이동 (최하위 장소는 상세 시트 열기)
       · 검색 결과를 누르면 그 지역/장소로 즉시 이동
       · 고르거나 해제하는 즉시 상단 바(국가 | 시 | 구)와 아래 본문(장소 목록·동선 지도)에 반영
       · 선택은 탭을 옮겨도 그대로 남고, 사용자가 다시 눌러 해제하거나 «초기화»할 때만 사라진다
     세계지도는 hub.js 안에 인라인한 경량 SVG(자연지리 110m, 30KB)라 CDN·미니앱에서도 끊기지 않는다. */

  var ADMIN_WORLD = {"view":[360,210],"land":"M360,148 360,149 359,149 359,149 360,148ZM358,150 359,150 359,151 357,151 358,150 358,150ZM214,126 218,129 219,131 219,133 219,134 219,137 220,139 217,142 215,141 214,138 211,137 209,133 209,131 211,129 210,126 214,126ZM171,83 171,86 168,86 168,90 167,90 167,93 163,93 163,93 163,93 165,92 166,89 167,88 169,84 171,84 171,83ZM57,52 53,49 52,47 51,46 51,45 49,44 50,42 48,41 45,36 43,37 41,35 39,35 39,21 43,22 46,21 50,20 51,21 52,20 54,21 56,20 56,22 59,21 65,22 66,23 65,24 67,24 70,24 71,25 72,24 71,23 72,23 74,22 76,24 79,24 82,24 81,23 82,23 84,23 84,25 85,24 85,24 86,22 84,21 84,19 85,18 87,19 88,20 88,21 89,21 89,23 91,22 92,23 92,24 93,25 94,23 94,21 97,21 99,22 98,23 99,25 97,26 94,26 93,28 89,30 89,31 88,31 86,34 85,37 87,37 88,40 89,40 95,42 98,43 98,45 100,48 101,46 100,43 102,43 103,41 103,38 101,37 103,36 102,32 106,32 109,34 110,34 111,37 112,38 114,37 115,35 119,40 118,41 123,43 123,45 124,45 124,47 120,50 114,50 109,55 111,53 115,51 116,52 115,53 116,56 117,57 118,56 119,55 120,56 119,57 114,60 114,58 116,57 113,57 112,57 112,55 111,54 108,58 105,58 103,60 101,60 101,61 98,63 97,62 98,60 97,57 92,53 88,53 86,52 85,51 85,52 57,52ZM96,32 98,31 97,32 96,32ZM100,17 99,15 102,15 104,17 100,17ZM86,13 86,14 83,13 85,12 86,13ZM83,8 84,8 84,9 82,9 81,8 83,8ZM92,14 88,14 87,12 86,11 83,11 83,10 88,11 89,11 89,12 91,12 99,12 100,13 98,14 92,14ZM69,9 70,9 68,10 66,9 69,9ZM69,8 70,8 67,8 69,8ZM124,48 123,51 124,50 125,50 124,51 127,51 126,52 127,52 127,54 127,55 126,55 126,54 125,55 124,55 125,54 124,54 121,54 121,52 123,49 124,48 124,48ZM96,28 100,30 99,30 97,29 94,31 94,30 93,30 94,30 94,27 96,28ZM101,17 102,17 106,18 106,19 108,18 111,20 113,22 111,23 115,24 117,25 118,25 116,28 113,26 112,26 112,27 115,29 115,30 115,32 111,30 114,33 109,31 105,29 102,29 101,29 102,28 106,27 106,26 107,25 107,24 103,22 104,22 101,20 99,21 91,20 90,20 92,19 90,19 90,17 92,15 94,15 93,16 94,17 95,16 98,15 99,17 99,18 101,17ZM85,15 89,15 86,18 85,18 84,16 85,15ZM57,12 61,10 64,9 63,11 59,12 57,12ZM47,44 48,44 48,46 49,47 47,45 47,44 47,44ZM75,7 79,8 80,9 75,8 76,8 75,7ZM56,52 54,52 52,50 52,49 54,50 56,52ZM58,14 62,15 64,16 61,17 60,19 57,19 54,18 56,15 55,14 58,14ZM72,12 74,12 74,13 74,13 68,14 66,14 68,13 62,13 65,11 71,13 70,11 70,11 71,11 72,12ZM73,16 75,17 76,19 79,21 79,21 77,21 78,22 78,23 74,22 67,23 66,22 64,22 63,21 68,20 62,20 62,19 64,19 61,18 62,17 65,16 66,16 65,17 68,16 69,17 70,16 72,18 72,18 72,16 73,16ZM80,17 78,16 80,15 83,15 82,16 83,17 83,18 81,19 78,17 78,17 80,17ZM73,15 76,16 75,17 73,15ZM82,11 82,11 82,13 80,13 79,13 79,12 77,12 77,11 82,11ZM84,5 86,4 85,4 88,4 92,5 94,7 91,8 87,8 86,8 87,7 85,7 83,6 84,5ZM88,3 94,2 97,2 98,2 101,1 118,2 112,4 115,4 109,6 103,7 104,7 104,7 105,8 100,10 102,11 99,12 91,11 90,10 92,10 92,9 95,10 92,8 95,7 93,6 98,5 92,5 88,3ZM105,24 103,25 103,24 104,23 105,24 105,24ZM84,21 84,22 84,23 80,22 82,20 84,21ZM116,55 116,55 118,56 117,56 116,56 116,55ZM57,52 85,52 85,51 86,52 88,53 92,53 97,57 98,60 97,62 97,63 101,61 101,60 103,60 105,58 108,58 111,54 112,55 112,57 113,58 110,60 109,62 110,63 106,64 108,64 106,64 105,67 104,66 105,67 104,69 104,66 104,68 103,68 104,68 104,72 99,78 100,84 100,87 99,87 98,86 96,80 95,80 94,79 90,80 91,81 87,80 85,81 83,83 82,86 81,85 79,81 78,80 77,81 76,81 73,77 69,78 65,76 63,76 61,74 59,73 56,65 56,57 55,53 57,53 57,55 57,52ZM25,95 25,95 24,96 24,95 24,94 25,95ZM14,35 14,36 13,35 14,35ZM27,38 28,39 26,40 25,39 27,38ZM39,21 39,35 41,35 43,37 45,36 48,41 50,42 49,43 48,42 46,38 43,38 40,36 33,34 32,34 32,36 28,37 29,34 30,34 29,34 26,36 27,37 26,38 22,41 15,44 22,39 23,37 21,38 20,37 18,37 18,36 17,36 16,36 15,35 14,33 14,32 15,31 17,31 19,30 18,29 19,28 15,29 12,27 16,26 16,26 16,27 18,26 13,23 14,22 16,22 18,20 23,19 26,20 39,21ZM8,30 11,31 10,31 8,31 8,30ZM267,51 266,53 265,55 263,54 262,57 260,58 261,60 260,62 259,61 254,60 253,61 251,61 249,64 247,63 246,61 245,60 242,60 239,57 236,58 236,63 234,62 233,62 233,61 231,60 230,58 231,58 231,57 233,57 233,55 231,55 229,56 228,54 226,53 228,50 229,50 229,49 231,48 232,48 236,49 237,49 240,49 241,49 242,48 240,47 242,46 241,45 241,44 245,44 249,42 251,43 251,44 254,44 253,45 257,44 257,44 260,49 261,48 262,49 263,49 266,51 267,51 267,51ZM236,63 236,58 239,57 242,60 245,60 246,61 247,63 248,63 248,64 251,62 250,63 253,64 252,65 251,65 251,64 249,64 249,66 248,66 248,68 248,69 247,69 247,68 244,67 242,65 242,63 240,63 240,62 239,61 237,62 237,63 236,63ZM321,128 325,130 326,132 328,133 327,135 331,140 328,139 326,136 325,136 323,136 323,138 323,138 321,138 321,128ZM333,130 333,131 331,128 333,130ZM331,133 330,134 328,133 330,132 330,132 330,132 331,132 332,130 332,130 332,131 331,133ZM335,132 336,134 336,134 335,132 335,132ZM321,128 321,138 320,136 318,137 319,135 318,132 314,129 313,130 312,128 314,128 312,127 311,126 312,125 314,125 314,128 315,129 317,127 321,128ZM305,137 304,139 304,140 304,138 305,137ZM298,118 297,119 299,123 298,123 298,125 297,126 296,130 296,130 295,130 293,129 292,129 292,129 290,129 289,124 290,121 291,123 293,122 294,122 295,122 296,118 298,118ZM309,128 310,129 311,130 308,129 308,128 309,128ZM307,130 306,129 307,129 307,130ZM308,121 309,123 308,126 307,123 308,121ZM303,123 305,122 304,124 300,124 300,125 301,126 303,125 302,127 303,132 303,133 302,132 303,131 301,131 301,128 300,129 300,132 300,133 299,129 299,128 300,124 301,122 303,123ZM300,139 299,138 300,138 301,139 300,139ZM301,137 303,136 303,137 300,137 301,136 301,137ZM298,137 299,137 297,138 298,136 298,137ZM288,134 289,134 291,134 291,134 293,134 293,135 296,137 295,137 285,134 286,133 288,134ZM284,126 285,128 286,129 286,133 285,133 283,130 279,122 275,116 277,116 281,121 282,121 282,122 284,124 283,125 284,126ZM111,202 112,204 115,205 114,206 111,205 111,202ZM122,169 122,175 123,176 123,179 122,181 121,181 118,182 118,184 117,185 115,185 115,186 116,187 116,186 117,187 115,189 114,191 113,192 112,193 114,194 114,195 111,199 112,202 108,201 108,199 107,199 107,197 108,196 109,190 108,187 109,182 109,181 109,178 110,175 109,171 110,166 112,164 112,160 113,160 114,157 115,157 116,158 116,157 117,157 119,160 122,161 121,164 124,165 126,162 126,164 122,169ZM111,202 111,205 113,205 112,206 109,206 105,202 109,204 110,203 111,202ZM110,150 112,153 111,154 112,158 113,158 113,160 112,160 112,164 110,166 109,171 110,175 109,178 109,181 109,182 108,187 109,190 108,196 107,197 107,199 108,199 108,201 111,202 109,202 109,204 105,202 104,196 106,194 104,193 105,192 106,189 107,190 107,187 107,187 106,188 106,188 107,182 106,179 109,172 109,167 110,156 110,151 110,150ZM209,131 211,137 209,137 208,142 210,142 210,144 209,144 207,141 207,142 204,140 202,141 202,135 200,134 199,136 197,136 196,133 192,133 192,133 194,131 195,132 196,129 196,127 198,125 199,118 199,117 202,118 203,117 206,116 207,116 208,118 210,117 211,121 210,123 209,128 209,131ZM222,127 221,125 221,120 222,118 225,117 229,110 229,107 231,106 231,111 229,116 222,127ZM219,131 218,129 214,126 215,121 214,118 215,116 216,118 218,119 220,119 221,118 222,118 221,120 221,125 222,127 220,128 219,131ZM205,112 203,111 204,109 202,106 203,101 204,101 204,95 205,95 205,92 217,92 217,97 218,98 217,99 216,104 214,109 214,111 213,106 212,107 212,108 211,110 210,109 209,110 207,110 206,109 205,109 204,111 205,112ZM204,95 204,101 203,101 202,106 203,108 201,110 199,111 198,113 195,113 195,111 194,110 194,109 195,109 195,105 194,104 194,103 194,101 195,100 196,94 195,90 196,90 204,95ZM108,95 108,98 106,97 108,97 107,95 108,95ZM108,98 108,95 110,95 112,97 111,97 109,97 109,98 108,98ZM359,19 360,18 360,19 359,19ZM229,56 227,58 229,62 228,63 225,61 220,60 217,57 218,56 218,55 219,55 218,55 218,54 220,53 220,51 215,49 214,47 212,47 211,46 213,45 211,43 211,42 208,41 207,39 207,37 209,35 208,35 212,31 210,30 210,29 210,28 210,27 209,25 210,24 208,23 209,22 212,21 217,22 221,24 221,25 218,27 213,26 215,27 215,29 217,30 217,28 217,28 220,29 220,28 220,27 222,26 224,27 225,26 223,23 226,23 227,24 226,24 226,25 226,26 234,22 234,22 233,23 239,22 240,23 241,22 240,21 241,21 244,21 249,24 249,23 248,22 247,22 247,19 250,16 253,17 253,17 252,19 253,20 253,22 254,23 251,26 252,26 255,24 254,23 255,22 254,22 254,21 254,20 253,19 255,18 255,17 256,17 255,19 256,19 256,18 258,17 260,17 262,18 261,15 267,15 266,14 267,13 273,12 277,12 281,11 282,10 284,9 286,10 285,10 287,10 287,11 291,11 294,12 294,13 289,15 293,15 294,16 296,15 303,16 303,15 307,15 309,16 309,17 308,18 311,20 312,18 314,19 320,19 319,17 320,16 330,17 333,19 339,19 340,20 340,21 341,22 348,21 350,23 351,22 350,21 350,21 356,21 360,22 360,28 357,29 359,31 359,32 357,32 354,33 350,36 349,35 346,36 346,35 344,36 342,38 343,39 343,41 342,41 342,42 342,43 340,44 340,46 339,46 338,47 337,49 335,42 336,40 337,39 338,38 344,34 344,32 343,32 343,33 340,35 339,33 337,33 334,36 335,37 331,37 331,36 330,36 329,37 322,37 315,43 317,43 318,45 319,44 320,44 321,46 320,53 315,60 314,61 312,60 311,62 311,58 313,57 315,53 311,54 309,51 308,51 306,46 304,45 301,45 300,46 301,47 299,50 298,51 294,50 291,52 288,51 287,50 284,50 282,50 282,48 279,47 277,51 272,49 267,51 267,51 266,51 263,49 262,49 261,48 260,49 257,44 257,44 253,45 254,44 251,44 251,43 249,42 245,44 241,44 241,45 242,46 240,47 242,48 241,49 240,49 237,49 236,49 232,48 231,48 229,49 229,50 228,50 226,53 228,54 229,56ZM274,4 276,4 278,5 280,6 280,8 275,7 271,5 274,4ZM283,7 285,8 285,8 279,9 281,7 283,7ZM319,12 325,12 324,14 319,14 317,13 318,12 319,12ZM328,13 331,13 330,14 326,13 328,13ZM320,16 322,15 324,16 320,16ZM225,5 232,5 228,6 227,6 227,5 225,5ZM203,44 200,44 201,43 203,43 203,44ZM234,15 236,14 236,13 241,11 248,10 249,11 238,14 235,17 236,18 238,20 234,20 233,19 232,19 231,18 232,17 232,17 234,15 234,15ZM323,45 325,52 323,51 323,53 324,56 323,55 322,56 322,45 323,44 323,45ZM5,25 5,26 6,26 5,25 8,25 10,27 7,27 7,29 4,28 4,28 2,28 1,26 0,27 1,28 0,28 0,22 5,25ZM1,19 0,19 0,18 2,19 1,19ZM213,56 217,57 214,59 214,58 212,57 213,56ZM119,201 121,200 122,200 121,201 120,201 119,202 119,201ZM195,6 197,6 202,7 199,8 197,11 196,11 194,10 195,9 191,8 190,6 193,6 195,6ZM211,21 209,22 209,21 208,20 206,21 205,23 201,22 200,22 200,23 198,23 198,24 197,24 194,28 194,30 193,29 192,31 193,34 192,35 191,37 190,36 188,38 187,38 186,38 185,33 191,29 195,24 199,21 203,20 205,19 208,19 211,20 210,20 211,21ZM207,6 206,7 203,7 197,5 203,5 207,6ZM205,9 202,10 201,9 201,9 201,8 203,8 205,9ZM133,2 141,1 153,1 159,2 148,3 155,3 157,3 158,3 157,4 164,3 167,3 168,4 160,6 162,6 160,8 160,9 162,10 158,11 160,12 160,13 159,13 161,14 158,14 160,15 159,16 156,16 158,17 155,17 158,19 158,20 156,20 154,19 155,20 154,20 158,21 152,23 148,23 146,26 140,27 139,30 137,32 138,33 137,35 135,35 134,34 132,34 128,30 126,25 127,23 129,23 129,21 127,22 125,21 126,19 129,20 126,18 124,18 125,17 121,13 119,12 111,12 109,10 113,10 107,9 107,8 114,7 115,6 112,6 118,4 117,3 123,3 127,3 130,2 135,3 133,3 133,2ZM249,196 251,197 250,198 249,198 249,196ZM305,137 307,137 305,138 305,137ZM196,166 197,166 198,167 200,166 200,161 201,164 202,164 203,162 204,162 206,162 207,159 209,157 211,157 212,162 211,162 211,164 211,165 213,164 212,166 208,173 206,174 203,174 200,176 199,175 198,172 198,171 196,166ZM209,167 209,169 208,170 207,168 208,167 209,167ZM63,76 65,76 69,78 73,77 76,81 77,81 78,80 79,81 81,85 83,86 82,92 84,96 86,97 89,96 90,93 93,92 92,97 92,97 91,98 89,98 89,99 90,100 88,100 88,103 86,101 85,100 83,101 76,97 75,96 74,91 68,81 67,78 65,77 65,80 68,85 69,88 71,90 70,90 68,88 68,86 65,83 66,82 64,81 63,76ZM122,169 124,170 127,173 126,175 125,176 122,175 122,174 122,169ZM127,174 126,172 123,169 122,169 126,164 126,163 126,162 125,162 126,160 125,160 124,157 122,157 123,151 122,148 120,148 119,145 116,143 115,141 115,139 113,139 112,141 109,141 110,138 108,139 107,138 106,135 107,132 109,131 110,131 111,126 110,123 111,123 110,122 112,121 113,123 114,123 117,121 116,121 115,118 117,119 120,116 120,118 120,120 121,122 123,121 124,122 124,121 127,121 129,118 130,122 130,124 131,125 131,126 132,125 135,127 135,128 137,128 140,128 143,131 144,132 145,135 145,138 141,144 141,151 139,157 138,158 135,159 132,161 132,162 131,167 127,174ZM110,140 112,141 113,139 115,139 115,141 116,143 119,145 120,148 122,148 123,151 122,154 121,153 118,153 117,157 116,157 116,158 115,157 114,157 112,158 111,154 112,153 110,150 111,143 110,140ZM110,131 109,131 107,132 106,135 107,138 108,139 110,138 109,141 110,140 111,143 111,146 111,149 110,151 104,146 100,135 99,133 99,131 100,129 100,131 101,132 101,131 102,129 104,127 105,124 107,128 109,128 110,128 109,130 110,131ZM113,122 112,121 110,122 111,123 110,123 111,126 110,131 109,130 110,128 109,128 107,128 105,124 103,124 101,122 103,119 102,114 103,112 104,110 105,108 107,108 108,106 109,106 107,109 107,111 108,114 110,114 111,115 113,115 112,120 113,122ZM103,111 102,114 101,111 100,112 100,113 99,114 98,112 97,112 97,110 99,111 101,110 103,111ZM97,110 97,112 95,109 95,110 94,110 94,108 94,108 96,108 97,110ZM96,108 94,108 92,105 95,102 97,102 96,108ZM97,102 95,102 93,105 92,104 91,103 92,101 95,101 97,102ZM91,103 92,104 92,105 90,104 91,103ZM88,103 88,100 90,100 89,99 89,98 91,98 91,101 92,101 91,103 90,104 88,103ZM91,98 92,97 91,101 91,98ZM119,117 119,118 117,119 115,118 116,121 117,121 114,123 112,120 113,115 111,115 110,114 108,114 108,113 108,112 107,111 108,107 109,107 108,107 108,111 109,110 109,108 110,107 110,106 112,109 114,108 115,109 116,108 118,108 117,109 118,110 120,112 119,115 119,117ZM123,121 121,122 120,122 120,117 119,115 120,112 123,115 122,118 123,121ZM125,121 124,121 124,122 123,121 122,119 122,118 123,115 126,116 125,121ZM128,118 127,121 125,121 126,116 128,118ZM186,51 188,52 187,54 186,55 187,60 187,60 183,61 183,61 182,62 178,61 179,56 177,54 176,53 175,52 178,52 178,51 179,51 181,50 182,49 183,49 184,50 186,51ZM189,61 189,61 189,63 189,61ZM105,124 104,127 102,129 101,131 101,132 100,131 100,128 100,128 100,128 99,128 99,126 100,123 101,122 105,124ZM114,97 114,98 113,98 113,97 114,97ZM102,97 104,98 102,98 102,97 102,97ZM98,90 102,91 106,95 102,95 103,94 101,92 98,91 98,91 95,92 98,90ZM211,157 208,156 205,150 207,151 209,148 210,147 213,149 213,154 211,157ZM209,157 207,159 206,162 204,162 203,162 201,164 200,161 200,157 201,156 201,151 203,151 204,151 205,150 208,156 209,157ZM200,161 200,166 198,167 197,166 196,166 195,164 194,157 192,150 193,149 194,150 198,150 199,151 201,151 204,150 205,150 204,151 203,151 201,151 201,156 200,157 200,161ZM163,104 162,102 164,100 165,100 168,103 168,106 163,106 163,105 166,104 165,104 163,104ZM168,106 168,103 168,101 174,101 174,87 175,87 183,95 183,96 184,96 184,101 179,102 177,104 176,104 174,109 174,109 172,109 171,106 170,107 168,106ZM163,93 163,93 167,93 167,90 168,90 168,86 171,86 171,84 175,87 174,87 174,101 168,101 168,103 165,100 164,100 164,95 163,93ZM183,115 182,115 182,111 181,109 181,107 183,106 184,108 183,112 183,115ZM195,90 196,94 195,100 194,101 194,103 194,104 195,105 194,106 193,104 192,105 191,104 189,105 188,104 187,105 185,104 184,104 184,107 183,106 182,107 182,106 181,105 180,102 184,101 184,96 192,90 194,91 195,90ZM183,115 183,112 184,109 184,106 184,104 185,104 187,105 188,104 189,105 191,104 192,105 193,104 195,106 192,114 191,114 190,114 189,117 187,118 186,118 184,115 183,115ZM194,105 195,109 194,109 194,110 195,113 194,117 196,120 196,122 194,121 190,121 190,120 188,118 189,115 190,114 191,114 192,114 194,107 194,105ZM181,108 182,115 181,115 180,108 181,108ZM180,108 181,115 178,117 177,117 177,115 177,112 177,108 180,108ZM172,109 174,109 176,110 177,110 177,117 175,117 172,118 172,116 171,115 172,109ZM166,106 170,107 171,106 171,106 172,112 171,113 170,112 169,112 169,109 168,110 167,111 165,109 165,108 166,107 166,106ZM163,106 166,106 166,107 165,108 163,106ZM172,113 172,118 169,114 170,112 170,112 171,113 172,113ZM167,111 168,110 169,109 170,112 169,114 167,113 167,111ZM175,109 176,104 177,104 179,102 180,102 181,105 182,106 182,107 181,108 177,108 177,110 176,110 175,109ZM207,116 204,117 203,117 202,118 199,117 198,119 197,119 196,121 194,117 195,115 195,113 198,113 199,111 201,110 203,108 203,111 207,116ZM198,119 198,125 196,127 196,129 195,132 194,131 193,131 193,131 192,132 191,130 192,129 191,128 193,127 194,128 194,126 194,124 194,122 193,122 193,121 196,122 197,119 198,119ZM191,121 193,121 193,122 194,122 194,124 194,126 194,128 193,127 191,128 192,129 191,130 189,126 189,123 191,123 191,121ZM190,121 191,121 191,123 189,123 190,121ZM211,137 213,139 213,145 213,145 210,146 210,147 209,148 207,151 205,150 203,150 202,148 202,143 204,143 204,140 206,142 207,141 209,144 210,144 210,142 208,142 208,138 209,137 211,137ZM213,138 214,138 214,139 215,144 216,146 216,148 215,149 214,148 214,146 213,145 213,140 213,138ZM215,141 217,141 220,139 221,146 219,149 217,150 215,153 215,160 213,162 213,164 212,164 211,157 213,154 213,149 210,148 210,146 213,145 214,146 214,148 215,149 216,148 216,146 215,144 215,141ZM212,164 211,165 211,164 211,162 212,162 212,164ZM193,131 192,133 192,132 193,131 193,131ZM192,133 196,133 197,136 199,136 200,134 202,135 202,141 203,140 204,141 204,143 202,143 202,148 203,150 201,151 199,151 198,150 194,150 193,149 192,150 192,146 194,141 192,133ZM210,128 211,129 209,131 209,128 210,128ZM216,76 215,77 215,78 215,81 214,78 215,75 216,75 216,76ZM216,75 215,75 216,73 216,75ZM230,143 230,147 230,147 227,161 225,162 224,161 223,158 224,153 224,150 224,148 226,148 228,146 229,142 230,143ZM163,104 165,104 166,104 163,105 163,104ZM189,79 189,77 188,74 188,70 190,69 190,69 190,70 191,69 191,73 190,73 191,75 189,79ZM171,84 171,82 175,80 176,79 176,77 179,77 178,72 179,71 181,70 188,70 188,74 189,77 190,81 189,86 190,88 191,88 192,90 186,95 183,96 183,95 171,84ZM216,76 216,76 217,76 219,75 219,77 217,78 218,79 216,81 215,81 216,76ZM232,88 234,89 236,86 236,87 236,87 235,91 232,90 232,88ZM231,88 231,86 232,87 231,88 231,88ZM228,80 228,82 228,82 227,81 227,80 228,80ZM219,77 219,75 221,73 221,70 223,69 225,69 226,71 225,74 227,76 229,80 227,80 227,81 225,81 222,78 219,77ZM235,91 236,87 236,87 240,91 238,94 238,96 235,99 233,100 232,96 235,95 236,92 235,91ZM283,106 282,104 283,103 284,103 286,104 286,103 287,103 287,106 286,107 286,108 283,109 283,106ZM285,103 283,103 282,104 283,106 281,106 281,104 280,104 279,111 280,111 280,113 282,115 281,116 278,112 280,107 278,102 279,100 277,97 278,95 280,94 281,94 281,95 281,95 281,98 282,97 284,97 286,101 285,103ZM287,103 286,103 286,104 285,103 286,101 284,97 282,97 281,98 281,95 281,95 280,94 281,93 282,93 282,91 282,91 283,94 284,94 285,95 284,96 285,97 287,101 287,103ZM280,94 278,95 277,97 279,100 278,102 280,107 279,110 279,105 277,99 275,101 274,101 274,97 272,92 273,91 273,89 274,89 275,85 276,84 277,84 277,82 278,82 279,84 279,86 278,87 278,89 279,89 280,90 279,92 280,92 281,92 280,94ZM284,109 286,108 286,107 287,106 288,102 285,97 284,96 285,95 284,94 283,94 282,91 285,90 288,92 286,96 289,102 289,107 285,112 285,110 284,109ZM311,62 310,64 308,65 308,67 305,69 305,68 305,66 304,65 307,62 308,63 308,62 310,61 311,62ZM306,68 308,67 309,70 309,72 307,73 306,73 306,70 307,70 306,68ZM268,51 272,49 277,51 279,47 282,48 282,50 284,50 287,50 288,51 291,52 294,50 297,50 296,54 298,53 300,55 300,55 297,55 293,58 292,58 291,58 292,60 290,61 285,63 281,61 276,61 275,59 271,57 271,55 270,54 268,52 268,51ZM277,82 277,84 276,84 275,85 273,92 272,89 272,90 271,89 272,87 270,87 270,86 269,85 268,86 269,87 268,88 269,88 269,92 267,92 266,94 265,95 262,100 260,101 260,109 258,112 257,111 254,101 253,93 250,93 248,89 249,88 251,88 250,84 251,83 252,83 255,77 254,73 254,73 257,73 258,72 259,73 259,78 261,80 260,82 265,85 268,85 268,83 269,83 269,84 270,85 272,85 272,83 275,81 275,81 276,81 276,82 277,82ZM273,92 272,94 271,91 270,90 270,92 269,92 269,88 268,88 269,87 268,86 269,85 270,86 270,87 272,87 271,89 272,90 272,89 273,92ZM272,83 272,85 269,84 270,82 272,83ZM268,83 268,85 267,85 263,84 260,82 262,79 266,83 268,83ZM258,72 257,73 254,73 254,73 255,77 252,83 251,83 250,84 251,88 249,88 248,89 246,87 241,87 242,85 243,85 243,82 241,80 243,81 246,80 247,78 249,77 250,75 250,74 251,74 252,70 255,69 256,71 258,72ZM247,69 249,69 251,67 252,70 253,69 255,69 251,71 252,72 251,74 250,74 250,75 249,77 247,78 246,80 243,81 241,80 242,79 241,75 241,72 243,72 245,71 245,69 246,69 247,69ZM248,69 248,68 247,66 248,66 249,66 249,64 251,64 251,65 250,65 249,66 254,66 254,67 255,67 255,69 253,69 252,70 251,67 249,69 248,69ZM251,62 252,61 253,61 254,60 259,61 260,62 258,63 257,63 257,64 255,64 254,66 252,66 249,66 250,65 252,65 253,64 250,63 251,62ZM233,62 234,62 235,63 237,63 237,62 239,61 240,62 240,63 242,63 242,65 244,67 247,68 247,69 246,69 245,71 242,72 241,72 241,70 237,68 236,68 234,69 234,67 233,66 233,65 233,65 233,64 235,64 234,62 233,62 233,63 233,62ZM229,80 227,76 225,74 226,71 224,68 224,66 225,65 226,67 228,66 228,67 229,69 231,70 234,70 237,68 241,70 241,75 242,79 241,80 243,82 243,85 242,85 241,87 237,86 236,84 235,85 233,85 232,83 230,80 229,79 229,80ZM216,76 217,74 216,72 217,70 222,69 221,70 221,73 217,76 216,76ZM227,67 224,65 224,63 225,63 226,64 227,67ZM191,37 193,34 192,31 193,29 194,30 194,28 197,24 198,24 198,23 200,23 200,22 201,22 204,24 204,27 202,27 201,28 201,29 198,31 197,34 199,35 198,37 197,37 196,41 195,41 194,42 193,42 191,37ZM208,41 211,42 211,43 213,45 211,46 212,47 211,47 211,48 205,47 204,48 203,44 206,44 206,42 208,41ZM212,47 214,47 215,49 220,51 220,53 215,56 215,57 212,56 212,55 211,55 210,57 209,57 208,57 209,56 210,56 209,53 208,53 205,54 203,53 202,53 203,51 204,50 204,48 205,47 211,48 211,47 212,47ZM203,44 204,46 203,47 204,49 203,51 203,52 202,51 200,51 198,50 196,50 195,49 194,46 194,45 198,43 203,44ZM197,53 196,55 195,56 192,55 191,55 189,55 190,54 193,54 194,52 196,52 197,53ZM202,53 203,53 201,56 198,57 196,55 197,53 198,54 201,52 202,53ZM207,53 209,53 210,55 209,56 208,57 208,55 207,53ZM208,57 210,57 209,58 209,60 207,59 206,60 203,59 203,58 202,58 200,56 203,53 205,54 207,53 208,55 208,57ZM206,42 206,44 203,44 203,43 201,43 201,41 205,41 206,42ZM207,39 208,41 206,42 205,41 201,41 202,39 203,39 203,40 204,40 204,39 205,38 207,39ZM208,36 207,39 204,39 204,38 203,38 203,37 205,36 208,36ZM194,45 195,49 192,50 194,52 193,54 187,54 188,52 187,51 186,50 186,48 187,47 187,45 188,45 189,44 189,43 190,43 191,44 193,44 194,45ZM203,59 203,59 206,60 207,59 209,60 208,61 208,62 206,62 206,63 203,63 202,62 203,60 203,59ZM206,72 205,73 204,72 204,71 206,72ZM203,63 207,63 206,64 204,64 204,65 203,65 204,69 203,68 203,70 202,70 202,70 200,66 201,64 203,63ZM225,69 217,70 216,71 216,70 215,70 214,71 213,71 211,70 210,71 208,70 206,68 207,67 206,66 207,64 209,64 209,63 211,63 214,62 215,62 218,64 223,63 225,65 224,66 225,69ZM206,62 208,62 209,63 206,65 206,62ZM201,64 200,66 199,64 200,61 201,64ZM197,55 199,56 199,57 199,58 196,57 196,58 198,61 196,60 195,58 194,57 194,58 194,57 194,57 195,57 197,55ZM190,54 189,55 190,55 190,56 187,57 186,56 187,54 190,54ZM186,49 186,51 183,49 185,48 186,49ZM187,45 187,47 186,48 186,49 185,48 183,48 185,46 187,45ZM171,62 172,62 174,63 173,66 173,68 172,70 171,70 171,68 170,67 171,62ZM173,69 173,66 174,63 172,62 171,62 171,61 172,60 178,60 180,61 183,61 182,63 181,64 180,66 180,67 178,70 176,70 175,71 173,69ZM174,45 173,47 171,48 170,48 171,46 170,45 172,43 172,44 174,45ZM346,155 347,157 347,157 344,154 346,155ZM357,183 355,186 355,185 355,183 354,183 355,180 353,175 354,176 356,180 357,180 359,180 357,183ZM350,189 353,184 353,185 354,185 354,186 353,188 353,189 351,190 351,192 349,193 347,193 347,191 350,189ZM328,185 328,185 328,188 328,188 327,189 326,189 325,184 326,185 328,185ZM306,172 304,173 304,174 300,174 298,176 297,176 295,175 296,171 293,163 294,163 293,162 294,163 293,160 294,156 294,158 297,155 301,153 303,148 303,150 306,145 307,145 308,146 310,146 311,143 313,142 312,141 312,141 315,142 316,142 317,142 316,146 320,150 321,148 323,140 324,146 325,145 325,146 326,152 329,154 330,157 331,157 331,159 333,163 334,166 333,171 330,177 330,180 326,182 325,181 325,180 324,182 321,180 320,178 318,177 318,175 317,176 318,173 316,176 314,172 311,171 306,172ZM262,113 262,115 260,115 260,112 260,110 262,113ZM302,88 301,92 300,89 301,87 302,88ZM190,55 192,55 194,55 194,57 192,57 193,59 195,62 196,62 196,63 198,65 198,65 197,64 196,65 197,67 196,68 195,65 191,62 190,59 189,59 187,60 187,59 187,56 189,56 190,55ZM195,68 196,68 195,70 192,69 193,68 195,68ZM189,64 189,63 190,64 190,66 189,67 188,64 189,64ZM190,43 189,43 188,41 191,39 190,40 191,41 190,42 190,43ZM192,41 192,43 191,42 192,41ZM174,45 172,44 172,43 174,44 174,45ZM177,45 176,43 175,43 175,42 174,42 174,40 175,38 177,38 176,39 178,39 177,41 178,42 180,46 182,46 181,48 181,48 181,49 177,49 175,50 174,50 177,48 175,47 176,47 175,45 177,45ZM165,26 165,27 166,28 165,29 161,30 157,30 158,29 156,28 158,28 156,27 156,26 158,26 159,27 161,26 162,27 165,26ZM226,62 228,63 229,62 230,65 230,65 229,68 228,67 228,66 227,67 226,66 226,65 225,63 227,63 226,62ZM220,60 225,61 227,63 222,63 221,61 220,60ZM301,105 300,104 302,105 301,106 301,105ZM303,109 303,108 303,108 303,109 304,108 303,111 303,109ZM306,112 307,114 306,115 306,113 305,114 305,116 304,115 304,113 302,114 302,112 305,111 305,110 306,112ZM299,110 297,112 300,107 300,109 299,110ZM302,97 302,103 304,104 304,106 303,104 303,105 302,104 301,104 301,103 301,103 300,101 301,97 302,97ZM302,107 302,107 303,107 302,109 302,107ZM306,106 306,108 305,107 305,109 304,106 306,106ZM280,115 281,115 281,116 282,115 283,116 284,122 284,122 281,120 280,115ZM298,118 296,118 295,122 293,122 291,123 290,122 290,121 291,121 291,120 293,120 294,118 295,118 295,118 295,116 297,114 299,116 298,118ZM295,116 295,118 295,118 294,118 295,116ZM194,55 196,55 197,55 195,57 194,57 194,55ZM209,22 208,23 210,24 209,25 210,27 210,28 210,29 210,30 212,31 208,35 203,36 201,34 201,32 202,30 205,28 204,26 204,24 201,22 201,22 205,23 206,21 208,20 209,21 209,22ZM203,52 202,53 201,52 198,54 197,53 197,52 199,51 203,52ZM195,49 199,51 197,52 195,52 194,52 193,51 192,50 195,49ZM216,103 217,99 218,98 219,101 223,105 222,106 220,103 219,103 218,102 218,103 216,103ZM122,154 122,157 124,157 125,160 126,160 125,164 124,165 121,164 122,161 119,160 117,157 118,153 121,153 122,154ZM232,96 233,100 232,101 225,105 223,106 223,102 223,98 227,99 229,97 232,96ZM215,81 216,81 218,80 218,79 217,78 219,77 222,78 225,81 227,81 230,85 232,90 235,91 236,92 235,95 229,97 227,99 223,98 223,100 219,93 218,89 215,83 215,81ZM213,72 214,72 213,73 212,72 213,72ZM178,72 179,77 176,77 176,79 175,80 171,82 171,84 169,84 167,88 166,89 165,92 163,93 166,85 170,80 170,78 171,75 173,74 174,71 178,72ZM217,92 205,92 205,78 209,79 211,78 212,78 214,78 215,81 214,83 212,80 216,89 216,90 217,92ZM205,92 205,95 204,95 204,95 196,90 194,91 191,88 190,88 189,86 189,79 191,75 195,77 196,78 199,79 201,76 203,76 205,77 205,92ZM228,112 225,117 224,117 222,118 221,118 220,119 216,118 215,114 213,113 214,112 214,109 216,106 216,103 218,103 218,102 219,103 220,103 222,104 222,106 222,108 223,108 224,111 228,112ZM222,106 223,106 223,108 222,108 222,106ZM229,107 229,110 228,112 224,111 223,109 223,107 224,109 229,107ZM214,126 210,126 210,123 211,121 211,119 214,118 215,121 214,126ZM210,126 211,128 209,128 209,127 210,126ZM199,61 196,59 196,57 199,58 199,60 199,61ZM202,62 203,63 201,64 201,62 202,62ZM199,56 200,56 202,58 203,58 203,60 202,62 202,62 202,61 201,60 200,61 199,60 200,59 199,56ZM200,61 199,62 198,61 199,60 199,60 200,61 200,61ZM201,62 200,61 201,60 202,61 201,62ZM118,108 119,108 119,109 118,109 118,108ZM211,119 210,117 208,118 204,111 205,109 206,109 207,110 209,110 210,109 211,110 212,108 212,107 213,106 214,110 214,112 213,113 215,116 213,119 211,119Z","china":"M289.5,97.3 288.7,96.9 288.6,95.6 289.1,94.9 290.8,94.5 291.0,95.1 290.3,96.6 289.5,97.3ZM260.3,61.6 260.2,60.8 260.9,60.4 260.0,57.8 262.5,56.9 263.2,54.2 265.2,54.7 265.7,54.0 265.8,52.6 266.6,52.4 267.8,51.3 268.0,52.4 270.3,53.7 271.0,54.9 270.6,56.6 270.9,57.3 273.5,57.7 275.3,58.8 276.3,61.0 280.8,61.1 283.3,62.2 284.5,62.2 285.0,62.7 286.1,61.9 289.2,61.3 291.8,59.5 291.3,58.5 291.9,57.5 293.5,58.0 296.0,56.6 297.4,55.2 299.7,55.2 299.8,54.6 298.1,53.1 297.3,53.7 295.7,53.6 295.5,53.0 296.7,50.4 297.9,51.0 299.3,50.1 299.3,49.4 300.7,47.4 300.7,46.6 300.2,46.2 301.0,45.5 302.2,45.2 303.6,45.2 305.9,46.2 307.7,50.6 309.4,51.1 310.6,52.2 311.0,53.5 312.5,53.6 315.0,52.5 313.1,57.5 311.9,57.2 311.0,57.7 311.1,60.7 310.6,60.8 310.6,61.5 310.0,60.7 309.6,61.5 308.1,62.1 308.2,62.9 307.3,62.8 306.9,62.4 304.3,65.2 301.1,66.7 301.6,66.0 301.4,65.4 302.2,64.4 301.6,63.7 299.6,65.2 299.0,66.2 298.0,66.2 297.5,66.9 298.1,67.9 298.9,68.2 298.9,68.8 299.7,69.3 300.8,68.2 302.4,68.8 302.5,69.6 301.1,70.0 299.2,72.6 300.2,73.4 301.9,77.4 301.9,78.5 301.3,78.9 302.1,80.1 301.7,82.5 301.1,82.6 298.7,87.9 295.9,90.5 294.8,90.7 294.2,91.4 293.8,90.9 293.2,91.6 290.8,92.6 290.4,94.1 289.9,94.2 289.9,92.6 287.0,92.0 286.6,91.4 286.7,90.5 285.3,89.7 284.5,90.5 282.7,90.6 281.7,91.2 281.8,92.9 281.3,92.9 281.2,91.9 280.4,92.3 279.2,91.5 279.5,90.3 278.9,90.0 278.7,88.6 277.6,88.9 277.7,87.1 278.7,85.9 278.7,83.5 277.9,82.3 276.2,82.2 276.6,81.6 276.1,80.7 275.4,81.3 274.6,80.9 272.5,83.0 271.7,83.2 270.0,82.4 268.8,83.9 268.7,82.7 268.1,83.0 265.8,82.5 264.2,81.6 263.9,80.9 262.3,79.7 261.5,79.2 261.1,79.6 258.7,77.6 258.5,76.0 259.2,76.2 259.2,75.4 258.8,74.7 258.9,73.5 257.8,71.7 256.2,71.1 255.9,70.0 255.0,68.9 254.9,67.5 253.9,67.3 253.7,65.9 253.8,65.2 254.8,64.5 255.5,64.2 256.5,64.4 256.9,63.5 258.2,63.3 260.3,61.6Z","japan":"M321.9,66.3 321.0,67.8 321.0,69.3 320.6,70.5 320.8,71.2 320.3,72.3 319.0,73.0 317.2,73.0 315.8,74.7 315.1,74.2 315.1,73.1 313.3,73.4 312.2,74.1 311.0,74.1 312.0,75.2 311.3,77.7 310.7,78.3 310.2,77.8 310.4,76.4 309.8,76.0 309.4,75.0 310.4,74.5 310.9,73.6 311.9,72.8 312.6,71.8 314.6,71.4 315.7,71.7 316.7,69.1 317.4,69.8 319.4,67.7 320.1,65.9 319.9,64.2 320.3,63.3 321.4,63.0 321.9,65.1 321.9,66.3ZM324.6,59.2 325.3,58.6 325.5,60.2 324.1,60.7 323.2,62.1 321.6,61.1 321.1,62.7 320.0,62.7 319.8,61.3 320.3,60.1 321.4,60.1 322.0,56.9 323.1,58.4 324.6,59.2ZM312.4,74.7 312.9,73.9 313.5,74.0 313.9,73.4 314.6,73.7 314.8,74.2 314.2,75.1 313.8,74.7 313.3,75.0 313.0,75.9 312.4,75.4 312.4,74.7Z","cnLabel":[285.8,70.2],"jpLabel":[317.2,69.2],"cnBox":[245.7,37.2,77.4,68.1],"jpBox":[303.4,50.9,28.1,33.5]};;

  var ADMIN = {
    tree: null,
    path: "",
    q: "",
    open: false,
    focusKey: "",
    lastClick: null,
    timer: null,
    suppress: 0
  };

  /* 선택 필터 — state.region(선택한 노드 키 목록)에서 계산한다.
     «가장 구체적 노드 우선 + 형제 합집합»: 선택된 상위 노드(중국·상하이…) 아래에 선택된 하위 노드가
     1개 이상 있으면 상위 노드는 통째가 아니라 하위 선택들의 합집합으로 좁혀진다(같은 규칙을 재귀 적용).
       중국 → 전국(734) · 시안 → 시안 전체(326) · 시안+상하이 → 326+174=500
       시안+상하이+황푸구 → 시안 전체 ∪ 상하이·황푸구 (354) · +푸둥신구 → 382 */
  var REGION = { eff: [], guideOpen: false };

  function regionActive() { return !!(state.region && state.region.length); }
  /* 저장 키는 나라(D.meta.key)와 상관없이 하나 — 나라를 골라도 선택이 그대로 따라오게 */
  function regionStoreKey() { return "fn.hub.region." + LANG; }
  function regionPrevStoreKey() { return "fn.hub.regionPrev." + LANG; }
  function regionStoreGet(k) {
    try { var a = JSON.parse(localStorage.getItem(k) || "[]"); return Array.isArray(a) ? a : []; } catch (e) { return []; }
  }
  function regionStoreSet(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
  function regionLoad() {
    return regionStoreGet(regionStoreKey()).filter(function (x) { return typeof x === "string" && x; });
  }
  function regionSave() { regionStoreSet(regionStoreKey(), JSON.stringify(state.region || [])); }
  function regionCc(key) { return key.indexOf("p:") === 0 ? key.slice(2, 4) : key.slice(0, 2); }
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

  /* 선택이 바뀔 때의 공통 처리 — 상단 바 칩이든 팝업 타일이든 같은 길로 흐른다 */
  function regionCommit(next) {
    next = (next || []).filter(function (k, i) { return k && next.indexOf(k) === i; });
    var was = regionActive();
    if (!next.length) {
      state.region = [];
      REGION.eff = [];
      regionSave();
      if (was) {
        var prev = regionStoreGet(regionPrevStoreKey()).filter(function (k) { return D.cities.some(function (c) { return c.key === k; }); });
        state.cities = prev.length ? prev : D.cities.map(function (c) { return c.key; });
      }
      regionStoreSet(regionPrevStoreKey(), "");
      regionApply();
      return;
    }
    if (!was) regionStoreSet(regionPrevStoreKey(), JSON.stringify(state.cities || []));
    state.region = next;
    regionSave();
    var cc = regionCc(next[0]);
    if (cc !== D.meta.key && kCountry(cc)) {
      var wasOpen = !!ADMIN.open;
      switchCountry(cc);            /* readState 가 저장된 선택을 읽어 다시 좁힌다 */
      if (wasOpen) adminOpenDlg();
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

  /* ── 상단 바: «지역 선택» 버튼은 항상 왼쪽에, 선택이 있으면 국가 | 시 | 구 계층 칩 ── */
  function regionBarHtml() {
    var btn = '<button type="button" class="fn-region' + (regionActive() ? " on" : "") + '" id="regionOpen" aria-haspopup="dialog" aria-controls="adminDlg">' +
      '<span aria-hidden="true">🗺</span> ' + esc(T.admin.btn) + "</button>";
    if (!regionActive()) return btn + countryRow() + cityRow();
    return btn + '<div class="fn-levels" id="regionLevels" role="group" aria-label="' + esc(T.admin.title) + '">' + regionLevelsHtml() + "</div>";
  }
  function regionLevelsHtml() {
    var t = adminTree(), sel = state.region || [];
    var ccKeys = [], midKeys = [], lowKeys = [], seen = {};
    function push(arr, k) { if (k && !seen["m" + k]) { seen["m" + k] = 1; arr.push(k); } }
    sel.forEach(function (k) {
      var path = regionPathOf(k);
      push(ccKeys, path.slice(0, 2));
      if (k.indexOf("p:") === 0) {
        var dn = t.nodes[path];
        if (dn && dn.parent) push(midKeys, dn.parent);
        lowKeys.push(k);
        return;
      }
      var n = t.nodes[k];
      if (!n) return;
      if (n.kind === "country") return;
      if (n.kind === "district") { if (n.parent) push(midKeys, n.parent); lowKeys.push(k); }
      else push(midKeys, k);        /* region(성·현) · group(직할시 여러 곳) · city */
    });
    var out = "";
    if (ccKeys.length) out += '<span class="fn-lv" data-lv="country">' + ccKeys.map(function (k) {
      var n = t.nodes[k];
      return '<button type="button" class="fn-lchip" data-region-unsel="' + esc(k) + '" aria-pressed="true">' +
        (k === "cn" ? "🇨🇳 " : "🇯🇵 ") + esc(n ? n.label : k) + "</button>";
    }).join("") + "</span>";
    if (midKeys.length) out += '<span class="fn-bar" aria-hidden="true">|</span><span class="fn-lv" data-lv="city">' + midKeys.map(function (k) {
      return '<button type="button" class="fn-lchip" data-region-unsel="' + esc(k) + '" aria-pressed="true">' + esc(regionLabel(k)) + "</button>";
    }).join("") + "</span>";
    if (lowKeys.length) out += '<span class="fn-bar" aria-hidden="true">|</span><span class="fn-lv" data-lv="district">' + lowKeys.map(function (k) {
      return '<button type="button" class="fn-lchip" data-region-unsel="' + esc(k) + '" aria-pressed="true">' + esc(regionLabel(k)) + "</button>";
    }).join("") + "</span>";
    return out;
  }
  function paintRegionBar() {
    var bar = $("#regionbar");
    if (!bar) return;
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

  /* 상단 바·팝업 칩에 쓰는 이름 — 구·현은 어느 도시 소속인지 «도시·구» 로 적는다 */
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
  function adminDatasets() {
    var out = [];
    ["cn", "jp"].forEach(function (k) {
      var d = (D && D.meta.key === k) ? D : kCountry(k);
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
        label: d.meta.name, local: cc === "cn" ? "中国" : "日本", count: 0 });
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
    nodes[""].count = nodes[""].children.reduce(function (a, k) { return a + nodes[k].count; }, 0);
    ADMIN.tree = { nodes: nodes, places: places };
    return ADMIN.tree;
  }
  function adminTree() { return ADMIN.tree || adminBuildTree(); }

  function adminNodeName(n) { return n ? (n.label || n.key || "") : ""; }
  /* 직할시 그룹처럼 자식이 하나뿐인 묶음은 그 도시 노드 자체로 다룬다(한 번 탭 = 그 도시 선택,
     두 번 탭 = 바로 구 안으로 — «직할시 선택 후 바로 구로 갈 수 있으면 가») */
  function adminDisplayNode(n) {
    if (n && n.kind === "group" && n.children.length === 1) {
      var c = adminTree().nodes[n.children[0]];
      if (c) return c;
    }
    return n;
  }
  function adminCountryData(cc) { return (D && D.meta.key === cc) ? D : kCountry(cc); }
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

  /* ── 팝업 안 화면 조각 ── */
  function adminCrumbHtml() {
    var t = adminTree();
    var node = t.nodes[ADMIN.path || ""] || t.nodes[""];
    var chain = [], k = node.key;
    while (k) { chain.unshift(t.nodes[k]); k = t.nodes[k].parent; }
    var html = '<button type="button" class="adcr" data-admin-jump="">' + esc(T.admin.world) + "</button>";
    chain.forEach(function (n, i) {
      html += '<span class="adsep" aria-hidden="true">›</span>';
      if (i === chain.length - 1) html += '<span class="adcr cur" aria-current="true">' + esc(adminNodeName(n)) + "</span>";
      else html += '<button type="button" class="adcr" data-admin-jump="' + esc(n.key) + '">' + esc(adminNodeName(n)) + "</button>";
    });
    return html;
  }

  function adminChipsHtml() {
    var sel = state.region || [];
    if (!sel.length) return "";
    return '<span class="adchiplead">' + esc(T.admin.selected) + "</span>" +
      sel.map(function (k) {
        var label = regionLabel(k);
        return '<button type="button" class="adchip" data-region-exact="' + esc(k) +
          '" aria-label="' + esc(T.admin.unsel(label)) + '"><span class="x" aria-hidden="true">×</span>' + esc(label) + "</button>";
      }).join("") +
      (sel.length > 1 ? '<button type="button" class="btn sm adclr" data-region-clear="1">' + esc(T.admin.clearSel) + "</button>" : "");
  }

  function adminTile(n) {
    var dn = adminDisplayNode(n);
    var sel = regionHas(dn.key);
    var kicker = n.kind === "group" ? T.admin.level.municipality : adminLevelLabel(dn);
    var label = dn.label || "", local = dn.local || "";
    if (n.kind === "group" && dn === n) { label = T.admin.municipalities; local = ""; }
    return '<button type="button" class="adnode' + (sel ? " sel" : "") + '" data-admin-node="' + esc(dn.key) +
      '" aria-pressed="' + (sel ? "true" : "false") + '">' +
      '<span class="adkicker">' + esc(kicker) + "</span>" +
      '<span class="adname">' + esc(label) + (local ? "<small>" + esc(local) + "</small>" : "") + "</span>" +
      '<span class="adcount">' + esc(adminCountText(dn)) + "</span>" +
      '<span class="adgo" aria-hidden="true">▸</span></button>';
  }
  function adminTiles(keys) {
    var t = adminTree();
    return '<div class="adtiles">' + keys.map(function (k) { return adminTile(t.nodes[k]); }).join("") + "</div>";
  }

  function adminPlaceRow(cc, pid) {
    var p = adminTree().places[cc + ":" + pid];
    if (!p) return "";
    var key = "p:" + cc + ":" + pid;
    var sel = regionHas(key);
    var a = p.admin || {};
    return '<button type="button" class="adrow adplace' + (sel ? " sel" : "") + (ADMIN.focusKey === key ? " focus" : "") +
      '" data-admin-place="' + esc(pid) + '" data-admin-cc="' + esc(cc) + '" data-pkey="' + esc(key) +
      '" aria-pressed="' + (sel ? "true" : "false") + '">' +
      '<span class="aic" aria-hidden="true"><i class="gdot" style="background:' + groupColor(p.group) + '"></i></span>' +
      '<span class="anm"><b>' + esc(p.name) + "</b><small>" + esc(p.local || "") +
        (p.local ? " · " : "") + esc(a.district || "") + "</small></span>" +
      '<span class="badge g' + (p.grade || 3) + '">' + esc(D.grades[p.grade] || "") + "</span>" +
      '<span class="adgo" aria-hidden="true">›</span></button>';
  }
  function adminPlacesHtml(node) {
    var keys = node.places || [];
    if (!keys.length) return '<p class="tiny">' + esc(T.admin.emptyPlaces) + "</p>";
    return '<div class="adsec"><h4>' + esc(T.admin.placesHere(keys.length)) + '</h4><div class="adrows adplist">' +
      keys.map(function (k) { var ix = k.indexOf(":"); return adminPlaceRow(k.slice(0, ix), k.slice(ix + 1)); }).join("") +
      "</div></div>";
  }

  function adminWorldHtml() {
    var w = ADMIN_WORLD, t = adminTree();
    var cn = t.nodes["cn"], jp = t.nodes["jp"];
    var kids = ["cn", "jp"].filter(function (k) { return !!t.nodes[k]; });
    var selCn = regionHas("cn"), selJp = regionHas("jp");
    return '<div class="adworld">' +
      '<svg class="adwsvg" viewBox="0 0 ' + w.view[0] + " " + w.view[1] + '" role="img" aria-label="' + esc(T.admin.worldAria) + '">' +
        '<rect class="adsea" x="0" y="0" width="' + w.view[0] + '" height="' + w.view[1] + '" rx="10"/>' +
        '<path class="adland" d="' + w.land + '"/>' +
        (cn ? '<path class="adhit' + (selCn ? " sel" : "") + '" d="' + w.china + '" data-admin-node="cn"/>' : "") +
        (jp ? '<path class="adhit jp' + (selJp ? " sel" : "") + '" d="' + w.japan + '" data-admin-node="jp"/>' : "") +
      "</svg>" +
      '<div class="adwkids">' + kids.map(function (k) { return adminTile(t.nodes[k]); }).join("") + "</div>" +
      '<p class="tiny adhint">' + esc(T.admin.worldHint) + "</p></div>";
  }

  function adminStageHtml() {
    var t = adminTree();
    var node = t.nodes[ADMIN.path || ""] || t.nodes[""];
    if (node.kind === "world") return adminWorldHtml();
    if (node.kind === "district") return adminPlacesHtml(node);
    if (node.kind === "country" && node.cc === "cn") {
      var provs = node.children.filter(function (k) { return t.nodes[k].kind === "region"; });
      var groups = node.children.filter(function (k) { return t.nodes[k].kind === "group"; });
      return (provs.length ? '<div class="adsec adprovs"><h4>' + esc(T.admin.provinces) + ' <span class="badge">' + provs.length + "</span></h4>" + adminTiles(provs) + "</div>" : "") +
        (groups.length ? '<div class="adsec admunis"><h4>' + esc(T.admin.municipalities) + ' <span class="badge">' + groups.length + "</span></h4>" + adminTiles(groups) + "</div>" : "");
    }
    if (node.kind === "country" && node.cc === "jp") {
      return '<div class="adsec"><h4>' + esc(T.admin.prefectures) + ' <span class="badge">' + node.children.length + "</span></h4>" + adminTiles(node.children) + "</div>";
    }
    return '<div class="adsec"><h4>' + esc(adminNodeName(node)) + ' <span class="badge">' + node.children.length + "</span></h4>" + adminTiles(node.children) + "</div>";
  }

  function adminSearchHtml() {
    var q = (ADMIN.q || "").trim().toLowerCase();
    if (!q) return "";
    var t = adminTree();
    var words = q.split(/\s+/).filter(Boolean);
    var hit = function (hay) {
      hay = String(hay || "").toLowerCase();
      return words.every(function (w) { return hay.indexOf(w) >= 0; });
    };
    var nodes = [], phits = [];
    Object.keys(t.nodes).forEach(function (k) {
      var n = t.nodes[k];
      if (!k || n.kind === "world") return;
      if (hit([n.label, n.local, adminLevelLabel(n)].join(" "))) nodes.push(n);
    });
    nodes.sort(function (a, b) { return b.count - a.count; });
    Object.keys(t.places).forEach(function (k) {
      var p = t.places[k], a = p.admin || {};
      if (hit([p.name, p.local, a.district, a.city, a.region, a.districtLocal, a.cityLocal, (p.tags || []).join(" ")].join(" "))) phits.push(k);
    });
    var html = "";
    if (nodes.length) {
      html += '<p class="adrhead">' + esc(T.admin.hitRegions) + ' <span class="badge">' + nodes.length + "</span></p>" +
        '<div class="adrlist">' + nodes.slice(0, 8).map(function (n) {
          return '<button type="button" class="adresrow" data-admin-jump="' + esc(n.key) + '">' +
            '<span class="adkicker">' + esc(adminLevelLabel(n)) + "</span><b>" + esc(n.label) + "</b><small>" + esc(n.local || "") +
            '</small><span class="adcount">' + esc(adminCountText(n)) + "</span></button>";
        }).join("") + "</div>";
    }
    if (phits.length) {
      html += '<p class="adrhead">' + esc(T.admin.hitPlaces) + ' <span class="badge">' + phits.length + "</span></p>" +
        '<div class="adrlist">' + phits.slice(0, 12).map(function (k) {
          var p = t.places[k], a = p.admin || {};
          return '<button type="button" class="adresrow" data-admin-jump-place="' + esc(k) + '">' +
            '<span class="adkicker">' + esc(T.admin.level.place) + "</span><b>" + esc(p.name) + "</b><small>" + esc(p.local || "") +
            (a.district ? " · " + esc(a.district) : "") + "</small></button>";
        }).join("") + "</div>";
    }
    if (!nodes.length && !phits.length) html = '<p class="tiny adnone">' + esc(T.admin.noHit) + "</p>";
    return html;
  }

  function adminBrowserHtml() {
    return '<div class="adwrap" id="admWrap">' +
      '<div class="adcrumb" id="admCrumb" aria-label="' + esc(T.admin.crumbAria) + '"></div>' +
      '<div class="adsearch"><span class="mag" aria-hidden="true">⌕</span>' +
        '<input type="search" id="admQ" data-adq="1" autocomplete="off" placeholder="' + esc(T.admin.searchPh) + '" aria-label="' + esc(T.admin.searchAria) + '">' +
        '<button type="button" class="adx" data-adqclear="1" aria-label="' + esc(T.admin.clear) + '">✕</button></div>' +
      '<div class="adres" id="admRes" hidden></div>' +
      '<div class="adchips" id="admChips" hidden></div>' +
      '<div class="adstage" id="admStage"></div>' +
      "</div>";
  }

  function paintAdmin() {
    var cr = $("#admCrumb");
    if (!cr) return;
    cr.innerHTML = adminCrumbHtml();
    var ch = $("#admChips");
    if (ch) { var h = adminChipsHtml(); ch.innerHTML = h; ch.hidden = !h; }
    var st = $("#admStage");
    if (st) st.innerHTML = adminStageHtml();
    paintAdminRes();
    var inp = $("#admQ");
    if (inp && inp.value !== (ADMIN.q || "")) inp.value = ADMIN.q || "";
  }
  function paintAdminRes() {
    var res = $("#admRes");
    if (!res) return;
    var rh = adminSearchHtml();
    res.innerHTML = rh;
    res.hidden = !rh;
  }
  function adminOpenDlg() {
    var d = $("#adminDlg");
    if (!d) return;
    paintAdmin();
    if (typeof d.showModal === "function") { if (!d.open) d.showModal(); }
    else d.setAttribute("open", "");
    ADMIN.open = true;
  }
  function adminCloseDlg() {
    var d = $("#adminDlg");
    ADMIN.open = false;
    if (d && d.open) { if (typeof d.close === "function") { try { d.close(); } catch (e) { d.removeAttribute("open"); } } else d.removeAttribute("open"); }
  }

  function adminGo(key) {
    var t = adminTree();
    var n = t.nodes[key || ""] || t.nodes[""];
    ADMIN.path = n.key;
    ADMIN.q = "";
    ADMIN.focusKey = "";
    var inp = $("#admQ");
    if (inp) inp.value = "";
    paintAdmin();
  }
  function adminDrill(key) {
    var t = adminTree();
    var n = t.nodes[key];
    if (!n) return;
    adminGo(adminDisplayNode(n).key);
  }
  function adminOpenPlace(cc, pid) {
    if (cc && D.meta.key !== cc) switchCountry(cc);
    adminCloseDlg();
    if (byId[pid]) openPlace(pid);
  }
  function adminJumpPlace(pkey) {
    var t = adminTree();
    var p = t.places[pkey];
    if (!p) return;
    var path = regionPathOf(pkey);
    var skey = "p:" + pkey;
    ADMIN.path = t.nodes[path] ? path : "";
    ADMIN.q = "";
    ADMIN.focusKey = skey;
    var inp = $("#admQ");
    if (inp) inp.value = "";
    paintAdmin();
    setTimeout(function () {
      var host = $("#admStage");
      if (!host) return;
      var els = host.querySelectorAll(".adplace");
      for (var i = 0; i < els.length; i++) {
        if (els[i].getAttribute("data-pkey") === skey) {
          try { els[i].scrollIntoView({ block: "center", behavior: "smooth" }); } catch (err) {}
          break;
        }
      }
    }, 80);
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
    var el = tg.closest("[data-region-unsel],[data-region-exact],[data-region-clear],[data-admin-node],[data-admin-place],[data-admin-jump],[data-admin-jump-place],[data-adqclear]");
    if (!el) return false;
    if (el.hasAttribute("data-region-unsel")) {
      regionRemoveSubtree(el.getAttribute("data-region-unsel"));
      if (e.preventDefault) e.preventDefault();
      return true;
    }
    if (el.hasAttribute("data-region-exact")) {
      regionRemoveExact(el.getAttribute("data-region-exact"));
      if (e.preventDefault) e.preventDefault();
      return true;
    }
    if (el.hasAttribute("data-region-clear")) {
      regionCommit([]);
      if (e.preventDefault) e.preventDefault();
      return true;
    }
    if (el.hasAttribute("data-adqclear")) {
      ADMIN.q = "";
      var in0 = $("#admQ");
      if (in0) { in0.value = ""; in0.focus(); }
      paintAdminRes();
      if (e.preventDefault) e.preventDefault();
      return true;
    }
    if (el.hasAttribute("data-admin-jump")) {
      adminGo(el.getAttribute("data-admin-jump"));
      if (e.preventDefault) e.preventDefault();
      return true;
    }
    if (el.hasAttribute("data-admin-jump-place")) {
      adminJumpPlace(el.getAttribute("data-admin-jump-place"));
      if (e.preventDefault) e.preventDefault();
      return true;
    }
    var nodeKey = el.getAttribute("data-admin-node");
    var pid = el.getAttribute("data-admin-place");
    var cc = el.getAttribute("data-admin-cc") || "";
    var key = nodeKey || ("p:" + cc + ":" + pid);
    var now = (new Date()).getTime();
    if (now < ADMIN.suppress) { if (e.preventDefault) e.preventDefault(); return true; }
    var lc = ADMIN.lastClick;
    if (lc && lc.key === key && (now - lc.t) <= 300) {
      /* 두 번 탭 = 그 안으로 */
      if (ADMIN.timer) { clearTimeout(ADMIN.timer); ADMIN.timer = null; }
      ADMIN.lastClick = null;
      ADMIN.suppress = now + 320;
      if (pid) adminOpenPlace(cc, pid);
      else adminDrill(nodeKey);
      if (e.preventDefault) e.preventDefault();
      return true;
    }
    if (regionHas(key)) {
      /* 이미 선택된 것 — 다시 누르면 기다리지 않고 바로 해제한다.
         이어서 아주 짧은 간격(300ms)에 같은 것을 한 번 더 누르면 «그 안으로» 연다. */
      ADMIN.lastClick = { key: key, t: now };
      regionRemoveExact(key);
      if (e.preventDefault) e.preventDefault();
      return true;
    }
    ADMIN.lastClick = { key: key, t: now };
    if (ADMIN.timer) clearTimeout(ADMIN.timer);
    ADMIN.timer = setTimeout(function () {
      ADMIN.timer = null;
      if (!ADMIN.lastClick || ADMIN.lastClick.key !== key) return;
      ADMIN.lastClick = null;
      regionToggle(key);
    }, 280);
    if (e.preventDefault) e.preventDefault();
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
        state.q = this.value.trim(); lsSet("q", state.q);
        paintSearch(); renderSpots();
      });
    }
    var sc = $("#searchClear");
    if (sc) sc.addEventListener("click", function () {
      state.q = ""; if ($("#search")) $("#search").value = "";
      lsSet("q", ""); paintSearch(); renderSpots();
      if ($("#search")) $("#search").focus();
    });
    var fabS = $("#fabSearch"); if (fabS) fabS.addEventListener("click", function () { toggleSearch(); });
    var qc = $("#qClose"); if (qc) qc.addEventListener("click", function () { toggleSearch(false); });
    var qg = $("#qGo"); if (qg) qg.addEventListener("click", function () { toggleSearch(false); goTab(4); });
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
    if (ar) ar.addEventListener("click", function () { regionCommit([]); });
    var ad = $("#adminDlg");
    if (ad) {
      ad.addEventListener("close", function () { ADMIN.open = false; });
      ad.addEventListener("click", function (e) { if (e.target === ad) adminCloseDlg(); });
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
      var d = $("#fbDlg"); if (typeof d.showModal === "function") d.showModal();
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

  function switchCountry(k) {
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
    try { lsSet("country", k); } catch (e) {}
    try { localStorage.setItem("fn.hub.country", k); } catch (e) {}
    try {
      var u = new URL(location.href);
      u.searchParams.delete("r"); u.searchParams.set("t", String(keepTab));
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
        paintAdminRes();
      }
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Enter" && e.target && e.target.getAttribute && e.target.getAttribute("data-adq") != null) {
        var first = $("#admRes .adresrow");
        if (first) { e.preventDefault(); first.click(); }
      }
    });
    document.addEventListener("click", function (e) {
      if (adminClick(e)) return;
      /* 지역 가이드 칩 펼치기/접기 */
      var rg = e.target.closest ? e.target.closest("[data-rg-toggle]") : null;
      if (rg) { REGION.guideOpen = !REGION.guideOpen; paintRegionGuide(); if (e.preventDefault) e.preventDefault(); return; }
      var t = e.target.closest ? e.target.closest("[data-grp],[data-topgroup],[data-mgroup],[data-view],[data-cat],[data-area],[data-rate],[data-grade],[data-season],[data-sel],[data-recsel],[data-rec],[data-open],[data-star],[data-close],[data-plan-x],[data-plan-up],[data-plan-down],[data-plan-start],[data-course],[data-mode],[data-gcat],[data-pin-chip],[data-trans],[data-amt],[data-ck],[data-period],[data-mview],[data-mcity],[data-mline],[data-st],[data-mclose],[data-msadd],[data-fb-open],[data-mapday],[data-car],[data-car-all]") : null;
      if (!t) return;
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
      if (t.hasAttribute("data-cat")) { state.cat = t.getAttribute("data-cat"); lsSet("cat", state.cat); paintBrowse(); renderSpots(); return; }
      if (t.hasAttribute("data-area")) { state.area = t.getAttribute("data-area"); lsSet("area", state.area); paintBrowse(); renderSpots(); return; }
      if (t.hasAttribute("data-rate")) {
        state.rateMin = parseInt(t.getAttribute("data-rate"), 10) || 0;
        lsSet("rateMin", String(state.rateMin)); paintBrowse(); renderSpots(); return;
      }
      if (t.hasAttribute("data-grade")) { state.grade = t.getAttribute("data-grade"); lsSet("grade", state.grade); paintBrowse(); renderSpots(); return; }
      if (t.hasAttribute("data-season")) { state.season = t.getAttribute("data-season"); lsSet("season", state.season); paintBrowse(); renderSpots(); return; }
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
        var cid = t.getAttribute("data-pin-chip");
        if (V2) { if (planIds().indexOf(cid) >= 0) openPlace(cid); else togglePlan(cid); }
        else if (!state.sel[cid]) toggleSel(cid); else openPlace(cid);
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
    var el = document.getElementById("hub-data");
    D = JSON.parse(el.textContent);
    var other = document.getElementById("hub-data-2");
    window.HUB_DATA_OTHER = {};
    /* 이 페이지의 기본 나라도 여기에 넣어 둔다 — ?c=jp 로 바로 열면 D 가 일본이 되는데,
       그때 기본 나라(cn)가 빠져 있으면 중국 버튼이 아무 일도 하지 않는다(kCountry('cn')=null). */
    window.HUB_DATA_OTHER[D.meta.key] = D;
    if (other) { try { var o = JSON.parse(other.textContent); window.HUB_DATA_OTHER[o.meta.key] = o; } catch (e) {} }
    byId = {};
    D.places.forEach(function (p) { byId[p.id] = p; });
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
    if (wantCountry && wantCountry !== D.meta.key && kCountry(wantCountry)) {
      D = kCountry(wantCountry);
      byId = {};
      D.places.forEach(function (p) { byId[p.id] = p; });
      document.documentElement.setAttribute("data-country", D.meta.key);
      document.body.setAttribute("data-country", D.meta.key);
    }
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
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
