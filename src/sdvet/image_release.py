"""Image manifests of the releases and the "changed since last release" review (issue #81).

    uv run python -m sdvet.image_release compare [--pack PACK_DIR | --assets src/sdvet/pack_assets] [--version V]

Every release writes ``data/releases/images-<version>.json`` (committed: hashes only, no pixels): per packaged image
area (``sdvet.image_fingerprints`` piece key) its card, ``fingerprint``, ``source`` (the hash of the game art it was
drawn on) and ``recipe`` (the recipe version). ``compare_manifests`` sorts the areas of a new build against the
previous release's manifest (the highest version below the new one):

- ``new``: not in the previous release;
- ``changed``: other pixels than in the previous release, on the same game art;
- ``upstream``: the game art under it changed upstream (its pixels may or may not have changed);
- ``removed``: in the previous release, not in this one;
- ``unchanged``: the same pixels: no re-review.

``tools/release.py`` prints the comparison and refuses to release while a new, changed or upstream-changed area's
pixels are not the approved (or picked) ones (``unapproved``). The PNGs of every release are kept locally (outside
git, they are game art) in ``<images>/releases/<version>/`` so the Images tab's "Since last release" filter can show
the previous image next to the new one.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
from pathlib import Path

from sdvet import image_fingerprints as fp
from sdvet import translations

ROOT = Path(__file__).resolve().parents[2]
RELEASES = ROOT / "data" / "releases"
CATEGORIES = ("new", "changed", "upstream", "removed", "unchanged")
CATEGORY_TEXT = {"new": "new", "changed": "changed", "upstream": "game art changed upstream", "removed": "removed",
                 "unchanged": "unchanged"}
ARCHIVE = "releases"  # <images>/releases/<version>/: the PNGs of each release (local, never committed)
_NAME = re.compile(r"^images-(.+)\.json$")


def version_key(v: str) -> tuple:
    """SemVer precedence: 1.0.0-alpha < 1.0.0-alpha.1 < 1.0.0-beta < 1.0.0."""
    core, _, pre = v.split("+")[0].partition("-")
    nums = tuple(int(x) for x in (re.findall(r"\d+", core) + ["0", "0", "0"])[:3])
    if not pre:
        return (*nums, 1, ())
    ids = tuple((0, int(p), "") if p.isdigit() else (1, 0, p) for p in pre.split("."))
    return (*nums, 0, ids)


def manifest_path(version: str, root: Path = RELEASES) -> Path:
    return root / f"images-{version}.json"


def releases(root: Path = RELEASES) -> dict[str, Path]:
    out = {}
    if root.is_dir():
        for p in root.iterdir():
            m = _NAME.match(p.name)
            if m:
                out[m[1]] = p
    return out


def previous(version: str | None, root: Path = RELEASES) -> tuple[str, dict] | None:
    """(version, areas) of the newest release manifest below ``version`` (None: the newest of all)."""
    rs = releases(root)
    older = [v for v in rs if version is None or version_key(v) < version_key(version)]
    if not older:
        return None
    v = max(older, key=version_key)
    return v, json.loads(rs[v].read_text(encoding="utf-8")).get("areas", {})


def pack_textures(pack: Path) -> list[dict]:
    """The texture entries (as textures.json) of a built pack, from its content.json image patches."""
    from sdvet.build import BUTTON_ASSET

    changes = json.loads((pack / "content.json").read_text(encoding="utf-8"))["Changes"]
    out = []
    for c in changes:
        ref = c.get("FromFile") or ""
        if c.get("Action") not in ("Load", "EditImage") or not ref.endswith(".png") or ref.count("/") != 1:
            continue
        area = None
        if c.get("ToArea"):
            t = c["ToArea"]
            area = [t["X"], t["Y"], t["Width"], t["Height"]]
        out.append({"file": ref.split("/", 1)[1], "target": None if c["Target"] == BUTTON_ASSET else c["Target"],
                    "action": c["Action"], "area": area})
    return out


def build_manifest(textures: list[dict], assets: Path, built: dict[str, dict] | None = None,
                   approved: dict[str, dict] | None = None) -> dict[str, dict]:
    """{piece: {card, file, fingerprint, source, recipe}} of the packaged images in ``assets``; ``source`` and
    ``recipe`` come from make_textures' record of these pixels (``built``), else from the approved record."""
    built = fp.load(assets / fp.BUILT) if built is None else built
    approved = fp.load() if approved is None else approved
    out = {}
    for k, p in fp.pieces(textures, assets).items():
        rec = next((r for r in (built.get(k), approved.get(k)) if r and r.get("fingerprint") == p["fingerprint"]), {})
        out[k] = {"card": p["card"], "file": p["file"], "fingerprint": p["fingerprint"],
                  "source": rec.get("source", ""), "recipe": rec.get("recipe", "")}
    return out


def write_manifest(version: str, areas: dict[str, dict], root: Path = RELEASES) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    path = manifest_path(version, root)
    path.write_text(translations.dumps({"version": version, "areas": {
        k: areas[k] for k in sorted(areas, key=translations.natural_key)}}), encoding="utf-8")
    return path


