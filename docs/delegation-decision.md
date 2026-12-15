# Delegation decision

Evaluate one maintenance mandate from operator-owned policy and observations. Python 3.10 or newer. The command reads JSON and produces an actionable JSON receipt without executing candidate code, modifying Git, or calling a service.

```powershell
$base = git rev-parse main
$candidate = git rev-parse HEAD
python scripts/delegation_decision.py --policy policy.json --evidence evidence.json --base $base --candidate $candidate
python -B scripts/test_delegation_decision.py
```

Keep the policy and evidence outside the candidate checkout. Obtain the observations from the checks and environment you trust. The revision fields are checked against the independently supplied IDs. A matching ID and the printed file digests provide identity checks, while source authentication and clean-environment attestation remain the caller's responsibility. Use this as a local review aid.

Example policy:

```json
{
  "version": 1,
  "subject": "windows-powershell-clean-install",
  "checks": {"clean_install": true},
  "boundaries": ["shell", "installed_files_sha256"]
}
```

Supply an evidence object with `version: 1` and two reports named `base` and `candidate`. Each report contains a full Git `revision`, the policy's `subject`, and an `observations` object keyed by check and boundary names. Values are Booleans or nonempty strings. Both reports must cover the same subject. Record a missed observation by omitting the corresponding field. Use the runner's clean-install result for `clean_install`, observed shell identity for `shell`, and a digest of a consistently normalized file manifest for `installed_files_sha256`.

| Exit | Disposition | Action |
|---|---|---|
| 0 | Routine | All supplied required checks meet the policy and the declared boundaries match the base. Continue the normal review. |
| 2 | Decision required | Review the recorded boundary changes. |
| 3 | Evidence missing | Collect the named observations for the named revision and subject. |
| 4 | Check failed | Investigate the named failed check. |
| 1 | Invalid input | Correct the reported policy, evidence, or file error. |

The receipt lists missing observations, failed checks, and changed boundaries even when more than one applies. The exit status prioritizes a known failed check, then missing evidence, then changed boundaries. The Windows-install cases in the test file use synthetic observations.
