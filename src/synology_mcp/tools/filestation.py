"""File Station tools – browse, manage, and transfer files on the NAS."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mcp.server.fastmcp import FastMCP

    from synology_mcp.client import SynologyClient


def register(mcp: FastMCP, client: SynologyClient) -> None:
    """Register all File Station tools with the MCP server."""

    @mcp.tool()
    async def list_files(
        folder_path: str,
        offset: int = 0,
        limit: int = 100,
        sort_by: str = "name",
        sort_direction: str = "asc",
        pattern: str = "",
    ) -> str:
        """List files and folders inside a directory on the NAS.

        Args:
            folder_path: Absolute path on the NAS, e.g. /volume1/photos
            offset: Starting index for pagination.
            limit: Maximum number of items to return (max 1000).
            sort_by: Field to sort by: name | size | user | group | mtime | atime | ctime | posix.
            sort_direction: asc or desc.
            pattern: Glob filter, e.g. *.jpg (empty = all).
        """
        params: dict = {
            "folder_path": folder_path,
            "offset": offset,
            "limit": min(limit, 1000),
            "sort_by": sort_by,
            "sort_direction": sort_direction,
            "additional": "real_path,size,owner,time,perm,type",
        }
        if pattern:
            params["pattern"] = pattern

        data = await client.request("SYNO.FileStation.List", "list", 2, **params)
        return json.dumps(data, indent=2)

    @mcp.tool()
    async def get_file_info(paths: list[str]) -> str:
        """Retrieve detailed metadata for one or more files/folders.

        Args:
            paths: List of absolute NAS paths, e.g. ["/volume1/docs/report.pdf"].
        """
        data = await client.request(
            "SYNO.FileStation.Info",
            "getinfo",
            2,
            path=",".join(paths),
            additional="real_path,size,owner,time,perm,type",
        )
        return json.dumps(data, indent=2)

    @mcp.tool()
    async def list_shares() -> str:
        """List all accessible shared folders on the NAS."""
        data = await client.request(
            "SYNO.FileStation.List",
            "list_share",
            2,
            additional="real_path,owner,time,perm",
        )
        return json.dumps(data, indent=2)

    @mcp.tool()
    async def create_folder(folder_path: str, name: str) -> str:
        """Create a new folder inside an existing directory.

        Args:
            folder_path: Parent directory, e.g. /volume1/photos.
            name: Name of the new folder.
        """
        data = await client.request(
            "SYNO.FileStation.CreateFolder",
            "create",
            2,
            folder_path=folder_path,
            name=name,
            force_parent=False,
        )
        return json.dumps(data, indent=2)

    @mcp.tool()
    async def rename_file(path: str, name: str) -> str:
        """Rename a file or folder.

        Args:
            path: Absolute path of the item to rename.
            name: New name (not a full path, just the filename).
        """
        data = await client.request(
            "SYNO.FileStation.Rename",
            "rename",
            2,
            path=path,
            name=name,
            additional="real_path,owner,time",
        )
        return json.dumps(data, indent=2)

    @mcp.tool()
    async def move_copy_files(
        paths: list[str],
        dest_folder_path: str,
        overwrite: bool = False,
        remove_src: bool = True,
    ) -> str:
        """Move or copy files/folders to a destination directory.

        This is an asynchronous NAS operation. The tool returns a task ID that
        you can poll with check_copy_move_status.

        Args:
            paths: List of absolute source paths.
            dest_folder_path: Absolute destination directory path.
            overwrite: Overwrite existing files at the destination.
            remove_src: True = move, False = copy.
        """
        data = await client.request(
            "SYNO.FileStation.CopyMove",
            "start",
            3,
            path=",".join(paths),
            dest_folder_path=dest_folder_path,
            overwrite=str(overwrite).lower(),
            remove_src=str(remove_src).lower(),
        )
        return json.dumps(data, indent=2)

    @mcp.tool()
    async def check_copy_move_status(task_id: str) -> str:
        """Poll the status of a move/copy operation started by move_copy_files.

        Args:
            task_id: Task ID returned by move_copy_files.
        """
        data = await client.request(
            "SYNO.FileStation.CopyMove",
            "status",
            3,
            taskid=task_id,
        )
        return json.dumps(data, indent=2)

    @mcp.tool()
    async def delete_files(paths: list[str], recursive: bool = True) -> str:
        """Delete files or folders. Starts an async task; returns a task ID.

        Args:
            paths: List of absolute NAS paths to delete.
            recursive: Delete folder contents recursively.
        """
        data = await client.request(
            "SYNO.FileStation.Delete",
            "start",
            2,
            path=",".join(paths),
            recursive=str(recursive).lower(),
        )
        return json.dumps(data, indent=2)

    @mcp.tool()
    async def check_delete_status(task_id: str) -> str:
        """Poll the status of a delete operation started by delete_files.

        Args:
            task_id: Task ID returned by delete_files.
        """
        data = await client.request(
            "SYNO.FileStation.Delete",
            "status",
            2,
            taskid=task_id,
        )
        return json.dumps(data, indent=2)

    @mcp.tool()
    async def search_files(
        folder_path: str,
        pattern: str,
        recursive: bool = True,
        offset: int = 0,
        limit: int = 100,
    ) -> str:
        """Search for files by name pattern within a directory.

        This starts a search task and returns the task ID. Use
        get_search_results to retrieve matches.

        Args:
            folder_path: Root directory for the search.
            pattern: Glob or keyword pattern, e.g. *.mp4 or report.
            recursive: Search subdirectories.
            offset: Pagination offset.
            limit: Maximum results to return.
        """
        start = await client.request(
            "SYNO.FileStation.Search",
            "start",
            2,
            folder_path=folder_path,
            pattern=pattern,
            recursive=str(recursive).lower(),
        )
        task_id = start.get("taskid", "")

        results = await client.request(
            "SYNO.FileStation.Search",
            "list",
            2,
            taskid=task_id,
            offset=offset,
            limit=min(limit, 1000),
            additional="real_path,size,owner,time,type",
        )
        return json.dumps({"taskid": task_id, **results}, indent=2)

    @mcp.tool()
    async def get_download_link(path: str) -> str:
        """Generate a temporary download link for a file.

        Args:
            path: Absolute NAS path of the file to download.
        """
        data = await client.request(
            "SYNO.FileStation.Download",
            "download",
            2,
            path=path,
            mode="open",
        )
        return json.dumps({"url": f"{client.base_url}/webapi/entry.cgi?{data}"}, indent=2)
