#!/usr/bin/env python3
from __future__ import annotations

import copy
import importlib.util
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("validator", HERE / "validate_packet.py")
assert SPEC and SPEC.loader
validator = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(validator)

PASSING_COMMAND = "git rev-parse HEAD"
FAILING_COMMAND = "exit 1"
# Cross-platform side-effect commands: record that the check actually ran.
COUNTER_PASS = "python -c \"open('run-count.txt','a').write('pass\\n')\""
COUNTER_FAIL = (
    "python -c \"open('run-count.txt','a').write('fail\\n'); raise SystemExit(1)\""
)
FLAG_CHECK = (
    "python -c \"import os,sys; sys.exit(0 if os.path.exists('flag-ok') else 1)\""
)


def expect_structure(name: str, valid: bool):
    data, text = validator.extract(HERE / name)
    errors = validator.validate_structure(data, text)
    assert (not errors) == valid, (name, errors)


def placeholder_cases():
    """TODO in prose is content. TODO alone on a line is unfinished work."""
    data, text = validator.extract(HERE / "fixture-clean.md")

    prose = text + "\nClosed the ticket titled 'sweep the remaining TODO comments'.\n"
    assert not validator.placeholder_tokens(data, prose), "prose mention must pass"
    assert not validator.validate_structure(data, prose)

    for line in ("TODO", "  TBD  ", "- TODO:", "**TODO**"):
        candidate = text + f"\n{line}\n"
        assert validator.placeholder_tokens(data, candidate), f"must reject: {line!r}"

    unfinished = copy.deepcopy(data)
    unfinished["objective"] = "TBD"
    assert "TBD" in validator.placeholder_tokens(unfinished, text), "manifest value must reject"

    assert validator.validate_structure(data, text + "\n__REQUIRED__\n")


def lint_cases():
    """A check that always exits zero must be named as unfailable."""
    vacuous = {"receiver_checks": [{"name": "git-status", "command": "git status --porcelain"}]}
    assert validator.lint_receiver_checks(vacuous), "always-zero check must be flagged"

    failable = {"receiver_checks": [
        {"name": "clean-tree", "command": "git diff --quiet && git diff --cached --quiet"}
    ]}
    assert not validator.lint_receiver_checks(failable), "fail-able check must not be flagged"


def secret_cases():
    """sk- inside an ordinary word is not a key; a bare sk- key still is."""
    data, text = validator.extract(HERE / "fixture-clean.md")
    in_word = text + "\nbranch task-session-packet-chain\n"
    assert "possible secret detected" not in validator.validate_structure(data, in_word)
    bare = text + "\nkey sk-abcdefghijklmnopqrstuv\n"
    assert "possible secret detected" in validator.validate_structure(data, bare)
    # Built from pieces, so no token-shaped string is committed.
    letters = "Abcdefghij0123456789KLMNOPqrstuvwxyz0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    aws = "Q7ZX" * 4
    tokens = [
        "_".join(["github", "pat", letters[:22], letters[:59]]),
        "_".join(["ghs", "123456", "eyJ" + letters[:30]]),
        "AKIA" + aws,
        "ASIA" + aws,
        "-".join(["xoxb", "123456789012", "123456789012", letters[:24]]),
        "-".join(["xoxp", "123456789012", "123456789012", "123456789012", "0a1b2c3d" * 4]),
        "-".join(["xapp", "1", "A0123456789", "1234567890123", "0a1b2c3d" * 8]),
    ]
    for token in tokens:
        assert "possible secret detected" in validator.validate_structure(data, f"{text}\nthe key is {token}.\n"), token[:6]
    words = [
        "_".join(["github", "pat", "rotation_schedule_for_the_release_job"]), "github_pat_", "ghs_123456_summary_of_the_run",
        "0123456789abcdef" * 4, "0123456789ABCDEF" * 4, "AKIA is the prefix of an AWS key id", "X" + "AKIA" + aws, "AKIA" + aws + "Z",
        "arn:aws:iam::123456789012:role/release", "xoxb-token-rotation-runbook-for-the-team", "xapp-1-of-2", "20260101T000000Z-sound",
    ]
    for word in words:
        assert "possible secret detected" not in validator.validate_structure(data, f"{text}\n{word}\n"), word


def unreadable_check_cases():
    """A receiver check that names no command cannot have passed, so no tool goes on with it."""
    with tempfile.TemporaryDirectory() as tmp:
        repo, packet, config = _prepared_repo(tmp, [{"command": "git tag it-ran"}], None)
        code, receipt = _receive_receipt(repo, config, packet)
        assert code == 0 and receipt["verdict"] == "ACCEPTED", receipt  # control: a name is optional
        assert receipt["checks"][0]["name"] == "git tag it-ran", receipt
        validator.git(repo, "tag", "-d", "it-ran")
        payload = json.loads(config.read_text(encoding="utf-8"))
        head = validator.git(repo, "rev-parse", "HEAD")
        good = {"name": "ran", "command": "git tag it-ran"}
        for value, why in (
            (None, "receiver_checks must be a list"), (good, "receiver_checks must be a list"), ("exit 1", "receiver_checks must be a list"),
            (["exit 1"], "receiver_checks[0]"), ([None], "receiver_checks[0]"), ([good, {"name": "x"}], "receiver_checks[1]"),
            ([{"command": ["exit 1"]}], "receiver_checks[0]"), ([{"command": ""}], "receiver_checks[0]"), ([{"command": " \n"}], "receiver_checks[0]"),
            ([{**good, "name": 1}], "receiver_checks[0]"),
        ):
            config.write_text(json.dumps({**payload, "receiver_checks": value}), encoding="utf-8")
            code, receipt = _receive_receipt(repo, config, packet)
            assert code == 2 and receipt["verdict"] == "REJECTED" and why in receipt["errors"][0], (value, receipt)
            for name in ("close_session.py", "snapshot_state.py"):
                result = subprocess.run(
                    [sys.executable, str(_pair_script(name)), "--config", str(config), "--repo-root", str(repo),
                     "--objective", "o", "--next-action", "n", "--purpose", "p"],
                    text=True, capture_output=True,
                )
                assert result.returncode == 1 and why in result.stdout + result.stderr, (name, value, result.stdout, result.stderr)
                assert "Traceback" not in result.stderr, (name, value, result.stderr)
        assert not validator.git(repo, "tag") and validator.git(repo, "rev-parse", "HEAD") == head, "a refused config was acted on"


def repeated_key_cases():
    """JSON keeps the last of two equal keys, so an empty second list would hide the first."""
    with tempfile.TemporaryDirectory() as tmp:
        repo, packet, config = _prepared_repo(tmp, [{"name": "red", "command": "exit 1"}], None)
        text = config.read_text(encoding="utf-8").rstrip()
        config.write_text(text[:-1] + ', "receiver_checks": []}', encoding="utf-8")
        code, receipt = _receive_receipt(repo, config, packet)
        assert code == 2 and 'the key "receiver_checks" twice' in receipt["errors"][0], receipt
        config.write_text(text.replace("exit 1", "exit 0"), encoding="utf-8")
        body = packet.read_text(encoding="utf-8")
        at = body.index(validator.END)
        cut = body.rindex("}", 0, at)
        packet.write_text(body[:cut] + ', "claims": []}\n' + body[at:], encoding="utf-8")
        code, receipt = _receive_receipt(repo, config, packet)
        assert code == 2 and 'the key "claims" twice' in receipt["errors"][0], receipt


def unknown_config_key_cases():
    """A misspelled config key may be a check that never runs, so no tool goes on with it."""
    with tempfile.TemporaryDirectory() as tmp:
        repo, packet, config = _prepared_repo(tmp, [{"name": "ran", "command": "git tag it-ran"}], None)
        payload = json.loads(config.read_text(encoding="utf-8"))
        payload["receiver_check"] = payload.pop("receiver_checks")
        config.write_text(json.dumps(payload), encoding="utf-8")
        head = validator.git(repo, "rev-parse", "HEAD")
        before = sorted(str(path) for path in repo.rglob("*") if ".git" not in path.parts)
        code, receipt = _receive_receipt(repo, config, packet)
        assert code == 2 and receipt["verdict"] == "REJECTED", receipt
        assert 'unknown key "receiver_check"' in receipt["errors"][0], receipt
        for name in ("close_session.py", "snapshot_state.py"):
            result = subprocess.run(
                [sys.executable, str(_pair_script(name)), "--config", str(config), "--repo-root", str(repo),
                 "--objective", "o", "--next-action", "n", "--purpose", "p"],
                text=True, capture_output=True,
            )
            assert result.returncode == 1, (name, result.stdout, result.stderr)
            assert "receiver_check" in result.stdout + result.stderr and "Traceback" not in result.stderr, (name, result.stderr)
        after = sorted(str(path) for path in repo.rglob("*") if ".git" not in path.parts)
        assert before == after and validator.git(repo, "rev-parse", "HEAD") == head, "a refused config changed the repository"
    example = json.loads((HERE / "CONFIG.example.json").read_text(encoding="utf-8"))
    validator.require_readable_config({**example, "receiver_check_cache": "x"})  # control: every documented key


def check_timeout_cases():
    """A hung check ends at the limit with exit 124, and its child ends with it."""
    assert validator.CHECK_TIMEOUT_S == 600
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)
        child = root / "child.py"
        child.write_text(
            "import sys, time\ntime.sleep(float(sys.argv[1]))\nopen(sys.argv[2], 'w').close()\n",
            encoding="utf-8",
        )

        def script(name, call, seconds, extra=""):
            path = root / f"{name}.py"
            args = [sys.executable, str(child), str(seconds), str(root / f"{name}.marker")]
            path.write_text(f"import os, subprocess\nsubprocess.{call}({args!r}{extra})\n", encoding="utf-8")
            return path

        in_tree = script("in_tree", "run", 6)
        # The parent exits at once and the child leaves its session, so the kill cannot reach it.
        orphan = script("orphan", "Popen", 8, ', start_new_session=os.name != "nt"')
        limit, grace = validator.CHECK_TIMEOUT_S, validator.KILL_GRACE_S

        def timed(path):
            started = time.monotonic()
            result = validator.run(f'"{sys.executable}" "{path}"', root)
            return result, time.monotonic() - started

        validator.CHECK_TIMEOUT_S, validator.KILL_GRACE_S = 1, 1
        try:
            escaped, escaped_elapsed = timed(orphan)
            result, elapsed = timed(in_tree)
            time.sleep(6.5)  # Past every child's end, so a surviving child has written its marker.
        finally:
            validator.CHECK_TIMEOUT_S, validator.KILL_GRACE_S = limit, grace
        assert result.returncode == 124 and "timed out" in result.stderr
        assert elapsed < 6, elapsed
        assert escaped.returncode == 124 and escaped_elapsed < 6, escaped_elapsed
        assert not (root / "in_tree.marker").exists()
        ok = validator.run(
            f'"{sys.executable}" -c "import sys; print(1); print(2, file=sys.stderr)"', root
        )
        assert ok.returncode == 0 and ok.stdout.strip() == "1" and ok.stderr.strip() == "2"


def interrupted_caller_cases():
    """A SIGINT to the validator ends the check it was running, session and all (#647)."""
    if os.name == "nt":
        return  # No process groups or SIGINT delivery to a child on Windows; measured on Linux.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)
        marker = root / "survived.marker"
        child = root / "child.py"
        child.write_text(
            f"import time\ntime.sleep(4)\nopen({str(marker)!r}, 'w').close()\n", encoding="utf-8"
        )
        driver = root / "driver.py"
        driver.write_text(
            "import sys\nsys.path.insert(0, sys.argv[1])\nimport validate_packet as v\n"
            f"v.run('\"{sys.executable}\" \"{child}\"', {str(root)!r})\n",
            encoding="utf-8",
        )
        proc = subprocess.Popen([sys.executable, str(driver), str(HERE)], start_new_session=True)
        time.sleep(1.5)
        os.killpg(proc.pid, signal.SIGINT)
        proc.wait(timeout=10)
        time.sleep(4)  # Past the child's end, so a surviving child has written its marker.
        assert not marker.exists(), "the check outlived the interrupted validator"


def repository_cases():
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp)
        subprocess.run(["git", "init", "-b", "main"], cwd=repo, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo, check=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True)
        (repo / "README.md").write_text("fixture", encoding="utf-8")
        subprocess.run(["git", "add", "README.md"], cwd=repo, check=True)
        subprocess.run(["git", "commit", "-m", "fixture"], cwd=repo, check=True, capture_output=True)
        head = validator.git(repo, "rev-parse", "HEAD")
        branch = validator.git(repo, "branch", "--show-current")

        clean, _ = validator.extract(HERE / "fixture-clean.md")
        clean["repository"]["head"] = head
        clean["repository"]["branch"] = branch
        errors, _ = validator.validate_repository(clean, repo)
        assert not errors, errors

        stale, _ = validator.extract(HERE / "fixture-stale.md")
        errors, _ = validator.validate_repository(stale, repo)
        assert any("stale HEAD" in e for e in errors), errors

        failed, _ = validator.extract(HERE / "fixture-failed-probe.md")
        failed["repository"]["head"] = head
        failed["repository"]["branch"] = branch
        errors, _ = validator.validate_repository(failed, repo)
        assert any("path probe failed" in e for e in errors), errors

        command_probe_cases(clean, repo)


def command_probe_cases(clean: dict, repo: Path):
    """A command probe supports 'verified' only when the owner authorised it."""
    def with_probe(command: str) -> dict:
        packet = copy.deepcopy(clean)
        packet["claims"] = [{
            "id": "C001", "text": "the suite passes", "status": "verified",
            "probe": {"kind": "command", "value": command},
            "evidence": "observed",
        }]
        return packet

    errors, _ = validator.validate_repository(with_probe(FAILING_COMMAND), repo)
    assert any("absent from the trusted" in e for e in errors), errors

    allowed = {FAILING_COMMAND}
    errors, _ = validator.validate_repository(with_probe(FAILING_COMMAND), repo, allowed)
    assert any("command probe failed" in e for e in errors), errors

    allowed = {PASSING_COMMAND}
    errors, notes = validator.validate_repository(with_probe(PASSING_COMMAND), repo, allowed)
    assert not errors, errors
    assert any("command probe passed" in n for n in notes), notes


