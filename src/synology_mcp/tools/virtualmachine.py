"""Virtual Machine Manager tools — manage VMs and snapshots on DSM."""

from __future__ import annotations

from typing import Any

import mcp.types as types

from synology_mcp.client import get_client

_GUEST_API = "SYNO.Virtualization.API.Guest"
_SNAP_API = "SYNO.Virtualization.API.Guest.Snapshot"

TOOLS: list[types.Tool] = [
    types.Tool(
        name="list_vms",
        description="List all virtual machines managed by Virtual Machine Manager.",
        inputSchema={
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "default": 100},
                "offset": {"type": "integer", "default": 0},
            },
        },
    ),
    types.Tool(
        name="get_vm",
        description="Return detailed information about a specific VM.",
        inputSchema={
            "type": "object",
            "properties": {
                "guest_id": {"type": "string", "description": "VM guest ID"},
            },
            "required": ["guest_id"],
        },
    ),
    types.Tool(
        name="poweron_vm",
        description="Power on a virtual machine.",
        inputSchema={
            "type": "object",
            "properties": {
                "guest_id": {"type": "string", "description": "VM guest ID"},
            },
            "required": ["guest_id"],
        },
    ),
    types.Tool(
        name="shutdown_vm",
        description="Send a graceful shutdown signal to a virtual machine.",
        inputSchema={
            "type": "object",
            "properties": {
                "guest_id": {"type": "string", "description": "VM guest ID"},
            },
            "required": ["guest_id"],
        },
    ),
    types.Tool(
        name="poweroff_vm",
        description="Force power off a virtual machine (equivalent to pulling the power plug).",
        inputSchema={
            "type": "object",
            "properties": {
                "guest_id": {"type": "string", "description": "VM guest ID"},
            },
            "required": ["guest_id"],
        },
    ),
    types.Tool(
        name="list_vm_snapshots",
        description="List all snapshots for a virtual machine.",
        inputSchema={
            "type": "object",
            "properties": {
                "guest_id": {"type": "string", "description": "VM guest ID"},
            },
            "required": ["guest_id"],
        },
    ),
    types.Tool(
        name="create_vm_snapshot",
        description="Create a snapshot of a virtual machine.",
        inputSchema={
            "type": "object",
            "properties": {
                "guest_id": {"type": "string", "description": "VM guest ID"},
                "snapshot_name": {"type": "string", "description": "Snapshot display name"},
                "description": {"type": "string", "description": "Optional snapshot description"},
            },
            "required": ["guest_id", "snapshot_name"],
        },
    ),
    types.Tool(
        name="delete_vm_snapshot",
        description="Delete a virtual machine snapshot.",
        inputSchema={
            "type": "object",
            "properties": {
                "guest_id": {"type": "string", "description": "VM guest ID"},
                "snapshot_id": {"type": "string", "description": "Snapshot ID"},
            },
            "required": ["guest_id", "snapshot_id"],
        },
    ),
]


async def call(name: str, args: dict[str, Any]) -> Any:
    c = get_client()

    if name == "list_vms":
        return await c.request(
            api=_GUEST_API, method="list", version=1,
            limit=args.get("limit", 100),
            offset=args.get("offset", 0),
        )

    if name == "get_vm":
        return await c.request(
            api=_GUEST_API, method="get", version=1,
            guest_id=args["guest_id"],
        )

    if name == "poweron_vm":
        return await c.request(
            api=_GUEST_API, method="poweron", version=1,
            guest_id=args["guest_id"],
        )

    if name == "shutdown_vm":
        return await c.request(
            api=_GUEST_API, method="shutdown", version=1,
            guest_id=args["guest_id"],
        )

    if name == "poweroff_vm":
        return await c.request(
            api=_GUEST_API, method="poweroff", version=1,
            guest_id=args["guest_id"],
        )

    if name == "list_vm_snapshots":
        return await c.request(
            api=_SNAP_API, method="list", version=1,
            guest_id=args["guest_id"],
        )

    if name == "create_vm_snapshot":
        params: dict[str, Any] = {
            "guest_id": args["guest_id"],
            "snapshot_name": args["snapshot_name"],
        }
        if args.get("description"):
            params["description"] = args["description"]
        return await c.request(api=_SNAP_API, method="create", version=1, **params)

    if name == "delete_vm_snapshot":
        return await c.request(
            api=_SNAP_API, method="delete", version=1,
            guest_id=args["guest_id"],
            snapshot_id=args["snapshot_id"],
        )

    raise ValueError(f"Unknown virtual machine tool: {name}")
