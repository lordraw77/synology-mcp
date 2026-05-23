"""Container Manager tools — manage Docker containers and images on DSM."""

from __future__ import annotations

from typing import Any

import mcp.types as types

from synology_mcp.client import get_client

_CONTAINER_API = "SYNO.Docker.Container"
_IMAGE_API = "SYNO.Docker.Image"
_PROJECT_API = "SYNO.Docker.Project"

TOOLS: list[types.Tool] = [
    types.Tool(
        name="list_containers",
        description="List all Docker containers (running and stopped) on the NAS.",
        inputSchema={
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "default": 100},
                "offset": {"type": "integer", "default": 0},
            },
        },
    ),
    types.Tool(
        name="get_container",
        description="Return detailed information about a specific container.",
        inputSchema={
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Container name"},
            },
            "required": ["name"],
        },
    ),
    types.Tool(
        name="start_container",
        description="Start a stopped Docker container.",
        inputSchema={
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Container name"},
            },
            "required": ["name"],
        },
    ),
    types.Tool(
        name="stop_container",
        description="Stop a running Docker container.",
        inputSchema={
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Container name"},
            },
            "required": ["name"],
        },
    ),
    types.Tool(
        name="restart_container",
        description="Restart a Docker container.",
        inputSchema={
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Container name"},
            },
            "required": ["name"],
        },
    ),
    types.Tool(
        name="get_container_logs",
        description="Return the stdout/stderr log of a container.",
        inputSchema={
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Container name"},
                "line": {"type": "integer", "description": "Number of log lines to return", "default": 100},
            },
            "required": ["name"],
        },
    ),
    types.Tool(
        name="list_images",
        description="List all Docker images stored on the NAS.",
        inputSchema={
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "default": 100},
                "offset": {"type": "integer", "default": 0},
            },
        },
    ),
    types.Tool(
        name="delete_image",
        description="Delete a Docker image by name and tag.",
        inputSchema={
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Image name, e.g. nginx"},
                "tag": {"type": "string", "description": "Image tag, e.g. latest", "default": "latest"},
            },
            "required": ["name"],
        },
    ),
    types.Tool(
        name="list_projects",
        description="List Docker Compose projects managed by Container Manager.",
        inputSchema={"type": "object", "properties": {}},
    ),
    types.Tool(
        name="set_project_state",
        description="Start or stop a Docker Compose project.",
        inputSchema={
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Project name"},
                "action": {"type": "string", "enum": ["start", "stop"], "description": "Action to perform"},
            },
            "required": ["name", "action"],
        },
    ),
]


async def call(name: str, args: dict[str, Any]) -> Any:
    c = get_client()

    if name == "list_containers":
        return await c.request(
            api=_CONTAINER_API, method="list", version=1,
            limit=args.get("limit", 100),
            offset=args.get("offset", 0),
        )

    if name == "get_container":
        return await c.request(
            api=_CONTAINER_API, method="get", version=1,
            name=args["name"],
        )

    if name == "start_container":
        return await c.request(
            api=_CONTAINER_API, method="start", version=1,
            name=args["name"],
        )

    if name == "stop_container":
        return await c.request(
            api=_CONTAINER_API, method="stop", version=1,
            name=args["name"],
        )

    if name == "restart_container":
        return await c.request(
            api=_CONTAINER_API, method="restart", version=1,
            name=args["name"],
        )

    if name == "get_container_logs":
        return await c.request(
            api=_CONTAINER_API, method="get_log", version=1,
            name=args["name"],
            line=args.get("line", 100),
        )

    if name == "list_images":
        return await c.request(
            api=_IMAGE_API, method="list", version=1,
            limit=args.get("limit", 100),
            offset=args.get("offset", 0),
        )

    if name == "delete_image":
        return await c.request(
            api=_IMAGE_API, method="delete", version=1,
            name=args["name"],
            tag=args.get("tag", "latest"),
        )

    if name == "list_projects":
        return await c.request(api=_PROJECT_API, method="list", version=1)

    if name == "set_project_state":
        return await c.request(
            api=_PROJECT_API, method=args["action"], version=1,
            name=args["name"],
        )

    raise ValueError(f"Unknown container tool: {name}")
