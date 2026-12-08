#!/usr/bin/env python3
"""my-orchestrator: Unified, isolated Personal Agent MCP Server (stdio JSON-RPC 2.0).

Combines:
1. Portable personal memory & protocol tools (orch_bootstrap_context, orch_memory_*, orch_health)
2. Antigravity (agy) engine — proxies local antigravity-bridge if installed, else falls back to direct `agy` CLI
3. Codex (codex) engine — proxies local codex-mcp (with CODEX_MCP_IGNORE_USER_CONFIG=1) if installed, else falls back to direct `codex exec` CLI

Zero third-party Python dependencies. Safe to run from any directory or temporary guest clone.
"""

from __future__ import annotations

import atexit
import datetime as dt
import json
import os
import select
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ORCH_HOME = Path(__file__).resolve().parent.parent
PROFILE_PATH = ORCH_HOME / "memory" / "profile.md"
HABITS_PATH = ORCH_HOME / "memory" / "habits.md"
DECISIONS_PATH = ORCH_HOME / "memory" / "decisions.jsonl"
EPISODES_DIR = ORCH_HOME / "memory" / "episodes"
PROTOCOL_PATH = ORCH_HOME / "core" / "PROTOCOL.md"
CHANGELOG_PATH = ORCH_HOME / "evolution" / "changelog.md"

FALLBACK_BIN_DIRS = [
    Path.home() / ".local" / "bin",
    Path("/opt/homebrew/bin"),
    Path("/usr/local/bin"),
    Path("/usr/bin"),
    Path("/bin"),
]


def find_bin(name: str) -> str | None:
    found = shutil.which(name)
    if found:
        return found
    for d in FALLBACK_BIN_DIRS:
        p = d / name
        if p.is_file() and os.access(p, os.X_OK):
            return str(p)
    return None


def build_clean_path() -> str:
    parts = [
        str(Path.home() / ".local" / "bin"),
        "/opt/homebrew/bin",
        "/usr/local/bin",
        "/usr/bin",
        "/bin",
    ]
    cur = os.environ.get("PATH", "")
    for seg in cur.split(":"):
        if seg and seg not in parts:
            parts.append(seg)
    return ":".join(parts)


