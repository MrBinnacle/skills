---
"mrbinnacle-skills": patch
---

The Pi mechanisms, `im-up` and `im-down` no longer report a handoff or an edit as checked when the check did not run.

- Starting Pi in a subfolder now uses the `.pi/engineering-env.json` at the repository root. Pi must have a saved decision to trust the root: run `/trust` there once. Without it, the packet commands refuse and `verify-gate` shows a notice.
- A misspelled or unknown key in that file, or in `.claude/session-boundary.json`, is now named. The packet commands, `im-up`, `im-down` and the reviewer refuse until you correct or remove it. If you kept a comment in an extra key, remove it.
- `verify-gate` now keeps asking about an edit that landed while the check was still running. `make test-fixtures`, `npm run check-in` and other names that only start like a check no longer count as one.
