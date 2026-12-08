#!/usr/bin/env python3
"""orch-sync: Conflict-free semantic memory merge & cloud Git sync for Personal Orchestrator."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ORCH_HOME = Path(__file__).resolve().parent.parent


def run_git(args: list[str], cwd: Path = ORCH_HOME, check: bool = False) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, check=check)


def parse_habits(text: str) -> tuple[list[str], dict[str, list[str]], list[str]]:
    """Parse habits.md into (preamble_lines, {category: [bullet_lines]}, category_order)."""
    preamble: list[str] = []
    sections: dict[str, list[str]] = {}
    order: list[str] = []
    current: str | None = None

    for line in text.splitlines():
        if line.startswith("## "):
            current = line[3:].strip()
            if current not in sections:
                sections[current] = []
                order.append(current)
        elif current is None:
            preamble.append(line)
        else:
            if line.strip():
                sections[current].append(line.rstrip())
    return preamble, sections, order


def normalize_habit_key(line: str) -> str:
    """Strip leading '- [YYYY-MM-DD] ' to dedup semantically identical habits."""
    return re.sub(r"^-\s*(\[\d{4}-\d{2}-\d{2}\]\s*)?", "", line.strip()).strip()


def merge_habits_files(local_path: Path, other_path: Path) -> int:
    if not other_path.is_file():
        return 0
    local_text = local_path.read_text(encoding="utf-8") if local_path.is_file() else "# User Habits\n"
    other_text = other_path.read_text(encoding="utf-8")

    preamble, sec_a, order_a = parse_habits(local_text)
    _, sec_b, order_b = parse_habits(other_text)

    added = 0
    for cat in order_b:
        if cat not in sec_a:
            sec_a[cat] = []
            order_a.append(cat)
        existing_keys = {normalize_habit_key(x) for x in sec_a[cat]}
        for item in sec_b[cat]:
            key = normalize_habit_key(item)
            if key and key not in existing_keys:
                sec_a[cat].append(item)
                existing_keys.add(key)
                added += 1

    if added > 0:
        out: list[str] = []
        while preamble and not preamble[-1].strip():
            preamble.pop()
        out.extend(preamble)
        for cat in order_a:
            out.append("")
            out.append(f"## {cat}")
            out.extend(sec_a[cat])
        local_path.write_text("\n".join(out).rstrip() + "\n", encoding="utf-8")
    return added


def merge_decisions_files(local_path: Path, other_path: Path) -> int:
    if not other_path.is_file():
        return 0
    records: list[dict] = []
    seen: set[tuple[str, str, str]] = set()
    initial_count = 0

    for idx, p in enumerate((local_path, other_path)):
        if not p.is_file():
            continue
        for raw in p.read_text(encoding="utf-8").splitlines():
            raw = raw.strip()
            if not raw:
                continue
            try:
                obj = json.loads(raw)
            except json.JSONDecodeError:
                continue
            key = (str(obj.get("domain", "")), str(obj.get("rule", "")), str(obj.get("trigger", "")))
            if key not in seen:
                seen.add(key)
                records.append(obj)
                if idx == 0:
                    initial_count += 1

    added = len(records) - initial_count
    if added > 0:
        records.sort(key=lambda r: str(r.get("ts", "")))
        local_path.write_text(
            "\n".join(json.dumps(r, ensure_ascii=False) for r in records) + "\n",
            encoding="utf-8",
        )
    return added


def merge_changelog_files(local_path: Path, other_path: Path) -> int:
    if not other_path.is_file():
        return 0
    local_lines = local_path.read_text(encoding="utf-8").splitlines() if local_path.is_file() else []
    other_lines = other_path.read_text(encoding="utf-8").splitlines()

    header: list[str] = []
    rows: list[str] = []
    seen: set[str] = set()

    def is_data_row(ln: str) -> bool:
        return bool(re.match(r"^\|\s*\d{4}-\d{2}-\d{2}\s*\|", ln.strip()))

    for ln in local_lines:
        if is_data_row(ln):
            s = ln.strip()
            if s not in seen:
                seen.add(s)
                rows.append(s)
        elif not rows:
            header.append(ln)

    initial = len(rows)
    for ln in other_lines:
        if is_data_row(ln):
            s = ln.strip()
            if s not in seen:
                seen.add(s)
                rows.append(s)

    added = len(rows) - initial
    if added > 0:
        rows.sort()
        local_path.write_text("\n".join(header + rows).rstrip() + "\n", encoding="utf-8")
    return added


def merge_episodes_dir(local_dir: Path, other_dir: Path) -> int:
    if not other_dir.is_dir():
        return 0
    local_dir.mkdir(parents=True, exist_ok=True)
    added = 0
    today = dt.datetime.now().strftime("%Y%m%d")
    for src in sorted(other_dir.glob("*.md")):
        dst = local_dir / src.name
        if not dst.exists():
            shutil.copy2(src, dst)
            added += 1
        elif dst.read_text(encoding="utf-8") != src.read_text(encoding="utf-8"):
            conflict = local_dir / f"{src.stem}.conflict-{today}{src.suffix}"
            if not conflict.exists():
                shutil.copy2(src, conflict)
                added += 1
    return added


def semantic_merge_from(src_dir: Path, dst_dir: Path) -> dict[str, int]:
    return {
        "habits_added": merge_habits_files(dst_dir / "memory" / "habits.md", src_dir / "memory" / "habits.md"),
        "decisions_added": merge_decisions_files(dst_dir / "memory" / "decisions.jsonl", src_dir / "memory" / "decisions.jsonl"),
        "changelog_added": merge_changelog_files(dst_dir / "evolution" / "changelog.md", src_dir / "evolution" / "changelog.md"),
        "episodes_added": merge_episodes_dir(dst_dir / "memory" / "episodes", src_dir / "memory" / "episodes"),
    }


def cmd_merge(args: argparse.Namespace) -> int:
    other = Path(args.other_dir).expanduser().resolve()
    if not (other / "memory").is_dir():
        print(f"[orch-sync] ERROR: '{other}' 不是有效的 Orchestrator 目录", file=sys.stderr)
        return 1

    into_local = semantic_merge_from(other, ORCH_HOME)
    result: dict = {"merged_into_local": into_local}
    if args.bidirectional:
        into_other = semantic_merge_from(ORCH_HOME, other)
        result["merged_into_other"] = into_other

    # Warn if core profile differs
    p_local = ORCH_HOME / "memory" / "profile.md"
    p_other = other / "memory" / "profile.md"
    if p_local.is_file() and p_other.is_file() and p_local.read_text(encoding="utf-8") != p_other.read_text(encoding="utf-8"):
        result["warning"] = "memory/profile.md 两端存在差异，为安全起见未自动覆盖，请人工 diff 核对。"

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


def has_remote() -> str | None:
    proc = run_git(["remote", "get-url", "origin"])
    return proc.stdout.strip() if proc.returncode == 0 and proc.stdout.strip() else None


def cmd_status(_: argparse.Namespace) -> int:
    remote = has_remote()
    st = run_git(["status", "--short"]).stdout.strip()
    print(
        json.dumps(
            {
                "orchestrator_home": str(ORCH_HOME),
                "cloud_remote": remote or "(未绑定，运行 git -C <目录> remote add origin <私有仓库URL>)",
                "local_changes": st.splitlines() if st else [],
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


def cmd_pull(_: argparse.Namespace) -> int:
    if not has_remote():
        print("[orch-sync] 尚未绑定云端 Git 仓库（origin）。请先按 README 绑定私有仓库。", file=sys.stderr)
        return 1

    # Snapshot local memory before pull so pull NEVER loses or conflicts on memory
    with tempfile.TemporaryDirectory() as tmp:
        snap = Path(tmp) / "snap"
        shutil.copytree(ORCH_HOME / "memory", snap / "memory")
        shutil.copytree(ORCH_HOME / "evolution", snap / "evolution")

        run_git(["checkout", "--", "memory/habits.md", "memory/decisions.jsonl", "evolution/changelog.md"])
        pull_res = run_git(["pull", "--rebase", "origin", "HEAD"])
        merged = semantic_merge_from(snap, ORCH_HOME)

        if pull_res.returncode != 0:
            print(f"[orch-sync] git pull 失败：{pull_res.stderr.strip()}", file=sys.stderr)
            return 1
        print(f"[orch-sync] 云端拉取成功，并完成无冲突记忆合并：{json.dumps(merged, ensure_ascii=False)}")
    return 0


def cmd_push(args: argparse.Namespace) -> int:
    if not has_remote():
        print("[orch-sync] 尚未绑定云端 Git 仓库（origin）。请先按 README 绑定私有仓库。", file=sys.stderr)
        return 1

    # Pull + semantic merge first
    if cmd_pull(args) != 0:
        return 1

    status = run_git(["status", "--porcelain"]).stdout.strip()
    if not status:
        print("[orch-sync] 本地与云端已完全同步，无需推送。")
        return 0

    run_git(["add", "memory/", "evolution/"])
    if args.all:
        run_git(["add", "-A"])

    staged = run_git(["diff", "--cached", "--name-only"]).stdout.strip()
    if not staged:
        print("[orch-sync] 没有需要提交的记忆变更（如需提交全部文件请加 --all）。")
        return 0

    commit_res = run_git(["commit", "-m", args.message])
    if commit_res.returncode != 0:
        print(f"[orch-sync] commit 失败：{commit_res.stderr.strip()}", file=sys.stderr)
        return 1

    push_res = run_git(["push", "-u", "origin", "HEAD"])
    if push_res.returncode != 0:
        print(f"[orch-sync] push 失败：{push_res.stderr.strip()}", file=sys.stderr)
        return 1

    print(f"[orch-sync] 已成功推送至云端：{staged.splitlines()}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="orch-sync", description="Semantic memory merge & cloud Git sync")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_m = sub.add_parser("merge", help="Semantically merge memory from another Orchestrator directory")
    p_m.add_argument("other_dir", help="Path to another Orchestrator copy (e.g. USB or backup)")
    p_m.add_argument("--bidirectional", action="store_true", help="Also merge local new memories back into other_dir")
    p_m.set_defaults(func=cmd_merge)

    p_st = sub.add_parser("status", help="Show cloud remote and local change status")
    p_st.set_defaults(func=cmd_status)

    p_pull = sub.add_parser("pull", help="Pull from cloud Git repo and semantically merge local memories")
    p_pull.set_defaults(func=cmd_pull)

    p_push = sub.add_parser("push", help="Pull, merge, commit memory changes, and push to cloud Git repo")
    p_push.add_argument("-m", "--message", default="chore(memory): sync personal orchestrator")
    p_push.add_argument("--all", action="store_true", help="Include core/ and scripts/ changes in addition to memory/")
    p_push.set_defaults(func=cmd_push)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
