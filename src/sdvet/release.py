"""Release packaging: build the pack, write the release manifest, zip, validate, checksum and notes.

Usage (repo root):

    uv run python -m sdvet.release build 0.1.0-alpha.1 [--db ~/sdvet/work/strings.db] [--content content]
                                                       [--reuse PACK_DIR] [--dist dist]
    uv run python -m sdvet.release validate dist/EestiKeel-0.1.0-alpha.1.zip [--version 0.1.0-alpha.1]

``build`` builds the pack fresh from the DB (needs the unpacked game text, so it only runs on a machine that has
it), or with ``--reuse`` takes an existing build after checking it is newer than the DB. It then writes the
release manifest, zips ``[CP] Eesti keel/`` as ``dist/EestiKeel-<version>.zip``, validates the zip, and writes
``EestiKeel-<version>.sha256`` and ``release-notes-<version>.md`` next to it.

``validate`` needs no game files: it checks a zip as uploaded (also run by .github/workflows/release-check.yml).
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import io
import json
import re
import shutil
import zipfile
from pathlib import Path, PurePosixPath

from sdvet import build

ROOT = Path(__file__).resolve().parents[2]
FOLDER = "[CP] Eesti keel"
NAME = "Eesti keel"
CP_ID = "Pathoschild.ContentPatcher"
CP_MIN = "2.9.0"
GROUPS = ("ui", "items", "dialogue", "events", "mail", "maps", "other")
REPO_URL = "https://github.com/dyyd/stardew-valley-estonian"
ALLOWED_SUFFIXES = {".json", ".png"}
LICENSE_SOURCE = ROOT / "LICENSE-TRANSLATION.md"
LICENSE_FILE = "LICENSE.md"  # the translation licence, shipped next to manifest.json
LICENCE_LINE = ("The translation is © its authors, all rights reserved. You may play it and share links to "
                "the official releases; re-uploads, modified versions and reuse need permission (see LICENSE.md).")
ZIP_DATE = (2026, 1, 1, 0, 0, 0)  # fixed entry timestamps: the same pack gives the same zip

# https://semver.org/#is-there-a-suggested-regular-expression-regex-to-check-a-semver-string
SEMVER = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
                    r"(?:-((?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*)(?:\.(?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*))*))?"
                    r"(?:\+([0-9a-zA-Z-]+(?:\.[0-9a-zA-Z-]+)*))?$")
# SMAPI update keys: <site>:<id>, e.g. Nexus:12345 or GitHub:owner/repo
UPDATE_KEY = re.compile(r"^(Nexus:\d+|ModDrop:\d+|CurseForge:\d+|Chucklefish:\d+|GitHub:[\w.-]+/[\w.-]+)(@[\w.-]+)?$")


class ReleaseError(ValueError):
    pass


def check_version(version: str) -> str:
    if not SEMVER.match(version):
        raise ReleaseError(f"{version!r} is not a semantic version (e.g. 0.1.0-alpha.1)")
    return version


def _version_tuple(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", v.split("-")[0])[:3])


def zip_name(version: str) -> str:
    return f"EestiKeel-{version}.zip"


def release_manifest(version: str, update_keys: list[str] | None = None) -> dict:
    m = build.manifest()
    m["Name"] = NAME
    m["Version"] = check_version(version)
    m["ContentPackFor"] = {"UniqueID": CP_ID, "MinimumVersion": CP_MIN}
    keys = list(update_keys or [])
    bad = [k for k in keys if not UPDATE_KEY.match(k)]
    if bad:
        raise ReleaseError(f"invalid update keys: {bad}")
    if keys:
        m["UpdateKeys"] = keys
    else:
        m.pop("UpdateKeys", None)
    return m


# --- validation (no game files needed) -------------------------------------------------------------------------


def _manifest_errors(m: dict, version: str | None) -> list[str]:
    errors = []
    if m.get("Name") != NAME:
        errors.append(f"manifest Name is {m.get('Name')!r}, expected {NAME!r}")
    if m.get("UniqueID") != build.UNIQUE_ID:
        errors.append(f"manifest UniqueID is {m.get('UniqueID')!r}, expected {build.UNIQUE_ID!r}")
    v = m.get("Version")
    if not isinstance(v, str) or not SEMVER.match(v):
        errors.append(f"manifest Version {v!r} is not a semantic version")
    elif version is not None and v != version:
        errors.append(f"manifest Version is {v!r}, expected {version!r}")
    for field in ("Author", "Description", "MinimumApiVersion"):
        if not m.get(field):
            errors.append(f"manifest {field} missing")
    cp = m.get("ContentPackFor") or {}
    if cp.get("UniqueID") != CP_ID:
        errors.append(f"manifest ContentPackFor.UniqueID is {cp.get('UniqueID')!r}, expected {CP_ID!r}")
    mv = cp.get("MinimumVersion")
    if not isinstance(mv, str) or not SEMVER.match(mv) or _version_tuple(mv) < _version_tuple(CP_MIN):
        errors.append(f"manifest ContentPackFor.MinimumVersion is {mv!r}, expected >= {CP_MIN}")
    keys = m.get("UpdateKeys")
    if keys is not None and (not isinstance(keys, list) or not keys or not all(
            isinstance(k, str) and UPDATE_KEY.match(k) for k in keys)):
        errors.append(f"manifest UpdateKeys {keys!r} are not valid SMAPI update keys (omit the field instead)")
    return errors


def _referenced(patches: list[dict], files: dict[str, bytes], errors: list[str], seen: set[str]) -> None:
    """Collect FromFile references (following Include files) into ``seen``; check each patch."""
    for p in patches:
        action, target = p.get("Action"), p.get("Target")
        ref = p.get("FromFile")
        if ref is not None:
            if ref not in files:
                errors.append(f"{action} {target or ''}: FromFile {ref} is not in the zip")
                continue
            if ref in seen:
                continue
            seen.add(ref)
            if action == "Include":
                try:
                    inner = json.loads(files[ref].decode("utf-8"))["Changes"]
                except (ValueError, KeyError, TypeError) as e:
                    errors.append(f"{ref}: not a Content Patcher include ({e})")
                    continue
                _referenced(inner, files, errors, seen)
        if action == "Include":
            continue
        always = target in ("Data/AdditionalLanguages", build.BUTTON_ASSET)
        if not always and p.get("When") != {"Language": build.LANG}:
            errors.append(f"{action} {target}: not conditioned on Language {build.LANG}")
        if action == "EditData":
            for k, v in (p.get("Entries") or {}).items():
                if isinstance(v, str) and "<x id=" in v:
                    errors.append(f"{target}/{k}: leftover placeholder")
            for k, fs in (p.get("Fields") or {}).items():
                for i, v in (fs.items() if isinstance(fs, dict) else ()):
                    if isinstance(v, str) and "<x id=" in v:
                        errors.append(f"{target}/{k} field {i}: leftover placeholder")


def validate_zip(data: bytes, version: str | None = None) -> list[str]:
    """All problems found in a release zip (empty list = OK)."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as e:
        return [f"not a zip file: {e}"]
    errors, files = [], {}
    for info in zf.infolist():
        p = PurePosixPath(info.filename)
        if info.filename.startswith("/") or ".." in p.parts or "\\" in info.filename:
            errors.append(f"unsafe path {info.filename!r}")
            continue
        if not p.parts or p.parts[0] != FOLDER:
            errors.append(f"{info.filename}: outside the {FOLDER}/ folder")
            continue
        if info.is_dir():
            continue
        rel = str(PurePosixPath(*p.parts[1:]))
        if any(part.startswith(".") for part in p.parts[1:]):
            errors.append(f"{info.filename}: hidden file")
        elif p.suffix.lower() not in ALLOWED_SUFFIXES and rel != LICENSE_FILE:
            errors.append(f"{info.filename}: stray file (only .json, .png and {LICENSE_FILE} are shipped)")
        files[rel] = zf.read(info)
    parsed = {}
    for rel, raw in files.items():
        if rel.endswith(".json"):
            try:
                parsed[rel] = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, ValueError) as e:
                errors.append(f"{rel}: invalid JSON ({e})")
        elif rel.endswith(".png") and raw[:8] != b"\x89PNG\r\n\x1a\n":
            errors.append(f"{rel}: not a PNG")
    for need in ("manifest.json", "content.json", LICENSE_FILE):
        if need not in files:
            errors.append(f"{FOLDER}/{need} missing")
    if LICENSE_FILE in files and not files[LICENSE_FILE].strip():
        errors.append(f"{FOLDER}/{LICENSE_FILE} is empty")
    if errors:
        return errors
    errors += _manifest_errors(parsed["manifest.json"], version)
    content = parsed["content.json"]
    fmt = content.get("Format")
    if not isinstance(fmt, str) or _version_tuple(fmt) < _version_tuple(CP_MIN):
        errors.append(f"content.json Format {fmt!r}, expected >= {CP_MIN}")
    seen: set[str] = set()
    _referenced(content.get("Changes") or [], files, errors, seen)
    for rel in sorted(set(files) - seen - {"manifest.json", "content.json", LICENSE_FILE}):
        errors.append(f"{rel}: not referenced by content.json")
    return errors


