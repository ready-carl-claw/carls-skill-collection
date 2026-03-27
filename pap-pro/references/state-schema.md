# PAP Pro state schema

Use `.pap.json` in the project root as the pap-pro runtime ledger only.

## Canonical shape

```json
{
  "autopilot": {
    "enabled": false,
    "status": "disabled",
    "currentRunId": null,
    "startedAt": null,
    "updatedAt": null,
    "lastFinishedAt": null,
    "lastResult": null,
    "lastSummary": null,
    "staleAfterSeconds": 900,
    "cadenceSeconds": 120,
    "cronJobId": null
  }
}
```

## Field semantics

- `enabled`: whether autopilot should run at all
- `status`: `idle | running | blocked | done | disabled`
- `currentRunId`: identifier for the active run
- `startedAt`: UTC ISO timestamp when the current run started
- `updatedAt`: heartbeat timestamp for the active run
- `lastFinishedAt`: UTC ISO timestamp for the most recent completed run
- `lastResult`: `triggered | skipped | blocked | done | recovered-stale`
- `lastSummary`: short human-readable summary of the last run
- `staleAfterSeconds`: stale detection threshold
- `cadenceSeconds`: scheduler cadence target
- `cronJobId`: optional linked scheduler job id when pap-pro is running under cron

## Discipline

- `.pap.json` is runtime state only
- task-specific history belongs in `TODO.md`, task files, logs, and `Progress.md`
- use `updatedAt` plus stale detection; do not collapse runtime truth to a single boolean
