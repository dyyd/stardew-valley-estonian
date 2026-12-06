import json
import re
import threading

import httpx
import pytest

from sdvet.db import Store
from sdvet.engines.tartunlp import TartuNLP
from sdvet.passes import tartunlp_pass as tp


class FakeMT:
    """Mock TartuNLP: prefixes the text with "<src>: "; optional per-source tweaks."""

    def __init__(self, tweak=None, fail=()):
        self.calls = []
        self.tweak = tweak or {}
        self.fail = set(fail)
        self._lock = threading.Lock()

    def __call__(self, request):
        body = json.loads(request.content)
        with self._lock:
            self.calls.append((body["src"], body["text"]))
        assert body["tgt"] == "est"
        if body["text"] in self.fail:
            return httpx.Response(500)
        out = self.tweak.get(body["src"], lambda t: t)(body["text"])
        return httpx.Response(200, json={"result": f"{body['src']}: {out}"})

    def client(self):
        return TartuNLP(base_url="http://mt.local/v2", transport=httpx.MockTransport(self), backoff=0, max_retries=1)


def seed(tmp_path):
    s = Store(tmp_path / "s.db")
    s.upsert_string("Strings/UI", "greet", en="Hi {0}, welcome!", sources={"de": "Hallo {0}!", "ru": "Привет {0}!", "fr": "Salut {0}!"}, grp="ui")
    s.upsert_string("Strings/Objects", "Thing_Name", en="Glimmer Pebble", sources={"de": "Glitzerkiesel"}, grp="items")
    s.upsert_string("Characters/Dialogue/Someone", "1", en="Hey @.$h", sources={"de": "Hey @.$h"}, grp="dialogue")
    return s


def cands(store, asset, key):
    return {c["source"]: c for c in store.candidates(store.row_id(asset, key))}


def test_one_candidate_per_available_source_unmasked(tmp_path):
    s, mt = seed(tmp_path), FakeMT()
    stats = tp.run(s, mt.client(), groups=["ui", "items"])
    c = cands(s, "Strings/UI", "greet")
    assert set(c) == {"eng", "ger", "rus"}  # French is never sent
    assert c["eng"]["text"] == "eng: Hi {0}, welcome!"
    assert c["ger"]["text"] == "ger: Hallo {0}!"
    assert all(x["problems"] == [] for x in c.values())
    assert all(x["engine"] == "tartunlp" for x in c.values())
    assert set(cands(s, "Strings/Objects", "Thing_Name")) == {"eng", "ger"}
    # the dialogue group was not requested
    assert cands(s, "Characters/Dialogue/Someone", "1") == {}
    # masked text went to the API
    assert ("eng", 'Hi <x id="1"/>, welcome!') in mt.calls
    assert stats["done"] == 5 and stats["errors"] == 0


def test_resumable_skips_sources_already_done(tmp_path):
    s, mt = seed(tmp_path), FakeMT()
    rid = s.row_id("Strings/UI", "greet")
    s.add_candidate(rid, "tartunlp", "eng", "olemas", [])
    s.add_candidate(rid, "othermt", "ger", "muu mootor", [])  # other engines don't count
    tp.run(s, mt.client(), groups=["ui"])
    assert sorted(src for src, _ in mt.calls) == ["ger", "rus"]
    mt.calls.clear()
    tp.run(s, mt.client(), groups=["ui"])
    assert mt.calls == []
    assert len([c for c in s.candidates(rid) if c["engine"] == "tartunlp"]) == 3


def test_limit_counts_rows(tmp_path):
    s, mt = seed(tmp_path), FakeMT()
    tp.run(s, mt.client(), groups=["ui", "items"], limit=1)
    assert len({text for _, text in mt.calls}) == 3  # only the first row's three sources


