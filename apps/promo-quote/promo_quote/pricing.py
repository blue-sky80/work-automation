"""견적 금액 계산.

수량 × 단가로 품목별 공급가액을 구하고, 추가 비용(인쇄판비·배송비 등)을 더한 뒤
부가세 10%를 계산합니다. 금액은 원 단위 정수로 다루고, 부가세는 반올림(ROUND_HALF_UP)합니다.
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Iterable, Sequence

VAT_RATE = Decimal("0.10")


class AmountError(ValueError):
    """수량·단가·금액이 올바르지 않을 때 발생합니다."""


def _blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _to_int(value: Any, field: str) -> int:
    if isinstance(value, bool):
        raise AmountError(f"{field}은(는) 숫자여야 합니다.")
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if not value.is_integer():
            raise AmountError(f"{field}은(는) 정수여야 합니다.")
        return int(value)
    text = str(value).strip().replace(",", "").replace(" ", "")
    try:
        return int(text)
    except ValueError:
        raise AmountError(f"{field}은(는) 숫자여야 합니다.") from None


def parse_quantity(value: Any, *, field: str = "수량") -> int:
    """수량: 1 이상의 정수."""
    if _blank(value):
        raise AmountError(f"{field}을(를) 입력하세요.")
    number = _to_int(value, field)
    if number <= 0:
        raise AmountError(f"{field}은(는) 1 이상이어야 합니다.")
    return number


def parse_amount(value: Any, *, field: str = "금액", allow_blank: bool = True) -> int:
    """단가·비용: 0 이상의 정수(원). 빈 값은 기본적으로 0으로 봅니다."""
    if _blank(value):
        if allow_blank:
            return 0
        raise AmountError(f"{field}을(를) 입력하세요.")
    number = _to_int(value, field)
    if number < 0:
        raise AmountError(f"{field}은(는) 0 이상이어야 합니다.")
    return number


def vat_of(supply_total: int) -> int:
    """공급가액 합계에 대한 부가세(10%). 원 미만은 반올림합니다."""
    supply = Decimal(int(supply_total))
    return int((supply * VAT_RATE).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _clean(value: Any) -> str:
    return "" if value is None else str(value).strip()


def calculate(items: Sequence[dict], extras: Iterable[dict] = ()) -> dict:
    """품목·추가 비용을 검증하고 금액을 계산합니다.

    반환값의 ``items`` / ``extras`` 에는 정규화된 수량·단가·공급가액이 담깁니다.
    """
    parsed_items: list[dict] = []
    item_total = 0
    for index, raw in enumerate(items, start=1):
        quantity = parse_quantity(raw.get("quantity"), field=f"{index}번째 품목 수량")
        unit_price = parse_amount(raw.get("unit_price"), field=f"{index}번째 품목 단가")
        supply_amount = quantity * unit_price
        item_total += supply_amount
        parsed_items.append(
            {
                "line_no": index,
                "name": _clean(raw.get("name")),
                "spec": _clean(raw.get("spec")),
                "print_method": _clean(raw.get("print_method")),
                "quantity": quantity,
                "unit_price": unit_price,
                "supply_amount": supply_amount,
                "note": _clean(raw.get("note")),
            }
        )

    parsed_extras: list[dict] = []
    extra_total = 0
    for index, raw in enumerate(extras, start=1):
        label = _clean(raw.get("label"))
        amount_raw = raw.get("amount")
        if not label and _blank(amount_raw):
            continue
        if not label:
            raise AmountError(f"{index}번째 추가 비용 항목명을 입력하세요.")
        amount = parse_amount(amount_raw, field=f"{index}번째 추가 비용 금액")
        extra_total += amount
        parsed_extras.append(
            {
                "line_no": index,
                "label": label,
                "amount": amount,
                "note": _clean(raw.get("note")),
            }
        )

    supply_total = item_total + extra_total
    vat_total = vat_of(supply_total)
    return {
        "items": parsed_items,
        "extras": parsed_extras,
        "item_total": item_total,
        "extra_total": extra_total,
        "supply_total": supply_total,
        "vat_total": vat_total,
        "grand_total": supply_total + vat_total,
    }
