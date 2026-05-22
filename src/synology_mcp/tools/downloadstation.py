"""Download Station tools – manage HTTP, FTP, BitTorrent, and magnet downloads."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mcp.server.fastmcp import FastMCP

    from synology_mcp.client import SynologyClient

# Map numeric status codes to human-readable strings
_TASK_STATUS = {
    "waiting": "waiting",
    "downloading": "downloading",
    "paused": "paused",
    "finishing": "finishing",
    "finished": "finished",
    "hash_checking": "hash checking",
    "seeding": "seeding",
    "filehosting_waiting": "file-hosting waiting",
    "extracting": "extracting",
    "error": "error",
}


def register(mcp: FastMCP, client: SynologyClient) -> None:
    """Register all Download Station tools with the MCP server."""

    @mcp.tool()
    async def list_download_tasks(
        offset: int = 0,
        limit: int = 100,
    ) -> str:
        """List all Download Station tasks with their current status and progress.

        Args:
            offset: Pagination offset.
            limit: Maximum number of tasks to return (max 200).
        """
        data = await client.request(
            "SYNO.DownloadStation.Task",
            "list",
            3,
            offset=offset,
            limit=min(limit, 200),
            additional="detail,transfer,file,tracker,peer",
        )

        tasks = data.get("tasks", [])
        enriched = []
        for task in tasks:
            transfer = task.get("additional", {}).get("transfer", {})
            detail = task.get("additional", {}).get("detail", {})
            size = task.get("size", 0)
            downloaded = transfer.get("size_downloaded", 0)
            progress = round(downloaded / size * 100, 1) if size else 0
            enriched.append(
                {
                    "id": task.get("id"),
                    "title": task.get("title"),
                    "type": task.get("type"),
                    "status": _TASK_STATUS.get(task.get("status", ""), task.get("status")),
                    "size_bytes": size,
                    "downloaded_bytes": downloaded,
                    "progress_pct": progress,
                    "speed_down": transfer.get("speed_download", 0),
                    "speed_up": transfer.get("speed_upload", 0),
                    "destination": detail.get("destination", ""),
                    "created_time": detail.get("create_time", 0),
                }
            )

        return json.dumps({"total": data.get("total", 0), "tasks": enriched}, indent=2)

    @mcp.tool()
    async def create_download_task(
        uri: str,
        destination: str = "",
        username: str = "",
        password: str = "",
    ) -> str:
        """Add a new download task to Download Station.

        Supports HTTP, HTTPS, FTP, FTPS, magnet links, and .torrent file URLs.

        Args:
            uri: URL to download (HTTP/FTP/magnet link).
            destination: Shared folder path on the NAS (e.g. downloads). Defaults to
                the station's default download folder.
            username: Optional credential for password-protected URLs.
            password: Optional credential for password-protected URLs.
        """
        params: dict = {"uri": uri}
        if destination:
            params["destination"] = destination
        if username:
            params["username"] = username
        if password:
            params["password"] = password

        data = await client.request("SYNO.DownloadStation.Task", "create", 3, **params)
        return json.dumps({"success": True, "data": data}, indent=2)

    @mcp.tool()
    async def get_download_task_info(ids: list[str]) -> str:
        """Get detailed information about specific download tasks.

        Args:
            ids: List of task IDs returned by list_download_tasks.
        """
        data = await client.request(
            "SYNO.DownloadStation.Task",
            "getinfo",
            3,
            id=",".join(ids),
            additional="detail,transfer,file,tracker,peer",
        )
        return json.dumps(data, indent=2)

    @mcp.tool()
    async def pause_download_tasks(ids: list[str]) -> str:
        """Pause one or more active download tasks.

        Args:
            ids: List of task IDs to pause.
        """
        data = await client.request(
            "SYNO.DownloadStation.Task",
            "pause",
            3,
            id=",".join(ids),
        )
        return json.dumps(data, indent=2)

    @mcp.tool()
    async def resume_download_tasks(ids: list[str]) -> str:
        """Resume one or more paused download tasks.

        Args:
            ids: List of task IDs to resume.
        """
        data = await client.request(
            "SYNO.DownloadStation.Task",
            "resume",
            3,
            id=",".join(ids),
        )
        return json.dumps(data, indent=2)

    @mcp.tool()
    async def delete_download_tasks(ids: list[str], force: bool = False) -> str:
        """Delete download tasks from Download Station.

        Args:
            ids: List of task IDs to delete.
            force: Delete the task even if it is currently downloading.
        """
        data = await client.request(
            "SYNO.DownloadStation.Task",
            "delete",
            3,
            id=",".join(ids),
            force_complete=str(force).lower(),
        )
        return json.dumps(data, indent=2)

    @mcp.tool()
    async def get_download_station_info() -> str:
        """Retrieve Download Station version and configuration (default destination, etc.)."""
        data = await client.request("SYNO.DownloadStation.Info", "getinfo", 3)
        config = await client.request("SYNO.DownloadStation.Info", "getconfig", 3)
        return json.dumps({"info": data, "config": config}, indent=2)
