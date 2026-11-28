# ThermaScope

Thermal satellite super-resolution studio: Landsat thermal patches → SwinIR-S ×2 → physics
consistency refinement → guided colorization, with a FastAPI backend and a React UI.
Detailed UI/streaming notes: [THERMASCOPE_UI.md](THERMASCOPE_UI.md).

## Requirements

- Python 3.10+ and Node.js 18+
- `py -m pip install -r requirements.txt` (add `-r requirements-dev.txt` for tests)
- Internet on first use of an uncached patch (streamed from Microsoft Planetary Computer);
  the demo patches are already cached in `dataset/processed_qa_stream/`.

## Run in production (one process, one port)

The API serves the built UI itself, so there is no separate web server or CORS setup.

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start_production.ps1            # http://127.0.0.1:8000
powershell -ExecutionPolicy Bypass -File scripts\start_production.ps1 -Port 8020 -Rebuild
```

Equivalent manual steps:

```powershell
cd frontend; npm ci; npm run build; cd ..
$env:THERMASCOPE_PORT = "8000"; py -m backend
```

Run exactly **one** worker: job state and the one-job-at-a-time lock live in the process.
Put a reverse proxy (nginx/Caddy/IIS) in front for TLS if it is reachable from other machines —
the app has no authentication, so do not expose it to the public internet as-is.

### Configuration (environment variables)

| Variable | Default | Purpose |
|---|---|---|
| `THERMASCOPE_HOST` | `127.0.0.1` | Bind address (`0.0.0.0` for LAN/container) |
| `THERMASCOPE_PORT` (or `PORT`) | `8000` | Listen port |
| `THERMASCOPE_DATA_SOURCE` | `auto` | `local` (`dataset/processed_qa`), `stream`, or `auto` |
| `THERMASCOPE_CORS_ORIGINS` | – | Extra comma-separated origins, only if the UI is hosted elsewhere |
| `THERMASCOPE_FRONTEND_DIST` | `frontend/dist` | Built UI folder to serve |
| `THERMASCOPE_LOG_LEVEL` | `info` | Uvicorn log level |

Health check: `GET /api/health` (also answers `HEAD`).

## Deploy free on Hugging Face Spaces

The repo ships a `Dockerfile` (UI build + CPU-only PyTorch, listens on port 7860) and a
script that assembles a clean Space folder with Git LFS set up for every binary file.

1. Create a free account at huggingface.co, then **New Space** → SDK **Docker** → template
   **Blank** → hardware **CPU basic (free)**. Choose **Private** if only you should use it
   (the app has no login, and anyone with a public link can run jobs).
2. Create an access token with **write** permission (Settings → Access Tokens); git asks for it
   as the password when you push.
3. Build the Space folder (outside this project) and push it:

   ```powershell
   py scripts/prepare_hf_space.py C:	hermascope-space
   cd C:	hermascope-space
   git remote add origin https://huggingface.co/spaces/<your-username>/<space-name>
   git push -u origin main --force
   ```

   `--force` replaces the placeholder commit Hugging Face creates for a new Space. The push is
   ~160 MB (mostly LFS: cached demo patches, outputs, the SwinIR checkpoint).
4. The Space builds the image (about 5–10 minutes the first time) and opens at
   `https://<your-username>-<space-name>.hf.space`.

To update: re-run step 3 into an empty folder and push again with `--force`, or copy changed
files into the existing Space folder, commit, and `git push`.

On the free tier: the Space sleeps after ~48 h without visitors and wakes (≈1 min) on the next
visit; disk is temporary, so new runs in Experiment History disappear on restart or rebuild,
while frozen results and demo patches (part of the repo) are always there. Uncached patches are
streamed from Planetary Computer (~1 min); the cached demo patches finish in ~10 s.

Without Hugging Face, the same image runs anywhere with Docker:

```bash
docker build -t thermascope . && docker run -p 7860:7860 thermascope
```

## Develop

```powershell
py -m backend                     # API on :8000
cd frontend; npm run dev          # UI on :5173 with hot reload, proxies /api
```

If the API runs on another port, start Vite with `THERMASCOPE_API_PORT=<port>` set.

## Test

```powershell
py -m pytest -q -m "not slow"     # fast suite
py -m pytest -q -m slow           # full CPU pipeline job
cd frontend; npm run build        # type-check + production bundle
```
