# CLAUDE.md

## STANDING RULES (non-negotiable â€” added 2026-06-26)
1. RESPONSIVENESS via SUBAGENTS: Run EVERY task through a subagent so the main thread stays free to reply to the user the INSTANT they message. Never block the main thread on long-running work. Acknowledge the user immediately, every time, and timestamp every message.
2. ZERO SHELL SYNTAX ERRORS: Never produce a terminal/PowerShell/bash command with a syntax or quoting error. No inline nested quotes, no pipes-inside-grep-patterns, no `< /dev/null` on the receiving end of a pipe, no `$(...)` inside double-quoted ssh remote args, no unquoted parens. Put non-trivial commands in a script FILE and run it by path; trace the full PowerShell->WSL->bash->ssh->remote parse chain before running.


This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repo is

A **deployment toolkit** for [Duix.Avatar](https://github.com/duixcom/Duix-Avatar), an offline AI digital-human platform. This is **not a source code repository** â€” it contains orchestration config and pre-built client installers. Backend service source lives inside the Docker images pulled from the upstream project.

## Core commands

```powershell
# First-time deploy: pulls ~70GB of Docker images, then starts the stack
.\deploy.ps1 -Pull

# Subsequent starts (no pull)
.\deploy.ps1

# Direct Docker Compose ops
docker compose up -d
docker compose ps
docker compose logs -f <service>
docker compose pull
```

There are no build, lint, or test commands â€” nothing here is compiled or tested.

## Architecture

Three GPU-backed containers defined in [docker-compose.yml](docker-compose.yml), fronted by a pre-built Electron client in [client/](client/):

| Service | Port | Role |
|---|---|---|
| `duix-avatar-tts` | 18180 | Fish-speech text-to-speech (HTTP) |
| `duix-avatar-asr` | 10095 | Fun-ASR speech recognition (WebSocket) |
| `duix-avatar-gen-video` | 8383 | Avatar face-to-face video synthesis (HTTP) |

Data flow: Electron client â†’ localhost APIs â†’ GPU containers â†’ generated output written under `D:\duix_avatar_data\` (face2face, tts, asr subtrees).

All three services require the NVIDIA container runtime and share a single GPU. Target hardware is an RTX 3080 Ti class card with â‰¥12GB VRAM â€” the compose file pins CUDA/memory settings accordingly.

## Deployment script behavior

[deploy.ps1](deploy.ps1) is the canonical entry point. It:
1. Verifies Docker Desktop and `nvidia-smi` are available.
2. Creates `D:\duix_avatar_data\` subdirectories (uses `subst` for Windows drive compatibility when needed).
3. Optionally `docker compose pull` (with `-Pull` flag).
4. `docker compose up -d` and polls container health.
5. Auto-downloads the latest Electron client installer from GitHub releases into [client/](client/) if missing.
6. Prints service endpoints.

Credentials and UID/GID mapping live in [.env](.env) (NAS_USER, NAS_PASS, PUID, PGID) â€” referenced by compose for volume auth.

## Things to know before editing

- The Electron client (`client/Duix.Avatar-*-setup.exe`) has **hardcoded `D:\` data paths** (upstream issue #482). Don't relocate data off the D: drive without addressing this in the client or via `subst`.
- This directory is **not a git repo** â€” there's no history to consult. Check upstream https://github.com/duixcom/Duix-Avatar for service internals.
- `deploy/` is currently empty and reserved for future deployment artifacts.
- Image pulls are very large (~70GB total). Don't casually suggest `docker compose pull` without warning the user.

## API wrapper (avatar_api)

[avatar_api/](avatar_api/) is a FastAPI service that wraps the Duix stack as a public HTTP API at `https://avatar.tunnel.exposed`, built locally from [avatar_api/Dockerfile](avatar_api/Dockerfile) and run as the `avatar-api` service on host port `18280` â†’ container `8000`.

Key endpoints:

- `POST /v1/generate` â€” sync when called with `?wait=true`, async otherwise (returns a job `code`).
- `GET /v1/jobs/{code}` â€” poll job status.
- `GET /v1/videos/{code}.mp4` â€” fetch the generated MP4.
- `GET /v1/avatars` â€” list available avatars.
- `GET /healthz` â€” liveness probe.

Auth: `Authorization: Bearer sk-rohitsoni` (default; override via `API_TOKEN` env).

Concurrency: FIFO queue, **1 GPU job at a time** â€” the container is a proxy/orchestrator and holds no GPU itself; TTS and gen-video own the GPU.

Tunnel registration (Cloudflare):

```bash
cd c:/_projects_/live/infrastructure/tunnel_manager && ./register.sh avatar.tunnel.exposed 18280 --restart
```

Known gotcha: gen-video's `/easy/query` **deletes the task from memory after returning a terminal status**, so the worker caches the result on first sight and falls back to file-existence checks on subsequent polls.

Attribution: "Built with DUIX.COM" must be displayed per the upstream community license.
