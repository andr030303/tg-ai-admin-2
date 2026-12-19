"""Простые классы для данных из базы."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Channel:
    """Канал, привязанный к пользователю."""

    chat_id: int
    owner_user_id: int
    title: str


@dataclass
class Task:
    """Задача автопубликации.

    ``id`` нужен программе, ``number`` показываем пользователю («задача 1»).
    """

    id: int
    number: int
    owner_user_id: int
    chat_id: int
    channel_title: str
    topic: str
    cron: str
    active: bool
