#!/usr/bin/env python3
"""Idempotently inject core/ENTRY.md into ~/.workbuddy/CODEBUDDY.md without touching other blocks."""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

ORCH_HOME = Path(__file__).resolve().parent.parent


def main() -> int:
    manifest = json.loads((ORCH_HOME / "manifest.json").read_text(encoding="utf-8"))
    wb_cfg = manifest["workbuddy"]
    wb_dir = Path(os.path.expanduser(wb_cfg["config_dir"]))
    wb_dir.mkdir(parents=True, exist_ok=True)
    target = wb_dir / wb_cfg["entry_file"]

    begin = wb_cfg["entry_marker_begin"]
    end = wb_cfg["entry_marker_end"]

    entry_template = (ORCH_HOME / "core" / "ENTRY.md").read_text(encoding="utf-8").strip()
    rendered = entry_template.replace("{{ORCHESTRATOR_HOME}}", str(ORCH_HOME))
    block = f"{begin}\n{rendered}\n{end}"

    if target.exists():
        existing = target.read_text(encoding="utf-8")
        pattern = re.compile(re.escape(begin) + r".*?" + re.escape(end), re.DOTALL)
        if pattern.search(existing):
            updated = pattern.sub(lambda _: block, existing, count=1)
        else:
            sep = "\n\n" if existing.strip() else ""
            updated = existing.rstrip() + sep + block + "\n"
    else:
        updated = block + "\n"

    if not updated.endswith("\n"):
        updated += "\n"

    tmp = target.with_suffix(".md.tmp")
    tmp.write_text(updated, encoding="utf-8")
    tmp.replace(target)
    print(f"[inject_entry] Updated {target} (ORCHESTRATOR_HOME={ORCH_HOME})")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"[inject_entry] ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
