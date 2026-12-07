"""Calibration sample for the review-queue signals (issue #12, PLAN.md "Calibrating the score").

The owner rates a fixed sample of shipped lines in the review tool's "Rate" mode: naturalness 1-5 and whether the line
needed an edit (approve = 0, edit = 1). The ratings are ordinary owner reviews (``reviews.naturalness`` and
``reviews.needed_edit``), saved through the tool's checked save; this module only picks the sample and compares the
ratings with the signals.

The sample (``draw``) is stratified, not worst first: every group gets at least ``MIN_PER_GROUP`` lines and the rest
is shared by group size; inside a group the lines are split into ``BINS`` equal bins by ``confidence`` and each bin
gets the same share, so the high-confidence end is rated as often as the low end. Only shipped, scored lines are
drawn, at most one copy of an identical line (``consistency.group_key``). The draw is seeded, so the same database
gives the same sample; ``ensure`` stores it in ``calibration_sample`` the first time, with the signal values at that
moment, and every later call returns the stored rows, so new lines or a re-score do not move it. Lines a person had
already proofread when it was drawn stay in and are marked ``proofread_before``.

The report uses the stored signal values (the scores of the text the owner is shown), so a re-score after the
owner's edit does not leak the fix into the signal.
"""

from __future__ import annotations

import json
import math
import random
from collections import defaultdict

from sdvet import consistency
from sdvet.build import shipped_text
from sdvet.db import PERSON_SQL, Store
from sdvet.extract import GROUPS, group_of

NAME = "calibration-1"
SIZE = 250
SEED = "sdvet-calibration-1"
MIN_PER_GROUP = 20
BINS = 5
SIGNALS = ("cometkiwi", "backtrans_chrf", "slor", "judge", "agreement", "confidence")

TABLE = """
CREATE TABLE IF NOT EXISTS calibration_sample (
    name TEXT NOT NULL,
    pos INTEGER NOT NULL,             -- order the lines are rated in
    string_id INTEGER NOT NULL REFERENCES strings(id) ON DELETE CASCADE,
    grp TEXT NOT NULL,
    bin INTEGER NOT NULL,             -- confidence bin inside the group, 0 = lowest
    proofread_before INTEGER NOT NULL,-- a person had proofread the line when the sample was drawn
    signals TEXT NOT NULL,            -- {"cometkiwi": ..., ...} row scores when the sample was drawn
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (name, pos)
);
"""

# The newest person's review of row s that carries a rating (naturalness set). Its needed_edit is the edit label.
RATING_SQL = (f"(SELECT r.id FROM reviews r WHERE r.string_id = {{sid}} AND r.naturalness IS NOT NULL AND {PERSON_SQL} "
              "ORDER BY r.id DESC LIMIT 1)")


def _row_signals(store: Store) -> dict[int, dict[str, float]]:
    out: dict[int, dict[str, float]] = defaultdict(dict)
    marks = ",".join("?" * len(SIGNALS))
    for r in store.db.execute(f"SELECT string_id, signal, value FROM scores WHERE candidate_id = 0 "
                              f"AND signal IN ({marks})", SIGNALS):
        out[r[0]][r[1]] = r[2]
    return out


