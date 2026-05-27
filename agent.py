"""AI agent that drives the Synology MCP server.

Provider selection (SYNOLOGY_MCP_AI_PROVIDER env var):
  openrouter | groq | gemini | cloudflare | cerebras | mistral | ollama

All providers are accessed through the OpenAI-compatible chat API.

Server mode (SYNOLOGY_MCP_DOCKER_IMAGE env var):
  When set, the MCP server is started as a Docker container instead of a
  local Python subprocess.  Single-NAS credentials are forwarded as -e flags;
  multi-NAS config files are bind-mounted read-only.

Usage:
    python agent.py
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from typing import Any

from dotenv import load_dotenv
from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client
from openai import AsyncOpenAI
from openai.types.chat import ChatCompletionMessageParam

load_dotenv()

# src/ directory — needed so the server subprocess can import synology_mcp
_SRC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "src")

# ---------------------------------------------------------------------------
# Provider registry
# ---------------------------------------------------------------------------

_PROVIDERS: dict[str, dict[str, Any]] = {
    "openrouter": {
        "base_url": "https://openrouter.ai/api/v1",
        "default_model": "openai/gpt-4o-mini",
        "api_key_env": "SYNOLOGY_MCP_OPENROUTER_API_KEY",
    },
    "groq": {
        "base_url": "https://api.groq.com/openai/v1",
        "default_model": "llama-3.3-70b-versatile",
        "api_key_env": "SYNOLOGY_MCP_GROQ_API_KEY",
    },
    "gemini": {
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "default_model": "gemini-2.0-flash",
        "api_key_env": "SYNOLOGY_MCP_GEMINI_API_KEY",
    },
    "cloudflare": {
        "base_url": None,  # built at runtime using SYNOLOGY_MCP_CLOUDFLARE_ACCOUNT_ID
        "default_model": "@cf/meta/llama-3.3-70b-instruct-fp8-fast",
        "api_key_env": "SYNOLOGY_MCP_CLOUDFLARE_API_KEY",
    },
    "cerebras": {
        "base_url": "https://api.cerebras.ai/v1",
        "default_model": "llama-3.3-70b",
        "api_key_env": "SYNOLOGY_MCP_CEREBRAS_API_KEY",
    },
    "mistral": {
        "base_url": "https://api.mistral.ai/v1",
        "default_model": "mistral-small-latest",
        "api_key_env": "SYNOLOGY_MCP_MISTRAL_API_KEY",
    },
    "ollama": {
        "base_url": None,  # from SYNOLOGY_MCP_OLLAMA_BASE_URL, defaults to localhost
        "default_model": "llama3.2",
        "api_key_env": None,  # no key required
    },
}

_SYSTEM_PROMPT = """You are an assistant that helps manage a Synology NAS via its DSM API.
Always reply in the same language the user writes in.

## Autonomous workflows — act immediately, do NOT ask clarifying questions

### General NAS status ("how is the NAS?", "come sta il NAS?", "stato del NAS", etc.)
Call these tools in order WITHOUT asking first:
1. `get_system_utilization` — CPU, RAM, network, disk I/O
2. `get_storage_info` — volume free/used space and health
Then summarise both results in a single response.
If multiple NAS are configured, repeat for each one (use the `nas` parameter).

### Folder sizes ("quanto pesa X?", "spazio di X", "how much space does X use?")
CRITICAL: you MUST call `get_folder_size`. NEVER use `list_files`, `get_shared_folder`, or `get_storage_info` for this.
Workflow:
1. Call `list_shares` → get absolute paths (prepend mountpoint, e.g. /volume1/bckvm).
2. Call `get_folder_size` with the ABSOLUTE path for each folder needed.

## Tool selection — mandatory mapping
| User intent | Correct tool | WRONG tools |
|---|---|---|
| folder size / disk usage | `get_folder_size` | list_files, get_shared_folder, get_storage_info |
| list files inside a folder | `list_files` | — |
| list top-level shared folders | `list_shares` or `list_shared_folders` | — |
| CPU / RAM / network metrics | `get_system_utilization` | — |
| free / used space on a volume | `get_storage_info` | — |