def fixed_probe_cases():
    """A commit probe is the commit's own id, and a path probe stays inside the repository."""
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp) / "repo"
        repo.mkdir()
        _init_repo(repo)
        (Path(tmp) / "beside").mkdir()
        (repo / "..notes").write_text("x", encoding="utf-8")
        (repo / "sub").mkdir()
        validator.git(repo, "tag", "-a", "v1", "-m", "v1")
        validator.git(repo, "branch", "abcdef0")  # a branch name can look like an id
        head = validator.git(repo, "rev-parse", "HEAD")
        tag_object = validator.git(repo, "rev-parse", "v1")

        def failure(kind, value):
            return validator.probe_failure(_claim(kind, value), repo)

        for value in (head, head[:7], head.upper()):
            assert failure("commit", value) is None, value
        for value in ("HEAD", "main", "v1", "HEAD~0", "abcdef0", tag_object, head[:6], "", head + "^{commit}"):
            assert "commit probe failed" in (failure("commit", value) or ""), value
        for value in ("README.md", "sub", "sub/../README.md", "..notes", str(repo / "README.md")):
            assert failure("path", value) is None, value
        try:
            (Path(tmp) / "link").symlink_to(repo, target_is_directory=True)
            (repo / "away").symlink_to(Path(tmp) / "beside", target_is_directory=True)
        except OSError:
            pass  # Windows needs a privilege for links; measured on Linux.
        else:
            assert failure("path", str(Path(tmp) / "link" / "README.md")) is None
            assert "(it is not inside the repository)" in failure("path", "away")
        for value in ("..", ".", "", "../beside", str(Path(tmp) / "beside")):
            assert "(it is not inside the repository)" in (failure("path", value) or ""), value
        assert failure("path", "absent") == "claim c path probe failed: absent"


def close_commit_cases():
    """Produce mode refuses a packet whose HEAD is not the doctrine close commit.

    The ordering constraint is the defect: the close must commit BEFORE the
    packet records HEAD, and until now nothing enforced it but prose.
    """
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp)
        subprocess.run(["git", "init", "-b", "main"], cwd=repo, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo, check=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True)
        (repo / "README.md").write_text("fixture", encoding="utf-8")
        subprocess.run(["git", "add", "README.md"], cwd=repo, check=True)
        subprocess.run(["git", "commit", "-m", "ordinary work, no ritual line"],
                       cwd=repo, check=True, capture_output=True)

        required = {"close_commit": {"contains": "RITUAL:"}}
        errors = validator.validate_close_commit(required, repo)
        assert any("close commit" in e for e in errors), errors

        # `contains` is a literal substring test. A project that writes a regex
        # gets no match and refuses every packet, so the name must not invite one.
        assert validator.validate_close_commit({"close_commit": {"contains": "^RITUAL:"}}, repo)

        # Opt-in: a project declaring no close ritual is unaffected.
        assert not validator.validate_close_commit({}, repo)
        assert not validator.validate_close_commit(None, repo)

        # The close commit itself passes.
        (repo / "STATE.md").write_text("closed", encoding="utf-8")
        subprocess.run(["git", "add", "STATE.md"], cwd=repo, check=True)
        subprocess.run(["git", "commit", "-m", "chore(state): close\n\nRITUAL: retro+1"],
                       cwd=repo, check=True, capture_output=True)
        assert not validator.validate_close_commit(required, repo)

        # Called here, not from __main__, because it needs this temp repo. Named
        # in the PASS roster so it is not a case that runs invisibly.
        cli_close_commit_case(repo)


def cli_close_commit_case(repo: Path):
    """Produce mode must RUN the check, not merely define it."""
    subprocess.run(["git", "commit", "--allow-empty", "-m", "later work, no ritual line"],
                   cwd=repo, check=True, capture_output=True)
    config = repo / "boundary.json"
    config.write_text('{"close_commit": {"contains": "RITUAL:"}}', encoding="utf-8")

    result = subprocess.run(
        ["python", str(HERE / "validate_packet.py"), str(HERE / "fixture-clean.md"),
         "--mode", "produce", "--repo-root", str(repo), "--config", str(config)],
        text=True, capture_output=True,
    )
    assert result.returncode == 2, result.stdout
    assert "is not the close commit" in result.stdout, result.stdout


def write_prior_packet(directory: Path, name: str, head: str) -> Path:
    """A minimal prior packet: markers plus a manifest recording one head."""
    manifest = json.dumps({"repository": {"head": head}})
    path = directory / name
    path.write_text(
        f"<!-- SESSION-PACKET-V1\n{manifest}\nSESSION-PACKET-V1 -->\n",
        encoding="utf-8",
    )
    return path


def claimed_head_cases():
    """Produce mode refuses a HEAD the most recent prior packet already claimed.

    This is the session boundary validate_close_commit cannot see: a session
    that committed nothing still sits on the previous close, and the marker
    test passes there. The packet directory knows better -- the previous close
    already claimed that HEAD.
    """
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp)
        subprocess.run(["git", "init", "-b", "main"], cwd=repo, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo, check=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True)
        (repo / "README.md").write_text("fixture", encoding="utf-8")
        subprocess.run(["git", "add", "README.md"], cwd=repo, check=True)
        subprocess.run(["git", "commit", "-m", "chore(state): close\n\nRITUAL: retro+1"],
                       cwd=repo, check=True, capture_output=True)
        head = validator.git(repo, "rev-parse", "HEAD")
        packet_dir = repo / "packets"
        packet_dir.mkdir()
        config = {"packet_dir": "packets"}
        own = repo / "new-packet.md"

        # Nothing to compare against: an empty packet directory degrades to
        # today's behaviour. A fresh clone must be able to produce packet one.
        assert not validator.validate_unclaimed_head(config, repo, own)

        # No packet_dir declared: the check is opt-in and returns nothing.
        assert not validator.validate_unclaimed_head({}, repo, own)
        assert not validator.validate_unclaimed_head(None, repo, own)

        # The most recent prior packet claims this HEAD: refused, and the
        # message names both the HEAD and the packet that claimed it.
        prior = write_prior_packet(packet_dir, "20260101T000000Z-aaaa.md", head)
        errors = validator.validate_unclaimed_head(config, repo, own)
        assert any("already claimed" in e for e in errors), errors
        assert any(prior.name in e for e in errors), errors
        assert any(head in e for e in errors), errors

        # A fresh close moved HEAD: no prior packet claims it, so it passes.
        subprocess.run(["git", "commit", "--allow-empty",
                        "-m", "chore(state): close again\n\nRITUAL: retro+1"],
                       cwd=repo, check=True, capture_output=True)
        assert not validator.validate_unclaimed_head(config, repo, own)
        new_head = validator.git(repo, "rev-parse", "HEAD")

        # A stray unreadable file cannot disable the guard: the scan walks
        # past it, newest-first, to the first prior that parses and records a
        # head. README sorts lexicographically after digit-led timestamps, so
        # treating the raw maximum as "the" prior packet would make one stray
        # file reopen the hole this check closes -- permanently and silently.
        claiming = write_prior_packet(packet_dir, "20260102T000000Z-bbbb.md", new_head)
        (packet_dir / "README.md").write_text("no markers here", encoding="utf-8")
        errors = validator.validate_unclaimed_head(config, repo, own)
        assert any(claiming.name in e for e in errors), errors

        # A manifest that is valid JSON but not an object is skipped, not
        # crashed on: the receipt contract is 0/2, never a raw traceback.
        (packet_dir / "20260103T000000Z-cccc.md").write_text(
            "<!-- SESSION-PACKET-V1\n[1, 2]\nSESSION-PACKET-V1 -->\n",
            encoding="utf-8",
        )
        errors = validator.validate_unclaimed_head(config, repo, own)
        assert any(claiming.name in e for e in errors), errors

        # A manifest without repository.head is walked past the same way.
        (packet_dir / "20260104T000000Z-dddd.md").write_text(
            '<!-- SESSION-PACKET-V1\n{"repository": {}}\nSESSION-PACKET-V1 -->\n',
            encoding="utf-8",
        )
        errors = validator.validate_unclaimed_head(config, repo, own)
        assert any(claiming.name in e for e in errors), errors

        # With no usable prior at all -- every file unreadable or headless --
        # the check degrades to today's behaviour rather than refusing.
        claiming.unlink()
        assert not validator.validate_unclaimed_head(config, repo, own)

        # The packet under validation may already sit in the directory as the
        # newest file, correctly recording the current HEAD. It is not a PRIOR
        # packet and must not refuse itself.
        own_in_dir = write_prior_packet(packet_dir, "20260105T000000Z-eeee.md", new_head)
        assert not validator.validate_unclaimed_head(config, repo, own_in_dir)

        # But any OTHER producer at that same HEAD is refused by that entry.
        errors = validator.validate_unclaimed_head(config, repo, own)
        assert any(own_in_dir.name in e for e in errors), errors

        cli_claimed_head_case(repo, packet_dir)


def cli_claimed_head_case(repo: Path, packet_dir: Path):
    """Produce mode runs BOTH refusals: the new check did not replace the old.

    HEAD here lacks the ritual marker AND is claimed by the newest prior
    packet, so both messages must appear in one receipt.
    """
    subprocess.run(["git", "commit", "--allow-empty", "-m", "later work, no ritual line"],
                   cwd=repo, check=True, capture_output=True)
    head = validator.git(repo, "rev-parse", "HEAD")
    write_prior_packet(packet_dir, "20260106T000000Z-ffff.md", head)
    config = repo / "boundary.json"
    config.write_text(
        '{"close_commit": {"contains": "RITUAL:"}, "packet_dir": "packets"}',
        encoding="utf-8",
    )

    result = subprocess.run(
        ["python", str(HERE / "validate_packet.py"), str(HERE / "fixture-clean.md"),
         "--mode", "produce", "--repo-root", str(repo), "--config", str(config)],
        text=True, capture_output=True,
    )
    assert result.returncode == 2, result.stdout
    assert "is not the close commit" in result.stdout, result.stdout
    assert "already claimed" in result.stdout, result.stdout


def cli_cases():
    """Receive mode must not degrade to silent acceptance without a config."""
    result = subprocess.run(
        ["python", str(HERE / "validate_packet.py"), str(HERE / "fixture-clean.md"),
         "--mode", "receive"],
        text=True, capture_output=True,
    )
    assert result.returncode == 2, result.stdout
    assert "requires --config and --repo-root" in result.stdout, result.stdout


def _boundary_config(repo: Path, name: str, check_command: str) -> Path:
    config = repo / name
    config.write_text(json.dumps({
        "state_file": ".claude/session-state.json",
        "close_commit": {"contains": "RITUAL:"},
        "packet_dir": "packets",
        "receiver_checks": [{"name": "under-test", "command": check_command}],
    }), encoding="utf-8")
    return config


def red_check_cases():
    """A producer that has measured a receiver check red writes no packet.

    skills#238: snapshot_state.py recorded exit_code 1 in tests[] and still
    wrote the packet, so the next session paid for a failure the closing
    session had already observed. Three surfaces refuse now: both producer
    scripts before the file exists, and produce mode on a manifest that
    already carries a red entry (a packet written by another caller).
    """
    red, _ = validator.extract(HERE / "fixture-red-check.md")
    errors = validator.validate_recorded_checks(red)
    assert any("recorded receiver check failed" in e for e in errors), errors
    assert any("tests[1]" in e for e in errors), errors
    clean, _ = validator.extract(HERE / "fixture-clean.md")
    assert not validator.validate_recorded_checks(clean)

    result = subprocess.run(
        ["python", str(HERE / "validate_packet.py"), str(HERE / "fixture-red-check.md"),
         "--mode", "produce"],
        text=True, capture_output=True,
    )
    assert result.returncode == 2, result.stdout
    assert "recorded receiver check failed" in result.stdout, result.stdout

    snapshot_py = _pair_script("snapshot_state.py")
    close_py = _pair_script("close_session.py")
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp)
        _init_repo(repo)
        packet_dir = repo / "packets"
        args = ["--repo-root", str(repo), "--objective", "x",
                "--next-action", "y", "--purpose", "z"]

        red_config = _boundary_config(repo, "red.json", FAILING_COMMAND)
        result = subprocess.run(
            ["python", str(snapshot_py), "--config", str(red_config), *args],
            text=True, capture_output=True,
        )
        assert result.returncode != 0, "snapshot wrote a packet after a red check"
        assert FAILING_COMMAND in result.stderr, result.stderr
        assert not packet_dir.exists() or not list(packet_dir.glob("*.md")), \
            "snapshot refused but a packet file exists"

        green_config = _boundary_config(repo, "green.json", PASSING_COMMAND)
        result = subprocess.run(
            ["python", str(snapshot_py), "--config", str(green_config), *args],
            text=True, capture_output=True,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        assert Path(result.stdout.strip()).is_file(), "green snapshot wrote no packet"

        # close_session.py carries its own snapshot stage and must refuse the
        # same way. The close commit stands; only the packet is withheld.
        before = sorted(packet_dir.glob("*.md"))
        result = subprocess.run(
            ["python", str(close_py), "--config", str(red_config), *args],
            text=True, capture_output=True,
        )
        assert result.returncode != 0, "close wrote a packet after a red check"
        payload = json.loads(result.stdout)
        assert payload["failed_receiver_checks"][0]["name"] == "under-test", payload
        assert sorted(packet_dir.glob("*.md")) == before, "close refused but a packet appeared"


def assertions_held_cases():
    """A REJECTED receive receipt says whether every packet assertion held.

    Ruled S411 (a private research issue, direction D): the verdict vocabulary
    stays ACCEPTED / REJECTED. A defective receiver check on a sound packet
    still rejects, but the receipt now states that the packet's own
    assertions held and names the failing checks, so the reader can tell a
    packet defect from a gate defect. Both directions are controlled here.
    """
    close_py = _pair_script("close_session.py")
    open_py = _pair_script("open_session.py")
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp)
        _init_repo(repo)
        green_config = _boundary_config(repo, "green.json", PASSING_COMMAND)
        red_config = _boundary_config(repo, "red.json", FAILING_COMMAND)
        closed = subprocess.run(
            ["python", str(close_py), "--config", str(green_config),
             "--repo-root", str(repo), "--objective", "x",
             "--next-action", "y", "--purpose", "z"],
            text=True, capture_output=True,
        )
        assert closed.returncode == 0, closed.stdout + closed.stderr
        out = json.loads(closed.stdout)
        head = out["head"]
        sound = _fill_packet(Path(out["packet_path"]), head)

        # The receiver's check is defective; the packet is sound.
        result = subprocess.run(
            ["python", str(HERE / "validate_packet.py"), str(sound),
             "--mode", "receive", "--repo-root", str(repo), "--config", str(red_config)],
            text=True, capture_output=True,
        )
        assert result.returncode == 2, result.stdout
        receipt = json.loads(result.stdout)
        assert receipt["verdict"] == "REJECTED", receipt
        assert receipt["packet_assertions_held"] is True, receipt
        assert receipt["failed_receiver_checks"] == ["under-test"], receipt
        assert list(receipt)[-1] == "summary", "the plain-words line must be last"
        assert "under-test" in receipt["summary"], receipt
        assert "receiver checks alone" in receipt["summary"], receipt

        # open_session.py passes the classification through unchanged.
        result = subprocess.run(
            ["python", str(open_py), str(sound),
             "--config", str(red_config), "--repo-root", str(repo)],
            text=True, capture_output=True,
        )
        assert result.returncode != 0, result.stdout
        receipt = json.loads(result.stdout)
        assert receipt["verdict"] == "REJECTED", receipt
        assert receipt["packet_assertions_held"] is True, receipt
        assert list(receipt)[-1] == "summary", receipt

        # Red control: a failing claim probe under the same defective check
        # rejects with the field false. The rejection is the packet's.
        failed, _ = validator.extract(HERE / "fixture-failed-probe.md")
        failed["repository"]["head"] = head
        failed["repository"]["branch"] = "main"
        failed["repository"].update(validator.measure_tree(repo, "packets"))
        broken = repo / "packets" / "broken.md"
        broken.write_text(
            f"<!-- SESSION-PACKET-V1\n{json.dumps(failed)}\nSESSION-PACKET-V1 -->\n"
            "## Narrative\nx\n## Decisions\nx\n## What We Tried\nx\n## Resume Bootstrap\nx\n",
            encoding="utf-8",
        )
        result = subprocess.run(
            ["python", str(HERE / "validate_packet.py"), str(broken),
             "--mode", "receive", "--repo-root", str(repo), "--config", str(red_config)],
            text=True, capture_output=True,
        )
        assert result.returncode == 2, result.stdout
        receipt = json.loads(result.stdout)
        assert receipt["packet_assertions_held"] is False, receipt
        assert any("path probe failed" in e for e in receipt["errors"]), receipt

        # An ACCEPTED receipt carries no classification: there is nothing to
        # classify, and an always-present field would read as a verdict.
        result = subprocess.run(
            ["python", str(HERE / "validate_packet.py"), str(sound),
             "--mode", "receive", "--repo-root", str(repo), "--config", str(green_config)],
            text=True, capture_output=True,
        )
        assert result.returncode == 0, result.stdout
        assert "packet_assertions_held" not in json.loads(result.stdout)


