import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from pathlib import Path
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from api import (
    agent_routes,
    damage_routes,
    detection_routes,
    floodnet_routes,
    geospatial_routes,
    report_routes,
    system_routes,
    video_routes,
)
from core.config import settings
from core.ws_manager import ws_manager
from database.database import init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    ws_manager.set_loop(asyncio.get_running_loop())
    yield


app = FastAPI(
    title="ADRIS — Agentic Disaster Response & Intelligence System",
    version="1.0.0",
    description="AI-powered disaster assessment, drone vision, georeferencing, GIS, and multi-agent response platform.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/output", StaticFiles(directory=str(settings.output_dir)), name="output")
app.mount("/uploads", StaticFiles(directory=str(settings.uploads_dir)), name="uploads")


@app.get("/health", tags=["system"])
@app.get("/healthz", tags=["system"])
def root_health():
    return {"status": "ok", "service": settings.APP_NAME, "environment": settings.APP_ENV}

app.include_router(system_routes.router)
app.include_router(video_routes.router)
app.include_router(detection_routes.router)
app.include_router(damage_routes.router)
app.include_router(floodnet_routes.router)
app.include_router(geospatial_routes.router)
app.include_router(agent_routes.router)
app.include_router(report_routes.router)


@app.websocket("/ws/progress")
async def websocket_progress(websocket: WebSocket):
    await ws_manager.connect(websocket)
    try:
        while True:
            # Keep socket alive and accept optional client pings
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
    except Exception:
        ws_manager.disconnect(websocket)


# Optional single-container deployment: serve the built React app if present.
_static_dir = Path("/app/static")
if _static_dir.exists():
    app.mount("/", StaticFiles(directory=str(_static_dir), html=True), name="frontend")


# Serve built React frontend in single-container Cloud Run / production deployments
_STATIC_CANDIDATES = [
    Path("/app/static"),
    Path(__file__).resolve().parent.parent / "frontend" / "dist",
]
_STATIC_DIR = next((p for p in _STATIC_CANDIDATES if p.exists() and (p / "index.html").exists()), None)

if _STATIC_DIR is not None:
    assets_dir = _STATIC_DIR / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend-assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa(full_path: str):
        candidate = _STATIC_DIR / full_path
        if full_path and candidate.exists() and candidate.is_file():
            return FileResponse(str(candidate))
        return FileResponse(str(_STATIC_DIR / "index.html"))

