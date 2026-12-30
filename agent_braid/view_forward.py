# SPDX-License-Identifier: AGPL-3.0-only
"""The sender of the pending-attention inbox: one reduced envelope to the running viewer (SPEC-061 T090, REQ-042 to REQ-046).

`forward` is what `plugin hook-check` calls for H3 to H6 (SPEC-094 T010). It is the only client of the viewer inside a
hook (ADR 0051, point 2):

* It opens no network connection. It connects once to the private socket of the viewer, a file in the runtime directory of
  this user to which nobody else has any access, so no other user can listen or connect there. One request, no second try and
  no queue of its own; while the queue of the viewer is full it waits.
* It never waits past the deadline, however the other side behaves, never raises, prints nothing and writes nothing.
* The ingest token is read from its owner-only file and goes into the request and nowhere else.
* Only the closed envelope leaves, by the viewer's own rules, and a `text` only if the owner file says that the viewer shows it.

The viewer is the one whose owner file is held locked (`view_serve.running_viewers`), and a file without that lock is stale.
"""
from __future__ import annotations

import json
import os
import re
import socket
import time
from pathlib import Path
from typing import Any

from agent_braid.view_cli import default_runtime_dir
from agent_braid.view_inbox import Inbox
from agent_braid.view_ingest import IngestRefusal
from agent_braid.view_serve import (
    INBOX_BODY_LIMIT, INBOX_HOOK_PATH, OwnerFile, ServeError, _open_runtime_dir, _reusable_token, connect_private,
    running_viewers,
)

CODES = (
    "sent",             # the viewer answered 204
    "no-viewer",        # no viewer runs, or it ended meanwhile: the usual case, not a failure
    "several-viewers",  # more than one viewer runs
    "no-token",         # the ingest token file is missing or not safe
    "invalid",          # not the closed envelope, or over the size limit; nothing was sent
    "unreachable",      # a viewer runs and nothing listens on its socket (an earlier version); on macOS a socket file left behind gives timeout
    "refused",          # connected, and the answer was not 204, or the connection broke
    "timeout",          # the deadline passed
    "internal",
)
_ACCEPTED = re.compile(rb"HTTP/1\.[01] 204 ")
_ANSWER_BYTES = len(b"HTTP/1.0 204 ")


def forward(envelope: Any, deadline: float) -> str:
    """Send one envelope before `deadline` (a `time.monotonic()` value) and return one of `CODES`."""
    try:
        body = _body(envelope)
        if body is None:
            return "invalid"
        without_text = _body({name: value for name, value in envelope.items() if name != "text"})
        return _send(default_runtime_dir(), body, without_text, deadline)
    except Exception:  # its text could hold a path, an identifier or the token
        return "internal"


def _body(envelope: Any) -> bytes | None:
    """The envelope as the viewer would accept it, checked with the viewer's own rules; None when it would not."""
    try:
        Inbox(lambda _kind, value: value)._parse(envelope)
    except IngestRefusal:
        return None
    # UTF-8 and not escapes, so that the longest question fits; half of a surrogate pair, which UTF-8 cannot hold, becomes "?".
    body = json.dumps(envelope, ensure_ascii=False).encode("utf-8", "replace")
    return body if len(body) <= INBOX_BODY_LIMIT else None


def _send(runtime_dir: Path, body: bytes, without_text: bytes, deadline: float) -> str:
    """Find the one running viewer and its ingest token, and post to it what it may have."""
    try:
        directory = _open_runtime_dir(runtime_dir)
    except ServeError:
        return "no-viewer"
    try:
        with running_viewers(directory) as running:
            if len(running) != 1:
                return "several-viewers" if running else "no-viewer"
            token = _reusable_token(directory)
            if token is None:
                return "no-token"
            return _post(directory, running[0], token, body if running[0].shows_text else without_text, deadline)
    finally:
        os.close(directory)


def _post(directory: int, viewer: OwnerFile, token: str, body: bytes, deadline: float) -> str:
    request = (f"POST {INBOX_HOOK_PATH} HTTP/1.0\r\nHost: 127.0.0.1:{viewer.port}\r\nAuthorization: Bearer {token}\r\n"
               f"Content-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n").encode("ascii") + body
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        def bounded() -> socket.socket:
            """The connection, with what is left of the deadline as the limit of its next operation."""
            left = deadline - time.monotonic()
            if left <= 0:
                raise TimeoutError
            connection.settimeout(left)
            return connection

        failure = "unreachable"
        try:
            if not connect_private(directory, viewer, bounded()):
                return "no-viewer"
            failure = "refused"
            bounded().sendall(request)
            answer = b""
            while len(answer) < _ANSWER_BYTES and (part := bounded().recv(_ANSWER_BYTES - len(answer))):
                answer += part
        except TimeoutError:
            return "timeout"
        except OSError:
            return failure if viewer.locked() is True else "no-viewer"
    return "sent" if _ACCEPTED.fullmatch(answer) else "refused"


__all__ = ["CODES", "forward"]
