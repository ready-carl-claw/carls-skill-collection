#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path


def render_prompt(template: Path, project_root: str, project_name: str) -> str:
    rendered = subprocess.check_output(
        [
            "python3",
            str(Path(__file__).with_name("build_cycle_prompt.py")),
            "--template",
            str(template),
            "--project-root",
            project_root,
            "--project-name",
            project_name,
        ],
        text=True,
    )
    return rendered.strip()


def main() -> int:
    parser = argparse.ArgumentParser(description="Build an OpenClaw cron job payload for PAP Pro")
    parser.add_argument("--project-root", required=True)
    parser.add_argument("--project-name", required=True)
    parser.add_argument("--every-minutes", type=int, default=2)
    parser.add_argument("--session-target", default="isolated")
    parser.add_argument("--model")
    parser.add_argument("--timeout-seconds", type=int, default=900)
    args = parser.parse_args()

    template = Path(__file__).resolve().parent.parent / "references" / "worker-cycle-template.md"
    prompt = render_prompt(template, args.project_root, args.project_name)
    job = {
        "name": f"PAP Pro {args.project_name}",
        "schedule": {"kind": "every", "everyMs": args.every_minutes * 60 * 1000},
        "payload": {
            "kind": "agentTurn",
            "message": prompt,
            "timeoutSeconds": args.timeout_seconds,
        },
        "sessionTarget": args.session_target,
        "delivery": {"mode": "none"},
        "enabled": True,
    }
    if args.model:
        job["payload"]["model"] = args.model
    print(json.dumps(job, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
