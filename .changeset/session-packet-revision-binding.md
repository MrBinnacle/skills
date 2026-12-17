---
"mrbinnacle-skills": patch
---

`im-up`, `im-down` and the Pi `session-packet` mechanism now bind a verdict to one revision (MRB-350). Before, the validator read HEAD and branch once, before its claim probes and receiver checks. A passing probe or check that committed or switched branch then left an `ACCEPTED` receipt for a revision the packet never named. The producers had the same gap: `close_session.py`, `snapshot_state.py` and the Pi close wrote a packet whose recorded passes and recorded HEAD came from different revisions. Each path now reads HEAD and branch before the first probe or check, after each receiver check and after the last one, and refuses when any read differs from the first. A check that passes on another branch is refused even when a later check switches back. In receive mode the refusal sets `packet_assertions_held` to `false`.

The receiver-check cache stores a pass only when HEAD and branch after the run equal the first read, so a refused run no longer serves its pass to the next open. Its key now includes a key version and the resolved repository root, and it is computed again after each run. Before, an input that changed during a run stored the pass under the earlier key, and a later open on the earlier input was served that pass without a run. Two repositories that declared the same absolute input also shared one pass. Every existing cache entry becomes unreachable, so each cached check runs once more after the upgrade.

These checks do not detect a move made and undone inside one check or across the claim probes, a content change at the same HEAD, or an input a check reads but does not declare.
