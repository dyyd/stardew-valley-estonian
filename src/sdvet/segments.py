"""Recurring phrases: the same English segment must read the same in Estonian everywhere (issue: segment consistency).

    uv run python -m sdvet.segments report [--db ~/sdvet/work/strings.db] [--out ~/sdvet/work] [--min-count 3]
    uv run python -m sdvet.segments apply-phrases [--db ...] [--reviewer owner-decision] [--dry]
    uv run python -m sdvet.segments promote "<English segment>" [--et "<Estonian>"] [--id slug]
    uv run python -m sdvet.segments export-decisions [--db ...]

``sdvet.consistency`` groups rows whose *whole* English is the same. This module looks inside rows:

1. **Segments.** Each row's English is split at the dialogue separators (``#$b#``, ``#$e#``, ``#``, ``|``, ``^``
   outside a ``${...}$`` gender switch, line breaks, the mail title ``[#]``) and each part into sentences. The
   Estonian is split the same way; a part (sentence) is paired with its Estonian only when both sides have the same
   separators (sentence count), so a pairing is never a guess. A segment's key (``en_key``) is its English with the
   structural codes dropped, runtime inserts kept as tokens, lower case, punctuation and spacing ignored.
2. **Groups.** Segments with the same key across all shipped rows form a group; a group whose Estonian (``vkey``:
   letters, digits and inserts only, lower case) differs is a finding (kind ``segment``). Groups whose members are
   all whole rows are left to the identical-lines check. Short segments are skipped (``significant``), and dialogue
   and event lines may legitimately vary by context, so a group with no member outside them is reported as
   ``dialogue`` (listed, not counted as a problem); every other group is ranked by its best category:
   ``image``, ``ui``, ``items``, ``mail``, ``maps``, ``other``.
3. **Images.** An image row (group ``image``, ``sdvet.images_sync``) joins every group whose key its English contains
   as whole words, and each of its lines is a group key of its own; a text segment joins an image line's group when
   it contains a sentence-like line (three words or more, or ending in . ! ?) — a slogan in a dialogue line. Such
   members match a variant when the variant's letters occur in their Estonian (line breaks and capitals ignored);
   none: ``not found``.
4. **Decided phrases.** ``data/phrases.json`` entries (``en`` and ``also_en``) and multi-word glossary decisions fix
   the Estonian of their group: a member without it is a finding even when all members agree. A canonical text the
   owner picked in the review tool (``consistency_decisions``) does the same.
5. **Near duplicates** (``near``, listed separately and ranked, never a problem): the same English but for numbers;
   segments whose English is at least ``NEAR_RATIO`` similar while their Estonian is much less similar; and image
   rows whose English is similar but whose Estonian differs (the fishing tutorial's mouse and touch copies).
6. **Phrase candidates**: segments in at least ``--min-count`` rows, or in both an image and the text, that
   ``data/phrases.json`` does not list yet: ``promote`` adds one.

Explanations. A group is explained when ``data/consistency_accepted.json`` has an entry with its ``segment`` key whose
``rows`` include every member, when the owner marked it OK to differ in the review tool (``consistency_decisions``,
action ``accept``), or when its only differing members are image rows with an open change request (the image is
waiting for its new lettering).

Applying a canonical text (``apply_canonical``): every text member gets the canonical Estonian spliced in place of its
segment (codes carried over by placeholder, the row's own edge punctuation kept), checked like a save in the review
tool and stored as a person's edit (reviewer ``owner-review`` from the tool, ``owner-decision`` for decisions recorded
in ``data/phrases.json`` by ``apply-phrases``). Image members are read-only: they get a change request in the Images
tab's feedback (``image_feedback``, action ``changes``) unless their Estonian already has the text.

The reports quote game text, so they are written outside the repo (``--out``): ``segments.txt`` (findings by
category), ``segments.tsv`` (one line per member), ``near.tsv`` and ``phrase_candidates.tsv``.
"""

from __future__ import annotations

import argparse
import difflib
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from sdvet.db import IMAGE_GROUP
from sdvet.mask import _PATTERNS, _TOKEN_RE

ROOT = Path(__file__).resolve().parents[2]
PHRASES = ROOT / "data" / "phrases.json"
DECISIONS = ROOT / "data" / "glossary_decisions.json"
ACCEPTED = ROOT / "data" / "consistency_accepted.json"
WORK = Path("~/sdvet/work").expanduser()

# Categories, most visible first; a group's category is its best member's. Dialogue and events vary by context.
CATEGORIES = ("image", "ui", "items", "mail", "maps", "other", "events", "dialogue")
CONTEXTUAL = {"events", "dialogue"}
# Characters speaking outside the dialogue and event groups: what they say may vary by context like dialogue does
SPEECH_ASSETS = ("Data/NPCGiftTastes", "Data/TV/", "Strings/Characters", "Strings/schedules/", "Strings/MovieReactions",
                 "Strings/SimpleNonVillagerDialogues", "Data/ExtraDialogue", "Data/Festivals/", "Strings/Lexicon",
                 "Characters/", "Data/Events/", "Data/Quests", "Strings/SpecialOrderStrings")
SPEECH_KEYS = ("NPC.cs", "Event.cs", "GrandpaStory", "Utility.cs", "MovieReaction", "TV.cs")
_SPEECH_CODE = re.compile(r"#\$[a-z]#|\$(?:[a-z]|\d+)(?![A-Za-z0-9])|#q\d|\$\{")


def speech(asset: str, key: str, en: str) -> bool:
    """A character's line (dialogue codes, an event script, a speech asset): it may vary by context."""
    return (asset.startswith(SPEECH_ASSETS) or key.startswith(SPEECH_KEYS) or "#q" in key
            or bool(_SPEECH_CODE.search(en)))
NEAR_RATIO = 0.85  # English similarity for a near-duplicate pair
NEAR_GAP = 0.25  # ... reported when the Estonian similarity is this much lower
IMAGE_NEAR_RATIO = 0.75

SCHEMA = """
CREATE TABLE IF NOT EXISTS consistency_decisions (
    id INTEGER PRIMARY KEY,
    group_key TEXT NOT NULL,   -- "seg:<en_key>" (sdvet.segments) or "line:<line_key>" (identical lines)
    action TEXT NOT NULL,      -- canonical | accept | phrase | reopen
    text TEXT,                 -- canonical/phrase: the Estonian chosen
    en TEXT,                   -- the English segment, as shown
    rows TEXT NOT NULL DEFAULT '[]',     -- JSON list of "asset:key" of the members when decided
    reason TEXT,
    applied TEXT,              -- JSON {"edited": [row ids], "image_requests": [image_feedback ids]}
    reviewer TEXT,
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS consistency_decisions_key ON consistency_decisions(group_key);
"""


def ensure_schema(db) -> None:
    db.executescript(SCHEMA)


# --- splitting ------------------------------------------------------------------------------------------------

