# PAP file templates

Use these as starter structures. Keep them lean and project-specific.

## `PRD.md`

```md
# <Project Name> PRD

## Goal
- What the project must achieve.

## Requirements
- Functional requirement 1
- Functional requirement 2

## Success Criteria
- Observable success signal 1
- Observable success signal 2
```

## `Plan.md`

```md
# <Project Name> Plan

## Current Design
- Main components
- How they connect

## Execution Sequence
1. Step or milestone 1
2. Step or milestone 2
3. Step or milestone 3

## Dependencies
- Internal dependency
- External dependency

## Validation Plan
- What must be tested or verified
```

## `progress.md`

```md
# <Project Name> Progress

## Current Status
- Grounded summary relative to `Plan.md`

## Completed
- Completed item tied to the plan

## In Progress
- Current active work

## Blockers
- None
```

## `TODO.md`

```md
# <Project Name> TODO

> Keep at most 5 active items.
> Every item must be concrete, execution-ready, and heavy enough to produce real progress.
> Include exact files/components/routes/validations when possible.

- [ ] Implement `<file/component>` to achieve `<specific behavior>`, wire it into `<integration point>`, then validate via `<test/browser check>`.
- [ ] Refactor `<module>` so `<specific constraint>` is satisfied, update dependent path `<x>`, then verify `<expected outcome>`.
- [ ] Add `<feature>` across `<backend/frontend/data path>`, migrate/update `<state/schema/config>` as needed, then confirm with `<explicit validation>`.
```

## `User-Steer.md`

```md
# <Project Name> User Steer

## Active Log
- [2026-03-15 16:57 UTC] Add the new user steer here.
- [done] [2026-03-15 16:58 UTC] Example fulfilled steer.
```

## `.pap.json`

See `references/state-schema.md`.
