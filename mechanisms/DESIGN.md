# Mechanisms: shared contract

Five Pi extensions that enforce what can be observed, instead of cards asking the model to
remember it. [README.md](README.md) names the card each one enforces. Pi loads each
subdirectory's `index.ts` from this directory (settings
`extensions: ["<worktree>/mechanisms"]`). Files without `index.ts` (like `shared/`) are not
loaded as extensions; tests (`*.test.ts`) live inside subdirectories so Pi never loads them.

| Extension | Directory | Pi surface |
|---|---|---|
| Verification gate | `verify-gate/` | `session_start` (config load; registers `run_check` when checks are declared), `before_agent_start`, `tool_execution_start`, `tool_result`, `agent_before_settle`, `ctx.executeTool` (`run_check`) |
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
`git worktree add`, at any path. `checks` and `checkCommands` decide what the gate counts as a check. So the
extensions honour the file only when Pi trusts the project (`ctx.isProjectTrusted()`) **and**
`.pi/settings.json` exists. Pi asks about trust only when the project holds something Pi gates: one of
`.pi/settings.json`, `mcp.json`, `extensions`, `skills`, `prompts`, `themes`, `SYSTEM.md`,
`APPEND_SYSTEM.md`, or an `.agents/skills` directory in the project or a parent. For a `.pi` that
holds only this file, `isProjectTrusted()` is `true` and
nobody was asked (Pi 1.5.0, checked 2026-11-13 with `pi -p` and a probe extension).

Pi settles that answer once, when it starts, and keeps it until it exits (Pi 1.7.0 and 1.12.0, read
from their source 2026-12-28). A project that held nothing gated at the start stays trusted when a
branch switch brings both files later. So the extensions also need a decision someone made: one
saved in Pi's `trust.json` for the project or a folder above it, `defaultProjectTrust: "always"` in the
person's own Pi settings, or `pi -a` for this run. Pi saves nothing for its "Trust (this session only)"
answer and does not report it, so the file is ignored after that answer, with a notice.

The file is read at the repository root (the nearest folder with a `.git`), also when Pi starts in a
subfolder. There `isProjectTrusted()` speaks for the subfolder alone, so the root must have the saved
decision itself. Trusting the root once with `/trust` saves it. `pi -a` in a subfolder does not, so the file is
ignored there with a notice. A root without the file leaves the subfolder's own file in force, as
before. When both have one, the root's applies and a notice names the other. The reviewer is
stricter: with a file at the root, or one in the subfolder that may configure a reviewer, it refuses to
run from a subfolder.

A top-level key the extensions do not know, such as `check` or `Reviewer`, gets a notice that names
it, because it may be a misspelled check. A file that gives a key twice is refused, because a reader
and the program could each see another value. The gate goes on with the rest of the file. The packet
commands refuse, and so does the reviewer. An unknown key inside `sessionPacket` refuses the packet
commands too.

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
or `npm test || true` exits 0 when the tests fail. A command that ends the shell first, such as
`exit 0`, also discredits what follows it, behind `if`, `then`, `do` and the like as well: in
`if true; then exit 0; fi; npm test` the tests never run. The default patterns start with `^`, so the
tool must be the segment's command word and `echo npm test` is not a check. The name must also end
there: `npm run test:unit` is a check, `make test-fixtures` and `npm run check-in` are not. A passing
check covers the edits recorded before it started, so an edit that lands while it runs stays
pending. A pattern in the file without `^` matches anywhere in a segment; anchoring it is the file author's job.

Cutting a command into segments is still inference from text: the gate cannot see what the
shell actually ran, so a pattern can credit a check that never ran or did not pass. A SoL-Pi
`then_run` receipt does not change that on its own. It records the command string and the
shell's exit status, and the gate runs the same patterns over that string.

### Declared checks: credit from an observed run

A project that declares `checks` (name to exact command) turns the inference off:

```json
{ "checks": { "test": "npm test", "lint": "npm run lint" } }
```

`checks` and `checkCommands` together are a config error. With `checks`, the gate parses no
command text. It credits a check only when all of these hold:

- Pi emitted `tool_execution_start` for a `bash` or `powershell` call whose `command` is exactly
  a declared command, and the same call's `tool_result` reports no error. A non-zero exit, a
  timeout and an abort all reach the result as an error. The `tool_result` input must be the
  same command the call started with, because a `tool_call` hook may rewrite the command after
  the call started; a rewrite into another declared check counts for nothing too.
- The credit covers only the edits the gate recorded before that call started. Each recorded
  edit takes the next sequence number, and a passing check clears the paths numbered at or below
  its start. An edit that lands while the check runs, including one in the same parallel batch,
  stays pending. The run boundary drops calls still in flight.
- A SoL-Pi fused `then_run` covers its own edit when its receipt says the follow-up succeeded
  with the command the gate saw that nested call run **and** the gate saw it pass under the edit's call id
  (`parentToolCallId`). The receipt supplies the order (mutation, then command), and the gate's own
  observation supplies the outcome. A receipt with no observed nested call counts for nothing. A nested
  pass expires when its parent call finishes, whatever tool the parent is, so a later call that
  reuses the id inherits nothing. A nested pass that arrives after its parent finished is not lent
  to the parent's id; like any observed check it still covers the edits made before it started. A
  call that starts with a finished call's id starts fresh, and a pass from a child of the earlier
  call is not lent to it.

