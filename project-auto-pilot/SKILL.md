---
name: project-auto-pilot
description: Create, retrofit, and operate a Project Auto Pilot (/pap) workflow for a project folder that advances itself via a single cron-driven execution loop. Use when a user wants a project to maintain PRD/plan/progress/todo/steer files, create a dedicated Discord PAP channel, run a powerful autonomous work cycle on a fixed cadence, pause/resume manually with /pap start and /pap stop, or convert an existing project into this format.
---

# Project Auto Pilot

Use this skill to set up and operate a project that can make bounded progress on its own between human interventions.

## Core contract

A PAP project lives in exactly one folder and keeps all operational truth inside that folder.

Required files:
- `PRD.md` — project goal, requirements, success criteria
- `Plan.md` — current system design, sequencing, dependencies, validation plan
- `progress.md` — grounded status against the current plan
- `TODO.md` — immediate next steps only, max 5 items
- `User-Steer.md` — timestamped human steer log; newest unfinished steer wins
- `.pap.json` — explicit machine-readable PAP state

Folder convention:
- Working directory: `<session-base>/[PAP]<project name>/`
- Confirm the folder path with the user before creating it.
- Keep one project per folder. Do not mix projects.

## Command surface to implement

Support this v1 user-facing surface:
- `/pap init <project name>`
- `/pap start`
- `/pap stop`
- `/pap status`
- `/pap steer <text>`

Alias rule:
- Plain `pap ...` should be treated the same as `/pap ...`.
- In particular, `pap steer <text>` should behave exactly like `/pap steer <text>` so voice input can steer PAP naturally.

If the current surface cannot register literal slash commands, still follow this behavior when the user asks in plain language.

## Operating rules

### `/pap init <project name>`

1. Confirm the target folder path with the user.
2. Detect whether the folder is already PAP-compatible.
3. If not compatible, ask focused questions and retrofit the project into compliance.
4. Ensure all canonical docs exist and are up to date.
5. Create `.pap.json` if missing.
6. Do not start cron yet unless the user separately asks for `/pap start`.

Use `scripts/pap.py init ...` for deterministic scaffolding and state creation.

### `/pap start`

Before starting:
1. Re-read `PRD.md`, `Plan.md`, `progress.md`, `TODO.md`, `User-Steer.md`, `.pap.json`.
2. Validate that `TODO.md` has at most 5 active items.
3. Ensure docs are current and consistent enough for autonomous work.
4. Ensure a Discord category named `PAP` exists.
5. Ensure a channel named `<project-slug>-pap` exists under that category.
6. Tighten `TODO.md` into concrete execution-ready tasks if needed.
7. Check whether the PAP cron job already exists.
8. If it does not exist, create it.
9. If it already exists, enable/start it instead of creating a duplicate.
10. Maintain exactly one cron job for this project.
11. Immediately kick off one run after start succeeds; do not wait for the next scheduled interval.

Cadence defaults:
- default: every 10 minutes
- slow preset: every 20 minutes
- aggressive preset: every 5 minutes
- no time-window rules in v1

Important constraint:
- The PAP execution agent may not create additional cron jobs.
- The PAP execution agent may not update its own cron job.
- `/pap start` and `/pap stop` are the only places that manage cron state.

### `/pap stop`

1. Disable future cron runs.
2. Prefer disabling the existing cron job over deleting it.
3. If a run is currently executing, do not interrupt it.
4. Tell the user a run is in flight and that stop will take effect for the next cycle.
5. Preserve `.pap.json`, the cron job id when possible, and the project docs so `/pap start` can resume quickly later.
6. Only delete/remove the cron if the platform cannot cleanly disable it or the existing job is irrecoverably invalid.

### `/pap steer <text>`

Append a new timestamped steer entry to `User-Steer.md`.
- newest unfinished steer has priority
- completed steer items should be marked `[done]`
- do not delete steer history
- preserve the markdown structure and formatting of `User-Steer.md` when appending or marking entries; do not leave contradictory placeholders like `None right now.` when entries exist
- `/pap steer` is a write-only control-plane action; by itself it should only record steer and confirm priority
- do not treat `/pap steer` as implicit permission for the current main agent to start doing the project work immediately
- actual project execution should happen in a PAP run, or via a separate explicit user request for hands-on work

Use `scripts/pap.py steer ...` for deterministic append behavior.

### `/pap status`

Report:
- autopilot enabled/disabled
- cadence preset / minutes
- cron cycles run
- TODOs cleared
- user steers fulfilled
- last run time/result
- rough completion percent inferred from PRD + Plan + progress
- current blockers if any

Use `scripts/pap.py status ...` to compute the explicit metrics from `.pap.json`.
Narrative percent can remain a rough agent judgment.

## Cron-run behavior

