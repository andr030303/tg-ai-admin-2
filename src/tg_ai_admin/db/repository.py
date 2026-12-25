"""Работа с SQLite. Весь SQL находится только в этом файле.

Каждый метод, который работает с данными пользователя, принимает
``owner_user_id`` и всегда фильтрует по нему. Так один пользователь
не может увидеть или изменить данные другого.
"""

from __future__ import annotations

import aiosqlite

from tg_ai_admin.db.models import Channel, Task

SCHEMA = """
CREATE TABLE IF NOT EXISTS channels (
    chat_id INTEGER NOT NULL,
    owner_user_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    subscribers_count INTEGER NOT NULL DEFAULT 0,
    total_views INTEGER NOT NULL DEFAULT 0,
    total_comments INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (chat_id, owner_user_id)
);
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    number INTEGER NOT NULL,
    owner_user_id INTEGER NOT NULL,
    chat_id INTEGER NOT NULL,
    channel_title TEXT NOT NULL,
    topic TEXT NOT NULL,
    cron TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1,
    UNIQUE (owner_user_id, number)
);
CREATE TABLE IF NOT EXISTS posts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL,
    content_hash TEXT NOT NULL,
    image_url TEXT
);
"""

TASK_COLUMNS = "id, number, owner_user_id, chat_id, channel_title, topic, cron, active"


class ChannelNotFoundError(Exception):
    """У пользователя нет такого канала."""


def _make_task(row: aiosqlite.Row) -> Task:
    """Превратить строку из базы в объект Task."""
    return Task(
        id=row[0],
        number=row[1],
        owner_user_id=row[2],
        chat_id=row[3],
        channel_title=row[4],
        topic=row[5],
        cron=row[6],
        active=bool(row[7]),
    )


