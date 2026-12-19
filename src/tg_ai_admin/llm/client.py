"""Клиент LLM и сервис, который разбирает и проверяет ответы модели."""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod

import httpx
from pydantic import ValidationError

from tg_ai_admin.db.models import Channel
from tg_ai_admin.llm.prompts import (
    INTENT_SYSTEM_PROMPT,
    PLAN_SYSTEM_PROMPT,
    build_intent_prompt,
    build_plan_prompt,
)
from tg_ai_admin.llm.schemas import ParsedCommand, PostPlan
from tg_ai_admin.search.base import SearchResult

logger = logging.getLogger(__name__)


class LLMError(Exception):
    """LLM недоступна или не смогла вернуть корректный ответ."""


class LLMClient(ABC):
    """Интерфейс: отправить запрос модели и получить текст ответа."""

    @abstractmethod
    async def complete(self, system: str, user: str) -> str:
        """Вернуть сырой текст ответа модели."""


class OpenAIClient(LLMClient):
    """Клиент для OpenAI и совместимых API (OpenRouter, Groq, Ollama...)."""

    def __init__(self, api_key: str, base_url: str, model: str, http: httpx.AsyncClient) -> None:
        """Запомнить ключ, адрес API, модель и HTTP-клиент."""
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.http = http

    async def complete(self, system: str, user: str) -> str:
        """Отправить запрос в /chat/completions и вернуть текст ответа."""
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": 0.7,
            "response_format": {"type": "json_object"},  # просим вернуть JSON
        }
        headers = {"Authorization": f"Bearer {self.api_key}"}
        try:
            response = await self.http.post(
                f"{self.base_url}/chat/completions", json=body, headers=headers, timeout=90.0
            )
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as error:
            raise LLMError(f"Ошибка запроса к LLM: {error}") from error
        if not isinstance(content, str):
            raise LLMError("LLM вернула не текст")
        return content


def clean_json(raw: str) -> str:
    """Вырезать JSON из ответа: модель иногда оборачивает его в ```json ... ```."""
    start = raw.find("{")
    end = raw.rfind("}")
    if start == -1 or end == -1 or end < start:
        return raw
    return raw[start : end + 1]


class LLMService:
    """Просит модель разобрать команду или написать пост и проверяет ответ."""

    def __init__(self, client: LLMClient, max_attempts: int = 3) -> None:
        """Запомнить клиента и число попыток."""
        self.client = client
        self.max_attempts = max_attempts

    async def parse_command(self, text: str, channels: list[Channel]) -> ParsedCommand:
        """Разобрать сообщение пользователя (этап 1).

        Если ответ не прошёл проверку, говорим модели об ошибке и пробуем ещё раз.

        Raises:
            LLMError: После всех попыток ответ так и не стал корректным.
        """
        base_prompt = build_intent_prompt(text, channels)
        prompt = base_prompt
        last_error = ""
        for attempt in range(1, self.max_attempts + 1):
            raw = await self.client.complete(INTENT_SYSTEM_PROMPT, prompt)
            try:
                return ParsedCommand.model_validate_json(clean_json(raw))
            except ValidationError as error:
                last_error = str(error)
                logger.warning("Ответ LLM невалиден (попытка %s): %s", attempt, last_error)
                prompt = (
                    base_prompt
                    + "\n\nТвой предыдущий ответ невалиден:\n"
                    + last_error
                    + "\nИсправь и верни только корректный JSON."
                )
        raise LLMError("LLM не вернула корректный ответ: " + last_error)

    async def plan_post(self, topic: str, results: list[SearchResult]) -> PostPlan:
        """Написать пост по теме и найденным материалам (этап 2).

        Raises:
            LLMError: После всех попыток ответ так и не стал корректным.
        """
        base_prompt = build_plan_prompt(topic, results)
        prompt = base_prompt
        last_error = ""
        for attempt in range(1, self.max_attempts + 1):
            raw = await self.client.complete(PLAN_SYSTEM_PROMPT, prompt)
            try:
                return PostPlan.model_validate_json(clean_json(raw))
            except ValidationError as error:
                last_error = str(error)
                logger.warning("План поста невалиден (попытка %s): %s", attempt, last_error)
                prompt = (
                    base_prompt
                    + "\n\nТвой предыдущий ответ невалиден:\n"
                    + last_error
                    + "\nИсправь и верни только корректный JSON."
                )
        raise LLMError("LLM не вернула корректный план поста: " + last_error)
