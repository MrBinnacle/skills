# session-packet

A Pi port of the `im-down` / `im-up` session-boundary packet. The packet format is v1 from
`skills/engineering/im-down/PACKET-FORMAT.md`. The manifest keys stay snake_case. A packet that this
extension produces and fills is `ACCEPTED` by `validate_packet.py` in produce mode and in receive
mode. This was checked once against a real repository. The reverse direction (a Python-produced
packet opened here) was not tested end to end; the Python fixtures pass the structure rules.

## Deliberate deviations from the Python contract

1. **No receiver-check cache and no weekly uncached audit.** `cache_inputs` and
   `receiver_check_cache` are not supported. Every receiver check runs on every open and every close,
   so a check's `status` is only `passed` or `failed`, never `cached`.
2. **No state file and no close commit.** `/packet-close` never commits. It follows the
   `snapshot_state.py` path, where the project owns its own close. The project commits its close
   first. Then `/packet-close` measures that HEAD. The `closeCommit.contains` and unclaimed-HEAD
   refusals enforce this order (with `chain` on, the chain checks replace the unclaimed-HEAD
   refusal). Because no state file exists, `/packet-open` does not return a `state_read`.
3. **The status text covers a branch store too.** Both tools compare `status_porcelain`, and
   `tree_digest` when the tree had uncommitted work ([PACKET-FORMAT.md](../../skills/engineering/im-down/PACKET-FORMAT.md),
   "Uncommitted work"). Both leave out the packet directory, because the packet file would otherwise
   make its own packet stale. This port also leaves out a branch store's worktree. With
   `headPolicy: "ancestor"`, both values are compared only while HEAD is unchanged.
4. **The fill cannot change the measured facts.** In produce mode, validation of the filled packet
   also refuses a change to `packet_id`, `created_at`, `repository` or `tests`. These are the values
   that `/packet-close` measured. With `chain` on, `previous_packet_id` is a measured fact too.
5. **Receiver checks and trusted command probes run through `sh -c`.** On Windows they run through
   Git Bash, `Git\bin\bash.exe` under Program Files, where Pi's own bash tool looks first. A Pi
   started from PowerShell or cmd has only `Git\cmd` on PATH, so a bare `sh` does not resolve, and
   a bare `bash` can resolve to WSL's `System32\bash.exe`. With no Git Bash there, they fall back to
   `sh` on PATH. Pi's `shellPath` setting is not read. Python's `shell=True` uses `cmd.exe`.
6. **Receive mode needs a `sessionPacket` section** in `.pi/engineering-env.json`. This replaces
   Python's `--config`. The section may be empty (`{}`). The file is read only when Pi trusts the
   project and `.pi/settings.json` exists; [DESIGN.md](../DESIGN.md), "Project config", says why, and
   how it is found when Pi starts in a subfolder. Pi must hold a saved decision to trust the project,
   or run with `pi -a`. Both commands refuse while the file is ignored or
   holds an unknown key, because a check it declares would not run. The unclaimed-HEAD check is on unless
   `chain` is on, because the packet store always has a value (default: the directory
   `.pi/session-packets`).
7. **An unreadable packet** (no markers, bad JSON, git failure) returns `{verdict, errors}` only.
   Python behaves the same way.
8. **Only a file named like a packet, `<UTC stamp>-<id>.md`, is one.** A README beside the packets is
   never the latest. A packet you renamed opens only when you give its path. A link, and a name dated
   more than a day ahead, is left out with a note. A packet of more than 4 MiB is refused.
9. **A packet is data from someone else.** The agent gets the verdict, and each error and note as one
   short quoted line. You get the whole receipt, with hidden characters shown as `\u....`. A path
   probe is refused before the path is looked up when it leads outside the repository.
10. **A repository's own git settings start no program.** File-system monitors, hooks, diff programs
   and filters named in `.git/config` are switched off for both commands. Filters in your own settings
   stay on. If you installed Git LFS for one repository only (`git lfs install --local`), run
   `git lfs install` once, or an LFS file can read as changed. A fetch or push is refused when the
   repository's own settings name a program for it, such as a `credential.helper`; the message names
   the setting, and `git config --global` is the place for it.
   When the remote is a folder on this computer, its own hooks do not run for a push either.
