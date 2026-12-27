---
"mrbinnacle-skills": patch
---

`scripts/check_release_public.py` now blocks two releases it used to pass. When the release tag exists, `package.json` at the tagged commit must carry the release version, so a tag on an older commit of `main` is a gap that names both versions. The newest Pi install receipt must say that the install passed, not only name the README's pin: `Result: PASS`, `PASS`, a step marked `PASS`, or exit code 0. Any failure in it blocks, such as `FAIL`, a nonzero exit code or a step marked `NOT RUN`, and so does a receipt with no clear result or with a second pin. The gap quotes the failing line and says what to write.
