"""팀원 관리 — 마우스로 쓰는 GUI 데스크톱 앱 (tkinter/ttk).

터미널 명령 대신 화면에서 클릭으로 팀원을 관리합니다.

실행 방법 (가장 쉬운 순서)
1. ``apps/team-manager/실행하기.bat`` 을 더블클릭 (Windows)
2. ``apps/team-manager/gui_app.py`` 를 VS Code에서 열고 오른쪽 위 ▷ 버튼
3. 터미널에서 ``python gui_app.py``

구성
- 왼쪽: 파트 필터 · 검색 · 팀원 목록 · 실행 버튼 4개
- 오른쪽: 선택한 팀원의 6개 탭 (기본정보&R&R / KPI / 1on1 / 스킬 / 근태·건강 / 특이사항)
- 저장은 모두 ``data/employees.json`` 에 바로 반영됩니다.

tkinter는 파이썬 기본 포함이라 따로 설치할 것이 없습니다.
(단, 서버용 리눅스처럼 tkinter가 빠진 파이썬에서는 이 모듈이 자리표시자로만
불러와지고 ``main()`` 이 안내 문구를 출력합니다.)
"""

from __future__ import annotations

import os
import platform
import subprocess
from datetime import date
from pathlib import Path
from typing import Any, Sequence

try:  # tkinter는 표준 포함이지만, 일부 리눅스 배포판의 파이썬에는 빠져 있습니다.
    import tkinter as tk
    from tkinter import filedialog, font as tkfont, messagebox, ttk

    TK_AVAILABLE = True
    TK_IMPORT_ERROR = ""
except Exception as _tk_error:  # pragma: no cover - tkinter 없는 환경
    tk = None  # type: ignore[assignment]
    ttk = None  # type: ignore[assignment]
    tkfont = None  # type: ignore[assignment]
    filedialog = None  # type: ignore[assignment]
    messagebox = None  # type: ignore[assignment]
    TK_AVAILABLE = False
    TK_IMPORT_ERROR = str(_tk_error)

from .i18n import (
    LANGUAGE_LABELS,
    LANG_KO,
    LANG_ZH,
    get_language,
    set_language,
    tr,
    tf,
)
from .models import (
    ACTION_STATUSES,
    DEFAULT_EVAL_PERIOD,
    EVAL_PERIODS,
    EVAL_PERIOD_ORDER,
    GRADES,
    KPI_CALC_MODES,
    LEAVE_KINDS,
    LEAVE_STATUSES,
    NOTE_CATEGORIES,
    ONEOONE_KINDS,
    ROLE_KINDS,
    SKILL_LEVELS,
    ActionItem,
    AttendanceRecord,
    Employee,
    KPIItem,
    LeaveRecord,
    MonthlyKPI,
    OneOnOneLog,
    RoleAssignment,
    SkillItem,
    TimelineNote,
    compute_leave_days,
    grade_of,
    period_months,
    to_date,
)
from .sample_data import build_sample_employees
from .storage import DEFAULT_DATA_PATH, DuplicateEmployee, EmployeeStore

# --- 앱 기본값 ---------------------------------------------------------------

TEAM_NAME = "생산지원팀"
MANAGER = "신동만"
OUTPUT_DIR = Path(__file__).resolve().parent.parent / "output"
PART_ALL = "전체 파트"

POSITIONS = ("사원", "주임", "대리", "과장", "차장", "부장", "파트장", "팀장")
EMPLOYMENT_TYPES = ("정규", "계약", "파견", "인턴")
SKILL_CATEGORIES = ("직무", "언어")
GRADE_CHOICES = ("",) + GRADES

# --- 색 ---------------------------------------------------------------------

NAVY = "#1E3A5F"
NAVY_DEEP = "#14263F"
NAVY_MID = "#27496F"
NAVY_SOFT = "#33587F"
SLATE = "#F4F6F9"
CARD = "#FFFFFF"
LINE = "#DCE3ED"
INK = "#1F2A37"
MUTED = "#6B7A90"
ACCENT = "#2F6FED"
OK = "#1B7F5A"
WARN = "#B45309"
DANGER = "#B42318"
VIOLET = "#6D4AA6"

CATEGORY_COLORS = {
    "칭찬": OK,
    "지도": WARN,
    "경조사": VIOLET,
    "컨디션": DANGER,
    "기타": MUTED,
}

TAB_TITLES = (
    "① 기본정보 & R&R",
    "② KPI & 성과",
    "③ 1on1 면담",
    "④ 스킬 & 역량",
    "⑤ 근태 & 건강",
    "⑥ 특이사항",
)

# --- 디자인 토큰 -------------------------------------------------------------
# 화면 전체가 이 값만 씁니다. 새 크기·새 간격을 만들지 마세요.
#
# 글자 4단계
FONT_TITLE_PT = 15     # 화면 제목 · 팀원 이름 · 모달 제목 (Bold)
FONT_SECTION_PT = 11   # 섹션 제목 · 요약 문구 · 칩 값 (Bold)
FONT_BODY_PT = 10      # 본문 · 표 내용 · 버튼 · 입력칸 (표 헤더는 Bold)
FONT_SMALL_PT = 9      # 라벨 · 보조 설명 · 힌트
#
# 간격(px, 96dpi 기준 — DPI 배율만큼 자동으로 커집니다)
ROW_HEIGHT = 32        # 모든 표의 행 높이
PAD_SECTION = 14       # 카드(섹션) 안쪽 여백
GAP_SECTION = 12       # 섹션과 섹션 사이
GAP_GRID = 8           # 같은 섹션 안 위젯 사이
GAP_PAGE = 18          # 탭·화면 바깥 여백
BUTTON_PAD = (14, 7)   # 모든 버튼의 안쪽 여백
FIELD_MIN = 92         # 입력칸 라벨 열의 최소 폭
FIELD_PAD_Y = 3        # 입력칸 위아래 여백
FIELD_CHARS = 24       # 입력칸 기본 글자 폭
TOOLBAR_HEIGHT = 38    # 상단 툴바(요약 + 버튼) 높이 — 6개 탭 공통

# 표 정렬 규칙: 글자=w(왼쪽) · 숫자=e(오른쪽) · 날짜/등급/상태=center


# --- 화면 없이도 쓸 수 있는 도우미 -------------------------------------------


def to_number(value: Any) -> float | None:
    """'12.5', '1,200', '85%' 같은 입력을 float로. 비었거나 숫자가 아니면 None."""
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).replace(",", "").replace("%", "").strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def number_text(number: float | None, unit: str = "", default: str = "—") -> str:
    """숫자를 '92%' 처럼 보기 좋게. 값이 없으면 default."""
    if number is None:
        return default
    if unit == "%":
        return f"{number:g}%"
    return f"{number:g}{unit}" if unit else f"{number:g}"


def value_text(text: str, number: float | None, unit: str = "") -> str:
    """직접 쓴 설명(text)이 있으면 그것을, 없으면 숫자+단위를 보여 줍니다."""
    if text:
        return text
    return number_text(number, unit)


def needs_sample_data(store: EmployeeStore) -> bool:
    """처음 실행이라 예시 데이터를 권해도 되는 상태인가."""
    return len(store) == 0


def part_filter_values(store: EmployeeStore) -> list[str]:
    """파트 필터 콤보박스에 넣을 값 (전체 + 실제 파트)."""
    return [PART_ALL, *store.parts().keys()]


def part_choices(store: EmployeeStore) -> list[str]:
    """팀원 추가·수정 때 고를 수 있는 파트 목록."""
    known = list(store.parts().keys())
    for name in ("생산관리파트", "기술파트"):
        if name not in known:
            known.append(name)
    return known


def employee_row_values(emp: Employee) -> tuple[str, str, str]:
    """사이드바 목록 한 줄: (이름, 파트·직급, KPI)."""
    meta = " · ".join(tr(part) for part in (emp.part, emp.position) if part)
    score = emp.kpi_score
    return (emp.name or emp.emp_id, meta or "—", "—" if score is None else f"{score:.0f}%")


def one_on_one_gap_text(emp: Employee) -> str:
    gap = emp.days_since_one_on_one
    if gap is None:
        return tr("기록 없음")
    if gap <= 0:
        return tr("오늘")
    return tf("{n}일 전", n=gap)


def leave_remaining_text(emp: Employee) -> str:
    remaining = emp.current_annual_remaining
    if remaining is None:
        return "—"
    return tf("{n}일", n=f"{remaining:g}")


def stat_chips(emp: Employee, period: str | None = None) -> list[tuple[str, str, str]]:
    """상단 요약 칩: (제목, 값, 색) 목록. period 를 주면 그 기간 기준 KPI 달성률."""
    score = emp.kpi_score_for(period) if period else emp.kpi_score
    chips = [
        (tr("KPI 달성률"), "—" if score is None else f"{score:.1f}%", tone_of(score)),
        (tr("최근 1on1"), one_on_one_gap_text(emp), "ink"),
        (tr("미완료 Action"), tf("{n}건", n=len(emp.open_actions)), "ink"),
        (tr("연차 잔여"), leave_remaining_text(emp), "ink"),
    ]
    return chips


def _tags(tag: str) -> tuple[str, ...]:
    """ttk Treeview 태그는 빈 문자열이면 넣지 않습니다."""
    return (tag,) if tag else ()


def tone_of(score: float | None) -> str:
    """달성률에 따른 색 이름."""
    if score is None:
        return "muted"
    if score >= 100:
        return "ok"
    if score < 80:
        return "danger"
    return "ink"


def kpi_rows(emp: Employee) -> list[tuple[str, str, str, str, str, str]]:
    """KPI 표 한 줄씩: KPI / 가중치 / 목표 / 실적 / 달성률 / 등급."""
    rows: list[tuple[str, str, str, str, str, str]] = []
    for kpi in emp.kpis:
        achievement = kpi.achievement
        rows.append(
            (
                kpi.name or tr("(이름 없음)"),
                number_text(kpi.weight, "%") if kpi.weight else "—",
                value_text(kpi.target, kpi.target_value, kpi.unit),
                value_text(kpi.actual, kpi.actual_value, kpi.unit),
                "—" if achievement is None else f"{achievement:.1f}%",
                kpi.grade or "—",
            )
        )
    return rows


# --- KPI 평가 기간(분기·반기·연간) 도우미 -----------------------------------

PERIOD_CARD_BG = "#F6F8FC"      # 기간 카드 바탕
PERIOD_CARD_ON = "#E8F0FF"      # 선택한 기간 카드 바탕
PERIOD_TINT = "#EEF3FA"         # 월별 표에서 선택 기간의 달 바탕


def period_label(period: str) -> str:
    """'연간 (1~12월)' 처럼 기간 이름과 개월 범위를 함께 보여 줍니다."""
    months = period_months(period)
    return tf("{name} ({start}~{end}월)", name=tr(period), start=months[0], end=months[-1])


def period_choices() -> list[str]:
    """평가 기간 콤보·카드에 쓰는 표시 이름 목록(분기 → 반기 → 연간)."""
    return [period_label(period) for period in EVAL_PERIOD_ORDER]


def period_from_label(label: str) -> str:
    """화면에 보이는 기간 이름을 저장값(한국어)으로."""
    text = str(label or "")
    for period in EVAL_PERIOD_ORDER:
        if text == period or text.startswith(tr(period)):
            return period
    return DEFAULT_EVAL_PERIOD


def mode_text(kpi: KPIItem) -> str:
    """측정 방식 — 선택 사항(낮을수록 좋은 지표)까지 한 칸에."""
    label = tr(kpi.calc_mode)
    if kpi.lower_is_better:
        return tf("{mode} · 낮을수록 좋음", mode=label)
    return label


def mode_column_text(kpi: KPIItem) -> str:
    """표의 좁은 칸용 — 낮을수록 좋은 지표는 ↓ 로 표시."""
    return f"{tr(kpi.calc_mode)} ↓" if kpi.lower_is_better else tr(kpi.calc_mode)


def delta_text(delta: float | None, compact: bool = False) -> str:
    """직전 기간 대비 변동 — '▲ +4.2%p' / '▼ -3.5%p' / '-'.

    ``compact=True`` 는 좁은 칸(월별 표)용으로 '▲+4.2' 처럼 짧게 씁니다.
    """
    if delta is None:
        return "—"
    value = round(delta, 1)
    if value == 0:
        return "-"
    arrow = "▲" if value > 0 else "▼"
    if compact:
        return f"{arrow}{value:+.1f}"
    return f"{arrow} {value:+.1f}%p"


def delta_tone(delta: float | None) -> str:
    """변동 색 — 상승 up, 하락 down, 변화 없음·자료 없음 flat."""
    if delta is None or round(delta, 1) == 0:
        return "flat"
    return "up" if delta > 0 else "down"


def period_target_text(kpi: KPIItem, period: str) -> str:
    """표의 '목표' 칸 — 수량산출은 기간 목표 합계를 보여 줍니다."""
    stats = kpi.period_stats(period)
    if stats["source"] == "monthly" and kpi.calc_mode == "수량산출" and stats["target_sum"]:
        return f"{stats['target_sum']:g}{kpi.unit}"
    return value_text(kpi.target, kpi.target_value, kpi.unit)


def period_actual_text(kpi: KPIItem, period: str) -> str:
    """표의 '실적(기간 집계)' 칸 — 측정 방식에 따라 보여 주는 값이 다릅니다."""
    stats = kpi.period_stats(period)
    if stats["source"] == "monthly":
        if kpi.calc_mode == "수량산출" and stats["target_sum"]:
            return f"{stats['actual_sum']:g} / {stats['target_sum']:g}{kpi.unit}"
        if kpi.calc_mode == "진척률" and stats["last_month"]:
            return tf("{month}월 누적 {rate}%", month=stats["last_month"], rate=f"{stats['last_rate']:.1f}")
        return tf("{count}개월 평균", count=stats["count"])
    return value_text(kpi.actual, kpi.actual_value, kpi.unit)


def kpi_rows_for(emp: Employee, period: str = DEFAULT_EVAL_PERIOD) -> list[tuple[str, ...]]:
    """선택 기간 기준 KPI 표 한 줄: KPI / 측정 방식 / 가중치 / 목표 / 실적 / 달성률 / 등급."""
    rows: list[tuple[str, ...]] = []
    for kpi in emp.kpis:
        rate = kpi.period_achievement(period)
        rows.append(
            (
                kpi.name or tr("(이름 없음)"),
                mode_column_text(kpi),
                number_text(kpi.weight, "%") if kpi.weight else "—",
                period_target_text(kpi, period),
                period_actual_text(kpi, period),
                "—" if rate is None else f"{rate:.1f}%",
                kpi.period_grade(period) or "—",
            )
        )
    return rows


def kpi_period_summary(emp: Employee, period: str = DEFAULT_EVAL_PERIOD) -> dict[str, Any]:
    """상단 요약 — 선택 기간의 가중 평균·종합 등급."""
    score = emp.kpi_score_for(period)
    return {
        "period": period,
        "score": score,
        "score_text": "—" if score is None else f"{score:.1f}%",
        "grade": grade_of(score) or "—",
        "count": len(emp.kpis),
        "weight_sum": sum(kpi.weight for kpi in emp.kpis),
    }


def monthly_trend(kpi: KPIItem) -> list[dict[str, Any]]:
    """1~12월 추이 — 달성률과 전월 대비 변동."""
    rates = kpi.monthly_rates()
    rows: list[dict[str, Any]] = []
    previous: float | None = None
    for month in range(1, 13):
        rate = rates.get(month)
        row = kpi.month_of(month)
        delta = round(rate - previous, 1) if rate is not None and previous is not None else None
        rows.append(
            {
                "month": month,
                "target": None if row is None else row.target,
                "actual": None if row is None else row.actual,
                "rate": rate,
                "delta": delta,
                "note": "" if row is None else row.note,
            }
        )
        if rate is not None:
            previous = rate
    return rows


def period_rule_text(kpi: KPIItem) -> str:
    """측정 방식별 계산 규칙 한 줄(화면 안내)."""
    if kpi.calc_mode == "진척률":
        return tr("선택 기간에서 마지막으로 입력한 달의 누적 진척률이 달성률입니다.")
    if kpi.calc_mode == "수량산출":
        return tr("선택 기간의 목표 합계 대비 실적 합계로 달성률을 계산합니다.")
    return tr("선택 기간에 입력한 달들의 평균 달성률입니다.")


def kpi_summary(emp: Employee) -> dict[str, Any]:
    score = emp.kpi_score
    return {
        "score": score,
        "score_text": "—" if score is None else f"{score:.1f}%",
        "count": len(emp.kpis),
        "weight_sum": sum(kpi.weight for kpi in emp.kpis),
    }


def role_rows(emp: Employee) -> list[tuple[str, str, str, str]]:
    """R&R 표 한 줄씩: 구분 / 업무 영역 / 내용 / 대체 대상."""
    return [
        (tr(role.kind), role.area or "—", role.detail or "", role.backup_for or "")
        for role in emp.roles
    ]


def one_on_one_rows(emp: Employee) -> list[tuple[int, str, str, str]]:
    """1on1 목록(최근 면담이 위): (원본 인덱스, 날짜, 유형, 주제)."""
    ordered = sorted(
        enumerate(emp.one_on_ones),
        key=lambda pair: (to_date(pair[1].date) or date.min, pair[0]),
        reverse=True,
    )
    return [
        (index, log.date or "—", tr(log.kind) or "—", log.topic or tr("(주제 없음)"))
        for index, log in ordered
    ]


def action_rows(log: OneOnOneLog) -> list[tuple[str, str, str]]:
    return [(item.text, item.due or "—", tr(item.status)) for item in log.action_items]


def skill_rows(emp: Employee) -> list[tuple[str, str, str, str]]:
    """역량 표: 구분 / 역량 / 숙련도 / 비고."""
    rows = []
    for skill in emp.skills:
        rows.append(
            (
                tr(skill.category),
                skill.name or "—",
                tf(
                    "{level}단계 · {label}",
                    level=skill.level,
                    label=tr(SKILL_LEVELS.get(skill.level, "")),
                ),
                skill.note or "",
            )
        )
    return rows


def timeline_rows(emp: Employee) -> list[tuple[int, str, str, str, str]]:
    """특이사항(최근이 위): (원본 인덱스, 날짜, 구분, 제목, 후속 조치)."""
    ordered = sorted(
        enumerate(emp.timeline),
        key=lambda pair: (to_date(pair[1].date) or date.min, pair[0]),
        reverse=True,
    )
    return [
        (index, note.date or "—", tr(note.category), note.title or "—", note.follow_up or "")
        for index, note in ordered
    ]


def attendance_values(record: AttendanceRecord | None) -> dict[str, str]:
    """근태 입력칸에 채울 값."""
    if record is None:
        return {
            "annual_granted": "",
            "annual_used": "",
            "overtime_hours": "",
            "holiday_work_days": "",
            "business_trips": "",
            "note": "",
        }
    return {
        "annual_granted": number_text(record.annual_granted, "", ""),
        "annual_used": number_text(record.annual_used, "", ""),
        "overtime_hours": number_text(record.overtime_hours, "", ""),
        "holiday_work_days": number_text(record.holiday_work_days, "", ""),
        "business_trips": number_text(float(record.business_trips), "", ""),
        "note": record.note,
    }


def attendance_periods(emp: Employee) -> list[str]:
    """근태 기간 콤보 값 (기존 기간 + 올해)."""
    periods = sorted({record.period for record in emp.attendance if record.period}, reverse=True)
    this_year = str(date.today().year)
    if this_year not in periods:
        periods.insert(0, this_year)
    return periods


def condition_notes(emp: Employee, limit: int = 3) -> list[tuple[str, str]]:
    """최근 '컨디션' 특이사항 (날짜, 제목)."""
    rows = [note for note in emp.timeline if note.category == "컨디션"]
    rows.sort(key=lambda note: to_date(note.date) or date.min, reverse=True)
    return [(note.date or "—", note.title or note.detail[:30]) for note in rows[:limit]]


# --- 연차 사용 내역 도우미 ---------------------------------------------------


def leave_table_rows(emp: Employee, period: str | None = None) -> list[tuple[str, str, str, str, str]]:
    """연차 사용 내역 표: (기간, 유형, 일수, 사유, 상태)."""
    records = (
        emp.leaves_in_period(period)
        if period
        else sorted(emp.leave_records, key=lambda r: r.start_date, reverse=True)
    )
    return [
        (record.period_text or "—", tr(record.kind), f"{record.days:g}", record.reason or "", tr(record.status))
        for record in records
    ]


def leave_id_rows(emp: Employee, period: str | None = None) -> list[LeaveRecord]:
    """표의 행 순서와 같은 연차 내역 목록(선택한 행의 실제 기록)."""
    records = (
        emp.leaves_in_period(period)
        if period
        else sorted(emp.leave_records, key=lambda r: r.start_date, reverse=True)
    )
    return records


