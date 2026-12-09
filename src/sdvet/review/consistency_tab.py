"""The review tool's Consistency tab: every inconsistent group, and the owner's decision on it.

Groups come from the consistency check (``sdvet.consistency``, cached by ``Review.consistency``): identical lines
(kind ``identical``: the same whole English line) and recurring segments (kind ``segment``, ``sdvet.segments``: the
same sentence or part inside different rows, image texts included). Each group lists its variants (the Estonian
forms, how many places use each, the most common first and preselected) and its places (``asset:key``, or the image
area for an image row, with a link to the Images tab).

Decisions (``POST /api/consistency/decide``), all stored in the DB (``consistency_decisions``, reviewer
``owner-review``):

- ``canonical`` with ``text`` (and ``source``: the member row whose codes the text uses): every text place gets that
  Estonian through the normal owner-edit path (the review tool's checks, one review row per place; a recurring
  segment is spliced into its row). Image places are read-only: each gets a change request in the Images tab
  (``image_feedback``, action ``changes``) unless it already shows the text. ``dry`` only reports what would change.
- ``accept`` with ``reason``: "OK to differ"; the group is explained while its places are the same. ``python -m
  sdvet.segments export-decisions`` writes these to ``data/consistency_accepted.json`` for git.
- ``phrase`` with ``text``: promote the segment to a canonical phrase (exported to ``data/phrases.json``).
- ``reopen``: forget the newest decision of the group.
"""

from __future__ import annotations

from collections import Counter, defaultdict

from sdvet import consistency, segments

ACTIONS = ("canonical", "accept", "phrase", "reopen")