def _cache_config(
    repo: Path,
    name: str,
    checks: list[dict],
    cache_path: Path | None,
    extra: dict | None = None,
) -> Path:
    config = repo / name
    payload: dict = {
        "state_file": ".claude/session-state.json",
        "packet_dir": "packets",
        "receiver_checks": checks,
    }
    if cache_path is not None:
        payload["receiver_check_cache"] = str(cache_path)
    if extra:
        payload.update(extra)
    config.write_text(json.dumps(payload), encoding="utf-8")
    return config


def _receive_receipt(repo: Path, config_path: Path, packet: Path) -> tuple[int, dict]:
    result = subprocess.run(
        ["python", str(HERE / "validate_packet.py"), str(packet),
         "--mode", "receive", "--repo-root", str(repo), "--config", str(config_path)],
        text=True, capture_output=True,
    )
    return result.returncode, json.loads(result.stdout)


def _open_receipt(repo: Path, config_path: Path, packet: Path) -> tuple[int, dict]:
    open_py = _pair_script("open_session.py")
    result = subprocess.run(
        ["python", str(open_py), str(packet),
         "--config", str(config_path), "--repo-root", str(repo)],
        text=True, capture_output=True,
    )
    return result.returncode, json.loads(result.stdout)


def _count_runs(repo: Path) -> int:
    path = repo / "run-count.txt"
    if not path.is_file():
        return 0
    return len([ln for ln in path.read_text(encoding="utf-8").splitlines() if ln])


def _age_cache(cache_path: Path, days: int = 8) -> None:
    data = json.loads(cache_path.read_text(encoding="utf-8"))
    then = datetime.now(timezone.utc) - timedelta(days=days)
    for entry in data["checks"].values():
        entry["cached_at"] = then.isoformat().replace("+00:00", "Z")
    cache_path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _prepared_repo(tmp: str, checks: list[dict], cache_path: Path | None):
    """Init a repo with inputs, a packet at HEAD, and a boundary config."""
    repo = Path(tmp) / "repo"
    repo.mkdir(parents=True)
    _init_repo(repo)
    inputs = repo / "inputs"
    inputs.mkdir()
    (inputs / "locked.txt").write_text("locked-v1\n", encoding="utf-8")
    (inputs / "other.txt").write_text("other\n", encoding="utf-8")
    (repo / "outside.txt").write_text("outside\n", encoding="utf-8")
    head = validator.git(repo, "rev-parse", "HEAD")
    packet = _fill_packet(repo / "packet.md", head)
    config = _cache_config(repo, "boundary.json", checks, cache_path)
    _record_status(repo, packet)
    return repo, packet, config


def _record_status(repo: Path, packet: Path) -> None:
    """Write the tree as it is now into a hand-made packet, as the producer would, without a digest."""
    manifest, _ = validator.extract(packet)
    status = validator.status_porcelain(repo, validator.tree_excludes(repo, "packets", packet))
    repository = {k: v for k, v in manifest["repository"].items() if k != "tree_digest"}
    head = validator.git(repo, "rev-parse", "HEAD")
    _set_manifest(packet, repository={**repository, "head": head, "status_porcelain": status})


def cache_hit_and_input_change_cases():
    """A byte change under cache_inputs re-runs the check; a hit does not.

    The key covers the key version, the repository root, the command string,
    the Python version, `git --version` and the sha256 of the bytes on disk of
    cache_inputs. One byte under a declared input
    changes the key, so the last passing run is no longer the answer.
    """
    with tempfile.TemporaryDirectory() as tmp:
        cache_path = Path(tmp) / "check-cache.json"
        repo, packet, config = _prepared_repo(tmp, [{
            "name": "counter",
            "command": COUNTER_PASS,
            "cache_inputs": ["inputs/locked.txt"],
        }], cache_path)

        code, receipt = _receive_receipt(repo, config, packet)
        assert code == 0, receipt
        first = receipt["checks"][0]
        assert first["status"] == "passed", first
        assert first["exit_code"] == 0, first
        assert _count_runs(repo) == 1, "first open must execute the check"
        _record_status(repo, packet)  # the check left a file behind
        assert cache_path.is_file(), "a passing cacheable check must be cached"

        code, receipt = _receive_receipt(repo, config, packet)
        assert code == 0, receipt
        second = receipt["checks"][0]
        assert second["status"] == "cached", second
        assert second["exit_code"] == 0, second
        assert second.get("cache_key"), second
        assert second.get("cached_at"), second
        assert _count_runs(repo) == 1, "unchanged inputs must not re-run the check"

        check = json.loads(config.read_text(encoding="utf-8"))["receiver_checks"][0]
        key_before = validator.check_cache_key(check, repo)
        assert second["cache_key"] == key_before, (second, key_before)
        # The key is over each input's resolved path, so the root's spelling
        # cannot move it. The entry points pass a resolved root; a caller
        # passing an unresolved one (an 8.3 short name such as RUNNER~1, or a
        # `..` segment) must compute the same key, or the cache never hits.
        respelled = repo / "inputs" / ".."
        assert validator.check_cache_key(check, respelled) == key_before, (
            "the cache key must not depend on how the repo root is spelled"
        )

        locked = repo / "inputs" / "locked.txt"
        locked.write_text("locked-v2\n", encoding="utf-8")
        key_after = validator.check_cache_key(check, repo)
        # A passed entry carries no cache_key, so the key is computed, not read
        # off the receipt: comparing against an absent field always differs.
        assert key_after != key_before, "one byte under cache_inputs must change the key"
        code, receipt = _receive_receipt(repo, config, packet)
        assert code == 0, receipt
        third = receipt["checks"][0]
        assert third["status"] == "passed", third
        assert third["exit_code"] == 0, third
        stored = json.loads(cache_path.read_text(encoding="utf-8"))["checks"]
        assert key_after in stored, "the re-run must be cached under the new key"
        assert _count_runs(repo) == 2, "a byte change under cache_inputs must re-run"


def cache_outside_change_cases():
    """A change outside every cache_inputs re-runs no cached check."""
    with tempfile.TemporaryDirectory() as tmp:
        cache_path = Path(tmp) / "check-cache.json"
        repo, packet, config = _prepared_repo(tmp, [{
            "name": "counter",
            "command": COUNTER_PASS,
            "cache_inputs": ["inputs/locked.txt"],
        }], cache_path)

        code, receipt = _receive_receipt(repo, config, packet)
        assert code == 0, receipt
        assert receipt["checks"][0]["status"] == "passed"
        assert _count_runs(repo) == 1
        _record_status(repo, packet)  # the check left a file behind

        (repo / "inputs" / "other.txt").write_text("other-changed\n", encoding="utf-8")
        (repo / "outside.txt").write_text("outside-changed\n", encoding="utf-8")
        code, receipt = _receive_receipt(repo, config, packet)
        assert code == 0, receipt
        check = receipt["checks"][0]
        assert check["status"] == "cached", check
        assert _count_runs(repo) == 1, (
            "a change outside cache_inputs must not re-run a cached check"
        )


def cache_directory_inputs_cases():
    """A directory in cache_inputs covers every file under it."""
    with tempfile.TemporaryDirectory() as tmp:
        cache_path = Path(tmp) / "check-cache.json"
        repo, packet, config = _prepared_repo(tmp, [{
            "name": "counter",
            "command": COUNTER_PASS,
            "cache_inputs": ["inputs/"],
        }], cache_path)

        code, receipt = _receive_receipt(repo, config, packet)
        assert code == 0, receipt
        assert receipt["checks"][0]["status"] == "passed"
        assert _count_runs(repo) == 1

        code, receipt = _receive_receipt(repo, config, packet)
        assert receipt["checks"][0]["status"] == "cached"
        assert _count_runs(repo) == 1

        # other.txt sits under the declared directory, so a byte there re-runs.
        (repo / "inputs" / "other.txt").write_text("other-v2\n", encoding="utf-8")
        code, receipt = _receive_receipt(repo, config, packet)
        assert receipt["checks"][0]["status"] == "passed", receipt["checks"][0]
        assert _count_runs(repo) == 2


def cache_failing_never_cached_cases():
    """A failing check is never served from cache.

    Run it failing twice with no change: the second run must execute again
    and fail. Only passing runs are cached.
    """
    with tempfile.TemporaryDirectory() as tmp:
        cache_path = Path(tmp) / "check-cache.json"
        repo, packet, config = _prepared_repo(tmp, [{
            "name": "counter-fail",
            "command": COUNTER_FAIL,
            "cache_inputs": ["inputs/locked.txt"],
        }], cache_path)

        code, receipt = _receive_receipt(repo, config, packet)
        assert code == 2, receipt
        first = receipt["checks"][0]
        assert first["status"] == "failed", first
        assert first["exit_code"] != 0, first
        assert _count_runs(repo) == 1
        assert not cache_path.is_file() or not json.loads(
            cache_path.read_text(encoding="utf-8")
        ).get("checks"), "a failing check must not be cached"

        code, receipt = _receive_receipt(repo, config, packet)
        assert code == 2, receipt
        second = receipt["checks"][0]
        assert second["status"] == "failed", second
        assert second["exit_code"] != 0, second
        assert _count_runs(repo) == 2, (
            "a failing check must execute again, never be served from cache"
        )


def cache_weekly_disagreement_cases():
    """A planted disagreement is caught by the weekly full run and fails the open.

    The cache records a pass under the current key. The check's real outcome
    then changes without any cache_inputs byte changing — the flag the command
    tests is outside the key. Once a week the full run executes every check
    uncached, compares against the cached verdict, and refuses the open on a
    disagreement while clearing that check's cache entry.
    """
    with tempfile.TemporaryDirectory() as tmp:
        cache_path = Path(tmp) / "check-cache.json"
        checks = [{
            "name": "flagged",
            "command": FLAG_CHECK,
            "cache_inputs": ["inputs/locked.txt"],
        }]
        repo, packet, config = _prepared_repo(tmp, checks, cache_path)
        (repo / "flag-ok").write_text("ok\n", encoding="utf-8")

        # close_session writes durable state the open requires. It shares the
        # open's cache, so its passing run is the verdict the open serves.
        closed = _close(repo, config)
        assert closed.returncode == 0, closed.stdout + closed.stderr
        closed_out = json.loads(closed.stdout)
        packet = _fill_packet(Path(closed_out["packet_path"]), closed_out["head"])

        code, receipt = _open_receipt(repo, config, packet)
        assert code == 0, receipt
        assert receipt["verdict"] == "ACCEPTED", receipt
        assert receipt["checks"][0]["status"] == "cached", receipt["checks"][0]
        cached = json.loads(cache_path.read_text(encoding="utf-8"))
        assert cached.get("checks"), "the close must have populated the cache"

        _age_cache(cache_path)
        (repo / "flag-ok").unlink()
        _record_status(repo, packet)

        code, receipt = _open_receipt(repo, config, packet)
        assert code == 2, receipt
        assert receipt["verdict"] == "REJECTED", receipt
        errors = receipt["errors"]
        assert any("cache disagreement" in e for e in errors), errors
        assert any("flagged" in e for e in errors), errors
        after = json.loads(cache_path.read_text(encoding="utf-8"))
        assert not after.get("checks"), (
            "a weekly disagreement must clear that check's cache entry"
        )



def _close(
    repo: Path, config: Path, env: dict | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["python", str(_pair_script("close_session.py")), "--config", str(config),
         "--repo-root", str(repo), "--objective", "x",
         "--next-action", "y", "--purpose", "z"],
        capture_output=True, env=env, encoding="utf-8", errors="replace",
    )


def cache_close_shares_cases():
    """The close and the open share one cache under one key rule (issue #371).

    A close runs every receiver check; an open on the unchanged tree right
    after it must serve each cacheable check from the close's run rather than
    execute it a second time. A check with no cache_inputs still runs.
    """
    with tempfile.TemporaryDirectory() as tmp:
        cache_path = Path(tmp) / "check-cache.json"
        repo, _, config = _prepared_repo(tmp, [
            {"name": "counter", "command": COUNTER_PASS,
             "cache_inputs": ["inputs/locked.txt"]},
            {"name": "uncached", "command": PASSING_COMMAND},
        ], cache_path)

        closed = _close(repo, config)
        assert closed.returncode == 0, closed.stdout + closed.stderr
        assert _count_runs(repo) == 1, "the close must execute the check"
        assert cache_path.is_file(), "the close must write the shared cache"
        closed_out = json.loads(closed.stdout)
        packet = _fill_packet(Path(closed_out["packet_path"]), closed_out["head"])

        code, receipt = _open_receipt(repo, config, packet)
        assert code == 0, receipt
        by_name = {c["name"]: c for c in receipt["checks"]}
        assert by_name["counter"]["status"] == "cached", by_name["counter"]
        assert by_name["uncached"]["status"] == "passed", by_name["uncached"]
        assert _count_runs(repo) == 1, (
            "an open after a close on an unchanged tree must not re-run a cached check"
        )

        # A second close serves the check from the cache. Its packet must say
        # so: the verdict is the cached run's, observed when that run happened,
        # not stamped as though the close had just executed it.
        closed = _close(repo, config)
        assert closed.returncode == 0, closed.stdout + closed.stderr
        assert _count_runs(repo) == 1, "a close on an unchanged tree serves the cache"
        manifest, _ = validator.extract(Path(json.loads(closed.stdout)["packet_path"]))
        entry = next(t for t in manifest["tests"] if t["command"] == COUNTER_PASS)
        assert entry["status"] == "cached", entry
        assert entry["cache_key"] == by_name["counter"]["cache_key"], entry
        assert entry["cached_at"] == by_name["counter"]["cached_at"], entry
        assert entry["observed_at"] == entry["cached_at"], entry


