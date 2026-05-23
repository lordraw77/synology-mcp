"""Download Station tools."""

from __future__ import annotations

from typing import Any

import mcp.types as types

from synology_mcp.client import get_client

_TASK_API = "SYNO.DownloadStation.Task"
_INFO_API = "SYNO.DownloadStation.Info"

TOOLS: list[types.Tool] = [
    types.Tool(
        name="list_tasks",
        description="List all download tasks with status and transfer statistics.",
        inputSchema={
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "description": "Max tasks to return (-1 for all)", "default": 100},
                "offset": {"type": "integer", "default": 0},
            },
        },
    ),
    types.Tool(
        name="get_task_info",
        description="Return detailed information about one or more tasks.",
        inputSchema={
            "type": "object",
            "properties": {
                "task_id": {"type": "string", "description": "Comma-separated task IDs"},
            },
            "required": ["task_id"],
        },
    ),
    types.Tool(
        name="create_task",
        description="Add a new download task. Supports HTTP, FTP, magnet links, and ed2k links.",
        inputSchema={
            "type": "object",
            "properties": {
                "uri": {"type": "string", "description": "URL(s) to download — separate multiple with commas"},
                "destination": {"type": "string", "description": "Destination folder (relative to DS default path)"},
                "username": {"type": "string", "description": "Username for password-protected URLs"},
                "auth_password": {"type": "string", "description": "Password for password-protected URLs"},
            },
            "required": ["uri"],
        },
    ),
    types.Tool(
        name="pause_task",
        description="Pause one or more running download tasks.",
        inputSchema={
            "type": "object",
            "properties": {
                "task_id": {"type": "string", "description": "Comma-separated task IDs"},
            },
            "required": ["task_id"],
        },
    ),
    types.Tool(
        name="resume_task",
        description="Resume one or more paused download tasks.",
        inputSchema={
            "type": "object",
            "properties": {
                "task_id": {"type": "string", "description": "Comma-separated task IDs"},
            },
            "required": ["task_id"],
        },
    ),
    types.Tool(
        name="delete_task",
        description="Delete one or more download tasks.",
        inputSchema={
            "type": "object",
            "properties": {
                "task_id": {"type": "string", "description": "Comma-separated task IDs"},
                "force_complete": {"type": "boolean", "description": "Delete even if still running", "default": True},
            },
            "required": ["task_id"],
        },
    ),
    types.Tool(
        name="get_download_station_info",
        description="Return Download Station version and schedule configuration.",
        inputSchema={"type": "object", "properties": {}},
    ),
    types.Tool(
        name="get_download_station_config",
        description="Return Download Station general configuration (default destination, speed limits, etc.).",
        inputSchema={"type": "object", "properties": {}},
    ),
]


async def call(name: str, args: dict[str, Any]) -> Any:
    c = get_client()

    if name == "list_tasks":
        return await c.request(
            api=_TASK_API, method="list", version=3,
            limit=args.get("limit", 100),
            offset=args.get("offset", 0),
            additional="detail,transfer,file",
        )

    if name == "get_task_info":
        return await c.request(
            api=_TASK_API, method="getinfo", version=3,
            id=args["task_id"],
            additional="detail,transfer,file",
        )

    if name == "create_task":
        params: dict[str, Any] = {"uri": args["uri"]}
        if args.get("destination"):
            params["destination"] = args["destination"]
        if args.get("username"):
            params["username"] = args["username"]
        if args.get("auth_password"):
            params["password"] = args["auth_password"]
        return await c.request(api=_TASK_API, method="create", version=3, **params)

    if name == "pause_task":
        return await c.request(api=_TASK_API, method="pause", version=3, id=args["task_id"])

    if name == "resume_task":
        return await c.request(api=_TASK_API, method="resume", version=3, id=args["task_id"])

    if name == "delete_task":
        return await c.request(
            api=_TASK_API, method="delete", version=3,
            id=args["task_id"],
            force_complete=str(args.get("force_complete", True)).lower(),
        )

    if name == "get_download_station_info":
        return await c.request(api=_INFO_API, method="getinfo", version=1)

    if name == "get_download_station_config":
        return await c.request(api=_INFO_API, method="getconfig", version=1)

    raise ValueError(f"Unknown Download Station tool: {name}")
