"""샘플 OHLCV CSV 생성 스크립트.

실제 종목 데이터가 아니라 재현 가능한 랜덤워크(시드 고정)입니다.
백테스트·자동 갭 기능을 바로 실행해 보기 위한 예제입니다.

    python apps/grid-trader/scripts/make_sample_data.py
"""

from __future__ import annotations

import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP_DIR))

from grid_trader.data import save_candles, synthetic_candles  # noqa: E402


def main() -> int:
    candles = synthetic_candles(
        days=250,
        start_price=74_000.0,
        volatility=0.018,
        drift=-0.0004,   # 완만한 하락 후 반등이 섞이도록
        seed=2026,
    )
    target = APP_DIR / "data" / "sample_ohlcv.csv"
    save_candles(candles, target)
    print(f"저장 완료: {target} ({len(candles)}봉)")
    print(f"가격 범위: {min(c.low for c in candles):,.2f} ~ {max(c.high for c in candles):,.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
