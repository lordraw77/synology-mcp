# synology-mcp

Model Context Protocol (MCP) server that exposes Synology NAS functionality to
any MCP-compatible client (Claude Desktop, Claude Code, etc.).

| Property | Value |
|---|---|
| Transport | **stdio** — JSON-RPC 2.0 framing handled by the `mcp` library |
| Protocol | **MCP 2024-11-05** |
| Auth | DSM credentials loaded from `.env` via `python-dotenv` |
| Python | ≥ 3.11 |

---

## Tools reference

### Multi-NAS
| Tool | Description |
|---|---|
| `list_nas` | List all configured NAS devices (name, host, which is default) |

### File Station
| Tool | Description |
|---|---|
| `list_shares` | List all shared folders |
| `list_files` | List files and sub-folders in a path (paginated) |
| `get_file_info` | Detailed metadata for one or more paths |
| `create_folder` | Create a new folder |
| `rename` | Rename a file or folder |
| `delete` | Delete files or folders |
| `search_files` | Search by glob pattern inside a folder |
| `get_download_url` | Generate a temporary one-time download URL |
| `get_folder_size` | Calculate total size, file count, and sub-directory count for one or more folders (uses `SYNO.FileStation.DirSize`) |

### Download Station
| Tool | Description |
|---|---|
| `list_tasks` | List all download tasks with transfer stats |
| `get_task_info` | Detailed info for specific task IDs |
| `create_task` | Add a new task (HTTP, FTP, magnet, ed2k) |
| `pause_task` | Pause running tasks |
| `resume_task` | Resume paused tasks |
| `delete_task` | Delete tasks |
| `get_download_station_info` | Download Station version and schedule |
| `get_download_station_config` | General DS configuration |

### System
| Tool | Description |
|---|---|
| `get_dsm_info` | DSM version, model, serial, uptime |
| `get_storage_info` | Volume and storage pool health |
| `get_network_info` | Network interface configuration |
| `get_system_utilization` | Real-time CPU, memory, network, disk metrics |
| `list_packages` | Installed DSM packages |
| `list_users` | Local DSM user accounts |
| `get_quota` | Disk quota settings |

### Task Scheduler
| Tool | Description |
|---|---|
| `list_tasks` | List all scheduled tasks |
| `get_task_output` | Last execution log of a task |
| `run_task` | Trigger immediate execution of a task |
| `set_task_enabled` | Enable or disable a task |
| `delete_task` | Delete one or more tasks |

### Log Center
| Tool | Description |
|---|---|
| `get_logs` | Query system event logs (filter by keyword, level, date) |
| `get_connection_logs` | File access and connection logs |
| `clear_logs` | Clear all system logs (irreversible) |

### Power Management
| Tool | Description |
|---|---|
| `shutdown_nas` | Shut down the NAS |
| `reboot_nas` | Reboot the NAS |
| `hibernate_nas` | Put drives into hibernation |
| `get_power_schedule` | Return auto power-on/off schedule |

### Container Manager (Docker)
| Tool | Description |
|---|---|
| `list_containers` | List all containers (running and stopped) |
| `get_container` | Detailed info for a container |
| `start_container` | Start a stopped container |
| `stop_container` | Stop a running container |
| `restart_container` | Restart a container |
| `get_container_logs` | stdout/stderr log of a container |
| `list_images` | List Docker images |
| `delete_image` | Delete a Docker image |
| `list_projects` | List Docker Compose projects |
| `set_project_state` | Start or stop a Compose project |

### Virtual Machine Manager
| Tool | Description |
|---|---|
| `list_vms` | List all virtual machines |
| `get_vm` | Detailed info for a VM |
| `poweron_vm` | Power on a VM |
| `shutdown_vm` | Graceful shutdown of a VM |
| `poweroff_vm` | Force power off a VM |
| `list_vm_snapshots` | List snapshots for a VM |
| `create_vm_snapshot` | Create a VM snapshot |
| `delete_vm_snapshot` | Delete a VM snapshot |

### Shared Folder Management
| Tool | Description |
|---|---|
| `list_shared_folders` | List all shared folders with quota info |
| `get_shared_folder` | Detailed configuration of a shared folder |
| `create_shared_folder` | Create a new shared folder |
| `delete_shared_folder` | Delete a shared folder (irreversible) |
| `get_folder_permissions` | List user/group permissions on a folder |
| `set_folder_permissions` | Set read/write/no-access permissions |

