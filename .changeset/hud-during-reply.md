---
"mrbinnacle-skills": patch
---

Binnacle HUD on Claude Code: `/hud` and `/log` no longer wait for Claude's reply to end. Before, a thought typed after `/hud` during a reply went to the prompt, and Enter sent it to Claude. Wait until the panel says "enter keeps it in Log" before you type.
