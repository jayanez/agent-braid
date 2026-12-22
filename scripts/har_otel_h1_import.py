#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-086 T018 (REQ-011 / SC-012): operator-side import of the redacted H1 records into the evidence tree.

NOT an authorization and not the measurement. After the H1 run, ``h1-launch.sh export ATTEMPT`` runs
``scripts/har_otel_capture.py`` as the lab account and publishes its metadata-only records as
``/Users/Shared/braid-h1-lab/records-ATTEMPT/``. This script, run as the operator account, validates that directory and
copies it to ``specs/086-harness-otel-telemetry/evidence/real-records-<yyyymmdd>/`` (owner decision G-B2, 2026-12-16;
the date is the one of the attempt label). It reads only the published directory and writes only the new destination.

Checks, in order; each is a fixed refusal code (exit 2) and nothing is printed but codes and counts:

1. ``attempt-invalid``: the label is ``h1-YYYYMMDDx`` with a real date;
2. ``source-unsafe``: the source is a real directory owned by the lab account, closed to group and other writes, and
   every entry is a regular, non-symlink file with the same owner and the same closure;
3. ``record-invalid:<reason>``: every record passes the ``har_otel_capture.read_records`` checks (allowlisted shape,
   canonical bytes, ``recordSha256``), applied to the bytes read once from an open descriptor;
4. ``manifest-invalid``: ``manifest.json`` has exactly the keys and value types the capture writes, the capture
   format, ``executionAuthorization`` false, no refused file, and counts equal to those of the records read;
5. ``capture-script-drift``: its ``captureScriptSha256`` is the one of this checkout's capture script;
6. ``personal-data-found``: no byte of the source holds the operator's account name or home directory
   or full name, nor this machine's host name (the automated form of step B.3 of the owner packet);
7. ``destination-exists``: the destination is never overwritten.

Every file is read once, from a descriptor opened with ``O_NOFOLLOW`` relative to the source directory's descriptor
and checked with ``fstat``; those bytes are the ones validated, screened and copied (no re-read from a path). The
copy is staged in a temporary sibling, renamed into place and read back with ``read_records``. Fewer than 20 bound
attempts is printed, not refused: the registered rule makes it inconclusive. This script never runs the measurement
(``scripts/har_otel_h1.py --records``).

    python3 scripts/har_otel_h1_import.py --attempt h1-YYYYMMDDx [--published DIR] [--lab-account NAME]
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import pwd
import re
import shutil
import socket
import stat
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import har_otel_capture as capture  # noqa: E402

PUBLISHED = "/Users/Shared/braid-h1-lab"
LAB_ACCOUNT = "braidlab"
EVIDENCE = Path("specs") / "086-harness-otel-telemetry" / "evidence"
MAX_ENTRIES = 5000
MAX_MANIFEST_BYTES = 1 << 20
_ATTEMPT = re.compile(r"h1-([0-9]{8})[a-z]\Z")


