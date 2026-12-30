# SPDX-License-Identifier: AGPL-3.0-only
"""The activity-viewer server: credentials, request checks, limits and the route table.

This module is the HTTP boundary of the read-only activity viewer. It follows
specs/061-activity-viewer/contracts/ui-security-privacy.md; the refusal status table there is
normative. It binds only 127.0.0.1 or ::1, writes no access log, and has no route that executes,
grants, schedules or writes anything.

Any user of the computer can connect to a port. What Agent Braid itself sends (`PRIVATE_ROUTES`) therefore goes to a socket
file in the private runtime directory, where no other user can connect or put a socket of their own.

What lives here (SPEC-061 T016): the one-time open code exchanged for a read cookie, a view key and an answer key, the ingest token
file and bearer check, `Host`, `Origin` and `Sec-Fetch-Site` checks, the response headers, body,
connection and timeout limits, strict JSON body parsing, and the route table with its refusals.
T017 adds Server-Sent Events on `/events` with `Last-Event-ID` resume, `/snapshot` (the viewer model
of the retained events plus the dropped-attribute names inventory) and replay loading.
What plugs in later: hook ingest (T019), the pending-attention inbox (T090), OTLP ingest (T018), frames
(T027) and the static bundle (T024). They register through `read_handlers`, `ingest_handlers`, `bundle` and `names_inventory`;
a route with nothing registered answers 404.

Vendored code (SPEC-061 T025): `/web/vendor/<path>` serves a nested file of the vendored Three.js tree
only when `<path>` is listed in the vendor `manifest.json` and the bytes read at that request hash to
the listed SHA-256. Anything else (unlisted, hash mismatch, missing, symbolic link, spelling that is not
exactly a listed path, oversized) answers 404 with the contract headers, like an unknown bundle name.
Owner approval 2026-11-02, recorded in contracts/ui-security-privacy.md.

Event delivery: a client without `Last-Event-ID` receives every retained event (led by a
`ring-evicted` gap when some were lost) and then live events. Each frame is `id: <seq>` plus one
`data:` line of the canonical event JSON, so resuming from the last id repeats and skips nothing. The
contract defines no status for a `Last-Event-ID` the store has not reached (for example after a
server restart): it is answered with the full retained replay, as is an id that is not a number.
A subscriber that fell behind is closed and resumes with its last id.
"""
from __future__ import annotations

import base64
import contextlib
import errno
import fcntl
import hashlib
import hmac
import json
import math
import os
import re
import secrets
import signal
import socket
import socketserver
import stat
import sys
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator, Mapping
from urllib.parse import parse_qs

from agent_braid import private_place
from agent_braid.view_loom import MAX_EVENTS, MAX_LINE_BYTES, MAX_SEQ, canonical_bytes, parse_stream
from agent_braid.view_ingest import INGEST_STATUSES, MAX_INVENTORY_NAME_LENGTH, MAX_INVENTORY_NAMES, IngestRefusal
from agent_braid.view_model import build_model
from agent_braid.view_paths import WEB_SOURCE_DIR, vendor_dir_of
from agent_braid.view_roots import replay_with_roots
from agent_braid.view_store import LoomStore, StoreError, SubscriberDropped

LOOPBACK_HOSTS = ("127.0.0.1", "::1")
MAX_CONNECTIONS = 32  # on the port, and as many again on the private socket
PRIVATE_QUEUE = 128  # connections that wait on the private socket: a full queue turns one away at once, where a port lets it wait
SOCKET_TIMEOUT = 10.0
HEARTBEAT_SECONDS = 15.0
OTLP_BODY_LIMIT = 1024 * 1024
HOOK_BODY_LIMIT = 256 * 1024
INBOX_BODY_LIMIT = 16 * 1024
MAX_JSON_DEPTH = 64
INGEST_TOKEN_NAME = "view-ingest-token"
OWNER_TOKEN_PREFIX = "view-owner-"  # "<prefix><port>": the owner credential of one running viewer (T067)
OWNER_FILE_MARK = "\nlocked\n"  # after the token: the viewer that wrote this file keeps it locked while it runs
SHOWS_TEXT_MARK = "inbox-text\n"  # after that: it runs with `--inbox-text`, so a sender may give it question text
SOCKET_PREFIX = "view-ingest-"  # "<prefix><port>": the private socket of the viewer on that port
START_WAIT_SECONDS = 5.0  # how long a starting viewer waits for another one that is starting
OPEN_CODE_PATH = "/v1/open-code"
OPEN_CODE_TTL_SECONDS = 120.0  # an open code issued on demand is single-use and short-lived
MAX_PENDING_OPEN_CODES = 4
MAX_READ_SESSIONS = 8  # opened links whose read cookie and keys are valid at once; the oldest is dropped beyond this
COOKIE_PREFIX = "braid_view"  # each server names its own cookie "<prefix>_<port>"
# A browser sends the cookie to every port of 127.0.0.1, so any local web server can receive it. What the viewer observed
# therefore needs the view key too. Only the page of `/open` ever holds it, in this element, and sends it in this header.
KEY_HEADER = "Agent-Braid-View-Key"
KEY_ELEMENT = b'<meta name="view-key" content="%s">'
# The other direction: when the viewer has stopped, a program of another user can take the port and answer a page that is still
# open. So that page has a second secret, which it never sends, and accepts only an answer that has it in this header.
ANSWER_HEADER = "Agent-Braid-Answer-Key"
ANSWER_ELEMENT = b'<meta name="answer-key" content="%s">'
HOOK_PATH = "/hook/claude"
INBOX_HOOK_PATH = "/hook/pending"  # reduced envelopes for the pending-attention inbox (view_inbox)
INBOX_PATH = "/pending"
USAGE_PATH = "/v1/usage"  # closed UI interaction names for opt-in local telemetry
USAGE_BODY_LIMIT = 256
EVENT_POLL_SECONDS = 0.25
_MAX_REQUEST_LINE = 65537  # the http.server request-line limit (its _MAXLINE + 1)
MAX_REPLAY_BYTES = MAX_EVENTS * (MAX_LINE_BYTES + 1)
VENDOR_PREFIX = "/web/vendor/"
VENDOR_DIR = vendor_dir_of(WEB_SOURCE_DIR)
VENDOR_MANIFEST = "manifest.json"
MAX_VENDOR_FILE_BYTES = 8 * 1024 * 1024
MAX_VENDOR_MANIFEST_BYTES = 64 * 1024
_VENDOR_PATH = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*(?:/[A-Za-z0-9][A-Za-z0-9._-]*)*")
_SHA256_HEX = re.compile(r"[0-9a-f]{64}")

# (method, route, credential): the contract's route table. "/web/<file>" is any bundle file name.
ROUTES: tuple[tuple[str, str, str], ...] = (
    ("GET", "/open", "open code"),
    ("GET", "/", "read cookie"),
    ("GET", "/web/<file>", "read cookie"),
    ("GET", "/events", "read cookie and view key"),
    ("GET", "/snapshot", "read cookie and view key"),
    ("GET", INBOX_PATH, "read cookie and view key"),
    ("GET", "/frame.svg", "read cookie and view key"),
    ("GET", "/frame.txt", "read cookie and view key"),
    ("POST", "/v1/logs", "ingest token"),
    ("POST", "/v1/metrics", "ingest token"),
    ("POST", HOOK_PATH, "ingest token"),
    ("POST", INBOX_HOOK_PATH, "ingest token"),
    ("POST", OPEN_CODE_PATH, "owner token"),
    ("POST", USAGE_PATH, "read cookie and view key"),
)
# Served on the private socket only. On the port the right credential gets 410: a sender of an earlier version.
PRIVATE_ROUTES = (HOOK_PATH, INBOX_HOOK_PATH, OPEN_CODE_PATH)
_BODY_LIMITS = {"/v1/logs": OTLP_BODY_LIMIT, "/v1/metrics": OTLP_BODY_LIMIT, HOOK_PATH: HOOK_BODY_LIMIT,
                INBOX_HOOK_PATH: INBOX_BODY_LIMIT}
