"""Load the game's English text assets (plus official de/ru/fr lines) into the Store.

Usage: python -m sdvet.extract CONTENT_DIR STRINGS_DB

One row per translatable unit:
- plain string assets: every string value containing a letter, key = JSON key
  path joined with ``/`` (a literal ``/`` in a key is escaped as ``\\/``);
- event and festival scripts: every text argument of a dialogue command
  (``speak "..."``, ``message "..."``, ``quickQuestion #...`` ...), key
  ``<scriptkey>#q<N>``; other languages are aligned by segment index. The same goes for the few event scripts
  stored as one value of a string asset (``is_embedded_script``: Skull Cavern, Ginger Island, forest pylon), key
  ``<keypath>#q<N>``;
- ``/``-separated record assets (Data/Monsters, hats, Quests ...): only the
  fields German usually translates, key ``<recordkey>#f<index>``
  (Data/Achievements is the same but ``^``-separated).
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from sdvet.db import Store
from sdvet.mask import mask

LANGS = {"de": "de-DE", "ru": "ru-RU", "fr": "fr-FR"}
GROUPS = ["ui", "items", "dialogue", "events", "mail", "maps", "other"]
SKIP_ASSETS = {"Data/CraftingRecipes", "Data/CookingRecipes"}
_LANG_FILE = re.compile(r"\.[a-z]{2}-[A-Z]{2}\.json$")
_LETTER = re.compile(r"[^\W\d_]")

# --- grouping ------------------------------------------------------------------

_ITEMS = {"Strings/Objects", "Strings/BigCraftables", "Strings/Tools", "Strings/Weapons", "Strings/Furniture",
          "Strings/Shirts", "Strings/Pants", "Data/hats", "Data/Boots"}
_DIALOGUE = {"Strings/Characters", "Data/ExtraDialogue", "Data/EngagementDialogue"}
_MAIL = {"Data/mail", "Data/SecretNotes"}
_MAPS = {"Strings/StringsFromMaps", "Strings/Locations"}
# Journal text (quest titles/descriptions/objectives, special orders) is seen from day 1: shipped with the UI.
_UI_DATA = {"Data/Quests"}


def group_of(asset: str) -> str:
    if asset in _ITEMS:
        return "items"
    if asset in _DIALOGUE or asset.startswith(("Characters/Dialogue/", "Strings/schedules/")):
        return "dialogue"
    if asset.startswith(("Data/Events/", "Data/Festivals/")):
        return "events"
    if asset in _MAIL or asset.startswith("Data/TV/"):
        return "mail"
    if asset in _MAPS:
        return "maps"
    if asset.startswith("Strings/") or asset in _UI_DATA:
        return "ui"
    return "other"


def asset_speaker(asset: str) -> str | None:
    for prefix in ("Characters/Dialogue/", "Strings/schedules/"):
        if asset.startswith(prefix):
            name = asset[len(prefix):].split("/")[-1]
            name = name.removeprefix("MarriageDialogue")
            return name or None
    return None


def has_letter(text: str) -> bool:
    return bool(_LETTER.search(text))


def esc(key) -> str:
    return str(key).replace("/", "\\/")


def flatten(data, prefix: str = ""):
    """Yield (key path, string) for every string leaf."""
    if isinstance(data, str):
        yield prefix, data
        return
    items = data.items() if isinstance(data, dict) else enumerate(data) if isinstance(data, list) else ()
    for k, v in items:
        yield from flatten(v, f"{prefix}/{esc(k)}" if prefix else esc(k))


# --- event scripts ---------------------------------------------------------------

TEXT_COMMANDS = {"speak", "textAboveHead", "message", "question", "splitSpeak", "spriteText", "end"}
_SPEAKER_ARG = {"speak": 1, "textAboveHead": 1, "splitSpeak": 1}


@dataclass(frozen=True)
class Segment:
    text: str
    command: str
    speaker: str | None


def _commands(script: str) -> list[str]:
    """Split a script into commands at '/', '(break)' and '\\' outside double quotes."""
    out, cur, quoted, i = [], [], False, 0
    while i < len(script):
        c = script[i]
        if quoted and c == "\\" and script[i + 1:i + 2] == '"':
            cur.append('\\"')
            i += 2
            continue
        if c == '"':
            quoted = not quoted
        elif not quoted and (c in "/\\" or script.startswith("(break)", i)):
            out.append("".join(cur))
            cur = []
            i += 7 if c == "(" else 1
            continue
        cur.append(c)
        i += 1
    out.append("".join(cur))
    return out


_QUOTED = re.compile(r'"((?:\\"|[^"])*)"')


def script_segments(script: str) -> list[Segment]:
    segs: list[Segment] = []
    for cmd in _commands(script):
        cmd = cmd.strip()
        words = cmd.split(" ")
        name = words[0]
        if name == "quickQuestion":
            text = cmd[len(name):].strip()
            if has_letter(text):
                segs.append(Segment(text, name, None))
            continue
        if name not in TEXT_COMMANDS:
            continue
        speaker = None
        if name in _SPEAKER_ARG and len(words) > 1:
            speaker = words[1]
        elif name == "end" and len(words) > 2 and words[1].startswith("dialogue"):
            speaker = words[2]
        for m in _QUOTED.finditer(cmd):
            segs.append(Segment(m.group(1), name, speaker))
    return segs


# --- assets ----------------------------------------------------------------------


def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _lang_data(root: Path, asset: str) -> dict:
    out = {}
    for lang, suffix in LANGS.items():
        p = root / f"{asset}.{suffix}.json"
        if p.exists():
            out[lang] = _load(p)
    return out


def _lang_flat(langs: dict) -> dict[str, dict[str, str]]:
    return {lang: dict(flatten(d)) for lang, d in langs.items()}


# An event script stored as one value of a string asset (Strings/Locations, Data/ExtraDialogue, Strings/1_6_Strings):
# a whole script ("<music>/<x> <y>/farmer <x> <y> <dir>...") or a script tail the game appends ("pause <ms>/...").
_SCRIPT_HEAD = re.compile(r"^[\w-]+/-?\d+ -?\d+/farmer -?\d+ -?\d+ \d|^pause \d+/")


def is_embedded_script(text: str) -> bool:
    """A string-asset value that is an event script with dialogue: extracted and rebuilt per ``#q`` segment."""
    return bool(_SCRIPT_HEAD.match(text)) and bool(script_segments(text))


