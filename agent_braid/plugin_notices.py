# SPDX-License-Identifier: AGPL-3.0-only
"""The files of the notices companion: its mode, its two switches, its record and its temporary directories.

The rules are in SPEC-094 ("Modes", "The notice record" and reading I-9). `hook-check` reads the mode and appends to
the record; it never reads the record. Only the operator commands `plugin notices` and `plugin delete-data` do.
"""
from __future__ import annotations

from collections import Counter
from contextlib import suppress
import os
from pathlib import Path
import re
import secrets
import shutil
import stat
import tempfile
import time

from . import plugin_registry as registry, private_place

DIRECTORY = 'notify'
MODE, INBOX, INBOX_TEXT = 'mode', 'inbox', 'inbox-text'
MODES = ('off', 'audit', 'warn')
SWITCH = ('off', 'on')
# File, its values, its value without a file. Any other content, or a file that cannot be read, is `off`.
_SETTINGS = {MODE: (MODES, 'warn'), INBOX: (SWITCH, 'on'), INBOX_TEXT: (SWITCH, 'off')}

LOG, OLD_LOG = 'notices.log', 'notices.log.1'
STARTED, SIZE_ROTATED = 'notices.log.started', 'notices.log.size-rotated'  # empty; only their time says something
MAX_LOG_BYTES = 256 * 1024
WEEK = 7 * 24 * 3600

RECORD_SCHEMA = 'agent-braid-notify-record/v0.1'
STATUS_SCHEMA = 'agent-braid-notify-status/v0.1'
CONFLICT, SHARED, CONFLICT_AND_SHARED = ('textual-conflict', 'shared-files-clean-merge',
                                         'textual-conflict-and-shared-files')
ERRORS = ('malformed-input', 'over-bound', 'timeout', 'internal', 'registry-unreadable', 'git-unavailable',
          'runtime-not-found', 'child-failed', 'output-rejected')
RECORD = re.compile(
    re.escape(RECORD_SCHEMA) + r' false [A-Za-z0-9-]{1,32} \d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z unobserved (?P<handler>H[1-6])'
    r' (?P<mode>audit|warn) (?P<decision>no-opinion|additionalContext) (?P<wouldDecision>would-warn|none)'
    rf" (?P<code>{CONFLICT}|{SHARED}|{CONFLICT_AND_SHARED}|guard-error:(?:{'|'.join(ERRORS)}))")

TEMPORARY_PREFIX = 'agent-braid-hook-check-'
TEMPORARY_AGE = 600


def _directory(home: Path) -> Path | None:
    """`notify` when it and the home are private directories of this user, None when one is missing; else an OSError.

    In a home that others can write, they choose what `notify` is, also between a look at it and the use of it.
    """
    path = home / DIRECTORY
    try:
        registry._private(home, directory=True)
        info = path.lstat()
    except FileNotFoundError:
        return None
    except registry.RegistryError as exc:
        raise PermissionError(f'{home}: {exc}') from None
    if not stat.S_ISDIR(info.st_mode) or private_place.private(path, info):
        raise PermissionError(f'{path} must be a directory of this user with mode 700, and no access list may let others in')
    return path


def setting(home: Path, name: str) -> tuple[str, str, bool]:
    """Value, source (`user` with a file, `default` without) and whether the file could be read."""
    values, default = _SETTINGS[name]
    path = home / DIRECTORY / name
    try:
        if _directory(home) is None:
            return default, 'default', True
        if not stat.S_ISREG(path.lstat().st_mode):
            return 'off', 'user', False
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
        try:
            word = os.read(descriptor, 32).removesuffix(b'\n')
        finally:
            os.close(descriptor)
    except FileNotFoundError:
        return default, 'default', True
    except OSError:
        return 'off', 'user', False
    return next((value for value in values if value.encode() == word), 'off'), 'user', True


def store(home: Path, name: str, value: str) -> None:
    """Write one setting whole or not at all."""
    registry._safe(home, directory=True)
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    registry._owned(home, directory=True)
    path = _directory(home)
    if path is None:
        path = home / DIRECTORY
        path.mkdir(mode=0o700)
    descriptor, temporary = tempfile.mkstemp(prefix='.setting-', dir=path)
    try:
        with os.fdopen(descriptor, 'w') as stream:
            stream.write(value + '\n')
        os.replace(temporary, path / name)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def _info(path: Path) -> os.stat_result | None:
    try:
        return path.lstat()
    except FileNotFoundError:
        return None


