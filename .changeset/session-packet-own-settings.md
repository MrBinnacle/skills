---
"mrbinnacle-skills": minor
---

Pi `session-packet`: a packet, the store branch and the repository's settings are read as someone else's text.

- The project's `.pi/engineering-env.json` is used only after a saved trust decision, with `pi -a`, or when your own Pi settings say `defaultProjectTrust: "always"`. `reviewer` and `verify-gate` read it by the same rule. "Trust (this session only)" is not enough, because Pi does not report it. A key given twice in the config or in a packet is refused.
- Programs named in the repository's own Git settings are not started. If you set up Git LFS with `git lfs install --local`, run `git lfs install` once. A fetch or push stops when the repository's settings name a program for it, such as a `credential.helper`, and names the setting; put it in your own settings with `git config --global`.
- A store branch may hold only packets and a `README.md`. Its commits are not signed. After a rejected push, the packets not pushed yet go up as one commit.
- New: `publishChecks` runs your own commands on the finished packet before it is committed. The built-in scan knows more kinds of keys, and a packet in a branch store holds no path of your home or project folder.
- The agent gets the verdict and each error or note as one short quoted line. You still get the whole receipt.
- A linked packet, one dated more than a day ahead and one of more than 4 MiB are left out or refused, with a note. A packet folder that is a link to somewhere outside the repository is refused.
