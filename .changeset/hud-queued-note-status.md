---
"mrbinnacle-skills": patch
---

Binnacle HUD on Pi: a heads-up given to a busy agent now says "queued for the agent" until the HUD sees it in a request Pi builds, and only then says it was sent. Before, Esc or Pi's "restore queued messages" key could drop the note while the HUD said it was sent and offered no second Send. A note still queued when a run ends without being stopped now says "dropped before it reached the agent", and the menu offers Send again. A stopped run changes nothing, because an abort or `/compact` can leave the note in Pi's queue, also across `/reload`, and Pi then hands it to the next run. This covers notes the observer forwards and notes you send from the menu. Seeing the note in a request does not show that the provider received it.