class Repository:
    """Хранилище каналов, задач и истории постов."""

    def __init__(self, db_path: str) -> None:
        """Запомнить путь к файлу базы (соединение откроет ``connect``)."""
        self.db_path = db_path
        self._conn: aiosqlite.Connection | None = None

    async def connect(self) -> None:
        """Открыть базу и создать таблицы, если их ещё нет."""
        conn = await aiosqlite.connect(self.db_path)
        await conn.executescript(SCHEMA)
        await conn.commit()
        self._conn = conn

    async def close(self) -> None:
        """Закрыть соединение с базой."""
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    def _db(self) -> aiosqlite.Connection:
        """Вернуть соединение или сказать, что забыли вызвать connect()."""
        if self._conn is None:
            raise RuntimeError("Сначала вызовите connect()")
        return self._conn

    # ---------------------------------------------------------------- каналы

    async def add_channel(self, chat_id: int, owner_user_id: int, title: str) -> None:
        """Привязать канал к пользователю (если уже привязан — обновить название)."""
        db = self._db()
        await db.execute(
            "INSERT OR REPLACE INTO channels (chat_id, owner_user_id, title) VALUES (?, ?, ?)",
            (chat_id, owner_user_id, title),
        )
        await db.commit()

    async def remove_channel(self, chat_id: int) -> None:
        """Удалить канал вместе с его задачами и историей постов (бота убрали из канала)."""
        db = self._db()
        await db.execute(
            "DELETE FROM posts WHERE task_id IN (SELECT id FROM tasks WHERE chat_id = ?)",
            (chat_id,),
        )
        await db.execute("DELETE FROM tasks WHERE chat_id = ?", (chat_id,))
        await db.execute("DELETE FROM channels WHERE chat_id = ?", (chat_id,))
        await db.commit()

    async def get_channels(self, owner_user_id: int) -> list[Channel]:
        """Вернуть каналы только этого пользователя."""
        db = self._db()
        cursor = await db.execute(
            "SELECT chat_id, owner_user_id, title, subscribers_count, "
            "total_views, total_comments FROM channels "
            "WHERE owner_user_id = ? ORDER BY title",
            (owner_user_id,),
        )
        rows = await cursor.fetchall()
        return [Channel(row[0], row[1], row[2], row[3], row[4], row[5]) for row in rows]

    # ---------------------------------------------------------------- задачи

    async def create_task(self, owner_user_id: int, chat_id: int, topic: str, cron: str) -> Task:
        """Создать задачу в канале пользователя.

        Raises:
            ChannelNotFoundError: Канал не принадлежит этому пользователю.
        """
        db = self._db()

        # Проверяем, что канал действительно принадлежит пользователю.
        cursor = await db.execute(
            "SELECT title FROM channels WHERE chat_id = ? AND owner_user_id = ?",
            (chat_id, owner_user_id),
        )
        channel_row = await cursor.fetchone()
        if channel_row is None:
            raise ChannelNotFoundError(f"Канал {chat_id} не найден у пользователя")

        # Следующий номер задачи у этого пользователя: 1, 2, 3...
        cursor = await db.execute(
            "SELECT COALESCE(MAX(number), 0) + 1 FROM tasks WHERE owner_user_id = ?",
            (owner_user_id,),
        )
        number_row = await cursor.fetchone()
        number = number_row[0] if number_row is not None else 1

        cursor = await db.execute(
            "INSERT INTO tasks (number, owner_user_id, chat_id, channel_title, topic, cron) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (number, owner_user_id, chat_id, channel_row[0], topic, cron),
        )
        await db.commit()
        return Task(
            id=cursor.lastrowid or 0,
            number=number,
            owner_user_id=owner_user_id,
            chat_id=chat_id,
            channel_title=channel_row[0],
            topic=topic,
            cron=cron,
            active=True,
        )

    async def get_tasks(self, owner_user_id: int) -> list[Task]:
        """Вернуть задачи только этого пользователя."""
        db = self._db()
        cursor = await db.execute(
            f"SELECT {TASK_COLUMNS} FROM tasks WHERE owner_user_id = ? ORDER BY number",
            (owner_user_id,),
        )
        rows = await cursor.fetchall()
        return [_make_task(row) for row in rows]

    async def get_task(self, owner_user_id: int, number: int) -> Task | None:
        """Найти задачу пользователя по её номеру."""
        db = self._db()
        cursor = await db.execute(
            f"SELECT {TASK_COLUMNS} FROM tasks WHERE owner_user_id = ? AND number = ?",
            (owner_user_id, number),
        )
        row = await cursor.fetchone()
        if row is None:
            return None
        return _make_task(row)

    async def set_active(self, owner_user_id: int, number: int, active: bool) -> Task | None:
        """Включить или поставить на паузу. Вернёт None, если такой задачи нет."""
        db = self._db()
        await db.execute(
            "UPDATE tasks SET active = ? WHERE owner_user_id = ? AND number = ?",
            (1 if active else 0, owner_user_id, number),
        )
        await db.commit()
        return await self.get_task(owner_user_id, number)

    async def delete_task(self, owner_user_id: int, number: int) -> Task | None:
        """Удалить задачу пользователя. Вернёт удалённую задачу или None."""
        task = await self.get_task(owner_user_id, number)
        if task is None:
            return None
        db = self._db()
        await db.execute("DELETE FROM posts WHERE task_id = ?", (task.id,))
        await db.execute("DELETE FROM tasks WHERE id = ?", (task.id,))
        await db.commit()
        return task

    async def get_task_by_id(self, task_id: int) -> Task | None:
        """Служебный метод для планировщика: задача по внутреннему id."""
        db = self._db()
        cursor = await db.execute(f"SELECT {TASK_COLUMNS} FROM tasks WHERE id = ?", (task_id,))
        row = await cursor.fetchone()
        if row is None:
            return None
        return _make_task(row)

    async def get_active_tasks(self) -> list[Task]:
        """Служебный метод для планировщика: все активные задачи всех пользователей."""
        db = self._db()
        cursor = await db.execute(f"SELECT {TASK_COLUMNS} FROM tasks WHERE active = 1")
        rows = await cursor.fetchall()
        return [_make_task(row) for row in rows]

    # ---------------------------------------------------------- история постов

    async def post_exists(self, task_id: int, content_hash: str) -> bool:
        """Был ли уже пост с таким хэшем текста у этой задачи."""
        db = self._db()
        cursor = await db.execute(
            "SELECT 1 FROM posts WHERE task_id = ? AND content_hash = ?",
            (task_id, content_hash),
        )
        return await cursor.fetchone() is not None

    async def image_used(self, task_id: int, image_url: str) -> bool:
        """Отправляли ли уже эту картинку в этой задаче."""
        db = self._db()
        cursor = await db.execute(
            "SELECT 1 FROM posts WHERE task_id = ? AND image_url = ?",
            (task_id, image_url),
        )
        return await cursor.fetchone() is not None

    async def save_post(self, task_id: int, content_hash: str, image_url: str | None) -> None:
        """Запомнить отправленный пост (хэш текста и ссылку на картинку)."""
        db = self._db()
        await db.execute(
            "INSERT INTO posts (task_id, content_hash, image_url) VALUES (?, ?, ?)",
            (task_id, content_hash, image_url),
        )
        await db.commit()
