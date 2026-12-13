#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-086 T016 (REQ-011 / SC-012): owner-run, offline capture and metadata-only redaction.

Reads a laboratory root (SPEC-048 journals, SPEC-048 observations, SPEC-049 registrations and
reports, SPEC-082 trial records produced by real native attempts) and writes a directory of
redacted converter-input records for the registered H1 measurement
(``scripts/har_otel_h1.py --records DIR``). Nothing is sent, nothing in the input root is
changed, and the script never prints a record value: only counts, field names and hashes.

Redaction is by allowlist. Each output record keeps only identities (attempt ids, hashes),
times, outcome classes and counts. Every other field (prompts, messages, tool names and
arguments, paths, user, host and repository names, reservation ids, free text) is dropped
and counted per field name. Each output record carries the SHA-256 of the source file
(``sourceSha256``) and its own hash (``recordSha256``).

Refusals (counted by reason, never by name): symlinks, non-regular files, files over the
SPEC-048 record bound, and an output directory inside the input root. Exit codes: 0 ok,
2 refusal or invalid arguments.

    python3 scripts/har_otel_capture.py --lab-root DIR --out DIR
"""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
import sys
from typing import Any, Mapping, Sequence

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent_braid import harness_journal as journal  # noqa: E402
from agent_braid import harness_observation as observation  # noqa: E402
from agent_braid import harness_otel as otel  # noqa: E402
from agent_braid.harness_evaluation import ARMS, REGISTRATION_FORMAT, REPORT_FORMAT  # noqa: E402
from agent_braid.harness_records import MAX_RECORD_BYTES  # noqa: E402
from agent_braid.harness_trials import validate_trial  # noqa: E402
from agent_braid.harness_task_corpus import CorpusError  # noqa: E402
from agent_braid.system_one import InvalidDecision, canonical, parse_json  # noqa: E402

RECORD_FORMAT = "braid-har-redacted-record/v0.1"
MANIFEST_FORMAT = "braid-har-capture-manifest/v0.1"
MANIFEST_NAME = "manifest.json"
TRIAL_FORMAT = "braid-harness-trial-record/v0.1"
MAX_FILES = 5000   # directory entries visited in one run
MAX_DEPTH = 8
KINDS = ("journal-start", "journal-end", "observation", "registration", "report", "trial")

# The allowlist of source keys per kind. Anything else is dropped and counted by name.
_ALLOW: Mapping[str, Any] = {
    "journal-start": frozenset({"attemptId", "manifestSha256", "at"}),
    "journal-end": frozenset({"attemptId", "kind", "at", "state"}),
    "report-row": frozenset({"attemptId", "arm", "outcome"}),
    "trial-attempt": frozenset({"attempt", "outcome", "infraSubclass", "startedAt", "elapsedSeconds"}),
}
# Source keys consumed into derived counts or identities (not dropped, never copied as values).
_CONSUMED = {
    "observation": frozenset({"format", "attemptId", "terminal", "events", "loss"}),
    "registration": frozenset({"format", "profileSha256", "arms"}),
    "report": frozenset({"format", "registrationSha256", "rows"}),
    "trial": frozenset({"format", "attempts"}),
    "journal-start": frozenset({"format"}),
    "journal-end": frozenset({"format"}),
}

_HEX = re.compile(r"[0-9a-f]{64}\Z")
_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,63}\Z")
_SAFE_KEY = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,39}\Z")
_STARTED = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z\Z")
_JOURNAL_NAME = journal._NAME


class CaptureError(ValueError):
    """Sanitized refusal carrying a fixed reason code only."""

    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(reason)


# --- strict shape of an output record (shared with the H1 reader) ---------------------------


def _hex(value: Any) -> bool:
    return type(value) is str and _HEX.match(value) is not None


def _nat(value: Any) -> bool:
    return type(value) is int and value >= 0


def _id(value: Any) -> bool:
    return type(value) is str and _ID.match(value) is not None


def _keys(value: Any, names: Sequence[str]) -> bool:
    return type(value) is dict and set(value) == set(names)


def _fields_ok(kind: str, f: Any) -> bool:
    if kind == "journal-start":
        return _keys(f, ("attemptId", "manifestSha256", "at")) and _id(f["attemptId"]) \
            and _hex(f["manifestSha256"]) and _nat(f["at"])
    if kind == "journal-end":
        return _keys(f, ("attemptId", "endKind", "at", "state")) and _id(f["attemptId"]) \
            and f["endKind"] in ("terminal", "reconciled") and _nat(f["at"]) \
            and f["state"] in otel.TERMINALS
    if kind == "observation":
        loss = f.get("loss") if type(f) is dict else None
        return _keys(f, ("attemptId", "terminal", "toolEventCount", "loss")) and _id(f["attemptId"]) \
            and f["terminal"] in otel.TERMINALS and _nat(f["toolEventCount"]) \
            and _keys(loss, ("missingSeqCount", "duplicateSeqCount", "transportErrorCount",
                             "malformedEvents")) and all(_nat(v) for v in loss.values())
    if kind == "registration":
        return _keys(f, ("profileSha256", "arms")) and _hex(f["profileSha256"]) \
            and type(f["arms"]) is dict and len(f["arms"]) > 0 \
            and all(k in ARMS and _hex(v) for k, v in f["arms"].items())
    if kind == "report":
        rows = f.get("rows") if type(f) is dict else None
        return _keys(f, ("registrationSha256", "rows")) and _hex(f["registrationSha256"]) \
            and type(rows) is list and all(
                _keys(r, ("attemptId", "arm", "outcome")) and (r["attemptId"] is None or _id(r["attemptId"]))
                and r["arm"] in ARMS and r["outcome"] in otel.EVALUATION_OUTCOMES for r in rows)
    if kind == "trial":
        attempts = f.get("attempts") if type(f) is dict else None
        return _keys(f, ("attempts",)) and type(attempts) is list and all(
            _keys(a, ("attempt", "outcome", "infraSubclass", "startedAt", "elapsedSeconds"))
            and type(a["attempt"]) is int and 1 <= a["attempt"] <= 3 and a["outcome"] in otel.TRIAL_OUTCOMES
            and (a["infraSubclass"] == "not-applicable" or a["infraSubclass"] in otel.INFRA_SUBCLASSES)
            and type(a["startedAt"]) is str and _STARTED.match(a["startedAt"]) is not None
            and (a["elapsedSeconds"] is None or (type(a["elapsedSeconds"]) in (int, float)
                                                 and 0 <= a["elapsedSeconds"] < 10**9))
            for a in attempts)
    return False


def record_hash(record: Mapping[str, Any]) -> str:
    body = {k: v for k, v in record.items() if k != "recordSha256"}
    return sha256(_canon(body)).hexdigest()


def _canon(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode()


def validate_record(record: Any) -> None:
    """Refuse a record that is not exactly an allowlisted, hash-bound output record."""
    ok = (type(record) is dict
          and set(record) == {"format", "kind", "sourceSha256", "fields", "executionAuthorization",
                              "recordSha256"}
          and record["format"] == RECORD_FORMAT and record["kind"] in KINDS
          and _hex(record["sourceSha256"]) and record["executionAuthorization"] is False
          and _fields_ok(record["kind"], record["fields"]) and record.get("recordSha256") == record_hash(record))
    if not ok:
        raise CaptureError("invalid-record")


def read_records(directory: Path) -> list[dict]:
    """Read and validate every record of a capture directory; any irregularity refuses."""
    root = Path(directory)
    if root.is_symlink() or not root.is_dir():
        raise CaptureError("records-directory-unsafe")
    records = []
    for entry in sorted(os.scandir(root), key=lambda e: e.name):
        if entry.name == MANIFEST_NAME:
            continue
        data = _read_regular(Path(entry.path), MAX_RECORD_BYTES)
        try:
            record = json.loads(data)
        except ValueError:
            raise CaptureError("invalid-record") from None
        validate_record(record)
        if entry.name != f"{record['kind']}-{record['sourceSha256']}.json" or data != _canon(record) + b"\n":
            raise CaptureError("invalid-record")
        records.append(record)
    return records


# --- safe reading ---------------------------------------------------------------------------


def _read_regular(path: Path, limit: int) -> bytes:
    """Bounded read of one regular, non-symlink file."""
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        raise CaptureError("unreadable") from None
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode):
            raise CaptureError("not-regular")
        if info.st_size > limit:
            raise CaptureError("oversize")
        with os.fdopen(descriptor, "rb", closefd=False) as stream:
            data = stream.read(limit + 1)
    finally:
        os.close(descriptor)
    if len(data) > limit:
        raise CaptureError("oversize")
    return data


def _walk(root: Path, refused: Counter) -> list[Path]:
    """Regular files under ``root``; symlinks, special files and oversize files are refused."""
    found: list[Path] = []
    visited = 0
    stack = [(root, 0)]
    while stack:
        directory, depth = stack.pop()
        if depth > MAX_DEPTH:
            raise CaptureError("too-deep")
        with os.scandir(directory) as entries:
            for entry in sorted(entries, key=lambda e: e.name):
                visited += 1
                if visited > MAX_FILES:
                    raise CaptureError("too-many-entries")
                if entry.is_symlink():
                    refused["symlink"] += 1
                elif entry.is_dir(follow_symlinks=False):
                    stack.append((Path(entry.path), depth + 1))
                elif not entry.is_file(follow_symlinks=False):
                    refused["not-regular"] += 1
                elif entry.stat(follow_symlinks=False).st_size > MAX_RECORD_BYTES:
                    refused["oversize"] += 1
                else:
                    found.append(Path(entry.path))
    return found


# --- redaction ------------------------------------------------------------------------------


def _name(key: Any) -> str:
    """A field name that is safe to print; anything else is bucketed, never echoed."""
    return key if type(key) is str and _SAFE_KEY.match(key) else "<unsafe-key>"


def _drop(drops: Counter, label: str, source: Mapping[str, Any], used: Any) -> None:
    for key in source:
        if key not in used:
            drops[f"{label}.{_name(key)}"] += 1


class _Either:
    def __init__(self, *sets: Any):
        self.sets = sets

    def __contains__(self, key: Any) -> bool:
        return any(key in s for s in self.sets)


def _keep(source: Mapping[str, Any], allow: Any) -> dict:
    return {key: value for key, value in source.items() if key in allow}


def _envelope(kind: str, source_sha: str, fields: dict) -> dict:
    record = {"format": RECORD_FORMAT, "kind": kind, "sourceSha256": source_sha, "fields": fields,
              "executionAuthorization": False}
    record["recordSha256"] = record_hash(record)
    return record


def _journal(name: str, value: dict, raw: bytes, drops: Counter) -> list[dict]:
    match = _JOURNAL_NAME.fullmatch(name)
    if match is None:
        raise CaptureError("not-a-record")
    attempt_id, part = match[1], match[2]
    journal._validate_record(part, value, attempt_id)
    kind = value["kind"]
    if kind == "checkpoint":
        return []  # converter ignores checkpoints; the record is not captured
    label = "journal-start" if kind == "start" else "journal-end"
    fields = _keep(value, _ALLOW[label])
    if kind != "start":
        fields["endKind"] = fields.pop("kind", None)
    _drop(drops, label, value, _Either(_ALLOW[label], _CONSUMED[label]))
    return [_envelope(label, sha256(raw).hexdigest(), fields)]


def _observation(value: dict, raw: bytes, drops: Counter) -> list[dict]:
    observation._validate_record(value)
    events = value["events"]
    loss = value["loss"]
    for item in events:
        _drop(drops, "observation.events[]", item, {"kind"})
    fields = {"attemptId": value["attemptId"], "terminal": value["terminal"],
              "toolEventCount": sum(1 for e in events if e.get("kind") == "tool"),
              "loss": {"missingSeqCount": len(loss["missingSeq"]), "duplicateSeqCount": len(loss["duplicateSeq"]),
                       "transportErrorCount": len(loss["transportErrors"]),
                       "malformedEvents": loss["malformedEvents"]}}
    _drop(drops, "observation", value, _CONSUMED["observation"])
    return [_envelope("observation", sha256(raw).hexdigest(), fields)]


def _registration(value: dict, raw: bytes, drops: Counter) -> list[dict]:
    if raw != canonical(value):
        raise CaptureError("registration-not-canonical")
    arms = value["arms"]
    if type(arms) is not dict:
        raise CaptureError("invalid-record")
    fields = {"profileSha256": value["profileSha256"],
              "arms": {arm: item["candidateSha256"] for arm, item in arms.items()}}
    for item in arms.values():
        _drop(drops, "registration.arms[]", item, {"candidateSha256"})
    _drop(drops, "registration", value, _CONSUMED["registration"])
    return [_envelope("registration", sha256(raw).hexdigest(), fields)]


def _report(value: dict, raw: bytes, drops: Counter) -> list[dict]:
    rows = value["rows"]
    if type(rows) is not list or not all(type(r) is dict for r in rows):
        raise CaptureError("invalid-record")
    kept = []
    for row in rows:
        kept.append(_keep(row, _ALLOW["report-row"]))
        _drop(drops, "report.rows[]", row, _ALLOW["report-row"])
    fields = {"registrationSha256": value["registrationSha256"], "rows": kept}
    _drop(drops, "report", value, _CONSUMED["report"])
    return [_envelope("report", sha256(raw).hexdigest(), fields)]


def _trial(value: dict, raw: bytes, drops: Counter) -> list[dict]:
    try:
        validate_trial(value)
    except CorpusError:
        raise CaptureError("invalid-record") from None
    kept = []
    for item in value["attempts"]:
        kept.append(_keep(item, _ALLOW["trial-attempt"]))
        _drop(drops, "trial.attempts[]", item, _ALLOW["trial-attempt"])
    _drop(drops, "trial", value, _CONSUMED["trial"])
    return [_envelope("trial", sha256(raw).hexdigest(), {"attempts": kept})]


def _classify(path: Path, raw: bytes, drops: Counter) -> list[dict]:
    if path.suffix != ".json":
        raise CaptureError("not-a-record")
    try:
        value = parse_json(raw)
    except InvalidDecision:
        raise CaptureError("not-a-record") from None
    if type(value) is not dict:
        raise CaptureError("not-a-record")
    form = value.get("format")
    try:
        if form == journal.FORMAT:
            return _journal(path.name, value, raw, drops)
        if form == observation.FORMAT:
            return _observation(value, raw, drops)
        if form == REGISTRATION_FORMAT:
            return _registration(value, raw, drops)
        if form == REPORT_FORMAT:
            return _report(value, raw, drops)
        if form == TRIAL_FORMAT:
            return _trial(value, raw, drops)
    except (journal.JournalError, observation.ObservationError, KeyError, TypeError, AttributeError):
        raise CaptureError("invalid-record") from None
    raise CaptureError("not-a-record")


# --- run ------------------------------------------------------------------------------------


def _inside(child: Path, parent: Path) -> bool:
    return child == parent or parent in child.parents


def _check_paths(lab: Path, out: Path) -> tuple[Path, Path]:
    if not lab.is_dir() or lab.is_symlink():
        raise CaptureError("lab-root-unsafe")
    real_lab, real_out = lab.resolve(), out.resolve()
    if _inside(real_out, real_lab) or _inside(real_lab, real_out):
        raise CaptureError("output-overlaps-input")
    if out.is_symlink() or (out.exists() and (not out.is_dir() or any(out.iterdir()))):
        raise CaptureError("output-unsafe")
    if not real_out.parent.is_dir():
        raise CaptureError("output-unsafe")
    return real_lab, real_out


def _bound_counts(records: Sequence[dict]) -> dict:
    starts = {r["fields"]["attemptId"] for r in records if r["kind"] == "journal-start"}
    registrations = {r["sourceSha256"] for r in records if r["kind"] == "registration"}
    bound = set()
    for r in records:
        if r["kind"] == "report" and r["fields"]["registrationSha256"] in registrations:
            bound |= {row["attemptId"] for row in r["fields"]["rows"]
                      if row["outcome"] != "not-attempted" and row["attemptId"] in starts}
    return {"boundAttempts": len(bound), "unboundAttempts": len(starts) - len(bound),
            "reportsWithoutRegistration": sum(1 for r in records if r["kind"] == "report"
                                              and r["fields"]["registrationSha256"] not in registrations)}


def capture(lab_root: Path, out_dir: Path) -> dict:
    """Redact ``lab_root`` into ``out_dir``; return the counts-only manifest."""
    lab, out = _check_paths(Path(lab_root), Path(out_dir))
    refused: Counter = Counter()
    skipped: Counter = Counter()
    drops: Counter = Counter()
    records: dict[tuple[str, str], dict] = {}
    seen_attempt: set[tuple[str, str]] = set()
    files = _walk(lab, refused)
    for path in files:
        try:
            raw = _read_regular(path, MAX_RECORD_BYTES)
            produced = _classify(path, raw, drops)
        except CaptureError as exc:
            if exc.reason in ("not-regular", "oversize"):
                refused[exc.reason] += 1
            else:
                skipped[exc.reason] += 1
            continue
        for record in produced:
            key = (record["kind"], record["sourceSha256"])
            attempt = record["fields"].get("attemptId")
            once = (record["kind"], attempt) if attempt and record["kind"].startswith(
                ("journal", "observation")) else None
            if key in records or (once is not None and once in seen_attempt):
                skipped["duplicate"] += 1
                continue
            records[key] = record
            if once is not None:
                seen_attempt.add(once)
    ordered = sorted(records.values(), key=lambda r: (r["kind"], r["sourceSha256"]))
    for record in ordered:
        validate_record(record)  # self-audit before anything is written
    out.mkdir(mode=0o700, exist_ok=True)
    for record in ordered:
        data = _canon(record) + b"\n"
        name = out / f"{record['kind']}-{record['sourceSha256']}.json"
        descriptor = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
    manifest = {
        "format": MANIFEST_FORMAT, "captureScriptSha256": sha256(Path(__file__).read_bytes()).hexdigest(),
        "filesVisited": len(files) + sum(refused.values()),
        "records": dict(sorted(Counter(r["kind"] for r in ordered).items())),
        **_bound_counts(ordered),
        "refused": dict(sorted(refused.items())), "skipped": dict(sorted(skipped.items())),
        "dropsByField": dict(sorted(drops.items())), "dropsTotal": sum(drops.values()),
        "limits": ["counts and field names only; no value is printed or written to this manifest",
                   "a hash binds bytes, not authenticity; the script cannot tell real from synthetic records",
                   "synthetic only unless the owner ran it on records of real native attempts"],
        "executionAuthorization": False}
    (out / MANIFEST_NAME).write_bytes(_canon(manifest) + b"\n")
    return manifest


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--lab-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        manifest = capture(args.lab_root, args.out)
    except CaptureError as exc:
        print(json.dumps({"refused": exc.reason, "executionAuthorization": False}))
        return 2
    except OSError:
        print(json.dumps({"refused": "io-error", "executionAuthorization": False}))
        return 2
    print(json.dumps(manifest, indent=2, sort_keys=True))
    return 2 if manifest["refused"] else 0  # refused files are never captured; the owner must look


if __name__ == "__main__":
    raise SystemExit(main())
