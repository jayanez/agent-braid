# SPDX-License-Identifier: AGPL-3.0-only
"""Private user workspace registration; discovery never grants access."""
from __future__ import annotations

from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shlex
import stat
import subprocess
import sys
import tempfile
import threading

from . import git_place, private_place
from .git_analysis_env import GIT_TOO_OLD, GIT_UNREADABLE, MINIMUM_GIT, absolute_search_path, parse_git_version

SCHEMA_FAMILY = 'agent-braid-plugin-registry/'
SCHEMA = SCHEMA_FAMILY + 'v0.2'
LEGACY_SCHEMA = SCHEMA_FAMILY + 'v0.1'
TELEMETRY_MODES = ('off', 'local')
SYSTEM_ONE_MODES = ('off', 'shadow', 'advise')
LIGHTNING_MODES = ('off', 'lab')
OPTIONAL_KEYS = {'systemOne', 'lightning'}
MAX_BYTES = 256 * 1024
MAX_WORKSPACES = 64
REGISTRY_NAME = 'registry.json'
BACKUP_NAME = 'registry.json.bak'  # a copy of the last registry that `apply` wrote; no reader serves it
EARLIER_NAME = 'registry.json.earlier'  # that copy, when `apply` found no registry beside it; no reader serves it either


class RegistryError(ValueError):
    """An unsafe or stale registration is refused.

    `code` is a closed refusal bucket (the telemetry `refusal-reason` vocabulary), chosen where the error
    is raised; it is never derived from the message. Unclassified raise sites keep `other`.
    `repair`, when known, is {'path', 'note', 'command'} for the setup CLI and doctor. It names a path, so it
    stays out of the message, which other surfaces show.
    """
    code = 'other'
    repair: dict | None = None

    def __init__(self, message: str = '', code: str | None = None):
        super().__init__(message)
        if code is not None:
            self.code = code


class RegistryStale(RegistryError):
    """The registry changed effectively since this connection snapshotted it."""
    code = 'reconnect-required'


class MigrationRequired(RegistryError):
    """A valid alpha.2 registry must be migrated through a setup preview."""
    code = 'migration-required'


class RegistryNewer(RegistryError):
    """A well-formed registry with a schema, member or mode this version does not know: a newer one may own it."""


class NoDataDirectory(RegistryError):
    """The configuration names no absolute data directory, so there is no place to look for a registry."""
    code = 'registry-unsafe-path'

    def __init__(self):
        super().__init__('The data directory is not an absolute path; correct --home, AGENT_BRAID_HOME or HOME')


class GitMissing(RegistryError):
    """No working git; this says nothing about the selected directory."""

    def __init__(self):
        super().__init__('Git was not found on PATH or does not run; install Git, then run the same command again')


class GitTimeout(RegistryError):
    """Git did not answer in time; this too says nothing about the selected directory."""


def default_home() -> Path:
    if sys.platform == 'darwin':
        return Path.home() / 'Library/Application Support/AgentBraid'
    data = Path(os.environ.get('XDG_DATA_HOME', ''))
    # The XDG rules: a value that is empty or not absolute counts as unset.
    return (data if data.is_absolute() else Path.home() / '.local/share') / 'agent-braid'


def home_path(value: Path | None = None) -> Path:
    try:
        if value is not None:
            return Path(value).expanduser().absolute()
        configured = os.environ.get('AGENT_BRAID_HOME')
        home = Path(configured).expanduser() if configured else default_home()
    except RuntimeError:  # `~name` of a user that does not exist
        raise NoDataDirectory from None
    if not home.is_absolute():  # it would be below the working directory, which a server or a hook gets from its session
        raise NoDataDirectory
    return home


def _safe(path: Path, *, directory: bool | None = None) -> Path:
    path = path.expanduser().absolute()
    if path.resolve(strict=False) != path:
        raise RegistryError('Use a canonical path without symlinks or traversal', code='registry-unsafe-path')
    for part in (path, *path.parents):
        if part.is_symlink():
            raise RegistryError('Symbolic links are not allowed in owned paths', code='registry-unsafe-path')
    if path.exists() and directory is not None:
        mode = path.stat().st_mode
        expected = stat.S_ISDIR(mode) if directory else stat.S_ISREG(mode)
        if not expected:
            raise RegistryError('Unexpected file type in owned path', code='registry-unsafe-path')
    return path


def _private(path: Path, *, directory: bool) -> None:
    _safe(path, directory=directory)
    if private_place.private(path, path.stat()):
        raise RegistryError('Owned plugin state must be private to its user', code='registry-unsafe-path')


def _repair(path: Path, note: str, *command) -> dict:
    return {'path': str(path), 'note': note, 'command': shlex.join(str(part) for part in command)}


def _mode_repair(path: Path, *, directory: bool) -> dict:
    mode = '700' if directory else '600'
    return _repair(path, f'it must have mode {mode}', 'chmod', mode, path)


_VOLUME_NOTE = 'it is on a volume that ignores who owns a file, so every user of this computer can change it'


def _owners_on(path: Path) -> tuple:
    """The command that makes the volume of `path` keep to its owners; for one of APFS or Mac OS Extended only."""
    volume = next(place for place in (path, *path.parents) if os.path.ismount(place))
    return 'sudo', 'diskutil', 'enableOwnership', volume


def _owned(path: Path, *, directory: bool) -> None:
    """`_private` for the registry's own files: a wrong owner, mode or access list also carries its repair."""
    try:
        _private(path, directory=directory)
    except RegistryError as exc:
        if not path.is_symlink() and path.is_dir() == directory:
            how = private_place.private(path, path.stat())
            exc.repair = (_repair(path, 'it must belong to the current user', 'ls', '-ld', path) if how == 'owner' else
                          _repair(path, 'its access list lets another user in', 'chmod', '-N', path) if how == 'list' else
                          _repair(path, _VOLUME_NOTE, *_owners_on(path)) if how == 'volume' else
                          _mode_repair(path, directory=directory))
        raise


