# SPDX-License-Identifier: AGPL-3.0-only
"""List, and delete once confirmed, the data that Agent Braid keeps for this user.

Only names that Agent Braid writes are deleted. A symbolic link, another owner or any other file in one of its
directories is a blocker: it is listed with the rest, and then the deletion refuses before the first file goes. The
stores are described here, and not asked to purge themselves, so that one listing covers all of them and exactly what
was listed is what goes.
"""
from __future__ import annotations

from contextlib import contextmanager, suppress
import fcntl
import os
from pathlib import Path
import re
import stat

from . import plugin_notices
from . import plugin_registry as registry

LABORATORY = ('system-one', 'otel-spans', 'lightning')  # kept unless named: records of a trial, not of normal use
_FINDER = '.DS_Store'  # macOS writes it in a directory that its user opens; it goes or stays with the directory
_DAY = r'\d{4}-\d{2}-\d{2}'


def _names(area: str, name: str, inside: str | None = None) -> tuple:
    return re.compile(name, re.S), area, inside and re.compile(inside, re.S)


# A name in an Agent Braid directory, its area, and for a directory the names it can hold.
_HOME = (
    _names('registry', r'registry\.json(\.bak|\.(damaged|earlier)(-next)*)?|registry\.lock|\.registry-[a-z0-9_]{8}'),
    _names('registry', r'system-one-promotion\.json|\.system-one-promotion-[a-z0-9_]{8}'),
    _names('results', r'results', r'[0-9a-f]{32}'),
    _names('notices', r'notify', r'notices\.log(\.1|\.started|\.size-rotated)?'),
    _names('lightning', r'lightning|lightning-promotion', r'.*'),
)
_FOLLOWING = (  # in AGENT_BRAID_HOME when it is set, else in the shared directory
    _names('telemetry', r'telemetry', r'store\.lock|metrics\.sqlite3(-journal)?'),
    _names('otel-spans', r'otel-spans', rf'store\.lock|\.tmp-[0-9a-f]{{32}}|{_DAY}-[0-9a-f]{{64}}(\.otlp\.json|\.exported)'),
)
_SHARED = (
    *_FOLLOWING,
    _names('system-one', r'system-one', rf'store\.lock|salt\.key(\.tmp)?|episodes-{_DAY}\.jsonl'),
    _names('system-one', r'system-one-replay', rf'store\.lock|episodes-{_DAY}\.jsonl'),
)
_VIEWER = (_names('viewer', r'view-ingest-token|view-owner-\d+|\.view-ingest-token\.\d+\.[0-9a-f]+'),)
_HOLDS = {'registry': 'repositories, consents and execution settings, with their backup copy, and the owner decisions on '
                      'System One (system-one-promotion.json)',
          'results': 'analysis reports and execution runs of every repository',
          'notices': 'the record of the companion',
          'notices-temporary': 'repository content that a stopped check of the companion left',
          'telemetry': 'local usage counters',
          'system-one': 'System One shadow episodes', 'otel-spans': 'laboratory spans',
          'lightning': 'the Braid Lightning laboratory', 'viewer': 'access tokens of the activity viewer',
          'finder': 'files that macOS Finder left in directories that go'}


_FOREIGN = 'is not something that Agent Braid writes'


def _shared() -> Path:
    """System One is always here; telemetry and spans without AGENT_BRAID_HOME. On Linux it is also the default home."""
    return Path.home() / '.local/share/agent-braid'


def _viewers() -> list[Path]:
    runtime = os.environ.get('XDG_RUNTIME_DIR', '')
    return [*([Path(runtime) / 'agent-braid-view'] if runtime.startswith('/') else []),
            _shared().with_name('agent-braid-view')]


def _text(path: Path) -> str:
    """A path that JSON can hold, also when its name is not valid text."""
    return str(path).encode(errors='backslashreplace').decode()


