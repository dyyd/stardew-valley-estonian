"""Build a Content Patcher pack from the strings DB.

Usage: python -m sdvet.build --groups ui,items --out DIR [--db STRINGS_DB] [--content CONTENT_DIR] [--assets DIR]

Per row the shipped text is the reviewed ``final_text`` if any (a person's newest accept/pick/edit beats any machine
review, and flags, a person's too, never stop a row from shipping; ``Store.decision``), else the ``claude-opus-5-5``
candidate when it has no problems (or only ``untranslated``); otherwise the row is skipped and the game falls back to
English.
Typographic punctuation (dashes, curly quotes, ellipsis, no-break spaces) is replaced with ASCII (``normalise``)
because the game fonts cannot draw all of it.
Rows are reassembled per asset key against the ORIGINAL English asset in CONTENT_DIR:

- plain keys replace a string value (never an object/list value);
- ``#f<i>`` keys replace field i of a ``/`` (or ``^``) separated record, every other field kept byte-identical;
- ``#q<N>`` keys replace the N-th quoted dialogue segment of an event script, the rest kept byte-identical.

Records (``#f`` rows: hats, Quests, Monsters, NPCGiftTastes, TV/CookingChannel, Bundles, Boots, Achievements, ...)
are shipped as Content Patcher ``Fields`` edits that set only the translated field indexes, so the pack doesn't ship
vanilla non-text fields again and doesn't overwrite other mods' edits to them (``patch_edits``). Plain strings and
event scripts stay whole-entry ``Entries``: CP can't edit one quoted segment of a script.

The pack registers the ``et`` custom language (Data/AdditionalLanguages) and edits the BASE assets with
``"When": {"Language": "et"}``; one included data file per asset under ``assets/data/``.

Textures: ``pack_assets/textures.json`` (written by ``tools/make_textures.py``) lists the static images that
are copied to ``assets/``: the "EESTI" language-menu button (loaded as ``Mods/sdvet.EestiKeel/LanguageButton``,
always, because the menu is shown before the language is switched) and the Estonian title buttons / small
image patches (only when Language is et).
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import struct
from collections import Counter, defaultdict
from pathlib import Path

from sdvet.db import Store
from sdvet.extract import RECORD_SEP, TEXT_COMMANDS, _new_stats, asset_rows, group_of, script_segments

ENGINE = "claude-opus-5-5"
OK_PROBLEMS = {"untranslated"}
UNIQUE_ID = "sdvet.EestiKeel"
LANG = "et"
SMAPI_VERSION = "4.5.2"
CP_FORMAT = "2.9.0"
PACK_ASSETS = Path(__file__).parent / "pack_assets"
BUTTON_ASSET = f"Mods/{UNIQUE_ID}/LanguageButton"
DEFAULT_IMAGES = Path("/mnt/c/Users/dyydt/Dev/sdvet/content-unpacked")  # unpacked game content with PNGs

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


# Typographic punctuation the game fonts cannot draw (or draw only in some fonts): the SpriteFonts lack the en
# dash and SpriteText lacks the curly double quotes and the ellipsis (see tools/font_audit.py). Applied to every
# shipped text; the DB texts are fixed too (tools/apply_owner_notes_2.py), this is the safety net.
NORMALISE = {
    "–": "-", "—": "-", "‒": "-", "−": "-",  # en/em/figure dash, minus
    "„": '"', "“": '"', "”": '"', "«": '"', "»": '"',  # „ “ ” « »
    "’": "'", "‘": "'", "‚": "'",  # ’ ‘ ‚
    "…": "...",
    " ": " ", " ": " ", " ": " ", " ": " ",  # no-break / thin spaces
}
_NORMALISE_TABLE = str.maketrans(NORMALISE)


def normalise(text: str, key: str = "") -> str:
    """Replace typographic punctuation with plain ASCII. In an event-script segment (``#q`` key) a straight double
    quote would end the quoted text, so curly and unescaped straight double quotes become single quotes there
    (the English scripts quote with ' too; an escaped \\" is kept)."""
    if _KEY_SUFFIX.match(key) and _KEY_SUFFIX.match(key).group(2) == "q":
        text = re.sub(r'[„“”«»]|(?<!\\)"', "'", text)
    return text.translate(_NORMALISE_TABLE)


_NAME_DESC = re.compile(r"^([^_]*[a-z][^_]* [^_]*)_")  # "<Some> Farm_<description>"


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


def credits_skip(en: str, text: str) -> str | None:
    if en.startswith("[image]"):
        return "credits sprite command"
    if text == en:
        return "credits name"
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
    """The EditData edits for one asset: ``{"Entries": {key: value}, "Fields": {key: {"<index>": text}}}`` (empty
    parts left out). Records become Fields edits of only the fields that differ from the English; plain strings and
    event scripts are whole Entries. A record falls back to a whole entry when Fields can't express it exactly:
    the extractor's separator differs from CP's for the asset, or another Fields key differs from it only by case
    (CP groups Fields by entry key ignoring case)."""
    whole = assemble(asset, original, rows, skipped)
    records = {split_key(k)[0] for k, _ in rows if split_key(k)[1] == "f"} & set(whole)
    sep = RECORD_SEP.get(asset, "/")
    if sep != cp_field_sep(asset):
        records = set()
    folded = Counter(k.lower() for k in records)
    records = {k for k in records if folded[k.lower()] == 1}
    entries = {k: v for k, v in whole.items() if k not in records}
    fields = {}
    for k in sorted(records):
        old, new = original[k].split(sep), whole[k].split(sep)
        fields[k] = {str(i): n for i, (o, n) in enumerate(zip(old, new)) if o != n}
    return {part: v for part, v in (("Entries", entries), ("Fields", fields)) if v}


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
    }


def load_textures(assets: Path = PACK_ASSETS) -> list[dict]:
    """Entries of pack_assets/textures.json (see tools/make_textures.py)."""
    path = assets / "textures.json"
    if not path.exists():
        raise BuildError(f"{path} missing: run tools/make_textures.py")
    return json.loads(path.read_text(encoding="utf-8"))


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
    """Yield (row, text) for every row of `groups` that the pack ships, with the text exactly as shipped
    (normalised punctuation, credits fix). Skipped rows are counted in `skipped` by reason."""
    skipped = Counter() if skipped is None else skipped
    sources = Counter() if sources is None else sources
    for r in store.db.execute("SELECT id, asset, key, en, grp FROM strings ORDER BY asset, id"):
        grp = r["grp"] or group_of(r["asset"])
        if grp not in groups:
            continue
        text, reason = shipped_text(store, r)
        if text is None:
            skipped[reason] += 1
            continue
        sources[reason] += 1
        yield r, text


def shipped_text(store: Store, r) -> tuple[str | None, str]:
    """The text the pack ships for one row (a mapping with id, asset, key, en) and where it came from: (text,
    'reviewed'/'candidate'), or (None, why the row is skipped). Shared by ``shipped_rows`` and the review tool."""
    text, reason = choose(store, r["id"])
    if text is None:
        return None, reason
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


def collect(store: Store, content: Path, groups: set[str]):
    """Return ({asset: patch_edits(...)}, skipped Counter, sources Counter)."""
    skipped, sources = Counter(), Counter()
    per_asset: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for r, text in shipped_rows(store, groups, skipped, sources):
        per_asset[r["asset"]].append((r["key"], text))
    edits = {}
    for asset, rows in sorted(per_asset.items()):
        path = content / f"{asset}.json"
        if not path.exists():
            skipped["asset missing"] += len(rows)
            continue
        original = load_asset(content, asset)
        if not isinstance(original, dict):
            # e.g. Strings/credits is a JSON list; CP keys list entries differently, not handled yet
            skipped[f"{asset} is a list asset (not patched)"] += len(rows)
            continue
        patch = patch_edits(asset, original, rows, skipped)
        if patch:
            edits[asset] = patch
    return edits, skipped, sources


def write_pack(out: Path, edits: dict[str, dict], assets: Path = PACK_ASSETS) -> None:
    """edits: {asset: {"Entries": ..., "Fields": ...}} as made by ``patch_edits``."""
    textures = load_textures(assets)
    if out.exists():
        shutil.rmtree(out)
    (out / "assets" / "data").mkdir(parents=True)
    for t in textures:
        shutil.copyfile(assets / t["file"], out / "assets" / t["file"])
    changes = language_changes() + texture_changes(textures)
    for asset, parts in edits.items():
        rel = asset_file(asset)
        patch = {"Action": "EditData", "Target": asset, "When": {"Language": LANG}}
        patch.update({part: parts[part] for part in ("Entries", "Fields") if parts.get(part)})
        _dump(out / rel, {"Changes": [patch]})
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
    for ch in main["Changes"]:
        if ch["Action"] != "Include":
            continue
        for patch in json.loads((out / ch["FromFile"]).read_text(encoding="utf-8"))["Changes"]:
            asset = patch["Target"]
            if patch.get("When") != {"Language": LANG}:
                errors.append(f"{asset}: patch not conditioned on Language {LANG}")
            original = load_asset(content, asset)
            if "Fields" in patch:
                errors += validate_fields(asset, original, patch["Fields"], text_fields(content, asset))
                fields = patch["Fields"] if isinstance(patch["Fields"], dict) else {}
                overlap = set(fields) & set(patch.get("Entries") or {})
                errors += [f"{asset}/{k}: both an entry and a Fields edit" for k in sorted(overlap)]
                counts[asset] = counts.get(asset, 0) + len(fields)
            for k, v in (patch.get("Entries") or {}).items():
                if k not in original:
                    errors.append(f"{asset}/{k}: key not in English asset")
                elif not isinstance(original[k], str) or not isinstance(v, str):
                    errors.append(f"{asset}/{k}: non-string value")
                if isinstance(v, str) and "<x id=" in v:
                    errors.append(f"{asset}/{k}: leftover placeholder")
                elif (asset.startswith(("Data/Events/", "Data/Festivals/")) and isinstance(original.get(k), str)
                      and isinstance(v, str) and script_shape(v) != script_shape(original[k])):
                    errors.append(f"{asset}/{k}: event script structure changed")
            counts[asset] = counts.get(asset, 0) + len(patch.get("Entries") or {})
    return errors, counts


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m sdvet.build")
    ap.add_argument("--groups", required=True, help="comma-separated groups, e.g. ui,items")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--db", type=Path, default=Path("~/sdvet/work/strings.db").expanduser())
    ap.add_argument("--content", type=Path, default=Path(__file__).resolve().parents[2] / "content")
    ap.add_argument("--images", type=Path, default=DEFAULT_IMAGES,
                    help="unpacked game content with PNGs, to check image sizes (skipped if missing)")
    ap.add_argument("--assets", type=Path, default=PACK_ASSETS,
                    help="textures made by tools/make_textures.py (textures.json + PNGs)")
    a = ap.parse_args(argv)
    groups = {g.strip() for g in a.groups.split(",") if g.strip()}
    store = Store(a.db)
    edits, skipped, sources = collect(store, a.content, groups)
    write_pack(a.out, edits, a.assets)
    images = a.images if a.images.is_dir() else None
    if images is None:
        print(f"note: {a.images} not found, image sizes not checked against vanilla")
    errors, counts = validate(a.out, a.content, images)
    kept = kept_english_names(store, groups)
    if kept:
        print(f"warning: {len(kept)} shipped 'Name_Description' rows keep the English name: {kept[:10]}")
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