Declared checks also register the `run_check` tool. It takes a check name, runs the declared
command through `ctx.executeTool("bash")`, and so goes through Pi's validation, `tool_call`
hooks and permission checks. The gate credits the nested bash call, not `run_check`. Typing the
exact command into the shell gets the same credit. Every other shell command still runs
normally; it just does not count as a check. When Pi starts in a subfolder, the declared command is
`cd '<root>' && <command>`, because the check belongs to the repository root. The one nudge per run is unchanged, and it names `run_check`
and the declared checks. A project without `checks` keeps the pattern behaviour above, limits included. `node mechanisms/verify-gate/host-check.mjs` runs these cases on Pi's
real agent loop with scripted replies: pass, failure, timeout, an edit during and after
the check, a hidden exit status, a rewritten command, a forged receipt, an unknown name, an
untrusted project and the pattern mode. It also checks that an aborted run is not nudged, which was already the rule. Set `SOLPI_ACTION_FUSION` to SoL-Pi's
`action-fusion/index.ts` to add the fused cases.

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

## Reviewer selection and content receipt

A review is tied to the content it read. Before the reviewer starts, the extension builds a git
tree from the working tree, the one `git add -A` and `git write-tree` would give. It uses a private index and a
private object directory, with the repository's objects as an alternate, an empty hooks
directory, no filesystem monitor, no replace refs and no filter program. So building the tree writes nothing into
the live `.git`, runs no hook or filter, and a replacement object cannot change the bytes a tree id names.
Git is started by its full path, from its own folder, and fetches nothing: a clone that lacks an object is refused.
The private index starts with the live index's paths and modes (`ls-files -s` into
`update-index --index-info`), so a file removed with `git rm --cached` stays out and a
force-added one stays in. It carries none of the live index's flags or stat data, so an
assume-unchanged or skip-worktree flag cannot hide an edit.
The tree holds tracked edits, deletions and untracked files that are not ignored. The extension
writes that tree's stored blobs from `git cat-file --batch` into a temporary directory with no
`.git`, so no smudge filter or line-ending conversion runs, and the copy's bytes are the blobs the
tree id names. The reviewer session runs in that directory. Its `read`, `grep`, `find` and `ls`
tools refuse any path that leaves the directory, through `..`, an absolute path, `~` or a link. The path's
text decides first, so nothing outside is looked up. Pi 1.7.0 drops a leading `@` and Pi 1.12.0 tries the path
as written first, so both readings must stay inside.
The brief's diff is `git diff --no-ext-diff --no-textconv <base> <tree>`, so no local helper
shapes it, and untracked files appear in it with their content. A sparse checkout is refused, and
so is a path name that is not valid UTF-8. So is a repository with a file that goes through a clean
filter, such as Git LFS: the filter is a program git would run in the live checkout, so it is
never run, and without it the file's stored form is unknown. The policy is read before the copy is
made, and a policy that refuses the review ends it there, before any copy. It is read again
after it, and a change between the two refuses the review before anything is sent. The result
carries `receipt`: the full base commit, HEAD and tree id.

When the review ends, the extension resolves the base and HEAD, rebuilds the tree from the live
working tree, and resolves the refs once more. If a ref moved during that check, or any of the
three differs from the receipt, `current` is false and `nominal` becomes `degraded`. That covers an edit to a tracked or untracked file and a commit made during the
review. A diff cut to fit the brief also gives `degraded`, because the copy holds no base
versions of the hunks that were cut. So does a changed file whose lines git leaves out of the diff
(UTF-16, a NUL, or `-diff` in `.gitattributes`), unless its extension names a known binary type such as an image, and
so does a changed submodule. Ignored files, such as a `.env`, are not in the copy.

The change can hold text written to steer the reviewer or the reader. The brief puts the diff between two
lines with a random mark, and the system prompt says that the diff, files and names are data. In the result,
names and the reviewer's text are quoted when they could pass for a line of the report. The extension records which files the
`read` tool opened. A review that lists others, or opened none, is `degraded`. This limits steering; it does not prevent it.

Limits: the tree is git's stored form, so a change to line endings alone may not register as drift. A symlink
becomes a file holding its target. Submodules appear as commit ids, not files. Git output is
buffered whole, up to 256 MB.

The change under review does not choose its reviewer, data scope or cost limit. The policy committed in the
review base governs. When the working tree's file differs, the result's `policy` line says so and how to use that version:
commit it, then review against that commit. When the base has no policy, the working tree's applies, so a
new one works before its first commit, and the line says that the change may have set it. A base policy
that cannot be read, or that Pi would ignore (an untrusted project, a subdirectory), blocks the review, also when
the working tree deleted it. With the default base, `HEAD`, a policy that a branch has already committed
governs; name the target branch as the base to review a branch you did not write.