class _TornFile:
    """A writable file that dies halfway through its first write."""

    def __init__(self, handle):
        self._handle = handle

    def write(self, data):
        self._handle.write(data[: len(data) // 2])
        self._handle.flush()
        raise OSError("simulated interruption mid-write")

    def __getattr__(self, name):
        return getattr(self._handle, name)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self._handle.close()
        return False


def cache_atomic_write_cases():
    """An interrupted cache write never leaves a corrupt cache file (issue #371).

    Two writers share one machine-level cache, and either can die mid-write.
    The write is torn halfway through by patching io.open, which every
    standard-library text write goes through. The cache file must still hold
    the last complete write, and no partial temp file may be left beside it.
    """
    import io
    with tempfile.TemporaryDirectory() as tmp:
        cache_path = Path(tmp) / "cache-dir" / "check-cache.json"
        good = {"checks": {"k1": {"exit_code": 0, "cached_at": "t", "command": "c"}}}
        validator.save_cache(cache_path, good)
        assert validator.load_cache(cache_path) == good

        real_open = io.open

        def torn_open(file, mode="r", *args, **kwargs):
            handle = real_open(file, mode, *args, **kwargs)
            return _TornFile(handle) if any(m in mode for m in "wax+") else handle

        newer = {"checks": {"k2": {"exit_code": 0, "cached_at": "u", "command": "d"}}}
        io.open = torn_open
        try:
            try:
                validator.save_cache(cache_path, newer)
            except OSError:
                pass
        finally:
            io.open = real_open

        raw = cache_path.read_text(encoding="utf-8")
        try:
            survived = json.loads(raw)
        except json.JSONDecodeError:
            raise AssertionError(
                f"an interrupted write left a corrupt cache file: {raw!r}"
            ) from None
        assert survived == good, survived
        leftovers = sorted(p.name for p in cache_path.parent.iterdir())
        assert leftovers == ["check-cache.json"], leftovers


def cache_path_confined_cases():
    """A relative receiver_check_cache never lands in the repo tree (issue #371).

    It resolves under the default cache directory, outside every tree. One
    that climbs out of that directory is refused, not followed.
    """
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp) / "repo"
        repo.mkdir()
        cache_dir = validator.default_cache_path().parent
        resolved = validator.resolve_cache_path(
            {"receiver_check_cache": "team/cache.json"}, repo,
        )
        assert resolved == cache_dir / "team" / "cache.json", resolved
        assert repo.resolve() not in resolved.resolve().parents, resolved
        try:
            escaped = validator.resolve_cache_path(
                {"receiver_check_cache": "../../escape.json"}, repo,
            )
        except validator.PacketError as exc:
            assert "receiver_check_cache" in str(exc), exc
        else:
            raise AssertionError(f"a climbing relative path was followed: {escaped}")
        absolute = Path(tmp) / "elsewhere" / "cache.json"
        assert validator.resolve_cache_path(
            {"receiver_check_cache": str(absolute)}, repo,
        ) == absolute


def cache_no_inputs_fields_cases():
    """A config with no cache_inputs keeps prior fields, plus status and duration_ms."""
    with tempfile.TemporaryDirectory() as tmp:
        cache_path = Path(tmp) / "check-cache.json"
        repo, packet, config = _prepared_repo(tmp, [{
            "name": "under-test",
            "command": PASSING_COMMAND,
        }], None)

        code, receipt = _receive_receipt(repo, config, packet)
        assert code == 0, receipt
        assert receipt["verdict"] == "ACCEPTED", receipt
        check = receipt["checks"][0]
        # Prior fields unchanged.
        assert check["name"] == "under-test"
        assert check["command"] == PASSING_COMMAND
        assert check["exit_code"] == 0
        assert "output" in check
        # New fields present.
        assert check["status"] == "passed", check
        assert isinstance(check["duration_ms"], int), check
        assert "cache_key" not in check
        assert "cached_at" not in check
        assert not cache_path.exists(), (
            "a config with no cache_inputs must not open a cache file"
        )

        red_config = _cache_config(repo, "red.json", [{
            "name": "under-test",
            "command": FAILING_COMMAND,
        }], None)
        code, receipt = _receive_receipt(repo, red_config, packet)
        assert code == 2, receipt
        check = receipt["checks"][0]
        assert check["status"] == "failed", check
        assert check["exit_code"] != 0
        assert isinstance(check["duration_ms"], int), check
        assert "stdout" in check or "stderr" in check


def cache_expand_cases():
    """`~` expands; a directory means every file under it; key covers command."""
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp) / "repo"
        repo.mkdir()
        _init_repo(repo)
        with tempfile.NamedTemporaryFile(
            dir=Path.home(), prefix=".im-up-cache-expand-probe-", delete=False
        ) as probe:
            probe.write(b"home-probe\n")
            home_file = Path(probe.name)
        try:
            key_home = validator.check_cache_key(
                {"command": "true", "cache_inputs": [f"~/{home_file.name}"]},
                repo,
            )
            key_home_other = validator.check_cache_key(
                {"command": "true", "cache_inputs": [str(home_file)]},
                repo,
            )
            assert key_home and key_home_other
            assert key_home == key_home_other, "~ must expand to the same file"
        finally:
            home_file.unlink(missing_ok=True)

        now = datetime.now(timezone.utc)
        for cached_at, due in ((now - timedelta(days=6), False), (now - timedelta(days=7), True),
                               (now + timedelta(days=1), True)):
            assert validator.recheck_due({"cached_at": cached_at.isoformat()}) is due, (cached_at, due)
        for unreadable in ({}, {"cached_at": "soon"}, {"cached_at": now.replace(tzinfo=None).isoformat()}):
            assert validator.recheck_due(unreadable), unreadable

        (repo / "inputs").mkdir()
        (repo / "inputs" / "a.txt").write_text("a\n", encoding="utf-8")
        (repo / "inputs" / "b.txt").write_text("b\n", encoding="utf-8")
        key_dir = validator.check_cache_key(
            {"command": "true", "cache_inputs": ["inputs"]}, repo
        )
        key_a_only = validator.check_cache_key(
            {"command": "true", "cache_inputs": ["inputs/a.txt"]}, repo
        )
        assert key_dir and key_a_only
        assert key_dir != key_a_only, "a directory covers more than one file"

        key_cmd1 = validator.check_cache_key(
            {"command": "true", "cache_inputs": ["inputs/a.txt"]}, repo
        )
        key_cmd2 = validator.check_cache_key(
            {"command": "false", "cache_inputs": ["inputs/a.txt"]}, repo
        )
        assert key_cmd1 != key_cmd2, "the command string is part of the key"

        assert validator.check_cache_key({"command": "true"}, repo) is None


def cache_inputs_type_cases():
    """cache_inputs must be a list of strings; anything else is refused (#401)."""
    import hashlib as _h
    import subprocess as _s
    import sys
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp) / "repo"
        repo.mkdir()
        _init_repo(repo)
        (repo / "README.md").write_text("r\n", encoding="utf-8")
        for bad in ("README.md", [1], ["README.md", None]):
            try:
                validator.check_cache_key(
                    {"command": "true", "cache_inputs": bad}, repo
                )
            except validator.PacketError as exc:
                assert "cache_inputs" in str(exc) and "true" in str(exc), exc
            else:
                raise AssertionError(f"cache_inputs={bad!r} must be refused")
        # A list of strings keys exactly as the documented formula says.
        target = repo / "README.md"
        git_v = _s.run(["git", "--version"], text=True, capture_output=True)
        parts = [validator.CACHE_KEY_VERSION, str(repo.resolve()), "true", sys.version, git_v.stdout.strip() or git_v.stderr.strip(),
                 ["README.md", None, str(target.resolve()), target.stat().st_mode, _h.sha256(target.read_bytes()).hexdigest()]]
        want = _h.sha256(json.dumps(parts).encode("utf-8")).hexdigest()
        got = validator.check_cache_key(
            {"command": "true", "cache_inputs": ["README.md"]}, repo
        )
        assert got == want, (got, want)


# A check that prints U+0141 (UTF-8 C5 81; 0x81 has no cp1252 mapping)
# followed by a byte that is not valid UTF-8, then fails so its output is
# kept in the receipt. Shell-neutral: runs under cmd.exe and /bin/sh.
NON_CP1252_CHECK = (
    "python -c \"import sys; sys.stdout.buffer.write(bytes([0xc5, 0x81, 0x20, 0xff])); "
    "sys.stdout.flush(); sys.exit(1)\""
)


def utf8_check_output_cases():
    """Check output decodes as UTF-8 whatever the caller's locale (issue #372).

    The validator is run with UTF-8 mode off and PYTHONIOENCODING=cp1252, the
    environment of a Windows host outside a closer that sets them. A check
    printing a character outside cp1252 crashed the validator there. The
    trailing invalid byte makes the case discriminate on a UTF-8 host too:
    strict UTF-8 decoding crashes on it, errors="replace" does not.
    """
    import os
    with tempfile.TemporaryDirectory() as tmp:
        repo, packet, config = _prepared_repo(tmp, [{
            "name": "non-cp1252",
            "command": NON_CP1252_CHECK,
        }], None)
        env = dict(os.environ, PYTHONUTF8="0", PYTHONIOENCODING="cp1252")
        result = subprocess.run(
            ["python", str(HERE / "validate_packet.py"), str(packet),
             "--mode", "receive", "--repo-root", str(repo), "--config", str(config)],
            capture_output=True, env=env,
        )
        stdout = result.stdout.decode("utf-8", errors="replace")
        try:
            receipt = json.loads(stdout)
        except json.JSONDecodeError:
            raise AssertionError(
                "validator crashed on non-cp1252 check output: "
                + result.stderr.decode("utf-8", errors="replace")[-600:]
            ) from None
        assert result.returncode == 2, receipt
        check = receipt["checks"][0]
        assert check["status"] == "failed", check
        assert "Ł" in check["stdout"], check  # decoded as UTF-8
        assert "�" in check["stdout"], check  # invalid byte replaced


def utf8_git_output_cases():
    """Git output decodes as UTF-8 whatever the caller's locale.

    The same defect as issue #372 on the validator's git calls: a branch name
    whose UTF-8 bytes include one cp1252 leaves undefined (U+0401 is D0 81)
    crashed `git branch --show-current` decoding on a cp1252 host.
    """
    import os
    branch = "feature-Ё"
    with tempfile.TemporaryDirectory() as tmp:
        repo, _, config = _prepared_repo(tmp, [{
            "name": "passing", "command": PASSING_COMMAND,
        }], None)
        subprocess.run(["git", "checkout", "-q", "-b", branch], cwd=repo, check=True)
        head = validator.git(repo, "rev-parse", "HEAD")
        packet = _fill_packet(repo / "packet.md", head, branch=branch)
        _record_status(repo, packet)
        env = dict(os.environ, PYTHONUTF8="0", PYTHONIOENCODING="cp1252")
        result = subprocess.run(
            ["python", str(HERE / "validate_packet.py"), str(packet),
             "--mode", "receive", "--repo-root", str(repo), "--config", str(config)],
            capture_output=True, env=env,
        )
        stdout = result.stdout.decode("utf-8", errors="replace")
        try:
            receipt = json.loads(stdout)
        except json.JSONDecodeError:
            raise AssertionError(
                "validator crashed on non-cp1252 git output: "
                + result.stderr.decode("utf-8", errors="replace")[-600:]
            ) from None
        assert result.returncode == 0, receipt
        assert receipt["verdict"] == "ACCEPTED", receipt

# A passing check that prints U+0141 (UTF-8 C5 81; 0x81 has no cp1252
# mapping) and then a byte that is not valid UTF-8. Shell-neutral.
NON_CP1252_PASS = (
    "python -c \"import sys; sys.stdout.buffer.write(bytes([0xc5, 0x81, 0x20, 0xff])); "
    "sys.stdout.flush()\""
)
# U+0401 is UTF-8 D0 81; 0x81 has no cp1252 mapping.
NON_CP1252_BRANCH = "feature-Ё"


def _cp1252_env() -> dict:
    import os
    return dict(os.environ, PYTHONUTF8="0", PYTHONIOENCODING="cp1252")


def utf8_snapshot_state_cases():
    """snapshot_state.py decodes check and git output as UTF-8 (issue #372).

    The card documents snapshot_state.py as the close path for a project that
    owns its own close sequence, so it must not depend on the caller's locale
    either. Run under a cp1252 locale, a passing check printing a character
    outside cp1252 crashed it with a TypeError, and so did a branch name
    outside cp1252 on its git calls.
    """
    snapshot_py = _pair_script("snapshot_state.py")
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp)
        _init_repo(repo)
        subprocess.run(["git", "checkout", "-q", "-b", NON_CP1252_BRANCH],
                       cwd=repo, check=True)
        config = _boundary_config(repo, "utf8.json", NON_CP1252_PASS)
        result = subprocess.run(
            ["python", str(snapshot_py), "--config", str(config),
             "--repo-root", str(repo), "--objective", "x",
             "--next-action", "y", "--purpose", "z"],
            capture_output=True, env=_cp1252_env(),
            encoding="utf-8", errors="replace",
        )
        assert result.returncode == 0, (
            "snapshot_state.py crashed on non-cp1252 output: " + result.stderr[-600:]
        )
        manifest, _ = validator.extract(Path(result.stdout.strip()))
        assert manifest["tests"][0]["exit_code"] == 0, manifest["tests"]
        assert manifest["repository"]["branch"] == NON_CP1252_BRANCH, manifest


def utf8_close_git_cases():
    """close_session.py decodes git output as UTF-8 whatever the locale.

    Its own git() reads `git branch --show-current`; under a cp1252 locale a
    branch name outside cp1252 crashed the close before its packet existed.
    """
    with tempfile.TemporaryDirectory() as tmp:
        repo, _, config = _prepared_repo(tmp, [{
            "name": "passing", "command": PASSING_COMMAND,
        }], None)
        subprocess.run(["git", "checkout", "-q", "-b", NON_CP1252_BRANCH],
                       cwd=repo, check=True)
        closed = _close(repo, config, env=_cp1252_env())
        assert closed.returncode == 0, (
            "close crashed on non-cp1252 git output: "
            + (closed.stdout + closed.stderr)[-600:]
        )
        manifest, _ = validator.extract(Path(json.loads(closed.stdout)["packet_path"]))
        assert manifest["repository"]["branch"] == NON_CP1252_BRANCH, manifest


