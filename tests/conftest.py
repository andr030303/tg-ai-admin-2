"""Общие фикстуры для тестов."""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest_asyncio

from tg_ai_admin.db.repository import Repository


@pytest_asyncio.fixture
async def repo() -> AsyncIterator[Repository]:
    """Пустая база в памяти для каждого теста."""
    repository = Repository(":memory:")
    await repository.connect()
    yield repository
    await repository.close()
