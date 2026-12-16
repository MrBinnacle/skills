---
"mrbinnacle-skills": patch
---

The shell examples in `vacuous-check` and `stale-deploy` no longer change when the card is called with arguments. Claude Code replaces a bare `$1` in a skill's text with the second argument of the call, in code blocks too, so a copied `probe "$1"` could carry a word from the request instead of the function's own argument. Both cards now write `${1}`, which is the same shell and is left alone. `scripts/validate_harness_neutrality.py` refuses a bare `$0` to `$9` in any published card.
