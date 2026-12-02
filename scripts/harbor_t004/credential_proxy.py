#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-084 T004 under OD-3 (a): the minimal host-side credential proxy (owner, Q7, 2026-12-02).

The trial container reaches this proxy as ``host.docker.internal:18406`` (the T006 control
endpoint, Q1). The proxy listens on ``127.0.0.1:18406`` only and forwards each accepted request
over TLS to the provider API host, which must be on ``UPSTREAM_ALLOWLIST``. It drops any
credential header the client sends and adds the owner's credential as ``Authorization: Bearer``.
The credential is read at request time from one named environment variable or one macOS
Keychain item, and is never logged, recorded or written to disk; response headers and bodies are
scrubbed of it (its exact, percent-encoded and JSON-escaped forms) before they reach the client.
Without a usable credential the proxy fails closed: it answers 503 and opens no upstream
connection.

Only plain origin-form paths under ``/v1/`` are forwarded (no percent-encoding, backslash, dot
segment or fragment), only to one of the proxy's own Host names, and never with a browser's
``Origin`` or ``Sec-Fetch-*`` headers. An upstream redirect or encoded body is refused (502).

It is bounded: request size, a deadline for reading each request, a deadline and a byte cap for
each forwarded response, a cap on open connections and on concurrent forwards, a maximum number
of forwarded requests (each one uses the credential) and of refusals, and a maximum lifetime.
When a limit stops it, it waits for forwards in flight (up to one request deadline), then prints
its record (counts and reasons, never a header value or a body) as one JSON line on stdout. Log
lines are JSON on stderr, or in ``--log`` (created with mode 0600).

Only the owner runs it, after the owner's go for T004 (Q8, OQ-7), in their own terminal, with the
token typed silently so it never reaches the shell history:

    read -rs BRAID_T004_TOKEN && export BRAID_T004_TOKEN
    python3 scripts/harbor_t004/credential_proxy.py --credential-env BRAID_T004_TOKEN

or with ``--keychain-service SERVICE [--keychain-account ACCOUNT]``. The repository's tests run it
only against a fake upstream on loopback.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass, field
import http.client
import http.server
import json
import os
import re
import secrets
import ssl
import subprocess
import sys
import threading
import time
from typing import Callable, Dict, List, Optional
from urllib.parse import quote

FORMAT = "braid-harbor-proxy/v0.2"
LISTEN_HOST = "127.0.0.1"
LISTEN_PORT = 18406
CLIENT_HOST = "host.docker.internal"
UPSTREAM_ALLOWLIST = ("api.anthropic.com",)
UPSTREAM_PORT = 443
PATH_PREFIXES = ("/v1/",)
METHODS = ("GET", "POST")
HARD_MAX_REQUESTS = 1000
HARD_MAX_SECONDS = 4 * 3600
HARD_MAX_REQUEST_BYTES = 32 * 1024 * 1024
HARD_MAX_RESPONSE_BYTES = 256 * 1024 * 1024
HARD_MAX_CONCURRENT = 16
CHUNK = 16 * 1024
KEYCHAIN = "/usr/bin/security"
# The credential is a bearer token: printable, no whitespace, no header separators.
TOKEN = re.compile(r"\A[A-Za-z0-9._~+/=-]{16,4096}\Z")
HEADER_NAME = re.compile(r"\A[A-Za-z0-9!#$%&'*+.^_`|~-]{1,128}\Z")
ENV_NAME = re.compile(r"\A[A-Z][A-Z0-9_]{0,63}\Z")
# A forwarded target: a plain path, then an optional plain query. Nothing the upstream could decode
# into another path (%, backslash, ;) and no fragment.
TARGET = re.compile(r"\A(/[A-Za-z0-9._~/-]*)(?:\?([A-Za-z0-9._~=&-]*))?\Z")
# Client headers never forwarded: credentials, cookies, browser context, routing and hop-by-hop.
DROP_REQUEST = frozenset((
    "authorization", "x-api-key", "proxy-authorization", "cookie", "host", "connection", "keep-alive",
    "proxy-connection", "transfer-encoding", "te", "trailer", "upgrade", "content-length", "accept-encoding",
    "forwarded", "x-forwarded-for", "x-forwarded-host", "x-forwarded-proto", "x-real-ip", "via", "expect",
    "origin", "referer"))
