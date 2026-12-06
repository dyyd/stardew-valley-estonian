"""Batch files exchanged with the LLM engine (Claude child tasks).

The pipeline writes ``NNNN.json`` with masked rows; the child writes ``NNNN.out.json`` with
``{"batch", "rows": [{"id", "et", "note"}]}``. Nothing is imported until it validates.
"""

from __future__ import annotations

import re

from .mask import Token, check, mask

_PH = re.compile(r'<x id="(\d+)"/>')


def may_stay_identical(en: str) -> bool:
    """Names and labels ("Gunther", "Pelican Town", "Sombrero"): at most 3 words, each starting with an
    uppercase letter or a non-letter (placeholders excluded). Such a line may be left as it is."""
    words = _PH.sub(" ", en).split()
    return len(words) <= 3 and all(w[0].isupper() or not w[0].isalpha() for w in words)


def codes_of(masked: str, tokens: list[Token]) -> dict[str, str]:
    """{"1": "@", ...}: what each placeholder of a masked line stands for (only ids that occur)."""
    wanted = {int(i) for i in _PH.findall(masked)}
    return {str(t.id): t.text for t in tokens if t.id in wanted}


def _tokens_for(row: dict) -> list[Token]:
    """Tokens of a batch row. The row's ``codes`` are re-masked to recover each one's real kind
    (insert vs structural); a row without codes treats every placeholder as an insert, so
    case endings glued to any of them are flagged."""
    codes = row.get("codes") or {}
    ids = sorted({int(i) for i in _PH.findall(row["en"])})
    tokens = []
    for i in ids:
        found = mask(codes[str(i)])[1] if str(i) in codes else []
        kind = found[0].kind if len(found) == 1 and found[0].text == codes[str(i)] else "insert"
        tokens.append(Token(i, codes.get(str(i), ""), kind))
    return tokens


def validate(batch: dict, out: dict, tokens: dict[int, list[Token]] | None = None) -> dict[int, list[str]]:
    """Problems per batch row id ([] = clean). `tokens` (row id -> mask() tokens of the English line)
    overrides the kinds recovered from the batch's own ``codes``."""
    results: dict[int, object] = {}
    duplicated: set[int] = set()
    for r in out.get("rows", []):
        rid = int(r["id"])
        if rid in results:
            duplicated.add(rid)
        results[rid] = r.get("et")
    report: dict[int, list[str]] = {}
    for row in batch["rows"]:
        rid = int(row["id"])
        et = results.get(rid)
        if et is None or (isinstance(et, str) and not et.strip()):
            report[rid] = ["no_output"]
            continue
        if not isinstance(et, str):
            report[rid] = ["bad_output"]
            continue
        problems = check(et, (tokens or {}).get(rid) or _tokens_for(row))
        if out.get("batch") != batch["batch"]:
            problems.append("batch_mismatch")
        if rid in duplicated:
            problems.append("duplicate_output")
        if et.strip() == row["en"].strip() and not may_stay_identical(row["en"]):
            problems.append("untranslated")
        report[rid] = problems
    return report
