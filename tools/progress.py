"""Write the progress table at the top of README.md and, in Estonian, README.et.md.

    uv run python tools/progress.py --db ~/sdvet/work/strings.db [--batches DIR] [--content DIR] [--readme README.md]
                                    [--readme-et README.et.md]

One row per layer of the work (translation, automatic checks, people; the rows are independent, see ``LAYERS``),
with a Text and an Images column. Text numbers come from the string
database, the Grok review files next to the batches (never committed; see text_counts and step_counts for the
counting rules) and the game fonts in the unpacked game content (``--content``, for the font audit); image numbers
come from data/translations/images.json (the Images tab's cards, exported from the database). Only counts and percentages end up in the README.
The block between the progress markers is replaced; the rest of the file is untouched.
"""
from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import re
import sqlite3
from pathlib import Path

from sdvet import paths
from sdvet.build import GLYPHS, GLYPHS_FILE, shipped_rows
from sdvet.db import PERSON_SQL, PEOPLE, Store  # noqa: F401  (PEOPLE: the person reviewers, shared with the build)
from sdvet.extract import group_of
from sdvet.mask import check, mask
from sdvet.passes.claude_batches import align

ROOT = Path(__file__).resolve().parent.parent
IMAGES = ROOT / "data" / "translations" / "images.json"
START, END = "<!-- progress:start -->", "<!-- progress:end -->"
GROUPS = ("ui", "items", "dialogue", "events", "mail", "maps", "other")
OWNER = "owner-feedback"
DRAFT_ENGINES = ("tartunlp", "translategemma")
# Score signals (scores.signal) of the planned quality steps, named after PLAN.md's signal table. A row counts for a
# step once it has a score for any of the step's signals, on the row or on one of its candidates.
SIGNALS = {
    "meaning": ("cometkiwi", "backtrans_chrf"),
    "naturalness": ("slor", "judge"),
}

_fa_spec = importlib.util.spec_from_file_location("font_audit", ROOT / "tools" / "font_audit.py")
font_audit = importlib.util.module_from_spec(_fa_spec)
_fa_spec.loader.exec_module(font_audit)


def bar(done: int, total: int, width: int = 10) -> str:
    pct = 100 * done / total if total else 0
    full = round(pct / 100 * width)
    return f"`{'█' * full}{'░' * (width - full)}` {pct:.0f}%"


def num(n: int) -> str:
    """Thousands separated by a space, the Estonian way (a comma would read as a decimal point)."""
    return f"{n:,}".replace(",", " ")


def scope_ids(con: sqlite3.Connection) -> set[int]:
    return {r["id"] for r in con.execute("SELECT id, asset, grp FROM strings")
            if (r["grp"] or group_of(r["asset"])) in GROUPS}


def person_decisions(con: sqlite3.Connection) -> dict[int, tuple[str, str | None]]:
    """Row id -> (action, reviewer) of its newest person's review (``sdvet.db.PEOPLE`` or NULL), a flag included.
    A row is proofread when this is an accept/pick/edit: whatever machine reviews came later, it decides the text
    (``Store.decision``, issue #19). When it is a flag the row is not proofread, though its text keeps shipping."""
    latest = {}
    for sid, action, reviewer in con.execute(
            f"SELECT r.string_id, r.action, r.reviewer FROM reviews r WHERE {PERSON_SQL} ORDER BY r.id"):
        latest[sid] = (action, reviewer)
    return latest


def grok_covered(con: sqlite3.Connection, batches: Path) -> set[int]:
    """Row ids of every batch that has a Grok review file (``NNNN.review.json`` next to ``NNNN.json``), whether or
    not Grok flagged them. A row whose English changed since the batch was made is left out (Grok reviewed a
    different line). Backup folders (``*.bak*``) are ignored."""
    en = dict(con.execute("SELECT id, en FROM strings"))
    out = set()
    for rf in sorted(batches.glob("*/[0-9][0-9][0-9][0-9].review.json")):
        if ".bak" in rf.parent.name:
            continue
        rows = json.loads(rf.with_name(rf.name.replace(".review", "")).read_text(encoding="utf-8"))["rows"]
        out |= {int(r["id"]) for r in rows if int(r["id"]) in en and mask(en[int(r["id"])])[0] == r["en"]}
    return out