Without a `reviewer` key, `anthropic/claude-opus-5-5` reviews at `high`, as before. The result
then says why: no key is set, or the file was ignored (an untrusted project or no
`.pi/settings.json`). An ignored file that has a `reviewer` key, or cannot be read as a JSON
object, blocks the review instead: its candidates may restrict which models see the repository,
and the default reviewer honours none of its limits. A policy path that is not a regular file (a
broken link, a directory, a FIFO) blocks the review the same way, trusted or not, and is never read. A lookup that fails for any
reason but a missing path counts as unreadable, not absent. The shared loader classifies the path before
any open, so a FIFO or device is never opened and a broken link is an error, not an absent file; it
then opens the file once and reads only if that descriptor is a regular file, so a path swapped
in between cannot block the read. verify-gate and session-packet use the same loader. The file is read at the repository root, because the copy covers the whole
repository. When Pi runs in a subdirectory and the root has the file, or the subdirectory's own file may
configure a reviewer, the review is refused
before anything is copied or sent. With a
`reviewer` key, the key lists candidates in order. Each has a `model` (`<provider>/<id>`),
`family`, `thinking`, `tools` and `dataScope`, and the key also sets a role-wide `maxCostUsd`
and the project's `dataScope`. An unknown key is a config error, so no setting is silently
dropped. There is no per-candidate budget.

```json
{ "reviewer": { "maxCostUsd": 3, "dataScope": "public", "candidates": [
  { "model": "openrouter/openai/gpt-6.2-astra", "family": "openai", "thinking": "high", "tools": true, "dataScope": "public" }
] } }
```

The extension resolves the author's families from the session branch. Each assistant message
names the model that answered, and OpenRouter reports a router's or alias's choice as
`responseModel`. On Pi 1.7.0, `openrouter/auto-code` and `~anthropic/claude-opus-latest`
responses both carried `anthropic/claude-opus-5.5` (2026-12-02). A family is derived only from a
concrete `<vendor>/<model>` id. A router, an alias (`~...`) or a preset (`@...`) with no routed
model reported is unknown. An unknown author family blocks the review before any model is
called. With no response on the branch, the selected model stands in. A change written outside
this session, for example by another tool, is not known to the reviewer.

The first candidate that passes every check reviews. A candidate passes when:
- the family derived from its id equals the configured one, and it is not an author family;
- it is declared to call tools and cleared for the project's data scope;
- it is in Pi's registry with credentials, and its thinking level is supported;
- its context window is large enough for the brief;
- it has a catalog price, and one read of the brief costs less than `maxCostUsd`.

The pick uses no model call. A failure in the review session never moves the review to the next
candidate. Pi retries the same model up to twice, and then the review is blocked, as it is for an
abort the session reports on its own or a session that fails to start. Every response must come
from the selected model itself, on the default path as well. The first one that does not,
including another model from the same vendor, stops the session and blocks the review. A
substitute reported on a failed response counts too, so a retry cannot hide it. Pi 1.7.0
records `responseModel` only when the provider reported a model different from the one requested
(`openai-completions.js` and `anthropic-messages.js`), so a response without it is taken to be
the requested model; a provider that reports no model cannot be told apart. `maxCostUsd` is a stop
threshold, not a hard cap. The session is stopped at the first response that brings its cost to
the threshold, so the overshoot is at most one response. The key's OpenRouter limit is the hard
cap. Cancellation, a provider error, the threshold or a foreign response blocks the review even
when findings were submitted, and those findings are kept. The result reports the limits it ran
under, and whether its cost is the provider's billed amount or Pi's catalog estimate.

The child session uses the parent's model runtime, so it sees the credentials, `--api-key`
overrides and registered providers that the selection was checked against. Pi 1.7.0 exposes that
runtime to extensions only through a private field of `ModelRegistry`. Without it, a configured
review is blocked, and the default reviewer uses Pi's default runtime, as it did before.

Live check 2026-12-02 (Pi 1.7.0, OpenRouter): a planted `return a - b` in `add`, author stand-in
in the anthropic family. `openrouter/openai/gpt-6.2-astra` was selected and answered, reported
one `major` finding quoting the line, read `src/calc.js` and `src/calc.test.js`, and cost
$0.0224. That is one review, not a measure of the model's quality.

`openrouter/auto-code` qualification, same day: one two-turn task (fix two bugs so
`node test.js` passes, then add a function and its assertion). Auto Code and the fixed
`~anthropic/claude-opus-latest` both passed and kept the original assertions. Auto Code cost
$0.036 over 5 responses in 12.4 s, and the fixed model $0.039 over 6 responses in 13.0 s. Every
Auto Code response was routed to `anthropic/claude-opus-5.5`, the model the fixed setting
uses, and OpenRouter billed each one (`totalFromProvider`). No provider-native effort level
was reported. On this task Auto Code made no different choice, so the run shows that Pi can
use it, with tool calls carried across turns and honest identity and cost. It does not show
that Auto Code is better, and the fixed model stays the default.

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