### User & Group Management
| Tool | Description |
|---|---|
| `create_user` | Create a new local DSM user |
| `delete_user` | Delete a user |
| `update_user` | Modify password, email, description, expiry |
| `set_user_enabled` | Enable or disable a user account |
| `list_groups` | List all local groups |
| `create_group` | Create a new group |
| `delete_group` | Delete a group |
| `set_group_members` | Set the member list of a group |

### Sharing Links (File Station)
| Tool | Description |
|---|---|
| `list_sharing_links` | List all public sharing links |
| `get_sharing_link_info` | Details of a specific link |
| `create_sharing_link` | Create a public link (with optional password and expiry) |
| `delete_sharing_links` | Delete one or more links |
| `clear_invalid_sharing_links` | Remove all expired/invalid links |

---

## Installation

### 1. Clone and install

```bash
git clone <repo-url>
cd synology-mcp

# recommended: create a virtual environment
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate

pip install -e .
```

### 2. Configure credentials

```bash
cp .env.example .env
```

#### Single NAS (simple)

Edit `.env` and set the NAS connection and DSM credentials:

```dotenv
SYNOLOGY_MCP_HOST=192.168.1.1
SYNOLOGY_MCP_PORT=5001
SYNOLOGY_MCP_HTTPS=true
SYNOLOGY_MCP_VERIFY_SSL=true    # set false for self-signed certificates
SYNOLOGY_MCP_USER=admin
SYNOLOGY_MCP_PASSWORD=your_password
```

#### Multiple NAS devices

Create a JSON config file (see `nas_config.json.example`):

```json
{
  "home": {
    "host": "192.168.1.1",
    "port": 5001,
    "https": true,
    "verify_ssl": false,
    "user": "admin",
    "password": "secret"
  },
  "backup": {
    "host": "10.0.0.2",
    "port": 5001,
    "https": true,
    "verify_ssl": true,
    "user": "admin",
    "password": "secret2"
  }
}
```

Then point `.env` to it:

```dotenv
SYNOLOGY_MCP_NAS_CONFIG=/absolute/path/to/nas_config.json
```

When `SYNOLOGY_MCP_NAS_CONFIG` is set, the `SYNOLOGY_MCP_HOST/USER/PASSWORD` variables are ignored.

Every tool gains an optional `nas` parameter (`"home"`, `"backup"`, …).
The first entry in the JSON file is the default when `nas` is omitted.
A dedicated `list_nas` tool returns all configured devices.

> **Security note:** Neither `.env` nor `nas_config.json` should ever be
> committed to version control — both contain plaintext passwords.

### 3. Verify the server starts

```bash
# if installed via pip install -e .
synology-mcp

# or run directly without installation
python -m synology_mcp.server
```

The server prints nothing on startup (stdio transport — all I/O is JSON-RPC).
A `SynologyError` on the first tool call means the credentials are wrong.

---

## Connecting to Claude Desktop

Add this block to `claude_desktop_config.json`
(`~/Library/Application Support/Claude/claude_desktop_config.json` on macOS):

```json
{
  "mcpServers": {
    "synology": {
      "command": "/absolute/path/to/.venv/bin/synology-mcp"
    }
  }
}
```

---

## Connecting to Claude Code (CLI)

```bash
claude mcp add synology -- /absolute/path/to/.venv/bin/synology-mcp
```

Or add it manually to `.claude/settings.json`:

```json
{
  "mcpServers": {
    "synology": {
      "command": "/absolute/path/to/.venv/bin/synology-mcp",
      "args": []
    }
  }
}
```

---

## AI Agent

`synology-agent` is an interactive CLI that connects an LLM to the MCP server.
It maintains multi-turn context and automatically calls NAS tools when the
model requests them.

### Supported providers

| Provider | `SYNOLOGY_MCP_AI_PROVIDER` | Required env vars |
|---|---|---|
| OpenRouter | `openrouter` | `SYNOLOGY_MCP_OPENROUTER_API_KEY` |
| Groq | `groq` | `SYNOLOGY_MCP_GROQ_API_KEY` |
| Google Gemini | `gemini` | `SYNOLOGY_MCP_GEMINI_API_KEY` |
| Cloudflare AI | `cloudflare` | `SYNOLOGY_MCP_CLOUDFLARE_API_KEY`, `SYNOLOGY_MCP_CLOUDFLARE_ACCOUNT_ID` |
| Cerebras | `cerebras` | `SYNOLOGY_MCP_CEREBRAS_API_KEY` |
| Mistral | `mistral` | `SYNOLOGY_MCP_MISTRAL_API_KEY` |
| Ollama (local) | `ollama` | *(none — set `SYNOLOGY_MCP_OLLAMA_BASE_URL` if not localhost)* |

