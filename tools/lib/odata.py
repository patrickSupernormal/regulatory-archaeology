"""OData v4 client for legislation registry APIs.

Provides a single ``odata_get()`` helper that wraps stdlib urllib with:
- Polite crawl delay between requests
- Exponential backoff with jitter on 5xx server errors (max 3 retries)
- Configurable base URL and timeout

This module is intentionally stdlib-only (urllib + json). Do not add
httpx/requests unless a concrete feature forces it -- minimal deps
means better reproducibility for a methodology repo.
"""

from __future__ import annotations

import json
import random
import time
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_TIMEOUT = 30
DEFAULT_CRAWL_DELAY = 2.0
MAX_RETRIES = 3
BACKOFF_BASE = 2.0
BACKOFF_MAX = 30.0

USER_AGENT = "regulatory-archaeology/0.1 (research; legislation corpus scan)"


class ODataError(Exception):
    """Raised when an OData request fails after all retries."""

    def __init__(self, url: str, status: int | None, message: str) -> None:
        self.url = url
        self.status = status
        super().__init__(f"OData request failed: {message} (url={url})")


def odata_get(
    base_url: str,
    path: str,
    params: dict[str, str] | None = None,
    *,
    crawl_delay: float = DEFAULT_CRAWL_DELAY,
    timeout: int = DEFAULT_TIMEOUT,
    max_retries: int = MAX_RETRIES,
) -> dict:
    """Execute a single OData GET request and return the parsed JSON.

    Retries on 5xx errors with exponential backoff and jitter. Sleeps
    ``crawl_delay`` seconds after a successful request to be polite to
    government APIs.

    Args:
        base_url: API root URL (e.g. a legislation registry OData endpoint).
        path: Resource path appended to base_url, e.g. ``Titles``.
        params: Query parameters (OData $filter, $select, etc.).
        crawl_delay: Seconds to sleep after a successful request.
        timeout: HTTP timeout in seconds.
        max_retries: Maximum number of retry attempts on 5xx errors.

    Returns:
        Parsed JSON response as a dict.

    Raises:
        ODataError: After all retries are exhausted or on non-retryable errors.
    """
    if params is None:
        params = {}
    query = urllib.parse.urlencode(params, quote_via=urllib.parse.quote)
    url = f"{base_url}/{path}"
    if query:
        url = f"{url}?{query}"

    last_error: Exception | None = None
    for attempt in range(max_retries + 1):
        req = urllib.request.Request(
            url,
            headers={
                "Accept": "application/json",
                "User-Agent": USER_AGENT,
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = resp.read().decode("utf-8")
            time.sleep(crawl_delay)
            return json.loads(body)
        except urllib.error.HTTPError as exc:
            if 500 <= exc.code < 600 and attempt < max_retries:
                delay = min(BACKOFF_BASE ** attempt, BACKOFF_MAX)
                jitter = random.uniform(0, delay * 0.5)
                time.sleep(delay + jitter)
                last_error = exc
                continue
            raise ODataError(url, exc.code, f"HTTP {exc.code}") from exc
        except urllib.error.URLError as exc:
            if attempt < max_retries:
                delay = min(BACKOFF_BASE ** attempt, BACKOFF_MAX)
                jitter = random.uniform(0, delay * 0.5)
                time.sleep(delay + jitter)
                last_error = exc
                continue
            raise ODataError(url, None, str(exc)) from exc

    # Should not be reachable, but satisfy the type checker
    raise ODataError(url, None, f"exhausted {max_retries} retries: {last_error}")
