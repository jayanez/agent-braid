# SPDX-License-Identifier: AGPL-3.0-only
"""The sender of the pending-attention inbox: one reduced envelope to the running viewer (SPEC-061 T090, REQ-042 to REQ-046).

`forward` is what `plugin hook-check` calls for H3 to H6 (SPEC-094 T010). It is the only client of the viewer inside a
hook and, with `view_serve`, the only viewer module that uses the network (ADR 0051, point 2):

* One connection to 127.0.0.1, one request, no second try and no queue. It speaks to a plain socket, so there is no proxy
  setting, name lookup or redirect to follow.
* It never waits past the deadline, however the other side behaves, never raises, prints nothing and writes nothing.
* The ingest token is read from its owner-only file and goes into the request and nowhere else.
* Only the closed envelope leaves, by the viewer's own rules, and never one with a `text`: SPEC-061 T095 has not
  recorded its decision, and no switch changes that.

The port is the one in the name of the owner file that a running viewer keeps. A viewer that was killed leaves that file
behind. If another process then listens on that port, it receives the envelope and the token, and `sent` only means that
something answered 204. That case is open and belongs to T095.
"""
from __future__ import annotations

import json
import os
import re
import socket
import stat
import time
from pathlib import Path
from typing import Any

from agent_braid.view_cli import default_runtime_dir
from agent_braid.view_inbox import Inbox
from agent_braid.view_ingest import IngestRefusal
from agent_braid.view_serve import (
    INBOX_BODY_LIMIT, INBOX_HOOK_PATH, OWNER_TOKEN_PREFIX, _reusable_token, read_owner_token,
)

ADDRESS = "127.0.0.1"
CODES = (
    "sent",             # something on the port of the viewer answered 204
    "no-viewer",        # no usable owner file: the usual case, not a failure
    "several-viewers",  # more than one owner file: a second viewer, or one that was killed
    "no-token",         # the ingest token file is missing or not safe
    "invalid",          # not the closed envelope, over the size limit, or with a text; nothing was sent
    "unreachable",      # nothing listens on that port
    "refused",          # connected, and the answer was not 204 or the connection broke
    "timeout",          # the deadline passed
    "internal",
)
_PORT = re.compile(r"[1-9][0-9]{0,4}")
_ACCEPTED = re.compile(rb"HTTP/1\.[01] 204 ")
_ANSWER_BYTES = len(b"HTTP/1.0 204 ")


class _Stop(Exception):
    """Ends the attempt with the code in its argument."""


def forward(envelope: Any, deadline: float) -> str:
    """Send one envelope before `deadline` (a `time.monotonic()` value) and return one of `CODES`."""
    try:
        body = _body(envelope)
        port, token = _viewer(default_runtime_dir())
        return _post(port, token, body, deadline)
    except _Stop as stop:
        return stop.args[0]
    except Exception:  # its text could hold a path, an identifier or the token
        return "internal"


def _body(envelope: Any) -> bytes:
    """The envelope as the viewer would accept it, checked with the viewer's own rules."""
    if isinstance(envelope, dict) and "text" in envelope:
        raise _Stop("invalid")  # until T095 has recorded its decision
    try:
        Inbox(lambda _kind, value: value)._parse(envelope)
    except IngestRefusal:
        raise _Stop("invalid") from None
    body = json.dumps(envelope).encode("ascii")
    if len(body) > INBOX_BODY_LIMIT:
        raise _Stop("invalid")
    return body


def _viewer(runtime_dir: Path) -> tuple[int, str]:
    """The port and the ingest token of the one running viewer."""
    try:
        directory = os.open(runtime_dir, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError:
        raise _Stop("no-viewer") from None
    try:
        info = os.fstat(directory)
        if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
            raise _Stop("no-viewer")
        ports = [name.removeprefix(OWNER_TOKEN_PREFIX) for name in os.listdir(directory)
                 if name.startswith(OWNER_TOKEN_PREFIX)]
        ports = [int(port) for port in ports if _PORT.fullmatch(port) and int(port) <= 65535]
        if len(ports) > 1:
            raise _Stop("several-viewers")
        # Only whether the owner file is a safe one; the owner token itself is not used.
        if not ports or read_owner_token(runtime_dir / f"{OWNER_TOKEN_PREFIX}{ports[0]}") is None:
            raise _Stop("no-viewer")
        token = _reusable_token(directory)
    finally:
        os.close(directory)
    if token is None:
        raise _Stop("no-token")
    return ports[0], token


def _post(port: int, token: str, body: bytes, deadline: float) -> str:
    request = (f"POST {INBOX_HOOK_PATH} HTTP/1.0\r\nHost: {ADDRESS}:{port}\r\nAuthorization: Bearer {token}\r\n"
               f"Content-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n").encode("ascii") + body
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as connection:
        def bounded() -> socket.socket:
            """The connection, with what is left of the deadline as the limit of its next operation."""
            left = deadline - time.monotonic()
            if left <= 0:
                raise TimeoutError
            connection.settimeout(left)
            return connection

        failure = "unreachable"
        try:
            bounded().connect((ADDRESS, port))
            failure = "refused"
            bounded().sendall(request)
            answer = b""
            while len(answer) < _ANSWER_BYTES and (part := bounded().recv(_ANSWER_BYTES - len(answer))):
                answer += part
        except TimeoutError:
            return "timeout"
        except OSError:
            return failure
    return "sent" if _ACCEPTED.fullmatch(answer) else "refused"


__all__ = ["ADDRESS", "CODES", "forward"]
