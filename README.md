# Duix.Avatar

Offline AI avatar / digital human toolkit.
Source: https://github.com/duixcom/Duix-Avatar

## Deploy

```powershell
# First time — pull images (~70GB) and start
.\deploy.ps1 -Pull

# First time already pulled, just start
.\deploy.ps1

# Update images and restart
.\deploy.ps1 -Pull
```

Then run the Electron client installer from `.\client\`.

## Services

| Container             | Image                        | Port  | Role      |
|-----------------------|------------------------------|-------|-----------|
| duix-avatar-tts       | guiji2025/fish-speech-ziming | 18180 | TTS/voice |
| duix-avatar-asr       | guiji2025/fun-asr            | 10095 | ASR       |
| duix-avatar-gen-video | guiji2025/duix.avatar        | 8383  | Video gen |

## Notes

- Data lives at `S:\duix_avatar_data`, subst'd as `D:\` (Electron client has hardcoded D:\ paths — GitHub issue #482)
- `deploy.ps1` registers a logon scheduled task to re-create the D: subst after reboot
- Requires NVIDIA GPU (RTX 3080 Ti, 12GB VRAM — exceeds 8GB minimum)
