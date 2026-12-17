#!/usr/bin/env python3
"""English text for the two English hubs.

The English hub pages are built from the same sources as the Korean ones, and much of
that source is Korean: opening hours, closing days, the line that says how to get there,
and the meal/bath options under a place. The English page used to print those strings as
they were, so an English reader saw 수요일·휴일 or 11:30~15:30 · 17:30~ (L.O. 확인) in the
middle of an English page.

Everything here is deterministic — a fixed table for the strings that repeat, a word
list and a few patterns for the shapes they repeat in, and, where neither covers a
sentence, one plain English line instead of Korean. The place itself still carries its
exact pin on the map, so dropping an untranslatable address tail loses nothing a reader
can act on.

    hours(s)   opening hours
    closed(s)  closing days
    access(s)  how to get there
    option(s)  a ticket / meal option label
"""
import re

HAN = re.compile("[가-힣]")

# ---------------------------------------------------------------- exact strings
# China: the whole set of Korean hours/closed/access values in src/en_cn.json.
CN_HOURS = {
    "06:00~20:00(동계 19:00)": "06:00–20:00 (winter until 19:00)",
    "07:00~17:00(동계 16:00 마감)": "07:00–17:00 (winter last entry 16:00)",
    "07:00~17:30(동계 07:30~17:00)": "07:00–17:30 (winter 07:30–17:00)",
    "07:00~17:30(동계 16:30 마감)": "07:00–17:30 (winter last entry 16:30)",
    "07:00~18:00(동계 17:30)": "07:00–18:00 (winter until 17:30)",
    "07:00~18:30(동계 17:30)": "07:00–18:30 (winter until 17:30)",
    "08:00~17:00(미사 시간 제외)": "08:00–17:00 (closed during mass)",
    "08:00~17:00(배편 시간)": "08:00–17:00 (around ferry times)",
    "08:00~17:00(배편)": "08:00–17:00 (ferry hours)",
    "08:00~18:00(17:00 매표 마감)": "08:00–18:00 (tickets until 17:00)",
    "08:30~17:00(일요일 미사 시간 제외)": "08:30–17:00 (closed during Sunday mass)",
    "08:30~17:30(동계 16:30 입장 마감)": "08:30–17:30 (winter last entry 16:30)",
    "09:00~17:00(수확 10~11월)": "09:00–17:00 (harvest Oct–Nov)",
    "09:00~17:30(성수기 연장)": "09:00–17:30 (longer in peak season)",
    "09:00~18:00(여름 성수기)": "09:00–18:00 (summer peak season)",
    "09:30~17:30(성수기 연장)": "09:30–17:30 (longer in peak season)",
    "10:00~22:00(스튜디오 투어 별도)": "10:00–22:00 (studio tour separate)",
    "10:00~22:00(야시장 17:00~)": "10:00–22:00 (night market from 17:00)",
    "10:00~23:00(노점 17:00~)": "10:00–23:00 (stalls from 17:00)",
    "24시간": "24 hours",
    "24시간(상점 10:00~21:00)": "24 hours (shops 10:00–21:00)",
    "24시간(상점 10:00~22:00)": "24 hours (shops 10:00–22:00)",
    "24시간(수영 7~9월)": "24 hours (swimming Jul–Sep)",
    "24시간(시설별 상이)": "24 hours (varies by facility)",
    "24시간(유료 시설 별도)": "24 hours (paid facilities separate)",
    "24시간(일부 건물 09:00~17:00)": "24 hours (some buildings 09:00–17:00)",
    "24시간(조명 18:00~22:00)": "24 hours (lights 18:00–22:00)",
    "24시간(회란각 08:00~17:00)": "24 hours (Huilan Pavilion 08:00–17:00)",
    "거리 24시간(상점 10:00~21:00)": "Street open 24 hours (shops 10:00–21:00)",
    "공연 일정에 따름": "According to the show schedule",
    "마을 24시간(식당 10:00~20:00)": "Village open 24 hours (restaurants 10:00–20:00)",
    "전시 일정에 따름": "According to the exhibition schedule",
    "차밭 09:00~17:00": "Tea fields 09:00–17:00",
    "터미널 06:00~22:00": "Terminal 06:00–22:00",
    "터미널 09:00~17:00": "Terminal 09:00–17:00",
}
CN_CLOSED = {"없음": "None", "월요일": "Mondays", "행사 시 휴관": "Closed during events"}
CN_ACCESS = {
    "Airport · 공항bus": "Airport · airport bus",
    "Laixi · bus 1시간 30 min": "Laixi · bus 1 h 30 min",
    "Pingdu · bus 1시간 30 min": "Pingdu · bus 1 h 30 min",
    "Metro 1 · Qingdao North · 역 바로": "Metro 1 · Qingdao North · at the station",
    "Metro 1 · Qingdao Station · 역 바로": "Metro 1 · Qingdao Station · at the station",
    "Metro 8 · Jiaodong Airport · 역 바로": "Metro 8 · Jiaodong Airport · at the station",
    "Metro 1/3 · Qingdao Station · 동출구 walk 8 min": "Metro 1/3 · Qingdao Station · East exit, 8 min walk",
    "Metro 11 · Beijiushui · 관광차 15 min": "Metro 11 · Beijiushui · 15 min by sightseeing bus",
    "Metro 4 · Dahedong · 관광차 15 min": "Metro 4 · Dahedong · 15 min by sightseeing bus",
    "Metro 4 · Dahedong · 관광차 20 min": "Metro 4 · Dahedong · 20 min by sightseeing bus",
    "Metro 11 · Jimo · 셔틀 15 min": "Metro 11 · Jimo · 15 min by shuttle",
    "Metro 13 · Jinshatan · 지하철": "Metro 13 · Jinshatan · by metro",
    "Metro 13 · 진사탐 · taxi 10 min": "Metro 13 · Jinshatan · 10 min by taxi",
    "Metro 2 · 잔산스 · walk 5 min": "Metro 2 · Zhanshan Temple · 5 min walk",
    "Metro 2 · 타이산루 · taxi 10 min": "Metro 2 · Taishan Road · 10 min by taxi",
    "Metro 2 · 하이안루 · walk 12 min": "Metro 2 · Haian Road · 12 min walk",
    "Metro 4 · 사자커 · walk 15 min": "Metro 4 · Shazikou · 15 min walk",
}

