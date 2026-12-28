#!/bin/sh
# Check an installed skill folder on YOUR machine against this collection's
# published commitment: every file is .md, .txt, .py or .json.
#
# A skill that has run leaves compiled Python (__pycache__/*.pyc) behind. Python
# runs it in place of the .py beside it, and you cannot read what is in it, so
# this check lists it too. Delete the __pycache__ folders and check again: Python
# writes them again from the .py files.
#
# WHY THIS EXISTS AS SOMETHING YOU RUN
#   The CI check in this repository is code in the repository it guards, run by
#   CI configured in that repository. It buys resistance to forgetting; it buys
#   nothing against intent, and its green tick is invisible to you. This is the
#   same check, aimed at the copy you actually have. Do not take our word for it.
#
#   The find command below is the whole check. Read it and type it yourself if
#   you would rather not run a script you downloaded -- that is the point.
#
# USAGE
#   ./check-installed-skills.sh ~/.claude/skills/im-up
#
#   Exits 0 and prints PASS when the commitment holds.
#   Exits 1 and lists every unexpected file when it does not.
set -eu

TARGET=${1:-}
if [ -z "$TARGET" ]; then
    echo "usage: check-installed-skills.sh <path to an installed skill folder>" >&2
    echo "example: check-installed-skills.sh ~/.claude/skills/im-up" >&2
    exit 2
fi
if [ ! -d "$TARGET" ]; then
    echo "REJECTED: not a directory: $TARGET" >&2
    exit 2
fi

unexpected_files() {
find -L "$TARGET" -type f \
  ! -name '*.md' ! -name '*.txt' ! -name '*.py' ! -name '*.json'

# It prints nothing when the commitment holds on your machine.
# -L matters: installs are symlinked, and find without it skips them.
}

found=$(unexpected_files)

if [ -n "$found" ]; then
    echo "REJECTED: files in $TARGET that the commitment does not cover:" >&2
    echo "$found" | sed 's/^/  - /' >&2
    echo "" >&2
    case $found in */__pycache__/*)
        echo "Compiled Python (.pyc) runs in place of the .py beside it and cannot be read." >&2
        echo "Delete the __pycache__ folders listed above, then run this check again." >&2
        echo "Python writes them again from the .py files when the skill runs." >&2 ;;
    esac
    exit 1
fi

echo "PASS: every file in $TARGET is .md, .txt, .py or .json"
