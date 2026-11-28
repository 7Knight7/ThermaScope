"""Turn streamed windows into processed_qa-format patch files, one patch at a time."""

from __future__ import annotations

import json
import logging
import random
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from preprocessing.constants import PROJECT_ROOT, REQUIRED_BANDS
from preprocessing.export_numpy import verify_patch_record
from preprocessing.masking import build_per_band_valid_masks, combine_valid_mask
from preprocessing.patchify import PatchRecord
from preprocessing.qa_mask import QA_RULES_VERSION, decode_flags, qa_exclusion_mask, rules_metadata
from preprocessing.radiometric import radiometric_convert_scene
from streaming.scene_index import SceneIndex, frozen_scene_ids, frozen_scene_record, load_scene_index

logger = logging.getLogger(__name__)

STREAM_ROOT = PROJECT_ROOT / "dataset" / "processed_qa_stream"
SPLIT_PATH = PROJECT_ROOT / "dataset" / "splits" / "scene_split_qa_v1.json"
MANIFEST_NAME = "processing_manifest.json"

_lock = threading.RLock()


def _zscore(values: np.ndarray, valid_mask: np.ndarray, mean: float, std: float) -> np.ndarray:
    """Same arithmetic as preprocessing.normalize, with the stored scene statistics."""
    out = np.full(values.shape, np.nan, dtype=np.float32)
    valid = valid_mask & np.isfinite(values)
    out[valid] = ((values[valid] - mean) / std).astype(np.float32)
    return out


