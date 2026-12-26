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
    ``<root>/.git`` names a Git directory whose own ``config`` file sets ``core.worktree`` to ``root``. Git
    writes that for a submodule. For ``git init --separate-git-dir`` it does not; the owner of the
    repository can set it (``git config core.worktree <root>``, run in ``root``). Accepted only with
    ``configured=True``, because the proof opens a file of the place that is named.

A Git directory borrows when it has an ``objects/info/alternates`` file, which makes Git read the objects
of the place that the file names, or when ``HEAD``, ``index``, ``objects``, ``refs``, ``packed-refs`` or
``reftable``, or anything below ``objects``, ``refs`` or ``reftable``, is a symbolic link. The Git directory
of every kind is checked for that. Other links in it (``hooks``, ``info``) carry no Git data and are not read.

Everything else raises ``Elsewhere`` with its reason, which names no path, and with ``remedy``: ``repair``
for the entry of a worktree that does not name the root back, ``configure`` for a plain Git directory that
does not, ``dissociate`` for borrowed objects, else None. The remedy is safe only for the person who made
the directory. Nothing here proves more than these files and links: the configuration of the repository
and the environment of the process are not read (``git_analysis_env`` owns those).

The ``config`` file is not parsed as Git parses it. Only the form that Git itself writes counts (a
``worktree = <path>`` line in a ``[core]`` section, plain or in quotes, without escapes); any other form is
"not proved", which refuses.
"""
from __future__ import annotations

import os
from pathlib import Path
import re
import stat

MAX_LINK = 4096 + 16  # a path and the `gitdir: ` in front of it
MAX_CONFIG = 256 * 1024
_OWN = ('HEAD', 'index', 'objects', 'refs', 'packed-refs', 'reftable')
_WALKED = ('objects', 'refs', 'reftable')
_SECTION = re.compile(r'\[\s*([A-Za-z0-9.-]+)\s*\]\s*')
_WORKTREE = re.compile(r'worktree\s*=\s*(?:"([^"\\]*)"|([^"\\#;]*))', re.IGNORECASE)
_NO_FOLLOW = getattr(os, 'O_NOFOLLOW', None)  # absent on Windows: then no `.git` file is proved


class Elsewhere(ValueError):
    """The Git data of a directory is not proved to be its own; the argument is the reason."""

    def __init__(self, reason: str, remedy: str | None = None):
        super().__init__(reason)
        self.remedy = remedy


def _text(path: Path, limit: int = MAX_LINK) -> str:
    """The content of a regular file that is not a link, without its line end."""
    if _NO_FOLLOW is None or not stat.S_ISREG(path.lstat().st_mode):
        raise OSError('not a regular file')
    # A pipe that takes the place of the file after the `lstat` must not make the open wait for a writer.
    fd = os.open(path, os.O_RDONLY | _NO_FOLLOW | getattr(os, 'O_NONBLOCK', 0))
    with os.fdopen(fd, 'rb') as stream:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError('not a regular file')
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise OSError('file too large')
    return raw.decode('utf-8').rstrip('\r\n')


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
    for line in _text(config, MAX_CONFIG).splitlines():
        line = line.strip()
        section = _SECTION.fullmatch(line)
        if line.startswith('['):
            core = bool(section) and section.group(1).lower() == 'core'
        elif core and (found := _WORKTREE.fullmatch(line)):
            value = found.group(2).strip() if found.group(1) is None else found.group(1)
    return value or None


def _links(directory: Path) -> bool:
    """Whether anything below ``directory`` is a symbolic link; no link is followed."""
    pending = [directory]
    while pending:
        try:
            with os.scandir(pending.pop()) as entries:
                for entry in entries:
                    if entry.is_symlink():
                        return True
                    if entry.is_dir(follow_symlinks=False):
                        pending.append(Path(entry.path))
        except (FileNotFoundError, NotADirectoryError):
            pass  # `reftable` or `packed-refs` need not exist, and `refs` is a file in no layout that Git writes
        except OSError:
            raise Elsewhere('a directory of its Git data cannot be read, so links in it cannot be ruled out') from None
    return False


def _borrows_nothing(data: Path, *, shared: bool = True) -> None:
    """Refuse a Git directory that reads refs, objects or an index from another place.

    ``shared`` is false for the entry of a linked worktree, which has no object store of its own.
    """
    if shared and os.path.lexists(data / 'objects' / 'info' / 'alternates'):
        raise Elsewhere('its Git directory borrows the objects of another place (objects/info/alternates)', 'dissociate')
    if any((data / name).is_symlink() for name in _OWN) or any(_links(data / name) for name in _WALKED):
        raise Elsewhere('its Git directory holds links to the Git data of another place')


def place(root: Path, *, configured: bool = False) -> tuple[str, Path]:
    """The kind of ``root`` and its Git directory; for a worktree, the directory that its repository shares."""
    root = Path(root)
    entry = root / '.git'
    try:
        mode = entry.lstat().st_mode
        if stat.S_ISDIR(mode):
            if os.path.lexists(entry / 'commondir'):
                raise Elsewhere('its .git directory names the Git data of another place (commondir)')
            _borrows_nothing(entry)
            return 'own', entry
        if not stat.S_ISREG(mode):
            raise Elsewhere('its .git entry is a link or a special file')
        text = _text(entry)
        if not text.startswith('gitdir: '):
            raise Elsewhere('its .git file names no Git directory')
        target = Path(os.path.realpath(_named(root, text[len('gitdir: '):])))
        back, common = target / 'gitdir', target / 'commondir'
        remedy = None
        # `lstat` first: a Git directory that is not one of a linked worktree has neither file, and nothing is opened.
        if os.path.lexists(back) and os.path.lexists(common):
            remedy = 'repair'
            shared = Path(os.path.realpath(_named(target, _text(common))))
            if _same(_named(target, _text(back)), entry) and target.parent == shared / 'worktrees':
                _borrows_nothing(target, shared=False)
                _borrows_nothing(shared)
                return 'worktree', shared
        elif configured and stat.S_ISDIR(target.lstat().st_mode):
            remedy = 'configure'
            named = _core_worktree(target / 'config')
            if named and _same(_named(target, named), root):
                _borrows_nothing(target)
                return 'configured', target
    except FileNotFoundError:
        raise Elsewhere('it has no .git entry, or that entry names a place that does not exist') from None
    except (OSError, UnicodeError):
        raise Elsewhere('its .git entry cannot be read as the link of a checkout') from None
    raise Elsewhere('its .git file names a Git directory that does not name it back, so it may belong to another '
                    'repository', remedy)
