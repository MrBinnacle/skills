"""Run: python test_advantage.py"""
import json, os, subprocess, sys, tempfile, unittest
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


if __name__ == "__main__":
    unittest.main()
