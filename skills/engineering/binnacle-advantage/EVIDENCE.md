# EVIDENCE — binnacle-advantage

Provenance record per the collection's evidence convention (see CATALOG.md →
"Evidence records"). Fields are honest by construction: UNMEASURED means exactly that.

| Field | Value |
|---|---|
| **Origin** | DESIGNED 2026-12-16. Built to get value out of tool updates, not after an incident. It began as an instruction-only draft the same day. The first run by hand showed that finding which changes touch the user's code was the slow part, so that part became `advantage.py`. |
| **Contribution** | After a tool updates, a person can see which changes touch their own code and pick up where the last look ended. Seen 2026-12-16: on the maintainer's Pi extensions, Pi 1.8.0 to 1.10.0, 42 changes, 5 naming something in that code, each with file and line. The run covered finding the changes. It did not cover a model carrying one through to a finished improvement. |
| **Occasions counted** | 0 — this card rests on no counted failure. Its case is the Contribution row. |
| **Dispatches recorded** | No recorded dispatch, measured 2026-12-16. The card is new, and the platform counter has not been read for it. |
| **Validated against** | `test_advantage.py`, 16 cases, all passing in an independent run on Linux with Python 3.13.5 (2026-12-16). Loading was checked 2026-12-16 in Pi 1.8.0, Pi 1.10.0 and Claude Code 2.1.350 with a stand-in model: called by name, the instructions and the typed request reached the model; on an unrelated prompt, neither did. Not tested: Codex, Windows, or a live model. |
| **Screen result** | UNMEASURED (mechanical_vacuous). No with-and-without run exists. |
| **Paired verdict** | UNMEASURED (mechanical_vacuous). No claim is made that this beats asking the agent directly. |
| **Evidence scope** | UNMEASURED (mechanical_vacuous) — no receipt. |
| **Applicability scope** | For: a person who builds on a tool with a versioned changelog and wants to know what an update makes possible for their own work. Not established for: changelogs without version headings, or a measured gain over asking the agent directly. |
| **Standing cost** | Zero standing context cost. Ships `disable-model-invocation: true`, so it is human-invoked and its description never sits in the model's always-on context. |
| **Re-screen trigger** | An agent ships a native command that compares its own update with the user's code and remembers where it stopped. Or 90 days pass without anyone calling this card. |

## Recorded runs shown on the site

The two runs on `site/index.html` reproduce from public inputs. Reproduced 2026-12-21 on Linux, Python 3.11, with `advantage.py` from commit c403ed63cf1a999632252d1610cdfe4a90f3b9f7 (sha256 `7e184a3005e202273aa8692b049ca044f0648f0a7fb328036c2b7a36464c4968`) and an empty state folder.

**Claude Code, 2.1.332 to 2.1.351, against this repository's `mods/` at c403ed6.** Changelog: `https://raw.githubusercontent.com/anthropics/claude-code/main/CHANGELOG.md`, cut to the headings at or below 2.1.351 and saved as `cl-to-2.1.351.md` (sha256 `5c4992c8ef47c4075d9abef75ed2fd8e79183cc8d22696c8226fb6811dbaea4c`).

    python3 advantage.py delta claude-code --since 2.1.332 --against mods --changelog cl-to-2.1.351.md --installed 2.1.351

Result: 1756 changes, 0 already settled, 10 touch your code, 198 more about what you build (mod, plugin). The 2.1.334 `autoFocus` change (a20ad72) is among the 10, as the page shows.

**Pi, 1.9.1 to 1.10.0, against the one-line `mine/brief.ts` the page prints.** Changelog: `https://raw.githubusercontent.com/earendil-works/pi/main/packages/coding-agent/CHANGELOG.md`, cut to the headings at or below 1.10.0 and saved as `pi-to-1.10.0.md` (sha256 `869707e598b066f8c6d195333582b29a2e73ef224c8f12cac998ab54c30a2570`).

    python3 advantage.py delta pi --since 1.9.1 --against mine --changelog pi-to-1.10.0.md --installed 1.10.0

Result: 15 changes, 0 already settled, 1 touches your code (c5120ec: `before_agent_start`, `getSystemPrompt`, `systemPrompt`, each at `mine/brief.ts:1`).

The cut matters: an uncut changelog fetched later holds newer releases, so its counts are larger. Cut at the same heading and the counts match.

The page's builder, layout and overflow fixes are checked by `scripts/test_site_pages.js` (34 checks; needs Node and Playwright).
