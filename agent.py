"""Launcher for direct execution without package installation.

Adds src/ to sys.path so synology_mcp is importable, then delegates to
the canonical entry point in src/synology_mcp/agent.py.

Usage:
    python agent.py
"""
import os
import sys

_src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "src")
if _src not in sys.path:
    sys.path.insert(0, _src)

from synology_mcp.agent import main  # noqa: E402

if __name__ == "__main__":
    main()
