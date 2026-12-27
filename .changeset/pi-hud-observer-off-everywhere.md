---
"mrbinnacle-skills": minor
---

Binnacle HUD for Pi: turning the observer off in one window now stops it in every open window. The setting always said that it applied to every session, but a window that was already open kept its old setting and could go on making paid observer calls until you restarted it. Each window now reads the setting again before every observer call and before it forwards a heads-up. If the settings file goes away while a window is open, that window keeps the mode it has until you start or open another session there.
