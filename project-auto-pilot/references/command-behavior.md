# PAP command behavior

Use this reference when implementing `/pap` handling in chat.

Alias rule:
- Treat `pap ...` exactly the same as `/pap ...`.
- Example: `pap steer fix the icon` must behave the same as `/pap steer fix the icon`.

## `/pap init <project name>`

Expected flow:
1. Confirm the exact target folder path with the user.
2. Run `scripts/pap.py init` against the chosen session base directory.
3. Inspect the generated or existing files.
4. If the project is partial or stale, ask focused follow-up questions and bring the docs into compliance.
5. Do not start autopilot unless the user explicitly asks.

## `/pap start`

Expected flow:
1. Read the project folder docs and `.pap.json`.
2. Validate TODO count <= 5.
3. Ensure docs are current enough for autonomous work.
4. Ensure Discord category `PAP` exists.
5. Ensure channel `<project-slug>-pap` exists under `PAP`.
6. Build the cron `agentTurn` message from `cron-run-template.md`.
7. Before enabling cron, tighten `TODO.md` if it currently contains vague or too-high-level items; turn it into max-5 concrete execution-ready tasks.
8. Check whether the PAP cron job already exists, preferably by `cronJobId` from `.pap.json`.
9. If the job exists, enable/start that existing job.
10. If the job does not exist, create a new cron job.
11. Maintain exactly one cron job for the project and avoid duplicates.
12. Persist `cronJobId`, `autopilotEnabled=true`, and PAP channel info into `.pap.json`.
13. Immediately trigger one run after start succeeds so the project begins making progress now instead of waiting for the next interval.
14. Announce that autopilot is on.

## `/pap stop`

Expected flow:
1. Read `.pap.json` and locate `cronJobId`.
2. Disable future cron runs by setting the existing job to `enabled=false`.
3. If a run is already in flight, do not interrupt it; tell the user stop applies after the current cycle.
4. Persist `autopilotEnabled=false` and keep all other state intact, including `cronJobId` when the disabled job still exists.
5. Only remove/delete the cron as a fallback when the platform cannot disable it cleanly or the job is already broken/missing.

## PAP self-conclusion behavior

Expected cron-agent behavior:
1. At the end of a run, evaluate whether `PRD.md`, `Plan.md`, and `progress.md` indicate that all major necessary work is complete.
2. Also require that all user steer is fulfilled and there are no unfinished steer items left in `User-Steer.md`.
3. If remaining work is only incremental, low-value, or polish-only and steer is fully satisfied, prefer concluding autopilot over generating filler TODOs.
4. In that conclusion case, the cron agent may disable its own cron job exactly once.
4. It must update `progress.md`, `TODO.md`, and `.pap.json` to make the conclusion explicit.
5. The PAP summary should clearly say autopilot concluded because the project crossed the completion threshold, not because of a crash or manual stop.

## `/pap status`

Expected flow:
1. Run `scripts/pap.py status`.
2. Add rough completion percent inferred from PRD + Plan + progress.
3. Surface blockers clearly.

## `/pap steer <text>`

Expected flow:
1. Append the new steer via `scripts/pap.py steer`.
2. Preserve the existing markdown structure of `User-Steer.md`; avoid leaving contradictory placeholders or malformed bullet structure when entries are added or marked done.
3. Confirm that the newest steer is now highest priority for the next run.
4. If autopilot is enabled, mention that the next cycle will reconcile it first.
5. Treat `/pap steer` as write-only by default: do not start doing the project work in the current main session unless the user separately and explicitly asks for hands-on execution.

## Reminder behavior while autopilot is on

If Carl starts interacting on the live project while autopilot is enabled, warn briefly:
- autopilot is currently on
- manual work may race with it
- suggest `/pap stop` before hands-on edits
