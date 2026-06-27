import os
import sqlite3
import pytest
from fastapi.testclient import TestClient

from app import avatars as avatars_mod
from app.config import settings
from app.jobs import store


@pytest.fixture()
def client(tmp_path, monkeypatch):
    # biz.db fixture
    db_path = tmp_path / "biz.db"
    conn = sqlite3.connect(str(db_path))
    conn.executescript(
        """
        CREATE TABLE voice (id INTEGER PRIMARY KEY, origin_audio_path TEXT, reference_audio_text TEXT);
        CREATE TABLE f2f_model (id INTEGER PRIMARY KEY, name TEXT, video_path TEXT, audio_path TEXT,
                                voice_id INTEGER, create_time TEXT);
        INSERT INTO voice VALUES (1, 'origin_audio/mae.wav', 'hello');
        INSERT INTO f2f_model VALUES (10, 'Mae', '20260415135129976.mp4', 'mae.wav', 1, '2026-04-15');
        """
    )
    conn.commit()
    conn.close()

    monkeypatch.setattr(settings, "bizdb_path", str(db_path))
    monkeypatch.setattr(settings, "job_db_path", str(tmp_path / "jobs.sqlite"))
    monkeypatch.setattr(settings, "data_dir", str(tmp_path / "data"))
    avatars_mod._cache.clear()
    store.path = settings.job_db_path

    # Prevent worker from actually processing (we'll just observe queued state)
    from app import worker as worker_mod

    async def noop_process(self, code):
        return None

    monkeypatch.setattr(worker_mod.Worker, "_process", noop_process)

    from app.main import app

    with TestClient(app) as c:
        yield c


def test_landing(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "DUIX.COM" in r.text
    assert r.headers.get("X-Powered-By") == "DUIX.COM"


def test_auth_required(client):
    r = client.get("/v1/avatars")
    assert r.status_code == 401


def test_list_avatars(client):
    r = client.get("/v1/avatars", headers={"Authorization": "Bearer sk-rohitsoni"})
    assert r.status_code == 200
    body = r.json()
    assert len(body) == 1
    assert body[0]["name"] == "Mae"
    assert body[0]["has_voice"] is True


def test_generate_async_unknown_avatar(client):
    r = client.post(
        "/v1/generate",
        headers={"Authorization": "Bearer sk-rohitsoni"},
        json={"avatar": "Nope", "text": "hi"},
    )
    assert r.status_code == 404


def test_generate_async_accepted(client):
    r = client.post(
        "/v1/generate",
        headers={"Authorization": "Bearer sk-rohitsoni"},
        json={"avatar": "Mae", "text": "hello world"},
    )
    assert r.status_code == 202
    body = r.json()
    assert body["status"] == "queued"
    assert body["code"]
    assert body["video_url"].endswith(f"/v1/videos/{body['code']}.mp4")
    assert body["status_url"].endswith(f"/v1/jobs/{body['code']}")


def test_job_status_404(client):
    r = client.get(
        "/v1/jobs/does-not-exist",
        headers={"Authorization": "Bearer sk-rohitsoni"},
    )
    assert r.status_code == 404


def test_video_not_ready(client):
    r = client.get("/v1/videos/abc123.mp4")
    assert r.status_code == 404


def test_video_bad_code(client):
    r = client.get("/v1/videos/..%2Fetc%2Fpasswd.mp4")
    # route won't match unsafe chars after url-decoding
    assert r.status_code in (400, 404)