11. **The packet folder must be inside the repository, or named in the config.** A folder in the
   repository that is a link to somewhere outside it is refused.
12. **Opt-in extensions.** `headPolicy`, `chain`, `parked[]` and the branch store (next section) have
   no counterpart in the Python scripts. With none of them configured, this port behaves exactly as
   items 1 to 11 describe. `validate_packet.py` ignores the extra manifest keys, so it still reads a
   packet that carries them, but it checks none of them.

## Opt-in configuration

Every key below is optional. Leaving a key out keeps today's behaviour.

| Key | Values | Default | Effect |
|---|---|---|---|
| `headPolicy` | `"exact"` or `"ancestor"` | `"exact"` | How receive mode judges a packet HEAD that differs from the current HEAD. Produce mode is always exact, so a commit made during the fill still makes the packet stale. |
| `chain` | boolean | `false` | Each packet records `previous_packet_id`. The chain checks replace the unclaimed-HEAD refusal. |
| `store` | `{ "kind": "dir" }` or `{ "kind": "branch", "ref": "<branch>", "worktree": "<path>" }` | `{ "kind": "dir" }` | Where packets live. `worktree` defaults to `var/session-log-worktree`, relative to the repository root. |
| `publishChecks` | the same shape as `receiverChecks` | none | Commands that run on the finished packet before a branch store commits it. Needs a branch store. |

```json
{
  "sessionPacket": {
    "receiverChecks": [{ "name": "clean-tree", "command": "git diff --quiet && git diff --cached --quiet" }],
    "headPolicy": "ancestor",
    "chain": true,
    "store": { "kind": "branch", "ref": "session-log" },
    "publishChecks": [{ "name": "secret-scan", "command": "gitleaks dir \"$SESSION_PACKET\"" }]
  }
}
```

### `headPolicy: "ancestor"`

A packet HEAD that equals the current HEAD is checked as in exact mode, including
`status_porcelain`. A packet HEAD that differs is acceptable through the first route that holds.
Every route is tied to the packet HEAD itself. A branch name that exists, or a PR that merged, says
nothing about a commit that branch or PR does not hold. Each acceptance is a note in the receipt:

