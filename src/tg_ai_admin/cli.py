"""Командная строка: аргументы, логирование, запуск."""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys

from aiogram.exceptions import TelegramUnauthorizedError
from aiogram.utils.token import TokenValidationError

from tg_ai_admin.bot.app import run_bot
from tg_ai_admin.config import ConfigError, load_settings


def build_parser() -> argparse.ArgumentParser:
    """Описать аргументы командной строки."""
    parser = argparse.ArgumentParser(
        prog="tg-ai-admin",
        description="Telegram-бот: AI-администратор каналов.",
    )
    parser.add_argument("--db-path", default=None, help="путь к файлу SQLite")
    parser.add_argument("--env-file", default=None, help="путь к .env (по умолчанию ./.env)")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="тестовый прогон: посты не отправляются, а пишутся в лог",
    )
    parser.add_argument(
        "--log-level",
        type=str.upper,
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
        help="уровень логов",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Точка входа программы.

    Returns:
        Код выхода: 0 — всё хорошо, 2 — ошибка настроек.
    """
    args = build_parser().parse_args(argv)

    # Если .env не указан явно, но лежит рядом — используем его.
    env_file: str | None = args.env_file
    if env_file is None and os.path.isfile(".env"):
        env_file = ".env"

    try:
        settings = load_settings(env_file, args.db_path, args.dry_run, args.log_level)
    except ConfigError as error:
        print(f"Ошибка конфигурации: {error}", file=sys.stderr)
        return 2

    logging.basicConfig(
        level=settings.log_level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    try:
        asyncio.run(run_bot(settings))
    except KeyboardInterrupt:
        return 0
    except (TokenValidationError, TelegramUnauthorizedError):
        print("Ошибка конфигурации: BOT_TOKEN недействителен.", file=sys.stderr)
        return 2
    return 0
