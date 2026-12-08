"""Consistency check over the shipped text (issue #31): glossary terms, identical lines, leftover English names,
words that read as rude ones in the game fonts.

    uv run python -m sdvet.consistency [--db ~/sdvet/work/strings.db] [--groups ui,items,...]
                                       [--decisions data/glossary_decisions.json] [--out ~/sdvet/work] [--strict]

Five checks, over the text the pack ships (``sdvet.build.shipped_rows``, every group by default):

1. **glossary**: for every entry of ``data/glossary_decisions.json``, a shipped row whose English contains the term
   (word boundary, case-insensitive, longest term first, optional plural -s/-es) must contain the decided Estonian
   (stem-aware: ``has_form``); **rejected**: such a row lacks it and has one of the entry's ``rejected`` forms
   instead. A rejected form is only looked for in rows whose English has the term: the same Estonian word can be
   right for another English word (päkapikk is rejected for Dwarf but is the word for Elf). Both texts are checked
   without their codes (``plain``): "%farm", "[farmer name]" and event commands ("/emote farmer 16/") are not words.
   An entry's ``also`` lists other Estonian (plain prefixes, case-insensitive) that is right for another sense of the
   term: "farmer girl" is talutüdruk, not talunik.
2. **identical**: rows whose masked English is the same (``group_key``: placeholders numbered in order, runtime
   inserts equal; a different portrait code or speaker does not split a group) but whose shipped Estonian differs,
   compared with the codes aligned to the English placeholder ids. Bundle names in ``Data/Bundles`` (field 6) are
   genitive attributes ("{0} pakk": Sepa pakk), so they are grouped only with each other (``line_key``). A group the
   owner accepted in ``data/consistency_accepted.json`` (its rows listed as ``asset:key``) counts as explained.
3. **english**: such a row lacks the decided Estonian and still has the English name (an entry whose ``et``
   differs from its ``en``; an Estonian case ending may follow), e.g. "Pelican Town" after it became Pelikanilinn.
   Only rows whose English has the term: an English name can be an Estonian word too (Loom, loomad).
4. **confusable** (issue #45): a word that can be misread as one of ``data/confusable_words.txt`` because the font the
   line is probably drawn in has look-alike letters (``sdvet.confusables``: "Koka" reads as "kaka" in SpriteText).
   Nothing is changed automatically; the owner decides, and a word accepted in the list (``!kokk``) counts as
   explained. Skipped when the word list or ``data/confusable_pairs.json`` is missing.

5. **segment**: the same English sentence or part inside different rows and image texts reads differently
   (``sdvet.segments``, its findings added by ``add_segments``). Groups among characters' lines only are advisory
   (listed, not problems); a group the owner decided in the review tool's Consistency tab, accepted in
   ``data/consistency_accepted.json`` (``segment`` + ``rows``), or whose differing images have an open change request
   is explained. The report directory also gets ``segments.txt``/``.tsv``, ``near.tsv`` and ``phrase_candidates.tsv``.

Any finding whose rows are image rows with an open change request (the Images tab) counts as explained: the image
waits for its new lettering. Identical groups marked "OK to differ" in the Consistency tab are accepted like the ones
in ``data/consistency_accepted.json``.

Image rows (issue #76): the image areas' texts (group ``image``, mirrored by ``sdvet.images_sync``) are checked with
the game text (``--no-images`` leaves them out). Their findings are marked "image row" (and ``[image]`` in the
report): fix the text side, or ask for the image change in the review tool's Images tab.

A finding of an entry that has a ``residual`` note (a known, explained exception) is counted as explained and not
as a problem. ``sdvet.build`` prints the number of unexplained findings, ``sdvet.release build`` refuses them
(``--allow-inconsistent`` overrides), and the review tool filters on them ("inconsistent"). The report quotes game text, so it is
written outside the repo (``--out``, default ~/sdvet/work): ``consistency.tsv`` (one line per finding and row) and
``consistency.txt`` (summary and findings grouped by term).
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from sdvet.db import IMAGE_GROUP
from sdvet.mask import mask
from sdvet.passes.claude_batches import align

ROOT = Path(__file__).resolve().parents[2]
DECISIONS = ROOT / "data" / "glossary_decisions.json"
ACCEPTED = ROOT / "data" / "consistency_accepted.json"
WORK = Path("~/sdvet/work").expanduser()
ALL_GROUPS = ("ui", "items", "dialogue", "events", "mail", "maps", "other")
CATEGORY_ORDER = ("image", "ui", "items", "mail", "maps", "other", "events", "dialogue")
KINDS = ("glossary", "rejected", "identical", "english", "confusable", "segment")
PH = re.compile(r'<x id="\d+"/>')
WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)?")


# --- stems (shared with tools/term_consistency.py) ----------------------------------------------------------


def word_stems(w: str) -> set[str]:
    """Stems that inflected forms of `w` start with: the first ~5 letters (shorter words lose their last
    letter so 'laut' matches 'lauda'), plus the common Estonian stem alternations: -ne adjectives
    (kuldne -> kuldse), -as nouns (kangas -> kanga), contracting -el/-er/-ur/-ar/-al (pähkel -> pähkli).

    ``pood`` drops its d in the genitive (``poe``, ``poes``, ``poest``, ``poele``). The short stem ``poo``
    matches ``pood``/``poodi`` but not those, so the genitive stem is included too. Likewise ``pidu`` (and compounds
    such as ``jääpidu``) becomes ``peo`` (``Talvetähe peole``, ``Jääpeo``)."""
    out = {w[:5] if len(w) > 5 else w[:max(3, len(w) - 1)]}
    if len(w) >= 5 and w.endswith(("ne", "as")):
        out.add(w[:-2][:5])
    if len(w) >= 5 and w[-2:] in ("el", "er", "ur", "ar", "al"):
        out.add((w[:-2] + w[-1])[:5])
    if w == "pood":
        out.add("poe")
    if w.endswith("pidu"):
        out.add((w[:-4] + "peo")[:5])
    return out


def stems(et: str) -> list[set[str]]:
    return [word_stems(w) for w in WORD.findall(PH.sub(" ", et).lower()) if len(w) > 2]


@lru_cache(maxsize=4096)
def _form_stems(form: str) -> tuple[tuple[str, ...], ...]:
    return tuple(tuple(s) for s in stems(form))


def has_form(et: str, form: str, word_start: bool = False) -> bool:
    """True when every word of `form` (longer than two letters) occurs in `et` in some inflected form; with
    ``word_start`` the stem must start a word (stricter: for rejected forms, where a false hit is a false alarm)."""
    text = PH.sub(" ", et).lower()
    st = _form_stems(form)
    if not st:
        return False
    if word_start:
        words = WORD.findall(text)
        return all(any(w.startswith(s) for s in alts for w in words) for alts in st)
    return all(any(s in text for s in alts) for alts in st)


# an event command pasted into a dialogue string ('$h"/emote farmer 16/pause 1000/speak Shane "'): from '"/' to the
# next quote
EVENT_CMD = re.compile(r'"/[^"]*"?')


def plain(text: str) -> str:
    """`text` without its codes (``mask``) and event commands: what the player reads, for looking up words."""
    return PH.sub(" ", mask(EVENT_CMD.sub(" ", text))[0])


def norm(et: str) -> str:
    return PH.sub("", et).strip().strip(".!").strip().strip("'\"„“”‘’").strip()


# --- grouping identical lines ------------------------------------------------------------------------------


def group_key(en: str) -> str:
    """Rows with the same key are "the same line": the masked English (placeholders numbered in order) plus the
    runtime inserts (``@``, ``{0}``, ``%farm``: a different insert changes the meaning). Structural codes may differ
    (a portrait ``$h`` vs ``$s``); they are carried over by placeholder id (``transfer``)."""
    masked, tokens = mask(en)
    return masked + "\x00" + "\x00".join(t.text for t in tokens if t.kind == "insert")


BUNDLE_NAME = ("Data/Bundles", "#f6")  # (asset, key suffix) of a bundle's display name: a genitive attribute


def line_key(asset: str, key: str, en: str) -> str:
    """``group_key`` of a row, with bundle display names (``Data/Bundles`` field 6) kept apart from other copies of
    the same English: "{0} Bundle" frames them, so they are genitive (Krabimõrra pakk), not the item (Krabimõrd)."""
    k = group_key(en)
    return k + "\x00bundle" if asset == BUNDLE_NAME[0] and key.endswith(BUNDLE_NAME[1]) else k


def transfer(text: str, from_en: str, to_en: str) -> str:
    """`text` (Estonian for `from_en`) with its codes replaced by those of `to_en` at the same placeholder ids:
    the Estonian of one copy of a line made fit for another copy (same ``group_key``)."""
    if from_en == to_en:
        return text
    pool: dict[str, list[int]] = defaultdict(list)
    for t in mask(from_en)[1]:
        pool[t.text].append(t.id)
    target = {t.id: t.text for t in mask(to_en)[1]}
    masked, toks = mask(text)
    out = {}
    for t in toks:  # the n-th occurrence of a code takes the id of the n-th identical code of from_en
        out[t.id] = target.get(pool[t.text].pop(0), t.text) if pool[t.text] else t.text
    return PH.sub(lambda m: out[int(m.group(0)[7:-3])], masked)


def line_gid(key: str) -> str:
    """The Consistency tab's id of an identical-lines group (``line_key``): "line:" and a short hash."""
    import hashlib

    return "line:" + hashlib.sha1(key.encode()).hexdigest()[:16]


