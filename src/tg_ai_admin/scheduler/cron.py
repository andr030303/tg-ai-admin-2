"""Проверка cron-выражений."""

from __future__ import annotations

from datetime import tzinfo

from apscheduler.triggers.cron import CronTrigger


class InvalidCronError(Exception):
    """Cron-выражение написано неверно."""


def parse_cron(expression: str, timezone: tzinfo) -> CronTrigger:
    """Превратить строку вида ``0 12 * * *`` в триггер планировщика.

    Raises:
        InvalidCronError: Выражение не удалось разобрать.
    """
    try:
        trigger: CronTrigger = CronTrigger.from_crontab(expression, timezone=timezone)
    except ValueError as error:
        raise InvalidCronError(f"Неверный cron: {expression}") from error
    return trigger
