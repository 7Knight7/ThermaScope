"""Whole-scene thermal overview (context image) and patch locations within it.

The overview is read from the Cloud-Optimized GeoTIFF's internal overview levels, so only a
few hundred KB are fetched instead of the full ~90 MB band. It is a display aid: it is not
used by the model, the refinement or any metric.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np

from preprocessing.radiometric import ST_TEMPERATURE_ADD_K, ST_TEMPERATURE_MULT

OVERVIEW_MAX_SIZE = 1024


def read_scene_overview(scene_id: str, max_size: int = OVERVIEW_MAX_SIZE) -> tuple[np.ndarray, dict[str, Any]]:
    """Downsampled ST_B10 in Kelvin (NaN outside the image footprint) plus grid info."""
    import rasterio
    from rasterio.enums import Resampling

    from streaming.source import GDAL_ENV, asset_hrefs

    href = asset_hrefs(scene_id)["ST_B10"]
    with rasterio.Env(**GDAL_ENV), rasterio.open(href) as ds:
        scale = max(ds.width, ds.height) / max_size
        shape = (max(1, round(ds.height / scale)), max(1, round(ds.width / scale)))
        dn = ds.read(1, out_shape=shape, resampling=Resampling.nearest).astype(np.float64)
        nodata = ds.nodata
        info = {"full_width": ds.width, "full_height": ds.height, "width": shape[1], "height": shape[0]}
    kelvin = dn * ST_TEMPERATURE_MULT + ST_TEMPERATURE_ADD_K
    if nodata is not None:
        kelvin[dn == nodata] = np.nan
    return kelvin, info


def render_overview(kelvin: np.ndarray, path: Path, cmap: str = "inferno") -> dict[str, float]:
    """Save an RGBA PNG with a 2-98 % stretch over the scene; returns the Kelvin range used."""
    import matplotlib
    from PIL import Image

    ok = np.isfinite(kelvin)
    lo, hi = (float(v) for v in np.percentile(kelvin[ok], [2, 98]))
    norm = np.clip((np.nan_to_num(kelvin, nan=lo) - lo) / max(hi - lo, 1e-6), 0, 1)
    rgba = (matplotlib.colormaps[cmap](norm) * 255).astype(np.uint8)
    rgba[..., 3] = np.where(ok, 255, 0)
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(rgba).save(path)
    return {"vmin_kelvin": lo, "vmax_kelvin": hi}


def ensure_scene_overview(scene_id: str, cache_dir: Path) -> tuple[Path, dict[str, Any]]:
    """Cached overview PNG and its metadata (streams once per scene, then works offline)."""
    png = cache_dir / scene_id / "scene_overview.png"
    meta_path = png.with_suffix(".json")
    if png.is_file() and meta_path.is_file():
        return png, json.loads(meta_path.read_text(encoding="utf-8"))
    kelvin, info = read_scene_overview(scene_id)
    meta = info | render_overview(kelvin, png) | {
        "scene_id": scene_id,
        "source": "ST_B10 COG overview (Planetary Computer), nearest resampling",
        "note": "Context image only; colours stretched to this scene's 2-98 % range; clouds appear cold.",
    }
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return png, meta
