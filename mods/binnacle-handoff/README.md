# binnacle-handoff

End a Claude Code session and start the next one from a checked packet, with one command and one answer.

Type `/handoff` and what comes next:

```text
/handoff add tests for the retry path
```

1. Claude runs the [`im-down`](../../skills/engineering/im-down/SKILL.md) skill. It commits the session state and writes a packet: what was done, what failed, what was decided and the exact next action.
2. The mod checks that the packet is finished and matches the current branch and commit, with nothing uncommitted.
3. It asks whether to start a fresh session. Nothing is cleared until you choose **Start fresh**.
4. The fresh session runs the [`im-up`](../../skills/engineering/im-up/SKILL.md) skill on the packet. That skill runs your project's checks and refuses a packet that no longer holds.

## Use

| Command | What it does |
| --- | --- |
| `/handoff <what comes next>` | Writes the packet, then asks before it starts the fresh session. |
| `/handoff go` | Starts the fresh session from a packet you kept for later. |
| `/handoff cancel` | Drops the handoff. A packet already written stays on disk. |
| `/handoff setup` | Adds `.claude/session-boundary.json` to a project that has none. It never replaces one. |

Run `/handoff setup` once in each project, then commit the file. Add your test command to `receiver_checks` in that file if the next session should run it before any work.

## Before /clear

In a project set up for handoffs, the mod asks before `/clear` when no packet matches the current commit. Escape keeps the session. If you type `/clear` again within a minute, it clears without asking. To turn the question off, set "When you type /clear with no handoff" to `off` in `/config`. Resume, rewind and branch are never stopped.

## What it can and cannot do

- **The mod runs only `git rev-parse`, `git branch` and `git status`.** It does not run the commands in your project's config, because a mod's process calls ask no permission. The skills run those through Claude, under your permission rules.
- Only you can start a handoff, by typing it in the terminal. Another plugin, a script or a phone session cannot.
- The mod's own check is a quick look that saves you a fresh session `im-up` would refuse. The verdict is `im-up`'s.
- A packet is only as good as what Claude wrote in it. The checks cover the commit, the claims that name a probe and your project's commands, not whether the story is complete.
- Each handoff makes one commit on your current branch, because `im-down` does.

## Requirements

Claude Code 2.1.333 or later, in a terminal session, in a git repository, with Python for the two skills. The manifest declares the version, which Claude Code 2.1.323 and later enforce at install. The `mrbinnacle-engineering` plugin holds the skills and installs with this mod.

## Status

**Not yet run in a live Claude Code session, and not yet in the marketplace.** On 2026-12-16, on Linux:

- Claude Code 2.1.351's `claude plugin validate --strict` passed. It skips type checks for a mod with dependencies, so they were run on a copy without that field, and passed.
- 20 tests passed in a stand-in for the session, with real git repositories. In the main one, the collection's `im-down` close script wrote the packet and the `im-up` open script returned `ACCEPTED`. A test failed for each of 12 protections removed on purpose.

A live session has to show that `/clear` can be held, that the fresh session opens and that `im-up` starts there by itself. If that last step fails, the mod shows the command to type.
