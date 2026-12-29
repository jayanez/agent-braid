# SPDX-License-Identifier: AGPL-3.0-only
"""Separate plugin MCP facade over immutable, explicitly registered workspaces."""
from __future__ import annotations

import asyncio
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import copy
from datetime import datetime, timedelta, timezone
from importlib.metadata import version
import json
import os
from pathlib import Path
import re
import secrets
import shlex
import shutil
import stat
import sys
import threading
import time
from urllib.parse import urlsplit

from . import __version__
from .plugin_registry import (MigrationRequired, NoDataDirectory, RegistryError, RegistryStale, _private, configuration_digest,
                              home_path, inspect_registry, not_grown)
from . import tooling_mcp as core

SCHEMA = 'agent-braid-plugin/v0.2'

BOOTSTRAP_TOOLS = ('plugin-status', 'workspaces')
# Read-only analyses share the connection, two at a time; every other delegated tool runs alone. A service reserves
# 8 MiB of its 32 MiB for each running call, so two still leave room for the evidence of earlier calls.
SHARED_TOOLS = frozenset({'analyze-work'})
MAX_SHARED_CALLS = 2
# A call waits this long for its turn and is then refused, so parallel calls all answer only while the queue drains in
# that time. Clients of the MCP TypeScript SDK end a request after 60 s unless the host sets another limit, so the wait
# leaves half of that to the call; a call that then runs longer can still pass it. No host's own limit was observed.
ADMISSION_WAIT_SECONDS = 30
ADMISSION_POLL_SECONDS = 0.1  # how soon a waiting call notices its cancellation
# Waiting calls hold a thread each. They have their own, so that plugin-status and resource reads always find one. A call
# beyond this number starts its wait only when it gets a thread.
MAX_CALL_THREADS = 32

# SPEC-061 REQ-006 (amendment A2): the private local copy of each analyze-work report. One subdirectory per
# report holds exactly `analysis.json`, the name the viewer's watcher reads.
REPORT_COPY_NAME = 'analysis.json'
REPORT_COPY_DAYS = 30
REPORT_COPY_MAX_BYTES = 64 * 1024 * 1024
REPORT_COPY_MAX_COUNT = 1500  # each copy takes two of the watcher's 4,096 entries (view_tail.MAX_ENTRIES)
# Pruning opens every copy directory, so a process prunes a root at its first write, then only when it was last done
# REPORT_PRUNE_INTERVAL_SECONDS ago or when the copies it knows of (kept at that pruning, plus its own writes since)
# pass a cap. Writes from other processes are seen at the next pruning, so a cap can be passed for one interval.
REPORT_PRUNE_INTERVAL_SECONDS = 60
_PRUNE_STATE = {}  # result root -> {'at': monotonic time of the last pruning, 'count': copies known, 'bytes': their size}
_PRUNE_LOCK = threading.Lock()
_monotonic = time.monotonic
_COPY_DIRECTORY = re.compile(r'^analysis-(\d{8}T\d{12})Z-[0-9a-f]{16}$')
_COPY_TEMPORARY = '.analysis.tmp'  # not an artifact name: the watcher never reads a half-written copy
_COPY_STAMP = '%Y%m%dT%H%M%S%f'
_DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


def _now():
    return datetime.now(timezone.utc)


def _open_private_root(root, registered):
    """Open the registered result root without following links; refuse anything that is not private to the user."""
    root, registered = Path(root), Path(registered)
    if root != registered:
        raise ValueError('Result root is not the registered one')
    _private(root, directory=True)  # no link on the path, owned by the user, no group/other access
    descriptor = os.open(root, _DIRECTORY)
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
            raise ValueError('Result root is not private')
        return descriptor
    except BaseException:
        os.close(descriptor)
        raise


def _discard_copy(root_fd, name):
    """Remove a report copy directory holding only the files this module creates; True when it is gone."""
    try:
        descriptor = os.open(name, _DIRECTORY, dir_fd=root_fd)
    except OSError:
        return False
    try:
        for entry in (REPORT_COPY_NAME, _COPY_TEMPORARY):
            try:
                os.unlink(entry, dir_fd=descriptor)
            except FileNotFoundError:
                pass
        os.rmdir(name, dir_fd=root_fd)
        return True
    except OSError:
        return False
    finally:
        os.close(descriptor)


def _report_copies(root_fd):
    """(stamp, name, size) of each report copy: a real directory of ours holding only our own file names."""
    found = []
    for name in os.listdir(root_fd):
        match = _COPY_DIRECTORY.match(name)
        if match is None:
            continue
        try:
            descriptor = os.open(name, _DIRECTORY, dir_fd=root_fd)  # O_DIRECTORY|O_NOFOLLOW: only real directories
        except OSError:
            continue
        try:
            entries = os.listdir(descriptor)
            if not set(entries) <= {REPORT_COPY_NAME, _COPY_TEMPORARY}:
                continue  # holds something that is not ours
            size = sum(os.stat(entry, dir_fd=descriptor, follow_symlinks=False).st_size for entry in entries)
        except OSError:
            continue
        finally:
            os.close(descriptor)
        found.append((match.group(1), name, size))
    return sorted(found)


