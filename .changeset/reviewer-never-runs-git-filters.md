---
"mrbinnacle-skills": minor
---

The Pi reviewer copies your change without running your project's Git filter programs, and copies nothing for a review that it has already refused. A Git filter, such as the one Git LFS sets up, is a program that Git runs on a file's content. The reviewer refuses to review a project that has any file under such a filter, Git LFS included, even if your change does not touch that file. The message names the file and the filter.

When git leaves the changed lines of a text file out of the diff, usually because `.gitattributes` says `-diff`, the result names the file and a `nominal` review becomes `degraded`. Until now such a review could end `nominal` although the reviewer never saw what had changed in that file.
