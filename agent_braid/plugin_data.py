# SPDX-License-Identifier: AGPL-3.0-only
"""List, and delete once confirmed, the data that Agent Braid keeps for this user.

Only names that Agent Braid writes are deleted. A symbolic link, another owner or any other file in one of its
directories refuses the whole deletion before the first file goes. The stores are described here, and not asked to
purge themselves, so that one listing covers all of them and exactly what was listed is what goes.
"""
from __future__ import annotations

from contextlib import contextmanager
import fcntl
import os
from pathlib import Path
import re
import stat

from . import plugin_notices
from . import plugin_registry as registry

LABORATORY = ('system-one', 'otel-spans', 'lightning')  # kept unless named: records of a trial, not of normal use
_DAY = r'\d{4}-\d{2}-\d{2}'


def _names(area: str, name: str, inside: str | None = None) -> tuple:
    return re.compile(name, re.S), area, inside and re.compile(inside, re.S)


# A name in an Agent Braid directory, its area, and for a directory the names it can hold.
_HOME = (
    _names('registry', r'registry\.json(\.bak|\.damaged(-next)*)?|registry\.lock|\.registry-[a-z0-9_]{8}'),
    _names('registry', r'system-one-promotion\.json|\.system-one-promotion-[a-z0-9_]{8}'),
    _names('results', r'results', r'[0-9a-f]{32}'),
    _names('notices', r'notify', r'notices\.log(\.1|\.started|\.size-rotated)?'),
    _names('lightning', r'lightning|lightning-promotion', r'.*'),
)
_SHARED = (
    _names('telemetry', r'telemetry', r'store\.lock|metrics\.sqlite3(-journal)?'),
    _names('system-one', r'system-one', rf'store\.lock|salt\.key(\.tmp)?|episodes-{_DAY}\.jsonl'),
    _names('system-one', r'system-one-replay', rf'store\.lock|episodes-{_DAY}\.jsonl'),
    _names('otel-spans', r'otel-spans', rf'store\.lock|\.tmp-[0-9a-f]{{32}}|{_DAY}-[0-9a-f]{{64}}(\.otlp\.json|\.exported)'),
)
_VIEWER = (_names('viewer', r'view-ingest-token|view-owner-\d+|\.view-ingest-token\.\d+\.[0-9a-f]+'),)
_HOLDS = {'registry': 'repositories, consents and execution settings, with their backup copy',
          'results': 'analysis reports and execution runs of every repository',
          'notices': 'the record of the companion',
          'notices-temporary': 'repository content that a stopped check of the companion left',
          'telemetry': 'local usage counters', 'system-one': 'System One shadow episodes', 'otel-spans': 'laboratory spans',
          'lightning': 'the Braid Lightning laboratory', 'viewer': 'access tokens of the activity viewer'}


def _shared() -> Path:
    """The stores that do not follow AGENT_BRAID_HOME are here. On Linux it is also the default home."""
    return Path.home() / '.local/share/agent-braid'


def _viewers() -> list[Path]:
    runtime = os.environ.get('XDG_RUNTIME_DIR', '')
    return [*([Path(runtime) / 'agent-braid-view'] if runtime.startswith('/') else []),
            _shared().with_name('agent-braid-view')]


