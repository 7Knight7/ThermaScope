"""Three deterministic colorization methods (visualization only)."""

from __future__ import annotations

import numpy as np
import matplotlib.pyplot as plt

from colorization._boxfilter import box_filter
from colorization.types import ColormapConfig, GuidedColorizationConfig, OverlayConfig


def _apply_invalid_rgba(rgb: np.ndarray, valid: np.ndarray, invalid_rgba: tuple[int, int, int, int]) -> np.ndarray:
    out = np.zeros((*rgb.shape[:2], 4), dtype=np.uint8)
    safe = np.nan_to_num(rgb, nan=0.0)
    out[..., :3] = np.clip(safe * 255.0, 0, 255).astype(np.uint8)
    out[..., 3] = 255
    inv = ~valid
    out[inv] = np.array(invalid_rgba, dtype=np.uint8)
    return out


def kelvin_to_colormap_rgb(
    thermal_k: np.ndarray,
    valid: np.ndarray,
    config: ColormapConfig,
) -> np.ndarray:
    """Map Kelvin to RGB in [0,1] using fixed limits (no per-image scaling)."""
    norm = np.clip((thermal_k - config.vmin_kelvin) / (config.vmax_kelvin - config.vmin_kelvin), 0.0, 1.0)
    cmap = plt.get_cmap(config.cmap_name)
    rgb = cmap(norm)[..., :3].astype(np.float64)
    rgb[~valid] = 0.0
    return rgb


def reflectance_to_display_rgb(
    rgb_refl: np.ndarray,
    valid: np.ndarray,
    percentiles: tuple[float, float] = (2.0, 98.0),
) -> np.ndarray:
    """True-colour (R, G, B) display in [0,1] from reflectance stored as SR_B2, SR_B3, SR_B4.

    One linear stretch between the given percentiles of all valid values, shared by the three
    channels so the colour balance is preserved (visualization only, not physical sRGB).
    """
    disp = np.asarray(rgb_refl, dtype=np.float64)[..., ::-1]  # blue, green, red -> red, green, blue
    ok = valid & np.all(np.isfinite(disp), axis=-1)
    out = np.zeros(disp.shape, dtype=np.float64)
    if not ok.any():
        return out
    lo, hi = np.percentile(disp[ok], percentiles)
    out[ok] = np.clip((disp[ok] - lo) / max(hi - lo, 1e-6), 0.0, 1.0)
    return out


def rgb_boundary_strength(
    rgb_refl: np.ndarray,
    valid: np.ndarray,
    config: GuidedColorizationConfig,
) -> np.ndarray:
    """0..1 strength of land-cover boundaries in the RGB image (0 away from boundaries)."""
    disp = reflectance_to_display_rgb(rgb_refl, valid, config.rgb_stretch_percentiles)
    lum = 0.2989 * disp[..., 0] + 0.5870 * disp[..., 1] + 0.1140 * disp[..., 2]
    w = valid.astype(np.float64)
    # Normalized box smoothing so masked pixels do not create false boundaries.
    lum = box_filter(lum * w, config.smooth_radius) / np.maximum(box_filter(w, config.smooth_radius), 1e-8)
    gy, gx = np.gradient(lum)
    mag = np.hypot(gx, gy)
    inner = valid & (box_filter(w, 1) > 1 - 1e-9)  # skip the rim of masked areas
    if not inner.any():
        return np.zeros_like(mag)
    lo, hi = np.percentile(mag[inner], config.edge_percentiles)
    lo = max(lo, 1e-6)  # ignore round-off gradients in flat areas
    strength = np.clip((mag - lo) / max(hi - lo, 1e-12), 0.0, 1.0)
    strength[~inner] = 0.0
    return strength


def method_standard_colormap(
    thermal_k: np.ndarray,
    valid: np.ndarray,
    config: ColormapConfig,
) -> tuple[np.ndarray, np.ndarray]:
    """A: standard thermal colormap with fixed Kelvin limits."""
    rgb = kelvin_to_colormap_rgb(thermal_k, valid, config)
    rgba = _apply_invalid_rgba(rgb, valid, config.invalid_color)
    return rgb, rgba


def method_rgb_guided(
    thermal_k: np.ndarray,
    rgb_refl: np.ndarray,
    valid: np.ndarray,
    config: GuidedColorizationConfig,
) -> tuple[np.ndarray, np.ndarray]:
    """B: method-A colours with RGB land-cover boundaries drawn as lines.

    Colour still encodes temperature only: off-boundary pixels equal method A exactly, and the
    lines use ``config.edge_color``, a hue absent from the thermal colormap. The lines show where
    surfaces change in the RGB image; they are not thermal measurements.
    """
    base = kelvin_to_colormap_rgb(thermal_k, valid, config.colormap)
    alpha = (config.edge_opacity * rgb_boundary_strength(rgb_refl, valid, config))[..., None]
    out = (1.0 - alpha) * base + alpha * np.asarray(config.edge_color, dtype=np.float64)
    out = np.clip(np.nan_to_num(out, nan=0.0), 0.0, 1.0)
    out[~valid] = 0.0
    rgba = _apply_invalid_rgba(out, valid, config.colormap.invalid_color)
    return out, rgba


def method_rgb_overlay(
    thermal_k: np.ndarray,
    rgb_refl: np.ndarray,
    valid: np.ndarray,
    config: OverlayConfig,
) -> tuple[np.ndarray, np.ndarray]:
    """C: configurable blend of thermal colormap and RGB context (baseline)."""
    thermal_rgb = kelvin_to_colormap_rgb(thermal_k, valid, config.colormap)
    context = reflectance_to_display_rgb(rgb_refl, valid, config.rgb_stretch_percentiles)
    a = float(config.thermal_weight)
    blend = a * thermal_rgb + (1.0 - a) * context
    blend = np.clip(blend, 0.0, 1.0)
    blend[~valid] = 0.0
    rgba = _apply_invalid_rgba(blend, valid, config.colormap.invalid_color)
    return blend, rgba
