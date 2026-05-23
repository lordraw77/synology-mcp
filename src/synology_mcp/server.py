"""MCP server entry point.

Transport : stdio  (JSON-RPC 2.0 managed by the mcp library)
Protocol  : MCP 2024-11-05
Auth      : .env loaded by synology_mcp.client via python-dotenv

Multi-NAS
---------
When more than one NAS is configured (via NAS_CONFIG JSON file), a 'nas'
parameter is automatically injected into every tool's input schema.
server.py extracts it before dispatching and sets the context var so that
get_client() inside each tool returns the right SynologyClient instance.
"""

from __future__ import annotations

import asyncio
import json
from copy import deepcopy
from typing import Any

import mcp.types as types
from mcp.server import Server
from mcp.server.stdio import stdio_server

from synology_mcp import client as client_module
from synology_mcp.client import SynologyError, get_client  # noqa: F401 (used indirectly)
from synology_mcp.tools import (
    container,
    downloadstation,
    filestation,
    logcenter,
    power,
    sharedfolder,
    sharinglinks,
    system,
    taskscheduler,
    usermgmt,
    virtualmachine,
)

_MODULES = [
    filestation,
    downloadstation,
    system,
    taskscheduler,
    logcenter,
    power,
    container,
    virtualmachine,
    sharedfolder,
    usermgmt,
    sharinglinks,
]

_ALL_TOOLS: list[types.Tool] = [t for mod in _MODULES for t in mod.TOOLS]
_DISPATCHERS: dict[str, Any] = {t.name: mod.call for mod in _MODULES for t in mod.TOOLS}

# Meta-tool — not in any module
_LIST_NAS_TOOL = types.Tool(
    name="list_nas",
    description=(
        "List all configured NAS devices with their names, hosts, and ports. "
        "Use the name returned here as the 'nas' argument in any other tool."
    ),
    inputSchema={"type": "object", "properties": {}},
)

server = Server("synology-mcp")


def _inject_nas_param(tool: types.Tool, nas_names: list[str], default: str) -> types.Tool:
    """Return a copy of *tool* with an optional 'nas' parameter added."""
    schema = deepcopy(tool.inputSchema)
    schema.setdefault("properties", {})
    schema["properties"]["nas"] = {
        "type": "string",
        "enum": nas_names,
        "description": (
            f"NAS to target. Available: {', '.join(nas_names)}. "
            f"Defaults to '{default}'."
        ),
    }
    return types.Tool(name=tool.name, description=tool.description, inputSchema=schema)


@server.list_tools()
async def list_tools() -> list[types.Tool]:
    nas_names = client_module.list_nas_names()
    tools = [_LIST_NAS_TOOL, *_ALL_TOOLS]
    if len(nas_names) > 1:
        default = client_module.get_default_nas()
        tools = [_LIST_NAS_TOOL] + [_inject_nas_param(t, nas_names, default) for t in _ALL_TOOLS]
    return tools


@server.call_tool()
async def call_tool(name: str, arguments: dict[str, Any]) -> list[types.TextContent]:
    if name == "list_nas":
        client_module.list_nas_names()  # ensure config loaded
        result = []
        for nas_name in client_module.list_nas_names():
            c = client_module.get_client(nas_name)
            result.append({
                "name": nas_name,
                "host": c._base,
                "default": nas_name == client_module.get_default_nas(),
            })
        return [types.TextContent(type="text", text=json.dumps(result, indent=2))]

    if name not in _DISPATCHERS:
        raise ValueError(f"Unknown tool: {name}")

    args = dict(arguments)
    nas_name = args.pop("nas", None)

    token = None
    if nas_name:
        token = client_module.set_current_nas(nas_name)
    try:
        result = await _DISPATCHERS[name](name, args)
    except SynologyError as exc:
        return [types.TextContent(type="text", text=f"Error {exc.code}: {exc}")]
    finally:
        if token is not None:
            client_module._current_nas.reset(token)

    return [types.TextContent(type="text", text=json.dumps(result, ensure_ascii=False, indent=2))]


async def _run() -> None:
    async with stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream,
            write_stream,
            server.create_initialization_options(),
        )
    await client_module.aclose_all()


def main() -> None:
    asyncio.run(_run())


if __name__ == "__main__":
    main()
