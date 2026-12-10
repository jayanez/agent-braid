#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Read-only side-effect snapshot of named directory or file roots.

For each ``--root NAME=PATH`` the script walks the tree without following symlinks and
reports counts, total bytes and one aggregate SHA-256 over the sorted entry list. Each
entry is a relative path plus a kind, the permission bits (``0o7777``) and, for files,
the content SHA-256; directories (empty ones too) are entries, and symlinks are hashed
by their target text, never dereferenced. A root that is a regular file is hashed as
one entry. A root that is itself a symlink is refused, not followed: it reports
``present: false`` and ``symlinkRoot: true``. File contents and absolute paths are never
emitted; relative paths appear only with ``--list``. Nothing is written unless ``--out``
is given, and the roots are only opened for reading.

Usage:
  snapshot_side_effects.py snap --root NAME=PATH [--root ...] [--optional NAME ...]
                           [--exclude NAME:GLOB ...] [--list] [--out FILE]
  snapshot_side_effects.py diff A.json B.json

Roots are required by default; ``--optional NAME`` marks a root that may legitimately be
absent. ``--exclude NAME:GLOB`` skips relative paths of root NAME matching the glob
(``*`` crosses ``/``); a matching directory is skipped as a whole.

"Unchanged" means the same structure (paths and kinds), file content hashes and
permission bits only. Modification times, owners, extended attributes, flags and ACLs
are not compared. Special files (FIFOs, sockets, devices) are listed as ``special:`` and
never opened; ``--out`` refuses to overwrite an existing file.

