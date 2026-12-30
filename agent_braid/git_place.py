# SPDX-License-Identifier: AGPL-3.0-only
"""Where the Git data of a checkout is, and whether that place names the checkout back.

A directory whose ``.git`` is a file can name any Git directory on the machine. Git follows it, so a
directory that somebody else prepared can make an analysis answer for another repository of the user.
``place(root)`` reads the links from the file system, starts no program, and accepts three kinds:

``own``
    ``<root>/.git`` is a directory of ``root`` itself: not a link, without a ``commondir`` file, and one
    that borrows nothing (below).
``worktree``
    A linked worktree. ``<root>/.git`` names ``<common>/worktrees/<name>``, and the ``gitdir`` file there
    names ``<root>/.git``: Git writes both when the repository itself adds the worktree. ``<common>`` must
    borrow nothing either.
``configured``
    ``<root>/.git`` names a Git directory whose own ``config`` (or ``config.worktree``) file sets
    ``core.worktree`` to ``root``. Git writes that for a submodule. For ``git init --separate-git-dir`` it does not; the owner of the
    repository can set it (``git config core.worktree <root>``, run in ``root``). Accepted only with
    ``configured=True``, because the proof opens a file of the place that is named.

A Git directory borrows when it has an ``objects/info/alternates`` file, which makes Git read the objects
of the place that the file names, or when a symbolic link is in the place of ``objects``, ``refs``, ``reftable``,
``logs`` or ``worktrees``, of anything below the first four, or of a file at its top (``HEAD``, ``index``,
``ORIG_HEAD``), except ``config``. The Git directory of every kind is checked for that, and so is each entry in
``worktrees``. Other directories in it (``hooks``, ``info``, ``modules``) can be links or hold them: shared hooks are
common. Git can follow such a link when a revision names it, and print the id of a commit and nothing else of it;
an analysis refused each such revision that was tried.

Two files do the same without a link, and refuse a root too: ``config``, when it gives ``extensions.refStorage`` a
location (Git 2.54; Git follows no ``include`` for it), and ``reftable/tables.list``, also the one of a linked
worktree, when it names a table with a path. For a ``worktree`` this check (``own_refs``) is made only with
``configured=True``, because it opens files of the place that is named, and a caller without that option makes it
itself once it trusts the place.

These files are what the check can read without a program. Git can still use another place than they show: with a
``core.worktree`` that names the checkout of another repository, or a ``.git`` directory that Git does not take for
one, so that it goes on to the directories above. So a caller that runs Git in the root asks it first (``QUESTION``)
and passes the answer to ``confirm``, which refuses when Git names another working tree or another Git directory
than ``place``. Registration asks Git for the top level of a directory before that, to find the root.

All of that is a look at one moment, and Git opens ``<root>/.git`` by its name again for every command: another
process can put a link in its place after the check and take it away before the next one. A path in ``GIT_DIR`` would be
followed in the same way. So a caller that gives an answer reads the place with ``Held`` and, once it has the answer
and before it gives it, calls ``check``, also when the answer is an error. ``check`` reads the place again and refuses
when an entry on the way to it, from ``.git`` up to the root of the file system, may have been exchanged meanwhile,
also when it is back: a rename gives the entry and the directory that holds it a new change time, which no program can
set. Two ordinary writes look the same when they are in two directories of which one holds the other: ``.git`` and the
top of the checkout, the top of the checkout and the directory that holds it, or the entry of a worktree in the Git
directory and the list of worktrees. Then ``check`` raises ``Unsettled``: nothing of the answer may be given, and the
caller asks again, or does so itself after ``renew``. A temporary directory that the caller makes beside the checkout is
such a write too, so it is made before ``Held`` or ``renew``. What this does not see: an exchange inside the Git
directory (of its ``refs``, or a ``commondir`` that comes and goes), one of a directory above the checkout that is undone
and followed by a new entry in that directory (new entries are common there, so they are no sign), a mount, and a file
system that keeps no change time for a rename.

None of that holds against another user who can write there: he can exchange a directory at any time, or leave one before
the call. So every entry on the way to ``.git`` and to the Git directory that is used must be one that only this user can
change (``private_place``), and in the Git directory so must each file and directory at its top, each entry of
``worktrees`` with the files and directories at its top, and everything below ``objects``, ``refs``, ``reftable`` and
``logs`` but the files below ``objects``. On the way a directory with the sticky bit is enough; for the checkout and in the
Git directory it is not, because a new entry (a ``commondir``, a ref) changes an answer there. Not looked at: the files
below ``objects``, what is in another directory of the Git directory (``info``, ``hooks``, ``modules``), and what is in the
checkout. A process of this user is not kept out; ``SECURITY.md`` says so.

Everything else raises ``Elsewhere`` with its reason, which names no path, and with ``remedy``: ``repair``
for the entry of a worktree that does not name the root back, ``configure`` for a plain Git directory that
does not, ``dissociate`` for borrowed objects, ``own-way`` for a place that another user can change, with that place in
``open`` and the Git directory in ``data`` when it is inside one, ``own-directory`` for the same on the way to something new
(``new_entry``), else None, as for a link at the name of an output (``output``). The remedy is safe only for the person who made
the directory. Nothing here proves more than that: the rest of the configuration and the environment of the
process are not read (``git_analysis_env`` owns those).

The files are not parsed as Git parses them. As a proof (``configured``) only the form that Git itself writes
counts: a ``worktree = <path>`` line in a ``[core]`` section, plain or in quotes, without escapes. The other way
round, every line that could set ``refStorage`` counts, in whatever section it is, and must have the name of a
backend as its value. Anything else refuses.
"""
from __future__ import annotations