def text_counts(db: Path, batches: Path | None = None) -> dict[str, int]:
    """Counts over the rows the build considers: every row of the seven groups (ui, items, dialogue, events, mail,
    maps, other).

    translated: rows the pack ships in Estonian, chosen exactly like the build (``sdvet.build.shipped_rows``: reviewed
                text, else a clean Claude candidate; identical-to-English rows are not shipped).
    ai_flagged: rows Grok suggested a change for (a ``grok-review`` candidate): shown next to ai_checked, so the
                share of lines it changed is not read as the share it reviewed.
    ai_checked: rows Grok reviewed, plus the proofread rows. Grok's review files only list the rows it flagged, so
                coverage is batch membership: every row of a batch with a review file (``batches``, default
                ``<db folder>/batches``), plus any row holding a ``grok-review`` candidate.
    proofread:  rows whose newest person's review (``sdvet.db.PEOPLE``: the owner's in-game feedback
                "owner-feedback", the review tool "owner-review", or NULL from its first version) is an
                accept/pick/edit. Tool-applied edits ("grok-review-auto", "import-todo") are not proofreading and
                never replace a person's decision. A later flag by a person cancels it: a flagged row is not
                proofread, though its text keeps shipping (it still counts as translated).
    """
    batches = db.parent / "batches" if batches is None else batches
    store = Store(db)
    con = store.db
    scope = scope_ids(con)
    shipped = {r["id"] for r, _ in shipped_rows(store, set(GROUPS))}
    proofread = {sid for sid, (action, _) in person_decisions(con).items() if action != "flag"} & scope
    flagged = {sid for (sid,) in con.execute("SELECT DISTINCT string_id FROM candidates WHERE engine='grok-review'")}
    ai_checked = (grok_covered(con, batches) | flagged | proofread) & scope
    store.db.close()
    return {"total": len(scope), "translated": len(shipped), "ai_checked": len(ai_checked),
            "ai_flagged": len(flagged & scope), "proofread": len(proofread)}


def hard_check_failures(rows, fonts: dict[str, set[str]], full_mode: bool = False) -> set[int]:
    """Ids of shipped rows (``(row, text)`` pairs from ``shipped_rows``) that fail a hard check: a placeholder
    missing, duplicated or added, a case ending glued to a runtime insert (``sdvet.mask.check`` on the text
    re-masked onto the English placeholder ids), or a character a SpriteFont cannot draw (``tools/font_audit.py``):
    the fallback text with the vanilla fonts, and with ``full_mode`` (the glyph bundle exists) also the full text
    with the glyphs it adds."""
    bad = set()
    for r, text in rows:
        tokens = mask(r["en"])[1]
        if check(align(text, tokens), tokens):
            bad.add(r["id"])
    ids = {(r["asset"], r["key"]): r["id"] for r, _ in rows}
    for mode in (font_audit.FULL, font_audit.FALLBACK) if full_mode else (font_audit.FALLBACK,):
        errors, _ = font_audit.audit(font_audit.mode_rows(rows, mode),
                                     font_audit.with_glyphs(fonts, mode == font_audit.FULL))
        bad |= {ids[(asset, key)] for asset, key, *_ in errors}
    return bad


def glyphs_exist(glyphs: Path = GLYPHS) -> bool:
    """Whether the glyph bundle (tools/make_glyphs.py) is there, so the build ships the full mode."""
    return (glyphs / GLYPHS_FILE).exists()


