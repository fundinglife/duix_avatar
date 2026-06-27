import sqlite3
import os
import pytest

from app import avatars as avatars_mod
from app.config import settings


@pytest.fixture()
def biz_db(tmp_path, monkeypatch):
    db_path = tmp_path / "biz.db"
    conn = sqlite3.connect(str(db_path))
    conn.executescript(
        """
        CREATE TABLE voice (
            id INTEGER PRIMARY KEY,
            origin_audio_path TEXT,
            reference_audio_text TEXT
        );
        CREATE TABLE f2f_model (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            video_path TEXT NOT NULL,
            audio_path TEXT,
            voice_id INTEGER,
            create_time TEXT
        );
        INSERT INTO voice (id, origin_audio_path, reference_audio_text)
        VALUES (1, 'origin_audio/mae.wav', 'hello, my name is mae.');
        INSERT INTO voice (id, origin_audio_path, reference_audio_text)
        VALUES (2, NULL, NULL);
        INSERT INTO f2f_model (id, name, video_path, audio_path, voice_id, create_time)
        VALUES (10, 'Mae', '20260415135129976.mp4', 'mae.wav', 1, '2026-04-15 13:51:29');
        INSERT INTO f2f_model (id, name, video_path, audio_path, voice_id, create_time)
        VALUES (11, 'Silent', 'silent.mp4', NULL, 2, '2026-04-15 13:52:00');
        """
    )
    conn.commit()
    conn.close()

    monkeypatch.setattr(settings, "bizdb_path", str(db_path))
    avatars_mod._cache.clear()
    yield db_path
    avatars_mod._cache.clear()


def test_get_avatar_with_voice(biz_db):
    a = avatars_mod.get_avatar("Mae")
    assert a is not None
    assert a.id == 10
    assert a.name == "Mae"
    assert a.video_path == "20260415135129976.mp4"
    assert a.origin_audio_path == "origin_audio/mae.wav"
    assert a.reference_audio_text == "hello, my name is mae."
    assert a.has_voice is True


def test_get_avatar_missing(biz_db):
    assert avatars_mod.get_avatar("Nobody") is None


def test_get_avatar_no_voice(biz_db):
    a = avatars_mod.get_avatar("Silent")
    assert a is not None
    assert a.has_voice is False
    assert a.origin_audio_path is None


def test_list_avatars(biz_db):
    rows = avatars_mod.list_avatars()
    names = {r.name for r in rows}
    assert names == {"Mae", "Silent"}
