#!/usr/bin/env python3
"""orch-mem: Portable memory & self-evolution CLI for Personal Agent Orchestrator."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

ORCH_HOME = Path(__file__).resolve().parent.parent
PROFILE_PATH = ORCH_HOME / "memory" / "profile.md"
HABITS_PATH = ORCH_HOME / "memory" / "habits.md"
DECISIONS_PATH = ORCH_HOME / "memory" / "decisions.jsonl"
EPISODES_DIR = ORCH_HOME / "memory" / "episodes"
CHANGELOG_PATH = ORCH_HOME / "evolution" / "changelog.md"


def today_str() -> str:
    return dt.datetime.now().strftime("%Y-%m-%d")


def now_iso() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def append_changelog(change_type: str, summary: str, trigger: str) -> None:
    line = f"| {today_str()} | {change_type} | {summary.replace('|', '/')} | {trigger.replace('|', '/')} |\n"
    with CHANGELOG_PATH.open("a", encoding="utf-8") as f:
        f.write(line)


def cmd_show(args: argparse.Namespace) -> int:
    if args.layer in ("profile", "all"):
        print(PROFILE_PATH.read_text(encoding="utf-8").strip())
    if args.layer == "all":
        print("\n" + "=" * 60 + "\n")
    if args.layer in ("habits", "all"):
        print(HABITS_PATH.read_text(encoding="utf-8").strip())
    return 0


def cmd_add_habit(args: argparse.Namespace) -> int:
    category = args.category.strip()
    text = args.text.strip()
    reason = (args.reason or "日常互动沉淀").strip()
    if not text:
        print("ERROR: --text cannot be empty", file=sys.stderr)
        return 1

    content = HABITS_PATH.read_text(encoding="utf-8")
    if text in content:
        print(f"[orch-mem] Habit already exists (skipped): {text}")
        return 0

    entry = f"- [{today_str()}] {text}"
    header = f"## {category}"
    lines = content.splitlines()
    out: list[str] = []
    inserted = False

    i = 0
    while i < len(lines):
        out.append(lines[i])
        if lines[i].strip() == header:
            # Advance to end of this section
            i += 1
            while i < len(lines) and not lines[i].startswith("## "):
                out.append(lines[i])
                i += 1
            # Remove trailing blank lines inside section before appending
            trailing_blanks = 0
            while out and out[-1].strip() == "":
                out.pop()
                trailing_blanks += 1
            out.append(entry)
            if i < len(lines):
                out.append("")
            inserted = True
            continue
        i += 1

    if not inserted:
        if out and out[-1].strip() != "":
            out.append("")
        out.append(header)
        out.append(entry)

    HABITS_PATH.write_text("\n".join(out) + "\n", encoding="utf-8")
    append_changelog("habit", f"[{category}] {text}", reason)
    print(f"[orch-mem] Added habit under '{category}': {text}")
    return 0


def cmd_log_decision(args: argparse.Namespace) -> int:
    record = {
        "ts": now_iso(),
        "domain": args.domain.strip(),
        "trigger": args.trigger.strip(),
        "rule": args.rule.strip(),
        "confidence": args.confidence,
    }
    with DECISIONS_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    append_changelog("decision", f"[{record['domain']}] {record['rule']}", record["trigger"])
    print(f"[orch-mem] Logged decision in '{record['domain']}': {record['rule']}")
    return 0


def cmd_search(args: argparse.Namespace) -> int:
    kw = args.keyword.lower()
    hits = 0
    targets = [PROFILE_PATH, HABITS_PATH, DECISIONS_PATH]
    if EPISODES_DIR.is_dir():
        targets.extend(sorted(p for p in EPISODES_DIR.glob("*.md")))

    for path in targets:
        if not path.is_file():
            continue
        rel = path.relative_to(ORCH_HOME)
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if kw in line.lower():
                print(f"{rel}:{lineno}: {line}")
                hits += 1

    if hits == 0:
        print(f"[orch-mem] No matches for '{args.keyword}'")
    return 0


def cmd_stats(_: argparse.Namespace) -> int:
    profile_lines = len(PROFILE_PATH.read_text(encoding="utf-8").splitlines()) if PROFILE_PATH.exists() else 0
    habit_items = 0
    if HABITS_PATH.exists():
        habit_items = sum(1 for ln in HABITS_PATH.read_text(encoding="utf-8").splitlines() if ln.lstrip().startswith("- "))
    decision_items = 0
    if DECISIONS_PATH.exists():
        decision_items = sum(1 for ln in DECISIONS_PATH.read_text(encoding="utf-8").splitlines() if ln.strip())
    episodes = len(list(EPISODES_DIR.glob("*.md"))) if EPISODES_DIR.is_dir() else 0

    warnings: list[str] = []
    if profile_lines > 60:
        warnings.append(f"profile.md has {profile_lines} lines (> 60 limit); consider condensing.")
    if habit_items > 80:
        warnings.append(f"habits.md has {habit_items} items (> 80 limit); consider pruning/merging.")

    report = {
        "orchestrator_home": str(ORCH_HOME),
        "profile_lines": profile_lines,
        "habit_items": habit_items,
        "decision_items": decision_items,
        "episode_files": episodes,
        "needs_pruning": bool(warnings),
        "warnings": warnings,
    }
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="orch-mem", description="Personal Agent memory & evolution CLI")
    sub = p.add_subparsers(dest="cmd", required=True)

    s_show = sub.add_parser("show", help="Display profile and/or habits")
    s_show.add_argument("--layer", choices=["profile", "habits", "all"], default="all")
    s_show.set_defaults(func=cmd_show)

    s_add = sub.add_parser("add-habit", help="Append a habit to memory/habits.md")
    s_add.add_argument("--category", required=True, help="Section name in habits.md")
    s_add.add_argument("--text", required=True, help="Concise habit description")
    s_add.add_argument("--reason", default="", help="Why this habit was captured")
    s_add.set_defaults(func=cmd_add_habit)

    s_dec = sub.add_parser("log-decision", help="Append a decision to memory/decisions.jsonl")
    s_dec.add_argument("--domain", required=True)
    s_dec.add_argument("--rule", required=True)
    s_dec.add_argument("--trigger", required=True)
    s_dec.add_argument("--confidence", choices=["high", "med", "low"], default="high")
    s_dec.set_defaults(func=cmd_log_decision)

    s_search = sub.add_parser("search", help="Search across all memory files")
    s_search.add_argument("keyword")
    s_search.set_defaults(func=cmd_search)

    s_stats = sub.add_parser("stats", help="Show memory size and pruning status")
    s_stats.set_defaults(func=cmd_stats)

    return p


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
