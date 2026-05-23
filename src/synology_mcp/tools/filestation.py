"""File Station tools."""

from __future__ import annotations

from typing import Any

import mcp.types as types

from synology_mcp.client import get_client

_API = "SYNO.FileStation"

TOOLS: list[types.Tool] = [
    types.Tool(
        name="list_shares",
        description="List all shared folders visible to the logged-in user.",
        inputSchema={
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "description": "Max shares to return", "default": 100},
                "offset": {"type": "integer", "description": "Zero-based offset", "default": 0},
            },
        },
    ),
    types.Tool(
        name="list_files",
        description=(
            "List files and sub-folders inside a folder. "
            "Returns file sizes for regular files but NOT for directories. "
            "To get folder sizes use get_folder_size instead."
        ),
        inputSchema={
            "type": "object",
            "properties": {
                "folder_path": {"type": "string", "description": "Absolute path, e.g. /volume1/homes"},
                "limit": {"type": "integer", "default": 100},
                "offset": {"type": "integer", "default": 0},
                "sort_by": {"type": "string", "enum": ["name", "size", "time", "crtime"], "default": "name"},
                "sort_direction": {"type": "string", "enum": ["asc", "desc"], "default": "asc"},
            },
            "required": ["folder_path"],
        },
    ),
    types.Tool(
        name="get_file_info",
        description="Return detailed metadata (size, timestamps, permissions) for one or more paths.",
        inputSchema={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Comma-separated absolute paths"},
            },
            "required": ["path"],
        },
    ),
    types.Tool(
        name="create_folder",
        description="Create a new folder inside an existing folder.",
        inputSchema={
            "type": "object",
            "properties": {
                "folder_path": {"type": "string", "description": "Parent folder path"},
                "name": {"type": "string", "description": "New folder name"},
                "force_parent": {"type": "boolean", "description": "Create missing parents", "default": False},
            },
            "required": ["folder_path", "name"],
        },
    ),
    types.Tool(
        name="rename",
        description="Rename a single file or folder.",
        inputSchema={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Absolute path of the item to rename"},
                "name": {"type": "string", "description": "New name (filename only, not a full path)"},
            },
            "required": ["path", "name"],
        },
    ),
    types.Tool(
        name="delete",
        description="Delete one or more files or folders.",
        inputSchema={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Comma-separated absolute paths"},
                "recursive": {"type": "boolean", "description": "Delete folders recursively", "default": True},
            },
            "required": ["path"],
        },
    ),
    types.Tool(
        name="search_files",
        description="Search for files matching a glob pattern inside a folder (recursive).",
        inputSchema={
            "type": "object",
            "properties": {
                "folder_path": {"type": "string", "description": "Root folder to search in"},
                "pattern": {"type": "string", "description": "Glob pattern, e.g. *.pdf"},
                "limit": {"type": "integer", "default": 100},
                "offset": {"type": "integer", "default": 0},
            },
            "required": ["folder_path", "pattern"],
        },
    ),
    types.Tool(
        name="get_download_url",
        description="Generate a temporary one-time download URL for a file.",
        inputSchema={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Absolute path of the file"},
            },
            "required": ["path"],
        },
    ),
    types.Tool(
        name="get_folder_size",
        description=(
            "Calculate the total size (bytes), number of files, and number of "
            "sub-directories for one or more folders. "
            "Use this tool whenever the user asks about folder weight, disk usage, "
            "or how much space a directory occupies. "
            "NOTE: list_files does NOT return folder sizes — always use this tool instead."
        ),
        inputSchema={
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Comma-separated absolute folder paths, e.g. /volume1/photos,/volume1/video",
                },
                "timeout": {
                    "type": "integer",
                    "description": "Max seconds to wait for the size calculation (default 30)",
                    "default": 30,
                },
            },
            "required": ["path"],
        },
    ),
]


async def call(name: str, args: dict[str, Any]) -> Any:
    c = get_client()

    if name == "list_shares":
        return await c.request(
            api=f"{_API}.List", method="list_share", version=2,
            limit=args.get("limit", 100),
            offset=args.get("offset", 0),
            additional="volume_status,quota",
        )

    if name == "list_files":
        return await c.request(
            api=f"{_API}.List", method="list", version=2,
            folder_path=args["folder_path"],
            limit=args.get("limit", 100),
            offset=args.get("offset", 0),
            sort_by=args.get("sort_by", "name"),
            sort_direction=args.get("sort_direction", "asc"),
            additional="size,time,perm,type",
        )

    if name == "get_file_info":
        return await c.request(
            api=f"{_API}.List", method="getinfo", version=2,
            path=args["path"],
            additional="size,time,perm,type,real_path",
        )

    if name == "create_folder":
        return await c.request(
            api=f"{_API}.CreateFolder", method="create", version=2,
            folder_path=args["folder_path"],
            name=args["name"],
            force_parent=str(args.get("force_parent", False)).lower(),
        )

    if name == "rename":
        return await c.request(
            api=f"{_API}.Rename", method="rename", version=2,
            path=args["path"],
            name=args["name"],
        )

    if name == "delete":
        return await c.request(
            api=f"{_API}.Delete", method="delete", version=2,
            path=args["path"],
            recursive=str(args.get("recursive", True)).lower(),
        )

    if name == "search_files":
        start = await c.request(
            api=f"{_API}.Search", method="start", version=2,
            folder_path=args["folder_path"],
            pattern=args["pattern"],
            recursive=True,
        )
        return await c.request(
            api=f"{_API}.Search", method="list", version=2,
            taskid=start["taskid"],
            limit=args.get("limit", 100),
            offset=args.get("offset", 0),
            additional="size,time,type",
        )

    if name == "get_download_url":
        return await c.request(
            api=f"{_API}.Download", method="download", version=2,
            path=args["path"],
            mode="open",
        )

    if name == "get_folder_size":
        import asyncio as _asyncio

        start = await c.request(
            api=f"{_API}.DirSize", method="start", version=1,
            path=args["path"],
        )
        taskid = start["taskid"]
        timeout = int(args.get("timeout", 30))
        status: dict[str, Any] = {}
        for _ in range(timeout):
            await _asyncio.sleep(1)
            status = await c.request(
                api=f"{_API}.DirSize", method="status", version=1,
                taskid=taskid,
            )
            if status.get("finished"):
                break
        # Clean up the async task regardless of whether it finished
        try:
            await c.request(api=f"{_API}.DirSize", method="stop", version=1, taskid=taskid)
        except Exception:  # noqa: BLE001
            pass
        return {
            "path": args["path"],
            "finished": status.get("finished", False),
            "total_size": status.get("total_size", 0),
            "num_dir": status.get("num_dir", 0),
            "num_file": status.get("num_file", 0),
        }

    raise ValueError(f"Unknown File Station tool: {name}")
