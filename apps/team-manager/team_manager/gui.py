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

from .models import (
    ACTION_STATUSES,
    GRADES,
    NOTE_CATEGORIES,
    ONEOONE_KINDS,
    ROLE_KINDS,
    SKILL_LEVELS,
    ActionItem,
    AttendanceRecord,
    Employee,
    KPIItem,
    OneOnOneLog,
    RoleAssignment,
    SkillItem,
    TimelineNote,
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
    meta = " · ".join(part for part in (emp.part, emp.position) if part)
    score = emp.kpi_score
    return (emp.name or emp.emp_id, meta or "—", "—" if score is None else f"{score:.0f}%")


def one_on_one_gap_text(emp: Employee) -> str:
    gap = emp.days_since_one_on_one
    if gap is None:
        return "기록 없음"
    if gap <= 0:
        return "오늘"
    return f"{gap}일 전"


def leave_remaining_text(emp: Employee) -> str:
    record = emp.current_attendance
    if record is None:
        return "—"
    return f"{record.annual_remaining:g}일"


def stat_chips(emp: Employee) -> list[tuple[str, str, str]]:
    """상단 요약 칩: (제목, 값, 색) 목록."""
    score = emp.kpi_score
    chips = [
        ("KPI 달성률", "—" if score is None else f"{score:.1f}%", tone_of(score)),
        ("최근 1on1", one_on_one_gap_text(emp), "ink"),
        ("미완료 Action", f"{len(emp.open_actions)}건", "ink"),
        ("연차 잔여", leave_remaining_text(emp), "ink"),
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
                kpi.name or "(이름 없음)",
                number_text(kpi.weight, "%") if kpi.weight else "—",
                value_text(kpi.target, kpi.target_value, kpi.unit),
                value_text(kpi.actual, kpi.actual_value, kpi.unit),
                "—" if achievement is None else f"{achievement:.1f}%",
                kpi.grade or "—",
            )
        )
    return rows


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
        (role.kind, role.area or "—", role.detail or "", role.backup_for or "")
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
        (index, log.date or "—", log.kind or "—", log.topic or "(주제 없음)")
        for index, log in ordered
    ]


def action_rows(log: OneOnOneLog) -> list[tuple[str, str, str]]:
    return [(item.text, item.due or "—", item.status) for item in log.action_items]