All providers use the OpenAI-compatible chat completion API.

### Default models

| Provider | Default model |
|---|---|
| openrouter | `openai/gpt-4o-mini` |
| groq | `llama-3.3-70b-versatile` |
| gemini | `gemini-2.0-flash` |
| cloudflare | `@cf/meta/llama-3.3-70b-instruct-fp8-fast` |
| cerebras | `llama-3.3-70b` |
| mistral | `mistral-small-latest` |
| ollama | `llama3.2` |

Override with `SYNOLOGY_MCP_AI_MODEL=<model-id>` in `.env`.

### Running the agent

```bash
python agent.py
```

Example session:

```
Synology AI Agent  |  provider=groq  model=llama-3.3-70b-versatile  server=local
Type your request, or 'exit' / Ctrl-C to quit.

You: show me all running Docker containers
  [tool] list_containers({})
Assistant: 3 containers are running: nginx (up 4 days), homeassistant (up 12 hours), portainer (up 4 days).

You: restart homeassistant
  [tool] restart_container({"name": "homeassistant"})
Assistant: Container homeassistant restarted successfully.

You: are there any error-level log entries today?
  [tool] get_logs({"level": "error", "date_from": "2025-05-23"})
Assistant: 2 error entries found: ...
```

### Architecture

```
synology-agent (CLI)
  ├─ AsyncOpenAI  ──────► chosen provider (OpenAI-compatible API)
  └─ MCP ClientSession ─► synology-mcp (subprocess, stdio)
                              └─ Synology DSM WebAPI (httpx)
```

The MCP server is spawned as a subprocess (local) or Docker container,
depending on whether `SYNOLOGY_MCP_DOCKER_IMAGE` is set. No separate process
needs to be running before you start the agent.

---

## Development

### Project layout

```
agent.py                          # AI agent CLI (provider registry, agentic loop)
src/synology_mcp/
├── __init__.py
├── client.py                     # DSM WebAPI HTTP client (login, session, request)
├── server.py                     # MCP Server + stdio transport
└── tools/
    ├── __init__.py
    ├── filestation.py            # SYNO.FileStation.*
    ├── downloadstation.py        # SYNO.DownloadStation.*
    ├── system.py                 # SYNO.DSM.Info, SYNO.Core.System.*
    ├── taskscheduler.py          # SYNO.Core.TaskScheduler
    ├── logcenter.py              # SYNO.Core.Log
    ├── power.py                  # SYNO.Core.System (shutdown/reboot/hibernate)
    ├── container.py              # SYNO.Docker.*
    ├── virtualmachine.py         # SYNO.Virtualization.API.*
    ├── sharedfolder.py           # SYNO.Core.Share.*
    ├── usermgmt.py               # SYNO.Core.User, SYNO.Core.Group
    └── sharinglinks.py           # SYNO.FileStation.Sharing
```

### Adding a new tool module

1. Create `src/synology_mcp/tools/mymodule.py` with:
   - `TOOLS: list[types.Tool]` — list of tool definitions
   - `async def call(name: str, args: dict) -> Any` — dispatcher
2. Import the module and add it to `_MODULES` in `server.py`.

### DSM API reference

- [File Station API Guide](https://global.download.synology.com/download/Document/Software/DeveloperGuide/Package/FileStation/)
- [Download Station API Guide](https://global.download.synology.com/download/Document/Software/DeveloperGuide/Package/DownloadStation/)
- [DSM Login Web API Guide](https://global.download.synology.com/download/Document/Software/DeveloperGuide/Os/DSM/)

---

## Limitations and known issues

- **Upload** is not supported: the DSM upload endpoint requires `multipart/form-data`,
  which is not suitable for tool call payloads. Use the Synology Drive client or `curl`.
- **Container Manager** and **Virtual Machine Manager** tools require the respective
  packages to be installed on DSM; calls will return error 102 if the package is absent.
- `search_files` starts a synchronous search task that may time out on very large
  directories (DSM default: 30 s). Use `offset` + `limit` to paginate results.
- Two-step verification (OTP/TOTP) is not supported.

---

## License

MIT
