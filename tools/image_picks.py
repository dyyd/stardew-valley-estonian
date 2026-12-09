"""The owner's picks that ship: E2 renders (tools/image_e2*.py) the owner picked or approved in the Images tab.

A pick in the Images tab (``sdvet.review.images``) stores the fingerprint of every piece its card covers, but only a
recipe in git ships it. The review tool resolves every card whose newest decision is a pick of an E2 render to the
E2 recipe option of each source area it covers (the card's region and its copies on the other seasonal sheets or for
the other controllers) and keeps them in the DB (table ``image_picks``, ``sdvet.pick_store``); the export writes
them to data/translations/image-picks.json. ``PICKS`` is that file (``make_textures --db``: the DB's table), so no
pick needs a code change. ``tools/make_textures.py`` renders each one on every packaging run, from the clean base of
its sheet (``image_e2.base_image``: the ``image_clean`` recipes, the same base the E2 page drew on) plus the recipe,
exactly as the E2 page does (``image_e2.render_option``; a game-font area: ``image_e2.render_auto``). Nothing is
copied from a page: a render that changes fails the fingerprint check like any other piece.

Pieces. Each box the option's patch covers (``TextArea.boxes()``: the area and its ``copies``; an ``Auto`` area: its
region) is one ``EditImage`` patch, ``Pick_<region>[_<n>].png``, keyed as ``image_e2.fingerprints`` keys the render,
so the fingerprints the pick stored are the approved ones of the packaged pieces.

A pick is identified by its option's position in the recipe (``Option``s are only ever appended, never reordered)
and its text, which is checked: an option edited in place stops the build instead of shipping other words. A
render that errors, draws nothing (``blank``), keeps the English, has been replaced (``superseded``) or is not drawn
on a clean base raises ``TextureError``.

Picks of an older page (B, E: ``image_candidates``) never get here: those renders have no E2 recipe that rebuilds
them, so the owner has to pick an E2 render of the card again.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import image_text as it
from make_textures import TextureError

Rect = tuple[int, int, int, int]


@dataclass(frozen=True)
class Pick:
    """One source area of a picked card: option ``option`` (its position in ``Recipe.options``, or in the renders
    of an ``Auto``) of the ``recipe``-th E2 recipe of ``region`` (0: the first one in ``image_e2.recipes()``), which
    must render ``text``."""
    region: str
    option: int
    text: str
    recipe: int = 0


def from_cards(cards: dict[str, dict]) -> dict[str, tuple[Pick, ...]]:
    """``PICKS`` from the ``cards`` of a picks file or the DB (sdvet.pick_store)."""
    return {card: tuple(Pick(x["region"], int(x["option"]), x["text"], int(x["recipe"])) for x in c["sources"])
            for card, c in cards.items()}


def load(db: Path | None = None) -> dict[str, tuple[Pick, ...]]:
    """The picks that ship: the master DB's table with ``db`` (when it has one), else the committed
    data/translations/image-picks.json."""
    from sdvet import pick_store

    if db is not None and Path(db).expanduser().is_file():
        from sdvet.db import Store

        store = Store(Path(db).expanduser(), readonly=True)
        if pick_store.db_has_table(store.db):
            return from_cards(pick_store.db_load(store.db))
    return from_cards(pick_store.load())


# Images-tab card id -> its source areas (data/translations/image-picks.json; make_textures --db: the DB's)
PICKS: dict[str, tuple[Pick, ...]] = load()


# --- the recipes ---------------------------------------------------------------------------------------------------


@cache
def _recipes() -> dict[tuple[str, int], object]:
    """{(region, n): the n-th E2 recipe of that region}."""
    import image_e2

    out, seen = {}, {}
    for r in image_e2.recipes():
        n = seen.get(r.region, 0)
        seen[r.region] = n + 1
        out[(r.region, n)] = r
    return out


def recipe_of(pick: Pick):
    r = _recipes().get((pick.region, pick.recipe))
    if r is None:
        raise TextureError(f"pick {pick.region}: no E2 recipe #{pick.recipe} of that region")
    return r


def group_of(pick: Pick) -> str:
    """The tool module (``image_e2_<group>``) holding the pick's recipe."""
    import importlib

    import image_e2

    r = recipe_of(pick)
    return next((n for n in image_e2.groups() if any(x is r for x in importlib.import_module(n).RECIPES)), "image_e2")


def boxes(pick: Pick) -> list[Rect]:
    """The boxes the pick's patch covers (as ``image_e2.fingerprints`` crops them)."""
    import image_e2

    r = recipe_of(pick)
    area = getattr(r, "area", None)
    return area.boxes() if area is not None and hasattr(area, "boxes") else [image_e2._region_rect(r)]


