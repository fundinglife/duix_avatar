from __future__ import annotations

import asyncio
import logging
import os
import time
from pathlib import Path

from . import avatars, gen_video, paths, tts
from .config import settings
from .jobs import store

log = logging.getLogger("avatar_api.worker")

POLL_INTERVAL = 2.0
FILE_FALLBACK_IDLE_SECONDS = 60.0


class Worker:
    def __init__(self) -> None:
        self.queue: asyncio.Queue[str] = asyncio.Queue()
        self._task: asyncio.Task | None = None
        self._stopped = asyncio.Event()

    async def start(self) -> None:
        self._task = asyncio.create_task(self._run(), name="avatar-worker")

    async def stop(self) -> None:
        self._stopped.set()
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):
                pass

    async def enqueue(self, code: str) -> None:
        await self.queue.put(code)

    async def _run(self) -> None:
        while not self._stopped.is_set():
            try:
                code = await self.queue.get()
            except asyncio.CancelledError:
                return
            try:
                await self._process(code)
            except Exception:
                log.exception("worker crashed on job", extra={"code": code})
                try:
                    await store.mark_finished(code, "error", error="worker_crash")
                except Exception:
                    log.exception("failed to mark job failed", extra={"code": code})

    async def _process(self, code: str) -> None:
        job = await store.get(code)
        if job is None:
            log.warning("job disappeared before processing", extra={"code": code})
            return
        log.info("job start", extra={"code": code, "avatar": job.avatar})

        avatar = avatars.get_avatar(job.avatar)
        if avatar is None:
            await store.mark_finished(code, "error", error=f"avatar not found: {job.avatar}")
            log.warning("avatar not found", extra={"code": code, "avatar": job.avatar})
            return
        if not avatar.origin_audio_path or not avatar.reference_audio_text:
            await store.mark_finished(code, "error", error=f"avatar {job.avatar} has no voice reference")
            return

        await store.update_status(code, "running", started_at=time.time())

        try:
            wav_bytes = await tts.synthesize(
                text=job.text,
                reference_audio=paths.tts_reference_audio(avatar.origin_audio_path),
                reference_text=avatar.reference_audio_text,
            )
        except Exception as e:
            log.exception("tts failed", extra={"code": code})
            await store.mark_finished(code, "error", error=f"tts_failed: {e}")
            return

        api_in_path = paths.api_in_wav(code)
        os.makedirs(os.path.dirname(api_in_path), exist_ok=True)
        try:
            with open(api_in_path, "wb") as f:
                f.write(wav_bytes)
        except Exception as e:
            log.exception("write wav failed", extra={"code": code})
            await store.mark_finished(code, "error", error=f"write_wav_failed: {e}")
            return
        log.info("tts wav written", extra={"code": code, "bytes": len(wav_bytes)})

        try:
            await gen_video.submit(
                code=code,
                audio_container_path=paths.gen_audio_path(code),
                video_container_path=paths.gen_video_path(avatar.video_path),
            )
        except Exception as e:
            log.exception("gen submit failed", extra={"code": code})
            await store.mark_finished(code, "error", error=f"submit_failed: {e}")
            return
        log.info("gen submitted", extra={"code": code})

        out_mp4 = Path(paths.api_out_mp4(code))
        deadline = time.monotonic() + settings.gen_timeout
        last_poll_ok = time.monotonic()

        while True:
            if time.monotonic() > deadline:
                await store.mark_finished(code, "error", error="upstream_timeout")
                log.warning("job timed out", extra={"code": code})
                return

            try:
                q = await gen_video.query(code)
                last_poll_ok = time.monotonic()
            except Exception as e:
                log.warning("query failed", extra={"code": code, "err": str(e)})
                # fall through to file fallback check
                q = None

            if q is not None:
                rc = q.get("code")
                data = q.get("data") or {}
                status_raw = data.get("status")
                # Upstream returns status as either a string or an int
                # (1=processing, 2=success, 3=error per duix easy convention).
                if isinstance(status_raw, int):
                    status = {1: "processing", 2: "success", 3: "error"}.get(
                        status_raw, str(status_raw)
                    )
                else:
                    status = (status_raw or "").lower()
                progress = data.get("progress")
                if isinstance(progress, (int, float)):
                    await store.update_progress(code, int(progress))

                if rc == 10004:
                    # not found yet OR already drained. If the file exists we trust that.
                    if out_mp4.exists():
                        await store.mark_finished(
                            code, "success", video_path=str(out_mp4), progress=100
                        )
                        log.info("job success (10004+file)", extra={"code": code})
                        return

                # one-shot delete: server purges the task the moment it returns a terminal
                # status, so we must commit the result without re-querying.
                if status == "success":
                    await store.mark_finished(
                        code, "success", video_path=str(out_mp4), progress=100
                    )
                    log.info("job success", extra={"code": code, "result": data.get("result")})
                    return
                if status == "error":
                    await store.mark_finished(
                        code, "error", error=data.get("msg") or "upstream_error"
                    )
                    log.warning("job failed upstream", extra={"code": code, "msg": data.get("msg")})
                    return

            # file fallback
            if out_mp4.exists() and (time.monotonic() - last_poll_ok) > FILE_FALLBACK_IDLE_SECONDS:
                await store.mark_finished(
                    code, "success", video_path=str(out_mp4), progress=100
                )
                log.info("job success (file fallback)", extra={"code": code})
                return

            await asyncio.sleep(POLL_INTERVAL)


worker = Worker()
