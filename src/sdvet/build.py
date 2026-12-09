"""Build a Content Patcher pack from the strings DB.

Usage: python -m sdvet.build --groups ui,items --out DIR [--db STRINGS_DB] [--content CONTENT_DIR] [--assets DIR]

CONTENT_DIR (unpacked game content) defaults to ``$SDVET_CONTENT`` or the first usual place that exists
(``sdvet.paths``), so a machine with ``~/sdvet/content-unpacked`` needs no flag.

Per row the shipped text is the reviewed ``final_text`` if any (a person's newest accept/pick/edit beats any machine
review, and flags, a person's too, never stop a row from shipping; ``Store.decision``), else the ``claude-opus-5-5``
candidate when it has no problems (or only ``untranslated``); otherwise the row is skipped and the game falls back to
English.
Two text modes (``sdvet.textmode``, issue #1): the **full** text keeps š ž Š Ž „ “ ” … –, which only Font Smasher
(``ichortower.FontSmasher``) plus the pack's glyph bundle can draw; the **fallback** text spells them sh/zh and plain
ASCII for the vanilla fonts. Per asset the pack ships one common patch for the entries that read the same in both
modes, and two conditional patches with only the differing entries (full: ``HasMod`` Font Smasher; fallback:
``HasMod |contains=`` Font Smasher is false), for plain entries, ``Fields`` edits and event scripts alike.
Rows are reassembled per asset key against the ORIGINAL English asset in CONTENT_DIR:

- plain keys replace a string value (never an object/list value);
- ``#f<i>`` keys replace field i of a ``/`` (or ``^``) separated record, every other field kept byte-identical;
- ``#q<N>`` keys replace the N-th quoted dialogue segment of an event script, the rest kept byte-identical (also for
  the event scripts stored in string assets, ``extract.is_embedded_script``, whose old whole-value rows are skipped).

Records (``#f`` rows: hats, Quests, Monsters, NPCGiftTastes, TV/CookingChannel, Bundles, Boots, Achievements, ...)
are shipped as Content Patcher ``Fields`` edits that set only the translated field indexes, so the pack doesn't ship
vanilla non-text fields again and doesn't overwrite other mods' edits to them (``patch_edits``). Plain strings and
event scripts stay whole-entry ``Entries``: CP can't edit one quoted segment of a script.

The pack registers the ``et`` custom language (Data/AdditionalLanguages) and edits the BASE assets with
``"When": {"Language": "et"}``; one included data file per asset under ``assets/data/``.

Glyphs: ``pack_assets/glyphs/`` (``--glyphs``; made by ``tools/make_glyphs.py``, never committed) holds PNGs plus
``glyphs.json``, a list of Content Patcher patches: a ``Load`` of each glyph texture as ``{{ModId}}/Glyphs/<name>``
and ``EditData`` with ``TargetField: ["Glyphs"]`` on ``ichortower.FontSmasher/BoldFont|SpriteFont1|SmallFont|
TinyFont`` (vanilla ``LooseSprites/font_bold`` is never replaced), with ``FromFile`` paths relative to the bundle. The build
copies the referenced files to ``assets/glyphs/``, rewrites ``FromFile`` and gates every glyph patch on Language et
plus ``HasMod`` Font Smasher. Without the bundle the build warns and ships the fallback text only (no ``HasMod``
patches), unless ``--require-glyphs`` makes that an error.

Consistency (``sdvet.consistency``): glossary terms, identical English lines with different Estonian and leftover
English names in the shipped text are printed as a one-line warning; ``python -m sdvet.consistency`` writes the
report.

Image rows (group ``image``, ``sdvet.images_sync``): the image areas' texts mirrored into the DB for the consistency
checks. They never become text patches (``collect`` skips them, ``--groups image`` is refused) and their text is
returned as drawn (``shipped_text`` reason "image", not normalised).

Textures: ``pack_assets/textures.json`` (written by ``tools/make_textures.py``) lists the static images that
are copied to ``assets/``: the "EESTI" language-menu button (loaded as ``Mods/sdvet.EestiKeel/LanguageButton``,
always, because the menu is shown before the language is switched) and the Estonian title buttons / small
image patches (only when Language is et).

Every build rebuilds the textures from the clean bases and recipes (``prepare_textures``: tools/make_textures.py
into ``--assets``) and checks every packaged image against its approved fingerprint
(``sdvet.image_fingerprints``, issue #81); an image that differs fails the build with its likely cause.
``--allow-changed-images`` builds anyway (and without the game PNGs, uses the textures already there): local
testing only, a release never does.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import struct
from collections import Counter, defaultdict
from pathlib import Path, PurePosixPath

from sdvet import paths
from sdvet.db import IMAGE_GROUP, Store
from sdvet.textmode import (FALLBACK, FALLBACK_FORBIDDEN, FULL, allowed_chars, fallback,  # noqa: F401 (re-exported)
                            normalise)
from sdvet.extract import (RECORD_SEP, TEXT_COMMANDS, _new_stats, asset_rows, group_of, is_embedded_script,
                           script_segments)

ENGINE = "claude-opus-5-5"
OK_PROBLEMS = {"untranslated"}
UNIQUE_ID = "sdvet.EestiKeel"
LANG = "et"
SMAPI_VERSION = "4.5.2"
CP_FORMAT = "2.9.0"
PACK_ASSETS = Path(__file__).parent / "pack_assets"
BUTTON_ASSET = f"Mods/{UNIQUE_ID}/LanguageButton"
GLYPHS = PACK_ASSETS / "glyphs"  # default glyph bundle (tools/make_glyphs.py)
GLYPHS_FILE = "glyphs.json"
GLYPH_DIR = "assets/glyphs"  # where the bundle lands in the pack
FONT_SMASHER = "ichortower.FontSmasher"
COMMON = "common"
# The When of each kind of patch: common text, full-mode text and glyphs, fallback text.
WHEN = {
    COMMON: {"Language": LANG},
    FULL: {"Language": LANG, "HasMod": FONT_SMASHER},
    FALLBACK: {"Language": LANG, f"HasMod |contains={FONT_SMASHER}": False},
}
GLYPH_ACTIONS = {"Load", "EditData", "EditImage"}

_KEY_SUFFIX = re.compile(r"^(.*)#([fq])(\d+)$")
_CREDITS_HEADER = re.compile(r"^\[\d+\]")


class BuildError(ValueError):
    pass


# --- choosing text ---------------------------------------------------------------


def choose(store: Store, string_id: int) -> tuple[str | None, str]:
    """Return (text, reason): reason is 'reviewed'/'candidate' when text is set, else why it was skipped.
    The review decision is ``Store.decision``: a person's newest accept/pick/edit beats any machine review. A
    person's flag only marks the row for attention; the text keeps shipping."""
    final = store.final_text(string_id)
    if final is not None:
        return final, "reviewed"
    cands = [c for c in store.candidates(string_id) if c["engine"] == ENGINE]
    if not cands:
        return None, "no candidate"
    c = cands[-1]
    if set(c["problems"]) - OK_PROBLEMS:
        return None, "candidate has problems"
    return c["text"], "candidate"


