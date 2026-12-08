#!/usr/bin/env bash
set -euo pipefail

# One-command bootstrap for your own computer (macOS / Linux).
# Usage:
#   ./bootstrap.sh           # Idempotent install & mount single `my-orchestrator` MCP
#   ./bootstrap.sh --update  # Pull & rebuild underlying backend bridges

UPDATE_MODE=0
if [[ "${1:-}" == "--update" ]]; then
  UPDATE_MODE=1
fi

ORCH_HOME="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

echo "=========================================="
echo " Personal Orchestrator Bootstrap (v2)"
echo " Home: $ORCH_HOME"
echo "=========================================="

# 1. Check required base tools
for cmd in python3 git curl tar; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "[ERROR] Required command not found: $cmd" >&2
    exit 1
  fi
done

# 2. Detect OS/Arch
OS_RAW="$(uname -s | tr '[:upper:]' '[:lower:]')"
ARCH_RAW="$(uname -m)"
case "$ARCH_RAW" in
  arm64|aarch64) ARCH="arm64" ;;
  x86_64|amd64)  ARCH="amd64" ;;
  *) echo "[ERROR] Unsupported architecture: $ARCH_RAW" >&2; exit 1 ;;
esac
PLATFORM="${OS_RAW}-${ARCH}"
echo "[info] Platform: $PLATFORM"

# 3. Ensure portable capsule is a git repo (no commits created)
if [[ ! -d "$ORCH_HOME/.git" ]]; then
  git -C "$ORCH_HOME" init -q
  echo "[init] Initialized git repo in $ORCH_HOME"
fi

mkdir -p "$HOME/.local/bin" "$HOME/.local/share/mcp-bridges"

# 4. Install backend Antigravity bridge (if node + agy exist)
if command -v node >/dev/null 2>&1 && command -v agy >/dev/null 2>&1; then
  AGY_BRIDGE_DIR="$HOME/.local/share/mcp-bridges/antigravity-bridge-workbuddy"
  AGY_BRIDGE_REPO="https://github.com/Stemmaker/antigravity-bridge-workbuddy.git"
  if [[ ! -d "$AGY_BRIDGE_DIR/.git" ]]; then
    echo "[install] Installing antigravity-bridge backend..."
    git clone --depth 1 "$AGY_BRIDGE_REPO" "$AGY_BRIDGE_DIR"
    (cd "$AGY_BRIDGE_DIR" && npm ci && npm run build)
  elif [[ "$UPDATE_MODE" -eq 1 || ! -f "$AGY_BRIDGE_DIR/dist/index.js" ]]; then
    echo "[update] Rebuilding antigravity-bridge backend..."
    (cd "$AGY_BRIDGE_DIR" && git pull --ff-only && npm ci && npm run build)
  else
    echo "[skip] antigravity-bridge backend ready"
  fi
else
  echo "[warn] node or agy not found; my-orchestrator will skip/fallback Antigravity engine"
fi

# 5. Install backend codex-mcp binary (if codex exists)
if command -v codex >/dev/null 2>&1; then
  CODEX_MCP_BIN="$HOME/.local/bin/codex-mcp"
  CODEX_MCP_VER="v0.1.0"
  CODEX_MCP_URL="https://github.com/buerka/codex-mcp/releases/download/${CODEX_MCP_VER}/codex-mcp-0.1.0-${PLATFORM}.tar.gz"
  if [[ ! -x "$CODEX_MCP_BIN" || "$UPDATE_MODE" -eq 1 ]]; then
    echo "[install] Downloading codex-mcp backend (${CODEX_MCP_VER}, ${PLATFORM})..."
    TMP_DIR="$(mktemp -d)"
    trap 'rm -rf "$TMP_DIR"' EXIT
    curl -fsSL "$CODEX_MCP_URL" -o "$TMP_DIR/codex-mcp.tar.gz"
    tar -xzf "$TMP_DIR/codex-mcp.tar.gz" -C "$TMP_DIR"
    FOUND_BIN="$(find "$TMP_DIR" -type f -name "codex-mcp*" ! -name "*.tar.gz" | head -n 1)"
    if [[ -z "$FOUND_BIN" ]]; then
      echo "[ERROR] codex-mcp binary not found inside archive" >&2
      exit 1
    fi
    install -m 0755 "$FOUND_BIN" "$CODEX_MCP_BIN"
  else
    echo "[skip] codex-mcp backend ready"
  fi
else
  echo "[warn] codex not found; my-orchestrator will skip Codex engine"
fi

# 6. Register single unified `my-orchestrator` MCP & inject CODEBUDDY.md entry
python3 "$ORCH_HOME/scripts/render_mcp.py"
python3 "$ORCH_HOME/scripts/inject_entry.py"

# 7. Link clean global CLIs
chmod +x "$ORCH_HOME/bootstrap.sh" \
         "$ORCH_HOME/roam.py" \
         "$ORCH_HOME/scripts/orchestrator_mcp.py" \
         "$ORCH_HOME/scripts/orch-doctor.py" \
         "$ORCH_HOME/scripts/memory_ctl.py" \
         "$ORCH_HOME/scripts/sync_capsule.py" \
         "$ORCH_HOME/scripts/render_mcp.py" \
         "$ORCH_HOME/scripts/inject_entry.py"

ln -sf "$ORCH_HOME/scripts/orch-doctor.py" "$HOME/.local/bin/orch-doctor"
ln -sf "$ORCH_HOME/scripts/memory_ctl.py" "$HOME/.local/bin/orch-mem"
ln -sf "$ORCH_HOME/scripts/sync_capsule.py" "$HOME/.local/bin/orch-sync"
echo "[link] Ready: orch-doctor, orch-mem, orch-sync"

# 8. Run health check
echo ""
"$HOME/.local/bin/orch-doctor"
