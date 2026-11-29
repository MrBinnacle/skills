---
"mrbinnacle-skills": patch
---

Binnacle HUD is a featured product in the README, before the guard demo, and on the landing page, below the opening and in the header. Both lead to its new page, `hud.html`, and both HUD READMEs link to it. `scripts/render_hud_lanes.py` exports the page's three lanes as the picture that both front pages show. The page shows the three paths (Log, Memory, Heads-ups or Observer) side by side, states each host's limits beside the claim, and draws the Memory, Claude Code heads-up and Pi observer transitions in the site's own type and both colour schemes, each with a table and links to the code. `mechanisms/binnacle-hud/transitions/observer.dot` is the new Pi observer routing source. The site link check now reads every page in `site/`, not only `index.html`.