_SEP_TEXTS = {"#", "|", "^", "\n", "[#]"}
_SEP_RE = re.compile(r"#\$[a-z]#")
_KIND = [k for k, _ in _PATTERNS]
# a sentence ends at . ! ? … (closing quotes/brackets may follow) before a space and a capital, digit, quote or code
_SENT = re.compile(r"(?<=[.!?…])[\"”“'’)\]]*\s+(?=[\"„“'(\[]?[A-ZÕÄÖÜŠŽ0-9@{%$<])")
_ABBREV = re.compile(r"(?:\b(?:Mr|Mrs|Ms|Dr|St|Jr|Sr|vs|etc|Co|Inc|Lt|Krit|nt|jne|nr|hr|pr|lk|u|vt|Mt|No|tn)|\b[A-Z])\.$")


@dataclass(frozen=True)
class Span:
    start: int
    end: int
    level: str  # row | part | sentence


_CODE_CHARS = re.compile(r"[#$%@{}\[\]^|<=~\n]")


def _tokens(text: str):
    """(start, end, text, kind) of the game codes in `text` (``sdvet.mask``'s patterns)."""
    if not _CODE_CHARS.search(text):
        return
    for m in _TOKEN_RE.finditer(text):
        yield m.start(), m.end(), m.group(0), _KIND[int(m.lastgroup[1:])]


def parts(text: str) -> tuple[list[tuple[int, int]], list[str]]:
    """The spans between separators, and the separators in order (``^`` inside ``${...}$`` is not one)."""
    spans, seps, pos, depth = [], [], 0, 0
    for s, e, tok, _ in _tokens(text):
        if tok == "${":
            depth += 1
        elif tok == "}$":
            depth = max(0, depth - 1)
        if _SEP_RE.fullmatch(tok) or (tok in _SEP_TEXTS and not (tok == "^" and depth)):
            spans.append((pos, s))
            seps.append(tok)
            pos = e
    spans.append((pos, len(text)))
    return spans, seps


def sentences(text: str, start: int, end: int) -> list[tuple[int, int]]:
    """Sentence spans inside text[start:end] (not split after an abbreviation)."""
    out, pos = [], start
    for m in _SENT.finditer(text, start, end):
        if _ABBREV.search(text[pos:m.start()]):
            continue
        out.append((pos, m.start()))
        pos = m.end()
    out.append((pos, end))
    return out


def _trim(text: str, s: int, e: int) -> tuple[int, int]:
    while s < e and text[s].isspace():
        s += 1
    while e > s and text[e - 1].isspace():
        e -= 1
    return s, e


def segment_spans(text: str) -> list[list[tuple[int, int]]]:
    """Per part (in separator order), its sentence spans (trimmed)."""
    ps, _ = parts(text)
    return [[_trim(text, a, b) for a, b in sentences(text, s, e)] for s, e in ps]


def paired(en: str, et: str) -> list[tuple[str, str | None, tuple[int, int] | None, str]]:
    """The English segments of a row with their Estonian: (en segment, et segment or None, et span or None, level).
    A part is paired only when both texts have the same separators in the same order; a sentence only when its part
    has as many sentences on both sides. A row of one part and one sentence is one ``row`` segment."""
    en_parts, en_seps = parts(en)
    et_parts, et_seps = parts(et) if et is not None else ([], None)
    en_sent = [[_trim(en, a, b) for a, b in sentences(en, s, e)] for s, e in en_parts]
    one = len(en_parts) == 1 and len(en_sent[0]) == 1
    out = []
    same = et is not None and en_seps == et_seps
    for i, (s, e) in enumerate(en_parts):
        es = ets = None
        if same:
            ets = _trim(et, *et_parts[i])
            es = et[ets[0]:ets[1]]
        ps, pe = _trim(en, s, e)
        out.append((en[ps:pe], es, ets, "row" if one else "part"))
        if one or len(en_sent[i]) < 2:
            continue
        et_sent = [_trim(et, a, b) for a, b in sentences(et, *et_parts[i])] if same else []
        ok = len(et_sent) == len(en_sent[i])
        for j, (a, b) in enumerate(en_sent[i]):
            span = et_sent[j] if ok else None
            out.append((en[a:b], et[span[0]:span[1]] if span else None, span, "sentence"))
    return out


# --- keys -----------------------------------------------------------------------------------------------------

_NONWORD = re.compile(r"[^\w\s]+")
_SPACES = re.compile(r"\s+")


def _insert(tok: str) -> str:
    return " ins" + (re.sub(r"\W", "", tok).lower() or "at") + " "


def _plain(text: str) -> str:
    """Structural codes dropped, inserts as word tokens (``@`` -> ``insat``, ``{0}`` -> ``ins0``)."""
    out, pos = [], 0
    for s, e, tok, kind in _tokens(text):
        out.append(text[pos:s])
        out.append(_insert(tok) if kind == "insert" else " ")
        pos = e
    out.append(text[pos:])
    return "".join(out)


def en_key(text: str) -> str:
    """Grouping key of an English segment: no codes but the inserts, lower case, no punctuation, single spaces."""
    return _SPACES.sub(" ", _NONWORD.sub(" ", _plain(text).replace("_", " ").lower())).strip()


def vkey(text: str | None) -> str:
    """Comparison key of an Estonian text: letters, digits and inserts only, lower case (image line breaks, case
    and punctuation do not make two variants)."""
    if not text:
        return ""
    return "".join(c for c in _plain(text).lower() if c.isalnum())


def same_form(a: str | None, b: str | None) -> bool:
    """Two variant keys are one variant when they differ only in an ending of up to three letters (an Estonian case
    ending: "stardewvalley" / "stardewvalleyst")."""
    if a == b:
        return True
    if not a or not b:
        return False
    cp = len(_common_prefix(a, b))
    return cp >= 4 and max(len(a), len(b)) - cp <= 3


def _common_prefix(a: str, b: str) -> str:
    i = 0
    while i < min(len(a), len(b)) and a[i] == b[i]:
        i += 1
    return a[:i]


def contains_form(have: str, want: str) -> bool:
    """`have` (letters) contains `want`, allowing its last two letters to change (a case ending)."""
    return bool(want) and (want in have or (len(want) > 6 and want[:-2] in have))


def letters(text: str) -> str:
    return "".join(c for c in (text or "").lower() if c.isalnum())


def number_key(key: str) -> str:
    return re.sub(r"\d+", "#", key)


def significant(key: str, contextual: bool) -> bool:
    """Long enough to compare: two words (three in a character's line). Inserts do not count as words; a single word
    is a term (the glossary check) or a whole label (the identical-lines check)."""
    words = [w for w in key.split() if not w.startswith("ins")]
    return len(words) >= (3 if contextual else 2)


def sentence_like(en: str) -> bool:
    """A slogan or tagline rather than a name: two words or more and sentence punctuation ("Join us. Thrive."). Names
    and titles inflect inside a sentence, so only these are looked for inside longer lines."""
    words = [w for w in en_key(en).split() if not w.startswith("ins")]
    return len(words) >= 2 and bool(re.search(r"[.!?](?:\s|$)", en.strip()))