def _plain_rows(asset, en, langs, grp, speaker, stats):
    flat = _lang_flat(langs)
    for key, text in flatten(en):
        if is_embedded_script(text):
            others = {lang: f.get(key) for lang, f in flat.items()}
            yield from _script_rows(asset, key, text, others, grp, stats)
        elif has_letter(text):
            sources = {lang: f[key] for lang, f in flat.items() if isinstance(f.get(key), str)}
            yield dict(asset=asset, key=key, en=text, sources=sources, speaker=speaker, grp=grp)


def _script_rows(asset, key, script, lang_scripts, grp, stats):
    segs = script_segments(script)
    if not segs:
        return
    aligned = {}
    for lang, other in lang_scripts.items():
        if not isinstance(other, str):
            continue
        osegs = script_segments(other)
        if len(osegs) == len(segs):
            aligned[lang] = osegs
        elif lang == "de":
            stats["misaligned"] += len(segs)
    for n, seg in enumerate(segs):
        sources = {lang: o[n].text for lang, o in aligned.items()}
        yield dict(asset=asset, key=f"{key}#q{n}", en=seg.text, sources=sources, speaker=seg.speaker, grp=grp)


_NPC_KEY = re.compile(r"^([A-Z][A-Za-z]*)(?:_|$)")


def _event_rows(asset, en, langs, grp, stats):
    festival = asset.startswith("Data/Festivals/")
    for k, v in en.items():
        if not isinstance(v, str):
            continue
        key = esc(k)
        others = {lang: d.get(k) for lang, d in langs.items() if isinstance(d, dict)}
        if festival and "/" not in v:
            if k.lower().startswith("shop") or not has_letter(v):
                continue
            m = _NPC_KEY.match(k)
            sources = {lang: o for lang, o in others.items() if isinstance(o, str)}
            yield dict(asset=asset, key=key, en=v, sources=sources, speaker=m.group(1) if m else None, grp=grp)
        else:
            yield from _script_rows(asset, key, v, others, grp, stats)


RECORD_ASSETS = {"Data/Monsters", "Data/hats", "Data/Boots", "Data/Bundles", "Data/NPCGiftTastes", "Data/Quests",
                 "Data/Achievements"}
