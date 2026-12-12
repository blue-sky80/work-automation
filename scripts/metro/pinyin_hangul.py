"""pinyin → Hangul transcription (Korean 외래어 표기법, Chinese) for station names.

Enough to read a Chinese station name the way it is announced; tone is ignored.
"""
from pypinyin import lazy_pinyin

CHO = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
JUNG = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"
JONG = ["", "ㄱ", "ㄲ", "ㄳ", "ㄴ", "ㄵ", "ㄶ", "ㄷ", "ㄹ", "ㄺ", "ㄻ", "ㄼ", "ㄽ", "ㄾ",
        "ㄿ", "ㅀ", "ㅁ", "ㅂ", "ㅄ", "ㅅ", "ㅆ", "ㅇ", "ㅈ", "ㅊ", "ㅋ", "ㅌ", "ㅍ", "ㅎ"]

INIT = {"b": "ㅂ", "p": "ㅍ", "m": "ㅁ", "f": "ㅍ", "d": "ㄷ", "t": "ㅌ", "n": "ㄴ", "l": "ㄹ",
        "g": "ㄱ", "k": "ㅋ", "h": "ㅎ", "j": "ㅈ", "q": "ㅊ", "x": "ㅅ", "zh": "ㅈ",
        "ch": "ㅊ", "sh": "ㅅ", "r": "ㄹ", "z": "ㅈ", "c": "ㅊ", "s": "ㅅ"}

# final → list of (jung, jong); a two-syllable final gives two entries
FIN = {
    "a": [("ㅏ", "")], "o": [("ㅗ", "")], "e": [("ㅓ", "")], "ê": [("ㅔ", "")],
    "ai": [("ㅏ", ""), ("ㅣ", "")], "ei": [("ㅔ", ""), ("ㅣ", "")],
    "ao": [("ㅏ", ""), ("ㅗ", "")], "ou": [("ㅗ", ""), ("ㅜ", "")],
    "an": [("ㅏ", "ㄴ")], "en": [("ㅓ", "ㄴ")], "ang": [("ㅏ", "ㅇ")],
    "eng": [("ㅓ", "ㅇ")], "ong": [("ㅗ", "ㅇ")], "er": [("ㅓ", "ㄹ")],
    "i": [("ㅣ", "")], "ia": [("ㅑ", "")], "ie": [("ㅣ", ""), ("ㅔ", "")],
    "iao": [("ㅑ", ""), ("ㅗ", "")], "iu": [("ㅠ", "")], "ian": [("ㅕ", "ㄴ")],
    "in": [("ㅣ", "ㄴ")], "iang": [("ㅑ", "ㅇ")], "ing": [("ㅣ", "ㅇ")],
    "iong": [("ㅠ", "ㅇ")],
    "u": [("ㅜ", "")], "ua": [("ㅘ", "")], "uo": [("ㅝ", "")],
    "uai": [("ㅙ", ""), ("ㅣ", "")], "ui": [("ㅜ", ""), ("ㅣ", "")],
    "uan": [("ㅜ", ""), ("ㅏ", "ㄴ")], "un": [("ㅜ", "ㄴ")],
    "uang": [("ㅘ", "ㅇ")], "ueng": [("ㅜ", ""), ("ㅓ", "ㅇ")],
    "ü": [("ㅟ", "")], "üe": [("ㅟ", ""), ("ㅔ", "")],
    "üan": [("ㅟ", ""), ("ㅏ", "ㄴ")], "ün": [("ㅟ", "ㄴ")],
}
# zhi chi shi ri zi ci si
APICAL = {"zhi": "즈", "chi": "츠", "shi": "스", "ri": "르", "zi": "즈", "ci": "츠", "si": "스"}
# zero-initial syllables pypinyin spells with y / w
ZERO = {"yi": "이", "ya": "야", "ye": "예", "yao": "야오", "you": "유", "yan": "옌",
        "yin": "인", "yang": "양", "ying": "잉", "yong": "융", "yu": "위", "yue": "웨",
        "yuan": "위안", "yun": "윈", "wu": "우", "wa": "와", "wo": "워", "wai": "와이",
        "wei": "웨이", "wan": "완", "wen": "원", "wang": "왕", "weng": "웡",
        "a": "아", "o": "오", "e": "어", "ai": "아이", "ei": "에이", "ao": "아오",
        "ou": "오우", "an": "안", "en": "언", "ang": "앙", "eng": "엥", "er": "얼"}


def _h(cho, jung, jong=""):
    return chr(0xAC00 + (CHO.index(cho) * 21 + JUNG.index(jung)) * 28 + JONG.index(jong))


def syl_to_hangul(s):
    s = s.strip().lower().replace("v", "ü").replace("u:", "ü")
    if s in ZERO:
        return ZERO[s]
    if s in APICAL:
        return APICAL[s]
    ini = ""
    for n in (2, 1):
        if s[:n] in INIT:
            ini, rest = INIT[s[:n]], s[n:]
            break
    else:
        rest = s
    if not ini:
        ini = "ㅇ"
    # j/q/x + u is ü
    if ini in ("ㅈ", "ㅊ", "ㅅ") and rest in ("u", "ue", "uan", "un"):
        rest = "ü" + rest[1:]
    if rest not in FIN:
        rest2 = rest
        if rest2.startswith("i") and rest2[1:] in ("ou",):
            rest2 = "iu"
        rest = rest2 if rest2 in FIN else rest
    if rest not in FIN:
        return ""
    out = []
    for i, (jung, jong) in enumerate(FIN[rest]):
        out.append(_h(ini if i == 0 else "ㅇ", jung, jong))
    return "".join(out)


def name_to_hangul(text):
    """汉字 station name → Hangul (spaces dropped, each character read on its own)."""
    if "西安" in text:                       # 西安 is 시안, not 션 (the tone is not written)
        text = text.replace("西安", "\x00")
    parts = []
    for ch in text:
        if ch == "\x00":
            parts.append("시안")
    text = text.replace("\x00", "")
    for s in lazy_pinyin(text, errors=lambda x: list(x)):
        if not s.isascii():
            continue
        h = syl_to_hangul(s)
        if h:
            parts.append(h)
    return "".join(parts)
