---
"mrbinnacle-skills": patch
---

Binnacle HUD on Pi: the observer now follows Pi's `context_edit` entries. If one hides an entry from the agent or replaces its content, the observer reads the turns and your request as the latest edit on the branch leaves them. Before, it read the original text. An edit does not undo what was already sent, and a started review, a saved note or a compaction summary can still repeat the old text. An edit made as a turn ends can also be saved after a review or recheck has read the original. Earlier versions ignore saved edits, so turning the observer back on there can send the original. The README says how to keep that text from the observer (#750).
