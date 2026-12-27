---
"mrbinnacle-skills": patch
---

Binnacle HUD on Pi: the observer stays off when the file that stores its setting is damaged or holds a value this version does not know, and the HUD says so. Before, it turned back on and could make paid model calls. `/hud observer off` now also reaches every other open Pi window before its next observer call or forward. Before, those windows kept calling until their next session.
