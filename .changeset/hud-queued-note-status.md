---
"mrbinnacle-skills": patch
---

Binnacle HUD on Pi: a heads-up given to Pi now says "delivery unconfirmed" until the HUD sees it in a request Pi built. Only then does it say it was sent. This covers notes steered into a run, notes that go with your next message, and notes you send from the menu. Before, the HUD said a note was sent as soon as Pi was given it, so Esc or a failed run could leave a note that said sent but was in no request. An unconfirmed note offers Copy and no Send, because Pi may still hold it, and a second Send could put it in a request twice. After a real Esc, or if the note never goes out, there is no second Send. Copy is the way out. A note you send keeps its useful mark and stays listed until a request holds it or you choose another closing mark, such as Dismiss. "Sent" means the HUD saw the note in a request Pi built. It does not mean a provider received it.
