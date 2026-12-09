"""Release packaging: build the pack, write the release manifest, zip, validate, checksum and notes.

Usage (repo root):

    uv run python -m sdvet.release build 0.1.0-alpha.1 [--db ~/sdvet/work/strings.db] [--content CONTENT_UNPACKED]
                                                       [--reuse PACK_DIR] [--dist dist]
                                                       [--allow-inconsistent "<why>"]
    uv run python -m sdvet.release validate dist/EestiKeel-0.1.0-alpha.1.zip [--version 0.1.0-alpha.1]

``build`` builds the pack fresh from the DB (needs the unpacked game text, so it only runs on a machine that has
it), or with ``--reuse`` takes an existing build after checking it is newer than the DB. It then writes the
release manifest, zips ``[CP] Eesti keel/`` as ``dist/EestiKeel-<version>.zip``, validates the zip, and writes
``EestiKeel-<version>.sha256`` and ``release-notes-<version>.md`` next to it. The image rows
(``sdvet.images_sync``) are synced from the image pipeline (``--images``) and the consistency check
(``sdvet.consistency``, recurring segments included) runs on the DB first: unexplained findings stop the release
until they are fixed or decided in the review tool's Consistency tab (a canonical Estonian, or "OK to differ").
``--allow-inconsistent "<why>"`` releases anyway (the reason is printed; for an urgent fix only).

Images (issue #81): a fresh build rebuilds every packaged image from its clean base and recipe
(``build.prepare_textures``); with or without ``--reuse`` every image in the pack must match its approved fingerprint
(``sdvet.image_fingerprints``), and the release prints the images "since the last release"
(``sdvet.image_release``: new, changed, game art changed upstream, removed, unchanged) and refuses while a new or
changed area is not approved or picked. It writes ``data/releases/images-<version>.json`` (hashes only: commit it)
and keeps the release's PNGs in ``<images>/releases/<version>/`` (local) for the Images tab.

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

from sdvet import build, paths
from sdvet.textmode import ESTONIAN_ONLY, FALLBACK, FULL

ROOT = Path(__file__).resolve().parents[2]
FOLDER = "[CP] Eesti keel"
NAME = "Eesti keel"
CP_ID = "Pathoschild.ContentPatcher"
CP_MIN = "2.9.0"
GROUPS = ("ui", "items", "dialogue", "events", "mail", "maps", "other")
REPO_URL = "https://github.com/dyyd/stardew-valley-estonian"
FONT_SMASHER_URL = "https://www.nexusmods.com/stardewvalley/mods/38900"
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
    deps = m.get("Dependencies")
    fs = [d for d in deps if isinstance(d, dict) and d.get("UniqueID") == build.FONT_SMASHER] \
        if isinstance(deps, list) else []
    if not fs:
        errors.append(f"manifest Dependencies lack the optional {build.FONT_SMASHER} (it must load before the pack)")
    elif any(d.get("IsRequired") is not False for d in fs):
        errors.append(f"manifest dependency {build.FONT_SMASHER} must have IsRequired false (the pack has a "
                      "fallback without it)")
    keys = m.get("UpdateKeys")
    if keys is not None and (not isinstance(keys, list) or not keys or not all(
            isinstance(k, str) and UPDATE_KEY.match(k) for k in keys)):
        errors.append(f"manifest UpdateKeys {keys!r} are not valid SMAPI update keys (omit the field instead)")
    return errors


def _referenced(patches: list[dict], files: dict[str, bytes], errors: list[str], seen: set[str],
                found: list[tuple[dict, bool]] | None = None, included: bool = False) -> None:
    """Collect FromFile references (following Include files) into ``seen`` and the non-Include patches into
    ``found`` as (patch, from an Include file: a text patch); check each patch."""
    found = [] if found is None else found
    for p in patches:
        action, target = p.get("Action"), p.get("Target")
        ref = p.get("FromFile")
        if ref is not None:
            if ref not in files:
                errors.append(f"{action} {target or ''}: FromFile {ref} is not in the zip")
                continue
            if action == "Include" and ref in seen:
                continue
            seen.add(ref)
            if action == "Include":
                try:
                    inner = json.loads(files[ref].decode("utf-8"))["Changes"]
                except (ValueError, KeyError, TypeError) as e:
                    errors.append(f"{ref}: not a Content Patcher include ({e})")
                    continue
                _referenced(inner, files, errors, seen, found, True)
        if action == "Include":
            continue
        found.append((p, included))
        always = target in ("Data/AdditionalLanguages", build.BUTTON_ASSET)
        glyph = not included and build.is_glyph_patch(p)
        if not always and not glyph and build.mode_of(p) is None:
            errors.append(f"{action} {target}: not conditioned on Language {build.LANG} "
                          "(and Font Smasher for a mode)")
        if action == "EditData":
            for (k, i), v in _texts(p).items():
                where = f"{target}/{k}" + ("" if i is None else f" field {i}")
                if isinstance(v, str) and "<x id=" in v:
                    errors.append(f"{where}: leftover placeholder")
                if build.mode_of(p) != FULL and isinstance(v, str) and (bad := sorted(set(v) & ESTONIAN_ONLY)):
                    errors.append(f"{where}: {''.join(bad)!r} in text shown without Font Smasher")


def _texts(p: dict) -> dict:
    """{(key, field index or None): value} of an EditData patch."""
    out = {(k, None): v for k, v in (p.get("Entries") or {}).items()}
    for k, fs in (p.get("Fields") or {}).items():
        for i, v in (fs.items() if isinstance(fs, dict) else ()):
            out[(k, i)] = v
    return out


def _mode_errors(found: list[tuple[dict, bool]], manifest: dict) -> list[str]:
    """Full and fallback text patches (EditData in the Include files) of a target hold the same keys; full-mode
    patches (text or glyphs) need the optional Font Smasher dependency."""
    errors = []
    keys: dict[str, dict[str, set]] = {}
    for p, text in found:
        mode = build.mode_of(p)
        if text and p.get("Action") == "EditData" and mode in (FULL, FALLBACK):
            keys.setdefault(p.get("Target"), {FULL: set(), FALLBACK: set()})[mode] |= set(_texts(p))
    for target, by in sorted(keys.items(), key=lambda kv: str(kv[0])):
        if by[FULL] != by[FALLBACK]:
            diff = sorted(map(str, by[FULL] ^ by[FALLBACK]))
            errors.append(f"{target}: full and fallback patches differ in {len(diff)} keys, e.g. {diff[:3]}")
    if any(build.mode_of(p) == FULL for p, _ in found) and not any(
            isinstance(d, dict) and d.get("UniqueID") == build.FONT_SMASHER for d in manifest.get("Dependencies") or []):
        errors.append(f"Font Smasher patches but no {build.FONT_SMASHER} dependency in the manifest")
    return errors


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
    found: list[dict] = []
    _referenced(content.get("Changes") or [], files, errors, seen, found)
    errors += _mode_errors(found, parsed["manifest.json"])
    for rel in sorted(set(files) - seen - {"manifest.json", "content.json", LICENSE_FILE}):
        errors.append(f"{rel}: not referenced by content.json")
    return errors


# --- build ---------------------------------------------------------------------------------------------------


def fresh_pack(out: Path, db: Path, content: Path | None, groups=GROUPS, glyphs: Path = build.GLYPHS,
               require_glyphs: bool = False) -> None:
    from sdvet.db import Store

    if content is None:
        raise ReleaseError(paths.not_found_message())
    if not content.is_dir():
        raise ReleaseError(f"{content}: unpacked game text not found (a release can only be built where it is)")
    store = Store(db)
    try:
        build.prepare_textures(content if paths.has_images(content) else None, build.PACK_ASSETS)
    except build.BuildError as e:
        raise ReleaseError(str(e)) from e
    bundle = build.glyph_bundle(glyphs, require_glyphs)
    edits, skipped, _ = build.collect(store, content, set(groups), full_mode=bundle is not None)
    build.write_pack(out, edits, glyphs=bundle)
    errors, counts = build.validate(out, content, content if paths.has_images(content) else None)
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
    (default: ``sdvet.paths.find_content``)."""
    spec = importlib.util.spec_from_file_location("progress", ROOT / "tools" / "progress.py")
    progress = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(progress)
    block = progress.table(db, content=fonts)
    for folder in ("notes/", "data/"):  # repo links work from the release page too
        block = block.replace(f"]({folder}", f"]({REPO_URL}/blob/main/{folder}")
    return "\n".join(line for line in block.splitlines() if line not in (progress.START, progress.END))


