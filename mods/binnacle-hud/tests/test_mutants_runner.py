"""The mutation runner must never write the tracked hooks/register.tsx.

A run killed outright (out of memory, a closed terminal) skips every finally block.
If the runner wrote mutants into the tracked file, the kill left one behind.

Run: python mods/binnacle-hud/tests/test_mutants_runner.py
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mutants  # noqa: E402


class TrackedSourceIsNeverWritten(unittest.TestCase):
    def test_a_mutant_runs_while_the_tracked_source_is_unchanged(self):
        original = mutants.SOURCE.read_bytes()
        seen = []

        def fake_run_tests(*_args):
            seen.append(mutants.SOURCE.read_bytes() == original)
            return (0, []) if len(seen) == 1 else (1, ["(fail) killed"])

        real = mutants.run_tests
        mutants.run_tests = fake_run_tests
        try:
            name = next(iter(mutants.MUTANTS))
            code = mutants.main([name])
        finally:
            mutants.run_tests = real
            if mutants.SOURCE.read_bytes() != original:
                mutants.SOURCE.write_bytes(original)
        self.assertEqual(code, 0)
        self.assertEqual(len(seen), 2, "baseline run and one mutant run")
        self.assertTrue(all(seen), "the tracked source was mutated while tests ran")


if __name__ == "__main__":
    unittest.main()
