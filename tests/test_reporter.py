"""`automation.reporter` 단위 테스트."""

from __future__ import annotations

import csv
from datetime import datetime

import pytest

from automation.reporter import (
    ReportError,
    build_excel_report,
    read_csv,
    render_text_report,
    rows_from_mapping,
    summarize,
    write_csv_report,
    write_text_report,
)


@pytest.fixture()
def sample_rows() -> list[dict[str, str]]:
    return [
        {"지점": "강남", "상품": "스탠드", "수량": "3", "금액": "75,000"},
        {"지점": "홍대", "상품": "키보드", "수량": "5", "금액": "125,000"},
        {"지점": "판교", "상품": "허브", "수량": "2", "금액": "38,000"},
    ]


def test_read_csv_returns_rows_in_order(tmp_path):
    csv_path = tmp_path / "sales.csv"
    csv_path.write_text(
        "지점,금액\n강남,1000\n홍대,2000\n",
        encoding="utf-8-sig",
    )

    rows = read_csv(csv_path)

    assert rows == [{"지점": "강남", "금액": "1000"}, {"지점": "홍대", "금액": "2000"}]


def test_read_csv_skips_blank_lines_and_strips_values(tmp_path):
    csv_path = tmp_path / "messy.csv"
    csv_path.write_text(" 이름 , 금액 \n 가 , 10 \n\n 나 , 20 \n", encoding="utf-8")

    rows = read_csv(csv_path)

    assert rows == [{"이름": "가", "금액": "10"}, {"이름": "나", "금액": "20"}]


def test_read_csv_missing_file_raises(tmp_path):
    with pytest.raises(ReportError):
        read_csv(tmp_path / "nope.csv")


def test_read_csv_without_header_raises(tmp_path):
    csv_path = tmp_path / "empty.csv"
    csv_path.write_text("", encoding="utf-8")
    with pytest.raises(ReportError):
        read_csv(csv_path)


def test_read_csv_reads_cp949_encoded_file(tmp_path):
    csv_path = tmp_path / "korean.csv"
    csv_path.write_bytes("지점,금액\n강남,1000\n".encode("cp949"))

    rows = read_csv(csv_path)

    assert rows == [{"지점": "강남", "금액": "1000"}]


def test_summarize_counts_rows_and_columns(sample_rows):
    summary = summarize(sample_rows, generated_at=datetime(2026, 12, 2, 9, 30))

    assert summary["row_count"] == 3
    assert summary["column_count"] == 4
    assert summary["columns"] == ["지점", "상품", "수량", "금액"]
    assert summary["empty"] is False


def test_summarize_calculates_numeric_stats(sample_rows):
    summary = summarize(sample_rows)

    assert set(summary["numeric"]) == {"수량", "금액"}
    quantity = summary["numeric"]["수량"]
    assert quantity == {"count": 3, "sum": 10.0, "mean": 10 / 3, "min": 2.0, "max": 5.0}

    amount = summary["numeric"]["금액"]
    assert amount["sum"] == 238000.0
    assert amount["min"] == 38000.0
    assert amount["max"] == 125000.0
    assert amount["mean"] == pytest.approx(79333.33, rel=1e-4)


def test_summarize_excludes_mixed_text_columns(sample_rows):
    rows = sample_rows + [{"지점": "강남", "상품": "스탠드", "수량": "미정", "금액": "0"}]

    summary = summarize(rows)

    assert "수량" not in summary["numeric"]
    assert "금액" in summary["numeric"]


def test_summarize_empty_input():
    summary = summarize([])

    assert summary["row_count"] == 0
    assert summary["column_count"] == 0
    assert summary["numeric"] == {}
    assert summary["empty"] is True


def test_render_text_report_contains_key_lines(sample_rows):
    summary = summarize(sample_rows, generated_at=datetime(2026, 12, 2, 9, 30))

    text = render_text_report(summary)

    assert "데이터 요약 리포트" in text
    assert "생성 시각: 2026-12-02 09:30" in text
    assert "행 수: 3" in text
    assert "열 수: 4" in text
    assert "[금액]" in text
    assert "합계: 238,000" in text
    assert "평균: 79,333.33" in text


def test_render_text_report_handles_empty_data():
    text = render_text_report(summarize([]))

    assert "데이터가 비어 있습니다" in text


def test_render_text_report_handles_no_numeric_columns():
    text = render_text_report(summarize([{"지점": "강남", "비고": "특이사항 없음"}]))

    assert "숫자 열이 없어" in text


def test_write_text_report_creates_file(tmp_path, sample_rows):
    summary = summarize(sample_rows)
    target = tmp_path / "out" / "report.txt"

    written = write_text_report(summary, target)

    assert written == target
    assert "데이터 요약 리포트" in target.read_text(encoding="utf-8")


def test_write_csv_report_creates_readable_table(tmp_path, sample_rows):
    summary = summarize(sample_rows)
    target = tmp_path / "report.csv"

    write_csv_report(summary, target)

    with target.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.reader(handle))
    assert rows[0] == ["열", "항목", "값"]
    assert ["전체", "행 수", "3"] in rows
    assert ["금액", "합계", "238,000"] in rows


def test_build_excel_report_has_summary_and_data_sheets(tmp_path, sample_rows):
    openpyxl = pytest.importorskip("openpyxl")
    summary = summarize(sample_rows)
    target = tmp_path / "report.xlsx"

    build_excel_report(summary, sample_rows, target)

    workbook = openpyxl.load_workbook(target)
    assert workbook.sheetnames == ["요약", "데이터"]
    data_sheet = workbook["데이터"]
    assert [cell.value for cell in data_sheet[1]] == ["지점", "상품", "수량", "금액"]
    assert data_sheet.max_row == 4
    summary_sheet = workbook["요약"]
    assert [cell.value for cell in summary_sheet[1]] == ["열", "항목", "값"]


def test_rows_from_mapping_normalizes_values():
    rows = rows_from_mapping([{"a": 1, "b": None}, {"a": " x ", "b": 2.5}])

    assert rows == [{"a": "1", "b": ""}, {"a": "x", "b": "2.5"}]
