# Mechanisms

A card tells the model what to do. A mechanism fires on the event itself and does not wait to
be remembered. This directory holds the mechanisms that back rules in this collection: published
cards, candidates not yet admitted, and one rule no card states. Each one names what it backs
and the harness event it fires on. Today every mechanism here
is a Pi extension; the shared contract, the layout rule and the Pi 1.1.0 behaviour they rely on
are in [DESIGN.md](DESIGN.md).

Why a second column exists: on 2026-10-10 an agent with four of this collection's cards loaded
edited a file and settled without running a check; the verification gate, not a card, is what
made the next run check. That observation is recorded in the operator's private session
handoff, not in this tree, so it is one session, one agent, unverifiable here, and not a
measured verdict.

| Mechanism | What it backs | Fires on |
|---|---|---|
| [`verify-gate/`](verify-gate/) | **No published card.** The rule requests a check for observed edits before a completed run settles; no card in this collection states it. [`vacuous-check`](../skills/engineering/vacuous-check/SKILL.md) and [`mocked-stub`](../skills/engineering/mocked-stub/SKILL.md) are the next question — whether the check that ran could fail — and the gate does not read that. | `tool_result` records each edit and each passing check (through `bash` or `powershell`). A check counts only when its exit status is the command's own, so `npm test \| tail` and `npm test \|\| true` do not count, and the default patterns count a command only when it starts with the tool; `agent_before_settle` requests at most one continuation per run when observed edits remain pending. A project that declares `checks` in `.pi/engineering-env.json` replaces that command matching: only a run Pi observed of an exact declared command, finishing without error after the edit, counts, and `run_check` runs one through Pi's bash tool. The message names at most 20 files; a name with unusual characters is quoted, because a file name is not an instruction. Silence does not establish check execution, scope or success. Shell-only edits are not tracked. Files outside the session's project root are not tracked: measured 2026-10-10 over the first day, 7 of 8 nudges named handoff files outside every repository, where no check applies. Full event list in [DESIGN.md](DESIGN.md) |
| [`eol-guard/`](eol-guard/) | `uniform-eol` (candidate in `_quarantine/`, not admitted). The card's `guard-design.md` names the two blind spots of a typical guard - a mixed-endings predicate and a project-rooted scope - and this guard closes the first: it compares each tracked file's endings against HEAD, and against the commit before for a `git commit` made since its last look, and reports a uniform LF-to-CRLF or CRLF-to-LF conversion that git's own diff would show. Under `core.autocrlf=true` git stores LF whatever the working file holds, so an LF write over a CRLF checkout is not reported. The second is a limit by design: the guard reads one repository, the one the session runs in. | `tool_result` after `write`, `edit`, `bash` or `powershell`; a converted file gets a note appended to the tool result the model reads, once per run per file, also when the command failed. When more than 200 tracked files differ from HEAD or in one new commit, a shell command is not checked, and the guard says so once per run. New commits are read from HEAD's reflog, so with the reflog turned off a conversion committed by the same command is missed. The guard's own git calls start no program that the repository names: no hook, monitor, filter or fetch. A file that goes through a filter, such as Git LFS, is therefore not checked, and the guard says so once per run. It reads regular files up to 64 MB, inside the repository only. Live proof 2026-10-10: a Python `read_text`/`write_text` round trip on a 5-line LF file produced the note and the model quoted it back |
| [`reviewer/`](reviewer/) | `reviewer-horizon` (candidate in `_quarantine/`, not admitted), [`disposition-schema`](../skills/orchestration/disposition-schema/SKILL.md), [`decision-rights`](../skills/orchestration/decision-rights/SKILL.md) | `/review` command and `review_diff` tool; opens a fresh read-only session with a brief that separates the task, the evidence and the decision, and returns typed findings. The reviewer reads a frozen copy of the change, its file tools stay inside that copy, and the result names the base, HEAD and git tree it covers, the files the reviewer opened, and where the policy was read. A `reviewer` key in the root `.pi/engineering-env.json` lists candidate models in order. The first one that is available, priced, within budget and from a different family than the author reviews. If it fails, no other candidate is tried. The policy committed in the review base governs, so a change cannot pick its own reviewer; a policy that is not committed yet is used only where the base has none. `reviewer/host-check.mjs` runs the cases on Pi's agent loop with scripted replies. [DESIGN.md](DESIGN.md#reviewer-selection-and-content-receipt) |
| [`session-packet/`](session-packet/) | [`im-down`](../skills/engineering/im-down/SKILL.md), [`im-up`](../skills/engineering/im-up/SKILL.md) | `/packet-close` and `/packet-open` commands; `agent_before_settle` validates a fill |
| [`binnacle-hud/`](binnacle-hud/) | **No card.** The Pi version of the [Binnacle HUD mod](../mods/binnacle-hud/README.md): a Log that the HUD never sends to a model, Memory that the HUD adds to agent requests only after you send it, and an observer that raises a note only with a quote from the record. `consent.test.ts` tests the first two in Pi's real agent loop with scripted replies. It does not cover session-file reads or cache warming. While the v4.4.0 HUD is loaded, it asks Pi to stop automatic cache refreshes. This does not change ordinary request caching or global settings. Another extension can override the decision, and a refresh already in flight cannot be recalled. This can increase the cost or latency of a later request. Pi saves the Log, Memory draft and notes in its session file. By default the agent's shell tool has the path to that file. The agent can read saved text into its requests; the observer can then read the resulting tool output. Forget does not erase earlier records. | `before_agent_start` (removes its old Memory section, gives a waiting note), `context_with_system` (removes saved copies of Memory, adds the approved lines), `cache_warming_decision` (requests stop), `before_provider_request` (records when a request body holds them), `message_end` (settles whether a note counts as sent), `turn_end` and `agent_settled` (observer looks), `/log` and `/hud` commands, `alt+h` |