RECORD_SEP = {"Data/Achievements": "^"}  # default "/"


def _is_record_asset(asset, en) -> bool:
    if not isinstance(en, dict) or not en:
        return False
    if asset in RECORD_ASSETS:
        return True
    vals = [v for v in en.values() if isinstance(v, str)]
    return len(vals) == len(en) and sum("/" in v for v in vals) * 2 > len(vals)


def _record_rows(asset, en, langs, grp):
    sep = RECORD_SEP.get(asset, "/")
    split = {k: v.split(sep) for k, v in en.items() if isinstance(v, str) and sep in v}
    lang_split = {lang: {k: v.split(sep) for k, v in d.items() if isinstance(v, str)}
                  for lang, d in langs.items() if isinstance(d, dict)}
    de = lang_split.get("de", {})
    # vote per field index: does German usually differ?
    seen, differ = Counter(), Counter()
    for k, fields in split.items():
        dfields = de.get(k)
        if dfields is None or len(dfields) != len(fields):
            continue
        for i, f in enumerate(fields):
            if has_letter(f):
                seen[i] += 1
                differ[i] += dfields[i] != f
    if de:
        wanted = {i for i in seen if differ[i] * 2 > seen[i]}
    else:  # no German to vote with: keep every lettered field
        wanted = {i for fields in split.values() for i, f in enumerate(fields) if has_letter(f)}
    for k, fields in split.items():
        for i, f in enumerate(fields):
            if i not in wanted or not has_letter(f):
                continue
            sources = {}
            for lang, ls in lang_split.items():
                lf = ls.get(k)
                if lf is not None and len(lf) == len(fields):
                    sources[lang] = lf[i]
            yield dict(asset=asset, key=f"{esc(k)}#f{i}", en=f, sources=sources, speaker=None, grp=grp)


def asset_rows(root: Path, asset: str, stats: dict):
    en = _load(root / f"{asset}.json")
    langs = _lang_data(root, asset)
    grp = group_of(asset)
    if asset.startswith(("Data/Events/", "Data/Festivals/")) and isinstance(en, dict):
        yield from _event_rows(asset, en, langs, grp, stats[grp])
    elif asset.startswith("Data/") and _is_record_asset(asset, en):
        yield from _record_rows(asset, en, langs, grp)
    else:
        yield from _plain_rows(asset, en, langs, grp, asset_speaker(asset), stats[grp])


def english_assets(root: Path) -> list[str]:
    root = Path(root)
    out = []
    for p in root.rglob("*.json"):
        if _LANG_FILE.search(p.name):
            continue
        out.append(p.relative_to(root).with_suffix("").as_posix())
    return sorted(a for a in out if a not in SKIP_ASSETS)


def word_count(text: str) -> int:
    masked, _ = mask(text)
    masked = re.sub(r'<x id="\d+"/>', " ", masked)
    return sum(1 for w in masked.split() if has_letter(w))


def _new_stats() -> dict:
    return defaultdict(lambda: Counter(rows=0, words=0, de=0, ru=0, misaligned=0))


def extract(root: str | Path, store: Store) -> dict:
    """Load every English asset under root into store; return per-group stats."""
    root = Path(root)
    stats = _new_stats()

    def rows():
        for asset in english_assets(root):
            for r in asset_rows(root, asset, stats):
                s = stats[r["grp"]]
                s["rows"] += 1
                s["words"] += word_count(r["en"])
                s["de"] += "de" in r["sources"]
                s["ru"] += "ru" in r["sources"]
                yield r

    store.bulk_upsert(rows())
    return stats


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2:
        sys.exit("usage: python -m sdvet.extract CONTENT_DIR STRINGS_DB")
    stats = extract(argv[0], Store(argv[1]))
    cols = ["rows", "words", "de", "ru", "misaligned"]
    print(f"{'group':<10}" + "".join(f"{c:>12}" for c in cols))
    total = Counter()
    for g in GROUPS:
        s = stats[g]
        total.update(s)
        print(f"{g:<10}" + "".join(f"{s[c]:>12}" for c in cols))
    print(f"{'total':<10}" + "".join(f"{total[c]:>12}" for c in cols))


if __name__ == "__main__":
    main()
