---
"mrbinnacle-skills": patch
---

Binnacle HUD for Pi: the observer no longer sends `!!` commands or their output to its model. Pi keeps them out of the agent's requests, but the HUD still included them in its own review and note-check requests. The observer is on by default. Commands run with a single `!` still reach the observer, as they reach the agent.