def state_repairs(home: Path, rows) -> list[dict]:
    """Read-only: a repair for each owned path that `apply` would refuse although the registry itself can be read."""
    repairs = []
    for path, directory in ((home / 'registry.lock', False), (home / 'results', True),
                            *((Path(row['resultRoot']), True) for row in rows)):
        if not os.path.lexists(path):
            continue
        try:
            _owned(path, directory=directory)
        except RegistryError as exc:
            repairs.append(exc.repair or _repair(path, str(exc), 'ls', '-ld', path))
        else:
            if not os.access(path, os.R_OK | os.W_OK | (os.X_OK if directory else 0)):
                repairs.append(_mode_repair(path, directory=directory))
    return repairs


def _bytes(value) -> bytes:
    return (json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False, indent=2) + '\n').encode()


def _hash(raw: bytes | None) -> str | None:
    return hashlib.sha256(raw).hexdigest() if raw is not None else None


def _raw(home: Path, name: str = REGISTRY_NAME) -> bytes | None:
    _safe(home, directory=True)
    if home.exists():
        _owned(home, directory=True)
    path = home / name
    _safe(path, directory=False)
    if not path.exists():
        return None
    _owned(path, directory=False)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, 'rb') as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise RegistryError('Registry exceeds its 256 KiB limit', code='registry-shape')
    return raw


def _pairs(items):
    value = {}
    for key, item in items:
        if key in value:
            raise RegistryError('Duplicate registry member', code='registry-shape')
        value[key] = item
    return value


def _worktree_root(item, index: int, home: Path) -> bool:
    """Classify one declared worktree root: True when live, False when stale (missing).

    Anything else wrong with a root makes its whole workspace unsafe; the reason names the root index and
    the condition, never the path.
    """
    label = f'Worktree root {index}'
    if not isinstance(item, str):
        raise RegistryError(f'{label}: not an absolute path', code='registry-shape')
    if not Path(item).is_absolute():
        raise RegistryError(f'{label}: not an absolute path', code='registry-unsafe-path')
    try:
        root = _safe(Path(item), directory=True)
    except RegistryError as exc:
        raise RegistryError(f'{label}: {exc}', code=exc.code) from exc
    if root.is_relative_to(home) or home.is_relative_to(root):
        raise RegistryError(f'{label}: overlaps plugin state', code='registry-unsafe-path')
    return root.is_dir()


def _workspace(value: dict, home: Path) -> list[int]:
    """Validate one workspace row; return the indices of its stale (missing) worktree roots.

    A missing worktree root is not an error: ephemeral worktrees are routinely deleted.
    """
    keys = {'workspaceId', 'sourceRoot', 'resultRoot', 'runtimeEnabled', 'grantStore', 'worktreeRoots'}
    if not isinstance(value, dict) or set(value) != keys:
        raise RegistryError('Unknown workspace shape', code='registry-shape')
    source = _safe(Path(value['sourceRoot']), directory=True)
    identifier = hashlib.sha256(str(source).encode()).hexdigest()[:32]
    if value['workspaceId'] != identifier:
        raise RegistryError('Workspace identity does not match its canonical source', code='registry-shape')
    if source == home or source.is_relative_to(home) or home.is_relative_to(source):
        raise RegistryError('Plugin state and source roots must not overlap', code='registry-unsafe-path')
    result = _safe(Path(value['resultRoot']), directory=True)
    if result != home / 'results' / identifier:
        raise RegistryError('Unknown workspace result root', code='registry-shape')
    if type(value['runtimeEnabled']) is not bool or not isinstance(value['worktreeRoots'], list):
        raise RegistryError('Unknown workspace capability configuration', code='registry-shape')
    if len(value['worktreeRoots']) > MAX_WORKSPACES:
        raise RegistryError('Too many worktree roots', code='registry-shape')
    stale = [index for index, item in enumerate(value['worktreeRoots']) if not _worktree_root(item, index, home)]
    grant = value['grantStore']
    if value['runtimeEnabled'] and grant is None:
        raise RegistryError('Runtime requires an explicit existing grant store', code='grant-missing')
    if grant is not None:
        grant_path = _safe(Path(grant), directory=True)
        if not grant_path.is_dir():
            raise RegistryError('Grant store must exist outside source and plugin state', code='grant-missing')
        if any(grant_path.is_relative_to(p) or p.is_relative_to(grant_path) for p in (source, home)):
            raise RegistryError('Grant store must exist outside source and plugin state', code='registry-unsafe-path')
    return stale


def _consent(value, modes: tuple[str, ...], refusal: str) -> None:
    if value not in modes:
        raise (RegistryNewer if isinstance(value, str) else RegistryError)(refusal, code='registry-shape')


def _row_id(row) -> str | None:
    """A row's workspace id for reporting, only when well formed; never echo other row content."""
    identifier = row.get('workspaceId') if isinstance(row, dict) else None
    ok = isinstance(identifier, str) and len(identifier) == 32 and all(c in '0123456789abcdef' for c in identifier)
    return identifier if ok else None


