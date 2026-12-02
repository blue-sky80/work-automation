"""`automation.config` 단위 테스트."""

from __future__ import annotations

from pathlib import Path

import pytest

from automation.config import ConfigError, Settings


def test_defaults_when_env_is_empty(tmp_path):
    settings = Settings.from_env(env={}, base_dir=tmp_path)

    assert settings.report_output_dir == tmp_path / "reports"
    assert settings.log_level == "INFO"
    assert settings.timezone == "Asia/Seoul"
    assert settings.requests_timeout == 10.0
    assert settings.external_api_url is None
    assert settings.external_api_key is None


def test_reads_values_from_env(tmp_path):
    settings = Settings.from_env(
        env={
            "AUTOMATION_REPORT_OUTPUT_DIR": "output/daily",
            "AUTOMATION_LOG_LEVEL": "debug",
            "AUTOMATION_TIMEZONE": "UTC",
            "AUTOMATION_REQUESTS_TIMEOUT": "3.5",
            "EXTERNAL_API_URL": "https://example.org",
            "EXTERNAL_API_KEY": "secret",
        },
        base_dir=tmp_path,
    )

    assert settings.report_output_dir == tmp_path / "output" / "daily"
    assert settings.log_level == "DEBUG"
    assert settings.timezone == "UTC"
    assert settings.requests_timeout == 3.5
    assert settings.external_api_url == "https://example.org"
    assert settings.external_api_key == "secret"


def test_absolute_output_dir_is_kept(tmp_path):
    absolute = tmp_path / "abs"
    settings = Settings.from_env(
        env={"AUTOMATION_REPORT_OUTPUT_DIR": str(absolute)},
        base_dir=Path("/somewhere/else"),
    )

    assert settings.report_output_dir == absolute


def test_invalid_log_level_raises():
    with pytest.raises(ConfigError):
        Settings.from_env(env={"AUTOMATION_LOG_LEVEL": "LOUD"})


def test_invalid_timeout_raises():
    with pytest.raises(ConfigError):
        Settings.from_env(env={"AUTOMATION_REQUESTS_TIMEOUT": "0"})

    with pytest.raises(ConfigError):
        Settings.from_env(env={"AUTOMATION_REQUESTS_TIMEOUT": "abc"})


def test_loads_dotenv_file(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text(
        "AUTOMATION_LOG_LEVEL=WARNING\nAUTOMATION_REPORT_OUTPUT_DIR=./from_env_file\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("AUTOMATION_LOG_LEVEL", raising=False)
    monkeypatch.delenv("AUTOMATION_REPORT_OUTPUT_DIR", raising=False)

    settings = Settings.from_env(base_dir=tmp_path)

    assert settings.log_level == "WARNING"
    assert settings.report_output_dir == tmp_path / "from_env_file"