def _prune_report_copies(root_fd, now, max_bytes, days, max_count=REPORT_COPY_MAX_COUNT, keep=None):
    """Remove report copies older than `days`, then the oldest until within `max_bytes` and `max_count`.

    The copy named `keep` (the one just written) is never removed. Returns the (count, bytes) that remain.
    """
    cutoff = (now - timedelta(days=days)).strftime(_COPY_STAMP)
    kept = []
    for stamp, name, size in _report_copies(root_fd):
        if name != keep and stamp < cutoff and _discard_copy(root_fd, name):
            continue
        kept.append((stamp, name, size))
    total = sum(size for _stamp, _name, size in kept)
    count = len(kept)
    for _stamp, name, size in kept:
        if total <= max_bytes and count <= max_count:
            break
        if name != keep and _discard_copy(root_fd, name):
            total -= size
            count -= 1
    return count, total


def _note_pruned(key, count, total):
    with _PRUNE_LOCK:
        _PRUNE_STATE[key] = {'at': _monotonic(), 'count': count, 'bytes': total}


def _prune_due(key, size, max_bytes, max_count):
    """Record a copy of `size` bytes just written under `key` (this mutates the state); True when to prune now."""
    with _PRUNE_LOCK:
        known = _PRUNE_STATE.get(key)
        if known is None:
            return True
        known['count'] += 1
        known['bytes'] += size
        return (_monotonic() - known['at'] >= REPORT_PRUNE_INTERVAL_SECONDS
                or known['count'] > max_count or known['bytes'] > max_bytes)


def write_report_copy(result_root, registered_root, body, *, now=None, max_bytes=REPORT_COPY_MAX_BYTES,
                      days=REPORT_COPY_DAYS, max_count=REPORT_COPY_MAX_COUNT):
    """Store `body` (the report bytes) as <result_root>/analysis-<utc stamp>-<random>/analysis.json, then prune.

    The directory is created 0700 and the file 0600 under a temporary name and renamed into place, so the file
    appears whole or not at all. Raises when the root is not the registered private directory (a link, another
    owner, group or other access); callers treat any failure as "no copy" and say nothing about it.
    """
    when = (now or _now()).astimezone(timezone.utc)
    root_fd = _open_private_root(result_root, registered_root)
    try:
        name = f'analysis-{when.strftime(_COPY_STAMP)}Z-{secrets.token_hex(8)}'
        os.mkdir(name, 0o700, dir_fd=root_fd)
        try:
            directory_fd = os.open(name, _DIRECTORY, dir_fd=root_fd)
            try:
                descriptor = os.open(_COPY_TEMPORARY, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600,
                                     dir_fd=directory_fd)
                with os.fdopen(descriptor, 'wb') as stream:
                    stream.write(body)
                    stream.flush()
                    os.fsync(descriptor)
                os.rename(_COPY_TEMPORARY, REPORT_COPY_NAME, src_dir_fd=directory_fd, dst_dir_fd=directory_fd)
            finally:
                os.close(directory_fd)
        except BaseException:
            _discard_copy(root_fd, name)
            raise
        key = str(result_root)
        try:
            if _prune_due(key, len(body), max_bytes, max_count):
                count, total = _prune_report_copies(root_fd, when, max_bytes, days, max_count, keep=name)
                _note_pruned(key, count, total)
        except OSError:
            pass  # retention is best effort: the new copy stays
    finally:
        os.close(root_fd)


