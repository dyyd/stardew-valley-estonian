"""The owner's picks that ship: E2 renders (tools/image_e2*.py) the owner picked or approved in the Images tab.

A pick in the Images tab (``sdvet.review.images``) stores the fingerprint of every piece its card covers, but only a
recipe in git ships it. ``PICKS`` is that recipe for the E2 renders: per Images-tab card, every source area it covers
(the card's region and its copies on the other seasonal sheets or for the other controllers) with the E2 recipe of
that area and the option the owner picked. ``tools/make_textures.py`` renders each one on every packaging run, from
the clean base of its sheet (``image_e2.base_image``: the ``image_clean`` recipes, the same base the E2 page drew on)
plus the recipe, exactly as the E2 page does (``image_e2.render_option``; a game-font area: ``image_e2.render_auto``).
Nothing is copied from a page: a render that changes fails the fingerprint check like any other piece.

Pieces. Each box the option's patch covers (``TextArea.boxes()``: the area and its ``copies``; an ``Auto`` area: its
region) is one ``EditImage`` patch, ``Pick_<region>[_<n>].png``, keyed as ``image_e2.fingerprints`` keys the render,
so the fingerprints the pick stored are the approved ones of the packaged pieces.

A pick is identified by its option's position in the recipe (``Option``s are only ever appended, never reordered)
and its text, which is checked: an option edited in place stops the build instead of shipping other words. A
render that errors, draws nothing (``blank``), keeps the English, has been replaced (``superseded``) or is not drawn
on a clean base raises ``TextureError``.

Picks of an older page (B, E: ``image_candidates``) are not here: those renders have no E2 recipe that reproduces
their pixels, so the owner has to pick an E2 render of the card again.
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


# Images-tab card id -> its source areas. Picks of 2026-12-08 and 2026-12-09 whose E2 render the rebuild reproduces
# exactly (their stored fingerprints); cards with an open change request are left out.
PICKS: dict[str, tuple[Pick, ...]] = {
    'LooseSprites/ControllerMaps@17,10,477,269': (
        Pick('LooseSprites/ControllerMaps@17,10,477,269', 0, 'Päevik / Menüü / Vaheta / tööriista / Vaheta / tööriista / Keri / tööriistariba / Keri / tööriistariba / Meisterda / Liigu / Tühista/ / Menüü / Liiguta / kursorit / menüüs / Kasuta / tööriista / Vaata / Emotsioonid / Liigu / Liiguta kursorit / Keri / menüüd'),
        Pick('LooseSprites/ControllerMaps@21,298,479,269', 0, 'Vaheta / tööriista / Vaheta / tööriista / Päevik / Menüü / Keri / tööriistariba / Keri / tööriistariba / Meisterda / Tühista/ / Menüü / Liigu / Kasuta / tööriista / Vaata / Emotsioonid / Liiguta kursorit / Liigu / Keri / menüüd / Liiguta kursorit / menüüs'),
        Pick('LooseSprites/ControllerMaps@13,583,233,249', 0, 'Vaheta tööriista / Päevik / Keri / tööriistariba / Liigu / Liiguta / kursorit / menüüs'),
        Pick('LooseSprites/ControllerMaps@248,583,250,249', 0, 'Menüü / Vaheta tööriista / Keri / tööriistariba / Meisterda / Vaata / Loobu/Menüü / Kasuta / Kursor / Keri menüüd / Emotsioonid'),
        Pick('LooseSprites/ControllerMaps@21,874,481,269', 0, 'Vaheta / tööriista / Vaheta / tööriista / Päevik / Menüü / Keri / tööriistariba / Keri / tööriistariba / Meisterda / Vaata / Liigu / Kasuta / tööriista / Tühista/ / Menüü / Emotsioonid / Liiguta kursorit / Liigu / Keri / menüüd / Liiguta kursorit / menüüs'),
    ),
    'LooseSprites/ControllerMaps@680,156,161,97': (Pick('LooseSprites/ControllerMaps@680,156,161,97', 0, 'V / P'),),
    'LooseSprites/CraneGame@195,127,37,15': (Pick('LooseSprites/CraneGame@195,127,37,15', 1, 'MÜNDID'),),
    'LooseSprites/CraneGame@253,127,20,12': (Pick('LooseSprites/CraneGame@253,127,20,12', 0, 'AEG'),),
    'LooseSprites/Cursors@128,1367,127,14': (Pick('LooseSprites/Cursors@128,1367,127,14', 0, 'Pakk valmis!'),),
    'LooseSprites/Cursors@363,87,58,23': (Pick('LooseSprites/Cursors@363,87,58,23', 2, 'Uus tase'),),
    'LooseSprites/Cursors@576,1793,62,30': (Pick('LooseSprites/Cursors@576,1793,62,30', 1, 'ELUSALT / SA MIND / EI PÜÜA / SINU TEE / LÕPEB / SIIN, / KAUBOI'),),
    'LooseSprites/Cursors@610,1912,76,32': (Pick('LooseSprites/Cursors@610,1912,76,32', 5, 'VÕTAB!'),),
    'LooseSprites/Cursors@645,1331,46,67': (Pick('LooseSprites/Cursors@645,1331,46,67', 1, 'Vajuta: / riba üles / Lase lahti: / riba alla / Hoia riba / kala taga'),),
    'LooseSprites/JojaCDForm@152,117,159,25': (Pick('LooseSprites/JojaCDForm@152,117,159,25', 0, 'Koostanud:'),),
    'LooseSprites/JojaCDForm@172,87,80,15': (Pick('LooseSprites/JojaCDForm@172,87,80,15', 0, 'Kasvuhoone'),),
    'LooseSprites/JojaCDForm@23,116,122,24': (Pick('LooseSprites/JojaCDForm@23,116,122,24', 0, 'Kullapesu'),),
    'LooseSprites/JojaCDForm@23,56,54,16': (Pick('LooseSprites/JojaCDForm@23,56,54,16', 0, 'Buss'),),
    'LooseSprites/JojaCDForm@5,6,302,44': (Pick('LooseSprites/JojaCDForm@5,6,302,44', 1, 'Liitu. Õitse. / Kogukonna arendusprojektid / Pelikanilinn'),),
    'LooseSprites/JunimoNote@519,288,60,15': (Pick('LooseSprites/JunimoNote@519,288,60,15', 2, 'OSTA'),),
    'Maps/Festivals@181,65,39,14': (Pick('Maps/Festivals@181,65,39,14', 1, 'POOD'),),
    'Maps/Festivals@428,227,38,17': (Pick('Maps/Festivals@428,227,38,17', 2, 'TUGEVUS'),),
    'Maps/desert_festival_tilesheet@171,308,34,16': (Pick('Maps/desert_festival_tilesheet@171,308,34,16', 0, 'ÜLES POOLE / sarbah'),),
    'Maps/fall_town@113,956,31,36': (
        Pick('Maps/spring_town@113,957,31,35', 0, 'Liitu. / Õitse.'),
        Pick('Maps/summer_town@113,957,31,35', 0, 'Liitu. / Õitse.'),
        Pick('Maps/fall_town@113,956,31,36', 0, 'Liitu. / Õitse.'),
        Pick('Maps/winter_town@113,956,31,36', 0, 'Liitu. / Õitse.'),
    ),
    'Maps/fall_town@259,917,58,41': (
        Pick('Maps/spring_town@259,917,58,41', 0, 'LAE / ELU / TÄIS'),
        Pick('Maps/summer_town@259,917,58,41', 0, 'LAE / ELU / TÄIS'),
        Pick('Maps/fall_town@259,917,58,41', 0, 'LAE / ELU / TÄIS'),
        Pick('Maps/winter_town@259,917,58,41', 0, 'LAE / ELU / TÄIS'),
    ),
    'Maps/fall_town@373,906,88,34': (
        Pick('Maps/spring_town@373,906,88,34', 3, 'Elu on  parem.    Joja. / suletud'),
        Pick('Maps/summer_town@373,906,88,34', 3, 'Elu on  parem.    Joja. / suletud'),
        Pick('Maps/fall_town@373,906,88,34', 3, 'Elu on  parem.    Joja. / suletud'),
        Pick('Maps/winter_town@373,906,88,34', 3, 'Elu on  parem.    Joja. / suletud'),
    ),
    'Maps/fall_town@53,906,88,34': (
        Pick('Maps/spring_town@53,900,92,49', 0, 'Elu on parem. Joja.'),
        Pick('Maps/summer_town@53,906,88,43', 0, 'Elu on parem. Joja.'),
        Pick('Maps/fall_town@53,906,88,34', 0, 'Elu on parem. Joja.'),
        Pick('Maps/winter_town@53,906,88,43', 0, 'Elu on parem. Joja.'),
    ),
    'Maps/samshowtiles@16,157,78,29': (Pick('Maps/samshowtiles@16,157,78,29', 0, 'AUK'),),
    'Maps/springobjects@276,531,8,10': (Pick('Maps/springobjects@276,531,8,10', 0, 'P'),),
    'Maps/springobjects@294,121,5,5': (Pick('Maps/springobjects@294,121,5,5', 0, 'P'),),
    'Maps/summer_town@438,629,25,8': (Pick('Maps/summer_town@438,629,25,8', 0, 'JÄÄTIS'),),
    'Maps/townInterior@10,1010,86,23': (Pick('Maps/townInterior@10,1010,86,23', 4, 'VÄRSKE&ODAV'),),
    'Maps/townInterior@145,434,12,6': (Pick('Maps/townInterior@145,434,12,6', 0, 'NOHU'),),
    'Maps/townInterior@17,672,158,32': (Pick('Maps/townInterior@17,672,158,32', 1, 'MÄNGUD'),),
    'Maps/townInterior@192,946,32,12': (Pick('Maps/townInterior@192,946,32,12', 0, 'KALA'),),
    'Maps/townInterior@368,1042,48,13': (Pick('Maps/townInterior@368,1042,48,13', 3, 'Liitu. Õitse.'),),
    'Maps/townInterior@368,497,31,12': (Pick('Maps/townInterior@368,497,31,12', 0, 'MÜÜA'),),
    'Maps/townInterior@97,864,50,11': (Pick('Maps/townInterior@97,864,50,11', 0, 'TEATED'),),
    'Minigames/Xb1ProfileButton@0,187,74,116': (Pick('Minigames/Xb1ProfileButton@0,187,74,116', 0, 'VAHETA / PROFIILI / vaheta / profiili'),),
    'Minigames/jojacorps@267,609,191,36': (Pick('Minigames/jojacorps@267,609,191,36', 1, 'Naerata. / Sinuga on Ｊ'),),
    'Minigames/jojacorps@426,582,32,14': (Pick('Minigames/jojacorps@426,582,32,14', 0, 't'),),
    'Minigames/jojacorps@509,743,82,25': (Pick('Minigames/jojacorps@509,743,82,25', 5, 'koondatud'),),
    'Minigames/jojacorps@779,617,187,18': (Pick('Minigames/jojacorps@779,617,187,18', 1, 'Elu on parem. Ｊ'),),
}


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


def pieces() -> list[dict]:
    """Every patch the picks make, without rendering: ``{"file", "target", "action", "area": [x, y, w, h], "id"
    (the card), "text", "pick"}``, in ``PICKS`` order."""
    out = []
    for card, picks in PICKS.items():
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


def render(content: it.Content, pick: Pick, cut: it.Cutter | None = None):
    """The whole sheet with the picked option drawn on its clean base."""
    import image_e2

    r = recipe_of(pick)
    if isinstance(r, image_e2.Auto):  # set in the game font on base_image, the clean sheet
        results = image_e2.render_auto(content, r, {"en": english(r.region)})
        res = results[pick.option] if pick.option < len(results) else None
    else:
        if not r.clean:
            raise TextureError(f"pick {pick.region}: its recipe has no clean base (packed areas draw on one)")
        res = None
        if pick.option < len(r.options):
            first = next((o.text for o in r.options if not o.superseded), r.options[0].text)
            res = image_e2.render_option(cut or it.Cutter(content), r, r.options[pick.option], first)
    if res is None:
        raise TextureError(f"pick {pick.region}: the recipe has no option {pick.option}")
    if res.label != pick.text:
        raise TextureError(f"pick {pick.region}: option {pick.option} now reads {res.label!r}, not {pick.text!r}")
    if image_e2.kept(res.label):
        raise TextureError(f"pick {pick.region}: the option keeps the English (nothing to ship)")
    if res.error or res.blank:
        raise TextureError(f"pick {pick.region}: {res.error or 'blank render (no letters drawn)'}")
    if res.superseded:
        raise TextureError(f"pick {pick.region}: the option was replaced ({res.superseded}); pick again")
    return res.image


def write_picks(content: Path, out: Path) -> list[dict]:
    """Render every pick into ``out`` and return its textures.json entries (one PNG per box)."""
    c = it.Content(content)
    cut = it.Cutter(c)
    entries = []
    sheets: dict[Pick, object] = {}
    for p in pieces():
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
