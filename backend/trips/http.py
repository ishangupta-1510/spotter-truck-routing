"""One place for outbound HTTP: shared session, User-Agent, timeouts, retries."""

from __future__ import annotations

import logging
import threading
import time
from typing import Any

import requests
from django.conf import settings

log = logging.getLogger(__name__)

RETRY_STATUSES = {429, 500, 502, 503, 504}

_session = requests.Session()


class UpstreamError(Exception):
    """A third-party service failed or returned something unusable."""

    def __init__(self, service: str, message: str, status: int | None = None, body: Any = None):
        super().__init__(f"{service}: {message}")
        self.service = service
        self.message = message
        self.status = status
        self.body = body


def get_json(
    service: str,
    url: str,
    params: dict[str, Any] | None = None,
    timeout: float = 20.0,
    retries: int = 2,
) -> Any:
    headers = {"User-Agent": settings.HTTP_USER_AGENT, "Accept": "application/json"}
    last_error = "no response"
    for attempt in range(retries + 1):
        if attempt:
            time.sleep(0.8 * attempt)
        try:
            resp = _session.get(url, params=params, headers=headers, timeout=timeout)
        except requests.RequestException as exc:
            last_error = f"request failed ({exc.__class__.__name__})"
            log.warning("%s attempt %d: %s", service, attempt + 1, last_error)
            continue
        if resp.status_code in RETRY_STATUSES:
            last_error = f"HTTP {resp.status_code}"
            log.warning("%s attempt %d: %s", service, attempt + 1, last_error)
            continue
        try:
            body = resp.json()
        except ValueError:
            raise UpstreamError(service, f"non-JSON response (HTTP {resp.status_code})") from None
        if resp.status_code < 400 and isinstance(body, dict) and body.get("error") is True:
            # Open-Meteo reports overload as a 200 with {"error": true, "reason": ...}.
            last_error = str(body.get("reason") or "error flag set")
            log.warning("%s attempt %d: %s", service, attempt + 1, last_error)
            continue
        if resp.status_code >= 400:
            reason = (body.get("reason") or body.get("message")) if isinstance(body, dict) else None
            raise UpstreamError(
                service, reason or f"HTTP {resp.status_code}", resp.status_code, body
            )
        return body
    raise UpstreamError(service, f"unavailable after {retries + 1} attempts: {last_error}")


class Throttle:
    """Keeps at least `min_interval` seconds between calls (process-wide)."""

    def __init__(self, min_interval: float):
        self.min_interval = min_interval
        self._lock = threading.Lock()
        self._last = 0.0

    def wait(self) -> None:
        with self._lock:
            delay = self._last + self.min_interval - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            self._last = time.monotonic()
