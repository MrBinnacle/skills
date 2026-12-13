---
"mrbinnacle-skills": patch
---

`session-packet` no longer reports a fork when a sibling packet is an unfinished scaffold. Before this fix, the chain's fork scan counted an abandoned scaffold as a completed child, while parent selection already skipped it. Both paths now use the same eligibility rule. A regression test in `chain.test.ts` checks both cases: an abandoned sibling produces no fork note, and completing that sibling produces one. The fix landed in #771 without a changeset; this entry adds the release note.
