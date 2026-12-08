"""Clean bases (tools/image_clean.py) for the image areas the pack already ships (issue #81).

These areas were made before the clean-base step: each shipped recipe cleared its own English letters. Here every
region of them gets a clean base, and the shipped recipes draw on it (``TextArea.on_clean`` / ``DrawnArea.on_clean``
in tools/image_areas*.py, ``make_textures.make_title_buttons`` and ``make_textures.variant_patch``), so every
packaged area is rebuilt from clean base plus recipe and gives the pixels the pack shipped before.

Owner rule for clean bases: only letter strokes and their shadows go; decorations (birds, flowers, stars, drips,
dots, the Joja wordmark) stay. Operations:

- ``Cleared(area)``: the English letters of a shipped text area removed exactly as that area removed them before
  (``image_text.clear``: its row background, or only its ink colours), in copy ``copy`` of the area; decorations
  the area keeps or moves (``TextArea.moves``) stay where the English art has them. The text step moves them.
- ``TitleCleared(button, hover)``: a title-screen label removed as ``make_textures`` removed it (``Slot.clear``,
  with the Back button's blank from its donor variant).
- ``Vote`` + ``Inpaint`` (tools/image_clean.py) for the areas whose shipped image does not depend on the base: the
  drawn letters (``DrawnArea``: the health T, the railroad T, the desert festival sign) and the copies of an
  official variant's art (``VARIANT_PATCHES``: intro sign, skip button, mail marker). The clean base is then the
  art the variants agree on under the letters, for a later text.

``uncertain`` marks the bases the owner should look at closely ("Needs a closer look" on the clean page): the
clear touched pixels that every official variant draws the same (art, not letters, unless every language happens
to put a letter there), the asset has a single official variant (letters told from art by colour only), or the
base had to guess pixels.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from image_clean import Clean, Fill, Hole, Inpaint, Tile, Vote, Work, pixels_of

CURSORS = "LooseSprites/Cursors"
BILLBOARD = "LooseSprites/Billboard"
CONTROLLER = "LooseSprites/ControllerMaps"
TITLE = "Minigames/TitleButtons"

_AREAS: dict = {}
_CUTS: dict = {}
_TITLES: dict = {}


def shipped_area(area_id: str):
    """The text area of tools/image_areas*.py with this id."""
    if not _AREAS:
        import image_areas
        _AREAS.update({a.id: a for a in image_areas.AREAS})
    return _AREAS[area_id]


def _cutter(w: Work):
    import image_text
    key = str(w.content.root)
    if key not in _CUTS:
        _CUTS[key] = image_text.Cutter(w.content)
    return _CUTS[key]


def _title(w: Work):
    import make_textures
    key = str(w.content.root)
    if key not in _TITLES:
        _TITLES[key] = make_textures.TitleSource(make_textures.load_title_variants(w.content.root))
    return _TITLES[key]


def _apply_image(w: Work, img, box) -> None:
    """Every pixel of ``box`` where ``img`` differs from the work image is set from it."""
    px = img.load()
    for p in pixels_of(box):
        if px[p] != w.px[p]:
            w.set(p, px[p])


@dataclass
class Cleared:
    """The English letters of the shipped text area ``area`` (its copy ``copy``) removed the way it removes them."""
    area: str
    copy: int = 0

    def apply(self, w: Work) -> None:
        import image_text
        a = shipped_area(self.area)
        dx, dy = [(0, 0), *a.copies][self.copy]
        img = w.img.copy()
        image_text.clear(_cutter(w), replace(a, on_clean=False), img, dx, dy)
        en = w.en.load()
        ipx = img.load()
        for (rx0, ry0, rx1, ry1), _mx, _my in a.moves:  # decorations stay where they are
            for x, y in pixels_of((rx0, ry0, rx1, ry1)):
                if en[x, y][3]:
                    ipx[x + dx, y + dy] = w.px[x + dx, y + dy]
        x0, y0, x1, y1 = a.box
        _apply_image(w, img, (x0 + dx, y0 + dy, x1 + dx, y1 + dy))


@dataclass
class TitleCleared:
    """A title-screen label removed as make_textures removes it: ``button`` 0-3, "back" or "dev"."""
    button: object
    hover: bool

    def apply(self, w: Work) -> None:
        import make_textures as mt
        src = _title(w)
        slot, rect = src.slots[(self.button, self.hover)]
        blank = None
        if self.button in mt.BLANK_DONOR:
            donor, r0, r1 = mt.BLANK_DONOR[self.button]
            blank = slot.blank_from(src.variants[donor], rect, (r0, r1))
        img = w.img.copy()
        slot.clear(img, rect, blank)
        _apply_image(w, img, rect)


@dataclass
class VariantVote:
    """``Vote`` over the area of an official-variant copy (make_textures.VARIANT_PATCHES, by file name)."""
    file: str

    def apply(self, w: Work) -> None:
        import make_textures as mt
        name, asset, variant, window = next(v for v in mt.VARIANT_PATCHES if v[0] == self.file)
        Vote(mt.variant_area(w.content.root, asset, variant, window)).apply(w)


def _cleared(region: str, *areas: str | tuple[str, int], **kw) -> Clean:
    ops = [Cleared(a) if isinstance(a, str) else Cleared(*a) for a in areas]
    return Clean(region, ops, note="letters removed as the shipped recipe removed them", **kw)


def _voted(region: str, box, **kw) -> Clean:
    return Clean(region, [Vote(box), Inpaint(box)], note="art under the letters from the official variants", **kw)


ONE_VARIANT = "Movies has one official variant (ru-RU): letters are told from the art by their colours only"
DRAWN = "the shipped letter is drawn over the whole box, so this base only matters for a later text"
COPY = "the shipped image is the official variant's art copied whole, so this base only matters for a later text"


def _seasons(fmt: str, area_fmt: str, seasons=("spring", "summer", "fall", "winter"), **kw) -> list[Clean]:
    return [_cleared(fmt.format(s), area_fmt.format(s), **kw) for s in seasons]


LEFTOVERS = ("owner review 2026-12-08: the earlier base kept pixels of the letters (leftovers, not background); "
             "they are removed")

# TICKETS -> PILETID: the shipped recipe clears the pixels where the variants disagree, so outline pixels that
# every variant's letters happen to cover stayed on the plate (dark dots and one yellow one). The plate is one
# purple in every variant around its own word: those pixels become plate too.
TIX_PLATE, TIX_YELLOW = (89, 46, 145, 255), (255, 180, 24, 255)
TIX_OUTLINE = {"winter": (37, 16, 23, 255)}  # the other seasons: (49, 10, 17)


def _tickets(region: str, season: str) -> Clean:
    box = (194, 998, 254, 1010)
    c = _cleared(region, f"sign-cinema-tickets-{season}", revised=LEFTOVERS)
    c.ops += [Hole(box, (TIX_OUTLINE.get(season, (49, 10, 17, 255)), TIX_YELLOW)), Fill(box, TIX_PLATE, holes_only=True)]
    return c


# Intro road sign: the vote of the variants kept most of STARDEW VALLEY (most languages write it) and bits of the
# digits. Every letter is the pale sign colour on the green plate: the words left of the arrow (rows 183-199) and
# the distance (rows 205-213) become plate. The bottom rows of the plate are a dither (every 4th pixel darker in
# rows 210-213), continued under the digits from 4 px away; the arrow and the frame stay.
INTRO_PALE = (234, 255, 224, 255)
INTRO_GREEN = (31, 128, 0, 255)
INTRO_SIGN = [
    Hole((51, 183, 93, 200), (INTRO_PALE,)),
    Hole((51, 204, 109, 214), (INTRO_PALE,)),
    Tile((51, 204, 109, 214), 4, 0),
    Tile((51, 204, 109, 214), -4, 0),
    Fill((51, 183, 109, 214), INTRO_GREEN, holes_only=True),
]

RECIPES: list[Clean] = [
    # Billboard: calendar weekday tiles and the help-wanted header
    _cleared("LooseSprites/Billboard@45,233,17,13", "calendar-weekdays-0"),
    _cleared("LooseSprites/Billboard@77,234,17,12", "calendar-weekdays-1"),
    _cleared("LooseSprites/Billboard@107,233,20,13", "calendar-weekdays-2"),
    _cleared("LooseSprites/Billboard@141,234,15,12", "calendar-weekdays-3"),
    _cleared("LooseSprites/Billboard@173,234,16,12", "calendar-weekdays-4"),
    _cleared("LooseSprites/Billboard@203,234,21,11", "calendar-weekdays-5"),
    _cleared("LooseSprites/Billboard@233,234,24,12", "calendar-weekdays-6"),
    _cleared("LooseSprites/Billboard@82,31,173,27", "help-wanted"),
    # ControllerMaps: the day-1 hint panels, once per controller (the copies 288 px apart)
    *[_cleared(f"LooseSprites/ControllerMaps@512,{8 + 288 * k},75,124", ("gamepad-hint-a-move", k),
               ("gamepad-hint-a-check", k)) for k in range(4)],
    *[_cleared(f"LooseSprites/ControllerMaps@597,{288 * k},124,144", ("gamepad-hint-b-tool", k),
               ("gamepad-hint-b-menu", k)) for k in range(4)],
    # Cursors
    _voted("LooseSprites/Cursors@0,438,10,10", (0, 438, 10, 448), uncertain=DRAWN),
    _voted("LooseSprites/Cursors@17,412,14,14", (17, 412, 31, 426), uncertain=DRAWN),
    _voted("LooseSprites/Cursors@271,410,6,7", (271, 410, 277, 417), uncertain=DRAWN),
    _cleared("LooseSprites/Cursors@27,1368,61,21", "success-banner"),
    Clean("LooseSprites/Cursors@141,438,20,11", [VariantVote("CursorsMailNew.png"), Inpaint()],
          note="art under the letters from the official variants", uncertain=COPY),
    _cleared("LooseSprites/Cursors@187,437,65,20", "season-names-spring", "season-names-summer",
             "season-names-fall", "season-names-winter"),
    Clean("LooseSprites/Cursors@207,408,18,11", [VariantVote("CursorsSkip.png"), Inpaint()],
          note="art under the letters from the official variants", uncertain=COPY),
    _cleared("LooseSprites/Cursors@276,4,35,100", "day1-hint-a-move", "day1-hint-a-run", "day1-hint-a-check"),
    _cleared("LooseSprites/Cursors@296,430,18,7", "options-set"),
    _cleared("LooseSprites/Cursors@316,2,43,64", "day1-hint-b-tool", "day1-hint-b-menu"),
    _cleared("LooseSprites/Cursors@318,411,45,7", "journal-new", "journal-done"),
    # JojaCDForm: the Minecarts line (its dotted leader is redrawn by the recipe)
    _cleared("LooseSprites/JojaCDForm@172,54,66,23", "joja-form-minecarts"),
    # Movies posters
    _cleared("LooseSprites/Movies@17,514,88,54", "poster-zuzu", uncertain=ONE_VARIANT),
    _cleared("LooseSprites/Movies@17,640,88,50", "poster-coldstar", uncertain=ONE_VARIANT),
    # Maps
    # the sign's letters are the only thing on this part of the transparent sheet: the vote kept pixels of zh-CN's
    # characters (the only variant), so the base is the box made transparent (owner review 2026-12-08)
    Clean("Maps/desert_festival_tilesheet_text@4,2,39,11", [Fill((4, 1, 43, 12), (0, 0, 0, 0))],
          note="the letters sit alone on the transparent sheet", uncertain=DRAWN, revised=LEFTOVERS),
    *[_voted(f"Maps/{s}_outdoorsTileSheet@176,288,16,{31 if s == 'winter' else 30}", (187, 294, 190, 298),
             uncertain=DRAWN) for s in ("spring", "summer", "fall", "winter")],
    *_seasons("Maps/{}_town@94,1055,85,17", "sign-cinema-movies-{}"),
    *[_tickets(r, s) for r, s in (("Maps/spring_town@194,997,60,35", "spring"),
                                   ("Maps/summer_town@194,997,60,35", "summer"),
                                   ("Maps/fall_town@194,997,60,35", "fall"),
                                   ("Maps/winter_town@194,996,60,41", "winter"))],
    _cleared("Maps/spring_town@258,8,29,12", "sign-sewer-spring"),
    _cleared("Maps/summer_town@258,8,29,12", "sign-sewer-summer"),
    _cleared("Maps/fall_town@258,8,29,15", "sign-sewer-fall"),
    # Intro road sign
    Clean("Minigames/Intro@53,181,54,35", INTRO_SIGN,
          note="every letter of the sign removed; the plate's dither rows continued under the digits",
          uncertain=COPY, revised=LEFTOVERS),
    # TitleButtons: New/Load/Co-op/Exit (normal and hover), Back, and the splash's "Developed by"
    *[Clean(region, [TitleCleared(button, hover)], note="label removed as make_textures removes it")
      for region, button, hover in (
          ("Minigames/TitleButtons@7,197,58,42", 0, False), ("Minigames/TitleButtons@81,195,59,44", 1, False),
          ("Minigames/TitleButtons@154,196,60,34", 2, False), ("Minigames/TitleButtons@227,197,59,42", 3, False),
          ("Minigames/TitleButtons@7,253,57,44", 0, True), ("Minigames/TitleButtons@79,253,64,44", 1, True),
          ("Minigames/TitleButtons@154,253,63,35", 2, True), ("Minigames/TitleButtons@228,253,58,44", 3, True),
          ("Minigames/TitleButtons@303,258,43,16", "back", False),
          ("Minigames/TitleButtons@303,286,43,15", "back", True),
          ("Minigames/TitleButtons@183,316,90,44", "dev", False),
          ("Minigames/TitleButtons@294,315,90,46", "dev", True))],
]

# Bases the owner should look at closely besides the ones above, from ``python tools/image_clean_inpack.py``
# (the audit below): region -> why. Filled in from the audit's output.
AUDIT: dict[str, str] = {
    'LooseSprites/Cursors@0,438,10,10': '2 px removed that every official variant draws the same (every language keeps the H, so the art under it is guessed)',
    'LooseSprites/Cursors@17,412,14,14': '26 px removed that every official variant draws the same (every language keeps the H, so the art under it is guessed)',
    'LooseSprites/Cursors@141,438,20,11': '6 px removed that every official variant draws the same',
    'LooseSprites/Cursors@207,408,18,11': '4 px removed that every official variant draws the same',
    'LooseSprites/JojaCDForm@172,54,66,23': "11 px removed that every official variant draws the same: the dotted leader after the word, which the recipe redraws to the Estonian word's length",
    'LooseSprites/Movies@17,514,88,54': '1100 px removed that every official variant draws the same (ru-RU keeps this poster as English draws it)',
    'LooseSprites/Movies@17,640,88,50': '194 px removed that every official variant draws the same (ru-RU keeps this poster as English draws it)',
    'Maps/desert_festival_tilesheet_text@4,2,39,11': 'the whole box is made transparent (the sign text is alone on a transparent sheet; zh-CN, the only variant, draws its own characters there)',
    'Maps/spring_outdoorsTileSheet@176,288,16,30': '1 px removed that every official variant draws the same',
    'Maps/summer_outdoorsTileSheet@176,288,16,30': '1 px removed that every official variant draws the same',
    'Maps/fall_outdoorsTileSheet@176,288,16,30': '1 px removed that every official variant draws the same',
    'Maps/winter_outdoorsTileSheet@176,288,16,31': '1 px removed that every official variant draws the same',
}

for _r in RECIPES:
    if _r.region in AUDIT:
        _r.uncertain = "; ".join(x for x in (_r.uncertain, AUDIT[_r.region]) if x)


def audit(content) -> dict[str, str]:
    """Regions whose clean base changed pixels that every official variant of the sheet draws the same (art, not
    letters), or guessed pixels: region -> why."""
    import image_clean
    out = {}
    for r in RECIPES:
        w = image_clean.clean(content, r)
        vs = [px for lg, px in w.variants(image_clean.ALL_LANGS) if lg != "en"]
        en = w.en.load()
        art = [p for p in w.changed if vs and all(v[p] == en[p] for v in vs)]
        why = []
        if art:
            why.append(f"{len(art)} px removed that every official variant draws the same (art or a shared letter?)")
        if w.guessed:
            why.append(f"{len(w.guessed)} px guessed from their neighbours")
        if why:
            out[r.region] = "; ".join(why)
    return out


if __name__ == "__main__":
    from image_text import Content

    from sdvet import paths
    for region, why in audit(Content(paths.game_content(None))).items():
        print(f"    {region!r}: {why!r},")