def _mark(path: Path) -> None:
    """Replace an empty marker file, so that its modification time is now."""
    path.unlink(missing_ok=True)
    try:
        os.close(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600))
    except FileExistsError:
        pass  # another run has just made it


def _rotate(directory: Path) -> None:
    """Start a new record when the current one is full or a week old, from what `lstat` says and nothing else.

    There is no lock. Two runs that find the same full file at the same moment can rotate twice, and the lines that the
    first one moved aside are then lost; the look and the rename stand together to keep that moment short.
    """
    log, old, started = directory / LOG, directory / OLD_LOG, _info(directory / STARTED)
    now = time.time()
    info = _info(log)
    if info is not None:
        full = info.st_size > MAX_LOG_BYTES
        # Without its marker the wrapper wrote the first line; the last write is then the only time there is.
        if full or now - (started or info).st_mtime > WEEK:
            try:
                os.rename(log, old)
            except FileNotFoundError:
                pass  # another run has just rotated it
            if full:
                _mark(directory / SIZE_ROTATED)
            info = None
    if info is None or started is None:
        _mark(directory / STARTED)
    aside = _info(old)
    if aside is not None and now - aside.st_mtime > WEEK:
        old.unlink(missing_ok=True)


def append(home: Path, handler: str, mode: str, code: str, *, notified: bool = False) -> None:
    """One line for a would-notice, a notice, a check that found shared files, or a failure (`guard-error:...`).

    Nothing in the line comes from a hook input or a repository. The home is not created: without one there is no
    registered repository either.
    """
    directory = _directory(home)
    if directory is None:
        directory = home / DIRECTORY
        directory.mkdir(mode=0o700, exist_ok=True)
    line = ' '.join((RECORD_SCHEMA, 'false', f'{time.time_ns():x}-{secrets.token_hex(4)}',
                     time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'unobserved', handler, mode,
                     'additionalContext' if notified else 'no-opinion',
                     'would-warn' if code in (CONFLICT, CONFLICT_AND_SHARED) else 'none', code))
    if not RECORD.fullmatch(line):
        raise ValueError('The record line does not match its grammar')
    _rotate(directory)
    descriptor = os.open(directory / LOG, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK
                         | os.O_CLOEXEC, 0o600)
    try:
        if os.write(descriptor, line.encode() + b'\n') != len(line) + 1:
            raise OSError('The record line was cut')  # a full disk can take a part of it, and a notice needs its line
    finally:
        os.close(descriptor)


def _temporary_parent() -> Path:
    """The system temporary directory. `tempfile.gettempdir()` is not used: it tries out directories by writing."""
    configured = os.environ.get('TMPDIR', '')
    return Path(os.path.realpath(configured if os.path.isabs(configured) else '/tmp'))


def _holds(outer, inner) -> bool:
    """Whether `inner` is `outer` or below it, by its name or by what is on disk: a disk can ignore the case of a name."""
    if Path(inner).is_relative_to(outer):
        return True
    with suppress(OSError, ValueError):  # a root that is missing, or not a path at all
        info, real = os.stat(outer), Path(os.path.realpath(inner))
        for place in (real, *real.parents):
            with suppress(OSError):
                if os.path.samestat(info, place.stat()):
                    return True
    return False


def touches(path: Path, roots) -> bool:
    """Whether removing `path` would change something in one of `roots`: it is there, or it holds the root."""
    return any(_holds(root, path) or _holds(path, root) for root in roots)


def new_temporary(roots) -> Path:
    """Create the private directory of one check. An existing name, or a place inside one of `roots`, is an OSError."""
    parent = _temporary_parent()
    if any(_holds(root, parent) for root in roots):
        raise PermissionError('The system temporary directory is inside a registered workspace')
    path = parent / f'{TEMPORARY_PREFIX}{secrets.token_hex(8)}'
    path.mkdir(mode=0o700)
    return path


def leftovers(ours=lambda name: name.startswith(TEMPORARY_PREFIX)) -> list[tuple[Path, bool]]:
    """Directories that a killed check left, each with whether it is old enough to be sure that the check ended.

    `ours` tells their names; `plugin delete-data` also asks for those of an analysis.

    The place can be shared with other users, so only a real directory of this user with mode 700 counts.
    """
    found = []
    try:
        entries = [entry for entry in _temporary_parent().iterdir() if ours(entry.name)]
    except OSError:
        return found
    for path in sorted(entries):
        info = _info(path)
        if (info is not None and stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid()
                and stat.S_IMODE(info.st_mode) == 0o700):
            found.append((path, time.time() - info.st_mtime > TEMPORARY_AGE))
    return found


