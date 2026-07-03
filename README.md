# People Counter

Production-ready real-time people counting and tracking using a fixed webcam, **YOLO** (Ultralytics), and **ByteTrack**.

## Architecture

```mermaid
flowchart LR
  CAM[Webcam] --> CAP[CameraCapture]
  CAP --> YOLO[YOLO11n + ByteTrack]
  YOLO --> MET[Metrics Engine]
  YOLO --> ENC[JPEG Encoder]
  MET --> WS[WebSocket /ws/stream]
  ENC --> WS
  WS --> UI[React Dashboard]
  UI --> REST[REST Controls]
  REST --> SM[StreamManager]
  SM --> CAP
```

| Layer | Stack |
|-------|-------|
| Backend | Python 3.10+, FastAPI, OpenCV, Ultralytics YOLO |
| Tracking | `model.track(persist=True, tracker="bytetrack.yaml", classes=[0])` |
| Frontend | React 18, TypeScript, Vite |
| Transport | WebSocket (annotated JPEG frames + analytics JSON) |

### Metrics

1. **Live Headcount** — unique ByteTrack IDs in the current frame.
2. **Total Unique Visitors** — all unique IDs seen since session start (or last reset).

## Quick Start

### Prerequisites

- Python 3.10+
- Node.js 18+
- A webcam (optional for API-only testing)

### 1. Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

On first run, Ultralytics downloads `yolo11n.pt` (falls back to `yolov8n.pt`).

### 2. Frontend

```bash
cd frontend
npm install
npm run dev
```

Open **http://127.0.0.1:5173** — Vite proxies `/api` and `/ws` to the backend.

### One-command dev

```bash
chmod +x scripts/dev.sh
./scripts/dev.sh
```

## API

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/health` | Liveness check |
| GET | `/api/state` | Current status, FPS, counters |
| POST | `/api/control/start` | Start/resume stream `{ "camera_index": 0 }` |
| POST | `/api/control/pause` | Pause processing |
| POST | `/api/control/stop` | Stop and release camera |
| POST | `/api/control/reset` | Reset cumulative counter |
| POST | `/api/control/camera` | Switch camera `{ "camera_index": 1 }` |
| WS | `/ws/stream` | Real-time frames + analytics |

## Camera Fallback

`CameraCapture` tries indices **0, 1, 2** and platform backends:

- **Linux**: default, `CAP_V4L2`
- **Windows**: default, `CAP_DSHOW`, `CAP_MSMF`
- **macOS**: default, `CAP_AVFOUNDATION`

Hardware is released via `release()` on stop/shutdown.

## Project Layout

```
people-counter/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI routes + WebSocket
│   │   ├── camera/capture.py    # Webcam IO + fallback
│   │   ├── tracker/people_tracker.py  # YOLO + ByteTrack
│   │   ├── metrics/counters.py  # Live + cumulative counts
│   │   └── stream/manager.py    # Processing loop + broadcast
│   ├── bytetrack.yaml
│   └── requirements.txt
├── frontend/
│   └── src/                     # React dashboard
└── scripts/dev.sh
```

## Production Notes

- Run backend with `gunicorn` + `uvicorn.workers.UvicornWorker` or plain `uvicorn` behind nginx.
- Serve frontend `npm run build` static assets via nginx; proxy WebSocket upgrades to `/ws/stream`.
- Set `VITE_WS_URL` and `VITE_API_BASE` when frontend and backend are on different hosts.
- Use a GPU-enabled PyTorch build for higher FPS if available.

## License

MIT
