#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-084 T004 under OD-3 (a): the minimal host-side credential proxy (owner, Q7, 2026-12-02).

The trial container reaches this proxy as ``host.docker.internal:18406`` (the T006 control
endpoint, Q1). The proxy listens on ``127.0.0.1:18406`` only and forwards each accepted request
over TLS to the provider API host, which must be on ``UPSTREAM_ALLOWLIST``. It drops any
credential header the client sends and adds the owner's credential as ``Authorization: Bearer``.
The credential is read at request time from one named environment variable or one macOS
Keychain item, and is never logged, recorded or written to disk; every response header and body
byte is scrubbed of it before it reaches the client. Without a usable credential the proxy fails
closed: it answers 503 and opens no upstream connection.

It is bounded: request size, client and upstream timeouts, a concurrency cap, a maximum number
of requests and a maximum lifetime, after which it shuts down and prints its record (counts and
reasons, never a header value or a body) as one JSON line on stdout. Log lines are JSON on
stderr, or in ``--log``.

Only the owner runs it, after the owner's go for T004 (Q8, OQ-7):

    BRAID_T004_TOKEN=... python3 scripts/harbor_t004/credential_proxy.py --credential-env BRAID_T004_TOKEN
    python3 scripts/harbor_t004/credential_proxy.py --keychain-service SERVICE [--keychain-account ACCOUNT]

The repository's tests run it only against a fake upstream on loopback.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass, field, replace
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
from urllib.parse import urlsplit

FORMAT = "braid-harbor-proxy/v0.1"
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
HARD_MAX_CONCURRENT = 16
CHUNK = 16 * 1024
KEYCHAIN = "/usr/bin/security"
# The credential is a bearer token: printable, no whitespace, no header separators.
TOKEN = re.compile(r"\A[A-Za-z0-9._~+/=-]{16,4096}\Z")
ENV_NAME = re.compile(r"\A[A-Z][A-Z0-9_]{0,63}\Z")
# Client headers never forwarded: credentials, cookies, routing and hop-by-hop headers.
DROP_REQUEST = frozenset((
    "authorization", "x-api-key", "proxy-authorization", "cookie", "host", "connection", "keep-alive",
    "proxy-connection", "transfer-encoding", "te", "trailer", "upgrade", "content-length", "accept-encoding",
    "forwarded", "x-forwarded-for", "x-forwarded-host", "x-forwarded-proto", "x-real-ip", "via"))
# Upstream headers never returned: cookies and hop-by-hop headers (the reply is close-delimited).
DROP_RESPONSE = frozenset((
    "set-cookie", "set-cookie2", "connection", "keep-alive", "proxy-connection", "transfer-encoding", "te",
    "trailer", "upgrade", "content-length", "content-encoding", "alt-svc", "strict-transport-security"))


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
    client_timeout_seconds: int = 30
    upstream_timeout_seconds: int = 600
    max_concurrent: int = 4
    max_requests: int = 200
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
    if not config.path_prefixes or any(not isinstance(p, str) or not p.startswith("/") or not p.endswith("/")
                                       or p == "/" for p in config.path_prefixes):
        problems.append("path prefixes must be non-root '/x/' prefixes")
    if not config.methods or any(m not in METHODS for m in config.methods):
        problems.append(f"methods {list(config.methods)} exceed {list(METHODS)}")
    for name, value, high in (("max_request_bytes", config.max_request_bytes, HARD_MAX_REQUEST_BYTES),
                              ("client_timeout_seconds", config.client_timeout_seconds, 300),
                              ("upstream_timeout_seconds", config.upstream_timeout_seconds, 1800),
                              ("max_concurrent", config.max_concurrent, HARD_MAX_CONCURRENT),
                              ("max_requests", config.max_requests, HARD_MAX_REQUESTS),
                              ("max_seconds", config.max_seconds, HARD_MAX_SECONDS)):
        if not _bounded(value, 1, high):
            problems.append(f"{name} {value!r} is not an integer in 1..{high}")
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

class Scrubber:
    """Masks every occurrence of the credential in a byte stream, across chunk boundaries."""

    def __init__(self, secret: str):
        self.secret = secret.encode("ascii")
        self.mask = b"*" * len(self.secret)
        self.keep = len(self.secret) - 1
        self.tail = b""
        self.hits = 0

    def feed(self, chunk: bytes) -> bytes:
        data = self.tail + chunk
        self.hits += data.count(self.secret)
        data = data.replace(self.secret, self.mask)
        if len(data) <= self.keep:
            self.tail = data
            return b""
        self.tail = data[len(data) - self.keep:]
        return data[:len(data) - self.keep]

    def flush(self) -> bytes:
        out, self.tail = self.tail, b""
        return out

    def text(self, value: str) -> str:
        secret = self.secret.decode("ascii")
        if secret in value:
            self.hits += value.count(secret)
            value = value.replace(secret, self.mask.decode("ascii"))
        return value


