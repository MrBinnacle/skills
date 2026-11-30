---
"mrbinnacle-skills": patch
---

tips-anywhere: the replies to `/tips` and `/tips why` are now marked display-only. Claude Code's docs say that version 2.1.326 and later keep such a reply from Claude. An older version ignores the mark, so Claude can read both replies. In local test runs on 2.1.332, neither reply was in the next request, including after the session was resumed. Before this change, both were (#756). Both mod READMEs now say what those runs found about the mods' questions, and what was not tested.
