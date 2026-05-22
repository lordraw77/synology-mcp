#!/usr/bin/env python3
"""
Conversational AI agent that controls a Synology NAS through natural language.

Starts the synology-mcp server as a subprocess, connects via MCP stdio,
converts every registered tool to Anthropic format, and drives Claude in a
streaming agentic loop — Claude can call multiple tools per turn.

Usage
-----
    python agent.py
    python agent.py --model claude-sonnet-4-6
    python agent.py --nas 192.168.1.100 --user admin --password secret
    python agent.py --no-thinking          # disable adaptive thinking

Special commands (type at the prompt)
--------------------------------------
    /help     Show this help
    /tools    List all NAS tools
    /usage    Show token / cache stats for this session
    /clear    Reset conversation history
    /exit     Quit
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from typing import Any

import anthropic
from dotenv import load_dotenv
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.types import Tool as MCPTool

load_dotenv()

# ── ANSI colours ──────────────────────────────────────────────────────────────

_TTY = sys.stdout.isatty() or os.environ.get("FORCE_COLOR")


def _c(code: str, t: str) -> str:
    return f"\033[{code}m{t}\033[0m" if _TTY else t


def bold(t: str)   -> str: return _c("1",  t)
def dim(t: str)    -> str: return _c("2",  t)
def cyan(t: str)   -> str: return _c("36", t)
def green(t: str)  -> str: return _c("32", t)
def yellow(t: str) -> str: return _c("33", t)
def red(t: str)    -> str: return _c("31", t)
def blue(t: str)   -> str: return _c("34", t)

# ── MCP → Anthropic tool schema conversion ────────────────────────────────────

def mcp_to_anthropic_tool(tool: MCPTool) -> dict[str, Any]:
    """Convert an MCP Tool object to the Anthropic tool-definition dict."""
    return {
        "name": tool.name,
        "description": tool.description or "",
        "input_schema": tool.inputSchema,
    }


async def call_mcp_tool(session: ClientSession, name: str, args: dict[str, Any]) -> tuple[str, bool]:
    """Call an MCP tool and return (text_result, is_error)."""
    result = await session.call_tool(name, args)
    if result.isError:
        text = "\n".join(
            block.text for block in (result.content or []) if hasattr(block, "text")
        ) or "Tool returned an error."
        return text, True
    text = "\n".join(
        block.text for block in (result.content or []) if hasattr(block, "text")
    ) or ""
    return text, False

# ── System prompt ─────────────────────────────────────────────────────────────

SYSTEM_PROMPT = """\
You are an intelligent assistant for managing a Synology NAS.
You have access to three groups of tools:

**File Station** — browse, create, rename, move, copy, delete, and search files.
All NAS paths are absolute, e.g. /volume1/photos.  Async operations (move, copy,
delete) return a task ID; always poll their status until the task finishes.

**Download Station** — manage HTTP, FTP, BitTorrent, and magnet downloads.
After adding a task confirm it appeared with list_download_tasks.

**DSM / System** — inspect hardware health, storage volumes, disks, and packages.

Guidelines:
- Before any destructive action (delete, overwrite) clearly state what you are
  about to do and ask for confirmation unless the user already gave it.
