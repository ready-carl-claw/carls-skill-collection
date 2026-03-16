# PAP state schema

Use `.pap.json` in the project root for explicit PAP operational state.

## Suggested shape

```json
{
  "projectName": "Project Auto Pilot",
  "projectSlug": "project-auto-pilot",
  "projectRoot": "/abs/path/to/[PAP]Project Auto Pilot",
  "autopilotEnabled": false,
  "cadencePreset": "default",
  "cadenceMinutes": 10,
  "cronJobId": null,
  "papCategoryName": "PAP",
  "papChannelName": "project-auto-pilot-pap",
  "papChannelId": null,
  "runCount": 0,
  "todosClearedCount": 0,
  "userSteersFulfilledCount": 0,
  "lastRunAt": null,
  "lastRunResult": null,
  "lastBlockers": [],
  "createdAt": "2026-03-15T00:00:00Z",
  "updatedAt": "2026-03-15T00:00:00Z"
}
```

## Field semantics

- `projectName`: human display name.
- `projectSlug`: filesystem-safe and channel-safe slug.
- `projectRoot`: absolute path to the PAP project folder.
- `autopilotEnabled`: whether future cycles should run.
- `cadencePreset`: one of `default`, `slow`, `aggressive`, or a later custom value.
- `cadenceMinutes`: explicit current cadence in minutes.
- `cronJobId`: the OpenClaw cron job id. Only `/pap start` and `/pap stop` should update this.
- `papCategoryName`: currently fixed to `PAP` in v1.
- `papChannelName`: expected report channel name, usually `<project-slug>-pap`.
- `papChannelId`: Discord channel id once created.
- `runCount`: increment after each finished cycle.
- `todosClearedCount`: increment when one or more TODO items are actually completed and removed/resolved.
- `userSteersFulfilledCount`: increment when a steer item is marked `[done]`.
- `lastRunAt`: UTC ISO timestamp of the latest finished cycle.
- `lastRunResult`: short result label such as `success`, `partial`, `blocked`, `failed`.
- `lastBlockers`: short array of unresolved blockers from the last cycle.
- `createdAt` / `updatedAt`: UTC ISO timestamps.

## Counter discipline

- Prefer explicit counters in `.pap.json` over re-parsing all history every time.
- Update counters only after durable file updates are complete.
- Do not silently reset counters when retrofitting an existing project. If you cannot infer history safely, initialize to `0` and say so in the first status summary.
