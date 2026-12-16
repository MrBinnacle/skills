---
name: reconsider
description: Reassess decisions, constraints and previously rejected possibilities in light of what has changed.
argument-hint: '[decision, architecture, or constraint]'
disable-model-invocation: true
---
# Reconsider

Treat any text after the skill name as the request; if there is none, use the current task.

Default to consequential decisions in this project. “Why are we still doing this?” asks whether the reason still holds, not simply for a history lesson. “Given the latest...” asks for the actual upstream delta and its effect here. Recover existing release-intake and decision records first. Include abandoned possibilities when their original barriers may have changed.

Recover original requirements, premises, alternatives and support constraints from records and implementation. Distinguish what must remain true from the historical mechanism chosen to achieve it. Investigate current facts, actual installed capabilities and supported environments. Don't assume a newly released feature works at the minimum supported version.

For Git path premises, when the helper is available run [scripts/git_path.py](scripts/git_path.py) with Python, resolving its path relative to the folder this file is in, and pass `--repo . --ref REF --path PATH` to distinguish missing paths from unreadable refs. If unavailable, use native Git to verify the commit and query its tree with a literal path. Report unknown on errors. Presence is not proof of behavior. If a path disappeared, check for a move. For a decision with several justifications, test whether any remaining reason independently requires the old behavior. Identify which supported environment would break first if the workaround vanished. Prefer existing project probes to new infrastructure. A broken premise reopens a decision; it does not prove the opposite. A failed watcher does not prove a broken premise.

Give a recommendation, not a catalog: retain, narrow, remove, replace, reopen, or investigate. Show why the best alternative beats the current approach, including cost, compatibility and consequences. Identify the smallest discriminating investigation if evidence is insufficient. If explicitly asked to implement, execute authorized changes through existing engineering skills; otherwise leave the target unchanged. No support-floor, permission, spend or external change by implication.

Open [gotchas.md](gotchas.md) when a result depends on a disputed inference or the method appears to add no value. See [EVIDENCE.md](EVIDENCE.md) for observed scope and limits.
