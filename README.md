# CCTV Surveillance — Local-First Five-Camera Prototype

This repository contains a development simulator for a local-first CCTV recorder. It simulates five RTSP camera feeds, records each stream locally in five-minute H.264 MP4 segments, and stores basic motion-event snapshots and an SQLite recording index.

> **Prototype status:** Generated source code; runtime validation on your hardware is still required. This is not production-certified CCTV software.

## Scope

- Five simulated RTSP feeds (`cam01` through `cam05`).
- 854×480-class H.264 video at a target recording bitrate of 512 Kbps per camera.
- Continuous local recording, five-minute segments, and configurable 30-day retention.
- Basic OpenCV motion detection with JPEG snapshots and event markers.
- FastAPI endpoints for health, camera status, recording index/playback and events.
- Docker Compose development environment for Windows 10/11 with Docker Desktop (Linux containers).
- Video and recording files remain local; no continuous video upload to cloud is configured.

## Quick start (Windows PowerShell)

1. Clone this repository and open PowerShell in the repository folder.
2. Create your local environment file:

   ```powershell
   Copy-Item .env.example .env
   ```
3. Replace `RECORDER_API_KEY` in `.env` with a unique, long random secret. **Never commit `.env`.**
4. Build and start:

   ```powershell
   docker compose up -d --build
   docker compose ps
   docker compose logs -f recorder
   ```

RTSP streams are available at `rtsp://127.0.0.1:8554/cam01` through `cam05`. Test a stream using VLC → Media → Open Network Stream.

## Project layout

```text
.
├── docker-compose.yml
├── .env.example
├── mediamtx/               # RTSP server configuration
├── publisher/              # FFmpeg camera-feed publishers
├── recorder/               # FastAPI + FFmpeg + OpenCV recorder
├── scripts/                # PowerShell start/stop/check helpers
├── videos/                 # Optional local sample clips (not committed)
└── fastapi-example/        # API usage notes
```

## Recorder API

Base URL: `http://127.0.0.1:8090`  
Interactive docs: `http://127.0.0.1:8090/docs`

- `GET /health`
- `GET /api/v1/cameras`
- `GET /api/v1/recordings?camera_id=cam01`
- `GET /api/v1/recordings/{id}/playback`
- `GET /api/v1/events?camera_id=cam01`
- `GET /api/v1/events/{id}/snapshot`

Protected endpoints require `X-Recorder-Key: <RECORDER_API_KEY>`.

## Recording and storage

Selected prototype settings are 854×480-class H.264, target 512 Kbps per camera, five-minute MP4 segments, audio disabled, and 30-day retention. Five cameras at a constant 512 Kbps for 30 days require roughly 829 GB decimal before overhead and bitrate variation. A 1 TB usable volume is a starting point, not a guarantee; measure actual consumption with representative footage.

Recordings are stored under `data/recordings/`, motion snapshots under `data/events/`, and the SQLite index under `data/recordings.sqlite3`. The `data/` directory is runtime data and should not be committed. For a real gateway, mount a dedicated encrypted disk at the data path and plan disk-full handling, backup and recovery.

Optional sample clips may be placed locally as `videos/cam01.mp4` through `videos/cam05.mp4`. The publisher can use a clip when configured, otherwise it generates an FFmpeg test pattern. Verify licensing and attribution terms before using any third-party footage commercially.

## Security and privacy notes

- Compose ports are bound to localhost for development; do not expose RTSP, recorder API or MediaMTX management endpoints directly to the internet.
- The recorder API key is only a prototype safeguard. Production requires device identity, TLS, tenant/site authorization, secure remote connectivity, short-lived playback authorization, secrets management and audit logs.
- Use full-disk encryption (BitLocker on Windows or LUKS on Linux), physical access controls and a UPS on deployment hardware.
- Motion detection uses basic background subtraction and can produce false positives. Events are markers/snapshots, not pre/post-event video clips.
- Validate CPU, disk throughput, thermals, power-loss recovery, retention cleanup and disk-full behavior before any pilot.
- CCTV footage may be personal data. Define customer/provider roles, notices, purpose, retention, access and deletion processes with appropriate legal review. Thirty days is this prototype's configurable policy, not a universal statutory CCTV retention period under India's DPDP framework.

## Current limitations

This is a development simulator, not a complete SaaS product. Cloud identity, tenant isolation, secure gateway-to-cloud control plane, production WebRTC access, web dashboard, billing, hardened device enrollment, encrypted backup and operational monitoring are outside this repository's current implementation.

## License

No open-source license has been assigned yet. All rights reserved by the repository owner unless a license file is added.
