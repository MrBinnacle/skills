---
"mrbinnacle-skills": patch
---

`im-up`, `im-down` and the Pi `session-packet` mechanism now bind a verdict to one revision (MRB-350). Before, the validator read HEAD and branch once, before its claim probes and receiver checks. A passing probe or check that committed or switched branch then left an `ACCEPTED` receipt for a revision the packet never named. The producers had the same gap: `close_session.py`, `snapshot_state.py` and the Pi close wrote a packet whose recorded passes and recorded HEAD came from different revisions. Each path now reads HEAD and branch before the first probe or check, after each command probe, after each receiver check and after the last one. At the first read that differs, no later probe or check runs, and the packet is refused. A later probe or check therefore cannot move HEAD or branch back and hide the move. In receive mode the refusal sets `packet_assertions_held` to `false`.

The receiver-check cache stores a pass only when HEAD and branch after the run equal the first read, and no check runs after a move, so no check that started on a moved revision can store a pass for a later open. Its key now includes a key version and the resolved repository root, and it is computed again after each run. Before, an input that changed during a run stored the pass under the earlier key, and a later open on the earlier input was served that pass without a run. Two repositories that declared the same absolute input also shared one pass. Every existing cache entry becomes unreachable, so each cached check runs once more after the upgrade.

The cache key version is now `key-v3`, so passes that pre-release candidates stored under `key-v2` are never served. A weekly full run cut short by a move no longer counts as the weekly run.

These checks do not detect a move made and undone inside one probe or one check, a content change at the same HEAD, a branch or tag created without switching to it, a move of another worktree's branch, or an input a check reads but does not declare. A cached pass is not bound to the HEAD and branch it was earned on.
