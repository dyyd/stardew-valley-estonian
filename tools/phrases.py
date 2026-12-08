"""Repeated phrases (data/phrases.json) read the same in the game text and in the images.

Usage (from the repo root):
    uv run python tools/phrases.py            # list every difference; exit 1 on one not marked "open"

Checks, without game files:
- a phrase that is also a glossary term (data/glossary_decisions.json) has the glossary's Estonian;
- every image area the phrase lists has a text recipe (tools/image_e2), and the recipe's text (the owner's
  approved one, else its first option) contains the phrase or is part of it, letters only: case, spaces, line
  breaks, hyphens and punctuation ignored (a sign may split a name over lines or show part of a title).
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
    if hasattr(recipe, "options"):
        return recipe.options[0].text if recipe.options else ""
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


def main() -> int:
    sys.path.insert(0, str(ROOT / "tools"))
    import image_e2
    diffs = check(load(), image_e2.recipes(), json.loads(GLOSSARY.read_text(encoding="utf-8")))
    for d in diffs:
        print(d)
    bad = [d for d in diffs if not d.open]
    print(f"{len(diffs)} differences, {len(bad)} not marked open")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