def _inspect(raw: bytes | None, home: Path, *, migrate: bool = False) -> dict:
    """Tolerant decode: structural problems raise, but a bad workspace row is quarantined on its own.

    Returns `value` (the effective registry: only safe rows and only live worktree roots, which is what the
    digest and the services see), `declared` (workspaceId -> every worktree root in file order, so setup can
    preserve stale ones), `stale` and `quarantined` (path-free diagnostics). Whole-registry problems (schema,
    consent, duplicate members or workspace ids, size, privacy) stay fatal: no row can be trusted then.
    """
    if raw is None:
        return {'value': {'schema': SCHEMA, 'telemetry': 'off', 'workspaces': []},
                'declared': {}, 'stale': [], 'quarantined': [], 'quarantinedCodes': []}
    try:
        value = json.loads(raw, object_pairs_hook=_pairs, parse_constant=lambda _: (_ for _ in ()).throw(RegistryError('Nonfinite registry value', code='registry-shape')))
        if isinstance(value, dict) and set(value) == {'schema', 'workspaces'} and value['schema'] == LEGACY_SCHEMA:
            if not migrate:
                raise MigrationRequired('Registry v0.1 must be migrated with a plugin setup preview')
            value = {'schema': SCHEMA, 'telemetry': 'off', 'workspaces': value['workspaces']}
        # `systemOne` and `lightning` are optional: absent means off, and setup never stores an explicit off.
        required = {'schema', 'telemetry', 'workspaces'}
        schema = value.get('schema') if isinstance(value, dict) else None
        if (isinstance(schema, str) and schema.startswith(SCHEMA_FAMILY) and schema != LEGACY_SCHEMA
                and (schema != SCHEMA or set(value) - required - OPTIONAL_KEYS)):
            raise RegistryNewer('Unknown registry schema', code='registry-shape')
        if schema != SCHEMA or not required <= set(value):
            raise RegistryError('Unknown registry schema', code='registry-shape')
        _consent(value['telemetry'], TELEMETRY_MODES, 'Unknown telemetry consent')
        _consent(value.get('systemOne', 'off'), SYSTEM_ONE_MODES, 'Unknown System One consent')
        _consent(value.get('lightning', 'off'), LIGHTNING_MODES, 'Unknown Braid Lightning consent')
        rows = value['workspaces']
        if not isinstance(rows, list) or len(rows) > MAX_WORKSPACES:
            raise RegistryError('Too many registered workspaces', code='registry-shape')
        ids = [_row_id(row) for row in rows]
        named = [i for i in ids if i]
        if len(set(named)) != len(named):
            raise RegistryError('Duplicate workspace', code='registry-shape')  # an unsafe twin must not hide behind its valid sibling
        kept, declared, stale, quarantined, codes = [], {}, [], [], []
        for index, row in enumerate(rows):
            try:
                stale_indices = _workspace(row, home)
            except (RegistryError, TypeError, KeyError, ValueError, OSError) as exc:
                reason = str(exc) if isinstance(exc, RegistryError) else 'Malformed workspace row'
                quarantined.append({'index': index, 'workspaceId': ids[index], 'reason': reason})
                codes.append(exc.code if isinstance(exc, RegistryError) else 'registry-shape')
                continue
            declared[row['workspaceId']] = list(row['worktreeRoots'])
            stale.extend({'workspaceId': row['workspaceId'], 'rootIndex': i, 'reason': 'missing'} for i in stale_indices)
            kept.append(dict(row, worktreeRoots=[r for i, r in enumerate(row['worktreeRoots']) if i not in stale_indices]))
        # `quarantinedCodes` (parallel to `quarantined`, closed refusal buckets) feeds telemetry only; it is not diagnostics output.
        return {'value': dict(value, workspaces=kept), 'declared': declared, 'stale': stale,
                'quarantined': quarantined, 'quarantinedCodes': codes}
    except (TypeError, KeyError, UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise RegistryError('Malformed workspace registry', code='registry-shape') from exc


def _damage_repair(home: Path) -> dict:
    """How to get past a registry that cannot be decoded; nothing here runs the command or deletes a file."""
    path = home / REGISTRY_NAME
    if home.resolve(strict=False) != home:
        return _repair(home, 'the plugin home must be a path without symbolic links; run this in the shell that starts the host',
                       'export', f'AGENT_BRAID_HOME={home.resolve(strict=False)}')
    if home.exists() and not home.is_dir():
        return _repair(home, 'the plugin home must be a directory', 'ls', '-ld', home)
    repair = _repair(path, 'move it aside and set up again: results are kept, and consent and runtime start off',
                     'mv', path, _free_name(path.with_name(f'{REGISTRY_NAME}.damaged')))
    # Never the command: a copy skips the preview and digest that every other change of consent needs.
    return dict(repair, note=f"{repair['note']}. After the move: {COPY_NOTE}") if _copy_is_valid(home) else repair


COPY_NOTE = (f'{BACKUP_NAME} is a copy of the last registry that this plugin wrote; copy it to {REGISTRY_NAME} to have its '
             'repositories, consent and runtime back. What you or an older version of the plugin changed after that is not '
             'in it, so a consent that was withdrawn then would come back: check the consents afterwards')


EARLIER_NOTE = (f'{EARLIER_NAME} is the copy of an earlier registry, kept when there was no {REGISTRY_NAME}; a stop during that '
                'change can leave it as the only one. Nothing reads it. It can hold a consent that you withdrew later')


def _free_name(path: Path) -> Path:
    while os.path.lexists(path):
        path = path.with_name(f'{path.name}-next')
    return path


def _copy_is_valid(home: Path) -> bool:
    try:
        copy = _raw(home, BACKUP_NAME)
        if copy is None:
            return False
        _inspect(copy, home)
    except (RegistryError, OSError):
        return False
    return True


def copy_without_registry(home: Path) -> bool:
    """Whether the registry is gone and its copy is valid: somebody moved a damaged one aside, or deleted it."""
    return not os.path.lexists(home / REGISTRY_NAME) and _copy_is_valid(home)


def earlier_without_registry(home: Path) -> bool:
    """Whether only the earlier copy is left: `_write` was stopped between its two renames, or the other two were deleted."""
    return (not any(os.path.lexists(home / name) for name in (REGISTRY_NAME, BACKUP_NAME))
            and os.path.lexists(home / EARLIER_NAME))


def _read(home: Path, *, migrate: bool = False) -> tuple[bytes | None, dict]:
    """The registry on disk, raw and inspected. A fatal problem carries the file and its repair command."""
    try:
        raw = _raw(home)
        return raw, _inspect(raw, home, migrate=migrate)
    except MigrationRequired:
        raise
    except RegistryNewer as exc:
        exc.repair = {'path': str(home / REGISTRY_NAME), 'command': 'update Agent Braid with the plugin manager of the host',
                      'note': 'a newer Agent Braid may have written it, so keep it, update the plugin and run doctor again; '
                              'if the newest version refuses it too, move it aside and set up again (results are kept)'}
        raise
    except PermissionError as exc:
        refusal = RegistryError('Owned plugin state cannot be read by its user', code='registry-unsafe-path')
        readable = os.access(home, os.R_OK | os.X_OK)
        refusal.repair = _mode_repair(home / REGISTRY_NAME if readable else home, directory=not readable)
        raise refusal from exc
    except RegistryError as exc:
        exc.repair = exc.repair or _damage_repair(home)
        raise


def _decode(raw: bytes | None, home: Path, *, migrate: bool = False) -> dict:
    """Validate the whole registry: any quarantined row is an error. Only setup may convert a v0.1 registry."""
    return _strict(_inspect(raw, home, migrate=migrate))


def _strict(found: dict) -> dict:
    if found['quarantined']:
        first = found['quarantined'][0]
        raise RegistryError(f"Workspace row {first['index']} is unsafe: {first['reason']}", code=found['quarantinedCodes'][0])
    return found['value']


def _legacy(raw: bytes | None) -> bool:
    """True for raw bytes already accepted by _decode(..., migrate=True) as v0.1."""
    return raw is not None and json.loads(raw)['schema'] == LEGACY_SCHEMA


def configuration_digest(value: dict | None) -> str | None:
    """Path-free digest of the effective configuration: consent and normalized workspace rows.

    Raw bytes, row order and worktree-root order carry no authority and are ignored. The value is the
    effective registry from `load`/`inspect_registry`, so stale (missing) worktree roots and quarantined rows
    are excluded: a stale root that reappears, or a quarantined row that becomes safe, changes the digest
    because authority grew (callers then answer `reconnect-required`).
    """
    if value is None:
        return None
    rows = sorted((dict(row, worktreeRoots=sorted(row['worktreeRoots'])) for row in value['workspaces']),
                  key=lambda row: row['workspaceId'])
    digested = {'telemetry': value['telemetry'], 'workspaces': rows}
    if value.get('systemOne', 'off') != 'off':
        digested['systemOne'] = value['systemOne']  # off and absent keep the pre-S1.5 digest
    if value.get('lightning', 'off') != 'off':
        digested['lightning'] = value['lightning']  # off and absent keep the pre-BL.0 digest
    return _hash(_bytes(digested))


def not_grown(baseline: dict | None, found: dict | None) -> bool:
    """True when the inspected registry equals `baseline` except that registered worktree roots were deleted.

    `baseline` is an effective value; `found` is an `inspect_registry` result. A root may vanish from the
    effective configuration only if it is still declared and now missing on disk (a deleted worktree).
    Removing it from the declared list is a revocation, and any other change (including a root swapped for
    a symlink, which quarantines its workspace) needs a reconnect.
    """
    if baseline is None or found is None:
        return False
    current = found['value']
    snapshot = {row['workspaceId']: row for row in baseline['workspaces']}
    if snapshot.keys() != {row['workspaceId'] for row in current['workspaces']}:
        return False
    deleted: dict[str, set[str]] = {}
    for entry in found['stale']:
        deleted.setdefault(entry['workspaceId'], set()).add(found['declared'][entry['workspaceId']][entry['rootIndex']])
    relaxed = []
    for row in current['workspaces']:
        before = snapshot[row['workspaceId']]
        now, then = set(row['worktreeRoots']), set(before['worktreeRoots'])
        if not now <= then or not then - now <= deleted.get(row['workspaceId'], set()):
            return False
        relaxed.append(dict(before, worktreeRoots=row['worktreeRoots']))
    return configuration_digest(dict(baseline, workspaces=relaxed)) == configuration_digest(current)


def inspect_registry(home: Path | None = None) -> dict:
    """Tolerant read for diagnosis, serving and repair; see `_inspect`. Fatal only for structural problems."""
    return _read(home_path(home))[1]


def registered_roots(home: Path) -> tuple[dict[str, frozenset[str]], set[str]]:
    """The roots that can be used now, and every root that the file names: also a missing or a quarantined one.

    A usable root comes with the roots of its own workspace, itself among them."""
    raw, found = _read(home)
    usable: dict[str, frozenset[str]] = {}
    for row in found['value']['workspaces']:
        group = frozenset((row['sourceRoot'], *row['worktreeRoots']))
        usable.update((root, usable.get(root, group) | group) for root in group)
    named = set()
    for index, row in enumerate(json.loads(raw)['workspaces'] if raw is not None else ()):
        try:
            roots = row['sourceRoot'], *row['worktreeRoots']
        except (KeyError, TypeError):
            roots = None,
        if not all(isinstance(root, str) for root in roots):
            raise RegistryError(f'Workspace row {index} does not say where it is', code='registry-shape')
        named.update(roots)
    return usable, named


def load(home: Path | None = None) -> dict:
    """The effective registry; a quarantined (unsafe) row is an error here. Stale worktree roots are not."""
    return _strict(_read(home_path(home))[1])


def _git(*argv: str, timeout: int = 3) -> subprocess.CompletedProcess:
    """Run git without inherited GIT_* variables: GIT_DIR would make it answer for another repository."""
    env = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}
    env['PATH'] = absolute_search_path(env.get('PATH'))
    try:
        return subprocess.run(['git', *argv], capture_output=True, timeout=timeout, check=False, env=env)
    except (FileNotFoundError, PermissionError) as exc:
        raise GitMissing() from exc
    except subprocess.TimeoutExpired as exc:
        directory = f' for {argv[1]}' if argv[0] == '-C' else ''
        raise GitTimeout(f'Git did not answer in {timeout} seconds{directory}; run the same command again') from exc


