"""Repeated phrases (data/phrases.json) read the same in the game text and in the images.

Usage (from the repo root):
    uv run python tools/phrases.py [--db ~/sdvet/work/strings.db]   # list every difference; exit 1 on one not "open"

Checks, without game files:
- a phrase that is also a glossary term (data/glossary_decisions.json) has the glossary's Estonian;
- every image area the phrase lists has a text recipe (tools/image_e2), and the recipe's text (the owner's
  approved one, else the option with the recipe's decided text, else its first option not superseded) contains the
  phrase or is part of it, letters only: case, spaces, line breaks, hyphens and punctuation ignored (a sign may
  split a name over lines or show part of a title).
- with ``--db``: the image rows of the translations DB (``sdvet.images_sync``, issue #76) too: every image area
  whose English has the phrase (letters only) has its Estonian, whether phrases.json lists the area or not (areas
  kept in English and areas without a text are skipped; ``also_en``: other English of the same phrase). A listed area's ``open`` note applies here as well; a
  region listed with an ``area`` (one of several texts there) is left to the recipe check.
A difference marked ``open`` in phrases.json waits for the owner: listed, not an error.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PHRASES = ROOT / "data" / "phrases.json"
GLOSSARY = ROOT / "data" / "glossary_decisions.json"


def letters(text: str) -> str:
    return "".join(c for c in text.lower() if c.isalpha())


@dataclass
class Difference:
    phrase: str
    where: str
    found: str
    expected: str
    open: str = ""

    def __str__(self) -> str:
        tag = f"open: {self.open}" if self.open else "DIFFERS"
        return f"[{self.phrase}] {self.where}: {self.found!r} vs {self.expected!r} ({tag})"


def load(path: Path = PHRASES) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))["phrases"]


def image_text(recipe) -> str:
    review = getattr(recipe, "review", None)
    if review is not None and review.approved:
        return review.approved
    if hasattr(recipe, "options"):  # the first option not superseded by a later owner request
        current = [o for o in recipe.options if not getattr(o, "superseded", "")] or recipe.options
        decided = getattr(recipe, "decided", "")  # the owner's text, when an option renders it
        chosen = [o for o in current if decided and letters(o.text) == letters(decided)]
        return (chosen or current)[0].text if current else ""
    return recipe.texts[0] if recipe.texts else ""


def matches(found: str, expected: str) -> bool:
    a, b = letters(found), letters(expected)
    return bool(a) and bool(b) and (a in b or b in a)


def check(phrases: list[dict], recipes: list, glossary: list[dict] | None = None) -> list[Difference]:
    out: list[Difference] = []
    terms = {g["en"]: g["et"] for g in (glossary or [])}
    for p in phrases:
        if p["en"] in terms and p["et"] and letters(terms[p["en"]]) != letters(p["et"]):
            out.append(Difference(p["id"], "glossary", terms[p["en"]], p["et"]))
        for img in p.get("images", []):
            rs = [r for r in recipes if r.region == img["region"]
                  and (not img.get("area") or getattr(getattr(r, "area", None), "id", "") == img["area"])]
            if not rs:
                out.append(Difference(p["id"], img["region"], "", p["et"], img.get("open", "")
                                      or ""))
                if not img.get("open"):
                    out[-1].found = "(no text recipe)"
                continue
            for r in rs:
                text = image_text(r)
                if not p["et"] or not matches(text, p["et"]):
                    out.append(Difference(p["id"], img["region"], text, p["et"], img.get("open", "")))
    return out


def check_rows(phrases: list[dict], rows: list[dict]) -> list[Difference]:
    """The image rows of the DB (``sdvet.images_sync.image_rows``) against the phrases: an area whose English has
    a phrase's English must have its Estonian."""
    out: list[Difference] = []
    for p in phrases:
        for en in [letters(x) for x in [p["en"], *p.get("also_en", [])]]:
            out += _check_rows_one(p, en, rows)
    return out


def _check_rows_one(p: dict, en: str, rows: list[dict]) -> list[Difference]:
    out: list[Difference] = []
    if not p["et"] or len(en) < 4:
        return out
    open_note = {i["region"]: i.get("open", "") for i in p.get("images", [])}
    # a region listed with an ``area`` has several texts: the recipe check above compares that one TextArea, so
    # the row (all the region's texts) is not compared as a whole
    by_area = {i["region"] for i in p.get("images", []) if i.get("area")}
    for r in rows:
        if not r["et"] or r["status"] == "keep" or en not in letters(r["en"] or ""):
            continue
        if by_area & {r["key"], *r["regions"]}:
            continue
        if not matches(r["et"], p["et"]):
            note = next((open_note[g] for g in [r["key"], *r["regions"]] if open_note.get(g)), "")
            out.append(Difference(p["id"], f"image row {r['key']} ({r['status']})", r["et"], p["et"], note))
    return out


def main(argv: list[str] | None = None) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="tools/phrases.py")
    ap.add_argument("--db", type=Path, help="also check the DB's image rows (sdvet.images_sync)")
    a = ap.parse_args(argv)
    sys.path.insert(0, str(ROOT / "tools"))
    import image_e2
    diffs = check(load(), image_e2.recipes(), json.loads(GLOSSARY.read_text(encoding="utf-8")))
    if a.db:
        from sdvet.db import Store
        from sdvet.images_sync import image_rows
        diffs += check_rows(load(), image_rows(Store(a.db.expanduser(), readonly=True)))
    for d in diffs:
        print(d)
    bad = [d for d in diffs if not d.open]
    print(f"{len(diffs)} differences, {len(bad)} not marked open")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
