"""Write ``manifest.json`` next to each phase page: the page's areas and their images, as the review tool's Images
tab reads them (format: ``sdvet.review.images``, module doc).

Usage (from the repo root):
    uv run python tools/image_manifest.py [--previews ~/sdvet/images/previews] [PAGE ...]

The Images tab parses the pages' HTML itself, so this is optional: it exists for page writers that want to hand over
a stable, explicit list (write it after ``index.html``; a manifest older than its page is ignored). Writes outside
git: the manifests name the pages' renders.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from sdvet.review.images import page_manifest


def write(page_dir: Path) -> int:
    html = page_dir / "index.html"
    m = page_manifest(page_dir.name, html)
    (page_dir / "manifest.json").write_text(json.dumps(m, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return len(m["areas"])


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--previews", type=Path, default=Path("~/sdvet/images/previews"))
    ap.add_argument("pages", nargs="*", help="page folders under --previews (default: every one with index.html)")
    a = ap.parse_args(argv)
    root = a.previews.expanduser()
    dirs = [root / p for p in a.pages] or sorted(d for d in root.iterdir() if (d / "index.html").exists())
    for d in dirs:
        print(f"{d / 'manifest.json'}: {write(d)} areas")


if __name__ == "__main__":
    main()