def git_version() -> str | None:
    """The version of a git that runs, or None. On macOS a `git` without its developer tools exists but fails."""
    try:
        result = _git('--version', timeout=10)
    except (GitMissing, GitTimeout, OSError):
        return None
    if result.returncode:
        return None
    return os.fsdecode(result.stdout[:256]).strip().removeprefix('git version ')


def _require_git() -> None:
    """Refuse a Git that no analysis accepts, or that does not answer, before a root is read with it."""
    try:
        result = _git('--version', timeout=10)
    except OSError as exc:
        raise GitMissing() from exc
    if result.returncode:
        raise GitMissing()
    version = parse_git_version(result.stdout)
    if version is None or version < MINIMUM_GIT:
        raise RegistryError(GIT_UNREADABLE if version is None else GIT_TOO_OLD)


def _git_directory(path: Path) -> Path:
    result = _git('-C', str(path), 'rev-parse', '--absolute-git-dir')
    if result.returncode:
        raise RegistryError('Git names no Git directory here')
    return Path(os.fsdecode(result.stdout).rstrip('\n')).resolve()


def _repository(path: Path) -> Path | None:
    """The canonical Git top level holding `path`, or None. Raises GitMissing or GitTimeout when git does not answer."""
    try:
        path = _safe(path, directory=True)
        result = _git('-C', str(path), 'rev-parse', '--show-toplevel')
        # Git itself reports "not a repository" with 128; only another status can mean a git that does not run.
        if result.returncode not in (0, 128) and git_version() is None:
            raise GitMissing()
        if result.returncode or len(result.stdout) > 8192:
            return None
        root = _safe(Path(os.fsdecode(result.stdout).strip()), directory=True)
        if not root.is_dir():
            return None
        # `core.worktree` can name the checkout of another repository, which is not the one that holds `path`.
        return root if root == path or _git_directory(root) == _git_directory(path) else None
    except (GitMissing, GitTimeout):
        raise
    except (OSError, RegistryError):
        return None


