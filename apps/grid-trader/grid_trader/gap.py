"""자동 그리드 갭(간격) 계산기.

세 가지 방식을 지원한다.

* ``arithmetic`` : 등차(원화·달러 고정 간격). 좁은 박스권에 적합.
* ``percent``    : 등비(칸마다 같은 %). 넓은 범위·장기 추세에 적합.
* ``auto``       : 범위 폭에 따라 위 둘 중 하나를 자동 선택(기본값).
                   범위가 10% 이하면 등차, 넘으면 등비.

ATR(평균 진폭) 기반 계산은 ``grid_from_atr`` 을 쓴다. 최근 변동성만큼
간격을 벌려 주므로, 가격대가 낯선 종목에서도 무리 없이 칸을 잡을 수 있다.
"""

from __future__ import annotations

from typing import Iterable, Sequence

from .models import Candle, GridPlan

DEFAULT_TICK_SIZE = 0.01
AUTO_PERCENT_THRESHOLD = 0.10  # 범위 폭이 10% 를 넘으면 등비 선택

# KRX 호가 단위(국내주식). (가격 미만, 호가)
KRX_TICK_TABLE = (
    (2_000, 1),
    (5_000, 5),
    (20_000, 10),
    (50_000, 50),
    (200_000, 100),
    (500_000, 500),
)
KRX_MAX_TICK = 1_000


def _validate_range(lower: float, upper: float, steps: int) -> None:
    if lower <= 0:
        raise ValueError(f"하단 가격은 0보다 커야 합니다: {lower}")
    if upper <= lower:
        raise ValueError(f"상단 가격({upper})은 하단 가격({lower})보다 커야 합니다.")
    if steps < 1:
        raise ValueError(f"칸 수(steps)는 1 이상이어야 합니다: {steps}")
    if steps > 10_000:
        raise ValueError("칸 수가 너무 많습니다(최대 10,000).")


def krx_tick_size(price: float) -> float:
    """국내주식 호가 단위(가격대별). KIS 주문 단가가 이 단위여야 체결된다."""
    for limit, tick in KRX_TICK_TABLE:
        if price < limit:
            return float(tick)
    return float(KRX_MAX_TICK)


def _resolve_tick_size(tick_size: float | str | None, price: float) -> float | None:
    """``tick_size`` 문자열(krx 등)을 가격대별 실제 호가로 바꾼다."""
    if tick_size is None:
        return None
    if isinstance(tick_size, str):
        normalized = tick_size.strip().lower()
        if normalized in ("krx", "국내", "국내주식"):
            return krx_tick_size(price)
        try:
            tick_size = float(normalized)
        except ValueError as error:
            raise ValueError(f"호가 단위를 해석할 수 없습니다: {tick_size!r} (krx 또는 숫자)") from error
    return float(tick_size) if tick_size > 0 else None


def round_to_tick(price: float, tick_size: float | str | None = None) -> float:
    """호가 단위(tick)로 반올림한다.

    ``tick_size`` 가 ``"krx"`` 이면 가격대별 국내주식 호가 단위를 쓴다.
    ``None`` 이면 소수 4자리로 정리한다.
    """
    tick = _resolve_tick_size(tick_size, price)
    if tick is None:
        return round(float(price), 4)
    ticks = round(float(price) / tick)
    if ticks <= 0:
        ticks = 1
    return round(ticks * tick, 6)


def _dedupe_levels(levels: Iterable[float], lower: float, upper: float) -> tuple[float, ...]:
    """반올림으로 겹친 레벨을 제거하고 범위 안으로 자른다."""
    result: list[float] = []
    for level in levels:
        if level < lower - 1e-9 or level > upper + 1e-9:
            continue
        if not result or abs(result[-1] - level) > 1e-9:
            result.append(level)
    return tuple(result)


