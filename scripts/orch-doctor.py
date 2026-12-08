#!/usr/bin/env python3
"""orch-doctor: End-to-end health check for the unified `my-orchestrator` MCP capsule."""

from __future__ import annotations

import argparse
import json
import os
import re
import select
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ORCH_HOME = Path(__file__).resolve().parent.parent


def run_cmd(cmd: list[str], timeout: int = 15) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()
    except Exception as exc:
        return -1, "", str(exc)


def detect_codex_default_model() -> str | None:
    code, out, _ = run_cmd(["codex", "debug", "models"], timeout=15)
    if code != 0 or not out:
        return None
    try:
        models = json.loads(out).get("models", [])
    except json.JSONDecodeError:
        return None
    for m in models:
        if m.get("visibility") == "list" and m.get("slug"):
            return str(m["slug"])
    return str(models[0]["slug"]) if models and models[0].get("slug") else None


def check_cli_and_auth() -> dict[str, Any]:
    details: dict[str, Any] = {}
    ok = True
    for name, args in [
        ("python3", ["python3", "--version"]),
        ("node", ["node", "-v"]),
        ("agy", ["agy", "--version"]),
        ("codex", ["codex", "--version"]),
    ]:
        code, out, err = run_cmd(args)
        details[name] = {"ok": code == 0, "output": out or err}
        if code != 0 and name == "python3":
            ok = False

    if details["agy"]["ok"]:
        code, out, err = run_cmd(["agy", "models"], timeout=20)
        lines = [ln for ln in out.splitlines() if ln.strip()]
        details["agy_login"] = {"ok": code == 0 and len(lines) > 0, "models_count": len(lines), "error": err if code != 0 else ""}
        if not details["agy_login"]["ok"]:
            ok = False

    return {"name": "cli_and_auth", "ok": ok, "details": details}


def check_capsule_portability() -> dict[str, Any]:
    required = [
        "manifest.json",
        "bootstrap.sh",
        "roam.py",
        "AGENTS.md",
        "README.md",
        "core/ENTRY.md",
        "core/PROTOCOL.md",
        "core/GUEST_PROMPT.md",
        "core/templates/handoff.md",
        "memory/profile.md",
        "memory/habits.md",
        "memory/decisions.jsonl",
        "evolution/EVOLUTION.md",
        "evolution/changelog.md",
        "scripts/orchestrator_mcp.py",
        "scripts/memory_ctl.py",
        "scripts/sync_capsule.py",
    ]
    missing = [rel for rel in required if not (ORCH_HOME / rel).is_file()]

    leaked: list[str] = []
    home_pattern = re.compile(r"(/Users/[A-Za-z0-9._-]+/|/home/[A-Za-z0-9._-]+/)")
    for rel in required:
        p = ORCH_HOME / rel
        if p.is_file() and home_pattern.search(p.read_text(encoding="utf-8", errors="ignore")):
            leaked.append(rel)

    return {
        "name": "capsule_portability",
        "ok": not missing and not leaked,
        "details": {"missing_files": missing, "hardcoded_path_leaks": leaked},
    }


def check_workbuddy_mount() -> dict[str, Any]:
    manifest = json.loads((ORCH_HOME / "manifest.json").read_text(encoding="utf-8"))
    wb_cfg = manifest["workbuddy"]
    wb_dir = Path(os.path.expanduser(wb_cfg["config_dir"]))
    mcp_path = wb_dir / wb_cfg["mcp_file"]
    entry_path = wb_dir / wb_cfg["entry_file"]

    if not mcp_path.is_file():
        return {"name": "workbuddy_mount", "ok": False, "details": {"error": f"Missing {mcp_path}"}}

    mcp_data = json.loads(mcp_path.read_text(encoding="utf-8"))
    servers = mcp_data.get("mcpServers", {})
    legacy_present = [s for s in manifest.get("remove_legacy_mcp", []) if s in servers]

    server_name = manifest["unified_mcp"]["server_name"]
    cfg = servers.get(server_name)
    mcp_ok = bool(cfg) and Path(cfg["command"]).is_file() and all(Path(a).is_file() for a in cfg.get("args", []))

    entry_text = entry_path.read_text(encoding="utf-8") if entry_path.is_file() else ""
    entry_ok = (
        wb_cfg["entry_marker_begin"] in entry_text
        and wb_cfg["entry_marker_end"] in entry_text
        and str(ORCH_HOME) in entry_text
    )

    ok = mcp_ok and entry_ok and len(legacy_present) == 0
    return {
        "name": "workbuddy_mount",
        "ok": ok,
        "details": {
            "unified_server": server_name,
            "mcp_ok": mcp_ok,
            "legacy_still_present": legacy_present,
            "codebuddy_entry_ok": entry_ok,
        },
    }