def aligned(text: str, en: str) -> str:
    """The Estonian with its codes as the English line's placeholder ids, for comparing copies."""
    return re.sub(r"\s+", " ", align(text, mask(en)[1])).strip()


# --- the check ---------------------------------------------------------------------------------------------


@dataclass
class Finding:
    kind: str  # one of KINDS
    term: str  # the glossary term, or the (masked) English line for "identical"
    expected: str  # the decided Estonian, or the variants for "identical"
    ids: list[int]
    note: str = ""  # what was found instead (a rejected form, the English name, ...)
    residual: str | None = None  # the glossary entry's known-exception note: an explained finding
    advisory: bool = False  # listed, never a problem (a recurring segment in dialogue: may vary by context)
    gid: str | None = None  # segment findings: the group's id in the review tool's Consistency tab

    @property
    def explained(self) -> bool:
        return bool(self.residual)


@dataclass
class Report:
    findings: list[Finding] = field(default_factory=list)
    rows: dict[int, dict] = field(default_factory=dict)  # id -> {asset, key, en, et} of the rows checked
    terms: int = 0
    segments: object = None  # the sdvet.segments.SegmentReport, when the segment check ran

    def counts(self, explained: bool = False) -> Counter:
        return Counter(f.kind for f in self.findings if f.explained == explained and not f.advisory)

    def problems(self) -> list[Finding]:
        return [f for f in self.findings if not f.explained and not f.advisory]

    def advisory(self) -> list[Finding]:
        return [f for f in self.findings if f.advisory and not f.explained]

    def by_category(self) -> Counter:
        """Unexplained findings per row category (the best one of their rows: ui, items, ..., image)."""
        order = {c: i for i, c in enumerate(CATEGORY_ORDER)}
        out = Counter()
        for f in self.problems():
            cats = [self.rows[i].get("grp") or "other" for i in f.ids]
            out[min(cats, key=lambda c: order.get(c, 99))] += 1
        return out

    def by_row(self) -> dict[int, list[str]]:
        """Row id -> short messages of the unexplained findings it is in (for the review tool)."""
        out: dict[int, list[str]] = defaultdict(list)
        for f in self.problems():
            images = [i for i in f.ids if self.rows[i].get("image")]
            for i in f.ids:
                tag = "image row: " if i in images else ""
                also = [x for x in images if x != i]
                out[i].append(tag + message(f) + (f" (image rows: {', '.join(f'#{x}' for x in also)})" if also else ""))
        return out

    def image_ids(self) -> set[int]:
        return {i for i, r in self.rows.items() if r.get("image")}

    def summary(self) -> str:
        c, x = self.counts(), self.counts(explained=True)
        rows = len({i for f in self.problems() for i in f.ids})
        imgs = self.image_ids()
        img_rows = len({i for f in self.problems() for i in f.ids if i in imgs})
        return (f"consistency: {sum(c.values())} findings in {rows} rows ("
                + ", ".join(f"{k} {c[k]}" for k in KINDS)
                + f"); {sum(x.values())} explained by residual notes or acceptances; "
                + (f"{len(self.advisory())} recurring segments in dialogue listed (not counted); "
                   if self.segments is not None else "")
                + (f"by category: {', '.join(f'{k} {v}' for k, v in sorted(self.by_category().items()))}; "
                   if self.problems() else "")
                + f"{len(self.rows) - len(imgs)} shipped rows, {self.terms} glossary terms"
                + (f"; {len(imgs)} image rows checked, {img_rows} in findings" if imgs else ""))

    def write(self, out: Path) -> tuple[Path, Path]:
        out.mkdir(parents=True, exist_ok=True)
        tsv, txt = out / "consistency.tsv", out / "consistency.txt"
        one = lambda s: str(s).replace("\t", " ").replace("\n", "↵")  # noqa: E731
        with open(tsv, "w", encoding="utf-8") as f:
            f.write("kind\tterm\texpected\tnote\texplained\tid\tasset|key\ten\tet\n")
            for x in self.findings:
                for i in x.ids:
                    r = self.rows[i]
                    f.write("\t".join(one(v) for v in (x.kind, x.term, x.expected, x.note, "yes" if x.explained else "",
                                                       i, f"{r['asset']}|{r['key']}", r["en"], r["et"])) + "\n")
        if self.segments is not None:  # segments.txt/.tsv, near.tsv, phrase_candidates.tsv next to it
            self.segments.write(out)
        with open(txt, "w", encoding="utf-8") as f:
            f.write(self.summary() + "\n")
            for kind in KINDS:
                for x in self.findings:
                    if x.kind != kind:
                        continue
                    f.write(f"\n[{kind}{', explained' if x.explained else ''}{', dialogue' if x.advisory else ''}] "
                            f"{message(x)}"
                            + (f" | residual: {x.residual}" if x.residual else "") + "\n")
                    for i in x.ids:
                        r = self.rows[i]
                        f.write(f"  #{i}{' [image]' if r.get('image') else ''} {r['asset']}:{r['key']}: "
                                f"{one(r['en'])} => {one(r['et'])}\n")
        return tsv, txt


