"""Pydantic-схемы: как должен выглядеть JSON-ответ LLM."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field, model_validator

CAPTION_LIMIT = 1024  # максимум символов в подписи к фото
MESSAGE_LIMIT = 4096  # максимум символов в обычном сообщении


class Action(StrEnum):
    """Что хочет сделать пользователь."""

    CREATE_TASK = "create_task"
    LIST_TASKS = "list_tasks"
    PAUSE_TASK = "pause_task"
    RESUME_TASK = "resume_task"
    DELETE_TASK = "delete_task"
    SHOW_STATS = "show_stats"
    UNKNOWN = "unknown"


class ParsedCommand(BaseModel):
    """Разобранная команда пользователя (этап 1)."""

    action: Action
    reply_to_user: str = ""
    channel_title: str | None = None
    topic: str | None = None
    cron: str | None = None
    task_number: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def check_fields(self) -> ParsedCommand:
        """Проверить, что для выбранного действия заполнены нужные поля."""
        # Пустые строки считаем отсутствием значения.
        if self.topic is not None and not self.topic.strip():
            self.topic = None
        if self.cron is not None and not self.cron.strip():
            self.cron = None
        if self.channel_title is not None and not self.channel_title.strip():
            self.channel_title = None

        if self.action == Action.CREATE_TASK:
            if self.topic is None or self.cron is None:
                raise ValueError("для create_task нужны topic и cron")
        elif self.action in (Action.PAUSE_TASK, Action.RESUME_TASK, Action.DELETE_TASK):
            if self.task_number is None:
                raise ValueError("для этого действия нужен task_number")
        elif self.action == Action.UNKNOWN and not self.reply_to_user.strip():
            raise ValueError("для unknown нужен reply_to_user")
        return self


class PostPlan(BaseModel):
    """План поста: нужна ли картинка, что искать и готовый текст (этап 2)."""

    need_image: bool
    image_query: str | None = None
    post_text: str

    @model_validator(mode="after")
    def check_post(self) -> PostPlan:
        """Проверить длину текста и наличие запроса для картинки."""
        text = self.post_text.strip()
        if not text:
            raise ValueError("post_text не должен быть пустым")

        if self.need_image:
            if len(text) > CAPTION_LIMIT:
                raise ValueError(f"подпись {len(text)} символов, максимум {CAPTION_LIMIT}")
            if self.image_query is None or not self.image_query.strip():
                raise ValueError("при need_image=true нужен image_query")
        else:
            if len(text) > MESSAGE_LIMIT:
                raise ValueError(f"текст {len(text)} символов, максимум {MESSAGE_LIMIT}")
            self.image_query = None

        self.post_text = text
        return self
