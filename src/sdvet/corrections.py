"""Correction data for the ``tools/apply_*`` scripts, kept outside the repo.

The corrections quote translated (and sometimes English) game lines, so they live in JSON files under
``~/sdvet/work/corrections/`` (one per tool, ``<tool>.json``) and the scripts read them through ``--data``. The repo
only holds the logic.

Row edits are lists of objects:

- ``{"asset": "Strings/UI", "key": "SomeKey", "text": "Uus tekst"}``: the full new text;
- ``{"asset": "Strings/UI", "key": "SomeKey", "replace": [["vana", "uus"], ...]}``: substring replacements;
- ``{"id": 123, "replace": [["vana", "uus"], ...]}``: substring replacements on a row addressed by DB id.
"""

from __future__ import annotations

import json
from pathlib import Path

DEFAULT_DIR = Path("~/sdvet/work/corrections").expanduser()

Edit = str | list[tuple[str, str]]


class DataError(ValueError):
    pass


class PersonGuard:
    """The shared check every machine tool runs before it stores a review (issue #19): a row with a person's review
    (``sdvet.db.PEOPLE``, or a NULL reviewer) is skipped, never edited, and recorded so the tool can report it.

        guard = PersonGuard(store)
        for ...:
            if guard.skip(row_id, "Strings/UI|Key"):
                continue
            store.add_review(row_id, "edit", new, reviewer="some-machine-pass")
        guard.report()

    The build ignores machine reviews on rows with a person's accept/pick/edit anyway (``Store.decision``); the guard
    keeps them out of the DB and tells the owner which proposed edits were not applied. A row whose only person's
    review is a flag is skipped too: a machine edit would ship there, and the flag asks for a person to decide."""

    def __init__(self, store):
        self.store = store
        self.skipped: list[tuple[int, str, str, str]] = []  # (id, where, person reviewer, their action)

    def skip(self, string_id: int, where: str = "") -> bool:
        person = self.store.person_review(string_id)
        if person is None:
            return False
        self.skipped.append((int(string_id), where, person["reviewer"] or "review tool (NULL)", person["action"]))
        return True

    def report(self, out=print) -> None:
        out(f"skipped {len(self.skipped)} rows with a person's review (not edited):")
        for sid, where, reviewer, action in self.skipped:
            out(f"  {sid} {where} ({reviewer} {action})".rstrip())


def default_path(tool: str) -> Path:
    return DEFAULT_DIR / f"{tool}.json"


def load(path: Path) -> dict:
    path = Path(path).expanduser()
    if not path.exists():
        raise DataError(f"{path} missing: the correction data is kept outside the repo (see sdvet.corrections)")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise DataError(f"{path}: expected a JSON object")
    return data


def save(path: Path, data: dict) -> None:
    path = Path(path).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def _pairs(item: dict) -> list[tuple[str, str]]:
    pairs = item["replace"]
    if not all(isinstance(p, list) and len(p) == 2 and all(isinstance(s, str) for s in p) for p in pairs):
        raise DataError(f"bad replace list in {item}")
    return [(old, new) for old, new in pairs]


def key_edits(items: list[dict]) -> dict[tuple[str, str], Edit]:
    """``[{"asset", "key", "text" | "replace"}]`` -> ``{(asset, key): text | [(old, new), ...]}``."""
    out: dict[tuple[str, str], Edit] = {}
    for item in items:
        k = (item["asset"], item["key"])
        if k in out:
            raise DataError(f"duplicate edit for {k[0]}|{k[1]}")
        if ("text" in item) == ("replace" in item):
            raise DataError(f"{k[0]}|{k[1]}: give exactly one of text / replace")
        out[k] = item["text"] if "text" in item else _pairs(item)
    return out


def id_edits(items: list[dict]) -> dict[int, list[tuple[str, str]]]:
    """``[{"id", "replace"}]`` -> ``{id: [(old, new), ...]}``."""
    out: dict[int, list[tuple[str, str]]] = {}
    for item in items:
        rid = int(item["id"])
        if rid in out:
            raise DataError(f"duplicate edit for row {rid}")
        out[rid] = _pairs(item)
    return out


def key_items(edits: dict[tuple[str, str], Edit]) -> list[dict]:
    """Inverse of ``key_edits``."""
    return [{"asset": a, "key": k, **({"text": e} if isinstance(e, str) else {"replace": [list(p) for p in e]})}
            for (a, k), e in edits.items()]


def id_items(edits: dict[int, list[tuple[str, str]]]) -> list[dict]:
    """Inverse of ``id_edits``."""
    return [{"id": rid, "replace": [list(p) for p in e]} for rid, e in edits.items()]
