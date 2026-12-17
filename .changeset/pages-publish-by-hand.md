---
"mrbinnacle-skills": patch
---

The landing page is no longer published when a change to it merges to `main`. `.github/workflows/pages.yml` now runs only when the owner starts it, with `gh workflow run pages.yml --ref main` or "Run workflow" on the Actions tab, so publishing the site is a release step of its own, approved after the installation checks. Before this, a release candidate that changed `site/` would have gone live at merge, before that approval. `scripts/test_check_release_public.py` now fails if `pages.yml` gains any other trigger, and checks the paths `scripts/check_release_public.py` watches against the files the workflow's `cp` lines publish.
