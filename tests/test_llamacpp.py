import json

import httpx
import pytest

from sdvet.engines.llamacpp import LlamaCpp, translategemma_prompt


def make_client(handler, **kw):
    return LlamaCpp(base_url="http://llm.local:8080", transport=httpx.MockTransport(handler), backoff=0, **kw)


def test_prompt_matches_translategemma_template():
    p = translategemma_prompt("  Hello <x id=\"1\"/>  ", src="de", tgt="et")
    assert p.startswith("<start_of_turn>user\nYou are a professional German (de) to Estonian (et) translator.")
    assert "nuances of the original German text while adhering to Estonian grammar" in p
    assert "Produce only the Estonian translation, without any additional explanations or commentary." in p
    assert "Please translate the following German text into Estonian:\n\n\nHello <x id=\"1\"/><end_of_turn>\n" in p
    assert p.endswith("<end_of_turn>\n<start_of_turn>model\n")


def test_prompt_rejects_unknown_language():
    with pytest.raises(ValueError):
        translategemma_prompt("x", src="xx")


def test_complete_posts_raw_prompt_and_parses_result():
    seen = {}

    def handler(request):
        assert request.url.path == "/completion"
        seen.update(json.loads(request.content))
        return httpx.Response(200, json={"content": " Tere ", "tokens_predicted": 3, "stop_type": "eos",
                                         "timings": {"predicted_n": 3, "prompt_n": 50}})

    r = make_client(handler).complete("PROMPT", n_predict=40, stop=["<end_of_turn>"])
    assert r.content == " Tere "
    assert r.tokens == 3 and r.prompt_tokens == 50 and r.truncated is False
    assert seen["prompt"] == "PROMPT" and seen["n_predict"] == 40 and seen["temperature"] == 0
    assert seen["stop"] == ["<end_of_turn>"]


@pytest.mark.parametrize("body", [{"stop_type": "limit"}, {"stopped_limit": True}])
def test_complete_reports_hitting_the_token_limit(body):
    def handler(request):
        return httpx.Response(200, json={"content": "a a a", "tokens_predicted": 8, **body})

    assert make_client(handler).complete("P", n_predict=8).truncated is True


def test_retries_on_server_busy_and_connection_errors():
    calls = []

    def handler(request):
        calls.append(1)
        if len(calls) == 1:
            raise httpx.ConnectError("down")
        if len(calls) == 2:
            return httpx.Response(503, json={"error": "loading model"})
        return httpx.Response(200, json={"content": "ok", "tokens_predicted": 1})

    assert make_client(handler).complete("P").content == "ok"
    assert len(calls) == 3


def test_gives_up_after_max_retries():
    def handler(request):
        return httpx.Response(500)

    with pytest.raises(httpx.HTTPStatusError):
        make_client(handler, max_retries=2).complete("P")
