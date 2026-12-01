# ADRIS — Agentic Disaster Response & Intelligence System

ADRIS is a full-stack AI-powered disaster assessment and emergency response decision-support platform designed for **Flood Disaster Response** using UAV/drone video, before/after satellite imagery, timestamped telemetry, GIS infrastructure layers, and cooperating AI agents.

> **Important Technical & Safety Notices**
> - **Decision Support Only:** All object detections, flood masks, georeferenced coordinates, and AI agent recommendations require verification by authorized human incident commanders.
> - **Building Detection Honesty:** Standard YOLOv8n COCO weights detect `person`, `car`, `bus`, and `truck` only—they do **not** detect buildings. ADRIS provides an explicit custom-model hook in `backend/config/models.json` for plugging in fine-tuned building/flood segmentation weights.
> - **Georeferencing Accuracy:** Pixel-to-GPS ray-ground projection accuracy depends on UAV altitude, gimbal attitude calibration, and camera intrinsics. ADRIS never claims 10-meter accuracy unless validated with ground-truth pairs via `/api/georeference/evaluate`.
> - **Road Accessibility:** Roads from OpenStreetMap-compatible sources are never assumed passable unless explicitly verified; `unknown` and `flooded` roads are excluded from safe routing.

---

## Project Structure

```text
adris/
├── backend/
│   ├── main.py                  # FastAPI entrypoint + /ws/progress WebSocket
│   ├── requirements.txt
│   ├── .env.example
│   ├── config/models.json       # YOLOv8n + custom building/flood model hooks
│   ├── api/                     # Modular REST routers
│   ├── core/                    # YOLO/ONNX detector, georeferencer, registration, flood, GIS, CSV/GeoJSON exporter
│   ├── agents/                  # Damage, Priority, Response agents (Ollama + fallback) + orchestrator
│   ├── database/                # SQLite SQLAlchemy models & repository
│   ├── services/                # Video, satellite, geospatial, report, and demo services
│   └── output/                  # Annotated MP4s, ONNX exports, damage overlays, CSV/GeoJSON/JSON reports
└── frontend/
    ├── package.json
    └── src/
        ├── pages/               # Dashboard, Drone, Map, Damage, Agents, Response, Settings
        ├── components/          # Reusable UI primitives & command-center layout
        ├── context/             # Live WebSocket & API health state
        └── lib/                 # Axios API client & utilities
```

---

## Setup & Execution

### 1. Backend (Python 3.11+)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env
.\.venv\Scripts\uvicorn.exe main:app --host 0.0.0.0 --port 8000 --reload
```

FastAPI docs will be available at `http://localhost:8000/docs`.

### 2. Frontend (Node.js 18+)

```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```

Open `http://localhost:5173` in your browser. Vite automatically proxies `/api`, `/ws`, and `/output` to `http://localhost:8000`.

### 3. Optional Local LLM via Ollama

If [Ollama](https://ollama.com) is installed locally:

```powershell
ollama pull llama3.1:8b
ollama serve
```

If Ollama is not running, ADRIS automatically falls back to deterministic, evidence-grounded structured JSON synthesis and explicitly marks each agent run with `used_fallback: true`.

---

## Key Capabilities & API Endpoints

| Endpoint | Method | Purpose |
|---|---|---|
| `/api/health` | `GET` | Backend, YOLO/ONNX, Ollama, and storage diagnostics |
| `/api/dashboard/summary` | `GET` | Live aggregated dashboard metrics from SQLite |
| `/api/video/upload` | `POST` | Upload MP4/MOV/AVI drone video + optional CSV/JSON telemetry |
| `/api/video/demo` | `POST` | Load clearly labeled DEMO UAV video & simulated telemetry |
| `/api/detection/run` | `POST` | Start streaming YOLOv8n or ONNX Runtime detection |
| `/api/detection/stop` | `POST` | Stop active video inference gracefully |
| `/api/detection/results` | `GET` | Query detection records & class counts |
| `/api/detection/export/csv` | `GET` | Download detections CSV |
| `/api/detection/export/geojson` | `GET` | Download georeferenced detections GeoJSON |
| `/api/damage/analyze` | `POST` | ORB registration, change detection, flood & building proxy analysis |
| `/api/geospatial/data` | `GET` | Facilities, roads, flood zones, and passable-only route |
| `/api/map/data` | `GET` | Combined GeoJSON FeatureCollection for Leaflet |
| `/api/georeference/evaluate` | `POST` | Compute Mean, Median, RMSE, P95, Max positional errors (m) |
| `/api/agents/run` | `POST` | Sequentially run Damage → Priority → Response agents |
| `/api/agents/status` | `GET` | Retrieve latest agent evidence, outputs, and errors |
| `/api/report/export` | `GET` | Generate/download full JSON Emergency Response Report |
| `/api/edge/export-onnx` | `POST` | Export `yolov8n.pt` to `output/yolov8n.onnx` |
| `/ws/progress` | `WS` | Real-time video, damage, and agent progress stream |