_KIND = {"open code": "open", "read cookie": "read", "ingest token": "ingest", "owner token": "owner",
         "read cookie and view key": "read"}
_ROUTE_KIND = {route: _KIND[credential] for _, route, credential in ROUTES if "<" not in route}
_ROUTE_KIND[USAGE_PATH] = "usage"
_INGEST_USAGE = {HOOK_PATH: "ingest-hook", "/v1/logs": "ingest-otlp", "/v1/metrics": "ingest-otlp"}
_CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
    ".json": "application/json", ".svg": "image/svg+xml", ".txt": "text/plain; charset=utf-8",
}


UI_LANGUAGES = ("es", "en")
_LOCALE_VARIABLES = ("LC_ALL", "LC_MESSAGES", "LANG")
_LOCALE_TAG = re.compile(r"^([A-Za-z]{2,3})(?:[_.@-].*)?$")


def language_hint_from_environ(environ: Mapping[str, str]) -> str | None:
    """The viewer language (`es` or `en`) the process locale asks for, or None.

    Reads `LC_ALL`, then `LC_MESSAGES`, then `LANG` (the first one that is set and not empty wins, as for any
    program), like the terminal that started `view serve` sees them. Only a bare tag from the supported set leaves
    this function: never the full locale string, the environment or a path. `C` and `POSIX` ask for nothing.
    """
    for name in _LOCALE_VARIABLES:
        value = environ.get(name, "")
        if not value:
            continue
        match = _LOCALE_TAG.match(value.strip())
        language = match.group(1).lower() if match else ""
        return language if language in UI_LANGUAGES else None
    return None


class ServeError(RuntimeError):
    """The server could not be created; `reason` is a stable name."""

    def __init__(self, reason: str, detail: str) -> None:
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


class BodyError(ValueError):
    """A request body is not acceptable JSON; the server answers 400."""


def _no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise BodyError(f"duplicate member {key!r}")
        result[key] = value
    return result


def _reject_constant(token: str) -> Any:
    raise BodyError(f"non-finite number {token}")


def _finite_float(token: str) -> float:
    value = float(token)
    if not math.isfinite(value):
        raise BodyError(f"non-finite number {token}")
    return value


def _check_depth(data: bytes) -> None:
    """Refuse nesting beyond MAX_JSON_DEPTH by scanning, so no parser recursion is reachable."""
    depth = 0
    in_string = escaped = False
    for byte in data:
        if in_string:
            if escaped:
                escaped = False
            elif byte == 0x5C:
                escaped = True
            elif byte == 0x22:
                in_string = False
        elif byte == 0x22:
            in_string = True
        elif byte in (0x5B, 0x7B):
            depth += 1
            if depth > MAX_JSON_DEPTH:
                raise BodyError(f"nesting is deeper than {MAX_JSON_DEPTH}")
        elif byte in (0x5D, 0x7D):
            depth -= 1


def parse_json_body(data: bytes) -> Any:
    """Parse one JSON value, refusing duplicate members, non-finite numbers and excessive depth."""
    _check_depth(data)
    try:
        return json.loads(data.decode("utf-8"), object_pairs_hook=_no_duplicates,
                          parse_constant=_reject_constant, parse_float=_finite_float)
    except BodyError:
        raise
    except ValueError as exc:
        raise BodyError("body is not valid JSON") from exc


_TOKEN_SHAPE = re.compile(r"[A-Za-z0-9_-]{43}")  # secrets.token_urlsafe(32): 256 bits, url-safe base64


def _reusable_token(directory: int) -> str | None:
    """The token in `view-ingest-token` when it is safe to keep, else None.

    Safe means: a regular file reached without following a symlink, owned by this uid, mode exactly
    0600, and holding one well-formed token (the shape `secrets.token_urlsafe(32)` produces).
    """
    try:
        descriptor = os.open(INGEST_TOKEN_NAME, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    except OSError:
        return None
    try:
        info = os.fstat(descriptor)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or stat.S_IMODE(info.st_mode) != 0o600 or info.st_nlink != 1 or info.st_size != 43):
            return None
        data = os.read(descriptor, 64)
    except OSError:
        return None
    finally:
        os.close(descriptor)
    try:
        text = data.decode("ascii")
    except UnicodeDecodeError:
        return None
    return text if _TOKEN_SHAPE.fullmatch(text) else None


_OPEN_TO_OTHERS = {
    "list": "an access list lets other users into the runtime directory; take it away with `chmod -N`, look at the directories "
            "above it too, because a new one gets their list, and start the viewer with --rotate-token",
    "volume": "the runtime directory is on a volume that ignores ownership, so other users can use it",
}


def _open_runtime_dir(runtime_dir: Path, *, create: bool = False) -> int:
    """A descriptor of the runtime directory: absolute, not a link, of this user, and nobody else has any access to it."""
    if not runtime_dir.is_absolute():
        raise ServeError("runtime-dir", "the runtime directory is an absolute path")
    try:
        if create:
            try:
                os.mkdir(runtime_dir, 0o700)
            except FileExistsError:
                pass
        directory = os.open(runtime_dir, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            how = private_place.private(runtime_dir, os.fstat(directory))
            if how is not None:
                raise ServeError("runtime-dir", _OPEN_TO_OTHERS.get(how, "the runtime directory is owned by the user and private (0700)"))
        except BaseException:
            os.close(directory)
            raise
    except OSError as exc:
        raise ServeError("runtime-dir", f"cannot open the runtime directory: {exc.strerror}") from exc
    return directory


@contextmanager
def _one_start_at_a_time(runtime_dir: Path) -> Iterator[int]:
    """The runtime directory, locked: no other viewer looks for ended viewers or writes its files meanwhile."""
    directory = _open_runtime_dir(runtime_dir, create=True)
    try:
        deadline = time.monotonic() + START_WAIT_SECONDS
        while True:
            try:
                fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise ServeError("runtime-dir", "another viewer is starting and does not finish") from None
                time.sleep(0.02)
            except OSError as exc:
                raise ServeError("runtime-dir", "cannot lock the runtime directory, which must be on a local disk: "
                                                f"{exc.strerror}") from exc
        try:
            yield directory
        except OSError as exc:
            raise ServeError("owner-token", f"cannot check the owner files: {exc.strerror}") from exc
    finally:
        os.close(directory)  # this also releases the lock


_working_directory = threading.Lock()


@contextmanager
def _working_in(directory: int) -> Iterator[None]:
    """Make `directory` the working directory for a moment: a socket has no call that takes a descriptor of its directory.

    So it is the directory that was checked, whatever its path leads to by now, and the limit of about 100 bytes for the path
    of a socket is about the name alone. It is for the whole process, so for one with one thread: a hook, `view open` or a
    viewer that is starting. The lock keeps two threads in here from leaving the process in the wrong directory; it does
    nothing for a thread that uses a relative path meanwhile.
    """
    with _working_directory:
        try:
            before = os.open(".", os.O_RDONLY | os.O_DIRECTORY)
        except OSError:  # it was removed, or cannot be read: there is no way back
            before = None
        try:
            os.fchdir(directory)
            yield
        finally:
            if before is not None:
                os.fchdir(before)
                os.close(before)


def _ingest_token_file(runtime_dir: Path, *, rotate: bool = False) -> tuple[Path, str, bool]:
    """`(path, token, reused)` for `<runtime_dir>/view-ingest-token`.

    The token is stable across restarts (SPEC-061 amendment 2026-11-04): an existing safe token file is
    reused, so a host that read the token once at shell start keeps working after a viewer restart.
    Otherwise, or with `rotate`, a new token replaces the file, created exclusively with mode 0600.
    """
    directory = _open_runtime_dir(runtime_dir, create=True)
    token = secrets.token_urlsafe(32)
    temporary = f".{INGEST_TOKEN_NAME}.{os.getpid()}.{secrets.token_hex(4)}"
    try:
        existing = None if rotate else _reusable_token(directory)
        if existing is not None:
            return runtime_dir / INGEST_TOKEN_NAME, existing, True
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600,
                             dir_fd=directory)
        try:
            os.fchmod(descriptor, 0o600)
            os.write(descriptor, token.encode("ascii"))
        finally:
            os.close(descriptor)
        os.replace(temporary, INGEST_TOKEN_NAME, src_dir_fd=directory, dst_dir_fd=directory)
    except OSError as exc:
        try:
            os.unlink(temporary, dir_fd=directory)
        except OSError:
            pass
        raise ServeError("token-file", f"cannot write the ingest token: {exc.strerror}") from exc
    finally:
        os.close(directory)
    return runtime_dir / INGEST_TOKEN_NAME, token, False


