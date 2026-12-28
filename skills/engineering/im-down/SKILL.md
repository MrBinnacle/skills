---
name: im-down
description: Use when you are ending a Claude Code work session and the next session must resume from a verified packet instead of from conversational memory.
disable-model-invocation: true
---

# I'm Down

You are signing off. This skill is the producer side of the session-boundary contract. Its receiver is `im-up`.

## Stable contract

The next session must take the correct first action without trust in conversational memory.

The receiver contract in `PACKET-FORMAT.md` defines the producer output.

## Preflight

1. Read `.claude/session-boundary.json`.
2. Stop if the config or packet directory is absent.
3. Treat `$ARGUMENTS` as the next-session purpose.
4. Stop if `$ARGUMENTS` is empty.
5. Confirm the exact objective and next action from current repository state.

## The close and the packet are one action

A **close ritual** writes durable session state and commits it before the packet is produced. One public entrypoint owns the full sequence: write the state file, commit it (moving `HEAD`), then produce the packet that records the post-commit `HEAD`.

```json
"close_commit": { "contains": "RITUAL:" },
"state_file": ".claude/session-state.json"
```

**Stable contract:** the `close_commit.contains` key, the `state_file` key, and that produce mode refuses a packet whose `HEAD` commit message does not contain the close marker. **Illustrative:** `RITUAL:` itself; yours is whatever string the close writes into its commit message.

`contains` is a literal substring test, not a regex. `"^RITUAL:"` matches nothing and would refuse every packet.

A project that declares no `close_commit` skips the marker check; the close still requires `state_file`. The close commit holds the state file alone and runs none of the repository's Git hooks.

## Commands need the person's yes

A cloned repository's author wrote its config, so no script runs a command from it before the person approved it for this folder. When a script refuses for that reason, show the person every line under `commands` and `outside`, and ask. Only after their yes, run the same command again with the printed `--approve-commands <code>`. Never pass it on your own judgement, and never run a listed command by hand first. Changed commands ask again.

## Procedure

Once they are approved, run the config's `receiver_checks` yourself first. `close_session.py` runs them after its commit, where a red one costs a second close.

1. Run `close_session.py` with the objective, next action, and `$ARGUMENTS` purpose. This is the only close command: it writes durable state, commits with the `close_commit` marker, runs the receiver checks, and writes the packet scaffold at the post-commit `HEAD`. A check that declares `cache_inputs` and passes here is served `cached` at the next open on an unchanged tree ([PACKET-FORMAT.md](PACKET-FORMAT.md) → "Receiver-check cache").
1a. A red receiver check refuses the packet; the state commit stands. Fix the cause now, while this session holds the context, and close again.
2. Open the generated packet path from the script's JSON output.
3. Replace every `__REQUIRED__` marker.
4. Record failed approaches and null results in time order.
5. Record decisions with their reasons.
6. Add each claim the work rests on with `verified` or `unverified` status.
7. Use typed `path`, `commit`, or `command` probes for verified claims.
7a. Use a `command` probe only when the config authorises that exact command. An unlisted command probe rejects the packet.
8. Label `skills_dispatched` as `telemetry` only when an event source exists.
9. Otherwise use `model-reported` and preserve that evidence limit.
10. Reference source artifacts. Do not copy their contents.
11. Run `validate_packet.py` in produce mode.
12. Claim handoff readiness only after an `ACCEPTED` receipt.
13. Return the packet path, packet ID, HEAD, and exact receiver command.

Example close (one command):

`<skill-dir>` is the directory holding this `SKILL.md` and its scripts: the path the card was loaded from. With several installed versions, take one path, printed alone: `ls -d ~/.claude/plugins/cache/mrbinnacle-skills/*/*/im-down | sort -V | tail -n 1`. Never capture stdout that also carries notes.

```bash
python <skill-dir>/close_session.py \
  --config .claude/session-boundary.json \
  --objective "<bounded outcome>" \
  --next-action "<exact action>" \
  --purpose "$ARGUMENTS" \
  --repo-root .
```

Example validation after the packet body is filled:

```bash
python <skill-dir>/validate_packet.py <packet.md> \
  --mode produce \
  --repo-root . \
  --config .claude/session-boundary.json
```

## When the project owns its own close sequence

`close_session.py` writes its own state file and generates its own commit message. A project whose close commits a caller-authored message, or decides by judgement what belongs in the commit, drives the packet stage directly with `snapshot_state.py`:

```bash
python <skill-dir>/snapshot_state.py \
  --config .claude/session-boundary.json \
  --objective "<bounded outcome>" \
  --next-action "<exact action>" \
  --purpose "$ARGUMENTS" \
  --repo-root .
```

`snapshot_state.py` runs the receiver checks, refuses when one is red, and otherwise writes the packet scaffold and prints its path.

That caller now owns the order: commit first, snapshot second, then assert that the packet's recorded head equals `HEAD` after the commit. Without it, the receiver rejects the packet as stale.

Use `close_session.py` unless the project's close needs that control.

## Boundary limits

The operator runs `/clear`. The producer owes them a **safe-to-clear** verdict, computed from five checks and never asserted. `/clear` is the one action at a session boundary whose cost is one-way, so an `ACCEPTED` receipt is not the verdict; it is the first check.

1. The packet re-validates `ACCEPTED` at the current `HEAD`, not the `HEAD` it was minted against.
2. `HEAD` equals the packet's recorded head and the remote ref.
3. The working tree is clean apart from the exclusions the boundary config declares.
4. Every long-running job the session launched is finished, judged on two signals: process state, and output or CPU. A flat log alone is not a verdict; a job can sit silent while its worker burns a core.
5. Everything the next session needs is in committed state. A scratchpad path and the conversation are not committed state.

Report residual risk beside a yes too: an unpushed branch, an untracked file, a job whose output the durable state does not name.

Open [gotchas.md](gotchas.md) when the receiver rejects a packet this producer just wrote, or a close was skipped. It records what went wrong at past closes: packets missing after a skipped close, a commit that moved `HEAD` after the packet, a receiver check that cannot fail.

Do not install a Stop hook in this version. A Stop hook fires after ordinary responses and does not run on a user interrupt (Claude Code hooks docs, `Stop`, checked 2026-10-17).

Native Claude Code transcripts remain the abnormal-exit recovery path.

Removing stale session-band stubs from the state file is out of scope; the operator does it by hand.
