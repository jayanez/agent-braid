# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-061 T090, the sender half: `view_forward.forward` (REQ-042, REQ-045, REQ-046; SPEC-094 REQ-022).

The envelopes are written by hand, as the ones `hook-check` will build; no host runs. The viewer is this checkout's
`agent-braid view serve` in its own process, with a home and a runtime directory of the test. The other listeners are
plain sockets that keep what they received: one in the place of the private socket, or one on a port of 127.0.0.1.
"""
import contextlib
import errno
import fcntl
import inspect
import io
import itertools
import json
import os
import shutil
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

from agent_braid import cli, plugin_notices, view_cli, view_forward, view_serve
from agent_braid.view_serve import (
    INBOX_BODY_LIMIT, INGEST_TOKEN_NAME, OWNER_FILE_MARK, OWNER_TOKEN_PREFIX, SHOWS_TEXT_MARK, SOCKET_PREFIX,
)
from agent_braid.view_store import LoomStore
from tests.view_http_helpers import JSON, http_request, not_ignored, private_connection, read_headers, working_in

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
    """Something that is not the viewer: keeps every request and answers `answer`, or nothing when it is None.

    Without a `port` it has the place of a private socket in the runtime directory of the case. With one it is on that port
    of 127.0.0.1, as a program of another user can be.
    """

    PORTS = itertools.count(40001)  # only names here

    def __init__(self, case, answer=None, *, port=None, drip=None, on_request=None):
        self.requests, self.answer, self.drip, self.on_request = [], answer, drip, on_request
        self.done = threading.Event()
        if port is None:
            self.port = next(self.PORTS)
            case.runtime.mkdir(mode=0o700, exist_ok=True)
            self.socket = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            with working_in(case.runtime):
                self.socket.bind(f"{SOCKET_PREFIX}{self.port}")
        else:
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.socket.bind((LOOPBACK, port))
            self.port = self.socket.getsockname()[1]
        self.socket.listen(8)
        self.socket.settimeout(0.05)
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
            with contextlib.suppress(BrokenPipeError):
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

    def credentials(self, *ports, locked=True, mark=OWNER_FILE_MARK):
        """The files a viewer writes at start: the ingest token and one owner file per port, locked while it runs."""
        self.runtime.mkdir(mode=0o700, exist_ok=True)
        for name, value in ((INGEST_TOKEN_NAME, TOKEN),
                            *((f"{OWNER_TOKEN_PREFIX}{port}", OWNER + mark) for port in ports)):
            path = self.runtime / name
            path.write_text(value)
            path.chmod(0o600)
            if locked and name != INGEST_TOKEN_NAME:
                descriptor = os.open(path, os.O_RDONLY)
                self.addCleanup(os.close, descriptor)
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def sockets(self):
        return sorted(int(path.name.removeprefix(SOCKET_PREFIX)) for path in self.runtime.glob(f"{SOCKET_PREFIX}*")
                      if path.name != INGEST_TOKEN_NAME)

    def owner_files(self):
        return sorted(int(path.name.removeprefix(OWNER_TOKEN_PREFIX)) for path in self.runtime.glob(f"{OWNER_TOKEN_PREFIX}*"))

    def ingest_token(self):
        return (self.runtime / INGEST_TOKEN_NAME).read_text()

    def open_link(self, *options):
        return self.command("open", *options)

    def command(self, *arguments):
        """`agent-braid view ...`: `(exit code, standard output, standard error)`."""
        done = subprocess.run([sys.executable, "-m", "agent_braid", "view", *arguments], cwd=ROOT,
                              capture_output=True, text=True, timeout=30)
        return done.returncode, done.stdout, done.stderr

    def viewer(self, *options, prefix=()):
        """`agent-braid view serve` in its own process: `(process, port, open url)`."""
        return self.started(self.start_viewer(*options, prefix=prefix))

    def start_viewer(self, *options, prefix=()):
        process = subprocess.Popen(
            [*prefix, sys.executable, "-m", "agent_braid", "view", "serve", "--no-discover", *options], cwd=ROOT,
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
        return process

    def started(self, process):
        """Wait for the start text of a viewer: `(process, port, open url)`."""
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
        self.cookie = read_headers(self.port, url)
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
        self.assertEqual(http_request(self.port, "POST", "/hook/claude", headers, end, runtime=self.runtime)[0], 200)
        self.assertEqual(self.pending()["rows"], [])

    def test_a_worktree_without_a_branch_still_reports(self):
        self.assertEqual(self.forward(turn_end(branch=None)), "sent")
        self.assertEqual([row["branch"] for row in self.pending()["rows"]], [None])

    def test_the_size_bound_is_the_one_of_the_viewer(self):
        self.assertEqual(self.forward(sized(INBOX_BODY_LIMIT)), "sent")
        self.assertEqual(self.forward(sized(INBOX_BODY_LIMIT + 1)), "invalid")
        self.assertEqual(len(self.pending()["rows"]), 1)

    def test_a_token_the_viewer_does_not_know_is_refused_and_not_tried_again(self):
        (self.runtime / INGEST_TOKEN_NAME).write_text("x" * 43)
        self.assertEqual(self.forward(turn_end()), "refused")
        self.assertEqual(self.pending()["rows"], [])

    def test_everything_that_agent_braid_sends_arrives_while_the_port_is_full(self):
        """Finding I2: any user can hold every connection of the port, and none of the private socket."""
        held = [socket.create_connection((LOOPBACK, self.port), 5) for _ in range(view_serve.MAX_CONNECTIONS)]
        try:
            deadline = time.monotonic() + 5
            while http_request(self.port, "GET", "/pending", self.cookie)[0] != 503 and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertEqual(http_request(self.port, "GET", "/pending", self.cookie)[0], 503)
            self.assertEqual([self.forward(turn_end(f"s{index}")) for index in range(5)], ["sent"] * 5)
            self.assertEqual(self.open_link()[0], 0)
            _, out, _ = self.command("env", "--host", "claude", "--port", str(self.port))
            hook = json.loads("".join(line for line in out.splitlines(True) if not line.startswith("#")))["hooks"]["SessionEnd"]
            subprocess.run(["/bin/sh", "-c", hook[0]["hooks"][0]["command"]], timeout=20,
                           input=b'{"hook_event_name": "SessionEnd", "session_id": "s0"}')
        finally:
            for connection in held:
                connection.close()
        deadline = time.monotonic() + 5
        while http_request(self.port, "GET", "/pending", self.cookie)[0] != 200 and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertEqual(len(self.pending()["rows"]), 4)  # and the hook of the viewer removed the fifth

    def test_the_private_socket_has_a_limit_of_its_own_and_the_page_goes_on(self):
        held = [private_connection(self.runtime, self.port) for _ in range(view_serve.MAX_CONNECTIONS)]
        try:
            deadline = time.monotonic() + 5
            while self.forward(turn_end()) != "refused" and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertEqual(self.forward(turn_end()), "refused")
            self.assertEqual(http_request(self.port, "GET", "/pending", self.cookie)[0], 200)
        finally:
            for connection in held:
                connection.close()

    def test_a_viewer_that_was_stopped_leaves_nobody_to_send_to(self):
        self.process.terminate()
        self.process.wait(10)
        self.assertEqual(self.forward(turn_end()), "no-viewer")


class QuestionTextTests(ForwardCase):
    """REQ-040: a text leaves the hook only for a viewer that says, in its locked owner file, that it shows it."""

    ACCEPT = b"HTTP/1.0 204 No Content\r\n\r\n"

    def test_the_viewer_shows_a_text_only_with_its_switch(self):
        for options in ((), ("--inbox-text",)):
            with self.subTest(viewer=options):
                process, port, url = self.viewer(*options)
                self.assertEqual(self.forward(question(text=SENTINEL)), "sent")
                body = http_request(port, "GET", "/pending", read_headers(port, url))[2].decode()
                self.assertEqual([row.get("text") for row in json.loads(body)["rows"]], [SENTINEL if options else None])
                self.assertEqual(SENTINEL in body, bool(options))
                process.terminate()
                process.wait(10)

    def test_the_longest_texts_fit(self):
        _, port, url = self.viewer("--inbox-text")
        for index, (text, kept) in enumerate((("\U0001f9f5" * 2000, True), ('"' * 2000, True), ("\x01" * 2000, False),
                                              ("a\ud800b", True))):
            with self.subTest(text=text[:3]):
                self.assertEqual(self.forward(question(f"s{index}", branch="\U0001f9f5" * 256, text=text)), "sent")
        rows = json.loads(http_request(port, "GET", "/pending", read_headers(port, url))[2])["rows"]
        self.assertEqual([row.get("text") for row in rows], ["\U0001f9f5" * 2000, '"' * 2000, None, "a?b"])
        self.assertTrue(rows[2]["textNotKept"])

    def test_the_text_leaves_only_for_a_viewer_that_shows_it(self):
        for mark, shown in ((OWNER_FILE_MARK, False), (OWNER_FILE_MARK + SHOWS_TEXT_MARK, True)):
            with self.subTest(shown=shown):
                listener = Listener(self, self.ACCEPT)
                self.credentials(listener.port, mark=mark)
                self.assertEqual(self.forward(question(text=SENTINEL)), "sent")
                (received,) = listener.requests
                self.assertEqual(json.loads(received.partition(b"\r\n\r\n")[2]), question(text=SENTINEL) if shown else question())
                self.assertNotIn(OWNER.encode(), received)
                shutil.rmtree(self.runtime)

    def test_a_program_with_the_port_gets_no_text_and_nothing_to_relay(self):
        """What the proof of the viewer was for: a dying viewer whose port somebody takes, and a relay to a live one (I1, I7).

        The program has the port here, and in the second case the live viewer runs too, as beside a container."""
        process, port, _ = self.viewer("--inbox-text")
        process.kill()
        process.wait(10)
        listener = Listener(self, self.ACCEPT, port=port)
        self.assertEqual(self.forward(question(text=SENTINEL)), "no-viewer")
        self.viewer("--inbox-text")
        connect, reached = socket.socket.connect, []

        def led_away(connection, address):  # every network connection of the sender would end at the listener
            if connection.family != socket.AF_UNIX:
                reached.append(address)
                address = (LOOPBACK, port)
            return connect(connection, address)

        with mock.patch.object(socket.socket, "connect", led_away):
            self.assertEqual(self.forward(question(text=SENTINEL)), "sent")
        self.assertEqual((reached, listener.requests), ([], []))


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

    def test_an_owner_file_that_no_process_holds_names_no_viewer(self):
        self.credentials(40001, 40002, locked=False)
        self.assert_silent("no-viewer")

    def test_a_locked_file_without_the_mark_names_no_viewer(self):
        for mark in ("", "\n", OWNER_FILE_MARK + "x", OWNER_FILE_MARK.upper(), SHOWS_TEXT_MARK, OWNER_FILE_MARK + SHOWS_TEXT_MARK * 2,
                     OWNER_FILE_MARK + SHOWS_TEXT_MARK + "x" * 200):
            with self.subTest(mark=mark):
                self.credentials(40001, mark=mark)
                self.assert_silent("no-viewer")
                (self.runtime / f"{OWNER_TOKEN_PREFIX}40001").unlink()

    def test_a_shared_lock_of_another_reader_does_not_look_like_a_viewer(self):
        self.credentials(40001, locked=False)
        with open(self.runtime / f"{OWNER_TOKEN_PREFIX}40001") as reader:
            fcntl.flock(reader, fcntl.LOCK_SH)
            self.assert_silent("no-viewer")

    def test_a_system_that_cannot_say_who_holds_the_file_names_no_viewer(self):
        self.credentials(40001)
        with mock.patch.object(view_serve.fcntl, "flock", side_effect=OSError(errno.ENOLCK, "no locks")):
            self.assert_silent("no-viewer")

    def test_more_than_one_running_viewer_stops(self):
        self.credentials(40001, 40002)
        self.assert_silent("several-viewers")

    def test_a_start_is_refused_where_a_lock_excludes_nobody(self):
        with mock.patch.object(view_serve.fcntl, "flock"), self.assertRaisesRegex(view_serve.ServeError, "local disk"):
            self.own_viewer()
        self.assertEqual(self.owner_files(), [])

    def test_a_signal_while_the_owner_file_is_written_leaves_no_viewer_without_a_port(self):
        write, seen = os.write, []

        def interrupted(descriptor, data):
            if data.endswith(OWNER_FILE_MARK.encode()):
                seen.append(descriptor)
                raise KeyboardInterrupt
            return write(descriptor, data)

        with mock.patch.object(view_serve.os, "write", interrupted), self.assertRaises(KeyboardInterrupt):
            self.own_viewer()
        self.assertEqual(self.owner_files(), [])
        with self.assertRaises(OSError):
            os.fstat(seen[0])  # the lock went with it

    def own_viewer(self):
        """A viewer in this process that is not served; it is closed when the test ends."""
        server = view_serve.ViewServer(LoomStore(), self.runtime)
        self.addCleanup(server.server_close)
        return server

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
    """What happens when the private socket of a held owner file is not served by a viewer that answers."""

    def timed(self, seconds):
        start = time.monotonic()
        code = self.forward(turn_end(), seconds)
        return code, time.monotonic() - start

    def test_a_running_viewer_without_a_private_socket_is_of_an_earlier_version(self):
        """And its port gets nothing, although the viewer of 0.1.0-alpha.10 would take it there."""
        earlier = Listener(self, b"HTTP/1.0 204 No Content\r\n\r\n", port=0)
        self.credentials(earlier.port)
        code, elapsed = self.timed(5)
        self.assertEqual(code, "unreachable")
        self.assertLess(elapsed, 5)
        code, out, err = self.open_link()
        self.assertEqual((code, out), (2, ""))
        self.assertIn("started again", err)
        self.assertEqual(earlier.requests, [])

    def test_something_else_in_the_place_of_the_socket_gets_nothing(self):
        self.credentials(40001)
        path = self.runtime / f"{SOCKET_PREFIX}40001"
        for make, remove in ((lambda: path.write_text(""), path.unlink), (path.mkdir, path.rmdir), (lambda: os.mkfifo(path), path.unlink),
                             (lambda: path.symlink_to(self.base / "gone"), path.unlink)):
            make()
            before = self.files()
            self.assertEqual(self.timed(5)[0], "unreachable")
            self.assertEqual(self.files(), before)
            remove()

    def test_a_listener_that_never_answers_is_left_at_the_deadline(self):
        listener = Listener(self)
        self.credentials(listener.port)
        code, elapsed = self.timed(0.4)
        self.assertEqual(code, "timeout")
        self.assertGreaterEqual(elapsed, 0.35)
        self.assertLess(elapsed, 0.4 + SLACK)
        self.assertEqual(len(listener.requests), 1)

    def full(self):
        """A private socket that listens and accepts nothing, with a full queue: `(socket, the connections in it)`."""
        self.credentials(40001)
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.addCleanup(server.close)
        with working_in(self.runtime):
            server.bind(f"{SOCKET_PREFIX}40001")
        server.listen(1)
        held = []
        with contextlib.suppress(BlockingIOError, ConnectionRefusedError):  # Linux says the first, macOS the second
            while len(held) < 50:
                held.append(private_connection(self.runtime, 40001))
                self.addCleanup(held[-1].close)
        self.assertLess(len(held), 50)
        return server, held

    def test_a_full_queue_is_waited_for(self):
        """A connection to a port waits in that case; one to a socket file fails at once."""
        server, held = self.full()
        received = []

        def accept():
            time.sleep(0.3)
            for _ in held:
                server.accept()[0].close()
            connection, _ = server.accept()
            with connection:
                received.append(connection.recv(65536))
                connection.sendall(b"HTTP/1.0 204 No Content\r\n\r\n")

        thread = threading.Thread(target=accept, daemon=True)
        thread.start()
        code, elapsed = self.timed(5)
        thread.join(10)
        self.assertEqual((code, len(received)), ("sent", 1))
        self.assertGreaterEqual(elapsed, 0.25)

    def test_a_queue_that_stays_full_is_left_at_the_deadline(self):
        self.full()
        before = os.getcwd()
        code, elapsed = self.timed(0.4)
        self.assertEqual(code, "timeout")
        self.assertGreaterEqual(elapsed, 0.35)
        self.assertLess(elapsed, 0.4 + SLACK)
        self.assertEqual(os.getcwd(), before)

    def test_a_viewer_that_ends_while_its_queue_is_full_is_not_waited_for(self):
        self.full()
        with mock.patch.object(view_serve.OwnerFile, "locked", side_effect=[True, False]):
            code, elapsed = self.timed(5)
        self.assertEqual(code, "no-viewer")
        self.assertLess(elapsed, 5)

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
        elsewhere = Listener(self, b"HTTP/1.0 204 No Content\r\n\r\n", port=0)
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

    def test_no_network_connection_is_opened(self):
        """The audit hook sees every connection and every name lookup of the process, whatever code makes it."""
        self.assertEqual(list(inspect.signature(view_forward.forward).parameters), ["envelope", "deadline"])
        self.viewer("--inbox-text")
        code = ("import json, sys, time\n"
                "seen = []\n"
                "sys.addaudithook(lambda event, args: seen.append([event, repr(args[1:])]) if event.startswith('socket.') else None)\n"
                "from agent_braid import cli\n"
                "from agent_braid.view_forward import forward\n"
                "code = forward(json.loads(sys.argv[1]), time.monotonic() + 5) if sys.argv[1:] else cli.main(['view', 'open'])\n"
                "print(json.dumps([code, seen]))\n")
        for arguments, expected in (([json.dumps(question(text=SENTINEL))], "sent"), ([], 0)):
            with self.subTest(sends=bool(arguments)):
                done = subprocess.run([sys.executable, "-c", code, *arguments], cwd=ROOT, capture_output=True, text=True, timeout=30)
                result, seen = json.loads(done.stdout.splitlines()[-1])
                self.assertEqual(result, expected, done.stderr)
                self.assertEqual([event for event, _ in seen], ["socket.__new__", "socket.connect"])
                (_, made), (_, address) = seen
                self.assertTrue(made.startswith(f"({int(socket.AF_UNIX)}, ") or "AF_UNIX" in made, made)
                self.assertRegex(address, rf"\A\('{SOCKET_PREFIX}[0-9]+',\)\Z")


class PrivateSocketTests(ForwardCase):
    """Who can reach the private socket, and what is left of it."""

    def refused_start(self, port):
        code, out, err = self.command("serve", "--no-discover", "--port", str(port))
        self.assertEqual((code, out), (2, ""))
        self.assertEqual(self.owner_files(), [])
        socket.create_server((LOOPBACK, port)).close()  # and the port is free again
        return err

    def free_port(self):
        with socket.create_server((LOOPBACK, 0)) as probe:
            return probe.getsockname()[1]

    def test_it_is_private_and_goes_with_a_clean_stop(self):
        process, port, _ = self.viewer()
        info = (self.runtime / f"{SOCKET_PREFIX}{port}").lstat()
        self.assertTrue(stat.S_ISSOCK(info.st_mode))
        self.assertEqual((stat.S_IMODE(info.st_mode), info.st_uid), (0o600, os.getuid()))
        self.assertEqual((stat.S_IMODE(self.runtime.stat().st_mode), self.runtime.stat().st_uid), (0o700, os.getuid()))
        process.terminate()
        process.wait(10)
        self.assertEqual((self.sockets(), self.owner_files()), ([], []))

    def test_the_socket_of_a_killed_viewer_refuses_and_the_next_start_removes_it(self):
        for same in (False, True):
            with self.subTest(same_port=same):
                process, port, _ = self.viewer()
                process.kill()
                process.wait(10)
                self.assertEqual(self.sockets(), [port])
                self.assertRaises(ConnectionRefusedError, private_connection, self.runtime, port)
                process, following, _ = self.viewer(*(("--port", str(port)) if same else ()))
                self.assertEqual(self.sockets(), [following])
                self.assertEqual(self.forward(turn_end()), "sent")
                process.terminate()
                process.wait(10)

    def test_a_socket_without_an_owner_file_does_not_stop_a_start(self):
        """A start that was killed half way leaves that."""
        port = self.free_port()
        self.runtime.mkdir(mode=0o700)
        with socket.socket(socket.AF_UNIX) as left, working_in(self.runtime):
            left.bind(f"{SOCKET_PREFIX}{port}")
        self.viewer("--port", str(port))
        self.assertEqual(self.forward(turn_end()), "sent")

    def test_another_file_in_its_place_stops_the_start_and_stays(self):
        port, elsewhere = self.free_port(), self.base / "elsewhere"
        self.runtime.mkdir(mode=0o700)
        path = self.runtime / f"{SOCKET_PREFIX}{port}"
        elsewhere.write_text("mine")
        for make, remove in ((lambda: path.write_text("mine"), path.unlink), (lambda: path.symlink_to(elsewhere), path.unlink),
                             (lambda: path.symlink_to(self.base / "gone"), path.unlink), (path.mkdir, path.rmdir),
                             (lambda: os.mkfifo(path), path.unlink)):
            make()
            before = path.lstat()
            self.assertIn("cannot make the private socket", self.refused_start(port))
            self.assertEqual((path.lstat().st_ino, path.lstat().st_mode), (before.st_ino, before.st_mode))
            remove()
        self.assertEqual((elsewhere.read_text(), (self.base / "gone").exists()), ("mine", False))

    def test_a_stop_leaves_what_took_its_place(self):
        process, port, _ = self.viewer()
        path = self.runtime / f"{SOCKET_PREFIX}{port}"
        path.unlink()
        path.write_text("mine")
        process.terminate()
        process.wait(10)
        self.assertEqual((path.read_text(), self.owner_files()), ("mine", []))

    def test_a_runtime_directory_that_others_can_use_has_no_viewer(self):
        self.runtime.mkdir()
        for mode in (0o755, 0o710, 0o701, 0o770):
            self.runtime.chmod(mode)
            self.assertIn("private (0700)", self.refused_start(self.free_port()))
            code, out, err = self.command("env", "--host", "claude")  # a printed hook looks at the mode only, so it is not printed
            self.assertEqual((code, out), (2, ""))
            self.assertIn("private (0700)", err)
        self.runtime.chmod(0o700)
        self.assertEqual(self.command("env", "--host", "claude")[0], 0)
        with mock.patch.object(view_serve.os, "getuid", return_value=os.getuid() + 1), \
                self.assertRaisesRegex(view_serve.ServeError, "owned by the user"):
            view_serve.ViewServer(LoomStore(), self.runtime)
        self.assertEqual(list(self.runtime.iterdir()), [])

    @unittest.skipUnless(sys.platform == "darwin", "access lists of macOS")
    def test_an_access_list_that_lets_others_into_the_runtime_directory_stops_everybody(self):
        """Mode 0700 does not say it: another user could connect, read both tokens and take the place of the socket."""
        above = self.base / "xdg"
        subprocess.run(["chmod", "+a", "everyone allow list,search,add_file,delete_child,file_inherit,directory_inherit", above], check=True)
        code, out, err = self.command("serve", "--no-discover", "--inbox-text")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("chmod -N", err)
        self.assertFalse(self.runtime.exists())
        subprocess.run(["chmod", "-N", above], check=True)
        _, port, _ = self.viewer("--inbox-text")
        self.assertEqual(self.forward(question(text=SENTINEL)), "sent")
        self.addCleanup(subprocess.run, ["chmod", "-N", self.runtime], check=True)
        subprocess.run(["chmod", "+a", "everyone deny delete", self.runtime], check=True)
        self.assertEqual(self.forward(turn_end()), "sent")  # as macOS puts on a home: it lets nobody in
        subprocess.run(["chmod", "+a", "everyone allow search,add_file", self.runtime], check=True)
        self.assertEqual(self.forward(question(text=SENTINEL)), "no-viewer")
        for command in (("open", "--port", str(port)), ("env", "--host", "claude", "--port", str(port))):
            code, out, err = self.command(*command)
            self.assertEqual((code, out), (2, ""))
            self.assertIn("chmod -N", err)

    def test_a_runtime_directory_whose_access_cannot_be_read_is_not_used(self):
        self.runtime.mkdir(mode=0o700)
        with mock.patch.object(view_serve.private_place, "private", side_effect=OSError(errno.EIO, "no")), \
                self.assertRaisesRegex(view_serve.ServeError, "cannot open the runtime directory"):
            view_serve._open_runtime_dir(self.runtime)

    def test_a_burst_of_senders_waits_and_is_not_turned_away(self):
        """The printed hook does not try again when the queue is full, so the queue is longer than the one of the port."""
        server = view_serve.ViewServer(LoomStore(), self.runtime)
        self.addCleanup(server.server_close)
        for _ in range(100):
            self.addCleanup(private_connection(self.runtime, server.port).close)

    def test_a_path_longer_than_a_socket_can_have_works(self):
        long = self.base / ("d" * 120) / ("e" * 120)
        long.mkdir(parents=True)
        with mock.patch.dict(os.environ, XDG_RUNTIME_DIR=str(long)):
            _, port, _ = self.viewer()
            self.assertEqual(self.forward(turn_end()), "sent")
            self.assertEqual(self.open_link()[0], 0)
        self.assertTrue((long / view_cli.RUNTIME_DIR_NAME / f"{SOCKET_PREFIX}{port}").is_socket())

    def test_the_sender_leaves_the_working_directory_as_it_was(self):
        self.viewer()
        for prepare in (lambda: None, (self.base / "gone").mkdir):
            prepare()
            before = os.getcwd()
            self.assertEqual(self.forward(turn_end()), "sent")
            self.assertEqual(os.getcwd(), before)
        code = ("import json, os, sys, time\nfrom agent_braid.view_forward import forward\nos.rmdir(os.getcwd())\n"
                "print(forward(json.loads(sys.argv[1]), time.monotonic() + 5))\n")
        done = subprocess.run([sys.executable, "-c", code, json.dumps(turn_end())], cwd=self.base / "gone", capture_output=True,
                              text=True, env={**os.environ, "PYTHONPATH": str(ROOT)}, timeout=30)
        self.assertEqual((done.stdout, done.stderr), ("sent\n", ""))

    def test_two_threads_that_connect_leave_the_working_directory_as_it_was(self):
        """No caller has two threads today. Without the lock the second one takes the runtime directory for the one to go back to."""
        self.viewer()
        first_in, second_in, first_out = threading.Event(), threading.Event(), threading.Event()

        class Connection:
            def __init__(self, inside, wait):
                self.inside, self.wait = inside, wait

            def gettimeout(self):
                return 5

            def connect(self, _):
                self.inside.set()
                self.wait.wait(0.5)

        def connect(connection, done=None):
            view_serve.connect_private(directory, owner, connection)
            if done:
                done.set()

        directory = os.open(self.runtime, os.O_RDONLY)
        self.addCleanup(os.close, directory)
        before = os.getcwd()
        self.addCleanup(os.chdir, before)
        with view_serve.running_viewers(directory) as (owner,):
            threads = [threading.Thread(target=connect, args=(Connection(first_in, second_in), first_out)),
                       threading.Thread(target=connect, args=(Connection(second_in, first_out),))]
            threads[0].start()
            first_in.wait(5)
            threads[1].start()
            for thread in threads:
                thread.join(5)
        self.assertEqual((os.getcwd(), second_in.is_set()), (before, True))

    def test_the_port_refuses_what_belongs_to_the_socket_and_the_socket_the_rest(self):
        _, port, url = self.viewer()
        cookie = read_headers(port, url)
        owner = next(self.runtime.glob(f"{OWNER_TOKEN_PREFIX}*")).read_text().split("\n")[0]
        ingest = self.ingest_token()
        for path, token in (("/hook/claude", ingest), ("/hook/pending", ingest), ("/v1/open-code", owner)):
            with self.subTest(path=path):
                headers = {**JSON, "Authorization": f"Bearer {token}"}
                self.assertEqual([http_request(port, "POST", path, headers, json.dumps(turn_end()))[i] for i in (0, 2)], [410, b""])
                self.assertEqual(http_request(port, "GET", path, headers)[0], 405)
                guess = {**JSON, "Authorization": "Bearer guess"}
                self.assertEqual(http_request(port, "POST", path, guess, "{}")[0], 404)  # a stranger does not learn that it was here
                self.assertEqual(http_request(port, "POST", path, guess, "{}", runtime=self.runtime)[0], 404)
        document = json.loads(http_request(port, "GET", "/pending", cookie)[2])
        self.assertEqual((document["rows"], document["statements"][0]), ([], "earlierHooks"))
        for path in ("/", "/pending", "/snapshot", "/events", "/web/loom.js", "/open?code=x", "/v1/logs", "/v1/usage"):
            with self.subTest(private=path), private_connection(self.runtime, port) as connection:
                sent = "".join(f"{name}: {value}\r\n" for name, value in cookie.items())
                connection.sendall(f"GET {path} HTTP/1.0\r\nHost: {LOOPBACK}:{port}\r\n{sent}\r\n".encode())
                self.assertTrue(connection.recv(64).startswith(b"HTTP/1.0 404 "))


class EndedViewerTests(ForwardCase):
    """T090: the owner file counts only while its viewer holds the lock, however that viewer ended."""

    ACCEPT = b"HTTP/1.0 204 No Content\r\n\r\n"

    def setUp(self):
        super().setUp()
        not_ignored(self, signal.SIGHUP, signal.SIGINT)

    def ended(self, how, *options, prefix=()):
        process, port, _ = self.viewer(*options, prefix=prefix)
        process.send_signal(how)
        process.wait(10)
        return port

    def test_a_foreign_listener_on_the_port_of_a_killed_viewer_receives_no_byte(self):
        port = self.ended(signal.SIGKILL)
        token = self.ingest_token()
        self.assertEqual(self.owner_files(), [port])
        listener = Listener(self, self.ACCEPT, port=port)
        for envelope in (question("one"), approval("two"), notification("three"), turn_end("four")):
            self.assertEqual(self.forward(envelope), "no-viewer")
        for options in ((), ("--port", str(port))):
            code, out, err = self.open_link(*options)
            self.assertEqual((code, out), (2, ""))
            self.assertIn("view open: no", err)

        # The next viewer takes another port. It removes the file, renews the token and is the one that is found.
        process, following, url = self.viewer()
        self.assertEqual(self.owner_files(), [following])
        self.assertNotEqual(self.ingest_token(), token)
        self.assertEqual(self.forward(turn_end()), "sent")
        cookie = read_headers(following, url)
        self.assertEqual(len(json.loads(http_request(following, "GET", "/pending", cookie)[2])["rows"]), 1)
        self.assertEqual(self.open_link()[0], 0)
        old = {**JSON, "Authorization": f"Bearer {token}"}
        self.assertEqual(http_request(following, "POST", "/hook/pending", old, json.dumps(turn_end("forged")), runtime=self.runtime)[0], 404)
        self.assertEqual(listener.requests, [])  # not even a connection

        process.terminate()
        self.assertIn("Ingest token: new, because an earlier viewer ended without cleaning up", process.stdout.read())

    def test_a_viewer_on_the_same_port_after_a_kill_starts_clean(self):
        port = self.ended(signal.SIGKILL)
        token = self.ingest_token()
        self.viewer("--port", str(port))
        self.assertEqual(self.owner_files(), [port])
        self.assertNotEqual(self.ingest_token(), token)
        self.assertEqual(self.forward(turn_end()), "sent")

    def test_the_signals_that_stop_a_viewer_leave_no_owner_file_and_keep_the_token(self):
        _, first, _ = self.viewer()
        token = self.ingest_token()
        for how in (signal.SIGHUP, signal.SIGTERM, signal.SIGINT):
            with self.subTest(how=how.name):
                process, port, _ = self.viewer()
                self.assertEqual(self.forward(turn_end()), "several-viewers")
                process.send_signal(how)
                process.wait(10)
                self.assertEqual(process.returncode, 0)
                self.assertEqual(self.owner_files(), [first])
                self.assertEqual(self.ingest_token(), token)
                self.assertEqual(self.forward(turn_end()), "sent")

    def test_signals_that_arrive_together_do_not_interrupt_the_cleanup(self):
        for _ in range(5):  # a closed terminal sends SIGHUP, and its shell often sends one more
            process, _, _ = self.viewer()
            for how in (signal.SIGHUP, signal.SIGHUP, signal.SIGTERM, signal.SIGHUP):
                with contextlib.suppress(ProcessLookupError):
                    process.send_signal(how)
            process.wait(10)
            # One that arrives after the cleanup, when the default action is back, only changes the exit status.
            self.assertIn(process.returncode, (0, -signal.SIGHUP, -signal.SIGTERM))
            self.assertEqual(self.owner_files(), [], process.stdout.read())

    def test_a_signal_while_a_thread_starts_waits_for_it(self):
        """One inside `Thread.start` broke a lock there now and then, and the viewer ended with a traceback."""
        code = ("import os, signal, sys, threading, time\nfrom agent_braid import cli\nstart = threading.Thread.start\n"
                "def interrupted(thread):\n"
                "    os.kill(os.getpid(), signal.SIGTERM)\n    time.sleep(0.05)\n    start(thread)\n    print('started', flush=True)\n"
                "threading.Thread.start = interrupted\nsys.exit(cli.main(['view', 'serve', '--no-discover', *sys.argv[1:]]))\n")
        for options in ((), ("--watch", str(self.base))):  # the thread of the private socket, or the one of the reports before it
            with self.subTest(options=options):
                done = subprocess.run([sys.executable, "-c", code, *options], cwd=ROOT, capture_output=True, text=True, timeout=30)
                self.assertEqual((done.returncode, done.stderr, done.stdout.splitlines()[-1]), (0, "", "started"))
                self.assertEqual((self.owner_files(), self.sockets()), ([], []))

    def test_a_viewer_under_nohup_ignores_the_closed_terminal(self):
        process, port, _ = self.viewer(prefix=("/bin/sh", "-c", 'trap "" HUP; exec "$@"', "sh"))
        process.send_signal(signal.SIGHUP)
        with self.assertRaises(subprocess.TimeoutExpired):
            process.wait(0.5)
        self.assertEqual(self.owner_files(), [port])
        self.assertEqual(self.forward(turn_end()), "sent")

    def test_viewers_that_start_at_the_same_time_remove_only_what_has_ended(self):
        for attempt in range(3):
            with self.subTest(attempt=attempt):
                dead = {self.ended(signal.SIGKILL) for _ in range(2)}
                token = self.ingest_token()
                running = [self.started(process) for process in [self.start_viewer() for _ in range(5)]]
                self.assertEqual(self.owner_files(), sorted(port for _, port, _ in running))
                self.assertEqual(self.sockets(), self.owner_files())
                self.assertNotEqual(self.ingest_token(), token)
                bearer = {**JSON, "Authorization": f"Bearer {self.ingest_token()}"}
                for _, port, _ in running:  # one of them renewed the token, and all of them know that one
                    self.assertEqual(http_request(port, "POST", "/hook/pending", bearer, json.dumps(turn_end()), runtime=self.runtime)[0], 204)
                self.assertEqual(self.forward(turn_end()), "several-viewers")
                for process, _, _ in running[1:]:
                    process.terminate()
                    process.wait(10)
                self.assertEqual(self.forward(turn_end()), "sent")
                running[0][0].terminate()
                running[0][0].wait(10)
                self.assertEqual(self.owner_files(), [])
                self.assertFalse(dead & set(self.owner_files()))

    def test_a_program_that_the_viewer_started_does_not_keep_the_lock(self):
        code = ("import subprocess, sys, time\n"
                "from pathlib import Path\n"
                "from agent_braid.view_serve import ViewServer\n"
                "from agent_braid.view_store import LoomStore\n"
                "server = ViewServer(LoomStore(), Path(sys.argv[1]))\n"
                "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'], close_fds=False,\n"
                "                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
                "print(child.pid, flush=True)\n"
                "time.sleep(60)\n")
        process = subprocess.Popen([sys.executable, "-c", code, str(self.runtime)], cwd=ROOT, stdout=subprocess.PIPE, text=True)
        child = int(process.stdout.readline())
        try:
            directory = os.open(self.runtime, os.O_RDONLY)
            self.addCleanup(os.close, directory)
            with view_serve.running_viewers(directory) as running:
                self.assertEqual(len(running), 1)
            process.kill()
            process.wait(10)
            os.kill(child, 0)  # the child outlives its parent
            with view_serve.running_viewers(directory) as running:
                self.assertEqual(running, [])
        finally:
            process.kill()
            process.wait(10)
            process.stdout.close()
            os.kill(child, signal.SIGKILL)

    def test_the_file_of_an_older_viewer_is_not_used_and_not_removed(self):
        """It proves neither that its viewer runs nor that it has ended."""
        listener = Listener(self, self.ACCEPT, port=0)
        self.credentials(listener.port, locked=False, mark="")
        path = self.runtime / f"{OWNER_TOKEN_PREFIX}{listener.port}"
        self.assertEqual(self.forward(turn_end()), "no-viewer")
        code, out, err = self.open_link()
        self.assertEqual((code, out), (2, ""))
        self.assertIn("older version", err)
        _, port, _ = self.viewer()
        self.assertEqual((self.owner_files(), path.read_text()), (sorted([port, listener.port]), OWNER))
        self.assertEqual(self.ingest_token(), TOKEN)
        self.assertEqual(self.forward(turn_end()), "sent")  # it does not silence the inbox either
        self.assertEqual(self.open_link()[0], 0)
        self.assertEqual(listener.requests, [])

    def test_a_viewer_on_the_port_of_an_older_file_replaces_it(self):
        """The new viewer has the port, so the older one has ended."""
        with socket.socket() as probe:
            probe.bind((LOOPBACK, 0))
            port = probe.getsockname()[1]
        self.credentials(port, locked=False, mark="")
        self.viewer("--port", str(port))
        self.assertEqual(self.owner_files(), [port])
        self.assertNotEqual(self.ingest_token(), TOKEN)
        self.assertEqual(self.forward(turn_end()), "sent")


class SecondLookTests(ForwardCase):
    """The viewer ends between the first look at the lock and the connection."""

    def swap(self, how, again=False):
        """Run `how` once the viewer has ended and a program of somebody has its port, or the same user a new viewer there."""
        process, port, _ = self.viewer()
        connect, late = socket.socket.connect, []

        def connect_late(connection, address):
            if not late:
                late.append(None)
                process.kill()
                process.wait(10)
                late[0] = self.viewer("--port", str(port)) if again else Listener(self, b"HTTP/1.0 200 OK\r\n\r\n", port=port)
            return connect(connection, address)

        with mock.patch.object(socket.socket, "connect", connect_late):
            result = how()
        if again:
            _, _, url = late[0]
            self.assertEqual(json.loads(http_request(port, "GET", "/pending", read_headers(port, url))[2])["rows"], [])
        else:
            time.sleep(0.2)
            self.assertEqual(late[0].requests, [])  # not even a connection
        return result

    def test_a_system_that_cannot_say_at_the_second_look_gets_no_byte(self):
        listener = Listener(self, b"HTTP/1.0 204 No Content\r\n\r\n")
        self.credentials(listener.port)
        with mock.patch.object(view_serve.OwnerFile, "locked", side_effect=[True, None]):
            self.assertEqual(self.forward(turn_end()), "no-viewer")
        listener.stop()
        self.assertIn(listener.requests, ([], [b""]))

    def test_the_sender_leaves_without_a_byte(self):
        for again in (False, True):
            with self.subTest(again=again):
                self.assertEqual(self.swap(lambda: self.forward(turn_end()), again), "no-viewer")
                shutil.rmtree(self.runtime)

    def test_view_open_leaves_without_a_byte(self):
        def open_link():
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                return cli.main(["view", "open"]), out.getvalue(), err.getvalue()

        for again, words in ((False, "just ended|ended meanwhile"), (True, "ended meanwhile")):
            with self.subTest(again=again):
                code, out, err = self.swap(open_link, again)
                self.assertEqual((code, out), (2, ""))
                self.assertRegex(err, words)
                shutil.rmtree(self.runtime)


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
        self.credentials(listener.port)
        process = self.child(3)
        out, err = process.communicate(json.dumps(approval(SENTINEL)), timeout=30)
        self.assertEqual((json.loads(out), err, process.returncode), (["timeout", False, False], "", 0))
        ((status, arguments, environment),) = listing  # taken while the request was open
        self.assertEqual(status, 0)
        self.assertIn(INGEST_TOKEN_NAME, arguments)  # the listing is of the right process
        for shown in (arguments, environment.decode("utf-8", "replace"), out, err):
            self.assertNotIn(TOKEN, shown)
            self.assertNotIn(SENTINEL, shown)
        self.assertIn(TOKEN.encode(), listener.requests[0])
        holding = [path for path in self.base.rglob("*") if stat.S_ISREG(path.lstat().st_mode)
                   and TOKEN.encode() in path.read_bytes()]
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
