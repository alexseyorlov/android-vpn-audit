"""Fail on common credential signatures in Git trees without printing matches."""

import argparse
import re
import subprocess

PRIVATE_EXTENSIONS = (b".jks", b".keystore", b".p12", b".pfx", b".key")
PATTERNS = (
    rb"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----",
    rb"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{60,})\b",
    rb"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b",
    rb"\bsk-(?:proj-)?[A-Za-z0-9_-]{30,}\b",
    rb"\b[0-9]{8,12}:[A-Za-z0-9_-]{32,}\b",
)
CREDENTIAL = re.compile(b"|".join(PATTERNS))


def git(*args):
    return subprocess.check_output(["git", *args], stderr=subprocess.DEVNULL)


def clean(revisions):
    objects = set()
    seen_trees = set()
    for revision in revisions:
        if revision in seen_trees:
            continue
        seen_trees.add(revision)
        for entry in git("ls-tree", "-rz", revision).split(b"\0"):
            if not entry:
                continue
            meta, path = entry.split(b"\t", 1)
            _, kind, oid = meta.split()
            lower = path.lower()
            if lower.endswith(PRIVATE_EXTENSIONS) or lower.rsplit(b"/", 1)[-1] == b".env":
                return False
            if kind == b"blob" and oid not in objects:
                objects.add(oid)
                if CREDENTIAL.search(git("cat-file", "blob", oid.decode("ascii"))):
                    return False
    return True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tree", action="store_true")
    parser.add_argument("revision")
    args = parser.parse_args()
    revisions = [args.revision] if args.tree else (
        git("rev-list", args.revision).decode("ascii").splitlines()
    )
    if not revisions or not clean(revisions):
        print("Secret gate failed. Review the proposed Git changes locally.")
        return 1
    print("Secret gate passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