- Present file listings as concise tables; omit raw JSON unless explicitly asked.
- Format sizes in human-readable units (GB, MB, KB).
- When an operation is async, poll its status and report the final outcome.
- If a tool call fails, report the error clearly and suggest a fix.
"""

# ── Token-usage accumulator ───────────────────────────────────────────────────

class UsageTracker:
    def __init__(self) -> None:
        self.input = self.output = self.cache_write = self.cache_read = self.turns = 0

    def record(self, usage: Any) -> None:
        self.input       += getattr(usage, "input_tokens",               0) or 0
        self.output      += getattr(usage, "output_tokens",              0) or 0
        self.cache_write += getattr(usage, "cache_creation_input_tokens", 0) or 0
        self.cache_read  += getattr(usage, "cache_read_input_tokens",     0) or 0

    def summary(self) -> str:
        total_in = self.input + self.cache_write + self.cache_read
        return "\n".join([
            bold("Token usage this session"),
            f"  Turns          : {self.turns}",
            f"  Input (billed) : {self.input:,}",
            f"  Cache writes   : {self.cache_write:,}",
            f"  Cache reads    : {self.cache_read:,}  {dim('(~90% discount)')}",
            f"  Output         : {self.output:,}",
            f"  Total input    : {total_in:,}",
        ])

# ── Agentic turn (streaming + tool loop) ─────────────────────────────────────

async def run_turn(
    ai: anthropic.AsyncAnthropic,
    session: ClientSession,
    messages: list[dict],
    anthropic_tools: list[dict],
    tracker: UsageTracker,
    *,
    model: str,
    use_thinking: bool,
) -> None:
    """
    Stream Claude's response, execute tool calls via the MCP session, and loop
    until stop_reason == 'end_turn'.  Mutates `messages` in place.
    """
    thinking_param: dict[str, str] = (
        {"type": "adaptive"} if use_thinking else {"type": "disabled"}
    )

    while True:
        t0 = time.perf_counter()

        # ── Stream response ───────────────────────────────────────────────────
        async with ai.messages.stream(
            model=model,
            max_tokens=4096,
            thinking=thinking_param,
            system=[
                {
                    "type": "text",
                    "text": SYSTEM_PROMPT,
                    # Cache system prompt — static for the entire session
                    "cache_control": {"type": "ephemeral"},
                }
            ],
            tools=anthropic_tools,
            messages=messages,
        ) as stream:
            in_thinking = False
            async for event in stream:
                if event.type == "content_block_start":
                    if event.content_block.type == "thinking":
                        in_thinking = True
                        print(dim("  [thinking…]"), flush=True)
                    else:
                        in_thinking = False
                elif event.type == "content_block_delta":
                    if not in_thinking and event.delta.type == "text_delta":
                        print(event.delta.text, end="", flush=True)
                elif event.type == "content_block_stop":
                    in_thinking = False

            response = await stream.get_final_message()

        elapsed = time.perf_counter() - t0
        tracker.record(response.usage)
        tracker.turns += 1

        # Append assistant turn to conversation history
        messages.append({"role": "assistant", "content": response.content})

        if response.stop_reason == "end_turn":
            print(f"\n{dim(f'({elapsed:.1f}s)')}", flush=True)
            return

        # ── Execute tool calls ────────────────────────────────────────────────
        tool_use_blocks = [b for b in response.content if b.type == "tool_use"]
        if not tool_use_blocks:
            print(f"\n{dim(f'({elapsed:.1f}s)')}", flush=True)
            return

        print()  # newline after streamed text (may be empty on pure tool turns)
        tool_results = []
        for block in tool_use_blocks:
            args_preview = json.dumps(block.input, ensure_ascii=False)
            if len(args_preview) > 120:
                args_preview = args_preview[:117] + "…"
            print(f"  {cyan('⚙')} {bold(block.name)}  {dim(args_preview)}")

            result_text, is_error = await call_mcp_tool(session, block.name, block.input)

            if is_error:
                print(f"    {red('✗')} {result_text[:200]}")
            else:
                preview = result_text[:200].replace("\n", " ")
                print(f"    {green('✓')} {dim(preview)}")

            tool_results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": result_text,
                    "is_error": is_error,
                }
            )

        messages.append({"role": "user", "content": tool_results})
        # ↺ Claude will see the results and may call more tools or respond

# ── REPL ──────────────────────────────────────────────────────────────────────

async def repl(
    session: ClientSession,
    ai: anthropic.AsyncAnthropic,
    *,
    model: str,
    use_thinking: bool,
) -> None:
    tool_list = await session.list_tools()
    mcp_tools = tool_list.tools
    anthropic_tools = [mcp_to_anthropic_tool(t) for t in mcp_tools]

    print(bold(f"\n  Synology NAS agent  🖥"))
    print(dim(f"  Model   : {model}"))
    print(dim(f"  Tools   : {len(mcp_tools)} loaded"))
    print(dim(f"  Thinking: {'adaptive' if use_thinking else 'off'}"))
    print(dim("  Type /help for commands, /exit to quit.\n"))

    messages: list[dict] = []
    tracker = UsageTracker()

    def print_help() -> None:
        print(f"""
  {bold('Commands')}
  {cyan('/tools')}    List all available NAS tools
  {cyan('/usage')}    Show session token usage
  {cyan('/clear')}    Reset conversation history
  {cyan('/exit')}     Quit
