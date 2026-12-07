"""Clean-base recipes (tools/image_clean.py) for the Joja signs and shop signs of the seasonal town map sheets (JojaMart, Joja Cola, Joja posters, CLOSED, ICE).

The four seasonal sheets draw the same art at the same place, only in other colours (snow, tint), so every recipe is
shared and takes its colours as pixels of the sheet's own English image."""

from __future__ import annotations

from image_clean import Clean, Cols, Copy, Fill, Hole, Inpaint, Keep, Line, Pixels, Rows, Tile, Vote, seasonal  # noqa: F401

SEASONS = ("spring", "summer", "fall", "winter")
# the variants that write the slogan in the English letter colour (ko-KR uses a darker one)
SLOGAN_LANGS = ("en", "fr-FR", "es-ES", "pt-BR", "it-IT", "tr-TR", "hu-HU", "ru-RU", "zh-CN", "ja-JP")


def mart(dx: int) -> list:
    """The JojaMart front (the open mart at x 53, the closed one 320 px to the right): the name plate (letters on a
    flat plate, the snowflake logo at its right end stays) and the slogan written on the flat wall above the door
    (its letters are one light blue; the wall under them comes from the variants whose slogan leaves the pixel
    free, the rest is wall colour)."""
    return [Fill((68 + dx, 910, 124 + dx, 920), (68 + dx, 910)),
            Vote((54 + dx, 927, 139 + dx, 940), inks=((58 + dx, 930),), only_ink=True, langs=SLOGAN_LANGS),
            Fill((54 + dx, 927, 139 + dx, 940), (56 + dx, 928), holes_only=True)]


def terminated(asset: str) -> list:
    """The closed JojaMart: as the mart, plus the red notice pinned over the slogan: a flat red paper (its pins
    and shadow stay) with black letters."""
    return mart(320) + [Hole((395, 926, 437, 937), colours=((0, 0, 0, 255),)),
                        Fill((395, 926, 437, 937), (412, 927), holes_only=True)]


def cola(asset: str) -> list:
    """The Joja Cola billboard: every word is on the flat blue panel; the bar logo (top right) and the can stay."""
    return [Fill((258, 917, 302, 929), (260, 928)), Fill((258, 929, 299, 958), (260, 928))]


def join_us(asset: str) -> list:
    """The "Join us" sandwich board: purple letters on a flat white paper (its grey corner pins and the white
    highlight at the top stay)."""
    return [Fill((118, 974, 141, 984), (118, 978))]


def closed(asset: str) -> list:
    """The CLOSED sandwich board: red letters on a flat white paper; its bottom corners are shaded pink in every
    variant (the C and D of English touch that shading)."""
    pink = (211, 179, 192, 255)
    return [Fill((437, 974, 462, 983), (439, 974)), Fill((439, 983, 460, 984), (439, 974)),
            Pixels({(437, 983): pink, (438, 983): pink, (460, 983): pink, (461, 983): pink,
                    (438, 984): pink, (460, 984): pink})]


def regions(rects: dict[str, str]) -> list[str]:
    return [f"Maps/{s}_town@{rects.get(s, rects['*'])}" for s in SEASONS]


RECIPES: list[Clean] = [
    *seasonal(regions({"spring": "53,900,92,49", "fall": "53,906,88,34", "*": "53,906,88,43"}), lambda a: mart(0)),
    *seasonal(regions({"*": "373,906,88,34"}), terminated),
    *seasonal(regions({"*": "259,917,58,41"}), cola),
    *seasonal(regions({"spring": "113,957,31,35", "summer": "113,957,31,35", "*": "113,956,31,36"}), join_us),
    *seasonal(regions({"*": "432,968,31,24"}), closed),
    # the ICE sign of the ice cream stand: orange-red letters on a flat brown plank whose top row is a darker
    # shading line (the letter tops are drawn over it); the variants show both
    Clean("Maps/summer_town@438,629,25,8", [Vote((437, 629, 462, 637), inks=((440, 630), (448, 630)))]),
]
