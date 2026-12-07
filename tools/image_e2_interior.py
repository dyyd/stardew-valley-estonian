"""Phase E step 2 text recipes (tools/image_e2.py) for the interior sheets: townInterior, coopTiles, samshowtiles,
springobjects."""

from __future__ import annotations

from image_e2 import Alphabet, Option, Recipe
from image_text import Src, TextArea

TOWN_INTERIOR = "Maps/townInterior"

# --- the shop's three aisle boards FISH / MILK / MEAT: 3x5 capitals 1 px apart, one ink per board --------------
FISH_INK, MILK_INK, MEAT_INK = (89, 124, 220, 255), (31, 131, 139, 255), (155, 37, 26, 255)
FISH_LIT = (159, 208, 249, 255)  # FISH's lighter pixels


def board(word: str, box, base: int, inks, lang: str = "en") -> Src:
    return Src(TOWN_INTERIOR, lang, box, word, base, plain=True, inks=tuple(inks))


BOARDS = [board("FISH", (196, 950, 222, 955), 954, (FISH_INK, FISH_LIT)),
          board("MILK", (196, 966, 222, 971), 970, (MILK_INK,)),
          board("MEAT", (196, 982, 222, 987), 986, (MEAT_INK,)),
          board("POISSON", (194, 950, 224, 955), 954, (FISH_INK, FISH_LIT), "fr-FR")]


def board_alphabet(ink) -> Alphabet:
    return Alphabet(BOARDS, swap={c: ink for c in (FISH_INK, FISH_LIT, MILK_INK, MEAT_INK) if c != ink})


def board_recipe(region: str, box, base: int, ink, texts: list[str]) -> Recipe:
    area = TextArea("e2-" + texts[0].lower(), TOWN_INTERIOR, box, base, texts[0], board_alphabet(ink), spacing=1,
                    context=(box[0] - 6, box[1] - 5, box[2] + 6, box[3] + 5))
    return Recipe(region, area, [Option(t) for t in texts])


RECIPES = [
    board_recipe("Maps/townInterior@192,946,32,12", (198, 950, 219, 955), 954, FISH_INK, ["KALA"]),
    board_recipe("Maps/townInterior@193,962,31,12", (198, 966, 220, 971), 970, MILK_INK, ["PIIM"]),
    board_recipe("Maps/townInterior@194,978,29,12", (198, 982, 220, 987), 986, MEAT_INK, ["LIHA"]),
]