1. It is reachable from the current HEAD.
2. It is reachable from origin's default branch (`origin/HEAD`, or `git ls-remote --symref origin
   HEAD` when that ref is not set locally). That branch is fetched first. If the fetch fails, this
   route does not hold.
3. The packet's branch still exists on origin, under exactly `refs/heads/<branch>`, and holds the
   packet HEAD. The branch is fetched into `origin/<branch>` first, and the packet HEAD must be
   reachable from it. A force-pushed branch that no longer holds it is drift.
4. The packet's branch is absent on origin, and a merged PR of that branch has the packet HEAD as
   its head commit, or a head commit that descends from it (the squash-merge case). The probe is
   injectable. By default it runs
   `gh pr list --state merged --head <branch> --json number,headRefOid --limit 100`.

A `repository.head` that is not a full object id (40 or 64 hex characters) is drift before any
route runs: `HEAD~1`, `main` or an abbreviation names no fixed commit. A packet branch that is not a
valid branch name, such as `*`, is drift and is never matched against origin's branches.

When no route holds, the receipt carries one `HEAD drift: packet=<sha> current=<sha>: ...` error. The
error names every route that failed, and it names a vanished HEAD as absent from this repository.
When `gh` cannot run, or origin cannot be reached, the receipt gets a note and the drift stays an
error. A missing tool never turns drift into a pass.

Every call that reaches the network (`git fetch`, `git ls-remote`, `git push` and `gh`) runs with
a timeout of 30 seconds. A receiver check or other trusted command has a timeout of 600 seconds.
A call that times out is a failure that says `timed out`, never a success. Pi kills only the
`sh` it started, so a child of that shell can run on after the timeout and keep a lock.
Every git network call also runs with `-c credential.interactive=never -c core.askPass= -c
"core.sshCommand=ssh -o BatchMode=yes"`, so a credential prompt with no terminal to answer it
fails at once instead of hanging the session. A branch change is a note
(`branch changed: ...`), not `branch drift`, so a packet closed on a feature branch can be opened on
main after the merge. While HEAD has moved, `status_porcelain` and `tree_digest` are not compared, and a note says so.

### `chain: true`

The scaffold records `previous_packet_id`: the `packet_id` of the newest filled packet in the
store, or `null` for the first packet. An abandoned scaffold that still carries its markers is
never the parent, and neither is one whose `packet_id` is not a UUID. The scaffold also gets an empty `parked` array, and the fill
instructions explain it. The unclaimed-HEAD refusal is off, so a session may close again without a
new commit. When two stored packets name the same parent, open and close add a
`two heads: packets A and B both follow P; both are kept` note. Both packets are kept and neither
is refused.

### `parked[]`

A manifest may carry `parked: [{ "kind", "ref", "reason" }]`. Each entry records work set aside for
later. Receive mode probes every entry, and a failed probe rejects the packet like a failed claim
probe.

| `kind` | `ref` | Probe |
|---|---|---|
| `branch-exists` | branch name | `git show-ref --verify refs/heads/<ref>` |
| `remote-branch-exists` | branch name on origin | `git ls-remote --exit-code --heads origin`, and only exactly `refs/heads/<ref>` counts. An unreachable origin is a note, not an error. In a project with no `sessionPacket` section origin is not contacted, and a note says so. |
| `stash-exists` | stash commit SHA, at least 7 hex characters | a prefix match against `git stash list --format=%H` |
| `worktree-exists` | path, relative to the repository root | the path is one that `git worktree list --porcelain` names, and a `.git` is still in that folder. No other path is looked up. |

`stash@{n}` is refused in both modes, because the index renumbers when a stash is pushed or dropped.
The refusal names the command that records a stable SHA: `git rev-parse stash@{n}`. A `branch-exists` or
`remote-branch-exists` ref that is not a valid branch name, such as a glob, is an error and is never
probed. A manifest without `parked` is not checked for it.

### `store: { "kind": "branch", "ref": ... }`

- **Close.** The scaffold is written into a private worktree of the store branch, at `worktree`.
  The worktree is created on first use: from the local store branch, else from `origin/<ref>`, else
  as a new orphan branch. The orphan branch shares no history with the code. Creating it needs
  `git worktree add --orphan`, so an older git is refused with a message naming git 2.42.
  A worktree inside the repository is added to `.git/info/exclude` and to the `status_porcelain`
  exclusion.
- **Packets only.** Others can write to the branch, so its files are never checked out: they are
  read from git, and a new packet is added to the branch without them. The worktree holds only the
  packets you closed on this machine. A branch that holds anything but packets and a `README.md` is
  refused, with the names, before the agent is asked to fill anything.
- **Only this project's store.** Before the scaffold is written, before the commit and before each
  push, the worktree is checked. It must be registered in this repository, on the store branch,
  share this repository's git directory, and push to the same `origin` as the project. Another
  project's store, a clone or a copied directory is refused, even when its branch has the same
  name. Up to v4.4.0 only the branch name was checked, so a `worktree` path that held another
  project's store sent the packet to that project's origin. A relative `origin` URL is refused too,
  because git resolves it against the store's own directory. Give the store's `worktree` a path that
  no other project uses. The default is inside the repository.
- **Publish.** When the fill is `ACCEPTED`, the packet is committed to the store branch as
  `<UTC stamp>-<id8>.md` and pushed to origin. A failed push is a warning, not a refusal. When
  origin has newer packets, the ones not pushed yet are committed again on top of them, as one
  commit. That cannot conflict, because every file name is unique. Store commits are not signed.
- **Open.** Open fetches `origin/<ref>`. It reads the newest packet from the local store branch and
  from origin's, whichever holds the newer name. A local store commit that is not on origin is
  reported as a `packet unpushed: ...` note. A failed fetch is a note too.
- **The store bypasses the repository's hooks.** They are written for the code tree, and in the
  orphan tree, which has no hook config, a framework such as pre-commit fails every push. The gate
  on those bytes is this extension's own scan, then your `publishChecks`. The packet file must still
  hold exactly the validated text after them, and the commit holds that file and nothing else new.
- **The scan.** A possible secret, an email address, or an absolute path that names this project's
  folder or your home folder refuses the commit, and nothing is committed or pushed. For the same
  reason `repository.root` is `.` in a branch store. Produce mode runs the same scan, so the agent
  gets a correction turn before the publish. The scan knows the published shapes of `sk-` keys,
  GitHub and GitLab tokens, npm tokens, AWS access key ids, Google API keys, Stripe live keys, Slack
  tokens, and PEM and PGP private keys. It cannot know a password or your own token formats.
- **Your own scan.** Add it as a publish check. Each command runs in `sh` at the repository root
  with the packet's path in `$SESSION_PACKET`, and an exit code other than 0 refuses the commit and
  shows you the output. A receiver check cannot do this: it runs before the packet is written, and
  again when the packet is opened.
- The remote is always `origin`. In branch mode, `dir` is unused except as a status exclusion. An
  abandoned, unfilled scaffold stays uncommitted in the worktree. It never enters the store, so it
  claims no HEAD.

## Commands

- `/packet-close <objective…>` does these steps in order:
  1. Refuses an empty objective.
  2. Runs every receiver check. If one is red, it refuses and writes no file. The refusal JSON lists
     `failed_receiver_checks` with the output of each failed check.
  3. Refuses when HEAD lacks the `closeCommit` marker or when a prior packet already claims HEAD. It
     makes this check before the agent spends a turn on the fill.
  4. Writes a scaffold to `<dir>/<UTC stamp>-<id8>.md` (or, with a branch store, into the store's
     worktree). The scaffold contains the measured repository facts and the `tests[]` entries.
     `__REQUIRED__` markers stand in for the narrative.
  5. Sends the agent a user message that asks it to fill the scaffold.

  When the agent stops (`agent_before_settle`), the extension validates the file in produce mode. An
  `ACCEPTED` receipt goes to the operator. With a branch store, the packet is committed and pushed
  first, and the operator also gets the publish result. A `REJECTED` receipt goes back to the agent
  as a continuation, at most twice. After that, the extension gives up and reports the rejection as an
  error.
- `/packet-open [path]` validates the latest packet (or the packet at `path`) in receive mode. It
  notifies the operator with the receipt JSON and also posts the verdict and the quoted errors and
  notes into the session.
- Nothing runs at session start. Until 2026-10-31 a `session_start` handler ran the `/packet-open`
  check when the project declared `sessionPacket`, which ran that project's `receiverChecks` shell
  commands on open with no prompt. Receive mode runs only on the explicit command.

### Why two steps for the close

Only the model can write the narrative and the claims, so the close cannot be one mechanical
command. The extension keeps the refusals mechanical. All measurement and refusal happens before the
model is asked to write anything. Validation runs when the agent stops, and nobody needs to remember
to run it. If the agent leaves a scaffold unfinished, that scaffold still claims HEAD, as in Python.
Delete the scaffold, or close again after a new commit.

## Layout

The core modules import nothing from Pi. Process execution is injected as `Exec`, which has the same
shape as `pi.exec`.

| File | Role |
|---|---|
| `packet.ts` | Extracts the manifest. Holds the structure, placeholder and recorded-check rules and the always-zero lint. |
| `repo.ts` | Holds the git assertions (branch, HEAD, porcelain status, path/commit/command probes), the close-commit check, the unclaimed-HEAD check and the shell runner. |
| `digest.ts` | Holds `tree_digest`: one hash over the uncommitted content, equal to the Python validator's. |
| `head.ts` | Holds the `ancestor` head policy and the default `gh` squash-merge probe. |
| `parked.ts` | Holds the receive-mode probes for `parked[]`. |
| `chain.ts` | Holds the packet chain: the newest packet id and the two-heads note. |
| `store.ts` | Holds the dir and branch stores: listing, the private worktree, and publishing. |
| `validate.ts` | Runs the receiver checks and builds the receipt. |
| `close.ts` | Holds the producer: the snapshot and its refusals, the scaffold, the fill instructions and the fill validation. |
| `settings.ts` | Parses the `sessionPacket` config section. |
| `index.ts` | The Pi adapter. |
| `testkit.ts`, `*.test.ts`, `fixtures/` | The bun tests. They run against real temporary git repositories. |

The adapter tests use a fake `ExtensionAPI`. The `agent_before_settle` continuation path has not been
exercised against a live model.
