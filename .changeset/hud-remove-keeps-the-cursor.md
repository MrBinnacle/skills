---
"mrbinnacle-skills": patch
---

Binnacle HUD for Claude Code: after you remove a Memory line, the cursor goes to the HUD field, so new wording typed next stays in the HUD. Before this, that text went to Claude's prompt, and Enter sent it to Claude. To remove several lines, press Tab before each number. While the cursor is on the actions, the HUD now says that any other key goes to the prompt. Claude Code routes those keys, and the HUD does not block them. Text typed after a Send or Withdraw dialog also still goes to Claude's prompt; run `/hud` to return to the field.