def step_counts(db: Path, fonts: dict[str, set[str]], full_mode: bool = False) -> dict[str, int]:
    """Counts for the pipeline steps that text_counts does not cover, over the same rows.

    drafted:         rows with at least one machine draft (``DRAFT_ENGINES``).
    meaning,
    naturalness:     rows with a score for one of the step's ``SIGNALS``; 0 means the step has not run yet.
    hard_checked:    shipped rows (as in text_counts' translated) that pass every hard check
                     (``hard_check_failures``; ``fonts`` as from ``font_audit.load_fonts``; ``full_mode``
                     when the glyph bundle exists).
    owner_proofread: proofread rows (as in text_counts) whose decision came from the owner's in-game testing.
    """
    store = Store(db)
    con = store.db
    scope = scope_ids(con)
    marks = ",".join("?" * len(DRAFT_ENGINES))
    drafted = {sid for (sid,) in con.execute(
        f"SELECT DISTINCT string_id FROM candidates WHERE engine IN ({marks})", DRAFT_ENGINES)} & scope
    scored = {}
    for step, signals in SIGNALS.items():
        marks = ",".join("?" * len(signals))
        scored[step] = {sid for (sid,) in con.execute(
            f"SELECT DISTINCT string_id FROM scores WHERE signal IN ({marks})", signals)} & scope
    shipped = [(r, text) for r, text in shipped_rows(store, set(GROUPS))]
    passed = {r["id"] for r, _ in shipped} - hard_check_failures(shipped, fonts, full_mode)
    owner = {sid for sid, (action, reviewer) in person_decisions(con).items()
             if action != "flag" and reviewer == OWNER} & scope
    store.db.close()
    return {"drafted": len(drafted), **{k: len(v) for k, v in scored.items()}, "hard_checked": len(passed),
            "owner_proofread": len(owner)}


def image_counts(path: Path) -> dict[str, int]:
    """The Images tab's cards (data/translations/images.json): the ones to translate (every card but those the owner
    keeps in English), how many the pack ships in Estonian (``in_pack``) and how many of those a person chose: every
    shipped card is a render the owner picked or approved in the Images tab (or decided in the review before it), so
    proofread = in the pack."""
    areas = json.loads(path.read_text(encoding="utf-8"))["areas"]
    todo = [a for a in areas.values() if a.get("status") != "keep"]
    shipped = sum(a.get("status") == "in_pack" for a in todo)
    return {"total": len(todo), "translated": shipped, "proofread": shipped, "kept": len(areas) - len(todo)}


