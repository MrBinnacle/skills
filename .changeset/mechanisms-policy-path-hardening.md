---
"mrbinnacle-skills": patch
---

reviewer and verify-gate on Pi: `.pi/engineering-env.json` is now inspected before it is opened. A broken link, a directory, a FIFO or device, or a path whose lookup fails is no longer read as an absent file. In a trusted project it is a config error that names the reason, and the reviewer blocks the review with no model call, from the root or a subdirectory. The file is opened once and read only when that handle is a regular file. In verify-gate, a nested check pass expires when its parent call finishes, and a nested pass that arrives after its parent finished is not lent to a later call that reuses the parent's id. It still covers the edits made before it started, like any observed check.
