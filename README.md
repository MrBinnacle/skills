<p>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/banner-dark.svg">
    <img alt="skills" src="assets/banner-light.svg" width="620">
  </picture>
</p>

# MRBINNACLE / skills

Less prompting. Better plumbing.

The agent says "Done." It never ran the tests.<br>
The check passed. It could not have failed.<br>
The deploy went out. The page still serves the old build.

Each of these happened in real work with a coding agent. This repository is what got built in response.

- **Guards** are code that runs on the agent's action, so nothing depends on the agent remembering an instruction.
- **Cards** are instructions an agent loads for one specific mistake.
- **Mods** add to Claude Code's own interface.

## See a guard fire

With Pi installed, clone the repository and run the demo from its root. It needs no API key and takes a few seconds.

```sh
git clone https://github.com/MrBinnacle/skills.git
cd skills
node mechanisms/verify-gate/demo.mjs
```

An agent is asked for a 10% discount and writes a bug. In the first run it says "Done." and the bug ships. In the second run the guard sends it back to run the tests, and it reports the failure. The agent's replies are scripted, so you see what the guard does and not what a model makes of it.

<p><picture>
  <source media="(prefers-color-scheme: dark)" srcset="mechanisms/verify-gate/demo-dark.svg">
  <img alt="Two runs of one coding task side by side. Without the verify-gate extension, the agent edits price.mjs, says it is done, and the project's tests fail afterwards. With it, the gate sends the agent back, the agent runs npm test, and it reports the failure." src="mechanisms/verify-gate/demo-light.svg" width="100%">
</picture></p>

The pictures are one run of that command, drawn by [`render-demo.mjs`](mechanisms/verify-gate/render-demo.mjs). Pi's agent loop, its edit and bash tools, npm test and the extension are real. The model's replies are scripted, so the demo needs Pi and no API key; this picture is from Pi 1.5.0. It has run on Windows only.

## Install

### Claude Code

Run these one at a time. Claude Code reads a paste of both as one malformed URL.

```text
/plugin marketplace add https://github.com/MrBinnacle/skills.git
```

```text
/plugin install mrbinnacle-engineering
```

Install `mrbinnacle-orchestration`, `mrbinnacle-meta`, `binnacle-hud` and `tips-anywhere` the same way if you want them. They appear after `/reload-plugins`.

`claude plugin details mrbinnacle-engineering` shows what a plugin adds to each session. `claude plugin uninstall mrbinnacle-engineering` removes it.

### Pi

```bash
pi install git:github.com/MrBinnacle/skills@v4.3.4
```

This installs the cards, the four guards and the Binnacle HUD. `pi list` confirms the install, and `pi remove` with the same source undoes it.

## What is here

| | What it does | Runs in |
|---|---|---|
| [`verify-gate`](mechanisms/verify-gate/) | Sends a run that edited files back to run a check before it finishes. | Pi |
| [`eol-guard`](mechanisms/eol-guard/) | Tells the agent when it has converted a file's line endings. | Pi |
| [`reviewer`](mechanisms/reviewer/) | Reviews a diff in a fresh read-only session. | Pi |
| [`session-packet`](mechanisms/session-packet/) | Hands a session's state to the next one. | Pi |
| [`binnacle-hud`](mechanisms/binnacle-hud/) | A panel for your thoughts, confirmed Memory and session observations. Send an open observer note yourself, or enable `forward` mode for eligible automatic delivery. | Pi |
| [`binnacle-hud`](mods/binnacle-hud/README.md) | A side panel for your thoughts, confirmed Memory and Claude Code's built-in heads-ups, with automatic note routing. | Claude Code |
| [`tips-anywhere`](mods/tips-anywhere/README.md) | Brings Claude Code's "You should know" notes to the phone app. | Claude Code |
| [Cards](CATALOG.md) | A card for each mistake, grouped by subject. | Claude Code, Pi |

[mechanisms/](mechanisms/README.md) says what each guard fires on. Each mod's README says what it keeps and what it sends.

## Contribute

If your agent keeps making a mistake that nothing here covers, [open an issue](https://github.com/MrBinnacle/skills/issues/new) and say what happened. Fixes and new guards are welcome as pull requests. Report a security problem through [the private form](https://github.com/MrBinnacle/skills/security/advisories/new), not a public issue.

## How it is kept

[ADMISSION.md](ADMISSION.md) is the rule for which cards get in, and [RETIRED.md](RETIRED.md) lists the ones that left. The [runtime delivery matrix](docs/product/runtime-delivery-matrix.md) records which installs were checked, on what, and when. The [changelog](CHANGELOG.md) says what each version changed.

## License

[MIT](LICENSE).
