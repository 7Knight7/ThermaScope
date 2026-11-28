"""ThermaScope FastAPI backend — local CPU inference and artifact serving."""

from __future__ import annotations

import json
import logging
import mimetypes
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from backend.config import (
    ARTIFACT_ROOTS,
    CORS_ORIGINS,
    DATA_SOURCE,
    FRONTEND_DIST,
    PROCESSED_ROOT,
    PROJECT_ROOT,
    STREAMING,
    UI_CACHE_ROOT,
)
from backend.artifacts import list_job_artifacts, read_job_logs
from backend.frozen_eval import frozen_evaluation_summaries
from backend.frozen_results import get_frozen_results
from backend.jobs import get_job, is_inference_busy, list_runs, submit_job
from backend.paths import PathSecurityError, resolve_artifact
from backend.previews import ensure_preview
from backend.scenes import (
    DEMO_PATCH_ID,
    DEMO_SCENE_ID,
    demo_patch_available,
    list_patch_ids,
    list_scenes,
    patch_location,
    patch_metadata,
)
from backend.config import frozen_config as load_frozen_config

if STREAMING:
    from streaming.materialize import bootstrap_stream_root

    bootstrap_stream_root(PROCESSED_ROOT)

logger = logging.getLogger("thermascope")

app = FastAPI(title="ThermaScope API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)
app.add_middleware(GZipMiddleware, minimum_size=1024)


@app.exception_handler(Exception)
async def _unhandled_error(request: Request, exc: Exception) -> JSONResponse:
    # Log the traceback server-side; don't leak internals (paths, stack) to the browser.
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


class JobSubmitBody(BaseModel):
    mode: Literal["single", "validation_sample"] = "single"
    scene_id: str | None = None
    patch_id: str | None = None
    num_patches: int = Field(default=4, ge=1, le=8)
    seed: int = 42


@app.api_route("/api/health", methods=["GET", "HEAD"])
def health() -> dict[str, Any]:
    cfg = load_frozen_config()
    pretrained = PROJECT_ROOT / "pretrained" / "swinir" / "002_lightweightSR_DIV2K_s64w8_SwinIR-S_x2.pth"
    missing: list[str] = []
    if not PROCESSED_ROOT.is_dir():
        missing.append("dataset/processed_qa")
    if STREAMING:
        from streaming.scene_index import frozen_scene_ids, index_path

        missing += [f"dataset/stream_index/{s}.json" for s in frozen_scene_ids() if not index_path(s).is_file()]
    return {
        "status": "ok" if not missing else "degraded",
        "data_source": DATA_SOURCE,
        "data_source_note": (
            "Patches are streamed on demand from Microsoft Planetary Computer; "
            "full scenes are not downloaded." if STREAMING else "Reading local dataset/processed_qa."
        ),
        "processed_qa_available": PROCESSED_ROOT.is_dir(),
        "scene_count": len(list_scenes()) if PROCESSED_ROOT.is_dir() else 0,
        "pretrained_checkpoint_available": pretrained.is_file(),
        "pretrained_checkpoint_note": None if pretrained.is_file()
        else "Downloaded automatically (about 4 MB) on the first pipeline run.",
        "frozen_refinement_beta": cfg.refinement_beta,
        "colorization_version": cfg.colorization_version,
        "device": "cpu",
        "inference_busy": is_inference_busy(),
        "missing_requirements": missing,
    }


@app.get("/api/overview")
def overview() -> dict[str, Any]:
    scenes = list_scenes()
    runs = list_runs()
    legacy: list[dict[str, Any]] = []
    for name, key in [
        ("integrated_pipeline_v1", "integrated_pipeline_v1"),
        ("guided_colorization_v1", "guided_colorization_v1"),
    ]:
        manifest = ARTIFACT_ROOTS[key] / "manifest.json"
        if manifest.is_file():
            data = json.loads(manifest.read_text(encoding="utf-8"))
            legacy.append(
                {
                    "label": name,
                    "output_root_key": key,
                    "created": data.get("runtime_s"),
                    "patches": data.get("patches") or data.get("num_patches"),
                    "kind": "historical_batch_run",
                }
            )
    latest = runs[0] if runs else (legacy[0] if legacy else None)
    total_patches = sum(int(s.get("patches_after_qa") or 0) for s in scenes)
    cfg = load_frozen_config()
    return {
        "project_name": "ThermaScope",
        "tagline": "Thermal Satellite Intelligence & Super-Resolution Studio",
        "subtitle": "Physics-aware deep learning for Landsat thermal SR and guided colorization",
        "data_source": DATA_SOURCE,
        "scenes_prepared": len(scenes),
        "total_patches": total_patches,
        "demo_scene_id": DEMO_SCENE_ID,
        "demo_patch_id": DEMO_PATCH_ID,
        "demo_patch_available": demo_patch_available(),
        "scenes": scenes,
        "checkpoint": {
            "variant": cfg.swinir_variant,
            "pretrained": "002_lightweightSR_DIV2K_s64w8_SwinIR-S_x2.pth",
            "available": (PROJECT_ROOT / "pretrained" / "swinir" / "002_lightweightSR_DIV2K_s64w8_SwinIR-S_x2.pth").is_file(),
        },
        "frozen_config_summary": {
            "refinement_beta": cfg.refinement_beta,
            "degradation": cfg.degradation.to_dict(),
            "colormap_kelvin": [cfg.colormap.vmin_kelvin, cfg.colormap.vmax_kelvin],
            "eval_seed": cfg.eval_seed,
            "locked_note": "Scientific parameters are frozen; UI does not expose tuning controls.",
        },
        "latest_run": latest,
        "historical_runs": legacy,
        "frozen_evaluations_available": len(frozen_evaluation_summaries()) > 0,
    }


@app.get("/api/scenes")
def api_list_scenes() -> list[dict[str, Any]]:
    return list_scenes()


@app.get("/api/scenes/{scene_id}/patches")
def api_list_patches(
    scene_id: str,
    limit: int = Query(default=500, ge=1, le=5000),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    try:
        return list_patch_ids(scene_id, limit=limit, offset=offset)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e)) from e


