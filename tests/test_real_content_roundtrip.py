"""Round trip over the real unpacked game content (repo ``content/``; skipped when it is absent): every
extracted row "translated" with its own English text must rebuild every asset value byte-identically, for
plain strings, ``#f`` record fields and ``#q`` event-script segments alike."""

from collections import Counter, defaultdict
from pathlib import Path

import pytest

from sdvet.build import assemble, load_asset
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


def test_round_trip_covers_dialogue_mail_and_event_scripts(rows_per_asset):
    keys = [k for rows in rows_per_asset.values() for k, _ in rows]
    assert sum("#q" in k for k in keys) > 2000
    assert len(rows_per_asset["Data/mail"]) > 150
    assert any(a.startswith("Characters/Dialogue/") for a in rows_per_asset)
    assert any(a.startswith("Data/Festivals/") for a in rows_per_asset)
