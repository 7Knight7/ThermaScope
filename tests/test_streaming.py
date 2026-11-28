"""Streamed-patch equivalence with processed_qa processing (offline; no network)."""

from __future__ import annotations

import json
import random
from types import SimpleNamespace

import numpy as np
import pytest

from evaluation.evaluate_multiscene import select_patch_indices
from preprocessing.masking import build_per_band_valid_masks, combine_valid_mask
from preprocessing.normalize import normalize_scene_arrays
from preprocessing.patchify import extract_patches
from preprocessing.pipeline_qa import count_accepted_windows
from preprocessing.qa_mask import decode_flags, qa_exclusion_mask
from preprocessing.radiometric import radiometric_convert_scene
from streaming.materialize import process_window, validation_sample_keys
from streaming.scene_index import (
    INDEX_DIR,
    SceneIndex,
    accepted_windows,
    frozen_scene_ids,
    frozen_scene_record,
    load_scene_index,
)

BANDS = ("ST_B10", "SR_B2", "SR_B3", "SR_B4")


def _synthetic_scene(seed: int = 0, h: int = 700, w: int = 650):
    rng = np.random.default_rng(seed)
    dn = {
        "ST_B10": rng.integers(42000, 52000, (h, w)).astype(np.float64),
        "SR_B2": rng.integers(8000, 14000, (h, w)).astype(np.float64),
        "SR_B3": rng.integers(8000, 15000, (h, w)).astype(np.float64),
        "SR_B4": rng.integers(8000, 16000, (h, w)).astype(np.float64),
    }
    dn["ST_B10"][:90, :200] = 0  # thermal NoData not flagged in QA (as on the Kerala coast)
    dn["SR_B2"][400:405, 10:20] = 0
    qa = np.zeros((h, w), dtype=np.uint16)
    qa[:, :40] = 1  # fill
    qa[300:420, 300:460] |= 1 << 3  # cloud
    qa[500:520, :] |= 1 << 4  # cloud shadow
    return dn, {b: 0.0 for b in BANDS}, qa


def test_accepted_windows_match_extract_patches():
    dn, nodata, qa = _synthetic_scene()
    per_band = build_per_band_valid_masks(dn, nodata)
    valid = combine_valid_mask(per_band) & ~qa_exclusion_mask(decode_flags(qa))
    windows, rejected = accepted_windows(valid)
    thermal, rgb, _ = radiometric_convert_scene(dn, per_band)
    extraction = extract_patches(thermal, rgb, valid)
    assert [(p.row, p.col) for p in extraction.patches] == [(r, c) for r, c, _ in windows]
    assert rejected == extraction.skipped_count
    assert (len(windows), rejected) == count_accepted_windows(valid, 256, 128, 10.0)


def test_qa_only_mask_never_undercounts():
    dn, nodata, qa = _synthetic_scene()
    qa_valid = ~qa_exclusion_mask(decode_flags(qa))
    full_valid = combine_valid_mask(build_per_band_valid_masks(dn, nodata)) & qa_valid
    qa_set = {(r, c) for r, c, _ in accepted_windows(qa_valid)[0]}
    full_set = {(r, c) for r, c, _ in accepted_windows(full_valid)[0]}
    assert full_set <= qa_set


def test_window_processing_equals_full_scene_processing():
    dn, nodata, qa = _synthetic_scene(seed=3)
    per_band = build_per_band_valid_masks(dn, nodata)
    valid = combine_valid_mask(per_band) & ~qa_exclusion_mask(decode_flags(qa))
    thermal_k, rgb_refl, _ = radiometric_convert_scene(dn, per_band)
    thermal_norm, rgb_norm, params = normalize_scene_arrays(thermal_k, rgb_refl, valid)
    extraction = extract_patches(thermal_norm, rgb_norm, valid)
    stored = json.loads(json.dumps(params.to_metadata()))  # as read back from the dataset report

    assert extraction.patches
    for patch in extraction.patches:
        sl = (slice(patch.row, patch.row + 256), slice(patch.col, patch.col + 256))
        t, rgb, _ = process_window({b: dn[b][sl] for b in BANDS}, nodata, qa[sl], stored)
        assert t.dtype == np.float32 and rgb.dtype == np.float32
        assert np.array_equal(t, patch.thermal, equal_nan=True)
        assert np.array_equal(rgb, patch.rgb, equal_nan=True)


def test_validation_sample_keys_match_run_validation_sample_selection():
    rng = random.Random(7)
    windows = tuple((r, c, 0.0) for r in range(0, 4000, 128) for c in range(0, 4000, 128) if rng.random() < 0.7)
    index = SceneIndex("S", 256, 128, 10.0, True, windows, {})
    coords = [{"patch_id": i, "row": r, "col": c} for i, (r, c, _) in enumerate(windows, start=1)]
    fake = SimpleNamespace(base_dataset=SimpleNamespace(
        metadata_by_scene={"S": SimpleNamespace(patch_size=256, raw={"patch_coordinates": coords})},
        patch_refs=[SimpleNamespace(scene_id="S", patch_id=i) for i in range(1, len(windows) + 1)],
    ))
    for seed in (42, 1, 2026):
        expected_idx = sorted(random.Random(seed).sample(select_patch_indices(fake, "non_overlapping"), 4))
        assert validation_sample_keys(index, 4, seed) == [f"{i + 1:06d}" for i in expected_idx]


def test_scene_index_rejects_unknown_patch():
    index = SceneIndex("S", 256, 128, 10.0, True, ((0, 0, 0.0), (0, 128, 0.0)), {})
    assert index.window("2")[:2] == (0, 128)
    with pytest.raises(FileNotFoundError):
        index.window("000003")
    with pytest.raises(FileNotFoundError):
        index.window("abc")


@pytest.mark.parametrize("scene_id", frozen_scene_ids())
def test_shipped_indexes_are_verified(scene_id):
    if not (INDEX_DIR / f"{scene_id}.json").is_file():
        pytest.skip("stream index not built")
    index = load_scene_index(scene_id)
    expected = frozen_scene_record(scene_id)["patches"]["after_qa"]
    assert index.verified
    assert len(index.windows) == expected["accepted"]
    assert index.raw["rejected"] == expected["rejected"]