# ---------------------------------------------------------------- place names
# Station, port and interchange names that come up in Kagoshima directions.
NAMES = {
    "가고시마추오역": "Kagoshima-Chuo Station", "가고시마중앙역": "Kagoshima-Chuo Station",
    "추오역": "Chuo Station", "중앙역": "Chuo Station",
    "가고시마공항": "Kagoshima Airport", "가고시마공항IC": "Kagoshima Airport IC",
    "가고시마역": "Kagoshima Station", "가고시마키타IC": "Kagoshima-Kita IC",
    "가고시마항": "Kagoshima Port", "가고시마 신항": "Kagoshima New Port",
    "센다이역": "Sendai Station", "사쓰마센다이": "Satsuma-Sendai",
    "이부스키역": "Ibusuki Station", "기리시마진구역": "Kirishima-Jingu Station",
    "기리시마온천역": "Kirishima-Onsen Station", "구시키노역": "Kushikino Station",
    "구시키노IC": "Kushikino IC", "아쿠네역": "Akune Station", "이즈미역": "Izumi Station",
    "시부시역": "Shibushi Station", "시부시항": "Shibushi Port", "시부시IC": "Shibushi IC",
    "다루미즈역": "Tarumizu Station", "다루미즈항": "Tarumizu Port", "타루미즈항": "Tarumizu Port",
    "쓰루미즈항": "Tarumizu Port", "다루미항": "Tarumi Port",
    "가지키역": "Kajiki Station", "가지키IC": "Kajiki IC", "기이레역": "Kiire Station",
    "에이역": "Ei Station", "에이IC": "Ei IC", "니시에이역": "Nishi-Ei Station",
    "하야토역": "Hayato Station", "가이몬역": "Kaimon Station", "시게토미역": "Shigetomi Station",
    "이주인역": "Ijuin Station", "이주인IC": "Ijuin IC", "유노모토역": "Yunomoto Station",
    "고쿠분역": "Kokubu Station", "고쿠부역": "Kokubu Station", "고쿠분IC": "Kokubu IC",
    "고쿠부IC": "Kokubu IC", "오스미IC": "Osumi IC", "오스미나쓰이역": "Osumi-Natsui Station",
    "오스미오카와라역": "Osumi-Okawara Station", "오스미야고로IC": "Osumi-Yagoro IC",
    "야마카와역": "Yamakawa Station", "요코가와역": "Yokogawa Station", "요코가와IC": "Yokogawa IC",
    "히나타야마역": "Hinatayama Station", "다니야마역": "Taniyama Station", "다니야마IC": "Taniyama IC",
    "센간엔역": "Sengan-en Station", "마쿠라자키역": "Makurazaki Station",
    "다카라베역": "Takarabe Station", "구리노역": "Kurino Station", "구리노IC": "Kurino IC",
    "요시마쓰역": "Yoshimatsu Station", "가레이가와역": "Kareigawa Station",
    "사쓰마이마이즈미역": "Satsuma-Imaizumi Station", "히가시이치키역": "Higashi-Ichiki Station",
    "이치키쿠시키노IC": "Ichiki-Kushikino IC", "소오이요IC": "Soo-Iyo IC",
    "소오이야고로IC": "Soo-Yagoro IC", "마쓰야마IC": "Matsuyama IC", "오리구치역": "Origuchi Station",
    "가노야역": "Kanoya Station", "구시라역": "Kushira Station", "히가시이주쿠역": "Higashi-Ijuku Station",
    "우스키역": "Usuki Station", "오야마역": "Oyama Station", "가와카미역": "Kawakami Station",
    "신궁역": "Jingu Station", "스에요시역": "Sueyoshi Station",
    "사쿠라지마항": "Sakurajima Port", "사토항": "Sato Port", "가시마항": "Kashima Port",
    "나가하마항": "Nagahama Port", "네지메항": "Nejime Port", "나카코시키항": "Nakakoshiki Port",
    "니시노오모테항": "Nishinoomote Port", "미야노우라항": "Miyanoura Port", "안보항": "Anbo Port",
    "버스정류장": "bus stop", "버스터미널": "bus terminal", "정류장": "bus stop",
    "시티뷰": "City View bus", "아일랜드뷰": "Island View bus", "마치버스": "Machi bus",
    "시덴": "Shiden tram", "미치노에키": "roadside station",
    "가고시마": "Kagoshima", "가고시마시": "Kagoshima City", "사쿠라지마": "Sakurajima",
    "이부스키": "Ibusuki", "기리시마": "Kirishima", "기리시마시": "Kirishima City",
    "지란": "Chiran", "시부시": "Shibushi", "가노야": "Kanoya", "이즈미": "Izumi",
    "아쿠네": "Akune", "구시키노": "Kushikino", "다루미즈": "Tarumizu", "히오키": "Hioki",
    "히오키시": "Hioki City", "소오": "Soo", "소오시": "Soo City", "다니야마": "Taniyama",
    "야쿠시마": "Yakushima", "다네가시마": "Tanegashima", "고시키섬": "Koshikijima",
    "미나미큐슈": "Minamikyushu", "이치키구시키노": "Ichiki-Kushikino", "이치키": "Ichiki",
    "히가시큐슈": "Higashi-Kyushu", "규슈": "Kyushu", "가세다": "Kaseda",
    "텐몬칸": "Tenmonkan", "텐몬칸도리": "Tenmonkandori", "도소": "Doso",
    "아사히도리": "Asahidori", "이즈로도리": "Izuro-dori", "미야코도리": "Miyakodori",
    "요지로": "Yojiro", "와키다": "Wakida", "다카미바바": "Takamibaba", "시야쿠쇼": "City Hall",
    "코토중학교": "Koto junior high school", "나가시마": "Nagashima", "마키조노": "Makizono",
    "묘켄": "Myoken", "이무타": "Imuta", "히와키": "Hiwaki", "오사키": "Osaki",
    "센간엔": "Sengan-en", "가이몬다케": "Kaimondake", "사쓰마반도": "Satsuma Peninsula",
}

