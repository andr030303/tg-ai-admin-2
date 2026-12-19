"""Поиск через сервис Tavily (https://tavily.com)."""

from __future__ import annotations

import httpx

from tg_ai_admin.search.base import SearchClient, SearchError, SearchResult

TAVILY_URL = "https://api.tavily.com/search"


class TavilyClient(SearchClient):
    """Клиент Tavily: ищет тексты и картинки."""

    def __init__(self, api_key: str, http: httpx.AsyncClient, url: str = TAVILY_URL) -> None:
        """Запомнить ключ, HTTP-клиент и адрес API."""
        self.api_key = api_key
        self.http = http
        self.url = url

    async def _request(self, query: str, with_images: bool) -> dict[str, object]:
        """Отправить запрос в Tavily и вернуть JSON-ответ."""
        body = {"query": query, "max_results": 5, "include_images": with_images}
        headers = {"Authorization": f"Bearer {self.api_key}"}
        try:
            response = await self.http.post(self.url, json=body, headers=headers)
            response.raise_for_status()
            data = response.json()
        except (httpx.HTTPError, ValueError) as error:
            raise SearchError(f"Ошибка запроса к Tavily: {error}") from error
        if not isinstance(data, dict):
            raise SearchError("Tavily вернул неожиданный ответ")
        return data

    async def search_text(self, query: str) -> list[SearchResult]:
        """Найти тексты по запросу."""
        data = await self._request(query, with_images=False)
        items = data.get("results")
        results: list[SearchResult] = []
        if not isinstance(items, list):
            return results
        for item in items:
            # Пропускаем всё, что не похоже на ожидаемый формат.
            if not isinstance(item, dict) or not isinstance(item.get("url"), str):
                continue
            title = item.get("title")
            content = item.get("content")
            results.append(
                SearchResult(
                    title=title if isinstance(title, str) else "",
                    url=item["url"],
                    content=content if isinstance(content, str) else "",
                )
            )
        return results

    async def search_images(self, query: str) -> list[str]:
        """Найти ссылки на картинки по запросу."""
        data = await self._request(query, with_images=True)
        items = data.get("images")
        urls: list[str] = []
        if not isinstance(items, list):
            return urls
        for item in items:
            if isinstance(item, str):
                urls.append(item)
            elif isinstance(item, dict) and isinstance(item.get("url"), str):
                urls.append(item["url"])
        return urls
