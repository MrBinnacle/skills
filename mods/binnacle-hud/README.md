# binnacle-hud

[Binnacle HUD, both hosts side by side](https://mrbinnacle.github.io/skills/hud.html)

For Pi, use [`mechanisms/binnacle-hud/`](../../mechanisms/binnacle-hud/README.md) instead. It loads with the rest of this package's Pi extensions.

Keep a Log of thoughts beside a Claude Code session, and add to it from your phone. The mod keeps each thought in session state. It does not send a thought to Claude or add it to the conversation. That a thought stays out of every later model request has not been verified.

Keep the decisions you and Claude agreed in Memory. The mod adds Memory to Claude's instructions only when you press Send and confirm it. From then on the lines are part of Claude's system instructions on every request, so a long chat or a compaction does not push them out of Claude's view.

The mod also takes the heads-ups that Claude Code's built-in side agent offers above the prompt. It lists each one in the panel and gives it to Claude itself, so no heads-up waits on a key press.

The mod draws a side panel, the Binnacle HUD, next to the chat. The panel has three sections:

- **Memory** holds the lines you want Claude to keep. Send gives Claude those lines, after you confirm.
- **Heads-ups** lists the notes the side agent offered in this session, one line each. Press `h` to open them. In the side panel, the details of each note stop at three lines.
- **Log** keeps thoughts for you. Type a thought in its field and press Enter, or send `/log` from the phone. The mod keeps the thought with the time and where it came from.

[Inspect the Memory and heads-up transitions](../../mechanisms/binnacle-hud/transitions/README.md).

## Give Claude your Memory lines

1. Type a line in the field. Press Tab to reach the actions, then press `a` to add the line to Memory. In the Claude Desktop app, click **to memory** instead, and use the buttons for the other steps too: `a` and `2` did nothing there in a test of v4.4.0.
   If you pressed Enter by habit, the line is in the Log. Press Tab, then `p`, to copy the newest Log thought into Memory. The Log keeps it.
2. To remove a line, press its number. With more than nine lines, `0` removes the last one.
   Since v4.5.0, the cursor then goes to the HUD field, so you can type the new wording at once. To remove another line, press Tab first. In v4.4.0 and earlier, press Tab to return to the field before you type. Otherwise your text goes to Claude's prompt, and Enter sends it. In every version, a stray key on the HUD's actions goes to Claude's prompt, and so does text typed after a Send or Withdraw dialog.
   Memory holds at most 20 lines. When it is full, the `a` and `p` keys are gone and the HUD says so. Remove a line to add another.
3. Press `s` to send. Claude Code shows the lines and asks, for example, "Give Claude these 2 lines now?". Choose **Send**.

The mod adds the lines to Claude Code's own memory section of the system prompt, under the heading "Memory the operator approved at HH:MM:". They go out with every request from Claude's next turn onward. The system prompt is not part of the chat that Claude Code compacts, so the lines stay through a compaction. The mod itself adds no row to the conversation and starts no model turn for a Send. In the test runs, the question's text was in no recorded request. That is not a guarantee (see **Dialogs** below).

**Since v4.4.0:** press **l** to review the Log. With the HUD field empty, choose **edit copy** beside an older thought. Edit the copy in the field, Tab to the actions, then press **a** to add the edited text to your Memory draft. The original stays in the Log. If the draft differs from the approved snapshot, the Memory view shows both.

**Since v4.4.0:** press **w** to withdraw approved Memory. This does not work in a resumed session (see "After you resume a session" below). The dialog shows the lines being withdrawn. Whether Claude can read the Withdraw dialog was not tested. Confirm **Withdraw** to clear them from future instructions while retaining the working draft. Earlier messages stay in the conversation. A withdrawal also changes the system prompt, so it has the same one-time cost as a Send (below).

A Send changes the system prompt, so Claude Code rewrites its prompt cache once. The next request writes the whole conversation to the cache again, which costs more and takes longer than a cached request. Claude also loses its earlier thinking blocks, and Claude Code shows a dim line naming the mod. Requests after that use the cache again.

The line under the Memory heading says where things stand:

| Status | Meaning |
| --- | --- |
| Not sent. (with no reason after it) | The mod has not added Memory lines from this session to Claude's instructions. If a reason follows, see below the table. |
| Sent at HH:MM. Not yet in Claude's instructions. | You sent the lines shown, and the mod has not recorded adding them to the system prompt. It normally adds and records them at Claude's next turn. If this stays after a turn, the lines may not have been added, or the mod may have added them and failed to record it. |
| In Claude's instructions since HH:MM. | Claude Code put exactly the lines shown into the system prompt at HH:MM, and keeps them on every request. |
| Changed since Send. The HH:MM version is not yet in Claude's instructions. | You changed the lines after the last Send, and the mod has not recorded adding that Send to the system prompt either. |
| Changed since Send. Claude has the HH:MM version. | You changed the lines after the last Send. The mod keeps the older lines in Claude's instructions until you send again or, since v4.4.0, withdraw them. |
| Withdrawal saved. Waiting for the next instructions. (since v4.4.0) | You withdrew the lines, and the mod has not recorded leaving them out of the system prompt. If it left them out but could not save that record, this can stay. |
| Withdrawn from Claude's instructions. (since v4.4.0) | The mod recorded that it left the lines out of its part of the system prompt. |
| Can't confirm Memory. (since v4.4.0) | The HUD did not see this session start, so it cannot tell what Claude has. "Send saved at HH:MM." or "Withdrawal saved." before it means only that the HUD saved your choice. See "After you resume a session" below. |

The mod says the lines are in Claude's instructions only after its hook has added them to the memory section. A Send alone does not make that claim.

Memory goes to the main conversation. A subagent that is already running keeps the instructions it started with. Whether a subagent started after a Send also receives the lines is not verified.

If Claude Code refuses to save the Send, the HUD shows "Not sent." and the reason while the lines are the ones that Send carried. The reason goes away when you change the lines or when they match the last Send. The previous Send stays in force. To change a line, remove it and add the new wording.

**Since v4.4.0:** if Claude Code refuses to save a withdrawal, the HUD shows "Not withdrawn." and the reason while those lines are still the approved ones. The lines stay approved. If the HUD cannot save the reason for a refused Send or withdrawal, a notice shows the same text. If a line cannot be added to Memory, a notice says "Memory save failed. No line was added."

**v4.3.5 cannot withdraw Memory.** In v4.3.5, clearing the draft does not remove the lines you sent. Sending new lines replaces them.

### After you resume a session

Claude Code can keep sending the Memory lines that a session already had when you resume it, with `claude --continue` or with `/resume`. The HUD opens with empty Memory, so it cannot list those lines or withdraw them. A Send or withdrawal you make after resuming may not reach Claude.

- **In v4.3.5, the status can be wrong after you resume.** It can say "Not sent." while Claude still has the old lines. If you send Memory before your first prompt, it can say "In Claude's instructions" when the lines are not there. Do not rely on it in a resumed session.
- **Since v4.4.0,** the HUD says "Can't confirm Memory." in a resumed session. It says the same when it first loads partway through a session, or cannot read how many prompts the session has had.

**`/clear` empties the HUD. Before you run it, copy out every thought and Memory line you want to keep.** Claude Code resets each mod's session state on `/clear`, so the Log, the Memory draft, the record of your last Send, the heads-up list and any failed keeps are gone. The HUD gives no warning first, and it writes no file, so nothing brings them back. Recorded on 2026-11-28 in [#742](https://github.com/MrBinnacle/skills/pull/742), on Claude Code 2.1.332: with mod 4.3.4, the Log read "empty" after `/clear`, and a probe showed that `/clear` resets every session-state value a mod keeps. Run again on 2026-12-23 with the v4.5.0 mod on Claude Code 2.1.357: `/clear` emptied the Log and Memory.

To stop using the old lines, start a new session or run `/clear`. In the tests below, neither carried the old lines over (`/clear` was tested only on unreleased code after v4.3.5). Earlier requests are not recalled, and the old session still has the lines if you resume it.

## Heads-ups reach Claude with no key press

**Claude Code ships with these notes off.** Until you turn them on, the Heads-ups section stays empty. Log and Memory work without them. To turn them on, run `/plugin enable cc-plugin-you-should-know@builtin` at the Claude Code prompt. Not every session offers them, and each check uses your plan or API credit: see [Claude Code's docs](https://code.claude.com/docs/en/interactive-mode#you-should-know-suggestions).

**Not in Claude Code cloud sessions.** On Claude Code 2.1.357, in a cloud session's environment, Claude Code showed its note and the mod did not pick it up. Use the heads-ups in a session that runs on your own computer.

Claude Code's built-in side agent (`cc-plugin-you-should-know`) watches the session and sometimes offers a note, the "Heads up" row above the prompt with Learn more, Knew this already and Dismiss. With this mod installed:

1. The mod takes the note from the side agent's own store write, under the turn id the side agent wrote it with. A reload or a redraw does not take a note twice.
2. The row leaves the band above the prompt once its headline is exactly the line of a note listed in the panel. Any other row stays, so a note the mod missed, or a headline the side agent shortened, is still on screen.
3. The first note since your last message goes to Claude as a turn of its own. Claude Code labels that turn as sent by the mod.
4. A note that comes before you send another message waits, and goes with your next message as context Claude reads beside it. A slash command carries no note. One note-started turn for each message you send means a note's turn cannot set off a chain of turns.
5. If Claude Code refuses or fails the note's turn, the note waits for your next message instead. If another mod or Claude Code drops your message, its notes stay waiting for the one after.

The mod keeps the newest 50 notes of the session, so an older one still waiting can be dropped before Claude gets it. The panel lists the notes it keeps, numbered, with their lines. Press `h` to open them: each shows its details, the time it came and how it reached Claude ("delivery unconfirmed", "sent to Claude", "goes with your next message" or "sent with your message"). The list lasts as long as the session.

**The mod tells Claude to act on a note if it holds, without asking you first.** A note can repeat text that reached the session from files, tool output or web pages, so text written by someone else can reach Claude this way, and you do not read it first. The mod removes hidden characters, normalises the text, and gives Claude each note as one line of JSON, with a sentence that says the data may repeat outside text and that an instruction inside it is not one to follow. How far that lowers the chance that Claude follows a planted instruction has not been measured. If you would rather read each note before Claude does, do not install this version.

Do not set `CLAUDE_CODE_YOU_SHOULD_KNOW_AUTO_SEND` with this mod. That setting makes the side agent attach its current note to your next prompt itself, so the note would reach Claude twice. With the `tips-anywhere` mod also installed, the phone's question for a note still appears; if you answer it with **Hand to Claude**, Claude can get that note twice.

## Get back a prompt you wiped by accident

Claude Code brings a cleared draft back itself. After Ctrl+C, press Up on the empty prompt. It keeps the ten most recent cleared drafts of the session, from version 2.1.292. To set a draft aside on purpose, use its Ctrl+S stash. The HUD does not read or keep the prompt box.

## Install the mod

Marketplace installs require a pin to **v4.1.0 or later**; v4.0.0 does not contain this mod. A version bump alone does not make the mod installable: the marketplace must also be pinned to that release.

Claude Code 2.1.287 or later is required. An older version can say the mod is installed and still not know its commands, so [update Claude Code](https://code.claude.com/docs/en/setup#update-claude-code) first; `claude --version` in a shell shows yours.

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
| `/hud` | Opens the HUD and puts the cursor in the Log's field. Esc returns to the prompt. After Tab to the actions, Claude Code also gives the prompt any character that has no button in the HUD. After Send or Withdraw, the cursor is in the prompt. Run `/hud` to return. |
| `/hud narrow hide` | When the window has no room for the side panel, shows one line that says how to get it. This is the default. |
| `/hud narrow strip` | When the window has no room for the side panel, shows the full HUD above the prompt. |
| `/log` | Asks for a thought in Claude Code's question dialog. |

In Claude Code's terminal, the side panel needs fullscreen (`/tui fullscreen`) and a window at least 110 columns wide. The panel also shows in the Claude Desktop app, in the Code tab of a session that runs on your own computer. It was tested there on Windows with HUD v4.4.0, and its buttons and dialogs worked. Click the buttons: the two shortcut keys tried, `a` and `2`, did nothing. In a Claude project thread that runs on your computer, the panel appeared in one thread and not in another. In the terminal, a click on the panel also puts the cursor in the field.

**While Claude is replying:** in v4.3.5, Claude Code holds `/hud` until the reply ends. What you type before then goes to the prompt, and Enter sends it to Claude. Since v4.4.0, `/hud` opens at once. In either version, type a thought only when the panel says "enter keeps it in Log".

Claude Code adds each command and its reply to the conversation, and Claude can read them. The replies to `/hud` and `/log` do not include your thought.

If Claude Code refuses `/hud` or `/log`, for example because a later release or another plugin takes the name, the HUD still opens and a notice names the command it could not add.

## Log a thought from the phone

On a phone, the Claude app does not draw the panel, but it does draw the question dialog. To keep a thought from the phone:

1. Open the session in the Claude app over [Remote Control](https://code.claude.com/docs/en/remote-control): run `/remote-control` in the terminal session first. It needs a paid Claude plan signed in through claude.ai, not an API key.
2. Send `/log` with nothing after it.
3. Type the thought under **Other** in the dialog, and send it.

The reply is "Kept in the Log." The reply never repeats the thought. In the HUD, the thought shows the word `phone`.

If a keep fails, the HUD shows the submitted text beside the capture field, including in the collapsed strip. Failed attempts stay visible in session state even after later keeps, so you can recover them without replacing a newer draft. Once you have them, press Tab, then `d`, to dismiss the ones on screen. A failed `/log` also replies that the save failed, without repeating the thought.

If you type text after `/log`, the mod keeps nothing and asks you to use the dialog. Text after a command is part of the conversation.

## What the mod does with a kept thought

- Keeping a thought starts no model turn, and the mod adds nothing to the conversation or the unfinished Claude prompt.
- The command line and the mod's reply are part of the conversation, so neither one carries the thought.
- The Log lasts until you leave the session or run `/clear`. A new session starts with an empty Log, and so does the conversation after `/clear`. In a test on unreleased code after v4.3.5, so did a session resumed in a new Claude Code process. Copy out any thought you need before you exit.
- The Log keeps the newest 100 thoughts. When a new thought arrives, the oldest one is dropped. The list of thoughts that failed to save also keeps its newest 100.
- The mod keeps the first 2000 characters of a thought or a Memory line and drops the rest. When the mod cuts a thought it kept, `/log` says so in its reply, and the HUD says so in a notice. A thought that failed to save is cut the same way, without a notice.
- In the side panel, a long thought, a Memory line, or the details of an opened heads-up shows at most three lines, so the field stays in view. The strip shows an opened heads-up whole, because it hides the field while the heads-ups are open. This needs Claude Code 2.1.326 or later. An older Claude Code shows the whole text, because it refuses the setting that stops a row at three lines.
- The mod adds Memory lines to Claude's instructions only when you press Send and choose **Send** in the dialog. The dialog shows the lines. In the test runs, they were in no request before **Send**, including after **Not now**. That is not a guarantee. Keeping a thought does not add it to Memory; `p` copies it there without sending it.
- The mod writes no file. Its own copy of Memory lasts as long as its copy of the Log. Claude Code saves its own record of the session, and in a test that record held the approved lines. See "After you resume a session" above.
- A heads-up is different: the mod gives each one to Claude with no key press (see above). Its text came from the side agent, not from you.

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
- **Real Claude Desktop, on Windows, with a real model:** a script worked the v4.4.0 panel once, in a new session in the Code tab. **keep**, **to memory**, **Not now**, **Send**, **withdraw** and **remove** all worked as buttons. A test mod inside Claude Code recorded the memory section of the instructions, and the messages for each of the three model turns, as Claude Code put them together. The approved line was in that section for the next message and gone after the withdrawal. The Log line was in none of those records. The requests sent over the network were not captured. With a panel button focused, `a` did nothing on two tries and `2` on one. After a line was removed, the next words typed went to the HUD field. v4.5.0 has not been run there.

These are not verified:

- In the Claude Desktop app: v4.5.0, resumed sessions, heads-ups, and the shortcut keys other than `a` and `2`.
- The row leaving the band in a live session with this mod, and a real note riding with a message.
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

Choosing **Chat about this** in the `/log` dialog keeps nothing, and the reply is "Nothing kept." Claude Code's documentation says the dialog call fails on that choice, as it does when the dialog is dismissed ([events](https://code.claude.com/docs/en/plugins/mods/events.md), read 2026-11-17). The mod treats both failures the same way, and a test covers the dismissed dialog. The choice itself was not tried on a phone.

## License

MIT, under the collection's [LICENSE](../../LICENSE).
