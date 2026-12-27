---
"mrbinnacle-skills": patch
---

The Pi mechanisms, `im-up` and `im-down` no longer report a handoff or an edit as checked when the check did not run.

- Starting Pi in a subfolder now uses the `.pi/engineering-env.json` at the repository root. Pi must have a saved decision to trust the root: run `/trust` there once. Without it, the packet commands refuse and `verify-gate` shows a notice.
- A misspelled or unknown key in that file, or in `.claude/session-boundary.json`, is now named. The packet commands, `im-up`, `im-down` and the reviewer refuse until you correct or remove it. If you kept a comment in an extra key, remove it.
- `verify-gate` now keeps asking about an edit that landed while the check was still running. `make test-fixtures`, `npm run check-in` and other names that only start like a check no longer count as one.
- `verify-gate` no longer counts a check that sits behind a command that ends the shell inside an `if` or a loop, such as `if true; then exit 0; fi; npm test`.
- A handoff claim proved by a path must name one inside the repository, and one proved by a commit must give the commit's id, not `HEAD`, a branch or a tag. A packet that breaks this is refused, so correct the claim or mark it `unverified`.
- `/packet-open` no longer takes a README in the packet folder for the latest packet, and it refuses a packet whose set-aside worktree was deleted from disk.
- `im-up` and `im-down` refuse a `receiver_checks` entry with no command, which counted as passed when the command was empty. They also refuse a config or packet that gives the same key twice, because the second value hid the first.
- A receiver check that edits a tracked file and tells git not to look at it now refuses the packet, like any other check that changes a tracked file.
