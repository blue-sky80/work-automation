/* Field Note — 입국 서류 매뉴얼 (v2.14.0, 2026-12-31 · v2.14.1에서 이동)
   출발 전 준비 매뉴얼(#manualCard) 1. 여권·입국 항목의 버튼(data-entry-manual="cn" | "jp")이 연다.
   hub.js 가 lang(ko|en) · country(cn|jp) 로 골라 <dialog id="entryDlg"> 안에 그린다.
   링크는 2026-12-31 에 직접 열어 확인한 공식 주소만 둔다. */
(function () {
  "use strict";
  window.HUB_ENTRY_MANUAL = {
    ko: {
      cn: {
        btn: "📝 중국 입국카드 작성 매뉴얼",
        kicker: "CHINA · ARRIVAL CARD",
        title: "중국 입국카드 작성 매뉴얼",
        sub: "비행기에서 받는 종이 입국카드와 출발 전에 쓰는 온라인 입국신고(CDAC) — 칸별 작성 예시와 도착 후 입국 심사 순서를 순서대로 따라 하면 됩니다.",
        updated: "2026-12-31 확인 · 온라인 입국신고 시행 2025-11-20 기준",
        sections: [
          { no: "1", t: "누가, 언제 쓰나요", lead: "중국에 들어가는 외국인은 입국카드(온라인 신고 QR 또는 종이 카드)를 입국 심사 때 냅니다. 무비자 입국이라도 입국카드가 면제되지는 않습니다.",
            list: [
              "대상: 관광·비즈니스·친지 방문 등 단기 입국 외국인. 한국 여권은 무비자 30일(2028-12-31까지 연장). 취업·유학·취재는 별도 비자입니다.",
              "온라인 입국신고(CDAC): 출발 전 국가이민관리국 누리집(s.nia.gov.cn)·‘이민국 12367’ 앱·위챗·알리페이 미니프로그램에서 무료. 1인 1 QR 회수(回执)가 나오며 PDF·캡처로 저장해 둡니다. 입국 한 번에 한 장입니다.",
              "종이 입국카드: 기내에서 나눠 주거나 도착장(입국 심사장 앞)에 놓여 있습니다. 현행 양식은 연한 파란색이고 중국어·영어로 인쇄되어 있습니다. 공항에 따라 다른 색 양식이 나올 수 있으니 받은 카드의 칸 이름을 그대로 봅니다.",
              "온라인으로 못 썼어도 괜찮습니다 — 도착 후 입국장의 QR·자동 기기·종이 카드로 그 자리에서 작성할 수 있습니다.",
              "면제: 중국 영주권, 홍콩·마카오 왕래증(비중국 국적), 단체비자·단체 무비자, 24시간 직통 환승(구역 밖으로 나가지 않음), 크루즈 왕복, 자동 출입국, 교통수단 외국인 승무원."
            ],
            note: "볼펜을 꼭 챙기세요. 기내에서 카드만 주고 펜은 따로 없는 경우가 많습니다." },
          { no: "2", t: "준비물 — 미리 휴대폰에 저장",
            list: [
              "여권 원본 (영문 성·이름·여권번호·생년월일·만료일을 그대로)",
              "입국 항공편명 — 마지막 도착편 (예: KE 123, 9C 8888)",
              "중국 내 첫 숙소: 호텔 영문명 · 영문 주소 · 전화번호 (화면 캡처나 메모에 저장)",
              "휴대폰 번호 (국가번호 +82 포함)",
              "출국 항공편명·날짜 (카드 뒷면 ‘출국 일정’ 질문에 적습니다)",
              "비자(있다면) 비자번호 — 없으면 ‘免签 Visa-Free’ 칸에 체크"
            ] },
          { no: "3", t: "앞면 — 칸별 작성 예시",
            rows: [
              ["姓 Surname", "여권 영문 성, 대문자 (예: SHIN)"],
              ["名 Given names", "여권 영문 이름, 대문자 (예: DONGMAN)"],
              ["性別 Sex", "男 / 女 중 하나에 체크 (Male / Female)"],
              ["國籍 Nationality", "여권의 국가명 영문 (예: REPUBLIC OF KOREA)"],
              ["出生日期 Date of birth", "YYYY-MM-DD (예: 1980-10-29)"],
              ["中文姓名 Chinese name", "중국어 이름이 있으면 기입, 없으면 비워 둡니다"],
              ["旅行證件號碼 Passport No.", "여권번호 그대로 (예: M12345678)"],
              ["簽證號碼 Visa No. / 免簽 Visa-Free", "비자가 있으면 비자번호. 무비자는 번호 칸을 비우고 ‘免簽 Visa-Free’에 체크 — 요즘 카드에는 이 체크 칸이 있습니다."],
              ["抵達航班/車次/船名 Arrival flight / train / ship", "중국에 도착하는 마지막 편 (예: KE 123)"],
              ["入境事由 Purpose of visit", "한 칸만 체크: 旅遊(관광) · 訪問/商務(방문·상무) · 探親(친지 방문) · 過境(환승) · 其他(기타)"],
              ["本人電話號碼 Phone", "휴대폰 번호, 국가번호 포함 (예: +82 10-3006-0247)"],
              ["在華經停和目的城市 Cities in China", "이번에 가는 도시 (예: XI'AN)"],
              ["在華住址或旅館名稱 Address / Hotel in China", "호텔 영문명과 영문 주소. 오른쪽 ‘市 City’ 칸에 도시명 (예: XI'AN). 도시 이름만 쓰지 않습니다."]
            ],
            note: "영문 대문자로 또박또박 씁니다. 칸이 모자라면 줄여 쓰고, 잘못 적었으면 한 줄 긋고 옆에 다시 씁니다." },
          { no: "4", t: "뒷면 — 질문 3개와 서명",
            list: [
              "是否定妥出境行程 — 출국 일정이 정해졌나요? ‘예’면 출국 날짜와 항공편명을 적고, 없으면 ‘否’에 체크.",
              "是否有中方邀請單位或邀請人 — 중국 측 초청 회사·초청인이 있나요? 있으면 이름·주소·전화번호를 적고, 초청이 없으면 ‘否’.",
              "過去兩年去過的國家和地區 — 최근 2년간 다녀온 나라·지역을 적습니다.",
              "簽名 Signature — 여권 서명과 같은 필기체로 서명합니다."
            ],
            note: "입국할 때 거짓으로 적거나 거짓으로 설명하면 입국을 거부할 수 있습니다(2026-09-15 시행 규정)." },
          { no: "5", t: "도착 후 — 입국 심사 순서",
            list: [
              "1 · 입국 심사장 입구에서 지문·얼굴 등록 (14~70세, 이전에 등록했으면 면제될 수 있음)",
              "2 · 심사대에서 여권과 입국카드(또는 온라인 QR) 제출. 방문 목적·숙소·체류 일수를 물으면 호텔 예약 화면을 보여 줍니다.",
              "3 · 입국 도장 확인. 자동 출입국을 쓰면 도장이 없으니 증명서 출력물을 받아 둡니다.",
              "4 · 짐을 찾고 세관 통과. 현금 위안화 2만 위안·외화 미화 5,000달러를 넘으면 신고하고, 없으면 녹색 통로로 나갑니다."
            ],
            note: "시안셴양공항은 국제선이 모두 T5입니다. 도착층 안에 지하철 14호선 机场(T5)역이 있습니다." },
          { no: "6", t: "반입 주의 품목 — 간단 정리",
            list: [
              "육가공품(소시지·육포·햄·베이컨·생햄·살라미)과 신선 과일·채소는 원칙적으로 반입 금지. 가공·진공포장도 소용없고, 검역 증명서가 있어야 합니다.",
              "마약·총기·폭발물·위조품·불법 출판물은 금지 품목입니다.",
              "현금: 위안화 2만 위안, 외화 미화 5,000달러 초과분은 세관에 신고합니다.",
              "처방약은 원래 포장과 처방전을 함께, 여행 기간에 쓸 만큼만 가져갑니다."
            ],
            note: "품목·한도는 바뀔 수 있으니 출발 전 중국 세관·국가이민관리국 안내를 확인하세요." },
          { no: "7", t: "자주 하는 실수",
            list: [
              "성과 이름을 바꿔 쓰기 → 姓 Surname에 성, 名 Given names에 이름.",
              "무비자 입국인데 비자번호 칸에 ‘VISA-FREE’라고 적기 → 지금 카드에는 ‘免簽 Visa-Free’ 체크 칸이 있습니다.",
              "숙소를 도시 이름이나 ‘호텔’로만 적기 → 호텔 영문명·주소·도시까지.",
              "지난 여행에서 만든 QR을 다시 쓰기 → 입국 한 번에 한 장.",
              "수수료를 요구하는 사칭 사이트 → 공식 s.nia.gov.cn은 무료입니다."
            ] }
        ],
        links: [
          { l: "온라인 입국신고 (공식)", u: "https://s.nia.gov.cn/ArrivalCardFillingPC/" },
          { l: "국가이민관리국", u: "https://www.nia.gov.cn/" }
        ],
        source: "출처: 중국 국가이민관리국 온라인 입국신고 공고(2025-11-20 시행) · 주한 중국대사관 무비자 연장 공지(2026-12-02) · 현행 종이 입국카드 양식 (2026-12 확인)"
      },
      jp: {
        btn: "📱 Visit Japan Web · 세관 · 면세 매뉴얼",
        kicker: "JAPAN · VISIT JAPAN WEB",
        title: "Visit Japan Web · 세관 · 면세 매뉴얼",
        sub: "Visit Japan Web(VJW) 단계별 등록, 종이 입국신고서·세관 신고서 작성, 2026년 11월 1일부터 바뀐 면세 환급(리펀드)까지 — 가고시마 공항 기준으로 정리했습니다.",
        updated: "2026-12-31 확인 · 디지털청 VJW · 재무성 세관 · 농림수산성 검역 안내 기준",
        sections: [
          { no: "1", t: "먼저 알아 둘 것",
            list: [
              "Visit Japan Web(VJW)은 일본 디지털청의 공식 웹 서비스입니다. 필수가 아닌 권장 사항이며, 종이 입국신고서와 세관 신고서로도 입국할 수 있습니다.",
              "가족은 한 계정에 함께 등록할 수 있지만 2차원 코드는 사람마다 1개씩입니다. 아이를 포함해 동반 가족도 각자 QR을 보여 줍니다.",
              "종이로 쓸 때는 ① 외국인입국기록(ED 카드, 일본어·영어·한국어 병기판 있음) + ② 세관 휴대품·별송품 신고서 1장. 기내에서 나눠 주고 공항에도 한국어판이 있습니다.",
              "규정과 앱 화면은 바뀔 수 있으니 출발 전에 공식 안내를 한 번 더 확인하세요."
            ] },
          { no: "2", t: "VJW 단계별 등록 (여행 전)",
            list: [
              "STEP 0 · 계정 생성: 이메일 주소로 계정을 만들고 로그인합니다.",
              "STEP 1 · 본인 정보 등록: 여권 사진면을 스캔해 이름·여권번호·생년월일을 불러오고 한 글자씩 확인합니다.",
              "STEP 2 · 입국·귀국 예정 등록: 입국일, 도착 항공편명, 일본 첫날 숙소(호텔명·주소·전화번호)를 넣습니다.",
              "STEP 3 · 입국·귀국 절차 정보 입력: ‘검역(건강 상태 확인)’ 질문에 답하고, ‘입국심사 및 세관신고’에서 외국인 입국기록과 휴대품·별송품 전자신고를 입력합니다.",
              "STEP 4 · 2차원 코드(통합 QR) 표시: 입국심사와 세관신고 QR이 한 화면에 나옵니다. 스크린샷으로 저장해 두면 와이파이가 끊겨도 열립니다.",
              "체류 예정 기간은 단기 체류면 90일 이하로 적습니다 (90일 초과 입력 오류가 잦습니다)."
            ],
            note: "등록은 출발 2주 전부터 할 수 있습니다. 공항 와이파이에서도 되지만 미리 해 두면 입국·세관 통과가 빠릅니다. VJW QR은 입국심사 창구와 세관 전자신고 단말기에서 쓰고, 단말기 신고를 마치면 전자신고 게이트를 지날 수 있습니다." },
          { no: "3", t: "종이 서류로 쓸 때 (VJW 미사용)",
            list: [
              "① 외국인입국기록 (ED 카드) — 입국심사 때 제출. 일본어·영어·한국어 병기판이 있고, 기입은 영어 또는 일본어로 합니다.",
              "· 氏名(성·이름), 生年月日(YYYY-MM-DD), 現住所(나라·도시), 渡航目的(観光·商用·親族訪問·その他), 航空機便名(마지막 편), 日本滞在予定期間(90일 이하), 日本の連絡先(첫 숙소 주소·전화번호).",
              "· 뒷면 질문 3개에 예/아니오 체크 — ① 강제퇴거·출국명령·입국거부 이력 ② 일본 안팎의 유죄 판결 이력 ③ 규제약물·총기·석궁·도검·화약류 소지. 맨 아래 서명.",
              "② 세관 휴대품·별송품 신고서 — 1장. 한국어판(C-5360-C)이 비치되어 있습니다. 가족이 함께 검사를 받으면 대표자 1명이 1장 제출합니다.",
              "· 앞면: 항공편명, 출발지, 이름, 일본 체류지(주소·전화번호), 직업, 생년월일, 여권번호, 동반 가족 수(20세 이상·6~20세·6세 미만), 서명.",
              "· 질문: 금지 물품(마약·총포·폭발물 등) / 제한 물품(육류·채소·과일·동식물 등) / 금지금·구입품·상품 샘플·남이 맡긴 물건 / 100만 엔 상당 초과 현금·유가증권·1kg 초과 귀금속 / 별송품(따로 보낸 짐) 유무.",
              "· 모두 ‘いいえ(아니오)’면 뒷면(기재표)은 쓰지 않습니다. 초록 통로로 나가고, 신고할 물건이 있으면 빨간 통로에서 세관 직원에게 보여 줍니다.",
              "③ 반입 금지 — 소시지·육포·햄·생햄·베이컨·살라미 등 육가공품은 소량이라도 원칙 반입 금지입니다. 고기가 조금 들어간 만두·김밥·햄버거·기내식도 안 됩니다. 신선 과일·채소·쌀도 원칙적으로 반입 금지이며, 위반하면 처벌(3년 이하 구금 또는 300만 엔 이하 벌금 등) 대상입니다."
            ],
            note: "가져왔다면 버리기 전에 공항의 동식물검역 카운터에 알리거나 자진 폐기함을 이용하세요. 출처: 일본 재무성 세관 ‘휴대품·별송품 신고서’(세관 양식 C 제5360호) · 농림수산성 동식물검역 안내(2026-12 확인)." },
          { no: "4", t: "2026년 11월 1일부터 바뀐 면세 — ‘리펀드 방식’",
            lead: "2026년 11월 1일 판매분부터 매장에서 세금을 뺀 금액으로 바로 사지 않습니다. 세금 포함 정가로 결제하고, 출국할 때 공항에서 세관 확인을 받은 뒤 소비세 상당액을 돌려받습니다.",
            list: [
              "매장 구매 시: 같은 매장·같은 날 세전 합계 5,000엔 이상 (표준세율 10%면 보통 세금 포함 5,500엔부터, 8% 식품은 5,400엔부터).",
              "여권 원본을 제시하고 세금 포함 정가로 결제합니다. 이때 환급 받을 방법(카드·계좌·앱·현금 등)을 등록합니다 — 방법은 매장·환급 사업자마다 다릅니다.",
              "일반물품·소모품 구분, 소모품 50만 엔 상한, 봉인(특수포장)은 폐지. 다만 식품·음료·화장품·의약품 같은 소모품을 일본 안에서 먹거나 쓰면(개봉·사용) 환급 대상에서 빠집니다.",
              "확인은 영수증 1장 단위 — 그 영수증에 든 물건이 하나라도 없으면 영수증 전체가 환급 불가입니다. 여행 중 쓸 것과 집에 가져갈 선물은 계산대에서 따로 결제하세요.",
              "구매일부터 90일 안에 출국해 세관 확인을 받아야 합니다.",
              "환급금은 세관 확인 뒤 매장·환급 사업자가 등록한 방법으로 보냅니다. 가고시마 공항에는 현금 환급 창구가 없으니 카드·계좌·앱 등 매장이 안내한 방법을 확인하세요."
            ] },
          { no: "5", t: "출국 당일 — 반드시 체크인(짐 부치기) 전에",
            list: [
              "순서: 공항 도착 → 출발 로비의 면세 수속 키오스크에서 여권 스캔 → 판정 확인 → 그다음 체크인·수하물 위탁 → 보안검색·출국심사.",
              "초록(GREEN) 판정: 세관 확인 끝, 바로 체크인. 빨강(RED) 판정: 근처 세관 검사장에서 산 물건을 전부 보여 주고 확인.",
              "짐을 부친 뒤에는 수속·환급이 불가하고 부친 짐을 다시 꺼낼 수도 없습니다. 출국심사를 지나면 출발 로비로 돌아갈 수 없습니다.",
              "산 물건은 전부 손에 들고 가야 합니다. 면세품은 세관 확인이 끝나기 전까지 위탁수하물에 넣지 않습니다.",
              "가고시마 공항: 키오스크는 국제선 터미널 1층(체크인 카운터 앞)에 있습니다. 가고시마 공항은 VJW 온라인 세관 확인 대상 7개 공항(신치토세·나리타·하네다·주부·간사이·후쿠오카·나하)이 아니므로, 스마트폰 VJW가 아니라 공항 키오스크에서 여권 스캔이 필수입니다.",
              "VJW 면세 2D 코드는 스크린샷으로 쓸 수 없습니다 — 매장에서 앱 화면을 직접 보여 줍니다."
            ],
            note: "출처: 일본 재무성 세관 ‘외국인 여행자 면세 제도(리펀드)’ 안내 · 디지털청 VJW ‘리펀드 수속’ 공지(2026-11-02) · 가고시마 공항 안내 (2026-12 확인)." },
          { no: "6", t: "자주 하는 실수",
            list: [
              "VJW를 안 하면 입국이 안 된다? → 아닙니다. VJW는 권장 사항이고 종이 서류로도 입국할 수 있습니다.",
              "체류 예정 기간을 90일 넘게 적기 → 단기 체류는 90일 이하.",
              "면세품을 먼저 부치고 키오스크에 오기 → 세관 확인 전에 부치면 환급 불가.",
              "가고시마 공항에서 VJW 온라인 환급을 쓰려다 실패 → 이 공항은 키오스크만 됩니다.",
              "육가공품을 선물이라며 가방에 넣기 → 소량·진공포장도 반입 금지."
            ] }
        ],
        links: [
          { l: "Visit Japan Web (한국어)", u: "https://services.digital.go.jp/ko/visit-japan-web/" },
          { l: "이용 안내 (VJW)", u: "https://services.digital.go.jp/ko/visit-japan-web/guide/" },
          { l: "면세 환급 안내 (일본 세관)", u: "https://www.customs.go.jp/kaigairyoko/taxrefund.htm" },
          { l: "리펀드 안내 PDF (한국어)", u: "https://www.customs.go.jp/kaigairyoko/taxrefund/refund_korea.pdf" },
          { l: "가고시마 공항 면세 수속", u: "https://www.koj-ab.co.jp/ap-information/2026/10/-tax-exemption-refund-program-for-foreign-visitors.html" }
        ],
        source: "출처: 디지털청 Visit Japan Web · 일본 재무성 세관 ‘외국인 여행자 면세 제도’ · 출입국재류관리청 ‘외국인입국기록(ED 카드)’ · 농림수산성 동식물검역 (2026-12-31 확인)"
      }
    },
    en: {
      cn: {
        btn: "📝 China arrival card manual",
        kicker: "CHINA · ARRIVAL CARD",
        title: "China arrival card manual",
        sub: "The paper card handed out on the plane and the online arrival card (CDAC) filed before departure — field-by-field examples and the arrival steps at the airport.",
        updated: "Checked 31 Dec 2026 · online filing in use since 20 Nov 2025",
        sections: [
          { no: "1", t: "Who files it, and when", lead: "Every foreign visitor entering China hands in an arrival card (an online QR receipt or a paper card) at immigration. Visa-free entry does not waive the arrival card.",
            list: [
              "Who: foreign visitors on short trips — tourism, business, visiting family. Korean passports get 30 days visa-free (extended to 31 Dec 2028). Work, study and reporting need a visa.",
              "Online (CDAC): free before departure through the National Immigration Administration site (s.nia.gov.cn), the ‘移民局 12367’ app, or the WeChat / Alipay mini program. You get one QR receipt (回执) per person — save the PDF and a screenshot. One card covers one entry.",
              "Paper card: handed out on board or laid out at the arrival hall (before immigration). The current form is light blue, printed in Chinese and English. Some airports may use a different colour — read the field names on the card you are given.",
              "Could not file online? That is fine — at the arrival hall you can still file by the QR code, the self-service devices, or a paper card."
            ],
            note: "Bring your own pen — the card is handed out without one on many flights." },
          { no: "2", t: "What to have ready (save it in your phone)",
            list: [
              "Passport (copy the English surname, given names, passport number, date of birth exactly)",
              "Arrival flight number — the last leg into China (e.g. KE 123, 9C 8888)",
              "First hotel in China: English name, English address, phone number (screenshot or note)",
              "Your mobile number with country code (+82 …)",
              "Return flight number and date (for the departure question on the back)",
              "Visa number if you hold a visa — if not, tick ‘免签 Visa-Free’"
            ] },
          { no: "3", t: "Front — field by field",
            rows: [
              ["姓 Surname", "Surname in English capitals (e.g. SHIN)"],
              ["名 Given names", "Given names in English capitals (e.g. DONGMAN)"],
              ["性別 Sex", "Tick 男 or 女 (Male / Female)"],
              ["國籍 Nationality", "Country on your passport, in English (e.g. REPUBLIC OF KOREA)"],
              ["出生日期 Date of birth", "YYYY-MM-DD (e.g. 1980-10-29)"],
              ["中文姓名 Chinese name", "Your Chinese name if you have one; otherwise leave blank"],
              ["旅行證件號碼 Passport No.", "Passport number exactly (e.g. M12345678)"],
              ["簽證號碼 Visa No. / 免簽 Visa-Free", "Visa holders write the visa number. Visa-free visitors leave the number blank and tick ‘免簽 Visa-Free’ — the current card has this box."],
              ["抵達航班/車次/船名 Arrival flight / train / ship", "The last leg into China (e.g. KE 123)"],
              ["入境事由 Purpose of visit", "Tick one: 旅遊 (tourism) · 訪問/商務 (visit / business) · 探親 (visiting relatives) · 過境 (transit) · 其他 (other)"],
              ["本人電話號碼 Phone", "Mobile number with country code (e.g. +82 10-3006-0247)"],
              ["在華經停和目的城市 Cities in China", "The cities you will visit (e.g. XI'AN)"],
              ["在華住址或旅館名稱 Address / Hotel in China", "Hotel name and street address in English; the city goes in the ‘市 City’ box (e.g. XI'AN). The city alone is not enough."]
            ],
            note: "Write in block capitals. Shorten if a box is too small; if you make a mistake, strike one line through it and write again beside it." },
          { no: "4", t: "Back — three questions and a signature",
            list: [
              "是否定妥出境行程 — Is your departure booked? If yes, give the date and flight number; if not, tick ‘否’.",
              "是否有中方邀請單位或邀請人 — Do you have a Chinese host company or host person? If yes, write the name, address and phone; for tourism without a host, tick ‘否’.",
              "過去兩年去過的國家和地區 — Countries and regions you visited in the past two years.",
              "簽名 Signature — Sign in the same handwriting as your passport signature."
            ],
            note: "Giving false information at entry can lead to refusal of entry (rule in force since 15 Sep 2026)." },
          { no: "5", t: "On arrival — the immigration steps",
            list: [
              "1 · Fingerprints and photo at the entrance to immigration (ages 14–70; may be waived if already registered)",
              "2 · At the desk, hand over your passport and arrival card (or the online QR). If asked about your purpose, hotel or length of stay, show the hotel booking on your phone.",
              "3 · Check your entry stamp. Automated gates leave no stamp — print the entry record at the airport.",
              "4 · Collect your bags and go through customs. Declare cash over ¥20,000 or foreign currency over US$5,000; otherwise take the green channel."
            ],
            note: "All international flights at Xi'an Xianyang Airport use Terminal 5. Metro Line 14 (机场(T5)) is inside the arrival level." },
          { no: "6", t: "What not to bring",
            list: [
              "Meat products (sausage, jerky, ham, bacon, salami) and fresh fruit or vegetables are generally banned. Processing and vacuum packing do not help — a quarantine certificate is required.",
              "Drugs, firearms, explosives, counterfeit goods and illegal publications are prohibited.",
              "Cash: declare more than ¥20,000 in yuan or US$5,000 in foreign currency.",
              "Prescription medicine: keep the original box and prescription, and only what you need for the trip."
            ],
            note: "Rules and limits change — check China Customs and National Immigration Administration notices before you fly." },
          { no: "7", t: "Common mistakes",
            list: [
              "Swapping surname and given names → 姓 Surname gets the family name, 名 Given names gets the rest.",
              "Writing ‘VISA-FREE’ in the visa number box → the current card has a ‘免簽 Visa-Free’ tick box.",
              "Writing only the city or ‘hotel’ → hotel name, address and city.",
              "Reusing a QR from an earlier trip → one card per entry.",
              "Copycat sites asking for a fee → the official s.nia.gov.cn is free."
            ] }
        ],
        links: [
          { l: "Online arrival card (official)", u: "https://s.nia.gov.cn/ArrivalCardFillingPC/" },
          { l: "National Immigration Administration", u: "https://www.nia.gov.cn/" }
        ],
        source: "Sources: China National Immigration Administration online arrival card notice (in force 20 Nov 2025) · Chinese Embassy in Korea visa-free notice (2 Dec 2026) · current paper arrival card (checked Dec 2026)"
      },
      jp: {
        btn: "📱 Visit Japan Web · customs · tax refund manual",
        kicker: "JAPAN · VISIT JAPAN WEB",
        title: "Visit Japan Web · customs · tax refund manual",
        sub: "Visit Japan Web (VJW) step by step, the paper disembarkation and customs forms, and the tax refund system that changed on 1 November 2026 — written for Kagoshima Airport.",
        updated: "Checked 31 Dec 2026 · Digital Agency VJW · Japan Customs · MAFF quarantine",
        sections: [
          { no: "1", t: "First, the essentials",
            list: [
              "Visit Japan Web (VJW) is the official Digital Agency web service. It is recommended, not required — the paper disembarkation card and customs declaration still work.",
              "One account can hold the whole family, but each person gets their own QR code. Children need their own code too.",
              "On paper you need ① the disembarkation card for foreigners (ED card — Japanese / English / Korean version) and ② one customs declaration form. Both are handed out on board, and Korean forms are at the airport.",
              "Rules and app screens change — check the official pages once more before you fly."
            ] },
          { no: "2", t: "VJW registration, step by step (before the trip)",
            list: [
              "STEP 0 · Create an account: sign up with an email address and log in.",
              "STEP 1 · Traveller information: scan your passport photo page; check name, passport number and date of birth one letter at a time.",
              "STEP 2 · Arrival / return schedule: date of entry, arrival flight number, first hotel in Japan (name, address, phone).",
              "STEP 3 · Immigration and customs information: answer the quarantine (health) questions, then fill in the foreigner’s disembarkation record and the customs declaration.",
              "STEP 4 · Show the 2D code: immigration and customs QR codes appear on one screen. Save a screenshot so it opens without Wi-Fi.",
              "Enter a stay of 90 days or less for a short visit (more than 90 days is the most common typing mistake)."
            ],
            note: "Registration opens two weeks before departure. You can also do it on airport Wi-Fi, but it makes arrival and customs faster. The VJW QR is used at the immigration desk and at the customs electronic declaration device; after declaring there you can use the electronic gate." },
          { no: "3", t: "On paper (without VJW)",
            list: [
              "① Disembarkation card for foreigners (ED card) — hand it in at immigration. Japanese/English/Korean version available; fill it in English or Japanese.",
              "· 氏名 (name), 生年月日 (date of birth, YYYY-MM-DD), 現住所 (country, city), 渡航目的 (sightseeing / business / visiting relatives / other), 航空機便名 (last flight), 日本滞在予定期間 (90 days or less), 日本の連絡先 (first hotel address and phone).",
              "· Answer the three questions on the back (deportation or entry refusal; criminal conviction in Japan or elsewhere; possession of controlled substances, firearms, crossbow, swords or explosives) and sign at the bottom.",
              "② Customs declaration for personal effects and unaccompanied baggage — one form. A Korean version (C-5360-C) is available. A family inspected together submits one form from its representative.",
              "· Front: flight number, departure place, name, address and phone in Japan, occupation, date of birth, passport number, number of family members travelling with you (20+, 6–19, under 6), signature.",
              "· Questions: prohibited items (drugs, firearms, explosives) / restricted items (meat, vegetables, fruit, plants and animals) / gold bullion, purchases, commercial goods, items carried for others / cash, securities or precious metals over the thresholds / unaccompanied baggage sent separately.",
              "· If every answer is ‘いいえ’ (No), you do not fill in the back (the list of items). Leave by the green channel; if you have something to declare, show it to customs staff in the red channel.",
              "③ Banned: meat products — sausage, jerky, ham, prosciutto, bacon, salami — are refused even in small amounts. Dumplings, gimbap, burgers or in-flight meals containing any meat are the same. Fresh fruit, vegetables and rice are generally banned. Breaking this can bring a sentence of up to 3 years or a fine of up to ¥3,000,000."
            ],
            note: "If you still have such food, tell the animal and plant quarantine counter before you throw it away, or use the self-disposal box. Sources: Japan Customs declaration form C-5360 · MAFF animal and plant quarantine (checked Dec 2026)." },
          { no: "4", t: "Tax-free shopping from 1 November 2026 — the ‘refund method’",
            lead: "For purchases made on or after 1 November 2026, shops no longer take the tax off at the till. You pay the full tax-included price, have customs confirm the goods when you leave, and the consumption tax is then refunded.",
            list: [
              "At the shop: ¥5,000 or more before tax at the same shop on the same day (about ¥5,500 with 10% tax for standard goods, ¥5,400 for 8% food).",
              "Show your original passport and pay the tax-included price. Register how you want the refund (card, bank account, app, cash…). The method depends on the shop and its refund operator.",
              "The general-goods / consumables split, the ¥500,000 consumables cap and the sealed bag are gone. But food, drink, cosmetics and medicine (consumables) that you eat or use in Japan are not refunded.",
              "Checks are per receipt — if one item on a receipt is missing, the whole receipt loses its refund. Pay for what you will use on the trip separately from gifts you will take home.",
              "Leave Japan and get the customs check within 90 days of purchase.",
              "The refund is sent after customs confirms, by the method you registered with the shop or its refund operator. Kagoshima Airport has no cash refund counter — check the card, bank or app method at the shop."
            ] },
          { no: "5", t: "Departure day — always before check-in (bag drop)",
            list: [
              "Order: arrive at the airport → scan your passport at the tax-refund kiosk in the departure lobby → read the result → then check in and drop your bags → security and immigration.",
              "GREEN: customs is done, go and check in. RED: show all the goods you bought to customs staff at the inspection desk nearby.",
              "After you drop your bags you cannot do the procedure or get the refund, and the airline will not hand the bag back. Once past immigration you cannot return to the departure lobby.",
              "Keep every purchased item with you. The check is per receipt, so one missing item cancels the refund for that receipt. Do not put tax-free goods in checked baggage before the customs check.",
              "Kagoshima Airport: the kiosk is on the first floor of the international terminal, in front of the check-in counters. Kagoshima is NOT one of the seven airports (New Chitose, Narita, Haneda, Chubu, Kansai, Fukuoka, Naha) that allow the VJW online customs check, so the airport kiosk passport scan is mandatory — not the VJW app.",
              "The VJW tax-free 2D code cannot be used as a screenshot — show it in the app at the shop."
            ],
            note: "Sources: Japan Customs tax exemption (refund) pages · Digital Agency VJW ‘tax refund procedure’ notice (2 Nov 2026) · Kagoshima Airport notice (checked Dec 2026)." },
          { no: "6", t: "Common mistakes",
            list: [
              "‘No VJW means no entry’? No — VJW is recommended; the paper forms still work.",
              "Writing a stay longer than 90 days → short visits are 90 days or less.",
              "Dropping your bags before the kiosk → no customs check, no refund.",
              "Trying the VJW online refund at Kagoshima Airport → this airport is kiosk only.",
              "Packing meat products as a gift → small amounts and vacuum packs are banned too."
            ] }
        ],
        links: [
          { l: "Visit Japan Web (English)", u: "https://services.digital.go.jp/en/visit-japan-web/" },
          { l: "How to use (VJW)", u: "https://services.digital.go.jp/en/visit-japan-web/guide/" },
          { l: "Tax exemption (refund) — Japan Customs", u: "https://www.customs.go.jp/kaigairyoko/taxrefund.htm" },
          { l: "Refund leaflet (English PDF)", u: "https://www.customs.go.jp/kaigairyoko/taxrefund/refund_english.pdf" },
          { l: "Kagoshima Airport tax refund", u: "https://www.koj-ab.co.jp/ap-information/2026/10/-tax-exemption-refund-program-for-foreign-visitors.html" }
        ],
        source: "Sources: Digital Agency Visit Japan Web · Japan Customs tax exemption (refund) program · Immigration Services Agency disembarkation card (ED card) · MAFF quarantine (checked 31 Dec 2026)"
      }
    }
  };
})();
