---
"mrbinnacle-skills": minor
---

Binnacle HUD for Pi: before it shows a heads-up, the observer reads any newer turns and may decide that the matter is already settled. Until now it could drop the heads-up without pointing to anything that settled it, so you could miss a real warning. Now it must quote the newer turns, and the HUD checks that the quote is there and saves it with the dropped heads-up. Without a matching quote, or if that second check fails, you see the heads-up.
