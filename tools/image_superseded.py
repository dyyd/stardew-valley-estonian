"""Image cards whose earlier renders are superseded (owner, Images tab): the owner asked to start these cards again
from a new clean base, so the renders made before it are hidden. Nothing is deleted (a prune tool removes the
files).

``SUPERSEDED``: card id (the inventory id of the card's first region) -> why. ``SUPERSEDED_PAGES``: the review
pages whose renders of those cards are hidden; the new clean base (page ``clean``) and the new alternatives (page
``E2``) stay.

Read without importing (literal dicts) by the Images tab (``sdvet.review.images``); ``tools/image_candidates.py E``
leaves these cards off the phase E page.
"""

from __future__ import annotations

SUPERSEDED_PAGES = ("E", "D", "C", "B", "phase-a")

SUPERSEDED = {
    "LooseSprites/ControllerMaps@680,156,161,97": "restarted (owner, 2026-12-08): new clean base, new alternatives",
    "LooseSprites/CraneGame@195,127,37,15": "restarted (owner, 2026-12-08): new clean base, new alternatives",
    "LooseSprites/CraneGame@253,127,20,12": "restarted (owner, 2026-12-08): new clean base, new alternatives",
    "LooseSprites/Cursors@363,87,58,23": "restarted (owner, 2026-12-08): new clean base, new alternatives",
    "LooseSprites/JojaCDForm@152,117,159,25": "restarted (owner, 2026-12-08): new clean base, new alternatives",
    "LooseSprites/JojaCDForm@5,6,302,44": "restarted (owner, 2026-12-08): new clean base, new alternatives",
    "LooseSprites/JunimoNote@519,288,60,15": "restarted (owner, 2026-12-08): new clean base, new alternatives",
    "LooseSprites/Movies@331,322,28,12": "restarted (owner, 2026-12-08): new clean base, new alternatives",
}


def superseded(region_ids) -> str:
    """Why the card with these regions is superseded ("" when it is not)."""
    return next((SUPERSEDED[r] for r in region_ids if r in SUPERSEDED), "")