# -- the owner file (T067, T090) and the private socket ----------------------------------------------
#
# A running viewer holds an exclusive `flock` on its owner file, from before the token is in it until just before it
# gives up its port. The kernel releases the lock however the process ends, so a file with a free lock is stale. The
# descriptor is not inheritable (PEP 446), so no program that the viewer starts keeps the lock.
#
# Readers ask with a shared lock, so that two readers never take each other for a viewer. They look at the content first,
# so they never touch the lock of a file that its viewer has created and not yet locked.
#
# A viewer of an older version locks nothing and writes no OWNER_FILE_MARK. Its file proves neither that it runs nor that
# it has ended: nobody uses it, and nobody removes it except the viewer that has bound its port.
#
# The private socket has the port in its name too. The viewer listens on it before the owner file sends anybody there, and
# removes it before that file, so the file of a killed viewer is also the proof that its socket is left over.

_OWNER_NAME = re.compile(re.escape(OWNER_TOKEN_PREFIX) + r"([1-9][0-9]{0,4})")
_OWNER_FILE = re.compile(f"({_TOKEN_SHAPE.pattern}){OWNER_FILE_MARK}({SHOWS_TEXT_MARK})?")


class OwnerFile:
    """A safe owner file with the mark, kept open so that every question is about the same file."""

    def __init__(self, descriptor: int, port: int, token: str, shows_text: bool) -> None:
        self._descriptor = descriptor
        self.port = port
        self.token = token
        self.shows_text = shows_text

    def locked(self) -> bool | None:
        """True while its viewer runs, False once it has ended, None when the system cannot say."""
        try:
            fcntl.flock(self._descriptor, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        except OSError:
            return None
        fcntl.flock(self._descriptor, fcntl.LOCK_UN)
        return False

    def status(self) -> os.stat_result:
        return os.fstat(self._descriptor)

    def close(self) -> None:
        os.close(self._descriptor)


def _open_owner_file(directory: int, name: str) -> OwnerFile | None:
    """The owner file `name` when it is safe to use: regular, not a link, this user's, mode 0600, with the mark."""
    match = _OWNER_NAME.fullmatch(name)
    if match is None or int(match[1]) > 65535:
        return None
    try:
        descriptor = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    except OSError:
        return None
    content = None
    try:
        info = os.fstat(descriptor)
        if (stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid()
                and stat.S_IMODE(info.st_mode) == 0o600 and info.st_nlink == 1):
            content = _OWNER_FILE.fullmatch(os.read(descriptor, 128).decode("ascii", "replace"))
    except OSError:
        pass
    if content is None:
        os.close(descriptor)
        return None
    return OwnerFile(descriptor, int(match[1]), content[1], content[2] is not None)


@contextmanager
def running_viewers(directory: int) -> Iterator[list[OwnerFile]]:
    """The owner files in the runtime directory whose viewer runs now, open until the block ends.

    To send something to a viewer, use `connect_private`.
    """
    running: list[OwnerFile] = []
    try:
        for name in sorted(os.listdir(directory)):
            owner = _open_owner_file(directory, name)
            if owner is None:
                continue
            if owner.locked() is True:
                running.append(owner)
            else:
                owner.close()
        yield running
    finally:
        for owner in running:
            owner.close()


# How the system says that the queue of a socket file is full. macOS says the same when nothing listens there.
_QUEUE_FULL = BlockingIOError if sys.platform == "linux" else ConnectionRefusedError


def connect_private(directory: int, viewer: OwnerFile, connection: socket.socket) -> bool:
    """Connect to the private socket of a running viewer; False when that viewer has ended meanwhile.

    The timeout of `connection` is the limit for all of it. While the queue of the viewer is full it asks again until then,
    which a connection to a port does by itself. No byte is sent, so there is still one connection and one request.

    The runtime directory keeps other users out. The second look at the lock is for the user's own viewers: the one that
    answers now is the one that wrote this owner file, with this token and this `shows_text`.
    """
    deadline = time.monotonic() + connection.gettimeout()
    while True:
        try:
            with _working_in(directory):
                connection.connect(f"{SOCKET_PREFIX}{viewer.port}")
        except _QUEUE_FULL:
            if viewer.locked() is not True:
                return False
            if time.monotonic() >= deadline:
                raise TimeoutError("its queue is full") from None
            time.sleep(0.005)
        else:
            return viewer.locked() is True


def _remove_socket(directory: int, port: int) -> None:
    """Remove the socket that an ended viewer left; anything else with that name stays."""
    name = f"{SOCKET_PREFIX}{port}"
    with contextlib.suppress(OSError):
        if stat.S_ISSOCK(os.stat(name, dir_fd=directory, follow_symlinks=False).st_mode):
            os.unlink(name, dir_fd=directory)


def _ended_viewers(directory: int, port: int) -> list[tuple[str, tuple[int, int]]]:
    """`(name, identity)` of the owner files whose viewer has certainly ended without removing them.

    The proof is a free lock on a file with the mark or, for the file of `port`, that this process has bound that port.
    Any other file stays: it can be the one of a running viewer of an older version.
    """
    ended = []
    for name in sorted(os.listdir(directory)):
        owner = _open_owner_file(directory, name)
        try:
            locked = None if owner is None else owner.locked()
            if name == f"{OWNER_TOKEN_PREFIX}{port}":
                info = os.stat(name, dir_fd=directory, follow_symlinks=False)
                if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid():
                    raise ServeError("owner-token", "the owner token path is not a regular file of this user")
                if locked is True:
                    raise ServeError("owner-token", "another running viewer holds the owner file of this port")
            elif owner is None or locked is not False or not (info := owner.status()).st_nlink:
                continue  # a viewer that stops cleanly removes its file first and then releases the lock
            ended.append((name, (info.st_dev, info.st_ino)))
        finally:
            if owner is not None:
                owner.close()
    return ended


def _owner_token_file(runtime_dir: Path, port: int, held: Callable[[Path, tuple[int, int], int], None] | None = None,
                      shows_text: bool = False) -> tuple[Path, str, tuple[int, int], int]:
    """Write a fresh owner token to `<runtime_dir>/view-owner-<port>`: `(path, token, identity, lock)`.

    The owner token lets `agent-braid view open` ask this running viewer for a new open code (T067). It is new at
    every start, is never printed or put in a URL, and the file is removed when the viewer stops. The file is created
    exclusively with mode 0600 and locked before the token is in it; `lock` is the descriptor that holds the lock.
    `held` gets the path, the identity and the lock before the token is in the file; from then on its caller removes the
    file, so that a stop signal at any moment leaves no viewer without its port.
    """
    name = f"{OWNER_TOKEN_PREFIX}{port}"
    token = secrets.token_urlsafe(32)
    directory = _open_runtime_dir(runtime_dir)
    try:
        descriptor = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=directory)
        descriptor_is_ours = True
        try:
            os.fchmod(descriptor, 0o600)
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            _need_exclusion(directory, name)
            written = os.fstat(descriptor)
            identity = (written.st_dev, written.st_ino)
            if held is not None:
                held(runtime_dir / name, identity, descriptor)
                descriptor_is_ours = False
            os.write(descriptor, (token + OWNER_FILE_MARK + SHOWS_TEXT_MARK * shows_text).encode("ascii"))
        except BaseException:
            if descriptor_is_ours:
                os.unlink(name, dir_fd=directory)
                os.close(descriptor)
            raise
    except OSError as exc:
        raise ServeError("owner-token", f"cannot write the owner token: {exc.strerror}") from exc
    finally:
        os.close(directory)
    return runtime_dir / name, token, identity, descriptor


