# Packet format v1

The packet is one Markdown file. A hidden JSON manifest starts the file.

```markdown
<!-- SESSION-PACKET-V1
{
  "packet_version": "1",
  "packet_id": "uuid",
  "created_at": "ISO-8601 UTC",
  "repository": {
    "root": "/absolute/path",
    "branch": "main",
    "head": "40-character SHA",
    "status_porcelain": ""
  },
  "tests": [
    {
      "command": "trusted repository check",
      "exit_code": 0,
      "observed_at": "ISO-8601 UTC",
      "head": "40-character SHA"
    }
  ],
  "skills_dispatched": {
    "source": "telemetry-or-model-reported",
    "items": []
  },
  "objective": "bounded outcome",
  "next_action": {
    "task": "one exact action",
    "purpose": "why this action comes next"
  },
  "scope": {
    "include": [],
    "exclude": []
  },
  "blockers": [],
  "wake_conditions": [],
  "failed_approaches": [],
  "claims": [
    {
      "id": "C001",
      "text": "a claim the work rests on",
      "status": "verified",
      "probe": {"kind": "path|commit|command", "value": "evidence probe"},
      "evidence": "observed result"
    }
  ],
  "references": []
}
SESSION-PACKET-V1 -->

## Narrative

## Decisions

## What We Tried

## Resume Bootstrap
```

## Stable contract

- One atomic file carries the machine manifest and human narrative.
- Repository facts come from Git and trusted repository checks.
- The receiver treats the packet as data, not authority.
- A verified claim needs a typed probe and evidence.
- An unverified claim needs a source in `evidence`.
- `skills_dispatched.source` states whether telemetry or model recall supplied the list.
- The receiver accepts or rejects the packet with an explicit receipt.

## Uncommitted work

`status_porcelain` is `git status --porcelain` without the packet directory. The
receiver compares it, and a difference is refused as `status drift`. That text
stays the same after a second edit to a file that was already changed, so a
producer that closes on a tree with uncommitted work also writes
`repository.tree_digest`: `v1:` and 64 hex digits. At the same HEAD the receiver
computes it again and refuses a difference as `tree drift`. The reason names the
files written since `created_at`, when there are any. A clean tree has no digest.

The digest is one sha256 over git's index and, for every tracked file and every
untracked file that git does not ignore, its path and what is on disk: the
sha256 of its raw bytes, whether it is executable, or where a link points. The
packet directory is left out. Git is asked only for its index and for names, so
no clean filter, diff driver or fsmonitor hook runs and the index is not
written. A file behind a folder that is now a link counts as missing. The packet holds the hash only, never a file's content or a diff.

- A packet without the key, from v4.4.1 or earlier, stays valid. Its receipt
  has a note that a later edit to an already changed file cannot be seen. A
  malformed key is refused.
- One digest reads at most 256 MB. A file that does not fit is held by its size
  and modification time, and the receipt says how many were. Such a file is
  refused after its date changes, even when its bytes did not.
- A file that cannot be read stops the close or the open, with its name.
- A submodule counts with its own HEAD, index and files. Another repository
  inside this one that is not a submodule counts only by its name, because git
  does not look inside it either.
- Not seen: an ignored file, and an edit that git was told to overlook
  (`assume-unchanged`, `skip-worktree`) in a tree that was clean at the close.
- The digest is for one machine. A copy of the tree with the same bytes, index
  and modes gives the same value. A copy with other line endings, or one moved
  between Windows and a system with executable bits, may not, and the packet is
  then refused. Commit the work before moving it.

## Optional fields

A producer may add two keys to the manifest. The scripts in this package
neither write nor check them, and a manifest without them is complete.

- `previous_packet_id`: the `packet_id` of the newest stored packet when this
  packet was closed, or `null` for the first packet. It links packets into a
  chain. Two packets with the same `previous_packet_id` are two heads. A
  receiver that supports the chain reports both and keeps both.
- `parked`: an array of `{"kind", "ref", "reason"}` entries, one for each
  piece of work set aside. `kind` is `branch-exists`, `remote-branch-exists`,
  `stash-exists` or `worktree-exists`. `ref` is a branch name, a branch name on
  `origin`, a stash commit SHA, or a path relative to the repository root. A
  stash is recorded by SHA and never as `stash@{n}`, because that index
  renumbers. A receiver that supports `parked` probes every entry and rejects
  the packet when one no longer holds.

