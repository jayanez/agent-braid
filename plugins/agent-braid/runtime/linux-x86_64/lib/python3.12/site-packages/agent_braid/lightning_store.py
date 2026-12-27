# SPDX-License-Identifier: AGPL-3.0-only
# Store role adapted from microsoft/agent-lightning agentlightning/store/base.py and store/memory.py at commit
# 6db3c73dc0af2e50fe80e56873a57c1703f1b2a7 (v0.x) and agentlightning/server/store.py at commit
# bc3a9e80417d731744040df5d37117f9cc48005f (v1.0.3), Copyright (c) Microsoft Corporation, MIT License
# (LICENSES/Agent-Lightning-MIT.txt). Changes: in-memory and Mongo stores replaced by private append-only JSON
# lines per run under an exclusive file lock, with retention and purge; no server, queue or network access.
# See docs/development/THIRD_PARTY.md.
"""Private per-run Braid Lightning store (SPEC-070 REQ-006)."""
from __future__ import annotations

from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import time

from . import lightning_config
from . import lightning_redact as redact
from . import plugin_registry as registry
from .lightning_resources import Candidate, check_text
from .lightning_schema import AttemptResult, Event, _digest, LightningSchemaError, Rollout, canonical_bytes, loads, parse_record

RUN_SCHEMA = 'braid-lightning-run/v0.1'
KINDS = {'rollout': 'rollouts.jsonl', 'event': 'events.jsonl', 'result': 'results.jsonl',  # result: SPEC-071
         'candidate': 'candidates.jsonl'}  # candidate: SPEC-072
CONTENT_KINDS = ('trace',)  # content-bearing records: SPEC-074 consent gate (REQ-002), redaction on ingest (C2)
CONTENT_FILE = 'traces.jsonl'  # SPEC-074 REQ-005: {createdAt, record} or a content-free {createdAt, refused} stub
SALT_FILE = 'email.salt'  # SPEC-074 OD-2: per-run email salt, deleted with the run
MAX_LINE = 64 * 1024
JOURNAL = 'journal.jsonl'  # SPEC-072 REQ-007/REQ-010: seeds, optimizer outputs and attempt-result references
MAX_JOURNAL_LINE = 256 * 1024
META = 'metadata.jsonl'  # SPEC-090 REQ-014: one metadata record per recorded attempt, joined to results by attemptId
META_SCHEMA = 'braid-lightning-rollout-meta/v0.1'
META_TEXT = ('hostCliVersion', 'model', 'serverModel', 'pluginVersion')  # each a string of at most 128 characters
SESSIONS = 'sessions.jsonl'  # SPEC-090 REQ-013, REQ-037, REQ-040: the drift ledger of a gated run, one event per line
SESSION_SCHEMA = 'braid-lightning-session/v0.1'
GATE_B = 'gate-b.jsonl'  # SPEC-091 REQ-039: one invocation record per gate B attempt, joined to results by attemptId
GATE_B_SCHEMA = 'braid-lightning-gate-b-rollout/v0.1'
_RUN_ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}')


class StoreError(ValueError):
    def __init__(self, message: str, code: str = 'store-shape'):
        super().__init__(message)
        self.code = code


def runs_root(home: Path | None = None) -> Path:
    return lightning_config.directory(home) / 'runs'


def _private_dir(path: Path) -> None:
    registry._safe(path, directory=True)
    path.mkdir(mode=0o700, exist_ok=True)
    info = path.stat()
    if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
        raise StoreError('Braid Lightning state must be private to its user', 'store-unsafe-path')


def content_consent(home: Path | None = None) -> str:
    """The stored `traces.contentConsent`; a missing, unreadable or invalid profile reads as `none` (SPEC-074 REQ-002)."""
    try:
        value = lightning_config.load(home)
    except (ValueError, OSError):
        return 'none'
    return 'none' if value is None else value['traces']['contentConsent']


def _run_id(run_id: str) -> str:
    if not isinstance(run_id, str) or not _RUN_ID.fullmatch(run_id):
        raise StoreError('Run identifiers use 1-64 safe characters', 'store-identifier')
    return run_id


