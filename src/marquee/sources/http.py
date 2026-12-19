"""Shared HTTP behaviour: timeouts, a few retries on transient failures, readable errors."""

from __future__ import annotations

import logging
import time
from typing import Any

import httpx

log = logging.getLogger("marquee.http")

RETRY_STATUS = {429, 500, 502, 503, 504}


class SourceError(RuntimeError):
    """A service could not be reached or refused the request. The message names the service."""


def make_client(base_url: str, headers: dict[str, str], timeout: float = 30.0) -> httpx.Client:
    return httpx.Client(
        base_url=base_url,
        headers={"User-Agent": "marquee", **headers},
        timeout=timeout,
        follow_redirects=True,
    )


def get_json(
    client: httpx.Client, service: str, path: str, params: dict[str, Any] | None = None, attempts: int = 3
) -> Any:
    last: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            r = client.get(path, params=params)
        except httpx.TransportError as e:
            last = e
            log.warning("%s: %s (attempt %d/%d)", service, e.__class__.__name__, attempt, attempts)
        else:
            if r.status_code in (401, 403):
                raise SourceError(f"{service}: access denied ({r.status_code}); check the token or API key")
            if r.status_code == 404:
                raise SourceError(f"{service}: not found: {path}")
            if r.status_code in RETRY_STATUS and attempt < attempts:
                wait = float(r.headers.get("Retry-After", 2 * attempt))
                log.warning("%s: HTTP %d, retrying in %.0fs", service, r.status_code, wait)
                time.sleep(min(wait, 30))
                continue
            if r.status_code >= 400:
                raise SourceError(f"{service}: HTTP {r.status_code} for {path}")
            return r.json()
        time.sleep(2 * attempt)
    raise SourceError(f"{service}: unreachable ({last})")


def get_bytes(
    client: httpx.Client, service: str, url: str, params: dict[str, Any] | None = None
) -> bytes | None:
    """Images are optional: a failure is logged and the caller falls back."""
    try:
        r = client.get(url, params=params)
    except httpx.TransportError as e:
        log.warning("%s: image fetch failed: %s", service, e)
        return None
    if r.status_code >= 400:
        log.warning("%s: image fetch returned HTTP %d", service, r.status_code)
        return None
    return r.content
