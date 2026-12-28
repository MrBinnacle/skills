---
"mrbinnacle-skills": minor
---

The two HUDs, Tips Anywhere and `pretooluse-prose` handle text from elsewhere more carefully.

- Binnacle HUD for Claude Code: the heads-up on the screen stays selected when a new one arrives, so "Hand to Claude" gives Claude the one you read.
- Tips Anywhere: the question that asks whether to pass a heads-up to Claude shows quoted text and tables whole, also in an app that draws the note as Markdown.
- Binnacle HUD on Pi: the observer stays off, with a message, when `PI_CODING_AGENT_DIR` is not a full path. Its record marks who wrote each turn, and notes read back from a session are cleaned like new ones. No replay has measured the changed prompt. The evaluation tools close their files to other accounts on Linux and macOS.
- `pretooluse-prose`: a guard built from the card now needs `bash_commands.py` beside it. Copy both files. It reads a heredoc wherever it stands in the command.
- `scripts/check-installed-skills.sh` now lists compiled Python in an installed skill. Delete the `__pycache__` folders it names and run it again; Python writes them anew.
- The probes in `dead-predicate` ignore Python files of the project you run them in.
