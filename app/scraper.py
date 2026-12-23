"""HTTP retrieval of the source workbook with retries and offline caching."""
from __future__ import annotations

import logging
import shutil
import time
from pathlib import Path
from typing import Optional, Tuple

import requests

from app import config

log = logging.getLogger(__name__)


class SourceUnavailableError(RuntimeError):
    """Raised when the remote source could not be reached."""


def _request_with_retries(url: str) -> bytes:
    last_error: Optional[Exception] = None
    for attempt in range(1, config.HTTP_RETRIES + 1):
        try:
            log.info("Fetching source (attempt %d/%d): %s",
                     attempt, config.HTTP_RETRIES, url)
            resp = requests.get(
                url,
                timeout=config.HTTP_TIMEOUT_SECONDS,
                headers={"User-Agent": config.USER_AGENT},
            )
            resp.raise_for_status()
            if not resp.content:
                raise SourceUnavailableError("Empty response body")
            return resp.content
        except requests.RequestException as exc:
            last_error = exc
            log.warning("Attempt %d failed: %s", attempt, exc)
            if attempt < config.HTTP_RETRIES:
                time.sleep(config.HTTP_RETRY_BACKOFF_SECONDS * attempt)
    raise SourceUnavailableError(f"Could not download {url}: {last_error}")


def fetch_workbook(force_remote: bool = True) -> Tuple[bytes, bool, str]:
    """Download the spreadsheet XLSX export.

    Returns ``(payload, from_cache, status_message)``. ``from_cache`` is True
    when the local cached copy was used (offline fallback). Raises
    ``SourceUnavailableError`` when neither remote nor cache is available.
    """
    if force_remote:
        try:
            payload = _request_with_retries(config.XLSX_EXPORT_URL)
            config.CACHE_XLSX_PATH.write_bytes(payload)
            log.info("Cached workbook to %s (%d bytes)",
                     config.CACHE_XLSX_PATH, len(payload))
            return payload, False, "Online"
        except SourceUnavailableError as exc:
            log.error("Remote fetch failed: %s", exc)
            if config.CACHE_XLSX_PATH.exists():
                log.info("Falling back to cached workbook")
                return (config.CACHE_XLSX_PATH.read_bytes(), True,
                        "cached (offline)")
            raise

    # Cached-only mode (used at startup when a local copy exists).
    if config.CACHE_XLSX_PATH.exists():
        return config.CACHE_XLSX_PATH.read_bytes(), True, "cached"
    raise SourceUnavailableError("No cached workbook available")


def save_copy(payload: bytes, destination: Path) -> None:
    """Persist a copy of the payload (used by tests / diagnostics)."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfileobj(_as_stream(payload), destination)


def _as_stream(payload: bytes):
    import io

    return io.BytesIO(payload)