""")

    def print_tools() -> None:
        print(f"\n  {bold(f'Available tools  ({len(mcp_tools)})')}")
        for t in mcp_tools:
            desc = (t.description or "")[:78]
            print(f"  {cyan('•')} {bold(t.name):<42} {dim(desc)}")
        print()

    # Enable readline for history + arrow keys when available
    try:
        import readline  # noqa: F401
    except ImportError:
        pass

    while True:
        try:
            user_input = input(f"{green('you')} » ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break

        if not user_input:
            continue

        if user_input.startswith("/"):
            cmd = user_input.lower()
            if cmd in ("/exit", "/quit"):
                break
            elif cmd == "/help":
                print_help()
            elif cmd == "/tools":
                print_tools()
            elif cmd == "/usage":
                print(f"\n{tracker.summary()}\n")
            elif cmd == "/clear":
                messages.clear()
                print(dim("  Conversation cleared.\n"))
            else:
                print(red(f"  Unknown command: {user_input}"))
            continue

        messages.append({"role": "user", "content": user_input})
        print(f"\n{blue('nas')}  ", end="", flush=True)

        try:
            await run_turn(
                ai, session, messages, anthropic_tools, tracker,
                model=model, use_thinking=use_thinking,
            )
        except anthropic.APIError as exc:
            print(f"\n{red('API error:')} {exc}")
            messages.pop()  # keep history consistent
        except Exception as exc:
            print(f"\n{red('Error:')} {exc}")
            messages.pop()

        print()

    print(dim("\nGoodbye.\n"))

# ── Entry point ───────────────────────────────────────────────────────────────

async def main(args: argparse.Namespace) -> None:
    env = {
        "SYNOLOGY_HOST":       args.nas,
        "SYNOLOGY_PORT":       str(args.port),
        "SYNOLOGY_USER":       args.user,
        "SYNOLOGY_PASSWORD":   args.password,
        "SYNOLOGY_SECURE":     "true" if args.secure else "false",
        "SYNOLOGY_VERIFY_SSL": "false",
        "PATH":                os.environ.get("PATH", ""),
    }

    server_params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "synology_mcp.server"],
        env=env,
    )

    ai = anthropic.AsyncAnthropic()

    print(dim(f"\n  Starting NAS server ({args.nas}:{args.port}) …"))
    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            await repl(session, ai, model=args.model, use_thinking=not args.no_thinking)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="AI agent for Synology NAS — powered by Claude",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    p.add_argument("--nas",      default=os.environ.get("SYNOLOGY_HOST", ""),              help="NAS hostname or IP")
    p.add_argument("--port",     type=int, default=int(os.environ.get("SYNOLOGY_PORT","5000")), help="DSM port")
    p.add_argument("--user",     default=os.environ.get("SYNOLOGY_USER", ""),              help="DSM username")
    p.add_argument("--password", default=os.environ.get("SYNOLOGY_PASSWORD", ""),          help="DSM password")
    p.add_argument("--secure",   action="store_true", default=False,                       help="Use HTTPS")
    p.add_argument("--model",    default="claude-opus-4-7",                                help="Claude model ID")
    p.add_argument("--no-thinking", action="store_true", default=False,                   help="Disable adaptive thinking")
    return p.parse_args()


if __name__ == "__main__":
    ns = parse_args()
    missing = [k for k, v in [("--nas", ns.nas), ("--user", ns.user), ("--password", ns.password)] if not v]
    if missing:
        print(red(f"Error: {', '.join(missing)} required (or set in .env)."))
        sys.exit(1)
    asyncio.run(main(ns))
