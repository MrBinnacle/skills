# EVIDENCE — binnacle-advantage

Provenance record per the collection's evidence convention (see CATALOG.md →
"Evidence records"). Fields are honest by construction: UNMEASURED means exactly that.

| Field | Value |
|---|---|
| **Origin** | DESIGNED 2026-12-16. Built to get value out of tool updates, not after an incident. It began as an instruction-only draft the same day. The first run by hand showed that finding which changes touch the user's code was the slow part, so that part became `advantage.py`. |
| **Contribution** | After a tool updates, a person can see which changes touch their own code and pick up where the last look ended. Seen 2026-12-16: on the maintainer's Pi extensions, Pi 1.8.0 to 1.10.0, 42 changes, 5 naming something in that code, each with file and line. The run covered finding the changes. It did not cover a model carrying one through to a finished improvement. Seen 2026-12-23, Claude Code 2.1.352 to 2.1.356: the release notes held 299 changes and did not say that the advisor tool turns off on January 5, 2027. Reading the documentation as well found that. The same day, with every separate statement kept, the run listed 28 documentation lines on a day still ahead, several of them about the same day, and 11 naming something the notes leave out. |
| **Occasions counted** | 0 — this card rests on no counted failure. Its case is the Contribution row. |
| **Dispatches recorded** | No recorded dispatch, measured 2026-12-16. The card is new, and the platform counter has not been read for it. |
| **Validated against** | `test_advantage.py`, 100 cases, passing on Linux with Python 3.13 on 2026-12-27. The checks in the rest of this row were made on 2026-12-23, when it held 57 cases, unless a date says otherwise. Of those 57, 36 fail on the engine as it stood at `e9b3ba2`, and each of 34 deliberate breakages of the newer behaviour makes at least one fail. An independent review the same day reproduced five defects that the 43 cases of an earlier draft (`1d4a37e`) had passed: a second event on the same page and day was lost, a changed command counted as unchanged, a removed name was still reported, documentation missed in a closed round was never read, and reopening a change rewrote its history. All five are fixed, and 17 of the 57 cases fail on that draft. One case pair comes from a real false alarm: a repository that still used a tool, and the same repository after it had replaced it. The first 9 also passed with Python 3.10 on 2026-12-16. Loading was checked 2026-12-16 in Pi 1.8.0, Pi 1.10.0 and Claude Code 2.1.350 with a stand-in model: called by name, the instructions and the typed request reached the model; on an unrelated prompt, neither did. Not tested: Codex, Windows, or a live model. |
| **Screen result** | UNMEASURED (mechanical_vacuous). No with-and-without run exists. |
| **Paired verdict** | UNMEASURED (mechanical_vacuous). No claim is made that this beats asking the agent directly. |
| **Evidence scope** | UNMEASURED (mechanical_vacuous) — no receipt. |
| **Applicability scope** | For: a person who builds on a tool with a versioned changelog and wants to know what an update makes possible for their own work. Not established for: changelogs without version headings, or a measured gain over asking the agent directly. |
| **Standing cost** | Zero standing context cost. Ships `disable-model-invocation: true`, so it is human-invoked and its description never sits in the model's always-on context. |
| **Re-screen trigger** | An agent ships a native command that compares its own update with the user's code and remembers where it stopped. Or 90 days pass without anyone calling this card. |

## "Just look" runs

On 2026-12-25, six runs of the skill's `just look` on two unusually well-documented repositories each led with a change that applied, five different ones in all. None came back empty, so what the skill says when nothing applies is untested. Six runs are not a success rate.

## Recorded runs shown on the site

The two runs on `site/index.html` reproduce from public inputs. Recorded 2026-12-27 on Linux, Python 3.13, with the `advantage.py` of v4.5.0 (sha256 `13d413650c73a9510e16ed25a09910b3ba6c165f07989b2047fe46b322921c4b`) and an empty state folder.

**Claude Code, 2.1.332 to 2.1.351, against this repository's `mods/` at c403ed6.** Changelog: `https://raw.githubusercontent.com/anthropics/claude-code/main/CHANGELOG.md`, cut to its title line plus the headings at or below 2.1.351, and saved as `cl-to-2.1.351.md` (sha256 `5c4992c8ef47c4075d9abef75ed2fd8e79183cc8d22696c8226fb6811dbaea4c`).

    python3 advantage.py delta claude-code --since 2.1.332 --against mods --changelog cl-to-2.1.351.md --installed 2.1.351 --docs none --news none

Result: 1756 changes, 0 already settled, 20 touch your code, 193 more about what you build (mod, plugin). The 2.1.334 `autoFocus` change (a20ad72aefc1) is among the 20, as the page shows. Ten of the 20 match a command-line flag such as `--plugin-dir`, which the version recorded on 2026-12-23 did not search for; it gave 10 and 198.

**Pi, 1.9.1 to 1.10.0, against the one-line `mine/brief.ts` the page prints.** Changelog: `https://raw.githubusercontent.com/earendil-works/pi/main/packages/coding-agent/CHANGELOG.md`, cut to its title line plus the headings at or below 1.10.0, and saved as `pi-to-1.10.0.md` (sha256 `869707e598b066f8c6d195333582b29a2e73ef224c8f12cac998ab54c30a2570`).

    python3 advantage.py delta pi --since 1.9.1 --against mine --changelog pi-to-1.10.0.md --installed 1.10.0 --docs none --news none

Result: 15 changes, 0 already settled, 1 touches your code (c5120ec692f9: `before_agent_start`, `getSystemPrompt`, `systemPrompt`, each at `mine/brief.ts:1`).

`--docs none --news none` keeps the runs repeatable: the documentation and announcements change from day to day. An ordinary run reads them too, and prints NOT CHECKED for each one it does not read. The tool prints full paths; the page shortens them.

The cut matters: an uncut changelog fetched later holds newer releases, so its counts are larger. Cut at the same heading and the counts match.

The page's builder, layout and overflow fixes are checked by `scripts/test_site_pages.js` (104 checks; needs Node and Playwright).
