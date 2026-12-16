# Gotchas

- [OBSERVED 2026-12-16] "0 touch your code" also appears when you pass no `--against` path. It then means nothing was checked. Name the folders that hold the code.
- [OBSERVED 2026-12-16] A match is a shared name, not a break. Pi 1.10.0's `reachesTools` change matched two guards that set that field. Both passed the same checks on the old and the new version.
- [OBSERVED 2026-12-16] A host can leave a shared skill folder out of its settings. The skill then does not appear, and no error says so. Look at the host's skill settings before copying the folder a second time.
- [ANTICIPATED] Changes that name nothing in backticks cannot match. The best opportunity is often one of these, so read the second list too.
- [ANTICIPATED] One change can appear twice in a changelog, as a highlight and as a detail. Settle both with one reason.
- [ANTICIPATED] If the maintainers reword an old entry, it gets a new ID and opens again.