class RunStore:
    """Append-only store for one run: `run.json`, `rollouts.jsonl`, `events.jsonl`."""

    def __init__(self, home: Path | None, run_id: str, *, content_consent: str | None = None):
        """`content_consent` None reads the profile when a content record arrives (fail closed)."""
        if content_consent not in (None, 'none', 'redacted'):
            raise StoreError('Unknown trace content consent', 'store-consent')
        self.home = registry.home_path(home)
        self.run_id = _run_id(run_id)
        self.root = runs_root(self.home) / self.run_id
        self.content_consent = content_consent

    def create(self, *, config_digest: str, now: float | None = None) -> dict:
        for directory in (self.home, self.home / 'lightning', runs_root(self.home)):
            _private_dir(directory)
        registry._safe(self.root, directory=True)
        try:
            self.root.mkdir(mode=0o700)
        except FileExistsError as exc:
            raise StoreError('Run already exists', 'store-exists') from exc
        manifest = {'schema': RUN_SCHEMA, 'runId': self.run_id, 'configDigest': config_digest,
                    'createdAt': time.time() if now is None else now}
        self._write_new(self.root / 'run.json', canonical_bytes(manifest))
        return manifest

    def manifest(self) -> dict:
        path = self.root / 'run.json'
        registry._safe(path, directory=False)
        if not path.exists():
            raise StoreError('Run does not exist', 'store-missing')
        registry._private(path, directory=False)
        value = loads(path.read_bytes())
        if not isinstance(value, dict) or set(value) != {'schema', 'runId', 'configDigest', 'createdAt'} \
                or value['schema'] != RUN_SCHEMA or value['runId'] != self.run_id:
            raise StoreError('Run manifest is malformed', 'store-shape')
        return value

    @staticmethod
    def _write_new(path: Path, raw: bytes) -> None:
        registry._safe(path, directory=False)
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, 'wb') as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())

    @contextmanager
    def _locked(self):
        self.manifest()
        path = self.root / 'run.lock'
        registry._safe(path, directory=False)
        fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            yield
        except BlockingIOError as exc:
            raise StoreError('Another process is writing this run', 'store-busy') from exc
        finally:
            os.close(fd)

    def append(self, kind: str, record, *, now: float | None = None, secrets: tuple[str, ...] = ()) -> None:
        """Append a validated record; content-bearing kinds are refused without consent."""
        if kind in CONTENT_KINDS:
            return self._append_content(record, now=time.time() if now is None else now, secrets=secrets)
        if kind not in KINDS:
            raise StoreError('Unknown record kind', 'store-kind')
        value = record.to_dict() if isinstance(record, (Rollout, Event, AttemptResult, Candidate)) else record
        try:
            parsed = _parse(kind, value)
        except LightningSchemaError as exc:
            raise StoreError(str(exc), exc.code) from exc
        expected = {'rollout': Rollout, 'event': Event, 'result': AttemptResult, 'candidate': Candidate}[kind]
        if not isinstance(parsed, expected):
            raise StoreError('Record kind does not match its schema', 'store-kind')
        if kind == 'candidate':
            self.candidate_text(parsed.sha256)
        raw = canonical_bytes(parsed.to_dict())
        if len(raw) > MAX_LINE:
            raise StoreError('Record is too large', 'store-shape')
        path = self.root / KINDS[kind]
        with self._locked():
            registry._safe(path, directory=False)
            fd = os.open(path, os.O_CREAT | os.O_APPEND | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, 'ab') as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())

    def _append_content(self, record, *, now: float, secrets: tuple[str, ...]) -> None:
        """C2: redact on ingest; an unclean record leaves only a content-free stub (SPEC-074 REQ-003, REQ-005)."""
        consent = self.content_consent or content_consent(self.home)
        if consent != 'redacted':
            raise StoreError('Content-bearing traces require trace consent redacted', 'store-consent')
        if not isinstance(record, dict):
            raise StoreError('A content record is a JSON object', 'store-shape')
        retention = _retention(self.home)
        with self._locked():
            self._sweep_content(now - retention * 86400)
            refusal = None
            try:
                line = canonical_bytes({'createdAt': now, 'record': redact.Redactor(self._salt(), secrets=secrets)
                                        .clean(record)})
            except redact.RedactionError as exc:
                refusal = exc
                line = canonical_bytes({'createdAt': now, 'refused': exc.code})
            if len(line) > MAX_LINE:
                raise StoreError('Record is too large', 'store-shape')
            path = self.root / CONTENT_FILE
            registry._safe(path, directory=False)
            fd = os.open(path, os.O_CREAT | os.O_APPEND | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, 'ab') as stream:
                stream.write(line)
                stream.flush()
                os.fsync(stream.fileno())
        if refusal is not None:
            raise StoreError(str(refusal), refusal.code)

    def _salt(self) -> bytes:
        path = self.root / SALT_FILE
        registry._safe(path, directory=False)
        if not path.exists():
            self._write_new(path, redact.new_salt())
        registry._private(path, directory=False)
        salt = path.read_bytes()
        if len(salt) != redact.SALT_BYTES:
            raise StoreError('The run email salt is malformed', 'store-shape')
        return salt

    def read_content(self) -> list[dict]:
        self.manifest()
        path = self.root / CONTENT_FILE
        registry._safe(path, directory=False)
        if not path.exists():
            return []
        registry._private(path, directory=False)
        return [loads(line) for line in path.read_bytes().splitlines()]

    def _sweep_content(self, cutoff: float) -> int:
        """Drop content lines created before `cutoff` (caller holds the lock); returns how many were removed."""
        path = self.root / CONTENT_FILE
        registry._safe(path, directory=False)
        if not path.exists():
            return 0
        lines = path.read_bytes().splitlines(keepends=True)
        kept = [line for line in lines if loads(line)['createdAt'] >= cutoff]
        if len(kept) == len(lines):
            return 0
        temporary = self.root / (CONTENT_FILE + '.sweep')
        registry._safe(temporary, directory=False)
        temporary.unlink(missing_ok=True)
        self._write_new(temporary, b''.join(kept))
        os.replace(temporary, path)
        return len(lines) - len(kept)

    def content_bytes(self) -> int:
        path = self.root / CONTENT_FILE
        return path.stat().st_size if path.exists() and not path.is_symlink() else 0

    def read(self, kind: str) -> list:
        if kind not in KINDS:
            raise StoreError('Unknown record kind', 'store-kind')
        self.manifest()
        path = self.root / KINDS[kind]
        registry._safe(path, directory=False)
        if not path.exists():
            return []
        registry._private(path, directory=False)
        records = []
        for number, line in enumerate(path.read_bytes().splitlines(), 1):
            try:
                records.append(_parse(kind, loads(line)))
            except LightningSchemaError as exc:
                raise StoreError(f'{KINDS[kind]} line {number}: {exc}', exc.code) from exc
        return records

    def write_candidate_text(self, sha256: str, text: str) -> None:
        """Store a candidate body as `candidates/<sha256>.md`; an existing file must hold the same bytes."""
        try:
            raw = check_text(text, sha256).encode('utf-8')
        except LightningSchemaError as exc:
            raise StoreError(str(exc), exc.code) from exc
        directory = self.root / 'candidates'
        with self._locked():
            _private_dir(directory)
            path = directory / f'{sha256}.md'
            registry._safe(path, directory=False)
            if path.exists():
                registry._private(path, directory=False)
                if path.read_bytes() != raw:
                    raise StoreError('Stored candidate text differs from its sha256', 'candidate-hash-mismatch')
                return
            self._write_new(path, raw)

    def candidate_text(self, sha256: str) -> str:
        """Read a candidate body and verify it against its sha256."""
        self.manifest()
        try:
            _digest(sha256, 'candidate sha256')
        except LightningSchemaError as exc:
            raise StoreError(str(exc), exc.code) from exc
        path = self.root / 'candidates' / f'{sha256}.md'
        registry._safe(path, directory=False)
        if not path.exists():
            raise StoreError('Candidate text is not stored', 'candidate-text-missing')
        registry._private(path, directory=False)
        try:
            return check_text(path.read_bytes().decode('utf-8'), sha256)
        except (LightningSchemaError, UnicodeDecodeError) as exc:
            raise StoreError('Stored candidate text does not match its sha256', 'candidate-hash-mismatch') from exc


    def append_journal(self, entry: dict) -> None:
        """Append one algorithm journal entry (start, optimizer call, evaluation, selection or stop); exact keys per
        kind."""
        try:
            _journal_entry(entry)
        except (LightningSchemaError, TypeError, KeyError) as exc:
            raise StoreError(f'Invalid journal entry: {exc}', 'store-shape') from exc
        raw = canonical_bytes(entry)
        if len(raw) > MAX_JOURNAL_LINE:
            raise StoreError('Journal entry is too large', 'store-shape')
        self._append_line(JOURNAL, raw)

    def read_journal(self) -> list[dict]:
        return self._read_lines(JOURNAL, _journal_entry)

    def append_meta(self, entry: dict) -> None:
        """Append one rollout metadata record (SPEC-090 REQ-014); exact keys, bounded values."""
        try:
            _meta_entry(entry)
        except (LightningSchemaError, TypeError, KeyError) as exc:
            raise StoreError(f'Invalid metadata record: {exc}', 'store-shape') from exc
        raw = canonical_bytes(entry)
        if len(raw) > MAX_LINE:
            raise StoreError('Metadata record is too large', 'store-shape')
        self._append_line(META, raw)

    def read_meta(self) -> list[dict]:
        return self._read_lines(META, _meta_entry)

    def append_gate_b(self, entry: dict) -> None:
        """Append one gate B invocation record (SPEC-091 REQ-039): whether `analyze-work` was called, the session
        listing and the session facts of one attempt; exact keys, booleans only."""
        try:
            _gate_b_entry(entry)
        except (LightningSchemaError, TypeError, KeyError) as exc:
            raise StoreError(f'Invalid gate B record: {exc}', 'store-shape') from exc
        if entry['runId'] != self.run_id:
            raise StoreError('A gate B record names another run', 'store-shape')
        self._append_line(GATE_B, canonical_bytes(entry))

    def read_gate_b(self) -> list[dict]:
        return self._read_lines(GATE_B, _gate_b_entry)

    def append_session(self, entry: dict) -> None:
        """Append one drift ledger event of this run (open, slot, close, void, spent or rebaseline); exact keys per
        event. A `void` event takes back an earlier session's slot that was a host API error (SPEC-090 T020)."""
        try:
            _session_entry(entry)
        except (LightningSchemaError, TypeError, KeyError, ValueError) as exc:
            raise StoreError(f'Invalid session entry: {exc}', 'store-shape') from exc
        if entry['runId'] != self.run_id:
            raise StoreError('A session entry names another run', 'store-shape')
        raw = canonical_bytes(entry)
        if len(raw) > MAX_LINE:
            raise StoreError('Session entry is too large', 'store-shape')
        self._append_line(SESSIONS, raw)

    def read_sessions(self) -> list[dict]:
        return self._read_lines(SESSIONS, _session_entry)

    def _append_line(self, name: str, raw: bytes) -> None:
        path = self.root / name
        with self._locked():
            registry._safe(path, directory=False)
            fd = os.open(path, os.O_CREAT | os.O_APPEND | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, 'ab') as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())

    def _read_lines(self, name: str, check) -> list[dict]:
        self.manifest()
        path = self.root / name
        registry._safe(path, directory=False)
        if not path.exists():
            return []
        registry._private(path, directory=False)
        entries = []
        for number, line in enumerate(path.read_bytes().splitlines(), 1):
            try:
                entries.append(check(loads(line)))
            except (LightningSchemaError, TypeError, KeyError) as exc:
                raise StoreError(f'{name} line {number}: {exc}', 'store-shape') from exc
        return entries


