#!/usr/bin/env python3
"""Render ~/.workbuddy/mcp.json with the single unified `my-orchestrator` MCP server."""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

ORCH_HOME = Path(__file__).resolve().parent.parent


def main() -> int:
    manifest = json.loads((ORCH_HOME / "manifest.json").read_text(encoding="utf-8"))
    wb_cfg = manifest["workbuddy"]
    wb_dir = Path(os.path.expanduser(wb_cfg["config_dir"]))
    wb_dir.mkdir(parents=True, exist_ok=True)
    mcp_path = wb_dir / wb_cfg["mcp_file"]

    if mcp_path.exists():
        backup_path = wb_dir / f"{wb_cfg['mcp_file']}.bak-pre-orchestrator"
        if not backup_path.exists():
            shutil.copy2(mcp_path, backup_path)
            print(f"[render_mcp] Backed up original mcp.json -> {backup_path}")
        data = json.loads(mcp_path.read_text(encoding="utf-8"))
    else:
        data = {}

    servers = data.setdefault("mcpServers", {})

    for legacy in manifest.get("remove_legacy_mcp", []):
        if legacy in servers:
            del servers[legacy]
            print(f"[render_mcp] Removed legacy/split MCP server: {legacy}")

    umcp = manifest["unified_mcp"]
    server_name = umcp["server_name"]
    script_path = ORCH_HOME / umcp["script_subpath"]
    if not script_path.is_file():
        raise FileNotFoundError(f"Unified MCP script missing: {script_path}")

    servers[server_name] = {
        "type": "stdio",
        "command": sys.executable,
        "args": [str(script_path)],
        "env": {
            "PATH": f"{Path.home() / '.local' / 'bin'}:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin",
        },
    }
    print(f"[render_mcp] Configured unified MCP server: {server_name} -> {script_path}")

    tmp_path = mcp_path.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp_path.replace(mcp_path)
    print(f"[render_mcp] Updated {mcp_path}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"[render_mcp] ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
