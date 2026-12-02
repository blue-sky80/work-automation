"""CSV/데이터 요약 리포트 생성 모듈.

표 형식(CSV) 데이터를 읽어 숫자 열의 합계·평균·최소·최대를 계산하고,
사람이 읽기 쉬운 텍스트 리포트 또는 CSV/엑셀 파일로 내보냅니다.
"""

from __future__ import annotations

import csv
import io
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

DATETIME_FORMAT = "%Y-%m-%d %H:%M"


class ReportError(Exception):
    """리포트 생성 중 문제가 생겼을 때 발생합니다."""


# ---------------------------------------------------------------------------
# 입력
# ---------------------------------------------------------------------------
def read_csv(
    path: str | Path,
    *,
    encoding: str = "utf-8-sig",
) -> list[dict[str, str]]:
    """CSV 파일을 딕셔너리 목록으로 읽습니다.

    엑셀에서 저장한 CSV(UTF-8 BOM 포함)도 읽을 수 있도록 기본 인코딩은
    `utf-8-sig` 입니다. 파일이 없거나 헤더가 없으면 `ReportError` 를 냅니다.
    """
    file_path = Path(path)
    if not file_path.is_file():
        raise ReportError(f"입력 파일을 찾을 수 없습니다: {file_path}")

    try:
        text = file_path.read_text(encoding=encoding)
    except UnicodeDecodeError:
        # EUC-KR 로 저장된 CSV(국내 업무용 프로그램에서 흔함) 대응
        try:
            text = file_path.read_text(encoding="cp949")
        except UnicodeDecodeError as exc:
            raise ReportError(
                f"파일 인코딩을 읽을 수 없습니다(UTF-8/CP949 시도): {file_path}"
            ) from exc

    reader = csv.DictReader(io.StringIO(text))
    fieldnames = [name.strip() for name in (reader.fieldnames or []) if name and name.strip()]
    if not fieldnames:
        raise ReportError(f"헤더(첫 줄)가 없는 CSV 입니다: {file_path}")

    rows: list[dict[str, str]] = []
    for raw in reader:
        row = {}
        for key, value in raw.items():
            if key is None:  # 헤더보다 값이 많은 줄
                continue
            row[key.strip()] = (value or "").strip()
        if any(value for value in row.values()):  # 빈 줄 건너뛰기
            rows.append(row)
    return rows


def rows_from_mapping(mapping: Iterable[Mapping[str, Any]]) -> list[dict[str, str]]:
    """임의의 매핑 목록을 문자열 기반 행 목록으로 정규화합니다."""
    return [
        {str(key).strip(): ("" if value is None else str(value).strip()) for key, value in row.items()}
        for row in mapping
    ]


