# pap-pro testing quickstart

Use this when manually testing pap-pro end to end.

## Command wrapper

Primary wrapper:

```bash
python3 /home/molt/.openclaw/workspace/skills/pap-pro/scripts/pap_pro_cli.py
```

It supports these subcommands:
- `validate-prd`
- `init`
- `start`
- `status`
- `steer`
- `unblock`
- `stop`
- `run-cycle`

`start` defaults to:
- creating a real cron job
- running one immediate cycle

`stop` defaults to:
- disabling autopilot
- removing the linked cron job

## Minimal manual smoke test

```bash
TMP=$(mktemp -d /tmp/pap-pro-manual-XXXXXX)

cat > "$TMP/PRD.md" <<'EOF'
# Manual Test PRD

## Goal
- Create a testable pap-pro project.

## Requirements
- Support init/start/status/stop.
- Start should create cron and run one immediate cycle.

## Success Criteria
- The command wrapper works end to end.
EOF

python3 /home/molt/.openclaw/workspace/skills/pap-pro/scripts/pap_pro_cli.py validate-prd --path "$TMP/PRD.md"
python3 /home/molt/.openclaw/workspace/skills/pap-pro/scripts/pap_pro_cli.py init --project-root "$TMP" --project-name "Manual Test" --prd-path "$TMP/PRD.md"
python3 /home/molt/.openclaw/workspace/skills/pap-pro/scripts/pap_pro.py add-task --project-root "$TMP" --task-id T-001 --title "Initial build slice" --task-type build --state Scoped --section Active --estimated-ticks 2 --completion-summary "A first testable task exists" --context "Need a realistic active task for smoke testing." --workload "Keep it simple." --constraints "No extra complexity." --completion "Task remains visible to builder." --next-task "Validate outputs"
python3 /home/molt/.openclaw/workspace/skills/pap-pro/scripts/pap_pro_cli.py start --project-root "$TMP" --project-name "Manual Test"
python3 /home/molt/.openclaw/workspace/skills/pap-pro/scripts/pap_pro_cli.py status --project-root "$TMP"
python3 /home/molt/.openclaw/workspace/skills/pap-pro/scripts/pap_pro_cli.py stop --project-root "$TMP"

echo "$TMP"
```

## Useful notes

- The runtime ledger lives at `.pap.json`.
- Shared project files live in the project root.
- `Completed.md` is updated when validated tasks are reconciled.
- `Escalation.md` clearing enables blocked-task restoration on the next cycle.

## Current capability

The worker cycle is now usable on a real project for PAP-style task orchestration:
- Builder advances the top eligible build task through Builder-owned states
- Validator advances eligible validation tasks through Validator-owned states
- Planner restores cleared blocked tasks, reconciles validated work into `Completed.md`, and closes the project when the queue is empty

## Known current limitation

This is now usable as a project autopilot, but the Builder/Validator phases are still generic state-advancement helpers rather than domain-aware implementers/verifiers.
In other words: the PAP lifecycle is real, but the task execution intelligence is still intentionally lightweight unless you extend the worker behavior further.
