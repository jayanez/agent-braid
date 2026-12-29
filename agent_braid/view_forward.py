# SPDX-License-Identifier: AGPL-3.0-only
"""The sender of the pending-attention inbox: one reduced envelope to the running viewer (SPEC-061 T090, REQ-042 to REQ-046).

`forward` is what `plugin hook-check` calls for H3 to H6 (SPEC-094 T010). It is the only client of the viewer inside a
hook and, with `view_serve`, the only viewer module that uses the network (ADR 0051, point 2):

* One connection to 127.0.0.1, one request, no second try and no queue. It speaks to a plain socket, so there is no proxy
  setting, name lookup or redirect to follow.
* It never waits past the deadline, however the other side behaves, never raises, prints nothing and writes nothing.
* The ingest token is read from its owner-only file and goes into the request and nowhere else.
* Only the closed envelope leaves, by the viewer's own rules. One with a `text` leaves only after the listener has proved, on
  the same connection, that it has the answer of the viewer that wrote the owner file (`view_serve.proof_answer`; the decision
  of T095). A listener that can reach that viewer could relay it; the inbox amendment says where that is possible.

The port is the one in the name of the owner file that a running viewer holds locked. A file without that lock is stale,
whatever listens on its port. The lock is looked at before the connection opens and again before the first byte leaves,
see `view_serve.running_viewers`; the inbox amendment of SPEC-061 lists what this does not cover for an envelope without text.
"""
from __future__ import annotations

import hmac
import json
import os
import re
import secrets
import socket
import time
from pathlib import Path
from typing import Any

from agent_braid.view_cli import default_runtime_dir
from agent_braid.view_inbox import Inbox
from agent_braid.view_ingest import IngestRefusal
from agent_braid.view_serve import (
    CHALLENGE_HEADER, INBOX_BODY_LIMIT, INBOX_HOOK_PATH, OwnerFile, ServeError, _open_runtime_dir, _reusable_token, proof_answer,
    running_viewers,
)

ADDRESS = "127.0.0.1"
CODES = (
    "sent",             # the viewer answered 204
    "no-viewer",        # no viewer runs, or it ended meanwhile: the usual case, not a failure
    "several-viewers",  # more than one viewer runs
    "no-token",         # the ingest token file is missing or not safe
    "invalid",          # not the closed envelope, or over the size limit; nothing was sent
    "unreachable",      # nothing listens on that port
    "refused",          # connected, and the answer was not 204, the proof was missing or wrong, or the connection broke
    "timeout",          # the deadline passed
    "internal",
)
_ACCEPTED = re.compile(rb"HTTP/1\.[01] 204 ")
_ANSWER_BYTES = len(b"HTTP/1.0 204 ")


def forward(envelope: Any, deadline: float) -> str:
    """Send one envelope before `deadline` (a `time.monotonic()` value) and return one of `CODES`."""
    try:
        body = _body(envelope)
        return "invalid" if body is None else _send(default_runtime_dir(), body, "text" in envelope, deadline)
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


def _send(runtime_dir: Path, body: bytes, prove: bool, deadline: float) -> str:
    """Find the one running viewer and its ingest token, and post to it."""
    try:
        directory = _open_runtime_dir(runtime_dir)
    except ServeError:
        return "no-viewer"
    try:
        with running_viewers(directory) as running:
            if len(running) != 1:
                return "several-viewers" if running else "no-viewer"
            token = _reusable_token(directory)
            return "no-token" if token is None else _post(running[0], token, body, prove, deadline)
    finally:
        os.close(directory)


def _post(viewer: OwnerFile, token: str, body: bytes, prove: bool, deadline: float) -> str:
    """Post `body`. With `prove`, it leaves only after the listener has given the answer of the viewer of this owner file."""
    port = viewer.port
    challenge = secrets.token_urlsafe(32)
    asked = f"{CHALLENGE_HEADER}: {challenge}\r\n" if prove else ""
    request = (f"POST {INBOX_HOOK_PATH} HTTP/1.0\r\nHost: {ADDRESS}:{port}\r\nAuthorization: Bearer {token}\r\n"
               f"Content-Type: application/json\r\n{asked}Content-Length: {len(body)}\r\n\r\n").encode("ascii")
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as connection:
        def bounded() -> socket.socket:
            """The connection, with what is left of the deadline as the limit of its next operation."""
            left = deadline - time.monotonic()
            if left <= 0:
                raise TimeoutError
            connection.settimeout(left)
            return connection

        def receive(size: int) -> bytes:
            data = b""
            while len(data) < size and (part := bounded().recv(size - len(data))):
                data += part
            return data

        failure = "unreachable"
        try:
            bounded().connect((ADDRESS, port))
            if viewer.locked() is not True:
                return "no-viewer"  # another process may have the port by now
            failure = "refused"
            if prove:
                bounded().sendall(request)
                proof = proof_answer(viewer.token, challenge)
                if not hmac.compare_digest(receive(len(proof)), proof):
                    return "refused"
                bounded().sendall(body)
            else:
                bounded().sendall(request + body)
            answer = receive(_ANSWER_BYTES)
        except TimeoutError:
            return "timeout"
        except OSError:
            return failure
    return "sent" if _ACCEPTED.fullmatch(answer) else "refused"


__all__ = ["ADDRESS", "CODES", "forward"]