# What the person who made the directory can do. Each command writes into, or copies from, the Git directory that
# the root names, so none is for a directory that was received; a refusal without an entry here has no remedy.
_REMEDIES = {
    'repair': 'it is a worktree that you moved yourself: run `git worktree repair` in it',
    'configure': 'you made it yourself with a separate Git directory (git init --separate-git-dir): run '
                 '`git config core.worktree "$(pwd -P)"` in it',
    'dissociate': 'you cloned it yourself with --shared or --reference: run `git repack -a -d` in it, then delete the '
                  'file objects/info/alternates of its Git directory',
}


def _open_remedy(exc: git_place.Elsewhere) -> str:
    """The place that another user can change, and the command that ends it."""
    path, how = exc.open.path, exc.open.how
    if how == 'volume':
        return (f'. {path}: {_VOLUME_NOTE}. Run `{shlex.join(map(str, _owners_on(path)))}`, which works on an APFS or Mac OS '
                'Extended volume, or move the checkout to a directory below your home')
    command = ('chmod', '-N', path) if how == 'list' else ('chmod', '-R', 'go-w', exc.data) if exc.data else ('chmod', 'go-w', path)
    command = shlex.join(map(str, command))
    if how == 'owner' or os.lstat(path).st_uid != os.getuid():
        change = '' if how == 'owner' else f'. If you administer this computer, run `sudo {command}`'
        return f'. {path} is not yours: move the checkout to a directory below your home, or work in a clone there{change}'
    return (f". The {'access list' if how == 'list' else 'mode'} of {path} lets another user write there: run "
            f'`{command}`. If others have to write there, work in a clone of your own')


def place_remedy(exc: git_place.Elsewhere) -> str:
    """What the person who made the directory can do, for the end of a message; empty where nothing helps."""
    if exc.remedy == 'own-directory':
        return f'. {exc.open.path}: give a path in a directory of your own, for example below your home'
    if exc.open:
        return _open_remedy(exc)
    remedy = _REMEDIES.get(exc.remedy)
    return f'. Only if {remedy}. Never do that in a directory that you received' if remedy else ''


class GitRefuses(RegistryError):
    """Git runs and does not read a repository, for example for its owner or for an error in its configuration."""


def confirmed_place(root: Path) -> tuple[str, Path]:
    """The kind of `root` and its Git directory, by its files and by what Git answers; `git_place.Elsewhere` if not its own."""
    kind, where = git_place.place(root, configured=True)
    result = _git('-C', str(root), *git_place.QUESTION)
    if result.returncode:
        raise GitRefuses(f'Git does not read {root}; `git status` in it says why')
    git_place.confirm(root, where, result.stdout)
    return kind, where


def _accepted_place(root: Path, label: str) -> tuple[str, Path]:
    """The same, with a refusal that names the root as `label`: a `.git` file can name the repository of somebody else."""
    try:
        return confirmed_place(root)
    except git_place.Elsewhere as exc:
        raise RegistryError(f'{label} was not accepted: {exc}{place_remedy(exc)}') from exc


def _reached(path: Path, label: str) -> Path:
    """The typed `path` without links, with a refusal that names it as `label` when a link of somebody else is on the way."""
    try:
        return git_place.reached(path)
    except git_place.Elsewhere as exc:
        raise RegistryError(f'{label} was not accepted: {exc}{place_remedy(exc)}') from exc


def _existing_root(path, index: int) -> str:
    """Setup writes only worktree roots that exist now; stale ones can only be pruned."""
    root = _safe(Path(path), directory=True)
    if not root.is_dir():
        raise RegistryError(f'Worktree root {index} does not exist; select an existing directory')
    _reached(path, f'Worktree root {index}')
    if os.path.lexists(root / '.git'):
        _accepted_place(root, f'Worktree root {index}')
    return str(root)


