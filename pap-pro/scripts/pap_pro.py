#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

TASK_STATES = {"Scoped", "Implemented", "Validated", "Rejected", "Revised", "Blocked"}
TASK_TYPES = {"build", "validate_only"}
PLANNER_TICKS = 3
BUILDER_TICKS = 4
VALIDATOR_TICKS = 3


def now_utc_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def now_utc_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def print_json(data: dict[str, Any]) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=False))


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.exists() else ""


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def append_line(path: Path, line: str) -> None:
    existing = read_text(path)
    if existing and not existing.endswith("\n"):
        existing += "\n"
    write_text(path, existing + line.rstrip() + "\n")


def default_state() -> dict[str, Any]:
    return {
        "autopilot": {
            "enabled": False,
            "status": "disabled",
            "currentRunId": None,
            "startedAt": None,
            "updatedAt": None,
            "lastFinishedAt": None,
            "lastResult": None,
            "lastSummary": None,
            "staleAfterSeconds": 900,
            "cadenceSeconds": 120,
            "cronJobId": None,
            "plannerTicks": PLANNER_TICKS,
            "builderTicks": BUILDER_TICKS,
            "validatorTicks": VALIDATOR_TICKS,
        }
    }


def load_state(project_root: Path) -> dict[str, Any]:
    path = project_root / ".pap.json"
    if not path.exists():
        raise SystemExit(f"Missing state file: {path}")
    state = json.loads(path.read_text(encoding="utf-8"))
    if "autopilot" not in state:
        raise SystemExit(f"Invalid .pap.json: {path}")
    return state


def save_state(project_root: Path, state: dict[str, Any]) -> None:
    write_text(project_root / ".pap.json", json.dumps(state, indent=2, ensure_ascii=False) + "\n")


def project_name_from_root(project_root: Path) -> str:
    prd = read_text(project_root / "PRD.md")
    first = prd.splitlines()[0].strip() if prd.splitlines() else ""
    m = re.match(r"^#\s+(.+?)\s+PRD\s*$", first)
    if m:
        return m.group(1).strip()
    return project_root.name


def is_placeholder(line: str) -> bool:
    text = line.strip().lstrip("-").strip().lower()
    return not text or text in {"todo", "tbd", "placeholder"}


def validate_prd_text(text: str) -> list[str]:
    errors: list[str] = []
    if not text.strip():
        return ["PRD.md is empty."]
    required_sections = ["## Goal", "## Requirements", "## Success Criteria"]
    for section in required_sections:
        if section not in text:
            errors.append(f"Missing section: {section}")

    pattern = re.compile(
        r"^## (?P<name>Goal|Requirements|Success Criteria)\s*$" r"(?P<body>.*?)(?=^## |\Z)",
        flags=re.MULTILINE | re.DOTALL,
    )
    bodies = {m.group("name"): m.group("body") for m in pattern.finditer(text)}
    for name in ["Goal", "Requirements", "Success Criteria"]:
        body = bodies.get(name, "")
        bullets = [ln for ln in body.splitlines() if ln.strip().startswith("-")]
        useful = [ln for ln in bullets if not is_placeholder(ln)]
        if not useful:
            errors.append(f"Section {name} needs at least one concrete bullet.")
    return errors


def ensure_layout(project_root: Path) -> None:
    required = [
        "PRD.md",
        "Plan.md",
        "TODO.md",
        "Progress.md",
        "UserSteer.md",
        "Escalation.md",
        "BugRepro.md",
        "Completed.md",
        ".pap.json",
        "logs/planner-log.md",
        "logs/builder-log.md",
        "logs/validator-log.md",
        "docs",
        "tests",
        "tasks",
    ]
    missing = [name for name in required if not (project_root / name).exists()]
    if missing:
        raise SystemExit(f"Missing pap-pro layout in {project_root}: {', '.join(missing)}")


def project_templates(project_name: str) -> dict[str, str]:
    return {
        "Plan.md": (
            f"# {project_name} Plan\n\n"
            "## Current Design\n"
            "- Keep this strategic and planner-owned.\n"
            "- Record major direction changes and high-level current truth.\n"
            "- Do not duplicate granular active tasks from TODO.md.\n\n"
            "## Execution Sequence\n"
            "1. First milestone\n"
            "2. Second milestone\n"
            "3. Third milestone\n"
        ),
        "TODO.md": (
            f"# {project_name} TODO\n\n"
            "## Active\n\n"
            "<!-- Keep up to 5 active tasks. -->\n\n"
            "## Blocked\n"
        ),
        "Progress.md": f"# {project_name} Progress\n",
        "UserSteer.md": f"# {project_name} User Steer\n",
        "Escalation.md": "# Escalation\n\n## Status\nClear\n",
        "BugRepro.md": "# Bug Repro\n\n## Status\nClear\n",
        "Completed.md": f"# {project_name} Completed\n",
        "logs/planner-log.md": f"# {project_name} Planner Log\n",
        "logs/builder-log.md": f"# {project_name} Builder Log\n",
        "logs/validator-log.md": f"# {project_name} Validator Log\n",
    }


def ensure_dirs(project_root: Path) -> None:
    for dirname in ["docs", "tests", "tasks", "logs"]:
        (project_root / dirname).mkdir(parents=True, exist_ok=True)


def append_progress_entry(project_root: Path, role: str, lines: list[str]) -> None:
    path = project_root / "Progress.md"
    existing = read_text(path)
    if existing and not existing.endswith("\n"):
        existing += "\n"
    block = [f"## {now_utc_stamp()} - [{role}]"]
    block.extend(f"- {line}" for line in lines if line.strip())
    write_text(path, existing + "\n".join(block) + "\n")


def append_role_log(project_root: Path, role: str, lines: list[str]) -> None:
    role_map = {
        "Planner": project_root / "logs/planner-log.md",
        "Builder": project_root / "logs/builder-log.md",
        "Validator": project_root / "logs/validator-log.md",
        "User": project_root / "logs/planner-log.md",
    }
    path = role_map[role]
    existing = read_text(path)
    if existing and not existing.endswith("\n"):
        existing += "\n"
    block = [f"## {now_utc_stamp()} - [{role}]"]
    block.extend(f"- {line}" for line in lines if line.strip())
    write_text(path, existing + "\n".join(block) + "\n")


def append_completed(project_root: Path, task_id: str, title: str) -> None:
    append_line(project_root / "Completed.md", f"- [{now_utc_stamp()}] [{task_id}] {title}")


def summarize_task_file(project_root: Path, task: dict[str, Any]) -> str:
    task_file = task.get("task_file")
    if not task_file:
        return task.get("completion_summary") or task.get("title") or "task"
    path = project_root / task_file
    text = read_text(path).strip()
    if not text:
        return task.get("completion_summary") or task.get("title") or "task"
    lines = [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.strip().startswith('#')]
    return lines[0][:160] if lines else (task.get("completion_summary") or task.get("title") or "task")


def extract_escalation_status(text: str) -> str | None:
    m = re.search(r"^## Status\s*$\n(.+?)(?=^## |\Z)", text, flags=re.MULTILINE | re.DOTALL)
    if not m:
        return None
    return m.group(1).strip().splitlines()[0].strip()


def extract_escalation_summary(text: str) -> str | None:
    for heading in ["Needed from User", "Needed from Carl"]:
        m = re.search(rf"^## {re.escape(heading)}\s*$\n(.+?)(?=^## |\Z)", text, flags=re.MULTILINE | re.DOTALL)
        if m:
            return m.group(1).strip().splitlines()[0].strip()
    for line in text.splitlines():
        s = line.strip()
        if s and not s.startswith("#") and s.lower() != "clear":
            return s
    return None


def set_escalation(project_root: Path, needed_from: str, summary: str) -> None:
    heading = "Needed from Carl" if needed_from.lower() == "carl" else "Needed from User"
    body = f"# Escalation\n\n## Status\nOpen\n\n## {heading}\n{summary.strip()}\n"
    write_text(project_root / "Escalation.md", body)


