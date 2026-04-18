"""NetBox REST API client."""

from __future__ import annotations

import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)


class NetBoxError(Exception):
    """NetBox API error."""

    pass


class NetBoxClient:
    """Client for NetBox REST API."""

    def __init__(
        self,
        base_url: str,
        token: str,
        verify_ssl: bool = True,
        timeout: float = 60.0,
        dry_run: bool = False,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.dry_run = dry_run
        self._client = httpx.Client(
            timeout=timeout,
            verify=verify_ssl,
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "Authorization": f"Token {token}",
            },
        )

    def _request(
        self,
        method: str,
        path: str,
        json_data: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> Any:
        url = f"{self.base_url}{path}"
        try:
            resp = self._client.request(method, url, json=json_data, params=params)
            resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            logger.error(
                "NetBox HTTP error: %s %s -> %s: %s",
                method,
                url,
                exc.response.status_code,
                exc.response.text,
            )
            raise NetBoxError(f"NetBox API error {exc.response.status_code}: {exc.response.text}") from exc
        except httpx.RequestError as exc:
            logger.error("NetBox request error: %s %s -> %s", method, url, exc)
            raise NetBoxError(f"NetBox request failed: {exc}") from exc
        return resp.json()

    def _get_list(self, path: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        """Paginated GET for NetBox list endpoints."""
        results: list[dict[str, Any]] = []
        next_url: str | None = path
        query_params = dict(params) if params else {}
        while next_url:
            data = self._request("GET", next_url, params=query_params if next_url == path else None)
            if not isinstance(data, dict):
                break
            results.extend(data.get("results", []))
            next_url = data.get("next")
            if next_url:
                # Convert absolute URL to relative path for our client
                if next_url.startswith(self.base_url):
                    next_url = next_url[len(self.base_url):]
                query_params = {}
        return results

    def _find_by_name(self, path: str, name: str) -> dict[str, Any] | None:
        items = self._get_list(path, {"name": name})
        for item in items:
            if item.get("name") == name:
                return item
        return None

    def _find_by_custom_field(
        self,
        path: str,
        cf_name: str,
        cf_value: str,
    ) -> dict[str, Any] | None:
        """NetBox supports filtering by custom field via `cf_<name>`."""
        items = self._get_list(path, {f"cf_{cf_name}": cf_value})
        for item in items:
            cf = item.get("custom_fields") or {}
            if str(cf.get(cf_name)) == str(cf_value):
                return item
        return None

    def _create_or_update(
        self,
        path: str,
        lookup_key: str,
        lookup_value: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        """Generic upsert: find by key, create if missing, update if changed."""
        existing = self._find_by_custom_field(path, lookup_key, lookup_value)
        if not existing:
            existing = self._find_by_name(path, payload.get("name", ""))

        if existing:
            obj_id = existing["id"]
            # Compare payload with existing to avoid unnecessary updates
            changed = False
            for k, v in payload.items():
                if k == "custom_fields":
                    existing_cf = existing.get("custom_fields") or {}
                    for cfk, cfv in v.items():
                        if existing_cf.get(cfk) != cfv:
                            changed = True
                            break
                elif existing.get(k) != v:
                    changed = True
                    break
            if not changed:
                logger.debug("No changes for %s '%s'", path, payload.get("name"))
                return existing

            if self.dry_run:
                logger.info("[DRY RUN] Would update %s/%s: %s", path, obj_id, payload)
                return existing

            result = self._request("PATCH", f"{path}{obj_id}/", json_data=payload)
            logger.info("Updated %s '%s' (id=%s)", path, payload.get("name"), obj_id)
            return result

        if self.dry_run:
            logger.info("[DRY RUN] Would create %s: %s", path, payload)
            return {**payload, "id": -1}

        result = self._request("POST", path, json_data=payload)
        logger.info("Created %s '%s' (id=%s)", path, payload.get("name"), result.get("id"))
        return result

    # --- Cluster Type ---

    def ensure_cluster_type(self, name: str, slug: str, description: str = "") -> dict[str, Any]:
        path = "/api/virtualization/cluster-types/"
        payload = {
            "name": name,
            "slug": slug,
            "description": description,
        }
        existing = self._find_by_name(path, name)
        if existing:
            return existing
        if self.dry_run:
            logger.info("[DRY RUN] Would create cluster-type '%s'", name)
            return {**payload, "id": -1}
        result = self._request("POST", path, json_data=payload)
        logger.info("Created cluster-type '%s' (id=%s)", name, result.get("id"))
        return result

    # --- Cluster Group ---

    def ensure_cluster_group(self, name: str, description: str = "") -> dict[str, Any]:
        path = "/api/virtualization/cluster-groups/"
        if not name:
            # Return a dummy when no name is provided
            return {"id": None, "name": ""}
        slug = name.lower().replace(" ", "-").replace("_", "-")[:50]
        payload = {
            "name": name,
            "slug": slug,
            "description": description,
        }
        existing = self._find_by_name(path, name)
        if existing:
            return existing
        if self.dry_run:
            logger.info("[DRY RUN] Would create cluster-group '%s'", name)
            return {**payload, "id": -1}
        result = self._request("POST", path, json_data=payload)
        logger.info("Created cluster-group '%s' (id=%s)", name, result.get("id"))
        return result

    # --- Cluster ---

    def sync_cluster(
        self,
        name: str,
        smartx_id: str,
        type_id: int | None,
        group_id: int | None = None,
        status: str = "active",
        description: str = "",
    ) -> dict[str, Any]:
        path = "/api/virtualization/clusters/"
        payload: dict[str, Any] = {
            "name": name,
            "status": status,
            "description": description,
            "custom_fields": {"smartx_id": smartx_id},
        }
        if type_id:
            payload["type"] = type_id
        if group_id:
            payload["group"] = group_id
        return self._create_or_update(path, "smartx_id", smartx_id, payload)

    def find_cluster_by_smartx_id(self, smartx_id: str) -> dict[str, Any] | None:
        return self._find_by_custom_field("/api/virtualization/clusters/", "smartx_id", smartx_id)

    # --- Virtual Machine ---

    def sync_vm(
        self,
        name: str,
        smartx_id: str,
        cluster_id: int | None = None,
        status: str = "active",
        vcpus: float | None = None,
        memory: int | None = None,
        disk: int | None = None,
        platform: str | None = None,
        description: str = "",
        custom_fields: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        path = "/api/virtualization/virtual-machines/"
        payload: dict[str, Any] = {
            "name": name,
            "status": status,
            "description": description,
        }
        if cluster_id:
            payload["cluster"] = cluster_id
        if vcpus is not None:
            payload["vcpus"] = vcpus
        if memory is not None:
            payload["memory"] = memory
        if disk is not None:
            payload["disk"] = disk
        if platform:
            payload["platform"] = {"name": platform}
        cf = dict(custom_fields) if custom_fields else {}
        cf["smartx_id"] = smartx_id
        payload["custom_fields"] = cf
        return self._create_or_update(path, "smartx_id", smartx_id, payload)

    def find_vm_by_smartx_id(self, smartx_id: str) -> dict[str, Any] | None:
        return self._find_by_custom_field("/api/virtualization/virtual-machines/", "smartx_id", smartx_id)

    # --- VM Interface ---

    def sync_vm_interface(
        self,
        vm_id: int,
        name: str,
        enabled: bool = True,
        mac_address: str | None = None,
        mtu: int | None = None,
        description: str = "",
    ) -> dict[str, Any]:
        path = "/api/virtualization/interfaces/"
        payload: dict[str, Any] = {
            "virtual_machine": vm_id,
            "name": name,
            "enabled": enabled,
            "description": description,
        }
        if mac_address:
            payload["mac_address"] = mac_address
        if mtu:
            payload["mtu"] = mtu

        existing = self._get_list(path, {"virtual_machine_id": vm_id, "name": name})
        if existing:
            obj = existing[0]
            obj_id = obj["id"]
            changed = False
            for k, v in payload.items():
                if obj.get(k) != v:
                    changed = True
                    break
            if not changed:
                return obj
            if self.dry_run:
                logger.info("[DRY RUN] Would update interface %s on VM %s", name, vm_id)
                return obj
            result = self._request("PATCH", f"{path}{obj_id}/", json_data=payload)
            logger.info("Updated interface '%s' on VM %s", name, vm_id)
            return result

        if self.dry_run:
            logger.info("[DRY RUN] Would create interface %s on VM %s", name, vm_id)
            return {**payload, "id": -1}

        result = self._request("POST", path, json_data=payload)
        logger.info("Created interface '%s' on VM %s", name, vm_id)
        return result

    # --- Virtual Disk ---

    def sync_vm_disk(
        self,
        vm_id: int,
        name: str,
        size: int | None = None,
        description: str = "",
    ) -> dict[str, Any]:
        path = "/api/virtualization/virtual-disks/"
        payload: dict[str, Any] = {
            "virtual_machine": vm_id,
            "name": name,
            "description": description,
        }
        if size is not None:
            payload["size"] = size

        existing = self._get_list(path, {"virtual_machine_id": vm_id, "name": name})
        if existing:
            obj = existing[0]
            obj_id = obj["id"]
            changed = False
            for k, v in payload.items():
                if obj.get(k) != v:
                    changed = True
                    break
            if not changed:
                return obj
            if self.dry_run:
                logger.info("[DRY RUN] Would update disk %s on VM %s", name, vm_id)
                return obj
            result = self._request("PATCH", f"{path}{obj_id}/", json_data=payload)
            logger.info("Updated disk '%s' on VM %s", name, vm_id)
            return result

        if self.dry_run:
            logger.info("[DRY RUN] Would create disk %s on VM %s", name, vm_id)
            return {**payload, "id": -1}

        result = self._request("POST", path, json_data=payload)
        logger.info("Created disk '%s' on VM %s", name, vm_id)
        return result

    # --- Cleanup helpers ---

    def list_vms_with_smartx_id(self) -> list[dict[str, Any]]:
        return self._get_list("/api/virtualization/virtual-machines/", {"cf_smartx_id__n": "null"})

    def list_clusters_with_smartx_id(self) -> list[dict[str, Any]]:
        return self._get_list("/api/virtualization/clusters/", {"cf_smartx_id__n": "null"})

    def delete_vm(self, vm_id: int) -> None:
        if self.dry_run:
            logger.info("[DRY RUN] Would delete VM id=%s", vm_id)
            return
        self._request("DELETE", f"/api/virtualization/virtual-machines/{vm_id}/")
        logger.info("Deleted VM id=%s", vm_id)

    def delete_cluster(self, cluster_id: int) -> None:
        if self.dry_run:
            logger.info("[DRY RUN] Would delete cluster id=%s", cluster_id)
            return
        self._request("DELETE", f"/api/virtualization/clusters/{cluster_id}/")
        logger.info("Deleted cluster id=%s", cluster_id)

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> NetBoxClient:
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()