# "<Some> Farm_<description>": two or more capitalised words, then "_". Lines that start with game code
# (dialogue queries, question forks, mail commands) also have a "_" early on; the name must be plain words.
_NAME_DESC = re.compile(r"^([A-Z][A-Za-z'-]*[a-z][A-Za-z'-]*(?: [A-Z][A-Za-z'-]*)+)_")


def english_name_kept(en: str, text: str) -> bool:
    """A "Name_Description" string (farm tooltips) whose translation still starts with the English name."""
    m = _NAME_DESC.match(en)
    return bool(m) and len(m.group(1)) < 40 and text.startswith(m.group(1) + "_")


def kept_english_names(store: Store, groups: set[str]) -> list[str]:
    out = []
    for r in store.db.execute("SELECT id, asset, key, en, grp FROM strings WHERE en LIKE '%\\_%' ESCAPE '\\'"):
        if (r["grp"] or group_of(r["asset"])) not in groups:
            continue
        text, _ = choose(store, r["id"])
        if text and english_name_kept(r["en"], text):
            out.append(f"{r['asset']}:{r['key']}")
    return out


_CREDITS_LINK = re.compile(r"^\[link\] \S+ ")
_CREDITS_ROLE = re.compile(r"^(.+) \([^()]*\)$")  # "<name> (<role>)": only the role is translated


def credits_skip(en: str, text: str) -> str | None:
    if en.startswith("[image]"):
        return "credits sprite command"
    if text == en:
        return "credits name"
    if (m := _CREDITS_LINK.match(en)) and not text.startswith(m.group(0)):
        return "credits link changed"
    if (m := _CREDITS_ROLE.match(en)) and not text.startswith(m.group(1) + " ("):
        return "credits name changed"
    return None


def fix_credits(en: str, text: str) -> str:
    """Credits lines start with a [size] tag glued to the text; keep it glued."""
    m = _CREDITS_HEADER.match(en)
    if m and text.startswith(m.group(0)):
        rest = text[len(m.group(0)):]
        if not en[len(m.group(0)):].startswith(" "):
            rest = rest.lstrip(" ")
        return m.group(0) + rest
    return text


# --- reassembly ------------------------------------------------------------------


def unesc(key: str) -> str:
    return key.replace("\\/", "/")


def split_key(key: str) -> tuple[str, str | None, int | None]:
    m = _KEY_SUFFIX.match(key)
    if m:
        return unesc(m.group(1)), m.group(2), int(m.group(3))
    return unesc(key), None, None


def rebuild_record(original: str, fields: dict[int, str], sep: str = "/") -> str:
    parts = original.split(sep)
    for i, text in fields.items():
        if i >= len(parts):
            raise BuildError(f"field {i} out of range")
        if sep in text:
            raise BuildError(f"field {i} text contains separator {sep!r}")
        parts[i] = text
    return sep.join(parts)


def _command_spans(script: str) -> list[tuple[int, int]]:
    """(start, end) of each command, split exactly like extract._commands."""
    out, start, quoted, i = [], 0, False, 0
    while i < len(script):
        c = script[i]
        if quoted and c == "\\" and script[i + 1:i + 2] == '"':
            i += 2
            continue
        if c == '"':
            quoted = not quoted
        elif not quoted and (c in "/\\" or script.startswith("(break)", i)):
            out.append((start, i))
            i += 7 if c == "(" else 1
            start = i
            continue
        i += 1
    out.append((start, len(script)))
    return out


_QUOTED = re.compile(r'"((?:\\"|[^"])*)"')


def segment_spans(script: str) -> list[tuple[int, int, str]]:
    """(start, end, command) of every text segment, in the same order as extract.script_segments."""
    spans = []
    for s, e in _command_spans(script):
        raw = script[s:e]
        lead = len(raw) - len(raw.lstrip())
        cmd = raw.strip()
        cs = s + lead
        name = cmd.split(" ")[0]
        if name == "quickQuestion":
            body = cmd[len(name):]
            bl = len(body) - len(body.lstrip())
            text = body.strip()
            if re.search(r"[^\W\d_]", text):
                ts = cs + len(name) + bl
                spans.append((ts, ts + len(text), name))
            continue
        if name not in TEXT_COMMANDS:
            continue
        for m in _QUOTED.finditer(cmd):
            spans.append((cs + m.start(1), cs + m.end(1), name))
    return spans


def script_shape(script: str) -> tuple[int, list[str]]:
    """(number of commands, text-command names in order): what a translated script must share with the English."""
    return len(_command_spans(script)), [name for _, _, name in segment_spans(script)]


def rebuild_script(original: str, segments: dict[int, str]) -> str:
    spans = segment_spans(original)
    if [original[s:e] for s, e, _ in spans] != [g.text for g in script_segments(original)]:
        raise BuildError("segment spans disagree with extractor")
    out, pos = [], 0
    for n, (s, e, name) in enumerate(spans):
        if n not in segments:
            continue
        text = segments[n]
        if re.search(r'(?<!\\)"', text):
            raise BuildError(f"segment {n} contains an unescaped quote")
        if name == "quickQuestion" and ("/" in text or "\\" in text.replace('\\"', "")):
            raise BuildError(f"segment {n} contains a command separator")
        out += [original[pos:s], text]
        pos = e
    missing = set(segments) - set(range(len(spans)))
    if missing:
        raise BuildError(f"segments {sorted(missing)} out of range")
    out.append(original[pos:])
    return "".join(out)