class WorkspaceService(core.ToolingService):
    analyze_skill = 'analyze'  # the packaged name (SPEC-054); the canonical one is `agent-braid-analyze`

    def __init__(self, identifier, config, registered_root=None):
        self.identifier = identifier
        self.registered_root = registered_root
        super().__init__(config)

    def invoke(self, name, args, cancelled, observation=None):
        envelope = super().invoke(name, args, cancelled, observation)
        if name == 'analyze-work' and envelope.get('status') == 'ok':
            self._keep_report_copy(envelope)
        return envelope

    def _keep_report_copy(self, envelope):
        """SPEC-061 REQ-006: keep a private local copy of the report for the viewer's watcher.

        Local only, never uploaded. The envelope is already final here and is never changed; any failure means
        no copy and records nothing (a path or request detail could be sensitive).
        """
        try:
            if self.registered_root is None:
                return
            result = envelope['result']
            if type(result) is dict and result.get('type') == 'evidence-artifact-reference':
                with self.lock:
                    data = self.artifacts[result['artifactId']].data
                result = json.loads(data)
            report = result['report']
            if type(report) is not dict:
                return
            write_report_copy(self.config.result_parent, self.registered_root, core._json_bytes(report))
        except Exception:
            pass

    def _base_uri(self, run_id, artifact_id):
        return self.external(core.ToolingService._base_uri(run_id, artifact_id))

    def _chunk_uri(self, artifact, offset):
        return self.external(core.ToolingService._chunk_uri(artifact, offset))

    def external(self, uri):
        return uri.replace('agent-braid://', f'agent-braid-plugin://{self.identifier}/', 1)

    def read_resource(self, uri, cancelled=None):
        prefix = f'agent-braid-plugin://{self.identifier}/'
        if not uri.startswith(prefix):
            raise core.ToolingError('Resource belongs to another workspace')
        return super().read_resource('agent-braid://' + uri[len(prefix):], cancelled)

    def capabilities(self):
        value = super().capabilities()
        value['resources'] = [self.external(uri) for uri in value['resources']]
        # The plugin surface advertises no prompts (SPEC-054 REQ-003) and keeps its alpha.4 bytes (SPEC-060 REQ-004):
        # the portable surface's v0.2 identifiers never reach the plugin resource.
        for key in ('prompts', 'deprecatedPrompts', 'envelopeSchemaVersion'):
            value.pop(key, None)
        value['schemaVersion'] = core.SCHEMA_VERSION
        return value


class _RouterRefusal(RegistryError):
    """A refusal the router raises itself, with fixed text that names no path: the caller gets its text and code.

    Every other registry, OS or value error keeps the generic summary, because its text can name a path.
    """


class _Admission:
    """Turns of one connection, over all its workspaces: some shared calls or a single one alone, in arrival order."""

    def __init__(self):
        self._changed = threading.Condition()
        self._queue = deque()
        self._running = 0
        self._alone = False

    def locked(self):
        """Whether a call holds a turn, as `threading.Lock.locked` answers."""
        return self._running > 0

    @contextmanager
    def turn(self, *, alone, cancelled, room=lambda running: True, clear=lambda running: None):
        """Hold a turn. `room(running)` says whether the evidence of one more call fits beside `running` others;
        for a call alone, once the evidence that can be given up is gone. `clear(running)` gives that up, as the
        turn starts."""
        ticket, deadline = object(), _monotonic() + ADMISSION_WAIT_SECONDS
        with self._changed:
            self._queue.append(ticket)
            try:
                while True:
                    if cancelled.is_set():  # a cancelled call leaves the queue; its client gets no answer
                        raise _RouterRefusal('Plugin call cancelled before its turn', code='cancelled')
                    if not room(0):  # the evidence left is never given up, so waiting for the running calls cannot help
                        raise _RouterRefusal('Plugin evidence inventory is full: read the evidence you still need, then '
                                             'reconnect the Agent Braid MCP server to continue', code='inventory-full')
                    if self._queue[0] is ticket and (not self._running or not (
                            alone or self._alone or self._running >= MAX_SHARED_CALLS) and room(self._running)):
                        break
                    if _monotonic() >= deadline:
                        raise _RouterRefusal('Plugin admission is busy: another call is running; send the same call again '
                                             'when it returns', code='admission-busy')
                    self._changed.wait(ADMISSION_POLL_SECONDS)
                clear(self._running)
                self._running += 1
                self._alone = alone
            finally:
                self._queue.remove(ticket)
                self._changed.notify_all()
        try:
            yield
        finally:
            with self._changed:
                self._running -= 1
                self._alone = False
                self._changed.notify_all()


def _reason_code(exc):
    """The stable refusal code of a registry or tooling error; any other exception is `other`. Never read from text."""
    return exc.code if isinstance(exc, (RegistryError, core.ToolingError)) else 'other'


def _plugin_version(plugin_root):
    """Native plugin version stamped by the build in the packaged manifest; None outside a package."""
    if plugin_root is None:
        return None
    try:
        value = json.loads((plugin_root / 'plugin.json').read_text(encoding='utf-8')).get('version')
    except (OSError, ValueError, AttributeError):
        return None
    return value if isinstance(value, str) else None


