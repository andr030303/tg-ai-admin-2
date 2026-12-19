"""Проверка скачивания картинок и клиента Tavily (без интернета)."""

from __future__ import annotations

import httpx
import pytest

from tg_ai_admin.search.base import SearchError
from tg_ai_admin.search.images import MAX_IMAGE_SIZE, download_image
from tg_ai_admin.search.tavily import TavilyClient


def client_with(status: int, content_type: str, body: bytes) -> httpx.AsyncClient:
    """HTTP-клиент, который на любой запрос отвечает одним и тем же ответом."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, headers={"content-type": content_type}, content=body)

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


@pytest.mark.parametrize(
    ("status", "content_type", "body", "is_ok"),
    [
        (200, "image/png", b"data", True),
        (200, "image/jpeg; charset=binary", b"data", True),
        (404, "image/png", b"data", False),
        (200, "text/html", b"<html>", False),
        (200, "image/svg+xml", b"<svg/>", False),
        (200, "image/png", b"", False),
    ],
)
async def test_download_image_checks(
    status: int, content_type: str, body: bytes, is_ok: bool
) -> None:
    async with client_with(status, content_type, body) as http:
        image = await download_image(http, "https://img.example/x")
    assert (image is not None) is is_ok


async def test_too_big_image_is_rejected() -> None:
    big = b"x" * (MAX_IMAGE_SIZE + 1)
    async with client_with(200, "image/png", big) as http:
        assert await download_image(http, "https://img.example/x") is None


async def test_network_error_gives_none() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("нет сети", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        assert await download_image(http, "https://img.example/x") is None


async def test_tavily_parses_text_and_images() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == "Bearer key"
        data = {
            "results": [
                {"title": "T", "url": "https://a", "content": "C"},
                {"title": "без url"},
                "мусор",
            ],
            "images": ["https://i/1", {"url": "https://i/2"}, 5],
        }
        return httpx.Response(200, json=data)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        tavily = TavilyClient("key", http)
        results = await tavily.search_text("q")
        images = await tavily.search_images("q")
    assert len(results) == 1
    assert (results[0].title, results[0].url, results[0].content) == ("T", "https://a", "C")
    assert images == ["https://i/1", "https://i/2"]


async def test_tavily_http_error_becomes_search_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        with pytest.raises(SearchError):
            await TavilyClient("key", http).search_text("q")
