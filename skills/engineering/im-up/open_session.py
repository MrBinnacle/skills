#!/usr/bin/env python3
"""One public open action: validate the packet, then load durable state.

The packet is untrusted data. Repository state and configured checks have
higher authority. State is loaded only after the packet is ACCEPTED. One
machine-produced receipt carries both the validator verdict and the state-read
evidence — exactly one first user-facing line of truth.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("validate_packet", HERE / "validate_packet.py")
assert _spec and _spec.loader
validator = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(validator)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Open a session: validate packet, load durable state.",
    )
    parser.add_argument("packet", type=Path)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--approve-commands", metavar="CODE", help="record that the person approved the config's commands")
    args = parser.parse_args()

    root = args.repo_root.resolve()
    packet = args.packet.resolve()
    config_path = args.config.resolve()

    proc = subprocess.run(
        [
            sys.executable, str(HERE / "validate_packet.py"), str(packet),
            "--mode", "receive",
            "--repo-root", str(root),
            "--config", str(config_path),
            *([f"--approve-commands={args.approve_commands}"] if args.approve_commands else []),
        ],
        text=True, capture_output=True,
    )
    try:
        receipt = json.loads(proc.stdout)
    except json.JSONDecodeError:
        validator.show({
            "verdict": "REJECTED",
            "errors": ["validator returned non-JSON output"],
            "stdout": proc.stdout,
            "stderr": proc.stderr,
        })
        return 2

    if not isinstance(receipt, dict):
        validator.show({
            "verdict": "REJECTED",
            "errors": ["validator receipt is not an object"],
        })
        return 2

    errors = list(receipt.get("errors") or [])
    if receipt.get("verdict") != "ACCEPTED" or proc.returncode != 0:
        receipt["verdict"] = "REJECTED"
        receipt["errors"] = errors
        validator.show(receipt)
        return 2

    # State load is post-admission only. A missing configured surface rejects.
    try:
        config = validator.load_config(config_path, root)
        state_path_str = config.get("state_file")
        state_path = validator.place(root, config, "state_file") if state_path_str else None
    except (OSError, ValueError) as exc:
        validator.show({**receipt, "verdict": "REJECTED", "errors": [str(exc)]})
        return 2
    state_read: dict
    if not state_path_str:
        errors.append("config lacks state_file key; open requires durable state")
        receipt["verdict"] = "REJECTED"
        receipt["errors"] = errors
        receipt["state_read"] = {"status": "absent", "reason": "no state_file in config"}
        validator.show(receipt)
        return 2

    if not state_path.is_file():
        errors.append(f"durable state file missing: {state_path}")
        receipt["verdict"] = "REJECTED"
        receipt["errors"] = errors
        receipt["state_read"] = {
            "status": "missing",
            "path": str(state_path),
        }
        validator.show(receipt)
        return 2

    try:
        state = validator.load_json(validator.read_text(state_path))
        if not isinstance(state, dict):
            raise validator.PacketError("it is not a JSON object")
    except (OSError, ValueError) as exc:
        errors.append(f"durable state unreadable: {exc}")
        receipt["verdict"] = "REJECTED"
        receipt["errors"] = errors
        receipt["state_read"] = {
            "status": "unreadable",
            "path": str(state_path),
        }
        validator.show(receipt)
        return 2

    state_read = {
        "status": "loaded",
        "path": str(state_path),
        "objective": state.get("objective"),
        "next_action": state.get("next_action"),
        "created_at": state.get("created_at"),
        "session_boundary_state_version": state.get("session_boundary_state_version"),
    }
    receipt["state_read"] = state_read
    receipt["verdict"] = "ACCEPTED"
    receipt["errors"] = errors
    validator.show(receipt)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
