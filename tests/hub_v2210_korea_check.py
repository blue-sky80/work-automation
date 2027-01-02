#!/usr/bin/env python3
"""v2.21.0 한국 통합 등록 검사 — v2.22.0 확장(242곳) 기준으로 갱신.

v2.22.0에서 한국(KR) 장소가 92곳 → 242곳(숙소 177 · 명소·티켓 65)으로 늘어
기대 수량을 v2.22.0 검사(hub_v2220_korea_check.py)와 같은 기준으로 올렸습니다.
실제 검사는 hub_v2220_korea_check.py 가 수행합니다.
"""
import runpy
from pathlib import Path

if __name__ == "__main__":
    runpy.run_path(str(Path(__file__).with_name("hub_v2220_korea_check.py")), run_name="__main__")
