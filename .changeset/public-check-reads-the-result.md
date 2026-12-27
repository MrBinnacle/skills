---
"mrbinnacle-skills": patch
---

`scripts/check_release_public.py` now blocks two releases it used to pass. When the release tag exists, `package.json` at the tagged commit must carry the release version, so a tag on an older commit of `main` is a gap that names both versions. The newest Pi install receipt must name only the README's pin and have a line that is exactly `Result: PASS` or `PASS`; exit code 0 alone is not a pass. `FAIL`, `FAILED` or `NOT RUN` in capitals, or a nonzero exit code, blocks even beside that line. Each gap says what to write.
