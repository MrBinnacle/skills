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

    def test_credential_files_are_not_read(self):
        out = self.delta("--since", "1.9.0")
        self.assertNotIn("auth.json", out)
        self.assertIn("1 touch your code", out)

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

    def test_prerelease_sorts_before_its_release(self):
        self.log.write_text("## 3.0.0\n- final\n## 3.0.0-beta.1\n- beta\n", encoding="utf-8")
        self.assertIn("1 changes", self.delta("--since", "3.0.0-beta.1"))


if __name__ == "__main__":
    unittest.main()
