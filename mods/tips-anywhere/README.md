# tips-anywhere

See Claude Code's "You should know" heads-ups on your iPhone or iPad, and act on them with one tap.

**Tested with a sample note on an iPhone. A real one has come through in a terminal session, but not yet on a phone.** Claude Code ships with these notes off, so [turn them on](#turn-on-the-notes-it-relays) first.

Claude Code runs a side agent that sometimes spots something worth knowing and shows it above the prompt on your computer. The Claude app on a phone or tablet does not draw that band, so when you work from the phone you never see the note. This mod asks you about each heads-up in the chat instead, using Claude Code's own question prompt. The phone draws it with buttons:

- **Hand to Claude** sends the note to Claude to check and act on.
- **Show details** shows the side agent's longer explanation first.
- **Dismiss** clears it for the rest of the session.

## Install

Claude Code 2.1.287 or later is required. An older version can say the mod is installed and still not know its commands, so [update Claude Code](https://code.claude.com/docs/en/setup#update-claude-code) first; `claude --version` in a shell shows yours.

One command adds the marketplace and installs the mod. Run it at the prompt of a Claude Code terminal session:

```text
/plugin install tips-anywhere --marketplace https://github.com/MrBinnacle/skills.git
```

The mod loads after `/reload-plugins`, or in a new session. If Claude Code does not know the command right after an update, restart it once more.

**Already have it?** Installing again keeps the old version. In a shell, run these, then restart Claude Code:

```sh
claude plugin marketplace update mrbinnacle-skills
claude plugin update tips-anywhere
```

## Open the session on your phone

The phone shows a session that is running on your computer through Claude Code's Remote Control.

1. In the session on your computer, run `/remote-control` and accept the question the first time.
2. Open that session in the Claude app on your phone or tablet. Keep the computer on and Claude Code running.

Remote Control needs a Pro, Max, Ultra, Team or Enterprise plan, signed in through claude.ai. An API key does not work. On Team and Enterprise, an Owner must turn it on first. [Claude Code's docs](https://code.claude.com/docs/en/remote-control) have the full requirements.

## Turn on the notes it relays

Tips Anywhere passes on notes from Claude Code's own "You should know" feature, and Claude Code ships with that feature off. Until you turn it on, no real heads-up arrives. Run this at the Claude Code prompt:

```text
/plugin enable cc-plugin-you-should-know@builtin
```

- If Claude Code says that plugin isn't installed, the feature is not available in your session. It is not offered through an LLM gateway or with telemetry turned off, and it can be missing from the first session after an install or upgrade.
- While it is on, Claude Code makes extra background requests to your session's model. They count toward your plan's limits or your API costs.
- `/plugin disable cc-plugin-you-should-know@builtin` turns it off again.

**Not in Claude Code cloud sessions.** On Claude Code 2.1.357, in a cloud session's environment, Claude Code showed its note and the mod did not pick it up. Use Tips Anywhere in a session that runs on your own computer.

Claude Code's docs have [the full rules](https://code.claude.com/docs/en/interactive-mode#you-should-know-suggestions).

## Use

After that, the mod works by itself. To see it before a real heads-up arrives, type `/tips demo` and keep the chat open for about eight seconds. A sample question appears.

| Command | What it does |
| --- | --- |
| `/tips` | Shows the waiting heads-up and asks about it again. |
| `/tips do` | Hands the heads-up to Claude. If it took the place of one that was still waiting, shows it first. |
| `/tips why` | Shows the longer explanation. |
| `/tips skip` | Dismisses the heads-up. |
| `/tips via buttons` | Asks in the chat with buttons. This is the default. |
| `/tips via computer` | Shows a pop-up on the computer only and asks nothing. |
| `/tips demo` | Sends a sample heads-up after eight seconds. Works even when the notes are off, so it does not show that they are on. |

The same setting is in `/config` as "How heads-ups reach you".

## How it keeps you in control

A heads-up can quote text from files or web pages. When you hand one to Claude, the mod marks it as data, not as your instructions.

- When you hand a note over, Claude receives it inside a marked block, with an instruction to check it first and to ask you before anything that deletes, publishes, sends, installs or changes settings. The note cannot close that block early.
- This mod submits a note as a prompt only after you choose **Hand to Claude** or type `/tips do`. That prompt includes the longer explanation only if you opened it.
- **The `/tips` replies that show a note are marked for you only. Claude Code 2.1.326 or later reads that mark.** `/tips` replies with the note, and `/tips why` replies with the longer explanation. The mod marks both replies display-only, and [Claude Code's docs](https://code.claude.com/docs/en/plugins/mods/api) say that version 2.1.326 and later keep such a reply from Claude. **An older version ignores the mark, so Claude can read both replies, without that block.** Another plugin that gives its own answer to `/tips` can also remove the mark. That was not run. Claude Code still saves the replies in its record of the session on your computer. With `/tips via buttons`, the default, the mod also puts the note in a question, and the longer explanation too if you choose **Show details**. The Status section lists the test runs for the replies and the question. They are not a guarantee.
- Only you can act on a heads-up or change the setting. If another plugin, another session or a script runs `/tips`, it gets only the note and the list of commands. The display-only mark does not stop that caller from passing the note to Claude. This was not run.
- The mod strips control characters, terminal escape sequences, and invisible characters that could hide text from you while Claude still reads it.
- The mod accepts a heads-up only from the side agent built into Claude Code, and on disk only from that agent's own store file.

**With Binnacle HUD also installed, a note can reach Claude before you choose anything.** While that mod's [Auto-route](../binnacle-hud/README.md#choose-where-heads-ups-go) switch is ON, it gives the same notes to Claude by itself. Switch it OFF to decide on each note yourself. Since v4.5.0 the two mods check each other first, so a note one of them handed over is not sent again by the other. If either mod is older than that, Claude can get the note twice, so update both.

Two limits also apply without Binnacle HUD. Another plugin you install could alter the side agent's note before this mod sees it. Any program running under your account could write a fake store file. In both cases, if you hand the note over, this mod still marks it as quoted data. The limits above on `/tips` replies and questions still apply.

## Status

Tested on Claude Code 2.1.309 with the iPhone app on 2026-10-23: the sample heads-up appeared on the phone with tappable buttons, and Hand to Claude reached the session. On Claude Code 2.1.332 on Windows on 2026-11-30, local test runs with scripted replies recorded each request to Claude. Neither the text of the display-only `/tips` and `/tips why` replies nor the question was in the next request. That also held after the session was resumed. Without the display-only mark, the text of both replies was in the request. For the question, **Show details** was opened first. It was then closed with Esc, answered with **Chat about this**, or answered with typed text. In each case, the note, the explanation and any typed words were not in the next request. Each case ran once or twice, with a made-up note. The phone app, `/tips` during a reply, **Dismiss**, and other versions were not tested this way. The mod's test suite covers the commands, the hand-over and the controls above. On Claude Code 2.1.357 on Linux, on 2026-12-23, a real heads-up from the side agent came through in a terminal session: the mod asked about it, and after **Hand to Claude** the note was in the marked block and Claude checked it. A real heads-up has not yet been seen on the phone. The side agent is a built-in feature whose internals are not documented, so a later Claude Code release may change how the mod picks it up.

## License

MIT, under the collection's [LICENSE](../../LICENSE).
