"""Run: python test_advantage.py"""
import datetime, email.utils, gzip, hashlib, importlib.util, io, json, ntpath, os, shutil, stat, subprocess, sys, tempfile, time, unittest, unittest.mock
import urllib.error, urllib.request, urllib.response
from email.message import Message
from pathlib import Path

TOOL = Path(__file__).with_name("advantage.py")


def engine():
    spec = importlib.util.spec_from_file_location("advantage", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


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
        done = subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True, encoding="utf-8", env=env, timeout=120)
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
        self.assertIn(f"not searched this time: {self.code}", out)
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
        self.assertIn("3 changes, 3 already settled, no open change touches your code", out)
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
        extra = extra if "--against" in extra else (*extra, "--against", "none")  # these cases have no code to check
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
        out = self.real("--all-surfaces")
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

    def rest(self, notes, code="x = 1\n"):
        """What is still open after one release with these notes was listed and the rest settled."""
        for kept in (self.root / "state").glob("*"):
            kept.unlink()
        self.ship("ext.ts", code)
        self.log.write_text(f"## 1.1.0\n\n{notes}\n\n## 1.0.0\n\n- Initial\n", encoding="utf-8")
        self.listed = self.delta("--since", "1.0.0")
        self.run_tool("mark", "demo", "rest", "irrelevant", "read")
        return [c["text"] for c in self.record()["changes"].values() if not c.get("disposition")]

    def test_whatever_says_it_breaks_something_needs_its_own_reason(self):
        for notes in ("### BREAKING CHANGES\n\n- {}", "### \u26a0 BREAKING CHANGES\n\n* {}", "### Breaking\n\n#### Core\n\n- {}", "**Breaking:**\n- {}",
                      "**Breaking changes**\n\n  - {}", "- Small\n**Breaking:**\n- {}", "Breaking changes:\n\n{}", "- **Breaking:** {}", "- Breaking: {}", "- Core: breaking: {}",
                      "- [breaking] {}", "- {}. This is a breaking change.", "- {} (backwards-incompatible)", "### Removed\n\n- {}", "- **Removed** {}",
                      "# Breaking\n\n- {}\n\n# Other", "- API breaking: {}", "- {} (breaking, see 12)", "- Breaking {}", "- Core: breaking {}", "- {}, BREAKING for old callers",
                      "- Removed: {}", "- Core: Removed: {}", "- We removed {}", "- {} has been removed", "- {} were now dropped", "- Tidier. Removed {}", "- Dropped support for {}",
                      "- **api:** remove {}", "- __api:__ remove {}", "- Deleted {}", "- {} will be removed in 6.0", "- Fix a crash; removed {}",
                      "- fix: drop {}", "- {} is no longer supported", "- Node 18 support ends: {} is deprecated", "### Major Changes\n\n- {}"):
            with self.subTest(notes):
                left = self.rest(notes.format("the default timeout is 5 seconds") + "\n\n### Fixed\n\n- Tidy the help text")
                self.assertEqual(len(left), 1, left)
                self.assertIn("default timeout", left[0])

    def test_a_change_printed_twice_keeps_the_breaking_mark(self):
        for first, second in (("Breaking changes", "Features"), ("Features", "Breaking changes"), ("Removed", "Miscellaneous")):
            with self.subTest(first):
                self.assertEqual(self.rest(f"### {first}\n\n- need Node 20.19\n\n### {second}\n\n- need Node 20.19\n\n### Other\n\n- a faster start"), ["need Node 20.19"])
                self.assertIn(f"[{first}; {second}] need Node 20.19", self.listed)

    def test_a_hyphenated_name_is_looked_for_in_your_files(self):
        self.assertEqual(len(self.rest("- Changed `allowed-tools:` to take a list\n- Changed `demo` and `pre-set`", "allowed-tools: Bash\n# demo pre-set\n")), 1)
        self.assertIn("allowed-tools", self.listed.split("TOUCHES YOUR CODE")[1])
        self.assertEqual(self.rest("- Changed `allowed-tools` to take a list", "disallowed-tools: Bash\n"), [])
        self.assertEqual(len(self.rest("- Changed `allowed-tools:` to take a list", "allowed-tools = Bash\n")), 1)

    def test_the_name_of_the_tool_itself_is_not_a_match(self):
        self.log.write_text("## 1.1.0\n\n- Changed what `demo-tool` prints\n\n## 1.0.0\n\n- Initial\n", encoding="utf-8")
        look = ("delta", "demo-tool", "--changelog", str(self.log), "--against", str(self.code))
        self.ship("ext.ts", "x = 1\n")
        self.run_tool(*look, "--since", "1.0.0")
        self.run_tool("mark", "demo-tool", "rest", "irrelevant", "read")
        self.ship("ext.ts", "demo-tool run\n")
        self.assertIn("1 already settled, 0 identifier matches", self.run_tool(*look))  # a settled change stays settled
        self.run_tool("close", "demo-tool")
        self.assertIn("0 changes", self.run_tool(*look))  # nor does one from a closed round come back
        shutil.rmtree(self.root / "state")
        self.assertIn("0 already settled, 0 identifier matches", self.run_tool(*look, "--since", "1.0.0"))

    def test_a_line_between_breaking_and_its_list_does_not_take_the_mark_away(self):
        for notes in ("**Breaking:**\n\nYou must change these:\n\n- One\n- Two", "Breaking changes:\n\nYou must change these:\n- One\n- Two",
                      "**Breaking:**\n- One\n\nAlso these:\n- Two", "**Breaking**\n\n**CLI**\n- One\n\n**API**\n- Two", "Breaking changes:\n- One\n\n**API**\n- Two",
                      "**Breaking:**\n\n```sh\nrun --x\n```\n\n- One\n- Two", "**Breaking:**\n```\nrun --x\n```\n- One\n- Two"):
            with self.subTest(notes):
                self.assertLessEqual({"One", "Two"}, set(self.rest(notes + "\n\n### Fixed\n\n- Tidy the help text")))
                self.assertIn("1 marked", self.run_tool("mark", "demo", self.ids()["One"], "irrelevant", "read"))

    BLOCKS = ("```sh\n# 1.0.5 and later\n- not a bullet\n\n## Not a heading\n}}\n```", "~~~\n```\n# 1.0.5 and later\n- not a bullet\n~~~~",
              "  ```sh\n  - not a bullet\n# 1.0.5 and later\n  ```", "- ```sh\n  - not a bullet\n# 1.0.5 and later\n  ```")

    def test_nothing_in_a_code_block_is_a_release_a_heading_or_a_bullet(self):
        for block in self.BLOCKS:
            with self.subTest(block):
                found = self.entries(f"## 1.1.0\n\n- Added a thing:\n\n{block}\n\n- Removed `--foo-bar`\n\n## 1.0.0\n\n- Initial\n")
                self.assertEqual({(version, section) for version, section, _ in found}, {("1.1.0", "")})
                texts = [text for _, _, text in found]
                self.assertIn("Removed `--foo-bar`", texts)
                self.assertIn("1.0.5 and later", " ".join(texts))  # the code stays with its change
                self.assertEqual(len(texts), 3 if block.startswith("- ") else 2)
                self.assertIn("NOT CHECKED: 1.0.5 stands in a code block", self.listed)
        self.entries("## 1.1.0\n\n- Added a thing:\n\n  ```sh\n  run\n  ```\n")
        self.assertEqual(self.entries("## 1.1.0\n\nWrite this:\n```\nhooks:\n  - run\n\nmore: {\n}\n```\n"), [("1.1.0", "Write this", "``` hooks: - run more: { } ```")])
        self.assertNotIn("code block", self.listed)  # control: an ordinary block needs no remark

    def test_a_code_block_with_no_end_hides_no_release(self):
        for after in ("", "- Then\n\n```js\nrun()\n```\n", "- Then\n\n```\nrun()\n```\n", "- Then\n\n```js\nrun()\n"):
            with self.subTest(after):
                found = self.entries(f"## 1.2.0\n\n- Added a thing:\n\n```sh\nrun --x\n\n- Second\n\n## 1.1.0\n\n- Removed `--foo-bar`\n{after}")
                self.assertIn(("1.1.0", "", "Removed `--foo-bar`"), found)
                self.assertIn(("1.2.0", "", "Second"), found)
                self.assertIn("NOT CHECKED: the code block at line 5 has no end", self.listed)

    def test_an_ordinary_entry_is_still_settled_with_the_rest(self):
        for notes in ("### Changed\n\n- The help text is shorter", "- Fixed the help breaking long lines", "### Non-breaking changes\n\n- Tidy the help text",
                      "- A non-breaking change to the help", "- Fixed a crash after a folder was removed", "- Fixed: the help is no longer available twice", "- Added a way to end the session", "**Breaking:**\n- Gone\n\n**Fixed:**\n- Tidy the help text", "**Breaking:**\n\nYou must change this:\n- Gone\n\n**Fixed:**\n- Tidy the help text", "Breaking changes:\n- Gone\n\nOther changes:\n- Tidy the help text", "The help text is shorter."):
            with self.subTest(notes):
                left = [text for text in self.rest(notes) if text != "Gone"]
                self.assertEqual(left, [])

    def test_what_your_files_name_is_never_settled_with_the_rest(self):
        for code, live in (("kept = fooBarBaz(items)\n", True), ("removed = fooBarBaz(items)\n", True), ("x = 1\n", False)):
            with self.subTest(code):
                self.assertEqual(len(self.rest("- Changed `fooBarBaz` to need a key", code)), live)
                (self.assertIn if live else self.assertNotIn)("TOUCHES YOUR CODE", self.listed)
        self.ship("notes.md", "Call the new one instead of `fooBarBaz`.\n")
        self.assertEqual(len(self.rest("- Changed `fooBarBaz` to need a key")), 1)
        self.assertIn("says it was replaced", self.listed)

    def entries(self, notes):
        self.log.write_text(notes, encoding="utf-8")
        for kept in (self.root / "state").glob("*"):
            kept.unlink()
        self.listed = self.delta("--since", "1.0.0")
        return sorted((c["version"], c["section"], c["text"]) for c in self.record()["changes"].values())

    def test_a_release_written_as_prose_is_read(self):
        self.ship("ext.ts", "oldThing()\n")
        prose = "## 1.2.0\n\nBREAKING: `oldThing` was\nremoved.\n\nThe rest is small.\n\n---\n<!-- note -->\n[1.2.0]: https://example.com\n\n## 1.1.0\n\n- Small\n"
        self.assertEqual(self.entries(prose), [("1.1.0", "", "Small"), ("1.2.0", "", "BREAKING: `oldThing` was removed."), ("1.2.0", "", "The rest is small.")])
        self.assertIn("latest 1.2.0", self.listed)
        self.assertIn("1 touch your code", self.listed)
        self.assertEqual(self.entries("## 1.1.0\n\n### `oldThing`\n\nIt needs a key.\n"), [("1.1.0", "`oldThing`", "It needs a key.")])
        self.assertIn("1 touch your code", self.listed)  # the name stands only in the heading

    def test_a_paragraph_that_introduces_a_list_speaks_for_each_entry(self):
        self.ship("ext.ts", "oldThing()\n")
        found = self.entries(f"## 1.1.0\n\nBecause of `oldThing`, these end on {self.ahead()}:\n\n- One\n- Two\n\n**Fixed**\n- Three\n")
        self.assertEqual([text for _, _, text in found], ["One", "Two", "Three"])
        self.assertIn("2 touch your code", self.listed)
        self.assertEqual(sum("due" in c for c in self.record()["changes"].values()), 2)

    def test_a_heading_that_is_not_about_removal_leaves_the_order_as_it_was(self):
        self.entries("## 1.1.0\n\n### Fixed\n\n- Fixed one\n- Tidy two\n")
        self.assertLess(self.listed.index("Tidy two"), self.listed.index("Fixed one"))

    def test_a_release_with_nothing_under_its_heading_is_named(self):
        self.assertEqual(self.entries("## 1.2.0\n\n### Removed `oldThing`\n\n## 1.1.0\n\n- Small\n"),
                         [("1.1.0", "", "Small"), ("1.2.0", "", "No notes could be read under this release; Removed `oldThing`")])
        self.run_tool("mark", "demo", "rest", "irrelevant", "read")
        self.assertIn("No notes could be read", self.run_tool("status", "demo"))  # nobody read it, so it is not settled unread

    def test_a_major_release_and_a_patch_may_use_another_heading_size(self):
        self.assertEqual(self.entries("# Changelog\n\n# [2.0.0](https://example.com)\n\n### BREAKING CHANGES\n\n* Two\n\n### 1.9.1\n\n* Patch\n\n## 1.9.0\n\n* Nine\n"),
                         [("1.9.0", "", "Nine"), ("1.9.1", "", "Patch"), ("2.0.0", "BREAKING CHANGES", "Two")])

    def test_bullets_are_read_as_before(self):
        """The same entries with the same IDs, so a record made before prose was read keeps its decisions."""
        self.assertEqual(self.entries("Intro\n\n## 1.1.0\n\n### Added\n\n- One\n  goes on\n  - part\n\n  more\n* Two\n### Fixed\n- Three\n"),
                         [("1.1.0", "Added", "One goes on - part more"), ("1.1.0", "Added", "Two"), ("1.1.0", "Fixed", "Three")])
        self.assertIn(hashlib.sha256(b"1.1.0 One goes on - part more").hexdigest()[:12], self.record()["changes"])

    def test_a_release_named_by_two_numbers_is_a_release(self):
        for heading in ("## 2.0", "## [2.0]", "## v2.0 - 2026-12-01", "## [2.0](https://example.com/2.0) (2026-12-01)", "# 2.0 2026-12-01", "## 2.0 (January 5, 2027)", "## 2.0 - Jan 5, 2027"):
            self.assertEqual(self.entries(f"{heading}\n\n- Removed `oldThing`\n\n## 1.9.1\n\n- One\n"), [("1.9.1", "", "One"), ("2.0", "", "Removed `oldThing`")], heading)
        self.assertEqual(self.entries("## 2.0.1\n\n### 2.0 highlights\n\n- Two\n"), [("2.0.1", "2.0 highlights", "Two")])

    def test_a_two_number_heading_that_is_no_release_hides_nothing(self):
        for heading in ("### 3.10 – 3.12 support", "### 3.10 - 3 fixes", "### 3.10 (64-bit)", "### 3.10", "## 3.10 – 3.12 support"):
            self.assertEqual(self.entries(f"## 5.0.0\n\n{heading}\n\n- Removed `oldThing`\n"), [("5.0.0", heading.strip("# "), "Removed `oldThing`")], heading)
            self.assertNotIn("of its own", self.listed, heading)  # 3.10 is not later than 5.0.0, so there is nothing to ask

    def test_a_heading_that_may_be_a_later_release_is_listed_and_holds_the_baseline(self):
        nested = "# 5.0\n- Initial release\n## 5.3\n- Removed `oldThing`\n- Quicker start\n## 5.2\n- Two\n"
        self.ship("ext.ts", "oldThing()\n")
        self.log.write_text(nested, encoding="utf-8")
        out = self.delta("--since", "5.0")
        self.assertIn("latest 5.0, looking from 5.0", out)
        self.assertIn("3 changes, 0 already settled, 1 touch your code", out)
        self.assertIn("NOT CHECKED: whether 5.3 under 5.0, 5.2 under 5.0 is a release of its own", out)
        self.log.write_text("# 5.4\n- Updated README\n" + nested, encoding="utf-8")
        self.assertIn("latest 5.4, looking from 5.0", self.delta())
        self.assertIn("1 marked irrelevant; 3 open", self.run_tool("mark", "demo", "rest", "irrelevant", "read"))
        self.assertIn("the baseline stays at 5.0", self.run_tool("close", "demo", ok=False))
        listed = self.ids()
        self.log.write_text("## 5.4\n- Updated README\n" + nested.replace("# 5.0", "## 5.0"), encoding="utf-8")
        self.assertNotIn("of its own", self.delta())
        self.assertEqual(self.ids(), listed)  # the corrected heading makes no second copy
        self.run_tool("mark", "demo", ",".join(i for t, i in listed.items() if t != "Updated"), "irrelevant", "read each one")
        self.assertIn("baseline is now 5.4", self.run_tool("close", "demo"))

    def test_a_settled_part_of_an_older_release_does_not_come_back(self):
        self.log.write_text("## 2.1.0\n- New\n## 2.0.0\n### 3.10 support\n- Runs on 3.10\n### Fixed\n- Old fix\n### 1.9 leftovers\n- Older fix\n", encoding="utf-8")
        self.assertIn("3 changes, 0 already settled", self.delta("--since", "2.1.0"))  # nothing says that "### Fixed" is not part of a release 3.10
        self.run_tool("mark", "demo", ",".join(self.ids().values()), "irrelevant", "a Python version, not a release")
        self.run_tool("close", "demo")
        self.assertIn("latest 2.1.0, looking from 2.1.0\n3 changes, 3 already settled", self.delta())

    def test_a_version_heading_that_is_not_taken_as_a_release_hides_nothing(self):
        for heading in ("## 5.3 – Faster", "## Version 5.3", "## Release 5.3.0", "#### 5.3.0"):
            for text in (f"{heading}\n- Removed `oldThing`\n\n## 5.0\n- One\n", f"## 5.0\n- One\n\n{heading}\n- Removed `oldThing`\n", f"## 5.0\n- One\n\n{heading}: Removed `oldThing`\n"):
                with self.subTest(text):
                    self.log.write_text(text, encoding="utf-8")
                    state = self.root / "state" / "demo.json"
                    state.unlink(missing_ok=True)
                    out = self.delta("--since", "5.0")
                    self.assertIn("latest 5.0, looking from 5.0\n1 changes", out)
                    self.assertIn("Removed `oldThing`", out)
        self.log.write_text("## Version 5.3\n- Removed `oldThing`\n", encoding="utf-8")
        self.assertIn("No versioned changes found", self.run_tool("delta", "none-yet", "--changelog", str(self.log), "--since", "5.0", ok=False))
        self.log.write_text("## 5.0\n### 2.5x faster\n- One\n", encoding="utf-8")
        self.assertIn("0 changes", self.run_tool("delta", "plain", "--changelog", str(self.log), "--since", "5.0", "--against", "none"))

    def test_a_later_release_written_another_way_is_never_passed_over(self):
        for heading in ("## Lib 5.3", "## lib v5.3", "## What's new in 5.3", "## `5.3`", "## **5.3.0**", "## v.5.3.0", "## 5.3rc1", "## Version: 5.3.0",
                        "## [Lib 5.3](https://x.test/9.9.9)", "## <a name='x-8.8'></a>5.3", " ## 5.3 notes", "**5.3**", "5.3\n---", "<h2>5.3.0</h2>", "v5.3.0 / 2027-01-02",
                        "## 6", "## v6", "## Version 6"):
            for start, last in (("# 5.0", "# 5.4"), ("## 5.0", "## 7.0.0")):
                with self.subTest(heading=heading, start=start):
                    (self.root / "state" / "demo.json").unlink(missing_ok=True)
                    notes = f"{start}\n- One\n\n{heading}\n\n- Removed `oldThing`\n"
                    self.log.write_text(notes, encoding="utf-8")
                    out = self.delta("--since", "5.0")
                    self.assertIn("Removed `oldThing`", out)
                    self.assertRegex(out, r"NOT CHECKED: whether (5\.3|5\.3\.0|6) under 5\.0 is a release of its own")
                    self.log.write_text(f"{last}\n- Updated README\n\n{notes}", encoding="utf-8")
                    self.delta()
                    self.run_tool("mark", "demo", "rest", "irrelevant", "read")
                    self.assertIn("the baseline stays at 5.0", self.run_tool("close", "demo", ok=False))

    def test_sections_at_the_level_of_a_nested_release_belong_to_it(self):
        for heading, section in (("## 5.3", "## Removed"), ("## 5.3 – Faster", "## Fixed since 4.9"), ("## Tool 5.3", "## Removed"),
                                 ("## 5.3 beta", "## Removed"), ("## 5.3 LTS", "## Removed"), ("## Tool 5.3 release notes", "## Removed"), ("## 5.3 beta", "## 5.1 leftovers")):
            with self.subTest(heading):
                (self.root / "state" / "demo.json").unlink(missing_ok=True)
                self.log.write_text(f"# 5.0\n- One\n\n{heading}\n\n- Quick\n\n{section}\n- Removed `oldThing`\n\n## 5.2\n- Two\n\n## 4.8\n- Old\n", encoding="utf-8")
                self.assertIn("\n3 changes", self.delta("--since", "5.0"))
                listed = json.loads((self.root / "state" / "demo.json").read_text(encoding="utf-8"))["changes"].values()
                self.assertEqual([c["unsure"] for c in listed if "Removed" in c["text"] or "Two" in c["text"]], ["5.3", "5.2"])
        for notes in ("## 5.0\n### 5.3 support\n- Runs on 5.3\n### Fixed\n- Old\n", "## 5.0\n- One\n\n**5.3**\n\n- Quick\n\n## Removed\n- Gone\n", "# 5.0\n- One\n**5.3**\n- Quick\n- Gone\n"):
            (self.root / "state" / "plain.json").unlink(missing_ok=True)
            self.log.write_text(notes, encoding="utf-8")
            self.assertIn("\n2 changes", self.run_tool("delta", "plain", "--changelog", str(self.log), "--since", "5.0", "--against", "none"))
        self.log.write_text("# Notes\n## 6.1 highlights\n- New\n## Removed\n- Gone\n\n# 5.0\n- One\n", encoding="utf-8")
        self.assertIn("\n2 changes", self.run_tool("delta", "first", "--changelog", str(self.log), "--since", "5.0", "--against", "none"))

    def test_a_number_that_names_no_later_release_asks_nothing(self):
        for part in ("### Fixed since 4.9", "### 2.5x faster", "### 10.5 ms faster", "## 2026", "### Step 6", "### 5", "- One\n\n4.9.0\n\nmore", "- Needs\n  5.3\n", "- 5.3\n- 5.4", "```\n\n5.3\n\n```", "Works with\n5.3\n"):
            with self.subTest(part):
                self.log.write_text(f"## 5.0\n{part}\n- One\n", encoding="utf-8")
                self.assertIn("\n0 changes", self.run_tool("delta", "plain", "--changelog", str(self.log), "--since", "5.0", "--against", "none"))
        self.assertEqual([text for _, _, text in self.entries("## 5.0.0\n- One\n```\n\n6.0.0\n\n```\n- Two\n")], ["One ``` 6.0.0 ```", "Two"])

    def test_changes_above_the_first_release_are_named(self):
        for top, named in (("## Unreleased\n- Removed `oldThing`", "Unreleased"), ("**6.0.0**\n\n- Removed `oldThing`", "6.0.0"), ("6.0.0\n=====\n- Two", "6.0.0"),
                           ("- Removed `oldThing`", "Removed `oldThing"), ("## Next\nSome prose.", "Next")):
            with self.subTest(top):
                self.log.write_text(f"# Changelog\nAll changes to 5.0 and later.\n\n{top}\n\n## 5.0.0\n- One\n", encoding="utf-8")
                self.assertIn(f'NOT CHECKED: what stands above the first release, under "{named}"', self.delta("--since", "5.0.0"))
        for top in ("", "## [Unreleased]\n", "<!--\n## Next\n- template\n-->\n", "- [Older notes](old.md)\n"):
            with self.subTest(top):
                self.log.write_text(f"# Changelog\nAll notable changes.\n\n{top}\n## 5.0.0\n- One\n", encoding="utf-8")
                self.assertNotIn("stands above", self.delta("--since", "5.0.0"))

    def test_two_and_three_number_releases_are_put_in_one_order(self):
        self.log.write_text("## 2.0.1\n- Newest\n\n## 2.0\n- Removed `oldThing`\n\n## 1.10\n- Older\n\n## 1.9.9\n- Oldest\n", encoding="utf-8")
        out = self.delta("--since", "1.10")
        self.assertIn("latest 2.0.1, looking from 1.10", out)
        self.assertIn("Removed `oldThing`", out)
        self.assertNotIn("Older", out)
        self.assertNotIn("Removed", self.run_tool("delta", "other", "--changelog", str(self.log), "--since", "2.0.0", "--against", "none"))

    def test_bullets_set_in_by_a_space_or_two_are_separate_changes(self):
        self.assertEqual([text for _, _, text in self.entries("## 1.1.0\n\n  - One\n    goes on\n    - part\n  - Two\n")], ["One goes on - part", "Two"])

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

    def test_a_day_written_with_slashes_is_found_in_either_order(self):
        day = datetime.date.today() + datetime.timedelta(days=20)
        for said in (f"{day.month:02}/{day.day:02}/{day.year}", f"{day.day}/{day.month}/{day.year}"):
            out = self.real(docs=self.docs(f"# Page\nSource: https://example.com/{day.year}/a\n\nThe export API is retired on {said}.\n"))
            self.assertIn(f"The export API is retired on {said}.", out[out.index("COMING ON A DATE"):])
        self.assertNotIn("COMING", self.real(docs=self.docs(f"# Page\nSource: https://example.com/a\n\nRead example.com/{day.month:02}/{day.day:02}/{day.year}/post and example.com/{day.month:02}/{day.day:02}/{day.year} first.\n")))

    def test_the_same_dated_words_in_two_sections_are_two_endings(self):
        ends = f"Turns off on {self.ahead()}."
        page = f"# Page\nSource: https://example.com/a\n\n## Review tool\n\n{ends}\n\n{ends}\n\n## Approval gate\n\n{ends}\n"
        out = self.real(docs=self.docs(page))
        self.assertEqual(out.count(ends), 2)  # a repeat inside one section is still one
        self.assertIn(f"Page, under Approval gate: {ends}", out)

    def test_an_option_given_twice_is_refused_because_one_of_the_two_would_not_be_read(self):
        page = self.docs(f"# Page\nSource: https://example.com/a\n\nTurns off on {self.ahead()}.\n")
        for option in ("--docs", "--news", "--changelog", "--without", "--since", "--installed"):
            value = {"--docs": page, "--since": "2.1.352", "--installed": "2.1.352"}.get(option, "none")
            out = self.run_tool("delta", "demo", option, value, option, value, ok=False)
            self.assertIn(f"{option} was given twice", out)

    def test_a_day_ahead_is_found_however_it_is_written(self):
        day = datetime.date.today() + datetime.timedelta(days=20)
        while day.day < 13:
            day += datetime.timedelta(days=1)  # a day no one can take for a month
        ways = {f"{day:%B} {day.day}, {day.year}": True, day.isoformat(): True, f"{day}T00:00Z": True, f"{day:%b} {day.day}, {day.year}": True,
                f"{day:%b}. {day.day} {day.year}": True, f"{day.day} {day:%B} {day.year}": True, f"{day:%B} {day.day}th, {day.year}": True,
                f"gpt-{day}": False, f"{day}-1": False, f"{day.year}-{day.day}-{day.month:02}": False}
        for way, seen in ways.items():
            with self.subTest(way):
                out = self.said(f"The `oldWidget` turns off on {way}.")
                self.assertEqual("COMING ON A DATE" in out, seen)
                if seen:
                    self.assertIn(f"[{day}]", out)
                    self.assertNotIn("COMING", self.said(f"The `oldWidget` turns off not sooner than {way}."))
        self.assertNotIn("COMING", self.said(f"It turned off on {datetime.date.today() - datetime.timedelta(days=3)}."))

    def test_every_month_is_read_long_and_short(self):
        first = datetime.date.today() + datetime.timedelta(days=1)
        for days in range(0, 360, 15):
            day = first + datetime.timedelta(days=days)
            for way in (f"{day:%B} {day.day}, {day.year}", f"{day:%b} {day.day}, {day.year}", f"{day:%b}. {day.day}, {day.year}".replace("Sep.", "Sept.")):
                self.assertEqual(engine().due(f"Ends {way}."), str(day))

    def test_a_page_that_may_be_an_error_or_a_sign_in_is_not_counted_as_read(self):
        words = "word " * 40
        good = self.PAGE.format("Hooks run before the check.")
        for page in ("<html>503 Service Unavailable</html>", f"<!DOCTYPE html>\n<html><body><form>Sign in {words}</form></body></html>", '{"error": "unauthorized", "detail": "' + words + '"}',
                     "Not found", ""):
            with self.subTest(page[:20]):
                for kept in (self.root / "state").glob("*"):
                    kept.unlink()
                self.real(docs=self.docs(good))
                self.settle_all()
                later = "# Changelog\n\n## 2.1.356\n- Fixed a crash\n\n" + self.REAL[self.REAL.index("## 2.1.355"):]
                out = self.real(docs=self.docs(page), log=later)
                self.assertRegex(out, r"documentation   NOT CHECKED: \S+docs\.txt (?:is|holds) .*may be an error or sign-in page")
                self.assertRegex(out, r"its wording     NOT CHECKED")
                self.assertIn("docs.txt", self.settle_all())
                out = self.real(docs=self.docs(good.replace("before", "after") + "\nNew setting `newApprovalGate` since 2.1.356.\n"), log=later)
                self.assertIn("newApprovalGate", out[out.index("IN THE DOCUMENTATION"):out.index("REWORDED")])  # that release is still owed
                self.assertIn("No longer says: Hooks run before", out)  # the good reading was kept
        for page in (good, f"# Guide\n\n{words}", f"# Guide\n\n```html\n<html><body>\n```\n{words}"):
            for kept in (self.root / "state").glob("*"):
                kept.unlink()  # another documentation, not a rewrite of the last one
            self.assertIn("documentation   read, 1 page", self.real(docs=self.docs(page), log=later))

    def test_an_error_page_does_not_take_back_what_the_documentation_said(self):
        self.said(f"The `oldWidget` turns off on {self.ahead()}.")
        self.assertIn("COMING ON A DATE", self.real(docs=self.docs("<html>503 Service Unavailable</html>")))
        self.assertNotIn("COMING ON A DATE", self.said("Nothing ends."))  # control: a real reading does

    # Found by an outside reviewer: an error page in ordinary words was read as documentation.
    PAGES = {"Settings": "The tool has one settings file.\n\nEvery project can hold its own copy.\n\nRead the manual first.",
             "Reports": "Reports go to the output folder.\n\nEach report has a title and a date.\n\nOld reports stay for a month."}
    ERRORS = {"usual words": "Our documentation service is temporarily unavailable. Please try your request again later. We are unable to retrieve this page at the moment. Contact support if it persists.\n",
              "a heading": "# Service unavailable\n\nThe documentation could not be loaded because the server is busy. Please wait a few minutes and then ask for this page once more.\n",
              "no usual words": "Hello there. We are doing some work on this site today, and the pages will be back in the evening. Thank you for your patience and see you soon.\n",
              "a line of the documentation": "The tool has one settings file. The rest of this page is temporarily unavailable. Please try your request again later, or ask for help.\n",
              "long": "This service answers a limited number of requests from one address in one hour, so yours was left out. " * 30}

    def shape(self, pages, marked):
        return "".join(f"# {name}\nSource: https://example.com/{name}\n\n{body}\n\n" if marked else body + "\n\n" for name, body in pages.items())

    def closed_on(self, text):
        for kept in (self.root / "state").glob("*"):
            kept.unlink()
        self.real(docs=self.docs(text))
        self.settle_all()

    def kept_reading(self, name="claude-code.docs.gz"):
        with gzip.open(self.root / "state" / name, "rt", encoding="utf-8") as reading:
            return json.dumps(json.load(reading)["sources"][str(self.root / "docs.txt")]["pages"])

    def test_an_error_page_in_ordinary_words_replaces_nothing(self):
        grown = {**self.PAGES, "Settings": self.PAGES["Settings"] + "\n\nThe switch `alphaMode` turns on the new view."}
        later = "# Changelog\n\n## 2.1.356\n- Fixed a crash\n\n" + self.REAL[self.REAL.index("## 2.1.355"):]
        errors = {**self.ERRORS, "a page title": "# Page not found\nSource: https://example.com/Settings\n\nThis page does not exist, or it was moved to another place.\n"}
        for marked in (True, False):
            for name, error in errors.items():
                with self.subTest(name, marked=marked):
                    self.closed_on(self.shape(self.PAGES, marked))
                    self.real(docs=self.docs(self.shape(grown, marked)))
                    waiting = [i for i, c in self.real_changes().items() if "alphaMode" in c["text"]]
                    self.assertEqual(len(waiting), 1)
                    out = self.real(docs=self.docs(error), log=later)
                    self.assertRegex(out, r"documentation   NOT CHECKED: \S+docs\.txt .*may be an error or sign-in page")
                    self.assertRegex(out, r"its wording     NOT CHECKED")
                    self.assertEqual([i for i, c in self.real_changes().items() if c.get("source") == "page"], waiting)
                    self.assertIn("docs.txt", self.settle_all())  # close names what it never read
                    self.assertIn("alphaMode", self.kept_reading())
                    record = json.loads((self.root / "state" / "claude-code.json").read_text(encoding="utf-8"))
                    self.assertIn(waiting[0], [c["id"] for round_ in record["history"] for c in round_["changes"]])
                    self.assertEqual(record["covered"][str(self.root / "docs.txt")], "2.1.355")  # 2.1.356 is still owed
                    out = self.real(docs=self.docs(self.shape(grown, marked)), log=later)
                    self.assertIn("0 pages changed", out)

    def test_an_error_page_on_the_first_reading_is_not_documentation(self):
        for name in ("usual words", "a heading"):
            with self.subTest(name):
                for kept in (self.root / "state").glob("*"):
                    kept.unlink()
                self.assertIn("documentation   NOT CHECKED", self.real(docs=self.docs(self.ERRORS[name])))
                self.assertFalse((self.root / "state" / "claude-code.docs.gz").exists())
                out = self.real(docs=self.docs(self.shape(self.PAGES, False)))  # control: the real page is the first reading
                self.assertIn("documentation   read, 1 page", out)

    def test_real_changes_to_documentation_are_still_read(self):
        old, gone = self.PAGES, {"Reports": self.PAGES["Reports"]}
        error_help = {**old, "Errors": "Service unavailable means that the server is busy.\n\nPlease try your request again later."}
        for name, before, after, marked, said in (
                ("page added about errors", old, error_help, True, "Errors: New page"), ("the same in one text", old, error_help, False, "Service unavailable means"),
                ("page removed", old, gone, True, "Settings: Page removed"), ("most of one text removed", old, gone, False, "No longer says: The tool has one settings file"),
                ("page renamed", old, {"Options": old["Settings"], **gone}, True, "Options: New page"),
                ("one page, all new words", {"Limits": "Default: 30"}, {"Limits": "Now 60 for each user"}, True, "Now says: Now 60"),
                ("one word in one paragraph", {"A": "word " * 30 + "before the check"}, {"A": "word " * 30 + "after the check"}, False, "after the check"),
                ("most of one text rewritten", old, {"A": "The tool has one settings file.\n\nIt opens in the browser now, and `betaView` shares it with everyone.\n\nOne folder holds it.\n\nNothing else is needed here."}, False, "betaView"),
                ("all but one long line removed", {**old, "Notes": "A note " + "can be long " * 8, "Terms": " ".join(f"term{n} means one thing" for n in range(40))}, {"Notes": "A note " + "can be long " * 8}, False, "No longer says")):
            with self.subTest(name):
                self.closed_on(self.shape(before, marked))
                out = self.real(docs=self.docs(self.shape(after, marked)))
                self.assertRegex(out, r"documentation   read, \d page")
                self.assertIn(said, " ".join(line for c in self.real_changes().values() for line in [c["text"]]))

    def test_a_text_that_no_longer_names_its_pages_must_hold_most_of_what_they_said(self):
        lost = "The tool has one settings file. We are doing some work on this site today, and the other pages will be back in the evening."
        for text, read in ((lost, False), (self.shape(self.PAGES, False), True)):
            with self.subTest(read=read):
                self.closed_on(self.shape(self.PAGES, True))
                self.assertEqual("documentation   read, 1 page" in self.real(docs=self.docs(text)), read)

    # Found by the independent reviewer of that fix.
    def test_one_error_page_among_several_replaces_nothing(self):
        pages = {f"Page{n}": f"Page {n} explains setting number {n} in detail.\n\nIt has a default value of {n}." for n in range(5)}
        grown = {**pages, "Page3": pages["Page3"] + "\n\nThe switch `alphaMode` turns on the new view."}
        error = "Our documentation service is temporarily unavailable. Please try your request again later. We are unable to retrieve this page at the moment."
        self.closed_on(self.shape(pages, True))
        self.real(docs=self.docs(self.shape(grown, True)))
        waiting = [i for i, c in self.real_changes().items() if "alphaMode" in c["text"]]
        self.assertEqual(len(waiting), 1)
        out = self.real(docs=self.docs(self.shape({**pages, "Page3": error}, True)))
        self.assertRegex(out, r"documentation   NOT CHECKED: \S+docs\.txt has a page, Page3, that reads like an error")
        self.assertEqual([i for i, c in self.real_changes().items() if c.get("source") == "page"], waiting)
        self.assertIn("alphaMode", self.kept_reading("claude-code.docs.next.gz"))
        self.assertNotIn("unavailable", self.kept_reading("claude-code.docs.next.gz"))
        # Controls: a page about errors that keeps a line is read, and a rewritten one is read once it is accepted.
        helped = {**grown, "Page3": grown["Page3"] + "\n\nIf the service is unavailable, try again later."}
        self.assertIn("documentation   read, 5 pages", self.real(docs=self.docs(self.shape(helped, True))))
        rewritten = self.docs(self.shape({**grown, "Page3": "Log in with `tool login`, then choose a profile. Profiles replace the old setting."}, True))
        self.assertIn(f"--accept-docs {rewritten}", self.real(docs=rewritten))
        self.assertIn("documentation   read, 5 pages", self.real("--accept-docs", rewritten, docs=rewritten))
        self.assertIn("documentation   read, 5 pages", self.real(docs=rewritten))  # the yes holds for the same text, before any close
        self.assertIn("NOT CHECKED", self.real(docs=self.docs(self.shape({**grown, "Page3": error}, True))).split("its wording")[0])
        long_page = self.docs(self.shape({**grown, "Page3": "Sign in first. " + "Each profile keeps its own folder and its own list of projects. " * 25}, True))
        self.assertIn("documentation   read, 5 pages", self.real(docs=long_page))  # a long page is not an error message

    def test_documentation_that_did_not_change_is_read_whatever_its_lines_look_like(self):
        for name, text in (("no spaces", "\n".join(f"\u914d\u7f6e\u9009\u9879\u7b2c{n}\u9879\u7528\u4e8e\u63a7\u5236\u8f93\u51fa\u683c\u5f0f\u3002" for n in range(2100))),
                           ("a long list of short lines", "\n".join(f"- `--flag-{n}`" for n in range(2100)))):
            with self.subTest(name):
                self.closed_on(text)
                self.assertIn("documentation   read, 1 page", self.real(docs=self.docs(text)))
                out = self.real(docs=self.docs(text + "\n\nThe new switch is `alphaMode` for every report.\n"))
                self.assertIn("documentation   read, 1 page", out)
                self.assertEqual(len([c for c in self.real_changes().values() if "alphaMode" in c["text"]]), 1)
                self.assertIn("NOT CHECKED", self.real(docs=self.docs(self.ERRORS["no usual words"])).split("its wording")[0])  # the error is still refused
        short = "\n".join(["- login", "- logout"] + [f"- `--flag-{n}`" for n in range(30)])  # short lines only, and one reads like trouble
        for kept in (self.root / "state").glob("*"):
            kept.unlink()
        self.assertIn("documentation   read, 1 page", self.real("--accept-docs", self.docs(short), docs=self.docs(short)))
        self.settle_all()
        self.assertIn("documentation   read, 1 page", self.real(docs=self.docs(short)))
        self.assertIn("documentation   read, 1 page", self.real(docs=self.docs(short + "\n- `--flag-new`")))
        gone = "\n".join(short.splitlines()[:20]) + "\nThe rest of this list is temporarily unavailable. Please try again later."
        self.assertIn("NOT CHECKED", self.real(docs=self.docs(gone)).split("its wording")[0])
        flags = [f"- `--flag-{n}`" for n in range(1100)]
        for most, read in ((600, True), (400, False)):  # a list that lost more than half of its lines is not the same list
            with self.subTest(most=most):
                self.closed_on("\n".join(flags))
                out = self.real(docs=self.docs("\n".join(flags[:most]) + "\n\n" + self.ERRORS["no usual words"]))
                self.assertEqual("documentation   read, 1 page" in out, read)
        menu = "Home\nDocs\nSearch\nBlog\n"  # an error page keeps the site's menu, and the menu is most of the lines
        self.closed_on(menu + "The tool has one settings file.\nEvery project can hold its own copy.\nRead the manual before you change it.\n")
        self.assertIn("documentation   read, 1 page", self.real(docs=self.docs(menu + "The tool has one settings file.\nEvery project can hold its own copy.\nRead the manual before you change it.\n")))
        for error in (self.ERRORS["usual words"], self.ERRORS["no usual words"]):
            with self.subTest(error[:20]):
                self.assertIn("NOT CHECKED", self.real(docs=self.docs(menu + error)).split("its wording")[0])

    def test_a_list_with_one_sentence_is_judged_by_its_lines(self):
        for name, body in (("no spaces", "\n".join(f"\u914d\u7f6e\u9009\u9879\u7b2c{n}\u9879\u7528\u4e8e\u63a7\u5236\u8f93\u51fa\u683c\u5f0f\u3002" for n in range(2100))),
                           ("a long list", "\n".join(f"- `--flag-{n}`" for n in range(2100))), ("a short list", "\n".join(f"- `--flag-{n}`" for n in range(40)))):
            with self.subTest(name):
                self.closed_on("All options for release 5.3 are here.\n" + body)
                self.assertIn("documentation   read, 1 page", self.real(docs=self.docs("All options for release 5.4 are here.\n" + body)))  # only the sentence changed
                for error in (self.ERRORS["usual words"], self.ERRORS["no usual words"]):  # the sentence stays and the whole list is gone
                    self.assertIn("NOT CHECKED", self.real(docs=self.docs("All options for release 5.3 are here.\n" + error)).split("its wording")[0])

    def test_a_complete_rewrite_waits_until_it_is_accepted_by_name(self):
        new = "Welcome to version three. Everything about plugins, themes and shortcuts lives here from today, with `gammaMode` as the default for all.\n"
        self.closed_on(self.shape(self.PAGES, False))
        page = self.docs(new)
        self.assertIn(f"run delta again with --accept-docs {page}", self.real(docs=page))
        self.assertIn("is not a documentation source of this run", self.real("--accept-docs", "other.md", docs=page, ok=False))
        out = self.real("--accept-docs", page, docs=page)
        self.assertIn("documentation   read, 1 page", out)
        self.assertIn("gammaMode", out[out.index("REWORDED"):])
        self.assertIn("documentation   read, 1 page", self.real(docs=page))  # it is a good reading now
        self.settle_all()
        self.assertIn("0 pages changed", self.real(docs=page))
        self.assertIn("NOT CHECKED: ", self.real("--accept-docs", self.docs("<html>503</html>"), docs=page).split("its wording")[0])  # a web page is never accepted

    def test_a_day_named_on_a_web_page_is_listed_though_the_page_is_not_counted(self):
        out = self.real(docs=self.docs(f"<html><body><p>The `oldWidget` turns off on {self.ahead()}.</p></body></html>"))
        self.assertIn("turns off", out[out.index("COMING ON A DATE"):])
        self.assertIn("documentation   NOT CHECKED", out)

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
        self.assertIn("first reading, so earlier rewording cannot be seen", self.real(docs=page))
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
        self.assertIn("Gone soon: Page removed.", self.real(docs=page))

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

    SHORT = "JanFebMarAprMayJunJulAugSepOctNovDec"

    def news(self, *posts, feed=False):
        page = self.root / "news"
        days = [(datetime.date.today() - datetime.timedelta(days=ago), slug, title) for ago, slug, title in posts]
        page.write_text("<rss><channel>" + "".join(f"<item><title>{t}</title><link>https://example.com/{s}</link><pubDate>{email.utils.format_datetime(datetime.datetime(d.year, d.month, d.day))}</pubDate></item>"
                        for d, s, t in days) + "</channel></rss>" if feed else
                        "".join(f'<span class="x">{self.SHORT[d.month * 3 - 3:d.month * 3]} {d.day}, {d.year}</span><h2 class="y"><a href="/changelog/{s}">{t}</a></h2>' for d, s, t in days), encoding="utf-8")
        return str(page)

    def test_announcements_are_listed_from_a_page_or_a_feed_and_old_ones_are_not(self):
        for feed in (False, True):
            out = self.real("--news", self.news((2, "off", "It&#39;s off" if not feed else "It's off"), (300, "old", "Long ago"), feed=feed))
            self.assertIn("It's off", out[out.index("ANNOUNCED BY THE MAKER"):])
            self.assertNotIn("Long ago", out)
            self.assertIn("read, 1 in the last 60 days", out)

    def test_an_announcements_page_whose_layout_changed_is_not_no_news(self):
        self.assertRegex(self.real("--news", self.news()), r"announcements   NOT CHECKED: could not read .*no announcements found")

    # Found by independent review of PR 797, each with the neighbours that failed the same way.

    PAGE = "# Safety\nSource: https://code.claude.com/docs/en/safety\n\n{}\n"

    def said(self, *lines, **more):
        return self.real(docs=self.docs(self.PAGE.format("\n".join(lines))), **more)

    def test_two_events_on_one_page_and_day_are_two_changes(self):
        day = self.ahead()
        out = self.said(f"The review tool turns off on {day}.", f"The approval gate will be removed on {day}.")
        self.assertIn("The review tool turns off", out)
        self.assertIn("The approval gate will be removed", out)
        self.assertEqual(sum(c.get("source") == "docs" for c in self.real_changes().values()), 2)
        out = self.said("Added `newGate` in 2.1.354.", "`newGate` blocks writes since 2.1.354.")
        out = out[out.index("IN THE DOCUMENTATION"):out.index("REWORDED")]
        self.assertIn("Added `newGate`", out)
        self.assertIn("blocks writes", out)

    def test_settling_one_event_does_not_settle_another_or_a_new_kind_of_ending(self):
        day = self.ahead()
        self.said(f"The review tool is deprecated and turns off on {day}.")
        review = next(i for text, i in self.real_ids().items() if "review tool" in text)
        self.run_tool("mark", "claude-code", review, "applied", "moved off it")
        out = self.said(f"The review tool will be switched off on {day}.", f"The approval gate turns off on {day}.")
        coming = out[out.index("COMING ON A DATE"):out.index("REWORDED")]
        self.assertIn("approval gate", coming)
        self.assertNotIn("review tool", coming)  # only reworded: settled stays settled
        out = self.said(f"The review tool is deprecated and turns off on {day}.", f"The review tool retires on {day}, except for teams.")
        self.assertIn("except for teams", out)
        self.said(f"The review tool is deprecated and turns off on {day}.")
        out = self.said(f"The review tool is deprecated and turns off on {day}.", f"The review tool turns off on {day}.")
        self.assertIn("review tool turns off", out[out.index("COMING ON A DATE"):out.index("REWORDED")])  # the settled one still stands
        out = self.said(f"The review tool will be removed on {day}.")
        self.assertIn("review tool will be removed", out[out.index("COMING ON A DATE"):out.index("REWORDED")])

    def reworded(self, old, new):
        for kept in (self.root / "state").glob("*"):
            kept.unlink()
        self.said(old)
        return self.said(new)

    def test_code_keeps_every_character(self):
        fence = "```bash\n{}\n```"
        for old, new in (("Run `--foo bar`.", "Run `--foobar`."), ("Match `**/*.js` files", "Match `/*.js` files"),
                         ("Pipe `a|b` on", "Pipe `ab` on"), ("Use `a  b` here", "Use `a b` here"),
                         ("Match `[ab](c)` now", "Match `[ab](d)` now"),
                         (fence.format("if x:\n    a()\n    b()"), fence.format("if x:\n    a()\nb()"))):
            self.assertIn("1 page changed", self.reworded(old, new), new)
        for old, new in (("The  tool **runs** [here](/a).", "The tool runs [here](/b)."), ("| a | b |", "|a   |b|"),
                         (fence.format("run"), "  ```bash\n  run\n  ```")):
            self.assertIn("0 pages changed", self.reworded(old, new), new)

    def test_values_that_trade_places_and_a_repeated_line_are_changes(self):
        out = self.reworded("## Timeout\nDefault: 30\n## Retries\nDefault: 60", "## Timeout\nDefault: 60\n## Retries\nDefault: 30")
        self.assertRegex(out, r"Moved: (Timeout: Default: 60|Retries: Default: 30|Timeout: Default: 30|Retries: Default: 60)")
        self.assertIn("Now says: Default: 60", self.reworded("## A\nDefault: 60\n## B\nDefault: 30", "## A\nDefault: 60\n## B\nDefault: 60"))

    def test_a_shortened_page_says_so_can_be_read_in_full_and_is_not_settled_unread(self):
        out = self.reworded("Start here.", "Start here.\n" + "\n".join(f"Rule {n} is new." for n in range(9)))
        self.assertIn("(+6 more)", out)
        self.assertIn("shortened: read all of it with show", out)
        ident = next(i for i, c in self.real_changes().items() if c.get("source") == "page")
        full = self.run_tool("show", "claude-code", ident)
        for n in range(9):
            self.assertIn(f"Now says: Rule {n} is new.", full)
        self.run_tool("mark", "claude-code", "rest", "irrelevant", "read")
        self.assertIsNone(self.real_changes()[ident].get("disposition"))
        self.run_tool("show", "claude-code", "nothere", ok=False)

    def test_a_name_that_is_gone_from_the_same_files_is_no_longer_reported(self):
        self.delta("--since", "1.9.0")
        (self.code / "ext.ts").write_text("pi.on(newThing)\n", encoding="utf-8")
        out = self.delta()
        self.assertNotIn("TOUCHES YOUR CODE", out)
        self.assertFalse(any(c.get("touches") for c in self.record()["changes"].values()))

    def test_a_file_that_could_not_be_read_is_not_a_file_without_the_name(self):
        self.delta("--since", "1.9.0")
        (self.code / "ext.ts").write_text("x" * 1_000_001, encoding="utf-8")  # too large to open now
        (self.code / "b.ts").write_text("nothing\n", encoding="utf-8")
        out = self.delta()
        self.assertRegex(out, r"your code .*NOT CHECKED: could not read .*ext\.ts")
        self.assertIn("ext.ts:2", out)

    def test_every_folder_given_is_searched_however_it_is_given(self):
        other = self.root / "other"
        other.mkdir()
        (other / "b.py").write_text("x = 1\n", encoding="utf-8")
        for more in ((str(other),), ("--against", str(other))):
            with self.subTest(more):
                out = self.delta("--since", "1.9.0", *more) if len(more) > 1 else self.run_tool(
                    "delta", "demo", "--changelog", str(self.log), "--since", "1.9.0", "--against", str(self.code), *more)
                self.assertIn("1 touch your code", out)
                self.assertIn("2 files read", out)
        self.assertIn("turned off with --against none", self.real("--against", "none", "--against", "none"))

    def test_matches_from_an_earlier_run_say_so(self):
        self.delta("--since", "1.9.0")
        out = self.run_tool("delta", "demo", "--changelog", str(self.log))
        self.assertIn(f"NOT CHECKED: pass --against. Matches below are from {datetime.date.today()}", out)

    # The project scanned first is the wrong one, the round is settled, then the right project is scanned.
    # Everything below must hold whether the wrong project is empty or looks real.
    WRONG = {"empty": {}, "unsupported": {"app.go": "oldHookName()\n"}, "too large": {"big.ts": "x" * 1_000_001},
             "real": {"app.js": "somethingElse()\n", "README.md": "Another project.\n"}}

    def wrong(self, kind):
        """A fresh record and a wrong project of this kind."""
        for kept in (self.root / "state").glob("*"):
            kept.unlink()
        folder = self.root / f"wrong {kind}"
        folder.mkdir(exist_ok=True)
        for name, text in self.WRONG[kind].items():
            (folder / name).write_text(text, encoding="utf-8")
        return folder

    def look(self, *folders, ok=True):
        return self.run_tool("delta", "demo", "--changelog", str(self.log), "--against", *map(str, folders), ok=ok)

    def start(self, kind):
        return self.run_tool("delta", "demo", "--changelog", str(self.log), "--since", "1.9.0", "--against", str(self.wrong(kind)))

    def assert_lead(self, out):
        self.assertIn("1 touch your code", out)
        self.assertIn("ext.ts:2", out[out.index("TOUCHES YOUR CODE"):])

    def test_a_project_with_nothing_to_read_is_not_assessed_and_cannot_settle_in_bulk_or_close(self):
        for kind in ("empty", "unsupported", "too large"):
            with self.subTest(kind):
                out = self.start(kind)
                self.assertIn("your code was not assessed", out)
                self.assertIn("NOT CHECKED: no file this tool reads under", out)
                self.assertNotIn("0 touch", out)
                self.assertNotIn("identifier matches", out)
                self.assertIn("No file of yours was read", self.run_tool("mark", "demo", "rest", "irrelevant", "nothing here", ok=False))
                self.assertIn("No file of yours was read", self.run_tool("status", "demo"))
                self.run_tool("mark", "demo", ",".join(self.ids().values()), "irrelevant", "nothing here")
                self.assertIn("baseline stays at 1.9.0", self.run_tool("close", "demo", ok=False))
                self.assertEqual((self.record()["baseline"], self.record()["history"]), ("1.9.0", []))
                self.assert_lead(self.look(self.code))

    def test_a_wrong_project_that_looks_real_cannot_hide_the_lead_in_the_right_one(self):
        for closed in (False, True):
            with self.subTest(closed=closed):
                out = self.start("real")
                self.assertIn("0 identifier matches in the 2 files read", out)
                self.run_tool("mark", "demo", ",".join(self.ids().values()), "irrelevant", "nothing here")
                if closed:
                    self.run_tool("close", "demo")
                    self.assertEqual(self.record()["baseline"], "2.1.0")
                out = self.look(self.code)
                self.assert_lead(out)
                self.assertIn("you settled it as irrelevant on", out)
                self.assertIn("before these files were read: nothing here", out)
                self.assertNotIn("Plain change", out)  # what names nothing here stays settled
                self.assert_lead(self.look(self.code))  # and it stays until it is settled
                self.assertIn("still open", self.run_tool("close", "demo", ok=False))
                if closed:
                    self.assertEqual({c["disposition"] for c in self.record()["history"][0]["changes"]}, {"irrelevant"})

    def test_a_use_added_after_a_decision_opens_it_again_unless_it_was_applied(self):
        used = (self.code / "ext.ts").read_text(encoding="utf-8")
        for subject, disposition, again in (("demo", "irrelevant", True), ("demo2", "applied", False)):
            with self.subTest(disposition):
                look = lambda: self.run_tool("delta", subject, "--changelog", str(self.log), "--since", "1.9.0", "--against", str(self.code))
                self.ship("ext.ts", "x = 1\n")
                look()
                ids = {c["text"][:7]: i for i, c in json.loads((self.root / "state" / f"{subject}.json").read_text(encoding="utf-8"))["changes"].items()}
                self.run_tool("mark", subject, ",".join(ids.values()), disposition, "decided")
                self.assertIn("3 already settled", look())  # control: nothing new, nothing opens
                self.ship("ext.ts", used)
                out = look()
                self.assertIn("2 already settled, 1 touch your code" if again else "3 already settled", out)
                if again:  # settled with the use in view, it stays settled
                    self.run_tool("mark", subject, ids["Renamed"], "irrelevant", "seen")
                    self.assertIn("3 already settled", look())

    def test_a_file_that_is_not_utf_8_text_is_reported_not_searched_as_empty(self):
        self.assertNotIn("could not read", self.delta("--since", "1.9.0"))
        path = self.code / "ext.ts"
        path.write_bytes(path.read_text(encoding="utf-8").encode("utf-16"))
        self.assertIn("could not read " + str(path), self.delta())

    def flags(self, name, text, subject="claude-code"):
        """What a run says after a release removed two flags, with this one file as your code."""
        for old in self.code.iterdir():
            old.unlink()
        self.ship(name, text)
        self.log.write_text("## 3.0.0\n- Removed the `--output-format` flag and `--print`\n", encoding="utf-8")
        return self.run_tool("delta", subject, "--changelog", str(self.log), "--since", "2.0.0", "--against", str(self.code), "--docs", "none", "--news", "none")

    def test_a_removed_flag_that_the_tool_gets_is_found(self):
        for name, text in (
            ("run.sh", "claude -p hi --output-format json\n"),
            ("run.sh", "set -e\nFOO=1 /usr/local/bin/claude -p hi \\\n  --model x \\\n  --output-format json\n"),
            ("run.sh", "x=$(cat a | claude --output-format json | jq .)\n"),
            ("run.sh", "if ready; then npx -y @anthropic-ai/claude-code@latest --output-format=json; fi\n"),
            ("run.ps1", "& \"C:\\Tools\\claude.exe\" -p hi `\n  --output-format json\n"),
            ("run.py", "subprocess.run([\n    'claude',\n    '-p',\n    '--output-format',\n    'json',\n])\n"),
            ("run.json", '{\n  "command": "claude",\n  "args": [\n    "-p",\n    "--output-format"\n  ]\n}\n'),
            ("ci.yml", "steps:\n  - run: claude -p hi --output-format json\n"),
            ("run.sh", "claude -p \"do this; then | that && don't stop -- here\" --output-format json\n"),
            ("run.json", '{"ai": "claude -p \\"a; b\\" --output-format json"}\n'),
            ("run.sh", "timeout -k 5 60 claude -p hi --output-format json\n"),
            ("run.sh", "ls | xargs -n 1 claude -p --output-format json\n"),
            ("run.py", "run(['claude', '-p', 'a; b', '--output-format', 'json'])\n"),
            ("run.sh", "claude -p \"Read it. Then don't stop\" --output-format json\n"),
            ("run.sh", "TOOL=other claude -p hi --output-format json\n"),
            ("run.sh", "claude -p hi 2>&1 --output-format json\n"),
            ("run.sh", "claude -p hi &> log --output-format json\n"),
            ("run.sh", "claude -p hi >& log --output-format json\n"),
            ("run.sh", "other & claude --output-format json\n"),
            ("run.sh", "claude -p 'a & b' --output-format json &\n"),
            ("run.sh", "TOOL=claude claude -p hi --output-format json\n"),
            ("run.toml", "command=claude --output-format json\n"),
            ("run.py", "spawn(executable='claude', args=['--output-format', 'json'])\n"),
            ("run.sh", "claude mcp list; claude -p hi --output-format json | other --output-format json\n"),
        ):
            with self.subTest(text):
                out = self.flags(name, text)
                self.assertIn("TOUCHES YOUR CODE", out)
                self.assertIn("touches --output-format", out)
                self.assertIn("1 touch your code", out)

    def test_the_same_flag_given_to_another_tool_is_not_called_an_impact(self):
        for name, text in (
            ("run.sh", "gcloud projects list --output-format json\n"),
            ("run.sh", "claude -p hi | other --output-format json\n"),
            ("run.sh", "claude -p hi\nother --output-format json\n"),
            ("run.sh", "claude mcp add x -- other --output-format json\n"),
            ("run.sh", "ls ~/.claude/logs --output-format json\n"),
            ("run.py", "both = [\n    ['claude', '-p'],\n    ['other', '--output-format', 'json'],\n]\n"),
            ("run.sh", "git commit -m \"claude\" --output-format json\n"),
            ("run.json", '{"ai": "claude -p hi; other --output-format json"}\n'),
            ("run.sh", "RUN=\"claude -p hi\" other --output-format json\n"),
            ("run.py", "run(['claude', '-p']); run(['other', '--output-format', 'json'])\n"),
            ("notes.md", "claude isn't the one; other --output-format json\n"),
            ("run.sh", "claude -p \"a; b\"; other --output-format json\n"),
            ("notes.md", "claude is a tool. Run other --output-format json.\n"),
            ("run.json", '{"claude": 1, "other": "other --output-format json"}\n'),
            ("run.sh", "claude -p 'x' & other --output-format json\n"),
            ("run.sh", "true >& claude --output-format json\n"),
            ("run.sh", "true &> claude --output-format json\n"),
            ("run.sh", "TOOL=claude other --output-format json\n"),
            ("run.sh", "TOOL='/usr/bin/claude' other --output-format json\n"),
            ("run.py", "run(['claude', 'mcp', 'add', 'x', '--', 'other', '--output-format'])\n"),
            ("run.json", '{\n  "a": {\n    "command": "claude",\n    "args": []\n  },\n  "b": {\n    "command": "other",\n    "args": ["--output-format"]\n  }\n}\n'),
        ):
            with self.subTest(text):
                out = self.flags(name, text)
                self.assertNotIn("TOUCHES YOUR CODE", out)
                self.assertIn("0 touch your code, 1 named in your files", out)  # said, so nobody has to guess that it was seen
                self.assertIn("no sign that this tool gets it", out)

    def test_one_very_long_line_does_not_stall_the_run(self):
        """Limits are generous for a slow machine. Reading the line again from each separator or flag takes many minutes."""
        for text in ('var a=f("x",1);if(b||c){return d};' * 12_000 + 'f("--output-format")', "claude; " + 'x "a;b" --output-format | ' * 15_000,
                     "claude;" + "a=b" * 100_000 + "(c" * 150_000 + " --output-format"):
            with self.subTest(text[:40]):
                began = time.monotonic()
                self.assertIn("1 named in your files", self.flags("vendor.min.js", text))
                self.assertLess(time.monotonic() - began, 30)

    def test_a_longer_flag_or_a_common_word_of_another_tool_is_no_match(self):
        for text in ("claude --output-format-version 2\n", "claude ---output-format\n", "other --print\n"):
            with self.subTest(text):
                self.assertIn("0 identifier matches", self.flags("run.sh", text))
        self.assertIn("touches --print", self.flags("run.sh", "claude --print hi\n"))  # control: the tool gets it

    def test_a_common_word_flag_is_named_when_the_file_mentions_the_tool(self):
        for name, text in (("run.sh", "\"$CLAUDE\" -p hi --print\n"), ("run.sh", "ARGS='-p --print'\nclaude $ARGS\n"),
                           ("run.py", "import claude_tools\nclaude_tools.run(['--print'])\n")):
            with self.subTest(text):
                out = self.flags(name, text)
                self.assertIn("0 touch your code, 1 named in your files", out)
                self.assertIn("no sign that this tool gets it", out)

    def test_a_flag_of_another_tool_does_not_open_a_settled_change(self):
        for text, opens in (("other --output-format json\n", False), ("claude --output-format json\n", True)):
            with self.subTest(text):
                self.flags("run.sh", "true\n")
                record = json.loads((self.root / "state" / "claude-code.json").read_text(encoding="utf-8"))
                self.run_tool("mark", "claude-code", ",".join(record["changes"]), "irrelevant", "not used")
                self.assertIn("1 touch your code" if opens else "1 already settled, no open change", self.flags("run.sh", text))

    @unittest.skipIf(sys.platform == "win32", "making a link needs a privilege on Windows")
    def test_a_linked_folder_is_read_once_and_never_brings_in_what_is_left_out(self):
        self.assertNotIn("shinyThing:", self.delta("--since", "1.9.0"))  # control: nothing linked yet
        real = self.code / "real"
        for name, text in (("hooks/a.ts", "x(shinyThing)\n"), ("node_modules/b.ts", "x(shinyThing)\n"), ("secrets/deep/d.ts", "x(shinyThing)\n"),
                           ("secrets/c.ts", "x(shinyThing)\n"), ("token.ts", "x(shinyThing)\n")):
            (real / name).parent.mkdir(parents=True, exist_ok=True)
            (real / name).write_text(text, encoding="utf-8")
        os.symlink(real / "hooks", self.code / "linked")
        os.symlink(self.code, self.code / "loop")
        os.symlink("..", real / "up")
        os.symlink(real / "node_modules", self.code / "vendor")
        os.symlink("real/secrets", self.code / "plain")
        os.symlink("loop/real/secrets/deep", self.code / "inner")
        os.symlink(real / "token.ts", self.code / "config.ts")
        out = self.delta()
        self.assertNotIn("d.ts", out)
        self.assertNotIn("config.ts:", out)
        self.assertIn("credential-like names 3", out)
        for name in ("inner", "plain", "vendor"):
            self.assertIn(f"{name}{os.sep}", out)
        self.assertEqual(out.count(f"{os.sep}a.ts:1"), 1)
        self.assertNotIn("b.ts", out)
        self.assertNotIn("c.ts", out)
        self.assertIn("2 files read", out)
        self.assertNotIn("leads out of the folder", out)

    @unittest.skipIf(sys.platform == "win32", "making a link needs a privilege on Windows")
    def test_a_link_out_of_the_folder_you_named_is_not_followed_and_is_said(self):
        away = self.root / "away"
        away.mkdir()
        (away / "a.ts").write_text("x(shinyThing)\n", encoding="utf-8")
        (away / "package.json").write_text('{"pi": {"extensions": ["./x.ts"]}}', encoding="utf-8")
        os.symlink(self.code / "ext.ts", away / "back.ts")
        for name, target in (("folder", away), ("up", "../away"), ("file.ts", away / "a.ts"), ("host", "//host/share"),
                             ("there-and-back.ts", "../away/back.ts"), ("round", "round")):
            with self.subTest(name):
                os.symlink(target, self.code / name)
                out = self.delta("--since", "1.9.0")
                self.assertIn(f"NOT CHECKED: {self.code / name}: a link that leads out of the folder you named is not followed", out)
                self.assertNotIn("shinyThing:", out)
                self.assertNotIn("(extension)", out)
                self.assertIn("1 touch your code", out)  # the rest is still read
                (self.code / name).unlink()
        os.symlink(away, self.code / "folder")
        os.symlink("folder/a.ts", self.code / "twice.ts")
        self.assertIn("twice.ts", self.delta("--since", "1.9.0"))
        # What the message says to do: name that folder too.
        out = self.delta("--since", "1.9.0", "--against", str(away))
        self.assertIn(f"{away / 'a.ts'}:1", out)
        self.assertNotIn("leads out of the folder", out)

    def test_a_link_to_a_windows_host_or_drive_is_judged_by_its_text_alone(self):
        links = {r"C:\work\proj\a": r"\\?\UNC\host\share", r"C:\work\proj\b": r"\\host\share\x", r"C:\work\proj\c": "//host/share", r"C:\work\proj\d": r"D:\x",
                 r"C:\work\proj\e": r"\\?\C:\work\proj\lib", r"C:\work\proj\f": r"..\PROJ\lib\x.ts", r"C:\work\proj\g": r"\work\proj\lib", r"C:\work\proj\h": "a",
                 r"C:\work\proj\i": r"lib\.. \.. \other", r"C:\work\proj\j": r"\\.\pipe\x", r"C:\work\proj\k": "D:x", r"C:\work\proj\l": r"..\proj2\x", r"C:\work\proj\m": "../../work/proj/lib",
                 r"C:\work\proj\n": r"\??\UNC\host\share", r"C:\work\proj\o": r"D:\alias\lib", r"C:\work\proj\p": r"o\..\lib", r"C:\work\proj\q": r"sub\..\lib"}
        asked = []
        target = lambda path: asked.append(path) or {k.lower(): v for k, v in links.items()}.get(path.lower())
        ends = {name[-1]: engine().led_to(name, [(r"C:\work\proj", r"D:\alias")], target, ntpath) for name in links}
        self.assertEqual({name for name, end in ends.items() if end is None}, set("abcdhijklnp"))
        self.assertEqual({ends[name].lower() for name in "egmoq"}, {r"c:\work\proj\lib"})
        self.assertEqual(ends["f"].lower(), r"c:\work\proj\lib\x.ts")
        self.assertEqual([path for path in asked if not (path.lower() + "\\").startswith("c:\\work\\proj\\")], [])  # nothing outside is asked about

    @unittest.skipIf(sys.platform == "win32", "making a link needs a privilege on Windows")
    def test_a_link_inside_a_project_whose_own_path_looks_like_a_secret_is_read(self):
        project = self.root / "secret-santa"
        (project / "lib").mkdir(parents=True)
        (project / "app").mkdir()
        (project / "lib" / "a.ts").write_text("x(shinyThing)\n", encoding="utf-8")
        os.symlink(project / "lib", project / "app" / "lib")
        out = self.run_tool("delta", "demo", "--changelog", str(self.log), "--since", "1.9.0", "--against", str(project))
        self.assertIn(str(Path("lib", "a.ts")) + ":1", out)
        self.assertNotIn(f"lib{os.sep},", out)
        self.assertNotIn("folders skipped", out)

    def test_an_older_changelog_never_moves_the_record_back(self):
        self.delta("--since", "1.9.0")
        self.run_tool("mark", "demo", ",".join(self.ids().values()), "irrelevant", "read")
        self.run_tool("close", "demo")
        before = (self.root / "state" / "demo.json").read_bytes()
        new = self.log.read_text(encoding="utf-8")
        self.log.write_text("## 2.0.0\n- Plain change with no names\n", encoding="utf-8")
        self.assertIn("ends at 2.0.0, before 2.1.0", self.delta(ok=False))
        self.assertEqual((self.root / "state" / "demo.json").read_bytes(), before)
        self.log.write_text(new, encoding="utf-8")
        self.delta()  # control: the current one still runs

    def test_notes_that_end_before_the_installed_version_are_not_counted_as_covering_it(self):
        self.delta("--installed", "2.2.0")
        self.assertEqual(self.record()["baseline"], "2.1.0")
        self.log.write_text("## 2.2.0\n- Late note on `lateThing`\n" + self.log.read_text(encoding="utf-8"), encoding="utf-8")
        self.assertIn("lateThing", self.delta("--installed", "2.2.0"))

    def test_two_real_changes_whose_short_ids_were_equal_are_both_kept(self):
        self.log.write_text("""## 2.1.336
- [VSCode] Changed the plan title in the new look to bring back the plan tab, with comments while the plan waits for approval
## 2.1.269
- Changed skills synced from claude.ai in cloud sessions to be named `anthropic-skills:<name>`, matching Claude Desktop; the bare name still works when nothing else uses it
""", encoding="utf-8")
        self.delta("--since", "2.1.268")
        self.assertEqual(len(self.record()["changes"]), 2)

    def test_a_decision_covers_every_project_it_was_made_for_and_no_other(self):
        self.start("real")
        self.run_tool("mark", "demo", ",".join(self.ids().values()), "irrelevant", "nothing here")
        self.run_tool("close", "demo")
        self.look(self.code)
        self.run_tool("mark", "demo", self.ids()["Renamed"], "applied", "moved to the new name")
        self.run_tool("close", "demo")
        for folders in ((self.root / "wrong real",), (self.code,), (self.code / "ext.ts",), (self.code, self.root / "wrong real")):
            self.assertIn("0 changes", self.look(*folders))
        third = self.root / "code two"  # its name starts like a folder that was read
        third.mkdir()
        (third / "ext.ts").write_text("oldHookName\n", encoding="utf-8")
        self.assertIn("1 touch your code", self.look(third))
        fourth = self.root / "fourth"  # a line that says it was replaced is listed for reading, as on a first scan
        fourth.mkdir()
        (fourth / "NOTES.md").write_text("This replaces `oldHookName`.\n", encoding="utf-8")
        self.run_tool("mark", "demo", self.ids()["Renamed"], "applied", "moved to the new name")
        self.run_tool("close", "demo")
        self.assertIn("NOTES.md:1", self.look(fourth))
        self.assertIn("moved to the new name", self.run_tool("show", "demo", self.ids()["Renamed"]))

    def test_two_projects_that_both_use_a_name_do_not_open_each_other_again(self):
        other = self.root / "other.ts"  # a project can be one file
        other.write_text("oldHookName\n", encoding="utf-8")
        for target in (other, self.code):
            self.assertIn("1 touch your code", self.look(target) if target != other else self.look(target, "--since", "1.9.0"))
            self.run_tool("mark", "demo", ",".join(self.ids().values()), "irrelevant", "read")
            self.run_tool("close", "demo")
        for target in (other, self.code, other):
            self.assertIn("0 changes", self.look(target))

    def test_a_wider_folder_brings_in_only_what_was_not_read_before(self):
        self.ship("src/a.ts", "plain\n")
        self.ship("tests/b.ts", "oldHookName\n")
        self.run_tool("delta", "demo", "--changelog", str(self.log), "--since", "1.9.0", "--against", str(self.code / "src"))
        self.run_tool("mark", "demo", "rest", "irrelevant", "src does not use them")
        self.run_tool("mark", "demo", self.ids()["Renamed"], "irrelevant", "src does not use it")
        self.run_tool("close", "demo")
        self.assertIn("0 changes", self.look(self.code / "src"))
        self.assertIn("1 touch your code", self.look(self.code))

    def test_the_last_project_scanned_in_a_round_does_not_speak_for_the_one_before(self):
        wrong = self.wrong("real")
        self.delta("--since", "1.9.0")
        self.look(wrong)
        self.run_tool("mark", "demo", ",".join(self.ids().values()), "irrelevant", "nothing in the second")
        self.run_tool("close", "demo")
        self.assert_lead(self.look(self.code))

    def test_one_folder_that_could_not_be_assessed_is_named_beside_one_that_was(self):
        empty = self.wrong("empty")
        out = self.delta(str(empty), "--since", "1.9.0")
        self.assertIn("1 touch your code", out)
        self.assertIn(f"NOT CHECKED: no file this tool reads under {empty}", out)
        self.run_tool("mark", "demo", ",".join(self.ids().values()), "irrelevant", "read")
        self.assertIn(f"your code under {empty}", self.run_tool("close", "demo"))
        (empty / "a.ts").write_text("shinyThing\n", encoding="utf-8")
        self.assertIn("1 touch your code", self.look(self.code, empty))

    def test_a_run_says_how_much_it_read_and_what_it_left_out(self):
        for name in ("main.go", "util.go", "LICENSE", "package-lock.json", "node_modules/x/index.js", "auth/login.ts"):
            self.ship(name, "oldHookName\n")
        out = self.delta("--since", "1.9.0")
        line = next(line for line in out.splitlines() if line.startswith("  your code"))
        self.assertIn("1 file read", line)
        self.assertIn("NOT CHECKED: 5 files not opened (.go 2, changelogs and lock files 1, credential-like names 1, no extension 1)", line)
        self.assertIn(f"folders skipped: auth{os.sep}, node_modules{os.sep}", line)

    def test_new_changes_are_not_settled_on_the_strength_of_an_older_scan(self):
        self.settle_and_close()
        self.log.write_text("## 2.2.0\n- Changed `freshThing`\n" + LOG, encoding="utf-8")
        out = self.run_tool("delta", "demo", "--changelog", str(self.log))
        self.assertIn("your code was not assessed", out)
        self.run_tool("mark", "demo", "rest", "irrelevant", "read", ok=False)
        self.look(self.code)
        self.run_tool("mark", "demo", "rest", "irrelevant", "read")
        self.run_tool("close", "demo")
        self.assertEqual(self.record()["baseline"], "2.2.0")

    def test_no_change_is_settled_with_a_part_of_it_unseen(self):
        long = "Improved a thing " + "and another " * 200 + "TAILMARK"
        self.log.write_text(f"## 3.0.0\n- {long}\n- Windows: {long}\n- macOS: {long}\n- Fixed skills: {long}\n", encoding="utf-8")
        self.ship("SKILL.md", "x\n")
        self.assertEqual(self.delta("--since", "2.1.0").count("TAILMARK"), 4)
        self.assertEqual(self.run_tool("status", "demo").count("TAILMARK"), 4)

    def test_no_code_to_check_has_to_be_said_and_still_hides_nothing(self):
        out = self.run_tool("delta", "demo", "--changelog", str(self.log), "--since", "1.9.0", "--against", "none")
        self.assertIn("your code was not assessed", out)
        self.assertIn("NOT CHECKED: turned off with --against none", out)
        self.run_tool("mark", "demo", ",".join(self.ids().values()), "irrelevant", "no code yet")
        self.assertIn("your code", self.run_tool("close", "demo"))
        self.assertEqual(self.record()["baseline"], "2.1.0")
        self.assert_lead(self.look(self.code))

    def settle_all(self):
        self.run_tool("mark", "claude-code", ",".join(self.real_changes()), "irrelevant", "read")
        return self.run_tool("close", "claude-code")

    def test_documentation_missed_in_a_closed_round_is_still_owed(self):
        for missed in ("none", str(self.root / "docs.txt")):
            for kept in (self.root / "state").glob("*"):
                kept.unlink()
            (self.root / "docs.txt").unlink(missing_ok=True)
            self.real(docs=missed)
            self.assertIn("Closed without: ", self.settle_all())
            out = self.said("New setting `newApprovalGate` since 2.1.354.")
            self.assertIn("newApprovalGate", out[out.index("IN THE DOCUMENTATION"):])
            self.assertIn("Read further back than 2.1.355", out)
            self.settle_all()
            self.assertNotIn("Read further back", self.said("New setting `newApprovalGate` since 2.1.354."))  # paid once

    def test_a_reading_covers_only_the_release_it_saw(self):
        self.said("Nothing here.")
        self.settle_all()
        (self.root / "docs.txt").unlink()
        later = "# Changelog\n\n## 2.1.356\n- Fixed a crash\n\n" + self.REAL[self.REAL.index("## 2.1.355"):]
        self.real(log=later, docs=str(self.root / "docs.txt"))
        self.settle_all()
        out = self.said("New setting `newApprovalGate` since 2.1.356.", log=later)
        self.assertIn("newApprovalGate", out[out.index("IN THE DOCUMENTATION"):out.index("REWORDED")])

    def test_one_source_that_fails_does_not_reset_the_others(self):
        page = lambda name, line: f"# {name}\nSource: https://example.com/{name}\n\n{line}\n"
        with unittest.mock.patch.dict(os.environ, {"BINNACLE_STATE_DIR": str(self.root / "state")}):
            close = lambda: os.replace(engine().snapshot("two", waiting=True), engine().snapshot("two"))
            engine().compare_docs("two", {"a": page("a", "Older a."), "b": page("b", "Old b.")}, "1.0.0")
            close()
            engine().compare_docs("two", {"a": page("a", "Old a.")}, "1.0.0")
            close()
            found, said = engine().compare_docs("two", {"a": page("a", "New a.")}, "1.0.0")
            self.assertEqual([c["text"] for c in found], ["a: Now says: New a. No longer says: Old a."])
            found, said = engine().compare_docs("two", {"a": page("a", "New a."), "b": page("b", "New b.")}, "1.0.0")
            self.assertEqual(len(found), 2)
            self.assertNotIn("first reading", said)

    def test_announcements_missed_in_a_closed_round_are_still_owed(self):
        self.real("--news", str(self.root / "missing"))
        self.assertIn("missing", self.settle_all())
        path = self.root / "state" / "claude-code.json"
        record = json.loads(path.read_text(encoding="utf-8"))
        record["history"][0]["on"] = str(datetime.date.today() - datetime.timedelta(days=100))
        path.write_text(json.dumps(record), encoding="utf-8")
        out = self.real("--news", self.news((90, "off", "It turns off"), (300, "old", "Long ago")))
        self.assertIn("It turns off", out)
        self.assertNotIn("Long ago", out)

    def test_reopening_leaves_the_history_as_it_was_and_shows_until_settled(self):
        self.settle_a_hook()
        before = self.record()["history"]
        self.log.write_text("## 1.2.0\n- Removed `newHookName` (added in 1.1.0)\n" + self.log.read_text(encoding="utf-8"), encoding="utf-8")
        for _ in range(3):
            out = self.delta()
            again = out[out.index("OPEN AGAIN"):]
            self.assertRegex(again, r"you settled it as applied on \S+: moved to it")
            self.assertIn("1.2.0", again)
        self.assertEqual(self.record()["history"], before)
        self.run_tool("mark", "demo", ",".join(self.record()["changes"]), "applied", "moved back")
        self.run_tool("close", "demo")
        self.assertEqual(self.record()["history"][0], before[0])
        self.assertNotIn("OPEN AGAIN", self.delta("--since", "1.0.0"))

    def settle_a_hook(self):
        self.log.write_text("## 1.1.0\n- Added `newHookName`\n## 1.0.0\n- Initial\n", encoding="utf-8")
        self.delta("--since", "1.0.0")
        self.run_tool("mark", "demo", ",".join(self.record()["changes"]), "applied", "moved to it")
        self.run_tool("close", "demo")

    def test_everything_still_open_is_listed_again(self):
        self.real(docs=self.docs(self.ADVISOR.format(day=self.ahead())))
        path = self.root / "state" / "claude-code.json"
        record = json.loads(path.read_text(encoding="utf-8"))
        ident = next(i for i, c in record["changes"].items() if c.get("due"))
        record["changes"][ident].update(due="2026-01-01", section="2026-01-01")  # the day came before anyone settled it
        path.write_text(json.dumps(record), encoding="utf-8")
        out = self.said("The page says something else now.")
        self.assertIn(ident, out)
        self.assertNotIn("COMING ON A DATE", out)

    def test_a_windows_console_encoding_does_not_stop_the_list(self):
        self.log.write_text(LOG + "\n## 1.8.0\n- Changed the arrow \u2192 and \u4e2d\n", encoding="utf-8")
        env = {**os.environ, "BINNACLE_STATE_DIR": str(self.root / "state"), "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"}
        done = subprocess.run([sys.executable, str(TOOL), "delta", "demo", "--changelog", str(self.log), "--since", "1.7.0"],
                              capture_output=True, env=env)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("\u2192", done.stdout.decode("utf-8"))

    def test_one_bad_file_is_said_and_never_stops_the_run(self):
        self.ship("ok/package.json", '{"pi": {"extensions": ["./x.ts"]}}')
        for name, text, said in (("deep/package.json", "[" * 100_000, "not valid JSON"), ("deep/hooks.json", '{"a":' * 100_000, "not valid JSON"),
                                 ("half/package.json", "{", "not valid JSON"), ("big/package.json", " " * 1_000_001 + "{}", "could not read"),
                                 ("wide/hooks.json", "\0{}", "could not read")):
            with self.subTest(name + text[:3]):
                self.ship(name, text)
                out = self.delta("--since", "1.9.0")
                self.assertIn("1 touch your code", out)
                self.assertIn("(extension)", out)  # the good one still counts
                self.assertRegex(out, f"NOT CHECKED:[^;]*{said}" if said.startswith("could") else f"NOT CHECKED: [^;]*{said}")
                self.assertIn(str(self.code / name), out)
                (self.code / name).unlink()

    @unittest.skipUnless(hasattr(os, "mkfifo"), "needs a named pipe")
    def test_a_pipe_is_not_waited_for(self):
        os.mkfifo(self.code / "package.json")
        out = self.delta("--since", "1.9.0")
        self.assertIn(f"could not read {self.code / 'package.json'}", out)
        self.assertIn("1 touch your code", out)

    HIDDEN = "\x1b[2J\x07\x9b\u202e\u200b\U000e0041"

    def test_what_a_source_or_a_file_name_says_cannot_steer_the_terminal(self):
        self.log.write_text(f"## 3.0.0\n### Fix{self.HIDDEN}ed\n- Added{self.HIDDEN} `shinyThing` caf\u00e9 \U0001f468\u200d\U0001f469 \u65e5\u672c\tx\n", encoding="utf-8")
        page = self.root / "docs.md"
        page.write_text(f"# Page{self.HIDDEN}\nSource: https://example.com/a\n\nTurns off on {self.ahead()}{self.HIDDEN}.\n", encoding="utf-8")
        self.ship("a.ts", "shinyThing\n")
        out = self.delta("--since", "2.1.0", "--docs", str(page))
        out += self.run_tool("status", "demo") + self.run_tool("show", "demo", ",".join(self.record()["changes"]))
        self.assertIn("caf\u00e9 \U0001f468\u200d\U0001f469 \u65e5\u672c\tx", out)  # ordinary text stays as it is
        self.assertIn("Turns off", out)
        self.assertIn("\\x1b[2J\\x07\\x9b\\u202e\\u200b\\U000e0041", out)
        self.assertEqual([c for c in self.HIDDEN if c in out and c not in "[2J"], [])
        self.assertIn("\x1b", json.dumps(self.record(), ensure_ascii=False).encode().decode("unicode_escape"))  # the record keeps it
        self.assertIn("\\x1b", self.run_tool("delta", "demo", "--changelog", "no\x1bfile.md", ok=False))

    @unittest.skipIf(sys.platform == "win32", "Windows allows no such name")
    def test_a_file_name_cannot_write_a_line_of_the_report(self):
        forged = "x\nRecord: forged\r\x1b[1A\u2028"
        for name in (f"{forged}.ts", f"{forged}/b.ts", f"{forged}/package.json"):
            self.ship(name, "shinyThing {")
        self.ship("dist" + "/x.ts", "")
        self.ship(f"secret{forged}/x.ts", "")
        os.symlink("/nowhere", self.code / f"link{forged}")
        out = self.delta("--since", "1.9.0")
        self.assertIn("x\\nRecord: forged\\r\\x1b[1A\\u2028.ts:1", out)
        self.assertEqual([line for line in out.split("\n") if line.startswith("Record:")], [f"Record: {self.root / 'state' / 'demo.json'}"])
        self.assertFalse(set("\r\x1b\u2028") & set(out))

    @unittest.skipUnless(sys.platform == "linux", "needs a file name that is not UTF-8")
    def test_a_file_name_that_is_not_utf_8_is_kept_and_shown(self):
        with open(os.fsencode(self.code) + b"/caf\xe9.ts", "w") as file:
            file.write("shinyThing\n")
        self.assertIn("caf\\udce9.ts:1", self.delta("--since", "1.9.0"))
        self.assertIn("caf\\udce9.ts:1", self.run_tool("status", "demo"))

    def test_the_installed_tool_is_found_on_absolute_path_entries_only(self):
        find = engine().find_program
        files = {r"C:\proj\pi.cmd", r".\pi.cmd", "pi.cmd", r"tools\pi.exe", r"\tools\pi.exe", r"C:pi.exe", r"C:\npm\pi.cmd", r"C:\npm\pi", r"C:\later\pi.exe"}
        look = lambda path: find("pi", {"PATH": path}, True, files.__contains__)
        self.assertEqual(look(r';.;tools;\tools;C:;"C:\npm";C:\later'), r"C:\npm\pi.cmd")
        self.assertIsNone(look(r";.;tools;\tools;C:"))
        self.assertEqual(find("pi", {"PATH": ":.:bin:/usr/bin"}, False, {"pi", "./pi", "bin/pi", "/usr/bin/pi"}.__contains__), "/usr/bin/pi")
        self.assertIsNone(find("pi", {}, False, lambda file: True))

    def test_a_cmd_file_from_npm_is_started_with_its_path_in_quotes(self):
        call = lambda program: engine().version_call(program, {"SYSTEMROOT": r"C:\Windows"}, True)
        self.assertEqual(call(r"C:\R&D (x)\pi.cmd"), r'''"C:\Windows\System32\cmd.exe" /d /v:off /s /c ""C:\R&D (x)\pi.cmd" --version"''')
        self.assertEqual(call(r"C:\Program Files\claude.exe"), [r"C:\Program Files\claude.exe", "--version"])
        self.assertIsNone(call(r"C:\%TEMP%\pi.cmd"))

    def test_a_program_in_the_current_folder_is_never_run_and_the_installed_one_is(self):
        windows = sys.platform == "win32"
        name, text = ("demo.cmd", "@echo {}\r\n") if windows else ("demo", "#!/bin/sh\necho {}\npwd > \"$0.ran\"\n")
        good = self.root / "good & (ours)"
        good.mkdir()
        for folder, version in ((self.code, "9.9.9"), (good, "2.0.0")):
            (folder / name).write_text(text.format(version), encoding="utf-8")
            (folder / name).chmod(0o755)
        for path, found in ((["", ".", str(good)], "installed 2.0.0"), (["", "."], "installed unknown")):
            env = {**os.environ, "BINNACLE_STATE_DIR": str(self.root / "state"), "PATH": os.pathsep.join([*path, "/usr/bin", "/bin"])}
            done = subprocess.run([sys.executable, str(TOOL), "delta", "demo", "--changelog", str(self.log), "--since", "1.9.0"], cwd=self.code,
                                  capture_output=True, text=True, encoding="utf-8", env=env)
            self.assertIn(found, done.stdout + done.stderr)
        self.assertFalse((self.code / "demo.ran").exists())
        if not windows:  # started from its own folder, so what it starts by name is not taken from the project either
            self.assertEqual((good / "demo.ran").read_text(encoding="utf-8").strip(), os.path.realpath(good))

    def reply(self, request, answer):
        text, headers = answer.startswith("text:"), Message()
        headers["Location"] = "" if text else answer
        reply = urllib.response.addinfourl(io.BytesIO(answer[5:].encode() if text else b""), headers, request.full_url, 200 if text else 302)
        reply.msg = ""
        return reply

    def fetch(self, answers, names=None, proxies=None):
        """read_source with a network that answers from two tables: addresses to replies, and host names to IP addresses."""
        asked = []

        def https_open(_, request):
            asked.append(request.full_url)
            return self.reply(request, answers[request.full_url])

        def lookup(host, port, *_, **__):
            return [(2, 1, 6, "", (address, port)) for address in (names or {}).get(host, ["93.184.216.34"])]

        with unittest.mock.patch("urllib.request.HTTPSHandler.https_open", https_open), unittest.mock.patch("socket.getaddrinfo", lookup), \
             unittest.mock.patch("urllib.request.getproxies", lambda: proxies or {}):
            try:
                return engine().read_source(next(iter(answers))), asked
            except urllib.error.URLError as error:
                return f"refused: {error.reason}", asked

    def test_a_redirect_is_followed_to_public_https_addresses_only(self):
        start, inner = "https://maker.test/log", {"inner.test": ["10.0.0.5"], "mixed.test": ["93.184.216.34", "::1"], "2130706433": ["127.0.0.1"]}
        self.assertEqual(self.fetch({start: "https://cdn.test/log", "https://cdn.test/log": "/v2", "https://cdn.test/v2": "text:hello"})[0], "hello")
        for target in ("http://cdn.test/log", "ftp://cdn.test/log", "https://127.0.0.1/x", "https://localhost/x", "https://a.localhost./x", "https://localhost./x", "https://127.0.0.1./x", "https://%6cocalhost/x", "https://127.0.0.1%3a443/x", "https://ｌocalhost/x", "https://１２７.0.0.1/x", "https://127。0。0。1/x", "https://[::1]/x", "https://169.254.169.254/latest",
                       "https://[fe80::1]/x", "https://[::ffff:10.0.0.1]/x", "https://[64:ff9b::7f00:1]/x", "https://[fd00::1]/x", "https://192.168.1.1/x", "https://100.64.0.1/x", "https://0.0.0.0/x",
                       "https://127.1/x", "https://2130706433/x", "https://inner.test/x", "https://mixed.test/x", "https://user@inner.test:8443/x"):
            for proxies in ({}, {"https": "http://127.0.0.1:3128"}):
                if proxies and ".test" in target and target.startswith("https"):
                    continue  # there only the proxy can look a name up
                with self.subTest(target, proxies=bool(proxies)):
                    out, asked = self.fetch({start: target.encode("utf-8").decode("latin-1")}, inner, proxies)  # as a header arrives
                    self.assertTrue(out.startswith("refused: "), out)
                    self.assertEqual(asked, [start])
        for first in ("https://192.168.1.1/log", "https://inner.test/log"):
            self.assertEqual(self.fetch({first: "text:hello"}, inner)[1], [])
        for first in ("https://ｌocalhost/log", "https://%6cocalhost/log", "https://127.0.0.1./log"):
            self.assertEqual(self.fetch({first: "text:hello"}, inner, {"https": "http://127.0.0.1:3128"})[1], [])
        self.assertEqual(self.fetch({start: "text:hello"}, {"maker.test": ["198.18.0.7"]})[0], "hello")  # a VPN program's stand-in address

    def test_a_download_has_a_largest_size(self):
        module = engine()
        with unittest.mock.patch.object(module, "MOST_SOURCE", 10), unittest.mock.patch.object(module, "check_address"), \
             unittest.mock.patch("urllib.request.HTTPSHandler.https_open", lambda _, request: self.reply(request, "text:" + "x" * 11)):
            with self.assertRaisesRegex(ValueError, "larger than"):
                module.read_source("https://maker.test/log")

    @unittest.skipIf(sys.platform == "win32", "Windows has no such modes")
    def test_only_the_user_can_read_the_record_and_the_kept_documentation(self):
        page, home = self.docs("A private page that holds quite a few words, so that it counts as documentation that was really read and kept here.\n"), self.root / "home"
        env = {k: v for k, v in os.environ.items() if k != "BINNACLE_STATE_DIR"} | {"HOME": str(home)}
        folder = home / ".agents" / "state" / "binnacle-advantage"
        mode = lambda path: stat.S_IMODE(path.stat().st_mode)

        def run(*args, **more):
            done = subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True, encoding="utf-8", env={**env, **more}, umask=0o022)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

        delta = ("delta", "demo", "--changelog", str(self.log), "--since", "1.9.0", "--docs", page)
        run(*delta)
        kept = sorted(folder.iterdir())
        self.assertEqual([path.name for path in kept], ["demo.docs.gz", "demo.docs.next.gz", "demo.json"])
        self.assertEqual([mode(path) for path in (folder, *kept)], [0o700, 0o600, 0o600, 0o600])
        for path in kept:
            path.chmod(0o644)
        folder.chmod(0o755)
        run("status", "demo")  # what an older version left open is closed by the next command, whichever it is
        self.assertEqual([mode(path) for path in (folder, *kept)], [0o700, 0o600, 0o600, 0o600])
        shared = self.root / "shared"  # a folder the user chose can hold other things: its files are closed, the folder is not
        shared.mkdir(mode=0o755)
        run(*delta, BINNACLE_STATE_DIR=str(shared))
        self.assertEqual([mode(shared), *{mode(path) for path in shared.iterdir()}], [0o755, 0o600])
        run(*delta, BINNACLE_STATE_DIR=str(self.root / "a" / "new"))
        self.assertEqual(mode(self.root / "a" / "new"), 0o700)

    def test_a_crafted_line_takes_no_more_than_its_length(self):
        """Each took minutes at this length when its time grew with the square of it. The limit is generous for a slow machine."""
        module, n = engine(), 200_000
        tool, day = module.runs("claude-code"), datetime.date(2000, 1, 1)
        fill = lambda unit, before="", after="": before + unit * (n // len(unit)) + after
        given = lambda text: module.given([at for at in range(len(text)) if text.startswith("--output", at)], text, tool)
        post = '>Jan 1, 2026</span><h2><a href="x">'
        cases = {
            "parse": (module.parse, [fill(" ", "# 1.1", "x"), *(fill(unit, "# 1.1.1\n", "x\n") for unit in (
                "](", "<", "#", "_", "a\n", "a:\n\n", "- ```\n", "## 5.1 part a\n", "## a\n- a\n", "- a\n", "1", "** ")), fill("1", "# 1.1."), fill("word\n", "# 1.1.1\n", "```\n" + "c\n" * 9000 + "```\n")]),
            "above": (module.above, [fill(" ", "- ", "a]("), fill("_", "", "x"), fill("](", "# "), fill("<", "# ")]),
            "statements": (module.statements, [fill(" ", "a", "b"), fill("["), fill("[x]("), fill("`a")]),
            "read_docs": (lambda text: module.read_docs(text, "", "1.0.0", "9.0.0"), [fill("["), fill("[x]("), fill("1"), fill("1.1."), fill("Jan 1, ")]),
            "read_news": (lambda text: module.read_news("https://x.test", text, "1.0.0", day), [fill(post, post + "a</a>"), fill("<", post, "</a>")]),
            "rank": (lambda text: module.rank({"text": text}), [fill(" ", "[a]", "x"), fill("[.]", "", "x"), fill("now ", ". ")]),
            "differences": (lambda text: module.differences(module.statements(text), [("", "b"), *module.statements(text)]), [fill("a\n"), fill("aa\nbb\n")]),
            "runs": (lambda text: list(tool.finditer(text)), [fill(unit) for unit in ("& ", "npx -", "timeout -", "timeout -a 5 ", "xargs -", "> ", "a=b ")]),
            "given": (given, ["('claude x'" * 45_000 + " --output" * 55_000, fill("claude 'a' --output ")]),
        }
        for name, (run, texts) in cases.items():
            for text in texts:
                with self.subTest(name, text=text[:30]):
                    began = time.process_time()
                    run(text)
                    self.assertLess(time.process_time() - began, 5 if name == "given" else 20)  # that one takes 0.4 s, and took 9


if __name__ == "__main__":
    unittest.main()
