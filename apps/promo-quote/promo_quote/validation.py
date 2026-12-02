"""입력값 검증·정규화."""

from __future__ import annotations

from datetime import date
from typing import Any, Iterable

from . import pricing, scheduling
from .pricing import AmountError
from .repository import PRODUCT_CATEGORIES

QUOTE_STATUSES = ("작성중", "발송", "확정", "취소")
MAX_TEXT = 300


class ValidationError(ValueError):
    """여러 필드의 오류를 한 번에 담습니다."""

    def __init__(self, errors: dict[str, str]):
        self.errors = errors
        super().__init__("입력을 확인해 주세요.")


def _s(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _date_value(value: Any, label: str, errors: dict[str, str], key: str, required: bool = False) -> str:
    text = _s(value)
    if not text:
        if required:
            errors[key] = f"{label}을(를) 입력하세요."
        return ""
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        errors[key] = f"{label}은(는) YYYY-MM-DD 형식이어야 합니다."
        return ""


def _int_value(
    value: Any,
    label: str,
    errors: dict[str, str],
    key: str,
    *,
    minimum: int = 0,
    required: bool = False,
    blank: int = 0,
) -> int:
    text = _s(value)
    if not text:
        if required:
            errors[key] = f"{label}을(를) 입력하세요."
        return blank
    try:
        number = pricing.parse_amount(text, field=label)
    except AmountError as exc:
        errors[key] = str(exc)
        return blank
    if number < minimum:
        errors[key] = f"{label}은(는) {minimum} 이상이어야 합니다."
        return blank
    return number


# ---------------------------------------------------------------------------
# 거래처
# ---------------------------------------------------------------------------


def _valid_email(text: str) -> bool:
    return bool(text) and "@" in text and "." in text.split("@")[-1]


def _checked_email(value: Any, label: str, errors: dict[str, str], key: str) -> str:
    text = _s(value)
    if text and not _valid_email(text):
        errors[key] = f"{label} 형식이 올바르지 않습니다."
    return text


def parse_client_payload(data: dict) -> dict:
    errors: dict[str, str] = {}
    name = _s(data.get("name"))
    if not name:
        errors["name"] = "업체명을 입력하세요."
    elif len(name) > 120:
        errors["name"] = "업체명은 120자 이내로 입력하세요."
    email = _checked_email(data.get("email"), "이메일", errors, "email")
    result = {
        "name": name,
        "business_no": _s(data.get("business_no")),
        "ceo_name": _s(data.get("ceo_name")),
        "manager_name": _s(data.get("manager_name")),
        "phone": _s(data.get("phone")),
        "email": email,
        "address": _s(data.get("address")),
        "memo": _s(data.get("memo")),
    }
    if errors:
        raise ValidationError(errors)
    return result


# ---------------------------------------------------------------------------
# 거래처 담당자
# ---------------------------------------------------------------------------


def _bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in ("1", "true", "on", "yes", "y")


def parse_contact_payload(data: dict) -> dict:
    errors: dict[str, str] = {}
    name = _s(data.get("name"))
    if not name:
        errors["name"] = "담당자 이름을 입력하세요."
    elif len(name) > 60:
        errors["name"] = "담당자 이름은 60자 이내로 입력하세요."
    email = _checked_email(data.get("email"), "이메일", errors, "email")
    result = {
        "name": name,
        "role": _s(data.get("role")),
        "phone": _s(data.get("phone")),
        "email": email,
        "memo": _s(data.get("memo")),
        "is_primary": _bool(data.get("is_primary")) if data.get("is_primary") is not None else None,
    }
    if errors:
        raise ValidationError(errors)
    return result


# ---------------------------------------------------------------------------
# 메일 발송
# ---------------------------------------------------------------------------


def parse_email_payload(data: dict) -> dict:
    errors: dict[str, str] = {}
    to = _s(data.get("to"))
    if not to:
        errors["to"] = "받는 사람 이메일을 입력하세요."
    else:
        for address in [part.strip() for part in to.replace(";", ",").split(",") if part.strip()]:
            if not _valid_email(address):
                errors["to"] = "받는 사람 이메일 형식이 올바르지 않습니다."
                break
    subject = _s(data.get("subject"))
    if not subject:
        errors["subject"] = "제목을 입력하세요."
    body = str(data.get("body") or "").strip()
    if not body:
        errors["body"] = "본문을 입력하세요."
    result = {
        "to": to,
        "cc": _s(data.get("cc")),
        "subject": subject,
        "body": body,
        "client_id": _int_value(data.get("client_id"), "거래처", errors, "client_id", minimum=1),
        "contact_id": _int_value(data.get("contact_id"), "담당자", errors, "contact_id", minimum=1),
    }
    if errors:
        raise ValidationError(errors)
    return result


# ---------------------------------------------------------------------------
# 제품
# ---------------------------------------------------------------------------


def _method_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        parts = value.replace("/", ",").split(",")
        return [part.strip() for part in parts if part.strip()]
    return [str(part).strip() for part in value if str(part).strip()]


def parse_product_payload(data: dict) -> dict:
    errors: dict[str, str] = {}
    name = _s(data.get("name"))
    if not name:
        errors["name"] = "제품명을 입력하세요."
    elif len(name) > 120:
        errors["name"] = "제품명은 120자 이내로 입력하세요."

    category = _s(data.get("category")) or "기타"
    if category not in PRODUCT_CATEGORIES:
        errors["category"] = "카테고리를 목록에서 선택하세요."

    moq = _int_value(data.get("moq"), "최소주문수량(MOQ)", errors, "moq", minimum=1, blank=1)
    base_price = _int_value(data.get("base_price"), "기준 단가", errors, "base_price", minimum=0)
    plate_cost = _int_value(data.get("plate_cost"), "기본 인쇄판비", errors, "plate_cost", minimum=0)
    lead_days = _int_value(data.get("lead_days"), "제작 소요일", errors, "lead_days", minimum=0, blank=7)

    result = {
        "name": name,
        "category": category,
        "spec": _s(data.get("spec")),
        "colors": _s(data.get("colors")),
        "moq": moq,
        "base_price": base_price,
        "print_methods": _method_list(data.get("print_methods")),
        "plate_cost": plate_cost,
        "lead_days": lead_days,
        "note": _s(data.get("note")),
    }
    if errors:
        raise ValidationError(errors)
    return result


# ---------------------------------------------------------------------------
# 견적서
# ---------------------------------------------------------------------------


def _is_blank_item(raw: dict) -> bool:
    return not any(_s(raw.get(key)) for key in ("name", "spec", "unit_price"))


def parse_quote_payload(data: dict) -> dict:
    errors: dict[str, str] = {}
    client_id = _int_value(data.get("client_id"), "거래처", errors, "client_id", minimum=1, required=True)

    quote_date = _date_value(data.get("quote_date"), "견적일", errors, "quote_date") or date.today().isoformat()
    valid_until = _date_value(data.get("valid_until"), "유효기간", errors, "valid_until")
    if valid_until and quote_date and valid_until < quote_date:
        errors["valid_until"] = "유효기간은 견적일 이후 날짜여야 합니다."

    status = _s(data.get("status")) or "작성중"
    if status not in QUOTE_STATUSES:
        errors["status"] = "상태를 목록에서 선택하세요."

    raw_items = data.get("items") or []
    if not isinstance(raw_items, list):
        raw_items = []
        errors["items"] = "품목 형식이 올바르지 않습니다."
    items: list[dict] = []
    for index, raw in enumerate(raw_items, start=1):
        if not isinstance(raw, dict):
            continue
        if _is_blank_item(raw):
            continue
        item_name = _s(raw.get("name"))
        if not item_name:
            errors[f"item_{index}"] = f"{index}번째 품목명을 입력하세요."
        items.append(
            {
                "name": item_name,
                "spec": _s(raw.get("spec")),
                "print_method": _s(raw.get("print_method")),
                "quantity": raw.get("quantity"),
                "unit_price": raw.get("unit_price"),
                "note": _s(raw.get("note")),
            }
        )
    if not items and "items" not in errors:
        errors["items"] = "품목을 한 개 이상 입력하세요."

    raw_extras = data.get("extras") or []
    if not isinstance(raw_extras, list):
        raw_extras = []
        errors["extras"] = "추가 비용 형식이 올바르지 않습니다."
    extras = []
    for raw in raw_extras:
        if not isinstance(raw, dict):
            continue
        if not _s(raw.get("label")) and not _s(raw.get("amount")):
            continue
        extras.append(
            {
                "label": _s(raw.get("label")),
                "amount": raw.get("amount"),
                "note": _s(raw.get("note")),
            }
        )

    totals: dict = {}
    if items and not any(key.startswith("item_") for key in errors):
        try:
            totals = pricing.calculate(items, extras)
        except AmountError as exc:
            errors["items"] = str(exc)

    contact_id = _int_value(data.get("contact_id"), "수신 담당자", errors, "contact_id", minimum=1)

    result = {
        "client_id": client_id,
        "contact_id": contact_id or None,
        "quote_date": quote_date,
        "valid_until": valid_until,
        "manager_name": _s(data.get("manager_name")),
        "status": status,
        "memo": _s(data.get("memo")),
        "items": totals.get("items", items),
        "extras": totals.get("extras", extras),
        "item_total": totals.get("item_total", 0),
        "extra_total": totals.get("extra_total", 0),
        "supply_total": totals.get("supply_total", 0),
        "vat_total": totals.get("vat_total", 0),
        "grand_total": totals.get("grand_total", 0),
    }
    if errors:
        raise ValidationError(errors)
    return result


# ---------------------------------------------------------------------------
# 스케줄
# ---------------------------------------------------------------------------


def parse_schedule_payload(data: dict) -> dict:
    errors: dict[str, str] = {}
    title = _s(data.get("title"))
    if not title:
        errors["title"] = "일정 제목을 입력하세요."

    stage = _s(data.get("stage")) or "시안확인"
    if stage not in scheduling.STAGES:
        errors["stage"] = "단계를 목록에서 선택하세요."

    status = _s(data.get("status")) or "예정"
    if status not in scheduling.STATUSES:
        errors["status"] = "상태를 목록에서 선택하세요."

    start_date = _date_value(data.get("start_date"), "예정일", errors, "start_date")
    due_date = _date_value(data.get("due_date"), "마감일", errors, "due_date")
    if start_date and due_date and due_date < start_date:
        errors["due_date"] = "마감일은 예정일 이후 날짜여야 합니다."

    client_id = _int_value(data.get("client_id"), "거래처", errors, "client_id", minimum=1)
    quote_id = _int_value(data.get("quote_id"), "견적서", errors, "quote_id", minimum=1)

    result = {
        "title": title,
        "client_id": client_id or None,
        "quote_id": quote_id or None,
        "stage": stage,
        "start_date": start_date,
        "due_date": due_date,
        "status": status,
        "manager_name": _s(data.get("manager_name")),
        "memo": _s(data.get("memo")),
    }
    if errors:
        raise ValidationError(errors)
    return result


# ---------------------------------------------------------------------------
# 제안서
# ---------------------------------------------------------------------------

PROPOSAL_SUPPLIER_FIELDS = (
    "supplier_name",
    "supplier_business_no",
    "supplier_ceo",
    "supplier_address",
    "supplier_phone",
    "supplier_email",
    "supplier_bank",
)


def _int_list(value: Any) -> list[int]:
    if value is None:
        return []
    if isinstance(value, str):
        value = [part for part in value.split(",") if part.strip()]
    result = []
    for item in value:
        try:
            number = int(str(item).strip())
        except (TypeError, ValueError):
            continue
        if number > 0:
            result.append(number)
    return list(dict.fromkeys(result))


def parse_proposal_payload(data: dict) -> dict:
    errors: dict[str, str] = {}
    client_id = _int_value(data.get("client_id"), "대상 거래처", errors, "client_id", minimum=1, required=True)
    title = _s(data.get("title"))
    if not title:
        errors["title"] = "제안서 제목을 입력하세요."
    product_ids = _int_list(data.get("product_ids"))
    contact_id = _int_value(data.get("contact_id"), "수신 담당자", errors, "contact_id", minimum=1)
    quote_id = _int_value(data.get("quote_id"), "견적서", errors, "quote_id", minimum=1)
    if not quote_id and not product_ids:
        errors["product_ids"] = "추천 제품을 한 개 이상 선택하거나 견적서를 고르세요."

    supplier = {key: _s(data.get(key)) for key in PROPOSAL_SUPPLIER_FIELDS}
    nested = data.get("supplier")
    if isinstance(nested, dict):
        for key in PROPOSAL_SUPPLIER_FIELDS:
            value = _s(nested.get(key))
            if value:
                supplier[key] = value
    result = {
        "client_id": client_id,
        "contact_id": contact_id or None,
        "title": title,
        "purpose": _s(data.get("purpose")),
        "product_ids": product_ids,
        "quote_id": quote_id or None,
        "supplier": supplier,
    }
    if errors:
        raise ValidationError(errors)
    return result
