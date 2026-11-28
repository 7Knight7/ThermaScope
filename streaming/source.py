"""Windowed reads of Landsat C2 L2 assets from Planetary Computer (no local scene files)."""

from __future__ import annotations

import logging
import threading
import time
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)

STREAM_BANDS = ("ST_B10", "SR_B2", "SR_B3", "SR_B4", "QA_PIXEL")

# Fetch only the COG header and the tiles a window touches; never list directories.
GDAL_ENV: dict[str, Any] = {
    "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
    "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif",
    "GDAL_HTTP_MULTIRANGE": "YES",
    "GDAL_HTTP_MERGE_CONSECUTIVE_RANGES": "YES",
    "GDAL_HTTP_MAX_RETRY": 4,
    "GDAL_HTTP_RETRY_DELAY": 2,
    "GDAL_CACHEMAX": 256,
}

# Planetary Computer SAS tokens last about an hour; re-sign well before that.
HREF_TTL_S = 30 * 60

_lock = threading.Lock()
_hrefs: dict[str, tuple[float, dict[str, str]]] = {}


def asset_hrefs(scene_id: str, *, refresh: bool = False) -> dict[str, str]:
    """Signed HTTPS URL per band for one scene, looked up by exact scene ID."""
    with _lock:
        cached = _hrefs.get(scene_id)
        if cached and not refresh and time.monotonic() - cached[0] < HREF_TTL_S:
            return cached[1]

    from scripts.download_dataset import build_stac_client, fetch_scenes_by_id, resolve_asset_key

    item = fetch_scenes_by_id(build_stac_client(), [scene_id])[0]
    hrefs: dict[str, str] = {}
    for name in STREAM_BANDS:
        key = resolve_asset_key(item, name)
        if key is None:
            raise RuntimeError(f"Scene {scene_id} has no {name} asset on Planetary Computer")
        hrefs[name] = item.assets[key].href
    with _lock:
        _hrefs[scene_id] = (time.monotonic(), hrefs)
    return hrefs


def _read(href: str, window: Any) -> tuple[np.ndarray, dict[str, Any]]:
    import rasterio

    with rasterio.Env(**GDAL_ENV), rasterio.open(href) as ds:
        data = ds.read(1, window=window)
        info = {
            "crs": str(ds.crs),
            "width": ds.width,
            "height": ds.height,
            "transform": tuple(ds.transform.to_gdal()),
            "nodata": float(ds.nodata) if ds.nodata is not None else None,
            "dtype": str(ds.dtypes[0]),
        }
    return data, info


def read_band(scene_id: str, band: str, window: Any = None) -> tuple[np.ndarray, dict[str, Any]]:
    """Band 1 of ``band`` (native dtype) for the whole scene or a ``rasterio`` Window.

    Retries once with freshly signed URLs, which covers expired SAS tokens.
    """
    try:
        return _read(asset_hrefs(scene_id)[band], window)
    except Exception as exc:
        logger.warning("Read of %s %s failed (%s); retrying with re-signed URL", scene_id, band, exc)
        return _read(asset_hrefs(scene_id, refresh=True)[band], window)


def check_grid(scene_id: str, info: dict[str, Any], frozen_grid: dict[str, Any]) -> None:
    """Require the streamed asset grid to equal the grid recorded when processed_qa was built."""
    dims = frozen_grid["dimensions"]
    bounds = frozen_grid["bounds"]
    gt = info["transform"]
    streamed = {
        "crs": info["crs"],
        "width": info["width"],
        "height": info["height"],
        "left": gt[0],
        "top": gt[3],
        "right": gt[0] + info["width"] * gt[1],
        "bottom": gt[3] + info["height"] * gt[5],
    }
    expected = {
        "crs": frozen_grid["crs"],
        "width": dims["width"],
        "height": dims["height"],
        "left": bounds["left"],
        "top": bounds["top"],
        "right": bounds["right"],
        "bottom": bounds["bottom"],
    }
    bad = {k: (streamed[k], expected[k]) for k in expected
           if (abs(streamed[k] - expected[k]) > 0.01 if isinstance(expected[k], float) else streamed[k] != expected[k])}
    if bad:
        raise ValueError(f"Streamed grid of {scene_id} differs from the frozen dataset grid: {bad}")
