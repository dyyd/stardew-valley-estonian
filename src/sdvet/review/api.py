"""Data side of the review tool: browsing, search, filters, row details and checked saves.

Everything the page shows comes from here; ``server.py`` only maps URLs to these methods. The Estonian a row ships
is ``sdvet.build.shipped_text`` (the same function the build uses), and a save is checked with ``sdvet.mask.check``
plus the game fonts' character sets (``tools/font_audit.py``) before it is stored as an owner review.

Identical lines (issue #30): rows whose masked English is the same (``sdvet.consistency.line_key``) are copies of one
line. With ``grouped`` the list shows each such group once (``copies``, ``differ`` when the copies ship different
Estonian), a row's details list its copies, and a save with ``ids`` (or ``apply_to_group``) stores the review on
every listed copy, each as its own review row with its own checks; the Estonian is carried over to each copy with
the codes at the same placeholder ids (``sdvet.consistency.transfer``). The "inconsistent" filter shows the rows the
consistency check (``sdvet.consistency``, issue #31) reports, recurring segments (``sdvet.segments``) included; the
Consistency tab (``sdvet.review.consistency_tab``) lists the groups and records the owner's decision on each.

History (issue #32): a row's details list every version of its Estonian (``history``): the engine drafts and every
review row, oldest first, with who made it, what it did and when; the review whose text ships (``Store.decision``)
is marked. A save with action ``revert`` stores one of those versions again as a normal owner edit (same checks as
an edit; nothing is deleted). Rows whose shipped text is an automatic Grok edit (``grok-review-auto`` decides) are
marked ``grok_auto`` and can be listed with the ``grok_auto`` filter. Rows whose committed translation was imported
after the game's English changed (``sdvet.translations``, issue #64) are marked ``stale`` and listed by the ``stale``
filter until a person saves them; the old Estonian is the ``import-stale`` draft in their history.

Image rows (issue #76): the image areas' texts (group ``image``) are a read-only mirror of the image pipeline
(``sdvet.images_sync``). They are listed like any row (the "image" group), with ``image`` set and, in a row's
details, ``image`` = {status, source, regions, why, link}: the link opens the area in the Images tab, where changes
are asked for. Every save on them (approve, edit, Grok, revert, flag, also as a copy) is refused with 403; they are
never copies of a game line, not in the review queue and not "unreviewed".

Calibration (issue #12): mode ``rate`` lists the fixed calibration sample (``sdvet.review.calibration``) in rating
order, each row with its newest rating. A save with ``naturalness`` (1-5, approve/edit/Grok/revert only) stores the
rating on the row's owner review together with ``needed_edit`` (approve 0, any change 1); ``calibration()`` is the
progress and the report comparing the ratings with each signal.
"""

from __future__ import annotations

import importlib.util
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from sdvet import consistency
from sdvet.review import calibration
from sdvet.build import ENGINE, choose, shipped_text, split_key
from sdvet.db import DECISION_SQL, IMAGE_GROUP, PEOPLE, PERSON_SQL, Store, is_person
from sdvet.extract import GROUPS, group_of
from sdvet.mask import check, mask
from sdvet.passes.claude_batches import align
from sdvet.textmode import FALLBACK_FORBIDDEN as _TEXTMODE_FORBIDDEN
from sdvet.textmode import allowed_chars, fallback
from sdvet.translations import STALE_ENGINE

# Reviews saved by this tool: a person's reviews (sdvet.db.PEOPLE), so a later machine edit never replaces them.
REVIEWER = "owner-review"
assert REVIEWER in PEOPLE
# Score signals shown when present (PLAN.md, issue #3), besides the older "confidence".
SIGNALS = ("cometkiwi", "backtrans_chrf", "slor", "judge", "agreement", "confidence")
GROK = "grok-review"
GROK_AUTO = "grok-review-auto"  # Grok suggestions applied by a machine pass (tools/import_grok_review.py)
# Characters the vanilla game fonts are known to lack (font audit), used when the unpacked fonts are not available;
# the glyph bundle adds some of them back (textmode.allowed_chars).
FALLBACK_SHOWN = "šžŠŽ–—„“”’…"
FALLBACK_FORBIDDEN = set(FALLBACK_SHOWN) | {"\u00a0"}  # no-break space
assert FALLBACK_FORBIDDEN <= _TEXTMODE_FORBIDDEN
PAGE = 50
ROOT = Path(__file__).resolve().parents[3]

# The newest person's review of row s (sdvet.db.PEOPLE or NULL; machine reviews don't count, issue #19). The row is
# proofread when that is an accept/pick/edit (same rule as tools/progress.py), and flagged when it is a flag. A
# flagged row still ships its text (Store.decision); the flag only asks for a person's attention.
_PERSON_LAST = f"(SELECT r.action FROM reviews r WHERE r.string_id = s.id AND {PERSON_SQL} ORDER BY r.id DESC LIMIT 1)"
_PROOFREAD = f"COALESCE({_PERSON_LAST} != 'flag', 0)"
_FLAGGED = f"COALESCE({_PERSON_LAST} = 'flag', 0)"
# The shipped text of row s is an automatic Grok edit: the review that decides (Store.decision) is grok-review-auto.
_GROK_AUTO = (f"COALESCE((SELECT r.reviewer FROM reviews r WHERE r.string_id = s.id AND {DECISION_SQL}) = "
              f"'{GROK_AUTO}', 0)")
