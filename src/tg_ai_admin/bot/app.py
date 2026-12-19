"""Сборка всех частей и запуск бота."""

from __future__ import annotations

import logging

import httpx
from aiogram import Bot, Dispatcher

from tg_ai_admin.bot.handlers import router
from tg_ai_admin.bot.publisher import TelegramPublisher
from tg_ai_admin.bot.service import CommandService
from tg_ai_admin.config import Settings
from tg_ai_admin.db.repository import Repository
from tg_ai_admin.llm.client import LLMService, OpenAIClient
from tg_ai_admin.scheduler.pipeline import PostPipeline
from tg_ai_admin.scheduler.publisher import DryRunPublisher, Publisher
from tg_ai_admin.scheduler.service import TaskScheduler
from tg_ai_admin.search.tavily import TavilyClient

logger = logging.getLogger(__name__)

# Некоторые сайты с картинками не отдают файлы клиентам без «браузерного» User-Agent.
USER_AGENT = "Mozilla/5.0 (compatible; tg-ai-admin/0.1)"


async def run_bot(settings: Settings) -> None:
    """Создать все объекты и запустить бота (работает, пока его не остановят)."""
    bot = Bot(token=settings.bot_token)  # здесь проверяется формат токена
    repo = Repository(settings.db_path)
    await repo.connect()
    http = httpx.AsyncClient(timeout=30.0, headers={"User-Agent": USER_AGENT})

    # В режиме dry-run посты только пишутся в лог.
    publisher: Publisher
    if settings.dry_run:
        publisher = DryRunPublisher()
    else:
        publisher = TelegramPublisher(bot)

    llm_client = OpenAIClient(settings.llm_api_key, settings.llm_base_url, settings.llm_model, http)
    llm = LLMService(llm_client)
    search = TavilyClient(settings.search_api_key, http)
    pipeline = PostPipeline(repo, llm, search, http, publisher, settings.dry_run)
    scheduler = TaskScheduler(repo, pipeline, settings.timezone)
    service = CommandService(repo, llm, scheduler)

    # repo и service попадут в обработчики по имени аргумента.
    dispatcher = Dispatcher(repo=repo, service=service)
    dispatcher.include_router(router)

    scheduler.start()
    count = await scheduler.load_tasks()
    logger.info("Планировщик запущен, активных задач: %s", count)
    if settings.dry_run:
        logger.warning("Режим dry-run: посты НЕ отправляются в Telegram")

    try:
        await dispatcher.start_polling(bot)
    finally:
        scheduler.shutdown()
        await bot.session.close()
        await http.aclose()
        await repo.close()
