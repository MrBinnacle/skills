---
"mrbinnacle-skills": patch
---

Binnacle HUD on Pi: the observer now follows Pi's `context_edit` entries. If one hides an entry from the agent or replaces its content, the observer reads the turns and your request as the latest edit on the branch leaves them. Before, it read the original text. An edit does not undo what was already sent, and a started review, a saved note or a compaction summary can still repeat the old text (#750).