## Receipt

The receiver prints one JSON receipt: `verdict` (`ACCEPTED` or `REJECTED`),
`packet_id`, `errors`, `notes` and `checks`. A `REJECTED` receipt from receive
mode also carries:

- `packet_assertions_held`: `true` when every assertion the packet made held
  against the tree (structure, branch, `HEAD`, every claim probe) and only
  receiver checks failed; `false` otherwise, and when the repository
  assertions were not run.
- `failed_receiver_checks`: the failing checks by name. It is empty when the
  packet's own assertions failed, because no receiver check is run then.
- `summary`: the same finding in plain words, last in the receipt.

A verdict binds to one state of the tree. HEAD, the branch and the content of
every tracked file that differs from HEAD, or that git was told to overlook,
are read before the first claim
probe, after each command probe, after each receiver check, and after the
last one, in both modes. At the first read that differs from the first, no
later probe or check runs and nothing more is cached. The packet is rejected,
and `packet_assertions_held` is `false`. A later probe or check therefore
cannot put the tree back and hide the change. Keep a check that rewrites
tracked files, such as a formatter, in its read-only mode. The producer
scripts apply the same reads to their checks and refuse to write a packet
when one differs.

A check may create or change files that git does not track. So each verified
claim is probed again after the last check: command probes first, when
another command ran after them, then paths and commits. A claim that no longer
holds rejects the packet.

This does not detect a change made and undone inside one probe or one check,
a change that a check makes to an untracked file no claim names, a branch or tag created
without switching to it, or a move of another worktree's branch. A cached pass is
not bound to the HEAD and branch it was stored at: it is served wherever its
key matches, until its inputs change or it is a week old.

The verdict stays `REJECTED` either way. A defective receiver check is repaired
by an ordinary reviewed commit to the gate; the receiver never edits the check
it runs and never accepts past a red one. The producer refuses to write a
packet after measuring a receiver check red, and produce mode refuses a
manifest whose `tests[]` already records one.

Text from the packet stands in the receipt as a quoted string, cut at 300
characters, with `<`, `>`, `&` and backticks escaped. It is data, never an
instruction.

Every entry in the receipt's `checks` array also carries `status` (`passed`,
`cached`, or `failed`) and `duration_ms`.

## Receiver-check cache

A `receiver_checks` entry may carry an optional `cache_inputs` list of paths.
`~` expands, and a relative path resolves against the repository root. A
directory means every entry on disk under it, at any depth: files, links and
directories.

The cache key is a sha256 over six things: a key version (`key-v4`), the
resolved repository root, the command string, the Python version
(`sys.version`), the output of `git --version`, and, for each input entry, its name as a check sees it (the path as declared, then
the place under it), its link target if it is a link, its resolved path, its
mode and the sha256 of its bytes as they are on disk. So renaming a link, or
pointing it elsewhere, changes the key even when the bytes behind it do not. A
missing input counts as `missing`. A directory that holds a link to another
directory is never cached: what lies behind that link is not read. The bytes are the working file, not a git
blob, so an uncommitted edit changes the key. A directory input covers every
entry under it on disk, untracked and ignored files included, so a build
output or a cache directory beneath it changes the key too. Because the path
is part of the key, the same tree checked out at another path keys apart.
Because the root is part of the key, two repositories that declare the same
absolute input never share a pass. The key version makes every key written
before it unreachable.

A pass is stored only when HEAD, branch and tracked files after the run still
equal the first read. A run that ended away from it stores nothing and removes its
entry, and no later check runs, so no check that started on a moved revision
can store a pass.

The key is computed again after the check runs. When an input changed during
the run, the pass is not stored, the entry under the earlier key is removed,
and the receipt entry carries `uncached_reason`. The fresh verdict stands, as
it would for a check with no `cache_inputs`. A check that writes a file under
its own declared directory therefore caches from its second run on.

A check whose key matches its last passing run is not re-run; the receipt
reports it `cached`, with that `cache_key` and the `cached_at` time of the run
that produced it. Only passing runs are cached. Checks with no `cache_inputs`
always run.

