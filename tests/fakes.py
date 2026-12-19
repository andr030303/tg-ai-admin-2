"""Заглушки вместо настоящих Telegram, LLM, поиска и скачивания картинок."""

from __future__ import annotations

import json

import httpx

from tg_ai_admin.llm.client import LLMClient
from tg_ai_admin.scheduler.publisher import Publisher
from tg_ai_admin.search.base import SearchClient, SearchError, SearchResult
from tg_ai_admin.search.images import Image


class FakeLLM(LLMClient):
    """LLM, которая отвечает заранее заготовленными ответами по порядку."""

    def __init__(self, answers: list[str]) -> None:
        self.answers = list(answers)
        self.prompts: list[str] = []  # запоминаем, что у нас спрашивали

    async def complete(self, system: str, user: str) -> str:
        self.prompts.append(user)
        return self.answers.pop(0)


class FakeSearch(SearchClient):
    """Поиск без интернета."""

    def __init__(self, images: list[str] | None = None, fail_images: bool = False) -> None:
        self.images = images or []
        self.fail_images = fail_images
        self.image_queries: list[str] = []

    async def search_text(self, query: str) -> list[SearchResult]:
        return [SearchResult("Заголовок", "https://example.com/a", "Текст новости")]

    async def search_images(self, query: str) -> list[str]:
        self.image_queries.append(query)
        if self.fail_images:
            raise SearchError("поиск картинок сломался")
        return self.images


class RecordingPublisher(Publisher):
    """Публикатор, который запоминает отправленные посты."""

    def __init__(self, reject_photo: bool = False) -> None:
        self.reject_photo = reject_photo
        self.texts: list[tuple[int, str]] = []
        self.photos: list[tuple[int, str, str]] = []

    async def send_text(self, chat_id: int, text: str) -> None:
        self.texts.append((chat_id, text))

    async def send_photo(self, chat_id: int, image: Image, caption: str) -> bool:
        if self.reject_photo:
            return False
        self.photos.append((chat_id, image.url, caption))
        return True


def make_http(good_urls: set[str]) -> httpx.AsyncClient:
    """HTTP-клиент без сети: адреса из good_urls отдают картинку, остальные — 404."""

    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) in good_urls:
            return httpx.Response(200, headers={"content-type": "image/png"}, content=b"png")
        return httpx.Response(404)

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def plan_json(text: str, need_image: bool, image_query: str | None = None) -> str:
    """JSON-ответ LLM с планом поста."""
    data = {"need_image": need_image, "image_query": image_query, "post_text": text}
    return json.dumps(data, ensure_ascii=False)


def command_json(action: str, **fields: object) -> str:
    """JSON-ответ LLM с разобранной командой."""
    data = {"action": action}
    data.update(fields)  # type: ignore[arg-type]
    return json.dumps(data, ensure_ascii=False)
