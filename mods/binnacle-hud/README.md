# binnacle-hud

[Binnacle HUD, both hosts side by side](https://mrbinnacle.github.io/skills/hud.html)

For Pi, use [`mechanisms/binnacle-hud/`](../../mechanisms/binnacle-hud/README.md) instead. It loads with the rest of this package's Pi extensions.

Keep a Log of thoughts beside a Claude Code session, and add to it from your phone. The mod keeps each thought in session state. It does not send a thought to Claude or add it to the conversation. That a thought stays out of every later model request has not been verified.

Not every instruction belongs in CLAUDE.md. Memory holds what matters for this session: a principle, a decision or a finding. The mod adds Memory to Claude's instructions only when you press Send and confirm it. From your next message, the mod adds the approved lines each time Claude Code builds the memory section of its instructions in this session. That section is not part of the chat that gets compacted. It is not proof that a request arrived or that the model used the lines.

The mod also lists the heads-ups that Claude Code's built-in side agent offers above the prompt. You decide where they go: **Auto-route OFF** keeps them in the panel until you hand one to Claude, and **Auto-route ON** gives them to Claude for you.

The mod draws a side panel, the Binnacle HUD, next to the chat. The panel has three sections:

- **Memory** holds the lines you want Claude to keep. Send gives Claude those lines, after you confirm.
- **Heads-ups** lists the notes the side agent offered in this session, one line each, with the Auto-route switch beside the heading. Open one to read its details, hand it to Claude or dismiss it.
- **Log** keeps thoughts for you. Type a thought in the field at the bottom and press Enter (in the Desktop app, click **Keep in Log**), or send `/log` from the phone. When you want to use one, copy it into your next prompt, then mark it handled.

[See when Memory and heads-ups reach Claude](../../mechanisms/binnacle-hud/transitions/README.md).

In the terminal you work the panel with keys. In the Claude Desktop app you click: every action is a button with its name on it. The steps below give the button's name first and the terminal key in brackets.

## Keep a thought and use it later

1. Run `/hud`, or click the field. Type a thought and press Enter. In the Desktop app, click **Keep in Log** instead, because Enter kept the thought in some tests there and not in others. This works while Claude is replying. Nothing is sent and no turn starts.
2. Choose **Review** (`l`) to see the whole Log. In the terminal, press Tab first to reach the keys, then `k` and `j` move to an older or newer thought. In the Desktop app, scroll the panel and click **Select** on a thought.
3. Choose **Copy to prompt** (`c`). The thought goes into Claude's prompt box, where you can edit it. It is not sent until you press Enter there. If you already have a draft in the prompt, the thought goes after it and the panel says so. If the app does not let the HUD write in the prompt, the panel offers **Copy text** (`y`) instead.
4. Choose **Mark handled** (`x`) when you are done with it. The short list leaves it out, Review still shows it, and **Undo handled** (`x`) brings it back.

After a copy, the cursor is in Claude's prompt. In the terminal, run `/hud` with an empty prompt, or click the panel, to come back.

## Give Claude your Memory lines

1. Type a line in the field and choose **Draft for Claude** (Tab, then `a`). It joins your unsent draft. To use a thought already in the Log, select it and choose **Draft for Claude** (`p`). The Log keeps it. To change its words first, choose **Edit copy** (`e`).
2. To take a line out of the draft, click **Remove** beside it or press its number. With more than nine lines, `0` removes the last one. Since v4.5.0, the cursor then goes to the HUD field, so you can type the new wording at once. To remove another line in the terminal, press Tab first.
   Memory holds at most 20 lines. When it is full, the HUD says so. Remove a line to add another.
3. Choose **Send** (`s`). Claude Code shows the lines and asks. Choose **Send** there, or **Cancel** to leave the draft as it is.

If Memory already holds lines Claude has, the panel shows both: what is active in Claude, and your unsent draft, with `+` beside a line that Send would add and `−` beside a line it would take away.

To take approved lines away from Claude, choose **Withdraw Memory** (`w`) and confirm. They leave Claude's instructions with your next message. Your Log, your draft and everything already said in the conversation stay. This does not work in a resumed session (see "After you resume a session" below). Whether Claude can read the dialog was not tested.

The mod adds the lines to Claude Code's own memory section of the system prompt, under the heading "Memory the operator approved at HH:MM:". It does that for the main conversation's requests from Claude's next turn onward, until you withdraw the lines, start a new session or run `/clear`. The system prompt is not part of the chat that Claude Code compacts, so a compaction should not remove them. A resumed session is different: see "After you resume a session" below. The mod itself adds no row to the conversation and starts no model turn for a Send. In the test runs, the question's text was in no recorded request. That is not a guarantee (see **Dialogs** below).

A Send or a withdrawal changes the system prompt, so Claude Code rewrites its prompt cache once. The next request writes the whole conversation to the cache again, which costs more and takes longer than a cached request. Claude Code can also drop Claude's earlier thinking blocks when that happens. This was not measured for this version. Requests after that use the cache again.

The line under the Memory heading says where things stand:

| Status | Meaning |
| --- | --- |
| Draft, not sent | Claude does not have these lines. If you tried to send them and Claude Code refused, the reason is shown. |
| Approved · applies on your next message | You sent the lines, and the mod has not recorded adding them to Claude's instructions. It normally does that with your next message. If this stays after a message, the lines may not have been added, or they were added and the record could not be saved. |
| Active in Claude since HH:MM | The mod put exactly the lines shown into Claude's instructions at HH:MM, and adds them again each time that section is built. |
| Active in Claude, above "Your unsent draft" | You changed the draft after the last Send. Claude keeps the older lines until you Send again or withdraw them. |
| Previous Memory still active | Your draft is empty, and Claude still has the lines you sent before. |
| Withdrawn · leaves with your next message | You withdrew the lines, and the mod has not recorded leaving them out yet. |
| Withdrawn | The mod recorded that it left the lines out, or they never became active. |
| Previous Memory unverified | The HUD did not see this session start, so it cannot tell what Claude has. See "After you resume a session" below. |

The panel says **Active in Claude** only after its hook has added them to the memory section. A Send alone does not make that claim.

Memory goes to the main conversation. A subagent that is already running keeps the instructions it started with. Whether a subagent started after a Send also receives the lines is not verified.

If Claude Code refuses to save a Send, the panel says "Not sent." with the reason, and the previous Send stays in force. If it refuses a withdrawal, the panel says "Not withdrawn." with the reason, and the lines stay approved. If a line cannot be added to the draft, a notice says "Memory save failed. No line was added."

**v4.3.5 cannot withdraw Memory.** In v4.3.5, clearing the draft does not remove the lines you sent. Sending new lines replaces them.

### After you resume a session

Claude Code can keep sending the Memory lines that a session already had when you resume it, with `claude --continue` or with `/resume`. The HUD opens with empty Memory, so it cannot list those lines or withdraw them. A Send or withdrawal you make after resuming may not reach Claude.

- **In v4.3.5, the status can be wrong after you resume.** It can say "Not sent." while Claude still has the old lines. If you send Memory before your first prompt, it can say "In Claude's instructions" when the lines are not there. Do not rely on it in a resumed session.
- **Since v4.4.0,** the HUD says so in a resumed session: "Can't confirm Memory." in v4.4.0, "Previous Memory unverified" since v4.5.0. It says the same when it first loads partway through a session, or cannot read how many prompts the session has had.

**`/clear` empties the HUD. Before you run it, copy out every thought and Memory line you want to keep.** Claude Code resets each mod's session state on `/clear`, so the Log, the Memory draft, the record of your last Send, the heads-up list and any failed keeps are gone. The HUD gives no warning first, and it writes no file, so nothing brings them back. Recorded on 2026-11-28 in [#742](https://github.com/MrBinnacle/skills/pull/742), on Claude Code 2.1.332: with mod 4.3.4, the Log read "empty" after `/clear`, and a probe showed that `/clear` resets every session-state value a mod keeps. Run again on 2026-12-23 with the v4.5.0 mod on Claude Code 2.1.357: `/clear` emptied the Log and Memory.

To stop using the old lines, start a new session or run `/clear`. In the tests below, neither carried the old lines over (`/clear` was tested only on unreleased code after v4.3.5). Earlier requests are not recalled, and the old session still has the lines if you resume it.

## Choose where heads-ups go

**Claude Code ships with these notes off.** Until you turn them on, the Heads-ups section stays empty. Log and Memory work without them. To turn them on, run `/plugin enable cc-plugin-you-should-know@builtin` at the Claude Code prompt. Not every session offers them, and each check uses your plan or API credit: see [Claude Code's docs](https://code.claude.com/docs/en/interactive-mode#you-should-know-suggestions).

The **Auto-route** switch sits beside the Heads-ups heading. Click it, or press `r` in the terminal.

| Auto-route | What happens to a note |
| --- | --- |
| **OFF** | It stays in the panel. Open Heads-ups (`h`), then choose **Hand to Claude** (`g`) or **Dismiss** (`x`). |
| **ON** | The HUD gives new notes to Claude without asking you. |

- **A new install starts OFF. If you update from v4.4.0 or earlier, it starts ON,** which is how those versions always worked. Your choice is saved for every session.
- **Turning it OFF stops what has not gone yet,** including a note waiting for your next message. A note already handed to Claude Code cannot be called back.
- **Turning it ON covers new notes only.** Notes that came while it was OFF stay in the panel until you hand them over.
- **The HUD hands each note over once.** It records a note before it hands it over and does not offer that note again. If Claude Code gave no answer, the panel says "delivery unconfirmed". Tips Anywhere v4.5.0 or later uses the same record, so update both. The record covers these two mods in one session: an older copy of either, another plugin or your own paste can still repeat a note.
- The switch decides only where notes go. Claude Code's side agent keeps running and using your plan until you turn it off with `/plugin disable cc-plugin-you-should-know@builtin`.

**Not in Claude Code cloud sessions.** On Claude Code 2.1.357, in a cloud session's environment, Claude Code showed its note and the mod did not pick it up. Use the heads-ups in a session that runs on your own computer.

Claude Code's built-in side agent (`cc-plugin-you-should-know`) watches the session and sometimes offers a note, the "Heads up" row above the prompt with Learn more, Knew this already and Dismiss. The mod takes the note from the side agent's own store write, so a reload or a redraw does not take it twice. The row leaves the band above the prompt once that note has gone to Claude, waits for your next message, or was dismissed in the panel. A note that still needs you keeps its row, and so does any row whose words don't match a note in the panel.

With Auto-route ON:

1. The first note since your last message goes to Claude as a turn of its own. Claude Code labels that turn as sent by the mod.
2. A note that comes before you send another message waits, and goes with your next message as context Claude reads beside it. A slash command carries no note. One note-started turn for each message you send means a note's turn cannot set off a chain of turns.
3. If Claude Code refuses the note's turn, the note waits for your next message instead. If another mod or Claude Code drops your message, its notes stay waiting for the one after.

The mod keeps the newest 50 notes of the session, so an older one can be dropped before Claude gets it. Each note says when it came and what became of it: "not sent to Claude", "goes with your next message", "sent with your message", "sent to Claude" or "handed over, delivery unconfirmed". The list lasts as long as the session.

**With Auto-route ON, the mod tells Claude to act on a note if it holds, without asking you first.** A note can repeat text that reached the session from files, tool output or web pages, so text written by someone else can reach Claude this way before you read it. The mod removes hidden characters, normalises the text, and gives Claude each note as one line of JSON, with a sentence that says the data may repeat outside text and that an instruction inside it is not one to follow. How far that lowers the chance that Claude follows a planted instruction has not been measured. To read each note before Claude does, keep Auto-route OFF.

Claude Code has its own setting that attaches a note to your next prompt, `CLAUDE_CODE_YOU_SHOULD_KNOW_AUTO_SEND`. While that is set, the HUD sends no notes and says so in the panel, so Claude does not get a note twice. With this release's `tips-anywhere` mod also installed, a note handed to Claude from the phone or from the HUD is not sent again by the other. Update both together.

## Get back a prompt you wiped by accident

Claude Code brings a cleared draft back itself. After Ctrl+C, press Up on the empty prompt. It keeps the ten most recent cleared drafts of the session, from version 2.1.292. To set a draft aside on purpose, use its Ctrl+S stash. The HUD reads the prompt box only when you choose **Copy to prompt**, to put the thought after your draft. It does not keep what it read.

## Install the mod

Marketplace installs require a pin to **v4.1.0 or later**; v4.0.0 does not contain this mod. A version bump alone does not make the mod installable: the marketplace must also be pinned to that release.

Claude Code 2.1.287 or later is required, and Memory needs 2.1.299 or later: older versions leave its lines out of what Claude gets, so the panel refuses **Send** there and says why. A version before 2.1.287 can say the mod is installed and still not know its commands, so [update Claude Code](https://code.claude.com/docs/en/setup#update-claude-code) first; `claude --version` in a shell shows yours.

One command adds the marketplace and installs the mod. Run it at the prompt of a Claude Code terminal session:

```text
/plugin install binnacle-hud --marketplace https://github.com/MrBinnacle/skills.git
```

**Already have it?** Installing again does not update a plugin: Claude Code says it is already installed and keeps the old version. In a shell, refresh the listing, then update each plugin you installed, then restart Claude Code:

```sh
claude plugin marketplace update mrbinnacle-skills
claude plugin update binnacle-hud
```

If you have the marketplace but not the HUD, run the first of those commands, then install. To load the mod, run `/reload-plugins` or start a new session. If Claude Code does not know the command right after an update, restart it once more.

For development, load it from a clone instead:

```text
git clone https://github.com/MrBinnacle/skills.git
claude --plugin-dir skills/mods/binnacle-hud
```

`--plugin-dir` loads the mod for that session only. Pass it each time you start Claude Code.

The mod's `tsconfig.json` extends `.claude-plugin/types/tsconfig.json`, which is not in git. To create it, load the mod with `claude --plugin-dir skills/mods/binnacle-hud` in an interactive session. Claude Code then writes the type declarations for the version you run ([Create a mod](https://code.claude.com/docs/en/plugins/mods/create.md), read 2026-11-17). Until then, `tsc -p` has nothing to extend.

`claude plugin validate --strict skills/mods/binnacle-hud` type-checks the mod without that folder. Run it with Claude Code 2.1.326 or later. An older one does not know the three-line setting and fails the check.

## Commands

| Command | What it does |
| --- | --- |
| `/hud` | Opens the HUD and puts the cursor in the Log's field. Esc returns to the prompt. After Tab to the actions, Claude Code also gives the prompt any character that has no button in the HUD. After a copy to the prompt, a Send or a withdrawal, the cursor is in the prompt. Run `/hud` with the prompt empty, or click the panel, to return. |
| `/hud narrow hide` | When the window has no room for the side panel, shows one line that says how to get it. This is the default. |
| `/hud narrow strip` | When the window has no room for the side panel, shows the full HUD above the prompt. |
| `/log` | Asks for a thought in Claude Code's question dialog. |

In Claude Code's terminal, the side panel needs fullscreen (`/tui fullscreen`) and a window at least 110 columns wide. The panel also shows in the Claude Desktop app, in the Code tab of a session that runs on your own computer. It was tested there on Windows with the v4.5.0 panel. Keep in Log, Send and Withdraw Memory worked. At 1000 by 600, the field and its buttons can be reached by scrolling. Copy to prompt, Mark handled and Undo were not tried there on the final panel. Click the buttons: in v4.4.0 the two shortcut keys tried, `a` and `2`, did not work, and they were not tried again. Claude Code offered no heads-ups in the Desktop test sessions, so expect that section to stay empty there. In a Claude project thread that runs on your computer, the panel appeared in one thread and not in another. In the terminal, a click on the panel also puts the cursor in the field.

**While Claude is replying:** in v4.3.5, Claude Code holds `/hud` until the reply ends. What you type before then goes to the prompt, and Enter sends it to Claude. Since v4.4.0, `/hud` opens at once. In either version, type a thought only when the panel says "typing to your Log".

Claude Code adds each command and its reply to the conversation, and Claude can read them. The replies to `/hud` and `/log` do not include your thought.

If Claude Code refuses `/hud` or `/log`, for example because a later release or another plugin takes the name, the HUD still opens and a notice names the command it could not add.

## Log a thought from the phone

On a phone, the Claude app does not draw the panel, but it does draw the question dialog. To keep a thought from the phone:

1. Open the session in the Claude app over [Remote Control](https://code.claude.com/docs/en/remote-control): run `/remote-control` in the terminal session first. It needs a paid Claude plan signed in through claude.ai, not an API key.
2. Send `/log` with nothing after it.
3. Type the thought under **Other** in the dialog, and send it.

The reply is "Kept in the Log." The reply never repeats the thought. In the HUD, the thought shows the word `phone`.

If a keep fails, the HUD shows the submitted text beside the capture field, including in the collapsed strip. To retry a thought that is still in the field, keep it again: press Enter in the terminal, or choose **Keep in Log** in the Desktop app. It is not added twice. If it is no longer in the field, empty the field and choose **Edit copy** beside the failed thought to put it back, then keep it. A failed copy stays after later keeps, until you keep it or choose **Dismiss** (Tab, then `d`). A failed `/log` also replies that the save failed, without repeating the thought.

If you type text after `/log`, the mod keeps nothing and asks you to use the dialog. Text after a command is part of the conversation.

## What the mod does with a kept thought

- Keeping a thought starts no model turn, and the mod adds nothing to the conversation. A thought goes into Claude's prompt only when you choose **Copy to prompt**, and to Claude only when you then send that prompt.
- The command line and the mod's reply are part of the conversation, so neither one carries the thought.
- The Log lasts until you leave the session or run `/clear`. A new session starts with an empty Log, and so does the conversation after `/clear`. In a test on unreleased code after v4.3.5, so did a session resumed in a new Claude Code process. Copy out any thought you need before you exit. The list of heads-ups starts empty again too, so hand over a note you want Claude to have before you leave.
- The Log keeps the newest 100 thoughts. When a new thought arrives, the oldest one is dropped. The list of thoughts that failed to save also keeps its newest 100.
- The mod keeps the first 2000 characters of a thought or a Memory line and drops the rest. When the mod cuts a thought it kept, `/log` says so in its reply, and the HUD says so in a notice. A thought that failed to save is cut the same way, without a notice.
- In the terminal, on Claude Code 2.1.337 or later, the sections scroll and the field stays below them, so a long Log or a short window does not hide it. In Review, the thought you selected stays in view. When the window is too short to show every section, one line above them says what Memory's state is. A long thought, Memory line or heads-up shows at most three lines until you select it. An older Claude Code does not scroll, so there a long panel in a short window can push the field out of view. In the Desktop app the whole panel scrolls.
- The mod adds Memory lines to Claude's instructions only when you press Send and choose **Send** in the dialog. The dialog shows the lines. In the test runs, they were in no request before **Send**, including after you cancelled. That is not a guarantee. Keeping a thought does not add it to Memory; **Draft for Claude** copies it there without sending it.
- The mod writes no thought and no Memory line to a file. It saves only your Auto-route choice, in Claude Code's store for the mod. The first time it runs, it reads Claude Code's own list of installed plugins to tell a new install from an update. Its own copy of Memory lasts as long as its copy of the Log. Claude Code saves its own record of the session, and in a test that record held the approved lines. See "After you resume a session" above.
- A heads-up is different: with Auto-route ON, the mod gives it to Claude without asking (see above). Its text came from the side agent, not from you.

### Where a kept thought goes

- The mod keeps Log entries in Claude Code's session state. It writes no kept thought to a file or to a store of its own. This describes the mod's code, not Claude Code's own logging, syncing or retention.
- The mod's code makes no network call.
- Other plugins in the same session can read the Log. A plugin cannot write another plugin's state directly, but it can intercept a state write and change it. The Log is not isolated from other plugins. Install only plugins you trust.
- A thought sent from the phone travels over Remote Control, Anthropic's connection between the Claude app and your terminal session, before the mod keeps it. A thought typed in the terminal goes to session state with no network call by the mod. Claude Code and other plugins are outside what the mod can promise.

## What was tested

On Claude Code 2.1.319, on 2026-11-08 and 2026-11-09, in a terminal session and in the iPhone app over Remote Control:

- In the terminal, a click put the typing in the field. Enter kept the thought and cleared the field.
- From the phone, `/log` kept a thought and replied "Kept in the Log." The session stayed at 0 turns.
- A conversation export taken afterwards held `/log` and the reply, but not the thought.

On Claude Code 2.1.325, on 2026-11-13, in headless sessions with a test mod that used the same mechanism:

- A section answer that changed between turns, with the cache-break flag, reached the model on the next turn and stayed on the turn after.
- Without the flag, or without telling Claude Code that the answer changed, the model kept reading the old text.
- A section added through the system-prompt composition hook did not change mid-conversation, which is why the mod uses Claude Code's memory section instead.

The mod's tests cover the field, `/log`, the refusal of text after `/log`, the panel's key row, failed keeps surviving later captures, and edits during Log or Memory saves, including emptying and retyping the same text. Memory tests cover confirmation before Send, freezing the lines when Send is pressed, the memory section before and after Send, the engine's own memory text kept ahead of the lines, the status before and after the memory section carries a Send, a memory section that is never asked for, a refused save, and state written by earlier versions. Other tests cover a refused command name, saved state that cannot be read at start, a pane that fails to open, the limits on the Log, the failed list, Memory and the length of one thought, and the three-line rows on 2.1.326 and their absence on older versions. Run them with `claude plugin test mods/binnacle-hud` on Claude Code 2.1.326 or later. On an older version, the test of the three-line rows fails, because that version refuses the setting.

On 2026-11-23 the heads-up path was checked against the Claude Code 2.1.331 binary, which writes each offer as one store write of the turn id and the note, and with the mod's tests. A dev mod built for the design, which read the row instead of the store, hid the row and sent the note as a turn of its own in a live 2.1.331 session. On 2026-12-23, on Claude Code 2.1.357 on Linux with a real model, this mod's store route ran live once: the panel listed the note, and the mod gave it to Claude as a turn of its own. The row above the prompt stayed on screen in that run, which had Claude Code's debug display for these notes on.

On Claude Code 2.1.332 on Windows, on 2026-11-29, in live terminal sessions with made-up text. A local test server gave scripted replies and recorded the main conversation's requests. No real model was used:

- **Unreleased code after v4.3.5, in a new session:** an approved line was in the system prompt of the next request. After a withdrawal, the next request did not have it.
- **Code after v4.3.5, after `/clear`:** the next request did not have the old line, and the HUD said "Not sent."
- **Code after v4.3.5, after `--continue` and after `/resume`:** requests still had the old line. A line sent before the first prompt after `--continue` was not in the next request. The HUD said "Can't confirm Memory." each time. It also said so after `/compact`, an exit and `--continue`, but no prompt followed that resume.
- **v4.3.5, with `--continue` only:** the same two request results, with the wrong statuses described above. A new session's first request did not have the old line.
- **`/hud` during a reply, code after v4.3.5:** with the reply held open for 15 seconds, the field took the cursor and Enter kept a thought. The reply finished, no extra request was sent, and the thought was not in the next request. The text of `/hud`'s reply was. On v4.3.5, `/hud` was queued and the field did not take the cursor. `/log`, on code after v4.3.5, opened its question during a reply and kept a typed thought. The reply finished, no extra request was sent, and neither the thought nor the question was in the next request. `/log` during a reply was not run on v4.3.5 or from the phone.
- **Dialogs:** on code after v4.3.5, the Memory questions and a typed answer were not found in the recorded requests. On 2026-11-30, with Claude Code 2.1.332 on Windows and scripted replies, the Send dialog was tested again on code after v4.3.5. **Not now**, **Chat about this** and a typed answer each left the lines unsent. The lines, the question and any typed words were not in the requests that followed. After **Send**, the lines were in the system prompt, and the question was in no request. **Not now** and **Send** ran in one session. **Chat about this** ran once. The typed answer ran twice, and its words were checked on screen before Enter in the second run. None of this covers v4.3.5's dialog, other choices in the `/log` dialog, other Claude Code versions, the phone or the side agent, so it is not a guarantee.

Claude Code's type notes say that a resumed session's recorded section text stands. In some of these tests, a later change replaced it. The HUD does not rely on either.

On 2026-12-23, HUD v4.4.0 and the v4.5.0 code went through the same steps on Claude Code 2.1.354. The evidence is of three kinds:

- **Real terminal, on Linux, with a real model:** both versions kept a thought with Enter, left Memory unsent after **Not now**, and showed "In Claude's instructions" after **Send** and the next message. Esc returned the cursor to the prompt. After a resume, the Log was empty and the HUD said "Can't confirm Memory." One thing differed: after a Memory line was removed, the next words typed went to Claude's prompt in v4.4.0 and to the HUD field in v4.5.0.
- **Simulated Desktop drawing:** the mod's own tests pass with the panel drawn for Claude Desktop. This does not run the app.
- **Real Claude Desktop, on Windows, with a real model:** an automated test worked the v4.4.0 panel once, in a new session in the Code tab. **keep**, **to memory**, **Not now**, **Send**, **withdraw** and **remove** all worked as buttons. A test mod inside Claude Code recorded the memory section of the instructions, and the messages for each of the three model turns, as Claude Code put them together. The approved line was in that section for the next message and gone after the withdrawal. The Log line was in none of those records. The requests sent over the network were not captured. With a panel button focused, `a` did nothing on two tries and `2` on one. After a line was removed, the next words typed went to the HUD field.

The v4.5.0 panel was then changed again, and worked in a real terminal on Linux with Claude Code 2.1.357, on the same day:

- **With a local test server that recorded every request:** a thought kept during a 14-second reply caused no extra request and was in none. Copy to prompt kept an existing draft and sent nothing. An approved Memory line was in the next request's instructions once, and in none after Withdraw. Resuming showed "Previous Memory unverified". The field and its keys stayed on screen with 14 thoughts in windows from 40 down to 12 rows.
- **With a real model, a real heads-up and Claude Code's own request log:** a new install started with Auto-route OFF, and the note was in no request. Turning it ON sent nothing, and the next message did not carry the note. **Hand to Claude** then put it in one request, once, and its button was gone. With Auto-route ON, a note went to Claude in one request, once, with the HUD alone and with Tips Anywhere beside it, and its row left the band above the prompt. With Claude Code's own auto-send on, Claude Code put the note in the next message and the HUD sent none. A dismissed note was in no request.

On 2026-12-25 the v4.5.0 panel ran on Windows, with Claude Code 2.1.358 and a real model:

- **Windows Terminal:** one continuous session went through the Log, Memory, a real heads-up with Auto-route OFF and then ON, a long Log, a narrow window and a resume. All 60 of its checks passed.
- **Claude Desktop 20.3155.1:** an automated test clicked through the Log and Memory in a new session. The field emptied after every kept thought. An approved Memory line was in the instructions of the next request, once, and gone after the withdrawal. The thoughts it only kept were in no request. With 16 thoughts in the Log, the whole field and both its buttons could be reached in windows of 1500 by 700 and 1000 by 600.

On 2026-12-26 the panel's layout in the Claude Desktop app changed; the terminal's did not. An automated test worked the new layout in Claude Desktop 20.3155.1. It kept six thoughts in a row in a large window and six more at 1000 by 600, and the field emptied and kept the cursor each time. It drafted Memory lines but sent none, so Send and Withdraw were last tried there on the layout before.

These are not verified:

- In the Claude Desktop app: Copy to prompt on the final v4.5.0 panel, a session resumed after the app stops, heads-ups, and v4.5.0's shortcut keys.
- A second real note that waits for your next message while Auto-route is ON. The mod's own tests cover it.
- How often Claude follows an instruction planted in a heads-up.
- Whether the side agent offers fewer notes over time. It counts each message sent while its note is open and unanswered, and after a run of them it holds back later notes. With the row hidden, no note is ever answered, so every open note counts. A mod cannot answer for you, because it cannot write another plugin's store.
- Whether the row's headline is always the note's line word for word. If it is not, the row stays above the prompt, and the note is still listed and sent.

- Whether a real model acts on a Memory line. With a real model, only that the line was in its instructions was checked.
- Memory in a request after a real compaction, from `/compact` or an automatic one. That the lines survive follows from the system prompt not being compacted; it was not observed.
- Other ways to resume or copy a session, such as a fork, and any of these cases on another Claude Code version.
- That the model read the lines. The status rests on the mod's hook adding them to the memory section, which is not proof that the model read them.
- That no other plugin changes the memory section after this mod's hook. A plugin whose hook runs outside this one can replace the section, and the status would still say the lines are in Claude's instructions.
- Which conversation the hook ran for. Claude Code does not say whether a section was built for the main conversation or a subagent, so a subagent started after a Send could turn the status before the main conversation picks the lines up.
- That a thought kept in v4.3.5, or sent from the phone, is absent from what Claude reads on a later turn. The export suggests so, but no turn was sent to check it.
- Pasting, dictation, and long text in the phone's dialog.

Where the `/log` dialog offers **Chat about this**, choosing it keeps nothing, and the reply is "Nothing kept." Claude Code's documentation says the dialog call fails on that choice, as it does when the dialog is dismissed ([events](https://code.claude.com/docs/en/plugins/mods/events.md), read 2026-11-17). The mod treats both failures the same way, and a test covers the dismissed dialog. The choice itself was not tried on a phone.

## License

MIT, under the collection's [LICENSE](../../LICENSE).