def _need_exclusion(directory: int, name: str) -> None:
    """Refuse a file system whose locks exclude nobody: there every running viewer looks like one that has ended."""
    other = os.open(name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=directory)
    try:
        fcntl.flock(other, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except BlockingIOError:
        return
    finally:
        os.close(other)
    raise ServeError("runtime-dir", "locks have no effect in the runtime directory, which must be on a local disk")


def _remove_same_file(directory: int, name: str, identity: tuple[int, int]) -> None:
    """Remove `name`, an owner file or a private socket, only while it is still the one with this device and inode."""
    try:
        info = os.stat(name, dir_fd=directory, follow_symlinks=False)
        if (info.st_dev, info.st_ino) == identity:
            os.unlink(name, dir_fd=directory)
    except OSError:
        pass


def _remove_own_file(path: Path, identity: tuple[int, int]) -> None:
    """Remove the owner file or the socket that this viewer made, and only that one, via the directory."""
    try:
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError:
        return
    try:
        _remove_same_file(directory, path.name, identity)
    finally:
        os.close(directory)


def request_open_code(directory: int, viewer: OwnerFile, timeout: float = 5.0) -> tuple[str, int]:
    """`agent-braid view open`: ask a running viewer for a new open code; `(url, ttl seconds)`."""
    import http.client

    port = viewer.port
    connection = http.client.HTTPConnection("127.0.0.1", port)  # only a name: it gets the private socket and opens none
    connection.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        connection.sock.settimeout(timeout)
        if not connect_private(directory, viewer, connection.sock):
            raise ServeError("open-code", "ended meanwhile")
        connection.request("POST", OPEN_CODE_PATH, body=b"",
                           headers={"Authorization": f"Bearer {viewer.token}", "Host": f"127.0.0.1:{port}", "Content-Length": "0"})
        response = connection.getresponse()
        body = response.read(4096)
    except (FileNotFoundError, ConnectionRefusedError) as exc:
        raise ServeError("open-code", "has no private socket: it has just ended, or it is of an earlier version and must be "
                                      "started again") from exc
    except OSError as exc:
        raise ServeError("open-code", f"did not answer ({exc.strerror or exc})") from exc
    finally:
        connection.close()
    if response.status != 200:
        raise ServeError("open-code", f"refused the request ({response.status})")
    try:
        document = json.loads(body)
        url, ttl = document["url"], int(document["ttlSeconds"])
    except (ValueError, KeyError, TypeError) as exc:
        raise ServeError("open-code", "sent an unexpected answer") from exc
    if not isinstance(url, str) or not url.startswith(f"http://127.0.0.1:{port}/open?code="):
        raise ServeError("open-code", "sent an unexpected answer")
    return url, ttl


def _valid_bundle(bundle: Mapping[str, bytes] | None) -> dict[str, bytes]:
    files = dict(bundle or {})
    for name, content in files.items():
        if (not name or "/" in name or "\\" in name or name.startswith(".")
                or not isinstance(content, bytes)):
            raise ServeError("bundle", f"{name!r} is not a plain file name with bytes content")
    return files


def replay_events(data: bytes) -> list[dict[str, Any]]:
    """Parse a recorded loom JSONL stream (all or nothing) with every event marked `unverified`."""
    events = parse_stream(data)
    for event in events:
        event["source"]["verification"] = "unverified"  # the viewer never re-hashed a replayed event
        if event["kind"] == "strand.update":
            # Contract v0.2, OD-V4: tool duration lives in memory only and is absent from replays.
            event["data"].pop("toolDurationMs", None)
    return events


def load_replay(store: LoomStore, data: bytes) -> int:
    """Append a recorded stream to `store` as `unverified` events; return how many were stored."""
    return sum(store.append(event) is not None for event in replay_events(data))


def read_replay_file(path: str | os.PathLike[str]) -> bytes:
    """Read a recorded stream: a regular file, not a symbolic link, within the stream size bound."""
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0))
    except OSError as exc:
        raise ServeError("replay-file", f"cannot open the replay file: {exc.strerror}") from exc
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_REPLAY_BYTES:
            raise ServeError("replay-file", "the replay file must be a regular file within the stream size bound")
        with os.fdopen(descriptor, "rb", closefd=False) as stream:
            data = stream.read(MAX_REPLAY_BYTES + 1)
    except OSError as exc:
        raise ServeError("replay-file", f"cannot read the replay file: {exc.strerror}") from exc
    finally:
        os.close(descriptor)
    if len(data) > MAX_REPLAY_BYTES:
        raise ServeError("replay-file", "the replay file grew beyond the stream size bound")
    return data


def _open_nofollow(name: str, directory: int, *, directory_flag: int = 0) -> int:
    return os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | directory_flag, dir_fd=directory)


def _read_beneath(root: Path, relative: str, limit: int) -> bytes | None:
    """Read `relative` under `root` without following a symbolic link at any component; None on any problem."""
    parts = relative.split("/")
    try:
        current = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError:
        return None
    try:
        for part in parts[:-1]:
            following = _open_nofollow(part, current, directory_flag=os.O_DIRECTORY)
            os.close(current)
            current = following
        descriptor = _open_nofollow(parts[-1], current)
        try:
            if not stat.S_ISREG(os.fstat(descriptor).st_mode):
                return None
            with os.fdopen(descriptor, "rb", closefd=False) as stream:
                data = stream.read(limit + 1)
        finally:
            os.close(descriptor)
    except OSError:
        return None
    finally:
        os.close(current)
    return data if len(data) <= limit else None


