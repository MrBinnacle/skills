---
"mrbinnacle-skills": patch
---

The Pi reviewer no longer runs your project's Git filter programs while it copies the change, and no longer copies anything for a review that it has already refused. A Git filter, such as the one Git LFS sets up, is a program that Git runs on a file's content. Before, taking the review copy could start one in your checkout. It now refuses to review a project that has any file under such a filter, Git LFS included, even if your change does not touch that file. The message names the file and the filter.
