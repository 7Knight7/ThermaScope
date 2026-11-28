"""Colorization integrity: no thermal mutation, masks, determinism, shape."""

from __future__ import annotations

import numpy as np

from colorization.methods import method_rgb_guided, method_rgb_overlay, method_standard_colormap
from colorization.pipeline import ColorizationInputs, apply_all_methods
from colorization.types import ColormapConfig, GuidedColorizationConfig, OverlayConfig


def _sample():
    rng = np.random.default_rng(0)
    h = 32
    thermal = rng.normal(300, 5, (h, h))
    rgb = rng.normal(0.05, 0.02, (h, h, 3))
    valid = np.ones((h, h), dtype=bool)
    valid[:3, :] = False
    thermal[~valid] = np.nan
    rgb[~valid] = np.nan
    return thermal, rgb, valid


def test_thermal_array_not_mutated():
    thermal, rgb, valid = _sample()
    inputs = ColorizationInputs(thermal, rgb, valid)
    before = inputs.thermal_kelvin.copy()
    apply_all_methods(inputs)
    assert np.allclose(before, inputs.thermal_kelvin, equal_nan=True, rtol=0, atol=0)


def test_output_shapes_and_determinism():
    thermal, rgb, valid = _sample()
    cfg = ColormapConfig(vmin_kelvin=290, vmax_kelvin=310)
    a1, _ = method_standard_colormap(thermal, valid, cfg)
    a2, _ = method_standard_colormap(thermal, valid, cfg)
    assert a1.shape == (32, 32, 3)
    assert np.array_equal(a1, a2)


def test_invalid_pixels_transparent():
    thermal, rgb, valid = _sample()
    _, rgba = method_standard_colormap(thermal, valid, ColormapConfig())
    assert rgba[~valid, 3].max() == 0


def test_guided_and_overlay_finite_on_valid():
    thermal, rgb, valid = _sample()
    g, _ = method_rgb_guided(thermal, rgb, valid, GuidedColorizationConfig())
    o, _ = method_rgb_overlay(thermal, rgb, valid, OverlayConfig())
    assert np.all(np.isfinite(g[valid]))
    assert np.all(np.isfinite(o[valid]))


def test_apply_all_methods_keys():
    thermal, rgb, valid = _sample()
    out = apply_all_methods(ColorizationInputs(thermal, rgb, valid))
    assert set(out) >= {"standard_colormap", "rgb_guided", "rgb_overlay", "thermal_kelvin_unchanged"}
    assert out["thermal_kelvin_unchanged"]


def test_box_filter_matches_uniform_mean():
    from colorization._boxfilter import box_filter

    x = np.random.default_rng(1).normal(size=(30, 41))
    for r in (1, 3, 8):
        pad = np.pad(x, r, mode="edge")
        ref = np.array([[pad[i:i + 2 * r + 1, j:j + 2 * r + 1].mean() for j in range(41)] for i in range(30)])
        assert np.allclose(box_filter(x, r), ref)
    assert np.allclose(box_filter(np.ones((10, 10)), 2), 1.0)


def test_display_rgb_is_true_colour_order():
    from colorization.methods import reflectance_to_display_rgb

    refl = np.full((8, 8, 3), 0.02)  # stored as SR_B2 (blue), SR_B3 (green), SR_B4 (red)
    refl[:4, :, 2] = 0.30  # red band bright in the top half
    disp = reflectance_to_display_rgb(refl, np.ones((8, 8), bool))
    assert disp[0, 0, 0] > 0.9 and disp[0, 0, 2] < 0.1  # shown as red, not blue


def test_display_rgb_stretch_is_not_dark():
    from colorization.methods import reflectance_to_display_rgb

    rng = np.random.default_rng(2)
    refl = rng.uniform(0.02, 0.07, (64, 64, 3))  # dark vegetated scene like Kerala
    disp = reflectance_to_display_rgb(refl, np.ones((64, 64), bool))
    assert 0.3 < disp.mean() < 0.7


def test_rgb_boundaries_visible_and_colours_kept_elsewhere():
    h = 64
    thermal = np.full((h, h), 305.0)
    rgb = np.full((h, h, 3), 0.03)
    rgb[:, 32:] = 0.15  # one sharp land-cover boundary at column 32
    valid = np.ones((h, h), bool)
    cfg = GuidedColorizationConfig()
    a, _ = method_standard_colormap(thermal, valid, cfg.colormap)
    b, _ = method_rgb_guided(thermal, rgb, valid, cfg)
    diff = np.abs(a - b).max(-1)
    assert diff[:, 31:33].min() > 0.2  # boundary clearly drawn
    assert diff[:, :28].max() == 0 and diff[:, 36:].max() == 0  # temperature colours untouched