def load_vendor_manifest(vendor_dir: str | os.PathLike[str] | None) -> dict[str, str]:
    """The `{relative path: sha256}` entries of `<vendor_dir>/manifest.json` that are safe to serve.

    A missing, unreadable, oversized or malformed manifest lists nothing. Entries whose path is not a plain
    relative path of simple components (no empty, dot or hidden component, no backslash) or whose digest is
    not 64 lowercase hex digits are dropped.
    """
    if vendor_dir is None:
        return {}
    data = _read_beneath(Path(vendor_dir), VENDOR_MANIFEST, MAX_VENDOR_MANIFEST_BYTES)
    if data is None:
        return {}
    try:
        document = parse_json_body(data)
    except BodyError:
        return {}
    files = document.get("files") if isinstance(document, dict) else None
    if not isinstance(files, dict):
        return {}
    return {path: digest for path, digest in files.items()
            if _VENDOR_PATH.fullmatch(path) and isinstance(digest, str) and _SHA256_HEX.fullmatch(digest)}


@contextmanager
def signals_held() -> Iterator[None]:
    """Start a thread in this block: a stop signal waits for its end, because one inside `Thread.start` breaks a lock there.

    The thread keeps the signals blocked, so they go on to the main thread.
    """
    before = signal.pthread_sigmask(signal.SIG_BLOCK, (signal.SIGINT, signal.SIGTERM, signal.SIGHUP))
    try:
        yield
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, before)


