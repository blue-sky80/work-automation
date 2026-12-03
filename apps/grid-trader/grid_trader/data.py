"""OHLCV CSV 읽기/쓰기.

열 이름은 대소문자·한글을 모두 받아들인다.
예) ``date,timestamp`` / ``시가,고가,저가,종가,거래량``
"""

from __future__ import annotations

import csv
import io
from datetime import datetime
from pathlib import Path
from typing import Sequence

from .models import Candle

DATE_COLUMNS = ("timestamp", "datetime", "date", "time", "일시", "날짜", "일자")
OPEN_COLUMNS = ("open", "시가")
HIGH_COLUMNS = ("high", "고가")
LOW_COLUMNS = ("low", "저가")
CLOSE_COLUMNS = ("close", "종가")
VOLUME_COLUMNS = ("volume", "거래량")


class CsvFormatError(ValueError):
    """OHLCV CSV 형식이 맞지 않을 때."""


def _find_column(fieldnames: Sequence[str], candidates: Sequence[str]) -> str | None:
    normalized = {name.strip().lower(): name for name in fieldnames}
    for candidate in candidates:
        if candidate in normalized:
            return normalized[candidate]
    return None


def _parse_date(value: str) -> datetime:
    text = value.strip()
    for fmt in (
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d",
        "%Y/%m/%d",
        "%Y%m%d",
    ):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(text)
    except ValueError as error:
        raise CsvFormatError(f"날짜 형식을 해석할 수 없습니다: {value!r}") from error


def parse_candles(rows: Sequence[dict], fieldnames: Sequence[str]) -> list[Candle]:
    """csv.DictReader 결과를 Candle 목록으로 바꾼다."""
    date_column = _find_column(fieldnames, DATE_COLUMNS)
    open_column = _find_column(fieldnames, OPEN_COLUMNS)
    high_column = _find_column(fieldnames, HIGH_COLUMNS)
    low_column = _find_column(fieldnames, LOW_COLUMNS)
    close_column = _find_column(fieldnames, CLOSE_COLUMNS)
    volume_column = _find_column(fieldnames, VOLUME_COLUMNS)

    missing = [
        name
        for name, column in (
            ("날짜(date)", date_column),
            ("시가(open)", open_column),
            ("고가(high)", high_column),
            ("저가(low)", low_column),
            ("종가(close)", close_column),
        )
        if column is None
    ]
    if missing:
        raise CsvFormatError(
            "OHLCV CSV 에 다음 열이 없습니다: " + ", ".join(missing)
            + f" (발견된 열: {', '.join(fieldnames)})"
        )

    candles: list[Candle] = []
    for line_number, row in enumerate(rows, start=2):
        if not any((value or "").strip() for value in row.values()):
            continue
        try:
            candle = Candle(
                timestamp=_parse_date(str(row[date_column])),
                open=float(str(row[open_column]).replace(",", "")),
                high=float(str(row[high_column]).replace(",", "")),
                low=float(str(row[low_column]).replace(",", "")),
                close=float(str(row[close_column]).replace(",", "")),
                volume=float(str(row[volume_column]).replace(",", "")) if volume_column else 0.0,
            )
        except (TypeError, ValueError) as error:
            raise CsvFormatError(f"{line_number}번째 줄을 읽을 수 없습니다: {error}") from error
        candles.append(candle)

    if not candles:
        raise CsvFormatError("CSV 에 데이터 행이 없습니다.")
    candles.sort(key=lambda item: item.timestamp)
    return candles


def load_candles(path: str | Path, encoding: str = "utf-8-sig") -> list[Candle]:
    """CSV 파일을 읽어 시간순 Candle 목록을 돌려준다."""
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"CSV 파일을 찾을 수 없습니다: {file_path}")
    text = file_path.read_text(encoding=encoding)
    reader = csv.DictReader(io.StringIO(text))
    fieldnames = reader.fieldnames or []
    return parse_candles(list(reader), fieldnames)


def save_candles(candles: Sequence[Candle], path: str | Path) -> Path:
    """Candle 목록을 CSV 로 저장한다(백테스트 입력 형식과 동일)."""
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    with file_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["date", "open", "high", "low", "close", "volume"])
        for candle in candles:
            writer.writerow(
                [
                    candle.timestamp.strftime("%Y-%m-%d"),
                    f"{candle.open:.2f}",
                    f"{candle.high:.2f}",
                    f"{candle.low:.2f}",
                    f"{candle.close:.2f}",
                    f"{candle.volume:.0f}",
                ]
            )
    return file_path


def synthetic_candles(
    days: int = 120,
    start_price: float = 70_000.0,
    volatility: float = 0.015,
    drift: float = 0.0,
    seed: int = 42,
    start: datetime | None = None,
) -> list[Candle]:
    """테스트·데모용 랜덤워크 OHLCV 생성(외부 네트워크 불필요)."""
    import random
    from datetime import timedelta

    if days < 2:
        raise ValueError("days 는 2 이상이어야 합니다.")
    randomizer = random.Random(seed)
    start_date = start or datetime(2025, 1, 2)
    price = float(start_price)
    candles: list[Candle] = []
    for index in range(days):
        timestamp = start_date + timedelta(days=index)
        change = randomizer.gauss(drift, volatility)
        open_price = price
        close_price = max(0.01, open_price * (1.0 + change))
        swing = abs(randomizer.gauss(0.0, volatility * 0.6))
        high_price = max(open_price, close_price) * (1.0 + swing)
        low_price = min(open_price, close_price) * max(0.01, 1.0 - swing)
        volume = round(100_000 * (1.0 + abs(change) * 10) * (0.5 + randomizer.random()))
        candles.append(
            Candle(
                timestamp=timestamp,
                open=round(open_price, 2),
                high=round(high_price, 2),
                low=round(low_price, 2),
                close=round(close_price, 2),
                volume=float(volume),
            )
        )
        price = close_price
    return candles