WORDS = {
    # direction
    "에서": "from", "부터": "from", "까지": "to", "방면": "direction", "쪽": "side",
    "하차": "stop", "승차": "board", "환승": "transfer", "도보": "walk", "차로": "by car",
    "자동차": "car", "차": "car", "택시": "taxi", "버스": "bus", "전철": "tram", "페리": "ferry",
    "약": "about", "분": "min", "시간": "h", "즉시": "at the gate", "바로": "right there",
    "내비게이션": "navigation", "주차장": "car park", "정류장": "bus stop",
    "입구": "entrance", "출구": "exit", "동출구": "east exit", "서출구": "west exit",
    "터미널": "terminal", "층": "floor", "앞": "in front of", "옆": "next to", "안": "inside",
    "시내": "downtown", "시가지": "downtown", "공항": "airport", "역": "Station", "항": "Port",
    "국도": "Route", "현도": "prefectural road", "자동차도": "Expressway", "호선": "line",
    "변": "side", "경유": "via", "부근": "near", "일대": "area", "방향": "toward",
    "무료": "free", "셔틀": "shuttle", "로프웨이": "ropeway", "케이블": "cable car",
    # hours and closing days
    "상시": "always open", "참배": "worship", "자유": "free", "야외": "outdoor", "공원": "park",
    "개방": "open", "전망대": "observation deck", "스카이라인": "Skyline", "유료구간": "paid section",
    "유료": "paid", "징수": "charged", "체크인": "check-in", "체크아웃": "check-out",
    "예약제": "by reservation", "예약": "reservation", "전시": "exhibition",
    "따름": "per schedule", "날씨": "weather", "시기": "season", "시즌": "season",
    "기간": "period", "개화": "bloom", "벚꽃": "cherry blossom", "낮": "daytime",
    "밤": "night", "마감": "last entry", "입장": "entry", "입관": "entry", "관람": "visit",
    "견학": "tour", "영업": "open", "영업시간": "opening hours", "휴무": "closed",
    "무휴": "no closing days", "평일": "weekdays", "주말": "weekends", "공휴일": "public holidays",
    "매일": "daily", "매주": "every week", "매월": "every month", "하순": "late in the month",
    "중순": "mid-month", "상순": "early in the month", "무렵": "around", "제외": "excepted",
    "있음": "present", "필요": "required", "권장": "recommended", "확인": "check",
    "시설별": "per facility", "상이": "varies", "동계": "winter", "하계": "summer",
    "성수기": "peak season", "비수기": "off season", "휴관": "closed", "휴원": "closed",
    "휴업": "closure", "임시휴업": "temporary closure", "임시휴무": "temporary closure",
    "연중무휴": "open daily", "부정휴": "irregular closing days",
    "연말연시": "the New Year holidays", "월요일": "Mondays", "화요일": "Tuesdays",
    "수요일": "Wednesdays", "목요일": "Thursdays", "금요일": "Fridays", "토요일": "Saturdays",
    "일요일": "Sundays", "월": "Mon", "화": "Tue", "수": "Wed", "목": "Thu", "금": "Fri",
    "토": "Sat", "일": "Sun", "없음": "None", "24시간": "24 hours", "식당": "restaurant",
    "상점": "shops", "노점": "stalls", "조명": "lights", "수영": "swimming",
    "야시장": "night market", "마을": "village", "거리": "street", "차밭": "tea fields",
    "회란각": "Huilan Pavilion", "행사": "events", "공연": "show", "제": "No.", "중": "of",
    "날": "days", "외": "plus", "가능": "available", "불가": "not possible", "만": "only",
    "그리고": "and", "또는": "or", "매": "every", "각": "each", "전": "before", "후": "after",
    "당일": "same day", "현장": "on site", "온라인": "online", "전화": "phone",
    "문의": "enquiries", "접수": "reception", "완전": "fully", "통제": "restricted",
    "익일": "the next day", "산책": "stroll", "지하호": "underground hall",
    "관리동": "admin building", "매점": "shop", "물산관": "museum shop",
    "레스토랑": "restaurant", "해변": "beach", "캠프장": "campsite", "운영": "open",
    "인스타그램": "Instagram", "정원": "garden", "족욕": "foot bath",
    "특산품": "local products", "숙소": "stay", "주문": "order", "소진": "sold out",
    "조개": "shellfish", "딸기": "strawberry", "투어": "tour", "백화점": "department store",
    "라스트 오더": "last order", "수확": "harvest", "계절": "season", "바닷가": "seaside",
    "과일": "fruit", "카페": "cafe", "눈": "snow", "비": "rain", "강풍": "strong wind",
    "결항": "cancelled", "통행금지": "road closed", "점검일": "maintenance day",
    "런치": "lunch", "디너": "dinner", "대체로": "generally", "여름": "summer",
    "겨울": "winter", "봄": "spring", "가을": "autumn", "이전": "before", "이후": "after",
    "종료": "end", "마지막": "last", "연휴": "holidays", "오봉": "Obon", "정비": "maintenance",
    "작황": "harvest", "공장": "factory", "공장별": "per factory", "제조": "production",
    "수영장": "pool", "셋째": "third", "둘째": "second", "첫째": "first", "첫": "first",
    "넷째": "fourth", "여름방학": "summer holidays", "악천후": "bad weather",
    "시설": "facility", "관찰": "observation", "한정": "only", "개관": "open",
    "임시": "temporary", "일부": "some", "전체": "whole", "입장료": "admission",
    "주차": "parking", "매표": "tickets", "종일": "all day", "오전": "morning",
    "오후": "afternoon", "저녁": "evening", "새벽": "dawn", "밤낮": "day and night",
    "당분간": "for now", "휴식": "rest", "점심": "lunch", "저녁식사": "dinner",
    "예약자": "booked guests", "단체": "groups", "개인": "individuals",
    "통년": "year-round", "섬": "island", "시간표": "timetable", "코스 요리": "set course",
    "공통": "common", "직결": "directly connected", "지하": "basement",
    "국내선": "domestic terminal", "출입구": "entrance", "번": "No.", "시청": "city hall",
    "근처": "near", "민속자료관": "folk museum", "중심": "centre", "개원": "open",
    "매년": "every year", "뺀": "except", "외": "except", "아뮤플라자": "Amu Plaza",
    "역사": "history museum", "주변": "around", "정도": "about", "소요": "takes",
    "전날": "the day before", "행": "bound for", "중": "during",
}
# the same words where 시간 means opening hours, not a length of time
WORDS_H = dict(WORDS, **{"시간": "hours", "분": "min", "시": "", "개시": "from"})

