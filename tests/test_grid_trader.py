"""grid_trader (그리드 매매·백테스트) 단위/통합 테스트.

외부 네트워크를 쓰지 않는다. KIS 브로커는 가짜 transport 로 검증한다.
"""

from __future__ import annotations

import csv
import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from grid_trader.backtest import max_drawdown_pct, run_backtest
from grid_trader.brokers import KISBroker, PaperBroker
from grid_trader.brokers.base import BrokerAuthError, BrokerError
from grid_trader.cli import main
from grid_trader.data import CsvFormatError, load_candles, parse_candles, synthetic_candles
from grid_trader.engine import GridConfig, GridEngine
from grid_trader.gap import (
    calculate_atr,
    calculate_grid,
    grid_from_atr,
    krx_tick_size,
    resolve_mode,
)
from grid_trader.models import Candle, OrderKind
from grid_trader.runner import GridRunner

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_CSV = ROOT / "apps" / "grid-trader" / "data" / "sample_ohlcv.csv"


# ---------------------------------------------------------------------- 도우미
def candle(price: float, index: int = 0, spread: float = 0.0) -> Candle:
    """고가·저가를 지정할 수 있는 단순 봉."""
    return Candle(
        timestamp=datetime(2025, 1, 1) + timedelta(days=index),
        open=price,
        high=price + spread,
        low=price - spread,
        close=price,
        volume=1000,
    )


def flat_candles(prices, spread: float = 0.0) -> list[Candle]:
    return [candle(price, index, spread) for index, price in enumerate(prices)]


def make_engine(levels=(100.0, 110.0, 120.0, 130.0, 140.0), cash=1_000_000.0, **kwargs):
    return GridEngine(GridConfig(levels=levels, quantity_per_grid=10, **kwargs), cash)


# ---------------------------------------------------------------------- 갭 계산
def test_arithmetic_grid_levels():
    plan = calculate_grid(100, 200, 4, mode="arithmetic", tick_size=0.01)
    assert plan.mode == "arithmetic"
    assert list(plan.levels) == [100.0, 125.0, 150.0, 175.0, 200.0]
    assert plan.gap == pytest.approx(25.0)
    assert plan.gap_pct == pytest.approx(25.0)
    assert plan.count == 5


def test_percent_grid_has_constant_ratio():
    plan = calculate_grid(100, 200, 2, mode="percent", tick_size=0.0001)
    assert plan.mode == "percent"
    assert plan.levels[0] == pytest.approx(100.0)
    assert plan.levels[1] == pytest.approx(141.4213, rel=1e-4)
    assert plan.levels[2] == pytest.approx(200.0, rel=1e-4)
    assert plan.gap_pct == pytest.approx(41.4213, rel=1e-3)


def test_auto_mode_picks_by_range_width():
    assert resolve_mode(100, 105) == "arithmetic"
    assert resolve_mode(100, 200) == "percent"
    assert resolve_mode(100, 200, "등차") == "arithmetic"
    assert resolve_mode(100, 200, "percent") == "percent"
    with pytest.raises(ValueError):
        resolve_mode(100, 200, "unknown")


def test_grid_validation_errors():
    with pytest.raises(ValueError):
        calculate_grid(200, 100, 10)
    with pytest.raises(ValueError):
        calculate_grid(100, 200, 0)
    with pytest.raises(ValueError):
        calculate_grid(-1, 200, 10)


def test_grid_levels_are_rounded_to_tick():
    plan = calculate_grid(10_000, 20_000, 3, mode="arithmetic", tick_size=1)
    assert all(float(level).is_integer() for level in plan.levels)
    assert plan.levels[1] == pytest.approx(13_333.0, abs=1)


def test_krx_tick_sizes_by_price_band():
    assert krx_tick_size(1_500) == 1
    assert krx_tick_size(3_000) == 5
    assert krx_tick_size(15_000) == 10
    assert krx_tick_size(30_000) == 50
    assert krx_tick_size(70_000) == 100
    assert krx_tick_size(300_000) == 500
    assert krx_tick_size(1_000_000) == 1_000


