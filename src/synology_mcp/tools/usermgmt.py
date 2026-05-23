"""User and Group management tools — create, modify, and delete DSM local accounts."""

from __future__ import annotations

from typing import Any

import mcp.types as types

from synology_mcp.client import get_client

_USER_API = "SYNO.Core.User"
_GROUP_API = "SYNO.Core.Group"

TOOLS: list[types.Tool] = [
    types.Tool(
        name="create_user",
        description="Create a new local DSM user account.",
        inputSchema={
            "type": "object",
            "properties": {
                "username": {"type": "string", "description": "Login name (no spaces)"},
                "password": {"type": "string", "description": "Initial password"},
                "description": {"type": "string", "description": "Display description"},
                "email": {"type": "string", "description": "Email address"},
                "expired": {"type": "string", "description": "Expiry date YYYY-MM-DD, or 'never'", "default": "never"},
                "cannot_change_password": {"type": "boolean", "default": False},
                "password_never_expire": {"type": "boolean", "default": True},
            },
            "required": ["username", "password"],
        },
    ),
    types.Tool(
        name="delete_user",
        description="Delete a local DSM user account.",
        inputSchema={
            "type": "object",
            "properties": {
                "username": {"type": "string"},
            },
            "required": ["username"],
        },
    ),
    types.Tool(
        name="update_user",
        description="Modify a user's description, email, password, or expiry date.",
        inputSchema={
            "type": "object",
            "properties": {
                "username": {"type": "string"},
                "password": {"type": "string", "description": "New password (omit to keep current)"},
                "description": {"type": "string"},
                "email": {"type": "string"},
                "expired": {"type": "string", "description": "Expiry date YYYY-MM-DD or 'never'"},
                "cannot_change_password": {"type": "boolean"},
                "password_never_expire": {"type": "boolean"},
            },
            "required": ["username"],
        },
    ),
    types.Tool(
        name="set_user_enabled",
        description="Enable or disable a local DSM user account.",
        inputSchema={
            "type": "object",
            "properties": {
                "username": {"type": "string"},
                "enabled": {"type": "boolean", "description": "true to enable, false to disable"},
            },
            "required": ["username", "enabled"],
        },
    ),
    types.Tool(
        name="list_groups",
        description="List all local groups on DSM.",
        inputSchema={
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "default": 100},
                "offset": {"type": "integer", "default": 0},
            },
        },
    ),
    types.Tool(
        name="create_group",
        description="Create a new local group.",
        inputSchema={
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Group name"},
                "description": {"type": "string"},
            },
            "required": ["name"],
        },
    ),
    types.Tool(
        name="delete_group",
        description="Delete a local group.",
        inputSchema={
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Group name"},
            },
            "required": ["name"],
        },
    ),
    types.Tool(
        name="set_group_members",
        description="Set the complete member list of a group (replaces existing members).",
        inputSchema={
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Group name"},
                "members": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of usernames to assign to the group",
                },
            },
            "required": ["name", "members"],
        },
    ),
]


async def call(name: str, args: dict[str, Any]) -> Any:
    c = get_client()

    if name == "create_user":
        params: dict[str, Any] = {
            "name": args["username"],
            "password": args["password"],
            "expired": args.get("expired", "never"),
            "cannot_chg_passwd": args.get("cannot_change_password", False),
            "password_never_expire": args.get("password_never_expire", True),
        }
        if args.get("description"):
            params["description"] = args["description"]
        if args.get("email"):
            params["email"] = args["email"]
        return await c.request(api=_USER_API, method="create", version=1, **params)

    if name == "delete_user":
        return await c.request(api=_USER_API, method="delete", version=1, name=args["username"])

    if name == "update_user":
        params = {"name": args["username"]}
        for src, dst in [
            ("password", "password"),
            ("description", "description"),
            ("email", "email"),
            ("expired", "expired"),
        ]:
            if src in args:
                params[dst] = args[src]
        if "cannot_change_password" in args:
            params["cannot_chg_passwd"] = args["cannot_change_password"]
        if "password_never_expire" in args:
            params["password_never_expire"] = args["password_never_expire"]
        return await c.request(api=_USER_API, method="set", version=1, **params)

    if name == "set_user_enabled":
        return await c.request(
            api=_USER_API, method="set", version=1,
            name=args["username"],
            expired="none" if args["enabled"] else "account_disabled",
        )

    if name == "list_groups":
        return await c.request(
            api=_GROUP_API, method="list", version=1,
            limit=args.get("limit", 100),
            offset=args.get("offset", 0),
            additional="members",
        )

    if name == "create_group":
        params = {"name": args["name"]}
        if args.get("description"):
            params["description"] = args["description"]
        return await c.request(api=_GROUP_API, method="create", version=1, **params)

    if name == "delete_group":
        return await c.request(api=_GROUP_API, method="delete", version=1, name=args["name"])

    if name == "set_group_members":
        import json as _json
        return await c.request(
            api=_GROUP_API, method="set", version=1,
            name=args["name"],
            members=_json.dumps(args["members"]),
        )

    raise ValueError(f"Unknown user management tool: {name}")