# ---------------------------------------------------------------------------
# 계산
# ---------------------------------------------------------------------------
def _to_number(value: Any) -> float | None:
    """값을 숫자로 변환합니다. 숫자가 아니면 `None`."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if not text:
        return None
    text = text.replace(",", "").replace(" ", "")
    try:
        return float(text)
    except ValueError:
        return None


def _column_names(rows: Sequence[Mapping[str, Any]]) -> list[str]:
    names: list[str] = []
    for row in rows:
        for key in row.keys():
            if key not in names:
                names.append(str(key))
    return names


def summarize(
    rows: Iterable[Mapping[str, Any]],
    *,
    generated_at: datetime | None = None,
) -> dict[str, Any]:
    """행 목록을 요약합니다.

    반환 구조::

        {
          "row_count": 3,
          "column_count": 2,
          "columns": ["지점", "금액"],
          "numeric": {"금액": {"count": 3, "sum": 900.0, "mean": 300.0,
                              "min": 100.0, "max": 500.0}},
          "generated_at": datetime,
          "empty": False,
        }

    모든 값이 숫자로 해석되는 열만 `numeric` 에 들어갑니다.
    """
    data = rows_from_mapping(rows)
    columns = _column_names(data)
    numeric: dict[str, dict[str, float | int]] = {}

    for column in columns:
        parsed = [_to_number(row.get(column)) for row in data]
        numbers = [value for value in parsed if value is not None]
        non_empty = [1 for row in data if str(row.get(column, "")).strip()]
        # 비어 있지 않은 값이 모두 숫자일 때만 숫자 열로 본다.
        if numbers and len(numbers) == len(non_empty):
            total = sum(numbers)
            numeric[column] = {
                "count": len(numbers),
                "sum": total,
                "mean": total / len(numbers),
                "min": min(numbers),
                "max": max(numbers),
            }

    return {
        "row_count": len(data),
        "column_count": len(columns),
        "columns": columns,
        "numeric": numeric,
        "generated_at": generated_at or datetime.now(),
        "empty": not data,
    }


# ---------------------------------------------------------------------------
# 출력
# ---------------------------------------------------------------------------
def _format_number(value: float) -> str:
    """1000 단위 구분과 불필요한 소수점 제거."""
    rounded = round(float(value), 2)
    if rounded == int(rounded):
        return f"{int(rounded):,}"
    return f"{rounded:,.2f}"


def render_text_report(summary: Mapping[str, Any]) -> str:
    """요약 결과를 사람이 읽는 텍스트로 만듭니다."""
    generated_at = summary.get("generated_at")
    if isinstance(generated_at, datetime):
        stamp = generated_at.strftime(DATETIME_FORMAT)
    else:
        stamp = str(generated_at or "-")

    lines: list[str] = [
        "=== 데이터 요약 리포트 ===",
        f"생성 시각: {stamp}",
        f"행 수: {summary.get('row_count', 0):,}",
        f"열 수: {summary.get('column_count', 0)}",
    ]
    columns = list(summary.get("columns") or [])
    if columns:
        lines.append(f"열 목록: {', '.join(str(name) for name in columns)}")

    if summary.get("empty"):
        lines.append("")
        lines.append("(데이터가 비어 있습니다)")
        return "\n".join(lines)

    numeric = summary.get("numeric") or {}
    if not numeric:
        lines.append("")
        lines.append("(숫자 열이 없어 집계를 생략했습니다)")
        return "\n".join(lines)

    for column, stats in numeric.items():
        lines.append("")
        lines.append(f"[{column}]")
        lines.append(f"  값 개수: {stats['count']:,}")
        lines.append(f"  합계: {_format_number(stats['sum'])}")
        lines.append(f"  평균: {_format_number(stats['mean'])}")
        lines.append(f"  최소: {_format_number(stats['min'])}")
        lines.append(f"  최대: {_format_number(stats['max'])}")
    return "\n".join(lines)


def write_text_report(
    summary: Mapping[str, Any],
    path: str | Path,
    *,
    encoding: str = "utf-8",
) -> Path:
    """텍스트 리포트를 파일로 저장하고 경로를 돌려줍니다."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(render_text_report(summary) + "\n", encoding=encoding)
    return target


def _summary_rows(summary: Mapping[str, Any]) -> list[tuple[str, str, str]]:
    rows: list[tuple[str, str, str]] = [
        ("전체", "행 수", str(summary.get("row_count", 0))),
        ("전체", "열 수", str(summary.get("column_count", 0))),
        ("전체", "열 목록", ", ".join(str(c) for c in (summary.get("columns") or []))),
    ]
    for column, stats in (summary.get("numeric") or {}).items():
        rows.extend(
            [
                (str(column), "값 개수", str(stats["count"])),
                (str(column), "합계", _format_number(stats["sum"])),
                (str(column), "평균", _format_number(stats["mean"])),
                (str(column), "최소", _format_number(stats["min"])),
                (str(column), "최대", _format_number(stats["max"])),
            ]
        )
    return rows


def write_csv_report(
    summary: Mapping[str, Any],
    path: str | Path,
    *,
    encoding: str = "utf-8-sig",
) -> Path:
    """요약 결과를 CSV 표로 저장합니다(엑셀에서 바로 열리도록 BOM 포함)."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding=encoding, newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["열", "항목", "값"])
        writer.writerows(_summary_rows(summary))
    return target


def build_excel_report(
    summary: Mapping[str, Any],
    rows: Iterable[Mapping[str, Any]],
    path: str | Path,
) -> Path:
    """요약과 원본 데이터를 시트 두 개로 나눈 엑셀 파일을 만듭니다."""
    try:
        from openpyxl import Workbook
    except ImportError as exc:  # pragma: no cover - 의존성 미설치
        raise ReportError("엑셀 리포트에는 openpyxl 이 필요합니다.") from exc

    data = rows_from_mapping(rows)
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)

    workbook = Workbook()
    summary_sheet = workbook.active
    summary_sheet.title = "요약"
    summary_sheet.append(["열", "항목", "값"])
    for row in _summary_rows(summary):
        summary_sheet.append(list(row))

    data_sheet = workbook.create_sheet("데이터")
    columns = list(summary.get("columns") or _column_names(data))
    data_sheet.append(columns)
    for row in data:
        data_sheet.append([row.get(column, "") for column in columns])

    workbook.save(target)
    return target