class ChildMcpProxy:
    """Manages a child stdio MCP server process and proxies JSON-RPC calls."""

    def __init__(self, name: str, command: str, args: list[str], env: dict[str, str]):
        self.name = name
        self.command = command
        self.args = args
        self.env = env
        self.proc: subprocess.Popen[str] | None = None
        self._id = 0
        self.tools: list[dict[str, Any]] = []

    def start(self) -> bool:
        full_env = os.environ.copy()
        full_env.update(self.env)
        try:
            self.proc = subprocess.Popen(
                [self.command, *self.args],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=full_env,
                text=True,
                bufsize=1,
            )
            init_res = self.request(
                "initialize",
                {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "my-orchestrator-gateway", "version": "2.0.0"},
                },
                timeout=15.0,
            )
            if "error" in init_res:
                self.close()
                return False
            self.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
            tools_res = self.request("tools/list", {}, timeout=15.0)
            if "error" in tools_res:
                self.close()
                return False
            self.tools = tools_res.get("result", {}).get("tools", [])
            return True
        except Exception:
            self.close()
            return False

    def send(self, payload: dict[str, Any]) -> None:
        if not self.proc or not self.proc.stdin:
            raise RuntimeError(f"Child bridge {self.name} is not running")
        self.proc.stdin.write(json.dumps(payload, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()

    def request(self, method: str, params: dict[str, Any] | None = None, timeout: float = 120.0) -> dict[str, Any]:
        self._id += 1
        req_id = self._id
        msg: dict[str, Any] = {"jsonrpc": "2.0", "id": req_id, "method": method}
        if params is not None:
            msg["params"] = params
        self.send(msg)
        return self._read_response(req_id, timeout)

    def _read_response(self, req_id: int, timeout: float) -> dict[str, Any]:
        if not self.proc or not self.proc.stdout:
            raise RuntimeError(f"Child bridge {self.name} stdout unavailable")
        deadline = time.monotonic() + timeout
        fd = self.proc.stdout.fileno()
        while time.monotonic() < deadline:
            remaining = max(0.05, deadline - time.monotonic())
            ready, _, _ = select.select([fd], [], [], remaining)
            if not ready:
                continue
            line = self.proc.stdout.readline()
            if not line:
                err_txt = self.proc.stderr.read() if self.proc.stderr else ""
                raise RuntimeError(f"Child bridge {self.name} exited unexpectedly: {err_txt.strip()}")
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            if obj.get("id") == req_id:
                return obj
        raise TimeoutError(f"Child bridge {self.name} timed out waiting for id={req_id}")

    def call_tool(self, raw_tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        res = self.request("tools/call", {"name": raw_tool_name, "arguments": arguments}, timeout=300.0)
        if "error" in res:
            return {"isError": True, "content": [{"type": "text", "text": json.dumps(res["error"], ensure_ascii=False)}]}
        return res.get("result", {"content": [{"type": "text", "text": ""}]})

    def close(self) -> None:
        if not self.proc:
            return
        try:
            if self.proc.stdin:
                self.proc.stdin.close()
        except Exception:
            pass
        try:
            self.proc.terminate()
            self.proc.wait(timeout=2)
        except Exception:
            try:
                self.proc.kill()
            except Exception:
                pass
        self.proc = None


class OrchestratorGateway:
    """Unified Personal Orchestrator MCP Server."""

    def __init__(self) -> None:
        self.agy_proxy: ChildMcpProxy | None = None
        self.codex_proxy: ChildMcpProxy | None = None
        self.agy_mode: str = "unavailable"
        self.codex_mode: str = "unavailable"
        self.agy_bin = find_bin("agy")
        self.codex_bin = find_bin("codex")
        self.node_bin = find_bin("node")
        self.proxy_route: dict[str, tuple[ChildMcpProxy, str]] = {}
        self.tools: list[dict[str, Any]] = []
        self._init_engines()
        self._build_tool_catalog()

    def _init_engines(self) -> None:
        clean_path = build_clean_path()

        # 1. Antigravity engine: prefer installed bridge, fallback to direct agy CLI
        agy_dist = Path.home() / ".local" / "share" / "mcp-bridges" / "antigravity-bridge-workbuddy" / "dist" / "index.js"
        if self.node_bin and self.agy_bin and agy_dist.is_file():
            proxy = ChildMcpProxy(
                "antigravity-bridge",
                self.node_bin,
                [str(agy_dist)],
                {"AGY_PATH": self.agy_bin, "PATH": clean_path},
            )
            if proxy.start():
                self.agy_proxy = proxy
                self.agy_mode = "bridge"
        if self.agy_mode == "unavailable" and self.agy_bin:
            self.agy_mode = "direct-cli"

        # 2. Codex engine: prefer installed codex-mcp binary, fallback to direct codex CLI
        codex_mcp_bin = Path.home() / ".local" / "bin" / "codex-mcp"
        if self.codex_bin and codex_mcp_bin.is_file() and os.access(codex_mcp_bin, os.X_OK):
            proxy = ChildMcpProxy(
                "codex-mcp",
                str(codex_mcp_bin),
                [],
                {
                    "CODEX_BIN": self.codex_bin,
                    "CODEX_MCP_IGNORE_USER_CONFIG": "1",
                    "PATH": clean_path,
                },
            )
            if proxy.start():
                self.codex_proxy = proxy
                self.codex_mode = "bridge"
        if self.codex_mode == "unavailable" and self.codex_bin:
            self.codex_mode = "direct-cli"

    def _build_tool_catalog(self) -> None:
        tag = "[Personal Orchestrator 专用]"
        self.tools = [
            {
                "name": "orch_bootstrap_context",
                "description": f"{tag} 新会话首选调用：一次性加载用户核心画像(profile.md)、近期习惯(habits.md)、编排规则摘要与当前可用子引擎状态。",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "include_protocol": {"type": "boolean", "description": "是否一并返回完整 PROTOCOL.md（默认 false，按需开启以省上下文）"}
                    },
                },
            },
            {
                "name": "orch_memory_search",
                "description": f"{tag} 在用户的个人灵魂目录中跨 profile / habits / decisions / episodes 检索关键词。",
                "inputSchema": {
                    "type": "object",
                    "properties": {"keyword": {"type": "string", "description": "要搜索的关键词"}},
                    "required": ["keyword"],
                },
            },
            {
                "name": "orch_memory_add_habit",
                "description": f"{tag} 将跨机器可复用的用户习惯或避坑经验写入用户灵魂目录的 memory/habits.md 并记入进化日志（禁止仅写入宿主私有记忆）。",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "category": {"type": "string", "description": "分类：编排与调度 / 编码与工程 / 表达与交付 / 避坑与禁忌"},
                        "text": {"type": "string", "description": "简洁明确的一句话习惯或避坑规则"},
                        "reason": {"type": "string", "description": "触发原因（可选）"},
                    },
                    "required": ["category", "text"],
                },
            },
            {
                "name": "orch_memory_log_decision",
                "description": f"{tag} 向用户灵魂目录的 memory/decisions.jsonl 记录一条结构化决策或用户纠正。",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "domain": {"type": "string", "description": "领域标签，如 orchestration / coding / writing"},
                        "rule": {"type": "string", "description": "确立的新规则或决策结论"},
                        "trigger": {"type": "string", "description": "触发背景或用户原话要点"},
                        "confidence": {"type": "string", "enum": ["high", "med", "low"], "default": "high"},
                    },
                    "required": ["domain", "rule", "trigger"],
                },
            },
            {
                "name": "orch_health",
                "description": f"{tag} 检查当前灵魂目录路径、记忆规模与 Antigravity/Codex 双引擎挂载模式（bridge / direct-cli / unavailable）。",
                "inputSchema": {"type": "object", "properties": {}},
            },
        ]

        # Register Antigravity tools
        if self.agy_proxy:
            for t in self.agy_proxy.tools:
                raw_name = t["name"]
                pub_name = f"orch_agy_{raw_name}"
                self.proxy_route[pub_name] = (self.agy_proxy, raw_name)
                self.tools.append(
                    {
                        "name": pub_name,
                        "description": f"{tag} [Antigravity] {t.get('description', '')}".strip(),
                        "inputSchema": t.get("inputSchema", {"type": "object", "properties": {}}),
                    }
                )
        elif self.agy_mode == "direct-cli":
            self.tools.extend(
                [
                    {
                        "name": "orch_agy_list_models",
                        "description": f"{tag} [Antigravity CLI 降级模式] 列出当前电脑登录的 agy 可用模型。",
                        "inputSchema": {"type": "object", "properties": {}},
                    },
                    {
                        "name": "orch_agy_run",
                        "description": f"{tag} [Antigravity CLI 降级模式] 直接调用本机 agy --print 执行一次性只读或任务推理。",
                        "inputSchema": {
                            "type": "object",
                            "properties": {
                                "prompt": {"type": "string"},
                                "model": {"type": "string", "description": "可选模型名"},
                            },
                            "required": ["prompt"],
                        },
                    },
                ]
            )

        # Register Codex tools
        if self.codex_proxy:
            for t in self.codex_proxy.tools:
                raw_name = t["name"]
                pub_name = f"orch_{raw_name}" if raw_name.startswith("codex_") else f"orch_codex_{raw_name}"
                self.proxy_route[pub_name] = (self.codex_proxy, raw_name)
                self.tools.append(
                    {
                        "name": pub_name,
                        "description": f"{tag} [Codex] {t.get('description', '')}".strip(),
                        "inputSchema": t.get("inputSchema", {"type": "object", "properties": {}}),
                    }
                )
        elif self.codex_mode == "direct-cli":
            self.tools.append(
                {
                    "name": "orch_codex_run",
                    "description": f"{tag} [Codex CLI 降级模式] 直接调用本机 codex exec 执行沙盒任务。",
                    "inputSchema": {
                        "type": "object",
                        "properties": {
                            "prompt": {"type": "string"},
                            "cwd": {"type": "string", "description": "工作目录，默认当前灵魂目录"},
                            "sandbox": {"type": "string", "enum": ["read-only", "workspace-write"], "default": "read-only"},
                            "model": {"type": "string", "description": "可选模型名"},
                        },
                        "required": ["prompt"],
                    },
                }
            )

    def handle_call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        # Proxy route first
        if name in self.proxy_route:
            proxy, raw_name = self.proxy_route[name]
            return proxy.call_tool(raw_name, arguments)

        # Native tools
        if name == "orch_bootstrap_context":
            return self._text_result(self._tool_bootstrap_context(bool(arguments.get("include_protocol", False))))
        if name == "orch_memory_search":
            return self._run_memory_ctl(["search", str(arguments.get("keyword", ""))])
        if name == "orch_memory_add_habit":
            cmd = [
                "add-habit",
                "--category",
                str(arguments["category"]),
                "--text",
                str(arguments["text"]),
            ]
            if arguments.get("reason"):
                cmd.extend(["--reason", str(arguments["reason"])])
            return self._run_memory_ctl(cmd)
        if name == "orch_memory_log_decision":
            cmd = [
                "log-decision",
                "--domain",
                str(arguments["domain"]),
                "--rule",
                str(arguments["rule"]),
                "--trigger",
                str(arguments["trigger"]),
                "--confidence",
                str(arguments.get("confidence", "high")),
            ]
            return self._run_memory_ctl(cmd)
        if name == "orch_health":
            return self._text_result(self._tool_health())

        # Direct CLI fallbacks (for borrowed computers without local bridges)
        if name == "orch_agy_list_models" and self.agy_bin:
            return self._run_direct_cmd([self.agy_bin, "models"], timeout=25)
        if name == "orch_agy_run" and self.agy_bin:
            cmd = [self.agy_bin, "--print", "--disable-slash-commands"]
            if arguments.get("model"):
                cmd.extend(["--model", str(arguments["model"])])
            cmd.append(str(arguments["prompt"]))
            return self._run_direct_cmd(cmd, timeout=180)
        if name == "orch_codex_run" and self.codex_bin:
            cwd = str(arguments.get("cwd") or ORCH_HOME)
            sandbox = str(arguments.get("sandbox") or "read-only")
            cmd = [self.codex_bin, "exec", "--sandbox", sandbox, "--skip-git-repo-check", "-C", cwd]
            if arguments.get("model"):
                cmd.extend(["--model", str(arguments["model"])])
            cmd.append(str(arguments["prompt"]))
            return self._run_direct_cmd(cmd, timeout=180)

        return {"isError": True, "content": [{"type": "text", "text": f"Unknown tool: {name}"}]}

    def _tool_bootstrap_context(self, include_protocol: bool) -> str:
        profile = PROFILE_PATH.read_text(encoding="utf-8").strip() if PROFILE_PATH.is_file() else "(missing profile.md)"
        habits = HABITS_PATH.read_text(encoding="utf-8").strip() if HABITS_PATH.is_file() else "(missing habits.md)"
        parts = [
            f"=== PERSONAL ORCHESTRATOR HOME: {ORCH_HOME} ===",
            f"Engines: antigravity={self.agy_mode}, codex={self.codex_mode}",
            "",
            profile,
            "",
            habits,
        ]
        if include_protocol and PROTOCOL_PATH.is_file():
            parts.extend(["", PROTOCOL_PATH.read_text(encoding="utf-8").strip()])
        else:
            parts.append(f"\n(完整编排手册路径: {PROTOCOL_PATH}；如需查看请传 include_protocol=true)")
        return "\n".join(parts)

    def _tool_health(self) -> str:
        profile_lines = len(PROFILE_PATH.read_text(encoding="utf-8").splitlines()) if PROFILE_PATH.is_file() else 0
        habit_items = (
            sum(1 for ln in HABITS_PATH.read_text(encoding="utf-8").splitlines() if ln.lstrip().startswith("- "))
            if HABITS_PATH.is_file()
            else 0
        )
        decision_items = (
            sum(1 for ln in DECISIONS_PATH.read_text(encoding="utf-8").splitlines() if ln.strip())
            if DECISIONS_PATH.is_file()
            else 0
        )
        info = {
            "orchestrator_home": str(ORCH_HOME),
            "engines": {"antigravity": self.agy_mode, "codex": self.codex_mode},
            "memory": {
                "profile_lines": profile_lines,
                "habit_items": habit_items,
                "decision_items": decision_items,
            },
            "exposed_tool_count": len(self.tools),
            "timestamp": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        }
        return json.dumps(info, indent=2, ensure_ascii=False)

    def _run_memory_ctl(self, args: list[str]) -> dict[str, Any]:
        script = ORCH_HOME / "scripts" / "memory_ctl.py"
        return self._run_direct_cmd([sys.executable, str(script), *args], timeout=20)

    def _run_direct_cmd(self, cmd: list[str], timeout: int = 60) -> dict[str, Any]:
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
            out = (proc.stdout or "").strip()
            err = (proc.stderr or "").strip()
            combined = out if out else err
            if proc.returncode != 0:
                return {"isError": True, "content": [{"type": "text", "text": f"exit={proc.returncode}\n{combined}"}]}
            return self._text_result(combined)
        except Exception as exc:
            return {"isError": True, "content": [{"type": "text", "text": str(exc)}]}

    @staticmethod
    def _text_result(text: str) -> dict[str, Any]:
        return {"content": [{"type": "text", "text": text}]}

    def close(self) -> None:
        if self.agy_proxy:
            self.agy_proxy.close()
        if self.codex_proxy:
            self.codex_proxy.close()


