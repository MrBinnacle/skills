---
"mrbinnacle-skills": patch
---

A handoff or an edit no longer counts as checked when the check did not run, or when files changed after it.

- Pi started in a subfolder now uses the `.pi/engineering-env.json` at the repository root. Run `/trust` once at the root; until then the packet commands refuse and `verify-gate` shows a notice.
- A packet is refused when uncommitted files changed after the close, even files that were already changed then. `im-up` did not compare uncommitted work before. Packets from earlier versions still open, with a note.
- An unknown or repeated config key, or a receiver check with no command, now stops the handoff and is named. Correct or remove it.
- A claim must be proved by a path inside the repository or by a commit's own id, not `HEAD` or a branch. Correct the claim or mark it `unverified`.
- `verify-gate` keeps asking about an edit made while the check was running, and no longer accepts commands that only look like a check, such as `make test-fixtures`.