## See it fire

From the repository root, with Pi installed:

```sh
node mechanisms/verify-gate/demo.mjs
```

It needs no API key and takes a few seconds. It runs Pi's own agent loop twice on a
throwaway project, with Pi's real `edit` and `bash` tools. The agent is asked to give every
order a 10% discount and writes `subtotal * 0.1`, a bug the project's test catches.

- **Run 1, gate not loaded.** The agent edits, says "Done.", and the run ends. The demo then
  runs the project's tests itself, and they fail: the bug would have shipped.
- **Run 2, `verify-gate/` loaded as shipped.** After "Done." the gate's message appears, the
  agent runs `npm test`, the test fails, and the agent's last reply quotes the failure.

The model's replies are scripted, so this shows what the gate does, not how a real model
responds to it. The last reply is built from the real test output in the transcript. The demo
checks its own result and exits non-zero when the gate does not fire. It finds Pi through the
managed install under `~/.pi/agent/install/`, then `npm root -g`; set `PI_CODING_AGENT_PACKAGE`
to the `@earendil-works/pi-coding-agent` directory to point it elsewhere. Checked with Pi 1.5.0
on Windows on 2026-11-08; not run on Linux or macOS.

`verify-gate/demo-dark.svg`, `demo-light.svg` and their `-narrow` phone variants, the picture in the top-level README and on the landing page, are drawn from one run of the demo by
`node mechanisms/verify-gate/render-demo.mjs`, which also saves that run's output as
`verify-gate/demo-output.txt`, less the `Guard:` line and its run time. Every piece of visible text in the pictures is taken from a line the
demo printed; the title and alt text are written by hand. Run it again after changing the demo or
the gate's message, and commit the five files if `git diff` shows a change. No gate runs the demo,
because it needs Pi installed, but `bun test` draws the saved output again and fails when the result
differs from the committed pictures. The
pictures quote Pi's version and Node's own assertion text, so a run with a Pi other than 1.5.0 or a
Node other than v24 draws a different picture. The colours are the site's, written in the script; `bun test`
checks them against `site/style.css`. The one colour the site lacks is the red, used for FAIL only.
No font travels in the file: an image cannot load the site's web fonts, so it renders in the
system fallback that the font list names.

`shared/` holds the project-config reader every mechanism uses. It has no `index.ts`, so Pi
does not load it as an extension.

## Loading and testing

Point Pi's `extensions` setting at this directory. Run `bun test mechanisms` from the
repository root. There is no `package.json`, lockfile or `node_modules` here, and there must
not be: Pi supplies `@earendil-works/pi-coding-agent` and `typebox` at runtime, and a second
physical copy of `typebox` breaks schema handling.

Tests sit beside the code as `*.test.ts` inside each subdirectory, where Pi never loads them.
This directory has no `SKILL.md`, so the card validators do not walk it.