import errno
import os
from pathlib import Path
import re
import stat

from . import private_place

MAX_LINK = 4096 + 16  # a path and the `gitdir: ` in front of it
MAX_CONFIG = 16 * 1024 * 1024  # thousands of branches have a section each
QUESTION = ('rev-parse', '--show-toplevel', '--git-common-dir')  # for Git in the root; its output goes to `confirm`
_WALKED = ('objects', 'refs', 'reftable', 'logs')
_LINKED = 'its Git directory holds links to the Git data of another place'
_SECTION = re.compile(r'\[\s*([A-Za-z0-9.-]+)\s*\]\s*')
_WORKTREE = re.compile(r'worktree\s*=\s*(?:"([^"\\]*)"|([^"\\#;]*))', re.IGNORECASE)
# A line that sets the name, also after a section header on the same line.
_REF_STORAGE = re.compile(r'(?:^|\])\s*refstorage\s*(?:=\s*(.*))?$', re.IGNORECASE)
_BACKEND = re.compile(r'(?:files|reftable|"files"|"reftable")\s*(?:[#;].*)?', re.IGNORECASE)
EXCHANGED = ('the source changed during observation: its Git directory may have been exchanged; ask again when nothing '
             'writes to it')
OPEN_DIRECTORY = ('another user of this computer can change the directory in which it would be made, or one on the way there, so he '
                  'can put something else in its place')
OPEN_LINK = ('a symbolic link is at the name of the output, where another user of this computer can have put it; give the path of the '
             'file itself')
_NO_FOLLOW = getattr(os, 'O_NOFOLLOW', None)  # absent on Windows: then no `.git` file is proved


class Elsewhere(ValueError):
    """The Git data of a directory is not proved to be its own; the argument is the reason."""

    def __init__(self, reason: str, remedy: str | None = None):
        super().__init__(reason)
        self.remedy = remedy
        self.open: private_place.Open | None = None
        self.data: Path | None = None


class Unsettled(Elsewhere):
    """Everything is where it was, but it may have been exchanged meanwhile: the same work can be done once more."""


def _bytes(path: Path, limit: int, no_follow: int = 0) -> bytes:
    """The content of a regular file."""
    # A pipe in the place of the file must not make the open wait for a writer.
    fd = os.open(path, os.O_RDONLY | no_follow | getattr(os, 'O_NONBLOCK', 0))
    with os.fdopen(fd, 'rb') as stream:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError('not a regular file')
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise OSError('file too large')
    return raw


