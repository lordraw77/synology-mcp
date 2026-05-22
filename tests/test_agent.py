#!/usr/bin/env python3
"""
Smoke-test agent for synology-mcp.

Starts the MCP server as a child process, connects to it over stdio using the
MCP client SDK, and exercises every registered tool.  Results are printed with
coloured pass/fail indicators and a final summary.

Usage
-----
    # Basic run – reads credentials from .env
    python tests/test_agent.py

    # Pass credentials inline
    python tests/test_agent.py --host 192.168.1.100 --user admin --password secret

    # List tools without calling them
    python tests/test_agent.py --dry-run

    # Run only a single tool
    python tests/test_agent.py --tool list_files --arg folder_path=/volume1

    # Adjust the root folder used by File Station tests
    python tests/test_agent.py --root /volume1/test
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from dataclasses import dataclass, field
from typing import Any

from dotenv import load_dotenv
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

load_dotenv()

# ---------------------------------------------------------------------------
# Terminal colours (work on any ANSI-capable terminal; stripped on Windows
# when the console does not support VT sequences)
# ---------------------------------------------------------------------------

_USE_COLOR = sys.stdout.isatty() or os.environ.get("FORCE_COLOR")


def _c(code: str, text: str) -> str:
    return f"\033[{code}m{text}\033[0m" if _USE_COLOR else text


def green(t: str) -> str:
    return _c("32", t)


def red(t: str) -> str:
    return _c("31", t)


def yellow(t: str) -> str:
    return _c("33", t)


def bold(t: str) -> str:
    return _c("1", t)


def dim(t: str) -> str:
    return _c("2", t)


# ---------------------------------------------------------------------------
# Test-case definitions
# ---------------------------------------------------------------------------

@dataclass
class ToolTest:
    tool: str
    args: dict[str, Any] = field(default_factory=dict)
    description: str = ""
    expect_keys: list[str] = field(default_factory=list)
    skip_reason: str = ""


def build_test_cases(root: str, download_uri: str) -> list[ToolTest]:
    """Return the full list of tool tests, parametrised by the given root path."""
    return [
        # ── System ─────────────────────────────────────────────────────────
        ToolTest(
            tool="get_system_info",
            description="DSM model/version/uptime",
            expect_keys=["model", "dsm_version"],
        ),
        ToolTest(
            tool="get_system_utilization",
            description="CPU / memory / network usage",
            expect_keys=["cpu", "memory"],
        ),
        ToolTest(
            tool="list_volumes",
            description="Storage volumes",
        ),
        ToolTest(
            tool="list_disks",
            description="Physical disks with S.M.A.R.T. status",
        ),
        ToolTest(
            tool="list_installed_packages",
            description="Installed DSM packages",
        ),
        # ── File Station ───────────────────────────────────────────────────
        ToolTest(
            tool="list_shares",
            description="All shared folders",
        ),
        ToolTest(
            tool="list_files",
            args={"folder_path": root, "limit": 20},
            description=f"Files inside {root}",
        ),
        ToolTest(
            tool="get_file_info",
            args={"paths": [root]},
            description=f"Metadata for {root}",
        ),
        ToolTest(
            tool="create_folder",
            args={"folder_path": root, "name": "_mcp_test_folder"},
            description=f"Create {root}/_mcp_test_folder",
        ),
        ToolTest(
            tool="rename_file",
            args={"path": f"{root}/_mcp_test_folder", "name": "_mcp_test_folder_renamed"},
            description="Rename the test folder",
        ),
        ToolTest(
            tool="search_files",
            args={"folder_path": root, "pattern": "_mcp_test*", "limit": 10},
            description="Search for the renamed test folder",
        ),
        ToolTest(
            tool="delete_files",
            args={"paths": [f"{root}/_mcp_test_folder_renamed"]},
            description="Delete the test folder (async – returns task ID)",
        ),
        # ── Download Station ───────────────────────────────────────────────
        ToolTest(
            tool="get_download_station_info",
            description="Download Station version and config",
        ),
        ToolTest(
            tool="list_download_tasks",
            args={"limit": 10},
            description="Current download queue",
        ),
        ToolTest(
            tool="create_download_task",
            args={"uri": download_uri},
            description=f"Add download: {download_uri[:60]}",
        ),
        ToolTest(
            tool="list_download_tasks",
            args={"limit": 5},
            description="Queue after adding task (verify task appeared)",
        ),
    ]


# ---------------------------------------------------------------------------
# Agent
# ---------------------------------------------------------------------------

@dataclass
class TestResult:
    tool: str
    description: str
    passed: bool
    elapsed_ms: float
    output: str
    error: str = ""


async def run_tests(
    session: ClientSession,
    tests: list[ToolTest],
    single_tool: str | None,
    extra_args: dict[str, Any],
) -> list[TestResult]:
    results: list[TestResult] = []

    for tc in tests:
        if single_tool and tc.tool != single_tool:
            continue
        if tc.skip_reason:
            print(f"  {yellow('SKIP')} {tc.tool:<35} {dim(tc.skip_reason)}")
            continue

        args = {**tc.args, **extra_args} if single_tool else tc.tool_args_merged(extra_args)
        label = f"{tc.tool:<35} {dim(tc.description)}"
        print(f"  {dim('…')}    {label}", end="", flush=True)

        t0 = time.perf_counter()
        error = ""
        raw = ""
        passed = False

        try:
            resp = await session.call_tool(tc.tool, tc.args if not single_tool else {**tc.args, **extra_args})
            elapsed = (time.perf_counter() - t0) * 1000

            raw = resp.content[0].text if resp.content else ""

            if resp.isError:
                error = raw
            else:
                if tc.expect_keys:
                    try:
                        parsed = json.loads(raw)
                        missing = [k for k in tc.expect_keys if k not in parsed]
                        if missing:
                            error = f"Missing keys in response: {missing}"
                        else:
                            passed = True
                    except json.JSONDecodeError:
                        error = "Response is not valid JSON"
                else:
                    passed = True

        except Exception as exc:
            elapsed = (time.perf_counter() - t0) * 1000
            error = str(exc)

        tag = green("PASS") if passed else red("FAIL")
        timing = dim(f"{elapsed:.0f} ms")
        # Overwrite the progress line
        print(f"\r  {tag} {label} {timing}")

        if error:
            for line in error.splitlines()[:5]:
                print(f"       {red('›')} {line}")

        results.append(TestResult(tc.tool, tc.description, passed, elapsed, raw, error))

    return results


def _merge_tool_args(tc: ToolTest, extra: dict[str, Any]) -> dict[str, Any]:
    return {**tc.args, **extra}


# Monkey-patch so the function is reachable via tc.tool_args_merged
ToolTest.tool_args_merged = _merge_tool_args  # type: ignore[attr-defined]


def print_summary(results: list[TestResult]) -> None:
    passed = sum(1 for r in results if r.passed)
    failed = sum(1 for r in results if not r.passed)
    total = len(results)
    avg = sum(r.elapsed_ms for r in results) / total if total else 0

    print()
    print(bold("━" * 60))
    print(bold(f"  Results: {green(str(passed))} passed  {red(str(failed)) if failed else dim('0')} failed  {total} total"))
    print(bold(f"  Avg latency: {avg:.0f} ms"))
    print(bold("━" * 60))

    if failed:
        print()
        print(bold(red("Failed tests:")))
        for r in results:
            if not r.passed:
                print(f"  • {r.tool}: {r.error}")


async def main(args: argparse.Namespace) -> int:
    env = {
        "SYNOLOGY_HOST": args.host,
        "SYNOLOGY_PORT": str(args.port),
        "SYNOLOGY_USER": args.user,
        "SYNOLOGY_PASSWORD": args.password,
        "SYNOLOGY_SECURE": "true" if args.secure else "false",
        "SYNOLOGY_VERIFY_SSL": "true" if args.verify_ssl else "false",
        # Propagate PATH so the subprocess can find synology-mcp
        "PATH": os.environ.get("PATH", ""),
    }

    server_params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "synology_mcp.server"],
        env=env,
    )

    print(bold(f"\n  Synology MCP test agent"))
    print(dim(f"  NAS: {args.host}:{args.port}  user: {args.user}"))
    print()

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            tool_list = await session.list_tools()
            tool_names = [t.name for t in tool_list.tools]

            print(bold(f"  Registered tools ({len(tool_names)}):"))
            for name in tool_names:
                print(f"    {dim('•')} {name}")
            print()

            if args.dry_run:
                print(yellow("  --dry-run: skipping all calls."))
                return 0

            # Build extra args from --arg key=value pairs
            extra: dict[str, Any] = {}
            for pair in args.arg or []:
                k, _, v = pair.partition("=")
                extra[k.strip()] = v.strip()

            tests = build_test_cases(args.root, args.download_uri)

            print(bold("  Running tests…"))
            print()
            results = await run_tests(session, tests, args.tool, extra)
            print_summary(results)

            return 0 if all(r.passed for r in results) else 1


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Smoke-test agent for synology-mcp",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    p.add_argument("--host", default=os.environ.get("SYNOLOGY_HOST", ""), help="NAS hostname or IP")
    p.add_argument("--port", type=int, default=int(os.environ.get("SYNOLOGY_PORT", "5000")), help="DSM port")
    p.add_argument("--user", default=os.environ.get("SYNOLOGY_USER", ""), help="DSM username")
    p.add_argument("--password", default=os.environ.get("SYNOLOGY_PASSWORD", ""), help="DSM password")
    p.add_argument("--secure", action="store_true", default=os.environ.get("SYNOLOGY_SECURE", "false") == "true", help="Use HTTPS")
    p.add_argument("--verify-ssl", action="store_true", default=False, help="Verify TLS certificate")
    p.add_argument("--root", default="/volume1", help="NAS path used as root for File Station tests")
    p.add_argument(
        "--download-uri",
        default="https://releases.ubuntu.com/22.04/ubuntu-22.04.4-live-server-amd64.iso.torrent",
        help="URI passed to create_download_task",
    )
    p.add_argument("--dry-run", action="store_true", help="List tools without calling them")
    p.add_argument("--tool", help="Run only this specific tool")
    p.add_argument("--arg", action="append", metavar="KEY=VALUE", help="Extra argument for --tool (repeatable)")
    return p.parse_args()


if __name__ == "__main__":
    ns = parse_args()
    if not ns.host or not ns.user or not ns.password:
        print(red("Error: --host, --user, and --password are required (or set in .env)."))
        sys.exit(1)
    sys.exit(asyncio.run(main(ns)))
