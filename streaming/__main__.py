"""CLI for streamed patches.

    py -m streaming build-index --scene-ids LC08_L2SP_144053_20250225_02_T1
    py -m streaming build-index --all
    py -m streaming fetch --scene-id LC08_L2SP_144053_20250225_02_T1 --patch-ids 96 448
    py -m streaming status
"""

from __future__ import annotations

import argparse
import logging
import sys
from typing import Sequence

from streaming.materialize import STREAM_ROOT, bootstrap_stream_root, materialize_patch
from streaming.scene_index import build_scene_index, frozen_scene_ids, index_path, load_scene_index


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="py -m streaming", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build-index", help="Stream QA/thermal masks once and save the exact patch index.")
    b.add_argument("--scene-ids", nargs="+")
    b.add_argument("--all", action="store_true", help="All seven qa_v1 scenes.")
    f = sub.add_parser("fetch", help="Stream specific patches into the local patch cache.")
    f.add_argument("--scene-id", required=True)
    f.add_argument("--patch-ids", nargs="+", required=True)
    sub.add_parser("status", help="Show which scene indexes exist and how many patches are cached.")
    p.add_argument("--log-level", default="INFO")
    return p.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    logging.basicConfig(level=getattr(logging, args.log_level.upper(), logging.INFO),
                        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s")
    if args.command == "build-index":
        scene_ids = frozen_scene_ids() if args.all else (args.scene_ids or [])
        if not scene_ids:
            print("Give --scene-ids or --all", file=sys.stderr)
            return 2
        failed = []
        for scene_id in scene_ids:
            try:
                raw = build_scene_index(scene_id, log=print)
                print(f"{scene_id}: {raw['accepted']} patches, verified={raw['verified']}")
                failed += [] if raw["verified"] else [scene_id]
            except Exception as exc:
                print(f"{scene_id}: FAILED {exc}", file=sys.stderr)
                failed.append(scene_id)
        bootstrap_stream_root()
        return 1 if failed else 0
    if args.command == "fetch":
        for pid in args.patch_ids:
            info = materialize_patch(args.scene_id, pid)
            print(f"{info['scene_id']} patch {info['patch_id']}: "
                  f"{'already cached' if info['cached'] else 'streamed'} (row {info['row']}, col {info['col']})")
        return 0
    bootstrap_stream_root()
    for scene_id in frozen_scene_ids():
        has_index = index_path(scene_id).is_file()
        cached = len(list((STREAM_ROOT / scene_id / "thermal").glob("patch_*.npy")))
        verified = load_scene_index(scene_id).verified if has_index else None
        print(f"{scene_id}  index={'yes' if has_index else 'no '}  verified={verified}  cached_patches={cached}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