def resolve_mode(lower: float, upper: float, mode: str = "auto") -> str:
    """``auto`` 면 범위 폭을 보고 등차/등비를 고른다."""
    normalized = (mode or "auto").strip().lower()
    if normalized in ("arithmetic", "linear", "등차"):
        return "arithmetic"
    if normalized in ("percent", "percentage", "geometric", "등비"):
        return "percent"
    if normalized not in ("auto", "자동"):
        raise ValueError(f"알 수 없는 갭 방식입니다: {mode} (arithmetic/percent/auto)")
    span = (upper - lower) / lower
    return "arithmetic" if span <= AUTO_PERCENT_THRESHOLD else "percent"


def calculate_grid(
    lower: float,
    upper: float,
    steps: int,
    mode: str = "auto",
    tick_size: float | str | None = DEFAULT_TICK_SIZE,
) -> GridPlan:
    """하단·상단·칸 수로 가격 레벨 사다리를 만든다.

    Args:
        lower: 그리드 하단 가격(첫 매수 레벨).
        upper: 그리드 상단 가격(마지막 레벨).
        steps: 칸 수(레벨 사이 간격의 개수). 레벨 개수 = steps + 1.
        mode: ``arithmetic`` | ``percent`` | ``auto``.
        tick_size: 호가 단위. ``"krx"``=국내주식 가격대별 호가, 숫자=고정 단위,
            ``None``=소수 4자리.
    """
    _validate_range(lower, upper, steps)
    resolved = resolve_mode(lower, upper, mode)

    if resolved == "arithmetic":
        gap = (upper - lower) / steps
        raw_levels = [lower + gap * index for index in range(steps + 1)]
    else:
        ratio = (upper / lower) ** (1.0 / steps)
        raw_levels = [lower * (ratio ** index) for index in range(steps + 1)]

    levels = _dedupe_levels((round_to_tick(value, tick_size) for value in raw_levels), lower, upper)
    if len(levels) < 2:
        # 호가 단위가 범위에 비해 너무 크면 겹친다.
        raise ValueError(
            "호가 단위(tick_size)가 범위에 비해 너무 커서 레벨이 겹칩니다. "
            "범위를 넓히거나 tick_size 를 줄이세요."
        )

    gaps = [levels[i + 1] - levels[i] for i in range(len(levels) - 1)]
    average_gap = sum(gaps) / len(gaps)
    if resolved == "arithmetic":
        gap_pct = average_gap / levels[0] * 100.0
    else:
        ratios = [levels[i + 1] / levels[i] for i in range(len(levels) - 1)]
        gap_pct = (sum(ratios) / len(ratios) - 1.0) * 100.0

    return GridPlan(
        mode=resolved,
        lower=levels[0],
        upper=levels[-1],
        steps=steps,
        levels=levels,
        gap=average_gap,
        gap_pct=gap_pct,
    )


def calculate_atr(candles: Sequence[Candle], period: int = 14) -> float:
    """ATR(평균 진폭, Average True Range)을 계산한다.

    마지막 ``period`` 개 봉의 True Range 평균을 쓴다(단순 평균).
    """
    if period < 1:
        raise ValueError("period 는 1 이상이어야 합니다.")
    if len(candles) < period + 1:
        raise ValueError(
            f"ATR 계산에는 최소 {period + 1}개 봉이 필요합니다(현재 {len(candles)}개)."
        )

    recent = list(candles)[-(period + 1):]
    true_ranges: list[float] = []
    for previous, current in zip(recent, recent[1:]):
        true_ranges.append(
            max(
                current.high - current.low,
                abs(current.high - previous.close),
                abs(current.low - previous.close),
            )
        )
    return sum(true_ranges) / len(true_ranges)


