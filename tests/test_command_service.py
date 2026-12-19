"""Сервис команд: сценарии пользователя и изоляция между аккаунтами."""

from __future__ import annotations

from collections.abc import AsyncIterator

import httpx
import pytest_asyncio

from tests.fakes import FakeLLM, FakeSearch, RecordingPublisher, command_json
from tg_ai_admin.bot.service import CommandService, find_channel
from tg_ai_admin.db.models import Channel
from tg_ai_admin.db.repository import Repository
from tg_ai_admin.llm.client import LLMService
from tg_ai_admin.scheduler.pipeline import PostPipeline
from tg_ai_admin.scheduler.service import TaskScheduler

ALICE = 1
BOB = 2


@pytest_asyncio.fixture
async def http() -> AsyncIterator[httpx.AsyncClient]:
    client = httpx.AsyncClient()
    yield client
    await client.aclose()


def make_service(
    repo: Repository, http: httpx.AsyncClient, answers: list[str]
) -> tuple[CommandService, FakeLLM, TaskScheduler]:
    """Собрать сервис с настоящим (но не запущенным) планировщиком и поддельной LLM."""
    llm_client = FakeLLM(answers)
    llm = LLMService(llm_client)
    pipeline = PostPipeline(repo, llm, FakeSearch(), http, RecordingPublisher())
    scheduler = TaskScheduler(repo, pipeline, "UTC")
    return CommandService(repo, llm, scheduler), llm_client, scheduler


async def test_create_task_puts_it_in_schedule(repo: Repository, http: httpx.AsyncClient) -> None:
    await repo.add_channel(-100, ALICE, "Котики")
    answer = command_json("create_task", channel_title="котики", topic="новости", cron="0 12 * * *")
    service, _, scheduler = make_service(repo, http, [answer])
    reply = await service.handle_text(ALICE, "каждый день в 12:00 пости новости")
    assert "#1" in reply
    tasks = await repo.get_tasks(ALICE)
    assert len(tasks) == 1
    assert scheduler.has_task(tasks[0].id)


async def test_bad_cron_does_not_create_task(repo: Repository, http: httpx.AsyncClient) -> None:
    await repo.add_channel(-100, ALICE, "Котики")
    answer = command_json("create_task", topic="новости", cron="every day")
    service, _, _ = make_service(repo, http, [answer])
    reply = await service.handle_text(ALICE, "постить новости")
    assert "расписание" in reply
    assert await repo.get_tasks(ALICE) == []


async def test_user_cannot_use_foreign_channel(repo: Repository, http: httpx.AsyncClient) -> None:
    await repo.add_channel(-100, ALICE, "Котики")
    await repo.add_channel(-200, BOB, "Машины")
    answer = command_json("create_task", channel_title="Котики", topic="x", cron="0 12 * * *")
    service, llm, _ = make_service(repo, http, [answer])
    reply = await service.handle_text(BOB, "пости новости в канал про котиков")
    # Боб видит в ответе только свои каналы, а в LLM ушёл только его список каналов.
    assert "Машины" in reply
    channels_part = llm.prompts[0].split("Сообщение пользователя:")[0]
    assert "Котики" not in channels_part
    assert await repo.get_tasks(BOB) == []
    assert await repo.get_tasks(ALICE) == []


async def test_user_cannot_pause_or_delete_foreign_task(
    repo: Repository, http: httpx.AsyncClient
) -> None:
    await repo.add_channel(-100, ALICE, "Котики")
    task = await repo.create_task(ALICE, -100, "коты", "0 12 * * *")
    answers = [
        command_json("pause_task", task_number=1),
        command_json("delete_task", task_number=1),
    ]
    service, _, _ = make_service(repo, http, answers)
    assert "не найдена" in await service.handle_text(BOB, "пауза")
    assert "не найдена" in await service.handle_text(BOB, "удали")
    still_there = await repo.get_task(ALICE, 1)
    assert still_there is not None
    assert still_there.id == task.id
    assert still_there.active is True


async def test_pause_resume_list_delete(repo: Repository, http: httpx.AsyncClient) -> None:
    await repo.add_channel(-100, ALICE, "Котики")
    task = await repo.create_task(ALICE, -100, "коты", "0 12 * * *")
    answers = [
        command_json("pause_task", task_number=1),
        command_json("list_tasks"),
        command_json("resume_task", task_number=1),
        command_json("delete_task", task_number=1),
    ]
    service, _, scheduler = make_service(repo, http, answers)
    scheduler.add_task(task)

    assert "на паузе" in await service.handle_text(ALICE, "пауза")
    assert scheduler.has_task(task.id) is False
    assert "на паузе" in await service.handle_text(ALICE, "покажи задачи")
    assert "возобновлена" in await service.handle_text(ALICE, "возобнови")
    assert scheduler.has_task(task.id) is True
    assert "удалена" in await service.handle_text(ALICE, "удали")
    assert scheduler.has_task(task.id) is False
    assert await repo.get_tasks(ALICE) == []


async def test_unknown_action_returns_polite_reply(
    repo: Repository, http: httpx.AsyncClient
) -> None:
    service, _, _ = make_service(repo, http, [command_json("unknown", reply_to_user="Уточните")])
    assert await service.handle_text(ALICE, "эээ") == "Уточните"


async def test_broken_llm_gives_friendly_error(repo: Repository, http: httpx.AsyncClient) -> None:
    service, _, _ = make_service(repo, http, ["???", "???", "???"])
    assert "Не получилось" in await service.handle_text(ALICE, "привет")


def test_find_channel_rules() -> None:
    channels = [Channel(1, 1, "Котики и собаки"), Channel(2, 1, "Машины")]
    assert find_channel(channels, "машины") == channels[1]
    assert find_channel(channels, "котики") == channels[0]  # одна подходящая часть названия
    assert find_channel(channels, "рыбки") is None
    assert find_channel(channels, None) is None
    assert find_channel(channels[:1], None) == channels[0]
