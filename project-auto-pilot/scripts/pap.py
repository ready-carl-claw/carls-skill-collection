#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


CANONICAL_FILES = ["PRD.md", "Plan.md", "progress.md", "TODO.md", "User-Steer.md", ".pap.json"]
PRESET_MINUTES = {
    "default": 10,
    "slow": 20,
    "aggressive": 5,
}


def now_utc_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def now_utc_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug or "project"


@dataclass
class ProjectPaths:
    base_dir: Path
    project_name: str

    @property
    def root(self) -> Path:
        return self.base_dir / f"[PAP]{self.project_name}"

    @property
    def slug(self) -> str:
        return slugify(self.project_name)


def default_texts(project_name: str) -> dict[str, str]:
    return {
        "PRD.md": f"# {project_name} PRD\n\n## Goal\n- TODO\n\n## Requirements\n- TODO\n\n## Success Criteria\n- TODO\n",
        "Plan.md": f"# {project_name} Plan\n\n## Current Design\n- TODO\n\n## Execution Sequence\n1. TODO\n\n## Dependencies\n- TODO\n\n## Validation Plan\n- TODO\n",
        "progress.md": f"# {project_name} Progress\n\n## Current Status\n- TODO\n\n## Completed\n- None yet\n\n## In Progress\n- None yet\n\n## Blockers\n- None\n",
        "TODO.md": f"# {project_name} TODO\n\n> Keep at most 5 active items.\n\n- [ ] TODO\n",
        "User-Steer.md": f"# {project_name} User Steer\n\n## Active Log\n",
    }


def build_state(paths: ProjectPaths, cadence_preset: str, cadence_minutes: int | None = None) -> dict[str, Any]:
    minutes = cadence_minutes if cadence_minutes is not None else PRESET_MINUTES[cadence_preset]
    timestamp = now_utc_iso()
    return {
        "projectName": paths.project_name,
        "projectSlug": paths.slug,
        "projectRoot": str(paths.root.resolve()),
        "autopilotEnabled": False,
        "cadencePreset": cadence_preset,
        "cadenceMinutes": minutes,
        "cronJobId": None,
        "papCategoryName": "PAP",
        "papChannelName": f"{paths.slug}-pap",
        "papChannelId": None,
        "runCount": 0,
        "todosClearedCount": 0,
        "userSteersFulfilledCount": 0,
        "lastRunAt": None,
        "lastRunResult": None,
        "lastBlockers": [],
        "createdAt": timestamp,
        "updatedAt": timestamp,
    }


def write_if_missing(path: Path, content: str, force: bool = False) -> None:
    if force or not path.exists() or not path.read_text(encoding="utf-8").strip():
        path.write_text(content, encoding="utf-8")


def load_state(project_root: Path) -> dict[str, Any]:
    state_path = project_root / ".pap.json"
    if not state_path.exists():
        raise SystemExit(f"Missing state file: {state_path}")
    return json.loads(state_path.read_text(encoding="utf-8"))


def save_state(project_root: Path, state: dict[str, Any]) -> None:
    state["updatedAt"] = now_utc_iso()
    (project_root / ".pap.json").write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def count_active_todos(todo_text: str) -> int:
    return len(re.findall(r"^\s*- \[ \] ", todo_text, flags=re.MULTILINE))


def print_json(data: dict[str, Any]) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=False))


