from __future__ import annotations

import asyncio
import os
import time
from typing import Optional

import aiosqlite
from pydantic import BaseModel

from .config import settings
from .models import JobStatus

_SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    code TEXT PRIMARY KEY,
    avatar TEXT NOT NULL,
    text TEXT NOT NULL,
    status TEXT NOT NULL,
    progress INTEGER DEFAULT 0,
    video_path TEXT,
    error TEXT,
    created_at REAL NOT NULL,
    started_at REAL,
    finished_at REAL
);
"""

TERMINAL = {"success", "error"}


class Job(BaseModel):
    code: str
    avatar: str
    text: str
    status: JobStatus
    progress: int
    video_path: Optional[str] = None
    error: Optional[str] = None
    created_at: float
    started_at: Optional[float] = None
    finished_at: Optional[float] = None


class JobStore:
    def __init__(self, path: str):
        self.path = path
        self._write_lock = asyncio.Lock()
        self._events: dict[str, asyncio.Event] = {}
        self._events_lock = asyncio.Lock()

    async def init(self) -> None:
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        async with aiosqlite.connect(self.path) as db:
            await db.execute(_SCHEMA)
            await db.commit()

    async def event_for(self, code: str) -> asyncio.Event:
        async with self._events_lock:
            ev = self._events.get(code)
            if ev is None:
                ev = asyncio.Event()
                self._events[code] = ev
            return ev

    def _signal(self, code: str) -> None:
        ev = self._events.get(code)
        if ev is not None:
            ev.set()

    @staticmethod
    def _row_to_job(row) -> Job:
        return Job(
            code=row[0],
            avatar=row[1],
            text=row[2],
            status=row[3],
            progress=row[4] or 0,
            video_path=row[5],
            error=row[6],
            created_at=row[7],
            started_at=row[8],
            finished_at=row[9],
        )

    async def create(self, code: str, avatar: str, text: str) -> Job:
        now = time.time()
        async with self._write_lock:
            async with aiosqlite.connect(self.path) as db:
                await db.execute(
                    "INSERT INTO jobs (code, avatar, text, status, progress, created_at) "
                    "VALUES (?, ?, ?, 'queued', 0, ?)",
                    (code, avatar, text, now),
                )
                await db.commit()
        await self.event_for(code)
        return Job(code=code, avatar=avatar, text=text, status="queued", progress=0, created_at=now)

    async def get(self, code: str) -> Optional[Job]:
        async with aiosqlite.connect(self.path) as db:
            async with db.execute(
                "SELECT code, avatar, text, status, progress, video_path, error, "
                "created_at, started_at, finished_at FROM jobs WHERE code = ?",
                (code,),
            ) as cur:
                row = await cur.fetchone()
        if row is None:
            return None
        return self._row_to_job(row)

    async def update_status(self, code: str, status: JobStatus, started_at: Optional[float] = None) -> None:
        async with self._write_lock:
            async with aiosqlite.connect(self.path) as db:
                if started_at is not None:
                    await db.execute(
                        "UPDATE jobs SET status = ?, started_at = ? WHERE code = ?",
                        (status, started_at, code),
                    )
                else:
                    await db.execute(
                        "UPDATE jobs SET status = ? WHERE code = ?",
                        (status, code),
                    )
                await db.commit()
        if status in TERMINAL:
            self._signal(code)

    async def update_progress(self, code: str, progress: int) -> None:
        async with self._write_lock:
            async with aiosqlite.connect(self.path) as db:
                await db.execute(
                    "UPDATE jobs SET progress = ? WHERE code = ?",
                    (max(0, min(100, int(progress))), code),
                )
                await db.commit()

    async def mark_finished(
        self,
        code: str,
        status: JobStatus,
        *,
        video_path: Optional[str] = None,
        error: Optional[str] = None,
        progress: Optional[int] = None,
    ) -> None:
        now = time.time()
        async with self._write_lock:
            async with aiosqlite.connect(self.path) as db:
                await db.execute(
                    "UPDATE jobs SET status = ?, video_path = ?, error = ?, "
                    "finished_at = ?, progress = COALESCE(?, progress) WHERE code = ?",
                    (status, video_path, error, now, progress, code),
                )
                await db.commit()
        self._signal(code)


store = JobStore(settings.job_db_path)
