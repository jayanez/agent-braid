# SPDX-License-Identifier: AGPL-3.0-only
"""The acceptance script of the inbox (SPEC-061 T094) with a stand-in for the host. No host runs.

The stand-in draws dialogs in a real pseudo-terminal, writes a transcript and starts the hooks of the companion as its `hooks.json`
says. The wrapper, `hook-check`, the viewer and the ledger are the real ones.
"""
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from datetime import datetime, timezone
from unittest import mock

from scripts import spec061_inbox_acceptance as acceptance
from scripts.beta_session_ledger import Ledger
from scripts.build_native_plugin import keep_inbox_hooks

ROOT = Path(__file__).resolve().parents[1]
FAST = {"rounds": 2, "holdSeconds": 3.0, "handlerRuns": 3, "pollSeconds": 0.05, "readySeconds": 20, "modelSeconds": 15, "screenSeconds": 5,
        "exitSeconds": 10, "rowSeconds": 8.0, "changeSeconds": 10.0}  # the last two: a loaded computer must not fail a test

HOST = r'''
import json, os, re, select, subprocess, sys, termios, time, tty
from datetime import datetime, timezone
knobs = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "knobs.json")))
if sys.argv[1:] == ["auth", "status"]:
    print(json.dumps({"loggedIn": knobs.get("signedIn", True)})); sys.exit()
if sys.argv[1:] == ["plugin", "list", "--json"]:
    print(json.dumps(knobs["plugins"])); sys.exit()
option = lambda name: sys.argv[sys.argv.index(name) + 1]
session, settings, config = option("--session-id"), json.loads(option("--settings")), os.environ["CLAUDE_CONFIG_DIR"]
with open(os.path.join(config, "starts"), "a") as stream:
    stream.write("x")
silent = os.path.getsize(os.path.join(config, "starts")) <= knobs.get("silent", 0)
for plugin in (row["installPath"] for row in knobs["plugins"] if "installPath" in row):  # as Claude Code does, and it does not always remove it
    os.makedirs(plugin + "/.in_use", exist_ok=True)
    open(f"{plugin}/.in_use/{os.getpid()}", "w").close()
root = next(row["installPath"] for row in knobs["plugins"] if row["id"].startswith("agent-braid-notify"))
registered = [(event, group, root) for event, groups in json.load(open(root + "/hooks/hooks.json"))["hooks"].items() for group in groups
              ] if settings["enabledPlugins"]["agent-braid-notify@agent-braid"] else []
registered += [(event, group, "") for event, groups in settings.get("hooks", {}).items() for group in groups]
folder = os.path.join(config, "projects", re.sub(r"[^A-Za-z0-9]", "-", os.getcwd()))
os.makedirs(folder, exist_ok=True)
transcript = os.path.join(folder, session + ".jsonl")
running = []
def write(kind, **line):
    now = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    time.sleep(0.12)  # the host writes a line this long after its time
    with open(transcript, "a") as stream:
        stream.write(json.dumps({"type": kind, "timestamp": now, **line}) + "\n")
def record(kind, content, **more):
    write(kind, message={"content": content, **more})
def fire(event, subject=None, **fields):
    value = json.dumps({"hook_event_name": event, "session_id": session, "cwd": os.getcwd(), "transcript_path": transcript, **fields}).encode()
    for name, group, plugin in registered:
        matcher = group.get("matcher")
        if name != event or matcher and not (re.search(matcher, subject) if matcher[0] == "^" else subject in matcher.split("|")):
            continue
        for hook in group["hooks"]:
            child = subprocess.Popen(["/bin/sh", "-c", hook["command"]], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL, env={**os.environ, "CLAUDE_PLUGIN_ROOT": plugin})
            child.stdin.write(value); child.stdin.close()
            running.append(child)
            if not hook.get("async") or knobs.get("waits"):
                child.wait()
def show(text):
    sys.stdout.write(text); sys.stdout.flush()
def key(seconds=None):
    return os.read(0, 1).decode("utf-8", "ignore") if select.select([0], [], [], seconds)[0] else None
typed, queued = "", []
def think(seconds):
    """A turn that runs: what is typed with its return key is queued, and taken only after the turn."""
    global typed
    limit = time.monotonic() + seconds
    while (left := limit - time.monotonic()) > 0:
        pressed = key(left)
        if pressed == "\r":
            write("queue-operation", operation="enqueue", content=typed)
            queued.append(typed)
            typed = ""
        elif pressed:
            typed += pressed
def enter(notice=None):
    pressed = key(0.4 if notice else None)
    if pressed is None:
        fire("Notification", "permission_prompt", notification_type="permission_prompt", message="waits")
        pressed = key()
    while pressed != "\r":
        pressed = key()
def turn(prompt):
    record("user", prompt)
    if silent:
        return
    time.sleep(0.1)
    word = re.search(r"done\d+", prompt)[0]
    if "AskUserQuestion" in prompt:
        left, right = re.search(r"codes (\S+) and (\S+) together", prompt).groups()
        name, given = "AskUserQuestion", {"questions": [{"question": f"Keep {left}{right}?", "header": "Code", "options": [{"label": "Yes"}, {"label": "No"}]}]}
    elif "touch" in prompt:
        name, given = "Bash", {"command": re.search(r"touch \S+", prompt)[0]}
    else:
        name = None
        think(knobs.get("thinking", 1.5))
    if name:
        call = "toolu_" + word
        record("assistant", [{"type": "tool_use", "id": call, "name": name, "input": given}], stop_reason="tool_use")
        if name == "AskUserQuestion":
            fire("PreToolUse", name, tool_name=name, tool_input=given, tool_use_id=call)
            if knobs.get("leaks"):
                open(os.path.join(config, "debug.txt"), "a").write(json.dumps(given))
            dialog = given["questions"][0]["question"]
        else:
            fire("PermissionRequest", name, tool_name=name, tool_input=given)
            dialog = "Do you want to\x1b[1Cproceed?"
        if name == "AskUserQuestion":  # the forms of the two dialogs, as observed on 2.1.358
            options, keys = ["2. No", "3. Type something else"], "enter to select \u00b7 esc to cancel"
        else:
            options = ["2. Yes, and always allow access to this folder", "3. Yes, and switch to auto mode", "4. No"]
            keys = "tab to amend \u00b7 esc to cancel"
        show("\x1b[2J\x1b[H\u256d\u2500\u2500\u256e\r\n\u2502 " + dialog + "\r\n\u276f 1. Yes\r\n" + "".join(f"  {option}\r\n" for option in options) + keys)
        enter(notice=name == "Bash")
        show("\x1b[2J\x1b[H\u276f ")
        record("user", [{"type": "tool_result", "tool_use_id": call, "content": "ok"}])
        time.sleep(knobs.get("late", 0) if name == "AskUserQuestion" else 0)
        fire("PostToolUse", name, tool_name=name, tool_input=given, tool_use_id=call)
    record("assistant", [{"type": "thinking", "thinking": "."}], stop_reason="end_turn")
    record("assistant", [{"type": "text", "text": word}], stop_reason="end_turn")
    fire("Stop", stop_hook_active=False)
tty.setraw(0)
if knobs.get("login"):
    show("Select login method:\r\n\u276f 1. Claude account\r\n  2. Console")
    while key() != "\r":
        pass
    sys.exit()
def trust():
    """The folder question of 2.1.358: no numbers, the mark on the option to leave, and the first key is not taken."""
    marked, taken, sequence = 0, False, ""
    while True:
        rows = "".join(("\u276f " if index == marked else "  ") + option + "\r\n" for index, option in enumerate(("No, exit", "Yes, I trust this folder")))
        show("\x1b[?1049h\x1b[2J\x1b[H Trust this folder?\r\n\r\n" + rows + "\r\n enter to confirm \u00b7 esc to cancel")
        pressed = key()
        if pressed == "\x1b" or sequence:
            sequence += pressed
            if len(sequence) < 3:
                continue
            pressed, sequence = sequence, ""
        if not taken:
            taken = True
        elif pressed == "\x1b[B":
            marked = 1
        elif pressed == "\r":
            if marked:
                return
            show("\r\nClaude Code didn't start because this folder isn't trusted.\r\n")
            sys.exit(1)
trust()
show("\x1b[2J\x1b[H\u276f ")
if knobs.get("notice"):  # a one-time dialog of the host that the script does not know
    open(os.path.join(config, "notice-shown"), "a").close()
    show("\x1b[2J\x1b[HAutocompact now defaults to 400k tokens\r\n\u276f Apply (all models)\r\n  Keep 1M\r\n enter to confirm \u00b7 esc to close")
    while key() != "\r":
        pass
    open(os.path.join(config, "notice-answered"), "a").close()
while True:
    if queued:
        prompt = queued.pop(0)
        write("queue-operation", operation="dequeue")
    else:
        pressed = key()
        if pressed != "\r":
            typed += pressed
            continue
        prompt, typed = typed, ""
    with open(os.path.join(config, "history.jsonl"), "a") as stream:
        stream.write(json.dumps({"display": prompt}) + "\n")
    if prompt == "/exit":
        fire("SessionEnd", reason="exit")
        for child in running:
            child.wait()
        sys.exit()
    turn(prompt)
'''

