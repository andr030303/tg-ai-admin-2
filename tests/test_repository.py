"""Тест 1: изоляция каналов и задач между пользователями."""

from __future__ import annotations

import pytest

from tg_ai_admin.db.repository import ChannelNotFoundError, Repository

ALICE = 1
BOB = 2


async def prepare(repo: Repository) -> None:
    """У Алисы канал «Котики», у Боба канал «Машины»."""
    await repo.add_channel(-100, ALICE, "Котики")
    await repo.add_channel(-200, BOB, "Машины")


async def test_each_user_sees_only_own_channels(repo: Repository) -> None:
    await prepare(repo)
    alice_channels = await repo.get_channels(ALICE)
    bob_channels = await repo.get_channels(BOB)
    assert [c.title for c in alice_channels] == ["Котики"]
    assert [c.title for c in bob_channels] == ["Машины"]
    assert await repo.get_channels(999) == []


async def test_cannot_create_task_in_foreign_channel(repo: Repository) -> None:
    await prepare(repo)
    with pytest.raises(ChannelNotFoundError):
        await repo.create_task(BOB, -100, "коты", "0 12 * * *")
    assert await repo.get_tasks(BOB) == []


async def test_task_numbers_are_separate_for_each_user(repo: Repository) -> None:
    await prepare(repo)
    alice_task = await repo.create_task(ALICE, -100, "коты", "0 12 * * *")
    bob_task = await repo.create_task(BOB, -200, "авто", "0 9 * * 1")
    assert alice_task.number == 1
    assert bob_task.number == 1
    assert alice_task.id != bob_task.id


async def test_user_cannot_change_foreign_task(repo: Repository) -> None:
    await prepare(repo)
    await repo.create_task(ALICE, -100, "коты", "0 12 * * *")

    # У Боба нет задачи №1, значит, чужую он не тронет.
    assert await repo.set_active(BOB, 1, False) is None
    assert await repo.delete_task(BOB, 1) is None

    alice_task = await repo.get_task(ALICE, 1)
    assert alice_task is not None
    assert alice_task.active is True


async def test_removing_channel_removes_its_tasks(repo: Repository) -> None:
    await prepare(repo)
    task = await repo.create_task(ALICE, -100, "коты", "0 12 * * *")
    await repo.save_post(task.id, "hash", None)
    await repo.remove_channel(-100)
    assert await repo.get_tasks(ALICE) == []
    assert await repo.post_exists(task.id, "hash") is False


async def test_paused_task_is_not_active(repo: Repository) -> None:
    await prepare(repo)
    await repo.create_task(ALICE, -100, "коты", "0 12 * * *")
    assert len(await repo.get_active_tasks()) == 1
    await repo.set_active(ALICE, 1, False)
    assert await repo.get_active_tasks() == []
