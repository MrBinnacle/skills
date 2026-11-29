---
"mrbinnacle-skills": patch
---

Binnacle HUD on Claude Code: `/hud` and `/log` no longer wait for Claude's reply to end. Before, `/hud` could wait in a queue with the cursor still in the prompt, so a thought typed there could be sent to Claude. Wait until the panel says "enter keeps it in Log" before you type. For `/log`, send it with nothing after it, then type the thought under **Other**.
