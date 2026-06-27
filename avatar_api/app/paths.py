from __future__ import annotations

from pathlib import PurePosixPath

from .config import settings


def api_in_wav(code: str) -> str:
    """Absolute path inside *this* container for the generated TTS wav."""
    return f"{settings.data_dir}/face2face/api_in/{code}.wav"


def api_out_mp4(code: str) -> str:
    """Absolute path inside *this* container for the final mp4."""
    return f"{settings.data_dir}/face2face/temp/{code}-r.mp4"


def gen_audio_path(code: str) -> str:
    """Path the gen-video container sees for the TTS wav we wrote."""
    return f"/code/data/api_in/{code}.wav"


def gen_video_path(video_path_from_db: str) -> str:
    """Path the gen-video container sees for the avatar training video.

    `video_path_from_db` is the bare `f2f_model.video_path` value, e.g.
    `20260415135129976.mp4`.
    """
    name = PurePosixPath(video_path_from_db).name
    return f"/code/data/temp/{name}"


def tts_reference_audio(origin_audio_path: str) -> str:
    """What we pass to TTS as `reference_audio`.

    The TTS service runs with cwd `/code` and the voice volume is mounted
    at `/code/data`, so reference paths must be prefixed with `data/`.
    The DB stores the raw `origin_audio/<ts>.wav` filename, but only the
    pre-processed `format_denoise_<ts>.wav` variant exists on disk, which
    is what the TTS engine actually consumes.
    """
    p = PurePosixPath(origin_audio_path)
    name = p.name
    if not name.startswith("format_denoise_"):
        name = f"format_denoise_{name}"
    parent = str(p.parent) if str(p.parent) != "." else "origin_audio"
    return f"data/{parent}/{name}"
