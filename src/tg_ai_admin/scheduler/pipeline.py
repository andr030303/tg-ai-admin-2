"""Пайплайн публикации: поиск -> пост от LLM -> картинка -> отправка."""

from __future__ import annotations

import hashlib
import logging

import httpx

from tg_ai_admin.db.models import Task
from tg_ai_admin.db.repository import Repository
from tg_ai_admin.llm.client import LLMService
from tg_ai_admin.scheduler.publisher import Publisher
from tg_ai_admin.search.base import SearchClient, SearchError
from tg_ai_admin.search.images import Image, download_image

logger = logging.getLogger(__name__)

# Результаты работы пайплайна.
PUBLISHED_PHOTO = "published_photo"
PUBLISHED_TEXT = "published_text"
DUPLICATE = "duplicate"


def make_hash(text: str) -> str:
    """Посчитать хэш текста. Регистр и лишние пробелы не учитываем."""
    normalized = " ".join(text.lower().split())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


class PostPipeline:
    """Делает одну публикацию для задачи."""

    def __init__(
        self,
        repo: Repository,
        llm: LLMService,
        search: SearchClient,
        http: httpx.AsyncClient,
        publisher: Publisher,
        dry_run: bool = False,
    ) -> None:
        """Запомнить все части, которые нужны для публикации."""
        self.repo = repo
        self.llm = llm
        self.search = search
        self.http = http
        self.publisher = publisher
        self.dry_run = dry_run

    async def run(self, task: Task) -> str:
        """Опубликовать один пост.

        Returns:
            Одна из констант: PUBLISHED_PHOTO, PUBLISHED_TEXT или DUPLICATE.
        """
        # 1. Ищем свежую информацию и просим LLM написать пост.
        results = await self.search.search_text(task.topic)
        plan = await self.llm.plan_post(task.topic, results)

        # 2. Не публикуем один и тот же текст дважды.
        text_hash = make_hash(plan.post_text)
        if await self.repo.post_exists(task.id, text_hash):
            logger.info("Задача %s: такой пост уже был, пропускаем", task.id)
            return DUPLICATE

        # 3. Если нужна картинка — пробуем найти.
        image: Image | None = None
        if plan.need_image and plan.image_query is not None:
            image = await self.find_image(task, plan.image_query)

        # 4. Отправляем: с картинкой, а если не вышло — просто текстом.
        sent_photo = False
        if image is not None:
            sent_photo = await self.publisher.send_photo(task.chat_id, image, plan.post_text)
        if not sent_photo:
            await self.publisher.send_text(task.chat_id, plan.post_text)

        # 5. Запоминаем пост (в dry-run историю не пишем).
        if not self.dry_run:
            image_url = None
            if image is not None and sent_photo:
                image_url = image.url
            await self.repo.save_post(task.id, text_hash, image_url)

        if sent_photo:
            return PUBLISHED_PHOTO
        return PUBLISHED_TEXT

    async def find_image(self, task: Task, query: str) -> Image | None:
        """Найти первую подходящую картинку, которую ещё не использовали."""
        try:
            urls = await self.search.search_images(query)
        except SearchError:
            logger.warning("Задача %s: поиск картинок не удался", task.id)
            return None

        for url in urls[:8]:
            if await self.repo.image_used(task.id, url):
                continue
            image = await download_image(self.http, url)
            if image is not None:
                return image

        logger.info("Задача %s: подходящей картинки нет", task.id)
        return None
