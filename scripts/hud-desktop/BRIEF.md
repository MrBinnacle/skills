# Binnacle panel check in the real Claude Desktop app

You drive the Claude Desktop window with Windows UI Automation: one continuous session, worked the way a person would, with a real picture at each change. You are not Claude: Claude may not operate its own app. Deliver `result/RESULT.md`, the pictures, and `result/smoke.ps1` changed only if the script itself was wrong.

## Before you start

A person does this part once:

1. `node new-run.mjs <empty folder> --candidate`, from this folder. It prints a code such as `BNCL-40BEB2`. This repository's panel runs from that folder only, as `binnacle-hud-next`. Nothing is installed and no setting outside that folder changes.
2. Trust that exact folder first: Claude app, Settings, Code (or Claude Code), Remote Control Folders, add it. A trusted folder above it does not count, and without this the panel does not load. Then in the Code tab, New, choose the folder. One ordinary local session, not a project thread. Do not open the folder in a terminal: that counts as a second session. Haiku is enough, and uses the least of the plan.
3. Send `hello`. The Binnacle panel opens on the right, and above the message box a test label reads `TEST SESSION <code> | <8 characters> | <folder>`.
4. Leave this session on screen, in front, and start you in that folder with this brief. Use a phone, not this PC, for any other Claude chat until it is done.

If the person is away from the PC, `result/open-session.ps1 -Step Open`, then `-Step Send`, opens the session in place of steps 2 and 3. The app may then ask "Trust this workspace?". Leave that question alone and report NOT REACHABLE, unless the person has told you in their own words to accept it for this one folder.

The session is real: it uses a little of the person's Claude plan. Its jobs only read a few small made-up files.

## Find the session

Continue only if exactly one text element begins `TEST SESSION`, its code matches `run.json`, its 8 characters match the `start` file in `evidence/<code>/`, and its folder is this one. Act only inside the smallest element that holds that label, the message box and the text `Heads-ups`. Do not click the sidebar, and read or write down no other session's title. If you cannot identify it, write NOT REACHABLE and stop. That is a valid result.

Before every click, and before each burst of typing, read the label and the focused element again. If either is wrong, stop that step and record what had focus. Within a burst the script checks only that Claude is still the front window: reading the focus takes longer than a fast typist's next letter, and those letters are what part 1 is about.

## The session

`pwsh -NoProfile -STA -File result/smoke.ps1` works all five parts in order, in a fresh session, then runs the request check. Allow up to 45 minutes. In a terminal a real heads-up comes when Claude Code's side agent finds something. Desktop 20.3155.1 never ran that agent, so part 4 waits two minutes for one and then writes NOT RUN, which is not a failure. Do not use the PC meanwhile.

| Part | What it does | Passes when |
| --- | --- | --- |
| 1 | Gives Claude a job. While it works, types a thought, Enter, and straight on into the next. If Enter does not keep a thought here, the same with Keep in Log | The text in the Log and in the field matches what was typed, letter for letter. Nothing is in the message box. After every keep the field is empty and the keys are back in it |
| 2 | With a draft in the message box: keeps a thought, Review, Actions, Copy to prompt, Mark handled, Undo. Then sends it | The draft is still there. The panel's words match what happened to the prompt, or Copy text is offered. Nothing was sent until the script pressed Enter there |
| 3 | Drafts a Memory line. Send, Cancel. Send again and approve. One message. Adds a second line and removes it. Withdraws, one message | Each state names what is true: draft, approved, active, withdrawn. Removing an unsent line leaves the live one alone |
| 4 | Auto-route OFF until a real heads-up is held. Hands it over. Holds a second, turns Auto-route ON, dismisses it. Waits for a third | The first goes once and cannot be sent again. The held one is not sent when the switch turns, nor with the next message. The third goes by itself |
| 5 | Keeps 14 more thoughts. Opens the Log at full size, 1500 by 700 and 1000 by 600, with the wheel | Thought 01, thought 14, the whole field with both its buttons, and the Auto-route switch can each be brought fully into view. The window then goes back to its size |
| Check | `node check-run.mjs`, on the requests Claude Code really sent | Every line PASS, or NONE for heads-ups |

A part that stops early is a FAIL and the script goes on with the next one; if it loses the session or the window, it ends. `-Step Short`, also in a fresh session, runs parts 1, 3 and 5: every keep, the Memory states and the small windows. In its `approved` picture the dot beside "applies on your next message" must be a colour: not the grey-olive of "Nothing sent", and not the green of the `active` picture. `-Step 3` runs one part, `-Step Probe` lists the controls and presses nothing.

**The resumed session.** After part 5, ask the person to close this session and open it again from the sidebar; you do not touch the sidebar. Then `-Step Resumed`. The app may have kept the session running: the script tells the two apart by the start records. Reopened while running, the panel must show the same Memory and Log as before. Really resumed, it must say "Previous Memory unverified". Report which of the two it was, and the other as NOT RUN. If they are not there, write NOT RUN.

## Look, too

A PASS means a control was there. Open each picture and say what a person would see: is it clear what is only kept, what is waiting, and what Claude has? Is anything cut off, overlapping or doubled? Is the field where they would expect it? Name the picture for anything wrong.

Where Desktop does something the terminal does not, such as Enter not keeping a thought, record it as a difference. The outcomes have to match, not the controls.

## Report

For each part: PASS, FAIL, NOT RUN or NOT REACHABLE, what you saw, and the picture. Keep apart what the panel said, what Claude replied, and what `check-run.mjs` found in the requests. Record the Desktop, Claude Code, HUD and Windows versions.

## Limits

Answer no Claude permission prompt. `evidence/` holds this PC's private instructions and whole conversations: read only the `start` file and the checker's output, and copy nothing else out. A picture shows this session's area only; delete one that shows anything else, and say so. Change no settings, install nothing, sign in to nothing, do not quit Claude, push nothing.
