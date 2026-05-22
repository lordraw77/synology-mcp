"""DSM / System tools – NAS info, hardware utilization, and volume status."""

from __future__ import annotations

import json
from datetime import timedelta
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mcp.server.fastmcp import FastMCP

    from synology_mcp.client import SynologyClient


def _fmt_bytes(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024:
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} PB"


def _fmt_uptime(seconds: int) -> str:
    td = timedelta(seconds=seconds)
    days = td.days
    hours, remainder = divmod(td.seconds, 3600)
    minutes = remainder // 60
    return f"{days}d {hours}h {minutes}m"


def register(mcp: FastMCP, client: SynologyClient) -> None:
    """Register all DSM / System tools with the MCP server."""

    @mcp.tool()
    async def get_system_info() -> str:
        """Return NAS model, hostname, DSM version, serial number, and uptime."""
        data = await client.request("SYNO.DSM.Info", "getinfo", 2)

        uptime_raw = data.get("uptime", 0)
        result = {
            "model": data.get("model", ""),
            "hostname": data.get("hostname", ""),
            "serial": data.get("serial", ""),
            "dsm_version": f"{data.get('version', '')} build {data.get('buildnumber', '')}",
            "uptime": _fmt_uptime(uptime_raw),
            "uptime_seconds": uptime_raw,
            "ram_size_mb": data.get("ram_size", 0),
            "temperature_c": data.get("temperature", None),
            "temperature_warning": data.get("temperature_warning", False),
            "support_esata": data.get("support_esata", False),
            "support_usb": data.get("usb_copy_enabled", False),
        }
        return json.dumps(result, indent=2)

    @mcp.tool()
    async def get_system_utilization() -> str:
        """Return real-time CPU, memory, network, and disk I/O utilization."""
        data = await client.request("SYNO.DSM.SystemLoadInfo", "getinfo", 1)

        cpu = data.get("cpu", {})
        memory = data.get("memory", {})
        network = data.get("network", [])
        disk = data.get("disk", {})

        total_mem = memory.get("real_total", 0)
        used_mem = memory.get("real_usage", 0)
        mem_pct = round(used_mem / total_mem * 100, 1) if total_mem else 0

        result = {
            "cpu": {
                "user_pct": cpu.get("user_load", 0),
                "system_pct": cpu.get("system_load", 0),
                "other_pct": cpu.get("other_load", 0),
                "idle_pct": 100 - cpu.get("user_load", 0) - cpu.get("system_load", 0) - cpu.get("other_load", 0),
            },
            "memory": {
                "total": _fmt_bytes(total_mem * 1024),
                "used": _fmt_bytes(used_mem * 1024),
                "used_pct": mem_pct,
                "cached_swap": _fmt_bytes(memory.get("cached_swap", 0) * 1024),
            },
            "network": [
                {
                    "device": iface.get("device", ""),
                    "rx_bytes_s": iface.get("rx", 0),
                    "tx_bytes_s": iface.get("tx", 0),
                }
                for iface in network
            ],
            "disk": {
                "read_bytes_s": disk.get("total", {}).get("read_byte", 0),
                "write_bytes_s": disk.get("total", {}).get("write_byte", 0),
            },
        }
        return json.dumps(result, indent=2)

    @mcp.tool()
    async def list_volumes() -> str:
        """List all storage volumes with capacity and health status."""
        data = await client.request("SYNO.Storage.CGI.Storage", "load_info", 1)

        volumes = data.get("volumes", [])
        result = []
        for vol in volumes:
            total = vol.get("size", {}).get("total", 0)
            used = vol.get("size", {}).get("used", 0)
            result.append(
                {
                    "id": vol.get("volume_path", ""),
                    "status": vol.get("status", ""),
                    "raid_type": vol.get("fs_type", ""),
                    "total": _fmt_bytes(total),
                    "used": _fmt_bytes(used),
                    "free": _fmt_bytes(total - used),
                    "used_pct": round(used / total * 100, 1) if total else 0,
                    "device_type": vol.get("device_type", ""),
                }
            )
        return json.dumps(result, indent=2)

    @mcp.tool()
    async def list_disks() -> str:
        """List all physical disks with model, temperature, and S.M.A.R.T. status."""
        data = await client.request("SYNO.Storage.CGI.Storage", "load_info", 1)

        disks = data.get("disks", [])
        result = []
        for disk in disks:
            result.append(
                {
                    "id": disk.get("id", ""),
                    "model": disk.get("model", ""),
                    "vendor": disk.get("vendor", ""),
                    "serial": disk.get("serial", ""),
                    "status": disk.get("status", ""),
                    "temperature_c": disk.get("temp", None),
                    "size": _fmt_bytes(disk.get("size_total", 0)),
                    "smart_status": disk.get("smart_status", ""),
                    "type": disk.get("diskType", ""),
                }
            )
        return json.dumps(result, indent=2)

    @mcp.tool()
    async def list_installed_packages() -> str:
        """List all installed DSM packages with name, version, and running state."""
        data = await client.request("SYNO.Core.Package", "list", 2, additional="description")

        packages = data.get("packages", [])
        result = [
            {
                "id": pkg.get("id", ""),
                "name": pkg.get("name", ""),
                "version": pkg.get("version", ""),
                "status": pkg.get("status", ""),
                "description": pkg.get("description", ""),
            }
            for pkg in packages
        ]
        return json.dumps(result, indent=2)
