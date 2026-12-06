"""Client for the TartuNLP translation API (public Neurotõlge or a self-hosted translation-api).

Self-hosted: run ghcr.io/tartunlp/translation-api + translation-worker + RabbitMQ and
point ``base_url`` (or ``SDVET_TARTUNLP_URL``) at it; the ``POST /v2`` interface is the same.
"""

from __future__ import annotations

import os
import time

import httpx

PUBLIC_URL = "https://api.tartunlp.ai/translation/v2"
# Source languages we use that the TartuNLP `general` domain offers into Estonian.
SOURCES = {"eng", "ger", "rus"}
_RETRY_STATUS = {429, 500, 502, 503, 504}


class TartuNLP:
    def __init__(
        self,
        base_url: str | None = None,
        domain: str = "general",
        max_retries: int = 4,
        backoff: float = 2.0,
        timeout: float = 60.0,
        transport: httpx.BaseTransport | None = None,
    ):
        self.base_url = base_url or os.environ.get("SDVET_TARTUNLP_URL", PUBLIC_URL)
        self.domain = domain
        self.max_retries = max_retries
        self.backoff = backoff
        self._http = httpx.Client(timeout=timeout, transport=transport)

    def translate(self, text: str, src: str, tgt: str = "est") -> str:
        if src not in SOURCES | {"est"}:
            raise ValueError(f"TartuNLP has no {src}->{tgt} in our setup")
        payload = {"text": text, "src": src, "tgt": tgt, "domain": self.domain}
        for attempt in range(self.max_retries + 1):
            resp = self._http.post(self.base_url, json=payload)
            if resp.status_code in _RETRY_STATUS and attempt < self.max_retries:
                time.sleep(self.backoff * 2**attempt)
                continue
            resp.raise_for_status()
            return resp.json()["result"]
        raise AssertionError("unreachable")
