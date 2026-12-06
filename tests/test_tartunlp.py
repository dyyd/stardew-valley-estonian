import json

import httpx
import pytest

from sdvet.engines.tartunlp import TartuNLP


def make_client(handler):
    return TartuNLP(base_url="http://mt.local/translation/v2", transport=httpx.MockTransport(handler), backoff=0)


def test_sends_source_language_and_returns_result():
    seen = {}

    def handler(request):
        seen.update(json.loads(request.content))
        return httpx.Response(200, json={"result": "Tere, <x id=\"1\"/>!"})

    out = make_client(handler).translate('Hi, <x id="1"/>!', src="eng")
    assert out == 'Tere, <x id="1"/>!'
    assert seen == {"text": 'Hi, <x id="1"/>!', "src": "eng", "tgt": "est", "domain": "general"}


def test_retries_on_rate_limit_then_succeeds():
    calls = []

    def handler(request):
        calls.append(1)
        if len(calls) < 3:
            return httpx.Response(429)
        return httpx.Response(200, json={"result": "Tere"})

    assert make_client(handler).translate("Hi", src="eng") == "Tere"
    assert len(calls) == 3


def test_gives_up_after_max_retries():
    def handler(request):
        return httpx.Response(503)

    with pytest.raises(httpx.HTTPStatusError):
        make_client(handler).translate("Hi", src="eng")


def test_rejects_unsupported_source_language():
    with pytest.raises(ValueError):
        make_client(lambda r: httpx.Response(200)).translate("Bonjour", src="fra")
