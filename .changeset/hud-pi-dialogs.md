---
"mrbinnacle-skills": patch
---

Binnacle HUD on Pi: the panel now hides while one of the HUD's own dialogs is open. Before, it could cover the dialog, including the question or the lines you were about to approve as Memory. `/hud send`, `/hud withdraw` and the other full `/hud` commands now run with one Enter. Before, the first Enter only accepted a completion you had already typed. Send no longer asks you to approve Memory when the window is too short to show every line. It tells you, and your draft stays. Before, Enter could approve lines that were off the screen. Withdraw still works in a short window, and gives the number of approved lines instead of listing them. If the same session is open in two Pi windows, a Send or withdrawal saved in one now applies to the other's next request. Before, the other window could keep sending lines you had withdrawn.