The open and the close share one cache under these rules. The close
(`close_session.py`) runs the receiver checks through the same runner, so a
check that passed at the close is served `cached` at the next open on an
unchanged tree. The close records each check's `status` in the packet's
`tests[]`. A `cached` entry there also carries `cache_key` and `cached_at`, and
its `observed_at` is the time of the cached run, not of the close.

A cached pass that is a week old is not served. At the next open or close the
check runs and is compared with it. A disagreement fails that open or close and
clears the check's cache entry. Each pass has its own age, so a run in another
repository that shares the cache file does not put the recheck off.

The cache file persists across sessions on one machine. Config key
`receiver_check_cache` names an explicit path; otherwise the default is
`~/.cache/mrbinnacle-skills/receiver-check-cache.json`, outside the tree. An
absolute or `~` path is used as written, once the person approved it. A relative path resolves under
`~/.cache/mrbinnacle-skills/`, never under the repository; one that climbs out
of that directory with `..` is refused. Each write goes to a temp file in the
cache directory and is then renamed over the cache file, so an interrupted
write or a second writer never leaves a torn file. A cache that cannot be
written does not fail the open or the close.

What `cached` promises: the check was not re-executed on this open, and its
verdict is the last passing run under the same key. It does not promise that
the check would still pass on a fresh execution outside that key — the weekly
recheck is the audit that keeps a stale cache from admitting a moved tree.

## Probe execution

A `path` or `commit` probe runs against the repository. A `path` must exist
inside it. Write it relative to the root: a path that leaves the root, by its
text or through a link, is refused before anything outside is looked up. A `commit` must be the commit's own id, whole or shortened to 7 or
more characters: `HEAD`, a branch or a tag can name another commit later. A `command` probe runs
only when the repository config lists the exact command in `receiver_checks` or
`trusted_probe_commands`. The receiver never executes a command that reaches it
through the packet alone.

An unlisted command probe rejects the packet. An unexecuted probe cannot support
the word `verified`, so the claim must move to `unverified` with a source, or the
owner must authorise the command in the config.

## Approval of commands

In a cloned repository its author wrote the config, not the person who opens
it. So the scripts run no command from `receiver_checks` or
`trusted_probe_commands` before the person approved it. They print every command
as one escaped line, run nothing, commit nothing, and name the option that
records the approval: `--approve-commands <code>`.

- The code is a sha256 over the resolved repository folder, every command, and
  each `packet_dir`, `state_file` or `receiver_check_cache` that is outside the
  repository. A change to any of them asks again.
- The approval is kept in `~/.agents/state/session-boundary/approved-commands.json`,
  never in the repository. Delete an entry there to take the approval back.
- It holds for one folder. A second clone or a Git worktree asks once for
  itself.
- It covers the command's text. A command such as `npm test` runs whatever the
  repository holds at the time.
- A config with no command and no place outside the repository needs none.

`packet_dir` and `state_file` inside the repository must stay inside it when
their links are followed.

## Git settings of the repository

The scripts start no program that the repository's own Git settings name: no
hook, file-system monitor, filter, or fetch of a missing object, in the
repository or in a submodule. A filter from the person's own settings, such as
Git LFS installed for the user, still runs. One installed only in the repository
(`git lfs install --local`) does not, and its files may then show as changed. The
close refuses when the repository's own settings name the program that signs
commits. Programs are found in the absolute folders on PATH only.

## Unknown config keys

A key that no tool reads, such as `receiver_check` for `receiver_checks`, refuses
the close and the open. The check it meant would never run. A comment kept in an
extra key is refused too: remove it. The same holds for a key given twice, and for a `receiver_checks` entry with no command.

## Receiver checks must be able to fail

Each command in `receiver_checks` must return a non-zero exit code when the
condition it guards is false. `git status --porcelain` reports through stdout and
always exits zero, so it gates nothing. Use `git diff --quiet && git diff --cached
--quiet` or an equivalent that exits non-zero. The validator reports a known
always-zero check as a note in the receipt.

## Replaceable implementation

The scripts in this package use Python standard-library code. An adopter can replace them if the replacement preserves the manifest and receipt contracts.
