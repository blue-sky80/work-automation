"""스케줄 날짜 계산과 필터."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Iterable

STAGES = ("시안확인", "인쇄제작", "검수포장", "출고납품", "미팅")
STATUSES = ("예정", "진행중", "완료", "지연")
SCOPES = ("all", "today", "week", "urgent", "done")

SCOPE_LABELS = {
    "all": "전체",
    "today": "오늘",
    "week": "이번 주",
    "urgent": "마감 임박·지연",
    "done": "완료",
}


def parse_date(value: str | None) -> date | None:
    text = (value or "").strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def dday_label(days: int | None) -> str:
    if days is None:
        return "-"
    if days == 0:
        return "D-Day"
    if days > 0:
        return f"D-{days}"
    return f"D+{abs(days)}"


def decorate(schedule: dict, today: date | None = None) -> dict:
    """D-day, 지연 여부 등 화면 표시용 값을 덧붙입니다."""
    today = today or date.today()
    due = parse_date(schedule.get("due_date"))
    start = parse_date(schedule.get("start_date"))
    days = (due - today).days if due else None
    done = schedule.get("status") == "완료"
    overdue = bool(due and not done and days is not None and days < 0)
    urgent = bool(due and not done and days is not None and 0 <= days <= 3)
    today_flag = bool(
        (due and due == today)
        or (start and start <= today and due and due >= today)
    )
    return {
        **schedule,
        "dday": days,
        "dday_label": dday_label(days),
        "is_overdue": overdue,
        "is_urgent": urgent,
        "is_today": today_flag,
        "is_done": done,
    }


def week_range(today: date | None = None) -> tuple[date, date]:
    today = today or date.today()
    monday = today - timedelta(days=today.weekday())
    return monday, monday + timedelta(days=6)


def filter_schedules(rows: Iterable[dict], scope: str = "all", today: date | None = None) -> list[dict]:
    today = today or date.today()
    monday, sunday = week_range(today)
    result = []
    for row in rows:
        due = parse_date(row.get("due_date"))
        start = parse_date(row.get("start_date"))
        done = row.get("status") == "완료"
        if scope == "done":
            if not done:
                continue
        elif scope == "today":
            if not ((due and due == today) or (start and start <= today and due and due >= today)):
                continue
        elif scope == "week":
            if not (due and monday <= due <= sunday) and not (start and due and start <= sunday and due >= monday):
                continue
        elif scope == "urgent":
            if done or due is None:
                continue
            if (due - today).days > 3:
                continue
        result.append(row)
    return result


def sort_schedules(rows: list[dict]) -> list[dict]:
    """미완료를 먼저, 마감일이 빠른 순으로 정렬합니다."""
    def key(row):
        due = row.get("due_date") or "9999-12-31"
        return (1 if row.get("status") == "완료" else 0, due, row.get("id") or 0)

    return sorted(rows, key=key)
