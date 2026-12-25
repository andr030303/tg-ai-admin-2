"""Простые классы для данных из базы."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Channel:
    """Канал, привязанный к пользователю."""

    chat_id: int
    owner_user_id: int
    title: str
    subscribers_count: int = 0
    total_views: int = 0
    total_comments: int = 0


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
