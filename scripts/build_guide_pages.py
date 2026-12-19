#!/usr/bin/env python3
"""필드노트 — 허브의 가이드를 개별 정적 페이지로 만들고 사이트맵을 다시 쓴다.

쓰는 법 (저장소 루트에서):
    python3 scripts/build_guide_pages.py
    python3 scripts/build_guide_pages.py --site-root . --date 2026-12-09

하는 일
  1. (허브 데이터) → apps/china/xian-shanghai/guides/{id}/index.html (중국 77편)
     가이드 주소는 2026-12-17 허브 통합 뒤에도 그대로 둔다(색인된 URL 보호).
  2. (허브 데이터) → apps/japan/kagoshima/guides/{id}/index.html (가고시마 14편)
  3. 각 지역 guides/index.html 목록 페이지
  4. about/index.html · privacy/index.html · terms/index.html
  5. sitemap.xml (대문·앱 목록·두 허브·두 가이드 목록·전체 가이드·소개·개인정보)

가이드 본문은 허브 파일에서 그대로 읽어 옮기므로, 허브에 가이드를 한 편 추가하고 이 스크립트만
실행하면 새 가이드 페이지와 사이트맵이 함께 갱신된다. 허브 파일 자체는 건드리지 않는다.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import html as _html
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from esim_aff import CSS as ESIM_CSS, card as esim_card  # noqa: E402

SITE = "https://opennoteworks.com"
ADS_CLIENT = "ca-pub-6474545957773014"
# 방문 기록·상단 접속자 배지 — 허브와 같은 웹 앱(공개 집계 숫자만 돌려준다)
VISITS_ENDPOINT = ("https://script.google.com/macros/s/"
                   "AKfycbzy6eb42LvUh2YarVsm6QoyMSWhsAqdO-P7jXxKmnFD6aci2KCC1sX_eEVniyARH-BZ/exec")
ADS_SNIPPET = (
    '<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js'
    f'?client={ADS_CLIENT}" crossorigin="anonymous"></script>'
)

REGIONS = [
    {
        "key": "china",
        "dir": "apps/china/xian-shanghai",
        "name": "중국",
        "short": "중국",
        "han": "西安 上海 青岛 烟台",
        "hub_title": "중국·일본 여행·출장 허브",
        # 2026-12-17 통합: 허브 본체는 /apps/global/ 하나이고, 일본은 그 안의 ?c=jp 화면이다.
        # 가이드 페이지 자체의 주소(dir)는 그대로 두어 이미 색인된 186개 URL이 흔들리지 않게 한다.
        "hub": "apps/global",
        "hub_country": "cn",
        "seal": "西安<br>手帖",
        "seal_text": "西安手帖",
        "source": "static",
    },
    {
        "key": "japan",
        "dir": "apps/japan/kagoshima",
        "name": "가고시마",
        "short": "일본",
        "han": "鹿児島",
        "hub_title": "중국·일본 여행·출장 허브",
        "hub": "apps/global",
        "hub_country": "jp",
        "seal": "鹿児島<br>旅帖",
        "seal_text": "鹿児島旅帖",
        "source": "static",
    },
]

CAT_ORDER = {
    "china": ["transit", "entry", "sight", "stay", "work", "cafe"],
    "japan": ["transit", "food", "onsen", "prep", "money", "shop"],
}

# 제휴(eSIM) 데이터는 국가 키 cn/jp 로 적혀 있다
REGION_COUNTRY = {"china": "cn", "japan": "jp"}

# ---------------------------------------------------------------------------
# 문자열 도구
# ---------------------------------------------------------------------------

TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")


def text_of(fragment: str) -> str:
    """태그를 걷어낸 평문."""
    txt = TAG_RE.sub(" ", fragment)
    txt = _html.unescape(txt)
    return WS_RE.sub(" ", txt).strip()


def esc(value: str) -> str:
    return _html.escape(value, quote=True)


def clip(value: str, limit: int = 155) -> str:
    value = WS_RE.sub(" ", value).strip()
    if len(value) <= limit:
        return value
    cut = value[:limit]
    if " " in cut:
        cut = cut[: cut.rfind(" ")]
    return cut.rstrip(" ,·-—") + "…"


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug


# ---------------------------------------------------------------------------
# JS 문자열 리터럴 해석 (상하이 가이드는 JS로 만들어진다)
# ---------------------------------------------------------------------------

_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", "v": "\v", "0": "\0"}


def read_js_string(src: str, i: int) -> tuple[str, int]:
    quote = src[i]
    i += 1
    buf: list[str] = []
    while i < len(src):
        ch = src[i]
        if ch == "\\":
            nxt = src[i + 1]
            if nxt in _ESCAPES:
                buf.append(_ESCAPES[nxt])
                i += 2
            elif nxt == "x":
                buf.append(chr(int(src[i + 2 : i + 4], 16)))
                i += 4
            elif nxt == "u":
                buf.append(chr(int(src[i + 2 : i + 6], 16)))
                i += 6
            elif nxt == "\n":
                i += 2
            else:
                buf.append(nxt)
                i += 2
        elif ch == quote:
            return "".join(buf), i + 1
        else:
            buf.append(ch)
            i += 1
    raise ValueError("닫히지 않은 JS 문자열")


def _skip_ws(src: str, i: int) -> int:
    while i < len(src) and src[i] in " \t\r\n":
        i += 1
    return i


def split_js_args(src: str, start: int) -> tuple[list[str], int]:
    """`(` 다음부터 인자 문자열 목록과 닫는 `)` 위치를 돌려준다."""
    args: list[str] = []
    i = start
    depth = 0
    while i < len(src):
        ch = src[i]
        if ch in "'\"`":
            _, i = read_js_string(src, i)
            continue
        if ch in "([{":
            depth += 1
            i += 1
            continue
        if ch in ")]}":
            if depth == 0 and ch == ")":
                args.append(src[start:i])
                return args, i
            depth -= 1
            i += 1
            continue
        if ch == "," and depth == 0:
            args.append(src[start:i])
            start = i + 1
            i += 1
            continue
        i += 1
    raise ValueError("닫히지 않은 함수 호출")


def eval_js_arg(expr: str) -> str:
    """문자열 리터럴과 `+` 결합만 계산한다."""
    out: list[str] = []
    i = 0
    while i < len(expr):
        ch = expr[i]
        if ch in "'\"":
            piece, i = read_js_string(expr, i)
            out.append(piece)
        elif ch in "+ \t\r\n":
            i += 1
        else:
            # 문자열이 아닌 식은 이 사이트에서 쓰이지 않는다.
            raise ValueError(f"해석할 수 없는 JS 식: {expr[i:i+40]!r}")
    return "".join(out)


# ---------------------------------------------------------------------------
# 허브 파싱
# ---------------------------------------------------------------------------

DETAILS_RE = re.compile(
    r'<details class="guide[^"]*" id="([^"]+)" data-cat="([^"]*)">(.*?)</details>', re.S
)


def _first(pattern: str, src: str, default: str = "") -> str:
    m = re.search(pattern, src, re.S)
    return m.group(1) if m else default


def parse_static_guides(page_html: str) -> list[dict]:
    guides = []
    for m in DETAILS_RE.finditer(page_html):
        gid, cat, inner = m.group(1), m.group(2), m.group(3)
        # JS 템플릿 문자열('id="'+id+'"')은 건너뛴다
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", gid or ""):
            continue
        summary = inner.split("</summary>", 1)[0]
        body = _first(r'<div class="guide-body">(.*)</div>\s*$', inner) or _first(
            r'<div class="gbody">(.*)</div>\s*$', inner
        )
        if not body:
            continue
        title = text_of(
            _first(r"<h3>(.*?)</h3>", summary) or _first(r'<span class="gt">(.*?)</span>', summary)
        )
        cat_label = text_of(
            _first(r'<span class="g-cat">(.*?)</span>', summary)
            or _first(r'<span class="gc">(.*?)</span>', summary)
        )
        teaser = text_of(
            _first(r'<span class="g-teaser">(.*?)</span>', summary)
            or _first(r'<span class="gs">(.*?)</span>', summary)
        )
        meta = text_of(_first(r'<span class="gmeta">(.*?)</span>\s*(?:<span class="g-teaser">|$)', summary))
        mins = _first(r"읽는 시간\s*(\d+)\s*분", summary)
        date_label = _first(r'<span class="gmeta"><span>([^<]+)</span>', summary)
        guides.append(
            {
                "id": gid,
                "cat": cat,
                "cat_label": cat_label or cat,
                "title": title,
                "teaser": teaser,
                "read_min": int(mins) if mins else None,
                "date_label": date_label,
                "body": body.strip(),
                "meta_text": meta,
            }
        )
    return guides


SH_GUIDE_RE = re.compile(r"shGuide\(")


def parse_js_guides(page_html: str) -> list[dict]:
    """`var SH_GUIDES_HTML = (function(){...})();` 안의 shGuide(...) 호출을 읽는다."""
    start = page_html.find("var SH_GUIDES_HTML")
    if start < 0:
        return []
    end = page_html.find("var cats", start)
    if end < 0:
        end = page_html.find("})();", start)
    block = page_html[start:end]
    guides = []
    for call in SH_GUIDE_RE.finditer(block):
        open_paren = call.end()
        args, _ = split_js_args(block, open_paren)
        if len(args) < 7:
            continue
        gid = eval_js_arg(args[0]).strip()
        cat = eval_js_arg(args[1]).strip()
        cat_label = eval_js_arg(args[2]).strip()
        title = eval_js_arg(args[3]).strip()
        mins_raw = args[4].strip()
        teaser = eval_js_arg(args[5]).strip()
        body = eval_js_arg(args[6]).strip()
        guides.append(
            {
                "id": gid,
                "cat": cat,
                "cat_label": cat_label,
                "title": text_of(title),
                "teaser": text_of(teaser),
                "read_min": int(mins_raw) if mins_raw.isdigit() else None,
                "date_label": "",
                "body": body,
                "meta_text": "",
            }
        )
    return guides


def load_guides(root: Path, region: dict) -> list[dict]:
    src = root / region["dir"] / "index.html"
    page = src.read_text(encoding="utf-8")
    guides = parse_static_guides(page) + parse_js_guides(page)
    if not guides:
        # the hub page is now rendered by the shared engine and no longer carries the
        # guide markup; the guides it used to hold are kept as a source snapshot
        snap = root / "assets" / "hub" / "src" / f"guide_pages_ko-{region['key']}.json"
        if snap.exists():
            guides = json.loads(snap.read_text(encoding="utf-8"))
    extra = root / region["dir"] / "guides.json"
    if extra.exists():
        for g in json.loads(extra.read_text(encoding="utf-8")):
            guides.append(
                {
                    "id": g["id"],
                    "cat": g["cat"],
                    "cat_label": g.get("cat_label") or g["cat"],
                    "title": g["title"],
                    "teaser": g["teaser"],
                    "read_min": g.get("read_min"),
                    "date_label": g.get("date_label") or "2026.12 확인",
                    "body": g["body_html"],
                    "meta_text": "",
                    "date_published": g.get("date_published") or "2026-12-10",
                }
            )
    if not guides:
        raise SystemExit(f"가이드를 찾지 못했습니다: {src}")

    seen = set()
    for g in guides:
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", g["id"]):
            raise SystemExit(f"안전하지 않은 가이드 id: {g['id']!r}")
        if g["id"] in seen:
            raise SystemExit(f"가이드 id 중복: {g['id']}")
        seen.add(g["id"])
        if not g["date_label"]:
            g["date_label"] = "2026.12 확인"
        if g.get("date_published"):
            continue
        stamp = re.search(r"확인\s*(20\d\d)-(\d\d)-(\d\d)", g["body"])
        if stamp:
            g["date_published"] = f"{stamp.group(1)}-{stamp.group(2)}-{stamp.group(3)}"
        else:
            m = re.match(r"\s*(20\d\d)\.(\d\d)", g["date_label"])
            g["date_published"] = f"{m.group(1)}-{m.group(2)}-01" if m else "2026-12-08"
        if not g["teaser"]:
            g["teaser"] = clip(text_of(g["body"]), 120)
    return guides


# ---------------------------------------------------------------------------
# 본문 정리
# ---------------------------------------------------------------------------

SHOT_RE = re.compile(
    r'<button type="button" class="g-shot"([^>]*)>(.*?)</button>', re.S
)


def rewrite_body(body: str) -> str:
    """허브용 인터랙션을 정적 페이지에서도 쓸 수 있게 바꾼다."""

    def to_link(m: re.Match) -> str:
        attrs, inner = m.group(1), m.group(2)
        full = _first(r'data-full="([^"]*)"', attrs) or _first(r'src="([^"]*)"', inner)
        cap = _first(r'data-cap="([^"]*)"', attrs)
        href = full if full.startswith(("http://", "https://")) else "../../" + full.lstrip("./")
        label = cap or text_of(inner)
        title_attr = f' title="{esc(text_of(cap))}"' if cap else ""
        return f'<a class="g-shot" href="{esc(href)}"{title_attr} aria-label="{esc(text_of(label))} 크게 보기">{inner}</a>'

    body = SHOT_RE.sub(to_link, body)
    # 허브 폴더 기준 상대 경로 → guides/{id}/ 기준
    body = body.replace('src="img/', 'src="../../img/')
    body = body.replace('src="./img/', 'src="../../img/')
    body = body.replace('data-full="img/', 'data-full="../../img/')
    body = body.replace('srcset="img/', 'srcset="../../img/')
    # 사라진 허브 전용 요소(변경 이력 첨자 버튼)는 글자만 남긴다
    body = re.sub(
        r'<button type="button" class="upd"[^>]*>(.*?)</button>',
        r'<span class="upd">\1</span>',
        body,
        flags=re.S,
    )
    return body


# ---------------------------------------------------------------------------
# 공통 머리·스타일·바닥
# ---------------------------------------------------------------------------

CSS = """
*,*::before,*::after{box-sizing:border-box}
:root{
  --paper:#f1e8d8; --paper2:#e9dfcb; --card:#fbf6ec; --card2:#f5edde;
  --ink:#231b13; --ink2:#463a2c; --muted:#7c6b55;
  --line:#d7c6a7; --line2:#e8ddc9;
  --red:#ad3a2c; --red2:#8b2b20; --gold:#a3781f; --goldsoft:#f4e6c5; --jade:#2b6659;
  --display:"Do Hyeon","Black Han Sans",-apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo",sans-serif;
  --body:Pretendard,-apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Malgun Gothic",sans-serif;
  --mono:"JetBrains Mono",ui-monospace,SFMono-Regular,Menlo,monospace;
}
@media (prefers-color-scheme: dark){
  :root{--paper:#171310; --paper2:#1e1914; --card:#221c16; --card2:#2a231c;
        --ink:#f0e6d5; --ink2:#cfc3b0; --muted:#9b8a74; --line:#3b3127; --line2:#2c241c;
        --red:#e0705c; --red2:#f08a76; --gold:#d6a94c; --goldsoft:#3a2f18; --jade:#62c3a7}
}
html{-webkit-text-size-adjust:100%; scroll-behavior:smooth}
body{margin:0; color:var(--ink); font-family:var(--body); font-size:16px; line-height:1.7;
  word-break:keep-all; overflow-wrap:break-word;
  background-color:var(--paper);
  background-image:radial-gradient(900px 320px at 50% -180px, rgba(173,58,44,.10), transparent 70%),
    repeating-linear-gradient(0deg, rgba(35,27,19,.03) 0 1px, transparent 1px 30px);
  overflow-x:hidden}
a{color:var(--red2); text-decoration:none}
a:hover{text-decoration:underline}
.wrap{width:100%; max-width:780px; margin:0 auto; padding:0 18px}
.top{position:sticky; top:0; z-index:20; border-bottom:1px solid var(--line);
  background:color-mix(in srgb, var(--paper) 93%, transparent); backdrop-filter:blur(8px)}
.bar{display:flex; align-items:center; justify-content:space-between; gap:10px; padding:9px 0; flex-wrap:wrap}
.brand{display:inline-flex; align-items:center; gap:8px; font-family:var(--display); font-size:15px; color:var(--ink)}
.brand:hover{text-decoration:none}
.seal{display:inline-grid; place-items:center; width:31px; height:31px; border-radius:7px;
  background:var(--red); color:#fff6ea; font-size:10.5px; line-height:1.06; text-align:center;
  transform:rotate(-3deg); letter-spacing:0}
.nav{display:flex; flex-wrap:wrap; gap:2px; font-size:12.5px}
.nav a{padding:5px 8px; border-radius:999px; color:var(--ink2); font-weight:600}
.nav a:hover{background:var(--card2); text-decoration:none}
.nav a[aria-current]{background:var(--card2); color:var(--red2); border:1px solid var(--line)}
.crumb{display:flex; flex-wrap:wrap; gap:6px; margin:16px 0 0; font-family:var(--mono);
  font-size:10.5px; color:var(--muted); letter-spacing:.02em}
.crumb a{color:var(--muted)}
.crumb span.sep{opacity:.55}
.note{position:relative; margin:12px 0 0; padding:20px 17px 24px; border:1px solid var(--line);
  border-radius:18px; background:var(--card);
  box-shadow:0 1px 0 rgba(35,27,19,.05), 0 28px 52px -42px rgba(35,27,19,.75)}
@media (min-width:720px){ .note{padding:30px 36px 34px} }
.eyebrow{margin:0; font-family:var(--mono); font-size:10.5px; letter-spacing:.16em;
  text-transform:uppercase; color:var(--red2)}
h1{font-family:var(--display); font-size:clamp(23px,6.4vw,34px); line-height:1.28; letter-spacing:-.01em;
  margin:8px 0 10px; text-wrap:balance}
.meta{display:flex; flex-wrap:wrap; gap:6px 8px; margin:0 0 15px; font-family:var(--mono);
  font-size:10.5px; color:var(--muted); letter-spacing:.02em}
.meta .dot{opacity:.5}
.lede{margin:0 0 6px; padding:11px 13px; border-left:3px solid var(--gold); border-radius:0 10px 10px 0;
  background:var(--goldsoft); font-size:14px; line-height:1.68; color:var(--ink2)}
.note-body{margin-top:18px; font-size:15.5px; line-height:1.78; color:var(--ink2)}
.note-body p{margin:0 0 13px}
.note-body b{color:var(--ink)}
.note-body h4,.note-body h5{margin:24px 0 9px; padding-left:9px; border-left:3px solid var(--red);
  font-family:var(--body); font-size:14px; font-weight:800; line-height:1.45; color:var(--ink)}
.note-body ul,.note-body ol{margin:0 0 14px; padding-left:20px}
.note-body li{margin:0 0 7px}
.note-body i{font-style:italic}
.note-body .rows{margin:14px 0 16px; border-top:1px solid var(--line2)}
.note-body .row{display:flex; justify-content:space-between; gap:14px; padding:8px 0;
  border-bottom:1px dashed var(--line2); font-size:13.5px}
.note-body .row .k{color:var(--muted)}
.note-body .row .v{font-family:var(--mono); font-size:12.5px; text-align:right; color:var(--ink)}
.callout{margin:0 0 14px; padding:11px 13px; border-left:3px solid var(--gold); border-radius:0 10px 10px 0;
  background:var(--goldsoft); font-size:13.5px; line-height:1.66; color:var(--ink2)}
.callout.sea{background:color-mix(in srgb, var(--jade) 11%, var(--card)); border-left-color:var(--jade)}
.note-body .tw{margin:0 0 14px; overflow-x:auto; -webkit-overflow-scrolling:touch}
.note-body table{width:100%; border-collapse:collapse; font-size:12.8px; table-layout:auto}
.note-body th,.note-body td{padding:8px 9px; border-bottom:1px solid var(--line2); text-align:left; vertical-align:top}
.note-body th{background:var(--card2); font-size:11.5px; font-weight:700; letter-spacing:.03em; color:var(--muted)}
.note-body td.n{font-family:var(--mono); font-size:12.3px; text-align:right}
@media (max-width:560px){ .note-body th,.note-body td{padding:7px 7px; font-size:12px} }
.src-note{margin:20px 0 0; padding-top:11px; border-top:1px dashed var(--line);
  font-size:11.5px; line-height:1.62; color:var(--muted)}
.tiny{font-size:11.5px; line-height:1.62; color:var(--muted)}
.g-gallery{display:grid; grid-template-columns:repeat(auto-fit,minmax(96px,1fr)); gap:6px; margin:0 0 16px}
.g-gallery .g-credit{grid-column:1/-1}
.g-shot{position:relative; display:block; overflow:hidden; border:1px solid var(--line);
  border-radius:10px; background:var(--card2); aspect-ratio:3/2}
.g-shot:hover{border-color:var(--red); text-decoration:none}
.g-shot img{position:absolute; inset:0; display:block; width:100%; height:100%; object-fit:cover}
.g-credit{margin:3px 0 0; font-size:10.5px; line-height:1.5; color:var(--muted)}
figure{margin:0 0 16px}
.lead-fig{margin:0 0 18px}
.lead-fig img{display:block; width:100%; height:auto; border:1px solid var(--line); border-radius:14px;
  background:var(--card2)}
.lead-fig figcaption{margin:6px 2px 0; font-size:11.5px; line-height:1.55; color:var(--muted)}
.lead-fig .g-src{white-space:nowrap}
.faqbox{margin:0 0 14px; border-top:1px solid var(--line2)}
.note-body details.faq{border-bottom:1px solid var(--line2)}
.note-body details.faq>summary{cursor:pointer; padding:9px 0; font-size:14px; font-weight:700; color:var(--ink); list-style:none}
.note-body details.faq>summary::-webkit-details-marker{display:none}
.note-body details.faq>summary::before{content:"Q. "; color:var(--red2)}
.note-body details.faq .a{padding:0 0 10px 16px; font-size:13.8px; line-height:1.7; color:var(--ink2)}
.note-body .rows .k{min-width:0}
.note-body .pl{margin:0 0 10px; padding:11px 13px; border:1px solid var(--line2); border-radius:12px; background:var(--card2)}
.note-body .pl b{font-size:14px}
.note-body .pl .row{border:0; padding:2px 0 0}
.note-body .pl p{margin:7px 0 0; font-size:13.2px; line-height:1.7}
.related{margin:26px 0 0}
.related h2,.cta h2,.cat h2{margin:0 0 10px; font-family:var(--display); font-size:18px; line-height:1.3}
.rel-list{display:grid; gap:9px}
@media (min-width:640px){ .rel-list{grid-template-columns:1fr 1fr} }
.rel{display:block; padding:12px 13px; border:1px solid var(--line); border-radius:13px; background:var(--card)}
.rel:hover{border-color:var(--red); text-decoration:none}
.rel .c{font-family:var(--mono); font-size:10px; letter-spacing:.05em; color:var(--muted)}
.rel b{display:block; margin-top:3px; font-size:13.5px; line-height:1.45; color:var(--ink)}
.rel .t{display:block; margin-top:4px; font-size:12px; line-height:1.55; color:var(--ink2)}
.cta{margin:24px 0 0; padding:16px 15px; border:1px dashed var(--line); border-radius:16px; background:var(--card)}
.cta p{margin:0; font-size:13px; color:var(--ink2)}
.btns{display:flex; flex-wrap:wrap; gap:8px; margin-top:12px}
.btn{display:inline-block; padding:10px 14px; border-radius:11px; background:var(--red);
  color:#fff6ea; font-size:13px; font-weight:700}
.btn:hover{text-decoration:none; background:var(--red2)}
.btn.ghost{background:transparent; border:1px solid var(--line); color:var(--red2)}
.btn.ghost:hover{border-color:var(--red); background:var(--card2)}
/* 제휴 배너: 리본기프트 (광고) — 본문·CTA 아래, 푸터 바로 위 */
.fnad{margin:26px auto 0; width:100%; max-width:780px; padding:0 18px}
.fnad-in{display:flex; align-items:center; gap:12px; padding:12px 14px; border:1px solid var(--line); border-radius:14px;
  background:linear-gradient(180deg,var(--card),var(--card2)); color:var(--ink); text-decoration:none;
  transition:border-color .15s ease}
.fnad-in:hover{text-decoration:none; border-color:var(--red)}
.fnad-logo{flex:none; display:flex; align-items:center; justify-content:center;
  background:#ffffff; border:1px solid var(--line); border-radius:10px; padding:5px 10px}
.fnad-logo img{display:block; height:32px; width:auto}
.fnad-tx{flex:1 1 auto; min-width:0; display:block}
.fnad-row{display:flex; align-items:center; gap:7px; flex-wrap:wrap}
.fnad-bd{flex:none; padding:0 4px; border:1px solid var(--line); border-radius:4px;
  font-size:9.5px; font-weight:700; letter-spacing:.09em; line-height:1.55; color:var(--muted)}
.fnad-h{font-size:13.5px; font-weight:700; line-height:1.45; color:var(--ink)}
.fnad-s{display:block; margin-top:2px; font-size:11.5px; line-height:1.55; letter-spacing:-.02em; color:var(--muted)}
.fnad-tel{white-space:nowrap}
.fnad-cta{flex:none; padding:5px 11px; border:1px solid var(--line); border-radius:999px;
  background:var(--card); color:var(--red2); font-size:12px; font-weight:700; line-height:1.5; white-space:nowrap}
.fnad-in:hover .fnad-cta{border-color:var(--red)}
@media (max-width:560px){
  .fnad{margin-top:20px}
  .fnad-in{flex-wrap:wrap; gap:9px 10px; padding:11px 12px}
  .fnad-logo{padding:4px 8px}
  .fnad-logo img{height:26px}
  .fnad-tx{flex:1 1 100%; order:3}
  .fnad-h{font-size:13px}
  .fnad-cta{margin-left:auto; padding:4px 10px; font-size:11.5px}
}
.foot{margin-top:30px; padding:20px 0 36px; border-top:1px solid var(--line); color:var(--muted); font-size:12px}
.foot p{margin:5px 0; line-height:1.65}
.seal2{display:inline-block; margin-right:6px; padding:1px 5px; border:1px solid var(--red); border-radius:6px;
  font-family:var(--display); font-size:11px; color:var(--red2)}
.flinks{display:flex; flex-wrap:wrap; gap:4px 8px; margin-top:9px}
.flinks a{font-weight:700; color:var(--red2)}
.flinks span{opacity:.5}
.list-head{margin:20px 0 0}
.list-head p.lead{margin:10px 0 0; font-size:14.5px; line-height:1.7; color:var(--ink2)}
.cats{margin:18px 0 0; display:flex; flex-wrap:wrap; gap:6px}
.cats a{padding:5px 10px; border:1px solid var(--line); border-radius:999px; background:var(--card);
  font-family:var(--mono); font-size:11px; color:var(--ink2)}
.cats a:hover{border-color:var(--red); color:var(--red2); text-decoration:none}
.cat{margin:26px 0 0}
.cat h2{display:flex; align-items:baseline; gap:8px}
.cat h2 .n{font-family:var(--mono); font-size:11px; font-weight:400; color:var(--muted)}
.gi{display:block; padding:13px 14px; margin-bottom:9px; border:1px solid var(--line); border-radius:14px;
  background:var(--card)}
.gi:hover{border-color:var(--red); text-decoration:none}
.gi b{display:block; font-size:14.5px; line-height:1.45; color:var(--ink)}
.gi .m{display:block; margin-top:4px; font-family:var(--mono); font-size:10px; color:var(--muted); letter-spacing:.03em}
.gi .t{display:block; margin-top:5px; font-size:12.5px; line-height:1.6; color:var(--ink2)}
.legal h4{margin:26px 0 9px; padding-left:9px; border-left:3px solid var(--red); font-size:15px; color:var(--ink)}
.legal p,.legal li{font-size:14.5px; line-height:1.78; color:var(--ink2)}
.legal ul,.legal ol{margin:0 0 14px; padding-left:20px}
.legal .box{margin:0 0 16px; padding:12px 14px; border:1px solid var(--line); border-radius:12px; background:var(--card2)}
"""

# eSIM 제휴 카드 스타일 — 허브 02 탭과 같은 모양(hub.css 와 같은 규칙)
CSS += ESIM_CSS

# ---------------------------------------------------------------------------
# 가이드 확장 콘텐츠 — 대표 이미지 · 요약 표 · 체크리스트 · 팁 · FAQ
# assets/hub/src/guide_expand/{lang}-{cn,jp}/*.json 에서 읽는다
# ---------------------------------------------------------------------------

EXPAND_DIR_PARTS = ("assets", "hub", "src", "guide_expand")
IMG_URL = "/assets/hub/img"


def load_images(root: Path) -> dict:
    path = root.joinpath(*EXPAND_DIR_PARTS, "images.json")
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def load_expand(root: Path, cc: str, lang: str = "ko") -> dict:
    folder = root.joinpath(*EXPAND_DIR_PARTS, f"{lang}-{cc}")
    if not folder.is_dir():
        return {}
    out: dict = {}
    for path in sorted(folder.glob("*.json")):
        part = json.loads(path.read_text(encoding="utf-8"))
        for gid, entry in part.items():
            merged = out.setdefault(gid, {})
            for key, value in entry.items():
                # 목록 키는 이어 붙이고(보강 파일), 나머지는 뒤 파일이 이긴다
                if key in ("more", "more2", "facts", "facts_extra", "check", "check_extra",
                           "tips", "tips_extra", "faq", "faq_extra") and isinstance(value, list):
                    merged[key] = (merged.get(key) or []) + value
                else:
                    merged[key] = value
    return out


def lead_figure(img_key: str, images: dict, lang: str = "ko", caption: str = "", alt: str = "") -> str:
    meta = images.get(img_key) or {}
    if not meta:
        return ""
    cap = caption or meta.get(f"cap_{lang}", "")
    alt_text = alt or meta.get(f"alt_{lang}", "")
    src = f"{IMG_URL}/{meta['file']}"
    credit = "필드노트 제작 이미지" if lang == "ko" else "Field Note original image"
    return (
        f'<figure class="lead-fig">'
        f'<img src="{esc(src)}" alt="{esc(alt_text)}" width="{meta.get("w", 1100)}" '
        f'height="{meta.get("h", 733)}" loading="eager" decoding="async">'
        f"<figcaption>{esc(cap)} <span class=\"g-src\">· {esc(credit)}</span></figcaption></figure>"
    )


def facts_table(rows, label: str = "한눈에 정리") -> str:
    if not rows:
        return ""
    body = "".join(
        f'<tr><th scope="row">{esc(str(k))}</th><td>{esc(str(v))}</td></tr>' for k, v in rows
    )
    note = ('<caption class="tiny" style="caption-side:bottom; text-align:left; padding-top:6px">'
            "2026년 12월 확인 기준 · 방문 전 공식 채널에서 재확인</caption>") if label == "한눈에 정리" else ""
    return f'<h4>{esc(label)}</h4><div class="tw"><table>{note}<tbody>{body}</tbody></table></div>'


def checklist_block(items, label: str = "출발 전 체크리스트") -> str:
    if not items:
        return ""
    lis = "".join(f"<li>{esc(str(x))}</li>" for x in items)
    return f"<h4>{esc(label)}</h4><ul>{lis}</ul>"


def tips_block(items, label: str = "현장에서 놓치기 쉬운 것") -> str:
    if not items:
        return ""
    boxes = "".join(f'<div class="callout">{esc(str(x))}</div>' for x in items)
    return f"<h4>{esc(label)}</h4>{boxes}"


def faq_block(pairs, label: str = "자주 묻는 질문") -> str:
    if not pairs:
        return ""
    items = "".join(
        f'<details class="faq"><summary>{esc(str(q))}</summary><div class="a">{esc(str(a))}</div></details>'
        for q, a in pairs
    )
    return f'<h4>{esc(label)}</h4><div class="faqbox">{items}</div>'


# ---------------------------------------------------------------------------
# 같은 도시의 장소 카드 — 허브 데이터에서 골라 함께 보기 좋은 곳으로 붙인다
# ---------------------------------------------------------------------------

PLACE_CATS = {
    "교통·공항": ["heritage", "show"],
    "교통·도착": ["heritage", "show"],
    "입국·결제": ["market", "cafe"],
    "명소·공연": ["heritage", "show", "museum", "temple"],
    "명소·자연": ["nature", "park", "outer"],
    "숙소·식사·생활": ["cafe", "market", "park"],
    "맛·시장": ["market", "cafe"],
    "코스·계절": ["heritage", "nature", "show"],
    "출장·실무": ["cafe", "heritage"],
    "출장·숙소": ["market", "cafe"],
    "교통": ["move", "view"],
    "예산·결제": ["food", "move"],
    "미식": ["food"],
    "온천": ["onsen", "view"],
    "쇼핑": ["food", "history"],
    "준비·안전": ["volcano", "view"],
    "교통·공항": ["heritage", "show", "market"],
    "교통·도착": ["heritage", "show", "market"],
    "입국·결제": ["market", "cafe", "heritage"],
    "출장·실무": ["cafe", "heritage", "market"],
    "출장·숙소": ["market", "cafe", "heritage"],
    "예산·결제": ["food", "move", "history"],
}


def load_places(root: Path, cc: str) -> list[dict]:
    path = root / "assets" / "hub" / "data" / f"ko-{cc}.json"
    if not path.exists():
        return []
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("places") or []
    except json.JSONDecodeError:
        return []


def guide_city(gid: str) -> str | None:
    if gid.startswith("sh-"):
        return "sh"
    if gid.startswith("g-qd"):
        return "qd"
    if gid.startswith("g-yt"):
        return "yt"
    if gid.startswith("g-"):
        return "xian"
    return None


NEARBY_LABELS = {
    "명소·공연", "명소·자연", "맛·시장", "숙소·식사·생활", "코스·계절",
    "미식", "온천", "쇼핑", "준비·안전",
}


def nearby_places(places: list[dict], region_key: str, guide: dict, limit: int = 4) -> list[dict]:
    """본문에 나온 장소의 권역을 기준으로 같은 구역의 다른 곳을 고른다."""
    if not places:
        return []
    text = text_of(guide.get("body") or "")
    text += " " + text_of(" ".join(guide.get("_extra_text") or []))
    mentioned = [p for p in places if p.get("name") and p["name"] in text]
    areas = {p.get("area") for p in mentioned if p.get("area")}
    city = guide_city(guide["id"]) if region_key == "china" else None
    cats = PLACE_CATS.get(guide["cat_label"], [])
    pool = [p for p in places if p not in mentioned]
    if city:
        pool = [p for p in pool if p.get("city") == city]
    if areas:
        scoped = [p for p in pool if p.get("area") in areas]
        if len(scoped) >= limit:
            pool = scoped
        else:
            pool = scoped + [p for p in pool if p.get("area") not in areas]
    else:
        by_cat = [p for p in pool if p.get("cat") in cats]
        if by_cat:
            pool = by_cat
    pool.sort(key=lambda p: (p.get("grade", 3), p.get("name", "")))
    return pool[:limit]


def nearby_block(items: list[dict], lang: str = "ko") -> str:
    if not items:
        return ""
    cards = []
    for p in items:
        price = p.get("priceNote") or (f"¥{p['price']:,}" if p.get("price") else ("무료" if lang == "ko" else "Free"))
        head = f"<b>{esc(p.get('name', ''))}</b>"
        meta = " · ".join(x for x in [p.get("local") or "", price, p.get("hours", "")] if x)
        desc = p.get("desc") or ""
        if len(desc) > 200:
            desc = desc[:200].rsplit(" ", 1)[0] + "…"
        tip = p.get("tip") or ""
        body = f'<div class="row"><span class="k">{esc(meta)}</span></div>' if meta else ""
        extra_bits = []
        if p.get("access"):
            extra_bits.append(f'<div class="row"><span class="k">{"가는 법" if lang == "ko" else "Access"}</span><span class="v">{esc(p["access"])}</span></div>')
        if p.get("booking"):
            extra_bits.append(f'<div class="row"><span class="k">{"예약" if lang == "ko" else "Booking"}</span><span class="v">{esc(p["booking"])}</span></div>')
        if p.get("best"):
            extra_bits.append(f'<div class="row"><span class="k">{"좋은 시간" if lang == "ko" else "Best time"}</span><span class="v">{esc(p["best"])}</span></div>')
        cards.append(
            f'<div class="pl">{head}{body}{"".join(extra_bits)}<p>{esc(desc)}</p>'
            + (f'<p class="tiny">{esc(tip)}</p>' if tip else "")
            + "</div>"
        )
    title = "함께 보면 좋은 곳" if lang == "ko" else "Nearby, worth adding"
    lead = ("같은 권역에서 동선을 크게 돌지 않고 붙이기 좋은 곳입니다. 요금·운영시간은 허브의 장소 카드에서 최신 값으로 확인하세요."
            if lang == "ko" else "Places in the same part of town that fit the day without much travel. Check the hub cards for current prices and hours.")
    return f'<h4>{title}</h4><p class="tiny">{lead}</p>' + "".join(cards)


def hreflang_block(url: str) -> str:
    """한국어 페이지와 영어 대응 페이지를 상호 연결한다."""
    pairs = {
        f"{SITE}/": f"{SITE}/en/",
        f"{SITE}/apps/": f"{SITE}/en/apps/",
        f"{SITE}/about/": f"{SITE}/en/about/",
        f"{SITE}/privacy/": f"{SITE}/en/privacy/",
        f"{SITE}/terms/": f"{SITE}/en/terms/",
        f"{SITE}/apps/global/": f"{SITE}/en/apps/global/",
    }
    en = pairs.get(url)
    if not en:
        if "/guides/" in url:
            en = url.replace(f"{SITE}/apps/", f"{SITE}/en/apps/")
        else:
            return ""
    return (f'<link rel="alternate" hreflang="ko" href="{url}">\n'
            f'<link rel="alternate" hreflang="en" href="{en}">\n'
            f'<link rel="alternate" hreflang="x-default" href="{url}">\n')


def head_block(
    title: str,
    description: str,
    canonical: str,
    og_type: str = "article",
    published: str | None = None,
    modified: str | None = None,
    image: str | None = None,
    assets: str = "/assets/hub/",   # 아이콘은 나라 주소에 매이지 않는 공용 폴더에
) -> str:
    parts = [
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">',
        '<meta name="color-scheme" content="light dark">',
        f"<title>{esc(title)}</title>",
        f'<meta name="description" content="{esc(description)}">',
        '<meta name="robots" content="index,follow,max-snippet:-1,max-image-preview:large,max-video-preview:-1">',
        '<meta name="author" content="필드노트 Field Note">',
        '<meta name="theme-color" content="#f1e8d8" media="(prefers-color-scheme: light)">',
        '<meta name="theme-color" content="#171310" media="(prefers-color-scheme: dark)">',
        f'<link rel="canonical" href="{esc(canonical)}">',
        hreflang_block(canonical),
        f'<link rel="icon" type="image/svg+xml" href="{esc(assets)}favicon.svg">',
        f'<link rel="apple-touch-icon" href="{esc(assets)}apple-touch-icon.png">',
        f'<meta property="og:type" content="{esc(og_type)}">',
        '<meta property="og:site_name" content="필드노트 Field Note">',
        f'<meta property="og:title" content="{esc(title)}">',
        f'<meta property="og:description" content="{esc(description)}">',
        f'<meta property="og:url" content="{esc(canonical)}">',
        '<meta property="og:locale" content="ko_KR">',
        '<meta name="twitter:card" content="summary">',
        f'<meta name="twitter:title" content="{esc(clip(title, 70))}">',
        f'<meta name="twitter:description" content="{esc(description)}">',
    ]
    if image:
        parts.append(f'<meta property="og:image" content="{esc(image)}">')
    if published:
        parts.append(f'<meta property="article:published_time" content="{esc(published)}">')
    if modified:
        parts.append(f'<meta property="article:modified_time" content="{esc(modified)}">')
    parts.append(f"<style>{CSS}</style>")
    parts.append(ADS_SNIPPET)
    return "\n".join(parts)


def nav_block(current: str = "", guides_href: str = "../") -> str:
    def item(href: str, label: str, key: str) -> str:
        cur = ' aria-current="page"' if key == current else ""
        return f'<a href="{href}"{cur}>{label}</a>'

    return (
        '<header class="top"><div class="wrap bar">'
        f'<a class="brand" href="{SITE}/"><span class="seal" aria-hidden="true">田<br>帖</span>필드노트</a>'
        '<nav class="nav" aria-label="사이트 이동">'
        + item(f"{SITE}/", "대문", "home")
        + item(f"{SITE}/apps/global/", "중국 허브", "china")
        + item(f"{SITE}/apps/global/?c=jp", "일본 허브", "japan")
        + item(guides_href, "가이드 목록", "guides")
        + f'<a href="{SITE}/en/" hreflang="en" lang="en" style="margin-left:6px">🇺🇸 English</a>'
        + "</nav></div></header>"
    )


def banner_block() -> str:
    """제휴 배너 — 동만 님의 판촉물 전문몰 리본기프트. 본문·CTA 아래, 푸터 바로 위.
    링크는 www 붙은 주소만 열린다(reborngift.com 은 502)."""
    return (
        '<aside class="fnad" aria-label="광고 · 리본기프트">'
        '<a class="fnad-in" href="https://www.reborngift.com/" target="_blank" rel="noopener sponsored">'
        '<span class="fnad-logo"><img src="/assets/hub/img/reborngift-logo.png" alt="리본기프트" '
        'width="105" height="32" decoding="async"></span>'
        '<span class="fnad-tx"><span class="fnad-row"><span class="fnad-bd">AD</span>'
        '<b class="fnad-h">기업·관공서 판촉물·기념품 맞춤 제작</b></span>'
        '<span class="fnad-s">VIP 선물제작·전자기기·생활용품 등 친절상담<br>'
        '<span class="fnad-tel">Tel:070-4246-5300</span></span></span>'
        '<span class="fnad-cta">구경하기<span aria-hidden="true"> ↗</span></span>'
        "</a></aside>"
    )


def footer_block() -> str:
    return (
        '<footer class="foot"><div class="wrap">'
        '<p><span class="seal2">田帖</span>필드노트 · Field Note — 중국(시안·상하이·칭다오·옌타이)·가고시마 실전 여행·출장 노트</p>'
        '<p>요금·운영시간·휴관일·정책은 현지 사정으로 바뀝니다. 예약·결제 전에 공식 채널에서 한 번 더 확인하세요. '
        "이 사이트는 정보를 정리해 제공할 뿐 예약이나 결제를 대신하지 않습니다.</p>"
        '<p class="flinks">'
        f'<a href="{SITE}/about/">사이트 소개</a><span>·</span>'
        f'<a href="{SITE}/privacy/">개인정보처리방침</a><span>·</span>'
        f'<a href="{SITE}/terms/">이용약관</a><span>·</span>'
        f'<a href="{SITE}/about/#contact">문의·제보</a><span>·</span>'
        f'<a href="{SITE}/sitemap.xml">사이트맵</a>'
        "</p>"
        '<p class="tiny" style="margin-top:9px">광고·제휴 자리는 AD로 표시하며, 제휴 링크를 통한 예약에는 수수료가 붙을 수 있습니다. '
        "가격은 공식가 기준입니다. © 2026 필드노트</p>"
        "</div></footer>"
    )


def jsonld(payload: dict | list) -> str:
    data = payload if isinstance(payload, list) else [payload]
    blocks = []
    for item in data:
        blocks.append(
            '<script type="application/ld+json">'
            + json.dumps(item, ensure_ascii=False, separators=(",", ":"))
            + "</script>"
        )
    return "\n".join(blocks)


def visits_tag() -> str:
    """방문 기록 클라이언트 — 파일이 바뀌면 브라우저 캐시도 함께 바뀌도록 지문을 붙인다."""
    p = Path(__file__).resolve().parents[1] / "assets" / "hub" / "fn-visits.js"
    v = hashlib.sha1(p.read_bytes()).hexdigest()[:8]
    return ('<script>window.FN_VISITS_ENDPOINT=\'%s\';</script>\n'
            '<script src="/assets/hub/fn-visits.js?v=%s" defer></script>' % (VISITS_ENDPOINT, v))


def page(title: str, description: str, canonical: str, body: str, ld: list, **head_kw) -> str:
    return (
        "<!DOCTYPE html>\n<html lang=\"ko\">\n<head>\n"
        + head_block(title, description, canonical, **head_kw)
        + "\n</head>\n<body>\n"
        + body
        + "\n"
        + jsonld(ld)
        + "\n"
        + visits_tag()
        + "\n</body>\n</html>\n"
    )


# ---------------------------------------------------------------------------
# 개별 가이드 페이지
# ---------------------------------------------------------------------------

def hub_url(region: dict) -> str:
    """허브의 정식 주소 — 통합 후에는 나라가 달라도 한 주소다."""
    return f"{SITE}/{region['hub']}/"


def hub_link(region: dict) -> str:
    """사람이 누르는 링크 — 일본 가이드에서 나가면 일본 화면으로 열린다."""
    q = "" if region.get("hub_country", "cn") == "cn" else "?c=" + region["hub_country"]
    return f"{SITE}/{region['hub']}/{q}"


def guide_url(region: dict, gid: str) -> str:
    return f"{SITE}/{region['dir']}/guides/{gid}/"


def pick_related(guides: list[dict], gid: str, count: int = 4) -> list[dict]:
    me = next(g for g in guides if g["id"] == gid)
    idx = guides.index(me)
    pool = [g for g in guides if g["id"] != gid]
    same = [g for g in pool if g["cat"] == me["cat"]]
    others = [g for g in pool if g["cat"] != me["cat"]]
    # 같은 카테고리에서 앞뒤로 가까운 글 → 다른 카테고리
    same_sorted = sorted(same, key=lambda g: abs(guides.index(g) - idx))
    out = same_sorted[: max(2, count - 1)]
    for g in others:
        if len(out) >= count:
            break
        out.append(g)
    return out[:count]


def build_guide_page(
    region: dict,
    guide: dict,
    guides: list[dict],
    expand: dict | None = None,
    images: dict | None = None,
    places: list[dict] | None = None,
) -> str:
    url = guide_url(region, guide["id"])
    extra = (expand or {}).get(guide["id"]) or {}
    images = images or {}
    lead = lead_figure(extra.get("img", ""), images, "ko", extra.get("cap", ""), extra.get("alt", ""))
    base_html = rewrite_body(guide["body"])
    if extra.get("replace") or len(text_of(guide["body"])) < 800:
        # 짧은 요약형 본문은 확장 글이 이미 내용을 더 자세히 담고 있으므로 겹쳐 쓰지 않는다
        base_html = ""
    extra_html = lead + esim_card(REGION_COUNTRY.get(region["key"], region["key"]), "ko", guide["id"]) + base_html
    for p in (extra.get("more") or []) + (extra.get("more2") or []):
        extra_html += f"<p>{esc(str(p))}</p>"
    extra_html += facts_table((extra.get("facts") or []) + (extra.get("facts_extra") or []))
    extra_html += checklist_block((extra.get("check") or []) + (extra.get("check_extra") or []))
    base_text = text_of(base_html)
    tips = [t for t in (extra.get("tips") or []) + (extra.get("tips_extra") or [])
            if text_of(str(t))[:18] not in base_text]
    extra_html += tips_block(tips)
    extra_html += faq_block((extra.get("faq") or []) + (extra.get("faq_extra") or []))
    guide_for_nearby = dict(guide)
    guide_for_nearby["_extra_text"] = (extra.get("more") or []) + (extra.get("more2") or [])
    extra_html += nearby_block(nearby_places(places or [], region["key"], guide_for_nearby))
    og_image = None
    if extra.get("img") and images.get(extra["img"]):
        og_image = f"{SITE}{IMG_URL}/{images[extra['img']]['file']}"
    desc = clip(f"{guide['teaser']} {region['name']} 실전 가이드 · 2026년 12월 현지 기준 정리.", 158)
    h1 = guide["title"]
    meta_bits = [guide["date_label"]]
    if guide["read_min"]:
        meta_bits.append(f"읽는 시간 {guide['read_min']}분")
    meta_bits.append(f"{region['name']} 가이드")
    meta_html = '<span class="dot">·</span>'.join(esc(x) for x in meta_bits)

    crumbs = (
        '<nav class="crumb" aria-label="위치">'
        f'<a href="{SITE}/">대문</a><span class="sep">›</span>'
        f'<a href="{hub_link(region)}">{esc(region["hub_title"])}</a><span class="sep">›</span>'
        '<a href="../">가이드 목록</a><span class="sep">›</span>'
        f"<span>{esc(clip(h1, 40))}</span></nav>"
    )

    related = pick_related(guides, guide["id"])
    rel_html = "".join(
        f'<a class="rel" href="../{g["id"]}/"><span class="c">{esc(g["cat_label"])}</span>'
        f'<b>{esc(g["title"])}</b><span class="t">{esc(clip(g["teaser"], 74))}</span></a>'
        for g in related
    )

    cross = [r for r in REGIONS if r["key"] != region["key"]][0]
    body = (
        nav_block("guides")
        + '<main class="wrap">'
        + crumbs
        + '<article class="note">'
        + f'<p class="eyebrow">FIELD NOTE · {esc(region["short"])} · {esc(guide["cat_label"])}</p>'
        + f"<h1>{esc(h1)}</h1>"
        + f'<p class="meta">{meta_html}</p>'
        + (f'<p class="lede">{esc(guide["teaser"])}</p>' if guide["teaser"] else "")
        + f'<div class="note-body">{extra_html}</div>'
        + "</article>"
        + '<section class="related" aria-labelledby="rel-h">'
        + '<h2 id="rel-h">이어 읽는 가이드</h2>'
        + f'<div class="rel-list">{rel_html}</div>'
        + "</section>"
        + '<section class="cta" aria-labelledby="cta-h">'
        + '<h2 id="cta-h">허브 도구로 이어서</h2>'
        + f"<p>{esc(region['hub_title'])}에서 환율 계산, 티켓·체험, 체크리스트, 코스 플래너, 번호 핀 동선 지도를 "
        "한 화면에서 쓸 수 있습니다.</p>"
        + '<div class="btns">'
        + f'<a class="btn" href="{hub_link(region)}">{esc(region["name"])} 허브 열기 →</a>'
        + '<a class="btn ghost" href="../">가이드 전체 목록</a>'
        + f'<a class="btn ghost" href="{SITE}/{cross["dir"]}/guides/">{esc(cross["name"])} 가이드</a>'
        + "</div></section>"
        + "</main>"
        + banner_block()
        + footer_block()
    )

    article_ld = {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": h1,
        "description": desc,
        "url": url,
        "mainEntityOfPage": {"@type": "WebPage", "@id": url},
        "inLanguage": "ko-KR",
        "articleSection": guide["cat_label"],
        "author": {"@type": "Organization", "name": "필드노트 Field Note", "url": f"{SITE}/"},
        "publisher": {"@type": "Organization", "name": "필드노트 Field Note", "url": f"{SITE}/"},
        "datePublished": guide["date_published"],
        "dateModified": guide["date_published"],
        "isPartOf": {
            "@type": "WebSite",
            "name": region["hub_title"],
            "url": hub_url(region),
        },
    }
    crumb_ld = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "대문", "item": f"{SITE}/"},
            {"@type": "ListItem", "position": 2, "name": region["hub_title"], "item": hub_url(region)},
            {"@type": "ListItem", "position": 3, "name": "가이드 목록", "item": f"{SITE}/{region['dir']}/guides/"},
            {"@type": "ListItem", "position": 4, "name": h1, "item": url},
        ],
    }
    title = f"{clip(h1, 46)} | {region['name']} 실전 가이드 · 필드노트"
    return page(
        title,
        desc,
        url,
        body,
        [article_ld, crumb_ld],
        og_type="article",
        published=guide["date_published"],
        modified=guide["date_published"],
        assets="/assets/hub/",
        image=og_image,
    )


# ---------------------------------------------------------------------------
# 가이드 목록 페이지
# ---------------------------------------------------------------------------

def build_index_page(region: dict, guides: list[dict]) -> str:
    url = f"{SITE}/{region['dir']}/guides/"
    desc = (
        f"{region['name']} 실전 가이드 {len(guides)}편을 한 페이지에 모았습니다. "
        f"공항·지하철·결제부터 명소·숙소·미식·출장 실무까지 2026년 12월 현지 기준으로 정리했습니다."
    )
    order = CAT_ORDER.get(region["key"], [])
    cats: list[tuple[str, str]] = []
    for cat in order:
        label = next((g["cat_label"] for g in guides if g["cat"] == cat), None)
        if label and all(cat != c for c, _ in cats):
            cats.append((cat, label))
    for g in guides:
        if all(g["cat"] != c for c, _ in cats):
            cats.append((g["cat"], g["cat_label"]))

    sections = []
    for cat, label in cats:
        items = [g for g in guides if g["cat"] == cat]
        cards = "".join(
            f'<a class="gi" href="{g["id"]}/"><b>{esc(g["title"])}</b>'
            f'<span class="m">{esc(g["date_label"])}'
            + (f" · 읽는 시간 {g['read_min']}분" if g["read_min"] else "")
            + f'</span><span class="t">{esc(clip(g["teaser"], 110))}</span></a>'
            for g in items
        )
        sections.append(
            f'<section class="cat" id="c-{cat}" aria-labelledby="h-{cat}">'
            f'<h2 id="h-{cat}">{esc(label)} <span class="n">{len(items)}편</span></h2>{cards}</section>'
        )

    chips = "".join(f'<a href="#c-{c}">{esc(l)} {sum(1 for g in guides if g["cat"] == c)}</a>' for c, l in cats)
    cross = [r for r in REGIONS if r["key"] != region["key"]][0]

    body = (
        nav_block("guides", "./")
        + '<main class="wrap">'
        + '<section class="list-head">'
        + f'<p class="eyebrow">FIELD GUIDE · {esc(region["han"])}</p>'
        + f"<h1>{esc(region['name'])} 실전 가이드 {len(guides)}편</h1>"
        + f'<p class="lead">{esc(desc)} 카테고리를 고르거나, 아래 목록에서 글 제목을 누르면 개별 페이지로 열립니다.</p>'
        + f'<div class="cats" aria-label="카테고리 바로가기">{chips}</div>'
        + "</section>"
        + "".join(sections)
        + '<section class="cta" aria-labelledby="cta-h">'
        + '<h2 id="cta-h">도구와 함께 쓰기</h2>'
        + "<p>환율·수수료 계산, 티켓·체험, 체크리스트, 코스 플래너, 동선 지도는 허브에서 바로 쓸 수 있습니다.</p>"
        + '<div class="btns">'
        + f'<a class="btn" href="{hub_link(region)}">{esc(region["name"])} 허브 열기 →</a>'
        + f'<a class="btn ghost" href="{SITE}/{cross["dir"]}/guides/">{esc(cross["name"])} 가이드 목록</a>'
        + "</div></section>"
        + "</main>"
        + footer_block()
    )

    ld = [
        {
            "@context": "https://schema.org",
            "@type": "CollectionPage",
            "name": f"{region['name']} 실전 가이드 {len(guides)}편",
            "url": url,
            "description": desc,
            "inLanguage": "ko-KR",
            "isPartOf": {"@type": "WebSite", "name": region["hub_title"], "url": hub_url(region)},
            "hasPart": [
                {"@type": "Article", "headline": g["title"], "url": guide_url(region, g["id"])} for g in guides
            ],
        },
        {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "대문", "item": f"{SITE}/"},
                {
                    "@type": "ListItem",
                    "position": 2,
                    "name": region["hub_title"],
                    "item": hub_url(region),
                },
                {"@type": "ListItem", "position": 3, "name": "가이드 목록", "item": url},
            ],
        },
    ]
    return page(
        f"{region['name']} 실전 가이드 {len(guides)}편 | 필드노트",
        clip(desc, 158),
        url,
        body,
        ld,
        og_type="website",
        assets="/assets/hub/",
    )


# ---------------------------------------------------------------------------
# 소개 · 개인정보처리방침
# ---------------------------------------------------------------------------

ABOUT_BODY = """
<section class="list-head">
  <p class="eyebrow">ABOUT · 사이트 소개</p>
  <h1>필드노트 · Field Note</h1>
  <p class="lead">중국 시안·상하이·칭다오·옌타이와 일본 가고시마를 다니며 실제로 쓰는 숫자만 골라 정리한 여행·출장 노트입니다.
    요금·환승·수수료·휴관일처럼 현지에서 바로 확인해야 하는 것들을 한 화면에서 계산하고, 글 TOTAL_GUIDES편으로 풀어 두었습니다.</p>
</section>

<figure class="lead-fig">
  <img src="https://opennoteworks.com/assets/hub/img/xian-wall.jpg" alt="해 질 무렵 시안 성벽 위를 달리는 자전거" width="1100" height="733" loading="lazy" decoding="async">
  <figcaption>시안 성벽 위 자전거길 — 13.7km 한 바퀴, 겨울 일몰은 17:40입니다 · 필드노트 제작 이미지</figcaption>
</figure>

<article class="note legal">
  <h4>무엇을 하는 곳인가</h4>
  <p>필드노트는 하나의 통합 허브(/apps/global/) 안에 중국과 가고시마 화면을 두고 있습니다. 중국은 시안 CN_XIAN곳·상하이 CN_SH곳·칭다오 CN_QD곳·옌타이 CN_YT곳의
    명소와 식당, <b>실전 가이드 CN_GUIDES편</b>을, 가고시마는 JP_PLACES곳과 <b>가이드 JP_GUIDES편</b>을 담고 있습니다.
    허브에는 여섯 가지 도구가 붙어 있습니다 — 경비·환율(알리페이 200위안 초과 3% 수수료 포함),
    티켓·체험, 준비 체크리스트, 코스 플래너, 번호 핀 동선 지도, 가이드·FAQ.</p>
  <p>가이드는 허브 안에서 펼쳐 읽을 수도 있고, 각 글의 <b>개별 페이지</b>로 따로 열 수도 있습니다.
    개별 페이지는 같은 내용을 주소 하나로 공유하거나 나중에 다시 찾아보기 좋게 만든 것이고, 모든 글에 대표 이미지,
    핵심 요약 표, 출발 전 체크리스트, 현장 팁, 자주 묻는 질문이 함께 붙습니다.</p>

  <h4>누구를 위한 글인가</h4>
  <p>첫 방문으로 사흘을 쓰는 여행자, 한두 달에 한 번 시안이나 칭다오를 오가는 출장자, 그리고 가족과 다시 오는 사람을
    염두에 둡니다. 그래서 감상보다 판단에 필요한 값이 앞에 옵니다. 공항에서 시내까지 막차가 몇 시인지, 그 박물관이
    월요일에 쉬는지, 결제 수수료가 언제 붙는지, 아이를 데리고 갈 때 동선이 어떻게 바뀌는지.</p>
  <p>지역은 한국 출발(인천공항) 기준으로 잡았고, 중국 4개 도시 사이 이동은 고속철과 국내선을 비교해 시간과 값으로
    정리했습니다. 가고시마는 시내·사쿠라지마·이부스키·기리시마·야쿠시마로 나누어, 배와 기차 시간표를 기준으로
    하루를 짰습니다.</p>

  <h4 id="editorial">정보를 확인하는 방식</h4>
  <ul>
    <li><b>공식 채널 우선</b> — 공항·지하철·철도·시설·지자체의 공식 안내와 요금표를 먼저 확인하고,
      블로그·후기는 보조로만 씁니다.</li>
    <li><b>두 곳 이상 교차 확인</b> — 요금과 운영시간은 공식 사이트와 현지 공지(위챗·공지문)를 함께 보고,
      서로 다르면 둘 다 적고 확인 날짜를 남깁니다.</li>
    <li><b>확인일 표기</b> — 모든 글 아래에 출처와 확인한 달을 적습니다. 값이 바뀌면 그 자리에서 고칩니다.</li>
    <li><b>수치의 출처 구분</b> — 정부·시설 공고에서 온 값과 일반 안내에서 온 값을 구분해 쓰고,
      확인하지 못한 값은 비워 두거나 “확인 필요”로 남깁니다.</li>
    <li><b>정기 갱신</b> — 환율은 매일, 새 가이드는 매일 한 편, 명소·요금·정책의 변동은 매주 한 번 점검합니다.</li>
    <li><b>제보 반영</b> — 현장에서 본 것과 사이트가 다르면 각 허브의 비공개 제보함으로 알려 주세요.
      확인 후 바로 수정하고, 수정한 날짜를 남깁니다.</li>
  </ul>

  <h4>이미지와 지도</h4>
  <p>글의 대표 이미지는 직접 제작한 에디토리얼 이미지이거나, 출처와 라이선스를 표기한 공개 이미지(위키미디어 커먼스)입니다.
    사진마다 캡션에 출처를 적고, 사진이 없는 시설은 사진 대신 숫자와 표로 설명합니다. 지도는 OpenStreetMap을 바탕으로
    하며, 미니앱처럼 외부 지도가 막히는 환경에서는 미리 만들어 둔 정적 지도로 바뀝니다.</p>

  <h4>면책</h4>
  <p>요금·환율·운영시간·휴관일·입국 규정은 예고 없이 바뀝니다. 필드노트의 모든 수치는 확인 시점의
    값이며, 방문·예약·결제 전에 반드시 해당 시설이나 기관의 공식 채널에서 다시 확인하세요. 이 사이트는
    정보를 정리해 제공할 뿐, 예약·결제·보험·비자 발급을 대신하지 않으며 그 결과에 책임지지 않습니다.</p>

  <h4>광고와 제휴</h4>
  <p>이 사이트는 Google AdSense 광고와 클룩·트립닷컴·에어알로(Airalo) eSIM 제휴 링크로 운영됩니다. 광고 자리와 제휴 링크는
    화면에 <b>AD</b>로 표시하며, 제휴 링크를 거쳐 예약·구매해도 이용자가 내는 가격은 같고 사이트가 수수료를
    받습니다. 광고·제휴는 글의 내용과 순서에 영향을 주지 않으며, 제휴 링크가 없는 대안도 함께 적습니다.</p>

  <h4 id="contact">문의와 제보</h4>
  <p>오류 제보, 내용 제안, 제휴 문의는 각 허브 페이지 아래의
    <b>💬 비공개 의견·오류 제보</b>로 보내 주세요. 보낸 내용은 운영자에게만 전달되며, 확인 후 필요한
    경우에만 답을 드립니다. 제보가 반영되면 해당 글의 확인 날짜를 갱신합니다.</p>
  <div class="box">
    <p style="margin:0 0 8px"><b>바로 가기</b></p>
    <p style="margin:0"><a href="https://opennoteworks.com/apps/global/">중국 허브</a> ·
      <a href="https://opennoteworks.com/apps/global/?c=jp">가고시마 허브</a> ·
      <a href="https://opennoteworks.com/apps/china/xian-shanghai/guides/">중국 가이드 CN_GUIDES편</a> ·
      <a href="https://opennoteworks.com/apps/japan/kagoshima/guides/">가고시마 가이드 JP_GUIDES편</a> ·
      <a href="https://opennoteworks.com/terms/">이용약관</a></p>
  </div>
</article>
"""

PRIVACY_BODY = """
<section class="list-head">
  <p class="eyebrow">PRIVACY · 개인정보처리방침</p>
  <h1>개인정보처리방침</h1>
  <p class="lead">필드노트(opennoteworks.com)는 회원가입을 받지 않으며, 방문자가 입력한 내용을 서버로
    보내지 않습니다. 아래는 이 사이트가 무엇을 어디에 저장하고, 광고·제보가 어떻게 처리되는지에 대한
    안내입니다. 시행일 2026년 12월 9일.</p>
</section>

<article class="note legal">
  <h4>1. 수집·저장 방식</h4>
  <p>이 사이트는 <b>회원가입·로그인 기능이 없고</b>, 이름·전화번호·이메일 같은 개인정보를 입력받아
    서버에 저장하지 않습니다. 여행 체크리스트의 체크 상태, 코스 플래너에서 고른 장소, 환율·통화 설정,
    가이드 필터와 같은 이용 기록은 <b>방문자의 브라우저 저장소(localStorage)</b>에만 남습니다.</p>
  <ul>
    <li>저장 위치: 이용 중인 기기의 브라우저(localStorage). 서버로 전송되지 않습니다.</li>
    <li>보관 기간: 이용자가 브라우저 데이터를 지우거나 사이트 데이터를 삭제할 때까지.</li>
    <li>기기 간 동기화: 없습니다. 다른 기기·다른 브라우저에서는 새로 시작합니다.</li>
    <li>운영자가 볼 수 있는지: 볼 수 없습니다. 값은 이용자의 기기에만 있습니다.</li>
  </ul>
  <p>브라우저 설정에서 사이트 데이터를 지우면 체크리스트·코스·환율 설정이 모두 초기화됩니다.</p>

  <h4>2. Google AdSense와 쿠키</h4>
  <p>이 사이트는 Google AdSense를 통해 광고를 게재합니다. Google을 포함한 <b>제3자 광고 사업자는
    쿠키(DART 쿠키 등)</b>를 사용해 이용자의 이전 방문 기록에 기초한 맞춤형 광고를 표시할 수 있습니다.
    Google이 광고 쿠키를 사용함에 따라 Google과 그 파트너는 이 사이트 및 다른 사이트의 방문 기록을
    바탕으로 광고를 게재할 수 있습니다.</p>
  <ul>
    <li>맞춤형 광고를 끄려면 <a href="https://adssettings.google.com/" target="_blank" rel="noopener">Google 광고 설정</a>에서
      ‘맞춤형 광고’를 사용 중지할 수 있습니다.</li>
    <li>Google의 광고 기술과 쿠키에 대한 자세한 내용은
      <a href="https://policies.google.com/technologies/ads" target="_blank" rel="noopener">Google 광고 정책</a>에서 확인할 수 있습니다.</li>
    <li>제3자 광고 사업자의 쿠키는 <a href="https://www.aboutads.info/choices/" target="_blank" rel="noopener">aboutads.info</a>에서
      일괄로 거부할 수 있고, 브라우저의 쿠키 차단 설정으로도 제한할 수 있습니다.</li>
    <li>쿠키를 차단해도 글과 도구는 그대로 쓸 수 있으나, 광고가 이용자의 관심과 무관하게 표시될 수 있습니다.</li>
  </ul>
  <p>이 사이트는 광고를 위해 별도로 이용자의 이름·연락처를 수집하거나 광고주에게 제공하지 않습니다.
    제휴 링크(클룩·트립닷컴·에어알로)를 눌러 이동한 뒤의 정보 처리는 해당 사이트의 개인정보처리방침을 따릅니다.</p>

  <h4>3. 의견 제보 및 문의</h4>
  <p>각 허브 페이지의 <b>의견·오류 제보</b> 창으로 보낸 내용(작성한 글, 현재 페이지 주소)은 <b>서비스 개선과 오류 수정 목적으로만</b> 사용합니다. 보낸 내용은 운영자의 비공개 제보 게시판(Google Forms·Google Sheets)에만 저장되며 다른 방문자에게 공개되거나 제3자에게 판매·제공되지 않습니다. 제보 내용의 삭제를 원하시면 같은 제보함으로 알려 주세요.</p>
  <p>장소 카드의 <b>별점·한 줄 후기</b>로 남긴 별점과 후기, 등록 시각, 브라우저 정보(UA)는 운영자의
    비공개 시트(Google Sheets)에 저장되며, 다른 방문자에게는 별점 평균과 후기 내용으로만 보입니다.
    같은 사람이 같은 장소에 두 번 남기지 못하도록 접속 IP를 <b>되돌릴 수 없는 해시(SHA-256)</b>로 바꿔
    저장하고 원문 IP는 저장하지 않습니다. 남긴 별점·후기의 삭제를 원하시면 제보함으로 알려 주세요.</p>

  <h4>4. 외부 서비스</h4>
  <p>지도·길찾기 버튼은 고덕지도·애플지도·구글 지도로, 예매 버튼은 클룩·트립닷컴으로, eSIM 카드는 에어알로(Airalo)로 이동합니다.
    이때 이동한 사이트의 쿠키·로그·결제 정보 처리는 각 사이트의 방침을 따르며, 이 사이트는 그 정보를
    받지 않습니다.</p>

  <h4>5. 방침의 변경과 문의처</h4>
  <p>이 방침이 바뀌면 이 페이지에 변경 내용과 시행일을 적어 공지합니다. 개인정보 처리에 관한 문의,
    열람·삭제 요청은 각 허브의 <b>비공개 제보함</b>으로 보내 주세요.</p>
  <div class="box">
    <p style="margin:0 0 8px"><b>문의·제보 창구</b></p>
    <p style="margin:0"><a href="https://opennoteworks.com/apps/global/">중국 허브</a>
      (하단 💬 비공개 의견·오류 제보) ·
      <a href="https://opennoteworks.com/apps/global/?c=jp">가고시마 허브</a>
      (하단 💬 비공개 의견·오류 제보)</p>
    <p style="margin:8px 0 0">운영: 필드노트 · Field Note — <a href="https://opennoteworks.com/">opennoteworks.com</a></p>
  </div>
</article>
"""

TERMS_BODY = """
<section class="list-head">
  <p class="eyebrow">TERMS · 이용약관</p>
  <h1>이용약관</h1>
  <p class="lead">필드노트(opennoteworks.com)는 여행·출장에 필요한 정보와 계산 도구를 무료로 제공하는 정보 사이트입니다.
    아래는 이 사이트를 이용할 때 함께 알아 두어야 할 기준입니다. 시행일 2026년 12월 20일.</p>
</section>

<article class="note legal">
  <h4>1. 서비스의 성격</h4>
  <p>필드노트는 공개된 공식 안내와 자료를 바탕으로 요금·교통·운영시간·입국 규정 등을 정리하고,
    경비 계산·코스 플래너·동선 지도 같은 도구를 함께 제공합니다.
    이 사이트는 정보를 정리해 보여 줄 뿐 <b>예약·결제·보험·비자 발급을 대신하지 않으며</b>,
    어떤 예약이나 계약의 당사자도 아닙니다.</p>

  <h4>2. 정보의 한계와 확인</h4>
  <p>요금·환율·운영시간·휴관일·입국 규정은 예고 없이 바뀝니다. 이 사이트의 모든 수치는 작성·확인한 시점의 값이며,
    방문·예약·결제 전에 해당 시설이나 기관의 공식 채널에서 다시 확인하셔야 합니다.
    정리된 정보나 도구를 이용해 내린 결정과 그 결과에 대해 운영자는 책임지지 않습니다.
    다만 운영자의 고의 또는 중대한 과실이 있는 경우는 그러하지 않습니다.</p>

  <h4>3. 콘텐츠의 이용</h4>
  <p>이 사이트의 글·표·지도·사진·데이터베이스의 저작권은 필드노트 또는 원 출처에 있습니다.
    출처와 링크를 밝혀 개인적으로 인용하거나 공유하는 것은 자유롭게 하셔도 됩니다.
    사전 동의 없이 콘텐츠를 대량으로 복제하거나 상업적으로 재판매·재배포할 수는 없습니다.</p>

  <h4>4. 광고·제휴와 외부 링크</h4>
  <p>이 사이트는 Google AdSense 광고와 클룩·트립닷컴·에어알로(Airalo) eSIM 제휴 링크를 운영합니다.
    광고와 제휴 링크는 화면에 <b>AD</b>로 표시하며, 제휴 링크를 거쳐 예약·구매해도 이용자가 내는 가격은 같고
    사이트가 수수료를 받습니다. 외부 사이트로 이동해 진행한 거래·약관·개인정보 처리는 해당 사이트의 정책을 따릅니다.</p>

  <h4>5. 이용자의 제보와 개인정보</h4>
  <p>각 허브 아래의 <b>💬 비공개 의견·오류 제보</b>로 보낸 내용은 오류 수정과 서비스 개선 목적으로만 사용합니다.
    개인정보의 수집·저장과 보관 방식은 <a href="https://opennoteworks.com/privacy/">개인정보처리방침</a>에서 안내합니다.</p>

  <h4>6. 약관의 변경과 문의</h4>
  <p>이 약관이 바뀌면 이 페이지에 변경 내용과 시행일을 적어 공지합니다.
    서비스 이용이나 정보 제보에 관한 문의는 <a href="https://opennoteworks.com/about/#contact">사이트 소개 페이지의 문의·제보 안내</a>와
    각 허브의 비공개 의견·오류 제보 창구를 이용해 주세요.</p>
  <div class="box">
    <p style="margin:0 0 8px"><b>바로 가기</b></p>
    <p style="margin:0"><a href="https://opennoteworks.com/about/">사이트 소개</a> ·
      <a href="https://opennoteworks.com/privacy/">개인정보처리방침</a> ·
      <a href="https://opennoteworks.com/apps/global/">중국 허브</a> ·
      <a href="https://opennoteworks.com/apps/global/?c=jp">가고시마 허브</a></p>
  </div>
</article>
"""


def build_about_page(guide_counts: dict[str, int], place_counts: dict[str, int] | None = None) -> str:
    url = f"{SITE}/about/"
    total = sum(guide_counts.values())
    place_counts = place_counts or {}
    body_text = (ABOUT_BODY.replace("TOTAL_GUIDES", str(total))
                 .replace("CN_GUIDES", str(guide_counts.get("china", 0)))
                 .replace("JP_GUIDES", str(guide_counts.get("japan", 0))))
    # 장소 수도 데이터에서 읽는다 — 장소를 더해도 소개 글이 낡지 않게
    if place_counts.get("japan"):
        body_text = body_text.replace("JP_PLACES", f"{place_counts['japan']:,}")
    for token, key in (("CN_XIAN", "xian"), ("CN_SH", "sh"), ("CN_QD", "qd"), ("CN_YT", "yt")):
        if place_counts.get(key):
            body_text = body_text.replace(token, f"{place_counts[key]:,}")
    desc = (
        "필드노트(Field Note)는 중국 시안·상하이·칭다오·옌타이와 일본 가고시마의 여행·출장 정보를 현지 기준 숫자로 정리한 "
        "사이트입니다. 담긴 내용, 정보 검증 원칙, 면책, 광고·제휴, 문의 방법을 안내합니다."
    )
    body = (
        nav_block("about", f"{SITE}/apps/china/xian-shanghai/guides/")
        + '<main class="wrap">'
        + body_text
        + "</main>"
        + footer_block()
    )
    ld = [
        {
            "@context": "https://schema.org",
            "@type": "AboutPage",
            "name": "사이트 소개 — 필드노트 Field Note",
            "url": url,
            "description": desc,
            "inLanguage": "ko-KR",
            "mainEntity": {
                "@type": "Organization",
                "name": "필드노트 Field Note",
                "url": f"{SITE}/",
                "description": "중국(시안·상하이·칭다오·옌타이)과 가고시마의 여행·출장 실전 정보와 계산 도구를 제공하는 사이트.",
                "areaServed": ["Xi'an", "Shanghai", "Kagoshima"],
            },
        },
        {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "대문", "item": f"{SITE}/"},
                {"@type": "ListItem", "position": 2, "name": "사이트 소개", "item": url},
            ],
        },
    ]
    return page(
        "사이트 소개 — 필드노트 Field Note",
        clip(desc, 158),
        url,
        body,
        ld,
        og_type="website",
        image=f"{SITE}{IMG_URL}/xian-wall.jpg",
    )


def build_privacy_page() -> str:
    url = f"{SITE}/privacy/"
    desc = (
        "필드노트 개인정보처리방침 — 회원가입 없이 브라우저 저장소(localStorage)만 사용하며, "
        "Google AdSense 쿠키와 맞춤형 광고 설정, 비공개 제보 내용의 이용 목적을 안내합니다."
    )
    body = (
        nav_block("privacy", f"{SITE}/apps/china/xian-shanghai/guides/")
        + '<main class="wrap">'
        + PRIVACY_BODY
        + "</main>"
        + footer_block()
    )
    ld = [
        {
            "@context": "https://schema.org",
            "@type": "WebPage",
            "name": "개인정보처리방침 — 필드노트",
            "url": url,
            "description": desc,
            "inLanguage": "ko-KR",
            "datePublished": "2026-12-09",
            "dateModified": "2026-12-09",
        },
        {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "대문", "item": f"{SITE}/"},
                {"@type": "ListItem", "position": 2, "name": "개인정보처리방침", "item": url},
            ],
        },
    ]
    return page("개인정보처리방침 — 필드노트", clip(desc, 158), url, body, ld, og_type="website")


def build_terms_page() -> str:
    url = f"{SITE}/terms/"
    desc = (
        "필드노트 이용약관 — 정보 사이트의 성격, 요금·운영시간 등 정보의 한계와 확인 방법, "
        "콘텐츠 이용, 광고·제휴와 외부 링크, 제보와 문의 안내."
    )
    body = (
        nav_block("terms", f"{SITE}/apps/china/xian-shanghai/guides/")
        + '<main class="wrap">'
        + TERMS_BODY
        + "</main>"
        + footer_block()
    )
    ld = [
        {
            "@context": "https://schema.org",
            "@type": "WebPage",
            "name": "이용약관 — 필드노트",
            "url": url,
            "description": desc,
            "inLanguage": "ko-KR",
            "datePublished": "2026-12-20",
            "dateModified": "2026-12-20",
        },
        {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "대문", "item": f"{SITE}/"},
                {"@type": "ListItem", "position": 2, "name": "이용약관", "item": url},
            ],
        },
    ]
    return page("이용약관 — 필드노트", clip(desc, 158), url, body, ld, og_type="website")


# ---------------------------------------------------------------------------
# 사이트맵
# ---------------------------------------------------------------------------

def build_sitemap(regions: list[dict], today: str, guide_counts: dict[str, int], root: Path | None = None) -> str:
    entries: list[tuple[str, str, str, str]] = [
        (f"{SITE}/", today, "weekly", "1.0"),
        (f"{SITE}/apps/", today, "weekly", "0.8"),
        (f"{SITE}/about/", today, "monthly", "0.5"),
        (f"{SITE}/privacy/", today, "monthly", "0.4"),
        (f"{SITE}/terms/", today, "monthly", "0.4"),
    ]
    # 허브 본체는 언어당 하나 — 두 나라가 한 페이지에 있으므로 주소도 하나만 넣는다.
    entries.append((f"{SITE}/apps/global/", today, "daily", "0.9"))
    for region in regions:
        entries.append((f"{SITE}/{region['dir']}/guides/", today, "daily", "0.8"))
        for g in region["guides"]:
            entries.append((guide_url(region, g["id"]), g["date_published"], "weekly", "0.7"))

    # 영어 페이지 — en/ 아래 모든 index.html (대문·앱·허브·가이드 개별 페이지).
    # 통합으로 리다이렉트 표지판이 된 옛 허브 주소는 색인 대상에서 뺀다(중복 색인 방지).
    redirect_stubs = {"/en/apps/china/xian-shanghai", "/en/apps/japan/kagoshima"}
    en_root = (root or Path(".")) / "en"
    if en_root.is_dir():
        for page in sorted(en_root.rglob("index.html")):
            rel = "/" + page.parent.relative_to(en_root.parent).as_posix()
            if "unified-draft" in rel or rel in redirect_stubs:
                continue      # 표지판 페이지만 있는 주소는 사이트맵에 넣지 않는다
            loc = f"{SITE}{rel}/"
            hub = rel == "/en/apps/global"
            freq = "daily" if hub or rel in ("/en", "/en/apps") else "weekly"
            prio = "0.9" if rel == "/en" else ("0.8" if hub or rel == "/en/apps" else "0.7")
            entries.append((loc, today, freq, prio))

    seen = set()
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for loc, lastmod, freq, prio in entries:
        if loc in seen:
            continue
        seen.add(loc)
        lines.append(
            f"  <url><loc>{_html.escape(loc)}</loc><lastmod>{lastmod}</lastmod>"
            f"<changefreq>{freq}</changefreq><priority>{prio}</priority></url>"
        )
    lines.append("</urlset>")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# 실행
# ---------------------------------------------------------------------------

def resolve_root(arg: str | None = None) -> Path:
    here = Path(__file__).resolve()
    if arg:
        return Path(arg).resolve()
    parent = here.parent.parent
    # 워크스페이스(/workspace/scripts)에서 부르면 배포본인 repo/ 를 대상으로 삼는다
    candidate = parent / "repo"
    if (candidate / "CNAME").exists() and (
        candidate / "apps" / "china" / "xian-shanghai" / "index.html"
    ).exists():
        return candidate
    return parent


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="허브 가이드 → 개별 정적 페이지 + 가이드 목록 + 사이트맵")
    ap.add_argument("--site-root", default=None, help="사이트 루트 (기본: 저장소 루트)")
    ap.add_argument("--date", default=None, help="사이트맵 lastmod 기준일 (YYYY-MM-DD)")
    ap.add_argument("--only", default=None, help="쉼표로 지역 키만 (china,japan)")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)

    root = resolve_root(args.site_root)
    today = args.date or _dt.date.today().isoformat()
    keys = [k.strip() for k in args.only.split(",")] if args.only else None

    regions = []
    for region in REGIONS:
        if keys and region["key"] not in keys:
            # 사이트맵에는 남겨야 하므로 가이드는 읽되 쓰지 않는다
            region = dict(region)
            region["guides"] = load_guides(root, region)
            region["write"] = False
            regions.append(region)
            continue
        region = dict(region)
        region["guides"] = load_guides(root, region)
        region["write"] = True
        regions.append(region)

    written = 0
    images = load_images(root)
    for region in regions:
        if not region["write"]:
            continue
        cc = "cn" if region["key"] == "china" else "jp"
        expand = load_expand(root, cc)
        places = load_places(root, cc)
        base = root / region["dir"] / "guides"
        base.mkdir(parents=True, exist_ok=True)
        for g in region["guides"]:
            out = base / g["id"] / "index.html"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(build_guide_page(region, g, region["guides"], expand, images, places), encoding="utf-8")
            written += 1
        (base / "index.html").write_text(build_index_page(region, region["guides"]), encoding="utf-8")

        # 사라진 가이드의 옛 페이지는 지우지 않고 알리기만 한다
        keep = {g["id"] for g in region["guides"]}
        for child in sorted(p for p in base.iterdir() if p.is_dir()):
            if child.name not in keep:
                print(f"  ! 허브에 없는 옛 페이지: {child.relative_to(root)} (필요하면 직접 정리)", file=sys.stderr)

    counts = {r["key"]: len(r["guides"]) for r in regions}
    places_n = {k: len(load_places(root, cc)) for k, cc in (("china", "cn"), ("japan", "jp"))}
    # 도시별 장소 수도 함께 넘긴다 — 소개 글의 '시안 N곳'이 데이터를 따라간다
    for city in ("xian", "sh", "qd", "yt"):
        places_n[city] = sum(1 for p in load_places(root, "cn") if p.get("city") == city)
    if not keys or "china" in counts or "japan" in counts:
        (root / "about").mkdir(parents=True, exist_ok=True)
        (root / "about" / "index.html").write_text(build_about_page(counts, places_n), encoding="utf-8")
        (root / "privacy").mkdir(parents=True, exist_ok=True)
        (root / "privacy" / "index.html").write_text(build_privacy_page(), encoding="utf-8")
        (root / "terms").mkdir(parents=True, exist_ok=True)
        (root / "terms" / "index.html").write_text(build_terms_page(), encoding="utf-8")
        (root / "sitemap.xml").write_text(build_sitemap(regions, today, counts, root), encoding="utf-8")
        # 대문·앱 목록의 장소·가이드 수와 허브 링크도 같은 데이터로 맞춘다(손으로 적은 숫자 방지)
        try:
            import sync_front_pages  # 같은 scripts/ 폴더
            sync_front_pages.main([])
        except Exception as exc:  # noqa: BLE001 — 숫자 동기화가 실패해도 페이지 생성은 끝낸다
            print(f"  ! 대문 숫자 동기화 실패: {exc}", file=sys.stderr)

    if not args.quiet:
        print(f"site root: {root}")
        for r in regions:
            print(f"  {r['key']}: 가이드 {len(r['guides'])}편")
        print(f"  가이드 페이지 {written}개 · 가이드 목록 {len(regions)}개 · about/privacy/terms · sitemap.xml")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
