# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-086 T007: private span store, derivation consent, retention and purge.

Spans are written only by ``agent-braid trace derive``: running that command is the
explicit local mode and its consent (REQ-005 as amended 2026-11-30, OD-2). Nothing else
writes here: no other harness command, no ``--telemetry local`` flag, no ``OTEL_*``
variable (never read) and no skill. The store sits beside the SPEC-047 store, never inside
it, and reuses its safety controls (OD-1): canonical path outside any repository, no
symlinks or hard links, owned 0700 directory and 0600 files, the SPEC-047 size bounds, and
thirty UTC dates kept on write. Purge removes every local span file; exported copies are
not recalled. Every result keeps ``executionAuthorization: false``.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import date, timedelta
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import secrets
import stat
import time
from typing import Any, Callable, Iterator, Sequence

from . import __version__, harness_otel as otel, tooling_telemetry
from .harness_evaluation import REGISTRATION_FORMAT, REPORT_FORMAT
from .harness_journal import JournalError, _load, _open_root
from .harness_observation import ObservationError, _validate_record as _validate_observation
from .harness_records import MAX_RECORD_BYTES
from .harness_task_corpus import CorpusError
from .harness_trials import validate_trial
from .system_one import InvalidDecision, canonical, parse_json

# OD-1: the SPEC-047 bounds, so the two stores share one set of safety limits.
MAX_FILE_BYTES = tooling_telemetry.MAX_BATCH_BYTES
MAX_STORE_BYTES = tooling_telemetry.MAX_BYTES
MAX_FILES = tooling_telemetry.MAX_BATCHES
RETENTION_DAYS = 30
LOCK_WAIT_SECONDS = tooling_telemetry.LOCK_WAIT_SECONDS
LOCK_NAME = "store.lock"
_NAME = re.compile(r"([0-9]{4}-[0-9]{2}-[0-9]{2})-([0-9a-f]{64})\.(otlp\.json|exported)\Z")
SPAN_SUFFIX, EXPORTED_SUFFIX = ".otlp.json", ".exported"  # an empty marker: sent and acknowledged
_TEMP = re.compile(r"\.tmp-[0-9a-f]{32}\Z")
LIMITS = [
    "spans are derived offline from harness records by `trace derive` only; no other "
    "command, flag, environment variable or skill writes them",
    "purge removes local span files only; exported copies cannot be recalled",
    "files are kept for thirty UTC dates from the day they were derived",
]


class StoreError(ValueError):
    """Sanitized refusal carrying a fixed reason code only."""

    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(reason)


class DerivationLoss(StoreError):
    """The conversion succeeded but its span file was not stored; ``spans`` were lost."""

    def __init__(self, reason: str, spans: int):
        super().__init__(reason)
        self.loss = {"spans": spans, "files": 1}


class ExportStopped(StoreError):
    """An export pass stopped; ``sent`` files were acknowledged and ``pending`` remain."""

    def __init__(self, reason: str, sent: int, pending: int):
        super().__init__(reason)
        self.counts = {"sent": sent, "pending": pending}


def default_directory() -> Path:
    """Beside the SPEC-047 store (``.../agent-braid/telemetry``), never inside it."""
    try:
        return tooling_telemetry.default_directory().parent / "otel-spans"
    except ValueError:  # an AGENT_BRAID_HOME that names no absolute path
        raise StoreError("store-unsafe") from None


def _today() -> date:
    return tooling_telemetry.today()


def _safe(path: Path, *, directory: bool = False) -> Path:
    try:
        return tooling_telemetry._path(path, directory=directory)
    except (ValueError, OSError):
        raise StoreError("store-unsafe") from None


def _day(name: str) -> date | None:
    match = _NAME.fullmatch(name)
    if match is None:
        return None
    try:
        return date.fromisoformat(match[1])
    except ValueError:
        return None


def _is_span(path: Path) -> bool:
    return path.name.endswith(SPAN_SUFFIX)


def _marker(path: Path) -> Path:
    return path.with_name(path.name[: -len(SPAN_SUFFIX)] + EXPORTED_SUFFIX)


def _fsync_directory(root: Path) -> bool:
    try:
        directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    except OSError:
        return False
    return True


def _expired(day: date, today: date) -> bool:
    return not today - timedelta(days=RETENTION_DAYS - 1) <= day <= today


def _read(path: Path, limit: int, reason: str) -> bytes:
    """Bounded read of one regular, non-symlink file; ``reason`` names an oversize refusal."""
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode):
            raise StoreError("store-unsafe" if reason == "store-unsafe" else "input-unreadable")
        if info.st_size > limit:
            raise StoreError(reason)
        with os.fdopen(descriptor, "rb", closefd=False) as stream:
            data = stream.read(limit + 1)
    finally:
        os.close(descriptor)
    if len(data) > limit:
        raise StoreError(reason)
    return data