MODE_EN = [("차로", "by car"), ("자동차", "by car"), ("택시", "by taxi"), ("버스터미널", None),
           ("버스정류장", None), ("버스", "by bus"), ("도보", "on foot"), ("전철", "by tram"),
           ("시덴", "by tram"), ("페리", "by ferry"), ("로프웨이", "by ropeway"),
           ("케이블", "by cable car")]

MONTH = {1: "Jan", 2: "Feb", 3: "Mar", 4: "Apr", 5: "May", 6: "Jun", 7: "Jul", 8: "Aug",
         9: "Sep", 10: "Oct", 11: "Nov", 12: "Dec"}
GLUE = {"시내": " downtown", "시가지": " downtown", "중심": "", "앞": "", "옆": "",
        "부근": "", "일대": "", "방면": "", "주변": "", "근처": ""}

DAY = {"월": "Monday", "화": "Tuesday", "수": "Wednesday", "목": "Thursday",
       "금": "Friday", "토": "Saturday", "일": "Sunday"}
ORD = {"첫": "first", "첫째": "first", "둘째": "second", "셋째": "third", "넷째": "fourth",
       "다섯째": "fifth", "마지막": "last"}


def _rules(s, table):
    for pat, rep in table:
        s = re.sub(pat, rep, s)
    return s