# Stale (issue #64): the committed translation was imported while the game's English had changed
# (sdvet.translations): kept as an import-stale candidate, not shipped, until a person saves the row.
_STALE = (f"(EXISTS (SELECT 1 FROM candidates c WHERE c.string_id = s.id AND c.engine = '{STALE_ENGINE}') "
          f"AND NOT {_PROOFREAD})")


# --- fonts -----------------------------------------------------------------------------------------------------


def load_font_chars(content: Path | None) -> tuple[dict[str, set[str]] | None, str]:
    """The SpriteFont character sets from the unpacked game content, or (None, why not)."""
    audit_py = ROOT / "tools" / "font_audit.py"
    if content is None:
        return None, "no --content given"
    if not (content / "Fonts").is_dir():
        return None, f"no unpacked game fonts in {content}"
    if not audit_py.exists():
        return None, f"{audit_py} not found"
    spec = importlib.util.spec_from_file_location("font_audit", audit_py)
    fa = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fa)
    try:
        return {f: fa.spritefont_chars(content, f) for f in fa.SPRITEFONTS}, f"game fonts in {content}"
    except (OSError, ValueError, KeyError) as e:
        return None, f"cannot read the fonts in {content}: {e}"


# --- placeholder chips -----------------------------------------------------------------------------------------

_PH = re.compile(r'<x id="(\d+)"/>')
# %-codes found in the real English lines (dialogue, events, mail); the game pastes these in at runtime.
_PERCENT = {"farm": "farm name", "pet": "pet name", "spouse": "spouse name", "kid1": "child 1", "kid2": "child 2",
            "noun": "random noun", "adj": "random adjective", "place": "random place", "name": "random name",
            "favorite": "favourite thing", "band": "band name", "book": "book title", "year": "year",
            "season": "season", "time": "time of day", "firstnameletter": "first letter",
            "secretsanta": "secret friend", "noturn": "doesn't turn", "fork": "branch point"}
# Bracket codes whose first word alone is not a readable name (credits, 1.6 signs).
_BRACKET = {"image": "credits image", "link": "credits link", "textcolor": "text colour", "letterbg": "letter background",
            "farmerstat": "farmer stat"}
_DIALOGUE_CMD = {"$q": "question", "$query": "question", "$r": "answer", "$c": "random chance", "$d": "if world state",
                 "$p": "if earlier answer", "$action": "action"}


def _words(name: str) -> str:
    """``FishType`` -> "fish type"."""
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name).lower()


def label(code: str) -> str:
    """A readable name for a game code: ``@`` -> "player name", ``#$b#`` -> "new box"."""
    if code == "@":
        return "player name"
    if code.startswith("%item"):
        return "attached item"
    if code.startswith("%revealtaste"):
        return "reveals gift taste"
    if m := re.fullmatch(r"%([a-z][a-z0-9]*)", code):
        return _PERCENT.get(m.group(1), m.group(1))
    if m := re.fullmatch(r"\{(\d+)\}", code):
        return f"value {int(m.group(1)) + 1}"
    if m := re.fullmatch(r"\{([A-Za-z][^{}:]*)(?::[^{}]*)?\}", code):
        return _words(m.group(1))
    if re.fullmatch(r"\[\d+(?: \d+)*\]", code):
        return "gift item"
    if m := re.fullmatch(r"\[([A-Za-z]+)[^\]]*\]", code):
        word = m.group(1)
        return "item" if word.lower().startswith("item") else _BRACKET.get(word.lower(), _words(word))
    if m := re.fullmatch(r"(\$[a-z]+) .*", code):
        return _DIALOGUE_CMD.get(m.group(1), m.group(1))
    return {"#$b#": "new box", "#$e#": "end", "^": "split", "#": "segment break", "|": "or", "\n": "line break",
            "[#]": "title", "${": "gender switch", "}$": "end switch", "<": "heart", "=": "star", "~": "wave"}.get(
        code, "portrait" if re.fullmatch(r"\$(?:[a-z]|\d+)", code) else code)


def chips(text: str | None) -> list:
    """Split a line into plain strings and code chips ``{"code", "label", "kind"}`` for display."""
    if text is None:
        return []
    masked, tokens = mask(text)
    by_id = {t.id: t for t in tokens}
    out, pos = [], 0
    for m in _PH.finditer(masked):
        if m.start() > pos:
            out.append(masked[pos:m.start()])
        t = by_id[int(m.group(1))]
        out.append({"code": t.text, "label": label(t.text), "kind": t.kind})
        pos = m.end()
    if pos < len(masked):
        out.append(masked[pos:])
    return out


# --- the review service ----------------------------------------------------------------------------------------


