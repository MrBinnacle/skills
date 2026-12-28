---
"mrbinnacle-skills": minor
---

Pi `reviewer`, `eol-guard` and `verify-gate`: the change under review does not set the rules of its own review.

- `/review` uses the `reviewer` settings committed in the base it compares with, and the result says where they came from. If the base has none, it uses the file in your working tree and says that the change may have set it. To try new settings, commit them and review against that commit. To review a branch you did not write, name the target branch as the base.
- The result lists the files the reviewer opened. A review that opened none, or that claims others, is `degraded`. So is one with a changed submodule, or with changed lines that Git leaves out of the diff, such as UTF-16 text.
- Names and the reviewer's own text are quoted, and long text is cut. A clone that lacks objects is refused, because the review fetches nothing.
- `eol-guard` skips files that go through a Git filter, such as Git LFS, and says so once in a run. The gate's message names at most 20 files.
- `reviewer` and `eol-guard` start Git by its full path, and start no program that the repository's own settings name.
