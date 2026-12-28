# binnacle-hud (Pi)

[Binnacle HUD, both hosts side by side](https://mrbinnacle.github.io/skills/hud.html)

The Binnacle HUD for Pi. It is a rewrite for Pi of the Claude Code mod in
[`mods/binnacle-hud/`](../../mods/binnacle-hud/README.md), not a port, and it has three parts:

- **Log.** Thoughts you keep beside the session. The HUD does not deliberately add them to model requests. Pi saves the
  Log in the session file. Forget removes a thought from the Log, but its earlier record stays in
  that file, and exports and copies can hold it too. A copy made from a point after you kept a
  thought and before you used Forget has that thought in its Log again.
- **Memory.** Lines you choose to give the agent. The HUD adds them to the agent's instructions only after you Send,
  and the approval stays through `/compact`. Since v4.4.0, a Send lasts for one window, until its
  session starts again.
- **Observer.** A second model call that reads the new turns at natural pauses. It raises at most
  one note, and only when it can quote the line in the record that supports it.

**Shared storage, not a private vault.** Pi saves the Log, Memory draft and notes in its session file. By default the agent's shell tool has the path to that file. The agent can read saved text into its requests; the observer can then read the resulting tool output. Forget does not erase earlier records.

The HUD's own routing rules are tested end to end. `consent.test.ts` runs Pi's real agent loop, session
store and extension loader, with only the model's replies scripted. It captures the requests that
its scripted model receives. These scripted journeys do not cover an agent reading its session file or Pi's cache warming. In the captured requests they check that the HUD does not insert Log thoughts or unsent drafts; that the approved Memory section reaches agent requests, including after `/compact`, but is not added to observer requests; that the HUD adds no Memory after session start without a new Send; and that note forwarding follows the routing rules below. With the unit tests beside
it, it goes red on each of eleven faults planted in `index.ts` and `observer.ts` (checked
2026-11-26, Pi 1.6.1). Both files changed after that run, including the code for sending Memory and
checking that it arrived, and the run has not been repeated on this release. On 2026-11-29, twelve
faults planted in the code that holds the Memory approval each turned the tests red (Pi 1.7.0). One of the eleven faults found
that a text search for the Memory line would pass after `/compact` even with Memory removed. Pi
keeps the old system message and adds a patch that sets the section to null, so the test folds
those patches the way a provider reads them.

[Inspect the Memory and heads-up transitions](transitions/README.md).

## Use

| You do | What happens |
| --- | --- |
| `alt+h` or `/hud` | Shows the panel and opens one menu: each open heads-up, then keep a thought, add, send or remove a Memory line, forget a thought, hide the panel. |
| `/log <text>`, `/log` | Keeps a thought in the Log; with no text, asks for it. |
| `/hud add <line>`, `/hud send` | Adds a Memory line; sends Memory after you confirm the lines. Sending an empty Memory withdraws it. See "Memory since v4.4.0" below. |
| **Review Log and draft Memory** in the menu (since v4.4.0) | Select any retained thought and edit a copy. Saving adds it to the draft. The original stays in the Log. |
| **Withdraw approved Memory** or `/hud withdraw` (since v4.4.0) | Shows the approved lines, or only their number in a short window, and asks you to confirm. Your draft stays. See "Memory since v4.4.0" below. |
| `/hud observer off\|panel\|forward` | Sets the observer for every session. `off` makes no call. In `panel`, the default, the HUD does not automatically forward notes to the agent. `forward` can do so. The HUD omits saved note headlines from observer input and still checks exact repeats locally. A reworded repeat can still be raised, including in forward mode after the first note was dismissed. The note status "Not forwarded by the HUD; saved in the session" describes HUD routing, not access to saved text. Stored in `binnacle-hud.json` in Pi's agent directory; another Pi that is already open follows it before its next observer call or forward. If that file is there but cannot be read, or holds a value this version does not know, the observer stays off and Pi says so. The same holds when `PI_CODING_AGENT_DIR` is a path relative to the folder you work in: a project could then supply this setting, so set the variable to a full path. After you leave `forward`, a note that was still waiting does not go to the agent with your next message. |
| `/hud close` | Closes the panel. |

**Memory since v4.4.0.** Memory is a draft until you Send it. When you confirm the
lines shown, the HUD adds them to each agent request that Pi builds in this window, for the session
that is loaded. Editing the draft does not change the approved lines. Withdraw stops the HUD adding
them in this window, and your draft stays. A Send or a Withdraw applies from the next request that
Pi builds, even during a run. A request already being sent does not change.

**The approval is held only in this window, and no file holds it.** It ends each time the session
starts again: after `/reload`, a new session, `/resume`, `/fork`, `/clone` or `/import`, and when
you close Pi and open the session again. Your saved draft comes back. The approval does not, so
the HUD adds no Memory to new requests until you Send again. The HUD shows no notice when this happens. The
line above the editor says "Memory not sent". `/tree` and `/compact` keep this window's Send, and
they keep its Withdraw. A Send or a Withdraw saves nothing, so a failed or half-written save cannot
change either one.

**Cache refreshes.** To keep its cache warm, Pi can resend its last agent request. After a Withdraw, a new Send or a reload, that copy can still hold the lines you approved before. While the v4.4.0 HUD is loaded, it asks Pi to stop automatic cache refreshes. This does not change ordinary request caching or global settings. Another extension can override the decision, and a refresh already in flight cannot be recalled. This can increase the cost or latency of a later request. On Pi 1.6.1 and 1.7.0, Pi sent no refresh after a Send, a Withdraw, a new Send with a different line, or a reload. Without the stop, Pi sent two in each case, each with the line approved first. When an extension that loaded after the HUD chose to warm, Pi still sent them. These checks used Pi's own warming timer, a scripted provider, a shortened cache lifetime and a raised price. They called the session's `reload()` directly. They do not show how often Pi refreshes or what the stop costs. No real provider was used.

**Each window has its own approval.** If the same session is open in two Pi windows, a Send in one
adds nothing in the other, and a Withdraw in one does not stop the other. Withdraw in each window
where you sent.

The panel and the line above the editor use the same status, and it describes this window only.
"Approved" means that you confirmed the lines here. "Added to a request" means that the HUD saw the
lines in a request body that Pi built, at that time. It does not mean that a provider received them,
or that a later request has them. "No request with these lines is recorded yet" does not mean that
no request had them.

The HUD does not save its Memory section in the prompt that Pi records. It adds the lines to each
request as Pi builds it, and it first removes every copy of the section that the session already
holds. Your draft and your Log stay in the session file, so the text of a line you sent can still be
there as a draft.

These limits remain:

- An extension that runs later can still change the request. Earlier chat messages that repeat a
  line stay as they are, and requests already sent are not recalled.
- If another extension replaces the system prompt, the HUD may find no place for the lines. It then
  adds none, and the status keeps saying that no request with them is recorded.

**Memory in v4.3.5.** The last Send on the session's current branch applies when a run starts. A
message steered or queued into a run already under way can still carry the old lines. Going back
with `/tree`, or copying an earlier path, can bring back replaced or withdrawn lines, or leave out
later ones, without asking. On models that accept system messages mid-conversation, replaced
or withdrawn lines can stay in later requests, even after the HUD says Memory is withdrawn. If you
run `/compact` before your next message, the old lines can stay after it too. If the same session is
open in two Pi windows, a Send or withdrawal in one does not change the other, and reopening the
session can bring back the old lines.

**Sessions from v4.3.5 or earlier, and removing the HUD.** Earlier versions saved approvals and the
Memory section itself in the session file. This version reads no saved approval, and while it is
loaded it removes the saved section from each request. It does not change the file. If you open
such a session with the HUD disabled or uninstalled, or with v4.3.5 or earlier, Pi can send the old
lines again without asking. In a test on Pi 1.7.0 with the HUD removed, three of six request bodies
had them: the three built for models that accept system messages mid-conversation. Before you
disable, uninstall or downgrade the HUD, start a new session for any work that must not get those
lines. Do not resume, copy or import the old session for that work. A session that only ever ran
this version had none of the lines in its requests after the HUD was removed. The HUD does not
rewrite or erase old session files, exports or copies.

In v4.3.5 the panel can cover the HUD's own dialogs. At 80 columns by 24 rows it covered the
question in the Send dialog, and it can cover the lines you are about to approve. Run `/hud close`
before `/hud send`. In v4.3.5, each needs a second Enter, because the first accepts the completion.
Since v4.4.0 the panel hides while a HUD dialog is open, and one Enter is enough.

Pi's dialog does not scroll, and Enter still chooses Yes when Yes is off the screen. In v4.3.5, a long
Memory list can be approved without all of it being shown, so use a window tall enough to show every
line and both choices.

Since v4.4.0, Send and Withdraw ask in an overlay as wide as the window, drawn on top of the chat.
Output from a pending `!` command, or a list of queued messages, cannot push the choices off the
screen. If the window is too short for the whole question, Send says so and offers only Close, and
the draft stays. Withdraw still asks, and gives the number of approved lines instead of listing
them. The HUD checks the window each time it draws the question. If the size changes, a key does
nothing until the right version of the question is drawn. If Pi's dialog does not load, Send is
refused, and Withdraw asks the short question in the place Pi uses for other dialogs.

Another extension's overlay, or a short notice from Pi, can still cover the question. The HUD's
menus are not overlays, so a long note, pending output or queued messages can still hide their
choices, and Enter still makes a choice you cannot see. In v4.3.5, the first choice for an unsent
note is "Send to the agent now". Since v4.4.0 it is "Copy to the clipboard", so Enter alone does not
send the note. If you cannot read a question or a menu in full, press Esc.

The panel only displays. It never takes the keyboard, so the prompt is the one place you type,
and every line wraps inside the panel. Pick a heads-up in the menu to read it: the line, why it
matters, the call it needs from you, the details and the quoted evidence. Then:

- **Send to the agent now.** Queues the note for a running agent's next model call, or starts a turn
  on an idle one. Sending marks the note `u`, worth receiving. v4.3.5 says it was sent as soon as Pi
  has it. Since v4.4.0, the note says "delivery unconfirmed"
  and stays listed until a model replies to a request that holds it. Then it says "you sent it" and
  leaves the list. Once Pi has the note, there is no second Send, even if Esc drops it. If the HUD
  cannot save the new status, it gives Pi nothing and says so. If Pi refuses the note as the HUD
  hands it over, the HUD restores the old status. If it cannot save that, or if sending fails later,
  the note stays unconfirmed unless a later reply confirms it. The HUD gives no notice of a later
  failure. Use Copy to paste the note yourself, or Dismiss to remove it. Dismiss replaces its `u` mark with `x`.
- **Copy to the clipboard.** The note's text alone; a terminal's mouse selection copies whole
  screen rows, the session behind the panel included.
- **Useful, I knew this, Wrong, Dismiss.** The marks `u`, `k`, `w`, `x` below; each closes the
  note. A note marked Useful while its delivery is unconfirmed stays listed until it
  counts as sent or you choose another mark.

The line above the editor shows the newest open note until you have sent two more prompts.

## When a note reaches the agent

The observer runs on the session's model, at first after every 6 agent turns, or when the agent
hands back with at least 3 turns unread. It runs one look at a time, and never starts an agent
turn on its own; only your Send does.

Since v4.3.5, the HUD excludes `!!` command entries and their output when serializing observer turns (tested with scripted replies
on Pi 1.6.1 and 1.7.0, not in live Pi). **v4.3.0 to v4.3.4 can send them.** The leak was reproduced
with scripted replies on v4.3.3 and v4.3.4; in v4.3.0 to v4.3.2 it was found only by reading the
code.

**Update the HUD first.** Before you use `!!` for something private, install v4.3.5 or later
everywhere you installed the HUD, then quit and reopen every Pi window. If a project has its own
copy, Pi normally uses that copy there, so updating only your user copy can leave the old version
running. This advice on restarting and project copies comes from reading the code and has not been
run. **If you cannot update every copy, do not use `!!` for something private.** Turning the
observer off in an old version is not a tested protection:

- v4.3.0 to v4.3.3 can fail to save the setting, and reopening Pi can then turn the observer back on.
- On v4.3.3, turning it off does not cancel a review that is already open, and that review can still
  send later `!!` output.
- If you turn it back on before you update, in that session or after resuming it, the observer can
  still send that output. This was run with scripted replies on v4.3.4, and not on v4.3.0 to v4.3.3.

**Updating does not clean old notes.** A note that v4.3.0 to v4.3.4 saved can repeat private `!!`
text. No update removes, hides or marks such a note, v4.4.0 included, and the HUD cannot tell which
notes have that text. Its text can still go to a model:

- **In earlier HUD versions, during observer reviews.** Those versions sent saved note headlines
  automatically, including dismissed notes. v4.4.0 omits that separate list; an old headline may
  still be present in a session turn or summary, or in text the agent reads from a file.
- **In `forward` mode, to the agent, automatically.** A note that waits for your next message goes to the agent
  with that message, and nothing asks you first. This includes a session you resume or copy.
- **In any mode, to the agent, if you choose Send** for a note that the agent has not been given.
- **In any mode, if the note was already given to Pi.** It can be in the session's messages. Later
  agent requests and summaries for `/compact`, `/tree` and `/bug` can repeat it, and a reply or summary
  can repeat it to the observer. Earlier versions can also replay requests through cache warming.
- **From the session file.** The agent can read saved notes and other HUD text into its requests,
  and the observer can read the resulting tool output. Scripted checks on Pi 1.7.0 showed the file
  route and the `/tree` and `/bug` summaries. The summary checks called Pi's session methods
  directly. No real provider was used.

If you used `!!` for something private with one of those versions, do not continue that session or a
copy of it, and do not send its notes. Turning the observer off, marking a note Wrong, Forget and a
new session do not remove saved text or recall what was already sent. None of them is a tested
protection.

These checks used made-up notes, not old private ones. Before the headline-list change, simulated Pi observer requests held the
headlines of unread, Useful, I knew this, dismissed and waiting notes, and not the one marked Wrong.
In live Pi 1.7.0, with a local server in place of the model, an observer request held the headline of
a new sample note. In a simulated Pi, on unreleased code before v4.4.0, the HUD gave Pi a waiting
note and one sent from the menu. No agent request was made in that check, so it does not show that a
model read them. No check used a real provider.

Pi can hide an earlier entry from the agent, or replace its content, with a `context_edit` entry.
Extensions and Pi's own recovery do this. Since v4.4.0, the observer reads the turns and
your request as the latest edit on the branch leaves them. v4.3.0 to v4.3.5 ignore these edits, so
the observer can read the original. An edit does not undo what was already sent. A review that has
started, a note that has been written and a compaction summary can still repeat the old text.

**An edit made as a turn ends can be too late.** Pi saves an edit that an extension returns from
`turn_end` only after every `turn_end` handler has run. The HUD can start a review in its own
handler, so that review can read the original, such as tool output that the agent's next request
never has. A recheck from an earlier review can also read it before the edit is saved. Edits from
`agent_before_settle` and from Pi's own recovery come later still. Only the case where a review
starts was run, on Pi 1.6.1 and 1.7.0, with Pi's order copied by hand and not in live Pi. The other
cases come from Pi 1.7.0's code and this HUD's. An edit alone does not start a review or a recheck.

**Do not rely on `context_edit` to keep text from the observer.** It is not a verified privacy
control. The HUD has no tested way to keep text that an extension hides or replaces with
`context_edit` from the observer. v4.3.0 to v4.3.5 ignore an edit even after Pi saves it. If the observer runs in a session that
holds the original, including a resumed or copied one, it can send the original. This is also true
when the observer was off while the text arrived. v4.4.0 follows a saved edit only while it is
on the current branch. After `/tree` goes back to before the edit, or in a copy made from before
it, the agent and the observer can both read the original. The cases with the observer off and
with a resumed or copied session come from reading the code and have not been run.

An extension that changes a request without a `context_edit` does not change what the observer reads.
The fix was tested with Pi's real session code, a scripted observer and a faked extension surface,
not in live Pi. The problem was run the same way on unreleased code that reads entries as v4.3.5
does. No release was run, and the v4.3.0 to v4.3.4 result comes from reading the code.

In `forward` mode a note goes to the agent unless the observer judged the agent already knows it:

- **Agent busy:** the note is queued for the run's next model call. It says "steered into the run"
  once a model replies to a request that holds it. A note that arrives while the run's last model
  call is still open makes Pi run one more model call to read it, so that run costs one extra
  request (`consent.test.ts`, step 7).
- **Agent idle:** the note goes out with your next message, even after `/tree`. It says "sent with
  your message" once a model replies to a request that holds it. A copied session can send it again.

Since v4.4.0, a note given to Pi says "delivery unconfirmed" until two things happen. The HUD sees the note's full
text in a request body that Pi built, and then the model's reply to that request ends normally, at
its length limit or with a tool call. Pi's other endings, such as an error or an abort, leave it
unconfirmed. This also applies to a note you send from the menu. "Sent" does not prove that the
model read the note: an extension that runs after the HUD can still change the body, and one that
runs before it can change how the reply ended. A missing login, a failed request, or an abort at any
point before the reply ends leaves the note unconfirmed. So if you press Esc during a reply, the
note stays unconfirmed even if the model read it. The next full reply to a request that holds the
note confirms it. After `/tree` to before the note, the earlier forwarded message is no longer on the active branch, so later agent requests do not include that message. If you choose a summary, the request that writes it can hold the note, and the saved summary can repeat it. The saved text stays readable in the session file. The note also stays
unconfirmed if a provider does not give Pi the body, or if the note's text or details were changed.
With one model in each of ten provider formats, a test note was found in the body and then
confirmed by a scripted reply: Anthropic Messages, OpenAI Responses, OpenAI Completions, Google, Mistral, Codex,
pi-messages, Azure, Vertex and Bedrock. Other formats were not tried. Before the cache-refresh control, Pi's warming path also built
a body without a reply event, so it confirmed nothing by itself. A warming body without the note could delay confirmation.
Both behaviors were run by forcing a warming request, not with its timer. The current HUD asks Pi to stop refreshes while loaded.

The HUD cannot tell whether Pi dropped the note. Esc or
Pi's "restore queued messages" key can drop it. An RPC abort or `/compact` can leave it in Pi's
queue, also across `/reload`. If a virtual model cannot choose a model, the run can fail after Pi
saved the note, and the next request then holds it. The HUD cannot tell these cases apart, so an
unconfirmed note offers Copy and no Send. After a real Esc, or if the note never goes out, there
is no second Send. Copy is the way out. If Pi still holds the note, pasting the copy can give it to
the agent twice. The panel and the menu list the four newest open notes, so
newer ones can hide an unconfirmed note until you close some.

On 2026-11-30, menu Sends were also checked in live Pi 1.7.0 on Windows at commit `4d5af6d`, with a
local stand-in for the model. They covered a normal Send, Esc during a reply, Esc before a reply,
Esc with the note queued, and a missing key. A script sent the Esc key. The other tests use scripted
replies, not live Pi. `consent.test.ts` runs Pi's real loop on 1.6.1 and 1.7.0. The scripted
provider builds no body, so the tests build an Anthropic one with Pi's code and pass it to Pi's
hook. One test instead goes through Pi's own provider loader to its OpenAI Responses builder, aborts
during the load, and stops before any network use. The tests cover stopped and failed runs for
steered notes and menu Sends. A failed save is simulated by making Pi's save function throw. For a
note that goes out with your next message, they check only the request and the final status.
`index.test.ts` checks its steps on a faked Pi.

A note can repeat text from files, tool output or web pages, including a planted instruction. In
`forward` mode nothing asks you before it reaches the agent. How often an agent follows one has
not been measured.

The record the observer reads starts each turn at the left margin with a label that says who wrote
it. The HUD indents every other line, so text from a file or a tool cannot start a line that looks
like your turn or the agent's. The prompt tells the observer to trust only the labels at the margin.
Whether it always does has not been measured.

Notes and thoughts read back from a session file are cleaned as new ones are, so a session file from
someone else cannot send control codes to your terminal through the HUD.

A note whose
quote is not in what the observer was shown is dropped. Each note records the prompt version that
produced it, so your `u`, `k`, `w` and `x` marks are labels for that version. A look whose reply
the HUD could not read moves no cursor, so the next look reads those turns again; a reply of
`{"note": null}` is a review that found nothing and does move it.

### A note's life, checked

The agent keeps working while the observer answers. On 2026-11-27 a note that a test file still
named a county arrived two seconds after the agent's own edit had removed the name. So before a
note is shown, the HUD sends the turns that came after the observer's read, with the note, in
one more call: does it still hold? Raising a note takes a quote, and so does dropping one. The HUD
drops the note only when the answer says that it no longer holds and quotes the later turns that
the call was shown. The quote needs a part of at least 12 characters that does not only repeat the
note or the note's own evidence. Speaker labels and other marks that the HUD adds do not count. A
dropped note is never shown. It is recorded in the session file as `stale`, with the quote. Any
other answer keeps the note: no quote, a quote that does not match, an unreadable answer or a
failed call. If more turns arrive during that call it reads again, up to 3 times, then shows the
note as last read.

A matching quote shows that the words are in the later turns. It does not show that they settle the
matter, so a note can still be dropped wrongly. A settled note can also still be shown, for example
when the person's whole answer was "leave it", which is too short to check.

[`model/HudNote.tla`](model/HudNote.tla) is the lifecycle as a TLA+ model, checked with TLC and
drawn by pstack's `statechart` skill (0.9.147, 2026-11-27). It covers one problem and one note in
`panel` mode, and checks three rules about that model: no note is shown after the agent already
fixed the problem; the Send step happens at most once; a dropped note was really settled. With
the recheck off (`off.cfg`) TLC breaks the first rule in 3 steps (the observer looks, the agent
fixes it, the reply arrives), which is the county note. With it on (`on.cfg`) all three hold
over 20 states. The model leaves out `forward` mode, the 3-read cap and more than one problem at
a time. It also assumes that the reread judges correctly and quotes what settled the problem, so
its three rules say nothing about a wrong answer or one whose quote does not match. The chart's
"no quote from them matches" line is added by hand and is not in the model. Its Send step counts the choice to send, not a request to the model. So it does not show
that a real note reached the agent, or that a real note cannot be out of date.
`index.test.ts` replays each path on the real code.

```mermaid
stateDiagram-v2
  direction LR
  state "Problem" as r0 {
    s0: Problem open
    s1: Agent fixed it
    [*] --> s0
    s0 --> s1: the agent fixes it
  }
  --
  state "Note" as r1 {
    s2: Watching
    s3: Observer reading
    s4: Note on the panel
    s5: Marked and closed
    s6: Note opened
    s7: Sent to the agent
    s8: Rereading later turns
    s9: Dropped, already fixed
    [*] --> s2
    s2 --> s3: the observer looks [when Problem open]
    s3 --> s4: the reply arrives [when Problem open]
    s3 --> s8: the agent moved on [read the new turns]
    s8 --> s4: it still holds [when Problem open]
    s8 --> s4: no quote from them matches
    s8 --> s9: the new turns fixed it, and a quote from them matches [when Agent fixed it]
    s4 --> s6: you open it
    s4 --> s7: you send it
    s4 --> s5: you mark it
    s6 --> s7: you send it
    s6 --> s5: you mark it
  }
```

To draw it again: `node <statechart skill>/scripts/statechart.ts model/HudNote.tla --config
model/on.cfg --view model/view.mjs --out <new dir>`, and `off.cfg` for the broken path. Then add
the "no quote from them matches" line again.

## What the observer prompt measures

The prompt that ships is `observer-2026-12-28`. It adds to both prompts how to tell who wrote a
turn, and the record indents every line that is not a label. `observer-2026-12-27` changed only the
recheck, which now asks for a quote before it drops a note; its prompt that raises notes is the one
in `observer-2026-11-30`. No model replay has measured either change. `observer-2026-11-30` is `observer-2026-11-28`
without the lists of earlier notes. No model replay has measured that change, including how often
it repeats a note in other words. `observer-2026-11-28` is `observer-2026-11-27` with two more
fields in each note, `stakes` (who it reaches or what it costs, with the facts that bound it)
and `decision` (the call only you can make, or none). Both came from marks on two live notes on
2026-11-27, not from a replay; the numbers below are for `observer-2026-11-27`, and live marks
restart at the new version. On 2026-11-27 `observer-2026-11-27` was replayed on 199 checkpoints
from 32 recorded Claude Code sessions (private data, outside every repository) and each note was
judged in hindsight by the same model against the next 40 turns: is the note true, new to both
the person and the agent, and consequential, each with a quote from the record. Worth it means
all three hold. Result: 20 notes raised, 4 worth it, 0 not true. The earlier prompt
`observer-2026-11-25` raised 44 on the same checkpoints: 10 worth it, 13 not true. Fourteen of
the checkpoints are moments where Claude Code's own side agent had raised a note; the new prompt
raised one at 1 of the 14, the old at 2. That is detection coverage against another observer's
notes, not recall: the incumbent is a comparator, not ground truth, and no one has counted the
consequential errors in sessions where both stayed silent. Re-judging
those 44 notes once more gave the same worth-it verdict on 43, so the judge is stable; the
difference between prompts is real, not judge noise. Sonnet 5.5 and Haiku 5.5 running the new
prompt raised 3 and 13 notes, 1 and 2 worth it, so the observer stays on the session's model.

What that supports: a note the new prompt raises has not been wrong on this record. What it does
not support: that a note is worth an interruption. Four in five were not, and with 10 to 15 notes
per split a prompt change of 10 to 20 points sits inside the noise, so more replays on these
sessions cannot settle it. A replayed note was never delivered, so it counts as consequential
only when the problem went wrong on its own; that undercounts notes that would have prevented
something.

So the default is `panel`: a note costs you a glance, not an agent turn. `forward` becomes the
default when the shipped prompt measures at least 50% worth it and at most 10% not true on
**delivered** notes. Each note records its prompt version, and your marks are the labels: `u`
is "worth receiving", not merely correct; `w` is not true; `k` and `x` are not worth it. The
rates are computed over notes marked `u`, `k`, `w` or `x`; a note only opened (`read`) or never
touched is unclassified. Report the delivered, classified and unclassified counts beside the
rates, because the notes you bother to mark are not a random sample of the notes you receive.
That is the measurement, not another replay.

[`eval/`](eval/) replays the shipped prompt on recorded sessions with
[Inspect AI](https://inspect.aisi.org.uk/) and judges the notes in hindsight:

```sh
bun mechanisms/binnacle-hud/eval/slices.ts <out> <transcript.jsonl>... [--notes forwarded.jsonl]
inspect eval mechanisms/binnacle-hud/eval/observer_task.py -T samples=<out>/samples.jsonl   --model anthropic/<model> --log-dir <out>/logs --log-format json
bun mechanisms/binnacle-hud/eval/report.ts <out>/logs/<log>.json <out>/labels.md
bun mechanisms/binnacle-hud/eval/hindsight.ts build <out>/logs/<log>.json <out>/samples.jsonl <files.txt> <out>/hindsight.jsonl
inspect eval mechanisms/binnacle-hud/eval/observer_task.py -T samples=<out>/hindsight.jsonl --model anthropic/<judge> ...
bun mechanisms/binnacle-hud/eval/hindsight.ts score <judge-log>.json <out>/hindsight.md
```

`slices.ts` builds each sample with the shipped `SYSTEM`, `serialize` and `userMessage`, so the
eval tests the prompt that ships. `report.ts` applies the shipped parser and quote check.
`hindsight.ts` builds the judge samples and scores its verdicts; a judge quote that is not in the
record is refused. Transcripts hold private work: keep `<out>` outside every repository. On Linux and
macOS the tools close `<out>` and each file they write to other accounts, also when it was there
before. A folder that you share, such as `/tmp`, is refused: name one inside it.

## Not checked

The overlay and the menu were driven in a live terminal only on Windows with Pi 1.7.0, inside a
terminal multiplexer, with scripted model replies and made-up text. No real model was used. That run
does not show that the notes are useful. `panel.test.ts` renders the panel with a stand-in kit and
`index.test.ts` answers the menu with scripted picks. The recheck prompt
was not measured on recorded sessions; one county note is its only evidence. How often a model
returns a quote that matches has not been measured either, so settled notes may be shown more often.
`bun test mechanisms` passed on Linux in a Debian container (`oven/bun:1`, bun 1.4.5, 2026-11-27): 350 pass, 0 fail; the consent test skips there because Pi's dist is not installed. Nothing ran on macOS.