def leave_summary(emp: Employee, period: str) -> dict[str, Any]:
    """연차 내역 합계(승인 반영·사용 합계·잔여)."""
    record = next((item for item in emp.attendance if item.period == period), None)
    records = emp.leaves_in_period(period)
    approved = emp.approved_leave_days(period)
    return {
        "count": len(records),
        "approved": approved,
        "granted": record.annual_granted if record else 0.0,
        "used": emp.attendance_used_total(record) if record else approved,
        "remaining": emp.attendance_remaining_total(record) if record else -approved,
        "has_record": record is not None,
    }


def period_default() -> str:
    """KPI 평가 기간 기본값 (예: 2026 하반기)."""
    return tf("{year} 하반기", year=date.today().year)


def default_excel_path() -> Path:
    return OUTPUT_DIR / "팀원_종합_관리문서.xlsx"


def default_card_dir() -> Path:
    return OUTPUT_DIR / "cards"


def open_path(path: str | Path) -> bool:
    """탐색기·파인더로 파일을 엽니다. 성공하면 True."""
    target = str(path)
    system = platform.system()
    try:
        if system == "Windows":
            os.startfile(target)  # type: ignore[attr-defined]
        elif system == "Darwin":
            subprocess.Popen(["open", target])
        else:
            subprocess.Popen(["xdg-open", target])
        return True
    except Exception:
        return False


def _enable_windows_dpi() -> None:
    """윈도우 고해상도 화면에서 글자가 흐려지지 않게 (Tk 창 생성 전에 호출).

    배율 자체는 창을 만든 뒤 ``TeamManagerApp._setup_scale()`` 이 읽어서
    글자와 행 높이·여백에 똑같이 적용합니다.
    """
    if platform.system() != "Windows":
        return
    try:  # pragma: no cover - Windows 전용
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # type: ignore[attr-defined]
    except Exception:
        try:  # pragma: no cover
            import ctypes

            ctypes.windll.user32.SetProcessDPIAware()  # type: ignore[attr-defined]
        except Exception:
            pass


# --- tkinter가 없는 환경에서도 import 되도록 하는 기본 클래스 -----------------

_AppBase = tk.Tk if TK_AVAILABLE else object
_DialogBase = tk.Toplevel if TK_AVAILABLE else object


# --- 공용 위젯 ---------------------------------------------------------------


