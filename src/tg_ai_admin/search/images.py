"""Скачивание и проверка картинок."""

from __future__ import annotations

import logging
from dataclasses import dataclass

import httpx

logger = logging.getLogger(__name__)

MAX_IMAGE_SIZE = 10 * 1024 * 1024  # 10 МБ — лимит Telegram для фото


@dataclass
class Image:
    """Скачанная картинка, лежит в памяти."""

    url: str
    data: bytes
    content_type: str


async def download_image(http: httpx.AsyncClient, url: str) -> Image | None:
    """Скачать картинку и проверить её.

    Проверяем: статус 200, Content-Type начинается с ``image/`` (SVG не берём),
    файл не пустой и не больше 10 МБ.

    Returns:
        Картинка или None, если что-то не подошло.
    """
    try:
        response = await http.get(url, follow_redirects=True)
    except httpx.HTTPError as error:
        logger.info("Не скачалась картинка %s: %s", url, error)
        return None

    if response.status_code != 200:
        logger.info("Картинка %s: статус %s", url, response.status_code)
        return None

    # Заголовок может быть вида "image/jpeg; charset=binary" — берём часть до ";".
    content_type = response.headers.get("content-type", "").split(";")[0].strip().lower()
    if not content_type.startswith("image/") or content_type == "image/svg+xml":
        logger.info("Картинка %s: неподходящий тип %r", url, content_type)
        return None

    data = response.content
    if len(data) == 0 or len(data) > MAX_IMAGE_SIZE:
        logger.info("Картинка %s: неподходящий размер %s", url, len(data))
        return None

    return Image(url=url, data=data, content_type=content_type)