def _allocate(sizes: dict[str, int], total: int) -> dict[str, int]:
    """``total`` split over the groups: ``MIN_PER_GROUP`` each (or the whole group; less when ``total`` is too small
    for that), the rest by size."""
    floor = min(MIN_PER_GROUP, total // max(len(sizes), 1))
    take = {g: min(floor, n) for g, n in sizes.items()}
    left = total - sum(take.values())
    room = {g: sizes[g] - take[g] for g in sizes}
    pool = sum(room.values())
    if left <= 0 or pool <= 0:
        return take
    share = {g: left * room[g] / pool for g in sizes}
    for g in sizes:
        take[g] += min(room[g], int(share[g]))
    # largest remainder for what is left, in a fixed order
    for g in sorted(sizes, key=lambda g: (-(share[g] - int(share[g])), g)):
        if sum(take.values()) >= total:
            break
        if take[g] < sizes[g]:
            take[g] += 1
    return take


def draw(store: Store, size: int = SIZE, seed: str = SEED) -> list[dict]:
    """The stratified sample as rows {string_id, grp, bin, proofread_before, signals}, in rating order (shuffled
    across groups). Reads only; the same database and seed give the same list."""
    signals = _row_signals(store)
    proofread = {r[0] for r in store.db.execute(
        f"SELECT DISTINCT r.string_id FROM reviews r WHERE r.action != 'flag' AND {PERSON_SQL}")}
    by_group: dict[str, list] = defaultdict(list)
    for r in store.db.execute("SELECT id, asset, key, en, grp FROM strings ORDER BY id").fetchall():
        sig = signals.get(r["id"], {})
        if "confidence" not in sig or shipped_text(store, r)[0] is None:
            continue
        by_group[r["grp"] or group_of(r["asset"])].append((sig["confidence"], r["id"], consistency.group_key(r["en"])))
    take = _allocate({g: len(v) for g, v in by_group.items()}, size)
    seen: set[str] = set()
    out = []
    order = {g: i for i, g in enumerate(GROUPS)}
    for g in sorted(by_group, key=lambda g: (order.get(g, 99), g)):
        rows = sorted(by_group[g])
        bins = [rows[len(rows) * b // BINS:len(rows) * (b + 1) // BINS] for b in range(BINS)]
        rng = random.Random(f"{seed}:{g}")
        want = [take[g] // BINS] * BINS
        for b in rng.sample(range(BINS), take[g] % BINS):
            want[b] += 1
        spare = []
        for b, members in enumerate(bins):
            members = members[:]
            rng.shuffle(members)
            got = 0
            for conf, sid, key in members:
                if key in seen:
                    continue
                if got < want[b]:
                    seen.add(key)
                    out.append({"string_id": sid, "grp": g, "bin": b})
                    got += 1
                else:
                    spare.append((b, sid, key))
            want[b] -= got
        # a bin short of distinct lines: fill from the group's other bins
        for b, sid, key in spare:
            if sum(want) <= 0:
                break
            if key not in seen:
                seen.add(key)
                out.append({"string_id": sid, "grp": g, "bin": b})
                want[next(i for i, w in enumerate(want) if w > 0)] -= 1
    random.Random(f"{seed}:order").shuffle(out)
    for x in out:
        x["proofread_before"] = x["string_id"] in proofread
        x["signals"] = signals[x["string_id"]]
    return out


def ensure(store: Store, name: str = NAME, size: int = SIZE, seed: str = SEED) -> list[dict]:
    """The stored sample ``name``, drawn and stored first if there is none. Rows: string_id, grp, bin,
    proofread_before, signals, pos."""
    with store.db:
        store.db.executescript(TABLE)
    rows = store.db.execute("SELECT * FROM calibration_sample WHERE name = ? ORDER BY pos", (name,)).fetchall()
    if not rows:
        drawn = draw(store, size, seed)
        with store.db:
            store.db.executemany(
                "INSERT INTO calibration_sample (name, pos, string_id, grp, bin, proofread_before, signals) "
                "VALUES (?,?,?,?,?,?,?)",
                [(name, i, x["string_id"], x["grp"], x["bin"], int(x["proofread_before"]), json.dumps(x["signals"]))
                 for i, x in enumerate(drawn)])
        rows = store.db.execute("SELECT * FROM calibration_sample WHERE name = ? ORDER BY pos", (name,)).fetchall()
    return [{"pos": r["pos"], "string_id": r["string_id"], "grp": r["grp"], "bin": r["bin"],
             "proofread_before": bool(r["proofread_before"]), "signals": json.loads(r["signals"])} for r in rows]


def ratings(store: Store, ids: list[int]) -> dict[int, dict]:
    """Row id -> its newest rating {naturalness, needed_edit, review_id, created} (rows without one left out)."""
    if not ids:
        return {}
    marks = ",".join("?" * len(ids))
    q = (f"SELECT s.id sid, r.id rid, r.naturalness, r.needed_edit, r.created FROM strings s "
         f"JOIN reviews r ON r.id = {RATING_SQL.format(sid='s.id')} WHERE s.id IN ({marks})")
    return {r["sid"]: {"naturalness": r["naturalness"], "needed_edit": r["needed_edit"], "review_id": r["rid"],
                       "created": r["created"]} for r in store.db.execute(q, ids)}


# --- statistics (small n, pure Python) ----------------------------------------------------------------------------


def _ranks(xs: list[float]) -> list[float]:
    """Ranks from 1, ties get their average rank."""
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    out = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        for k in range(i, j + 1):
            out[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return out


def spearman(xs: list[float], ys: list[float]) -> float | None:
    """Spearman's rank correlation (Pearson on tie-averaged ranks); None for fewer than 3 pairs or a constant side."""
    if len(xs) < 3:
        return None
    rx, ry = _ranks(xs), _ranks(ys)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    sxy = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    sxx, syy = sum((a - mx) ** 2 for a in rx), sum((b - my) ** 2 for b in ry)
    return None if sxx == 0 or syy == 0 else sxy / math.sqrt(sxx * syy)


def auc_low_first(bad: list[float], good: list[float]) -> float | None:
    """Chance that a line that needed an edit scores lower than one that did not (ties count half): how well sorting
    by the signal, lowest first, puts the needed edits first. 0.5 is chance, 1.0 perfect."""
    if not bad or not good:
        return None
    ranks = _ranks(bad + good)
    rank_sum_good = sum(ranks[len(bad):])
    u = rank_sum_good - len(good) * (len(good) + 1) / 2  # pairs where good > bad
    return u / (len(bad) * len(good))


def _mean(xs: list[float]) -> float | None:
    return sum(xs) / len(xs) if xs else None


def report(store: Store, name: str = NAME) -> dict:
    """How the ratings so far line up with each signal (signal values from when the sample was drawn).

    Per signal: ``n`` rated lines with the signal; ``by_rating`` mean signal per naturalness 1-5; ``by_edit`` mean
    signal for approved (0) and edited (1) lines; ``spearman`` against naturalness; ``auc_edit`` (``auc_low_first``);
    ``quartiles``: the rated lines in four equal bins by the signal, lowest first, with the edit rate and mean
    naturalness in each, to read a queue cut-off from."""
    sample = ensure(store, name)
    rated = ratings(store, [x["string_id"] for x in sample])
    lines = [{**x, **rated[x["string_id"]]} for x in sample if x["string_id"] in rated]
    groups: dict[str, dict] = {}
    for x in sample:
        g = groups.setdefault(x["grp"], {"group": x["grp"], "size": 0, "rated": 0, "edited": 0})
        g["size"] += 1
        if x["string_id"] in rated:
            g["rated"] += 1
            g["edited"] += bool(rated[x["string_id"]]["needed_edit"])
    out_signals = []
    for sig in SIGNALS:
        have = [x for x in lines if sig in x["signals"]]
        vals = [x["signals"][sig] for x in have]
        nat = [x["naturalness"] for x in have]
        edit = [x for x in have if x["needed_edit"]]
        ok = [x for x in have if not x["needed_edit"]]
        by_rating = {str(k): {"n": len(v), "mean": _mean(v)} for k in range(1, 6)
                     for v in [[x["signals"][sig] for x in have if x["naturalness"] == k]]}
        srt = sorted(have, key=lambda x: (x["signals"][sig], x["pos"]))
        quartiles = []
        for q in range(4):
            part = srt[len(srt) * q // 4:len(srt) * (q + 1) // 4]
            if part:
                quartiles.append({"lo": part[0]["signals"][sig], "hi": part[-1]["signals"][sig], "n": len(part),
                                  "edit_rate": _mean([float(bool(x["needed_edit"])) for x in part]),
                                  "naturalness": _mean([x["naturalness"] for x in part])})
        out_signals.append({
            "signal": sig, "n": len(have), "by_rating": by_rating,
            "by_edit": {"0": _mean([x["signals"][sig] for x in ok]), "1": _mean([x["signals"][sig] for x in edit])},
            "spearman": spearman(vals, nat),
            "auc_edit": auc_low_first([x["signals"][sig] for x in edit], [x["signals"][sig] for x in ok]),
            "quartiles": quartiles})
    order = {g: i for i, g in enumerate(GROUPS)}
    return {"name": name, "size": len(sample), "rated": len(lines),
            "edited": sum(bool(x["needed_edit"]) for x in lines),
            "proofread_before": sum(x["proofread_before"] for x in sample),
            "naturalness": {str(k): sum(x["naturalness"] == k for x in lines) for k in range(1, 6)},
            "groups": sorted(groups.values(), key=lambda g: (order.get(g["group"], 99), g["group"])),
            "signals": out_signals}
