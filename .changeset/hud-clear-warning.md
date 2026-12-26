---
"mrbinnacle-skills": patch
---

`binnacle-hud`: the README now warns that `/clear` in Claude Code empties the HUD. Claude Code resets each mod's session state on `/clear`, so the Log, the Memory draft, the record of the last Send, the heads-up list and any failed keeps are gone, with no warning, and the mod keeps no file to restore them from. The warning sits before the README's advice to run `/clear` to stop old Memory, and tells readers to copy out anything they want to keep first.
