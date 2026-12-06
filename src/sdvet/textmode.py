"""The two text modes the pack ships (issue #1), and the one character mapping both come from.

- **full**: real Estonian spelling and punctuation (š ž Š Ž „ “ ” … –). Drawn only with Font Smasher
  (``ichortower.FontSmasher``) and the pack's glyph bundle, which add these characters to the game fonts.
- **fallback**: what the vanilla fonts can draw: š→sh, ž→zh, Š→Sh, Ž→Zh, curly quotes→straight, …→...,
  dashes→-. Shipped when Font Smasher is not installed (or the build has no glyph bundle).

Both modes turn no-break and thin spaces into plain spaces, and characters outside the full set that the fonts can't
draw (« » ‘ ’ ‚ ‒ −) get their fallback replacement in the full mode too; the em dash — becomes the en dash – in the
full mode (Estonian uses – for dashes) and - in the fallback. In an event-script segment (``#q`` key)
a straight double quote would end the quoted text, so curly and unescaped straight double quotes become ' in both
modes (the English scripts quote with ' too; an escaped \\" is kept).

``build``, ``tools/font_audit.py``, ``tools/progress.py`` and the review tool all take the mapping from here.
"""

from __future__ import annotations

import re

FULL = "full"
FALLBACK = "fallback"
MODES = (FULL, FALLBACK)

# Characters only the full mode ships: the glyph bundle adds them to the game fonts.
FULL_CHARS = "šžŠŽ„“”…–"

# Every character a mode may have to replace, with its fallback spelling.
FALLBACK_MAP = {
    "š": "sh", "ž": "zh", "Š": "Sh", "Ž": "Zh",
    "„": '"', "“": '"', "”": '"', "«": '"', "»": '"',
    "‘": "'", "’": "'", "‚": "'",
    "…": "...",
    "–": "-", "—": "-", "‒": "-", "−": "-",  # en/em/figure dash, minus
    " ": " ", " ": " ", " ": " ", " ": " ",  # no-break / narrow no-break / thin / figure space
}
# The full mode keeps FULL_CHARS and replaces the rest like the fallback, except the em dash: Estonian writes
# dashes as the en dash (owner decision, issue #1), so — becomes – rather than -.
FULL_MAP = {c: r for c, r in FALLBACK_MAP.items() if c not in FULL_CHARS} | {"—": "–"}
# Characters that must never reach the fallback text.
FALLBACK_FORBIDDEN = frozenset(FALLBACK_MAP)
# Estonian-only characters: never in the English text, so a validator without the English assets can still tell
# that they leaked into a fallback or common patch.
ESTONIAN_ONLY = frozenset("šžŠŽ„")

_TABLES = {FULL: str.maketrans(FULL_MAP), FALLBACK: str.maketrans(FALLBACK_MAP)}
_SCRIPT_KEY = re.compile(r"#q\d+$")
_SCRIPT_QUOTES = re.compile(r'[„“”«»]|(?<!\\)"')


def normalise(text: str, key: str = "", mode: str = FULL) -> str:
    """The text as shipped in ``mode`` (``FULL`` or ``FALLBACK``); ``key`` is the row's DB key (``#q`` = event
    script segment)."""
    if _SCRIPT_KEY.search(key):
        text = _SCRIPT_QUOTES.sub("'", text)
    return text.translate(_TABLES[mode])


def fallback(text: str) -> str:
    """The fallback spelling of a full-mode text (``normalise(t, key, FALLBACK) == fallback(normalise(t, key))``)."""
    return text.translate(_TABLES[FALLBACK])


def allowed_chars(full_mode: bool) -> set[str]:
    """Characters the pack can draw beyond the vanilla fonts: the full-mode glyphs when the glyph bundle is shipped,
    none otherwise. Font checks add these to each font's character set."""
    return set(FULL_CHARS) if full_mode else set()