# The table is a set of independent layers, grouped as translation, automatic checks and people: a row's count
# never depends on another row (Claude translates from the source lines; the machine drafts are optional hints).
LAYERS = (
    ("translation", ("translated", "drafted")),
    ("checks", ("hard_checked", "ai_checked", "meaning", "naturalness")),
    ("people", ("proofread",)),
)
LABELS = {
    "en": {
        "head": "| Layer | **Text** ({total} lines) | **Images with text** ({images} to translate) |",
        "groups": {"translation": "Translation", "checks": "Automatic checks", "people": "People"},
        "rows": {
            "translated": "Translated: Claude Opus 5.5 (ships in the pack)",
            "drafted": "Machine drafts (hints for the translator): TartuNLP + TranslateGemma (en/de/ru)",
            "hard_checked": "Hard checks: placeholders, glued case endings, font glyphs",
            "ai_checked": "Second-opinion review: Grok 4.7 (lines reviewed)",
            "meaning": "Meaning check: CometKiwi + back-translation (TartuNLP et→en)",
            "naturalness": "Naturalness score: EstLLM-8B",
            "proofread": "Proofread by a person",
        },
        "planned": "Planned",
        "na": "n/a",
        "flagged": "{pct}% got a suggested change",
        "layers": ("Each row is counted on its own: the layers are independent, and the translation works from the "
                   "game's English, German, Russian and French lines, with the machine drafts as optional hints."),
        "all": "all {proofread} lines proofread so far come",
        "some": "{owner} of the {proofread} lines proofread so far come",
        "ahead": (" The meaning and naturalness checks were planned to run before proofreading, to put the weakest "
                  "lines first; {who} from the owner's in-game testing, ahead of those checks."),
        "note": ("<sub>Updated {today} by `tools/progress.py`. A line counts as translated once the pack "
                 "ships Estonian for it; proofread means a person read and approved it (in-game or in the "
                 "review tool).{ahead} An image counts once the pack ships the Estonian render the owner picked in the Images tab; "
                 "{kept} more images keep their English on purpose (brand names, logos). The image list is "
                 "[data/translations/images.json](data/translations/images.json).</sub>"),
    },
    "et": {
        "head": "| Kiht | **Tekst** ({total} rida) | **Pildid tekstiga** ({images} tõlkida) |",
        "groups": {"translation": "Tõlge", "checks": "Automaatsed kontrollid", "people": "Inimesed"},
        "rows": {
            "translated": "Tõlgitud: Claude Opus 5.5 (see tekst on pakis)",
            "drafted": "Masintõlke mustandid (abiks tõlkijale): TartuNLP + TranslateGemma (en/de/ru)",
            "hard_checked": "Kohustuslikud kontrollid: koodid, külge kleepunud käändelõpud, fondi tähed",
            "ai_checked": "Teine arvamus: Grok 4.7 (üle vaadatud read)",
            "meaning": "Tähenduse kontroll: CometKiwi + tagasitõlge (TartuNLP et→en)",
            "naturalness": "Loomulikkuse hinne: EstLLM-8B",
            "proofread": "Inimene on üle lugenud",
        },
        "planned": "Plaanis",
        "na": "–",
        "flagged": "{pct}% puhul pakkus muudatust",
        "layers": ("Iga rida loetakse eraldi: kihid on üksteisest sõltumatud ja tõlge tehakse mängu inglis-, saksa-, "
                   "vene- ja prantsuskeelse teksti põhjal, masintõlke mustandid on vaid abiks."),
        "all": "kõik {proofread} seni üle loetud rida pärinevad",
        "some": "{proofread} seni üle loetud reast {owner} pärinevad",
        "ahead": (" Tähenduse ja loomulikkuse kontroll pidid toimuma enne ülelugemist, et nõrgemad read jõuaksid "
                  "ette; {who} omaniku mängusisesest testimisest, mis toimus enne neid kontrolle."),
        "note": ("<sub>Uuendatud {today} skriptiga `tools/progress.py`. Rida loetakse tõlgituks, kui pakk "
                 "näitab seda eesti keeles; üle loetud tähendab, et inimene luges rea läbi ja kiitis heaks "
                 "(mängus või ülevaatustööriistas).{ahead} Pilt loetakse tõlgituks, kui pakk näitab eestikeelset "
                 "versiooni, mille omanik piltide vahekaardil valis; {kept} pilti jäävad teadlikult ingliskeelseks "
                 "(kaubamärgid, logod). Piltide nimekiri on failis "
                 "[data/translations/images.json](data/translations/images.json).</sub>"),
    },
}
READMES = {"en": "README.md", "et": "README.et.md"}