# A request carrying one of these comes from a browser page, not from the container's client.
BROWSER_HEADERS = ("origin", "sec-fetch-site", "sec-fetch-mode", "sec-fetch-dest")
# Refusals that count toward max_refused: what the client asked for is not allowed.
POLICY_REFUSALS = frozenset((
    "connect-refused", "method-not-allowed", "absolute-form-refused", "host-not-allowlisted", "path-not-allowed",
    "browser-request-refused", "malformed-request", "length-required", "bad-content-length",
    "request-too-large"))
# Upstream headers never returned: cookies and hop-by-hop headers (the reply is close-delimited).
DROP_RESPONSE = frozenset((
    "set-cookie", "set-cookie2", "connection", "keep-alive", "proxy-connection", "transfer-encoding", "te",
    "trailer", "upgrade", "content-length", "content-encoding", "alt-svc", "strict-transport-security",
    "location"))


@dataclass(frozen=True)
class ProxyConfig:
    """Everything that bounds the proxy; ``config_problems`` must return nothing before it starts."""
    listen_host: str = LISTEN_HOST
    listen_port: int = LISTEN_PORT
    upstream_host: str = UPSTREAM_ALLOWLIST[0]
    upstream_port: int = UPSTREAM_PORT
    upstream_allowlist: tuple = UPSTREAM_ALLOWLIST
    path_prefixes: tuple = PATH_PREFIXES
    methods: tuple = METHODS
    max_request_bytes: int = 8 * 1024 * 1024
    max_response_bytes: int = 64 * 1024 * 1024
    client_timeout_seconds: int = 30
    upstream_timeout_seconds: int = 300
    request_deadline_seconds: int = 900
    max_connections: int = 16
    max_concurrent: int = 4
    max_requests: int = 200
    max_refused: int = 200
    max_seconds: int = 3600

    def client_hosts(self) -> frozenset:
        """Host header values a client may send: the proxy's own names, never another host."""
        return frozenset(f"{name}:{self.listen_port}" for name in (CLIENT_HOST, LISTEN_HOST, "localhost"))

    def public(self) -> dict:
        return {k: list(v) if isinstance(v, tuple) else v for k, v in asdict(self).items()}


DEFAULT = ProxyConfig()


def _bounded(value, low: int, high: int) -> bool:
    return type(value) is int and low <= value <= high


def config_problems(config: ProxyConfig) -> List[str]:
    problems = []
    if config.listen_host != LISTEN_HOST:
        problems.append(f"listen host {config.listen_host!r} is not {LISTEN_HOST} (loopback only)")
    if config.listen_port != LISTEN_PORT:
        problems.append(f"listen port {config.listen_port!r} is not {LISTEN_PORT} (the T006 endpoint)")
    if tuple(config.upstream_allowlist) != UPSTREAM_ALLOWLIST:
        problems.append(f"upstream allowlist {list(config.upstream_allowlist)} is not {list(UPSTREAM_ALLOWLIST)}")
    if config.upstream_host not in UPSTREAM_ALLOWLIST or config.upstream_host not in config.upstream_allowlist:
        problems.append(f"upstream host {config.upstream_host!r} is not on the allowlist")
    if config.upstream_port != UPSTREAM_PORT:
        problems.append(f"upstream port {config.upstream_port!r} is not {UPSTREAM_PORT} (TLS)")
    if not config.path_prefixes or any(not isinstance(p, str) or not TARGET.match(p) or not p.endswith("/")
                                       or p == "/" for p in config.path_prefixes):
        problems.append("path prefixes must be plain, non-root '/x/' prefixes")
    if not config.methods or any(m not in METHODS for m in config.methods):
        problems.append(f"methods {list(config.methods)} exceed {list(METHODS)}")
    for name, value, high in (("max_request_bytes", config.max_request_bytes, HARD_MAX_REQUEST_BYTES),
                              ("max_response_bytes", config.max_response_bytes, HARD_MAX_RESPONSE_BYTES),
                              ("client_timeout_seconds", config.client_timeout_seconds, 300),
                              ("upstream_timeout_seconds", config.upstream_timeout_seconds, 1800),
                              ("request_deadline_seconds", config.request_deadline_seconds, 3600),
                              ("max_connections", config.max_connections, 4 * HARD_MAX_CONCURRENT),
                              ("max_concurrent", config.max_concurrent, HARD_MAX_CONCURRENT),
                              ("max_requests", config.max_requests, HARD_MAX_REQUESTS),
                              ("max_refused", config.max_refused, HARD_MAX_REQUESTS),
                              ("max_seconds", config.max_seconds, HARD_MAX_SECONDS)):
        if not _bounded(value, 1, high):
            problems.append(f"{name} {value!r} is not an integer in 1..{high}")
    if _bounded(config.max_concurrent, 1, HARD_MAX_CONCURRENT) and \
            _bounded(config.max_connections, 1, 4 * HARD_MAX_CONCURRENT) and \
            config.max_connections < config.max_concurrent:
        problems.append("max_connections is below max_concurrent")
    return problems