CAVEATS = [
    "Machine-assisted translation, only partly proofread: expect rough spots and please report them.",
    "Two pictures still show English: the Squid Fest sign and Pierre's seed poster on the calendar (they need "
    "tilted, hand-styled lettering). Logos and brands (Joja, Qi) keep their English on purpose.",
    "Character names and the brands Joja and Qi stay English by design; places, businesses, festivals and titles "
    "are translated.",
    "š, ž and Estonian quotes need Font Smasher (recommended); without it the pack spells them sh/zh and uses "
    "plain ASCII punctuation.",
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
        f"- Recommended: [Font Smasher]({FONT_SMASHER_URL}), for š, ž and Estonian quotes (without it the pack "
        "falls back to sh/zh)",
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


def check_consistency(db: Path, strict: bool = False, groups=GROUPS) -> None:
    """The consistency check (``sdvet.consistency``) over the shipped text: a warning, or a ReleaseError when
    ``strict`` and it has unexplained findings."""
    from sdvet import consistency
    from sdvet.db import Store

    rep = consistency.check_store(Store(db), groups)
    if not rep.problems():
        return
    if strict:
        raise ReleaseError(f"{rep.summary()}: fix them or decide them in the review tool's Consistency tab "
                           "(report: uv run python -m sdvet.consistency; --allow-inconsistent \"<why>\" overrides)")
    print(f"warning: {rep.summary()}")


def sync_images(db: Path, images: Path | None = None) -> None:
    """Bring the image rows (``sdvet.images_sync``) in step with the image pipeline before the consistency check, so
    it checks the image texts that ship. Without an image folder they are left as they are (a note)."""
    from sdvet import images_sync
    from sdvet.db import Store
    from sdvet.review.images import ImageSet, Images

    if images is None:
        print("note: no image folder (--images): image rows not synced")
        return
    imageset = ImageSet(images)
    store = Store(db)
    res = images_sync.sync(store, Images(store.db, imageset, sync_decisions=False))
    print(f"image rows: {sum(res.counts.values())} {res.counts}, {len(res.text)} texts changed")
    store.db.close()


def check_images(version: str, stage: Path, approved: Path | None = None,
                 releases: Path | None = None) -> tuple[dict, list[dict]]:
    """The pack's images against their approved fingerprints and the previous release (sdvet.image_release):
    prints the comparison; raises when an image differs from its approved one or a new or changed area is not
    approved. Returns (this release's image manifest, the texture entries)."""
    from sdvet import image_fingerprints as fp
    from sdvet import image_release as ir

    approved_fps = fp.load(approved or fp.APPROVED)
    textures = ir.pack_textures(stage)
    cur = ir.build_manifest(textures, stage / "assets", fp.load(build.PACK_ASSETS / fp.BUILT), approved_fps)
    prev = ir.previous(version, releases or ir.RELEASES)
    pv, pareas = prev if prev else (None, None)
    comparison = ir.compare_manifests(pareas, cur)
    print(ir.report(comparison, pv, cur, pareas))
    mismatches = fp.compare(cur, approved_fps)
    if mismatches:
        raise ReleaseError(fp.report(mismatches))
    bad = ir.unapproved(comparison, cur, approved_fps)
    if bad:
        raise ReleaseError(f"{len(bad)} new or changed image areas are not approved or picked: {', '.join(bad[:20])}")
    return cur, textures


def make_release(version: str, db: Path, content: Path | None, dist: Path, reuse: Path | None = None,
                 update_keys: list[str] | None = None, licence: Path = LICENSE_SOURCE,
                 require_glyphs: bool = False, strict_consistency: bool = True,
                 images: Path | None = None, approved: Path | None = None,
                 releases: Path | None = None) -> dict[str, Path]:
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
        fresh_pack(stage, db, content, require_glyphs=require_glyphs)
    image_manifest, textures = check_images(version, stage, approved, releases)
    sync_images(db, images)
    check_consistency(db, strict_consistency)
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
    from sdvet import image_release as ir

    manifest_file = ir.write_manifest(version, image_manifest, releases or ir.RELEASES)
    kept = ir.archive(version, textures, stage / "assets", images)
    if kept:
        print(f"release images kept in {kept}")
    shutil.rmtree(stage.parent)
    return {"zip": z, "sha256": sums, "notes": notes, "images": manifest_file}


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m sdvet.release")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="build, zip, validate, checksum and notes")
    b.add_argument("version")
    b.add_argument("--db", type=Path, default=Path("~/sdvet/work/strings.db"))
    b.add_argument("--content", type=Path,
                   help=f"unpacked game content (default: ${paths.ENV} or ~/sdvet/content-unpacked, ...)")
    b.add_argument("--dist", type=Path, default=ROOT / "dist")
    b.add_argument("--reuse", type=Path, help="use this built pack (must be newer than the DB) instead of building")
    b.add_argument("--update-key", action="append", default=[], help="SMAPI update key, e.g. GitHub:owner/repo")
    b.add_argument("--require-glyphs", action="store_true",
                   help="fail when the glyph bundle (tools/make_glyphs.py) is missing instead of shipping sh/zh only")
    b.add_argument("--images", type=Path, help="image folder (inventory.json) for the image rows' sync "
                                               "(default ~/sdvet/images or ~/sdvet/work/images)")
    b.add_argument("--strict-consistency", action="store_true",
                   help="(the default now) fail when the consistency check finds unexplained problems")
    b.add_argument("--allow-inconsistent", metavar="WHY",
                   help="release despite unexplained consistency findings (say why; printed)")
    v = sub.add_parser("validate", help="check a release zip (no game files needed)")
    v.add_argument("zip", type=Path)
    v.add_argument("--version")
    a = ap.parse_args(argv)
    from sdvet.review.images import find_images

    try:
        if a.cmd == "build":
            if a.allow_inconsistent is not None and not a.allow_inconsistent.strip():
                raise ReleaseError("--allow-inconsistent needs a reason")
            if a.allow_inconsistent:
                print(f"warning: releasing despite unexplained consistency findings: {a.allow_inconsistent}")
            out = make_release(a.version, a.db.expanduser(), paths.find_content(a.content), a.dist.expanduser(),
                               a.reuse and a.reuse.expanduser(), a.update_key, require_glyphs=a.require_glyphs,
                               strict_consistency=not a.allow_inconsistent, images=find_images(a.images))
            for kind, path in out.items():
                print(f"{kind:<7}{path}  ({path.stat().st_size:,} bytes)")
            print("sha256", out["sha256"].read_text(encoding="utf-8").split()[0])
            print(f"commit {out['images']} (the release's image manifest: hashes only)")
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
