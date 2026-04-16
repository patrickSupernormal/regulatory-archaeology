"""HTTP download helper with adaptive rate-limit handling.

Provides ``http_download()`` for fetching files from legislation APIs.
Handles HTTP 429 (Too Many Requests) by respecting the Retry-After
header when present, falling back to exponential backoff when it is not.

Government APIs often have undocumented rate limits. This module is
defensive by default: it never assumes a fixed delay is sufficient.

Intentionally stdlib-only (urllib). Do not add httpx/requests.
"""

from __future__ import annotations

import time
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_DOWNLOAD_TIMEOUT = 60
DEFAULT_CRAWL_DELAY = 1.0
MAX_RETRIES = 5
BACKOFF_BASE = 2.0
BACKOFF_MAX = 120.0

USER_AGENT = "regulatory-archaeology/0.1 (research; legislation corpus scan)"


class DownloadError(Exception):
    """Raised when a download fails after all retries."""

    def __init__(self, url: str, message: str) -> None:
        self.url = url
        super().__init__(f"Download failed: {message} (url={url})")


def http_download(
    url: str,
    dest: Path,
    *,
    user_agent: str = USER_AGENT,
    crawl_delay: float = DEFAULT_CRAWL_DELAY,
    timeout: int = DEFAULT_DOWNLOAD_TIMEOUT,
    max_retries: int = MAX_RETRIES,
    skip_existing: bool = True,
) -> tuple[bool, str | None]:
    """Download a URL to a local file path.

    Returns ``(True, None)`` on success or ``(False, error_message)`` on
    failure. Writes to a temporary file first, then atomically renames.

    Handles HTTP 429 by reading the ``Retry-After`` header. If the header
    is absent, falls back to exponential backoff. On 5xx errors, retries
    with backoff. All other HTTP errors are returned immediately.

    Args:
        url: The URL to download.
        dest: Destination file path.
        user_agent: User-Agent header value.
        crawl_delay: Seconds to sleep after a successful download.
        timeout: HTTP timeout in seconds per attempt.
        max_retries: Maximum number of retry attempts on 429/5xx errors.
        skip_existing: If True, skip download when dest already exists
            and has non-zero size.

    Returns:
        Tuple of (success, error_message). error_message is None on success.
    """
    if skip_existing and dest.exists() and dest.stat().st_size > 0:
        return True, None

    dest.parent.mkdir(parents=True, exist_ok=True)

    for attempt in range(max_retries + 1):
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": user_agent,
                "Accept": "*/*",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                if resp.status != 200:
                    return False, f"HTTP {resp.status}"
                tmp = dest.with_suffix(dest.suffix + ".tmp")
                with tmp.open("wb") as fh:
                    fh.write(resp.read())
                tmp.replace(dest)
            time.sleep(crawl_delay)
            return True, None

        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                if attempt >= max_retries:
                    return False, f"HTTP 429: rate-limited after {max_retries} retries"
                retry_after = exc.headers.get("Retry-After") if exc.headers else None
                if retry_after is not None:
                    try:
                        delay = float(retry_after)
                    except ValueError:
                        delay = BACKOFF_BASE ** attempt
                else:
                    delay = BACKOFF_BASE ** attempt
                delay = min(delay, BACKOFF_MAX)
                time.sleep(delay)
                continue

            if 500 <= exc.code < 600 and attempt < max_retries:
                delay = min(BACKOFF_BASE ** attempt, BACKOFF_MAX)
                time.sleep(delay)
                continue

            return False, f"HTTP {exc.code}"

        except urllib.error.URLError as exc:
            if attempt < max_retries:
                delay = min(BACKOFF_BASE ** attempt, BACKOFF_MAX)
                time.sleep(delay)
                continue
            return False, f"URLError: {exc}"

        except Exception as exc:  # noqa: BLE001
            return False, f"{type(exc).__name__}: {exc}"

    return False, f"exhausted {max_retries} retries"
