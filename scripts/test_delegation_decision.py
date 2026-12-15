"""Synthetic Windows installer decisions exercised through the command line."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

BASE = "a" * 40
CANDIDATE = "b" * 40
SUBJECT = "windows-powershell-clean-install"
COMMAND = Path(__file__).with_name("delegation_decision.py")
POLICY = {
    "version": 1,
    "subject": SUBJECT,
    "checks": {"clean_install": True},
    "boundaries": ["shell", "installed_files_sha256"],
}


def report(revision, passed, shell="powershell"):
    return {"revision": revision, "subject": SUBJECT, "observations": {
        "clean_install": passed, "shell": shell, "installed_files_sha256": "c" * 64,
    }}


class Decisions(unittest.TestCase):
    def run_review(self, candidate):
        with tempfile.TemporaryDirectory() as directory:
            policy = Path(directory) / "policy.json"
            evidence = Path(directory) / "evidence.json"
            policy.write_text(json.dumps(POLICY), encoding="utf-8")
            evidence.write_text(json.dumps({
                "version": 1, "base": report(BASE, False), "candidate": candidate,
            }), encoding="utf-8")
            result = subprocess.run([
                sys.executable, str(COMMAND), "--policy", str(policy), "--evidence",
                str(evidence), "--base", BASE, "--candidate", CANDIDATE,
            ], capture_output=True, text=True, check=False)
        return result.returncode, json.loads(result.stdout)

    def test_routine_repair(self):
        code, receipt = self.run_review(report(CANDIDATE, True))
        self.assertEqual((code, receipt["disposition"]), (0, "routine"))

    def test_green_check_still_requires_decision(self):
        code, receipt = self.run_review(report(CANDIDATE, True, "git-bash"))
        self.assertEqual((code, receipt["disposition"]), (2, "decision_required"))
        self.assertEqual(receipt["changes"], [{
            "name": "shell", "base": "powershell", "candidate": "git-bash",
        }])

    def test_missing_clean_install_check(self):
        candidate = report(CANDIDATE, True)
        del candidate["observations"]["clean_install"]
        code, receipt = self.run_review(candidate)
        self.assertEqual((code, receipt["disposition"]), (3, "evidence_missing"))

    def test_stale_revision(self):
        code, receipt = self.run_review(report(BASE, True))
        self.assertEqual((code, receipt["disposition"]), (3, "evidence_missing"))

    def test_failed_check(self):
        code, receipt = self.run_review(report(CANDIDATE, False))
        self.assertEqual((code, receipt["disposition"]), (4, "check_failed"))

    def test_wrong_environment(self):
        candidate = report(CANDIDATE, True)
        candidate["subject"] = "developer-workstation"
        code, receipt = self.run_review(candidate)
        self.assertEqual((code, receipt["disposition"]), (3, "evidence_missing"))

    def test_boolean_is_not_a_number(self):
        code, receipt = self.run_review(report(CANDIDATE, 1))
        self.assertEqual((code, receipt["disposition"]), (3, "evidence_missing"))


if __name__ == "__main__":
    unittest.main()
