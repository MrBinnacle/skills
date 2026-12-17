---
"mrbinnacle-skills": patch
---

`pull-rebase`: the pre-flight step now covers every config value that rebases, not only `true`. A reader who saw `merges` or `interactive` could decide a pull was safe and have their local commits rebased. The step now names the safe values instead: a false literal (`false`, `no`, `off` or `0`) or an unset key. It lists the rebasing spellings from the git 2.56.0 manual (`yes`, `on`, `1`, `m`, `i`) and treats an empty line as rebase, because git reads a key written with no value as true. The "When this fires" conditions name `merges` and `interactive` alongside `true`.