def _dropped(data: bytes) -> int:
    """The resource ``agent_braid.otel.dropped_count`` of a span file, 0 when absent."""
    for group in json.loads(data)["resourceSpans"]:
        for item in group["resource"]["attributes"]:
            if item["key"] == "agent_braid.otel.dropped_count":
                return int(item["value"]["intValue"])
    return 0


class SpanStore:
    """Private local store of derived OTLP JSON span files."""

    def __init__(self, directory: Path | None = None):
        self.directory = directory if directory is not None else default_directory()

    def _entries(self, root: Path) -> list[tuple[Path, date | None]]:
        """Checked temp and span files (the lock file is skipped); any other name refuses."""
        try:
            names = sorted(p.name for p in root.iterdir())
        except OSError:
            raise StoreError("store-unavailable") from None
        if len(names) > 2 * MAX_FILES + 2:  # a span file and its marker each, lock, one temp
            raise StoreError("store-full")
        entries = []
        for name in names:
            day = _day(name)
            if name == LOCK_NAME:
                _safe(root / name)
                continue
            if day is None and _TEMP.fullmatch(name) is None:
                raise StoreError("store-unsafe")
            entries.append((_safe(root / name), day))
        return entries

    @contextmanager
    def _locked(self) -> Iterator[Path]:
        import fcntl  # POSIX only; the store fails closed elsewhere.
        root = _safe(self.directory, directory=True)
        try:
            root.parent.mkdir(parents=True, mode=0o700, exist_ok=True)  # it can be the plugin home, which must be private
            root.mkdir(mode=0o700, exist_ok=True)
        except OSError:
            raise StoreError("store-unavailable") from None
        root = _safe(root, directory=True)
        try:
            descriptor = os.open(root / LOCK_NAME, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        except OSError:
            raise StoreError("store-unavailable") from None
        try:
            _safe(root / LOCK_NAME)
            deadline = time.monotonic() + LOCK_WAIT_SECONDS
            while True:
                try:
                    fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        raise StoreError("store-busy") from None
                    time.sleep(0.001)
                except OSError:  # e.g. ENOLCK on a network file system: a counted loss
                    raise StoreError("store-unavailable") from None
            yield root
        finally:
            os.close(descriptor)

    def write(self, data: bytes) -> dict:
        """Store one checked span file; apply retention first. Identical bytes are kept once."""
        if len(data) > MAX_FILE_BYTES:
            raise StoreError("span-file-too-large")
        try:
            otel.check_file(data)
        except otel.OtelError:
            raise StoreError("invalid-span-file") from None
        today = _today()
        with self._locked() as root:
            expired, kept_bytes, kept = 0, 0, 0
            try:
                for path, day in self._entries(root):
                    if day is None or _expired(day, today):
                        path.unlink()  # a temp file left by an interrupted write, or expired
                        expired += day is not None and _is_span(path)
                    elif _is_span(path):
                        kept_bytes += path.stat().st_size
                        kept += 1
            except OSError:
                raise StoreError("store-unavailable") from None
            name = f"{today.isoformat()}-{sha256(data).hexdigest()}.otlp.json"
            target = root / name
            result = {"file": name, "created": False, "expiredRemoved": expired}
            if target.exists():
                _safe(target)
                return result
            if kept >= MAX_FILES or kept_bytes + len(data) > MAX_STORE_BYTES:
                raise StoreError("store-full")
            temp = root / f".tmp-{secrets.token_hex(16)}"
            try:
                descriptor = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
                try:
                    view = memoryview(data)
                    while view:
                        view = view[os.write(descriptor, view):]
                    os.fsync(descriptor)
                finally:
                    os.close(descriptor)
                os.rename(temp, target)
            except OSError:
                try:
                    temp.unlink()
                except OSError:
                    pass
                raise StoreError("store-write-failed") from None
            # The file is in the store from here on; a failed directory fsync only weakens
            # its durability across a crash, so it is reported, not counted as a loss.
            result.update(created=True, durable=_fsync_directory(root))
            return result

    def summary(self) -> dict:
        """Read-only counts: no directory, lock or file is created, changed or removed."""
        root = _safe(self.directory, directory=True)
        if not root.exists():
            return {"present": False, "files": 0, "bytes": 0, "filesPerDay": {},
                    "expiredFiles": 0, "droppedAttributes": 0, "exportedFiles": 0,
                    "pendingExportFiles": 0}
        today, per_day, size, expired, dropped = _today(), {}, 0, 0, 0
        entries = self._entries(root)
        markers = {path.name for path, _ in entries if path.name.endswith(EXPORTED_SUFFIX)}
        exported = 0
        for path, day in entries:
            if day is None or not _is_span(path):
                continue
            exported += _marker(path).name in markers
            try:
                data = _read(path, MAX_FILE_BYTES, "store-unsafe")
            except OSError:
                raise StoreError("store-unavailable") from None
            try:
                otel.check_file(data)
                dropped += _dropped(data)
            except (ValueError, KeyError, TypeError):  # OtelError is a ValueError
                raise StoreError("store-unsafe") from None
            size += len(data)
            per_day[day.isoformat()] = per_day.get(day.isoformat(), 0) + 1
            expired += _expired(day, today)
        return {"present": True, "files": sum(per_day.values()), "bytes": size,
                "filesPerDay": dict(sorted(per_day.items())), "expiredFiles": expired,
                "droppedAttributes": dropped, "exportedFiles": exported,
                "pendingExportFiles": sum(per_day.values()) - exported}

    def export(self, send: Callable[[bytes], None]) -> dict:
        """Offer each pending span file to ``send`` once, oldest name first.

        ``send`` returns only after a success response; any ``StoreError`` it raises leaves
        that file pending and stops the pass. A success writes the file's marker, so the file
        is never resent; a retry of a pending file sends the same bytes and span ids.
        """
        if not _safe(self.directory, directory=True).exists():
            return {"sent": 0, "pending": 0}
        sent = 0
        with self._locked() as root:
            entries = self._entries(root)
            names = {path.name for path, _ in entries}
            pending = [path for path, day in entries
                       if day is not None and _is_span(path) and _marker(path).name not in names]
            for index, path in enumerate(pending):
                remaining = len(pending) - index
                try:
                    data = _read(path, MAX_FILE_BYTES, "store-unsafe")
                    send(data)
                except OSError:
                    _fsync_directory(root)
                    raise ExportStopped("store-unavailable", sent, remaining) from None
                except StoreError as exc:
                    _fsync_directory(root)
                    raise ExportStopped(exc.reason, sent, remaining) from None
                try:
                    os.close(os.open(_marker(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL
                                     | os.O_NOFOLLOW, 0o600))
                except OSError:
                    # Delivered but unrecorded: it stays pending and a later pass resends it
                    # (same ids; the receiver deduplicates). Reported, never hidden.
                    _fsync_directory(root)
                    raise ExportStopped("marker-write-failed", sent + 1, remaining) from None
                sent += 1
            _fsync_directory(root)
        return {"sent": sent, "pending": 0}

    def purge(self) -> dict:
        """Delete every local span file; exported copies are not removed."""
        root = _safe(self.directory, directory=True)
        removed = 0
        if root.exists():
            with self._locked() as root:
                for path, day in self._entries(root):  # every name is checked before any delete
                    try:
                        path.unlink()
                    except OSError:
                        raise StoreError("store-unavailable") from None
                    removed += day is not None and _is_span(path)
        return {"removedFiles": removed, "externalCopies": "not-removed"}


# --- derivation inputs (read-only) ----------------------------------------------------


def _json(path: Path, form: str | None = None) -> tuple[dict, bytes]:
    try:
        raw = _read(Path(path), MAX_RECORD_BYTES, "input-too-large")
    except OSError:
        raise StoreError("input-unreadable") from None
    try:
        value = parse_json(raw)
    except InvalidDecision:
        raise StoreError("invalid-input") from None
    if form is not None and value.get("format") != form:
        raise StoreError("invalid-input")
    return value, raw


def _journal_attempts(roots: Sequence[Path], observations: Sequence[Path]) -> list[otel.JournalAttempt]:
    by_attempt: dict[str, dict] = {}
    for path in observations:
        value, _ = _json(path)
        try:
            _validate_observation(value)
        except ObservationError:
            raise StoreError("invalid-input") from None
        if value["attemptId"] in by_attempt:
            raise StoreError("invalid-input")
        by_attempt[value["attemptId"]] = value
    attempts = []
    for root in roots:
        try:
            directory = _open_root(Path(root).absolute())
            try:
                loaded = _load(directory)
            finally:
                os.close(directory)
        except JournalError:
            raise StoreError("invalid-input") from None
        for attempt_id, item in sorted(loaded.items()):
            attempts.append(otel.JournalAttempt(
                attempt_id=attempt_id, start=item.start, start_sha256=sha256(item.raws[0]).hexdigest(),
                end=item.end, observation=by_attempt.pop(attempt_id, None)))
    if by_attempt:
        raise StoreError("unmatched-observation")
    return attempts


def _evaluation(report_path: Path, registration_path: Path) -> otel.Evaluation:
    report, _ = _json(report_path, REPORT_FORMAT)
    registration, raw = _json(registration_path, REGISTRATION_FORMAT)
    if raw != canonical(registration) or sha256(raw).hexdigest() != report.get("registrationSha256"):
        raise StoreError("registration-mismatch")
    try:
        arms = {arm: value["candidateSha256"] for arm, value in registration["arms"].items()}
        return otel.Evaluation(registration_sha256=report["registrationSha256"],
                               profile_sha256=registration["profileSha256"], arms=arms,
                               cells=list(report["rows"]))
    except (KeyError, TypeError, AttributeError):
        raise StoreError("invalid-input") from None


def _trial(path: Path) -> otel.TrialRecord:
    value, raw = _json(path)
    try:
        validate_trial(value)
    except CorpusError:
        raise StoreError("invalid-input") from None
    return otel.TrialRecord(record=value, sha256=sha256(raw).hexdigest())


def derive(*, journals: Sequence[Path] = (), observations: Sequence[Path] = (),
           evaluations: Sequence[tuple[Path, Path]] = (), trials: Sequence[Path] = (),
           store: SpanStore | None = None) -> dict:
    """Read harness records, convert them and write one span file to the private store.

    Source records are only read. A store failure refuses with the spans lost counted, so a
    loss is never silent (REQ-009).
    """
    if not (journals or evaluations or trials):
        raise StoreError("no-input")
    attempts = _journal_attempts(journals, observations)
    data, report = otel.convert(
        journal_attempts=attempts, evaluations=[_evaluation(r, g) for r, g in evaluations],
        trials=[_trial(t) for t in trials], service_version=__version__)
    spans = sum(report["spans"].values())
    try:
        stored = (store or SpanStore()).write(data)
    except StoreError as exc:
        raise DerivationLoss(exc.reason, spans) from None
    return {"stored": stored, "conversion": report, "limits": LIMITS}


# --- `agent-braid trace` (top level; owner answer of 2026-12-01) ---------------------


def add_parser(subparsers) -> None:
    trace = subparsers.add_parser("trace", help="derive, report or purge private OTel GenAI span "
                                  "files; `derive` is the only span writer (SPEC-086, experimental)")
    actions = trace.add_subparsers(dest="trace_command", required=True)
    derive_parser = actions.add_parser("derive", help="derive spans from harness records into "
                                       "the private span store (the explicit local mode)")
    derive_parser.add_argument("--journal", action="append", default=[], type=Path,
                               help="private SPEC-048 journal directory (read-only)")
    derive_parser.add_argument("--observation", action="append", default=[], type=Path,
                               help="SPEC-048 observation record of a journal attempt")
    derive_parser.add_argument("--evaluation", nargs=2, action="append", default=[], type=Path,
                               metavar=("REPORT", "REGISTRATION"),
                               help="SPEC-049 evaluation report and its registration")
    derive_parser.add_argument("--trial", action="append", default=[], type=Path,
                               help="SPEC-082 trial record")
    export_parser = actions.add_parser("export", help="send pending span files as OTLP/HTTP JSON "
                                       "to a literal loopback endpoint (127.0.0.1 or [::1])")
    export_parser.add_argument("--endpoint", required=True,
                               help="e.g. http://127.0.0.1:4318/v1/traces; host names are refused")
    actions.add_parser("status", help="count local span files (read-only)")
    actions.add_parser("purge", help="delete every local span file; exported copies remain")


def _dispatch(args: argparse.Namespace) -> dict:
    if args.trace_command == "derive":
        return derive(journals=args.journal, observations=args.observation,
                      evaluations=[tuple(pair) for pair in args.evaluation], trials=args.trial)
    if args.trace_command == "export":
        from .harness_otel_export import export
        return export(args.endpoint)
    if args.trace_command == "status":
        return {"store": SpanStore().summary()}
    return {"purge": SpanStore().purge()}


def run(args: argparse.Namespace) -> int:
    """Exit 0 with ``status: ok`` or 2 with a fixed refusal reason; never authorizes execution."""
    try:
        value = {"status": "ok", **_dispatch(args)}
        code = 0
    except (StoreError, otel.OtelError) as exc:
        value = {"status": "refused", "reason": exc.reason}
        if isinstance(exc, DerivationLoss):
            value["loss"] = exc.loss
        if isinstance(exc, ExportStopped):
            value["export"] = exc.counts
        code = 2
    # Last, so no command value can override it (REQ-013).
    print(json.dumps({**value, "executionAuthorization": False}, sort_keys=True, allow_nan=False))
    return code