def load_asset(content: Path, asset: str):
    return json.loads((content / f"{asset}.json").read_text(encoding="utf-8-sig"))


def assemble(asset: str, original: dict, rows: list[tuple[str, str]], skipped: Counter) -> dict[str, str]:
    """rows: (db key, Estonian text). Returns {asset key: new string value}; only string values are ever produced
    and only for keys whose original value is a string."""
    plain: dict[str, str] = {}
    fields: dict[str, dict[int, str]] = defaultdict(dict)
    segs: dict[str, dict[int, str]] = defaultdict(dict)
    for key, text in rows:
        k, kind, n = split_key(key)
        if k not in original:
            skipped["key missing from English asset"] += 1
            continue
        if not isinstance(original[k], str):
            skipped["original value is not a string"] += 1
            continue
        if kind is None:
            if is_embedded_script(original[k]):
                # a whole-script row from before such scripts were split into #q rows: never ship the whole script
                skipped["whole event script row (split into #q rows)"] += 1
                continue
            plain[k] = text
        elif kind == "f":
            fields[k][n] = text
        else:
            segs[k][n] = text
    out = dict(plain)
    sep = RECORD_SEP.get(asset, "/")
    for k, fs in fields.items():
        try:
            out[k] = rebuild_record(original[k], fs, sep)
        except BuildError:
            skipped["record field unsafe"] += len(fs)
    for k, ss in segs.items():
        safe = {}
        for n, text in ss.items():  # one unsafe segment must not take the script's other segments with it
            try:
                rebuild_script(original[k], {n: text})
                safe[n] = text
            except BuildError:
                skipped["script segment unsafe"] += 1
        if safe:
            out[k] = rebuild_script(original[k], safe)
    return {k: v for k, v in out.items() if v != original[k]}


# --- Content Patcher Fields ----------------------------------------------------------


def cp_field_sep(asset: str) -> str:
    """The delimiter Content Patcher splits a string entry on for ``Fields``: ``^`` for Data/Achievements (CP 1.18.1+),
    ``/`` for every other asset (ContentPatcher EditDataPatch.GetStringFieldDelimiter)."""
    return "^" if asset.lower() == "data/achievements" else "/"


def patch_edits(asset: str, original: dict, rows: list[tuple[str, str]], skipped: Counter) -> dict:
    """The EditData edits for one asset with one text per row: ``{"Entries": {key: value}, "Fields": {key:
    {"<index>": text}}}`` (empty parts left out). See ``mode_edits``."""
    return mode_edits(asset, original, [(k, t, t) for k, t in rows], skipped).get(COMMON, {})


def mode_edits(asset: str, original: dict, rows: list[tuple[str, str, str]], skipped: Counter) -> dict:
    """The EditData edits for one asset, rows being (db key, full text, fallback text): ``{"common": parts,
    "full": parts, "fallback": parts}`` with parts as in ``patch_edits`` and empty ones left out.

    An entry (or a record field) that reads the same in both modes goes to ``common``; one that differs goes to both
    ``full`` and ``fallback``, so the two mode patches always hold the same keys and field indexes. A side that
    doesn't change the English is filled in with the English, so a mode never silently lacks a key.

    Records become Fields edits of only the fields that differ from the English; plain strings and event scripts are
    whole Entries. A record falls back to a whole entry when Fields can't express it exactly: the extractor's
    separator differs from CP's for the asset, or another Fields key differs from it only by case (CP groups Fields
    by entry key ignoring case). The choice is made once for both modes."""
    full = assemble(asset, original, [(k, f) for k, f, _ in rows], skipped)
    fb = assemble(asset, original, [(k, b) for k, _, b in rows], Counter())  # same rows: skips counted once
    keys = list(full) + [k for k in fb if k not in full]
    full = {k: full.get(k, original[k]) for k in keys}
    fb = {k: fb.get(k, original[k]) for k in keys}
    records = {split_key(k)[0] for k, *_ in rows if split_key(k)[1] == "f"} & set(keys)
    sep = RECORD_SEP.get(asset, "/")
    if sep != cp_field_sep(asset):
        records = set()
    folded = Counter(k.lower() for k in records)
    records = {k for k in records if folded[k.lower()] == 1}
    out = {m: {"Entries": {}, "Fields": {}} for m in (COMMON, FULL, FALLBACK)}
    for k in keys:
        if k in records:
            continue
        if full[k] == fb[k]:
            out[COMMON]["Entries"][k] = full[k]
        else:
            out[FULL]["Entries"][k], out[FALLBACK]["Entries"][k] = full[k], fb[k]
    for k in sorted(records):
        for i, (o, a, b) in enumerate(zip(original[k].split(sep), full[k].split(sep), fb[k].split(sep))):
            if a == b:
                if a != o:
                    out[COMMON]["Fields"].setdefault(k, {})[str(i)] = a
            else:
                out[FULL]["Fields"].setdefault(k, {})[str(i)] = a
                out[FALLBACK]["Fields"].setdefault(k, {})[str(i)] = b
    out = {m: {part: v for part, v in parts.items() if v} for m, parts in out.items()}
    return {m: parts for m, parts in out.items() if parts}


# --- list assets -----------------------------------------------------------------
# Strings/credits is a JSON list of strings; the extractor keys its rows by list index. Content Patcher's EditData
# keys a list-of-strings entry by the string itself (ListKeyValueEditor: the first entry equal to the key is replaced
# in place, an unknown key is appended) or by position as "#N". The English line is the robust key (it survives
# another mod inserting lines); "#N" is used only where the English line can't name the entry: a duplicate, a line
# that itself reads as "#N", or one a translated line could shadow (CP would find the translation first).

_POSITION_KEY = re.compile(r"^\s*#-?\d+$")


def list_keys(original: list, texts: set[str] = frozenset()) -> list[str]:
    """CP's key for every entry of a list of strings: the string, or "#index" when the string is repeated, reads
    as a position, or is one of ``texts`` (the new values the patches write)."""
    counts = Counter(original)
    return [v if counts[v] == 1 and not _POSITION_KEY.match(v) and v not in texts else f"#{i}"
            for i, v in enumerate(original)]