def _tr(s, words=None):
    """Replace the Korean words we know, longest phrase first."""
    words = words or WORDS
    keys = sorted(words, key=len, reverse=True)
    pat = re.compile("|".join(re.escape(k) for k in keys))
    return pat.sub(lambda m: words[m.group(0)], s)


def _tidy(s):
    s = s.replace("~", "–")
    s = re.sub(r"\(\s*", "(", s)
    s = re.sub(r"\s+\)", ")", s)
    s = re.sub(r"\(\(", " (", s)
    s = re.sub(r"\)\)", ")", s)
    s = re.sub(r"(?<=[A-Za-z0-9])\(", " (", s)
    s = re.sub(r"\)(?=[A-Za-z0-9])", ") ", s)
    s = re.sub(r"\s*·\s*", " · ", s)
    s = re.sub(r"\s{2,}", " ", s)
    s = re.sub(r"\(\s*\)", "", s)
    s = re.sub(r"\s+([,.;:])", r"\1", s)
    s = re.sub(r"([,;])\s*([·,;])", r"\1", s)
    s = s.strip(" ·,;-")
    # a piece of a phrase we could not translate leaves a paren unbalanced
    while s.count("(") > s.count(")"):
        i = s.rfind("(")
        if i < 0:
            break
        s = (s[:i] + s[i + 1:]).strip(" ·,;-")
    while s.count(")") > s.count("("):
        i = s.rfind(")")
        if i < 0:
            break
        s = (s[:i] + s[i + 1:]).strip(" ·,;-")
    s = re.sub(r"^([a-z])", lambda m: m.group(1).upper(), s)
    return s


def _drop_korean(s):
    """Last resort: take out what is still Korean, keep the numbers and English."""
    s = re.sub(r"\s*\(\s*[^()]*[가-힣][^()]*\)", "", s)
    s = re.sub(r"[가-힣]+", "", s)
    return _tidy(s)


def _dur(txt):
    """'1시간 30분' -> '1 h 30 min', '20분' -> '20 min'."""
    h = re.search(r"(\d+)\s*시간", txt)
    mi = re.search(r"(\d+)\s*분", txt)
    out = []
    if h:
        out.append(f"{h.group(1)} h")
    if mi:
        out.append(f"{mi.group(1)} min")
    return " ".join(out)


def _mode(txt):
    for ko, en in MODE_EN:
        if ko in txt:
            return en or ""
    return ""


def _dates(s):
    """4~9월 -> Apr–Sep, 7월 1일 -> 1 Jul, 12/29 -> 12/29 (kept)."""
    def ym(m):
        mo = int(m.group(1))
        return MONTH.get(mo, m.group(1))

    def md(m):
        mo = int(m.group(1))
        return f"{m.group(2)} {MONTH.get(mo, m.group(1))}"

    s = re.sub(r"(\d{1,2})\s*월\s*(\d{1,2})\s*일", md, s)
    s = re.sub(r"(\d{1,2})\s*월", ym, s)
    s = re.sub(r"(\d{1,2})\s*일\b", r"\1", s)
    s = re.sub(r"(\d{1,2})\s*년", r"\1", s)
    return s


def _name(txt):
    """An origin name in English when we know it, otherwise ''."""
    t = re.sub(r"^(JR|jr)\s*", "", txt.strip())
    t = t.strip(" '‘’\"「」·()")
    if not t:
        return ""
    for cand in (t, t.replace(" ", "")):
        if cand in NAMES:
            return NAMES[cand]
    q = re.search(r"['‘’\"「](.+?)['‘’\"」]", t)
    if q:
        inner = q.group(1).replace(" ", "")
        for suf in ("", "앞", "옆", "부근", "근처"):
            cand = inner[:-len(suf)] if suf and inner.endswith(suf) else inner
            if cand in NAMES:
                head = t[: q.start()].strip(" '‘’\"「」").replace(" ", "")
                head_en = NAMES.get(head, "")
                return (head_en + " " if head_en else "") + NAMES[cand]
    flat = t.replace(" ", "")
    for k in sorted(NAMES, key=len, reverse=True):
        if flat.startswith(k):
            rest = flat[len(k):]
            if not rest:
                return NAMES[k]
            if rest in GLUE:
                return NAMES[k] + GLUE[rest]
    # a station or port name sitting inside a longer line ('국도 3호 구시키노역 앞 교차로')
    for tok in sorted(re.findall(r"[가-힣]{2,}?(?:역|항|IC|터미널|공항)", flat), key=len, reverse=True):
        for suf in ("", "앞", "옆", "부근", "근처"):
            cand = tok[:-len(suf)] if suf and tok.endswith(suf) else tok
            if cand in NAMES:
                return NAMES[cand]
        base = re.sub(r"(?:역|항|IC|터미널|공항)$", "", tok)
        if base in NAMES:
            return NAMES[base]
    return ""


