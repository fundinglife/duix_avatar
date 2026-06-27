from typing import Literal

from pydantic import BaseModel, Field

JobStatus = Literal["queued", "running", "success", "error"]


class GenerateRequest(BaseModel):
    avatar: str = Field(..., min_length=1, max_length=200)
    text: str = Field(..., min_length=1, max_length=5000)


class GenerateAsyncResponse(BaseModel):
    code: str
    status: JobStatus
    video_url: str
    status_url: str


class GenerateSyncResponse(BaseModel):
    code: str
    status: JobStatus
    video_url: str
    duration_s: float


class GenerateTimeoutResponse(BaseModel):
    code: str
    status: JobStatus
    status_url: str
    video_url: str


class JobResponse(BaseModel):
    code: str
    status: JobStatus
    progress: int
    video_url: str | None = None
    error: str | None = None
    created_at: float
    started_at: float | None = None
    finished_at: float | None = None


class AvatarOut(BaseModel):
    name: str
    id: int
    created_at: str | None = None
    has_voice: bool


class HealthResponse(BaseModel):
    ok: bool
    tts: dict
    gen_video: dict