class _Scan:
    """One pass over the directories: what goes, what stays, and why nothing may go."""

    def __init__(self, home: Path, include):
        self.include = set(include)
        self.files: list[Path] = []
        self.directories: list[Path] = []
        self.areas: dict[str, dict] = {}
        self.kept: list[dict] = []
        self.problems: list[str] = []
        shared = _shared()
        self._root(home, _HOME + (_SHARED if home == shared else ()))
        if home != shared:
            self._root(shared, _SHARED, others=_HOME)  # on Linux another home can be there
        for viewer in dict.fromkeys(_viewers()):
            self._root(viewer, _VIEWER)
        for path, old in plugin_notices.leftovers():
            if old:
                total = self._area('notices-temporary')
                total['paths'].append(str(path))
                self._tree(path, total)
            else:
                self.kept.append({'path': str(path), 'reason': 'a check of the companion can still be using it; run this '
                                                               'again in 10 minutes'})
        if self.problems:
            more = f' and {len(self.problems) - 5} more' if len(self.problems) > 5 else ''
            raise registry.RegistryError(f"Nothing was deleted: {'; '.join(self.problems[:5])}{more}. Look at it, move or "
                                         'remove it yourself, then run the same command again')

    def _root(self, root: Path, table, others=()) -> None:
        if not os.path.lexists(root):
            return
        if root.resolve() != root:
            self.problems.append(f'{root} is reached through a symbolic link')
            return
        children = self._children(root)
        if children:
            self.directories.append(root)
        for path in children:
            match = next((item for item in (*table, *others) if item[0].fullmatch(path.name)), None)
            if match is None:
                self._foreign(path)
            elif match not in others:
                self._store(path, *match[1:])

    def _area(self, name: str) -> dict:
        return self.areas.setdefault(name, {'name': name, 'holds': _HOLDS[name], 'paths': [], 'files': 0, 'bytes': 0})

    def _store(self, path: Path, area: str, inside) -> None:
        if area in LABORATORY and area not in self.include:
            self.kept.append({'path': str(path), 'reason': f'{_HOLDS[area]}; add --include {area} to delete it'})
            return
        total = self._area(area)
        total['paths'].append(str(path))
        if inside is None:
            self._file(path, total)
            return
        for child in self._children(path, listed=True):
            if inside.fullmatch(child.name):
                if area == 'results':  # one directory for each analysis or run; a loose file is not a result
                    for result in self._children(child, listed=True):
                        self._tree(result, total, only_directory=True)
                else:
                    self._tree(child, total)
            elif area != 'notices':
                self._foreign(child)
            elif self._kind(child):
                self.kept.append({'path': str(child), 'reason': 'a setting of the companion; without it, a companion that '
                                  'you turned off would be on again'})
        if area == 'notices' and not total['files'] and self.kept:
            del self.areas[area]  # only its settings are left

    def _tree(self, path: Path, total: dict, only_directory: bool = False) -> None:
        kind = self._kind(path)
        if kind == 'directory':
            for child in self._children(path, listed=True):
                self._tree(child, total)
        elif kind and only_directory:
            self._foreign(path)
        elif kind:
            self._file(path, total)

    def _file(self, path: Path, total: dict) -> None:
        kind = self._kind(path)
        if kind == 'file':
            self.files.append(path)
            total['files'] += 1
            total['bytes'] += path.lstat().st_size
        elif kind:
            self._foreign(path)

    def _children(self, path: Path, listed: bool = False) -> list[Path]:
        kind = self._kind(path)
        if kind == 'directory':
            if listed:
                self.directories.append(path)
            return sorted(path.iterdir())
        if kind:
            self._foreign(path)
        return []

    def _kind(self, path: Path) -> str | None:
        """'file' or 'directory' of this user; anything else is a problem and None."""
        info = path.lstat()
        if stat.S_ISLNK(info.st_mode):
            self.problems.append(f'{path} is a symbolic link')
        elif info.st_uid != os.getuid():
            self.problems.append(f'{path} belongs to another user')
        elif stat.S_ISREG(info.st_mode):
            return 'file'
        elif stat.S_ISDIR(info.st_mode):
            return 'directory'
        else:
            self._foreign(path)
        return None

    def _foreign(self, path: Path) -> None:
        self.problems.append(f'{path} is not something that Agent Braid writes')


def _elsewhere(home: Path) -> list[dict]:
    """What Agent Braid or its operator has in other places. It is found, reported and left alone."""
    kept = []
    try:
        rows = registry.inspect_registry(home)['value']['workspaces']
    except (registry.RegistryError, OSError):
        rows = []
    for grants in sorted({row['grantStore'] for row in rows if row['grantStore']}):
        kept.append({'path': grants, 'reason': 'an execution grant store, which its operator owns'})
    for other in dict.fromkeys((registry.home_path(), registry.default_home())):
        if other != home and any(os.path.lexists(other / name) for name in (registry.REGISTRY_NAME, 'results')):
            kept.append({'path': str(other), 'reason': 'another Agent Braid home; run this again with --home for it'})
    for path in (Path.home() / '.local/state/agent-braid', Path.home() / '.config/agent-braid'):
        if os.path.lexists(path):
            kept.append({'path': str(path), 'reason': 'forecasting laboratory state and owner approvals'})
    return kept


@contextmanager
def _held(files):
    """Hold the lock file of every store that goes, so none is written meanwhile. It creates none."""
    descriptors = []
    try:
        for path in files:
            descriptors.append(os.open(path, os.O_RDWR | os.O_NOFOLLOW))
            fcntl.flock(descriptors[-1], fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    except BlockingIOError as exc:
        raise registry.RegistryError('Nothing was deleted: Agent Braid is writing its data now; close its sessions and '
                                     'run the same command again') from exc
    finally:
        for descriptor in descriptors:
            os.close(descriptor)


def plan(home: Path, include=()) -> dict:
    """What a deletion removes and what it leaves; read-only."""
    scan = _Scan(home, include)
    return {'home': home, 'scan': scan, 'areas': list(scan.areas.values()), 'kept': [*scan.kept, *_elsewhere(home)]}


def delete(planned: dict) -> list[str]:
    """Delete exactly the files of `plan`; return the paths that could not be removed."""
    home, shown = planned['home'], planned['scan']
    locks = [path for path in shown.files if path.name in {'registry.lock', 'store.lock'}]
    with _held(locks):
        scan = _Scan(home, shown.include)
        if (scan.files, scan.directories) != (shown.files, shown.directories):
            raise registry.RegistryError('Nothing was deleted: the data changed after it was shown; close every session '
                                         'that uses Agent Braid and run the same command again')
        remaining = []
        # The registry goes first: whatever happens next, no consent or repository stays configured. Locks go last.
        for path in sorted(scan.files, key=lambda item: 0 if item == home / registry.REGISTRY_NAME else 1 + (item in locks)):
            try:
                path.unlink(missing_ok=True)
            except OSError:
                remaining.append(str(path))
        holding = {str(path) for entry in planned['kept'] for path in (Path(entry['path']), *Path(entry['path']).parents)}
        for path in sorted(scan.directories, key=lambda item: len(item.parts), reverse=True):
            if str(path) in holding:
                continue  # it keeps something that the plan announced
            try:
                path.rmdir()  # never recursive: a file that appeared meanwhile stays, with its directory
            except OSError:
                remaining.append(str(path))
    return remaining
