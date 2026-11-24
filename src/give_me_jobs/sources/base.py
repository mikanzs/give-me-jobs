"""Shared HTTP client + source protocol."""
from __future__ import annotations

import logging
import time

import httpx

log = logging.getLogger("gmj.sources")
UA = "give-me-jobs/0.1 (personal job search; contact: owner of this install)"


class HTTP:
    def __init__(self, timeout: float = 25.0, polite_delay: float = 0.6):
        self.client = httpx.Client(timeout=timeout, headers={"User-Agent": UA, "Accept": "application/json"},
                                   follow_redirects=True)
        self.delay = polite_delay

    def get_json(self, url: str, params: dict | None = None):
        time.sleep(self.delay)
        r = self.client.get(url, params=params)
        r.raise_for_status()
        return r.json()

    def get_text(self, url: str, params: dict | None = None) -> str:
        time.sleep(self.delay)
        r = self.client.get(url, params=params)
        r.raise_for_status()
        return r.text

    def status(self, url: str) -> tuple[int, str]:
        try:
            r = self.client.get(url)
            return r.status_code, r.text[:200000]
        except httpx.HTTPError as e:
            return 0, str(e)
