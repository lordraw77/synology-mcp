"""Power management tools — shutdown, reboot, hibernate the NAS."""

from __future__ import annotations

from typing import Any

import mcp.types as types

from synology_mcp.client import get_client

_API = "SYNO.Core.System"

TOOLS: list[types.Tool] = [
    types.Tool(
        name="shutdown_nas",
        description=(
            "Shut down the NAS. "
            "WARNING: this will terminate all running services immediately. "
            "Always confirm with the user before calling this tool."
        ),
        inputSchema={"type": "object", "properties": {}},
    ),
    types.Tool(
        name="reboot_nas",
        description=(
            "Reboot the NAS. "
            "WARNING: all services will restart. "
            "Always confirm with the user before calling this tool."
        ),
        inputSchema={"type": "object", "properties": {}},
    ),
    types.Tool(
        name="hibernate_nas",
        description="Put the NAS drives into hibernation (low-power standby).",
        inputSchema={"type": "object", "properties": {}},
    ),
    types.Tool(
        name="get_power_schedule",
        description="Return the configured auto power-on/off schedule.",
        inputSchema={"type": "object", "properties": {}},
    ),
]


async def call(name: str, args: dict[str, Any]) -> Any:  # noqa: ARG001
    c = get_client()

    if name == "shutdown_nas":
        return await c.request(api=_API, method="shutdown", version=1)

    if name == "reboot_nas":
        return await c.request(api=_API, method="reboot", version=1)

    if name == "hibernate_nas":
        return await c.request(api=_API, method="hibernate", version=1)

    if name == "get_power_schedule":
        return await c.request(api="SYNO.Core.System.PowerSchedule", method="get", version=1)

    raise ValueError(f"Unknown power tool: {name}")
