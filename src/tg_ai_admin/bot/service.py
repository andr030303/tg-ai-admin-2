"""Выполнение команд пользователя. Не зависит от aiogram, поэтому легко тестируется."""

from __future__ import annotations

import logging
from zoneinfo import ZoneInfo

from tg_ai_admin.db.models import Channel, Task
from tg_ai_admin.db.repository import ChannelNotFoundError, Repository
from tg_ai_admin.llm.client import LLMError, LLMService
from tg_ai_admin.llm.schemas import Action, ParsedCommand
from tg_ai_admin.scheduler.cron import InvalidCronError, parse_cron
from tg_ai_admin.scheduler.service import TaskScheduler

logger = logging.getLogger(__name__)

LLM_ERROR_TEXT = "Не получилось разобрать запрос. Попробуйте сформулировать иначе или позже."
NO_CHANNELS_TEXT = (
    "У вас пока нет подключённых каналов. Добавьте меня администратором в свой канал "
    "(с правом публикации) — и я его запомню."
)


def find_channel(channels: list[Channel], title: str | None) -> Channel | None:
    """Найти канал пользователя по названию (регистр не важен)."""
    if title is None:
        # Название не назвали: если канал один, берём его.
        if len(channels) == 1:
            return channels[0]
        return None

    needle = title.strip().lower()
    for channel in channels:
        if channel.title.lower() == needle:
            return channel

    # Точного совпадения нет — ищем часть названия, но только если вариант один.
    matches = [channel for channel in channels if needle in channel.title.lower()]
    if len(matches) == 1:
        return matches[0]
    return None


def format_task(task: Task) -> str:
    """Описать задачу одной строкой."""
    state = "активна" if task.active else "на паузе"
    return f"#{task.number} [{state}] «{task.channel_title}»: {task.topic} (cron: {task.cron})"


class CommandService:
    """Превращает текст пользователя в действия."""

    def __init__(self, repo: Repository, llm: LLMService, scheduler: TaskScheduler) -> None:
        """Запомнить базу, LLM и планировщик."""
        self.repo = repo
        self.llm = llm
        self.scheduler = scheduler

    async def handle_text(self, user_id: int, text: str) -> str:
        """Обработать сообщение пользователя и вернуть текст ответа."""
        # В LLM отправляем только каналы ЭТОГО пользователя.
        channels = await self.repo.get_channels(user_id)
        try:
            command = await self.llm.parse_command(text[:2000], channels)
        except LLMError:
            logger.exception("Не удалось разобрать команду")
            return LLM_ERROR_TEXT

        if command.action == Action.CREATE_TASK:
            return await self.create_task(user_id, channels, command)
        if command.action == Action.LIST_TASKS:
            return await self.list_tasks(user_id)
        if command.action == Action.SHOW_STATS:
            return await self.show_stats(user_id)
        if command.action == Action.PAUSE_TASK and command.task_number is not None:
            return await self.set_active(user_id, command.task_number, False)
        if command.action == Action.RESUME_TASK and command.task_number is not None:
            return await self.set_active(user_id, command.task_number, True)
        if command.action == Action.DELETE_TASK and command.task_number is not None:
            return await self.delete_task(user_id, command.task_number)
        return command.reply_to_user or "Не понял запрос. Что нужно сделать?"

    async def create_task(
        self, user_id: int, channels: list[Channel], command: ParsedCommand
    ) -> str:
        """Создать задачу публикации."""
        if len(channels) == 0:
            return NO_CHANNELS_TEXT

        channel = find_channel(channels, command.channel_title)
        if channel is None:
            names = ", ".join("«" + c.title + "»" for c in channels)
            return f"Не понял, какой канал. Ваши каналы: {names}. Укажите название."

        if command.topic is None or command.cron is None:
            return command.reply_to_user or "Уточните тему и расписание."

        # Проверяем cron заранее, чтобы не сохранять в базу мусор.
        try:
            parse_cron(command.cron, ZoneInfo("UTC"))
        except InvalidCronError:
            return "Не удалось разобрать расписание. Напишите, например: «каждый день в 12:00»."

        try:
            task = await self.repo.create_task(
                user_id, channel.chat_id, command.topic, command.cron
            )
        except ChannelNotFoundError:
            return "Этот канал недоступен для вашего аккаунта."

        self.scheduler.add_task(task)
        return "✅ Задача создана: " + format_task(task)

    async def list_tasks(self, user_id: int) -> str:
        """Показать задачи пользователя."""
        tasks = await self.repo.get_tasks(user_id)
        if len(tasks) == 0:
            return "У вас пока нет задач."
        lines = [format_task(task) for task in tasks]
        return "Ваши задачи:\n" + "\n".join(lines)

    async def show_stats(self, user_id: int) -> str:
        """Показать статистику каналов пользователя."""
        channels = await self.repo.get_channels(user_id)
        if len(channels) == 0:
            return NO_CHANNELS_TEXT

        lines = ["📊 Статистика ваших каналов:\n"]
        for ch in channels:
            lines.append(
                f"📢 «{ch.title}»\n"
                f" • Подписчиков: {ch.subscribers_count}\n"
                f" • Просмотров: {ch.total_views}\n"
                f" • Комментариев: {ch.total_comments}\n"
            )
        return "\n".join(lines)

    async def set_active(self, user_id: int, number: int, active: bool) -> str:
        """Поставить задачу на паузу или возобновить."""
        task = await self.repo.set_active(user_id, number, active)
        if task is None:
            return f"Задача #{number} не найдена."
        if active:
            self.scheduler.add_task(task)
            return f"▶️ Задача #{number} возобновлена."
        self.scheduler.remove_task(task.id)
        return f"⏸ Задача #{number} на паузе."

    async def delete_task(self, user_id: int, number: int) -> str:
        """Удалить задачу."""
        task = await self.repo.delete_task(user_id, number)
        if task is None:
            return f"Задача #{number} не найдена."
        self.scheduler.remove_task(task.id)
        return f"🗑 Задача #{number} удалена."
