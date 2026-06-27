from __future__ import annotations

import httpx

from .config import settings


class TTSError(RuntimeError):
    pass


async def synthesize(text: str, reference_audio: str, reference_text: str) -> bytes:
    url = f"{settings.tts_url}/v1/invoke"
    payload = {
        "text": text,
        "reference_audio": reference_audio,
        "reference_text": reference_text,
        "format": "wav",
    }
    async with httpx.AsyncClient(timeout=300.0) as client:
        resp = await client.post(url, json=payload)
    if resp.status_code // 100 != 2:
        raise TTSError(f"tts {resp.status_code}: {resp.text[:500]}")
    return resp.content


async def health() -> dict:
    url = f"{settings.tts_url}/v1/health"
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.post(url)
        return {"ok": resp.status_code == 200, "status_code": resp.status_code, "body": resp.text[:200]}
    except Exception as e:
        return {"ok": False, "error": str(e)}
