"""HTTP REST client for delivering telemetry to the MES backend."""

from __future__ import annotations

import logging
from typing import Any

import requests

logger = logging.getLogger("edge.rest")


class EdgeRestClient:
    """Sends authenticated HTTP POST requests and verifies 2xx responses."""

    def __init__(
        self,
        url: str = "http://127.0.0.1:8000/api/machine-telemetry",
        token: str = "onebook-edge-secret-token",
        timeout: float = 3.0,
    ) -> None:
        self.url = url
        self.token = token
        self.timeout = timeout
        self._session = requests.Session()

    def post_telemetry(self, payload: dict[str, Any]) -> tuple[bool, str | None]:
        """POST a single telemetry event. Returns (True, None) only on HTTP 200/201."""
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
        }
        try:
            resp = self._session.post(
                self.url,
                json=payload,
                headers=headers,
                timeout=self.timeout,
            )
            if 200 <= resp.status_code < 300:
                return True, None
            err = f"HTTP {resp.status_code}: {resp.text[:200]}"
            logger.warning("Upstream REST rejected payload: %s", err)
            return False, err
        except requests.RequestException as exc:
            err = f"REST connection error: {exc}"
            logger.warning("Upstream REST unreachable: %s", exc)
            return False, err

    def close(self) -> None:
        self._session.close()
