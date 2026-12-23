# Gotchas

- [OBSERVED 2026-12-16] "0 touch your code" also appears when you pass no `--against` path. It then means nothing was checked. Name the folders that hold the code.
- [OBSERVED 2026-12-16] A match is a shared name, not a break. Pi 1.10.0's `reachesTools` change matched two guards that set that field. Both passed the same checks on the old and the new version.
- [OBSERVED 2026-12-16] A host can leave a shared skill folder out of its settings. The skill then does not appear, and no error says so. Look at the host's skill settings before copying the folder a second time.
- [OBSERVED 2026-12-16] A change can matter to you and name nothing in your code. Claude Code 2.1.333 let mods keep a value across a resume. The engine filed it under "everything else" for a repository that ships two mods. It now lifts out changes to the kind of thing you ship: mods, skills, plugins and Pi extensions. Anything else can still match nothing, so read the last list too.
- [OBSERVED 2026-12-16] Some releases say only "bug fixes and reliability improvements" (Claude Code 2.1.350 and 2.1.351). The engine names them. Nothing there tells you whether a problem you work around is fixed, so test that problem itself.
- [ANTICIPATED] One change can appear twice in a changelog, as a highlight and as a detail. Settle both with one reason.
- [ANTICIPATED] If the maintainers reword an old entry, it gets a new ID and opens again.
- [OBSERVED 2026-12-16] A later `--since` once hid a release: the run skipped 1.2.0, and `close` then counted it as seen. The engine now refuses a `--since` later than the record's baseline. Found in independent review.
- [ANTICIPATED] Two runs on the same tool at once can overwrite each other's record. The last one to save wins. Run one at a time.
- [OBSERVED 2026-12-23] The notes can leave out the change that matters most. Claude Code's advisor tool turns off on January 5, 2027 for subscriptions. Its documentation says so; no line of its changelog does. One repository's instructions told agents to call it. The engine now reads the documentation as well.
- [ANTICIPATED] The documentation has gaps too. A new name documented without a version is not reported, because nothing says it is new.
- [OBSERVED 2026-12-23] One dated change can appear once for each page that mentions it. Settle those IDs together with one reason.
- [OBSERVED 2026-12-23] An update can change the model that does this judging. Claude Code 2.1.354 moved the default to Opus 5.6 and Sonnet 5.6 and reset effort to medium. Check both before you compare this run with an earlier one.
- [OBSERVED 2026-12-23] Without `--without`, only the operating system, Claude Code's cloud provider switches and its VS Code extension are detected. A provider set in a settings file is missed. Use `--all-surfaces` if a line looks wrongly set aside.
- [ANTICIPATED] A revert that names no version and shares no code name with the earlier change is not linked to it.
