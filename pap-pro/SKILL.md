---
name: pap-pro
description: Create and operate a PAP v2-style project autopilot with PRD-first init, a Planner -> Builder -> Validator loop, a runtime-ledger-only .pap.json, structured TODO/tasks files, and separate user commands under /pap-pro.
---

# PAP Pro

Use this skill to create and operate the separate `pap-pro` command surface.

Important:
- do not modify or reinterpret the existing `project-auto-pilot` skill
- `pap-pro` is a separate PAP v2-style skill
- do not invent behavior beyond `plans/pap-v2-autopilot-loop-spec.md`

## Command surface

Support this user-facing surface:
- `/pap-pro init`
- `/pap-pro start`
- `/pap-pro stop`
- `/pap-pro status`
- `/pap-pro steer <content>`
- `/pap-pro unblock <description>`

Alias rule:
- treat `pap-pro ...` exactly the same as `/pap-pro ...`

## Core contract

A `pap-pro` project keeps shared control-plane files in one project root:
- `PRD.md`
- `Plan.md`
- `TODO.md`
- `Progress.md`
- `UserSteer.md`
- `Escalation.md`
- `BugRepro.md`
- `Completed.md`
- `.pap.json`

And these sibling folders:
- `logs/`
- `docs/`
- `tests/`
- `tasks/`

Role-specific detailed logs:
- `logs/planner-log.md`
- `logs/builder-log.md`
- `logs/validator-log.md`

## `/pap-pro init`

This is PRD-first.

Rules:
1. Confirm the target project root path with the user.
2. Do not scaffold anything until `PRD.md` is usable.
3. If the user has not provided enough product detail, keep asking focused clarification questions until a usable `PRD.md` can be written.
4. Validate the PRD before scaffolding by using:

```bash
python3 skills/pap-pro/scripts/pap_pro.py validate-prd --path "/abs/path/to/PRD.md"
```

5. Only after the PRD is usable should you scaffold the remaining `pap-pro` layout:

```bash
python3 skills/pap-pro/scripts/pap_pro.py init \
  --project-root "/abs/path/to/project" \
  --project-name "Project Name" \
  --prd-path "/abs/path/to/PRD.md"
```

Notes:
- `init` refuses to scaffold if `PRD.md` is missing or not usable
- `init` writes the pap-pro file layout and a runtime-ledger-only `.pap.json`

## `/pap-pro start`

Do this:
1. Read `PRD.md`, `Plan.md`, `TODO.md`, `Progress.md`, `UserSteer.md`, `Escalation.md`, and `.pap.json`.
2. Confirm the project already has the pap-pro layout.
3. Set autopilot enabled with the preferred cadence from the spec.
4. Keep status aligned with the runtime ledger:
   - `disabled` -> `idle` when starting
   - preserve `done` if the project is already done
5. When operating the real runtime, create or re-enable exactly one cron job for the project and persist `cronJobId`.
6. Immediately trigger one cycle after start succeeds when the user wants the real runtime started now.

Use:

```bash
python3 skills/pap-pro/scripts/pap_pro.py start \
  --project-root "/abs/path/to/project" \
  --ensure-cron \
  --project-name "Project Name"
```

## `/pap-pro stop`

Disable autopilot in `.pap.json` and set status to `disabled`.
When stopping a real scheduled project, delete the linked cron job if `cronJobId` is present and clear the stored job id.
Prefer delete-and-recreate over pause/resume semantics so the next launch starts from a clean scheduler state.

Use:

```bash
python3 skills/pap-pro/scripts/pap_pro.py stop \
  --project-root "/abs/path/to/project" \
  --remove-cron
```

## `/pap-pro status`

Report:
- autopilot enabled/disabled
- runtime ledger status
- run id / timestamps
- task counts from `TODO.md`
- whether an escalation is currently open

Use:

```bash
python3 skills/pap-pro/scripts/pap_pro.py status --project-root "/abs/path/to/project"
```