def message(f: Finding) -> str:
    if f.kind == "glossary":
        return f"{f.term!r} should be {f.expected!r}" + (f" (has {f.note!r})" if f.note else "")
    if f.kind == "rejected":
        return f"{f.term!r} uses rejected {f.note!r}, decided {f.expected!r}"
    if f.kind == "english":
        return f"English {f.note!r} left in (decided {f.expected!r})"
    if f.kind == "confusable":
        return f"{f.term!r} can be misread as {f.expected!r} ({f.note})"
    if f.kind == "segment":
        return f"recurring {f.term!r} ({f.note}) reads differently: {f.expected}"
    return f"{len(f.ids)} copies of the same English line, Estonian differs: {f.expected}"


def load_decisions(path: Path = DECISIONS) -> list[dict]:
    return json.loads(Path(path).read_text(encoding="utf-8")) if Path(path).exists() else []


def _term_regex(terms: list[str]) -> re.Pattern | None:
    if not terms:
        return None
    ordered = sorted(terms, key=lambda s: (-len(s), s))
    # plural -s, and -es only after sibilants (so 'Cloth' is not 'clothes'); longest term first
    # matched against lowercased text: much faster than re.I with this many alternatives
    return re.compile(r"(?<![\w'’])(" + "|".join(re.escape(t.lower()) for t in ordered)
                      + r")(?:(?<=[sxz])es|(?<=ch)es|(?<=sh)es|s)?(?![\w])")