# --- credential sources -----------------------------------------------------------------------

class EnvCredential:
    """Reads one environment variable at request time."""
    kind = "env"

    def __init__(self, name: str, environ=None):
        if not ENV_NAME.match(name or ""):
            raise ValueError("credential variable name must be upper case letters, digits and _")
        self.name = name
        self._environ = os.environ if environ is None else environ

    def __call__(self) -> Optional[str]:
        return self._environ.get(self.name)

    def describe(self) -> dict:
        return {"kind": self.kind, "variable": self.name}


class KeychainCredential:
    """Reads one generic-password item from the macOS Keychain at request time. The item holds the
    bare token; anything else (such as a JSON login record) fails closed."""
    kind = "keychain"

    def __init__(self, service: str, account: Optional[str] = None, run=subprocess.run):
        if not service or not service.isprintable():
            raise ValueError("keychain service must be a printable, non-empty name")
        self.service, self.account, self._run = service, account, run

    def __call__(self) -> Optional[str]:
        argv = [KEYCHAIN, "find-generic-password", "-s", self.service]
        if self.account:
            argv += ["-a", self.account]
        try:
            done = self._run(argv + ["-w"], capture_output=True, text=True, timeout=15, check=False)
        except (OSError, subprocess.SubprocessError):
            return None
        return done.stdout.rstrip("\n") if done.returncode == 0 else None

    def describe(self) -> dict:
        return {"kind": self.kind, "service": self.service, "accountGiven": bool(self.account)}


def usable(token) -> Optional[str]:
    return token if isinstance(token, str) and TOKEN.match(token) else None


# --- response scrubbing -----------------------------------------------------------------------

def secret_forms(secret: str) -> List[bytes]:
    """The exact token and the encodings a reflected copy commonly takes."""
    encoded = quote(secret, safe="")
    lower_hex = re.sub(r"%[0-9A-F]{2}", lambda m: m.group().lower(), encoded)
    forms = {secret, encoded, lower_hex, secret.replace("/", "\\/")}
    return sorted((f.encode("ascii") for f in forms), key=len, reverse=True)


class Scrubber:
    """Masks every form of the credential in a byte stream, across chunk boundaries. It holds back
    only a tail that could still become the start of a form, so streamed events are not delayed."""

    def __init__(self, secret: str):
        self.forms = secret_forms(secret)
        self.tail = b""
        self.hits = 0

    def _mask(self, data: bytes) -> bytes:
        for form in self.forms:
            count = data.count(form)
            if count:
                self.hits += count
                data = data.replace(form, b"*" * len(form))
        return data

    def _held(self, data: bytes) -> int:
        longest = max(len(f) for f in self.forms) - 1
        for size in range(min(longest, len(data)), 0, -1):
            if any(f.startswith(data[-size:]) for f in self.forms):
                return size
        return 0

    def feed(self, chunk: bytes) -> bytes:
        data = self._mask(self.tail + chunk)
        keep = self._held(data)
        self.tail = data[len(data) - keep:] if keep else b""
        return data[:len(data) - keep]

    def flush(self) -> bytes:
        """The held tail is a prefix of a credential form, so it is masked, never sent as is."""
        out, self.tail = b"*" * len(self.tail), b""
        return out

    def text(self, value: str) -> str:
        return self._mask(value.encode("latin-1", "replace")).decode("latin-1")