def _stem(region: str) -> str:
    return "Pick_" + re.sub(r"[^A-Za-z0-9]+", "_", region).strip("_")


def pieces(picks: dict[str, tuple[Pick, ...]] | None = None) -> list[dict]:
    """Every patch the picks (default ``PICKS``) make, without rendering: ``{"file", "target", "action", "area":
    [x, y, w, h], "id" (the card), "text", "pick"}``, in card order."""
    out = []
    for card, picks in (PICKS if picks is None else picks).items():
        for p in picks:
            bs = boxes(p)
            stem = _stem(p.region) + (f"_r{p.recipe}" if p.recipe else "")
            for i, b in enumerate(bs):
                out.append({"file": f"{stem}.png" if len(bs) == 1 else f"{stem}_{i}.png",
                            "target": p.region.split("@")[0], "action": "EditImage",
                            "area": [b[0], b[1], b[2] - b[0], b[3] - b[1]], "id": card, "text": p.text, "pick": p})
    return out


def english(region: str) -> str:
    """The English words of a game-font area (what ``image_candidates`` looks for in the art): the lists of
    tools/image_areas_e.py."""
    import image_areas_e as ae

    en = ae.NOTHING_FITS.get(region) or ae.UNUSABLE.get(region)
    if not en:
        raise TextureError(f"pick {region}: no English words for its game-font area in image_areas_e")
    return en


# --- rendering -----------------------------------------------------------------------------------------------------


def problem(pick: Pick) -> str:
    """Why the pick cannot ship, from its recipe alone (no rendering; "" when it can): no such recipe or option, the
    option now reads another text, keeps the English, was replaced, or is not drawn on a clean base. The review tool
    keeps such picks out of the table (``sdvet.review.images.sync_picks``); the build raises on them."""
    import image_e2

    try:
        r = recipe_of(pick)
    except TextureError as e:
        return str(e).removeprefix(f"pick {pick.region}: ")
    if isinstance(r, image_e2.Auto):
        if pick.option >= len(r.texts) or r.texts[pick.option] != pick.text:
            return f"no game-font render {pick.option} reading {pick.text!r}"
        return ""
    if not r.clean:
        return "its recipe has no clean base (packed areas draw on one)"
    if pick.option >= len(r.options):
        return f"the recipe has no option {pick.option}"
    opt = r.options[pick.option]
    if opt.text != pick.text:
        return f"option {pick.option} now reads {opt.text!r}, not {pick.text!r}"
    if image_e2.kept(opt.text):
        return "the option keeps the English (nothing to ship)"
    if opt.superseded:
        return f"the option was replaced ({opt.superseded}); pick again"
    return ""


def render(content: it.Content, pick: Pick, cut: it.Cutter | None = None):
    """The whole sheet with the picked option drawn on its clean base (raises ``TextureError`` on a ``problem`` or a
    render that errors or draws nothing)."""
    import image_e2

    if why := problem(pick):
        raise TextureError(f"pick {pick.region}: {why}")
    r = recipe_of(pick)
    if isinstance(r, image_e2.Auto):  # set in the game font on base_image, the clean sheet
        results = image_e2.render_auto(content, r, {"en": english(r.region)})
        res = results[pick.option] if pick.option < len(results) else None
    else:
        first = next((o.text for o in r.options if not o.superseded), r.options[0].text)
        res = image_e2.render_option(cut or it.Cutter(content), r, r.options[pick.option], first)
    if res is None:
        raise TextureError(f"pick {pick.region}: the recipe has no option {pick.option}")
    if res.label != pick.text:
        raise TextureError(f"pick {pick.region}: option {pick.option} now reads {res.label!r}, not {pick.text!r}")
    if res.error or res.blank:
        raise TextureError(f"pick {pick.region}: {res.error or 'blank render (no letters drawn)'}")
    return res.image


def write_picks(content: Path, out: Path, picks: dict[str, tuple[Pick, ...]] | None = None) -> list[dict]:
    """Render every pick (default ``PICKS``) into ``out`` and return its textures.json entries (one PNG per box)."""
    c = it.Content(content)
    cut = it.Cutter(c)
    entries = []
    sheets: dict[Pick, object] = {}
    for p in pieces(picks):
        pick = p["pick"]
        if pick not in sheets:
            sheets[pick] = render(c, pick, cut)
        x, y, w, h = p["area"]
        img = sheets[pick].crop((x, y, x + w, y + h))
        img.save(out / p["file"])
        print(f"wrote {out / p['file']} {img.size} (pick {p['id']})")
        entries.append({"file": p["file"], "target": p["target"], "action": "EditImage", "area": p["area"],
                        "size": list(img.size)})
    return entries
