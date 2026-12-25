"""Обработчики сообщений и событий Telegram.

Объекты ``repo`` и ``service`` aiogram подставляет сам (см. ``Dispatcher`` в app.py).
"""

from __future__ import annotations

import logging

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import CommandStart
from aiogram.types import (
    ChatMemberAdministrator,
    ChatMemberBanned,
    ChatMemberLeft,
    ChatMemberUpdated,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    WebAppInfo,
)

from tg_ai_admin.bot.service import CommandService
from tg_ai_admin.db.repository import Repository

logger = logging.getLogger(__name__)

router = Router()

WELCOME_TEXT = (
    "Привет! Я AI-администратор ваших Telegram-каналов.\n\n"
    "1. Добавьте меня администратором в свой канал (с правом публикации).\n"
    "2. Напишите мне, что и когда публиковать, например:\n"
    "«Каждый день в 12:00 пости в канал «Котики» новости про животных с картинкой».\n"
    "Ещё можно: «покажи мои задачи», «поставь задачу 1 на паузу», "
    "«возобнови задачу 1», «удали задачу 1»."
)


@router.my_chat_member()
async def on_my_chat_member(event: ChatMemberUpdated, bot: Bot, repo: Repository) -> None:
    """Бота добавили в канал или убрали из него: обновляем привязку каналов."""
    if event.chat.type != ChatType.CHANNEL:
        return

    member = event.new_chat_member

    # Бота удалили из канала — забываем канал.
    if isinstance(member, ChatMemberLeft | ChatMemberBanned):
        await repo.remove_channel(event.chat.id)
        return

    # Нас интересует только случай, когда бота сделали администратором.
    if not isinstance(member, ChatMemberAdministrator):
        return

    owner_id = event.from_user.id  # тот, кто добавил бота, становится владельцем
    title = event.chat.title or str(event.chat.id)
    await repo.add_channel(event.chat.id, owner_id, title)

    note = f"✅ Канал «{title}» привязан к вашему аккаунту."
    if not member.can_post_messages:
        note += "\n⚠️ У меня нет права публиковать сообщения — включите его."
    try:
        await bot.send_message(owner_id, note)
    except TelegramAPIError:
        # Пользователь ещё не нажимал /start — написать ему мы не можем.
        logger.info("Не получилось написать пользователю %s", owner_id)


@router.message(CommandStart(), F.chat.type == ChatType.PRIVATE)
async def on_start(message: Message) -> None:
    """Ответить на /start."""
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="📊 Статистика (Mini App)",
                    web_app=WebAppInfo(
                        url="https://anchovy-onward-operable.ngrok-free.dev",
                    ),
                )
            ]
        ]
    )
    await message.answer(WELCOME_TEXT, reply_markup=keyboard)


@router.message(F.chat.type == ChatType.PRIVATE, F.text)
async def on_text(message: Message, service: CommandService) -> None:
    """Любой текст в личке — это команда для бота."""
    if message.from_user is None or message.text is None:
        return
    reply = await service.handle_text(message.from_user.id, message.text)
    await message.answer(reply)
