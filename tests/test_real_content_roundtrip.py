"""Round trip over the real unpacked game content (repo ``content/``; skipped when it is absent): every
extracted row "translated" with its own English text must rebuild every asset value byte-identically, for
plain strings, ``#f`` record fields and ``#q`` event-script segments alike. With every row changed, the pack's
EditData edits (Entries + Content Patcher Fields), applied the way CP applies them, must give exactly the
rebuilt records, and every Fields edit must pass the validator (text field indexes only)."""

from collections import Counter, defaultdict
from pathlib import Path

import pytest

from cpsim import apply_patch
from sdvet.build import assemble, load_asset, patch_edits, text_fields, validate_fields
from sdvet.extract import _new_stats, asset_rows, english_assets

CONTENT = Path(__file__).resolve().parents[1] / "content"

pytestmark = pytest.mark.skipif(not (CONTENT / "Data").is_dir(), reason="real game content not unpacked")


@pytest.fixture(scope="module")
def rows_per_asset():
    stats = _new_stats()
    out = defaultdict(list)
    for asset in english_assets(CONTENT):
        for r in asset_rows(CONTENT, asset, stats):
            out[asset].append((r["key"], r["en"]))
    return out


def test_every_asset_round_trips_with_english(rows_per_asset):
    bad = {}
    for asset, rows in rows_per_asset.items():
        original = load_asset(CONTENT, asset)
        if not isinstance(original, dict):
            continue
        skipped = Counter()
        changed = assemble(asset, original, rows, skipped)
        if changed or skipped:
            bad[asset] = (sorted(changed)[:5], dict(skipped))
    assert not bad


def test_fields_edits_applied_like_content_patcher_give_the_rebuilt_records(rows_per_asset):
    """Every row "translated" to a marked copy of itself (no separators or quotes added)."""
    bad, n_fields, n_entries = {}, 0, 0
    for asset, rows in rows_per_asset.items():
        original = load_asset(CONTENT, asset)
        if not isinstance(original, dict):
            continue
        tr = [(k, "ET " + en) for k, en in rows]
        expected = {**original, **assemble(asset, original, tr, Counter())}
        patch = patch_edits(asset, original, tr, Counter())
        problems = []
        if apply_patch(asset, original, patch) != expected:
            problems.append("CP-applied patch differs from the rebuilt asset")
        if "Fields" in patch:
            problems += validate_fields(asset, original, patch["Fields"], text_fields(CONTENT, asset))[:5]
        if problems:
            bad[asset] = problems
        n_fields += len(patch.get("Fields", {}))
        n_entries += len(patch.get("Entries", {}))
    assert not bad
    assert n_fields > 300 and n_entries > 1000


def test_round_trip_covers_dialogue_mail_and_event_scripts(rows_per_asset):
    keys = [k for rows in rows_per_asset.values() for k, _ in rows]
    assert sum("#q" in k for k in keys) > 2000
    assert len(rows_per_asset["Data/mail"]) > 150
    assert any(a.startswith("Characters/Dialogue/") for a in rows_per_asset)
    assert any(a.startswith("Data/Festivals/") for a in rows_per_asset)