def _text(path: Path) -> str:
    """The content of a regular file that is not a link, without its line end."""
    if _NO_FOLLOW is None or not stat.S_ISREG(path.lstat().st_mode):
        raise OSError('not a regular file')
    return _bytes(path, MAX_LINK, _NO_FOLLOW).decode('utf-8').rstrip('\r\n')


def _named(base: Path, text: str) -> Path:
    """The path that a Git file holds; a relative one starts at the directory of the file."""
    if not text or '\0' in text or '\n' in text:
        raise OSError('not a path')
    return base / text


def _same(named: Path, path: Path) -> bool:
    """The same file, not the same text: a file system that ignores case spells one path in several ways."""
    try:
        return os.path.samefile(named, path)
    except FileNotFoundError:
        return False


def _core_worktree(config: Path) -> str | None:
    value, core = None, False
    for line in os.fsdecode(_bytes(config, MAX_CONFIG, _NO_FOLLOW or 0)).splitlines():
        line = line.strip()
        section = _SECTION.fullmatch(line)
        if line.startswith('['):
            core = bool(section) and section.group(1).lower() == 'core'
        elif core and (found := _WORKTREE.fullmatch(line)):
            value = found.group(2).strip() if found.group(1) is None else found.group(1)
    return value or None


def _names(data: Path, root: Path) -> bool:
    """Whether a configuration file of ``data`` names ``root``. A sparse checkout moves the setting to the second one."""
    values = (_core_worktree(data / name) for name in ('config', 'config.worktree') if os.path.lexists(data / name))
    return any(value and _same(_named(data, value), root) for value in values)


def _open(found: private_place.Open, data: Path | None = None) -> Elsewhere:
    refusal = Elsewhere('another user of this computer can change it, its Git data or a directory on the way to them', 'own-way')
    refusal.open, refusal.data = found, data
    return refusal


def _exposed(path: Path) -> bool:
    """Whether another user can get into ``path``; refuse when he can change an entry on the way to it."""
    try:
        return private_place.way(path)
    except private_place.Open as found:
        raise _open(found) from None


def _checkout(entry: Path) -> bool:
    """The same for the ``.git`` entry of a checkout, and refuse when another user can add an entry beside it."""
    _exposed(entry.parent)
    return _exposed(entry)


def _look(path: Path, data: Path) -> None:
    """Refuse when another user, who can get into the Git directory ``data``, can change this entry of it."""
    try:
        private_place.look(path)
    except private_place.Open as found:
        raise _open(found, data) from None
    except FileNotFoundError:
        pass  # Git makes and removes files there all the time


def _links(directory: Path, data: Path | None) -> bool:
    """Whether anything below ``directory`` is a symbolic link; no link is followed.

    ``data`` is the Git directory when another user can get into it; then an entry that he can change refuses, but for
    a file below ``objects``: there can be very many, and Git names them by their content."""
    files = directory.name != 'objects'
    pending = [directory]
    while pending:
        try:
            with os.scandir(pending.pop()) as entries:
                for entry in entries:
                    if entry.is_symlink():
                        return True
                    inner = entry.is_dir(follow_symlinks=False)
                    if data and (inner or files):
                        _look(Path(entry.path), data)
                    if inner:
                        pending.append(Path(entry.path))
        except (FileNotFoundError, NotADirectoryError):
            pass  # `reftable` or `packed-refs` need not exist, and `refs` is a file in no layout that Git writes
        except OSError:
            raise Elsewhere('a directory of its Git data cannot be read, so links in it cannot be ruled out') from None
    return False


def _borrows_nothing(data: Path, *, exposed: bool, shared: bool = True) -> None:
    """Refuse a Git directory that reads refs, objects or an index from another place, or in which another user can write.

    ``shared`` is false for the entry of a linked worktree, which has no object store of its own.
    """
    if shared and os.path.lexists(data / 'objects' / 'info' / 'alternates'):
        raise Elsewhere('its Git directory borrows the objects of another place (objects/info/alternates)', 'dissociate')
    for path in data.iterdir():
        # A file here can name a commit (HEAD, ORIG_HEAD, or any other name as a revision); the configuration does not.
        if path.is_symlink() and path.name != 'config' and (path.name in (*_WALKED, 'worktrees') or not path.is_dir()):
            raise Elsewhere(_LINKED)
        if path.name == 'config' and path.is_symlink():
            _exposed(path)  # it leads out of this directory
        elif exposed and not path.is_symlink():
            _look(path, data)
    if any(_links(data / name, data if exposed else None) for name in _WALKED):
        raise Elsewhere(_LINKED)
    if shared and (data / 'worktrees').is_dir():
        for entry in (data / 'worktrees').iterdir():
            if entry.is_symlink():
                raise Elsewhere(_LINKED)
            if entry.is_dir():
                if exposed:
                    _look(entry, data)
                _borrows_nothing(entry, exposed=exposed, shared=False)


