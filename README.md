<p>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/banner-dark.svg">
    <img alt="skills" src="assets/banner-light.svg" width="620">
  </picture>
</p>

# MRBINNACLE / skills

Check your coding agent's work before you accept it, see which new releases touch your code, and keep a thought without prompting. For Claude Code and Pi.

Less prompting. Better plumbing.

## The check passed. The work was still broken.

<p><img src="assets/passed-but-broken.png" width="440" alt="The check passed. Ship it? A browser shows an error where a README picture should be. The old check passed, because it never checked whether the picture rendered. The new check failed, and that is the one you want."></p>

This happened to a picture made for this README. One space was missing, so no browser could draw it. The check on it passed anyway.

**Try this on one of your own passing checks. There is nothing to install.** Paste it to your coding agent, in your project:

```text
Find the passing check in this project that you trust
least, and say why. Work only in a scratch copy or
isolated test fixture; do not edit the live project,
tracked files, or production data.
Introduce one fault the check ought to reject, run the
check against that scratch copy, and show me the exact
fault, command and result.
Leave the original files unchanged. If you cannot isolate
the test safely, stop and explain why.
```

If the check still passes, it was not protecting you from that fault. The [`vacuous-check`](skills/engineering/vacuous-check/SKILL.md) skill goes further: common ways a check passes when the work failed, and rules for writing one that fails when it should.

**More you can see before installing anything here:**

