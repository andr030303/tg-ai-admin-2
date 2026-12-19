"""Загрузка настроек из .env-файла и переменных окружения."""

from __future__ import annotations

import os
from dataclasses import dataclass
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dotenv import dotenv_values

# Без этих переменных бот работать не сможет.
REQUIRED_VARIABLES = ["BOT_TOKEN", "LLM_API_KEY", "SEARCH_API_KEY"]


class ConfigError(Exception):
    """Ошибка настроек, которую покажем пользователю простым текстом."""


@dataclass
class Settings:
    """Все настройки приложения в одном месте."""

    bot_token: str
    llm_api_key: str
    llm_base_url: str
    llm_model: str
    search_api_key: str
    db_path: str
    timezone: str
    dry_run: bool
    log_level: str


def load_settings(
    env_file: str | None,
    db_path: str | None,
    dry_run: bool,
    log_level: str,
    environ: dict[str, str] | None = None,
) -> Settings:
    """Собрать настройки.

    Приоритет: переменные окружения важнее, чем .env-файл.

    Args:
        env_file: Путь к .env-файлу или None.
        db_path: Путь к БД из командной строки или None.
        dry_run: Режим без реальной отправки постов.
        log_level: Уровень логирования.
        environ: Переменные окружения (по умолчанию настоящие, нужно для тестов).

    Returns:
        Готовые настройки.

    Raises:
        ConfigError: Нет файла, нет обязательной переменной или неверный часовой пояс.
    """
    values: dict[str, str] = {}

    # 1. Читаем .env-файл, если он указан.
    if env_file is not None:
        if not os.path.isfile(env_file):
            raise ConfigError(f"Файл окружения не найден: {env_file}")
        for key, value in dotenv_values(env_file).items():
            if value is not None:
                values[key] = value

    # 2. Поверх кладём переменные окружения.
    if environ is None:
        environ = dict(os.environ)
    values.update(environ)

    # 3. Проверяем обязательные переменные.
    missing = []
    for name in REQUIRED_VARIABLES:
        if not values.get(name, "").strip():
            missing.append(name)
    if missing:
        raise ConfigError(
            "Не заданы обязательные переменные: "
            + ", ".join(missing)
            + ". Заполните их в .env (см. .env.example)."
        )

    # 4. Проверяем часовой пояс.
    timezone = values.get("TIMEZONE", "").strip() or "UTC"
    try:
        ZoneInfo(timezone)
    except (ZoneInfoNotFoundError, ValueError) as error:
        raise ConfigError(f"Неизвестный часовой пояс: {timezone}") from error

    # 5. Путь к БД: аргумент командной строки > DB_PATH > значение по умолчанию.
    final_db_path = db_path or values.get("DB_PATH", "").strip() or "tg_ai_admin.sqlite3"

    return Settings(
        bot_token=values["BOT_TOKEN"].strip(),
        llm_api_key=values["LLM_API_KEY"].strip(),
        llm_base_url=values.get("LLM_BASE_URL", "").strip() or "https://api.openai.com/v1",
        llm_model=values.get("LLM_MODEL", "").strip() or "gpt-4o-mini",
        search_api_key=values["SEARCH_API_KEY"].strip(),
        db_path=final_db_path,
        timezone=timezone,
        dry_run=dry_run,
        log_level=log_level,
    )
