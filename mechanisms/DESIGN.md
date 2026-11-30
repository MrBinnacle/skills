# Mechanisms: shared contract

Five Pi extensions that enforce what can be observed, instead of cards asking the model to
remember it. [README.md](README.md) names the card each one enforces. Pi loads each
subdirectory's `index.ts` from this directory (settings
`extensions: ["<worktree>/mechanisms"]`). Files without `index.ts` (like `shared/`) are not
loaded as extensions; tests (`*.test.ts`) live inside subdirectories so Pi never loads them.

| Extension | Directory | Pi surface |
|---|---|---|
| Verification gate | `verify-gate/` | `session_start` (config load), `before_agent_start`, `tool_result`, `agent_before_settle` |
| Line-ending guard | `eol-guard/` | `session_start` (repo root via `pi.exec git`), `before_agent_start`, `tool_result` (appends to the result `content`) |
| In-process reviewer | `reviewer/` | `/review` command, `review_diff` tool, `createAgentSession()` |
| Session-boundary packet | `session-packet/` | `/packet-close`, `/packet-open` commands, `agent_before_settle` (fill validation) |
| Binnacle HUD | `binnacle-hud/` | `before_agent_start` (waiting note), `context_with_system` (Memory), `cache_warming_decision` (requests stop), `before_provider_request`, `message_end`, `turn_end`, `agent_settled`, `ctx.ui.custom` overlay, `ctx.modelRegistry.complete` (observer), `sendMessage` `deliverAs: "steer"` |

## Layout rule: pure core, thin adapter

Each extension keeps its logic in pure modules (no Pi imports, no process state) with
`bun test` suites beside them, and an `index.ts` adapter that only wires Pi events to the core.
Pi supplies `@earendil-works/pi-coding-agent` and `typebox` at runtime. **Never install a
physical copy of either next to this code** (a duplicate `typebox` can break schema handling).
Adapters use `import type` from Pi where they can. There is no `package.json` and no
`node_modules` here.

An `agent_before_settle` handler returns `entries: [...event.entries, mine]`, never `[mine]`.
Pi 1.5.0 passes each handler the entries proposed so far and keeps the last `entries` returned
(`emitBoundary` in `dist/core/extensions/runner.js`), so a bare `[mine]` drops the message of
every extension Pi called earlier. The gate and `session-packet` both answer the settle that
follows a `/packet-close` fill.

Run all tests: `bun test mechanisms` from the worktree root.

## Project config: `.pi/engineering-env.json`

One file per project, read directly by the extensions (`shared/config.ts`). It is not in
`.pi/settings.json` because Pi's `Settings` type has no slot for extension keys.

The file is part of the repository, so in a cloned project its author writes it, not the
operator. `/packet-close` and `/packet-open` run `sessionPacket.receiverChecks` through a shell (`sh -c`, or Git Bash on Windows), and
`/packet-open` runs a `trustedProbeCommands` entry when a packet's probe names it. `sessionPacket.store.worktree` is passed to
`git worktree add`, at any path. `checkCommands` decides what the gate counts as a check. So the
extensions honour the file only when Pi trusts the project (`ctx.isProjectTrusted()`) **and**
`.pi/settings.json` exists. Pi asks about trust only when the project holds something Pi gates: one of
`.pi/settings.json`, `mcp.json`, `extensions`, `skills`, `prompts`, `themes`, `SYSTEM.md`,
`APPEND_SYSTEM.md`, or an `.agents/skills` directory in the project or a parent. For a `.pi` that
holds only this file, `isProjectTrusted()` is `true` and
nobody was asked (Pi 1.5.0, checked 2026-11-13 with `pi -p` and a probe extension).

An ignored file gives the defaults and one notice naming the remedy: add `.pi/settings.json`
(`{}` is enough), then trust the project with `/trust` and restart Pi, because Pi applies a saved
trust decision to later processes, or run `pi -a` for one command. The gate
then uses its default patterns. `/packet-close` and `/packet-open` refuse, because a packet
recorded without its declared checks would mislead the next session. Print mode cannot ask, so
a project with `.pi/settings.json` and no saved trust decision is untrusted there under the
default `defaultProjectTrust: "ask"`, unless the run passes `-a`.

```json
{
  "checkCommands": ["^bun test\\b", "^pytest\\b"],
  "sessionPacket": {
    "dir": ".pi/session-packets",
    "receiverChecks": [{ "name": "clean-tree", "command": "git diff --quiet && git diff --cached --quiet" }],
    "trustedProbeCommands": [],
    "closeCommit": { "contains": "RITUAL:" },
    "wakeConditions": ["A load-bearing claim fails its probe."]
  }
}
```

The gate cuts a shell command into segments at its control operators (`&&`, `||`, `|`, `|&`,
`;`, `&`, newline) after blanking quoted text, and tests each `checkCommands` pattern against each
segment. A matching segment counts as a passing check only when no `||` comes before it and only
`&&` comes after it: Pi runs `bash -c` without `pipefail`, so `npm test | tail`, `npm test; echo`
or `npm test || true` exits 0 when the tests fail. The default patterns start with `^`, so the
tool must be the segment's command word and `echo npm test` is not a check. A pattern in the
file without `^` matches anywhere in a segment; anchoring it is the file author's job.

## Observed Pi 1.1.0 behavior these extensions rely on

- A continuation requested from `agent_before_settle` fires `agent_start`/`agent_end` again but
  not `input` or `before_agent_start`. The gate resets per-run state on `before_agent_start`, so
  its one-nudge limit holds across the continuation. `context.canContinue` read `false` and the
  continuation still ran; the gate does not consult it.
- A user prompt typed while the agent is busy is queued, and the loop drains queued messages
  **before** `agent_before_settle` fires (`agent-session.js`, `_dispatchTurnEndBoundary` returns
  `hasQueuedMessages()`). So two user prompts can form one run: observed 2026-10-10 in
  interactive session `<session>`, an `edit` in prompt N got its nudge at the settle after prompt
  N+1 (queued 26 ms after N's final message). The same two prompts sent sequentially over RPC
  (`rpc_drive.py`, haiku, 2026-10-10) nudged in-run. A "run" for the gate is Pi's run, not one
  user prompt.
- In `--mode json`, the gate's nudge appears as an `entry_appended` event with a
  `custom_message` entry (`customType: "verify-gate"`).
- `createAgentSession({ tools })` is an allowlist over custom tools too: a `customTools` entry
  not named in `tools` is inactive. The reviewer names `submit_review` explicitly.
- Git Bash rewrites a leading `/word` argument into a Windows path. Run slash commands through
  `pi -p` with `MSYS_NO_PATHCONV=1`.
- Per `extensions.md`, JSON and print modes have no UI, so adapters report through
  `console.error` when `ctx.hasUI` is false instead of relying on `ctx.ui.notify`.

## Live proofs (scratch repo, 2026-10-10)

- Gate fires: edit with no check → `verify-gate` entry → continuation ran `bun test` → settled
  with no second nudge. Gate quiet: edit then `bun test` → no entry.
- Reviewer: planted off-by-one in an untracked `sum.ts`; `/review` returned two typed findings
  (`R…-F1` critical at `sum.ts:3` with the exact line as evidence; `R…-F2` missing test), status
  `nominal`, active tools `read, grep, find, ls, submit_review`, cost $0.03.

Missing file: every extension uses its defaults. Malformed file: the extension reports the
error through a notification, or on stderr when there is no UI, and does not guess. The gate
stays off for the rest of the session, so the agent is not told; `/packet-close` and
`/packet-open` refuse with the error each time they run.