# --- the proxy --------------------------------------------------------------------------------

Connect = Callable[[str, int, int], http.client.HTTPConnection]


def tls_connect(host: str, port: int, timeout: int) -> http.client.HTTPConnection:
    return http.client.HTTPSConnection(host, port, timeout=timeout, context=ssl.create_default_context())


class Refusal(Exception):
    def __init__(self, status: int, reason: str):
        super().__init__(reason)
        self.status, self.reason = status, reason


class _Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    proxy = None

    def handle_error(self, request, client_address):
        """The default prints a traceback, whose message could quote a header value."""
        error = sys.exc_info()[1]
        if self.proxy is not None:
            self.proxy.log("handler-error", errorType=type(error).__name__)


@dataclass
class Counters:
    received: int = 0
    forwarded: int = 0
    refused: Dict[str, int] = field(default_factory=dict)
    upstreamErrors: int = 0
    scrubbedOccurrences: int = 0
    stopReason: Optional[str] = None


class CredentialProxy:
    """Build, then ``start()``; ``wait()`` returns the record once a limit stops it."""

    def __init__(self, config: ProxyConfig, credential, connect: Connect = tls_connect, log=None,
                 clock=time.monotonic, bind_port: Optional[int] = None):
        """``bind_port`` is for tests only (0 binds a free loopback port); the Host check still uses
        the configured port."""
        problems = config_problems(config)
        if problems:
            raise ValueError("; ".join(problems))
        self.config, self.credential, self.connect = config, credential, connect
        self.log_stream = log if log is not None else sys.stderr
        self.clock = clock
        self.counters = Counters()
        self._lock = threading.Lock()
        self._slots = threading.BoundedSemaphore(config.max_concurrent)
        self._stopped = threading.Event()
        self._done = threading.Event()
        self._started_at = None
        self._server = _Server((config.listen_host, config.listen_port if bind_port is None else bind_port),
                              _handler(self))
        self._server.proxy = self
        self.port = self._server.server_address[1]
        self._thread = threading.Thread(target=self._server.serve_forever, kwargs={"poll_interval": 0.2},
                                        daemon=True)
        self._timer = None

    # lifecycle
    def start(self) -> "CredentialProxy":
        self._started_at = self.clock()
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
        # Let requests already forwarding finish: take every slot, bounded by the upstream timeout.
        deadline = time.monotonic() + self.config.upstream_timeout_seconds
        taken = 0
        for _ in range(self.config.max_concurrent):
            if self._slots.acquire(timeout=max(0.0, deadline - time.monotonic())):
                taken += 1
        self.log("stopped", reason=self.counters.stopReason, drained=taken == self.config.max_concurrent)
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
        with self._lock:
            self.log_stream.write(line + "\n")
            self.log_stream.flush()

    # admission
    def admit(self) -> Optional[str]:
        """Counts the request; returns a refusal reason when a limit stops it."""
        with self._lock:
            self.counters.received += 1
            number = self.counters.received
            stopped = self._stopped.is_set()
        if stopped:
            return "shutting-down"
        if number >= self.config.max_requests:
            self.stop("max-requests")
            if number > self.config.max_requests:
                return "max-requests"
        return None

    def refused(self, reason: str) -> None:
        with self._lock:
            self.counters.refused[reason] = self.counters.refused.get(reason, 0) + 1

    def check_target(self, method: str, target: str, host: Optional[str]) -> str:
        """The path to forward, or a Refusal. Only origin-form paths under an allowed prefix, sent to
        one of the proxy's own names, are forwarded; the upstream host is fixed by the config."""
        if method == "CONNECT":
            raise Refusal(405, "connect-refused")
        if method not in self.config.methods:
            raise Refusal(405, "method-not-allowed")
        if not target.startswith("/") or target.startswith("//"):
            named = urlsplit(target).hostname if "://" in target else None
            raise Refusal(403, "host-not-allowlisted" if named not in self.config.upstream_allowlist
                          else "absolute-form-refused")
        if (host or "").lower() not in self.config.client_hosts():
            raise Refusal(403, "host-not-allowlisted")
        path = urlsplit(target).path
        if ".." in path.split("/") or not any(path.startswith(p) for p in self.config.path_prefixes):
            raise Refusal(403, "path-not-allowed")
        if any(c in target for c in "\r\n\x00 "):
            raise Refusal(400, "bad-target")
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
            status, reason, sent = 0, "", 0
            limit = proxy.admit()
            if limit:
                status, reason = 503, limit
            elif not proxy._slots.acquire(blocking=False):
                status, reason = 503, "concurrency-cap"
            else:
                try:
                    status, reason, sent = self._forward()
                except Refusal as refusal:
                    status, reason = refusal.status, refusal.reason
                finally:
                    proxy._slots.release()
            if reason:
                proxy.refused(reason)
                self._reply(status, reason)
            path = urlsplit(self.path).path if self.path.startswith("/") else "-"
            proxy.log("request", id=request_id, method=self.command, path=path[:200], status=status,
                      refusal=reason or None, bytesOut=sent, seconds=round(time.monotonic() - started, 3))

        def _body(self) -> bytes:
            if "chunked" in (self.headers.get("Transfer-Encoding") or "").lower():
                raise Refusal(411, "length-required")
            raw = self.headers.get("Content-Length")
            if raw is None:
                if self.command == "POST":
                    raise Refusal(411, "length-required")
                return b""
            if not raw.isdigit() or len(self.headers.get_all("Content-Length")) != 1:
                raise Refusal(400, "bad-content-length")
            length = int(raw)
            if length > config.max_request_bytes:
                raise Refusal(413, "request-too-large")
            body = self.rfile.read(length)
            if len(body) != length:
                raise Refusal(400, "short-body")
            return body

        def _forward(self):
            hosts = self.headers.get_all("Host") or []
            target = proxy.check_target(self.command, self.path, hosts[0] if len(hosts) == 1 else None)
            body = self._body()
            token = usable(proxy.credential())
            if token is None:
                raise Refusal(503, "credential-unavailable")
            scrub = Scrubber(token)
            headers = {k: v for k, v in self.headers.items() if k.lower() not in DROP_REQUEST}
            headers.update({"Host": config.upstream_host, "Authorization": f"Bearer {token}",
                            "Accept-Encoding": "identity", "Content-Length": str(len(body)),
                            "Connection": "close"})
            if config.upstream_host not in config.upstream_allowlist:  # defence in depth
                raise Refusal(502, "upstream-not-allowlisted")
            connection, status, sent, answered = None, 0, 0, False
            try:
                connection = proxy.connect(config.upstream_host, config.upstream_port,
                                           config.upstream_timeout_seconds)
                connection.request(self.command, target, body=body, headers=headers)
                response = connection.getresponse()
                status = response.status
                self.send_response_only(status)
                answered = True
                for name, value in response.getheaders():
                    if name.lower() not in DROP_RESPONSE:
                        self.send_header(name, scrub.text(value))
                self.send_header("Connection", "close")
                self.end_headers()
                while True:
                    chunk = response.read1(CHUNK)
                    if not chunk:
                        break
                    out = scrub.feed(chunk)
                    if out:
                        self.wfile.write(out)
                        self.wfile.flush()
                        sent += len(out)
                rest = scrub.flush()
                self.wfile.write(rest)
                sent += len(rest)
            except (OSError, ValueError, http.client.HTTPException) as error:
                # The error type only: a message could quote a header value.
                with proxy._lock:
                    proxy.counters.upstreamErrors += 1
                proxy.log("upstream-error", errorType=type(error).__name__, afterResponseStarted=answered)
                if not answered:
                    raise Refusal(502, "upstream-error") from None
            finally:
                if connection is not None:
                    connection.close()
                with proxy._lock:
                    proxy.counters.scrubbedOccurrences += scrub.hits
            with proxy._lock:
                proxy.counters.forwarded += 1
            self.close_connection = True
            return status, "", sent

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