def cmd_init(args: argparse.Namespace) -> int:
    base_dir = Path(args.base_dir).expanduser().resolve()
    base_dir.mkdir(parents=True, exist_ok=True)
    paths = ProjectPaths(base_dir=base_dir, project_name=args.project_name)
    paths.root.mkdir(parents=True, exist_ok=True)

    for name, content in default_texts(args.project_name).items():
        write_if_missing(paths.root / name, content, force=args.force)

    state_path = paths.root / ".pap.json"
    if args.force or not state_path.exists():
        save_state(paths.root, build_state(paths, args.cadence_preset, args.cadence_minutes))

    todo_count = count_active_todos((paths.root / "TODO.md").read_text(encoding="utf-8"))

    result = {
        "projectRoot": str(paths.root),
        "projectSlug": paths.slug,
        "papChannelName": f"{paths.slug}-pap",
        "canonicalFiles": CANONICAL_FILES,
        "activeTodoCount": todo_count,
        "papCompatible": all((paths.root / name).exists() for name in CANONICAL_FILES),
    }
    print_json(result)
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    project_root = Path(args.project_root).expanduser().resolve()
    state = load_state(project_root)
    todo_text = (project_root / "TODO.md").read_text(encoding="utf-8") if (project_root / "TODO.md").exists() else ""
    steer_text = (project_root / "User-Steer.md").read_text(encoding="utf-8") if (project_root / "User-Steer.md").exists() else ""
    active_steers = [
        line.strip()
        for line in steer_text.splitlines()
        if line.strip().startswith("-") and "[done]" not in line
    ]
    result = {
        "projectName": state.get("projectName"),
        "projectRoot": str(project_root),
        "autopilotEnabled": state.get("autopilotEnabled"),
        "cadencePreset": state.get("cadencePreset"),
        "cadenceMinutes": state.get("cadenceMinutes"),
        "cronJobId": state.get("cronJobId"),
        "runCount": state.get("runCount", 0),
        "todosClearedCount": state.get("todosClearedCount", 0),
        "userSteersFulfilledCount": state.get("userSteersFulfilledCount", 0),
        "lastRunAt": state.get("lastRunAt"),
        "lastRunResult": state.get("lastRunResult"),
        "lastBlockers": state.get("lastBlockers", []),
        "activeTodoCount": count_active_todos(todo_text),
        "activeSteerCount": len(active_steers),
        "activeSteers": active_steers[:5],
        "papChannelName": state.get("papChannelName"),
        "papChannelId": state.get("papChannelId"),
    }
    print_json(result)
    return 0


def cmd_steer(args: argparse.Namespace) -> int:
    project_root = Path(args.project_root).expanduser().resolve()
    steer_path = project_root / "User-Steer.md"
    if not steer_path.exists():
        raise SystemExit(f"Missing steer file: {steer_path}")
    current = steer_path.read_text(encoding="utf-8")
    if current and not current.endswith("\n"):
        current += "\n"
    current += f"- [{now_utc_stamp()}] {args.text.strip()}\n"
    steer_path.write_text(current, encoding="utf-8")
    print_json({"projectRoot": str(project_root), "appended": True, "timestamp": now_utc_stamp()})
    return 0


def cmd_set_runtime(args: argparse.Namespace) -> int:
    project_root = Path(args.project_root).expanduser().resolve()
    state = load_state(project_root)
    if args.autopilot_enabled is not None:
        state["autopilotEnabled"] = args.autopilot_enabled
    if args.cadence_preset:
        state["cadencePreset"] = args.cadence_preset
        state["cadenceMinutes"] = PRESET_MINUTES[args.cadence_preset]
    if args.cadence_minutes is not None:
        state["cadenceMinutes"] = args.cadence_minutes
    if args.cron_job_id is not None:
        state["cronJobId"] = args.cron_job_id
    if args.pap_channel_id is not None:
        state["papChannelId"] = args.pap_channel_id
    if args.pap_channel_name is not None:
        state["papChannelName"] = args.pap_channel_name
    if args.pap_category_name is not None:
        state["papCategoryName"] = args.pap_category_name
    save_state(project_root, state)
    print_json(state)
    return 0


def cmd_record_run(args: argparse.Namespace) -> int:
    project_root = Path(args.project_root).expanduser().resolve()
    state = load_state(project_root)

    if args.require_autopilot_enabled and not state.get("autopilotEnabled", False):
        print_json({
            "projectRoot": str(project_root),
            "skipped": True,
            "reason": "autopilot-disabled",
            "state": state,
        })
        return 0

    if args.expected_cron_job_id is not None and state.get("cronJobId") != args.expected_cron_job_id:
        print_json({
            "projectRoot": str(project_root),
            "skipped": True,
            "reason": "cron-job-id-mismatch",
            "expectedCronJobId": args.expected_cron_job_id,
            "actualCronJobId": state.get("cronJobId"),
            "state": state,
        })
        return 0

    state["runCount"] = int(state.get("runCount", 0)) + 1
    state["lastRunAt"] = args.last_run_at or now_utc_iso()
    state["lastRunResult"] = args.result
    if args.todos_cleared:
        state["todosClearedCount"] = int(state.get("todosClearedCount", 0)) + args.todos_cleared
    if args.steers_fulfilled:
        state["userSteersFulfilledCount"] = int(state.get("userSteersFulfilledCount", 0)) + args.steers_fulfilled
    blockers = [b.strip() for b in (args.blocker or []) if b.strip()]
    state["lastBlockers"] = blockers
    save_state(project_root, state)
    print_json(state)
    return 0


