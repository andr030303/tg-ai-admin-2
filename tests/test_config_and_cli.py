"""Тест 5: настройки и командная строка."""

from __future__ import annotations

from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from tg_ai_admin import cli
from tg_ai_admin.config import ConfigError, load_settings
from tg_ai_admin.scheduler.cron import InvalidCronError, parse_cron

FULL_ENV = {"BOT_TOKEN": "1:abc", "LLM_API_KEY": "k", "SEARCH_API_KEY": "s"}


def test_all_missing_variables_are_listed() -> None:
    with pytest.raises(ConfigError) as error:
        load_settings(None, None, False, "INFO", environ={})
    message = str(error.value)
    assert "BOT_TOKEN" in message
    assert "LLM_API_KEY" in message
    assert "SEARCH_API_KEY" in message


def test_blank_variable_counts_as_missing() -> None:
    env = dict(FULL_ENV)
    env["BOT_TOKEN"] = "   "
    with pytest.raises(ConfigError, match="BOT_TOKEN"):
        load_settings(None, None, False, "INFO", environ=env)


def test_env_file_is_read_and_environment_wins(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "BOT_TOKEN=file\nLLM_API_KEY=file\nSEARCH_API_KEY=file\nTIMEZONE=Europe/Berlin\n"
    )
    settings = load_settings(str(env_file), None, True, "DEBUG", environ={"BOT_TOKEN": "env"})
    assert settings.bot_token == "env"  # переменная окружения важнее файла
    assert settings.llm_api_key == "file"
    assert settings.timezone == "Europe/Berlin"
    assert settings.dry_run is True


def test_cli_db_path_wins_and_defaults_work() -> None:
    env = dict(FULL_ENV)
    env["DB_PATH"] = "env.db"
    settings = load_settings(None, "cli.db", False, "INFO", environ=env)
    assert settings.db_path == "cli.db"
    assert settings.llm_model == "gpt-4o-mini"
    assert settings.timezone == "UTC"


def test_unknown_timezone_is_config_error() -> None:
    env = dict(FULL_ENV)
    env["TIMEZONE"] = "Mars/Base"
    with pytest.raises(ConfigError, match="часовой пояс"):
        load_settings(None, None, False, "INFO", environ=env)


def test_missing_env_file_is_config_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="не найден"):
        load_settings(str(tmp_path / "nope.env"), None, False, "INFO", environ=FULL_ENV)


def test_parser_reads_flags() -> None:
    args = cli.build_parser().parse_args(
        ["--db-path", "x.db", "--env-file", "e.env", "--dry-run", "--log-level", "debug"]
    )
    assert args.db_path == "x.db"
    assert args.env_file == "e.env"
    assert args.dry_run is True
    assert args.log_level == "DEBUG"


def test_parser_rejects_unknown_log_level() -> None:
    with pytest.raises(SystemExit) as error:
        cli.build_parser().parse_args(["--log-level", "LOUD"])
    assert error.value.code == 2


def test_main_shows_friendly_message_without_traceback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for name in ["BOT_TOKEN", "LLM_API_KEY", "SEARCH_API_KEY", "DB_PATH", "TIMEZONE"]:
        monkeypatch.delenv(name, raising=False)
    empty_env = tmp_path / "empty.env"
    empty_env.write_text("")
    assert cli.main(["--env-file", str(empty_env)]) == 2
    error_text = capsys.readouterr().err
    assert "Ошибка конфигурации" in error_text
    assert "BOT_TOKEN" in error_text
    assert "Traceback" not in error_text


def test_main_reports_missing_env_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["--env-file", str(tmp_path / "missing.env")]) == 2
    assert "не найден" in capsys.readouterr().err


def test_cron_validation() -> None:
    tz = ZoneInfo("UTC")
    assert parse_cron("0 12 * * *", tz) is not None
    for bad in ["every day", "61 * * * *", "* * * *"]:
        with pytest.raises(InvalidCronError):
            parse_cron(bad, tz)
