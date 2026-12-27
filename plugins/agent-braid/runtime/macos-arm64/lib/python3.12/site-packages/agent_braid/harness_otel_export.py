# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-086 T008: opt-in OTLP/HTTP JSON export of local span files, loopback only.

Runs only as ``agent-braid trace export --endpoint URL`` (REQ-006), never during a harness
run. The endpoint must be ``http://`` with a literal ``127.0.0.1`` or ``[::1]`` host
(REQ-014, OD-5, owner confirmation of 2026-11-30): host names including ``localhost``,
IPv4-mapped IPv6 and every other address are refused before any resolver or socket call.
``http.client`` uses no proxy and follows no redirect; any status other than 2xx, a redirect
included, leaves the file pending. The body is one stored span file, bounded by
``MAX_BODY_BYTES``. A file is marked sent only after a success response, so it is never resent;
a pending file is retried with the same bytes and span ids, and a receiver may drop a
duplicate by id (REQ-006 as amended 2026-11-30). ``OTEL_*`` variables are never read.
"""
from __future__ import annotations

import http.client
import ipaddress
from typing import Callable
from urllib.parse import urlsplit

from .harness_otel_store import MAX_FILE_BYTES, SpanStore, StoreError

MAX_BODY_BYTES = MAX_FILE_BYTES
TIMEOUT_SECONDS = 10.0
LOOPBACK = (ipaddress.ip_address("127.0.0.1"), ipaddress.ip_address("::1"))
LIMITS = [
    "export sends only to a literal 127.0.0.1 or [::1] endpoint; no name resolution or proxy",
    "a lost acknowledgement leaves the file pending; the retry carries the same span ids and "
    "the receiver may see a duplicate",
    "exported spans are the receiver's and cannot be recalled by purge",
]


def endpoint(url: str) -> tuple[str, int, str]:
    """``(host, port, path)`` of a literal loopback ``http://`` URL; anything else refuses."""
    try:
        parts = urlsplit(url)
        port = 80 if parts.port is None else parts.port
    except ValueError:
        raise StoreError("endpoint-invalid") from None
    if (parts.scheme != "http" or parts.username or parts.password or parts.query
            or parts.fragment or port == 0 or not url.isascii()
            or any(ord(c) < 33 or ord(c) == 127 for c in url)):
        raise StoreError("endpoint-invalid")
    host = parts.netloc.rsplit("@", 1)[-1]
    literal = host[1:host.index("]")] if host.startswith("[") else host.split(":", 1)[0]
    try:
        address = ipaddress.ip_address(literal)
    except ValueError:
        raise StoreError("endpoint-not-loopback") from None  # a name: never resolved
    if address not in LOOPBACK or literal != str(address):
        raise StoreError("endpoint-not-loopback")
    return literal, port, parts.path or "/"


def _sender(host: str, port: int, path: str) -> Callable[[bytes], None]:
    def send(body: bytes) -> None:
        if len(body) > MAX_BODY_BYTES:
            raise StoreError("body-too-large")
        connection = http.client.HTTPConnection(host, port, timeout=TIMEOUT_SECONDS)
        try:
            connection.request("POST", path, body=body,
                               headers={"Content-Type": "application/json"})
            response = connection.getresponse()
            response.read(MAX_BODY_BYTES)
            status = response.status
        except (OSError, http.client.HTTPException):
            raise StoreError("endpoint-unreachable") from None
        finally:
            connection.close()
        if 200 <= status < 300:
            return
        raise StoreError("redirect-refused" if 300 <= status < 400 else "endpoint-refused")
    return send


def export(url: str, store: SpanStore | None = None) -> dict:
    """Send every pending span file to the loopback endpoint ``url``."""
    host, port, path = endpoint(url)
    return {"export": (store or SpanStore()).export(_sender(host, port, path)), "limits": LIMITS}
