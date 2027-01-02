#!/usr/bin/env python3
"""v2.22.0 한국 확장 검사 — v2.23.0(서울 25개 구 전수, 371곳) 기준으로 갱신.

v2.23.0에서 한국(KR) 장소가 242곳 → 371곳(서울 25개 자치구 전수 · 숙소 278 · 명소 93)으로 늘고
공개 문구 정리·모바일 카드 레이아웃 수정이 들어가, 기대 수량을 v2.23.0 검사(hub_v2230_korea_check.py)와
같은 기준으로 올렸습니다. 실제 검사는 hub_v2230_korea_check.py 가 수행합니다.
"""
import runpy
from pathlib import Path

if __name__ == "__main__":
    runpy.run_path(str(Path(__file__).with_name("hub_v2230_korea_check.py")), run_name="__main__")
