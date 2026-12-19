"""Общий интерфейс поиска. Позволяет легко заменить Tavily на другой сервис."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


class SearchError(Exception):
    """Поиск не удался."""


@dataclass
class SearchResult:
    """Один найденный материал."""

    title: str
    url: str
    content: str


class SearchClient(ABC):
    """Интерфейс поискового клиента: нужно реализовать два метода."""

    @abstractmethod
    async def search_text(self, query: str) -> list[SearchResult]:
        """Найти тексты по запросу."""

    @abstractmethod
    async def search_images(self, query: str) -> list[str]:
        """Найти ссылки на картинки по запросу."""
