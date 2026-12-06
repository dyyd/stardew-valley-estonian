import json
import re
import threading

import httpx

from sdvet.agreement import score_agreement
from sdvet.db import Store
from sdvet.engines.llamacpp import LlamaCpp
from sdvet.passes import translategemma_pass as tg

_PROMPT_RE = re.compile(r"professional \w+ \((\w+)\) to \w+ \((\w+)\).*\n\n\n(.*)<end_of_turn>\n<start_of_turn>model\n$",
                        re.DOTALL)


class FakeLlama:
    """Mock llama-server: answers '<src>: <text>' (after optional per-source tweaks)."""

    def __init__(self, tweak=None, fail=(), limit=()):
        self.calls, self.bodies = [], []
        self.tweak = tweak or {}
        self.fail, self.limit = set(fail), set(limit)
        self._lock = threading.Lock()

    def __call__(self, request):
        body = json.loads(request.content)
        src, tgt, text = _PROMPT_RE.search(body["prompt"]).groups()
        with self._lock:
            self.calls.append((src, text))
            self.bodies.append(body)
        assert tgt == "et" and body["temperature"] == 0
        if text in self.fail:
            return httpx.Response(500)
        out = self.tweak.get(src, lambda t: t)(text)
        stop = "limit" if text in self.limit else "eos"
        return httpx.Response(200, json={"content": f"{src}: {out}", "tokens_predicted": 5, "stop_type": stop,
                                         "timings": {"prompt_n": 80, "predicted_n": 5}})

    def client(self):
        return LlamaCpp(base_url="http://llm.local", transport=httpx.MockTransport(self), backoff=0, max_retries=1)


def seed(tmp_path):
    s = Store(tmp_path / "s.db")
    s.upsert_string("Strings/UI", "greet", en="Hi {0}, welcome!", sources={"de": "Hallo {0}!", "ru": "Привет {0}!", "fr": "Salut {0}!"}, grp="ui")
    s.upsert_string("Strings/Objects", "Thing_Name", en="Glimmer Pebble", sources={"de": "Glitzerkiesel"}, grp="items")
    s.upsert_string("Characters/Dialogue/Someone", "1", en="Hey @.$h", sources={"de": "Hey @.$h"}, grp="dialogue")
    return s


def cands(store, asset, key, engine="translategemma"):
    return {c["source"]: c for c in store.candidates(store.row_id(asset, key)) if c["engine"] == engine}


def test_one_candidate_per_requested_source(tmp_path):
    s, llm = seed(tmp_path), FakeLlama()
    stats = tg.run(s, llm.client(), groups=["ui", "items"], sources=["en", "de", "ru"])
    c = cands(s, "Strings/UI", "greet")
    assert set(c) == {"eng", "ger", "rus"}
    assert c["eng"]["text"] == "en: Hi {0}, welcome!"
    assert c["rus"]["text"] == "ru: Привет {0}!"
    assert all(x["problems"] == [] for x in c.values())
    assert set(cands(s, "Strings/Objects", "Thing_Name")) == {"eng", "ger"}
    assert cands(s, "Characters/Dialogue/Someone", "1") == {}
    assert ("en", 'Hi <x id="1"/>, welcome!') in llm.calls  # masked line, own language code
    assert stats["done"] == 5 and stats["errors"] == 0 and stats["tokens"] == 25


def test_sources_option_limits_languages(tmp_path):
    s, llm = seed(tmp_path), FakeLlama()
    tg.run(s, llm.client(), groups=["ui", "items"], sources=["en"])
    assert {src for src, _ in llm.calls} == {"en"}
    assert set(cands(s, "Strings/UI", "greet")) == {"eng"}


def test_resumable_and_ignores_other_engines(tmp_path):
    s, llm = seed(tmp_path), FakeLlama()
    rid = s.row_id("Strings/UI", "greet")
    s.add_candidate(rid, "translategemma", "eng", "olemas", [])
    s.add_candidate(rid, "tartunlp", "ger", "teine mootor", [])
    tg.run(s, llm.client(), groups=["ui"], sources=["en", "de", "ru"])
    assert sorted(src for src, _ in llm.calls) == ["de", "ru"]
    llm.calls.clear()
    tg.run(s, llm.client(), groups=["ui"], sources=["en", "de", "ru"])
    assert llm.calls == []


def test_limit_counts_rows(tmp_path):
    s, llm = seed(tmp_path), FakeLlama()
    tg.run(s, llm.client(), groups=["ui", "items"], sources=["en", "de", "ru"], limit=1)
    assert len(llm.calls) == 3


