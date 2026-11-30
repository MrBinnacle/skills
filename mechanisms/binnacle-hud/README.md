# binnacle-hud (Pi)

[Binnacle HUD, both hosts side by side](https://mrbinnacle.github.io/skills/hud.html)

The Binnacle HUD for Pi. It is a rewrite for Pi of the Claude Code mod in
[`mods/binnacle-hud/`](../../mods/binnacle-hud/README.md), not a port, and it has three parts:

- **Log.** Thoughts you keep beside the session. They never reach a model request.
- **Memory.** Lines you choose to give the agent. They go into its system prompt only after you
  send them, and they stay there through `/compact`.
- **Observer.** A second model call that reads the new turns at natural pauses. It raises at most
  one note, and only when it can quote the line in the record that supports it.

The consent rules are tested end to end. `consent.test.ts` runs Pi's real agent loop, session
store and extension loader, with only the model's replies scripted. It captures every request the
model receives. It checks that the Log and an unsent Memory draft never reach any request; that sent
Memory reaches the agent, also after `/compact`, and never the observer; and that a note reaches
the agent only under the rule below, and not after you leave `forward`. With the unit tests beside
it, it goes red on each of eleven faults planted in `index.ts` and `observer.ts` (checked
2026-11-26, Pi 1.6.1). Both files changed after that run, including the code for sending Memory and
checking that it arrived, and the run has not been repeated on this release. One of the faults found
that a text search for the Memory line would pass after `/compact` even with Memory removed. Pi
keeps the old system message and adds a patch that sets the section to null, so the test folds
those patches the way a provider reads them.

[Inspect the Memory and heads-up transitions](transitions/README.md).

## Use

| You do | What happens |
| --- | --- |
| `alt+h` or `/hud` | Shows the panel and opens one menu: each open heads-up, then keep a thought, add, send or remove a Memory line, forget a thought, hide the panel. |
| `/log <text>`, `/log` | Keeps a thought in the Log; with no text, asks for it. |
| `/hud add <line>`, `/hud send` | Adds a Memory line; sends Memory after you confirm the lines. Sending an empty Memory withdraws it. **In v4.3.5**, the last Send on the session's current branch applies when a run starts. A message steered or queued into a run already under way can still carry the old lines. Going back with `/tree`, or copying an earlier path, can bring back replaced or withdrawn lines, or leave out later ones, without asking. |
| **Review Log and draft Memory** in the menu (not in v4.3.5) | Select any retained thought and edit a copy. Saving adds it to the draft. The original stays in the Log. |
| **Withdraw approved Memory** or `/hud withdraw` (not in v4.3.5) | Shows the approved lines, or only their number in a short window, and asks you to confirm. Your draft stays. See "Memory after v4.3.5" below. |
| `/hud observer off\|panel\|forward` | Sets the observer for every session. `off` makes no call. `panel`, the default, keeps notes with you. `forward` also gives a note to the agent. Stored in `binnacle-hud.json` in Pi's agent directory; another running Pi reads it when its next session starts. Leaving `forward` keeps any note still waiting for your next message with you. |
| `/hud close` | Closes the panel. |

**Withdrawing Memory in v4.3.5 has limits.** On models that accept system messages mid-conversation, replaced
or withdrawn lines can stay in later requests, even after the HUD says Memory is withdrawn. If you
run `/compact` before your next message, the old lines can stay after it too. If the same session is
open in two Pi windows, a Send or withdrawal in one does not change the other, and reopening the
session can bring back the old lines.

**Memory after v4.3.5** (not in v4.3.5). The HUD keeps at most one copy of its Memory section in
each agent request, with the approved text. After a withdrawal, the next request that Pi builds
leaves that section out, even during a run. If the run started without Memory, a Send waits for the
next run. In that case, messages that you queue during the run are part of it, so they go out
without the new lines. To include the lines, wait for the run to end before you send your message.

The panel and the line above the editor use the same status. "Approved" means that you confirmed the
lines. "Added to a request" means that the HUD put them in a request it prepared at that time. It
does not mean that a provider received them, or that a later request has them. "Recorded here" means
a record that this window has loaded on this branch. If none is recorded here, a request can still
have been prepared on another branch or in another window, or its record may not have been saved.
"Saved to the session file" means that the HUD read your decision back from the file. It does not
mean that the decision survives a crash, or another window saving at the same moment. Pi creates the
file with the first message, so until then the status says "Not saved to a file."

These limits remain:

- An extension that runs later can still change the request, and earlier chat messages that repeat
  a line stay as they are.
- In a loaded session, your latest Send or withdrawal still applies after `/tree`. The draft changes
  with the branch.
- If the same session is open in two Pi windows, a Send or withdrawal saved in one also applies in
  the other. Each window checks the session file before each agent request, Send and Withdraw. Until
  then, its panel and the line above the editor can show the older decision. A request already being
  sent does not change. If a decision is saved while the other window is asking you to confirm, your
  answer there replaces it. The draft and the Log are not shared, so use one window for each session.
- If the HUD cannot confirm your latest decision in the session file, it leaves Memory out of
  requests and tells you. This happens when the file cannot be read, when its latest decision is
  older than one this window has or tried to save, or when a damaged record after the last
  readable decision could hold a newer one. A record that another window is still saving can look damaged for a moment. If
  two windows' times are out of order, a newer decision can look older. A stopped save can leave
  part of a record, and Pi adds the next record to the same line. If Memory is still left out, run
  `/hud withdraw`, or `/hud send` to approve new lines. You can withdraw even if this window has no
  approved lines, and the lines it shows can be older than the latest decision. After a Send or
  withdrawal, if the latest decision still cannot be confirmed, the HUD saves yours a second time,
  on its own line. If another window saves a decision between the two, yours can replace it. If
  yours still cannot be confirmed, the HUD says so. An older decision may be used after you run
  `/reload`, if you reopen, copy or switch sessions, or in another window.
- Pi's first save can stop after a Send and before a later withdrawal. Pi then refuses new messages
  in that window. When you reopen a session that has approved lines and no message from you or the
  agent, the HUD withdraws them and tells you. Your saved draft stays, and you can send it again.
  The HUD cannot tell whether a withdrawal is really missing, so it can also withdraw lines you
  still want. This can happen with an empty file that you open with `--session`, also when you run
  `/reload` there before your first message. If the withdrawal cannot be saved, the HUD leaves
  Memory out and tries again before each run and each request. **It remembers to do this only until
  you run `/reload`, close the session or switch to another one.**
- **Old lines can come back without asking** when a session has a message from you or the agent, but
  the saved decisions that the HUD reads leave out a later withdrawal or replacement. For example,
  every try to save the withdrawal above can fail while Pi saves a message. `/reload`, reopening or
  copying the session then brings the lines back. So can reopening it first without this HUD and
  sending a message. Some copies also leave out a later decision, as described below. If it matters
  that lines stay out, check the status after `/reload`, reopening, copying or importing a session.
  If Memory is approved, run `/hud withdraw` before your next message.
- If Pi reports an error when you send or withdraw, the HUD reads the session again. If it cannot
  find your decision or a newer one, it gives the reason and leaves all Memory out of this window's
  requests. This also leaves out lines from before a Send that failed. It remembers this **only
  until you run `/reload`, close the session or switch to another one**. After that, or in a copy or
  another window, lines you tried to withdraw can be in requests again. Nothing may mark the failed
  save as a decision, so the HUD may not warn you. Try again until you see "Saved to the session
  file". If this continues, start a new session.
- If Pi reports an error when the HUD records that a request had your latest decision, that request
  still follows the decision. The status does not count that request, and the HUD tries again on the
  next one.
- A copied session has only the decisions on the path it copies. This includes `/clone`, `/fork`,
  and `/export` to a JSONL file followed by `/import`. If a `/clone` or `/fork` copy has approved
  lines and no message from you or the agent, the HUD withdraws them and tells you, even if you
  still want them. Your draft on that path stays. This also happens if you `/fork` at the first
  message of a session where you sent Memory before it, or copy a session that Pi does not save
  (`--no-session`) before its first message. If a copy or an import has a message, and its path
  leaves out a later withdrawal or replacement, the old lines can come back without asking. If
  copying a session stops partway, the copy can have a message and an old Send but not the later
  withdrawal. The HUD cannot detect that. This limit comes from reading Pi's code and was not run.

In v4.3.5 the panel can cover the HUD's own dialogs. At 80 columns by 24 rows it covered the
question in the Send dialog, and it can cover the lines you are about to approve. Run `/hud close`
before `/hud send`. In v4.3.5, each needs a second Enter, because the first accepts the completion.
After v4.3.5 the panel hides while a HUD dialog is open, and one Enter is enough.

Pi's dialog does not scroll, and Enter still chooses Yes when Yes is off the screen. In v4.3.5, a long
Memory list can be approved without all of it being shown, so use a window tall enough to show every
line and both choices.

After v4.3.5, Send and Withdraw ask in an overlay as wide as the window, drawn on top of the chat.
Output from a pending `!` command, or a list of queued messages, cannot push the choices off the
screen. If the window is too short for the whole question, Send says so and offers only Close, and
the draft stays. Withdraw still asks, and gives the number of approved lines instead of listing
them. The HUD checks the window each time it draws the question. If the size changes, a key does
nothing until the right version of the question is drawn. If Pi's dialog does not load, Send is
refused, and Withdraw asks the short question in the place Pi uses for other dialogs.

Another extension's overlay, or a short notice from Pi, can still cover the question. The HUD's
menus are not overlays, so a long note, pending output or queued messages can still hide their
choices, and Enter still makes a choice you cannot see. In v4.3.5, the first choice for an unsent
note is "Send to the agent now". After v4.3.5 it is "Copy to the clipboard", so Enter alone does not
send the note. If you cannot read a question or a menu in full, press Esc.

The panel only displays. It never takes the keyboard, so the prompt is the one place you type,
and every line wraps inside the panel. Pick a heads-up in the menu to read it: the line, why it
matters, the call it needs from you, the details and the quoted evidence. Then:

- **Send to the agent now.** Queues the note for a running agent's next model call, or starts a
  turn on an idle one. Sending marks the note `u`, worth receiving. A sent note offers no second send.
- **Copy to the clipboard.** The note's text alone; a terminal's mouse selection copies whole
  screen rows, the session behind the panel included.
- **Useful, I knew this, Wrong, Dismiss.** The marks `u`, `k`, `w`, `x` below; each closes the
  note.

The line above the editor shows the newest open note until you have sent two more prompts.

## When a note reaches the agent

The observer runs on the session's model, at first after every 6 agent turns, or when the agent
hands back with at least 3 turns unread. It runs one look at a time, and never starts an agent
turn on its own; only your Send does.

Since v4.3.5, the observer is not sent `!!` commands or their output (tested with scripted replies
on Pi 1.6.1 and 1.7.0, not in live Pi). **v4.3.0 to v4.3.4 can send them.** The leak was reproduced
with scripted replies on v4.3.3 and v4.3.4; in v4.3.0 to v4.3.2 it was found only by reading the
code.

**Update the HUD first.** Before you use `!!` for something private, install v4.3.5 or later
everywhere you installed the HUD, then quit and reopen every Pi window. If a project has its own
copy, Pi normally uses that copy there, so updating only your user copy can leave the old version
running. If you cannot update every copy yet, run `/hud observer off`, then quit and reopen every
Pi window. In each one, run `/hud observer` and check that the line starts with `Observer is off`.
v4.3.0 to v4.3.3 can fail to save the setting, and reopening Pi can then turn the observer back on.
If the line starts any other way, do not use `!!` for something private. Leave the observer off until you update every copy. On
v4.3.3, turning it off does not cancel a review that is already open, and that review can still send
later `!!` output. The advice on restarting, checking the setting and project copies comes from
reading the code and has not been run. If you turn the observer back on before you update, in that
session or after resuming it, the observer can still send that output. This was run with scripted
replies on v4.3.4. Neither case was run on v4.3.0 to v4.3.3. Installing v4.3.5 does
not undo anything already sent, and a note that one of those versions saved can still repeat that
text in later requests.

In `forward` mode a note goes to the agent unless the observer judged the agent already knows it:

- **Agent busy:** the note is queued for the run's next model call. Pressing Esc or Pi's "restore
  queued messages" key before that call can drop it. This also applies to a note you send from the menu. The HUD still records it as
  sent and offers no second send. A note that
  arrives while the run's last model call is still open makes Pi run one more model call to read
  it, so that run costs one extra request (`consent.test.ts`, step 7).
- **Agent idle:** the note goes out with your next message, even after `/tree`. A copied session
  can send it again.

A note can repeat text from files, tool output or web pages, including a planted instruction. In
`forward` mode nothing asks you before it reaches the agent. How often an agent follows one has
not been measured.

A note whose
quote is not in what the observer was shown is dropped. Each note records the prompt version that
produced it, so your `u`, `k`, `w` and `x` marks are labels for that version. A look whose reply
the HUD could not read moves no cursor, so the next look reads those turns again; a reply of
`{"note": null}` is a review that found nothing and does move it.

### A note's life, checked

The agent keeps working while the observer answers. On 2026-11-27 a note that a test file still
named a county arrived two seconds after the agent's own edit had removed the name. So before a
note is shown, the HUD sends the turns that came after the observer's read, with the note, in
one more call: does it still hold? A note those turns settled is recorded as `stale` and never
shown; an unreadable answer keeps the note, which already passed the quote check. If more turns
arrive during that call it reads again, up to 3 times, then shows the note as last read.

[`model/HudNote.tla`](model/HudNote.tla) is the lifecycle as a TLA+ model, checked with TLC and
drawn by pstack's `statechart` skill (0.9.147, 2026-11-27). It covers one problem and one note in
`panel` mode, and checks three rules about that model: no note is shown after the agent already
fixed the problem; the Send step happens at most once; a dropped note was really settled. With
the recheck off (`off.cfg`) TLC breaks the first rule in 3 steps (the observer looks, the agent
fixes it, the reply arrives), which is the county note. With it on (`on.cfg`) all three hold
over 20 states. The model leaves out `forward` mode, the 3-read cap and more than one problem at
a time. Its Send step counts the choice to send, not a request to the model. So it does not show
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
    s8 --> s9: the new turns fixed it [when Agent fixed it]
    s4 --> s6: you open it
    s4 --> s7: you send it
    s4 --> s5: you mark it
    s6 --> s7: you send it
    s6 --> s5: you mark it
  }
```

To draw it again: `node <statechart skill>/scripts/statechart.ts model/HudNote.tla --config
model/on.cfg --view model/view.mjs --out <new dir>`, and `off.cfg` for the broken path.

## What the observer prompt measures

The prompt that ships is `observer-2026-11-28`. It is `observer-2026-11-27` with two more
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
record is refused. Transcripts hold private work: keep `<out>` outside every repository.

## Not checked

The overlay and the menu were driven in a live terminal only on Windows with Pi 1.7.0, inside a
terminal multiplexer, with scripted model replies and made-up text. No real model was used. That run
does not show that the notes are useful. `panel.test.ts` renders the panel with a stand-in kit and
`index.test.ts` answers the menu with scripted picks. The recheck prompt
was not measured on recorded sessions; one county note is its only evidence.
`bun test mechanisms` passed on Linux in a Debian container (`oven/bun:1`, bun 1.4.5, 2026-11-27): 350 pass, 0 fail; the consent test skips there because Pi's dist is not installed. Nothing ran on macOS.
