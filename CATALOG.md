# Catalog

Start with [the problem you have](#find-a-skill-by-task) and open the skill that fits. Below that list is the checked detail behind the [README](README.md): how skills get in, what form each takes, and what each one's own `EVIDENCE.md` says has and has not been shown. A "card" on this page is a skill.

## What the cards cover

### Find a skill by task

Choose a card by the problem you need to solve. You can read the instructions and use them in an ordinary review before installing anything. The names in the first column are the installed identifiers, not the product titles. See [which cards load in every session](#which-cards-load-in-every-session) before choosing how to invoke one. The [Card map](#card-map) groups the same cards by form.

### A tool, test or agent reports success over wrong work

| Card | What goes wrong |
|---|---|
| [`pull-rebase`](skills/engineering/pull-rebase/SKILL.md) | **Git pull and rebase safety.** On diverged history under `pull.rebase=true`, a pull rebases silently and rewrites every local commit, even with `--no-ff`. |
| [`stale-deploy`](skills/engineering/stale-deploy/SKILL.md) | **Verify deployment freshness.** A poll matches content already on the page, so the check confirms a deploy that has not landed. |
| [`mocked-stub`](skills/engineering/mocked-stub/SKILL.md) | **Detect bugs hidden by test mocks.** A test patches a helper that is a stub in production, so the suite passes over a branch that never ran. |
| [`vacuous-check`](skills/engineering/vacuous-check/SKILL.md) | **Detect false success checks.** A success test accepts an error body, because it asks only whether the output is non-empty. |
| [`clirunner-env`](skills/engineering/clirunner-env/SKILL.md) | **Test Click CLI environment variables.** A test's environment override leaves a key in place, the call the test exists to prevent happens, and the assertion still passes. |
| [`subagent-handback`](skills/orchestration/subagent-handback/SKILL.md) | **Verify subagent research.** A subagent returns claims and citations nobody checked, from tools it may not hold. |

### A guard or hook misfires

| Card | What goes wrong |
|---|---|
| [`pretooluse-prose`](skills/engineering/pretooluse-prose/SKILL.md) | **Debug Claude Code PreToolUse Bash guards.** A command guard reads prose that mentions the command it polices, and blocks the text instead of the action. |
| [`dead-predicate`](skills/meta/dead-predicate/SKILL.md) | **Debug skill routing triggers.** A router's silence reads as "no prompt needed it" when the cause is a predicate that cannot match. |

### You want to think further

| Card | What it does |
|---|---|
| [`what-else`](skills/discovery/what-else/SKILL.md) | **Find what the current framing misses.** Looks for another explanation, a better way to check, or a use nobody has considered. |
| [`reconsider`](skills/discovery/reconsider/SKILL.md) | **Reopen a decision.** Checks whether the reasons behind it still hold. |

### A tool you build on just improved

| Card | What it does |
|---|---|
| [`binnacle-advantage`](skills/engineering/binnacle-advantage/SKILL.md) | **Put an update to work.** Finds changes that mention names in your code and points to the matching files and lines. For Claude Code it reads the documentation and announcements as well as the release notes. The skill then guides your agent through choosing, building and testing a possible improvement. |

### Boundaries and handoffs

| Card | What it does |
|---|---|
| [`im-down`](skills/engineering/im-down/SKILL.md) | **Save a session handoff.** Writes the session's closing state as a packet the receiver can validate. |
| [`im-up`](skills/engineering/im-up/SKILL.md) | **Resume a session from a handoff.** A session start checks the previous session's stated paths, predicates, and sequence against the repository. |
| [`closure-mode`](skills/engineering/closure-mode/SKILL.md) | **Verify work before starting the next phase.** Runs the verification list at a boundary instead of handing it back as options. |
| [`decision-rights`](skills/orchestration/decision-rights/SKILL.md) | **Set decision rights for agent handoffs.** Separates what the reader may re-examine from what the handoff has settled. |
| [`disposition-schema`](skills/orchestration/disposition-schema/SKILL.md) | **Consolidate parallel agent reviews.** Fixes the output shape so parallel reviews can be compared. |
| [`halt-as-deliverable`](skills/engineering/halt-as-deliverable/SKILL.md) | **Report a blocked validation.** Records a halt by your own gate as the result, rather than routing around it. |

For Claude Code session handoffs, use `im-down` and `im-up` as a pair. They run by hand, and each project needs a small configuration file. The first time you run `im-down` in a project it stops because that file is missing: ask Claude to set the handoff up, then close again. `im-down` can commit session state. Read both procedures before using them. Pi has a separate [session-packet extension](mechanisms/session-packet/README.md) with different close and open behavior. A passing packet check is not proof that all checks ran against the state being accepted; the released tools have known revision-binding and cache limitations. Verify the current repository state independently before acting on a packet.

## About the collection

A skill card is a Markdown file that Claude Code loads as instructions. This repository publishes
cards in four groups: `engineering`, `orchestration`, `discovery`, and `meta`. The
[card evidence](#card-evidence) table below names every published card, and `scripts/test_readme_admission_lead.py` compares each
row of that table with the card's own record, so it is where to read what ships today.

An installed always-on card's `description` is read at startup whether or not the card ever
fires, so breadth you never use is still paid for on every turn. A card run by hand costs nothing
until you invoke it, and [which cards load in every session](#which-cards-load-in-every-session)
says which is which. Both install routes copy files onto your
machine and start nothing: there is no build step, no package to import, and no service to run.
Most of what lands is Markdown. Every card also ships an `evals/evals.json`. The `im-down` and
`im-up` cards ship scripts their procedures call; Binnacle Advantage ships a standalone
`advantage.py` engine, and Reconsider includes an optional `scripts/git_path.py` helper. These
scripts run when invoked.

No card has a conclusive controlled result showing that it improves agent performance. Where a card carries a controlled result, that result is
`CANT_TELL_YET`. Most carry a dated record of the failure that produced them and no screen, and
some carry neither. A record can establish the failure and a remedy without establishing that loading the card changes an agent's behavior. Which card is in which state comes from the cards' own `EVIDENCE.md` records,
and the [card evidence](#card-evidence) table marks it card by card rather than tallying it. What
every card does carry is a pre-registered retirement trigger: the specific change that would
remove the failure the card addresses, named in advance. Membership is governed by the
[admission policy](ADMISSION.md).

## What this isn't

### Not a catalog

The repository is not intended to maximize coverage. The admission policy keeps it small. If you
want breadth, [Matt Pocock's skills collection](https://github.com/mattpocock/skills) is a better
place to browse.

### Not proof that these skills work

Where a card has a controlled screen, its result is `CANT_TELL_YET`; the rest have no controlled
result. The [card evidence](#card-evidence) table says which is which.

### Not a runtime

Nothing here is a framework that your code imports. The skills are Markdown files: you can read
one, use it, change it, or delete it. The guards are small extensions that your agent loads
beside your code, not inside it. The Pi guards in `mechanisms/` are TypeScript, and the Claude
Code mods in `mods/` carry hooks.

## Admission method

The [admission policy](ADMISSION.md) governs membership. It asks one question: does this
capability make a demonstrable, worthwhile contribution to someone's ability to accomplish
something valuable? Preventing a mistake that keeps happening is one kind of contribution. A card
that rests on no failure counts zero occasions and states what it contributes instead, with the
run where that was seen. [ADR 0010](docs/adr/0010-a-skill-enters-on-what-it-contributes.md)
records why the rule widened on 2026-12-16.

The policy's [naming table](ADMISSION.md#naming-the-gate) separates two live instruments. The
**admission policy** states the rule. The **screen** runs a model on the same task with the
candidate and without it. Screening happens in a separate repository,
[`skill-harness`](https://github.com/MrBinnacle/skill-harness), which reports what the evidence
supports about the difference and most often reports that it supports nothing. A third name was
retired on 2026-08-31 along with the card it named, so the admission question is now answered
directly rather than through a reference method.

Two limits belong beside any result that comes back. A task the model passes with the card
attached leaves open whether the card caused the pass; only the paired no-card arm can separate
those. A difference between two runs leaves open why the runs differed; run-to-run variation on
identical tasks is large enough to produce one on its own.
[Why naive skill benchmarks mislead](https://github.com/MrBinnacle/skill-harness/blob/main/docs/findings/why-naive-skill-benchmarks-mislead.md)
carries the measurement behind that second sentence.

The S295 admission triage record (`dispositions/2026-08-15-S295-admission-triage.md`, not
published) applied
`admission-policy v1` to the cards published on 2026-08-15. It retired nothing, because retirement
runs through this repository's rituals rather than through a triage pass. What it found is the
part worth reading: most of the cards it surveyed did not pass all four criteria on recorded
evidence, and the systemic gap was criterion 2, recurrence counted independently. The record
carries the counts.

Candidates that have not cleared the gate are kept outside this repository. They are not
published, and nothing here depends on them.

## Card map

These cards use three forms:

| Type | What it is | Cards |
|---|---|---|
| Trap | A warning and recovery path for a command or platform behavior that can report success after doing the wrong work. | `pull-rebase`, `stale-deploy`, `clirunner-env`, `mocked-stub`, `pretooluse-prose`, `vacuous-check` |
| Procedure | An ordered set of actions for a boundary, handoff, or verification task. | `im-down`, `im-up`, `closure-mode`, `subagent-handback`, `decision-rights`, `dead-predicate`, `halt-as-deliverable`, `binnacle-advantage`, `reconsider`, `what-else` |
| Schema | A fixed output shape for comparable parallel reviews. | `disposition-schema` |

## Card evidence

This table projects each card's own `EVIDENCE.md`. `measured` means a controlled field records a
result other than `UNMEASURED` — but that does not necessarily mean the test reached the hazard or
produced a conclusive answer; for example, `pull-rebase` is measured (its paired screen ran and
returned `CANT_TELL_YET` because the hazard was not met), not tested-and-answered.
`origin-trace` means the controlled fields are unmeasured and the
origin starts with `OBSERVED`. `unmeasured` means neither condition holds. The final column is the
integer that opens the card's `Occasions counted` row.

| Card | Evidence posture | Occasions counted |
|---|---|---:|
| [`binnacle-advantage`](skills/engineering/binnacle-advantage/EVIDENCE.md) | unmeasured | 0 |
| [`reconsider`](skills/discovery/reconsider/EVIDENCE.md) | unmeasured | 0 |
| [`what-else`](skills/discovery/what-else/EVIDENCE.md) | unmeasured | 0 |
| [`clirunner-env`](skills/engineering/clirunner-env/EVIDENCE.md) | origin-trace | 1 |
| [`closure-mode`](skills/engineering/closure-mode/EVIDENCE.md) | origin-trace | 1 |
| [`pull-rebase`](skills/engineering/pull-rebase/EVIDENCE.md) | measured | 1 |
| [`stale-deploy`](skills/engineering/stale-deploy/EVIDENCE.md) | origin-trace | 1 |
| [`halt-as-deliverable`](skills/engineering/halt-as-deliverable/EVIDENCE.md) | origin-trace | 3 |
| [`im-down`](skills/engineering/im-down/EVIDENCE.md) | unmeasured | 2 |
| [`im-up`](skills/engineering/im-up/EVIDENCE.md) | unmeasured | 1 |
| [`mocked-stub`](skills/engineering/mocked-stub/EVIDENCE.md) | origin-trace | 1 |
| [`pretooluse-prose`](skills/engineering/pretooluse-prose/EVIDENCE.md) | origin-trace | 12 |
| [`vacuous-check`](skills/engineering/vacuous-check/EVIDENCE.md) | origin-trace | 8 |
| [`decision-rights`](skills/orchestration/decision-rights/EVIDENCE.md) | origin-trace | 1 |
| [`disposition-schema`](skills/orchestration/disposition-schema/EVIDENCE.md) | origin-trace | 3 |
| [`subagent-handback`](skills/orchestration/subagent-handback/EVIDENCE.md) | origin-trace | 7 |
| [`dead-predicate`](skills/meta/dead-predicate/EVIDENCE.md) | origin-trace | 5 |

`scripts/test_readme_admission_lead.py` compares each row of this table with the card's record,
so the records are the place to change a row. Nothing generates it. `scripts/validate_scoreboard.py` checks the controlled results list against the records; rule 1 in the docstring of its `check_controlled_section_restates_nothing` states which cards the list counts as named. The maintainer runs them before each merge. No hosted workflow runs them.

Standing-cost figures come from the pinned `skill-harness` audit. After changing a card's
frontmatter, run `python scripts/refresh_standing_costs.py` and commit the refreshed snapshot.

## Which cards load in every session

A card loads in every session only when it clears the always-on bar: its `EVIDENCE.md` counts
two or more occasions, or a `Screen result` or `Paired verdict` row records a result other than
`UNMEASURED`. That is the integer in the last column of the [card evidence](#card-evidence) table,
or a `measured` posture. A card below the bar sets `disable-model-invocation: true` in its
`SKILL.md`. Claude Code then keeps its description out of the session, and the model cannot
invoke it on its own. You run it by name, as `/<plugin>:<card>`, for example
`/mrbinnacle-engineering:clirunner-env`.

Clearing the bar allows a card to be always-on. It does not require it: a procedure with side
effects stays by hand under the topology rule in the maintainer's instructions (not published). Each card's
frontmatter is the record of which it is, and `scripts/validate_card_files.py` refuses a
model-invocable card below the bar. A card that clears the bar later can return to always-on.
[ADR 0008](docs/adr/0008-always-on-needs-two-occasions-or-a-controlled-result.md) records the
decision and why a thin card runs by hand rather than leaving the published set.

## Evidence records

Each card has an `EVIDENCE.md`. It records where the card came from and what has been measured
about it, on two separate axes. A card holds one state from each.

Where the card came from:

| State | Meaning |
|---|---|
| `OBSERVED` | Originated in an observed failure or near-failure. |
| `DESIGNED` | Created intentionally for a recurring need. |
| `DISTILLED` | Derived from research. |

What has been measured:

| State | Meaning |
|---|---|
| `CONTROLLED` | A defined with-and-without evaluation produced a result. |
| `OBSERVED IN USE` | A documented event occurred during actual use. |
| `UNMEASURED` | No qualifying measurement exists yet. Always written with a sub-reason, as `UNMEASURED (<sub_reason>)`. |

`UNMEASURED` is a word from [`skill-harness`](https://github.com/MrBinnacle/skill-harness), and
the harness never writes it bare. It always carries one value of its closed `UnmeasuredSubReason`
vocabulary, and a card's Screen result, Paired verdict and Evidence scope rows reuse that
vocabulary, spelled as the harness spells it. The harness assigns a sub-reason to one clause of a
skill. A card row assigns one to the whole card, which extends the harness's meaning. Two values
apply to a card with no receipt:

- `mechanical_vacuous` means that no axis in the harness's axis registry is a claimed axis of the
  card, so no registered scorer can measure the card and more sampling cannot change that. The
  harness checks this first. It is registry-dependent: a scorer registered for the card's axis
  would move the card off it.
- `no_data` means that a registered axis is a claimed axis of the card, and no run has reached it.
  A run would resolve it.

Each card's Screen result row names the registry fact behind its choice.
`scripts/validate_conformance.py` refuses a bare `UNMEASURED` and any sub-reason outside the
harness vocabulary. Its test suite checks that vocabulary against a `skill-harness` checkout when
`SKILL_HARNESS_ROOT` names one, and says it skipped the check when it does not.

Each card states its own state in its own record, and that record is the only place the state is
asserted. This page states no tally of the card set, deliberately: a number written here would
need re-checking every time a card enters or leaves, and a reader who caught one stale number
would be right to distrust every other claim on the page. Numbers belong in the
[card evidence](#card-evidence) table, which `scripts/test_readme_admission_lead.py` compares row by row with the records before each merge.
`scripts/validate_scoreboard.py` derives the states from the records and checks the controlled
results list against them. Rule 1 in the docstring of its `check_controlled_section_restates_nothing`
states which cards the list counts as named.

### Controlled results

A controlled result comes from a with-and-without evaluation run under the evaluation protocol.
[`pull-rebase`](skills/engineering/pull-rebase/EVIDENCE.md) carries one. Its
verdict, dates, and receipts live in that record and nowhere else, so the page points at the
record instead of copying it. The [card evidence](#card-evidence) table marks every card carrying
a controlled result as `measured`; the rest are `UNMEASURED` in the controlled fields.

### Observed in use

`OBSERVED IN USE` records come from the owner's private work logs, mined by his own AI assistant
and re-checked by a second instance of the same system. That re-check catches extraction errors.
It supplies neither independent verification nor protection against self-selection, and what it
does supply is traceability: each accepted event points at a dated artifact, records the model
identifier where available, and marks itself as an observation rather than a measurement. An
`OBSERVED IN USE` record never populates the controlled fields.

## How a card leaves

Models improve, Claude Code changes, and a failure mode can stop occurring. A card that no longer
addresses a live failure still costs context, so the collection removes it.

Three routes lead out, and each is recorded in [`RETIRED.md`](RETIRED.md) with the evidence intact.

- **A screen.** A card can be re-screened with
  [`skill-harness`](https://github.com/MrBinnacle/skill-harness) when a major model or platform
  change warrants it. The same task runs with the card and without it, and the result is reported
  only as far as the evidence carries it.
- **A pre-registered trigger.** A card can retire against the trigger it registered in advance.
  Every published card carries one. The trigger names the specific platform or model change that
  would make the underlying failure impossible, written down before the change happens so the call
  cannot be reasoned backwards from the outcome.
- **Withdrawn on the policy.** A card can be withdrawn when its own record fails an admission
  question outright, such as zero observed occurrences over its whole life.

Two of the routes have been used so far. A card retired against its own trigger when Claude Code
shipped the change it named, and a card was withdrawn on the policy because its own record could
not satisfy the criterion the policy requires. No card has left on a screen result yet. Some exits
are staged: the card leaves the published plugins at once and sits on watch in `RETIRED.md` before
the removal is final.
[ADR 0007](docs/adr/0007-retirement-is-staged-for-three-exits.md) has the rules.
[`RETIRED.md`](RETIRED.md) lists every departure with its evidence.

The admission policy caps what enters and the retirement routes take cards back out, so the
collection stays small and covers little ground. For breadth,
[Matt Pocock's skills collection](https://github.com/mattpocock/skills) is the larger one.

## Install

**Claude Code plugin marketplace.** The collection ships
[`.claude-plugin/marketplace.json`](.claude-plugin/marketplace.json), which groups the cards into
one plugin per bucket:

Run these two commands one at a time. Claude Code reads a paste of both in one block as a single
malformed URL (#408).

```text
/plugin marketplace add https://github.com/MrBinnacle/skills.git
```

```text
/plugin install mrbinnacle-engineering
```

The other plugins are `binnacle-discovery`, `mrbinnacle-orchestration`, `mrbinnacle-meta`, and the two Claude Code mods
`binnacle-hud` and `tips-anywhere`. Install only the ones you want. Pi installs from the
[README](README.md).

**Installer.** `npx skills add` writes three things under the directory you run it in: every card
as a real directory in `.agents/skills/`, a symbolic link to each of those in `.claude/skills/`,
and a `skills-lock.json` recording each card's source path and a hash. `--global` writes to your
home directory instead. The links are the installer's behaviour, not this collection's. Tooling
that does not follow symbolic links should read `.agents/skills/` directly.

```text
npx skills add MrBinnacle/skills
```

This route has no install receipt since v2.0.0, so what it installs from the current tree is
untested.

Those two directories are the installer's own convention for agent tools that read one path or
the other. This collection does not choose them and does not configure them.

It tracks `main` rather than a tag.

The same route lists the collection on [skills.sh](https://www.skills.sh/MrBinnacle/skills), the
directory behind that command, where each card appears by name with its install count. That
directory ranks by installs only. It carries none of the evidence records described above.

The marketplace names each plugin and its bucket folder, and each bucket's
`.claude-plugin/plugin.json` names that plugin's cards and version. Together they are the
machine-readable statement of what ships. `scripts/validate_conformance.py` rejects two ways they and the published tree
can disagree: a path a plugin names with no card at it, and a published card no plugin names.
That is standing obligation **O7** in that script.

**What a version promises.** The install path and the card format, not the card set. Admitting or retiring a card is a minor change, so the cards you can install are expected to change under a minor release; changing the install path so that your installed plugins stop updating, or changing the format of a card, would be a major one. A card's name is covered too, so renaming one is a major change. You resolve a card by its name, and a rename stops your existing reference working. Moving a card from always-on to by hand is a major change as well, because the card stops firing on its own and nothing else tells you; moving it back is minor ([ADR 0008](docs/adr/0008-always-on-needs-two-occasions-or-a-controlled-result.md)). That narrowing is deliberate, and [ADR 0002](docs/adr/0002-a-release-is-a-delivery-event.md) records why, with [ADR 0003](docs/adr/0003-a-cards-name-is-part-of-the-declared-surface.md) recording why the name is inside it.

## Repository layout

```text
skills/
  engineering/     workflow disciplines for shipping software
  orchestration/   disciplines for multi-agent work
  meta/            skills about the skill system itself
  discovery/       skills for exploring options and reopening decisions

mechanisms/        Pi extensions, including the Pi Binnacle HUD
mods/              Claude Code mods: binnacle-hud and tips-anywhere
scripts/           the checks named on this page, and their tests
docs/adr/          architecture decision records
```

Every published card directory contains these four:

```text
SKILL.md            entry point
gotchas.md          append-only record of observed failure modes
EVIDENCE.md         provenance and evaluation record
evals/evals.json    the card's evaluation cases
```

Cards may carry more. A card that needs supporting prose adds it as a further Markdown file. The
`im-down` and `im-up` cards ship the Python scripts and fixtures their procedures call, Binnacle
Advantage ships its `advantage.py` engine, and Reconsider ships the `scripts/git_path.py` helper.
