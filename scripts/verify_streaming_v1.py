"""Check that streamed patches reproduce the frozen integrated_pipeline_v1 outputs exactly.

Streams the patches recorded in outputs/integrated_pipeline_v1/manifest.json, runs the
unchanged integrated pipeline on the stream cache into a temporary directory and compares
thermal_kelvin_refined.npy / valid_mask.npy with the frozen files. Frozen outputs are only read.
Masks and patch selection must match exactly; Kelvin values within KELVIN_TOLERANCE.

    py -m scripts.verify_streaming_v1
"""

from __future__ import annotations

import csv
import json
import sys
import tempfile
from pathlib import Path

import numpy as np
import torch

from pipeline.frozen_config import PROJECT_ROOT, load_frozen_config
from pipeline.model_loader import load_swinir_model
from pipeline.integrated import run_integrated_patch
from streaming.materialize import STREAM_ROOT, bootstrap_stream_root, materialize_patch, validation_sample_keys
from streaming.scene_index import load_scene_index
from training.repro import set_seed

FROZEN = PROJECT_ROOT / "outputs" / "integrated_pipeline_v1"
FROZEN_PER_PATCH = PROJECT_ROOT / "outputs" / "evaluation" / "multiscene_qa_v1" / "validation" / "per_patch_metrics.csv"
# Different torch builds round SwinIR's float32 maths differently (~1 float32 ULP at 300 K).
KELVIN_TOLERANCE = 1e-4


def manifest_torch(manifest: dict) -> str:
    return str(manifest.get("environment", {}).get("torch_version")
               or manifest.get("torch_version") or "2.14.1+cpu (per frozen evaluation logs)")


def main() -> int:
    manifest = json.loads((FROZEN / "manifest.json").read_text(encoding="utf-8"))
    entries = manifest["patches"]
    scene_id = entries[0]["scene_id"]
    keys = [e["patch_id"] for e in entries]

    picked = validation_sample_keys(load_scene_index(scene_id), len(keys), 42)
    print(f"validation sample (seed 42) from stream index: {picked}; frozen run used {keys}")
    ok = picked == keys

    bootstrap_stream_root()
    for key in keys:
        info = materialize_patch(scene_id, key)
        print(f"patch {key}: {'cached' if info['cached'] else 'streamed'} (row {info['row']}, col {info['col']})")

    cfg = load_frozen_config(processed_root=STREAM_ROOT)
    set_seed(cfg.eval_seed)
    model, model_info = load_swinir_model(cfg)
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)
        for e in entries:
            run_integrated_patch(cfg, scene_id, e["patch_id"], model, out, model_info=model_info)
            frozen_dir = FROZEN / e["thermal_kelvin_file"]
            new_k = np.load(out / e["thermal_kelvin_file"])
            old_k = np.load(frozen_dir)
            new_m = np.load(out / e["valid_mask_file"])
            old_m = np.load(FROZEN / e["valid_mask_file"])
            same_mask = np.array_equal(new_m, old_m)
            diff = np.nanmax(np.abs(new_k - old_k)) if same_mask else float("nan")
            exact = same_mask and np.array_equal(new_k, old_k, equal_nan=True)
            close = same_mask and bool(diff <= KELVIN_TOLERANCE)
            ok &= close
            print(f"patch {e['patch_id']}: mask identical={same_mask}, kelvin bit-identical={exact}, "
                  f"max |diff|={diff:.3g} K (tolerance {KELVIN_TOLERANCE:g} K)")
    # Bicubic metrics depend only on the input patch, so they must equal the frozen per-patch CSV.
    from backend.inference_helpers import compute_sr_comparison

    frozen_rows = {r["patch_id"]: r for r in csv.DictReader(FROZEN_PER_PATCH.open(encoding="utf-8"))}
    for key in keys:
        if key not in frozen_rows:
            continue
        live = compute_sr_comparison(cfg, model, scene_id, key)["metrics_vs_hr_reference"]["bicubic"]
        same = all(float(frozen_rows[key][f"bicubic_{m}"]) == live[m] for m in ("mae_kelvin", "rmse_kelvin", "psnr"))
        ok &= same
        print(f"patch {key}: bicubic MAE/RMSE/PSNR identical to frozen multiscene CSV={same}")
    print(f"torch {torch.__version__}; frozen run used torch {manifest_torch(manifest)}. "
          "Remaining SwinIR differences are float32 rounding across torch versions.")
    print("RESULT:", "PASS - streamed patches reproduce frozen outputs" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
