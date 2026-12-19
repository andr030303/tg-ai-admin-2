"""Отправка постов в Telegram."""

from __future__ import annotations

import logging

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import BufferedInputFile

from tg_ai_admin.scheduler.publisher import Publisher
from tg_ai_admin.search.images import Image

logger = logging.getLogger(__name__)


class TelegramPublisher(Publisher):
    """Публикует посты через бота."""

    def __init__(self, bot: Bot) -> None:
        """Запомнить бота."""
        self.bot = bot

    async def send_text(self, chat_id: int, text: str) -> None:
        """Отправить текстовое сообщение в канал."""
        await self.bot.send_message(chat_id, text)

    async def send_photo(self, chat_id: int, image: Image, caption: str) -> bool:
        """Отправить фото. Если Telegram его не принял, вернёт False."""
        photo = BufferedInputFile(image.data, filename="image.jpg")
        try:
            await self.bot.send_photo(chat_id, photo, caption=caption)
        except TelegramBadRequest as error:
            logger.warning("Telegram не принял фото: %s", error)
            return False
        return True