IMAGE_LINE = re.compile(r"\s*/\s*")


def image_lines(en: str) -> list[str]:
    return [x for x in IMAGE_LINE.split(en or "") if x.strip()]


def image_join(et: str | None) -> str:
    """An image text with its line breaks as spaces (hyphenated words joined)."""
    return re.sub(r"\s+", " ", IMAGE_LINE.sub(" ", re.sub(r"-\s*/\s*", "", et or ""))).strip()


# --- the check ------------------------------------------------------------------------------------------------


@dataclass
class Member:
    id: int
    asset: str
    key: str
    grp: str
    en: str  # the row's English
    et: str | None  # the row's shipped Estonian
    seg_en: str
    seg_et: str | None
    span: tuple[int, int] | None  # of seg_et in et
    level: str  # row | part | sentence | image | contains
    vkey: str | None = None  # the variant it has (None: not found / not paired)
    exact: bool = True  # its segment is the group's whole key (else it contains it)
    status: str | None = None  # image rows: the Images tab status
    seg_key: str = ""  # en_key(seg_en), computed once
    speech: bool = False  # a character's line (``speech``): compared only with other speech

    @property
    def context(self) -> str:
        """The member's category for ranking: its row group, or "dialogue" for a character's line."""
        return "dialogue" if self.speech and self.grp not in CONTEXTUAL else self.grp

    @property
    def image(self) -> bool:
        return self.grp == IMAGE_GROUP

    @property
    def place(self) -> str:
        return self.key if self.image else f"{self.asset}:{self.key}"

    def brief(self) -> dict:
        return {"id": self.id, "asset": self.asset, "key": self.key, "group": self.grp, "image": self.image,
                "place": self.place, "en": self.en, "et": self.et, "seg_en": self.seg_en, "seg_et": self.seg_et,
                "level": self.level, "vkey": self.vkey, "exact": self.exact, "status": self.status}


@dataclass
class Group:
    key: str  # en_key
    en: str  # the English as shown (the most common segment text)
    members: list[Member] = field(default_factory=list)
    expected: str | None = None  # decided Estonian (phrase, glossary, owner's canonical)
    expected_from: str | None = None
    explained: str | None = None
    category: str = "other"

    @property
    def gid(self) -> str:
        return "seg:" + self.key

    def variants(self) -> list[dict]:
        """[{vkey, text, count, ids}], most common first; ``text``: the most common Estonian of the variant."""
        by: dict[str | None, list[Member]] = defaultdict(list)
        for m in self.members:
            if m.et is None:
                continue
            by[m.vkey].append(m)
        out = []
        for k, ms in by.items():
            texts = Counter((m.seg_et or "").strip() for m in ms if m.exact and m.seg_et and not m.image)
            texts = texts or Counter(image_join(m.seg_et if m.exact else None) or "" for m in ms if m.exact)
            text = texts.most_common(1)[0][0] if texts and k is not None else None
            out.append({"vkey": k, "text": text, "count": len({m.id for m in ms}), "ids": sorted({m.id for m in ms}),
                        "found": k is not None})
        out.sort(key=lambda v: (not v["found"], -v["count"], v["text"] or ""))
        return out

    def majority(self) -> dict | None:
        if self.expected:
            return {"vkey": vkey(self.expected), "text": self.expected, "decided": self.expected_from}
        vs = [v for v in self.variants() if v["found"] and v["text"]]
        return vs[0] if vs else None

    def deviants(self) -> list[Member]:
        """Members whose Estonian is not the expected one (decided) or, undecided, every member with a variant when
        the group has more than one. An image that shows several texts and none of the variants ("not found") is
        never a deviant: it may say something else there. In a word-rule group every member breaks the rule."""
        if self.key.startswith("rule "):
            return [m for m in self.members if m.et is not None]
        live = [m for m in self.members if m.et is not None and m.status != "keep"]
        if self.expected:
            want = vkey(self.expected)
            out = []
            for m in live:
                if m.vkey is not None:
                    if not same_form(m.vkey, want):
                        out.append(m)
                elif not contains_form(letters(_plain(m.et)), want):
                    out.append(m)  # an image or a longer line with the English but without the decided text
            return out
        counted = [m for m in live if m.vkey is not None]
        plain = [m for m in counted if not m.speech]
        if len({m.id for m in plain}) >= 2:  # labels, tooltips, signs: compared with each other, not with speech
            counted = plain
        elif plain:  # one label and some speech ("Crab Cakes!" on TV): context, listed with dialogue
            counted = [m for m in counted if m.speech] + plain
        return counted if len({m.vkey for m in counted}) > 1 else []

    def rows(self) -> list[str]:
        return sorted({m.place for m in self.members})

    def to_json(self) -> dict:
        return {"gid": self.gid, "kind": "segment", "en": self.en, "key": self.key, "category": self.category,
                "expected": self.expected, "expected_from": self.expected_from, "explained": self.explained,
                "variants": self.variants(), "majority": self.majority(),
                "members": [m.brief() for m in self.members], "deviants": sorted({m.id for m in self.deviants()})}


@dataclass
class Near:
    kind: str  # numbers | similar | image
    score: float
    category: str
    a: Member
    b: Member
    en_ratio: float
    et_ratio: float

    def to_json(self) -> dict:
        return {"kind": self.kind, "score": round(self.score, 3), "category": self.category,
                "en_ratio": round(self.en_ratio, 3), "et_ratio": round(self.et_ratio, 3),
                "a": self.a.brief(), "b": self.b.brief()}


