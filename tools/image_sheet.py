"""Comparison sheet for the owner: English and German crops of every image text area, the official wordings
and the proposed Estonian text, grouped by phase.

Usage (from the repo root):
    uv run python tools/image_sheet.py [--images ~/sdvet/work/images] [--out ~/sdvet/work/export/images]

Reads ``inventory.json`` (written by ``tools/image_inventory.py``) and ``transcriptions.json`` from ``--images``
(both outside git: they hold game text). ``transcriptions.json`` maps a region id to
``{"kind": "text"|"decorative"|"brand"|"keep"|"done", "phase": "A"|"B"|"C"|"D", "what", "en", "de", "pt", "fr",
"es", "et", "fit": "fits"|"tight"|"owner", "alternatives": [...] | null, "note"}``.

Regions with identical entries (the same sign on the four seasonal tilesheets, the same panel for each
controller) share one row. ``fit: owner`` rows are marked "needs owner choice" and list the alternatives; the
owner decides those. Letter counts use the fallback spelling (š -> sh, … -> ...), like the UI length limits.
Writes ``index.html`` and copies the crops it shows to ``crops/``.
"""

from __future__ import annotations

import argparse
import html
import json
import shutil
from pathlib import Path

DEFAULT_IMAGES = Path("~/sdvet/work/images").expanduser()
DEFAULT_OUT = Path("~/sdvet/work/export/images").expanduser()

PHASES = {
    "A": "Phase A: weekdays, NEW!, season names, Help Wanted, day-1 hints and other short UI",
    "B": "Phase B: bundle notes and the Joja form",
    "C": "Phase C: map and tilesheet signs (#27)",
    "D": "Phase D: everything else",
}
LATIN = ("de", "pt", "fr", "es")
FALLBACK = {"š": "sh", "ž": "zh", "Š": "Sh", "Ž": "Zh", "…": "...", "„": '"', "“": '"', "”": '"', "–": "-"}
SKIP_KINDS = ("decorative", "brand", "keep", "done")
OFFICIAL = ("de-DE", "pt-BR", "fr-FR", "es-ES", "it-IT", "international", "ru-RU", "tr-TR", "hu-HU", "ja-JP", "zh-CN",
            "ko-KR")  # which variant's crop the sheet shows next to English


def letters(text: str | None) -> int:
    """Visible characters in the fallback spelling, spaces excluded."""
    if not text:
        return 0
    return sum(len(FALLBACK.get(c, c)) for c in text if not c.isspace())


def fit_numbers(e: dict) -> dict:
    latin = [letters(e.get(k)) for k in LATIN if e.get(k) and e.get(k) != "—"]
    return {"en": letters(e.get("en")), "latin_max": max(latin, default=0), "et": letters(e.get("et"))}


def auto_fit(e: dict) -> str:
    """"fits" when the Estonian has no more letters than English or the longest official Latin wording
    (those are drawn in the same space), "longer" otherwise."""
    n = fit_numbers(e)
    return "fits" if n["et"] <= max(n["en"], n["latin_max"]) else "longer"


def build_rows(inventory: dict, transcriptions: dict) -> list[dict]:
    """One row per distinct entry, regions in inventory order; text rows first by phase, then the rest."""
    rows: dict[str, dict] = {}
    for r in inventory["regions"]:
        e = transcriptions.get(r["id"])
        if e is None:
            continue
        key = json.dumps(e, sort_keys=True, ensure_ascii=False)
        rows.setdefault(key, {"entry": e, "phase": e.get("phase") or "D", "regions": []})["regions"].append(r)
    return sorted(rows.values(), key=lambda row: (row["entry"]["kind"] in SKIP_KINDS, row["phase"]))


def _esc(v) -> str:
    return html.escape("" if v is None else str(v))


def _crop(region: dict, langs: tuple[str, ...]) -> tuple[str, str] | None:
    for lang in langs:
        if lang in region["crops"]:
            return lang, region["crops"][lang]
    return None


CSS = """
:root{--bg:#faf7f0;--fg:#222;--muted:#666;--line:#ddd;--owner:#fff0d6;--ownerb:#e0a030;--chip:#eee}
@media (prefers-color-scheme: dark){:root{--bg:#1c1c1c;--fg:#eee;--muted:#aaa;--line:#444;--owner:#3a2e14;--ownerb:#c08020;--chip:#333}}
body{font:14px/1.4 system-ui,sans-serif;background:var(--bg);color:var(--fg);margin:0 16px 40px}
h1{font-size:22px} h2{margin-top:32px;border-bottom:2px solid var(--line)}
table{border-collapse:collapse;width:100%} td,th{border-bottom:1px solid var(--line);padding:6px;vertical-align:top;text-align:left}
td.img img{image-rendering:pixelated;max-width:360px;background:#f0f;display:block}
.tx div{margin:1px 0} .lang{display:inline-block;min-width:22px;color:var(--muted);font-size:12px}
.et{font-size:16px;font-weight:600} .muted{color:var(--muted);font-size:12px}
tr.owner{background:var(--owner)} .badge{display:inline-block;padding:1px 6px;border-radius:8px;background:var(--chip);font-size:12px}
tr.owner .badge{background:var(--ownerb);color:#000} ol{margin:4px 0 0 18px;padding:0}
details{margin-top:24px}
@media (max-width:700px){table,tbody,tr,td{display:block;width:auto} tr.head{display:none}
 tr{border-bottom:2px solid var(--line);padding:6px 0} td{border:0;padding:2px 0}
 td.img{display:inline-block;width:48%;vertical-align:top} td.img img{max-width:100%;height:auto}}
"""