def list_view(original: list) -> dict[str, str]:
    """{CP key: English} for every way a patch may name an entry: "#index" always, the string when it is unique."""
    view = {f"#{i}": v for i, v in enumerate(original)}
    view.update({k: v for k, v in zip(list_keys(original), original) if not k.startswith("#")})
    return view


def list_mode_edits(asset: str, original: list, rows: list[tuple[str, str, str, str]], skipped: Counter) -> dict:
    """``mode_edits`` for a list asset, rows being (db key = list index, English, full text, fallback text): whole
    Entries keyed as in ``list_keys``. A row whose English no longer sits at its index is skipped."""
    good = []
    for k, en, a, b in rows:
        if not k.isdigit() or int(k) >= len(original) or original[int(k)] != en:
            skipped[f"{asset} line moved"] += 1
        else:
            good.append((int(k), a, b))
    keys = list_keys(original, {t for _, a, b in good for t in (a, b)})
    out = {m: {} for m in (COMMON, FULL, FALLBACK)}
    for i, a, b in good:
        if a == b:
            out[COMMON][keys[i]] = a
        else:
            out[FULL][keys[i]], out[FALLBACK][keys[i]] = a, b
    return {m: {"Entries": e} for m, e in out.items() if e}


def list_shadowing(original: list, entries: dict) -> list[tuple[str, str]]:
    """(key, problem) for a key CP would resolve to a different entry than the English one it names: a string key
    equal to a value some patch writes (CP replaces the first equal string, which may be that translation)."""
    written = {v for v in entries.values() if isinstance(v, str)}
    return [(k, "a translated line equals this key") for k in entries if not _POSITION_KEY.match(k) and k in written
            and entries[k] != k]


def list_entry_problems(asset: str, en: str, v: str) -> list[str]:
    """A credits line keeps its markup: no edited sprite command, the same [size] tag and link URL."""
    if not asset.lower().startswith("strings/credits"):
        return []
    if en.startswith("[image]"):
        return ["sprite command edited"] if v != en else []
    for rx in (_CREDITS_HEADER, _CREDITS_LINK):
        if (m := rx.match(en)) and not v.startswith(m.group(0)):
            return ["markup changed"]
    return []


# --- pack ------------------------------------------------------------------------


def manifest() -> dict:
    return {
        "Name": "Eesti keel",
        "Author": "sdvet",
        "Version": "0.1.0-dev",
        "Description": "Estonian translation for Stardew Valley.",
        "UniqueID": UNIQUE_ID,
        "MinimumApiVersion": SMAPI_VERSION,
        "UpdateKeys": [],
        "ContentPackFor": {"UniqueID": "Pathoschild.ContentPatcher"},
        # optional: SMAPI loads it first when installed; without it the pack ships the fallback spelling
        "Dependencies": [{"UniqueID": FONT_SMASHER, "IsRequired": False}],
    }


def prepare_textures(images: Path | None, assets: Path = PACK_ASSETS, allow_changed: bool = False,
                     keep_approved: bool = False) -> None:
    """Rebuild the textures in ``assets`` from the recipes (tools/make_textures.py, needs the unpacked game PNGs in
    ``images``) and check them against the approved fingerprints (sdvet.image_fingerprints). Raises BuildError on a
    difference unless ``allow_changed`` (local testing only). ``keep_approved``: a differing piece keeps the approved
    pixels already in ``assets`` (or is left out), and its rebuild waits in the staging folder for review."""
    from sdvet import image_fingerprints as fp

    if images is None or not paths.has_images(images):
        if not allow_changed:
            raise BuildError("the packaged images are rebuilt from the game's PNGs on every build, and none were found "
                             "(--images / --content); --allow-changed-images uses the textures already in "
                             f"{assets} (local testing only)")
        print(f"WARNING: no game PNGs: the textures in {assets} are used as they are, unchecked (local testing only)")
        return
    else:
        fp._tools()
        import make_textures  # noqa: PLC0415 - a tool (needs Pillow)

        try:
            make_textures.write_all(images, assets, allow_changed, keep_approved=keep_approved)
        except make_textures.TextureError as e:
            raise BuildError(f"image rebuild failed: {e}") from e
    mismatches = fp.verify_assets(assets) if (assets / "textures.json").exists() else []
    if mismatches and not allow_changed:
        raise BuildError(fp.report(mismatches))


def load_textures(assets: Path = PACK_ASSETS) -> list[dict]:
    """Entries of pack_assets/textures.json (see tools/make_textures.py)."""
    path = assets / "textures.json"
    if not path.exists():
        raise BuildError(f"{path} missing: run tools/make_textures.py")
    return json.loads(path.read_text(encoding="utf-8"))


def load_glyphs(bundle: Path) -> list[dict] | None:
    """The patches of a glyph bundle (``<bundle>/glyphs.json``, see the module docstring), or None when there is no
    bundle. Every ``FromFile`` must be a safe relative path to a file in the bundle."""
    path = bundle / GLYPHS_FILE
    if not path.exists():
        return None
    try:
        patches = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as e:
        raise BuildError(f"{path}: invalid JSON ({e})") from None
    if not isinstance(patches, list) or not all(isinstance(p, dict) for p in patches):
        raise BuildError(f"{path}: expected a list of Content Patcher patches")
    for p in patches:
        if p.get("Action") not in GLYPH_ACTIONS:
            raise BuildError(f"{path}: glyph patch action {p.get('Action')!r} not one of {sorted(GLYPH_ACTIONS)}")
        ref = p.get("FromFile")
        if ref is None:
            continue
        rel = PurePosixPath(ref) if isinstance(ref, str) else None
        if rel is None or rel.is_absolute() or ".." in rel.parts or "\\" in ref or not rel.parts:
            raise BuildError(f"{path}: unsafe FromFile {ref!r}")
        if not (bundle / rel).is_file():
            raise BuildError(f"{path}: FromFile {ref} not in the bundle")
    return patches


def glyph_changes(patches: list[dict]) -> list[dict]:
    """The bundle's patches as shipped: FromFile under ``assets/glyphs/``, gated on Language et + Font Smasher
    (added to any condition the bundle sets itself, which must not set those two)."""
    out = []
    for p in patches:
        p = dict(p)
        if "FromFile" in p:
            p["FromFile"] = f"{GLYPH_DIR}/{p['FromFile']}"
        when = p.get("When") or {}
        if not isinstance(when, dict) or set(when) & set(WHEN[FULL]):
            raise BuildError(f"glyph patch {p.get('Target')}: its When must not set {sorted(WHEN[FULL])}")
        p["When"] = {**when, **WHEN[FULL]}
        out.append(p)
    return out


