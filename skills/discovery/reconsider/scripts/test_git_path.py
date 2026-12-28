#!/usr/bin/env python3
"""Run directly: python test_git_path.py. Python 3.10+, Git."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import git_path

HERE = Path(__file__).resolve().parent


def ask(repo, *args, **env):
    done = subprocess.run([sys.executable, str(HERE / "git_path.py"), "--repo", ".", *args], cwd=repo,
                          env={**os.environ, **env}, capture_output=True, text=True)
    return done.returncode, json.loads(done.stdout)


def windows_lookup():
    there = {"C:\\Git\\cmd\\git.exe", ".\\git.exe", "git.exe", "\\tools\\git.exe", "C:tools\\git.exe"}
    find = lambda path: git_path.find_git(path, True, lambda file: file in there)
    assert find('.;;tools;C:tools;\\tools;"C:\\Git\\cmd"') == "C:\\Git\\cmd\\git.exe"
    assert find(".;C:\\repo") is None


def repository():
    with tempfile.TemporaryDirectory() as tmp:
        repo, ran = Path(tmp) / "repo", Path(tmp) / "ran"
        repo.mkdir()
        git = lambda *args: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@e.x", *args], cwd=repo, check=True, capture_output=True)
        git("init", "-qb", "main")
        (repo / "a.txt").write_text("one\n", encoding="utf-8")
        git("add", "-A")
        git("commit", "-qm", "one")
        code, found = ask(repo, "--ref", "main", "--path", "a.txt")
        assert code == 0 and found["state"] == "present", found
        assert ask(repo, "--ref", "main", "--path", "b.txt")[1]["state"] == "absent"
        assert ask(repo, "--ref", "gone", "--path", "a.txt")[0] == 2
        assert ask(repo / ".git", "--ref", "main", "--path", "a.txt")[1]["state"] == "present", "a bare repository can be asked too"
        if os.name == "nt":
            return
        program = repo / "git"
        program.write_text(f"#!/bin/sh\necho x >> '{ran}'\nexit 1\n", encoding="utf-8")
        program.chmod(0o755)
        code, found = ask(repo, "--ref", "main", "--path", "a.txt", PATH=":.:" + os.environ["PATH"])
        assert code == 0 and found["state"] == "present" and not ran.exists(), "a git in the repository ran"
        assert ask(repo, "--ref", "main", "--path", "a.txt", PATH=".")[1]["reason"] == "git_not_found_on_path"
        for key, value in (("core.repositoryformatversion", "1"), ("extensions.partialClone", "origin"), ("remote.origin.promisor", "true"),
                           ("remote.origin.url", str(repo)), ("remote.origin.uploadpack", str(program)), ("protocol.file.allow", "always")):
            git("config", key, value)
        real = {"PATH": "/usr/bin" + os.pathsep + os.environ["PATH"]}
        subprocess.run(["git", "rev-parse", "--verify", "dead" * 10 + "^{commit}"], cwd=repo, env={**os.environ, **real}, capture_output=True)
        assert ran.exists(), "control: the fetch does not run at all"
        ran.unlink()
        code, found = ask(repo, "--ref", "dead" * 10, "--path", "a.txt", **real)
        assert code == 2 and not ran.exists(), "a program named in the repository's settings ran"
        git("config", "remote.origin.url", "none::x")
        git("config", "alias.remote-none", f"!{program}")
        subprocess.run(["git", "rev-parse", "--verify", "dead" * 10 + "^{commit}"], cwd=repo, env={**os.environ, **real, "GIT_ALLOW_PROTOCOL": "none"}, capture_output=True)
        assert ran.exists(), "control: the protocol does not run at all"
        ran.unlink()
        code, found = ask(repo, "--ref", "dead" * 10, "--path", "a.txt", **real)
        assert code == 2 and not ran.exists(), "a protocol the repository made up ran its program"


if __name__ == "__main__":
    windows_lookup()
    repository()
    print("PASS: windows-lookup, repository")