@dataclass
class SegmentReport:
    groups: list[Group] = field(default_factory=list)  # inconsistent groups (explained or not)
    near: list[Near] = field(default_factory=list)
    candidates: list[dict] = field(default_factory=list)
    n_groups: int = 0  # groups compared

    def problems(self) -> list[Group]:
        return [g for g in self.groups if not g.explained and g.category not in CONTEXTUAL]

    def dialogue(self) -> list[Group]:
        return [g for g in self.groups if not g.explained and g.category in CONTEXTUAL]

    def counts(self) -> dict[str, dict[str, int]]:
        """Per category: open findings, explained, near duplicates."""
        out = {c: {"open": 0, "explained": 0, "near": 0} for c in CATEGORIES}
        for g in self.groups:
            out[g.category]["explained" if g.explained else "open"] += 1
        for n in self.near:
            out[n.category]["near"] += 1
        return {c: v for c, v in out.items() if any(v.values())}

    def summary(self) -> str:
        c = self.counts()
        cats = ", ".join(f"{k} {v['open']}" for k, v in c.items() if v["open"] and k not in CONTEXTUAL)
        return (f"segments: {len(self.problems())} inconsistent recurring segments outside dialogue"
                f" ({cats or 'none'}); {len(self.dialogue())} in dialogue/events only (listed);"
                f" {sum(1 for g in self.groups if g.explained)} explained; {len(self.near)} near duplicates;"
                f" {len(self.candidates)} phrase candidates; {self.n_groups} recurring segments compared")

    def write(self, out: Path) -> list[Path]:
        out.mkdir(parents=True, exist_ok=True)
        one = lambda s: str(s if s is not None else "").replace("\t", " ").replace("\n", "↵")  # noqa: E731
        files = [out / "segments.txt", out / "segments.tsv", out / "near.tsv", out / "phrase_candidates.tsv"]
        order = {c: i for i, c in enumerate(CATEGORIES)}
        groups = sorted(self.groups, key=lambda g: (bool(g.explained), order[g.category], -len(g.members)))
        with open(files[0], "w", encoding="utf-8") as f:
            f.write(self.summary() + "\n\nper category (open / explained / near):\n")
            for k, v in self.counts().items():
                f.write(f"  {k:<9}{v['open']:>5}{v['explained']:>5}{v['near']:>5}\n")
            for g in groups:
                tag = f"explained: {g.explained}" if g.explained else "OPEN"
                f.write(f"\n[{g.category}] {g.en!r} ({tag})"
                        + (f" decided {g.expected!r} ({g.expected_from})" if g.expected else "") + "\n")
                for v in g.variants():
                    f.write(f"  {v['text']!r} ×{v['count']}\n" if v["found"] else f"  (not found) ×{v['count']}\n")
                for m in g.members:
                    f.write(f"    #{m.id} {m.place} [{m.level}]: {one(m.seg_et if m.exact else m.et)}\n")
        with open(files[1], "w", encoding="utf-8") as f:
            f.write("category\tgroup\texplained\texpected\tid\tplace\tlevel\tvariant\tseg_en\tseg_et\n")
            for g in groups:
                for m in g.members:
                    f.write("\t".join(one(x) for x in (g.category, g.en, g.explained, g.expected, m.id, m.place,
                                                         m.level, m.vkey, m.seg_en, m.seg_et)) + "\n")
        with open(files[2], "w", encoding="utf-8") as f:
            f.write("kind\tscore\tcategory\ten_ratio\tet_ratio\ta\ta_en\ta_et\tb\tb_en\tb_et\n")
            for n in self.near:
                f.write("\t".join(one(x) for x in (n.kind, f"{n.score:.3f}", n.category, f"{n.en_ratio:.2f}",
                                                     f"{n.et_ratio:.2f}", n.a.place, n.a.seg_en, n.a.seg_et,
                                                     n.b.place, n.b.seg_en, n.b.seg_et)) + "\n")
        with open(files[3], "w", encoding="utf-8") as f:
            f.write("rows\timages\tcategory\tconsistent\ten\tet\n")
            for c in self.candidates:
                f.write("\t".join(one(x) for x in (c["rows"], c["images"], c["category"], c["consistent"],
                                                     c["en"], c["et"])) + "\n")
        return files


def _category(members) -> str:
    """The best category of the members that are not speech, else "dialogue"/"events"."""
    order = {c: i for i, c in enumerate(CATEGORIES)}
    plain = [m for m in members if not m.speech]
    pool = plain or list(members)
    return min((m.context if m.context in order else "other" for m in pool), key=lambda c: order[c],
               default="other")


def load_phrases(path: Path = PHRASES) -> list[dict]:
    return json.loads(Path(path).read_text(encoding="utf-8"))["phrases"] if Path(path).exists() else []


def load_rules(path: Path = PHRASES) -> list[dict]:
    """The word rules of data/phrases.json (``rules``): an English action word whose Estonian must not be a given
    word, e.g. Press/Hold -> Vajuta, never Klõpsa (that is a mouse click)."""
    return json.loads(Path(path).read_text(encoding="utf-8")).get("rules", []) if Path(path).exists() else []


def rule_hits(rule: dict, en: str, et: str | None) -> str | None:
    """The wrong Estonian word when the row breaks the rule: its English has one of ``en_words`` (whole words, any
    case), none of ``unless_en``, and its Estonian a word starting with one of ``et_wrong`` (any case)."""
    if not et:
        return None
    low = _plain(en).lower()
    if not any(re.search(rf"(?<![\w-]){re.escape(w)}(?![\w-])", low) for w in rule["en_words"]):
        return False
    if any(u in low for u in rule.get("unless_en", [])):
        return None
    wrong = tuple(x.lower() for x in rule["et_wrong"])
    return next((w for w in re.findall(r"[^\W\d_]+", et.lower()) if w.startswith(wrong)), None)


def decided_phrases(phrases: list[dict], glossary: list[dict]) -> dict[str, tuple[str, str]]:
    """en_key -> (Estonian, where it was decided): the phrases of phrases.json (en and also_en)."""
    out: dict[str, tuple[str, str]] = {}
    del glossary  # terms inflect inside sentences: the glossary check (sdvet.consistency) has them
    for p in phrases:
        if not p.get("et"):
            continue
        for en in [p["en"], *p.get("also_en", [])]:
            out[en_key(en)] = (p["et"], f"phrases.json {p['id']}")
    return out


def owner_decisions(db) -> dict[str, dict]:
    """group_key -> the newest decision of the Consistency tab (``consistency_decisions``), if the table exists."""
    if db is None or not db.execute("SELECT 1 FROM sqlite_master WHERE name='consistency_decisions'").fetchone():
        return {}
    out = {}
    for r in db.execute("SELECT * FROM consistency_decisions WHERE action != 'phrase' ORDER BY id"):
        out[r["group_key"]] = dict(r)
    return {k: v for k, v in out.items() if v["action"] != "reopen"}


def open_image_requests(db) -> set[str]:
    """Image areas with an open change request (``image_feedback`` action ``changes``, not resolved)."""
    if db is None or not db.execute("SELECT 1 FROM sqlite_master WHERE name='image_feedback'").fetchone():
        return set()
    return {r[0] for r in db.execute("SELECT area FROM image_feedback WHERE action='changes' AND resolved IS NULL")}


