"""HTTP client for the Synology DSM WebAPI.

Multi-NAS support
-----------------
Set SYNOLOGY_MCP_NAS_CONFIG=/path/to/nas_config.json in .env to manage
multiple NAS devices.  The JSON file maps a short name to connection settings:

    {
        "home":   {"host": "192.168.1.1", "port": 5001, "user": "...", "password": "..."},
        "backup": {"host": "10.0.0.2",    "port": 5001, "user": "...", "password": "..."}
    }

When SYNOLOGY_MCP_NAS_CONFIG is not set, the single-NAS fallback reads
SYNOLOGY_MCP_* env vars and registers the device under the name "default".

Tools receive a 'nas' argument (injected automatically by server.py when more
than one NAS is configured).  server.py calls set_current_nas() before
dispatching so that get_client() inside each tool returns the right instance.
"""

from __future__ import annotations

import contextvars
import json
import os
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv

load_dotenv()

# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------

class SynologyError(Exception):
    def __init__(self, code: int, message: str = "") -> None:
        self.code = code
        super().__init__(message or f"Synology API error (code {code})")


_ERROR_MESSAGES: dict[int, str] = {
    100: "Unknown error",
    101: "No parameter of API, method or version",
    102: "The requested API does not exist",
    103: "The requested method does not exist",
    104: "The requested version does not support the functionality",
    105: "The logged in session does not have permission",
    106: "Session timeout",
    107: "Session interrupted by duplicate login",
    400: "Invalid parameter",
    401: "Unknown account or incorrect password",
    402: "Account disabled",
    403: "Permission denied",
    404: "Two-step verification code required",
    405: "Failed to authenticate two-step verification code",
}

# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------

class SynologyClient:
    """Async wrapper around the Synology DSM WebAPI."""

    def __init__(
        self,
        host: str,
        user: str,
        password: str,
        port: int = 5001,
        https: bool = True,
        verify_ssl: bool = True,
    ) -> None:
        scheme = "https" if https else "http"
        self._base = f"{scheme}://{host}:{port}/webapi"
        self._user = user
        self._password = password
        self._sid: str | None = None
        self._http = httpx.AsyncClient(verify=verify_ssl, timeout=30)

    async def login(self) -> None:
        data = await self._call(
            endpoint="auth.cgi",
            api="SYNO.API.Auth",
            version=7,
            method="login",
            account=self._user,
            passwd=self._password,
            session="synology-mcp",
            format="sid",
        )
        self._sid = data["sid"]

    async def logout(self) -> None:
        if self._sid is None:
            return
        try:
            await self._call(
                endpoint="auth.cgi",
                api="SYNO.API.Auth",
                version=7,
                method="logout",
                session="synology-mcp",
            )
        finally:
            self._sid = None

    async def request(self, api: str, method: str, version: int = 1, **params: Any) -> Any:
        """Call any DSM WebAPI endpoint, logging in automatically if needed."""
        if self._sid is None:
            await self.login()
        return await self._call(
            endpoint="entry.cgi",
            api=api,
            version=version,
            method=method,
            _sid=self._sid,
            **params,
        )

    async def _call(self, endpoint: str, **params: Any) -> Any:
        url = f"{self._base}/{endpoint}"
        response = await self._http.get(url, params=params)
        response.raise_for_status()
        body: dict[str, Any] = response.json()
        if not body.get("success"):
            code: int = body.get("error", {}).get("code", 100)
            raise SynologyError(code, _ERROR_MESSAGES.get(code, ""))
        return body.get("data")

    async def aclose(self) -> None:
        await self.logout()
        await self._http.aclose()

# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

_registry: dict[str, SynologyClient] = {}
_default_nas: str = ""
_current_nas: contextvars.ContextVar[str | None] = contextvars.ContextVar("current_nas", default=None)


def _load_config() -> None:
    global _default_nas

    config_path = os.environ.get("SYNOLOGY_MCP_NAS_CONFIG", "").strip()
    if config_path:
        data: dict[str, Any] = json.loads(Path(config_path).read_text())
        for name, cfg in data.items():
            _registry[name] = SynologyClient(
                host=cfg["host"],
                port=int(cfg.get("port", 5001)),
                https=bool(cfg.get("https", True)),
                verify_ssl=bool(cfg.get("verify_ssl", True)),
                user=cfg["user"],
                password=cfg["password"],
            )
        _default_nas = next(iter(_registry))
    else:
        # Backward-compat: single NAS from SYNOLOGY_MCP_* env vars
        _registry["default"] = SynologyClient(
            host=os.environ["SYNOLOGY_MCP_HOST"],
            port=int(os.environ.get("SYNOLOGY_MCP_PORT", "5001")),
            https=os.environ.get("SYNOLOGY_MCP_HTTPS", "true").lower() != "false",
            verify_ssl=os.environ.get("SYNOLOGY_MCP_VERIFY_SSL", "true").lower() != "false",
            user=os.environ["SYNOLOGY_MCP_USER"],
            password=os.environ["SYNOLOGY_MCP_PASSWORD"],
        )
        _default_nas = "default"


def get_client(name: str | None = None) -> SynologyClient:
    if not _registry:
        _load_config()
    resolved = name or _current_nas.get() or _default_nas
    if resolved not in _registry:
        available = ", ".join(_registry)
        raise ValueError(f"Unknown NAS '{resolved}'. Available: {available}")
    return _registry[resolved]


def set_current_nas(name: str) -> contextvars.Token:
    """Set the active NAS for the current async task. Returns a reset token."""
    return _current_nas.set(name)


def list_nas_names() -> list[str]:
    if not _registry:
        _load_config()
    return list(_registry)


def get_default_nas() -> str:
    if not _registry:
        _load_config()
    return _default_nas


async def aclose_all() -> None:
    for client in _registry.values():
        await client.aclose()
