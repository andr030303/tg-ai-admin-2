"""Тест 2: проверка схем ParsedCommand и PostPlan."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from tg_ai_admin.llm.schemas import Action, ParsedCommand, PostPlan


def test_create_task_command_is_valid() -> None:
    data = {
        "action": "create_task",
        "channel_title": "Котики",
        "topic": "новости про животных",
        "cron": "0 12 * * *",
    }
    command = ParsedCommand.model_validate(data)
    assert command.action == Action.CREATE_TASK
    assert command.cron == "0 12 * * *"


@pytest.mark.parametrize(
    "data",
    [
        {"action": "create_task", "topic": "коты"},  # нет cron
        {"action": "create_task", "cron": "0 12 * * *", "topic": "   "},  # пустая тема
        {"action": "pause_task"},  # нет номера задачи
        {"action": "delete_task", "task_number": 0},  # номер меньше 1
        {"action": "unknown"},  # нет ответа пользователю
        {"action": "dance"},  # такого действия нет
    ],
)
def test_bad_commands_are_rejected(data: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        ParsedCommand.model_validate(data)


def test_command_from_json_string() -> None:
    command = ParsedCommand.model_validate_json('{"action": "pause_task", "task_number": 3}')
    assert command.task_number == 3


def test_caption_limit_is_1024_when_image_needed() -> None:
    ok = PostPlan(need_image=True, image_query="cat", post_text="а" * 1024)
    assert len(ok.post_text) == 1024
    with pytest.raises(ValidationError):
        PostPlan(need_image=True, image_query="cat", post_text="а" * 1025)


def test_text_limit_is_4096_without_image() -> None:
    ok = PostPlan(need_image=False, post_text="б" * 4096)
    assert ok.image_query is None
    with pytest.raises(ValidationError):
        PostPlan(need_image=False, post_text="б" * 4097)


def test_image_query_is_required_with_image() -> None:
    with pytest.raises(ValidationError):
        PostPlan(need_image=True, image_query="  ", post_text="текст")


def test_empty_post_text_is_rejected() -> None:
    with pytest.raises(ValidationError):
        PostPlan(need_image=False, post_text="   ")