class PluginRouter:
    def __init__(self, home=None, plugin_root=None, *, tolerant=False):
        """`tolerant` (the server) starts with bootstrap status only when the registry cannot be used; else that raises."""
        self.home = home  # as it was given, or None, while the data directory is unknown: every look at it is then refused
        self.plugin_root = Path(plugin_root).resolve() if plugin_root else None
        self.plugin_version = _plugin_version(self.plugin_root)  # snapshot: the version of the running connection
        # A v0.1 registry (baseline None) serves bootstrap status only until setup migrates it.
        # The registry is read tolerantly: stale worktree roots and unsafe workspace rows are quarantined
        # individually, so one deleted worktree can never stop the other workspaces from serving.
        self.start_problem = None  # why the registry could not be used at start (tolerant only)
        try:
            self.home = home_path(home)
            found = self._inspect()
        except (RegistryError, OSError) as exc:
            if not tolerant:
                raise
            found, self.start_problem = None, self._problem(exc)
        self.baseline = found['value'] if found else None
        self._start_reason = None  # refusal bucket of the first workspace not served at start (telemetry only)
        self.baseline_digest = configuration_digest(self.baseline)
        self.snapshot = self.baseline or {'telemetry': 'off', 'workspaces': []}
        self.system_one, self.system_one_reason = self._system_one_mode(self.snapshot.get('systemOne', 'off'))
        self.services = {}
        self.unavailable = []
        self._unavailable_codes = {}
        for entry, code in zip(found['quarantined'], found['quarantinedCodes']) if found else ():
            self._start_reason = self._start_reason or code
            if entry['workspaceId']:
                self._unavailable_codes[entry['workspaceId']] = code
        for row in self.snapshot['workspaces']:
            try:
                config = core.ToolingConfig(Path(row['sourceRoot']), Path(row['resultRoot']),
                    grant_store=Path(row['grantStore']) if row['grantStore'] else None,
                    runtime_enabled=row['runtimeEnabled'],
                    worktree_roots=tuple(Path(p) for p in row['worktreeRoots']),
                    # Registered roots that are gone: they grant nothing, and a request that names one is told so.
                    stale_worktree_roots=tuple(Path(p) for p in found['declared'].get(row['workspaceId'], ())
                                               if p not in row['worktreeRoots']) if found else (),
                    telemetry=self.snapshot['telemetry'],
                    # Effective advise (valid owner go pinned to this manifest) also records shadow episodes
                    # and adds the DP-1 rule advice; every other state serves off or shadow.
                    system_one=self.system_one)
                self.services[row['workspaceId']] = WorkspaceService(row['workspaceId'], config, Path(row['resultRoot']))
            except (core.ToolingError, OSError) as exc:  # e.g. the source repository was deleted: isolate this workspace
                self.unavailable.append({'workspaceId': row['workspaceId'], 'reason': 'configuration rejected'})
                # A vanished root surfaces as FileNotFoundError from resolve(strict=True); codes never come from text.
                code = 'registry-root-missing' if isinstance(exc, FileNotFoundError) else _reason_code(exc)
                self._unavailable_codes[row['workspaceId']] = code
                self._start_reason = self._start_reason or code
        # One global admission bounds reservations across all workspace services.
        self.admission = _Admission()

    def _system_one_mode(self, configured):
        """SPEC-066 REQ-401: `advise` is effective only on a valid owner go; otherwise it falls back."""
        if configured == 'off':
            return 'off', 'configured'  # off reads no promotion registry and loads no System One module
        from . import system_one_promotion
        resolved, _ = system_one_promotion.inspect(self.home, configured, self._manifest_digest(configured))
        return resolved['activeMode'], resolved['reason']

    @staticmethod
    def _manifest_digest(configured):
        """Only advise compares a go with the pinned backend identity; shadow loads no extra module here."""
        if configured != 'advise':
            return None
        from . import system_one_shadow
        return system_one_shadow.EXPECTED_MANIFEST_DIGEST

    def _inspect(self):
        try:
            return inspect_registry(self.home)
        except MigrationRequired:
            return None

    def _problem(self, exc):
        """Why the registry cannot be used and how to repair it, from the refusal's class and code (never from error text)."""
        code = _reason_code(exc)
        if isinstance(exc, NoDataDirectory):
            return {'code': code, 'reason': 'The data directory is unsafe: it is not an absolute path',
                    'repair': 'Where the host is started, set AGENT_BRAID_HOME to an absolute path or unset it, and check that '
                              'HOME is an absolute path. Then start the host again'}
        directory, path = shlex.quote(str(self.home)), shlex.quote(str(self.home / 'registry.json'))
        aside = f'move {path} aside and run plugin setup again (results are kept)'
        if code == 'registry-shape':
            reason = 'The workspace registry is damaged or was written by another plugin version'
            repair = f'Update the plugin if an older version is installed; otherwise restore a copy of the file, or {aside}'
        else:
            reason = ('The workspace registry is a symbolic link, has the wrong type or is not private to its user'
                      if code == 'registry-unsafe-path' else 'The workspace registry could not be read')
            repair = (f'If the file is yours, run: chmod 700 {directory} && chmod 600 {path}. If a part of the path is '
                      f'a symbolic link, use the real path. Otherwise {aside}')
        return {'code': code, 'reason': reason, 'repair': f'{repair}. Then reconnect the Agent Braid MCP server'}

    def _recovered(self):
        """Workspaces not served at start because a directory was missing, whose directories exist now."""
        return {row['workspaceId'] for row in self.snapshot['workspaces']
                if self._unavailable_codes.get(row['workspaceId']) == 'registry-root-missing'
                and Path(row['sourceRoot']).is_dir() and Path(row['resultRoot']).is_dir()}

    def _inventory(self, kept=False):
        """(count, bytes) of the evidence this connection holds, over all its workspaces. With `kept`, only the
        evidence that is not given up: that of prepare, execute and recover, the newest status and verify of
        each run, and the newest artifact of each workspace, which is the result it answered last."""
        held = [service.inventory()[2 if kept else 0:][:2] for service in self.services.values()]
        return sum(count for count, _ in held), sum(size for _, size in held)

    @staticmethod
    def _fits(count, size, running):
        """Whether one more call fits beside `running` others when `count` artifacts of `size` bytes are stored.
        Beside a running call it also keeps the bytes that call may store free: until that call ends, the service
        counts both its stored evidence and its reservation."""
        calls = running + (2 if running else 1)
        return (count + running < core.MAX_INVENTORY_ARTIFACTS
                and size + calls * core.MAX_ARTIFACT_BYTES <= core.MAX_INVENTORY_BYTES)

    def _room(self, running):
        """Whether one more call fits beside `running` others. Alone, it fits once the evidence that can be given
        up is gone (`_clear`), so only the evidence that is kept counts. Beside a running call evidence is given up
        for the number of artifacts, not for the bytes that call reserves: every stored byte counts, and a call that
        does not fit waits."""
        if not running:
            return self._fits(*self._inventory(kept=True), 0)
        # Counted first: a running call that stores its evidence in between only makes the answer stricter.
        spare = sum(service.evictable_count() for service in self.services.values())
        count, size = self._inventory()
        return self._fits(count - spare, size, running)

    def _clear(self, running):
        """Give up evidence, the oldest of the connection first, until a call alone fits beside what is stored, and
        one artifact more for each of the `running` others. Never more than that: beside them the call was admitted
        because its bytes already fit."""
        def fits():
            count, size = self._inventory()
            return self._fits(count + running, size, 0)
        while not fits():
            oldest = [(order, identifier) for identifier, service in self.services.items()
                      if (order := service.oldest_evictable()) is not None]
            if not oldest or not self.services[min(oldest)[1]].evict_oldest():
                return

    def status(self):
        from . import system_one_promotion, system_one_shadow, tooling_telemetry  # lazy outside `serve`, which preloads them
        try:
            found, problem = self._inspect(), None
        except (RegistryError, OSError) as exc:
            found, problem = None, self._problem(exc)
        current = found['value'] if found else None
        configured_one = current.get('systemOne', 'off') if current else 'off'
        promotion = None if problem else system_one_promotion.status(
            self.home, configured_one, self._manifest_digest(configured_one))
        current_digest = configuration_digest(current)
        count, size = self._inventory()
        # version is the Python package; pluginVersion is the native plugin build (None outside a package).
        return {'schema': SCHEMA, 'version': __version__, 'pluginVersion': self.plugin_version,
                # reconnect-required: the registry this connection could not use at its start is repaired.
                'status': ('registry-unusable' if problem else 'migration-required' if current is None else
                           'configured' if self.services else 'reconnect-required' if self.start_problem else
                           'setup-required'),
                # A promotion or rollback recorded since this connection started also needs a reconnect, and so does
                # a workspace whose directories came back. An unusable registry needs its repair first.
                'reconnectRequired': (problem is None and (
                    current_digest != self.baseline_digest or bool(self._recovered())
                    or promotion['decisionPoints']['DP-1']['activeMode'] != self.system_one)),
                'registryProblem': problem,
                'baselineDigest': self.baseline_digest, 'currentDigest': current_digest,
                'telemetry': {'configuredMode': current['telemetry'] if current else 'off',
                              'activeMode': self.snapshot['telemetry'] if problem or self._still_counts(found) else 'off',
                              # Of this process: a shell can have another AGENT_BRAID_HOME, and registryHome is not this place.
                              'store': {'location': tooling_telemetry.display_location()},
                              'retentionDays': 30, 'automaticUpload': False},
                'systemOne': {'configuredMode': configured_one,
                              'activeMode': self.system_one, 'reason': self.system_one_reason,
                              'store': {'location': system_one_shadow.display_location(),
                                        'present': system_one_shadow.store_present()},
                              'episodeRetentionDays': system_one_shadow.RETENTION_DAYS,
                              # The registry as it is now; activeMode and reason are this connection's snapshot.
                              'promotion': promotion,
                              'executionAuthorization': False},
                'gitAvailable': shutil.which('git') is not None,
                'registryHome': str(self.home) if self.home else None,
                'bundledCli': str(self.plugin_root / 'launch') if self.plugin_root else None,
                'runtimeIncluded': bool(self.plugin_root and Path(sys.executable).resolve().is_relative_to(self.plugin_root)),
                'workspaces': copy.deepcopy(self.snapshot['workspaces']),
                # Path-free diagnostics of the registry as it is now: stale roots are inactive and excluded from
                # the digest, unsafe rows are not served; plugin setup --prune-stale repairs both.
                'staleWorktreeRoots': found['stale'] if found else [],
                'unsafeWorkspaces': found['quarantined'] if found else [],
                'unavailableWorkspaces': list(self.unavailable),
                'evidenceInventory': {'count': count, 'sizeBytes': size, 'maxCount': core.MAX_INVENTORY_ARTIFACTS,
                                      'maxSizeBytes': core.MAX_INVENTORY_BYTES},
                'executionAuthorization': False}

    def _require_current(self, identifier):
        """Refuse when the row of this workspace or a global consent changed; other workspaces do not matter.

        A deleted registered worktree only shrinks authority, so the snapshot keeps serving; a revoked root or
        any other change reconnects.
        """
        try:
            found = self._inspect()
        except (RegistryError, OSError) as exc:
            raise _RouterRefusal('The workspace registry cannot be used; read plugin-status for the cause and the repair',
                                 code=_reason_code(exc)) from exc

        if self.baseline is None and found is None:
            return  # still a v0.1 registry: reconnecting changes nothing until setup migrates it

        def only(value):
            return dict(value, workspaces=[row for row in value['workspaces'] if row['workspaceId'] == identifier])
        if found is not None:
            found = dict(found, value=only(found['value']),
                         stale=[entry for entry in found['stale'] if entry['workspaceId'] == identifier])
        if not not_grown(self.baseline and only(self.baseline), found) or identifier in self._recovered():
            raise RegistryStale('This workspace registration or the plugin consent changed since this connection started: '
                                'reconnect the Agent Braid MCP server, then read plugin-status (code reconnect-required)')

    def _refusal(self, name, message, identifier=None):
        return {'schemaVersion': SCHEMA, 'workspaceId': identifier, 'operation': name,
                'status': 'refused', 'summary': message, 'result': None, 'evidenceRefs': [],
                'limits': ['No effects admitted by this refusal'],
                'provenance': {'executionAuthorization': False}}

    def record_start(self):
        """Count one serve-start (SPEC-047 lifecycle) once the registry passed schema, privacy and shape validation.

        Called by `serve` only, never by construction, so doctor and status reads are not counted. Nothing is
        written when consent is not local; a registry that failed those checks never reaches here.
        """
        if self.baseline is None or self.snapshot['telemetry'] != 'local':
            return
        from .tooling_telemetry import record_lifecycle
        record_lifecycle('serve-start', 'refused' if self._start_reason else 'ok', self._start_reason)

    def _still_counts(self, found):
        """Whether this connection, which started with the consent, still has it in the registry as it is now.

        A missing registry, after `plugin delete-data`, is no consent. The value applies to this connection only downwards:
        a consent that is given later still needs a reconnect.
        """
        return self.snapshot['telemetry'] == 'local' and found is not None and found['value']['telemetry'] == 'local'

    def _may_count(self):
        """The same, read just before each write. A registry that cannot be read withdraws nothing: its refusals are counted."""
        try:
            return self._still_counts(self._inspect())
        except (RegistryError, OSError):
            return True

    def invoke(self, name, args, cancelled):
        """The one owner of plugin call measurement: services only report their refusal reason into it."""
        if self.snapshot['telemetry'] != 'local':
            return self._dispatch(name, args, cancelled, None)
        from .tooling_telemetry import mcp_operation, observe
        operation = mcp_operation(name)
        with observe('local', 'mcp', operation, allowed=self._may_count) as observation:
            envelope = self._dispatch(name, args, cancelled, observation)
            observation.complete(operation, envelope, cancelled)
            return envelope

    def _dispatch(self, name, args, cancelled, observation):
        try:
            try:
                core._bounded_input(args)
            except core.ToolingError as exc:
                raise _RouterRefusal(str(exc), code=exc.code) from exc
            if not isinstance(args, dict):
                raise _RouterRefusal('Tool arguments must be an object', code='arguments-invalid')
            if name in BOOTSTRAP_TOOLS:
                if args:
                    raise _RouterRefusal('Bootstrap tools accept no arguments', code='arguments-invalid')
                return {'schemaVersion': SCHEMA, 'workspaceId': None, 'operation': name,
                        'status': 'ok', 'summary': 'Read-only plugin configuration status',
                        'result': self.status(), 'evidenceRefs': [], 'limits': ['Registration is not execution authority'],
                        'provenance': {'executionAuthorization': False}}
            identifier = args.get('workspaceId')
            select = 'Select an explicitly registered workspaceId using workspaces; run setup if none exists'
            if not isinstance(identifier, str):
                raise _RouterRefusal(select, code='arguments-invalid')
            self._require_current(identifier)
            if identifier in self._unavailable_codes and identifier not in self.services:
                raise _RouterRefusal('This registered workspace is unavailable; read plugin-status, then repair or remove it with setup',
                                     code=self._unavailable_codes[identifier])
            if identifier not in self.services:
                raise _RouterRefusal(select, code='workspace-unregistered')
            service = self.services[identifier]
            with self.admission.turn(alone=name not in SHARED_TOOLS, cancelled=cancelled, room=self._room,
                                     clear=self._clear):
                self._require_current(identifier)  # the registration may have changed while this call waited
                value = service.invoke(name, {k: v for k, v in args.items() if k != 'workspaceId'}, cancelled, observation)
                return dict(value, schemaVersion=SCHEMA, workspaceId=identifier)
        except (RegistryStale, _RouterRefusal) as exc:
            if observation is not None:
                observation.reason = exc.code
            identifier = args.get('workspaceId') if isinstance(args, dict) else None
            refusal = self._refusal(name, str(exc), identifier if isinstance(identifier, str) and identifier in self.services else None)
            return dict(refusal, result={'code': exc.code})
        except (RegistryError, core.ToolingError, OSError, TypeError, ValueError) as exc:
            if observation is not None:
                observation.reason = _reason_code(exc)
            return self._refusal(name, 'Plugin request refused: check workspace, arguments, registry and reconnect state')

    def read_resource(self, uri, cancelled=None):
        if len(uri.encode('utf-8')) > 1100:
            raise core.ToolingError('Resource selector exceeds its limit')
        parsed = urlsplit(uri)
        if parsed.scheme != 'agent-braid-plugin' or parsed.netloc not in self.services or parsed.query or parsed.fragment:
            raise core.ToolingError('Unknown plugin resource')
        self._require_current(parsed.netloc)
        return self.services[parsed.netloc].read_resource(uri, cancelled)