def render(t: dict[str, int], i: dict[str, int], s: dict[str, int], lang: str = "en") -> str:
    """``t`` from text_counts, ``i`` from image_counts, ``s`` from step_counts; ``lang`` picks the ``LABELS``."""
    L = LABELS[lang]
    today = dt.date.today().isoformat()
    total = t["total"]

    def text(done: int) -> str:
        return bar(done, total)

    def planned(done: int) -> str:
        return text(done) if done else L["planned"]

    na = L["na"]
    cells = {
        "translated": (text(t["translated"]), bar(i["translated"], i["total"])),
        "drafted": (text(s["drafted"]), na),
        "hard_checked": (text(s["hard_checked"]), na),
        "ai_checked": (text(t["ai_checked"]) + (f" ({L['flagged'].format(pct=round(100 * t['ai_flagged'] / total))})"
                                               if t.get("ai_flagged") and total else ""), na),
        "meaning": (planned(s["meaning"]), na),
        "naturalness": (planned(s["naturalness"]), na),
        "proofread": (text(t["proofread"]), bar(i["proofread"], i["total"])),
    }
    rows = []
    for group, keys in LAYERS:
        rows.append(f"| **{L['groups'][group]}** | | |")
        rows += [f"| {L['rows'][k]} | {cells[k][0]} | {cells[k][1]} |" for k in keys]
    counts = {"proofread": num(t["proofread"]), "owner": num(s["owner_proofread"])}
    who = (L["all"] if t["proofread"] == s["owner_proofread"] else L["some"]).format(**counts)
    ahead = "" if s["meaning"] and s["naturalness"] else L["ahead"].format(who=who)
    return "\n".join([
        START,
        L["head"].format(total=num(total), images=num(i["total"])),
        "|---|---|---|",
        *rows,
        "",
        L["layers"],
        "",
        L["note"].format(today=today, ahead=ahead, kept=num(i.get("kept", 0))),
        END,
    ])


def load_fonts(content: Path | None = None) -> dict[str, set[str]]:
    content = paths.find_content(content)
    if content is None:
        raise SystemExit(f"{paths.not_found_message()} (needed for the font audit)")
    if not (content / "Fonts").is_dir():
        raise SystemExit(f"no unpacked game fonts in {content} (needed for the font audit); pass --content")
    # a character missing only from SpriteText is a warning, not a failure, so its candidate set barely matters
    return font_audit.load_fonts(content, font_audit.REPORT_CHARS)


def counts(db: Path, batches: Path | None = None, images: Path = IMAGES, content: Path | None = None,
           glyphs: Path = GLYPHS):
    """The ``(text, images, steps)`` counts that ``render`` takes."""
    return (text_counts(db, batches), image_counts(images),
            step_counts(db, load_fonts(content), glyphs_exist(glyphs)))


def table(db: Path, batches: Path | None = None, images: Path = IMAGES, content: Path | None = None,
          glyphs: Path = GLYPHS, lang: str = "en") -> str:
    """The progress block for the README (also used for the release notes by ``sdvet.release``)."""
    return render(*counts(db, batches, images, content, glyphs), lang=lang)


def replace_block(path: Path, block: str) -> None:
    text = path.read_text(encoding="utf-8")
    new, n = re.subn(re.escape(START) + r".*?" + re.escape(END), lambda _: block, text, flags=re.S)
    if n != 1:
        raise SystemExit(f"expected one progress block in {path}, found {n}")
    path.write_text(new, encoding="utf-8")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, required=True)
    ap.add_argument("--batches", type=Path, help="batch folders with Grok review files (default: <db folder>/batches)")
    ap.add_argument("--content", type=Path,
                    help=f"unpacked game content with the fonts (default: ${paths.ENV} or ~/sdvet/content-unpacked, ...)")
    ap.add_argument("--readme", type=Path, default=ROOT / READMES["en"])
    ap.add_argument("--readme-et", type=Path, help=f"Estonian README (default: {READMES['et']} next to --readme; "
                    "skipped if it doesn't exist)")
    ap.add_argument("--images", type=Path, default=IMAGES)
    ap.add_argument("--glyphs", type=Path, default=GLYPHS, help="glyph bundle (tools/make_glyphs.py)")
    a = ap.parse_args(argv)
    data = counts(a.db.expanduser(), a.batches and a.batches.expanduser(), a.images, a.content,
                  a.glyphs.expanduser())
    readme_et = a.readme_et or a.readme.with_name(READMES["et"])
    if not a.readme.exists():
        raise SystemExit(f"no README at {a.readme}")
    replace_block(a.readme, render(*data))
    if a.readme_et or readme_et.exists():
        replace_block(readme_et, render(*data, lang="et"))
    print(render(*data))


if __name__ == "__main__":
    main()
