"""Assemble a ready-to-push Hugging Face Space (Docker SDK) folder for ThermaScope.

    py scripts/prepare_hf_space.py C:/path/to/thermascope-space

The target becomes a git repo with Git LFS tracking every binary file (Hugging Face rejects
plain binary files), one local commit, and nothing pushed. Then:

    cd C:/path/to/thermascope-space
    git remote add origin https://huggingface.co/spaces/<your-username>/<space-name>
    git push -u origin main --force    # --force replaces the Space's auto-generated first commit
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Top-level items the running app needs (see Dockerfile / backend/config.py).
INCLUDE = [
    "backend", "colorization", "dataset", "dataset_loader", "evaluation", "models", "outputs",
    "pipeline", "preprocessing", "pretrained", "scripts", "sr_data", "streaming", "training",
    "frontend", "Dockerfile", ".dockerignore", "requirements.txt", "THERMASCOPE_UI.md",
]
# Paths (relative to ROOT, posix) left out: build artifacts, old UI runs, training checkpoints.
EXCLUDE_PATHS = {
    "frontend/node_modules", "frontend/dist", "outputs/ui_runs", "outputs/models", "outputs/sr_debug",
    "dataset/raw", "dataset/processed", "dataset/processed_qa",
}
EXCLUDE_NAMES = {"__pycache__", ".pytest_cache", ".env", ".gitkeep"}
EXCLUDE_SUFFIXES = {".pyc"}

BINARY_PATTERNS = [
    "*.npy", "*.npz", "*.pt", "*.pth", "*.tif", "*.tiff", "*.png", "*.jpg", "*.jpeg",
    "*.gif", "*.webp", "*.ico", "*.pdf", "*.zip",
    # Run logs contain terminal escape codes / progress bars, which git classifies as binary.
    "*.log", "*_log.txt",
]

SPACE_HEADER = """---
title: ThermaScope
emoji: 🛰️
colorFrom: indigo
colorTo: red
sdk: docker
app_port: 7860
pinned: false
short_description: Landsat thermal super-resolution and guided colorization
---

"""

SPACE_GITIGNORE = """__pycache__/
*.pyc
.pytest_cache/
.env
frontend/node_modules/
frontend/dist/
outputs/ui_runs/
"""


def _ignore(src_dir: str, names: list[str]) -> set[str]:
    rel_dir = Path(src_dir).resolve().relative_to(ROOT).as_posix()
    skipped = set()
    for name in names:
        rel = f"{rel_dir}/{name}" if rel_dir != "." else name
        if name in EXCLUDE_NAMES or Path(name).suffix in EXCLUDE_SUFFIXES or rel in EXCLUDE_PATHS:
            skipped.add(name)
    return skipped


def _git(target: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=target, check=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target", type=Path, help="Folder to create (must not exist, or be empty)")
    ap.add_argument("--no-git", action="store_true", help="Only copy files; skip git/LFS setup")
    args = ap.parse_args()

    target = args.target.resolve()
    if target.exists() and any(target.iterdir()):
        print(f"error: {target} exists and is not empty", file=sys.stderr)
        return 1
    if ROOT in target.parents or target == ROOT:
        print("error: target must be outside the project folder", file=sys.stderr)
        return 1
    target.mkdir(parents=True, exist_ok=True)

    for item in INCLUDE:
        src = ROOT / item
        if not src.exists():
            print(f"warning: {item} missing, skipped")
            continue
        if src.is_dir():
            shutil.copytree(src, target / item, ignore=_ignore)
        else:
            shutil.copy2(src, target / item)

    if not (target / "pretrained/swinir/002_lightweightSR_DIV2K_s64w8_SwinIR-S_x2.pth").is_file():
        print("note: SwinIR checkpoint not found locally; the Space will download it on first run.")

    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    (target / "README.md").write_text(SPACE_HEADER + readme, encoding="utf-8")
    (target / ".gitignore").write_text(SPACE_GITIGNORE, encoding="utf-8")
    (target / ".gitattributes").write_text(
        "".join(f"{p} filter=lfs diff=lfs merge=lfs -text\n" for p in BINARY_PATTERNS), encoding="utf-8"
    )

    size_mb = sum(f.stat().st_size for f in target.rglob("*") if f.is_file()) / 1e6
    print(f"Copied Space files to {target} ({size_mb:.0f} MB)")

    if args.no_git:
        return 0
    _git(target, "init", "-q", "-b", "main")
    _git(target, "lfs", "install", "--local")
    _git(target, "add", "-A")
    has_identity = subprocess.run(
        ["git", "config", "user.email"], cwd=target, capture_output=True, text=True
    ).stdout.strip()
    identity = [] if has_identity else ["-c", "user.name=ThermaScope", "-c", "user.email=thermascope@localhost"]
    _git(target, *identity, "commit", "-q", "-m", "ThermaScope Hugging Face Space")
    print(__doc__.split("Then:", 1)[1].rstrip())
    return 0


if __name__ == "__main__":
    sys.exit(main())