# --- build ---------------------------------------------------------------------------------------------------


def fresh_pack(out: Path, db: Path, content: Path, groups=GROUPS) -> None:
    from sdvet.db import Store

    if not content.is_dir():
        raise ReleaseError(f"{content}: unpacked game text not found (a release can only be built where it is)")
    store = Store(db)
    edits, skipped, _ = build.collect(store, content, set(groups))
    build.write_pack(out, edits)
    errors, counts = build.validate(out, content, build.DEFAULT_IMAGES if build.DEFAULT_IMAGES.is_dir() else None)
    if errors:
        raise ReleaseError("pack validation failed:\n  " + "\n  ".join(errors[:20]))
    print(f"built {sum(counts.values())} entries in {len(counts)} assets; skipped {dict(skipped)}")


def check_reusable(pack: Path, db: Path) -> None:
    content = pack / "content.json"
    if not content.exists():
        raise ReleaseError(f"{pack} is not a built pack")
    if content.stat().st_mtime <= db.stat().st_mtime:
        raise ReleaseError(f"{pack} is older than {db}: rebuild (drop --reuse)")


def write_zip(pack: Path, dest: Path) -> None:
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for path in sorted(p for p in pack.rglob("*") if p.is_file()):
            info = zipfile.ZipInfo(f"{FOLDER}/{path.relative_to(pack).as_posix()}", ZIP_DATE)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            zf.writestr(info, path.read_bytes())


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def progress_table(db: Path, fonts: Path | None = None) -> str:
    """The README progress table from tools/progress.py, without the README markers and with repo links made
    absolute (the notes are shown on the Releases page). ``fonts``: unpacked game content with the game fonts
    (default: tools/progress.py's)."""
    spec = importlib.util.spec_from_file_location("progress", ROOT / "tools" / "progress.py")
    progress = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(progress)
    block = progress.table(db, content=fonts or progress.DEFAULT_IMAGES)
    block = block.replace("](notes/", f"]({REPO_URL}/blob/main/notes/")
    return "\n".join(line for line in block.splitlines() if line not in (progress.START, progress.END))