BROWSER = r'''
import http.client, json, os, re, sys
port, path = sys.argv[-1].split("/")[2].split(":")[1], "/" + sys.argv[-1].split("/", 3)[3]
def get(path, session={}):
    connection = http.client.HTTPConnection("127.0.0.1", int(port))
    connection.request("GET", path, headers=session)
    response = connection.getresponse()
    return response, response.read()
opened, page = get(path)
cookie = opened.getheader("Set-Cookie").split(";")[0]
session = {"Cookie": cookie, "Agent-Braid-View-Key": re.search(rb'name="view-key" content="([^"]+)"', page)[1].decode()}
profile = next(a for a in sys.argv if a.startswith("--user-data-dir=")).split("=", 1)[1]
os.makedirs(profile)
open(os.path.join(profile, "Cookies"), "w").write(cookie)
rows = json.loads(get("/pending", session)[1])["rows"]
print("<html><title>(3) Loom</title><body>" + " ".join(row.get("text", "") for row in rows) + "</body></html>")
'''


class ScreenTests(unittest.TestCase):
    def shown(self, *parts):
        screen = acceptance.Screen()
        for part in parts:
            screen.feed(part)
        return screen.text()

    def test_what_is_drawn_in_pieces_is_read_as_a_person_reads_it(self):
        for parts, text in ((("Do you\x1b[1Cwant\x1b[5G?",), "Doy?uwant"), (("abc\x1b[2D", "X"), "aXc"), (("ab\x1b[3", "1mcd\x1b[0m"), "abcd"),
                            (("old text\r\x1b[Knew",), "new"), (("a\r\nb\x1b[1A\x1b[1Gc",), "cb"), (("a\x1b[2J\x1b[Hb",), "b"),
                            (("\x1b]0;title\x07x\x1b[?25l",), "x"), (("\u2502 a \u2502",), "a"), (("abcd\x1b[2G\x1b[2X",), "ad"),
                            (("a\x1b[1;160Hbc",), "abc"), (("gone" + "\n" * 60 + "x",), "x"), (("\u754cab\x1b[3Gc",), "\u754ccb")):
            with self.subTest(parts):
                self.assertEqual(self.shown(*parts), text)


