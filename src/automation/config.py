"""설정 로더.

`.env` 파일과 프로세스 환경변수에서 값을 읽어 `Settings` 로 만들어 줍니다.
접두사는 `AUTOMATION_` 이며, 값이 없으면 안전한 기본값을 사용합니다.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

try:  # python-dotenv 는 필수 의존성이지만, 없어도 환경변수만으로 동작하게 둔다.
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - 설치 환경 문제
    load_dotenv = None  # type: ignore[assignment]

PREFIX = "AUTOMATION_"
VALID_LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")


class ConfigError(ValueError):
    """설정값이 올바르지 않을 때 발생합니다."""


@dataclass(frozen=True)
class Settings:
    """애플리케이션 설정."""

    report_output_dir: Path = Path("./reports")
    log_level: str = "INFO"
    timezone: str = "Asia/Seoul"
    requests_timeout: float = 10.0
    external_api_url: str | None = None
    external_api_key: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "report_output_dir", Path(self.report_output_dir))
        level = str(self.log_level).upper()
        if level not in VALID_LOG_LEVELS:
            raise ConfigError(
                f"로그 레벨이 올바르지 않습니다: {self.log_level!r} "
                f"(가능한 값: {', '.join(VALID_LOG_LEVELS)})"
            )
        object.__setattr__(self, "log_level", level)

        try:
            timeout = float(self.requests_timeout)
        except (TypeError, ValueError) as exc:
            raise ConfigError(
                f"요청 타임아웃은 숫자여야 합니다: {self.requests_timeout!r}"
            ) from exc
        if timeout <= 0:
            raise ConfigError(f"요청 타임아웃은 0보다 커야 합니다: {timeout}")
        object.__setattr__(self, "requests_timeout", timeout)

        if not str(self.timezone).strip():
            raise ConfigError("타임존이 비어 있습니다.")

    @classmethod
    def from_env(
        cls,
        env: Mapping[str, str] | None = None,
        *,
        env_file: str | Path | None = ".env",
        base_dir: str | Path | None = None,
        load_env_file: bool = True,
    ) -> "Settings":
        """환경변수에서 설정을 만듭니다.

        Args:
            env: 사용할 환경변수 매핑. 지정하면 이 값만 사용합니다(테스트용).
            env_file: 읽을 `.env` 경로. `None` 이면 읽지 않습니다.
            base_dir: 상대 경로의 기준 디렉터리. 기본값은 현재 작업 디렉터리.
            load_env_file: `False` 면 `.env` 를 읽지 않습니다.
        """
        if env is not None:
            source: Mapping[str, str] = env
        else:
            if load_env_file and env_file is not None and load_dotenv is not None:
                path = Path(env_file)
                if base_dir is not None and not path.is_absolute():
                    path = Path(base_dir) / path
                if path.is_file():
                    load_dotenv(path, override=False)
            source = os.environ

        base = Path(base_dir) if base_dir is not None else Path.cwd()
        raw_output_dir = source.get(f"{PREFIX}REPORT_OUTPUT_DIR", "").strip()
        output_dir = Path(raw_output_dir) if raw_output_dir else Path("reports")
        if not output_dir.is_absolute():
            output_dir = base / output_dir

        return cls(
            report_output_dir=output_dir,
            log_level=source.get(f"{PREFIX}LOG_LEVEL", "INFO"),
            timezone=source.get(f"{PREFIX}TIMEZONE", "Asia/Seoul"),
            requests_timeout=source.get(f"{PREFIX}REQUESTS_TIMEOUT", "10"),
            external_api_url=(source.get("EXTERNAL_API_URL") or "").strip() or None,
            external_api_key=(source.get("EXTERNAL_API_KEY") or "").strip() or None,
        )

    def configure_logging(self) -> None:
        """설정된 레벨로 기본 로깅을 초기화합니다."""
        logging.basicConfig(
            level=getattr(logging, self.log_level),
            format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        )