def process_window(
    dn_bands: Mapping[str, np.ndarray],
    nodata_values: Mapping[str, float | None],
    qa: np.ndarray,
    normalization: Mapping[str, Any],
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """qa_v1 processing of one window: (thermal_norm HxW, rgb_norm HxWx3, valid_mask).

    Every step is per pixel, so a window gives exactly the values of the same window
    cut from a full-scene run, provided the scene's stored z-score statistics are used.
    """
    dn = {name: np.asarray(dn_bands[name], dtype=np.float64) for name in REQUIRED_BANDS}
    per_band_valid = build_per_band_valid_masks(dn, dict(nodata_values))
    valid = combine_valid_mask(per_band_valid) & ~qa_exclusion_mask(decode_flags(qa))
    thermal_k, rgb_refl, _ = radiometric_convert_scene(dn, per_band_valid)
    t = normalization["thermal"]
    thermal = _zscore(thermal_k, valid, float(t["mean"]), float(t["std"]))
    rgb = np.full(rgb_refl.shape, np.nan, dtype=np.float32)
    for c, ch in enumerate(normalization["rgb"]):
        rgb[..., c] = _zscore(rgb_refl[..., c], valid, float(ch["mean"]), float(ch["std"]))
    return thermal, rgb, valid


def _split_scenes() -> dict[str, Any]:
    if not SPLIT_PATH.is_file():
        return {}
    return json.loads(SPLIT_PATH.read_text(encoding="utf-8")).get("scenes", {})


def _try_index(scene_id: str) -> SceneIndex | None:
    try:
        return load_scene_index(scene_id)
    except FileNotFoundError:
        return None


def _cached_keys(scene_dir: Path) -> list[str]:
    return sorted(p.stem.removeprefix("patch_") for p in (scene_dir / "thermal").glob("patch_*.npy"))


def _write_json(path: Path, data: dict[str, Any]) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp.replace(path)


def _write_scene_metadata(root: Path, scene_id: str) -> None:
    record = frozen_scene_record(scene_id)
    index = _try_index(scene_id)
    scene_dir = root / scene_id
    (scene_dir / "thermal").mkdir(parents=True, exist_ok=True)
    (scene_dir / "rgb").mkdir(parents=True, exist_ok=True)
    total = record["patches"]["after_qa"]
    meta = {
        "scene_id": scene_id,
        "data_source": "planetary_computer_stream",
        "processing_version": QA_RULES_VERSION,
        "crs": record["grid"]["crs"],
        "original_dimensions": record["grid"]["dimensions"],
        "bounds": record["grid"]["bounds"],
        "normalization": record["normalization"],
        "normalization_source": "outputs/dataset_expansion/qa_dataset_report.json (statistics of the "
                                "full processed_qa scene; never recomputed from streamed patches)",
        "qa_masking": {"rules": rules_metadata()},
        "patch_size": index.patch_size if index else 256,
        "stride": index.stride if index else 128,
        "max_invalid_percent": index.max_invalid_percent if index else 10.0,
        # Counts describe the files present here, so the dataset loader sees a consistent folder.
        "patches_generated": len(_cached_keys(scene_dir)),
        "patches_skipped": total["rejected"],
        "patches_in_full_scene": total["accepted"],
        "patch_ids_verified_against_processed_qa": bool(index and index.verified),
        "patch_coordinates": index.patch_coordinates() if index else [],
        "thermal_data_representation": {"exported": "z_score_normalized_kelvin",
                                        "physical_units_before_normalization": "kelvin"},
        "rgb_data_representation": {"exported": "z_score_normalized_reflectance",
                                    "physical_units_before_normalization": "unitless_surface_reflectance"},
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    _write_json(scene_dir / "metadata.json", meta)


def bootstrap_stream_root(root: Path = STREAM_ROOT) -> Path:
    """Create the stream root with a manifest and per-scene metadata (no pixels fetched)."""
    with _lock:
        root.mkdir(parents=True, exist_ok=True)
        split = _split_scenes()
        scenes = {}
        for scene_id in frozen_scene_ids():
            record = frozen_scene_record(scene_id)
            _write_scene_metadata(root, scene_id)
            scenes[scene_id] = {
                "scene_id": scene_id,
                "patches_after_qa": record["patches"]["after_qa"]["accepted"],
                "patches_before_qa": record["patches"]["before_qa"]["accepted"],
                "valid_fraction_before_qa": record["valid_percent_before_qa"] / 100.0,
                "valid_fraction_after_qa": record["valid_percent_after_qa"] / 100.0,
                "thermal_norm": record["normalization"]["thermal"],
                "split_role": split.get(scene_id, {}).get("role"),
                "stream_index_available": _try_index(scene_id) is not None,
            }
        _write_json(root / MANIFEST_NAME, {
            "processing_version": QA_RULES_VERSION,
            "data_source": "planetary_computer_stream",
            "note": "Patches are fetched on demand from Planetary Computer and cached here; "
                    "full scenes are never downloaded.",
            "hr_reference_note": "thermal patches are the 30 m Landsat reference, not sub-30 m ground truth",
            "scenes": scenes,
        })
    return root


def materialize_patch(scene_id: str, patch_id: str, root: Path = STREAM_ROOT) -> dict[str, Any]:
    """Make sure ``<root>/<scene>/{thermal,rgb}/patch_<id>.npy`` exist, streaming them if needed."""
    from rasterio.windows import Window

    from streaming.source import read_band

    index = load_scene_index(scene_id, build=True)
    row, col, expected_invalid = index.window(patch_id)
    key = f"{int(str(patch_id).strip()):06d}"
    scene_dir = root / scene_id
    thermal_path = scene_dir / "thermal" / f"patch_{key}.npy"
    rgb_path = scene_dir / "rgb" / f"patch_{key}.npy"
    info = {"scene_id": scene_id, "patch_id": key, "row": row, "col": col,
            "ids_verified": index.verified}

    with _lock:
        if not (root / MANIFEST_NAME).is_file() or not (scene_dir / "metadata.json").is_file():
            bootstrap_stream_root(root)
        if thermal_path.is_file() and rgb_path.is_file():
            return info | {"cached": True}

        size = index.patch_size
        window = Window(col, row, size, size)
        dn_bands, nodata = {}, {}
        try:
            for band in REQUIRED_BANDS:
                data, binfo = read_band(scene_id, band, window)
                dn_bands[band], nodata[band] = data, binfo["nodata"]
            qa, _ = read_band(scene_id, "QA_PIXEL", window)
        except Exception as exc:
            raise RuntimeError(
                f"Patch {key} of {scene_id} is not cached and could not be streamed from Planetary "
                f"Computer (are you offline?). Pick a cached patch or reconnect. Details: {exc}"
            ) from exc

        record = frozen_scene_record(scene_id)
        thermal, rgb, valid = process_window(dn_bands, nodata, qa, record["normalization"])
        invalid_fraction = 1.0 - (np.count_nonzero(valid) / valid.size)
        if invalid_fraction > index.max_invalid_percent / 100.0:
            raise RuntimeError(f"{scene_id} patch {key}: {invalid_fraction:.1%} invalid pixels "
                               f"(index expected {expected_invalid:.1%}); refusing to export")
        verify_patch_record(PatchRecord(int(key), row, col, thermal, rgb, invalid_fraction), size)

        for path, arr in ((thermal_path, thermal), (rgb_path, rgb)):
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(path.stem + ".tmp.npy")
            np.save(tmp, arr)
            tmp.replace(path)
        _write_scene_metadata(root, scene_id)
        logger.info("Streamed %s patch %s (row %d, col %d)", scene_id, key, row, col)
        return info | {"cached": False, "invalid_fraction": invalid_fraction}


def validation_sample_keys(index: SceneIndex, num_patches: int, seed: int) -> list[str]:
    """Patch keys pipeline.integrated.run_validation_sample would pick on the full scene."""
    size = index.patch_size
    candidates = [i for i, (r, c, _) in enumerate(index.windows) if r % size == 0 and c % size == 0]
    rng = random.Random(seed)
    picked = sorted(rng.sample(candidates, min(num_patches, len(candidates))))
    return [f"{i + 1:06d}" for i in picked]
