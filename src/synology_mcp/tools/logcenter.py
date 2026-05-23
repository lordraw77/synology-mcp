"""Log Center tools — query DSM system and connection logs."""

from __future__ import annotations

from typing import Any

import mcp.types as types

from synology_mcp.client import get_client

TOOLS: list[types.Tool] = [
    types.Tool(
        name="get_logs",
        description=(
            "Query DSM system event logs. Supports filtering by keyword, "
            "severity level, and date range."
        ),
        inputSchema={
            "type": "object",
            "properties": {
                "keyword": {"type": "string", "description": "Free-text search term"},
                "level": {
                    "type": "string",
                    "enum": ["info", "warning", "error"],
                    "description": "Minimum severity level to return",
                },
                "date_from": {"type": "string", "description": "Start date in YYYY-MM-DD format"},
                "date_to": {"type": "string", "description": "End date in YYYY-MM-DD format"},
                "limit": {"type": "integer", "default": 100},
                "offset": {"type": "integer", "default": 0},
            },
        },
    ),
    types.Tool(
        name="get_connection_logs",
        description="Return recent file access / connection logs (who connected, from which IP).",
        inputSchema={
            "type": "object",
            "properties": {
                "keyword": {"type": "string", "description": "Filter by username or IP"},
                "limit": {"type": "integer", "default": 100},
                "offset": {"type": "integer", "default": 0},
            },
        },
    ),
    types.Tool(
        name="clear_logs",
        description="Clear all system logs. This action is irreversible.",
        inputSchema={"type": "object", "properties": {}},
    ),
]


async def call(name: str, args: dict[str, Any]) -> Any:
    c = get_client()

    if name == "get_logs":
        params: dict[str, Any] = {
            "limit": args.get("limit", 100),
            "offset": args.get("offset", 0),
        }
        if args.get("keyword"):
            params["keyword"] = args["keyword"]
        if args.get("level"):
            params["level"] = args["level"]
        if args.get("date_from"):
            params["date_from"] = args["date_from"]
        if args.get("date_to"):
            params["date_to"] = args["date_to"]
        return await c.request(api="SYNO.Core.Log", method="list", version=1, **params)

    if name == "get_connection_logs":
        params = {
            "limit": args.get("limit", 100),
            "offset": args.get("offset", 0),
        }
        if args.get("keyword"):
            params["keyword"] = args["keyword"]
        return await c.request(
            api="SYNO.Core.Log", method="list", version=1,
            log_type="connection", **params,
        )

    if name == "clear_logs":
        return await c.request(api="SYNO.Core.Log", method="clear", version=1)

    raise ValueError(f"Unknown log center tool: {name}")