def skill_rows(emp: Employee) -> list[tuple[str, str, str, str]]:
    """역량 표: 구분 / 역량 / 숙련도 / 비고."""
    rows = []
    for skill in emp.skills:
        rows.append(
            (
                skill.category,
                skill.name or "—",
                f"{skill.level}단계 · {SKILL_LEVELS.get(skill.level, '')}",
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
        (index, note.date or "—", note.category, note.title or "—", note.follow_up or "")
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
    """윈도우 고해상도 화면에서 글자가 흐려지지 않게."""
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
    """

    def __init__(
        self,
        master: Any,
        title: str,
        fields: Sequence[dict[str, Any]],
        intro: str = "",
        ok_text: str = "저장",
        width: int = 520,
    ) -> None:
        super().__init__(master)
        self.result: dict[str, str] | None = None
        self._fields = list(fields)
        self._vars: dict[str, Any] = {}
        self._texts: dict[str, Any] = {}

        self.title(title)
        self.configure(background=CARD)
        self.resizable(False, False)
        self.transient(master)
        body = ttk.Frame(self, style="Card.TFrame", padding=(22, 18))
        body.pack(fill="both", expand=True)

        ttk.Label(body, text=title, style="H2.TLabel").pack(anchor="w")
        if intro:
            ttk.Label(
                body,
                text=intro,
                style="MutedOnCard.TLabel",
                justify="left",
                wraplength=width - 60,
            ).pack(anchor="w", pady=(4, 10))
        else:
            ttk.Frame(body, style="Card.TFrame", height=8).pack()

        form = ttk.Frame(body, style="Card.TFrame")
        form.pack(fill="both", expand=True)
        form.grid_columnconfigure(0, minsize=96)

        first_entry: Any = None
        for row, spec in enumerate(self._fields):
            key = str(spec["key"])
            kind = str(spec.get("kind", "entry"))
            label = str(spec.get("label", key))
            ttk.Label(
                form,
                text=label + (" *" if spec.get("required") else ""),
                style="FieldLabel.TLabel",
            ).grid(row=row, column=0, sticky="nw", padx=(0, 12), pady=(6, 6))
            default = str(spec.get("default", ""))
            width_px = int(spec.get("width", 30))
            if kind == "text":
                widget = tk.Text(
                    form,
                    height=int(spec.get("height", 3)),
                    width=width_px,
                    wrap="word",
                    font=(str(spec.get("font_family", "Malgun Gothic")), 10),
                    background="#FFFFFF",
                    foreground=INK,
                    relief="flat",
                    highlightthickness=1,
                    highlightbackground=LINE,
                    highlightcolor=ACCENT,
                    padx=8,
                    pady=6,
                )
                widget.insert("1.0", default)
                self._texts[key] = widget
            elif kind in ("combo", "select"):
                var = tk.StringVar(value=default)
                widget = ttk.Combobox(
                    form,
                    textvariable=var,
                    values=[str(v) for v in spec.get("values", [])],
                    state="readonly" if spec.get("readonly", True) else "normal",
                    width=width_px,
                )
                self._vars[key] = var
                if first_entry is None:
                    first_entry = widget
            else:
                var = tk.StringVar(value=default)
                widget = ttk.Entry(form, textvariable=var, width=width_px)
                self._vars[key] = var
                if first_entry is None:
                    first_entry = widget

            widget.grid(row=row, column=1, sticky="w", pady=(6, 6))
            hint = str(spec.get("hint", ""))
            if hint:
                ttk.Label(
                    form, text=hint, style="Hint.TLabel", justify="left", wraplength=180
                ).grid(row=row, column=2, sticky="w", padx=(10, 0))

        buttons = ttk.Frame(body, style="Card.TFrame")
        buttons.pack(fill="x", pady=(16, 0))
        ttk.Button(buttons, text="취소", command=self._cancel, style="Ghost.TButton").pack(
            side="right"
        )
        ttk.Button(buttons, text=ok_text, command=self._ok, style="Primary.TButton").pack(
            side="right", padx=(0, 8)
        )

        self.protocol("WM_DELETE_WINDOW", self._cancel)
        self.bind("<Escape>", lambda _event: self._cancel())
        self._center(master, width)
        if first_entry is not None:
            first_entry.focus_set()
        self.grab_set()

    # --- 내부 -------------------------------------------------------------

    def _center(self, master: Any, width: int) -> None:
        self.update_idletasks()
        try:
            height = max(self.winfo_reqheight(), 200)
            x = master.winfo_rootx() + max(0, (master.winfo_width() - width) // 2)
            y = master.winfo_rooty() + max(0, (master.winfo_height() - height) // 3)
            self.geometry(f"{width}x{height}+{x}+{y}")
        except Exception:
            self.geometry(f"{width}x400")

    def _collect(self) -> dict[str, str]:
        data: dict[str, str] = {}
        for key, var in self._vars.items():
            data[key] = str(var.get()).strip()
        for key, widget in self._texts.items():
            data[key] = widget.get("1.0", "end-1c").strip()
        return data

    def _ok(self) -> None:
        data = self._collect()
        missing = [
            str(spec.get("label", spec["key"]))
            for spec in self._fields
            if spec.get("required") and not data.get(str(spec["key"]))
        ]
        if missing:
            messagebox.showwarning(
                "확인", "다음 항목을 입력해 주세요: " + ", ".join(missing), parent=self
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
        ok_text: str = "저장",
        width: int = 520,
    ) -> dict[str, str] | None:
        dialog = cls(master, title, fields, intro=intro, ok_text=ok_text, width=width)
        master.wait_window(dialog)
        return dialog.result


# --- 메인 앱 -----------------------------------------------------------------


class TeamManagerApp(_AppBase):
    """팀원 관리 데스크톱 앱의 메인 윈도우."""

    def __init__(self, store: EmployeeStore | None = None, auto_prompt: bool = True) -> None:
        if not TK_AVAILABLE:  # pragma: no cover - tkinter 없는 환경
            raise RuntimeError(f"이 환경에는 tkinter가 없습니다: {TK_IMPORT_ERROR}")
        super().__init__()
        self.store = store if store is not None else EmployeeStore(DEFAULT_DATA_PATH)
        self.store.load()
        self.current_id: str | None = None
        self._suspend_select = False
        self._status_job: str | None = None
        self._basic_vars: dict[str, Any] = {}
        self._basic_widgets: dict[str, Any] = {}
        self._basic_texts: dict[str, Any] = {}
        self._chip_values: dict[str, Any] = {}
        self.search_var = tk.StringVar()
        self.part_var = tk.StringVar(value=PART_ALL)

        self._setup_fonts()
        self._setup_style()
        self._build_window()
        self._build_sidebar()
        self._build_main()
        self._bind_keys()
        self.refresh_all(select_first=True)

        if auto_prompt:
            self.after(120, self._first_run_prompt)

    # --- 초기 설정 --------------------------------------------------------

    def _setup_fonts(self) -> None:
        available = set(tkfont.families(self))
        chosen = "TkDefaultFont"
        for name in (
            "Malgun Gothic",
            "맑은 고딕",
            "Segoe UI",
            "Apple SD Gothic Neo",
            "Noto Sans CJK KR",
            "NanumGothic",
            "DejaVu Sans",
        ):
            if name in available:
                chosen = name
                break
        self.family = chosen
        self.font_title = (chosen, 17, "bold")
        self.font_h1 = (chosen, 16, "bold")
        self.font_h2 = (chosen, 12, "bold")
        self.font_body = (chosen, 10)
        self.font_small = (chosen, 9)
        self.font_tiny = (chosen, 8)

    def _setup_style(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:  # pragma: no cover
            pass

        family = self.family
        style.configure(".", font=self.font_body)
        style.configure("TFrame", background=SLATE)
        style.configure("TLabel", background=SLATE, foreground=INK)

        style.configure("Card.TFrame", background=CARD)
        style.configure("Card.TLabel", background=CARD, foreground=INK)
        style.configure("H1.TLabel", background=CARD, foreground=NAVY, font=self.font_h1)
        style.configure("H2.TLabel", background=CARD, foreground=NAVY, font=self.font_h2)
        style.configure("MutedOnCard.TLabel", background=CARD, foreground=MUTED, font=self.font_small)
        style.configure("FieldLabel.TLabel", background=CARD, foreground="#41546F", font=self.font_small)
        style.configure("Hint.TLabel", background=CARD, foreground=MUTED, font=self.font_tiny)
        style.configure("Section.TLabel", background=CARD, foreground=NAVY, font=self.font_h2)
        style.configure("Status.TLabel", background=SLATE, foreground=MUTED, font=self.font_tiny)

        style.configure("Chip.TFrame", background="#EEF3FA")
        style.configure("ChipValue.TLabel", background="#EEF3FA", foreground=NAVY, font=(family, 13, "bold"))
        style.configure("ChipLabel.TLabel", background="#EEF3FA", foreground=MUTED, font=self.font_tiny)

        style.configure("Sidebar.TFrame", background=NAVY)
        style.configure("Sidebar.TLabel", background=NAVY, foreground="#E9EFF8")
        style.configure("SidebarTitle.TLabel", background=NAVY, foreground="#FFFFFF", font=self.font_title)
        style.configure("SidebarHint.TLabel", background=NAVY, foreground="#9DB1CC", font=self.font_small)
        style.configure("SidebarCount.TLabel", background=NAVY, foreground="#C7D5E8", font=self.font_tiny)

        style.configure(
            "Side.TButton",
            background=NAVY_SOFT,
            foreground="#FFFFFF",
            bordercolor=NAVY_SOFT,
            focuscolor=NAVY_SOFT,
            padding=(12, 9),
            relief="flat",
            font=self.font_body,
        )
        style.map(
            "Side.TButton",
            background=[("active", "#3E668F"), ("pressed", NAVY_MID), ("disabled", "#31465F")],
            foreground=[("disabled", "#8FA2B8")],
        )
        style.configure(
            "SidePrimary.TButton",
            background=ACCENT,
            foreground="#FFFFFF",
            bordercolor=ACCENT,
            focuscolor=ACCENT,
            padding=(12, 10),
            relief="flat",
            font=(family, 10, "bold"),
        )
        style.map(
            "SidePrimary.TButton",
            background=[("active", "#4A84FF"), ("pressed", "#245BD0"), ("disabled", "#43607F")],
        )
        style.configure(
            "Primary.TButton",
            background=NAVY,
            foreground="#FFFFFF",
            bordercolor=NAVY,
            focuscolor=NAVY,
            padding=(16, 8),
            relief="flat",
            font=(family, 10, "bold"),
        )
        style.map(
            "Primary.TButton",
            background=[("active", NAVY_MID), ("pressed", NAVY_DEEP), ("disabled", "#9AA7B8")],
            foreground=[("disabled", "#E7ECF3")],
        )
        style.configure(
            "Ghost.TButton",
            background="#EDF1F7",
            foreground="#33445C",
            bordercolor=LINE,
            focuscolor="#EDF1F7",
            padding=(14, 8),
            relief="flat",
            font=self.font_body,
        )
        style.map("Ghost.TButton", background=[("active", "#E1E8F2"), ("pressed", "#D6DFEC")])
        style.configure(
            "Soft.TButton",
            background="#EEF3FA",
            foreground=NAVY,
            bordercolor=LINE,
            focuscolor="#EEF3FA",
            padding=(12, 7),
            relief="flat",
            font=self.font_small,
        )
        style.map("Soft.TButton", background=[("active", "#E0E9F6"), ("pressed", "#D3DEEC")])
        style.configure(
            "Danger.TButton",
            background="#FBEEED",
            foreground=DANGER,
            bordercolor="#F3D3D1",
            focuscolor="#FBEEED",
            padding=(12, 7),
            relief="flat",
            font=self.font_small,
        )
        style.map("Danger.TButton", background=[("active", "#F6DDDB")])

        style.configure(
            "Treeview",
            background=CARD,
            fieldbackground=CARD,
            foreground=INK,
            borderwidth=0,
            rowheight=28,
            font=self.font_body,
        )
        style.configure(
            "Treeview.Heading",
            background="#E9EEF6",
            foreground="#33445C",
            font=(family, 9, "bold"),
            relief="flat",
            padding=(6, 7),
        )
        style.map(
            "Treeview",
            background=[("selected", "#D9E6F8")],
            foreground=[("selected", NAVY)],
        )

        style.configure(
            "Side.Treeview",
            background=NAVY_MID,
            fieldbackground=NAVY_MID,
            foreground="#EAF0F8",
            borderwidth=0,
            rowheight=30,
            font=self.font_body,
        )
        style.configure(
            "Side.Treeview.Heading",
            background=NAVY_MID,
            foreground="#9DB1CC",
            font=(family, 8, "bold"),
            relief="flat",
            padding=(4, 5),
        )
        style.map(
            "Side.Treeview",
            background=[("selected", ACCENT)],
            foreground=[("selected", "#FFFFFF")],
        )

        style.configure("TNotebook", background=SLATE, borderwidth=0, tabmargins=(0, 4, 0, 0))
        style.configure(
            "TNotebook.Tab",
            background="#E4EAF3",
            foreground="#41546F",
            padding=(18, 9),
            font=(family, 9, "bold"),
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
            font=(family, 10, "bold"),
        )

    def _build_window(self) -> None:
        self.title(f"팀원 관리 — {TEAM_NAME}")
        self.geometry("1300x900")
        self.minsize(1120, 720)
        self.configure(background=SLATE)
        self.grid_columnconfigure(0, weight=0)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

    # --- 사이드바 ---------------------------------------------------------

    def _build_sidebar(self) -> None:
        side = ttk.Frame(self, style="Sidebar.TFrame", width=338)
        side.grid(row=0, column=0, sticky="nsew")
        side.grid_propagate(False)
        self.sidebar = side

        head = ttk.Frame(side, style="Sidebar.TFrame", padding=(20, 20, 20, 12))
        head.pack(fill="x")
        ttk.Label(head, text="팀원 관리", style="SidebarTitle.TLabel").pack(anchor="w")
        ttk.Label(
            head,
            text=f"{TEAM_NAME} · 관리자 {MANAGER}",
            style="SidebarHint.TLabel",
        ).pack(anchor="w", pady=(4, 0))

        filters = ttk.Frame(side, style="Sidebar.TFrame", padding=(18, 6, 18, 6))
        filters.pack(fill="x")
        ttk.Label(filters, text="파트", style="SidebarHint.TLabel").pack(anchor="w")
        self.part_box = ttk.Combobox(
            filters,
            textvariable=self.part_var,
            values=[PART_ALL],
            state="readonly",
            font=self.font_body,
        )
        self.part_box.pack(fill="x", pady=(3, 10))
        self.part_box.bind("<<ComboboxSelected>>", lambda _event: self.refresh_sidebar())

        ttk.Label(filters, text="검색 (이름 · 사번 · 업무)", style="SidebarHint.TLabel").pack(anchor="w")
        self.search_entry = ttk.Entry(filters, textvariable=self.search_var, font=self.font_body)
        self.search_entry.pack(fill="x", pady=(3, 2))

        buttons = ttk.Frame(side, style="Sidebar.TFrame", padding=(18, 8, 18, 10))
        buttons.pack(side="bottom", fill="x")
        for label, command, style_name in (
            ("+  팀원 추가", self.add_employee, "SidePrimary.TButton"),
            ("엑셀 문서 만들기", self.export_excel, "Side.TButton"),
            ("HTML 카드 만들기", self.export_cards_html, "Side.TButton"),
            ("예시 데이터 불러오기", self.load_sample_data, "Side.TButton"),
        ):
            ttk.Button(buttons, text=label, command=command, style=style_name).pack(
                fill="x", pady=3
            )

        self.count_label = ttk.Label(side, text="", style="SidebarCount.TLabel")
        self.count_label.pack(side="bottom", fill="x", padx=20, pady=(0, 10))

        list_area = ttk.Frame(side, style="Sidebar.TFrame", padding=(14, 2, 14, 4))
        list_area.pack(fill="both", expand=True)
        self.employee_tree = ttk.Treeview(
            list_area,
            columns=("name", "meta", "kpi"),
            show="headings",
            style="Side.Treeview",
            selectmode="browse",
            height=14,
        )
        self.employee_tree.heading("name", text="팀원", anchor="w")
        self.employee_tree.heading("meta", text="파트 · 직급", anchor="w")
        self.employee_tree.heading("kpi", text="KPI", anchor="e")
        self.employee_tree.column("name", width=82, anchor="w", stretch=False)
        self.employee_tree.column("meta", width=142, anchor="w", stretch=True)
        self.employee_tree.column("kpi", width=52, anchor="e", stretch=False)
        scroll = ttk.Scrollbar(list_area, orient="vertical", command=self.employee_tree.yview)
        self.employee_tree.configure(yscrollcommand=scroll.set)
        self.employee_tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.employee_tree.bind("<<TreeviewSelect>>", self._on_select_employee)

        self.search_var.trace_add("write", lambda *_args: self.refresh_sidebar())

    # --- 메인 패널 ---------------------------------------------------------

    def _build_main(self) -> None:
        main = ttk.Frame(self, style="TFrame")
        main.grid(row=0, column=1, sticky="nsew")
        main.grid_columnconfigure(0, weight=1)
        main.grid_rowconfigure(1, weight=1)
        self.main = main

        header = ttk.Frame(main, style="Card.TFrame", padding=(22, 13, 22, 12))
        header.grid(row=0, column=0, sticky="ew", padx=(18, 18), pady=(16, 10))
        header.grid_columnconfigure(0, weight=1)
        self.name_label = ttk.Label(header, text="팀원을 선택해 주세요", style="H1.TLabel")
        self.name_label.grid(row=0, column=0, sticky="w")
        self.meta_label = ttk.Label(header, text="", style="MutedOnCard.TLabel")
        self.meta_label.grid(row=1, column=0, sticky="w", pady=(3, 0))

        chips = ttk.Frame(header, style="Card.TFrame")
        chips.grid(row=0, column=1, rowspan=2, sticky="e")
        for index, (key, caption) in enumerate(
            (
                ("kpi", "KPI 달성률"),
                ("ononone", "최근 1on1"),
                ("action", "미완료 Action"),
                ("leave", "연차 잔여"),
            )
        ):
            chip = ttk.Frame(chips, style="Chip.TFrame", padding=(14, 7))
            chip.grid(row=0, column=index, padx=(8, 0))
            value = ttk.Label(chip, text="—", style="ChipValue.TLabel")
            value.pack(anchor="center")
            ttk.Label(chip, text=caption, style="ChipLabel.TLabel").pack(anchor="center")
            self._chip_values[key] = value

        self.notebook = ttk.Notebook(main)
        self.notebook.grid(row=1, column=0, sticky="nsew", padx=(18, 18), pady=(0, 6))

        self.empty = ttk.Frame(main, style="Card.TFrame", padding=(40, 40))
        self.empty.grid(row=1, column=0, sticky="nsew", padx=(18, 18), pady=(0, 6))
        self.empty.grid_remove()
        ttk.Label(self.empty, text="등록된 팀원이 없습니다", style="H1.TLabel").pack(pady=(30, 6))
        ttk.Label(
            self.empty,
            text="예시 팀원 3명을 불러와서 화면을 먼저 둘러보거나,\n아래 버튼으로 실제 팀원을 추가하세요. (예시는 모두 가상 인물입니다)",
            style="MutedOnCard.TLabel",
            justify="center",
        ).pack(pady=(0, 20))
        row = ttk.Frame(self.empty, style="Card.TFrame")
        row.pack()
        ttk.Button(
            row, text="예시 데이터 3명 불러오기", command=self.load_sample_data, style="Primary.TButton"
        ).pack(side="left", padx=6)
        ttk.Button(
            row, text="+  팀원 추가", command=self.add_employee, style="Ghost.TButton"
        ).pack(side="left", padx=6)

        status_row = ttk.Frame(main, style="TFrame")
        status_row.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 10))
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
            padx=8,
            pady=6,
            spacing1=2,
            spacing3=2,
            undo=True,
        )

    @staticmethod
    def _set_text(widget: Any, value: str) -> None:
        widget.delete("1.0", "end")
        if value:
            widget.insert("1.0", value)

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
            tree.column(key, width=width, anchor=anchor, stretch=(key not in ("kind", "date")))
        return tree

    def _table_with_scroll(self, master: Any, tree: Any) -> None:
        scroll = ttk.Scrollbar(master, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

    # --- 탭 ① 기본정보 & R&R ----------------------------------------------

    def _build_tab_basic(self) -> None:
        page = ttk.Frame(self.notebook, style="Card.TFrame", padding=(18, 14))
        page.grid_columnconfigure(0, weight=1)
        page.grid_rowconfigure(0, weight=1)
        self.notebook.add(page, text=TAB_TITLES[0])
        self.tabs["basic"] = page

        area = ScrollArea(page, background=CARD)
        area.grid(row=0, column=0, sticky="nsew")
        body = area.inner
        body.grid_columnconfigure(0, weight=1)

        info = ttk.LabelFrame(
            body, text=" 인적사항  (날짜는 2026-12-11 형식으로 적으면 근속·나이가 자동 계산) ",
            padding=(13, 8),
        )
        info.grid(row=0, column=0, sticky="ew")
        info.grid_columnconfigure(1, weight=1)
        info.grid_columnconfigure(3, weight=1)
        info.grid_columnconfigure(5, weight=1)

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
            ttk.Label(info, text=label, style="FieldLabel.TLabel").grid(
                row=row, column=column * 2, sticky="w", padx=(0, 8), pady=2
            )
            var = tk.StringVar()
            self._basic_vars[key] = var
            if kind == "combo":
                values = EMPLOYMENT_TYPES if key == "employment_type" else part_choices(self.store)
                widget = ttk.Combobox(
                    info,
                    textvariable=var,
                    values=list(values),
                    state="readonly",
                    font=self.font_body,
                    width=18,
                )
            elif kind == "combo_free":
                widget = ttk.Combobox(
                    info,
                    textvariable=var,
                    values=list(POSITIONS),
                    state="normal",
                    font=self.font_body,
                    width=18,
                )
            else:
                widget = ttk.Entry(info, textvariable=var, font=self.font_body, width=20)
            widget.grid(row=row, column=column * 2 + 1, sticky="ew", padx=(0, 20), pady=2)
            self._basic_widgets[key] = widget

        roles = ttk.LabelFrame(body, text=" 담당 업무 (주담당 · 백업) ", padding=(13, 8))
        roles.grid(row=1, column=0, sticky="ew", pady=(10, 0))
        roles.grid_columnconfigure(0, weight=1)
        role_bar = ttk.Frame(roles, style="Card.TFrame")
        role_bar.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        ttk.Label(role_bar, text="업무 공백을 막으려면 백업 담당까지 적어 두세요.", style="Hint.TLabel").pack(
            side="left"
        )
        ttk.Button(
            role_bar, text="+ 업무 추가", command=self.add_role, style="Soft.TButton"
        ).pack(side="right")
        ttk.Button(
            role_bar, text="선택 삭제", command=self.remove_role, style="Danger.TButton"
        ).pack(side="right", padx=(0, 6))

        role_holder = ttk.Frame(roles, style="Card.TFrame")
        role_holder.grid(row=1, column=0, sticky="nsew")
        self.role_tree = self._make_table(
            role_holder,
            (
                ("kind", "구분", 70, "w"),
                ("area", "업무 영역", 160, "w"),
                ("detail", "내용", 420, "w"),
                ("backup", "대체 대상", 150, "w"),
            ),
            height=4,
        )
        self._table_with_scroll(role_holder, self.role_tree)

        tendency = ttk.LabelFrame(body, text=" 업무 성향 · 동기부여 포인트 ", padding=(13, 8))
        tendency.grid(row=2, column=0, sticky="ew", pady=(10, 0))
        labels = (
            ("strengths", "강점"),
            ("preferred_style", "선호하는 지시·업무 방식"),
            ("motivation", "동기부여 포인트"),
            ("other_notes", "기타 메모"),
        )
        for column, (key, label) in enumerate(labels):
            tendency.grid_columnconfigure(column, weight=1, uniform="tendency")
            box = ttk.Frame(tendency, style="Card.TFrame")
            box.grid(row=0, column=column, sticky="nsew", padx=(0, 10) if column < 3 else (0, 0))
            ttk.Label(box, text=label, style="FieldLabel.TLabel").pack(anchor="w")
            text = self._make_text(box, height=4, width=22)
            text.pack(fill="x", pady=(3, 0))
            self._basic_texts[key] = text

        bar = ttk.Frame(page, style="Card.TFrame")
        bar.grid(row=1, column=0, sticky="ew", pady=(10, 0))
        ttk.Button(bar, text="저장", command=self.save_basic, style="Primary.TButton").pack(side="left")
        ttk.Button(bar, text="되돌리기", command=self._revert_basic, style="Ghost.TButton").pack(
            side="left", padx=(8, 0)
        )
        self.basic_note = ttk.Label(bar, text="", style="Hint.TLabel")
        self.basic_note.pack(side="left", padx=(12, 0))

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
            var.set(values.get(key, ""))
        part_widget = self._basic_widgets.get("part")
        if part_widget is not None:
            part_widget.configure(values=part_choices(self.store))
        self._set_text(self._basic_texts["strengths"], emp.strengths)
        self._set_text(self._basic_texts["preferred_style"], emp.preferred_style)
        self._set_text(self._basic_texts["motivation"], emp.motivation)
        self._set_text(self._basic_texts["other_notes"], emp.other_notes)
        self._load_roles(emp)
        self.basic_note.configure(text="")

    def _load_roles(self, emp: Employee) -> None:
        self.role_tree.delete(*self.role_tree.get_children())
        for index, row in enumerate(role_rows(emp)):
            tag = "main" if row[0] == "주담당" else "backup"
            self.role_tree.insert("", "end", iid=str(index), values=row, tags=_tags(tag))
        self.role_tree.tag_configure("main", foreground=NAVY)
        self.role_tree.tag_configure("backup", foreground=MUTED)

    def save_basic(self) -> None:
        emp = self._current_employee()
        if emp is None:
            return
        payload: dict[str, Any] = {key: var.get().strip() for key, var in self._basic_vars.items()}
        for key, widget in self._basic_texts.items():
            payload[key] = self._get_text(widget)
        if not payload.get("emp_id") or not payload.get("name"):
            messagebox.showwarning("확인", "사번과 이름은 비울 수 없습니다.", parent=self)
            return
        try:
            updated = self.store.update(emp.emp_id, **payload)
        except DuplicateEmployee as error:
            messagebox.showerror("사번 중복", str(error), parent=self)
            return
        except ValueError as error:
            messagebox.showerror("저장 실패", str(error), parent=self)
            return
        self.current_id = updated.emp_id
        self.refresh_all()
        self.basic_note.configure(text="✓ 저장했습니다")
        self._flash_status("기본정보를 저장했습니다.")

    def _revert_basic(self) -> None:
        emp = self._current_employee()
        if emp is None:
            return
        self._load_basic(emp)
        self.basic_note.configure(text="되돌렸습니다")

    def add_role(self) -> None:
        emp = self._current_employee()
        if emp is None:
            return
        data = FieldDialog.show(
            self,
            "담당 업무 추가",
            [
                {"key": "kind", "label": "구분", "kind": "combo", "values": list(ROLE_KINDS),
                 "default": "주담당"},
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
        self._flash_status("담당 업무를 추가했습니다.")

    def remove_role(self) -> None:
        emp = self._current_employee()
        if emp is None:
            return
        selection = self.role_tree.selection()
        if not selection:
            messagebox.showinfo("안내", "삭제할 업무를 먼저 선택해 주세요.", parent=self)
            return
        index = int(selection[0])
        if not 0 <= index < len(emp.roles):
            return
        role = emp.roles[index]
        if not messagebox.askyesno("삭제", f"'{role.area}' 업무를 삭제할까요?", parent=self):
            return
        emp.roles.pop(index)
        self.store.save()
        self.refresh_all()
        self._flash_status("담당 업무를 삭제했습니다.")

    # --- 탭 ② KPI & 성과 ---------------------------------------------------

    def _build_tab_kpi(self) -> None:
        page = ttk.Frame(self.notebook, style="Card.TFrame", padding=(18, 14))
        page.grid_columnconfigure(0, weight=1)
        page.grid_rowconfigure(1, weight=1)
        self.notebook.add(page, text=TAB_TITLES[1])
        self.tabs["kpi"] = page

        top = ttk.Frame(page, style="Card.TFrame")
        top.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        top.grid_columnconfigure(0, weight=1)
        self.kpi_summary_label = ttk.Label(top, text="", style="H2.TLabel")
        self.kpi_summary_label.grid(row=0, column=0, sticky="w")
        ttk.Button(top, text="+ KPI 추가", command=self.add_kpi, style="Primary.TButton").grid(
            row=0, column=1, padx=(8, 0)
        )
        ttk.Button(
            top, text="실적 업데이트", command=self.update_kpi, style="Ghost.TButton"
        ).grid(row=0, column=2, padx=(8, 0))
        ttk.Button(top, text="선택 삭제", command=self.remove_kpi, style="Danger.TButton").grid(
            row=0, column=3, padx=(8, 0)
        )

        holder = ttk.Frame(page, style="Card.TFrame")
        holder.grid(row=1, column=0, sticky="nsew")
        self.kpi_tree = self._make_table(
            holder,
            (
                ("name", "KPI", 260, "w"),
                ("weight", "가중치", 80, "center"),
                ("target", "목표", 130, "center"),
                ("actual", "실적", 130, "center"),
                ("ach", "달성률", 110, "center"),
                ("grade", "등급", 70, "center"),
            ),
            height=9,
        )
        self._table_with_scroll(holder, self.kpi_tree)
        self.kpi_tree.bind("<<TreeviewSelect>>", lambda _event: self._show_kpi_detail())
        self.kpi_tree.tag_configure("good", foreground=OK)
        self.kpi_tree.tag_configure("danger", foreground=DANGER)
        self.kpi_tree.tag_configure("warn", foreground=WARN)

        detail = ttk.Frame(page, style="Card.TFrame")
        detail.grid(row=2, column=0, sticky="ew", pady=(8, 0))
        detail.grid_columnconfigure(0, weight=1)
        ttk.Label(detail, text="선택한 KPI의 기간 · 피드백", style="FieldLabel.TLabel").grid(
            row=0, column=0, sticky="w"
        )
        self.kpi_detail = ttk.Label(
            detail, text="KPI를 선택하면 기간과 피드백이 보입니다.", style="MutedOnCard.TLabel",
            justify="left", wraplength=900,
        )
        self.kpi_detail.grid(row=1, column=0, sticky="w", pady=(2, 0))

    def _load_kpi(self, emp: Employee) -> None:
        self.kpi_tree.delete(*self.kpi_tree.get_children())
        for index, row in enumerate(kpi_rows(emp)):
            achievement = emp.kpis[index].achievement
            tag = ""
            if achievement is not None:
                tag = "good" if achievement >= 100 else ("danger" if achievement < 80 else "warn")
            self.kpi_tree.insert("", "end", iid=str(index), values=row, tags=_tags(tag))
        summary = kpi_summary(emp)
        self.kpi_summary_label.configure(
            text=(
                f"가중 평균 달성률 {summary['score_text']}   ·   "
                f"KPI {summary['count']}건   ·   가중치 합 {summary['weight_sum']:g}%"
            )
        )
        self.kpi_detail.configure(text="KPI를 선택하면 기간과 피드백이 보입니다.")

    def _show_kpi_detail(self) -> None:
        emp = self._current_employee()
        selection = self.kpi_tree.selection()
        if emp is None or not selection:
            return
        index = int(selection[0])
        if not 0 <= index < len(emp.kpis):
            return
        kpi = emp.kpis[index]
        parts = [f"기간 {kpi.period or '—'}"]
        if kpi.achievement is not None:
            parts.append(f"달성률 {kpi.achievement:.1f}%")
        if kpi.target_value is not None:
            parts.append(f"목표 {kpi.target_value:g}{kpi.unit}")
        if kpi.actual_value is not None:
            parts.append(f"실적 {kpi.actual_value:g}{kpi.unit}")
        parts.append("피드백: " + (kpi.feedback or "—"))
        self.kpi_detail.configure(text="   ·   ".join(parts))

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
                {"key": "weight", "label": "가중치(%)", "kind": "number", "default": "0"},
                {"key": "target", "label": "목표", "kind": "entry", "hint": "예: 95% 이상"},
                {"key": "target_value", "label": "목표 숫자", "kind": "number", "hint": "달성률 자동 계산용"},
                {"key": "actual_value", "label": "실적 숫자", "kind": "number"},
                {"key": "unit", "label": "단위", "kind": "entry", "default": "%"},
                {"key": "period", "label": "평가 기간", "kind": "entry", "default": str(date.today().year) + " 하반기"},
                {"key": "grade", "label": "등급", "kind": "combo", "values": list(GRADE_CHOICES),
                 "default": ""},
                {"key": "feedback", "label": "피드백", "kind": "text", "height": 3},
            ],
            intro="목표 숫자와 실적 숫자를 넣으면 달성률이 자동으로 계산됩니다.",
            width=540,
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
        )
        self.store.add_kpi(emp.emp_id, kpi)
        self.refresh_all()
        self._flash_status("KPI를 추가했습니다.")

    def update_kpi(self) -> None:
        emp = self._current_employee()
        if emp is None:
            return
        selection = self.kpi_tree.selection()
        if not selection:
            messagebox.showinfo("안내", "실적을 바꿀 KPI를 먼저 선택해 주세요.", parent=self)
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
                {"key": "target_value", "label": "목표 숫자", "kind": "number",
                 "default": number_text(kpi.target_value, "", "")},
                {"key": "actual_value", "label": "실적 숫자", "kind": "number",
                 "default": number_text(kpi.actual_value, "", "")},
                {"key": "achievement_pct", "label": "달성률 직접 입력", "kind": "number",
                 "default": number_text(kpi.achievement_pct, "", ""),
                 "hint": "낮을수록 좋은 지표는 여기에 입력"},
                {"key": "grade", "label": "등급", "kind": "combo",
                 "values": list(GRADE_CHOICES), "default": kpi.grade},
                {"key": "feedback", "label": "피드백", "kind": "text", "height": 4,
                 "default": kpi.feedback},
            ],
            intro=f"{emp.name} · {kpi.period or '기간 미지정'}",
            width=520,
        )
        if not data:
            return
        payload = kpi.to_dict()
        payload.update(
            {
                "name": data.get("name", kpi.name),
                "target_value": to_number(data.get("target_value")),
                "actual_value": to_number(data.get("actual_value")),
                "achievement_pct": to_number(data.get("achievement_pct")),
                "grade": data.get("grade", ""),
                "feedback": data.get("feedback", ""),
            }
        )
        emp.kpis[index] = KPIItem.from_dict(payload)
        self.store.save()
        self.refresh_all()
        self._flash_status("KPI 실적을 업데이트했습니다.")

    def remove_kpi(self) -> None:
        emp = self._current_employee()
        if emp is None:
            return
        selection = self.kpi_tree.selection()
        if not selection:
            messagebox.showinfo("안내", "삭제할 KPI를 먼저 선택해 주세요.", parent=self)
            return
        index = int(selection[0])
        if not 0 <= index < len(emp.kpis):
            return
        if not messagebox.askyesno("삭제", f"'{emp.kpis[index].name}' KPI를 삭제할까요?", parent=self):
            return
        emp.kpis.pop(index)
        self.store.save()
        self.refresh_all()
        self._flash_status("KPI를 삭제했습니다.")

    # --- 탭 ③ 1on1 --------------------------------------------------------

    def _build_tab_one_on_one(self) -> None:
        page = ttk.Frame(self.notebook, style="Card.TFrame", padding=(18, 14))
        page.grid_columnconfigure(0, weight=0)
        page.grid_columnconfigure(1, weight=1)
        page.grid_rowconfigure(1, weight=1)
        self.notebook.add(page, text=TAB_TITLES[2])
        self.tabs["one_on_one"] = page

        top = ttk.Frame(page, style="Card.TFrame")
        top.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        top.grid_columnconfigure(0, weight=1)
        self.ononeone_summary_label = ttk.Label(top, text="", style="H2.TLabel")
        self.ononeone_summary_label.grid(row=0, column=0, sticky="w")
        ttk.Button(
            top, text="+ 1on1 기록 추가", command=self.add_one_on_one, style="Primary.TButton"
        ).grid(row=0, column=1, padx=(8, 0))
        ttk.Button(top, text="선택 삭제", command=self.remove_one_on_one, style="Danger.TButton").grid(
            row=0, column=2, padx=(8, 0)
        )

        left = ttk.Frame(page, style="Card.TFrame")
        left.grid(row=1, column=0, sticky="nsew", padx=(0, 14))
        left.grid_rowconfigure(0, weight=1)
        left.grid_columnconfigure(0, weight=1)
        self.ononeone_tree = self._make_table(
            left,
            (
                ("date", "면담일", 96, "w"),
                ("kind", "유형", 96, "w"),
                ("topic", "주제", 190, "w"),
            ),
            height=12,
        )
        self._table_with_scroll(left, self.ononeone_tree)
        self.ononeone_tree.bind("<<TreeviewSelect>>", lambda _event: self._show_one_on_one())

        right = ttk.Frame(page, style="Card.TFrame")
        right.grid(row=1, column=1, sticky="nsew")
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(3, weight=1)

        self.ononeone_title = ttk.Label(right, text="면담을 선택해 주세요", style="H2.TLabel")
        self.ononeone_title.grid(row=0, column=0, sticky="w")
        self.ononeone_meta = ttk.Label(right, text="", style="MutedOnCard.TLabel")
        self.ononeone_meta.grid(row=1, column=0, sticky="w", pady=(2, 8))

        body = ttk.Frame(right, style="Card.TFrame")
        body.grid(row=2, column=0, sticky="nsew")
        body.grid_columnconfigure(0, weight=1)
        body.grid_rowconfigure(0, weight=1)
        body.grid_rowconfigure(1, weight=1)

        concerns_box = ttk.Frame(body, style="Card.TFrame")
        concerns_box.grid(row=0, column=0, sticky="nsew", pady=(0, 8))
        ttk.Label(concerns_box, text="팀원 고민 · 의견", style="FieldLabel.TLabel").pack(anchor="w")
        self.ononeone_concerns = self._make_text(concerns_box, height=4, width=52)
        self.ononeone_concerns.pack(fill="both", expand=True, pady=(3, 0))
        self.ononeone_concerns.configure(state="disabled")

        advice_box = ttk.Frame(body, style="Card.TFrame")
        advice_box.grid(row=1, column=0, sticky="nsew")
        ttk.Label(advice_box, text="팀장 조언 · 합의 사항", style="FieldLabel.TLabel").pack(anchor="w")
        self.ononeone_advice = self._make_text(advice_box, height=4, width=52)
        self.ononeone_advice.pack(fill="both", expand=True, pady=(3, 0))
        self.ononeone_advice.configure(state="disabled")

        actions_box = ttk.Frame(right, style="Card.TFrame")
        actions_box.grid(row=3, column=0, sticky="nsew", pady=(10, 0))
        actions_box.grid_columnconfigure(0, weight=1)
        ttk.Label(actions_box, text="Action Items", style="FieldLabel.TLabel").grid(
            row=0, column=0, sticky="w", pady=(0, 4)
        )
        holder = ttk.Frame(actions_box, style="Card.TFrame")
        holder.grid(row=1, column=0, sticky="nsew")
        self.action_tree = self._make_table(
            holder,
            (
                ("text", "할 일", 300, "w"),
                ("due", "기한", 96, "center"),
                ("status", "상태", 66, "center"),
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
            self.ononeone_summary_label.configure(text="아직 1on1 기록이 없습니다")
        else:
            self.ononeone_summary_label.configure(
                text=(
                    f"최근 면담 {latest.date} ({one_on_one_gap_text(emp)})   ·   "
                    f"총 {len(emp.one_on_ones)}회   ·   미완료 Action {len(emp.open_actions)}건"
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
            self.ononeone_title.configure(text="면담을 선택해 주세요")
            self.ononeone_meta.configure(text="")
            self._set_readonly_text(self.ononeone_concerns, "")
            self._set_readonly_text(self.ononeone_advice, "")
            return
        index = int(selection[0])
        if not 0 <= index < len(emp.one_on_ones):
            return
        log = emp.one_on_ones[index]
        self.ononeone_title.configure(text=log.topic or log.kind or "1on1")
        meta = [log.date or "날짜 없음", log.kind]
        if log.manager:
            meta.append(f"진행 {log.manager}")
        open_count = len(log.open_actions)
        meta.append(f"미완료 Action {open_count}건")
        self.ononeone_meta.configure(text="   ·   ".join(part for part in meta if part))
        self._set_readonly_text(self.ononeone_concerns, log.concerns or "—")
        self._set_readonly_text(self.ononeone_advice, log.advice or "—")
        for action_index, item in enumerate(log.action_items):
            tag = "overdue" if item.is_overdue() else ("done" if item.status == "완료" else "")
            self.action_tree.insert(
                "",
                "end",
                iid=str(action_index),
                values=(item.text, item.due or "—", item.status),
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
                 "values": list(ONEOONE_KINDS), "default": ONEOONE_KINDS[0]},
                {"key": "topic", "label": "주제", "kind": "entry", "hint": "예: 연말 물량과 컨디션"},
                {"key": "concerns", "label": "팀원 고민·의견", "kind": "text", "height": 4},
                {"key": "advice", "label": "팀장 조언·합의", "kind": "text", "height": 4},
                {"key": "action", "label": "Action Item", "kind": "entry",
                 "hint": "약속한 일이 있으면 적고 기한을 넣으세요"},
                {"key": "action_due", "label": "Action 기한", "kind": "entry"},
                {"key": "action_status", "label": "Action 상태", "kind": "combo",
                 "values": list(ACTION_STATUSES), "default": "진행"},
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
        self._flash_status("1on1 기록을 저장했습니다.")

    def remove_one_on_one(self) -> None:
        emp = self._current_employee()
        if emp is None:
            return
        selection = self.ononeone_tree.selection()
        if not selection:
            messagebox.showinfo("안내", "삭제할 면담을 먼저 선택해 주세요.", parent=self)
            return
        index = int(selection[0])
        if not 0 <= index < len(emp.one_on_ones):
            return
        log = emp.one_on_ones[index]
        if not messagebox.askyesno(
            "삭제", f"{log.date} '{log.topic or log.kind}' 기록을 삭제할까요?", parent=self
        ):
            return
        emp.one_on_ones.pop(index)
        self.store.save()
        self.refresh_all()
        self._flash_status("1on1 기록을 삭제했습니다.")

    # --- 탭 ④ 스킬 & 역량 --------------------------------------------------

    def _build_tab_skills(self) -> None:
        page = ttk.Frame(self.notebook, style="Card.TFrame", padding=(18, 14))
        page.grid_columnconfigure(0, weight=3)
        page.grid_columnconfigure(1, weight=2)
        page.grid_rowconfigure(1, weight=1)
        self.notebook.add(page, text=TAB_TITLES[3])
        self.tabs["skills"] = page

        top = ttk.Frame(page, style="Card.TFrame")
        top.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        top.grid_columnconfigure(0, weight=1)
        self.skill_summary_label = ttk.Label(top, text="", style="H2.TLabel")
        self.skill_summary_label.grid(row=0, column=0, sticky="w")
        ttk.Button(top, text="+ 역량 추가", command=self.add_skill, style="Primary.TButton").grid(
            row=0, column=1, padx=(8, 0)
        )
        ttk.Button(top, text="선택 삭제", command=self.remove_skill, style="Danger.TButton").grid(
            row=0, column=2, padx=(8, 0)
        )

        left = ttk.Frame(page, style="Card.TFrame")
        left.grid(row=1, column=0, sticky="nsew", padx=(0, 14))
        left.grid_rowconfigure(0, weight=1)
        left.grid_columnconfigure(0, weight=1)
        self.skill_tree = self._make_table(
            left,
            (
                ("category", "구분", 70, "w"),
                ("name", "역량", 180, "w"),
                ("level", "숙련도", 160, "w"),
                ("note", "비고", 240, "w"),
            ),
            height=12,
        )
        self._table_with_scroll(left, self.skill_tree)
        self.skill_tree.tag_configure("lvl5", foreground=OK)
        self.skill_tree.tag_configure("lvl1", foreground=WARN)

        right = ttk.Frame(page, style="Card.TFrame")
        right.grid(row=1, column=1, sticky="nsew")
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(1, weight=1)
        right.grid_rowconfigure(3, weight=1)
        right.grid_rowconfigure(5, weight=1)

        for row, (key, label, hint) in enumerate(
            (
                ("certificates", "자격 · 면허", "한 줄에 하나씩 (예: 산업안전기사(2021))"),
                ("trainings_recent", "최근 교육 이력", "한 줄에 하나씩"),
                ("trainings_planned", "추천 · 계획 교육", "한 줄에 하나씩"),
            )
        ):
            ttk.Label(right, text=label, style="FieldLabel.TLabel").grid(
                row=row * 2, column=0, sticky="w"
            )
            box = self._make_text(right, height=3, width=34)
            box.grid(row=row * 2 + 1, column=0, sticky="nsew", pady=(3, 8))
            if key == "certificates":
                self.cert_text = box
            elif key == "trainings_recent":
                self.training_text = box
            else:
                self.training_plan_text = box

        bottom = ttk.Frame(page, style="Card.TFrame")
        bottom.grid(row=2, column=1, sticky="ew", pady=(6, 0))
        ttk.Button(bottom, text="저장", command=self.save_education, style="Primary.TButton").pack(
            side="left"
        )
        ttk.Label(bottom, text="등급: 1 기초 ~ 5 전문가", style="Hint.TLabel").pack(
            side="left", padx=(10, 0)
        )

    def _load_skills(self, emp: Employee) -> None:
        self.skill_tree.delete(*self.skill_tree.get_children())
        for index, row in enumerate(skill_rows(emp)):
            level = emp.skills[index].level
            tag = "lvl5" if level >= 5 else ("lvl1" if level <= 1 else "")
            self.skill_tree.insert("", "end", iid=str(index), values=row, tags=_tags(tag))
        high = sum(1 for skill in emp.skills if skill.level >= 4)
        self.skill_summary_label.configure(
            text=(
                f"역량 {len(emp.skills)}개   ·   숙련(4~5단계) {high}개   ·   "
                f"자격 {len(emp.certificates)}건   ·   교육 {len(emp.trainings_recent)}건"
            )
        )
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
        self.refresh_all()
        self._flash_status("자격·교육 이력을 저장했습니다.")

    @staticmethod
    def _lines(widget: Any) -> list[str]:
        raw = widget.get("1.0", "end-1c")
        return [line.strip() for line in raw.splitlines() if line.strip()]

    def add_skill(self) -> None:
        emp = self._current_employee()
        if emp is None:
            return
        data = FieldDialog.show(
            self,
            "역량 추가",
            [
                {"key": "category", "label": "구분", "kind": "combo",
                 "values": list(SKILL_CATEGORIES), "default": "직무"},
                {"key": "name", "label": "역량 이름", "kind": "entry", "required": True,
                 "hint": "예: PLC, S3ERP, 중국어"},
                {"key": "level", "label": "숙련도", "kind": "combo",
                 "values": [f"{level}단계 · {label}" for level, label in SKILL_LEVELS.items()],
                 "default": "3단계 · 독립 수행"},
                {"key": "note", "label": "비고", "kind": "entry",
                 "hint": "인증일, 교육 이수 등"},
            ],
            intro="같은 이름의 역량이 있으면 등급만 갱신됩니다.",
        )
        if not data:
            return
        level_text = data.get("level", "3단계")
        level = int(to_number(level_text.split("단계")[0]) or 3)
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
        self._flash_status("역량을 저장했습니다.")

    def remove_skill(self) -> None:
        emp = self._current_employee()
        if emp is None:
            return
        selection = self.skill_tree.selection()
        if not selection:
            messagebox.showinfo("안내", "삭제할 역량을 먼저 선택해 주세요.", parent=self)
            return
        index = int(selection[0])
        if not 0 <= index < len(emp.skills):
            return
        if not messagebox.askyesno("삭제", f"'{emp.skills[index].name}' 역량을 삭제할까요?", parent=self):
            return
        emp.skills.pop(index)
        self.store.save()
        self.refresh_all()
        self._flash_status("역량을 삭제했습니다.")

    # --- 탭 ⑤ 근태 & 건강 --------------------------------------------------

    def _build_tab_attendance(self) -> None:
        page = ttk.Frame(self.notebook, style="Card.TFrame", padding=(18, 14))
        page.grid_columnconfigure(0, weight=1)
        page.grid_columnconfigure(1, weight=1)
        page.grid_rowconfigure(0, weight=1)
        self.notebook.add(page, text=TAB_TITLES[4])
        self.tabs["attendance"] = page

        left = ttk.LabelFrame(page, text=" 근태 ", padding=(14, 12))
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        left.grid_columnconfigure(1, weight=1)
        left.grid_columnconfigure(3, weight=1)

        ttk.Label(left, text="기간", style="FieldLabel.TLabel").grid(row=0, column=0, sticky="w", pady=5)
        self.period_var = tk.StringVar()
        self.period_box = ttk.Combobox(
            left,
            textvariable=self.period_var,
            values=[str(date.today().year)],
            state="normal",
            font=self.font_body,
            width=12,
        )
        self.period_box.grid(row=0, column=1, sticky="w", padx=(8, 20), pady=5)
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
        for index, (key, label) in enumerate(fields):
            row, column = divmod(index, 2)
            ttk.Label(left, text=label, style="FieldLabel.TLabel").grid(
                row=row + 1, column=column * 2, sticky="w", pady=5
            )
            var = tk.StringVar()
            self.attendance_vars[key] = var
            ttk.Entry(left, textvariable=var, font=self.font_body, width=12).grid(
                row=row + 1, column=column * 2 + 1, sticky="w", padx=(8, 20), pady=5
            )

        ttk.Label(left, text="연차 잔여", style="FieldLabel.TLabel").grid(row=4, column=0, sticky="w", pady=5)
        self.leave_label = ttk.Label(left, text="—", style="H2.TLabel")
        self.leave_label.grid(row=4, column=1, sticky="w", padx=(8, 0))

        ttk.Label(left, text="비고", style="FieldLabel.TLabel").grid(row=5, column=0, sticky="nw", pady=5)
        self.attendance_note = self._make_text(left, height=3, width=28)
        self.attendance_note.grid(row=5, column=1, columnspan=3, sticky="ew", padx=(8, 0), pady=5)

        bar = ttk.Frame(left, style="Card.TFrame")
        bar.grid(row=6, column=0, columnspan=4, sticky="ew", pady=(10, 0))
        ttk.Button(bar, text="근태 저장", command=self.save_attendance, style="Primary.TButton").pack(
            side="left"
        )
        ttk.Label(bar, text="연차 잔여는 발생 − 사용으로 자동 계산됩니다.", style="Hint.TLabel").pack(
            side="left", padx=(10, 0)
        )

        right = ttk.LabelFrame(page, text=" 건강 · 컨디션 ", padding=(14, 12))
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(1, weight=1)
        ttk.Label(right, text="건강 유의사항 (업무 조정에 필요한 최소한만)", style="FieldLabel.TLabel").grid(
            row=0, column=0, sticky="w"
        )
        self.health_text = self._make_text(right, height=6, width=40)
        self.health_text.grid(row=1, column=0, sticky="nsew", pady=(4, 8))
        ttk.Button(
            right, text="건강 유의사항 저장", command=self.save_health, style="Primary.TButton"
        ).grid(row=2, column=0, sticky="w")
        ttk.Label(right, text="최근 컨디션 기록", style="FieldLabel.TLabel").grid(
            row=3, column=0, sticky="w", pady=(14, 2)
        )
        self.condition_label = ttk.Label(
            right, text="—", style="MutedOnCard.TLabel", justify="left", wraplength=460
        )
        self.condition_label.grid(row=4, column=0, sticky="w")

    def _load_attendance(self, emp: Employee) -> None:
        periods = attendance_periods(emp)
        self.period_box.configure(values=periods)
        record = emp.current_attendance
        self.period_var.set(record.period if record else periods[0])
        self._fill_attendance(record)
        self._set_text(self.health_text, emp.health_notes)
        conditions = condition_notes(emp)
        if conditions:
            self.condition_label.configure(
                text="\n".join(f"{when} · {title}" for when, title in conditions)
            )
        else:
            self.condition_label.configure(text="최근 3개월 컨디션 기록이 없습니다.")

    def _fill_attendance(self, record: AttendanceRecord | None) -> None:
        values = attendance_values(record)
        for key, var in self.attendance_vars.items():
            var.set(values.get(key, ""))
        self._set_text(self.attendance_note, values.get("note", ""))
        if record is None:
            self.leave_label.configure(text="—")
        else:
            self.leave_label.configure(text=f"{record.annual_remaining:g}일")

    def _load_period(self) -> None:
        emp = self._current_employee()
        if emp is None:
            return
        period = self.period_var.get().strip()
        record = next((item for item in emp.attendance if item.period == period), None)
        self._fill_attendance(record)
        if record is None:
            self.leave_label.configure(text="—")

    def save_attendance(self) -> None:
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
        self.refresh_all()
        self.period_var.set(period)
        self._load_period()
        self._flash_status(f"{period} 근태를 저장했습니다.")

    def save_health(self) -> None:
        emp = self._current_employee()
        if emp is None:
            return
        updated = self.store.update(emp.emp_id, health_notes=self._get_text(self.health_text))
        self.current_id = updated.emp_id
        self.refresh_all()
        self._flash_status("건강 유의사항을 저장했습니다.")

    # --- 탭 ⑥ 특이사항 -----------------------------------------------------

    def _build_tab_timeline(self) -> None:
        page = ttk.Frame(self.notebook, style="Card.TFrame", padding=(18, 14))
        page.grid_columnconfigure(0, weight=1)
        page.grid_rowconfigure(1, weight=3)
        page.grid_rowconfigure(3, weight=2)
        self.notebook.add(page, text=TAB_TITLES[5])
        self.tabs["timeline"] = page

        top = ttk.Frame(page, style="Card.TFrame")
        top.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        top.grid_columnconfigure(0, weight=1)
        self.timeline_summary_label = ttk.Label(top, text="", style="H2.TLabel")
        self.timeline_summary_label.grid(row=0, column=0, sticky="w")
        ttk.Button(
            top, text="+ 특이사항 추가", command=self.add_timeline_note, style="Primary.TButton"
        ).grid(row=0, column=1, padx=(8, 0))
        ttk.Button(top, text="선택 삭제", command=self.remove_timeline_note, style="Danger.TButton").grid(
            row=0, column=2, padx=(8, 0)
        )

        holder = ttk.Frame(page, style="Card.TFrame")
        holder.grid(row=1, column=0, sticky="nsew")
        self.timeline_tree = self._make_table(
            holder,
            (
                ("date", "날짜", 100, "w"),
                ("category", "구분", 80, "w"),
                ("title", "제목", 320, "w"),
                ("follow", "후속 조치", 300, "w"),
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

        ttk.Label(page, text="선택한 기록의 내용", style="FieldLabel.TLabel").grid(
            row=2, column=0, sticky="w", pady=(10, 2)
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
        summary = "   ·   ".join(f"{name} {counts[name]}건" for name in NOTE_CATEGORIES if counts.get(name))
        self.timeline_summary_label.configure(
            text=f"기록 {len(emp.timeline)}건" + (f"   ·   {summary}" if summary else "")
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
        lines = [f"[{note.category}] {note.title}   ({note.date})"]
        if note.detail:
            lines.append("")
            lines.append(note.detail)
        if note.follow_up:
            lines.append("")
            lines.append(f"후속 조치: {note.follow_up}")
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
                 "values": list(NOTE_CATEGORIES), "default": "칭찬"},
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
        self._flash_status("특이사항을 저장했습니다.")

    def remove_timeline_note(self) -> None:
        emp = self._current_employee()
        if emp is None:
            return
        selection = self.timeline_tree.selection()
        if not selection:
            messagebox.showinfo("안내", "삭제할 기록을 먼저 선택해 주세요.", parent=self)
            return
        index = int(selection[0])
        if not 0 <= index < len(emp.timeline):
            return
        note = emp.timeline[index]
        if not messagebox.askyesno("삭제", f"{note.date} '{note.title}' 기록을 삭제할까요?", parent=self):
            return
        emp.timeline.pop(index)
        self.store.save()
        self.refresh_all()
        self._flash_status("특이사항을 삭제했습니다.")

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
                 "values": part_choices(self.store), "default": "생산관리파트",
                 "readonly": False},
                {"key": "position", "label": "직급", "kind": "combo", "values": list(POSITIONS),
                 "default": "사원", "readonly": False},
                {"key": "title", "label": "직책", "kind": "entry", "hint": "없으면 비워 두세요"},
                {"key": "hire_date", "label": "입사일", "kind": "entry",
                 "default": date.today().isoformat()},
                {"key": "birth_date", "label": "생년월일", "kind": "entry"},
                {"key": "phone", "label": "연락처", "kind": "entry"},
                {"key": "email", "label": "이메일", "kind": "entry"},
                {"key": "emergency_contact", "label": "비상연락처", "kind": "entry"},
                {"key": "employment_type", "label": "고용형태", "kind": "combo",
                 "values": list(EMPLOYMENT_TYPES), "default": "정규"},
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
            messagebox.showerror("사번 중복", str(error), parent=self)
            return
        except ValueError as error:
            messagebox.showerror("추가 실패", str(error), parent=self)
            return
        self.current_id = saved.emp_id
        self.refresh_all()
        self._flash_status(f"{saved.name} 팀원을 추가했습니다.")

    def load_sample_data(self) -> None:
        if len(self.store) and not messagebox.askyesno(
            "예시 데이터",
            "이미 등록된 팀원이 있습니다.\n예시 데이터 3명으로 덮어쓸까요?\n\n"
            "(지금 데이터는 사라집니다. 먼저 엑셀로 백업해 두는 것을 권합니다.)",
            parent=self,
        ):
            return
        count = self.store.seed(build_sample_employees(), overwrite=True)
        self.current_id = None
        self.refresh_all(select_first=True)
        self._flash_status(f"예시 팀원 {count}명을 불러왔습니다. (모두 가상 인물)")

    # --- 내보내기 ---------------------------------------------------------

    def export_excel(self) -> None:
        if len(self.store) == 0:
            messagebox.showinfo("안내", "팀원 데이터가 없습니다. 먼저 팀원을 추가해 주세요.", parent=self)
            return
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        target = filedialog.asksaveasfilename(
            parent=self,
            title="엑셀 관리 문서 저장",
            initialdir=str(OUTPUT_DIR),
            initialfile=default_excel_path().name,
            defaultextension=".xlsx",
            filetypes=[("엑셀 통합 문서", "*.xlsx")],
        )
        if not target:
            return
        try:
            from .exporter_excel import export_workbook  # openpyxl이 없으면 여기서 안내
        except Exception as error:  # pragma: no cover - openpyxl 미설치
            messagebox.showerror(
                "openpyxl 필요",
                "엑셀 파일을 만들려면 openpyxl 이 필요합니다.\n\n"
                "실행하기.bat 을 다시 더블클릭하면 자동으로 설치합니다.\n"
                "또는 명령 창에서:  pip install openpyxl\n\n"
                f"({error})",
                parent=self,
            )
            return
        try:
            saved = export_workbook(self.store.all(), target, team_name=TEAM_NAME, manager=MANAGER)
        except OSError as error:
            messagebox.showerror("저장 실패", f"파일을 저장하지 못했습니다.\n{error}", parent=self)
            return
        except Exception as error:  # pragma: no cover - 예상 밖 오류
            messagebox.showerror("저장 실패", str(error), parent=self)
            return
        self._flash_status(f"엑셀 문서를 만들었습니다: {saved}")
        if messagebox.askyesno(
            "엑셀 문서 완성",
            f"엑셀 관리 문서를 만들었습니다.\n\n{saved}\n\n지금 열어 볼까요?",
            parent=self,
        ):
            if not open_path(saved):
                messagebox.showinfo("안내", f"파일을 직접 열어 주세요:\n{saved}", parent=self)

    def export_cards_html(self) -> None:
        if len(self.store) == 0:
            messagebox.showinfo("안내", "팀원 데이터가 없습니다. 먼저 팀원을 추가해 주세요.", parent=self)
            return
        default_dir = default_card_dir()
        default_dir.mkdir(parents=True, exist_ok=True)
        target_dir = filedialog.askdirectory(
            parent=self,
            title="HTML 카드 저장 폴더",
            initialdir=str(default_dir),
        )
        if not target_dir:
            return
        try:
            from .exporter_html import export_cards
        except Exception as error:  # pragma: no cover
            messagebox.showerror("생성 실패", str(error), parent=self)
            return
        try:
            paths = export_cards(
                self.store.all(), target_dir, team_name=TEAM_NAME, manager=MANAGER
            )
        except OSError as error:
            messagebox.showerror("저장 실패", f"폴더에 저장하지 못했습니다.\n{error}", parent=self)
            return
        index = Path(target_dir) / "index.html"
        self._flash_status(f"HTML 카드 {len(paths)}개를 만들었습니다: {target_dir}")
        if messagebox.askyesno(
            "HTML 카드 완성",
            f"카드 {len(paths)}개와 목록(index.html)을 만들었습니다.\n\n{target_dir}\n\n지금 열어 볼까요?",
            parent=self,
        ):
            if not open_path(index):
                messagebox.showinfo("안내", f"파일을 직접 열어 주세요:\n{index}", parent=self)

    # --- 상태 · 새로고침 ---------------------------------------------------

    def _current_employee(self) -> Employee | None:
        if not self.current_id:
            return None
        return self.store.find(self.current_id)

    def _refresh_part_values(self) -> None:
        values = part_filter_values(self.store)
        self.part_box.configure(values=values)
        if self.part_var.get() not in values:
            self.part_var.set(PART_ALL)

    def _filtered_employees(self) -> list[Employee]:
        part = self.part_var.get()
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
            self.count_label.configure(text=f"팀원 {total}명")
        else:
            self.count_label.configure(text=f"검색 결과 {len(rows)}명 / 전체 {total}명")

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
        meta = [emp.emp_id, emp.part, emp.position]
        if emp.title:
            meta.append(emp.title)
        meta = [item for item in meta if item]
        line = "   ·   ".join(meta)
        extras = []
        if emp.hire_date:
            tenure = emp.tenure_years
            extras.append(f"입사 {emp.hire_date}" + (f" (근속 {tenure:g}년)" if tenure is not None else ""))
        if emp.employment_type:
            extras.append(emp.employment_type)
        if emp.visa_status and emp.visa_status != "해당 없음(내국인)":
            extras.append(f"체류 {emp.visa_status}")
        self.meta_label.configure(text=line + ("   ·   " + "   ·   ".join(extras) if extras else ""))
        for (caption, value, tone), key in zip(
            stat_chips(emp), ("kpi", "ononone", "action", "leave")
        ):
            widget = self._chip_values.get(key)
            if widget is not None:
                widget.configure(text=value, foreground=self._tone_color(tone))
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

    def _show_empty(self) -> None:
        self.notebook.grid_remove()
        self.empty.grid()
        self.name_label.configure(text="팀원을 추가해 주세요")
        self.meta_label.configure(text="아직 등록된 팀원이 없습니다.")
        for widget in self._chip_values.values():
            widget.configure(text="—", foreground=NAVY)

    def _refresh_status(self) -> None:
        updated = self.store.updated_at or "—"
        if "T" in updated:
            updated = updated.replace("T", " ")[:16]
        self.status_label.configure(
            text=f"데이터  {self.store.path}   ·   마지막 저장 {updated}   ·   팀원 {len(self.store)}명"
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
        self.current_id = emp.emp_id
        self._load_employee(emp)
        self._refresh_status()

    def _bind_keys(self) -> None:
        self.bind("<Control-f>", lambda _event: self._focus_search())
        self.bind("<Control-s>", lambda _event: self.save_basic())
        self.bind("<F5>", lambda _event: self.refresh_all())

    def _focus_search(self) -> str:
        self.search_entry.focus_set()
        self.search_entry.select_range(0, "end")
        return "break"

    def _first_run_prompt(self) -> None:
        if not needs_sample_data(self.store):
            return
        self.update_idletasks()
        if messagebox.askyesno(
            "처음 실행",
            "등록된 팀원이 없습니다.\n\n예시 팀원 3명 데이터를 불러올까요?\n"
            "(모두 가상 인물이라 그대로 화면을 둘러볼 수 있습니다. 나중에 지우고 실제 팀원을 넣으면 됩니다.)",
            parent=self,
        ):
            count = self.store.seed(build_sample_employees(), overwrite=True)
            self.current_id = None
            self.refresh_all(select_first=True)
            self._flash_status(f"예시 팀원 {count}명을 불러왔습니다.")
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
