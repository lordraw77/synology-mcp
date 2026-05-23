"""AI agent that drives the Synology MCP server.

Provider selection (AI_PROVIDER env var):
  openrouter | groq | gemini | cloudflare | cerebras | mistral | ollama

All providers are accessed through the OpenAI-compatible chat API.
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

# ---------------------------------------------------------------------------
# Provider registry
# ---------------------------------------------------------------------------

_PROVIDERS: dict[str, dict[str, Any]] = {
    "openrouter": {
        "base_url": "https://openrouter.ai/api/v1",
        "default_model": "openai/gpt-4o-mini",
        "api_key_env": "OPENROUTER_API_KEY",
    },
    "groq": {
        "base_url": "https://api.groq.com/openai/v1",
        "default_model": "llama-3.3-70b-versatile",
        "api_key_env": "GROQ_API_KEY",
    },
    "gemini": {
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "default_model": "gemini-2.0-flash",
        "api_key_env": "GEMINI_API_KEY",
    },
    "cloudflare": {
        "base_url": None,  # built at runtime using CLOUDFLARE_ACCOUNT_ID
        "default_model": "@cf/meta/llama-3.3-70b-instruct-fp8-fast",
        "api_key_env": "CLOUDFLARE_API_KEY",
    },
    "cerebras": {
        "base_url": "https://api.cerebras.ai/v1",
        "default_model": "llama-3.3-70b",
        "api_key_env": "CEREBRAS_API_KEY",
    },
    "mistral": {
        "base_url": "https://api.mistral.ai/v1",
        "default_model": "mistral-small-latest",
        "api_key_env": "MISTRAL_API_KEY",
    },
    "ollama": {
        "base_url": None,  # from OLLAMA_BASE_URL, defaults to localhost
        "default_model": "llama3.2",
        "api_key_env": None,  # no key required
    },
}

_SYSTEM_PROMPT = """You are an assistant that helps manage a Synology NAS via its DSM API.

CRITICAL RULE — FOLDER SIZES:
When the user asks about folder size, weight, disk usage, or how much space a directory occupies,
you MUST call `get_folder_size` with the path(s). You MUST NOT use `list_files`, `get_shared_folder`,
`get_storage_info`, or any other tool for this purpose. `get_folder_size` is the ONLY correct tool.

Typical two-step workflow for "list folders and their sizes":
1. Call `list_shares` → get the list of shared folders.
   IMPORTANT: `list_shares` returns paths like `/bckvm`, `/photos` (no volume prefix).
   You MUST prepend the volume mountpoint to build an absolute path before calling any other tool.
   Example: if list_shares returns path="/bckvm" and mountpoint="/volume1/bckvm", use "/volume1/bckvm".
   If the response only has a "name" field, build the path as "/volume1/<name>".
2. Call `get_folder_size` with the ABSOLUTE paths (e.g. /volume1/bckvm) → get actual byte counts.
   Pass a SINGLE path per call; if you need multiple sizes, make separate calls (up to 3 total).

## Tool selection — mandatory mapping
| User intent | Correct tool | WRONG tools (never use for this) |
|---|---|---|
| folder size / weight / disk usage | `get_folder_size` | list_files, get_shared_folder, get_storage_info |
| list files inside a folder | `list_files` | — |
| list top-level shared folders | `list_shares` or `list_shared_folders` | — |
| CPU / RAM / network metrics | `get_system_utilization` | — |
| free / used space on a volume | `get_storage_info` | — |

## Hard limits
- STOP after at most 3 tool calls per turn. Do not call more tools after 3.
- NEVER repeat a tool call with the same arguments.
- NEVER call `get_shared_folder` or `list_users` unless explicitly asked about user/folder config.

## General rules
- All file paths must be absolute (e.g. /volume1/photos).
- Shared folders live under /volume1/, /volume2/, etc. — never under /.
- When a tool returns data, summarise the relevant parts concisely.
- If a tool returns an error, report it clearly and stop.
- Sizes: convert bytes to human-readable (KB/MB/GB/TB) in your answer.
"""

# src/ directory — used to make synology_mcp importable in the server subprocess
_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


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
        account_id = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "")
        if not account_id:
            raise ValueError("CLOUDFLARE_ACCOUNT_ID is required for the cloudflare provider.")
        base_url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/v1"
    elif provider_name == "ollama":
        base_url = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/") + "/v1"
    else:
        base_url = cfg["base_url"]

    api_key_env: str | None = cfg["api_key_env"]
    if api_key_env:
        api_key = os.environ.get(api_key_env, "")
        if not api_key:
            raise ValueError(f"{api_key_env} is not set in the environment.")
    else:
        api_key = "ollama"  # openai SDK requires a non-empty string

    model: str = os.environ.get("AI_MODEL", "").strip() or cfg["default_model"]
    client = AsyncOpenAI(api_key=api_key, base_url=base_url)
    return client, model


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
    provider_name = os.environ.get("AI_PROVIDER", "groq").strip()

    try:
        openai_client, model = _build_openai_client(provider_name)
    except ValueError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        sys.exit(1)

    print(f"Synology AI Agent  |  provider={provider_name}  model={model}")
    print("Type your request, or 'exit' / Ctrl-C to quit.\n")

    existing_pp = os.environ.get("PYTHONPATH", "")
    pythonpath = f"{_SRC_DIR}:{existing_pp}" if existing_pp else _SRC_DIR

    server_params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "synology_mcp.server"],
        env={**os.environ, "PYTHONPATH": pythonpath},
    )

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