class AcceptanceCase(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name).resolve()
        for name in ("home", "config", "data"):
            (self.base / name).mkdir(mode=0o700)
        cache = self.base / "config/plugins/cache/agent-braid"
        self.companion = cache / "agent-braid-notify/1"
        shutil.copytree(ROOT / "integrations/agent-braid-notify", self.companion)
        keep_inbox_hooks(self.companion)
        self.main = cache / "agent-braid/1"
        self.main.mkdir(parents=True)
        package = f'PYTHONPATH="{ROOT}" PYTHONDONTWRITEBYTECODE=1 exec "{sys.executable}" -m agent_braid "$@"'
        launch = self.program("launch", package, self.main)
        self.knobs(plugins=[{"id": "agent-braid@agent-braid", "enabled": True, "installPath": str(self.main)},
                            {"id": "agent-braid-notify@agent-braid", "enabled": True, "installPath": str(self.companion)},
                            {"id": "cc-plugin-verbs@builtin", "enabled": True}])
        self.route = {"host": self.python("host", HOST), "model": "stand-in", "home": str(self.base / "home"), "config": str(self.base / "config"),
                      "data": str(self.base / "data"), "main": str(self.main), "companion": str(self.companion), "viewer": [launch],
                      "browser": self.python("browser", BROWSER), "shield": None, "shim": None}
        self.ledger, self.work = self.base / "ledger", self.base / "work"
        Ledger(self.ledger).init()
        self.numbers = acceptance.numbers() | FAST
        (self.base / "config/.claude.json").write_text('{"hasCompletedOnboarding": true}')
        for patch in (mock.patch.object(acceptance, "numbers", lambda: self.numbers), mock.patch("builtins.print"),
                      mock.patch.object(acceptance.os, "getloadavg", lambda: (0.0, 0.0, 0.0))):  # a loaded computer must not fail a test
            patch.start()
            self.addCleanup(patch.stop)

    def program(self, name, body, where=None):
        path = (where or self.base) / name
        path.write_text(f"#!/bin/sh\n{body}\n")
        path.chmod(0o755)
        return str(path)

    def python(self, name, text):
        (self.base / f"{name}.py").write_text(text)
        return self.program(name, f'exec "{sys.executable}" "{self.base / name}.py" "$@"')

    def knobs(self, **values):
        path = self.base / "knobs.json"
        path.write_text(json.dumps((json.loads(path.read_text()) if path.exists() else {}) | values))

    def command(self, action, *arguments):
        return acceptance.main([action, "--work", str(self.work), *arguments])

    def plan(self):
        (self.base / "route.json").write_text(json.dumps(self.route))
        return self.command("plan", "--route", str(self.base / "route.json"), "--ledger", str(self.ledger))

    def run_all(self, **knobs):
        self.knobs(**knobs)
        self.assertEqual(self.plan(), 0)
        code = self.command("start")
        return code, json.loads((self.work / "receipt.json").read_text())

    def outcomes(self):
        return [json.loads(line)["outcome"] for line in self.ledger.read_text().splitlines() if '"type":"settle"' in line]


