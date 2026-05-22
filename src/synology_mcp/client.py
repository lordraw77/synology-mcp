"""Async Synology DSM API client with automatic session management."""

from __future__ import annotations

import os
from typing import Any

import httpx


class SynologyError(Exception):
    """Raised when the Synology API returns an error response."""

    # DSM common error codes
    _CODES: dict[int, str] = {
        100: "Unknown error",
        101: "Invalid parameter",
        102: "The requested API does not exist",
        103: "The requested method does not exist",
        104: "The requested version does not support the functionality",
        105: "The logged-in session does not have permission",
        106: "Session timeout",
        107: "Session interrupted by duplicate login",
        114: "Lost parameters for this API",
        117: "Unknown account or incorrect password",
        119: "SID not found",
        400: "Invalid parameter of file operation",
        401: "Unknown error of file operation",
        403: "The user does not have permission to execute this operation",
        404: "File does not exist",
        405: "File already exists",
        406: "Disk quota exceeded",
        407: "No space left on device",
        408: "File system not supported",
        411: "Write protect access failed",
        412: "Read-only share access failed",
        414: "Exceed the maximum number of concurrent connections",
    }

    def __init__(self, code: int, context: str = "") -> None:
        self.code = code
        message = self._CODES.get(code, f"Error code {code}")
        super().__init__(f"{context}: {message}" if context else message)


class SynologyClient:
    """Async client for the Synology DSM Web API."""

    def __init__(
        self,
        host: str,
        port: int,
        username: str,
        password: str,
        *,
        secure: bool = False,
        verify_ssl: bool = False,
    ) -> None:
        scheme = "https" if secure else "http"
        self.base_url = f"{scheme}://{host}:{port}"
        self._username = username
        self._password = password
        self._sid: str | None = None
        self._http = httpx.AsyncClient(verify=verify_ssl, timeout=30.0)

    @classmethod
    def from_env(cls) -> SynologyClient:
        """Build a client from environment variables."""
        return cls(
            host=os.environ["SYNOLOGY_HOST"],
            port=int(os.environ.get("SYNOLOGY_PORT", "5000")),
            username=os.environ["SYNOLOGY_USER"],
            password=os.environ["SYNOLOGY_PASSWORD"],
            secure=os.environ.get("SYNOLOGY_SECURE", "false").lower() == "true",
            verify_ssl=os.environ.get("SYNOLOGY_VERIFY_SSL", "false").lower() == "true",
        )

    # ------------------------------------------------------------------
    # Session management
    # ------------------------------------------------------------------

    async def login(self) -> None:
        """Authenticate and store the session ID."""
        resp = await self._http.get(
            f"{self.base_url}/webapi/auth.cgi",
            params={
                "api": "SYNO.API.Auth",
                "version": "3",
                "method": "login",
                "account": self._username,
                "passwd": self._password,
                "session": "mcp",
                "format": "sid",
            },
        )
        resp.raise_for_status()
        body = resp.json()
        if not body.get("success"):
            raise SynologyError(body.get("error", {}).get("code", 100), "login")
        self._sid = body["data"]["sid"]

    async def logout(self) -> None:
        """Invalidate the current session."""
        if not self._sid:
            return
        try:
            await self._http.get(
                f"{self.base_url}/webapi/auth.cgi",
                params={
                    "api": "SYNO.API.Auth",
                    "version": "1",
                    "method": "logout",
                    "session": "mcp",
                    "_sid": self._sid,
                },
            )
        finally:
            self._sid = None

    async def close(self) -> None:
        """Logout and close the underlying HTTP client."""
        await self.logout()
        await self._http.aclose()

    # ------------------------------------------------------------------
    # Low-level request helper
    # ------------------------------------------------------------------

    async def request(
        self,
        api: str,
        method: str,
        version: int,
        **params: Any,
    ) -> dict[str, Any]:
        """Send a GET request to /webapi/entry.cgi, re-authenticating on session expiry."""
        if not self._sid:
            await self.login()

        data = await self._raw_request(api, method, version, **params)

        # Session expired – login once and retry
        if not data.get("success") and data.get("error", {}).get("code") in (106, 107, 119):
            self._sid = None
            await self.login()
            data = await self._raw_request(api, method, version, **params)

        if not data.get("success"):
            raise SynologyError(data.get("error", {}).get("code", 100), f"{api}.{method}")

        return data.get("data") or {}

    async def _raw_request(
        self,
        api: str,
        method: str,
        version: int,
        **params: Any,
    ) -> dict[str, Any]:
        resp = await self._http.get(
            f"{self.base_url}/webapi/entry.cgi",
            params={
                "api": api,
                "version": version,
                "method": method,
                "_sid": self._sid,
                **params,
            },
        )
        resp.raise_for_status()
        return resp.json()

    async def post(
        self,
        api: str,
        method: str,
        version: int,
        **data: Any,
    ) -> dict[str, Any]:
        """Send a POST request (e.g. file upload)."""
        if not self._sid:
            await self.login()

        resp = await self._http.post(
            f"{self.base_url}/webapi/entry.cgi",
            data={
                "api": api,
                "version": version,
                "method": method,
                "_sid": self._sid,
                **data,
            },
        )
        resp.raise_for_status()
        body = resp.json()
        if not body.get("success"):
            raise SynologyError(body.get("error", {}).get("code", 100), f"{api}.{method}")
        return body.get("data") or {}
