"""Tests for data models and field mapping."""

import pytest

from netboxmanager.models import (
    SmartxCluster,
    SmartxDisk,
    SmartxNic,
    SmartxVM,
    VmStatus,
    bytes_to_mb,
    map_status,
)


class TestStatusMapping:
    def test_running_maps_to_active(self):
        assert map_status("RUNNING") == "active"

    def test_stopped_maps_to_offline(self):
        assert map_status("STOPPED") == "offline"

    def test_suspended_maps_to_paused(self):
        assert map_status("SUSPENDED") == "paused"

    def test_unknown_defaults_to_active(self):
        assert map_status("UNKNOWN") == "active"
        assert map_status(None) == "active"


class TestBytesToMb:
    def test_conversion(self):
        assert bytes_to_mb(1024 * 1024) == 1
        assert bytes_to_mb(2 * 1024 * 1024) == 2
        assert bytes_to_mb(0) == 0

    def test_none_returns_none(self):
        assert bytes_to_mb(None) is None


class TestSmartxClusterFromApi:
    def test_basic(self):
        data = {
            "id": "cluster-1",
            "name": "Cluster A",
            "datacenters": [{"id": "dc-1", "name": "DC1"}],
            "hosts": [{"id": "host-1"}],
        }
        c = SmartxCluster.from_api(data)
        assert c.id == "cluster-1"
        assert c.name == "Cluster A"
        assert c.datacenter_id == "dc-1"
        assert c.datacenter_name == "DC1"
        assert c.hosts == ["host-1"]

    def test_no_datacenter(self):
        data = {"id": "c1", "name": "C1"}
        c = SmartxCluster.from_api(data)
        assert c.datacenter_id is None
        assert c.datacenter_name is None


class TestSmartxVMFromApi:
    def test_basic(self):
        data = {
            "id": "vm-1",
            "name": "WebServer",
            "cluster_id": "cluster-1",
            "status": "RUNNING",
            "vcpu": 4,
            "memory": 8 * 1024 * 1024 * 1024,
            "cpu_cores": 2,
            "cpu_sockets": 2,
            "ha": True,
            "firmware": "BIOS",
            "vm_nics": [
                {"index": 0, "model": "VIRTIO", "enabled": True, "connect_vlan_id": "vlan-1"}
            ],
            "vm_disks": {
                "mount_disks": [
                    {"index": 0, "vm_volume": {"name": "disk0", "size": 50 * 1024 * 1024 * 1024}, "bus": "VIRTIO"}
                ]
            },
        }
        vm = SmartxVM.from_api(data)
        assert vm.id == "vm-1"
        assert vm.name == "WebServer"
        assert vm.cluster_id == "cluster-1"
        assert vm.status == "RUNNING"
        assert vm.vcpu == 4
        assert vm.memory_bytes == 8 * 1024 * 1024 * 1024
        assert vm.memory_mb() == 8192
        assert vm.ha is True
        assert vm.firmware == "BIOS"
        assert len(vm.nics) == 1
        assert vm.nics[0].model == "VIRTIO"
        assert len(vm.disks) == 1
        assert vm.disks[0].name == "disk0"
        assert vm.total_disk_mb() == 51200
        assert vm.netbox_status() == "active"
        assert vm.custom_fields()["smartx_id"] == "vm-1"
        assert vm.custom_fields()["ha_enabled"] is True

    def test_empty_nics_and_disks(self):
        data = {"id": "vm-2", "name": "Test"}
        vm = SmartxVM.from_api(data)
        assert vm.nics == []
        assert vm.disks == []
        assert vm.total_disk_bytes() is None


class TestSmartxNicFromApi:
    def test_basic(self):
        data = {"index": 1, "model": "E1000", "enabled": False, "mac_address": "00:11:22:33:44:55"}
        nic = SmartxNic.from_api(data)
        assert nic.index == 1
        assert nic.model == "E1000"
        assert nic.enabled is False
        assert nic.mac_address == "00:11:22:33:44:55"


class TestSmartxDiskFromApi:
    def test_with_volume(self):
        data = {"index": 0, "vm_volume": {"name": "sys", "size": 100}, "bus": "SCSI", "boot": 1}
        d = SmartxDisk.from_api(data)
        assert d.name == "sys"
        assert d.size_bytes == 100
        assert d.bus == "SCSI"
        assert d.boot == 1

    def test_without_volume(self):
        data = {"index": 2, "size": 200, "bus": "IDE"}
        d = SmartxDisk.from_api(data)
        assert d.name is None
        assert d.size_bytes == 200
        assert d.bus == "IDE"
