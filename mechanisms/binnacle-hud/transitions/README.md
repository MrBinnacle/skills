# HUD information paths

Keeping a thought appends a Log record. Sending Memory replaces a session instruction snapshot. A heads-up originates in session monitoring and has its own delivery history. The diagrams describe HUD’s evidence at each boundary.

![Memory approval and host-specific application](memory.svg)

| Transition | Effect |
| --- | --- |
| Edit during confirmation | Both hosts retain the previewed lines for this Send. Later edits stay in the draft. Pi discards an open decision when its session or tree changes. In v4.3.5, the last Send on the new branch then applies, which may not be the prior instructions the diagram shows. |
| Confirm and persist | The snapshot becomes eligible for instructions. Claude invalidates its prompt-section cache. Pi supplies its section at agent start. Not in v4.3.5: on Pi, the latest Send or withdrawal in the loaded session applies on every branch. The draft and the receipt belong to their branch, so the HUD waits for a new receipt when the branch it moves to has none for that decision. A copied session has only the decisions on the path it copies. |
| Confirm an empty draft | In v4.3.5, Pi withdraws the section when the next run starts, and going back with `/tree` can restore it. Claude’s pane offers Send for a nonempty draft. |
| Withdraw approved Memory (not in v4.3.5) | Both hosts confirm the approved snapshot before removing it from future instructions, preserving the draft. On Pi, `/hud send` with an empty draft does the same. |
| Approve before Pi creates the session file (not in v4.3.5) | The decision applies in this window, and the status says that it is not saved to a file. Pi writes it with the first message. |
| The latest decision cannot be confirmed (not in v4.3.5) | On Pi, Memory is left out of requests and the HUD saves no receipt. This happens when the session file cannot be read, when its latest decision is older than one in this window, or when a damaged record after the last readable decision could hold a newer one. Reading a decision that is new enough, with no such damage after it, ends this. If a Send or withdrawal still cannot be confirmed after it is saved, the HUD saves it a second time, on its own line. |
| Reopen a session with approved lines and no user or agent message (not in v4.3.5) | Pi's first save may have stopped before a withdrawal, so the HUD saves one. Until it reads that withdrawal or a newer decision from the file, Memory is left out. The HUD tries again before each run and each request. |
| Application receipt in v4.3.5 | Claude records the snapshot while composing its memory section. Pi reads system section patches in order and records a receipt when the final value of its section equals the approved text. On Pi 1.6.1 and 1.7.0, Pi wraps that section in tags that the check leaves out, so no receipt is recorded for a Send. Neither hook observes a provider acknowledgment. |
| Application receipt after v4.3.5 | On Pi, the HUD removes old copies of its section from each agent request. If the newest section change still holds text, the HUD keeps that copy with the approved text. It keeps none after a withdrawal. It records a receipt when the messages it returns hold the approved text, or, after a withdrawal, no copy. If Pi reports an error when the HUD saves that receipt, the messages are still returned and the decision stays pending. Claude also records a withdrawal when it composes its memory section without the lines. The Claude Code status relies on these records only if the HUD saw the session start, because a resumed session can keep its old section. Neither hook observes a provider acknowledgment. |
| Capture fails | Claude tries to preserve a failed keep in the pane. If that save also fails, the phone command reports both failures without echoing the thought. |

[Memory diagram source](memory.dot) · [Pi implementation](../index.ts) · [Claude implementation](../../../mods/binnacle-hud/hooks/register.tsx)

![Claude Code heads-up routing and retry states](heads-ups.svg)

A duplicate offer with a turn ID already in the bounded note list is ignored. If the host stops between submission and the receipt write, **delivery unconfirmed** can persist. Automatically replaying that submission could start a second turn. When a queued user message succeeds, HUD records only the waiting notes it attached.

Pi has a separate observer. A valid empty review advances its cursor. A malformed initial reply leaves the cursor in place. A grounded candidate can undergo up to three rechecks against later turns. A tree change, session shutdown or successful mode change retires an outstanding review. Panel mode keeps an automatically surfaced note with the operator. Explicitly sending a note from the menu can start a turn. In forward mode, an idle agent receives an eligible note with the next user message. For a busy agent, the note is queued for its next model call. Pressing Esc or Pi's "restore queued messages" key before that call can drop it, and the HUD still records it as sent. A refused synchronous steer leaves the note waiting for the next message.

[Pi observer routing source](observer.dot), drawn with dark and light schemes on the [HUD page](https://mrbinnacle.github.io/skills/hud.html#plate-observer) alongside both figures above · [Claude diagram source](heads-ups.dot) · [Pi observer chart, model and bounds](../README.md#a-notes-life-checked) · [Pi request-capture integration test](../consent.test.ts) · [Claude routing tests](../../../mods/binnacle-hud/tests/headsups.test.tsx)