def test_grid_with_krx_tick_is_orderable():
    plan = calculate_grid(50_000, 70_000, 20, mode="arithmetic", tick_size="krx")
    assert len(plan.levels) >= 2
    assert all(level % 100 == 0 for level in plan.levels)
    assert plan.levels[0] >= 50_000 and plan.levels[-1] <= 70_000


def test_atr_and_atr_grid():
    candles = [candle(100.0, index, spread=1.0) for index in range(20)]
    atr = calculate_atr(candles, period=14)
    assert atr == pytest.approx(2.0)

    plan = grid_from_atr(
        candles, atr_multiplier=1.0, steps_down=3, steps_up=3, period=14, tick_size=0.01
    )
    assert plan.levels[len(plan.levels) // 2] == pytest.approx(100.0, abs=0.01)
    assert plan.lower == pytest.approx(94.0, abs=0.01)
    assert plan.upper == pytest.approx(106.0, abs=0.01)
    assert plan.steps == 6


def test_atr_needs_enough_data():
    with pytest.raises(ValueError):
        calculate_atr([candle(100.0)], period=14)


# ---------------------------------------------------------------------- 엔진
def test_desired_buys_below_price_and_never_at_top_level():
    engine = make_engine()
    desired = engine.desired_orders({}, 135.0)
    buy_indexes = sorted(key[1] for key in desired)
    assert buy_indexes == [0, 1, 2, 3]          # 100~130
    assert (OrderKind.BUY, 4) not in desired    # 최상단 140 은 매수하지 않음
    assert all(intent.kind == OrderKind.BUY for intent in desired.values())


def test_no_duplicate_orders_when_already_open():
    engine = make_engine()
    diff = engine.diff_orders({}, 135.0)
    assert len(diff.to_place) == 4
    open_orders = {intent.key: intent for intent in diff.to_place}

    again = engine.diff_orders(open_orders, 135.0)
    assert again.to_place == []
    assert again.to_cancel == []


def test_buy_fill_places_sell_one_level_above():
    engine = make_engine()
    fill = engine.apply_fill((OrderKind.BUY, 3), 130.0)
    assert fill is not None
    assert fill.quantity == 10
    assert engine.quantity == 10
    assert engine.cash == pytest.approx(1_000_000 - 1300 * 1.00015)

    desired = engine.desired_orders({}, 135.0)
    assert (OrderKind.SELL, 4) in desired
    assert desired[(OrderKind.SELL, 4)].price == 140.0
    assert desired[(OrderKind.SELL, 4)].quantity == 10
    assert (OrderKind.BUY, 3) not in desired


def test_buy_fill_cancels_stale_buy_order():
    engine = make_engine()
    diff = engine.diff_orders({}, 135.0)
    open_orders = {intent.key: intent for intent in diff.to_place}
    engine.apply_fill((OrderKind.BUY, 3), 130.0)

    diff = engine.diff_orders(open_orders, 135.0)
    cancelled = {intent.key for intent in diff.to_cancel}
    assert (OrderKind.BUY, 3) in cancelled
    placed = {intent.key for intent in diff.to_place}
    assert (OrderKind.SELL, 4) in placed


def test_sell_fill_realizes_profit_and_rebuy_order_returns():
    engine = make_engine(fee_rate=0.0)
    engine.apply_fill((OrderKind.BUY, 3), 130.0)
    fill = engine.apply_fill((OrderKind.SELL, 4), 140.0)

    assert fill is not None
    assert fill.realized_pnl == pytest.approx(100.0)
    assert engine.quantity == 0
    assert engine.cash == pytest.approx(1_000_100.0)
    assert (OrderKind.BUY, 3) in engine.desired_orders({}, 135.0)


def test_sell_without_lot_is_ignored():
    engine = make_engine()
    assert engine.apply_fill((OrderKind.SELL, 4), 140.0) is None


def test_cash_guard_places_nearest_levels_first():
    engine = GridEngine(
        GridConfig(levels=(100.0, 110.0, 120.0, 130.0), quantity_per_grid=10), 2_500.0
    )
    desired = engine.desired_orders({}, 135.0)
    indexes = sorted(key[1] for key in desired)
    assert 2 in indexes                     # 130 (가장 가까운) 우선
    total = sum(intent.price * intent.quantity * 1.00015 for intent in desired.values())
    assert total <= 2_500.0
    assert 0 not in indexes                 # 현금이 모자라 하단까지 못 감


def test_max_open_buys_limits_order_count():
    engine = make_engine(max_open_buys=2)
    desired = engine.desired_orders({}, 135.0)
    assert len(desired) == 2
    assert sorted(key[1] for key in desired) == [2, 3]


def test_buy_fill_clipped_by_available_cash():
    engine = GridEngine(GridConfig(levels=(100.0, 110.0), quantity_per_grid=100), 1_050.0)
    fill = engine.apply_fill((OrderKind.BUY, 0), 100.0)
    assert fill is not None
    assert fill.quantity == 10              # 1,050원으로 살 수 있는 만큼
    assert engine.cash >= 0


def test_stop_loss_halts_and_blocks_orders():
    engine = make_engine(stop_loss_price=95.0)
    reason = engine.check_price_guards(94.0)
    assert engine.halted is True
    assert reason is not None and "손절" in reason
    assert engine.desired_orders({}, 94.0) == {}
    assert engine.apply_fill((OrderKind.BUY, 0), 94.0) is None


def test_breach_guard_when_enabled():
    engine = make_engine(halt_on_breach=True)
    assert engine.check_price_guards(135.0) is None
    assert engine.check_price_guards(150.0) is not None
    assert engine.halted is True


def test_force_exit_liquidates_all_lots():
    engine = make_engine(fee_rate=0.0)
    engine.apply_fill((OrderKind.BUY, 0), 100.0)
    engine.apply_fill((OrderKind.BUY, 1), 110.0)
    fills = engine.force_exit(120.0)
    assert len(fills) == 2
    assert engine.quantity == 0
    assert engine.lots == {}
    assert engine.realized_pnl == pytest.approx(300.0)   # (120-100)x10 + (120-110)x10
    assert engine.cash == pytest.approx(1_000_300.0)


# ---------------------------------------------------------------------- 백테스트
def test_backtest_runs_a_full_cycle():
    plan = calculate_grid(100, 140, 4, mode="arithmetic")
    config = GridConfig(levels=plan.levels, quantity_per_grid=10, fee_rate=0.0)
    candles = flat_candles([135, 129, 141, 129], spread=0.0)

    result = run_backtest(candles, plan, config, 1_000_000)

    assert result.buy_fills >= 2
    assert result.sell_fills >= 1
    assert result.total_fills == result.buy_fills + result.sell_fills
    assert 0.0 <= result.win_rate_pct <= 100.0
    assert result.max_drawdown_pct >= 0.0
    # 회계 항등식: 최종 평가 = 초기 + 실현 + 미실현
    assert result.final_equity == pytest.approx(
        result.initial_cash + result.realized_pnl + result.unrealized_pnl, rel=1e-9
    )
    assert "총 수익률" in result.summary_text()


def test_backtest_metrics_on_sample_csv():
    candles = load_candles(SAMPLE_CSV)
    plan = calculate_grid(
        min(c.low for c in candles), max(c.high for c in candles), 20, mode="arithmetic"
    )
    config = GridConfig(levels=plan.levels, amount_per_grid=100_000, fee_rate=0.00015)
    result = run_backtest(candles, plan, config, 10_000_000)

    payload = result.as_dict()
    for key in (
        "total_return_pct", "realized_pnl", "unrealized_pnl", "max_drawdown_pct",
        "total_fills", "win_rate_pct", "buy_fills", "sell_fills",
    ):
        assert key in payload
    assert result.total_fills > 0
    assert result.equity_curve[0][0] == candles[0].timestamp
    assert result.final_equity > 0


def test_backtest_stop_loss_liquidates():
    plan = calculate_grid(90, 110, 4, mode="arithmetic")
    config = GridConfig(
        levels=plan.levels, quantity_per_grid=10, fee_rate=0.0, stop_loss_price=80.0
    )
    candles = flat_candles([100, 95, 85, 70, 60])

    result = run_backtest(candles, plan, config, 1_000_000)

    assert result.halted is True
    assert "손절" in result.halt_reason
    assert all(fill.kind != OrderKind.BUY or fill.timestamp <= candles[3].timestamp for fill in result.fills)


def test_backtest_requires_two_candles():
    plan = calculate_grid(100, 140, 4)
    with pytest.raises(ValueError):
        run_backtest([candle(100)], plan, GridConfig(levels=plan.levels, quantity_per_grid=1), 1000)


def test_max_drawdown_calculation():
    curve = [(datetime(2025, 1, 1), 100.0), (datetime(2025, 1, 2), 120.0), (datetime(2025, 1, 3), 90.0)]
    assert max_drawdown_pct(curve, 100.0) == pytest.approx(25.0)


def test_backtest_is_deterministic():
    candles = synthetic_candles(days=60, seed=7)
    plan = calculate_grid(60_000, 80_000, 10)
    config = GridConfig(levels=plan.levels, amount_per_grid=100_000)
    first = run_backtest(candles, plan, config, 5_000_000).as_dict()
    second = run_backtest(candles, plan, config, 5_000_000).as_dict()
    assert first == second


# ---------------------------------------------------------------------- CSV
def test_load_candles_with_korean_headers(tmp_path):
    path = tmp_path / "kr.csv"
    path.write_text(
        "날짜,시가,고가,저가,종가,거래량\n"
        "2025-01-02,100,110,90,105,1000\n"
        "2025-01-03,105,115,100,112,1200\n",
        encoding="utf-8",
    )
    candles = load_candles(path)
    assert len(candles) == 2
    assert candles[1].close == 112.0
    assert candles[1].volume == 1200.0


def test_load_candles_missing_column():
    with pytest.raises(CsvFormatError):
        parse_candles([{"date": "2025-01-02", "open": "1"}], ["date", "open"])


def test_load_candles_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_candles(tmp_path / "nope.csv")


def test_sample_csv_exists_and_parses():
    candles = load_candles(SAMPLE_CSV)
    assert len(candles) >= 200
    assert candles == sorted(candles, key=lambda item: item.timestamp)


# ---------------------------------------------------------------------- PaperBroker
def test_paper_broker_limit_buy_fills_on_cross():
    broker = PaperBroker(cash=1_000_000, prices={"AAA": 100.0}, fee_rate=0.0)
    order = broker.place_order("AAA", "buy", 10, 95.0)
    assert order.status == "open"

    broker.update_price("AAA", 96.0)
    assert broker.get_order(order.order_id).status == "open"

    broker.update_price("AAA", 94.0)
    filled = broker.get_order(order.order_id)
    assert filled.status == "filled"
    assert filled.average_fill_price == 95.0
    assert broker.cash == pytest.approx(1_000_000 - 950.0)
    assert broker.positions == {"AAA": 10}


def test_paper_broker_sell_and_balance():
    broker = PaperBroker(cash=1_000_000, prices={"AAA": 100.0}, fee_rate=0.0)
    broker.place_order("AAA", "buy", 10, None)
    assert broker.cash == pytest.approx(999_000.0)

    sell = broker.place_order("AAA", "sell", 10, 110.0)
    assert sell.status == "open"
    broker.update_price("AAA", 111.0)
    assert broker.get_order(sell.order_id).status == "filled"
    assert broker.cash == pytest.approx(1_000_100.0)
    assert broker.get_balance()["positions"] == {}


def test_paper_broker_rejects_oversell_and_insufficient_cash():
    broker = PaperBroker(cash=100.0, prices={"AAA": 100.0}, fee_rate=0.0)
    rejected = broker.place_order("AAA", "buy", 10, None)
    assert rejected.status == "rejected"

    broker = PaperBroker(cash=100_000, prices={"AAA": 100.0}, fee_rate=0.0)
    broker.place_order("AAA", "buy", 1, None)
    oversell = broker.place_order("AAA", "sell", 5, None)
    assert oversell.status == "rejected"


def test_paper_broker_unknown_symbol():
    broker = PaperBroker(cash=1_000, prices={})
    with pytest.raises(BrokerError):
        broker.get_price("AAA")


# ---------------------------------------------------------------------- KIS 브로커
class FakeKIS:
    """경로별 응답을 돌려주는 가짜 HTTP transport."""

    def __init__(self):
        self.calls: list[dict] = []
        self.fail_path: str | None = None

    def __call__(self, method, url, headers, body):
        payload = json.loads(body) if body else None
        self.calls.append({"method": method, "url": url, "headers": headers, "body": payload})
        if self.fail_path and self.fail_path in url:
            return 500, {"msg1": "서버 오류"}
        if "tokenP" in url:
            return 200, {"access_token": "TOKEN-1", "expires_in": 86400}
        if "hashkey" in url:
            return 200, {"HASH": "HASH-VALUE"}
        if "inquire-price" in url:
            return 200, {"rt_cd": "0", "output": {"stck_prpr": "70,100"}}
        if "order-cash" in url:
            return 200, {"rt_cd": "0", "msg1": "주문 전송 완료", "output": {"ODNO": "0000117057"}}
        if "inquire-daily-ccld" in url:
            return 200, {
                "rt_cd": "0",
                "output1": [
                    {
                        "odno": "0000117057",
                        "ord_qty": "10",
                        "tot_ccld_qty": "10",
                        "avg_prvs": "70000",
                        "cncl_yn": "N",
                        "pdno": "005930",
                        "sll_buy_dvsn_cd": "02",
                        "ord_dvsn_name": "지정가",
                    }
                ],
            }
        if "inquire-balance" in url:
            return 200, {
                "rt_cd": "0",
                "output1": [
                    {"pdno": "005930", "prdt_name": "삼성전자", "hldg_qty": "3",
                     "pchs_avg_pric": "69000", "prpr": "70000", "evlu_pfls_rt": "1.4"}
                ],
                "output2": [{"dnca_tot_amt": "1000000", "tot_evlu_amt": "1210000"}],
            }
        if "order-rvsecncl" in url:
            return 200, {"rt_cd": "0", "msg1": "취소 주문 전송 완료"}
        return 404, {"msg1": "unknown path"}


def make_kis(**kwargs):
    transport = FakeKIS()
    params = dict(app_key="KEY", app_secret="SECRET", account_no="12345678-01")
    params.update(kwargs)
    broker = KISBroker(transport=transport, **params)
    return broker, transport


def test_kis_requires_credentials():
    with pytest.raises(BrokerAuthError):
        KISBroker(app_key="", app_secret="S", account_no="12345678-01")
    with pytest.raises(BrokerAuthError):
        KISBroker(app_key="K", app_secret="S", account_no="12345678")


def test_kis_live_requires_explicit_permission():
    with pytest.raises(BrokerError):
        KISBroker(app_key="K", app_secret="S", account_no="12345678-01", is_paper=False)


def test_kis_token_is_cached():
    broker, transport = make_kis()
    broker.ensure_token()
    broker.ensure_token()
    token_calls = [call for call in transport.calls if "tokenP" in call["url"]]
    assert len(token_calls) == 1
    assert broker.ensure_token() == "TOKEN-1"


def test_kis_get_price():
    broker, _ = make_kis()
    assert broker.get_price("005930") == pytest.approx(70_100.0)


def test_kis_paper_buy_order_uses_paper_tr_id():
    broker, transport = make_kis()
    order = broker.place_order("005930", "buy", 10, 70_000)

    assert order.order_id == "0000117057"
    assert order.status == "open"
    call = next(item for item in transport.calls if "order-cash" in item["url"])
    assert call["headers"]["tr_id"] == "VTTC0802U"
    assert call["headers"]["authorization"] == "Bearer TOKEN-1"
    assert call["headers"]["hashkey"] == "HASH-VALUE"
    assert call["body"] == {
        "CANO": "12345678",
        "ACNT_PRDT_CD": "01",
        "PDNO": "005930",
        "ORD_DVSN": "00",
        "ORD_QTY": "10",
        "ORD_UNPR": "70000",
    }
    assert broker.base_url.startswith("https://openapivts")


def test_kis_live_sell_order_uses_real_tr_id():
    broker, transport = make_kis(is_paper=False, allow_live=True)
    broker.place_order("005930", "sell", 5, 70_000)
    call = next(item for item in transport.calls if "order-cash" in item["url"])
    assert call["headers"]["tr_id"] == "TTTC0801U"
    assert broker.base_url.startswith("https://openapi.koreainvestment.com")


def test_kis_market_order_uses_dvsn_01():
    broker, transport = make_kis()
    broker.place_order("005930", "buy", 3, None)
    call = next(item for item in transport.calls if "order-cash" in item["url"])
    assert call["body"]["ORD_DVSN"] == "01"
    assert call["body"]["ORD_UNPR"] == "0"


def test_kis_get_order_filled():
    broker, _ = make_kis()
    order = broker.get_order("0000117057")
    assert order.status == "filled"
    assert order.filled_quantity == 10
    assert order.average_fill_price == pytest.approx(70_000.0)
    assert order.side == "buy"


def test_kis_cancel_order():
    broker, transport = make_kis()
    result = broker.cancel_order("0000117057")
    assert result.status == "canceled"
    call = next(item for item in transport.calls if "order-rvsecncl" in item["url"])
    assert call["headers"]["tr_id"] == "VTTC0803U"
    assert call["body"]["ORGN_ODNO"] == "0000117057"


def test_kis_balance():
    broker, _ = make_kis()
    balance = broker.get_balance()
    assert balance["cash"] == pytest.approx(1_000_000.0)
    assert balance["holdings"][0]["symbol"] == "005930"
    assert balance["holdings"][0]["quantity"] == 3


def test_kis_http_error_raises_broker_error():
    broker, transport = make_kis()
    transport.fail_path = "inquire-price"
    with pytest.raises(BrokerError):
        broker.get_price("005930")


def test_kis_from_env():
    broker = KISBroker.from_env(
        env={
            "KIS_APP_KEY": "KEY",
            "KIS_APP_SECRET": "SECRET",
            "KIS_ACCOUNT": "12345678-01",
            "KIS_IS_PAPER": "true",
        },
        allow_live=False,
    )
    assert broker.is_paper is True
    assert broker.account_no == "12345678-01"


# ---------------------------------------------------------------------- 러너
def test_runner_places_ladder_and_reflects_fill():
    broker = PaperBroker(cash=1_000_000, prices={"005930": 135.0}, fee_rate=0.0)
    engine = make_engine(fee_rate=0.0)
    messages: list[str] = []
    runner = GridRunner(engine, broker, "005930", poll_seconds=0, logger=messages.append)

    runner.step()
    assert runner.stats.placed == 4
    assert set(runner.open_intents) == {
        (OrderKind.BUY, 0), (OrderKind.BUY, 1), (OrderKind.BUY, 2), (OrderKind.BUY, 3)
    }

    broker.set_price("005930", 129.0)
    runner.step()
    assert engine.quantity == 10
    assert (OrderKind.SELL, 4) in runner.open_intents      # 한 칸 위 익절 주문
    assert (OrderKind.BUY, 3) not in runner.open_intents
    assert any("체결" in message for message in messages)


def test_runner_dry_run_sends_no_orders():
    broker = PaperBroker(cash=1_000_000, prices={"005930": 135.0})
    engine = make_engine()
    runner = GridRunner(engine, broker, "005930", dry_run=True, logger=lambda _: None)

    runner.step()
    assert broker.open_orders() == []
    assert len(runner.open_intents) == 4


def test_runner_stop_loss_liquidates():
    broker = PaperBroker(cash=1_000_000, prices={"005930": 135.0}, fee_rate=0.0)
    engine = make_engine(fee_rate=0.0, stop_loss_price=124.0)
    runner = GridRunner(engine, broker, "005930", poll_seconds=0, logger=lambda _: None)

    runner.step()
    broker.set_price("005930", 125.0)   # 130 매수 체결
    runner.step()
    assert engine.quantity == 10

    broker.set_price("005930", 123.0)   # 손절
    runner.step()
    assert engine.halted is True
    assert engine.quantity == 0
    assert broker.positions.get("005930", 0) == 0


def test_runner_cancel_all():
    broker = PaperBroker(cash=1_000_000, prices={"005930": 135.0})
    engine = make_engine()
    runner = GridRunner(engine, broker, "005930", logger=lambda _: None)
    runner.step()
    assert len(broker.open_orders()) == 4
    assert runner.cancel_all() == 4
    assert broker.open_orders() == []


# ---------------------------------------------------------------------- CLI
def test_cli_auto_gap(capsys):
    code = main(["auto-gap", "--csv", str(SAMPLE_CSV), "--steps", "10"])
    assert code == 0
    output = capsys.readouterr().out
    assert "그리드 방식" in output
    assert "레벨(오름차순)" in output


def test_cli_auto_gap_json(capsys):
    code = main(["auto-gap", "--low", "100", "--high", "200", "--steps", "4", "--mode", "arithmetic", "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["levels"] == [100.0, 125.0, 150.0, 175.0, 200.0]
    assert payload["mode"] == "arithmetic"


def test_cli_uses_krx_tick_by_default(capsys):
    code = main(["auto-gap", "--low", "50000", "--high", "70000", "--steps", "10", "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert all(level % 100 == 0 for level in payload["levels"])


def test_cli_tick_size_override(capsys):
    code = main(["auto-gap", "--low", "100", "--high", "200", "--steps", "4",
                 "--mode", "arithmetic", "--tick-size", "0.01", "--json"])
    assert code == 0
    assert json.loads(capsys.readouterr().out)["levels"][1] == 125.0


def test_cli_auto_gap_without_input_fails(capsys):
    assert main(["auto-gap"]) == 2
    assert "오류" in capsys.readouterr().err


def test_cli_backtest_json(capsys):
    code = main(
        ["backtest", "--csv", str(SAMPLE_CSV), "--steps", "10",
         "--cash", "5000000", "--amount-per-grid", "100000", "--json"]
    )
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert "total_return_pct" in payload
    assert payload["plan"]["steps"] == 10
    assert payload["buy_fills"] + payload["sell_fills"] == payload["total_fills"]


def test_cli_backtest_writes_trades_csv(capsys, tmp_path):
    target = tmp_path / "trades.csv"
    code = main(
        ["backtest", "--csv", str(SAMPLE_CSV), "--steps", "10",
         "--trades-csv", str(target), "--cash", "5000000"]
    )
    assert code == 0
    capsys.readouterr()
    with target.open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert rows
    assert {"timestamp", "kind", "price", "quantity", "realized_pnl"} <= set(rows[0])


def test_cli_trade_paper_dry_run(capsys):
    code = main(
        ["trade", "--symbol", "005930", "--price", "70000", "--paper",
         "--steps", "8", "--once", "--dry-run"]  # --paper 는 기본값 별칭
    )
    assert code == 0
    output = capsys.readouterr().out
    assert "주문 예정" in output
    assert "모의매매" in output


def test_cli_trade_live_requires_kis(capsys):
    code = main(["trade", "--symbol", "005930", "--price", "70000", "--live", "--once"])
    assert code == 2
    assert "--broker kis" in capsys.readouterr().err


def test_cli_atr_requires_csv(capsys):
    assert main(["auto-gap", "--atr", "--price", "70000"]) == 2
    assert "csv" in capsys.readouterr().err