def send_json(obj: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def main() -> int:
    gw = OrchestratorGateway()
    atexit.register(gw.close)

    def _handle_sig(_signum: int, _frame: Any) -> None:
        gw.close()
        sys.exit(0)

    signal.signal(signal.SIGTERM, _handle_sig)
    signal.signal(signal.SIGINT, _handle_sig)

    instructions = (
        f"[Personal Orchestrator 专用 MCP] 本连接器独立承载用户的长期个人 Agent 灵魂（目录：{ORCH_HOME}），"
        "与宿主其他环境隔离。新会话请优先调用 orch_bootstrap_context 读取用户画像与习惯；"
        "沉淀跨机器习惯或避坑经验必须调用 orch_memory_add_habit / orch_memory_log_decision，"
        "切勿仅写入宿主私有记忆。调度外部子代理统一使用本 MCP 提供的 orch_agy_* 与 orch_codex_* 工具。"
    )

    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue

        req_id = msg.get("id")
        method = msg.get("method", "")
        params = msg.get("params") or {}

        # Notifications (no id) require no response
        if req_id is None:
            continue

        try:
            if method == "initialize":
                send_json(
                    {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {
                            "protocolVersion": "2024-11-05",
                            "capabilities": {"tools": {}},
                            "serverInfo": {"name": "my-orchestrator", "version": "2.0.0"},
                            "instructions": instructions,
                        },
                    }
                )
            elif method == "ping":
                send_json({"jsonrpc": "2.0", "id": req_id, "result": {}})
            elif method == "tools/list":
                send_json({"jsonrpc": "2.0", "id": req_id, "result": {"tools": gw.tools}})
            elif method == "tools/call":
                tool_name = str(params.get("name", ""))
                tool_args = params.get("arguments") or {}
                result = gw.handle_call(tool_name, tool_args)
                send_json({"jsonrpc": "2.0", "id": req_id, "result": result})
            else:
                send_json(
                    {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "error": {"code": -32601, "message": f"Method not found: {method}"},
                    }
                )
        except Exception as exc:
            send_json(
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32603, "message": str(exc)},
                }
            )

    gw.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