def sweep(roots) -> None:
    """Remove what killed checks left, but nothing in a workspace: `roots` is every root that the registry names.

    `rmtree` refuses a link and does not follow one.
    """
    for path, old in leftovers():
        if old and not touches(path, roots):
            shutil.rmtree(path, ignore_errors=True)


def _time(info: os.stat_result) -> str:
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(info.st_mtime))


_MEANING = {CONFLICT: 'checks at which a conflict existed',
            CONFLICT_AND_SHARED: 'checks at which a conflict existed, and other pairs shared files and merged cleanly',
            SHARED: 'checks at which pairs shared files and merged cleanly, without a conflict'}


def _meaning(handler: str, code: str) -> str:
    """H1 writes one line at every turn end while a conflict lasts, so its counts are not numbers of conflicts."""
    if code == 'guard-error:runtime-not-found':
        return "the main plugin was not found; see 'If it stays silent' in the companion README"
    if code not in _MEANING:
        if handler in ('H1', 'H2'):
            return 'failures; nothing was sent'
        return 'failures; the inbox may have missed an event'  # a request can leave before its answer fails
    return f"{'end-of-turn' if handler == 'H1' else 'integration'} {_MEANING[code]}"


def status(home: Path) -> dict:
    """What the operator sees: the settings, and the retained record as counts."""
    settings = {name: setting(home, name) for name in _SETTINGS}
    mode, source, _ = settings[MODE]
    problems = [f'{home / DIRECTORY / name} could not be read, which counts as off'
                for name, (_, _, readable) in settings.items() if not readable]
    counts, unrecognized, rotated = Counter(), 0, None
    try:
        directory = _directory(home)
        for name in (OLD_LOG, LOG) if directory else ():
            if _info(directory / name) is None:
                continue
            descriptor = os.open(directory / name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
            with os.fdopen(descriptor, 'rb') as stream:
                raw = stream.read(4 * MAX_LOG_BYTES)
            for line in raw.decode('ascii', 'replace').splitlines():
                match = RECORD.fullmatch(line)
                if match:
                    counts[match.group('handler', 'mode', 'decision', 'wouldDecision', 'code')] += 1
                else:
                    unrecognized += 1
        marker = _info(directory / SIZE_ROTATED) if directory else None
        rotated = _time(marker) if marker else None
    except OSError as exc:
        problems.append(f'The record could not be read: {exc.strerror or exc}')
    shared = sum(count for key, count in counts.items() if key[4] in (SHARED, CONFLICT_AND_SHARED))
    return {
        'schema': STATUS_SCHEMA, 'state': 'advisory', 'mode': mode, 'modeSource': source,
        'inbox': settings[INBOX][0], 'inboxText': settings[INBOX_TEXT][0],
        'counts': [dict(zip(('handler', 'mode', 'decision', 'wouldDecision', 'code'), key), count=count,
                        meaning=_meaning(key[0], key[4])) for key, count in sorted(counts.items())],
        'failures': sum(count for key, count in counts.items() if key[4].startswith('guard-error:')),
        'sharedFiles': f'Pairs that changed the same files and merged cleanly were seen in {shared} check(s). '
                       'A clean merge does not show that the work is independent.',
        **({'unrecognizedLines': unrecognized} if unrecognized else {}),
        **({'lastRotationBySize': rotated} if rotated else {}),
        **({'problems': problems} if problems else {}),
        'executionAuthorization': False,
    }


def run(args, home: Path) -> dict:
    """`plugin notices`: apply what was asked, then answer with the status."""
    changes = {name: value for name, value in ((MODE, args.mode), (INBOX, args.inbox), (INBOX_TEXT, args.inbox_text))
               if value}
    if args.reset and changes:
        raise registry.RegistryError('--reset returns to the defaults; use it alone')
    if args.reset:
        directory = _directory(home)
        for name in _SETTINGS if directory else ():
            (directory / name).unlink(missing_ok=True)
    for name, value in changes.items():
        store(home, name, value)
    return status(home)
