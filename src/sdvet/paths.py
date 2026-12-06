"""Where the unpacked game content (StardewXnbHack output: JSON + PNG) is on this machine.

Every build step and tool that reads game files resolves its default here, so none needs a flag on a machine
that keeps the content in a usual place. Order:

1. an explicit path (a ``--content``/``--images`` flag),
2. the ``SDVET_CONTENT`` environment variable,
3. the first of ``CANDIDATES`` that exists: ``~/sdvet/content-unpacked`` (the VM, the laptop, WSL),
   the old Prometheus folder under ``/mnt/c``, ``F:\\sdvet\\content-unpacked`` (the Windows worker) and the
   repo's ``content/`` folder.

An explicit path or the environment variable is taken as given even if it doesn't exist, so a typo is
reported instead of silently falling through to another folder.
"""

from __future__ import annotations

import os
from pathlib import Path

ENV = "SDVET_CONTENT"
ROOT = Path(__file__).resolve().parents[2]


def candidates() -> list[Path]:
    """The usual places, in order of preference."""
    out = [Path("~/sdvet/content-unpacked").expanduser(), Path("/mnt/c/Users/dyydt/Dev/sdvet/content-unpacked")]
    if os.name == "nt":
        out.append(Path(r"F:\sdvet\content-unpacked"))
    out.append(ROOT / "content")
    return out


def find_content(explicit: str | Path | None = None) -> Path | None:
    """The unpacked game content folder, or None when no flag or ``SDVET_CONTENT`` is given and no usual
    place exists."""
    if explicit:
        return Path(explicit).expanduser()
    env = os.environ.get(ENV, "").strip()
    if env:
        return Path(env).expanduser()
    return next((p for p in candidates() if p.is_dir()), None)


def has_images(path: Path | None) -> bool:
    """Whether ``path`` is the full StardewXnbHack output with the PNGs (not only the text JSON)."""
    return path is not None and (path / "LooseSprites").is_dir()


def not_found_message(flag: str = "--content") -> str:
    looked = ", ".join(str(p) for p in candidates())
    return f"unpacked game content not found: set {ENV} or pass {flag} (looked in {looked})"


def game_content(explicit: str | Path | None = None, flag: str = "--content") -> Path:
    """Like ``find_content``, but exits with a message naming ``SDVET_CONTENT`` when the folder is missing."""
    path = find_content(explicit)
    if path is None:
        raise SystemExit(f"error: {not_found_message(flag)}")
    if not path.is_dir():
        source = flag if explicit else ENV
        raise SystemExit(f"error: {path} (from {source}) is not a folder with the unpacked game content")
    return path
