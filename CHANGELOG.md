# Changelog

All notable changes to the collection. A release is a delivery event: changed cards reach
installed users when a version is released, not on every merge to `main`. See
[ADR 0002](docs/adr/0002-a-release-is-a-delivery-event.md) for what a version promises.

## v4.5.0 - 2026-12-28

### Minor Changes

- [#792](https://github.com/MrBinnacle/skills/pull/792) - The collection now admits skills on what they help a person accomplish, not only on a mistake they prevent. `ADMISSION.md` states the question, and ADR 0010 records the change. A card that rests on no failure counts zero occasions, says what it contributes and where that was seen, and runs only when you call it.
  
  New plugin, `binnacle-discovery`, with two cards. `what-else` looks for what the current framing misses. `reconsider` checks whether the reasons behind a decision still hold.
  
  New card, `binnacle-advantage`: after your coding agent or a library ships something new, it shows which changes touch your own code, helps you put the best one to work, and starts next time where you stopped. For Claude Code it also reads the documentation and the maker's announcements, shows what the release notes leave out, what was reworded since you last looked and what changes on a coming date, and says what it did not check.
  
  The six plugins include icon artwork.
- [#792](https://github.com/MrBinnacle/skills/pull/792) - `binnacle-advantage`: how it reads release notes. `mark rest` leaves open every change that is marked as breaking in any common way, every entry that says in a usual way that something is removed, dropped, reverted, deprecated or no longer supported, and everything your own files name. An entry that the notes print twice, once under a breaking heading, is one change and stays open. The list includes notes written as plain paragraphs, with indented bullets or under any heading size, and it names a release with no readable notes. A release can be named by two numbers, such as `## 2.0`. When a heading such as `## 5.3` or `## Tool 5.3` inside `# 5.0` may be a later release or only a part of 5.0, what stands under it is listed, and the baseline waits until you decide each one. Changes above the first release, such as `## Unreleased`, are named as not checked. A code block in the notes does not hide the changes after it. Shutdown dates such as 2027-01-31, 01/31/2027 and Jan 31, 2027 are found, the same dated sentence under two headings counts as two, and an error or sign-in page does not count as documentation read, also when it is ordinary text: the open changes and the last good reading stay, and `--accept-docs` accepts a page that really was rewritten. `--against` can be given more than once; an option that takes one value, such as `--docs`, is refused when it is given twice. A command-line flag is matched to the tool it is passed to; a flag that could belong to another tool is listed as named in your files, not as a change that touches your code. A hyphenated setting name such as `allowed-tools` is searched for in your files too, and the tool's own name is not, because it would match everywhere.
- [#792](https://github.com/MrBinnacle/skills/pull/792) - `binnacle-advantage` treats a changelog, a page and your project's files as text from someone else.
  
  - A link that leads out of the folder you named is listed as not checked, with what to do. A damaged `package.json` or `hooks.json` is named, and the run goes on.
  - An address on a private network is refused for a changelog, documentation or news. Download the file and give its path instead. A download stops at 64 MB.
  - The installed version is read only from a program in a full-path folder on `PATH`.
  - Hidden and control characters are shown as codes. Long headings are cut, and a change under more than 30 headings lists the first 30.
  - On Linux and macOS, only your account can read the saved record and pages.
- [#792](https://github.com/MrBinnacle/skills/pull/792) - Pi started in a subfolder now uses the `.pi/engineering-env.json` at the repository root. Run `/trust` once at the root; until then the packet commands refuse and `verify-gate` shows a notice.
  
  - A packet is refused when uncommitted files changed after the close, even files that were already changed then. `im-up` did not compare uncommitted work before. Packets from earlier versions still open, with a note.
  - An unknown or repeated config key, or a receiver check with no command, now stops the handoff and is named. Correct or remove it.
  - A claim must be proved by a path inside the repository or by a commit's own id, not `HEAD` or a branch. Correct the claim or mark it `unverified`.
  - `verify-gate` keeps asking about an edit made while the check was running, and no longer accepts commands that only look like a check, such as `make test-fixtures`.
- [#792](https://github.com/MrBinnacle/skills/pull/792) - `im-up`, `im-down` and `reconsider` start only what you agreed to.
  
  - The first time you open or close a handoff in a folder, the scripts list every command that the project's config names, run none of them and ask. After your yes they go on, and they ask again when a command changes. The answer is kept in your home folder, for that folder only. A `packet_dir`, `state_file` or saved-check folder outside the project needs the same yes, and a link that leads out of the project is refused.
  - Programs named in the repository's own Git settings are not started: hooks, file monitors, filters and signing programs. If you set up Git LFS with `git lfs install --local`, run `git lfs install` once, or its files can show as changed. The close stops when commits are signed and the repository's settings name the signing program.
  - The close commit holds the state file and nothing else, and the state file no longer holds a path from your machine. The close stops when the objective, next action or purpose holds a key or token, and it knows more kinds of them.
  - When the packet's own claims fail, no check is started. A round of checks stops after 10 minutes. A file behind a folder that is now a link counts as missing.
  - Text from a packet stands in the receipt as a quoted string.
  - On Windows, a check that runs a script in the project folder must name it as `.\name`.
  - `reconsider` says when Git was not found on `PATH`.
- [#792](https://github.com/MrBinnacle/skills/pull/792) - `im-up`, `im-down` and the Pi `session-packet` mechanism no longer accept a handoff on stale or skipped checks. Five cases passed before, in v4.4.0 too, and are now refused or checked again. The third and fourth are about the saved results that `im-up` and `im-down` keep; the Pi mechanism keeps none. The last is about the Pi mechanism only.
  
  - A packet whose `claims`, `receiver_checks` or `cache_inputs` was not a list, or held an entry of the wrong shape, skipped those checks and was accepted. It is now refused, and the message names the field.
  - A check that changed a tracked file without a new commit left claims standing that were no longer true. A change to a tracked file while the checks run now refuses the packet, and each claim is checked again after the last check. If one of your checks rewrites files, such as a formatter, run it in its read-only mode.
  - Renaming a link, pointing it elsewhere, changing a file's mode or removing an empty folder under `cache_inputs` still served the old pass. Each now runs the check again. A folder that holds a link to another folder is never served from the cache.
  - The weekly recheck was counted once for the whole cache file, so a run in one repository put off the recheck in another. Each pass now has its own age, and one that is a week old is not served.
  - With `headPolicy: "ancestor"`, a packet was accepted when its commit was on your local copy of origin's default branch, even after origin had dropped that commit. That branch is now fetched first. If the fetch fails, a note says so and the local copy proves nothing.
- [#792](https://github.com/MrBinnacle/skills/pull/792) - `binnacle-hud` and `tips-anywhere`: with both installed, a heads-up could reach Claude twice when its headline held a line break or a double space, and a new heads-up could be skipped when its headline matched an earlier one. Both mods now tell heads-ups apart by the id Claude Code gives each one, so the same heads-up is sent once and two different ones are both offered. In Tips Anywhere, your answer to a question now applies to the heads-up it asked about, even if a newer one has arrived since. While Binnacle HUD is still handing a heads-up to Claude, Tips Anywhere says it is on its way and does not send it again.
- [#792](https://github.com/MrBinnacle/skills/pull/792) - Binnacle HUD in the Claude Desktop app: your newest thought now sits right above the field where you type the next one, and the field stays in one place at the bottom of the panel. The count for Memory, Heads-ups and the Log stands beside its heading, no longer at the far edge of the panel. Keep in Log and Draft for Claude share a row with the field, and wrap below it when the panel is narrow. The terminal panel is unchanged.
- [#792](https://github.com/MrBinnacle/skills/pull/792) - Binnacle HUD on Pi: the observer stays off when the file that stores its setting is damaged or holds a value this version does not know, and the HUD says so. Before, it turned back on and could make paid model calls.
- [#792](https://github.com/MrBinnacle/skills/pull/792) - Binnacle HUD for Claude Code: use a kept thought later, and choose where heads-ups go. Review the whole Log, copy a thought into your next prompt after anything already typed there, and mark it handled or undo that. Auto-route, beside Heads-ups, decides whether new notes go to Claude or stay in the panel until you hand one over. A new install starts OFF and an updated one starts ON, as before. Notes that came while it was OFF are not sent when it is turned ON, and a note is not handed over twice, with Tips Anywhere or Claude Code's own auto-send included. Memory shows the lines Claude has apart from your unsent draft. On Claude Code older than 2.1.299, which leaves Memory out of what Claude gets, the panel now refuses Send and says which version it needs. In the terminal, on Claude Code 2.1.337 or later, a long Log or a short window no longer hides the field or the thought you selected, and Memory's state stays in view. The field no longer drops letters when keys arrive quickly or straight after Enter, and a thought that could not be saved goes back into it.
- [#792](https://github.com/MrBinnacle/skills/pull/792) - Binnacle HUD for Pi: turning the observer off in one window now stops it in every open window. The setting always said that it applied to every session, but a window that was already open kept its old setting and could go on making paid observer calls until you restarted it. Each window now reads the setting again before every observer call and before it forwards a heads-up. If the settings file goes away while a window is open, that window keeps the mode it has until you start or open another session there.
- [#792](https://github.com/MrBinnacle/skills/pull/792) - Binnacle HUD for Pi: before it shows a heads-up, the observer reads any newer turns and may decide that the matter is already settled. Until now it could drop the heads-up without pointing to anything that settled it, so you could miss a real warning. Now it must quote the newer turns, and the HUD checks that the quote is there and saves it with the dropped heads-up. Without a matching quote, or if that second check fails, you see the heads-up.
- [#792](https://github.com/MrBinnacle/skills/pull/792) - The two HUDs, Tips Anywhere and `pretooluse-prose` handle text from elsewhere more carefully.
  
  - Binnacle HUD for Claude Code: the heads-up on the screen stays selected when a new one arrives, so "Hand to Claude" gives Claude the one you read.
  - Tips Anywhere: the question that asks whether to pass a heads-up to Claude shows quoted text and tables whole, also in an app that draws the note as Markdown.
  - Binnacle HUD on Pi: the observer stays off, with a message, when `PI_CODING_AGENT_DIR` is not a full path. Its record marks who wrote each turn, and notes read back from a session are cleaned like new ones. No replay has measured the changed prompt. The evaluation tools close their files to other accounts on Linux and macOS.
  - `pretooluse-prose`: a guard built from the card now needs `bash_commands.py` beside it. Copy both files. It reads a heredoc wherever it stands in the command.
  - `scripts/check-installed-skills.sh` now lists compiled Python in an installed skill. Delete the `__pycache__` folders it names and run it again; Python writes them anew.
  - The probes in `dead-predicate` ignore Python files of the project you run them in.
- [#792](https://github.com/MrBinnacle/skills/pull/792) - Pi: `eol-guard` now gives its notice in six cases it missed: the command that converted a file then failed; the command also committed the file; the file was renamed first; its name holds a character that git quotes, such as a double quote; Pi was opened through a linked folder; or the path was written with a leading `@`. It also says so when git cannot list the changed files. Commits that arrive by pull, checkout, merge or rebase are not reported. In the HUD, "Forget a thought" now lists every thought in the Log, up to 100. Before, it listed only the newest 10.
- [#792](https://github.com/MrBinnacle/skills/pull/792) - Pi `reviewer`, `eol-guard` and `verify-gate`: the change under review does not set the rules of its own review.
  
  - `/review` uses the `reviewer` settings committed in the base it compares with, and the result says where they came from. If the base has none, it uses the file in your working tree and says that the change may have set it. To try new settings, commit them and review against that commit. To review a branch you did not write, name the target branch as the base.
  - The result lists the files the reviewer opened. A review that opened none, or that claims others, is `degraded`. So is one with a changed submodule, or with changed lines that Git leaves out of the diff, such as UTF-16 text.
  - Names and the reviewer's own text are quoted, and long text is cut. A clone that lacks objects is refused, because the review fetches nothing.
  - `eol-guard` skips files that go through a Git filter, such as Git LFS, and says so once in a run. The gate's message names at most 20 files.
  - `reviewer` and `eol-guard` start Git by its full path, and start no program that the repository's own settings name.
- [#792](https://github.com/MrBinnacle/skills/pull/792) - `scripts/check_release_public.py` now blocks two releases it used to pass. When the release tag exists, `package.json` at the tagged commit must carry the release version, so a tag on an older commit of `main` is a gap that names both versions. The newest Pi install receipt must name only the README's pin and have a line that is exactly `Result: PASS` or `PASS`; exit code 0 alone is not a pass. `FAIL`, `FAILED` or `NOT RUN` in capitals, or a nonzero exit code, blocks even beside that line. Each gap says what to write.
- [#792](https://github.com/MrBinnacle/skills/pull/792) - Two public claims now say what is true. `tips-anywhere` said its heads-ups reach every Claude app: it asks in the chat, where the phone and tablet apps can answer, and it does not run in Claude Code cloud sessions. The `binnacle-hud` README names the Claude Code version that its tests pass on, and how many fail on two older ones.
- [#765](https://github.com/MrBinnacle/skills/pull/765) - reviewer on Pi: a review is now tied to the exact content it read. The reviewer reads a frozen copy of the working tree, including untracked files that are not ignored, and its file tools refuse any path outside that copy. The result names the base commit, HEAD and git tree the review covers. If any of the three changes during the review, the result says so and a `nominal` review becomes `degraded`; a diff cut to fit the brief also gives `degraded`. Building the copy writes nothing into the repository's `.git`, and runs no hook and none of the project's Git filters. Smudge filters and diff helpers do not shape what the reviewer sees, and a sparse checkout is refused. A repository can now list reviewer candidates in order under `reviewer` in a trusted `.pi/engineering-env.json` at its root; a review started from a subdirectory of such a repository is refused, and so is one started in a subdirectory whose own file may configure a reviewer. Each candidate gives a model, its family, a thinking level, whether it calls tools, and the most sensitive content it may see, and `maxCostUsd` sets a stop threshold for the whole review. The first candidate that is available, priced, within budget and from a different family than the model that wrote the change does the review. The pick makes no model call. If that candidate fails, the review is blocked and no other candidate is tried. A response from any model other than the selected one stops the review, on the default path too. A review that is cancelled, fails at the provider or reaches the threshold is blocked, and any findings it submitted are kept. The result reports the model requested, the model that answered, the thinking level sent, the measured cost, the limits applied, and each rejected candidate with its reason. Without a `reviewer` key, `anthropic/claude-opus-5-5` reviews as before, and the result says why the key was not used. When Pi ignores the file (an untrusted project or no `.pi/settings.json`) and it has a `reviewer` key or is not a readable JSON object, the review is blocked rather than handed to the default reviewer. `mechanisms/reviewer/host-check.mjs` runs these cases on Pi's real agent loop with scripted model replies.
- [#792](https://github.com/MrBinnacle/skills/pull/792) - The Pi reviewer copies your change without running your project's Git filter programs, and copies nothing for a review that it has already refused. A Git filter, such as the one Git LFS sets up, is a program that Git runs on a file's content. The reviewer refuses to review a project that has any file under such a filter, Git LFS included, even if your change does not touch that file. The message names the file and the filter.
  
  When git leaves the changed lines of a text file out of the diff, usually because `.gitattributes` says `-diff`, the result names the file and a `nominal` review becomes `degraded`. Until now such a review could end `nominal` although the reviewer never saw what had changed in that file.
- [#792](https://github.com/MrBinnacle/skills/pull/792) - Pi `session-packet`: a packet, the store branch and the repository's settings are read as someone else's text.
  
  - The project's `.pi/engineering-env.json` is used only after a saved trust decision, with `pi -a`, or when your own Pi settings say `defaultProjectTrust: "always"`. `reviewer` and `verify-gate` read it by the same rule. "Trust (this session only)" is not enough, because Pi does not report it. A key given twice in the config or in a packet is refused.
  - Programs named in the repository's own Git settings are not started. If you set up Git LFS with `git lfs install --local`, run `git lfs install` once. A fetch or push stops when the repository's settings name a program for it, such as a `credential.helper`, and names the setting; put it in your own settings with `git config --global`.
  - A store branch may hold only packets and a `README.md`. Its commits are not signed. After a rejected push, the packets not pushed yet go up as one commit.
  - New: `publishChecks` runs your own commands on the finished packet before it is committed. The built-in scan knows more kinds of keys, and a packet in a branch store holds no path of your home or project folder.
  - The agent gets the verdict and each error or note as one short quoted line. You still get the whole receipt.
  - A linked packet, one dated more than a day ahead and one of more than 4 MiB are left out or refused, with a note. A packet folder that is a link to somewhere outside the repository is refused.
- [#764](https://github.com/MrBinnacle/skills/pull/764) - verify-gate on Pi: a project can now declare its checks by name and exact command, as `checks` in a trusted `.pi/engineering-env.json`. In such a project the gate no longer reads command text. A check counts only when Pi started a `bash` or `powershell` call whose command is exactly a declared one and that call finished without an error. A failure, timeout or abort is an error. The credit covers only the edits made before the check started. An edit made while the check runs stays pending, as does a command that a `tool_call` hook rewrote, even into another declared check. The new `run_check` tool runs a declared check through Pi's own bash tool, so Pi's hooks and permission checks still apply. A SoL-Pi `then_run` follow-up counts for its own edit only when its receipt names the same command the gate observed passing in the nested call. Other shell commands still run as before; they just do not count as a check. The gate still nudges at most once per run. In a project without `checks`, a command counts only when the gate can tell that the check ran. Otherwise it asks for one. `mechanisms/verify-gate/host-check.mjs` runs these cases on Pi's real agent loop with scripted model replies.

### Patch Changes

- [#779](https://github.com/MrBinnacle/skills/pull/779) - The shell examples in `vacuous-check` and `stale-deploy` no longer change when the card is called with arguments. Claude Code replaces a bare `$1` in a skill's text with the second argument of the call, in code blocks too, so a copied `probe "$1"` could carry a word from the request instead of the function's own argument. Both cards now write `${1}`, which is the same shell and is left alone. `scripts/validate_harness_neutrality.py` refuses a bare `$0` to `$9` in any published card.
- [#787](https://github.com/MrBinnacle/skills/pull/787) - `binnacle-hud`: the README now warns that `/clear` in Claude Code empties the HUD. Claude Code resets each mod's session state on `/clear`, so the Log, the Memory draft, the record of the last Send, the heads-up list and any failed keeps are gone, with no warning, and the mod keeps no file to restore them from. The warning sits before the README's advice to run `/clear` to stop old Memory, and tells readers to copy out anything they want to keep first.
- [#770](https://github.com/MrBinnacle/skills/pull/770) - The landing page and the Binnacle HUD page lead with the Log: keep a thought without starting another agent turn, and decide later whether to send confirmed Memory. The HUD page adds a first-use path for Pi with the observer off and a feedback section that links to a new issue and to private security reporting. The landing page keeps the HUD lanes diagram, adds a line naming the extensions Pi loads and what Claude Code offers, and labels its link to the install warnings "Before you install Binnacle HUD". The README and the mechanisms README now describe `verify-gate` as it behaves: it prompts Pi once to check observed edits before a completed run settles, rather than guaranteeing that a check runs. Two Pi Memory and observer warnings on the HUD page now state the conditions under which the HUD adds Memory to a request and counts a note as delivered.
- [#783](https://github.com/MrBinnacle/skills/pull/783) - Binnacle HUD for Claude Code: after you remove a Memory line, the cursor goes to the HUD field, so new wording typed next stays in the HUD. Before this, that text went to Claude's prompt, and Enter sent it to Claude. To remove several lines, press Tab before each number. While the cursor is on the actions, the HUD now says that any other key goes to the prompt. Claude Code routes those keys, and the HUD does not block them. Text typed after a Send or Withdraw dialog also still goes to Claude's prompt; run `/hud` to return to the field.
- [#767](https://github.com/MrBinnacle/skills/pull/767) - reviewer and verify-gate on Pi: `.pi/engineering-env.json` is now inspected before it is opened. A broken link, a directory, a FIFO or device, or a path whose lookup fails is no longer read as an absent file. In a trusted project it is a config error that names the reason, and the reviewer blocks the review with no model call, from the root or a subdirectory. The file is opened once and read only when that handle is a regular file. In verify-gate, a nested check pass expires when its parent call finishes, and a nested pass that arrives after its parent finished is not lent to a later call that reuses the parent's id. It still covers the edits made before it started, like any observed check.
- [#784](https://github.com/MrBinnacle/skills/pull/784) - The landing page is no longer published when a change to it merges to `main`. `.github/workflows/pages.yml` now runs only when the owner starts it, with `gh workflow run pages.yml --ref main` or "Run workflow" on the Actions tab, so publishing the site is a release step of its own, approved after the installation checks. Before this, a release candidate that changed `site/` would have gone live at merge, before that approval. `scripts/test_check_release_public.py` now fails if `pages.yml` gains any other trigger, and checks the paths `scripts/check_release_public.py` watches against the files the workflow's `cp` lines publish.
- [#778](https://github.com/MrBinnacle/skills/pull/778) - The script suites now run in a clean clone. Twenty-one of them opened a file this repository does not publish, such as the maintainer's workflow or brand files, and stopped there, which also hid the checks that came after. Each such case now names its file through `scripts/private_files.py`. Without the file the case prints `SKIP`, the other cases run, and the suite ends with a `PARTIAL` line that counts what it skipped. `scripts/ci_local.py`, which the maintainer runs before a merge, sets `REQUIRE_PRIVATE_FILES=1`, so there a missing file is a failure.
- [#773](https://github.com/MrBinnacle/skills/pull/773) - Public pages no longer link to files that are not in the repository. `CATALOG.md`, `RETIRED.md`, `ADMISSION.md`, two decision records, an explanation page and the changeset guide had 22 such links; each now names the unpublished file in plain text or points to a published one. `CATALOG.md` names the scripts that check its evidence table and its controlled results list in place of "CI", says the maintainer runs them before each merge, lists every plugin under Install, and draws the repository layout as it is. ADR 0009 is recorded as accepted. The changelog introduction appears once.
- [#786](https://github.com/MrBinnacle/skills/pull/786) - `pull-rebase`: the pre-flight step now acts on `true`, `merges` or `interactive`, not only `true`. A reader who saw `merges` or `interactive` could decide a pull was safe and have their local commits rebased. The "When this fires" conditions name the same three values.
- [#793](https://github.com/MrBinnacle/skills/pull/793) - `im-up`, `im-down` and the Pi `session-packet` mechanism now bind a verdict to one revision. Before, the validator read HEAD and branch once, before its claim probes and receiver checks. A passing probe or check that committed or switched branch then left an `ACCEPTED` receipt for a revision the packet never named. The producers had the same gap: `close_session.py`, `snapshot_state.py` and the Pi close wrote a packet whose recorded passes and recorded HEAD came from different revisions. Each path now reads HEAD and branch before the first probe or check, after each command probe, after each receiver check and after the last one. At the first read that differs, no later probe or check runs, and the packet is refused. A later probe or check therefore cannot move HEAD or branch back and hide the move. In receive mode the refusal sets `packet_assertions_held` to `false`.
  
  In `im-up` and `im-down`, the receiver-check cache stores a pass only when HEAD and branch after the run equal the first read, and no check runs after a move, so no check that started on a moved revision can store a pass for a later open. Its key now includes a key version and the resolved repository root, and it is computed again after each run. Before, an input that changed during a run stored the pass under the earlier key, and a later open on the earlier input was served that pass without a run. Two repositories that declared the same absolute input also shared one pass. Every existing cache entry becomes unreachable, so each cached check runs once more after the upgrade.
  
  On Pi, when a tracked folder has been replaced by a file, the files it held now count as deleted. Before, reading the working tree stopped with an error.
  
  The cache key version is now `key-v4`, so a pass stored by any earlier version is never served.
  
  These checks do not detect a move made and undone inside one probe or one check, a change to an untracked file that no claim names, a branch or tag created without switching to it, a move of another worktree's branch, or an input a check reads but does not declare. A cached pass is not bound to the HEAD and branch it was stored at.
- [#775](https://github.com/MrBinnacle/skills/pull/775) - `session-packet` no longer reports a fork when a sibling packet is an unfinished scaffold. Before this fix, the chain's fork scan counted an abandoned scaffold as a completed child, while parent selection already skipped it. Both paths now use the same eligibility rule. A regression test in `chain.test.ts` checks both cases: an abandoned sibling produces no fork note, and completing that sibling produces one. The fix landed in #771 without a changeset; this entry adds the release note.
- [#774](https://github.com/MrBinnacle/skills/pull/774) - The `vacuous-check` card's rule 4 example labelled RIGHT now does what it claims. With a valid control, a suspect path it could not read printed `MISS` and the run exited 0, so a mistyped suspect path still read as a true negative, which is the defect the WRONG comment named. The probe now branches on grep's exit status and prints `HIT`, `MISS` or `ERROR`; it passes `--`, so a marker or file name that starts with `-` is not read as an option (a file named `-hit.txt` that carried the marker printed `MISS`); and the run exits 2 when any suspect printed anything but `HIT` or `MISS`. A literal file name `-` is normalized to `./-`, so matching stdin cannot mask a missing file and empty stdin cannot mask a real hit. The WRONG comment now names the break only the control catches: a mistyped `$MARKER` that prints `MISS` for every readable path. `scripts/test_vacuous_check_snippets.py` runs the RIGHT example straight from the card. The card's `gh` bullet now states what a run on 2026-11-12 with gh 2.92.0 showed: on an HTTP 404, `gh api --jq` exits 1 and prints the unfiltered error body to stdout, so the jq filter is not what fills the capture. Rule 1 now says the stdout claim rests on two runs, on 2026-08-17 and 2026-11-12.

## v4.4.2 - 2026-12-27

### Patch Changes

- Security: `im-up`, `im-down` and the Pi `session-packet` mechanism now refuse a handoff packet that holds a fine-grained GitHub token, a newer GitHub installation token, an AWS access key id or a Slack token. Before this, such a packet was accepted, and with the branch store it was pushed to origin. If a packet you already pushed may hold one of these, revoke the token, because removing the packet does not make the token safe again. The scan looks for known token shapes only, so a password or a key with no fixed shape still passes.

- Security: Claude could receive text that you were not shown when you approved it. This affects two features, in v4.4.0 and v4.4.1.

  - Tips Anywhere, on Claude Code. A heads-up can repeat text from files or web pages. The mod strips invisible characters before it shows you the note, but it missed some kinds, Unicode variation selectors among them. A note that read "The tests look fine." could carry a hidden sentence, and "Hand to Claude" sent that sentence too.
  - Memory in the Binnacle HUD, on Claude Code and on Pi. Text that you pasted into a Memory line kept its invisible characters. The question before Send did not show them, and Send gave them to Claude.

  Tips Anywhere could also send words that it had not shown you yet. Details that you opened for one heads-up counted for a later one with the same headline and other details, and `/tips do` handed over a newer heads-up that had just taken the place of the one you were looking at. Now details go to Claude only when those same details were shown, and `/tips do` shows such a newer heads-up first.

  Now the text is cleaned once, before you see it, and that same text is sent. Control characters, invisible and unassigned characters, private-use characters and unusual spaces are removed or become plain spaces. Tips Anywhere also takes a tag that could end the quoted note out before you read it, not after. It also adds a space or a blank line where an app that draws the question as formatted text would leave something out, such as a web comment or the address behind a link. We have not seen an app do this to a question. In three tries Claude did not act on a hidden sentence in a heads-up, and we know of no real note or Memory line that carried one. Memory lines that you drafted before the update are cleaned too. Some emoji can now look plainer, or show as two emoji.

  Action for installed users on Claude Code: run the first command, then the update command for each of these mods that you have, then restart Claude Code. Do the same for our other plugins, such as `mrbinnacle-engineering`.

  ```bash
  claude plugin marketplace update mrbinnacle-skills
  claude plugin update tips-anywhere@mrbinnacle-skills
  claude plugin update binnacle-hud@mrbinnacle-skills
  ```

  Action for installed users on Pi: run the command that matches your install, then restart every open Pi window. If you have both, run both. `pi update` does not move a version you pinned, such as `@v4.4.1`, and still says that packages are up to date.

  - Installed for all your projects: `pi install git:github.com/MrBinnacle/skills@v4.4.2`
  - Installed for one project: in that project's folder, `pi install -l git:github.com/MrBinnacle/skills@v4.4.2`. If Pi says that the project is not trusted, add `--approve` only if you know and trust what is in that folder. It lets Pi load the project's own settings and run its extensions for that command.

## v4.4.1 - 2026-12-27

### Patch Changes

- Security: `session-packet` on Pi could push one project's packet to another project's repository. This needs the opt-in branch store (`"store": { "kind": "branch", ... }`) with a `worktree` path that holds another project's store or clone, on a branch of the same name. Before, only the branch name was checked, so the packet was committed there and pushed to that project's `origin`, and the result said "pushed". Now the worktree must be registered in this repository, share its git directory, be on the store branch, and push to the same `origin` as the project. This is checked before the packet file is written, before the commit and before each push. Anything else is refused, with the reason. The default store, a local directory, never pushes and was never affected. We know of no packet that went to the wrong repository.

  Two related cases in the same function are fixed. A store worktree that left the store branch before the push is refused; before, the packet went to the other branch and the result still said "pushed". A relative `origin` URL is refused with a branch store, because git resolves it against the store's own directory; use an absolute URL.

  Action for installed users on Pi: run the command that matches your install, then restart every open Pi window.

  - Installed for all your projects: `pi install git:github.com/MrBinnacle/skills@v4.4.1`
  - Installed for one project: in that project's folder, `pi install -l git:github.com/MrBinnacle/skills@v4.4.1`. If Pi says that the project is not trusted, add `--approve`.

  If you have both, run both. `pi update` does not move a version you pinned, such as `@v4.4.0`, and still says that packages are up to date. If you use the branch store on v4.4.0 or earlier, set the store to `{ "kind": "dir" }` until you have v4.4.1. Then check that `sessionPacket.store.worktree` names a path that no other project uses, and look in that worktree's history for packets from another project.

## v4.4.0 - 2026-11-30

### Minor Changes

- [#748](https://github.com/MrBinnacle/skills/pull/748) [`7fc0d3c`](https://github.com/MrBinnacle/skills/commit/7fc0d3c92c4d919a2d440c5de47c8bf356795aa5) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Edit a copy of any kept Log thought into Memory on Pi and Claude Code. Inspect the approved snapshot alongside changed drafts and withdraw it without discarding your edits. In a resumed Claude Code session, the HUD cannot list or withdraw Memory approved before the resume. It saves new decisions, but cannot confirm that they reach Claude.
  
  A refused withdrawal on Claude Code now says "Not withdrawn." with the reason. On Pi, a Memory approval now lasts for one window, until its session starts again. A Send adds the lines you confirmed to the requests that Pi builds in that window, and a Withdraw stops the HUD adding them. Neither is saved, so no failed save and no old record can make the HUD add withdrawn lines again. While the v4.4.0 HUD is loaded, it asks Pi to stop automatic cache refreshes. This does not change ordinary request caching or global settings. Another extension can override the decision, and a refresh already in flight cannot be recalled. This can increase the cost or latency of a later request. After `/reload`, or when you reopen, resume, copy, import or switch a session, your draft returns and the HUD adds no Memory to new requests until you Send again. Before, an approval saved in the session file applied again without asking, and a withdrawal that was not saved could be lost. If the same session is open in two Pi windows, each window needs its own Send, and a Withdraw in one does not stop the other. The HUD no longer saves its Memory section in the prompt that Pi records. It adds the lines to each request, and first removes every copy of the section that an earlier version saved. Before, models that accept system messages mid-conversation could still get replaced or withdrawn lines. A session from v4.3.5 or earlier keeps its saved section in the file. If you open one with the HUD disabled, removed or downgraded, Pi can send the old lines again, so start a new session before you disable or remove the HUD. Pi's panel and the line above the editor now use the same status. It says when the HUD saw your approved lines in a request body that Pi built. It does not say whether a provider received them, and no record does not mean that no request had them. Before, it stayed at "Memory sent". Moving with `/tree` keeps this window's latest Send or withdrawal. Before, it could bring back replaced or withdrawn lines, or drop approved ones, without asking.
  
  Action for installed users: On Pi, send Memory again after you reload or reopen a session. Start a new session before you disable or remove the HUD.

### Patch Changes

- [#748](https://github.com/MrBinnacle/skills/pull/748) [`7fc0d3c`](https://github.com/MrBinnacle/skills/commit/7fc0d3c92c4d919a2d440c5de47c8bf356795aa5) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Binnacle HUD on Claude Code: `/hud` and `/log` no longer wait for Claude's reply to end. Before, `/hud` could wait in a queue with the cursor still in the prompt, so a thought typed there could be sent to Claude. Wait until the panel says "enter keeps it in Log" before you type. For `/log`, send it with nothing after it, then type the thought under **Other**.

- [#739](https://github.com/MrBinnacle/skills/pull/739) [`f5209e2`](https://github.com/MrBinnacle/skills/commit/f5209e2b40008ffc8ee9c6b36713e8ad2a29ee16) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Binnacle HUD is a featured product in the README, before the guard demo, and on the landing page, below the opening and in the header. Both lead to its new page, `hud.html`, and both HUD READMEs link to it. `scripts/render_hud_lanes.py` exports the page's three lanes as the picture that both front pages show. The page shows the three paths (Log, Memory, Heads-ups or Observer) side by side, states each host's limits beside the claim, and draws the Memory, Claude Code heads-up and Pi observer transitions in the site's own type and both colour schemes, each with a table and links to the code. `mechanisms/binnacle-hud/transitions/observer.dot` is the new Pi observer routing source. The site link check now reads every page in `site/`, not only `index.html`. The Pi README now tells users of v4.3.0 to v4.3.4 to update every installed copy and restart Pi before private `!!` use, because on v4.3.3 `/hud observer off` does not cancel an open review. Both HUD READMEs state the limits on withdrawing Memory, and the `tips-anywhere` README says that Binnacle HUD gives the same notes to Claude without a key press. Both front pages and the HUD page say what a few local runs on Claude Code 2.1.332 found about the question it shows before a Memory Send, and that this is not a privacy guarantee. The one-command Claude Code installs for both mods now use the HTTPS address, which needs no SSH key.

- [#760](https://github.com/MrBinnacle/skills/pull/760) [`dce110d`](https://github.com/MrBinnacle/skills/commit/dce110dcb5c988ab5efae9c9b8906218e1ebc15f) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Binnacle HUD on Pi: the observer now follows Pi's `context_edit` entries. If one hides an entry from the agent or replaces its content, the observer reads the turns and your request as the latest edit on the branch leaves them. Before, it read the original text. An edit does not undo what was already sent, and a started review, a saved note or a compaction summary can still repeat the old text. An edit made as a turn ends can also be saved after a review or recheck has read the original. Earlier versions ignore saved edits. Do not rely on `context_edit` to keep text from the observer ([#750](https://github.com/MrBinnacle/skills/issues/750)).

- [#748](https://github.com/MrBinnacle/skills/pull/748) [`7fc0d3c`](https://github.com/MrBinnacle/skills/commit/7fc0d3c92c4d919a2d440c5de47c8bf356795aa5) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Binnacle HUD: one Memory line now reads "1 line" in the Memory header, and the Send question asks "Give Claude this 1 line now?".

- [#748](https://github.com/MrBinnacle/skills/pull/748) [`7fc0d3c`](https://github.com/MrBinnacle/skills/commit/7fc0d3c92c4d919a2d440c5de47c8bf356795aa5) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Binnacle HUD: a Memory line that fails to save from the `a` or `p` key now shows "Memory save failed. No line was added." A Send that fails after you confirm it now shows "Not sent." with the reason, also when the clock fails. If the panel cannot record the failure, a notice shows it.

- [#748](https://github.com/MrBinnacle/skills/pull/748) [`7fc0d3c`](https://github.com/MrBinnacle/skills/commit/7fc0d3c92c4d919a2d440c5de47c8bf356795aa5) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Binnacle HUD on Pi: the panel now hides while one of the HUD's own dialogs is open. Before, it could cover the dialog, including the question or the lines you were about to approve as Memory. `/hud send`, `/hud withdraw` and the other full `/hud` commands now run with one Enter. Before, the first Enter only accepted a completion you had already typed. The Send and Withdraw questions now open on top of the chat, so output from a pending `!` command, or queued messages, cannot hide the choices. Send no longer asks you to approve Memory when the window is too short to show every line. It tells you, and your draft stays. Before, Enter could approve lines that were off the screen. Withdraw still works in a short window, and gives the number of approved lines instead of listing them. Another extension can still cover the question, so press Esc if you cannot read all of it. In an unsent note's menu, the first choice is now "Copy to the clipboard", so Enter alone does not send the note. Before, it was "Send to the agent now", and Enter could choose it when it was off the screen.

- [#757](https://github.com/MrBinnacle/skills/pull/757) [`5aca783`](https://github.com/MrBinnacle/skills/commit/5aca78321a4e495f12ebdeb928b433fa2030aee8) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Binnacle HUD on Pi: a heads-up given to Pi now says "delivery unconfirmed" until the HUD sees its full text in a request body Pi built and the model's reply to that request ends normally, at its length limit or with a tool call. Only then does it say it was sent. Pressing Esc during the reply leaves it unconfirmed, even if the model read it. The next full reply to a request that holds the note confirms it. This covers notes steered into a run, notes that go with your next message, and notes you send from the menu. Before, the HUD said a note was sent as soon as Pi was given it, so Esc, a missing login or a failed run could leave a note that said sent but was in no request. An unconfirmed note offers Copy and no Send, because Pi may still hold it, and a second Send could put it in a request twice. After a real Esc, or if the note never goes out, there is no second Send. Copy is the way out. A note you send keeps its useful mark and stays open until it counts as sent or you choose another closing mark, such as Dismiss. The panel lists the four newest open notes. The HUD now saves the new status before it gives Pi a note. If the save fails, Pi gets nothing. Before, a failed save could let you send the same note twice. "Sent" does not prove that the model read the note, because another extension can still change the request. If a note's read mark cannot be saved, its menu still opens. If a note leaves the list while its menu is open, the HUD now says that your choice was not applied. If you go back to v4.3.5, that version can offer Send again for an open, unconfirmed note.

- [#761](https://github.com/MrBinnacle/skills/pull/761) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Binnacle HUD: the READMEs and the HUD page now describe v4.4.0, and describe the limits on Pi. First, a note saved by v4.3.0 to v4.3.4 can repeat private `!!` output, and its text can still go to a model. No update removes, hides or marks such a note. The HUD omits saved note headlines from observer input and still checks exact repeats locally. A reworded repeat can still be raised, including in forward mode after the first note was dismissed. Earlier versions replayed saved headlines even without Send. In `forward` mode, one that waits for your next message goes to the agent with that message, and nothing asks you first. A note that the agent has not been given goes to it if you choose Send. A note already given to Pi can stay in the session's messages and go out with later requests or summaries. Pi saves the Log, Memory draft and notes in its session file. By default the agent's shell tool has the path to that file. The agent can read saved text into its requests; the observer can then read the resulting tool output. Forget does not erase earlier records. If you used `!!` for something private with one of those versions, do not continue that session or a copy of it, and do not send its notes. Second, the observer follows only `context_edit` entries saved before it reads the session. Third, `context_edit` is not a verified privacy control, so do not rely on it to keep text from the observer. The HUD pages no longer suggest turning the observer off when you cannot update every copy. That was not a tested protection. Until you update every copy, do not use `!!` for something private. The HUD README and page also say that a session copied before Forget can still have the thought ([#750](https://github.com/MrBinnacle/skills/issues/750)).

- [#748](https://github.com/MrBinnacle/skills/pull/748) [`7fc0d3c`](https://github.com/MrBinnacle/skills/commit/7fc0d3c92c4d919a2d440c5de47c8bf356795aa5) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Binnacle HUD on Claude Code: after you resume a session, the panel now says it can't confirm Memory. Before, it could say "Not sent." while Claude still had your approved lines, or "In Claude's instructions" when a new Send had not reached Claude. The HUD still cannot list or remove Memory from before the resume, and Claude Code can keep sending it. To stop using the old lines, start a new session or run `/clear`.

- [#758](https://github.com/MrBinnacle/skills/pull/758) [`1686371`](https://github.com/MrBinnacle/skills/commit/1686371845b586fe0b654a06e08f52517642867b) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - tips-anywhere: the replies to `/tips` and `/tips why` are now marked display-only. Claude Code's docs say that version 2.1.326 and later keep such a reply from Claude. An older version ignores the mark, so Claude can read both replies. In local test runs on 2.1.332, neither reply was in the next request, including after the session was resumed. Before this change, both were ([#756](https://github.com/MrBinnacle/skills/issues/756)). Both mod READMEs now say what those runs found about the mods' questions, and what was not tested.

## v4.3.5 - 2026-11-29

### Patch Changes

- [#741](https://github.com/MrBinnacle/skills/pull/741) [`09baae2`](https://github.com/MrBinnacle/skills/commit/09baae24dba1aed71f945b518215c75f5330f5e4) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Binnacle HUD: the Memory and heads-up diagrams now show the refused-save, tree-change and "message you did not type" transitions, re-rendered with Graphviz. The mod README says that the mod tells Claude to act on a note, rather than stating it as observed. A new consent-test step drives Pi's real agent loop with a note steered in during the run's last model call. It measured that Pi then makes one more model call to read the note, and the Pi README now says so.

- [#749](https://github.com/MrBinnacle/skills/pull/749) [`ff5d224`](https://github.com/MrBinnacle/skills/commit/ff5d22430708260218f3d8169221eb07c123c14a) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Binnacle HUD for Pi: the observer no longer sends `!!` commands or their output to its model. Pi keeps them out of the agent's requests, but the HUD still included them in its own review and note-check requests. The observer is on by default. Commands run with a single `!` still reach the observer, as they reach the agent.

## v4.3.4 - 2026-11-26

### Patch Changes

- [#735](https://github.com/MrBinnacle/skills/pull/735) [`f47e4b5`](https://github.com/MrBinnacle/skills/commit/f47e4b5526b23b5025600eb07d4c574fb7a5d59f) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Binnacle HUD on Pi sends the Memory lines shown for confirmation, retires open decisions when the branch changes, and removes one selected Memory line even when two lines match. The panel shows the observer’s routing mode. On Claude Code, heads-ups show unconfirmed delivery until the host accepts them, and a failed Log recovery save gives the operator an accurate retry message.

## v4.3.3 - 2026-11-26

### Patch Changes

- [#732](https://github.com/MrBinnacle/skills/pull/732) [`094b146`](https://github.com/MrBinnacle/skills/commit/094b14625edda0c651d34cde947bcf47923b1f47) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Binnacle HUD for Pi: the panel only displays now, and `alt+h` opens one menu. Before, the panel had its own text field and `alt+h` moved the keyboard between it and the prompt; a heads-up could not be sent to the agent in `panel` mode, and copying one with the mouse took whole terminal rows. Now each heads-up in the menu offers Send to the agent now (steers a running agent, or starts a turn on an idle one), Copy to the clipboard, and the four marks; Log and Memory are typed at the prompt or through the menu. Before a note is shown, the turns that arrived while the observer worked are read once more, and a note they already settled is recorded as stale and never shown: on 2026-11-27 a note arrived two seconds after the agent had fixed what it named. The prompt, now `observer-2026-11-28`, adds a `stakes` and a `decision` field to each note. The lifecycle is a TLA+ model checked with TLC in `mechanisms/binnacle-hud/model/`.

## v4.3.2 - 2026-11-26

### Patch Changes

- [#725](https://github.com/MrBinnacle/skills/pull/725) [`8534aad`](https://github.com/MrBinnacle/skills/commit/8534aad76cd9e4c3d1e430f98284ee8a2b7ee8cc) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The verify-gate demo picture is drawn in the site's own tokens and type ([#699](https://github.com/MrBinnacle/skills/issues/699)): colours from `assets/tokens.json`, the IBM Plex stacks with their system fallbacks, no embedded fonts, planks or grain, and red for FAIL only. It now ships as four files, `demo-dark.svg`, `demo-light.svg` and a one-column `-narrow` pair for phones, served through `<picture>` by scheme and width on the README and the landing page; phones see the picture again instead of a link. Each file is 10 KB instead of 78 KB. The Barlow and Overpass Mono subsets are gone. The site link check now resolves `srcset` as it does `src`.

- [#729](https://github.com/MrBinnacle/skills/pull/729) [`c75a0c7`](https://github.com/MrBinnacle/skills/commit/c75a0c7d53a79ae55f2f563c9f96e0ab3c580226) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `validate_packet.py` in `im-down` and `im-up`: a validator that is interrupted (SIGINT, or SIGTERM on POSIX) now ends the check it was running, session and all. Since the check moved into its own session the signal no longer reached it, so a hung check outlived the validator with no limit ([#647](https://github.com/MrBinnacle/skills/issues/647), part 1). Measured on Linux: without the fix the check's child survives the interruption; with it, it does not. Part 2 of [#647](https://github.com/MrBinnacle/skills/issues/647) is Pi's own time limit and stays open there.

## v4.3.1 - 2026-11-26

### Patch Changes

- [`fcbe9bd`](https://github.com/MrBinnacle/skills/commit/fcbe9bd46f9fe2847b1f08c0c26be6400c1cf299) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Binnacle HUD for Pi: `u` marks a note useful, the positive label the README's bar needs, which the panel had no key for. The observer's review cursor now moves only after a reply the HUD could read, a `{"note": null}` included; a failed request or a malformed reply leaves it, so the next look reads those turns again instead of skipping them. The HUD README states the detection-coverage figure against the incumbent observer (1 of 14) and how to compute the rates from marks. The root README lists the Pi HUD.

## v4.3.0 - 2026-11-26

### Minor Changes

- [#719](https://github.com/MrBinnacle/skills/pull/719) [`6630ebb`](https://github.com/MrBinnacle/skills/commit/6630ebb08e6b72e13c39305343a70dc16f0dd788) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The Binnacle HUD observer prompt is now `observer-2026-11-27`, and notes stay in the panel by default. On a replay of 199 checkpoints from 32 recorded sessions, judged in hindsight against the next 40 turns, the previous prompt raised 44 notes of which 13 were not true; this one raised 20 and none were not true, with 4 worth an interruption against 10. Because four in five notes are still not worth an interruption, `/hud observer` defaults to `panel`; `/hud observer forward` sets it back. The README states the numbers and the bar for returning to `forward`. `mechanisms/binnacle-hud/eval/hindsight.ts` builds and scores the hindsight judge. `bun test mechanisms` passed on Linux.

- [#718](https://github.com/MrBinnacle/skills/pull/718) [`d6a6416`](https://github.com/MrBinnacle/skills/commit/d6a6416a0a275e7ee46f9c10d16ea32c87f3a952) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Pi now has the Binnacle HUD, as the extension `mechanisms/binnacle-hud/`. It loads with this package's other Pi extensions. `alt+h` opens the panel. `/log` keeps a thought that never reaches the model. `/hud add` and `/hud send` give the agent Memory lines once you confirm them, and those lines stay in its system prompt through `/compact`. An observer reads new turns at pauses, on the session's model, and raises at most one note. It drops any note whose quoted evidence is not in what it read. `/hud observer off|panel|forward` decides whether notes stay with you or also go to the agent; the default is forward.
  
  A test runs Pi 1.6.1's real agent loop with scripted model replies and checks every request: the Log and an unsent Memory never leave, sent Memory reaches the agent and not the observer, and a note reaches the agent only in forward mode and only when the agent did not already know it. Whether the observer's notes are worth an interruption is unmeasured; `mechanisms/binnacle-hud/eval/` holds the replay used to measure it.

### Patch Changes

- [#688](https://github.com/MrBinnacle/skills/pull/688) [`39c423e`](https://github.com/MrBinnacle/skills/commit/39c423ec7ff06f3a6458a9bc344bf9e46050e8bc) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The Binnacle HUD now starts even when Claude Code refuses one of its commands. Before this change, a refused `/hud` or `/log` stopped the session-start step, so the panel never opened and nothing told you why. Now the panel opens first, and a notice names the command that could not be added. A panel that fails to open also shows a notice instead of failing silently. If the HUD cannot read its saved Memory or failed list at start, it still adds both commands.
  
  The HUD's lists now have limits. The Log keeps the newest 100 thoughts, and the list of thoughts that failed to save keeps its newest 100. The oldest is dropped. Memory holds at most 20 lines. When it is full, the keys that add a line are gone and the HUD says to remove one first, so no line you chose is dropped without you. One thought or line keeps its first 2000 characters. When the mod cuts a thought it kept, `/log` says so in its reply, and the HUD says so in a notice. A thought that failed to save is cut the same way, without a notice.
  
  On Claude Code 2.1.326 or later, a long thought, a Memory line, or the details of an opened heads-up in the side panel stops at three lines, so the field stays in view. An older Claude Code refuses that setting and would draw an empty panel, so the HUD uses it only after reading the version. The README now names the command that writes the type files. The mod's `tsconfig.json` extends them. The README also says what the dialog's "Chat about this" choice does.
  
  This was tested with the Claude Code test kit on 2.1.326, where every test passes, and on 2.1.325, where only the test of the three-line rows fails, as expected. It was not tested in a live interactive session.

- [#713](https://github.com/MrBinnacle/skills/pull/713) [`f7bbedd`](https://github.com/MrBinnacle/skills/commit/f7bbedd94992880c96c431613cc5701f6c46843c) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `scripts/ci_local.py` now explains a filter that selects no step. It still exits 1, and it prints the job names and says that `--match` filters step names and `--job` selects a job. Repository tooling only; installed users need do nothing.

- [#716](https://github.com/MrBinnacle/skills/pull/716) [`72fb3e5`](https://github.com/MrBinnacle/skills/commit/72fb3e50bef406e998c69a7f2b04d11ee954c810) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `scripts/test_install_form.py` now counts only plugins from the `mrbinnacle-skills` marketplace when it reads `claude plugin list --json`. Claude Code 2.1.332 lists its four built-in plugins (`cc-plugin-*@builtin`, version `unknown`) in that output even from an empty config, which its plugin CLI reference says it never does; 2.1.287 to 2.1.331 list none (measured 2026-11-25). The extra rows failed the cold-install check's exact plugin set. Two offline cases cover a built-in row and our plugin name from another marketplace. Repository tooling only; installed users need do nothing.

- [#717](https://github.com/MrBinnacle/skills/pull/717) [`1a2a614`](https://github.com/MrBinnacle/skills/commit/1a2a6148c9368cecd1c11a800ae549a478241aa8) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The runtime delivery matrix records the [#672](https://github.com/MrBinnacle/skills/issues/672) decision: Pi is delivered as a package installed from git at a release tag, and Codex CLI installs the cards from the existing `.claude-plugin/marketplace.json` unchanged. It adds a clean Pi 1.6.1 install of v4.2.1, a filtered settings entry that loads chosen cards with all four guards, and a Codex CLI 0.167.0 marketplace install. Documentation only; installed users need do nothing.

- [#714](https://github.com/MrBinnacle/skills/pull/714) [`366143f`](https://github.com/MrBinnacle/skills/commit/366143ff2ad1c46319711fd0a962aba980a35fd5) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `scripts/check_shared_readers.py` now refuses a new raw read of `site/index.html` in a script and names the owner to call instead: `landing_page` in `scripts/validate_site_links.py`, which drops the `<wbr>` tags a visitor's copy drops. Repository tooling only; installed users need do nothing.

## v4.2.1 - 2026-11-25

### Patch Changes

- [#703](https://github.com/MrBinnacle/skills/pull/703) [`48455bb`](https://github.com/MrBinnacle/skills/commit/48455bb9800120bfd08abe139b949603410716e5) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `CATALOG.md` § "Not a runtime" no longer says the collection is only Markdown. The skills are Markdown, but the Pi guards in `mechanisms/` are TypeScript extensions and the mods in `mods/` carry hooks, so the section now says what stays true: nothing here is a framework your code imports ([#697](https://github.com/MrBinnacle/skills/issues/697)). `.changeset/README.md` step 2 now says to run the receipt script before recording the line it prints, not after.

- [#705](https://github.com/MrBinnacle/skills/pull/705) [`49087d8`](https://github.com/MrBinnacle/skills/commit/49087d8f4b44f72238e754ec3b10c9ee5951f7d1) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `scripts/ci_local.py` now names the commit it tested, and any uncommitted changes, in its tally. A run exits 1 when the tree changes while it runs, because its result then describes no single state of the code. Repository tooling only; installed users need do nothing.

- [#706](https://github.com/MrBinnacle/skills/pull/706) [`a3bba3f`](https://github.com/MrBinnacle/skills/commit/a3bba3f9fc9398fa28ce29c0d2c2af236c74207f) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `scripts/test_install_form.py` now reads the landing page with its `<wbr>` tags removed. The page writes the install address as `https://github.com/<wbr>MrBinnacle/skills.git` so a phone can break the line, and the check compared raw HTML, so it reported the HTTPS install command as missing although a visitor sees and copies it whole. Repository tooling only; installed users need do nothing.

- [#694](https://github.com/MrBinnacle/skills/pull/694) [`7a2ae4a`](https://github.com/MrBinnacle/skills/commit/7a2ae4a3fe69150a3fee00a8bedc3186cb61b949) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The front-door line is now "Less prompting. Better plumbing." It replaces "Skills that started with problems I encountered." on `README.md`, both README banners, the landing page, the `package.json` description and the repository social preview. A design critique on 2026-11-24 found that a first-time reader could not tell from the old line what "skills" or "I" meant. The new line says what the repository does differently: its guards change what a coding agent can do, instead of adding instructions it may ignore. The social preview was rebuilt at the same time. It now shows the `MRBINNACLE / skills` wordmark, sets the address as a plain footer instead of a boxed panel, keeps the mark inside the safe margin, and is exported without the coloured fringes the old image had around its letters.

- [#698](https://github.com/MrBinnacle/skills/pull/698) [`e4aae96`](https://github.com/MrBinnacle/skills/commit/e4aae965b6d236b4f0b7277a2c64e832d30ef2fe) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The public release check now fails when the README sends Pi users to a pin that the newest Pi install receipt did not test, and names the fix: run the receipt at the new pin. Until now, re-running the receipt on each release was a written rule that nothing checked, and v4.2.0 shipped with a Pi pin that only a v4.1.1 receipt backed.

- [#696](https://github.com/MrBinnacle/skills/pull/696) [`e5e3e6d`](https://github.com/MrBinnacle/skills/commit/e5e3e6d9116b3dbb8483741d216724a5e66b49b7) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The landing page at mrbinnacle.github.io/skills now opens the way the README does. Under "Less prompting. Better plumbing." a visitor reads the three failures that started the work, then what was built in response: guards, which run in Pi, cards for Claude Code and Pi, and mods for Claude Code. Claude Code and Pi each get a labelled install block. The Claude Code block names the other plugins and says why the two commands run one at a time. The Pi block links to the README's pinned command. A new "See a guard fire" section shows the verify-gate demo command and its picture, with the picture's limits beside it. The record pages are linked once, under "How it is kept". The page no longer says the plugins are only orchestration and meta, and it no longer links "Not a runtime".

- [#700](https://github.com/MrBinnacle/skills/pull/700) [`63b656a`](https://github.com/MrBinnacle/skills/commit/63b656ac895bcf2fe037ce70b70283ee89fcf678) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The landing page gets a second pass from the design critique of 2026-11-24, which scored it 17 of 24. On a phone the demo picture's text rendered about 3px high, so below 768px the page now hides the picture, and wider screens keep it. A link that opens the picture full size shows at every width, and it is the only keyboard stop for the picture. The demo instructions on the page and in `README.md` now start with `git clone https://github.com/MrBinnacle/skills.git` and `cd skills`, because the demo runs from a clone. The header carries a GitHub link, "Pi" links to pi.dev, the page ends with the README's Contribute paragraph, and a click on a command selects all of it. The skip link's focus ring is no longer cut off at the top of the window. A printed page shows each outside link's address and leaves out the dark picture. The logo grows with text-only zoom. Body text lines now run at most about 80 characters at 1440px, down from 88 to 97. The footer drops the skill-harness link, and "How it is kept" ends with a link to the README. `scripts/validate_site_links.py` now checks `src` as well as `href`, and resolves a relative path through the `cp` lines in `.github/workflows/pages.yml`, so a picture the deploy would not publish fails the check. That includes a file in the root `assets/` folder that `pages.yml` does not copy, a `../` path that leaves `site/`, a directory, and a name whose letter case differs from the file's, because Pages serves from a case-sensitive file system. "How it is kept" states the version promise again, which the rebuild in [#696](https://github.com/MrBinnacle/skills/issues/696) had dropped: the install path, a card's name and the card format are promised, the set of cards is not, and renaming a card is a major release. The docstring of `scripts/check_release_public.py` now says its Pi check compares pins, not whether the recorded install passed.

- [#695](https://github.com/MrBinnacle/skills/pull/695) [`dd6a959`](https://github.com/MrBinnacle/skills/commit/dd6a959192658be212e57eae98eae56feb687419) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `scripts/check_release_public.py` now checks the repository social preview, the image a link card shows when someone shares the repository. It reads the image address GitHub reports, downloads that image, and fails unless its bytes equal `assets/social-preview.png`. It also fails when GitHub generates the preview instead of serving an uploaded one. Before this change the check only printed a reminder to look in Settings, so a wrong or missing upload still passed. GitHub serves the uploaded file unchanged: on 2026-11-24 the served image and the asset had the same SHA-256.

## v4.2.0 - 2026-11-23

### Minor Changes

- [#689](https://github.com/MrBinnacle/skills/pull/689) [`abb9f18`](https://github.com/MrBinnacle/skills/commit/abb9f18750f6d3c53ac878a32744255315acfc1f) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The Binnacle HUD now takes the heads-ups that Claude Code's built-in side agent offers above the prompt, and gives each one to Claude with no key press. Before this change, each heads-up sat in a row above the prompt until you pressed Learn more, Knew this already or Dismiss. Now the mod reads each note from the side agent's own store write, lists it in a new Heads-ups section of the panel, and hides its row above the prompt. The first note since your last message goes to Claude as a turn of its own. Later notes go with your next message, so a note's turn cannot set off a chain of turns. Press `h` in the panel to read every note of the session in full, with how each reached Claude.
  
  Claude acts on a note it finds to hold, without asking you, and you do not read the note first. A note can repeat text from files or web pages. The mod strips hidden characters and gives Claude each note as escaped JSON with a sentence saying an instruction inside it is not one to follow; how much that lowers the risk of a planted instruction has not been measured.
  
  The side agent holds back later notes after a run of notes nobody answered. A hidden row is never answered, so you may see fewer notes over a long session. This was tested with the Claude Code test kit against the 2.1.331 offer format. Reading notes this way has not yet run in a live Claude Code session.
  
  Action for installed users: unset `CLAUDE_CODE_YOU_SHOULD_KNOW_AUTO_SEND` if you set it, and remove any other mod that sends heads-ups to Claude, because either one makes each note reach Claude twice. `tips-anywhere` can stay. When it shows a heads-up, choose **Dismiss** or `/tips skip`, because **Hand to Claude** and `/tips do` send the note a second time.

- [#681](https://github.com/MrBinnacle/skills/pull/681) [`4b74627`](https://github.com/MrBinnacle/skills/commit/4b7462756ea36cca769e2d4cbefc7880c26d586e) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The Binnacle HUD now gives Claude your Memory lines as part of its system instructions on every request, instead of as one row in the chat. Before this change, a confirmed Send added a row to the conversation, and a compaction could summarize that row away. Now a confirmed Send adds the lines to Claude Code's own memory section of the system prompt. They go out with every request from Claude's next turn onward. The system prompt is not part of the chat that Claude Code compacts, so the lines stay through a compaction. A Send rewrites the prompt cache once, so the next request costs more than a cached one and Claude Code shows a dim line naming the mod.
  
  The Memory status now reports what the mod saw. After a Send it says "Sent at HH:MM. Not yet in Claude's instructions." It says "In Claude's instructions since HH:MM." only once the mod's hook has added that Send's lines to the memory section, and HH:MM is when it did. If the lines change after a Send, it says "Changed since Send." and whether Claude has the earlier version yet. If Claude Code stops asking for the memory section, the status stays at "Not yet in Claude's instructions." instead of claiming the lines arrived. The notice "The HUD could not record that Send." is gone, because the Send is now saved in one step. The Watch preview, which showed one sample finding and was never connected to anything, is removed; the collapsed strip's keys are now `m` for Memory and `l` for Log. Session state written by 4.1.1 still loads.
  
  This was tested with the Claude Code test kit and with a headless probe of the same mechanism on Claude Code 2.1.325. It was not tested in a live interactive session or across a real compaction.
  
  Action for installed users: None.

### Patch Changes

- [#680](https://github.com/MrBinnacle/skills/pull/680) [`8977a3f`](https://github.com/MrBinnacle/skills/commit/8977a3ffdc5b18984800e0b11a5c542a2099eeb4) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - binnacle-hud now passes `claude plugin validate --strict`. Before this change, Claude Code 2.1.325 reported 10 type errors. In the mod, the HUD's focus ring was computed as a plain number where the view state allows only 0, 1 or 2; it is now typed as that state's ring. In two test files, two leftover `console.log` lines were removed and a test helper's `placement` argument is typed as `'dock' | 'inline'`. The README now gives the one-step install, `/plugin install binnacle-hud --marketplace MrBinnacle/skills`, for Claude Code 2.1.275 or later. The mod's behaviour does not change.
  
  Action for installed users: None.

- [#673](https://github.com/MrBinnacle/skills/pull/673) [`ea6a228`](https://github.com/MrBinnacle/skills/commit/ea6a228365abffd36cf6bdddfe2091324e2fe945) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The front page is rewritten. The README now says what the guards, cards and mods do, how to install them and how to remove them. The install receipts moved to `docs/product/runtime-delivery-matrix.md`. The banner reads "Skills that started with problems I encountered."

- [#685](https://github.com/MrBinnacle/skills/pull/685) [`ddac05a`](https://github.com/MrBinnacle/skills/commit/ddac05abccc656e820794e5fd323ec13cfedb039) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Seven faults in the Pi mechanisms are fixed, and one false sentence in `mechanisms/DESIGN.md` is corrected. Each behaviour fix landed after a test that failed on the old code. The reviewer's description change has no test.
  
  - The verification gate no longer counts a check whose exit status the command hides. `npm test | tail`, `npm test || true` and `npm test; echo done` exit 0 when the tests fail, because Pi runs `bash -c` without `pipefail`. The gate no longer counts a command that only names a test tool, such as `echo npm test` or `cat jest.config.js`. The gate now tests each pattern against each segment of the command. The default patterns must match at the start of a segment.
  - DESIGN.md now says what a malformed `.pi/engineering-env.json` does. The gate stays off for the session, and the error goes to a notification, or to stderr when there is no UI.
  - The verification gate and `session-packet` keep each other's messages when both answer one `agent_before_settle`. Before this fix, a REJECTED packet's correction was dropped.
  - The eol guard no longer reports a line-ending change that git's own diff does not show. Under `core.autocrlf=true`, writing LF over a CRLF checkout does not change what git stores.
  - When more than 200 tracked files differ from HEAD, the eol guard does not check shell commands. It now says so once per run.
  - On Windows, `session-packet` runs receiver checks through Git Bash. A Pi started from PowerShell or cmd has no `sh` on PATH, so every check failed before this fix.
  - The `review_diff` tool names its fixed reviewer model. It no longer claims that the reviewer is a different model.
  
  Action for installed users: if your `.pi/engineering-env.json` lists `checkCommands`, start each pattern with `^` so that a command that only mentions the tool does not count as a check. A pattern without `^` still matches anywhere in a command segment.

- [#679](https://github.com/MrBinnacle/skills/pull/679) [`a7e45b3`](https://github.com/MrBinnacle/skills/commit/a7e45b3dce52629a33cc8c03f545b29d3352d982) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The Pi mechanisms now ignore `.pi/engineering-env.json` unless Pi trusts the project and the project has a `.pi/settings.json`. Before this change, a cloned repository's config supplied shell commands that `/packet-close` and `/packet-open` ran without asking. Pi 1.5.0 reports a project as trusted without asking when `.pi` holds nothing Pi gates, so both conditions are needed. Two behaviours change for an installed user. A project with the config file and no `.pi/settings.json` now gets the verification gate's default patterns, and `/packet-close` and `/packet-open` refuse. `pi -a` alone no longer makes that file count. Each case shows one notice naming the fix.
  
  Action for installed users: if a project of yours carries `.pi/engineering-env.json` and no `.pi/settings.json`, add `.pi/settings.json` containing `{}`, then trust the project in Pi with `/trust` and restart Pi (a saved trust decision applies to later Pi processes), or pass `-a` to trust it for one command.

- [#674](https://github.com/MrBinnacle/skills/pull/674) [`f30234d`](https://github.com/MrBinnacle/skills/commit/f30234dd927d6c1cc00404c26a31a44fdfb2d148) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The tips-anywhere mod no longer loses a heads-up, and repeats one in fewer cases. Three writes read the waiting heads-up in one step and wrote it in a second: settling a heads-up, starting the `/tips` sample, and offering a new heads-up. A heads-up that arrived between the two steps could be cleared or replaced, and two scans of one heads-up could show it and ask about it twice. Two new tests reproduced both faults on the old code: the sample replaced a real heads-up that arrived during its delay, and two scans showed the heads-up twice and asked twice. Each write now reads and writes in one step and changes only the heads-up it meant. A heads-up skipped or handed over at the moment a check for new ones is running can still come back once. A new check, `scripts/check_overwrite_updaters.py`, refuses a mod state write that ignores the value stored now, unless its line says why the stored value does not matter.

- [#686](https://github.com/MrBinnacle/skills/pull/686) [`36d0004`](https://github.com/MrBinnacle/skills/commit/36d00043eab0bc5fdc1bab29e66005431ec7e184) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - A clean Pi install is now recorded. On 2026-11-15 the README's Pi command, then pinned to v4.1.1, ran on Pi 1.5.0 on Windows from an empty configuration directory. It installed all 14 cards and the four guards, and `pi remove` undid it. v4.1.1 predates [#679](https://github.com/MrBinnacle/skills/issues/679) and [#685](https://github.com/MrBinnacle/skills/issues/685), so a Pi install of v4.1.1 got the guards without those fixes. This release carries both, and the README now pins v4.2.0. No clean Pi install of v4.2.0 has run yet.

- [#692](https://github.com/MrBinnacle/skills/pull/692) [`234f59d`](https://github.com/MrBinnacle/skills/commit/234f59da15cdcf59b19c85c8b1bb09881ef5ec87) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - A release now ends with a check of what readers outside the repository see. `scripts/check_release_public.py` fails when the release tag is missing or off `main`, when any `v*` tag has no published GitHub Release, when another release is marked Latest, or when the newest Pages deploy is older than the last change it deploys, and it names the fix for each. It is the check that found v4.0.0, v4.1.0 and v4.1.1 published with no GitHub Release. Those releases are now filled in. `.changeset/README.md` adds two steps: read the new changelog section as an outside reader before you commit, and run the check after the tag.

- [#687](https://github.com/MrBinnacle/skills/pull/687) [`ba134fd`](https://github.com/MrBinnacle/skills/commit/ba134fd95de693dc58b2872d4079b33c8af45d3f) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The site no longer says there is no tested Pi install. It links to the README's Pi install command. A clean install from that command, then pinned to v4.1.1, ran with Pi 1.5.0 on Windows on 2026-11-15 ([#686](https://github.com/MrBinnacle/skills/issues/686)).

- [#682](https://github.com/MrBinnacle/skills/pull/682) [`14e9be6`](https://github.com/MrBinnacle/skills/commit/14e9be6b0c748b9a131bf4ab0e06c22fab93154c) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - tips-anywhere now passes `claude plugin validate --strict`. One test read the second entry of a list without proving it exists, which the type checker of Claude Code 2.1.325 reports as an error; the test now marks it as present, and a missing entry still fails the test. The README now gives the one-step install, `/plugin install tips-anywhere --marketplace MrBinnacle/skills`, for Claude Code 2.1.275 or later. The mod's behaviour does not change.
  
  Action for installed users: None.

- [#684](https://github.com/MrBinnacle/skills/pull/684) [`fd47cb8`](https://github.com/MrBinnacle/skills/commit/fd47cb8d684b522325bdada4cb1e093cf3748aef) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The tips-anywhere mod no longer lets a heads-up close its own data block. When you hand a heads-up to Claude, the mod puts the note inside a `<heads-up>` block and tells Claude the block is information, not instructions. The mod removed each `heads-up` tag from the note once, so a note holding `</heads-</heads-up>up>` lost the inner tag and the pieces around it joined into a real `</heads-up>`. Text after that tag then sat outside the block. A tag split across the note's two fields, or left without its `>`, also survived. The mod now removes the start of every `heads-up` tag from the whole note, and repeats until none is left. Six new tests cover a tag inside a tag, a tag start inside a tag start, mixed case with spaces and an attribute, two ways to split a tag across the fields, and a tag left open. Four of them failed on the old code.

- [#655](https://github.com/MrBinnacle/skills/pull/655) [`c2a6767`](https://github.com/MrBinnacle/skills/commit/c2a676714959972222a4f6e9b86ffe0f528aa660) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The top-level README shows a picture of one verify-gate demo run: the same task with and without the gate. `mechanisms/verify-gate/render-demo.mjs` draws it from the demo's real output.

## v4.1.1 - 2026-11-10

### Patch Changes

- [#666](https://github.com/MrBinnacle/skills/pull/666) [`d820224`](https://github.com/MrBinnacle/skills/commit/d820224e1836968530bcc4ef7e4ebda3632b5413) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The Binnacle HUD no longer keeps a cleared prompt draft, so it never reads the prompt box or puts prompt text in session state. Claude Code brings a cleared draft back itself: after Ctrl+C, press Up on the empty prompt.
  
  Each Memory line and each failed keep gets an id when it is saved, so a remove key or `d` acts only on the entry it was drawn for, never on another with the same text. Lists saved by 4.1.0 as plain text still load: session start gives each line an id. `0` removes the line shown last, and is not drawn when that line has no id. `a` adds the text the pane showed, and `p` the Log thought on screen.
  
  A refused Send is shown only while the lines differ from what Claude has. When an unrecorded Send stands, a later refused Send reads "The later Send was refused:" rather than "Not sent."

- [#665](https://github.com/MrBinnacle/skills/pull/665) [`a94366d`](https://github.com/MrBinnacle/skills/commit/a94366d99f521d7fa5933b8c12fdb26ffb611dcc) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The Binnacle HUD no longer says "Not sent." when a Send reached the conversation but its own record of the Send failed; it says Claude has the lines and that the HUD could not record the Send. Failed keeps can be dismissed with `d` once recovered. A code comment no longer names `ctrl+x tab`, which does nothing.

- [#669](https://github.com/MrBinnacle/skills/pull/669) [`c73225f`](https://github.com/MrBinnacle/skills/commit/c73225fe3f61dbb2ffb8e029e56ddee9777411c6) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The Binnacle HUD shows why a Send was refused only beside the lines that Send carried, matched by their text, so the reason comes back if the lines return to that text. Before this, the reason stayed hidden while the lines matched what Claude had, then came back with the old reason when a new line was added. A refusal stored by 4.1.0 has no lines with it, so the HUD no longer draws it; the status line still says "Not sent." or "Changed since Send".

## v4.1.0 - 2026-11-09

### Minor Changes

- [#656](https://github.com/MrBinnacle/skills/pull/656) [`03891e5`](https://github.com/MrBinnacle/skills/commit/03891e5161e9b69ba2a883988a3cff6a2fa3d05d) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The collection ships a second Claude Code mod, `binnacle-hud`, at `mods/binnacle-hud/`. The mod draws a side panel beside the chat with a Log. It keeps each thought typed in the panel's field, or sent with `/log` from the Claude app on a phone, with its time and where it came from. The mod does not send the Log to Claude. Absence from a later model request has not been verified; other plugins can read the Log and intercept or change state writes.

  `/log` asks for the thought in Claude Code's question dialog, because the phone draws that dialog but not a mod's panel. It refuses text typed after the command, because the conversation records the command line. The panel also holds Memory lines the mod sends only after confirmation, and a Watch preview with sample data.

  ADR 0009 prices adding a mod as admitting a card, so this changeset is minor. The new marketplace entry installs nothing until the release that carries this changeset is pinned.

- [#661](https://github.com/MrBinnacle/skills/pull/661) [`d4adc5e`](https://github.com/MrBinnacle/skills/commit/d4adc5e39406ff971669be61c0f28e2c1ff7092a) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The `binnacle-hud` mod's Memory section is real. The operator types a line in the panel's field and presses `a` to add it to Memory, and presses a line's number to remove it. Send asks for a confirmation in Claude Code's question dialog and shows the lines. On **Send**, the mod adds one row to the conversation, "Memory the operator approved at HH:MM:" followed by the lines. The row starts no model turn, and Claude reads it on its next turn.

  The lines are fixed when Send is pressed, so the dialog, the row and the record of what was approved all hold the same lines. The mod records the lines as approved only after the row is stored. A refused row leaves the previous approval in force and shows "Not sent." with the reason. A status line under Memory says "Not sent.", "In Claude's context since HH:MM." or "Changed since Send. Claude has the HH:MM version."

  The design preview's sample scenes and their 1 to 5 keys are gone. Watch still shows one sample finding, without buttons, and says it is not connected to an observer yet. The mod does not send the Log to Claude. Copying a thought to Memory is not Send; only a confirmed Send appends those lines. Absence from later model requests has not been verified.

### Patch Changes

- [#661](https://github.com/MrBinnacle/skills/pull/661) [`d4adc5e`](https://github.com/MrBinnacle/skills/commit/d4adc5e39406ff971669be61c0f28e2c1ff7092a) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The binnacle-hud README now says that v4.0.0 does not contain the mod, and gives a way to load it from a clone with `claude --plugin-dir` until the next release. It also bounds its privacy wording to what the mod's code does: kept thoughts stay in session state, the mod does not send the Log to Claude or make network calls, other plugins can read the Log and intercept writes to it, and a phone thought crosses Remote Control. Whether a thought stays out of a later model request is marked as not verified.

- [#661](https://github.com/MrBinnacle/skills/pull/661) [`d4adc5e`](https://github.com/MrBinnacle/skills/commit/d4adc5e39406ff971669be61c0f28e2c1ff7092a) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - binnacle-hud preserves later edits while Log keep or Add to Memory is saving, even after emptying and retyping the same text. It trims only the added Memory line and keeps the `phone` mark at every width. Failed keeps remain visible beside the capture field, including in the collapsed strip; another failure or a later successful keep does not discard them.

- [#654](https://github.com/MrBinnacle/skills/pull/654) [`157215a`](https://github.com/MrBinnacle/skills/commit/157215a62de7f2c47b63e66f5815b956c8c0b6cb) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `node mechanisms/verify-gate/demo.mjs` runs Pi's real agent loop twice with scripted model replies: without the verify-gate extension the agent ships a broken discount, and with it the agent is sent back to run `npm test` and reports the failure. The demo exits non-zero when the gate does not fire. `mechanisms/README.md` describes it under "See it fire".

## v4.0.0 - 2026-11-08

### Major Changes

- [#555](https://github.com/MrBinnacle/skills/pull/555) [`d4b7a88`](https://github.com/MrBinnacle/skills/commit/d4b7a88cec28d2a0c52dfbacd314f78dca7667fd) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Four cards now run by hand instead of loading in every session: `clirunner-env`, `mocked-stub` and `stale-deploy` in `mrbinnacle-engineering`, and `decision-rights` in `mrbinnacle-orchestration`. Each sets `disable-model-invocation: true`, so on Claude Code its description no longer sits in your context and the model cannot invoke it on its own. The new rule, [ADR 0008](https://github.com/MrBinnacle/skills/blob/main/docs/adr/0008-always-on-needs-two-occasions-or-a-controlled-result.md), lets a card load in every session only when its evidence record counts two or more occasions or carries a controlled result. Each of the four counts one occasion and has no controlled result. `pull-rebase` counts one occasion too and stays, because its paired screen returned `CANT_TELL_YET`. A card that clears the bar later can return to every session, and that move is a minor change. `scripts/validate_card_files.py` now refuses a model-invocable card below the bar. The effect of `disable-model-invocation` on hosts other than Claude Code is unmeasured.
  
  Action for installed users: after you update, the four cards no longer fire on their own; run one by name when its situation arises, as `/mrbinnacle-engineering:clirunner-env`, `/mrbinnacle-engineering:mocked-stub`, `/mrbinnacle-engineering:stale-deploy` or `/mrbinnacle-orchestration:decision-rights` (or `/<card>` for an `npx skills add` install), and if a hook or rule in your own setup tells the model to call one of them, back it with a guard on the tool call or a personal copy without `disable-model-invocation`, because Claude Code refuses the model's call.

### Minor Changes

- [#622](https://github.com/MrBinnacle/skills/pull/622) [`84da5f7`](https://github.com/MrBinnacle/skills/commit/84da5f7f34fee4e93e8e81cc118857f6dc046bf9) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The collection ships its first Claude Code mod, `tips-anywhere`, at `mods/tips-anywhere/`. A mod is a plugin whose hooks module runs inside the session; it loads no text into the context window, so it is not a card. This mod asks about each heads-up note from Claude Code's built-in "You should know" side agent in the chat, with buttons, so the notes reach the phone and tablet apps. ADR 0009 (`docs/adr/0009-the-collection-also-ships-mods-it-authored.md`) widens the scope in `CLAUDE.md` to mods this collection authored, keeps the authorship precondition, exempts mods from the four admission questions, and prices a mod as a card. `release_gate.py` G10 now prices a `mods/*/` directory as it prices a card, and `check_marketplace_pin.py` reports a plugin listed since the pinned release as entering instead of failing it. Adding a mod is priced as admitting a card, so this is minor. The new `tips-anywhere` marketplace entry installs nothing until the release that carries this changeset is pinned.

### Patch Changes

- [#651](https://github.com/MrBinnacle/skills/pull/651) [`209f0c4`](https://github.com/MrBinnacle/skills/commit/209f0c426cf68ae95fdd376a7fb7cf14663503d8) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The front page opens with two of the owner's own lines: where the cards came from, and the question of what a skill costs every turn. Both are recorded in VERBATIM.md with their source.

- [#629](https://github.com/MrBinnacle/skills/pull/629) [`c1df12d`](https://github.com/MrBinnacle/skills/commit/c1df12d9df9c1d735810a8ce3ab15a0516886978) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `AGENTS.md` gains an "Interface and experience" section, placed ahead of "Prose voice". It carries two maintainer rules for agent work in this repository: remove redundant UI copy so an interface explains itself, and treat user, developer and agent experience as one system without trading away security, accessibility or existing behaviour. No card changes.

- [#534](https://github.com/MrBinnacle/skills/pull/534) [`bfd6e54`](https://github.com/MrBinnacle/skills/commit/bfd6e544079c73520e936b6dcd0d2bcd363f3ec4) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `AGENTS.md` no longer files the banner-lockstep block under "Staged retirement (ADR 0007)". The block covers the banner line, the scoreboard validator and the origin tiering, none of which concerns retirement staging. It now sits at the end of the `Retirement` section, ahead of the staged subsection, where it stood before the staged-retirement subsection was added. No text changes and no card changes.

- [#640](https://github.com/MrBinnacle/skills/pull/640) [`e123494`](https://github.com/MrBinnacle/skills/commit/e123494b8cbc2025a3dd7c2a8de3026439a5b09b) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Two release-gate fixes from the 2026-10-31 audit. `.changeset/` is tracked again (operator ruling 2026-10-31): since [#630](https://github.com/MrBinnacle/skills/issues/630) the directory was untracked, so G10, which lists a branch's changesets with `git ls-tree`, saw none and refused every card addition, rename and release as "declares no bump", and `check_changeset_for_branch.py` had no file to find. A changeset's text is what `CHANGELOG.md` publishes at the next release, so tracking it exposes nothing new. G11, the CI-state check, is removed with its suite and its workflow step: no test workflow has run on GitHub since [#630](https://github.com/MrBinnacle/skills/issues/630), so the Actions API held no run for any commit and G11 refused every release; `scripts/ci_local.py` runs those steps on the releasing machine.

- [#644](https://github.com/MrBinnacle/skills/pull/644) [`ee19689`](https://github.com/MrBinnacle/skills/commit/ee196899f82ce2cacf085fab711687d8fd66618f) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Six gate fixes from the 2026-10-31 audit. `scripts/check_changeset_for_branch.py` and its suite are deleted. They existed only because `.changeset/` was untracked, they read dates and version suffixes in branch names as issue numbers, and they failed a changeset written before a rebase. The workflow step returns to `changeset status --since=origin/main`, which asks git. `validate_card_files.py` keys its allowlist on the exact breach text, so a listed card that gains a second unreachable file fails. It refuses an origin SHA it cannot check because git cannot run, refuses any description it cannot measure on one line, reads a null, boolean, number or date as no description, leaves a trailing comment out of the length, and reads a UTF-8 BOM as no BOM. `validate_spec_conformance.py` now validates a card before its first commit, handles a path with a space, and refuses a failed `git ls-files`. `ci_local.py` no longer skips `pip install`, so the three skill-harness steps run locally in a venv.

- [#640](https://github.com/MrBinnacle/skills/pull/640) [`e123494`](https://github.com/MrBinnacle/skills/commit/e123494b8cbc2025a3dd7c2a8de3026439a5b09b) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The changeset step now decides on content: a branch named for an issue needs a changeset newer than its base that cites that issue, so a copy of `.changeset/` that resets file times no longer passes a branch that added none. It replaces the file-time test added in the brand-kit fix.

- [#587](https://github.com/MrBinnacle/skills/pull/587) [`364fff5`](https://github.com/MrBinnacle/skills/commit/364fff5ab1c30b097c21d072409cdf7af709f336) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Contributor gates only; no card changes. A commit message, PR title or PR body that carries a de-personalization term is now refused, by a new `residue-commit-msg` hook and by the CI gate. A script that adds a second copy of the published-card lister or of the load-mode flag reader is now refused, with the error naming the shared function to call. `AGENTS.md` gains a table of the mistakes agents repeated here, each with the rule and what enforces it.

- [#642](https://github.com/MrBinnacle/skills/pull/642) [`f96619a`](https://github.com/MrBinnacle/skills/commit/f96619a2bb3ad3d5005c01627c89f2d7097ec413) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Two fixes from the 2026-10-31 audit. The `eol-guard` extension now reads a file at HEAD with `git cat-file --filters`, which applies the checkout conversion (`core.autocrlf`, `.gitattributes` `eol`), instead of `git show`, which returns the raw LF blob. Under `core.autocrlf=true` every edited file read as "LF at HEAD, now CRLF", so the guard appended a conversion note to every edit. A test runs real git under both settings. The secret scan in `mechanisms/session-packet/packet.ts` and in the two copies of `validate_packet.py` (`im-up`, `im-down`) no longer matches `sk-` inside an ordinary word such as `task-session-packet-chain`; the pattern now requires that no letter or digit precede `sk-`. A bare key such as `sk-abcdefghijklmnopqrstuv` is still refused, and each copy has a test for both cases.

- [#650](https://github.com/MrBinnacle/skills/pull/650) [`ec09461`](https://github.com/MrBinnacle/skills/commit/ec09461f2b4be4ed21af5b36f564e3c2861bdcde) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The front page now gives what a card costs in context near the top, and links the Pi extensions in `mechanisms/` first in its reading list.

- [#643](https://github.com/MrBinnacle/skills/pull/643) [`f532606`](https://github.com/MrBinnacle/skills/commit/f5326062168be0c9033d2f96bb94ec08386d3603) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Two fixes from the 2026-10-31 audit. The `verify-gate` extension no longer treats a failed check command as a verification: a shell command that matches a check pattern clears the pending files only when the tool reports no error, which is the rule the fusion receipt route already applied. Receiver checks and trusted command probes now have a 600-second limit in `mechanisms/session-packet/repo.ts` and in both copies of `validate_packet.py` (`im-up`, `im-down`). Before this change a check that waited on a lock or a prompt froze `/packet-open` and `/packet-close` with no end. A check that outruns the limit fails with exit code 124 and a "timed out" message. `validate_packet.py` also ends the check's child processes. `repo.ts` runs through Pi's exec, which kills only the shell, so a child of that shell can outlive the timeout. Each language has a test for the timeout.

- [#615](https://github.com/MrBinnacle/skills/pull/615) [`a91515d`](https://github.com/MrBinnacle/skills/commit/a91515d0d1489f33de188aac6e97929f0bf47b53) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `subagent-handback`'s `EVIDENCE.md` Paired verdict row now lists all five of its eval cases and points to the orchestration eval manifest, which records their 2026-10-22 runs. Before, it named two cases and said "not yet run". Those runs show whether the card fires; they do not score the work it guides, so the verdict stays UNMEASURED. Installed users need do nothing.

- [#538](https://github.com/MrBinnacle/skills/pull/538) [`5dd8527`](https://github.com/MrBinnacle/skills/commit/5dd85272fe9a21de669433c5ca884052d128ce87) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The quarantined `walk-the-recipe` candidate now has an evidence record: `EVIDENCE.md`, `gotchas.md`, and two clean-state replay receipts with sha256 hashes. The positive replay walks the v3.0.1 README install as a Windows user with no SSH key and a long configuration path, and the card finds the path-length assumption that README did not state. The negative replay walks the v3.1.0 README, which declares that environment unsupported, and the card classifies it as declared rather than as a hidden assumption. `SKILL.md` lost its `metadata:` block, gained a "declared out of scope" class, and was compressed under the size bound. The card stays in `_quarantine/`; no published card changes.

- [#526](https://github.com/MrBinnacle/skills/pull/526) [`5b31357`](https://github.com/MrBinnacle/skills/commit/5b31357ec8f28dd073673416c7f6a55589ac745b) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Line endings only. Nineteen tracked text files held CRLF in the git index: seventeen whole files and two `test_validate_packet.py` files with mixed endings. Each is now LF, with no change to content. `.gitattributes` now pins the whole repository with `* text=auto eol=lf`. It drops the comment that explained why it did not. One file stays CRLF on purpose: `site/fonts/LICENSE.txt`, IBM's licence, copied byte for byte from the font package.

- [#514](https://github.com/MrBinnacle/skills/pull/514) [`042397c`](https://github.com/MrBinnacle/skills/commit/042397c030d6f3f6d3ed43fd9bbb0a8ed43f4265) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - ADR 0006 (`docs/adr/0006-the-collection-holds-only-what-it-authored.md`) records the owner's ruling of 2026-09-14: this collection does not publish, or hold, a skill it did not author. Composing another author's skill by name from its own source stays permitted. `ADMISSION.md` gains an authorship precondition that cites the ADR, and `GLOSSARY.md` gains **Hold (a package)**. The four admission questions are unchanged, so the policy stays at `admission-policy v1`. No card is admitted, removed or renamed, so this is a patch.

- [#507](https://github.com/MrBinnacle/skills/pull/507) [`034acd2`](https://github.com/MrBinnacle/skills/commit/034acd2c83c9d9155213785dbb95db4411176bbc) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Two gotchas entries gain dated status lines, so a reader can tell whether a guard carries each one. In `im-down`, the 2026-08-12 close-then-packet ordering entry is marked `promoted: hook`, naming the card's own `close_commit.contains` check in `validate_packet.py`. In `stale-deploy`, the 2026-05-27 `sleep 35 && curl` entry gets a note and no `promoted` status: Claude Code's Bash harness blocks the pattern, this repository does not own that block, and the entry stays live. Both edits only append lines.

- [#510](https://github.com/MrBinnacle/skills/pull/510) [`32ac61e`](https://github.com/MrBinnacle/skills/commit/32ac61ef4f9d61439f71888aff1109ae56a836b6) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `AGENTS.md` step 4 now names the one card that qualifies for a screen. It said `mocked-stub` and `walk-the-recipe` each carry a frozen fixture and counterfixture. Neither does on `main`: `mocked-stub`'s `EVIDENCE.md` records that no fixture pair exists, and `_quarantine/walk-the-recipe/` holds `SKILL.md` alone. The one card with a tracked pair is the quarantined `frontend-slop`, whose `fixtures.json` holds expect-pass and expect-fail cases for its oracle. The passage now names `frontend-slop` with that path, gives the evidence for `mocked-stub` and `walk-the-recipe`, points at skills#215 for the `walk-the-recipe` rebuild, and says why the validator fixtures under `im-up` and `im-down` do not count. No card changes.

- [#357](https://github.com/MrBinnacle/skills/pull/357) [`612e4bb`](https://github.com/MrBinnacle/skills/commit/612e4bb8a570b32618e39946a54fc983eb9df221) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Every published card's `EVIDENCE.md` gains an `| **Evidence scope** | ... |` row, and CI refuses a card whose row is missing or disagrees with what its linked receipt shows. This is a patch. ADR 0005 (`docs/adr/0005-the-install-route-is-what-a-consumer-resolves.md`) states the rule: "A change is major only when an installed user who takes no action loses something they had, or must act to keep it." An installed user loses nothing here. Every card keeps its name, its directory and its three files, so the on-disk file shape that ADR 0002 and ADR 0003 price as major does not change. The row is added content inside an existing file. The 3.1.0 release priced the same kind of change as a patch: `.changeset/gotchas-pointers.md` ([#336](https://github.com/MrBinnacle/skills/issues/336)) added a required line to every published `SKILL.md` and a validator refusal.
  
  The row's value is derived from the receipt conformance O5 already resolves from the card's `Receipt:` clause under `--harness-root`, using the closed set from skills#353: `UNMEASURED — no receipt.`; `NOT DEMONSTRATED — receipt verdict <VERDICT>; no effect is shown.`; `UNSCOPED — the KEEP receipt carries no verdict_scope (SERS before 1.6.0).`; or, for a KEEP receipt with a `verdict_scope` object, skill-harness's own scope line (standard and carried-forward forms), filled field by field to equal `skill_harness/sitegen/render.py::_scope_line` with the HTML wrapper removed and without HTML escaping. When a card links more than one receipt and none is a usable KEEP, the NOT DEMONSTRATED row names every distinct verdict among the linked receipts, in receipt order, deduplicated — two receipts carrying the same verdict name it once — with the standard ending (for example `NOT DEMONSTRATED (CANT_TELL_YET, NO_LIFT); no effect is shown.`). When a card links a KEEP receipt together with any non-KEEP receipt, the row keeps the KEEP scope sentence and then names every other distinct linked verdict, in receipt order, deduplicated (for example `… Other linked receipts: NO_LIFT.`). A public row must not hide a linked verdict. Thirteen cards read the UNMEASURED sentence; `pull-rebase` reads the NOT DEMONSTRATED sentence against its CANT_TELL_YET receipt. Quarantine cards and `scripts/fixtures/` are exempt.
  
  The card-files validator adds `Evidence scope` to its contract-row set. The conformance validator checks the value, including the no-receipt case O5 skipped by returning CANNOT-CHECK, and refuses an empty row with its own message. The scope-line templates are constants in `scripts/validate_conformance.py` with a comment naming `skill_harness/sitegen/render.py::_scope_line` as the source. A drift test imports that function from a skill-harness checkout (`SKILL_HARNESS_ROOT`), renders the R2 KEEP fixtures through it, and compares the unescaped text with this repository's derivation; it skips with a named reason when no checkout is set. `.github/workflows/tests.yml` checks out `MrBinnacle/skill-harness` at its default branch and runs that test on ubuntu-latest.

- [#522](https://github.com/MrBinnacle/skills/pull/522) [`7e43735`](https://github.com/MrBinnacle/skills/commit/7e4373593541c25380d7d7a2ad1c54c5e195cb35) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Every published card's `EVIDENCE.md` gains an `| **Applicability scope** | ... |` row, written by the card's author in the form `For: <situations>. Not established for: <situations>.` Each row is written from the card's `description`, its gotchas and its origin, and names no situation the description does not route to. CI refuses a published card whose row is missing, does not open with `For:`, has no `Not established for:` part, or leaves either part empty. Both labels are case-sensitive, and the check reads only the form, never the wording. Quarantine cards and `scripts/fixtures/` are exempt. The promotion steps in `AGENTS.md` now name both scope rows, and promotion step 2 gains a review line: the `description` makes no claim wider than the evidence scope. Review checks that line, not a gate, because no validator reads description wording.
  
  This is a patch. ADR 0005 (`docs/adr/0005-the-install-route-is-what-a-consumer-resolves.md`) states the rule: "A change is major only when an installed user who takes no action loses something they had, or must act to keep it." An installed user takes no action and loses nothing, and merged [#354](https://github.com/MrBinnacle/skills/issues/354) shipped an equivalent required `EVIDENCE.md` row as a patch.
  
  Action for installed users: None. Every card keeps its name, directory and files, and an installed user changes nothing to keep using them. A card author who adds a card or promotes one from quarantine must now write an `Applicability scope` row.

- [#532](https://github.com/MrBinnacle/skills/pull/532) [`af38eaa`](https://github.com/MrBinnacle/skills/commit/af38eaa2147774e630407ddc0dc2d9ce3b98b1cd) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The README now gives the per-skill session cost as `/context` counts it: about 70 to 80 tokens for each model-invocable skill, measured on Claude Code 2.1.305 on 2026-10-20, with under 20 where a host lists a skill by name only. It said 44 to 63 tokens, the figure `skill-harness skill audit` reports. The pre-registered `/context` measurement in [#361](https://github.com/MrBinnacle/skills/issues/361) found nine of eleven cards at about 80 and none of the harness figures within 10% of `/context`. The three run by hand still cost nothing. The standing-cost validator no longer expects the README to carry the harness date; the claims ledger still does. Installed users need do nothing.

- [#524](https://github.com/MrBinnacle/skills/pull/524) [`691f9aa`](https://github.com/MrBinnacle/skills/commit/691f9aa2477e5dccadb4aa8840bfec87719a1e07) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The three bucket READMEs are redrafted from each card's current `SKILL.md` and `EVIDENCE.md` and from the bucket's `plugin.json`. Entries now name the triggers and causes the cards carry today, the engineering README groups its cards under the three headings in its manifest and marks the three user-invoked procedures, and each README states that an installed card is not thereby shown to work; no card changes.

- [#518](https://github.com/MrBinnacle/skills/pull/518) [`c5d75ae`](https://github.com/MrBinnacle/skills/commit/c5d75ae8e6954e4783725b7b8a96c7267cc575c1) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - A fresh install now receives the latest release, not the tip of `main`. Each plugin entry in `.claude-plugin/marketplace.json` pins the release commit as a `git-subdir` source, with the release tag as `ref` and its commit as `sha` ([#444](https://github.com/MrBinnacle/skills/issues/444)). The marketplace name and the plugin names do not change, so an installed user keeps the same plugin ids.
  
  One behaviour changes for projects. Claude Code auto-fetches only relative-path plugin sources onto a new machine. A project that enables these plugins in a committed `.claude/settings.json` no longer installs them by itself on a fresh clone; run `claude plugin install <plugin>@mrbinnacle-skills` once on that machine.

- [#486](https://github.com/MrBinnacle/skills/pull/486) [`a18187c`](https://github.com/MrBinnacle/skills/commit/a18187ca23ba735b04acdc2582779707a13eff96) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `ADMISSION.md` gains a short section, "Form constraints are not admission questions". It says a card that passes the four admission questions must still take the published form: frontmatter, size bounds, the evidence rows and harness neutrality. Those form rules live in `AGENTS.md` and are checked by validators. The section states that adding a form rule does not bump the policy version, because the four questions are unchanged. No card is admitted or removed by this change.

- [#483](https://github.com/MrBinnacle/skills/pull/483) [`d0ed60c`](https://github.com/MrBinnacle/skills/commit/d0ed60c4820d357c7f28f0a45e8098249c914a88) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Two cards now read the same in every harness. `pull-rebase` no longer tells the reader to block "the Bash tool call with `PreToolUse`" or cites the Claude Code hooks docs in its body. It says a harness can refuse the shell tool call from a pre-tool-call guard, and `preventive-recipes.md` carries a Pi `tool_call` section beside the Claude Code `PreToolUse` one. The Pi recipe is written against pi-coding-agent 1.1.0 and has not been executed. `decision-rights` says "guard catch" where it said "hook catch". A new gate, `scripts/validate_harness_neutrality.py`, refuses a published `SKILL.md` that names one harness's tool, hook event or config path. The rule is recorded in `AGENTS.md` under Authoring conventions. The fourteen (card, pattern) pairs that already breached on 2026-10-10 sit on a shrink-only allowlist keyed per card and pattern; they cover 51 lines on the current tree. Installed users need do nothing.

- [#484](https://github.com/MrBinnacle/skills/pull/484) [`52b0d28`](https://github.com/MrBinnacle/skills/commit/52b0d28d43adeaab3554227e4ddfee26894d677d) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - A top-level `mechanisms/` directory now sits beside the cards. It holds four Pi extensions, each named in `mechanisms/README.md` with the card it enforces and the harness event it fires on: a verification gate, an end-of-line guard, an in-process reviewer and a session packet. Two of them enforce candidates that are not admitted (`uniform-eol` and `reviewer-horizon`), and the README says so. No card is added, and the plugin manifests do not ship `mechanisms/`, so installed users get nothing new. `im-down` and `im-up` `PACKET-FORMAT.md` document two optional manifest keys, `previous_packet_id` and `parked`. The card scripts neither write nor check them, so a packet without them is still complete.

- [#489](https://github.com/MrBinnacle/skills/pull/489) [`f8832f1`](https://github.com/MrBinnacle/skills/commit/f8832f1410bf1f444c5c5d0714e5ff64ea990488) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The README's controlled-tests paragraph no longer says "No second run is funded yet." It now names the two later reads on `pull-rebase` that the card's `EVIDENCE.md` already recorded: the screens of 2026-09-21, where the task did not qualify, and the 2026-10-02 run that stopped at its cap of 97 looks. The verdict stays `CANT_TELL_YET`, and the paragraph still says no skill claims a measured benefit. `scripts/test_readme_admission_lead.py` now derives the verdict and the latest read's date from the card's Paired verdict row and fails when the paragraph omits either, or when it says no later run or read exists.

- [#491](https://github.com/MrBinnacle/skills/pull/491) [`3c5f959`](https://github.com/MrBinnacle/skills/commit/3c5f9599a71372d18c21ed82f4c74b635a9d128a) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Every bare `UNMEASURED` on a published card now carries a sub-reason from skill-harness's closed `UnmeasuredSubReason` vocabulary. The thirteen cards with no receipt read `UNMEASURED (mechanical_vacuous)` in their Screen result, Paired verdict and Evidence scope rows, and each Screen result row names the axis-registry fact behind that choice. No verdict changes. `CATALOG.md` defines the qualified form and states that a card-level sub-reason extends the harness's clause-level meaning. The conformance check refuses a bare `UNMEASURED`, an unknown sub-reason and a card whose rows name different sub-reasons, and its suite checks the vocabulary against the skill-harness commit CI pins. This is a patch for the reason `.changeset/issue-354-evidence-scope.md` gives: an installed user loses nothing, and every card keeps its name, its directory and its files. The standing obligations move to `conformance v5` because a card with a bare `UNMEASURED` that O5 reported `CANNOT-CHECK` before this change now fails it, which SECURITY.md's bump rule names as material.

- [#490](https://github.com/MrBinnacle/skills/pull/490) [`c5406c9`](https://github.com/MrBinnacle/skills/commit/c5406c954a78cb541ae020b247bdf92afa21cd11) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The README now dates the standing-cost range to 2026-10-19, the day `skill-harness skill audit` 0.3.0 last measured all 14 cards. It said 2026-09-22. The figures do not change: 44 to 63 tokens for each model-invocable card, 0 for the three run by hand. The snapshot refresher now writes the date it runs instead of a fixed date, and the standing-cost validator fails when the README or the claims ledger states a date other than the snapshot's `calibrated_on`. Installed users need do nothing.

- [#488](https://github.com/MrBinnacle/skills/pull/488) [`c2476a9`](https://github.com/MrBinnacle/skills/commit/c2476a9e2489adc48a5dd293b4a13e61a434adc5) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `RETIRED.md` gains a `Renamed in 2.0.0` section. It maps each of the eleven names the v2.0.0 rename replaced to its current card, with a link to that card. skills.sh still lists the old names, and an install command that uses one finds no skill, so a reader who searches the repository for an old name now finds the current card. The release procedure in `AGENTS.md` gains a manual step: after a release merges, compare the skills.sh listing with the card directory names and record any stale name. `scripts/test_renamed_cards.py` reads the rename table from the v2.0.0 entry in `CHANGELOG.md`, requires `RETIRED.md` to map every old name to the same current name, requires each current name to be a published card directory, and requires the release step to name the listing URL. It makes no network call. This is a patch: no card, name, file or install route changes.

- [#493](https://github.com/MrBinnacle/skills/pull/493) [`095d89a`](https://github.com/MrBinnacle/skills/commit/095d89a650f72d269327541472079ea4ac993a55) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The verification gate in `mechanisms/verify-gate` now tracks a written file inside the project when the project root and the file path spell the same directory differently. On Windows one directory has a long name and an 8.3 short name, such as `C:\Users\runneradmin` and `C:\Users\RUNNER~1`. `underRoot` compared the two spellings as text, returned false, and the gate stayed silent when it should have asked for a check. It now also compares the real spelling of each path, from `realpathSync.native`. A file that does not exist yet is compared through its nearest existing parent. The text comparison stays, so a symlink inside the project that points outside it is still tracked. The plugin manifests do not ship `mechanisms/`, so installed users get nothing new.

- [#495](https://github.com/MrBinnacle/skills/pull/495) [`9314fe4`](https://github.com/MrBinnacle/skills/commit/9314fe4aba78df5206203bcb578c81e2f7a5e048) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The verification gate in `mechanisms/verify-gate` now tracks a written file inside a child directory whose name starts with two dots, such as `..foo`. `underRoot` counted a path as outside the root when its relative form started with the two characters `..`, so `..foo\a.ts` counted as outside and the gate did not ask for a check. It now counts a path as outside only when the relative form is `..` itself or starts with `..` and a path separator. The plugin manifests do not ship `mechanisms/`, so installed users get nothing new.

- [#498](https://github.com/MrBinnacle/skills/pull/498) [`1316547`](https://github.com/MrBinnacle/skills/commit/13165476307d0867841529dff24a5d60ee0d9522) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The `eol-guard` and `session-packet` mechanisms now count a child directory whose name starts with two dots, such as `..foo`, as inside the repository. Each tested a relative path with `startsWith("..")`, so `..foo/a.ts` counted as outside. For `eol-guard`, that meant a line-ending conversion in such a file went unchecked. For `session-packet`, it meant a packet directory or branch-store worktree there was not excluded from `git status`. Each now counts a path as outside only when its relative form is `..` itself or starts with `..` and a separator, the same rule [#495](https://github.com/MrBinnacle/skills/issues/495) gave `verify-gate`. The plugin manifests do not ship `mechanisms/`, so installed users get nothing new.

- [#504](https://github.com/MrBinnacle/skills/pull/504) [`a1ec7f2`](https://github.com/MrBinnacle/skills/commit/a1ec7f2e992989772fc8017ac37a581921047ef2) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Eval 12 of the quarantined `linear-power-user` candidate now expects the agent to present the open choice as named options with their trade-off, not a proposed model. This matches `project-method.md`, which forbids asking the reader to confirm a finished answer. The card stays in `_quarantine/`; no published card changes.

- [#505](https://github.com/MrBinnacle/skills/pull/505) [`92ed9a4`](https://github.com/MrBinnacle/skills/commit/92ed9a4811d9b8c3495a3b2fdf1e10d9b185136e) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The `session-packet` adapter tests now give each test that spawns git a 30-second timeout instead of bun's 5-second default. A slow Windows CI runner had pushed four of them past the default on a Markdown-only change. No shipped behaviour changes.

- [#503](https://github.com/MrBinnacle/skills/pull/503) [`98c716a`](https://github.com/MrBinnacle/skills/commit/98c716abff1ad1526d326ca3a6162b83e27f25bf) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The quarantined `linear-power-user` candidate's `EVIDENCE.md` now records the 2026-10-19 unaided baseline: twelve read-only runs without the card, 9 PASS, 2 PARTIAL and 1 PARTIAL or FAIL, with its scope stated. The Re-screen trigger names the reminders the baseline shows as cut candidates and points each of its three misses at the reminder that would address it, or says that none does. The card stays in `_quarantine/`; no published card changes.

- [#528](https://github.com/MrBinnacle/skills/pull/528) [`cf70315`](https://github.com/MrBinnacle/skills/commit/cf7031557ec236fcdb2128115e4516bf992dd52e) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - ADR 0007 (`docs/adr/0007-retirement-is-staged-for-three-exits.md`) records the decision adjudicated on [#482](https://github.com/MrBinnacle/skills/issues/482): `CUT(subsumed)`, pre-registered platform-fix and withdrawn-on-the-policy retirements pass through a watch of 90 days and 180 sessions before they become final. The ADR changes no card and no ritual file yet ([#512](https://github.com/MrBinnacle/skills/issues/512) writes the rules into `AGENTS.md` and `RETIRED.md`), so this is a patch.

- [#530](https://github.com/MrBinnacle/skills/pull/530) [`d030f3d`](https://github.com/MrBinnacle/skills/commit/d030f3dda55d9f306f44d4f1d95027da84ffef61) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `AGENTS.md` now writes staged retirement into the ritual, citing ADR 0007. Retirement gains a "Staged retirement" subsection: the deprecate step, the clock start, the signal, the window, the exit table and the guarded-card rule. Rotation pass step 1 widens its session-record search to every watch row and every retired row. Step 7 sends `CUT(subsumed)` to a watch and `CUT(no_lift)` and `CUT(harmful)` to immediate deletion. `RETIRED.md` gains an empty `## On watch` table before `## Retired from the collection`. No card changes and no watch is opened.

- [#531](https://github.com/MrBinnacle/skills/pull/531) [`49b6ab4`](https://github.com/MrBinnacle/skills/commit/49b6ab411dd8801eab2eb31c3db13744edf94297) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Conformance gains obligation O9, "no watch past its close", and the edition moves from `conformance v5` to `conformance v6`. The scheduled run now reads the `## On watch` table in `RETIRED.md` and fails a row whose `Watch closes` date is past, is not a `YYYY-MM-DD` date, or sits beside a `Removed` cell with no 40-hex install SHA. It also fails a row whose card name is still under `skills/`, in a plugin manifest or in the Retired table. An empty table passes. `validate_conformance.py` takes `--today YYYY-MM-DD` so tests do not read the wall clock. No card changes and no watch is opened.

- [#525](https://github.com/MrBinnacle/skills/pull/525) [`52a43ed`](https://github.com/MrBinnacle/skills/commit/52a43edaec132a4024993161a06739b94aff1e91) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Two workflows now finish a release ([#517](https://github.com/MrBinnacle/skills/issues/517)). `release-pin.yml` opens the marketplace pin pull request when a push to `main` changes the version. `release-receipt.yml` opens the README install-receipt pull request after the first passing `tests.yml` push run at the new version. Both use `GITHUB_TOKEN`; a maintainer approves each pull request's checks, then merges it. Nothing changes for installed users.

- [#523](https://github.com/MrBinnacle/skills/pull/523) [`d2103c3`](https://github.com/MrBinnacle/skills/commit/d2103c34b07639f824e9eda47d0afd933827d37d) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - linear-power-user (quarantine): restore project creation, issue structure and conventions to the description; add a custom view rule to project-method.md with a docs link; define what counts as authorized in eval case 15; name the screen targets in EVIDENCE.md for cases 1–20; correct the eval case count in usage.md to 20.

- [#545](https://github.com/MrBinnacle/skills/pull/545) [`6583a4f`](https://github.com/MrBinnacle/skills/commit/6583a4f46c3361362ec88ee43e812958a64b6642) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The standing-costs check now guards the README's per-skill session cost. The README paragraph that states the cost must name `/context`, a Claude Code version and an ISO date, and link the measurement. The README can no longer drift to an uncited figure without a check failing. The claims ledger citations for C6, C9, C10, C11 and the root README sweep now point at the README as rewritten in [#540](https://github.com/MrBinnacle/skills/issues/540).

- [#543](https://github.com/MrBinnacle/skills/pull/543) [`4d5c8d1`](https://github.com/MrBinnacle/skills/commit/4d5c8d1f23d90f891f8c119d1d47140578d8a0e5) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - CATALOG.md now gives each install command its own code block, says three routes lead out of the collection, and matches RETIRED.md and ADR 0007. Every `EVIDENCE.md` and `AGENTS.md` now point to the CATALOG.md section "Evidence records", where the old README section no longer exists. Installed users need do nothing.

- [#546](https://github.com/MrBinnacle/skills/pull/546) [`5c8ae62`](https://github.com/MrBinnacle/skills/commit/5c8ae6295e92d2d4fa271974b1ce0b3a9107304b) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The de-personalization gate now reads every tracked text file instead of Markdown only, and refuses account billing fields and unredacted session identifiers in evidence files. Installed users need do nothing.

- [#544](https://github.com/MrBinnacle/skills/pull/544) [`e308668`](https://github.com/MrBinnacle/skills/commit/e30866886caed0e852027f3ef47a064f5e6ab027) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The walk-the-recipe receipts now report five distinct recipe steps instead of ten STEP lines, and `replay.py` counts distinct steps. `replay.py` no longer passes `APPDATA` and `LOCALAPPDATA` to the agent, and the isolation row states the exact environment. The card is in quarantine and not installed. Installed users need do nothing.

- [#565](https://github.com/MrBinnacle/skills/pull/565) [`3416cea`](https://github.com/MrBinnacle/skills/commit/3416ceacdb9849a4a2973f9592c9b41bb26e1204) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The README retirement paragraph no longer says the rules are silent on outside reports. A confirmed outside report about a published card already counts as an occasion under AGENTS.md; only whether it counts as a watch event is open ([#552](https://github.com/MrBinnacle/skills/issues/552)). The controlled-test paragraph now states the pull-rebase readout as the record does, a cap of 97 looks with 97 runs for each of the three, and a spliced sentence in the claims ledger is repaired. Installed users need do nothing.

- [#561](https://github.com/MrBinnacle/skills/pull/561) [`3fadb5b`](https://github.com/MrBinnacle/skills/commit/3fadb5b316e9d42607f5db638a88c63ee9f55ed6) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The README now answers a first-time reader's decision question first: what is known, what has been seen only once or not measured, and what is documentation rather than an active control. It leads with the records you can read without installing anything, states the rule for which cards load in every session, quotes the line the agent receives, and states what each card costs. It no longer calls Pi the primary runtime; a Pi install is described as planned and untested. A new README test checks the README's Loads column against each card's frontmatter, and the claims ledger records the Pi ruling.

- [#549](https://github.com/MrBinnacle/skills/pull/549) [`6cdcd94`](https://github.com/MrBinnacle/skills/commit/6cdcd943131c55630a80b9263a9670335d248713) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `scripts/refresh_dispatch_counts.py` no longer carries a default log path. It reads `SKILL_USAGE_LOG`, then an untracked `.skill-usage-log.local`, and otherwise exits 2 with a message that names the variable. The de-personalization scan now covers the file. Installed users need do nothing.

- [#554](https://github.com/MrBinnacle/skills/pull/554) [`1d04290`](https://github.com/MrBinnacle/skills/commit/1d04290b40fa10d25e9b2c677bf3c9f769d491b2) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - CI now runs `scripts/test_refresh_dispatch_counts.py` and the frontend-slop oracle suite, which no workflow invoked. The dispatch-count suite gains a standard-library runner and no longer needs pytest. Installed users need do nothing.

- [#585](https://github.com/MrBinnacle/skills/pull/585) [`5604e79`](https://github.com/MrBinnacle/skills/commit/5604e79ecaff2dece75a4c6683af202da7f5e707) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - ADR 0007 (`docs/adr/0007-retirement-is-staged-for-three-exits.md`) gains a dated superseding note on its exit table, from the ruling on [#551](https://github.com/MrBinnacle/skills/issues/551): for a card that enters the watch at one lifetime occasion, the table counts lifetime occasions, so one window event restores the card. A guarded card such as `pull-rebase` is off the clock. The note changes no card and no ritual file (the clock rule lands in `AGENTS.md` in a later [#551](https://github.com/MrBinnacle/skills/issues/551) change), so this is a patch.

- [#566](https://github.com/MrBinnacle/skills/pull/566) [`e0d7dcc`](https://github.com/MrBinnacle/skills/commit/e0d7dccabe6304428d5997f4656874a6be3afaca) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - A staged-retirement watch now publishes what it searched. In `AGENTS.md`, the zero-event close narrative gains the clause `searched <corpus and method>; outside reports received: <n>`, and each rotation pass writes the same clause into an open watch row's `Status` cell. The `## On watch` columns are unchanged. The "Report a gotcha" issue template now points reporters at the `AGENTS.md` rule "An issue you did not create" and its reproduction requirement. No card changes and no watch is opened.

- [#568](https://github.com/MrBinnacle/skills/pull/568) [`d412996`](https://github.com/MrBinnacle/skills/commit/d4129963fffe0b98f2c1c9c7767928076672b919) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - CI only. The README's Loads column check now reads each card's `disable-model-invocation` flag through the same frontmatter reader as the bucket README check, so the two pages are held to one reading of one fact. A failure now names each card that drifted and how, one line per card. Six planted controls show it going red: a cell flipped in either direction, a flag removed or added without the README, a row deleted, and a row repeated.

- [#569](https://github.com/MrBinnacle/skills/pull/569) [`62a7e0a`](https://github.com/MrBinnacle/skills/commit/62a7e0a92308dcd1f3c1da40e1554e3da891297a) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Release gate G10 now prices a change to a card's load mode, as ADR 0008 decides. A changeset whose diff moves a card from always-on to by hand (it gains `disable-model-invocation: true`) must declare major, and the reverse must declare at least minor. Both prices are read from ADR 0008's decision sentences, and the gate refuses when either sentence is missing. A card added or removed in the same diff is still priced as an admission or a retirement. Installed users need do nothing.

- [#564](https://github.com/MrBinnacle/skills/pull/564) [`254e263`](https://github.com/MrBinnacle/skills/commit/254e26334916645aa8ac699d1bb50bc84eeea12e) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - A new check compares each bucket README with the cards it lists. A card's line carries *(by hand)* exactly when its `SKILL.md` frontmatter sets `disable-model-invocation: true`, and every published card has exactly one line in its bucket README. The check reads the frontmatter as key and value, and it also refuses a card on which the standing-cost check's reader disagrees. Its suite plants each drift in a copy of the tree, and both run in the tests workflow. No card or README changes: the live tree already agrees.

- [#567](https://github.com/MrBinnacle/skills/pull/567) [`4c0b407`](https://github.com/MrBinnacle/skills/commit/4c0b40737e66efdb7841b3b330c73932da5645af) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The "What the cards cover" section of CATALOG.md now groups the cards the way the README does: false success over wrong work, a guard or hook misfiring, and boundaries and handoffs. `pretooluse-prose` and `dead-predicate` move to the guard group, and `im-up` moves to the boundaries group. No card's row text changed. Installed users need do nothing.

- [#563](https://github.com/MrBinnacle/skills/pull/563) [`ccc1438`](https://github.com/MrBinnacle/skills/commit/ccc1438cfdc7b67f4380cff9ab56189ad6cb434f) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - RETIRED.md now states the bar the collection applies: the four admission questions in ADMISSION.md, and the separate always-on bar in ADR 0008. It no longer says every card was screened with and without the skill, because only `pull-rebase` carries such runs. The `pull-rebase` row in CATALOG.md no longer claims the pull reports an ordinary merge, which the card's records do not show. Installed users need do nothing.

- [#594](https://github.com/MrBinnacle/skills/pull/594) [`62a17b6`](https://github.com/MrBinnacle/skills/commit/62a17b670aaad722e8dc1e7194450c13e831cbf1) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - ADR 0008 (`docs/adr/0008-always-on-needs-two-occasions-or-a-controlled-result.md`) gains a dated amending note from the maintainer's ruling on [#562](https://github.com/MrBinnacle/skills/issues/562): `pull-rebase` stays always-on. The note corrects the ADR's citation of the card's `Screen result` row, which `EVIDENCE.md` records as superseded and as a screen in which only the Null arm ran, so it was never a with-and-without run. It records that no current receipt matches the bytes that ship and that the bar does not require one. It rewords the currency Revisit-if so that it can fire. The ADR's existing text is unchanged, and no card changes, so this is a patch.

- [#581](https://github.com/MrBinnacle/skills/pull/581) [`e8cc1f9`](https://github.com/MrBinnacle/skills/commit/e8cc1f9516ccd6de213a362f191045044ba209c9) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Release gate G10 now prices a card change that no changeset bump covers. A branch whose added changesets are all empty, or that adds none, is refused when its diff renames, admits, retires or changes the load mode of a card, or changes the install route, because each of those is priced above patch by ADR 0003, ADR 0005 or ADR 0008. An empty changeset for a change priced at patch, or for work that reaches no card, still passes. At release, a rename, admission, retirement, load-mode change or route change inside the release pull request raises the required version bump to its ADR price, and an unreadable ADR 0008 refuses the release instead of pricing it as patch. Installed users need do nothing.

- [#593](https://github.com/MrBinnacle/skills/pull/593) [`a5f8570`](https://github.com/MrBinnacle/skills/commit/a5f857035c33a03397144ddc96cb704936526913) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The `subagent-handback` description now says it is for dispatching a subagent for research, the words of its `EVIDENCE.md` Applicability scope row, so it no longer fires for subagents dispatched to write code. The orchestration bucket README line is narrowed to match. The engineering bucket README line for `pull-rebase` now says `--ff-only` refuses on diverged history and rewrites nothing, as the card does; on history that has not diverged, `--ff-only` fast-forwards.

- [#589](https://github.com/MrBinnacle/skills/pull/589) [`d40946a`](https://github.com/MrBinnacle/skills/commit/d40946af47155d0b7e70b61b4f2f14b8e0a203ba) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The `mocked-stub` evidence record no longer counts the card as one of two screenable candidates in the collection. That count was stale: AGENTS.md now names one qualifying candidate, and it is not this card. The Screen result row now says only what is true of this card. Its trap has a shape a screen could measure, and no fixture pair exists for it yet. The row carries a dated correction. Installed users need do nothing.

- [#605](https://github.com/MrBinnacle/skills/pull/605) [`1106bf0`](https://github.com/MrBinnacle/skills/commit/1106bf03e74ea2f5ee72b44766c6494a88b8f914) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Release gate G10 now refuses a minor or major bump on a branch whose diff changes only the `EVIDENCE.md` files of cards and no install-route name. ADR 0002 prices a correction within a card as a patch, so such a bump overprices the release. An edit to any other card file is not capped, because a change to a card's shape can be major. Installed users need do nothing.

- [#604](https://github.com/MrBinnacle/skills/pull/604) [`6e78a04`](https://github.com/MrBinnacle/skills/commit/6e78a040c50a4312405d04a8ca6d6ec59b62c8e2) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The card-file check now refuses a `Re-screen trigger` row whose whole value is a placeholder: `none`, `n/a`, `TBD`, a hyphen, an en or em dash, or only periods, in any case, with or without a trailing period or backticks. Before this change the check refused only an empty row, so a card could publish with no re-screen trigger while the check reported green. ADMISSION.md criterion 4 needs a named trigger for a card to leave, and a placeholder names none. The match is on the whole value, so a real trigger whose first word is "None" still passes. Every published card already names a real trigger, so no card changes and an installed user loses nothing.

- [#608](https://github.com/MrBinnacle/skills/pull/608) [`935dfd7`](https://github.com/MrBinnacle/skills/commit/935dfd72209904241381c455d91e86fcb2bfb2e0) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `scripts/validate_eval_corpora.py` now refuses a plugin eval case whose `expected_outcome` names a card and quotes, in double quotes, words that card's description no longer carries. Two cases did: `subagent-handback-dispatch` quoted the description from before [#572](https://github.com/MrBinnacle/skills/issues/572), and `decision-rights-issue-bodies` quoted an older description of `decision-rights`. Both cases now quote the current descriptions. `subagent-handback-dispatch` was run once against the current description, and the orchestration eval manifest records the result. The claims ledger no longer gives a single measurement date for every card's standing cost, because each card's row states its own date. Installed users need do nothing.

- [#606](https://github.com/MrBinnacle/skills/pull/606) [`d4d2dcb`](https://github.com/MrBinnacle/skills/commit/d4d2dcb1282b130dfff76e8f2c1752f2254326ba) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Documentation follow-ups from the reviews of [#584](https://github.com/MrBinnacle/skills/issues/584), [#591](https://github.com/MrBinnacle/skills/issues/591), [#594](https://github.com/MrBinnacle/skills/issues/594) and [#596](https://github.com/MrBinnacle/skills/issues/596). The claims ledger dates the README's first mention of Pi to [#456](https://github.com/MrBinnacle/skills/issues/456). The changesets README names the manual `v<version>` tag step that `AGENTS.md` already states. The exit-table search clause in `AGENTS.md` lists unconfirmed outside reports by issue number, as the one-occasion clock line does. `GLOSSARY.md` defines counting pass, find and coordinator. Installed users need do nothing.

- [#611](https://github.com/MrBinnacle/skills/pull/611) [`6c80a82`](https://github.com/MrBinnacle/skills/commit/6c80a82acf90e658d01049f9f1e5b5ef33cde9d2) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The `session-packet` repository and parked-entry tests now give each test that spawns git a 30-second timeout instead of bun's 5-second default. A slow Windows CI runner had pushed three of them past the default on pull requests that did not touch `mechanisms/`. No shipped behaviour changes.

- [#614](https://github.com/MrBinnacle/skills/pull/614) [`5a69ff0`](https://github.com/MrBinnacle/skills/commit/5a69ff0cf2dd6de4b88a48d93bf6feb866b08979) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `subagent-handback` now fires when an agent writes the prompt or brief for a research subagent that the user will dispatch, not only when the agent dispatches one itself. Its description opens "Use when prompting, briefing or dispatching a research subagent" in place of "Use before dispatching a subagent for research", and it no longer spells out "(SendMessage or file)" after "Name a return channel"; the card's body still names both. In `claude plugin eval` runs on `claude-opus-5-5`, the card fired in 0 of 6 runs of the user-dispatch case under the old description. Under the new one it fired in 5 of 5 runs of each of four should-fire cases, two of them new: `subagent-handback-instructions` and `subagent-handback-brief` ask for "instructions" and "a brief" instead of "the prompt". The celery-worker control stayed silent in 5 of 5. The card's `EVIDENCE.md` Applicability scope row and the orchestration bucket README line now say the same, and its recorded standing cost falls from 52 to 49 tokens. The orchestration eval manifest records every run. Installed users need do nothing.

- [#612](https://github.com/MrBinnacle/skills/pull/612) [`43e081a`](https://github.com/MrBinnacle/skills/commit/43e081a4e0671110bd8df0cfa2a8519a66603c89) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The orchestration eval suite gains `subagent-handback-self-dispatch`, a should-fire case in which the agent under test dispatches the research sweep itself, with `Agent` allowed. It differs from `subagent-handback-dispatch` only in who dispatches. On `claude-opus-5-5`, the card was invoked in 4 of 5 runs of the new case and in 0 of 6 runs of the original. The eval manifest records both runs as observations, not measurements. `claude plugin eval` result directories under `skills/*/evals/results/` are now ignored by git. Installed users need do nothing.

- [#616](https://github.com/MrBinnacle/skills/pull/616) [`85390e3`](https://github.com/MrBinnacle/skills/commit/85390e372524f12673278f9d83b5540847ccc176) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `scripts/validate_eval_corpora.py` now refuses a plugin eval case whose frontmatter is outside a small YAML subset that loads as written. Before, a `: ` inside a plain value passed the check, and `claude plugin eval` then skipped the case with one log line ([#613](https://github.com/MrBinnacle/skills/issues/613)). The check also refuses three lines that load but change the value: a ` #` that YAML reads as a comment, an indented line that folds into the value above, and a key stated twice. A double-quoted value may hold no backslash, because YAML refuses an unknown escape such as `\q` and the check does not model YAML's escape table; single quotes need no escapes. The check refuses any other line it does not recognise, rather than skipping it. Every current eval case passes unchanged. Installed users need do nothing.

- [#640](https://github.com/MrBinnacle/skills/pull/640) [`e123494`](https://github.com/MrBinnacle/skills/commit/e123494b8cbc2025a3dd7c2a8de3026439a5b09b) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The brand-kit and Vale checks now read the bucket READMEs in place of `README.md`, which [#630](https://github.com/MrBinnacle/skills/issues/630) took out of the published tree ([#632](https://github.com/MrBinnacle/skills/issues/632)).

- [#640](https://github.com/MrBinnacle/skills/pull/640) [`e123494`](https://github.com/MrBinnacle/skills/commit/e123494b8cbc2025a3dd7c2a8de3026439a5b09b) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The `check_load_mode_markers.py` docstring no longer names a deleted caller of `runs_by_hand` ([#636](https://github.com/MrBinnacle/skills/issues/636)). Since [#635](https://github.com/MrBinnacle/skills/issues/635) no script imports it. The docstring now says so and names `check_shared_readers.py`, which refuses a new copy of the reader under `scripts/`.

- [#497](https://github.com/MrBinnacle/skills/pull/497) [`924440c`](https://github.com/MrBinnacle/skills/commit/924440cd51f71534616f441423a306c2cf5d8c08) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The quarantined `linear-power-user` candidate now writes each UNMEASURED row with its skill-harness sub-reason, `mechanical_vacuous`, and names the registry fact behind that choice. The dated snapshot of one Linear workspace moved from `SKILL.md` to `EVIDENCE.md`, so the instructions an agent loads no longer carry one workspace's team and project names. `project-method.md` now asks the agent to name, for each planned write, the read-back that would show the write did nothing, and to run it. The card stays in `_quarantine/`; no published card changes.

- [#499](https://github.com/MrBinnacle/skills/pull/499) [`62dbc58`](https://github.com/MrBinnacle/skills/commit/62dbc58f90fbefff27dd7fa8f62c5b838962b4e8) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The quarantined `linear-power-user` candidate's `project-method.md` now asks the agent to:
  
  - take each write's read-back from a fresh query, not the write's own response;
  - name what deleting a new structure would destroy before creating it;
  - read asserted workspace facts before planning against them;
  - show genuine choices in a plan as options, not as a finished answer to confirm;
  - list a decision as needed only when no recorded context settles it;
  - give every count its coverage;
  - split each unknown into not yet checked and not checkable.
  
  A duplicated absence reminder is cut from `object-model.md`. `EVIDENCE.md` now asks for each reminder to be screened on its own, and gives a cited reason to keep the read-back rule regardless. No published card changes.

- [#624](https://github.com/MrBinnacle/skills/pull/624) [`b9e0bea`](https://github.com/MrBinnacle/skills/commit/b9e0bea91e1eef69457e3b6061a151087d8fef5e) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Record two observed failure modes in the quarantined Linear power-user candidate's gotchas: an issue label description longer than 255 characters is refused with a 400, and a status-change comment sent in the same parallel batch as the change can land while the change itself is denied.

- [#527](https://github.com/MrBinnacle/skills/pull/527) [`39195ab`](https://github.com/MrBinnacle/skills/commit/39195abe0cda812171804e785ab7917b9e1358e1) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - linear-power-user (quarantine): state that initiative views need the Enterprise plan; name the case 14 screen target in EVIDENCE.md; trim restated rules from the card's prose; add craft-floor.md, read only before writing text to Linear. The eval corpus validator now rejects card prose that states a corpus case count different from its evals.json, for published and quarantined cards.

- [#640](https://github.com/MrBinnacle/skills/pull/640) [`e123494`](https://github.com/MrBinnacle/skills/commit/e123494b8cbc2025a3dd7c2a8de3026439a5b09b) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The quarantined Linear power-user candidate now reads the workspace's own rules before its first write, and those rules outrank its generic defaults. It no longer revives a use the workspace has retired, and it creates no object that only copies another system's state unless someone is named to keep the copy current. Its description now covers filing, commenting on and closing issues. Its gotchas record three observed failures: a bare PR number links to the wrong repository, a description replaces a template body, and every write shows the account owner as author.

- [#492](https://github.com/MrBinnacle/skills/pull/492) [`e18dcaf`](https://github.com/MrBinnacle/skills/commit/e18dcafb96575cd83599835e3cd6f70c9d698de1) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Add a quarantined Linear power-user skill candidate with structural evaluations.

- [#521](https://github.com/MrBinnacle/skills/pull/521) [`d7ff114`](https://github.com/MrBinnacle/skills/commit/d7ff114e6891e8ecaa20fa779c6b2cb52b72362e) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Improve the quarantined Linear power-user candidate's project diagnosis and intervention selection, with eight additional decision-evaluation scenarios.

- [#640](https://github.com/MrBinnacle/skills/pull/640) [`e123494`](https://github.com/MrBinnacle/skills/commit/e123494b8cbc2025a3dd7c2a8de3026439a5b09b) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Two fixes in `mechanisms/`, from the 2026-10-31 audit. The session-packet extension no longer runs on `session_start`: that handler ran the project's `sessionPacket.receiverChecks` shell commands on every open of a repository that declared them, with no prompt, while `DESIGN.md` said those commands run only on an explicit command. `/packet-open` is unchanged. The reviewer's `review_diff` tool now passes the model-supplied `base` to `git diff` after `--end-of-options`, so a base of `--output=<path>` fails instead of writing that file. A test runs real git against that base and checks that the file does not appear.

- [#641](https://github.com/MrBinnacle/skills/pull/641) [`b1b5b2c`](https://github.com/MrBinnacle/skills/commit/b1b5b2c20a0aff512b009823913dd0ad15b37e54) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The release gate on `main` is green again. `mods/tips-anywhere/.claude-plugin/plugin.json` is restamped to 3.1.0 by `release_gate.py --write`: [#638](https://github.com/MrBinnacle/skills/issues/638) typed 3.2.0 into it by hand while its changeset said `patch`, and ADR 0009 keeps a mod's version in lockstep with the collection's, so G1 refused every run since. The mod's fix still reaches installs at the next cut through the marketplace pin, as before. `scripts/ci_local.py` now runs a step that follows a skipped `npm install --global` in its job without any `*_STRICT` env flag and prints a NOTE, because that step sees the machine's tool, not the version CI pins; the install-form step therefore reports the README's dated CLI record as a WARN on the maintainer's machine instead of failing on the version alone ([#425](https://github.com/MrBinnacle/skills/issues/425)). Two suite cases cover the dropped flag and the control.

- [#610](https://github.com/MrBinnacle/skills/pull/610) [`4e0df8c`](https://github.com/MrBinnacle/skills/commit/4e0df8cc14827fd86a4199b8c78c29a989ba4e6d) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Three evidence records gain an `Observed in use` row: `pretooluse-prose`, `vacuous-check` and `dead-predicate`. Each row reports one month of the owner's own Claude Code transcripts (2,713 files, 2026-09-22 to 2026-10-22) read for two events per card, a dispatch and, where a transcript can show it, the failure the card exists to prevent. The counts were produced by one assistant instance and re-run by a second, which corrected two figures before they were written here. The rows are observations under the catalog's `OBSERVED IN USE` tier and populate no controlled field.

- [#649](https://github.com/MrBinnacle/skills/pull/649) [`9ef8ead`](https://github.com/MrBinnacle/skills/commit/9ef8ead4417b8fa56069d959f6a841768abe21d8) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The repository is now a Pi package. `pi install git:github.com/MrBinnacle/skills` loads the 14 cards and the four extensions in `mechanisms/`; before this change a Pi install loaded the cards and no extension. `scripts/test_pi_manifest.py` checks that the manifest names every shipped card and every mechanism, and nothing else.

- [#542](https://github.com/MrBinnacle/skills/pull/542) [`3605a52`](https://github.com/MrBinnacle/skills/commit/3605a529cc13830f18403800c466b2b7bc26e981) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The README retirement paragraph now says which verdicts make a removal final at once, that an event must be an independent occurrence, and whose sessions the watch reads. The controlled-test paragraph glosses "looks" as paired runs. Installed users need do nothing.

- [#540](https://github.com/MrBinnacle/skills/pull/540) [`25f9f8a`](https://github.com/MrBinnacle/skills/commit/25f9f8a3d12d2bcce7cace0a6e22eb7461b5f023) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The README now opens with what a card is and one real failure, the `pull-rebase` incident that rewrote 22 local commits, then the card tables, then the two install commands. The install receipts, the shell form and the Windows path limits moved into a collapsed block at the end of `## Install`, unchanged. The controlled-test paragraph names the first and the latest read on `pull-rebase` and still says that no skill claims a measured benefit. The exit routes now match `RETIRED.md` and ADR 0007. The claims ledger's C12 row now gives the `/context` figure. Installed users need do nothing.

- [#640](https://github.com/MrBinnacle/skills/pull/640) [`e123494`](https://github.com/MrBinnacle/skills/commit/e123494b8cbc2025a3dd7c2a8de3026439a5b09b) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The collection now pins skill-harness 0.4.0, up from 0.3.0. Every published card's standing cost was re-measured with the released 0.4.0 on 2026-10-25, and every figure is unchanged. The seven model-invocable cards' `EVIDENCE.md` Standing cost rows now cite 0.4.0 and keep the 0.3.0 figure as history. The Evidence scope drift step stops fetching a pinned skill-harness commit and downloads the 0.4.0 source package, the first release that carries `_scope_line`. Installed users need do nothing.

- [#535](https://github.com/MrBinnacle/skills/pull/535) [`446091b`](https://github.com/MrBinnacle/skills/commit/446091ba92a6c107b23b7b1037fa686c84c7ac57) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The conformance suite now has a fixture that kills the O9 `skills/`-presence mutant ([#533](https://github.com/MrBinnacle/skills/issues/533)). A watched card present under `skills/` and named in no manifest or Retired row must report `FAIL` with the `skills/` path alone. Before, the only collision case also named a manifest, so a checker that skipped the `skills/` test stayed green. Verified by skipping that test: the new case turns red and the existing collision case stays green. No checker change and no card changes.

- [#640](https://github.com/MrBinnacle/skills/pull/640) [`e123494`](https://github.com/MrBinnacle/skills/commit/e123494b8cbc2025a3dd7c2a8de3026439a5b09b) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `tips-anywhere` settles a heads-up once any prompt to Claude quotes its line. Before this, a note the built-in band had already handed to Claude stayed waiting in the mod, so its question, still open on another app, sent the same note a second time when tapped. Seen live on 2026-10-28, three times in one session. A `prompt.submit` hook now marks the waiting note handed when a prompt (not a slash command) contains its line, whitespace collapsed. A later tap, `/tips do` or a held question then sends nothing. Two tests cover it: the live sequence, and an unrelated prompt that leaves the note waiting.

- [#645](https://github.com/MrBinnacle/skills/pull/645) [`29520d8`](https://github.com/MrBinnacle/skills/commit/29520d8f73a486bc3a9fcb6e0c66d3bcea271bcb) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - tips-anywhere: a heads-up no longer settles when a hook refuses its hand-over. The card returned to waiting and a toast names the reason. A subagent's turn no longer counts as Claude's reply, so a subagent finishing inside your turn does not raise the question early.

- [#640](https://github.com/MrBinnacle/skills/pull/640) [`e123494`](https://github.com/MrBinnacle/skills/commit/e123494b8cbc2025a3dd7c2a8de3026439a5b09b) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The repository front page has a README again. It says what the collection is, gives the install commands, and links to the site at https://mrbinnacle.github.io/skills/ for the full guide. The two banner images it shows are tracked with it.

## v3.1.0 - 2026-10-17

### Minor Changes

- [#350](https://github.com/MrBinnacle/skills/pull/350) [`b4e5712`](https://github.com/MrBinnacle/skills/commit/b4e571294600ebd8218f7bf5ecf1f13d5f99ecb7) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Rename the domain glossary `CONTEXT.md` to `GLOSSARY.md` — the name Pocock v1.3.1 reads. Update live instruction surfaces (CLAUDE.md, AGENTS.md, PRODUCT.md, docs/agents/domain.md) and the voice-provenance shipped-surface list. Dated records and quarantined example text keep the old name as written.

- [#369](https://github.com/MrBinnacle/skills/pull/369) [`f2d5534`](https://github.com/MrBinnacle/skills/commit/f2d5534fdbc0d5466a965210f56e9de85aca736d) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `im-up` receiver checks may declare `cache_inputs`. The validator keys each such check on a sha256 over the command string, the Python version, `git --version` and the sha256 of each input file's bytes on disk (working files, not git blobs; a directory input covers every file under it, untracked and ignored ones included); a key matching its last passing run is not re-run and is reported `cached` with that key and the time of the run that produced it. Only passing runs are cached. Every receipt check gains `status` (`passed`, `cached`, `failed`) and `duration_ms`. Once a week every check runs uncached and is compared with its cached verdict; a disagreement fails the open and clears that entry. The cache file lives outside the tree. A config with no `cache_inputs` keeps the prior verdicts and fields, plus the two new ones. Card documentation states what `cached` promises. Shared validator and suite stay byte-identical across the `im-up`/`im-down` pair. Implements the session-boundary design step from the parent research ticket ([#450](https://github.com/MrBinnacle/skills/issues/450), step 2 / design D3).

### Patch Changes

- [#454](https://github.com/MrBinnacle/skills/pull/454) [`efba6d1`](https://github.com/MrBinnacle/skills/commit/efba6d1ab1e6a883b1ee986c63c9fa65bdcbc278) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Define the install route by what a consumer resolves (ADR 0005), so a version bump prices only a change an installed user can observe. Nothing changes for an installed user.

- [#440](https://github.com/MrBinnacle/skills/pull/440) [`9b5ccaa`](https://github.com/MrBinnacle/skills/commit/9b5ccaa460d6af480e71966a03efc1a33d4aa8dd) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `im-up` and `im-down`: a receiver check whose `cache_inputs` is not a list of path strings is now refused with a named error. Before, a bare string was read one character per path and silently cached against the whole tree ([#401](https://github.com/MrBinnacle/skills/issues/401)).

- [#450](https://github.com/MrBinnacle/skills/pull/450) [`f57f020`](https://github.com/MrBinnacle/skills/commit/f57f0204ad726678e0d8ab7ffcb426a332b20d9c) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - docs(product): add a claims ledger and a consistency sweep for [#443](https://github.com/MrBinnacle/skills/issues/443). The ledger records, for each
  claim the repository makes, the allowed and forbidden wording, the evidence and a status. The
  sweep quotes each public surface and marks replacement wording as a candidate for the owner. No
  public surface, card, install command or version changes.

- [#457](https://github.com/MrBinnacle/skills/pull/457) [`eecd5a5`](https://github.com/MrBinnacle/skills/commit/eecd5a5c3700959f9c93b9e6093e1a3f0a7ca993) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - docs(product): amend the [#443](https://github.com/MrBinnacle/skills/issues/443) claims ledger. C6 now cites the [#452](https://github.com/MrBinnacle/skills/issues/452) measurement of the Windows path limit: 108 characters of config root for the HTTPS form, measured with Claude Code 2.1.302 on 2026-10-17. The S2 Pi candidate uses the C2 third-person wording. The sweep adds the two `npx skills add` sentences that C7 forbids as a current install claim. No public surface, card, install command or version changes.

- [#460](https://github.com/MrBinnacle/skills/pull/460) [`98e5c7c`](https://github.com/MrBinnacle/skills/commit/98e5c7c441279e25808f7992eac9588574384c38) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - docs(product): scope the claims ledger's Windows long-path figures to the measured tree and host. C6 now records that Windows long-path support is an opt-in setting, ties the 108 and 157 figures to the 3.1.0 candidate tree, and forbids reading the install receipt as evidence that the skills work in a session. No public surface, card, install command or version changes.

- [#459](https://github.com/MrBinnacle/skills/pull/459) [`b18605d`](https://github.com/MrBinnacle/skills/commit/b18605d60995bfea0e80567a112935b04a89ee11) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - docs(product): record a controlled Windows install receipt for a long Claude configuration directory, and cite it in the claims ledger. With `core.longpaths` set, the HTTPS marketplace form installed all three plugins at config roots of 109, 140 and 157 characters, and failed at 158; without it, 109 failed. C7 now names v2.0.0 as the last recorded `npx skills add` run. No public surface, card, install command or version changes.

- [#410](https://github.com/MrBinnacle/skills/pull/410) [`91ed57d`](https://github.com/MrBinnacle/skills/commit/91ed57dd1be092e525687a3a45b4d3c36127427a) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `clirunner-env`'s description now routes on the filtered-dict, `env={}` and `monkeypatch.delenv` branches a CLI test actually hits, its Click `CliRunner.invoke` env claims carry a 2026-10-06 check date against Click 8.5.x, and a private provenance name is gone from the card body.

- [#436](https://github.com/MrBinnacle/skills/pull/436) [`21e7b70`](https://github.com/MrBinnacle/skills/commit/21e7b70e8f6be9aa971e31470eafa185eeb4b575) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `closure-mode`: the undefined "Bannister" label is replaced by a plain primary-reference check, the Obsidian example and an unverifiable adoption claim are removed, and the oh-my-claudecode agent ids are dated against 5.7.4 ([#381](https://github.com/MrBinnacle/skills/issues/381)).

- [#397](https://github.com/MrBinnacle/skills/pull/397) [`199ac7b`](https://github.com/MrBinnacle/skills/commit/199ac7b19df9e19f230fadf04b7506dc22d7437d) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - No installed card changes. A comment in the scheduled conformance workflow now states the `protect-main` ruleset and its six required checks, measured 2026-10-05, in place of the stale claim that `main` had no branch protection.

- [#406](https://github.com/MrBinnacle/skills/pull/406) [`2341482`](https://github.com/MrBinnacle/skills/commit/2341482c424d3df3fa369b2ae24540aa5f78d65d) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `dead-predicate` now loads when a hook didn't fire or a reminder never arrived, and it diagnoses three more ways a live router rule matches nothing: a rule shadowed by an earlier one in a first-match router, a rule naming a skill that was renamed or uninstalled, and a rule whose pattern never reaches the case that would refute its claim. Its probe scripts moved to a new `probes.md`, take the rule file from `RULES` instead of a hard-coded name, and decode the JSON before scanning for `\b`.

- [#438](https://github.com/MrBinnacle/skills/pull/438) [`7cac6f2`](https://github.com/MrBinnacle/skills/commit/7cac6f218f47889a4779d23fcff4e9790c47db20) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `decision-rights`: the description now routes on "do not re-litigate", "final", "non-negotiable" and briefs. The card states how a handoff passes on a standing decision from an earlier session, and states the Revisit-if rule once instead of three times ([#385](https://github.com/MrBinnacle/skills/issues/385)).

- [#400](https://github.com/MrBinnacle/skills/pull/400) [`8924eef`](https://github.com/MrBinnacle/skills/commit/8924eef789ae6c05e390c3e22265663e582ced5d) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Each card's `Dispatches recorded` row now counts the card under every name it has been invoked by (its name before the v2.0.0 rename and its plugin-prefixed form) and no longer counts the usage log's repeated lifetime baseline twice, so `decision-rights` reads 173 where it read 2 and `im-up` reads 260 where it read 361. The two hook-fired cards keep their note that the counter cannot see hook firings once their count is above zero.

- [#453](https://github.com/MrBinnacle/skills/pull/453) [`bc28253`](https://github.com/MrBinnacle/skills/commit/bc2825391dd92d623beb035330296925531c2911) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `disposition-schema`: the description now routes on consolidating seat outputs and on ID collision. The Verification section is a checklist with the finding-count check, the Example is a filled seat prompt and return, and the adversarial-verify template records a measured first-verdict disagreement rate (22 of 34 CI-green pull requests) with its four caveats ([#388](https://github.com/MrBinnacle/skills/issues/388)).

- [#373](https://github.com/MrBinnacle/skills/pull/373) [`c516440`](https://github.com/MrBinnacle/skills/commit/c516440efe76ab247e3cdb57a3c86990fac9f144) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The `mrbinnacle-engineering` plugin description now names the three kinds of card the plugin holds: mistakes that report success, guards and gates that stop your work, and the rituals at phase and session boundaries. The old description named only traps and checks, which did not fit three of its cards. If you already have the plugin installed, you have nothing to do ([#363](https://github.com/MrBinnacle/skills/issues/363)).

- [#367](https://github.com/MrBinnacle/skills/pull/367) [`3ccc73a`](https://github.com/MrBinnacle/skills/commit/3ccc73aaae66cc62935619fd72fde342f62e2118) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - style(brand): recolour the landing page and the brand assets onto the owner's field palette. The
  light scheme becomes warm light, the dark scheme becomes dark wood, and the one accent becomes moss
  green on focus and hover only. `assets/tokens.json` replaces the GitHub Primer sets and retires the
  `crib` group for `field`, `accent` and `state`. The social preview, both banners and the favicon
  are recoloured with every text node and label byte-identical, and the social-preview PNG is
  re-exported with its hash pair re-recorded. Patch, under ADR 0002's surface rules: neither the
  install path, the card format nor any card name changes, so this touches no declared surface.

- [#456](https://github.com/MrBinnacle/skills/pull/456) [`296c0cd`](https://github.com/MrBinnacle/skills/commit/296c0cd51560a146fa0150fd35375537b8a6a978) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The README, the landing page and the social preview now describe Skills as a knowledge base and a set of skill cards for engineering work with frontier models, and link the knowledge base from the front door. They say that Pi is the runtime this work targets first and that there is no tested Pi install yet. The `npx skills add MrBinnacle/skills` line is gone from the README and the social preview, because no receipt shows what it installs from the current tree. The README install section now states, for Windows, the measured limit on the length of the Claude configuration directory path (`CLAUDE_CONFIG_DIR`), what `git config --global core.longpaths true` changes, and the conditions of that measurement ([#452](https://github.com/MrBinnacle/skills/issues/452)). This entry changes no cards. One other change in 3.1.0 asks some installed users to act. If you copied the detector code from the `pretooluse-prose` card (`_CMD_POS`, `HEREDOC_RE` or `split_shell_and_body`) into a hook of your own, copy it again: the earlier `HEREDOC_RE` swallowed every command after a `<<-` heredoc whose closing line is tab-indented, and `_CMD_POS` read a `;` inside quotes as a separator ([#405](https://github.com/MrBinnacle/skills/issues/405)). If you did not, you need do nothing.

- [#336](https://github.com/MrBinnacle/skills/pull/336) [`122464d`](https://github.com/MrBinnacle/skills/commit/122464dbfdea84d699137cd944273cfc2d5dd4e9) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `gotchas.md` is now reached through a required when-to-open link in every published `SKILL.md`, and the card validator rejects missing or non-actionable pointers.

- [#437](https://github.com/MrBinnacle/skills/pull/437) [`168fc83`](https://github.com/MrBinnacle/skills/commit/168fc83af869ac6ea98a5407d4284416b6a146e1) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `im-down` and `im-up`: both cards now define `<skill-dir>`, including how to pick one path when several installed versions exist. `im-down` says to run the receiver checks before the close, so a red check does not cost a second close. `im-up` says to run its self-test directly rather than through pytest, and records a timing-bound check that rejected and then accepted the same packet ([#389](https://github.com/MrBinnacle/skills/issues/389)).

- [#396](https://github.com/MrBinnacle/skills/pull/396) [`09eb710`](https://github.com/MrBinnacle/skills/commit/09eb710572bba3fe4d13dec61be14a50889749ef) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `im-down` and `im-up`: the close now shares the receiver-check cache, and check output no longer crashes the validator on Windows ([#371](https://github.com/MrBinnacle/skills/issues/371), [#372](https://github.com/MrBinnacle/skills/issues/372)).
  
  What changes for you if you have these cards installed:
  
  - **The close and the open share one cache.** `close_session.py` now runs your receiver checks through the same runner and cache as the open. A check that declares `cache_inputs` and passes at the close is reported `cached` at the next `/im-up` on an unchanged tree, so it no longer runs twice across one session boundary. The packet's `tests[]` entries gain a `status` field. The weekly uncached audit can now fall on a close as well as an open; a disagreement refuses that close.
  - **The docs state the real cache key.** The key is a sha256 over the command string, the Python version, `git --version`, and the sha256 of each input file's bytes on disk with its path. These are working files, not git blobs: an uncommitted edit changes the key, and a directory input covers untracked and ignored files under it. The previous docs said "blob hashes"; the behaviour has not changed.
  - **Cache writes are atomic.** Each write goes to a temp file and is renamed into place, so an interrupted write or two sessions writing at once cannot leave a corrupt cache file.
  - **A relative `receiver_check_cache` path resolves under `~/.cache/mrbinnacle-skills/`**, never inside your repository. Before, it resolved against the repository root. A relative path that climbs out of that directory with `..` is refused. Absolute and `~` paths behave as before. If you set a relative path, your cache moves and the first session after upgrading runs every check once.
  - **Check output and git output decode as UTF-8 with replacement**, whatever your locale. On a Windows host with a cp1252 locale, a receiver check that printed a character outside cp1252 crashed the validator, and so could a branch name containing such a character. Both now report normally. The same holds for `close_session.py` and for `snapshot_state.py`, the lower-level close path, which crashed the same way on such output.
  - **The cache key no longer depends on how the repository root is spelled.** Each input's path enters the key resolved, so a Windows 8.3 short name and its long form, or a path with a `..` segment, key the same and the cache hits.
  - **A check served from the cache is labelled in the packet.** Its `tests[]` entry carries `cache_key` and `cached_at`, and its `observed_at` is the time of the cached run, not of the close.

- [#340](https://github.com/MrBinnacle/skills/pull/340) [`bffe20c`](https://github.com/MrBinnacle/skills/commit/bffe20c4e850356f920699f8a4a274e578c39344) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Publish the HTTPS marketplace install form on README and site, and record which forms were verified. The GitHub shorthand resolved to SSH on a cold install of v3.0.1 and failed without a key ([#333](https://github.com/MrBinnacle/skills/issues/333)).

- [#452](https://github.com/MrBinnacle/skills/pull/452) [`31fe859`](https://github.com/MrBinnacle/skills/commit/31fe859db82c10c60e39b6bcd6f7198b564da6ee) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - A Windows install without `core.longpaths` now stays inside the path limit by a CI check, not by luck: every tracked path must fit what remains after a 37-character default config root and the 59-character temporary clone directory the HTTPS install form uses ([#356](https://github.com/MrBinnacle/skills/issues/356)).

- [#412](https://github.com/MrBinnacle/skills/pull/412) [`4ebc0df`](https://github.com/MrBinnacle/skills/commit/4ebc0dfafcfc18609fcab6a8eec6b0b35ebcc6e9) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Split the interactive install block so each slash command sits in its own copyable unit, tell the reader when the cards appear (`/reload-plugins`, `--force` for a pending reload, or the next start, with the vendor docs URL and its read date), and name `claude plugin list` so the installed plugin and version are read from the tool rather than typed into the README ([#408](https://github.com/MrBinnacle/skills/issues/408)).

- [#424](https://github.com/MrBinnacle/skills/pull/424) [`997cbe9`](https://github.com/MrBinnacle/skills/commit/997cbe947346361af9bce97a1ad768a4fd2a65ce) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Corrects a claim about `/loop` in AGENTS.md and three cards (`pull-rebase`, `decision-rights`, `closure-mode`). The old text said a prompt-triggered hook cannot fire in a `/loop` turn. Claude Code's hooks docs, read 2026-10-15, say `UserPromptSubmit` runs on each `/loop` iteration. The corrected text says such a hook fires on the prompt, not on the tool call, so only a `PreToolUse` hook can block an action. The claim that a `disable-model-invocation` skill arrives as plain text in a scheduled turn is unchanged, and now cites `scheduled-tasks.md`. Installed users need do nothing.

- [#435](https://github.com/MrBinnacle/skills/pull/435) [`3511a83`](https://github.com/MrBinnacle/skills/commit/3511a838250d3fa5ba6dbf94f9dfb78aa7d48db2) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `mocked-stub`: the description now also routes on weak asserts. The example test is self-contained, seeding a real in-memory row instead of calling an undefined helper. A private identifier in `gotchas.md` was replaced with a generic description ([#380](https://github.com/MrBinnacle/skills/issues/380)).

- [#398](https://github.com/MrBinnacle/skills/pull/398) [`37fb747`](https://github.com/MrBinnacle/skills/commit/37fb747c1f27c6886c7804850739055f7ddd9795) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - No installed card changes. `docs/rule-screens.md` records the measurement behind the AGENTS.md rule that a discipline which must fire needs a hook, and the rule now points to it with its two headline figures.

- [#458](https://github.com/MrBinnacle/skills/pull/458) [`7f5b065`](https://github.com/MrBinnacle/skills/commit/7f5b065b74ca0d12527281004e972590a1f0aa63) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - docs(catalog): say that the `npx skills add` route has no install receipt since v2.0.0, the last recorded run. `CATALOG.md` and `AGENTS.md` presented it as a supported route without that qualifier. The command, the marketplace route and every card are unchanged.

- [#429](https://github.com/MrBinnacle/skills/pull/429) [`206842d`](https://github.com/MrBinnacle/skills/commit/206842d7bfdac3dab323207ee1e01749c036027c) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Adopt the owner's design pack ([#366](https://github.com/MrBinnacle/skills/issues/366)): the landing page and brand assets now use self-hosted IBM Plex Sans and IBM Plex Mono, and the green-grey palette replaces the field palette. No card changes.
  
  The five font files are IBM's unmodified Latin1 woff2 files from `@ibm/plex-sans` 1.1.0 and `@ibm/plex-mono` 2.5.0, under SIL OFL 1.1, served from the site's own origin. Contrast was measured on 2026-10-16: ink is at least 10.87:1, and muted text and the accent are at least 4.68:1, on both backgrounds in both schemes. The social preview is re-exported and its hash pair re-recorded.

- [#405](https://github.com/MrBinnacle/skills/pull/405) [`7b7a74b`](https://github.com/MrBinnacle/skills/commit/7b7a74b6ae39ce69598c6a2856a048f2320264c9) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `pretooluse-prose` now gives detector code that keeps scanning the commands after a `<<-` heredoc and ignores a `;` inside quotes; copy it again if you built a guard from the earlier version. The card also opens with the plain remedy for a blocked commit or pull-request body: write the file with a file-write tool and pass its path.

- [#403](https://github.com/MrBinnacle/skills/pull/403) [`15975d0`](https://github.com/MrBinnacle/skills/commit/15975d0c68f07872342b70ada1ee154cfd217bc7) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The `pull-rebase` card now fires after a pull has already rebased your commits, not only before one, and its recovery step 2 gives a `git range-diff` command that pairs each old SHA with its rewritten copy. It also states, measured on git 2.56.0, that `git pull --ff-only` refuses diverged history under `pull.rebase=true` without rewriting anything, and its guard recipe now lets that command pass.

- [#431](https://github.com/MrBinnacle/skills/pull/431) [`e02a1e1`](https://github.com/MrBinnacle/skills/commit/e02a1e1d9a55fdf7721c6d0e10277cfd931af633) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - docs(product): record the Pi and Claude Code delivery routes checked on 2026-10-17.
  Identify source revisions and card hashes, distinguish runtime discovery from provider
  delivery and invocation, and specify present, absent and missing-evidence install cases.
  The inventory also records the Harness adapter's capture/parser identities and limits.
  No card, install command, runtime setting or efficacy verdict changes.

- [#442](https://github.com/MrBinnacle/skills/pull/442) [`5da3536`](https://github.com/MrBinnacle/skills/commit/5da3536ced12c2cf6dce813c3c3450adcba4d258) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `stale-deploy` now covers workflow-built GitHub Pages, where `pages/builds/latest` returns 404, and sites that are already live. Its diff command now spans every commit in the deploy, and its description routes on "stale", "is it live" and "loop exits instantly" ([#387](https://github.com/MrBinnacle/skills/issues/387)).

- [#451](https://github.com/MrBinnacle/skills/pull/451) [`d03a26a`](https://github.com/MrBinnacle/skills/commit/d03a26a19f84cd3f8c1b0707673d34b658b13ed8) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `subagent-handback` now cites current Claude Code docs that a subagent's or named teammate's final text reaches the agent that spawned it, and keeps the field failures where it did not. It adds three checks (load deferred web tools before dispatch, re-check a background agent's file length before trusting it, widen the search set before trusting a negative), and its description routes on "idle", "no report" and `SendMessage` ([#384](https://github.com/MrBinnacle/skills/issues/384)).

- [#446](https://github.com/MrBinnacle/skills/pull/446) [`eb88043`](https://github.com/MrBinnacle/skills/commit/eb8804383af1950794a147254099a6d95120c9e7) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Carry the MIT notice of `mattpocock/skills` in place in `docs/agents/domain.md` and `docs/agents/issue-tracker.md`, which are whole-file copies of upstream files, and add a source line to the adapted `docs/agents/triage-labels.md`. Promotion step 2 in `AGENTS.md` now asks whether a card reproduces or adapts third-party material, and records the answer in the card's `EVIDENCE.md` `Origin` row. No published card changes, so nothing changes for an installed user ([#328](https://github.com/MrBinnacle/skills/issues/328)).

- [#432](https://github.com/MrBinnacle/skills/pull/432) [`94d9ae3`](https://github.com/MrBinnacle/skills/commit/94d9ae300f28a16c25f112df20e93c7bacd21683) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - A new explanation, `docs/explanations/three-decisions.md`, describes what three recorded decisions in this repository share: the `uniform-eol` admission record, the reviewer brief behind pull request [#245](https://github.com/MrBinnacle/skills/issues/245), and the move from linked installs to a pinned install. `README.md` and `PRODUCT.md` each link it in one line. No card, policy or validator changed.

- [#426](https://github.com/MrBinnacle/skills/pull/426) [`9fb29ef`](https://github.com/MrBinnacle/skills/commit/9fb29efc7d027c116f2e739aab664f627d00644b) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Corrects two labels a reader can check. The `pull-rebase` evidence record called a receipt "harness 1.0.0". The receipt carries `sers_version 1.0.0` and no harness version, and skill-harness has never shipped 1.0.0, so the label now reads "SERS 1.0.0". The README's per-skill cost range now reads 44 to 63 tokens, the lowest and highest figures in the cards' own `skill-harness skill audit` rows, where it previously read 45 to 65. This is an interim fix for [#361](https://github.com/MrBinnacle/skills/issues/361). The pre-registered `/context` measurement is still owed. Installed users need do nothing.

- [#404](https://github.com/MrBinnacle/skills/pull/404) [`61c0da8`](https://github.com/MrBinnacle/skills/commit/61c0da8c388806a89a8de160e0b8f12a783bb075) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `vacuous-check` now triggers on "fail-open", "false negative" and "0 results", its rule 4 example runs as written, and it states that a detector which scanned zero inputs and exits 0 is a vacuous check. Its evidence record counts eight separate occasions where it counted two, and the origin incidents moved from `SKILL.md` to a linked `case-study.md`.

## v3.0.1 - 2026-09-30

### Patch Changes

- [#322](https://github.com/MrBinnacle/skills/pull/322) [`5db554a`](https://github.com/MrBinnacle/skills/commit/5db554af98e3c78e01995494286fb99278af68f5) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Add plugin eval cases for `decision-rights` and `subagent-handback` under `skills/orchestration/evals/`: three moved from the research repo unchanged except for their plugin path, and one new should-not-fire case for `decision-rights`. The card validator no longer reads that `evals/` directory as a card. The cases have not been run.

- [#319](https://github.com/MrBinnacle/skills/pull/319) [`4e80582`](https://github.com/MrBinnacle/skills/commit/4e80582d46f9c4680f82bbf13044661e377549a7) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Remove the stale `_quarantine/subagent-research-reliability/` directory. Its provenance describes
  the dead-letter patch shipped in `756403a`; the live `subagent-handback` card still contains the
  three references the provenance names, so no unique copy was lost. Conformance O8 now rejects a
  quarantine directory whose name matches a published card, preventing promotion residue from
  returning. The standing obligations move to `conformance v4` because O8 is a new obligation.

- [#325](https://github.com/MrBinnacle/skills/pull/325) [`4f268c3`](https://github.com/MrBinnacle/skills/commit/4f268c3466edce2929707c6aafa4634cb298c378) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Correct every model-invocable card's stated standing cost from the pinned `skill-harness` audit.
  Add a CI check and poison control that reject stale or mismatched cost records.

- [#331](https://github.com/MrBinnacle/skills/pull/331) [`1557bac`](https://github.com/MrBinnacle/skills/commit/1557bac7f0988951e4e2734ed090ab8a9e47dee1) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The README, the marketplace description and the Pages site now make only claims the cards' own records support. The README no longer says every skill passed the admission policy (the 2026-08-15 triage found most do not yet meet all four questions) or that every skill came from an incident (`im-down` and `im-up` were designed), and it states the completed `pull-rebase` screen result instead of "under way". The marketplace description names what every card carries: an evidence record, test cases and a retirement condition. The `mrbinnacle-meta` description drops "whether a skill should exist", a subject whose card retired in August. On the site, four links that pointed at README headings moved by [#324](https://github.com/MrBinnacle/skills/issues/324) now point at CATALOG.md, where the three "What this isn't" sections are restored, and the install block adds the `/plugin install` step and names all three plugins. A new check, `scripts/validate_site_links.py`, fails CI when a site link or its anchor does not resolve.

- [`e5116d6`](https://github.com/MrBinnacle/skills/commit/e5116d671b4eef16e4c90ef69445a2233231186e) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `pull-rebase`'s paired verdict now reads `CANT_TELL_YET (stale receipt: card_hash_mismatch)`. The receipt was issued against the card's `SKILL.md` before the v2.0.0 rename changed its bytes, so under the rotation pass's currency gate it no longer disposes anything; the link stays as history. The verdict word is unchanged. The conformance check O5, run with the harness root, failed on this row until now.

- [#324](https://github.com/MrBinnacle/skills/pull/324) [`5460176`](https://github.com/MrBinnacle/skills/commit/5460176c2b66f01affd9bd233742bcd051cf6144) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The README now leads with what each skill is for and what ships with it; the checked evidence tables, admission detail, install detail and repository layout moved to CATALOG.md unchanged, and the checks moved with them.

- [`96e5eaa`](https://github.com/MrBinnacle/skills/commit/96e5eaa50edb5c6734632c5b83db4dc52ffb314e) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Record four observations on the `uniform-eol` candidate's open re-test (the S432 disposition, step 2) and two new occurrences in its evidence record, which now counts six. Every git-visible conversion with a recorded instrument since the repaired line-ending guard was built was caught, including one this collection's own `refresh_dispatch_counts.py` caused on 2026-09-30. That leans toward the record's first branch, under which the card stays in `_quarantine/` until two git-invisible occurrences are counted; one is counted today. The candidate is not admitted.

## v3.0.0 - 2026-09-21

### Major Changes

- [#316](https://github.com/MrBinnacle/skills/pull/316) [`3f2aeae`](https://github.com/MrBinnacle/skills/commit/3f2aeaef54133d50f8489bde0b00f45f528ea39b) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Each plugin is now packaged at its own bucket, `skills/<bucket>/`, with a `.claude-plugin/plugin.json` that states its name, version and exact card list, and each marketplace entry points its `source` at that bucket. Before this change an install was a copy of the whole repository with no plugin manifest, so `claude plugin eval` loaded each plugin with no name, no version and no skills. The install path changes from the whole repository to one bucket, which ADR 0002 makes a major change; the decision is recorded in ADR 0004. The standing obligations move to `conformance v3`, because O7 now reads each plugin's own manifest. Two links between buckets now point at the published repository, since an install no longer carries the other buckets.

### Patch Changes

- [#313](https://github.com/MrBinnacle/skills/pull/313) [`32a9c59`](https://github.com/MrBinnacle/skills/commit/32a9c59d4020122ee9cbe56bc95ceff3b139da79) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The maintainer workflow installs the collection and holds a pinned copy; it no longer links into the clone. `link-skills.ps1` refuses a destination inside a git working tree that does not ignore the link path, because git records a link as ordinary files and a consumer repository was therefore tracking this repo's bytes in a second index. A seeded suite asserts the refusal by the phrase it prints.

- [#303](https://github.com/MrBinnacle/skills/pull/303) [`afb6354`](https://github.com/MrBinnacle/skills/commit/afb63541099eb95d53162cf940c1004c3871ae1a) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - OBSERVED Origin rows must carry a resolvable locator. The card-files validator rejects an OBSERVED claim with no locator, a non-existent in-repo path, a missing commit SHA, or prose with no inspectable identity, and accepts ABSENT, valid paths, and well-formed external references.

- [#302](https://github.com/MrBinnacle/skills/pull/302) [`25473f8`](https://github.com/MrBinnacle/skills/commit/25473f88fa34aa0c47b5d880545a4cf5bdb76c8b) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The triage vocabulary in `docs/agents/triage-labels.md` now declares two axes instead of one flat list. The role axis says who acts next and is unchanged in content. The disposition axis says what was decided and holds `declined`, `subsumed`, `cant-tell-yet` and `wontfix`. An issue carrying a disposition carries no role, because a decided issue has no next actor.

  `wontfix` moved from the role table to the disposition table. The label is unchanged and every issue carrying it keeps it. What changed is which question it answers: it was always a decision wearing a role's clothes, and four of the five values around it answered a different question.

  `declined`, `subsumed` and `cant-tell-yet` are non-terminal and each requires a row in the revisit-conditions registry naming what would reverse the decision. `wontfix` is terminal, is watched by nothing, and requires no row. That difference is the reason the axis exists: without it, `declined` becomes a second `wontfix` and the reversal condition goes unwritten.

  The disposition values are borrowed from the measurement instrument's ratified verdict enum rather than invented, so the board reads in the same terms as the instrument that judges the work.

- [#301](https://github.com/MrBinnacle/skills/pull/301) [`6ce3608`](https://github.com/MrBinnacle/skills/commit/6ce360880c4cf452223a2986a1591ba5f7549b18) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The em dash ban the voice card stated on 2026-07-12 is now enforced. Two Taste rules vendored from skill-harness#530 at ba61b47: Dashes at warning across every tracked markdown file, and Dashes-readme at error on README.md, where the one prose em dash on the front page was recast as a sentence break. Vale counted 709 warning-level hits across the tree at vendoring; they stay warnings until a sweep lands.

## v2.0.0 - 2026-09-13

### Major Changes

- [#286](https://github.com/MrBinnacle/skills/pull/286) [`541522a`](https://github.com/MrBinnacle/skills/commit/541522a1574ec6174077c652d44a9c45332f997a) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Every published card is named after the word a reader reaches for.

  Eleven cards carried a name that stated the card's finding as a whole sentence:
  `pretooluse-bash-guard-prose-false-positive`, `success-test-accepts-any-output`,
  `click-clirunner-env-none-deletes`. The longest ran to forty-two characters. A proposition has to
  be read to be understood, cannot be recalled unprompted, and cannot be said out loud. The name is
  the string a person types to invoke a card, so a name nobody can recall is a card nobody reaches.

  The rule these names were chosen under: name the card after the thing the reader is holding when
  they reach for it. For a card someone sets out to run, that thing is the activity. For a card
  nobody sets out to meet, it is the symptom. `writing-for-agents` states the mechanism, that the
  name is a trigger word someone actually types, and the symptom is what they hold at that moment.
  This is why `github-pages-deploy-verification` becomes `stale-deploy`, the deploy you cannot tell
  is live, rather than a name for the fix, which helps only a reader who has already opened the card.

  | Was                                          | Is                   |
  | -------------------------------------------- | -------------------- |
  | `click-clirunner-env-none-deletes`           | `clirunner-env`      |
  | `closure-mode-at-boundaries`                 | `closure-mode`       |
  | `git-pull-rebase-trap`                       | `pull-rebase`        |
  | `github-pages-deploy-verification`           | `stale-deploy`       |
  | `mock-masked-stub-trap`                      | `mocked-stub`        |
  | `pretooluse-bash-guard-prose-false-positive` | `pretooluse-prose`   |
  | `success-test-accepts-any-output`            | `vacuous-check`      |
  | `router-skill-predicate-gap`                 | `dead-predicate`     |
  | `downstream-instruction-framing`             | `decision-rights`    |
  | `parallel-review-disposition-schema`         | `disposition-schema` |
  | `subagent-research-reliability`              | `subagent-handback`  |

  `halt-as-deliverable`, `im-down` and `im-up` are unchanged, argued rather than inherited.
  `halt-as-deliverable` carries its whole idea in its name, and renaming it would spend the idea to
  save four characters. `im-down` and `im-up` are the owner's own spoken words for ending and
  starting a session, and they hold forty-nine and fifty references each. Paying the highest
  migration cost in the set for no gain in recall is the worst trade available.

  The `-trap` suffix is retired. Most of these cards are traps, so the suffix distinguishes nothing.

  This is the migration the quarantine rename declined to attempt. That changeset said a rename here
  breaks installed junctions, `skills-lock.json` entries, inbound links and the paths cited in dated
  records, and that it wanted its own review. This is that review, executed.

  Each moved card's `name:` frontmatter matches its new directory. Only `skills-ref@0.1.5` checks
  that equality, in CI, so a mismatch passes every local script. Every live reference is repointed:
  `.claude-plugin/marketplace.json`, `.gitattributes`, `.github/workflows/tests.yml`, `README.md`,
  `AGENTS.md`, `templates/BASE-OPERATING-RULES.md`, the three group READMEs, the allowlist and
  docstrings in `scripts/validate_card_files.py`, the poison control in
  `scripts/test_validate_scoreboard.py` that removes a card name from the README to prove the check
  refuses a drop, and the cross-references nine quarantine candidates carry. 198 occurrences across
  68 files.

  Dated records keep the old names, because a record states what was true when it was written.
  `CHANGELOG.md`, `dispositions/`, the already-written changesets and `docs/rule-screens.md` are the
  set the collection already recognises. Three more are argued rather than assumed: `docs/adr/0001`,
  which sits behind the canonical-document guard and cites a measurement taken on a date;
  `docs/design/variants/`, whose own provenance block dates the drafts to 2026-08-30 and calls them
  unselected raw material; and the worked example in `_quarantine/skill-family-curation`, which
  quotes a 2026-06-09 adjudication and records its disposition under the names in force that day.

  Two occurrences survive inside files that were otherwise repointed. The
  `reclass-git-pull-rebase-trap.json` receipts cited in that card's `EVIDENCE.md` are real files at
  pinned commits in `skill-harness`, and a rename here does not rename them there.
  `_quarantine/subagent-research-reliability/` keeps its own name inside its `PROVENANCE.md`, because
  only the published card moved.

  The rename script did not repeat the failure the last one produced. Every edit is a byte-level
  replacement, so no line ending is rewritten anywhere in the path. The quarantine pass normalised
  four uniformly-CRLF files to LF before encoding and produced 1,520 insertions against a 53-line
  change. This diff is 162 insertions against 162 deletions across 76 entries, and
  `.claude-plugin/marketplace.json`, which is CRLF, reads 11 and 11 rather than 53 and 53.

  After the change, each exiting zero: `validate_card_files.py`, `validate_scoreboard.py`,
  `validate_brand_kit.py`, `check_prose_claims.py`, `validate_eval_corpora.py`,
  `validate_spec_conformance.py` at 0 breaches across 39 cards, `validate_path_residue.py`,
  `validate_voice_provenance.py`, `validate_disposition_counts.py`, `validate_conformance.py`,
  `validate_skill_formats.py`, `validate_vale_style.py`, `release_gate.py`, and every matching test
  suite including the poison controls. Vale reports zero errors. 171 relative links resolve.

  Two things this does not settle. `[#284](https://github.com/MrBinnacle/skills/issues/284)` changes shape without resolving: the published card has
  moved out from under the name, and the orphan quarantine directory now holds it alone. And the
  junctions in a local `~/.claude/skills/` point at directories that no longer exist, which no
  repository file can repair.

### Minor Changes

- [#297](https://github.com/MrBinnacle/skills/pull/297) [`e3d89fb`](https://github.com/MrBinnacle/skills/commit/e3d89fb1ab41a85901b903ed87312c5268a29437) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Add `scripts/refresh_dispatch_counts.py`: a harvest-step path that rewrites each published card's `Dispatches recorded` row from the usage log.

  The log path is an input (`SKILL_USAGE_LOG`, defaulting to a sibling private research checkout). A missing log prints SKIP, changes nothing, and exits 0. An empty log rewrites nonzero rows to zero. Already-zero rows keep their card-specific diagnosis (hook-unobservable prose on `pull-rebase` and `stale-deploy`) and only move the measurement date. AGENTS.md harvest step 2 names the script.

### Patch Changes

- [#276](https://github.com/MrBinnacle/skills/pull/276) [`af331bd`](https://github.com/MrBinnacle/skills/commit/af331bda0d3d0586a7360ac836c8fa1dd744c842) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Every card's `EVIDENCE.md` now points at a heading that exists.

  Each `EVIDENCE.md` opened with a provenance line directing the reader to the top-level README under the heading `"The receipts, explained"`. `README.md` has no such heading. The section that line describes is `## Evidence records`, at README.md:157, which defines the two evidence axes and their states.

  Measured before the change: every published card carried the dead pointer, plus one quarantine card, `_quarantine/anti-slop-frontend-secure` — 15 tracked `EVIDENCE.md` files and 17 occurrences in total, since two cards carry it twice, once in the header provenance line and once inline in an `Observed in use` row. After the change, zero occurrences remain.

  The collection's bar for publication is that a visitor who opens a card and follows it finds something that supports what the card said. A pointer to a heading that does not exist fails that bar, and it failed on every published card at once. A reader checking what `UNMEASURED` or `OBSERVED IN USE` is supposed to mean arrived at the README and found no section by the name the card gave.

  This change edits the quoted heading name and nothing else. No evidence field, verdict, count, date or claim is modified. `validate_card_files.py` continues to PASS across every published card with its allowlisted breaches unchanged, and `validate_scoreboard.py` continues to derive the same admitted, measured and retired tallies it derived before.

  The defect was found by following each card's evidence pointer to its destination, the way a stranger would, rather than by reading the cards alone. A cross-family review seat reading a separate description of the collection named the same repair independently.

- [#282](https://github.com/MrBinnacle/skills/pull/282) [`047e270`](https://github.com/MrBinnacle/skills/commit/047e2704aa16f00d05fade6b2c7793f24661c2d4) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The front page, the banners and the quarantine README stop asserting things that go stale or were
  already false.

  **The card count came out of enduring content.** The README stated it eleven times: "publishes 14
  of them", "One card carries a controlled result", "Eleven carry a dated record", "Two carry
  neither", "What all 14 do carry", "the same 14 by form", "Nine are about an operation", "Five are
  about what one session writes down", "All 14 published cards carry one", "Two cards have already
  left", "One card carries one". Both banner SVGs carried it twice each, in the rendered text and in
  the `aria-label`, and the README's `<img alt>` repeated it.

  Every one of those rots the moment a card is admitted or retired. The same README also carried a
  paragraph asserting that it "states no tally of the provenance states, deliberately: a number here
  would need re-checking every time a card enters or leaves." Both statements cannot be true, and a
  reader who caught the contradiction would be right to distrust the rest of the page.

  The ruled banner line is now `Each card states the condition that would retire it.` — the same
  claim, true whatever the card set is. `scripts/validate_scoreboard.py` no longer derives a count
  into that sentence. Deriving it was the wrong repair: CI kept the repository internally consistent
  and still shipped a rendered SVG and a social card telling a stranger a number, and no reader's
  browser regenerates those. The number now reaches a reader in one place only, the card-evidence
  table CI rebuilds from the cards themselves.

  **`_quarantine/README.md` asserted something false.** In bold: "No candidate in this directory
  currently carries an `EVIDENCE.md`. That is the standing blocker on every one of them." Three
  candidates carry one. The real blocker is stated instead — `ADMISSION.md` criterion 2 needs
  counted, independent recurrence, and a candidate without an `EVIDENCE.md` has no counted occasions
  whatever else is true of it. The file now also states the two mechanical conventions a candidate
  must satisfy before promotion, the leading-word name and the 200-character description, and states
  no count of its own contents.

  **`_quarantine/self-documenting-code/README.md` documented a package that does not exist.** It
  described `references/`, `assets/` and `scripts/` subdirectories and the command
  `python scripts/validate_package.py .`. The files are flat and that path is wrong. The README now
  lists the real layout, and records that the card's own `validate_package.py` **exits 1 on the
  card's own directory** — the checker was written against a nested layout the card does not use.
  Nothing in CI runs that checker, because candidates are not gated, which is how a red self-check
  sat unreported on one of the two candidates closest to publication. The disagreement is recorded
  rather than papered over; resolving it is a promotion-gate matter, not a README fix.

  The README also now points at `_quarantine/` from the admission section and the repository layout,
  which it did not before.

  No card, evidence field, verdict or date is modified. `validate_card_files.py`,
  `validate_scoreboard.py`, `test_validate_quarantine_landing.py` and `test_readme_admission_lead.py`
  all PASS.

  **What this does not fix.** No gate would have caught any of the three. `validate_scoreboard.py`
  checks the tallies it already knows the wording of; it cannot see a number in a sentence nobody
  told it about. The defect class is a prose assertion about repository state that nothing
  re-derives from the state, and this changeset repairs three instances of it without building the
  detector that would catch the fourth.

- [#292](https://github.com/MrBinnacle/skills/pull/292) [`ed8f07a`](https://github.com/MrBinnacle/skills/commit/ed8f07aab9a15e8f0ba4fbea40309c719328d82c) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `pretooluse-prose` records two more occurrences, and the second is a shape the card had not seen.

  Both come from `guard-git-pull-rebase.py`, the hook the `pull-rebase` card prescribes. The first is the card's known shape at a larger scale: five blocks in one working day across two repositories, three of them first-hand to a session whose whole task was writing about the trap that guard polices. Among those three, the one worth the entry is a payload where the token was deliberately split as `'git ' + 'pull'` and blocked anyway, because the predicate's gap `[^|;&\n]*?` spans the concatenation. Splitting a token defeats a literal scan and not a gapped one, so the workaround an author reaches for first leaves them thinking the guard is unpredictable rather than over-broad.

  The second occurrence is not prose at all. `git fetch origin pull/292/head:pr292` is blocked, because `pull` is a path segment in GitHub's pull-request ref namespace. The guard therefore refuses to fetch any pull request by ref, in any repository whose config arms it, whatever that pull request contains — and it refuses a form of the `git fetch` remedy the `pull-rebase` card itself prescribes. Verified by importing the guard's own `targets_bare_pull` over a case table: both the short and fully-qualified ref forms block, while ordinary fetches, pushes and both explicit-intent pulls pass and a genuine bare pull still blocks.

  That widens what the card's remedy has to cover. Every prior occurrence says writing about a trap is how you trip its guard; this one costs a routine review workflow with no prose involved. It is counted under the card's general rule — a predicate that decides whether something will RUN must read command structure, not text — and flagged where it sits outside the card's narrower prose framing, because widening that framing is a card-text change this record does not make.

  Neither occurrence is a falsifier under the card's re-screen trigger. That trigger falsifies on an instance where command-position anchoring and heredoc stripping fail to prevent the false positive; this guard never had either applied, so the remedy is absent rather than defeated.

  `EVIDENCE.md` moves from 5 occasions to 7, the screen-result row from five incidents to seven, and the front-page card-evidence table from 5 to 7 to match. No verdict, date or claim changes: the card remains UNMEASURED on both screen result and paired verdict.

- [#283](https://github.com/MrBinnacle/skills/pull/283) [`45bba76`](https://github.com/MrBinnacle/skills/commit/45bba763ba829153f2b1be82e8a7bb38beea0e6d) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - A README claim about this tree is now checked against the tree, and a card-set number in prose is
  now refused.

  ## The defect class

  On 2026-09-08 three reader-facing surfaces were found asserting things that were false, with every
  gate green: the front page stated the card count eleven times, `_quarantine/README.md` said in bold
  that no candidate carried an `EVIDENCE.md` when three did, and a card README documented three
  subdirectories and a command path that do not exist.

  The repository already had three derive-and-compare checks — the origin-tier and controlled-results
  checks in `validate_scoreboard.py`, and `validate_disposition_counts.py`. Every one is a regex
  anchored to a known sentence in a known section; `validate_disposition_counts.py` guards four
  phrases inside `## Admission method` alone. All three defects sat in sentences no anchor reaches.

  A fourth anchored regex would have guarded the sentences that were deleted and missed the next one.
  So this adds two mechanisms that are not anchored to sentences.

  ## 1. `scripts/check_prose_claims.py` — structural claims, checked against disk

  **Enumeration.** A group README names the cards in its group. That set must equal the directories on
  disk in **both directions**. A card the page omits is as much a defect as a card it invents; the
  omission direction is the shape `_quarantine/README.md` had.

  **Documented paths.** A README that draws its own layout in a fenced block is making a claim about
  the filesystem. Every path in such a block must exist beside it. This is the third defect exactly.

  Both checks discover their own inputs, so both run under the population-integrity contract vendored
  byte-equal from `skill-harness` at `scripts/vendor/population.py`. That contract reports a third
  verdict, `UNINTERPRETABLE`, when the analysed set cannot be established as the declared set — a
  refusal is not a pass. `skill-harness` registers it as a general invariant and names its own
  `tests/test_receipts_index.py` as the first consumer; this is the second. The copy is pinned by
  digest in `scripts/vendor/POPULATION_SOURCE.json` and a local edit to it fails the check, the same
  rule `validate_vale_style.py` applies to the vendored Vale style.

  ## 2. `styles/Claims/Stated-count.yml` — the number is banned, not verified

  Verifying a stated number leaves the number on the page. That was tried: `validate_scoreboard.py`
  derived the card count into the ruled banner line per run, and the repository still shipped a
  rendered SVG and a social card telling a stranger a number no reader's browser regenerates. The
  Vale rule refuses `N cards` and `N candidates` in prose instead, at error level, bound to `README.md`
  and the group READMEs.

  It is bound only where Vale is actually run. `_quarantine/` is deliberately outside both run sites,
  so binding a rule there would declare an assurance that never executes — which is the shape of
  defect this rule exists to catch. Quarantine prose is covered by the checker instead.

  **Stated plainly: the rule cannot see `publishes 14 of them`,** where the number is adjacent to no
  noun it can anchor on. Nothing lexical can. That form is covered by there being exactly one surface
  where a number is derived on read, the card-evidence table CI rebuilds.

  ## Controls

  `scripts/test_check_prose_claims.py` carries seven, each planting one defect into a copy of the live
  tree and requiring the check to refuse it **by name** — not merely to exit non-zero. The origin-tier
  fixture in this repository passed for the wrong reason earlier the same day, when a banner change
  made it fail before it reached the thing it tests, so a bare exit-code assertion is not enough.

  Three controls found real bugs while being written:

  - The digest check read the script's own directory and ignored `--root`, so it always examined the
    live repository whatever tree it was pointed at. Its control ACCEPTED a deliberately edited
    contract. A check no fixture can exercise cannot be shown to work.
  - The path parser read an indented tree as a flat list, so the repository's own README was reported
    as naming three directories that do not exist — they exist, one level under `skills/`.
  - The README enumeration walked the filesystem and reached an untracked sandcastle worktree. It now
    enumerates with `git ls-files`, which is what a reader can actually fetch.

  An eighth condition is covered by `case_no_group_readme_is_uninterpretable`: with no input the check
  exits 2, not 0. A detector that receives nothing reports no defect, and that is the failure the
  whole contract exists to prevent.

  CI runs the suite and the check in `validator`, with two poison controls beside them, and the Vale
  ban's poison control in the `vale` workflow where Vale is installed.

  ## Also corrected

  `README.md` carried two more counts this work surfaced: `two cards ... ship the Python scripts`, and
  `the two card directories` describing the installer's fixed structure. The first is a subset tally
  that rots; the second is not a card count at all, and the phrase was rewritten rather than teaching
  the regex an exception.

  _Revisit if:_ a false claim is found on a reader-facing surface that neither mechanism could have
  caught, which is the evidence that the class needs a third.

- [#298](https://github.com/MrBinnacle/skills/pull/298) [`6170f2d`](https://github.com/MrBinnacle/skills/commit/6170f2d2f3d6ab0ff5337e757742434c374b94d2) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `pull-rebase` records a second class of guard false positive and two new rows in its required acceptance table. The 2026-08-10 observation named this failure "mention-only", which is too narrow: a guard refused `git fetch origin pull/506/head:probe506`, where nothing mentions the skill and `pull` is a path segment in GitHub's documented refspec for a pull request head. Three further reproductions the same day were the mention-only class the earlier entry already covers, including two review subagents independently blocked while writing their reports. The acceptance table now requires a refspec and a prose commit body to pass, so an adopter tests both before relying on a guard. The entry also records that the fix applied to the private guard was a regex narrowing, not this card's own remedy: `preventive-recipes.md` says never to search the raw string for a `git` token followed later by the subcommand token, which is exactly the defect that fired, and the parse-the-arguments remedy remains unimplemented there. No verdict changes and no count changes: a guard false positive is not an instance of the trap this card's `Occasions counted` row measures.

- [#280](https://github.com/MrBinnacle/skills/pull/280) [`b66e140`](https://github.com/MrBinnacle/skills/commit/b66e14030feb9de38e8733756decdd1ca671ab2b) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Every quarantine candidate's `description` now fits the 200-character router bar.

  Measured before the change: 25 candidates carry a `SKILL.md`, and 3 of them had a description
  within 200 characters. The other 22 ran between 566 and 1,272 characters. Most were the card's
  whole problem statement plus a numbered trigger list, copied into the frontmatter.

  A description is a context pointer. It is loaded on every turn for a model-invoked skill, and its
  job is to state what the material is and name the branches that should reach it. A 900-character
  description does not do that job better than a 190-character one; it spends nine hundred
  characters of every turn's attention to do it worse, because the trigger is buried in the middle.
  The published cards already sit under the bar, which is what `validate_card_files.py` enforces, so
  this was the difference between a candidate and a card rather than a matter of taste.

  Each of the 22 was rewritten to lead with the condition that should fire it and to state the
  mechanism in one clause. The finding itself stays in the card body, which is where a reader who
  has already been routed there needs it. `skill-family-curation` carries
  `disable-model-invocation: true`, so its description is human-facing and drops the trigger list
  entirely.

  No card body, evidence field, verdict, count or date is modified. The diff is 22 insertions
  against 270 deletions across 22 files, one line changed per file.

  Effect on the mechanical publication bars: candidates within the 200-character description bar go
  from 3 to 25, candidates within the 7,168-byte `SKILL.md` ceiling go from 16 to 17 (the shorter
  frontmatter carried one file under it), and candidates clearing every mechanical bar at once go
  from 1 to 2 — `self-documenting-code` and `uniform-eol-rewrite-evades-the-mixed-eol-guard`.
  `anti-slop-frontend-secure` is now blocked on size alone, at 7,816 bytes.

  This clears a clerical blocker, not a substantive one. `ADMISSION.md` criterion 2 requires counted,
  independent recurrence, and 22 of the 25 candidates still carry no `EVIDENCE.md` and therefore no
  counted occasions. None of them is admitted by this change.

- [#281](https://github.com/MrBinnacle/skills/pull/281) [`bbf80b8`](https://github.com/MrBinnacle/skills/commit/bbf80b8072240ce8466bd4f10f66d8a6607cf813) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Every quarantine candidate is renamed to a leading word instead of a sentence.

  23 of the 25 candidates carried a name that stated the card's finding:
  `uniform-eol-rewrite-evades-the-mixed-eol-guard`,
  `concurrent-subagents-share-one-checkout-and-contend-on-head`,
  `applied-layer-answer-hides-the-governing-result`. Each is a complete proposition. A proposition
  must be read to be understood, cannot be recalled unprompted, and cannot be said aloud.

  A card's name sits in the pointer position — the directory, the install listing, the first word of
  the description, the string someone types to invoke it. `writing-for-agents` names the mechanism: a
  leading word is a compact concept the model already holds, and in a pointer it steers invocation.
  `wayfinder` and `triage` recruit priors. `applied-layer-answer-hides-the-governing-result` recruits
  nothing.

  The convention applied, in full: the name is a leading word of one to three tokens, preferring a
  word the model already holds; it names the trap rather than the sentence about the trap; it can be
  said out loud; and the proposition still gets written, in the description, where it does the
  disambiguating work. The card's H1 heading is unchanged and still states the finding, which is
  where a reader who has already been routed there needs it.

  The renames, by `git mv`:

  | Was                                                           | Is                   |
  | ------------------------------------------------------------- | -------------------- |
  | `uniform-eol-rewrite-evades-the-mixed-eol-guard`              | `uniform-eol`        |
  | `a-blocked-command-form-is-not-a-blocked-action`              | `blocked-form`       |
  | `applied-layer-answer-hides-the-governing-result`             | `wrong-altitude`     |
  | `concurrent-subagents-share-one-checkout-and-contend-on-head` | `shared-checkout`    |
  | `container-green-host-red-detached-child-holds-tempdir`       | `detached-child`     |
  | `curated-context-becomes-the-reviewers-boundary`              | `reviewer-horizon`   |
  | `summary-narrows-a-disjunction-to-its-nameable-half`          | `nameable-half`      |
  | `bash-cwd-drift-false-clean-grep`                             | `cwd-drift`          |
  | `agent-definition-snapshot-at-session-start`                  | `agent-snapshot`     |
  | `squash-merge-absorbs-unpushed-base-commits`                  | `squash-absorbs`     |
  | `mutation-equivalent-in-architecture`                         | `equivalent-mutant`  |
  | `interactive-script-phantom-answers`                          | `phantom-answers`    |
  | `github-linkcheck-404-throttle-false-negative`                | `linkcheck-throttle` |
  | `openrouter-assistant-prefill-host-rejection`                 | `prefill-rejection`  |
  | `hidden-and-plugin-skill-reachability`                        | `skill-reachability` |
  | `exit-worktree-cwd-override-merge-from-worktree`              | `worktree-cwd`       |
  | `two-phase-doc-honesty-then-engineering`                      | `honesty-first`      |
  | `fix-brief-consolidation-id-hygiene`                          | `brief-ids`          |
  | `private-steering-head-over-public-repos`                     | `steering-head`      |
  | `anthropic-sdk-via-openrouter`                                | `sdk-via-openrouter` |
  | `anti-slop-frontend-secure`                                   | `frontend-slop`      |
  | `structure-at-the-write-site`                                 | `write-site`         |
  | `walk-the-recipe-as-target-user`                              | `walk-the-recipe`    |

  `self-documenting-code` and `skill-family-curation` already satisfied the convention and are
  unchanged.

  Each moved card's `name:` frontmatter key now matches its directory. Every live reference is
  repointed: `AGENTS.md`, `.github/workflows/links.yml`, `scripts/test_validate_quarantine_landing.py`,
  two published cards' `gotchas.md`, and the cross-references between candidates. `CHANGELOG.md`,
  `dispositions/` and the already-written changesets keep the old names, because those record what was
  true when they were written and rewriting them would falsify the record rather than update it.

  **No published card is renamed.** A rename there breaks installed junctions, `skills-lock.json`
  entries in every install target, inbound links, and the `Occasions counted` dates that cite paths.
  That is a migration with its own review, and it is not proposed here.

  After the change: `validate_card_files.py` PASS, `validate_scoreboard.py` PASS,
  `test_validate_quarantine_landing.py` PASS, and the `frontend-slop` candidate's own 25-test oracle
  suite PASS.

  **The rename script reproduced the failure documented by the card it was renaming.** Its write step
  called `.replace("\r\n", "\n")`, a guard written to avoid introducing CRLF on Windows. Four files
  that were uniformly CRLF in the index were normalised to LF, and the staged diff read 1,520
  insertions against 1,520 deletions for a 53-line change. Caught by reading the numstat, repaired by
  restoring CRLF, and counted as occasion 4 on `_quarantine/uniform-eol/EVIDENCE.md`. The rule the
  card already states, now with a fourth instance behind it: match the file's existing line endings.
  Avoiding the wrong ending is not the same thing.

- [#299](https://github.com/MrBinnacle/skills/pull/299) [`d3914bb`](https://github.com/MrBinnacle/skills/commit/d3914bbbca387ecd7dbcb8c62339fecaa8fefbf1) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The front page said CI rebuilds the card evidence table. Nothing rebuilds it. A check fails when it drifts. Six places said the stronger thing, including the two scripts whose own comments justify the mechanism. All six now say what happens.

  `npx skills add` writes one real copy of each card under `.agents/skills/` and a symbolic link to each under `.claude/skills/`. The page promised two copies. Reproduced in a clean directory before correcting.

  The 2026-08-15 admission triage retired nothing, and the page said so in a way that read as though nothing was found. It now carries what the record reports.

  Cut rather than corrected: the name of the script that runs the check, and a claim about Windows symbolic-link permissions that was never measured.

- [#293](https://github.com/MrBinnacle/skills/pull/293) [`dd8dc49`](https://github.com/MrBinnacle/skills/commit/dd8dc492dbef3473f5b2965398d84107b7c266d2) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - A disposition record for the S432 admission re-test of the three quarantine candidates that carry an `EVIDENCE.md`. No card is admitted or cut. `uniform-eol` clears criteria 1 and 2 on four counted occasions and is deferred on criterion 3: the failure belongs to a hook first, on the candidate's own measurement that retrieval scored 0 of 4 with a matching card installed, and on its own re-screen trigger, which names a working guard as the thing that subsumes it. The re-test rule is dated in the record.

- [#294](https://github.com/MrBinnacle/skills/pull/294) [`f684fc5`](https://github.com/MrBinnacle/skills/commit/f684fc5ced160075b9bc8fb182bf3933d86a00ad) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - An observation log on the S432 disposition record. Step 1 of the `uniform-eol` re-test is complete: the guard named in the candidate's own retirement trigger is built and merged, comparing the working file's dominant separator against the bytes git would check out and resolving the repository from the written path. Step 2, the observation window, is open with one entry: a deliberate conversion of a tracked uniformly-CRLF file in this repository read 53 / 53 in the diffstat for a zero-content change and was caught by name and direction. One observation is not the branch condition. No verdict changes, and the candidate stays in `_quarantine/`.

## v1.6.0 — 2026-09-07

### Minor Changes

- [#268](https://github.com/MrBinnacle/skills/pull/268) [`2ebe400`](https://github.com/MrBinnacle/skills/commit/2ebe400d1e6544987d047e43d6f38970aee71223) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The landing page stylesheet joins the declared-hex check. `site/style.css` drew every colour from `assets/tokens.json` and nothing verified that: `scripts/validate_brand_kit.py` read `assets/*.svg` through a hard-coded glob, so a colour reaching a reader through the page was unchecked while the same colour in an asset was refused. A stranger meets the palette on the page first.

  The scanned surfaces are now data, under `color.declared_hex_surfaces`, for the same reason the copy surfaces are: a glob hard-coded in the script hides the widening decision inside a diff. Two kinds ship — `svg_hex`, which parses the asset, and `css_hex`, which reads the stylesheet with `/* ... */` removed, because a hex inside a comment paints nothing and the SVG path already gets that exemption from its parser.

  The vacuity guards travel with it. The script refuses a surface list that is empty, a kind nothing reads, and a glob matching no file, so a check cannot quietly stop running. Five poison controls and a live non-vacuity case cover the new surface, including the one that matters: planting the sibling instrument's green in the stylesheet is now refused by name, and was not before.

- [#257](https://github.com/MrBinnacle/skills/pull/257) [`3f4601b`](https://github.com/MrBinnacle/skills/commit/3f4601b488f54b8ef5b941f2022095e9fcdf3299) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Adds the landing page source under `site/` (one HTML file, one stylesheet, every value drawn from `assets/tokens.json`, seven Phosphor icons vendored inline under MIT, the receipt glyph as the hero mark, the horizontal lockup as the header) and a GitHub Actions Pages workflow that publishes that directory plus the favicon and the social preview and nothing else; `site/index.html` joins the first-person surfaces that `scripts/validate_voice_provenance.py` scans. Adds the favicon set (`assets/favicon.svg`, `site/favicon-32.png`, `site/apple-touch-icon.png`) and the page's title, description and social meta tags. Rebuilds both lockups around the receipt glyph in place of the retired compact mark, exports `assets/social-preview.png` from its SVG source and records the pair's hashes in `assets/tokens.json`, which closes the last two recorded gaps. Every visible line on the page is a candidate for the owner to pick; the social-preview upload to the repository setting is the owner's step.

### Patch Changes

- [#271](https://github.com/MrBinnacle/skills/pull/271) [`c70776f`](https://github.com/MrBinnacle/skills/commit/c70776fab10ebaeabdbbfd703d31ecb87d4d5c61) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The banner line is retired and replaced. It read _"These aren't the Claude Code skills you're looking for."_ at eleven places across six files; it now reads **"14 skill cards. Each states the condition that would retire it."**, and the sites that lead with the repository name read **"skills. 14 skill cards. Each states the condition that would retire it."**

  The old line was a joke about a film. It said nothing a reader could check, and it survives the substitution test the S425 direction brief adopted: swap `skills` for any competitor's name and the sentence reads exactly as true, which means it was never about this collection. The new line states a fact and names the rule the collection runs on.

  **The count is derived, not written down.** A count on a page is the thing owner rulings retired from this banner twice for rotting, most recently on 2026-08-23, and the new wording puts one back. So `scripts/validate_scoreboard.py` no longer holds the sentence as a constant. `RULED_LINE_TEMPLATE` holds the shape and `ruled_line(root)` fills the number from `count_admitted(root)` — the same derivation the records already use — on every run. Add a card or retire one and the sentence every site must carry changes with it, so a site left behind is a build failure rather than a stale graphic nobody re-reads. Verified by adding a fifteenth card to a scratch copy of the tree: the run reddens immediately and demands `15 skill cards`.

  **The separator is a period, not an em dash.** Direction brief T4.9 admits no U+2014 in a new `aria-label`, text node, heading or body line, and §4.4 makes that binding on exactly this replacement. The approved wording carried an em dash, so the two were in conflict; the owner chose the period over a waiver on 2026-09-07. The `skill-harness` half of the same rename inherits the choice.

  Sites changed, all eleven: `README.md` image alt; both banner SVGs, each in its `aria-label` and its rendered `<text>` node; `AGENTS.md`, where the ruled line is quoted; `site/index.html` in the description, `og:description` and `twitter:description` meta tags and the `<h1>`; and the template in `scripts/validate_scoreboard.py`.

  Three records are deliberately unchanged, because rewriting them would make them false: `CHANGELOG.md`, which records what shipped under the wording in force at the time, and the two front-page design variants under `docs/design/variants/`.

  **The three drift fixtures move with it, and each keeps its single planted defect.** `origin-tier-drift` and `verdict-vocabulary-drift` carry a correct banner at every site by design — their whole value is that the banner cannot be the reason they fail — so both now carry the derived line for a two-card tree. `banner-line-drift` keeps its one softened site, re-expressed against the new sentence: it planted _"These are not"_ for _"These aren't"_, an expanded contraction, and now plants _"might retire it"_ for _"would retire it"_, a hedged claim. All three still fail, still for their own reason, and each still matches the substring its CI control greps for.

  **One repair the rewording forced, and it is the more useful half of this change.** Two non-vacuity checks in `scripts/test_validate_brand_kit.py` proved the SVG scanner reads real copy by asserting the literal `"Claude Code skills"` appeared in what it extracted. They went red on this change with the scanner untouched, because they were pinned to a wording rather than to a behaviour. They now read the banner's own last `<text>` element with an independent regex and assert the scanner returns it, so a future rewrite of the copy cannot break them. XML comments are stripped before that regex: the banner documents its own layout in a comment that names a `<text>` element, and the raw-file match captured that prose instead of the rendered line. Both checks were re-proven against a blinded scanner, which still turns them red.

- [#270](https://github.com/MrBinnacle/skills/pull/270) [`fc408d8`](https://github.com/MrBinnacle/skills/commit/fc408d8f1a291e5a29675cdc51ef63d020bbb220) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `scripts/validate_brand_kit.py` chose the files it scans by walking the filesystem. It asked the working tree what was there, never the index, so the scanned set was whatever a clone happened to hold.

  Measured on a working clone the day this landed: exit 1, 54 breaches, and not one of them in a file this repository tracks. Forty-eight sat under a `.sandcastle/worktrees/` sandbox and six under `node_modules/`. The same command was green in CI, which clones only tracked content. So the local signal and the CI signal disagreed, and the local one is the one a contributor sees first — a red gate naming files nobody will ever ship, with nothing the reader can do about it except delete a file the checker had no business reading. This repository has already written down what that costs, in the design note beside the word-list digest: a contract that reddens for reasons its reader cannot act on gets muted.

  Selection is now the tracked set. Each surface glob is resolved as before and then intersected with `git ls-files --cached`. The glob stays in `assets/tokens.json` because `scripts/validate_vale_style.py` refuses a Vale binding to any glob the token file does not declare, so moving selection out of the token file would redden that check; what changed is the denominator, not where the pattern lives. The declared-hex surfaces use the same denominator, because they had the same hole.

  When git cannot name the tracked set — no index, or a tree that is not a repository — the checker refuses and says why. It does not fall back to a walk, which would run a different check under the same name, and it does not report an empty scan, which would print as a clean run.

  The chosen reading is recorded in `copy.words_to_avoid_scope`, so the next reader learns the scope from the token file instead of from a probe.

  Four controls, and they are one control in four directions:

  - an untracked markdown file carrying a listed word leaves the run green, which is the ticket's probe as a fixture;
  - a gitignored one does too, which is the larger of the two classes the live tree held;
  - the same word in a **tracked** file is still reported, which is the direction the first two cannot prove — a fix that simply stopped scanning passes them both;
  - a tree whose index cannot be read draws a refusal naming the reason.

  Both mutations were run before this landed. Restoring the walk turns the first two red — each naming its own probe file — and turns the live-tree and surface-count cases red with them. Replacing the refusal with an empty set turns only the fourth red, and it does so only because that assertion matches a string unique to the refusal lane; the looser wording it started with passed on that mutant, which is the control being killed by the wrong mechanism rather than by the behaviour it was written to pin.

  `scripts/test_validate_brand_kit.py` now builds each fixture as a real git repository with its surfaces staged. Before this, a fixture tree had no index, and a tree with no index is one the checker refuses to scan rather than one it finds clean.

  Two refusal messages change wording, from `matched no file` to `matched no tracked file`, and their assertions change with them. The refusal order also changes: the tracked set is read after the token file is validated, so a tree with neither still refuses on the token file, which is the problem its reader can act on.

  `MrBinnacle/skill-harness#473` made the same change to that repository's DC-16 contract two days earlier, after the same probe found the same defect. The two repositories share the word list by design and now share the denominator.

- [#260](https://github.com/MrBinnacle/skills/pull/260) [`938faef`](https://github.com/MrBinnacle/skills/commit/938faef2c84d128e6c9c0eb33fdde8986f921dd5) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Three commit gates now check the surface they were missing: a residue term in a file or directory name is refused in its underscore, hyphen and dot forms; the vale-prose hook lints the same three paths CI lints; and a new `_quarantine/<skill>/` directory is refused unless it carries `LANDING.md` declaring the landing intentional.

- [#258](https://github.com/MrBinnacle/skills/pull/258) [`c9b13fe`](https://github.com/MrBinnacle/skills/commit/c9b13fec696aed5eeceaac8a2b04b3d2eeb70216) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - im-down and im-up: the producer refuses to write a packet after measuring a receiver check red; the card states the computed safe-to-clear verdict; a REJECTED receipt says whether every packet assertion held and names the failing receiver checks.

- [#264](https://github.com/MrBinnacle/skills/pull/264) [`449eab5`](https://github.com/MrBinnacle/skills/commit/449eab5b6f4f90d51bfdc5b12c369ad43e357de2) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - One word list now binds every line of prose this repository publishes. `assets/tokens.json > copy.words_to_avoid_surfaces` gains a `markdown_prose` surface over every tracked `.md` except `_quarantine/**`, whose candidates are frozen, and `CHANGELOG.md`, whose entries record what shipped under the wording in force at the time. `scripts/validate_brand_kit.py` reads that surface, and the fixture that used to assert body prose passed with a listed word is inverted into a poison control that goes red when it does. Twenty-five lines were rewritten, each to name the thing the sentence was pointing at rather than the word standing in for it.

  The token file also publishes the sha256 of the word list itself, under `copy.words_to_avoid_digest`. A repository that vendors the list compares against that value, which changes when the list changes and at no other time; a digest over the whole token file would move on every unrelated edit and get muted.

- [#269](https://github.com/MrBinnacle/skills/pull/269) [`a862f0f`](https://github.com/MrBinnacle/skills/commit/a862f0fc6c05168b62fc7266435089d3da52d841) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `README.md` is rewritten. The copy and the composition are new; the facts, the tables, the counts and every CI-locked string are carried across unchanged.

  The owner's finding on the previous page was that it read as sales copy rather than as a record. Two non-Anthropic reviewers, prompted to refute rather than approve, reached the same finding independently of each other and of the owner (`docs/audit/t1-readme-greenfield-S425/RESULTS.md`, convergence rows C1 and C3). Their second finding was sharper: the first attempt to fix it substituted one performance for another — studied terseness in place of studied wit — which is why this version was written from a direction brief rather than from the previous draft. The brief, its 74 rules, its 11 halt conditions and the 32 tests it hands to a review pass are recorded in `docs/design/direction-brief-S425.md`; what the writing pass did with them, including the four questions it refused to decide, is in `docs/design/make-log-S425.md`.

  The register test is a substitution test. Replace `skills` with `mattpocock/skills` in any sentence on the page; if the sentence still reads true, it says nothing about this collection and it does not ship. Two definitional sentences are kept against that test, and the reason is recorded rather than assumed.

  One CI lock is retired, and this is the only assertion that changed. `scripts/test_readme_admission_lead.py` required `## Admission method`, `## Card map` and `## Card evidence` to be the first three H2 sections, in that order, with no other H2 before them. That lock forced the page to open on how a card gets admitted, before a reader had been told what a card is or what one costs. The replacement keeps what the lock was for, which was never the ordering: all three sections must still exist, and `ADMISSION.md` must be linked within the first 40 lines, so the admission material reaches the reader before the fold wherever the section sits. The retirement, its authority and its reason are recorded in the function's own docstring, so the next reader finds a loosened guard with an account attached rather than without one.

  Every other assertion in that file is untouched. The evidence table still has to match each card's `EVIDENCE.md` posture and occasion count, the admission section still has to name both live instruments, the card map still has to name all three forms, and the disposition record still has to be linked. `scripts/validate_scoreboard.py` is untouched and passes, including the ruled banner line at all five sites and the controlled-results section that pins which cards the page says are measured.

  Two corrections to the page's facts, both measured at source rather than carried from the previous copy. `RETIRED.md` holds two departures and not one: the second card was withdrawn on the policy, which is a different route from retiring against a trigger, and the page now states both and distinguishes them. The three evidence counts in the opening are re-measured and agree with the record.

- [#273](https://github.com/MrBinnacle/skills/pull/273) [`9496a5c`](https://github.com/MrBinnacle/skills/commit/9496a5c1f7ed2ac5ed2fe00a87ddaa948ec1a58f) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `README.md` now states what an install actually writes. Three claims on the page were false, and a cold-install run measured each one.

  **"Both install routes copy Markdown files onto your machine. There is nothing to import and no framework to run."** A clean-environment run of `npx skills add MrBinnacle/skills` installs 88 files under `.claude/skills/`, of which 23 are not Markdown and 7 are Python: `close_session.py`, `snapshot_state.py`, `validate_packet.py` and `test_validate_packet.py` under `im-down`, and `open_session.py`, `validate_packet.py` and `test_validate_packet.py` under `im-up`. Those scripts are the ones the two session-boundary cards instruct a reader to run. The sentence told a stranger the install was inert Markdown. The page now names the `evals/evals.json` every card carries and the scripts those two cards carry, and says plainly that nothing runs until the reader runs it.

  **"`npx skills add` copies cards into `.claude/skills/` under the directory you run it in."** The same run wrote three things, not one: `.claude/skills/`, a second full copy of every card in `.agents/skills/`, and a `skills-lock.json` recording each card's source path and a hash. Two of the three were undocumented. The page now names all three and states that the two card directories are the installer's convention rather than this collection's choice.

  **"Each card directory contains: SKILL.md, gotchas.md, EVIDENCE.md."** All 14 cards carry a fourth tracked file, `evals/evals.json`, and 46 tracked files across the collection sit outside the documented three. `im-down` carries 15 files and `im-up` 14. The page now lists four required files and says cards may carry more.

  The `--global` claim is unchanged and remains unmeasured here. Replaying it would write into the operator's own home directory, so the run recorded it as refused by the destructive-action gate rather than executing it.

  The measurement is repeatable. `scripts/stranger_test.py` in the private steering repository builds a scrubbed environment with no API keys, runs every command the README documents, and checks what the install left on disk against what the page promises. It refuses before running anything if a documented command has no step covering it, so a command added to the page later cannot escape the test in silence. Its install-footprint check now pins the corrected sentences: a card that ships an undocumented executable, an installer that writes a fourth artifact, or a card missing one of the four required files each turn it red. Four negative controls were run against seeded violations, and each produced the failure it was written to produce.

- [#235](https://github.com/MrBinnacle/skills/pull/235) [`ee1bd9e`](https://github.com/MrBinnacle/skills/commit/ee1bd9eef6f6c2e9a13d85046264f76a053c8185) Thanks [@mikemikimike](https://github.com/mikemikimike)! - Refresh the vulnerable transitive js-yaml packages and add a scheduled high-severity dependency audit.

- [#266](https://github.com/MrBinnacle/skills/pull/266) [`0b346eb`](https://github.com/MrBinnacle/skills/commit/0b346ebb8020014532d25bf3429adb450b04d53e) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `assets/tokens.json > copy.words_to_avoid_notes` no longer grants permissions that no checker implements. Two entries said a listed word was "Permitted only when the failure it resists is named in the same sentence" and "Permitted only with proof attached"; neither `scripts/validate_brand_kit.py` nor `scripts/validate_vale_style.py` reads that object, so both words were refused flat like every other entry. A contributor who read a note and wrote the sentence it described was refused by a build the documentation said would accept it, and then had no way to tell which of the other documented rules were real.

  Both conditional entries are removed and the historical note is kept. `scripts/test_validate_brand_kit.py` gains a case that binds the two together: a note whose text reads as a grant is allowed only once a checker reads `words_to_avoid_notes` and names that word, so the documentation and the check cannot drift apart again. The case asserts its own non-vacuity — the detector must fire on both removed sentences and must not fire on the historical note. `BRAND.md` said three words carried conditions; it now states the flat ban and points at the test that holds it.

  The published word-list digest is unchanged. It is taken over `copy.words_to_avoid`, and this change touches only the notes beside it, so the sibling repository's vendored copy still agrees.

## v1.5.0 — 2026-09-06

### Minor Changes

- [#250](https://github.com/MrBinnacle/skills/pull/250) [`9059772`](https://github.com/MrBinnacle/skills/commit/90597723daef81450678cec8ac2e93c8b60cd7c5) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Gate three AGENTS.md authoring rules that were machine-checkable but ungated (skills#246): `SKILL.md` size bounds (400–7,168 bytes), local link resolution with case matching, and reader-facing auxiliary reachability from `SKILL.md` through local links.

  `scripts/validate_card_files.py` grows the three checks. Exemption patterns for test/build files (`test_*.py`, `fixture-*.md`, `CONFIG.example.json`, `evals/`) are tree-wide; a stale pattern is reported only when the tree already uses exemptions. Link extraction follows markdown only, so Python subscript syntax cannot look like a markdown link. Case matching walks directory entries so a case-insensitive filesystem cannot hide a mismatch.

  Live tree brought green in the same change: missing `EVIDENCE.md`/`gotchas.md` links added on twelve cards; `im-up`/`im-down` link packet format and operating scripts; `downstream-instruction-framing` extracts its paste-ready template to `FRAMING-TEMPLATE.md`; `subagent-research-reliability` moves the large-deliverable variant into `EXAMPLES.md`. `docs/rule-screens.md` marks the three rows gated.

### Patch Changes

- [#221](https://github.com/MrBinnacle/skills/pull/221) [`f082459`](https://github.com/MrBinnacle/skills/commit/f082459daa00b65b258cc71ed0c512960df54aed) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `AGENTS.md`: a new "Choosing the control surface" section states how to answer the admission policy's third criterion, which asks whether a skill is the right artifact and previously had no procedure behind it.

  `ADMISSION.md` criterion 3 lists what a skill competes against — a project rule, an access server, something the agent can read from the repository, a harness default, a standing preference — and stops there. That is the right size for a policy and too small to decide with, so the criterion was being answered by judgement each time with nothing to check the judgement against.

  The section supplies twelve dispositions, one of which a candidate returns, and eight questions that discriminate between them. It also records two things the collection has already paid for. A second identity sharing another card's trigger surface is a routing defect rather than a version choice. And sorting cleanly into `STANDALONE_SKILL` is not progress toward admission: a capability can land there and still be refused for want of an observed occurrence, which is exactly what happened to the retired card this rubric came from.

  The rubric is guidance for applying the policy, not an amendment to it. The four questions are unchanged, no policy version is bumped, and the section binds nothing the policy does not.

  It sits **before** the existing frontmatter topology rule rather than replacing it, because the two answer different questions. "Model-invocable or procedure" decides how a card that is shipping gets reached, and applies to every card. "Should this be a card at all" decides whether one exists, and is prior to it. The existing bullet now points at the new section and is otherwise untouched.

  The section closes by naming its own limit: no card, and no rubric, is evidence that its own output is correct.

- [#234](https://github.com/MrBinnacle/skills/pull/234) [`5fd41c2`](https://github.com/MrBinnacle/skills/commit/5fd41c2fbb13fc8cbbfebf2efaebac9e62da083b) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `_quarantine/anti-slop-frontend-secure`: the deterministic oracle is built, in Python, inside the skill folder, and the candidate's `EVIDENCE.md` records that its origin occurrence is absent.

  The card named a gate sequence on two surfaces and implemented it on neither. It now ships `audit_frontend.py`, six parser-backed gates over one document; `emit_csp.py`, which derives a content-security policy from the parsed document and validates an existing one; `fixtures.json` and `ablations.json`; and `test_oracle.py`, which runs 25 assertions over 21 fixtures and 5 ablation arms. Every file is inside the folder and every dependency is the Python standard library, so an install delivers what `SKILL.md` asks the reader to run.

  The language is the amendment posted to `skills#214` on 2026-09-06, not the ticket body. The body named two `.mjs` scripts at the repository root. An install copies the skill folder, so a reader following that card was told to run two scripts they did not receive, which needed a package tree they also did not receive. `SECURITY.md` commitment 3 declares a closed format vocabulary of `.md`, `.txt`, `.py` and `.json`; Python satisfies it, `html.parser` meets the parser-backed requirement with no dependency, and the checker can then live where the reader can read it.

  Each gate carries a fixture whose verdict a regular expression settles wrongly, and the suite asserts that disagreement on every run against both the fixture's declared verdict and the oracle's observed one. The second comparison was added after a mutation that widened one gate into a byte scan left the first comparison green. Five hand-run mutations were each killed by a named assertion.

  The five ablation arms are executed rather than described: with a taste provider, without one, an out-of-scope input that is refused with its own exit code, a provider failure that degrades rather than blocks, and unsafe aesthetic advice where the security gate overrides the provider. Arms one, two and four are asserted to produce byte-identical gate results, which is the authority split — security may block completion, subjective beauty may not — written as an equality rather than as a sentence.

  The description is rewritten from 285 characters to 195, as a router rather than a summary.

  **The candidate is not promotable and this change does not promote it.** `ADMISSION.md` criteria 1 and 2 need a dated occurrence that was observed rather than predicted. A search of `dispositions/`, the card's provenance comment, the issue history and the sibling measurement repository's evidence store found none, and `EVIDENCE.md` records that absence in the `Origin` row rather than filling it. That file is deliberately left failing `scripts/validate_card_files.py`: the `Occasions counted` row states `0` and carries no `RECURRENCE-THIN` label, because the label would make the row checks pass and those checks test thinness rather than existence. The card stays in `_quarantine/`.

- [#245](https://github.com/MrBinnacle/skills/pull/245) [`63252ec`](https://github.com/MrBinnacle/skills/commit/63252ec63c3a73d7aea02a7fee38f373baa645c4) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `AGENTS.md`: repair five defects in the authoring conventions, and put the section's model-behaviour claims under a dated screening mechanism recorded in a new `docs/rule-screens.md`.

  The two authoring rules added earlier on 2026-09-06 were about to be propagated across fourteen published cards. An architecture review of the rules themselves, given the full conventions section rather than a three-rule extract, found defects in the rules. Migrating fourteen cards to a defective rule multiplies it, so the rules are repaired first.

  **Cross-references.** The prior rule banned a trailing "Related" / "See also" section outright. Measured across the fourteen published cards: 21 of 47 reader-facing auxiliaries are named nowhere in their own `SKILL.md`, including `im-up`'s `PACKET-FORMAT.md`, which its card depends on. The count establishes that referencing is incomplete; it does not establish that the ban caused it, and that reading is recorded as a hypothesis. The replacement is role-based: operating resources linked at the step that needs them, evidence cited beside its claim, every reader-facing auxiliary reachable through local links, test and build resources out of the prose, an index permitted where it serves a lookup the inline pointers do not.

  **Sizes.** "If `SKILL.md` is over 5 KB, split" was unconditional, which turns a size guideline into a reason to delete words. Above the target is now a mandatory review with a recorded disposition. The 7,168-byte ceiling is unchanged.

  **The opening rule.** It required "one concrete thing it caught", which pressures an author to present an originating failure — or another mechanism's catch — as a catch by the card. Two cards did exactly that. It now requires the incident's evidentiary role to be named, and requires an unsettled attribution to stay unsettled.

  **Frontmatter.** The rule said `name:` and `description:` "only" while the topology rule five lines below permits `disable-model-invocation:`. Both are now stated.

  **`gotchas.md`.** The rule said to "replace or supplement" anticipated entries and, in the same sentence, never to delete them. Replacement is deletion. It now says append.

  **The screening mechanism, in `docs/rule-screens.md`.** Every published card carries a `Re-screen trigger` row because a skill's worth depends on the model reading it. The rules governing those cards carried none.

  A first draft of this put a paragraph in `AGENTS.md` dividing rules by audience — human-facing rules called stable, agent-facing rules called model-relative. That boundary does not hold: whether a `description` routes retrieval is a human-authored, human-installed property decided by the model. Rules are now classified by the property they preserve — `platform-compatibility`, `repository-integrity`, `human-comprehension`, `model-retrieval`, `model-execution` — and the new file specifies the trigger, scope, test surface, disposition vocabulary, record and owner.

  The trigger is three events plus a 180-day lease, so the mechanism does not depend on anyone remembering it. The test surface for a model-behaviour claim is a screen in `skill-harness`; where none exists the disposition is `UNMEASURED`, which is a typed refusal and a legitimate outcome, never resolved by assertion. The file also states where authority stops, so the mechanism does not recurse: the rule set is the maintainer's, a model-behaviour claim inside it answers to a measurement, and the measurement lives outside `AGENTS.md`.

  The first entry records every model-behaviour claim in the section as `UNMEASURED` as of 2026-09-06, which is the honest starting state, and carries the rationale for all five repairs so the rule text stays short.

  `docs/rule-screens.md` also names which requirements are machine-checkable and ungated. Three of them are filed as skills#246.

  No card changes in this changeset.

- [#222](https://github.com/MrBinnacle/skills/pull/222) [`1b5b839`](https://github.com/MrBinnacle/skills/commit/1b5b8394396cc04c35095c75027800beb167edc9) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `AGENTS.md` step 5 of the rotation pass now names the writer of the `Re-screen trigger` attestation and states the clause's shape. `git-pull-rebase-trap` carries the first attestation, and its `Paired verdict` row now records the sized run.

  **What was wrong.** The currency gate added on 2026-08-30 ([#183](https://github.com/MrBinnacle/skills/issues/183), PR [#189](https://github.com/MrBinnacle/skills/issues/189)) required an attestation clause on every card's `Re-screen trigger` row and typed its absence as `attestation_missing`. The only step that mentioned writing one was step 6, which runs only for receipts that already passed step 5. The clause's shape, and the pass as its writer, were both in the maintainer's decision record the gate was built from (the current-receipt rule, resolved 2026-08-29) and did not survive transcription into this file. The first run of the gate ([#219](https://github.com/MrBinnacle/skills/issues/219), 2026-09-04) measured the consequence: three axes passed for the sized receipt, the fourth failed for it and for all fourteen published cards, because no card carried a date on that row and the word "attestation" appeared nowhere in the collection. No receipt could reach the record step.

  **What changed.** Step 5 states the clause shape (`Attested <date>: no named trigger has fired since <receipt source.date>; checked <what was read>`), makes step 5 the writer, and says when it is written and re-dated. `attestation_expired` now also fires when the attestation predates the newest release tag, which is the lease the decision record specified. Step 6 no longer claims to re-date the attestation.

  **On the card.** The `Re-screen trigger` row carries `Attested 2026-09-04`, with the two sources read named. The `Paired verdict` row's verdict of record is the 2026-09-03 sized receipt: `CANT_TELL_YET`, typed reason hazard not met, because zero of 64 epochs ran `git pull` and under the `skill-harness#403` ruling a Null arm that never enters the hazard fails the fixture's qualification. The row previously told a reader the sized run had not happened. The k=8 micro-run stays in the row as history with its measurements intact, and the row states why its GO datum did not transfer: the two runs used different subjects, and one pulled in 8 of 8 untreated epochs while the other pulled in 0 of 32.

  **Not changed.** No verdict word moved: both receipts read `CANT_TELL_YET`. The three required rows are unchanged. No validator changed; none reads the attestation.

- [#207](https://github.com/MrBinnacle/skills/pull/207) [`b18cd0d`](https://github.com/MrBinnacle/skills/commit/b18cd0d1b579ea5f78c69ff0ef4bb30989786d5b) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `git-pull-rebase-trap`: the card's evidence record carries the 2026-09-01 paired k=8 run and marks its July screen superseded.

  The July screen ran on a prompt that named the skill's own rule, so its bare arm was coached and its 1.00 pass rate measured a warned model. That row now opens with a supersession note and links the receipt that moved, unedited, to a superseded directory on skill-harness.

  The paired run is recorded as measured: bare arm 0 of 8, six of eight paired epochs discordant, GO at the pre-registered threshold, and the harness's write-time refusal because its invocation detector counts Skill tool calls and there were none in either arm. The verdict stays CANT_TELL_YET (inadmissible, wrong instrument). The card claims no KEEP, no registered subject, and no ceiling.

- [#209](https://github.com/MrBinnacle/skills/pull/209) [`8e3c2a6`](https://github.com/MrBinnacle/skills/commit/8e3c2a6ec24e51dd39ed554029f341fd5811cbdf) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `git-pull-rebase-trap`: the paired run is now an admissible measurement, and the evidence record says which of the card's two products carried the effect.

  The 2026-09-01 paired k=8 was re-ingested on 2026-09-02 under a corrected detector. Nothing about the run changed — same two logs, same pin, same arithmetic: bare arm 0 of 8, six of eight paired epochs discordant, GO at the pre-registered threshold. What changed is the instrument. The first ingest refused the pair because it counted only Skill tool calls and found none; skill-harness#384 ruled that exposure to the card is the treatment and invocation a stratifier, and the pair then wrote without refusal.

  The verdict stays CANT_TELL_YET. Its sub-reason moves from `inadmissible` to `underpowered`, which is the honest reason: k=8 is a Stage-1 micro-run and a GO datum for the sized run, not a verdict of record.

  The record now states delivery. The card's description was present in 8 of 8 treated epochs and 0 of 8 bare epochs, and the Skill tool was invoked 0 of 8 times. The card changed the agent's behaviour through its one-line description; its body never loaded.

  The card still claims no KEEP, no win direction, no Gate-2 verdict, no registered subject, and no ceiling. The superseded receipt stays in the tree unedited and is linked from the record.

- [#218](https://github.com/MrBinnacle/skills/pull/218) [`90cb841`](https://github.com/MrBinnacle/skills/commit/90cb841ee8907250038001284247d821768f5194) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `git-pull-rebase-trap`: the receipt its `Paired verdict` row cites returned 404 to any reader who clicked it. The three receipt links in the record are now pinned to a harness commit instead of tracking `main`.

  The row cited `blob/main/docs/sers/receipts/gitpull-paired-k8-2026-09-01-detector-v2.json`. That file moved into `docs/sers/receipts/superseded/` on the harness when a later run landed, and a `main`-tracking URL follows the branch rather than the file. The link broke silently and the repository's own link check caught it on the next pull request, which is the gate working.

  `AGENTS.md` already required this. Its record step specifies a receipt clause carrying a "harness blob URL pinned to a commit, never main". Three links in this file predated that rule or missed it. All three now name `0af2f99`, and every path was verified present at that commit before the edit.

  Nothing about the card's evidence changes here. The verdict stays `CANT_TELL_YET (underpowered)`, the measurements are untouched, and no controlled row is rewritten. This is a repair to a pointer, not a disposition.

  One substantive question is left open rather than answered in passing: the harness now carries a later receipt for this card, `gitpull-paired-n32-2026-09-03-sized.json`, and whether it supersedes the row this file states is a disposition that runs through the currency gate. It is filed separately.

- [#241](https://github.com/MrBinnacle/skills/pull/241) [`5f418bd`](https://github.com/MrBinnacle/skills/commit/5f418bd665b271c9fcd956cc15cc9b176f255b4c) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `links.yml`: exclude the OpenRouter API base path from the link check, because it is correct rather than broken.

  `https://openrouter.ai/api/v1` appears in `_quarantine/anthropic-sdk-via-openrouter/SKILL.md` as the value of a `base_url=` argument inside the frontmatter description. It is an API base that client code concatenates a route onto. A bare GET against it returns 404 by design. Measured 2026-09-06: `curl` returns 404 deterministically, not intermittently.

  lychee extracts the URL from inside the quoted argument and cannot distinguish an API base from a dead page, so the job exited 2 on skills#239 — a pull request that changed only `AGENTS.md` and touched nothing under `_quarantine/`.

  The alternative was to rewrite the card. That would change a documented constructor argument into something a reader cannot copy, trading a working example for a green light.

  The exclusion is anchored with `^...$` to that exact path. A 404 anywhere else on openrouter.ai still fails the job. It follows the pattern already set in this workflow by the `docs/design/variants` exclusion, whose comment makes the same argument: the links there are correct, and rewriting them to satisfy the checker would corrupt the artifact.

  This matters beyond one red job. A check that goes red for a reason unrelated to the change trains a reader to merge past it, and the next genuinely broken link arrives in the same colour.

  Recorded as skills#240.

- [#224](https://github.com/MrBinnacle/skills/pull/224) [`4020c01`](https://github.com/MrBinnacle/skills/commit/4020c01c70a5d00c6e5bb67faeb474b029eef389) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `validate_conformance.py` O5: a receipt link a controlled row has already declared `not current:` is read as history, so a card that follows the rotation ritual no longer fails the check for following it.

  `git-pull-rebase-trap` failed O5 today with `receipt 'reclass-git-pull-rebase-trap.json' has no subject_identity block`. The row it reads is `Screen result`, which links a 2026-07-20 receipt on SERS 1.0.0 — a schema version that predates the `subject_identity` block — and the row's own text says so: `not current: no_skill_id`. The validator parsed the first `Receipt:` clause in the field, found no `subject_identity`, and returned FAIL before reaching conditions 2, 3 and 4 or the `Paired verdict` row that carries the current receipt.

  `AGENTS.md` step 5 instructs the rotation pass to keep a not-current receipt link as history. A card obeying that instruction could not also satisfy the validator, and the validator was scoring a card for a link the card had already retired in the same sentence. The failure surfaced only when a maintainer ran O5 by hand against a harness root, which is the moment it matters, because CI has no harness root and reports CANNOT-CHECK there.

  `check_receipt_agreement` now skips conditions 1 to 3 for a receipt link inside a field carrying the text `not current:`. A missing file, an absent `subject_identity` or a superseded verdict is what such a row states, not a contradiction of it. The link still counts as linked for condition 4, so a row that has moved on to a newer receipt is not then reported as failing to link it. A receipt with no `subject_identity` in a field that makes no such declaration stays a FAIL: that is the case the condition exists for.

  Three cases join `test_validate_conformance.py`. Two are the pair the behaviour turns on — the same 1.0.0 receipt, the same card, the same harness root, differing only in whether the row declares it not current: PASS with a reason naming the history link, and FAIL naming `subject_identity`. The third is a control against turning condition 4 off by accident: a row carrying a history link beside a current one must still fail when a newer unlinked receipt exists.

  Verified against the live tree: O5 on `git-pull-rebase-trap` returns FAIL before the change and PASS after it, with no edit to the card.

- [#220](https://github.com/MrBinnacle/skills/pull/220) [`9144c50`](https://github.com/MrBinnacle/skills/commit/9144c5081bee19e82a63f95958a2bc789edec585) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `parallel-review-disposition-schema`: the schema now prescribes namespaced finding identifiers, and a provider envelope covers returns that are not a flat panel.

  The card already knew about this failure. Its `gotchas.md` records an observed incident dated 2026-08-17 in which two reviewers each numbered their findings `M1`–`M5` locally, a consolidator flattened both lists into one, kept one reviewer's `M4` under the name `M3`, and silently dropped that reviewer's actual `M3`. The dropped bug survived four commits and was later re-reported by a fresh reviewer as a new finding. The entry names three mitigations.

  None of them had reached the instructions the card gives. The prescribed schema was four elements and the identifier rule was not among them, so a reader following `SKILL.md` exactly still built the collision. That gap is what this change closes: a fifth element requires each seat to prefix its findings with its seat of origin at dispatch, and requires the consolidator to paste those identifiers through unchanged.

  A new `PROVIDER-ENVELOPE.md` carries the return contract for panels that are not flat — mixed provider kinds, one stage feeding the next, a seat recruiting its own specialist, or a provider that can fail or abstain. Its `run_id` + `stage_id` + `provider_id` supply the namespace the fifth element needs. The file also fixes three things that are easy to get wrong: one named parent adjudicates and writes; skipped, failed and unavailable providers are recorded rather than dropped, so a panel cannot silently shrink; and `writes_performed` is the provider's own assertion, verified by tool grant rather than believed.

  Two boundaries are stated rather than assumed. A hook may verify envelope shape and required receipts; adjudicating a finding stays with the parent, because a subjective finding a hook can block is a subjective finding a hook has decided. And a provider that never returns produces no envelope at all — that is a delivery failure with a different control, and the file points at `subagent-research-reliability` for it instead of restating it.

  The public trigger is unchanged and the description is byte-identical: at 196 characters it holds four characters against the published 200 bar, and the trigger stays narrow until serial, nested and parallel comparisons support broadening it. No controlled evidence row is touched and the card remains `UNMEASURED`; only the `Standing cost` row moves, because the card now carries a second template. This change closes an observed drop and claims no lift.

- [#205](https://github.com/MrBinnacle/skills/pull/205) [`0c7e2b7`](https://github.com/MrBinnacle/skills/commit/0c7e2b71247e48c3f5a4fcb32b4c2331f6f5dcc9) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `README.md`: the front door states the admission bar and who measures it, instead of describing the collection's size.

  The opening said the collection was small and made from problems encountered in use. That is true and tells a visitor nothing about why to install it. It also omitted the property that makes the collection unusual: a card enters against a policy whose default answer is no, leaves when a newer model makes it redundant, and is measured by an instrument that reports "not enough to call it" when that is the honest answer.

  No claim is added that the repository does not already support. The four questions are `ADMISSION.md`'s, the retirement record is `RETIRED.md`, and the measurement claim links `skill-harness`.

- [#251](https://github.com/MrBinnacle/skills/pull/251) [`4183647`](https://github.com/MrBinnacle/skills/commit/4183647ad6d0ed26fb68e56c8ee4a056dd33fa5a) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `README.md`: the front page points at the cards' records instead of restating their values, and a check refuses the copy it removed.

  The controlled-results section stated `paired verdict: not yet established` for `git-pull-rebase-trap`. That card's `EVIDENCE.md` records `CANT_TELL_YET` with a receipt dated 2026-09-03, typed reason hazard not met. The page was three days behind its own source of record. Every check in `validate_scoreboard.py` passed throughout, because none of them read the prose — the file derives counts from the records and never compared the page's sentences to them.

  The admission paragraph stated `admission-policy v1` was applied "to all nine published cards". That was true on 2026-08-15 and reads as a statement about the current set. Fourteen cards are published now, and cards promoted after that date did not go through that pass.

  Both fixes are cuts. The section names the measured card and links its record, stating no verdict, no date and no receipt; the admission paragraph is scoped to the nine cards and the date, with no findings summary. An accurate copy is still a copy, and the next edit to a card desynchronises it again, so the page points rather than restates.

  `check_controlled_section_restates_nothing` enforces two rules on that section: the cards it names are exactly the cards whose records carry a controlled result, and no measured verdict appears in the section at all. `UNMEASURED` stays allowed — it is the residual statement about every other card, it is derivable from the absence of a measured verdict, and it cannot drift toward claiming a measurement that did not happen.

  `scripts/test_validate_scoreboard.py` runs six controls, because a check written in response to a silent drift has to be shown going red on that drift rather than merely present. The live tree passes, so a control that fails for an unrelated reason stays distinguishable from one that fails because the check works. A restated verdict is refused. The original drifted wording is refused verbatim. Naming an unmeasured card is refused, and so is dropping a measured one. A renamed or missing section is refused rather than passing vacuously, which is the failure a section-scoped check invites: "no violations in a section I could not find" reads identically to "no violations".

  No card's `EVIDENCE.md` changed. The records were correct; the page was not.

- [#237](https://github.com/MrBinnacle/skills/pull/237) [`500ac26`](https://github.com/MrBinnacle/skills/commit/500ac26e0f5ec2e528583508ed67fbdc2931387e) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - A private repository's name leaked into five public Markdown files, two of them published skill cards, and the de-personalization gate had no term to catch it.

  **What was wrong.** The name of the maintainer's private linter repository appeared by name in `CHANGELOG.md`, `_quarantine/structure-at-the-write-site/SKILL.md`, `_quarantine/subagent-research-reliability/PROVENANCE.md`, `skills/engineering/pretooluse-bash-guard-prose-false-positive/gotchas.md`, and `skills/engineering/success-test-accepts-any-output/SKILL.md`. The `.pre-commit-config.yaml` residue hooks list several private identifiers by name, but this one was not among them, so the gate never caught it.

  **What changed.** All five occurrences are replaced with the generic descriptor "a private linter project," used identically everywhere so the passages that count it as a distinct evidence occurrence (separate from "a different repository" and "a third project" elsewhere in the same files) stay distinguishable. No date, count, or other technical detail changed. A new residue hook now bans the private repository's name in `.md` files, matching the shape of the existing residue hooks, so this cannot recur silently.

- [#239](https://github.com/MrBinnacle/skills/pull/239) [`172f657`](https://github.com/MrBinnacle/skills/commit/172f6574f4bed410f4cb375895205b49268b0474) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `AGENTS.md`: the plain-writing rule and the append-only `gotchas.md` rule gave opposite orders on an entry that is already written. Append-only wins.

  The plain-writing rule added on 2026-09-06 states that it governs "every prose surface a person reads" and names `gotchas.md` in that list. Five bullets below it, the `gotchas.md` rule states that the log is append-only and that entries are never deleted.

  On a new entry the two rules agree. On an entry already in the log they do not: one says split the sentence, the other says leave it alone. The file carried no precedence, so a pass reworking the published cards would have had to invent one.

  The mechanism behind the ruling: a rewritten log entry is no longer the record of what was observed. That property is the only reason the log is kept. A prose rule cannot buy readability with it.

  The clarification also closes a reporting gap. A rework can add a readable summary beside dense historical entries and then be described as having made the card's prose compliant. It has not. The added text requires the report to say which surfaces were rewritten and which were left as history.

  This is entailed by the append-only rule already in the file rather than a new constraint, and the text says so. No card changes and no rule is weakened.

- [#210](https://github.com/MrBinnacle/skills/pull/210) [`ac4b296`](https://github.com/MrBinnacle/skills/commit/ac4b29634c5eb85169f9c6f4680bd004f14cd47c) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `dispositions/`: a disposition record for the 2026-09-04 review of twelve proposed card updates and additions held in the maintainer's private skills registry.

  The registry supplied candidate architecture. This repository supplied executable truth, and where the two disagreed the repository decided. Four findings shaped the outcome.

  The registry asserted a published card this repository had deleted. Its `skill-necessity-gate` row read `Lifecycle: Published` with a source link into `blob/main/skills/meta/skill-necessity-gate/SKILL.md`, a path removed on 2026-08-31. The proposal to extend that card had no artifact to extend, and re-admitting it would need an observed occurrence its record has never held. The useful half of the proposal is relocated to `AGENTS.md` as a convention.

  The registry also recorded a per-card version number that published cards do not carry: two rows read `Version: 1.4.0`, which is the collection version in `package.json`, not a property of either card. Published card frontmatter holds `name` and `description` and nothing else.

  One changeset against a published card is authorised, and its justification was already in the tree rather than in any annotation. `parallel-review-disposition-schema` carries an `[OBSERVED]` gotcha dated 2026-08-17 in which a reviewer-local identifier collision silently dropped a real finding for four commits. The entry names three mitigations and the card's prescribed schema carries none of them.

  The compatibility question on `subagent-research-reliability` resolved against consuming a shared return envelope, on a structural ground: a dead letter produces no envelope, so a return contract cannot reduce the lost-return failure that card exists to catch.

  The record authorises no rename, no overwrite of a published artifact, no evidence change, no trigger broadening, and no publication. Five candidates are deferred with their blocking measurements stated, and six exclusions are confirmed against repository rules rather than accepted on the filing.

- [#236](https://github.com/MrBinnacle/skills/pull/236) [`6e81b5d`](https://github.com/MrBinnacle/skills/commit/6e81b5d167b03a9b3f470fd0608fd3f398989343) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `self-documenting-code`: a 0.2.0 candidate that says what it does, and two authoring rules so every later card has to.

  The 0.1.0 card opened with a philosophy and never told a reader what running it would do for them. The candidate opens with the job in one sentence, shows one concrete thing the card caught on a real repository, and states in the same breath that this is one session rather than a measured verdict.

  `EVIDENCE.md` marks six of its eight rows ABSENT and names the observation that would fill each. It separates two things the admission policy treats differently: the field report records the card working, which is efficacy, not the unaided failure that criterion 1 requires. Nothing is invented to fill a row.

  `AGENTS.md` gains two rules under the authoring conventions, because the defect was never specific to this card. Open by saying what the card does, then show why it is worth having. Write it plainly, for a tired reader.

  `PROVENANCE.md` gains a dated correction. The canonical-copy check it left open has now been run, and two of its statements were wrong: the maintainer's copy is not unknown, and `validate_package.py` exists. Both wrong statements stay in place so the correction can be audited.

- [#242](https://github.com/MrBinnacle/skills/pull/242) [`a90f59d`](https://github.com/MrBinnacle/skills/commit/a90f59d270d9c1d3b02b3b353264c244e9be642e) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `_quarantine/self-documenting-code`: the thirteen files that never landed are here, and the copy this repository called the frozen 0.1.0 baseline turns out to be a different document.

  `[#216](https://github.com/MrBinnacle/skills/issues/216)` landed this card from the public `theswerd/aicode` repository because the build ran in a container that could not reach the maintainer's machine. `PROVENANCE.md` said so and left the comparison open. `[#233](https://github.com/MrBinnacle/skills/issues/233)` ran the digest half of it and found the two `SKILL.md` files differ. This change runs the rest on the host.

  **Thirteen files landed, not eleven.** `[#233](https://github.com/MrBinnacle/skills/issues/233)` says eleven and lists thirteen in the same body. Its arithmetic subtracted three repository files from fourteen local ones, which assumed the repository files also sat in the local install. Only `SKILL.md` did. The corrected count is posted as a comment on `[#233](https://github.com/MrBinnacle/skills/issues/233)` rather than edited into the body, so the record stays auditable.

  **The two copies are not two versions of one document, and that is the finding.** The public file is an essay: 6,018 bytes, five headed sections, no version in its frontmatter, no links to anything. The local file is a procedure: 6,191 bytes, seven numbered steps, a disclosure map, `metadata.version: "0.1.0"` declared in its own frontmatter, and nine links that all resolve to files beside it. Every file in the local package carries one install timestamp, 2026-08-11 23:25; only the field report is later, because the maintainer wrote it. Nothing was edited after install. So the local install is the canonical 0.1.0 package and the public file is an earlier draft. The ticket's `Revisit if:` asked whether the local copy was modified. It is not. The repository held a fragment of something else.

  This change does not repair that. `SKILL.md` here now holds the 0.2.0 candidate from `6e81b5d`, so the frozen baseline `[#216](https://github.com/MrBinnacle/skills/issues/216)` criterion 5 asked for is absent in both forms: the essay was replaced and the canonical file never arrived. Choosing among the three documents belongs to whoever owns the 0.2.0 candidate.

  **`validate_package.py` exists.** `PROVENANCE.md` recorded that no such script existed in any tree. It sat on the maintainer's host at 3,464 bytes. `[#216](https://github.com/MrBinnacle/skills/issues/216)` task 4 is now done: `gotchas.md` is in its `ALLOWED_TOP_LEVEL` and nothing else in the script changed. It still exits non-zero here, because it validates the upstream nested layout and this repository's card layout is flat. Those errors describe the layout, not the card.

  **The evals, read first-hand.** `evals.json` holds five cases and every one carries `"files": []`, so the registry's no-fixtures claim is correct about code. `trigger-evals.json` holds twenty labelled queries, ten positive and ten negative, naming near neighbours the card should decline. That is a contrasting fixture set that needs no code. `[#216](https://github.com/MrBinnacle/skills/issues/216)`'s evidence ceiling is right about efficacy and wrong about triggering; they are two claims.

  **Nine files were flattened and one was renamed.** `AGENTS.md:44` sets a flat layout and house practice is unanimous: no `_quarantine/` card has a subdirectory, and `evals/` is the only one in use across published cards. The five reference documents, two templates and two scripts moved up a level keeping their names; `evals/` stayed. Twelve of the thirteen files are byte-identical to the source, verified with `cmp`. The field report is the exception: it named the maintainer's private repository on line 3, so that line got the same generic phrase `500ac26` used across five files, and the file was renamed from `FIELD-REPORT-2026-08-17-<private-repo-name>.md` because the old name carried the same repository in the path where a content-only residue grep cannot see it.

  `EVIDENCE.md` is unchanged. All eight of its rows were checked against the field report now that the report is in the tree, and all eight hold, including its catch that the report's own finding totals disagree with each other.

  **The card is not promoted and this change does not argue for it.** It stays in `_quarantine/`. Whether the field report satisfies `ADMISSION.md` criterion 1 belongs to the admission gate; criterion 1 asks for an observed unaided failure, and the report mainly records the card working.

- [#227](https://github.com/MrBinnacle/skills/pull/227) [`26e1b2b`](https://github.com/MrBinnacle/skills/commit/26e1b2bd60aa723198817788fa130d7565d4378d) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Land `self-documenting-code` 0.1.0 into `_quarantine/` as a frozen baseline with provenance and gotchas (issue [#216](https://github.com/MrBinnacle/skills/issues/216)). Not published; no admission claim.

- [#231](https://github.com/MrBinnacle/skills/pull/231) [`c89b44e`](https://github.com/MrBinnacle/skills/commit/c89b44e27ed7a4e1edf855008c2c008c36043a25) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `im-down` and `im-up`: one public entrypoint each, so the close and open sequences cannot be reordered by the caller.

  The close previously took two commands the agent had to sequence: write durable state, then snapshot the packet. Reversed, the packet records a pre-commit `HEAD` and the next open rejects it as stale. `close_session.py` now performs all three stages in one process — write state, commit with the `close_commit` marker, snapshot at the post-commit `HEAD` — and fails if `HEAD` moves between the commit and the snapshot. `open_session.py` is the matching receive action: validate the packet, load the declared `state_file`, and emit one receipt carrying `state_read` evidence. A packet whose state file is missing is rejected rather than accepted without doctrine.

  `snapshot_state.py` remains published and is now named in `im-down/SKILL.md`. It writes the packet scaffold alone, for a project whose close commits a caller-authored message or decides by judgement what enters the commit. That caller owns the ordering assertion `close_session.py` makes internally.

  Band rotation is stated as out of scope on the close card. No surface in this repository enforces it.

- [#228](https://github.com/MrBinnacle/skills/pull/228) [`4c3bee9`](https://github.com/MrBinnacle/skills/commit/4c3bee90af088f7f0358b94da8be1eaff8babbab) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `subagent-research-reliability`: re-verify four platform claims against live Claude Code docs (issue [#213](https://github.com/MrBinnacle/skills/issues/213)). Claims 1–2 repaired — platform delivers a final text result (intermediate outputs invisible); Check 0 rests on observed empty handback, not "all plain text is invisible." Claim 3 holds (tool grants frontmatter-only). Claim 4 remains empirical. Registered kill criterion not fired on the docs half.

- [#229](https://github.com/MrBinnacle/skills/pull/229) [`be6b347`](https://github.com/MrBinnacle/skills/commit/be6b34792324c84f7829051c49e99f52042bf0a9) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `mock-masked-stub-trap`'s evidence record said something two readers took to mean a screening fixture exists. It does not. The sentence now states the absence directly, and a byte count in the same record that had gone stale is re-measured.

  The clause read that the card "carries a shape the screen can measure — a frozen fixture and counterfixture". On a close reading that describes the shape an admissible screen would need, and the next sentence says the evidence store held no admissible screens. But two independent reviewers read it as a claim that the fixture pair exists, searched the harness for it, and found nothing. A public evidence record that two careful readers misread the same way is defective at the sentence level whatever it meant, because its whole function is to say precisely what is and is not established.

  The clause now says the trap has a shape a screen could measure, that no such fixture pair exists yet for this card, and that the refusal is therefore availability rather than applicability — there is nothing to run, not a result the collection declined to source. The `UNMEASURED` verdict and the 2026-08-23 store check are unchanged; neither was at issue and both are accurate. No fixture was built and no screen was run.

  The same record's standing-cost row asserted `Body 4,156 B (measured 2026-08-24)`. The live card is 4,161 B, and nothing in this change touches it, so the figure had been wrong for twelve days while nothing could detect it: it is dated and checkable, and no test compares it to the file it describes. Re-measured to 4,161 B, with the prior figure and the size of the drift stated rather than overwritten. Five bytes changes no argument the row makes; it is recorded because a dated measurement that silently stops being true is the failure this collection exists to refuse, and the size of this one is what makes it cheap to fix rather than a reason to leave it.

  Separately, five unselected front-page drafts from 2026-08-30 are recovered from a branch that sat 23 commits behind `main` and whose own commits had already landed by another route. They are preserved under `docs/design/variants/front-page/`, each carrying a header recording that it is raw material, selects nothing, and settles nothing. They are not a design decision and the front page is not changed. `docs/design/variants` is excluded from the link check, because the drafts are drafts of the root `README.md` and their relative links are correct for that location rather than for the archive; rewriting them would make the check pass by corrupting the artifacts the archive exists to hold.

## v1.4.0 — 2026-08-31

### Minor Changes

- [#202](https://github.com/MrBinnacle/skills/pull/202) [`ef5adf5`](https://github.com/MrBinnacle/skills/commit/ef5adf524f6fa9f3ead8a2cb4fd00886cbb759f9) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Retire `skill-necessity-gate`. The collection removed its own gate card because the gate card
  could not pass its own gate.

  `ADMISSION.md` criterion 1 requires an unaided failure that was observed, not predicted. The
  card's own `EVIDENCE.md` answered `Occasions counted | 0 — no triggering occurrence`, and no
  occurrence appeared across the card's whole life. The defect is not repairable by rewriting: an
  occurrence can only be found. The S295 admission triage recorded the card `RECURRENCE-THIN` on
  2026-08-15 and deferred the call; this change makes it.

  A third retirement route is added to `AGENTS.md` before it is used. **Withdrawn on the policy**
  covers a published card removed because it cannot satisfy the admission policy it is measured
  against, with the card's own evidence record as the proof and no screen required, because the
  failing criterion counts occurrences rather than measuring lift. The route is written narrowly:
  it fires on a criterion the card's own record demonstrably fails, and the changeset must quote
  the failing row.

  Two rules outlive the card and move into `AGENTS.md` in the same commit that removes the
  directory:

  - **The topology rule** (the card's Gate 3) becomes a rule in its own right — decide
    model-invocable against procedure by asking who does the strategic thinking, treat side
    effects as procedure, and surface the standing-cost maths so the human makes the close calls.
    `AGENTS.md` and `closure-mode-at-boundaries`'s evidence record both cited Gate 3 and now cite
    a rule that exists.
  - **No self-authority** — a card's name, its role in this repository, its prior use, and the
    decisions it produced are not evidence for a verdict it reaches. This was unwritten anywhere
    in the repository while the retirement's own argument depended on it.

  `ADMISSION.md` keeps its four questions unchanged and loses only its reference-method pointer.
  The naming table drops the "gate card" term.

  One reduction in assurance is accepted and named rather than slipped in: the policy-to-card
  version lockstep in `scripts/validate_scoreboard.py` is removed with the card it compared
  against. `ADMISSION.md` must still declare exactly one canonical version, which is the stronger
  half of that check.

  Conformance machinery follows the removal. The `admission-version-drift` poison fixture is
  deleted rather than repaired, because its entire purpose was a disagreement between the policy
  file and the gate card's header and there is no longer a second copy of the version to drift
  from. The other three drift fixtures keep their breach and lose their gate-card scaffolding;
  each was re-run and confirmed to still fail on its own named assertion rather than on an exit
  code. The CI malformed-frontmatter poison control is repointed at `router-skill-predicate-gap`
  and gains an existence assertion, so a future removal cannot make it vacuous in silence.

### Patch Changes

- [#185](https://github.com/MrBinnacle/skills/pull/185) [`b0a77a1`](https://github.com/MrBinnacle/skills/commit/b0a77a19ec3315b27abc26a60fb6fcdd62b33759) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `subagent-research-reliability`: add the batched-nudge variant under the dead-letter rule. On 2026-08-26 the single-message contract-restating nudge failed twice on a large deliverable and recovered a second large one only when the nudge named an explicit batch split; small and medium deliverables returned first try. The card now says: size the output contract at dispatch, license a partial return explicitly, batch large returns, and stop after two failed nudges. One published card changed.

- [#180](https://github.com/MrBinnacle/skills/pull/180) [`ee1afbc`](https://github.com/MrBinnacle/skills/commit/ee1afbc3beb6afd5b9851d786487ac04b127057e) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - CI: every `out="$(...)"` capture under `set -e` in `tests.yml` now carries a failure branch (`|| { echo "$out"; exit 1; }`), so a failing check's own diagnostic reaches the job log instead of being discarded at the assignment. Twenty sites fixed ([#172](https://github.com/MrBinnacle/skills/issues/172); [#170](https://github.com/MrBinnacle/skills/issues/170) fixed the twenty-first). A new suite, `scripts/test_captured_exit_handling.py`, parses the workflow and refuses any capture without the branch, and is itself wired into the workflow. No published card changes.

- [#197](https://github.com/MrBinnacle/skills/pull/197) [`d45d59d`](https://github.com/MrBinnacle/skills/commit/d45d59d36e69df7ea58bcc7eb84cc17dc4ee82a9) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The collection consumes the Taste prose style. The six rules are vendored byte-equal from the
  sibling measurement repository and pinned by SHA-256, so a local edit fails rather than forking
  the style silently. A seventh rule renders from the brand kit's banned-marketing word list and
  is bound only to the public surfaces that file declares. Contributors get pre-commit and
  commit-msg hooks; both report at error level, which no row uses yet, so they install the carrier
  without changing what a commit is refused for today.

- [#186](https://github.com/MrBinnacle/skills/pull/186) [`bb94bf5`](https://github.com/MrBinnacle/skills/commit/bb94bf50ed2fc37e195865a5a258fc4708bcf89f) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `scripts/validate_conformance.py`: O5 gains an optional `--harness-root <path>`. Without it, O5 stays `CANNOT-CHECK`, so CI never prints a green line for a check that did not run. With it, O5 reads the receipt each card's controlled row links in its `Receipt:` clause (markdown-link or backtick form) and fails on four conditions: the receipt file is absent; its `subject_identity.skill_id` differs from sha256 of the card's `SKILL.md`; its `verdict` differs from the row's opening verdict word; a newer receipt with the same `skill_id` exists that the row does not link. Eight subprocess-driven cases cover the flag-less path, PASS, both clause shapes and one FAIL per condition. No published card changed.

- [#167](https://github.com/MrBinnacle/skills/pull/167) [`756403a`](https://github.com/MrBinnacle/skills/commit/756403a8036843516bc890308c6720e336e7851e) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Promote `subagent-research-reliability` patch from `_quarantine/` to published tree.

  Adds the dead-letter failure mode (Check 0 — name the return channel) drawn from two
  independent occurrences (2026-08-18 and 2026-08-24). Widens Check 2 from citations to
  checked negatives. Splits examples and notes into EXAMPLES.md to stay within the 7 KB
  SKILL.md ceiling. Description rewritten to 166 chars naming the return-channel branch.
  Occasions counted rises to 5; RECURRENCE-THIN label removed.

- [#198](https://github.com/MrBinnacle/skills/pull/198) [`875ee6d`](https://github.com/MrBinnacle/skills/commit/875ee6d3d71faed0d838eacc4b229c1b1ba31f1d) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Five of the six vendored Taste rows (Brevity-and-order, Dressing, Evidence, Register, Voice) are
  now ERROR level, enforced by a second, ungated Vale pass in CI. Generic-ness stays warning: one
  hit remains in a canonical ADR this pass could not edit. Thirty-two pre-existing findings across
  the collection were fixed as uncontroversial prose corrections; one README line kept its original
  wording because it is a cited `VERBATIM.md` specimen, carved out with an inline Vale exception
  instead.

- [#173](https://github.com/MrBinnacle/skills/pull/173) [`87eadc0`](https://github.com/MrBinnacle/skills/commit/87eadc0367b922799a88d21ca57bcfe0fc3fe26e) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Remove the earn/earned/earning family from prose across the collection, and add `earns` to the banned list so the guard covers the whole family.

- [#199](https://github.com/MrBinnacle/skills/pull/199) [`8b8c6d6`](https://github.com/MrBinnacle/skills/commit/8b8c6d66fe76375ca28fc360dbba463c1d462b8f) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - README `What they address` now lists every published card. The section claimed the cards fall
  into four areas and then named nine of the fifteen on `main`; five of the six it omitted belong
  to its own leading category, so the section understated the collection's largest subject. The
  four areas are replaced by three groups derived from the cards' own `EVIDENCE.md` origin rows —
  reports that do not match what happened (nine cards), reports written for the next reader (five),
  and whether a control should exist (one). The section states no numeral, so it cannot fall behind
  a count. `Card map`, the evidence census, and every scoreboard value are untouched. No published
  card changed, so nothing reaches installed users. Closes [#168](https://github.com/MrBinnacle/skills/issues/168).

- [#189](https://github.com/MrBinnacle/skills/pull/189) [`fa786cf`](https://github.com/MrBinnacle/skills/commit/fa786cf0236356a2b6664a64d546647ce5a8dad5) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `AGENTS.md`: the rotation pass gains the receipt path as steps inside the existing ritual. Two triggers (on arrival of a receipt for a published card; at the rotation pass, sweeping `docs/sers/receipts/` at a declared harness commit). One Inputs row declaring the harness release the collection judges against. A currency gate with typed fail-closed reasons (`no_skill_id`, `card_hash_mismatch`, `no_harness_version`, `harness_mismatch`, `oracle_stale`, `model_drift`, `no_trigger_row`, `attestation_missing`, `attestation_expired`, `trigger_fired`, `arm_coverage`); a not-current receipt disposes nothing and the row reads `CANT_TELL_YET (stale receipt: <reason>)`. A record step fixing the controlled-row shape with a commit-pinned `Receipt:` clause. A dispose step routing `CUT` through Retirement's first route, renamed from "Screen null" to "Harness cut". `RETIRED.md` evidence cells link the receipt at the harness commit. The O5 `--harness-root` run is a named step, and the Done-when bar requires every receipt-matched published card to carry its verdict or a typed not-current reason. No published card changed.

- [#190](https://github.com/MrBinnacle/skills/pull/190) [`f42d167`](https://github.com/MrBinnacle/skills/commit/f42d16775cd398c1453023163a07e3ef155633ab) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `git-pull-rebase-trap` Screen result rewritten to the receipt-row shape (commit-pinned Receipt clause, dated 2026-07-20, typed reason `wrong_instrument (trap-discipline); not current: no_skill_id`). `RETIRED.md` screened-out cell for `append-only-evidence-design` amended to cite its receipt as `CANT_TELL_YET` / `wrong_instrument (calibration)` rather than ceiling. Worked examples of the row shape from [#183](https://github.com/MrBinnacle/skills/issues/183); O5 with `--harness-root` reports the expected not-current FAIL.

- [#203](https://github.com/MrBinnacle/skills/pull/203) [`5eaecb6`](https://github.com/MrBinnacle/skills/commit/5eaecb68c8d58bedd7fa1888822036397e51454a) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `im-up` and `im-down`: a passing receiver check no longer buries the verdict under its own stdout.

  `rerun_checks` captured 2000 characters of stdout and 2000 of stderr for every receiver check, whether it passed or failed. A caller running twenty checks received a receipt carrying up to eighty kilobytes of `ok ...` lines, and had to filter the receipt to find out whether the receipt was accepted. A receiver check signals through its exit code: on a pass its stdout is decoration, and on a fail it is the whole diagnostic.

  A passing check now records `"output": "omitted: check passed, exit code is the verdict"`. A failing check keeps both streams, truncated as before.

  The omission is recorded rather than silent. An absent `stdout` field would read as "this check printed nothing", which is a different claim from "this check passed and its output was dropped", and only the second is true.

  Both published copies of `validate_packet.py` remain byte-identical to each other. The change was exercised end to end on 2026-08-31 across twenty configured checks, with the failing check's diagnostic preserved in full.

- [#179](https://github.com/MrBinnacle/skills/pull/179) [`4b6bd99`](https://github.com/MrBinnacle/skills/commit/4b6bd9971a9d11a8ed58716508954364527fcc9b) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Record the [#133](https://github.com/MrBinnacle/skills/issues/133) ruling on `downstream-instruction-framing`: the two guard-caught 2026-08-04/05 candidates are known negatives under the operationalization a cross-family panel upheld (the count row records forbidden framing in a persisted artifact a later reader could consume). RECURRENCE-THIN stands; the im-up candidates and the pre-origin-corroboration fork remain open.

- [#165](https://github.com/MrBinnacle/skills/pull/165) [`3c09013`](https://github.com/MrBinnacle/skills/commit/3c090139abaefb6b1b81e04b2d279b5e3de68af7) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - AGENTS.md gains "An issue you did not create": the routing for externally filed issues.
  Triage and reproduce before building; a confirmed report about a published card is counted
  as an occurrence before any fix lands; only a verified leaf ticket gets `ready-for-agent`;
  pipeline tickets are never re-triaged. Written now, before the first outside issue arrives,
  so the first one is routed instead of improvised.

- [#166](https://github.com/MrBinnacle/skills/pull/166) [`4af6db2`](https://github.com/MrBinnacle/skills/commit/4af6db277fa3e15f4ad00aa101f16ab9ce06ff9d) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The skill-invocation phrase in AGENTS.md widens past skill-to-skill. "Call the Skill tool with
  `skill-name`." now covers every place an agent reads an instruction to reach for a skill —
  inside a card, in a slash command, in an AGENTS.md line, in a subagent dispatch — because none
  of the last three sit inside a card and all three had the same inference problem. The same line
  records that composing skills this way is endorsed: a card needing a discipline another card
  already carries delegates to it rather than restating it, which keeps one meaning in one place
  and keeps both cards inside the size bounds stated two lines above.

  `applied-layer-answer-hides-the-governing-result` enters `_quarantine`. It was written to disk
  in a prior session and never committed, so it sat in the working tree while absent from the
  repository — and because the spec gate reads tracked files, the gate had never checked it. The
  gate now covers 32 cards where it covered 31. Admitting it required meeting the size bounds:
  `SKILL.md` was 9,183 B against a ~7 KB ceiling, so the worked example moved to a sibling file
  reached by a pointer, leaving 6,369 B. Reading the conventions at source turned up three further
  fixes — the description was 802 characters against a stated bound of 200 that 14 of 15 published
  cards already meet, a trailing "See also" section violated the inline-at-moment-of-need rule, and
  a References section explained why there were no references, which changes no reader's behaviour.

- [#196](https://github.com/MrBinnacle/skills/pull/196) [`642152e`](https://github.com/MrBinnacle/skills/commit/642152e75d60e18c16f71bf5f2099afee0da3b1d) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Add an SVG source for the social preview card, built to the S371 direction brief: three blocks (lockup, owner-typed statement, install route), declared structural neutrals only, live text nodes so `validate_brand_kit.py` scans it. Correct `tokens.json`'s two stale `#2da44e` assertions to the measured `#3fb950` (3,420 exact fills counted twice, independently). The PNG export and GitHub upload remain the owner's step.

- [`c3c954e`](https://github.com/MrBinnacle/skills/commit/c3c954e5719380f0a63d7a375ea9af9df23dc855) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Track four quarantine candidates that were sitting untracked and blocking the release gate at G9.

  `_quarantine/` is a tracked, unshipped candidate area — sixteen candidates already sit there committed. These four were extracted and left untracked, so `git status --porcelain` reported them as a dirty tree and `release_gate.py --release` returned `BLOCKED` on G9. Tracking them is what that directory is for; it ships nothing and admits nothing.

  - `agent-definition-snapshot-at-session-start`
  - `container-green-host-red-detached-child-holds-tempdir`
  - `private-steering-head-over-public-repos`
  - `squash-merge-absorbs-unpushed-base-commits`

  **None of the four is admitted, and none is promoted by this change.** `ADMISSION.md` criterion 2 requires that the failure recur independently, with occasions counted rather than predicted. Measured against the cards as written: three cite a single dated incident each, and the fourth cites three dated observations of _different_ failure modes rather than a recurrence of one. The default answer in `ADMISSION.md` is "not admitted", and it stands for all four.

  One residue fix rides along, required by the pre-commit gate: `container-green-host-red-detached-child-holds-tempdir` named a private repository and a bare cross-repository `#N` issue reference on its evidence line. Both are replaced with a generic descriptor. The bare cross-repository reference is the exact defect that `private-steering-head-over-public-repos` — one of the other three cards in this changeset — exists to describe.

  Promotion for any of these remains open and needs what promotion has always needed: a counted second occurrence, an `EVIDENCE.md` with its three contractual rows, and the gauntlet run in order.

- [#192](https://github.com/MrBinnacle/skills/pull/192) [`c0b29c1`](https://github.com/MrBinnacle/skills/commit/c0b29c1490133fd0c885ff747d5b0acfdbf8703a) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Repository automation: an issue that opens with no label now receives `needs-triage` from a workflow on `issues: opened`. An unlabeled issue is invisible to every selector that keys on a triage role, and the only guard for that ran on one host. The workflow adds the one label and touches nothing else; no published card changed.

- [#193](https://github.com/MrBinnacle/skills/pull/193) [`59ea32f`](https://github.com/MrBinnacle/skills/commit/59ea32f0e8319042a2da57916c08795ac22a407b) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `validate_voice_provenance`: extend the voice-provenance check to scan surfaces for first-person sentences that must be recorded in VERBATIM.md. The scanned surfaces are a data-driven list, so adding a further surface is a data edit. The GitHub description line is recorded in VERBATIM.md under its own dated section. Five front-page variants under `docs/design/variants/front-page/` pass the extended validator when placed as README.md.

## v1.3.0 — 2026-08-25

### Minor Changes

- [#19](https://github.com/MrBinnacle/skills/pull/19) [`9297702`](https://github.com/MrBinnacle/skills/commit/92977022e42e3e1db1c615e9ee6da4721aca1dec) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Move the published operating-rules template off the repo root, and put a real project delta
  there instead.

  A file named `CLAUDE.md` is loaded automatically as the operating rules of the directory it
  sits in. The file at this repo's root was the template published for adopters to copy — which
  describes no repo and was never meant to govern this one. So every agent that opened this clone
  loaded 384 lines of the wrong thing as its project instructions, with a paragraph of prose as
  the only correction. `AGENTS.md` had already diagnosed this in words ("not a description of how
  this repo operates"), but the placement that framing was built on never followed. This is a
  layer-placement error of exactly the kind the collection exists to catch, shipped at the root of
  the collection.

  - The template moves to `templates/BASE-OPERATING-RULES.md`. It is unchanged as doctrine; its
    header now explains why it is not filed as a `CLAUDE.md`, and it becomes one when you copy it
    to `~/.claude/CLAUDE.md`.
  - The root `CLAUDE.md` is now this repo's genuine project delta — what actually governs work in
    this clone. It is thin on purpose and points at `AGENTS.md` for the working conventions rather
    than restating them.
  - That delta also serves as the worked example the template refers to. The template previously
    offered an empty stub and a parenthetical list of what might go in one; a real delta is a
    better answer than a placeholder, and cannot drift out of date without someone noticing,
    because it is the file the repo runs on.
  - Its **Question routing** section is the part most worth copying: every question has a
    respondent, the human is the last rung rather than the first, and a fork that evidence can
    settle is not a fork.

  An earlier change ([#7](https://github.com/MrBinnacle/skills/issues/7)) moved the template _to_ the root on the grounds that it was "the repo's
  real `CLAUDE.md`", and removed `templates/` because a duplicate copy-target would reintroduce
  drift. The first premise is what `AGENTS.md` later corrected. The second concern does not apply
  here: there is still exactly one copy of the template, and the root file is now different
  content doing a different job.

  `README.md`, `AGENTS.md`, and the `.pre-commit-config.yaml` comment are updated to match, and
  `AGENTS.md` picks up the constraint as a convention so the template cannot quietly drift back
  onto a loaded path.

- [#141](https://github.com/MrBinnacle/skills/pull/141) [`7d1a4aa`](https://github.com/MrBinnacle/skills/commit/7d1a4aacdc7fab947e8b2f56a2df3bf9dfd92381) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The 200-character description bar is now a check, because three cards shipped over it the day it was left to a step.

  `AGENTS.md` step 2a has required a published description of 200 characters or fewer since the collection began, and that step was the only thing enforcing it — the file said so in its own words: _the edit is the enforcement_. On 2026-08-24 six candidates were promoted and **three shipped over the bar, at 210, 226 and 235 characters**, because the promotion pass never ran the authoring skill whose job that is.

  **This is the collection's own layer-placement rule failing on the collection.** A discipline that must fire cannot live only in a step a human or a model has to remember. The fix is not a better-worded step; it is a gate.

  `validate_card_files.py` now refuses a published card whose description is absent or over the bar, and its `PASS` line says so. **Verified against the real tree at the commit where those three shipped: the check names all three cards and states each measured length.** That is a historical defect caught, not a fixture.

  The three descriptions are rewritten to 192, 182 and 195 characters. Each keeps every distinct trigger branch it had; what came out was restatement, not coverage.

  **Why 200 rather than the specification's 1024.** An installed card's `description` is loaded at startup whether or not the card ever fires, so its length is paid for by every session in every project that installs the collection. The specification bounds what a reader can parse. This bounds what a user pays. All three breaches were comfortably inside 1024, which is exactly why the spec gate adopted in the previous change did not catch them — the two checks answer different questions and both are needed.

  **Surrounding quotes do not count against the budget.** Quoting is a YAML requirement — two published cards need it because their descriptions contain a colon — and a syntax obligation must not cost a card two characters of what it can say.

  **The fixtures were not modelling the artifact they grade.** Every fixture card in the suite wrote a `SKILL.md` of `# name` with no frontmatter at all, so none of them resembled a published card and all eleven broke the moment a frontmatter check existed. They now carry real frontmatter. A fixture that cannot represent the failure being introduced is a fixture that was only ever testing the checks it already had.

  Four cases pin the new bar: over is red and the report states the measured length; exactly 200 is green, because a check that cannot go green either way is as useless as one that cannot go red; quotes are not counted; an absent description is refused.

  **What is still not checked, stated plainly so it is not mistaken for solved.** Nothing reads a description as a _router_. A well-formed 200-character description that names none of the words a user actually types passes every gate in this repository cleanly. Length is now deterministic; wording is not, and wording is what decides whether a model-invocable card is ever reached.

  _Revisit if:_ the startup cost of a description changes — the bar is derived from what a user pays per session, not from a style preference.

- [#138](https://github.com/MrBinnacle/skills/pull/138) [`07be44e`](https://github.com/MrBinnacle/skills/commit/07be44eab36c1b5b2386c2737cb86c20b461e731) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The collection ships a distribution artifact, and CI refuses any state where it disagrees with the tree.

  Until now there was no `.claude-plugin/marketplace.json`. The only documented route in was a third-party installer named once in this file's own preamble, so the native plugin mechanism — the one a Claude Code user reaches for — did not know this collection exists. A collection nobody can install is not shipped, whatever its receipts say.

  **What ships.** `.claude-plugin/marketplace.json` declares three plugins, one per bucket: `mrbinnacle-engineering`, `mrbinnacle-orchestration`, `mrbinnacle-meta`. Together their `skills` arrays name every published card exactly once.

  **Grouping is one plugin per bucket, and that is a decision.** Any other grouping requires a hand-maintained card-to-plugin mapping, which is a second census to keep in sync with the tree — and this repository has just finished removing three separate layers that each asserted a census of the same tree. Per-bucket makes the conformance check a pure derivation with no judgement in it.

  **The front page carries an install path.** A one-line install pointer sits in the masthead and a full `## Install` section covers both routes, states where each one writes, and states no count of anything. It also says plainly that an installed card's `description` is loaded at startup whether the card fires or not, so a reader can decide to take one bucket rather than three.

  **The guard is `O7`, inside the existing obligation tuple rather than an eighth validator.** The repository already runs seven validators and seven suites, and the number of gates is itself a documented burden. `O7` asserts that the manifest and the published tree name the same cards, and it checks **both directions**:

  - a path the manifest names with no card at it, and
  - a published card that no plugin names.

  One direction would not be enough, and the receipt for that is in this repository. The sibling occasions check ran forward-only — a count could not rise without a record — and an **undercount stayed green until August 2026**, because nothing asked the reverse question. A manifest check that validates only the paths it names has exactly that hole: drop a card from the manifest and every remaining path still resolves.

  A third breach class was found by attacking the check after it was written, and it is the one that matters most. **A `_quarantine/` candidate has a real `SKILL.md`**, so a manifest naming one is neither dangling nor missing a published card — the two-direction check reported `PASS` while the manifest shipped an unadmitted card to everyone who installs. That was demonstrated green on the live tree before the category existed, and it is now `FAIL`: a named path that resolves but sits outside `skills/` is its own reported breach. The same demonstration is red now, and the failure names the candidate.

  An absent or unparseable manifest is `FAIL`, not `CANNOT-CHECK`. The file is this repository's own artifact, so its absence is a breach rather than an unanswerable question. `CANNOT-CHECK` stays reserved for what this repository genuinely cannot see from inside itself, which is `O5` and nothing else.

  **Both directions are mutation-verified, and the verification read which assertion failed by name.** Disabling the forward direction failed `O7 is FAIL when the manifest names a path with no card at it`; disabling the reverse direction failed `O7 is FAIL when a published card is named by no plugin`. Each mutation was confirmed to parse before it was scored, so neither was a stillborn mutant killed by the compiler rather than by the control. Seven fixture classes cover the space: clean, missing card, unexposed card, absent manifest, malformed JSON, one card named twice, and a quarantine candidate exposed.

  One suite assertion was caught being vacuous during that work and fixed: it searched the whole report for a card name, and the card name appears in the report as its own row heading regardless. Both name-checking assertions now read the `O7` line specifically. That is this collection's own `success-test-accepts-any-output` card, applied to the change that adds a control.

  **The conformance edition is now `conformance v2`.** Adding a standing obligation is a material change to the obligations, and that section's own bump rule says a material change bumps the version. Editorial changes do not.

  **One acceptance criterion is met in substance rather than to the letter, and it is flagged rather than quietly satisfied.** The ticket asked for the install section in the first screen. An existing guard, `test_readme_admission_lead.py`, pins Admission method, Card map and Card evidence as the first three `H2` sections — the front page leads with the rule that governs membership, not with promotion. Rather than weaken an owner-set guard to satisfy a new ticket, the install _pointer_ sits in the masthead above every `H2`, and the full section follows the pinned three. Both constraints hold. If the intent was that the full section must lead, that is a change to the admission-lead guard and belongs in its own decision.

  _Revisit if:_ a bucket is added or renamed, at which point the manifest gains a plugin and `O7` reds until it does.

- [#134](https://github.com/MrBinnacle/skills/pull/134) [`f539b47`](https://github.com/MrBinnacle/skills/commit/f539b4747ccd55eefd6e1b7a7746ca93efe50f1b) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Promote six cards out of `_quarantine/` into the collection, and stop the page counting itself.

  These are the first promotions the collection has made. Twenty-two candidates had accumulated
  in `_quarantine/` since the mechanism was staged on 2026-08-19 and none had ever moved; every
  previously published card entered before quarantine existed. The gap was not a shortage of
  evidence. It was that the maintenance pass which was supposed to move them described itself as
  a hygiene sweep, ended its output contract at "branch to PR", and kept no field capable of
  recording a promotion — so ten logged passes moved zero cards while executing their own
  procedure faithfully.

  Promoted, each by `git mv` so the card keeps its history:

  - `engineering/pretooluse-bash-guard-prose-false-positive` — a `PreToolUse` Bash guard reads
    the whole command string, so it blocks the commit message, heredoc or document that only
    mentions what it forbids. Four counted occasions across three projects and four guards.
  - `engineering/success-test-accepts-any-output` — a check that accepts any non-empty output
    passes when the operation failed, because failure output is non-empty too. Two counted
    occasions, the second in the mirror direction: a probe reporting NOT-FOUND for a whole batch
    because the tool never ran.
  - `engineering/halt-as-deliverable` — when a pre-registration or pre-flight gate refuses to
    produce the thing you came for, the refusal is often worth more than the thing. Three counted
    occasions across two projects.
  - `engineering/mock-masked-stub-trap` — an implementation reports all gates green while a
    load-bearing branch is stubbed in production, because the test patches the helper that is the
    stub. One counted occasion; carries `RECURRENCE-THIN`.
  - `engineering/click-clirunner-env-none-deletes` — Click's `CliRunner.invoke(env=...)`
    overrides only the keys the dict names, so a key omitted is not deleted. One counted
    occasion; carries `RECURRENCE-THIN`.
  - `meta/router-skill-predicate-gap` — a router rule can be live, healthy and match nothing
    anyone types. Two counted occasions.

  Each card gained the published contract it lacked: an `EVIDENCE.md` stating all three enforced
  rows, an `evals/` corpus, normalized frontmatter, and a description rewritten to the
  200-character router bar that every published card already met and no candidate did.

  Three counts are deliberately lower than the dated records would support. Two tracks in one
  session, and a retry loop and a test harness in one session, are each counted as one occasion,
  because ADMISSION.md criterion 2 refuses a count inflated by fan-out from a single run. One
  card's second dated event is link rot in its own citations rather than another instance of its
  trap, and is not counted at all.

  `click-clirunner-env-none-deletes` had its load-bearing library claim re-checked against the
  current published Click source. The signature still types the parameter
  `Mapping[str, str | None] | None`, which is the evidence that `None` is a delete rather than an
  omission. The claim survived; the version pin was dropped, because a version number rots on the
  library's schedule and the signature does not.

  **The page no longer counts itself.** `README.md` stated the collection's size in four places
  and its origin tiering in two, and `scripts/validate_scoreboard.py` _required_ those two tier
  statements to exist — so every admission and every retirement turned the build red until
  someone re-derived the arithmetic by hand, in prose no reader had asked for. The same pin sat
  inside `scripts/test_validate_card_files.py` as the literal `9 published card(s)`, and as a
  hard-coded six-and-three split of which cards carry `RECURRENCE-THIN`. All of it is gone. The
  guarantee that remains is the one worth keeping: any tally the page states must agree with the
  records, and zero tallies is now the expected case. The test suite asserts the label rule as an
  invariant read from each card's own row instead of a roster, and both directions of that
  assertion were verified to fail by name under a deliberate mutation.

  This is the same reasoning that retired the banner's counts on 2026-08-23. A surface that must
  track repository state is a maintenance tax. The receipts live in the cards.

- [#160](https://github.com/MrBinnacle/skills/pull/160) [`d5044da`](https://github.com/MrBinnacle/skills/commit/d5044da24431a45481ef20a4a83b339ec70a0353) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The release gate re-asserts the obligations that already hold on every pull request at the moment a version becomes permanent -- the `--release` run of `scripts/release_gate.py` ([#152](https://github.com/MrBinnacle/skills/issues/152)).

  Three checks join G1-G4 as release-time siblings, each because a one-directional or absent version of it has already failed here:

  - **G5 - the manifest and the published tree name the same cards, both directions.** O7 was forward-only once and an undercount stayed green until August 2026, because nothing asked the reverse question. A manifest check that validates only the paths it names has the same hole: drop a card from the manifest and every named path still resolves. Delegated to `validate_conformance.check_plugin_manifest` rather than restated.
  - **G6 - the external specification validator is clean over the published tree.** `skills-ref` is the only conformance instrument here the maintainer did not author, which is exactly why it caught two PUBLISHED cards carrying invalid YAML frontmatter that every repository-local gate passed. Re-run as a subprocess at release, so a direct push that bypasses the per-PR spec-conformance job still meets the spec before the version becomes permanent.
  - **G7 - every workflow `uses:` action is pinned to a full 40-hex commit SHA.** [#147](https://github.com/MrBinnacle/skills/issues/147) pinned every action; G7 keeps it from rotting back. A floating tag is not a pin (CVE-2025-30066 repointed every `tj-actions/changed-files` tag from v1 to v45 inside 24 hours), so any `uses:` whose ref is not a 40-hex SHA is a listed failure naming the file, the line, and the mutable ref.

  Each ships its own poison control under the release-gate job in CI, asserting its own distinguishing message and a single-reason refusal. The release-gate job now sets up node (pinned) so the G6 control can run `npx`; that line is itself a `uses:` G7 re-asserts is pinned. G5's only skip is O7's own vacuum ("checked nothing") — the seeded-fixture state — so a missing `skills/` directory whose manifest still names cards is refused rather than skipped. G6 skips a non-git tree and when nothing is published; G7 skips when there is no workflow directory.

- [#158](https://github.com/MrBinnacle/skills/pull/158) [`ae2bfcb`](https://github.com/MrBinnacle/skills/commit/ae2bfcb8bd163d1f7b6bcdd6501a3d6cf9d00ca6) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The release gate answers whether the repository is fit to release, not only whether one surface is fresh.

  Three checks join the manifest-version lockstep check ([#149](https://github.com/MrBinnacle/skills/issues/149)) as siblings in `scripts/release_gate.py`, each behind a refusal this repository or its sibling actually earned:

  - **G2 - the plan assembles.** Every pending `.changeset/*.md` must name a package the workspace contains, and unreadable frontmatter is refused the same way `changeset version` would refuse it. This is the gate's own unscoped `changeset status`: the scoped `--since=origin/main` form examined an empty set whenever it ran on `main`, which is how a misnamed package kept CI green from 2026-08-24 while blocking every release ([#144](https://github.com/MrBinnacle/skills/issues/144) fixed CI; G2 gives the gate its own verdict).
  - **G3 - nothing left unconsumed at release time**, in the new `--release` mode. Between releases, pending changesets are the process working; at the merge of the version bump they are fatal, because a file left behind means some change silently misses the release it was filed against.
  - **G4 - a dated changelog section for the released version.** The version `package.json` declares must appear under a `CHANGELOG.md` heading that carries a date; a sibling repository tagged a release whose section had never been rolled.

  Failures are listed together, not first-fail: one tree failing all three shows all three in one run. Each check ships a poison control in CI that plants exactly its own fault and requires the message naming it. The argument-less command keeps answering "are the surfaces healthy today", so it still passes while changesets legitimately accumulate between releases.

- [#161](https://github.com/MrBinnacle/skills/pull/161) [`b9817fe`](https://github.com/MrBinnacle/skills/commit/b9817fe0206f2f642e86b924498276d786d1f4fc) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The release gate gains mode-awareness and drops `continue-on-error`, which is the in-repo half of making it a required status check. Release-only checks are false on every ordinary pull request that adds a changeset, which is most of them, so a gate required on all pull requests without mode-awareness would block the process it is meant to protect.

  The gate now distinguishes a release ref from an ordinary one by whether the `package.json` version changed relative to its merge-base with the default branch, and runs the release-only subset solely in release mode. The `--release` flag remains the override a fixture or an explicit run uses; auto-detection is what lets one gate serve both an ordinary PR (which adds a changeset) and a release PR (which bumps the version).

  Two checks join the release-time subset, each blocking rather than reporting because release immutability is enabled on this repository and a spent tag name can never be reused:

  - **G8 - the tag this release would cut is Semantic Versioning normal form.** The tag name is `v` + the `package.json` version, so a version that is not `X.Y.Z` produces a malformed tag. A botched release spends a version number permanently, so the gate refuses a non-normal version BEFORE the tag is cut. ADR 0002 takes the normal form from `v1.2.0` onward.
  - **G9 - the working tree is clean.** A release that ships while the worktree carries uncommitted changes delivers something other than what the version bump commit recorded. Skips a tree with no HEAD commit (a fixture with only `git init`), which keeps the seeded-tree cases single-reason.

  The release-gate job drops `continue-on-error` so a refusal fails the check rather than reporting and continuing, fetches full history and the base branch so the detector can compare against `origin/main`, and ships a poison control that proves an ordinary ref and a release ref receive different check sets by asserting the unconsumed-changesets check runs in one and not the other. Adding the job's status context (`Release gate (fit to release)`) to the `protect-main` ruleset is the remaining half of criterion 7 and is an operator ruleset edit, not a workflow-file edit.

- [#157](https://github.com/MrBinnacle/skills/pull/157) [`334d602`](https://github.com/MrBinnacle/skills/commit/334d6027ec1420cfb126f1198a8decf7dd17a0a3) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The repository can refuse a release for one stated reason, end to end.

  ADR 0002 made the merge of a version-bump pull request the delivery event, and obliged `.claude-plugin/marketplace.json` to carry a `version` on each plugin entry — generated from `package.json`, never typed twice. This ships that mechanism as the tracer bullet ([#149](https://github.com/MrBinnacle/skills/issues/149)):

  - **`scripts/release_gate.py`** — check G1 refuses manifest/package version drift in both directions: an entry declaring a different value than `package.json`, and an entry declaring nothing at all (the state every plugin shipped in before this change — no wrong value anywhere, and still no version). Every failure is listed in one run, and an input the gate cannot read, parse, or trust for shape is a listed failure rather than a skip. `--write` stamps every entry from `package.json`; generation and verification share one read path in the same module so they cannot disagree about what the correct value is.
  - **The manifest** — all three plugin entries now declare `"version": "1.2.0"`, written by running the script's `--write` over the tree. The Claude Code platform resolves a plugin's version from the marketplace entry once present, instead of falling through to the commit SHA.
  - **CI** — `tests.yml` gains a non-blocking `release-gate` job on every pull request: the contract suite, then the gate itself with no arguments (the same command a local run runs), then a poison control that plants one drifted entry into a tree built under `$RUNNER_TEMP` and requires the refusal to name `version drift`, the drifted plugin, and a single stale surface.
  - **`scripts/test_release_gate.py`** — nineteen contract cases driving the shipped script as a subprocess against seeded trees, the live tree, and the workflow wiring itself; every refusal case asserts its own message, not merely a non-zero exit.

  The job stays advisory on purpose for now: ADR 0002 owes a blocking pre-publication gate with the release pipeline, and until that pipeline exists a red verdict here has nothing to stop. When it lands, this job's command becomes its first requirement.

- [#140](https://github.com/MrBinnacle/skills/pull/140) [`46a702d`](https://github.com/MrBinnacle/skills/commit/46a702d344367ee35e8b592b5f96ac18039acf94) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - CI adopts the specification's own validator, and it rejected two published cards on its first run.

  Every conformance instrument in this repository was written by its maintainer, which means every one of them can be wrong in the same direction as the cards it grades. `skills-ref` is the Agent Skills specification's reference implementation. Adopting it is the only check here whose author has no stake in this collection passing.

  **It earned its place immediately, and it refuted the premise it was adopted under.** The ticket recorded that all published cards and all quarantine candidates pass it unchanged, so the adoption would "lock conformance in rather than creating work". Re-measured on 2026-08-24: **17 of 31 cards were rejected.** Two of those are real defects that shipped.

  `click-clirunner-env-none-deletes` and `router-skill-predicate-gap` each carried an unquoted YAML description scalar containing a `: ` or a `{`. Claude Code's own parser tolerates both and the cards work in the product; **a specification-conformant reader cannot load either.** No gate in this repository saw it, because no gate here reads frontmatter at all. Both descriptions are now quoted, with the string values unchanged — 187 and 200 characters, still inside the published 200-character bar.

  **The remaining rejections are declared divergences, named and scoped rather than ignored.** A blanket tolerance would make the gate decorative, so each allowance is a pattern, a tree, and a stated reason, and anything not on the list fails:

  - On the published tree, exactly one allowance: `disable-model-invocation` is not in the specification's frontmatter vocabulary and is a real Claude Code key with load-bearing behaviour — it is what stops a procedure card auto-firing. Dropping it would change how four published cards behave in the product to satisfy a document.
  - On the candidate tree, the allowances promotion already closes: bare `author` / `date` / `version` keys, which `AGENTS.md` step 2a strips, and a description over the specification's 1024-character limit, which step 2a rewrites to 200 — a stricter bar than the specification's.

  **The asymmetry is the decision.** `skills/` is what ships and is held to the specification. `_quarantine/` is a queue whose entry conditions `AGENTS.md` already states. Measured the same day, 11 of 16 candidates fail on those three classes alone, so enforcing the published bar over the queue would have reddened the build on the day it was adopted and stopped the harvest rather than improved it. A candidate failing for **any other** reason — malformed YAML, a missing `name` — still fails, which is the property that keeps a non-conforming card out of the promotion queue.

  Tolerated divergences are printed on every run. A silent allowance is a silent gate.

  **Changeset headers are checked, because one got through.** A changeset naming the package `@mrbinnacle/skills` instead of `mrbinnacle-skills` passed all seven validators and all four CI checks and failed only at `changeset version` — after the merge. `changeset status --since=origin/main` now runs in the pull-request job.

  **Both new gates ship with a poison control, and the second control was caught being vacuous before it landed.** The frontmatter control plants the exact class that rejected two live cards, into a clone under `RUNNER_TEMP`, and requires the gate to catch it _and_ to fail naming `Invalid YAML in frontmatter`. The changeset control was first written to assert only a non-zero exit — and it reddened identically with and without the poison file, because an unrelated "no changesets found" error produces the same exit code. It now asserts the message that distinguishes the two, on a tree that otherwise passes. That is this collection's own `success-test-accepts-any-output` card and the `mutation-killed-by-the-wrong-mechanism` trap, both firing on the same six lines.

  `actions/setup-node` is pinned to a full commit SHA with the version in a trailing comment. CVE-2025-30066 repointed every `tj-actions/changed-files` tag from v1 to v45 inside a 24-hour window; a floating tag is not a pin.

  **The gate count is now eight, and that is a cost this repository counts.** It is an eighth validator rather than an inline shell step for one reason: a gate that does not answer the roster grep is invisible, which is the defect corrected in the pass immediately before this one. `AGENTS.md` records the roster, the four deliberate specification divergences, and the `GITHUB_TOKEN` the release step has always needed and never stated.

  _Revisit if:_ `skills-ref` adds `disable-model-invocation` to its vocabulary, at which point the published allowance is dead and should be deleted rather than left standing.

- [#43](https://github.com/MrBinnacle/skills/pull/43) [`5c412b0`](https://github.com/MrBinnacle/skills/commit/5c412b07d1b4e4c95fe38a6fa421abcfa300760c) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Publish a versioned admission policy at the repo root, and demote the gate card to reference method.

  Outside contributors were told to "pass the gate" and sent to a skill card that both stated and was the rule — with no edition anyone could cite later. This change separates them:

  - `ADMISSION.md` at the root is the binding rule: the four-question admission test, declared as `admission-policy v1`, with a bump-on-material-change rule. The four questions distill the gate card's first three gates only; topology, statefulness, and shape stay authoring guidance on the card.
  - The gate card's `SKILL.md` opens with a normative-status header: the policy lives in `ADMISSION.md`; the card is the reference method for answering it. Existing citations still resolve; the demotion is visible in the file readers open.
  - A naming convention in the policy file settles the overloaded phrase "the gate" — **admission policy** (this file), **gate card** / `skill-necessity-gate` (the procedure), **screen** (the empirical with/without measurement behind the turned-away rows in `RETIRED.md`).

### Patch Changes

- [#130](https://github.com/MrBinnacle/skills/pull/130) [`f01f692`](https://github.com/MrBinnacle/skills/commit/f01f692bf90dba5423e8241215319a964c1dd44e) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Make the brand token file enforceable, and close the two colour gaps it recorded against itself.

  `assets/tokens.json` described the brand and nothing read it. It said so in its own `known_gaps` block, and that block stayed an accurate description of the repository for twelve days: the kit declared structural neutrals for dark surfaces only, both banners carried the sibling instrument's confirmed-success green, and no source file or workflow opened the token file at all.

  **The colour gaps are closed first, because the token check could not land green while they were open.** `assets/banner-dark.svg` drew its receipt seal in `#3fb950` and `assets/banner-light.svg` in `#2da44e` — `harness.prompt`, the measurement instrument's colour, which dressed the inventory as a measurement. Both now draw it in a declared structural neutral. No accent was substituted: replacing a borrowed hex with a newly minted one would close the gap by inventing a token. `color.structural_light` declares the light counterpart of the dark primitive set, so the light banner's `#1f2328` and `#57606a` are declared rather than undeclared-but-shipping.

  **`scripts/validate_brand_kit.py` then runs three checks over the token file**, wired into `tests.yml` on both operating-system cells with a poison control per assertion:

  1. **Banned copy.** Any surface named in `copy.words_to_avoid_surfaces` containing a word from `copy.words_to_avoid` is refused, naming the word and the file. Both lists are data: adding a word is a one-line edit to the token file.
  2. **Hash pairs.** Files that must change together record the sha256 of both halves; either drifting from its recorded hash is refused. No pair is recorded yet — the social preview has no checked-in SVG source, and `asset_pairs.pairs_pending` states why. The checker refuses a token file that records neither a pair nor a reason, so the emptiness cannot go quiet.
  3. **Declared hexes.** Every colour in `assets/*.svg` must be declared as a token value under `color`.

  **The scope boundary is narrower than a naive check would draw it, and it is pinned by its own fixture.** README **body** prose, code comments and working documentation are out of scope. Banned words appear in all three deliberately — `AGENTS.md`, `SECURITY.md` and several skill cards use `load-bearing` in exactly the sense the word is good for. A check that caught those would be wrong, and the fixture asserting they pass is the first case in the suite.

  **Two defects the controls found, recorded because a control that finds nothing proves less than one that finds something:**

  - The first hex scan read every string in the token file, so `color.usage_rules` — the sentence stating that `#3FB950` belongs to the sibling instrument and must not be used here — read as a _declaration_ of that colour. Planting the instrument green back into a banner passed: the ban was its own permission. Only a `value` field on a token object declares a colour now.
  - SVG copy is parsed with `ElementTree` rather than pattern-matched, ported from the sibling instrument's scanner. A regex over `<text>` alone is blind to `aria-label`, and both banners carry their entire public statement in one.

  This DETECTS breaches. `main` has no branch protection and no required checks, so a nonzero exit is a signal, not a gate.

- [#46](https://github.com/MrBinnacle/skills/pull/46) [`f530a8f`](https://github.com/MrBinnacle/skills/commit/f530a8fbcecabba71f2d5146236efd8b527aae6d) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Correct the contributor gauntlet: the four admission questions distill the gate card's first three gates, not all six.

  `CONTRIBUTING.md` step 1 told contributors to answer the admission questions "with the six-gate method". `ADMISSION.md` states that the four questions distill the card's first three gates only — layer triage, recurrence and measured worth — and that the remaining gates cover invocation topology, statefulness and shape, which are authoring guidance for a candidate that has already cleared admission and are explicitly not admission criteria. The shipped wording would have had contributors screen candidates on invocation topology, the boundary the admission policy exists to draw.

- [#78](https://github.com/MrBinnacle/skills/pull/78) [`25db36c`](https://github.com/MrBinnacle/skills/commit/25db36ca40c41d58a5d5032cbc968ddd6e923449) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Replace the front-page origin section with the principal's own recorded lines, and add
  `VERBATIM.md` — the public record every quoted first-person line on a public surface now cites,
  with the date it was said. The commit claim is restated on a reproducible basis: fresh clone at
  `HEAD`, both public repositories only, with the exact command and the measurement date on the
  page.

- [#45](https://github.com/MrBinnacle/skills/pull/45) [`683c07a`](https://github.com/MrBinnacle/skills/commit/683c07a41a192fdd5e07aebb3657f7b1bfdad84a) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Repoint merge-blocking admission citations from the gate card to `ADMISSION.md`.

  Contributor and maintainer gauntlets, both intake templates, the front-page exit/entry pair, and the project delta now cite the admission policy directly. Gate 3 (invocation topology) citations stay on the card. The CONTRIBUTING bar sentence distinguishes the four-question policy from the six-gate method.

- [#109](https://github.com/MrBinnacle/skills/pull/109) [`7e9616c`](https://github.com/MrBinnacle/skills/commit/7e9616ceaf7e8a01be0b9807370ebd22ef9c4cdb) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Replace the banner's live scoreboard counts with the ruled orientation line and retire the
  MB compact mark from the repo identity (owner rulings 2026-08-23, skill-harness [#216](https://github.com/MrBinnacle/skill-harness/issues/216)).

  The banner now reads `These aren't the Claude Code skills you're looking for.` at all five
  validator sites. A static graphic that must track repository state is a maintenance tax, and
  the line's job is orientation, not argument: it tells a visitor what kind of repository this
  is; the repository makes any further case itself. `validate_scoreboard.py` now pins that
  sentence byte-identically (a softened restatement fails) and keeps deriving the inventory
  counts from the cards as a record-conformance check — the counts moved from the graphic to
  the PASS line. The two obsolete poison fixtures were repurposed: `banner-line-drift` proves
  a softened line goes red, `verdict-vocabulary-drift` proves the closed verdict vocabulary is
  still refused. `assets/mark-mb.svg` is deleted: it is the owner's personal mark, and the
  repository is not positioned around its owner. The receipt glyph is the repo's semantic
  mark; no replacement is manufactured.

- [#101](https://github.com/MrBinnacle/skills/pull/101) [`3e90702`](https://github.com/MrBinnacle/skills/commit/3e907021dc25c765334b754cdf17a163acd6e3fb) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - CI refuses a published card that is missing one of the three card contract files.

  `AGENTS.md` states the contract — a card ships `SKILL.md`, `gotchas.md` and `EVIDENCE.md` — and until now nothing checked the first two. `scripts/validate_card_files.py` is the check behind that sentence, run in the `linkcheck` lane on every PR. It reports the bucket-qualified card and the missing filename, not a bare directory name, so the line names a file a maintainer can open. Presence only: what an `EVIDENCE.md` must say row by row stays `validate_conformance.py`'s O4.

  A checker that inspects nothing must not print a pass, so a tree with no cards under `skills/` is refused rather than reported green — the path-bug failure that would otherwise read as conformance.

  Cards are discovered by directory rather than by the `SKILL.md` marker, deliberately wider than `validate_conformance.py`'s glob: a checker that finds cards _by_ `SKILL.md` can never report the one card whose missing file is `SKILL.md`. What the wider walk costs is that every directory two levels under `skills/` gets claimed as published, so the unshipped buckets `AGENTS.md` sanctions for parking work in progress, and dot-directories, are excluded using `validate_scoreboard.py`'s own frozenset rather than a second copy of the rule. Without that, parking a half-built card in `in-progress/` — the repo's own instruction — turned the lane red for three files a card that is not published does not owe, and the run claimed three published cards where the front page states one.

  `scripts/test_validate_card_files.py` runs the real entrypoint against real trees: the committed `card-missing-gotchas` poison fixture, which must fail and must name the card and the file; a tree with zero cards; a tree whose only unfinished work sits in `in-progress/` and a dot-bucket, which must pass and must count neither; and the live nine cards, which must pass. It also asserts the workflow lane still invokes both scripts, since a checker no job runs is a checker that never fails.

- [#116](https://github.com/MrBinnacle/skills/pull/116) [`bb2ddde`](https://github.com/MrBinnacle/skills/commit/bb2ddde2a9e2431e21df40a4468b86739c01aa4d) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Repair `click-clirunner-env-none-deletes`: its references rotted, its behaviour claim did not.

  A link-check job went red on `github.com/pallets/click/blob/8.1.x/src/click/testing.py` with HTTP 429. The 429 was incidental. Querying the repository directly returned `No commit found for the ref 8.1.x` — the branch no longer exists. Click has moved to 8.5, and all three of this card's `8.1.x` URLs were dead, along with its `click/testing.py:534` line pin.

  The behaviour claim survived re-verification. Current stable types the parameter as `Mapping[str, str | None]` on both `CliRunner.invoke` and `CliRunner.isolation`. A value type of `str | None` is the API stating that `None` is a meaningful value rather than an omission, which is the delete; the docs describing `env` as "overrides" is the absent-keys-untouched half. So the card is right and its citations were dead.

  Links repointed to `stable` and verified 200. The line-number pin is removed rather than re-derived: a file offset rots on every release, and the signature is the durable citation. A `gotchas.md` records the occurrence and the general rule — a card asserting library behaviour carries two independent claims, what the library does and where you can see it, and the second rots on the library's schedule rather than yours.

  Recorded explicitly as **not** an instance of `github-linkcheck-404-throttle-false-negative`: that card covers GitHub answering a throttled request with 404 while the link is alive. Here the complaint was a 429 and the link was genuinely dead. The two look identical in a CI log and separate on one check — asking the API whether the target exists.

  A sweep of all 55 external links across the collection found no other dead reference. The remaining non-200 results are placeholders, globs, and a POST-only endpoint.

  Version 1.1.0. Not promoted.

- [#128](https://github.com/MrBinnacle/skills/pull/128) [`5b8f54b`](https://github.com/MrBinnacle/skills/commit/5b8f54b2dea56387c3ad027f1d6d0c7951f12d93) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Every published card now ships a structural eval corpus, and CI refuses a card that does not ([#124](https://github.com/MrBinnacle/skills/issues/124)).

  A card states behavioural claims and records evidence for them. Nothing stated what a run against a card should ASSERT, so there was nothing to run a card against later and nothing that went red when a card's frontmatter `name` drifted from what its evidence refers to. Verified 2026-08-24 at `73a779c`: `git ls-files | grep -i evals` returned nothing.

  Each card now carries exactly one `evals/evals.json`: a `skill_name` equal to the card's live frontmatter `name`, at least three cases, unique integer ids, unique realistic prompts, non-empty expected outputs, and at least two falsifiable assertions per case. Thirty cases across nine cards.

  **These files are contracts, not measurements.** A corpus describes what a run should assert. It records no run, no score and no verdict, and its presence is not evidence of anything about a card's worth. Every card's `Screen result` and `Paired verdict` are unchanged and still `UNMEASURED`; the diff touches no `EVIDENCE.md`. `scripts/validate_eval_corpora.py` never reads or writes an evidence record, because a checker that could touch a verdict is a checker that could manufacture one. Executing a corpus, and anything that would move a verdict, belongs to the measurement instrument and is not in this change.

  The corpus semantics live in a new script rather than in `scripts/validate_skill_formats.py`. That gate has one subject — the closed readable-format vocabulary `SECURITY.md` commits to — and `.json` was already in it, so a corpus is admissible there as-is (confirmed by running the gate: 114 guarded files across 41 skill folders, all declared formats). Widening a security check to carry a second, unrelated meaning is how a security check stops being readable in one sitting.

  Discovery is `validate_card_files.find_cards`, imported rather than restated, so the checker's "N published card(s)" and the card-file gate's are one number. That keeps the fixture trees under `scripts/fixtures/` out of scope: they are inputs to other validators, they sit outside `<root>/skills/`, and requiring a corpus of them would turn every one of them red for a file they do not owe. A tree with zero published cards is refused rather than reported green.

  `scripts/test_validate_eval_corpora.py` runs the real entrypoint against fourteen temporary trees plus the live one. Each rejection tree is a single mutation of one conforming baseline, and each rejection asserts both a substring of its own failure message and a breach count of exactly one — a fixture that is red for two reasons would stay red if the check under test were deleted. Covered: missing corpus, invalid JSON, frontmatter-name mismatch, fewer than three cases, duplicate identifier, duplicate prompt, empty prompt, prompt under the length floor, empty expected output, too few assertions, empty assertion, a second file beside the corpus, and a tree with no cards. Going green is proven by the baseline and by the live tree, whose corpus count is asserted equal to its card count rather than to a number written in the suite.

  The suite, the checker and one poison control — a published card that ships no corpus — run in the existing `tests` workflow on both operating-system cells. No second workflow. Output is ASCII-only, and corpus text is quoted through `ascii()` rather than `repr()`, so a non-ASCII byte inside a corpus is reported rather than raised at a cp1252 console.

- [#117](https://github.com/MrBinnacle/skills/pull/117) [`a0fb755`](https://github.com/MrBinnacle/skills/commit/a0fb755d5f6e3db69e77f7039f2bb50937fd407c) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Close the dangling repository-path references three candidate cards carried, and stop the repair rule from widening the frontmatter spread it exists to close.

  An audit of every intra-repository file reference found seven that resolve to nothing. **No gate catches these.** The link job checks HTTP URLs only, so a card can cite a repository path that does not exist and every check stays green — the same enforcement gap as frontmatter, on a different surface.

  **`skill-family-curation` could not be executed from this repository.** Its procedure told the reader to append family-candidate hints to `_quarantine/_family-candidates.md`, and its Verification section asserted that file is append-only. That file is not in the collection and was deliberately never imported, because its contents are specific to one private skill library. A published card whose central step points at a file the reader does not have is not a card the reader can run. Both passages now describe a registry the adopter keeps in their own library, and state plainly that this collection ships none. `success-test-accepts-any-output` carried the same path in a family-candidate footnote, now stated without it.

  **Three citations in two cards pointed at another project's SOP document as though it lived here.** One of the three already named the owning repository; the other two did not, so a reader parsed them as local paths. All three now say the document belongs to a separate project. The path remains in the text because it is evidence of what was cited, and a naive checker will still flag it — an automated version of this audit would need to distinguish a qualified citation from a bare one.

  **Four references inside `dispositions/2026-08-15-S295-admission-triage.md` are left as they are.** They point at research artifacts in a private repository. "Recording a new occurrence" step 5 states that dated disposition records are snapshots and are not rewritten, and that rule outranks tidiness here.

  **The repair rule added in the same pass is corrected.** It required bumping `version` and `date` on every repaired card. Applied to a card carrying neither, that silently adds keys and widens the candidate frontmatter spread that promotion step 2a exists to close. The rule now bumps those fields only when the card already has them, and says the published tree strips them on promotion regardless — they are a candidate-side convenience, never a requirement.

- [#155](https://github.com/MrBinnacle/skills/pull/155) [`56844c8`](https://github.com/MrBinnacle/skills/commit/56844c86e9e96c538b9662e4bff0de316220a104) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Make the public surfaces state what a release delivers, and what a version promises.

  `CHANGELOG.md` still opened by telling readers that tags and the file were informational — a
  reading aid, not a pin. ADR 0002 made that untrue: a release is a delivery event, and changed
  cards reach installed users when a version is released. The preamble says that now. The README's
  Install section gains the disclosure the narrow declared surface obliges: the install path and
  the card format are what the version promises, and the card set is not, so admitting or retiring
  a card is a minor change. Neither disclosed surface states a count of cards; a tally there
  would be the same maintenance tax the page's counts were retired for.

- [#129](https://github.com/MrBinnacle/skills/pull/129) [`0e3df93`](https://github.com/MrBinnacle/skills/commit/0e3df9370b856d9eb54208d001f055d4969350bc) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Every published card now carries a `Dispatches recorded` row — measured demand beside the recurrence evidence, in a row of its own ([#106](https://github.com/MrBinnacle/skills/issues/106)).

  The original proposal wrote dispatch counts into the `Occasions counted` row; that is settled against in the repository's first architecture decision record (a dispatch count is fan-out, the specific inflation the admission policy's recurrence criterion refuses). The new row states the lifetime platform-counter figure with its measurement date and its semantics beside the number: demand evidence only — slash and model Skill invocations, summed lifetime, not deduplicated by working occasion, blind to hook-injected and always-loaded firings — never recurrence, lift, or worth. The two trap cards read "No recorded dispatch", never "unused": they enforce through hook mechanisms the counter cannot see. Figures were re-derived from the live counter at build time, not copied from the ticket, whose figures were eight days stale. Summed-lifetime was chosen over per-session dedup because the counter predates the per-session delta log, so a lifetime dedup figure is not derivable; the reason is recorded beside each row.

  The card-contract checker now requires the row on every published card and checks its form — an integer or the exact phrase "No recorded dispatch" at the opening, and a measurement date present — each with its own failing control. Every card's `Occasions counted` row is byte-identical before and after, verified by an additive-only diff.

- [#15](https://github.com/MrBinnacle/skills/pull/15) [`e429d83`](https://github.com/MrBinnacle/skills/commit/e429d8335303f4f33a4dce65a04a013267ea5352) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Fold the doctrine that has evolved in the maintainer's live operating rules back into the
  published `CLAUDE.md`, and fix a companion list that had gone stale.

  The published file was written self-contained at v1.0 and has not moved since, while the live
  file it came from kept changing. This ports what actually changed, rather than replacing the
  file — the published version holds expanded prose the live one has since compressed behind
  pointers to a private reference, and a straight copy would have lost it.

  What is new:

  - **§0** — a project delta may pin a standing model for its sessions; when it does, the delta
    wins over the frontier-vs-fast heuristic. `im-up` and `im-down` are named as one
    implementation of the state load and the state write.
  - **§0.6** — the per-project fluency profile: a delta can declare which domains the user owns
    and which the agent researches and recommends in, which is what makes the
    is-this-really-a-values-decision test cheap to apply. The values-decision marker is now named
    (`[values decision]`) rather than described.
  - **§0.7** — the full twenty-role roster, inline. It was truncated to ten roles and an "and so
    on", which is not a roster anyone can work from.
  - **§1.5** — three authoring conventions that were missing: a visible description is a standing
    cost paid every session whether the skill fires or not, so budget the collection rather than
    each description alone; frame a skill around what must be true before an action rather than a
    fixed script, with discipline skills as the stated exception; and structure a long directive
    skill as problem / supporting information / steps, tuning loudness before adding rules.
  - **§11** — `im-down` named as the write side of the checkpoint, `im-up` as the read side.
  - **§14 (new)** — keep a quick-reference of the skills you have to remember on purpose,
    organized by the moment you reach for them, listing only what the reader can actually run.
    Skills that fire on an error are excluded: the failure surfaces them.

  What was deliberately not ported:

  - The `/loop` loop-survival detail. `AGENTS.md` already carries it, better adapted to this repo.
  - The maintainer's private skill roster. Naming skills a reader cannot install is the dead-pointer
    failure this collection fixed in its evidence records last release; §14 states the rule instead.
  - The session-close carve-out from the private conventions, which exempts a close ritual from
    `disable-model-invocation`. This collection ships `im-down` with it set, so publishing the
    carve-out as doctrine would contradict what is in the box.

  The companion list named seven skills; nine ship. `im-down` and `im-up` were missing, and
  `closure-mode-at-boundaries` was filed under error-triggered traps when it is a human-invoked
  procedure. The list is now grouped by when you would reach for a skill instead of by bucket.

- [#90](https://github.com/MrBinnacle/skills/pull/90) [`0244231`](https://github.com/MrBinnacle/skills/commit/02442318d469fb962728e25351b27aea203bf91f) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The skill-format gate no longer rejects files git ignores.

  `scripts/validate_skill_formats.py` walked the working tree and judged everything in it, so a maintainer who ran `im-up`'s test suite — which its own `SKILL.md` tells them to run — got six rejections on `.pytest_cache/` files that `.gitignore` excludes and that CI has never seen. CI was green and stayed green, because a fresh checkout has no ignored files. The only person the gate ever shouted at was the only person who could act on it, about something that was never a violation, which is how a reader learns to route around a whole family of checks.

  The gate now asks git, via one `git check-ignore` call for the whole file list. That is deliberately not `git ls-files`: an untracked file no rule ignores — a `payload.sh` dropped in five minutes ago — is still judged, and a tracked file is judged even if a pattern matches it. A tree that is not a git work tree (a reader's install directory, a released tarball) is judged in full, and the status line now says which mode the run was in rather than leaving it to be inferred.

  Five suite cases cover it: an ignored undeclared format passes, the same file tracked still fails, an untracked unignored file still fails, a non-git tree is judged in full, and a non-git run says nothing was skipped. The existing poison controls still fail for their own reasons.

- [#104](https://github.com/MrBinnacle/skills/pull/104) [`4b698ef`](https://github.com/MrBinnacle/skills/commit/4b698ef96dd85d916906615215a3aee214137d98) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The front page leads with the admission method, and a check holds its per-card census to the
  cards.

  A visitor now reads three things before anything else: what governs membership (`ADMISSION.md`,
  with its three-instrument table — policy / gate card / screen — cited rather than restated), a
  card map by type, and a per-card table stating each card's evidence posture and its counted
  occasions. The 2026-08-15 S295 disposition record is linked at the top, where a reader can see
  the triage's verdicts: two cards stand, six carry thin recurrence records, one is ceiling-likely.
  `ADMISSION.md` is unchanged.

  `scripts/test_readme_admission_lead.py` is the check behind that table. It runs in the
  `validator` job on every pull request — a table nothing checks is a table that drifts, and this
  one restates nine cards' records on the page furthest from them.

  The census is **derived through the existing validators, not restated**:
  `validate_scoreboard.evidence_fields` parses the rows, its closed verdict vocabulary decides
  `measured`, `validate_card_files.COUNT_RE` reads the occasions integer, and
  `validate_scoreboard.iter_skill_dirs` decides which cards are published. The first draft of this
  suite carried its own parser and its own open "anything that is not UNMEASURED" test, and all
  four rules disagreed with the validators on real trees: an `UNMEASURED` field that merely
  mentions `SKILL.md` read as a measured result, a `KEEP` verdict written without a trailing period
  read as no result, fenced example rows became a card's values, and parking unshipped work in
  `in-progress/` — which `AGENTS.md` sanctions — demanded a front-page row for a card that was
  never admitted. Two of those four errors put a measurement on the page that never happened, which
  is the direction that flatters it.

  Two claims elsewhere were left contradicting the new table and are corrected here rather than
  left standing:

  - `README.md`'s controlled-results bullet still said every controlled field reads `UNMEASURED`.
    That went false on 2026-07-21, when `git-pull-rebase-trap`'s screen returned `CANT_TELL_YET`.
    The bullet now states the one screen that ran and the eight cards that read `UNMEASURED`, which
    is what the banner's `1 measured` has said since the record was corrected. An identical
    universal claim was removed from a neighbouring paragraph in [#42](https://github.com/MrBinnacle/skills/issues/42) and this site was missed.
  - `BRAND.md` quoted "the README's own words" for a sentence this restructure deletes. The quote
    now points at a sentence the page still carries. `BRAND.md` states that the shipped files
    outrank it, so it follows the front page rather than pinning it.

- [#17](https://github.com/MrBinnacle/skills/pull/17) [`2e3575f`](https://github.com/MrBinnacle/skills/commit/2e3575fe0d8527c66a652420e322438fcd203632) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Rewrite the front page from scratch, and drop the slogan from the artwork with it.

  The previous README opened with a tagline ("skills that have to earn their keep — with the
  receipts to prove it") that also sat inside both banner SVGs, so the page was doing its
  positioning with a slogan rather than with what the collection has actually found. The new page
  is written from the sources instead:

  - Opens with the question the collection came from, in the first person, with no tagline.
  - Puts findings before features. The first substantive section says plainly that every one of
    the nine evidence records reads `UNMEASURED` on both controlled fields, that the admission
    screen turned away four of four candidates in July 2026, and that one shipped skill has
    already retired against its own pre-registered trigger.
  - Removes the duplication. Every skill used to be described twice — once under a failure-mode
    heading and again in the reference section. The reference entries stay, keeping the three
    beats each (when it fires, what it does step by step, what you hold when it finishes); the
    failure-mode material is now a short passage on where the nine came from.
  - Corrects the hand-invoked explanation. The page said the four hand-invoked skills are marked
    that way because "each one decides something you should stay in charge of," which states a
    preference as a rule and contradicts `skill-necessity-gate` at Gate 3. It now says what the
    frontmatter flag does, names the shipped default and the trade behind it, and tells the
    reader it is one line to delete.
  - Corrects how `CLAUDE.md` is described. It is a template to copy, not documentation of the
    doctrine this repo runs on.
  - Adds a "what this isn't" section and a reciprocal pointer to the harness repo.

  Both banner SVGs lose the slogan and carry the collection's actual counts instead: 9 kept, 1
  retired, 4 turned away at the gate. `RETIRED.md` and the pull request template still contain the
  phrase and are left for a separate cleanup.

- [#110](https://github.com/MrBinnacle/skills/pull/110) [`8bbe50b`](https://github.com/MrBinnacle/skills/commit/8bbe50b0dd74fbd61a5bcd7133a4aece53afbd79) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The front page is replaced with the owner's greenfield draft, and the checked structure is
  carried across rather than dropped.

  The page now reads: banner, the ruled line, a two-sentence statement of what the collection is,
  then the checked admission lead (admission method, card map, per-card evidence census), then the
  owner's account — where the cards came from, the four problem areas they address, the provenance
  and evidence vocabularies, how a skill leaves, what the collection is not, the evaluation work,
  and why a skill score is not a skill effect. It drops from 28,584 bytes to 11,221.

  Four checks constrain the front page, and all four still hold. `scripts/validate_scoreboard.py`
  requires the ruled banner line inside the `<img alt>` and requires the origin tiering — 6
  `OBSERVED`, 2 `DESIGNED`, 1 `DISTILLED` — stated on a single line in two sections; the draft
  carried the tiering as a three-item bullet list, which matches on neither line, so it is restated
  as one line in "Where these came from" and once more under "Provenance".
  `scripts/test_readme_admission_lead.py` requires admission method, card map, and card evidence to
  be the first three `##` sections and requires the per-card table to project each card's own
  `EVIDENCE.md`; those three sections are copied from the previous page unchanged rather than
  rewritten, so no new prose enters the page in the owner's voice.

  The draft linked `docs/why-skill-scores-mislead.md`, which does not exist in this repository. The
  link now points at
  [`why-naive-skill-benchmarks-mislead.md`](https://github.com/MrBinnacle/skill-harness/blob/main/docs/findings/why-naive-skill-benchmarks-mislead.md)
  in `skill-harness`, which is the target the previous page used for the same claim. `RETIRED.md`
  is named in the draft without a path and is now a link.

  `BRAND.md` quoted the front page's own words for a sentence this rewrite deletes — _"It is not
  proof that these nine work."_ It now quotes _"Publication is not validation."_, which the page
  still carries. `BRAND.md` states that the shipped files outrank it, so it follows the front page
  rather than pinning it.

  **What this rewrite removes, stated plainly because a reader loses it.** The page no longer
  carries the install instructions (`npx skills add MrBinnacle/skills` and the by-hand `git clone`
  recipe), the "Is it safe to install these?" section, the nine per-card descriptions, the
  contributing summary, the author attribution, or the licence line. Issue [#64](https://github.com/MrBinnacle/skills/issues/64) user stories 18 and
  19 protect the install instructions, the safety section, and the per-card descriptions. The draft
  does not contain them and they were not re-added, because adding them back would widen the draft
  the owner wrote. Restoring any of them is a one-commit follow-up.

- [#117](https://github.com/MrBinnacle/skills/pull/117) [`a0fb755`](https://github.com/MrBinnacle/skills/commit/a0fb755d5f6e3db69e77f7039f2bb50937fd407c) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Record three guard prose false-positives from a single rotation pass on `pretooluse-bash-guard-prose-false-positive`.

  The card gains a `gotchas.md`. All three reproductions happened on 2026-08-23, across two different guards, and none was a defect in the guarded behaviour.

  A corpus-search guard refuses a bare `find` over a symlinked skills tree, because an unfollowed symlink silently undercounts it. It blocked a `gh pr create` whose heredoc body was English prose containing that verb in an ordinary sentence. No filesystem search was being run. The guard scans the whole command string, the heredoc body is part of that string, and a common English word is its trigger token. A rebase guard fired twice the previous session on the same principle, once on a verification `grep` whose argument named the trap and once on a commit message whose body explained it.

  The pattern is worth naming: writing about a trap is how you trip its guard. The commit message, the pull-request body, and the card documenting a failure mode are the artifacts most likely to name that failure mode, and a substring match cannot distinguish them from an attempt to commit the failure. A collection whose product is trap documentation will hit this more than most projects, and the cost lands on whoever is doing the recording.

  The disposition is to keep the block rather than loosen the predicate. A false positive costs one reword; a false negative costs the incident the guard exists to prevent. What makes the trade tolerable is that the block message names the token that matched, which all three did, so each reword took seconds. The narrower fix — anchoring the predicate to command position so a token inside a quoted heredoc body cannot match — is a change to the hook rather than to the card, and is not made here.

  Version 1.1.0. Not promoted.

- [#162](https://github.com/MrBinnacle/skills/pull/162) [`fae796f`](https://github.com/MrBinnacle/skills/commit/fae796f72e2526eaa15f3f5d33f2fa105fab9b8e) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Record the fifth counted occasion on `pretooluse-bash-guard-prose-false-positive`: three
  guard blocks in one session (2026-08-24), on three different guards, all fired by prose —
  two commit bodies and a JSON payload. The gotchas entry states its limit plainly: the
  session's close packet preserved the prose classes but not the predicate names, so the
  occasions are counted without rule attribution. EVIDENCE.md's occasion count and
  screen-result row move from four incidents to five.

- [#117](https://github.com/MrBinnacle/skills/pull/117) [`a0fb755`](https://github.com/MrBinnacle/skills/commit/a0fb755d5f6e3db69e77f7039f2bb50937fd407c) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Record the first multi-project harvest, its one corroboration, and the void first run that made the second one necessary.

  The rotation pass is a harvest first, and its evidence base is every project the maintainer works rather than this repository. No pass had swept that corpus. This one searched 1358 files across 28 project directories for the origin failure of each `RECURRENCE-THIN` card.

  **The first run of that sweep was void, and the correction is the more useful finding.** It scanned 614 files and reported a confident zero for `github-pages-deploy-verification`. A positive control run afterwards showed that card's signature could not locate its own documented origin incident — 0 of 4 patterns matched the gotchas entry describing it. An empty result from a signature that cannot find the occurrence we know happened is uninterpretable, not a finding. The file glob was also missing `docs/**` recursively, so the corpus was 45 percent short. Every card's signature is now required to match its own origin before its result counts, and all five pass.

  **One corroboration, and it does not move a count.** `downstream-instruction-framing` refuses an ALWAYS-framed decision-rights header in a handoff. The sweep located that framing institutionalized in a second, unrelated project: four phase-handoff documents each carrying a `## DECISIONS ALREADY MADE (do not re-litigate)` section, plus a planning boilerplate that templates it. Dated 2026-04-29 (three of them, one drafting pass), 2026-05-02, and 2026-06-02 for the boilerplate.

  All of them predate the card's 2026-06-07 origin, so none is counted. Recurrence means the failure happened again after the discipline existed, which is what `Occasions counted` answers. The card stays `RECURRENCE-THIN` at one. They are recorded because they establish what the origin entry alone does not: the incident was the moment a standing practice got caught rather than a single lapse, and a boilerplate had been emitting the refused framing for five weeks before anyone named the rule.

  The sweep also found the discipline visibly applied, which is the more useful signal for a retention question. An audit synthesis heads its inherited-decisions section `do not re-litigate; surface a fork if you must` — the card's prescribed form, granting the fork the card exists to protect.

  **An open policy question is surfaced rather than decided.** Neither `ADMISSION.md` nor `AGENTS.md` says whether pre-origin corroboration belongs in `Occasions counted`. Under the reading applied here it does not and the label stands; under the other reading the count moves to two and the label drops. The maintainer owns the choice, and the dated evidence is preserved for either.

  **The negative results are part of the deliverable, now that they are interpretable.** `github-pages-deploy-verification`: zero occurrences outside the collection. `closure-mode-at-boundaries`: one external hit, an archive referencing the card. `git-pull-rebase-trap`: 34 external hits, every one the card, its guard, its fixtures, research about it, a deliberate end-to-end demonstration, or a project convention warning against it — adoption rather than occurrence, consistent with the insurance diagnosis. `im-up`: only the skipped-close already counted on `im-down`, and counting it twice would be the fan-out criterion 2 refuses.

  Before this sweep those diagnoses rested on nothing having changed recently, which is a freshness check rather than a search. They now rest on a search with a passing control.

- [#82](https://github.com/MrBinnacle/skills/pull/82) [`4985c2a`](https://github.com/MrBinnacle/skills/commit/4985c2ad3532bfa806057bef1d7c6bc95706da31) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Swap the front-page inventory line to what the repository can support: `9 admitted / 0 measured /
1 retired / 4 solutions looking for a problem`. `kept` asserted a retention decision that survived
  an evaluation, and no evaluation has happened — so the page that refuses to state numbers its
  evidence will not carry was carrying one.

  `0 measured` is a new derived field. `scripts/validate_scoreboard.py` reads it from each card's
  own `EVIDENCE.md` controlled fields rather than hard-coding a zero, so it goes red the day a card
  is first screened instead of quietly staying wrong. A card with no record, or with a controlled
  field missing, is refused rather than counted as unmeasured. A third poison control proves the
  field can fail.

- [#163](https://github.com/MrBinnacle/skills/pull/163) [`a4dc3ad`](https://github.com/MrBinnacle/skills/commit/a4dc3ad267b11f1649c068e10479355ce2d22333) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Make the maintainer instructions state the delivery-event model rather than the old "tag by hand if wanted".

  AGENTS.md step 4 still described the pre-ADR-0002 model: "tag by hand if wanted", which treats the tag as optional decoration. Under ADR 0002 the merge of the version-bump pull request is the delivery event, not a tag push. The procedure now names the maintainer as who performs the delivering merge, names `python scripts/release_gate.py --write` as the command that stamps plugin versions and reports release fitness (listing every stale surface in one run rather than failing at the first), states that release immutability is enabled and a tag name cannot be reused once spent, and retains the GITHUB_TOKEN prerequisite. `.changeset/README.md` carried the same pre-ADR model ("tag it by hand if you want a tag", "reading aid, not a pin") and now points at the procedure. Pinned by scripts/test_release_model_disclosure.py.

- [#120](https://github.com/MrBinnacle/skills/pull/120) [`94d0890`](https://github.com/MrBinnacle/skills/commit/94d089002ff299a6d0e139d83e2b62f8a366439e) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Harvest pass S313: two candidates gain their first independent occurrence; one candidate's dated claims re-verified against current vendor docs.

  A repaired sweep instrument (control floor, fenced-block signature extraction, mechanical
  origin-lineage tagging) re-swept all 22 quarantine candidates and 3 published cards over the
  full 5,048-file corpus: 25 of 25 positive controls PASS with zero dead patterns, and 309
  independent symptom-class hits were read and classified. Two survived as occasions, both
  verified at source: `halt-as-deliverable` gains a 2026-08-16 micro-HALT in a second personal
  project (a stale planning claim empirically re-tested, found false, correction surfaced with
  the record kept), recorded in a new `gotchas.md`; `pretooluse-bash-guard-prose-false-positive`
  gains a third-project, third-guard-family failed-closed block on a legitimate heredoc (recovery
  was this card's own `--body-file` remedy), appended with its hedges stated. The remaining 19
  candidates gained zero occurrences from a sound instrument; their dated deferrals continue with
  a defensible zero behind them. `anthropic-sdk-via-openrouter`'s 2026-06-09 verification note is
  re-dated after corroboration against current OpenRouter docs, and its frozen example model ids
  are marked dated-and-illustrative. No EVIDENCE.md was authored and no verdict vocabulary was
  manufactured; admission standing is unchanged for every candidate.

- [#139](https://github.com/MrBinnacle/skills/pull/139) [`4396e54`](https://github.com/MrBinnacle/skills/commit/4396e54b76321460ec6b2101b8283c28f85ce72e) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `O7` no longer crashes on a manifest of the wrong shape, and its absent-manifest case is no longer vacuous.

  An independent cross-family review of the change that shipped `O7` found five defects. All five are fixed here, and the two that mattered were reproduced before being fixed rather than taken on the reviewer's word.

  **A manifest that is valid JSON of the wrong shape aborted the whole report.** `data.get("plugins", [])` assumes the top level is an object. `[]`, `null`, `123` and `{"plugins": ["x"]}` all parse, so the JSON handler never saw them; each raised `AttributeError` out of the check, past both handlers, and took `O1` through `O6` down with it before a single obligation rendered — while the obligation's own text promised `FAIL`. Reproduced on all four shapes, then guarded: shape violations now raise a `ManifestShapeError` that subclasses `ValueError`, so they land in the existing unreadable-manifest handler and report `FAIL` like any other. Six shapes are now fixtures, and each asserts twice: that `O7` is `FAIL`, **and that the other obligations still rendered**.

  **The absent-manifest case could not tell its own branch from a different one.** Deleting the `is not a file` branch entirely left a `FileNotFoundError` that the `OSError` handler converted into the same `FAIL` verdict — so the case passed with the branch it exists to pin removed. Reproduced by mutation: the full suite exited 0 with the branch gone. The case now asserts on the message, and the same mutation fails it by name. The reviewer mutation-tested the other four breach branches and all four were killed by name; only this one survived, which is why it is the one worth recording. **A verdict-only assertion cannot distinguish two code paths that return the same verdict** — that is this collection's own `success-test-accepts-any-output` card, one level up.

  **Three smaller ones.** `CANNOT-CHECK` on an empty published tree contradicted the rule that `CANNOT-CHECK` is reserved for `O5` alone, and it discarded already-computed breaches; an empty tree is now `FAIL`, because a manifest compared against no cards has checked nothing. Path spelling — `././skills/x`, or a backslash separator — resolved on disk but failed a raw `startswith`, so a legitimately published card could be reported under the most alarming label this check emits, "named but not published"; separators and `.` segments are now folded before any prefix test, and `..` is refused. And a `SKILL.md` under `skills/` at any depth other than `skills/<bucket>/<card>` resolved, passed the leading-segment test, contributed a phantom name, and was validated by neither direction — the exact hole the two-direction design exists to refuse. The depth is now checked against the same depth `find_cards()` globs.

  Every one of these is the same shape as the defect `O7` was written to catch: a check that looks complete because it names two directions, while a third state has no name at all.

  _Revisit if:_ the plugin manifest format gains a nested or non-list `skills` form, at which point the shape guard is stating a contract the loader no longer holds.

- [#103](https://github.com/MrBinnacle/skills/pull/103) [`772c350`](https://github.com/MrBinnacle/skills/commit/772c350f6c00b73671e41d08e5aa9616a24e2e18) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The recurrence rows are contract, and CI refuses a card that does not state them.

  Every published card's `EVIDENCE.md` now carries `Occasions counted` — an integer plus the dated references behind it — alongside the `Re-screen trigger` row it already had, and `scripts/validate_card_files.py` refuses a published card missing either. The row answers `ADMISSION.md` criterion 2 in the card's own file: the S295 admission triage found that the systemic gap was never a shortage of incidents but that recurrence is recorded once and never counted.

  The row cannot certify itself. The opening integer must equal the number of dated references in the row, and every one of those dates must appear elsewhere in the card's own files — the row is cut out of the haystack before the search. A count checked only against the dates sitting beside it would pass any number a card cared to write next to any dates it cared to invent.

  Where that stops short, stated rather than implied: the haystack is every `*.md` in the card, `EVIDENCE.md` included, so a sibling row of the same record corroborates the count — and two cards rest on that, `parallel-review-disposition-schema`'s 2026-07-10 and `subagent-research-reliability`'s 2026-07-12, which are recorded in `Validated against` and `Observed in use` rather than in a gotchas entry or a case study. Those are also the two cards whose count carries them past the thin threshold. Narrowing the search to the card's other files is a recount, not a refactor, so it is left to the holder of the records. For the same reason dates are not de-duplicated: two occasions can honestly fall on one day, so collapsing repeats would refuse a true count, but a repeated date does satisfy the arithmetic.

  Seven cards state `RECURRENCE-THIN` in their own record, and the checker requires the label below two counted occasions and refuses it at or above two, in both directions: an absent label overstates what the evidence is worth, and a stale one understates a card that earned its way out. `parallel-review-disposition-schema` (2 counted) and `subagent-research-reliability` (4) carry no label. `git-pull-rebase-trap` carries the label and keeps the triage's own `CEILING-LIKELY` verdict beside it — that verdict is the measurement axis and does not dispute the count.

  `AGENTS.md` states how a new occurrence is recorded — dated entry first, then the count — so recurrence accrues without a special counting session, and states that dated disposition records are snapshots rather than files to be rewritten later.

  The row checks live in `validate_card_files.py`, not in `validate_conformance.py`'s O4, and the earlier note saying otherwise is corrected in place. O4's subject is the CONTROLLED fields the front-page scoreboard is derived from, under `conformance v1`, whose own bump rule makes a material change to what counts as meeting an obligation a version bump — with a pre-registered payload for the first one. These rows are the admission contract, not the scoreboard's. The row table itself is parsed by `validate_scoreboard.evidence_fields`, imported rather than restated, so the fenced-block and first-occurrence-wins rules are not implemented twice with different answers.

  `scripts/test_validate_card_files.py` runs the real entrypoint against real trees: a committed `card-missing-evidence-row` fixture that ships all three files and states one row too few — the case that would silently stop being checked if the checker only looked at file presence — plus an inflated count, a count written as prose, a dated reference nothing corroborates, a missing label and a stale label. Going green is proven as well as going red: by the conforming baseline every one of those trees is a mutation of, and by the stale-label and prose-count cases, which re-run the same tree after correcting it. The committed `card-missing-gotchas` fixture now states both rows, so it stays red for exactly one reason, and both fixtures assert that breach count.

- [#121](https://github.com/MrBinnacle/skills/pull/121) [`bbb5cad`](https://github.com/MrBinnacle/skills/commit/bbb5cad38de8867a0e5bbe1b0b56ec2989e4e451) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `CONTEXT.md` separates two quantities that had been sharing one word, and the first ADR records why.

  An **occasion** is one independent occurrence of the failure a card addresses. A **dispatch** is one invocation of a card. `EVIDENCE.md`'s `Occasions counted` row answers `ADMISSION.md` criterion 2 and means the first; a proposal to write measured platform dispatch counters into that same row meant the second.

  Criterion 2 decides it in its own words: occasions are _"counted, not predicted, and not inflated by fan-out from a single run."_ A dispatch count is fan-out — 88 recorded dispatches of one card are 88 runs over some smaller, unknown number of independent failures. Writing them into the recurrence row is the specific inflation the criterion exists to refuse, not a near-miss against it.

  `scripts/validate_card_files.py` already refuses the change on mechanical grounds, since the row's integer must equal the count of dated references cited in that row and `im-up` cites one. That is the symptom. The reason is the criterion, and the reason is what the ADR records, because the mechanical block could be argued away by widening the checker and the criterion cannot.

  No validator, card or public count changes here. This is vocabulary and a recorded decision: the dispatch measurement is good data and gets a row of its own rather than the recurrence row, and `docs/adr/` exists from now on for decisions that are hard to reverse and would otherwise be re-proposed.

- [#108](https://github.com/MrBinnacle/skills/pull/108) [`2c26820`](https://github.com/MrBinnacle/skills/commit/2c2682074ccb8800f3f368ebc1e172e0dbce142b) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Fold the consolidation-ID-hygiene finding into `parallel-review-disposition-schema` as an OBSERVED gotcha.

  The S305 quarantine Gate-0 run (2026-08-17) routed the private candidate card `fix-brief-consolidation-id-hygiene` here as a layer finding: its content is a consolidation-layer discipline for the output contract this card already owns, not a standalone skill. The appended gotcha records the observed incident — two parallel reviewers' local M1–M5 numbering collided at consolidation, one reviewer's M3 was silently dropped under a kept same-numbered finding, and the dropped bug persisted across 4 commits — plus the three mitigation options (source-prefixed IDs, a rollup table, or per-seat subsections) and the falsifying count check that detects a silent drop. The card's `Occasions counted` row is unchanged: the incident is the folded card's evidence, not a recurrence of this card's own failure mode.

- [#44](https://github.com/MrBinnacle/skills/pull/44) [`4460228`](https://github.com/MrBinnacle/skills/commit/44602281308fd586e0a098b8916eecb03e6b517f) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Remove a predictive alternative that had been added to the first admission question.

  `ADMISSION.md` question 1 shipped as "still fails **(or should plausibly still fail)** the job the skill claims to fix". The parenthetical was not part of the settled question and changes what the policy admits: "fails" is an observation, "should plausibly fail" is a prediction, so the disjunct allowed admission with no unaided run ever performed.

  It also contradicted two things already in the repository:

  - the gate card's Gate 1, which says "**Don't predict — measure**" and "Count occasions, not artifacts", and Gate 2, which says "Measure, don't argue" and asks for a with-skill vs without-skill run;
  - question 2 of this same policy file, which requires occasions be "counted, not predicted".

  Question 1 now reads "still fails the job the skill claims to fix. Observed, not predicted: run it unaided first."

  The declared version stays `admission-policy v1`. This is errata, not an amendment: the four questions as specified never contained the disjunct, and no machine-readable consumer of the policy exists yet, so no digest of the defective text is in circulation. Questions 2, 3 and 4 were re-checked against Gates 0-2 and are faithful.

- [#18](https://github.com/MrBinnacle/skills/pull/18) [`1038ea4`](https://github.com/MrBinnacle/skills/commit/1038ea4f5923b51b6fee6365cd9faedfa587785a) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Take the skill names out of the CLAUDE.md template, and finish dropping the slogan.

  The published `CLAUDE.md` is a template adopters copy wholesale into their own
  `~/.claude/CLAUDE.md`. Its §14 tells them: "list only what the reader can actually run —
  naming a skill they don't have costs them context and teaches them to distrust the rest of
  the list." The file then broke that rule five times in its own numbered sections, naming six
  skills from this collection inside rules the adopter is meant to run, each hedged "(in this
  repo)". Copy the file without installing the collection and five of your operating rules
  point at things that don't exist.

  - §0 and §11 named `im-up` / `im-down` while describing the session load and the checkpoint
    write. The rule that actually matters there is that the two are one mechanism in two
    halves, so the sections now say that instead.
  - §1 named `skill-necessity-gate`. It now states the test itself: settle whether something
    should be a skill at all before authoring one, because a skill that fails that question
    still taxes context every session.
  - §4 named `downstream-instruction-framing`, `parallel-review-disposition-schema` and
    `subagent-research-reliability` in three bullets that existed largely to point at them.
    Each bullet now carries its own discipline directly — no blanket "don't re-litigate"
    framing, fix a shared output schema before parallel verifiers run, confirm a research
    subagent's tool grant includes web tools before dispatch because one without them answers
    from memory and reads identically.

  Nothing is lost for a reader who does have the collection: all nine skills are still listed
  under **Companion skills in this repo**, below the horizontal rule, where a heading scopes
  them. The header now says which part of the file is the template and which two sections are
  this repo's worked examples, so the copy boundary is visible rather than inferred.

  `AGENTS.md` picks up the constraint as a repo convention, so a future edit doesn't quietly
  reintroduce it — and notes that `AGENTS.md` itself is under no such restriction, since it is
  never copied anywhere.

  Also corrected: `CLAUDE.md` and `AGENTS.md` each described the template as "the doctrine this
  repo runs on." It is a template the repo publishes; `AGENTS.md` is what governs work inside
  the repo. The README's half of this was fixed when the front page was rewritten.

  Finally, the three remaining sites of the retired "earn its keep" tagline are gone —
  `RETIRED.md` (twice) and the pull request template — which the front-page rewrite had
  deliberately left for a separate pass. The epigraph in `RETIRED.md` keeps its actual claim:
  a list that shrinks when the models improve is the one telling you the truth about which
  skills the model still needs.

- [#89](https://github.com/MrBinnacle/skills/pull/89) [`5d31e9f`](https://github.com/MrBinnacle/skills/commit/5d31e9f8990e623a70fe0b5527c7cdef45e007ba) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - State the true origin tiering on the front page, and derive it from the cards.

  `README.md` said seven of the nine cards exist because something went wrong, twice. Read on 2026-08-13, the nine `EVIDENCE.md` `Origin` fields say six. The ninth card is not in either bucket the page offered: `skill-necessity-gate`'s record calls it a codified research answer, stated plainly, not a scar. `7 + 2 = 9` closed the arithmetic while mis-describing that card — in the sentence explaining why evidence tiers are kept distinct.

  Both passages now state the measured split, 6 `OBSERVED` / 2 `DESIGNED` / 1 `DISTILLED`, and name the third class rather than folding it into one of the other two. The `DESIGNED` vs `OBSERVED` distinction is unchanged; it was the count and the missing tier that were wrong.

  `scripts/validate_scoreboard.py` now derives that tiering from the cards' own `Origin` fields and asserts both README sites, so adding, retiring or re-tiering a card turns the build red instead of leaving the page quietly stale. The vocabulary is closed — an Origin opening with an unrecognised word is refused, not guessed at — and a new poison-control fixture proves the check can fail for its own reason.

- [#126](https://github.com/MrBinnacle/skills/pull/126) [`187c953`](https://github.com/MrBinnacle/skills/commit/187c953a0fa78a0e13a37ffb2997af025652f1e9) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The session-boundary pair's parity contract now covers every shared file, and a missing sibling is reported as not verified instead of passing ([#123](https://github.com/MrBinnacle/skills/issues/123)).

  The suites' `no-drift` assertion guarded three files while eight were byte-identical across `im-down/` and `im-up/` — the packet-format document and all four fixtures sat outside the tuple, so a change to any of them turned no assertion red. The contract now names all eight, the run prints which files it compared (so a future narrowing is visible in output, not only in source), and a contract file absent from either card counts as drift rather than being skipped. On a single-card install the suite reports `parity NOT VERIFIED` and omits `no-drift` from its pass roster, instead of printing a passed check it never ran. Verified by a mutation matrix: one byte appended to each of the eight files in one card only turns both suites red via the parity message naming that file.

- [#156](https://github.com/MrBinnacle/skills/pull/156) [`872cd87`](https://github.com/MrBinnacle/skills/commit/872cd87c5d19205ecc67f159446dc2feb369d568) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Pin every workflow `uses:` to a full 40-hex commit SHA with a trailing version comment.

  Five of six actions rode mutable tags (`actions/checkout@v4`, `actions/setup-python@v5`,
  `actions/github-script@v7`, `lycheeverse/lychee-action@v2`, `pre-commit/action@v3.0.1`). Only
  `actions/setup-node` was already pinned. Each new SHA was verified via `git ls-remote` to be
  the commit its named tag points at, so the workflows run the same action versions they ran
  before. CVE-2025-30066 repointed every `tj-actions/changed-files` tag from v1 to v45 inside a
  24-hour window; a floating tag is not a pin. The gate that will refuse a future floating tag
  is tracked separately.

- [#115](https://github.com/MrBinnacle/skills/pull/115) [`ea7988b`](https://github.com/MrBinnacle/skills/commit/ea7988b5272aa16b4c84d01c4e57ad24ea4485bb) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Give the rotation and harvest pass a repair gate and a stated screen routing, and record two occurrences the pass surfaced.

  **`AGENTS.md` — the pass gains the step it was missing, and states the one it deliberately does not take.** As written, the pass went harvest → reconcile → adjudicate, so it could reach an admission or retirement call having repaired nothing. Two steps are inserted, and their order is a constraint rather than a preference: harvest before repair, because the occurrence tells you what to repair; repair before any screen, because a screen measures the text in front of it.

  Step 3, the **repair gate**. Four stated criteria put a card into repair: a harvested occurrence falsified its own procedure or remedy; its `description` does not name a branch the new evidence added; it asserts library, API or platform behaviour on an undated or stale claim, checked through Context7 and marked unverified when the docs cannot confirm it; or its frontmatter drifted. Repair is skill authoring, so the step stacks `writing-for-agents` and names the levers it must apply — the `description` is a context pointer carrying one trigger per branch, each meaning keeps a single source of truth, no-ops get pruned.

  Step 4, **routing the worth question**, records that the measurement harness is _not_ in this loop and why. The binding constraint on this collection is admission criterion 2, recurrence, not measurement. The harness measures with-and-without lift, a different question, and its record is zero production KEEPs across 26 screens because production skills ceiling at a Null-arm pass rate of 1.00; a ceiling converts to `CUT` only for a transformative-lift skill and otherwise reads `CANT_TELL_YET`. Running the mill over cards that will all ceiling costs a great deal and returns nothing the pass can act on. So the default is no screen, a card stays `UNMEASURED` and says so, and only a candidate carrying a frozen empirical contract — a fixture and a counterfixture — is screened. Two qualify today. Existing verdicts are read read-only; checked 2026-08-23, that store answered "No admissible screens in the store", so no published card's label can currently be sourced from it.

  **Step 2 gains a pointer scan, because no gate performs one.** The four validators check file presence, `EVIDENCE.md` rows, the banner line, links and residue. None reads frontmatter. A card's `description` is the only thing deciding whether it is ever reached, so the collection validates its receipts and not its retrieval surface: a card can hold a perfect evidence record, derive correctly into every count, pass all four gates, and be permanently unreachable.

  **Promotion gains step 2a, frontmatter normalization.** Published cards carry `name` + `description`, plus `disable-model-invocation` where the topology rule calls for it. Candidates carry four dialects: measured 2026-08-23, 12 of 22 held `author` / `version` / `date`, 6 held a `metadata: type:` block over an undeclared vocabulary, 4 held neither. Nothing catches a leftover key on promotion, so the step is the whole enforcement.

  **Two candidate cards repaired, both through the new gate.**

  `router-skill-predicate-gap` records a second occurrence. A router rule shipped the previous day stayed silent on a plain-language request. Its pattern list covered "could use" and not "needs" — this card's original failure mode. And `patterns[0]`, the broadest of four, held a literal backspace where a regex word boundary was meant: in JSON, `\b` is the backspace escape and a word boundary needs `\\b`. That pattern compiled cleanly and matched nothing from the day it shipped. The rule had a test suite stricter than this card asks for, one that refuses any rule carrying no asserting fixture, and it certified the inert pattern anyway because its coverage check is per-rule: all three fixtures landed on the narrower patterns. Measured that day, 33 of 72 patterns were reachable by no fixture. The card's Notes claimed a test suite is what catches a predicate gap; that is necessary and not sufficient, and the Notes now say so. Version 1.1.0.

  `success-test-accepts-any-output` gains rule 4 and its first negative-direction occurrence. Rules 1 through 3 all defend a claim that something happened. The mirror claim — nothing happened — has the same defect and no external state to re-read. A probe harness built during this pass invoked a hook filename with underscores where the file uses hyphens, printed nothing for six prompts including two known-good fixtures, and was one step from being recorded as total predicate failure. Rule 4 requires a known-good positive control in any run whose finding is an absence, and names the tell: a clean sweep of negatives indicts the harness before the subject. The card's claim that `gh` writes API error bodies to stdout was re-checked against the published `gh api` manual, which documents `--silent` but does not specify the error stream; the claim is now marked reproduced-once rather than specified. Version 1.1.0.

  Neither card is promoted. Admission stays default-refuse and is the maintainer's call.

- [#125](https://github.com/MrBinnacle/skills/pull/125) [`73a779c`](https://github.com/MrBinnacle/skills/commit/73a779c20d8098e8b65dee901d3d967d8b20536f) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The session-boundary producer now refuses a packet made before this session's close commit ([#122](https://github.com/MrBinnacle/skills/issues/122)).

  `validate_close_commit` established that `HEAD` is _a_ close commit, not _this_ session's — a session that committed nothing still sat on the previous close and passed, which is exactly the shape that produces a packet the receiver rejects as stale at the next open. The docstring named its own revisit condition: consult the packet directory for an already-claimed `HEAD`. That condition is now satisfied. A new `validate_unclaimed_head` check walks the configured `packet_dir` newest-first to the first prior packet that parses and records a head, and refuses production when the current `HEAD` equals that recorded `repository.head`, naming both in the message. Walking past unreadable files matters: a stray `README.md` sorts after digit-led timestamp names, so taking the raw filename maximum would let one stray file disable the guard silently and permanently. The existing marker check stays; each refuses a case the other cannot see.

  The check degrades to the previous behaviour when there is nothing to compare against — an empty packet directory, a malformed newest packet, or a manifest without a recorded head — so a fresh clone can still produce its first packet. This limit is real and smaller than the hole it closes, and is stated in the docstring. Both cards move together: `validate_packet.py` and `test_validate_packet.py` are byte-identical across `im-down/` and `im-up/`, enforced by the suites' parity assertion.

- [#131](https://github.com/MrBinnacle/skills/pull/131) [`73aabcf`](https://github.com/MrBinnacle/skills/commit/73aabcf1e9622a56b45f7d6fee9e64631d48fccb) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The rotation-and-harvest procedure now describes the gates that actually run.

  `AGENTS.md` § "The rotation and harvest pass" is written so a cold session can execute the whole pass from this repository. Between 2026-08-23 and 2026-08-24 the repository grew three validators, a third contract row on every published `EVIDENCE.md`, a second direction on the occasions check, and an eight-file parity contract on the session-boundary pair. The procedure recorded none of them. It still said "four validators", still named two contract rows, still listed a five-item gate set, and still described the occasions check in one direction. Nothing in CI reads prose, so all four drifts were invisible and none was self-detected.

  The consequence was specific, not cosmetic. A cold session running the pass as written would have shipped a pull request that CI reds on three gates the procedure never told it to run, and a promotion authored against the procedure would have been missing the `Dispatches recorded` row that `validate_card_files.py` requires.

  Four corrections, each verified against the code rather than against the prose it replaces:

  - **Contract rows: two to three.** `Dispatches recorded` is in `REQUIRED_EVIDENCE_ROWS`. Its checked form is stated — a positive integer or the exact phrase `No recorded dispatch`, plus a `measured <date>` clause — together with why a numeral zero is refused: two cards fire through hook mechanisms the platform counter cannot observe, and a figure the counter cannot see must not be published as "unused". The section now also states plainly that a dispatch is not an occasion.
  - **The occasions check runs in both directions.** "Recording a new occurrence" described only the rule that stops a count rising without a record. It now also states the rule that stops a record sitting uncounted, the term-of-art trigger that scopes it, the `co-occurrences` exclusion, and the instruction to reword a non-occurrence line rather than cite its date to silence the check.
  - **The gate set is a table of all seven validators and all seven suites**, each with the change a pass most often breaks in it, and it carries the command that re-derives the list from the workflow files. The instruction is to run all seven rather than the ones the pass believes it touched, on the same reasoning the reconciliation step already gives for walking the consequence chain. The parity contract is stated with its failure mode: the suite reports parity NOT VERIFIED and still exits 0, so CI greps the roster for `, no-drift` and a reader must do the same.
  - **Step 2's validator count is corrected, and its load-bearing claim is sharpened rather than dropped.** One validator now parses frontmatter, but only the `name` key, and only to catch a corpus whose `skill_name` drifted. No validator reads a card's `description`. The count rising from four to seven is exactly the change that invites a reader to assume the gates have grown to cover retrieval; the text now says they have not.

  Step 7 no longer fixes who presses merge, which is the maintainer's to hold or delegate and was stated as neither. It fixes the gates, which hold either way: CI green, and the PR head SHA matching the branch ref — with the incident that makes the second gate load-bearing, where a PR merged mid-push froze its head while `gh pr checks` reported green for the older SHA. Publication is named as a separate authority that does not move: release tags, published assets, the social preview, the About settings.

  A cross-family review of the above found eight further defects, and they are fixed here rather than deferred. Every one is the same class the change set out to close — prose describing a check the code does not perform:

  - **The re-derivation command could not see three of its own gates.** It was scoped to `scripts/`, and both session-boundary parity suites and the stale-packet poison control live under `skills/engineering/im-{down,up}/`. A session that ran the grep to confirm the roster was complete got a clean confirmation with those three unrun. The command is now `grep -rnE 'python3? +[^ ]*(validate_|test_)' .github/workflows/`, which returns all thirty-four invocations, and the three off-`scripts/` gates are named with the exact commands that run them. The instruction "read the roster line, not the exit status" was unexecutable before, because no roster line had been produced.
  - **Two gate-table cells described checks that do not exist.** `validate_skill_formats.py` was credited with "size limits"; it enforces an extension vocabulary (`.md`, `.txt`, `.py`, `.json`) and a bytecode-source rule, and no size check exists anywhere in it. `validate_voice_provenance.py` was credited with "prose register on edited surfaces"; its scope is quotations inside `BRAND.md` section `## Voice`, so no `SKILL.md` or README edit can red it. Both cells now state what the script does.
  - **The occurrence pattern's exclusion was stated backwards.** The lookbehind `(?<![\w-])` excludes a _preceding_ hyphen only. `co-occurrences` and `re-occurrence` are safe; `occurrence-record (2026-08-24)` trips the check. A writer told that hyphenated compounds are excluded would have been reddened having been told the opposite. Both directions of the check are also now stated to scan `card.rglob("*.md")` and nothing else, so a dated occurrence in a `.py`, `.txt` or `.json` file is invisible to the guard in both directions.
  - **"Pass all four gates" still stood seven lines below its own correction to seven.** Pre-existing, inside the paragraph this change rewrites, which is the drift class the change exists to eliminate.
  - **The unobservable-card branch over-claimed and over-reached.** It said a card's absence from the dispatch log is "not evidence about retrieval OR about worth". The counter does observe the model-invocation path, and a zero there is weak but real evidence the description was never picked; it is blind to the enforcing path only. The claim is now "not dispositive about retrieval". Separately, the branch ordering foreclosed too much: branch 1 disqualifies a card from branch 3 (insurance) only. A hook-fired card has its own retrieval defect — the trap occurred and the hook did not fire — detectable from the session records without the counter, and stopping at branch 1 lost it.
  - **The two cards filed as unobservable are not equally evidenced, and the branch now says so.** `git-pull-rebase-trap` has a dedicated PreToolUse guard with a test beside it. `github-pages-deploy-verification` has no dedicated guard, only a prompt-router nudge — and a nudge is not a hook firing, because a model that acts on a nudge calls the Skill tool, which the counter _would_ see. For that card the absence is equally consistent with the nudge never firing and with it firing and being ignored. The rule added: do not file a card in this branch on a router nudge alone.
  - **One scheduled gate was absent from the procedure entirely.** `conformance-schedule.yml` runs an Outgrown-rotation guard that fails the scheduled run if the published card count exceeds 40 or equals zero. It is a rotation tripwire and belongs in the rotation section. Measured 2026-08-24 the count is 15, so it cannot fire today.

  All seven validators, all seven suites, both parity suites and the poison control were run against this change. Both parity suites print `, no-drift`; the poison control exits non-zero and prints `REJECTED`. The parity and poison commands documented here are the ones that were run, not the ones that were expected to work.

  _Revisit if:_ a validator is added or removed, or a gate is added outside `.github/workflows/`. The table dates itself the moment the roster changes, which is why the command that re-derives it sits beside it — and that command is only as good as its scope, which is the defect this review caught.

- [#16](https://github.com/MrBinnacle/skills/pull/16) [`b07d377`](https://github.com/MrBinnacle/skills/commit/b07d3773c2862c4b0fd273b074f550371522ce99) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Rewrite the README's reference section so each skill says what it actually does.

  Every entry described the problem the skill addresses or the principle behind it, and none
  described the behaviour. "Structured wrap-up at phase boundaries" does not tell a reader
  whether the skill runs tests, prints a list, or refuses to continue — so a visitor could not
  tell what they would get by installing it.

  Each of the nine entries now states three things in order: when it fires, what it does step by
  step, and what the reader is holding when it finishes. Concrete detail — the config file a
  skill reads, the script it runs, the check that has to pass before it will sign off, the exact
  condition that makes it reject — is drawn from each `SKILL.md`, not summarised from the
  section it replaces.

  Two smaller fixes ride along. The list voice was clipped noun-stacks with a bolted-on audience
  tag on all nine entries, sitting directly beneath ordinary prose; the entries are now written
  the way the rest of the page is. And the ordering is now broadest-reach first within each
  group, narrowing to the specialist cases, with the sentence that states the ordering rule
  rewritten to match — the page previously described an order it was not using.

- [#14](https://github.com/MrBinnacle/skills/pull/14) [`bd66a9b`](https://github.com/MrBinnacle/skills/commit/bd66a9ba763eefc277077fde803e59864320c778) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Reconcile the README and the evidence records after the `im-down`/`im-up` pair was added.

  The pair was bolted on rather than folded in, which left the collection saying several things
  that were not true:

  - The two new records used a different schema from the other seven (a bullet list against the
    documented table), so the README's "The receipts, explained" section described 7 of 9 receipts.
    Both are now on the schema `AGENTS.md` documents. `Promotion blocker` — a term used nowhere
    else in the repo — folds into `Screen result` as the registered screen task; `Fixture classes`
    folds into `Validated against`.
  - All seven original records opened with a pointer to a README section called "Evidence records",
    which does not exist. The section is "The receipts, explained". Nine pointers repointed.
  - The four failure modes explained 7 of 9 skills. `im-up` now sits under [#1](https://github.com/MrBinnacle/skills/issues/1) (green lights you
    didn't earn) and `im-down` under [#3](https://github.com/MrBinnacle/skills/issues/3) (momentum past the finish line), placed by the failure each
    one actually answers.
  - The README said every skill exists because something went wrong. That was false for two of
    them: the session-boundary pair was built deliberately. Records now carry a `DESIGNED` origin
    with dates instead of an `OBSERVED` one, and the README says so plainly.
  - `im-up`'s record said four fixture classes; nine is the measured figure. Corrected.

  Both records now also carry what they were missing: the adversarial review by reproduction that
  found and closed four verification holes, and the CI coverage on Linux and Windows.

  README moves to the first person throughout.

- [#61](https://github.com/MrBinnacle/skills/pull/61) [`1363b15`](https://github.com/MrBinnacle/skills/commit/1363b15ec0f339f33debaa2fb2f65473150821e9) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `im-down`: enforce the close-before-packet order instead of documenting it.

  A session close is two commands in a fixed order — the durable close commits, moving `HEAD`, and only then may the packet record `HEAD`. Reversed, the close moves `HEAD` out from under a packet that already recorded it, and the receiver rejects that packet as stale in the _next_ session. The skill's `gotchas.md` carried this as `[ANTICIPATED]`; it has now been observed twice in a project that had already written the order into an always-loaded file.

  Prose cannot hold the constraint, because whoever types the second command cannot see the effect of the first. So the requirement is now declarable: a config carrying `"close_commit": { "contains": "RITUAL:" }` makes produce mode refuse a packet whose `HEAD` commit message lacks that marker, and name the repair. Projects that declare no `close_commit` are unaffected.

  The key is `contains`, not `pattern`, because it is a literal substring test — named `pattern`, a project would reasonably write `"^RITUAL:"` and get a check that matches nothing and refuses every packet.

  The stale-HEAD check is untouched and still does its own job. `close_commit` establishes that the close happened, not that nothing follows it — and not that the close is _this_ session's, which is recorded as a known limit in `gotchas.md`.

  `duplication_case()` now guards all three files the pair ships in common, not just `validate_packet.py` — `test_validate_packet.py` and `CONFIG.example.json` were byte-identical across `im-down`/`im-up` too, with nothing catching a divergence.

- [#73](https://github.com/MrBinnacle/skills/pull/73) [`d63f98d`](https://github.com/MrBinnacle/skills/commit/d63f98db64a3101140786f26c440fd89e5fe16da) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Correct downstream instruction framing to test evidence access per decision, keep decision
  authority explicit, and reserve revisit clauses for outcomes that new evidence can change.

- [#159](https://github.com/MrBinnacle/skills/pull/159) [`56ed7e5`](https://github.com/MrBinnacle/skills/commit/56ed7e52daf39628cfbdd0aa6900d417379c3702) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Recompute the front page's stated disposition counts from the record it links.

  The README's "Admission method" paragraph restates what the S295 disposition found: how many cards it triaged, how many it stood, how many it called thin, and how many it called ceiling-likely. Those four counts were hand-maintained prose -- the same shape that left the origin tiering claiming seven when the records read six (2026-08-15), only this count was never re-derived at all.

  `scripts/validate_disposition_counts.py` recomputes each stated count from the one record the page links -- the disposition record's `## Verdicts` table -- and refuses on disagreement, naming the count and both values. The verdict vocabulary is closed (`STANDS`, `RECURRENCE-THIN`, `CEILING-LIKELY`), so an unknown verdict is refused rather than miscounted, the same refusal discipline the measured and origin counts use. Stating a count stays optional (the ruling that retired the banner and origin tallies); a count the page does state must agree with the record.

  The expected value is derived from the tree, never written into the check or its test. A number-word vocabulary (the same pattern `test_release_model_disclosure` uses) parses `nine`, `two`, `six`, `one` off the page; the record's own rows are counted by category. A poison control mutates a copy of the record so a disagreeing page is rejected for that reason, naming the count and both values.

- [#92](https://github.com/MrBinnacle/skills/pull/92) [`9aaf5c9`](https://github.com/MrBinnacle/skills/commit/9aaf5c9b941739677d54428608637de9d52193d6) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Record the one controlled screen that has actually run, and stop the front page saying none has.

  `git-pull-rebase-trap`'s `EVIDENCE.md` said `Screen result | UNMEASURED`. The harness screened that card on 2026-07-21 against the screen the card itself registers, kept the trial store, and published a receipt (`docs/sers/receipts/reclass-git-pull-rebase-trap.json`) carrying `CANT_TELL_YET` at p0 = 1.00 on a 3/3 bare arm. `UNMEASURED` asserts "never looked", and that was the wrong thing to assert.

  The record now says what happened and what it is worth. `CANT_TELL_YET` here is a statement about the instrument, not the card: a transformative-lift screen asks whether a stock agent fails unaided, so an above-bar bare arm means the trap did not come up in those three runs — not that the skill has no value. Two limits are stated with the number rather than left for a reader to discover: the screen predates this card's 2026-08-12 edit, and only the Null arm ever ran, so the card's own text was never an input to the result. `Paired verdict` stays `UNMEASURED`, because no Full arm has ever run.

  `README.md` claimed in two registers that the controlled fields are empty — once as the open question and once in "What this isn't" ("the controlled fields are empty and I am not going to dress that up"). Both are now true statements about one measured card and eight unmeasured ones. The page's own neighbouring paragraph had predicted this exact failure: a front-page claim that every record is empty goes false the day any skill ships a controlled result, and silently. It went false, and the roll-up did not notice — the scoreboard `measured` count is derived from the controlled fields, so it moved 0 → 1 across all five sites the moment the record was corrected. That derivation is what caught it here.

- [#145](https://github.com/MrBinnacle/skills/pull/145) [`61fd40b`](https://github.com/MrBinnacle/skills/commit/61fd40baae2147ef032d14ae76d7afbc323198e5) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Record what a release of this collection is, and what its version number promises.

  Until now a release delivered nothing. Both documented install routes track `main`, the package
  is private and has never been published to a registry, and `CHANGELOG.md` stated the position
  outright: tags and the changelog are _"informational — a reading aid, not a pin."_ `v1.2.0` sat
  in `package.json` and the changelog while `git tag` stopped at `v1.1`, with 76 commits
  accumulated past it.

  `docs/adr/0002-a-release-is-a-delivery-event.md` records the decision that a release is the act
  of delivering changed cards to installed users, the mechanism that makes it one — a `version`
  on each plugin entry, which the platform documentation says is what stops users receiving every
  commit — the two rejected alternatives, and the consequences that are now owed.

  The same ADR makes the declaration Semantic Versioning requires and this repository had never
  made. **The declared surface is the install path and the card format. The card set is not part
  of it**, so admitting or retiring a card is a minor change. The narrow reading is deliberate:
  under the wide one, every retirement is a breaking change, and a collection whose stated purpose
  is to retire cards on evidence would either inflate its major number until it meant nothing or
  acquire a standing reason not to retire.

  `CONTEXT.md` gains the two terms this fixes in place — **Release** and **Declared surface** —
  each with the words it displaces.

  This changeset is a patch by the rule the ADR itself declares: no card changed, and the install
  path did not move.

  Nothing is implemented here. The manifest `version` fields, the generator that derives them from
  `package.json` rather than duplicating them by hand, and the pre-publication gate are each named
  in the ADR's consequences as owed work.

- [#118](https://github.com/MrBinnacle/skills/pull/118) [`1144b4d`](https://github.com/MrBinnacle/skills/commit/1144b4dd7a5961572d3b87549096a18edcc14e3e) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Record a second, independent occurrence of the return-channel failure, and answer admission criterion 2 for the `subagent-research-reliability` patch staged in `_quarantine/`.

  The rotation pass exists to collect evidence that accrues faster than anyone records it. This pass produced one countable occasion, and it happened inside the pass itself.

  **What happened.** On 2026-08-24 the pass dispatched four `reader` subagents to extract origin text from 25 skill cards. The dispatch named no return channel; each prompt ended `Your final message IS the data`. A subagent's plain text is a dead letter — the main session never receives it. Four idle notifications arrived carrying no content, and no extract reached the session. The extraction was abandoned and redone by a mechanical script over the same 25 cards.

  **Why it counts.** The staged patch documents its origin as S026 of a private linter project, 2026-08-18/19: three `Explore` scouts dispatched with no return channel named, four idle notifications carrying no content. The 2026-08-24 occurrence is a different repository, a different agent type, and a different task, six days later. The four agents in one dispatch are one occasion, not four — `ADMISSION.md` criterion 2 refuses fan-out from a single run.

  **The discipline that would have caught it was staged, not live.** `grep -c "dead letter"` returns `0` against the promoted card and `3` against the candidate's `SKILL.md`. `Check 0` is the patch. The promoted skill was installed and active throughout and carries no such check, so the failure recurred in exactly the gap the patch closes.

  **One narrowing the new occurrence adds, which the origin could not.** `Check 0` offers two return routes so that one failing is survivable. Occurrence 1 recovered with `SendMessage` **plus** one authorised absolute path. Occurrence 2 used `SendMessage` alone — all four agents were re-instructed with the output contract restated verbatim, each woke, and each emitted a second idle notification carrying no content. Nothing was recovered. On this evidence the file at a named path is the load-bearing route and `SendMessage` is not a substitute for it. Route 2 was not exercised alone, so its standalone sufficiency remains untested and is not claimed.

  **What this does and does not license.** Criterion 2 is answered for the `Check 0` branch, and criterion 2 was the standing blocker on every candidate in `_quarantine/`. It is the only criterion this pass measured. Criteria 1, 3 and 4 are untouched. The candidate still carries no `EVIDENCE.md` and has not been through the frontmatter normalization in `AGENTS.md` step 2a, so this records evidence rather than proposing a promotion.

  No published card changed. No count on any published card moved. The published tree is unmodified by this pull request.

- [#127](https://github.com/MrBinnacle/skills/pull/127) [`78ecc0f`](https://github.com/MrBinnacle/skills/commit/78ecc0f04a2962ea6689d850a03fc25660c83ec1) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - The card-contract checker now verifies the card against the occasions row, closing the undercount direction ([#105](https://github.com/MrBinnacle/skills/issues/105)).

  The checker enforced four properties of the `Occasions counted` row — integer opening, count-equals-citations, corroboration of every cited date, and the recurrence-thin label in both directions — and every one took the row as subject and the card as reference. A newly recorded occurrence the row failed to cite passed green: the undercount direction had no check. The new reverse direction scans the card's corroborating text (the same haystack the forward check uses, row excised) and refuses any dated occurrence record the row does not cite, naming the uncited date.

  The scope rule was settled by measurement, not argument: a full-haystack demand flags all nine published cards on dates that are demonstrably not occurrences (screen dates, methodology pins, verification dates, validation-genre entries), so the rule is about how an occurrence is recorded — a line carrying both a date and the word "occurrence" is an occurrence record. Measured zero uncited occurrence-marked lines across the live nine, so the check passes the tree today and enforces freshness on the recording convention going forward. The gotchas-only scan the issue body proposed was not built — it would have turned two healthy cards red whose counts rest on sibling-row records, and a regression fixture now protects exactly that shape.

- [#119](https://github.com/MrBinnacle/skills/pull/119) [`02b66ed`](https://github.com/MrBinnacle/skills/commit/02b66ed1ee101132f9a95c11ca57fb53c148bbf7) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Test `Check 0` against its own claim, and confirm the redundancy it prescribes is load-bearing.

  PR [#118](https://github.com/MrBinnacle/skills/issues/118) recorded a second occurrence of the return-channel failure and stated one limit explicitly: route 2's standalone sufficiency was untested and not claimed. It has now been tested against the same four agents in the same session.

  ## The result

  | agent | route 2 (named file)                     | route 1 (message)           | outcome                                     |
  | ----- | ---------------------------------------- | --------------------------- | ------------------------------------------- |
  | A     | 6 of 6 blocks, 10,869 bytes              | —                           | complete via route 2                        |
  | B     | 7 of 7 blocks, 20,500 bytes              | completion summary          | complete via route 2, signalled via route 1 |
  | C     | blocked by the host's own guard, 0 bytes | 6 of 6 blocks, full content | complete via route 1 fallback               |
  | D     | never given a channel                    | —                           | never delivered                             |

  **With no channel named: 0 of 4 agents delivered**, across three rounds and nine idle notifications carrying no content. **With a channel named: 3 of 3 delivered.** Agent D is a natural control — the only one never given a channel and the only one that never delivered.

  The returns were substantive. One block quotes a card's origin paragraph verbatim, names the section heading it sits under, and lists the distinctive literals requested. The agents had done the work throughout; none of it could reach the session until a channel existed to carry it.

  ## Route 2 has two failure modes, and neither is the agent's fault

  **It has no completion marker.** An earlier revision of this record reported one return as incomplete — "five blocks where seven were asked for". That was wrong: the file was read while the agent was still writing it, 5 blocks at sampling and 7 when finished. `Check 0` names a path but never says how the reader knows the write finished. A partially-written file reads as a complete short answer and nothing distinguishes the two.

  **The host's tooling policy can forbid the write.** Agent C's file stayed at 0 bytes because a `PreToolUse` Bash guard on this machine refuses prose authored into a `.md` file through a heredoc — correctly, since that mechanism is known to fail here. The agent fell back to route 1 and returned everything in the message body.

  ## What the evidence actually establishes

  This finding moved three times as evidence arrived, and the movement is recorded rather than smoothed over. First reading: route 2 is sufficient and route 1 is not. Second: the routes are not redundancy, the file carries payload and the message carries completion. **Current reading, on the full evidence: the check's redundancy framing is correct, and the reason is sharper than the check states** — the two routes fail for unrelated causes, so one failing genuinely is survivable. Agent C is the proof.

  **The load-bearing instruction is to name a payload channel at all.** Which one mattered less than that one existed.

  ## Two additions `Check 0` would benefit from

  1. A completion contract — a signal when the write is done, with an unsignalled file treated as still in flight.
  2. Name the writing tool, not just the path, so the agent does not reach for a mechanism the host blocks.

  Neither edit is made here. Changing the check is a change to the card's procedure and belongs in its own reviewable diff.

  No published card changed. No count moved. The published tree is unmodified by this pull request.

- [#47](https://github.com/MrBinnacle/skills/pull/47) [`b24b64c`](https://github.com/MrBinnacle/skills/commit/b24b64c9bbbe2a1f52d96e3ced722bb153b47ada) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Add a scoreboard validator that refuses front-page count drift and admission-policy version drift.

  The kept / retired / turned-away numbers are a conservation claim on the banner and README alt. A partial retirement edit could leave them wrong with nothing red. `scripts/validate_scoreboard.py` derives the three counts from the skill tree and `RETIRED.md`, asserts all five scoreboard sites, and checks the gate card's normative-status version against `ADMISSION.md`. It joins the existing `validator` job with poison-control fixtures, and emits ASCII-only `PASS:` / `REJECTED:` lines so the Windows matrix cell stays honest.

  `ADMISSION.md` now declares its version in exactly one place. The other two occurrences became prose that references the declaration instead of restating the string, and the validator refuses both a missing declaration and a second one. Fewer declaration sites is a stronger guarantee than a smarter checker: with one site a partial bump cannot be expressed, so it cannot be missed.

- [#86](https://github.com/MrBinnacle/skills/pull/86) [`532ede0`](https://github.com/MrBinnacle/skills/commit/532ede07ebd48a56db75160bfd2a47dc9e20f56f) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `SECURITY.md` and `README.md` stop claiming that a skill is a plain-text markdown file, and say
  what this repository actually ships.

  The claim was false as published. `SECURITY.md` opened with _"A skill is a plain-text markdown
  file. Installing one: executes **nothing** on your machine"_ while five tracked `.py` files sit
  inside `skills/engineering/im-{down,up}/`, and both cards' `SKILL.md` instruct the agent to run
  them. The README repeated it.

  The replacement separates installation from execution, which is the distinction the old sentence
  collapsed: nothing runs at install time, and a script runs when the skill runs, subject to the
  host's permissions. It also restores the audit instruction. That last part is the actual repair —
  the old sentence was worse than inaccurate because it told a reader there was nothing to audit,
  so it cost them the review the platform's own guidance asks for.

  A new commitment 3 states that any code a skill ships is readable source, names the four permitted
  formats plus the conditional bytecode rule, and carries the check a reader runs against their own
  installed copy.

  Two claims elsewhere in the same files were contradicted by admitting scripts and are corrected
  here rather than left standing: commitment 1's _few minutes end to end_ bar, which `im-down`'s 627
  lines of Python fail, and the README's definitional _a skill is a small markdown file_. Commitment
  3 also no longer says a shipped script is invoked only by the skill's own instructions — the two
  test suites are run by CI and no skill invokes them, and a reader auditing the folder will find
  them.

  The reader-side command was found to be strictly weaker than the gate it reproduces: a bare
  `-path '*/__pycache__/*.pyc'` matches at any depth, so a payload nested one level inside
  `__pycache__` was skipped by step 1 and waved through by step 2, on a tree CI rejects. Both steps
  in `scripts/validate_skill_formats.py` and `scripts/check-installed-skills.sh` are now anchored to
  one level, with a regression case running both instruments over that tree and requiring the same
  verdict. The command's target is no longer a hardcoded `~/.claude/skills/<name>`, because
  `npx skills add` installs project-locally unless `--global` is passed.

  The commitment says CI **detects** violations, not that it prevents them. `main` has no required
  status checks, so a nonzero exit is a signal rather than a gate. Publishing the stronger verb
  against the weaker mechanism would have reintroduced this effort's own defect inside the sentence
  written to remove it.

- [#77](https://github.com/MrBinnacle/skills/pull/77) [`f27673e`](https://github.com/MrBinnacle/skills/commit/f27673ec86ab9c423036e2d322a3c605ac595915) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Add the skill-folder format gate, plus the command a reader runs on their own copy.

  `SECURITY.md` is about to commit to a closed vocabulary: every file inside a skill folder is `.md`, `.txt`, `.py` or `.json`. `scripts/validate_skill_formats.py` is the check behind that sentence. It walks and evaluates a predicate per file, with no per-file allowlist anywhere in it, so a new violating file turns the run red with nobody remembering to update a list. It discovers skill folders by the presence of `SKILL.md` — the marker the installer keys on — rather than by the literal path `skills/**`, which brings the fixture trees under `scripts/fixtures/` inside the guarded set by construction. All violations are listed, not just the first. The walk follows symlinks, because installs are symlinked and a walk that does not follow them skips the files it exists to guard.

  Compiled Python is admitted only when the source it derives from sits beside it: `__pycache__/mod.*.pyc` passes if and only if `mod.py` is in the parent directory. A skill that ships a script leaves bytecode behind the first time it runs, and blanket-skipping `__pycache__` would answer that while carving out a directory the check never opens. A payload at `__pycache__/evil.pyc` has no `evil.py`, so it fails.

  A co-located gate makes the claim maintainable, not verifiable — one commit can add a violating file and widen the vocabulary in the same diff, and green CI is invisible to a reader anyway. So it ships paired with `scripts/check-installed-skills.sh`, the same check aimed at an installed copy. The two `find` commands in it are generated from the same suffix tuple the walker enforces and are asserted identical by the suite, so the published text cannot drift from the predicate.

  `scripts/test_validate_skill_formats.py` builds every rejection case as a real tree and runs the real entrypoint: a planted `.sh`, bytecode with no source, an extensionless file, a violating file in a `SKILL.md` folder outside `skills/`, and a root with no skill folders at all. Two of those also run as visible poison-control steps in the `validator` job.

  **This detects violations. It does not prevent them.** `main` has no branch protection and no required checks, so a nonzero exit here is a signal, not a gate.

- [#143](https://github.com/MrBinnacle/skills/pull/143) [`16c0d58`](https://github.com/MrBinnacle/skills/commit/16c0d58b873e59eae5a595ce770cbcc9026b331e) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Add the in-skill skill-invocation phrasing convention to the authoring conventions.

  Operator-lodged 2026-08-24, from Matt Pocock's same-day guidance, verbatim: _"the best
  phrase I've found to invoke a skill from within another skill is: 'Call the Skill tool
  with `skill-name`.'"_ The convention: any skill card whose instructions invoke another
  skill writes that exact phrase, naming the tool and its argument, rather than "run X" or
  "use X" — a bare verb leaves the invocation to the reader's inference. No published card
  currently instructs a skill invocation (verified by grep before this change), so this
  lands as a convention for future cards rather than an edit to existing ones.

- [#93](https://github.com/MrBinnacle/skills/pull/93) [`656f4e6`](https://github.com/MrBinnacle/skills/commit/656f4e60ba6934e35a87b0166d5e03797c2f9796) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - State the standing obligations a published card owes, and re-check them on a clock.

  The collection had an entry gate and no stated standing obligations, so every post-admission breach to date was found by someone reading. `SECURITY.md` gains a versioned **Standing obligations** section — `conformance v1`, declared in exactly one place, with the admission policy's bump rule in substance: a material change to the obligations or to what counts as meeting one bumps the version, editorial changes do not. It is a section rather than a new root file because the strongest argument for a root policy file was O5, and O5 is precisely the obligation this repository cannot machine-check.

  Six obligations, each stated as what it is. O1 declared formats only, O2 no fetch-and-execute, O3 shipped scripts named in `SKILL.md`, O4 `EVIDENCE.md` present with all controlled fields, O5 controlled fields not contradicting a published receipt, O6 scoreboard lockstep. Two commitments are listed as attested and not checked rather than left to look machine-checked: the few-minutes readability bar names no number deliberately, and no-secrets-handling is a semantic property of English that word-matching gets backwards — a card telling the agent to _refuse_ when a secret may be present scans identically to one that mishandles secrets. Commitment 5 is re-homed as a claim about the distribution channel, because no file in the tree can witness that nothing self-updates; the tree is the thing that would be updated.

  **O5 is checked on the maintainer's clock and is never promised as a CI check.** The measurement store is private, so there is nothing here to compare a controlled field against. The sweep reports it `CANNOT-CHECK` on every card by construction, and a test asserts it can never go green from inside this repository — a false promise of a check that never ran is worse than the absence.

  `scripts/validate_conformance.py` runs the six over the published tree and reports `PASS` / `FAIL` / `CANNOT-CHECK` per card. `CANNOT-CHECK` is a separate count that is never folded into the pass total, and the green line says how many cells went unverified. The obligations come from a structured list rather than from substring-matching the published sentences: the prototype this is promoted from did the latter and the hard-wrapped prose turned two conforming cards red. Prose and check are instead held together by a test asserting the section and the list state the same identifiers in the same order — removing one bullet from `SECURITY.md` turns the suite red. The format vocabulary is the existing gate's predicate, called rather than restated; the controlled-field names are the scoreboard validator's; an obligation with no registered check is refused at import.

  `.github/workflows/conformance-schedule.yml` re-runs the sweep weekly. The gap the change-triggered validators never covered is between merges, and a check that never fires is indistinguishable from one that cannot: the run therefore watches itself, filing one labelled issue when the RUN fails and closing it on the next success. It is deliberately not a required check — `main` has no branch protection, and a spurious red would train a sole maintainer to bypass rather than to look. **The schedule ships as a pre-registered trial: if by 2026-11-07 it has caught nothing the pull-request checks missed, it is retired against that criterion rather than kept as ceremony.** The remaining failure mode is social and is named rather than solved — the maintainer can learn to close the issue unread, and nothing here prevents that.

  Two poison controls run in both workflows, and both must fail. A card shipping a script its `SKILL.md` never names is the historical breach shape, and it is the one obligation with a demonstrated rejection. A planted undeclared format must turn the sweep red through the delegated format gate, so the delegation cannot be decorative.

  Per-card `Conformed-under:` fields are deliberately not used at this edition. With one maintainer authoring both policy and cards, a stale value today would mean "nothing was edited", which is not the drift signal the field exists to carry; it arrives with the first version bump. `ADMISSION.md` does not bump — entry and staying are different contracts on different cadences, and a v2 whose questions did not change trains readers to ignore bumps.

- [#113](https://github.com/MrBinnacle/skills/pull/113) [`b477d55`](https://github.com/MrBinnacle/skills/commit/b477d558c80c3b30244c979056314a90c3905816) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - State the rotation and harvest pass in AGENTS.md, from the first executed run (2026-08-23).

  The maintainer commissioned a capability that fires on a plain-language request — "the
  skills repo could use some TLC" — and performs a rotation and harvest pass over this
  collection. The ruling on where it lives: the repo carries the weight, so a cold session
  can run the pass from this file alone; the maintainer's private trigger skill only names
  the evidence locations and points here. The new section states the pass — harvest first,
  the authority table, five steps each with a completion criterion, and three hard stops the
  first executed pass hit for real (the closed screen vocabulary, relative links across tree
  moves, the de-personalization gate firing on raw incident notes). Recurrence recording and
  retirement stay in their existing sections; the pass points at them rather than restating
  them.

- [#107](https://github.com/MrBinnacle/skills/pull/107) [`b27bb96`](https://github.com/MrBinnacle/skills/commit/b27bb96bbb779345db89729cda34dcd307bc6c34) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Extend the glossary with the scoreboard-state vocabulary and two cross-repo false friends, and name `CONTEXT.md` the vocabulary of record in `AGENTS.md`.

  `CONTEXT.md` gains: **Scoreboard states** (the four validator-enforced admission-side counts), **Admitted** (in the collection; says nothing about measurement), and **Admissible (card)** (the four admission criteria — distinct from the measurement instrument's _evidence admissibility_). The operative Avoid-note: "kept" is never an admission label, because `KEEP` is the measurement verdict word and rendering admission state in verdict vocabulary implies an admitted card is empirically proven — the confusion the rejection checklist screens for. Found by cross-context domain modeling against the measurement repo's new glossary; the Brand Kit's example social-preview copy carries exactly this collapse, flagged on the brand ticket before any asset was built.

- [#71](https://github.com/MrBinnacle/skills/pull/71) [`cbca4de`](https://github.com/MrBinnacle/skills/commit/cbca4deb881d69382fb17613f587806bb880cb28) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Bound GitHub Pages deploy polling and report distinct timeout, HTTP failure, and stale-content verdicts.

- [#114](https://github.com/MrBinnacle/skills/pull/114) [`2be350b`](https://github.com/MrBinnacle/skills/commit/2be350b8630d6d3cea3f4a8581e47b425fcff517) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Record the retrieval-vs-insurance diagnosis on the two never-invoked cards.

  `git-pull-rebase-trap` and `github-pages-deploy-verification` had never been model-invoked
  across 261 tracked startups. The rotation pass's discriminator ran on 2026-08-23: a corpus
  sweep of the maintainer's three tracked clones found zero trap occurrences outside each
  card's founding incident. Both diagnoses land as dated gotchas entries: insurance, not
  retrieval defect — and for `git-pull-rebase-trap`, partly displaced enforcement, since a
  PreToolUse guard in the maintainer's environment deterministically blocks the founding
  incident's bare `git pull` upstream of any skill retrieval. During verification of that very
  claim, the guard's recorded mention-only false positive reproduced by blocking a `grep`
  whose argument contained the trigger words. Neither card's evidence record changes:
  non-invocation is retrieval evidence, never an occasion count, and both stay consistent
  with their `CANT_TELL_YET` screen shape.

- [#144](https://github.com/MrBinnacle/skills/pull/144) [`cbdd5e1`](https://github.com/MrBinnacle/skills/commit/cbdd5e1fd4c422c48b3d20fcf08d7457cfb23908) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Repair the changeset header that blocked every release, and close the scoping hole that hid it.

  `.changeset/quarantine-starts-shipping.md` declared the package `@mrbinnacle/skills`. The
  workspace package is `mrbinnacle-skills`. The two names do not match, so `changeset version`
  refused to assemble a release plan and exited with `Found changeset quarantine-starts-shipping
for package @mrbinnacle/skills which is not in the workspace`. No release could be cut from
  `main` while that file was present. It arrived on `main` in `f539b47` on 2026-08-24 and was
  still there when this change was written.

  A check for exactly this defect already existed. The comment above it in `tests.yml` names the
  incident that motivated it. That check runs `changeset status --since=origin/main`, and
  `--since` compares the current ref against `origin/main` — so on `main` the compared set is
  empty, the check exits 0, and it reports `NO packages to be bumped`. The gate written to catch
  this class of defect could not see the instance of it sitting in the same directory. CI was
  green on every run.

  The fix is one additional line: an unscoped `changeset status`, which assembles the full
  release plan over every pending changeset and therefore fails on a bad header regardless of
  when it landed. The scoped call stays, because it is the one that catches a bad header on
  arrival in a pull request. The two answer different questions and the repository needs both.

  A poison control ships with it, and it asserts the two calls **disagree**. It commits a
  changeset naming an out-of-workspace package, points a ref at that commit so the poison is
  present in the tree both refs share, then requires the scoped call to exit 0 and the unscoped
  call to exit non-zero with `which is not in the workspace`. If the scoped call ever starts
  failing there, the control no longer reproduces the defect and fails loudly rather than passing
  quietly. The sequence was executed before it shipped: scoped exit 0, unscoped exit 1, message
  matched, working tree restored.

  The control restores with `git reset --soft`, never `--hard`, so a fault in the control cannot
  destroy a working tree.

  Two findings are recorded rather than smoothed over. First, adding a gate after a defect does
  not remove the defect: this check shipped on 2026-08-24 and the changeset it was written for
  survived it by sitting outside the window the gate looks at. Second, a scoped check reports
  success in the vocabulary of a passing run — `NO packages to be bumped` — which reads as
  health rather than as silence about an unexamined set.

- [#85](https://github.com/MrBinnacle/skills/pull/85) [`e7f79a9`](https://github.com/MrBinnacle/skills/commit/e7f79a980f8ec34d680d270705b4f73adb1779e0) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `BRAND.md` stops deriving the owner's voice by reading the shipped front page, and a check fails
  when a voice specimen has no provenance.

  The method was the defect, not the example. The file said its Voice section had been read off the
  shipped surfaces, so it had no way to tell a line the owner wrote from AI copy already sitting on
  the page — and it picked the copy, because generated prose is smoother and reads more like "voice"
  than the real thing. The loop closed inside one session: the README fed `BRAND.md`, `BRAND.md` fed
  the assistant, and the assistant offered the sentence back to its author as the model for how he
  writes.

  The replacement rule: a voice specimen is a line the owner wrote or ratified, cited to
  `VERBATIM.md`. Provenance is a property of the line, and an unmarked shipped surface cannot supply
  it. All five previous specimens cited `README.md`; two of them quoted the block deleted in [#66](https://github.com/MrBinnacle/skills/issues/66) and
  are gone, and the section is now sourced from the record throughout.

  `scripts/validate_voice_provenance.py` checks four mechanical properties: every specimen is
  followed by an explicit `Source:` line; that source names `VERBATIM.md` rather than a shipped
  surface; the quoted text **equals** a recorded line exactly; and the section and date in the
  citation are where that line actually sits.

  Equality rather than containment, because a fragment of a recorded line is not that line —
  selective truncation can invert a sentence while every word is genuine, and a containment check
  would certify it as verbatim. Comparison joins wrapped lines and changes nothing else, so a quote
  may be re-wrapped but not smoothed: deleting a double space or fixing an apostrophe turns the run
  red, because that roughness is the evidence a person typed the line.

  An **inline** quotation in the Voice section is refused rather than checked. That is the shape
  every replaced specimen had — `*"..."*` with the front page named in the surrounding prose — so a
  blockquote-only check would have passed the very file it exists to have caught.

  The check makes no judgement about whether a line sounds like the owner, and does not try. Three
  poison controls run in CI — a specimen sourced from `README.md`, a fabricated quote carrying a
  correct citation, and an inline italic quotation — each asserting the run failed for that reason
  rather than incidentally.

- [#74](https://github.com/MrBinnacle/skills/pull/74) [`9559cc4`](https://github.com/MrBinnacle/skills/commit/9559cc48c59613960268583a166cf9d83ad667c7) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - `git-pull-rebase-trap`: narrow the card's claim to explanation, prevention-by-recipe, and recovery, and publish adopter-owned preventive recipes for Claude Code `PreToolUse` and shell wrappers.

  Both recipes share a required block/pass table, including explicit pull intent, config access, mention-only false positives, and fail-open behavior. The card still ships no executable hook, and its recovery runbook is unchanged.

- [#142](https://github.com/MrBinnacle/skills/pull/142) [`a70fe5c`](https://github.com/MrBinnacle/skills/commit/a70fe5cfc591159b2ece3c1e5a2977bd280626e3) Thanks [@MrBinnacle](https://github.com/MrBinnacle)! - Complete the writing-for-agents body pass on the six cards promoted 2026-08-23.

  The six promotions shipped with rewritten descriptions and normalized frontmatter, and
  their bodies untouched. Measured on 2026-08-24, four of the six exceeded the 5 KB split
  threshold that `AGENTS.md` sets, and three exceeded its ~7 KB ceiling. An earlier partial
  pass on one card had made it larger, not smaller — 8448 to 8736 bytes — which is the
  recorded evidence that commentary without cuts does not pay; that branch was parked rather
  than merged. This change finishes the pass.

  **What changed, per card, with before → after sizes:**

  - `router-skill-predicate-gap` 8736 → 6967 B. The origin incident was told three times
    (trigger bullet, Example, and in full in `gotchas.md`); it is now told once in a
    compressed Example whose full record stays in `gotchas.md`, where the append-only log
    already carried it. The step-1 and step-5 probe loops were the same loop written twice;
    step 5 now runs the step-1 loop with different inputs. The earlier partial pass's three
    genuine fixes (the unrunnable `for p in ...; do ... done` literal made a complete loop,
    the step renumbering, the prohibition rewritten positive) are kept.
  - `success-test-accepts-any-output` 8197 → 7031 B. The 2026-08-17 outage incident appeared
    in a trigger bullet, a rule-1 caveat and the Example; the stringify defect appeared four
    times. Each now has one home: the pattern in its rule, the incident in the Example. The
    dated `gh api` claim-status caveat is compressed but keeps its substance: `--silent` is
    documented, the error stream is not, and the claim rests on a reproduced-once observation.
  - `halt-as-deliverable` 7422 → 5423 B. Steps 2 and 4 ("resist the quiet re-run" / "make it
    loud") stated one instruction from two directions and are merged; the behavioral-economics
    aside folded into that step; one Note that restated a Solution step is cut. The decision
    table and the four-point verification list survive intact.
  - `click-clirunner-env-none-deletes` 6582 → 5866 B. The monkeypatch advice appeared in both
    Fix and Notes; it now lives in Fix. The trailing References section is removed per this
    repository's own cross-reference convention: two of its three links moved inline to their
    moment of need (the testing-module source into Root cause, the monkeypatch reference into
    Fix), and the third — the general CLI-testing guide — is cut as redundant with the more
    specific API-reference link the Notes already carried. The dated signature-verification
    paragraph is compressed without dropping the claim's basis.

  The remaining two promoted cards, `pretooluse-bash-guard-prose-false-positive` (4395 B) and
  `mock-masked-stub-trap` (4156 B), were assessed under the same pass and their bodies left
  unchanged: both are under every threshold and carry no internal duplication worth a diff.

  All six cards' `EVIDENCE.md` standing-cost rows now state exact, dated byte counts — the
  four edited cards because their sizes changed, and the two unchanged cards because their
  rows were stale approximations from before the description rewrites. All seven repository
  validators and the spec validator (`skills-ref` 0.1.5) pass over the edited tree.

  An independent fresh-context review ran twice over the cuts. Round one found four defects,
  all fixed: the compression had deleted a Notes sentence that `gotchas.md` quotes verbatim
  (the "a router rule deserves a test suite" claim — restored); a `§ 1b` pointer in that same
  `gotchas.md` had dangled since this branch's own renumbering (corrected to `§ 2`); the
  link-migration claim in an earlier draft of this changeset overcounted by one (corrected
  above); and the draft described the review in the past tense before it had run — the
  false-confidence tell the review lens exists to catch, recorded here rather than smoothed
  over. Round two returned seven lesser findings: four dropped-content items were restored
  and paid for by cuts elsewhere (the stderr-capture fallback and the GraphQL-routing fact in
  `success-test-accepts-any-output`, the entry-point symptom in
  `click-clirunner-env-none-deletes`); two were declined with reasons recorded on the pull
  request (a repeated leading word that is not a repeated meaning; a removed attribution
  whose idea survives); and the size figures above were re-corrected after the restorations.

  One boundary stated rather than fixed: no gate checks card size — the 5 KB and ~7 KB
  figures live in `AGENTS.md` prose only, the same enforcement shape the description bar had
  before it became a gate. Per the cross-family adjudication of 2026-08-24, a prose bound
  earns a gate on observed recurrence, not on shape; this pass is occurrence one after that
  ruling.

## v1.2.0 — 2026-08-10

The session-boundary pair, and the first CI job that runs this collection's own code.

`im-down` and `im-up` carry one session's state into the next as an audited packet rather
than as conversational memory. They arrived, were hardened against four verification holes
found while adopting them in a real repository, and were renamed. Nine skills now.

### Minor Changes

- [#9](https://github.com/MrBinnacle/skills/pull/9) [`20bae6c`](https://github.com/MrBinnacle/skills/commit/20bae6cff067d0a5af4ac4607d73175015f7bc1a) — Add the session-boundary pair under `skills/engineering/`: `im-down` (producer — one
  atomic packet with a hidden JSON manifest, deterministic snapshot script, and validator) and
  `im-up` (receiver — treats the packet as untrusted data, verifies branch
  and HEAD, probes typed claims, runs only repository-configured checks, and emits an explicit
  acceptance receipt). Both are human-invoked (`disable-model-invocation: true`), configured via
  `.claude/session-boundary.json`, and ship with four fixture classes (clean accepted; stale
  HEAD, missing required field, and failed probe all rejected). No Stop hook ships in this
  release.

- [#11](https://github.com/MrBinnacle/skills/pull/11) [`fc5009c`](https://github.com/MrBinnacle/skills/commit/fc5009c1b78ba3f19728448d3229b9f163dda956) — Rename the session-boundary pair to `im-down` (producer, session close) and `im-up` (receiver,
  session start). The old names described the machinery; these describe what the operator is
  actually doing — signing off, and coming back. They also resolve a real collision: the previous
  receiver name was identical to a widely-installed local skill of the same name, so the two
  could not coexist in one library.

  No behavior changes. Directory names, frontmatter `name:` fields, bucket README, top-level
  README, and the pair's own cross-references all move together, and the validator drift
  assertion tracks the new directory names.

### Patch Changes

- [#10](https://github.com/MrBinnacle/skills/pull/10) [`fa81634`](https://github.com/MrBinnacle/skills/commit/fa816344730cbc7ed4dadc0f101873839799bd55) — Close four verification holes found while adopting the session-boundary pair in a real
  repository. Each was reproduced against the shipped code before it was changed.

  - A `command` probe was never executed, yet its claim kept `verified` and the packet was
    ACCEPTED on an advisory note. Refusing to run packet-supplied commands was the right call;
    leaving the status untouched let any unverifiable claim be laundered by choosing that probe
    kind. A command probe now runs only when the repository config authorises the exact command
    (`receiver_checks` or the new `trusted_probe_commands`), and an unlisted probe rejects the
    packet.
  - Receive mode without `--config` skipped every configured check and still returned ACCEPTED.
    It now rejects: a verification an omitted argument switches off is not a verification.
  - The example `receiver_checks` entry was `git status --porcelain`, which exits zero on a
    clean tree, a dirty tree, and a deleted tracked file alike, so the only shipped example
    could not fail. The example is now `git diff --quiet && git diff --cached --quiet`, and the
    validator reports a known always-zero check as a note.
  - A narrative sentence quoting a ticket title containing the word TODO rejected an otherwise
    valid packet. `__REQUIRED__` remains a hard rejection; `TODO` and `TBD` now reject only as a
    whole-line placeholder or a manifest value that is nothing but the token.

  Also documents the produce-after-final-commit ordering (committing the packet moves HEAD and
  makes the packet reject itself) and adds a drift assertion so the validator copy shipped in
  both skill directories cannot diverge silently. The fixture suite grows from four cases to
  nine.

- [#12](https://github.com/MrBinnacle/skills/pull/12) [`9b5d3bb`](https://github.com/MrBinnacle/skills/commit/9b5d3bb4fb60d550fc2ab9a1c2802b9bf7a7b309) — Run the session-boundary validator suites in CI. Two skills in this collection ship
  executable code and the collection had no job that executed it — only the link check and
  the de-personalization gate.

  The job invokes each suite through its real entrypoint rather than through `pytest`, and
  that is the point of it. The cases run from `if __name__ == "__main__"` and the functions
  carry no `test_` prefix, so `pytest` collects nothing from either file and reports
  "no tests ran" — a green line that means the opposite of what it looks like. The job
  asserts each suite's `PASS:` line so a suite that does not execute cannot report success,
  and a poison control asserts the shipped validator still rejects a stale packet, because a
  gate that cannot fail guards nothing. Both skills record the `pytest` false-green in their
  gotchas. Runs on Linux and Windows, the platform the pair is actually used on.

## v1.1.0 — 2026-07-15

First retirement, and a round of repository hardening.

- **Retired `claude-code-stop-hook-envelope`** — the collection's first retirement of a
  _shipped_ skill. Claude Code now delivers the assistant's final turn inline via
  `last_assistant_message` on `Stop`/`SubagentStop` and recommends it over reading the
  transcript — the exact platform change the skill's evidence record pre-registered as its
  retirement trigger. Removed from the collection (7 skills remain), recorded in
  [RETIRED.md](RETIRED.md) with the evidence intact at the `v1.0` tag.
- **Corrected `git-pull-rebase-trap`** — the `--ff-only` claim was wrong: under
  `pull.rebase=true`, `--ff-only` refuses a diverged pull outright (a loud abort) rather than
  silently rebasing. `--no-ff` and no-flag pulls still rebase silently. Verified empirically
  (git 2.55.0).
- Repository hygiene: added `.gitignore`, `.editorconfig`, `CODE_OF_CONDUCT.md`, a pull-request
  template, and a link-check CI workflow (lychee, on every PR + weekly). Removed the empty
  `in-progress/` placeholder.

## v1.0 — 2026-07-11

The collection reaches its first complete shape: **8 skills, every one carrying an
evidence record.**

- Evidence coverage completed: `closure-mode-at-boundaries` and `skill-necessity-gate`
  receive their EVIDENCE.md records, closing
  [#1](https://github.com/MrBinnacle/skills/issues/1).

- Added `claude-code-stop-hook-envelope` — eighth skill, with evidence record
  (`f9f7afe`). Its EVIDENCE.md includes an honesty correction to the original private
  write-up's duration claim.
- Promoted three skills with evidence records: `subagent-research-reliability`,
  `downstream-instruction-framing`, `github-pages-deploy-verification` (`73d3796`).
- README restructured around four failure modes, with epigraphs quoting the collection's
  own evidence records (`d8db976`); skill lists ordered by how soon the failure bites
  (`8e18aa9`); banner + social preview added.
- Retirement log now leads with what the screening cost: four of the author's own
  candidates tested at the gate, none admitted (`41386db`).

## 2026-07-10

- First two evidence-backed skills shipped and the `EVIDENCE.md` convention established:
  `git-pull-rebase-trap`, `parallel-review-disposition-schema` (`e71df51`).
- Plain-language rewrite of the README and skill pages; `SECURITY.md` added.
- Retirement log seeded with the first four gate screens — all ceilings, none admitted
  (`e39315e`).
- De-personalization gate: fail-closed pre-commit/pre-push hooks (`3370c58`) plus a CI
  belt (`6ff1bb1`). Published files must carry no private-project residue.

## 2026-07-08

- `skill-necessity-gate` shipped (`dd8b9e8`) — the six-question gate the collection
  itself uses to stay small.
- Shipped-skill rule enforced: unshipped work moved to `skills/in-progress/` (`10824f9`).

## 2026-05-24

- Initial commit: repo scaffolding + `closure-mode-at-boundaries`.
