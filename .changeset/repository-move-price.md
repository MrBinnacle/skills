---
"mrbinnacle-skills": patch
---

The release rules now say what a move of this repository costs you. If the old address still redirects, as GitHub does after a rename, your installed plugins keep updating and the change is a patch. If the old address stops serving, updates stop while `plugin update` still reports the latest version, so the change is major. The release gate used to refuse `major` for a move, which ADR 0005 asked for. ADR 0009 now prices removing a mod as major, as the gate already did.
