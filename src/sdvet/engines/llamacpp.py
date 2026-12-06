"""Client for llama.cpp's llama-server raw ``/completion`` endpoint, plus the TranslateGemma prompt.

TranslateGemma needs its own raw prompt (the chat endpoint's template drops the language codes),
one source language per prompt, and temperature 0. See ~/sdvet/llama/README.md.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass

import httpx

DEFAULT_URL = "http://localhost:8080"
LANGUAGES = {"en": "English", "de": "German", "ru": "Russian", "fr": "French", "et": "Estonian"}
_RETRY_STATUS = {429, 500, 502, 503, 504}


def translategemma_prompt(text: str, src: str, tgt: str = "et") -> str:
    """The raw TranslateGemma prompt for one line (same template as ~/sdvet/llama/tg_test.py)."""
    if src not in LANGUAGES or tgt not in LANGUAGES:
        raise ValueError(f"unknown language code: {src}->{tgt}")
    s, t = LANGUAGES[src], LANGUAGES[tgt]
    return (f"<start_of_turn>user\nYou are a professional {s} ({src}) to {t} ({tgt}) translator. Your goal is to "
            f"accurately convey the meaning and nuances of the original {s} text while adhering to {t} grammar, "
            f"vocabulary, and cultural sensitivities.\nProduce only the {t} translation, without any additional "
            f"explanations or commentary. Please translate the following {s} text into {t}:\n\n\n"
            f"{text.strip()}<end_of_turn>\n<start_of_turn>model\n")


@dataclass(frozen=True)
class Completion:
    content: str
    tokens: int  # generated tokens
    prompt_tokens: int
    truncated: bool  # stopped because n_predict ran out


class LlamaCpp:
    def __init__(self, base_url: str | None = None, max_retries: int = 4, backoff: float = 2.0,
                 timeout: float = 300.0, transport: httpx.BaseTransport | None = None):
        self.base_url = (base_url or os.environ.get("SDVET_LLAMA_URL", DEFAULT_URL)).rstrip("/")
        self.max_retries = max_retries
        self.backoff = backoff
        self._http = httpx.Client(timeout=timeout, transport=transport)

    def complete(self, prompt: str, n_predict: int = 256, temperature: float = 0.0,
                 stop: list[str] | None = None, **extra) -> Completion:
        payload = {"prompt": prompt, "n_predict": n_predict, "temperature": temperature,
                   "cache_prompt": True, **extra}
        if stop:
            payload["stop"] = stop
        for attempt in range(self.max_retries + 1):
            last = attempt >= self.max_retries
            try:
                resp = self._http.post(self.base_url + "/completion", json=payload)
            except httpx.TransportError:
                if last:
                    raise
                time.sleep(self.backoff * 2**attempt)
                continue
            if resp.status_code in _RETRY_STATUS and not last:
                time.sleep(self.backoff * 2**attempt)
                continue
            resp.raise_for_status()
            r = resp.json()
            timings = r.get("timings") or {}
            return Completion(
                content=r.get("content", ""),
                tokens=int(r.get("tokens_predicted", timings.get("predicted_n", 0))),
                prompt_tokens=int(timings.get("prompt_n", r.get("tokens_evaluated", 0))),
                truncated=r.get("stop_type") == "limit" or bool(r.get("stopped_limit")),
            )
        raise AssertionError("unreachable")