Each cron cycle should:
1. Open the PAP project folder first.
2. Read `User-Steer.md` first.
3. If there is fresh unfinished steer, reconcile it into `PRD.md`, `Plan.md`, `TODO.md`, and `progress.md` before execution.
4. Rewrite `TODO.md` first if the current items are vague, thematic, or not execution-ready.
5. Read `TODO.md` and select the highest-leverage non-blocked item(s) from the max-5 list.
6. Work for up to the configured execution budget and try to use most of that budget.
7. Use whatever Kevin-grade tools are needed to make real progress.
8. If the highest-leverage work requires editing declared runtime target paths, do that directly instead of drifting into patch-prep or markdown-heavy substitute work.
9. If blocked on one item, continue with other useful work when possible.
10. Do not stop early after 1-2 trivial tasks unless meaningful work is genuinely exhausted or blocked.
11. Before exiting, reconcile the run back into the PAP files so `progress.md` and especially `TODO.md` reflect post-run reality rather than pre-run intent.
12. `TODO.md` should normally change after any meaningful run: completed items removed, partials rewritten into concrete remaining steps, and next actions reordered based on what was learned.
13. If the project appears effectively complete, explicitly test the PAP exit criteria before selecting more work.
14. PAP exit criteria are met only when both of these are true:
- based on `PRD.md`, `Plan.md`, and `progress.md`, the major necessary work is complete and any remaining work is only small, incremental, or low-value polish
- all user steer is fulfilled, meaning there are no unfinished steer items left in `User-Steer.md`
15. When PAP exit criteria are met:
- update `progress.md` and `TODO.md` to reflect that the project is effectively complete
- write that conclusion clearly in the PAP channel summary
- disable the project cron job so autopilot stops looping on low-value work
- persist `.pap.json` with autopilot off while preserving resumability when appropriate
16. Post a concise run summary in the PAP channel, including how `TODO.md` changed and an early-exit reason if most of the work budget was not used.

The end-of-run file dump/update step is outside the 8-minute execution budget.

## PAP run summary format

Use this minimum report shape in the PAP channel after each run:
- begin the message with this divider on its own line:
  `🟢🟢🟢🟢🟢🟢🟢🟢`
- run start time
- selected TODO item(s)
- what changed
- validations run and result
- blockers and required human action
- whether `User-Steer.md` changed or was fulfilled
- exact next TODO list
- whether autopilot remains on

Keep it concise but include concrete file paths and artifacts when useful.

## State file

Keep explicit operational state in `.pap.json` inside the project folder.
Recommended keys:
- `projectName`
- `projectSlug`
- `projectRoot`
- `autopilotEnabled`
- `cadencePreset`
- `cadenceMinutes`
- `cronJobId`
- `papCategoryName`
- `papChannelName`
- `papChannelId`
- `runCount`
- `todosClearedCount`
- `userSteersFulfilledCount`
- `lastRunAt`
- `lastRunResult`
- `lastBlockers`
- `createdAt`
- `updatedAt`

Use `references/state-schema.md` as the reference shape.

## Helper script usage

### Initialize or retrofit the folder

```bash
python3 scripts/pap.py init \
  --base-dir "/path/to/session-base" \
  --project-name "Project Name"
```

Optional flags:
- `--force` to overwrite missing/default boilerplate only when you have confirmed it is safe
- `--cadence-minutes 10`
- `--cadence-preset default|slow|aggressive`

### Append steer

```bash
python3 scripts/pap.py steer \
  --project-root "/path/to/[PAP]Project Name" \
  --text "New user steer goes here"
```

### Show explicit status metrics

```bash
python3 scripts/pap.py status \
  --project-root "/path/to/[PAP]Project Name"
```

### Render the cron run prompt

```bash
python3 scripts/build_cron_prompt.py \
  --template references/cron-run-template.md \
  --project-root "/path/to/[PAP]Project Name" \
  --project-name "Project Name" \
  --pap-channel "project-name-pap" \
  --execution-minutes 8
```

### Build the cron job payload

```bash
python3 scripts/build_cron_job.py \
  --project-root "/path/to/[PAP]Project Name" \
  --project-name "Project Name" \
  --pap-channel "project-name-pap" \
  --every-minutes 10 \
  --execution-minutes 8
```

### Persist runtime state changes

Start/runtime info:

```bash
python3 scripts/pap.py set-runtime \
  --project-root "/path/to/[PAP]Project Name" \
  --autopilot-enabled \
  --cron-job-id "job_123" \
  --pap-channel-id "channel_123"
```

Finished run:

```bash
python3 scripts/pap.py record-run \
  --project-root "/path/to/[PAP]Project Name" \
  --result partial \
  --todos-cleared 1 \
  --blocker "Need Carl decision on auth"
```

Stop/clear runtime linkage:

```bash
python3 scripts/pap.py clear-runtime \
  --project-root "/path/to/[PAP]Project Name"
```

## References

Read these when needed:
- `references/state-schema.md` — exact `.pap.json` structure and counter semantics
- `references/file-templates.md` — starter structure for the canonical markdown files
- `references/command-behavior.md` — expected behavior for `/pap init|start|stop|status|steer`
- `references/cron-run-template.md` — canonical cron `agentTurn` prompt template for PAP execution cycles
- `references/start-stop-plumbing.md` — how to create the cron payload and persist runtime state on start/stop/run completion

## Quality bar

Do not start autopilot on vague or stale docs.
If the project is only partially prepared, slow down, ask one focused question at a time, and get the project into a clean shape before enabling cron.
Do not accept fluffy TODOs. PAP works best when the TODO list contains concrete heavy-lift execution steps with named files, integrations, validations, and expected outputs, sized appropriately to the configured run budget.