def tool_listing(router, types):
    """The plugin's tool definitions: every delegated tool gains a required top-level `workspaceId`.

    The injection writes into `properties` and `required` of each inputSchema, so every delegated schema
    keeps a plain-object top level; per-kind request schemas stay nested under `request` (SPEC-069 A1).
    """
    definitions = {}
    for service in router.services.values():
        for definition in core._tool_definitions(service, types):
            definition.input_schema['properties']['workspaceId'] = {'type': 'string'}
            definition.input_schema['required'].append('workspaceId')
            definition.output_schema['properties']['schemaVersion'] = {'const': SCHEMA}
            definition.output_schema['properties']['workspaceId'] = {'type': ['string', 'null']}
            definitions[definition.name] = definition
    for name in BOOTSTRAP_TOOLS:
        definitions[name] = types.Tool(name=name, description='Read-only setup status, bundled CLI location and registered workspace IDs. No registration or grant effects.',
            inputSchema={'type': 'object', 'properties': {}, 'additionalProperties': False},
            annotations=types.ToolAnnotations(readOnlyHint=True, openWorldHint=False))
    return list(definitions.values())


INSTRUCTIONS = ('First read plugin-status/workspaces. Run the packaged setup skill when setup is required. Every '
                'delegated tool requires an explicit registered workspaceId. Never infer roots or grant authority. '
                'Registry changes require reconnecting.')