def check(rows, phrases: list[dict] | None = None, glossary: list[dict] | None = None,
          accepted: list[dict] | None = None, decisions: dict[str, dict] | None = None,
          image_requests: set[str] | None = None, image_status: dict[int, str] | None = None,
          image_regions: dict[int, list[str]] | None = None, rules: list[dict] | None = None,
          min_count: int = 3, near: bool = True) -> SegmentReport:
    """Run the segment checks over ``(row, text)`` pairs (row: a mapping with id, asset, key, en and grp; text: the
    shipped Estonian), as ``sdvet.build.shipped_rows`` yields them (image rows included)."""
    rep = SegmentReport()
    decided = decided_phrases(phrases or [], glossary or [])
    open_notes: dict[str, dict[str, str]] = defaultdict(dict)  # en_key -> {image region: the phrase's open note}
    for p in phrases or []:
        for img in p.get("images", []):
            for en in [p["en"], *p.get("also_en", [])]:
                if img.get("open"):
                    open_notes[en_key(en)][img["region"]] = img["open"]
    by_key: dict[str, list[Member]] = defaultdict(list)
    rule_rows: dict[str, list[Member]] = defaultdict(list)
    images: list[tuple[dict, str | None]] = []
    text_segs: list[Member] = []
    for r, text in rows:
        grp = (r["grp"] if "grp" in r.keys() else None) or "other"
        if grp == IMAGE_GROUP:
            images.append(({k: r[k] for k in ("id", "asset", "key", "en")}, text))
            continue
        ctx = grp in CONTEXTUAL or speech(r["asset"], r["key"], r["en"])
        for rule in rules or []:
            if word := rule_hits(rule, r["en"], text):
                rule_rows[rule["id"]].append(Member(r["id"], r["asset"], r["key"], grp, r["en"], text, r["en"], text,
                                                    None, "rule", word, False, speech=ctx))
        for seg_en, seg_et, span, level in paired(r["en"], text):
            k = en_key(seg_en)
            if not k:
                continue
            m = Member(r["id"], r["asset"], r["key"], grp, r["en"], text, seg_en, seg_et, span, level,
                       vkey(seg_et) or None, seg_key=k,
                       speech=ctx or speech(r["asset"], r["key"], r["en"]))
            if seg_et is not None:
                text_segs.append(m)
            if significant(k, ctx) or k in decided:
                by_key[k].append(m)

    # image rows: each line (and the whole text) is a key; they join every key their English contains
    img_members: list[tuple[Member, str]] = []  # (member template, its key with spaces)
    for r, text in images:
        status = (image_status or {}).get(r["id"])
        full = en_key(" ".join(image_lines(r["en"])))
        base = Member(r["id"], r["asset"], r["key"], IMAGE_GROUP, r["en"], text, r["en"], image_join(text), None,
                      "image", None, False, status)
        img_members.append((base, full))
        for line in [*image_lines(r["en"]), " ".join(image_lines(r["en"]))]:
            k = en_key(line)
            if k and len(k.split()) >= 2 and not by_key.get(k):
                by_key[k] = []
    keys = set(by_key)
    for base, full in img_members:
        words = full.split()
        for i in range(len(words)):
            for j in range(i + 1, len(words) + 1):
                k = " ".join(words[i:j])
                if k in keys:
                    m = Member(**{**base.__dict__})
                    m.exact = k == full
                    m.level = "image"
                    by_key[k].append(m)
    # slogans inside longer text segments: a sentence-like image line, or a decided phrase of three words or more,
    # whose key a text segment's key contains (a tagline in a dialogue line)
    inner = {en_key(x) for base, _ in img_members for x in image_lines(base.en) if sentence_like(x)}
    inner |= {en_key(en) for p in phrases or [] if p.get("et") for en in [p["en"], *p.get("also_en", [])]
              if sentence_like(en)}
    inner.discard("")
    if inner:
        rx = re.compile(r"(?<!\S)(" + "|".join(re.escape(k) for k in sorted(inner, key=len, reverse=True))
                        + r")(?!\S)")
        for m in text_segs:
            for hit in {x.group(1) for x in rx.finditer(m.seg_key)}:
                if hit != m.seg_key:
                    c = Member(**{**m.__dict__})
                    c.exact, c.level = False, "contains"
                    by_key[hit].append(c)

    accepted_by_key: dict[str, list] = defaultdict(list)
    for a in accepted or []:
        if a.get("segment"):
            accepted_by_key[en_key(a["segment"])].append((set(a["rows"]), a.get("reason") or "accepted"))
    candidates = []
    for k, ms in by_key.items():
        if len({m.id for m in ms}) < 2 and k not in decided:
            continue
        # one member per (row, exact segment): a segment repeated in one row counts once
        seen, uniq = set(), []
        for m in ms:
            ident = (m.id, m.span if m.exact else None, m.exact)
            if ident not in seen:
                seen.add(ident)
                uniq.append(m)
        ms = uniq
        en = Counter(m.seg_en.strip(" -–—*~") for m in ms if m.exact and not m.image).most_common(1)
        en = en[0][0] if en else next((ln for m in ms for ln in image_lines(m.en) if en_key(ln) == k),
                                      ms[0].seg_en)
        g = Group(k, en, ms)
        g.category = _category(ms) if len({m.id for m in ms if not m.speech}) >= 2 or k in decided else _category(
            [m for m in ms if m.speech] or ms)
        own = (decisions or {}).get(g.gid)
        if own and own["action"] == "canonical" and own.get("text"):
            g.expected, g.expected_from = own["text"], "owner's pick in the review tool"
        elif k in decided:
            g.expected, g.expected_from = decided[k]
        # variants of the non-exact members (images, containing segments): the longest known variant they contain
        for m in ms:
            if m.image and m.exact:
                m.vkey = vkey(m.seg_et) or None
        exact_vkeys = sorted({m.vkey for m in ms if m.exact and m.vkey}, key=len, reverse=True)
        if g.expected:
            exact_vkeys = sorted({vkey(g.expected), *exact_vkeys}, key=len, reverse=True)
        for m in ms:
            if m.exact:
                continue
            have = letters(_plain(m.et or ""))
            m.vkey = next((v for v in exact_vkeys if v and (v in have if m.image else contains_form(have, v))), None)
        # variants that differ only in a case ending are one variant (the most common form)
        forms = Counter(m.vkey for m in ms if m.vkey)
        reps_: list[str] = []
        for v, _ in forms.most_common():
            if not any(same_form(v, r) for r in reps_):
                reps_.append(v)
        for m in ms:
            if m.vkey and m.vkey not in reps_:
                m.vkey = next(r for r in reps_ if same_form(m.vkey, r))
        counted = [m for m in ms if m.vkey is not None or (m.exact and not m.image)]
        if all(m.level == "row" and not m.image for m in counted) and k not in decided:
            continue  # whole rows only: the identical-lines check (sdvet.consistency) has them
        if len({m.id for m in ms}) < 2 and not g.expected:
            continue
        rep.n_groups += 1
        if (len({m.id for m in ms}) >= min_count or ({m.image for m in ms} == {True, False})) and k not in decided:
            vs = g.variants()
            candidates.append({"en": g.en, "key": k, "et": (vs[0]["text"] if vs else None), "rows": len({m.id for m in ms}),
                               "images": sum(1 for m in ms if m.image), "category": g.category,
                               "consistent": len([v for v in vs if v["found"]]) <= 1})
        dev = g.deviants()
        if not dev:
            continue
        if own and own["action"] == "accept":
            names = set(json.loads(own.get("rows") or "[]"))
            if {m.place for m in ms} <= names:
                g.explained = "OK to differ (review tool): " + (own.get("reason") or "")
        for rows_ok, why in accepted_by_key.get(k, []):
            if not g.explained and {m.place for m in ms} <= rows_ok:
                g.explained = f"accepted in data/consistency_accepted.json: {why}"
        if not g.explained and g.expected and all(m.image and m.key in (image_requests or set()) for m in dev):
            g.explained = "image change requested (Images tab)"
        if not g.explained and k in open_notes and all(
                m.image and ({m.key, *(image_regions or {}).get(m.id, [])} & set(open_notes[k])) for m in dev):
            g.explained = "open in data/phrases.json: " + "; ".join(sorted({
                open_notes[k][x] for m in dev for x in {m.key, *(image_regions or {}).get(m.id, [])}
                if x in open_notes[k]}))
        if not g.explained and not g.expected:
            # undecided: the majority is right by default; only image members differ and each has a request
            maj = g.majority()
            off = [m for m in dev if maj is None or m.vkey != maj["vkey"]]
            if off and all(m.image and m.key in (image_requests or set()) for m in off):
                g.explained = "image change requested (Images tab)"
        rep.groups.append(g)
    # word rules (data/phrases.json "rules"): every row that breaks one, text and images
    for base, _ in img_members:
        for rule in rules or []:
            if word := rule_hits(rule, base.en, base.et):
                rule_rows[rule["id"]].append(Member(**{**base.__dict__, "level": "rule", "vkey": word, "exact": False}))
    for rule in rules or []:
        ms = rule_rows.get(rule["id"])
        if not ms:
            continue
        g = Group("rule " + rule["id"], rule.get("label") or rule["id"], ms, rule["et"],
                  f"phrases.json rule {rule['id']}")
        g.category = _category(ms)
        own = (decisions or {}).get(g.gid)
        if own and own["action"] == "accept" and {m.place for m in ms} <= set(json.loads(own.get("rows") or "[]")):
            g.explained = "OK to differ (review tool): " + (own.get("reason") or "")
        elif all(m.image and m.key in (image_requests or set()) for m in ms):
            g.explained = "image change requested (Images tab)"
        rep.groups.append(g)
    # a group that only repeats part of a bigger finding over the same rows ("Join us." of "Join us. Thrive.")
    groups = rep.groups
    rep.groups = [g for g in groups if not any(
        h is not g and len(h.key) > len(g.key) and f" {g.key} " in f" {h.key} "
        and {m.id for m in g.members} <= {m.id for m in h.members} for h in groups)]
    order = {c: i for i, c in enumerate(CATEGORIES)}
    rep.candidates = sorted(candidates, key=lambda c: (c["images"] == 0, order[c["category"]], -c["rows"]))
    if near:
        rep.near = near_duplicates(text_segs, [b for b, _ in img_members], set(by_key))
    return rep


