"""Data side of the review tool: browsing, search, filters, row details and checked saves.

Everything the page shows comes from here; ``server.py`` only maps URLs to these methods. The Estonian a row ships
is ``sdvet.build.shipped_text`` (the same function the build uses), and a save is checked with ``sdvet.mask.check``
plus the game fonts' character sets (``tools/font_audit.py``) before it is stored as an owner review.
"""

from __future__ import annotations

import importlib.util
import json
import re
from collections import Counter
from pathlib import Path

from sdvet.build import ENGINE, choose, shipped_text, split_key
from sdvet.db import PEOPLE, PERSON_SQL, Store
from sdvet.extract import GROUPS, group_of
from sdvet.mask import check, mask
from sdvet.passes.claude_batches import align
from sdvet.textmode import FALLBACK_FORBIDDEN as _TEXTMODE_FORBIDDEN
from sdvet.textmode import allowed_chars, fallback

# Reviews saved by this tool: a person's reviews (sdvet.db.PEOPLE), so a later machine edit never replaces them.
REVIEWER = "owner-review"
assert REVIEWER in PEOPLE
# Score signals shown when present (PLAN.md, issue #3), besides the older "confidence".
SIGNALS = ("cometkiwi", "backtrans_chrf", "slor", "judge", "agreement", "confidence")
GROK = "grok-review"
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
        return {"groups": GROUPS, "speakers": speakers, "signals": signals, "shown_signals": SIGNALS,
                "fonts": self.font_source if self.fonts is not None else None,
                "full_mode": self.full_mode,
                "fonts_note": None if self.fonts is not None else
                f"Font check uses the known forbidden set ({FALLBACK_SHOWN} and "
                f"no-break space{', minus the glyph bundle' if self.full_mode else ''}): {self.font_source}. "
                "Pass --content <unpacked dir> for the real fonts.",
                "reviewer": REVIEWER}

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
        return {"groups": out, "total": len(rows), "done": sum(r["done"] for r in rows),
                "speakers": [{"speaker": s, "total": t, "done": d} for s, (t, d) in sorted(speakers.items())]}

    # --- listing --------------------------------------------------------------------------------------------
    def _where(self, f: dict) -> tuple[str, list]:
        """SQL condition for the filters: group, asset, speaker, q (text, id or key), unreviewed, flagged, grok,
        low."""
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
        if f.get("unreviewed"):
            cond.append(f"NOT {_PROOFREAD}")
        if f.get("flagged"):  # a person's newest review is a flag
            cond.append(_FLAGGED)
        if f.get("grok"):
            cond.append("EXISTS (SELECT 1 FROM candidates c WHERE c.string_id = s.id AND c.engine = ?)")
            args.append(GROK)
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
            f"{_FLAGGED} AS flagged FROM strings s WHERE s.id IN ({marks})", ids)}
        grok = {r[0] for r in self.db.execute(
            f"SELECT DISTINCT string_id FROM candidates WHERE engine = ? AND string_id IN ({marks})", [GROK, *ids])}
        out = []
        for i in ids:
            r = rows[i]
            text, reason = shipped_text(self.store, r)
            out.append({"id": i, "asset": r["asset"], "key": r["key"], "speaker": r["speaker"],
                        "group": r["grp"] or group_of(r["asset"]), "en": r["en"], "et": text,
                        "ship": reason, "done": bool(r["done"]), "grok": i in grok, "flagged": bool(r["flagged"]),
                        **(extra or {}).get(i, {})})
        return out

    def list(self, mode: str = "browse", offset: int = 0, limit: int = PAGE, **f) -> dict:
        """One page of rows. browse/search: game order (group, asset, then extraction order = order in the file and
        in the event script). queue: the worst-first review queue (``Store.queue``) restricted to the filters."""
        where, args = self._where(f)
        if mode == "queue":
            match = {r[0] for r in self.db.execute(f"SELECT s.id FROM strings s WHERE {where}", args)}
            q = [r for r in self._queue() if r["id"] in match]
            page = q[offset:offset + limit]
            extra = {r["id"]: {"priority": round(r["priority"], 3)} for r in page}
            return {"total": len(q), "offset": offset, "rows": self._brief([r["id"] for r in page], extra)}
        total = self.db.execute(f"SELECT COUNT(*) FROM strings s WHERE {where}", args).fetchone()[0]
        order = " ".join(f"WHEN '{g}' THEN {i}" for i, g in enumerate(GROUPS))
        ids = [r[0] for r in self.db.execute(
            f"SELECT s.id FROM strings s WHERE {where} ORDER BY CASE COALESCE(s.grp, sdvet_group(s.asset)) "
            f"{order} ELSE 99 END, s.asset, s.id LIMIT ? OFFSET ?", [*args, limit, offset])]
        return {"total": total, "offset": offset, "rows": self._brief(ids)}

    def _queue(self) -> list[dict]:
        """``Store.queue`` in full, reused while nothing changed (it reads every row: ~0.5 s on 16k rows)."""
        stamp = (self.db.execute("SELECT MAX(id) FROM reviews").fetchone()[0],
                 self.db.execute("SELECT MAX(id), COUNT(*) FROM candidates").fetchone()[:],
                 self.db.execute("SELECT COUNT(*), SUM(value) FROM scores").fetchone()[:])
        if self._queue_cache is None or self._queue_cache[0] != stamp:
            self._queue_cache = (stamp, self.store.queue(limit=10 ** 9))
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
                "reviews": d["reviews"], "context": self.context(d)}

    # --- saving ---------------------------------------------------------------------------------------------
    def save(self, data: dict) -> tuple[int, dict]:
        """Store a review as the owner's. ``action``: approve (the shipped text as it is), edit (``text``), grok
        (the Grok suggestion), flag (``note``); ``dry`` only checks. Returns (HTTP status, body); a failed check stores nothing."""
        try:
            sid = int(data["id"])
        except (KeyError, TypeError, ValueError):
            return 400, {"error": "id missing"}
        r = self.db.execute("SELECT id, en, max_len FROM strings WHERE id = ?", (sid,)).fetchone()
        if r is None:
            return 404, {"error": f"row {sid} not found"}
        action = data.get("action")
        if action == "flag":
            note = (data.get("note") or "").strip()
            self.store.add_review(sid, "flag", note or None, reviewer=REVIEWER)
            return 200, {"ok": True}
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
        else:
            return 400, {"error": f"unknown action {action!r}"}
        errors, warnings = self.problems(r["en"], text, r["max_len"])
        if data.get("dry"):  # check only (the editor checks as you type)
            return 200, {"ok": not errors, "errors": errors, "warnings": warnings}
        if errors:
            return 422, {"error": "check failed", "errors": errors, "warnings": warnings}
        self.store.add_review(sid, db_action, text, needed_edit=db_action != "accept", reviewer=REVIEWER)
        return 200, {"ok": True, "warnings": warnings}


def dumps(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False).encode()