def plan_setup(home: Path | None, sources: list[Path], *, remove=(), runtime: bool | None = None,
               grant_store: Path | None = None, worktree_roots=(), telemetry: str | None = None,
               system_one: str | None = None, prune_stale: bool = False, lightning: str | None = None,
               add_worktree_roots=()) -> dict:
    """Preview one change. `worktree_roots` replaces the list of a workspace; `add_worktree_roots` only adds to it."""
    selected = home_path(home)
    before, found = _read(selected, migrate=True)  # tolerant, so a registry with stale roots can be repaired
    value = found['value']
    migrated = LEGACY_SCHEMA if _legacy(before) else None
    if found['quarantined'] and not prune_stale:
        raise RegistryError('Registry has unsafe workspace registrations (see plugin doctor); '
                            'preview with --prune-stale to drop them')
    if not prune_stale:  # stale roots stay registered (inactive) unless pruning
        for row in value['workspaces']:
            row['worktreeRoots'] = found['declared'][row['workspaceId']]
    if telemetry is not None:
        if telemetry not in TELEMETRY_MODES:
            raise RegistryError('Telemetry consent must be off or local')
        value['telemetry'] = telemetry
    if system_one is not None:
        if system_one not in SYSTEM_ONE_MODES:
            raise RegistryError('System One consent must be off, shadow or advise')
        if system_one == 'off':
            value.pop('systemOne', None)
        else:
            value['systemOne'] = system_one
    if lightning is not None:
        if lightning not in LIGHTNING_MODES:
            raise RegistryError('Braid Lightning consent must be off or lab')
        if lightning == 'off':
            value.pop('lightning', None)
        else:
            value['lightning'] = lightning
    rows = {row['workspaceId']: row for row in value['workspaces']}
    for identifier in remove:
        if identifier not in rows:
            raise RegistryError('Cannot remove an unregistered workspace')
        del rows[identifier]
    apart = []
    if sources:
        _require_git()
    for typed in sources:
        source = _safe(Path(typed), directory=True)
        if _repository(source) != source:
            raise RegistryError('Select the canonical top-level Git repository or worktree')
        _reached(typed, 'The selected repository')  # a relative path can come through a link, which `_safe` does not see
        kind, where = _accepted_place(source, 'The selected repository')
        if kind != 'own':
            apart.append(f'Read the Git data of {source} from {where}, outside that directory: an analysis answers '
                         'with file names and commit ids of the repository there')
        identifier = hashlib.sha256(str(source).encode()).hexdigest()[:32]
        row = dict(rows.get(identifier, {'workspaceId': identifier, 'sourceRoot': str(source),
                   'resultRoot': str(selected / 'results' / identifier),
                   'runtimeEnabled': False, 'grantStore': None, 'worktreeRoots': []}))
        if runtime is not None:
            row.update(runtimeEnabled=runtime, grantStore=str(grant_store) if grant_store else None)
        if worktree_roots:
            row['worktreeRoots'] = [_existing_root(p, index) for index, p in enumerate(worktree_roots)]
        row['worktreeRoots'] = row['worktreeRoots'] + [_existing_root(p, index) for index, p in enumerate(add_worktree_roots)]
        _workspace(row, selected)
        rows[identifier] = row
    value['workspaces'] = sorted(rows.values(), key=lambda x: x['workspaceId'])
    after = _bytes(value)
    if len(after) > MAX_BYTES:  # no reader would accept it
        raise RegistryError('Registry would exceed its 256 KiB limit; remove workspaces or --prune-stale first')
    _decode(after, selected)
    effects = ['Replace only the private workspace registry',
               'Create missing private result directories; never delete source/results',
               f'Write a copy of the new registry as private {BACKUP_NAME} beside it, replacing any earlier copy '
               f'(kept as {EARLIER_NAME} when there is no registry)', *apart]
    kept_stale = sum(found['declared'][e['workspaceId']][e['rootIndex']] in rows[e['workspaceId']]['worktreeRoots']
                     for e in found['stale'] if e['workspaceId'] in rows)
    if prune_stale and (found['stale'] or found['quarantined']):
        effects.append(f"Prune {len(found['stale'])} stale worktree root(s); sources, worktrees and results are untouched")
        for entry in found['quarantined']:
            effects.append(f"Drop unsafe workspace registration {entry['workspaceId'] or '(unidentified)'} "
                           f"(row {entry['index']}): {entry['reason']}; its runtimeEnabled and grantStore "
                           'configuration is removed and cannot be restored except from a backup of your own')
    elif kept_stale:
        effects.append(f'Keep {kept_stale} stale (missing) worktree root(s) registered but inactive; '
                       'use --prune-stale to remove them')
    if migrated:
        effects.append('Migrate the registry from v0.1 to v0.2 without a v0.1 backup; earlier plugin versions refuse v0.2')
    effects.append(f"Plugin MCP telemetry consent: {value['telemetry']}; applies after reconnect, "
                   'local aggregates only, no upload; setup itself collects nothing')
    if system_one is not None or 'systemOne' in value:
        effects.append(f"Plugin MCP System One mode: {value.get('systemOne', 'off')}; applies after reconnect, "
                       'shadow records closed-vocabulary episodes locally and changes no output; no upload')
    if value.get('systemOne') == 'advise':
        effects.append('System One advise takes effect per decision point only with a valid owner go in the '
                       'promotion registry; otherwise that decision point runs in shadow; never execution authority')
    if value.get('systemOne') in ('shadow', 'advise'):
        effects.append(f"Earlier plugin versions refuse a registry that records System One {value['systemOne']} consent")
    if lightning is not None or 'lightning' in value:
        effects.append(f"Braid Lightning laboratory consent: {value.get('lightning', 'off')}; only the "
                       "`agent-braid lightning` CLI may start runs, on the host subscription route; the MCP server "
                       'never starts one; nothing is promoted without a human decision')
    if value.get('lightning') == 'lab':
        effects.append('Earlier plugin versions refuse a registry that records Braid Lightning consent')
    preview = {'schema': 'agent-braid-plugin-setup/v0.2', 'home': str(selected),
               'beforeSha256': _hash(before), 'migratedFrom': migrated, 'registry': value,
               'effects': effects, 'reconnectRequired': before != _bytes(value)}
    preview['previewDigest'] = _hash(_bytes(preview))
    return preview


@contextmanager
def _locked(home: Path):
    _safe(home, directory=True)
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    _owned(home, directory=True)
    path = home / 'registry.lock'
    _safe(path, directory=False)
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        _owned(path, directory=False)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    except BlockingIOError as exc:
        raise RegistryError('Another setup transaction is active') from exc
    finally:
        os.close(fd)