def _ratio(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, a.split(), b.split(), autojunk=False).ratio()


def near_duplicates(segs: list[Member], imgs: list[Member], exact_keys: set[str]) -> list[Near]:
    """Near-identical English with different Estonian, ranked (category weight x how much more the Estonian differs
    than the English). Not problems: a different number may need a different form."""
    weight = {c: 1.0 - i * 0.1 for i, c in enumerate(CATEGORIES)}
    out: list[Near] = []
    pool = [m for m in segs if m.grp not in CONTEXTUAL and m.seg_et]
    # 1. the same English but for the numbers
    by_num: dict[str, dict[str, Member]] = defaultdict(dict)
    for m in pool:
        k = m.seg_key
        if significant(k, False) and re.search(r"\d", k):
            by_num[number_key(k)].setdefault(k, m)
    for nk, ks in by_num.items():
        reps = list(ks.values())
        for i in range(len(reps)):
            for j in range(i + 1, len(reps)):
                a, b = reps[i], reps[j]
                ea, eb = number_key(vkey(a.seg_et)), number_key(vkey(b.seg_et))
                if ea != eb:
                    er = _ratio(number_key(en_key(a.seg_et or "")), number_key(en_key(b.seg_et or "")))
                    out.append(Near("numbers", (1 - er) * weight[_category([a, b])], _category([a, b]), a, b, 1.0, er))
    # 2. similar English (four words or more), bucketed by first and by last word
    reps: dict[str, Member] = {}
    for m in pool:
        k = m.seg_key
        if len(k.split()) >= 4:
            reps.setdefault(k, m)
    buckets: dict[str, list[str]] = defaultdict(list)
    for k in reps:
        w = k.split()
        buckets["^" + w[0] + " " + w[1]].append(k)
        buckets["$" + w[-2] + " " + w[-1]].append(k)
    done = set()
    for ks in buckets.values():
        if len(ks) < 2 or len(ks) > 300:
            continue
        for i in range(len(ks)):
            for j in range(i + 1, len(ks)):
                ka, kb = ks[i], ks[j]
                if (ka, kb) in done or number_key(ka) == number_key(kb):
                    continue
                done.add((ka, kb))
                sm = difflib.SequenceMatcher(None, ka.split(), kb.split(), autojunk=False)
                if sm.real_quick_ratio() < NEAR_RATIO or sm.quick_ratio() < NEAR_RATIO:
                    continue
                er_en = sm.ratio()
                if er_en < NEAR_RATIO:
                    continue
                a, b = reps[ka], reps[kb]
                er_et = _ratio(en_key(a.seg_et or ""), en_key(b.seg_et or ""))
                if er_et < er_en - NEAR_GAP:
                    cat = _category([a, b])
                    out.append(Near("similar", (er_en - er_et) * weight[cat], cat, a, b, er_en, er_et))
    # 3. image rows with similar English and different Estonian
    live = [m for m in imgs if m.et and m.status != "keep"]
    for i in range(len(live)):
        for j in range(i + 1, len(live)):
            a, b = live[i], live[j]
            ka, kb = en_key(" ".join(image_lines(a.en))), en_key(" ".join(image_lines(b.en)))
            if ka == kb or len(ka.split()) < 2:
                continue
            r = _ratio(ka, kb)
            if r >= IMAGE_NEAR_RATIO and vkey(a.et) != vkey(b.et):
                er = _ratio(en_key(image_join(a.et)), en_key(image_join(b.et)))
                if er < 1.0:
                    out.append(Near("image", (r - er + 0.5) * weight["image"], "image", a, b, r, er))
    out.sort(key=lambda n: -n.score)
    return out


# --- loading from the DB --------------------------------------------------------------------------------------


def image_statuses(db) -> tuple[dict[int, str], dict[int, list[str]]]:
    """(row id -> the Images tab status, row id -> the area's regions) of the image rows."""
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='image_texts'").fetchone():
        return {}, {}
    rows = db.execute("SELECT string_id, status, regions FROM image_texts").fetchall()
    return {r[0]: r[1] for r in rows}, {r[0]: json.loads(r[2] or "[]") for r in rows}