CAVEATS = [
    "Machine-assisted translation, only partly proofread: expect rough spots and please report them.",
    "Some text drawn into images (community board, calendar, bundle notes, map signs) is still English.",
    "Credits and the Desert Festival event are not translated yet.",
    "Character, place and store names stay English by design.",
    "The game fonts have no š/ž: such words are spelled with sh/zh or rephrased; punctuation is plain ASCII.",
    "Names the game pastes into sentences cannot be inflected, so those sentences can read a little stiff.",
]


def release_notes(version: str, table: str, digest: str) -> str:
    m = release_manifest(version)
    lines = [
        f"# Eesti keel {version}",
        "",
        "Estonian language pack for Stardew Valley 1.6 (PC), a Content Patcher content pack."
        + (" This is a pre-release." if "-" in version else ""),
        "",
        "## Progress",
        "",
        table,
        "",
        "## Installing",
        "",
        f"Unzip `{zip_name(version)}` into the game's `Mods` folder so you get `Mods/{FOLDER}/`, start the game "
        "through SMAPI and pick **EESTI** in the title screen's language menu. Full steps: "
        f"[README, Installing]({REPO_URL}#installing).",
        "",
        "## Requirements",
        "",
        "- Stardew Valley 1.6.15 or later (PC)",
        f"- [SMAPI](https://smapi.io/) {m['MinimumApiVersion']} or later",
        f"- [Content Patcher](https://www.nexusmods.com/stardewvalley/mods/1915) {CP_MIN} or later",
        "",
        "## Licence",
        "",
        LICENCE_LINE,
        "",
        "## Known caveats",
        "",
        *[f"- {c}" for c in CAVEATS],
        f"- More in the [README]({REPO_URL}#caveats).",
        "",
        "## Checksum",
        "",
        f"SHA-256 of `{zip_name(version)}`: `{digest}`",
        "",
    ]
    return "\n".join(lines)


