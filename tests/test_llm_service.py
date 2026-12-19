"""Тест 2 (продолжение): разбор ответов LLM, повторные попытки."""

from __future__ import annotations

import pytest

from tests.fakes import FakeLLM, command_json, plan_json
from tg_ai_admin.db.models import Channel
from tg_ai_admin.llm.client import LLMError, LLMService
from tg_ai_admin.llm.schemas import Action
from tg_ai_admin.search.base import SearchResult


async def test_json_in_markdown_fence_is_parsed() -> None:
    raw = "```json\n" + command_json("list_tasks") + "\n```"
    service = LLMService(FakeLLM([raw]))
    command = await service.parse_command("покажи задачи", [])
    assert command.action == Action.LIST_TASKS


async def test_invalid_answer_is_retried() -> None:
    llm = FakeLLM(["это не json", command_json("pause_task", task_number=1)])
    command = await LLMService(llm).parse_command("пауза", [])
    assert command.task_number == 1
    assert len(llm.prompts) == 2
    assert "невалиден" in llm.prompts[1]  # модели сообщили об ошибке


async def test_error_after_all_attempts() -> None:
    llm = FakeLLM(["плохо", "опять плохо", "{}"])
    with pytest.raises(LLMError):
        await LLMService(llm, max_attempts=3).parse_command("???", [])
    assert len(llm.prompts) == 3


async def test_only_given_channels_are_sent_to_llm() -> None:
    llm = FakeLLM([command_json("list_tasks")])
    await LLMService(llm).parse_command("привет", [Channel(-1, 1, "Мой канал")])
    assert "Мой канал" in llm.prompts[0]
    assert "Чужой канал" not in llm.prompts[0]


async def test_too_long_caption_is_retried() -> None:
    too_long = plan_json("я" * 1500, True, "cat")
    fixed = plan_json("коротко", True, "cat")
    llm = FakeLLM([too_long, fixed])
    plan = await LLMService(llm).plan_post("коты", [SearchResult("t", "https://x", "c")])
    assert plan.post_text == "коротко"
    assert len(llm.prompts) == 2