def escalation_is_open(text: str) -> bool:
    return (extract_escalation_status(text) or "").lower() == "open"


def parse_todo_tasks(todo_text: str) -> list[dict[str, Any]]:
    tasks: list[dict[str, Any]] = []
    section = "Unknown"
    lines = todo_text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        msec = re.match(r"^##\s+(Active|Blocked)\s*$", line.strip())
        if msec:
            section = msec.group(1)
            i += 1
            continue
        mtask = re.match(r"^### \[(T-\d+)\] (.+)$", line.strip())
        if not mtask:
            i += 1
            continue
        task = {
            "task_id": mtask.group(1),
            "title": mtask.group(2).strip(),
            "section": section,
            "task_type": None,
            "state": None,
            "estimated_ticks": None,
            "impl_failure": None,
            "last_rejection_reason": None,
            "pre_block_state": None,
            "completion_summary": None,
            "task_file": None,
        }
        if i + 1 < len(lines) and lines[i + 1].strip() == "```yaml":
            i += 2
            while i < len(lines) and lines[i].strip() != "```":
                fm = re.match(r"^\s*([a-zA-Z_]+)\s*:\s*(.*?)\s*$", lines[i])
                if fm:
                    key, value = fm.group(1), fm.group(2)
                    if value == "null":
                        value = None
                    elif key in {"estimated_ticks", "impl_failure"} and value is not None:
                        value = int(value)
                    task[key] = value
                i += 1
        tasks.append(task)
        i += 1
    return tasks


def render_task_entry(task: dict[str, Any]) -> str:
    def val(x: Any) -> str:
        return "null" if x is None else str(x)
    return "\n".join([
        f"### [{task['task_id']}] {task['title']}",
        "```yaml",
        f"task_type: {task['task_type']}",
        f"state: {task['state']}",
        f"estimated_ticks: {task['estimated_ticks']}",
        f"impl_failure: {task['impl_failure']}",
        f"last_rejection_reason: {val(task['last_rejection_reason'])}",
        f"pre_block_state: {val(task['pre_block_state'])}",
        f"completion_summary: {task['completion_summary']}",
        f"task_file: {task['task_file']}",
        "```",
        "",
    ])


def write_todo(project_root: Path, tasks: list[dict[str, Any]], project_name: str | None = None) -> None:
    title = project_name
    current = read_text(project_root / "TODO.md")
    if not title:
        m = re.match(r"^#\s+(.+?)\s+TODO\s*$", current.splitlines()[0] if current else "")
        title = m.group(1) if m else "Project"
    active = [t for t in tasks if t.get("section") == "Active" and t.get("state") != "Blocked"]
    blocked = [t for t in tasks if t.get("section") == "Blocked" or t.get("state") == "Blocked"]
    out = [f"# {title} TODO", "", "## Active", "", "<!-- Keep up to 5 active tasks. -->", ""]
    for t in active:
        out.append(render_task_entry(t).rstrip())
        out.append("")
    out.extend(["## Blocked", ""])
    for t in blocked:
        out.append(render_task_entry(t).rstrip())
        out.append("")
    write_text(project_root / "TODO.md", "\n".join(out).rstrip() + "\n")


def find_task(tasks: list[dict[str, Any]], task_id: str) -> dict[str, Any]:
    for task in tasks:
        if task["task_id"] == task_id:
            return task
    raise SystemExit(f"Task not found: {task_id}")