def make_release(version: str, db: Path, content: Path, dist: Path, reuse: Path | None = None,
                 update_keys: list[str] | None = None, licence: Path = LICENSE_SOURCE) -> dict[str, Path]:
    check_version(version)
    manifest = release_manifest(version, update_keys)
    if not licence.is_file():
        raise ReleaseError(f"{licence} missing: the zip must ship the translation licence")
    dist.mkdir(parents=True, exist_ok=True)
    stage = dist / "stage" / FOLDER
    if stage.parent.exists():
        shutil.rmtree(stage.parent)
    if reuse is not None:
        check_reusable(reuse, db)
        shutil.copytree(reuse, stage)
    else:
        fresh_pack(stage, db, content)
    (stage / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    shutil.copyfile(licence, stage / LICENSE_FILE)
    z = dist / zip_name(version)
    write_zip(stage, z)
    errors = validate_zip(z.read_bytes(), version)
    if errors:
        raise ReleaseError("zip validation failed:\n  " + "\n  ".join(errors[:50]))
    digest = sha256(z)
    sums = dist / f"EestiKeel-{version}.sha256"
    sums.write_text(f"{digest}  {z.name}\n", encoding="utf-8")
    notes = dist / f"release-notes-{version}.md"
    notes.write_text(release_notes(version, progress_table(db), digest), encoding="utf-8")
    shutil.rmtree(stage.parent)
    return {"zip": z, "sha256": sums, "notes": notes}


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m sdvet.release")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="build, zip, validate, checksum and notes")
    b.add_argument("version")
    b.add_argument("--db", type=Path, default=Path("~/sdvet/work/strings.db"))
    b.add_argument("--content", type=Path, default=ROOT / "content")
    b.add_argument("--dist", type=Path, default=ROOT / "dist")
    b.add_argument("--reuse", type=Path, help="use this built pack (must be newer than the DB) instead of building")
    b.add_argument("--update-key", action="append", default=[], help="SMAPI update key, e.g. GitHub:owner/repo")
    v = sub.add_parser("validate", help="check a release zip (no game files needed)")
    v.add_argument("zip", type=Path)
    v.add_argument("--version")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "build":
            out = make_release(a.version, a.db.expanduser(), a.content.expanduser(), a.dist.expanduser(),
                               a.reuse and a.reuse.expanduser(), a.update_key)
            for kind, path in out.items():
                print(f"{kind:<7}{path}  ({path.stat().st_size:,} bytes)")
            print("sha256", out["sha256"].read_text(encoding="utf-8").split()[0])
        else:
            errors = validate_zip(a.zip.read_bytes(), a.version and check_version(a.version))
            if errors:
                print(f"INVALID ({len(errors)}):")
                for e in errors[:100]:
                    print("  " + e)
                raise SystemExit(1)
            print(f"{a.zip}: OK")
    except ReleaseError as e:
        raise SystemExit(f"error: {e}")


if __name__ == "__main__":
    main()
