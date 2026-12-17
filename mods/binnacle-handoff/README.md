# binnacle-handoff

End a Claude Code session and start the next one from a packet that `im-down` accepted, with one command and one answer.

Type `/handoff` and what comes next:

```text
/handoff add tests for the retry path
```

1. Claude runs the [`im-down`](../../skills/engineering/im-down/SKILL.md) skill. It commits the session state and writes a packet: what was done, what failed, what was decided and the exact next action.
2. `im-down` checks its own packet. The mod waits for that check to say `ACCEPTED`, records the packet, then confirms before each step that the packet has not changed since it was recorded and that the branch, the commit and every tracked file still match.
3. The mod asks whether to start a fresh session. The question names the next action and any files that are in no commit, and reminds you to read `im-down`'s safe-to-clear note. Nothing is cleared until you choose **Start fresh**.
4. The fresh session runs the [`im-up`](../../skills/engineering/im-up/SKILL.md) skill on the packet. `im-up` gives its own verdict and runs your project's checks. The command to type is already on screen, in case `im-up` does not start.

## Use

| Command | What it does |
| --- | --- |
| `/handoff <what comes next>` | Writes the packet, then asks before it starts the fresh session. |
| `/handoff go` | Starts the fresh session from a handoff you kept for later. It asks again if the list of files in no commit has changed. |
| `/handoff cancel` | Drops the handoff. If `im-down` has not started, it never does. If it has, its commit and packet stay. |
| `/handoff setup` | Adds `.claude/session-boundary.json` to a project that has none. It never replaces one. |

Run `/handoff setup` once in each project, then commit the file. Add your test command to `receiver_checks` in that file if the next session should run it before any work.

## Before /clear

In a project set up for handoffs, the mod asks before `/clear` when no accepted handoff matches the current commit. Escape keeps the session. If you type `/clear` again within a minute, it clears without asking. To turn the question off, set "When you type /clear with no handoff" to `off` in `/config`. Resume, rewind and branch are never stopped.

With a handoff ready, `/clear` clears without asking and does not run `im-up`. The mod shows the command to start from the handoff. `/handoff go` does both.

The mod also asks when another plugin tries to clear the session. This is a reminder, not a lock: if the mod fails, the clear goes ahead.

## What it can and cannot do

- **The mod runs only `git rev-parse`, `git branch` and `git status`.** It does not run the commands in your project's config, because a mod's process calls ask no permission. The skills run those through Claude, under your permission rules.
- Only you can start a handoff, by typing it in the terminal. Another plugin, a script or a phone session cannot.
- One answer starts one fresh session, from one packet. If you cancel, start another handoff, change the packet or move to another session, the answer no longer counts.
- The mod reads `im-down`'s verdict from the output of the check that Claude ran. It trusts Claude to have run the real one. The verdict names the packet by its ID, not by its contents, so an edit in the moment between the verdict and the mod recording the file would go unseen. `im-up`'s verdict in the new session does not depend on that.
- `im-down` also tells you whether it is safe to clear, such as whether a long job is still running or a branch is not pushed. The mod cannot see those, so the question sends you to that note.
- A packet is only as good as what Claude wrote in it. The checks cover the commit, the claims that name a probe and your project's commands, not whether the story is complete.
- Each handoff makes one commit on your current branch, because `im-down` does.

## Requirements

Claude Code 2.1.333 or later, in a terminal session, in a git repository, with Python for the two skills. The manifest declares the version, which Claude Code 2.1.323 and later enforce at install. The `mrbinnacle-engineering` plugin holds the skills and installs with this mod. Loose copies of `im-down` and `im-up` are not used.

## Status

**Not yet run in a live Claude Code session, and not yet in the marketplace.** On 2026-12-16, on Linux:

- Claude Code 2.1.351's `claude plugin validate --strict` passed. It skips type checks for a mod with dependencies, so they were run on a copy without that field, and passed.
- 46 tests passed in a stand-in for the session, with real git repositories. In the main one, the collection's `im-down` scripts wrote and accepted the packet, and the `im-up` open script returned `ACCEPTED`. A test failed for each of 41 protections removed on purpose.

A live session still has to show that `/clear` can be held, that `im-down`'s verdict reaches the mod, that the fresh session opens and that `im-up` starts there by itself.