def test_each_source_checked_against_its_own_tokens(tmp_path):
    s = Store(tmp_path / "s.db")
    # German has an extra code, so its placeholder ids differ from the English ones
    s.upsert_string("Strings/UI", "k", en="Take {0} now", sources={"de": "Nimm^{0} jetzt"}, grp="ui")
    mt = FakeMT(tweak={"ger": lambda t: t.replace('<x id="2"/>', "")})
    tp.run(s, mt.client(), groups=["ui"])
    c = cands(s, "Strings/UI", "k")
    assert c["eng"]["problems"] == []
    assert "missing:2" in c["ger"]["problems"]
    assert "codes_differ" in c["ger"]["problems"]


def test_codes_differ_when_source_codes_do_not_match_english(tmp_path):
    s = Store(tmp_path / "s.db")
    s.upsert_string("Strings/UI", "k", en="Take {0} now", sources={"de": "Nimm^{0} jetzt"}, grp="ui")
    mt = FakeMT()
    tp.run(s, mt.client(), groups=["ui"])
    c = cands(s, "Strings/UI", "k")
    assert c["ger"]["problems"] == ["codes_differ"]  # placeholders intact, but '^' is extra


def test_inflected_insert_is_reported(tmp_path):
    s = Store(tmp_path / "s.db")
    s.upsert_string("Strings/UI", "k", en="Give it to {0}", sources={}, grp="ui")
    mt = FakeMT(tweak={"eng": lambda t: t + "le"})
    tp.run(s, mt.client(), groups=["ui"])
    assert cands(s, "Strings/UI", "k")["eng"]["problems"] == ["inflected:1"]


def test_failed_request_stores_nothing_and_continues(tmp_path):
    s, mt = seed(tmp_path), FakeMT(fail={"Glitzerkiesel"})
    stats = tp.run(s, mt.client(), groups=["ui", "items"])
    assert stats["errors"] == 1
    assert set(cands(s, "Strings/Objects", "Thing_Name")) == {"eng"}
    # a rerun retries just the failed one
    mt.fail.clear()
    mt.calls.clear()
    tp.run(s, mt.client(), groups=["ui", "items"])
    assert mt.calls == [("ger", "Glitzerkiesel")]


def test_worker_pool_gives_same_candidates(tmp_path):
    s, mt = seed(tmp_path), FakeMT()
    tp.run(s, mt.client(), groups=["ui", "items"], workers=3)
    assert len(mt.calls) == 5
    assert cands(s, "Strings/UI", "greet")["rus"]["text"] == "rus: Привет {0}!"


def test_empty_source_lines_are_skipped(tmp_path):
    s = Store(tmp_path / "s.db")
    s.upsert_string("Strings/UI", "k", en="Okay", sources={"de": "", "ru": "  "}, grp="ui")
    mt = FakeMT()
    tp.run(s, mt.client(), groups=["ui"])
    assert [src for src, _ in mt.calls] == ["eng"]


def test_agreement_scores_rows_and_candidates(tmp_path):
    s, mt = seed(tmp_path), FakeMT()
    tp.run(s, mt.client(), groups=["ui", "items"])
    n = tp.score_agreement(s, groups=["ui", "items"])
    assert n == 2
    row = s.row(s.row_id("Strings/UI", "greet"))
    assert 0 < row["scores"]["agreement"] < 1
    assert all(0 < c["scores"]["agreement"] < 1 for c in row["candidates"])
    # a row with a single draft gets no agreement score
    s.upsert_string("Strings/UI", "solo", en="Alone", sources={}, grp="ui")
    tp.run(s, mt.client(), groups=["ui"])
    assert tp.score_agreement(s, groups=["ui"]) == 1
    assert "agreement" not in s.row(s.row_id("Strings/UI", "solo"))["scores"]


def test_cli_refuses_public_api(tmp_path, monkeypatch):
    monkeypatch.delenv("SDVET_TARTUNLP_URL", raising=False)
    with pytest.raises(SystemExit, match="SDVET_TARTUNLP_URL"):
        tp.main([str(tmp_path / "s.db"), "--groups", "ui"])
