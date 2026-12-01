import json
import os
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "ADRIS"
    APP_ENV: str = "development"
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    DATABASE_URL: str = f"sqlite:///{(BASE_DIR / 'adris.db').as_posix()}"

    MODEL_CONFIG_PATH: str = str(BASE_DIR / "config" / "models.json")
    YOLO_WEIGHTS: str = "yolov8n.pt"
    ONNX_MODEL_PATH: str = str(BASE_DIR / "output" / "yolov8n.onnx")
    DEFAULT_CONFIDENCE_THRESHOLD: float = 0.35
    DEFAULT_INFERENCE_BACKEND: str = "pytorch"
    DEFAULT_IMG_SIZE: int = 640
    DEFAULT_FRAME_STRIDE: int = 2

    CAMERA_CONVENTION: str = "opencv_ned"

    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "llama3.1:8b"
    OLLAMA_TIMEOUT_SECONDS: int = 45

    LLM_API_URL: str = ""
    LLM_API_KEY: str = ""
    LLM_MODEL: str = "gpt-4o-mini"

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def uploads_dir(self) -> Path:
        return BASE_DIR / "uploads"

    @property
    def output_dir(self) -> Path:
        return BASE_DIR / "output"

    @property
    def sample_data_dir(self) -> Path:
        return BASE_DIR / "sample_data"

    @property
    def floodnet_dataset_dir(self) -> Path:
        return BASE_DIR.parent / "datasets" / "FloodNet"

    def load_model_config(self) -> dict:
        cfg_path = Path(self.MODEL_CONFIG_PATH)
        if not cfg_path.is_absolute():
            cfg_path = BASE_DIR / cfg_path
        if cfg_path.exists():
            with open(cfg_path, "r", encoding="utf-8") as f:
                return json.load(f)
        return {}


settings = Settings()

# Ensure runtime directories exist
for sub in ("videos", "imagery", "telemetry"):
    (settings.uploads_dir / sub).mkdir(parents=True, exist_ok=True)
for sub in ("videos", "exports", "damage", "reports"):
    (settings.output_dir / sub).mkdir(parents=True, exist_ok=True)
