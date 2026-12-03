"""``python -m grid_trader`` 명령줄 도구.

예시
----
    python -m grid_trader auto-gap --csv data/sample_ohlcv.csv --steps 20
    python -m grid_trader backtest --csv data/sample_ohlcv.csv --steps 20 --cash 10000000
    python -m grid_trader trade --symbol 005930 --price 70000 --paper --cycles 3
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Sequence

from .backtest import run_backtest
from .brokers.base import BrokerError
from .brokers.kis import KISBroker
from .brokers.paper import PaperBroker
from .data import load_candles
from .engine import GridConfig, GridEngine
from .gap import calculate_grid, format_plan, grid_from_atr
from .models import Candle, GridPlan
from .runner import GridRunner

DEFAULT_STEPS = 20
DEFAULT_CASH = 10_000_000.0
DEFAULT_AMOUNT_PER_GRID = 100_000.0


class CliError(RuntimeError):
    """사용자 입력 오류."""


def _tick_size(value: str):
    """--tick-size 값: krx / auto / 숫자."""
    text = str(value).strip().lower()
    if text in ("krx", "국내", "국내주식"):
        return "krx"
    if text in ("auto", "none", "자동"):
        return None
    try:
        number = float(text)
    except ValueError as error:
        raise argparse.ArgumentTypeError(
            f"호가 단위는 krx 또는 숫자여야 합니다: {value}"
        ) from error
    if number <= 0:
        raise argparse.ArgumentTypeError("호가 단위는 0보다 커야 합니다.")
    return number


# ---------------------------------------------------------------------- 공통
def _add_grid_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--csv", type=Path, help="OHLCV CSV 경로(없으면 --price 로 범위 계산)")
    parser.add_argument("--steps", type=int, default=DEFAULT_STEPS, help=f"칸 수(기본 {DEFAULT_STEPS})")
    parser.add_argument(
        "--mode", choices=["auto", "arithmetic", "percent"], default="auto",
        help="갭 방식: auto(기본)/arithmetic(등차)/percent(등비)",
    )
    parser.add_argument("--low", type=float, help="그리드 하단 가격(생략 시 데이터 최저가)")
    parser.add_argument("--high", type=float, help="그리드 상단 가격(생략 시 데이터 최고가)")
    parser.add_argument("--lookback", type=int, default=0, help="범위 계산에 쓸 최근 봉 수(0=전체)")
    parser.add_argument("--price", type=float, help="현재가(CSV 가 없을 때 범위·ATR 중심가로 사용)")
    parser.add_argument("--range-pct", type=float, default=0.10, help="CSV·범위가 없을 때 현재가 ±비율(기본 0.10)")
    parser.add_argument("--atr", action="store_true", help="ATR 기반 자동 갭 사용")
    parser.add_argument("--tick-size", type=_tick_size, default="krx",
                        help="호가 단위: krx(국내주식, 기본) / 0.01(해외·코인) / 숫자")
    parser.add_argument("--atr-multiplier", type=float, default=1.0, help="ATR 배수(기본 1.0)")
    parser.add_argument("--atr-period", type=int, default=14, help="ATR 기간(기본 14)")
    parser.add_argument("--steps-down", type=int, default=10, help="ATR 그리드 하단 칸 수(기본 10)")
    parser.add_argument("--steps-up", type=int, default=10, help="ATR 그리드 상단 칸 수(기본 10)")


def _add_sizing_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--amount-per-grid", type=float, default=DEFAULT_AMOUNT_PER_GRID,
                        help=f"칸당 매수 금액(기본 {DEFAULT_AMOUNT_PER_GRID:,.0f})")
    parser.add_argument("--qty", type=int, default=0, help="칸당 고정 수량(지정 시 금액보다 우선)")
    parser.add_argument("--fee-rate", type=float, default=0.00015, help="수수료율(기본 0.00015)")
    parser.add_argument("--tax-rate", type=float, default=0.0, help="매도 거래세율(기본 0)")
    parser.add_argument("--stop-loss-pct", type=float, default=None,
                        help="손절: 하단 대비 이 비율 아래로 내려가면 전량 청산(예: 0.05)")
    parser.add_argument("--stop-loss-price", type=float, default=None, help="손절가 직접 지정")


def _load_csv_if_given(args: argparse.Namespace) -> list[Candle] | None:
    if not getattr(args, "csv", None):
        return None
    return load_candles(args.csv)


def _build_plan(args: argparse.Namespace, candles: Sequence[Candle] | None) -> GridPlan:
    if args.atr:
        if not candles:
            raise CliError("ATR 자동 갭은 --csv 데이터가 필요합니다.")
        down, up = args.steps_down, args.steps_up
        # --steps 를 직접 줬고 상·하단 칸 수는 기본값이면, 그 칸 수를 위아래로 나눈다.
        if args.steps != DEFAULT_STEPS and (down, up) == (10, 10):
            down = max(1, args.steps // 2)
            up = max(1, args.steps - down)
        return grid_from_atr(
            candles,
            atr_multiplier=args.atr_multiplier,
            steps_down=down,
            steps_up=up,
            period=args.atr_period,
            center_price=args.price,
            tick_size=args.tick_size,
        )

    if args.low is not None and args.high is not None:
        lower, upper = args.low, args.high
    elif candles:
        window = list(candles[-args.lookback:]) if args.lookback else list(candles)
        lower = args.low if args.low is not None else min(candle.low for candle in window)
        upper = args.high if args.high is not None else max(candle.high for candle in window)
    else:
        if args.price is None:
            raise CliError("--csv, --low/--high, --price 중 하나는 필요합니다.")
        lower = args.price * (1.0 - args.range_pct)
        upper = args.price * (1.0 + args.range_pct)

    return calculate_grid(lower, upper, args.steps, mode=args.mode, tick_size=args.tick_size)


def _build_config(args: argparse.Namespace, plan: GridPlan) -> GridConfig:
    stop_loss = args.stop_loss_price
    if stop_loss is None and args.stop_loss_pct:
        stop_loss = plan.lower * (1.0 - args.stop_loss_pct)
    return GridConfig(
        levels=plan.levels,
        quantity_per_grid=max(0, int(args.qty or 0)),
        amount_per_grid=float(args.amount_per_grid or 0),
        fee_rate=args.fee_rate,
        tax_rate=args.tax_rate,
        stop_loss_price=stop_loss,
    )


def _print_plan(plan: GridPlan, as_json: bool) -> None:
    if as_json:
        print(json.dumps(plan.as_dict(), ensure_ascii=False, indent=2))
    else:
        print(format_plan(plan))


def _write_trades_csv(path: Path, fills) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["timestamp", "kind", "level_index", "price", "quantity", "fee", "tax", "realized_pnl"])
        for fill in fills:
            writer.writerow(
                [
                    fill.timestamp.isoformat(timespec="seconds") if fill.timestamp else "",
                    fill.kind.value,
                    fill.level_index,
                    f"{fill.price:.4f}",
                    fill.quantity,
                    f"{fill.fee:.4f}",
                    f"{fill.tax:.4f}",
                    f"{fill.realized_pnl:.4f}",
                ]
            )
    return path


# ---------------------------------------------------------------------- 명령
def cmd_auto_gap(args: argparse.Namespace) -> int:
    candles = _load_csv_if_given(args)
    plan = _build_plan(args, candles)
    _print_plan(plan, args.json)
    if not args.json and candles:
        print(f"\n데이터: {len(candles)}봉 ({candles[0].timestamp:%Y-%m-%d} ~ {candles[-1].timestamp:%Y-%m-%d})")
        print(f"마지막 종가: {candles[-1].close:,.2f}")
        if args.atr:
            print(f"ATR 방식: {args.atr_period}봉 ATR x {args.atr_multiplier} (하단 {args.steps_down}칸 / 상단 {args.steps_up}칸)")
    return 0


def cmd_backtest(args: argparse.Namespace) -> int:
    candles = _load_csv_if_given(args)
    if not candles:
        raise CliError("백테스트에는 --csv OHLCV 데이터가 필요합니다.")
    plan = _build_plan(args, candles)
    config = _build_config(args, plan)

    buy_levels = max(len(plan.levels) - 1, 1)
    needed = buy_levels * (args.qty * plan.gap if args.qty else args.amount_per_grid)
    if needed > args.cash:
        print(
            f"[안내] 모든 칸을 채우려면 약 {needed:,.0f} 이 필요합니다. "
            f"초기 자금 {args.cash:,.0f} 로는 일부 레벨만 주문됩니다.",
            file=sys.stderr,
        )

    result = run_backtest(candles, plan, config, args.cash)
    if args.json:
        payload = result.as_dict()
        payload["plan"] = plan.as_dict()
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(format_plan(plan))
        print()
        print(result.summary_text(max_trades=args.max_trades))

    if args.trades_csv:
        written = _write_trades_csv(args.trades_csv, result.fills)
        if not args.json:
            print(f"체결 내역 저장: {written}")
    return 0


def cmd_trade(args: argparse.Namespace) -> int:
    if args.live and args.broker != "kis":
        raise CliError("--live 는 --broker kis 와 함께 써야 합니다.")
    if args.paper and args.broker == "kis":
        raise CliError("--paper 는 로컬 모의매매입니다. KIS 모의투자는 --broker kis 만 쓰세요.")
    if args.dry_run and args.live:
        print("[안내] --dry-run 이므로 실전 주문은 보내지 않습니다.", file=sys.stderr)

    candles = _load_csv_if_given(args)
    plan = _build_plan(args, candles)
    config = _build_config(args, plan)
    print(format_plan(plan))

    reference_price = args.price or (candles[-1].close if candles else plan.levels[len(plan.levels) // 2])

    if args.broker == "paper":
        broker = PaperBroker(
            cash=args.cash,
            prices={args.symbol: reference_price},
            fee_rate=args.fee_rate,
            tax_rate=args.tax_rate,
        )
        print(f"\n[모의매매] PaperBroker | 종목 {args.symbol} | 시작가 {reference_price:,.2f} | 자금 {args.cash:,.0f}")
    else:
        try:  # .env 가 있으면 자동으로 읽는다(없어도 동작).
            from dotenv import load_dotenv  # type: ignore

            load_dotenv(Path(__file__).resolve().parents[1] / ".env")
        except Exception:  # pragma: no cover - dotenv 미설치/파일 없음
            pass
        broker = KISBroker.from_env(allow_live=args.live)
        if args.live:
            print(
                "\n[경고] 실전투자 모드입니다. 실제 계좌로 주문이 나갑니다. "
                "중단하려면 즉시 Ctrl+C 를 누르세요.",
                file=sys.stderr,
            )
        else:
            print(f"\n[KIS 모의투자] 계좌 {broker.account_no} | 종목 {args.symbol}")

    engine = GridEngine(config, args.cash)
    runner = GridRunner(
        engine=engine,
        broker=broker,
        symbol=args.symbol,
        poll_seconds=args.poll,
        dry_run=args.dry_run,
    )
    cycles = 1 if args.once else args.cycles
    stats = runner.run(cycles=cycles)
    print(
        f"\n사이클 {stats.cycles}회 | 신규주문 {stats.placed} | 취소 {stats.canceled} | "
        f"체결 {stats.fills} | 오류 {stats.errors}"
    )
    if args.cancel_all:
        print(f"미체결 정리: {runner.cancel_all()}건 취소")
    return 0


# ---------------------------------------------------------------------- 파서
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m grid_trader",
        description="그리드 매매 자동 갭 계산 · 백테스트 · 모의/실전 자동매매",
    )
    parser.add_argument("--version", action="version", version="grid_trader 1.0.0")
    subparsers = parser.add_subparsers(dest="command", required=True)

    gap_parser = subparsers.add_parser("auto-gap", help="자동 그리드 갭/레벨 계산")
    _add_grid_arguments(gap_parser)
    gap_parser.add_argument("--json", action="store_true", help="JSON 으로 출력")
    gap_parser.set_defaults(func=cmd_auto_gap)

    backtest_parser = subparsers.add_parser("backtest", help="OHLCV 로 그리드 전략 백테스트")
    _add_grid_arguments(backtest_parser)
    _add_sizing_arguments(backtest_parser)
    backtest_parser.add_argument("--cash", type=float, default=DEFAULT_CASH, help=f"초기 자금(기본 {DEFAULT_CASH:,.0f})")
    backtest_parser.add_argument("--json", action="store_true", help="JSON 으로 출력")
    backtest_parser.add_argument("--trades-csv", type=Path, help="체결 내역 CSV 저장 경로")
    backtest_parser.add_argument("--max-trades", type=int, default=10, help="요약에 표시할 최근 체결 수")
    backtest_parser.set_defaults(func=cmd_backtest)

    trade_parser = subparsers.add_parser("trade", help="모의/실전 자동매매 실행")
    _add_grid_arguments(trade_parser)
    _add_sizing_arguments(trade_parser)
    trade_parser.add_argument("--symbol", required=True, help="종목코드(예: 005930)")
    trade_parser.add_argument("--broker", choices=["paper", "kis"], default="paper",
                              help="paper(로컬 모의, 기본) / kis(한국투자증권 모의투자)")
    trade_parser.add_argument("--paper", action="store_true",
                              help="로컬 모의매매(기본값). --broker paper 와 같음")
    trade_parser.add_argument("--live", action="store_true", help="KIS 실전투자 주문 허용(위험)")
    trade_parser.add_argument("--cash", type=float, default=DEFAULT_CASH, help="모의 자금(기본 1,000만 원)")
    trade_parser.add_argument("--poll", type=float, default=10.0, help="조회 주기(초, 기본 10)")
    trade_parser.add_argument("--cycles", type=int, default=None, help="반복 횟수(생략 시 무한)")
    trade_parser.add_argument("--once", action="store_true", help="한 사이클만 실행")
    trade_parser.add_argument("--dry-run", action="store_true", help="주문을 보내지 않고 계획만 출력")
    trade_parser.add_argument("--cancel-all", action="store_true", help="종료 시 미체결 주문 모두 취소")
    trade_parser.set_defaults(func=cmd_trade)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args) or 0)
    except (CliError, BrokerError, FileNotFoundError, ValueError) as error:
        print(f"[오류] {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
