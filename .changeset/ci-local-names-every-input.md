---
"mrbinnacle-skills": patch
---

`scripts/ci_local.py` now names every input of a run in its tally. Before, two runs could print the same label when they had tested different things: the label covered the commit and edits to tracked files only. It now also covers untracked files, the private files that `.git/info/exclude` keeps out of the repository, the workflow file, and any `--job` or `--match` filter, with the number of steps the filter selected. A run whose private or untracked files change while it runs exits 1, as it already did for tracked files.
