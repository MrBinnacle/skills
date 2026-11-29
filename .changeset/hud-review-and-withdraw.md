---
"mrbinnacle-skills": minor
---

Edit a copy of any kept Log thought into Memory on Pi and Claude Code. Inspect the approved snapshot alongside changed drafts and withdraw it without discarding your edits. In a resumed Claude Code session, the HUD cannot list or withdraw Memory approved before the resume. It saves new decisions, but cannot confirm that they reach Claude.

A refused withdrawal on Claude Code now says "Not withdrawn." with the reason. On Pi, each agent request now keeps at most one copy of the Memory section, with the approved text. After a withdrawal, the next request that Pi builds leaves that section out, even during a run, and the withdrawal shows as pending until then. A request already being sent, and earlier messages that repeat a line, do not change. If Pi reports an error when the HUD saves its record of a request, that request still follows your latest decision. Before, models that accept system messages mid-conversation could still get replaced or withdrawn lines. Pi's status also reaches "Memory in instructions" now. Before, it stayed at "Memory sent". Moving with `/tree` now keeps your latest Send or withdrawal. Before, it could bring back replaced or withdrawn lines, or drop approved ones, without asking. A copied session has only the decisions on the path it copies, so it can still bring old lines back.
