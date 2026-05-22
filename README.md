# synology-mcp

An [MCP (Model Context Protocol)](https://modelcontextprotocol.io) server that connects Claude and other AI assistants to a **Synology NAS** running DSM 6 or 7.

## Features

| Service | Tools |
|---|---|
| **File Station** | List files, get metadata, create folders, rename, move/copy, delete, search |
| **Download Station** | List tasks, add downloads (HTTP/FTP/magnet/torrent), pause, resume, delete |
| **DSM / System** | System info, CPU/memory/network utilization, volumes, disks, packages |

## Requirements

- Python 3.11+
- Synology NAS with DSM 6.x or 7.x
- A DSM user with permissions for File Station and/or Download Station
- `uv` or `pip` for package management

## Installation

```bash
# Clone and enter the repo
git clone <repo-url>
cd synology-mcp

# Install with uv (recommended)
uv pip install -e .

# Or with pip
pip install -e .
```

## Configuration

Copy `.env.example` to `.env` and fill in your NAS credentials:

```bash
cp .env.example .env
```

```env
SYNOLOGY_HOST=192.168.1.100
SYNOLOGY_PORT=5000          # 5001 for HTTPS
SYNOLOGY_USER=admin
SYNOLOGY_PASSWORD=your_password
SYNOLOGY_SECURE=false       # true to use HTTPS
SYNOLOGY_VERIFY_SSL=false   # true to verify TLS certificate
```

> **Security note:** Never commit `.env` to version control. The file is already listed in `.gitignore`.

## AI agent (Claude)

`agent.py` is a conversational AI agent powered by Claude Opus 4.7.  It starts
the MCP server automatically, exposes all NAS tools to the model, and runs a
streaming agentic loop — Claude can call multiple tools per turn to fulfil
complex requests.

```bash
# Reads credentials from .env, ANTHROPIC_API_KEY from environment
python agent.py

# Explicit credentials
python agent.py --nas 192.168.1.100 --user admin --password secret

# Faster / cheaper model
python agent.py --model claude-sonnet-4-6

# Disable adaptive thinking (lower latency)
python agent.py --no-thinking
```

Example session:

```
you » Show me the 10 largest files in /volume1/downloads
nas  ⚙ list_files  {"folder_path": "/volume1/downloads", "limit": 100, "sort_by": "size", …}
     ✓ {"files": [...], "total": 47}

Here are the 10 largest files in /volume1/downloads:

| # | Name                        | Size    |
|---|----------------------------|---------|
| 1 | ubuntu-22.04.iso            | 3.8 GB  |
…

you » delete the last 3 and free up space
nas  Before I delete these files, please confirm …
```

Special commands at the prompt:

| Command  | Action                              |
|----------|-------------------------------------|
| `/tools` | List all available NAS tools        |
| `/usage` | Show session token / cache stats    |
| `/clear` | Reset conversation history          |
| `/help`  | Show command list                   |
| `/exit`  | Quit                                |

`ANTHROPIC_API_KEY` must be set in the environment (or in `.env`).

## Running the MCP server directly

```bash
synology-mcp
# or
python -m synology_mcp.server
```

## Connecting to Claude Desktop

Add the server to `~/Library/Application Support/Claude/claude_desktop_config.json` (macOS) or the equivalent path on your OS:

```json
{
  "mcpServers": {
    "synology": {
      "command": "synology-mcp",
      "env": {
        "SYNOLOGY_HOST": "192.168.1.100",
        "SYNOLOGY_PORT": "5000",
        "SYNOLOGY_USER": "admin",
        "SYNOLOGY_PASSWORD": "your_password"
      }
    }
  }
}
```

If you installed with `uv` in a virtual environment, use the full path:

```json
{
  "mcpServers": {
    "synology": {
      "command": "/path/to/venv/bin/synology-mcp"
    }
  }
}
```

## Tool Reference

### File Station

| Tool | Description |
|---|---|
| `list_files` | List contents of a NAS folder with pagination and filtering |
| `get_file_info` | Get metadata for one or more files/folders |
| `list_shares` | List all shared folders |
| `create_folder` | Create a new folder |
| `rename_file` | Rename a file or folder |
| `move_copy_files` | Move or copy files (async – returns a task ID) |
| `check_copy_move_status` | Poll progress of a move/copy task |
| `delete_files` | Delete files or folders (async – returns a task ID) |
| `check_delete_status` | Poll progress of a delete task |
| `search_files` | Search by filename pattern |
| `get_download_link` | Generate a temporary download URL for a file |

### Download Station

| Tool | Description |
|---|---|
| `list_download_tasks` | List all tasks with progress and speed |
| `create_download_task` | Add HTTP, FTP, magnet, or torrent URL |
| `get_download_task_info` | Get detailed info for specific task IDs |
| `pause_download_tasks` | Pause one or more tasks |
| `resume_download_tasks` | Resume paused tasks |
| `delete_download_tasks` | Remove tasks from the queue |
| `get_download_station_info` | Version, config, and default folder |

### DSM / System

| Tool | Description |
|---|---|
| `get_system_info` | Model, hostname, DSM version, serial, uptime |
| `get_system_utilization` | CPU, memory, network, and disk I/O stats |
| `list_volumes` | Storage volumes with capacity and health |
| `list_disks` | Physical disks with S.M.A.R.T. status |
| `list_installed_packages` | All installed DSM packages |

## Development

```bash
# Install dev dependencies
uv pip install -e ".[dev]"

# Run unit tests (no NAS required – uses HTTP mocks)
pytest

# Lint / format
ruff check src tests
ruff format src tests
```

## Integration test agent

`tests/test_agent.py` is a standalone smoke-test script that starts the MCP
server as a child process, connects to it over stdio, and calls every
registered tool against a real NAS.

```bash
# Reads credentials from .env
python tests/test_agent.py

# Or pass credentials inline
python tests/test_agent.py --host 192.168.1.100 --user admin --password secret

# List all tools without calling them
python tests/test_agent.py --dry-run

# Run a single tool with custom arguments
python tests/test_agent.py --tool list_files --arg folder_path=/volume1/photos

# Use a different root folder for File Station tests
python tests/test_agent.py --root /volume1/homes/admin
```

The agent prints a coloured pass/fail line for each tool and exits with code
`0` (all passed) or `1` (at least one failure).

## Project Structure

```
synology-mcp/
├── src/
│   └── synology_mcp/
│       ├── __init__.py
│       ├── client.py          # Async Synology DSM API client
│       ├── server.py          # MCP server entry point
│       └── tools/
│           ├── filestation.py # File Station tools
│           ├── downloadstation.py  # Download Station tools
│           └── system.py      # DSM / System tools
├── tests/
│   └── test_client.py
├── .env.example
├── .gitignore
├── pyproject.toml
└── README.md
```

## License

MIT
