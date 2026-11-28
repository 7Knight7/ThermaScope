# ThermaScope — Local Web Application

**Thermal Satellite Intelligence & Super-Resolution Studio**

## Prerequisites

- Python 3.10+ (`py -m pip install -r requirements.txt`)
- Node.js 18+ for the frontend
- Internet access, **or** a local `dataset/processed_qa/` (see *Data source* below)
- `pretrained/swinir/002_lightweightSR_DIV2K_s64w8_SwinIR-S_x2.pth` (16 MB; downloaded automatically on the first run)

## Data source: streamed patches (no dataset download)

The full `dataset/processed_qa/` (~15.6 GB) is **not required**. When it is missing, the
backend streams each patch you select from Microsoft Planetary Computer: it reads only the
256 × 256 window it needs from the five Landsat bands (a few hundred KB), applies the same
`qa_v1` masking, radiometric scaling and frozen per-scene z-score statistics, and caches the
result in `dataset/processed_qa_stream/` (git-ignored, about 1 MB per patch). The existing
pipeline then runs unchanged on that cache.

- Patch numbering comes from `dataset/stream_index/<scene>.json` (committed, ~40 KB each). All
  seven indexes are verified to have exactly the accepted/rejected window counts of
  `processed_qa`, so patch IDs (e.g. Kerala `000096`) refer to the same windows.
- `py -m scripts.verify_streaming_v1` streams the four frozen Kerala patches and checks: identical
  valid masks, identical validation-sample selection, bicubic metrics identical to the frozen
  multiscene CSV, and refined Kelvin within 1e-4 K of the frozen arrays (the ~2e-5 K residual is
  float32 rounding in SwinIR between torch 2.9 and the torch 2.14 used for the frozen runs).
- Choose the source with `THERMASCOPE_DATA_SOURCE=auto|local|stream` (default `auto`: local if
  `dataset/processed_qa/processing_manifest.json` exists, otherwise stream). The top bar shows
  *Streamed data* or *Local data*.
- Pre-fetch demo patches before a presentation so it works offline:

  ```powershell
  py -m streaming fetch --scene-id LC08_L2SP_144053_20250225_02_T1 --patch-ids 96 448 1006 1116
  py -m streaming fetch --scene-id LC08_L2SP_144048_20240427_02_T1 --patch-ids 91 485 996 1106
  py -m streaming fetch --scene-id LC09_L2SP_137042_20230110_02_T1 --patch-ids 89 436 996 1105
  py -m streaming status
  ```

  These are the patches **Validation sample** mode picks (4 patches, seed 42), so both single
  runs and sample runs work offline. Cached demo set (works without internet):

  | Scene | Role | Patches |
  |-------|------|---------|
  | Kerala `LC08_L2SP_144053_20250225_02_T1` | validation | 000096, 000120, 000448, 001006, 001116 |
  | Deccan `LC08_L2SP_144048_20240427_02_T1` | locked test | 000091, 000485, 000996, 001106 |
  | Assam `LC09_L2SP_137042_20230110_02_T1` | locked test | 000089, 000436, 000996, 001105 |

  Any other patch needs internet; offline it fails with a clear "not cached" message.

Streamed patches are for running and demonstrating the pipeline. Frozen evaluation results
remain the reported numbers; do not rerun locked-test evaluations from the stream cache.

## Launch (Windows — two terminals)

**Terminal 1 — API**

```powershell
# from the project folder
py -m backend
```

**Terminal 2 — UI**

```powershell
cd frontend
npm install
npm run dev
```

Open http://127.0.0.1:5173/ — Vite proxies `/api` to port 8000.

## Demo path (live viva)

1. **Command Center** — confirm green API indicator in top bar.
2. **Processing Studio** — Kerala validation scene, patch `000096` (if available), **Run pipeline**.
3. Inspect stage tabs (LR, bicubic, SwinIR, refined, compare slider).
4. **Colorization Studio** — methods A/B/C; download Kelvin `.npy` link.
5. **Results Lab** — locked test Deccan/Assam charts from frozen `results.json`.
6. **Research & About** — limitations.

## API endpoints

| Method | Path |
|--------|------|
| GET | `/api/health` |
| GET | `/api/overview` |
| GET | `/api/scenes`, `/api/scenes/{id}/patches`, patch metadata, previews |
| GET | `/api/results/frozen?experiment=multiscene\|physics&role=validation\|test_locked` |
| POST | `/api/jobs` |
| GET | `/api/jobs/{id}`, `/api/jobs/{id}/logs`, `/api/jobs/{id}/artifacts` |
| GET | `/api/history`, `/api/runs/{id}` |
| GET | `/api/artifacts/{root_key}/{path}` |

## Validation

```powershell
py -m pytest tests/test_api_backend.py -q -m "not slow"
py -m pytest tests/test_api_backend.py::test_single_patch_job_cpu -q
cd frontend; npm run build
```

## Known limitations

- One inference job at a time (HTTP 409 if busy).
- No job cancel — wait for completion or restart API.
- Validation-sample mode skips full stage PNG grid.
- Scene Explorer previews are **reference** data, not SR output.
- UI run metrics ≠ locked multiscene evaluation JSON.

Outputs: `outputs/ui_runs/<run_id>/` (manifest, stages/, colorization PNGs).

See `outputs/ui_integration_report_v1.txt` for last test run.