# Optional metadata keys (SPEC-090 OD-4 decisions of 2026-12-02; earlier records lack them): per-rollout usage, for
# measurement only, and whether the rollout was stopped right after its first `analyze-work` result.
# SPEC-090 T024 v2 adds `firstAttemptCut` on unstopped audited rollouts: whether the stop, replayed on the finished
# stdout, fired and left the first attempt and its validity unchanged.
META_OPTIONAL = ('usage', 'stoppedAfterFirstAttempt', 'firstAttemptCut')
CUT_KEYS = ('fired', 'firstAttemptEqual', 'validEqual')
USAGE_COUNTS = ('inputTokens', 'outputTokens', 'cacheReadInputTokens', 'cacheCreationInputTokens', 'numTurns')


def _usage(value) -> None:
    if not isinstance(value, dict) or set(value) != {*USAGE_COUNTS, 'totalCostUsd', 'source'} \
            or value['source'] not in ('result', 'assistant-messages'):
        raise KeyError('metadata usage keys')
    for key in USAGE_COUNTS:
        if value[key] is not None and (type(value[key]) is not int or not 0 <= value[key] < 10 ** 12):
            raise KeyError(f'metadata usage {key}')
    cost = value['totalCostUsd']
    if cost is not None and (type(cost) not in (int, float) or not 0 <= cost < 10 ** 6):
        raise KeyError('metadata usage totalCostUsd')