class _Scan:
    """One pass over the directories: what goes, what stays, and every reason why nothing may go. It never refuses."""

    def __init__(self, home: Path, include):
        self.include = set(include)
        self.files: list[Path] = []
        self.directories: list[Path] = []
        self.areas: dict[str, dict] = {}
        self.kept: list[dict] = []
        self.holding: set[Path] = set()  # what stays, and every directory above it
        self.blockers: list[dict] = []
        self.finder: list[Path] = []
        shared = _shared()
        # With the variable set, the counters and spans here are those of the sessions without it: another home's.
        self.others = ({shared / 'telemetry', shared / 'otel-spans'} if os.environ.get('AGENT_BRAID_HOME')
                       and home not in (shared, registry.default_home()) else set())
        self._root(home, _HOME + (_SHARED if home == shared else _FOLLOWING))
        if home != shared:
            self._root(shared, _SHARED, others=_HOME)  # on Linux another home can be there
        for viewer in dict.fromkeys(_viewers()):
            self._root(viewer, _VIEWER)
        try:
            roots = registry.registered_roots(home)[1]
        except (registry.RegistryError, OSError):
            roots = None
        for path, old in plugin_notices.leftovers():
            if not old:
                self._keep(path, 'a check of the companion can still be using it; run this again in 10 minutes')
            elif roots is None:
                self._keep(path, 'a stopped check of the companion can have left it, but the registry cannot be read, so it can '
                                 'be in a registered repository; look at it and remove it yourself')
            elif plugin_notices.touches(path, roots):
                self._keep(path, 'a stopped check of the companion can have left it, but it is in, or around, a registered '
                                 'repository; look at it and remove it yourself')
            else:
                self._tree(path, self._area('notices-temporary', path))
        for path, reason in _elsewhere(home):
            self._keep(path, reason)
        for path in self.finder:
            if path.parent in self.holding:
                self._keep(path, 'a file of macOS Finder, in a directory that stays')
            else:
                self._file(path, self._area('finder', path))

    def _root(self, root: Path, table, others=()) -> None:
        if not os.path.lexists(root):
            return
        if os.path.realpath(root) != str(root):
            self._block(root, 'is reached through a symbolic link')
            return
        children = self._children(root)
        if children:
            self.directories.append(root)
        for path in children:
            match = next((item for item in (*table, *others) if item[0].fullmatch(path.name)), None)
            if match is None:
                self._unknown(path)
            elif path in self.others:
                self._keep(path, 'written without AGENT_BRAID_HOME, so it is of another Agent Braid home; unset the variable '
                                 'and run this again for it')
            elif match not in others:
                self._store(path, *match[1:])

    def _store(self, path: Path, area: str, inside) -> None:
        if area in LABORATORY and area not in self.include:
            self._keep(path, f'{_HOLDS[area]}; add --include {area} to delete it')
            return
        total, settings = self._area(area, path), False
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
            elif area != 'notices' or child.name == _FINDER:
                self._unknown(child)
            elif self._kind(child):  # SPEC-094: a deletion leaves the mode and switch files in place
                settings = True
                self._keep(child, 'kept as a setting of the companion; without its settings, a companion that you turned off '
                                  'would be on again')
        if settings and not total['files']:
            del self.areas[area]  # only its settings are left

    def _area(self, name: str, path: Path) -> dict:
        total = self.areas.setdefault(name, {'name': name, 'holds': _HOLDS[name], 'paths': [], 'files': 0, 'bytes': 0})
        total['paths'].append(str(path))
        return total

    def _tree(self, path: Path, total: dict, only_directory: bool = False) -> None:
        kind = self._kind(path)
        if kind == 'directory':
            for child in self._children(path, listed=True):
                self._tree(child, total)
        elif kind and only_directory:
            self._unknown(path)
        elif kind:
            self._file(path, total)

    def _file(self, path: Path, total: dict) -> None:
        kind = self._kind(path)
        if kind == 'file':
            self.files.append(path)
            total['files'] += 1
            total['bytes'] += path.lstat().st_size
        elif kind:
            self._unknown(path)

    def _children(self, path: Path, listed: bool = False) -> list[Path]:
        kind = self._kind(path)
        if kind == 'directory':
            if listed:
                self.directories.append(path)
            try:
                return sorted(path.iterdir())
            except OSError:
                self._block(path, 'cannot be read')
        elif kind:
            self._unknown(path)
        return []

    def _kind(self, path: Path) -> str | None:
        """'file' or 'directory' of this user; anything else is a blocker and None."""
        try:
            info = path.lstat()
        except OSError:
            self._block(path, 'cannot be read')
            return None
        if stat.S_ISLNK(info.st_mode):
            self._block(path, 'is a symbolic link')
        elif info.st_uid != os.getuid():
            self._block(path, 'belongs to another user')
        elif stat.S_ISREG(info.st_mode):
            return 'file'
        elif stat.S_ISDIR(info.st_mode):
            return 'directory'
        else:
            self._block(path, _FOREIGN)
        return None

    def _unknown(self, path: Path) -> None:
        """A name, or a kind of file, that Agent Braid does not write there."""
        kind = self._kind(path)
        if kind == 'file' and path.name == _FINDER:
            self.finder.append(path)
        elif kind:
            self._block(path, _FOREIGN)

    def _block(self, path: Path, reason: str) -> None:
        self.blockers.append({'path': _text(path), 'reason': reason})

    def _keep(self, path: Path, reason: str) -> None:
        self.kept.append({'path': _text(path), 'reason': reason})
        self.holding.update((path, *path.parents))