class _LimitedServer(socketserver.ThreadingMixIn):
    """At most `max_connections` at once; one more gets 503. The port and the private socket count their own."""

    daemon_threads = True
    request_queue_size = MAX_CONNECTIONS  # a page asks for its modules at once; the default of 5 makes the system reset some
    max_connections: int
    response_headers: Callable[[], list[tuple[str, str]]]

    def _limit(self, max_connections: int) -> None:
        self.max_connections = max_connections
        self._lock = threading.Lock()
        self._connections = 0

    def process_request(self, request: Any, client_address: Any) -> None:
        with self._lock:
            full = self._connections >= self.max_connections
            if not full:
                self._connections += 1
        if full:
            self._refuse_connection(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            with self._lock:
                self._connections -= 1  # the worker thread never started
            raise

    def process_request_thread(self, request: Any, client_address: Any) -> None:
        try:
            super().process_request_thread(request, client_address)
        finally:
            with self._lock:
                self._connections -= 1

    def _refuse_connection(self, request: socket.socket) -> None:
        lines = ["HTTP/1.0 503 Service Unavailable", "Content-Length: 0"]
        lines += [f"{name}: {value}" for name, value in self.response_headers()]
        try:
            request.settimeout(0.05)
            request.sendall(("\r\n".join(lines) + "\r\n\r\n").encode("ascii"))
            request.shutdown(socket.SHUT_WR)
            request.recv(4096)  # drain so closing does not reset the connection under the answer
        except OSError:
            pass
        self.shutdown_request(request)

    def handle_error(self, request: Any, client_address: Any) -> None:
        pass  # no traceback or log output: the viewer writes nothing to the console per request


class _PrivateServer(_LimitedServer, socketserver.UnixStreamServer):
    """The private socket of a viewer, `view-ingest-<port>` in its runtime directory, for `PRIVATE_ROUTES`.

    Made by a viewer that has the port and its turn to start, so a socket with this name is of a viewer that has ended.
    """

    request_queue_size = PRIVATE_QUEUE
    path: Path | None = None

    def __init__(self, viewer: ViewServer, runtime_dir: Path, directory: int) -> None:
        self.viewer = viewer
        self.response_headers = viewer.response_headers
        self._limit(viewer.max_connections)
        name = f"{SOCKET_PREFIX}{viewer.port}"
        _remove_socket(directory, viewer.port)
        super().__init__(name, _PrivateHandler, bind_and_activate=False)
        try:
            with _working_in(directory):
                if os.path.lexists(name):  # `bind` refuses a file, but macOS follows a link that leads nowhere
                    raise FileExistsError(errno.EEXIST, "something else has its name")
                self.server_bind()
                info = os.stat(name, follow_symlinks=False)
                self._identity = (info.st_dev, info.st_ino)
                self.path = runtime_dir / name  # from here on `server_close` removes it
                os.chmod(name, 0o600)
            self.server_activate()
        except BaseException as exc:
            self.server_close()
            if isinstance(exc, OSError):
                raise ServeError("runtime-dir", f"cannot make the private socket {name}: {exc.strerror}") from exc
            raise

    def finish_request(self, request: Any, client_address: Any) -> None:
        _PrivateHandler(request, client_address, self.viewer)

    def server_close(self) -> None:
        if self.path is not None:
            _remove_own_file(self.path, self._identity)
            self.path = None
        super().server_close()


class ViewServer(_LimitedServer, ThreadingHTTPServer):
    """HTTP server for the activity viewer, on loopback and on its private socket. Call `serve_forever` to run it."""

    allow_reuse_port = False  # while this viewer has its port, no other process can share it

    def __init__(self, store: LoomStore, runtime_dir: str | os.PathLike[str], *,
                 host: str = "127.0.0.1", port: int = 0,
                 bundle: Mapping[str, bytes] | None = None,
                 vendor_dir: str | os.PathLike[str] | None = VENDOR_DIR,
                 read_handlers: Mapping[str, Callable[[], tuple[bytes, str]]] | None = None,
                 ingest_handlers: Mapping[str, Callable[[Any], None]] | None = None,
                 names_inventory: Callable[[], Iterable[str]] | None = None,
                 import_map_sha256: str | None = None,
                 language_hint: str | None = None,
                 rotate_token: bool = False,
                 inbox_text: bool = False,
                 live_clock: Callable[[], int] | None = None,
                 earlier_hook: Callable[[], None] | None = None,
                 usage: Callable[[str, str], None] | None = None,
                 usage_events: Iterable[str] = (),
                 max_connections: int = MAX_CONNECTIONS, socket_timeout: float = SOCKET_TIMEOUT,
                 heartbeat: float = HEARTBEAT_SECONDS) -> None:
        if host not in LOOPBACK_HOSTS:
            raise ServeError("bind-refused", "the viewer binds 127.0.0.1 or ::1 only")
        if type(port) is not int or not 0 <= port <= 65535:
            raise ServeError("bind-refused", "port is between 0 and 65535")
        if max_connections < 1 or socket_timeout <= 0 or heartbeat <= 0:
            raise ValueError("limits are positive")
        self.store = store
        self.bundle = _valid_bundle(bundle)
        self.vendor_dir = None if vendor_dir is None else Path(vendor_dir)
        self.vendor_files = load_vendor_manifest(self.vendor_dir)
        self.read_handlers = dict(read_handlers or {})
        self._usage = usage
        self.usage_events = frozenset(usage_events)
        self.ingest_handlers = dict(ingest_handlers or {})
        self.names_inventory = names_inventory
        # T060: the live server clock in ms on the events' monotonic basis; None serves a replay (`axis.live` false).
        self.live_clock = live_clock
        self.earlier_hook = earlier_hook or (lambda: None)  # told of each hook that still posts to the port
        self.language_hint = language_hint if language_hint in UI_LANGUAGES else None
        self._limit(max_connections)
        self.socket_timeout = socket_timeout
        self.heartbeat = heartbeat
        self._csp = self._policy(import_map_sha256)
        self._closing = threading.Event()
        self._open_code: str | None = secrets.token_urlsafe(32)
        # T067: codes issued on demand by the owner, each with its expiry on the monotonic clock
        self._issued_codes: dict[str, float] = {}
        self._read_sessions: list[tuple[str, str, str]] = []  # (read cookie, view key, answer key) of each opened link
        self.owner_path: Path | None = None
        self.private: _PrivateServer | None = None
        self.address_family = socket.AF_INET6 if host == "::1" else socket.AF_INET
        super().__init__((host, port), _Handler)
        self.port = self.server_address[1]
        # Cookies are not isolated by port: two viewers on loopback would overwrite each other's session.
        self.cookie_name = f"{COOKIE_PREFIX}_{self.port}"
        self._hosts = frozenset({f"127.0.0.1:{self.port}", f"[::1]:{self.port}", f"localhost:{self.port}"})
        self.url_host = f"[::1]:{self.port}" if host == "::1" else f"127.0.0.1:{self.port}"
        try:
            with _one_start_at_a_time(Path(runtime_dir)) as directory:
                ended = _ended_viewers(directory, self.port)
                self.after_unclean_end = bool(ended)
                # Another process may have received the ingest token on the port of a viewer that ended without cleaning
                # up. The new token comes before the removal: a start that stops half way leaves the reason in place.
                self.token_path, self._ingest_token, self.token_reused = _ingest_token_file(
                    Path(runtime_dir), rotate=rotate_token or self.after_unclean_end)
                for name, identity in ended:
                    _remove_socket(directory, int(name.removeprefix(OWNER_TOKEN_PREFIX)))
                    _remove_same_file(directory, name, identity)
                # The two names say "127.0.0.1 on this port is a viewer", which is false for one on ::1.
                if self.address_family == socket.AF_INET:
                    self.private = _PrivateServer(self, Path(runtime_dir), directory)
                    self._owner_token = _owner_token_file(Path(runtime_dir), self.port, self._hold_owner_file, inbox_text)[1]
        except BaseException:  # a stop signal included
            self.server_close()
            raise

    def _hold_owner_file(self, path: Path, identity: tuple[int, int], lock: int) -> None:
        self._owner_identity, self._owner_lock = identity, lock
        self.owner_path = path  # last: `server_close` looks at it

    @staticmethod
    def _policy(import_map_sha256: str | None) -> str:
        script = "'self'"
        if import_map_sha256 is not None:
            try:
                valid = len(base64.b64decode(import_map_sha256, validate=True)) == 32
            except ValueError:
                valid = False
            if not valid:
                raise ServeError("csp", "import_map_sha256 is the base64 of a SHA-256 digest")
            script += f" 'sha256-{import_map_sha256}'"
        return (f"default-src 'self'; script-src {script}; style-src 'self'; img-src 'self' data:; "
                "connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'self'; "
                "require-trusted-types-for 'script'")

    @property
    def open_url(self) -> str:
        """The URL printed once at start. It embeds the single-use open code; do not log it elsewhere."""
        return f"http://{self.url_host}/open?code={self._open_code}"

    @property
    def ingest_token(self) -> str:
        """The bearer token held in `token_path` (reused across restarts unless rotated); never log it."""
        return self._ingest_token

    def response_headers(self) -> list[tuple[str, str]]:
        return [("Content-Security-Policy", self._csp), ("X-Content-Type-Options", "nosniff"),
                ("Referrer-Policy", "no-referrer"), ("Cache-Control", "no-store"),
                ("Connection", "close")]

    def read_vendor(self, relative: str) -> bytes | None:
        """The bytes of a manifest-listed vendored file, or None unless they hash to the listed SHA-256."""
        digest = self.vendor_files.get(relative)
        if digest is None or self.vendor_dir is None:
            return None
        data = _read_beneath(self.vendor_dir, relative, MAX_VENDOR_FILE_BYTES)
        if data is None or not hmac.compare_digest(hashlib.sha256(data).hexdigest(), digest):
            return None
        return data

    def snapshot(self) -> tuple[bytes, str]:
        """`/snapshot`: the model of the retained events and the dropped-attribute names inventory."""
        names = sorted({name for name in (self.names_inventory() if self.names_inventory else ())
                        if isinstance(name, str) and 0 < len(name) <= MAX_INVENTORY_NAME_LENGTH
                        and name.isprintable()})[:MAX_INVENTORY_NAMES]
        events, roots = replay_with_roots(self.store)  # the watcher's root labels, read together with the events
        document: dict[str, Any] = {"droppedAttributeNames": names, "model": build_model(
            events, roots=roots, now_ms=None if self.live_clock is None else self.live_clock())}
        if self.language_hint is not None:
            document["uiLanguageHint"] = self.language_hint
        body = json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        return body.encode("utf-8"), "application/json"

    # -- credentials -----------------------------------------------------------------------

    @staticmethod
    def _same(left: str | None, right: str | None) -> bool:
        return left is not None and right is not None and hmac.compare_digest(
            left.encode("utf-8"), right.encode("utf-8"))

    def _issued_code(self, code: str) -> str | None:
        """The issued code equal to `code` that has not expired (callers hold the lock); expired ones are dropped."""
        now = time.monotonic()
        for issued, expiry in list(self._issued_codes.items()):
            if expiry <= now:
                del self._issued_codes[issued]
        return next((issued for issued in self._issued_codes if self._same(code, issued)), None)

    def open_code_valid(self, code: str) -> bool:
        with self._lock:
            return self._same(code, self._open_code) or self._issued_code(code) is not None

    def exchange_open_code(self, code: str) -> tuple[str, str, str] | None:
        """Spend an open code (the start one or one issued on demand); return new `(read cookie, view key, answer key)`, else None.

        Each browser that opens the viewer gets its own three, so a second browser never signs out the
        first. At most MAX_READ_SESSIONS of them are valid at once; the oldest is dropped beyond that.
        """
        with self._lock:
            if self._same(code, self._open_code):
                self._open_code = None
            else:
                issued = self._issued_code(code)
                if issued is None:
                    return None
                del self._issued_codes[issued]
            session = (secrets.token_urlsafe(32), secrets.token_urlsafe(32), secrets.token_urlsafe(32))
            self._read_sessions.append(session)
            del self._read_sessions[:-MAX_READ_SESSIONS]
            return session

    def count(self, operation: str, outcome: str = "ok") -> None:
        """Hand one usage count to the opt-in telemetry callback; never fails the request."""
        if self._usage is None:
            return
        try:
            self._usage(operation, outcome)
        except Exception:
            pass

    def issue_open_code(self) -> str:
        """T067: a new single-use open code, valid OPEN_CODE_TTL_SECONDS; return the URL that carries it."""
        with self._lock:
            self._issued_code("")  # drop expired codes
            while len(self._issued_codes) >= MAX_PENDING_OPEN_CODES:
                del self._issued_codes[min(self._issued_codes, key=self._issued_codes.__getitem__)]
            code = secrets.token_urlsafe(32)
            self._issued_codes[code] = time.monotonic() + OPEN_CODE_TTL_SECONDS
        return f"http://{self.url_host}/open?code={code}"

    def owner_token_valid(self, value: str) -> bool:
        return self._same(value, getattr(self, "_owner_token", None))

    def read_cookie_valid(self, value: str) -> bool:
        with self._lock:
            return any(self._same(value, cookie) for cookie, _, _ in self._read_sessions)

    def answer_key(self, view_key: str | None) -> str | None:
        """The answer key that came with this view key, or None when the view key is not valid.

        Any live key, not only the one that came with the cookie: a second link opened in the same browser replaces
        the cookie of every tab, and a tab that was open keeps its own keys."""
        with self._lock:
            return next((answer for _, key, answer in self._read_sessions if self._same(view_key, key)), None)

    def page(self, key: str = "", answer: str = "") -> bytes | None:
        """`index.html`; only the answer of `/open` has the two keys in it."""
        content = self.bundle.get("index.html")
        if content is None:
            return None
        for element, value in ((KEY_ELEMENT, key), (ANSWER_ELEMENT, answer)):
            content = content.replace(element % b"", element % value.encode("ascii"), 1)
        return content

    def ingest_token_valid(self, value: str) -> bool:
        return self._same(value, self._ingest_token)

    # -- connections -----------------------------------------------------------------------

    def server_bind(self) -> None:
        socketserver.TCPServer.server_bind(self)  # skips HTTPServer's reverse-DNS lookup
        self.server_name, self.server_port = self.server_address[:2]

    def serve_forever(self, poll_interval: float = 0.5) -> None:
        if self.private is None:
            return super().serve_forever(poll_interval)
        thread = threading.Thread(target=self.private.serve_forever, args=(poll_interval,), daemon=True)
        try:
            with signals_held():
                thread.start()
            super().serve_forever(poll_interval)
        finally:
            if thread.is_alive():
                self.private.shutdown()

    def shutdown(self) -> None:
        self._closing.set()
        super().shutdown()

    def server_close(self) -> None:
        self._closing.set()
        if self.private is not None:
            self.private.server_close()  # before the owner file, which is what proves that a socket is left over
        if self.owner_path is not None:
            _remove_own_file(self.owner_path, self._owner_identity)  # only our own file, never a swapped one
            self.owner_path = None
            with contextlib.suppress(OSError):  # a stop signal at the end of `_hold_owner_file` finds it closed
                os.close(self._owner_lock)
        super().server_close()  # last: whoever sees the lock held relies on the port being ours


class _DeadlineReader:
    """The request input stream with one deadline for the whole request, not one timeout per read.

    Every socket read still times out at `timeout`, and no read may outlast the deadline `timeout` seconds
    after the connection was accepted. A client that sends one byte at a time therefore cannot hold a
    connection slot for longer than `timeout`. Running out of time raises TimeoutError, as a slow read does.
    """

    def __init__(self, stream: Any, connection: socket.socket, timeout: float) -> None:
        self._stream = stream
        self._connection = connection
        self._timeout = timeout
        self._deadline = time.monotonic() + timeout

    def _one_receive(self, action: Callable[[], bytes]) -> bytes:
        remaining = self._deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("the request deadline passed")
        self._connection.settimeout(min(self._timeout, remaining))
        try:
            return action()
        finally:
            self._connection.settimeout(self._timeout)  # writes (event stream) keep the per-operation timeout

    def readline(self, limit: int = -1) -> bytes:
        if limit is None or limit < 0:
            limit = _MAX_REQUEST_LINE
        line = bytearray()
        while len(line) < limit:
            buffered = self._one_receive(lambda: self._stream.peek(1))  # at most one receive
            if not buffered:
                break
            window = buffered[:limit - len(line)]
            end = window.find(b"\n")
            take = len(window) if end < 0 else end + 1
            line += self._stream.read(take)  # bytes already buffered: no further receive
            if end >= 0:
                break
        return bytes(line)

    def read(self, size: int = -1) -> bytes:
        parts: list[bytes] = []
        while size < 0 or size > 0:
            chunk = self._one_receive(lambda: self._stream.read1(65536 if size < 0 else size))
            if not chunk:
                break
            parts.append(chunk)
            size -= len(chunk) if size > 0 else 0
        return b"".join(parts)

    def close(self) -> None:
        self._stream.close()


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"  # one request per connection; no keep-alive holding a slot
    server: ViewServer
    private = False  # whether the request came by the private socket
    answer_key: str | None = None  # of the page that asks, once its view key was seen to be valid

    def setup(self) -> None:
        self.timeout = self.server.socket_timeout
        super().setup()
        self.rfile = _DeadlineReader(self.rfile, self.connection, self.timeout)

    def log_message(self, format: str, *args: Any) -> None:
        pass  # access logging is off

    def __getattr__(self, name: str) -> Any:
        if name.startswith("do_"):
            return lambda: self._dispatch(name[3:])
        raise AttributeError(name)

    def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
        self._send(code)  # malformed request lines and headers: contract headers, empty body

    def _send(self, status: int, body: bytes = b"", content_type: str | None = None,
              extra: tuple[tuple[str, str], ...] = ()) -> None:
        if getattr(self, "path", "").partition("?")[0] in (HOOK_PATH, INBOX_HOOK_PATH):
            body = b""  # every response on a hook route has an empty body
        if self.request_version == "HTTP/0.9":
            self.request_version = "HTTP/1.0"  # always answer with a status line and the contract headers
        self._start(status)
        for name, value in extra:
            self.send_header(name, value)
        if body and content_type:
            self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body and self.command != "HEAD":
            self.wfile.write(body)
        self.close_connection = True

    def _start(self, status: int) -> None:
        """The status line and the headers that every answer has."""
        self.send_response_only(status)
        for name, value in self.server.response_headers():
            self.send_header(name, value)
        if self.answer_key is not None:
            self.send_header(ANSWER_HEADER, self.answer_key)

    # -- request checks --------------------------------------------------------------------

    def _loopback_request(self) -> bool:
        server = self.server
        host, origin = self.headers.get("Host"), self.headers.get("Origin")
        return (host in server._hosts
                and (origin is None or origin == f"http://{host}")
                and self.headers.get("Sec-Fetch-Site") != "cross-site")

    def _read_authorized(self) -> bool:
        for header in self.headers.get_all("Cookie", []):
            for part in header.split(";"):
                name, _, value = part.strip().partition("=")
                if name == self.server.cookie_name and self.server.read_cookie_valid(value):
                    return True
        return False

    def _key_authorized(self) -> bool:
        self.answer_key = self.server.answer_key(self.headers.get(KEY_HEADER))
        return self.answer_key is not None

    def _ingest_authorized(self) -> bool:
        scheme, _, token = (self.headers.get("Authorization") or "").partition(" ")
        return scheme.lower() == "bearer" and self.server.ingest_token_valid(token.strip())

    def _owner_authorized(self) -> bool:
        scheme, _, token = (self.headers.get("Authorization") or "").partition(" ")
        return scheme.lower() == "bearer" and self.server.owner_token_valid(token.strip())

    # -- routing ---------------------------------------------------------------------------

    def _dispatch(self, method: str) -> None:
        path, _, query = self.path.partition("?")
        if not self._loopback_request():
            return self._send(403)
        kind = _ROUTE_KIND.get(path)
        if kind is None and (
                path.startswith("/web/") and path[5:] in self.server.bundle
                or path.startswith(VENDOR_PREFIX) and path[len(VENDOR_PREFIX):] in self.server.vendor_files):
            kind = "read"
        if kind is None or self.private and path not in PRIVATE_ROUTES:
            return self._send(404)
        if kind == "open":
            return self._open(method, query)
        if kind == "read":
            if not self._read_authorized():
                return self._send(404)
            if method != "GET":
                return self._send(405)
            return self._read(path)
        if kind == "usage":
            if not (self._read_authorized() and self._key_authorized()):
                return self._send(404)
            if method != "POST":
                return self._send(405)
            return self._usage_event()
        if kind == "owner":
            if not self._owner_authorized():
                return self._send(404)
            if method != "POST":
                return self._send(405)
            if not self.private:
                return self._send(410)
            if (self.headers.get("Content-Length") or "0") != "0":
                return self._send(413)  # the request carries no body
            body = json.dumps({"url": self.server.issue_open_code(), "ttlSeconds": int(OPEN_CODE_TTL_SECONDS)})
            return self._send(200, body.encode("ascii"), "application/json")
        if not self._ingest_authorized():
            return self._send(404)
        if method != "POST":
            return self._send(405)
        if path in PRIVATE_ROUTES and not self.private:
            self.server.earlier_hook()
            return self._send(410)  # and nothing of the body is read
        self._ingest(path)

    def _open(self, method: str, query: str) -> None:
        codes = parse_qs(query, keep_blank_values=True).get("code", [])
        if len(codes) != 1 or not self.server.open_code_valid(codes[0]):
            return self._send(404)
        if method != "GET":
            return self._send(405)
        session = self.server.exchange_open_code(codes[0])
        if session is None:
            return self._send(404)
        cookie = f"{self.server.cookie_name}={session[0]}; HttpOnly; SameSite=Strict; Path=/"
        # The page itself and no redirect: this one answer is the only place where the keys can go to the page and to nobody else.
        self.server.count("page-load")
        self._send(200, self.server.page(*session[1:]) or KEY_ELEMENT % session[1].encode("ascii"), _CONTENT_TYPES[".html"],
                   extra=(("Set-Cookie", cookie),))

    def _read(self, path: str) -> None:
        server = self.server
        keyed = self._key_authorized()  # also for a page file: the page asks for one with its key before it imports the 3D map
        if path.startswith(VENDOR_PREFIX):
            content = server.read_vendor(path[len(VENDOR_PREFIX):])
            if content is None:
                return self._send(404)
            return self._send(200, content, _CONTENT_TYPES.get(os.path.splitext(path)[1], "application/octet-stream"))
        if path == "/" or path.startswith("/web/"):
            name = "index.html" if path == "/" else path[5:]
            content = server.page() if path == "/" else server.bundle.get(name)
            if content is None:
                return self._send(404)
            if path == "/":
                server.count("page-load")
            suffix = os.path.splitext(name)[1]
            return self._send(200, content, _CONTENT_TYPES.get(suffix, "application/octet-stream"))
        if not keyed:
            return self._send(404)
        if path == "/events":
            return self._events()
        reader = server.read_handlers.get(path)
        if reader is None and path == "/snapshot":
            reader = server.snapshot
        if reader is None:
            return self._send(404)
        try:
            body, content_type = reader()
        except Exception:
            return self._send(500)
        self._send(200, body, content_type)

    def _resume_point(self) -> int:
        """The seq after which to deliver; 0 (everything retained) when absent or not a usable number."""
        raw = (self.headers.get("Last-Event-ID") or "").strip()
        if raw.isascii() and raw.isdigit() and len(raw) <= 16 and int(raw) <= MAX_SEQ:
            return int(raw)
        return 0

    def _events(self) -> None:
        store = self.server.store
        try:
            try:
                subscriber = store.subscribe(after_seq=self._resume_point())
            except StoreError as exc:
                if exc.reason != "resume-ahead":
                    raise
                subscriber = store.subscribe(after_seq=0)  # an id from before a restart: replay everything
        except StoreError:
            return self._send(503)
        try:
            self._start(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            self.wfile.write(b": connected\n\n")
            last_write = time.monotonic()
            while not self.server._closing.is_set():
                try:
                    item = subscriber.get(timeout=min(EVENT_POLL_SECONDS, self.server.heartbeat))
                except SubscriberDropped:
                    break  # too slow or closed: the client resumes with its last id
                now = time.monotonic()
                if item is not None:
                    self.wfile.write(b"id: %d\ndata: %s\n\n" % (item["seq"], canonical_bytes(item).rstrip(b"\n")))
                    last_write = now
                elif now - last_write >= self.server.heartbeat:
                    self.wfile.write(b": heartbeat\n\n")
                    last_write = now
        except OSError:
            pass  # cannot be written: the subscriber is dropped
        finally:
            subscriber.close()
            self.close_connection = True

    def _ingest(self, path: str) -> None:
        handler = self.server.ingest_handlers.get(path)
        if handler is None:
            return self._send(404)  # nothing registered for this route yet
        media = (self.headers.get("Content-Type") or "").partition(";")[0].strip().lower()
        encoding = (self.headers.get("Content-Encoding") or "identity").strip().lower()
        if media != "application/json" or encoding != "identity":
            return self._send(415)
        declared = self.headers.get("Content-Length")
        if declared is None:
            return self._send(411)
        if not declared.isascii() or not declared.isdigit():
            return self._send(400)
        length = int(declared) if len(declared) < 12 else _BODY_LIMITS[path] + 1
        if length > _BODY_LIMITS[path]:
            return self._send(413)
        try:
            data = self.rfile.read(length)
        except OSError:
            return self._send(400)  # timed out or reset before the declared body arrived
        if len(data) != length:
            return self._send(400)
        try:
            parsed = parse_json_body(data)
        except BodyError:
            return self._send(400)
        operation = _INGEST_USAGE.get(path)
        try:
            handler(parsed)
        except IngestRefusal as refusal:
            if operation:
                self.server.count(operation, "refused")
            return self._send(refusal.status)
        except Exception:
            if operation:
                self.server.count(operation, "error")
            return self._send(503 if path == INBOX_HOOK_PATH else 500)
        if operation:
            self.server.count(operation)
        if path == INBOX_HOOK_PATH:
            return self._send(204)
        self._send(200, b"{}", "application/json")

    def _usage_event(self) -> None:
        """One closed UI interaction name, `{"event": "ui-..."}`; nothing else is accepted or stored."""
        media = (self.headers.get("Content-Type") or "").partition(";")[0].strip().lower()
        if media != "application/json":
            return self._send(415)
        declared = self.headers.get("Content-Length") or ""
        if not declared.isascii() or not declared.isdigit() or len(declared) > 4:
            return self._send(411 if not declared else 400)
        length = int(declared)
        if length > USAGE_BODY_LIMIT:
            return self._send(413)
        try:
            data = self.rfile.read(length)
            parsed = parse_json_body(data) if len(data) == length else None
        except (OSError, BodyError):
            parsed = None
        if not isinstance(parsed, dict) or set(parsed) != {"event"} or parsed["event"] not in self.server.usage_events:
            return self._send(400)
        self.server.count(parsed["event"])
        self._send(204)


class _PrivateHandler(_Handler):
    private = True


__all__ = ["BodyError", "IngestRefusal", "OPEN_CODE_PATH", "OWNER_TOKEN_PREFIX", "OwnerFile", "PRIVATE_ROUTES", "ROUTES",
           "SOCKET_PREFIX", "ServeError", "USAGE_PATH", "ViewServer", "connect_private", "load_replay", "parse_json_body",
           "read_replay_file", "replay_events", "request_open_code", "running_viewers"]