def access(s):
    """A Korean 'how to get there' line in English.

    The line is a chain of segments (· and , separate them): an origin, a mode, a
    duration, an address. Each segment we can read comes out in English; an address
    tail or a name we do not know is dropped rather than printed in Korean — the place
    already carries its exact pin on the map.
    """
    if not s or not HAN.search(s):
        return s
    s = re.sub(r"(?<=[분시간])\s*,\s*", " · ", s)
    parts = [p.strip() for p in re.split(r"\s*·\s*", s) if p.strip()]
    out = []
    for seg in parts:
        txt = seg
        if "즉시" in txt and not re.search(r"\d+\s*(?:시간|분)", txt):
            line = ""
            for ko, en in (("시티뷰", "City View bus"), ("아일랜드뷰", "Island View bus"),
                           ("마치버스", "Machi bus")):
                if ko in txt:
                    line = en
            out.append(line + " stop, at the gate" if line else "at the gate")
            continue
        dur = _dur(txt) if re.search(r"\d+\s*(?:시간|분)", txt) else ""
        mode = _mode(txt)
        origin = ""
        m = re.match(r"(.+?)(?:에서|부터)", txt)
        if m:
            origin = _name(m.group(1))
        if not origin:
            m = re.match(r"(.+?)\s*하차", txt)
            if m:
                origin = _name(m.group(1))
        if not origin and (dur or mode):
            m = re.match(r"((?:JR\s*)?[가-힣A-Za-z]*?(?:역|항|IC|터미널|공항))", txt)
            if m:
                origin = _name(m.group(1))
        if not origin and not dur and not mode:
            m = re.match(r"((?:JR\s*)?[가-힣A-Za-z]*?(?:역|항|IC|터미널|공항))", txt)
            if m:
                origin = _name(m.group(1))
                if origin:
                    out.append(f"right in front of {origin}" if "앞" in txt else f"from {origin}")
                    continue
        if dur and mode:
            piece = f"about {dur} {mode}"
            if origin:
                piece += f" from {origin}"
            out.append(piece)
            continue
        if dur:
            out.append(f"about {dur} from {origin}" if origin else f"about {dur}")
            continue
        if mode and origin:
            out.append(f"from {origin} {mode}")
            continue
        if mode:
            continue          # 'by bus' on its own says nothing; leave it out
        if origin:
            out.append(origin)
            continue
        if not HAN.search(txt):
            out.append(_tidy(txt))
    seen, keep = set(), []
    for o in out:
        if o and o not in seen:
            seen.add(o)
            keep.append(o)
    res = _tidy(" · ".join(keep))
    if not res or HAN.search(res):
        return "See the map for the exact address"
    return res


CLOSED_RULES = [
    (r"공휴일이면\s*영업", "(open on public holidays)"),
    (r"확인\s*필요", "check before going"),
    (r"제\s*(\d)\s*(월|화|수|목|금|토|일)요일",
     lambda m: {"1": "first", "2": "second", "3": "third", "4": "fourth", "5": "fifth"}
     .get(m.group(1), m.group(1)) + " " + DAY[m.group(2)]),
    (r"(첫|첫째|둘째|셋째|넷째|마지막)\s*(월|화|수|목|금|토|일)요일",
     lambda m: ORD[m.group(1)] + " " + DAY[m.group(2)]),
    (r"\(?\s*공휴일이면\s*(?:다음\s*(?:날|평일))?\s*\)?",
     "(or the next weekday if it is a public holiday)"),
    (r"공휴일이면\s*", "if a public holiday "),
    (r"연말연시", "the New Year holidays"),
    (r"연중무휴", "open daily"),
    (r"부정휴", "irregular closing days"),
    (r"무휴", "no closing days"),
    (r"매주\s*", "every "),
    (r"매월\s*", "every month, "),
    (r"그\s*외", "otherwise"),
    (r"그\s*밖", "otherwise"),
    (r"개화기\s*외", "outside the bloom season"),
]


def _days(s):
    """'every Mondays' -> 'every Monday'."""
    return re.sub(r"\b([Ee]very) (Mondays|Tuesdays|Wednesdays|Thursdays|Fridays|Saturdays|Sundays)\b",
                  lambda m: m.group(1) + " " + m.group(2)[:-1], s)