class ConsistencyTab:
    def __init__(self, review):
        self.review = review
        self.store = review.store
        self.db = review.db
        segments.ensure_schema(self.db)

    # --- listing ---------------------------------------------------------------------------------------------
    def report(self):
        return self.review.consistency_report()

    def _identical(self, rep, f) -> dict:
        """An identical-lines finding as a tab group."""
        by_var: dict[str, list[int]] = defaultdict(list)
        members = []
        for i in f.ids:
            r = rep.rows[i]
            img = bool(r.get("image"))
            key = consistency.image_loose(r["et"]) if img else consistency.aligned(r["et"], r["en"])
            by_var[key].append(i)
            members.append({"id": i, "asset": r["asset"], "key": r["key"], "group": r.get("grp"), "image": img,
                            "place": r["key"] if img else f"{r['asset']}:{r['key']}", "en": r["en"], "et": r["et"],
                            "seg_en": r["en"], "seg_et": r["et"], "level": "row", "vkey": key, "exact": True,
                            "status": None})
        variants = []
        for key, ids in sorted(by_var.items(), key=lambda kv: -len(kv[1])):
            text = Counter(rep.rows[i]["et"] for i in ids if not rep.rows[i].get("image")).most_common(1)
            variants.append({"vkey": key, "text": text[0][0] if text else rep.rows[ids[0]]["et"], "count": len(ids),
                             "ids": sorted(ids), "found": True,
                             "source": next((i for i in ids if not rep.rows[i].get("image")), ids[0])})
        cats = [rep.rows[i].get("grp") or "other" for i in f.ids]
        order = {c: n for n, c in enumerate(segments.CATEGORIES)}
        return {"gid": f.gid, "kind": "identical", "en": f.term, "key": None,
                "category": min(cats, key=lambda c: order.get(c, 99)), "expected": None, "expected_from": None,
                "explained": f.residual, "advisory": False, "variants": variants, "majority": variants[0],
                "members": members, "deviants": sorted(f.ids)}

    def _segment(self, g) -> dict:
        d = g.to_json()
        for v in d["variants"]:  # the member whose codes the variant's text has
            v["source"] = next((m.id for m in g.members if m.vkey == v["vkey"] and m.exact and not m.image),
                               v["ids"][0] if v["ids"] else None)
        if d["majority"] is not None and "source" not in d["majority"]:
            d["majority"]["source"] = next((v["source"] for v in d["variants"] if v["vkey"] == d["majority"]["vkey"]),
                                           None)
        d["advisory"] = g.category in segments.CONTEXTUAL
        return d

    def groups(self, kind: str | None = None, category: str | None = None, explained: bool = False,
               dialogue: bool = False, q: str | None = None) -> dict:
        """The tab's groups (open ones by default; ``explained`` and ``dialogue`` add those), worst first, with
        ``counts``: per category, open / explained / dialogue (advisory) / near duplicates."""
        rep = self.report()
        out = []
        for f in rep.findings:
            if f.kind == "identical":
                out.append(self._identical(rep, f))
        if rep.segments is not None:
            out += [self._segment(g) for g in rep.segments.groups]
        counts: dict[str, Counter] = defaultdict(Counter)
        for g in out:
            counts[g["category"]]["explained" if g["explained"] else "dialogue" if g["advisory"] else "open"] += 1
        if rep.segments is not None:
            for n in rep.segments.near:
                counts[n.category]["near"] += 1
        sel = [g for g in out
               if (not kind or g["kind"] == kind) and (not category or g["category"] == category)
               and (explained or not g["explained"]) and (dialogue or not g["advisory"] or g["explained"])
               and (not q or q.lower() in (g["en"] or "").lower()
                    or any(q.lower() in (m["et"] or "").lower() or q in m["place"] for m in g["members"]))]
        order = {c: n for n, c in enumerate(segments.CATEGORIES)}
        sel.sort(key=lambda g: (bool(g["explained"]), g["advisory"], order.get(g["category"], 99),
                                -len(g["members"])))
        return {"summary": rep.summary(), "groups": sel,
                "counts": {c: dict(counts[c]) for c in segments.CATEGORIES if counts.get(c)},
                "near": [n.to_json() for n in (rep.segments.near if rep.segments is not None else [])][:200],
                "candidates": (rep.segments.candidates if rep.segments is not None else [])[:300]}

    def open_count(self) -> int | None:
        """How many groups wait for a decision (the tab's default list), or None while the check's cached result is
        stale (the tab bar never waits seconds for a fresh check; the Consistency tab runs it)."""
        if self.review.consistency_cached() is None:
            return None
        return len(self.groups()["groups"])

    def find(self, gid: str):
        """(kind, the finding or segment group) of the current report, or (None, None)."""
        rep = self.report()
        if gid.startswith("seg:") and rep.segments is not None:
            return "segment", next((g for g in rep.segments.groups if g.gid == gid), None)
        return "identical", next((f for f in rep.findings if f.kind == "identical" and f.gid == gid), None)

    # --- decisions -------------------------------------------------------------------------------------------
    def decide(self, body: dict) -> tuple[int, dict]:
        from sdvet.review.api import REVIEWER

        gid, action = body.get("gid"), body.get("action")
        if action not in ACTIONS:
            return 400, {"error": f"action must be one of {', '.join(ACTIONS)}"}
        if not isinstance(gid, str) or not gid:
            return 400, {"error": "gid missing"}
        reason = (body.get("reason") or "").strip() or None
        text = body.get("text")
        kind, found = self.find(gid)
        if found is None and action == "phrase" and gid.startswith("seg:"):  # a consistent candidate
            if not isinstance(text, str) or not text.strip():
                return 422, {"error": "give the Estonian"}
            cand = next((c for c in (self.report().segments.candidates if self.report().segments else [])
                         if "seg:" + c["key"] == gid), None)
            en = (cand or {}).get("en") or body.get("en") or gid[4:]
            segments.record(self.db, segments.Group(gid[4:], en), "phrase", text.strip(), REVIEWER, reason)
            return 200, {"ok": True}
        if found is None and action != "reopen":
            return 404, {"error": "no such inconsistent group now (decided already, or the text changed): reload"}
        group = found if kind == "segment" else self._as_group(found) if found is not None else None
        if action == "reopen":
            g = group or segments.Group(gid, "")
            segments.record(self.db, _Gid(g, gid), "reopen", None, REVIEWER, reason)
            return 200, {"ok": True}
        if action == "accept":
            segments.record(self.db, group, "accept", None, REVIEWER, reason)
            return 200, {"ok": True, "rows": group.rows()}
        if not isinstance(text, str) or not text.strip():
            return 422, {"error": "give the Estonian"}
        if action == "phrase":
            segments.record(self.db, group, "phrase", text.strip(), REVIEWER, reason)
            return 200, {"ok": True}
        source = next((m for m in group.members if str(m.id) == str(body.get("source"))), None)
        plan, errors, applied = segments.apply_canonical(
            self.store, group, text, REVIEWER, source=source, dry=bool(body.get("dry")),
            problems=lambda en, t: self.review.problems(en, t)[0], why="Consistency tab (owner)")
        answer = {"edits": [{"id": m.id, "place": m.place, "old": m.et, "new": new} for m, new in plan.edits],
                  "image_requests": [{"id": m.id, "place": m.key, "text": req} for m, req in plan.requests],
                  "pending": [m.key for m in plan.pending], "unchanged": [m.place for m in plan.unchanged],
                  "by_hand": [{"id": m.id, "place": m.place, "why": why} for m, why in plan.skipped],
                  "errors": errors}
        if errors:
            return 422, {"error": "check failed", **answer}
        return 200, {"ok": True, "dry": bool(body.get("dry")), **answer, "applied": applied}

    def _as_group(self, f) -> segments.Group:
        """An identical-lines finding as a ``segments.Group`` of whole rows (spans = the whole text)."""
        rep = self.report()
        g = segments.Group(f.term, f.term)
        for i in f.ids:
            r = rep.rows[i]
            img = bool(r.get("image"))
            g.members.append(segments.Member(
                i, r["asset"], r["key"], r.get("grp") or ("image" if img else "other"), r["en"], r["et"], r["en"],
                segments.image_join(r["et"]) if img else r["et"], None if img else (0, len(r["et"])),
                "image" if img else "row", segments.vkey(r["et"]), True))
        return _Gid(g, f.gid)


class _Gid(segments.Group):
    """A group whose id is given (identical lines: ``line:<hash>``) instead of derived from its segment key."""

    def __init__(self, g: segments.Group, gid: str):
        super().__init__(g.key, g.en, g.members, g.expected, g.expected_from, g.explained, g.category)
        self._gid = gid

    @property
    def gid(self) -> str:
        return self._gid