class WholeRunTests(AcceptanceCase):
    def test_a_host_that_behaves_is_accepted_and_the_receipt_names_nobody(self):
        code, receipt = self.run_all()
        self.assertEqual((code, receipt["outcome"], [name for name, held in receipt["checks"].items() if not held]), (0, "accepted", []),
                         json.dumps(receipt, indent=1))
        self.assertEqual(receipt["figure"], "13 of 13 checks")
        self.assertEqual(receipt["groups"]["viewer-open"]["after"], {"finished": "removed", "question": "removed", "approval": "unconfirmed"})
        self.assertLess(max(receipt["groups"]["viewer-open"]["afterSeconds"].values()), FAST["changeSeconds"])
        self.assertTrue(all(list((plugin / ".in_use").iterdir()) for plugin in (self.main, self.companion)))  # the markers were there
        self.assertEqual({group: {name: len(times) for name, times in receipt["groups"][group]["delays"].items()}
                          for group in ("viewer-closed", "without-companion")},
                         dict.fromkeys(("viewer-closed", "without-companion"), dict.fromkeys(("question", "approval", "finished"), 2)))
        self.assertEqual((receipt["sessions"], self.outcomes()), ({"started": 9, "void": 0}, ["completed"] * 9))
        summary = Ledger(self.ledger).summary()
        self.assertEqual((summary["sessions"]["claude-code"]["byPurpose"], summary["open"]), ({"inbox-test": 9}, []))
        self.assertGreater(receipt["search"]["gitObjects"], 8)
        text = json.dumps(receipt)
        for private in (str(self.base), "zq", "Keep", os.environ.get("USER") or "no-user"):
            self.assertNotIn(private, text)
        self.assertEqual(self.command("start"), acceptance.EXIT_REFUSED)  # once
        self.assertEqual(len(self.outcomes()), 9)

    def test_a_host_that_waits_for_its_hooks_and_keeps_the_question_is_a_negative_with_its_figure(self):
        code, receipt = self.run_all(waits=True, leaks=True)
        self.assertEqual((code, receipt["outcome"]), (1, "negative"))
        failed = {name for name, held in receipt["checks"].items() if not held}
        self.assertEqual(failed, {"not-delayed-question", "not-delayed-approval", "not-delayed-finished", "text-nowhere-on-disk"},
                         json.dumps(receipt, indent=1))
        self.assertEqual((receipt["figure"], receipt["search"]["hits"]), ("9 of 13 checks", 1))

    def test_a_row_that_changes_too_late_is_a_negative_also_when_the_turn_goes_on(self):
        """The time counts from the answer, and not from the end of the turn that follows it."""
        self.numbers["changeSeconds"] = 3.0
        with mock.patch.object(acceptance, "GROUPS", {"viewer-open": (True, True)}), mock.patch.object(acceptance.Acceptance, "delay", dict):
            code, receipt = self.run_all(late=5)
        group = receipt["groups"]["viewer-open"]
        self.assertEqual((code, receipt["outcome"], receipt["checks"]["changes-question"], group["after"]["question"]), (1, "negative", False, None),
                         json.dumps(receipt, indent=1))
        self.assertGreater(group["afterSeconds"]["question"], 4.5)

    def test_rows_that_leave_with_the_row_of_another_session_do_not_count_as_changed_by_their_own_matter(self):
        real, seen = acceptance.Viewer.get, []

        def get(viewer, path, session=None):
            raw, response = real(viewer, path, session)
            if path == "/pending":
                document = json.loads(raw)
                ended = any(row["type"] == "turn-ended" for row in document["rows"])
                if seen and not ended:
                    raw = json.dumps(document | {"rows": []}).encode()
                elif ended:
                    seen.append(True)
            return raw, response

        with mock.patch.object(acceptance, "GROUPS", {"viewer-open": (True, True)}), mock.patch.object(acceptance.Acceptance, "delay", dict), \
                mock.patch.object(acceptance.Viewer, "get", get):
            _, receipt = self.run_all()
        group = receipt["groups"]["viewer-open"]
        self.assertEqual((receipt["outcome"], group["rows"], group["waited"], group["after"], group["problems"]),
                         ("negative", dict.fromkeys(acceptance.SITUATIONS, True), {"finished": True, "approval": False, "question": False},
                          {"finished": "removed", "approval": None, "question": None}, {}), json.dumps(receipt, indent=1))
        self.assertEqual([receipt["checks"][f"changes-{situation}"] for situation in acceptance.SITUATIONS], [False, False, True])

    def test_without_sessions_for_the_groups_that_are_left_a_void_group_is_not_run_again(self):
        self.numbers |= {"modelSeconds": 1, "mostSessions": 11}
        _, receipt = self.run_all(silent=3)
        self.assertEqual((receipt["outcome"], receipt["stopped"], receipt["sessions"]), ("not-carried-out", "no-sessions-left", {"started": 3, "void": 3}))

    def test_a_group_with_a_void_session_runs_again_and_a_second_one_ends_it(self):
        self.numbers["modelSeconds"] = 1
        code, receipt = self.run_all(silent=6)
        self.assertEqual((code, receipt["outcome"], receipt["stopped"]), (1, "not-carried-out", "void-sessions"))
        self.assertEqual((receipt["sessions"], self.outcomes()), ({"started": 6, "void": 6}, ["void"] * 6))


    def test_a_profile_that_shows_no_prompt_stops_without_a_second_attempt(self):
        code, receipt = self.run_all(login=True)
        self.assertEqual((receipt["stopped"], receipt["outcome"], receipt["sessions"]["started"]), ("no-prompt-shown", "not-carried-out", 3))
        self.assertEqual(receipt["voidGroups"], [{"group": "viewer-open", "problems": dict.fromkeys(acceptance.SITUATIONS, "no-prompt-shown")}])

    def test_a_dialog_that_the_script_does_not_know_gets_no_key(self):
        self.numbers["readySeconds"] = 10
        _, receipt = self.run_all(notice=True)
        self.assertEqual((receipt["stopped"], receipt["outcome"]), ("no-prompt-shown", "not-carried-out"))
        self.assertTrue((self.base / "config/notice-shown").exists())
        self.assertFalse((self.base / "config/notice-answered").exists())


