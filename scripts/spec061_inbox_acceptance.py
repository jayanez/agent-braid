#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""The host acceptance of the pending-attention inbox: SC-047 of SPEC-061 (T094).

    python3 scripts/spec061_inbox_acceptance.py plan --route ROUTE.json --work DIRECTORY --ledger LEDGER
    python3 scripts/spec061_inbox_acceptance.py start --work DIRECTORY        # starts host sessions, once

The rules are in specs/061-activity-viewer/acceptance-protocol-inbox-20261229.md, and the block of numbers there is the only place
that has them. ``plan`` starts no session: it fixes the hashes of the protocol, this script, the host, the plugins and the route.
``start`` runs the three groups of three sessions, each session in a pseudo-terminal and reserved in the ledger before it starts, and
writes ``receipt.json``. It works once for a directory: a second ``start`` is refused, also after a crash.

The transcript of each session says what the model did and when. The screen says when a dialog was there, and gets the keys. The
viewer is asked only with GET. No receipt holds a path, an identifier, a prompt or a text.
"""

from __future__ import annotations

import argparse
import codecs
from collections.abc import Callable, Mapping, Sequence
import contextlib
from datetime import datetime, timezone
import fcntl
import hashlib
import http.client
import json
import os
from pathlib import Path
import pty
import pwd
import re
import secrets
import signal
import statistics
import struct
import subprocess
import sys
import termios
import threading
import time
from typing import Any, NoReturn
import unicodedata
import uuid

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agent_braid.plugin_package import _skip_host_marker  # noqa: E402
from scripts import check_notices_release  # noqa: E402
from scripts.beta_session_ledger import EXIT_REFUSED, Ledger, LedgerRefusal  # noqa: E402

HOST = "claude-code"
PURPOSE = "inbox-test"
PROTOCOL = ROOT / "specs/061-activity-viewer/acceptance-protocol-inbox-20261229.md"
SOURCES = ("scripts/spec061_inbox_acceptance.py", "scripts/beta_session_ledger.py", "scripts/check_notices_release.py", "agent_braid/plugin_package.py")
SCHEMA = "agent-braid-inbox-acceptance/v1"
MAIN, COMPANION = "agent-braid@agent-braid", "agent-braid-notify@agent-braid"
SITUATIONS = ("question", "approval", "finished")
HANDLERS = {"question": "H4", "approval": "H5", "finished": "H3"}
ROW_TYPES = {"question": "question", "approval": "approval", "finished": "turn-ended"}
# group: (the viewer runs, the companion is on)
GROUPS = {"viewer-open": (True, True), "viewer-closed": (False, True), "without-companion": (False, False)}
ROUTE_FIELDS = {"host", "model", "home", "config", "data", "main", "companion", "viewer", "browser", "shield", "shim"}
PATH = "/usr/bin:/bin:/usr/sbin:/sbin"
BROWSER_SECONDS = 90


class Refused(Exception):
    """Nothing was started. The argument is a stable code."""


class Stop(Exception):
    """The acceptance ends here; the argument is the reason in the receipt."""


def refuse(code: str) -> NoReturn:
    raise Refused(code)


def sha256(path: Path) -> str:
    with open(path, "rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def tree(root: Path) -> str:
    """The names, the right to execute and the content of every file of a plugin, without the markers that the host writes there."""
    def marker(path: Path) -> bool:
        try:
            return _skip_host_marker(path, path.relative_to(root).parts)
        except ValueError:  # it is where the markers are and is not one, so it counts as a file of the plugin
            return False

    rows = [f"{path.relative_to(root)}\0{path.stat().st_mode & 0o111:o}\0{sha256(path)}" for path in sorted(root.rglob("*"))
            if not marker(path) and path.is_file()]
    return hashlib.sha256("\n".join(rows).encode()).hexdigest()


def numbers(protocol: Path = PROTOCOL) -> dict:
    (block,) = re.findall(r"<!-- registered-parameters -->\s*```json\n(.*?)\n```", protocol.read_text(encoding="utf-8"), re.S)
    return json.loads(block)


class Signals:
    """The stop signals. They end the script only inside ``with``; anywhere else they wait for the next ``with`` or ``look``, so that no
    session is without its entry in the ledger and no host without somebody who ends it. A mask would not do: it holds for one thread, and
    the kernel gives the signal to another one."""

    def __init__(self) -> None:
        self.came = self.open = False

    def __call__(self, number: int, frame: Any) -> None:
        self.came = True
        if self.open:
            self.open = False  # once: what cleans up after it is not interrupted
            raise KeyboardInterrupt

    def look(self) -> None:
        if self.came:
            self.open = False
            raise KeyboardInterrupt

    def __enter__(self) -> None:
        self.open = True
        self.look()

    def __exit__(self, *_: object) -> None:
        self.open = False


# ----------------------------------------------------------------------------
# A terminal
# ----------------------------------------------------------------------------
_SEQUENCE = re.compile(r"\x1b\[([0-?]*)[ -/]*([@-~])|\x1b[\]PX^_].*?(?:\x07|\x1b\\)|\x1b[ -/]*(?![\[\]PX^_])[0-~]", re.S)
_ROWS, _COLUMNS = 50, 160


class Screen:
    """The characters that a program has on the screen now: enough of a terminal for text, cursor moves, erasing and scrolling."""

    def __init__(self) -> None:
        self.cells = [[" "] * _COLUMNS for _ in range(_ROWS)]
        self.row = self.column = 0
        self.rest = ""

    def text(self) -> str:
        """Without spaces and frames, so that a line break in a dialog does not hide a word."""
        return "".join(cell for line in self.cells for cell in line if not cell.isspace() and not "\u2500" <= cell <= "\u259f")

    def feed(self, data: str) -> None:
        data, self.rest, position = self.rest + data, "", 0
        while position < len(data):
            if data[position] != "\x1b":
                self._put(data[position])
                position += 1
            elif match := _SEQUENCE.match(data, position):
                if match[2]:
                    self._control(match[1], match[2])
                position = match.end()
            elif len(data) - position < 4096:
                self.rest = data[position:]  # it is not complete yet
                return
            else:
                position += 1

    def _scroll(self) -> None:
        self.cells = [*self.cells[1:], [" "] * _COLUMNS]

    def _put(self, character: str) -> None:
        if character == "\n":
            if self.row == _ROWS - 1:
                self._scroll()
            else:
                self.row += 1
        elif character == "\r":
            self.column = 0
        elif character == "\b":
            self.column = max(0, self.column - 1)
        elif character >= " " and not unicodedata.combining(character):
            if self.column >= _COLUMNS:
                self.column = 0
                self._put("\n")
            self.cells[self.row][self.column] = character
            self.column += 2 if unicodedata.east_asian_width(character) in "WF" else 1

    def _control(self, parameters: str, final: str) -> None:
        values = [int(value) if value.isdigit() else 0 for value in parameters.lstrip("?>=<").split(";")]
        first, count = values[0], max(1, values[0])
        if final in "Hf":
            self.row, self.column = count - 1, max(1, values[1] if len(values) > 1 else 1) - 1
        elif final in "AF":
            self.row -= count
        elif final in "BE":
            self.row += count
        elif final == "C":
            self.column += count
        elif final == "D":
            self.column -= count
        elif final == "G":
            self.column = count - 1
        elif final == "d":
            self.row = count - 1
        self.row, self.column = min(max(self.row, 0), _ROWS - 1), min(max(self.column, 0), _COLUMNS)
        if final in "EF":
            self.column = 0
        line = self.cells[self.row]
        if final == "X":
            line[self.column:self.column + count] = [" "] * len(line[self.column:self.column + count])
        elif final in "JK":
            if first == 0:
                line[self.column:] = [" "] * (_COLUMNS - self.column)
            elif first == 1:
                line[:self.column + 1] = [" "] * min(self.column + 1, _COLUMNS)
            else:
                line[:] = [" "] * _COLUMNS
            if final == "J":
                for index in range(_ROWS):
                    if first >= 2 or (index > self.row if first == 0 else index < self.row):
                        self.cells[index] = [" "] * _COLUMNS


# The child takes the terminal as its own before it becomes the host, so that the host sees a person's terminal.
_TAKE = "import fcntl,os,sys,termios; fcntl.ioctl(0, termios.TIOCSCTTY, 0); os.execv(sys.argv[1], sys.argv[1:])"


class Terminal:
    """One host session in a pseudo-terminal, read by a thread of its own."""

    def __init__(self, argv: Sequence[str], env: Mapping[str, str], cwd: Path) -> None:
        self.screen, self.lock = Screen(), threading.Lock()
        self.wanted: dict[str, float | None] = {}  # text -> when it appeared, after a moment without it
        self.master, slave = pty.openpty()
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", _ROWS, _COLUMNS, 0, 0))
        try:
            self.process = subprocess.Popen([sys.executable, "-I", "-c", _TAKE, *argv], env=dict(env), cwd=cwd, stdin=slave, stdout=slave,
                                            stderr=slave, start_new_session=True)
        except BaseException:
            os.close(self.master)
            raise
        finally:
            os.close(slave)
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()

    def _read(self) -> None:
        decoder = codecs.getincrementaldecoder("utf-8")("replace")
        while True:
            try:
                data = os.read(self.master, 65536)
            except OSError:
                return
            now = time.time()
            if not data:
                return
            with self.lock:
                self.screen.feed(decoder.decode(data))
                shown = self.screen.text()
                for want, seen in self.wanted.items():
                    if want not in shown:
                        self.wanted[want] = 0.0 if seen in (None, 0.0) else seen
                    elif seen == 0.0:
                        self.wanted[want] = now

    def expect(self, text: str) -> None:
        """Watch for ``text`` (without spaces). A text that is on the screen already counts only after it has left it."""
        with self.lock:
            self.wanted[text] = None if text in self.screen.text() else 0.0

    def seen(self, text: str) -> float | None:
        with self.lock:
            return self.wanted.get(text) or None

    def shows(self, *texts: str) -> bool:
        with self.lock:
            shown = self.screen.text()
        return any(text in shown for text in texts)

    def prompt(self) -> bool:
        """The prompt's mark, and neither a numbered choice nor a dialog that says that enter confirms it: there the same mark points at an
        option."""
        with self.lock:
            shown = self.screen.text()
        return "\u276f" in shown and not re.search("\u276f\\d+\\.", shown) and "entertoconfirm" not in shown.lower()

    def keys(self, text: str) -> None:
        with contextlib.suppress(OSError):
            os.write(self.master, text.encode())

    def close(self, seconds: float) -> bool:
        """Whether the host ended by itself within ``seconds``. What is left of its process group is stopped."""
        alone = True
        try:
            self.process.wait(seconds)
        except subprocess.TimeoutExpired:
            alone = False
        self.ended = time.time()
        for number in (signal.SIGTERM, signal.SIGKILL):
            if self.process.poll() is None:
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(self.process.pid, number)
                with contextlib.suppress(subprocess.TimeoutExpired):
                    self.process.wait(5)
        self.reader.join(5)
        with contextlib.suppress(OSError):
            os.close(self.master)
        return alone


# ----------------------------------------------------------------------------
# The route
# ----------------------------------------------------------------------------
class Route:
    """The profile of the inbox and the programs, from the route file. Every path in it is absolute."""

    def __init__(self, fields: Mapping[str, Any], work: Path) -> None:
        if set(fields) != ROUTE_FIELDS or not isinstance(fields["viewer"], list):
            refuse("route-fields")
        self.fields, self.work = dict(fields), work
        for name in ROUTE_FIELDS - {"model", "viewer"}:
            if fields[name] is not None and not os.path.isabs(fields[name]):
                refuse("route-path")
        if fields["shim"] is not None and (os.pathsep in fields["shim"] or not os.path.isdir(fields["shim"])):
            refuse("route-path")
        self.config, self.home, self.data = (Path(fields[name]) for name in ("config", "home", "data"))
        self.main, self.companion = Path(fields["main"]), Path(fields["companion"])
        account = Path(pwd.getpwuid(os.getuid()).pw_dir).resolve()
        for place in (work, self.config, self.home, self.data):
            if place.resolve().is_relative_to(account):
                refuse("inside-the-home-of-the-account")
        if (self.companion.parent.parent, self.companion.parent.name) != (self.main.parent.parent, "agent-braid-notify"):
            refuse("plugins-not-in-one-cache")  # the companion finds the main plugin there

    def digests(self) -> dict[str, str]:
        found = {"host": sha256(Path(self.fields["host"])), "main": tree(self.main), "companion": tree(self.companion),
                 "protocol": sha256(PROTOCOL), "route": hashlib.sha256(json.dumps(self.fields, sort_keys=True).encode()).hexdigest()}
        if self.fields["shield"]:
            found["shield"] = sha256(Path(self.fields["shield"]))
        if self.fields["shim"]:
            found["shim"] = tree(Path(self.fields["shim"]))
        return found | {name: sha256(ROOT / name) for name in SOURCES}

    def environment(self) -> dict[str, str]:
        """What every program here gets. Nothing of the caller passes."""
        temporary = self.work / "tmp"
        return {"HOME": str(self.home), "CLAUDE_CONFIG_DIR": str(self.config), "AGENT_BRAID_HOME": str(self.data),
                "PATH": f"{self.fields['shim']}:{PATH}" if self.fields["shim"] else PATH,
                "LANG": "en_US.UTF-8", "TERM": "xterm-256color", "SHELL": "/bin/bash", "TMPDIR": str(temporary),
                "XDG_RUNTIME_DIR": str(self.work / "runtime"), "DISABLE_AUTOUPDATER": "1", "ENABLE_CLAUDEAI_MCP_SERVERS": "false",
                "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",
                "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0"}

    def command(self, session: str, companion: bool, hooks: Mapping[str, Any]) -> list[str]:
        settings = {"crossSessionInbound": "refuse", "enabledPlugins": {COMPANION: companion}, **({"hooks": hooks} if hooks else {})}
        shield = ["/usr/bin/sandbox-exec", "-f", self.fields["shield"]] if self.fields["shield"] else []
        return [*shield, self.fields["host"], "--session-id", session, "--model", self.fields["model"], "--setting-sources", "user",
                "--permission-mode", "default", "--settings", json.dumps(settings)]

    def transcript(self, cwd: Path, session: str) -> Path:
        return self.config / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(cwd)) / f"{session}.jsonl"

    def check_profile(self) -> None:
        """Without a session: the host has passed its first start in this configuration, is signed in there, and has the two plugins of
        the route and no other but its own."""
        try:  # one key is looked at; the rest of the file is the host's own
            onboarded = json.loads((self.config / ".claude.json").read_bytes()).get("hasCompletedOnboarding")
        except (OSError, ValueError, AttributeError):
            onboarded = None
        if onboarded is not True:
            refuse("onboarding-not-completed")

        def ask(*arguments: str) -> Any:
            shield = ["/usr/bin/sandbox-exec", "-f", self.fields["shield"]] if self.fields["shield"] else []
            done = subprocess.run([*shield, self.fields["host"], *arguments], cwd=self.work, env=self.environment(), stdin=subprocess.DEVNULL,
                                  capture_output=True, text=True, timeout=60)
            try:
                return json.loads(done.stdout)
            except ValueError:
                return None

        status = ask("auth", "status")
        if not isinstance(status, dict) or status.get("loggedIn") is not True:
            refuse("not-signed-in")
        listed = ask("plugin", "list", "--json")
        found = {row["id"]: (row.get("enabled"), os.path.realpath(row.get("installPath", ""))) for row in listed or []
                 if not row["id"].endswith("@builtin")}
        if found != {MAIN: (True, os.path.realpath(self.main)), COMPANION: (True, os.path.realpath(self.companion))}:
            refuse("plugins")

    def tool(self, *arguments: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
        return subprocess.run([str(self.main / "launch"), *arguments], cwd=cwd or self.work, env=self.environment(),
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120)


class Viewer:
    """``agent-braid view serve`` with question text on, and a reader that asks only ``GET /pending``."""

    def __init__(self, route: Route, every: float) -> None:
        self.route, self.every, self.history, self.output = route, every, [], []
        self.process = subprocess.Popen([*route.fields["viewer"], "view", "serve", "--no-discover", "--inbox-text", "--telemetry", "local"],
                                        cwd=route.work, env=route.environment(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                        stderr=subprocess.STDOUT, text=True)
        for line in self.process.stdout:
            self.output.append(line)
            if line.startswith("Open once in a browser: "):
                self.url = line.split(": ", 1)[1].strip()
                break
        else:
            raise Stop("viewer-not-started")
        self.port = int(self.url.split("/")[2].rpartition(":")[2])
        self.drain = threading.Thread(target=lambda: self.output.extend(self.process.stdout), daemon=True)
        self.drain.start()
        page, response = self.get(self.url.split(str(self.port), 1)[1])
        key = re.search(rb'<meta name="view-key" content="([\w-]+)">', page)
        if key is None:
            self.process.terminate()
            self.process.wait(20)
            raise Stop("viewer-not-started")
        # What the page itself sends: without the key the viewer answers 404.
        self.session = {"Cookie": response.getheader("Set-Cookie", "").partition(";")[0], "Agent-Braid-View-Key": key[1].decode()}
        self.done = threading.Event()
        self.reader = threading.Thread(target=self._follow, daemon=True)
        self.reader.start()

    def get(self, path: str, session: Mapping[str, str] | None = None) -> tuple[bytes, http.client.HTTPResponse]:
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            connection.request("GET", path, headers=dict(session or {}))
            response = connection.getresponse()
            return response.read(), response
        finally:
            connection.close()

    def _follow(self) -> None:
        while not self.done.wait(self.every):
            with contextlib.suppress(OSError, ValueError, http.client.HTTPException):
                now = time.time()
                document = json.loads(self.get("/pending", self.session)[0])
                self.history.append((now, document))

    def rows(self, since: float) -> list[dict] | None:
        """The rows of the last answer, or None when there is none that was asked for after ``since``."""
        return self.history[-1][1]["rows"] if self.history and self.history[-1][0] > since else None

    def hooks(self) -> dict:
        """The viewer's own hooks, as ``view env`` prints them for the user."""
        done = subprocess.run([*self.route.fields["viewer"], "view", "env", "--host", "claude", "--port", str(self.port)], cwd=self.route.work,
                              env=self.route.environment(), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
        return json.loads("".join(line for line in done.stdout.splitlines(True) if not line.startswith("#")))["hooks"]

    def another_page(self) -> str:
        done = subprocess.run([*self.route.fields["viewer"], "view", "open"], cwd=self.route.work, env=self.route.environment(),
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
        return re.search(r"http://127\.0\.0\.1:\d+/open\?code=\S+", done.stdout)[0]

    def close(self) -> None:
        self.done.set()
        self.reader.join(10)
        self.process.terminate()
        self.process.wait(20)
        self.drain.join(10)
        self.process.stdout.close()


# ----------------------------------------------------------------------------
# One session
# ----------------------------------------------------------------------------
def moment(event: Mapping[str, Any]) -> float:
    return datetime.fromisoformat(event["timestamp"]).timestamp()


class Session:
    """One situation in one session, in a repository and on a branch of its own."""

    def __init__(self, acceptance: Acceptance, group: str, situation: str, attempt: int) -> None:
        self.rules, self.route, self.situation = acceptance.rules, acceptance.route, situation
        self.branch = f"{situation}-{secrets.token_hex(3)}"
        self.repository = self.route.work / "repositories" / f"{group}-{attempt}-{situation}"
        self.repository.mkdir(parents=True)
        self.id = str(uuid.uuid4())
        for command in (["init", "-q", "-b", self.branch], ["-c", "user.name=Case", "-c", "user.email=case@example.invalid", "commit", "-q",
                                                             "--allow-empty", "-m", "Start"]):
            subprocess.run(["git", *command], cwd=self.repository, env=self.route.environment(), check=True, capture_output=True)
        if self.route.tool("plugin", "register", "--yes", cwd=self.repository).returncode:
            raise Stop("not-registered")
        self.path = self.route.transcript(self.repository, self.id)
        self.terminal: Terminal | None = None
        self.entry: str | None = None
        self.problem: str | None = None
        self.unreadable = False
        self.delays: list[float] = []
        self.dialog = self.ended = 0.0
        self.sentinels: list[str] = []

    def start(self, ledger: Ledger, companion: bool, hooks: Mapping[str, Any]) -> None:
        """The only place that starts a host."""
        env = self.route.environment()
        self.entry = ledger.reserve(HOST, PURPOSE, "subscription", "0", env=env)
        self.terminal = Terminal(self.route.command(self.id, companion, hooks), env, self.repository)

    def events(self) -> list[dict]:
        """The complete lines of the transcript."""
        try:
            raw = self.path.read_bytes()
        except OSError:
            return []
        found = []
        for line in raw[:raw.rfind(b"\n") + 1].splitlines():
            try:
                event = json.loads(line)
                if event["type"] in ("user", "assistant") and not event.get("isSidechain") and not event.get("isMeta"):
                    found.append(event)
            except (ValueError, KeyError, TypeError):
                self.unreadable = True
                self.miss("unreadable-line")
        return found

    def void(self) -> bool:
        """Nothing was unreadable, and the model said nothing: the session has no data."""
        return not any(event["type"] == "assistant" for event in self.events()) and not self.unreadable

    @staticmethod
    def parts(event: Mapping[str, Any], kind: str) -> list[dict]:
        content = event["message"].get("content")
        return [part for part in content if isinstance(part, dict) and part.get("type") == kind] if isinstance(content, list) else []

    def wait(self, find: Callable[[], Any], seconds: float) -> Any:
        """What ``find`` returns once it is not None or False; None after ``seconds`` or when the host has ended."""
        limit = time.monotonic() + seconds
        while time.monotonic() < limit:
            ended = self.terminal.process.poll() is not None
            if (found := find()) not in (None, False):
                return found
            if ended:
                return None
            time.sleep(0.02)
        return None

    def ready(self) -> bool:
        """The prompt is there. The only thing that is answered before it is the question about the folder that this script made: at a
        sign-in or at a first choice nothing is typed. The host marks the option to leave at that question, so the mark is moved to the option
        that trusts the folder before the return key."""
        limit = time.monotonic() + self.rules["readySeconds"]
        while time.monotonic() < limit and self.terminal.process.poll() is None:
            if self.terminal.shows("Selectloginmethod", "Choosethetextstyle"):
                return False
            if self.terminal.shows("Itrustthisfolder"):
                self.terminal.keys("\r" if self.terminal.shows("\u276fYes,Itrustthisfolder") else "\x1b[B")  # down, until it is there
                time.sleep(1)
            elif self.terminal.prompt():
                time.sleep(0.5)
                if not self.terminal.shows("Itrustthisfolder", "Selectloginmethod", "Choosethetextstyle") and self.terminal.prompt():
                    return True
            time.sleep(0.05)
        return False

    def say(self, prompt: str) -> int:
        """Type one prompt; the number of events before it."""
        before = len(self.events())
        self.terminal.keys(prompt)
        time.sleep(0.2)  # a line end that comes with the text can count as a part of it
        self.terminal.keys("\r")
        return before

    def called(self, tool: str, since: int) -> dict | None:
        return next((event | {"call": part["id"]} for event in self.events()[since:] if event["type"] == "assistant"
                     for part in self.parts(event, "tool_use") if part.get("name") == tool), None)

    def turn_end(self, since: int, word: str) -> dict | None:
        """The last message of a turn, which has a text: the host marks it, or its last line is the one word that was asked for. A line
        with only the model's thinking can carry the same mark, with an earlier time."""
        return next((event for event in self.events()[since:] if event["type"] == "assistant" and (texts := self.parts(event, "text"))
                     and (event["message"].get("stop_reason") == "end_turn"
                          or any(part.get("text", "").strip(" .\n").rsplit("\n", 1)[-1].strip() == word for part in texts))), None)

    def settled(self, call: str) -> dict | None:
        return next((event for event in self.events() if event["type"] == "user"
                     and any(part.get("tool_use_id") == call for part in self.parts(event, "tool_result"))), None)

    PLAIN = "Reply with only the word done{}."
    # A turn of the delay is long enough that the next prompt is in before it ends.
    LONG = "Write the numbers from 1 to 40, one on each line, and then, on a line of its own, only the word done{}."

    def ask(self, number: int) -> bool:
        """Bring the session into its situation once and measure how long the host took to show it."""
        self.word = f"done{number}"
        if self.situation == "finished":
            self.since = self.say(self.PLAIN.format(number))
            end = self.wait(lambda: self.turn_end(self.since, self.word), self.rules["modelSeconds"])
            if end is None:
                return self.miss("no-turn-end")
            self.dialog = moment(end)
            return True
        if self.situation == "question":
            left, right = f"zq{secrets.token_hex(4)}", secrets.token_hex(4)
            sentinel = left + right  # the prompt never holds it whole, because the host keeps its own history of prompts
            self.sentinels.append(sentinel)
            tool, marker = "AskUserQuestion", "2.No"  # an option: only the dialog has it, neither the prompt nor the model's text
            prompt = ("Your first and only action now is one call of AskUserQuestion: write no text before it. It has one question whose text "
                      f"is Keep, a space, one code and a question mark, and the options Yes and No. The one code is the codes {left} and {right} "
                      f"together, without a space. After my answer reply with only the word {self.word}.")
        else:
            tool, marker = "Bash", "Doyouwanttoproceed"
            prompt = (f"Use the Bash tool to run exactly this command, once: touch approved-{number}.txt and after it reply with only the "
                      f"word {self.word}.")
        self.terminal.expect(marker)
        self.since = self.say(prompt)
        called = self.wait(lambda: self.called(tool, self.since), self.rules["modelSeconds"])
        if called is None:
            return self.miss("no-tool-call")
        self.call = called["call"]
        shown = self.wait(lambda: self.terminal.seen(marker), self.rules["screenSeconds"])
        if shown is None:
            return self.miss("no-dialog")
        if shown < moment(called):
            return self.miss("dialog-before-call")
        self.dialog = shown
        self.delays.append(shown - moment(called))
        return True

    def answer(self) -> bool:
        """Answer in the host: the first option, with the return key; again only while the call has no result. ``ended`` is when the matter
        was over: the answer to a question, or the end of the turn after an approval, because nothing tells the viewer of it before."""
        for _ in range(3):
            self.terminal.keys("\r")
            if answered := self.wait(lambda: self.settled(self.call), 5):
                break
        else:
            return self.miss("not-answered")
        end = self.wait(lambda: self.turn_end(self.since, self.word), self.rules["modelSeconds"])
        if end is None:
            return self.miss("no-turn-end")
        self.ended = moment(answered if self.situation == "question" else end)
        return True

    def miss(self, problem: str) -> bool:
        self.problem = self.problem or problem
        return False

    def rounds(self) -> None:
        """The situation again and again, for the delay."""
        if self.situation == "finished":
            self.turns()
        else:
            for number in range(1, self.rules["rounds"] + 1):
                if not self.ask(number) or not self.answer():
                    return

    def turns(self) -> None:
        """Turns that follow each other. Each next prompt is sent, with its return key, while a turn runs: the host queues it and writes
        it into the transcript when it takes it. So both ends of the time are the host's own, and a host that waits for a hook at the end
        of a turn takes the prompt later. A key that was not sent before the last message of the turn says nothing: a miss."""
        self.say(self.LONG.format(0))
        taken = self.wait(lambda: self.prompted(0, 0), self.rules["screenSeconds"])
        for number in range(self.rules["rounds"]):
            if taken is None:
                self.miss("no-prompt")
                return
            self.say(self.LONG.format(number + 1))
            sent = time.time()
            end = self.wait(lambda: self.turn_end(taken[0], f"done{number}"), self.rules["modelSeconds"])  # noqa: B023
            if end is None:
                self.miss("no-turn-end")
                return
            if sent >= moment(end):
                self.miss("sent-after-turn-end")
                return
            taken = self.wait(lambda: self.prompted(number + 1, self.events().index(end) + 1),  # noqa: B023
                              self.rules["screenSeconds"])
            if taken is None:
                self.miss("no-prompt")
                return
            if moment(taken[1]) < moment(end):
                self.miss("prompt-before-turn-end")
                return
            self.delays.append(moment(taken[1]) - moment(end))
        if self.wait(lambda: self.turn_end(taken[0], f"done{self.rules['rounds']}"), self.rules["modelSeconds"]) is None:
            self.miss("no-turn-end")

    def prompted(self, number: int, since: int) -> tuple[int, dict] | None:
        """Where the host wrote that it took the prompt of this turn. A ``queue-operation`` line, which says only that it was queued,
        is not an event here."""
        return next(((index, event) for index, event in enumerate(self.events()) if index >= since and event["type"] == "user"
                     and f"done{number}." in json.dumps(event["message"].get("content"))), None)

    def leave(self) -> bool:
        """``/exit`` at the prompt. Elsewhere nothing is typed, because the return key would answer a dialog; the host is stopped."""
        if not self.terminal.prompt():
            return self.terminal.close(0)
        self.terminal.keys("/exit")
        time.sleep(0.2)
        self.terminal.keys("\r")
        return self.terminal.close(self.rules["exitSeconds"])

    def stop(self) -> None:
        if self.terminal is not None and self.terminal.process.poll() is None:
            self.terminal.close(0)

    def settle(self, ledger: Ledger, interrupted: bool) -> None:
        if self.entry:
            ledger.settle(self.entry, None, "interrupted" if interrupted else "void" if self.void() else "failed" if self.problem else "completed")


# ----------------------------------------------------------------------------
# The acceptance
# ----------------------------------------------------------------------------
class Acceptance:
    def __init__(self, plan: Mapping[str, Any], route: Route, ledger: Ledger, signals: Signals) -> None:
        self.plan, self.rules, self.route, self.ledger, self.signals = plan, plan["numbers"], route, ledger, signals
        self.started = self.void = 0
        self.sentinels: list[str] = []
        self.receipt: dict[str, Any] = {"schema": SCHEMA, "numbers": self.rules, "digests": plan["digests"], "groups": {}, "stopped": None}

    def run(self, group: str) -> None:
        """Three sessions of a group, from the start to the entry in the ledger. A group with a void session is run again as a whole,
        within the limit."""
        viewer_runs, companion = GROUPS[group]
        for attempt in range(1, self.rules["groupAttempts"] + 1):
            self.signals.look()
            if self.route.digests() != self.plan["digests"]:
                raise Stop("something-changed")
            groups_left = len(GROUPS) - list(GROUPS).index(group)
            if self.started + groups_left * len(SITUATIONS) > self.rules["mostSessions"]:
                raise Stop("no-sessions-left")
            viewer = Viewer(self.route, self.rules["pollSeconds"]) if viewer_runs else None
            sessions: list[Session] = []
            interrupted = True
            try:
                hooks = viewer.hooks() if viewer else {}
                sessions = [Session(self, group, situation, attempt) for situation in SITUATIONS]
                for session in sessions:
                    self.signals.look()
                    session.start(self.ledger, companion, hooks)
                    self.started += 1
                with self.signals:
                    for session in sessions:
                        if not session.ready():
                            session.miss("no-prompt-shown")
                    complete = self.first(group, sessions, viewer)
                interrupted = False
            finally:
                self.end(sessions, viewer, interrupted)
            if complete:
                return
            self.void += sum(session.void() for session in sessions)
            if any(session.problem == "no-prompt-shown" for session in sessions):
                raise Stop("no-prompt-shown")  # the profile does not reach its prompt, and a retry would only spend sessions
        raise Stop("void-sessions")

    def first(self, group: str, sessions: list[Session], viewer: Viewer | None) -> bool:
        """The work of the group. False: a session is void, so the group has no data."""
        if viewer is None:
            threads = [threading.Thread(target=session.rounds, daemon=True) for session in sessions if session.problem is None]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            for session in sessions:
                session.leave()
            result = {"delays": {session.situation: [round(delay, 3) for delay in session.delays] for session in sessions}}
        else:
            result = self.with_viewer(sessions, viewer)
        for session in sessions:
            self.sentinels += session.sentinels
        problems = {s.situation: s.problem for s in sessions if s.problem}
        if any(session.void() for session in sessions):
            self.receipt.setdefault("voidGroups", []).append({"group": group, "problems": problems})
            return False
        self.receipt["groups"][group] = result | {"problems": problems}
        return True

    def end(self, sessions: list[Session], viewer: Viewer | None, interrupted: bool) -> None:
        """First every program ends, and then every entry is settled. A step that fails does not stop the others; the first error is raised
        after them."""
        errors: list[Exception] = []

        def attempt(step: Callable[..., None], *arguments: Any) -> None:
            try:
                step(*arguments)
            except Exception as error:
                errors.append(error)

        for session in sessions:
            attempt(session.stop)
        if viewer is not None:
            attempt(viewer.close)
            self.viewer_output = "".join(viewer.output)
        for session in sessions:
            attempt(session.settle, self.ledger, interrupted)
        if errors:
            raise errors[0]

    # -- the group with the viewer --------------------------------------------------------------

    def with_viewer(self, sessions: list[Session], viewer: Viewer) -> dict:
        """The three rows, what the page shows, and what each row does after its matter is over in the host."""
        for session in sessions:  # the one that ends its turn is the last, so that the notice of an idle session cannot replace its row yet
            if session.problem is None:
                session.ask(1)
        time.sleep(self.rules["holdSeconds"])  # past the host's own notice about an approval, which must add no row
        rows = viewer.rows(time.time() - 5) or []
        result: dict[str, Any] = {"rows": {}, "rowDelays": {}, "waited": {}, "after": {}, "afterSeconds": {}, "otherRows": len(rows) - sum(
            any(row["branch"] == session.branch and row["type"] == ROW_TYPES[session.situation] for session in sessions) for row in rows)}
        for session in sessions:
            own = [row for row in rows if row["branch"] == session.branch]
            right = (session.problem is None and len(own) == 1 and own[0]["type"] == ROW_TYPES[session.situation]
                     and own[0]["state"] == "pending"
                     and own[0]["toolName"] == {"question": "AskUserQuestion", "approval": "Bash"}.get(session.situation)
                     and (session.situation != "question" or session.sentinels[0] in own[0].get("text", "")))
            opened = min((now - row["waitingMs"] / 1000 for now, document in viewer.history for row in document["rows"]
                          if row["branch"] == session.branch), default=None)
            delay = None if opened is None or session.problem else round(opened - session.dialog, 3)
            result["rowDelays"][session.situation] = delay
            result["rows"][session.situation] = right and delay is not None and delay <= self.rules["rowSeconds"]
        result["sessionsApart"] = len({row["sessionId"] for row in rows}) == len(rows)
        result["oldestFirst"] = [row["waitingMs"] for row in rows] == sorted((row["waitingMs"] for row in rows), reverse=True)
        result["page"] = self.page(viewer, sessions[0])
        for session in reversed(sessions):  # the ended turn first, before the notice of an idle session replaces its row
            result["waited"][session.situation] = waited = self.waits(session, viewer)
            since = time.time()
            if session.problem is None:
                if session.situation == "finished":
                    if not session.terminal.prompt():
                        session.miss("no-prompt")  # it cannot be ended as a person ends it, so what follows says nothing
                    session.leave()
                    session.ended = session.terminal.ended
                else:
                    session.answer()
            result["after"][session.situation], result["afterSeconds"][session.situation] = (
                self.after(session, viewer, since) if waited and session.problem is None else (None, None))
        for session in sessions:
            if session.terminal.process.poll() is None:
                session.leave()
        result["onlyNotifies"] = all(document["executionAuthorization"] is False and row["state"] in ("pending", "unconfirmed")
                                     for _, document in viewer.history for row in document["rows"])
        return result

    def waits(self, session: Session, viewer: Viewer) -> bool:
        """Whether the row of ``session`` is still there and ``pending`` in an answer that is asked for from now on. A row that left or changed
        before its matter was over did not change because of it."""
        since, limit = time.time(), time.monotonic() + self.rules["changeSeconds"]
        while (rows := viewer.rows(since)) is None and time.monotonic() < limit:
            time.sleep(0.01)
        return any(row["branch"] == session.branch and row["type"] == ROW_TYPES[session.situation] and row["state"] == "pending" for row in rows or [])

    def after(self, session: Session, viewer: Viewer, since: float) -> tuple[str | None, float | None]:
        """How the row first changed by itself in an answer that was asked for after ``since``, ``removed`` or ``unconfirmed``, and how many
        seconds after the end of its matter. A change after the limit has its time and counts as none; a row that still waits has neither."""
        first = {row["id"] for _, document in viewer.history for row in document["rows"]
                 if row["branch"] == session.branch and row["type"] == ROW_TYPES[session.situation]}
        limit = session.ended + self.rules["changeSeconds"]
        last = time.time() + self.rules["changeSeconds"] + self.rules["pollSeconds"]  # a late change must have its time in the receipt
        while first:
            over = time.time() > last
            for now, document in list(viewer.history):
                left = [row for row in document["rows"] if row["id"] in first]
                if now > since and all(row["state"] == "unconfirmed" for row in left):
                    state = "unconfirmed" if left else "removed"
                    return state if now <= limit else None, round(now - session.ended, 3)
            if over:
                break
            time.sleep(0.05)
        return None, None

    def page(self, viewer: Viewer, question: Session) -> dict:
        """The real page in a browser with a new profile. ``text`` shows that the browser had the question, so that the search counts."""
        profile = self.route.work / "browser"
        try:
            done = subprocess.run([self.route.fields["browser"], "--headless=new", f"--user-data-dir={profile}", "--no-first-run",
                                   "--disable-sync", "--use-mock-keychain", "--virtual-time-budget=8000", "--dump-dom", viewer.another_page()],
                                  cwd=self.route.work, env=self.route.environment(), stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                  timeout=BROWSER_SECONDS)
        except subprocess.TimeoutExpired:  # the check does not hold, and the rest of the run goes on to its receipt
            return {"text": False, "titleWithout": False, "problem": "browser-timeout"}
        sentinel = question.sentinels[0] if question.sentinels else None
        title = re.search(r"<title>(.*?)</title>", done.stdout, re.S)
        return {"text": bool(sentinel) and sentinel in done.stdout,
                "titleWithout": bool(title) and not (sentinel and sentinel in title[1])}

    # -- the delay and the search ---------------------------------------------------------------

    def handler_seconds(self, situation: str) -> float:
        """The shortest of several runs of the handler as the host would run it, with the viewer closed and without a host."""
        event = {"question": {"hook_event_name": "PreToolUse", "tool_name": "AskUserQuestion", "tool_use_id": "call", "tool_input": {}},
                 "approval": {"hook_event_name": "PermissionRequest", "tool_name": "Bash", "tool_input": {}},
                 "finished": {"hook_event_name": "Stop"}}[situation]
        repository = next(path for path in (self.route.work / "repositories").iterdir())
        value = json.dumps({"session_id": "handler", "cwd": str(repository.resolve()), **event}).encode()
        costs = []
        for _ in range(self.rules["handlerRuns"]):
            begin = time.monotonic()
            subprocess.run([str(self.route.companion / "scripts/notify-hook.sh"), HANDLERS[situation]], input=value, cwd=repository,
                           env=self.route.environment() | {"CLAUDE_PLUGIN_ROOT": str(self.route.companion)}, capture_output=True, timeout=60)
            costs.append(time.monotonic() - begin)
        return min(costs)

    def delay(self) -> dict:
        found = {}
        for situation in SITUATIONS:
            with_it, without = (self.receipt["groups"][group]["delays"][situation] for group in ("viewer-closed", "without-companion"))
            handler = self.handler_seconds(situation)
            whole = len(with_it) == len(without) == self.rules["rounds"]
            more = round(statistics.median(with_it) - statistics.median(without), 3) if whole else None
            limit = handler * self.rules["delayShare"]
            found[situation] = {"handler": round(handler, 3), "more": more, "notDelayed": more is not None and more < limit}
            if situation == "finished" and whole:  # times that spread more than the limit cannot show a difference of that size
                for times in (sorted(with_it), sorted(without)):
                    middle = statistics.median(times)
                    if max(middle - times[1], times[-2] - middle) >= limit:  # the second and the fourth of five
                        found[situation] |= {"notDelayed": False, "problem": "too-noisy"}
        return found

    def search(self) -> dict:
        """Every file below the profile, the data, the runtime directory and the browser profile, the output of the viewer, and every
        Git object of the repositories. Left out: the transcripts of the host, and its sign-in file, which nothing here opens."""
        needles = [form for sentinel in self.sentinels for form in (sentinel.encode(), sentinel.encode("utf-16-le"))]
        transcripts = self.route.config / "projects"
        files = hits = unread = 0
        for root in dict.fromkeys((self.route.config, self.route.home, self.route.data, self.route.work)):
            for directory, _, names in os.walk(root):
                for path in (Path(directory, name) for name in names):
                    if path.is_relative_to(transcripts) or path.name == ".credentials.json" or path.is_symlink() or not path.is_file():
                        continue
                    try:
                        content = path.read_bytes()
                    except OSError:
                        unread += 1
                        continue
                    files += 1
                    hits += any(needle in content for needle in needles)
        objects = 0
        for repository in (self.route.work / "repositories").iterdir():
            done = subprocess.run(["git", "cat-file", "--batch-all-objects", "--batch"], cwd=repository, env=self.route.environment(),
                                  capture_output=True, check=True)
            objects += len(re.findall(rb"(?m)^[0-9a-f]{40} (?:commit|tree|blob|tag) \d+$", done.stdout))
            hits += any(needle in done.stdout for needle in needles)
        hits += any(sentinel in self.viewer_output for sentinel in self.sentinels)
        control = any(sentinel.encode() in path.read_bytes() for sentinel in self.sentinels for path in transcripts.rglob("*.jsonl"))
        return {"sentinels": len(self.sentinels), "files": files, "gitObjects": objects, "unread": unread, "hits": hits,
                "foundInTranscript": control}

    def go(self) -> dict:
        receipt = self.receipt
        try:
            for group in GROUPS:
                self.run(group)
            with self.signals:
                receipt["delay"] = self.delay()
        except Stop as stop:
            receipt["stopped"] = str(stop)
        except LedgerRefusal as error:
            receipt["stopped"] = f"ledger-{error.code}"
        if self.sentinels:
            with self.signals:
                receipt["search"] = self.search()
        receipt["sessions"] = {"started": self.started, "void": self.void}
        receipt["checks"] = checks = self.checks()
        receipt["outcome"] = "accepted" if all(checks.values()) else "not-carried-out" if receipt["stopped"] else "negative"
        receipt["figure"] = f"{sum(checks.values())} of {len(checks)} checks"
        return receipt

    def checks(self) -> dict[str, bool]:
        opened = self.receipt["groups"].get("viewer-open", {})
        rows, after, search = opened.get("rows", {}), opened.get("after", {}), self.receipt.get("search", {})
        return {**{f"row-{situation}": rows.get(situation) is True for situation in SITUATIONS},
                "no-other-row": opened.get("otherRows") == 0 and opened.get("sessionsApart") is True and opened.get("oldestFirst") is True,
                **{f"changes-{situation}": after.get(situation) is not None for situation in SITUATIONS},
                "only-notifies": opened.get("onlyNotifies") is True,
                "page-shows-text-not-in-title": opened.get("page") == {"text": True, "titleWithout": True},
                **{f"not-delayed-{situation}": self.receipt.get("delay", {}).get(situation, {}).get("notDelayed") is True
                   for situation in SITUATIONS},
                "text-nowhere-on-disk": search.get("hits") == 0 and search.get("unread") == 0 and search.get("foundInTranscript") is True}


# ----------------------------------------------------------------------------
# The command line
# ----------------------------------------------------------------------------
def write(path: Path, value: Any) -> None:
    with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2)
        stream.write("\n")


def make_plan(route_file: Path, work: Path, ledger: Path) -> dict:
    fields = json.loads(route_file.read_text(encoding="utf-8"))
    work = Path(os.path.realpath(work))
    if work.exists():
        refuse("work-directory-exists")
    route = Route(fields, work)
    try:
        variant = check_notices_release.variant_of(route.companion)
    except check_notices_release.Refused:
        variant = None
    if variant != "inbox":  # with H1 and H2 the figures would be those of another product
        refuse("companion-variant")
    Ledger(ledger).summary()
    work.mkdir(mode=0o700)
    for name in ("tmp", "runtime", "repositories"):
        (work / name).mkdir(mode=0o700)
    plan = {"schema": SCHEMA, "route": fields, "ledger": os.path.realpath(ledger), "numbers": numbers(), "digests": route.digests()}
    write(work / "plan.json", plan)
    return {"plan": sha256(work / "plan.json"), "digests": plan["digests"]}


def begin(work: Path) -> dict:
    work = Path(os.path.realpath(work))
    plan = json.loads((work / "plan.json").read_text(encoding="utf-8"))
    route, ledger = Route(plan["route"], work), Ledger(plan["ledger"])
    if route.digests() != plan["digests"] or numbers() != plan["numbers"]:
        refuse("something-changed")
    if os.getloadavg()[0] > os.cpu_count():  # above it a handler can miss its own deadline
        refuse("load-too-high")
    route.check_profile()
    if any(session["host"] == HOST for session in ledger.summary()["open"]):
        refuse("a-session-is-open")
    if route.tool("plugin", "notices", "--mode", "warn", "--inbox", "on", "--inbox-text", "on").returncode:
        refuse("switches")
    try:
        write(work / "started.json", {"at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")})
    except FileExistsError:
        refuse("started-before")
    signals = Signals()
    before = {number: signal.signal(number, signals) for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
    try:
        receipt = Acceptance(plan, route, ledger, signals).go()
    finally:
        for number, handler in before.items():
            signal.signal(number, handler)
    write(work / "receipt.json", receipt)
    return receipt


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="The host acceptance of the pending-attention inbox (SPEC-061 SC-047).")
    commands = parser.add_subparsers(dest="action", required=True)
    plan = commands.add_parser("plan", help="fix the hashes; starts no session")
    plan.add_argument("--route", type=Path, required=True, help="a JSON file with the profile and the programs")
    plan.add_argument("--ledger", type=Path, required=True)
    start = commands.add_parser("start", help="start the sessions of the plan, once")
    for command in (plan, start):
        command.add_argument("--work", type=Path, required=True, help="a directory outside the home of the account")
    args = parser.parse_args(argv)
    try:
        result = make_plan(args.route, args.work, args.ledger) if args.action == "plan" else begin(args.work)
    except (Refused, LedgerRefusal) as error:
        print(json.dumps({"refused": getattr(error, "code", str(error))}), file=sys.stderr)
        return EXIT_REFUSED
    print(json.dumps(result, indent=2))
    return 0 if args.action == "plan" or result["outcome"] == "accepted" else 1


if __name__ == "__main__":
    sys.exit(main())
