# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-061 T090, the sender half: `view_forward.forward` (REQ-042, REQ-045, REQ-046; SPEC-094 REQ-022).

The envelopes are written by hand, as the ones `hook-check` will build; no host runs. The viewer is this checkout's
`agent-braid view serve` in its own process, with a home and a runtime directory of the test. The other listeners are
plain sockets that keep what they received.
"""
import contextlib
import errno
import fcntl
import inspect
import io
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
from agent_braid.view_serve import INBOX_BODY_LIMIT, INGEST_TOKEN_NAME, OWNER_FILE_MARK, OWNER_TOKEN_PREFIX
from agent_braid.view_store import LoomStore
from tests.view_http_helpers import JSON, http_request, not_ignored, read_cookie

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

    def owner_files(self):
        return sorted(int(path.name.removeprefix(OWNER_TOKEN_PREFIX)) for path in self.runtime.glob(f"{OWNER_TOKEN_PREFIX}*"))

    def ingest_token(self):
        return (self.runtime / INGEST_TOKEN_NAME).read_text()

    def open_link(self, *options):
        """`agent-braid view open`: `(exit code, standard output, standard error)`."""
        done = subprocess.run([sys.executable, "-m", "agent_braid", "view", "open", *options], cwd=ROOT,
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
        (self.runtime / INGEST_TOKEN_NAME).write_text("x" * 43)
        self.assertEqual(self.forward(turn_end()), "refused")
        self.assertEqual(self.pending()["rows"], [])

    def test_a_viewer_that_was_stopped_leaves_nobody_to_send_to(self):
        self.process.terminate()
        self.process.wait(10)
        self.assertEqual(self.forward(turn_end()), "no-viewer")


class QuestionTextTests(ForwardCase):
    """REQ-040 and the decision of T095: a text leaves only after the listener has proved that it is the running viewer."""

    ACCEPT = b"HTTP/1.0 204 No Content\r\n\r\n"

    def talk(self, first, seconds=5.0, envelope=None):
        """Forward a question with a text to a stand-in that answers `first(request head)`: `(code, all it received)`."""
        received = bytearray()
        with socket.create_server((LOOPBACK, 0)) as server:
            self.credentials(server.getsockname()[1])

            def serve():
                connection, _ = server.accept()
                with connection:
                    connection.settimeout(5)
                    while b"\r\n\r\n" not in received:
                        received.extend(connection.recv(65536))
                    connection.sendall(first(bytes(received)))
                    with contextlib.suppress(OSError):
                        while part := connection.recv(65536):
                            received.extend(part)
                            if part.endswith(b"}"):
                                connection.sendall(self.ACCEPT)

            thread = threading.Thread(target=serve, daemon=True)
            thread.start()
            code = self.forward(envelope or question(text=SENTINEL), seconds)
            thread.join(10)
        return code, bytes(received)

    @staticmethod
    def challenge(head):
        (line,) = [line for line in head.split(b"\r\n") if line.startswith(view_serve.CHALLENGE_HEADER.encode())]
        return line.split(b": ")[1].decode()

    def test_the_viewer_shows_a_text_only_with_its_switch(self):
        for options in ((), ("--inbox-text",)):
            with self.subTest(viewer=options):
                process, port, url = self.viewer(*options)
                self.assertEqual(self.forward(question(text=SENTINEL)), "sent")
                body = http_request(port, "GET", "/pending", {"Cookie": read_cookie(port, url)})[2].decode()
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
        rows = json.loads(http_request(port, "GET", "/pending", {"Cookie": read_cookie(port, url)})[2])["rows"]
        self.assertEqual([row.get("text") for row in rows], ["\U0001f9f5" * 2000, '"' * 2000, None, "a?b"])
        self.assertTrue(rows[2]["textNotKept"])

    def test_the_right_proof_lets_the_body_leave(self):
        code, received = self.talk(lambda head: view_serve.proof_answer(OWNER, self.challenge(head)))
        self.assertEqual(code, "sent")
        self.assertIn(SENTINEL.encode(), received)
        self.assertNotIn(OWNER.encode(), received)

    def test_a_listener_that_reaches_the_viewer_can_relay_its_proof_whatever_the_switch_of_the_viewer(self):
        """The limit that the inbox amendment states, not a wish: here the connection of the sender is led to the listener, as in a container
        that shares the runtime directory and not the network."""
        connect = socket.socket.connect
        for options in ((), ("--inbox-text",)):
            with self.subTest(viewer=options):
                process, port, _ = self.viewer(*options)
                received = []
                with socket.create_server((LOOPBACK, 0)) as server, socket.create_connection((LOOPBACK, port), 5) as viewer:
                    def relay():
                        connection, _ = server.accept()
                        with connection:
                            connection.settimeout(5)
                            viewer.sendall(connection.recv(65536))
                            connection.sendall(viewer.recv(65536))
                            received.append(connection.recv(65536))
                            connection.sendall(self.ACCEPT)

                    thread = threading.Thread(target=relay, daemon=True)
                    thread.start()
                    with mock.patch.object(socket.socket, "connect", lambda one, _: connect(one, server.getsockname())):
                        self.assertEqual(self.forward(question(text=SENTINEL)), "sent")
                    thread.join(10)
                self.assertIn(SENTINEL.encode(), received[0])
                process.terminate()
                process.wait(10)

    def test_a_listener_without_the_owner_token_gets_no_text(self):
        """It has the ingest token, from the request itself, and it may have seen the proof of another challenge."""
        answers = {
            "accepts": lambda head: self.ACCEPT,
            "continues without a proof": lambda head: b"HTTP/1.1 100 Continue\r\n\r\n" + self.ACCEPT * 5,
            "proof with the ingest token": lambda head: view_serve.proof_answer(TOKEN, self.challenge(head)),
            "proof of another challenge": lambda head: view_serve.proof_answer(OWNER, "x" * 43),
            "closes": lambda head: b"",
        }
        for name, answer in answers.items():
            with self.subTest(name):
                code, received = self.talk(answer, 0.5)
                self.assertIn(code, ("refused", "timeout"))
                self.assertNotIn(SENTINEL.encode(), received)
                self.assertNotIn(b"session-1", received)
                shutil.rmtree(self.runtime)

    def test_a_challenge_is_used_once(self):
        listener = Listener(self, b"HTTP/1.0 503 Busy\r\n\r\n")
        self.credentials(listener.port)
        with mock.patch.object(Listener, "_whole", staticmethod(lambda data: b"\r\n\r\n" in data)):
            for _ in range(2):
                self.assertEqual(self.forward(question(text=SENTINEL)), "refused")
        first, second = listener.requests
        self.assertNotEqual(self.challenge(first), self.challenge(second))
        self.assertNotIn(SENTINEL.encode(), first + second)

    def test_the_viewer_answers_a_challenge_only_with_the_ingest_token_and_only_there(self):
        _, port, _ = self.viewer()
        (owner,) = self.runtime.glob(f"{OWNER_TOKEN_PREFIX}*")
        token = owner.read_text().split("\n")[0]
        challenge = "c" * 43
        body = json.dumps(turn_end())
        for path, bearer, sent, answer in (
                ("/hook/pending", self.ingest_token(), challenge, view_serve.proof_answer(token, challenge)),
                ("/hook/pending", "x" * 43, challenge, b"HTTP/1.0 404 "), ("/hook/claude", self.ingest_token(), challenge, b"HTTP/1.0 4"),
                ("/hook/pending", self.ingest_token(), "short", b"HTTP/1.0 400 ")):
            with self.subTest(path=path, sent=sent, bearer=bearer[:1]), socket.create_connection((LOOPBACK, port), 5) as connection:
                connection.sendall(f"POST {path} HTTP/1.0\r\nHost: {LOOPBACK}:{port}\r\nAuthorization: Bearer {bearer}\r\n"
                                   f"Content-Type: application/json\r\n{view_serve.CHALLENGE_HEADER}: {sent}\r\n"
                                   f"Content-Length: {len(body)}\r\n\r\n{body}".encode())
                received = b""
                with contextlib.suppress(ConnectionError):
                    while part := connection.recv(65536):
                        received += part
                self.assertTrue(received.startswith(answer), received[:80])
                self.assertEqual(received.count(b"Agent-Braid-Proof"), int(answer.startswith(b"HTTP/1.1 100")))
                self.assertNotIn(token.encode(), received)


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
        for mark in ("", "\n", OWNER_FILE_MARK + "x", OWNER_FILE_MARK.upper()):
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
        cookie = {"Cookie": read_cookie(following, url)}
        self.assertEqual(len(json.loads(http_request(following, "GET", "/pending", cookie)[2])["rows"]), 1)
        self.assertEqual(self.open_link()[0], 0)
        old = {**JSON, "Authorization": f"Bearer {token}"}
        self.assertEqual(http_request(following, "POST", "/hook/pending", old, json.dumps(turn_end("forged")))[0], 404)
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
                self.assertNotEqual(self.ingest_token(), token)
                bearer = {**JSON, "Authorization": f"Bearer {self.ingest_token()}"}
                for _, port, _ in running:  # one of them renewed the token, and all of them know that one
                    self.assertEqual(http_request(port, "POST", "/hook/pending", bearer, json.dumps(turn_end()))[0], 204)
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
        listener = Listener(self, self.ACCEPT)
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
    """The viewer ends, and another process takes its port, between the first look at the lock and the connection."""

    def swap(self, how):
        """Run `how` once the viewer has ended and a listener has its port, before the connection opens."""
        process, port, _ = self.viewer()
        connect, listeners = socket.socket.connect, []

        def late(connection, address):
            if not listeners:
                process.kill()
                process.wait(10)
                listeners.append(Listener(self, b"HTTP/1.0 200 OK\r\n\r\n", port=port))
            return connect(connection, address)

        with mock.patch.object(socket.socket, "connect", late):
            result = how()
        deadline = time.monotonic() + 5
        while not listeners[0].requests and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertEqual(listeners[0].requests, [b""])  # a connection that ended without a byte
        return result

    def test_a_system_that_cannot_say_at_the_second_look_gets_no_byte(self):
        listener = Listener(self, b"HTTP/1.0 204 No Content\r\n\r\n")
        self.credentials(listener.port)
        with mock.patch.object(view_serve.OwnerFile, "locked", side_effect=[True, None]):
            self.assertEqual(self.forward(turn_end()), "no-viewer")
        listener.stop()
        self.assertIn(listener.requests, ([], [b""]))

    def test_the_sender_leaves_without_a_byte(self):
        self.assertEqual(self.swap(lambda: self.forward(turn_end())), "no-viewer")

    def test_view_open_leaves_without_a_byte(self):
        def open_link():
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                return cli.main(["view", "open"]), out.getvalue(), err.getvalue()

        code, out, err = self.swap(open_link)
        self.assertEqual((code, out), (2, ""))
        self.assertIn("ended meanwhile", err)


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
