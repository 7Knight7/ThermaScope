"""Error-map panel and scene-overview helpers (offline)."""

from __future__ import annotations

import numpy as np
import pytest
from PIL import Image

from backend.stage_outputs import save_error_panel
from streaming.overview import render_overview
from streaming.scene_index import INDEX_DIR


def test_error_panel_means_and_file(tmp_path):
    ref = np.full((32, 32), 300.0)
    ref[0, 0] = np.nan
    preds = {"LR": ref + 0.5, "Refined": ref - 0.1}
    preds["LR"][5, 5] = np.nan
    means = save_error_panel(tmp_path / "e.png", preds, ref)
    assert means["LR"] == pytest.approx(0.5)
    assert means["Refined"] == pytest.approx(0.1)
    assert Image.open(tmp_path / "e.png").size[0] > 300


def test_overview_render_masks_outside_footprint(tmp_path):
    k = np.linspace(290, 320, 100 * 80).reshape(100, 80)
    k[:, :10] = np.nan
    rng = render_overview(k, tmp_path / "o.png")
    rgba = np.asarray(Image.open(tmp_path / "o.png"))
    assert rgba[:, :10, 3].max() == 0 and rgba[:, 10:, 3].min() == 255
    assert 290 < rng["vmin_kelvin"] < rng["vmax_kelvin"] < 320


def test_patch_location_matches_index(monkeypatch):
    if not (INDEX_DIR / "LC08_L2SP_144053_20250225_02_T1.json").is_file():
        pytest.skip("stream index not built")
    import backend.scenes as scenes

    monkeypatch.setattr(scenes, "STREAMING", True)
    loc = scenes.patch_location("LC08_L2SP_144053_20250225_02_T1", "96")
    assert (loc["row"], loc["col"], loc["size"]) == (768, 4096, 256)
    assert (loc["full_width"], loc["full_height"]) == (7561, 7721)
