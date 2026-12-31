/* Field Note — 출발 전 준비 매뉴얼 (draft only).
   Data for the manual block at the top of the checklist tab (02). hub.js draws it only when this file is
   loaded, so the live hub pages keep that block untouched.
   Every link below was opened and checked on 2026-12-10; no URL is invented. */
(function () {
  "use strict";
  window.HUB_MANUAL = {
    ko: {
      cn: {
        title: "출발 전 준비 매뉴얼",
        sub: "여권과 입국 신고부터 결제·지도·통신까지, 이 순서대로 끝내면 중국에서 막히는 일이 없습니다. 링크는 새 탭에서 열립니다.",
        note: "2026년 12월 10일 확인. 요금·규정·앱 화면은 바뀔 수 있으니 출발 전에 공식 안내를 한 번 더 보세요.",
        sections: [
          { no: "1", t: "여권 · 입국", items: [
            { t: "여권 유효기간 6개월 이상 남았는지",
              d: "중국 규정은 '체류 기간만큼 유효'면 되지만, 항공사 탑승 수속과 여행자보험은 6개월을 요구하는 경우가 많습니다. 만료가 6개월 안쪽이면 미리 갱신하세요." },
            { t: "무비자 입국 — 2028년 12월 31일까지",
              d: "일반여권 소지자는 관광·비즈니스·친지 방문·교류 방문·경유 목적으로 최대 30일 비자 없이 체류합니다. 체류 기간은 입국 다음 날부터 셉니다. 취업·유학·취재는 해당되지 않습니다.",
              u: "kr.china-embassy.gov.cn",
              links: [{ l: "대사관 공지", u: "https://kr.china-embassy.gov.cn/kor/lsfw/lszj/202612/t20261202_12071714.htm" }] },
            { t: "온라인 입국카드 (2025년 11월 20일부터)",
              d: "출국 전에 입국 정보를 온라인으로 신고하고 QR을 저장해 두면 종이 입국카드를 쓰지 않습니다. 국가이민관리국(NIA) 누리집, '이민국 12367' 앱, 위챗·알리페이 미니프로그램 어디서든 됩니다.",
              manual: "cn",
              u: "s.nia.gov.cn/ArrivalCardFillingPC",
              links: [{ l: "입국카드 작성", u: "https://s.nia.gov.cn/ArrivalCardFillingPC/" }, { l: "NIA 누리집", u: "https://www.nia.gov.cn/" }] },
            { t: "입국심사에서 보여 줄 것",
              d: "귀국(또는 제3국행) 항공권, 숙소 주소와 전화번호, 방문 일정. 무비자 입국은 목적과 체류 일수를 소명해야 하므로 예약 화면을 캡처해 두세요." },
            { t: "숙소 등록(주숙등기)",
              d: "호텔·에어비앤비는 자동으로 등록되지만, 지인 집에 머물면 입국 24시간 안에 가까운 파출소에서 임시숙소 등록을 해야 합니다." }
          ]},
          { no: "2", t: "결제 세팅", items: [
            { t: "Alipay(알리페이) — 해외카드 등록",
              d: "앱을 설치하고 국제판으로 가입한 뒤 Visa·Mastercard·JCB·Diners·Discover 카드를 등록하면 매장 대부분에서 QR 결제가 됩니다. 200위안 이하는 플랫폼 수수료 0, 넘는 금액에만 3%가 붙습니다. 송금·홍바오는 해외카드로 되지 않습니다.",
              u: "alipayplus.com · alipay.com",
              links: [{ l: "해외카드 안내", u: "https://www.alipayplus.com/pay-in-the-chinese-mainland/" }, { l: "alipay.com", u: "https://www.alipay.com/" }] },
            { t: "WeChat Pay(위챗페이) — 여권 실명인증",
              d: "위챗 설치 → 나 > 서비스 > 지갑 > 은행카드에서 여권으로 인증하고 해외카드를 붙입니다. 간편 등록만 하면 건당 3,000위안·연 15,000위안 한도이고, 여권 사진까지 올려 인증하면 한도가 크게 올라갑니다.",
              u: "pay.weixin.qq.com · wechat.com",
              links: [{ l: "카드 안내", u: "https://pay.weixin.qq.com/doc/user/4021838768" }, { l: "wechat.com", u: "https://www.wechat.com/en" }] },
            { t: "실물 카드와 현금을 나눠 두기",
              d: "시장·택시·소도시는 QR 결제가 안 되는 곳이 있습니다. Visa·Mastercard 실물카드와 200~500위안 현금을 따로 챙기세요. 유니온페이 카드는 대부분의 단말기에서 됩니다." },
            { t: "지하철·버스 결제",
              d: "시안·상하이는 알리페이의 '교통' 미니앱으로 지하철 QR을 쓸 수 있고, 역 발매기에서 1회권을 사도 됩니다. 택시는 디디추싱(3번 항목)을 쓰세요." }
          ]},
          { no: "3", t: "지도 · 호출 · 번역", items: [
            { t: "高德地圖 Amap(고덕지도)",
              d: "중국 본토에서는 구글 지도가 거의 작동하지 않습니다. Amap은 지하철·버스 경로와 도보 시간이 정확하고 영어 화면을 지원합니다. 출국 전에 설치해 두세요.",
              u: "amap.com",
              links: [{ l: "amap.com", u: "https://www.amap.com/" }] },
            { t: "바이두맵 — 보조 지도",
              d: "Amap에서 안 나오는 로컬 식당·골목은 바이두맵이 낫습니다. 중국어 이름으로 검색해야 정확하니, 가려는 곳의 중국어 이름을 메모해 두세요.",
              u: "map.baidu.com",
              links: [{ l: "map.baidu.com", u: "https://map.baidu.com/" }] },
            { t: "디디추싱(DiDi) — 택시 호출",
              d: "알리페이·위챗 안의 디디 미니앱으로 부르면 별도 앱이나 중국 번호 없이 해외카드로 결제됩니다. 국제판 앱은 영어 화면을 지원합니다. 기사님께 목적지 중국어 주소를 보여 주세요.",
              u: "didiglobal.com",
              links: [{ l: "didiglobal.com", u: "https://www.didiglobal.com/" }] },
            { t: "파파고 · 번역기",
              d: "오프라인 중국어 팩을 미리 내려받고, 카메라 번역으로 메뉴판을 읽습니다. 3~4문장은 미리 번역해 캡처해 두면 지하철·택시에서 빠릅니다.",
              u: "papago.naver.com",
              links: [{ l: "papago.naver.com", u: "https://papago.naver.com/" }] }
          ]},
          { no: "4", t: "통신 · 인터넷", items: [
            { t: "로밍 · eSIM · 유심 고르기",
              d: "한국 통신사 로밍이나 홍콩·마카오를 경유하는 eSIM은 데이터가 중국 본토 검열망을 거치지 않아 구글·카카오톡이 그대로 열립니다. 중국 본토 통신사 유심·eSIM은 구글과 카톡이 막힙니다.",
              ad: 1, links: [{ l: "에어알로 eSIM 요금 보기", u: "https://airalo.pxf.io/c/8439579/1818044/15608?u=https%3A%2F%2Fwww.airalo.com%2Fchina-esim" }] },
            { t: "데이터 용량",
              d: "지도·번역·사진 위주면 1일 300~500MB로 충분합니다. 3~5일 일정이면 3GB/5일 상품이 무난하고, 영상 통화를 자주 하면 하루 1GB로 잡으세요." },
            { t: "VPN은 허가받은 것만",
              d: "중국은 정부 허가를 받은 VPN만 합법입니다. 회사 업무로 쓴다면 회사 보안 정책을 먼저 확인하고, 현지에 도착한 뒤 무료 VPN을 내려받는 일은 피하세요." },
            { t: "출국 전 오프라인 저장",
              d: "구글 지도 '오프라인 지도', 항공권·호텔 바우처 PDF, 여권 사진, 비상 연락처를 휴대폰에 저장해 두면 현지에서 인터넷이 막혀도 꺼내 볼 수 있습니다." }
          ]},
          { no: "5", t: "긴급 연락처", items: [
            { t: "110 경찰 · 120 구급 · 119 화재",
              d: "휴대폰에서 바로 걸립니다. 영어 통역 연결이 늦을 수 있으니 숙소 프런트나 동행에게 상황을 알리는 편이 빠릅니다." },
            { t: "영사콜센터 +82-2-3210-0404",
              d: "24시간 한국어 상담. 여권 분실, 사고, 체포·구금 때 가장 먼저 거는 번호입니다. 해외안전여행 앱에서도 연결됩니다.",
              u: "0404.go.kr",
              links: [{ l: "0404.go.kr", u: "https://www.0404.go.kr/" }] },
            { t: "주중 한국대사관 · 총영사관",
              d: "베이징 주중대사관 영사부, 상하이·시안 관할은 총영사관이 맡습니다. 여권을 잃으면 경찰 신고서를 먼저 받고 영사관에 가야 합니다." }
          ]}
        ]
      },
      jp: {
        title: "출발 전 준비 매뉴얼",
        sub: "여권과 Visit Japan Web 등록부터 결제·교통·통신까지, 이 순서대로 끝내면 가고시마에서 막히는 일이 없습니다. 링크는 새 탭에서 열립니다.",
        note: "2026년 12월 10일 확인. 요금·규정·앱 화면은 바뀔 수 있으니 출발 전에 공식 안내를 한 번 더 보세요.",
        sections: [
          { no: "1", t: "여권 · 입국", items: [
            { t: "여권 유효기간 확인",
              d: "일본 입국은 체류 기간만큼 유효하면 되지만, 항공사와 여행자보험이 6개월을 요구하는 경우가 있습니다. 만료가 6개월 안쪽이면 갱신하세요." },
            { t: "무비자 90일 (단기 체류)",
              d: "관광·상용·친지 방문은 최대 90일 비자 없이 체류합니다. 취업·유학·장기 체류는 비자가 필요합니다." },
            { t: "Visit Japan Web 등록",
              d: "여행 2주 전부터 등록할 수 있습니다. 입국심사와 세관신고 QR이 하나로 통합돼(2024년 1월) 공항에서 화면 하나만 보여 주면 됩니다. 동반 가족은 한 계정에 함께 등록할 수 있고, 제시는 스마트폰으로 합니다.",
              manual: "jp",
              u: "vjw.digital.go.jp",
              links: [{ l: "등록 사이트", u: "https://www.vjw.digital.go.jp/" }, { l: "한국어 안내", u: "https://services.digital.go.jp/ko/visit-japan-web/" }] },
            { t: "비짓재팬 사칭 사이트 주의",
              d: "2026년 5월 일본 세관이 비짓재팬을 사칭한 사이트와 유료 대행 업체를 경고했습니다. 주소가 digital.go.jp로 끝나는지 확인하고, 여권 정보는 공식 사이트에만 넣으세요." },
            { t: "도착 후 QR 사용",
              d: "입국심사 카운터와 세관 전자신고 단말기에서 같은 QR을 씁니다. 인터넷이 끊겨도 오프라인 모드에서 표시됩니다. 등록 내용을 고치면 QR을 다시 띄우세요." }
          ]},
          { no: "2", t: "결제 · 교통", items: [
            { t: "모바일 Suica · PASMO (아이폰 지갑)",
              d: "지갑 앱 → + → 교통카드 → Suica를 추가하고 충전해 쓰면 개찰구에서 휴대폰만 대면 됩니다. 해외 발급 카드는 충전이 거절되는 일이 잦고, Mastercard 계열이 상대적으로 잘 됩니다. 안 되면 역 발매기에서 현금으로 실물 IC카드를 사세요.",
              u: "support.apple.com/ko-kr/108772",
              links: [{ l: "애플 안내", u: "https://support.apple.com/ko-kr/108772" }] },
            { t: "트래블월렛 · 트래블로그",
              d: "엔화를 매매기준율로 충전하고 결제 수수료가 0%입니다. 트래블로그는 세븐일레븐(세븐뱅크) ATM, 트래블월렛은 이온뱅크 ATM이 무료였는데, 2026년 12월 이온은행이 해외 발급 카드 출금에 수수료를 받기 시작한다는 안내가 있습니다. 출금 전 화면에서 수수료를 꼭 확인하세요.",
              u: "travel-wallet.com · hanacard.co.kr",
              links: [{ l: "트래블월렛", u: "https://www.travel-wallet.com/ko" }, { l: "하나카드", u: "https://www.hanacard.co.kr/" }] },
            { t: "현찰 3~5만 엔",
              d: "온천 입욕세, 지역버스, 지란·야쿠시마의 작은 가게는 현금이 편합니다. 큰 결제는 카드로, 남은 엔화는 다음 여행에 쓰면 재환전 수수료가 없습니다." },
            { t: "가고시마 시내 교통",
              d: "시덴은 200엔 균일, 1일권 700엔입니다. 사쿠라지마 페리는 편도 250엔·15분이고 4:00~23:30에 뜹니다. 시내+사쿠라지마를 하루에 돌면 CUTE 1일권(1,400엔)이 이득입니다." }
          ]},
          { no: "3", t: "지도 · 예약 · 패스", items: [
            { t: "Google Maps",
              d: "일본에서는 구글 지도가 그대로 작동하고 버스 시간표까지 나옵니다. 기리시마·야쿠시마처럼 버스 편이 적은 곳은 오프라인 지도도 함께 받아 두세요.",
              u: "google.com/maps",
              links: [{ l: "구글 지도", u: "https://www.google.com/maps" }] },
            { t: "야후 환승안내 · 조르단",
              d: "환승, 요금, 막차 시간까지 정확합니다. JR·시덴·버스를 섞는 날은 두 앱을 함께 쓰면 편합니다.",
              u: "transit.yahoo.co.jp · jorudan.co.jp",
              links: [{ l: "야후 환승", u: "https://transit.yahoo.co.jp/" }, { l: "조르단", u: "https://www.jorudan.co.jp/" }] },
            { t: "산큐패스 (SUNQ PASS)",
              d: "규슈 7현과 시모노세키 버스 약 2,400노선을 무제한으로 탑니다. 2·3·4일권이 있고 스마트폰 디지털권은 카드·알리페이·위챗페이로 결제합니다. 사쿠라지마행 페리 일부도 포함됩니다.",
              u: "sunqpass.jp/kr",
              links: [{ l: "산큐패스", u: "https://www.sunqpass.jp/kr/" }] },
            { t: "JR큐슈 레일패스",
              d: "가고시마는 '전큐슈' 패스만 해당합니다(북큐슈 패스 불가). 전큐슈 3일 22,000엔·5일 24,000엔·7일 26,000엔이고, 온라인 예약은 1,000엔씩 쌉니다. 승차일 1개월 전 오전 10시부터 예약되고, 역 창구에서 여권으로 교환합니다.",
              u: "jrkyushu.co.jp/korean/railpass",
              links: [{ l: "JR큐슈", u: "https://www.jrkyushu.co.jp/korean/railpass/" }] }
          ]},
          { no: "4", t: "통신 · 전압", items: [
            { t: "eSIM 또는 유심",
              d: "출국 전에 설치하고 공항에서 개통 테스트를 하세요. 가고시마 시내는 잘 터지지만 기리시마 산간·야쿠시마 산중은 약합니다. 일본은 구글·카톡이 그대로 되니 로밍도 무난합니다.",
              ad: 1, links: [{ l: "에어알로 eSIM 요금 보기", u: "https://airalo.pxf.io/c/8439579/1386718/15608" }] },
            { t: "110V 돼지코 어댑터",
              d: "일본은 100V A형 2핀입니다. 휴대폰 충전기는 대부분 그대로 되지만, 드라이어·고데기는 변압기까지 필요할 수 있습니다." },
            { t: "보조배터리는 기내 반입",
              d: "160Wh 이하만 기내 가방에 넣고, 단자는 절연 테이프로 막으세요. 위탁수하물에는 넣을 수 없습니다." }
          ]},
          { no: "5", t: "긴급 연락처", items: [
            { t: "110 경찰 · 119 구급·소방 · 118 해상보안청",
              d: "구급차는 '큐큐(救急)'라고 말하면 됩니다. 바다·페리에서 생긴 사고는 118입니다." },
            { t: "영사콜센터 +82-2-3210-0404",
              d: "24시간 한국어 상담. 여권 분실·사고 때 가장 먼저 거는 번호입니다.",
              u: "0404.go.kr",
              links: [{ l: "0404.go.kr", u: "https://www.0404.go.kr/" }] },
            { t: "재팬 비지터 핫라인 050-3816-2787",
              d: "일본정부관광국(JNTO) 24시간 상담. 영어·중국어·한국어로 여행 중 문제를 도와줍니다." }
          ]}
        ]
      }
    },
    en: {
      cn: {
        title: "Before-you-fly manual",
        sub: "Passport and arrival card, payments, maps and data — do these in order and nothing stops you in China. Links open in a new tab.",
        note: "Checked 10 December 2026. Fees, rules and app screens change — read the official page once more before you fly.",
        sections: [
          { no: "1", t: "Passport & entry", items: [
            { t: "Passport valid for at least six months",
              d: "China asks only that it covers your stay, but airlines and travel insurers often want six months. Renew early if it expires sooner." },
            { t: "Visa-free entry — until 31 December 2028",
              d: "Ordinary-passport holders may stay up to 30 days without a visa for tourism, business, visiting relatives, exchange visits and transit. The 30 days count from the day after entry. Work, study and reporting are excluded.",
              u: "kr.china-embassy.gov.cn",
              links: [{ l: "Embassy notice", u: "https://kr.china-embassy.gov.cn/kor/lsfw/lszj/202612/t20261202_12071714.htm" }] },
            { t: "Online arrival card (since 20 Nov 2025)",
              d: "Report your entry online before you fly and keep the QR — no paper arrival card at the desk. It works on the NIA website, the 12367 app, or the WeChat / Alipay mini program.",
              manual: "cn",
              u: "s.nia.gov.cn/ArrivalCardFillingPC",
              links: [{ l: "Arrival card", u: "https://s.nia.gov.cn/ArrivalCardFillingPC/" }, { l: "NIA site", u: "https://www.nia.gov.cn/" }] },
            { t: "What immigration may ask for",
              d: "A return or onward ticket, your hotel address and phone number, and your itinerary. Visa-free entry has to show purpose and length, so keep booking screenshots on the phone." },
            { t: "Accommodation registration",
              d: "Hotels and Airbnb register you automatically. Staying at a friend's home means registering at the local police station within 24 hours of arrival." }
          ]},
          { no: "2", t: "Payments", items: [
            { t: "Alipay — add an international card",
              d: "Install the app, sign up for the international version and add a Visa, Mastercard, JCB, Diners or Discover card. Under 200 yuan there is no platform fee; above it, 3%. Transfers and red packets do not work with foreign cards.",
              u: "alipayplus.com · alipay.com",
              links: [{ l: "Card guide", u: "https://www.alipayplus.com/pay-in-the-chinese-mainland/" }, { l: "alipay.com", u: "https://www.alipay.com/" }] },
            { t: "WeChat Pay — passport verification",
              d: "WeChat → Me → Services → Wallet → Bank Cards, verify with your passport, then add the foreign card. Quick registration caps you at 3,000 yuan per payment and 15,000 yuan a year; uploading a passport photo raises the cap sharply.",
              u: "pay.weixin.qq.com · wechat.com",
              links: [{ l: "Card guide", u: "https://pay.weixin.qq.com/doc/user/4021838768" }, { l: "wechat.com", u: "https://www.wechat.com/en" }] },
            { t: "Carry a plastic card and some cash",
              d: "Markets, taxis and smaller towns still fail on QR. Keep a physical Visa or Mastercard and 200–500 yuan in cash separately. UnionPay cards work on almost every terminal." },
            { t: "Metro and bus",
              d: "In Xi'an and Shanghai the Alipay Transport mini program gives you a metro QR; ticket machines work too. For taxis use DiDi (section 3)." }
          ]},
          { no: "3", t: "Maps, rides & translation", items: [
            { t: "Amap (高德地图)",
              d: "Google Maps barely works in mainland China. Amap gives accurate metro, bus and walking times and has an English interface. Install it before you fly.",
              u: "amap.com",
              links: [{ l: "amap.com", u: "https://www.amap.com/" }] },
            { t: "Baidu Maps — the second map",
              d: "For local restaurants and alleys Amap misses, Baidu Maps is better. Search by the Chinese name, so note the characters of each place you plan to visit.",
              u: "map.baidu.com",
              links: [{ l: "map.baidu.com", u: "https://map.baidu.com/" }] },
            { t: "DiDi — hailing a taxi",
              d: "Order through the DiDi mini program inside Alipay or WeChat: no separate app or Chinese number, and it bills your foreign card. The international app has an English interface. Show the driver the Chinese address.",
              u: "didiglobal.com",
              links: [{ l: "didiglobal.com", u: "https://www.didiglobal.com/" }] },
            { t: "Papago and offline translation",
              d: "Download the offline Chinese pack, and use the camera to read menus. Translate and screenshot three or four sentences in advance for the metro and taxi.",
              u: "papago.naver.com",
              links: [{ l: "papago.naver.com", u: "https://papago.naver.com/" }] }
          ]},
          { no: "4", t: "Data & the firewall", items: [
            { t: "Roaming, eSIM or a local SIM",
              d: "Korean-carrier roaming and Hong Kong or Macau routed eSIMs send data outside the mainland filtering, so Google and KakaoTalk keep working. A mainland Chinese SIM or eSIM blocks both.",
              ad: 1, links: [{ l: "See Airalo eSIM plans", u: "https://airalo.pxf.io/c/8439579/1818044/15608?u=https%3A%2F%2Fwww.airalo.com%2Fchina-esim" }] },
            { t: "How much data",
              d: "For maps, translation and photos, 300–500 MB a day is plenty. A 3 GB / 5-day plan covers a short trip; if you make video calls daily, plan on 1 GB a day." },
            { t: "VPN: licensed services only",
              d: "China permits only government-licensed VPNs. For work, check your company's security policy first, and avoid downloading free VPNs after you land." },
            { t: "Save everything offline",
              d: "Offline Google Maps, ticket and hotel PDFs, a passport photo and your emergency numbers on the phone — then a blocked connection still leaves you what you need." }
          ]},
          { no: "5", t: "Emergency numbers", items: [
            { t: "110 police · 120 ambulance · 119 fire",
              d: "They dial directly from a mobile. English interpretation can take time, so ask the hotel front desk or a colleague to explain the situation." },
            { t: "Korean Consular Call Center +82-2-3210-0404",
              d: "24-hour help in Korean. The first number to call for a lost passport, an accident or detention.",
              u: "0404.go.kr",
              links: [{ l: "0404.go.kr", u: "https://www.0404.go.kr/" }] },
            { t: "Korean Embassy and consulates in China",
              d: "The consular section of the embassy in Beijing covers the country; consulates general handle Shanghai and Xi'an. If a passport is lost, file a police report first, then go to the consulate." }
          ]}
        ]
      },
      jp: {
        title: "Before-you-fly manual",
        sub: "Passport and Visit Japan Web, payments, transport and data — do these in order and nothing stops you in Kagoshima. Links open in a new tab.",
        note: "Checked 10 December 2026. Fees, rules and app screens change — read the official page once more before you fly.",
        sections: [
          { no: "1", t: "Passport & entry", items: [
            { t: "Check your passport validity",
              d: "Japan asks only that it covers your stay, but airlines and insurers sometimes want six months. Renew if it expires sooner." },
            { t: "Visa-free 90 days (short stay)",
              d: "Tourism, business and visiting relatives are visa-free up to 90 days. Work, study and longer stays need a visa." },
            { t: "Register on Visit Japan Web",
              d: "Registration opens two weeks before arrival. Immigration and customs share one QR (since January 2024), so you show a single screen at the airport. Family members can sit in one account, but show the QR on a phone.",
              manual: "jp",
              u: "vjw.digital.go.jp",
              links: [{ l: "Register", u: "https://www.vjw.digital.go.jp/" }, { l: "Korean guide", u: "https://services.digital.go.jp/ko/visit-japan-web/" }] },
            { t: "Beware of look-alike sites",
              d: "In May 2026 Japanese customs warned about sites and paid agencies imitating Visit Japan Web. Check that the address ends in digital.go.jp, and only enter passport details on the official site." },
            { t: "Using the QR on arrival",
              d: "The same QR works at the immigration counter and the customs e-declaration kiosk, and it still shows offline. If you edit your details, display the QR again." }
          ]},
          { no: "2", t: "Payments & transport", items: [
            { t: "Mobile Suica / PASMO (iPhone Wallet)",
              d: "Wallet → + → Transit Card → Suica, then top it up and tap the phone at the gate. Foreign-issued cards are often declined for top-ups; Mastercard tends to work better. If it fails, buy a plastic IC card with cash at a ticket machine.",
              u: "support.apple.com/ko-kr/108772",
              links: [{ l: "Apple guide", u: "https://support.apple.com/ko-kr/108772" }] },
            { t: "Travel Wallet · Travelog",
              d: "Load yen at the mid-market rate and pay with no conversion fee. Travelog used Seven Bank ATMs free, Travel Wallet used AEON Bank; AEON announced charges on foreign-issued cards from December 2026, so check the fee on the ATM screen before withdrawing.",
              u: "travel-wallet.com · hanacard.co.kr",
              links: [{ l: "Travel Wallet", u: "https://www.travel-wallet.com/ko" }, { l: "Hana Card", u: "https://www.hanacard.co.kr/" }] },
            { t: "30,000–50,000 yen in cash",
              d: "Onsen bathing tax, local buses and small shops in Chiran and Yakushima prefer cash. Pay the big bills by card, and keep leftover yen for the next trip instead of converting back." },
            { t: "Getting around Kagoshima",
              d: "The city tram is a flat 200 yen, a day pass 700 yen. The Sakurajima ferry is 250 yen each way, 15 minutes, running 4:00–23:30. City plus Sakurajima in one day makes the CUTE one-day pass (1,400 yen) cheaper." }
          ]},
          { no: "3", t: "Maps, bookings & passes", items: [
            { t: "Google Maps",
              d: "Google Maps works normally in Japan, bus timetables included. In Kirishima and Yakushima, where buses are few, save the area offline as well.",
              u: "google.com/maps",
              links: [{ l: "Google Maps", u: "https://www.google.com/maps" }] },
            { t: "Yahoo Transit · Jorudan",
              d: "Accurate transfers, fares and last trains. On days that mix JR, tram and bus, use both.",
              u: "transit.yahoo.co.jp · jorudan.co.jp",
              links: [{ l: "Yahoo Transit", u: "https://transit.yahoo.co.jp/" }, { l: "Jorudan", u: "https://www.jorudan.co.jp/" }] },
            { t: "SUNQ Pass",
              d: "Unlimited travel on about 2,400 bus routes across the seven Kyushu prefectures and Shimonoseki, in 2-, 3- or 4-day versions. The phone ticket pays by card, Alipay or WeChat Pay, and some Sakurajima ferries are included.",
              u: "sunqpass.jp/kr",
              links: [{ l: "SUNQ Pass", u: "https://www.sunqpass.jp/kr/" }] },
            { t: "JR Kyushu Rail Pass",
              d: "Kagoshima is covered only by the All Kyushu pass (not Northern Kyushu). All Kyushu is 22,000 yen for 3 days, 24,000 for 5, 26,000 for 7; online booking saves 1,000 yen each. Seats open one month ahead at 10:00, and you exchange the voucher at a station counter with your passport.",
              u: "jrkyushu.co.jp/korean/railpass",
              links: [{ l: "JR Kyushu", u: "https://www.jrkyushu.co.jp/korean/railpass/" }] }
          ]},
          { no: "4", t: "Data & power", items: [
            { t: "eSIM or SIM card",
              d: "Install before you fly and test it at the airport. Central Kagoshima is fine; the Kirishima mountains and Yakushima trails are weak. Google and KakaoTalk work normally in Japan, so roaming is fine too.",
              ad: 1, links: [{ l: "See Airalo eSIM plans", u: "https://airalo.pxf.io/c/8439579/1386718/15608" }] },
            { t: "100 V plug adapter",
              d: "Japan runs 100 V with two flat pins (type A). Phone chargers usually work as-is; hair dryers and straighteners may need a transformer." },
            { t: "Power banks in the cabin",
              d: "Up to 160 Wh goes in cabin baggage only, terminals taped, never in checked luggage." }
          ]},
          { no: "5", t: "Emergency numbers", items: [
            { t: "110 police · 119 ambulance & fire · 118 coast guard",
              d: "Say kyu-kyu for an ambulance. Accidents at sea or on a ferry go to 118." },
            { t: "Korean Consular Call Center +82-2-3210-0404",
              d: "24-hour help in Korean. The first number to call for a lost passport or an accident.",
              u: "0404.go.kr",
              links: [{ l: "0404.go.kr", u: "https://www.0404.go.kr/" }] },
            { t: "Japan Visitor Hotline 050-3816-2787",
              d: "JNTO's 24-hour line in English, Chinese and Korean for problems during a trip." }
          ]}
        ]
      }
    }
  };
})();
