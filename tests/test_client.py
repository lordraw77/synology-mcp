"""Unit tests for the Synology API client."""

from __future__ import annotations

import pytest
import pytest_asyncio
import respx
import httpx

from synology_mcp.client import SynologyClient, SynologyError

BASE = "http://nas.local:5000"
SID = "fake-session-id"


def make_client() -> SynologyClient:
    return SynologyClient(
        host="nas.local",
        port=5000,
        username="admin",
        password="secret",
        secure=False,
        verify_ssl=False,
    )


@respx.mock
@pytest.mark.asyncio
async def test_login_success():
    respx.get(f"{BASE}/webapi/auth.cgi").mock(
        return_value=httpx.Response(200, json={"success": True, "data": {"sid": SID}})
    )

    client = make_client()
    await client.login()
    assert client._sid == SID
    await client._http.aclose()


@respx.mock
@pytest.mark.asyncio
async def test_login_failure_raises():
    respx.get(f"{BASE}/webapi/auth.cgi").mock(
        return_value=httpx.Response(200, json={"success": False, "error": {"code": 117}})
    )

    client = make_client()
    with pytest.raises(SynologyError) as exc_info:
        await client.login()
    assert exc_info.value.code == 117
    await client._http.aclose()


@respx.mock
@pytest.mark.asyncio
async def test_request_auto_login():
    """request() should call login() automatically when no SID is present."""
    auth_route = respx.get(f"{BASE}/webapi/auth.cgi").mock(
        return_value=httpx.Response(200, json={"success": True, "data": {"sid": SID}})
    )
    api_route = respx.get(f"{BASE}/webapi/entry.cgi").mock(
        return_value=httpx.Response(200, json={"success": True, "data": {"files": []}})
    )

    client = make_client()
    result = await client.request("SYNO.FileStation.List", "list", 2, folder_path="/volume1")

    assert auth_route.called
    assert api_route.called
    assert result == {"files": []}
    await client._http.aclose()


@respx.mock
@pytest.mark.asyncio
async def test_request_reauth_on_session_expiry():
    """When the API returns error 119 (SID not found) request() should re-auth and retry."""
    calls = {"auth": 0}

    def auth_handler(request):
        calls["auth"] += 1
        return httpx.Response(200, json={"success": True, "data": {"sid": f"sid-{calls['auth']}"}})

    call_count = {"n": 0}

    def api_handler(request):
        call_count["n"] += 1
        if call_count["n"] == 1:
            return httpx.Response(200, json={"success": False, "error": {"code": 119}})
        return httpx.Response(200, json={"success": True, "data": {"items": 1}})

    respx.get(f"{BASE}/webapi/auth.cgi").mock(side_effect=auth_handler)
    respx.get(f"{BASE}/webapi/entry.cgi").mock(side_effect=api_handler)

    client = make_client()
    await client.login()
    result = await client.request("SYNO.FileStation.List", "list", 2, folder_path="/volume1")

    assert result == {"items": 1}
    assert calls["auth"] == 2  # initial login + re-auth
    await client._http.aclose()


def test_synology_error_message():
    err = SynologyError(117)
    assert "117" in str(err) or "password" in str(err).lower()

    err_with_ctx = SynologyError(404, "SYNO.FileStation.Info.getinfo")
    assert "File does not exist" in str(err_with_ctx)
