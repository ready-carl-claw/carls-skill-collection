#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

WORKSPACE = Path('/home/molt/.openclaw/workspace')
PAP_PRO = WORKSPACE / 'skills' / 'pap-pro' / 'scripts' / 'pap_pro.py'


def run_json(*args: str) -> dict[str, Any]:
    result = subprocess.run(['python3', str(PAP_PRO), *args], capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


def run_text(*args: str) -> str:
    result = subprocess.run(['python3', str(PAP_PRO), *args], capture_output=True, text=True, check=True)
    return result.stdout.strip()


def normalize_argv(argv: list[str]) -> list[str]:
    if argv and argv[0] == '/pap-pro':
        return ['pap-pro', *argv[1:]]
    return argv


def print_pretty(data: dict[str, Any]) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=False))


def cmd_validate_prd(args: argparse.Namespace) -> int:
    out = run_json('validate-prd', '--path', args.path)
    print_pretty(out)
    return 0 if out.get('usable') else 1


def cmd_init(args: argparse.Namespace) -> int:
    out = run_json('init', '--project-root', args.project_root, '--project-name', args.project_name, '--prd-path', args.prd_path)
    print_pretty(out)
    return 0


def cmd_start(args: argparse.Namespace) -> int:
    pap_args = ['start', '--project-root', args.project_root, '--ensure-cron', '--project-name', args.project_name]
    if args.session_target:
        pap_args.extend(['--session-target', args.session_target])
    if args.model:
        pap_args.extend(['--model', args.model])
    if args.cadence_seconds is not None:
        pap_args.extend(['--cadence-seconds', str(args.cadence_seconds)])
    if args.stale_after_seconds is not None:
        pap_args.extend(['--stale-after-seconds', str(args.stale_after_seconds)])
    if args.timeout_seconds is not None:
        pap_args.extend(['--timeout-seconds', str(args.timeout_seconds)])
    out = run_json(*pap_args)
    triggered = None
    if args.run_now:
        triggered = run_json('run-cycle', '--project-root', args.project_root)
    print_pretty({'start': out, 'initialRun': triggered})
    return 0


def cmd_stop(args: argparse.Namespace) -> int:
    pap_args = ['stop', '--project-root', args.project_root]
    if args.remove_cron:
        pap_args.append('--remove-cron')
    out = run_json(*pap_args)
    print_pretty(out)
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    out = run_json('status', '--project-root', args.project_root)
    print_pretty(out)
    return 0


def cmd_steer(args: argparse.Namespace) -> int:
    out = run_json('steer', '--project-root', args.project_root, '--text', args.text)
    print_pretty(out)
    return 0


def cmd_unblock(args: argparse.Namespace) -> int:
    out = run_json('unblock', '--project-root', args.project_root, '--description', args.description)
    print_pretty(out)
    return 0


def cmd_run_cycle(args: argparse.Namespace) -> int:
    out = run_json('run-cycle', '--project-root', args.project_root)
    print_pretty(out)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description='pap-pro command wrapper')
    sub = parser.add_subparsers(dest='command', required=True)

    p = sub.add_parser('validate-prd')
    p.add_argument('--path', required=True)
    p.set_defaults(func=cmd_validate_prd)

    p = sub.add_parser('init')
    p.add_argument('--project-root', required=True)
    p.add_argument('--project-name', required=True)
    p.add_argument('--prd-path', required=True)
    p.set_defaults(func=cmd_init)

    p = sub.add_parser('start')
    p.add_argument('--project-root', required=True)
    p.add_argument('--project-name', required=True)
    p.add_argument('--session-target', default='isolated')
    p.add_argument('--model')
    p.add_argument('--cadence-seconds', type=int)
    p.add_argument('--stale-after-seconds', type=int)
    p.add_argument('--timeout-seconds', type=int, default=900)
    p.add_argument('--run-now', dest='run_now', action='store_true', default=True)
    p.add_argument('--no-run-now', dest='run_now', action='store_false')
    p.set_defaults(func=cmd_start)

    p = sub.add_parser('stop')
    p.add_argument('--project-root', required=True)
    p.add_argument('--remove-cron', dest='remove_cron', action='store_true', default=True)
    p.add_argument('--keep-cron', dest='remove_cron', action='store_false')
    p.set_defaults(func=cmd_stop)

    p = sub.add_parser('status')
    p.add_argument('--project-root', required=True)
    p.set_defaults(func=cmd_status)

    p = sub.add_parser('steer')
    p.add_argument('--project-root', required=True)
    p.add_argument('--text', required=True)
    p.set_defaults(func=cmd_steer)

    p = sub.add_parser('unblock')
    p.add_argument('--project-root', required=True)
    p.add_argument('--description', required=True)
    p.set_defaults(func=cmd_unblock)

    p = sub.add_parser('run-cycle')
    p.add_argument('--project-root', required=True)
    p.set_defaults(func=cmd_run_cycle)

    return parser


def main() -> int:
    argv = normalize_argv(sys.argv[1:])
    parser = build_parser()
    args = parser.parse_args(argv[1:] if argv and argv[0] == 'pap-pro' else argv)
    return args.func(args)


if __name__ == '__main__':
    raise SystemExit(main())
