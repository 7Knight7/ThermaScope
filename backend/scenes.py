"""Scene and patch metadata from real QA dataset manifests (local or streamed)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from backend.config import PROCESSED_ROOT, PROCESSING_MANIFEST, SPLIT_PATH, STREAMING, frozen_config
from pipeline.patch_refs import normalize_patch_key


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def ensure_patch_local(scene_id: str, patch_id: str) -> None:
    """In stream mode, fetch the patch into the stream cache; no-op for local data."""
    if STREAMING:
        from streaming.materialize import materialize_patch

        materialize_patch(scene_id, patch_id, root=PROCESSED_ROOT)


def check_patch_exists(scene_id: str, patch_id: str) -> str:
    """Validate a patch ID without fetching pixels; returns the normalized key."""
    if STREAMING:
        from streaming.scene_index import frozen_scene_record, load_scene_index

        frozen_scene_record(scene_id)
        load_scene_index(scene_id, build=True).window(patch_id)
        return normalize_patch_key(patch_id)
    from pipeline.patch_refs import resolve_patch

    cfg = frozen_config()
    return resolve_patch(cfg.processed_root, scene_id, patch_id, degradation=cfg.degradation).patch_key


def list_scenes() -> list[dict[str, Any]]:
    if not PROCESSING_MANIFEST.is_file():
        return []
    manifest = _load_json(PROCESSING_MANIFEST)
    split = _load_json(SPLIT_PATH) if SPLIT_PATH.is_file() else {}
    split_scenes = split.get("scenes", {})
    out: list[dict[str, Any]] = []
    for scene_id, entry in manifest.get("scenes", {}).items():
        meta_path = PROCESSED_ROOT / scene_id / "metadata.json"
        region = split_scenes.get(scene_id, {})
        out.append(
            {
                "scene_id": scene_id,
                "patches_after_qa": entry.get("patches_after_qa"),
                "thermal_norm": entry.get("thermal_norm"),
                "valid_fraction_after_qa": entry.get("valid_fraction_after_qa"),
                "processed_at": entry.get("processed_at"),
                "split_role": region.get("role"),
                "region": region.get("region"),
                "sensor": region.get("sensor"),
                "acquisition_date": region.get("acquisition_date"),
                "wrs_path_row": region.get("wrs_path_row"),
                "metadata_available": meta_path.is_file(),
                "data_source": "stream" if STREAMING else "local",
            }
        )
    out.sort(key=lambda s: s["scene_id"])
    return out


def list_patch_ids(scene_id: str, *, limit: int | None = None, offset: int = 0) -> dict[str, Any]:
    if STREAMING:
        from streaming.scene_index import frozen_scene_record, load_scene_index

        frozen_scene_record(scene_id)
        index = load_scene_index(scene_id, build=True)
        keys = index.patch_keys
        verified = index.verified
    else:
        from dataset_loader.thermal_dataset import ThermalSatelliteDataset

        if not (PROCESSED_ROOT / scene_id).is_dir():
            raise FileNotFoundError(f"Scene not found: {scene_id}")
        ds = ThermalSatelliteDataset(PROCESSED_ROOT, scene_ids=[scene_id])
        keys = [ref.patch_key for ref in ds.patch_refs]
        verified = True
    total = len(keys)
    slice_keys = keys[offset : offset + limit if limit is not None else None]
    return {"scene_id": scene_id, "total": total, "offset": offset, "patch_ids": slice_keys,
            "data_source": "stream" if STREAMING else "local", "patch_ids_match_processed_qa": verified}


DEMO_SCENE_ID = "LC08_L2SP_144053_20250225_02_T1"
DEMO_PATCH_ID = "000096"


def demo_patch_available() -> bool:
    try:
        if STREAMING:
            from streaming.scene_index import load_scene_index

            load_scene_index(DEMO_SCENE_ID).window(DEMO_PATCH_ID)  # stored index only, no network
        else:
            check_patch_exists(DEMO_SCENE_ID, DEMO_PATCH_ID)
        return True
    except (FileNotFoundError, ValueError):
        return False


def patch_location(scene_id: str, patch_id: str) -> dict[str, Any]:
    """Pixel window of a patch in the full 30 m scene grid (no pixel data is read)."""
    from streaming.scene_index import frozen_scene_record, load_scene_index

    key = normalize_patch_key(patch_id)
    if STREAMING:
        index = load_scene_index(scene_id, build=True)
        row, col, _ = index.window(key)
        size = index.patch_size
    else:
        meta = _load_json(PROCESSED_ROOT / scene_id / "metadata.json")
        coord = next((c for c in meta.get("patch_coordinates", []) if int(c["patch_id"]) == int(key)), None)
        if coord is None:
            raise FileNotFoundError(f"patch {key} not found in {scene_id}")
        row, col, size = int(coord["row"]), int(coord["col"]), int(meta["patch_size"])
    dims = frozen_scene_record(scene_id)["grid"]["dimensions"]
    return {"scene_id": scene_id, "patch_id": key, "row": row, "col": col, "size": size,
            "full_width": dims["width"], "full_height": dims["height"]}


def patch_metadata(scene_id: str, patch_id: str) -> dict[str, Any]:
    from dataset_loader.thermal_dataset import ThermalSatelliteDataset
    from pipeline.patch_refs import resolve_patch

    ensure_patch_local(scene_id, patch_id)
    cfg = frozen_config()
    pref = resolve_patch(PROCESSED_ROOT, scene_id, patch_id, degradation=cfg.degradation)
    ds = ThermalSatelliteDataset(PROCESSED_ROOT, scene_ids=[scene_id], patch_indices=[pref.thermal_dataset_index])
    sample = ds[0]
    meta = ds.get_scene_metadata(scene_id)
    valid = sample["valid_mask"][0].numpy()
    thermal = sample["thermal"][0].numpy()

    valid_count = int(valid.astype(bool).sum())
    h, w = thermal.shape[-2], thermal.shape[-1]
    out = {
        "scene_id": scene_id,
        "patch_id": pref.patch_key,
        "thermal_dataset_index": pref.thermal_dataset_index,
        "sr_dataset_index": pref.sr_dataset_index,
        "height": h,
        "width": w,
        "valid_pixels": valid_count,
        "valid_fraction": valid_count / (h * w) if h * w else 0.0,
        "normalization": {
            "thermal": {
                "mean": meta.thermal_norm.mean,
                "std": meta.thermal_norm.std,
                "method": meta.thermal_norm.method,
            },
        },
        "data_source": "stream" if STREAMING else "local",
        "preview_note": "Explorer previews are derived from prepared 30 m reference patches (not pipeline inference).",
    }
    if STREAMING:
        coords = {c["patch_id"]: c for c in meta.raw.get("patch_coordinates", [])}.get(int(pref.patch_key), {})
        out["window"] = {"row": coords.get("row"), "col": coords.get("col")}
        out["patch_id_matches_processed_qa"] = bool(meta.raw.get("patch_ids_verified_against_processed_qa"))
    return out
