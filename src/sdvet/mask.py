"""Mask Stardew Valley text codes as XML placeholders before machine translation.

TartuNLP (and LLMs) keep self-closing XML tags like ``<x id="1"/>`` intact and
move them to where the Estonian sentence needs them; bare codes such as
``%place`` get translated ("%kohast") and ``⟨1⟩`` loses its brackets.

Tokens come in two kinds:
- runtime inserts (``@``, ``%noun``, ``{0}``, ``[...]``): the game pastes a word
  in at runtime, so Estonian must not glue a case ending onto them;
- structural codes (``$h``, ``#$b#``, ``^``, ``#``): control the dialogue box.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

# Order matters: longer/more specific patterns first.
_PATTERNS: list[tuple[str, str]] = [
    ("structural", r"#\$[a-z]#"),  # #$b# box break, #$e# end
    ("structural", r"%item\b.*?%%"),  # mail attachment: %item id (O)388 50 %%
    ("structural", r"\$(?:query|action|q|r|p|d|c) [^#]*"),  # dialogue commands with arguments, up to '#'
    ("structural", r"\$\{|\}\$"),  # inline gender switch ${guy^lady}$: words inside get translated
    ("structural", r"\[#\]"),  # mail title separator
    # 1.6 tokens: [LocalizedText ...], [ItemName ...]. The chat formats' [Error] and [Private] are visible labels
    # (Strings/UI Chat_*MessageFormat; the official translations translate them), so they stay text.
    ("insert", r"\[(?!(?:Error|Private)\])[A-Za-z][^\[\]]*\]"),
    ("structural", r"^\[\d+\](?=\S)"),  # SpriteText size tag glued to the start of a credits line: [3]Code:
    ("insert", r"\[\d+(?: \d+)*\]"),  # item gift reference in dialogue: [253]
    ("insert", r"\{\d+\}"),  # string.Format slots
    ("insert", r"\{[A-Za-z][^{}]*\}"),  # special-order tokens: {Crop:Text} {Monster:LocalizedName} {Greeting}
    # %-commands that insert no text: %revealtaste:Npc:item, %noturn, %fork (response branch)
    ("structural", r"%revealtaste(?::[^:#$%^|\s]+)*|%(?:noturn|fork)(?![a-z0-9])"),
    ("insert", r"%[a-z][a-z0-9]*"),  # %noun %adj %place %spouse %kid1 ... (%Abigail = narration, left alone)
    ("insert", r"@(?![A-Za-z])"),  # farmer name; "@ConcernedApe" (a handle) is literal text
    ("structural", r"\$(?:[a-z]|\d+)(?![A-Za-z0-9])"),  # portrait: $h $s $0 $12
    ("structural", r"\^"),  # gender split (dialogue) / line break (mail)
    ("structural", r"#"),  # dialogue segment separator
    ("structural", r"\|"),  # random variant separator
    ("structural", r"[<=~]"),  # SpriteText glyphs: heart, star, wave
    ("structural", r"\n"),
]
_TOKEN_RE = re.compile("|".join(f"(?P<g{i}>{p})" for i, (_, p) in enumerate(_PATTERNS)))
_PLACEHOLDER_RE = re.compile(r'<x id="(\d+)"/>')
# "{0}g" = an amount of gold: a lone unit letter after an insert is not a case ending ("{0}ga" still is).
_UNIT_RE = re.compile(r"g(?![^\W\d_])")


@dataclass(frozen=True)
class Token:
    id: int
    text: str
    kind: str  # "insert" | "structural"


def mask(text: str) -> tuple[str, list[Token]]:
    tokens: list[Token] = []

    def repl(m: re.Match[str]) -> str:
        kind = _PATTERNS[int(m.lastgroup[1:])][0]
        tok = Token(len(tokens) + 1, m.group(0), kind)
        tokens.append(tok)
        return f'<x id="{tok.id}"/>'

    return _TOKEN_RE.sub(repl, text), tokens


def unmask(translated: str, tokens: list[Token]) -> str:
    by_id = {t.id: t.text for t in tokens}
    return _PLACEHOLDER_RE.sub(lambda m: by_id.get(int(m.group(1)), m.group(0)), translated)


def check(translated: str, tokens: list[Token]) -> list[str]:
    """Return problems as 'kind:id' strings; empty list means the line is usable."""
    problems: list[str] = []
    known = {t.id: t for t in tokens}
    seen = Counter(int(i) for i in _PLACEHOLDER_RE.findall(translated))
    for tid in known:
        if seen[tid] == 0:
            problems.append(f"missing:{tid}")
        elif seen[tid] > 1:
            problems.append(f"duplicated:{tid}")
    problems += [f"unknown:{tid}" for tid in seen if tid not in known]
    for m in _PLACEHOLDER_RE.finditer(translated):
        tok = known.get(int(m.group(1)))
        after = translated[m.end():]
        if tok and tok.kind == "insert" and re.match(r"-?[^\W\d_]", after) and not _UNIT_RE.match(after):
            problems.append(f"inflected:{tok.id}")
    return problems