@app.get("/api/scenes/{scene_id}/patches/{patch_id}")
def api_patch_meta(scene_id: str, patch_id: str) -> dict[str, Any]:
    try:
        return patch_metadata(scene_id, patch_id)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e)) from e
    except Exception as e:
        raise HTTPException(400, str(e)) from e


@app.get("/api/scenes/{scene_id}/patches/{patch_id}/preview/{kind}")
def api_patch_preview(scene_id: str, patch_id: str, kind: str):
    if kind not in ("thermal_colormap", "rgb"):
        raise HTTPException(400, "kind must be thermal_colormap or rgb")
    try:
        path = ensure_preview(scene_id, patch_id, kind)
    except Exception as e:
        raise HTTPException(404, str(e)) from e
    return FileResponse(path, media_type="image/png")


@app.get("/api/scenes/{scene_id}/overview")
def api_scene_overview(scene_id: str):
    from streaming.overview import ensure_scene_overview
    from streaming.scene_index import frozen_scene_record

    try:
        frozen_scene_record(scene_id)
        path, _ = ensure_scene_overview(scene_id, UI_CACHE_ROOT)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e)) from e
    except Exception as e:
        raise HTTPException(503, f"Scene overview not cached and could not be streamed (offline?): {e}") from e
    return FileResponse(path, media_type="image/png")


@app.get("/api/scenes/{scene_id}/patches/{patch_id}/location")
def api_patch_location(scene_id: str, patch_id: str) -> dict[str, Any]:
    from streaming.overview import ensure_scene_overview

    try:
        loc = patch_location(scene_id, patch_id)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e)) from e
    try:
        _, overview = ensure_scene_overview(scene_id, UI_CACHE_ROOT)
        loc["overview"] = {k: overview[k] for k in ("vmin_kelvin", "vmax_kelvin", "note")}
    except Exception:
        loc["overview"] = None
    return loc