- **Does your check pass when there was nothing to check?** [Try it in the browser](https://mrbinnacle.github.io/skills/check-demo.html).
- **Did a skill help, or would the agent have managed anyway?** [Look at one recorded comparison](https://mrbinnacle.github.io/skills/skill-harness-demo.html) from [Skill Harness](https://github.com/MrBinnacle/skill-harness), a separate tool that runs the same task with a skill and without it.
- **You had a thought while the agent was working.** [See how Binnacle HUD keeps it](https://mrbinnacle.github.io/skills/hud.html) without sending it.
- **Claude Code shipped an update. Does it touch your code?** [Run one Python file](#raw-report-no-install) for a raw report, no install: the changes that mention names in your project, with file and line. We recommend [the skill's `just look`](#binnacle-advantage), which needs an install.
- **Your agent said "Done." Did it run the tests?** [Watch a guard send it back](#see-a-guard-fire) to run them, in Pi.

## What do you want to do?

- [Find the option you missed, or check whether an old decision still holds](#binnacle-discovery). Binnacle Discovery.
- [See which new releases touch your code, and put one to work](#binnacle-advantage). Binnacle Advantage.
- [Keep a thought while your agent works](#binnacle-hud-a-heads-up-display-for-claude-code-and-pi). Binnacle HUD.
- [Check work before accepting it](CATALOG.md#find-a-skill-by-task). Engineering skills, and [guards](#see-a-guard-fire) for Pi.
- [Carry work across sessions](CATALOG.md#boundaries-and-handoffs). Session handoff.
- [Set who decides when agents share work](skills/orchestration/README.md). Binnacle Orchestration, the `mrbinnacle-orchestration` plugin.
- [Diagnose why a skill or hook did not run](skills/meta/README.md). Binnacle Skill Diagnostics, the `mrbinnacle-meta` plugin.
- [Read Claude Code's notes on your phone](mods/tips-anywhere/README.md). Tips Anywhere, the `tips-anywhere` plugin, for Claude Code only (tried on an iPhone with a sample note; a real one is not yet verified there). Claude Code ships with those notes off; the linked page shows how to turn them on.

A skill is a method your agent follows, written in a Markdown file you can read first. A few also run scripts that come with them. A guard acts when your agent does something, such as finishing without a check. The HUD and Tips Anywhere add to the screen you work in. You can [install one set](#install) without the rest.

## Binnacle Discovery

**Find the option you missed, or check whether an old decision still holds.**

Two skills in the `binnacle-discovery` plugin:

- What Else? Discover overlooked possibilities, explanations and approaches. Try `/binnacle-discovery:what-else what could we do with what we already have?`
- Reconsider. Find out whether the reasons behind an existing decision still hold. Try `/binnacle-discovery:reconsider do we still need our custom runner?`

Invoke either skill when you need it, then ask in your own words. In Pi, use `/skill:what-else` or `/skill:reconsider`. Both run only when you call them.

To get them, run this at the prompt of a Claude Code terminal session, version 2.1.275 or later:

```text
/plugin install binnacle-discovery --marketplace https://github.com/MrBinnacle/skills.git
```

The [Pi package](#pi) includes them. For an older Claude Code, see [the install steps](#claude-code).

In one session, sub-agents took 46.9% of the cost, and the plan was to flag that as waste. What Else asked what else would produce the same number. Useful parallel work would, so the flag was dropped. Reconsider was used on a decision that trusted two guards to stop a kind of instruction. The same text went down six routes, and three let it through. Both methods were applied by hand, not by running the installed skills. Neither skill has been shown to beat asking a plain question. See the [What Else evidence](skills/discovery/what-else/EVIDENCE.md) and [Reconsider evidence](skills/discovery/reconsider/EVIDENCE.md) for host versions and test limits.

## Binnacle Advantage

**Your tools changed. See what that means for your work.**

Claude Code, Pi or a library you use ships an update, and the notes run to pages. Advantage shows which changes mention names in your own code. For a library, give it the address of the changelog. Then your agent helps you put the best one to work and check it.

**Start here:** Install the skill and ask it to "just look". It looks for changes in Claude Code that matter to your project and shows you where they might apply. If it finds none, it says so.

The skill comes with the engineering skills and needs Python 3.10 or newer. In Claude Code 2.1.275 or later, install them, run `/reload-plugins`, then ask:

```text
/plugin install mrbinnacle-engineering --marketplace https://github.com/MrBinnacle/skills.git
```

```text
/mrbinnacle-engineering:binnacle-advantage just look, since 2.1.332
```

**Start with the version you last looked at.** Advantage lists what changed after it. `2.1.332` in these examples works as written; change it if you know the version you last looked at.

`just look` leaves your project files alone. With the skill, your agent works with your files as it does in any session. To put a change to work, name a goal instead, such as `reduce my agent operating costs, since 2.1.332`. In Pi, the [package](#pi) includes the skill: `/skill:binnacle-advantage just look, since 1.9.1`, with a Pi version. For an older Claude Code, see [the install steps](#claude-code).

### Raw report, no install

**Raw report, no install:** lists the changes and any names that match your files. It doesn't judge whether they matter to you.

It is one Python file. It needs Python 3.10 or newer and an internet connection, and no account or AI model:

```sh
curl -fLO https://raw.githubusercontent.com/MrBinnacle/skills/v4.5.0/skills/engineering/binnacle-advantage/advantage.py
python3 advantage.py delta claude-code --since 2.1.332 --against path/to/your/project
```

Your record and a compressed copy of the documentation, a few megabytes, stay in `~/.agents/state/binnacle-advantage`. Deleting that folder removes those saved files from this computer, not from any backup. The record lists your file paths and line numbers.

In Windows PowerShell, type `curl.exe` for `curl` and `python` for `python3`.

The script downloads public release notes, documentation and announcements, and compares them with your files on your computer. It has no upload step.

### What to expect from either one

**An almost empty first list usually means no earlier version was given.** A first run without one starts from the version you have installed, so there is little left to show. Add an earlier version and run it again: you get the full list. If it says 0 identifier matches, it found no match in the files it could read. If it says 0 touch your code and some are named in your files, read those lines: your files use the name, but the report could not tell whether they get it from this tool. The report counts the files it skipped, by kind. The list of changes and dates is still there to read. After you close a round, the next run starts where that one stopped.

Advantage lists the changes that mention names in your code, with the file and line. For Claude Code it also reads the documentation and the maker's announcements, and lists what changes or ends on a date. When we ran it on Claude Code 2.1.352 to 2.1.356, the release notes did not say that the advisor tool starts turning off on January 5, 2027. The documentation did, and Advantage listed it. Each run also says what it could not check.

A match is a place to look, not proof that you are affected. We have not yet recorded a run that implemented and verified an improvement. The [Advantage evidence](skills/engineering/binnacle-advantage/EVIDENCE.md) says what was tested.

### Command examples

Use these commands in Claude Code. In Pi, replace everything before the skill name with `/skill:`, as in `/skill:what-else surprise me`.

```text
/binnacle-discovery:what-else surprise me
/binnacle-discovery:what-else what environments could we support?
/binnacle-discovery:what-else why does this keep happening?
/binnacle-discovery:what-else what could we build with what we already have?
/binnacle-discovery:what-else how else could we establish that this works?

/binnacle-discovery:reconsider why are we still doing this?
/binnacle-discovery:reconsider do we still need our custom runner?
/binnacle-discovery:reconsider our decision not to support Windows
/binnacle-discovery:reconsider the admission policy
/binnacle-discovery:reconsider given the latest release, does this constraint still make sense?
```

For Advantage, start with the version. The others follow on from that first look:

```text
/mrbinnacle-engineering:binnacle-advantage just look, since 2.1.332

/mrbinnacle-engineering:binnacle-advantage what can we now stop maintaining ourselves?
/mrbinnacle-engineering:binnacle-advantage apply the latest advancements across my active projects
/mrbinnacle-engineering:binnacle-advantage reduce my agent operating costs
/mrbinnacle-engineering:binnacle-advantage what can I now offer customers that I couldn't before?
```

## Binnacle HUD: a heads-up display for Claude Code and Pi

### A thought is not a prompt.

**Keep your thoughts. Choose what becomes context. See what surfaces.**

Your coding agent is working, and you have a thought. It does not need to become the next prompt. Binnacle HUD gives it a place beside the session.

Too early to send. Too good to forget. Keep a thought in the Log without starting another agent turn; revisit it when you are ready. In Claude Code, copy it into your next prompt.

### Tell Claude what matters for this session.

Not every instruction belongs in CLAUDE.md. Some principles are specific to the work in front of you. Memory gives those principles a place to live for the duration of a session.

- **You finally reproduced the bug:** "The failure only occurs before the service restarts. Preserve that state."
- **You're trying to ship, not redesign it again:** "Fix what would make this release fail a real user. Record everything else for later."
- **You've become the project coordinator:** "Treat my attention as the scarce resource. Resolve ordinary decisions yourself. Bring me only consequential choices, with a recommendation."

You see the exact lines and confirm them before Binnacle HUD adds them to the agent's instructions, and you can withdraw them. Your CLAUDE.md stays as it is. These are instructions, not controls: they don't block anything.

How you use it is up to you. At least now you have the option.

**[See how Binnacle HUD works](https://mrbinnacle.github.io/skills/hud.html)** | Install: [Claude Code](mods/binnacle-hud/README.md#install-the-mod) or [Pi](#pi) | Use: [Claude Code](mods/binnacle-hud/README.md) or [Pi](mechanisms/binnacle-hud/README.md#use)

<p><a href="https://mrbinnacle.github.io/skills/hud.html"><picture>
  <source media="(max-width: 767.98px) and (prefers-color-scheme: dark)" srcset="site/hud-lanes-dark-narrow.svg">
  <source media="(max-width: 767.98px)" srcset="site/hud-lanes-light-narrow.svg">
  <source media="(prefers-color-scheme: dark)" srcset="site/hud-lanes-dark.svg">
  <img alt="Three paths, side by side. Log: your thought goes into the Log, starts no turn, and is not sent by HUD. Memory: draft lines reach the agent's system instructions only after you confirm them. Heads-ups or Observer: a note comes from the session to the HUD, and each host's rule decides whether it goes back." src="site/hud-lanes-light.svg">
</picture></a></p>

A solid arrow is a step that can happen. A dashed arrow depends on a rule. The double box is a confirmation you answer. The horizontal line is where the agent's context begins. The arrows show what the HUD does. They do not show whether Claude can read Claude Code's Memory question. These are diagrams, not screenshots.

**Before you install it,** read [what the HUD sends and keeps](#what-binnacle-hud-sends-and-keeps). In Claude Code's terminal, the side panel needs fullscreen and a window at least 110 columns wide. The panel also works in the Claude Desktop app's Code tab, tested on Windows with v4.5.0. Click its buttons there: shortcut keys did not work when we tried two in v4.4.0. Claude Code offered no heads-ups in our tests there. In Claude Code, the heads-ups are off until you turn them on. Once they are on, a new install keeps them in the panel until you hand one to Claude; an install updated from a version before v4.5.0 gives them to Claude without asking, until you switch Auto-route OFF. In Pi, the observer makes extra calls to your model until you turn it off. If you used Pi with HUD v4.3.0 to v4.3.4, its saved notes can hold private `!!` output.

## See a guard fire

This one is for Pi. With Pi, Node.js and npm available in your terminal, clone the repository and run the demo from its root. It needs no API key and takes a few seconds.

```sh
git clone https://github.com/MrBinnacle/skills.git
cd skills
node mechanisms/verify-gate/demo.mjs
```

An agent is asked for a 10% discount and writes a bug. In the first run it says "Done." and settles with the bug. In the second run the guard requests a continuation; the scripted agent runs the tests and reports the failure. The agent's replies are scripted, so you see what the guard does and not what a model makes of it.

<p><picture>
  <source media="(prefers-color-scheme: dark)" srcset="mechanisms/verify-gate/demo-dark.svg">
  <img alt="Two runs of one coding task side by side. Without the verify-gate extension, the agent edits price.mjs, says it is done, and the project's tests fail afterwards. With it, the gate sends the agent back, the agent runs npm test, and it reports the failure." src="mechanisms/verify-gate/demo-light.svg" width="100%">
</picture></p>

The pictures are one run of that command, drawn by [`render-demo.mjs`](mechanisms/verify-gate/render-demo.mjs). Pi's agent loop, its edit and bash tools, npm test and the extension are real. The model's replies are scripted, so the demo needs Pi and no API key; this picture is from Pi 1.5.0. The demo has also run on Linux with Pi 1.11.0.

## Install

### Try one skill before installing the collection

Every skill starts with a Markdown file you can read first, listed by task in [the catalog](CATALOG.md#find-a-skill-by-task). Start with [`vacuous-check`](skills/engineering/vacuous-check/SKILL.md): read it, then ask your agent whether a check in your project can report success when the operation fails. Keep the review read-only until you decide whether to change the check.

The [Skills CLI](https://github.com/vercel-labs/skills/blob/v1.11.0/docs/commands.md#skills-use), version 1.11.0, can also print a ready-made prompt for just that skill:

```sh
npx skills@1.11.0 use MrBinnacle/skills@v4.5.0 --skill vacuous-check
```

It fetches the skill into a temporary directory and prints a prompt. It does not start an agent or install the collection. Read the prompt before giving it to an agent. That command was last run on 2026-12-23, on Linux, with the older v4.4.0 tag.

### Claude Code

These commands install all 11 engineering skills, `vacuous-check` and Binnacle Advantage among them. If you only want `vacuous-check`, [use that one alone](#try-one-skill-before-installing-the-collection).

Run these one at a time. Claude Code reads a paste of both as one malformed URL.

```text
/plugin marketplace add https://github.com/MrBinnacle/skills.git
```

```text
/plugin install mrbinnacle-engineering
```

For another set, put its name in the second command: `binnacle-discovery`, `mrbinnacle-orchestration` or `mrbinnacle-meta`. They appear after `/reload-plugins`. Binnacle Advantage, `im-up` and `im-down` run Python scripts, so they need Python 3.10 or newer on your computer.

The two mods need Claude Code 2.1.287 or later and have their own steps: [Binnacle HUD](mods/binnacle-hud/README.md#install-the-mod) and [Tips Anywhere](mods/tips-anywhere/README.md#install), which also needs your session open on your phone. If you install both `binnacle-hud` and `tips-anywhere`, update both to v4.5.0 or later: they then share a record of each note, so one does not send a note the other already handed over. With an older copy of either, Claude can get the same note twice.

**Already have it?** Installing again does not update a plugin: Claude Code says it is already installed and keeps the old version. In a shell, refresh the listing, then run the update line for each plugin you have, then restart Claude Code:

```sh
claude plugin marketplace update mrbinnacle-skills
claude plugin update mrbinnacle-engineering
claude plugin update mrbinnacle-orchestration
claude plugin update mrbinnacle-meta
claude plugin update binnacle-discovery
claude plugin update binnacle-hud
claude plugin update tips-anywhere
```

A plugin you have not installed yet, such as `binnacle-discovery`, installs normally after the first command.

`claude plugin details mrbinnacle-engineering` shows what a plugin adds to each session. `claude plugin uninstall mrbinnacle-engineering` removes it.

### Pi

[Pi](https://pi.dev) is a separate terminal coding agent.

```bash
pi install git:github.com/MrBinnacle/skills@v4.5.0
```

This installs the skills, the four guards and Binnacle HUD, whose observer makes extra calls to your model until you run `/hud observer off`. `pi list` confirms the install, and `pi remove` with the same source undoes it.

#### Try just the verification guard

If you only want Pi to request a check after an edit, you do not need the HUD, observer or skills from this package. Pi 1.7.0 supports selecting individual resources from a package. In a scratch project, merge the following package entry into `.pi/settings.json` (do not replace existing settings):

```json
{
  "packages": [
    {
      "source": "git:github.com/MrBinnacle/skills@v4.5.0",
      "extensions": ["mechanisms/verify-gate/index.ts"],
      "skills": [],
      "prompts": [],
      "themes": []
    }
  ]
}
```

Start Pi in that project, inspect the package selection with `pi config`, and review the project trust prompt before allowing its settings. Remove the entry to undo the selection. Resources from your other installed packages are unchanged; use a scratch profile if you need isolation from those too.

This recipe follows [Pi 1.7.0's documented package filters](https://github.com/earendil-works/pi/blob/v1.7.0/packages/coding-agent/docs/packages.md) and this release's manifest. With this filter, Pi 1.7.0 (Windows), 1.8.0 and 1.10.0 (Linux) each resolved only the verification guard in a scratch profile. Those runs used the older v4.4.0 tag. Removing the package entry cleared the selection. For an actual demonstration without model calls, use the [scripted guard demo](#see-a-guard-fire) above. The guard can request one continuation; it does not establish that the check is sufficient or that the work is correct.

## What Binnacle HUD sends and keeps

Claude Code ships with its heads-up notes off. If you [turn them on](mods/binnacle-hud/README.md#choose-where-heads-ups-go), the Auto-route switch in the panel decides where they go. OFF, the default for a new install, keeps each note until you hand it to Claude. ON gives them to Claude without asking you; an install updated from a version before v4.5.0 starts there. The checks behind the notes use your plan or API credit either way. In a Claude Code cloud session, the notes did not reach the mod. To read each note before Claude does, keep Auto-route OFF. In Pi, the HUD does not automatically forward notes in its default `panel` mode. The HUD omits saved note headlines from observer input and still checks exact repeats locally. A reworded repeat can still be raised, including in forward mode after the first note was dismissed. Unless you turn it off, Pi's observer makes extra calls to your session's model, which can use your provider's quota or credit. `/hud observer off` stops new reviews.

The Log and the Memory draft belong to one session, and a copy of a Pi session can keep both. In Pi, a Send lasts for one window, until its session starts again, and each window needs its own Send. While the HUD is loaded, it asks Pi to stop automatic cache refreshes. This does not change ordinary request caching or global settings. Another extension can override the decision, and a refresh already in flight cannot be recalled. This can increase the cost or latency of a later request. Pi saves the Log, Memory draft and notes in its session file. By default the agent's shell tool has the path to that file. The agent can read saved text into its requests; the observer can then read the resulting tool output. Forget does not erase earlier records. If you used v4.3.5 or earlier, Pi can send old Memory lines again when the HUD is removed or downgraded, so start a new session first. In Claude Code, a resumed session can keep sending Memory you approved earlier, and the HUD cannot list or withdraw it. To stop using it, first copy out any Log thoughts and Memory draft lines you want to keep. Then start a new session or run `/clear`. Either one gives you an empty HUD.

In released v4.4.0 on Claude Code 2.1.346 (Windows, scripted local gateway), kept Log thoughts were absent from the inspected request bodies and files under the test config folder. That is not a privacy guarantee: other versions, the phone and automatic compaction with a kept thought were not covered. Memory status reports prompt assembly, not delivery; in one test all six request attempts were rejected. Replaced and withdrawn Memory can remain in the transcript. A resumed or background-forked session can still send old approved Memory. In a live v4.4.0 test on 2.1.348, text typed right after removing a Memory line could go to Claude's prompt. Since v4.5.0, the cursor goes to the HUD field after a removal, so that text stays in the HUD. A stray key on the HUD's actions, and text typed after a copy to the prompt or a Send or Withdraw dialog, still go to Claude's prompt. See [the host-specific limits](https://mrbinnacle.github.io/skills/hud.html#memory).

**If you used Pi with HUD v4.3.0 to v4.3.4,** its saved notes can hold private `!!` output. That text can still reach a model through session history, a file read, or note forwarding. Earlier HUD versions also replayed saved headlines directly to the observer. Updating does not remove that text. Pi's `context_edit` is not a verified privacy control either. Read [the limits](mechanisms/binnacle-hud/README.md#when-a-note-reaches-the-agent) before you continue an old session or send its notes.

## What is here

| | What it does | Runs in |
|---|---|---|
| [`verify-gate`](mechanisms/verify-gate/) | Prompts Pi once to check observed edits before settling. | Pi |
| [`eol-guard`](mechanisms/eol-guard/) | Tells the agent when it has converted a file's line endings. | Pi |
| [`reviewer`](mechanisms/reviewer/) | Reviews a diff in a fresh read-only session. Type `/review` and what the change should do. | Pi |
| [`session-packet`](mechanisms/session-packet/) | Hands a session's state to the next one. | Pi |
| [`binnacle-hud`](mechanisms/binnacle-hud/) | A panel for your thoughts, confirmed Memory and session observations. Send an open observer note yourself, or enable `forward` mode for eligible automatic delivery. | Pi |
| [`binnacle-hud`](mods/binnacle-hud/README.md) | A side panel for your thoughts, confirmed Memory and Claude Code's built-in heads-ups. Copy a thought into your next prompt, and choose whether heads-ups go to Claude. | Claude Code |
| [`tips-anywhere`](mods/tips-anywhere/README.md) | Brings Claude Code's "You should know" notes to the phone app (tried on an iPhone with a sample note; a real one is not yet verified there). | Claude Code |
| [Find a skill by task](CATALOG.md#find-a-skill-by-task) | False success checks, deployment verification, subagent research, session handoffs and more. | See each skill's page. |

[mechanisms/](mechanisms/README.md) says what each guard fires on. Each mod's README says what it keeps and what it sends.

## Contribute

If your agent keeps making a mistake that nothing here covers, [open an issue](https://github.com/MrBinnacle/skills/issues/new) and say what happened. Fixes and new guards are welcome as pull requests. Report a security problem through [the private form](https://github.com/MrBinnacle/skills/security/advisories/new), not a public issue.

## How we admit, test and retire skills

[ADMISSION.md](ADMISSION.md) is the rule for which skills get in, and [RETIRED.md](RETIRED.md) lists the ones that left. The [runtime delivery matrix](docs/product/runtime-delivery-matrix.md) records which installs were checked, on what, and when. The [changelog](CHANGELOG.md) says what each version changed.

## License

[MIT](LICENSE).

Independent project, not affiliated with or endorsed by Anthropic. Claude and Claude Code are Anthropic's trademarks.
