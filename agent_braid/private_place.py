# SPDX-License-Identifier: AGPL-3.0-only
"""Whether another user of the computer can change or read a place of this user.

``way(path)`` goes from the root of the file system to ``path`` as the system does, through every link, and raises
``Open`` at the first directory that another user can change: there he can put something else in the place of what
follows, or, in ``path`` itself, add something. ``look(path)`` asks that of one entry, and ``private(path)`` whether
anybody else has any access to it.

Another user is everybody but this user, root and the owner of ``/``. The last one is root too, except in a sandbox with
its own numbers for users, which shows root as nobody. He can change an entry when one of these holds:

``owner``
    it is his: he can give himself every right;
``mode``
    its mode lets everybody or a group write that has another member. A directory with the sticky bit, where each user can
    add entries but exchange only his own, is no reason on the way to ``path``, and is one for ``path`` itself. A group
    with this user alone is common on Linux, and with it a mask that lets the group write. With a POSIX access list the
    bits of the group stand for every user in the list, so they count;
``list``
    an access list of macOS allows it, to a user or to a group with another member. An entry that denies is no reason:
    macOS puts one on every home directory;
``volume``
    it is on a volume of macOS that ignores ownership, as external ones do from the start: whoever reaches it is taken for
    the owner. That is no reason when nobody else has the group ``staff``, which macOS gives to the account of every person.

Below a directory that no other user can enter nothing counts: he does not get there, whatever its mode.

What it does not see: accounts that only a directory service knows, when it does not list them; an access list of another
kind, on a network file system; in a sandbox with its own numbers for users, an owner that it shows as the owner of
``/``; a service account of macOS on a volume that ignores ownership; and what another process already has open. Who is in
a group is asked once in a process. On Windows nothing is checked.
"""
from __future__ import annotations

import errno
from functools import lru_cache
import os
from pathlib import Path
import stat
import sys

_MACOS = sys.platform == 'darwin'
_STAFF = 20
_SETUP = '_mbsetupuser'  # Apple's Setup Assistant: every Mac has it in the group `admin`, and nobody can log in with it
_CHANGES = frozenset(('write', 'append', 'delete', 'delete_child', 'writesecurity', 'chown'))
_ENTERS = frozenset(('execute',))
MAX_LINKS = 40
_IGNORES_OWNERSHIP = 0x00200000  # MNT_IGNORE_OWNERSHIP in <sys/mount.h>


class Open(Exception):
    """Another user can change ``path``; ``how`` is one of the words above."""

    def __init__(self, path: Path, how: str):
        super().__init__(how)
        self.path, self.how = path, how


def _trusted() -> set[int]:
    return {os.getuid(), 0, os.lstat('/').st_uid}


@lru_cache(maxsize=None)
def _accounts() -> tuple:
    import pwd
    return tuple(pwd.getpwall())


@lru_cache(maxsize=None)
def _groups_of(name: str, gid: int) -> frozenset[int]:
    return frozenset(os.getgrouplist(name, gid if gid < 2**31 else gid - 2**32))  # `nobody` of macOS has -2


@lru_cache(maxsize=None)
def _shared(gid: int) -> bool:
    """Whether another user is in this group."""
    import grp
    import pwd
    trusted = _trusted()
    others = [row for row in _accounts() if row.pw_uid not in trusted and row.pw_name != _SETUP]
    try:
        group = grp.getgrgid(gid)
    except KeyError:
        group = None
    ours = {row.pw_name for row in _accounts()} - {row.pw_name for row in others}
    try:
        me = pwd.getpwuid(os.getuid()).pw_name
    except KeyError:  # a container can run with a number that has no account
        me = None
    if any(row.pw_gid == gid for row in others) or (group and set(group.gr_mem) - ours - {me}):
        return True
    if me is not None and me not in ours:  # a directory service that does not list its accounts: only the name can tell
        return group is None or group.gr_name != me
    # A group of macOS can hold other groups, and `everyone` lists nobody.
    return _MACOS and any(gid in _groups_of(row.pw_name, row.pw_gid) for row in others)


@lru_cache(maxsize=None)
def _library():
    import ctypes
    library = ctypes.CDLL(None, use_errno=True)
    library.acl_get_link_np.argtypes, library.acl_get_link_np.restype = [ctypes.c_char_p, ctypes.c_int], ctypes.c_void_p
    library.acl_to_text.argtypes, library.acl_to_text.restype = [ctypes.c_void_p, ctypes.c_void_p], ctypes.c_void_p
    library.acl_free.argtypes = [ctypes.c_void_p]
    # The name without a suffix is the older structure on a Mac with an Intel processor.
    library.volume = getattr(library, 'statfs$INODE64' if os.uname().machine == 'x86_64' else 'statfs')
    library.volume.argtypes = [ctypes.c_char_p, ctypes.c_void_p]
    return library


def _entries(path: Path) -> list[str]:
    """The lines of the access list of macOS; none without a list."""
    import ctypes
    library = _library()
    found = library.acl_get_link_np(os.fsencode(path), 0x100)  # ACL_TYPE_EXTENDED
    if not found:
        code = ctypes.get_errno()
        if code in (errno.ENOENT, errno.ENOTSUP, errno.EOPNOTSUPP):  # the first one says "no list"; the path was just seen
            return []
        raise OSError(code, os.strerror(code), str(path))
    try:
        text = library.acl_to_text(found, None)
        if not text:
            raise OSError(errno.EIO, 'the access list cannot be read', str(path))
        try:
            return ctypes.string_at(text).decode('utf-8', 'surrogateescape').splitlines()[1:]  # after `!#acl 1`
        finally:
            library.acl_free(text)
    finally:
        library.acl_free(found)