def cmd_stop_runtime(args: argparse.Namespace) -> int:
    project_root = Path(args.project_root).expanduser().resolve()
    state = load_state(project_root)
    state["autopilotEnabled"] = False
    save_state(project_root, state)
    print_json(state)
    return 0


def cmd_clear_runtime(args: argparse.Namespace) -> int:
    project_root = Path(args.project_root).expanduser().resolve()
    state = load_state(project_root)
    state["autopilotEnabled"] = False
    state["cronJobId"] = None
    save_state(project_root, state)
    print_json(state)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Project Auto Pilot helper")
    sub = parser.add_subparsers(dest="command", required=True)

    init_p = sub.add_parser("init", help="Initialize or retrofit a PAP project folder")
    init_p.add_argument("--base-dir", required=True, help="Session base directory that will contain [PAP]<project name>/")
    init_p.add_argument("--project-name", required=True)
    init_p.add_argument("--cadence-preset", choices=sorted(PRESET_MINUTES.keys()), default="default")
    init_p.add_argument("--cadence-minutes", type=int)
    init_p.add_argument("--force", action="store_true", help="Fill missing/default boilerplate even if files already exist")
    init_p.set_defaults(func=cmd_init)

    status_p = sub.add_parser("status", help="Show explicit PAP status from the project folder")
    status_p.add_argument("--project-root", required=True)
    status_p.set_defaults(func=cmd_status)

    steer_p = sub.add_parser("steer", help="Append a new timestamped steer entry")
    steer_p.add_argument("--project-root", required=True)
    steer_p.add_argument("--text", required=True)
    steer_p.set_defaults(func=cmd_steer)

    runtime_p = sub.add_parser("set-runtime", help="Persist live PAP runtime fields such as cron id and channel id")
    runtime_p.add_argument("--project-root", required=True)
    runtime_p.add_argument("--autopilot-enabled", dest="autopilot_enabled", action="store_true")
    runtime_p.add_argument("--autopilot-disabled", dest="autopilot_enabled", action="store_false")
    runtime_p.add_argument("--cadence-preset", choices=sorted(PRESET_MINUTES.keys()))
    runtime_p.add_argument("--cadence-minutes", type=int)
    runtime_p.add_argument("--cron-job-id")
    runtime_p.add_argument("--pap-channel-id")
    runtime_p.add_argument("--pap-channel-name")
    runtime_p.add_argument("--pap-category-name")
    runtime_p.set_defaults(func=cmd_set_runtime, autopilot_enabled=None)

    run_p = sub.add_parser("record-run", help="Update counters and last-run fields after a PAP cycle")
    run_p.add_argument("--project-root", required=True)
    run_p.add_argument("--result", required=True, help="success|partial|blocked|failed")
    run_p.add_argument("--todos-cleared", type=int, default=0)
    run_p.add_argument("--steers-fulfilled", type=int, default=0)
    run_p.add_argument("--blocker", action="append")
    run_p.add_argument("--last-run-at")
    run_p.add_argument("--expected-cron-job-id")
    run_p.add_argument("--require-autopilot-enabled", action="store_true")
    run_p.set_defaults(func=cmd_record_run)

    stop_p = sub.add_parser("stop-runtime", help="Disable autopilot while preserving cron linkage for later resume")
    stop_p.add_argument("--project-root", required=True)
    stop_p.set_defaults(func=cmd_stop_runtime)

    clear_p = sub.add_parser("clear-runtime", help="Disable autopilot and clear cron id while preserving history")
    clear_p.add_argument("--project-root", required=True)
    clear_p.set_defaults(func=cmd_clear_runtime)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