``diff`` exits 0 when every root is identical, 1 when any root changed, appeared or
disappeared, and 2 when the snapshots are not comparable (schema mismatch) or a
required root is absent or has unreadable entries in either snapshot. Unreadable directories and files are
counted in ``unreadable``.
"""
from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import os
import stat
import sys

SCHEMA = "agent-braid-side-effect-snapshot/v2"


def _file_sha256(path: str) -> str:
    digest = hashlib.sha256()
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _excluded(relative: str, patterns: list[str]) -> bool:
    return any(fnmatch.fnmatchcase(relative, pattern) for pattern in patterns)


def _mode(info: os.stat_result) -> str:
    return format(stat.S_IMODE(info.st_mode), "04o")


def _link_entry(path: str) -> str:
    target = os.readlink(path).encode("utf-8", "surrogateescape")
    return "link:" + hashlib.sha256(target).hexdigest()


def _join(parent: str, name: str) -> str:
    return name if parent == "." else parent + "/" + name


def _result(entries: list[tuple[str, str]], counts: dict, listing: bool) -> dict:
    entries.sort()
    aggregate = hashlib.sha256()
    for relative, digest in entries:
        aggregate.update(relative.encode("utf-8", "surrogateescape") + b"\0" + digest.encode() + b"\n")
    result = {"present": True, **counts, "aggregateSha256": aggregate.hexdigest()}
    if listing:
        result["relativePaths"] = [relative for relative, _ in entries]
    return result


def snapshot_root(path: str, patterns: list[str], listing: bool) -> dict:
    try:
        info = os.lstat(path)
    except OSError:
        return {"present": False}
    if stat.S_ISLNK(info.st_mode):
        return {"present": False, "symlinkRoot": True}
    counts = {"kind": "dir", "files": 0, "dirs": 0, "symlinks": 0, "unreadable": 0, "bytes": 0}
    entries: list[tuple[str, str]] = []
    if stat.S_ISREG(info.st_mode):
        counts["kind"] = "file"
        try:
            digest = _file_sha256(path)
            counts["files"] = 1
            counts["bytes"] = info.st_size
        except OSError:
            counts["unreadable"] = 1
            digest = "unreadable"
        entries.append((".", "file:" + _mode(info) + ":" + digest))
        return _result(entries, counts, listing)
    if not stat.S_ISDIR(info.st_mode):
        return {"present": False, "unsupportedRootKind": True}
    entries.append((".", "dir:" + _mode(info)))

    def onerror(error: OSError) -> None:
        counts["unreadable"] += 1
        failed = getattr(error, "filename", None)
        if isinstance(failed, str):
            entries.append((os.path.relpath(failed, path), "unreadable-dir"))

    for here, dirs, files in os.walk(path, followlinks=False, onerror=onerror):
        relative_here = os.path.relpath(here, path)
        keep = []
        for name in sorted(dirs):
            relative = _join(relative_here, name)
            if _excluded(relative, patterns):
                continue
            full = os.path.join(here, name)
            try:
                child = os.lstat(full)
                if stat.S_ISLNK(child.st_mode):
                    counts["symlinks"] += 1
                    entries.append((relative, _link_entry(full)))
                    continue
                entries.append((relative, "dir:" + _mode(child)))
                counts["dirs"] += 1
            except OSError:
                counts["unreadable"] += 1
                entries.append((relative, "unreadable"))
                continue
            keep.append(name)
        dirs[:] = keep
        for name in sorted(files):
            relative = _join(relative_here, name)
            if _excluded(relative, patterns):
                continue
            full = os.path.join(here, name)
            try:
                child = os.lstat(full)
                if stat.S_ISLNK(child.st_mode):
                    counts["symlinks"] += 1
                    entries.append((relative, _link_entry(full)))
                    continue
                if not stat.S_ISREG(child.st_mode):
                    # FIFOs, sockets and devices are never opened (an open could block or act)
                    counts["special"] = counts.get("special", 0) + 1
                    entries.append((relative, "special:" + _mode(child)))
                    continue
                digest = _file_sha256(full)
                counts["bytes"] += child.st_size
                entries.append((relative, "file:" + _mode(child) + ":" + digest))
                counts["files"] += 1
            except OSError:
                counts["unreadable"] += 1
                entries.append((relative, "unreadable"))
    return _result(entries, counts, listing)


def command_snap(args) -> int:
    roots = {}
    for spec in args.root:
        name, separator, path = spec.partition("=")
        if not separator or not name or not path or name in roots:
            print("invalid or duplicate --root; expected NAME=PATH", file=sys.stderr)
            return 2
        roots[name] = os.path.expanduser(path)
    if any(name not in roots for name in args.optional):
        print("invalid --optional; expected the NAME of a --root", file=sys.stderr)
        return 2
    excludes: dict[str, list[str]] = {name: [] for name in roots}
    for spec in args.exclude:
        name, separator, pattern = spec.partition(":")
        if not separator or name not in roots:
            print("invalid --exclude; expected NAME:GLOB for a named root", file=sys.stderr)
            return 2
        excludes[name].append(pattern)
    report = {"schema": SCHEMA, "roots": {
        name: {**snapshot_root(path, excludes[name], args.list), "excludes": excludes[name],
               "required": name not in args.optional}
        for name, path in sorted(roots.items())}}
    text = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.out:
        try:
            with open(args.out, "x", encoding="utf-8") as stream:
                stream.write(text)
        except FileExistsError:
            print("--out exists; refusing to overwrite", file=sys.stderr)
            return 2
    print(text, end="")
    return 0


def command_diff(args) -> int:
    snapshots = []
    for path in (args.a, args.b):
        with open(path, encoding="utf-8") as stream:
            snapshots.append(json.load(stream))
    if any(item.get("schema") != SCHEMA for item in snapshots):
        print(json.dumps({"error": "snapshot schema mismatch or unsupported", "expected": SCHEMA,
                          "found": [item.get("schema") for item in snapshots]}, sort_keys=True))
        return 2
    left, right = snapshots[0]["roots"], snapshots[1]["roots"]
    missing = []
    for label, side in (("A", left), ("B", right)):
        for name, entry in sorted(side.items()):
            if entry.get("required", True) and not entry.get("present"):
                missing.append(name + " absent in " + label)
            elif entry.get("required", True) and entry.get("unreadable"):
                # an unreadable entry hides its content, so "unchanged" cannot be claimed
                missing.append(name + " has unreadable entries in " + label)
    changed = {}
    for name in sorted(set(left) | set(right)):
        a, b = left.get(name), right.get(name)
        if a is None or b is None:
            changed[name] = "root only in " + ("B" if a is None else "A")
        elif a.get("present") != b.get("present") or a.get("aggregateSha256") != b.get("aggregateSha256"):
            entry = {key: [a.get(key), b.get(key)]
                     for key in ("present", "kind", "files", "dirs", "symlinks", "unreadable", "bytes")
                     if a.get(key) != b.get(key)}
            if "relativePaths" in a and "relativePaths" in b:
                entry["added"] = sorted(set(b["relativePaths"]) - set(a["relativePaths"]))
                entry["removed"] = sorted(set(a["relativePaths"]) - set(b["relativePaths"]))
            changed[name] = entry or "content or mode changed, same counts"
    print(json.dumps({"schema": SCHEMA + "-diff", "changedRoots": changed, "missingRequiredRoots": missing,
                      "unchangedRoots": sorted(set(left) & set(right) - set(changed))},
                     indent=2, sort_keys=True))
    if missing:
        return 2
    return 1 if changed else 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    snap = sub.add_parser("snap", help="snapshot named roots")
    snap.add_argument("--root", action="append", default=[], required=True, metavar="NAME=PATH")
    snap.add_argument("--optional", action="append", default=[], metavar="NAME",
                      help="root that may be absent (roots are required by default)")
    snap.add_argument("--exclude", action="append", default=[], metavar="NAME:GLOB")
    snap.add_argument("--list", action="store_true", help="include relative paths")
    snap.add_argument("--out", help="write JSON here (must not exist)")
    diff = sub.add_parser("diff", help="compare two snapshots")
    diff.add_argument("a")
    diff.add_argument("b")
    args = parser.parse_args(argv)
    return command_snap(args) if args.command == "snap" else command_diff(args)


if __name__ == "__main__":
    raise SystemExit(main())