class ImportRefused(Exception):
    """The records are not imported; ``code`` is a fixed word, never a value."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _closed(info: os.stat_result, kind, uid: int) -> bool:
    return kind(info.st_mode) and info.st_uid == uid and not info.st_mode & (stat.S_IWGRP | stat.S_IWOTH)


def _open_file(dir_fd: int, name: str) -> int:
    """Seam: open one entry of the source directory without following a symlink."""
    return os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dir_fd)


def _load(directory, uid: int) -> dict[str, bytes]:
    """Read every file of ``directory`` exactly once, from open descriptors, and return ``{name: bytes}``.

    The directory is opened with ``O_DIRECTORY | O_NOFOLLOW`` and checked on its descriptor; each file is opened
    relative to it with ``O_NOFOLLOW``, checked with ``fstat`` on the open descriptor (regular, owner, closed to group
    and other writes, size bound) and read from that descriptor. The names are listed again after the reads; any
    difference refuses. These bytes are the only ones ever validated or copied.
    """
    try:
        dir_fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError:
        raise ImportRefused("source-unsafe") from None
    try:
        if not _closed(os.fstat(dir_fd), stat.S_ISDIR, uid):
            raise ImportRefused("source-unsafe")
        names = sorted(os.listdir(dir_fd))
        if len(names) > MAX_ENTRIES:
            raise ImportRefused("source-unsafe")
        contents: dict[str, bytes] = {}
        for name in names:
            limit = MAX_MANIFEST_BYTES if name == capture.MANIFEST_NAME else capture.MAX_RECORD_BYTES
            try:
                fd = _open_file(dir_fd, name)
            except OSError:
                raise ImportRefused("source-unsafe") from None
            try:
                info = os.fstat(fd)
                if not _closed(info, stat.S_ISREG, uid) or info.st_size > limit:
                    raise ImportRefused("source-unsafe")
                with os.fdopen(fd, "rb", closefd=False) as stream:
                    data = stream.read(limit + 1)
            except OSError:
                raise ImportRefused("source-unsafe") from None
            finally:
                os.close(fd)
            if len(data) > limit:
                raise ImportRefused("source-unsafe")
            contents[name] = data
        if sorted(os.listdir(dir_fd)) != names:
            raise ImportRefused("source-unsafe")
        return contents
    except OSError:
        raise ImportRefused("source-unsafe") from None
    finally:
        os.close(dir_fd)


def _records(contents: dict[str, bytes]) -> list[dict]:
    """The checks of ``capture.read_records``, applied to bytes already read."""
    records = []
    for name in sorted(contents):
        if name == capture.MANIFEST_NAME:
            continue
        data = contents[name]
        try:
            record = json.loads(data)
            capture.validate_record(record)
        except (ValueError, RecursionError, capture.CaptureError):  # RecursionError: absurdly nested JSON
            raise ImportRefused("record-invalid:invalid-record") from None
        if name != f"{record['kind']}-{record['sourceSha256']}.json" or data != capture._canon(record) + b"\n":
            raise ImportRefused("record-invalid:invalid-record")
        records.append(record)
    return records


# The capture has no constant for its ``skipped`` reasons or its ``dropsByField`` names (those are built from
# source field names, ``<label>.<name>``), so keys are only required to be short names, never free text.
# The capture's own names: letters, digits, ``._-``, ``[]`` (``events[].seq``) and the ``<unsafe-key>`` bucket.
_NAME = re.compile(r"[A-Za-z](?:[A-Za-z0-9._\[\]-]|<unsafe-key>){0,79}\Z")


def _counts(value, keys=None) -> bool:
    return (type(value) is dict and all(type(k) is str and 0 < len(k) <= 128 and type(v) is int and v >= 0
                                        for k, v in value.items())
            and (keys is None or set(value) <= set(keys)))


def _names(value) -> bool:
    return _counts(value) and all(_NAME.fullmatch(k) for k in value)


def _capture_limits() -> list:
    """The ``limits`` text the capture writes, taken from a capture of an empty root (the capture keeps no constant)."""
    with tempfile.TemporaryDirectory() as scratch:
        (Path(scratch) / "lab").mkdir()
        return capture.capture(Path(scratch) / "lab", Path(scratch) / "out")["limits"]


_MANIFEST_KEYS = frozenset({"format", "captureScriptSha256", "filesVisited", "records", "boundAttempts",
                            "unboundAttempts", "reportsWithoutRegistration", "refused", "skipped", "dropsByField",
                            "dropsTotal", "limits", "executionAuthorization"})


def _manifest(contents: dict[str, bytes], records: list[dict]) -> tuple[dict, bytes]:
    raw = contents.get(capture.MANIFEST_NAME)
    try:
        value = json.loads(raw) if raw is not None else None
    except (ValueError, RecursionError):
        value = None
    try:  # the bytes must be exactly what the capture writes (kills duplicate keys, spacing, a missing newline)
        canonical = value is not None and raw == capture._canon(value) + b"\n"
    except (ValueError, RecursionError, TypeError):
        canonical = False
    if not canonical:
        raise ImportRefused("manifest-invalid")
    kinds = dict(sorted(Counter(r["kind"] for r in records).items()))
    ints = ("filesVisited", "boundAttempts", "unboundAttempts", "reportsWithoutRegistration", "dropsTotal")
    ok = (type(value) is dict and set(value) == _MANIFEST_KEYS and value["format"] == capture.MANIFEST_FORMAT
          and type(value["captureScriptSha256"]) is str and capture._hex(value["captureScriptSha256"])
          and all(type(value[k]) is int and value[k] >= 0 for k in ints)
          and _counts(value["records"], capture.KINDS) and _counts(value["refused"])
          and _names(value["skipped"]) and _names(value["dropsByField"])
          and value["limits"] == _capture_limits()
          and value["executionAuthorization"] is False and value["refused"] == {}
          and value["records"] == kinds
          and all(value[k] == v for k, v in capture._bound_counts(records).items()))
    if not ok:
        raise ImportRefused("manifest-invalid")
    return value, raw


def _own_operator() -> tuple[str, ...]:
    """Strings that must not appear in the records: account, home, full name (GECOS) and host name (and its label)."""
    entry = pwd.getpwuid(os.getuid())
    full = entry.pw_gecos.split(",")[0].strip()
    host = socket.gethostname()
    return (entry.pw_name, entry.pw_dir, full if len(full) >= 3 else "", host if len(host) >= 3 else "",
            host.split(".")[0] if len(host.split(".")[0]) >= 3 else "")


def import_records(attempt: str, *, published=PUBLISHED, lab_account=LAB_ACCOUNT, root=ROOT, lab_uid=None,
                   operator=None) -> dict:
    """Validate ``<published>/records-<attempt>`` and copy it to the dated evidence directory; return counts only."""
    root = Path(root)
    match = _ATTEMPT.fullmatch(attempt) if isinstance(attempt, str) else None
    try:
        day = datetime.strptime(match[1], "%Y%m%d") if match else None
    except ValueError:
        day = None
    if match is None or day is None:
        raise ImportRefused("attempt-invalid")
    if lab_uid is None:
        try:
            lab_uid = pwd.getpwnam(lab_account).pw_uid
        except KeyError:
            raise ImportRefused("lab-account-unknown") from None
    contents = _load(Path(published) / f"records-{attempt}", lab_uid)
    records = _records(contents)
    manifest, manifest_bytes = _manifest(contents, records)
    try:
        script_sha = sha256((root / "scripts" / "har_otel_capture.py").read_bytes()).hexdigest()
    except OSError:
        raise ImportRefused("capture-script-drift") from None
    if manifest.get("captureScriptSha256") != script_sha:
        raise ImportRefused("capture-script-drift")
    needles = [n.encode() for n in (operator if operator is not None else _own_operator()) if n]
    if any(needle in data for data in contents.values() for needle in needles):
        raise ImportRefused("personal-data-found")
    parent = root / EVIDENCE
    destination = parent / f"real-records-{match[1]}"
    if destination.exists() or destination.is_symlink():
        raise ImportRefused("destination-exists")
    if not parent.is_dir():
        raise ImportRefused("destination-parent-missing")
    stage = Path(tempfile.mkdtemp(prefix=".real-records-", dir=parent))
    try:
        for file_name, data in contents.items():
            target = stage / file_name
            target.write_bytes(data)
            os.chmod(target, 0o644)
        os.chmod(stage, 0o755)
        staged = _load(stage, os.getuid())  # the staged copy is read once and validated in full, manifest included
        if staged != contents or _records(staged) != records or _manifest(staged, records)[1] != manifest_bytes:
            raise ImportRefused("copy-invalid")
        # Residual window: ``os.rename`` replaces an empty directory on macOS, so a destination created between
        # this check and the rename by another process of the operator could be replaced; the inode check below
        # at least proves the destination now is the staged tree. The operator's own checkout is the only writer.
        if os.path.lexists(destination):
            raise ImportRefused("destination-exists")
        inode = os.stat(stage).st_ino
        os.rename(stage, destination)
        if os.stat(destination).st_ino != inode:
            raise ImportRefused("copy-invalid")
    except (capture.CaptureError, OSError):
        shutil.rmtree(stage, ignore_errors=True)
        raise ImportRefused("copy-invalid") from None
    except ImportRefused as exc:
        shutil.rmtree(stage, ignore_errors=True)
        raise ImportRefused("copy-invalid" if exc.code == "source-unsafe" else exc.code) from None
    return {"destination": str(EVIDENCE / destination.name), "records": manifest["records"],
            "boundAttempts": manifest["boundAttempts"], "unboundAttempts": manifest["unboundAttempts"],
            "manifestSha256": sha256(manifest_bytes).hexdigest(), "executionAuthorization": False}


def main(argv=None, *, root=ROOT, lab_uid=None, operator=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--attempt", required=True, help="the label of the H1 run, h1-YYYYMMDDx")
    parser.add_argument("--published", default=PUBLISHED, help="the lab's published directory")
    parser.add_argument("--lab-account", default=LAB_ACCOUNT)
    args = parser.parse_args(argv)
    try:
        result = import_records(args.attempt, published=args.published, lab_account=args.lab_account, root=root,
                                lab_uid=lab_uid, operator=operator)
    except ImportRefused as exc:
        print(json.dumps({"verdict": "refused", "reasons": [exc.code], "executionAuthorization": False}, indent=None))
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
