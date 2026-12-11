"""엑셀 관리 문서 생성기 (openpyxl).

팀원 관리에 필요한 6개 시트를 한 파일로 만듭니다.

① 📊 팀_종합현황      — 팀 요약 카드, 팀원 요약표, 파트별 현황, 관리 우선순위
② 👤 기본정보_및_R&R  — 인적사항, 담당 업무(주/백업), 업무 성향·배려사항
③ 🎯 KPI_성과평가     — KPI 가중치·목표·실적·달성률·등급·피드백
④ 💬 1on1_면담기록부  — 면담 일지와 Action Item 후속 현황
⑤ 🛠️ 스킬_역량매트릭스 — 직무·언어 역량 1~5단계 매트릭스, 자격·교육
⑥ 📌 특이사항_타임라인 — 칭찬·지도·경조사·컨디션 기록

디자인은 사내 보고용으로 무난한 네이비/슬레이트 팔레트에
얇은 테두리, 교차 행 음영, 자동 열 너비·행 높이, 인쇄 설정(가로·폭 맞춤)을 적용했습니다.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Iterable, Sequence

from openpyxl import Workbook
from openpyxl.cell.cell import MergedCell
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.properties import PageSetupProperties
from openpyxl.worksheet.worksheet import Worksheet

from .models import (
    EVAL_PERIOD_ORDER,
    KPI_CALC_MODES,
    SKILL_LEVELS,
    Employee,
    grade_of,
    to_date,
)

# --- 팔레트 -----------------------------------------------------------------

FONT_NAME = "맑은 고딕"
NAVY = "1B2A4A"
NAVY_SOFT = "2C3F63"
SLATE = "46546E"
GOLD = "A98436"
INK = "1F2937"
GRAY = "6B7785"
LIGHT = "F2F5F9"
LIGHT_2 = "E9EEF5"
ZEBRA = "FAFBFD"
LINE = "D3DAE4"
WHITE = "FFFFFF"
RED = "B3261E"
RED_BG = "FBE4E1"
GREEN = "1F6B4E"
GREEN_BG = "DDEFE6"
AMBER = "8A5A12"
AMBER_BG = "FBF0DA"

LEVEL_FILL = {
    1: "EDF2F8",
    2: "D9E4F1",
    3: "BCD1E8",
    4: "93B2D5",
    5: "6488B5",
}

CATEGORY_STYLE = {
    "칭찬": (GREEN_BG, GREEN),
    "지도": (AMBER_BG, AMBER),
    "경조사": ("EDE8F6", "55408A"),
    "컨디션": (RED_BG, RED),
    "기타": (LIGHT_2, SLATE),
}

SHEET_NAMES = (
    "📊 팀_종합현황",
    "👤 기본정보_및_R&R",
    "🎯 KPI_성과평가",
    "💬 1on1_면담기록부",
    "🛠️ 스킬_역량매트릭스",
    "📌 특이사항_타임라인",
)


# --- 스타일 도우미 -----------------------------------------------------------


def _fill(color: str) -> PatternFill:
    return PatternFill("solid", fgColor=color)


def _side(color: str = LINE, style: str = "thin") -> Side:
    return Side(style=style, color=color)


def _font(size: float = 10, bold: bool = False, color: str = INK, italic: bool = False) -> Font:
    return Font(name=FONT_NAME, size=size, bold=bold, color=color, italic=italic)


def _box(color: str = LINE) -> Border:
    side = _side(color)
    return Border(left=side, right=side, top=side, bottom=side)


def display_width(value: Any) -> int:
    """한글·한자·전각문자는 2칸, 그 외는 1칸으로 계산."""
    if value is None:
        return 0
    total = 0
    for ch in str(value):
        total += 2 if ord(ch) > 0x1100 and not 0x2000 <= ord(ch) <= 0x206F else 1
    return total


def _clip(text: str, limit: int) -> str:
    """표시 폭(한글 2칸) 기준으로 줄입니다."""
    text = "" if text is None else str(text)
    if display_width(text) <= limit:
        return text
    out: list[str] = []
    used = 0
    for ch in text:
        step = 2 if ord(ch) > 0x1100 and not 0x2000 <= ord(ch) <= 0x206F else 1
        if used + step > limit - 1:
            break
        out.append(ch)
        used += step
    return "".join(out) + "…"


def _join(items: Iterable[str], sep: str = " · ") -> str:
    return sep.join(str(i) for i in items if str(i).strip())


def _date_gap_text(value: str, today: date) -> str:
    parsed = to_date(value)
    if not parsed:
        return ""
    gap = (today - parsed).days
    if gap == 0:
        return "오늘"
    if gap > 0:
        return f"{gap}일 전"
    return f"{-gap}일 후"


def _action_summary(employee: Employee, today: date) -> str:
    actions = employee.open_actions
    if not actions:
        return "없음"
    overdue = sum(1 for a in actions if a.is_overdue(today))
    return f"{len(actions)}건" + (f" (경과 {overdue})" if overdue else "")


def grade_for(score: float | None) -> str:
    """가중 달성률을 종합 등급으로 바꿉니다(모델과 같은 기준)."""
    return grade_of(score)


@dataclass
class ExportOptions:
    team_name: str = "생산지원팀"
    manager: str = "신동만"
    as_of: date | None = None

    @property
    def today(self) -> date:
        return self.as_of or date.today()


# --- 시트 작성기 -------------------------------------------------------------


class SheetWriter:
    """한 시트를 위에서 아래로 쌓아 가며 쓰는 도우미."""

    def __init__(self, ws: Worksheet, widths: Sequence[float]) -> None:
        self.ws = ws
        self.widths = list(widths)
        self.ncols = len(self.widths)
        self.row = 1
        ws.sheet_view.showGridLines = False
        for index, width in enumerate(self.widths, start=1):
            ws.column_dimensions[get_column_letter(index)].width = width

    # --- 기본 --------------------------------------------------------------

    @property
    def last_col(self) -> str:
        return get_column_letter(self.ncols)

    def merge(self, row: int, c1: int, c2: int) -> None:
        if c2 > c1:
            self.ws.merge_cells(start_row=row, start_column=c1, end_row=row, end_column=c2)

    def put(self, row: int, col: int, value: Any, **style: Any) -> None:
        cell = self.ws.cell(row=row, column=col)
        cell.value = value
        cell.font = style.get("font") or _font(
            style.get("size", 10), style.get("bold", False), style.get("color", INK)
        )
        if style.get("fill"):
            cell.fill = _fill(style["fill"])
        if style.get("border", True):
            cell.border = style.get("border_obj") or _box()
        cell.alignment = Alignment(
            horizontal=style.get("align", "left"),
            vertical=style.get("valign", "center"),
            wrap_text=style.get("wrap", True),
            indent=style.get("indent", 0),
        )
        if style.get("fmt"):
            cell.number_format = style["fmt"]

    def blank(self, height: float = 8) -> None:
        self.ws.row_dimensions[self.row].height = height
        self.row += 1

    # --- 블록 --------------------------------------------------------------

    def title(self, text: str, subtitle: str = "", right: str = "") -> None:
        self.merge(self.row, 1, self.ncols)
        self.put(self.row, 1, text, size=17, bold=True, color=WHITE, fill=NAVY, border=False, indent=1)
        self.ws.row_dimensions[self.row].height = 40
        self.row += 1

        self.merge(self.row, 1, self.ncols)
        self.put(self.row, 1, subtitle, size=9, color=WHITE, fill=NAVY_SOFT, border=False, indent=1)
        if right:
            cell = self.ws.cell(row=self.row, column=1)
            cell.value = f"{subtitle}{' ' * 4}{right}" if subtitle else right
        self.ws.row_dimensions[self.row].height = 20
        self.row += 1
        self.blank(6)

    def section(self, text: str, note: str = "") -> None:
        self.merge(self.row, 1, self.ncols)
        self.put(self.row, 1, text, size=11, bold=True, color=NAVY, fill=LIGHT, indent=1, border=False)
        cell = self.ws.cell(row=self.row, column=1)
        cell.border = Border(bottom=_side(GOLD, "medium"))
        self.ws.row_dimensions[self.row].height = 24
        self.row += 1
        if note:
            self.merge(self.row, 1, self.ncols)
            self.put(self.row, 1, note, size=9, color=GRAY, border=False, indent=1, italic=True)
            self.ws.row_dimensions[self.row].height = 16
            self.row += 1
        self.blank(2)

    def header(self, labels: Sequence[str], height: float = 28, align: str = "center") -> None:
        for index, label in enumerate(labels, start=1):
            self.put(
                self.row,
                index,
                label,
                size=9.5,
                bold=True,
                color=WHITE,
                fill=SLATE,
                align=align if index > 1 else "center",
            )
        self.ws.row_dimensions[self.row].height = height
        self.row += 1

    def data_row(
        self,
        values: Sequence[Any],
        formats: dict[int, str] | None = None,
        aligns: dict[int, str] | None = None,
        zebra: bool = False,
        bold: bool = False,
        font_color: str | None = None,
        height: float | None = None,
    ) -> None:
        formats = formats or {}
        aligns = aligns or {}
        background = ZEBRA if zebra else WHITE
        for index, value in enumerate(values, start=1):
            if isinstance(value, dict):
                spec = dict(value)
                self.put(
                    self.row,
                    index,
                    spec.get("v", ""),
                    size=spec.get("size", 9.5),
                    bold=spec.get("bold", bold),
                    color=spec.get("color", font_color or INK),
                    fill=spec.get("fill", background),
                    align=spec.get("align", aligns.get(index, "center" if index == 1 else "left")),
                    fmt=spec.get("fmt", formats.get(index)),
                )
            else:
                self.put(
                    self.row,
                    index,
                    value,
                    size=9.5,
                    bold=bold,
                    color=font_color or INK,
                    fill=background,
                    align=aligns.get(index, "center" if index == 1 else "left"),
                    fmt=formats.get(index),
                )
        if height:
            self.ws.row_dimensions[self.row].height = height
        self.row += 1

    def spanned_header(self, spans: Sequence[tuple[int, int, str]]) -> None:
        """열을 합쳐 쓴 머리글. spans = [(시작열, 끝열, 라벨), ...]"""
        for c1, c2, label in spans:
            self.merge(self.row, c1, c2)
            self.put(self.row, c1, label, size=9.5, bold=True, color=WHITE, fill=SLATE, align="center")
        self.ws.row_dimensions[self.row].height = 26
        self.row += 1

    def spanned_row(
        self,
        spans: Sequence[tuple[int, int, Any, str]],
        zebra: bool = False,
    ) -> None:
        """열을 합쳐 쓴 한 줄. spans = [(시작열, 끝열, 값, 정렬), ...]"""
        background = ZEBRA if zebra else WHITE
        for c1, c2, value, align in spans:
            self.merge(self.row, c1, c2)
            if isinstance(value, dict):
                spec = dict(value)
                self.put(
                    self.row,
                    c1,
                    spec.get("v", ""),
                    size=9.5,
                    bold=spec.get("bold", False),
                    color=spec.get("color", INK),
                    fill=spec.get("fill", background),
                    align=spec.get("align", align),
                    fmt=spec.get("fmt"),
                )
            else:
                self.put(self.row, c1, value, size=9.5, fill=background, align=align)
        self.row += 1

    def footnote(self, text: str) -> None:
        self.blank(4)
        self.merge(self.row, 1, self.ncols)
        self.put(self.row, 1, text, size=8.5, color=GRAY, italic=True, border=False, indent=1)
        self.ws.row_dimensions[self.row].height = 18
        self.row += 1

    # --- 마무리 ------------------------------------------------------------

    def autofit_rows(self, min_h: float = 18, max_h: float = 150) -> None:
        merged_total: dict[tuple[int, int], float] = {}
        for rng in self.ws.merged_cells.ranges:
            total = sum(
                self.widths[c - 1] if c <= len(self.widths) else 14
                for c in range(rng.min_col, rng.max_col + 1)
            )
            merged_total[(rng.min_row, rng.min_col)] = total

        for row_cells in self.ws.iter_rows(min_row=1, max_row=self.ws.max_row):
            if not row_cells:
                continue
            row_index = row_cells[0].row
            lines = 1
            for cell in row_cells:
                if isinstance(cell, MergedCell) or cell.value is None:
                    continue
                current = self.ws.row_dimensions[row_index].height
                if current and current >= 26:  # 제목·카드처럼 높이를 지정한 줄은 유지
                    continue
                if cell.font is not None and (cell.font.sz or 10) > 12:
                    continue
                fallback_width = (
                    self.widths[cell.column - 1] if cell.column <= len(self.widths) else 14
                )
                width = merged_total.get((cell.row, cell.column)) or fallback_width
                usable = max(4.0, width - 2)
                need = max(
                    sum(
                        max(1, math.ceil(display_width(part) / usable))
                        for part in str(cell.value).split("\n")
                    ),
                    1,
                )
                lines = max(lines, need)
            desired = min(max_h, max(min_h, 14.0 * lines + 6))
            self.ws.row_dimensions[row_index].height = max(
                desired, self.ws.row_dimensions[row_index].height or 0
            )

    def print_setup(self, repeat_rows: str | None = None) -> None:
        ws = self.ws
        ws.page_setup.orientation = "landscape"
        ws.page_setup.paperSize = ws.PAPERSIZE_A4
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
        ws.print_options.horizontalCentered = True
        ws.page_margins.left = 0.3
        ws.page_margins.right = 0.3
        ws.page_margins.top = 0.4
        ws.page_margins.bottom = 0.4
        ws.oddFooter.center.text = "&A  ·  &P / &N"
        ws.oddFooter.center.size = 8
        ws.oddFooter.center.color = "808080"
        if repeat_rows:
            ws.print_title_rows = repeat_rows


# --- ① 대시보드 --------------------------------------------------------------


def _build_dashboard(wb: Workbook, employees: Sequence[Employee], opt: ExportOptions) -> None:
    widths = [6, 12, 12, 16, 10, 34, 12, 8, 12, 12, 10, 32]
    ws = wb.create_sheet(SHEET_NAMES[0])
    w = SheetWriter(ws, widths)
    today = opt.today

    w.title(
        f"{opt.team_name} · 팀원 종합 관리 현황",
        f"기준일 {today.isoformat()}  |  관리자 {opt.manager}  |  "
        f"대상 {len(employees)}명  |  본 문서는 team-manager 프로그램으로 자동 생성되었습니다",
    )

    # 요약 카드 6개 (2칸씩)
    parts = {}
    for emp in employees:
        key = emp.part or "미지정"
        parts[key] = parts.get(key, 0) + 1
    scores = [e.kpi_score for e in employees if e.kpi_score is not None]
    avg_kpi = f"{sum(scores) / len(scores):.1f}%" if scores else "—"
    recent = sum(1 for e in employees if (e.days_since_one_on_one or 999) <= 30)
    open_actions = sum(len(e.open_actions) for e in employees)
    priority = [e for e in employees if e.priority_reasons(today)]

    cards = [
        ("총 인원", f"{len(employees)}명"),
        ("파트 구성", " · ".join(f"{k} {v}" for k, v in parts.items()) or "—"),
        ("평균 KPI 달성률", avg_kpi),
        ("최근 30일 1on1", f"{recent}명"),
        ("미완료 Action", f"{open_actions}건"),
        ("관리 우선순위", f"{len(priority)}명"),
    ]
    for index, (label, value) in enumerate(cards):
        start = index * 2 + 1
        end = start + 1
        w.merge(w.row, start, end)
        w.put(w.row, start, label, size=9, bold=True, color=SLATE, fill=LIGHT, align="center")
        value_font = 19 if display_width(value) <= 12 else 13
        w.merge(w.row + 1, start, end)
        w.put(
            w.row + 1,
            start,
            value,
            size=value_font,
            bold=True,
            color=NAVY,
            fill=WHITE,
            align="center",
        )
    ws.row_dimensions[w.row].height = 20
    ws.row_dimensions[w.row + 1].height = 38
    w.row += 2
    w.blank(10)

    # ① 팀원 요약
    w.section("① 팀원 요약", "행을 눌러 필터·정렬할 수 있습니다. 상세 내용은 ②~⑥ 시트를 참고하세요.")
    table_header_row = w.row
    w.header(
        [
            "No",
            "사번",
            "이름",
            "파트",
            "직급",
            "주 담당 업무",
            "입사일",
            "근속",
            "KPI 달성률",
            "최근 1on1",
            "미완료 Action",
            "최근 특이사항",
        ]
    )
    for index, emp in enumerate(employees, start=1):
        latest = emp.latest_one_on_one
        note = emp.latest_note
        score = emp.kpi_score
        score_cell: dict[str, Any] = {
            "v": "—" if score is None else score,
            "fmt": '0.0"%"',
        }
        if score is not None:
            if score >= 100:
                score_cell.update(color=GREEN, bold=True, fill=GREEN_BG)
            elif score < 80:
                score_cell.update(color=RED, bold=True, fill=RED_BG)
        w.data_row(
            [
                index,
                emp.emp_id,
                emp.name,
                emp.part or "—",
                emp.position or "—",
                _join(r.area for r in emp.primary_roles) or "—",
                emp.hire_date or "—",
                {"v": emp.tenure_years if emp.tenure_years is not None else "—", "fmt": '0.0"년"'},
                score_cell,
                (
                    f"{latest.date}\n({_date_gap_text(latest.date, today)})"
                    if latest
                    else {"v": "기록 없음", "color": RED, "bold": True}
                ),
                _action_summary(emp, today),
                f"{note.date[5:]} {note.title}" if note else "—",
            ],
            formats={2: "@"},
            aligns={
                1: "center",
                2: "center",
                3: "center",
                4: "center",
                5: "center",
                7: "center",
                8: "center",
                9: "center",
                10: "center",
                11: "center",
            },
            zebra=index % 2 == 0,
        )
    ws.auto_filter.ref = f"A{table_header_row}:L{w.row - 1}"

    # ② 파트별 현황
    w.blank(8)
    w.section("② 파트별 현황")
    part_spans = [
        (1, 2, "파트"),
        (3, 3, "인원"),
        (4, 4, "평균 KPI 달성률"),
        (5, 5, "평균 근속"),
        (6, 8, "주요 담당 업무"),
        (9, 12, "관리 메모"),
    ]
    w.spanned_header(part_spans)
    for row_index, (part, count) in enumerate(dict(sorted(parts.items())).items(), start=1):
        rows = [e for e in employees if (e.part or "미지정") == part]
        part_scores = [e.kpi_score for e in rows if e.kpi_score is not None]
        tenures = [e.tenure_years for e in rows if e.tenure_years is not None]
        areas = _join(r.area for e in rows for r in e.primary_roles)
        w.spanned_row(
            [
                (1, 2, part, "left"),
                (3, 3, count, "center"),
                (4, 4, {"v": round(sum(part_scores) / len(part_scores), 1) if part_scores else "—", "fmt": '0.0"%"'}, "center"),
                (5, 5, {"v": round(sum(tenures) / len(tenures), 1) if tenures else "—", "fmt": '0.0"년"'}, "center"),
                (6, 8, areas or "—", "left"),
                (9, 12, "1인 담당 — 부재 시 백업 확인" if len(rows) == 1 else "—", "left"),
            ],
            zebra=row_index % 2 == 0,
        )

    # ③ 관리 우선순위
    w.blank(8)
    w.section(
        "③ 관리 우선순위 — 이번 주에 확인할 팀원",
        "KPI 80% 미만, 1on1 45일 경과, 기한 지난 Action, 연말 연차 잔여, 컨디션 이슈를 기준으로 자동 표시됩니다.",
    )
    w.spanned_header(
        [(1, 1, "No"), (2, 2, "이름"), (3, 8, "확인이 필요한 사유"), (9, 12, "권장 조치")]
    )
    recommendations = {
        "KPI": "KPI 원인을 함께 분해하고 12월 개선 과제 1건 합의",
        "1on1": "이번 주 1on1 일정 확정(30분)",
        "Action": "Action Item 진행 상황 확인 및 기한 재조정",
        "연차": "12월 중 연차 사용 일정 확정",
        "컨디션": "업무 강도 조정·건강검진 일정 안내",
        "체류": "인사팀과 체류자격 연장 일정 공유",
    }
    if not priority:
        w.spanned_row([(1, 12, "현재 기준에서 확인이 필요한 팀원이 없습니다.", "left")])
    for index, emp in enumerate(priority, start=1):
        reasons = emp.priority_reasons(today)
        advice = []
        for reason in reasons:
            for key, text in recommendations.items():
                if key in reason and text not in advice:
                    advice.append(text)
        w.spanned_row(
            [
                (1, 1, index, "center"),
                (2, 2, emp.name, "center"),
                (3, 8, " / ".join(reasons), "left"),
                (9, 12, " · ".join(advice) or "1on1에서 상태 확인", "left"),
            ],
            zebra=index % 2 == 0,
        )

    w.footnote(
        "관리 항목 7대 영역: ① 인적사항·조직 ② 직무·R&R ③ 역량·스킬 ④ 목표·성과 ⑤ 1on1·코칭 ⑥ 근태·건강 ⑦ 업무 성향·특이사항"
    )
    w.autofit_rows()
    w.print_setup()


# --- ② 기본정보 & R&R -------------------------------------------------------


def _build_basic_info(wb: Workbook, employees: Sequence[Employee], opt: ExportOptions) -> None:
    widths = [14, 24, 14, 24, 13, 30]
    ws = wb.create_sheet(SHEET_NAMES[1])
    w = SheetWriter(ws, widths)

    w.title(
        "기본정보 및 역할(R&R)",
        f"{opt.team_name}  |  기준일 {opt.today.isoformat()}  |  인적사항·담당 업무·업무 성향을 팀원별로 정리",
    )

    for order, emp in enumerate(employees, start=1):
        heading = (
            f"{order}. {emp.name}"
            f"   |   {emp.emp_id}"
            f"   |   {emp.part or '파트 미지정'}"
            f"{' / ' + emp.position if emp.position else ''}"
            f"{' / ' + emp.title if emp.title else ''}"
            f"   |   입사 {emp.hire_date or '—'}  ·  근속 "
            f"{f'{emp.tenure_years:.1f}년' if emp.tenure_years is not None else '—'}"
        )
        w.merge(w.row, 1, 6)
        w.put(w.row, 1, heading, size=11, bold=True, color=WHITE, fill=NAVY, border=False, indent=1)
        ws.row_dimensions[w.row].height = 26
        w.row += 1

        name_display = emp.name
        if emp.english_name or emp.local_name:
            name_display = f"{emp.name} ({_join([emp.local_name, emp.english_name], ' / ')})"
        pairs = [
            ("사번", emp.emp_id, "이름", name_display, "생년월일", emp.birth_date or "—"),
            ("소속 파트", emp.part or "—", "직급 / 직책", f"{emp.position or '—'} / {emp.title or '—'}", "입사일", emp.hire_date or "—"),
            ("고용 형태", emp.employment_type or "—", "체류 자격", emp.visa_status or "—", "연락처", emp.phone or "—"),
            ("이메일", emp.email or "—", "비상연락처", emp.emergency_contact or "—", "근속 / 연령", f"{f'{emp.tenure_years:.1f}년' if emp.tenure_years is not None else '—'} / {f'{emp.age}세' if emp.age else '—'}"),
        ]
        for pair in pairs:
            for index in range(3):
                label_col = index * 2 + 1
                label = pair[index * 2]
                value = pair[index * 2 + 1]
                w.put(w.row, label_col, label, size=9, bold=True, color=SLATE, fill=LIGHT)
                w.put(w.row, label_col + 1, value, size=9.5, align="left")
            w.row += 1

        # R&R
        w.merge(w.row, 1, 6)
        w.put(w.row, 1, "▸ 역할 분담 (R&R)", size=9.5, bold=True, color=NAVY, fill=LIGHT_2, indent=1, border=False)
        w.row += 1
        w.header(["구분", "업무 영역", "상세 내용", "", "", ""], height=22, align="center")
        w.merge(w.row - 1, 3, 6)
        for role in emp.roles:
            kind_cell = {
                "v": role.kind,
                "color": NAVY if role.kind == "주담당" else AMBER,
                "bold": True,
                "fill": LIGHT if role.kind == "주담당" else AMBER_BG,
            }
            w.put(w.row, 1, kind_cell["v"], size=9, bold=True, color=kind_cell["color"], fill=kind_cell["fill"], align="center")
            w.put(w.row, 2, role.area, size=9.5, bold=True, align="left")
            w.merge(w.row, 3, 6)
            detail = role.detail
            if role.backup_for:
                detail = f"{detail}  (대체 대상: {role.backup_for})" if detail else f"대체 대상: {role.backup_for}"
            w.put(w.row, 3, detail or "—", size=9.5, align="left")
            w.row += 1
        if not emp.roles:
            w.merge(w.row, 1, 6)
            w.put(w.row, 1, "등록된 역할이 없습니다.", size=9, color=GRAY)
            w.row += 1

        # 업무 성향·배려사항
        w.blank(3)
        w.merge(w.row, 1, 6)
        w.put(w.row, 1, "▸ 업무 성향 · 배려사항", size=9.5, bold=True, color=NAVY, fill=LIGHT_2, indent=1, border=False)
        w.row += 1
        traits = [
            ("강점", emp.strengths),
            ("선호 업무 방식", emp.preferred_style),
            ("동기부여 포인트", emp.motivation),
            ("건강 · 컨디션", emp.health_notes),
            ("기타 특이사항", emp.other_notes),
        ]
        for label, value in traits:
            w.put(w.row, 1, label, size=9, bold=True, color=SLATE, fill=LIGHT)
            w.merge(w.row, 2, 6)
            w.put(w.row, 2, value or "—", size=9.5, align="left")
            w.row += 1

        # 자격·교육 요약
        w.put(w.row, 1, "자격 · 교육", size=9, bold=True, color=SLATE, fill=LIGHT)
        w.merge(w.row, 2, 6)
        edu = []
        if emp.certificates:
            edu.append("자격: " + _join(emp.certificates, ", "))
        if emp.trainings_recent:
            edu.append("최근 교육: " + _join(emp.trainings_recent, ", "))
        if emp.trainings_planned:
            edu.append("추천 교육: " + _join(emp.trainings_planned, ", "))
        w.put(w.row, 2, "\n".join(edu) or "—", size=9, align="left")
        w.row += 1

        # 연차 사용 내역 (승인 건은 연차 사용일수에 자동 합산)
        w.blank(3)
        w.merge(w.row, 1, 6)
        w.put(w.row, 1, "▸ 연차 사용 내역", size=9.5, bold=True, color=NAVY, fill=LIGHT_2, indent=1, border=False)
        w.row += 1
        attendance = emp.current_attendance
        if attendance:
            w.merge(w.row, 1, 6)
            w.put(
                w.row,
                1,
                f"연차 발생 {attendance.annual_granted:g}일 · 직접 입력 {attendance.annual_used:g}일 · "
                f"승인 내역 {emp.approved_leave_days(attendance.period):g}일 · "
                f"사용 합계 {emp.attendance_used_total(attendance):g}일 · "
                f"잔여 {emp.attendance_remaining_total(attendance):g}일",
                size=9,
                color=GRAY,
                align="left",
            )
            w.row += 1
        if emp.leave_records:
            w.header(["기간", "유형", "일수", "상태", "사유", ""], height=20)
            w.merge(w.row - 1, 5, 6)
            for leave in sorted(emp.leave_records, key=lambda r: r.start_date, reverse=True):
                w.put(w.row, 1, leave.period_text or "—", size=9, align="center")
                w.put(w.row, 2, leave.kind, size=9, align="center")
                w.put(w.row, 3, f"{leave.days:g}", size=9, align="center")
                w.put(w.row, 4, leave.status, size=9, align="center")
                w.merge(w.row, 5, 6)
                w.put(w.row, 5, leave.reason or "—", size=9, align="left")
                w.row += 1
        else:
            w.merge(w.row, 1, 6)
            w.put(w.row, 1, "등록된 연차 사용 내역이 없습니다.", size=9, color=GRAY)
            w.row += 1

        w.blank(14)

    w.footnote("※ 외국인 직원의 체류자격 만료일은 인사팀 규정에 따라 최소 3개월 전 확인을 권장합니다.")
    w.autofit_rows()
    w.print_setup()


# --- ③ KPI -----------------------------------------------------------------


def _kpi_mode_text(kpi: Any) -> str:
    """측정 방식 — 낮을수록 좋은 지표는 ↓ 로 표시."""
    text = str(getattr(kpi, "calc_mode", "") or "")
    return f"{text} ↓" if getattr(kpi, "lower_is_better", False) else text


def _kpi_target_text(kpi: Any, period: str) -> str:
    stats = kpi.period_stats(period)
    if stats["source"] == "monthly" and kpi.calc_mode == "수량산출" and stats["target_sum"]:
        return f"{stats['target_sum']:g}{kpi.unit}"
    if kpi.target:
        return kpi.target
    if kpi.target_value is not None:
        return f"{kpi.target_value:g}{kpi.unit}"
    return "—"


def _kpi_actual_text(kpi: Any, period: str) -> str:
    stats = kpi.period_stats(period)
    if stats["source"] == "monthly":
        if kpi.calc_mode == "수량산출" and stats["target_sum"]:
            return f"{stats['actual_sum']:g} / {stats['target_sum']:g}{kpi.unit}"
        if kpi.calc_mode == "진척률" and stats["last_month"]:
            return f"{stats['last_month']}월 누적 {stats['last_rate']:.1f}%"
        return f"{stats['count']}개월 평균"
    if kpi.actual:
        return kpi.actual
    if kpi.actual_value is not None:
        return f"{kpi.actual_value:g}{kpi.unit}"
    return "—"


def _delta_text(value: float | None) -> str:
    if value is None:
        return "—"
    number = round(value, 1)
    if number == 0:
        return "-"
    return f"{'▲' if number > 0 else '▼'} {number:+.1f}%p"


def _rate_cell(rate: float | None) -> dict[str, Any]:
    """달성률 셀 — 100% 이상 초록, 80% 미만 빨강."""
    cell: dict[str, Any] = {"v": "—" if rate is None else rate, "fmt": '0.0"%"', "align": "center"}
    if rate is not None:
        if rate >= 100:
            cell.update(color=GREEN, bold=True, fill=GREEN_BG)
        elif rate < 80:
            cell.update(color=RED, bold=True, fill=RED_BG)
    return cell


def _delta_cell(value: float | None) -> dict[str, Any]:
    cell: dict[str, Any] = {"v": _delta_text(value), "align": "center", "bold": bool(value)}
    if value is not None and round(value, 1) != 0:
        cell.update(color=GREEN if value > 0 else RED)
    else:
        cell.update(color=GRAY)
    return cell


def _build_kpi(wb: Workbook, employees: Sequence[Employee], opt: ExportOptions) -> None:
    widths = [11, 12] + [10] * 12 + [12]
    ws = wb.create_sheet(SHEET_NAMES[2])
    w = SheetWriter(ws, widths)
    today = opt.today

    w.title(
        "KPI · 성과평가",
        f"{opt.team_name}  |  기준일 {today.isoformat()}  |  월별 실적 → 분기·반기·연간 자동 집계 (가중치 합 100% 기준)",
    )

    # --- ① 팀 요약 --------------------------------------------------------
    w.section("① 팀 요약", "‘가중 달성률’은 연간(1~12월) 기준입니다. 기간별 값은 ② 표를 보세요.")
    w.spanned_header(
        [
            (1, 1, "이름"),
            (2, 2, "파트"),
            (3, 4, "평가 기간"),
            (5, 5, "KPI 수"),
            (6, 6, "가중치 합"),
            (7, 7, "가중 달성률"),
            (8, 8, "종합 등급"),
            (9, 15, "코멘트"),
        ]
    )
    for index, emp in enumerate(employees, start=1):
        periods = sorted({k.period for k in emp.kpis if k.period})
        weight_sum = sum(k.weight for k in emp.kpis)
        score = emp.kpi_score_for("연간")
        grade = grade_for(score)
        comment = "가중 달성률 기준" if score is not None else "KPI 미등록"
        if score is not None and score < 80:
            comment = "목표 미달 — 원인 분석·개선 과제 필요"
        w.spanned_row(
            [
                (1, 1, {"v": emp.name, "align": "center"}, "center"),
                (2, 2, {"v": emp.part or "—", "align": "center"}, "center"),
                (3, 4, {"v": _join(periods, ", ") or "—", "align": "center"}, "center"),
                (5, 5, {"v": len(emp.kpis), "align": "center"}, "center"),
                (6, 6, {"v": weight_sum, "fmt": '0"%"', "align": "center"}, "center"),
                (
                    7,
                    7,
                    {
                        "v": "—" if score is None else score,
                        "fmt": '0.0"%"',
                        "align": "center",
                    },
                    "center",
                ),
                (
                    8,
                    8,
                    {
                        "v": grade or "—",
                        "bold": True,
                        "align": "center",
                        "color": NAVY if grade in ("S", "A") else (RED if grade in ("C", "D") else INK),
                    },
                    "center",
                ),
                (9, 15, comment, "left"),
            ],
            zebra=index % 2 == 0,
        )

    # --- ② 기간별 평가 변동 ------------------------------------------------
    w.blank(10)
    w.section(
        "② 기간별 평가 변동 (분기 · 반기 · 연간)",
        "각 칸은 가중 평균 달성률(등급), 아래 줄은 직전 기간 대비 변동입니다. 1분기는 비교 대상이 없습니다.",
    )
    period_spans = [(1, 1, "이름"), (2, 2, "구분")]
    for position, period in enumerate(EVAL_PERIOD_ORDER):
        column = 3 + position
        period_spans.append((column, column, period))
    period_spans.append((3 + len(EVAL_PERIOD_ORDER), 15, "비고"))
    w.spanned_header(period_spans)
    period_start = 3
    for index, emp in enumerate(employees, start=1):
        evaluations = emp.period_evaluations()
        rate_spans: list[tuple[int, int, Any, str]] = [
            (1, 1, {"v": emp.name, "align": "center", "bold": True}, "center"),
            (2, 2, "달성률(등급)", "center"),
        ]
        delta_spans: list[tuple[int, int, Any, str]] = [
            (1, 1, "", "center"),
            (2, 2, "직전 대비", "center"),
        ]
        best = max((e for e in evaluations if e["score"] is not None), key=lambda e: e["score"], default=None)
        worst = min((e for e in evaluations if e["score"] is not None), key=lambda e: e["score"], default=None)
        for position, evaluation in enumerate(evaluations):
            column = period_start + position
            score = evaluation["score"]
            grade = evaluation["grade"]
            cell = _rate_cell(score)
            cell["v"] = "—" if score is None else f"{score:.1f}% ({grade})"
            cell.pop("fmt", None)
            rate_spans.append((column, column, cell, "center"))
            delta_spans.append((column, column, _delta_cell(evaluation["delta"]), "center"))
        note = "—"
        if best and worst and best["period"] != worst["period"]:
            note = (
                f"최고 {best['period']} {best['score']:.1f}% · "
                f"최저 {worst['period']} {worst['score']:.1f}%"
            )
        rate_spans.append((3 + len(EVAL_PERIOD_ORDER), 15, note, "left"))
        delta_spans.append((3 + len(EVAL_PERIOD_ORDER), 15, "", "left"))
        w.spanned_row(rate_spans, zebra=index % 2 == 1)
        w.spanned_row(delta_spans, zebra=index % 2 == 1)

    # --- ③ KPI 상세 -------------------------------------------------------
    w.blank(10)
    w.section(
        "③ KPI 상세 (연간 기준)",
        "달성률 100% 이상은 초록, 80% 미만은 빨강. ↓ 는 낮을수록 좋은 지표(정지시간·불량률 등)입니다.",
    )
    w.spanned_header(
        [
            (1, 1, "이름"),
            (2, 2, "측정 방식"),
            (3, 5, "KPI"),
            (6, 6, "가중치"),
            (7, 7, "목표"),
            (8, 8, "실적"),
            (9, 9, "달성률"),
            (10, 10, "등급"),
            (11, 15, "팀장 피드백"),
        ]
    )
    for emp in employees:
        if not emp.kpis:
            w.spanned_row(
                [
                    (1, 1, {"v": emp.name, "align": "center"}, "center"),
                    (2, 2, "—", "center"),
                    (3, 5, "등록된 KPI가 없습니다.", "left"),
                    (6, 6, "", "center"),
                    (7, 7, "", "center"),
                    (8, 8, "", "center"),
                    (9, 9, "", "center"),
                    (10, 10, "", "center"),
                    (11, 15, "", "left"),
                ]
            )
            continue
        for kpi in emp.kpis:
            achieve = kpi.period_achievement("연간")
            w.spanned_row(
                [
                    (1, 1, {"v": emp.name, "align": "center"}, "center"),
                    (2, 2, {"v": _kpi_mode_text(kpi), "align": "center"}, "center"),
                    (3, 5, kpi.name, "left"),
                    (6, 6, {"v": kpi.weight, "fmt": '0"%"', "align": "center"}, "center"),
                    (7, 7, {"v": _kpi_target_text(kpi, "연간"), "align": "center"}, "center"),
                    (8, 8, {"v": _kpi_actual_text(kpi, "연간"), "align": "center"}, "center"),
                    (9, 9, _rate_cell(achieve), "center"),
                    (
                        10,
                        10,
                        {
                            "v": kpi.period_grade("연간") or "—",
                            "bold": True,
                            "align": "center",
                        },
                        "center",
                    ),
                    (11, 15, kpi.feedback or "", "left"),
                ]
            )

    # --- ④ 월별 추이 -------------------------------------------------------
    w.blank(10)
    w.section(
        "④ 월별 추이 (1~12월)",
        "KPI마다 두 줄 — 위는 월 실적(진척률은 누적 진척률), 아래는 그 달의 달성률입니다.",
    )
    month_spans = [(1, 2, "팀원 · KPI"), (15, 15, "연간 달성률")]
    for month in range(1, 13):
        month_spans.insert(month, (2 + month, 2 + month, f"{month}월"))
    w.spanned_header(month_spans)
    for index, emp in enumerate(employees, start=1):
        for kpi in emp.kpis:
            rates = kpi.monthly_rates()
            if not any(rate is not None for rate in rates.values()):
                continue
            actual_spans: list[tuple[int, int, Any, str]] = [
                (1, 2, {"v": f"{emp.name} · {kpi.name}", "bold": True}, "left")
            ]
            rate_spans = [(1, 2, {"v": "   달성률", "color": GRAY}, "left")]
            for month in range(1, 13):
                row = kpi.month_of(month)
                value: Any = None
                if row is not None:
                    value = row.rate if kpi.calc_mode == "진척률" else row.actual
                actual_spans.append(
                    (2 + month, 2 + month, {"v": "" if value is None else value, "align": "center"}, "center")
                )
                rate_spans.append((2 + month, 2 + month, _rate_cell(rates.get(month)), "center"))
            annual = kpi.period_achievement("연간")
            actual_spans.append((15, 15, {"v": "", "align": "center"}, "center"))
            rate_spans.append((15, 15, _rate_cell(annual), "center"))
            w.spanned_row(actual_spans, zebra=index % 2 == 1)
            w.spanned_row(rate_spans, zebra=index % 2 == 1)

    # --- ⑤ 등급 기준 -------------------------------------------------------
    w.blank(8)
    w.section("⑤ 평가 등급 기준 (사내 규정에 맞게 수정해 사용하세요)")
    w.spanned_header([(1, 1, "등급"), (2, 4, "기준(예시)"), (5, 6, "가중 달성률"), (7, 15, "비고")])
    grade_rows = [
        ("S", "목표를 크게 초과, 팀 성과에 기여", "120% 이상", "우수자 추천 대상"),
        ("A", "목표 달성 또는 소폭 초과", "100 ~ 119%", ""),
        ("B", "목표 근접", "90 ~ 99%", "개선 과제 1건 권장"),
        ("C", "목표 미달", "80 ~ 89%", "원인 분석·코칭 필요"),
        ("D", "목표 크게 미달", "80% 미만", "직무 재배치·교육 검토"),
    ]
    for index, (grade, criteria, percent, note) in enumerate(grade_rows):
        w.spanned_row(
            [
                (1, 1, {"v": grade, "bold": True}, "center"),
                (2, 4, criteria, "left"),
                (5, 6, percent, "center"),
                (7, 15, note, "left"),
            ],
            zebra=index % 2 == 1,
        )

    w.footnote(
        "※ 측정 방식 — 진척률: 기간 내 마지막 입력 달의 누적 진척률 / "
        "월별달성률: 입력한 달들의 평균 / 수량산출: 목표 합계 대비 실적 합계(↓ 지표는 목표÷실적). "
        "월별 자료가 없는 KPI는 기존 달성률(목표·실적)을 그대로 사용합니다."
    )
    w.autofit_rows()
    w.print_setup()


# --- ④ 1on1 ----------------------------------------------------------------


def _build_one_on_one(wb: Workbook, employees: Sequence[Employee], opt: ExportOptions) -> None:
    widths = [12, 11, 13, 22, 38, 38, 34, 11, 8]
    ws = wb.create_sheet(SHEET_NAMES[3])
    w = SheetWriter(ws, widths)
    today = opt.today

    rows: list[tuple[Employee, Any]] = []
    for emp in employees:
        for log in emp.one_on_ones:
            rows.append((emp, log))
    rows.sort(key=lambda pair: to_date(pair[1].date) or date.min, reverse=True)

    w.title(
        "1on1 면담 기록부",
        f"{opt.team_name}  |  기준일 {today.isoformat()}  |  최근순  |  총 {len(rows)}건",
    )

    w.section(
        "① 면담 현황",
        "정기 1on1은 월 1회(30분) 이상을 권장합니다. 45일 이상 비면 대시보드에 우선순위로 표시됩니다.",
    )
    w.header(["이름", "총 면담", "최근 면담", "경과", "미완료 Action", "최근 주제", "", "", ""])
    w.merge(w.row - 1, 7, 9)
    for index, emp in enumerate(employees, start=1):
        latest = emp.latest_one_on_one
        gap = emp.days_since_one_on_one
        gap_cell: dict[str, Any] = {"v": f"{gap}일" if gap is not None else "—", "fmt": "@"}
        if gap is None:
            gap_cell.update(color=RED, bold=True)
        elif gap > 45:
            gap_cell.update(color=RED, bold=True)
        w.data_row(
            [
                emp.name,
                len(emp.one_on_ones),
                latest.date if latest else "기록 없음",
                gap_cell,
                len(emp.open_actions),
                _clip(latest.topic if latest else "—", 40),
                "",
                "",
                "",
            ],
            aligns={1: "center", 2: "center", 3: "center", 4: "center", 5: "center"},
            zebra=index % 2 == 0,
        )
        w.merge(w.row - 1, 6, 9)

    w.blank(10)
    w.section("② 면담 일지", "팀원이 한 말은 가능한 그대로, 팀장의 조언은 합의된 내용 중심으로 적습니다.")
    w.header(["일자", "대상", "유형", "주제", "팀원 의견 · 고민", "팀장 조언 · 합의", "Action Item", "기한", "상태"])
    for emp, log in rows:
        actions = log.action_items or []
        action_text = "\n".join(
            f"· {a.text}" + (f" ({a.status})" if a.status != "완료" else " (완료)") for a in actions
        ) or "—"
        due_text = "\n".join(a.due or "—" for a in actions) or "—"
        status_text = "\n".join(a.status for a in actions) or "—"
        if log.action_items:
            color = GREEN if all(a.status == "완료" for a in log.action_items) else (RED if any(a.is_overdue(today) for a in log.action_items) else INK)
        else:
            color = INK
        w.data_row(
            [
                {"v": log.date, "align": "center"},
                {"v": emp.name, "align": "center", "bold": True},
                {"v": log.kind, "align": "center"},
                log.topic or "—",
                log.concerns or "—",
                log.advice or "—",
                action_text,
                {"v": due_text, "align": "center"},
                {"v": status_text, "align": "center", "bold": True, "color": color},
            ],
            aligns={1: "center", 2: "center", 3: "center", 8: "center", 9: "center"},
        )

    w.blank(8)
    w.section("③ 면담 유형별 운영 팁")
    tips = [
        ("정기 1on1", "월 1회 30분. 업무 진행·부담·다음 달 목표를 확인하고, 반드시 Action Item 1건을 남깁니다."),
        ("업무 고충", "문제를 바로 해결하려 하기보다 사실 확인 → 본인 시도 → 팀장 지원 순서로 듣습니다."),
        ("커리어 상담", "1년 뒤 맡고 싶은 일을 먼저 묻고, 회사가 줄 수 있는 교육·과제를 구체적으로 제시합니다."),
        ("평가 피드백", "평가 결과보다 근거(지표·사례)를 먼저 설명하고, 다음 평가까지의 개선 1~2건을 합의합니다."),
    ]
    w.header(["유형", "운영 팁", "", "", "", "", "", "", ""])
    w.merge(w.row - 1, 2, 9)
    for index, (kind, tip) in enumerate(tips):
        w.put(w.row, 1, kind, size=9, bold=True, color=NAVY, fill=LIGHT, align="center")
        w.merge(w.row, 2, 9)
        w.put(w.row, 2, tip, size=9.5, align="left", fill=(ZEBRA if index % 2 else WHITE))
        w.row += 1

    w.footnote("※ 면담 기록은 사실과 본인 발언 위주로 남기고, 추측·평가성 표현은 피합니다(개인정보 최소 수집 원칙).")
    w.autofit_rows()
    w.print_setup()


# --- ⑤ 스킬 매트릭스 ---------------------------------------------------------


def _build_skills(wb: Workbook, employees: Sequence[Employee], opt: ExportOptions) -> None:
    names = [e.name for e in employees]
    widths = [22] + [max(14, display_width(n) + 8) for n in names] + [44]
    while len(widths) < 5:  # 소수 인원일 때 부가 표(5열)가 들어갈 자리 확보
        widths.insert(-1, 14)
    ws = wb.create_sheet(SHEET_NAMES[4])
    w = SheetWriter(ws, widths)

    w.title(
        "스킬 · 역량 매트릭스",
        f"{opt.team_name}  |  기준일 {opt.today.isoformat()}  |  숙련도 1(기초) ~ 5(전문가)",
    )

    # 역량 목록: 직무 → 언어, 처음 나온 순서 유지
    ordered: list[tuple[str, str]] = []
    for emp in employees:
        for skill in emp.skills:
            key = (skill.category, skill.name)
            if key not in ordered:
                ordered.append(key)
    ordered.sort(key=lambda k: (0 if k[0] == "직무" else 1,))

    w.section("① 역량 매트릭스", "빈 칸은 미보유. 4단계 이상은 후계자·백업 후보로 활용할 수 있습니다.")
    w.header(["역량 (구분)"] + names + ["비고"])
    for index, (category, name) in enumerate(ordered, start=1):
        values: list[Any] = [{"v": f"{name} ({category})", "align": "left"}]
        notes = []
        for emp in employees:
            match = next((s for s in emp.skills if s.name == name and s.category == category), None)
            if match:
                values.append(
                    {
                        "v": match.level,
                        "fill": LEVEL_FILL[match.level],
                        "bold": True,
                        "color": WHITE if match.level == 5 else NAVY,
                    }
                )
                if match.note:
                    notes.append(f"{emp.name}: {match.note}")
            else:
                values.append({"v": "—", "color": "B6BEC9"})
        values.append(_clip(_join(notes, " / "), 34) or "")
        w.data_row(values, aligns={i: "center" for i in range(1, len(values))}, zebra=False)
        ws.row_dimensions[w.row - 1].height = 22

    # 후계자/부재 대비 요약
    w.blank(6)
    w.section("② 백업·후계 관점 점검")
    w.header(["역량", "보유 인원", "4단계 이상", "공백 위험", "대응 방향"])
    risk_fill = {"높음": (RED_BG, RED), "중간": (AMBER_BG, AMBER), "낮음": (GREEN_BG, GREEN), "없음": (LIGHT_2, GRAY)}
    weak = 0
    for category, name in ordered:
        holders = [
            e for e in employees if any(s.name == name and s.category == category for s in e.skills)
        ]
        strong = [
            e.name
            for e in holders
            if any(s.name == name and s.category == category and s.level >= 4 for s in e.skills)
        ]
        if not strong:
            risk = "높음"
        elif len(strong) == 1:
            risk = "중간"
        else:
            risk = "낮음"
        if len(strong) <= 1:
            weak += 1
        fill, color = risk_fill[risk]
        w.data_row(
            [
                name,
                f"{len(holders)}명",
                f"{len(strong)}명" + (f" ({_join(strong, ', ')})" if strong else ""),
                {"v": risk, "fill": fill, "color": color, "bold": True, "align": "center"},
                (
                    "담당자 부재 시 대체 불가 — 교차 교육 필요"
                    if risk == "높음"
                    else ("1명 의존 — 백업 1명 지정 권장" if risk == "중간" else "현행 유지")
                ),
            ],
            aligns={1: "left", 2: "center", 3: "center", 4: "center"},
        )
    if weak:
        w.merge(w.row, 1, 5)
        w.put(
            w.row,
            1,
            f"→ 4단계 이상 보유자가 1명 이하인 역량 {weak}개. 담당자 부재 시 공정 공백 위험이 있으니 "
            "우선순위가 높은 역량부터 백업 1명을 지정하세요.",
            size=9,
            color=AMBER,
            fill=AMBER_BG,
            bold=True,
            align="left",
        )
        w.row += 1

    # 자격·교육
    w.blank(8)
    w.section("③ 자격 · 교육 이력")
    for index, emp in enumerate(employees, start=1):
        w.merge(w.row, 1, 5)
        w.put(
            w.row,
            1,
            f"{index}. {emp.name}  ({emp.emp_id} · {emp.position or '-'})",
            size=9.5,
            bold=True,
            color=NAVY,
            fill=LIGHT,
            align="left",
            indent=1,
        )
        w.row += 1
        for label, values in (
            ("자격 · 면허", emp.certificates),
            ("최근 이수 교육", emp.trainings_recent),
            ("향후 추천 교육", emp.trainings_planned),
        ):
            w.put(w.row, 1, label, size=9, bold=True, color=SLATE, fill=LIGHT, align="center")
            w.merge(w.row, 2, 5)
            w.put(w.row, 2, _join(values, "  /  ") or "—", size=9.5, align="left")
            w.row += 1
        w.blank(4)

    # 범례
    w.blank(8)
    w.section("④ 숙련도 기준")
    for level, label in SKILL_LEVELS.items():
        w.put(
            w.row,
            1,
            f"{level} · {label}",
            size=9,
            bold=True,
            fill=LEVEL_FILL[level],
            align="center",
            color=WHITE if level == 5 else NAVY,
        )
        w.merge(w.row, 2, len(widths))
        w.put(w.row, 2, _level_description(level), size=9, align="left")
        w.row += 1

    w.footnote("※ 등급 기준은 팀 합의로 조정하세요. 평가가 아니라 '누가 무엇을 할 수 있는가'를 보는 표입니다.")
    w.autofit_rows()
    w.print_setup()


def _level_description(level: int) -> str:
    return {
        1: "교육을 받았고 지시가 있으면 수행",
        2: "반복 업무는 혼자 수행, 예외 상황은 지원 필요",
        3: "일상 업무를 혼자 끝까지 수행",
        4: "어려운 상황을 해결하고 다른 사람을 가르칠 수 있음",
        5: "기준을 만들고 개선을 주도, 팀 내 최고 수준",
    }.get(level, "")


# --- ⑥ 특이사항 -------------------------------------------------------------


def _build_timeline(wb: Workbook, employees: Sequence[Employee], opt: ExportOptions) -> None:
    widths = [12, 11, 10, 26, 50, 32]
    ws = wb.create_sheet(SHEET_NAMES[5])
    w = SheetWriter(ws, widths)
    today = opt.today

    rows: list[tuple[Employee, Any]] = []
    for emp in employees:
        for note in emp.timeline:
            rows.append((emp, note))
    rows.sort(key=lambda pair: to_date(pair[1].date) or date.min, reverse=True)

    w.title(
        "특이사항 타임라인",
        f"{opt.team_name}  |  기준일 {today.isoformat()}  |  최근순  |  총 {len(rows)}건",
    )

    w.section(
        "① 기록 원칙",
        "사실(무엇이 있었나) → 영향(업무에 어떤 변화) → 후속(무엇을 하기로 했나) 순서로 한 줄씩. "
        "칭찬은 구체적으로, 지도는 행동 기준으로 적습니다.",
    )
    categories = ("칭찬", "지도", "경조사", "컨디션", "기타")
    counts: dict[str, int] = {}
    for _, note in rows:
        counts[note.category] = counts.get(note.category, 0) + 1
    summary_text = "   ·   ".join(f"{category} {counts.get(category, 0)}건" for category in categories)
    w.merge(w.row, 1, 6)
    w.put(
        w.row,
        1,
        f"구분별 건수   |   {summary_text}",
        size=10,
        bold=True,
        color=SLATE,
        fill=LIGHT,
        align="left",
        indent=1,
    )
    ws.row_dimensions[w.row].height = 26
    w.row += 1
    w.blank(8)

    w.section("② 타임라인")
    w.header(["일자", "대상", "구분", "제목", "내용", "후속 조치"])
    for index, (emp, note) in enumerate(rows, start=1):
        bg, color = CATEGORY_STYLE.get(note.category, CATEGORY_STYLE["기타"])
        w.data_row(
            [
                {"v": note.date, "align": "center"},
                {"v": emp.name, "bold": True, "align": "center"},
                {"v": note.category, "fill": bg, "color": color, "bold": True, "align": "center"},
                note.title or "—",
                note.detail or "—",
                note.follow_up or "—",
            ],
            aligns={1: "center", 2: "center", 3: "center"},
            zebra=index % 2 == 0,
        )

    w.blank(8)
    w.section("③ 관리자 메모 (직접 작성)")
    w.header(["일자", "대상", "구분", "제목", "내용", "후속 조치"])
    for _ in range(4):
        w.data_row(["", "", "", "", "", ""], height=24)

    w.footnote(
        "※ 민감정보(병명·가족사·금전 문제 등)는 업무 조정에 필요한 최소한만 적고, 접근 범위를 제한하세요."
    )
    w.autofit_rows()
    w.print_setup()


# --- 공개 API ---------------------------------------------------------------


def export_workbook(
    employees: Sequence[Employee],
    path: str | Path,
    team_name: str = "생산지원팀",
    manager: str = "신동만",
    as_of: date | None = None,
) -> Path:
    """팀원 목록으로 6시트 엑셀 관리 문서를 만들어 저장하고 경로를 돌려줍니다."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    opt = ExportOptions(team_name=team_name, manager=manager, as_of=as_of)

    ordered = sorted(employees, key=lambda e: (e.part or "힣", e.name))
    wb = Workbook()
    wb.remove(wb.active)

    _build_dashboard(wb, ordered, opt)
    _build_basic_info(wb, ordered, opt)
    _build_kpi(wb, ordered, opt)
    _build_one_on_one(wb, ordered, opt)
    _build_skills(wb, ordered, opt)
    _build_timeline(wb, ordered, opt)

    wb.properties.title = f"{team_name} 팀원 종합 관리 문서"
    wb.properties.subject = "팀원 인적사항·R&R·KPI·1on1·역량·특이사항"
    wb.properties.creator = manager
    wb.properties.description = "team-manager 프로그램으로 자동 생성된 관리 문서"
    wb.active = 0

    wb.save(path)
    return path


def export_from_store(store: Any, path: str | Path, team_name: str = "생산지원팀") -> Path:
    """EmployeeStore에서 바로 내보내기."""
    return export_workbook(store.all(), path, team_name=team_name)