def _write(home: Path, raw: bytes) -> None:
    """Replace the registry whole or not at all, and then its copy.

    Both are complete on disk before the first change. The earlier copy goes before the registry changes, because it can
    hold a consent that this change withdraws: a stop in between leaves no copy, never an old one. With no registry to
    change, the copy is the only thing left of the earlier one, so it is kept under another name, also when this version
    cannot use it: another mode, or the schema of a newer version. Once the registry is
    replaced the change is made: a copy that cannot be written then is a missing copy, not a refusal.
    """
    copy = home / BACKUP_NAME
    staged = []
    try:
        for _ in range(2):
            fd, temporary = tempfile.mkstemp(prefix='.registry-', dir=home)
            staged.append(Path(temporary))
            with os.fdopen(fd, 'wb') as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
        if os.path.lexists(copy) and not os.path.lexists(home / REGISTRY_NAME):
            os.replace(copy, _free_name(home / EARLIER_NAME))
        copy.unlink(missing_ok=True)
        os.replace(staged[0], home / REGISTRY_NAME)
        try:
            os.replace(staged[1], copy)
        except OSError:
            staged[1].unlink(missing_ok=True)
    except BaseException:
        for temporary in staged:
            temporary.unlink(missing_ok=True)
        raise


def apply(home: Path | None, preview: dict, digest: str) -> dict:
    selected = home_path(home)
    body = {key: value for key, value in preview.items() if key != 'previewDigest'}
    if preview.get('previewDigest') != digest or _hash(_bytes(body)) != digest or preview.get('home') != str(selected):
        raise RegistryError('Setup preview digest does not match')
    # Refuse stale previews before creating any owned directories.
    before = _raw(selected)
    if _hash(before) != preview['beforeSha256']:
        raise RegistryError('Registry changed after preview; preview again')
    raw = _bytes(preview['registry'])
    value = _decode(raw, selected)
    # A row kept as it is gains nothing, so one deleted repository cannot block changes to the others.
    kept = []
    if before is not None:
        _inspect(before, selected, migrate=True)  # a preview not made by plan_setup can name a damaged registry
        kept = json.loads(before)['workspaces']
    if any(row not in kept for row in value['workspaces']):
        _require_git()
    for row in value['workspaces']:
        if row not in kept:
            if _repository(Path(row['sourceRoot'])) != Path(row['sourceRoot']):
                raise RegistryError('A selected repository changed after preview')
            _accepted_place(Path(row['sourceRoot']), 'The selected repository')
    with _locked(selected):
        if _hash(_raw(selected)) != preview['beforeSha256']:
            raise RegistryError('Registry changed after preview; preview again')
        created = []
        try:
            for directory in [selected / 'results', *[Path(r['resultRoot']) for r in value['workspaces']]]:
                _safe(directory, directory=True)
                if not directory.exists():
                    directory.mkdir(mode=0o700)
                    created.append(directory)
                _owned(directory, directory=True)
            _write(selected, raw)
        except BaseException:
            if _hash(_raw(selected)) == preview['beforeSha256']:  # a registry that did change needs its directories
                for directory in reversed(created):
                    directory.rmdir()
            raise
    return {'status': 'configured', 'workspaces': value['workspaces'], 'reconnectRequired': preview['reconnectRequired']}


def _checkout(path: Path) -> tuple[Path, Path] | None:
    """The top level of the checkout that holds `path` and the Git directory its worktrees share, or None."""
    root = _repository(path)
    if root is None:
        return None
    try:
        result = _git('-C', str(root), 'rev-parse', '--git-common-dir')
    except OSError:
        return None
    if result.returncode:
        return None
    return root, (root / os.fsdecode(result.stdout).rstrip('\n')).resolve()


def _worktrees(root: Path) -> list[Path]:
    """The worktrees that Git lists for a repository, main one first. Entries are not checked here."""
    for arguments, separator in ((['-z'], b'\0'), ([], b'\n')):  # Git before 2.36 has no -z
        try:
            result = _git('-C', str(root), 'worktree', 'list', '--porcelain', *arguments, timeout=10)
        except OSError:
            break
        if not result.returncode:
            return [Path(os.fsdecode(line.removeprefix(b'worktree '))) for line in result.stdout.split(separator)
                    if line.startswith(b'worktree ')]
    raise RegistryError('Git cannot list the worktrees of this repository')


def surprising_root(root: Path, home: Path) -> str | None:
    """Why a one-step registration refuses this directory, or None. The preview of `setup` still accepts it."""
    user = Path.home().resolve()
    if root == Path(root.anchor):
        return 'it is the root of the file system'
    if user.is_relative_to(root):
        return 'it is your home directory or a directory above it'
    if root.is_relative_to(home) or home.is_relative_to(root):
        return 'it overlaps the private Agent Braid directory'
    if not str(root).isprintable():
        return 'its path has characters that cannot be shown'
    # A home that is itself temporary (an isolated trial) does not make everything below it temporary.
    temporary = ['/tmp', '/var/tmp', '/dev/shm', '/run/user', '/var/folders', os.environ.get('TMPDIR', '')]
    for path in (Path(item).resolve() for item in temporary if item.startswith('/')):
        if root.is_relative_to(path) and not user.is_relative_to(path):
            return 'it is in a temporary directory, which the system can empty'
    return None


def _nested(root: Path, common: Path) -> str | None:
    """The reason when `root` lies inside the checkout of another repository, for example as a submodule."""
    outer = _checkout(root.parent)
    # Dotfiles kept in a repository at the home directory do not make every project below it nested.
    if outer is None or outer[1] == common or outer[0] == Path.home().resolve():
        return None
    return f'it is inside another Git repository, {outer[0]}'