def language_entry() -> dict:
    """The StardewValley.GameData.ModLanguage entry (fields checked against the 1.6.15 assembly).

    The game has no fallback for a custom language's TimeFormat / ClockTimeFormat / ClockDateFormat: left
    null, DayTimeMoneyBox.draw throws a NullReferenceException on the first in-game frame. Tokens read by
    LocalizedContentManager.FormatTimeString: [HOURS_12] [HOURS_12_0] [HOURS_24] [HOURS_24_00] [MINUTES]
    [AM_PM]; ClockDateFormat: [DAY_OF_WEEK] (Strings/StringsFromCSFiles:Game1.cs.3042-3048, i.e. E T K N R
    L P) and [DAY_OF_MONTH]. Estonian: 24-hour clock "06:00", date "E 1.", thousands grouped with a plain
    space (vanilla uses " " for its own languages, so the fonts have it; a no-break space is not guaranteed
    to be in the SpriteFonts). FontFile / FontPixelZoom / FontApplyYOffset / SmallFontLineSpacing only apply
    to a non-Latin font, so their defaults are kept.
    """
    return {
        "Id": f"{UNIQUE_ID}_{LANG}",
        "LanguageCode": LANG,
        "ButtonTexture": BUTTON_ASSET,
        "UseLatinFont": True,
        "UseGenderedCharacterTranslations": False,  # Estonian has no grammatical gender
        "NumberComma": " ",
        "TimeFormat": "[HOURS_24_00]:[MINUTES]",
        "ClockTimeFormat": "[HOURS_24_00]:[MINUTES]",
        "ClockDateFormat": "[DAY_OF_WEEK] [DAY_OF_MONTH].",
    }


def language_changes() -> list[dict]:
    """Registers the language. ButtonTexture is a 174x78 image: normal state on top, hover state below."""
    return [{
        "Action": "EditData",
        "Target": "Data/AdditionalLanguages",
        "Entries": {f"{UNIQUE_ID}_{LANG}": language_entry()},
    }]


def texture_changes(textures: list[dict]) -> list[dict]:
    out = []
    for t in textures:
        patch = {"Action": t["action"], "Target": t["target"] or BUTTON_ASSET, "FromFile": f"assets/{t['file']}"}
        if t["action"] == "EditImage":
            x, y, w, h = t["area"]
            patch["ToArea"] = {"X": x, "Y": y, "Width": w, "Height": h}
            patch["PatchMode"] = "Replace"
        if t["target"]:  # the language button itself must load while the game is still in English
            patch["When"] = {"Language": LANG}
        out.append(patch)
    return out


def asset_file(asset: str) -> str:
    return "assets/data/" + asset.replace("/", "_") + ".json"


def shipped_rows(store: Store, groups: set[str], skipped: Counter | None = None, sources: Counter | None = None):
    """Yield (row, text) for every row of `groups` that the pack ships, with the full-mode text exactly as shipped
    (``normalise``, credits fix); ``fallback(text)`` is its fallback text. Skipped rows are counted in `skipped` by
    reason."""
    skipped = Counter() if skipped is None else skipped
    sources = Counter() if sources is None else sources
    for r in store.db.execute("SELECT id, asset, key, en, grp, max_len FROM strings ORDER BY asset, id"):
        grp = r["grp"] or group_of(r["asset"])
        if grp not in groups:
            continue
        text, reason = shipped_text(store, r)
        if text is None:
            skipped[reason] += 1
            continue
        sources[reason] += 1
        yield r, text


def _is_image(store: Store, r) -> bool:
    if "grp" in r.keys():
        return r["grp"] == IMAGE_GROUP
    return store.is_image(r["id"])


def shipped_text(store: Store, r) -> tuple[str | None, str]:
    """The full-mode text the pack ships for one row (a mapping with id, asset, key, en) and where it came from:
    (text, 'reviewed'/'candidate'), or (None, why the row is skipped). Shared by ``shipped_rows`` and the review
    tool. The fallback text is ``fallback(text)``."""
    text, reason = choose(store, r["id"])
    if text is None:
        return None, reason
    if _is_image(store, r):  # an image area's text (sdvet.images_sync): shown and checked as drawn, never shipped
        return text, "image"
    text = normalise(text, r["key"])
    if r["asset"] == "Strings/credits":
        why = credits_skip(r["en"], text)
        if why:
            return None, why
        text = fix_credits(r["en"], text)
    if "<x id=" in text:
        return None, "leftover placeholder"
    if text == r["en"]:
        return None, "identical to English"
    return text, reason


def collect(store: Store, content: Path, groups: set[str], full_mode: bool = True):
    """Return ({asset: mode_edits(...)}, skipped Counter, sources Counter). Without ``full_mode`` (no glyph bundle)
    every row ships its fallback text, so there is only a common patch per asset."""
    skipped, sources = Counter(), Counter()
    per_asset: dict[str, list[tuple[str, str, str]]] = defaultdict(list)
    en_of: dict[tuple[str, str], str] = {}
    for r, text in shipped_rows(store, groups, skipped, sources):
        if r["grp"] == IMAGE_GROUP:  # read-only mirror of the image texts (sdvet.images_sync): never a text patch
            skipped["image row (not text)"] += 1
            continue
        fb = fallback(text)
        per_asset[r["asset"]].append((r["key"], text if full_mode else fb, fb))
        en_of[r["asset"], r["key"]] = r["en"]
    edits = {}
    for asset, rows in sorted(per_asset.items()):
        path = content / f"{asset}.json"
        if not path.exists():
            skipped["asset missing"] += len(rows)
            continue
        original = load_asset(content, asset)
        if isinstance(original, list):  # Strings/credits
            patch = list_mode_edits(asset, original, [(k, en_of[asset, k], a, b) for k, a, b in rows], skipped)
        elif not isinstance(original, dict):
            skipped[f"{asset} is not a dictionary or list (not patched)"] += len(rows)
            continue
        else:
            patch = mode_edits(asset, original, rows, skipped)
        if patch:
            edits[asset] = patch
    return edits, skipped, sources