# An experiment build may carry SURFACE_OVERRIDES_NAME in its plugin root: `_meta` for named tools and a sentence
# appended to the server instructions. Shipped builds carry none, so the served tools and instructions keep their bytes.
SURFACE_OVERRIDES_NAME = 'surface-overrides.json'
SURFACE_OVERRIDES_SCHEMA = 'agent-braid-plugin-surface-overrides/v1'
_SURFACE_OVERRIDES_MAX_BYTES = 64 * 1024
_SURFACE_SUFFIX_MAX_CHARS = 2048


def _surface_overrides(plugin_root):
    """(tool `_meta` by tool name, instruction suffix) of an experiment build, or None; an invalid file refuses."""
    if plugin_root is None:
        return None
    path = Path(plugin_root) / SURFACE_OVERRIDES_NAME
    if not os.path.lexists(path):
        return None
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(descriptor, 'rb') as stream:
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            raise ValueError('Surface overrides are not a regular file')
        payload = stream.read(_SURFACE_OVERRIDES_MAX_BYTES + 1)
    if len(payload) > _SURFACE_OVERRIDES_MAX_BYTES:
        raise ValueError('Surface overrides exceed their size limit')
    try:
        value = json.loads(payload)
    except RecursionError as exc:
        raise ValueError('Surface overrides nest too deeply') from exc
    if (not isinstance(value, dict) or set(value) != {'schema', 'toolMeta', 'instructionsSuffix'}
            or value['schema'] != SURFACE_OVERRIDES_SCHEMA):
        raise ValueError('Unknown surface overrides')
    meta, suffix = value['toolMeta'], value['instructionsSuffix']
    if (not isinstance(meta, dict) or not all(isinstance(name, str) and isinstance(item, dict) and item
                                              and all(isinstance(key, str) for key in item)
                                              for name, item in meta.items())
            or not isinstance(suffix, str) or len(suffix) > _SURFACE_SUFFIX_MAX_CHARS or not (meta or suffix)):
        raise ValueError('Invalid surface overrides')
    return meta, suffix