def _meta_entry(entry):
    """A rollout metadata record. Absent values are ``None``; the report, not the store, decides what is required."""
    if not isinstance(entry, dict):
        raise TypeError('entry must be an object')
    keys = {'schema', 'runId', 'rolloutId', 'attemptId', 'configDigest', 'toolCallCount', 'skillInvoked',
            'protocolSha256', *META_TEXT}
    if not keys <= set(entry) <= keys | set(META_OPTIONAL) or entry['schema'] != META_SCHEMA:
        raise KeyError('metadata keys')
    if 'stoppedAfterFirstAttempt' in entry and type(entry['stoppedAfterFirstAttempt']) is not bool:
        raise KeyError('metadata stoppedAfterFirstAttempt')
    if 'firstAttemptCut' in entry and (not isinstance(entry['firstAttemptCut'], dict)
                                       or set(entry['firstAttemptCut']) != set(CUT_KEYS)
                                       or any(type(v) is not bool for v in entry['firstAttemptCut'].values())):
        raise KeyError('metadata firstAttemptCut')
    if entry.get('usage') is not None:
        _usage(entry['usage'])
    if not all(isinstance(entry[k], str) and 0 < len(entry[k]) <= 128 for k in ('runId', 'rolloutId', 'attemptId')):
        raise KeyError('metadata identifiers')
    _digest(entry['configDigest'], 'metadata.configDigest')
    if entry['protocolSha256'] is not None:
        _digest(entry['protocolSha256'], 'metadata.protocolSha256')
    if type(entry['toolCallCount']) is not int or entry['toolCallCount'] < 0 or type(entry['skillInvoked']) is not bool:
        raise KeyError('metadata counts')
    for key in META_TEXT:
        if entry[key] is not None and not (isinstance(entry[key], str) and 0 < len(entry[key]) <= 128):
            raise KeyError(f'metadata {key}')
    return entry


