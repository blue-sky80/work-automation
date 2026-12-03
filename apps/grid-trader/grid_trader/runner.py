"""실시간 자동매매 러너.

브로커와 그리드 엔진을 이어 붙인다. 한 사이클마다

1. 현재가 조회(모의 브로커는 이때 지정가 주문 체결도 함께 처리)
2. 체결된 주문 반영
3. 손절·이탈 가드 확인(필요 시 전량 청산)
4. 엔진이 원하는 주문과 브로커 주문의 차이를 계산해 취소·신규 주문

기본은 ``paper``(모의) 이며, ``dry_run`` 이면 브로커에 아무 주문도 보내지 않고
"보낼 주문"만 화면에 보여 준다.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable

from .brokers.base import Broker, BrokerError
from .engine import GridEngine, Key
from .models import OrderIntent, OrderKind


@dataclass
class RunnerStats:
    cycles: int = 0
    placed: int = 0
    canceled: int = 0
    fills: int = 0
    errors: int = 0
    last_price: float = 0.0
    history: list[str] = field(default_factory=list)


class GridRunner:
    def __init__(
        self,
        engine: GridEngine,
        broker: Broker,
        symbol: str,
        poll_seconds: float = 10.0,
        dry_run: bool = False,
        logger: Callable[[str], None] = print,
    ):
        self.engine = engine
        self.broker = broker
        self.symbol = symbol
        self.poll_seconds = max(0.0, float(poll_seconds))
        self.dry_run = dry_run
        self.log = logger
        self.order_ids: dict[Key, str] = {}
        self.open_intents: dict[Key, OrderIntent] = {}
        self.stats = RunnerStats()
        self._halt_handled = False

    # ------------------------------------------------------------------ 한 사이클
    def step(self) -> dict:
        self.stats.cycles += 1
        price = self.broker.get_price(self.symbol)
        self.stats.last_price = price

        update_price = getattr(self.broker, "update_price", None)
        if callable(update_price):
            for order in update_price(self.symbol, price):
                self.log(f"[체결] {order.side} {order.quantity}주 @ {order.price:,.2f}")

        self._sync_fills()

        reason = self.engine.check_price_guards(price)
        if reason and not self._halt_handled:
            self._halt_handled = True
            self.log(f"[가드] {reason} → 전량 청산")
            self._liquidate(price)

        diff = self.engine.diff_orders(self.open_intents, price)
        if self.dry_run:
            for intent in diff.to_cancel:
                self.log(f"[취소 예정] {self._describe(intent)}")
            for intent in diff.to_place:
                self.log(f"[주문 예정] {self._describe(intent)}")
            # 드라이런에서도 사다리 상태는 유지한다(같은 주문을 반복 출력하지 않도록).
            for intent in diff.to_cancel:
                self.open_intents.pop(intent.key, None)
            for intent in diff.to_place:
                self.open_intents[intent.key] = intent
        else:
            for intent in diff.to_cancel:
                self._cancel(intent)
            for intent in diff.to_place:
                self._place(intent)

        snapshot = self.engine.snapshot(price)
        self.log(
            f"[상태] 현재가 {price:,.2f} | 평가 {snapshot['equity']:,.0f} | "
            f"현금 {snapshot['cash']:,.0f} | 보유 {snapshot['quantity']}주 | "
            f"미체결 {len(self.order_ids)}건 | 실현손익 {snapshot['realized_pnl']:+,.0f}"
        )
        return snapshot

    def run(self, cycles: int | None = None) -> RunnerStats:
        """``cycles`` 번 반복한다. None 이면 무한(중단은 Ctrl+C)."""
        done = 0
        try:
            while cycles is None or done < cycles:
                self.step()
                done += 1
                if cycles is not None and done >= cycles:
                    break
                time.sleep(self.poll_seconds)
        except KeyboardInterrupt:
            self.log("사용자 중단(Ctrl+C). 미체결 주문은 --cancel-all 로 정리할 수 있습니다.")
        except BrokerError as error:
            self.stats.errors += 1
            self.log(f"[오류] {error}")
        return self.stats

    def cancel_all(self) -> int:
        """미체결 주문을 모두 취소한다."""
        count = 0
        for key in list(self.order_ids):
            intent = self.open_intents.get(key)
            if intent is not None and self._cancel(intent):
                count += 1
        return count

    # ------------------------------------------------------------------ 내부
    def _sync_fills(self) -> None:
        for key, order_id in list(self.order_ids.items()):
            try:
                order = self.broker.get_order(order_id)
            except BrokerError as error:
                self.stats.errors += 1
                self.log(f"[조회실패] 주문 {order_id} → {error}")
                continue
            intent = self.open_intents.get(key)
            if order.status == "filled":
                fill_price = order.average_fill_price or (intent.price if intent else self.stats.last_price)
                quantity = order.filled_quantity or (intent.quantity if intent else None)
                fill = self.engine.apply_fill(key, fill_price, quantity)
                self.order_ids.pop(key, None)
                self.open_intents.pop(key, None)
                if fill is not None:
                    self.stats.fills += 1
                    self.log(
                        f"[체결반영] {fill.kind.value} 레벨{fill.level_index} "
                        f"{fill.quantity}주 @ {fill.price:,.2f} (손익 {fill.realized_pnl:+,.0f})"
                    )
            elif order.status in ("canceled", "rejected"):
                self.order_ids.pop(key, None)
                self.open_intents.pop(key, None)
                if order.status == "rejected":
                    self.log(f"[거절] {order.message}")

    def _place(self, intent: OrderIntent) -> None:
        try:
            order = self.broker.place_order(self.symbol, intent.kind.value, intent.quantity, intent.price)
        except BrokerError as error:
            self.stats.errors += 1
            self.log(f"[주문실패] {self._describe(intent)} → {error}")
            return
        if order.status == "rejected":
            self.stats.errors += 1
            self.log(f"[거절] {self._describe(intent)} → {order.message}")
            return
        self.order_ids[intent.key] = order.order_id
        self.open_intents[intent.key] = intent
        self.stats.placed += 1
        self.log(f"[주문] {self._describe(intent)} (id={order.order_id})")

    def _cancel(self, intent: OrderIntent) -> bool:
        order_id = self.order_ids.pop(intent.key, None)
        self.open_intents.pop(intent.key, None)
        if not order_id:
            return False
        try:
            self.broker.cancel_order(order_id)
        except BrokerError as error:
            self.stats.errors += 1
            self.log(f"[취소실패] {self._describe(intent)} → {error}")
            return False
        self.stats.canceled += 1
        self.log(f"[취소] {self._describe(intent)}")
        return True

    def _liquidate(self, price: float) -> None:
        self.cancel_all()
        quantity = self.engine.quantity
        if quantity > 0 and not self.dry_run:
            try:
                self.broker.place_order(self.symbol, OrderKind.SELL.value, quantity, None)
            except BrokerError as error:
                self.stats.errors += 1
                self.log(f"[청산실패] {error}")
                return
        fills = self.engine.force_exit(price)
        self.stats.fills += len(fills)
        for fill in fills:
            self.log(f"[청산] {fill.quantity}주 @ {fill.price:,.2f} (손익 {fill.realized_pnl:+,.0f})")

    def _describe(self, intent: OrderIntent) -> str:
        return (
            f"{'매수' if intent.kind == OrderKind.BUY else '매도'} "
            f"레벨{intent.level_index} {intent.quantity}주 @ {intent.price:,.2f}"
        )