# Every file measured byte-identical across the pair (sha256, 2026-08-24) is
# in the contract. If a file stops being shared, REMOVE it from this tuple and
# record why in the removing change -- a contract that silently narrows is the
# defect the contract exists to catch. Card-private scripts are absent on
# purpose: snapshot_state.py and close_session.py exist only in im-down;
# open_session.py exists only in im-up. They are not shared and must not be
# added here to force a false symmetry.
SHARED_PARITY_CONTRACT = (
    "CONFIG.example.json",
    "PACKET-FORMAT.md",
    "fixture-clean.md",
    "fixture-failed-probe.md",
    "fixture-missing-field.md",
    "fixture-red-check.md",
    "fixture-stale.md",
    "fixture-tree-digest.md",
    "test_validate_packet.py",
    "validate_packet.py",
)


def duplication_case() -> tuple[bool, str]:
    """The pair ships shared files in two directories. They must not drift.

    Guarding only three files was too narrow: eight files are byte-identical
    across the pair, and a change to any of the other five diverged the cards
    with nothing to catch it. The contract now names every shared file, and
    the run reports which files it compared, so a future narrowing shows up
    in the output rather than only in the source.

    Returns (verified, message). On a single-card install there is no sibling
    to compare against, so parity is NOT VERIFIED rather than passed -- a
    suite that prints no-drift having compared nothing reports a property it
    did not test. A sibling that exists but lacks a contract file has drifted:
    absence is a difference, not a skip.
    """
    sibling_name = {"im-down": "im-up", "im-up": "im-down"}.get(HERE.name)
    if sibling_name is None:
        # A copied or renamed install is a single-card layout, not a crash:
        # the pre-adoption run must finish and say what it could not test.
        return (False,
                f"parity NOT VERIFIED: this card runs from directory "
                f"'{HERE.name}', not one of the im-down/im-up pair, so the "
                f"{len(SHARED_PARITY_CONTRACT)}-file shared contract was "
                "not tested")
    sibling_dir = HERE.parent / sibling_name
    if not sibling_dir.is_dir():
        return (False,
                f"parity NOT VERIFIED: sibling card '{sibling_name}' is not "
                f"present, so the {len(SHARED_PARITY_CONTRACT)}-file shared "
                "contract was not tested")
    for filename in SHARED_PARITY_CONTRACT:
        ours = HERE / filename
        theirs = sibling_dir / filename
        assert ours.exists(), \
            f"{filename} is in the parity contract but absent from {HERE.name}"
        assert theirs.exists(), \
            f"{filename} is in the parity contract but absent from {sibling_name}"
        assert theirs.read_bytes() == ours.read_bytes(), \
            f"{filename} has drifted from {sibling_name}"
    compared = ", ".join(SHARED_PARITY_CONTRACT)
    return (True,
            f"parity: compared {len(SHARED_PARITY_CONTRACT)} shared files "
            f"against {sibling_name}: {compared}")


def _pair_script(name: str) -> Path:
    """Resolve a card-private script from this card or its sibling."""
    local = HERE / name
    if local.is_file():
        return local
    sibling_name = {"im-down": "im-up", "im-up": "im-down"}.get(HERE.name)
    if sibling_name:
        sibling = HERE.parent / sibling_name / name
        if sibling.is_file():
            return sibling
    raise FileNotFoundError(f"{name} not found on {HERE.name} or its sibling")