class StepTests(unittest.TestCase):
    """Single steps of the script, with no program."""

    def session(self, events, **more):
        session = object.__new__(acceptance.Session)
        session.events, session.problem = lambda: events, None
        vars(session).update(more)
        return session

    def line(self, stamp, stop, *parts):
        return {"type": "assistant", "timestamp": stamp, "message": {"content": list(parts), "stop_reason": stop}}

    def test_a_line_with_only_thinking_does_not_end_a_turn(self):
        thinking = self.line("2026-12-31T10:00:00Z", "end_turn", {"type": "thinking", "thinking": "."})
        said = self.line("2026-12-31T10:00:01Z", "end_turn", {"type": "text", "text": "done1"})
        self.assertIsNone(self.session([thinking]).turn_end(0, "done1"))
        self.assertIs(self.session([thinking, said]).turn_end(0, "done1"), said)

    def test_the_dialog_of_a_question_is_its_option_and_one_before_the_call_is_a_miss(self):
        call = self.line("2026-12-31T10:00:00Z", "tool_use", {"type": "tool_use", "id": "call", "name": "AskUserQuestion"})
        at = acceptance.moment(call)
        for shown, expected in ((at + 0.5, (True, None, [0.5])), (at - 0.5, (False, "dialog-before-call", []))):
            with self.subTest(expected):
                watched, typed, events = [], [], []

                def keys(text, typed=typed, events=events):
                    typed.append(text)
                    if text == "\r":
                        events.append(call)  # the model calls once the prompt is sent

                terminal = types.SimpleNamespace(expect=watched.append, seen=lambda marker, shown=shown: shown, keys=keys,
                                                 process=types.SimpleNamespace(poll=lambda: None))
                session = self.session(events, situation="question", sentinels=[], delays=[], terminal=terminal,
                                       rules={"modelSeconds": 1, "screenSeconds": 1})
                self.assertEqual((session.ask(1), session.problem, session.delays), expected)
                self.assertEqual(watched, ["2.No"])
                self.assertNotIn(session.sentinels[0], typed[0])
                self.assertNotIn("2.No", "".join(typed[0].split()))

    def test_a_turn_counts_only_when_the_next_prompt_was_sent_before_its_end(self):
        now = time.time()
        stamp = lambda offset: datetime.fromtimestamp(now + offset, timezone.utc).isoformat()
        for ends, taken, expected in ((60, 60.5, (None, [0.5])), (-60, 60.5, ("sent-after-turn-end", [])),
                                      (60, 59.0, ("prompt-before-turn-end", []))):
            with self.subTest(expected):
                user = lambda number, offset: {"type": "user", "timestamp": stamp(offset),
                                               "message": {"content": acceptance.Session.LONG.format(number)}}
                said = lambda number, offset: self.line(stamp(offset), "end_turn", {"type": "text", "text": f"1\n40\ndone{number}"})
                events = [user(0, ends - 1), said(0, ends), user(1, taken), said(1, taken + 1)]
                session = self.session(events, delays=[], terminal=types.SimpleNamespace(
                    keys=lambda text: None, process=types.SimpleNamespace(poll=lambda: None)),
                    rules={"rounds": 1, "modelSeconds": 1, "screenSeconds": 1})
                session.say = lambda prompt: 0
                session.turns()
                self.assertEqual((session.problem, [round(delay, 1) for delay in session.delays]), expected)

    def test_times_of_ended_turns_that_spread_more_than_the_limit_do_not_hold(self):
        steady, one_late, two_late = [0.1] * 5, [0.1, 0.1, 0.1, 0.1, 6.0], [0.1, 0.1, 0.1, 1.6, 6.0]
        early = [0.0, 0.0, 0.5, 0.5, 0.5]  # the same guard below the median
        for with_it, without, noisy in ((steady, steady, False), (one_late, one_late, False), (two_late, steady, True),
                                        (steady, two_late, True), (early, steady, True)):
            with self.subTest((with_it, without)):
                groups = {name: {"delays": {situation: list(times if situation == "finished" else steady)
                                            for situation in acceptance.SITUATIONS}}
                          for name, times in (("viewer-closed", with_it), ("without-companion", without))}
                run = types.SimpleNamespace(rules={"rounds": 5, "delayShare": 0.5}, receipt={"groups": groups},
                                            handler_seconds=lambda situation: 0.2)
                found = acceptance.Acceptance.delay(run)["finished"]
                self.assertEqual(found.get("problem"), "too-noisy" if noisy else None)
                self.assertIs(found["notDelayed"], not noisy)

    def test_a_mark_that_points_at_an_option_of_a_dialog_is_not_the_prompt(self):
        for drawn, prompt in (("\u276f ", True), ("\u276f Try this", True), ("\u276f 1. Yes\r\n  2. No", False),
                              ("\u276f No, exit\r\n  Yes, I trust this folder\r\n enter to confirm", False),
                              ("\u276f Apply (all models)\r\n  Keep 1M\r\n Enter to confirm", False)):
            with self.subTest(drawn):
                terminal = object.__new__(acceptance.Terminal)
                terminal.screen, terminal.lock = acceptance.Screen(), threading.Lock()
                terminal.screen.feed(drawn)
                self.assertIs(terminal.prompt(), prompt)

    def test_a_browser_that_does_not_end_is_recorded_and_does_not_end_the_run(self):
        route = types.SimpleNamespace(work=Path("work"), fields={"browser": "browser"}, environment=dict)
        with mock.patch.object(acceptance.subprocess, "run", side_effect=subprocess.TimeoutExpired("browser", 1)):
            page = acceptance.Acceptance.page(types.SimpleNamespace(route=route), types.SimpleNamespace(another_page=lambda: "url"), None)
        self.assertEqual(page, {"text": False, "titleWithout": False, "problem": "browser-timeout"})