def test_problems_and_codes_differ(tmp_path):
    s = Store(tmp_path / "s.db")
    s.upsert_string("Strings/UI", "k", en="Take {0} now", sources={"de": "Nimm^{0} jetzt"}, grp="ui")
    s.upsert_string("Strings/UI", "j", en="Give it to {0}", sources={}, grp="ui")
    llm = FakeLlama(tweak={"de": lambda t: t.replace('<x id="2"/>', ""),
                           "en": lambda t: t + "le" if t.endswith("/>") else t})
    tg.run(s, llm.client(), groups=["ui"], sources=["en", "de"])
    assert cands(s, "Strings/UI", "k")["eng"]["problems"] == []
    assert {"missing:2", "codes_differ"} <= set(cands(s, "Strings/UI", "k")["ger"]["problems"])
    assert cands(s, "Strings/UI", "j")["eng"]["problems"] == ["inflected:1"]


def test_runaway_generation_is_flagged_and_n_predict_scales_with_length(tmp_path):
    s = Store(tmp_path / "s.db")
    s.upsert_string("Strings/UI", "short", en="Ok", sources={}, grp="ui")
    s.upsert_string("Strings/UI", "long", en="word " * 60, sources={}, grp="ui")
    llm = FakeLlama(limit={"Ok"})
    tg.run(s, llm.client(), groups=["ui"], sources=["en"])
    assert cands(s, "Strings/UI", "short")["eng"]["problems"] == ["runaway"]
    assert cands(s, "Strings/UI", "long")["eng"]["problems"] == []
    by_text = {b["prompt"].count("word"): b["n_predict"] for b in llm.bodies}
    assert by_text[0] < by_text[60] <= tg.MAX_PREDICT


def test_stray_whitespace_around_tags_is_removed(tmp_path):
    s = Store(tmp_path / "s.db")
    # structural codes keep the source's tight spacing; inserts lose spaces only before punctuation
    s.upsert_string("Strings/UI", "k", en="Alpha^Beta {0}.", sources={}, grp="ui")
    llm = FakeLlama(tweak={"en": lambda t: 'Aa <x id="1"/> Bb <x id="2"/> .  '})
    tg.run(s, llm.client(), groups=["ui"], sources=["en"])
    c = cands(s, "Strings/UI", "k")["eng"]
    assert c["text"] == "en: Aa^Bb {0}."
    assert c["problems"] == []


def test_tidy_keeps_needed_spaces_and_source_edges():
    from sdvet.mask import mask
    src = " Alpha {0} beta "
    masked, toks = mask(src)
    assert tg.tidy(' Aa  <x id="1"/> bb ', masked, toks) == " Aa  <x id=\"1\"/> bb "
    assert tg.tidy('<x id="1"/> on', *mask("Is {0}.")) == '<x id="1"/> on'


def test_tidy_drops_final_period_only_when_source_has_none():
    from sdvet.mask import mask
    assert tg.tidy("Xx yy.", *mask("Aa Bb")) == "Xx yy"
    assert tg.tidy("Xx yy.", *mask("Aa Bb.")) == "Xx yy."
    assert tg.tidy("Xx yy...", *mask("Aa Bb")) == "Xx yy..."
    assert tg.tidy("Xx yy!", *mask("Aa Bb")) == "Xx yy!"
    assert tg.tidy("Xx (yy).", *mask("Aa (Bb).")) == "Xx (yy)."


def test_failed_request_stores_nothing_and_continues(tmp_path):
    s, llm = seed(tmp_path), FakeLlama(fail={"Glitzerkiesel"})
    stats = tg.run(s, llm.client(), groups=["ui", "items"], sources=["en", "de"])
    assert stats["errors"] == 1
    assert set(cands(s, "Strings/Objects", "Thing_Name")) == {"eng"}


def test_worker_pool_gives_same_candidates(tmp_path):
    s, llm = seed(tmp_path), FakeLlama()
    tg.run(s, llm.client(), groups=["ui", "items"], sources=["en", "de", "ru"], workers=3)
    assert len(llm.calls) == 5
    assert cands(s, "Strings/UI", "greet")["ger"]["text"] == "de: Hallo {0}!"


def test_agreement_spans_all_engines(tmp_path):
    s, llm = seed(tmp_path), FakeLlama()
    s.upsert_string("Strings/UI", "solo", en="Alone", sources={}, grp="ui")
    rid = s.row_id("Strings/UI", "solo")
    s.add_candidate(rid, "tartunlp", "eng", "Üksi", [])
    tg.run(s, llm.client(), groups=["ui", "items"], sources=["en"])
    assert score_agreement(s, groups=["ui", "items"]) == 1  # only 'solo' has two drafts (one per engine)
    row = s.row(rid)
    assert 0 <= row["scores"]["agreement"] < 1
    assert {c["engine"] for c in row["candidates"] if "agreement" in c["scores"]} == {"tartunlp", "translategemma"}