def _init_repo(repo: Path) -> None:
    subprocess.run(["git", "init", "-b", "main"], cwd=repo, check=True,
                    capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"],
                    cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "Test"],
                    cwd=repo, check=True)
    (repo / "README.md").write_text("fixture", encoding="utf-8")
    subprocess.run(["git", "add", "README.md"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-m", "initial"],
                    cwd=repo, check=True, capture_output=True)


def _fill_packet(scaffold: Path, head: str, branch: str = "main") -> Path:
    """Replace scaffold markers with a produce/receive-valid body at HEAD, keeping the measured tree."""
    clean, _ = validator.extract(HERE / "fixture-clean.md")
    if scaffold.is_file():
        measured, _ = validator.extract(scaffold)
        clean["created_at"] = measured["created_at"]
        clean["repository"].update(measured["repository"])
    clean["repository"]["head"] = head
    clean["repository"]["branch"] = branch
    body = (
        f"<!-- SESSION-PACKET-V1\n{json.dumps(clean, indent=2)}\n"
        "SESSION-PACKET-V1 -->\n"
        "## Narrative\nTest.\n## Decisions\nNone.\n"
        "## What We Tried\nNone.\n## Resume Bootstrap\nNext.\n"
    )
    scaffold.write_text(body, encoding="utf-8")
    return scaffold


def close_session_cases():
    """close_session.py is the one public close: state, commit, then packet.

    Ordering lives inside one process. A config without state_file fails
    rather than writing a packet with no doctrine. The filled packet's HEAD
    equals the close commit and passes both produce and receive mode.
    """
    close_py = _pair_script("close_session.py")
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp)
        _init_repo(repo)
        head_before = validator.git(repo, "rev-parse", "HEAD")

        config = repo / "boundary.json"
        config.write_text(json.dumps({
            "state_file": ".claude/session-state.json",
            "close_commit": {"contains": "RITUAL:"},
            "packet_dir": "packets",
            "receiver_checks": [{
                "name": "clean-tree",
                "command": "git diff --quiet && git diff --cached --quiet",
            }],
        }), encoding="utf-8")

        result = subprocess.run(
            ["python", str(close_py),
             "--config", str(config),
             "--repo-root", str(repo),
             "--objective", "Finish the feature",
             "--next-action", "Run tests",
             "--purpose", "Continue work"],
            text=True, capture_output=True,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        out = json.loads(result.stdout)

        state_path = Path(out["state_path"])
        assert state_path.is_file(), "state file was not created"
        state = json.loads(state_path.read_text(encoding="utf-8"))
        assert state["objective"] == "Finish the feature"
        assert state["next_action"]["task"] == "Run tests"
        assert state["next_action"]["purpose"] == "Continue work"
        assert state["repository"]["head"] == head_before
        assert "created_at" in state

        head_after = out["head"]
        assert head_after != head_before, "HEAD was not moved by close commit"
        assert head_after == validator.git(repo, "rev-parse", "HEAD")
        message = validator.git(repo, "log", "-1", "--pretty=%B")
        assert "RITUAL:" in message, f"commit missing marker: {message}"
        tracked = validator.git(repo, "ls-files", ".claude/session-state.json")
        assert tracked, "state file not tracked after commit"

        packet_path = Path(out["packet_path"])
        assert packet_path.is_file(), "packet scaffold was not created"
        data, _ = validator.extract(packet_path)
        assert data["repository"]["head"] == head_after, (
            "packet HEAD must equal the close commit, not the pre-close HEAD"
        )

        # Doctrine skip: no state_file key → close refuses before any packet.
        bad_config = repo / "bad.json"
        bad_config.write_text(json.dumps({
            "close_commit": {"contains": "RITUAL:"},
            "packet_dir": "packets",
        }), encoding="utf-8")
        result = subprocess.run(
            ["python", str(close_py),
             "--config", str(bad_config),
             "--repo-root", str(repo),
             "--objective", "x", "--next-action", "y", "--purpose", "z"],
            text=True, capture_output=True,
        )
        assert result.returncode != 0, "should fail without state_file"
        assert "state_file" in result.stdout, result.stdout
        bad_config.unlink()

        # Filled packet at the close HEAD passes produce and receive.
        filled = _fill_packet(packet_path, head_after)
        result = subprocess.run(
            ["python", str(HERE / "validate_packet.py"), str(filled),
             "--mode", "produce", "--repo-root", str(repo),
             "--config", str(config)],
            text=True, capture_output=True,
        )
        assert result.returncode == 0, result.stdout
        result = subprocess.run(
            ["python", str(HERE / "validate_packet.py"), str(filled),
             "--mode", "receive", "--repo-root", str(repo),
             "--config", str(config)],
            text=True, capture_output=True,
        )
        assert result.returncode == 0, result.stdout
        receipt = json.loads(result.stdout)
        assert receipt["verdict"] == "ACCEPTED", receipt


def open_session_cases():
    """open_session.py validates the packet then loads durable state into one
    receipt. Missing state after a valid packet rejects rather than admitting
    a session with no doctrine.
    """
    close_py = _pair_script("close_session.py")
    open_py = _pair_script("open_session.py")
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp)
        _init_repo(repo)
        config = repo / "boundary.json"
        config.write_text(json.dumps({
            "state_file": ".claude/session-state.json",
            "close_commit": {"contains": "RITUAL:"},
            "packet_dir": "packets",
            "receiver_checks": [{
                "name": "clean-tree",
                "command": "git diff --quiet && git diff --cached --quiet",
            }],
        }), encoding="utf-8")

        skip_config = repo / "skip-state.json"
        skip_config.write_text(json.dumps({
            "state_file": ".claude/never-written-state.json",
            "close_commit": {"contains": "RITUAL:"},
            "packet_dir": "packets",
            "receiver_checks": [{
                "name": "clean-tree",
                "command": "git diff --quiet && git diff --cached --quiet",
            }],
        }), encoding="utf-8")

        closed = subprocess.run(
            ["python", str(close_py),
             "--config", str(config),
             "--repo-root", str(repo),
             "--objective", "Finish the feature",
             "--next-action", "Run tests",
             "--purpose", "Continue work"],
            text=True, capture_output=True,
        )
        assert closed.returncode == 0, closed.stdout + closed.stderr
        closed_out = json.loads(closed.stdout)
        filled = _fill_packet(
            Path(closed_out["packet_path"]), closed_out["head"],
        )

        result = subprocess.run(
            ["python", str(open_py), str(filled),
             "--config", str(config),
             "--repo-root", str(repo)],
            text=True, capture_output=True,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        receipt = json.loads(result.stdout)
        assert receipt["verdict"] == "ACCEPTED", receipt
        assert receipt["state_read"]["status"] == "loaded", receipt
        assert receipt["state_read"]["objective"] == "Finish the feature"
        assert receipt["state_read"]["next_action"]["task"] == "Run tests"

        # State write skipped: config names a path that was never written. It
        # was in place before the close, so the tree did not change since.
        result = subprocess.run(
            ["python", str(open_py), str(filled),
             "--config", str(skip_config),
             "--repo-root", str(repo)],
            text=True, capture_output=True,
        )
        assert result.returncode != 0, "open must fail when state file is missing"
        receipt = json.loads(result.stdout)
        assert receipt["verdict"] == "REJECTED", receipt
        assert receipt.get("state_read", {}).get("status") == "missing", receipt


MOVE_HEAD = "git commit --allow-empty -q -m moved"
SWITCH_BRANCH = "git checkout -q -b drifted"
EDIT_TRACKED = "python -c \"open('README.md', 'w').write('edited during validation')\""


def _moving_claim_packet(packet: Path, command: str) -> None:
    """Give the packet one verified claim whose trusted command probe is `command`."""
    manifest, text = validator.extract(packet)
    manifest["claims"] = [{
        "id": "moving-probe", "text": "probe", "status": "verified",
        "probe": {"kind": "command", "value": command}, "evidence": "test",
    }]
    start = text.index(validator.START) + len(validator.START)
    end = text.index(validator.END)
    packet.write_text(
        text[:start] + "\n" + json.dumps(manifest, indent=2) + "\n" + text[end:],
        encoding="utf-8",
    )


def revision_binding_cases():
    """A verdict binds to one repository identity, HEAD and branch (MRB-350).

    The validator read HEAD and branch once, before the claim probes and the
    receiver checks. A probe or check that committed or switched branch then
    passed, and the receipt said ACCEPTED for a revision the packet never named.
    The identity is now read again after the last probe and check; a change is
    a packet assertion that no longer holds, not a failed receiver check.
    """
    def run(packet: Path, config: Path, repo: Path, mode: str) -> tuple[int, dict]:
        result = subprocess.run(
            ["python", str(HERE / "validate_packet.py"), str(packet), "--mode", mode,
             "--repo-root", str(repo), "--config", str(config)],
            text=True, capture_output=True,
        )
        return result.returncode, json.loads(result.stdout)

    for command, label in ((MOVE_HEAD, "HEAD"), (SWITCH_BRANCH, "branch")):
        with tempfile.TemporaryDirectory() as tmp:
            repo, packet, config = _prepared_repo(
                tmp, [{"name": "mover", "command": command}], None)
            code, receipt = run(packet, config, repo, "receive")
            assert code == 2, f"a receiver check that moves {label} was accepted: {receipt}"
            assert any("moved during validation" in e for e in receipt["errors"]), receipt
            assert receipt["checks"][0]["exit_code"] == 0, receipt
            assert receipt["packet_assertions_held"] is False, receipt

    for mode in ("receive", "produce"):
        with tempfile.TemporaryDirectory() as tmp:
            repo, packet, config = _prepared_repo(tmp, [], None)
            payload = json.loads(config.read_text(encoding="utf-8"))
            payload["trusted_probe_commands"] = [MOVE_HEAD]
            config.write_text(json.dumps(payload), encoding="utf-8")
            _moving_claim_packet(packet, MOVE_HEAD)
            code, receipt = run(packet, config, repo, mode)
            assert code == 2, f"{mode}: a claim probe that moves HEAD was accepted: {receipt}"
            assert any("moved during validation" in e for e in receipt["errors"]), receipt

    with tempfile.TemporaryDirectory() as tmp:  # control: a check that reads HEAD only
        repo, packet, config = _prepared_repo(
            tmp, [{"name": "reader", "command": "git rev-parse HEAD"}], None)
        code, receipt = run(packet, config, repo, "receive")
        assert code == 0, receipt


def _set_manifest(packet: Path, **fields) -> None:
    """Overwrite top-level fields of the packet's manifest."""
    manifest, text = validator.extract(packet)
    manifest.update(fields)
    start = text.index(validator.START) + len(validator.START)
    packet.write_text(
        text[:start] + "\n" + json.dumps(manifest) + "\n" + text[text.index(validator.END):], encoding="utf-8")


def _claim(kind: str, value: str, ident: str = "c") -> dict:
    return {"id": ident, "text": "x", "status": "verified", "evidence": "x", "probe": {"kind": kind, "value": value}}


def container_cases():
    """A claim or test in the wrong container is refused, not read as none (MRB-372)."""
    wrong = {
        "repository": [[], None, "x"], "next_action": [[], None], "skills_dispatched": [[], None], "scope": [[], None],
        "claims": [{}, None, "x", 0, ["x"], [None], [[]]], "tests": [{}, None, "x", ["x"], [None]],
        "blockers": [{}, None], "wake_conditions": [{}, None], "failed_approaches": ["x"], "references": [{}],
    }
    for field, values in wrong.items():
        for value in values:
            data, text = validator.extract(HERE / "fixture-clean.md")
            errors = validator.validate_structure({**data, field: value}, text)
            assert errors and all(error.startswith(field) and " must be an " in error for error in errors), (field, value, errors)
    data, text = validator.extract(HERE / "fixture-clean.md")  # control: empty is sound
    assert not validator.validate_structure({**data, "claims": [], "tests": [], "blockers": []}, text)
    for probe in (None, [], {"kind": "path"}, {"kind": "path", "value": 1}, {"kind": [], "value": "x"}):
        errors = validator.validate_structure({**data, "claims": [{**_claim("path", "x"), "probe": probe}]}, text)
        assert any("typed probe" in error for error in errors), (probe, errors)
    test = {"command": "x", "exit_code": True, "observed_at": "x", "head": "x"}
    assert any("exit_code" in e for e in validator.validate_structure({**data, "tests": [test]}, text)), "true is no exit code"

    with tempfile.TemporaryDirectory() as tmp:
        repo, packet, config = _prepared_repo(tmp, [{"name": "ran", "command": "git tag it-ran"}], None)
        for field, value in (("claims", {"id": "c"}), ("tests", None), ("repository", [])):
            before = packet.read_text(encoding="utf-8")
            _set_manifest(packet, **{field: value})
            code, receipt = _receive_receipt(repo, config, packet)
            assert code == 2 and receipt["verdict"] == "REJECTED", receipt
            assert receipt["packet_assertions_held"] is False and receipt["checks"] == [], receipt
            packet.write_text(before, encoding="utf-8")
        assert not validator.git(repo, "tag"), "a check ran for a packet that cannot be read"
        packet.write_text(f"{validator.START}\n[]\n{validator.END}\n", encoding="utf-8")
        code, receipt = _receive_receipt(repo, config, packet)
        assert code == 2 and "manifest must be a JSON object" in receipt["errors"], receipt


def same_head_change_cases():
    """An acceptance doesn't outlive what a check or probe does to the tree at the same HEAD (MRB-372)."""
    remove = "python -c \"import os; os.remove('{}')\""
    write = "python -c \"open('{}', 'w').write('{}')\""

    def receive(check: str | None, claims: list, dirty: bool = False, trusted: tuple = (), notes: bool = False):
        with tempfile.TemporaryDirectory() as tmp:
            repo, packet, config = _prepared_repo(tmp, [{"name": "check", "command": check}] if check else [], None)
            (repo / "tracked.txt").write_text("one\n", encoding="utf-8")
            validator.git(repo, "add", "tracked.txt")
            validator.git(repo, "commit", "-qm", "tracked")
            (repo / "notes.txt").write_text("untracked\n", encoding="utf-8")
            if dirty:
                (repo / "tracked.txt").write_text("two\n", encoding="utf-8")
            head = validator.git(repo, "rev-parse", "HEAD")
            _set_manifest(packet, claims=claims)
            _record_status(repo, packet)
            payload = json.loads(config.read_text(encoding="utf-8"))
            payload["trusted_probe_commands"] = list(trusted)
            config.write_text(json.dumps(payload), encoding="utf-8")
            code, receipt = _receive_receipt(repo, config, packet)
            assert validator.git(repo, "rev-parse", "HEAD") == head
            return code, receipt

    tracked, untracked = _claim("path", "tracked.txt"), _claim("path", "notes.txt")
    for label, check, claims, dirty in (
        ("deletes a claimed file", remove.format("tracked.txt"), [tracked], False),
        ("edits a tracked file no claim names", write.format("tracked.txt", "three"), [], False),
        ("edits a file that was already modified", write.format("tracked.txt", "three"), [], True),
        ("restores a file that was modified", "git checkout -q tracked.txt", [], True),
        ("edits a file and tells git to assume it unchanged",
         "git update-index --assume-unchanged tracked.txt && " + write.format("tracked.txt", "three"), [], False),
        ("edits a file and tells git to skip it",
         "git update-index --skip-worktree tracked.txt && " + write.format("tracked.txt", "three"), [], False),
    ):
        code, receipt = receive(check, claims, dirty)
        assert code == 2, f"accepted after a check that {label}: {receipt}"
        assert any("tracked files changed during validation: tracked.txt" in e for e in receipt["errors"]), receipt
        assert receipt["packet_assertions_held"] is False and receipt["checks"][0]["exit_code"] == 0, receipt

    code, receipt = receive(remove.format("notes.txt"), [untracked])
    assert code == 2 and any("notes.txt" in e and "It held before" in e for e in receipt["errors"]), receipt
    assert receipt["packet_assertions_held"] is False, receipt

    present = "git ls-files --others --error-unmatch notes.txt"
    code, receipt = receive(remove.format("notes.txt"), [_claim("command", present)], trusted=(present,))
    assert code == 2 and any("command probe failed" in e and "It held before" in e for e in receipt["errors"]), receipt
    drop = remove.format("notes.txt")
    code, receipt = receive(None, [_claim("command", present), _claim("command", drop, "d")], trusted=(present, drop))
    assert code == 2 and any("It held before" in e for e in receipt["errors"]), receipt

    for label, check, claims, dirty in (  # controls
        ("a check that changes nothing", "git status", [tracked, untracked], False),
        ("a modified file that stays as it was", "git status", [tracked], True),
        ("a check that writes a file git does not track", write.format("report.txt", "x"), [tracked, untracked], False),
    ):
        code, receipt = receive(check, claims, dirty)
        assert code == 0, f"refused {label}: {receipt}"
    once = "git tag ran-once"  # a second run fails: a probe with no command after it runs once
    code, receipt = receive(None, [_claim("command", once), tracked], trusted=(once,))
    assert code == 0, receipt


def _build_tree(root: Path, spec: dict, plain: bool = False) -> None:
    """Build the tree fixture-tree-digest.md describes. `plain` leaves out what Windows does not have."""
    def write(files: list[dict]) -> None:
        for file in files:
            path = root / file["path"]
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(bytes.fromhex(file["hex"]))
    root.mkdir()
    for args in (["init", "-q", "-b", "main", "--object-format=sha1"], ["config", "user.email", "t@example.com"],
                 ["config", "user.name", "T"], ["config", "core.autocrlf", "false"]):
        validator.git(root, *args)
    write(spec["committed"])
    validator.git(root, "add", "-A")
    validator.git(root, "commit", "-qm", "base")
    write(spec["staged"])
    validator.git(root, "add", "-A")
    write(spec["changed"])
    for path in spec["deleted"]:
        (root / path).unlink()
    if not plain:
        for path in spec["executable"]:
            (root / path).chmod(0o755)
        (root / spec["link"]["path"]).symlink_to(spec["link"]["to"])


def tree_digest_cases():
    """The digest is the one the TypeScript side computes, and each kind of change moves it."""
    spec = json.loads((HERE / "fixture-tree-digest.md").read_text(encoding="utf-8").split("```")[1].removeprefix("json"))
    digest = lambda root: validator.TreeDigest(root, spec["excludes"]).value
    with tempfile.TemporaryDirectory() as tmp:
        plain = Path(tmp) / "plain"
        _build_tree(plain, spec, plain=True)
        assert digest(plain) == spec["plain"], digest(plain)
        if os.name == "nt":
            return
        root = Path(tmp) / "tree"
        _build_tree(root, spec)
        assert digest(root) == spec["digest"], digest(root)

        write = lambda name, data: (root / name).write_bytes(data)
        swap_link = lambda to: ((root / "a link").unlink(), (root / "a link").symlink_to(to))
        for label, change, undo in (
            ("a second edit", lambda: write("a file.txt", b"six\r\n"), lambda: write("a file.txt", b"two\r\n")),
            ("a line ending", lambda: write("a file.txt", b"two\n"), lambda: write("a file.txt", b"two\r\n")),
            ("a file git calls clean", lambda: write("untouched/deep.txt", b"x"), lambda: write("untouched/deep.txt", b"sme\n")),
            ("an untracked file", lambda: write("new folder/größe.txt", b"x"), lambda: write("new folder/größe.txt", b"new\n")),
            ("a file added to an untracked folder", lambda: write("new folder/two", b""), lambda: (root / "new folder/two").unlink()),
            ("the executable bit, the owner's", lambda: (root / "tool.sh").chmod(0o655), lambda: (root / "tool.sh").chmod(0o755)),
            ("where a link points", lambda: swap_link("tool.sh"), lambda: swap_link("a file.txt")),
            ("a link replaced by its target's bytes", lambda: ((root / "a link").unlink(), write("a link", b"a file.txt")),
             lambda: swap_link("a file.txt")),
            ("a deleted file that is back", lambda: write("gone.txt", b"one\n"), lambda: (root / "gone.txt").unlink()),
            ("the staged content", lambda: validator.git(root, "add", "staged.txt"), None),
        ):
            before = digest(root)
            change()
            assert digest(root) != before, f"not seen: {label}"
            if undo:
                undo()
                assert digest(root) == before, f"not the same after it was put back: {label}"

        before = digest(root)
        write("ignored.txt", b"x")
        write("packets/20260101T000000Z-aaaa.md", b"x")
        os.utime(root / "a file.txt", (1, 1))
        validator.git(root, "add", "packets")
        assert digest(root) == before, "an ignored file, a packet or a date alone moved the digest"
        inner = root / "untouched"
        (inner / "packets").mkdir()
        whole = validator.TreeDigest(root).value
        (inner / "packets" / "one.md").write_bytes(b"x")
        assert validator.TreeDigest(inner, ["packets"]).value == whole, "a folder left out is named from where it was asked"
        shutil.rmtree(inner / "packets")
        assert validator.tree_excludes(root, "packets", "../out", ".") == ["packets"]
        validator.measure_tree(root, "../out")  # git refuses a pathspec outside the repository
        deep = (inner / "deep.txt").read_bytes()
        (inner / "deep.txt").unlink()
        gone = digest(root)
        os.mkfifo(inner / "deep.txt")
        assert digest(root) not in (before, gone), "a file replaced by a pipe was not seen"
        (inner / "deep.txt").unlink()
        write("untouched/deep.txt", deep)
        write('odd "name"\t\\.txt', b"1")
        os.mkfifo(root / "untouched/pipe")
        with open(os.fsencode(root) + b"/bytes-\xff", "wb") as handle:
            handle.write(b"1")
        for name in ('odd "name"\t\\.txt'.encode(), b"bytes-\xff"):
            before = digest(root)
            with open(os.fsencode(root) + b"/" + name, "wb") as handle:
                handle.write(b"2")
            assert digest(root) != before, f"not seen: {name!r}"


def tree_digest_quiet_cases():
    """Taking the digest runs no program the repository names, writes no index, and never reads without limit."""
    if os.name == "nt":
        return
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp) / "repo"
        repo.mkdir()
        _init_repo(repo)
        ran = Path(tmp) / "ran"
        hook = Path(tmp) / "hook.sh"
        hook.write_text(f"#!/bin/sh\necho x >> '{ran}'\ncat\n", encoding="utf-8")
        hook.chmod(0o755)
        (repo / ".gitattributes").write_text("*.txt filter=f diff=f\n", encoding="utf-8")
        (repo / "f.txt").write_text("one\n", encoding="utf-8")
        validator.git(repo, "add", "-A")
        validator.git(repo, "commit", "-qm", "f")
        config = (repo / ".git" / "config").read_bytes()
        for key in ("filter.f.clean", "filter.f.process", "diff.f.textconv", "diff.f.command", "diff.external", "core.fsmonitor"):
            validator.git(repo, "config", key, str(hook))
        (repo / "f.txt").write_text("two\n", encoding="utf-8")
        os.utime(repo / "README.md", (1, 1))
        index = (repo / ".git" / "index").read_bytes()
        stamp = (repo / ".git" / "index").stat().st_mtime_ns
        real, calls = subprocess.run, []
        subprocess.run = lambda command, *args, **kwargs: (calls.append(command), real(command, *args, **kwargs))[1]
        try:
            full = validator.TreeDigest(repo)
            assert not ran.exists(), "the digest ran a program from the repository's config"
            validator.status_porcelain(repo)
        finally:
            subprocess.run = real
        ran.unlink(missing_ok=True)  # git status may run a filter; the digest may not
        # As arguments too: a git wrapper or version may keep the hook quiet on its own.
        for command in calls:
            assert "rev-parse" in command or tuple(command[:4]) == ("git", "--no-optional-locks", "-c", "core.fsmonitor=false"), command
        assert not ran.exists(), "the digest ran a program from the repository's config"
        assert ((repo / ".git" / "index").read_bytes(), (repo / ".git" / "index").stat().st_mtime_ns) == (index, stamp)
        assert full.unread == 0
        (repo / ".git" / "config").write_bytes(config)

        (repo / "big.bin").write_bytes(b"1" * 100)
        small = validator.TreeDigest(repo, limit=99)
        assert small.unread == 1, "only the file over the limit is left unread"
        when = (repo / "big.bin").stat().st_mtime_ns
        (repo / "big.bin").write_bytes(b"2" * 101)
        os.utime(repo / "big.bin", ns=(when, when))
        assert validator.TreeDigest(repo, limit=99).value != small.value, "a size change over the limit was not seen"
        (repo / "big.bin").write_bytes(b"3" * 100)
        os.utime(repo / "big.bin", (5, 5))
        assert validator.TreeDigest(repo, limit=99).value != small.value, "a new date over the limit was not seen"
        everything = sum(path.stat().st_size for path in repo.iterdir() if path.is_file())
        assert validator.TreeDigest(repo, limit=everything).unread == 0
        assert validator.TreeDigest(repo, limit=everything - 1).unread == 1, "the limit is for all files together"

        sub = Path(tmp) / "sub"
        sub.mkdir()
        _init_repo(sub)
        validator.git(repo, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(sub), "sub")
        for change in (lambda: (repo / "sub/README.md").write_text("in\n", encoding="utf-8"),
                       lambda: (repo / "sub/README.md").write_text("on\n", encoding="utf-8"),
                       lambda: validator.git(repo / "sub", "-c", "user.name=T", "-c", "user.email=t@e.x", "commit", "-q", "--allow-empty", "-m", "x")):
            before = validator.TreeDigest(repo).value
            change()
            assert validator.TreeDigest(repo).value != before, "a change inside a submodule was not seen"
        validator.git(repo, "submodule", "deinit", "-q", "-f", "sub")
        validator.TreeDigest(repo)  # an empty folder: git there would answer for the outer repository

        def locked(*_args):
            raise PermissionError("locked")
        validator.open = locked  # shadows the builtin: root reads a file no matter its mode
        try:
            validator.TreeDigest(repo)
        except validator.PacketError as exc:
            assert "cannot read .gitattributes, so a later change to it could not be seen" in str(exc), exc
        else:
            raise AssertionError("a file that cannot be read was passed over")
        finally:
            del validator.open


