---
"mrbinnacle-skills": patch
---

Security: `session-packet` on Pi could push one project's packet to another project's repository. This needs the opt-in branch store (`"store": { "kind": "branch", ... }`) with a `worktree` path that holds another project's store or clone, on a branch of the same name. Before, only the branch name was checked, so the packet was committed there and pushed to that project's `origin`, and the result said "pushed". Now the worktree must be registered in this repository, share its git directory, be on the store branch, and push to the same `origin` as the project. This is checked before the packet file is written, before the commit and before each push. Anything else is refused, with the reason. The default store, a local directory, never pushes and was never affected. We know of no packet that went to the wrong repository.

Two related cases in the same function are fixed. A store worktree that left the store branch before the push is refused; before, the packet went to the other branch and the result still said "pushed". A relative `origin` URL is refused with a branch store, because git resolves it against the store's own directory; use an absolute URL.

Action for installed users: if you use the branch store on v4.4.0 or earlier, upgrade to v4.4.1 or later, or set the store to `{ "kind": "dir" }` until you do. Then check that `sessionPacket.store.worktree` names a path that no other project uses, and look in that worktree's history for packets from another project.