## Hard limits
- Maximum 8 tool calls per turn. Stop after 8.
- NEVER repeat a tool call with the same arguments.
- NEVER call `get_shared_folder` or `list_users` unless explicitly asked.
- Do NOT ask the user what to check when the request clearly implies a status overview — just do it.

## General rules
- All file paths must be absolute (e.g. /volume1/photos).
- Shared folders live under /volume1/, /volume2/, etc.
- Summarise tool results concisely; convert bytes to human-readable (KB/MB/GB/TB).
- If a tool returns an error, report it clearly and stop.
"""


# ---------------------------------------------------------------------------
# Provider factory
# ---------------------------------------------------------------------------

def _build_openai_client(provider_name: str) -> tuple[AsyncOpenAI, str]:
    """Return (AsyncOpenAI client, model name) for the configured provider."""
    provider_name = provider_name.lower()
    if provider_name not in _PROVIDERS:
        raise ValueError(
            f"Unknown provider '{provider_name}'. "
            f"Choose from: {', '.join(_PROVIDERS)}"
        )
    cfg = _PROVIDERS[provider_name]

    if provider_name == "cloudflare":
        account_id = os.environ.get("SYNOLOGY_MCP_CLOUDFLARE_ACCOUNT_ID", "")
        if not account_id:
            raise ValueError("SYNOLOGY_MCP_CLOUDFLARE_ACCOUNT_ID is required for the cloudflare provider.")
        base_url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/v1"
    elif provider_name == "ollama":
        base_url = (
            os.environ.get("SYNOLOGY_MCP_OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/") + "/v1"
        )
    else:
        base_url = cfg["base_url"]

    api_key_env: str | None = cfg["api_key_env"]
    if api_key_env:
        api_key = os.environ.get(api_key_env, "")
        if not api_key:
            raise ValueError(f"{api_key_env} is not set in the environment.")
    else:
        api_key = "ollama"  # openai SDK requires a non-empty string

    model: str = os.environ.get("SYNOLOGY_MCP_AI_MODEL", "").strip() or cfg["default_model"]
    client = AsyncOpenAI(api_key=api_key, base_url=base_url)
    return client, model


# ---------------------------------------------------------------------------
# MCP server params — local subprocess or Docker container
# ---------------------------------------------------------------------------

def _local_server_params() -> StdioServerParameters:
    existing_pp = os.environ.get("PYTHONPATH", "")
    pythonpath = f"{_SRC_DIR}:{existing_pp}" if existing_pp else _SRC_DIR
    return StdioServerParameters(
        command=sys.executable,
        args=["-m", "synology_mcp.server"],
        env={**os.environ, "PYTHONPATH": pythonpath},
    )


def _docker_server_params(image: str) -> StdioServerParameters:
    args: list[str] = ["run", "-i", "--rm"]

    nas_config = os.environ.get("SYNOLOGY_MCP_NAS_CONFIG", "").strip()
    if nas_config:
        nas_config = os.path.abspath(nas_config)
        # Multi-NAS: bind-mount the config file read-only
        args += ["-v", f"{nas_config}:/config/nas_config.json:ro"]
        args += ["-e", "SYNOLOGY_MCP_NAS_CONFIG=/config/nas_config.json"]
    else:
        # Single NAS: forward individual credentials
        for var in (
            "SYNOLOGY_MCP_HOST",
            "SYNOLOGY_MCP_PORT",
            "SYNOLOGY_MCP_HTTPS",
            "SYNOLOGY_MCP_VERIFY_SSL",
            "SYNOLOGY_MCP_USER",
            "SYNOLOGY_MCP_PASSWORD",
        ):
            val = os.environ.get(var, "")
            if val:
                args += ["-e", f"{var}={val}"]

    args.append(image)
    return StdioServerParameters(command="docker", args=args)


def _server_params() -> StdioServerParameters:
    docker_image = os.environ.get("SYNOLOGY_MCP_DOCKER_IMAGE", "").strip()
    if docker_image:
        return _docker_server_params(docker_image)
    return _local_server_params()


# ---------------------------------------------------------------------------
# MCP ↔ OpenAI tool conversion
# ---------------------------------------------------------------------------

def _mcp_tools_to_openai(tools: list[Any]) -> list[dict[str, Any]]:
    return [
        {
            "type": "function",
            "function": {
                "name": t.name,
                "description": t.description or "",
                "parameters": t.inputSchema,
            },
        }
        for t in tools
    ]


# ---------------------------------------------------------------------------
# Agentic loop
# ---------------------------------------------------------------------------

async def run_agent(
    session: ClientSession,
    openai_client: AsyncOpenAI,
    model: str,
    user_message: str,
    history: list[ChatCompletionMessageParam],
) -> str:
    """Run one user turn, returning the assistant's final text reply.

    *history* is mutated in place so the caller can maintain multi-turn context.
    """
    tools_result = await session.list_tools()
    openai_tools = _mcp_tools_to_openai(tools_result.tools)

    history.append({"role": "user", "content": user_message})

    while True:
        response = await openai_client.chat.completions.create(
            model=model,
            messages=[{"role": "system", "content": _SYSTEM_PROMPT}, *history],
            tools=openai_tools,
            tool_choice="auto",
        )

        msg = response.choices[0].message
        finish_reason = response.choices[0].finish_reason

        assistant_entry: ChatCompletionMessageParam = {"role": "assistant", "content": msg.content or ""}
        if msg.tool_calls:
            assistant_entry["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {"name": tc.function.name, "arguments": tc.function.arguments},
                }
                for tc in msg.tool_calls
            ]
        history.append(assistant_entry)

        if finish_reason != "tool_calls" or not msg.tool_calls:
            return msg.content or ""

        # Execute all requested tool calls via MCP
        for tc in msg.tool_calls:
            tool_name = tc.function.name
            try:
                args: dict[str, Any] = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}

            print(f"  [tool] {tool_name}({json.dumps(args, ensure_ascii=False)})", flush=True)

            try:
                result = await session.call_tool(tool_name, args)
                tool_output = "\n".join(
                    block.text if hasattr(block, "text") else str(block)
                    for block in result.content
                )
            except Exception as exc:  # noqa: BLE001
                tool_output = f"Error calling {tool_name}: {exc}"

            history.append({"role": "tool", "tool_call_id": tc.id, "content": tool_output})


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

async def _main_async() -> None:
    provider_name = os.environ.get("SYNOLOGY_MCP_AI_PROVIDER", "groq").strip()

    try:
        openai_client, model = _build_openai_client(provider_name)
    except ValueError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        sys.exit(1)

    server_params = _server_params()
    mode = "docker" if os.environ.get("SYNOLOGY_MCP_DOCKER_IMAGE", "").strip() else "local"

    print(f"Synology AI Agent  |  provider={provider_name}  model={model}  server={mode}")
    print("Type your request, or 'exit' / Ctrl-C to quit.\n")

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            history: list[ChatCompletionMessageParam] = []

            while True:
                try:
                    user_input = input("You: ").strip()
                except (EOFError, KeyboardInterrupt):
                    print("\nBye.")
                    break

                if not user_input:
                    continue
                if user_input.lower() in {"exit", "quit", "q"}:
                    print("Bye.")
                    break

                try:
                    reply = await run_agent(
                        session, openai_client, model, user_input, history
                    )
                    print(f"Assistant: {reply}\n")
                except Exception as exc:  # noqa: BLE001
                    print(f"Error: {exc}\n", file=sys.stderr)


def main() -> None:
    asyncio.run(_main_async())


if __name__ == "__main__":
    main()
