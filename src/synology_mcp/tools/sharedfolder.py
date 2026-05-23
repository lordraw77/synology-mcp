"""Shared Folder tools — create, delete, and manage DSM shared folders and permissions."""

from __future__ import annotations

import json
from typing import Any

import mcp.types as types

from synology_mcp.client import get_client

_API = "SYNO.Core.Share"
_PERM_API = "SYNO.Core.Share.Permission"

TOOLS: list[types.Tool] = [
    types.Tool(
        name="list_shared_folders",
        description="List all shared folders on the NAS with quota and volume info.",
        inputSchema={
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "default": 100},
                "offset": {"type": "integer", "default": 0},
            },
        },
    ),
    types.Tool(
        name="get_shared_folder",
        description="Return detailed configuration of a specific shared folder.",
        inputSchema={
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Shared folder name"},
            },
            "required": ["name"],
        },
    ),
    types.Tool(
        name="create_shared_folder",
        description="Create a new shared folder on the NAS.",
        inputSchema={
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Folder name (no spaces recommended)"},
                "volume_path": {"type": "string", "description": "Volume to create it on, e.g. /volume1"},
                "description": {"type": "string", "description": "Optional description"},
                "encrypt": {"type": "boolean", "description": "Enable folder encryption", "default": False},
                "hide_unreadable": {"type": "boolean", "description": "Hide files the user cannot read", "default": False},
                "enable_recycle_bin": {"type": "boolean", "description": "Enable recycle bin", "default": True},
            },
            "required": ["name", "volume_path"],
        },
    ),
    types.Tool(
        name="delete_shared_folder",
        description="Delete a shared folder and all its contents. This action is irreversible.",
        inputSchema={
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Shared folder name"},
            },
            "required": ["name"],
        },
    ),
    types.Tool(
        name="get_folder_permissions",
        description="Return user and group permission list for a shared folder.",
        inputSchema={
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Shared folder name"},
                "user_group": {
                    "type": "string",
                    "enum": ["local_user", "local_group", "system"],
                    "description": "Type of principals to list",
                    "default": "local_user",
                },
            },
            "required": ["name"],
        },
    ),
    types.Tool(
        name="set_folder_permissions",
        description=(
            "Set read/write permissions on a shared folder for users or groups. "
            "permission values: 'rw' (read-write), 'ro' (read-only), 'no' (no access), 'deny' (deny)."
        ),
        inputSchema={
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Shared folder name"},
                "permissions": {
                    "type": "array",
                    "description": "List of permission entries",
                    "items": {
                        "type": "object",
                        "properties": {
                            "name": {"type": "string", "description": "Username or group name"},
                            "isgroup": {"type": "boolean", "description": "true if this is a group"},
                            "perm": {
                                "type": "object",
                                "properties": {
                                    "share_right": {"type": "string", "enum": ["rw", "ro", "no", "deny"]},
                                },
                                "required": ["share_right"],
                            },
                        },
                        "required": ["name", "isgroup", "perm"],
                    },
                },
            },
            "required": ["name", "permissions"],
        },
    ),
]


async def call(name: str, args: dict[str, Any]) -> Any:
    c = get_client()

    if name == "list_shared_folders":
        return await c.request(
            api=_API, method="list", version=1,
            limit=args.get("limit", 100),
            offset=args.get("offset", 0),
            additional="quota,share_quota,encryption,hidden,sync_share,child_share",
        )

    if name == "get_shared_folder":
        return await c.request(
            api=_API, method="get", version=1,
            name=args["name"],
            additional="quota,encryption,hidden,recycle_bin",
        )

    if name == "create_shared_folder":
        params: dict[str, Any] = {
            "name": args["name"],
            "vol_path": args["volume_path"],
            "enable_recycle_bin": args.get("enable_recycle_bin", True),
            "hide_unreadable": args.get("hide_unreadable", False),
        }
        if args.get("description"):
            params["desc"] = args["description"]
        if args.get("encrypt"):
            params["encryption"] = 1
        return await c.request(api=_API, method="create", version=1, **params)

    if name == "delete_shared_folder":
        return await c.request(
            api=_API, method="delete", version=1,
            name=args["name"],
        )

    if name == "get_folder_permissions":
        return await c.request(
            api=_PERM_API, method="list", version=1,
            name=args["name"],
            user_group=args.get("user_group", "local_user"),
        )

    if name == "set_folder_permissions":
        return await c.request(
            api=_PERM_API, method="set", version=1,
            name=args["name"],
            user_group="local_user",
            permission=json.dumps(args["permissions"]),
        )

    raise ValueError(f"Unknown shared folder tool: {name}")