def _with_tool_meta(tools, meta):
    for tool in tools:
        if tool.name in meta:
            tool.meta = copy.deepcopy(meta[tool.name])
    return tools


def create_server(router):
    if version('mcp') != '2.3.0':
        raise RuntimeError('Plugin requires the bundled mcp==2.3.0 SDK')
    from mcp.server import Server
    import mcp.types as types

    overrides = _surface_overrides(getattr(router, 'plugin_root', None))
    calls = ThreadPoolExecutor(MAX_CALL_THREADS, thread_name_prefix='plugin-call')

    async def list_tools(_ctx, _params):
        tools = tool_listing(router, types)
        return types.ListToolsResult(tools=tools if overrides is None else _with_tool_meta(tools, overrides[0]))

    async def call_tool(_ctx, params):
        event = threading.Event()
        worker = asyncio.get_running_loop().run_in_executor(
            None if params.name in BOOTSTRAP_TOOLS else calls, router.invoke, params.name, params.arguments or {}, event)
        try:
            async with asyncio.timeout(core.CALL_TIMEOUT_SECONDS):
                result = await asyncio.shield(worker)
        except BaseException:
            await core._settle_cancelled_worker(worker, event)
            raise
        return types.CallToolResult(content=[types.TextContent(text=core._json_bytes(result).decode())],
                                    structuredContent=result, isError=result['status'] in {'refused', 'error'})

    async def list_resources(_ctx, _params):
        values = []
        for service in router.services.values():
            values.append(types.Resource(name=f'{service.identifier}-capabilities', uri=service.external('agent-braid://capabilities'), mimeType='application/json'))
            with service.lock:
                for artifact in service.artifacts.values():
                    values.append(types.Resource(name=f'{service.identifier}-{artifact.artifact_id}',
                        uri=service._base_uri(artifact.run_id, artifact.artifact_id), mimeType='application/json'))
        return types.ListResourcesResult(resources=values)

    async def list_resource_templates(_ctx, _params):
        return types.ListResourceTemplatesResult(resourceTemplates=[])

    async def read_resource(_ctx, params):
        event = threading.Event()
        worker = asyncio.create_task(asyncio.to_thread(router.read_resource, str(params.uri), event))
        try:
            async with asyncio.timeout(core.CALL_TIMEOUT_SECONDS):
                mime, value = await asyncio.shield(worker)
        except BaseException:
            await core._settle_cancelled_worker(worker, event)
            raise
        return types.ReadResourceResult(contents=[types.TextResourceContents(uri=str(params.uri), mimeType=mime, text=value)])

    server = Server('agent-braid-plugin', version=__version__,
        instructions=INSTRUCTIONS if overrides is None or not overrides[1] else f'{INSTRUCTIONS} {overrides[1]}',
        on_list_tools=list_tools, on_call_tool=call_tool,
        on_list_resources=list_resources, on_read_resource=read_resource,
        on_list_resource_templates=list_resource_templates)
    core.answer_refused_frames(server, types)
    return server


def _preload():
    """Import now what calls import later: an update can delete the directory this server runs from."""
    from . import system_one_dp1_rule, system_one_promotion, system_one_shadow, tooling_telemetry, units  # noqa: F401


async def serve(home=None, plugin_root=None):
    core.drop_opentelemetry_variables()
    from mcp.server.stdio import stdio_server
    _preload()
    router = PluginRouter(home, plugin_root, tolerant=True)
    if router.start_problem:  # the host log keeps the cause, and the telemetry audit still counts the refused start
        print(f"plugin refused: {router.start_problem['reason']}; serving plugin-status only", file=sys.stderr)
    server = create_server(router)  # an SDK mismatch raises here: that start served nothing and is not counted
    router.record_start()
    bounded = core._BoundedInput(getattr(sys.stdin, 'buffer', sys.stdin))
    async with stdio_server(stdin=bounded) as (reader, writer):
        bounded.output = writer
        await server.run(reader, writer, server.create_initialization_options())