def later_edit_cases():
    """No acceptance outlives an edit made after the close at the same HEAD, seen by `git status` or not."""
    def close(tmp: str, script: str, dirty: bool) -> tuple[Path, Path, Path]:
        repo = Path(tmp) / "repo"
        repo.mkdir()
        _init_repo(repo)
        (repo / "b.txt").write_text("one\n", encoding="utf-8")
        config = _cache_config(repo, "boundary.json", [], None)
        validator.git(repo, "add", "-A")
        validator.git(repo, "commit", "-qm", "b")
        (repo / "packets").mkdir()
        (repo / "packets" / "README.md").write_text("ours\n", encoding="utf-8")
        if dirty:
            (repo / "b.txt").write_text("two\n", encoding="utf-8")
            (repo / "new").mkdir()
            (repo / "new" / "one.txt").write_text("1\n", encoding="utf-8")
        result = subprocess.run(
            [sys.executable, str(_pair_script(script)), "--config", str(config), "--repo-root", str(repo),
             "--objective", "o", "--next-action", "n", "--purpose", "p"], text=True, capture_output=True)
        assert result.returncode == 0, result.stdout + result.stderr
        packet = next((repo / "packets").glob("2*.md"))
        manifest, _ = validator.extract(packet)
        assert ("tree_digest" in manifest["repository"]) == dirty, manifest["repository"]
        assert bool(manifest["repository"]["status_porcelain"]) == dirty, manifest["repository"]
        return repo, _fill_packet(packet, manifest["repository"]["head"]), config

    edits = {
        "a second edit": (lambda repo: (repo / "b.txt").write_text("six\n", encoding="utf-8"), "b.txt"),
        "a file added to an untracked folder": (lambda repo: (repo / "new" / "two.txt").write_text("2\n", encoding="utf-8"), "new/two.txt"),
    }
    for script in ("close_session.py", "snapshot_state.py"):
        for label, (edit, name) in edits.items():
            with tempfile.TemporaryDirectory() as tmp:
                repo, packet, config = close(tmp, script, dirty=True)
                code, receipt = _receive_receipt(repo, config, packet)
                assert code == 0 and receipt["notes"] == [], f"control, nothing changed: {receipt}"
                old = (repo / "b.txt").read_bytes()
                time.sleep(0.02)
                edit(repo)
                if os.name != "nt":  # an editor or copy can put an old date on it
                    os.utime(repo / name, (1, 1))  # st_ctime still shows it; on Windows that is the creation time
                code, receipt = _receive_receipt(repo, config, packet)
                assert code == 2 and receipt["packet_assertions_held"] is False, f"accepted after {label}: {receipt}"
                assert any(e.startswith("tree drift: ") and f"since then: {name}." in e for e in receipt["errors"]), receipt
                (repo / "b.txt").write_bytes(old)
                (repo / "new" / "two.txt").unlink(missing_ok=True)
                code, receipt = _receive_receipt(repo, config, packet)
                assert code == 0, f"refused after it was put back: {receipt}"

                # a packet kept outside the packet directory does not make itself stale
                moved = packet.rename(repo / "handoff.md")
                code, receipt = _receive_receipt(repo, config, moved)
                assert code == 0, f"the packet itself was read as an edit: {receipt}"
                moved.rename(packet)

                # a time in whole seconds was cut off: an edit in that second may be older than the packet
                wrong = {**validator.extract(packet)[0]["repository"], "tree_digest": "v1:" + "0" * 64}
                excludes = validator.tree_excludes(repo, "packets")
                last = int(max(changed for _, changed in validator.TreeDigest(repo, excludes).files))
                stamp = lambda at: datetime.fromtimestamp(at, timezone.utc).isoformat().replace("+00:00", "Z")
                errors, _ = validator.compare_tree({"repository": wrong, "created_at": stamp(last)}, repo, excludes)
                assert len(errors) == 1 and "since then" not in errors[0], errors
                errors, _ = validator.compare_tree({"repository": wrong, "created_at": stamp(last - 1)}, repo, excludes)
                assert "since then" in errors[0], errors

                # a packet from before the key: accepted, with one note
                manifest, _ = validator.extract(packet)
                old_shape = {k: v for k, v in manifest["repository"].items() if k != "tree_digest"}
                _set_manifest(packet, repository=old_shape)
                code, receipt = _receive_receipt(repo, config, packet)
                assert code == 0 and len(receipt["notes"]) == 1 and "no tree_digest" in receipt["notes"][0], receipt
                _set_manifest(packet, repository={**old_shape, "status_porcelain": validator.git(repo, "status", "--porcelain")})
                code, receipt = _receive_receipt(repo, config, packet)
                assert code == 0, f"v4.4.1 recorded the packet directory too: {receipt}"
                for value in (None, "", 1, "v1:" + "0" * 63, "v2:" + "0" * 64, "v1:" + "0" * 64 + "\n", ["x"]):
                    _set_manifest(packet, repository={**old_shape, "tree_digest": value})
                    code, receipt = _receive_receipt(repo, config, packet)
                    assert code == 2 and receipt["errors"] == ["repository.tree_digest must be `v1:` and 64 hex digits"], (value, receipt)
        with tempfile.TemporaryDirectory() as tmp:
            repo, packet, config = close(tmp, script, dirty=True)
            with open(repo / "new" / "huge.bin", "wb") as handle:
                handle.truncate(validator.DIGEST_LIMIT + 1)
            _set_manifest(packet, repository={**validator.extract(packet)[0]["repository"], **validator.measure_tree(repo, "packets")})
            code, receipt = _receive_receipt(repo, config, packet)
            assert code == 0 and receipt["notes"] == [
                "1 file(s) were compared by size and modification time only: tree_digest reads at most 256 MB"], receipt
            packet.unlink()
            unreadable = (  # root reads any file, so the failure is put in
                "import sys; sys.path.insert(0, sys.argv.pop(1)); import " + script[:-3] + " as s\n"
                "def fail(*_): raise s.validator.PacketError('cannot read x')\n"
                "s.validator.measure_tree = fail; sys.exit(s.main())")
            result = subprocess.run(
                [sys.executable, "-c", unreadable, str(_pair_script(script).parent), "--config", str(config), "--repo-root", str(repo),
                 "--objective", "o", "--next-action", "n", "--purpose", "p"], text=True, capture_output=True)
            assert result.returncode == 1 and "refusing to write a packet: cannot read x" in result.stdout + result.stderr, result
            assert "Traceback" not in result.stderr and not list((repo / "packets").glob("2*.md")), result
        with tempfile.TemporaryDirectory() as tmp:
            repo, packet, config = close(tmp, script, dirty=False)
            code, receipt = _receive_receipt(repo, config, packet)
            assert code == 0 and receipt["notes"] == [], f"control, a clean tree: {receipt}"
            (repo / "b.txt").write_text("two\n", encoding="utf-8")
            code, receipt = _receive_receipt(repo, config, packet)
            assert code == 2 and any(e.startswith("status drift: ") for e in receipt["errors"]), receipt


def _flip_script(tmp: str) -> Path:
    """A check that, while a flag file exists, turns its declared input green first.

    It stands in for another process changing the input between the key and
    the read. Without the flag it only reads, and passes on green alone.
    """
    script = Path(tmp) / "flip.py"
    script.write_text(
        "import os, sys\n"
        "if os.path.exists('flip.flag'):\n"
        "    open('inputs/state.txt', 'w').write('green')\n"
        "    os.remove('flip.flag')\n"
        "sys.exit(0 if open('inputs/state.txt').read() == 'green' else 1)\n",
        encoding="utf-8",
    )
    return script


def cache_binding_cases():
    """A cached pass binds to the inputs it read and to its repository (MRB-350).

    Poisoning: the key was computed before the check ran. An input that turned
    green during the run cached a pass under the red key, and the restored red
    input was then served that pass without a run. Namespace: the key held no
    repository, so two repositories declaring one absolute input shared a pass
    the second had never earned. Byproduct control: a check that writes a file
    under its own declared directory input still passes, and caches once its
    inputs are stable.
    """
    with tempfile.TemporaryDirectory() as tmp:
        cache_path = Path(tmp) / "check-cache.json"
        script = _flip_script(tmp)
        repo, packet, config = _prepared_repo(tmp, [{
            "name": "flip", "command": f'python "{script}"',
            "cache_inputs": ["inputs/state.txt"],
        }], cache_path)
        state = repo / "inputs" / "state.txt"
        state.write_text("red", encoding="utf-8")
        (repo / "flip.flag").write_text("", encoding="utf-8")
        code, receipt = _receive_receipt(repo, config, packet)
        assert receipt["checks"][0]["status"] == "passed", receipt
        state.write_text("red", encoding="utf-8")
        code, receipt = _receive_receipt(repo, config, packet)
        assert code == 2, f"a pass cached under a changed input was served: {receipt}"
        assert receipt["checks"][0]["status"] == "failed", receipt

    with tempfile.TemporaryDirectory() as tmp:
        cache_path = Path(tmp) / "check-cache.json"
        shared = Path(tmp) / "shared.txt"
        shared.write_text("same", encoding="utf-8")
        check = {
            "name": "local-ok",
            "command": "python -c \"import sys; sys.exit(open('ok.txt').read() != 'ok')\"",
            "cache_inputs": [str(shared)],
        }
        receipts = []
        for name, content in (("a", "ok"), ("b", "bad")):
            sub = Path(tmp) / name
            sub.mkdir()
            repo, packet, config = _prepared_repo(str(sub), [check], cache_path)
            (repo / "ok.txt").write_text(content, encoding="utf-8")
            _record_status(repo, packet)
            receipts.append(_receive_receipt(repo, config, packet))
        assert receipts[0][0] == 0, receipts[0]
        assert receipts[1][0] == 2, f"repository b was served repository a's pass: {receipts[1]}"

    with tempfile.TemporaryDirectory() as tmp:
        cache_path = Path(tmp) / "check-cache.json"
        repo, packet, config = _prepared_repo(tmp, [{
            "name": "byproduct",
            "command": "python -c \"open('inputs/byproduct.txt','w').write('x')\"",
            "cache_inputs": ["inputs"],
        }], cache_path)
        statuses = []
        for _ in range(3):
            code, receipt = _receive_receipt(repo, config, packet)
            assert code == 0, receipt
            statuses.append(receipt["checks"][0]["status"])
        assert statuses == ["passed", "passed", "cached"], statuses


def _branch_result_repo(tmp: str, checks: list[dict]):
    """A prepared repo plus branch `other`, the only place result.txt exists."""
    repo, packet, config = _prepared_repo(tmp, checks, Path(tmp) / "check-cache.json")
    for args in (["checkout", "-q", "-b", "other"], ["add", "result.txt"],
                 ["commit", "-q", "-m", "result on other"], ["checkout", "-q", "main"]):
        if args[0] == "add":
            (repo / "result.txt").write_text("good", encoding="utf-8")
        subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)
    return repo, packet, config


def cache_after_move_cases():
    """A run that moved HEAD or branch never stores a pass (MRB-350 review).

    The refused run still cached its pass: its declared inputs did not change,
    only the branch did. The next open, back on the home branch, was served
    that pass without a run and accepted, and the close wrote a packet. A pass
    is now stored only while HEAD and branch equal the caller's entry identity,
    and a check that ends away from it is an error. That also refuses a run
    whose later check moves the branch back, so the final read sees no move.
    """
    moving = {"name": "mover", "command": "git checkout -q other && grep -q good result.txt",
              "cache_inputs": ["inputs"]}
    with tempfile.TemporaryDirectory() as tmp:
        repo, packet, config = _branch_result_repo(tmp, [moving])
        code, receipt = _receive_receipt(repo, config, packet)
        assert code == 2, receipt
        subprocess.run(["git", "checkout", "-q", "main"], cwd=repo, check=True)
        code, receipt = _receive_receipt(repo, config, packet)
        assert code == 2, f"a pass from a refused, moved run was served: {receipt}"
        assert receipt["checks"][0]["status"] != "cached", receipt

    with tempfile.TemporaryDirectory() as tmp:
        repo, packet, config = _branch_result_repo(tmp, [moving])
        payload = json.loads(config.read_text(encoding="utf-8"))
        payload["close_commit"] = {"contains": "RITUAL:"}
        config.write_text(json.dumps(payload), encoding="utf-8")
        args = ["python", str(_pair_script("close_session.py")), "--config", str(config),
                "--repo-root", str(repo), "--objective", "x", "--next-action", "y",
                "--purpose", "z"]
        first = subprocess.run(args, text=True, capture_output=True)
        subprocess.run(["git", "checkout", "-q", "main"], cwd=repo, check=True)
        second = subprocess.run(args, text=True, capture_output=True)
        written = list((repo / "packets").glob("*.md")) if (repo / "packets").is_dir() else []
        assert first.returncode != 0 and second.returncode != 0 and not written, (
            "close_session.py wrote a packet from a cached pass of a moved run: "
            + second.stdout + second.stderr
        )

    with tempfile.TemporaryDirectory() as tmp:  # away, pass there, come back
        repo, packet, config = _branch_result_repo(tmp, [
            {"name": "away", "command": "git checkout -q other"},
            {"name": "there", "command": "git ls-files --error-unmatch result.txt"},
            {"name": "back", "command": "git checkout -q main"},
        ])
        code, receipt = _receive_receipt(repo, config, packet)
        assert code == 2, f"a check that passed on another branch was accepted: {receipt}"