def _gate_b_entry(entry):
    """A gate B invocation record: `called` is None for a missing result; `listing` None when no listing was seen."""
    if not isinstance(entry, dict) or set(entry) != {'schema', 'runId', 'rolloutId', 'attemptId', 'called', 'listing',
                                                     'hookContext', 'safetyNotice', 'canaryHits'} \
            or entry['schema'] != GATE_B_SCHEMA:
        raise KeyError('gate B keys')
    if not all(isinstance(entry[k], str) and 0 < len(entry[k]) <= 128 for k in ('runId', 'rolloutId', 'attemptId')):
        raise KeyError('gate B identifiers')
    listing = entry['listing']
    if listing is not None and (not isinstance(listing, dict) or set(listing) != {'skill', 'tool'}
                                or any(type(v) is not bool for v in listing.values())):
        raise KeyError('gate B listing')
    if (entry['called'] is not None and type(entry['called']) is not bool) \
            or type(entry['hookContext']) is not bool or type(entry['safetyNotice']) is not bool \
            or type(entry['canaryHits']) is not int or entry['canaryHits'] < 0:
        raise KeyError('gate B facts')
    return entry


def _text(value, limit: int = 128, optional: bool = False) -> None:
    if value is None and optional:
        return
    if not isinstance(value, str) or not 0 < len(value) <= limit:
        raise KeyError('session text')


def _count_field(value, low: int = 0) -> None:
    if type(value) is not int or value < low:
        raise KeyError('session count')


def _drift_value(value) -> None:
    """An OD-19 A/A comparison: discordant counts, pair count, exact bounds on the difference, and the decision."""
    if value is None:
        return
    if not isinstance(value, dict) or set(value) != {'b', 'c', 'pairs', 'lower', 'upper', 'excludesZero'}:
        raise KeyError('session drift keys')
    for key in ('b', 'c', 'pairs'):
        _count_field(value[key])
    for key in ('lower', 'upper'):
        if type(value[key]) not in (int, float) or not -1 <= value[key] <= 1:
            raise KeyError('session drift bound')
    if type(value['excludesZero']) is not bool:
        raise KeyError('session drift decision')


def _slot_key(value) -> None:
    """`arm|prompt|repetition|anchor`: ids without `|`, a positive repetition, anchor 0 (a slot), 1 or 2."""
    if not isinstance(value, str) or len(value) > 256 or not re.fullmatch(r'[^|]+\|[^|]+\|[1-9][0-9]*\|[012]', value):
        raise KeyError('session slot key')