def hours(s):
    if not s or not HAN.search(s):
        return _tidy(s)
    t = re.sub(r"(\d+)\s*시간", r"\1 h", s)
    t = re.sub(r"(\d+)\s*전까지", r"\1 days before", t)
    t = _dates(t)
    t = re.sub(r"확인\s*필요", "check before going", t)
    t = re.sub(r"예약만", "by reservation only", t)
    t = re.sub(r"(?<=[0-9가-힣)])\s*까지", "", t)
    t = _tr(t, WORDS_H)
    t = _tidy(t)
    if HAN.search(t):
        t = _drop_korean(t)
    t = _days(t)
    return t or "Hours vary — check the official site"


def closed(s):
    if not s or not HAN.search(s):
        return _tidy(s)
    t = _rules(s, CLOSED_RULES)
    t = _dates(t)
    t = _tr(t)
    t = _tidy(t)
    if HAN.search(t):
        t = _drop_korean(t)
    t = _days(t)
    if not t:
        return "Check before visiting"
    return t


def cn_hours(s):
    if not s or not HAN.search(s):
        return _tidy(s)
    hit = CN_HOURS.get(s.strip())
    if hit:
        return hit
    t = _tidy(_tr(s))
    if HAN.search(t):
        t = _drop_korean(t)
    return t or "Hours vary — check the official site"


def cn_closed(s):
    if not s or not HAN.search(s):
        return _tidy(s)
    hit = CN_CLOSED.get(s.strip())
    if hit:
        return hit
    t = _tidy(_tr(s))
    if HAN.search(t):
        t = _drop_korean(t)
    return t or "Check before visiting"


def cn_access(s):
    if not s or not HAN.search(s):
        return _tidy(s)
    return CN_ACCESS.get(s.strip()) or access(s)


# ---------------------------------------------------------------- option labels
# The meal, bath and ticket option under a place. These cover every Korean option label
# the Japanese hub carries; the China hub only ever says 무료 on an option.
OPTION = {
    "무료": "Free", "유료": "Paid", "입장료": "Admission", "성인": "adult", "학생": "student",
    "1인 예상 식사비": "Estimated meal, per person",
    "1인 예상 음료·디저트": "Estimated drink & dessert, per person",
    "1인 예상 음료·식사": "Estimated drink & meal, per person",
    "1인 예상 음료": "Estimated drink, per person",
    "1인 예상 구매": "Estimated purchase, per person",
    "1인 예상 구입": "Estimated purchase, per person",
    "1인 예상 구매·식사": "Estimated purchase & meal, per person",
    "1인 예상 구매(100g 216엔~)": "Estimated purchase, per person (from ¥216 / 100 g)",
    "1인 예상 구매(딸기 100g 250엔~)": "Estimated purchase, per person (strawberries from ¥250 / 100 g)",
    "1인 예상 도시락(예약제)": "Estimated bento, per person (by reservation)",
    "입욕료(성인)": "Bath fee (adult)",
    "입욕료(여관별 상이·성인 기준)": "Bath fee (varies by inn, adult)",
    "입욕료(평일 성인 700엔)": "Bath fee (adult ¥700 on weekdays)",
    "입원료(성인)": "Bath fee (adult)",
    "입장료(성인)": "Admission (adult)",
    "관람·체험(성인)": "Visit or workshop (adult)",
    "관람료(성인)": "Admission (adult)",
    "1인 입장(성인 500엔)": "Admission, per person (adult ¥500)",
    "성인 편도 운임": "Adult one-way fare",
    "기본 이용": "Standard use",
    "1인 이용(요금표 확인)": "Use, per person (see the rate table)",
    "1인 1박 2식(2인 1실 최저가)": "Per person, 1 night 2 meals (lowest rate, 2 sharing)",
    "1인 1박 2식(교실 글램핑·2인 기준)": "Per person, 1 night 2 meals (classroom glamping, 2 sharing)",
    "1인 1박(공중 텐트·성인 4,000엔)": "Per person, 1 night (suspended tent, adult ¥4,000)",
    "1인 1박(객실 온천 포함·2인 1실 최저가)": "Per person, 1 night (private onsen included, lowest rate 2 sharing)",
    "1인 캠프 이용(시설별 상이·추정)": "Camping, per person (per facility, estimate)",
    "1인 캠프 이용(텐트 1장 1,610엔 기준)": "Camping, per person (one tent, ¥1,610 basis)",
    "1인 포도 구입(품종별 상이)": "Grapes, per person (varies by variety)",
    "1인 전동 고카트 1회(2,000엔~)": "One electric go-kart run, per person (from ¥2,000)",
    "1인 고카트 1회(1인승 300엔)": "One go-kart run, per person (single seater ¥300)",
    "1인 딸기 따기(성인 2,000엔)": "Strawberry picking, per person (adult ¥2,000)",
    "1인 코스(3,000엔)": "Set course, per person (¥3,000)",
    "1인 체험(시기별 상이·추정)": "Workshop, per person (varies by season, estimate)",
    "1인 체험(카누·SUP·시기별 상이)": "Workshop, per person (canoe, SUP — varies by season)",
    "1인 승선(코스별 상이·추정)": "Boat ride, per person (varies by course, estimate)",
    "1인 낚시 체험(시기별 상이·추정)": "Fishing trip, per person (varies by season, estimate)",
    "1인 승마 체험(코스별 상이)": "Horse riding, per person (varies by course)",
    "1인 식사(체험은 별도·추정)": "Meal, per person (workshop separate, estimate)",
    "가족탕 1실 1시간(2,200엔~)": "Private family bath, 1 hour (from ¥2,200)",
    "가족탕 1실 1시간(2,700엔)": "Private family bath, 1 hour (¥2,700)",
    "대관탕 1실 1시간(평일 2,000엔)": "Reserved bath, 1 hour (¥2,000 on weekdays)",
    "방갈로 1동 1박(4인 4,400엔)": "Bungalow, 1 night (4 people, ¥4,400)",
    "방갈로 1동 1박(5인까지)": "Bungalow, 1 night (up to 5 people)",
    "1인 방갈로 1박(4인 1동 4,400엔 기준)": "Bungalow, 1 night per person (4 sharing, ¥4,400 basis)",
    "통나무집 8인 1박(10,490엔)": "Log cabin, 1 night for 8 (¥10,490)",
    "코티지 10평형 1박(4인 8,800엔)": "Cottage, 10 pyeong, 1 night (4 people, ¥8,800)",
    "오토캠프 1구획 1박(2,090엔)": "Car camping pitch, 1 night (¥2,090)",
    "프리 텐트 사이트 1구획 1박(1,050엔)": "Free tent pitch, 1 night (¥1,050)",
    "프리 사이트 1구획 1박(1,500엔)": "Free pitch, 1 night (¥1,500)",
    "지참 텐트 1장 1박(1,610엔)": "Own tent, 1 night (¥1,610)",
    "삼림환경정비협력금(성인)": "Forest maintenance fee (adult)",
}