def check_store(store, groups=None, phrases: list[dict] | None = None, glossary: list[dict] | None = None,
                accepted: list[dict] | None = None, rows=None, **kw) -> SegmentReport:
    """``check`` over the DB's shipped rows (every group and the image rows by default). ``rows``: already
    collected ``(row, text)`` pairs (``sdvet.consistency.check_store`` passes its own)."""
    from sdvet.build import shipped_rows
    from sdvet.consistency import ALL_GROUPS, load_accepted, load_decisions

    if rows is None:
        rows = list(shipped_rows(store, set(groups or ALL_GROUPS) | {IMAGE_GROUP}))
    return check(rows, load_phrases() if phrases is None else phrases,
                 load_decisions() if glossary is None else glossary,
                 load_accepted() if accepted is None else accepted, owner_decisions(store.db),
                 open_image_requests(store.db), *image_statuses(store.db),
                 **{"rules": load_rules() if phrases is None else [], **kw})


# --- applying a canonical text -------------------------------------------------------------------------------

_EDGE = re.compile(r"^([\W_]*)(.*?)([\W_]*)$", re.S)


def _core(text: str) -> tuple[str, str, str]:
    """(leading punctuation, core, trailing punctuation) of a segment; codes count as core."""
    m = _EDGE.match(text)
    lead, core, trail = m.group(1), m.group(2), m.group(3)
    # keep a code (``{0}``, ``@``, ``$h``) that the edge pattern took as punctuation in the core
    for s, e, tok, _ in _tokens(text):
        if s < len(lead):
            lead, core = text[:s], text[s:len(text) - len(trail)]
        if e > len(text) - len(trail):
            trail, core = text[e:], text[len(lead):e]
    return lead, core, trail


def splice(et: str, span: tuple[int, int], canonical: str, src_en: str | None = None, tgt_en: str | None = None) -> str:
    """`et` with the segment at `span` replaced by `canonical` (its codes carried over from `src_en` to `tgt_en`,
    ``sdvet.consistency.transfer``), keeping the segment's own leading and trailing punctuation."""
    from sdvet.consistency import transfer

    if src_en is not None and tgt_en is not None:
        canonical = transfer(canonical, src_en, tgt_en)
    old = et[span[0]:span[1]]
    lead, _, trail = _core(old)
    _, core, ctrail = _core(canonical.strip())
    if not trail and ctrail:
        trail = ctrail
    return et[:span[0]] + lead + core + trail + et[span[1]:]


@dataclass
class Plan:
    edits: list[tuple[Member, str]] = field(default_factory=list)  # (member, new row text)
    requests: list[tuple[Member, str]] = field(default_factory=list)  # (image member, change request text)
    unchanged: list[Member] = field(default_factory=list)
    pending: list[Member] = field(default_factory=list)  # image members that already have an open change request
    skipped: list[tuple[Member, str]] = field(default_factory=list)  # (member, why it cannot be changed here)


def plan_canonical(group: Group, canonical: str, source: Member | None = None, why: str = "Consistency",
                   requested: set[str] | None = None) -> Plan:
    """What applying `canonical` to every member of `group` changes. `source`: the member whose codes `canonical`
    uses (None: a text without codes, or written for the group's English). `why`: who decided, for the image change
    requests; `requested`: image areas that already have an open change request (not asked again)."""
    plan = Plan()
    want = vkey(canonical)
    src_en = source.seg_en if source is not None else None
    per_row: dict[int, list[Member]] = defaultdict(list)
    for m in group.members:
        if m.et is None or m.status == "keep":
            continue
        if m.image:
            if want and want in letters(_plain(m.et)):
                plan.unchanged.append(m)
            elif m.key in (requested or set()):
                plan.pending.append(m)
            else:
                en = _core(group.en)[1] or group.en
                plan.requests.append((m, f"{why}: '{en}' is '{canonical}' everywhere; this image has "
                                         f"'{image_join(m.et)}'. Change it to match."))
            continue
        if m.vkey == want or (not m.exact and want and want in letters(_plain(m.et))):
            plan.unchanged.append(m)
            continue
        if not m.exact or m.span is None:
            plan.skipped.append((m, "the segment is inside a longer sentence: edit the row by hand"))
            continue
        per_row[m.id].append(m)
    for ms in per_row.values():
        text = ms[0].et
        if len(ms) == 1 and ms[0].level == "row":  # the whole row: the owner's text as it is, codes carried over
            from sdvet.consistency import transfer

            text = transfer(canonical.strip(), src_en, ms[0].en) if src_en else canonical.strip()
        else:
            for m in sorted(ms, key=lambda x: -x.span[0]):  # right to left: earlier spans keep their offsets
                text = splice(text, m.span, canonical, src_en if src_en else None, m.seg_en if src_en else None)
        plan.edits.append((ms[0], text))
    return plan


def request_image_change(db, area: str, text: str, reviewer: str) -> int | None:
    """Store a change request on an image area (the Images tab's feedback), unless an identical open one exists."""
    from sdvet.review.images import Feedback

    have = db.execute("SELECT id FROM image_feedback WHERE area=? AND action='changes' AND text=? AND resolved IS NULL",
                      (area, text)).fetchone()
    if have:
        return None
    return Feedback(db).add(area, "changes", text=text, reviewer=reviewer)


def record(db, group: Group, action: str, text: str | None, reviewer: str, reason: str | None = None,
           applied: dict | None = None) -> int:
    ensure_schema(db)
    with db:
        cur = db.execute("INSERT INTO consistency_decisions (group_key, action, text, en, rows, reason, applied, reviewer)"
                         " VALUES (?,?,?,?,?,?,?,?)",
                         (group.gid, action, text, group.en, json.dumps(group.rows(), ensure_ascii=False), reason,
                          json.dumps(applied) if applied is not None else None, reviewer))
    return cur.lastrowid


def apply_canonical(store, group: Group, canonical: str, reviewer: str, source: Member | None = None,
                    problems=None, dry: bool = False, why: str = "Consistency") -> tuple[Plan, list[str], dict]:
    """Apply `canonical` to the group: text members as person's edits (``reviewer``), image members as change
    requests. ``problems(en, text) -> errors``: the save checks (the review tool's); one failing row stores nothing.
    Returns (plan, errors, applied)."""
    plan = plan_canonical(group, canonical, source, why, open_image_requests(store.db))
    errors = []
    if problems is not None:
        for m, new in plan.edits:
            errors += [f"#{m.id} {m.place}: {e}" for e in problems(m.en, new)]
    applied = {"edited": [], "image_requests": []}
    if dry or errors:
        return plan, errors, applied
    last = owner_decisions(store.db).get(group.gid) if store.db.execute(
        "SELECT 1 FROM sqlite_master WHERE name='consistency_decisions'").fetchone() else None
    for m, new in plan.edits:
        store.add_review(m.id, "edit", new, needed_edit=True, reviewer=reviewer)
        applied["edited"].append(m.id)
    for m, req in plan.requests:
        fid = request_image_change(store.db, m.key, req, reviewer)
        if fid:
            applied["image_requests"].append(fid)
    if applied["edited"] or applied["image_requests"] or not last or last["action"] != "canonical" \
            or last["text"] != canonical:
        record(store.db, group, "canonical", canonical, reviewer, applied=applied)
    return plan, errors, applied


