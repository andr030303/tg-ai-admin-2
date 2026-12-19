"""Тесты 3 и 4: выбор формата поста, запасной вариант с текстом, защита от дублей."""

from __future__ import annotations

from collections.abc import AsyncIterator

import httpx
import pytest_asyncio

from tests.fakes import FakeLLM, FakeSearch, RecordingPublisher, make_http, plan_json
from tg_ai_admin.db.models import Task
from tg_ai_admin.db.repository import Repository
from tg_ai_admin.llm.client import LLMService
from tg_ai_admin.scheduler.pipeline import (
    DUPLICATE,
    PUBLISHED_PHOTO,
    PUBLISHED_TEXT,
    PostPipeline,
    make_hash,
)

CHAT_ID = -100


@pytest_asyncio.fixture
async def task(repo: Repository) -> Task:
    await repo.add_channel(CHAT_ID, 1, "Котики")
    return await repo.create_task(1, CHAT_ID, "новости про животных", "0 12 * * *")


@pytest_asyncio.fixture
async def no_images() -> AsyncIterator[httpx.AsyncClient]:
    """HTTP-клиент, у которого все картинки недоступны (404)."""
    http = make_http(set())
    yield http
    await http.aclose()


def make_pipeline(
    repo: Repository,
    answers: list[str],
    search: FakeSearch,
    http: httpx.AsyncClient,
    publisher: RecordingPublisher,
    dry_run: bool = False,
) -> PostPipeline:
    llm = LLMService(FakeLLM(answers))
    return PostPipeline(repo, llm, search, http, publisher, dry_run)


async def test_text_post_does_not_search_images(
    repo: Repository, task: Task, no_images: httpx.AsyncClient
) -> None:
    search = FakeSearch(images=["https://img/1"])
    publisher = RecordingPublisher()
    pipeline = make_pipeline(repo, [plan_json("Цитата дня", False)], search, no_images, publisher)
    result = await pipeline.run(task)
    assert result == PUBLISHED_TEXT
    assert publisher.texts == [(CHAT_ID, "Цитата дня")]
    assert publisher.photos == []
    assert search.image_queries == []


async def test_post_with_image_uses_first_valid_picture(repo: Repository, task: Task) -> None:
    http = make_http({"https://img/good"})
    search = FakeSearch(images=["https://img/bad", "https://img/good"])
    publisher = RecordingPublisher()
    pipeline = make_pipeline(repo, [plan_json("Котик!", True, "cat")], search, http, publisher)
    result = await pipeline.run(task)
    await http.aclose()
    assert result == PUBLISHED_PHOTO
    assert publisher.photos == [(CHAT_ID, "https://img/good", "Котик!")]
    assert publisher.texts == []
    assert search.image_queries == ["cat"]


async def test_falls_back_to_text_if_no_image_downloads(
    repo: Repository, task: Task, no_images: httpx.AsyncClient
) -> None:
    search = FakeSearch(images=["https://img/1", "https://img/2"])
    publisher = RecordingPublisher()
    pipeline = make_pipeline(
        repo, [plan_json("Новость", True, "news")], search, no_images, publisher
    )
    result = await pipeline.run(task)
    assert result == PUBLISHED_TEXT
    assert publisher.texts == [(CHAT_ID, "Новость")]
    assert publisher.photos == []


async def test_falls_back_to_text_if_image_search_fails(
    repo: Repository, task: Task, no_images: httpx.AsyncClient
) -> None:
    publisher = RecordingPublisher()
    pipeline = make_pipeline(
        repo,
        [plan_json("Новость", True, "news")],
        FakeSearch(fail_images=True),
        no_images,
        publisher,
    )
    assert await pipeline.run(task) == PUBLISHED_TEXT
    assert publisher.texts == [(CHAT_ID, "Новость")]


async def test_falls_back_to_text_if_telegram_rejects_photo(repo: Repository, task: Task) -> None:
    http = make_http({"https://img/1"})
    publisher = RecordingPublisher(reject_photo=True)
    pipeline = make_pipeline(
        repo,
        [plan_json("Новость", True, "news")],
        FakeSearch(images=["https://img/1"]),
        http,
        publisher,
    )
    result = await pipeline.run(task)
    await http.aclose()
    assert result == PUBLISHED_TEXT
    assert publisher.texts == [(CHAT_ID, "Новость")]


async def test_same_post_is_not_published_twice(
    repo: Repository, task: Task, no_images: httpx.AsyncClient
) -> None:
    publisher = RecordingPublisher()
    first = plan_json("Один и тот же пост", False)
    second = plan_json("один  и тот же   ПОСТ", False)  # тот же текст, другой регистр и пробелы
    pipeline = make_pipeline(repo, [first, second], FakeSearch(), no_images, publisher)
    assert await pipeline.run(task) == PUBLISHED_TEXT
    assert await pipeline.run(task) == DUPLICATE
    assert len(publisher.texts) == 1


async def test_used_image_is_skipped(repo: Repository, task: Task) -> None:
    await repo.save_post(task.id, make_hash("старый пост"), "https://img/old")
    http = make_http({"https://img/old", "https://img/new"})
    search = FakeSearch(images=["https://img/old", "https://img/new"])
    publisher = RecordingPublisher()
    pipeline = make_pipeline(repo, [plan_json("Свежий пост", True, "q")], search, http, publisher)
    await pipeline.run(task)
    await http.aclose()
    assert publisher.photos == [(CHAT_ID, "https://img/new", "Свежий пост")]


async def test_dry_run_does_not_save_history(
    repo: Repository, task: Task, no_images: httpx.AsyncClient
) -> None:
    publisher = RecordingPublisher()
    pipeline = make_pipeline(
        repo, [plan_json("Пробный пост", False)], FakeSearch(), no_images, publisher, dry_run=True
    )
    await pipeline.run(task)
    assert await repo.post_exists(task.id, make_hash("Пробный пост")) is False
