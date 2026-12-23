"""Run: python test_advantage.py"""
import datetime, email.utils, json, os, subprocess, sys, tempfile, unittest
from pathlib import Path

TOOL = Path(__file__).with_name("advantage.py")
LOG = """# Changelog

## [Unreleased]
- Not shipped yet

## [2.1.0] - 2026-12-01
### Breaking Changes
- Renamed `oldHookName` to
  `newHookName` everywhere
### Added
- Added `shinyThing` for extensions

## [2.0.0] - 2026-11-01
- Plain change with no names

## 1.9.0
- Old news about `oldHookName`
"""


class Advantage(unittest.TestCase):
    def setUp(self):
        self.box = tempfile.TemporaryDirectory()
        self.root = Path(self.box.name)
        self.log = self.root / "log.md"
        self.log.write_text(LOG, encoding="utf-8")
        self.code = self.root / "code"
        self.code.mkdir()
        (self.code / "ext.ts").write_text("a\npi.on(oldHookName)\n", encoding="utf-8")
        (self.code / "auth.json").write_text('{"shinyThing": "sk-private"}', encoding="utf-8")

    def tearDown(self):
        self.box.cleanup()

    def run_tool(self, *args, ok=True):
        env = {**os.environ, "BINNACLE_STATE_DIR": str(self.root / "state")}
        done = subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True, encoding="utf-8", env=env)
        self.assertEqual(done.returncode == 0, ok, done.stdout + done.stderr)
        return done.stdout + done.stderr

    def delta(self, *extra, ok=True):
        return self.run_tool("delta", "demo", "--changelog", str(self.log), "--against", str(self.code), *extra, ok=ok)

    def record(self):
        return json.loads((self.root / "state" / "demo.json").read_text(encoding="utf-8"))

    def ids(self):
        return {c["text"][:7]: i for i, c in self.record()["changes"].items()}

    def test_first_run_starts_at_the_installed_version(self):
        out = self.delta("--installed", "2.0.0")
        self.assertIn("2 changes", out)
        self.assertNotIn("Old news", out)
        self.assertNotIn("Not shipped", out)

    def test_a_change_that_names_your_code_comes_first_with_its_line(self):
        out = self.delta("--since", "1.9.0")
        self.assertIn("ext.ts:2", out)
        self.assertLess(out.index("Renamed"), out.index("EVERYTHING ELSE"))
        self.assertIn("newHookName` everywhere", out)  # the wrapped line is kept

    def ship(self, name, text):
        path = self.code / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def test_a_change_to_the_kind_of_thing_you_ship_is_lifted_out_without_a_shared_name(self):
        self.log.write_text("""## 3.0.0
- Fixed a mod drawing twice
- Added a way for mods to keep a value across a resume
- Fixed sessions with VS Code extensions
- Fixed the model picker
""", encoding="utf-8")
        out = self.delta("--since", "2.1.0")
        self.assertNotIn("ABOUT WHAT YOU BUILD", out)  # control: the user ships no mod yet
        self.ship("my-mod/hooks/hooks.json", '{"modules": ["./register.js"]}')
        out = self.delta("--since", "2.1.0")
        built = out[out.index("ABOUT WHAT YOU BUILD"):out.index("EVERYTHING ELSE")]
        self.assertIn("2 more about what you build (mod)", out)
        self.assertLess(built.index("keep a value"), built.index("drawing twice"))  # new before repaired
        self.assertNotIn("model picker", built)

    def test_shell_hooks_are_not_a_mod_and_a_damaged_manifest_stops_nothing(self):
        self.log.write_text("## 3.0.0\n- Added a thing for mods\n", encoding="utf-8")
        self.ship("plain/hooks.json", '{"hooks": {}}')
        self.ship("broken/hooks.json", "{")
        self.assertNotIn("ABOUT WHAT YOU BUILD", self.delta("--since", "2.1.0"))

    def test_an_editor_extension_is_not_your_extension(self):
        self.log.write_text("## 3.0.0\n- Fixed the VS Code extension\n- Added an event for extensions\n", encoding="utf-8")
        self.ship("package.json", '{"pi": {"extensions": ["./x.ts"]}}')
        self.assertIn("1 more about what you build (extension)", self.delta("--since", "2.1.0"))

    def test_notes_that_say_nothing_are_reported_as_unknown_not_as_no_news(self):
        self.log.write_text("## 3.0.1\n- Bug fixes and reliability improvements\n\n## 3.0.0\n- Fixed the model picker\n", encoding="utf-8")
        out = self.delta("--since", "2.1.0")
        self.assertIn("3.0.1: the notes do not say what changed", out)
        self.assertNotIn("3.0.0:", out)

    def test_credential_files_are_not_read(self):
        out = self.delta("--since", "1.9.0")
        self.assertNotIn("auth.json", out)
        self.assertIn("1 touch your code", out)

    def test_the_record_kept_inside_the_checked_folder_is_not_counted_as_your_code(self):
        state = self.code / "state"
        env = {**os.environ, "BINNACLE_STATE_DIR": str(state)}
        args = [sys.executable, str(TOOL), "delta", "demo", "--changelog", str(self.log), "--against", str(self.code), "--since", "1.9.0"]
        for _ in range(3):
            done = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", env=env)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertIn("1 touch your code", done.stdout)
            self.assertNotIn("demo.json:", done.stdout)

    def test_a_new_target_drops_matches_found_in_the_old_one(self):
        self.delta("--since", "1.9.0")
        other = self.root / "other"
        other.mkdir()
        (other / "plain.ts").write_text("nothing shared here\n", encoding="utf-8")
        out = self.run_tool("delta", "demo", "--changelog", str(self.log), "--against", str(other))
        self.assertNotIn("ext.ts", out)
        self.assertFalse(any(c.get("touches") for c in self.record()["changes"].values()))
        out = self.run_tool("delta", "demo", "--changelog", str(self.log))  # no target: the last matches stand
        self.assertNotIn("ext.ts", out)

    def test_the_same_target_keeps_its_matches(self):
        self.delta("--since", "1.9.0")
        out = self.delta()
        self.assertIn("ext.ts:2", out)
        out = self.run_tool("delta", "demo", "--changelog", str(self.log))
        self.assertIn("ext.ts:2", out)

    def test_settled_changes_survive_a_second_run_and_new_wording_positions(self):
        self.delta("--since", "1.9.0")
        self.run_tool("mark", "demo", self.ids()["Renamed"], "applied", "ran the suite")
        self.log.write_text(LOG.replace("### Added\n", "### Added\n- Brand new `otherThing`\n"), encoding="utf-8")
        out = self.delta()
        self.assertIn("4 changes, 1 already settled", out)

    def test_close_waits_until_nothing_is_open_then_moves_the_baseline(self):
        self.delta("--since", "1.9.0")
        ids = self.ids()
        self.run_tool("close", "demo", ok=False)
        self.assertEqual(self.record()["baseline"], "1.9.0")
        self.run_tool("mark", "demo", ",".join(ids.values()), "test", "look again")
        self.run_tool("close", "demo", ok=False)
        self.run_tool("mark", "demo", ",".join(ids.values()), "irrelevant", "not used here")
        self.run_tool("close", "demo")
        self.assertEqual(self.record()["baseline"], "2.1.0")
        self.assertIn("0 changes", self.delta())

    def settle_and_close(self):
        self.delta("--since", "1.9.0")
        ids = self.ids()
        self.run_tool("mark", "demo", ",".join(ids.values()), "irrelevant", "not used here")
        self.run_tool("close", "demo")
        return ids

    def test_changes_settled_before_a_close_stay_settled_on_an_earlier_since(self):
        ids = self.settle_and_close()
        out = self.delta("--since", "1.9.0")
        self.assertIn("3 changes, 3 already settled, 0 touch your code", out)
        self.assertNotIn("TOUCHES YOUR CODE", out)
        record = self.record()
        self.assertEqual(record["baseline"], "2.1.0")
        self.assertEqual(record["changes"], {})
        settled = {c["id"]: c for c in record["history"][0]["changes"]}
        self.assertEqual({settled[i]["disposition"] for i in ids.values()}, {"irrelevant"})
        self.assertEqual({settled[i]["reason"] for i in ids.values()}, {"not used here"})

    def test_after_a_close_a_new_release_is_open_and_a_second_close_keeps_one_entry_per_round(self):
        self.settle_and_close()
        self.delta("--since", "1.9.0")
        self.log.write_text(LOG.replace("## [2.1.0]", "## [2.2.0] - 2026-12-15\n- Uses `oldHookName` again\n\n## [2.1.0]"), encoding="utf-8")
        out = self.delta()
        self.assertIn("1 changes, 0 already settled, 1 touch your code", out)
        self.run_tool("close", "demo", ok=False)
        self.run_tool("mark", "demo", self.ids()["Uses `o"], "applied", "checked")
        self.run_tool("close", "demo")
        history = self.record()["history"]
        self.assertEqual([len(h["changes"]) for h in history], [3, 1])
        self.assertEqual(self.record()["baseline"], "2.2.0")

    def test_bad_input_changes_nothing(self):
        self.delta("--since", "1.9.0")
        before = self.record()
        self.run_tool("mark", "demo", "nope123", "applied", "x", ok=False)
        self.run_tool("mark", "demo", next(iter(before["changes"])) + ",nope123", "applied", "x", ok=False)
        self.run_tool("mark", "demo", next(iter(before["changes"])), "applied", " ", ok=False)
        self.run_tool("status", "../evil", ok=False)
        self.assertEqual(self.record(), before)

    def test_a_damaged_record_is_reported_and_kept(self):
        self.delta("--since", "1.9.0")
        path = self.root / "state" / "demo.json"
        path.write_text("{broken", encoding="utf-8")
        self.delta(ok=False)
        self.assertEqual(path.read_text(encoding="utf-8"), "{broken")

    def test_a_page_with_no_versions_is_not_mistaken_for_no_news(self):
        self.log.write_text("<html>404</html>", encoding="utf-8")
        self.assertIn("No versioned changes", self.delta("--since", "1.9.0", ok=False))

    def test_a_later_since_cannot_skip_releases_the_record_has_not_covered(self):
        self.log.write_text("## 1.1.0\n- Settled change\n", encoding="utf-8")
        self.delta("--since", "1.0.0")
        self.run_tool("mark", "demo", self.ids()["Settled"], "applied", "done")
        self.log.write_text("## 1.3.0\n- Newest change\n## 1.2.0\n- Omitted change\n## 1.1.0\n- Settled change\n", encoding="utf-8")
        before = self.record()
        self.assertIn("starts at 1.0.0", self.delta("--since", "1.2.0", ok=False))
        self.assertEqual(self.record(), before)
        self.assertIn("Omitted change", self.delta())  # the ordinary run still shows it
        self.run_tool("close", "demo", ok=False)

    def test_an_earlier_since_shows_older_history_and_keeps_the_baseline(self):
        self.delta("--since", "2.0.0")
        out = self.delta("--since", "1.9.0")
        self.assertIn("Plain change", out)
        self.assertEqual(self.record()["baseline"], "2.0.0")

    def test_prerelease_numbers_compare_as_numbers(self):
        self.log.write_text("".join(f"## 3.0.0{p}\n- Change in {p or 'final'}\n" for p in ("", "-rc.1", "-beta.10", "-beta.2", "-beta", "-1")), encoding="utf-8")
        out = self.delta("--since", "3.0.0-beta.2")
        self.assertIn("latest 3.0.0,", out)
        self.assertIn("3 changes", out)
        self.assertNotIn("Change in -beta\n", out)

    def test_prerelease_sorts_before_its_release(self):
        self.log.write_text("## 3.0.0\n- final\n## 3.0.0-beta.1\n- beta\n", encoding="utf-8")
        self.assertIn("1 changes", self.delta("--since", "3.0.0-beta.1"))

    # The lines below are Claude Code's own, from its public changelog and documentation, read 2026-12-23.
    REAL = """# Changelog

## 2.1.355

- Bug fixes and reliability improvements

## 2.1.354

- Fixed `/copy` copying the wrong reply after a rewind
- Added `sandbox.filesystem.ask`: paths to approve before sandboxed commands use them
- Windows: Fixed a console window flashing when a hook runs
- macOS: Fixed a crash when the login keychain is locked
- Linux: Fixed paste failing under Wayland
- Changed the default model on Microsoft Foundry to Sonnet 5.6
- Changed (breaking) `sonnet`: Sonnet 5.6 gives an error if `CLAUDE_CODE_EXTRA_BODY` sets thinking to `disabled` or `between_tools`; drop that setting, or pin Sonnet 5.5, which accepts `between_tools`
- Reverted letting `SubagentStop` hooks block structured output or read it in `last_assistant_message` (added in 2.1.353); use a `PreToolUse` hook on `StructuredOutput`

## 2.1.353

- Fixed `SubagentStop` hooks being unable to block a subagent; `last_assistant_message` now holds that report
- Fixed a slow start
"""

    def real(self, *extra, log=None, docs="none", ok=True):
        self.log.write_text(log or self.REAL, encoding="utf-8")
        return self.run_tool("delta", "claude-code", "--changelog", str(self.log), "--installed", "2.1.352", "--docs", docs, *extra, ok=ok)

    def real_ids(self):
        path = self.root / "state" / "claude-code.json"
        return {c["text"]: i for i, c in json.loads(path.read_text(encoding="utf-8"))["changes"].items()}

    def real_changes(self):
        return json.loads((self.root / "state" / "claude-code.json").read_text(encoding="utf-8"))["changes"]

    def ahead(self, days=20):
        day = datetime.date.today() + datetime.timedelta(days=days)
        months = "January February March April May June July August September October November December".split()
        return f"{months[day.month - 1]} {day.day}, {day.year}"

    def docs(self, text):
        path = self.root / "docs.txt"
        path.write_text(text, encoding="utf-8")
        return str(path)

    def test_what_alters_behaviour_leads_and_a_breaking_line_is_never_cut(self):
        out = self.real("--all-surfaces", "--width", "60")
        order = [out.index(x) for x in ("Changed (breaking)", "Reverted letting", "Changed the default", "Added `sandbox", "Fixed `/copy`")]
        self.assertEqual(order, sorted(order))
        self.assertIn("which accepts `between_tools`", out)
        self.assertIn("use a `PreToolUse` hook on `StructuredOutput`", out)
        self.assertNotIn("[Changes]", out)

    def test_a_revert_opens_the_change_you_had_applied_even_after_a_close(self):
        first = "# Changelog\n\n## 2.1.354-beta.1\n- Added `SubagentStop` timings\n\n" + self.REAL[self.REAL.index("## 2.1.353"):]
        self.real(log=first)
        ids = self.real_ids()
        self.run_tool("mark", "claude-code", ",".join(ids.values()), "applied", "hook moved to SubagentStop")
        self.run_tool("close", "claude-code")
        hook = next(i for text, i in ids.items() if "report" in text)
        slow = next(i for text, i in ids.items() if "slow start" in text)
        out = self.real()
        self.assertIn("OPEN AGAIN", out)
        self.assertIn(hook, out)
        self.assertNotIn(slow, out)
        self.assertNotIn(ids["Added `SubagentStop` timings"], out)  # the revert names 2.1.353, not this
        self.assertIn(hook, self.run_tool("status", "claude-code"))
        self.run_tool("mark", "claude-code", hook, "applied", "moved to PreToolUse")
        self.assertNotIn("OPEN AGAIN", self.real())  # one revert opens it once

    def test_surfaces_you_do_not_run_go_last_and_stay_visible(self):
        out = self.real("--without", "cloud")
        far = out[out.index("ON SURFACES YOU DO NOT RUN"):]
        self.assertIn("Foundry", far)
        self.assertIn("you said so", far)
        mine = "Windows:" if sys.platform == "win32" else "macOS:" if sys.platform == "darwin" else "Linux:"
        for system in ("Windows:", "macOS:", "Linux:"):
            (self.assertNotIn if system == mine else self.assertIn)(system, far)
        self.assertNotIn("ON SURFACES", self.real("--all-surfaces"))
        self.assertIn("you said so", self.real())  # remembered

    def test_the_rest_settles_at_once_but_never_your_code_or_a_breaking_change(self):
        (self.code / "hook.py").write_text("StructuredOutput = last_assistant_message\n", encoding="utf-8")
        self.real("--against", str(self.code))
        self.assertIn("takes only", self.run_tool("mark", "claude-code", "rest", "applied", "did it all", ok=False))
        self.run_tool("mark", "claude-code", "rest", "irrelevant", "read, nothing for me")
        left = self.run_tool("status", "claude-code")
        self.assertIn("(breaking)", left)
        self.assertIn("StructuredOutput", left)
        self.assertIn("now holds that report", left)  # a repair, but it names their code
        self.assertNotIn("`/copy`", left)
        self.assertIn("still open", self.run_tool("close", "claude-code", ok=False))

    def test_a_changelog_that_cannot_be_read_is_one_plain_line(self):
        for source in (str(self.root / "missing.md"), "https://127.0.0.1:9/CHANGELOG.md"):
            out = self.run_tool("delta", "demo", "--changelog", source, "--since", "1.0.0", ok=False)
            self.assertIn("Could not read the changelog", out)
            self.assertNotIn("Traceback", out)
            self.assertEqual(len(out.strip().splitlines()), 1)

    ADVISOR = """# Escalate hard decisions with the advisor tool
Source: https://code.claude.com/docs/en/advisor

> The advisor in Claude Code is deprecated and turns off on these dates:
>
> * **Claude subscriptions and Anthropic Console accounts**: {day} UTC

To keep it, set [`CLAUDE_CODE_ENABLE_DEPRECATED_ADVISOR`](/docs/en/env-vars) to `1`. The variable requires Claude Code v2.1.353 or later.
`sandbox.filesystem.ask` and `last_assistant_message` need v2.1.354 or later.
`oldThing_x` needs v2.1.300 or later.

# Changelog
Source: https://code.claude.com/docs/en/changelog

* Changed `onlyInNotes` in 2.1.354, from {day}
"""

    def test_the_documentation_shows_what_the_release_notes_leave_out(self):
        out = self.real(docs=self.docs(self.ADVISOR.format(day=self.ahead())))
        coming = out[out.index("COMING ON A DATE"):out.index("IN THE DOCUMENTATION")]
        self.assertIn("The advisor in Claude Code is deprecated and turns off on these dates: Claude subscriptions", coming)
        self.assertIn("https://code.claude.com/docs/en/advisor", coming)
        unsaid = out[out.index("IN THE DOCUMENTATION"):out.index("EVERYTHING ELSE")]
        self.assertIn("CLAUDE_CODE_ENABLE_DEPRECATED_ADVISOR", unsaid)
        for noise in ("oldThing_x", "onlyInNotes", "need v2.1.354 or later"):  # the last names only what the notes have
            self.assertNotIn(noise, out)

    def test_a_dated_ending_needs_its_own_reason_and_an_edited_page_does_not_reopen_it(self):
        page = self.ADVISOR.format(day=self.ahead())
        self.real(docs=self.docs(page))
        self.run_tool("mark", "claude-code", "rest", "irrelevant", "read")
        self.assertIn("turns off", self.run_tool("status", "claude-code"))
        advisor = next(i for text, i in self.real_ids().items() if "turns off" in text)
        self.run_tool("mark", "claude-code", advisor, "applied", "removed it from our instructions")
        out = self.real(docs=self.docs(page.replace("is deprecated and turns off", "will be switched off")))
        self.assertNotIn("COMING ON A DATE", out)

    def test_a_day_that_has_passed_is_not_coming(self):
        self.assertNotIn("COMING", self.real(docs=self.docs(self.ADVISOR.format(day=self.ahead(-3)))))

    def test_a_day_ahead_in_older_notes_is_still_shown(self):
        old = self.REAL + f"\n## 2.1.340\n- Changed soon ({self.ahead()}): proxies must allow `/v1/messages`\n- Fixed old news\n"
        out = self.real(log=old)
        self.assertIn("Changed soon", out[out.index("COMING ON A DATE"):])
        self.assertNotIn("old news", out)

    def test_every_run_says_what_it_did_not_check(self):
        out = self.real()
        self.assertIn("3 releases, 1 of them silent", out)
        self.assertEqual(out.count("NOT CHECKED"), 5)
        out = self.real("--against", str(self.code), docs=str(self.root / "gone.txt"))
        self.assertIn("NOT CHECKED: could not read", out)
        self.assertNotIn("pass --against", out)

    def advice(self, line, name="AGENTS.md"):
        (self.code / name).write_text(line + "\n", encoding="utf-8")
        return self.real("--against", str(self.code), docs=self.docs(self.ADVISOR.format(day=self.ahead())))

    def test_a_note_that_a_migration_is_done_is_not_reported_as_a_dependency(self):
        out = self.advice("Ask a fresh agent for a second read; it replaces the `advisor` tool, which turns off in January.")
        self.assertNotIn("TOUCHES YOUR CODE", out)
        named = out[out.index("YOUR FILES NAME IT"):]
        self.assertRegex(named, r"named: advisor: .*AGENTS\.md:1 \(says it was replaced\)")

    def test_an_instruction_that_still_calls_it_is_shown_and_not_called_replaced(self):
        out = self.advice("Call the advisor early, before a choice that is costly to undo.")
        self.assertRegex(out, r"named: advisor: .*AGENTS\.md:1\n")
        self.assertNotIn("says it was replaced", self.advice("That rule was dropped, so call the advisor first."))
        (self.code / "log.md").write_text("The reviewer replaced the advisor.\n", encoding="utf-8")
        out = self.advice("Call the advisor early, before a choice that is costly to undo.")
        self.assertRegex(out, r"AGENTS\.md:1, .*log\.md:1 \(says it was replaced\)")  # one of each, never only the comforting one

    def test_a_setting_that_uses_it_touches_your_code(self):
        out = self.advice('{"tools": ["advisor"]}', "settings.json")
        self.assertRegex(out[out.index("TOUCHES YOUR CODE"):], r"touches advisor: .*settings\.json:1")

    WORDING = "# Permission modes\nSource: https://code.claude.com/docs/en/permission-modes\n\nHooks run {when} the permission check.\nA [link](/a) stays.\n"

    def test_a_changed_statement_shows_without_a_version_or_a_day(self):
        page = self.docs(self.WORDING.format(when="before"))
        self.assertIn("kept as the first reading", self.real(docs=page))
        self.docs(self.WORDING.format(when="before").replace("(/a)", "(/b)").replace("stays", " **stays**"))
        self.assertIn("0 pages changed", self.real(docs=page))  # a moved link is not a changed statement
        self.docs(self.WORDING.format(when="after"))
        out = self.real(docs=page)
        self.assertIn("Now says: Hooks run after the permission check. No longer says: Hooks run before the permission check.", out)
        self.docs(self.WORDING.format(when="during"))
        out = self.real(docs=page)  # still compared with the last close, and the reading in between leaves nothing to settle
        self.assertIn("Now says: Hooks run during", out)
        self.assertNotIn("Hooks run after", self.run_tool("status", "claude-code"))
        self.run_tool("mark", "claude-code", "rest", "irrelevant", "read")
        self.run_tool("mark", "claude-code", ",".join(i for i, c in self.real_changes().items() if not c.get("disposition")) or "rest", "irrelevant", "read")
        self.run_tool("close", "claude-code")
        self.assertIn("0 pages changed", self.real(docs=page))

    def test_a_change_of_sign_case_or_decimal_is_a_changed_statement(self):
        for old, new in ((">= 5", "<= 5"), ("-p", "-P"), ("1.5 seconds", "15 seconds")):
            page = self.docs(self.WORDING.format(when=f"when {old} holds before"))
            for kept in (self.root / "state").glob("*"):
                kept.unlink()
            self.real(docs=page)
            self.docs(self.WORDING.format(when=f"when {new} holds before"))
            self.assertIn(f"Now says: Hooks run when {new} holds", self.real(docs=page))

    def test_a_changed_short_line_is_a_changed_statement(self):
        limits = "# Limits\nSource: https://code.claude.com/docs/en/limits\n\nDefault: {}\n"
        page = self.docs(limits.format(30))
        self.real(docs=page)
        self.docs(limits.format(60))
        self.assertIn("Now says: Default: 60 No longer says: Default: 30", self.real(docs=page))

    def test_a_removed_page_is_reported(self):
        other = "\n# Gone soon\nSource: https://code.claude.com/docs/en/gone\n\nThis page explains a feature.\n"
        page = self.docs(self.WORDING.format(when="before") + other)
        self.real(docs=page)
        self.docs(self.WORDING.format(when="before"))
        self.assertIn("Gone soon: page removed.", self.real(docs=page))

    def test_documentation_that_cannot_be_read_does_not_replace_the_reading(self):
        page = self.docs(self.WORDING.format(when="before"))
        self.real(docs=page)
        Path(page).unlink()
        self.assertIn("its wording     NOT CHECKED", self.real(docs=page))
        self.docs(self.WORDING.format(when="after"))
        self.assertIn("Now says: Hooks run after", self.real(docs=page))

    def test_a_model_that_retires_is_matched_by_either_of_its_names(self):
        (self.code / "ext.ts").write_text('const model = "claude-opus-4-5"\nconst newer = "claude-opus-4-8"\n', encoding="utf-8")
        table = (f"---\ntitle: Model deprecations\nurl: https://example.com/dep\ndescription: x\n---\n"
                 f"| claude-opus-4-5-20251101 | Deprecated | {self.ahead()} |\n| claude-haiku-4-5-20251001 | Deprecated | {self.ahead()} |\n"
                 f"| claude-opus-4-20250514 | Deprecated | {self.ahead(9)} |\n| claude-fable-5 | Active | Not sooner than {self.ahead(40)} |\n")
        out = self.real("--against", str(self.code), docs=self.docs(table))
        self.assertRegex(out, r"touches claude-opus-4-5: .*ext\.ts:1\n")
        self.assertIn("claude-haiku-4-5-20251001", out[out.index("COMING ON A DATE"):])
        self.assertNotIn("claude-fable-5", out)
        self.assertNotRegex(out, r"touches claude-opus-4:")  # 4 is not 4.8

    def news(self, *posts, feed=False):
        page = self.root / "news"
        days = [(datetime.date.today() - datetime.timedelta(days=ago), slug, title) for ago, slug, title in posts]
        page.write_text("<rss><channel>" + "".join(f"<item><title>{t}</title><link>https://example.com/{s}</link><pubDate>{email.utils.format_datetime(datetime.datetime(d.year, d.month, d.day))}</pubDate></item>"
                        for d, s, t in days) + "</channel></rss>" if feed else
                        "".join(f'<span class="x">{'JanFebMarAprMayJunJulAugSepOctNovDec'[d.month * 3 - 3:d.month * 3]} {d.day}, {d.year}</span><h2 class="y"><a href="/changelog/{s}">{t}</a></h2>' for d, s, t in days), encoding="utf-8")
        return str(page)

    def test_announcements_are_listed_from_a_page_or_a_feed_and_old_ones_are_not(self):
        for feed in (False, True):
            out = self.real("--news", self.news((2, "off", "It&#39;s off" if not feed else "It's off"), (300, "old", "Long ago"), feed=feed))
            self.assertIn("It's off", out[out.index("ANNOUNCED BY THE MAKER"):])
            self.assertNotIn("Long ago", out)
            self.assertIn("read, 1 in the last 60 days", out)

    def test_an_announcements_page_whose_layout_changed_is_not_no_news(self):
        self.assertRegex(self.real("--news", self.news()), r"announcements   NOT CHECKED: could not read .*no announcements found")

    def test_a_windows_console_encoding_does_not_stop_the_list(self):
        self.log.write_text(LOG + "\n## 1.8.0\n- Changed the arrow \u2192 and \u4e2d\n", encoding="utf-8")
        env = {**os.environ, "BINNACLE_STATE_DIR": str(self.root / "state"), "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"}
        done = subprocess.run([sys.executable, str(TOOL), "delta", "demo", "--changelog", str(self.log), "--since", "1.7.0"],
                              capture_output=True, env=env)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("\u2192", done.stdout.decode("utf-8"))


if __name__ == "__main__":
    unittest.main()
