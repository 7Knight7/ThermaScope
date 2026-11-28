"""Export a static, backend-free demo of ThermaScope (for Vercel / any static host).

For every scene it runs the real pipeline (or reuses an existing completed run) on the first
N patches, then snapshots every API response the UI reads as JSON and every image it shows as
WebP under ``frontend/demo-data/``. The frontend built with ``npm run build:demo`` reads those
files instead of calling the API.

    py -m scripts.export_static_demo                 # 7 scenes x first 20 patches
    py -m scripts.export_static_demo --patches 5     # smaller, faster
    py -m scripts.export_static_demo --images-only   # re-export from existing runs, no inference

Resumable: completed runs live in outputs/ui_runs/ and are reused on the next invocation.
Patches that are not cached are streamed from Planetary Computer (needs internet, ~1 min each).
"""

from __future__ import annotations

import argparse
import io
import json
import re
import shutil
import sys
import time
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from PIL import Image

from backend.config import ARTIFACT_ROOTS, PROJECT_ROOT
from backend.main import app

OUT = PROJECT_ROOT / "frontend" / "demo-data"
# Run images the UI never displays (kept out to stay within free static-hosting limits).
SKIP_RUN_FILES = {"B_rgb_guided_legend.png", "C_rgb_overlay_legend.png", "comparison_side_by_side.png"}
LEGACY_ROOTS = ("integrated_pipeline_v1", "guided_colorization_v1")

client = TestClient(app)
_root_variants = {str(PROJECT_ROOT), str(PROJECT_ROOT).replace("\\", "/"), str(PROJECT_ROOT).replace("\\", "\\\\")}


_SEP = r"[\\/]"
_FOREIGN_PROJECT_PATH = re.compile(
    r"(?:[A-Za-z]:" + _SEP + r"|/(?:home|Users)/)(?:[^\"\\/\n]+" + _SEP + r")*?"
    r"((?:outputs|dataset|pretrained|backend|scripts|pipeline|models)" + _SEP + r")"
)
_USER_HOME = re.compile(r"(?:[A-Za-z]:" + _SEP + r"Users" + _SEP + r"|/(?:home|Users)/)[^\"\\/\n]+")


