"""Internal data models and field mapping utilities."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class VmStatus(str, Enum):
    """SmartX VM statuses."""

    RUNNING = "RUNNING"
    STOPPED = "STOPPED"
    SUSPENDED = "SUSPENDED"
    UNKNOWN = "UNKNOWN"


class NetboxVmStatus(str, Enum):
    """NetBox VM statuses."""

    ACTIVE = "active"
    OFFLINE = "offline"
    PLANNED = "planned"
    STAGED = "staged"
    FAILED = "failed"
    DECOMMISSIONING = "decommissioning"
    PAUSED = "paused"


# Mapping from SmartX status -> NetBox status
STATUS_MAP: dict[str, NetboxVmStatus] = {
    VmStatus.RUNNING: NetboxVmStatus.ACTIVE,
    VmStatus.STOPPED: NetboxVmStatus.OFFLINE,
    VmStatus.SUSPENDED: NetboxVmStatus.PAUSED,
}


def map_status(smartx_status: str | None) -> str:
    """Map SmartX VM status to NetBox VM status."""
    if not smartx_status:
        return NetboxVmStatus.ACTIVE.value
    return STATUS_MAP.get(smartx_status, NetboxVmStatus.ACTIVE).value


def bytes_to_mb(value: int | None) -> int | None:
    """Convert bytes to megabytes."""
    if value is None:
        return None
    return value // 1024 // 1024


def mb_to_bytes(value: int | None) -> int | None:
    """Convert megabytes to bytes."""
    if value is None:
        return None
    return value * 1024 * 1024


@dataclass
class SmartxCluster:
    """SmartX Cluster representation."""

    id: str
    name: str
    datacenter_id: str | None = None
    datacenter_name: str | None = None
    hosts: list[str] = field(default_factory=list)

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> SmartxCluster:
        dc = data.get("datacenters") or []
        dc_item = dc[0] if dc else {}
        return cls(
            id=str(data.get("id", "")),
            name=data.get("name", ""),
            datacenter_id=str(dc_item.get("id")) if dc_item.get("id") else None,
            datacenter_name=dc_item.get("name") if isinstance(dc_item, dict) else None,
            hosts=[str(h.get("id")) for h in data.get("hosts", []) if isinstance(h, dict)],
        )


@dataclass
class SmartxNic:
    """SmartX VM NIC representation."""

    index: int
    model: str | None = None
    enabled: bool = True
    mac_address: str | None = None
    connect_vlan_id: str | None = None
    mirror: bool = False

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> SmartxNic:
        return cls(
            index=int(data.get("index", 0)),
            model=data.get("model"),
            enabled=bool(data.get("enabled", True)),
            mac_address=data.get("mac_address") or data.get("mac"),
            connect_vlan_id=str(v) if (v := data.get("connect_vlan_id")) else None,
            mirror=bool(data.get("mirror", False)),
        )


@dataclass
class SmartxDisk:
    """SmartX VM Disk representation."""

    index: int
    name: str | None = None
    size_bytes: int | None = None
    bus: str | None = None
    boot: int = 0
    vm_volume_id: str | None = None

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> SmartxDisk:
        vol = data.get("vm_volume") or {}
        if not vol and data.get("vm_volume_id"):
            vol = {"id": data.get("vm_volume_id")}
        size = vol.get("size") if isinstance(vol, dict) and vol.get("size") is not None else data.get("size")
        return cls(
            index=int(data.get("index", 0)),
            name=vol.get("name") if isinstance(vol, dict) else None,
            size_bytes=size,
            bus=data.get("bus"),
            boot=int(data.get("boot", 0)),
            vm_volume_id=str(data.get("vm_volume_id")) if data.get("vm_volume_id") else None,
        )


@dataclass
class SmartxVM:
    """SmartX Virtual Machine representation."""

    id: str
    name: str
    cluster_id: str | None = None
    status: str | None = None
    vcpu: int | None = None
    memory_bytes: int | None = None
    cpu_cores: int | None = None
    cpu_sockets: int | None = None
    ha: bool = False
    firmware: str | None = None
    host_id: str | None = None
    nics: list[SmartxNic] = field(default_factory=list)
    disks: list[SmartxDisk] = field(default_factory=list)
    description: str | None = None

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> SmartxVM:
        nics = []
        for nic in data.get("vm_nics", []) or []:
            if isinstance(nic, dict):
                nics.append(SmartxNic.from_api(nic))

        disks = []
        vm_disks = data.get("vm_disks") or {}
        if isinstance(vm_disks, dict):
            for d in vm_disks.get("mount_disks", []) or []:
                disks.append(SmartxDisk.from_api(d))
            for d in vm_disks.get("mount_new_create_disks", []) or []:
                disks.append(SmartxDisk.from_api(d))
            for d in vm_disks.get("mount_cd_roms", []) or []:
                disks.append(SmartxDisk.from_api({**d, "bus": "CDROM"}))

        return cls(
            id=str(data.get("id", "")),
            name=data.get("name", ""),
            cluster_id=str(c) if (c := data.get("cluster_id")) else None,
            status=data.get("status"),
            vcpu=data.get("vcpu"),
            memory_bytes=data.get("memory"),
            cpu_cores=data.get("cpu_cores"),
            cpu_sockets=data.get("cpu_sockets"),
            ha=bool(data.get("ha", False)),
            firmware=data.get("firmware"),
            host_id=str(h) if (h := data.get("host_id")) else None,
            nics=nics,
            disks=disks,
            description=data.get("description"),
        )

    def memory_mb(self) -> int | None:
        return bytes_to_mb(self.memory_bytes)

    def total_disk_bytes(self) -> int | None:
        total = sum(d.size_bytes or 0 for d in self.disks)
        return total if total > 0 else None

    def total_disk_mb(self) -> int | None:
        return bytes_to_mb(self.total_disk_bytes())

    def netbox_status(self) -> str:
        return map_status(self.status)

    def custom_fields(self) -> dict[str, Any]:
        """Build NetBox custom_fields from SmartX metadata."""
        cf: dict[str, Any] = {"smartx_id": self.id}
        if self.ha is not None:
            cf["ha_enabled"] = self.ha
        if self.firmware:
            cf["firmware"] = self.firmware
        if self.cpu_cores is not None:
            cf["cpu_cores"] = self.cpu_cores
        if self.cpu_sockets is not None:
            cf["cpu_sockets"] = self.cpu_sockets
        return cf
