#!/usr/bin/env python3
"""Airalo eSIM affiliate card — one source for the hub (tab 02) and the guide pages.

The links, the wording and the list of guides that carry the card live in
assets/hub/src/esim_aff.json; the hub data build and both guide builders read it
through here, so a changed link or a new code is edited in one place.

    from esim_aff import card
    html = card("cn", "ko", gid="g-esim")     # "" when this guide is not listed
    html = card("jp", "en")                    # the card without a guide filter

Display-advertising rules: the card always carries the AD badge, the affiliate
disclosure next to the link, and rel="noopener sponsored" on every link.
"""
from __future__ import annotations

import html
import json
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "assets" / "hub" / "src" / "esim_aff.json"

NOTE = {
    "ko": "이 링크를 통해 예약하시면 운영자에게 소정의 제휴 수수료가 지급됩니다. (구매자 추가 부담·가격 차이 없음)",
    "en": "If you book through this link, the operator receives a small affiliate commission. "
          "You pay no extra — the price is the same.",
}
ARIA = {"ko": "광고 · 에어알로 eSIM", "en": "Ad · Airalo eSIM"}


def config() -> dict:
    return json.loads(SRC.read_text(encoding="utf-8"))


def card(country: str, lang: str, gid: str | None = None) -> str:
    """The one-row eSIM card for a country ("cn"/"jp") and language ("ko"/"en")."""
    cfg = config()
    if gid is not None and gid not in (cfg["guides"].get(country) or []):
        return ""
    link = cfg["countries"][country]
    text = cfg["text"][lang]
    t = text[country]
    e = html.escape
    note = (f'<p class="esim-note">{e(NOTE[lang])} '
            f'<a href="{e(link["promo"])}" target="_blank" rel="noopener sponsored">'
            f'{e(t["promo"])} ↗</a></p>')
    return (
        f'<aside class="esim-ad" aria-label="{e(ARIA[lang])}">'
        f'<div class="esim-in"><span class="esim-bd">AD</span>'
        f'<span class="esim-tx"><b>{e(t["title"])}</b>'
        f'<small>{e(t["sub"])} · {e(text["code"] + " " + cfg["code"])}</small></span>'
        f'<a class="esim-cta" href="{e(link["u"])}" target="_blank" rel="noopener sponsored">'
        f'{e(t["cta"])} ↗</a></div>'
        f'{note}</aside>'
    )


CSS = """
/* eSIM 제휴 카드 — 허브 02 탭과 가이드 본문이 같은 모양을 쓴다 (AD 배지 + 고지 + 할인 코드) */
.esim-ad{margin:14px 0 16px}
.esim-in{display:flex;align-items:center;gap:9px;padding:10px 11px;border:1px solid var(--line);
  border-radius:12px;background:var(--card)}
.esim-bd{flex:none;font-family:var(--mono);font-size:9px;font-weight:700;letter-spacing:.04em;
  border:1px solid var(--line);border-radius:4px;padding:0 4px;color:var(--muted);background:var(--card2)}
.esim-tx{flex:1 1 auto;min-width:0}
.esim-tx b{display:block;font-size:12.8px;line-height:1.4;color:var(--ink)}
.esim-tx small{display:block;margin-top:1px;font-size:10.8px;line-height:1.45;color:var(--muted)}
.esim-cta{flex:none;white-space:nowrap;font-size:11.8px;font-weight:700;color:var(--red2);
  border:1px solid var(--line);border-radius:999px;padding:5px 10px;background:var(--card2)}
.esim-cta:hover{border-color:var(--red);text-decoration:none}
.esim-note{margin:5px 2px 0;font-size:10.3px;line-height:1.5;color:var(--muted)}
.esim-note a{font-weight:700}
@media(max-width:420px){
  .esim-in{flex-wrap:wrap;gap:7px}
  .esim-tx{flex:1 1 calc(100% - 54px)}
  .esim-cta{flex:1 1 100%;text-align:center}
}
"""
