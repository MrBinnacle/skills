---
"mrbinnacle-skills": patch
---

The `vacuous-check` card now states its empty-input rule as a decision: when a check is required, checking nothing must not count as passing, and an empty input is acceptable only when the contract explicitly permits it. The released card told you to fail on zero inputs and named no exception, so it could be read as overruling a contract that allows an empty list. The `[ "$scanned" -gt 0 ] || exit 2` example is unchanged. To stay within the card size limit, the Example section now links to the origin incidents without naming them.
