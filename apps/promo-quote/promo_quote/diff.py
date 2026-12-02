"""두 견적서 버전의 변경 내역 비교.

품목은 (품명, 규격, 인쇄방식) 조합으로 짝을 지어 수량·단가·공급가액 변화를 찾고,
추가 비용은 항목명으로 짝을 짓습니다. 순서가 바뀌어도 같은 품목으로 인식합니다.
"""

from __future__ import annotations

from typing import Any, Iterable, Sequence

META_FIELDS = (
    ("quote_date", "견적일"),
    ("valid_until", "유효기간"),
    ("manager_name", "담당자"),
    ("status", "상태"),
    ("memo", "비고"),
)

CLIENT_FIELDS = (
    ("name", "업체명"),
    ("business_no", "사업자등록번호"),
    ("ceo_name", "대표자"),
    ("manager_name", "담당자명"),
    ("phone", "연락처"),
    ("email", "이메일"),
    ("address", "주소"),
)

ITEM_FIELDS = (
    ("quantity", "수량"),
    ("unit_price", "단가"),
    ("supply_amount", "공급가액"),
    ("note", "비고"),
)

EXTRA_FIELDS = (
    ("amount", "금액"),
    ("note", "비고"),
)

TOTAL_FIELDS = (
    ("supply_total", "공급가액"),
    ("vat_total", "부가세"),
    ("grand_total", "총합계"),
)


def _norm(value: Any) -> str:
    return " ".join(str(value or "").split())


def _same(before: Any, after: Any) -> bool:
    if isinstance(before, int) or isinstance(after, int):
        try:
            return int(before or 0) == int(after or 0)
        except (TypeError, ValueError):
            pass
    return _norm(before) == _norm(after)


def _changed(before: Any, after: Any) -> bool:
    return not _same(before, after)


def _field_changes(before: dict, after: dict, fields: Iterable[tuple[str, str]]) -> list[dict]:
    changes = []
    for field, label in fields:
        if _changed(before.get(field), after.get(field)):
            changes.append(
                {
                    "field": field,
                    "label": label,
                    "before": before.get(field),
                    "after": after.get(field),
                }
            )
    return changes


def _match(before: Sequence[dict], after: Sequence[dict], keyfunc) -> tuple[list[tuple[dict, dict]], list[dict], list[dict]]:
    """before/after 를 키 기준으로 짝짓고, 남은 after(추가)·before(삭제)를 돌려줍니다."""
    buckets: dict[tuple, list[dict]] = {}
    for item in before:
        buckets.setdefault(keyfunc(item), []).append(item)
    matches: list[tuple[dict, dict]] = []
    added: list[dict] = []
    for item in after:
        bucket = buckets.get(keyfunc(item))
        if bucket:
            matches.append((bucket.pop(0), item))
        else:
            added.append(item)
    removed = [item for bucket in buckets.values() for item in bucket]
    return matches, added, removed


def _item_key(item: dict) -> tuple[str, str, str]:
    return (_norm(item.get("name")), _norm(item.get("spec")), _norm(item.get("print_method")))


def _extra_key(item: dict) -> tuple[str]:
    return (_norm(item.get("label")),)


def compare_versions(before: dict, after: dict) -> dict:
    """버전 dict 두 개를 받아 표시용 변경 내역을 만듭니다."""
    meta_changes = _field_changes(before, after, META_FIELDS)
    client_changes = _field_changes(before.get("client") or {}, after.get("client") or {}, CLIENT_FIELDS)

    item_rows: list[dict] = []
    summary = {"item_changed": 0, "item_added": 0, "item_removed": 0, "item_same": 0}
    matches, added, removed = _match(before.get("items") or [], after.get("items") or [], _item_key)
    for old, new in matches:
        changes = _field_changes(old, new, ITEM_FIELDS)
        status = "changed" if changes else "same"
        summary["item_" + ("changed" if changes else "same")] += 1
        item_rows.append(
            {
                "name": new.get("name") or old.get("name") or "",
                "spec": new.get("spec") or old.get("spec") or "",
                "print_method": new.get("print_method") or old.get("print_method") or "",
                "status": status,
                "before": old,
                "after": new,
                "changes": changes,
            }
        )
    for new in added:
        summary["item_added"] += 1
        item_rows.append(
            {
                "name": new.get("name") or "",
                "spec": new.get("spec") or "",
                "print_method": new.get("print_method") or "",
                "status": "added",
                "before": None,
                "after": new,
                "changes": [],
            }
        )
    for old in removed:
        summary["item_removed"] += 1
        item_rows.append(
            {
                "name": old.get("name") or "",
                "spec": old.get("spec") or "",
                "print_method": old.get("print_method") or "",
                "status": "removed",
                "before": old,
                "after": None,
                "changes": [],
            }
        )

    extra_rows: list[dict] = []
    extra_summary = {"extra_changed": 0, "extra_added": 0, "extra_removed": 0}
    extra_matches, extra_added, extra_removed = _match(
        before.get("extras") or [], after.get("extras") or [], _extra_key
    )
    for old, new in extra_matches:
        changes = _field_changes(old, new, EXTRA_FIELDS)
        if changes:
            extra_summary["extra_changed"] += 1
        extra_rows.append(
            {
                "label": new.get("label") or old.get("label") or "",
                "status": "changed" if changes else "same",
                "before": old,
                "after": new,
                "changes": changes,
            }
        )
    for new in extra_added:
        extra_summary["extra_added"] += 1
        extra_rows.append(
            {"label": new.get("label") or "", "status": "added", "before": None, "after": new, "changes": []}
        )
    for old in extra_removed:
        extra_summary["extra_removed"] += 1
        extra_rows.append(
            {"label": old.get("label") or "", "status": "removed", "before": None, "after": None, "changes": []}
        )

    totals = {}
    for field, label in TOTAL_FIELDS:
        old_value = int(before.get(field) or 0)
        new_value = int(after.get(field) or 0)
        totals[field] = {
            "label": label,
            "before": old_value,
            "after": new_value,
            "diff": new_value - old_value,
        }

    return {
        "meta_changes": meta_changes,
        "client_changes": client_changes,
        "items": item_rows,
        "extras": extra_rows,
        "totals": totals,
        "summary": {**summary, **extra_summary},
        "changed": bool(
            meta_changes
            or client_changes
            or summary["item_changed"]
            or summary["item_added"]
            or summary["item_removed"]
            or extra_summary["extra_changed"]
            or extra_summary["extra_added"]
            or extra_summary["extra_removed"]
            or any(value["diff"] for value in totals.values())
        ),
    }
