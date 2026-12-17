---
"mrbinnacle-skills": patch
---

`pull-rebase`: the pre-flight step now acts on `true`, `merges` or `interactive`, not only `true`. A reader who saw `merges` or `interactive` could decide a pull was safe and have their local commits rebased. The "When this fires" conditions name the same three values.
