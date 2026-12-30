# SPDX-License-Identifier: AGPL-3.0-only
"""Small HTTP client helpers shared by the activity-viewer tests (SPEC-061 T047)."""
import contextlib
import http.client
import os
import re
import signal
import socket
from urllib.parse import urlsplit

from agent_braid.view_serve import PRIVATE_ROUTES, SOCKET_PREFIX, _working_in

JSON = {"Content-Type": "application/json"}


def not_ignored(case, *signals):
    """Give each signal its default action during the test when the caller ignores it (`nohup`, a shell job)."""
    for signum in signals:
        if signal.getsignal(signum) == signal.SIG_IGN:
            case.addCleanup(signal.signal, signum, signal.signal(signum, signal.SIG_DFL))


@contextlib.contextmanager
def working_in(path):
    """A temporary directory of macOS is longer than the path of a socket may be, so the tests use the name alone too."""
    directory = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        with _working_in(directory):
            yield
    finally:
        os.close(directory)


def private_connection(runtime, port, timeout=5):
    """A connection to the private socket of the viewer on `port` with this runtime directory."""
    connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    connection.settimeout(timeout)
    try:
        with working_in(runtime):
            connection.connect(f"{SOCKET_PREFIX}{port}")
    except BaseException:
        connection.close()
        raise
    return connection


def http_request(port, method, path, headers=None, body=None, host=None, runtime=None):
    """One request to the viewer: `(status, response, body)`. With `runtime`, one for a private route takes the private socket.

    The `Host` header defaults to the server's own `127.0.0.1:<port>`; pass `host` for another spelling.
    """
    headers = dict(headers or {})
    headers.setdefault("Host", host or f"127.0.0.1:{port}")
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    if runtime is not None and path in PRIVATE_ROUTES:
        connection.sock = private_connection(runtime, port)
    try:
        with contextlib.suppress(BrokenPipeError):  # a refusal does not read the body, and a socket file has no buffer that hides it
            connection.request(method, path, body=body, headers=headers)
        response = connection.getresponse()
        return response.status, response, response.read()
    finally:
        connection.close()


def read_headers(port, open_url):
    """Spend the one-time open URL and return what its page sends: the read cookie and the view key."""
    target = urlsplit(open_url)
    status, response, page = http_request(port, "GET", f"{target.path}?{target.query}")
    if status != 200:
        raise AssertionError(f"the open URL answered {status}, not 200")
    (key,) = re.findall(rb'<meta name="view-key" content="([\w-]{43})">', page)
    return {"Cookie": response.getheader("Set-Cookie").split(";")[0], "Agent-Braid-View-Key": key.decode()}


def read_cookie(port, open_url):
    """Spend the one-time open URL and return the `name=value` read cookie alone, as another local web server can get it."""
    return read_headers(port, open_url)["Cookie"]
