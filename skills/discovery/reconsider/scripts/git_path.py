#!/usr/bin/env python3
"""Read-only exact Git tree path observation. Python 3.10+, Git."""
import argparse
import json
import subprocess
import sys
from pathlib import PurePosixPath


def probe(repo, ref, path):
    result = {"ref": ref, "path": path, "state": "unknown"}
    # A repository-relative Git path, not a shell pattern or host filename.
    parts = path.split('/')
    if (not path or '\\' in path or '\x00' in path or any(x in ('', '.', '..') for x in parts)
            or PurePosixPath(path).is_absolute() or ':' in parts[0]):
        return dict(result, reason="invalid_repository_relative_path")
    if not ref or ref.startswith('-') or '\x00' in ref:
        return dict(result, reason="invalid_ref")
    def git(*args):
        return subprocess.run(['git', '--literal-pathspecs', '-C', repo, *args],
                              capture_output=True, timeout=15, check=False)
    try:
        p = git('rev-parse', '--verify', '--end-of-options', ref + '^{commit}')
        if p.returncode:
            return dict(result, reason="unresolved_commit_or_repository")
        sha = p.stdout.decode('ascii').strip()
        result['commit'] = sha
        p = git('ls-tree', '-z', '--full-tree', sha, '--', path)
        if p.returncode:
            return dict(result, reason="tree_query_failed")
        for record in p.stdout.split(b'\0'):
            if not record:
                continue
            meta, name = record.split(b'\t', 1)
            if name == path.encode('utf-8'):
                mode, kind, oid = meta.decode('ascii').split()
                return dict(result, state="present", object=oid, kind=kind, mode=mode)
        return dict(result, state="absent")
    except (OSError, ValueError, UnicodeError, subprocess.TimeoutExpired):
        return dict(result, reason="observation_failed")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--repo', default='.')
    p.add_argument('--ref', required=True)
    p.add_argument('--path', required=True)
    a = p.parse_args()
    result = probe(a.repo, a.ref, a.path)
    print(json.dumps(result, ensure_ascii=True))
    return 2 if result['state'] == 'unknown' else 0

if __name__ == '__main__':
    sys.exit(main())
