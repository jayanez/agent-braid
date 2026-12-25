# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-061 T090, the sender half: `view_forward.forward` (REQ-042, REQ-045, REQ-046; SPEC-094 REQ-022).

The envelopes are written by hand, as the ones `hook-check` will build; no host runs. The viewer is this checkout's
`agent-braid view serve` in its own process, with a home and a runtime directory of the test. The other listeners are
plain sockets that keep what they received.
"""
import contextlib
import inspect
import io
import json
import os
import signal
import socket
import stat
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from agent_braid import plugin_notices, view_cli, view_forward
from agent_braid.view_serve import INBOX_BODY_LIMIT, INGEST_TOKEN_NAME, OWNER_TOKEN_PREFIX
from tests.view_http_helpers import JSON, http_request, read_cookie

ROOT = Path(__file__).resolve().parents[1]
LOOPBACK = "127.0.0.1"
SENTINEL = "SENTINEL-forward"
TOKEN = "t" * 43
OWNER = "o" * 43
RESET = object()
SLACK = 1.0  # seconds a loaded machine may add to a deadline before a test calls it missed


def turn_end(session="session-1", **changes):
    return {"v": 1, "handler": "H3", "event": "Stop", "sessionId": session, "branch": "feature/a", **changes}


def question(session="session-1", call="call-1", **changes):
    return {"v": 1, "handler": "H4", "event": "PreToolUse", "sessionId": session, "branch": "feature/a",
            "toolName": "AskUserQuestion", "toolUseId": call, **changes}


def approval(session="session-1", **changes):
    return {"v": 1, "handler": "H5", "event": "PermissionRequest", "sessionId": session, "branch": "feature/a",
            "toolName": "Bash", **changes}


def notification(session="session-1", kind="permission_prompt", **changes):
    return {"v": 1, "handler": "H6", "event": "Notification", "sessionId": session, "branch": "feature/a",
            "notificationType": kind, **changes}


def sized(length):
    """A valid envelope whose body, as it is sent, has exactly `length` bytes."""
    return turn_end(branch="b" * (length - len(json.dumps(turn_end(branch="")))))


class Listener:
    """Something that is not the viewer: keeps every request and answers `answer`, or nothing when it is None."""

    def __init__(self, case, answer=None, *, port=0, drip=None, on_request=None):
        self.requests, self.answer, self.drip, self.on_request = [], answer, drip, on_request
        self.done = threading.Event()
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.socket.bind((LOOPBACK, port))
        self.socket.listen(8)
        self.socket.settimeout(0.05)
        self.port = self.socket.getsockname()[1]
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        case.addCleanup(self.stop)

    def stop(self):
        self.done.set()
        self.thread.join(10)
        self.socket.close()

    def _run(self):
        while not self.done.is_set():
            with contextlib.suppress(OSError):
                connection, _ = self.socket.accept()
                with connection:
                    self._serve(connection)

    def _serve(self, connection):
        connection.settimeout(5)
        data = b""
        while not self._whole(data):
            part = connection.recv(65536)
            if not part:
                break
            data += part
        self.requests.append(data)
        if self.on_request is not None:
            self.on_request()
        if self.answer is RESET:  # closing now sends a reset and not an end
            connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
        elif self.answer is not None and self.drip is None:
            connection.sendall(self.answer)
        elif self.answer is not None:
            for index in range(len(self.answer)):
                if self.done.wait(self.drip):
                    return
                connection.sendall(self.answer[index:index + 1])
        else:  # accept and never answer, until the other side gives up
            while not self.done.is_set():
                connection.settimeout(0.05)
                with contextlib.suppress(TimeoutError):
                    if not connection.recv(1):
                        return

    @staticmethod
    def _whole(data):
        head, end, body = data.partition(b"\r\n\r\n")
        lengths = [line.split(b":")[1] for line in head.lower().split(b"\r\n") if line.startswith(b"content-length:")]
        return bool(end) and len(body) >= int(lengths[0] if lengths else 0)


class ForwardCase(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name).resolve()
        (self.base / "home").mkdir()
        (self.base / "xdg").mkdir(mode=0o700)
        self.agent_home = self.base / "agent-braid-home"
        self.environment = {"HOME": str(self.base / "home"), "XDG_RUNTIME_DIR": str(self.base / "xdg"),
                            "AGENT_BRAID_HOME": str(self.agent_home), "PYTHONDONTWRITEBYTECODE": "1"}
        patch = mock.patch.dict(os.environ, self.environment)
        patch.start()
        self.addCleanup(patch.stop)
        self.runtime = self.base / "xdg" / view_cli.RUNTIME_DIR_NAME
        self.assertEqual(view_cli.default_runtime_dir(), self.runtime)

    def forward(self, envelope, seconds=5.0):
        """The code, after checking that it is a closed one and that nothing was printed."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = view_forward.forward(envelope, time.monotonic() + seconds)
        self.assertIn(code, view_forward.CODES)
        self.assertEqual((out.getvalue(), err.getvalue()), ("", ""))
        return code

    def credentials(self, *ports, token=TOKEN):
        """The files a viewer writes at start: the ingest token and one owner file per port."""
        self.runtime.mkdir(mode=0o700, exist_ok=True)
        for name, value in ((INGEST_TOKEN_NAME, token), *((f"{OWNER_TOKEN_PREFIX}{port}", OWNER) for port in ports)):
            path = self.runtime / name
            path.write_text(value)
            path.chmod(0o600)

    def viewer(self, *options):
        """`agent-braid view serve` in its own process: `(process, port, open url)`."""
        process = subprocess.Popen(
            [sys.executable, "-m", "agent_braid", "view", "serve", "--no-discover", *options], cwd=ROOT,
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

        def stop():
            process.terminate()
            try:
                process.wait(10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(10)
            process.stdout.close()

        self.addCleanup(stop)
        said = []
        for line in process.stdout:
            said.append(line)
            if line.startswith("Open once in a browser: "):
                url = line.split(": ", 1)[1].strip()
                return process, int(url.split("/")[2].rpartition(":")[2]), url
        self.fail(f"the viewer did not start: {''.join(said)}")

    def files(self):
        return {str(path.relative_to(self.base)): (path.lstat().st_mode, path.lstat().st_size, path.lstat().st_mtime_ns)
                for path in self.base.rglob("*")}


class RunningViewerTests(ForwardCase):
    """SC-042 and SC-045 with a running viewer: what is sent, and what the viewer then shows."""

    def setUp(self):
        super().setUp()
        self.process, self.port, url = self.viewer()
        self.cookie = {"Cookie": read_cookie(self.port, url)}
        self.token = (self.runtime / INGEST_TOKEN_NAME).read_text()

    def pending(self):
        status, _, body = http_request(self.port, "GET", "/pending", self.cookie)
        self.assertEqual(status, 200)
        return json.loads(body)

    def test_the_four_handlers_open_their_rows_and_nothing_is_written(self):
        before = self.files()
        for envelope in (question("one", agentId="agent-1"), approval("two"), notification("three"), turn_end("four")):
            self.assertEqual(self.forward(envelope), "sent")
        document = self.pending()
        self.assertEqual([(row["type"], row["state"], row["toolName"], row["branch"]) for row in document["rows"]],
                         [("question", "pending", "AskUserQuestion", "feature/a"), ("approval", "pending", "Bash", "feature/a"),
                          ("attention", "pending", None, "feature/a"), ("turn-ended", "pending", None, "feature/a")])
        self.assertEqual(len({row["sessionId"] for row in document["rows"]}), 4)
        for raw in ("one", "two", "three", "four", "agent-1", "call-1"):
            self.assertNotIn(f'"{raw}"', json.dumps(document))
        self.assertEqual((document["refused"], document["executionAuthorization"]), (0, False))
        self.assertEqual(self.files(), before)

    def test_a_turn_end_and_the_end_of_the_session_reach_the_row_that_was_sent(self):
        self.forward(question("one"))
        self.assertEqual(self.forward(turn_end("one")), "sent")
        self.assertEqual([(row["type"], row["state"]) for row in self.pending()["rows"]],
                         [("question", "unconfirmed"), ("turn-ended", "pending")])
        end = json.dumps({"hook_event_name": "SessionEnd", "session_id": "one"})
        headers = {**JSON, "Authorization": f"Bearer {self.token}"}
        self.assertEqual(http_request(self.port, "POST", "/hook/claude", headers, end)[0], 200)
        self.assertEqual(self.pending()["rows"], [])

    def test_a_worktree_without_a_branch_still_reports(self):
        self.assertEqual(self.forward(turn_end(branch=None)), "sent")
        self.assertEqual([row["branch"] for row in self.pending()["rows"]], [None])

    def test_the_size_bound_is_the_one_of_the_viewer(self):
        self.assertEqual(self.forward(sized(INBOX_BODY_LIMIT)), "sent")
        self.assertEqual(self.forward(sized(INBOX_BODY_LIMIT + 1)), "invalid")
        self.assertEqual(len(self.pending()["rows"]), 1)

    def test_a_token_the_viewer_does_not_know_is_refused_and_not_tried_again(self):
        self.credentials(token="x" * 43)
        self.assertEqual(self.forward(turn_end()), "refused")
        self.assertEqual(self.pending()["rows"], [])

    def test_a_viewer_that_was_stopped_leaves_nobody_to_send_to(self):
        self.process.terminate()
        self.process.wait(10)
        self.assertEqual(self.forward(turn_end()), "no-viewer")


class QuestionTextTests(ForwardCase):
    """REQ-040: no envelope carries text until T095 has recorded its decision, whatever the two switches say."""

    def test_text_is_refused_in_the_four_combinations_of_the_switches(self):
        for options in ((), ("--inbox-text",)):
            process, port, url = self.viewer(*options)
            cookie = {"Cookie": read_cookie(port, url)}
            for source in ("off", "on"):
                with self.subTest(viewer=options, source=source):
                    plugin_notices.store(self.agent_home, plugin_notices.INBOX_TEXT, source)
                    self.assertEqual(self.forward(question(call=source, text=SENTINEL)), "invalid")
                    self.assertEqual(self.forward(question(call=source)), "sent")
                    body = http_request(port, "GET", "/pending", cookie)[2].decode()
                    self.assertEqual(json.loads(body)["questionText"], bool(options))
                    self.assertNotIn(SENTINEL, body)
                    self.assertNotIn('"text"', body)
            process.terminate()
            process.wait(10)

    def test_text_never_reaches_a_socket_not_even_an_empty_one(self):
        listener = Listener(self, b"HTTP/1.0 204 No Content\r\n\r\n")
        self.credentials(listener.port)
        for text in (SENTINEL, "", None, [SENTINEL]):
            with self.subTest(text=text):
                self.assertEqual(self.forward(question(text=text)), "invalid")
        self.assertEqual(listener.requests, [])


class NothingToSendTests(ForwardCase):
    """Every case in which no connection may be opened."""

    def assert_silent(self, code, envelope=None, seconds=5.0):
        before = self.files()
        with mock.patch.object(view_forward.socket, "socket", side_effect=AssertionError("a socket was opened")) as opened:
            self.assertEqual(self.forward(turn_end() if envelope is None else envelope, seconds), code)
        opened.assert_not_called()
        self.assertEqual(self.files(), before)

    def test_no_viewer(self):
        self.assert_silent("no-viewer")
        self.runtime.mkdir(mode=0o700)
        self.assert_silent("no-viewer")
        self.credentials()  # the ingest token stays when a viewer stops
        self.assert_silent("no-viewer")

    def test_more_than_one_owner_file_stops(self):
        self.credentials(40001, 40002)
        self.assert_silent("several-viewers")

    def test_a_name_that_is_not_an_owner_file_of_a_port_names_no_viewer(self):
        for name in ("0", "65536", "080", "-1", "192.0.2.1", "192.0.2.1:80", "1a", "", "٣٣٣٣", "99999999999"):
            with self.subTest(name=name):
                self.credentials(name)
                self.assert_silent("no-viewer")
                (self.runtime / f"{OWNER_TOKEN_PREFIX}{name}").unlink()

    def test_an_owner_file_that_is_not_safe_names_no_viewer(self):
        self.credentials(40001)
        path = self.runtime / f"{OWNER_TOKEN_PREFIX}40001"
        path.chmod(0o644)
        self.assert_silent("no-viewer")
        path.rename(self.base / "elsewhere")
        (self.base / "elsewhere").chmod(0o600)
        path.symlink_to(self.base / "elsewhere")
        self.assert_silent("no-viewer")
        path.unlink()
        os.mkfifo(path, 0o600)
        self.assert_silent("no-viewer")

    def test_a_runtime_directory_that_is_not_private_is_not_used(self):
        self.credentials(40001)
        self.runtime.chmod(0o755)
        self.assert_silent("no-viewer")
        self.runtime.chmod(0o700)
        moved = self.runtime.rename(self.base / "moved")
        self.runtime.symlink_to(moved)
        self.assert_silent("no-viewer")

    def test_a_missing_or_loose_token(self):
        self.credentials(40001)
        path = self.runtime / INGEST_TOKEN_NAME
        path.chmod(0o644)
        self.assert_silent("no-token")
        path.unlink()
        self.assert_silent("no-token")

    def test_anything_but_the_reduced_envelope(self):
        self.credentials(40001)
        raw = {"hook_event_name": "PreToolUse", "session_id": "s", "cwd": f"/{SENTINEL}", "tool_input": {"x": SENTINEL}}
        for envelope in (raw, {}, [], "text", 7, object(), turn_end(cwd=f"/{SENTINEL}"), approval(message=SENTINEL),
                         notification(title=SENTINEL), approval(toolUseId="call-1"), question(tool_input={}),
                         turn_end(at=1), turn_end(v=2), turn_end(event="PreToolUse"), approval(toolName=f"/{SENTINEL}"),
                         turn_end(sessionId=None), notification(kind="auth_success"), turn_end(branch={"x": 1})):
            with self.subTest(envelope=str(envelope)[:80]):
                self.assert_silent("invalid", envelope)

    def test_an_oversize_envelope(self):
        self.credentials(40001)
        self.assert_silent("invalid", sized(INBOX_BODY_LIMIT + 1))
        self.assert_silent("invalid", sized(1024 * 1024))

    def test_a_deadline_that_has_passed(self):
        self.credentials(40001)
        with mock.patch.object(view_forward.socket.socket, "connect", side_effect=AssertionError) as connect:
            self.assertEqual(self.forward(turn_end(), 0), "timeout")
            self.assertEqual(self.forward(turn_end(), -60), "timeout")
        connect.assert_not_called()

    def test_it_never_raises(self):
        self.credentials(40001)
        for deadline in (None, "soon", float("nan"), float("inf"), object()):
            with self.subTest(deadline=deadline):
                self.assertEqual(view_forward.forward(turn_end(), deadline), "internal")
        with mock.patch.object(view_forward, "default_runtime_dir", side_effect=RuntimeError(TOKEN)):
            self.assertEqual(self.forward(turn_end()), "internal")


class OtherListenerTests(ForwardCase):
    """What happens when the port of the owner file is not served by a viewer that answers."""

    def timed(self, seconds):
        start = time.monotonic()
        code = self.forward(turn_end(), seconds)
        return code, time.monotonic() - start

    def test_a_dead_port(self):
        with socket.socket() as probe:
            probe.bind((LOOPBACK, 0))
            port = probe.getsockname()[1]
        self.credentials(port)
        code, elapsed = self.timed(5)
        self.assertEqual(code, "unreachable")
        self.assertLess(elapsed, 5)

    def test_a_listener_that_never_answers_is_left_at_the_deadline(self):
        listener = Listener(self)
        self.credentials(listener.port)
        code, elapsed = self.timed(0.4)
        self.assertEqual(code, "timeout")
        self.assertGreaterEqual(elapsed, 0.35)
        self.assertLess(elapsed, 0.4 + SLACK)
        self.assertEqual(len(listener.requests), 1)

    def test_an_answer_that_arrives_byte_by_byte_does_not_move_the_deadline(self):
        listener = Listener(self, b"HTTP/1.0 204 No Content\r\n\r\n", drip=1.9)
        self.credentials(listener.port)
        code, elapsed = self.timed(2)
        self.assertEqual(code, "timeout")
        self.assertLess(elapsed, 2 + SLACK)  # a limit per read would end at the second byte, after 3.8 s

    def test_a_connection_that_breaks_after_it_was_opened(self):
        listener = Listener(self, RESET)
        self.credentials(listener.port)
        self.assertEqual(self.forward(turn_end()), "refused")
        self.assertEqual(len(listener.requests), 1)

    def test_one_request_whatever_the_answer_and_no_redirect_or_proxy(self):
        elsewhere = Listener(self, b"HTTP/1.0 204 No Content\r\n\r\n")
        url = f"http://{LOOPBACK}:{elsewhere.port}"
        proxies = {name: url for name in ("http_proxy", "HTTP_PROXY", "all_proxy", "ALL_PROXY", "https_proxy")}
        for answer in (b"HTTP/1.1 307 Temporary Redirect\r\nLocation: %s/hook/pending\r\n\r\n" % url.encode(),
                       b"HTTP/1.0 302 Found\r\nLocation: %s\r\n\r\n" % url.encode(), b"HTTP/1.0 503 Busy\r\n\r\n",
                       b"HTTP/1.0 200 OK\r\n\r\n", b"HTTP/1.0 2045\r\n\r\n", b"SSH-2.0-x 204\r\n", b"HTTP", b""):
            with self.subTest(answer=answer[:24]), mock.patch.dict(os.environ, {**proxies, "NO_PROXY": "", "no_proxy": ""}):
                listener = Listener(self, answer)
                self.credentials(listener.port)
                self.assertEqual(self.forward(turn_end()), "refused")
                self.assertEqual(len(listener.requests), 1)
                (self.runtime / f"{OWNER_TOKEN_PREFIX}{listener.port}").unlink()
        self.assertEqual(elsewhere.requests, [])

    def test_every_connection_goes_to_127_0_0_1(self):
        self.assertEqual(list(inspect.signature(view_forward.forward).parameters), ["envelope", "deadline"])
        listener = Listener(self, b"HTTP/1.0 204 No Content\r\n\r\n")
        self.credentials(listener.port)
        opened = []

        class Recorder(socket.socket):
            def connect(self, address):
                opened.append((self.family, address))
                return super().connect(address)

        with mock.patch.object(view_forward.socket, "socket", Recorder), \
                mock.patch.object(socket, "getaddrinfo", side_effect=AssertionError("a name was resolved")):
            self.assertEqual(self.forward(turn_end()), "sent")
        self.assertEqual(opened, [(socket.AF_INET, (LOOPBACK, listener.port))])


class StaleOwnerFileTests(ForwardCase):
    """The open case of T095: a viewer that was killed leaves its owner file, and another process takes its port.

    These tests do not say that this is acceptable. They fix what such a process receives today.
    """

    def test_what_a_foreign_listener_on_the_port_of_a_killed_viewer_receives(self):
        process, port, _ = self.viewer()
        token = (self.runtime / INGEST_TOKEN_NAME).read_text()
        owner = (self.runtime / f"{OWNER_TOKEN_PREFIX}{port}").read_text()
        process.send_signal(signal.SIGKILL)
        process.wait(10)
        self.assertTrue((self.runtime / f"{OWNER_TOKEN_PREFIX}{port}").exists())
        listener = Listener(self, b"HTTP/1.0 204 No Content\r\n\r\n", port=port)

        sent = [question("one", agentId="agent-1"), approval("two"), notification("three"), turn_end("four")]
        for envelope in sent:
            self.assertEqual(self.forward(envelope), "sent")  # nothing tells it apart from a viewer
        self.assertEqual(self.forward(question(text=SENTINEL)), "invalid")

        self.assertEqual(len(listener.requests), len(sent))
        for request, envelope in zip(listener.requests, sent):
            head, _, body = request.partition(b"\r\n\r\n")
            line, *headers = head.decode("ascii").split("\r\n")
            self.assertEqual(line, "POST /hook/pending HTTP/1.0")
            self.assertEqual(dict(header.split(": ", 1) for header in headers), {
                "Host": f"{LOOPBACK}:{port}", "Authorization": f"Bearer {token}", "Content-Type": "application/json",
                "Content-Length": str(len(body))})
            self.assertEqual(json.loads(body), envelope)  # the identifiers of the host, not yet salted
            for absent in (owner, SENTINEL, str(self.base)):
                self.assertNotIn(absent, request.decode("ascii"))

        # The credential outlives the viewer that wrote it: the next one takes it, for ingest and for nothing else.
        _, following, url = self.viewer()
        bearer = {**JSON, "Authorization": f"Bearer {token}"}
        self.assertEqual(http_request(following, "POST", "/hook/pending", bearer, json.dumps(turn_end("forged")))[0], 204)
        self.assertEqual(http_request(following, "GET", "/pending", bearer)[0], 404)
        self.assertEqual(http_request(following, "POST", "/v1/open-code", bearer, "")[0], 404)
        # And with two owner files the sender stops: the new viewer gets nothing until the old file is gone.
        self.assertEqual(self.forward(turn_end()), "several-viewers")
        (self.runtime / f"{OWNER_TOKEN_PREFIX}{port}").unlink()
        self.assertEqual(self.forward(turn_end()), "sent")
        self.assertEqual(len(listener.requests), len(sent))


class CredentialTests(ForwardCase):
    """REQ-046 / SC-046, SPEC-094 REQ-022: the token is read from its file and leaves only in the request."""

    CHILD = ("import json, os, sys, time\n"
             "from agent_braid.view_forward import forward\n"
             "code = forward(json.loads(sys.stdin.read()), time.monotonic() + float(sys.argv[1]))\n"
             "with open(sys.argv[2]) as stream:\n"
             "    token = stream.read()\n"
             "print(json.dumps([code, token in repr(dict(os.environ)), token in repr(sys.argv)]))\n")

    def child(self, seconds):
        return subprocess.Popen([sys.executable, "-X", "dev", "-c", self.CHILD, str(seconds),
                                 str(self.runtime / INGEST_TOKEN_NAME)], cwd=ROOT, text=True, stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def test_a_process_that_sends_shows_the_token_nowhere(self):
        listing = []

        def look():
            shown = subprocess.run(["ps", "-ww", "-o", "args=", "-p", str(process.pid)], capture_output=True, text=True)
            environment = Path(f"/proc/{process.pid}/environ")
            listing.append((shown.returncode, shown.stdout, environment.read_bytes() if environment.exists() else b""))

        listener = Listener(self, on_request=look)
        secret = "credential-" + "Z" * 32
        self.credentials(listener.port, token=secret)
        process = self.child(3)
        out, err = process.communicate(json.dumps(approval(SENTINEL)), timeout=30)
        self.assertEqual((json.loads(out), err, process.returncode), (["timeout", False, False], "", 0))
        ((status, arguments, environment),) = listing  # taken while the request was open
        self.assertEqual(status, 0)
        self.assertIn(INGEST_TOKEN_NAME, arguments)  # the listing is of the right process
        for shown in (arguments, environment.decode("utf-8", "replace"), out, err):
            self.assertNotIn(secret, shown)
            self.assertNotIn(SENTINEL, shown)
        self.assertIn(secret.encode(), listener.requests[0])
        holding = [path for path in self.base.rglob("*") if stat.S_ISREG(path.lstat().st_mode)
                   and secret.encode() in path.read_bytes()]
        self.assertEqual(holding, [self.runtime / INGEST_TOKEN_NAME])

    def test_the_output_of_the_viewer_never_holds_the_token_or_an_identifier(self):
        process, _, _ = self.viewer()
        token = (self.runtime / INGEST_TOKEN_NAME).read_text()
        self.assertEqual(self.forward(approval(SENTINEL)), "sent")
        process.terminate()
        rest = process.stdout.read()
        self.assertNotIn(token, rest)
        self.assertNotIn(SENTINEL, rest)


if __name__ == "__main__":
    unittest.main()
