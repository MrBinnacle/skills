<p>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/banner-dark.svg">
    <img alt="skills" src="assets/banner-light.svg" width="620">
  </picture>
</p>

# MRBINNACLE / skills

Less prompting. Better plumbing.

Tools for thinking and working with coding agents.

Explore possibilities you haven't considered. Reconsider decisions when circumstances change. Put new technological capabilities to work. Keep your thoughts separate from the agent's execution, and check the work before calling it done.

Built from real work with coding agents, for use in real projects.

Choose what you want to accomplish.

- [Think beyond the current approach](#binnacle-discovery). Binnacle Discovery.
- [Put newly released capabilities to work](#binnacle-advantage). Binnacle Advantage.
- [Keep a thought while your agent works](https://mrbinnacle.github.io/skills/hud.html). Binnacle HUD.
- [Check work before accepting it](#see-a-guard-fire). Engineering cards and guards.
- [Carry work across sessions](CATALOG.md#boundaries-and-handoffs). Session handoff.
- [Set who decides when agents share work](skills/orchestration/README.md). Binnacle Orchestration, the `mrbinnacle-orchestration` plugin.
- [Find out why a skill or hook never runs](skills/meta/README.md). Binnacle Skill Diagnostics, the `mrbinnacle-meta` plugin.
- [Read Claude Code's notes on your phone](mods/tips-anywhere/README.md). Tips Anywhere, the `tips-anywhere` plugin, for Claude Code only. Claude Code ships with those notes off; the linked page shows how to turn them on.

Skills provide reusable methods. Guards respond to agent events. Interface extensions change how you work alongside the agent.

## Binnacle Discovery

**Explore what you haven't considered.**

Two skills in the `binnacle-discovery` plugin:

- What Else? Discover overlooked possibilities, explanations and approaches. Try `/binnacle-discovery:what-else what could we do with what we already have?`
- Reconsider. Find out whether the reasons behind an existing decision still hold. Try `/binnacle-discovery:reconsider do we still need our custom runner?`

Invoke either skill when you need it, then ask in your own words. In Pi, use `/skill:what-else` or `/skill:reconsider`. Both are explicitly invoked, not always-on instructions.

To get them, run this at the prompt of a Claude Code terminal session, version 2.1.275 or later:

```text
/plugin install binnacle-discovery --marketplace https://github.com/MrBinnacle/skills.git
```

The [Pi package](#pi) includes them. For an older Claude Code, see [the install steps](#claude-code).

The What Else method helped drop an unsupported cost-waste flag. Reconsider narrowed a claim about guard coverage. Both methods were applied by hand. Neither skill has demonstrated superiority to asking a plain question. See the [What Else evidence](skills/discovery/what-else/EVIDENCE.md) and [Reconsider evidence](skills/discovery/reconsider/EVIDENCE.md) for host versions and test limits.

## Binnacle Advantage

**Your tools changed. See what that means for your work.**

Start with a new release or technological advancement. Investigate what changed, identify what matters to your projects, and ask your agent to implement and verify useful improvements within your authorized environment.

The objective is to get something working better than before.

Try `/mrbinnacle-engineering:binnacle-advantage the latest Pi update` in Claude Code or `/skill:binnacle-advantage the latest Pi update` in Pi. In an initial trial, its engine found changelog entries that mentioned names in the maintainer’s code. We have not yet recorded a run that implemented and verified an improvement. The [Advantage evidence](skills/engineering/binnacle-advantage/EVIDENCE.md) records the changelog trial and its limits.

It comes with the engineering cards:

```text
/plugin install mrbinnacle-engineering --marketplace https://github.com/MrBinnacle/skills.git
```

The [Pi package](#pi) includes it. For an older Claude Code, see [the install steps](#claude-code).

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

/mrbinnacle-engineering:binnacle-advantage the latest Pi update
/mrbinnacle-engineering:binnacle-advantage what can we now stop maintaining ourselves?
/mrbinnacle-engineering:binnacle-advantage apply the latest advancements across my active projects
/mrbinnacle-engineering:binnacle-advantage reduce my agent operating costs
/mrbinnacle-engineering:binnacle-advantage what can I now offer customers that I couldn't before?
```

## Binnacle HUD: a heads-up display for Claude Code and Pi

### A thought is not a prompt.

**Keep your thoughts. Choose what becomes context. See what surfaces.**

Your coding agent is working, and you have a thought. It does not need to become the next prompt. Binnacle HUD gives it a place beside the session.

Too early to send. Too good to forget. Keep a thought in the Log without starting another agent turn; revisit it later and decide whether to send confirmed Memory.

**[See how Binnacle HUD works](https://mrbinnacle.github.io/skills/hud.html)** | Install: [Claude Code](mods/binnacle-hud/README.md#install-the-mod) or [Pi](#pi) | Use: [Claude Code](mods/binnacle-hud/README.md) or [Pi](mechanisms/binnacle-hud/README.md#use)

<p><a href="https://mrbinnacle.github.io/skills/hud.html"><picture>
  <source media="(max-width: 767.98px) and (prefers-color-scheme: dark)" srcset="site/hud-lanes-dark-narrow.svg">
  <source media="(max-width: 767.98px)" srcset="site/hud-lanes-light-narrow.svg">
  <source media="(prefers-color-scheme: dark)" srcset="site/hud-lanes-dark.svg">
  <img alt="Three paths, side by side. Log: your thought goes into the Log, starts no turn, and is not sent by HUD. Memory: draft lines reach the agent's system instructions only after you confirm them. Heads-ups or Observer: a note comes from the session to the HUD, and each host's rule decides whether it goes back." src="site/hud-lanes-light.svg">
</picture></a></p>

A solid arrow is a step that can happen. A dashed arrow depends on a rule. The double box is a confirmation you answer. The horizontal line is where the agent's context begins. The arrows show what the HUD does. They do not show whether Claude can read Claude Code's Memory question. These are diagrams, not screenshots.

In Claude Code, the mod gives heads-ups to Claude automatically and has no setting to stop that. If you would rather read each note before Claude does, do not install this version. In Pi, the HUD does not automatically forward notes in its default `panel` mode. The HUD omits saved note headlines from observer input and still checks exact repeats locally. A reworded repeat can still be raised, including in forward mode after the first note was dismissed. Unless you turn it off, Pi's observer makes extra calls to your session's model, which can use your provider's quota or credit. `/hud observer off` stops new reviews.

The Log and the Memory draft belong to one session, and a copy of a Pi session can keep both. In Pi, a Send lasts for one window, until its session starts again, and each window needs its own Send. While the v4.4.0 HUD is loaded, it asks Pi to stop automatic cache refreshes. This does not change ordinary request caching or global settings. Another extension can override the decision, and a refresh already in flight cannot be recalled. This can increase the cost or latency of a later request. Pi saves the Log, Memory draft and notes in its session file. By default the agent's shell tool has the path to that file. The agent can read saved text into its requests; the observer can then read the resulting tool output. Forget does not erase earlier records. If you used v4.3.5 or earlier, Pi can send old Memory lines again when the HUD is removed or downgraded, so start a new session first. In Claude Code, a resumed session can keep sending Memory you approved earlier, and the HUD cannot list or withdraw it. To stop using it, start a new session or run `/clear`.

In released v4.4.0 on Claude Code 2.1.346 (Windows, scripted local gateway), kept Log thoughts were absent from the inspected request bodies and files under the test config folder. That is not a privacy guarantee: other versions, the phone and automatic compaction with a kept thought were not covered. Memory status reports prompt assembly, not delivery; in one test all six request attempts were rejected. Replaced and withdrawn Memory can remain in the transcript. A resumed or background-forked session can still send old approved Memory. In a live v4.4.0 test on 2.1.348, text typed right after removing a Memory line could go to Claude's prompt. Since v4.5.0, the cursor goes to the HUD field after a removal, so that text stays in the HUD. A stray key on the HUD's actions, and text typed after a Send or Withdraw dialog, still go to Claude's prompt. See [the host-specific limits](https://mrbinnacle.github.io/skills/hud.html#memory).

**If you used Pi with HUD v4.3.0 to v4.3.4,** its saved notes can hold private `!!` output. That text can still reach a model through session history, a file read, or note forwarding. Earlier HUD versions also replayed saved headlines directly to the observer. Updating does not remove that text. Pi's `context_edit` is not a verified privacy control either. Read [the limits](mechanisms/binnacle-hud/README.md#when-a-note-reaches-the-agent) before you continue an old session or send its notes.

## See a guard fire

With Pi, Node.js and npm available in your terminal, clone the repository and run the demo from its root. It needs no API key and takes a few seconds.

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

Start with [Detect false success checks (`vacuous-check`)](https://github.com/MrBinnacle/skills/blob/v4.5.0/skills/engineering/vacuous-check/SKILL.md). Read the card, then use its method on a check in your own project: can the check report success when the operation fails? Ask your coding agent to trace the check and identify one input that should fail. Keep the review read-only until you decide whether to change the check.

If you use the [Skills CLI](https://github.com/vercel-labs/skills/blob/v1.11.0/docs/commands.md#skills-use), version 1.11.0 documents a way to prepare a prompt for just that card:

```sh
npx skills@1.11.0 use MrBinnacle/skills@v4.5.0 --skill vacuous-check
```

The command fetches the card into a temporary directory and prints a prompt. It does not start an agent or install the collection. Read the prompt before giving it to an agent. No Binnacle code or paid model call is needed to read the card directly. This command ran on Linux on 2026-12-22 and printed the card's prompt.

### Claude Code

These commands install the engineering cards, including Binnacle Advantage. For Binnacle Discovery, put `binnacle-discovery` in the second command. For Binnacle HUD alone, use [its install steps](mods/binnacle-hud/README.md#install-the-mod).

Run these one at a time. Claude Code reads a paste of both as one malformed URL.

```text
/plugin marketplace add https://github.com/MrBinnacle/skills.git
```

```text
/plugin install mrbinnacle-engineering
```

Install `binnacle-discovery`, `mrbinnacle-orchestration` and `mrbinnacle-meta` the same way if you want them. They appear after `/reload-plugins`. Binnacle Advantage, `im-up` and `im-down` run Python scripts, so they need Python 3.10 or newer on your computer.

The two mods need Claude Code 2.1.287 or later and have their own steps: [Binnacle HUD](mods/binnacle-hud/README.md#install-the-mod) and [Tips Anywhere](mods/tips-anywhere/README.md#install), which also needs your session open on your phone. If you install both `binnacle-hud` and `tips-anywhere`, do not choose **Hand to Claude** on the phone: Claude can get the note twice.

**Already have it?** Installing again does not update a plugin: Claude Code says it is already installed and keeps the old version. In a shell, refresh the listing, then update each plugin you installed, then restart Claude Code:

```sh
claude plugin marketplace update mrbinnacle-skills
claude plugin update mrbinnacle-engineering
```

A plugin you have not installed yet, such as `binnacle-discovery`, installs normally after the first command.

`claude plugin details mrbinnacle-engineering` shows what a plugin adds to each session. `claude plugin uninstall mrbinnacle-engineering` removes it.

### Pi

[Pi](https://pi.dev) is a separate terminal coding agent.

```bash
pi install git:github.com/MrBinnacle/skills@v4.4.0
```

This installs the cards, the four guards and the Binnacle HUD. `pi list` confirms the install, and `pi remove` with the same source undoes it.

#### Try just the verification guard

If you only want Pi to request a check after an edit, you do not need the HUD, observer or other cards from this package. Pi 1.7.0 supports selecting individual resources from a package. In a scratch project, merge the following package entry into `.pi/settings.json` (do not replace existing settings):

```json
{
  "packages": [
    {
      "source": "git:github.com/MrBinnacle/skills@v4.4.0",
      "extensions": ["mechanisms/verify-gate/index.ts"],
      "skills": [],
      "prompts": [],
      "themes": []
    }
  ]
}
```

Start Pi in that project, inspect the package selection with `pi config`, and review the project trust prompt before allowing its settings. Remove the entry to undo the selection. Resources from your other installed packages are unchanged; use a scratch profile if you need isolation from those too.

This recipe follows [Pi 1.7.0's documented package filters](https://github.com/earendil-works/pi/blob/v1.7.0/packages/coding-agent/docs/packages.md) and this release's manifest. With this filter, Pi 1.7.0 (Windows), 1.8.0 and 1.10.0 (Linux) each resolved only the verification guard from v4.4.0 in a scratch profile. Removing the package entry cleared the selection. For an actual demonstration without model calls, use the [scripted guard demo](#see-a-guard-fire) above. The guard can request one continuation; it does not establish that the check is sufficient or that the work is correct.

## What is here

| | What it does | Runs in |
|---|---|---|
| [`verify-gate`](mechanisms/verify-gate/) | Prompts Pi once to check observed edits before settling. | Pi |
| [`eol-guard`](mechanisms/eol-guard/) | Tells the agent when it has converted a file's line endings. | Pi |
| [`reviewer`](mechanisms/reviewer/) | Reviews a diff in a fresh read-only session. Type `/review` and what the change should do. | Pi |
| [`session-packet`](mechanisms/session-packet/) | Hands a session's state to the next one. | Pi |
| [`binnacle-hud`](mechanisms/binnacle-hud/) | A panel for your thoughts, confirmed Memory and session observations. Send an open observer note yourself, or enable `forward` mode for eligible automatic delivery. | Pi |
| [`binnacle-hud`](mods/binnacle-hud/README.md) | A side panel for your thoughts, confirmed Memory and Claude Code's built-in heads-ups, with automatic note routing. | Claude Code |
| [`tips-anywhere`](mods/tips-anywhere/README.md) | Brings Claude Code's "You should know" notes to the phone app. | Claude Code |
| [Find a skill by task](CATALOG.md#find-a-skill-by-task) | False success checks, deployment verification, subagent research, session handoffs and more. | See each card's host and invocation requirements. |

[mechanisms/](mechanisms/README.md) says what each guard fires on. Each mod's README says what it keeps and what it sends.

## Contribute

If your agent keeps making a mistake that nothing here covers, [open an issue](https://github.com/MrBinnacle/skills/issues/new) and say what happened. Fixes and new guards are welcome as pull requests. Report a security problem through [the private form](https://github.com/MrBinnacle/skills/security/advisories/new), not a public issue.

## How it is kept

[ADMISSION.md](ADMISSION.md) is the rule for which cards get in, and [RETIRED.md](RETIRED.md) lists the ones that left. The [runtime delivery matrix](docs/product/runtime-delivery-matrix.md) records which installs were checked, on what, and when. The [changelog](CHANGELOG.md) says what each version changed.

## License

[MIT](LICENSE).
