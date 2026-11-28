# ThermaScope — single container: FastAPI backend serving the built React UI.
# Built for Hugging Face Spaces (Docker SDK, free CPU tier) but runs anywhere:
#   docker build -t thermascope .
#   docker run -p 7860:7860 thermascope        ->  http://localhost:7860

# ---- 1. Build the UI ---------------------------------------------------------
FROM node:22-slim AS ui
WORKDIR /ui
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---- 2. Python runtime -------------------------------------------------------
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    MPLBACKEND=Agg \
    MPLCONFIGDIR=/tmp/matplotlib \
    # Free Spaces have 2 vCPUs; stop torch from spawning a thread per host core.
    OMP_NUM_THREADS=2 \
    MKL_NUM_THREADS=2 \
    THERMASCOPE_HOST=0.0.0.0 \
    THERMASCOPE_PORT=7860 \
    THERMASCOPE_DATA_SOURCE=stream

# Spaces run the container as uid 1000.
RUN useradd --create-home --uid 1000 user
WORKDIR /app

# CPU-only torch (~200 MB instead of ~2 GB of CUDA wheels), then the rest.
COPY requirements.txt ./
RUN pip install --index-url https://download.pytorch.org/whl/cpu torch \
 && pip install -r requirements.txt

COPY --chown=user . .
COPY --from=ui --chown=user /ui/dist ./frontend/dist

# Directories the app writes to at runtime (job outputs, preview + patch caches, checkpoint).
RUN mkdir -p outputs/ui_runs outputs/ui_cache dataset/processed_qa_stream pretrained/swinir \
 && chown -R user:user outputs dataset pretrained

USER user
EXPOSE 7860
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s \
  CMD python -c "import urllib.request,sys; urllib.request.urlopen('http://127.0.0.1:7860/api/health', timeout=4); sys.exit(0)"

CMD ["python", "-m", "backend"]
