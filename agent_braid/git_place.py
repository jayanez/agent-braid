# SPDX-License-Identifier: AGPL-3.0-only
"""Where the Git data of a checkout is, and whether that place names the checkout back.

A directory whose ``.git`` is a file can name any Git directory on the machine. Git follows it, so a
directory that somebody else prepared can make an analysis answer for another repository of the user.
``place(root)`` reads the links from the file system, starts no program, and accepts three kinds:

``own``
    ``<root>/.git`` is a directory of ``root`` itself: not a link, without a ``commondir`` file, and with
    ``HEAD``, ``objects``, ``refs`` and ``packed-refs`` that are not links.
``worktree``
    A linked worktree. ``<root>/.git`` names ``<common>/worktrees/<name>``, and the ``gitdir`` file there
    names ``<root>/.git``: Git writes both when the repository itself adds the worktree.
``configured``
    ``<root>/.git`` names a Git directory whose own ``config`` file sets ``core.worktree`` to ``root``. Git
    writes that for a submodule. For ``git init --separate-git-dir`` it does not; the owner of the
    repository can set it (``git config core.worktree <root>``, run in ``root``). Accepted only with
    ``configured=True``, because the proof opens a file of the place that is named.

Everything else raises ``Elsewhere`` with its reason, which names no path. Nothing here proves more than
the link: object stores that a repository borrows (``objects/info/alternates``) are not followed.

The ``config`` file is not parsed as Git parses it. Only the form that Git itself writes counts (a
``worktree = <path>`` line in a ``[core]`` section, without quotes or escapes); any other form is "not
proved", which refuses.
"""
from __future__ import annotations

import os
from pathlib import Path
import re
import stat

MAX_LINK = 4096 + 16  # a path and the `gitdir: ` in front of it
MAX_CONFIG = 256 * 1024
_OWN = ('HEAD', 'objects', 'refs', 'packed-refs')
_SECTION = re.compile(r'\[\s*([A-Za-z0-9.-]+)\s*\]\s*')
_WORKTREE = re.compile(r'worktree\s*=\s*([^"\\#;]*)', re.IGNORECASE)


class Elsewhere(ValueError):
    """The Git data of a directory is not proved to be its own; the argument is the reason."""


def _text(path: Path, limit: int = MAX_LINK) -> str:
    """The content of a regular file that is not a link, without its line end."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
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
            value = found.group(1).strip()
    return value or None


def place(root: Path, *, configured: bool = False) -> tuple[str, Path]:
    """The kind of ``root`` and its Git directory; for a worktree, the directory that its repository shares."""
    root = Path(root)
    entry = root / '.git'
    try:
        mode = entry.lstat().st_mode
        if stat.S_ISDIR(mode):
            if os.path.lexists(entry / 'commondir'):
                raise Elsewhere('its .git directory names the Git data of another place (commondir)')
            if any((entry / name).is_symlink() for name in _OWN):
                raise Elsewhere('its .git directory holds links to the Git data of another place')
            return 'own', entry
        if not stat.S_ISREG(mode):
            raise Elsewhere('its .git entry is a link or a special file')
        text = _text(entry)
        if not text.startswith('gitdir: '):
            raise Elsewhere('its .git file names no Git directory')
        target = Path(os.path.realpath(_named(root, text[len('gitdir: '):])))
        back, common = target / 'gitdir', target / 'commondir'
        # `lstat` first: a Git directory that is not one of a linked worktree has neither file, and nothing is opened.
        if os.path.lexists(back) and os.path.lexists(common):
            shared = Path(os.path.realpath(_named(target, _text(common))))
            if _same(_named(target, _text(back)), entry) and target.parent == shared / 'worktrees':
                return 'worktree', shared
        elif configured and stat.S_ISDIR(target.lstat().st_mode):
            named = _core_worktree(target / 'config')
            if named and _same(_named(target, named), root):
                return 'configured', target
    except FileNotFoundError:
        raise Elsewhere('it has no .git entry, or that entry names a place that does not exist') from None
    except (OSError, UnicodeError):
        raise Elsewhere('its .git entry cannot be read as the link of a checkout') from None
    raise Elsewhere('its .git file names a Git directory that does not name it back, so it may belong to another '
                    'repository')
