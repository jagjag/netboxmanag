"""SmartX CloudTower API client."""

from __future__ import annotations

import logging
from typing import Any

import httpx

from .models import SmartxCluster, SmartxVM

logger = logging.getLogger(__name__)


class SmartxError(Exception):
    """SmartX API error."""

    pass


class SmartxClient:
    """Client for SmartX CloudTower REST API."""

    def __init__(
        self,
        base_url: str,
        username: str,
        password: str,
        timeout: float = 60.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.username = username
        self.password = password
        self.timeout = timeout
        self._token: str | None = None
        self._client = httpx.Client(timeout=timeout)

    def _request(
        self,
        method: str,
        path: str,
        json_data: dict[str, Any] | None = None,
        auth: bool = True,
    ) -> Any:
        url = f"{self.base_url}{path}"
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if auth and self._token:
            headers["Authorization"] = self._token

        try:
            resp = self._client.request(method, url, headers=headers, json=json_data)
            resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            logger.error("SmartX HTTP error: %s %s -> %s: %s", method, url, exc.response.status_code, exc.response.text)
            raise SmartxError(f"SmartX API error {exc.response.status_code}: {exc.response.text}") from exc
        except httpx.RequestError as exc:
            logger.error("SmartX request error: %s %s -> %s", method, url, exc)
            raise SmartxError(f"SmartX request failed: {exc}") from exc

        body = resp.json()
        # SmartX wraps list responses under "data" sometimes
        if isinstance(body, dict) and "data" in body:
            return body["data"]
        return body

    def login(self) -> str:
        """Authenticate and obtain token."""
        payload = {
            "username": self.username,
            "password": self.password,
            "source": "LOCAL",
        }
        result = self._request("POST", "/v2/api/login", json_data=payload, auth=False)
        if isinstance(result, dict):
            self._token = result.get("token") or result.get("data", {}).get("token")
        if not self._token:
            raise SmartxError("Failed to obtain SmartX auth token")
        logger.info("SmartX login successful")
        return self._token

    def _ensure_auth(self) -> None:
        if not self._token:
            self.login()

    def get_clusters(self, where: dict[str, Any] | None = None) -> list[SmartxCluster]:
        """Fetch all clusters from SmartX."""
        self._ensure_auth()
        payload = {"where": where or {}}
        data = self._request("POST", "/v2/api/get-clusters", json_data=payload)
        if not isinstance(data, list):
            logger.warning("Unexpected get-clusters response type: %s", type(data))
            return []
        clusters = []
        for item in data:
            try:
                clusters.append(SmartxCluster.from_api(item))
            except Exception:
                logger.warning("Failed to parse cluster item: %s", item, exc_info=True)
        logger.info("Fetched %d clusters from SmartX", len(clusters))
        return clusters

    def get_vms(self, where: dict[str, Any] | None = None) -> list[SmartxVM]:
        """Fetch all VMs from SmartX."""
        self._ensure_auth()
        payload = {"where": where or {}}
        data = self._request("POST", "/v2/api/get-vms", json_data=payload)
        if not isinstance(data, list):
            logger.warning("Unexpected get-vms response type: %s", type(data))
            return []
        vms = []
        for item in data:
            try:
                vms.append(SmartxVM.from_api(item))
            except Exception:
                logger.warning("Failed to parse VM item: %s", item, exc_info=True)
        logger.info("Fetched %d VMs from SmartX", len(vms))
        return vms

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> SmartxClient:
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()
