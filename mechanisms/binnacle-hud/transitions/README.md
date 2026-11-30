# HUD information paths

Keeping a thought appends a Log record. Sending Memory replaces a session instruction snapshot. A heads-up originates in session monitoring and has its own delivery history. The diagrams describe HUD’s evidence at each boundary.

![Memory approval and host-specific application](memory.svg)

| Transition | Effect |
| --- | --- |
| Edit during confirmation | Both hosts retain the previewed lines for this Send. Later edits stay in the draft. Pi discards an open decision when its session or tree changes. In v4.3.5, the last Send on the new branch then applies, which may not be the prior instructions the diagram shows. |
| Confirm | The snapshot becomes eligible for instructions. Claude saves it and invalidates its prompt-section cache. In v4.3.5, Pi supplies its section at agent start. Not in v4.3.5: Pi saves nothing. The window holds the approval in memory for the loaded session and adds the lines to each request that Pi builds. `/tree` and `/compact` keep it. |
| Confirm an empty draft | In v4.3.5, Pi withdraws the section when the next run starts, and going back with `/tree` can restore it. Claude’s pane offers Send for a nonempty draft. |
| Withdraw approved Memory (not in v4.3.5) | Both hosts confirm the approved snapshot before removing it from future instructions, preserving the draft. On Pi, `/hud send` with an empty draft does the same. |
| A Pi session starts again (not in v4.3.5) | The approval ends after `/reload`, a new session, `/resume`, `/fork`, `/clone`, `/import` and a reopened file. The draft comes back from the file. Memory stays out of requests until a new Send. Approvals and sections that an earlier version saved give no permission. |
| The same session in two Pi windows (not in v4.3.5) | Each window holds its own approval. A Send in one adds nothing in the other, and a Withdraw in one does not stop the other. |
| Application receipt in v4.3.5 | Claude records the snapshot while composing its memory section. Pi reads system section patches in order and records a receipt when the final value of its section equals the approved text. On Pi 1.6.1 and 1.7.0, Pi wraps that section in tags that the check leaves out, so no receipt is recorded for a Send. Neither hook observes a provider acknowledgment. |
| Application receipt after v4.3.5 | On Pi, the HUD removes every saved copy of its section from each agent request, then adds the approved lines to the leading system message. It records a receipt, in this window only, when the request body that Pi built for the provider call holds the approved text. It records none for a withdrawal. Claude also records a withdrawal when it composes its memory section without the lines. The Claude Code status relies on these records only if the HUD saw the session start, because a resumed session can keep its old section. Neither hook observes a provider acknowledgment. |
| Capture fails | Claude tries to preserve a failed keep in the pane. If that save also fails, the phone command reports both failures without echoing the thought. |

[Memory diagram source](memory.dot) · [Pi implementation](../index.ts) · [Claude implementation](../../../mods/binnacle-hud/hooks/register.tsx)

![Claude Code heads-up routing and retry states](heads-ups.svg)

A duplicate offer with a turn ID already in the bounded note list is ignored. If the host stops between submission and the receipt write, **delivery unconfirmed** can persist. Automatically replaying that submission could start a second turn. When a queued user message succeeds, HUD records only the waiting notes it attached.

Pi has a separate observer. A valid empty review advances its cursor. A malformed initial reply leaves the cursor in place. A grounded candidate can undergo up to three rechecks against later turns. A tree change, session shutdown or successful mode change retires an outstanding review. Panel mode keeps an automatically surfaced note with the operator. Explicitly sending a note from the menu can start a turn. In forward mode, an idle agent receives an eligible note with the next user message. For a busy agent, the note is queued for its next model call. A note given to Pi says **delivery unconfirmed** until the HUD sees its full text in a request body Pi built. Only then does the HUD record it as sent. That does not mean a provider received it. An unconfirmed note offers Copy and no Send, because the HUD cannot tell whether Pi dropped it or still holds it. Esc can drop it. An abort, `/compact`, a missing login or a failed model route can leave it for a later request. After a real Esc, Copy is the way out. A menu Send also marks the note useful, and it stays open until a request body holds it or the person chooses another closing mark. The panel lists the four newest open notes. A refused synchronous steer leaves the note waiting for the next message.

[Pi observer routing source](observer.dot), drawn with dark and light schemes on the [HUD page](https://mrbinnacle.github.io/skills/hud.html#plate-observer) alongside both figures above · [Claude diagram source](heads-ups.dot) · [Pi observer chart, model and bounds](../README.md#a-notes-life-checked) · [Pi request-capture integration test](../consent.test.ts) · [Claude routing tests](../../../mods/binnacle-hud/tests/headsups.test.tsx)
