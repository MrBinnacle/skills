---
"mrbinnacle-skills": minor
---

Pi: `eol-guard` now gives its notice in six cases it missed: the command that converted a file then failed; the command also committed the file; the file was renamed first; its name holds a character that git quotes, such as a double quote; Pi was opened through a linked folder; or the path was written with a leading `@`. It also says so when git cannot list the changed files. Commits that arrive by pull, checkout, merge or rebase are not reported. In the HUD, "Forget a thought" now lists every thought in the Log, up to 100. Before, it listed only the newest 10.
