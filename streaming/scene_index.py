"""Exact patch numbering for streamed scenes.

``processed_qa`` numbers patches 1..N over the 256 x 256 / stride 128 windows that pass
the 10 % invalid rule, in raster order (:func:`preprocessing.patchify.extract_patches`).
Reproducing those IDs needs the scene-wide valid mask, so an index is built once per
scene and stored as a small JSON file under ``dataset/stream_index``.

The index mask is QA_PIXEL exclusions plus ST_B10 NoData (SR bands are added only when
needed). Leaving out a band can only make the mask *more* permissive, so the accepted
window set is a superset of the true one; when its size equals the accepted count
recorded for processed_qa, the two sets - and therefore every patch ID - are identical.
"""

from __future__ import annotations

import json
import logging
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable

import numpy as np

from preprocessing.constants import (
    DEFAULT_MAX_INVALID_PERCENT,
    DEFAULT_PATCH_SIZE,
    DEFAULT_STRIDE,
    PROJECT_ROOT,
    RGB_BANDS,
    THERMAL_BAND,
)
from preprocessing.qa_mask import QA_RULES_VERSION, decode_flags, qa_exclusion_mask

logger = logging.getLogger(__name__)

INDEX_VERSION = "stream_index_v1"
INDEX_DIR = PROJECT_ROOT / "dataset" / "stream_index"
FROZEN_REPORT = PROJECT_ROOT / "outputs" / "dataset_expansion" / "qa_dataset_report.json"

_build_locks: dict[str, threading.Lock] = {}
_build_locks_guard = threading.Lock()


@lru_cache(maxsize=1)
def _frozen_records() -> dict[str, dict[str, Any]]:
    if not FROZEN_REPORT.is_file():
        raise FileNotFoundError(f"Frozen dataset report missing: {FROZEN_REPORT}")
    records = json.loads(FROZEN_REPORT.read_text(encoding="utf-8"))
    return {r["scene_id"]: r for r in records}


def frozen_scene_ids() -> list[str]:
    return sorted(_frozen_records())


def frozen_scene_record(scene_id: str) -> dict[str, Any]:
    """Grid, normalization statistics and patch counts recorded when processed_qa was built."""
    try:
        return _frozen_records()[scene_id]
    except KeyError:
        raise FileNotFoundError(f"Scene not in the frozen qa_v1 dataset: {scene_id}") from None


