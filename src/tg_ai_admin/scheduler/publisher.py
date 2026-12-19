"""Отправка постов. Есть настоящая (Telegram) и пробная (dry-run) версии."""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod

from tg_ai_admin.search.images import Image

logger = logging.getLogger(__name__)


class Publisher(ABC):
    """Интерфейс отправителя постов."""

    @abstractmethod
    async def send_text(self, chat_id: int, text: str) -> None:
        """Отправить текстовое сообщение."""

    @abstractmethod
    async def send_photo(self, chat_id: int, image: Image, caption: str) -> bool:
        """Отправить фото с подписью.

        Returns:
            True, если фото отправлено; False, если Telegram его не принял.
        """


class DryRunPublisher(Publisher):
    """Ничего не отправляет, только пишет в лог (режим --dry-run)."""

    async def send_text(self, chat_id: int, text: str) -> None:
        """Записать текстовый пост в лог."""
        logger.info("[dry-run] чат %s, текст: %s", chat_id, text)

    async def send_photo(self, chat_id: int, image: Image, caption: str) -> bool:
        """Записать пост с картинкой в лог."""
        logger.info("[dry-run] чат %s, фото %s, подпись: %s", chat_id, image.url, caption)
        return True