# --- the proxy --------------------------------------------------------------------------------

Connect = Callable[[str, int, int], http.client.HTTPConnection]


def tls_connect(host: str, port: int, timeout: int) -> http.client.HTTPConnection:
    return http.client.HTTPSConnection(host, port, timeout=timeout, context=ssl.create_default_context())


class ClientGone(Exception):
    """The client stopped reading the response; not an upstream error."""


class Refusal(Exception):
    def __init__(self, status: int, reason: str):
        super().__init__(reason)
        self.status, self.reason = status, reason


@dataclass
class Counters:
    connections: int = 0
    forwarded: int = 0
    refused: Dict[str, int] = field(default_factory=dict)
    upstreamErrors: int = 0
    clientErrors: int = 0
    truncatedResponses: int = 0
    scrubbedOccurrences: int = 0
    inFlight: int = 0
    drained: Optional[bool] = None
    stopReason: Optional[str] = None


class _Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    proxy = None
    connection_slots = None

    def process_request(self, request, client_address):
        """At most ``max_connections`` open connections; any further one is closed unanswered."""
        if not self.connection_slots.acquire(blocking=False):
            self.proxy.refused("connection-cap")
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.connection_slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.connection_slots.release()

    def handle_error(self, request, client_address):
        """The default prints a traceback, whose message could quote a header value."""
        self.proxy.log("handler-error", errorType=type(sys.exc_info()[1]).__name__)