def phrase_groups(store, phrases: list[dict] | None = None) -> list[tuple[dict, Group]]:
    """The groups of the decided phrases (``data/phrases.json`` entries marked ``decided``), from a full check."""
    phrases = load_phrases() if phrases is None else phrases
    rep = check_store(store, phrases=phrases, near=False)
    by_key = {g.key: g for g in rep.groups}
    out = []
    for p in phrases:
        if not p.get("decided") or not p.get("et"):
            continue
        for en in [p["en"], *p.get("also_en", [])]:
            g = by_key.get(en_key(en))
            if g is not None:
                out.append((p, g))
    return out


# --- promoting candidates and exporting decisions -------------------------------------------------------------


def promote(en: str, et: str, pid: str | None = None, note: str | None = None, path: Path = PHRASES) -> dict:
    """Add a phrase to data/phrases.json (an existing entry with the same English is updated)."""
    data = json.loads(path.read_text(encoding="utf-8"))
    pid = pid or re.sub(r"[^a-z0-9]+", "-", en_key(en))[:40].strip("-")
    for p in data["phrases"]:
        if en_key(p["en"]) == en_key(en) or p["id"] == pid:
            p["et"] = et
            if note:
                p["note"] = note
            entry = p
            break
    else:
        entry = {"id": pid, "en": en, "et": et, **({"note": note} if note else {}), "images": []}
        data["phrases"].append(entry)
    path.write_text(_dump_phrases(data), encoding="utf-8")
    return entry


def _dump_phrases(data: dict) -> str:
    """phrases.json in its one-entry-per-block layout."""
    lines = ["{", f' "_doc": {json.dumps(data["_doc"], ensure_ascii=False)},', ' "phrases": [']
    items = []
    for p in data["phrases"]:
        head = {k: v for k, v in p.items() if k != "images"}
        s = "  " + json.dumps(head, ensure_ascii=False)[:-1]
        imgs = p.get("images") or []
        s += ',\n   "images": [' + ("\n" if imgs else "")
        s += ",\n".join("    " + json.dumps(i, ensure_ascii=False) for i in imgs)
        s += ("\n   ]}" if imgs else "]}")
        items.append(s)
    lines.append(",\n".join(items))
    if "rules" in data:
        lines += [" ],", ' "rules": [', ",\n".join("  " + json.dumps(r, ensure_ascii=False) for r in data["rules"])]
    lines += [" ]", "}", ""]
    return "\n".join(lines)


def export_decisions(db, accepted_path: Path = ACCEPTED, phrases_path: Path = PHRASES) -> tuple[int, int]:
    """Write the review tool's decisions to the repo's data files, to commit: "OK to differ" groups to
    consistency_accepted.json (``segment``/``line`` and ``rows``), promoted phrases to phrases.json. Returns the
    numbers written (accepted groups, phrases); entries already there are left alone."""
    ensure_schema(db)
    accepted = json.loads(accepted_path.read_text(encoding="utf-8")) if accepted_path.exists() else []
    have = {(a.get("segment") or a.get("term"), tuple(sorted(a["rows"]))) for a in accepted}
    n_acc = n_phr = 0
    for gk, d in owner_decisions(db).items():
        if d["action"] != "accept":
            continue
        rows = sorted(json.loads(d["rows"] or "[]"))
        kind, _, key = gk.partition(":")
        entry = {("segment" if kind == "seg" else "term"): d["en"], "rows": rows,
                 "reason": d["reason"] or "OK to differ (owner, review tool)"}
        if (entry.get("segment") or entry.get("term"), tuple(rows)) not in have:
            accepted.append(entry)
            n_acc += 1
    if n_acc:
        accepted_path.write_text(json.dumps(accepted, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for r in db.execute("SELECT * FROM consistency_decisions WHERE action='phrase' ORDER BY id"):
        known = {en_key(p["en"]) for p in load_phrases(phrases_path)}
        if en_key(r["en"]) not in known:
            promote(r["en"], r["text"], note=r["reason"] or "promoted in the review tool", path=phrases_path)
            n_phr += 1
    return n_acc, n_phr


# --- CLI ------------------------------------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m sdvet.segments", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("report", help="write the segment report (outside the repo)")
    r.add_argument("--db", type=Path, default=WORK / "strings.db")
    r.add_argument("--out", type=Path, default=WORK)
    r.add_argument("--min-count", type=int, default=3)
    a_ = sub.add_parser("apply-phrases", help="apply the decided phrases of data/phrases.json to the DB")
    a_.add_argument("--db", type=Path, default=WORK / "strings.db")
    a_.add_argument("--reviewer", default="owner-decision")
    a_.add_argument("--dry", action="store_true")
    p = sub.add_parser("promote", help="add a phrase to data/phrases.json")
    p.add_argument("en")
    p.add_argument("--et", required=True)
    p.add_argument("--id")
    p.add_argument("--note")
    e = sub.add_parser("export-decisions", help="write the review tool's accepted groups and phrases to data/")
    e.add_argument("--db", type=Path, default=WORK / "strings.db")
    a = ap.parse_args(argv)
    from sdvet.db import Store

    if a.cmd == "promote":
        print(json.dumps(promote(a.en, a.et, a.id, a.note), ensure_ascii=False))
        return
    if not a.db.expanduser().exists():
        raise SystemExit(f"{a.db} not found")
    store = Store(a.db.expanduser())
    if a.cmd == "report":
        out = a.out.expanduser().resolve()
        if out == ROOT or ROOT in out.parents:
            raise SystemExit(f"{out} is inside the repo; the report quotes game text")
        rep = check_store(store, min_count=a.min_count)
        files = rep.write(out)
        print(rep.summary())
        print("report:", "  ".join(str(f) for f in files))
    elif a.cmd == "export-decisions":
        n_acc, n_phr = export_decisions(store.db)
        print(f"wrote {n_acc} accepted groups to {ACCEPTED} and {n_phr} phrases to {PHRASES}: commit them")
    else:
        from sdvet.review.api import Review

        review = Review(store)
        total = 0
        for phrase, g in phrase_groups(store):
            why = f"Owner decision ({phrase['decided']}, data/phrases.json {phrase['id']})"
            plan, errors, applied = apply_canonical(store, g, phrase["et"], a.reviewer, why=why,
                                                    problems=lambda en, t: review.problems(en, t)[0], dry=a.dry)
            print(f"[{phrase['id']}] {g.en!r} -> {phrase['et']!r}: {len(plan.edits)} rows edited, "
                  f"{len(plan.requests)} image change requests ({len(plan.pending)} already requested), "
                  f"{len(plan.unchanged)} already right, "
                  f"{len(plan.skipped)} to edit by hand" + (" (dry run)" if a.dry else ""))
            for m, new in plan.edits:
                print(f"  edit #{m.id} {m.place}")
            for m, req in plan.requests:
                print(f"  image #{m.id} {m.place}")
            for m, why in plan.skipped:
                print(f"  by hand #{m.id} {m.place}: {why}")
            for err in errors:
                print(f"  ERROR {err}")
            total += len(errors)
        if total:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