class McpStdioClient:
    def __init__(self, command: str, args: list[str], env: dict[str, str]):
        full_env = os.environ.copy()
        full_env.update(env)
        self.proc = subprocess.Popen(
            [command, *args],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=full_env,
            text=True,
            bufsize=1,
        )
        self._id = 0

    def send(self, payload: dict[str, Any]) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.write(json.dumps(payload, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()

    def request(self, method: str, params: dict[str, Any] | None = None, timeout: float = 30.0) -> dict[str, Any]:
        self._id += 1
        req_id = self._id
        msg: dict[str, Any] = {"jsonrpc": "2.0", "id": req_id, "method": method}
        if params is not None:
            msg["params"] = params
        self.send(msg)
        assert self.proc.stdout is not None
        deadline = time.monotonic() + timeout
        fd = self.proc.stdout.fileno()
        while time.monotonic() < deadline:
            ready, _, _ = select.select([fd], [], [], max(0.05, deadline - time.monotonic()))
            if not ready:
                continue
            line = self.proc.stdout.readline()
            if not line:
                err = self.proc.stderr.read() if self.proc.stderr else ""
                raise RuntimeError(f"MCP server exited prematurely: {err.strip()}")
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            if obj.get("id") == req_id:
                return obj
        raise TimeoutError(f"Timed out waiting for response id={req_id}")

    def close(self) -> None:
        try:
            if self.proc.stdin:
                self.proc.stdin.close()
        except Exception:
            pass
        try:
            self.proc.terminate()
            self.proc.wait(timeout=3)
        except Exception:
            try:
                self.proc.kill()
            except Exception:
                pass


def check_unified_mcp(live_smoke: bool) -> dict[str, Any]:
    manifest = json.loads((ORCH_HOME / "manifest.json").read_text(encoding="utf-8"))
    wb_cfg = manifest["workbuddy"]
    mcp_path = Path(os.path.expanduser(wb_cfg["config_dir"])) / wb_cfg["mcp_file"]
    server_name = manifest["unified_mcp"]["server_name"]

    if not mcp_path.is_file():
        return {"name": "unified_mcp", "ok": False, "details": {"error": "mcp.json missing"}}

    cfg = json.loads(mcp_path.read_text(encoding="utf-8")).get("mcpServers", {}).get(server_name)
    if not cfg:
        return {"name": "unified_mcp", "ok": False, "details": {"error": f"{server_name} not in mcp.json"}}

    client = McpStdioClient(cfg["command"], cfg.get("args", []), cfg.get("env", {}))
    try:
        init_res = client.request(
            "initialize",
            {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "orch-doctor", "version": "2.0.0"},
            },
            timeout=25.0,
        )
        if "error" in init_res:
            return {"name": "unified_mcp", "ok": False, "details": {"stage": "initialize", "error": init_res["error"]}}

        client.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        tools_res = client.request("tools/list", {}, timeout=20.0)
        tools = tools_res.get("result", {}).get("tools", [])
        tool_map = {t["name"]: t for t in tools}

        has_instructions = bool(init_res.get("result", {}).get("instructions"))
        all_prefixed = all(n.startswith("orch_") for n in tool_map)
        details: dict[str, Any] = {
            "server_info": init_res.get("result", {}).get("serverInfo", {}),
            "has_isolation_instructions": has_instructions,
            "all_tools_prefixed_orch": all_prefixed,
            "tool_count": len(tool_map),
            "tools": sorted(tool_map.keys()),
        }
        ok = len(tool_map) >= 5 and has_instructions and all_prefixed

        if live_smoke and ok:
            smoke: dict[str, Any] = {}
            # 1. orch_health
            h_res = client.request("tools/call", {"name": "orch_health", "arguments": {}}, timeout=20.0)
            h_ok = "error" not in h_res and not h_res.get("result", {}).get("isError", False)
            smoke["orch_health"] = {"ok": h_ok, "preview": json.dumps(h_res.get("result", {}), ensure_ascii=False)[:180]}
            if not h_ok:
                ok = False

            # 2. orch_agy_list_models
            if "orch_agy_list_models" in tool_map:
                a_res = client.request("tools/call", {"name": "orch_agy_list_models", "arguments": {}}, timeout=30.0)
                a_ok = "error" not in a_res and not a_res.get("result", {}).get("isError", False)
                smoke["orch_agy_list_models"] = {"ok": a_ok, "preview": json.dumps(a_res.get("result", {}), ensure_ascii=False)[:160]}
                if not a_ok:
                    ok = False

            # 3. orch_codex_run -> orch_codex_status -> orch_codex_result
            if "orch_codex_run" in tool_map:
                props = tool_map["orch_codex_run"].get("inputSchema", {}).get("properties", {})
                c_args: dict[str, Any] = {"prompt": "Reply with exactly: CODEX_SMOKE_OK. Do not edit files."}
                if "cwd" in props:
                    c_args["cwd"] = str(ORCH_HOME)
                if "sandbox" in props:
                    c_args["sandbox"] = "read-only"
                if "model" in props:
                    m = detect_codex_default_model()
                    if m:
                        c_args["model"] = m
                c_res = client.request("tools/call", {"name": "orch_codex_run", "arguments": c_args}, timeout=30.0)
                c_txt = json.dumps(c_res.get("result", {}), ensure_ascii=False)
                jm = re.search(r'\b(?:job_id|jobId|job|id)[\\"\s:=]+([a-zA-Z0-9_-]+)', c_txt)
                if jm and "orch_codex_status" in tool_map and "orch_codex_result" in tool_map:
                    job_id = jm.group(1)
                    st_props = tool_map["orch_codex_status"].get("inputSchema", {}).get("properties", {})
                    jk = next((k for k in ("job", "job_id", "jobId", "id") if k in st_props), "job")
                    deadline = time.monotonic() + 90.0
                    last_st = ""
                    while time.monotonic() < deadline:
                        sr = client.request("tools/call", {"name": "orch_codex_status", "arguments": {jk: job_id}}, timeout=20.0)
                        last_st = json.dumps(sr.get("result", {}), ensure_ascii=False)
                        if any(k in last_st.lower() for k in ("completed", "succeeded", "finished", "failed", "error", "done", "exit=")):
                            break
                        time.sleep(2.0)
                    rr = client.request("tools/call", {"name": "orch_codex_result", "arguments": {jk: job_id}}, timeout=20.0)
                    r_txt = json.dumps(rr.get("result", {}), ensure_ascii=False)
                    c_ok = "error" not in rr and not rr.get("result", {}).get("isError", False) and "failed" not in last_st.lower()
                    smoke["orch_codex_e2e"] = {"ok": c_ok, "job": job_id, "preview": r_txt[:220]}
                    if not c_ok:
                        ok = False
                else:
                    c_ok = "error" not in c_res and not c_res.get("result", {}).get("isError", False)
                    smoke["orch_codex_e2e"] = {"ok": c_ok, "preview": c_txt[:220]}
                    if not c_ok:
                        ok = False

            details["live_smoke"] = smoke

        return {"name": "unified_mcp", "ok": ok, "details": details}
    except Exception as exc:
        return {"name": "unified_mcp", "ok": False, "details": {"error": str(exc)}}
    finally:
        client.close()


def main() -> int:
    parser = argparse.ArgumentParser(prog="orch-doctor", description="Personal Orchestrator health check")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--live-smoke", action="store_true")
    args = parser.parse_args()

    checks = [
        check_cli_and_auth(),
        check_capsule_portability(),
        check_workbuddy_mount(),
        check_unified_mcp(live_smoke=args.live_smoke),
    ]
    overall = all(c["ok"] for c in checks)

    if args.json:
        print(json.dumps({"ok": overall, "orchestrator_home": str(ORCH_HOME), "checks": checks}, indent=2, ensure_ascii=False))
    else:
        print(f"=== Orchestrator Doctor v2 ({ORCH_HOME}) ===")
        for c in checks:
            print(f"[{'PASS' if c['ok'] else 'FAIL'}] {c['name']}")
            if c["name"] == "unified_mcp" and "tools" in c["details"]:
                print(f"       - my-orchestrator: {c['details']['tool_count']} tools (all orch_* prefixed)")
                if "live_smoke" in c["details"]:
                    for k, v in c["details"]["live_smoke"].items():
                        print(f"         smoke[{k}]: {'OK' if v.get('ok') else 'ERR'} {str(v.get('preview', ''))[:110]}")
            elif not c["ok"]:
                print("       " + json.dumps(c["details"], ensure_ascii=False))
        print(f"=== Overall: {'ALL PASS' if overall else 'FAILED'} ===")

    return 0 if overall else 1


if __name__ == "__main__":
    sys.exit(main())
