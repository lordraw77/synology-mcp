"""File Station Sharing Links — create, list, and delete public download links."""

from __future__ import annotations

from typing import Any

import mcp.types as types

from synology_mcp.client import get_client

_API = "SYNO.FileStation.Sharing"

TOOLS: list[types.Tool] = [
    types.Tool(
        name="list_sharing_links",
        description="List all public sharing links created via File Station.",
        inputSchema={
            "type": "object",
            "properties": {
                "offset": {"type": "integer", "default": 0},
                "limit": {"type": "integer", "default": 100},
                "sort_by": {
                    "type": "string",
                    "enum": ["id", "isFolder", "path", "date_expired", "date_available", "status"],
                    "default": "id",
                },
                "sort_direction": {"type": "string", "enum": ["asc", "desc"], "default": "asc"},
                "force_clean": {"type": "boolean", "description": "Remove expired links before listing", "default": False},
            },
        },
    ),
    types.Tool(
        name="get_sharing_link_info",
        description="Return details of a specific sharing link by its ID.",
        inputSchema={
            "type": "object",
            "properties": {
                "link_id": {"type": "string", "description": "Sharing link ID"},
            },
            "required": ["link_id"],
        },
    ),
    types.Tool(
        name="create_sharing_link",
        description=(
            "Create a public sharing link for one or more files or folders. "
            "Returns the URL that anyone can use to download the file."
        ),
        inputSchema={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Comma-separated absolute paths to share"},
                "password": {"type": "string", "description": "Optional password to protect the link"},
                "date_expired": {
                    "type": "string",
                    "description": "Expiry date in YYYY-MM-DD format. Omit for no expiry.",
                },
                "date_available": {
                    "type": "string",
                    "description": "Date from which the link becomes active, YYYY-MM-DD. Omit to activate immediately.",
                },
            },
            "required": ["path"],
        },
    ),
    types.Tool(
        name="delete_sharing_links",
        description="Delete one or more sharing links by ID.",
        inputSchema={
            "type": "object",
            "properties": {
                "link_ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of sharing link IDs to delete",
                },
            },
            "required": ["link_ids"],
        },
    ),
    types.Tool(
        name="clear_invalid_sharing_links",
        description="Remove all expired or invalid sharing links in one operation.",
        inputSchema={"type": "object", "properties": {}},
    ),
]


async def call(name: str, args: dict[str, Any]) -> Any:
    c = get_client()

    if name == "list_sharing_links":
        return await c.request(
            api=_API, method="list", version=3,
            offset=args.get("offset", 0),
            limit=args.get("limit", 100),
            sort_by=args.get("sort_by", "id"),
            sort_direction=args.get("sort_direction", "asc"),
            force_clean=args.get("force_clean", False),
        )

    if name == "get_sharing_link_info":
        return await c.request(
            api=_API, method="getinfo", version=3,
            id=args["link_id"],
        )

    if name == "create_sharing_link":
        params: dict[str, Any] = {"path": args["path"]}
        if args.get("password"):
            params["password"] = args["password"]
        if args.get("date_expired"):
            params["date_expired"] = args["date_expired"]
        if args.get("date_available"):
            params["date_available"] = args["date_available"]
        return await c.request(api=_API, method="create", version=3, **params)

    if name == "delete_sharing_links":
        import json as _json
        return await c.request(
            api=_API, method="delete", version=3,
            id=_json.dumps(args["link_ids"]),
        )

    if name == "clear_invalid_sharing_links":
        return await c.request(api=_API, method="clear_invalid", version=3)

    raise ValueError(f"Unknown sharing links tool: {name}")
