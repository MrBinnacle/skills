---
"mrbinnacle-skills": minor
---

pr: #792

The collection now admits skills on what they help a person accomplish, not only on a mistake they prevent. `ADMISSION.md` states the question, and ADR 0010 records the change. A card that rests on no failure counts zero occasions, says what it contributes and where that was seen, and runs only when you call it.

New plugin, `binnacle-discovery`, with two cards. `what-else` looks for what the current framing misses. `reconsider` checks whether the reasons behind a decision still hold.

New card, `binnacle-advantage`: after your coding agent or a library ships something new, it shows which changes touch your own code, helps you put the best one to work, and starts next time where you stopped. For Claude Code it also reads the documentation and the maker's announcements, shows what the release notes leave out, what was reworded since you last looked and what changes on a coming date, and says what it did not check.

The card plugins and `binnacle-hud` now carry an icon, which plugin directories show beside the name.
