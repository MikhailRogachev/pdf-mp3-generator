#!/usr/bin/env python3
"""Print the tag for the next release.

Usage:
    python tools/next_version.py major     # merge to master:  v2.1 -> v3.0
    python tools/next_version.py minor     # other branches:   v2.1 -> v2.2

Release tags look like vX.Y. The next tag is based on the highest existing
tag in the repository, whichever branch it is on. Other tags are ignored.
With no release tags yet, the first release is v1.0.
"""
import re
import subprocess
import sys

TAG = re.compile(r"^v(\d+)\.(\d+)$")


def parse(tag):
    """'v2.1' -> (2, 1). Returns None for tags that are not vX.Y."""
    m = TAG.match(tag.strip())
    return (int(m.group(1)), int(m.group(2))) if m else None


def next_version(tags, kind):
    """Return the next tag ('major' or 'minor') after the highest vX.Y in tags."""
    versions = [v for v in map(parse, tags) if v]
    if not versions:
        return "v1.0"
    major, minor = max(versions)
    if kind == "major":
        return f"v{major + 1}.0"
    if kind == "minor":
        return f"v{major}.{minor + 1}"
    raise ValueError(f"kind must be 'major' or 'minor', not {kind!r}")


def git_tags():
    result = subprocess.run(["git", "tag", "--list", "v*"],
                            capture_output=True, text=True, check=True)
    return result.stdout.splitlines()


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in ("major", "minor"):
        print(__doc__)
        return 1
    print(next_version(git_tags(), sys.argv[1]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