def _name_regex(names: list[str]) -> re.Pattern | None:
    """English names as written (case-sensitive), longest first; an Estonian case ending of up to three letters
    may follow ("Moon Huti", "Pelican Town'is"), a longer word does not ("Moonfall")."""
    if not names:
        return None
    ordered = sorted(names, key=lambda s: (-len(s), s))
    return re.compile(r"(?<![\w'’])(" + "|".join(re.escape(t) for t in ordered)
                      + r")(?:['’-]?[a-zäöüõšž]{1,3})?(?![^\W\d_])")


def load_accepted(path: Path = ACCEPTED) -> list[dict]:
    """The owner's accepted identical groups: ``[{"rows": ["asset:key", ...], "reason": ...}]``."""
    return json.loads(Path(path).read_text(encoding="utf-8")) if Path(path).exists() else []


def check(rows, decisions: list[dict], confusable=None, accepted: list[dict] | None = None) -> Report:
    """Run the checks over ``(row, text)`` pairs (row: a mapping with id, asset, key, en; text: the shipped
    Estonian), as ``sdvet.build.shipped_rows`` yields them. ``confusable``: a ``sdvet.confusables.Checker`` for the
    look-alike check (skipped when None). ``accepted``: identical groups the owner keeps (``load_accepted``); a group
    is explained when one entry lists every one of its rows, so a new copy of the line is reported again."""
    rep = Report()
    for r, text in rows:
        grp = r["grp"] if "grp" in r.keys() else None
        rep.rows[r["id"]] = {"asset": r["asset"], "key": r["key"], "en": r["en"], "et": text,
                             "image": grp == IMAGE_GROUP, "grp": grp}
    dec = {}
    for d in decisions:
        if d.get("en") and d.get("et"):
            dec.setdefault(d["en"].lower(), d)
    rep.terms = len(dec)

    # 1./3. rows whose English has a term: the decided Estonian, else a rejected form, the English name left in, or
    # neither (glossary)
    rx = _term_regex([d["en"] for d in dec.values()])
    occ: dict[str, list[int]] = defaultdict(list)
    if rx:
        for i, r in rep.rows.items():
            for key in dict.fromkeys(m.group(1).lower() for m in rx.finditer(plain(r["en"]).lower())):
                occ[key].append(i)
    # decided names that keep a translated English word ("Stardrop Saloon" stays while Stardrop -> Tähepiisk) are
    # blanked out before looking for a left-in English name
    names = {k: _name_regex([d["en"]]) for k, d in dec.items() if d["et"].lower() != d["en"].lower()}
    names = {k: n for k, n in names.items() if not n.search(dec[k]["et"])}
    kept = [d["et"] for d in dec.values() if any(n.search(d["et"]) for n in names.values())]
    krx = re.compile("|".join(re.escape(k) for k in sorted(kept, key=len, reverse=True)), re.I) if kept else None
    for key, ids in occ.items():
        d = dec[key]
        found: dict[tuple[str, str], list[int]] = defaultdict(list)
        rejected = [f for f in d.get("rejected") or [] if f and f.lower() != d["et"].lower()]
        also = [a.lower() for a in d.get("also") or [] if a]
        for i in ids:
            et = plain(rep.rows[i]["et"])
            joined = image_joined(et) if rep.rows[i].get("image") else et
            if any(has_form(t, d["et"]) or any(a in t.lower() for a in also) for t in (et, joined)):
                continue  # a rejected form next to the decided one is not reported (often a different word)
            if hit := next((f for f in rejected if has_form(et, f, True) and not has_form(d["et"], f)), None):
                found["rejected", hit].append(i)
            elif key in names and names[key].search(krx.sub(" ", et) if krx else et):
                found["english", d["en"]].append(i)
            else:
                found["glossary", ""].append(i)
        for (kind, note), xs in found.items():
            rep.findings.append(Finding(kind, d["en"], d["et"], xs, note, d.get("residual")))

    # 2. identical masked English, different shipped Estonian
    groups: dict[str, list[int]] = defaultdict(list)
    for i, r in rep.rows.items():
        groups[line_key(r["asset"], r["key"], r["en"])].append(i)
    gids = {k: line_gid(k) for k in groups}
    ok_sets = [(set(a["rows"]), a.get("reason") or "accepted") for a in accepted or []]
    for lk, ids in groups.items():
        if len(ids) < 2:
            continue
        img = [i for i in ids if rep.rows[i].get("image")]
        en0 = plain(rep.rows[ids[0]]["en"]).strip()
        if img and len(WORD.findall(en0)) == 1 and len(en0) < 3:
            continue  # a letter on a sign or icon ("M", "T") abbreviates a different word on each
        if img:  # the same line on a sign: compared without the sign's line breaks and capitals
            variants = Counter(image_loose(rep.rows[i]["et"]) for i in ids)
        else:
            variants = Counter(aligned(rep.rows[i]["et"], rep.rows[i]["en"]) for i in ids)
        if len(variants) > 1:
            en = rep.rows[ids[0]]["en"]
            d = dec.get(norm(en).lower())
            shown = " | ".join(f"{unmasked(v)!r} ×{n}" for v, n in variants.most_common())
            names = {f"{rep.rows[i]['asset']}:{rep.rows[i]['key']}" for i in ids}
            ok = next((f"accepted in data/consistency_accepted.json: {why}" for s, why in ok_sets if names <= s), None)
            rep.findings.append(Finding("identical", en, shown, sorted(ids), "", (d.get("residual") if d else None) or ok,
                                        gid=gids[lk]))

    # 4. words that read as rude ones in the line's font
    if confusable is not None:
        hits: dict[tuple, list[int]] = defaultdict(list)
        for i, r in rep.rows.items():
            for h in confusable.line(i, r["asset"], r["key"], r["et"]):
                m = h.misreading
                swaps = ", ".join(f"{a}→{b}" for a, b in m.swaps)
                hits[m.word, m.reads_as, f"{h.location}: {swaps} in {'/'.join(h.fonts)}"].append(i)
        for (word, reads_as, note), ids in hits.items():
            accepted = word.lower() in confusable.words.accepted
            rep.findings.append(Finding("confusable", word, reads_as, sorted(ids), note,
                                        "accepted in data/confusable_words.txt" if accepted else None))
    return rep