def _row_html(row: dict) -> str:
    e, regions = row["entry"], row["regions"]
    first = regions[0]
    cells = []
    for langs in (("en",), OFFICIAL):
        c = _crop(first, langs)
        cells.append(f'<td class="img"><img src="crops/{_esc(c[1])}" alt="{_esc(c[0])}" loading="lazy">'
                     f'<span class="muted">{_esc(c[0])}</span></td>' if c else "<td></td>")
    tx = "".join(f'<div><span class="lang">{k}</span>{_esc(e.get(k))}</div>'
                 for k in ("en",) + LATIN if e.get(k))
    places = "<br>".join(f"{_esc(r['asset'])} {_esc(r['rect'])}" for r in regions[:6])
    if len(regions) > 6:
        places += f"<br>… +{len(regions) - 6}"
    owner = e.get("fit") == "owner"
    if e["kind"] in SKIP_KINDS:
        verdict = f'<span class="badge">{_esc(e["kind"])}</span>'
        et = _esc(e.get("et") or "")
    else:
        n = fit_numbers(e)
        label = "needs owner choice" if owner else {"fits": "fits", "tight": "tight fit"}.get(e.get("fit"), e.get("fit"))
        verdict = (f'<span class="badge">{_esc(label)}</span><div class="muted">letters: et {n["et"]}, en {n["en"]}, '
                   f'longest official {n["latin_max"]}; area {first["rect"][2]}×{first["rect"][3]} px</div>')
        et = f'<div class="et">{_esc(e.get("et"))}</div>'
        if e.get("alternatives"):
            et += "<ol>" + "".join(f"<li>{_esc(a)}</li>" for a in e["alternatives"]) + "</ol>"
    note = f'<div class="muted">{_esc(e.get("note"))}</div>' if e.get("note") else ""
    return (f'<tr class="{"owner" if owner else ""}">{"".join(cells)}<td class="tx"><b>{_esc(e.get("what"))}</b>{tx}'
            f'<div class="muted">{places}</div></td><td>{et}{note}</td><td>{verdict}</td></tr>')


def write_sheet(inventory: dict, transcriptions: dict, images: Path, out: Path) -> dict:
    rows = build_rows(inventory, transcriptions)
    (out / "crops").mkdir(parents=True, exist_ok=True)
    text = [r for r in rows if r["entry"]["kind"] not in SKIP_KINDS]
    rest = [r for r in rows if r["entry"]["kind"] in SKIP_KINDS]
    for row in rows:
        for c in (_crop(row["regions"][0], ("en",)), _crop(row["regions"][0], OFFICIAL)):
            if c and (images / "crops" / c[1]).exists():
                shutil.copy2(images / "crops" / c[1], out / "crops" / c[1])
    head = ('<tr class="head">' "<th>English</th><th>Official (de, else first)</th><th>Transcription / where</th>"
            "<th>Estonian proposal</th><th>Fit</th></tr>")
    parts = [(f"<!doctype html><html lang=\"et\"><head><meta charset=\"utf-8\">"
             f"<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"><title>Image text</title>"
             f"<style>{CSS}</style></head><body><h1>Text drawn in game images</h1>"
             f"<p class=\"muted\">{len(text)} text rows ({sum(len(r['regions']) for r in text)} areas), "
             f"{sum(r['entry'].get('fit') == 'owner' for r in text)} need an owner choice. Crops are ×4; "
             "magenta = transparent. Rows marked <b>needs owner choice</b> list alternatives: pick one.</p>")]
    phases: dict[str, int] = {}
    for p, title in PHASES.items():
        prow = [r for r in text if r["phase"] == p]
        if not prow:
            continue
        phases[p] = len(prow)
        parts.append(f"<h2 id=\"phase-{p}\">{_esc(title)} ({len(prow)})</h2><table>{head}")
        parts += [_row_html(r) for r in prow]
        parts.append("</table>")
    if rest:
        parts.append(f"<details><summary>Skipped: decorative, brands, unchanged, already shipped ({len(rest)} rows)"
                     f"</summary><table>{head}" + "".join(_row_html(r) for r in rest) + "</table></details>")
    parts.append("</body></html>\n")
    (out / "index.html").write_text("".join(parts), encoding="utf-8")
    return {"rows": len(text), "owner": sum(r["entry"].get("fit") == "owner" for r in text), "phases": phases}


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--images", type=Path, default=DEFAULT_IMAGES)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    a = ap.parse_args(argv)
    inv = json.loads((a.images / "inventory.json").read_text(encoding="utf-8"))
    tx = json.loads((a.images / "transcriptions.json").read_text(encoding="utf-8"))
    stats = write_sheet(inv, tx, a.images, a.out)
    print(f"{stats['rows']} text rows ({stats['owner']} need an owner choice), phases {stats['phases']} "
          f"-> {a.out / 'index.html'}")


if __name__ == "__main__":
    main()
