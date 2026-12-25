"""Тексты запросов к LLM."""

from __future__ import annotations

from tg_ai_admin.db.models import Channel
from tg_ai_admin.search.base import SearchResult

INTENT_SYSTEM_PROMPT = """\
Ты — парсер команд бота-администратора Telegram-каналов.
Пользователь пишет на русском. Верни СТРОГО один JSON-объект без markdown:
{
  "action": "create_task" | "list_tasks" | "pause_task" | "resume_task" |
            "delete_task" | "show_stats" | "unknown",
  "channel_title": string | null,
  "topic": string | null,
  "cron": string | null,
  "task_number": integer | null,
  "reply_to_user": string
}
Правила:
- create_task: нужны topic (о чём постить) и cron. channel_title — название канала из списка.
- cron — пять полей: "минута час день месяц день_недели".
  Примеры: "каждый день в 12:00" -> "0 12 * * *"; "каждые 6 часов" -> "0 */6 * * *";
  "по понедельникам в 9 утра" -> "0 9 * * 1".
- pause_task, resume_task, delete_task: нужен task_number («задача 2» -> 2).
- list_tasks: показать задачи.
- show_stats: запросить статистику канала, подписки, просмотры, комментарии
  (например: «статистика», «покажи просмотры и подписчиков»).
- unknown: непонятная просьба; в reply_to_user вежливо уточни, что нужно.
"""

PLAN_SYSTEM_PROMPT = """\
Ты — редактор Telegram-канала. По теме и найденным материалам напиши пост.
Верни СТРОГО один JSON-объект без markdown:
{
  "need_image": boolean,
  "image_query": string | null,
  "post_text": string
}
Правила:
- need_image=true для новостей, животных, обзоров, еды, путешествий; false для цитат и заметок.
- image_query — короткий запрос для поиска картинки (обязателен, если need_image=true).
- post_text: только факты из материалов, без выдумок, без markdown.
  Если need_image=true — не длиннее 1024 символов, иначе не длиннее 4096.
"""


def build_intent_prompt(text: str, channels: list[Channel]) -> str:
    """Собрать запрос для разбора команды. В него попадают только каналы этого пользователя."""
    if len(channels) == 0:
        channel_list = "(каналов нет)"
    else:
        channel_list = "\n".join("- " + channel.title for channel in channels)
    return f"Каналы пользователя:\n{channel_list}\n\nСообщение пользователя:\n{text}"


def build_plan_prompt(topic: str, results: list[SearchResult]) -> str:
    """Собрать запрос для написания поста по теме и найденным материалам."""
    if len(results) == 0:
        sources = "(материалов не найдено)"
    else:
        parts = []
        number = 1
        for item in results:
            # Текст обрезаем, чтобы запрос не получился слишком длинным.
            parts.append(f"[{number}] {item.title}\n{item.url}\n{item.content[:700]}")
            number += 1
        sources = "\n\n".join(parts)
    return f"Тема поста: {topic}\n\nНайденные материалы:\n{sources}"
