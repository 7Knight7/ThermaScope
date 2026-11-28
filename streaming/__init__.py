"""Use the Landsat scenes without downloading them: stream only the pixels a patch needs.

Scenes are read from Microsoft Planetary Computer (``landsat-c2-l2`` Cloud-Optimized
GeoTIFFs) with HTTP range requests. Each requested 256 x 256 patch is processed with the
same ``qa_v1`` masking, radiometric scaling and per-scene z-score statistics as
``dataset/processed_qa`` and written in that exact layout under
``dataset/processed_qa_stream``, so the existing dataset loaders and pipeline run unchanged.
"""

from streaming.materialize import (
    STREAM_ROOT,
    bootstrap_stream_root,
    materialize_patch,
    process_window,
    validation_sample_keys,
)
from streaming.scene_index import (
    INDEX_DIR,
    SceneIndex,
    accepted_windows,
    build_scene_index,
    frozen_scene_ids,
    frozen_scene_record,
    load_scene_index,
)

__all__ = [
    "INDEX_DIR",
    "STREAM_ROOT",
    "SceneIndex",
    "accepted_windows",
    "bootstrap_stream_root",
    "build_scene_index",
    "frozen_scene_ids",
    "frozen_scene_record",
    "load_scene_index",
    "materialize_patch",
    "process_window",
    "validation_sample_keys",
]