def over_limit(store: Store, groups: set[str]) -> list[str]:
    """Shipped rows whose fallback text (the longer one) is longer than the row's max_len."""
    return [f"{r['asset']}:{r['key']} ({len(fallback(text))}/{r['max_len']})" for r, text in shipped_rows(store, groups)
            if r["max_len"] and len(fallback(text)) > r["max_len"]]


def consistency_warning(store: Store, groups: set[str]):
    """Print the number of unexplained consistency findings (``sdvet.consistency``, issue #31, recurring segments
    included) and the summary, as a warning when there are any; returns the report."""
    from sdvet import consistency  # it imports shipped_rows from here

    rep = consistency.check_store(store, groups)
    n = len(rep.problems())
    print(f"{'warning: ' if n else ''}consistency: {n} unexplained findings (the release refuses them); {rep.summary()}"
          + (" (report: uv run python -m sdvet.consistency --db ...; decide them in the review tool's Consistency tab)"
             if n else ""))
    return rep


def write_pack(out: Path, edits: dict[str, dict], assets: Path = PACK_ASSETS, glyphs: Path | None = None) -> None:
    """edits: {asset: {"common"|"full"|"fallback": {"Entries": ..., "Fields": ...}}} as made by ``mode_edits``.
    glyphs: the glyph bundle directory; required when any edit has a full-mode part."""
    textures = load_textures(assets)
    patches = None
    if glyphs is not None:
        patches = load_glyphs(glyphs)
        if patches is None:
            raise BuildError(f"{glyphs / GLYPHS_FILE} missing: run tools/make_glyphs.py")
    if patches is None and any(FULL in modes for modes in edits.values()):
        raise BuildError("full-mode text needs the glyph bundle")
    if out.exists():
        shutil.rmtree(out)
    (out / "assets" / "data").mkdir(parents=True)
    for t in textures:
        shutil.copyfile(assets / t["file"], out / "assets" / t["file"])
    changes = language_changes() + texture_changes(textures)
    if patches is not None:
        for ref in sorted({p["FromFile"] for p in patches if "FromFile" in p}):
            dest = out / GLYPH_DIR / ref
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(glyphs / ref, dest)
        changes += glyph_changes(patches)
    for asset, modes in edits.items():
        rel = asset_file(asset)
        file_changes = []
        for mode in (COMMON, FULL, FALLBACK):  # the mode patches only hold keys the common one lacks
            parts = modes.get(mode)
            if not parts:
                continue
            patch = {"Action": "EditData", "Target": asset, "When": dict(WHEN[mode])}
            patch.update({part: parts[part] for part in ("Entries", "Fields") if parts.get(part)})
            file_changes.append(patch)
        _dump(out / rel, {"Changes": file_changes})
        changes.append({"Action": "Include", "FromFile": rel})
    _dump(out / "manifest.json", manifest())
    _dump(out / "content.json", {"Format": CP_FORMAT, "Changes": changes})


def _dump(path: Path, data) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


# --- validation ------------------------------------------------------------------


def png_size(path: Path) -> tuple[int, int]:
    head = path.read_bytes()[:24]
    if head[:8] != b"\x89PNG\r\n\x1a\n" or head[12:16] != b"IHDR":
        raise BuildError(f"{path} is not a PNG")
    return struct.unpack(">II", head[16:24])


def validate_images(out: Path, changes: list[dict], images: Path | None) -> list[str]:
    """Every image patch's file exists; the language button is 174x78; with ``images`` (unpacked vanilla
    content) a Load has the vanilla size and an EditImage fits its ToArea inside the vanilla image."""
    errors = []
    loaded = {ch["Target"] for ch in changes if ch["Action"] == "Load"}
    for ch in changes:
        if is_glyph_patch(ch):
            continue  # validate_glyphs
        if ch["Action"] == "EditData" and ch["Target"] == "Data/AdditionalLanguages":
            for e in ch["Entries"].values():
                if e.get("ButtonTexture") not in loaded:
                    errors.append(f"ButtonTexture {e.get('ButtonTexture')} is not loaded by the pack")
        if ch["Action"] not in ("Load", "EditImage"):
            continue
        path = out / ch["FromFile"]
        if not path.exists():
            errors.append(f"missing {ch['FromFile']}")
            continue
        size = png_size(path)
        target = ch["Target"]
        if target == BUTTON_ASSET:
            if size != (174, 78):
                errors.append(f"{ch['FromFile']}: language button is {size}, expected (174, 78)")
            continue
        if ch.get("When") != {"Language": LANG}:
            errors.append(f"{target}: image patch not conditioned on Language {LANG}")
        if images is None:
            continue
        vanilla = images / f"{target}.png"
        if not vanilla.exists():
            errors.append(f"{target}: no vanilla image to compare with")
            continue
        vsize = png_size(vanilla)
        if ch["Action"] == "Load" and size != vsize:
            errors.append(f"{ch['FromFile']}: {size} differs from vanilla {target} {vsize}")
        if ch["Action"] == "EditImage":
            a = ch["ToArea"]
            if size != (a["Width"], a["Height"]):
                errors.append(f"{ch['FromFile']}: {size} differs from ToArea {a}")
            if a["X"] < 0 or a["Y"] < 0 or a["X"] + a["Width"] > vsize[0] or a["Y"] + a["Height"] > vsize[1]:
                errors.append(f"{ch['FromFile']}: ToArea {a} outside vanilla {target} {vsize}")
    return errors


def is_glyph_patch(ch: dict) -> bool:
    """A content.json patch gated on Language et and Font Smasher (other conditions may be added)."""
    when = ch.get("When")
    return ch.get("Action") != "Include" and isinstance(when, dict) and all(
        when.get(k) == v for k, v in WHEN[FULL].items())


def validate_glyphs(out: Path, changes: list[dict]) -> list[str]:
    """Every glyph patch (content.json patch gated on Font Smasher) is a known action whose FromFile exists in
    ``assets/glyphs/`` and, for an image, is a PNG."""
    errors = []
    for ch in changes:
        if not is_glyph_patch(ch):
            continue
        what = f"glyph patch {ch.get('Action')} {ch.get('Target')}"
        if ch.get("Action") not in GLYPH_ACTIONS:
            errors.append(f"{what}: action not one of {sorted(GLYPH_ACTIONS)}")
        ref = ch.get("FromFile")
        if ref is None:
            continue
        if not ref.startswith(GLYPH_DIR + "/"):
            errors.append(f"{what}: FromFile {ref} outside {GLYPH_DIR}/")
        path = out / ref
        if not path.is_file():
            errors.append(f"{what}: missing {ref}")
        elif ref.lower().endswith(".png"):
            try:
                png_size(path)
            except BuildError as e:
                errors.append(f"{what}: {e}")
    return errors