class CredentialProxy:
    """Build, then ``start()``; ``wait()`` returns the record once a limit stops it."""

    def __init__(self, config: ProxyConfig, credential, connect: Connect = tls_connect, log=None,
                 bind_port: Optional[int] = None):
        """``bind_port`` is for tests only (0 binds a free loopback port); the Host check still uses
        the configured port."""
        problems = config_problems(config)
        if problems:
            raise ValueError("; ".join(problems))
        self.config, self.credential, self.connect = config, credential, connect
        self.log_stream = log if log is not None else sys.stderr
        self.counters = Counters()
        self._lock = threading.Lock()
        self._log_lock = threading.Lock()
        self._idle = threading.Condition(self._lock)
        self._stopped = threading.Event()
        self._done = threading.Event()
        self._server = _Server((config.listen_host, config.listen_port if bind_port is None else bind_port),
                               _handler(self))
        self._server.proxy = self
        self._server.connection_slots = threading.BoundedSemaphore(config.max_connections)
        self.port = self._server.server_address[1]
        self._thread = threading.Thread(target=self._server.serve_forever, kwargs={"poll_interval": 0.2},
                                        daemon=True)
        self._timer = None

    # lifecycle
    def start(self) -> "CredentialProxy":
        self._timer = threading.Timer(self.config.max_seconds, self.stop, args=("max-seconds",))
        self._timer.daemon = True
        self._timer.start()
        self._thread.start()
        self.log("started", listen=f"{self.config.listen_host}:{self.port}",
                 upstream=self.config.upstream_host, credential=self.credential.describe(),
                 maxRequests=self.config.max_requests, maxSeconds=self.config.max_seconds)
        return self

    def stop(self, reason: str = "stopped") -> None:
        with self._lock:
            if self._stopped.is_set():
                return
            self.counters.stopReason = reason
            self._stopped.set()
        threading.Thread(target=self._shutdown, daemon=True).start()

    def _shutdown(self) -> None:
        if self._thread.is_alive():
            self._server.shutdown()
        self._server.server_close()
        if self._timer:
            self._timer.cancel()
        # Let forwards already in flight finish, bounded by one request deadline.
        deadline = time.monotonic() + self.config.request_deadline_seconds
        with self._idle:
            while self.counters.inFlight and time.monotonic() < deadline:
                self._idle.wait(max(0.0, deadline - time.monotonic()))
            self.counters.drained = self.counters.inFlight == 0
        self.log("stopped", reason=self.counters.stopReason, drained=self.counters.drained)
        self._done.set()

    def wait(self, timeout: Optional[float] = None) -> dict:
        self._done.wait(timeout)
        return self.record()

    def record(self) -> dict:
        with self._lock:
            counters = asdict(self.counters)
        return {"format": FORMAT, "config": self.config.public(), "credential": self.credential.describe(),
                **counters}

    # logging: fixed fields only, never a header value, a body or an exception message
    def log(self, event: str, **fields) -> None:
        line = json.dumps({"event": event, "at": round(time.time(), 3), **fields}, sort_keys=True)
        with self._log_lock:
            try:
                self.log_stream.write(line + "\n")
                self.log_stream.flush()
            except (OSError, ValueError):
                pass

    # accounting
    def refused(self, reason: str) -> None:
        """Counts a refusal; only policy refusals (not transient 5xx, timeouts or caps) count
        toward ``max_refused``."""
        with self._lock:
            self.counters.refused[reason] = self.counters.refused.get(reason, 0) + 1
            total = sum(n for r, n in self.counters.refused.items() if r in POLICY_REFUSALS)
        if reason in POLICY_REFUSALS and total >= self.config.max_refused:
            self.stop("max-refused")

    def reserve(self) -> None:
        """Takes one forward from the budget and one concurrency slot, or raises a Refusal. Only a
        request that passed every check reaches here, so refusals never spend the budget."""
        with self._lock:
            if self._stopped.is_set():
                raise Refusal(503, "shutting-down")
            if self.counters.forwarded >= self.config.max_requests:
                raise Refusal(503, "max-requests")
            if self.counters.inFlight >= self.config.max_concurrent:
                raise Refusal(503, "concurrency-cap")
            self.counters.inFlight += 1
            self.counters.forwarded += 1
            last = self.counters.forwarded >= self.config.max_requests
        if last:
            self.stop("max-requests")

    def release(self) -> None:
        with self._idle:
            self.counters.inFlight -= 1
            self._idle.notify_all()

    def check_target(self, method: str, target: str, host: Optional[str]) -> str:
        """The target to forward, or a Refusal. Only plain origin-form paths under an allowed
        prefix, sent to one of the proxy's own names, are forwarded; the upstream host is fixed."""
        if method == "CONNECT":
            raise Refusal(405, "connect-refused")
        if method not in self.config.methods:
            raise Refusal(405, "method-not-allowed")
        if not target.startswith("/") or target.startswith("//"):
            lowered = target.lower()
            named = any(lowered.startswith(f"{s}://{h}/") or lowered == f"{s}://{h}"
                        for s in ("http", "https") for h in self.config.upstream_allowlist)
            raise Refusal(403, "absolute-form-refused" if named else "host-not-allowlisted")
        if (host or "").lower() not in self.config.client_hosts():
            raise Refusal(403, "host-not-allowlisted")
        match = TARGET.match(target)
        if not match:
            raise Refusal(403, "path-not-allowed")
        path = match.group(1)
        if any(segment in (".", "..") for segment in path.split("/")) or \
                not any(path.startswith(p) for p in self.config.path_prefixes):
            raise Refusal(403, "path-not-allowed")
        return target