class ScrollArea(ttk.Frame if TK_AVAILABLE else object):
    """세로 스크롤 영역. ``inner`` 프레임에 내용을 넣으면 됩니다."""

    def __init__(self, master: Any, background: str = CARD) -> None:
        super().__init__(master, style="Card.TFrame")
        self.canvas = tk.Canvas(self, background=background, highlightthickness=0, borderwidth=0)
        self.vbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas, style="Card.TFrame")
        self._window = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self.vbar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.vbar.pack(side="right", fill="y")
        self.inner.bind("<Configure>", self._on_inner_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        for widget in (self.canvas, self.inner):
            widget.bind("<Enter>", self._bind_wheel, add="+")
            widget.bind("<Leave>", self._unbind_wheel, add="+")

    # --- 내부 -------------------------------------------------------------

    def _on_inner_configure(self, _event: Any = None) -> None:
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas_configure(self, event: Any) -> None:
        self.canvas.itemconfigure(self._window, width=event.width)

    def _bind_wheel(self, _event: Any = None) -> None:
        self.canvas.bind_all("<MouseWheel>", self._on_wheel)
        self.canvas.bind_all("<Button-4>", self._on_wheel)
        self.canvas.bind_all("<Button-5>", self._on_wheel)

    def _unbind_wheel(self, _event: Any = None) -> None:
        self.canvas.unbind_all("<MouseWheel>")
        self.canvas.unbind_all("<Button-4>")
        self.canvas.unbind_all("<Button-5>")

    def _on_wheel(self, event: Any) -> str:
        number = getattr(event, "num", None)
        if number == 4:
            step = -1
        elif number == 5:
            step = 1
        else:
            step = -1 if getattr(event, "delta", 0) > 0 else 1
        self.canvas.yview_scroll(step, "units")
        return "break"


class FieldDialog(_DialogBase):
    """입력 항목을 받아 dict로 돌려주는 모달 창.

    ``fields`` 는 아래 형태의 dict 목록입니다::

        {"key": "name", "label": "이름", "kind": "entry",   # entry|combo|text|number
         "values": [...], "default": "", "required": True,
         "width": 26, "height": 3, "hint": "도움말"}

    사용::

        data = FieldDialog.show(self, "팀원 추가", fields)
        if data is None:      # 취소
            ...

    라벨 폭·입력칸 폭·힌트 위치·버튼 배치는 모든 모달에서 같습니다.
    항목이 많아 화면 높이를 넘으면 입력 영역만 스크롤되고, 창 밖으로 잘리지 않습니다.
    """

    def __init__(
        self,
        master: Any,
        title: str,
        fields: Sequence[dict[str, Any]],
        intro: str = "",
        ok_text: str = "",
        width: int = 600,
        on_change: Any = None,
    ) -> None:
        super().__init__(master)
        self.result: dict[str, str] | None = None
        self._fields = list(fields)
        self._vars: dict[str, Any] = {}
        self._texts: dict[str, Any] = {}
        self._aliases: dict[str, dict[str, str]] = {}
        self._on_change = on_change
        self._silent = False
        self._font_body = (self._pick_family(), FONT_BODY_PT)
        if not ok_text:
            ok_text = tr("저장")
        try:
            self._scale = max(1.0, min(3.0, float(self.winfo_fpixels("1i")) / 96.0))
        except Exception:  # pragma: no cover
            self._scale = 1.0

        self.title(tr(title))
        self.configure(background=CARD)
        self.resizable(False, False)
        self.transient(master)

        pad = self.px(22)
        body = ttk.Frame(
            self, style="Card.TFrame",
            padding=(pad, pad, pad, pad - self.px(4)),
        )
        body.pack(fill="both", expand=True)

        ttk.Label(body, text=tr(title), style="H1.TLabel").pack(anchor="w")
        if intro:
            ttk.Label(
                body,
                text=tr(intro),
                style="MutedOnCard.TLabel",
                justify="left",
                wraplength=self.px(560),
            ).pack(anchor="w", pady=(self.px(6), self.px(12)))
        else:
            ttk.Frame(body, style="Card.TFrame", height=self.px(10)).pack()

        holder = ttk.Frame(body, style="Card.TFrame")
        holder.pack(fill="both", expand=True)
        holder.grid_columnconfigure(0, weight=1)
        holder.grid_rowconfigure(0, weight=1)

        self._canvas = tk.Canvas(
            holder, background=CARD, highlightthickness=0, borderwidth=0, height=self.px(20)
        )
        self._vbar = ttk.Scrollbar(holder, orient="vertical", command=self._canvas.yview)
        self._canvas.configure(yscrollcommand=self._vbar.set)
        self._canvas.grid(row=0, column=0, sticky="nsew")

        form = ttk.Frame(self._canvas, style="Card.TFrame")
        self._form = form
        self._window = self._canvas.create_window((0, 0), window=form, anchor="nw")
        form.bind(
            "<Configure>",
            lambda _event: self._canvas.configure(scrollregion=self._canvas.bbox("all")),
        )
        self._canvas.bind(
            "<Configure>", lambda event: self._canvas.itemconfigure(self._window, width=event.width)
        )

        form.grid_columnconfigure(0, minsize=self.px(116))
        form.grid_columnconfigure(1, minsize=self.px(260))

        first_entry: Any = None
        for row, spec in enumerate(self._fields):
            key = str(spec["key"])
            kind = str(spec.get("kind", "entry"))
            label = tr(str(spec.get("label", key)))
            ttk.Label(
                form,
                text=label + (" *" if spec.get("required") else ""),
                style="FieldLabel.TLabel",
            ).grid(
                row=row, column=0, sticky="nw" if kind == "text" else "w",
                padx=(0, self.px(12)), pady=(self.px(7), self.px(7)),
            )
            default = str(spec.get("default", ""))
            if kind == "text":
                widget = tk.Text(
                    form,
                    height=int(spec.get("height", 3)),
                    width=34,
                    wrap="word",
                    font=self._body_font(),
                    background="#FFFFFF",
                    foreground=INK,
                    relief="flat",
                    highlightthickness=1,
                    highlightbackground=LINE,
                    highlightcolor=ACCENT,
                    insertbackground=INK,
                    padx=self.px(10),
                    pady=self.px(8),
                )
                widget.insert("1.0", default)
                self._texts[key] = widget
            elif kind in ("combo", "select"):
                options = [self._option_pair(value) for value in spec.get("values", [])]
                displays = [display for display, _canonical in options]
                self._aliases[key] = {display: canonical for display, canonical in options}
                if default and default not in displays:
                    matched = next((d for d, c in options if c == default), "")
                    default = matched or tr(default)
                var = tk.StringVar(value=default)
                widget = ttk.Combobox(
                    form,
                    textvariable=var,
                    values=displays,
                    state="readonly" if spec.get("readonly", True) else "normal",
                    width=30,
                    font=self._body_font(),
                )
                self._vars[key] = var
                if first_entry is None:
                    first_entry = widget
            elif kind == "check":
                var = tk.BooleanVar(
                    value=str(default).strip().lower() in ("true", "1", "yes", "y", "예")
                )
                widget = ttk.Checkbutton(
                    form,
                    variable=var,
                    text=tr(str(spec.get("caption", ""))),
                    style="Card.TCheckbutton",
                )
                self._vars[key] = var
            else:
                var = tk.StringVar(value=default)
                widget = ttk.Entry(form, textvariable=var, width=30, font=self._body_font())
                self._vars[key] = var
                if first_entry is None:
                    first_entry = widget

            widget.grid(
                row=row, column=1, sticky="w" if kind == "check" else "ew",
                pady=(self.px(7), self.px(7)),
            )
            hint = str(spec.get("hint", ""))
            if hint:
                ttk.Label(
                    form, text=tr(hint), style="Hint.TLabel", justify="left",
                    wraplength=self.px(200),
                ).grid(
                    row=row, column=2, sticky="nw" if kind == "text" else "w",
                    padx=(self.px(12), 0),
                )

        buttons = ttk.Frame(body, style="Card.TFrame")
        buttons.pack(fill="x", pady=(self.px(14), 0))
        ttk.Button(buttons, text=tr("취소"), command=self._cancel, style="Ghost.TButton").pack(
            side="right"
        )
        ttk.Button(buttons, text=ok_text, command=self._ok, style="Primary.TButton").pack(
            side="right", padx=(0, self.px(8))
        )

        if self._on_change is not None:
            for var in self._vars.values():
                var.trace_add("write", lambda *_args: self._notify())
            try:
                self._on_change(self)
            except Exception:  # pragma: no cover - 자동 계산 실패가 창을 막지 않게
                pass

        self.protocol("WM_DELETE_WINDOW", self._cancel)
        self.bind("<Escape>", lambda _event: self._cancel())
        self._fit(master, width)
        for widget in self._wheel_targets(self._form):
            for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                widget.bind(sequence, self._on_wheel, add="+")
        if first_entry is not None:
            first_entry.focus_set()
        self.grab_set()

    # --- 내부 -------------------------------------------------------------

    @staticmethod
    def _option_pair(value: Any) -> tuple[str, str]:
        """콤보 값 — (보이는 글자, 저장할 값). 문자열만 주면 둘이 같습니다."""
        if isinstance(value, (tuple, list)) and len(value) == 2:
            return str(value[0]), str(value[1])
        return str(value), str(value)

    def snapshot(self) -> dict[str, str]:
        """지금 입력된 값(저장할 값 기준)."""
        return self._collect()

    def set_value(self, key: str, value: str) -> None:
        """값을 프로그램으로 채웁니다(자동 계산용 — 변경 콜백은 다시 부르지 않음)."""
        self._silent = True
        try:
            if key in self._vars:
                self._vars[key].set(value)
            elif key in self._texts:
                self._texts[key].delete("1.0", "end")
                self._texts[key].insert("1.0", value)
        finally:
            self._silent = False

    def _notify(self) -> None:
        if self._silent or self._on_change is None:
            return
        try:
            self._on_change(self)
        except Exception:  # pragma: no cover - 자동 계산 실패가 저장을 막지 않게
            pass

    def px(self, value: float) -> int:
        """96dpi 기준 픽셀 값을 이 창의 DPI 배율로 환산합니다."""
        return int(round(value * getattr(self, "_scale", 1.0)))

    def _pick_family(self) -> str:
        try:
            available = set(tkfont.families(self))
        except Exception:  # pragma: no cover
            available = set()
        for name in (
            "Malgun Gothic", "맑은 고딕", "Microsoft YaHei", "微软雅黑", "PingFang SC",
            "Segoe UI", "Apple SD Gothic Neo", "Noto Sans CJK KR", "Noto Sans CJK SC",
            "Noto Sans SC", "NanumGothic", "DejaVu Sans",
        ):
            if name in available:
                return name
        return "TkDefaultFont"

    def _body_font(self) -> tuple[str, int]:
        return self._font_body

    @staticmethod
    def _wheel_targets(widget: Any):  # pragma: no cover - 화면 위젯 순회
        yield widget
        for child in widget.winfo_children():
            yield from FieldDialog._wheel_targets(child)

    def _on_wheel(self, event: Any) -> str:
        if self._vbar.winfo_ismapped():
            number = getattr(event, "num", None)
            if number == 4:
                step = -1
            elif number == 5:
                step = 1
            else:
                step = -1 if getattr(event, "delta", 0) > 0 else 1
            self._canvas.yview_scroll(step, "units")
        return "break"

    def _fit(self, master: Any, preferred_width: int) -> None:
        """내용에 맞춰 창 크기를 정합니다. 힌트가 잘리거나 버튼이 가려지지 않게."""
        self.update_idletasks()
        form_width = self._form.winfo_reqwidth()
        form_height = self._form.winfo_reqheight()
        other_height = self.winfo_reqheight() - self._canvas.winfo_reqheight()

        try:
            screen_height = self.winfo_screenheight()
            screen_width = self.winfo_screenwidth()
        except Exception:  # pragma: no cover - 화면 정보가 없는 환경
            screen_height, screen_width = 900, 1400
        max_height = screen_height - 140
        need_height = other_height + form_height
        scroll = need_height > max_height
        canvas_height = max(160, max_height - other_height) if scroll else form_height

        if scroll:
            self._vbar.grid(row=0, column=1, sticky="ns")
        self._canvas.configure(width=form_width, height=canvas_height)
        self._canvas.itemconfigure(self._window, width=form_width)
        self.update_idletasks()

        final_width = max(preferred_width, self.winfo_reqwidth())
        final_height = other_height + canvas_height

        try:
            x = master.winfo_rootx() + max(0, (master.winfo_width() - final_width) // 2)
            y = master.winfo_rooty() + max(0, (master.winfo_height() - final_height) // 3)
        except Exception:
            x = y = 80
        x = max(10, min(x, screen_width - final_width - 10))
        y = max(10, min(y, screen_height - final_height - 40))
        self.geometry(f"{final_width}x{final_height}+{x}+{y}")

    def _collect(self) -> dict[str, str]:
        data: dict[str, str] = {}
        for key, var in self._vars.items():
            value = str(var.get()).strip()
            data[key] = self._aliases.get(key, {}).get(value, value)
        for key, widget in self._texts.items():
            data[key] = widget.get("1.0", "end-1c").strip()
        return data

    def _ok(self) -> None:
        data = self._collect()
        missing = [
            tr(str(spec.get("label", spec["key"])))
            for spec in self._fields
            if spec.get("required") and not data.get(str(spec["key"]))
        ]
        if missing:
            messagebox.showwarning(
                tr("확인"), tr("다음 항목을 입력해 주세요: ") + ", ".join(missing), parent=self
            )
            return
        self.result = data
        self.destroy()

    def _cancel(self) -> None:
        self.result = None
        self.destroy()

    @classmethod
    def show(
        cls,
        master: Any,
        title: str,
        fields: Sequence[dict[str, Any]],
        intro: str = "",
        ok_text: str = "",
        width: int = 600,
        on_change: Any = None,
    ) -> dict[str, str] | None:
        dialog = cls(
            master, title, fields, intro=intro, ok_text=ok_text, width=width, on_change=on_change
        )
        master.wait_window(dialog)
        return dialog.result


# --- 월별 성과 입력창 ---------------------------------------------------------


class MonthlyKpiDialog(_DialogBase):
    """한 KPI의 1~12월 성과를 한 화면에서 입력하는 창.

    `result` 는 ``{"monthly": [...], "calc_mode": "수량산출", "lower_is_better": False}``
    형태이고, 취소하면 None 입니다. 입력하는 동안 달성률·기간 집계가 바로 계산됩니다.
    """

    def __init__(
        self,
        master: Any,
        employee_name: str,
        kpi: KPIItem,
        period: str,
    ) -> None:
        super().__init__(master)
        self.result: dict[str, Any] | None = None
        self.kpi = kpi
        self.period = period
        self._targets: dict[int, Any] = {}
        self._actuals: dict[int, Any] = {}
        self._rates: dict[int, Any] = {}
        self._notes: dict[int, Any] = {}
        self._auto: dict[int, Any] = {}
        try:
            self._scale = max(1.0, min(3.0, float(self.winfo_fpixels("1i")) / 96.0))
        except Exception:  # pragma: no cover
            self._scale = 1.0
        family = "TkDefaultFont"
        for name in (
            "Malgun Gothic", "맑은 고딕", "Microsoft YaHei", "微软雅黑", "PingFang SC",
            "Segoe UI", "Apple SD Gothic Neo", "Noto Sans CJK KR", "Noto Sans CJK SC",
            "Noto Sans SC", "NanumGothic", "DejaVu Sans",
        ):
            if name in set(tkfont.families(self)):
                family = name
                break
        self.family = family
        self.font_title = (family, FONT_TITLE_PT, "bold")
        self.font_body = (family, FONT_BODY_PT)
        self.font_small = (family, FONT_SMALL_PT)

        self.title(tr("월별 성과 입력"))
        self.configure(background=CARD)
        self.resizable(False, False)
        self.transient(master)

        pad = self.px(20)
        body = ttk.Frame(self, style="Card.TFrame", padding=(pad, pad, pad, pad))
        body.pack(fill="both", expand=True)

        ttk.Label(body, text=tr("월별 성과 입력"), style="H1.TLabel").pack(anchor="w")
        ttk.Label(
            body,
            text=f"{employee_name}   ·   {kpi.name}",
            style="MutedOnCard.TLabel",
        ).pack(anchor="w", pady=(self.px(4), self.px(10)))

        mode_row = ttk.Frame(body, style="Card.TFrame")
        mode_row.pack(fill="x", pady=(0, self.px(10)))
        ttk.Label(mode_row, text=tr("측정 방식"), style="FieldLabel.TLabel").pack(side="left")
        self._mode_map = {tr(mode): mode for mode in KPI_CALC_MODES}
        self._mode_var = tk.StringVar(value=tr(kpi.calc_mode))
        mode_box = ttk.Combobox(
            mode_row,
            textvariable=self._mode_var,
            values=[tr(mode) for mode in KPI_CALC_MODES],
            state="readonly",
            width=13,
            font=self.font_body,
        )
        mode_box.pack(side="left", padx=(self.px(8), self.px(16)))
        mode_box.bind("<<ComboboxSelected>>", lambda _event: self._sync())
        self._lower_var = tk.BooleanVar(value=bool(kpi.lower_is_better))
        ttk.Checkbutton(
            mode_row,
            variable=self._lower_var,
            text=tr("낮을수록 좋은 지표"),
            style="Card.TCheckbutton",
            command=self._sync,
        ).pack(side="left")

        buttons = ttk.Frame(body, style="Card.TFrame")
        buttons.pack(side="bottom", fill="x", pady=(self.px(10), 0))
        ttk.Button(buttons, text=tr("취소"), command=self._cancel, style="Ghost.TButton").pack(
            side="right"
        )
        ttk.Button(buttons, text=tr("저장"), command=self._ok, style="Primary.TButton").pack(
            side="right", padx=(0, self.px(8))
        )

        ttk.Label(
            body,
            text=tr("달성률은 비워 두면 목표·실적으로 자동 계산됩니다. 진척률은 누적 진척률(%)을 넣으세요."),
            style="Hint.TLabel",
        ).pack(side="bottom", anchor="w")
        self.summary = ttk.Label(
            body, text="", style="MutedOnCard.TLabel", justify="left", wraplength=self.px(600)
        )
        self.summary.pack(side="bottom", anchor="w", pady=(self.px(6), self.px(4)))

        holder = ttk.Frame(body, style="Card.TFrame")
        holder.pack(fill="both", expand=True)
        self._canvas = tk.Canvas(
            holder, background=CARD, highlightthickness=0, borderwidth=0
        )
        self._vbar = ttk.Scrollbar(holder, orient="vertical", command=self._canvas.yview)
        self._canvas.configure(yscrollcommand=self._vbar.set)
        self._canvas.pack(side="left", fill="both", expand=True)
        table = tk.Frame(self._canvas, background=CARD)
        self._window = self._canvas.create_window((0, 0), window=table, anchor="nw")
        table.bind(
            "<Configure>",
            lambda _event: self._canvas.configure(scrollregion=self._canvas.bbox("all")),
        )
        self._canvas.bind(
            "<Configure>",
            lambda event: self._canvas.itemconfigure(self._window, width=event.width),
        )
        headers = ("월", "목표", "실적", "달성률(%)", "자동 계산", "비고")
        for column, text in enumerate(headers):
            tk.Label(
                table,
                text=tr(text),
                background=CARD,
                foreground=MUTED,
                font=self.font_small,
                anchor="center",
            ).grid(row=0, column=column, sticky="ew", padx=self.px(2), pady=(0, self.px(4)))

        months = set(period_months(period))
        for month in range(1, 13):
            background = PERIOD_TINT if month in months else CARD
            tk.Label(
                table,
                text=tf("{month}월", month=month),
                background=background,
                foreground=ACCENT if month in months else INK,
                font=self.font_small,
                width=5,
                anchor="center",
            ).grid(row=month, column=0, sticky="ew", padx=self.px(2))
            row = kpi.month_of(month)
            for column, (store, value) in enumerate(
                (
                    (self._targets, None if row is None else row.target),
                    (self._actuals, None if row is None else row.actual),
                    (self._rates, None if row is None else row.rate),
                ),
                start=1,
            ):
                entry = ttk.Entry(table, width=9, font=self.font_body, justify="center")
                if value is not None:
                    entry.insert(0, f"{value:g}")
                entry.grid(row=month, column=column, padx=self.px(2))
                entry.bind("<KeyRelease>", lambda _event: self._sync())
                entry.bind("<FocusOut>", lambda _event: self._sync())
                store[month] = entry
            auto = tk.Label(
                table,
                text="—",
                background=background,
                foreground=MUTED,
                font=self.font_small,
                width=8,
                anchor="center",
            )
            auto.grid(row=month, column=4, padx=self.px(2))
            self._auto[month] = auto
            note = ttk.Entry(table, width=22, font=self.font_body)
            if row is not None and row.note:
                note.insert(0, row.note)
            note.grid(row=month, column=5, padx=self.px(2))
            self._notes[month] = note
        table.grid_columnconfigure(5, weight=0)
        self._table = table
        self.update_idletasks()
        self._canvas.configure(width=table.winfo_reqwidth(), height=table.winfo_reqheight())

        self._sync()
        self.protocol("WM_DELETE_WINDOW", self._cancel)
        self.bind("<Escape>", lambda _event: self._cancel())
        self._place(master)
        self.grab_set()

    # --- 내부 -------------------------------------------------------------

    def px(self, value: float) -> int:
        return int(round(value * getattr(self, "_scale", 1.0)))

    def _mode(self) -> str:
        return self._mode_map.get(self._mode_var.get(), self.kpi.calc_mode)

    def _rows(self) -> list[MonthlyKPI]:
        rows: list[MonthlyKPI] = []
        for month in range(1, 13):
            row = MonthlyKPI(
                month=month,
                target=to_number(self._targets[month].get()),
                actual=to_number(self._actuals[month].get()),
                rate=to_number(self._rates[month].get()),
                note=self._notes[month].get().strip(),
            )
            if row.has_data:
                rows.append(row)
        return rows

    def _preview(self) -> dict[str, Any]:
        """지금 입력한 값으로 기간 집계를 미리 계산합니다."""
        payload = self.kpi.to_dict()
        payload.update(
            calc_mode=self._mode(),
            lower_is_better=bool(self._lower_var.get()),
            monthly=[row.to_dict() for row in self._rows()],
        )
        return KPIItem.from_dict(payload).period_stats(self.period)

    def _sync(self) -> None:
        for month in range(1, 13):
            row = MonthlyKPI(
                month=month,
                target=to_number(self._targets[month].get()),
                actual=to_number(self._actuals[month].get()),
                rate=to_number(self._rates[month].get()),
            )
            rate = row.achievement(bool(self._lower_var.get()))
            self._auto[month].configure(
                text="—" if rate is None else f"{rate:.1f}%",
                foreground=self._auto_color(rate),
            )
        stats = self._preview()
        parts = [tf("{period} 집계", period=tr(self.period))]
        if stats["rate"] is None:
            parts.append(tr("입력된 값이 없습니다"))
        else:
            parts.append(tf("달성률 {value}", value=f"{stats['rate']:.1f}%"))
            parts.append(tf("등급 {value}", value=grade_of(stats["rate"]) or "—"))
            if stats["target_sum"] is not None:
                parts.append(tf("목표 합 {value}", value=f"{stats['target_sum']:g}"))
            if stats["actual_sum"] is not None:
                parts.append(tf("실적 합 {value}", value=f"{stats['actual_sum']:g}"))
        self.summary.configure(text="   ·   ".join(parts))

    @staticmethod
    def _auto_color(rate: float | None) -> str:
        if rate is None:
            return MUTED
        if rate >= 100:
            return OK
        if rate < 80:
            return DANGER
        return WARN

    def _place(self, master: Any) -> None:
        self.update_idletasks()
        width = self.winfo_reqwidth()
        height = self.winfo_reqheight()
        try:
            screen_width = self.winfo_screenwidth()
            screen_height = self.winfo_screenheight()
        except Exception:  # pragma: no cover
            screen_width, screen_height = 1400, 900
        max_height = screen_height - 80
        if height > max_height:
            # 화면이 작으면 표 영역만 스크롤되고 저장·취소 버튼은 항상 보입니다.
            extra = height - self._canvas.winfo_reqheight()
            self._vbar.pack(side="right", fill="y")
            self._canvas.configure(height=max(self.px(180), max_height - extra))
            self.update_idletasks()
            height = self.winfo_reqheight()
        width = min(width, screen_width - 60)
        height = min(height, max_height)
        try:
            x = master.winfo_rootx() + max(0, (master.winfo_width() - width) // 2)
            y = master.winfo_rooty() + max(0, (master.winfo_height() - height) // 3)
        except Exception:
            x = y = 60
        x = max(10, min(x, screen_width - width - 10))
        y = max(10, min(y, screen_height - height - 40))
        self.geometry(f"{width}x{height}+{x}+{y}")

    def _ok(self) -> None:
        self.result = {
            "monthly": self._rows(),
            "calc_mode": self._mode(),
            "lower_is_better": bool(self._lower_var.get()),
        }
        self.destroy()

    def _cancel(self) -> None:
        self.result = None
        self.destroy()


# --- 메인 앱 -----------------------------------------------------------------


class TeamManagerApp(_AppBase):
    """팀원 관리 데스크톱 앱의 메인 윈도우."""

    def __init__(
        self,
        store: EmployeeStore | None = None,
        auto_prompt: bool = True,
        language: str | None = None,
    ) -> None:
        if not TK_AVAILABLE:  # pragma: no cover - tkinter 없는 환경
            raise RuntimeError(f"이 환경에는 tkinter가 없습니다: {TK_IMPORT_ERROR}")
        super().__init__()
        if language:
            set_language(language)
        self.store = store if store is not None else EmployeeStore(DEFAULT_DATA_PATH)
        self.store.load()
        self.current_id: str | None = None
        self._suspend_select = False
        self._status_job: str | None = None
        self._basic_vars: dict[str, Any] = {}
        self._basic_widgets: dict[str, Any] = {}
        self._basic_texts: dict[str, Any] = {}
        self._basic_combo_options: dict[str, list[str]] = {}
        self._chip_values: dict[str, Any] = {}
        self._part_map: dict[str, str] = {}
        self._basic_editing = False
        self._education_editing = False
        self._attendance_editing = False
        self._kpi_selected_index: int | None = None
        self.kpi_period: str = DEFAULT_EVAL_PERIOD
        self.search_var = tk.StringVar()
        self.part_var = tk.StringVar(value=tr(PART_ALL))
        self.kpi_period_var = tk.StringVar(value=period_label(DEFAULT_EVAL_PERIOD))

        self._setup_scale()
        self._setup_fonts()
        self._setup_style()
        self._build_window()
        self._build_ui()
        self._bind_keys()
        self.refresh_all(select_first=True)
        self.search_var.trace_add("write", lambda *_args: self.refresh_sidebar())

        if auto_prompt:
            self.after(120, self._first_run_prompt)

    # --- 언어 전환 ---------------------------------------------------------

    def set_language(self, lang: str) -> None:
        """화면 언어를 바꿉니다 — 화면을 같은 배치로 다시 그립니다."""
        if lang not in (LANG_KO, LANG_ZH) or lang == get_language():
            return
        part = self._canonical_part(self.part_var.get())
        query = self.search_var.get()
        current = self.current_id
        geometry = self.geometry()
        set_language(lang)
        self._basic_editing = False
        self._education_editing = False
        self._attendance_editing = False
        for widget in (getattr(self, "sidebar", None), getattr(self, "main", None)):
            if widget is not None:
                widget.destroy()
        self._build_window()
        self.geometry(geometry)
        self._build_ui()
        self.current_id = current
        self.search_var.set(query)
        self._refresh_part_values()
        self.part_var.set(tr(part))
        self.refresh_all()

    def _build_ui(self) -> None:
        self._build_sidebar()
        self._build_main()

    # --- 초기 설정 --------------------------------------------------------

    def _setup_scale(self) -> None:
        """DPI 배율을 읽어 픽셀 토큰을 같은 비율로 키웁니다.

        글자는 pt 단위라 tk scaling이 알아서 키우고, 행 높이·여백처럼 px로 적은
        값은 ``px()``로 배율을 곱해 써서 글자와 행 높이가 어긋나지 않게 합니다.
        """
        try:
            dpi = float(self.winfo_fpixels("1i"))
        except Exception:
            dpi = 96.0
        if dpi <= 0:
            dpi = 96.0
        self.dpi_scale = max(1.0, min(3.0, dpi / 96.0))
        try:
            self.tk.call("tk", "scaling", dpi / 72.0)
        except Exception:
            pass

    def px(self, value: float) -> int:
        """96dpi 기준 픽셀 값을 현재 DPI 배율로 환산합니다."""
        return int(round(value * getattr(self, "dpi_scale", 1.0)))

    def _setup_fonts(self) -> None:
        available = set(tkfont.families(self))
        chosen = "TkDefaultFont"
        for name in (
            "Malgun Gothic",
            "맑은 고딕",
            "Microsoft YaHei",
            "微软雅黑",
            "PingFang SC",
            "Segoe UI",
            "Apple SD Gothic Neo",
            "Noto Sans CJK KR",
            "Noto Sans CJK SC",
            "Noto Sans SC",
            "NanumGothic",
            "DejaVu Sans",
        ):
            if name in available:
                chosen = name
                break
        self.family = chosen
        # 글자 크기는 이 4단계만 씁니다.
        self.font_title = (chosen, FONT_TITLE_PT, "bold")
        self.font_section = (chosen, FONT_SECTION_PT, "bold")
        self.font_body = (chosen, FONT_BODY_PT)
        self.font_body_bold = (chosen, FONT_BODY_PT, "bold")
        self.font_small = (chosen, FONT_SMALL_PT)
        # 예전 이름을 쓰는 곳을 위해 같은 값을 그대로 둡니다.
        self.font_h1 = self.font_title
        self.font_h2 = self.font_section
        self.font_tiny = self.font_small

    def _setup_style(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:  # pragma: no cover
            pass

        row_height = self.px(ROW_HEIGHT)
        style.configure(".", font=self.font_body)
        style.configure("TFrame", background=SLATE)
        style.configure("TLabel", background=SLATE, foreground=INK, font=self.font_body)

        # 카드(흰 바탕) 위의 글자
        style.configure("Card.TFrame", background=CARD)
        style.configure("Card.TLabel", background=CARD, foreground=INK, font=self.font_body)
        style.configure("Card.TCheckbutton", background=CARD, foreground=INK, font=self.font_body)
        style.map("Card.TCheckbutton", background=[("active", CARD)], foreground=[("active", INK)])
        style.configure("H1.TLabel", background=CARD, foreground=NAVY, font=self.font_title)
        style.configure("H2.TLabel", background=CARD, foreground=NAVY, font=self.font_section)
        style.configure("Section.TLabel", background=CARD, foreground=NAVY, font=self.font_section)
        style.configure("MutedOnCard.TLabel", background=CARD, foreground=MUTED, font=self.font_small)
        style.configure("FieldLabel.TLabel", background=CARD, foreground="#41546F", font=self.font_small)
        style.configure("Hint.TLabel", background=CARD, foreground=MUTED, font=self.font_small)
        style.configure("Status.TLabel", background=SLATE, foreground=MUTED, font=self.font_small)

        # 상단 요약 칩
        style.configure("Chip.TFrame", background="#EEF3FA")
        style.configure("ChipValue.TLabel", background="#EEF3FA", foreground=NAVY, font=self.font_section)
        style.configure("ChipLabel.TLabel", background="#EEF3FA", foreground=MUTED, font=self.font_small)

        # 왼쪽 사이드바
        style.configure("Sidebar.TFrame", background=NAVY)
        style.configure("Sidebar.TLabel", background=NAVY, foreground="#E9EFF8", font=self.font_body)
        style.configure("SidebarTitle.TLabel", background=NAVY, foreground="#FFFFFF", font=self.font_title)
        style.configure("SidebarHint.TLabel", background=NAVY, foreground="#9DB1CC", font=self.font_small)
        style.configure("SidebarCount.TLabel", background=NAVY, foreground="#C7D5E8", font=self.font_small)

        # 버튼 — 크기(padding)와 글자 크기는 모든 버튼이 같습니다.
        button_pad = (self.px(BUTTON_PAD[0]), self.px(BUTTON_PAD[1]))
        for name, background, foreground, bordercolor, focuscolor, font in (
            ("Side.TButton", NAVY_SOFT, "#FFFFFF", NAVY_SOFT, NAVY_SOFT, self.font_body),
            ("SidePrimary.TButton", ACCENT, "#FFFFFF", ACCENT, ACCENT, self.font_body_bold),
            ("Primary.TButton", NAVY, "#FFFFFF", NAVY, NAVY, self.font_body_bold),
            ("Ghost.TButton", "#EDF1F7", "#33445C", "#C9D4E3", "#EDF1F7", self.font_body),
            ("Soft.TButton", "#EEF3FA", NAVY, LINE, "#EEF3FA", self.font_body),
            ("Danger.TButton", "#FBEEED", DANGER, "#F3D3D1", "#FBEEED", self.font_body),
        ):
            style.configure(
                name,
                background=background,
                foreground=foreground,
                bordercolor=bordercolor,
                focuscolor=focuscolor,
                padding=button_pad,
                relief="flat",
                font=font,
                anchor="center",
            )
        style.map(
            "Side.TButton",
            background=[("active", "#3E668F"), ("pressed", NAVY_MID), ("disabled", "#31465F")],
            foreground=[("disabled", "#8FA2B8")],
        )
        style.map(
            "SidePrimary.TButton",
            background=[("active", "#4A84FF"), ("pressed", "#245BD0"), ("disabled", "#43607F")],
            foreground=[("disabled", "#DCE7F5")],
        )
        style.map(
            "Primary.TButton",
            background=[("active", NAVY_MID), ("pressed", NAVY_DEEP), ("disabled", "#9AA7B8")],
            foreground=[("disabled", "#E7ECF3")],
        )
        style.map("Ghost.TButton", background=[("active", "#E1E8F2"), ("pressed", "#D6DFEC")])
        style.map("Soft.TButton", background=[("active", "#E0E9F6"), ("pressed", "#D3DEEC")])
        style.map("Danger.TButton", background=[("active", "#F6DDDB"), ("pressed", "#EFCFCC")])

        # 입력칸 — Entry·Combobox 높이와 여백을 같게
        style.configure(
            "TEntry",
            padding=(self.px(8), self.px(4)),
            font=self.font_body,
            fieldbackground="#FFFFFF",
            bordercolor=LINE,
            lightcolor=LINE,
            darkcolor=LINE,
        )
        style.configure(
            "TCombobox",
            padding=(self.px(8), self.px(4)),
            font=self.font_body,
            fieldbackground="#FFFFFF",
            bordercolor=LINE,
            lightcolor=LINE,
            darkcolor=LINE,
            arrowsize=self.px(14),
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", "#FFFFFF"), ("disabled", "#F2F4F8")],
            foreground=[("readonly", INK), ("disabled", MUTED)],
            selectbackground=[("readonly", "#FFFFFF")],
            selectforeground=[("readonly", INK)],
        )

        # 잠금 상태(조회 모드) 입력칸 — 편집만 막고 글자는 선명하게 유지
        style.configure(
            "Locked.TEntry",
            padding=(self.px(8), self.px(4)),
            font=self.font_body,
            fieldbackground="#F5F7FB",
            foreground=INK,
            bordercolor=LINE,
            lightcolor=LINE,
            darkcolor=LINE,
        )
        style.map(
            "Locked.TEntry",
            fieldbackground=[("disabled", "#F5F7FB"), ("readonly", "#F5F7FB")],
            foreground=[("disabled", INK), ("readonly", INK)],
        )
        style.configure(
            "Locked.TCombobox",
            padding=(self.px(8), self.px(4)),
            font=self.font_body,
            fieldbackground="#F5F7FB",
            foreground=INK,
            bordercolor=LINE,
            lightcolor=LINE,
            darkcolor=LINE,
            arrowsize=self.px(14),
        )
        style.map(
            "Locked.TCombobox",
            fieldbackground=[("disabled", "#F5F7FB"), ("readonly", "#F5F7FB")],
            foreground=[("disabled", INK), ("readonly", INK)],
        )

        # 표 — 행 높이·본문·헤더 글자를 모든 표에서 같게
        style.configure(
            "Treeview",
            background=CARD,
            fieldbackground=CARD,
            foreground=INK,
            borderwidth=0,
            relief="flat",
            rowheight=row_height,
            font=self.font_body,
        )
        style.configure(
            "Treeview.Heading",
            background="#E9EEF6",
            foreground="#33445C",
            font=self.font_body_bold,
            relief="flat",
            borderwidth=0,
            padding=(self.px(GAP_GRID), self.px(6)),
        )
        style.map(
            "Treeview",
            background=[("selected", "#D9E6F8")],
            foreground=[("selected", NAVY)],
        )
        style.map("Treeview.Heading", background=[("active", "#DFE7F2")])

        style.configure(
            "Side.Treeview",
            background=NAVY_MID,
            fieldbackground=NAVY_MID,
            foreground="#EAF0F8",
            borderwidth=0,
            relief="flat",
            rowheight=row_height,
            font=self.font_body,
        )
        style.configure(
            "Side.Treeview.Heading",
            background=NAVY_MID,
            foreground="#9DB1CC",
            font=self.font_body_bold,
            relief="flat",
            borderwidth=0,
            padding=(self.px(GAP_GRID), self.px(6)),
        )
        style.map(
            "Side.Treeview",
            background=[("selected", ACCENT)],
            foreground=[("selected", "#FFFFFF")],
        )
        style.layout("Side.Treeview", [(element, opts) for element, opts in style.layout("Treeview")])

        style.configure("TNotebook", background=SLATE, borderwidth=0, tabmargins=(0, self.px(4), 0, 0))
        style.configure(
            "TNotebook.Tab",
            background="#E4EAF3",
            foreground="#41546F",
            padding=(self.px(18), self.px(9)),
            font=self.font_body_bold,
            borderwidth=0,
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", CARD)],
            foreground=[("selected", NAVY)],
            expand=[("selected", (0, 0, 0, 0))],
        )
        style.configure("TSeparator", background=LINE)
        style.configure("TCheckbutton", background=CARD, foreground=INK, font=self.font_body)
        style.configure(
            "TLabelframe", background=CARD, bordercolor=LINE, lightcolor=LINE,
            darkcolor=LINE, relief="solid", borderwidth=1,
        )
        style.configure(
            "TLabelframe.Label", background=CARD, foreground=NAVY,
            font=self.font_section,
        )

    def _build_window(self) -> None:
        self.title(tf("팀원 관리 — {team}", team=tr(TEAM_NAME)))
        try:
            screen_width = self.winfo_screenwidth()
            screen_height = self.winfo_screenheight()
        except Exception:  # pragma: no cover - 화면 정보가 없는 환경
            screen_width, screen_height = self.px(1400), self.px(950)
        width = min(self.px(1300), screen_width - self.px(40))
        height = min(self.px(900), screen_height - self.px(50))
        self.geometry(f"{width}x{height}")
        self.minsize(min(self.px(1120), width), min(self.px(720), height))
        self.configure(background=SLATE)
        self.grid_columnconfigure(0, weight=0)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

    # --- 사이드바 ---------------------------------------------------------

    def _build_sidebar(self) -> None:
        side = ttk.Frame(self, style="Sidebar.TFrame", width=self.px(340))
        side.grid(row=0, column=0, sticky="nsew")
        side.grid_propagate(False)
        self.sidebar = side

        head = ttk.Frame(
            side,
            style="Sidebar.TFrame",
            padding=(self.px(GAP_PAGE), self.px(20), self.px(GAP_PAGE), self.px(8)),
        )
        head.pack(fill="x")
        ttk.Label(head, text=tr("팀원 관리"), style="SidebarTitle.TLabel").pack(anchor="w")
        ttk.Label(
            head,
            text=tf("{team} · 관리자 {manager}", team=tr(TEAM_NAME), manager=MANAGER),
            style="SidebarHint.TLabel",
        ).pack(anchor="w", pady=(self.px(6), 0))

        # 언어 전환 — 한국어 / 中文
        lang_row = ttk.Frame(head, style="Sidebar.TFrame")
        lang_row.pack(anchor="w", pady=(self.px(10), 0))
        self.lang_buttons: dict[str, Any] = {}
        for index, code in enumerate((LANG_KO, LANG_ZH)):
            active = get_language() == code
            button = ttk.Button(
                lang_row,
                text=LANGUAGE_LABELS[code],
                width=7,
                command=lambda selected=code: self.set_language(selected),
                style="SidePrimary.TButton" if active else "Side.TButton",
            )
            button.pack(side="left", padx=(0 if index == 0 else self.px(6), 0))
            self.lang_buttons[code] = button

        filters = ttk.Frame(
            side,
            style="Sidebar.TFrame",
            padding=(self.px(GAP_PAGE), self.px(4), self.px(GAP_PAGE), self.px(8)),
        )
        filters.pack(fill="x")
        ttk.Label(filters, text=tr("파트"), style="SidebarHint.TLabel").pack(anchor="w")
        part_values = part_filter_values(self.store)
        self._part_map = {tr(value): value for value in part_values}
        self.part_box = ttk.Combobox(
            filters,
            textvariable=self.part_var,
            values=[tr(value) for value in part_values],
            state="readonly",
            font=self.font_body,
        )
        self.part_box.pack(fill="x", pady=(self.px(4), self.px(GAP_SECTION)))
        self.part_box.bind("<<ComboboxSelected>>", lambda _event: self.refresh_sidebar())

        ttk.Label(
            filters, text=tr("검색 (이름 · 사번 · 업무)"), style="SidebarHint.TLabel"
        ).pack(anchor="w")
        self.search_entry = ttk.Entry(filters, textvariable=self.search_var, font=self.font_body)
        self.search_entry.pack(fill="x", pady=(self.px(4), 0))

        buttons = ttk.Frame(
            side,
            style="Sidebar.TFrame",
            padding=(self.px(GAP_PAGE), self.px(GAP_GRID), self.px(GAP_PAGE), self.px(GAP_SECTION)),
        )
        buttons.pack(side="bottom", fill="x")
        for label, command, style_name in (
            (tr("+  팀원 추가"), self.add_employee, "SidePrimary.TButton"),
            (tr("엑셀 문서 만들기"), self.export_excel, "Side.TButton"),
            (tr("HTML 카드 만들기"), self.export_cards_html, "Side.TButton"),
            (tr("예시 데이터 불러오기"), self.load_sample_data, "Side.TButton"),
        ):
            ttk.Button(buttons, text=label, command=command, style=style_name).pack(
                fill="x", pady=(0, self.px(6))
            )

        self.count_label = ttk.Label(side, text="", style="SidebarCount.TLabel")
        self.count_label.pack(side="bottom", fill="x", padx=self.px(GAP_PAGE), pady=(0, self.px(4)))

        list_area = ttk.Frame(
            side,
            style="Sidebar.TFrame",
            padding=(self.px(PAD_SECTION), self.px(4), self.px(PAD_SECTION), self.px(6)),
        )
        list_area.pack(fill="both", expand=True)
        self.employee_tree = ttk.Treeview(
            list_area,
            columns=("name", "meta", "kpi"),
            show="headings",
            style="Side.Treeview",
            selectmode="browse",
            height=14,
        )
        self.employee_tree.heading("name", text=tr("팀원"), anchor="w")
        self.employee_tree.heading("meta", text=tr("파트 · 직급"), anchor="w")
        self.employee_tree.heading("kpi", text="KPI", anchor="e")
        self.employee_tree.column("name", width=self.px(84), minwidth=self.px(60), anchor="w", stretch=False)
        self.employee_tree.column("meta", width=self.px(150), minwidth=self.px(90), anchor="w", stretch=True)
        self.employee_tree.column("kpi", width=self.px(56), minwidth=self.px(44), anchor="e", stretch=False)
        scroll = ttk.Scrollbar(list_area, orient="vertical", command=self.employee_tree.yview)
        self.employee_tree.configure(yscrollcommand=scroll.set)
        self.employee_tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.employee_tree.bind("<<TreeviewSelect>>", self._on_select_employee)

    # --- 메인 패널 ---------------------------------------------------------

    def _build_main(self) -> None:
        main = ttk.Frame(self, style="TFrame")
        main.grid(row=0, column=1, sticky="nsew")
        main.grid_columnconfigure(0, weight=1)
        main.grid_rowconfigure(1, weight=1)
        self.main = main

        header = ttk.Frame(
            main,
            style="Card.TFrame",
            padding=(self.px(22), self.px(PAD_SECTION), self.px(22), self.px(PAD_SECTION)),
        )
        header.grid(
            row=0, column=0, sticky="ew", padx=(self.px(GAP_PAGE), self.px(GAP_PAGE)),
            pady=(self.px(16), self.px(GAP_SECTION)),
        )
        header.grid_columnconfigure(0, weight=1)
        self.name_label = ttk.Label(header, text=tr("팀원을 선택해 주세요"), style="H1.TLabel")
        self.name_label.grid(row=0, column=0, sticky="w")
        self.meta_label = ttk.Label(header, text="", style="MutedOnCard.TLabel")
        self.meta_label.grid(row=1, column=0, sticky="w", pady=(self.px(4), 0))

        self.header = header
        self._meta_wrap = 0
        header.bind("<Configure>", self._fit_meta_wrap)

        chips = ttk.Frame(header, style="Card.TFrame")
        chips.grid(row=0, column=1, rowspan=2, sticky="e")
        self.chips = chips
        for index, (key, caption) in enumerate(
            (
                ("kpi", tr("KPI 달성률")),
                ("ononone", tr("최근 1on1")),
                ("action", tr("미완료 Action")),
                ("leave", tr("연차 잔여")),
            )
        ):
            chip = ttk.Frame(chips, style="Chip.TFrame", padding=(self.px(PAD_SECTION), self.px(GAP_GRID)))
            chip.grid(row=0, column=index, padx=(self.px(GAP_GRID), 0))
            value = ttk.Label(chip, text="—", style="ChipValue.TLabel")
            value.pack(anchor="center")
            ttk.Label(chip, text=caption, style="ChipLabel.TLabel").pack(
                anchor="center", pady=(self.px(2), 0)
            )
            self._chip_values[key] = value

        self.notebook = ttk.Notebook(main)
        self.notebook.grid(
            row=1, column=0, sticky="nsew", padx=(self.px(GAP_PAGE), self.px(GAP_PAGE)),
            pady=(0, self.px(6)),
        )

        self.empty = ttk.Frame(main, style="Card.TFrame", padding=(self.px(40), self.px(40)))
        self.empty.grid(
            row=1, column=0, sticky="nsew", padx=(self.px(GAP_PAGE), self.px(GAP_PAGE)),
            pady=(0, self.px(6)),
        )
        self.empty.grid_remove()
        ttk.Label(self.empty, text=tr("등록된 팀원이 없습니다"), style="H1.TLabel").pack(pady=(self.px(30), self.px(8)))
        ttk.Label(
            self.empty,
            text=tr(
                "예시 팀원 3명을 불러와서 화면을 먼저 둘러보거나,\n"
                "아래 버튼으로 실제 팀원을 추가하세요. (예시는 모두 가상 인물입니다)"
            ),
            style="MutedOnCard.TLabel",
            justify="center",
        ).pack(pady=(0, self.px(20)))
        row = ttk.Frame(self.empty, style="Card.TFrame")
        row.pack()
        ttk.Button(
            row, text=tr("예시 데이터 3명 불러오기"), command=self.load_sample_data, style="Primary.TButton"
        ).pack(side="left", padx=self.px(6))
        ttk.Button(
            row, text=tr("+  팀원 추가"), command=self.add_employee, style="Ghost.TButton"
        ).pack(side="left", padx=self.px(6))

        status_row = ttk.Frame(main, style="TFrame")
        status_row.grid(
            row=2, column=0, sticky="ew", padx=self.px(GAP_PAGE + 2), pady=(0, self.px(GAP_GRID))
        )
        status_row.grid_columnconfigure(0, weight=1)
        self.status_label = ttk.Label(status_row, text="", style="Status.TLabel", anchor="w")
        self.status_label.grid(row=0, column=0, sticky="w")
        self.status_note = ttk.Label(status_row, text="", style="Status.TLabel", anchor="e")
        self.status_note.grid(row=0, column=1, sticky="e")

        self.tabs: dict[str, Any] = {}
        self._build_tab_basic()
        self._build_tab_kpi()
        self._build_tab_one_on_one()
        self._build_tab_skills()
        self._build_tab_attendance()
        self._build_tab_timeline()

    # --- 공용 빌더 --------------------------------------------------------

    def _make_text(self, master: Any, height: int = 3, width: int = 40) -> Any:
        return tk.Text(
            master,
            height=height,
            width=width,
            wrap="word",
            font=self.font_body,
            background="#FFFFFF",
            foreground=INK,
            relief="flat",
            highlightthickness=1,
            highlightbackground=LINE,
            highlightcolor=ACCENT,
            insertbackground=INK,
            padx=self.px(10),
            pady=self.px(8),
            spacing1=self.px(2),
            spacing3=self.px(2),
            undo=True,
        )

    @staticmethod
    def _set_text(widget: Any, value: str) -> None:
        """Text 위젯에 값을 채웁니다 — 잠긴(disabled) 위젯도 잠시 열어 채웁니다."""
        locked = False
        try:
            locked = str(widget.cget("state")) == "disabled"
        except Exception:  # pragma: no cover - state 옵션이 없는 위젯
            locked = False
        if locked:
            widget.configure(state="normal")
        widget.delete("1.0", "end")
        if value:
            widget.insert("1.0", value)
        if locked:
            widget.configure(state="disabled")

    @staticmethod
    def _get_text(widget: Any) -> str:
        return widget.get("1.0", "end-1c").strip()

    def _make_table(
        self,
        master: Any,
        columns: Sequence[tuple[str, str, int, str]],
        height: int,
        style_name: str = "Treeview",
    ) -> Any:
        tree = ttk.Treeview(
            master,
            columns=[column[0] for column in columns],
            show="headings",
            height=height,
            selectmode="browse",
            style=style_name,
        )
        for key, title, width, anchor in columns:
            tree.heading(key, text=title, anchor=anchor)
            tree.column(
                key,
                width=self.px(width),
                minwidth=self.px(48),
                anchor=anchor,
                stretch=anchor == "w",
            )
        return tree

    def _table_with_scroll(self, master: Any, tree: Any) -> None:
        scroll = ttk.Scrollbar(master, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

    def _make_page(self, index: int, padding: tuple[int, int] | None = None) -> Any:
        """탭 페이지 — 6개 탭 모두 같은 안쪽 여백을 씁니다."""
        pad = padding or (self.px(GAP_PAGE), self.px(PAD_SECTION))
        page = ttk.Frame(self.notebook, style="Card.TFrame", padding=pad)
        page.grid_columnconfigure(0, weight=1)
        self.notebook.add(page, text=tr(TAB_TITLES[index]))
        return page

    def _make_toolbar(self, page: Any, columnspan: int = 1) -> Any:
        """모든 탭 공통 상단 툴바: 요약 문구(왼쪽) + 액션 버튼(오른쪽).

        높이와 위치를 6개 탭에서 똑같이 맞추려고 행 최소 높이를 고정합니다.
        """
        bar = ttk.Frame(page, style="Card.TFrame")
        bar.grid(
            row=0, column=0, columnspan=columnspan, sticky="ew", pady=(0, self.px(GAP_SECTION))
        )
        bar.grid_columnconfigure(0, weight=1)
        bar.grid_rowconfigure(0, minsize=self.px(TOOLBAR_HEIGHT))
        return bar

    def _toolbar_summary(self, bar: Any, text: str = "") -> Any:
        label = ttk.Label(bar, text=text, style="H2.TLabel")
        label.grid(row=0, column=0, sticky="w")
        return label

    def _toolbar_button(
        self, bar: Any, column: int, text: str, command: Any, style_name: str
    ) -> Any:
        button = ttk.Button(bar, text=text, command=command, style=style_name)
        button.grid(row=0, column=column, sticky="e", padx=(self.px(GAP_GRID), 0))
        return button

    def _section(self, master: Any, title: str, row: int, column: int = 0, **grid: Any) -> Any:
        """카드(LabelFrame) — 안쪽 여백을 통일하고 격자 간격을 맞춥니다."""
        frame = ttk.LabelFrame(
            master, text=title, padding=(self.px(PAD_SECTION), self.px(PAD_SECTION - 4))
        )
        options = {"sticky": "nsew", "padx": 0, "pady": 0}
        options.update(grid)
        frame.grid(row=row, column=column, **options)
        return frame

    # --- 탭 ① 기본정보 & R&R ----------------------------------------------

    def _build_tab_basic(self) -> None:
        page = self._make_page(0)
        page.grid_rowconfigure(1, weight=1)
        self.tabs["basic"] = page

        bar = self._make_toolbar(page)
        head = ttk.Frame(bar, style="Card.TFrame")
        head.grid(row=0, column=0, sticky="w")
        self.basic_summary_label = ttk.Label(
            head, text=tr("기본정보 · R&R · 업무 성향"), style="H2.TLabel"
        )
        self.basic_summary_label.pack(side="left")
        self.basic_note = ttk.Label(head, text="", style="Hint.TLabel")
        self.basic_note.pack(side="left", padx=(self.px(GAP_SECTION), 0))
        # 평소에는 수정만 보이고, 수정을 누르면 저장·취소가 나타납니다.
        self.basic_edit_button = self._toolbar_button(
            bar, 2, tr("수정"), self._start_basic_edit, "Primary.TButton"
        )
        self.basic_save_button = self._toolbar_button(
            bar, 3, tr("저장"), self.save_basic, "Primary.TButton"
        )
        self.basic_cancel_button = self._toolbar_button(
            bar, 4, tr("취소"), self._revert_basic, "Ghost.TButton"
        )

        area = ScrollArea(page, background=CARD)
        area.grid(row=1, column=0, sticky="nsew")
        body = ttk.Frame(
            area.inner,
            style="Card.TFrame",
            padding=(0, 0, self.px(GAP_GRID), self.px(GAP_SECTION)),
        )
        body.pack(fill="both", expand=True)
        body.grid_columnconfigure(0, weight=1)

        # ① 인적사항 ------------------------------------------------------
        info = self._section(body, tr(" 인적사항 "), row=0)
        info.grid_columnconfigure(0, minsize=self.px(FIELD_MIN))
        info.grid_columnconfigure(2, minsize=self.px(FIELD_MIN))
        info.grid_columnconfigure(4, minsize=self.px(FIELD_MIN))
        for column in (1, 3, 5):
            info.grid_columnconfigure(column, weight=1, uniform="field")

        ttk.Label(
            info,
            text=tr("날짜는 2026-12-11 형식으로 적으면 근속·나이가 자동 계산됩니다."),
            style="Hint.TLabel",
        ).grid(row=0, column=0, columnspan=6, sticky="w", pady=(0, self.px(4)))

        specs = (
            ("emp_id", "사번", "entry"),
            ("name", "이름", "entry"),
            ("part", "파트", "combo"),
            ("position", "직급", "combo_free"),
            ("title", "직책", "entry"),
            ("employment_type", "고용형태", "combo"),
            ("english_name", "영문명", "entry"),
            ("local_name", "현지명", "entry"),
            ("visa_status", "체류자격", "entry"),
            ("hire_date", "입사일", "entry"),
            ("birth_date", "생년월일", "entry"),
            ("phone", "연락처", "entry"),
            ("email", "이메일", "entry"),
            ("emergency_contact", "비상연락처", "entry"),
        )
        for index, (key, label, kind) in enumerate(specs):
            row, column = divmod(index, 3)
            row += 1
            ttk.Label(info, text=tr(label), style="FieldLabel.TLabel").grid(
                row=row, column=column * 2, sticky="w",
                padx=(0, self.px(GAP_GRID)), pady=(self.px(FIELD_PAD_Y), self.px(FIELD_PAD_Y)),
            )
            var = tk.StringVar()
            self._basic_vars[key] = var
            if kind in ("combo", "combo_free"):
                options = EMPLOYMENT_TYPES if key == "employment_type" else part_choices(self.store)
                if kind == "combo_free":
                    options = POSITIONS
                self._basic_combo_options[key] = list(options)
                widget = ttk.Combobox(
                    info,
                    textvariable=var,
                    values=[tr(option) for option in options],
                    state="readonly" if kind == "combo" else "normal",
                    font=self.font_body,
                    width=FIELD_CHARS,
                    style="Locked.TCombobox",
                )
            else:
                widget = ttk.Entry(
                    info, textvariable=var, font=self.font_body, width=FIELD_CHARS,
                    style="Locked.TEntry",
                )
            widget.grid(
                row=row, column=column * 2 + 1, sticky="ew",
                padx=(0, self.px(GAP_SECTION) if column < 2 else 0),
                pady=(self.px(FIELD_PAD_Y), self.px(FIELD_PAD_Y)),
            )
            self._basic_widgets[key] = widget

        # ② 담당 업무 -----------------------------------------------------
        roles = self._section(
            body, tr(" 담당 업무 (주담당 · 백업) "), row=1, pady=(self.px(GAP_SECTION), 0)
        )
        roles.grid_columnconfigure(0, weight=1)
        role_bar = ttk.Frame(roles, style="Card.TFrame")
        role_bar.grid(row=0, column=0, sticky="ew", pady=(0, self.px(GAP_GRID)))
        role_bar.grid_columnconfigure(0, weight=1)
        ttk.Label(
            role_bar,
            text=tr("업무 공백을 막으려면 백업 담당까지 적어 두세요."),
            style="Hint.TLabel",
        ).grid(row=0, column=0, sticky="w")
        ttk.Button(
            role_bar, text=tr("+ 업무 추가"), command=self.add_role, style="Soft.TButton"
        ).grid(row=0, column=1, sticky="e", padx=(self.px(GAP_GRID), 0))
        ttk.Button(
            role_bar, text=tr("선택 삭제"), command=self.remove_role, style="Danger.TButton"
        ).grid(row=0, column=2, sticky="e", padx=(self.px(GAP_GRID), 0))

        role_holder = ttk.Frame(roles, style="Card.TFrame")
        role_holder.grid(row=1, column=0, sticky="nsew")
        self.role_tree = self._make_table(
            role_holder,
            (
                ("kind", tr("구분"), 76, "center"),
                ("area", tr("업무 영역"), 170, "w"),
                ("detail", tr("내용"), 420, "w"),
                ("backup", tr("대체 대상"), 150, "w"),
            ),
            height=4,
        )
        self._table_with_scroll(role_holder, self.role_tree)

        # ③ 업무 성향 -----------------------------------------------------
        tendency = self._section(
            body, tr(" 업무 성향 · 동기부여 포인트 "), row=2, pady=(self.px(GAP_SECTION), 0)
        )
        labels = (
            ("strengths", "강점"),
            ("preferred_style", "선호하는 지시·업무 방식"),
            ("motivation", "동기부여 포인트"),
            ("other_notes", "기타 메모"),
        )
        for column, (key, label) in enumerate(labels):
            tendency.grid_columnconfigure(column, weight=1, uniform="tendency")
            box = ttk.Frame(tendency, style="Card.TFrame")
            box.grid(
                row=0, column=column, sticky="nsew",
                padx=(0, self.px(GAP_GRID) if column < len(labels) - 1 else 0),
            )
            ttk.Label(box, text=tr(label), style="FieldLabel.TLabel").pack(anchor="w")
            text = self._make_text(box, height=4, width=22)
            text.pack(fill="both", expand=True, pady=(self.px(4), 0))
            self._basic_texts[key] = text

        self._set_basic_mode(False)

    # --- 잠금(조회) / 편집 모드 -------------------------------------------

    def _set_basic_mode(self, editing: bool) -> None:
        """인적사항·업무 성향 입력칸을 읽기 전용으로 고정하거나 풉니다."""
        self._basic_editing = bool(editing)
        for key, widget in self._basic_widgets.items():
            if isinstance(widget, ttk.Combobox):
                if not editing:
                    widget.configure(state="disabled")
                else:
                    widget.configure(state="normal" if key == "position" else "readonly")
            else:
                widget.configure(state="normal" if editing else "disabled")
        for widget in self._basic_texts.values():
            widget.configure(state="normal" if editing else "disabled")
        if not hasattr(self, "basic_edit_button"):
            return
        if editing:
            self.basic_edit_button.grid_remove()
            self.basic_save_button.grid()
            self.basic_cancel_button.grid()
            self.basic_note.configure(text=tr("편집 중 · 저장하거나 취소를 누르세요"))
        else:
            self.basic_save_button.grid_remove()
            self.basic_cancel_button.grid_remove()
            self.basic_edit_button.grid()
            if self.basic_note.cget("text") not in (
                tr("✓ 저장했습니다"),
                tr("되돌렸습니다"),
            ):
                self.basic_note.configure(text="")

    def _start_basic_edit(self) -> None:
        if self._current_employee() is None:
            return
        self._set_basic_mode(True)
        widget = self._basic_widgets.get("name")
        if widget is not None:
            widget.focus_set()

    def _basic_value(self, key: str) -> str:
        """화면에 보이는 글자를 저장할 값(한국어 원문)으로 되돌립니다."""
        value = self._basic_vars[key].get().strip()
        options = self._basic_combo_options.get(key)
        if not options:
            return value
        for option in options:
            if option == value or tr(option) == value:
                return option
        return value

    def _load_basic(self, emp: Employee) -> None:
        values = {
            "emp_id": emp.emp_id,
            "name": emp.name,
            "part": emp.part,
            "position": emp.position,
            "title": emp.title,
            "employment_type": emp.employment_type,
            "english_name": emp.english_name,
            "local_name": emp.local_name,
            "visa_status": emp.visa_status,
            "hire_date": emp.hire_date,
            "birth_date": emp.birth_date,
            "phone": emp.phone,
            "email": emp.email,
            "emergency_contact": emp.emergency_contact,
        }
        for key, var in self._basic_vars.items():
            value = values.get(key, "")
            var.set(tr(value) if key in self._basic_combo_options else value)
        part_widget = self._basic_widgets.get("part")
        if part_widget is not None:
            options = part_choices(self.store)
            self._basic_combo_options["part"] = list(options)
            part_widget.configure(values=[tr(option) for option in options])
        self._set_text(self._basic_texts["strengths"], emp.strengths)
        self._set_text(self._basic_texts["preferred_style"], emp.preferred_style)
        self._set_text(self._basic_texts["motivation"], emp.motivation)
        self._set_text(self._basic_texts["other_notes"], emp.other_notes)
        self._load_roles(emp)
        self.basic_note.configure(text="")

    def _load_roles(self, emp: Employee) -> None:
        self.role_tree.delete(*self.role_tree.get_children())
        for index, row in enumerate(role_rows(emp)):
            tag = "main" if emp.roles[index].kind == "주담당" else "backup"
            self.role_tree.insert("", "end", iid=str(index), values=row, tags=_tags(tag))
        self.role_tree.tag_configure("main", foreground=NAVY)
        self.role_tree.tag_configure("backup", foreground=MUTED)

    def save_basic(self) -> None:
        emp = self._current_employee()
        if emp is None:
            return
        payload: dict[str, Any] = {key: self._basic_value(key) for key in self._basic_vars}
        for key, widget in self._basic_texts.items():
            payload[key] = self._get_text(widget)
        if not payload.get("emp_id") or not payload.get("name"):
            messagebox.showwarning(tr("확인"), tr("사번과 이름은 비울 수 없습니다."), parent=self)
            return
        try:
            updated = self.store.update(emp.emp_id, **payload)
        except DuplicateEmployee as error:
            messagebox.showerror(tr("사번 중복"), str(error), parent=self)
            return
        except ValueError as error:
            messagebox.showerror(tr("저장 실패"), str(error), parent=self)
            return
        self.current_id = updated.emp_id
        self.refresh_all()
        self._set_basic_mode(False)
        self.basic_note.configure(text=tr("✓ 저장했습니다"))
        self._flash_status(tr("기본정보를 저장했습니다."))

    def _revert_basic(self) -> None:
        emp = self._current_employee()
        if emp is None:
            return
        self._load_basic(emp)
        self._set_basic_mode(False)
        self.basic_note.configure(text=tr("되돌렸습니다"))

    def add_role(self) -> None:
        emp = self._current_employee()
        if emp is None:
            return
        data = FieldDialog.show(
            self,
            "담당 업무 추가",
            [
                {"key": "kind", "label": "구분", "kind": "combo",
                 "values": [(tr(kind), kind) for kind in ROLE_KINDS],
                 "default": tr("주담당")},
                {"key": "area", "label": "업무 영역", "kind": "entry", "required": True,
                 "default": "", "hint": "예: 공정·WIP 관리"},
                {"key": "detail", "label": "내용", "kind": "text", "height": 3,
                 "hint": "구체적으로 하는 일"},
                {"key": "backup_for", "label": "대체 대상", "kind": "entry",
                 "hint": "누구의 어떤 업무를 대신하는지 (백업일 때)"},
            ],
            intro="업무 영역만 적어도 저장됩니다.",
        )
        if not data:
            return
        self.store.add_role(
            emp.emp_id,
            RoleAssignment(
                area=data.get("area", ""),
                kind=data.get("kind", "주담당"),
                detail=data.get("detail", ""),
                backup_for=data.get("backup_for", ""),
            ),
        )
        self.refresh_all()
        self._flash_status(tr("담당 업무를 추가했습니다."))

    def remove_role(self) -> None:
        emp = self._current_employee()
        if emp is None:
            return
        selection = self.role_tree.selection()
        if not selection:
            messagebox.showinfo(tr("안내"), tr("삭제할 업무를 먼저 선택해 주세요."), parent=self)
            return
        index = int(selection[0])
        if not 0 <= index < len(emp.roles):
            return
        role = emp.roles[index]
        if not messagebox.askyesno(
            tr("삭제"), tf("'{name}' 업무를 삭제할까요?", name=role.area), parent=self
        ):
            return
        emp.roles.pop(index)
        self.store.save()
        self.refresh_all()
        self._flash_status(tr("담당 업무를 삭제했습니다."))

    # --- 탭 ② KPI & 성과 ---------------------------------------------------

    def _build_tab_kpi(self) -> None:
        page = self._make_page(1)
        page.grid_rowconfigure(1, weight=1)
        self.tabs["kpi"] = page

        bar = self._make_toolbar(page)
        self.kpi_summary_label = self._toolbar_summary(bar, tr("KPI 요약"))
        self._toolbar_button(bar, 1, tr("+ KPI 추가"), self.add_kpi, "Primary.TButton")
        self._toolbar_button(bar, 2, tr("실적 업데이트"), self.update_kpi, "Ghost.TButton")
        self._toolbar_button(bar, 3, tr("선택 삭제"), self.remove_kpi, "Danger.TButton")

        # 창이 작을 때(720px 높이 등)는 내용이 세로로 스크롤됩니다.
        area = ScrollArea(page, background=CARD)
        area.grid(row=1, column=0, sticky="nsew")
        content = ttk.Frame(area.inner, style="Card.TFrame")
        content.pack(fill="both", expand=True)
        content.grid_columnconfigure(0, weight=1)
        self.kpi_content = content

        self._build_period_band(content, 0)

        holder = ttk.Frame(content, style="Card.TFrame")
        holder.grid(row=1, column=0, sticky="ew")
        self.kpi_tree = self._make_table(
            holder,
            (
                ("name", tr("KPI명"), 230, "w"),
                ("mode", tr("측정 방식"), 104, "center"),
                ("weight", tr("가중치"), 62, "e"),
                ("target", tr("목표"), 124, "e"),
                ("actual", tr("실적(기간 집계)"), 140, "e"),
                ("ach", tr("달성률"), 84, "e"),
                ("grade", tr("등급"), 52, "center"),
            ),
            height=4,
        )
        self._table_with_scroll(holder, self.kpi_tree)
        self.kpi_tree.bind("<<TreeviewSelect>>", lambda _event: self._show_kpi_detail())
        self.kpi_tree.bind("<Double-1>", lambda _event: self.edit_kpi_monthly())
        self.kpi_tree.tag_configure("good", foreground=OK)
        self.kpi_tree.tag_configure("danger", foreground=DANGER)
        self.kpi_tree.tag_configure("warn", foreground=WARN)
        self.kpi_tree.tag_configure("muted", foreground=MUTED)

        self._build_month_panel(content, 2)

        detail = ttk.Frame(content, style="Card.TFrame")
        detail.grid(row=3, column=0, sticky="ew", pady=(self.px(6), 0))
        detail.grid_columnconfigure(0, weight=1)
        self.kpi_detail = ttk.Label(
            detail, text=tr("KPI를 선택하면 기간과 피드백이 보입니다."), style="MutedOnCard.TLabel",
            justify="left", wraplength=self.px(880),
        )
        self.kpi_detail.grid(row=0, column=0, sticky="w")

    # --- 기간 선택 · 기간별 평가 변동 ---------------------------------------

    def _build_period_band(self, page: Any, row: int) -> None:
        """평가 기간 선택 콤보 + 1분기~연간 변동 카드."""
        band = ttk.LabelFrame(
            page,
            text=tr("기간별 평가 변동"),
            padding=(self.px(PAD_SECTION), self.px(2), self.px(PAD_SECTION), self.px(4)),
        )
        band.grid(row=row, column=0, sticky="ew", pady=(0, self.px(6)))
        band.grid_columnconfigure(0, weight=1)
        self.period_band = band

        head = ttk.Frame(band, style="Card.TFrame")
        head.grid(row=0, column=0, sticky="ew")
        ttk.Label(head, text=tr("평가 기간"), style="FieldLabel.TLabel").pack(side="left")
        self._period_map = {period_label(period): period for period in EVAL_PERIOD_ORDER}
        self.kpi_period_var.set(period_label(self.kpi_period))
        self.kpi_period_box = ttk.Combobox(
            head,
            textvariable=self.kpi_period_var,
            values=period_choices(),
            state="readonly",
            width=16,
            font=self.font_body,
        )
        self.kpi_period_box.pack(side="left", padx=(self.px(8), self.px(12)))
        self.kpi_period_box.bind("<<ComboboxSelected>>", self._on_kpi_period_change)
        ttk.Label(
            head, text=tr("카드를 눌러도 그 기간으로 바뀝니다."), style="MutedOnCard.TLabel"
        ).pack(side="left")

        cards = ttk.Frame(band, style="Card.TFrame")
        cards.grid(row=1, column=0, sticky="ew", pady=(self.px(6), 0))
        self._period_cards: dict[str, dict[str, Any]] = {}
        for index, period in enumerate(EVAL_PERIOD_ORDER):
            cards.grid_columnconfigure(index, weight=1, uniform="period")
            card = tk.Frame(
                cards,
                background=PERIOD_CARD_BG,
                highlightthickness=1,
                highlightbackground=LINE,
                padx=self.px(6),
                pady=self.px(2),
            )
            card.grid(
                row=0, column=index, sticky="nsew", padx=(0 if index == 0 else self.px(6), 0)
            )
            name = tk.Label(
                card, text=tr(period), background=PERIOD_CARD_BG, foreground=MUTED,
                font=self.font_small,
            )
            name.pack(anchor="center")
            line = tk.Frame(card, background=PERIOD_CARD_BG)
            line.pack(anchor="center")
            rate = tk.Label(
                line, text="—", background=PERIOD_CARD_BG, foreground=NAVY,
                font=self.font_section,
            )
            rate.pack(side="left")
            grade = tk.Label(
                line, text="", background=PERIOD_CARD_BG, foreground=MUTED,
                font=self.font_small,
            )
            grade.pack(side="left", padx=(self.px(4), 0))
            delta = tk.Label(
                card, text="—", background=PERIOD_CARD_BG, foreground=MUTED,
                font=self.font_small,
            )
            delta.pack(anchor="center")
            for widget in (card, name, line, rate, grade, delta):
                widget.bind(
                    "<Button-1>", lambda _event, value=period: self._select_kpi_period(value)
                )
            self._period_cards[period] = {
                "frame": card, "name": name, "line": line, "rate": rate,
                "grade": grade, "delta": delta,
            }

    def _on_kpi_period_change(self, _event: Any = None) -> None:
        period = self._period_map.get(self.kpi_period_var.get(), DEFAULT_EVAL_PERIOD)
        self._select_kpi_period(period)

    def _select_kpi_period(self, period: str) -> None:
        """평가 기간을 바꾸면 KPI 표·기간 카드·요약 칩이 그 기간 기준으로 즉시 다시 계산."""
        if period not in EVAL_PERIODS:
            return
        self.kpi_period = period
        if hasattr(self, "kpi_period_box"):
            self.kpi_period_var.set(period_label(period))
        emp = self._current_employee()
        if emp is None:
            return
        self._load_kpi(emp)
        self._refresh_chips(emp)

    def _refresh_period_cards(self, emp: Employee) -> None:
        """1분기~연간 가중 평균·등급·직전 기간 대비 변동을 카드에 채웁니다."""
        if not getattr(self, "_period_cards", None):
            return
        for evaluation in emp.period_evaluations():
            card = self._period_cards.get(evaluation["period"])
            if not card:
                continue
            selected = evaluation["period"] == self.kpi_period
            background = PERIOD_CARD_ON if selected else PERIOD_CARD_BG
            card["frame"].configure(
                background=background,
                highlightbackground=ACCENT if selected else LINE,
                highlightcolor=ACCENT if selected else LINE,
            )
            card["line"].configure(background=background)
            card["name"].configure(
                background=background, foreground=ACCENT if selected else MUTED
            )
            card["rate"].configure(
                background=background,
                text="—" if evaluation["score"] is None else f"{evaluation['score']:.1f}%",
                foreground=self._tone_color(tone_of(evaluation["score"])),
            )
            card["grade"].configure(
                background=background,
                text=evaluation["grade"] or "—",
                foreground=NAVY if evaluation["grade"] else MUTED,
            )
            card["delta"].configure(
                background=background,
                text=delta_text(evaluation["delta"]),
                foreground=self._delta_color(evaluation["delta"]),
            )

    @staticmethod
    def _delta_color(delta: float | None) -> str:
        return {"up": OK, "down": DANGER}.get(delta_tone(delta), MUTED)

    # --- 월별 추이 ---------------------------------------------------------

    def _build_month_panel(self, page: Any, row: int) -> None:
        """선택한 KPI의 1~12월 미니 표(선택 기간 달 강조)."""
        panel = ttk.LabelFrame(
            page,
            text=tr("선택한 KPI의 월별 추이"),
            padding=(self.px(PAD_SECTION), self.px(2), self.px(PAD_SECTION), self.px(4)),
        )
        panel.grid(row=row, column=0, sticky="ew", pady=(self.px(6), 0))
        panel.grid_columnconfigure(0, weight=1)
        self.month_panel = panel

        head = ttk.Frame(panel, style="Card.TFrame")
        head.grid(row=0, column=0, sticky="ew")
        self.month_caption = ttk.Label(
            head, text=tr("KPI를 선택하면 1~12월 월별 추이가 보입니다."),
            style="MutedOnCard.TLabel",
        )
        self.month_caption.pack(side="left")
        self.month_edit_button = ttk.Button(
            head, text=tr("월별 성과 입력"), command=self.edit_kpi_monthly, style="Ghost.TButton"
        )
        self.month_edit_button.pack(side="right")

        grid = tk.Frame(panel, background=CARD)
        grid.grid(row=1, column=0, sticky="ew", pady=(self.px(4), 0))
        grid.grid_columnconfigure(0, minsize=self.px(56))
        for month in range(1, 13):
            grid.grid_columnconfigure(month, weight=1, uniform="month")
        self._month_cells: dict[str, list[Any]] = {
            "head": [], "target": [], "actual": [], "rate": [], "delta": [],
        }
        rows = (
            ("head", ""),
            ("target", "목표"),
            ("actual", "실적"),
            ("rate", "달성률"),
            ("delta", "전월 대비(%p)"),
        )
        for position, (key, title) in enumerate(rows):
            tk.Label(
                grid,
                text=tr(title) if title else "",
                background=CARD,
                foreground=MUTED if key != "head" else NAVY,
                font=self.font_small,
                anchor="w",
            ).grid(row=position, column=0, sticky="w", pady=self.px(1))
            for month in range(1, 13):
                cell = tk.Label(
                    grid,
                    text="—" if key != "head" else tf("{month}월", month=month),
                    background=CARD,
                    foreground=MUTED if key == "head" else INK,
                    font=self.font_small,
                    anchor="center",
                    padx=self.px(1),
                )
                cell.grid(row=position, column=month, sticky="nsew", padx=self.px(1))
                self._month_cells[key].append(cell)

    def _refresh_month_panel(self, kpi: KPIItem | None) -> None:
        """선택 KPI의 1~12월 목표·실적·달성률·전월 대비를 다시 그립니다."""
        if not getattr(self, "_month_cells", None):
            return
        months = set(period_months(self.kpi_period))
        trend = monthly_trend(kpi) if kpi is not None else []
        for position, item in enumerate(trend):
            month = item["month"]
            in_period = month in months
            background = PERIOD_TINT if in_period else CARD
            head = self._month_cells["head"][position]
            head.configure(
                background=background,
                foreground=ACCENT if in_period else MUTED,
            )
            target = self._month_cells["target"][position]
            target.configure(
                background=background,
                text="—" if item["target"] is None else f"{item['target']:g}",
                foreground=INK if item["target"] is not None else MUTED,
            )
            actual = self._month_cells["actual"][position]
            actual.configure(
                background=background,
                text="—" if item["actual"] is None else f"{item['actual']:g}",
                foreground=INK if item["actual"] is not None else MUTED,
            )
            rate_cell = self._month_cells["rate"][position]
            rate_cell.configure(
                background=background,
                text="—" if item["rate"] is None else f"{item['rate']:.1f}%",
                foreground=self._tone_color(tone_of(item["rate"])),
            )
            delta_cell = self._month_cells["delta"][position]
            delta_cell.configure(
                background=background,
                text=delta_text(item["delta"], compact=True),
                foreground=self._delta_color(item["delta"]),
            )
        self._refresh_month_caption(kpi)

    def _refresh_month_caption(self, kpi: KPIItem | None) -> None:
        if kpi is None:
            self.month_caption.configure(text=tr("KPI를 선택하면 1~12월 월별 추이가 보입니다."))
            return
        self.month_caption.configure(
            text=f"{kpi.name}   ·   {mode_text(kpi)}   ·   {period_rule_text(kpi)}"
        )

    # --- KPI 표 ------------------------------------------------------------

    def _load_kpi(self, emp: Employee) -> None:
        self.kpi_tree.delete(*self.kpi_tree.get_children())
        for index, row in enumerate(kpi_rows_for(emp, self.kpi_period)):
            achievement = emp.kpis[index].period_achievement(self.kpi_period)
            tag = ""
            if achievement is not None:
                tag = "good" if achievement >= 100 else ("danger" if achievement < 80 else "warn")
            self.kpi_tree.insert("", "end", iid=str(index), values=row, tags=_tags(tag))
        summary = kpi_period_summary(emp, self.kpi_period)
        self.kpi_summary_label.configure(
            text=tf(
                "{period} 기준 · 가중 평균 {score} · 종합 {grade} · KPI {count}건",
                period=tr(self.kpi_period),
                score=summary["score_text"],
                grade=summary["grade"],
                count=summary["count"],
            )
        )
        self._refresh_period_cards(emp)
        index = self._kpi_selected_index
        if index is None or not 0 <= index < len(emp.kpis):
            index = 0 if emp.kpis else None
        if index is None:
            self._kpi_selected_index = None
            self._refresh_month_panel(None)
            self.kpi_detail.configure(text=tr("KPI를 선택하면 기간과 피드백이 보입니다."))
            return
        self._kpi_selected_index = index
        iid = str(index)
        if self.kpi_tree.exists(iid):
            self.kpi_tree.selection_set(iid)
            self.kpi_tree.see(iid)
        self._show_kpi_detail()

    def _show_kpi_detail(self) -> None:
        emp = self._current_employee()
        selection = self.kpi_tree.selection()
        if emp is None or not selection:
            return
        index = int(selection[0])
        if not 0 <= index < len(emp.kpis):
            return
        self._kpi_selected_index = index
        kpi = emp.kpis[index]
        rate = kpi.period_achievement(self.kpi_period)
        parts = [tf("기간 {value}", value=tr(self.kpi_period))]
        if rate is not None:
            parts.append(tf("달성률 {value}", value=f"{rate:.1f}%"))
        if kpi.target_value is not None:
            parts.append(tf("목표 {value}", value=f"{kpi.target_value:g}{kpi.unit}"))
        if kpi.actual_value is not None:
            parts.append(tf("실적 {value}", value=f"{kpi.actual_value:g}{kpi.unit}"))
        parts.append(tf("피드백: {value}", value=kpi.feedback or "—"))
        self.kpi_detail.configure(text="   ·   ".join(parts))
        self._refresh_month_panel(kpi)

    def _selected_kpi_index(self) -> int | None:
        emp = self._current_employee()
        selection = self.kpi_tree.selection() if hasattr(self, "kpi_tree") else ()
        if emp is None or not selection:
            return None
        index = int(selection[0])
        return index if 0 <= index < len(emp.kpis) else None

    def add_kpi(self) -> None:
        emp = self._current_employee()
        if emp is None:
            return
        data = FieldDialog.show(
            self,
            "KPI 추가",
            [
                {"key": "name", "label": "KPI 이름", "kind": "entry", "required": True,
                 "hint": "예: 설비 가동률"},
                {"key": "calc_mode", "label": "측정 방식", "kind": "combo",
                 "values": [(tr(mode), mode) for mode in KPI_CALC_MODES],
                 "default": "월별달성률"},
                {"key": "lower_is_better", "label": "낮을수록 좋은 지표", "kind": "check",
                 "default": "False"},
                {"key": "weight", "label": "가중치(%)", "kind": "number", "default": "0"},
                {"key": "target", "label": "목표", "kind": "entry", "hint": "예: 95% 이상"},
                {"key": "target_value", "label": "목표 숫자", "kind": "number", "hint": "달성률 자동 계산용"},
                {"key": "actual_value", "label": "실적 숫자", "kind": "number"},
                {"key": "unit", "label": "단위", "kind": "entry", "default": "%"},
                {"key": "period", "label": "평가 기간", "kind": "entry", "default": period_default()},
                {"key": "grade", "label": "등급", "kind": "combo", "values": list(GRADE_CHOICES),
                 "default": ""},
                {"key": "feedback", "label": "피드백", "kind": "text", "height": 3},
            ],
            intro="KPI를 추가한 뒤 ‘월별 성과 입력’에서 1~12월 실적을 채우면 기간별 평가가 자동 계산됩니다.",
            width=560,
        )
        if not data:
            return
        kpi = KPIItem(
            name=data.get("name", ""),
            weight=to_number(data.get("weight")) or 0.0,
            target=data.get("target", ""),
            actual="",
            target_value=to_number(data.get("target_value")),
            actual_value=to_number(data.get("actual_value")),
            unit=data.get("unit", "%"),
            period=data.get("period", ""),
            grade=data.get("grade", ""),
            feedback=data.get("feedback", ""),
            calc_mode=data.get("calc_mode", "월별달성률"),
            lower_is_better=data.get("lower_is_better", "False") == "True",
        )
        self.store.add_kpi(emp.emp_id, kpi)
        self._kpi_selected_index = len(emp.kpis) - 1
        self.refresh_all()
        self._flash_status(tr("KPI를 추가했습니다."))

    def update_kpi(self) -> None:
        emp = self._current_employee()
        if emp is None:
            return
        selection = self.kpi_tree.selection()
        if not selection:
            messagebox.showinfo(tr("안내"), tr("실적을 바꿀 KPI를 먼저 선택해 주세요."), parent=self)
            return
        index = int(selection[0])
        if not 0 <= index < len(emp.kpis):
            return
        kpi = emp.kpis[index]
        data = FieldDialog.show(
            self,
            "KPI 실적 업데이트",
            [
                {"key": "name", "label": "KPI 이름", "kind": "entry", "default": kpi.name,
                 "required": True},
                {"key": "calc_mode", "label": "측정 방식", "kind": "combo",
                 "values": [(tr(mode), mode) for mode in KPI_CALC_MODES],
                 "default": kpi.calc_mode},
                {"key": "lower_is_better", "label": "낮을수록 좋은 지표", "kind": "check",
                 "default": "True" if kpi.lower_is_better else "False"},
                {"key": "target_value", "label": "목표 숫자", "kind": "number",
                 "default": number_text(kpi.target_value, "", "")},
                {"key": "actual_value", "label": "실적 숫자", "kind": "number",
                 "default": number_text(kpi.actual_value, "", "")},
                {"key": "achievement_pct", "label": "달성률 직접 입력", "kind": "number",
                 "default": number_text(kpi.achievement_pct, "", ""),
                 "hint": "월별 자료가 없을 때만 사용"},
                {"key": "grade", "label": "등급", "kind": "combo",
                 "values": list(GRADE_CHOICES), "default": kpi.grade},
                {"key": "feedback", "label": "피드백", "kind": "text", "height": 4,
                 "default": kpi.feedback},
            ],
            intro=tf("{name} · {period}", name=emp.name, period=kpi.period or tr("기간 미지정")),
            width=540,
        )
        if not data:
            return
        self.store.update_kpi(
            emp.emp_id,
            index,
            name=data.get("name", kpi.name),
            calc_mode=data.get("calc_mode", kpi.calc_mode),
            lower_is_better=data.get("lower_is_better", "False") == "True",
            target_value=to_number(data.get("target_value")),
            actual_value=to_number(data.get("actual_value")),
            achievement_pct=to_number(data.get("achievement_pct")),
            grade=data.get("grade", ""),
            feedback=data.get("feedback", ""),
        )
        self._kpi_selected_index = index
        self.refresh_all()
        self._flash_status(tr("KPI 실적을 업데이트했습니다."))

    def edit_kpi_monthly(self) -> None:
        """1~12월 성과 입력창을 열어 저장합니다."""
        emp = self._current_employee()
        if emp is None:
            return
        index = self._selected_kpi_index()
        if index is None:
            messagebox.showinfo(
                tr("안내"), tr("월별 성과를 입력할 KPI를 먼저 선택해 주세요."), parent=self
            )
            return
        kpi = emp.kpis[index]
        dialog = MonthlyKpiDialog(self, emp.name, kpi, self.kpi_period)
        self.wait_window(dialog)
        data = dialog.result
        if not data:
            return
        self.store.set_kpi_monthly(
            emp.emp_id,
            index,
            data["monthly"],
            calc_mode=data["calc_mode"],
            lower_is_better=data["lower_is_better"],
        )
        self._kpi_selected_index = index
        self.refresh_all()
        self._flash_status(tr("월별 성과를 저장했습니다."))

    def remove_kpi(self) -> None:
        emp = self._current_employee()
        if emp is None:
            return
        selection = self.kpi_tree.selection()
        if not selection:
            messagebox.showinfo(tr("안내"), tr("삭제할 KPI를 먼저 선택해 주세요."), parent=self)
            return
        index = int(selection[0])
        if not 0 <= index < len(emp.kpis):
            return
        if not messagebox.askyesno(
            tr("삭제"), tf("'{name}' KPI를 삭제할까요?", name=emp.kpis[index].name), parent=self
        ):
            return
        emp.kpis.pop(index)
        self.store.save()
        self.refresh_all()
        self._flash_status(tr("KPI를 삭제했습니다."))

    # --- 탭 ③ 1on1 --------------------------------------------------------

    def _build_tab_one_on_one(self) -> None:
        page = self._make_page(2)
        page.grid_columnconfigure(0, weight=1, uniform="half")
        page.grid_columnconfigure(1, weight=1, uniform="half")
        page.grid_rowconfigure(1, weight=1)
        self.tabs["one_on_one"] = page

        bar = self._make_toolbar(page, columnspan=2)
        self.ononeone_summary_label = self._toolbar_summary(bar, tr("1on1 요약"))
        self._toolbar_button(bar, 1, tr("+ 1on1 기록 추가"), self.add_one_on_one, "Primary.TButton")
        self._toolbar_button(bar, 2, tr("선택 삭제"), self.remove_one_on_one, "Danger.TButton")

        left = ttk.Frame(page, style="Card.TFrame")
        left.grid(row=1, column=0, sticky="nsew", padx=(0, self.px(GAP_SECTION)))
        left.grid_rowconfigure(0, weight=1)
        left.grid_columnconfigure(0, weight=1)
        self.ononeone_tree = self._make_table(
            left,
            (
                ("date", tr("면담일"), 96, "center"),
                ("kind", tr("유형"), 88, "center"),
                ("topic", tr("주제"), 236, "w"),
            ),
            height=12,
        )
        self._table_with_scroll(left, self.ononeone_tree)
        self.ononeone_tree.bind("<<TreeviewSelect>>", lambda _event: self._show_one_on_one())

        right = ttk.Frame(page, style="Card.TFrame")
        right.grid(row=1, column=1, sticky="nsew")
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(2, weight=3)
        right.grid_rowconfigure(3, weight=2)

        self.ononeone_title = ttk.Label(right, text=tr("면담을 선택해 주세요"), style="H2.TLabel")
        self.ononeone_title.grid(row=0, column=0, sticky="w")
        self.ononeone_meta = ttk.Label(right, text="", style="MutedOnCard.TLabel")
        self.ononeone_meta.grid(row=1, column=0, sticky="w", pady=(self.px(4), self.px(GAP_GRID)))

        body = ttk.Frame(right, style="Card.TFrame")
        body.grid(row=2, column=0, sticky="nsew")
        body.grid_columnconfigure(0, weight=1)
        body.grid_rowconfigure(0, weight=1)
        body.grid_rowconfigure(1, weight=1)

        concerns_box = ttk.Frame(body, style="Card.TFrame")
        concerns_box.grid(row=0, column=0, sticky="nsew", pady=(0, self.px(GAP_GRID)))
        ttk.Label(concerns_box, text=tr("팀원 고민 · 의견"), style="FieldLabel.TLabel").pack(anchor="w")
        self.ononeone_concerns = self._make_text(concerns_box, height=4, width=52)
        self.ononeone_concerns.pack(fill="both", expand=True, pady=(self.px(4), 0))
        self.ononeone_concerns.configure(state="disabled")

        advice_box = ttk.Frame(body, style="Card.TFrame")
        advice_box.grid(row=1, column=0, sticky="nsew")
        ttk.Label(advice_box, text=tr("팀장 조언 · 합의 사항"), style="FieldLabel.TLabel").pack(anchor="w")
        self.ononeone_advice = self._make_text(advice_box, height=4, width=52)
        self.ononeone_advice.pack(fill="both", expand=True, pady=(self.px(4), 0))
        self.ononeone_advice.configure(state="disabled")

        actions_box = ttk.Frame(right, style="Card.TFrame")
        actions_box.grid(row=3, column=0, sticky="nsew", pady=(self.px(GAP_SECTION), 0))
        actions_box.grid_columnconfigure(0, weight=1)
        actions_box.grid_rowconfigure(1, weight=1)
        ttk.Label(actions_box, text=tr("Action Items"), style="FieldLabel.TLabel").grid(
            row=0, column=0, sticky="w", pady=(0, self.px(4))
        )
        holder = ttk.Frame(actions_box, style="Card.TFrame")
        holder.grid(row=1, column=0, sticky="nsew")
        self.action_tree = self._make_table(
            holder,
            (
                ("text", tr("할 일"), 250, "w"),
                ("due", tr("기한"), 96, "center"),
                ("status", tr("상태"), 72, "center"),
            ),
            height=4,
        )
        self._table_with_scroll(holder, self.action_tree)
        self.action_tree.tag_configure("done", foreground=MUTED)
        self.action_tree.tag_configure("overdue", foreground=DANGER)

    def _load_one_on_one(self, emp: Employee) -> None:
        self.ononeone_tree.delete(*self.ononeone_tree.get_children())
        for index, row_date, kind, topic in one_on_one_rows(emp):
            self.ononeone_tree.insert("", "end", iid=str(index), values=(row_date, kind, topic))
        latest = emp.latest_one_on_one
        if latest is None:
            self.ononeone_summary_label.configure(text=tr("아직 1on1 기록이 없습니다"))
        else:
            self.ononeone_summary_label.configure(
                text=tf(
                    "최근 면담 {date} ({gap})   ·   총 {count}회   ·   미완료 Action {open}건",
                    date=latest.date,
                    gap=one_on_one_gap_text(emp),
                    count=len(emp.one_on_ones),
                    open=len(emp.open_actions),
                )
            )
        rows = self.ononeone_tree.get_children()
        if rows:
            self.ononeone_tree.selection_set(rows[0])
        self._show_one_on_one()

    def _show_one_on_one(self) -> None:
        emp = self._current_employee()
        selection = self.ononeone_tree.selection()
        self.action_tree.delete(*self.action_tree.get_children())
        if emp is None or not selection:
            self.ononeone_title.configure(text=tr("면담을 선택해 주세요"))
            self.ononeone_meta.configure(text="")
            self._set_readonly_text(self.ononeone_concerns, "")
            self._set_readonly_text(self.ononeone_advice, "")
            return
        index = int(selection[0])
        if not 0 <= index < len(emp.one_on_ones):
            return
        log = emp.one_on_ones[index]
        self.ononeone_title.configure(text=log.topic or tr(log.kind) or "1on1")
        meta = [log.date or tr("날짜 없음"), tr(log.kind)]
        if log.manager:
            meta.append(tf("진행 {manager}", manager=log.manager))
        open_count = len(log.open_actions)
        meta.append(tf("미완료 Action {count}건", count=open_count))
        self.ononeone_meta.configure(text="   ·   ".join(part for part in meta if part))
        self._set_readonly_text(self.ononeone_concerns, log.concerns or "—")
        self._set_readonly_text(self.ononeone_advice, log.advice or "—")
        for action_index, item in enumerate(log.action_items):
            tag = "overdue" if item.is_overdue() else ("done" if item.status == "완료" else "")
            self.action_tree.insert(
                "",
                "end",
                iid=str(action_index),
                values=(item.text, item.due or "—", tr(item.status)),
                tags=_tags(tag),
            )

    def _set_readonly_text(self, widget: Any, value: str) -> None:
        widget.configure(state="normal")
        self._set_text(widget, value)
        widget.configure(state="disabled")

    def add_one_on_one(self) -> None:
        emp = self._current_employee()
        if emp is None:
            return
        data = FieldDialog.show(
            self,
            "1on1 기록 추가",
            [
                {"key": "date", "label": "면담일", "kind": "entry",
                 "default": date.today().isoformat(), "required": True},
                {"key": "kind", "label": "유형", "kind": "combo",
                 "values": [(tr(kind), kind) for kind in ONEOONE_KINDS],
                 "default": tr(ONEOONE_KINDS[0])},
                {"key": "topic", "label": "주제", "kind": "entry", "hint": "예: 연말 물량과 컨디션"},
                {"key": "concerns", "label": "팀원 고민·의견", "kind": "text", "height": 4},
                {"key": "advice", "label": "팀장 조언·합의", "kind": "text", "height": 4},
                {"key": "action", "label": "Action Item", "kind": "entry",
                 "hint": "약속한 일이 있으면 적고 기한을 넣으세요"},
                {"key": "action_due", "label": "Action 기한", "kind": "entry"},
                {"key": "action_status", "label": "Action 상태", "kind": "combo",
                 "values": [(tr(status), status) for status in ACTION_STATUSES],
                 "default": tr("진행")},
                {"key": "manager", "label": "진행자", "kind": "entry", "default": MANAGER},
            ],
            intro="팀원이 한 말과 팀장이 한 약속을 구분해서 적어 두면 다음 면담이 이어집니다.",
            width=560,
        )
        if not data:
            return
        log = OneOnOneLog(
            date=data.get("date", ""),
            kind=data.get("kind", ONEOONE_KINDS[0]),
            topic=data.get("topic", ""),
            concerns=data.get("concerns", ""),
            advice=data.get("advice", ""),
            manager=data.get("manager", ""),
        )
        if data.get("action"):
            log.action_items.append(
                ActionItem(
                    text=data["action"],
                    due=data.get("action_due", ""),
                    status=data.get("action_status", "진행"),
                )
            )
        self.store.add_one_on_one(emp.emp_id, log)
        self.refresh_all()
        self._flash_status(tr("1on1 기록을 저장했습니다."))

    def remove_one_on_one(self) -> None:
        emp = self._current_employee()
        if emp is None:
            return
        selection = self.ononeone_tree.selection()
        if not selection:
            messagebox.showinfo(tr("안내"), tr("삭제할 면담을 먼저 선택해 주세요."), parent=self)
            return
        index = int(selection[0])
        if not 0 <= index < len(emp.one_on_ones):
            return
        log = emp.one_on_ones[index]
        if not messagebox.askyesno(
            tr("삭제"),
            tf(
                "{date} '{topic}' 기록을 삭제할까요?",
                date=log.date,
                topic=log.topic or log.kind,
            ),
            parent=self,
        ):
            return
        emp.one_on_ones.pop(index)
        self.store.save()
        self.refresh_all()
        self._flash_status(tr("1on1 기록을 삭제했습니다."))

    # --- 탭 ④ 스킬 & 역량 --------------------------------------------------

    def _build_tab_skills(self) -> None:
        page = self._make_page(3)
        page.grid_rowconfigure(1, weight=1)
        self.tabs["skills"] = page

        bar = self._make_toolbar(page)
        self.skill_summary_label = self._toolbar_summary(bar, tr("역량 요약"))
        self.skill_edit_button = self._toolbar_button(
            bar, 1, tr("수정"), self._start_education_edit, "Soft.TButton"
        )
        self.skill_save_button = self._toolbar_button(
            bar, 2, tr("저장"), self.save_education, "Primary.TButton"
        )
        self.skill_cancel_button = self._toolbar_button(
            bar, 3, tr("취소"), self._cancel_education_edit, "Ghost.TButton"
        )
        self._toolbar_button(bar, 4, tr("+ 역량 추가"), self.add_skill, "Primary.TButton")
        self._toolbar_button(bar, 5, tr("선택 삭제"), self.remove_skill, "Danger.TButton")

        holder = ttk.Frame(page, style="Card.TFrame")
        holder.grid(row=1, column=0, sticky="nsew")
        self.skill_tree = self._make_table(
            holder,
            (
                ("category", tr("구분"), 76, "center"),
                ("name", tr("역량"), 230, "w"),
                ("level", tr("숙련도"), 210, "w"),
                ("note", tr("비고"), 330, "w"),
            ),
            height=8,
        )
        self._table_with_scroll(holder, self.skill_tree)
        self.skill_tree.tag_configure("lvl5", foreground=OK)
        self.skill_tree.tag_configure("lvl1", foreground=WARN)

        ttk.Label(
            page,
            text=tr(
                "숙련도 등급: 1 기초 ~ 5 전문가 · ‘수정’을 눌러 자격·교육 이력을 고친 뒤 저장하세요."
            ),
            style="Hint.TLabel",
        ).grid(row=2, column=0, sticky="w", pady=(self.px(GAP_GRID), 0))

        education = self._section(
            page,
            tr(" 자격 · 교육 이력  (한 줄에 하나씩 적으면 목록으로 저장) "),
            row=3,
            pady=(self.px(GAP_SECTION), 0),
        )
        for column in range(3):
            education.grid_columnconfigure(column, weight=1, uniform="edu")
        for column, (key, label) in enumerate(
            (
                ("certificates", "자격 · 면허"),
                ("trainings_recent", "최근 교육 이력"),
                ("trainings_planned", "추천 · 계획 교육"),
            )
        ):
            box = ttk.Frame(education, style="Card.TFrame")
            box.grid(
                row=0, column=column, sticky="nsew",
                padx=(0, self.px(GAP_GRID) if column < 2 else 0),
            )
            ttk.Label(box, text=tr(label), style="FieldLabel.TLabel").grid(row=0, column=0, sticky="w")
            text = self._make_text(box, height=3, width=28)
            text.grid(row=1, column=0, sticky="nsew", pady=(self.px(4), 0))
            box.grid_columnconfigure(0, weight=1)
            box.grid_rowconfigure(1, weight=1)
            if key == "certificates":
                self.cert_text = text
            elif key == "trainings_recent":
                self.training_text = text
            else:
                self.training_plan_text = text

        self._set_education_mode(False)

    # --- 자격·교육 잠금 / 편집 -------------------------------------------

    def _set_education_mode(self, editing: bool) -> None:
        self._education_editing = bool(editing)
        for widget in (self.cert_text, self.training_text, self.training_plan_text):
            widget.configure(state="normal" if editing else "disabled")
        if not hasattr(self, "skill_edit_button"):
            return
        if editing:
            self.skill_edit_button.grid_remove()
            self.skill_save_button.grid()
            self.skill_cancel_button.grid()
        else:
            self.skill_save_button.grid_remove()
            self.skill_cancel_button.grid_remove()
            self.skill_edit_button.grid()

    def _start_education_edit(self) -> None:
        if self._current_employee() is None:
            return
        self._set_education_mode(True)
        self.cert_text.focus_set()

    def _cancel_education_edit(self) -> None:
        emp = self._current_employee()
        if emp is not None:
            self._load_skills(emp)
        self._set_education_mode(False)

    def _load_skills(self, emp: Employee) -> None:
        self.skill_tree.delete(*self.skill_tree.get_children())
        for index, row in enumerate(skill_rows(emp)):
            level = emp.skills[index].level
            tag = "lvl5" if level >= 5 else ("lvl1" if level <= 1 else "")
            self.skill_tree.insert("", "end", iid=str(index), values=row, tags=_tags(tag))
        high = sum(1 for skill in emp.skills if skill.level >= 4)
        self.skill_summary_label.configure(
            text=tf(
                "역량 {count}개   ·   숙련(4~5단계) {high}개   ·   자격 {cert}건   ·   교육 {training}건",
                count=len(emp.skills),
                high=high,
                cert=len(emp.certificates),
                training=len(emp.trainings_recent),
            )
        )
        if self._education_editing:
            return
        self._set_text(self.cert_text, "\n".join(emp.certificates))
        self._set_text(self.training_text, "\n".join(emp.trainings_recent))
        self._set_text(self.training_plan_text, "\n".join(emp.trainings_planned))

    def save_education(self) -> None:
        emp = self._current_employee()
        if emp is None:
            return
        updated = self.store.update(
            emp.emp_id,
            certificates=self._lines(self.cert_text),
            trainings_recent=self._lines(self.training_text),
            trainings_planned=self._lines(self.training_plan_text),
        )
        self.current_id = updated.emp_id
        self._education_editing = False
        self.refresh_all()
        self._set_education_mode(False)
        self._flash_status(tr("자격·교육 이력을 저장했습니다."))

    @staticmethod
    def _lines(widget: Any) -> list[str]:
        raw = widget.get("1.0", "end-1c")
        return [line.strip() for line in raw.splitlines() if line.strip()]

    def add_skill(self) -> None:
        emp = self._current_employee()
        if emp is None:
            return
        level_choices = [
            (tf("{level}단계 · {label}", level=level, label=tr(label)), str(level))
            for level, label in SKILL_LEVELS.items()
        ]
        data = FieldDialog.show(
            self,
            "역량 추가",
            [
                {"key": "category", "label": "구분", "kind": "combo",
                 "values": [(tr(kind), kind) for kind in SKILL_CATEGORIES], "default": tr("직무")},
                {"key": "name", "label": "역량 이름", "kind": "entry", "required": True,
                 "hint": "예: PLC, S3ERP, 중국어"},
                {"key": "level", "label": "숙련도", "kind": "combo",
                 "values": level_choices,
                 "default": tf("{level}단계 · {label}", level=3, label=tr(SKILL_LEVELS[3]))},
                {"key": "note", "label": "비고", "kind": "entry",
                 "hint": "인증일, 교육 이수 등"},
            ],
            intro="같은 이름의 역량이 있으면 등급만 갱신됩니다.",
        )
        if not data:
            return
        level = int(to_number(data.get("level", "3")) or 3)
        self.store.add_skill(
            emp.emp_id,
            SkillItem(
                name=data.get("name", ""),
                category=data.get("category", "직무"),
                level=level,
                note=data.get("note", ""),
            ),
        )
        self.refresh_all()
        self._flash_status(tr("역량을 저장했습니다."))

    def remove_skill(self) -> None:
        emp = self._current_employee()
        if emp is None:
            return
        selection = self.skill_tree.selection()
        if not selection:
            messagebox.showinfo(tr("안내"), tr("삭제할 역량을 먼저 선택해 주세요."), parent=self)
            return
        index = int(selection[0])
        if not 0 <= index < len(emp.skills):
            return
        if not messagebox.askyesno(
            tr("삭제"), tf("'{name}' 역량을 삭제할까요?", name=emp.skills[index].name), parent=self
        ):
            return
        emp.skills.pop(index)
        self.store.save()
        self.refresh_all()
        self._flash_status(tr("역량을 삭제했습니다."))

    # --- 탭 ⑤ 근태 & 건강 --------------------------------------------------

    def _build_tab_attendance(self) -> None:
        page = self._make_page(4)
        page.grid_columnconfigure(0, weight=1, uniform="half")
        page.grid_columnconfigure(1, weight=1, uniform="half")
        page.grid_rowconfigure(1, weight=2)
        page.grid_rowconfigure(2, weight=3)
        self.tabs["attendance"] = page

        bar = self._make_toolbar(page, columnspan=2)
        self.attendance_summary_label = self._toolbar_summary(
            bar, tr("근태 · 건강 (연차 잔여는 자동 계산)")
        )
        self.attendance_edit_button = self._toolbar_button(
            bar, 1, tr("수정"), self._start_attendance_edit, "Soft.TButton"
        )
        self.attendance_save_button = self._toolbar_button(
            bar, 2, tr("저장"), self._save_attendance_edit, "Primary.TButton"
        )
        self.attendance_cancel_button = self._toolbar_button(
            bar, 3, tr("취소"), self._cancel_attendance_edit, "Ghost.TButton"
        )

        left = self._section(page, tr(" 근태 "), row=1, column=0, padx=(0, self.px(GAP_SECTION)))
        left.grid_columnconfigure(0, minsize=self.px(FIELD_MIN))
        left.grid_columnconfigure(2, minsize=self.px(FIELD_MIN))
        left.grid_columnconfigure(1, weight=1, uniform="att")
        left.grid_columnconfigure(3, weight=1, uniform="att")

        ttk.Label(left, text=tr("기간"), style="FieldLabel.TLabel").grid(
            row=0, column=0, sticky="w", padx=(0, self.px(GAP_GRID)), pady=(self.px(FIELD_PAD_Y), self.px(FIELD_PAD_Y))
        )
        self.period_var = tk.StringVar()
        self.period_box = ttk.Combobox(
            left,
            textvariable=self.period_var,
            values=[str(date.today().year)],
            font=self.font_body,
            width=12,
            justify="right",
            style="Locked.TCombobox",
        )
        self.period_box.grid(
            row=0, column=1, columnspan=3, sticky="ew",
            pady=(self.px(FIELD_PAD_Y), self.px(FIELD_PAD_Y)),
        )
        self.period_box.bind("<<ComboboxSelected>>", lambda _event: self._load_period())
        self.period_box.bind("<Return>", lambda _event: self._load_period())

        fields = (
            ("annual_granted", "연차 발생(일)"),
            ("annual_used", "연차 사용(일)"),
            ("overtime_hours", "야근(시간)"),
            ("holiday_work_days", "휴일근무(일)"),
            ("business_trips", "출장(회)"),
        )
        self.attendance_vars: dict[str, Any] = {}
        self._attendance_widgets: list[Any] = []
        for index, (key, label) in enumerate(fields):
            row, column = divmod(index, 2)
            row += 1
            ttk.Label(left, text=tr(label), style="FieldLabel.TLabel").grid(
                row=row, column=column * 2, sticky="w",
                padx=(0, self.px(GAP_GRID)), pady=(self.px(FIELD_PAD_Y), self.px(FIELD_PAD_Y)),
            )
            var = tk.StringVar()
            self.attendance_vars[key] = var
            entry = ttk.Entry(
                left, textvariable=var, font=self.font_body, width=10, style="Locked.TEntry"
            )
            entry.configure(justify="right")
            entry.grid(
                row=row, column=column * 2 + 1, sticky="ew",
                padx=(0, self.px(GAP_SECTION) if column == 0 else 0),
                pady=(self.px(FIELD_PAD_Y), self.px(FIELD_PAD_Y)),
            )
            self._attendance_widgets.append(entry)

        # 연차 사용 내역에서 자동으로 합산된 일수
        ttk.Label(left, text=tr("연차 내역 합계"), style="FieldLabel.TLabel").grid(
            row=4, column=0, sticky="w", padx=(0, self.px(GAP_GRID)),
            pady=(self.px(FIELD_PAD_Y), self.px(FIELD_PAD_Y)),
        )
        self.leave_auto_label = ttk.Label(left, text="—", style="H2.TLabel")
        self.leave_auto_label.grid(
            row=4, column=1, columnspan=3, sticky="w",
            pady=(self.px(FIELD_PAD_Y), self.px(FIELD_PAD_Y)),
        )

        ttk.Label(left, text=tr("연차 잔여"), style="FieldLabel.TLabel").grid(
            row=5, column=0, sticky="w", padx=(0, self.px(GAP_GRID)),
            pady=(self.px(FIELD_PAD_Y), self.px(FIELD_PAD_Y)),
        )
        self.leave_label = ttk.Label(left, text="—", style="H2.TLabel")
        self.leave_label.grid(
            row=5, column=1, columnspan=3, sticky="w",
            pady=(self.px(FIELD_PAD_Y), self.px(FIELD_PAD_Y)),
        )

        ttk.Label(left, text=tr("비고"), style="FieldLabel.TLabel").grid(
            row=6, column=0, sticky="nw", padx=(0, self.px(GAP_GRID)),
            pady=(self.px(FIELD_PAD_Y), self.px(FIELD_PAD_Y)),
        )
        self.attendance_note = self._make_text(left, height=3, width=28)
        self.attendance_note.grid(
            row=6, column=1, columnspan=3, sticky="nsew", pady=(self.px(FIELD_PAD_Y), self.px(FIELD_PAD_Y))
        )
        left.grid_rowconfigure(6, weight=1)

        right = self._section(page, tr(" 건강 · 컨디션 "), row=1, column=1)
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(1, weight=1)
        ttk.Label(
            right, text=tr("건강 유의사항 (업무 조정에 필요한 최소한만)"), style="FieldLabel.TLabel"
        ).grid(row=0, column=0, sticky="w")
        self.health_text = self._make_text(right, height=6, width=40)
        self.health_text.grid(row=1, column=0, sticky="nsew", pady=(self.px(4), self.px(GAP_SECTION)))
        ttk.Label(right, text=tr("최근 컨디션 기록"), style="FieldLabel.TLabel").grid(
            row=2, column=0, sticky="w", pady=(0, self.px(4))
        )
        self.condition_label = ttk.Label(
            right, text="—", style="MutedOnCard.TLabel", justify="left",
            wraplength=self.px(460),
        )
        self.condition_label.grid(row=3, column=0, sticky="w")

        # 연차 사용 내역 — 표 + 등록/상태 변경/삭제
        leave = self._section(
            page, tr(" 연차 사용 내역 "), row=2, column=0, columnspan=2,
            pady=(self.px(GAP_SECTION), 0),
        )
        leave.grid_columnconfigure(0, weight=1)
        leave.grid_rowconfigure(1, weight=1)
        leave_bar = ttk.Frame(leave, style="Card.TFrame")
        leave_bar.grid(row=0, column=0, sticky="ew", pady=(0, self.px(GAP_GRID)))
        leave_bar.grid_columnconfigure(0, weight=1)
        self.leave_summary_label = ttk.Label(leave_bar, text="", style="Hint.TLabel")
        self.leave_summary_label.grid(row=0, column=0, sticky="w")
        ttk.Button(
            leave_bar, text=tr("+ 연차 사용 등록"), command=self.add_leave, style="Primary.TButton"
        ).grid(row=0, column=1, sticky="e", padx=(self.px(GAP_GRID), 0))
        ttk.Button(
            leave_bar, text=tr("상태 변경"), command=self.change_leave_status, style="Soft.TButton"
        ).grid(row=0, column=2, sticky="e", padx=(self.px(GAP_GRID), 0))
        ttk.Button(
            leave_bar, text=tr("선택 삭제"), command=self.remove_leave, style="Danger.TButton"
        ).grid(row=0, column=3, sticky="e", padx=(self.px(GAP_GRID), 0))

        holder = ttk.Frame(leave, style="Card.TFrame")
        holder.grid(row=1, column=0, sticky="nsew")
        self.leave_tree = self._make_table(
            holder,
            (
                ("period", tr("기간"), 196, "center"),
                ("kind", tr("유형"), 110, "center"),
                ("days", tr("일수"), 70, "e"),
                ("reason", tr("사유"), 330, "w"),
                ("status", tr("상태"), 92, "center"),
            ),
            height=4,
        )
        self._table_with_scroll(holder, self.leave_tree)
        self.leave_tree.tag_configure("approved", foreground=OK)
        self.leave_tree.tag_configure("rejected", foreground=MUTED)
        self._leave_rows: list[LeaveRecord] = []

        self._set_attendance_mode(False)

    # --- 근태 잠금 / 편집 -------------------------------------------------

    def _set_attendance_mode(self, editing: bool) -> None:
        self._attendance_editing = bool(editing)
        for widget in getattr(self, "_attendance_widgets", []):
            widget.configure(state="normal" if editing else "disabled")
        if hasattr(self, "period_box"):
            self.period_box.configure(state="normal" if editing else "disabled")
        for widget in (getattr(self, "attendance_note", None), getattr(self, "health_text", None)):
            if widget is not None:
                widget.configure(state="normal" if editing else "disabled")
        if not hasattr(self, "attendance_edit_button"):
            return
        if editing:
            self.attendance_edit_button.grid_remove()
            self.attendance_save_button.grid()
            self.attendance_cancel_button.grid()
        else:
            self.attendance_save_button.grid_remove()
            self.attendance_cancel_button.grid_remove()
            self.attendance_edit_button.grid()

    def _start_attendance_edit(self) -> None:
        if self._current_employee() is None:
            return
        self._set_attendance_mode(True)
        if self._attendance_widgets:
            self._attendance_widgets[0].focus_set()

    def _cancel_attendance_edit(self) -> None:
        emp = self._current_employee()
        self._attendance_editing = False
        if emp is not None:
            self._load_attendance(emp)
        self._set_attendance_mode(False)

    def _load_attendance(self, emp: Employee) -> None:
        periods = attendance_periods(emp)
        self.period_box.configure(values=periods)
        record = emp.current_attendance
        if not self._attendance_editing:
            self.period_var.set(record.period if record else periods[0])
            self._fill_attendance(record, emp)
            self._set_text(self.health_text, emp.health_notes)
        conditions = condition_notes(emp)
        if conditions:
            self.condition_label.configure(
                text="\n".join(f"{when} · {title}" for when, title in conditions)
            )
        else:
            self.condition_label.configure(text=tr("최근 3개월 컨디션 기록이 없습니다."))
        self._load_leaves(emp, self.period_var.get().strip() or None)

    def _fill_attendance(self, record: AttendanceRecord | None, emp: Employee | None = None) -> None:
        values = attendance_values(record)
        for key, var in self.attendance_vars.items():
            var.set(values.get(key, ""))
        self._set_text(self.attendance_note, values.get("note", ""))
        if record is None or emp is None:
            self.leave_label.configure(text="—")
            self.leave_auto_label.configure(text="—")
            return
        approved_count = len(
            [r for r in emp.leaves_in_period(record.period) if r.counts_against_annual]
        )
        self.leave_auto_label.configure(
            text=tf(
                "승인 {days}일 ({count}건)",
                days=f"{emp.approved_leave_days(record.period):g}",
                count=approved_count,
            )
        )
        self.leave_label.configure(
            text=tf("{n}일", n=f"{emp.attendance_remaining_total(record):g}")
        )

    def _load_period(self) -> None:
        emp = self._current_employee()
        if emp is None:
            return
        period = self.period_var.get().strip()
        record = next((item for item in emp.attendance if item.period == period), None)
        self._fill_attendance(record, emp)
        self._load_leaves(emp, period or None)
        if record is None:
            self.leave_label.configure(text="—")
            self.leave_auto_label.configure(text="—")

    def _load_leaves(self, emp: Employee, period: str | None = None) -> None:
        period = period or (self.period_var.get().strip() if hasattr(self, "period_var") else "")
        rows = leave_table_rows(emp, period or None)
        self._leave_rows = leave_id_rows(emp, period or None)
        self.leave_tree.delete(*self.leave_tree.get_children())
        for index, (record, row) in enumerate(zip(self._leave_rows, rows)):
            tag = "approved" if record.status == "승인" else ("rejected" if record.status == "반려" else "")
            self.leave_tree.insert("", "end", iid=str(index), values=row, tags=_tags(tag))
        summary = leave_summary(emp, period or str(date.today().year))
        self.leave_summary_label.configure(
            text=tf(
                "등록 {count}건   ·   승인 반영 {days}일   ·   사용 합계 {total}일   ·   잔여 {remaining}일",
                count=summary["count"],
                days=f"{summary['approved']:g}",
                total=f"{summary['used']:g}",
                remaining=f"{summary['remaining']:g}",
            )
        )

    def _selected_leave(self) -> LeaveRecord | None:
        selection = self.leave_tree.selection()
        if not selection:
            return None
        try:
            index = int(selection[0])
        except ValueError:
            return None
        rows = getattr(self, "_leave_rows", [])
        return rows[index] if 0 <= index < len(rows) else None

    def _leave_fields(self) -> list[dict[str, Any]]:
        """연차 사용 등록 폼의 입력 항목(모든 값은 저장할 한국어 원문)."""
        return [
            {"key": "start_date", "label": "시작일", "kind": "entry",
             "default": date.today().isoformat(), "required": True},
            {"key": "end_date", "label": "마지막 날", "kind": "entry",
             "default": date.today().isoformat()},
            {"key": "kind", "label": "유형", "kind": "combo",
             "values": [(tr(kind), kind) for kind in LEAVE_KINDS], "default": tr("연차")},
            {"key": "days", "label": "일수", "kind": "number", "default": "1",
             "hint": "일수는 유형·기간으로 자동 계산됩니다"},
            {"key": "reason", "label": "사유", "kind": "entry"},
            {"key": "status", "label": "상태", "kind": "combo",
             "values": [(tr(status), status) for status in LEAVE_STATUSES],
             "default": tr("신청")},
        ]

    @staticmethod
    def _sync_leave_days(dialog: Any) -> None:
        """유형·기간이 바뀌면 일수를 자동으로 다시 계산합니다."""
        data = dialog.snapshot()
        days = compute_leave_days(
            data.get("kind", "연차"), data.get("start_date", ""), data.get("end_date", "")
        )
        dialog.set_value("days", f"{days:g}")

    def add_leave(self) -> None:
        emp = self._current_employee()
        if emp is None:
            return

        data = FieldDialog.show(
            self,
            "연차 사용 등록",
            self._leave_fields(),
            intro="등록한 내역이 승인되면 연차 사용·잔여가 자동으로 다시 계산됩니다.",
            width=520,
            on_change=self._sync_leave_days,
        )
        if not data:
            return
        days = to_number(data.get("days"))
        if days is None or days <= 0:
            days = compute_leave_days(
                data.get("kind", "연차"), data.get("start_date", ""), data.get("end_date", "")
            )
        record = self.store.add_leave(
            emp.emp_id,
            LeaveRecord(
                start_date=data.get("start_date", ""),
                end_date=data.get("end_date", ""),
                kind=data.get("kind", "연차"),
                days=days,
                reason=data.get("reason", ""),
                status=data.get("status", "신청"),
            ),
        )
        self.refresh_all()
        record_year = record.start_date[:4]
        if record_year and record_year != self.period_var.get().strip():
            self.period_var.set(record_year)
            self._load_period()
        self._flash_status(tr("연차 사용 내역을 등록했습니다."))

    def change_leave_status(self) -> None:
        emp = self._current_employee()
        record = self._selected_leave() if emp is not None else None
        if emp is None or record is None:
            messagebox.showinfo(
                tr("안내"), tr("상태를 바꿀 연차 내역을 먼저 선택해 주세요."), parent=self
            )
            return
        data = FieldDialog.show(
            self,
            "연차 내역 상태 변경",
            [
                {"key": "status", "label": "새 상태", "kind": "combo",
                 "values": [(tr(status), status) for status in LEAVE_STATUSES],
                 "default": tr(record.status)},
            ],
            intro="선택한 내역의 상태를 바꿉니다. 승인 건만 연차 사용일수에 합산됩니다.",
            width=440,
        )
        if not data:
            return
        self.store.set_leave_status(emp.emp_id, record.id, data.get("status", "신청"))
        self.refresh_all()
        self._flash_status(tr("연차 내역 상태를 변경했습니다."))

    def remove_leave(self) -> None:
        emp = self._current_employee()
        record = self._selected_leave() if emp is not None else None
        if emp is None or record is None:
            messagebox.showinfo(
                tr("안내"), tr("삭제할 연차 내역을 먼저 선택해 주세요."), parent=self
            )
            return
        if not messagebox.askyesno(
            tr("삭제"),
            tf(
                "{period} {kind} {days}일 내역을 삭제할까요?",
                period=record.period_text,
                kind=tr(record.kind),
                days=f"{record.days:g}",
            ),
            parent=self,
        ):
            return
        self.store.remove_leave(emp.emp_id, record.id)
        self.refresh_all()
        self._flash_status(tr("연차 내역을 삭제했습니다."))

    def _save_attendance_edit(self) -> None:
        emp = self._current_employee()
        if emp is None:
            return
        period = self.period_var.get().strip() or str(date.today().year)
        record = AttendanceRecord(
            period=period,
            annual_granted=to_number(self.attendance_vars["annual_granted"].get()) or 0.0,
            annual_used=to_number(self.attendance_vars["annual_used"].get()) or 0.0,
            overtime_hours=to_number(self.attendance_vars["overtime_hours"].get()) or 0.0,
            holiday_work_days=to_number(self.attendance_vars["holiday_work_days"].get()) or 0.0,
            business_trips=to_number(self.attendance_vars["business_trips"].get()) or 0,
            note=self._get_text(self.attendance_note),
        )
        self.store.set_attendance(emp.emp_id, record)
        self.store.update(emp.emp_id, health_notes=self._get_text(self.health_text))
        self._attendance_editing = False
        self.refresh_all()
        self.period_var.set(period)
        self._load_period()
        self._set_attendance_mode(False)
        self._flash_status(tf("{period} 근태를 저장했습니다.", period=period))

    def save_attendance(self) -> None:
        """(예전 이름) 근태 저장 — 수정 모드의 저장과 같습니다."""
        self._save_attendance_edit()

    def save_health(self) -> None:
        emp = self._current_employee()
        if emp is None:
            return
        updated = self.store.update(emp.emp_id, health_notes=self._get_text(self.health_text))
        self.current_id = updated.emp_id
        self.refresh_all()
        self._flash_status(tr("건강 유의사항을 저장했습니다."))

    # --- 탭 ⑥ 특이사항 -----------------------------------------------------

    def _build_tab_timeline(self) -> None:
        page = self._make_page(5)
        page.grid_rowconfigure(1, weight=3)
        page.grid_rowconfigure(3, weight=2)
        self.tabs["timeline"] = page

        bar = self._make_toolbar(page)
        self.timeline_summary_label = self._toolbar_summary(bar, tr("특이사항 요약"))
        self._toolbar_button(bar, 1, tr("+ 특이사항 추가"), self.add_timeline_note, "Primary.TButton")
        self._toolbar_button(bar, 2, tr("선택 삭제"), self.remove_timeline_note, "Danger.TButton")

        holder = ttk.Frame(page, style="Card.TFrame")
        holder.grid(row=1, column=0, sticky="nsew")
        self.timeline_tree = self._make_table(
            holder,
            (
                ("date", tr("날짜"), 110, "center"),
                ("category", tr("구분"), 90, "center"),
                ("title", tr("제목"), 330, "w"),
                ("follow", tr("후속 조치"), 320, "w"),
            ),
            height=8,
        )
        self._table_with_scroll(holder, self.timeline_tree)
        self.timeline_tree.bind("<<TreeviewSelect>>", lambda _event: self._show_timeline_detail())
        self.timeline_tree.tag_configure("칭찬", foreground=OK)
        self.timeline_tree.tag_configure("지도", foreground=WARN)
        self.timeline_tree.tag_configure("경조사", foreground=VIOLET)
        self.timeline_tree.tag_configure("컨디션", foreground=DANGER)
        self.timeline_tree.tag_configure("기타", foreground=MUTED)

        ttk.Label(page, text=tr("선택한 기록의 내용"), style="FieldLabel.TLabel").grid(
            row=2, column=0, sticky="w", pady=(self.px(GAP_SECTION), self.px(4))
        )
        self.timeline_detail = self._make_text(page, height=5, width=80)
        self.timeline_detail.grid(row=3, column=0, sticky="nsew")
        self.timeline_detail.configure(state="disabled")

    def _load_timeline(self, emp: Employee) -> None:
        self.timeline_tree.delete(*self.timeline_tree.get_children())
        for index, row_date, category, title, follow in timeline_rows(emp):
            self.timeline_tree.insert(
                "", "end", iid=str(index), values=(row_date, category, title, follow),
                tags=(category,),
            )
        counts: dict[str, int] = {}
        for note in emp.timeline:
            counts[note.category] = counts.get(note.category, 0) + 1
        summary = "   ·   ".join(
            tf("{name} {count}건", name=tr(name), count=counts[name])
            for name in NOTE_CATEGORIES
            if counts.get(name)
        )
        self.timeline_summary_label.configure(
            text=tf("기록 {count}건", count=len(emp.timeline)) + (f"   ·   {summary}" if summary else "")
        )
        rows = self.timeline_tree.get_children()
        if rows:
            self.timeline_tree.selection_set(rows[0])
        self._show_timeline_detail()

    def _show_timeline_detail(self) -> None:
        emp = self._current_employee()
        selection = self.timeline_tree.selection()
        if emp is None or not selection:
            self._set_readonly_text(self.timeline_detail, "")
            return
        index = int(selection[0])
        if not 0 <= index < len(emp.timeline):
            return
        note = emp.timeline[index]
        lines = [f"[{tr(note.category)}] {note.title}   ({note.date})"]
        if note.detail:
            lines.append("")
            lines.append(note.detail)
        if note.follow_up:
            lines.append("")
            lines.append(tf("후속 조치: {value}", value=note.follow_up))
        self._set_readonly_text(self.timeline_detail, "\n".join(lines))

    def add_timeline_note(self) -> None:
        emp = self._current_employee()
        if emp is None:
            return
        data = FieldDialog.show(
            self,
            "특이사항 추가",
            [
                {"key": "date", "label": "날짜", "kind": "entry",
                 "default": date.today().isoformat(), "required": True},
                {"key": "category", "label": "구분", "kind": "combo",
                 "values": [(tr(category), category) for category in NOTE_CATEGORIES],
                 "default": tr("칭찬")},
                {"key": "title", "label": "제목", "kind": "entry", "required": True,
                 "hint": "한 줄 요약"},
                {"key": "detail", "label": "내용", "kind": "text", "height": 4},
                {"key": "follow_up", "label": "후속 조치", "kind": "entry"},
            ],
            intro="칭찬·지도·경조사·컨디션을 남겨 두면 기억 대신 기록으로 남습니다.",
            width=540,
        )
        if not data:
            return
        self.store.add_note(
            emp.emp_id,
            TimelineNote(
                date=data.get("date", ""),
                category=data.get("category", "기타"),
                title=data.get("title", ""),
                detail=data.get("detail", ""),
                follow_up=data.get("follow_up", ""),
            ),
        )
        self.refresh_all()
        self._flash_status(tr("특이사항을 저장했습니다."))

    def remove_timeline_note(self) -> None:
        emp = self._current_employee()
        if emp is None:
            return
        selection = self.timeline_tree.selection()
        if not selection:
            messagebox.showinfo(tr("안내"), tr("삭제할 기록을 먼저 선택해 주세요."), parent=self)
            return
        index = int(selection[0])
        if not 0 <= index < len(emp.timeline):
            return
        note = emp.timeline[index]
        if not messagebox.askyesno(
            tr("삭제"), tf("{date} '{title}' 기록을 삭제할까요?", date=note.date, title=note.title), parent=self
        ):
            return
        emp.timeline.pop(index)
        self.store.save()
        self.refresh_all()
        self._flash_status(tr("특이사항을 삭제했습니다."))

    # --- 팀원 추가 · 예시 데이터 -------------------------------------------

    def add_employee(self) -> None:
        data = FieldDialog.show(
            self,
            "팀원 추가",
            [
                {"key": "emp_id", "label": "사번", "kind": "entry", "required": True,
                 "hint": "예: PS-2301"},
                {"key": "name", "label": "이름", "kind": "entry", "required": True},
                {"key": "part", "label": "파트", "kind": "combo",
                 "values": [(tr(choice), choice) for choice in part_choices(self.store)],
                 "default": tr("생산관리파트"), "readonly": False},
                {"key": "position", "label": "직급", "kind": "combo",
                 "values": [(tr(choice), choice) for choice in POSITIONS],
                 "default": tr("사원"), "readonly": False},
                {"key": "title", "label": "직책", "kind": "entry", "hint": "없으면 비워 두세요"},
                {"key": "hire_date", "label": "입사일", "kind": "entry",
                 "default": date.today().isoformat()},
                {"key": "birth_date", "label": "생년월일", "kind": "entry"},
                {"key": "phone", "label": "연락처", "kind": "entry"},
                {"key": "email", "label": "이메일", "kind": "entry"},
                {"key": "emergency_contact", "label": "비상연락처", "kind": "entry"},
                {"key": "employment_type", "label": "고용형태", "kind": "combo",
                 "values": [(tr(kind), kind) for kind in EMPLOYMENT_TYPES],
                 "default": tr("정규")},
                {"key": "visa_status", "label": "체류자격", "kind": "entry",
                 "hint": "외국인만 (예: E-9, 2027-03-31 만료)"},
            ],
            intro="사번과 이름은 필수입니다. 나머지는 나중에 화면에서 채울 수 있습니다.",
            width=560,
        )
        if not data:
            return
        employee = Employee(
            emp_id=data.get("emp_id", ""),
            name=data.get("name", ""),
            part=data.get("part", ""),
            position=data.get("position", ""),
            title=data.get("title", ""),
            hire_date=data.get("hire_date", ""),
            birth_date=data.get("birth_date", ""),
            phone=data.get("phone", ""),
            email=data.get("email", ""),
            emergency_contact=data.get("emergency_contact", ""),
            employment_type=data.get("employment_type", "정규"),
            visa_status=data.get("visa_status", ""),
        )
        try:
            saved = self.store.add(employee)
        except DuplicateEmployee as error:
            messagebox.showerror(tr("사번 중복"), str(error), parent=self)
            return
        except ValueError as error:
            messagebox.showerror(tr("추가 실패"), str(error), parent=self)
            return
        self.current_id = saved.emp_id
        self.refresh_all()
        self._flash_status(tf("{name} 팀원을 추가했습니다.", name=saved.name))

    def load_sample_data(self) -> None:
        if len(self.store) and not messagebox.askyesno(
            tr("예시 데이터"),
            tr(
                "이미 등록된 팀원이 있습니다.\n예시 데이터 3명으로 덮어쓸까요?\n\n"
                "(지금 데이터는 사라집니다. 먼저 엑셀로 백업해 두는 것을 권합니다.)"
            ),
            parent=self,
        ):
            return
        count = self.store.seed(build_sample_employees(), overwrite=True)
        self.current_id = None
        self.refresh_all(select_first=True)
        self._flash_status(tf("예시 팀원 {count}명을 불러왔습니다. (모두 가상 인물)", count=count))

    # --- 내보내기 ---------------------------------------------------------

    def export_excel(self) -> None:
        if len(self.store) == 0:
            messagebox.showinfo(
                tr("안내"), tr("팀원 데이터가 없습니다. 먼저 팀원을 추가해 주세요."), parent=self
            )
            return
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        target = filedialog.asksaveasfilename(
            parent=self,
            title=tr("엑셀 관리 문서 저장"),
            initialdir=str(OUTPUT_DIR),
            initialfile=default_excel_path().name,
            defaultextension=".xlsx",
            filetypes=[(tr("엑셀 통합 문서"), "*.xlsx")],
        )
        if not target:
            return
        try:
            from .exporter_excel import export_workbook  # openpyxl이 없으면 여기서 안내
        except Exception as error:  # pragma: no cover - openpyxl 미설치
            messagebox.showerror(
                tr("openpyxl 필요"),
                tr(
                    "엑셀 파일을 만들려면 openpyxl 이 필요합니다.\n\n"
                    "실행하기.bat 을 다시 더블클릭하면 자동으로 설치합니다.\n"
                    "또는 명령 창에서:  pip install openpyxl\n\n"
                    "({error})"
                ).format(error=error),
                parent=self,
            )
            return
        try:
            saved = export_workbook(self.store.all(), target, team_name=TEAM_NAME, manager=MANAGER)
        except OSError as error:
            messagebox.showerror(
                tr("저장 실패"), tf("파일을 저장하지 못했습니다.\n{error}", error=error), parent=self
            )
            return
        except Exception as error:  # pragma: no cover - 예상 밖 오류
            messagebox.showerror(tr("저장 실패"), str(error), parent=self)
            return
        self._flash_status(tf("엑셀 문서를 만들었습니다: {path}", path=saved))
        if messagebox.askyesno(
            tr("엑셀 문서 완성"),
            tf("엑셀 관리 문서를 만들었습니다.\n\n{path}\n\n지금 열어 볼까요?", path=saved),
            parent=self,
        ):
            if not open_path(saved):
                messagebox.showinfo(
                    tr("안내"), tf("파일을 직접 열어 주세요:\n{path}", path=saved), parent=self
                )

    def export_cards_html(self) -> None:
        if len(self.store) == 0:
            messagebox.showinfo(
                tr("안내"), tr("팀원 데이터가 없습니다. 먼저 팀원을 추가해 주세요."), parent=self
            )
            return
        default_dir = default_card_dir()
        default_dir.mkdir(parents=True, exist_ok=True)
        target_dir = filedialog.askdirectory(
            parent=self,
            title=tr("HTML 카드 저장 폴더"),
            initialdir=str(default_dir),
        )
        if not target_dir:
            return
        try:
            from .exporter_html import export_cards
        except Exception as error:  # pragma: no cover
            messagebox.showerror(tr("생성 실패"), str(error), parent=self)
            return
        try:
            paths = export_cards(
                self.store.all(), target_dir, team_name=TEAM_NAME, manager=MANAGER
            )
        except OSError as error:
            messagebox.showerror(
                tr("저장 실패"), tf("폴더에 저장하지 못했습니다.\n{error}", error=error), parent=self
            )
            return
        index = Path(target_dir) / "index.html"
        self._flash_status(
            tf("HTML 카드 {count}개를 만들었습니다: {path}", count=len(paths), path=target_dir)
        )
        if messagebox.askyesno(
            tr("HTML 카드 완성"),
            tf(
                "카드 {count}개와 목록(index.html)을 만들었습니다.\n\n{path}\n\n지금 열어 볼까요?",
                count=len(paths),
                path=target_dir,
            ),
            parent=self,
        ):
            if not open_path(index):
                messagebox.showinfo(
                    tr("안내"), tf("파일을 직접 열어 주세요:\n{path}", path=index), parent=self
                )

    # --- 상태 · 새로고침 ---------------------------------------------------

    def _current_employee(self) -> Employee | None:
        if not self.current_id:
            return None
        return self.store.find(self.current_id)

    def _refresh_part_values(self) -> None:
        values = part_filter_values(self.store)
        self._part_map = {tr(value): value for value in values}
        self.part_box.configure(values=[tr(value) for value in values])
        if self.part_var.get() not in self._part_map:
            self.part_var.set(tr(PART_ALL))

    def _canonical_part(self, display: str) -> str:
        return self._part_map.get(display, display)

    def _filtered_employees(self) -> list[Employee]:
        part = self._canonical_part(self.part_var.get())
        query = self.search_var.get().strip()
        return self.store.list(part=None if part == PART_ALL else part, query=query or None)

    def refresh_sidebar(self) -> None:
        if not hasattr(self, "employee_tree"):
            return
        rows = self._filtered_employees()
        self._suspend_select = True
        try:
            self.employee_tree.delete(*self.employee_tree.get_children())
            for emp in rows:
                self.employee_tree.insert(
                    "", "end", iid=emp.emp_id, values=employee_row_values(emp)
                )
            if self.current_id and self.employee_tree.exists(self.current_id):
                self.employee_tree.selection_set(self.current_id)
                self.employee_tree.see(self.current_id)
        finally:
            self._suspend_select = False
        total = len(self.store)
        if len(rows) == total:
            self.count_label.configure(text=tf("팀원 {n}명", n=total))
        else:
            self.count_label.configure(
                text=tf("검색 결과 {n}명 / 전체 {total}명", n=len(rows), total=total)
            )

    def refresh_all(self, select_first: bool = False) -> None:
        self._refresh_part_values()
        if select_first or not self.current_id or self.store.find(self.current_id) is None:
            rows = self._filtered_employees() or self.store.all()
            self.current_id = rows[0].emp_id if rows else None
        self.refresh_sidebar()
        emp = self._current_employee()
        if emp is None:
            self._show_empty()
        else:
            self._load_employee(emp)
        self._refresh_status()

    def _load_employee(self, emp: Employee) -> None:
        self.empty.grid_remove()
        self.notebook.grid()
        self.name_label.configure(text=emp.name or emp.emp_id)
        meta = [emp.emp_id, tr(emp.part), tr(emp.position)]
        if emp.title:
            meta.append(tr(emp.title))
        meta = [item for item in meta if item]
        line = "   ·   ".join(meta)
        extras = []
        if emp.hire_date:
            tenure = emp.tenure_years
            extras.append(
                tf("입사 {date}", date=emp.hire_date)
                + (tf("(근속 {years}년)", years=f"{tenure:g}") if tenure is not None else "")
            )
        if emp.employment_type:
            extras.append(tr(emp.employment_type))
        if emp.visa_status and emp.visa_status != "해당 없음(내국인)":
            extras.append(tf("체류 {value}", value=emp.visa_status))
        self.meta_label.configure(text=line + ("   ·   " + "   ·   ".join(extras) if extras else ""))
        self._refresh_chips(emp)
        if not self._basic_editing:
            self._load_basic(emp)
        self._load_kpi(emp)
        self._load_one_on_one(emp)
        self._load_skills(emp)
        self._load_attendance(emp)
        self._load_timeline(emp)

    @staticmethod
    def _tone_color(tone: str) -> str:
        return {
            "ok": OK,
            "danger": DANGER,
            "muted": MUTED,
        }.get(tone, NAVY)

    def _refresh_chips(self, emp: Employee) -> None:
        """상단 요약 칩을 선택 기간 기준으로 다시 채웁니다."""
        for key, (_caption, value, tone) in zip(
            ("kpi", "ononone", "action", "leave"), stat_chips(emp, self.kpi_period)
        ):
            widget = self._chip_values.get(key)
            if widget is not None:
                widget.configure(text=value, foreground=self._tone_color(tone))

    def _fit_meta_wrap(self, _event: Any = None) -> None:
        """머리글 요약줄이 칩에 가려 잘리지 않도록 남는 폭만큼 줄바꿈합니다."""
        if not hasattr(self, "chips"):
            return
        available = (
            self.header.winfo_width() - self.chips.winfo_reqwidth() - self.px(56)
        )
        available = max(self.px(160), available)
        if abs(available - self._meta_wrap) > self.px(2):
            self._meta_wrap = available
            self.meta_label.configure(wraplength=available)

    def _show_empty(self) -> None:
        self.notebook.grid_remove()
        self.empty.grid()
        self.name_label.configure(text=tr("팀원을 추가해 주세요"))
        self.meta_label.configure(text=tr("아직 등록된 팀원이 없습니다."))
        for widget in self._chip_values.values():
            widget.configure(text="—", foreground=NAVY)

    def _refresh_status(self) -> None:
        updated = self.store.updated_at or "—"
        if "T" in updated:
            updated = updated.replace("T", " ")[:16]
        self.status_label.configure(
            text=tf(
                "데이터  {path}   ·   마지막 저장 {updated}   ·   팀원 {n}명",
                path=self.store.path,
                updated=updated,
                n=len(self.store),
            )
        )

    def _flash_status(self, message: str) -> None:
        if not hasattr(self, "status_note"):
            return
        self.status_note.configure(text=f"✓ {message}", foreground=OK)
        if self._status_job:
            try:
                self.after_cancel(self._status_job)
            except Exception:
                pass
        self._status_job = self.after(6000, self._clear_flash)

    def _clear_flash(self) -> None:
        self._status_job = None
        if hasattr(self, "status_note"):
            self.status_note.configure(text="", foreground=MUTED)

    # --- 이벤트 -----------------------------------------------------------

    def _on_select_employee(self, _event: Any = None) -> None:
        if self._suspend_select:
            return
        selection = self.employee_tree.selection()
        if not selection:
            return
        emp = self.store.find(selection[0])
        if emp is None:
            return
        if emp.emp_id == self.current_id:
            # 저장 후 목록을 다시 그릴 때 같은 팀원이 다시 선택되어도
            # 화면(과 '저장했습니다' 안내)을 지우지 않습니다.
            self._refresh_status()
            return
        self.current_id = emp.emp_id
        self._set_basic_mode(False)
        self._set_education_mode(False)
        self._set_attendance_mode(False)
        self._load_employee(emp)
        self._refresh_status()

    def _bind_keys(self) -> None:
        self.bind("<Control-f>", lambda _event: self._focus_search())
        self.bind("<Control-s>", lambda _event: self._save_shortcut())
        self.bind("<F5>", lambda _event: self.refresh_all())

    def _save_shortcut(self) -> str:
        """Ctrl+S — 편집 중일 때만 저장합니다(잠긴 화면은 그대로)."""
        if self._basic_editing:
            self.save_basic()
        return "break"

    def _focus_search(self) -> str:
        self.search_entry.focus_set()
        self.search_entry.select_range(0, "end")
        return "break"

    def _first_run_prompt(self) -> None:
        if not needs_sample_data(self.store):
            return
        self.update_idletasks()
        if messagebox.askyesno(
            tr("처음 실행"),
            tr(
                "등록된 팀원이 없습니다.\n\n예시 팀원 3명 데이터를 불러올까요?\n"
                "(모두 가상 인물이라 그대로 화면을 둘러볼 수 있습니다. 나중에 지우고 실제 팀원을 넣으면 됩니다.)"
            ),
            parent=self,
        ):
            count = self.store.seed(build_sample_employees(), overwrite=True)
            self.current_id = None
            self.refresh_all(select_first=True)
            self._flash_status(tf("예시 팀원 {count}명을 불러왔습니다.", count=count))
        else:
            self._show_empty()


# --- 실행 -------------------------------------------------------------------


def main(data_path: str | Path | None = None) -> int:
    """GUI 앱을 실행합니다. tkinter가 없으면 안내만 하고 1을 돌려줍니다."""
    if not TK_AVAILABLE:  # pragma: no cover - tkinter 없는 환경
        print("이 환경에는 tkinter가 없어 GUI를 열 수 없습니다.")
        print(f"  원인: {TK_IMPORT_ERROR}")
        print("Windows용 파이썬(python.org 설치 파일)에는 tkinter가 기본 포함됩니다.")
        print("리눅스라면: sudo apt install python3-tk")
        return 1
    _enable_windows_dpi()
    store = EmployeeStore(data_path or DEFAULT_DATA_PATH)
    app = TeamManagerApp(store=store)
    app.mainloop()
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
