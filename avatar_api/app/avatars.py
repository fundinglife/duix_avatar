from __future__ import annotations

import sqlite3
import threading
import time
from typing import Optional

from pydantic import BaseModel

from .config import settings

_CACHE_TTL = 30.0
_cache_lock = threading.Lock()
_cache: dict[str, tuple[float, object]] = {}


class AvatarRow(BaseModel):
    id: int
    name: str
    video_path: str
    audio_path: str | None = None
    origin_audio_path: str | None = None
    reference_audio_text: str | None = None
    created_at: str | None = None
    has_voice: bool


def _connect() -> sqlite3.Connection:
    uri = f"file:{settings.bizdb_path}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


_SQL_ONE = """
SELECT f.id, f.name, f.video_path, f.audio_path, f.created_at AS created_at,
       v.origin_audio_path, v.reference_audio_text
FROM f2f_model f
LEFT JOIN voice v ON v.id = f.voice_id
WHERE f.name = ?
LIMIT 1
"""

_SQL_ALL = """
SELECT f.id, f.name, f.video_path, f.audio_path, f.created_at AS created_at,
       v.origin_audio_path, v.reference_audio_text
FROM f2f_model f
LEFT JOIN voice v ON v.id = f.voice_id
ORDER BY f.id DESC
"""


def _cache_get(key: str):
    with _cache_lock:
        hit = _cache.get(key)
        if hit is None:
            return None
        ts, val = hit
        if time.monotonic() - ts > _CACHE_TTL:
            _cache.pop(key, None)
            return None
        return val


def _cache_put(key: str, val) -> None:
    with _cache_lock:
        _cache[key] = (time.monotonic(), val)


def _row_to_avatar(row: sqlite3.Row) -> AvatarRow:
    created = row["created_at"] if "created_at" in row.keys() else None
    created_str = str(created) if created is not None else None
    origin = row["origin_audio_path"]
    return AvatarRow(
        id=row["id"],
        name=row["name"],
        video_path=row["video_path"],
        audio_path=row["audio_path"],
        origin_audio_path=origin,
        reference_audio_text=row["reference_audio_text"],
        created_at=created_str,
        has_voice=bool(origin),
    )


def get_avatar(name: str) -> Optional[AvatarRow]:
    key = f"one:{name}"
    cached = _cache_get(key)
    if cached is not None:
        return cached  # type: ignore[return-value]
    conn = _connect()
    try:
        cur = conn.execute(_SQL_ONE, (name,))
        row = cur.fetchone()
    finally:
        conn.close()
    if row is None:
        _cache_put(key, None)  # type: ignore[arg-type]
        return None
    avatar = _row_to_avatar(row)
    _cache_put(key, avatar)
    return avatar


def list_avatars() -> list[AvatarRow]:
    key = "all"
    cached = _cache_get(key)
    if cached is not None:
        return cached  # type: ignore[return-value]
    conn = _connect()
    try:
        rows = conn.execute(_SQL_ALL).fetchall()
    finally:
        conn.close()
    out = [_row_to_avatar(r) for r in rows]
    _cache_put(key, out)
    return out
