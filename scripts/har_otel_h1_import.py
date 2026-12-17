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
3. ``record-invalid:<reason>``: ``har_otel_capture.read_records`` accepts every record (allowlisted shape, canonical
   bytes, ``recordSha256``);
4. ``manifest-invalid``: ``manifest.json`` has the capture format, ``executionAuthorization`` false, no refused file,
   and counts equal to those of the records read;
5. ``capture-script-drift``: its ``captureScriptSha256`` is the one of this checkout's capture script;
6. ``personal-data-found``: no byte of the source holds the operator's account name or home directory
   (the automated form of step B.3 of the owner packet);
7. ``destination-exists``: the destination is never overwritten.

The copy is staged in a temporary sibling, renamed into place and read back with ``read_records``. Fewer than 20 bound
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


def _source(published: Path, attempt: str, uid: int) -> tuple[Path, list[Path]]:
    source = Path(published) / f"records-{attempt}"
    try:
        if not _closed(os.lstat(source), stat.S_ISDIR, uid):
            raise ImportRefused("source-unsafe")
        names = sorted(os.listdir(source))
        if len(names) > MAX_ENTRIES:
            raise ImportRefused("source-unsafe")
        files = [source / name for name in names]
        if not all(_closed(os.lstat(path), stat.S_ISREG, uid) for path in files):
            raise ImportRefused("source-unsafe")
    except OSError:
        raise ImportRefused("source-unsafe") from None
    return source, files


def _manifest(source: Path, records: list[dict]) -> tuple[dict, bytes]:
    try:
        raw = capture._read_regular(source / capture.MANIFEST_NAME, MAX_MANIFEST_BYTES)
        value = json.loads(raw)
    except (capture.CaptureError, OSError, ValueError):
        raise ImportRefused("manifest-invalid") from None
    kinds = dict(sorted(Counter(r["kind"] for r in records).items()))
    if not (type(value) is dict and value.get("format") == capture.MANIFEST_FORMAT
            and value.get("executionAuthorization") is False and value.get("refused") == {}
            and value.get("records") == kinds
            and all(value.get(k) == v for k, v in capture._bound_counts(records).items())):
        raise ImportRefused("manifest-invalid")
    return value, raw


def _own_operator() -> tuple[str, str]:
    entry = pwd.getpwuid(os.getuid())
    return entry.pw_name, entry.pw_dir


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
    source, files = _source(Path(published), attempt, lab_uid)
    try:
        records = capture.read_records(source)
    except capture.CaptureError as exc:
        raise ImportRefused(f"record-invalid:{exc.reason}") from None
    except OSError:
        raise ImportRefused("source-unsafe") from None
    manifest, manifest_bytes = _manifest(source, records)
    try:
        script_sha = sha256((root / "scripts" / "har_otel_capture.py").read_bytes()).hexdigest()
    except OSError:
        raise ImportRefused("capture-script-drift") from None
    if manifest.get("captureScriptSha256") != script_sha:
        raise ImportRefused("capture-script-drift")
    name, home = operator if operator is not None else _own_operator()
    needles = [n.encode() for n in (name, home) if n]
    try:
        contents = {path.name: path.read_bytes() for path in files}
    except OSError:
        raise ImportRefused("source-unsafe") from None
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
        if capture.read_records(stage) != records:
            raise ImportRefused("copy-invalid")
        if destination.exists() or destination.is_symlink():
            raise ImportRefused("destination-exists")
        os.rename(stage, destination)
    except (capture.CaptureError, OSError):
        shutil.rmtree(stage, ignore_errors=True)
        raise ImportRefused("copy-invalid") from None
    except ImportRefused:
        shutil.rmtree(stage, ignore_errors=True)
        raise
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