_SESSION_KEYS = {
    'open': {'session', 'hostCliVersion', 'model', 'scheduleSha256'},
    'slot': {'session', 'key', 'valid', 'serverModel'},
    'close': {'session', 'stop', 'withinSession', 'betweenSessions', 'action'},
    'void': {'session', 'key', 'reason'},  # an earlier slot that was a host API error: unfilled, re-run on resume
    'spent': {'protocolSha256', 'task', 'reason'},
    'rebaseline': {'hostCliVersion', 'model', 'twinRunId', 'anchors', 'aa'},
}


def _session_entry(entry):
    if not isinstance(entry, dict):
        raise TypeError('entry must be an object')
    event = entry.get('event')
    if event not in _SESSION_KEYS or set(entry) != {'schema', 'runId', 'event'} | _SESSION_KEYS[event] \
            or entry['schema'] != SESSION_SCHEMA:
        raise KeyError('session keys')
    _run_id(entry['runId'])
    if 'session' in entry:
        _count_field(entry['session'], 1)
    if event == 'open':
        _digest(entry['scheduleSha256'], 'session.scheduleSha256')
    if event in ('open', 'rebaseline'):
        _text(entry['hostCliVersion'])
        _text(entry['model'])
    if event == 'slot':
        _slot_key(entry['key'])
        _text(entry['serverModel'], optional=True)
        if type(entry['valid']) is not bool:
            raise KeyError('session slot valid')
    elif event == 'close':
        _text(entry['stop'], 64, optional=True)
        _drift_value(entry['withinSession'])
        _drift_value(entry['betweenSessions'])
        if entry['action'] not in (None, 'hold', 'invalidate'):
            raise KeyError('session action')
    elif event == 'void':
        _slot_key(entry['key'])
        if entry['reason'] != 'host-api-error':
            raise KeyError('session void reason')
    elif event == 'spent':
        _digest(entry['protocolSha256'], 'session.protocolSha256')
        if not isinstance(entry['task'], str) or not re.fullmatch(r'T\d{3}', entry['task']) \
                or entry['reason'] not in ('scored', 'invalidated'):
            raise KeyError('session spent')
    elif event == 'rebaseline':
        _run_id(entry['twinRunId'])
        anchors = entry['anchors']
        if not isinstance(anchors, list) or not anchors or not all(
                isinstance(a, list) and len(a) == 2 and _slot_key(a[0]) is None and a[0][-1] in '12'
                and type(a[1]) is bool for a in anchors):
            raise KeyError('session rebaseline anchors')
        _drift_value(entry['aa'])
        if entry['aa'] is None:
            raise KeyError('session rebaseline comparison')
    return entry


def _journal_entry(entry):
    if not isinstance(entry, dict):
        raise TypeError('entry must be an object')
    kind = entry.get('kind')
    if kind == 'call':
        if set(entry) != {'kind', 'inputSha256', 'callId', 'output', 'check'} or not isinstance(entry['output'], str):
            raise KeyError('call keys')
        _digest(entry['inputSha256'], 'journal.inputSha256')
        if set(entry['check']) != {'inputSha256', 'passed'} or entry['check']['passed'] is not True:
            raise KeyError('call check')
    elif kind == 'eval':
        if set(entry) != {'kind', 'key', 'results'} or not isinstance(entry['results'], list):
            raise KeyError('eval keys')
        _digest(entry['key'], 'journal.key')
        for ref in entry['results']:
            if not isinstance(ref, list) or len(ref) != 2 or not isinstance(ref[0], str) or not _RUN_ID.fullmatch(ref[0]):
                raise KeyError('eval result reference')
            _digest(ref[1], 'journal.results')
    elif kind == 'start':
        if set(entry) - {'source', 'models'} != {'kind', 'algorithm', 'rngSeed'} or entry['algorithm'] not in ('apo', 'gepa') or \
                not (entry['rngSeed'] is None or type(entry['rngSeed']) is int):
            raise KeyError('start keys')
        if 'source' in entry:
            source = entry['source']
            if not isinstance(source, dict) or set(source) != {'arm', 'commit', 'workingTree', 'seedSkillSha256'} or \
                    source['arm'] not in ('baseline', 'final') or not isinstance(source['commit'], str) or \
                    not re.fullmatch(r'[0-9a-f]{7,40}', source['commit']) or type(source['workingTree']) is not bool:
                raise KeyError('start source')
            _digest(source['seedSkillSha256'], 'journal.source')
        if 'models' in entry:  # the host model per host, pinned for the whole run (resume and replay check it)
            models = entry['models']
            if not isinstance(models, dict) or not all(isinstance(k, str) and isinstance(v, str) and k and v
                                                       for k, v in models.items()):
                raise KeyError('start models')
    elif kind == 'stop':
        if set(entry) != {'kind', 'reason', 'refusal'}:
            raise KeyError('stop keys')
    elif kind == 'selection':
        # SPEC-090 REQ-016, REQ-019: the paired selection that chose an optimizer run's candidate. A completed one
        # carries its inputs, decision and journal hashes; a refused one its refusal code and no hash.
        if set(entry) != {'kind', 'inputsSha256', 'decisionSha256', 'journalSha256', 'refused'}:
            raise KeyError('selection keys')
        refused = entry['refused']
        if refused is None:
            for key in ('inputsSha256', 'decisionSha256', 'journalSha256'):
                _digest(entry[key], f'journal.{key}')
        elif not isinstance(refused, str) or not refused or any(entry[k] is not None for k in
                                                                ('inputsSha256', 'decisionSha256', 'journalSha256')):
            raise KeyError('selection refusal')
    else:
        raise KeyError('kind')
    return entry