class Review:
    def __init__(self, store: Store, content: Path | None = None, full_mode: bool = False):
        """full_mode: the glyph bundle exists, so the pack ships š ž „ “ ” … – with Font Smasher
        (``sdvet.textmode``); the font check then accepts them."""
        self.store = store
        self.db = store.db
        self.db.create_function("sdvet_group", 1, group_of, deterministic=True)
        with self.db:  # per-row lookups below; without them every row scans the whole table
            self.db.execute("CREATE INDEX IF NOT EXISTS reviews_string ON reviews(string_id)")
            self.db.execute("CREATE INDEX IF NOT EXISTS candidates_string ON candidates(string_id)")
        self.fonts, self.font_source = load_font_chars(content)
        self.full_mode = full_mode
        self.allowed = allowed_chars(full_mode)
        self._queue_cache = None
        self._groups_cache = None
        self._consistency_cache = None
        self._inconsistent: set[int] = set()
        self.db.create_function("sdvet_inconsistent", 1, lambda i: i in self._inconsistent)

    # --- checks ---------------------------------------------------------------------------------------------
    def problems(self, en: str, text: str, max_len: int | None = None) -> tuple[list[str], list[str]]:
        """(errors, warnings) for an Estonian line. Errors block a save: placeholders not kept exactly once or a
        case ending glued to a runtime slot (``mask.check``), characters the fonts lack. Warnings: over the limit,
        counted on the fallback spelling (sh/zh, ...), the longer one."""
        tokens = mask(en)[1]
        errors = []
        problems = check(align(text, tokens), tokens)
        for p in problems:
            kind, _, tid = p.partition(":")
            code = next((t.text for t in tokens if str(t.id) == tid), None)
            if code is None:  # "unknown": described below by comparing the codes
                continue
            name = f"{label(code)} ({code!r})"
            if kind == "missing" and code == "@" and (glued := re.search(r"@[A-Za-z]+", text)):
                # "@ile" is not the code any more (mask leaves "@word" alone), so it reads as missing
                errors.append(f"case ending glued to {name}: {glued.group(0)!r}")
                continue
            errors.append({"missing": f"{name} is missing", "duplicated": f"{name} appears more than once",
                           "inflected": f"case ending glued to {name}"}.get(kind, p))
        if any(p.startswith("unknown:") for p in problems):
            have, want = Counter(t.text for t in mask(text)[1]), Counter(t.text for t in tokens)
            for code, n in sorted((have - want).items()):
                errors.append(f"{label(code)} ({code!r}) appears more often than in English"
                              if want[code] else f"{label(code)} ({code!r}) is not in the English line")
        bad = self.bad_chars(en, text)
        if bad:
            errors.append("the game font cannot draw: " + " ".join(repr(c) for c in bad))
        warnings = []
        if max_len and len(fallback(text)) > max_len:
            warnings.append(f"{len(fallback(text))} characters (sh/zh spelling), limit {max_len}")
        return errors, warnings

    def bad_chars(self, en: str, text: str) -> list[str]:
        if self.fonts is None:
            return sorted({c for c in text if c in FALLBACK_FORBIDDEN - self.allowed and c not in en})
        return sorted({c for chars in self.fonts.values() for c in text
                       if c not in chars and c not in self.allowed and c not in "\n\r" and c not in en})

    # --- meta / progress ------------------------------------------------------------------------------------
    def meta(self) -> dict:
        speakers = [r[0] for r in self.db.execute(
            "SELECT speaker FROM strings WHERE speaker IS NOT NULL GROUP BY speaker ORDER BY speaker")]
        signals = [r[0] for r in self.db.execute("SELECT DISTINCT signal FROM scores ORDER BY signal")]
        images = self.db.execute("SELECT 1 FROM strings WHERE grp = ? LIMIT 1", (IMAGE_GROUP,)).fetchone()
        return {"groups": [*GROUPS, *([IMAGE_GROUP] if images else [])], "speakers": speakers, "signals": signals,
                "shown_signals": SIGNALS,
                "fonts": self.font_source if self.fonts is not None else None,
                "full_mode": self.full_mode,
                "fonts_note": None if self.fonts is not None else
                f"Font check uses the known forbidden set ({FALLBACK_SHOWN} and "
                f"no-break space{', minus the glyph bundle' if self.full_mode else ''}): {self.font_source}. "
                "Pass --content <unpacked dir> for the real fonts.",
                "reviewer": REVIEWER}

    def _consistency_stamp(self) -> tuple:
        return (self.db.execute("SELECT MAX(id), COUNT(*) FROM reviews").fetchone()[:],
                self.db.execute("SELECT MAX(id), COUNT(*) FROM candidates").fetchone()[:],
                self.db.execute("SELECT COUNT(*), MAX(id), TOTAL(LENGTH(en)) FROM strings").fetchone()[:],
                self.db.execute("SELECT MAX(id), COUNT(*) FROM consistency_decisions").fetchone()[:],
                self.db.execute("SELECT MAX(id), COUNT(*), COUNT(resolved) FROM image_feedback").fetchone()[:])

    def consistency_cached(self):
        """The consistency report if the cached one is current, else None: never runs the check (seconds), so the
        tab bar's count (``/api/nav``) stays cheap."""
        from sdvet.segments import ensure_schema

        ensure_schema(self.db)
        if self._consistency_cache is None or self._consistency_cache[0] != self._consistency_stamp():
            return None
        return self._consistency_cache[1]

    def tree(self) -> dict:
        """Reviewed/total per group, asset and character, groups in GROUPS order, assets alphabetical."""
        rows = self.db.execute(f"""SELECT COALESCE(s.grp, sdvet_group(s.asset)) g, s.asset, s.speaker,
                                   {_PROOFREAD} AS done FROM strings s""").fetchall()
        groups: dict[str, dict] = {}
        speakers: dict[str, list[int]] = {}
        for r in rows:
            g = groups.setdefault(r["g"], {"group": r["g"], "total": 0, "done": 0, "assets": {}})
            a = g["assets"].setdefault(r["asset"], {"asset": r["asset"], "total": 0, "done": 0})
            for x in (g, a):
                x["total"] += 1
                x["done"] += r["done"]
            if r["speaker"]:
                sp = speakers.setdefault(r["speaker"], [0, 0])
                sp[0] += 1
                sp[1] += r["done"]
        order = {g: i for i, g in enumerate(GROUPS)}
        out = sorted(groups.values(), key=lambda g: (order.get(g["group"], 99), g["group"]))
        for g in out:
            g["assets"] = sorted(g["assets"].values(), key=lambda a: a["asset"])
        text = [r for r in rows if r["g"] != IMAGE_GROUP]  # image rows are proofread in the Images tab
        return {"groups": out, "total": len(rows), "done": sum(r["done"] for r in rows),
                "text_total": len(text), "text_done": sum(r["done"] for r in text),
                "speakers": [{"speaker": s, "total": t, "done": d} for s, (t, d) in sorted(speakers.items())]}

    # --- listing --------------------------------------------------------------------------------------------
    def _where(self, f: dict) -> tuple[str, list]:
        """SQL condition for the filters: group, asset, speaker, q (text, id or key), unreviewed, flagged, grok,
        grok_auto, stale, low, inconsistent."""
        cond, args = ["1"], []
        if f.get("group"):
            cond.append("COALESCE(s.grp, sdvet_group(s.asset)) = ?")
            args.append(f["group"])
        if f.get("asset"):
            cond.append("s.asset = ?")
            args.append(f["asset"])
        if f.get("speaker"):
            cond.append("s.speaker = ?")
            args.append(f["speaker"])
        if f.get("unreviewed"):  # image rows are never reviewed here (read-only)
            cond.append(f"NOT {_PROOFREAD} AND COALESCE(s.grp, '') != '{IMAGE_GROUP}'")
        if f.get("flagged"):  # a person's newest review is a flag
            cond.append(_FLAGGED)
        if f.get("inconsistent"):  # in a finding of the consistency check
            self._inconsistent = set(self.consistency()[1])
            cond.append("sdvet_inconsistent(s.id)")
        if f.get("grok"):
            cond.append("EXISTS (SELECT 1 FROM candidates c WHERE c.string_id = s.id AND c.engine = ?)")
            args.append(GROK)
        if f.get("grok_auto"):  # the shipped text is an automatic Grok edit
            cond.append(_GROK_AUTO)
        if f.get("stale"):  # an imported translation whose English changed since (sdvet.translations)
            cond.append(_STALE)
        if f.get("low"):  # "signal:threshold", on the row or one of its candidates
            sig, _, thr = f["low"].partition(":")
            cond.append("EXISTS (SELECT 1 FROM scores sc WHERE sc.string_id = s.id AND sc.signal = ? AND sc.value < ?)")
            args += [sig, float(thr or 0.5)]
        if q := (f.get("q") or "").strip():
            like = f"%{q}%"
            alts = ["s.en LIKE ?", "s.key LIKE ?", "s.asset || ':' || s.key = ?",
                    "EXISTS (SELECT 1 FROM candidates c WHERE c.string_id = s.id AND c.text LIKE ?)",
                    "EXISTS (SELECT 1 FROM reviews r WHERE r.string_id = s.id AND r.text LIKE ?)"]
            args += [like, like, q, like, like]
            if re.fullmatch(r"#?\d+", q):
                alts.append("s.id = ?")
                args.append(int(q.lstrip("#")))
            cond.append("(" + " OR ".join(alts) + ")")
        return " AND ".join(cond), args

    def _brief(self, ids: list[int], extra: dict[int, dict] | None = None) -> list[dict]:
        if not ids:
            return []
        marks = ",".join("?" * len(ids))
        rows = {r["id"]: r for r in self.db.execute(
            f"SELECT s.id, s.asset, s.key, s.en, s.speaker, s.grp, s.max_len, {_PROOFREAD} AS done, "
            f"{_FLAGGED} AS flagged, {_GROK_AUTO} AS grok_auto, {_STALE} AS stale FROM strings s "
            f"WHERE s.id IN ({marks})", ids)}
        grok = {r[0] for r in self.db.execute(
            f"SELECT DISTINCT string_id FROM candidates WHERE engine = ? AND string_id IN ({marks})", [GROK, *ids])}
        out = []
        for i in ids:
            r = rows[i]
            text, reason = shipped_text(self.store, r)
            out.append({"id": i, "asset": r["asset"], "key": r["key"], "speaker": r["speaker"],
                        "group": r["grp"] or group_of(r["asset"]), "en": r["en"], "et": text,
                        "ship": reason, "done": bool(r["done"]), "grok": i in grok, "flagged": bool(r["flagged"]),
                        "grok_auto": bool(r["grok_auto"]), "stale": bool(r["stale"]),
                        "image": r["grp"] == IMAGE_GROUP, **(extra or {}).get(i, {})})
        return out

    def list(self, mode: str = "browse", offset: int = 0, limit: int = PAGE, grouped: bool = False, **f) -> dict:
        """One page of rows. browse/search: game order (group, asset, then extraction order = order in the file and
        in the event script). queue: the worst-first review queue (``Store.queue``) restricted to the filters.
        rate: the calibration sample in rating order (never grouped: the sample has one copy of each line), each row
        with ``pos``, ``proofread_before`` and its newest ``rating`` (or None).
        ``grouped``: identical lines (``copies``) shown once, at the first matching copy; ``total`` counts groups."""
        where, args = self._where(f)
        if mode == "rate":
            match = {r[0] for r in self.db.execute(f"SELECT s.id FROM strings s WHERE {where}", args)}
            sample = [x for x in calibration.ensure(self.store) if x["string_id"] in match]
            page = sample[offset:offset + limit]
            ids = [x["string_id"] for x in page]
            rated = calibration.ratings(self.store, ids)
            extra = {x["string_id"]: {"pos": x["pos"], "proofread_before": x["proofread_before"],
                                      "rating": rated.get(x["string_id"])} for x in page}
            return {"total": len(sample), "offset": offset, "rows": self._brief(ids, extra)}
        if mode == "queue":
            match = {r[0] for r in self.db.execute(f"SELECT s.id FROM strings s WHERE {where}", args)}
            q = [r for r in self._queue() if r["id"] in match]
            if grouped:
                q = self._collapse(q, lambda r: r["id"])
            page = q[offset:offset + limit]
            extra = {r["id"]: {"priority": round(r["priority"], 3)} for r in page}
            ids = [r["id"] for r in page]
            return {"total": len(q), "offset": offset, "rows": self._brief(ids, self._copies_extra(ids, extra, grouped))}
        order = " ".join(f"WHEN '{g}' THEN {i}" for i, g in enumerate(GROUPS))
        sql = (f"SELECT s.id FROM strings s WHERE {where} ORDER BY CASE COALESCE(s.grp, sdvet_group(s.asset)) "
               f"{order} ELSE 99 END, s.asset, s.id")
        if grouped:
            all_ids = self._collapse([r[0] for r in self.db.execute(sql, args)], lambda i: i)
            total, ids = len(all_ids), all_ids[offset:offset + limit]
        else:
            total = self.db.execute(f"SELECT COUNT(*) FROM strings s WHERE {where}", args).fetchone()[0]
            ids = [r[0] for r in self.db.execute(sql + " LIMIT ? OFFSET ?", [*args, limit, offset])]
        return {"total": total, "offset": offset, "rows": self._brief(ids, self._copies_extra(ids, None, grouped))}

    # --- identical lines (issue #30) --------------------------------------------------------------------------
    def _groups(self) -> tuple[dict[int, str], dict[str, list[int]]]:
        """(row id -> group key, group key -> row ids in id order), reused while the English is unchanged."""
        stamp = self.db.execute("SELECT COUNT(*), MAX(id), TOTAL(LENGTH(en)) FROM strings").fetchone()[:]
        if self._groups_cache is None or self._groups_cache[0] != stamp:
            key_of, members = {}, defaultdict(list)
            for r in self.db.execute("SELECT id, asset, key, en FROM strings WHERE COALESCE(grp, '') != ? "
                                     "ORDER BY id", (IMAGE_GROUP,)):  # an image row is never a copy of a line
                key_of[r["id"]] = k = consistency.line_key(r["asset"], r["key"], r["en"])
                members[k].append(r["id"])
            self._groups_cache = (stamp, key_of, dict(members))
        return self._groups_cache[1], self._groups_cache[2]

    def copies(self, string_id: int) -> list[int]:
        """Ids of every copy of the row's line (the row itself included), in id order."""
        key_of, members = self._groups()
        return members.get(key_of.get(string_id), [string_id])

    def _collapse(self, items: list, id_of) -> list:
        key_of, _ = self._groups()
        seen, out = set(), []
        for x in items:
            k = key_of.get(id_of(x))
            if k not in seen:
                seen.add(k)
                out.append(x)
        return out

    def _copies_extra(self, ids: list[int], extra: dict | None, grouped: bool) -> dict:
        extra = dict(extra or {})
        if not grouped:
            return extra
        for i in ids:
            cs = self.copies(i)
            extra[i] = {**extra.get(i, {}), "copies": len(cs), "differ": len(cs) > 1 and self._differ(cs)}
        return extra

    def _differ(self, ids: list[int]) -> bool:
        """True when the copies do not all ship the same Estonian (codes compared by placeholder id)."""
        seen = set()
        for r in self.db.execute(f"SELECT id, asset, key, en FROM strings WHERE id IN ({','.join('?' * len(ids))})",
                                 ids):
            text = shipped_text(self.store, r)[0]
            seen.add(None if text is None else consistency.aligned(text, r["en"]))
        return len(seen) > 1

    def group(self, string_id: int) -> list[dict]:
        """Every copy of the row's line, as list rows; ``norm``: the Estonian with the codes as placeholder ids, to
        compare copies whose codes differ (a portrait ``$h`` vs ``$s``)."""
        return [{**b, "norm": None if b["et"] is None else consistency.aligned(b["et"], b["en"])}
                for b in self._brief(self.copies(string_id))]

    # --- consistency check (issue #31) ------------------------------------------------------------------------
    def consistency(self) -> tuple[str, dict[int, list[str]]]:
        """(summary, row id -> messages) of ``sdvet.consistency`` over every group's shipped text, reused while
        nothing changed (it reads every row: seconds on the real DB)."""
        rep = self.consistency_report()
        return rep.summary(), self._consistency_cache[2]

    def consistency_report(self):
        """The full ``sdvet.consistency`` report (with the recurring segments, ``sdvet.segments``), cached until a
        review, draft, string, consistency decision or image request changes."""
        from sdvet.segments import ensure_schema

        ensure_schema(self.db)
        stamp = self._consistency_stamp()
        if self._consistency_cache is None or self._consistency_cache[0] != stamp:
            rep = consistency.check_store(self.store, near=True)
            self._consistency_cache = (stamp, rep, rep.by_row())
        return self._consistency_cache[1]

    def _queue(self) -> list[dict]:
        """``Store.queue`` in full, reused while nothing changed (it reads every row: ~0.5 s on 16k rows)."""
        stamp = (self.db.execute("SELECT MAX(id) FROM reviews").fetchone()[0],
                 self.db.execute("SELECT MAX(id), COUNT(*) FROM candidates").fetchone()[:],
                 self.db.execute("SELECT COUNT(*), SUM(value) FROM scores").fetchone()[:])
        if self._queue_cache is None or self._queue_cache[0] != stamp:
            images = {r[0] for r in self.db.execute("SELECT id FROM strings WHERE grp = ?", (IMAGE_GROUP,))}
            self._queue_cache = (stamp, [r for r in self.store.queue(limit=10 ** 9) if r["id"] not in images])
        return self._queue_cache[1]

    # --- one row --------------------------------------------------------------------------------------------
    def context(self, r) -> list[dict]:
        """The neighbouring lines: the whole event script / record (``#q``/``#f`` keys of one entry, up to 40
        lines), otherwise three rows either side in the same asset."""
        base, kind, _ = split_key(r["key"])
        if kind:
            ids = [x["id"] for x in self.db.execute(
                "SELECT id, key FROM strings WHERE asset = ? AND (key LIKE ? ESCAPE '!') ORDER BY id",
                (r["asset"], r["key"].split("#")[0].replace("!", "!!").replace("%", "!%").replace("_", "!_") + "#%"))
                   if split_key(x["key"])[0] == base]
            if len(ids) <= 40:
                return self._brief(ids)
        before = [x[0] for x in self.db.execute(
            "SELECT id FROM strings WHERE asset = ? AND id < ? ORDER BY id DESC LIMIT 3", (r["asset"], r["id"]))]
        after = [x[0] for x in self.db.execute(
            "SELECT id FROM strings WHERE asset = ? AND id > ? ORDER BY id LIMIT 3", (r["asset"], r["id"]))]
        return self._brief([*reversed(before), r["id"], *after])

    def history(self, string_id: int) -> list[dict]:
        """Every version of the row's Estonian, oldest first: the engine drafts (``kind`` "draft", ``who`` the
        engine) and every review row (``kind`` "review", ``who`` the reviewer, "review tool" for NULL), with
        ``action``, ``text`` (a flag's note), ``created`` and ``person`` (``sdvet.db.PEOPLE``). ``shipped`` marks
        the version the pack ships (``choose``: the deciding review, else the latest main-engine draft)."""
        decision = self.store.decision(string_id)
        chosen, reason = choose(self.store, string_id)
        drafts = self.db.execute("SELECT id, engine, source, text, problems, created FROM candidates "
                                 "WHERE string_id = ? ORDER BY id", (string_id,)).fetchall()
        main = [c["id"] for c in drafts if c["engine"] == ENGINE]
        out = [{"kind": "draft", "id": c["id"], "who": c["engine"], "action": "draft", "text": c["text"],
                "created": c["created"], "person": False, "source": c["source"],
                "problems": json.loads(c["problems"]),
                "shipped": reason == "candidate" and bool(main) and c["id"] == main[-1]} for c in drafts]
        out += [{"kind": "review", "id": r["id"], "who": r["reviewer"] or "review tool", "action": r["action"],
                 "text": r["text"], "created": r["created"], "person": is_person(r["reviewer"]),
                 "shipped": decision is not None and r["id"] == decision["id"] and chosen is not None}
                for r in self.db.execute("SELECT id, action, text, created, reviewer FROM reviews "
                                         "WHERE string_id = ? ORDER BY id", (string_id,))]
        # drafts usually come before any review; same-second rows keep table order (drafts, then reviews)
        return sorted(out, key=lambda h: h["created"] or "")

    def row(self, string_id: int) -> dict | None:
        if not self.db.execute("SELECT 1 FROM strings WHERE id = ?", (string_id,)).fetchone():
            return None
        d = self.store.row(string_id)
        shipped, reason = shipped_text(self.store, d)
        chosen, _ = choose(self.store, string_id)
        errors, warnings = self.problems(d["en"], shipped, d["max_len"]) if shipped else ([], [])
        grok = [c for c in d["candidates"] if c["engine"] == GROK]
        scores = dict(d["scores"])  # row scores first, then those of the latest main-engine candidate
        for c in reversed([c for c in d["candidates"] if c["engine"] == ENGINE]):
            for k, v in c["scores"].items():
                scores.setdefault(k, v)
        return {**{k: d[k] for k in ("id", "asset", "key", "en", "speaker", "grp", "max_len", "status")},
                "group": d["grp"] or group_of(d["asset"]),
                "sources": d["sources"], "en_chips": chips(d["en"]),
                "et": shipped, "et_chips": chips(shipped), "ship": reason, "chosen": chosen,
                "errors": errors, "warnings": warnings,
                "grok": [{"text": c["text"], "chips": chips(c["text"]),
                          "severity": next((p.split(":", 1)[1] for p in c["problems"]
                                            if p.startswith("grok-flag:")), None),
                          "problems": [p for p in c["problems"] if not p.startswith("grok-flag:")]} for c in grok],
                "candidates": [{"engine": c["engine"], "source": c["source"], "text": c["text"],
                                "problems": c["problems"], "scores": c["scores"]} for c in d["candidates"]],
                "scores": {k: scores[k] for k in SIGNALS if k in scores},
                "reviews": d["reviews"], "history": self.history(string_id),
                "grok_auto": (self.store.decision(string_id) or {}).get("reviewer") == GROK_AUTO,
                "context": self.context(d),
                "rating": calibration.ratings(self.store, [string_id]).get(string_id),
                "copies": self.group(string_id) if len(self.copies(string_id)) > 1 else [],
                # findings of the last consistency run (made by the "inconsistent" filter), if any
                "consistency": self._consistency_cache[2].get(string_id, []) if self._consistency_cache else None,
                "image": self.image_info(d) if d["grp"] == IMAGE_GROUP else None}

    def image_info(self, d) -> dict:
        """What the Images tab says about an image row (``image_texts``) and the link to the area there."""
        from urllib.parse import quote  # noqa: PLC0415

        t = self.db.execute("SELECT status, source, regions, why, synced FROM image_texts WHERE string_id = ?",
                            (d["id"],)).fetchone()
        info = dict(t) if t else {"status": None, "source": None, "regions": "[]", "why": "[]", "synced": None}
        info["regions"] = json.loads(info["regions"] or "[]")
        info["why"] = json.loads(info["why"] or "[]")
        info["link"] = "/images#card=" + quote(d["key"], safe="")
        return info

    def read_only(self, ids: list[int]) -> list[int]:
        """The image rows among ``ids``: read-only, never saved here."""
        if not ids:
            return []
        return [r[0] for r in self.db.execute(
            f"SELECT id FROM strings WHERE grp = ? AND id IN ({','.join('?' * len(ids))})", [IMAGE_GROUP, *ids])]

    # --- saving ---------------------------------------------------------------------------------------------
    def save(self, data: dict) -> tuple[int, dict]:
        """Store a review as the owner's. ``action``: approve (the shipped text as it is), edit (``text``), grok
        (the Grok suggestion), revert (an earlier version from ``history``: ``review_id`` or ``candidate_id``, saved as
        an edit), flag (``note``); ``dry`` only checks. Returns (HTTP status, body); a failed check
        stores nothing.

        Identical lines: ``ids`` (copies of the row's line, ``copies``) or ``apply_to_group`` (all of them) stores
        the review on each copy too, as its own review row. The text (row ``id``'s approved, edited or Grok text) is
        carried over to each copy by placeholder id and checked per copy; one failing copy stores nothing. A copy
        whose own shipped choice already is that text gets an accept, the others an edit."""
        try:
            sid = int(data["id"])
        except (KeyError, TypeError, ValueError):
            return 400, {"error": "id missing"}
        r = self.db.execute("SELECT id, asset, key, en, max_len FROM strings WHERE id = ?", (sid,)).fetchone()
        if r is None:
            return 404, {"error": f"row {sid} not found"}
        if self.read_only([sid]):
            return 403, {"error": "read-only image row: its text comes from the image pipeline; ask for a change in "
                                  "the Images tab", "image": self.image_info(r)}
        targets = [sid]
        if data.get("apply_to_group") or data.get("ids"):
            copies = self.copies(sid)
            try:
                wanted = copies if data.get("apply_to_group") else [int(i) for i in data["ids"]]
            except (TypeError, ValueError):
                return 400, {"error": "ids must be a list of row ids"}
            if strays := sorted(set(wanted) - set(copies)):
                return 422, {"error": f"not copies of row {sid}'s line: {strays}"}
            if locked := self.read_only(wanted):
                return 403, {"error": f"read-only image rows: {locked}"}
            targets += [i for i in dict.fromkeys(wanted) if i != sid]
        action = data.get("action")
        naturalness = data.get("naturalness")
        if naturalness is not None:  # a calibration rating (issue #12), stored on row id's review only
            if action == "flag":
                return 400, {"error": "a flag cannot carry a naturalness rating"}
            if isinstance(naturalness, bool) or not isinstance(naturalness, int) or not 1 <= naturalness <= 5:
                return 400, {"error": "naturalness must be a whole number from 1 to 5"}
        if action == "flag":
            note = (data.get("note") or "").strip()
            for i in targets:
                self.store.add_review(i, "flag", note or None, reviewer=REVIEWER)
            return 200, {"ok": True, **({"saved": targets} if len(targets) > 1 else {})}
        if action == "approve":
            text, db_action = choose(self.store, sid)[0], "accept"
            if text is None:
                return 422, {"error": "nothing to approve: the pack ships no Estonian for this row; edit it"}
        elif action == "edit":
            text, db_action = data.get("text"), "edit"
            if not isinstance(text, str) or not text.strip():
                return 422, {"error": "empty text"}
        elif action == "grok":
            grok = self.store.db.execute("SELECT text FROM candidates WHERE string_id = ? AND engine = ? "
                                         "ORDER BY id DESC LIMIT 1", (sid, GROK)).fetchone()
            if grok is None:
                return 422, {"error": "no Grok suggestion for this row"}
            text, db_action = grok["text"], "pick"
        elif action == "revert":
            text, err = self._version(sid, data)
            if err:
                return err
            db_action = "edit"
        else:
            return 400, {"error": f"unknown action {action!r}"}
        rows = {x["id"]: x for x in self.db.execute(
            f"SELECT id, asset, key, en, max_len FROM strings WHERE id IN ({','.join('?' * len(targets))})", targets)}
        plan, errors, warnings, per_copy = [], [], [], []
        for i in targets:
            x = rows[i]
            t = consistency.transfer(text, r["en"], x["en"])
            errs, warns = self.problems(x["en"], t, x["max_len"])
            where = "" if i == sid else f"copy #{i} {x['asset']}:{x['key']}: "
            errors += [where + e for e in errs]
            warnings += [where + w for w in warns]
            per_copy.append({"id": i, "errors": errs, "warnings": warns})
            act = db_action if i == sid else ("accept" if t == choose(self.store, i)[0] else "edit")
            plan.append((i, act, t))
        extra = {"copies": per_copy} if len(targets) > 1 else {}
        if data.get("dry"):  # check only (the editor checks as you type)
            return 200, {"ok": not errors, "errors": errors, "warnings": warnings, **extra}
        if errors:
            return 422, {"error": "check failed", "errors": errors, "warnings": warnings, **extra}
        for i, act, t in plan:
            self.store.add_review(i, act, t, needed_edit=act != "accept", reviewer=REVIEWER,
                                  naturalness=naturalness if i == sid else None)
        return 200, {"ok": True, "warnings": warnings, **({"saved": targets} if len(targets) > 1 else {})}

    # --- calibration (issue #12) ------------------------------------------------------------------------------
    def calibration(self) -> dict:
        """Progress through the calibration sample and the report (``calibration.report``)."""
        return calibration.report(self.store)

    def _version(self, sid: int, data: dict) -> tuple[str | None, tuple[int, dict] | None]:
        """The text of one of the row's earlier versions (``review_id`` or ``candidate_id``), or an error answer."""
        for field, table in (("review_id", "reviews"), ("candidate_id", "candidates")):
            if data.get(field) is None:
                continue
            try:
                vid = int(data[field])
            except (TypeError, ValueError):
                return None, (400, {"error": f"{field} must be a number"})
            v = self.db.execute(f"SELECT * FROM {table} WHERE id = ? AND string_id = ?", (vid, sid)).fetchone()
            if v is None:
                return None, (404, {"error": f"no {field} {vid} on row {sid}"})
            if table == "reviews" and v["action"] == "flag":
                return None, (422, {"error": "a flag has no Estonian to restore"})
            if not (v["text"] or "").strip():
                return None, (422, {"error": "that version has no text"})
            return v["text"], None
        return None, (400, {"error": "revert needs review_id or candidate_id"})


def dumps(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False).encode()