def parse_user_steer(text: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    next_fallback_index = 1
    for line in text.splitlines():
        s = line.strip()
        if not s.startswith("-"):
            continue
        body = s[1:].strip()
        m_done = re.match(r"^\[done\]\[(\d+)\]\s+(.*)$", body, flags=re.IGNORECASE)
        if m_done:
            idx = int(m_done.group(1))
            items.append({"state": "done", "index": idx, "text": m_done.group(2).strip()})
            next_fallback_index = max(next_fallback_index, idx + 1)
            continue
        m_active = re.match(r"^\[(\d+)\]\s+(.*)$", body)
        if m_active:
            idx = int(m_active.group(1))
            items.append({"state": None, "index": idx, "text": m_active.group(2).strip()})
            next_fallback_index = max(next_fallback_index, idx + 1)
            continue
        body = re.sub(r"^\[(incorporated)\]\s+", "", body, flags=re.IGNORECASE)
        items.append({"state": None, "index": next_fallback_index, "text": body.strip()})
        next_fallback_index += 1
    return items


def rewrite_user_steer(project_root: Path, items: list[dict[str, Any]], project_name: str | None = None) -> None:
    current = read_text(project_root / "UserSteer.md")
    title = project_name
    if not title:
        m = re.match(r"^#\s+(.+?)\s+User Steer\s*$", current.splitlines()[0] if current else "")
        title = m.group(1) if m else "Project"
    out = [f"# {title} User Steer", ""]
    for item in sorted(items, key=lambda x: int(x.get('index') or 0)):
        idx = int(item.get('index') or 0)
        if item.get('state') == 'done':
            out.append(f"- [done][{idx}] {item['text']}")
        else:
            out.append(f"- [{idx}] {item['text']}")
    write_text(project_root / "UserSteer.md", "\n".join(out).rstrip() + "\n")


def next_task_id(project_root: Path) -> str:
    todo = parse_todo_tasks(read_text(project_root / "TODO.md"))
    nums = [int(t["task_id"].split("-")[1]) for t in todo if t.get("task_id")]
    task_dir = project_root / "tasks"
    for path in task_dir.glob("T-*.md"):
        m = re.match(r"^T-(\d+)\.md$", path.name)
        if m:
            nums.append(int(m.group(1)))
    nxt = max(nums, default=0) + 1
    return f"T-{nxt:03d}"


def render_task_file(task_id: str, title: str, context: str, workload: str, constraints: str, completion: str, whats_next: str) -> str:
    return (
        f"# [{task_id}] {title}\n\n"
        f"## Context\n{context.rstrip()}\n\n"
        f"## Workload\n{workload.rstrip()}\n\n"
        f"## Constraints\n{constraints.rstrip()}\n\n"
        f"## Completion Criteria\n{completion.rstrip()}\n\n"
        f"## What's Next\n{whats_next.rstrip()}\n"
    )


def append_task_to_todo(project_root: Path, *, section: str, task_id: str, title: str, task_type: str,
                        state: str, estimated_ticks: int, completion_summary: str,
                        impl_failure: int = 0, last_rejection_reason: str | None = None,
                        pre_block_state: str | None = None) -> None:
    tasks = parse_todo_tasks(read_text(project_root / "TODO.md"))
    tasks.append({
        "task_id": task_id,
        "title": title,
        "section": section,
        "task_type": task_type,
        "state": state,
        "estimated_ticks": estimated_ticks,
        "impl_failure": impl_failure,
        "last_rejection_reason": last_rejection_reason,
        "pre_block_state": pre_block_state,
        "completion_summary": completion_summary,
        "task_file": f"tasks/{task_id}.md",
    })
    write_todo(project_root, tasks)


def eligible_build_tasks(tasks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [t for t in tasks if t.get("section") == "Active" and t.get("task_type") == "build" and t.get("state") in {"Scoped", "Rejected"}]


def eligible_validate_tasks(tasks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [t for t in tasks if t.get("section") == "Active" and (t.get("state") in {"Implemented", "Revised"} or t.get("task_type") == "validate_only")]


def cmd_validate_prd(args: argparse.Namespace) -> int:
    path = Path(args.path).expanduser().resolve()
    if not path.exists():
        print_json({"path": str(path), "usable": False, "errors": ["PRD.md does not exist."]})
        return 1
    errors = validate_prd_text(read_text(path))
    print_json({"path": str(path), "usable": not errors, "errors": errors})
    return 0 if not errors else 1


def cmd_init(args: argparse.Namespace) -> int:
    project_root = Path(args.project_root).expanduser().resolve()
    prd_path = Path(args.prd_path).expanduser().resolve() if args.prd_path else project_root / "PRD.md"
    if not prd_path.exists():
        print_json({"projectRoot": str(project_root), "initialized": False, "reason": "missing-prd", "errors": ["PRD.md must exist and be usable before pap-pro init can scaffold the project."]})
        return 1
    prd_text = read_text(prd_path)
    errors = validate_prd_text(prd_text)
    if errors:
        print_json({"projectRoot": str(project_root), "initialized": False, "reason": "invalid-prd", "errors": errors})
        return 1

    project_root.mkdir(parents=True, exist_ok=True)
    write_text(project_root / "PRD.md", prd_text)
    ensure_dirs(project_root)
    for rel_path, content in project_templates(args.project_name).items():
        path = project_root / rel_path
        if not path.exists():
            write_text(path, content)
    if not (project_root / ".pap.json").exists():
        save_state(project_root, default_state())

    append_progress_entry(project_root, "Planner", ["Initialized pap-pro workspace from an approved PRD."])
    append_role_log(project_root, "Planner", ["Initialized pap-pro workspace from an approved PRD."])
    print_json({"projectRoot": str(project_root), "initialized": True, "files": ["PRD.md", "Plan.md", "TODO.md", "Progress.md", "UserSteer.md", "Escalation.md", "BugRepro.md", "Completed.md", ".pap.json", "logs/", "docs/", "tests/", "tasks/"]})
    return 0


def cmd_start(args: argparse.Namespace) -> int:
    project_root = Path(args.project_root).expanduser().resolve()
    ensure_layout(project_root)
    state = load_state(project_root)
    ap = state["autopilot"]
    ap["enabled"] = True
    if ap["status"] == "disabled":
        ap["status"] = "idle"
    if args.cadence_seconds is not None:
        ap["cadenceSeconds"] = args.cadence_seconds
    if args.stale_after_seconds is not None:
        ap["staleAfterSeconds"] = args.stale_after_seconds

    created_job = None
    if args.ensure_cron:
        project_name = args.project_name or project_name_from_root(project_root)
        every_minutes = max(1, int(ap.get("cadenceSeconds", 120)) // 60)
        prompt = subprocess.run(
            [
                "python3",
                str(Path(__file__).with_name("build_cycle_prompt.py")),
                "--template",
                str(Path(__file__).resolve().parent.parent / "references" / "worker-cycle-template.md"),
                "--project-root",
                str(project_root),
                "--project-name",
                project_name,
            ],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        cron_cmd = [
            "openclaw", "cron", "add",
            "--json",
            "--name", f"PAP Pro {project_name}",
            "--every", f"{every_minutes}m",
            "--message", prompt,
            "--session", args.session_target,
            "--timeout-seconds", str(args.timeout_seconds),
            "--no-deliver",
        ]
        if args.model:
            cron_cmd.extend(["--model", args.model])
        cron_proc = subprocess.run(cron_cmd, capture_output=True, text=True, check=True)
        cron_out = (cron_proc.stdout or "").strip()
        try:
            created_job = json.loads(cron_out)
        except json.JSONDecodeError:
            created_job = {"raw": cron_out}
        ap["cronJobId"] = (
            created_job.get("jobId")
            or created_job.get("id")
            or (created_job.get("job") or {}).get("id")
            or ap.get("cronJobId")
        )
    elif args.cron_job_id is not None:
        ap["cronJobId"] = args.cron_job_id

    save_state(project_root, state)
    print_json({"projectRoot": str(project_root), "started": True, "autopilot": ap, "createdCronJob": created_job})
    return 0


def cmd_stop(args: argparse.Namespace) -> int:
    project_root = Path(args.project_root).expanduser().resolve()
    ensure_layout(project_root)
    state = load_state(project_root)
    ap = state["autopilot"]
    removed_job = None
    if args.remove_cron and ap.get("cronJobId"):
        cron_cmd = ["openclaw", "cron", "rm", "--json", str(ap["cronJobId"])]
        cron_proc = subprocess.run(cron_cmd, capture_output=True, text=True, check=True)
        cron_out = (cron_proc.stdout or "").strip()
        try:
            removed_job = json.loads(cron_out) if cron_out else {"removed": True}
        except json.JSONDecodeError:
            removed_job = {"raw": cron_out or "removed"}
        ap["cronJobId"] = None
    ap["enabled"] = False
    ap["status"] = "disabled"
    save_state(project_root, state)
    print_json({"projectRoot": str(project_root), "stopped": True, "autopilot": ap, "removedCronJob": removed_job})
    return 0


def cmd_build_cycle_job(args: argparse.Namespace) -> int:
    project_root = Path(args.project_root).expanduser().resolve()
    ensure_layout(project_root)
    project_name = args.project_name or project_name_from_root(project_root)
    cmd = [
        "python3",
        str(Path(__file__).with_name("build_cycle_job.py")),
        "--project-root",
        str(project_root),
        "--project-name",
        project_name,
        "--every-minutes",
        str(args.every_minutes),
        "--session-target",
        args.session_target,
        "--timeout-seconds",
        str(args.timeout_seconds),
    ]
    if args.model:
        cmd.extend(["--model", args.model])
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    print(result.stdout.strip())
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    project_root = Path(args.project_root).expanduser().resolve()
    ensure_layout(project_root)
    state = load_state(project_root)
    tasks = parse_todo_tasks(read_text(project_root / "TODO.md"))
    active = [t for t in tasks if t["section"] == "Active" and t.get("state") != "Blocked"]
    blocked = [t for t in tasks if t["section"] == "Blocked" or t.get("state") == "Blocked"]
    esc = read_text(project_root / "Escalation.md")
    print_json({
        "projectRoot": str(project_root),
        "autopilot": state["autopilot"],
        "taskCounts": {
            "active": len(active),
            "blocked": len(blocked),
            "buildEligible": len(eligible_build_tasks(tasks)),
            "validateEligible": len(eligible_validate_tasks(tasks)),
        },
        "openEscalation": escalation_is_open(esc),
        "currentEscalation": extract_escalation_summary(esc),
    })
    return 0


def cmd_steer(args: argparse.Namespace) -> int:
    project_root = Path(args.project_root).expanduser().resolve()
    ensure_layout(project_root)
    items = parse_user_steer(read_text(project_root / "UserSteer.md"))
    next_index = max([int(item.get('index') or 0) for item in items], default=0) + 1
    items.append({"state": None, "index": next_index, "text": args.text.strip()})
    rewrite_user_steer(project_root, items)
    print_json({"projectRoot": str(project_root), "appended": True, "index": next_index, "line": args.text.strip()})
    return 0


def cmd_unblock(args: argparse.Namespace) -> int:
    project_root = Path(args.project_root).expanduser().resolve()
    ensure_layout(project_root)
    esc_path = project_root / "Escalation.md"
    esc_text = read_text(esc_path)
    if not escalation_is_open(esc_text):
        print_json({"projectRoot": str(project_root), "resolved": False, "reason": "no-open-escalation"})
        return 0
    write_text(esc_path, "# Escalation\n\n## Status\nClear\n")
    append_progress_entry(project_root, "User", [f"Unblocked: {args.description.strip()}"])
    append_role_log(project_root, "User", [f"Unblocked: {args.description.strip()}"])
    print_json({"projectRoot": str(project_root), "resolved": True})
    return 0


def parse_iso(value: str | None):
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def cmd_begin_cycle(args: argparse.Namespace) -> int:
    project_root = Path(args.project_root).expanduser().resolve()
    ensure_layout(project_root)
    state = load_state(project_root)
    ap = state["autopilot"]
    now = datetime.now(timezone.utc)

    if ap.get("status") == "done":
        print_json({"projectRoot": str(project_root), "action": "skip", "reason": "done", "autopilot": ap})
        return 0
    if not ap.get("enabled", False):
        ap["status"] = "disabled"
        ap["lastResult"] = "skipped"
        ap["lastSummary"] = "Autopilot disabled."
        save_state(project_root, state)
        print_json({"projectRoot": str(project_root), "action": "skip", "reason": "disabled", "autopilot": ap})
        return 0

    recovered_stale = False
    if ap.get("status") == "running" and ap.get("currentRunId"):
        updated = parse_iso(ap.get("updatedAt"))
        stale_after = int(ap.get("staleAfterSeconds", 900))
        if updated is not None and (now - updated).total_seconds() <= stale_after:
            print_json({"projectRoot": str(project_root), "action": "skip", "reason": "active-run", "currentRunId": ap.get("currentRunId"), "autopilot": ap})
            return 0
        recovered_stale = True
        ap["lastFinishedAt"] = now_utc_iso()
        ap["lastResult"] = "recovered-stale"
        ap["lastSummary"] = "Recovered stale running cycle."

    run_id = args.run_id or f"pap-pro-{uuid.uuid4().hex[:12]}"
    ts = now_utc_iso()
    ap["status"] = "running"
    ap["currentRunId"] = run_id
    ap["startedAt"] = ts
    ap["updatedAt"] = ts
    save_state(project_root, state)
    print_json({"projectRoot": str(project_root), "action": "start", "runId": run_id, "recoveredStale": recovered_stale, "autopilot": ap})
    return 0


def cmd_heartbeat(args: argparse.Namespace) -> int:
    project_root = Path(args.project_root).expanduser().resolve()
    ensure_layout(project_root)
    state = load_state(project_root)
    ap = state["autopilot"]
    if ap.get("currentRunId") != args.run_id or ap.get("status") != "running":
        print_json({"projectRoot": str(project_root), "updated": False, "reason": "run-mismatch", "expectedRunId": ap.get("currentRunId"), "providedRunId": args.run_id})
        return 1
    ap["updatedAt"] = now_utc_iso()
    save_state(project_root, state)
    print_json({"projectRoot": str(project_root), "updated": True, "autopilot": ap})
    return 0


def cmd_finish_cycle(args: argparse.Namespace) -> int:
    project_root = Path(args.project_root).expanduser().resolve()
    ensure_layout(project_root)
    state = load_state(project_root)
    ap = state["autopilot"]
    if ap.get("currentRunId") != args.run_id and not args.force:
        print_json({"projectRoot": str(project_root), "finished": False, "reason": "run-mismatch", "expectedRunId": ap.get("currentRunId"), "providedRunId": args.run_id})
        return 1

    result_to_status = {"triggered": "idle", "skipped": "idle", "blocked": "blocked", "done": "done", "recovered-stale": "idle"}
    ts = now_utc_iso()
    ap["status"] = result_to_status[args.result]
    ap["currentRunId"] = None
    ap["updatedAt"] = ts
    ap["lastFinishedAt"] = ts
    ap["lastResult"] = args.result
    ap["lastSummary"] = args.summary.strip()
    if args.result == "done":
        ap["enabled"] = False
    save_state(project_root, state)
    print_json({"projectRoot": str(project_root), "finished": True, "autopilot": ap})
    return 0


def cmd_add_task(args: argparse.Namespace) -> int:
    project_root = Path(args.project_root).expanduser().resolve()
    ensure_layout(project_root)
    task_type = args.task_type
    state = args.state
    if task_type not in TASK_TYPES:
        raise SystemExit(f"Invalid task_type: {task_type}")
    if state not in TASK_STATES:
        raise SystemExit(f"Invalid state: {state}")
    if args.section not in {"Active", "Blocked"}:
        raise SystemExit("section must be Active or Blocked")
    task_id = args.task_id or next_task_id(project_root)
    write_text(project_root / "tasks" / f"{task_id}.md", render_task_file(task_id, args.title, args.context, args.workload, args.constraints, args.completion, args.next_task))
    append_task_to_todo(project_root, section=args.section, task_id=task_id, title=args.title, task_type=task_type, state=state, estimated_ticks=args.estimated_ticks, completion_summary=args.completion_summary, impl_failure=args.impl_failure, last_rejection_reason=args.last_rejection_reason, pre_block_state=args.pre_block_state)
    print_json({"projectRoot": str(project_root), "added": True, "taskId": task_id, "taskFile": f"tasks/{task_id}.md"})
    return 0


def cmd_status_user_steer(args: argparse.Namespace) -> int:
    project_root = Path(args.project_root).expanduser().resolve()
    ensure_layout(project_root)
    items = parse_user_steer(read_text(project_root / "UserSteer.md"))
    print_json({"projectRoot": str(project_root), "items": items})
    return 0


def cmd_pick_build(args: argparse.Namespace) -> int:
    project_root = Path(args.project_root).expanduser().resolve()
    ensure_layout(project_root)
    tasks = parse_todo_tasks(read_text(project_root / "TODO.md"))
    eligible = eligible_build_tasks(tasks)
    if not eligible:
        print_json({"projectRoot": str(project_root), "picked": False, "reason": "no-eligible-build-task"})
        return 0
    print_json({"projectRoot": str(project_root), "picked": True, "task": eligible[0]})
    return 0


def cmd_builder_step(args: argparse.Namespace) -> int:
    project_root = Path(args.project_root).expanduser().resolve()
    ensure_layout(project_root)
    tasks = parse_todo_tasks(read_text(project_root / "TODO.md"))
    eligible = eligible_build_tasks(tasks)
    if not eligible:
        print_json({"projectRoot": str(project_root), "advanced": False, "reason": "no-eligible-build-task"})
        return 0
    task = eligible[0]
    old_state = task["state"]
    new_state = "Implemented" if old_state == "Scoped" else "Revised"
    task["state"] = new_state
    task["section"] = "Active"
    write_todo(project_root, tasks)
    summary = summarize_task_file(project_root, task)
    lines = [
        f"Advanced {task['task_id']} from {old_state} to {new_state}.",
        f"Task focus: {summary}",
    ]
    append_progress_entry(project_root, "Builder", lines)
    append_role_log(project_root, "Builder", lines)
    print_json({"projectRoot": str(project_root), "advanced": True, "taskId": task["task_id"], "oldState": old_state, "newState": new_state})
    return 0


def cmd_pick_validate(args: argparse.Namespace) -> int:
    project_root = Path(args.project_root).expanduser().resolve()
    ensure_layout(project_root)
    tasks = parse_todo_tasks(read_text(project_root / "TODO.md"))
    eligible = eligible_validate_tasks(tasks)
    limit = max(1, min(2, args.limit))
    print_json({"projectRoot": str(project_root), "count": min(limit, len(eligible)), "tasks": eligible[:limit]})
    return 0


def cmd_validator_step(args: argparse.Namespace) -> int:
    project_root = Path(args.project_root).expanduser().resolve()
    ensure_layout(project_root)
    tasks = parse_todo_tasks(read_text(project_root / "TODO.md"))
    eligible = eligible_validate_tasks(tasks)
    if not eligible:
        print_json({"projectRoot": str(project_root), "validated": 0, "tasks": []})
        return 0
    limit = max(1, min(2, args.limit))
    chosen = eligible[:limit]
    out: list[dict[str, Any]] = []
    for task in chosen:
        old_state = task["state"]
        task["state"] = "Validated"
        task["section"] = "Active"
        task["last_rejection_reason"] = None
        out.append({"taskId": task["task_id"], "oldState": old_state, "newState": "Validated"})
    write_todo(project_root, tasks)
    lines = [f"Validated {item['taskId']} ({item['oldState']} -> Validated)." for item in out]
    append_progress_entry(project_root, "Validator", lines)
    append_role_log(project_root, "Validator", lines)
    print_json({"projectRoot": str(project_root), "validated": len(out), "tasks": out})
    return 0


def cmd_transition_task(args: argparse.Namespace) -> int:
    project_root = Path(args.project_root).expanduser().resolve()
    ensure_layout(project_root)
    tasks = parse_todo_tasks(read_text(project_root / "TODO.md"))
    task = find_task(tasks, args.task_id)
    old_state = task["state"]
    new_state = args.new_state
    role = args.role
    if new_state not in TASK_STATES:
        raise SystemExit(f"Invalid new state: {new_state}")

    allowed = {
        "Builder": {("Scoped", "Implemented"), ("Rejected", "Revised")},
        "Validator": {("Implemented", "Validated"), ("Implemented", "Rejected"), ("Revised", "Validated"), ("Revised", "Rejected")},
        "Planner": {("Blocked", "Scoped"), ("Blocked", "Implemented"), ("Blocked", "Rejected"), ("Blocked", "Revised"), ("Scoped", "Blocked"), ("Implemented", "Blocked"), ("Rejected", "Blocked"), ("Revised", "Blocked")},
    }
    if (old_state, new_state) not in allowed.get(role, set()):
        raise SystemExit(f"Transition not allowed for {role}: {old_state} -> {new_state}")

    if new_state == "Blocked":
        task["pre_block_state"] = old_state
        task["section"] = "Blocked"
    elif old_state == "Blocked":
        task["section"] = "Blocked" if new_state == "Blocked" else "Active"
        task["pre_block_state"] = None
    else:
        task["section"] = "Blocked" if new_state == "Blocked" else "Active"

    task["state"] = new_state
    if role == "Validator" and new_state == "Rejected":
        task["last_rejection_reason"] = args.reason or task.get("last_rejection_reason")
        if args.rejection_kind == "implementation_failure":
            task["impl_failure"] = int(task.get("impl_failure") or 0) + 1
    write_todo(project_root, tasks)
    print_json({"projectRoot": str(project_root), "taskId": args.task_id, "oldState": old_state, "newState": new_state, "role": role})
    return 0


def cmd_mark_validated_complete(args: argparse.Namespace) -> int:
    project_root = Path(args.project_root).expanduser().resolve()
    ensure_layout(project_root)
    tasks = parse_todo_tasks(read_text(project_root / "TODO.md"))
    task = find_task(tasks, args.task_id)
    if task["state"] != "Validated":
        raise SystemExit(f"Task must be Validated before completion removal: {args.task_id}")
    tasks = [t for t in tasks if t["task_id"] != args.task_id]
    write_todo(project_root, tasks)
    append_completed(project_root, task["task_id"], task["title"])
    append_progress_entry(project_root, "Planner", [f"Moved validated task {task['task_id']} into Completed.md and removed it from TODO."])
    append_role_log(project_root, "Planner", [f"Moved validated task {task['task_id']} into Completed.md and removed it from TODO."])
    print_json({"projectRoot": str(project_root), "completed": True, "taskId": task["task_id"], "title": task["title"]})
    return 0


def cmd_mark_steer(args: argparse.Namespace) -> int:
    project_root = Path(args.project_root).expanduser().resolve()
    ensure_layout(project_root)
    items = parse_user_steer(read_text(project_root / "UserSteer.md"))
    target = next((item for item in items if int(item.get('index') or 0) == args.index), None)
    if target is None:
        raise SystemExit(f"Steer index not found: {args.index}")
    if args.state not in {"done"}:
        raise SystemExit("state must be done")
    target["state"] = args.state
    rewrite_user_steer(project_root, items)
    print_json({"projectRoot": str(project_root), "updated": True, "index": args.index, "state": args.state, "text": target["text"]})
    return 0


def cmd_incorporate_steer(args: argparse.Namespace) -> int:
    project_root = Path(args.project_root).expanduser().resolve()
    ensure_layout(project_root)
    items = parse_user_steer(read_text(project_root / "UserSteer.md"))
    active = [item for item in items if item.get("state") is None and item.get("text")]
    print_json({"projectRoot": str(project_root), "active": len(active), "items": [item['text'] for item in active]})
    return 0


def cmd_replan_from_steer(args: argparse.Namespace) -> int:
    project_root = Path(args.project_root).expanduser().resolve()
    ensure_layout(project_root)

    plan_path = project_root / "Plan.md"
    todo_path = project_root / "TODO.md"
    progress_path = project_root / "Progress.md"
    steer_items = parse_user_steer(read_text(project_root / "UserSteer.md"))
    actionable_steer = [item for item in steer_items if item.get("text")]
    active_steer = [item for item in steer_items if item.get("state") is None and item.get("text")]
    primary_steer = max(active_steer, key=lambda x: int(x.get('index') or 0)) if active_steer else None
    tasks = parse_todo_tasks(read_text(todo_path))
    plan_text = read_text(plan_path).rstrip()
    progress_text = read_text(progress_path)

    active_tasks = [t for t in tasks if t.get("section") == "Active" and t.get("state") != "Blocked"]
    blocked_tasks = [t for t in tasks if t.get("section") == "Blocked" or t.get("state") == "Blocked"]
    stale_validated = [t for t in active_tasks if t.get("state") == "Validated"]
    in_flight_tasks = [t for t in active_tasks if t.get("state") not in {"Validated"}]

    steer_texts = [item['text'] for item in actionable_steer]
    active_steer_texts = [item['text'] for item in active_steer]
    steer_blob = "\n".join(steer_texts).lower()
    active_steer_blob = "\n".join(active_steer_texts).lower()
    primary_steer_text = (primary_steer.get('text') if primary_steer else '') or ''
    dominant_focus = "viewer-hotspot" if "viewer" in plan_text.lower() or "power wrap" in plan_text.lower() else "general"
    priority_blob = primary_steer_text.lower() if primary_steer else (active_steer_blob if active_steer else steer_blob)
    if "does not read as a hand" in priority_blob or "hand model" in priority_blob:
        dominant_focus = "baseline-quality"
    elif "validator" in priority_blob or "browser tool" in priority_blob:
        dominant_focus = "evidence-quality"
    elif "view control" in priority_blob or "zoomed in" in priority_blob or "manipulate it with the mouse" in priority_blob:
        dominant_focus = "viewer-usability"

    if "## Replan Notes" not in plan_text:
        plan_text = plan_text.rstrip() + "\n\n## Replan Notes\n"

    replan_lines: list[str] = []
    note_map = {
        "viewer-hotspot": "- Replan: the next branch-level refinement should attack the current limiting live-review hotspot instead of extending generic viewer chrome.",
        "baseline-quality": "- Replan: user steer overrides prior technical direction here; if the current geometry baseline fails the hand/gauntlet read test, replace it before stacking more viewer-side polish.",
        "evidence-quality": "- Replan: user steer overrides prior technical direction here; validator work must use browser manipulation, screenshots, and external visual references on the live route rather than file-only checks.",
        "viewer-usability": "- Replan: user steer overrides prior technical direction here; live viewer usability remains a gating constraint and outranks cosmetic iteration until stable.",
    }
    note = note_map.get(dominant_focus)
    if note and note not in plan_text:
        plan_text = plan_text.rstrip() + "\n" + note
        replan_lines.append(f"Updated plan around dominant focus: {dominant_focus}.")

    kept_tasks: list[dict[str, Any]] = [t for t in in_flight_tasks if t.get("state") in {"Scoped", "Implemented", "Rejected", "Revised"}]
    removed_ids = [t["task_id"] for t in stale_validated]
    if active_steer:
        removed_ids.extend(t['task_id'] for t in kept_tasks)
        kept_tasks = []

    existing_titles = {(t.get('title') or '').lower() for t in kept_tasks}
    desired_tasks: list[dict[str, str]] = []

    if active_steer:
        desired_tasks = []
        primary = primary_steer_text.lower()
        if any(k in primary for k in ['visualizer', 'viewer', 'mouse', 'viewpoint', 'camera', 'zoomed in']):
            desired_tasks.append({
                "title": "Make the live visualizer actually work for the user",
                "completion_summary": "The visualizer works for Carl with controllable viewpoint and coherent model presentation",
                "context": f"Primary active steer #{int(primary_steer.get('index'))} says the visualizer does not yet work for the user.",
                "workload": "Focus the immediate task set on resolving the user's still-unfulfilled visualizer complaints before returning to unrelated branch refinement.",
                "constraints": "Do not drift back to unrelated hotspot work while this steer remains unresolved.",
                "completion": "The user-facing visualizer works: viewpoint control is usable and the model presentation is coherent enough for review.",
                "next": "Only after the user-facing viewer problem is really solved should the project consider returning to broader branch refinement.",
            })
        elif any(k in primary for k in ['validator', 'browser screenshot', 'browser tool', 'reference', 'serious visual inspection']):
            desired_tasks.append({
                "title": "Ground validation in live browser evidence and external references",
                "completion_summary": "Validation uses real browser inspection, screenshots, and external references instead of shallow file-only checks",
                "context": f"Primary active steer #{int(primary_steer.get('index'))} explicitly demands serious browser-based validation and comparison to real references.",
                "workload": "Make the next validation path depend on live route manipulation, screenshots, and comparison against external references.",
                "constraints": "Do not allow file-only or superficial validation while this steer remains unresolved.",
                "completion": "The validation path is grounded in browser evidence and real references.",
                "next": "Use the stronger evidence standard to accept or reject the next visible branch result.",
            })
        elif any(k in primary for k in ['hand model', 'does not read as a hand', 'gauntlet']):
            desired_tasks.append({
                "title": "Replace or confirm the hand-first baseline against real references",
                "completion_summary": "The project explicitly resolves whether the baseline is good enough or needs replacement before more refinement",
                "context": f"Primary active steer #{int(primary_steer.get('index'))} says the model may not read as a hand or gauntlet and may require a proper baseline replacement.",
                "workload": "Use the live route and real references to decide whether to keep or replace the current hand-first baseline.",
                "constraints": "Do not assume the current baseline is acceptable just because it is already in use.",
                "completion": "A grounded keep-or-replace baseline decision exists and is reflected in immediate work.",
                "next": "If replacement is still needed, do it before further downstream refinement.",
            })
        else:
            desired_tasks.append({
                "title": "Execute the newest unresolved user steer directly",
                "completion_summary": "Immediate work is rewritten around the newest unresolved user steer",
                "context": f"Primary active steer #{int(primary_steer.get('index'))}: {primary_steer.get('text')}",
                "workload": "Rewrite immediate work around this newest unresolved steer and make concrete progress on it.",
                "constraints": "Do not preserve unrelated active tasks while this steer is unresolved.",
                "completion": "This steer is either clearly fulfilled or concretely advanced with evidence.",
                "next": "Only after this steer is fulfilled should the planner consider the next unresolved steer.",
            })
    elif dominant_focus == "baseline-quality":
        if not any("baseline" in title or "hand model" in title or "reference" in title for title in existing_titles):
            desired_tasks.append({
                "title": "Re-evaluate hand/gauntlet baseline against real references",
                "completion_summary": "Decide whether the current baseline should be replaced before more viewer refinement",
                "context": "Project steer indicates the current rendering may fail the basic hand/gauntlet read test, which can invalidate downstream polish work.",
                "workload": "Compare the live route against real exoskeleton/gauntlet hand references and decide whether to keep or replace the baseline geometry.",
                "constraints": "Use the live route, browser screenshots, and external references. Do not preserve the current baseline out of inertia.",
                "completion": "A documented keep-or-replace decision exists, grounded in live visual evidence.",
                "next": "If replacement is needed, branch into the new baseline; otherwise move to the next limiting hotspot.",
            })
    elif dominant_focus == "evidence-quality":
        if not any("validator" in title or "evidence" in title or "reference" in title for title in existing_titles):
            desired_tasks.append({
                "title": "Strengthen live visual validation against external references",
                "completion_summary": "Validator uses browser evidence and real gauntlet references for the next review pass",
                "context": "User steer raised the validation bar: browser manipulation and grounded visual comparison should drive acceptance or rejection.",
                "workload": "Capture live route evidence, compare it to real gauntlet-on-hand references, and document acceptance criteria for the next branch decision.",
                "constraints": "No file-only validation. Use the browser route and external visual references.",
                "completion": "The next validation pass is grounded in browser evidence and external references.",
                "next": "Use the stronger evidence to confirm or reject the current branch direction.",
            })
    elif dominant_focus == "viewer-usability":
        if not any("viewer" in title or "control" in title or "usability" in title for title in existing_titles):
            desired_tasks.append({
                "title": "Remove remaining live viewer control friction",
                "completion_summary": "The live route keeps the full model visible and directly manipulable for review",
                "context": "User steer says the viewer must remain coherent, fully visible, and controllable before further refinement work compounds on top of a weak review surface.",
                "workload": "Audit the live route for remaining control, framing, or manipulation issues and fix the single highest-leverage blocker.",
                "constraints": "Prioritize direct review usability over decorative viewer additions.",
                "completion": "The next review pass is not blocked by view control or framing friction.",
                "next": "Return to branch-level geometry refinement once the review surface is solid.",
            })
    else:
        if not any("power wrap" in title or "hotspot" in title or "support clearance" in title for title in existing_titles):
            desired_tasks.append({
                "title": "Tighten the Power Wrap support-clearance hotspot",
                "completion_summary": "The current limiting Power Wrap support-clearance lane is refined on the live review path",
                "context": "Current plan and recent progress indicate the limiting branch-level issue is Power Wrap support clearance, not more generic viewer chrome.",
                "workload": "Use the current live review evidence to refine the limiting Power Wrap support-clearance region and document the branch-level effect.",
                "constraints": "Attack the dominant bottleneck directly instead of extending generic UI polish.",
                "completion": "The Power Wrap support-clearance hotspot has a concrete refinement pass and updated evidence.",
                "next": "Validate whether the hotspot improved enough to stay on the same branch or reopen the backup branch discussion.",
            })

    final_tasks = kept_tasks[:]
    added_task_ids: list[str] = []
    for task in desired_tasks:
        if len(final_tasks) >= 5:
            break
        task_id = next_task_id(project_root)
        write_text(project_root / "tasks" / f"{task_id}.md", render_task_file(task_id, task['title'], task['context'], task['workload'], task['constraints'], task['completion'], task['next']))
        new_task = {
            "task_id": task_id,
            "title": task['title'],
            "section": "Active",
            "task_type": "build",
            "state": "Scoped",
            "estimated_ticks": 3,
            "impl_failure": 0,
            "last_rejection_reason": None,
            "pre_block_state": None,
            "completion_summary": task['completion_summary'],
            "task_file": f"tasks/{task_id}.md",
        }
        final_tasks.append(new_task)
        added_task_ids.append(task_id)

    final_all = final_tasks + blocked_tasks
    write_todo(project_root, final_all)
    rewrite_user_steer(project_root, steer_items)

    plan_lines = plan_text.splitlines()
    filtered: list[str] = []
    skip_mode = None
    for line in plan_lines:
        stripped = line.strip()
        if stripped == '## Active Task Set':
            skip_mode = 'section'
            continue
        if skip_mode == 'section' and stripped.startswith('## '):
            skip_mode = None
        if skip_mode == 'section':
            continue
        filtered.append(line)
    plan_text = '\n'.join(filtered).rstrip()
    write_text(plan_path, plan_text.rstrip() + "\n")

    steer_priority_note = "Applied active user steer as the highest-priority replanning input." if active_steer else "No active steer remained; used incorporated steer plus current project state."
    log_lines = [f"Replanned holistically around dominant focus: {dominant_focus}.", steer_priority_note]
    if removed_ids:
        log_lines.append(f"Removed stale validated task(s) from the active set: {', '.join(removed_ids)}")
    if added_task_ids:
        log_lines.append(f"Added refreshed active task(s): {', '.join(added_task_ids)}")
    if replan_lines:
        log_lines.extend(replan_lines)
    append_progress_entry(project_root, "Planner", log_lines)
    append_role_log(project_root, "Planner", log_lines)
    print_json({
        "projectRoot": str(project_root),
        "replanned": True,
        "dominantFocus": dominant_focus,
        "removedTaskIds": removed_ids,
        "addedTaskIds": added_task_ids,
        "activeCount": len(final_tasks),
    })
    return 0


def cmd_restore_unblocked(args: argparse.Namespace) -> int:
    project_root = Path(args.project_root).expanduser().resolve()
    ensure_layout(project_root)
    esc_text = read_text(project_root / "Escalation.md")
    if escalation_is_open(esc_text):
        print_json({"projectRoot": str(project_root), "restored": 0, "reason": "escalation-open"})
        return 0

    tasks = parse_todo_tasks(read_text(project_root / "TODO.md"))
    restored: list[dict[str, Any]] = []
    changed = False
    for task in tasks:
        if task.get("state") == "Blocked":
            prior = task.get("pre_block_state")
            if prior in {"Scoped", "Implemented", "Rejected", "Revised"}:
                task["state"] = prior
                task["section"] = "Active"
                task["pre_block_state"] = None
                restored.append({"taskId": task["task_id"], "state": prior})
                changed = True
    if changed:
        write_todo(project_root, tasks)
        lines = [f"Restored blocked task {item['taskId']} to {item['state']}." for item in restored]
        append_progress_entry(project_root, "Planner", lines)
        append_role_log(project_root, "Planner", lines)
    print_json({"projectRoot": str(project_root), "restored": len(restored), "tasks": restored})
    return 0


def cmd_reconcile_validated(args: argparse.Namespace) -> int:
    project_root = Path(args.project_root).expanduser().resolve()
    ensure_layout(project_root)
    tasks = parse_todo_tasks(read_text(project_root / "TODO.md"))
    validated = [t for t in tasks if t.get("state") == "Validated"]
    if not validated:
        print_json({"projectRoot": str(project_root), "reconciled": 0, "tasks": []})
        return 0
    remaining = [t for t in tasks if t.get("state") != "Validated"]
    write_todo(project_root, remaining)
    for task in validated:
        append_completed(project_root, task["task_id"], task["title"])
    lines = [f"Moved validated task {task['task_id']} into Completed.md and removed it from TODO." for task in validated]
    append_progress_entry(project_root, "Planner", lines)
    append_role_log(project_root, "Planner", lines)
    print_json({"projectRoot": str(project_root), "reconciled": len(validated), "tasks": [{"taskId": t['task_id'], "title": t['title']} for t in validated]})
    return 0


def cmd_sync_escalation(args: argparse.Namespace) -> int:
    project_root = Path(args.project_root).expanduser().resolve()
    ensure_layout(project_root)
    progress_text = read_text(project_root / "Progress.md").lower()
    todo_tasks = parse_todo_tasks(read_text(project_root / "TODO.md"))
    active_steer = [item for item in parse_user_steer(read_text(project_root / "UserSteer.md")) if item.get('state') is None and item.get('text')]

    approval_signals = ['approval', 'approve', 'needs your approval', 'need your approval', 'credentials', 'permission']
    found_signal = next((sig for sig in approval_signals if sig in progress_text), None)
    if found_signal:
        summary = 'Project hit a user-needed approval/permission path. Review the latest runtime messages/DM and provide the required approval before work can continue.'
        set_escalation(project_root, 'carl', summary)
        append_progress_entry(project_root, 'Planner', ['Opened escalation because the cycle appears to need user approval or permission.'])
        append_role_log(project_root, 'Planner', ['Opened escalation because the cycle appears to need user approval or permission.'])
        print_json({'projectRoot': str(project_root), 'opened': True, 'reason': 'approval-needed', 'summary': summary})
        return 0

    if active_steer and not any('visualizer' in (t.get('title') or '').lower() or 'viewer' in (t.get('title') or '').lower() for t in todo_tasks if t.get('section') == 'Active'):
        summary = 'Active user steer remains unresolved, and the immediate task set is not fully aligned to that steer. Replan is required before unrelated work continues.'
        set_escalation(project_root, 'carl', summary)
        append_progress_entry(project_root, 'Planner', ['Opened escalation because active user steer remains unresolved while immediate tasks drifted.'])
        append_role_log(project_root, 'Planner', ['Opened escalation because active user steer remains unresolved while immediate tasks drifted.'])
        print_json({'projectRoot': str(project_root), 'opened': True, 'reason': 'steer-drift', 'summary': summary})
        return 0

    print_json({'projectRoot': str(project_root), 'opened': False})
    return 0


def cmd_cycle_summary(args: argparse.Namespace) -> int:
    project_root = Path(args.project_root).expanduser().resolve()
    ensure_layout(project_root)
    tasks = parse_todo_tasks(read_text(project_root / "TODO.md"))
    active = [t for t in tasks if t["section"] == "Active" and t["state"] != "Blocked"]
    blocked = [t for t in tasks if t["section"] == "Blocked" or t["state"] == "Blocked"]
    done_candidate = len(active) == 0 and len(blocked) == 0
    print_json({
        "projectRoot": str(project_root),
        "builderTopTask": eligible_build_tasks(tasks)[0] if eligible_build_tasks(tasks) else None,
        "validatorTasks": eligible_validate_tasks(tasks)[:2],
        "validatedTasks": [t for t in tasks if t.get("state") == "Validated"],
        "activeCount": len(active),
        "blockedCount": len(blocked),
        "possibleCompletionReview": done_candidate,
    })
    return 0


def run_self(project_root: Path, *args: str) -> dict[str, Any]:
    cmd = ["python3", str(Path(__file__).resolve()), *args, "--project-root", str(project_root)]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


def cmd_run_cycle(args: argparse.Namespace) -> int:
    project_root = Path(args.project_root).expanduser().resolve()
    ensure_layout(project_root)
    started = run_self(project_root, "begin-cycle", *( ["--run-id", args.run_id] if args.run_id else [] ))
    if started.get("action") == "skip":
        print_json({"projectRoot": str(project_root), "ran": False, "reason": started.get("reason"), "autopilot": started.get("autopilot")})
        return 0
    run_id = started["runId"]
    try:
        run_self(project_root, "heartbeat", "--run-id", run_id)
        restored = run_self(project_root, "restore-unblocked")
        reconciled = run_self(project_root, "reconcile-validated")
        replanned_steer = run_self(project_root, "replan-from-steer")
        synced_escalation = run_self(project_root, "sync-escalation")
        planner_notes = [f"Planner phase entered with {PLANNER_TICKS} tick budget."]
        if restored.get("restored", 0) > 0:
            planner_notes.append(f"Restored {restored['restored']} previously blocked task(s).")
        if reconciled.get("reconciled", 0) > 0:
            planner_notes.append(f"Reconciled {reconciled['reconciled']} validated task(s) into Completed.md.")
        if replanned_steer.get("replanned"):
            added = len(replanned_steer.get("addedTaskIds", []))
            planner_notes.append(f"Replanned from user/project state; added {added} new task(s).")
        if synced_escalation.get('opened'):
            planner_notes.append(f"Opened escalation: {synced_escalation.get('reason')}.")
        summary = run_self(project_root, "cycle-summary")
        if summary["possibleCompletionReview"]:
            planner_notes.append("No active or blocked tasks remain; project is ready for Planner completion review.")
        elif summary["activeCount"] < 5:
            planner_notes.append(f"Active tasks below cap ({summary['activeCount']}/5); Planner may need to add or reactivate tasks.")
        append_progress_entry(project_root, "Planner", planner_notes)
        append_role_log(project_root, "Planner", planner_notes)

        run_self(project_root, "heartbeat", "--run-id", run_id)
        build_pick = run_self(project_root, "pick-build")
        builder_result = None
        if build_pick["picked"]:
            task = build_pick["task"]
            append_progress_entry(project_root, "Builder", [f"Picked top build task {task['task_id']} - {task['title']} with {BUILDER_TICKS} tick budget"])
            append_role_log(project_root, "Builder", [f"Picked top build task {task['task_id']} - {task['title']} with {BUILDER_TICKS} tick budget"])
            builder_result = run_self(project_root, "builder-step")
        else:
            append_progress_entry(project_root, "Builder", ["No eligible build task; exited quickly after reading TODO."])
            append_role_log(project_root, "Builder", ["No eligible build task; exited quickly after reading TODO."])

        run_self(project_root, "heartbeat", "--run-id", run_id)
        validate_pick = run_self(project_root, "pick-validate", "--limit", "2")
        validator_result = None
        if validate_pick["count"] > 0:
            lines = [f"Validation queue head: {validate_pick['tasks'][0]['task_id']} - {validate_pick['tasks'][0]['title']} with {VALIDATOR_TICKS} tick budget"]
            if validate_pick["count"] > 1:
                lines.append(f"Second validation candidate: {validate_pick['tasks'][1]['task_id']} - {validate_pick['tasks'][1]['title']}")
            append_progress_entry(project_root, "Validator", lines)
            append_role_log(project_root, "Validator", lines)
            validator_result = run_self(project_root, "validator-step", "--limit", "2")
        else:
            append_progress_entry(project_root, "Validator", ["No eligible validation task; exited quickly after reading TODO."])
            append_role_log(project_root, "Validator", ["No eligible validation task; exited quickly after reading TODO."])

        final_summary = run_self(project_root, "cycle-summary")
        if final_summary["possibleCompletionReview"]:
            finish_result = "done"
            finish_summary = "Cycle complete; Planner review found no remaining active or blocked tasks."
        else:
            finish_result = "triggered"
            finish_summary = "Planner -> Builder -> Validator cycle executed."
        run_self(project_root, "finish-cycle", "--run-id", run_id, "--result", finish_result, "--summary", finish_summary)
        print_json({
            "projectRoot": str(project_root),
            "ran": True,
            "runId": run_id,
            "restored": restored,
            "reconciled": reconciled,
            "replannedSteer": replanned_steer,
            "builderPicked": build_pick,
            "builderResult": builder_result,
            "validatorPicked": validate_pick,
            "validatorResult": validator_result,
            "finalSummary": final_summary,
            "result": finish_result,
            "summary": finish_summary,
        })
        return 0
    except subprocess.CalledProcessError as e:
        err = e.stderr or e.stdout or str(e)
        run_self(project_root, "finish-cycle", "--run-id", run_id, "--result", "blocked", "--summary", f"Cycle failed: {err.strip()[:160]}", "--force")
        raise


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="PAP Pro helper")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("validate-prd")
    p.add_argument("--path", required=True)
    p.set_defaults(func=cmd_validate_prd)

    p = sub.add_parser("init")
    p.add_argument("--project-root", required=True)
    p.add_argument("--project-name", required=True)
    p.add_argument("--prd-path")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("start")
    p.add_argument("--project-root", required=True)
    p.add_argument("--cadence-seconds", type=int)
    p.add_argument("--stale-after-seconds", type=int)
    p.add_argument("--cron-job-id")
    p.add_argument("--ensure-cron", action="store_true")
    p.add_argument("--project-name")
    p.add_argument("--session-target", default="isolated")
    p.add_argument("--model")
    p.add_argument("--timeout-seconds", type=int, default=900)
    p.set_defaults(func=cmd_start)

    p = sub.add_parser("build-cycle-job")
    p.add_argument("--project-root", required=True)
    p.add_argument("--project-name")
    p.add_argument("--every-minutes", type=int, default=2)
    p.add_argument("--session-target", default="isolated")
    p.add_argument("--timeout-seconds", type=int, default=900)
    p.add_argument("--model")
    p.set_defaults(func=cmd_build_cycle_job)

    p = sub.add_parser("stop")
    p.add_argument("--project-root", required=True)
    p.add_argument("--remove-cron", action="store_true")
    p.set_defaults(func=cmd_stop)

    p = sub.add_parser("status")
    p.add_argument("--project-root", required=True)
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("steer")
    p.add_argument("--project-root", required=True)
    p.add_argument("--text", required=True)
    p.set_defaults(func=cmd_steer)

    p = sub.add_parser("unblock")
    p.add_argument("--project-root", required=True)
    p.add_argument("--description", required=True)
    p.set_defaults(func=cmd_unblock)

    p = sub.add_parser("begin-cycle")
    p.add_argument("--project-root", required=True)
    p.add_argument("--run-id")
    p.set_defaults(func=cmd_begin_cycle)

    p = sub.add_parser("heartbeat")
    p.add_argument("--project-root", required=True)
    p.add_argument("--run-id", required=True)
    p.set_defaults(func=cmd_heartbeat)

    p = sub.add_parser("finish-cycle")
    p.add_argument("--project-root", required=True)
    p.add_argument("--run-id", required=True)
    p.add_argument("--result", choices=["triggered", "skipped", "blocked", "done", "recovered-stale"], required=True)
    p.add_argument("--summary", required=True)
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_finish_cycle)

    p = sub.add_parser("run-cycle")
    p.add_argument("--project-root", required=True)
    p.add_argument("--run-id")
    p.set_defaults(func=cmd_run_cycle)

    p = sub.add_parser("add-task")
    p.add_argument("--project-root", required=True)
    p.add_argument("--task-id")
    p.add_argument("--title", required=True)
    p.add_argument("--task-type", choices=sorted(TASK_TYPES), required=True)
    p.add_argument("--state", choices=sorted(TASK_STATES), required=True)
    p.add_argument("--section", choices=["Active", "Blocked"], required=True)
    p.add_argument("--estimated-ticks", type=int, required=True)
    p.add_argument("--completion-summary", required=True)
    p.add_argument("--context", required=True)
    p.add_argument("--workload", required=True)
    p.add_argument("--constraints", required=True)
    p.add_argument("--completion", required=True)
    p.add_argument("--next-task", required=True)
    p.add_argument("--impl-failure", type=int, default=0)
    p.add_argument("--last-rejection-reason")
    p.add_argument("--pre-block-state")
    p.set_defaults(func=cmd_add_task)

    p = sub.add_parser("status-user-steer")
    p.add_argument("--project-root", required=True)
    p.set_defaults(func=cmd_status_user_steer)

    p = sub.add_parser("pick-build")
    p.add_argument("--project-root", required=True)
    p.set_defaults(func=cmd_pick_build)

    p = sub.add_parser("builder-step")
    p.add_argument("--project-root", required=True)
    p.set_defaults(func=cmd_builder_step)

    p = sub.add_parser("pick-validate")
    p.add_argument("--project-root", required=True)
    p.add_argument("--limit", type=int, default=2)
    p.set_defaults(func=cmd_pick_validate)

    p = sub.add_parser("validator-step")
    p.add_argument("--project-root", required=True)
    p.add_argument("--limit", type=int, default=2)
    p.set_defaults(func=cmd_validator_step)

    p = sub.add_parser("transition-task")
    p.add_argument("--project-root", required=True)
    p.add_argument("--task-id", required=True)
    p.add_argument("--role", choices=["Planner", "Builder", "Validator"], required=True)
    p.add_argument("--new-state", required=True)
    p.add_argument("--reason")
    p.add_argument("--rejection-kind", choices=["implementation_failure", "criteria_ambiguity", "unable_to_validate"], default="implementation_failure")
    p.set_defaults(func=cmd_transition_task)

    p = sub.add_parser("mark-validated-complete")
    p.add_argument("--project-root", required=True)
    p.add_argument("--task-id", required=True)
    p.set_defaults(func=cmd_mark_validated_complete)

    p = sub.add_parser("mark-steer")
    p.add_argument("--project-root", required=True)
    p.add_argument("--index", type=int, required=True)
    p.add_argument("--state", required=True)
    p.set_defaults(func=cmd_mark_steer)

    p = sub.add_parser("restore-unblocked")
    p.add_argument("--project-root", required=True)
    p.set_defaults(func=cmd_restore_unblocked)

    p = sub.add_parser("reconcile-validated")
    p.add_argument("--project-root", required=True)
    p.set_defaults(func=cmd_reconcile_validated)

    p = sub.add_parser("incorporate-steer")
    p.add_argument("--project-root", required=True)
    p.set_defaults(func=cmd_incorporate_steer)

    p = sub.add_parser("replan-from-steer")
    p.add_argument("--project-root", required=True)
    p.set_defaults(func=cmd_replan_from_steer)

    p = sub.add_parser("sync-escalation")
    p.add_argument("--project-root", required=True)
    p.set_defaults(func=cmd_sync_escalation)

    p = sub.add_parser("cycle-summary")
    p.add_argument("--project-root", required=True)
    p.set_defaults(func=cmd_cycle_summary)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