# Image texts write line breaks as " / " (sdvet.images_sync); a long word may be split over two lines
IMAGE_BREAK = re.compile(r"\s*/\s*")


def image_joined(et: str) -> str:
    """An image text with its line breaks removed: "ZUZU / LINNA" -> "ZUZULINNA" (a compound split over lines)."""
    return IMAGE_BREAK.sub("", IMAGE_HYPHEN_BREAK.sub("", et))


IMAGE_HYPHEN_BREAK = re.compile(r"-\s*/\s*")  # "Kal- / maar": a word hyphenated over two lines


def image_loose(et: str) -> str:
    """An image text for comparing with copies of its line: hyphenated words joined, other line breaks as spaces,
    lower case, no end stop."""
    return norm(re.sub(r"\s+", " ", IMAGE_BREAK.sub(" ", IMAGE_HYPHEN_BREAK.sub("", et))).lower())


def unmasked(v: str) -> str:
    return PH.sub("·", v)


def check_store(store, groups=ALL_GROUPS, decisions: list[dict] | None = None, confusable=True,
                accepted: list[dict] | None = None, images: bool = True, segments: bool = True,
                near: bool = False, phrases: list[dict] | None = None) -> Report:
    """``confusable``: True loads the look-alike check from ``data/`` (``sdvet.confusables.Checker.load``), False
    skips it, or a ``Checker``. ``accepted``: None loads ``data/consistency_accepted.json``. ``images``: also check
    the image areas' texts (group ``image``, ``sdvet.images_sync``), marked as image rows in the findings.
    ``segments``: also the recurring-segment check (``sdvet.segments``: kind ``segment``; its dialogue-only groups
    are advisory), ``near`` with its near-duplicate pass (report only), ``phrases`` instead of data/phrases.json."""
    from sdvet.build import shipped_rows  # build imports this module lazily too
    from sdvet.confusables import Checker

    if confusable is True:
        confusable = Checker.load()
    rows = list(shipped_rows(store, set(groups) | ({IMAGE_GROUP} if images else set())))
    accepted = load_accepted() if accepted is None else accepted
    from sdvet.segments import owner_decisions

    # identical groups the owner marked "OK to differ" in the review tool's Consistency tab (consistency_decisions)
    accepted = accepted + [{"rows": json.loads(d["rows"] or "[]"),
                            "reason": "OK to differ (review tool)" + (f": {d['reason']}" if d["reason"] else "")}
                           for gid, d in owner_decisions(store.db).items()
                           if gid.startswith("line:") and d["action"] == "accept"]
    decisions = load_decisions() if decisions is None else decisions
    rep = check(rows, decisions, confusable or None, accepted)
    from sdvet.segments import open_image_requests

    explain_image_requests(rep, open_image_requests(store.db))
    if segments:
        from sdvet import segments as seg

        add_segments(rep, seg.check_store(store, rows=rows, phrases=phrases, glossary=decisions, accepted=accepted,
                                          near=near))
    return rep


