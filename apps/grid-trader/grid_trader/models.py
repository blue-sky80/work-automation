"""그리드 매매에서 공통으로 쓰는 데이터 구조."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class OrderKind(str, Enum):
    """주문 방향."""

    BUY = "buy"
    SELL = "sell"


@dataclass(frozen=True)
class Candle:
    """OHLCV 한 봉(일봉·분봉 등)."""

    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0

    def __post_init__(self) -> None:  # pragma: no cover - 방어적 검증
        if self.high < self.low:
            raise ValueError(f"high({self.high})가 low({self.low})보다 작습니다.")
        for name in ("open", "high", "low", "close"):
            if getattr(self, name) <= 0:
                raise ValueError(f"{name} 가격은 0보다 커야 합니다: {getattr(self, name)}")
        if self.volume < 0:
            raise ValueError("volume 은 0 이상이어야 합니다.")


@dataclass(frozen=True)
class GridPlan:
    """자동 갭 계산 결과(가격 레벨 사다리).

    levels 는 오름차순이다. levels[0] 이 하단, levels[-1] 이 상단이다.
    gap 은 칸(레벨과 레벨 사이)의 절대 간격, gap_pct 는 칸당 비율(%)이다.
    등비(percent) 모드에서 gap 은 평균 간격을 뜻한다.
    """

    mode: str
    lower: float
    upper: float
    steps: int
    levels: tuple[float, ...]
    gap: float
    gap_pct: float

    @property
    def count(self) -> int:
        """레벨 개수."""
        return len(self.levels)

    def nearest_index(self, price: float) -> int:
        """현재가와 가장 가까운 레벨의 인덱스."""
        best = 0
        best_distance = abs(self.levels[0] - price)
        for index, level in enumerate(self.levels):
            distance = abs(level - price)
            if distance < best_distance:
                best, best_distance = index, distance
        return best

    def as_dict(self) -> dict:
        return {
            "mode": self.mode,
            "lower": self.lower,
            "upper": self.upper,
            "steps": self.steps,
            "gap": self.gap,
            "gap_pct": self.gap_pct,
            "levels": list(self.levels),
        }


@dataclass(frozen=True)
class OrderIntent:
    """그리드가 원하는 주문 한 건(브로커에 보내기 전 의도)."""

    kind: OrderKind
    level_index: int
    price: float
    quantity: int

    @property
    def key(self) -> tuple[OrderKind, int]:
        return (self.kind, self.level_index)

    def as_dict(self) -> dict:
        return {
            "kind": self.kind.value,
            "level_index": self.level_index,
            "price": self.price,
            "quantity": self.quantity,
        }


@dataclass
class Lot:
    """한 레벨에서 매수해 보유 중인 물량(익절 대상)."""

    quantity: int
    buy_price: float
    buy_level: int


@dataclass(frozen=True)
class GridFill:
    """체결 한 건."""

    timestamp: datetime | None
    kind: OrderKind
    level_index: int
    price: float
    quantity: int
    fee: float
    tax: float
    realized_pnl: float