def own_refs(data: Path) -> None:
    """Refuse a Git directory whose files read the refs from a place that they name.

    A link is followed, as Git does: here a file proves nothing, it is only searched."""
    for tables in (data / 'reftable', *data.glob('worktrees/*/reftable')):
        try:
            names = _bytes(tables / 'tables.list', MAX_CONFIG)
        except (FileNotFoundError, NotADirectoryError):
            continue
        except OSError:
            raise Elsewhere('the list of its tables of refs cannot be read') from None
        if b'/' in names or b'\\' in names:
            raise Elsewhere('its Git directory reads the refs of another place (reftable/tables.list)')
    try:
        lines = os.fsdecode(_bytes(data / 'config', MAX_CONFIG)).split('\n')
    except FileNotFoundError:
        return
    except OSError:
        raise Elsewhere('the configuration of its Git directory cannot be read') from None
    if not all(_BACKEND.fullmatch((found.group(1) or '').strip()) for found in map(_REF_STORAGE.search, lines) if found):
        raise Elsewhere('its configuration reads the refs of another place (extensions.refStorage)')


def _pointer(entry: Path) -> Path:
    """The path in a ``.git`` file, as it is."""
    text = _text(entry)
    if not text.startswith('gitdir: '):
        raise Elsewhere('its .git file names no Git directory')
    return _named(entry.parent, text[len('gitdir: '):])


def _target(entry: Path) -> Path:
    """The Git directory that a ``.git`` file names."""
    return Path(os.path.realpath(_pointer(entry)))


def shared_by_name(root: Path) -> Path:
    """The Git directory that a linked worktree shares, only by the path in its ``.git`` file: nothing else is opened.

    ``place`` accepts a worktree only when its repository says the same, so a caller that uses some repositories only can
    leave the others without a look at them. OSError or ``Elsewhere`` when there is no such file."""
    try:
        return _target(Path(root) / '.git').parent.parent
    except UnicodeError:
        raise Elsewhere('its .git file names no Git directory') from None


def place(root: Path, *, configured: bool = False) -> tuple[str, Path]:
    """The kind of ``root`` and its Git directory; for a worktree, the directory that its repository shares."""
    root = Path(root)
    entry = root / '.git'
    try:
        mode = entry.lstat().st_mode
        if stat.S_ISDIR(mode):
            if os.path.lexists(entry / 'commondir'):
                raise Elsewhere('its .git directory names the Git data of another place (commondir)')
            _borrows_nothing(entry, exposed=_checkout(entry))
            own_refs(entry)
            return 'own', entry
        if not stat.S_ISREG(mode):
            raise Elsewhere('its .git entry is a link or a special file')
        target = _target(entry)
        back, common = target / 'gitdir', target / 'commondir'
        remedy = None
        # `lstat` first: a Git directory that is not one of a linked worktree has neither file, and nothing is opened.
        if os.path.lexists(back) and os.path.lexists(common):
            remedy = 'repair'
            shared = Path(os.path.realpath(_named(target, _text(common))))
            if _same(_named(target, _text(back)), entry) and target.parent == shared / 'worktrees':
                # The three names that Git follows: the file, the path in it, and the one in `commondir`.
                _checkout(entry)
                _borrows_nothing(target, exposed=_exposed(_pointer(entry)), shared=False)
                _borrows_nothing(shared, exposed=_exposed(_named(target, _text(common))))
                if configured:
                    own_refs(shared)
                return 'worktree', shared
        elif configured and not os.path.lexists(common) and stat.S_ISDIR(target.lstat().st_mode):
            remedy = 'configure'
            if _names(target, root):
                _checkout(entry)
                _borrows_nothing(target, exposed=_exposed(_pointer(entry)))
                own_refs(target)
                return 'configured', target
    except FileNotFoundError:
        raise Elsewhere('it has no .git entry, or that entry names a place that does not exist') from None
    except (OSError, UnicodeError):
        raise Elsewhere('its .git entry cannot be read as the link of a checkout') from None
    raise Elsewhere('its .git file names a Git directory that does not name it back, so it may belong to another '
                    'repository', remedy)


