---
"mrbinnacle-skills": patch
---

Security: `im-up`, `im-down` and the Pi `session-packet` mechanism now refuse a handoff packet that holds a fine-grained GitHub token, a newer GitHub installation token, an AWS access key id or a Slack token. Before this, such a packet was accepted, and with the branch store it was pushed to origin. If a packet you already pushed may hold one of these, revoke the token, because removing the packet does not make the token safe again. The scan looks for known token shapes only, so a password or a key with no fixed shape still passes.
