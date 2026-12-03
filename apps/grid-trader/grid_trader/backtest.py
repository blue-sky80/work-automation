"""OHLCV 기반 그리드 매매 백테스트 엔진."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Sequence

from .engine import GridConfig, GridEngine, Key
from .models import Candle, GridFill, GridPlan, OrderIntent, OrderKind

EPS = 1e-9


@dataclass
class BacktestResult:
    """백테스트 결과 요약."""

    initial_cash: float
    final_equity: float
    total_return_pct: float
    realized_pnl: float
    unrealized_pnl: float
    max_drawdown_pct: float
    buy_fills: int
    sell_fills: int
    win_rate_pct: float
    average_profit_per_sell: float
    fees_paid: float
    taxes_paid: float
    halted: bool
    halt_reason: str
    plan: GridPlan
    config: GridConfig
    fills: list[GridFill] = field(default_factory=list)
    equity_curve: list[tuple[datetime, float]] = field(default_factory=list)
    last_price: float = 0.0

    @property
    def total_fills(self) -> int:
        return len(self.fills)

    def closed_trades(self) -> list[GridFill]:
        return [fill for fill in self.fills if fill.kind == OrderKind.SELL]

    def as_dict(self) -> dict:
        return {
            "initial_cash": round(self.initial_cash, 4),
            "final_equity": round(self.final_equity, 4),
            "total_return_pct": round(self.total_return_pct, 4),
            "realized_pnl": round(self.realized_pnl, 4),
            "unrealized_pnl": round(self.unrealized_pnl, 4),
            "max_drawdown_pct": round(self.max_drawdown_pct, 4),
            "buy_fills": self.buy_fills,
            "sell_fills": self.sell_fills,
            "total_fills": self.total_fills,
            "win_rate_pct": round(self.win_rate_pct, 2),
            "average_profit_per_sell": round(self.average_profit_per_sell, 4),
            "fees_paid": round(self.fees_paid, 4),
            "taxes_paid": round(self.taxes_paid, 4),
            "halted": self.halted,
            "halt_reason": self.halt_reason,
            "last_price": round(self.last_price, 4),
        }

    def summary_text(self, max_trades: int = 10) -> str:
        """사람이 읽는 리포트."""
        lines = [
            "=" * 62,
            " 그리드 매매 백테스트 결과",
            "=" * 62,
            f"그리드 방식   : {self.plan.mode}  "
            f"({self.plan.lower:,.2f} ~ {self.plan.upper:,.2f}, {self.plan.steps}칸)",
            f"초기 자금     : {self.initial_cash:,.0f}",
            f"최종 평가금액 : {self.final_equity:,.0f}",
            f"총 수익률     : {self.total_return_pct:+.2f}%",
            f"실현 손익     : {self.realized_pnl:+,.0f}",
            f"미실현 손익   : {self.unrealized_pnl:+,.0f}",
            f"최대 낙폭(MDD): {self.max_drawdown_pct:.2f}%",
            f"체결 횟수     : 총 {self.total_fills}회 "
            f"(매수 {self.buy_fills} / 매도 {self.sell_fills})",
            f"매도 승률     : {self.win_rate_pct:.1f}% "
            f"(건당 평균 {self.average_profit_per_sell:+,.0f})",
            f"수수료/세금   : {self.fees_paid:,.0f} / {self.taxes_paid:,.0f}",
        ]
        if self.halted:
            lines.append(f"중단 사유     : {self.halt_reason}")
        lines.append(f"마지막 종가   : {self.last_price:,.2f}")

        trades = self.closed_trades()
        if trades:
            lines.append("")
            lines.append(f"최근 매도 체결 {min(len(trades), max_trades)}건:")
            lines.append(f"  {'시각':<20} {'매도가':>12} {'수량':>6} {'손익':>12}")
            for fill in trades[-max_trades:]:
                stamp = fill.timestamp.strftime("%Y-%m-%d %H:%M") if fill.timestamp else "-"
                lines.append(
                    f"  {stamp:<20} {fill.price:>12,.2f} {fill.quantity:>6} "
                    f"{fill.realized_pnl:>+12,.0f}"
                )
        lines.append("=" * 62)
        return "\n".join(lines)


def max_drawdown_pct(equity_curve: Sequence[tuple[datetime, float]], initial_cash: float) -> float:
    """평가금액 곡선의 최대 낙폭(%)."""
    peak = initial_cash
    worst = 0.0
    for _, equity in equity_curve:
        peak = max(peak, equity)
        if peak <= 0:
            continue
        drawdown = (peak - equity) / peak * 100.0
        worst = max(worst, drawdown)
    return worst


def run_backtest(
    candles: Sequence[Candle],
    plan: GridPlan,
    config: GridConfig,
    initial_cash: float,
) -> BacktestResult:
    """봉 시계열로 그리드 전략을 시뮬레이션한다.

    체결 가정(보수적):
    * 봉 시작 시점에 떠 있던 주문만 그 봉에서 체결된다(같은 봉에서 새로 낸
      주문은 다음 봉부터 체결). 미래 정보를 쓰지 않기 위한 규칙이다.
    * 지정가 매수는 ``low <= 주문가`` 일 때 주문가에 체결, 매도는
      ``high >= 주문가`` 일 때 주문가에 체결된다.
    * 한 봉 안에서 매수·매도가 모두 걸리면 매수를 먼저 처리한다.
    * 손절가는 봉의 저가가 닿으면 손절가에 청산한다.
    """
    if len(candles) < 2:
        raise ValueError("백테스트에는 최소 2개 봉이 필요합니다.")

    engine = GridEngine(config, initial_cash)
    open_orders: dict[Key, OrderIntent] = {}
    equity_curve: list[tuple[datetime, float]] = []

    for candle in candles:
        stop_loss = engine.config.stop_loss_price
        if not engine.halted and stop_loss is not None and candle.low <= stop_loss:
            engine.halted = True
            engine.halt_reason = (
                f"손절가 이탈(저가 {candle.low:,.2f} ≤ 손절가 {stop_loss:,.2f})"
            )
            exit_price = min(stop_loss, candle.open) if candle.open > 0 else stop_loss
            engine.force_exit(exit_price, candle.timestamp)
            open_orders.clear()
            equity_curve.append((candle.timestamp, engine.equity(candle.close)))
            continue

        # 1) 봉 시작 시점에 떠 있던 주문 체결
        filled_keys: list[Key] = []
        for key, intent in sorted(open_orders.items(), key=lambda item: item[1].price):
            if key[0] == OrderKind.BUY and candle.low <= intent.price + EPS:
                if engine.apply_fill(key, intent.price, intent.quantity, candle.timestamp):
                    filled_keys.append(key)
            elif key[0] == OrderKind.SELL and candle.high >= intent.price - EPS:
                if engine.apply_fill(key, intent.price, intent.quantity, candle.timestamp):
                    filled_keys.append(key)
        for key in filled_keys:
            open_orders.pop(key, None)

        # 2) 종가 기준 가드(상·하단 이탈)
        engine.check_price_guards(candle.close)

        # 3) 다음 봉을 위한 주문 갱신
        diff = engine.diff_orders(open_orders, candle.close)
        for intent in diff.to_cancel:
            open_orders.pop(intent.key, None)
        for intent in diff.to_place:
            open_orders[intent.key] = intent

        equity_curve.append((candle.timestamp, engine.equity(candle.close)))

    last_price = candles[-1].close
    final_equity = engine.equity(last_price)
    sells = [fill for fill in engine.fills if fill.kind == OrderKind.SELL]
    wins = [fill for fill in sells if fill.realized_pnl > 0]
    average_profit = sum(fill.realized_pnl for fill in sells) / len(sells) if sells else 0.0

    return BacktestResult(
        initial_cash=float(initial_cash),
        final_equity=final_equity,
        total_return_pct=(final_equity / initial_cash - 1.0) * 100.0,
        realized_pnl=engine.realized_pnl,
        unrealized_pnl=engine.unrealized_pnl(last_price),
        max_drawdown_pct=max_drawdown_pct(equity_curve, initial_cash),
        buy_fills=sum(1 for fill in engine.fills if fill.kind == OrderKind.BUY),
        sell_fills=len(sells),
        win_rate_pct=(len(wins) / len(sells) * 100.0) if sells else 0.0,
        average_profit_per_sell=average_profit,
        fees_paid=engine.fees_paid,
        taxes_paid=engine.taxes_paid,
        halted=engine.halted,
        halt_reason=engine.halt_reason,
        plan=plan,
        config=config,
        fills=list(engine.fills),
        equity_curve=equity_curve,
        last_price=last_price,
    )