def log(msg: str) -> None:
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def scrub(obj: Any) -> Any:
    """Remove local absolute paths (they would reveal the machine's user folder when published)."""
    if isinstance(obj, dict):
        return {k: scrub(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [scrub(v) for v in obj]
    if isinstance(obj, str):
        for root in _root_variants:
            obj = obj.replace(root + "\\", "").replace(root + "/", "").replace(root, ".")
        # Any other absolute Windows/Unix user path (e.g. from manifests made on another machine):
        # keep only the part from a project folder onwards, else drop the user folder.
        obj = _FOREIGN_PROJECT_PATH.sub(lambda m: m.group(1), obj)
        obj = _USER_HOME.sub("~", obj)
        return obj
    return obj


def get_json(path: str) -> Any:
    r = client.get(path)
    r.raise_for_status()
    return r.json()


def save_json(rel: str, obj: Any) -> None:
    dst = OUT / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(json.dumps(scrub(obj), separators=(",", ":")), encoding="utf-8")


def save_webp(data: bytes | Path, rel: str) -> None:
    dst = (OUT / rel).with_suffix(".webp")
    if dst.is_file():
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    im = Image.open(data if isinstance(data, Path) else io.BytesIO(data))
    if im.mode not in ("RGB", "RGBA"):
        im = im.convert("RGBA")
    im.save(dst, "WEBP", quality=80, method=6)


def save_image_endpoint(path: str, rel: str) -> bool:
    if (OUT / rel).with_suffix(".webp").is_file():
        return True
    r = client.get(path)
    if r.status_code != 200:
        log(f"  ! {path} -> HTTP {r.status_code}")
        return False
    save_webp(r.content, rel)
    return True


def export_artifact_dir(root_key: str, rel_dir: str = "") -> None:
    base = ARTIFACT_ROOTS[root_key] / rel_dir
    for png in base.rglob("*.png"):
        if png.name in SKIP_RUN_FILES:
            continue
        rel = png.relative_to(ARTIFACT_ROOTS[root_key]).as_posix()
        save_webp(png, f"artifacts/{root_key}/{rel}")


def run_patch(scene_id: str, patch_id: str, existing: dict[tuple[str, str], str], allow_run: bool) -> str | None:
    if (scene_id, patch_id) in existing:
        return existing[(scene_id, patch_id)]
    if not allow_run:
        return None
    for attempt in (1, 2):
        r = client.post("/api/jobs", json={"mode": "single", "scene_id": scene_id, "patch_id": patch_id})
        if r.status_code == 409:
            time.sleep(5)
            continue
        if r.status_code != 200:
            log(f"  ! submit {scene_id}/{patch_id}: {r.status_code} {r.text[:200]}")
            return None
        job_id = r.json()["job_id"]
        t0 = time.time()
        while True:
            time.sleep(2)
            job = get_json(f"/api/jobs/{job_id}")
            if job["status"] in ("completed", "failed"):
                break
            if time.time() - t0 > 900:
                log(f"  ! {job_id} timed out")
                return None
        if job["status"] == "completed":
            log(f"  ran {scene_id}/{patch_id} in {time.time() - t0:.0f}s")
            return job_id
        log(f"  ! {scene_id}/{patch_id} failed (attempt {attempt}): {job.get('error')}")
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--patches", type=int, default=20, help="Patches per scene (first N)")
    ap.add_argument("--images-only", action="store_true", help="Do not run inference; export existing runs")
    ap.add_argument("--clean", action="store_true", help="Delete frontend/demo-data first")
    args = ap.parse_args()

    if args.clean and OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True, exist_ok=True)

    # Reuse completed single-patch runs that already exist.
    existing: dict[tuple[str, str], str] = {}
    for r in get_json("/api/runs"):
        if r.get("mode") == "single" and r.get("status") == "completed" and r.get("stage_artifacts"):
            pid = r.get("patch_id") or (r.get("patch_ids") or [None])[0]
            existing.setdefault((r.get("scene_id"), pid), r["run_id"])

    scenes = get_json("/api/scenes")
    demo_runs: dict[str, str] = {}  # "scene|patch" -> run_id
    failures: list[str] = []

    for scene in scenes:
        sid = scene["scene_id"]
        log(f"Scene {sid}")
        candidates = get_json(f"/api/scenes/{sid}/patches?limit={args.patches + 10}&offset=0")["patch_ids"]
        chosen: list[str] = []
        for pid in candidates:
            if len(chosen) == args.patches:
                break
            run_id = run_patch(sid, pid, existing, allow_run=not args.images_only)
            if not run_id:
                failures.append(f"{sid}/{pid}")
                continue
            chosen.append(pid)
            demo_runs[f"{sid}|{pid}"] = run_id

            base = f"scenes/{sid}/patches/{pid}"
            save_json(f"{base}.json", get_json(f"/api/scenes/{sid}/patches/{pid}"))
            save_json(f"{base}/location.json", get_json(f"/api/scenes/{sid}/patches/{pid}/location"))
            for kind in ("thermal_colormap", "rgb"):
                save_image_endpoint(f"/api/scenes/{sid}/patches/{pid}/preview/{kind}", f"{base}/preview/{kind}.png")

            for prefix in ("runs", "jobs"):
                save_json(f"{prefix}/{run_id}.json", get_json(f"/api/runs/{run_id}"))
            save_json(f"jobs/{run_id}/logs.json", get_json(f"/api/jobs/{run_id}/logs"))
            save_json(f"jobs/{run_id}/artifacts.json", get_json(f"/api/jobs/{run_id}/artifacts"))
            export_artifact_dir("ui_runs", run_id)

        save_json(f"scenes/{sid}/patches.json", {"total": len(chosen), "patch_ids": chosen, "demo_subset": True})
        save_image_endpoint(f"/api/scenes/{sid}/overview", f"scenes/{sid}/overview.png")
        log(f"  {len(chosen)} patches exported")

    # Global endpoints.
    demo_ids = set(demo_runs.values())
    history = [r for r in get_json("/api/history") if r["run_id"] in demo_ids or r["run_id"] in LEGACY_ROOTS]
    save_json("history.json", history)
    save_json("runs.json", history)
    for legacy in LEGACY_ROOTS:
        save_json(f"runs/{legacy}.json", get_json(f"/api/runs/{legacy}"))
        export_artifact_dir(legacy)

    save_json("scenes.json", scenes)
    first_scene = "LC08_L2SP_144053_20250225_02_T1"
    first_patch = next((k.split("|")[1] for k in demo_runs if k.startswith(first_scene + "|")), None)
    overview = get_json("/api/overview")
    overview.update(
        data_source="demo",
        demo_patch_id=first_patch,
        demo_patch_available=first_patch is not None,
        latest_run=next((r for r in history if r["run_id"] == demo_runs.get(f"{first_scene}|{first_patch}")), None),
    )
    save_json("overview.json", overview)

    health = get_json("/api/health")
    health.update(
        data_source="demo",
        data_source_note="Static demo: precomputed outputs from the real pipeline for the first "
        f"{args.patches} patches of each scene. No backend is running.",
        inference_busy=False,
    )
    save_json("health.json", health)

    for exp in ("multiscene", "physics"):
        for role in ("validation", "test_locked"):
            save_json(f"results/frozen/{exp}__{role}.json", get_json(f"/api/results/frozen?experiment={exp}&role={role}"))
    save_json("frozen-evaluations.json", get_json("/api/frozen-evaluations"))
    save_json("demo-index.json", {"runs": demo_runs, "default_scene": first_scene, "default_patch": first_patch,
                                  "patches_per_scene": args.patches})

    size = sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file()) / 1e6
    files = sum(1 for f in OUT.rglob("*") if f.is_file())
    log(f"Done: {len(demo_runs)} patches, {files} files, {size:.1f} MB in {OUT}")
    if failures:
        log(f"Skipped (failed) patches: {', '.join(failures)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