def _entered() -> Path:
    """The current directory by the way that the shell came, which it keeps in ``PWD``, when that way still leads there.

    The system knows the directory only without the links on that way."""
    named = os.environ.get('PWD', '')
    try:
        if os.path.isabs(named) and os.path.samefile(named, '.'):
            return Path(named)
    except (OSError, ValueError):
        pass
    return Path.cwd()


def given(path: Path) -> tuple[Path, Path, Path]:
    """The top of the checkout that holds ``path``, its Git directory, and ``path`` without links, for a path that nobody
    registered.

    The way is looked at as it was given: a link in a directory that another user can change leads where he wants, and
    what is there can be in order. A relative path starts on the way by which the shell came to the current directory
    (``_entered``). Where ``PWD`` does not say that way, a link on it is not seen. Only ``.git`` entries are searched, but Git also takes a directory for a repository
    that holds the files of a Git directory itself. So a path without such an entry from there up is refused, and the
    caller asks Git in ``path``, not only in the top (``confirm``): between the two there can be such a directory."""
    try:
        path = Path(path).expanduser()
        _exposed(path if path.is_absolute() else _entered() / path)
        real = path.resolve(strict=True)
    except (FileNotFoundError, NotADirectoryError):
        raise Elsewhere('it does not exist') from None
    except (OSError, RuntimeError):  # RuntimeError: no home for a `~name`; before Python 3.13 also a loop of links
        raise Elsewhere('the way to it cannot be read') from None
    for root in (real, *real.parents):
        if os.path.lexists(root / '.git'):
            return root, place(root, configured=True)[1], real
    raise Elsewhere('no directory from there up has a .git entry')


def reached(path: Path) -> Path:
    """``path`` without links, for a path that was typed; refuse when it is not that already and another user can change the
    way as it was typed.

    Call it before anything else resolves the path: his link can lead to a place that is in order, and nothing of the link
    is left in a resolved path. A path that is without links already is not looked at: whoever reads the place asks ``place``
    for it, and one that must stay usable, such as the registered root of a run that was started, passes."""
    path = Path(path).expanduser()
    way = path if path.is_absolute() else _entered() / path
    real = path.resolve(strict=True)
    if str(way) != str(real):
        _exposed(way)
    return real


def new_entry(path: Path) -> None:
    """Refuse when another user can exchange what this user makes at ``path``, or lead him elsewhere with a link on the way.

    Call it with the path as it was typed. What is at ``path`` already is for the caller: in a directory with the sticky
    bit, such as ``/tmp``, which is accepted, another user can be the first to use the name."""
    try:
        private_place.way((path if path.is_absolute() else _entered() / path).parent, passed=True)
    except private_place.Open as found:
        refusal = Elsewhere(OPEN_DIRECTORY, 'own-directory')
        refusal.open = found
        raise refusal from None


def output(path: Path) -> Path | int:
    """Where to open the file that this user wants at ``path``: a path to open without following a link, or the number of a
    descriptor that this process has open, such as 1 for ``/dev/stdout``.

    A link at the name is followed only where nobody but this user and root can have put it, and what it leads to is asked
    the same. So between this look and the opening only they can exchange an entry; at a name in a directory with the
    sticky bit another user can still make one, and the caller looks at what it opened."""
    descriptors = {os.path.realpath(place) for place in ('/dev/fd', '/proc/self/fd')}
    for _ in range(private_place.MAX_LINKS):
        new_entry(path)
        if path.name.isdecimal() and os.path.realpath(path.parent) in descriptors:
            if len(path.name) > 9:  # no descriptor has such a number; os.dup can fail on one with an OverflowError
                raise OSError(errno.EBADF, os.strerror(errno.EBADF), str(path))
            return int(path.name)
        if not path.is_symlink():
            return path
        try:
            path = private_place.follow(path)
        except private_place.Open:
            raise Elsewhere(OPEN_LINK) from None
    raise OSError(errno.ELOOP, os.strerror(errno.ELOOP), str(path))


