"""Backend configuration and safe path roots."""

from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
LOCAL_PROCESSED_ROOT = PROJECT_ROOT / "dataset" / "processed_qa"
STREAM_PROCESSED_ROOT = PROJECT_ROOT / "dataset" / "processed_qa_stream"

# "local": read dataset/processed_qa. "stream": fetch patches on demand from Planetary
# Computer into dataset/processed_qa_stream. "auto" (default) uses local data when present.
_requested_source = os.environ.get("THERMASCOPE_DATA_SOURCE", "auto").strip().lower()
if _requested_source not in ("auto", "local", "stream"):
    raise ValueError(f"THERMASCOPE_DATA_SOURCE must be auto, local or stream, got {_requested_source!r}")
DATA_SOURCE = (
    _requested_source if _requested_source != "auto"
    else "local" if (LOCAL_PROCESSED_ROOT / "processing_manifest.json").is_file() else "stream"
)
STREAMING = DATA_SOURCE == "stream"

PROCESSED_ROOT = STREAM_PROCESSED_ROOT if STREAMING else LOCAL_PROCESSED_ROOT
SPLIT_PATH = PROJECT_ROOT / "dataset" / "splits" / "scene_split_qa_v1.json"
PROCESSING_MANIFEST = PROCESSED_ROOT / "processing_manifest.json"

UI_RUNS_ROOT = PROJECT_ROOT / "outputs" / "ui_runs"
UI_CACHE_ROOT = PROJECT_ROOT / "outputs" / "ui_cache"

# Read-only artifact roots (relative keys for API)
ARTIFACT_ROOTS: dict[str, Path] = {
    "ui_runs": UI_RUNS_ROOT,
    "ui_cache": UI_CACHE_ROOT,
    "integrated_pipeline_v1": PROJECT_ROOT / "outputs" / "integrated_pipeline_v1",
    "guided_colorization_v1": PROJECT_ROOT / "outputs" / "colorization" / "guided_colorization_v1",
    "previews": PROJECT_ROOT / "outputs" / "previews",
}

def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError as e:
        raise ValueError(f"{name} must be an integer, got {raw!r}") from e


# Bind address. Keep 127.0.0.1 for local use; set THERMASCOPE_HOST=0.0.0.0 to expose on a network
# or inside a container (PORT is honoured for PaaS hosts that inject it).
API_HOST = os.environ.get("THERMASCOPE_HOST", "127.0.0.1").strip() or "127.0.0.1"
API_PORT = _env_int("THERMASCOPE_PORT", _env_int("PORT", 8000))
LOG_LEVEL = os.environ.get("THERMASCOPE_LOG_LEVEL", "info").strip().lower() or "info"

# Built frontend (npm run build). When present the API serves it, so production is one process.
FRONTEND_DIST = Path(os.environ.get("THERMASCOPE_FRONTEND_DIST", PROJECT_ROOT / "frontend" / "dist"))

_DEV_ORIGINS = [
    "http://127.0.0.1:5173",
    "http://localhost:5173",
    "http://127.0.0.1:5174",
    "http://localhost:5174",
]
# Comma-separated extra origins allowed to call the API cross-origin (not needed when the API
# serves the built UI itself, because that is same-origin).
CORS_ORIGINS = _DEV_ORIGINS + [
    o.strip() for o in os.environ.get("THERMASCOPE_CORS_ORIGINS", "").split(",") if o.strip()
]


def frozen_config():
    """Frozen experiment config pointed at the active data source."""
    from pipeline.frozen_config import load_frozen_config

    return load_frozen_config(processed_root=PROCESSED_ROOT)
