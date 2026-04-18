"""Tests for SmartX client."""

import pytest
import respx
from httpx import Response

from netboxmanager.smartx_client import SmartxClient, SmartxError


@respx.mock
def test_login_success():
    route = respx.post("http://smartx/v2/api/login").mock(
        return_value=Response(200, json={"token": "abc123"})
    )
    client = SmartxClient("http://smartx", "admin", "pass")
    token = client.login()
    assert token == "abc123"
    assert client._token == "abc123"
    client.close()


@respx.mock
def test_login_failure():
    respx.post("http://smartx/v2/api/login").mock(return_value=Response(401, json={"error": "Unauthorized"}))
    client = SmartxClient("http://smartx", "admin", "wrong")
    with pytest.raises(SmartxError):
        client.login()
    client.close()


@respx.mock
def test_get_clusters():
    respx.post("http://smartx/v2/api/login").mock(return_value=Response(200, json={"token": "t"}))
    respx.post("http://smartx/v2/api/get-clusters").mock(
        return_value=Response(
            200,
            json=[
                {"id": "c1", "name": "Cluster1", "datacenters": [{"id": "dc1", "name": "DC1"}]}
            ],
        )
    )
    client = SmartxClient("http://smartx", "admin", "pass")
    clusters = client.get_clusters()
    assert len(clusters) == 1
    assert clusters[0].name == "Cluster1"
    client.close()


@respx.mock
def test_get_vms():
    respx.post("http://smartx/v2/api/login").mock(return_value=Response(200, json={"token": "t"}))
    respx.post("http://smartx/v2/api/get-vms").mock(
        return_value=Response(
            200,
            json=[
                {"id": "vm1", "name": "VM1", "status": "RUNNING", "memory": 1024 * 1024 * 1024}
            ],
        )
    )
    client = SmartxClient("http://smartx", "admin", "pass")
    vms = client.get_vms()
    assert len(vms) == 1
    assert vms[0].name == "VM1"
    client.close()
