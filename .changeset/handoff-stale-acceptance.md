---
"mrbinnacle-skills": minor
---

`im-up`, `im-down` and the Pi `session-packet` mechanism no longer accept a handoff on stale or skipped checks. Four cases passed before, in v4.4.0 too, and are now refused or checked again. The last two are about the saved results that `im-up` and `im-down` keep; the Pi mechanism keeps none.

- A packet whose `claims`, `receiver_checks` or `cache_inputs` was not a list, or held an entry of the wrong shape, skipped those checks and was accepted. It is now refused, and the message names the field.
- A check that changed a tracked file without a new commit left claims standing that were no longer true. A change to a tracked file while the checks run now refuses the packet, and each claim is checked again after the last check. If one of your checks rewrites files, such as a formatter, run it in its read-only mode.
- Renaming a link, pointing it elsewhere, changing a file's mode or removing an empty folder under `cache_inputs` still served the old pass. Each now runs the check again. A folder that holds a link to another folder is never served from the cache.
- The weekly recheck was counted once for the whole cache file, so a run in one repository put off the recheck in another. Each pass now has its own age, and one that is a week old is not served.