def main(argv=None, connect: Connect = tls_connect) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--credential-env", help="environment variable that holds the token")
    parser.add_argument("--keychain-service", help="macOS Keychain generic-password service holding the token")
    parser.add_argument("--keychain-account", help="optional Keychain account of that item")
    parser.add_argument("--max-requests", type=int, default=DEFAULT.max_requests)
    parser.add_argument("--max-seconds", type=int, default=DEFAULT.max_seconds)
    parser.add_argument("--log", help="append JSON log lines to this file instead of stderr")
    args = parser.parse_args(argv)
    try:
        credential = credential_from_args(args)
        config = replace(DEFAULT, max_requests=args.max_requests, max_seconds=args.max_seconds)
        log = open(args.log, "a", encoding="utf-8") if args.log else None
    except (ValueError, OSError) as error:
        print(f"REFUSED: {error}", file=sys.stderr)
        return 2
    try:
        proxy = CredentialProxy(config, credential, connect=connect, log=log)
    except (ValueError, OSError) as error:
        print(f"REFUSED: {error}", file=sys.stderr)
        return 2
    proxy.start()
    try:
        record = proxy.wait()
    except KeyboardInterrupt:
        proxy.stop("interrupted")
        record = proxy.wait(10)
    print(json.dumps(record, sort_keys=True))
    if log:
        log.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
