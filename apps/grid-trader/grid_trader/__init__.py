"""그리드 매매(Grid Trading) 전략·백테스트·모의매매 패키지.

구성:
    gap       자동 그리드 갭(간격) 계산기
    engine    그리드 주문 사다리 상태 머신
    backtest  OHLCV 기반 백테스트 엔진
    brokers   PaperBroker(모의) / KISBroker(한국투자증권 Open API)
    runner    실시간 자동매매 러너
    cli       ``python -m grid_trader`` 명령줄 도구
"""

from .backtest import BacktestResult, run_backtest
from .engine import GridConfig, GridEngine
from .gap import GridPlan, calculate_atr, calculate_grid, grid_from_atr

__all__ = [
    "BacktestResult",
    "GridConfig",
    "GridEngine",
    "GridPlan",
    "calculate_atr",
    "calculate_grid",
    "grid_from_atr",
    "run_backtest",
]

__version__ = "1.0.0"