def grid_from_atr(
    candles: Sequence[Candle],
    atr_multiplier: float = 1.0,
    steps_down: int = 10,
    steps_up: int = 10,
    period: int = 14,
    mode: str = "arithmetic",
    center_price: float | None = None,
    tick_size: float | str | None = DEFAULT_TICK_SIZE,
) -> GridPlan:
    """ATR 로 간격을 정하고 현재가를 중심으로 레벨을 만든다.

    Args:
        candles: 최근 OHLCV 봉. 마지막 봉의 종가를 중심 가격으로 쓴다.
        atr_multiplier: 간격 = ATR x 배수. 0.5~2.0 사이를 권장.
        steps_down: 중심 아래로 내려갈 칸 수.
        steps_up: 중심 위로 올라갈 칸 수.
        period: ATR 기간.
        mode: ``arithmetic``(ATR 금액 그대로) | ``percent``(ATR 를 %로 환산).
        center_price: 중심 가격을 직접 지정(기본: 마지막 종가).
    """
    if atr_multiplier <= 0:
        raise ValueError("atr_multiplier 는 0보다 커야 합니다.")
    if steps_down < 1 or steps_up < 1:
        raise ValueError("steps_down, steps_up 은 1 이상이어야 합니다.")

    atr = calculate_atr(candles, period=period)
    center = float(center_price if center_price is not None else candles[-1].close)
    if center <= 0:
        raise ValueError("중심 가격은 0보다 커야 합니다.")

    gap = atr * atr_multiplier
    if gap <= 0:
        raise ValueError("ATR 이 0 입니다. 변동이 없는 데이터로는 그리드를 만들 수 없습니다.")

    resolved = resolve_mode(center, center * 1.0001, mode) if mode in ("auto", "자동") else mode
    resolved = "percent" if resolved in ("percent", "percentage", "geometric", "등비") else "arithmetic"

    if resolved == "percent":
        gap_pct = gap / center
        raw_levels = [
            center * ((1.0 - gap_pct) ** abs(offset)) if offset < 0 else center * ((1.0 + gap_pct) ** offset)
            for offset in range(-steps_down, steps_up + 1)
        ]
    else:
        raw_levels = [center + gap * offset for offset in range(-steps_down, steps_up + 1)]

    levels = tuple(round_to_tick(value, tick_size) for value in raw_levels)
    # 반올림으로 겹치는 레벨 제거(오름차순 유지)
    deduped: list[float] = []
    for level in levels:
        if level <= 0:
            continue
        if not deduped or abs(deduped[-1] - level) > 1e-9:
            deduped.append(level)
    if len(deduped) < 2:
        raise ValueError("ATR 이 너무 작아 레벨이 겹칩니다. atr_multiplier 를 키우세요.")

    gaps = [deduped[i + 1] - deduped[i] for i in range(len(deduped) - 1)]
    average_gap = sum(gaps) / len(gaps)
    if resolved == "percent":
        ratios = [deduped[i + 1] / deduped[i] for i in range(len(deduped) - 1)]
        gap_pct = (sum(ratios) / len(ratios) - 1.0) * 100.0
    else:
        gap_pct = average_gap / deduped[0] * 100.0

    return GridPlan(
        mode=resolved,
        lower=deduped[0],
        upper=deduped[-1],
        steps=len(deduped) - 1,
        levels=tuple(deduped),
        gap=average_gap,
        gap_pct=gap_pct,
    )


def format_plan(plan: GridPlan) -> str:
    """사람이 읽기 쉬운 그리드 요약 문자열."""
    lines = [
        f"그리드 방식 : {plan.mode} ({'등차' if plan.mode == 'arithmetic' else '등비'})",
        f"범위        : {plan.lower:,.4f} ~ {plan.upper:,.4f}",
        f"칸 수/레벨  : {plan.steps}칸 / {plan.count}개",
        f"칸 간격     : {plan.gap:,.4f} ({plan.gap_pct:.3f}%)",
        "",
        "레벨(오름차순):",
    ]
    for index, level in enumerate(plan.levels):
        lines.append(f"  [{index:>3}] {level:,.4f}")
    return "\n".join(lines)