## `/pap-pro steer <content>`

Append exactly one new steer line to `UserSteer.md` using indexed form:
- active: `- [N] <content>`
- done: `- [done][N] <content>`

Rules:
- do not use `[incorporated]`
- highest unresolved index wins
- planner should rebuild the immediate active task set from the highest unresolved steer instead of preserving unrelated active tasks
- do not return to unrelated work while any active steer remains unfulfilled
- do not mark a steer `[done]` unless the user-facing outcome described by that steer is actually satisfied

Use:

```bash
python3 skills/pap-pro/scripts/pap_pro.py steer \
  --project-root "/abs/path/to/project" \
  --text "prioritize auth stability over polish"
```

## `/pap-pro unblock <description>`

Command behavior:
1. Read `Escalation.md`.
2. Remove/clear the active escalation item.
3. Append a `[User]` entry to `Progress.md` describing what was unblocked.
4. Leave Planner to restore blocked tasks from `pre_block_state` on the next cycle.

Use:

```bash
python3 skills/pap-pro/scripts/pap_pro.py unblock \
  --project-root "/abs/path/to/project" \
  --description "use the shared Kevin Voice credentials"
```

## Runtime ledger helpers

`pap-pro` uses `.pap.json` as runtime ledger only.

Tick-budget rule for the PAP Pro cycle:
- Planner: 3 ticks
- Builder: 4 ticks
- Validator: 3 ticks

Planner should use the larger budget to replan carefully, remove stale validated work, align the active set to unresolved user steer, and surface any true user-needed blockers into `Escalation.md`.

Scheduler-facing helpers:

```bash
python3 skills/pap-pro/scripts/pap_pro.py begin-cycle --project-root "/abs/path/to/project"
python3 skills/pap-pro/scripts/pap_pro.py heartbeat --project-root "/abs/path/to/project" --run-id "<run-id>"
python3 skills/pap-pro/scripts/pap_pro.py finish-cycle \
  --project-root "/abs/path/to/project" \
  --run-id "<run-id>" \
  --result triggered \
  --summary "Planner/Builder/Validator cycle completed"
```

These helpers implement:
- skip when disabled
- skip when done
- skip when a healthy active run already exists
- recover stale runs using `updatedAt`
- mark start/heartbeat/finish in `.pap.json`
- restore blocked tasks from `pre_block_state` when `Escalation.md` is clear
- advance the top build task through Builder-owned state transitions
- advance eligible validation tasks through Validator-owned state transitions
- reconcile `Validated` tasks into `Completed.md` before final completion review
- preserve `done` state on later scheduler ticks

## Role boundaries

Planner:
- may read and write shared control-plane files
- owns `Plan.md`, `UserSteer.md`, `Escalation.md`, `Completed.md`, `tasks/`, and task blocking/unblocking
- must keep `Plan.md` strategic: current design truth, stage sequencing, and major direction changes only
- must treat `TODO.md` as the sole granular task ledger
- must not mirror the active task set into `Plan.md`
- must treat active user steer as the highest-priority planning input during replanning
- when user steer conflicts with an existing technical direction or prior optimization path, user steer wins and the plan should be updated accordingly

Builder:
- may read shared control-plane files except `UserSteer.md`
- may read/write implementation surfaces and `docs/`
- may write `logs/builder-log.md` and append to `Progress.md`
- may update `TODO.md` only for `Scoped -> Implemented` and `Rejected -> Revised`
- may not read or write `tests/`
- may not write `BugRepro.md`

Validator:
- may read shared control-plane files except `UserSteer.md`
- may read/write `tests/`
- may write `BugRepro.md`, `logs/validator-log.md`, and append to `Progress.md`
- may update `TODO.md` only for validation result transitions
- may not modify Builder implementation artifacts
- should not read `logs/builder-log.md` by default

Use `references/worker-cycle-template.md` when you need a spec-aligned cycle prompt.
