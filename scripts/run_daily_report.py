#!/usr/bin/env python3
"""일일 리포트 실행 엔트리포인트.

사용 예::

    python scripts/run_daily_report.py
    python scripts/run_daily_report.py --input data/sample_sales.csv --format xlsx
"""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from automation.config import ConfigError, Settings  # noqa: E402
from automation.reporter import (  # noqa: E402
    ReportError,
    build_excel_report,
    read_csv,
    render_text_report,
    summarize,
    write_csv_report,
    write_text_report,
)

LOGGER = logging.getLogger("automation.daily_report")
FORMATS = ("text", "csv", "xlsx")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="CSV 데이터 요약 리포트를 생성합니다.")
    parser.add_argument(
        "--input",
        default=str(PROJECT_ROOT / "data" / "sample_sales.csv"),
        help="입력 CSV 경로 (기본: data/sample_sales.csv)",
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        help="결과 저장 폴더 (기본: .env 의 AUTOMATION_REPORT_OUTPUT_DIR 또는 ./reports)",
    )
    parser.add_argument(
        "--format",
        dest="fmt",
        choices=FORMATS,
        default="text",
        help="출력 형식 (기본: text)",
    )
    parser.add_argument("--verbose", "-v", action="store_true", help="디버그 로그 출력")
    return parser.parse_args(argv)


def build_output_path(output_dir: Path, fmt: str, today: datetime | None = None) -> Path:
    stamp = (today or datetime.now()).strftime("%Y%m%d")
    return Path(output_dir) / f"daily_report_{stamp}.{fmt if fmt != 'text' else 'txt'}"


def run(args: argparse.Namespace) -> Path:
    settings = Settings.from_env(base_dir=PROJECT_ROOT)
    settings.configure_logging()
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    output_dir = Path(args.output_dir) if args.output_dir else settings.report_output_dir
    LOGGER.info("입력 파일: %s", args.input)
    LOGGER.info("출력 폴더: %s (형식: %s)", output_dir, args.fmt)

    rows = read_csv(args.input)
    summary = summarize(rows, generated_at=datetime.now())

    output_path = build_output_path(output_dir, args.fmt)
    if args.fmt == "text":
        text = render_text_report(summary)
        write_text_report(summary, output_path)
        print(text)
    elif args.fmt == "csv":
        write_csv_report(summary, output_path)
    elif args.fmt == "xlsx":
        build_excel_report(summary, rows, output_path)
    else:  # pragma: no cover - argparse 가 막지만 방어적으로 둔다
        raise ReportError(f"지원하지 않는 형식입니다: {args.fmt}")

    LOGGER.info("리포트 저장 완료: %s", output_path)
    return output_path


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        output_path = run(args)
    except (ConfigError, ReportError) as exc:
        logging.getLogger("automation.daily_report").error("리포트 생성 실패: %s", exc)
        return 1
    print(f"저장 위치: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