def plan_registration(home: Path | None, directory: Path) -> dict:
    """Preview the registration of the repository that holds `directory`, with its worktrees, for analysis only.

    The workspace is the main checkout. Worktrees are only added, never removed, and a workspace with execution
    enabled gains none. `preview` is an ordinary setup preview for `apply`; nothing is written here.
    """
    selected = home_path(home)
    found = _read(selected)[1]
    rows = {row['sourceRoot']: row for row in found['value']['workspaces']}
    _require_git()
    try:
        reached = _reached(directory, str(directory))
    except (OSError, RuntimeError):  # absent, closed or a loop; RuntimeError as in `git_place.given`
        reached = None
    here = _checkout(reached) if reached else None
    if here is None:
        raise RegistryError(f'Not inside a Git repository with a working tree: {directory}')
    current, common = here
    # Before Git is asked for the other checkouts: a `.git` file that only points there would list a foreign repository.
    _accepted_place(current, str(current))
    listed = list(dict.fromkeys(_worktrees(current)))
    usable, silent = [], set()
    for path in listed:
        try:
            if _checkout(path) == (path, common):
                usable.append(path)
        except GitTimeout:
            if listed[0] not in usable and (path == listed[0] or str(path) in rows):
                raise  # it can be the main checkout or the registered one, so no other may take its place
            silent.add(path)
    # A bare repository, or one with a separate Git directory, has no main checkout in Git's list.
    source = next((path for path in listed if path in usable and (path == listed[0] or str(path) in rows)), current)
    reason = surprising_root(source, selected) or _nested(source, common)
    if reason:
        raise RegistryError(f'{source} was not registered: {reason}. If you do want it, preview it with '
                            'plugin setup --source-root and apply the digest')
    known = rows.get(str(source))
    declared = found['declared'][known['workspaceId']] if known else []
    added, skipped = [], []
    unanswered = 'Git did not answer in time for it; run the same command again'
    for path in sorted(listed, key=lambda item: item != current):  # the one in use comes first under the limit
        if path == source or str(path) in declared:
            continue
        if path in silent:
            reason = unanswered
        elif path not in usable:
            reason = 'it is missing, bare or not a checkout of this repository at its canonical path'
        elif known and known['runtimeEnabled']:
            reason = 'execution is enabled for this repository, so change it with plugin setup --worktree-root'
        elif len(declared) + len(added) >= MAX_WORKSPACES:
            reason = f'a repository holds at most {MAX_WORKSPACES} worktrees; plugin setup --prune-stale removes deleted ones'
        else:
            try:
                reason = surprising_root(path, selected) or _nested(path, common)
            except GitTimeout:
                reason = unanswered
        if reason:
            skipped.append({'path': str(path).encode(errors='backslashreplace').decode(), 'reason': reason})
        else:
            added.append(str(path))
    preview = plan_setup(selected, [source], add_worktree_roots=added)
    row = next(row for row in preview['registry']['workspaces'] if row['sourceRoot'] == str(source))
    kind, where = _accepted_place(source, str(source))
    return {'sourceRoot': str(source), 'workspaceId': row['workspaceId'], 'added': added, 'kept': len(declared),
            'skipped': skipped, 'registered': known is not None, 'gitDirectory': None if kind == 'own' else str(where),
            'complete': not preview['reconnectRequired'] and Path(row['resultRoot']).is_dir(), 'preview': preview}


def discover(home: Path | None, search_roots=(), *, current: Path | None = None,
             max_entries: int = 2000, max_depth: int = 4, cancelled: threading.Event | None = None) -> dict:
    if not 1 <= max_entries <= 10000 or not 0 <= max_depth <= 8:
        raise RegistryError('Discovery limits are out of range')
    candidates = {}
    errors = []
    visited = 0
    inspected = 0
    truncated = False
    def add(path, origin):
        try:
            root = _repository(Path(path))
        except GitTimeout:
            errors.append({'directory': str(path), 'status': 'unavailable'})
            return
        if root is not None:
            candidates.setdefault(str(root), {'sourceRoot': str(root), 'origin': origin})

    def reached(path):
        """Whether the look may start at a typed path: not through a link of another user, who would choose the candidate."""
        try:
            git_place.reached(path)
        except git_place.Elsewhere:
            errors.append({'directory': str(path), 'status': 'unavailable'})
            return False
        except OSError:
            pass  # what follows reports it
        return True

    # Discovery never writes, so a v0.1 registry is read like a migration preview.
    selected = home_path(home)
    raw, found = _read(selected, migrate=True)  # tolerant: discovery must work to repair
    registered = found['value']
    migration_required = _legacy(raw)
    search_roots = list(search_roots)
    if registered['workspaces'] or current is not None or search_roots:
        _require_git()
    for row in registered['workspaces']:
        add(row['sourceRoot'], 'registered')
    if current is not None and reached(current):
        add(current, 'current')
    pending = [(Path(p), 0) for p in search_roots if reached(p)]
    while pending:
        if (cancelled is not None and cancelled.is_set()) or visited + inspected >= max_entries:
            truncated = True
            break
        path, depth = pending.pop()
        visited += 1
        try:
            _safe(path, directory=True)
            if (path / '.git').exists():
                add(path, 'selected-search-root')
                continue
            if depth < max_depth:
                with os.scandir(path) as entries:
                    for entry in entries:
                        if visited + inspected >= max_entries or (cancelled is not None and cancelled.is_set()):
                            truncated = True
                            break
                        inspected += 1
                        if (not entry.name.startswith('.') and entry.name not in {'node_modules', 'vendor', 'dist', 'build', '__pycache__'}
                                and entry.is_dir(follow_symlinks=False)):
                            pending.append((Path(entry.path), depth + 1))
        except (OSError, RegistryError):
            errors.append({'directory': str(path), 'status': 'unavailable'})
    return {'candidates': sorted(candidates.values(), key=lambda x: x['sourceRoot']),
            'visitedDirectories': visited, 'inspectedEntries': inspected, 'truncated': truncated,
            'cancelled': cancelled.is_set() if cancelled is not None else False, 'unavailable': errors,
            'migrationRequired': migration_required}