def _allows(path: Path, rights: frozenset[str] | None) -> bool:
    """Whether the access list of macOS gives another user one of ``rights``, or anything at all with None."""
    for line in _entries(path) if _MACOS else ():
        # `<user or group>:<uuid>:<name>:<number>:<allow or deny>[,<flag>...]:<right>[,<right>...]`
        who, number, kind, allowed = line.rsplit(':', 3)
        if kind.split(',')[0] == 'deny' or (rights is not None and rights.isdisjoint(allowed.split(','))):
            continue
        if not number.isdigit() or (_shared(int(number)) if who.startswith('group:') else int(number) not in _trusted()):
            return True
    return False


def _without_owners(path: Path) -> bool:
    """Whether the volume ignores ownership and another account is in the group ``staff``."""
    if not _MACOS:
        return False
    import ctypes
    import struct
    answer = ctypes.create_string_buffer(4096)  # `struct statfs` has 2168 bytes, and its flags are at byte 64
    if _library().volume(os.fsencode(path), answer):
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code), str(path))
    return bool(struct.unpack_from('=I', answer, 64)[0] & _IGNORES_OWNERSHIP) and _shared(_STAFF)


def _bits(path: Path, info: os.stat_result, everybody: int) -> bool:
    """Whether the mode gives another user a right; ``everybody`` is its bit for everybody."""
    if info.st_mode & everybody:
        return True
    if not info.st_mode & everybody << 3:
        return False
    if not _MACOS and hasattr(os, 'getxattr'):
        try:
            os.getxattr(path, 'system.posix_acl_access', follow_symlinks=False)
            return True
        except OSError as exc:
            if exc.errno not in (errno.ENODATA, errno.ENOTSUP, errno.EOPNOTSUPP):
                raise
    return _shared(info.st_gid)


def look(path: Path, info: os.stat_result | None = None, *, passed: bool = False) -> None:
    """Raise ``Open`` when another user can change this file or directory, if he gets to it.

    ``passed``: this directory only leads to an entry of this user, and the sticky bit keeps others from exchanging it."""
    info = info or os.lstat(path)
    if info.st_uid not in _trusted():
        raise Open(path, 'owner')
    if _without_owners(path):
        raise Open(path, 'volume')
    if not (passed and info.st_mode & stat.S_ISVTX) and _bits(path, info, stat.S_IWOTH):
        raise Open(path, 'mode')
    if _allows(path, _CHANGES):
        raise Open(path, 'list')


def way(path: Path, *, passed: bool = False) -> bool:
    """Raise ``Open`` for the first entry on the way to ``path``, itself included, that another user can change.

    Else whether another user can get into ``path``: when not, nothing below it needs a look.

    ``passed``: this user makes a new entry in ``path``, where the sticky bit keeps others from exchanging it."""
    if not hasattr(os, 'getuid'):
        return False
    here, reached = Path('/'), {}  # for each directory, whether another user can get into it
    left, links = list(reversed(Path(path if os.path.isabs(path) else Path.cwd() / path).parts[1:])), 0
    while True:
        if here not in reached:
            info, exposed = os.lstat(here), reached.get(here.parent, True)
            if exposed:
                look(here, info, passed=stat.S_ISDIR(info.st_mode))
            if not stat.S_ISDIR(info.st_mode):
                return exposed
            reached[here] = exposed and (_bits(here, info, stat.S_IXOTH) or _allows(here, _ENTERS) or _without_owners(here))
        if not left:
            if reached.get(here.parent, True):
                look(here, passed=passed)  # else nothing excuses the last one, which a `..` can have passed before
            return reached[here]
        if (part := left.pop()) == '..':
            here = here.parent
            continue
        following = here / part
        info = os.lstat(following)
        if not stat.S_ISLNK(info.st_mode):
            here = following
            continue
        links += 1
        if links > MAX_LINKS:
            raise OSError(errno.ELOOP, os.strerror(errno.ELOOP), str(path))
        if reached[here] and info.st_uid not in _trusted():
            raise Open(following, 'owner')  # his own link in a directory with the sticky bit
        target = os.readlink(following)
        here = Path('/') if os.path.isabs(target) else here
        left.extend(part for part in reversed(target.split('/')) if part not in ('', '.'))


def follow(path: Path) -> Path:
    """Where the symbolic link at ``path`` leads, one step. Raise ``Open`` when another user can have put it there: in a
    directory that he can change, also one with the sticky bit, or when it is his."""
    if hasattr(os, 'getuid'):
        way(path.parent)
        if os.lstat(path).st_uid not in _trusted():
            raise Open(path, 'owner')
    return path.parent / os.readlink(path)


def private(path: Path, info: os.stat_result) -> str | None:
    """None when only this user has access to the file or directory, else how another one has it."""
    if info.st_uid != os.getuid():
        return 'owner'
    if info.st_mode & 0o077:
        return 'mode'
    return 'list' if _allows(path, None) else 'volume' if _without_owners(path) else None