def mode_of(patch: dict) -> str | None:
    """COMMON / FULL / FALLBACK from a text patch's When, or None for any other condition."""
    return next((m for m, w in WHEN.items() if patch.get("When") == w), None)


def special_chars(text: str, en: str) -> list[str]:
    """Characters of a fallback-mode text the vanilla fonts lack (``FALLBACK_FORBIDDEN``), unless the English
    has them too (the untranslated parts of a record or event script)."""
    return sorted({c for c in text if c in FALLBACK_FORBIDDEN and c not in en})


def validate_modes(asset: str, original: dict, by_mode: dict[str, list[dict]]) -> list[str]:
    """The text patches of one asset, grouped by mode, must give two complete and consistent texts: the full and
    the fallback patch hold the same entries and fields, none of them also in the common patch, their texts agree
    up to the fallback spelling, and no text that applies without Font Smasher (common, fallback) has a character
    only the glyph bundle adds."""
    errors = []

    def items(mode):  # {(key, field index or None): value}
        out = {}
        for patch in by_mode.get(mode, ()):
            for k, v in (patch.get("Entries") or {}).items():
                out[(k, None)] = v
            fields = patch.get("Fields") if isinstance(patch.get("Fields"), dict) else {}
            for k, fs in fields.items():
                for i, v in (fs.items() if isinstance(fs, dict) else ()):
                    out[(k, i)] = v
        return out

    common, full, fb = items(COMMON), items(FULL), items(FALLBACK)
    name = lambda k, i: f"{asset}/{k}" + ("" if i is None else f" field {i}")  # noqa: E731
    for (k, i) in sorted(set(full) ^ set(fb), key=str):
        missing = FALLBACK if (k, i) in full else FULL
        errors.append(f"{name(k, i)}: no {missing} text")
    for (k, i) in sorted((set(full) | set(fb)) & set(common), key=str):
        errors.append(f"{name(k, i)}: in both the common and a mode patch")
    entry_keys = {k for k, i in (*common, *full, *fb) if i is None}
    field_keys = {k for k, i in (*common, *full, *fb) if i is not None}
    for k in sorted(entry_keys & field_keys):
        errors.append(f"{asset}/{k}: both an entry and a Fields edit")
    sep = cp_field_sep(asset)
    for (k, i), v in sorted(full.items(), key=lambda kv: str(kv[0])):
        b = fb.get((k, i))
        if isinstance(v, str) and isinstance(b, str) and fallback(v) != fallback(b):
            errors.append(f"{name(k, i)}: full and fallback texts differ beyond the fallback spelling")
    for label, texts in (("common", common), ("fallback", fb)):
        for (k, i), v in sorted(texts.items(), key=lambda kv: str(kv[0])):
            en = original.get(k) if isinstance(original.get(k), str) else ""
            if i is not None and i.isdigit():
                parts = en.split(sep)
                en = parts[int(i)] if int(i) < len(parts) else ""
            if isinstance(v, str) and (bad := special_chars(v, en)):
                errors.append(f"{name(k, i)}: {label} text has {''.join(bad)!r} (needs Font Smasher)")
    return errors


def text_fields(content: Path, asset: str) -> dict[str, set[int]]:
    """{entry key: indexes of its text fields}, as the extractor finds them in the English asset."""
    out: dict[str, set[int]] = defaultdict(set)
    for r in asset_rows(content, asset, _new_stats()):
        k, kind, n = split_key(r["key"])
        if kind == "f":
            out[k].add(n)
    return out


def validate_fields(asset: str, original: dict, fields, text_idx: dict[str, set[int]]) -> list[str]:
    """A Fields edit may only set existing text field indexes of an existing string record, with plain text."""
    if not isinstance(fields, dict):
        return [f"{asset}: Fields is not an object"]
    errors = []
    sep = cp_field_sep(asset)
    if RECORD_SEP.get(asset, "/") != sep:
        errors.append(f"{asset}: Fields edits, but CP splits on {sep!r} and the extractor on "
                      f"{RECORD_SEP.get(asset, '/')!r}")
    folded = Counter(k.lower() for k in fields)
    for k, fs in fields.items():
        if folded[k.lower()] > 1:
            errors.append(f"{asset}/{k}: Fields key differs from another only by case")
        if k not in original:
            errors.append(f"{asset}/{k}: key not in English asset")
            continue
        if not isinstance(original[k], str):
            errors.append(f"{asset}/{k}: Fields edit of a non-string value")
            continue
        if not isinstance(fs, dict) or not fs:
            errors.append(f"{asset}/{k}: empty or malformed Fields edit")
            continue
        n = len(original[k].split(sep))
        for i, v in fs.items():
            where = f"{asset}/{k} field {i}"
            if not (isinstance(i, str) and i.isdigit()) or int(i) >= n:
                errors.append(f"{where}: no such field (record has {n})")
                continue
            if int(i) not in text_idx.get(k, ()):
                errors.append(f"{where}: not a text field")
            if not isinstance(v, str):
                errors.append(f"{where}: non-string value")
            elif "<x id=" in v:
                errors.append(f"{where}: leftover placeholder")
            elif sep in v:
                errors.append(f"{where}: contains separator {sep!r}")
    return errors


