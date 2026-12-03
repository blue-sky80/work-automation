"""브로커 공통 인터페이스."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime


class BrokerError(RuntimeError):
    """브로커 호출 실패."""


class BrokerAuthError(BrokerError):
    """인증(토큰·키) 실패."""


@dataclass
class BrokerOrder:
    """브로커가 돌려주는 주문 상태."""

    order_id: str
    symbol: str
    side: str                     # "buy" | "sell"
    quantity: int
    price: float | None = None    # None 이면 시장가
    filled_quantity: int = 0
    average_fill_price: float = 0.0
    status: str = "open"          # open | filled | canceled | rejected
    message: str = ""
    created_at: datetime | None = None
    raw: dict = field(default_factory=dict)

    @property
    def is_filled(self) -> bool:
        return self.status == "filled"

    @property
    def is_closed(self) -> bool:
        return self.status in ("filled", "canceled", "rejected")


class Broker(ABC):
    """주문·조회 인터페이스."""

    name = "base"

    @property
    @abstractmethod
    def mode(self) -> str:
        """``paper`` 또는 ``live``."""

    @abstractmethod
    def get_price(self, symbol: str) -> float:
        """현재가 조회."""

    @abstractmethod
    def place_order(
        self, symbol: str, side: str, quantity: int, price: float | None = None
    ) -> BrokerOrder:
        """주문 제출. ``price`` 가 None 이면 시장가."""

    @abstractmethod
    def cancel_order(self, order_id: str) -> BrokerOrder:
        """미체결 주문 취소."""

    @abstractmethod
    def get_order(self, order_id: str) -> BrokerOrder:
        """주문 상태 조회."""

    @abstractmethod
    def get_balance(self) -> dict:
        """예수금·보유 종목 조회."""