@app.get("/api/frozen-evaluations")
def api_frozen_eval() -> list[dict]:
    return frozen_evaluation_summaries()


@app.get("/api/results/frozen")
def api_frozen_results(
    experiment: Literal["multiscene", "physics"] = Query(default="multiscene"),
    role: Literal["validation", "test_locked"] = Query(default="test_locked"),
) -> dict[str, Any]:
    try:
        return get_frozen_results(experiment, role)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e)) from e


@app.get("/api/history")
def api_history() -> list[dict[str, Any]]:
    return list_runs()


@app.get("/api/runs")
def api_runs() -> list[dict[str, Any]]:
    return list_runs()


@app.get("/api/runs/{run_id}")
def api_run(run_id: str) -> dict[str, Any]:
    job = get_job(run_id)
    if not job:
        raise HTTPException(404, "Run not found")
    return job


@app.post("/api/jobs")
def api_submit_job(body: JobSubmitBody) -> dict[str, Any]:
    try:
        return submit_job(
            mode=body.mode,
            scene_id=body.scene_id,
            patch_id=body.patch_id,
            num_patches=body.num_patches,
            seed=body.seed,
        )
    except RuntimeError as e:
        raise HTTPException(409, str(e)) from e
    except (ValueError, FileNotFoundError) as e:
        raise HTTPException(400, str(e)) from e


@app.get("/api/jobs/{job_id}")
def api_job_status(job_id: str) -> dict[str, Any]:
    job = get_job(job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    return job


@app.get("/api/jobs/{job_id}/logs")
def api_job_logs(job_id: str) -> dict[str, Any]:
    if not get_job(job_id):
        raise HTTPException(404, "Job not found")
    return {"job_id": job_id, "lines": read_job_logs(job_id)}


@app.get("/api/jobs/{job_id}/artifacts")
def api_job_artifacts(job_id: str) -> dict[str, Any]:
    if not get_job(job_id):
        raise HTTPException(404, "Job not found")
    return {"job_id": job_id, "artifacts": list_job_artifacts(job_id)}


@app.get("/api/artifacts/{root_key}/{path:path}")
def serve_artifact(root_key: str, path: str):
    try:
        full = resolve_artifact(root_key, path)
    except PathSecurityError as e:
        raise HTTPException(403, str(e)) from e
    if not full.is_file():
        raise HTTPException(404, "File not found")
    media, _ = mimetypes.guess_type(str(full))
    return FileResponse(full, media_type=media or "application/octet-stream")


@app.get("/api/{rest:path}", include_in_schema=False)
def api_not_found(rest: str):
    # Keep unknown /api/* paths as JSON 404s instead of falling through to the SPA.
    raise HTTPException(404, f"Unknown API endpoint: /api/{rest}")


_DIST = FRONTEND_DIST.resolve()
if (_DIST / "index.html").is_file():
    _INDEX = _DIST / "index.html"

    @app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def serve_frontend(path: str):
        """Serve the built React app; unknown paths return index.html for client-side routes."""
        candidate = (_DIST / path).resolve() if path else _INDEX
        if path and candidate.is_file() and candidate.is_relative_to(_DIST):
            # Hashed bundles under /assets never change, so let browsers cache them.
            cache = "public, max-age=31536000, immutable" if path.startswith("assets/") else "no-cache"
            media, _ = mimetypes.guess_type(str(candidate))
            return FileResponse(candidate, media_type=media, headers={"Cache-Control": cache})
        return FileResponse(_INDEX, media_type="text/html", headers={"Cache-Control": "no-cache"})
else:
    logger.info("frontend/dist not built; API only (run `npm run build` in frontend/ to serve the UI).")


def run() -> None:
    import uvicorn

    from backend.config import API_HOST, API_PORT, LOG_LEVEL

    # Single worker on purpose: job state and the one-job-at-a-time lock live in this process.
    uvicorn.run(
        "backend.main:app",
        host=API_HOST,
        port=API_PORT,
        reload=False,
        workers=1,
        log_level=LOG_LEVEL,
        proxy_headers=True,
    )


if __name__ == "__main__":
    run()