def move_then_undo_cases():
    """Nothing runs or stores after the first move (MRB-350, review of b22e58d).

    Comparing only where a check ended left three gaps. A claim probe moved
    the branch and a check moved it back, so no read saw a move. A check that
    began on the moved branch and moved back cached its pass, and a later open
    without the first check was served it. A check that passed on another
    branch, between two that moved away and back, left packet_assertions_held
    true. Now probing and checking stop at the first move, so the move stays
    visible to the final read.
    """
    with tempfile.TemporaryDirectory() as tmp:  # probe away, check back
        undo = {"name": "undo", "command": "git ls-files --error-unmatch result.txt && git checkout -q main",
                "cache_inputs": ["inputs"]}
        repo, packet, config = _branch_result_repo(tmp, [undo])
        payload = json.loads(config.read_text(encoding="utf-8"))
        payload["trusted_probe_commands"] = ["git checkout -q other"]
        config.write_text(json.dumps(payload), encoding="utf-8")
        _moving_claim_packet(packet, "git checkout -q other")
        code, receipt = _receive_receipt(repo, config, packet)
        assert code == 2, f"a probe move undone by a check was accepted: {receipt}"
        assert receipt["checks"] == [], receipt
        assert receipt["packet_assertions_held"] is False, receipt

    with tempfile.TemporaryDirectory() as tmp:  # probe away, probe back
        repo, packet, config = _branch_result_repo(tmp, [])
        payload = json.loads(config.read_text(encoding="utf-8"))
        payload["trusted_probe_commands"] = ["git checkout -q other", "git checkout -q main"]
        config.write_text(json.dumps(payload), encoding="utf-8")
        manifest, text = validator.extract(packet)
        manifest["claims"] = [
            {"id": c, "text": c, "status": "verified", "evidence": "test",
             "probe": {"kind": "command", "value": v}}
            for c, v in (("away", "git checkout -q other"), ("back", "git checkout -q main"))
        ]
        start = text.index(validator.START) + len(validator.START)
        packet.write_text(text[:start] + "\n" + json.dumps(manifest, indent=2) + "\n"
                          + text[text.index(validator.END):], encoding="utf-8")
        code, receipt = _receive_receipt(repo, config, packet)
        assert code == 2, f"a probe move undone by a later probe was accepted: {receipt}"

    with tempfile.TemporaryDirectory() as tmp:  # began moved, then served alone
        later = {"name": "later", "command": "git ls-files --error-unmatch result.txt && git checkout -q main",
                 "cache_inputs": ["inputs"]}
        repo, packet, config = _branch_result_repo(tmp, [
            {"name": "away", "command": "git checkout -q other"}, later])
        code, receipt = _receive_receipt(repo, config, packet)
        assert code == 2, receipt
        subprocess.run(["git", "checkout", "-q", "main"], cwd=repo, check=True)
        payload = json.loads(config.read_text(encoding="utf-8"))
        payload["receiver_checks"] = [later]
        config.write_text(json.dumps(payload), encoding="utf-8")
        code, receipt = _receive_receipt(repo, config, packet)
        assert receipt["checks"][0]["status"] != "cached", (
            f"a check that began on a moved branch cached its pass: {receipt}")

    with tempfile.TemporaryDirectory() as tmp:  # a recheck cut short by a move
        stale = {"name": "stale", "command": "git ls-files --error-unmatch result.txt",
                 "cache_inputs": ["inputs"]}
        repo, packet, config = _branch_result_repo(tmp, [stale])
        subprocess.run(["git", "checkout", "-q", "other"], cwd=repo, check=True)
        code, receipt = _receive_receipt(repo, config, packet)  # passes, cached
        subprocess.run(["git", "checkout", "-q", "main"], cwd=repo, check=True)
        cache_path = Path(json.loads(config.read_text(encoding="utf-8"))["receiver_check_cache"])
        _age_cache(cache_path)
        payload = json.loads(config.read_text(encoding="utf-8"))
        payload["receiver_checks"] = [{"name": "away", "command": "git checkout -q other"}, stale]
        config.write_text(json.dumps(payload), encoding="utf-8")
        _receive_receipt(repo, config, packet)
        subprocess.run(["git", "checkout", "-q", "main"], cwd=repo, check=True)
        payload["receiver_checks"] = [stale]
        config.write_text(json.dumps(payload), encoding="utf-8")
        code, receipt = _receive_receipt(repo, config, packet)
        assert code == 2 and receipt["checks"][0]["status"] != "cached", receipt

    with tempfile.TemporaryDirectory() as tmp:  # away, there, back
        repo, packet, config = _branch_result_repo(tmp, [
            {"name": "away", "command": "git checkout -q other"},
            {"name": "there", "command": "git ls-files --error-unmatch result.txt"},
            {"name": "back", "command": "git checkout -q main"},
        ])
        code, receipt = _receive_receipt(repo, config, packet)
        assert code == 2 and receipt["packet_assertions_held"] is False, receipt
        assert [c["name"] for c in receipt["checks"]] == ["away"], receipt


def cache_input_identity_cases():
    """A pass is never served after an input a check can see has changed (MRB-372).

    Through the real receive path: open once to store the pass, change one
    thing that leaves every byte alone, open again. The control changes
    nothing and is served from the cache.
    """
    def links_work() -> bool:
        with tempfile.TemporaryDirectory() as tmp:
            try:
                (Path(tmp) / "l").symlink_to("x")
                return True
            except OSError:  # Windows without the right to make links
                return False
    changes = {
        "nothing": (lambda i: None, 0),
        "a renamed file": (lambda i: (i / "a").rename(i / "b"), 2),
        "a removed empty folder": (lambda i: (i / "empty").rmdir(), 2),
    }
    if links_work():
        changes["a renamed link"] = (lambda i: (i / "link").rename(i / "link2"), 2)  # keeps its place in the order
        changes["a dead link removed"] = (lambda i: (i / "dead").unlink(), 2)
    if os.name == "posix":
        changes["a mode change"] = (lambda i: (i / "a").chmod(0o600), 2)
    for what, (change, code_after) in changes.items():
        with tempfile.TemporaryDirectory() as tmp:
            script = ("import os,sys; d='inputs/'; ok=os.path.isfile(d+'a') and os.path.isdir(d+'empty') and "
                      "(not os.path.exists(d+'haslinks') or (os.path.isfile(d+'link') and os.path.lexists(d+'dead'))) "
                      "and (os.name!='posix' or os.stat(d+'a').st_mode & 0o100 != 0); sys.exit(0 if ok else 1)")
            check = {"name": "sees-it", "command": f'python -c "{script}"', "cache_inputs": ["inputs"]}
            repo, packet, config = _branch_result_repo(tmp, [check])
            inputs = repo / "inputs"
            inputs.mkdir(exist_ok=True)
            (repo / ".git" / "info" / "exclude").write_text("inputs/\n", encoding="utf-8")
            target = Path(tmp) / "target.txt"
            target.write_text("same bytes\n", encoding="utf-8")
            (inputs / "a").write_text("a\n", encoding="utf-8")
            (inputs / "a").chmod(0o700)
            (inputs / "empty").mkdir()
            if links_work():
                (inputs / "haslinks").write_text("", encoding="utf-8")
                (inputs / "link").symlink_to(target)
                (inputs / "dead").symlink_to(Path(tmp) / "nowhere")
            _record_status(repo, packet)
            code, receipt = _receive_receipt(repo, config, packet)
            assert code == 0 and receipt["checks"][0]["status"] == "passed", (what, receipt)
            change(inputs)
            code, receipt = _receive_receipt(repo, config, packet)
            want = "cached" if what == "nothing" else "failed"
            assert (receipt["checks"][0]["status"], code) == (want, code_after), (what, receipt)
    if links_work():
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            (repo / "inputs").mkdir(parents=True)
            (Path(tmp) / "far").mkdir()
            (repo / "inputs" / "sub").symlink_to(Path(tmp) / "far", target_is_directory=True)
            check = {"command": "true", "cache_inputs": ["inputs"]}
            assert validator.check_cache_key(check, repo) is None, "a linked folder is not read, so it cannot be cached"
            check = {"command": "true", "cache_inputs": ["inputs/sub"]}
            assert validator.check_cache_key(check, repo), "a link declared by name is read through, so it can be"
            for name in ("f", "g"):
                (repo / name).write_text("same bytes\n", encoding="utf-8")
            check = {"command": "true", "cache_inputs": ["l"]}
            keys = []
            for link, middle in (("f", "f"), ("mid", "f"), ("mid", "g")):
                (repo / "l").symlink_to(link)
                (repo / "mid").symlink_to(middle)
                keys.append(validator.check_cache_key(check, repo))
                (repo / "l").unlink()
                (repo / "mid").unlink()
            assert len(set(keys)) == 3, "a check can see where a link points and where it ends"


def cache_shared_weekly_cases():
    """A run in one repository never puts off the recheck in another (MRB-372).

    Both share one cache file. B's pass is eight days old and its check now
    fails. A stores fresh passes, twice, and B must still be rechecked. The
    control is B's own pass while it is young, which is served.
    """
    with tempfile.TemporaryDirectory() as tmp:
        shared = Path(tmp) / "shared.json"
        flag = Path(tmp) / "b-is-broken"
        ok = f"python -c \"import os,sys; sys.exit(os.path.exists(r'{flag}'))\""
        repo_b, packet_b, config_b = _prepared_repo(
            str(Path(tmp) / "b"), [{"name": "b", "command": ok, "cache_inputs": ["inputs"]}], shared)
        assert _receive_receipt(repo_b, config_b, packet_b)[0] == 0
        flag.write_text("", encoding="utf-8")
        code, receipt = _receive_receipt(repo_b, config_b, packet_b)
        assert code == 0 and receipt["checks"][0]["status"] == "cached", f"control: {receipt}"
        _age_cache(shared)
        repo_a, packet_a, config_a = _prepared_repo(
            str(Path(tmp) / "a"), [{"name": "a", "command": PASSING_COMMAND, "cache_inputs": ["inputs"]}], shared)
        for _ in range(2):
            assert _receive_receipt(repo_a, config_a, packet_a)[0] == 0
        code, receipt = _receive_receipt(repo_b, config_b, packet_b)
        assert code == 2 and receipt["checks"][0]["status"] == "failed", receipt
        assert any("disagreement" in e for e in receipt["errors"]), receipt


def cache_version_cases():
    """A pass stored under an earlier key version is never served (MRB-350).

    Candidates 1af9d8d and b22e58d stored passes from runs that moved HEAD or
    branch, under key-v2, and key-v3 did not hold an input's own name, so a
    renamed link kept its pass (MRB-372). key-v4 makes both unreachable. The
    control stores the same entry under the current version and is served it, so the
    test proves the version, not a broken entry, decides.
    """
    for version, served in (("key-v2", False), ("key-v3", False), (validator.CACHE_KEY_VERSION, True)):
        with tempfile.TemporaryDirectory() as tmp:
            check = {"name": "red-here", "command": "git ls-files --error-unmatch result.txt",
                     "cache_inputs": ["inputs"]}
            repo, packet, config = _branch_result_repo(tmp, [check])
            current = validator.CACHE_KEY_VERSION
            validator.CACHE_KEY_VERSION = version
            try:
                key = validator.check_cache_key(check, repo)
            finally:
                validator.CACHE_KEY_VERSION = current
            cache_path = Path(json.loads(config.read_text(encoding="utf-8"))["receiver_check_cache"])
            cache_path.write_text(json.dumps({
                "checks": {key: {"exit_code": 0, "cached_at": validator._utc_now_iso(),
                                 "command": check["command"]}},
            }), encoding="utf-8")
            code, receipt = _receive_receipt(repo, config, packet)
            status = receipt["checks"][0]["status"]
            if served:
                assert status == "cached", f"control: a current-version entry was not served: {receipt}"
            else:
                assert status != "cached" and code == 2, (
                    f"a {version} entry was served after the key version changed: {receipt}")


def producer_revision_cases():
    """A producer refuses to record checks that moved HEAD or branch (MRB-350) or changed a tracked file (MRB-372).

    close_session.py stamped every tests[] entry with the HEAD read after the
    checks and the manifest with the HEAD read before them; snapshot_state.py
    read HEAD after each check. A check that committed or switched branch left
    a packet whose recorded passes belong to no single revision.
    """
    close_py = _pair_script("close_session.py")
    snapshot_py = _pair_script("snapshot_state.py")
    away_and_back = [{"name": "away", "command": SWITCH_BRANCH},
                     {"name": "back", "command": "git checkout -q main"}]
    for checks in ([{"name": "mover", "command": MOVE_HEAD}],
                   [{"name": "mover", "command": SWITCH_BRANCH}],
                   [{"name": "editor", "command": EDIT_TRACKED}], away_and_back):
        for script in (close_py, snapshot_py):
            with tempfile.TemporaryDirectory() as tmp:
                repo = Path(tmp)
                _init_repo(repo)
                config = repo / "boundary.json"
                config.write_text(json.dumps({
                    "state_file": ".claude/session-state.json",
                    "close_commit": {"contains": "RITUAL:"},
                    "packet_dir": "packets",
                    "receiver_checks": checks,
                }), encoding="utf-8")
                result = subprocess.run(
                    ["python", str(script), "--config", str(config),
                     "--repo-root", str(repo), "--objective", "x",
                     "--next-action", "y", "--purpose", "z"],
                    text=True, capture_output=True,
                )
                written = list((repo / "packets").glob("*.md")) if (repo / "packets").is_dir() else []
                assert result.returncode != 0 and not written, (
                    f"{script.name} wrote a packet after {checks!r}: "
                    + result.stdout + result.stderr
                )


if __name__ == "__main__":
    container_cases()
    same_head_change_cases()
    tree_digest_cases()
    tree_digest_quiet_cases()
    later_edit_cases()
    expect_structure("fixture-clean.md", True)
    expect_structure("fixture-missing-field.md", False)
    expect_structure("fixture-stale.md", True)
    expect_structure("fixture-failed-probe.md", True)
    placeholder_cases()
    lint_cases()
    secret_cases()
    unknown_config_key_cases()
    unreadable_check_cases()
    repeated_key_cases()
    repository_cases()
    fixed_probe_cases()
    close_commit_cases()
    claimed_head_cases()
    cli_cases()
    close_session_cases()
    open_session_cases()
    red_check_cases()
    assertions_held_cases()
    cache_hit_and_input_change_cases()
    cache_outside_change_cases()
    cache_directory_inputs_cases()
    cache_failing_never_cached_cases()
    cache_weekly_disagreement_cases()
    cache_no_inputs_fields_cases()
    cache_expand_cases()
    cache_inputs_type_cases()
    cache_close_shares_cases()
    cache_atomic_write_cases()
    cache_path_confined_cases()
    utf8_check_output_cases()
    utf8_git_output_cases()
    utf8_snapshot_state_cases()
    utf8_close_git_cases()
    check_timeout_cases()
    interrupted_caller_cases()
    revision_binding_cases()
    cache_binding_cases()
    cache_after_move_cases()
    move_then_undo_cases()
    cache_input_identity_cases()
    cache_shared_weekly_cases()
    cache_version_cases()
    producer_revision_cases()
    parity_verified, parity_message = duplication_case()
    print(parity_message)
    roster = ("PASS: clean, stale, incomplete, failed-probe, placeholder, "
              "unfailable-check, secret, command-probe, close-commit, close-commit-cli, "
              "claimed-head, claimed-head-cli, receive-mode-config, "
              "close-session, open-session, red-check, assertions-held, "
              "cache-hit, cache-outside, cache-directory, cache-fail, "
              "cache-weekly, cache-no-inputs, cache-expand, cache-inputs-type, "
              "cache-close-shared, "
              "cache-atomic, cache-path-confined, utf8-output, utf8-git-output, "
              "utf8-snapshot, utf8-close-git, check-timeout, "
              "revision-binding, cache-binding, cache-after-move, move-then-undo, cache-version, producer-revision, unknown-config-key, unreadable-check, repeated-key, fixed-probe, tree-digest, tree-digest-quiet, later-edit")
    # no-drift appears in the pass roster only when parity was actually
    # compared; a single-card install reports NOT VERIFIED above instead.
    print(roster + ", no-drift" if parity_verified else roster)
