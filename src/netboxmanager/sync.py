"""Synchronization engine from SmartX to NetBox."""

from __future__ import annotations

import logging
from typing import Any

from .config import Settings
from .models import SmartxVM
from .netbox_client import NetBoxClient
from .smartx_client import SmartxClient

logger = logging.getLogger(__name__)


class SyncEngine:
    """Orchestrates fetching data from SmartX and pushing to NetBox."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.smartx = SmartxClient(
            base_url=settings.smartx_base_url(),
            username=settings.smartx_username,
            password=settings.smartx_password,
        )
        self.netbox = NetBoxClient(
            base_url=settings.netbox_base_url(),
            token=settings.netbox_token,
            verify_ssl=settings.netbox_verify_ssl,
            dry_run=settings.dry_run,
        )

    def run(self) -> None:
        """Execute full sync."""
        logger.info("Starting sync: SmartX -> NetBox")

        # Fetch SmartX data
        smartx_clusters = self.smartx.get_clusters()
        smartx_vms = self.smartx.get_vms()

        # Build lookup maps
        smartx_cluster_ids = {c.id for c in smartx_clusters}
        smartx_vm_ids = {v.id for v in smartx_vms}

        # Ensure base objects
        cluster_type = self.netbox.ensure_cluster_type(
            name="SmartX ELF",
            slug="smartx-elf",
            description="SmartX ELF virtualization cluster",
        )
        cluster_type_id = cluster_type.get("id")

        # Sync Clusters
        netbox_cluster_map: dict[str, dict[str, Any]] = {}
        for sc in smartx_clusters:
            group = self.netbox.ensure_cluster_group(
                name=sc.datacenter_name or "Default",
                description="",
            )
            group_id = group.get("id")

            nb_cluster = self.netbox.sync_cluster(
                name=sc.name,
                smartx_id=sc.id,
                type_id=cluster_type_id,
                group_id=group_id,
                status="active",
                description=f"Synced from SmartX cluster {sc.id}",
            )
            netbox_cluster_map[sc.id] = nb_cluster

        # Sync VMs
        for svm in smartx_vms:
            self._sync_vm(svm, netbox_cluster_map)

        # Cleanup orphaned
        if self.settings.cleanup:
            self._cleanup(smartx_cluster_ids, smartx_vm_ids)

        logger.info("Sync completed")

    def _sync_vm(self, svm: SmartxVM, cluster_map: dict[str, Any]) -> None:
        """Sync a single VM and its child objects."""
        cluster_id = None
        if svm.cluster_id and svm.cluster_id in cluster_map:
            cluster_id = cluster_map[svm.cluster_id].get("id")

        # Determine platform from firmware or description if available
        platform = None
        if svm.firmware:
            platform = f"SmartX {svm.firmware}"

        # Build description with extra metadata
        description_parts = []
        if svm.cpu_cores:
            description_parts.append(f"CPU cores: {svm.cpu_cores}")
        if svm.cpu_sockets:
            description_parts.append(f"CPU sockets: {svm.cpu_sockets}")
        if svm.ha:
            description_parts.append("HA: enabled")
        description = "; ".join(description_parts) if description_parts else ""

        nb_vm = self.netbox.sync_vm(
            name=svm.name,
            smartx_id=svm.id,
            cluster_id=cluster_id,
            status=svm.netbox_status(),
            vcpus=float(svm.vcpu) if svm.vcpu else None,
            memory=svm.memory_mb(),
            disk=svm.total_disk_mb(),
            platform=platform,
            description=description,
            custom_fields=svm.custom_fields(),
        )
        vm_id = nb_vm.get("id")
        if not vm_id or vm_id == -1:
            logger.warning("VM '%s' has no valid NetBox id, skipping children", svm.name)
            return

        # Sync NICs
        for idx, nic in enumerate(svm.nics):
            nic_name = f"eth{idx}" if nic.index is None else f"eth{nic.index}"
            self.netbox.sync_vm_interface(
                vm_id=vm_id,
                name=nic_name,
                enabled=nic.enabled,
                mac_address=nic.mac_address,
                description=f"Model: {nic.model or 'unknown'}; VLAN: {nic.connect_vlan_id or 'N/A'}",
            )

        # Sync Disks
        for idx, disk in enumerate(svm.disks):
            disk_name = disk.name or f"disk-{idx}"
            self.netbox.sync_vm_disk(
                vm_id=vm_id,
                name=disk_name,
                size=bytes_to_mb(disk.size_bytes),
                description=f"Bus: {disk.bus or 'unknown'}; Boot: {disk.boot}",
            )

    def _cleanup(self, smartx_cluster_ids: set[str], smartx_vm_ids: set[str]) -> None:
        """Remove NetBox objects that no longer exist in SmartX."""
        logger.info("Starting cleanup of orphaned objects")

        # Cleanup VMs first (they reference clusters)
        for nb_vm in self.netbox.list_vms_with_smartx_id():
            cf = nb_vm.get("custom_fields") or {}
            sid = str(cf.get("smartx_id", ""))
            if sid and sid not in smartx_vm_ids:
                self.netbox.delete_vm(nb_vm["id"])

        # Cleanup clusters
        for nb_cluster in self.netbox.list_clusters_with_smartx_id():
            cf = nb_cluster.get("custom_fields") or {}
            sid = str(cf.get("smartx_id", ""))
            if sid and sid not in smartx_cluster_ids:
                self.netbox.delete_cluster(nb_cluster["id"])

    def close(self) -> None:
        self.smartx.close()
        self.netbox.close()

    def __enter__(self) -> SyncEngine:
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()


def bytes_to_mb(value: int | None) -> int | None:
    if value is None:
        return None
    return value // 1024 // 1024
