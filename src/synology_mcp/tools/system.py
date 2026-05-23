"""System tools — DSM info, storage, and network status."""

from __future__ import annotations

from typing import Any

import mcp.types as types

from synology_mcp.client import get_client

TOOLS: list[types.Tool] = [
    types.Tool(
        name="get_dsm_info",
        description="Return DSM version, model name, serial number, and uptime.",
        inputSchema={"type": "object", "properties": {}},
    ),
    types.Tool(
        name="get_storage_info",
        description="Return storage pool and volume status (total/used/free space, health).",
        inputSchema={"type": "object", "properties": {}},
    ),
    types.Tool(
        name="get_network_info",
        description="Return network interface configuration (IP addresses, DNS, gateway).",
        inputSchema={"type": "object", "properties": {}},
    ),
    types.Tool(
        name="get_system_utilization",
        description="Return real-time CPU, memory, network, and disk utilisation metrics.",
        inputSchema={"type": "object", "properties": {}},
    ),
    types.Tool(
        name="list_packages",
        description="List all installed packages (applications) on DSM.",
        inputSchema={"type": "object", "properties": {}},
    ),
    types.Tool(
        name="list_users",
        description="List DSM local user accounts.",
        inputSchema={"type": "object", "properties": {}},
    ),
    types.Tool(
        name="get_quota",
        description="Return disk quota settings for all users and shared folders.",
        inputSchema={"type": "object", "properties": {}},
    ),
]


async def call(name: str, args: dict[str, Any]) -> Any:  # noqa: ARG001
    c = get_client()

    if name == "get_dsm_info":
        return await c.request(api="SYNO.DSM.Info", method="getinfo", version=2)

    if name == "get_storage_info":
        return await c.request(api="SYNO.Storage.CGI.Storage", method="load_info", version=1)

    if name == "get_network_info":
        return await c.request(api="SYNO.Core.Network", method="list", version=1)

    if name == "get_system_utilization":
        return await c.request(
            api="SYNO.Core.System.Utilization", method="get", version=1,
            resource="cpu,memory,network,disk",
        )

    if name == "list_packages":
        return await c.request(
            api="SYNO.Core.Package", method="list", version=2,
            additional="status,description,thumbnail",
        )

    if name == "list_users":
        return await c.request(
            api="SYNO.Core.User", method="list", version=1,
            additional="email,description,expired,cannot_chg_passwd",
        )

    if name == "get_quota":
        return await c.request(api="SYNO.Core.Quota", method="get", version=1)

    raise ValueError(f"Unknown system tool: {name}")
