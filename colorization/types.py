"""Configuration for deterministic colorization methods."""

from __future__ import annotations

from dataclasses import dataclass, field

# v2: RGB is displayed in true-colour order (patches store SR_B2, SR_B3, SR_B4 = blue, green, red)
# with a per-patch percentile stretch, and method B draws RGB land-cover boundaries as lines
# instead of an almost invisible guided-filter blend. Thermal Kelvin values are unchanged.
COLORIZATION_VERSION = "guided_colorization_v2"

# Channel order of rgb_reflectance arrays throughout the project (preprocessing.constants.RGB_BANDS).
RGB_INPUT_BAND_ORDER = ("SR_B2 (blue)", "SR_B3 (green)", "SR_B4 (red)")


@dataclass(frozen=True)
class ColormapConfig:
    """Fixed Kelvin limits for comparable figures across patches/scenes."""

    vmin_kelvin: float = 295.0
    vmax_kelvin: float = 320.0
    cmap_name: str = "inferno"
    invalid_color: tuple[int, int, int, int] = (200, 200, 200, 0)  # RGBA transparent neutral


@dataclass(frozen=True)
class GuidedColorizationConfig:
    """B: thermal colormap with RGB land-cover boundaries drawn on top (visualization aid only).

    Pixels away from RGB boundaries keep exactly the method-A colour, so colour always means
    temperature; the boundary lines use a hue that is not in the thermal colormap.
    """

    colormap: ColormapConfig = field(default_factory=ColormapConfig)
    smooth_radius: int = 1
    edge_percentiles: tuple[float, float] = (85.0, 99.0)
    edge_color: tuple[float, float, float] = (0.0, 0.9, 1.0)
    edge_opacity: float = 0.7
    rgb_stretch_percentiles: tuple[float, float] = (2.0, 98.0)


@dataclass(frozen=True)
class OverlayConfig:
    """Blend thermal colormap with RGB context."""

    colormap: ColormapConfig = field(default_factory=ColormapConfig)
    thermal_weight: float = 0.55
    rgb_stretch_percentiles: tuple[float, float] = (2.0, 98.0)