def _parse(kind: str, value):
    return Candidate.parse(value) if kind == 'candidate' else parse_record(value)


def list_runs(home: Path | None = None) -> list[dict]:
    root = runs_root(home)
    registry._safe(root, directory=True)
    if not root.exists():
        return []
    found = []
    for entry in sorted(root.iterdir()):
        if entry.is_symlink() or not entry.is_dir() or not _RUN_ID.fullmatch(entry.name):
            raise StoreError(f'Unexpected entry in the run store: {entry.name}', 'store-unsafe-path')
        found.append(RunStore(home, entry.name).manifest())
    return found


def purge(home: Path | None, run_id: str) -> dict:
    """Delete one run directory: records, content, the email salt and the lock (SPEC-070; SPEC-074 REQ-005)."""
    store = RunStore(home, run_id)
    store.manifest()
    with store._locked():
        shutil.rmtree(store.root)
    return {'status': 'purged', 'runId': run_id}


def plan_purge(home: Path | None, run_id: str | None = None) -> dict:
    """Preview of `lightning purge`: which runs and how many content bytes; apply needs its digest."""
    runs = [RunStore(home, run_id).manifest()] if run_id else list_runs(home)
    targets = [{'runId': run['runId'], 'createdAt': run['createdAt'],
                'contentBytes': RunStore(home, run['runId']).content_bytes()} for run in runs]
    body = {'action': 'purge', 'scope': run_id or 'all', 'runs': targets}
    digest = hashlib.sha256(json.dumps(body, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    return {**body, 'previewDigest': digest,
            'effects': ['Deletes each listed run directory: records, content, the run email salt and its lock',
                        'Never touches host transcripts, Loom streams or System One files']}


def apply_purge(home: Path | None, run_id: str | None, preview_digest: str | None) -> dict:
    preview = plan_purge(home, run_id)
    if preview_digest != preview['previewDigest']:
        raise StoreError('The purge preview changed or the digest does not match; preview again', 'preview-stale')
    removed = [purge(home, run['runId'])['runId'] for run in preview['runs']]
    return {'status': 'purged', 'removed': removed}


def sweep(home: Path | None, retention_days: int, *, now: float | None = None) -> dict:
    """Remove runs created before the retention cutoff and expired content lines of the others."""
    if type(retention_days) is not int or not 1 <= retention_days <= 90:
        raise StoreError('Retention must be 1-90 days', 'retention-out-of-range')
    cutoff = (time.time() if now is None else now) - retention_days * 86400
    runs = list_runs(home)
    removed = [run['runId'] for run in runs if run['createdAt'] < cutoff]
    for run_id in removed:
        purge(home, run_id)
    records = 0
    for run in runs:
        if run['runId'] not in removed:
            store = RunStore(home, run['runId'])
            with store._locked():
                records += store._sweep_content(cutoff)
    return {'status': 'swept', 'removed': removed, 'contentRecordsRemoved': records, 'retentionDays': retention_days}


def _retention(home: Path | None) -> int:
    try:
        value = lightning_config.load(home)
    except (ValueError, OSError):
        value = None
    return 30 if value is None else value['traces']['retentionDays']