def _elsewhere(home: Path) -> list[tuple[Path, str]]:
    """What Agent Braid or its operator has in other places. It is found, reported and left alone."""
    kept = []
    try:
        rows = registry.inspect_registry(home)['value']['workspaces']
    except (registry.RegistryError, OSError):
        rows = []
    for grants in sorted({row['grantStore'] for row in rows if row['grantStore']}):
        kept.append((Path(grants), 'an execution grant store, which its operator owns'))
    others = {registry.default_home(): (registry.REGISTRY_NAME, 'results')}
    if os.environ.get('AGENT_BRAID_HOME'):
        with suppress(registry.NoDataDirectory):  # the person can have named `home` because the environment names none
            others[registry.home_path()] = (registry.REGISTRY_NAME, 'results', 'telemetry', 'otel-spans')
    for other, names in others.items():
        if other != home and any(os.path.lexists(other / name) for name in names):
            kept.append((other, 'another Agent Braid home; run this again with --home for it'))
    for name, reason in (('.local/state/agent-braid', 'forecasting laboratory state and owner approvals'),
                         ('.config/agent-braid', 'forecasting laboratory state and owner approvals'),
                         ('.agent-braid', 'receipts of the capture laboratory')):
        if os.path.lexists(Path.home() / name):
            kept.append((Path.home() / name, reason))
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
    """What a deletion removes, what it leaves and what blocks it; read-only."""
    scan = _Scan(home, include)
    return {'home': home, 'scan': scan, 'areas': list(scan.areas.values()), 'kept': scan.kept, 'blockers': scan.blockers}


def delete(planned: dict) -> list[str]:
    """Delete exactly the files of `plan`; return the paths that could not be removed."""
    home, shown = planned['home'], planned['scan']
    if shown.blockers:
        raise registry.RegistryError('Nothing was deleted: the list has paths that block the deletion')
    locks = [path for path in shown.files if path.name in {'registry.lock', 'store.lock'}]
    with _held(locks):
        scan = _Scan(home, shown.include)
        if scan.blockers or (scan.files, scan.directories) != (shown.files, shown.directories):
            raise registry.RegistryError('Nothing was deleted: the data changed after it was shown; close every session '
                                         'that uses Agent Braid and run the same command again')
        remaining = []
        # The registry goes first: whatever happens next, no consent or repository stays configured. Locks go last.
        for path in sorted(scan.files, key=lambda item: 0 if item == home / registry.REGISTRY_NAME else 1 + (item in locks)):
            try:
                path.unlink(missing_ok=True)
            except OSError:
                remaining.append(_text(path))
        for path in sorted(scan.directories, key=lambda item: len(item.parts), reverse=True):
            if path in shown.holding:
                continue  # it keeps something that the plan announced
            try:
                path.rmdir()  # never recursive: a file that appeared meanwhile stays, with its directory
            except OSError:
                remaining.append(_text(path))
    return remaining