def accepted_windows(
    valid_mask: np.ndarray,
    patch_size: int = DEFAULT_PATCH_SIZE,
    stride: int = DEFAULT_STRIDE,
    max_invalid_percent: float = DEFAULT_MAX_INVALID_PERCENT,
) -> tuple[list[tuple[int, int, float]], int]:
    """(row, col, invalid_fraction) of accepted windows in extract_patches order, plus rejected count."""
    height, width = valid_mask.shape
    integral = np.pad(valid_mask.astype(np.int64).cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    limit = max_invalid_percent / 100.0
    area = patch_size * patch_size
    accepted: list[tuple[int, int, float]] = []
    rejected = 0
    for row in range(0, height - patch_size + 1, stride):
        for col in range(0, width - patch_size + 1, stride):
            r1, c1 = row + patch_size, col + patch_size
            valid = int(integral[r1, c1] - integral[row, c1] - integral[r1, col] + integral[row, col])
            invalid_fraction = 1.0 - (valid / area)
            if valid == 0 or invalid_fraction > limit:
                rejected += 1
            else:
                accepted.append((row, col, invalid_fraction))
    return accepted, rejected


@dataclass(frozen=True)
class SceneIndex:
    scene_id: str
    patch_size: int
    stride: int
    max_invalid_percent: float
    verified: bool
    windows: tuple[tuple[int, int, float], ...]
    raw: dict[str, Any]

    @property
    def patch_keys(self) -> list[str]:
        return [f"{i:06d}" for i in range(1, len(self.windows) + 1)]

    def window(self, patch_key: str) -> tuple[int, int, float]:
        s = str(patch_key).strip()
        if not s.isdigit() or not 1 <= int(s) <= len(self.windows):
            raise FileNotFoundError(f"patch {patch_key} not in stream index of {self.scene_id} "
                                    f"(valid IDs 000001-{len(self.windows):06d})")
        return self.windows[int(s) - 1]

    def patch_coordinates(self) -> list[dict[str, Any]]:
        return [{"patch_id": i, "row": r, "col": c, "invalid_fraction": f}
                for i, (r, c, f) in enumerate(self.windows, start=1)]


def index_path(scene_id: str, index_dir: Path = INDEX_DIR) -> Path:
    return index_dir / f"{scene_id}.json"


def _parse_index(raw: dict[str, Any]) -> SceneIndex:
    if raw.get("version") != INDEX_VERSION:
        raise ValueError(f"Unsupported stream index version {raw.get('version')!r}")
    return SceneIndex(
        scene_id=raw["scene_id"],
        patch_size=int(raw["settings"]["patch_size"]),
        stride=int(raw["settings"]["stride"]),
        max_invalid_percent=float(raw["settings"]["max_invalid_percent"]),
        verified=bool(raw["verified"]),
        windows=tuple((int(r), int(c), float(f)) for r, c, f in raw["windows"]),
        raw=raw,
    )


_loaded: dict[str, SceneIndex] = {}


def load_scene_index(scene_id: str, *, build: bool = False, index_dir: Path = INDEX_DIR) -> SceneIndex:
    """Load the stored index; with ``build=True`` stream and build it if missing (~1-2 min)."""
    if scene_id in _loaded and index_dir == INDEX_DIR:
        return _loaded[scene_id]
    path = index_path(scene_id, index_dir)
    if not path.is_file():
        if not build:
            raise FileNotFoundError(f"No stream index for {scene_id}; build it with "
                                    f"py -m streaming build-index --scene-ids {scene_id}")
        build_scene_index(scene_id, index_dir=index_dir)
    index = _parse_index(json.loads(path.read_text(encoding="utf-8")))
    if index_dir == INDEX_DIR:
        _loaded[scene_id] = index
    return index


def build_scene_index(
    scene_id: str,
    *,
    index_dir: Path = INDEX_DIR,
    log: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Stream QA_PIXEL and ST_B10 once, derive the exact window list, verify and save it."""
    from streaming.source import check_grid, read_band

    say = log or logger.info
    with _build_locks_guard:
        lock = _build_locks.setdefault(scene_id, threading.Lock())
    with lock:
        path = index_path(scene_id, index_dir)
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
        record = frozen_scene_record(scene_id)
        expected = record["patches"]["after_qa"]

        say(f"{scene_id}: streaming QA_PIXEL")
        qa, info = read_band(scene_id, "QA_PIXEL")
        check_grid(scene_id, info, record["grid"])
        valid = ~qa_exclusion_mask(decode_flags(qa))
        del qa

        bands_used = ["QA_PIXEL"]
        windows, rejected = accepted_windows(valid)
        for band in (THERMAL_BAND, *RGB_BANDS):
            if len(windows) == expected["accepted"]:
                break
            say(f"{scene_id}: {len(windows)} windows vs {expected['accepted']} expected; "
                f"streaming {band} NoData mask")
            data, binfo = read_band(scene_id, band)
            check_grid(scene_id, binfo, record["grid"])
            valid &= np.isfinite(data)
            if binfo["nodata"] is not None:
                valid &= data != binfo["nodata"]
            del data
            bands_used.append(band)
            windows, rejected = accepted_windows(valid)

        verified = len(windows) == expected["accepted"] and rejected == expected["rejected"]
        raw = {
            "version": INDEX_VERSION,
            "scene_id": scene_id,
            "built_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "source": "Microsoft Planetary Computer STAC, collection landsat-c2-l2",
            "processing_version": QA_RULES_VERSION,
            "settings": {"patch_size": DEFAULT_PATCH_SIZE, "stride": DEFAULT_STRIDE,
                         "max_invalid_percent": DEFAULT_MAX_INVALID_PERCENT},
            "grid": record["grid"],
            "mask_bands_used": bands_used,
            "accepted": len(windows),
            "rejected": rejected,
            "expected_from_processed_qa": {"accepted": expected["accepted"], "rejected": expected["rejected"]},
            "verified": verified,
            "verification_note": (
                "Accepted/rejected counts equal processed_qa; the index mask can only be more "
                "permissive than the full qa_v1 mask, so the window sets and patch IDs are identical."
                if verified else
                "Counts differ from processed_qa: patch IDs in this index are stream-local and "
                "must not be compared with processed_qa IDs or frozen results."
            ),
            "windows": [[r, c, round(f, 8)] for r, c, f in windows],
        }
        index_dir.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(raw, separators=(",", ":")), encoding="utf-8")
        tmp.replace(path)
        say(f"{scene_id}: index saved ({len(windows)} patches, verified={verified})")
        return raw