def plain(s):
    """A paragraph that still holds a Korean sentence: keep the English, drop the rest.

    Only a handful of descriptions mix the two; rewriting them one by one is in
    PLACE_DESC, and this is the safety net for anything else that slips through.
    """
    if not s or not HAN.search(s):
        return s
    kept = [seg for seg in re.split(r"(?<=[.!?。])\s+", s) if seg and not HAN.search(seg)]
    return " ".join(kept).strip() or s


def option(s):
    """One option label in English."""
    if not s:
        return ""
    t = s.strip()
    hit = OPTION.get(t)
    if hit:
        return hit
    if not HAN.search(t):
        return t
    out = _tidy(_tr(t))
    if HAN.search(out):
        out = _drop_korean(out)
    return out or "Price option"


# ---------------------------------------------------------------- descriptions
# Seven Kagoshima bathhouses were written up in Korean only, with an English note pasted
# after it. Rewritten whole rather than patched, so the sentence reads as one.
PLACE_DESC = {
    "kg500-kiri-onsen": "A natural hot-spring bathhouse within walking distance of Tenmonkan, with a sauna, "
                        "cold bath and jet bath; open until 22:30. Most baths in central Kagoshima use "
                        "natural hot-spring water (chloride springs), and the adult rate is ¥500 since "
                        "November 2026.",
    "kg500-nishida-onsen": "A neighbourhood bath in the residential streets west of Tenmonkan. It opens in the "
                           "daytime, so it fits between afternoon plans. Most baths in central Kagoshima use "
                           "natural hot-spring water (chloride springs), and the adult rate is ¥500 since "
                           "November 2026.",
    "kg500-miyako-onsen": "A neighbourhood bath on the west side by Nanshu Park. It opens at 6:00, which makes "
                          "it good for a morning soak. Most baths in central Kagoshima use natural hot-spring "
                          "water (sodium bicarbonate springs), and the adult rate is ¥500 since November 2026.",
    "kg500-masago-onsen": "A hot-spring bathhouse within walking distance of the Sun Royal hotel. It opens at "
                          "5:30, so it works even on the first night of a trip. Most baths in central "
                          "Kagoshima use natural hot-spring water (chloride springs), and the adult rate is "
                          "¥500 since November 2026.",
    "kg500-kasuga-onsen": "The neighbourhood bath used by people in Arata and Shimoarata. It stays open until "
                          "23:00, so it is a good stop after dinner. Most baths in central Kagoshima use "
                          "natural hot-spring water (chloride springs), and the adult rate is ¥500 since "
                          "November 2026.",
    "kg500-takesako-onsen": "A local bath with plenty of regulars, with a sauna and a jet bath. Most baths in "
                            "central Kagoshima use natural hot-spring water (chloride springs), and the adult "
                            "rate is ¥500 since November 2026.",
    "kg500-koorimoto-onsen": "A large bathhouse near Kagoshima University with parking for 32 cars, a sauna, a "
                             "cold bath and a seated bath. Most baths in central Kagoshima use natural "
                             "hot-spring water (chloride springs), and the adult rate is ¥500 since "
                             "November 2026.",
}