class RefusedTests(AcceptanceCase):
    def refused(self, code, call, used=0):
        with mock.patch.object(acceptance, "Terminal", side_effect=AssertionError("a session was started")), \
                mock.patch("builtins.print") as printed:
            self.assertEqual(call(), acceptance.EXIT_REFUSED)
        self.assertEqual(json.loads(printed.call_args.args[0]), {"refused": code})
        self.assertEqual(Ledger(self.ledger).summary()["sessions"]["claude-code"]["used"], used)

    def test_nothing_starts_when_the_profile_or_a_file_is_not_the_one_of_the_plan(self):
        self.assertEqual(self.plan(), 0)
        start = lambda: self.command("start")
        plugins = json.loads((self.base / "knobs.json").read_text())["plugins"]
        self.knobs(signedIn=False)
        self.refused("not-signed-in", start)
        self.knobs(signedIn=True, plugins=[*plugins, {"id": "another@market", "enabled": True, "installPath": "/x"}])
        self.refused("plugins", start)
        self.knobs(plugins=plugins)
        for name in (".in_use/note.txt", "README.md"):  # the first is where the host has its markers, and is not one
            path = self.companion / name
            before = path.read_text() if path.exists() else None
            path.parent.mkdir(exist_ok=True)
            path.write_text("changed")
            with self.subTest(name):
                self.refused("something-changed", start)
            path.unlink() if before is None else path.write_text(before)

    def test_the_shim_is_first_in_the_path_and_a_change_in_it_is_seen(self):
        shim = self.base / "shim"
        shim.mkdir()
        stand_in = Path(self.program("security", "exit 0", shim))
        path = lambda: acceptance.Route(self.route, self.work).environment()["PATH"]
        self.assertEqual(path(), acceptance.PATH)
        self.route["shim"] = str(shim)
        self.assertEqual(path(), f"{shim}:{acceptance.PATH}")
        self.assertEqual(acceptance.Route(self.route, self.work).environment()["CLAUDE_CODE_DISABLE_AUTO_MEMORY"], "1")
        self.assertEqual(shutil.which("security", path=path()), str(stand_in))
        self.assertEqual(self.plan(), 0)
        stand_in.write_text("#!/bin/sh\nexit 1\n")
        self.refused("something-changed", lambda: self.command("start"))

    def test_a_shim_that_is_not_an_absolute_directory_is_refused(self):
        (self.base / "a:b").mkdir()
        for value in ("shim", str(self.base / "absent"), str(self.base / "a:b")):
            with self.subTest(value):
                self.route["shim"] = value
                self.refused("route-path", self.plan)

    def test_a_loaded_computer_or_a_first_start_left_to_do_is_refused_before_a_host(self):
        self.assertEqual(self.plan(), 0)
        start = lambda: self.command("start")
        with mock.patch.object(acceptance.os, "getloadavg", lambda: (os.cpu_count() + 0.5, 0.0, 0.0)):
            self.refused("load-too-high", start)
        state = self.base / "config/.claude.json"
        for content in ('{"hasCompletedOnboarding": false}', "{}", "[]", None):
            with self.subTest(content):
                state.unlink() if content is None else state.write_text(content)
                self.refused("onboarding-not-completed", start)
        self.assertFalse((self.work / "started.json").exists())

    def test_a_companion_with_the_checks_for_conflicts_is_refused(self):
        shutil.copytree(ROOT / "integrations/agent-braid-notify", self.companion, dirs_exist_ok=True)
        self.refused("companion-variant", self.plan)
        (self.companion / "hooks/hooks.json").write_text('{"hooks": {}}')
        self.refused("companion-variant", self.plan)

    def stopped(self, sessions, **stops):
        """SIGTERM at the end of the given call of each name. A thread that blocks no signal takes it, as the kernel can choose any."""
        self.assertEqual(self.plan(), 0)
        numbers = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)
        before = [signal.getsignal(number) for number in numbers]
        self.addCleanup(lambda: [signal.signal(*pair) for pair in zip(numbers, before)])
        over, started, calls = threading.Event(), [], []
        other = threading.Thread(target=over.wait)
        other.start()
        self.addCleanup(other.join)
        self.addCleanup(over.set)

        def watched(owner, name):
            real = getattr(owner, name)

            def call(*arguments, **options):
                result = real(*arguments, **options)
                calls.append(name)
                if name == "Terminal":
                    started.append(result)
                if calls.count(name) == stops.get(name):
                    signal.pthread_kill(other.ident, signal.SIGTERM)
                    time.sleep(0.05)
                return result

            return mock.patch.object(owner, name, call)

        with watched(acceptance, "Terminal"), watched(Ledger, "reserve"), watched(Ledger, "settle"), self.assertRaises(KeyboardInterrupt):
            self.command("start")
        self.assertEqual([terminal.process.poll() is None for terminal in started], [False] * sessions)
        self.assertEqual((self.outcomes(), Ledger(self.ledger).summary()["open"]), (["interrupted"] * sessions, []))
        self.assertEqual([signal.getsignal(number) for number in numbers], before)
        self.refused("started-before", lambda: self.command("start"), used=sessions)

    def test_a_script_stopped_while_a_host_starts_leaves_no_host_and_no_open_entry(self):
        self.stopped(2, Terminal=2)

    def test_a_script_stopped_while_a_session_is_reserved_leaves_no_host_and_no_open_entry(self):
        self.stopped(1, reserve=1)

    def test_a_script_stopped_again_while_it_cleans_up_settles_every_session(self):
        self.stopped(3, Terminal=3, settle=1)

    def test_a_ledger_that_refuses_one_entry_leaves_no_host_no_viewer_and_only_that_entry_open(self):
        self.assertEqual(self.plan(), 0)
        started, settle, calls = [], Ledger.settle, []

        def kept(real):
            def call(*arguments):
                started.append(real(*arguments))
                return started[-1]
            return call

        def refuses_first(*arguments, **options):
            calls.append([running.process.poll() is None for running in started])
            if len(calls) == 1:
                raise acceptance.LedgerRefusal("ledger-busy")
            return settle(*arguments, **options)

        with mock.patch.object(acceptance, "Terminal", kept(acceptance.Terminal)), mock.patch.object(acceptance, "Viewer", kept(acceptance.Viewer)), \
                mock.patch.object(Ledger, "settle", refuses_first), mock.patch.object(acceptance.Session, "ready", side_effect=KeyboardInterrupt):
            self.assertEqual(self.command("start"), 1)
        self.assertEqual(calls, [[False] * 4] * 3)  # the viewer and the three hosts had ended before the first entry
        self.assertEqual((self.outcomes(), len(Ledger(self.ledger).summary()["open"])), (["interrupted"] * 2, 1))
        self.assertEqual(json.loads((self.work / "receipt.json").read_text())["stopped"], "ledger-ledger-busy")

    def test_a_place_in_the_home_of_the_account_and_a_split_cache_are_refused(self):
        with mock.patch.object(acceptance.pwd, "getpwuid", return_value=mock.Mock(pw_dir=str(self.base))):
            self.refused("inside-the-home-of-the-account", self.plan)
        self.route["main"] = str(self.base / "elsewhere/agent-braid/1")
        self.refused("plugins-not-in-one-cache", self.plan)

    def test_an_open_session_or_a_ledger_without_room_stops_before_a_host(self):
        entry = Ledger(self.ledger).reserve("claude-code", "other", "subscription", "0", env={})
        self.assertEqual(self.plan(), 0)
        with mock.patch.object(acceptance, "Terminal", side_effect=AssertionError("a session was started")):
            self.assertEqual(self.command("start"), acceptance.EXIT_REFUSED)
            Ledger(self.ledger).settle(entry, None, "completed")
            with mock.patch.object(Ledger, "reserve", side_effect=acceptance.LedgerRefusal("session-cap-reached")):
                self.assertEqual(self.command("start"), 1)
        receipt = json.loads((self.work / "receipt.json").read_text())
        self.assertEqual((receipt["outcome"], receipt["stopped"], receipt["sessions"]["started"]),
                         ("not-carried-out", "ledger-session-cap-reached", 0))


class ProtocolTests(unittest.TestCase):
    def test_the_numbers_of_the_protocol_hold_the_budget_of_the_route_record(self):
        numbers = acceptance.numbers()
        self.assertEqual((numbers["mostSessions"], len(acceptance.GROUPS) * len(acceptance.SITUATIONS)), (12, 9))
        self.assertEqual(set(FAST) - set(numbers), set())
        self.assertLess(numbers["holdSeconds"], 60)


if __name__ == "__main__":
    unittest.main()
