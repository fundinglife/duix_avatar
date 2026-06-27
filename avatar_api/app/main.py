from __future__ import annotations

import asyncio
import logging
import os
import uuid
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse

from . import avatars, gen_video, paths, tts
from .auth import require_token
from .config import settings
from .jobs import store
from .models import (
    AvatarOut,
    GenerateAsyncResponse,
    GenerateRequest,
    GenerateSyncResponse,
    GenerateTimeoutResponse,
    HealthResponse,
    JobResponse,
)
from .worker import worker

logging.basicConfig(
    level=os.environ.get("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
log = logging.getLogger("avatar_api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    await store.init()
    await worker.start()
    log.info("avatar-api started")
    try:
        yield
    finally:
        await worker.stop()
        log.info("avatar-api stopped")


app = FastAPI(title="avatar-api", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_powered_by(request: Request, call_next):
    resp: Response = await call_next(request)
    resp.headers["X-Powered-By"] = "DUIX.COM"
    return resp


def _video_url(code: str) -> str:
    return f"{settings.public_base_url.rstrip('/')}/v1/videos/{code}.mp4"


def _status_url(code: str) -> str:
    return f"{settings.public_base_url.rstrip('/')}/v1/jobs/{code}"


def _job_to_response(job) -> JobResponse:
    return JobResponse(
        code=job.code,
        status=job.status,
        progress=job.progress or 0,
        video_url=_video_url(job.code) if job.status == "success" else None,
        error=job.error,
        created_at=job.created_at,
        started_at=job.started_at,
        finished_at=job.finished_at,
    )


@app.get("/", response_class=HTMLResponse)
async def landing() -> HTMLResponse:
    html = """<!doctype html>
<html><head><meta charset="utf-8"><title>avatar-api</title>
<style>body{font-family:system-ui,sans-serif;max-width:640px;margin:4rem auto;padding:0 1rem;color:#222}
code{background:#f3f3f3;padding:2px 5px;border-radius:3px}</style></head>
<body>
<h1>avatar-api</h1>
<p>Text-to-video avatar generation over HTTP. Requires a bearer token.</p>
<ul>
  <li><code>POST /v1/generate</code> - enqueue a job (add <code>?wait=true</code> for sync)</li>
  <li><code>GET  /v1/jobs/{code}</code> - poll status</li>
  <li><code>GET  /v1/videos/{code}.mp4</code> - fetch the rendered video</li>
  <li><code>GET  /v1/avatars</code> - list available avatars</li>
  <li><code>GET  /healthz</code> - upstream health</li>
  <li><code>GET  /docs</code> - OpenAPI UI</li>
</ul>
<p>Built with <a href="https://duix.com">DUIX.COM</a>.</p>
</body></html>"""
    return HTMLResponse(html)


@app.get("/healthz", response_model=HealthResponse)
async def healthz() -> HealthResponse:
    t_h, g_h = await asyncio.gather(tts.health(), gen_video.health())
    return HealthResponse(ok=bool(t_h.get("ok") and g_h.get("ok")), tts=t_h, gen_video=g_h)


@app.get("/v1/avatars", response_model=list[AvatarOut])
async def list_avatars(_: None = Depends(require_token)) -> list[AvatarOut]:
    rows = avatars.list_avatars()
    return [
        AvatarOut(name=r.name, id=r.id, created_at=r.created_at, has_voice=r.has_voice)
        for r in rows
    ]


@app.post("/v1/generate")
async def generate(
    req: GenerateRequest,
    wait: bool = Query(False),
    timeout: int = Query(300, ge=1),
    _: None = Depends(require_token),
):
    avatar = avatars.get_avatar(req.avatar)
    if avatar is None:
        raise HTTPException(status_code=404, detail=f"avatar not found: {req.avatar}")
    if not avatar.origin_audio_path or not avatar.reference_audio_text:
        raise HTTPException(
            status_code=409,
            detail=f"avatar {req.avatar} has no voice reference configured",
        )

    code = uuid.uuid4().hex
    await store.create(code=code, avatar=req.avatar, text=req.text)
    await worker.enqueue(code)

    if not wait:
        return JSONResponse(
            status_code=status.HTTP_202_ACCEPTED,
            content=GenerateAsyncResponse(
                code=code,
                status="queued",
                video_url=_video_url(code),
                status_url=_status_url(code),
            ).model_dump(),
        )

    effective = min(timeout, settings.max_sync_timeout)
    ev = await store.event_for(code)
    try:
        await asyncio.wait_for(ev.wait(), timeout=effective)
    except asyncio.TimeoutError:
        return JSONResponse(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            content=GenerateTimeoutResponse(
                code=code,
                status="running",
                status_url=_status_url(code),
                video_url=_video_url(code),
            ).model_dump(),
        )

    job = await store.get(code)
    if job is None:
        raise HTTPException(status_code=500, detail="job vanished")
    if job.status == "success":
        duration = (job.finished_at or 0) - (job.started_at or job.created_at)
        return GenerateSyncResponse(
            code=code,
            status="success",
            video_url=_video_url(code),
            duration_s=round(max(0.0, duration), 3),
        )
    raise HTTPException(
        status_code=502,
        detail={"code": code, "status": job.status, "error": job.error},
    )


@app.get("/v1/jobs/{code}", response_model=JobResponse)
async def job_status(code: str, _: None = Depends(require_token)) -> JobResponse:
    job = await store.get(code)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    return _job_to_response(job)


@app.get("/v1/videos/{code}.mp4")
async def get_video(code: str):
    # URL is the capability - no auth. 404 if not ready.
    if not all(c.isalnum() or c in "-_" for c in code) or not code:
        raise HTTPException(status_code=400, detail="invalid code")
    path = paths.api_out_mp4(code)
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="video not ready")
    return FileResponse(
        path,
        media_type="video/mp4",
        filename=f"{code}.mp4",
        headers={"X-Powered-By": "DUIX.COM"},
    )
