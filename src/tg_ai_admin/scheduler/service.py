"""Планировщик: запускает задачи по расписанию."""

from __future__ import annotations

import logging
from zoneinfo import ZoneInfo

from apscheduler.jobstores.base import JobLookupError
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from tg_ai_admin.db.models import Task
from tg_ai_admin.db.repository import Repository
from tg_ai_admin.scheduler.cron import InvalidCronError, parse_cron
from tg_ai_admin.scheduler.pipeline import PostPipeline

logger = logging.getLogger(__name__)


def job_id(task_id: int) -> str:
    """Имя «работы» в APScheduler для задачи."""
    return f"task-{task_id}"


class TaskScheduler:
    """Обёртка над APScheduler."""

    def __init__(self, repo: Repository, pipeline: PostPipeline, timezone: str) -> None:
        """Создать планировщик (запускается отдельно методом ``start``)."""
        self.repo = repo
        self.pipeline = pipeline
        self.tz = ZoneInfo(timezone)
        self.scheduler = AsyncIOScheduler(timezone=self.tz)

    def start(self) -> None:
        """Запустить планировщик (вызывать, когда уже работает asyncio)."""
        self.scheduler.start()

    def shutdown(self) -> None:
        """Остановить планировщик."""
        if self.scheduler.running:
            self.scheduler.shutdown(wait=False)

    async def load_tasks(self) -> int:
        """Поставить в расписание все активные задачи из базы. Вернёт их число."""
        count = 0
        for task in await self.repo.get_active_tasks():
            try:
                self.add_task(task)
                count += 1
            except InvalidCronError:
                logger.error("У задачи %s неверный cron %r, пропускаем", task.id, task.cron)
        return count

    def add_task(self, task: Task) -> None:
        """Поставить задачу в расписание.

        Raises:
            InvalidCronError: Если cron написан неверно.
        """
        trigger = parse_cron(task.cron, self.tz)
        self.scheduler.add_job(
            self.run_task,
            trigger=trigger,
            args=[task.id],
            id=job_id(task.id),
            replace_existing=True,
        )

    def remove_task(self, task_id: int) -> None:
        """Убрать задачу из расписания."""
        try:
            self.scheduler.remove_job(job_id(task_id))
        except JobLookupError:
            logger.debug("Задачи %s в расписании не было", task_id)

    def has_task(self, task_id: int) -> bool:
        """Стоит ли задача в расписании."""
        return self.scheduler.get_job(job_id(task_id)) is not None

    async def run_task(self, task_id: int) -> None:
        """Выполнить публикацию. Ошибки только пишем в лог, чтобы планировщик не падал."""
        task = await self.repo.get_task_by_id(task_id)
        if task is None:
            # Задачу удалили, пока она ждала своего времени.
            self.remove_task(task_id)
            return
        if not task.active:
            return
        try:
            result = await self.pipeline.run(task)
            logger.info("Задача %s выполнена: %s", task_id, result)
        except Exception:
            logger.exception("Задача %s завершилась ошибкой", task_id)
