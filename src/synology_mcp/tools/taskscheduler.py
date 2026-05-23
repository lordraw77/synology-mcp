"""Task Scheduler tools — manage and run DSM scheduled tasks."""

from __future__ import annotations

from typing import Any

import mcp.types as types

from synology_mcp.client import get_client

_API = "SYNO.Core.TaskScheduler"

TOOLS: list[types.Tool] = [
    types.Tool(
        name="list_tasks",
        description="List all scheduled tasks defined in DSM Task Scheduler.",
        inputSchema={"type": "object", "properties": {}},
    ),
    types.Tool(
        name="get_task_output",
        description="Return the last execution result / output log of a scheduled task.",
        inputSchema={
            "type": "object",
            "properties": {
                "task_id": {"type": "integer", "description": "Numeric task ID"},
                "task_name": {"type": "string", "description": "Task name (used together with task_id)"},
            },
            "required": ["task_id", "task_name"],
        },
    ),
    types.Tool(
        name="run_task",
        description="Trigger immediate execution of a scheduled task.",
        inputSchema={
            "type": "object",
            "properties": {
                "task_id": {"type": "integer", "description": "Numeric task ID"},
                "task_name": {"type": "string", "description": "Task name"},
            },
            "required": ["task_id", "task_name"],
        },
    ),
    types.Tool(
        name="set_task_enabled",
        description="Enable or disable a scheduled task.",
        inputSchema={
            "type": "object",
            "properties": {
                "task_id": {"type": "integer", "description": "Numeric task ID"},
                "task_name": {"type": "string", "description": "Task name"},
                "enabled": {"type": "boolean", "description": "true to enable, false to disable"},
            },
            "required": ["task_id", "task_name", "enabled"],
        },
    ),
    types.Tool(
        name="delete_task",
        description="Delete one or more scheduled tasks.",
        inputSchema={
            "type": "object",
            "properties": {
                "task_ids": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "id": {"type": "integer"},
                            "name": {"type": "string"},
                        },
                        "required": ["id", "name"],
                    },
                    "description": "List of {id, name} objects to delete",
                },
            },
            "required": ["task_ids"],
        },
    ),
]


async def call(name: str, args: dict[str, Any]) -> Any:
    c = get_client()

    if name == "list_tasks":
        return await c.request(api=_API, method="list", version=4, limit=-1)

    if name == "get_task_output":
        return await c.request(
            api=_API, method="get_task_output", version=4,
            id=args["task_id"],
            name=args["task_name"],
        )

    if name == "run_task":
        return await c.request(
            api=_API, method="run", version=4,
            id=args["task_id"],
            name=args["task_name"],
        )

    if name == "set_task_enabled":
        return await c.request(
            api=_API, method="set_enabled", version=4,
            id=args["task_id"],
            name=args["task_name"],
            enable=args["enabled"],
        )

    if name == "delete_task":
        import json as _json
        return await c.request(
            api=_API, method="delete", version=4,
            id=_json.dumps([{"id": t["id"], "name": t["name"]} for t in args["task_ids"]]),
        )

    raise ValueError(f"Unknown task scheduler tool: {name}")
