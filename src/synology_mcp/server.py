"""Entry point for the Synology MCP server."""

from __future__ import annotations

import asyncio
import logging
import os
import sys

from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP

from synology_mcp.client import SynologyClient
from synology_mcp.tools import downloadstation, filestation, system

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger("synology_mcp")

mcp = FastMCP(
    "Synology NAS",
    instructions=(
        "You are connected to a Synology NAS. "
        "You can browse and manage files (File Station), "
        "manage downloads (Download Station), "
        "and inspect system health (DSM). "
        "All file paths are absolute NAS paths such as /volume1/folder."
    ),
)


def _build_client() -> SynologyClient:
    missing = [v for v in ("SYNOLOGY_HOST", "SYNOLOGY_USER", "SYNOLOGY_PASSWORD") if not os.environ.get(v)]
    if missing:
        logger.error("Missing required environment variables: %s", ", ".join(missing))
        logger.error("Copy .env.example to .env and fill in your credentials.")
        sys.exit(1)
    return SynologyClient.from_env()


def main() -> None:
    client = _build_client()

    filestation.register(mcp, client)
    downloadstation.register(mcp, client)
    system.register(mcp, client)

    logger.info("Synology MCP server starting (host=%s)", os.environ.get("SYNOLOGY_HOST"))

    async def _run() -> None:
        try:
            await mcp.run_async()
        finally:
            await client.close()

    asyncio.run(_run())


if __name__ == "__main__":
    main()
