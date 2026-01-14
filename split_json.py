#!/usr/bin/env python3
"""Split top-level JSON array entries into separate files.

For each input file matching a glob pattern (default: cdb_*.json), create a
subdirectory under the output directory named after the input file (without
extension). Then write each item of the top-level array to a separate JSON
file named by the item's `_id` field (falling back to `id` or an index-based
filename when `_id` is missing). Duplicate `_id` values get a numerical suffix.

Usage:
    python scripts/split_json.py --pattern "cdb_*.json" --output_dir output_folder

"""

from __future__ import annotations

import argparse
import glob
import json
import logging
import os
import re
from pathlib import Path
from typing import Any, Dict, Iterable, Tuple

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger("split_json")

# Characters allowed in filenames. Replace other characters with '_'.
FILENAME_SAFE_RE = re.compile(r"[^A-Za-z0-9._-]")
MAX_FILENAME_LEN = 200


def sanitize_filename(name: str) -> str:
    """Make a filename safe by replacing unsafe chars, trimming length.

    Keeps ASCII alphanumerics, dot, underscore and hyphen. Falls back to
    'item' if the resulting name is empty.
    """
    if not name:
        return "item"
    s = str(name)
    s = FILENAME_SAFE_RE.sub("_", s)
    s = s.strip("._ -")
    if not s:
        return "item"
    if len(s) > MAX_FILENAME_LEN:
        s = s[:MAX_FILENAME_LEN]
    return s


def ensure_unique_filename(path: Path) -> Path:
    """If path exists, append a numeric suffix before the extension."""
    if not path.exists():
        return path
    parent = path.parent
    stem = path.stem
    suffix = path.suffix
    i = 1
    while True:
        candidate = parent / f"{stem}-{i}{suffix}"
        if not candidate.exists():
            return candidate
        i += 1


def items_from_json(data: Any) -> Iterable[Tuple[int, Any]]:
    """Return an iterable of (index, item) for top-level array or raise.

    If data is a dict and contains exactly one top-level list value, use that
    list. Otherwise raise a ValueError.
    """
    if isinstance(data, list):
        yield from enumerate(data)
        return
    if isinstance(data, dict):
        # If one of the values is a list and it's the only list, use it.
        lists = [(k, v) for k, v in data.items() if isinstance(v, list)]
        if len(lists) == 1:
            _, lst = lists[0]
            yield from enumerate(lst)
            return
    raise ValueError("JSON root must be an array or an object with a single array value")


def split_file(path: Path, outdir: Path) -> int:
    logger.info(f"Processing: {path}")
    with path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)

    try:
        iter_items = list(items_from_json(data))
    except ValueError as e:
        logger.warning(f"Skipping {path}: {e}")
        return 0

    if not iter_items:
        logger.info(f"No items found in {path}")
        return 0

    subdir = outdir / path.stem
    subdir.mkdir(parents=True, exist_ok=True)

    seen_names: Dict[str, int] = {}
    written = 0

    for idx, item in iter_items:
        if isinstance(item, dict):
            raw_id = item.get("_id") or item.get("id")
        else:
            raw_id = None

        if raw_id is None:
            base_name = f"item-{idx}"
        else:
            base_name = str(raw_id)

        base_name = sanitize_filename(base_name)

        # Avoid collisions in same run
        count = seen_names.get(base_name, 0)
        seen_names[base_name] = count + 1
        file_name = f"{base_name}.json" if count == 0 else f"{base_name}-{count}.json"

        target = ensure_unique_filename(subdir / file_name)

        with target.open("w", encoding="utf-8") as out_fh:
            json.dump(item, out_fh, ensure_ascii=False, indent=2)
            out_fh.write("\n")
        written += 1

    logger.info(f"Wrote {written} items to {subdir}")
    return written


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Split JSON top-level array items into files named by _id")
    parser.add_argument("--pattern", default="cdb_*.json", help="Glob pattern for input JSON files (default: cdb_*.json)")
    parser.add_argument("--output_dir", default="output", help="Output directory to create per-file folders")
    parser.add_argument("--quiet", action="store_true", help="Suppress informational messages")

    args = parser.parse_args(argv)

    if args.quiet:
        logger.setLevel(logging.ERROR)

    matches = sorted(glob.glob(args.pattern))
    if not matches:
        logger.error(f"No files match pattern: {args.pattern}")
        return 2

    outdir = Path(args.output_dir)
    outdir.mkdir(parents=True, exist_ok=True)

    total = 0
    for fp in matches:
        total += split_file(Path(fp), outdir)

    logger.info(f"Total items written: {total}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
