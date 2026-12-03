"""그리드 주문 사다리 상태 머신.

브로커와 무관하게 "지금 어떤 주문이 떠 있어야 하는가"를 계산하고,
체결을 반영해 현금·보유량·실현 손익을 관리한다. 백테스트와
실시간 러너가 같은 엔진을 쓴다.

동작 규칙
---------
* 현재가 아래 레벨마다 매수 지정가 1건(레벨당 1건, 중복 금지).
* 매수 체결 → 한 칸 위 레벨에 익절 매도 1건.
* 매도 체결 → 다시 그 매수 레벨에 매수 1건.
* 현금이 모자라면 현재가에 가까운(높은) 레벨부터 배치.
* 손절가 이탈 시 전량 청산 후 정지, 상·하단 이탈 가드 옵션 제공.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Mapping

from .models import GridFill, Lot, OrderIntent, OrderKind

Key = tuple[OrderKind, int]
EPS = 1e-9


@dataclass
class GridConfig:
    """그리드 운용 설정."""

    levels: tuple[float, ...]
    quantity_per_grid: int = 0       # 칸당 고정 수량(주). 0이면 amount_per_grid 사용
    amount_per_grid: float = 0.0     # 칸당 매수 금액(원). 수량은 가격으로 나눠 계산
    fee_rate: float = 0.00015        # 수수료율(0.015%)
    tax_rate: float = 0.0            # 매도 거래세율(예: 0.0018)
    stop_loss_price: float | None = None
    max_open_buys: int | None = None
    halt_on_breach: bool = False     # 상·하단 이탈 시 신규 주문 전면 중단
    allow_fractional: bool = False   # 소수점 수량 허용(해외주식·코인)

    def __post_init__(self) -> None:
        levels = tuple(sorted(float(value) for value in self.levels))
        if len(levels) < 2:
            raise ValueError("레벨은 최소 2개가 필요합니다.")
        if any(level <= 0 for level in levels):
            raise ValueError("레벨 가격은 0보다 커야 합니다.")
        if len(set(levels)) != len(levels):
            raise ValueError("레벨 가격에 중복이 있습니다.")
        self.levels = levels
        if self.quantity_per_grid <= 0 and self.amount_per_grid <= 0:
            raise ValueError("quantity_per_grid 또는 amount_per_grid 중 하나는 0보다 커야 합니다.")
        if self.fee_rate < 0 or self.tax_rate < 0:
            raise ValueError("수수료율·세율은 0 이상이어야 합니다.")
        if self.max_open_buys is not None and self.max_open_buys < 1:
            raise ValueError("max_open_buys 는 1 이상이어야 합니다.")


@dataclass
class OrderDiff:
    """브로커 주문 상태를 어떻게 바꿀지."""

    to_place: list[OrderIntent] = field(default_factory=list)
    to_cancel: list[OrderIntent] = field(default_factory=list)

    def __bool__(self) -> bool:
        return bool(self.to_place or self.to_cancel)


class GridEngine:
    """그리드 사다리 상태 머신."""

    def __init__(self, config: GridConfig, initial_cash: float):
        if initial_cash <= 0:
            raise ValueError("초기 자금은 0보다 커야 합니다.")
        self.config = config
        self.levels = tuple(config.levels)
        self.initial_cash = float(initial_cash)
        self.cash = float(initial_cash)
        self.lots: dict[int, Lot] = {}
        self.fills: list[GridFill] = []
        self.realized_pnl = 0.0
        self.fees_paid = 0.0
        self.taxes_paid = 0.0
        self.halted = False
        self.halt_reason = ""

    # ------------------------------------------------------------------ 상태
    @property
    def quantity(self) -> int:
        return sum(lot.quantity for lot in self.lots.values())

    @property
    def average_entry_price(self) -> float:
        quantity = self.quantity
        if quantity <= 0:
            return 0.0
        return sum(lot.quantity * lot.buy_price for lot in self.lots.values()) / quantity

    def equity(self, price: float) -> float:
        return self.cash + self.quantity * price

    def unrealized_pnl(self, price: float) -> float:
        return sum(
            (price - lot.buy_price) * lot.quantity - lot.buy_price * lot.quantity * self.config.fee_rate
            for lot in self.lots.values()
        )

    def qty_for_level(self, price: float) -> int:
        """레벨 하나에서 매수할 수량."""
        if self.config.quantity_per_grid > 0:
            return int(self.config.quantity_per_grid)
        if self.config.amount_per_grid > 0:
            raw = self.config.amount_per_grid / price
            if self.config.allow_fractional:
                return round(raw, 8)  # type: ignore[return-value]
            return max(1, int(raw))
        raise ValueError("매수 수량을 정할 수 없습니다.")  # pragma: no cover - config 검증됨

    # ------------------------------------------------------------------ 가드
    def check_price_guards(self, price: float) -> str | None:
        """손절·이탈 가드를 확인한다. 정지되었으면 사유 문자열을 돌려준다."""
        if self.halted:
            return self.halt_reason
        stop_loss = self.config.stop_loss_price
        if stop_loss is not None and price <= stop_loss:
            self.halted = True
            self.halt_reason = f"손절가 이탈(현재가 {price:,.4f} ≤ 손절가 {stop_loss:,.4f})"
            return self.halt_reason
        if self.config.halt_on_breach:
            if price < self.levels[0] - EPS:
                self.halted = True
                self.halt_reason = f"그리드 하단 이탈(현재가 {price:,.4f} < 하단 {self.levels[0]:,.4f})"
                return self.halt_reason
            if price > self.levels[-1] + EPS:
                self.halted = True
                self.halt_reason = f"그리드 상단 이탈(현재가 {price:,.4f} > 상단 {self.levels[-1]:,.4f})"
                return self.halt_reason
        return None

    # ------------------------------------------------------------------ 주문
    def desired_orders(
        self, open_orders: Mapping[Key, OrderIntent], price: float
    ) -> dict[Key, OrderIntent]:
        """현재가 기준으로 떠 있어야 할 주문 전체."""
        desired: dict[Key, OrderIntent] = {}
        if self.halted:
            return desired

        # 1) 보유 물량의 익절 매도: 매수 레벨 바로 위
        for buy_level, lot in self.lots.items():
            sell_level = buy_level + 1
            if sell_level < len(self.levels) and lot.quantity > 0:
                intent = OrderIntent(
                    OrderKind.SELL, sell_level, self.levels[sell_level], lot.quantity
                )
                desired[intent.key] = intent

        # 2) 현재가 아래 레벨의 매수
        open_buys = [intent for key, intent in open_orders.items() if key[0] == OrderKind.BUY]
        reserved_cash = sum(
            intent.price * intent.quantity * (1.0 + self.config.fee_rate) for intent in open_buys
        )
        available = self.cash - reserved_cash
        open_buy_count = len(open_buys)
        added = 0

        # 최상단 레벨은 위에 익절할 칸이 없으므로 매수하지 않는다.
        for index in range(len(self.levels) - 2, -1, -1):  # 가까운(높은) 레벨 먼저
            level = self.levels[index]
            if level >= price - EPS:
                continue
            if index in self.lots:
                continue
            key: Key = (OrderKind.BUY, index)
            if key in open_orders:
                desired[key] = open_orders[key]  # 이미 떠 있는 주문은 그대로 유지
                continue
            if key in desired:
                continue
            if (
                self.config.max_open_buys is not None
                and open_buy_count + added >= self.config.max_open_buys
            ):
                break
            quantity = self.qty_for_level(level)
            if quantity <= 0:
                continue
            cost = level * quantity * (1.0 + self.config.fee_rate)
            if cost > available + EPS:
                continue  # 이 레벨은 현금 부족 → 더 아래 레벨도 어차피 부족
            available -= cost
            added += 1
            intent = OrderIntent(OrderKind.BUY, index, level, quantity)
            desired[key] = intent

        return desired

    def diff_orders(
        self, open_orders: Mapping[Key, OrderIntent], price: float
    ) -> OrderDiff:
        """지금 주문 상태와 원하는 상태의 차이."""
        desired = self.desired_orders(open_orders, price)
        to_place = [intent for key, intent in desired.items() if key not in open_orders]
        to_cancel = [intent for key, intent in open_orders.items() if key not in desired]
        to_place.sort(key=lambda intent: intent.price)
        to_cancel.sort(key=lambda intent: intent.price)
        return OrderDiff(to_place=to_place, to_cancel=to_cancel)

    # ------------------------------------------------------------------ 체결
    def apply_fill(
        self,
        key: Key,
        price: float,
        quantity: int | float | None = None,
        timestamp: datetime | None = None,
    ) -> GridFill | None:
        """체결을 반영한다. 체결할 수 없으면 ``None``."""
        kind, index = key
        if price <= 0:
            raise ValueError("체결 가격은 0보다 커야 합니다.")
        if kind == OrderKind.BUY:
            return self._apply_buy(index, price, quantity, timestamp)
        return self._apply_sell(index, price, quantity, timestamp)

    def _apply_buy(
        self,
        index: int,
        price: float,
        quantity: int | float | None,
        timestamp: datetime | None,
    ) -> GridFill | None:
        if self.halted:
            return None
        requested = int(quantity) if quantity is not None else int(self.qty_for_level(price))
        if requested <= 0:
            return None
        affordable = int(self.cash / (price * (1.0 + self.config.fee_rate)))
        amount = min(requested, affordable)
        if amount <= 0:
            return None

        gross = price * amount
        fee = gross * self.config.fee_rate
        self.cash -= gross + fee
        self.fees_paid += fee

        existing = self.lots.get(index)
        if existing is None:
            self.lots[index] = Lot(quantity=amount, buy_price=price, buy_level=index)
        else:  # 같은 레벨 추가 체결(부분 체결 등) → 평균 단가로 합산
            total = existing.quantity + amount
            average = (existing.buy_price * existing.quantity + price * amount) / total
            self.lots[index] = Lot(quantity=total, buy_price=average, buy_level=index)

        fill = GridFill(
            timestamp=timestamp,
            kind=OrderKind.BUY,
            level_index=index,
            price=price,
            quantity=amount,
            fee=fee,
            tax=0.0,
            realized_pnl=0.0,
        )
        self.fills.append(fill)
        return fill

    def _apply_sell(
        self,
        sell_index: int,
        price: float,
        quantity: int | float | None,
        timestamp: datetime | None,
    ) -> GridFill | None:
        lot = self.lots.get(sell_index - 1)
        if lot is None or lot.quantity <= 0:
            return None

        requested = int(quantity) if quantity is not None else lot.quantity
        amount = min(max(requested, 0), lot.quantity)
        if amount <= 0:
            return None

        gross = price * amount
        fee = gross * self.config.fee_rate
        tax = gross * self.config.tax_rate
        buy_fee = lot.buy_price * amount * self.config.fee_rate
        realized = (price - lot.buy_price) * amount - fee - tax - buy_fee

        self.cash += gross - fee - tax
        self.fees_paid += fee
        self.taxes_paid += tax
        self.realized_pnl += realized

        lot.quantity -= amount
        if lot.quantity <= 0:
            del self.lots[sell_index - 1]

        fill = GridFill(
            timestamp=timestamp,
            kind=OrderKind.SELL,
            level_index=sell_index,
            price=price,
            quantity=amount,
            fee=fee,
            tax=tax,
            realized_pnl=realized,
        )
        self.fills.append(fill)
        return fill

    def force_exit(
        self, price: float, timestamp: datetime | None = None
    ) -> list[GridFill]:
        """보유 전량을 ``price`` 에 청산하고 정지한다(손절·수동 종료)."""
        if not self.halted:
            self.halted = True
            self.halt_reason = self.halt_reason or "강제 청산"
        fills: list[GridFill] = []
        for buy_level in sorted(self.lots):
            lot = self.lots.get(buy_level)
            if not lot or lot.quantity <= 0:
                continue
            fill = self._apply_sell(buy_level + 1, price, lot.quantity, timestamp)
            if fill is not None:
                fills.append(fill)
        self.lots.clear()
        return fills

    # ------------------------------------------------------------------ 요약
    def snapshot(self, price: float) -> dict:
        return {
            "cash": round(self.cash, 4),
            "quantity": self.quantity,
            "average_entry_price": round(self.average_entry_price, 4),
            "equity": round(self.equity(price), 4),
            "realized_pnl": round(self.realized_pnl, 4),
            "unrealized_pnl": round(self.unrealized_pnl(price), 4),
            "fees_paid": round(self.fees_paid, 4),
            "taxes_paid": round(self.taxes_paid, 4),
            "halted": self.halted,
            "halt_reason": self.halt_reason,
            "open_lots": len(self.lots),
        }
