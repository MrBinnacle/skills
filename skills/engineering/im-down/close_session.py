#!/usr/bin/env python3
"""One public close action: write state, commit, then snapshot the packet.

Order is fixed in this process. Callers cannot reorder the stages. The state
commit moves HEAD; the packet then records that HEAD. Reversed, the packet
would record a pre-commit HEAD and the next open would reject it as stale.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _load_validator():
    spec = importlib.util.spec_from_file_location(
        "validate_packet", HERE / "validate_packet.py",
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# The close runs receiver checks through the validator's own runner, so the
# close and the open share one cache under one key rule (issue #371).
validator = _load_validator()


git = validator.git


class CloseError(Exception):
    """Closeable failure with a JSON-serialisable payload."""

    def __init__(self, payload: dict):
        self.payload = payload
        super().__init__(payload.get("error", "close failed"))


def run_checks(root: Path, config: dict) -> list[dict]:
    """Run every receiver check through the shared cache; refuse when any is red.

    The checks run through the validator's runner, so a passing check is
    cached under the same key the open computes, and an open on the unchanged
    tree serves it as `cached` instead of running it again. The weekly
    recheck applies here too: a cached pass the fresh run contradicts is red.

    The receiver will re-run these and reject the packet on a red one. That
    is known here, one session earlier, while the cause is still in context,
    so no packet is written (skills#238). The close commit already made stays:
    it is durable state and is correct as written. Fix the cause and close
    again; the next close records a new HEAD.
    """
    checks = [
        dict(check, name=check.get("name", check["command"]))
        for check in config.get("receiver_checks", [])
    ]
    observed_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    entry_identity = validator.repo_identity(root)
    try:
        results, cache_errors = validator.rerun_checks(
            dict(config, receiver_checks=checks), root, entry_identity,
        )
    except validator.PacketError as exc:
        raise CloseError({"error": f"refusing to write a packet: {exc}"}) from exc
    drift = validator.identity_drift(entry_identity, validator.repo_identity(root))
    if drift:
        raise CloseError({"error": f"refusing to write a packet: {drift[0]}"})
    head = entry_identity[0]
    entries: list[dict] = []
    red: list[dict] = []
    for result in results:
        entry = {
            "command": result["command"],
            "exit_code": result["exit_code"],
            "status": result["status"],
            "observed_at": observed_at,
            "head": head,
        }
        if result["status"] == "cached":
            # The verdict is the cached run's, so it was observed when that
            # run happened. The key ties it to inputs unchanged since then.
            entry["observed_at"] = result["cached_at"]
            entry["cache_key"] = result["cache_key"]
            entry["cached_at"] = result["cached_at"]
        entries.append(entry)
        if result["exit_code"] != 0:
            red.append({
                "name": result["name"],
                "command": result["command"],
                "exit_code": result["exit_code"],
                "output": (result.get("stdout", "") + result.get("stderr", ""))[-2000:],
            })
    if red or cache_errors:
        payload = {
            "error": "refusing to write a packet: a receiver check is red",
            "failed_receiver_checks": red,
        }
        if cache_errors:
            payload["cache_errors"] = cache_errors
        raise CloseError(payload)
    return entries


def write_state(root: Path, config: dict, objective: str, next_action: str,
                purpose: str) -> tuple[Path, str]:
    """Write durable state and commit it. Returns (state_path, post_commit_head)."""
    state_path_str = config.get("state_file")
    if not state_path_str:
        raise CloseError({"error": "config lacks state_file key"})

    if validator.below(str(root), state_path_str) is None:
        raise CloseError({"error": "config state_file is outside the repository, so it cannot be committed. Name a file inside it."})
    state_path = validator.place(root, config, "state_file")
    if state_path.exists() and not state_path.is_file():
        raise CloseError({"error": "config state_file is not a regular file. Move it or name another file."})
    if validator.local_settings(root, r"^gpg\.(.*\.)?(program|defaultkeycommand)$") and (
        git(root, "config", "--type=bool", "--default=false", "--get", "commit.gpgsign") == "true"
    ):
        raise CloseError({"error": "this repository's own git settings name a program that signs commits, and the close "
                                   "does not start it. Move the gpg setting to your own settings (git config --global), "
                                   "or remove it here."})

    head_before = git(root, "rev-parse", "HEAD")
    now = datetime.now(timezone.utc)
    state = {
        "session_boundary_state_version": "1",
        "created_at": now.isoformat().replace("+00:00", "Z"),
        # No absolute path: this file is committed, and the path names the person's own folders.
        "repository": {
            "branch": git(root, "branch", "--show-current"),
            "head": head_before,
        },
        "objective": objective,
        "next_action": {"task": next_action, "purpose": purpose},
    }

    body = json.dumps(state, indent=2) + "\n"
    if validator.holds_secret(body):
        raise CloseError({"error": "the objective, next action or purpose looks like it holds a key or token. "
                                   "It would be committed, so leave it out."})
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(body, encoding="utf-8")
    if not state_path.is_file():
        raise CloseError({"error": "state file missing after write"})

    git(root, "add", "--", str(state_path))
    close_commit = config.get("close_commit", {})
    marker = close_commit.get("contains", "SESSION-STATE:")
    commit_msg = f"chore(state): session close\n\n{marker} {now.isoformat()}"
    # The state file alone: no hook runs here, so a file the person staged waits for a commit of theirs.
    git(root, "commit", "-m", commit_msg, "--", str(state_path))

    head_after = git(root, "rev-parse", "HEAD")
    if head_after == head_before:
        raise CloseError({"error": "close commit did not move HEAD"})
    return state_path, head_after


def snapshot_packet(root: Path, config: dict, objective: str, next_action: str,
                    purpose: str, head: str) -> Path:
    """Write the packet scaffold at the post-commit HEAD already captured."""
    current_head = git(root, "rev-parse", "HEAD")
    if current_head != head:
        raise CloseError({
            "error": "HEAD moved between close commit and snapshot",
            "expected": head,
            "current": current_head,
        })
    tests = run_checks(root, config)
    try:
        measured = validator.measure_tree(root, config["packet_dir"])
    except validator.PacketError as exc:
        raise CloseError({"error": f"refusing to write a packet: {exc}"}) from exc
    packet_dir = validator.place(root, config, "packet_dir")
    packet_dir.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    packet_id = str(uuid.uuid4())
    manifest = {
        "packet_version": "1",
        "packet_id": packet_id,
        "created_at": now.isoformat().replace("+00:00", "Z"),
        "repository": {
            "root": str(root),
            "branch": git(root, "branch", "--show-current"),
            "head": head,
            **measured,
        },
        "tests": tests,
        "skills_dispatched": {"source": "model-reported", "items": []},
        "objective": objective,
        "next_action": {"task": next_action, "purpose": purpose},
        "scope": {"include": [], "exclude": []},
        "blockers": [],
        "wake_conditions": config.get("wake_conditions", []),
        "failed_approaches": [],
        "claims": [],
        "references": [],
    }
    body = "\n".join([
        "<!-- SESSION-PACKET-V1",
        json.dumps(manifest, indent=2),
        "SESSION-PACKET-V1 -->",
        "", "## Narrative", "", "__REQUIRED__", "",
        "## Decisions", "", "__REQUIRED__", "",
        "## What We Tried", "", "__REQUIRED__", "",
        "## Resume Bootstrap", "", "__REQUIRED__", "",
    ])
    name = f"{now.strftime('%Y%m%dT%H%M%SZ')}-{packet_id[:8]}.md"
    path = packet_dir / name
    path.write_text(body, encoding="utf-8")
    return path


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Close a session: write state, commit, snapshot packet.",
    )
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    parser.add_argument("--approve-commands", metavar="CODE", help="record that the person approved the config's commands")
    parser.add_argument("--objective", required=True)
    parser.add_argument("--next-action", required=True)
    parser.add_argument("--purpose", required=True)
    parser.add_argument(
        "--validate", action="store_true",
        help="Run produce-mode validation on the scaffold (markers still present).",
    )
    args = parser.parse_args()

    root = args.repo_root.resolve()
    try:
        try:
            config = validator.load_config(args.config, root, args.approve_commands)
        except (OSError, json.JSONDecodeError) as exc:
            raise CloseError({"error": f"config unreadable: {exc}"}) from exc
        if not config.get("packet_dir"):
            raise CloseError({"error": "config lacks packet_dir key"})
        validator.place(root, config, "packet_dir")  # refuse a bad folder before the commit

        # Stage 1–2: doctrine write + close commit (moves HEAD).
        state_path, head = write_state(
            root, config, args.objective, args.next_action, args.purpose,
        )
        # Stage 3: packet records the post-commit HEAD captured above.
        packet_path = snapshot_packet(
            root, config, args.objective, args.next_action, args.purpose, head,
        )

        result = {
            "state_path": str(state_path),
            "packet_path": str(packet_path),
            "head": head,
            "committed": True,
        }

        if args.validate:
            # Scaffold still carries __REQUIRED__ markers; produce mode will
            # reject them. --validate is for callers that filled the packet.
            proc = subprocess.run(
                [
                    sys.executable, str(HERE / "validate_packet.py"),
                    str(packet_path),
                    "--mode", "produce",
                    "--repo-root", str(root),
                    "--config", str(args.config.resolve()),
                ],
                text=True, capture_output=True,
            )
            result["validation_exit"] = proc.returncode
            try:
                result["validation"] = json.loads(proc.stdout)
            except json.JSONDecodeError:
                result["validation_stdout"] = proc.stdout
                result["validation_stderr"] = proc.stderr

        validator.show(result)
        return 0
    except CloseError as exc:
        validator.show(exc.payload)
        return 1
    except (OSError, validator.PacketError) as exc:
        validator.show({"error": str(exc), **getattr(exc, "payload", {})})
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