def validate(out: Path, content: Path, images: Path | None = None) -> tuple[list[str], dict[str, int]]:
    """Return (errors, patched entries per asset; a record with a Fields edit counts once)."""
    errors, counts = [], {}
    for p in sorted(out.rglob("*.json")):
        try:
            json.loads(p.read_text(encoding="utf-8"))
        except ValueError as e:
            errors.append(f"{p}: {e}")
    if errors:
        return errors, counts
    main = json.loads((out / "content.json").read_text(encoding="utf-8"))
    errors += validate_images(out, main["Changes"], images)
    errors += validate_glyphs(out, main["Changes"])
    glyph_patches = [ch for ch in main["Changes"] if is_glyph_patch(ch)]
    for ch in main["Changes"]:
        if ch["Action"] != "Include":
            continue
        by_mode: dict[str, list[dict]] = defaultdict(list)
        for patch in json.loads((out / ch["FromFile"]).read_text(encoding="utf-8"))["Changes"]:
            asset = patch["Target"]
            mode = mode_of(patch)
            if mode is None:
                errors.append(f"{asset}: patch not conditioned on Language {LANG} (and Font Smasher for a mode)")
            else:
                by_mode[mode].append(patch)
            if mode == FULL and not glyph_patches:
                errors.append(f"{asset}: full-mode text but the pack has no glyph patches")
            original = load_asset(content, asset)
            is_list = isinstance(original, list)
            if is_list:  # validate against {CP key: English}
                if "Fields" in patch:
                    errors.append(f"{asset}: Fields edit on a list asset")
                errors += [f"{asset}/{k}: {e}" for k, e in list_shadowing(original, patch.get("Entries") or {})]
                original = list_view(original)
            counted = mode != FALLBACK  # the fallback patch mirrors the full one
            if "Fields" in patch:
                errors += validate_fields(asset, original, patch["Fields"], text_fields(content, asset))
                fields = patch["Fields"] if isinstance(patch["Fields"], dict) else {}
                if counted:
                    counts[asset] = counts.get(asset, 0) + len(fields)
            for k, v in (patch.get("Entries") or {}).items():
                if k not in original:
                    errors.append(f"{asset}/{k}: key not in English asset")
                elif not isinstance(original[k], str) or not isinstance(v, str):
                    errors.append(f"{asset}/{k}: non-string value")
                elif is_list:
                    errors += [f"{asset}/{k}: {e}" for e in list_entry_problems(asset, original[k], v)]
                if isinstance(v, str) and "<x id=" in v:
                    errors.append(f"{asset}/{k}: leftover placeholder")
                elif (isinstance(original.get(k), str) and isinstance(v, str)
                      and (asset.startswith(("Data/Events/", "Data/Festivals/")) or is_embedded_script(original[k]))
                      and script_shape(v) != script_shape(original[k])):
                    errors.append(f"{asset}/{k}: event script structure changed")
            if counted:
                counts[asset] = counts.get(asset, 0) + len(patch.get("Entries") or {})
        if by_mode:
            errors += validate_modes(asset, original, by_mode)
    return errors, counts


def glyph_bundle(path: Path, required: bool = False) -> Path | None:
    """``path`` when it holds a glyph bundle; else warn and return None (fallback-only pack), or fail if required."""
    if (path / GLYPHS_FILE).exists():
        return path
    msg = f"no glyph bundle in {path} (run tools/make_glyphs.py)"
    if required:
        raise SystemExit(f"error: {msg}")
    print(f"warning: {msg}: building a fallback-only pack (sh/zh spelling, no Font Smasher patches)")
    return None


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m sdvet.build")
    ap.add_argument("--groups", required=True, help="comma-separated groups, e.g. ui,items")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--db", type=Path, default=Path("~/sdvet/work/strings.db").expanduser())
    ap.add_argument("--content", type=Path,
                    help=f"unpacked game content (default: ${paths.ENV} or the first of ~/sdvet/content-unpacked, ...)")
    ap.add_argument("--images", type=Path,
                    help="unpacked game content with PNGs, to check image sizes (default: --content; skipped if missing)")
    ap.add_argument("--assets", type=Path, default=PACK_ASSETS,
                    help="textures made by tools/make_textures.py (textures.json + PNGs)")
    ap.add_argument("--glyphs", type=Path, default=GLYPHS,
                    help="glyph bundle made by tools/make_glyphs.py (glyphs.json + PNGs)")
    ap.add_argument("--require-glyphs", action="store_true",
                    help="fail instead of building a fallback-only pack when the glyph bundle is missing")
    ap.add_argument("--allow-changed-images", action="store_true",
                    help="build even when a packaged image differs from its approved fingerprint, or without the "
                         "game PNGs to rebuild them (local testing only)")
    ap.add_argument("--keep-approved-images", action="store_true",
                    help="ship approved images only: a packaged image whose rebuild differs from its approved "
                         "fingerprint keeps the approved version already in --assets (or is left out); the rebuild "
                         "waits in the Images tab")
    a = ap.parse_args(argv)
    a.content = paths.game_content(a.content)
    groups = {g.strip() for g in a.groups.split(",") if g.strip()}
    if IMAGE_GROUP in groups:
        raise SystemExit(f"error: group {IMAGE_GROUP!r} is the image texts' read-only mirror (sdvet.images_sync); "
                         "images ship as textures, never as text")
    store = Store(a.db)
    glyphs = glyph_bundle(a.glyphs, a.require_glyphs)
    edits, skipped, sources = collect(store, a.content, groups, full_mode=glyphs is not None)
    if a.images:
        images = a.images if a.images.expanduser().is_dir() else None
    else:
        a.images = a.content
        images = a.content if paths.has_images(a.content) else None
    try:
        prepare_textures(images, a.assets, a.allow_changed_images, a.keep_approved_images)
    except BuildError as e:
        raise SystemExit(f"error: {e}")
    write_pack(a.out, edits, a.assets, glyphs)
    if images is None:
        print(f"note: {a.images} not found, image sizes not checked against vanilla")
    errors, counts = validate(a.out, a.content, images)
    kept = kept_english_names(store, groups)
    if kept:
        print(f"warning: {len(kept)} shipped 'Name_Description' rows keep the English name: {kept[:10]}")
    long = over_limit(store, groups)
    if long:
        print(f"warning: {len(long)} shipped rows are over max_len in the fallback spelling: {long[:10]}")
    consistency_warning(store, groups)
    print(f"{'asset':<34}{'entries':>8}")
    for asset, n in counts.items():
        print(f"{asset:<34}{n:>8}")
    print(f"{'total':<34}{sum(counts.values()):>8}")
    print("text source:", dict(sources))
    print("skipped rows:", dict(skipped))
    if errors:
        print(f"VALIDATION FAILED ({len(errors)}):")
        for e in errors[:50]:
            print("  " + e)
        raise SystemExit(1)
    print("validation OK")


if __name__ == "__main__":
    main()
