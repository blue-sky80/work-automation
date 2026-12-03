"""PaperBroker — API 키 없이 로컬에서 도는 모의 브로커.

지정가는 현재가가 주문가를 통과할 때 체결되고, 시장가는 즉시 체결된다.
실제 증권사 API 를 부르지 않으므로 안전하게 전략·주문 흐름을 검증할 수 있다.
"""

from __future__ import annotations

from datetime import datetime
from typing import Mapping

from .base import Broker, BrokerOrder, BrokerError


class PaperBroker(Broker):
    name = "paper"

    def __init__(
        self,
        cash: float = 10_000_000.0,
        prices: Mapping[str, float] | None = None,
        fee_rate: float = 0.00015,
        tax_rate: float = 0.0,
    ):
        if cash <= 0:
            raise ValueError("모의 자금은 0보다 커야 합니다.")
        self._cash = float(cash)
        self._initial_cash = float(cash)
        self._prices: dict[str, float] = {symbol: float(price) for symbol, price in (prices or {}).items()}
        self._positions: dict[str, int] = {}
        self._orders: dict[str, BrokerOrder] = {}
        self._sequence = 0
        self.fee_rate = fee_rate
        self.tax_rate = tax_rate
        self.fills: list[dict] = []

    # ------------------------------------------------------------------ 모드
    @property
    def mode(self) -> str:
        return "paper"

    @property
    def cash(self) -> float:
        return self._cash

    @property
    def positions(self) -> dict[str, int]:
        return dict(self._positions)

    # ------------------------------------------------------------------ 가격
    def set_price(self, symbol: str, price: float) -> None:
        if price <= 0:
            raise ValueError("가격은 0보다 커야 합니다.")
        self._prices[symbol] = float(price)

    def get_price(self, symbol: str) -> float:
        if symbol not in self._prices:
            raise BrokerError(f"{symbol} 의 모의 현재가가 없습니다. set_price() 로 먼저 지정하세요.")
        return self._prices[symbol]

    def update_price(self, symbol: str, price: float) -> list[BrokerOrder]:
        """가격을 갱신하고, 통과한 지정가 주문을 체결한다."""
        self.set_price(symbol, price)
        filled: list[BrokerOrder] = []
        for order in list(self._orders.values()):
            if order.status != "open" or order.symbol != symbol:
                continue
            if order.price is None:
                continue
            crossed = (
                price <= order.price if order.side == "buy" else price >= order.price
            )
            if crossed:
                self._fill(order, order.price)
                filled.append(order)
        return filled

    # ------------------------------------------------------------------ 주문
    def place_order(
        self, symbol: str, side: str, quantity: int, price: float | None = None
    ) -> BrokerOrder:
        if side not in ("buy", "sell"):
            raise BrokerError(f"주문 방향이 올바르지 않습니다: {side}")
        quantity = int(quantity)
        if quantity <= 0:
            raise BrokerError("주문 수량은 1 이상이어야 합니다.")
        if symbol not in self._prices:
            raise BrokerError(f"{symbol} 의 모의 현재가가 없습니다.")

        self._sequence += 1
        order = BrokerOrder(
            order_id=f"PAPER-{self._sequence:06d}",
            symbol=symbol,
            side=side,
            quantity=quantity,
            price=None if price is None else float(price),
            created_at=datetime.now(),
        )
        self._orders[order.order_id] = order

        if price is None:
            self._fill(order, self._prices[symbol])
        else:
            market = self._prices[symbol]
            crossed = market <= order.price if side == "buy" else market >= order.price
            if crossed:
                self._fill(order, order.price)
        return order

    def cancel_order(self, order_id: str) -> BrokerOrder:
        order = self._orders.get(order_id)
        if order is None:
            raise BrokerError(f"주문을 찾을 수 없습니다: {order_id}")
        if order.status == "open":
            order.status = "canceled"
            order.message = "사용자 취소"
        return order

    def get_order(self, order_id: str) -> BrokerOrder:
        order = self._orders.get(order_id)
        if order is None:
            raise BrokerError(f"주문을 찾을 수 없습니다: {order_id}")
        return order

    # ------------------------------------------------------------------ 잔고
    def get_balance(self) -> dict:
        equity = self._cash
        for symbol, quantity in self._positions.items():
            equity += quantity * self._prices.get(symbol, 0.0)
        return {
            "cash": round(self._cash, 4),
            "initial_cash": self._initial_cash,
            "positions": dict(self._positions),
            "equity": round(equity, 4),
            "profit_pct": round((equity / self._initial_cash - 1.0) * 100.0, 4),
        }

    # ------------------------------------------------------------------ 내부
    def _fill(self, order: BrokerOrder, price: float) -> None:
        gross = price * order.quantity
        fee = gross * self.fee_rate
        if order.side == "buy":
            if gross + fee > self._cash + 1e-6:
                order.status = "rejected"
                order.message = "예수금 부족"
                return
            self._cash -= gross + fee
            self._positions[order.symbol] = self._positions.get(order.symbol, 0) + order.quantity
        else:
            held = self._positions.get(order.symbol, 0)
            if held < order.quantity:
                order.status = "rejected"
                order.message = "보유 수량 부족"
                return
            tax = gross * self.tax_rate
            self._cash += gross - fee - tax
            remaining = held - order.quantity
            if remaining:
                self._positions[order.symbol] = remaining
            else:
                self._positions.pop(order.symbol, None)

        order.status = "filled"
        order.filled_quantity = order.quantity
        order.average_fill_price = price
        order.message = "모의 체결"
        self.fills.append(
            {
                "order_id": order.order_id,
                "symbol": order.symbol,
                "side": order.side,
                "price": price,
                "quantity": order.quantity,
                "fee": round(fee, 4),
                "at": datetime.now().isoformat(timespec="seconds"),
            }
        )

    def open_orders(self) -> list[BrokerOrder]:
        return [order for order in self._orders.values() if order.status == "open"]