def explain_image_requests(rep: Report, requested: set[str]) -> Report:
    """A finding whose rows are all image rows with an open change request (the Images tab's feedback, e.g. raised
    by the Consistency tab or ``sdvet.segments apply-phrases``) is explained: the image waits for its new lettering."""
    def asked(i: int) -> bool:
        return bool(rep.rows[i].get("image")) and rep.rows[i]["key"] in requested

    for f in rep.findings:
        if f.residual or not f.ids:
            continue
        if all(asked(i) for i in f.ids):
            f.residual = "image change requested (Images tab)"
        elif f.kind == "identical" and any(asked(i) for i in f.ids):
            rest = [i for i in f.ids if not asked(i)]  # the copies left agree: the others wait for their image
            forms = {image_loose(rep.rows[i]["et"]) if rep.rows[i].get("image")
                     else aligned(rep.rows[i]["et"], rep.rows[i]["en"]) for i in rest}
            if len(forms) == 1:
                f.residual = "the differing images have a change request (Images tab)"
    return rep


def add_segments(rep: Report, segrep) -> Report:
    """Add the findings of an ``sdvet.segments.SegmentReport`` to `rep` (kind ``segment``): groups in dialogue and
    events only are advisory; a group the owner accepted, or that waits for an image change, is explained."""
    from sdvet.segments import CONTEXTUAL

    rep.segments = segrep
    lines = [set(f.ids) for f in rep.findings if f.kind == "identical"]
    # a group of the same rows as an identical-lines finding is reported once, there
    segrep.groups = [g for g in segrep.groups if not any({m.id for m in g.members} <= x for x in lines)]
    for g in segrep.groups:
        shown = " | ".join(f"{v['text']!r} ×{v['count']}" if v["found"] else f"(not found) ×{v['count']}"
                           for v in g.variants())
        if g.expected:
            shown = f"decided {g.expected!r} ({g.expected_from}); has " + shown
        ids = sorted({m.id for m in g.members})
        for m in g.members:  # keep the row table complete for by_row/write
            rep.rows.setdefault(m.id, {"asset": m.asset, "key": m.key, "en": m.en, "et": m.et, "image": m.image,
                                       "grp": m.grp})
        rep.findings.append(Finding("segment", g.en, shown, ids, g.category, g.explained,
                                    advisory=g.category in CONTEXTUAL, gid=g.gid))
    return rep


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m sdvet.consistency")
    ap.add_argument("--db", type=Path, default=WORK / "strings.db")
    ap.add_argument("--groups", default=",".join(ALL_GROUPS))
    ap.add_argument("--decisions", type=Path, default=DECISIONS)
    ap.add_argument("--accepted", type=Path, default=ACCEPTED, help="the owner's accepted identical groups")
    ap.add_argument("--out", type=Path, default=WORK, help="report directory (outside the repo: it quotes game text)")
    ap.add_argument("--strict", action="store_true", help="exit 1 when there are unexplained findings")
    ap.add_argument("--no-images", action="store_true", help="leave the image rows (group image) out")
    ap.add_argument("--no-segments", action="store_true", help="skip the recurring-segment check (sdvet.segments)")
    a = ap.parse_args(argv)
    from sdvet.db import Store

    if not a.db.expanduser().exists():
        raise SystemExit(f"{a.db} not found")
    rep = check_store(Store(a.db.expanduser()), [g.strip() for g in a.groups.split(",") if g.strip()],
                      load_decisions(a.decisions), accepted=load_accepted(a.accepted), images=not a.no_images,
                      segments=not a.no_segments, near=not a.no_segments)
    out = a.out.expanduser().resolve()
    if out == ROOT or ROOT in out.parents:
        raise SystemExit(f"{out} is inside the repo; the report quotes game text")
    tsv, txt = rep.write(out)
    print(rep.summary())
    print(f"report: {txt}  {tsv}")
    if a.strict and rep.problems():
        raise SystemExit(1)


if __name__ == "__main__":
    main()