def compare_manifests(prev: dict[str, dict] | None, cur: dict[str, dict]) -> dict[str, list[str]]:
    """{category: piece keys} (see the module doc). Without a previous release every area is new."""
    out: dict[str, list[str]] = {c: [] for c in CATEGORIES}
    prev = prev or {}
    for k in sorted(cur, key=translations.natural_key):
        a, b = prev.get(k), cur[k]
        if a is None:
            out["new"].append(k)
        elif a.get("source") and b.get("source") and a["source"] != b["source"]:
            out["upstream"].append(k)
        elif a.get("fingerprint") != b.get("fingerprint"):
            out["changed"].append(k)
        else:
            out["unchanged"].append(k)
    out["removed"] = sorted((k for k in prev if k not in cur), key=translations.natural_key)
    return out


def unapproved(comparison: dict[str, list[str]], cur: dict[str, dict],
               approved: dict[str, dict] | None = None) -> list[str]:
    """New, changed or upstream-changed areas whose pixels are not the approved (or picked) ones."""
    approved = fp.load() if approved is None else approved
    keys = [*comparison["new"], *comparison["changed"], *comparison["upstream"]]
    return [k for k in keys if approved.get(k, {}).get("fingerprint") != cur[k]["fingerprint"]]


def report(comparison: dict[str, list[str]], prev_version: str | None, cur: dict[str, dict],
           prev: dict[str, dict] | None = None, limit: int = 60) -> str:
    head = (f"Images since {prev_version}:" if prev_version else "Images: no earlier release manifest, every area is new:")
    lines = [head + " " + ", ".join(f"{len(comparison[c])} {CATEGORY_TEXT[c]}" for c in CATEGORIES)]
    for c in ("new", "changed", "upstream", "removed"):
        for k in comparison[c][:limit]:
            rec = cur.get(k) or (prev or {}).get(k) or {}
            card = rec.get("card")
            old = (prev or {}).get(k, {}).get("fingerprint")
            fps = (f"{old} -> {cur[k]['fingerprint']}" if old and k in cur else
                   cur[k]["fingerprint"] if k in cur else f"was {old}")
            lines.append(f"  {CATEGORY_TEXT[c]:<26}{k}{f' (card {card})' if card and card != k else ''}  {fps}")
        if len(comparison[c]) > limit:
            lines.append(f"  ... {len(comparison[c]) - limit} more {CATEGORY_TEXT[c]}")
    return "\n".join(lines)


def archive(version: str, textures: list[dict], assets: Path, images: Path | None) -> Path | None:
    """Keep this release's PNGs in ``<images>/releases/<version>/`` (outside git) for the Images tab."""
    if images is None:
        return None
    dest = images / ARCHIVE / version
    dest.mkdir(parents=True, exist_ok=True)
    for t in textures:
        shutil.copyfile(assets / t["file"], dest / t["file"])
    (dest / "textures.json").write_text(json.dumps(textures, indent=2) + "\n", encoding="utf-8")
    return dest


def since_last_release(built: dict[str, dict], root: Path = RELEASES) -> dict:
    """For the Images tab: the newest release manifest against the current build (``built``: the records of
    pack_assets/fingerprints.json). {"previous": version | None, "areas": {piece: {category, card, before, after}}}."""
    prev = previous(None, root)
    pv, pareas = prev if prev else (None, {})
    cmp = compare_manifests(pareas, built)
    out = {}
    for c in CATEGORIES:
        for k in cmp[c]:
            rec = built.get(k) or pareas.get(k) or {}
            out[k] = {"category": c, "card": rec.get("card"), "file": rec.get("file"),
                      "before": pareas.get(k, {}).get("fingerprint"), "after": built.get(k, {}).get("fingerprint")}
    return {"previous": pv, "areas": out}


def main(argv: list[str] | None = None) -> None:
    from sdvet.build import PACK_ASSETS

    ap = argparse.ArgumentParser(prog="python -m sdvet.image_release")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("compare", help="the packaged images against the previous release's manifest")
    c.add_argument("--pack", type=Path, help="a built pack (content.json + assets/)")
    c.add_argument("--assets", type=Path, default=PACK_ASSETS, help="textures made by tools/make_textures.py")
    c.add_argument("--version", help="the release being made (default: compare with the newest manifest)")
    a = ap.parse_args(argv)
    if a.pack:
        textures, assets = pack_textures(a.pack), a.pack / "assets"
    else:
        textures, assets = json.loads((a.assets / "textures.json").read_text(encoding="utf-8")), a.assets
    cur = build_manifest(textures, assets, fp.load(a.assets / fp.BUILT))
    prev = previous(a.version)
    pv, pareas = prev if prev else (None, None)
    cmp = compare_manifests(pareas, cur)
    print(report(cmp, pv, cur, pareas))
    bad = unapproved(cmp, cur)
    if bad:
        print(f"{len(bad)} new or changed areas are not approved: {', '.join(bad[:20])}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
