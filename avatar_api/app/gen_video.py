from __future__ import annotations

import httpx

from .config import settings


class GenVideoError(RuntimeError):
    pass


class Busy(GenVideoError):
    pass


class BadParam(GenVideoError):
    pass


class SystemError(GenVideoError):
    pass


async def submit(code: str, audio_container_path: str, video_container_path: str) -> None:
    url = f"{settings.gen_url}/easy/submit"
    payload = {
        "code": code,
        "audio_url": audio_container_path,
        "video_url": video_container_path,
        "watermark_switch": "0",
        "digital_auth": "0",
        "chaofen": "0",
        "pn": "1",
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(url, json=payload)
    if resp.status_code // 100 != 2:
        raise SystemError(f"submit http {resp.status_code}: {resp.text[:500]}")
    try:
        data = resp.json()
    except Exception as e:
        raise SystemError(f"submit non-json body: {resp.text[:200]}") from e
    rc = data.get("code")
    if rc == 10000:
        return
    if rc == 10001:
        raise Busy(f"gen-video busy: {data.get('msg')}")
    if rc == 10002:
        raise BadParam(f"gen-video bad param: {data.get('msg')}")
    raise SystemError(f"gen-video error code={rc} msg={data.get('msg')}")


async def query(code: str) -> dict:
    url = f"{settings.gen_url}/easy/query"
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(url, params={"code": code})
    if resp.status_code // 100 != 2:
        raise SystemError(f"query http {resp.status_code}: {resp.text[:500]}")
    try:
        body = resp.json()
    except Exception as e:
        raise SystemError(f"query non-json body: {resp.text[:200]}") from e
    return {
        "code": body.get("code"),
        "success": body.get("success"),
        "msg": body.get("msg"),
        "data": body.get("data") or {},
    }


async def health() -> dict:
    try:
        out = await query("__health__")
        return {"ok": out["code"] in (10000, 10004), "code": out["code"], "msg": out.get("msg")}
    except Exception as e:
        return {"ok": False, "error": str(e)}
