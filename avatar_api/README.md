# avatar-api

A FastAPI service that wraps the local Duix.Avatar Docker stack (`duix-avatar-tts` + `duix-avatar-gen-video`) and exposes text-to-video avatar generation as a plain HTTP API.

Avatar *training* is not exposed here - continue to use the Electron GUI for that. This service is read-only against `biz.db` and only drives inference.

## Endpoints

| Method | Path                    | Auth    | Purpose                                        |
|--------|-------------------------|---------|------------------------------------------------|
| POST   | `/v1/generate`          | Bearer  | Enqueue a text -> video job (async or sync)    |
| GET    | `/v1/jobs/{code}`       | Bearer  | Job status + progress                          |
| GET    | `/v1/videos/{code}.mp4` | none    | Stream the rendered MP4 (URL is capability)    |
| GET    | `/v1/avatars`           | Bearer  | List trained avatars available on this host    |
| GET    | `/healthz`              | none    | Upstream health check                          |
| GET    | `/`                     | none    | Landing page                                   |

### POST /v1/generate

Query:

- `wait=true|false` (default `false`)
- `timeout=<int seconds>` (only used when `wait=true`, default `300`, max `MAX_SYNC_TIMEOUT` which defaults to `900`)

Body:

```json
{"avatar": "Mae", "text": "hello world"}
```

Async response (`202 Accepted`):

```json
{
  "code": "e1b8...",
  "status": "queued",
  "video_url": "https://avatar.tunnel.exposed/v1/videos/e1b8....mp4",
  "status_url": "https://avatar.tunnel.exposed/v1/jobs/e1b8..."
}
```

Sync success (`200 OK`) - the request blocks until rendering completes:

```json
{
  "code": "e1b8...",
  "status": "success",
  "video_url": "https://avatar.tunnel.exposed/v1/videos/e1b8....mp4",
  "duration_s": 42.7
}
```

Sync timeout (`504 Gateway Timeout`) - the job keeps running; poll `status_url`.

## Environment variables

| Name              | Default                              | Meaning                                                      |
|-------------------|--------------------------------------|--------------------------------------------------------------|
| `API_TOKEN`       | `sk-rohitsoni`                       | Bearer token for auth                                        |
| `TTS_URL`         | `http://duix-avatar-tts:8080`        | Base URL of the TTS container                                |
| `GEN_URL`         | `http://duix-avatar-gen-video:8383`  | Base URL of the gen-video container                          |
| `PUBLIC_BASE_URL` | `https://avatar.tunnel.exposed`       | Used to build `video_url` / `status_url` in responses        |
| `DATA_DIR`        | `/data`                              | Where `d:/duix_avatar_data` is mounted in this container     |
| `BIZDB_PATH`      | `/biz.db`                            | Where `biz.db` is mounted (read-only)                        |
| `JOB_DB_PATH`     | `/app/state/jobs.sqlite`             | Local sqlite for job state                                   |
| `MAX_SYNC_TIMEOUT`| `900`                                | Upper bound (seconds) for sync-mode `timeout` query param    |
| `GEN_TIMEOUT`     | `900`                                | Hard per-job timeout in the worker                           |

## Build & run (standalone)

```bash
docker build -t avatar-api .
docker run --rm \
  --network duix_avatar_default \
  -p 18280:8000 \
  -v d:/duix_avatar_data:/data \
  -v "$HOME/AppData/Roaming/Duix.Avatar/biz.db:/biz.db:ro" \
  -e API_TOKEN=sk-rohitsoni \
  avatar-api
```

## Example curl

Async:

```bash
curl -X POST https://avatar.tunnel.exposed/v1/generate \
  -H "Authorization: Bearer sk-rohitsoni" \
  -H "Content-Type: application/json" \
  -d '{"avatar": "Mae", "text": "Hello from the API"}'
```

Sync (wait up to 10 min):

```bash
curl -X POST "https://avatar.tunnel.exposed/v1/generate?wait=true&timeout=600" \
  -H "Authorization: Bearer sk-rohitsoni" \
  -H "Content-Type: application/json" \
  -d '{"avatar": "Mae", "text": "Hello"}'
```

Poll status:

```bash
curl https://avatar.tunnel.exposed/v1/jobs/<code> \
  -H "Authorization: Bearer sk-rohitsoni"
```

Download:

```bash
curl -O https://avatar.tunnel.exposed/v1/videos/<code>.mp4
```

## Tests

```bash
pip install -e '.[dev]'
pytest
```
