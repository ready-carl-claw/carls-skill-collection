# PAP start/stop plumbing

These helpers make `/pap start` and `/pap stop` deterministic.

## Build the cron job payload

```bash
python3 scripts/build_cron_job.py \
  --project-root "/abs/path/to/[PAP]Project Name" \
  --project-name "Project Name" \
  --pap-channel "project-name-pap" \
  --every-minutes 10 \
  --execution-minutes 8
```

This emits the JSON job object for `cron.add`.

## Preferred `/pap start` order

1. Read `.pap.json` and inspect `cronJobId`.
2. Check whether that job currently exists.
3. If the job exists, enable/start it.
4. If the job does not exist, create it from the generated payload.
5. Persist the resulting live `cronJobId` and runtime state back into `.pap.json`.
6. Ensure there is only one PAP cron for the project.

Recommended v1 fields:
- `schedule.kind = every`
- `payload.kind = agentTurn`
- `sessionTarget = isolated`
- `delivery.mode = none`

The PAP execution agent itself handles Discord summary posting.
After `/pap start`, also call cron immediate-run behavior for the job you just created or re-enabled.

## Persist runtime state on start

After creating the cron job and PAP Discord channel, persist runtime state:

```bash
python3 scripts/pap.py set-runtime \
  --project-root "/abs/path/to/[PAP]Project Name" \
  --autopilot-enabled \
  --cron-job-id "<job-id>" \
  --pap-channel-id "<channel-id>" \
  --pap-channel-name "project-name-pap" \
  --pap-category-name "PAP"
```

## Persist runtime state on stop

Preferred behavior: disable the existing cron job instead of deleting it. Keep `cronJobId` in `.pap.json` when the disabled job still exists so `/pap start` can re-enable it directly.

The same disable-preserve pattern should be used when a PAP cron run concludes that exit criteria are met and autopilot should stop itself.

Only clear/remove the cron linkage if the job was actually deleted or is irrecoverably invalid.

If the job must be cleared entirely:

```bash
python3 scripts/pap.py clear-runtime \
  --project-root "/abs/path/to/[PAP]Project Name"
```

## Persist run results after each cycle

The cron execution agent should first reconcile the run into `progress.md`, `TODO.md`, and any other changed project docs, then update `.pap.json` after those durable file updates:

```bash
python3 scripts/pap.py record-run \
  --project-root "/abs/path/to/[PAP]Project Name" \
  --result partial \
  --todos-cleared 1 \
  --steers-fulfilled 0 \
  --blocker "Waiting on Carl to choose auth strategy"
```

Use multiple `--blocker` flags when needed.