def _handler(proxy: CredentialProxy):
    config = proxy.config

    class Handler(http.server.BaseHTTPRequestHandler):
        server_version = "braid-t004-proxy"
        sys_version = ""
        timeout = config.client_timeout_seconds

        def log_message(self, *args):  # the default would log the request line and client address
            return

        def log_request(self, *args):
            return

        def send_error(self, code, message=None, explain=None):  # never echo the request back
            proxy.refused("malformed-request")
            self._reply(code, "malformed-request")

        def _reply(self, status: int, reason: str) -> None:
            body = json.dumps({"error": reason}).encode()
            try:
                self.send_response_only(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Connection", "close")
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(body)
            except OSError:
                pass
            self.close_connection = True

        def _handle(self):
            request_id = secrets.token_hex(4)
            started = time.monotonic()
            with proxy._lock:
                proxy.counters.connections += 1
            status, reason, sent = 0, "", 0
            try:
                status, sent = self._forward(started)
            except Refusal as refusal:
                status, reason = refusal.status, refusal.reason
            except Exception as error:  # noqa: BLE001 - any other failure still records a reason
                proxy.log("handler-error", id=request_id, errorType=type(error).__name__)
                status, reason = 500, "proxy-error"
            if reason:
                proxy.refused(reason)
                self._reply(status, reason)
            path = self.path.split("?", 1)[0] if TARGET.match(self.path) else "-"
            proxy.log("request", id=request_id, method=self.command, path=path[:200], status=status,
                      refusal=reason or None, bytesOut=sent, seconds=round(time.monotonic() - started, 3))
            self.close_connection = True

        def _read(self, length: int, deadline: float) -> bytes:
            """The body, read under one total deadline (not only a per-read timeout)."""
            parts, left = [], length
            try:
                while left:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise Refusal(408, "client-timeout")
                    self.connection.settimeout(min(remaining, config.client_timeout_seconds))
                    part = self.rfile.read1(min(left, CHUNK))
                    if not part:
                        raise Refusal(400, "short-body")
                    parts.append(part)
                    left -= len(part)
            except OSError:
                raise Refusal(408, "client-timeout") from None
            finally:
                self.connection.settimeout(config.client_timeout_seconds)
            return b"".join(parts)

        def _body(self, started: float) -> bytes:
            if self.headers.get_all("Transfer-Encoding"):
                raise Refusal(411, "length-required")
            lengths = self.headers.get_all("Content-Length") or []
            if not lengths:
                if self.command == "POST":
                    raise Refusal(411, "length-required")
                return b""
            raw = lengths[0]
            if len(lengths) != 1 or not (raw.isascii() and raw.isdigit()):
                raise Refusal(400, "bad-content-length")
            length = int(raw)
            if length > config.max_request_bytes:
                raise Refusal(413, "request-too-large")
            return self._read(length, started + config.client_timeout_seconds)

        def _forward(self, started: float):
            if any(self.headers.get(name) is not None for name in BROWSER_HEADERS):
                raise Refusal(403, "browser-request-refused")
            hosts = self.headers.get_all("Host") or []
            target = proxy.check_target(self.command, self.path, hosts[0] if len(hosts) == 1 else None)
            body = self._body(started)
            token = usable(proxy.credential())
            if token is None:
                raise Refusal(503, "credential-unavailable")
            proxy.reserve()
            try:
                return self._exchange(target, body, token)
            finally:
                proxy.release()

        @staticmethod
        def _bound(connection, deadline: float) -> None:
            """Each upstream wait ends by the request deadline, not only by the per-read timeout."""
            remaining = max(0.01, deadline - time.monotonic())
            if connection.sock is not None:
                connection.sock.settimeout(min(remaining, config.upstream_timeout_seconds))

        def _send(self, data: bytes) -> None:
            try:
                self.wfile.write(data)
                self.wfile.flush()
            except OSError:
                raise ClientGone() from None

        def _exchange(self, target: str, body: bytes, token: str):
            scrub = Scrubber(token)
            headers = [(k, v) for k, v in self.headers.items() if k.lower() not in DROP_REQUEST]
            headers += [("Host", config.upstream_host), ("Authorization", f"Bearer {token}"),
                        ("Accept-Encoding", "identity"), ("Content-Length", str(len(body))),
                        ("Connection", "close")]
            deadline = time.monotonic() + config.request_deadline_seconds
            connection, status, sent, answered = None, 0, 0, False
            try:
                connection = proxy.connect(config.upstream_host, config.upstream_port,
                                           config.upstream_timeout_seconds)
                connection.putrequest(self.command, target, skip_host=True, skip_accept_encoding=True)
                for name, value in headers:
                    connection.putheader(name, value)
                connection.endheaders(body)
                self._bound(connection, deadline)
                response = connection.getresponse()
                status = response.status
                if 300 <= status < 400:
                    raise Refusal(502, "upstream-redirect-refused")
                if (response.getheader("Content-Encoding") or "identity").strip().lower() != "identity":
                    raise Refusal(502, "upstream-encoded-refused")
                self.send_response_only(status)
                answered = True
                for name, value in response.getheaders():
                    if name.lower() in DROP_RESPONSE or not HEADER_NAME.match(name):
                        continue
                    # No CR, LF or other control byte is ever written into a response header.
                    clean = scrub.text(value).replace("\r", "").replace("\n", "")
                    self.send_header(name, "".join(c for c in clean if c.isprintable()))
                self.send_header("Connection", "close")
                self.end_headers()
                received = 0
                while True:
                    if time.monotonic() >= deadline or received >= config.max_response_bytes:
                        with proxy._lock:
                            proxy.counters.truncatedResponses += 1
                        proxy.log("response-cut", reason="deadline" if time.monotonic() >= deadline
                                  else "max-response-bytes")
                        break
                    self._bound(connection, deadline)
                    chunk = response.read1(min(CHUNK, config.max_response_bytes - received))
                    if not chunk:
                        break
                    received += len(chunk)
                    out = scrub.feed(chunk)
                    if out:
                        self._send(out)
                        sent += len(out)
                rest = scrub.flush()
                self._send(rest)
                sent += len(rest)
            except ClientGone:
                with proxy._lock:
                    proxy.counters.clientErrors += 1
                    proxy.counters.truncatedResponses += 1
                proxy.log("client-error")
            except (OSError, ValueError, http.client.HTTPException) as error:
                # The error type only: a message could quote a header value.
                with proxy._lock:
                    proxy.counters.upstreamErrors += 1
                    if answered:
                        proxy.counters.truncatedResponses += 1
                proxy.log("upstream-error", errorType=type(error).__name__, afterResponseStarted=answered)
                if not answered:
                    raise Refusal(502, "upstream-error") from None
            finally:
                if connection is not None:
                    connection.close()
                with proxy._lock:
                    proxy.counters.scrubbedOccurrences += scrub.hits
            return status, sent

    for method in ("GET", "POST", "HEAD", "PUT", "PATCH", "DELETE", "OPTIONS", "CONNECT", "TRACE"):
        setattr(Handler, f"do_{method}", Handler._handle)
    return Handler


# --- command line -----------------------------------------------------------------------------

def credential_from_args(args):
    if bool(args.credential_env) == bool(args.keychain_service):
        raise ValueError("name exactly one credential source: --credential-env or --keychain-service")
    if args.credential_env:
        return EnvCredential(args.credential_env)
    return KeychainCredential(args.keychain_service, args.keychain_account)


def _open_log(path: str):
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    return os.fdopen(fd, "a", encoding="utf-8")


def main(argv=None, connect: Connect = tls_connect) -> int:
    """The proxy runs with the committed ``DEFAULT`` bounds only, so the config the owner's go
    names (its hash is in the T004 plan) is the config that runs."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--credential-env", help="environment variable that holds the token")
    parser.add_argument("--keychain-service", help="macOS Keychain generic-password service holding the token")
    parser.add_argument("--keychain-account", help="optional Keychain account of that item")
    parser.add_argument("--log", help="append JSON log lines to this file (mode 0600) instead of stderr")
    args = parser.parse_args(argv)
    log = None
    try:
        credential = credential_from_args(args)
        problems = config_problems(DEFAULT)
        if problems:
            raise ValueError("; ".join(problems))
        log = _open_log(args.log) if args.log else None
        proxy = CredentialProxy(DEFAULT, credential, connect=connect, log=log)
    except (ValueError, OSError) as error:
        print(f"REFUSED: {error}", file=sys.stderr)
        if log:
            log.close()
        return 2
    proxy.start()
    try:
        record = proxy.wait()
    except KeyboardInterrupt:
        proxy.stop("interrupted")
        record = proxy.wait()
    print(json.dumps(record, sort_keys=True))
    if log:
        log.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
