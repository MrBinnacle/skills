"""Evaluate operator-owned observations against a standing delegation policy."""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

EXIT = {"routine": 0, "decision_required": 2, "evidence_missing": 3, "check_failed": 4}


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate field: {key}")
        result[key] = value
    return result


def read_object(raw):
    value = json.loads(raw, object_pairs_hook=unique_object)
    if not isinstance(value, dict):
        raise ValueError("Expected a JSON object")
    return value


def identifier(value):
    return isinstance(value, str) and bool(value.strip()) and value == value.strip()


def observation(value):
    return type(value) is bool or identifier(value)


def evaluate(policy, evidence, base, candidate):
    if type(policy.get("version")) is not int or policy["version"] != 1:
        raise ValueError("Unsupported policy version")
    subject = policy.get("subject")
    if not identifier(subject):
        raise ValueError("Policy requires a subject")
    checks = policy.get("checks")
    boundaries = policy.get("boundaries")
    if not isinstance(checks, dict) or not checks or not isinstance(boundaries, list):
        raise ValueError("Policy requires a nonempty checks object and a boundaries list")
    if any(not identifier(name) or not observation(value) for name, value in checks.items()):
        raise ValueError("Check expectations must be Boolean or nonempty strings")
    if any(not identifier(name) for name in boundaries):
        raise ValueError("Invalid boundary name")
    if len(set(boundaries)) != len(boundaries) or set(boundaries).intersection(checks):
        raise ValueError("Check and boundary names must be unique and disjoint")

    receipt = {"subject": subject, "base": base, "candidate": candidate,
               "missing": [], "failed": [], "changes": [], "checks": []}
    rows = {}
    if type(evidence.get("version")) is not int or evidence["version"] != 1:
        raise ValueError("Unsupported evidence version")
    for label, revision in (("base", base), ("candidate", candidate)):
        report = evidence.get(label)
        if not isinstance(report, dict) or report.get("revision") != revision:
            receipt["missing"].append(f"{label}: report for {revision}")
            continue
        if report.get("subject") != subject:
            receipt["missing"].append(f"{label}: observations for {subject}")
            continue
        values = report.get("observations")
        if not isinstance(values, dict):
            receipt["missing"].append(f"{label}: observations")
            continue
        rows[label] = values

    for name, expected in checks.items():
        actual = rows.get("candidate", {}).get(name)
        previous = rows.get("base", {}).get(name)
        if not observation(previous) or type(previous) is not type(expected):
            receipt["missing"].append(f"base: {name}")
        if not observation(actual) or type(actual) is not type(expected):
            receipt["missing"].append(f"candidate: {name}")
            continue
        entry = {"name": name, "base": previous, "candidate": actual, "expected": expected}
        receipt["checks"].append(entry)
        if actual != expected:
            receipt["failed"].append(entry)
    for name in boundaries:
        previous = rows.get("base", {}).get(name)
        actual = rows.get("candidate", {}).get(name)
        if not observation(previous):
            receipt["missing"].append(f"base: {name}")
        if not observation(actual):
            receipt["missing"].append(f"candidate: {name}")
        if observation(previous) and observation(actual):
            if type(previous) is not type(actual):
                receipt["missing"].append(f"candidate: comparable {name}")
            elif previous != actual:
                receipt["changes"].append({"name": name, "base": previous, "candidate": actual})

    for field, status in (("failed", "check_failed"), ("missing", "evidence_missing"),
                          ("changes", "decision_required")):
        if receipt[field]:
            receipt["disposition"] = status
            break
    else:
        receipt["disposition"] = "routine"
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--policy", required=True, type=Path)
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument("--base", required=True)
    parser.add_argument("--candidate", required=True)
    args = parser.parse_args()
    if not all(re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", rev)
               for rev in (args.base, args.candidate)) or args.base == args.candidate:
        parser.error("Supply distinct, full lowercase Git object IDs")
    try:
        policy = args.policy.read_bytes()
        evidence = args.evidence.read_bytes()
        receipt = evaluate(read_object(policy), read_object(evidence), args.base, args.candidate)
    except (OSError, ValueError) as error:
        print(f"Cannot evaluate: {error}", file=sys.stderr)
        return 1
    receipt["policy_sha256"] = hashlib.sha256(policy).hexdigest()
    receipt["evidence_sha256"] = hashlib.sha256(evidence).hexdigest()
    print(json.dumps(receipt, indent=2))
    return EXIT[receipt["disposition"]]


if __name__ == "__main__":
    sys.exit(main())