def confirm(root: Path, shared: Path, answer: bytes, asked: Path | None = None) -> Path:
    """The top directory as Git names it; refuse unless Git, asked ``QUESTION`` in ``root``, named ``root`` and the
    directory that ``place`` returned.

    ``asked`` is the directory below ``root`` where Git was asked, when it was not ``root``."""
    lines = os.fsdecode(answer).removesuffix('\n').split('\n')
    try:
        for end in range(1, len(lines)):  # a path can hold a line end itself, and Git prints it as it is
            tree, data = '\n'.join(lines[:end]), '\n'.join(lines[end:])
            if tree and data and _same(Path(tree), root) and _same(Path(asked or root, data), shared):
                return Path(tree)
    except OSError:
        pass
    raise Elsewhere('Git reads another working tree or other Git data there than its own')


def _way(path: Path) -> list[tuple[int, int, int, int, bool] | None]:
    """Device, inode, change time, write time and whether it is a directory, for ``path`` and each directory above it."""
    found = []
    for entry in (path, *path.parents):
        try:
            seen = entry.lstat()
            found.append((seen.st_dev, seen.st_ino, seen.st_ctime_ns, seen.st_mtime_ns, stat.S_ISDIR(seen.st_mode)))
        except OSError:
            found.append(None)
    return found


def _exchanged(before: list, after: list, strict: int) -> bool:
    """Whether an entry on the way may be, or may have been, another one; see the module text for ``strict``, the last
    level where a new entry excuses nothing."""
    for level, (was, now) in enumerate(zip(before, after)):
        if was == now:
            continue
        if was is None or now is None or was[:2] != now[:2] or not now[4]:
            return True
        # A new entry in a directory changes its times too, so it counts only together with the directory that holds it.
        # Above the checkout both change often (a home or a temporary directory): there the last event must be no new entry,
        # which sets the two times to one value.
        if before[level + 1:level + 2] != after[level + 1:level + 2] and (level <= strict or now[2] != now[3]):
            return True
    return False


def _replaced(before: list, after: list) -> bool:
    """Whether an entry on the way is another one than it was, whatever the times say."""
    return any((was and was[:2]) != (now and now[:2]) for was, now in zip(before, after))


class Held:
    """The place of ``root``, for a ``check`` after the last command of Git; see the module text.

    ``read`` looks at the place and gives what ``place`` gives, or None for a place that the caller does not use.
    """

    def __init__(self, root: Path, read):
        self.read = read
        entry = Path(root) / '.git'
        self.ways = {entry: _way(entry)}  # before the first look, so that nothing can change between the two
        self.found = read()
        if self.found is not None:
            try:
                for path in (self.found[1], entry if entry.is_dir() else _target(entry)):
                    self.ways.setdefault(path, _way(path))
            except (OSError, UnicodeError):
                raise Elsewhere(EXCHANGED) from None

    def check(self) -> None:
        # The second look comes first: what is exchanged during it changes a time as well.
        found, ways = self.read(), {path: _way(path) for path in self.ways}
        if found != self.found or any(_replaced(way, ways[path]) for path, way in self.ways.items()):
            raise Elsewhere(EXCHANGED)
        # What holds a `.git` is a checkout, and its own times count too (level 1).
        if any(_exchanged(way, ways[path], path.name == '.git') for path, way in self.ways.items()):
            raise Unsettled(EXCHANGED)

    def renew(self) -> None:
        """Take the times anew, for work that starts now; refuse when an entry is another one than at the start."""
        before, self.ways = self.ways, {path: _way(path) for path in self.ways}  # before the look, as at the start
        if self.read() != self.found or any(_replaced(way, self.ways[path]) for path, way in before.items()):
            raise Elsewhere(EXCHANGED)
