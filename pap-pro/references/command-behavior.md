# PAP Pro command behavior

Use this reference when implementing `/pap-pro` handling in chat.

Alias rule:
- treat `pap-pro ...` exactly the same as `/pap-pro ...`

## `/pap-pro init`

Expected flow:
1. Confirm the exact project root path with the user.
2. Do not scaffold before `PRD.md` is usable.
3. If the PRD is unclear, keep asking focused clarification questions until it is usable.
4. Validate the candidate PRD:

```bash
python3 skills/pap-pro/scripts/pap_pro.py validate-prd --path "/abs/path/to/PRD.md"
```

5. Only after the PRD is usable, scaffold the project:

```bash
python3 skills/pap-pro/scripts/pap_pro.py init \
  --project-root "/abs/path/to/project" \
  --project-name "Project Name" \
  --prd-path "/abs/path/to/PRD.md"
```

Rules:
- `init` must refuse to scaffold if `PRD.md` is missing or unusable
- no speculative project structure beyond the spec

## `/pap-pro start`

Expected flow:
1. Read `.pap.json` and shared project files.
2. Confirm the project layout matches pap-pro.
3. Generate the scheduler payload with:

```bash
python3 skills/pap-pro/scripts/pap_pro.py build-cycle-job \
  --project-root "/abs/path/to/project"
```

4. Create or re-enable exactly one cron job for the project.
5. Enable autopilot in the runtime ledger and persist `cronJobId`.
6. Set status from `disabled` to `idle` when appropriate.
7. Keep any already-`done` project in `done`.
8. Immediately trigger one cycle after start succeeds when operating the real runtime.
9. Do not choose unresolved scheduler transport details beyond the spec.

## `/pap-pro stop`

Expected flow:
1. Read `.pap.json`.
2. Delete the linked cron job when `cronJobId` exists.
3. Clear `autopilot.cronJobId` after deletion.
4. Set `autopilot.enabled = false`.
5. Set `autopilot.status = disabled`.
6. Preserve timestamps and last-result fields.

Rule:
- prefer delete-and-recreate semantics for scheduler jobs rather than pause/resume

## `/pap-pro status`

Expected flow:
1. Run `scripts/pap_pro.py status`.
2. Summarize the runtime ledger and task counts.
3. Surface whether `Escalation.md` currently shows an open escalation.
4. Treat `TODO.md` as the task source of truth; do not infer task state from `Plan.md`.

## `/pap-pro steer <content>`

Expected flow:
1. Append one new indexed active steer line:
   `- [N] <content>` where `N` is the next index.
2. Preserve the hand-editable one-line format.
3. Do not use an `[incorporated]` state.
4. Only mark steer as `[done]` when the user-facing outcome described by that steer is actually fulfilled.
5. On the next Planner replan, select the highest unresolved steer index first.
6. Rewrite the immediate active task set from that steer and do not preserve unrelated active tasks.
7. While active steer remains unfulfilled, immediate tasks should stay focused on that steer rather than drifting back to unrelated work.

## `/pap-pro unblock <description>`

Expected flow:
1. Read `Escalation.md`.
2. Resolve the active escalation item.
3. Append a `[User]` entry to `Progress.md` describing what was unblocked.
4. Leave blocked-task restoration to Planner in the next cycle.

## Scheduler runtime helpers

Expected helper flow:
1. `build-cycle-job` emits the OpenClaw cron payload for the pap-pro worker cycle.
2. `begin-cycle` checks `.pap.json`.
3. Skip when disabled or done.
4. Skip when a healthy active run already exists.
5. If the active run is stale, record stale recovery and start a fresh run.
6. `heartbeat` refreshes `updatedAt`.
7. `finish-cycle` clears `currentRunId` and records the final runtime result.

Tick-budget rule:
- Planner 3
- Builder 4
- Validator 3

Planner responsibilities within its budget:
- remove validated tasks from immediate active work diligently
- if active steer exists, rebuild the immediate active set around that steer and suppress unrelated work
- if the cycle needs user approval, credentials, or another user-side unblock, create/update `Escalation.md` instead of leaving it silently clear
