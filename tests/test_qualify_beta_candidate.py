# SPDX-License-Identifier: AGPL-3.0-only
"""The qualification script: results, exit status, isolation, stdio client and session ledger. No host and no real package."""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import re
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from scripts import qualify_beta_candidate as module
from scripts import spec094_measure as measure
from scripts.beta_session_ledger import Ledger
from scripts.build_native_plugin import VERSION, tree_digest

ROOT = Path(__file__).resolve().parents[1]
HERE = next((name for name, system in module.PLATFORMS.items() if system == (platform.system(), platform.machine())), None)
SESSION_CHECKS = [name for name, (needs, _says) in module.CHECKS.items() if needs == "session"]

# A server that answers only when it has read COUNT calls, in the opposite order, so that a client that waits for each
# answer never finishes. The first BUSY calls are refused with CODE and TEXT. After that round every call is answered at once,
# and the first AGAIN of them are refused once more.
SERVER = """import json, os, sys
with open(sys.argv[0] + ".path", "a") as log:
    log.write(os.environ["PATH"] + "\\n")
count, busy, code, text, again = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3], sys.argv[4], int(sys.argv[5])
held = []
def answer(message, refused):
    params = message["params"]
    pair = params["arguments"]["request"].get("expected", "conflicting")
    value = {"status": "refused", "summary": text, "result": {"code": code}} if refused else {
        "status": "ok", "summary": "", "result": {"report": {"executionAuthorization": False,
                                                             "interactions": [{"classification": pair}]}}}
    print(json.dumps({"jsonrpc": "2.0", "id": message["id"], "result": {"structuredContent": value}}), flush=True)
for line in sys.stdin:
    message = json.loads(line)
    if message["method"] == "initialize":
        print(json.dumps({"jsonrpc": "2.0", "id": message["id"], "result": {}}), flush=True)
    elif message["method"] == "tools/call":
        if count == 0:
            answer(message, again > 0)
            again -= 1
            continue
        held.append(message)
        if len(held) == count:
            for index, item in reversed(list(enumerate(held))):
                answer(item, index < busy)
            count = 0
"""

# A host in print mode. Each prompt gives the number of tool calls that it asks for; the log has the state of the ledger. ACT
# is what it does wrong: no sign-in, another surface, a wrong order, a process that it leaves behind.
HOST = """#!{python}
import json, os, subprocess, sys, time
from pathlib import Path
if sys.argv[1:] == ["--version"]:
    print(Path({versions!r}).read_text())
    sys.exit()
def flag(name):
    return sys.argv[sys.argv.index(name) + 1]
act, session = json.loads(Path({act!r}).read_text()), len(Path({log!r}).read_text().splitlines()) if Path({log!r}).exists() else 0
with open({log!r}, "a") as log:
    log.write(json.dumps({{"argv": sys.argv[1:], "env": dict(os.environ), "cwd": os.getcwd(),
                          "ledger": Path({ledger!r}).read_text().splitlines()}}) + "\\n")
def say(**event):
    print(json.dumps(event), flush=True)
package, (server, entry), number = flag("--plugin-dir"), *json.loads(flag("--mcp-config"))["mcpServers"].items(), 0
if "child" in act:
    child = subprocess.Popen(["sleep", "300"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    Path(act["child"]).write_text(str(child.pid))
init = {{"type": "system", "subtype": "init", "model": flag("--model"), "claude_code_version": "9.9.9",
        "plugins": [{{"name": "agent-braid", "path": package}}], "mcp_servers": [{{"name": server, "status": "connected"}}],
        "tools": [f"mcp__{{server}}__{{tool}}" for tool in ("analyze-work", "plugin-status", "prepare")], **act.get("init", {{}})}}
for turn, line in enumerate(sys.stdin):
    text = json.loads(line)["message"]["content"]
    if not act.get("silent"):
        say(**init)
        time.sleep(act.get("pause", 0))
    if act.get("signedOut"):
        say(type="assistant", error="authentication_failed", message={{"content": [{{"type": "text", "text": "Not logged in"}}]}})
        say(type="result", is_error=True)
        sys.exit(1)
    for _ in range(act.get("calls", 8) if "eight times" in text else 1):
        number += 1
        with open({log!r} + ".gone", "a") as log:
            log.write(str(int(not os.path.exists(package))))
        value = {{"status": "ok", "summary": "", "result": {{"report": {{
            "executionAuthorization": False,
            "interactions": [{{"classification": "independent-candidate" if "apart" in text else "conflicting"}}]}}}}}}
        for kind, part in (("assistant", {{"type": "tool_use", "id": str(number), "name": f"mcp__{{server}}__analyze-work", "input": {{}}}}),
                           ("user", {{"type": "tool_result", "tool_use_id": str(number),
                                     "content": [{{"type": "text", "text": act.get("instead") or json.dumps(value)}}]}})):
            if kind == "user" and act.get("unanswered"):
                continue
            say(type=kind, message={{"content": [part]}})
    if act.get("limited"):
        say(type="assistant", error="rate_limit", message={{"content": [{{"type": "text", "text": "Limit reached"}}]}})
    if act.get("update"):
        Path({versions!r}).write_text("9.9.10")
    if act.get("touch"):
        Path(package, "new").write_text("")
    say(type="result", is_error=act.get("error", "limited" in act))
"""

# A product small enough to read: a registry, one directory for each analysis and a counter. HARM runs at each start.
PRODUCT = """#!{python}
import json, os, shutil, sqlite3, sys, uuid
from pathlib import Path
home = Path(os.environ["HOME"])
data, registry, counters = home / {data!r}, home / {data!r} / "registry.json", home / ".local/share/agent-braid/telemetry"
rows = json.loads(registry.read_text()) if registry.exists() else []
reports = sorted(data.glob("results/*/*/report.json"))
def count(step):
    if not counters.exists():  # without the consent
        return
    with sqlite3.connect(counters / "metrics.sqlite3") as db:
        db.execute("CREATE TABLE IF NOT EXISTS cells (kind TEXT, day TEXT, count INTEGER, PRIMARY KEY(kind, day))")
        db.execute("INSERT INTO cells VALUES ('call', 'today', 5) ON CONFLICT DO UPDATE SET count = count + ?", (step,))
    db.close()
{harm}
def add(root):
    rows.append({{"workspaceId": uuid.uuid4().hex, "sourceRoot": str(root)}})
    data.mkdir(parents=True, exist_ok=True)
    registry.write_text(json.dumps(rows))
if sys.argv[1] == "serve":
    for line in sys.stdin:
        message = json.loads(line)
        if message["method"] == "tools/call" and "workspaceId" in message["params"]["arguments"]:
            result = data / "results" / message["params"]["arguments"]["workspaceId"] / uuid.uuid4().hex
            result.mkdir(parents=True)
            (result / "report.json").write_text(result.name)
            count(1)
        if "id" in message:
            print(json.dumps({{"jsonrpc": "2.0", "id": message["id"], "result": {{"tools": [{{"name": name}} for name in {tools!r}], "structuredContent": {{
                "status": "ok", "summary": "", "result": {{"status": "configured", "pluginVersion": {version!r}, "report": {{"executionAuthorization": False, "interactions": [
                    {{"classification": "independent-candidate"}}]}}}}}}}}}}), flush=True)
elif sys.argv[2] == "workspaces":
    print(json.dumps({{"workspaces": rows}}))
elif sys.argv[2] == "doctor":
    print(json.dumps({{"package": {{"status": "verified"}}, "pluginVersion": {version!r}, "status": "configured", "verdict": "ok"}}))
elif sys.argv[2] == "register":
    add(Path.cwd())
    print(json.dumps({{"status": "registered", "added": [1, 2]}}))
else:
    if "--apply" in sys.argv and "--source-root" in sys.argv:
        add(sys.argv[sys.argv.index("--source-root") + 1])
    elif "--apply" in sys.argv:
        counters.mkdir(parents=True)
        count(0)
    print(json.dumps({{"previewDigest": "x"}}))
"""


def product(package: Path, version: str, harm: str = "") -> None:
    data = "Library/Application Support/AgentBraid" if sys.platform == "darwin" else ".local/share/agent-braid"
    (package / "launch").write_text(PRODUCT.format(python=sys.executable, data=data, version=version, harm=harm, tools=module.TOOLS))
    (package / "launch").chmod(0o755)
    (package / ".mcp.json").write_text(json.dumps({"mcpServers": {"agent-braid": {
        "command": "${CLAUDE_PLUGIN_ROOT}/launch", "args": ["serve"]}}}))


def confirmed() -> dict:
    """What a receipt of a preflight that confirmed the route says, as far as the qualification reads it."""
    return {"ok": True, "route": measure.REGISTERED["route"], "protocolSha256": measure.registered(measure.PROTOCOL)}


class Case(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name).resolve()

    def stand_in_account(self) -> None:
        """A home that is nobody's, signed in as on Linux. The real home and the real host are never looked at."""
        self.home = self.folder("account")
        (self.home / ".claude").mkdir()
        (self.home / ".claude/.credentials.json").write_text("never read")
        person = SimpleNamespace(pw_dir=str(self.home), pw_name="tester")
        for patch in (mock.patch.object(measure.pwd, "getpwuid", return_value=person),
                      mock.patch.object(measure, "INSTALLED", ("~/.local/bin/claude",))):
            patch.start()
            self.addCleanup(patch.stop)

    def stand_in_host(self, **act: object) -> tuple[Path, Path]:
        """The pinned host and the installed one, and the files that tell the first one what to do."""
        self.stand_in_account()
        self.log, versions, does = self.directory / "log", self.directory / "version", self.directory / "act.json"
        versions.write_text("9.9.9 (Claude Code)")
        does.write_text(json.dumps(act))
        host = self.script("claude", HOST.format(python=sys.executable, log=str(self.log), versions=str(versions), act=str(does),
                                                 ledger=str(self.directory / "ledger.jsonl")))
        installed = self.home / ".local/bin/claude"
        installed.parent.mkdir(parents=True)
        installed.write_text(f'#!/bin/sh\n[ "$1" = --version ] && [ "$HOME" != "{self.home}" ] && exec cat "{versions}"\nexit 9\n')
        installed.chmod(0o755)
        return host, installed

    def folder(self, name: str) -> Path:
        (self.directory / name).mkdir(parents=True)
        return self.directory / name

    def script(self, name: str, text: str) -> Path:
        path = self.directory / name
        path.write_text(text, encoding="utf-8")
        path.chmod(0o755)
        return path

    def git_without_identity(self, tools: Path) -> None:
        """Git as on a machine whose account names nobody: it uses a configured identity or none."""
        (tools / "git").write_text(f'#!/bin/sh\nexec "{shutil.which("git")}" -c user.useConfigOnly=true "$@"\n')
        (tools / "git").chmod(0o755)

    def arguments(self, **changes: object) -> list[str]:
        for name in ("build", "baseline"):
            (self.directory / name).mkdir(exist_ok=True)
        values = {"version": VERSION, "platform": HERE, "host": "none", "build": self.directory / "build",
                  "build-sha256": "0" * 64, "source-archive": __file__, "baseline": self.directory / "baseline", "baseline-sha256": "1" * 64,
                  "work": self.directory / "work", "output": self.directory / "record.json", **changes}
        return [word for name, value in values.items() if value is not None
                for word in ([f"--{name}"] if value is True else [f"--{name}", str(value)])]


class RecordTests(Case):
    def test_only_a_run_in_which_every_check_passed_exits_with_0(self):
        for last, status, code in ((module.PASS, "passed", 0), (module.NOT_RUN, "incomplete", 3), (module.FAIL, "failed", 1)):
            record = module.Record()
            *names, final = module.CHECKS
            for name in names:
                record.put(name, module.PASS)
            record.put(final, last, "reason")
            outcome = record.finish()
            self.assertEqual((outcome["status"], outcome["exitCode"]), (status, code))
            self.assertEqual(outcome["counts"][module.PASS], len(names) + (last == module.PASS))

    def test_a_failure_is_not_hidden_by_checks_that_were_not_run(self):
        record = module.Record()
        record.put("build-digest", module.FAIL, "reason")
        self.assertEqual(record.finish()["exitCode"], 1)

    def test_a_check_that_nobody_reached_is_in_the_record_as_not_run(self):
        outcome = module.Record().finish()
        self.assertEqual([check["id"] for check in outcome["checks"]], list(module.CHECKS))
        self.assertEqual({(check["result"], check["reason"]) for check in outcome["checks"]}, {("not-run", "not reached")})

    def test_an_error_is_a_failure_a_missing_condition_is_not_and_each_check_has_one_result(self):
        def raises(error: Exception):
            def action() -> None:
                raise error
            return action
        record = module.Record()
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertFalse(record.run("build-digest", raises(KeyError("x"))))
            self.assertFalse(record.run("build-identical", raises(module.CheckNotRun("none given"))))
            self.assertFalse(record.run("doctor-unregistered", self.fail, after=("build-identical",)))
        self.assertEqual([record.results[name]["result"] for name in ("build-digest", "build-identical", "doctor-unregistered")],
                         ["fail", "not-run", "not-run"])
        self.assertIn("build-identical", record.results["doctor-unregistered"]["reason"])
        with self.assertRaises(RuntimeError):
            record.put("build-digest", module.PASS)


@unittest.skipIf(HERE is None, "no packaged runtime for this machine")
class CommandTests(Case):
    def main(self, **changes: object) -> tuple[int, str]:
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors), contextlib.redirect_stdout(io.StringIO()):
            return module.main(self.arguments(**changes)), errors.getvalue()

    def test_the_command_is_refused_before_anything_is_written(self):
        other = next(name for name in module.PLATFORMS if name != HERE)
        host = self.script("host", "#!/bin/sh\nexit 9\n")
        ledger = self.script("ledger", "")
        sessions = {"host": "claude-code", "host-executable": host, "run-host-sessions": True}
        receipt = {name: self.script(f"{name}.json", json.dumps({**confirmed(), **change})) for name, change in (
            ("good", {}), ("failed", {"ok": False}), ("other-route", {"route": "x"}), ("other-protocol", {"protocolSha256": "0" * 64}))}
        ready = {**sessions, "ledger": ledger, "preflight": receipt["good"]}
        self.stand_in_account()
        for changes, reason in (
                ({"platform": other}, "not this machine"), ({"host": "codex"}, "needs --host-executable"),
                ({"host": "claude-code"}, "needs --host-executable"), ({"run-host-sessions": True}, "no sessions"),
                *(({**sessions, "host": name}, "for Claude Code only") for name in ("codex", "opencode")),
                (sessions, "needs --ledger"), ({**sessions, "ledger": ledger}, "--preflight"),
                *(({**ready, "preflight": receipt[name]}, "not confirmed") for name in ("failed", "other-route", "other-protocol")),
                ({**ready, "preflight": ledger}, "missing or damaged"), (ready, "no installed host"),
                ({**ready, "work": self.home / "work"}, "inside the home of the user"),
                ({"build": self.directory / "missing"}, "does not exist"),
                ({"source-archive": self.directory / "missing"}, "--source-archive does not exist"), ({"work": self.directory}, "already exists"),
                ({"output": self.directory / "work/record.json"}, "directory of --output"),
                ({"work": self.folder("repository/.git").parent / "work"}, "inside a Git repository"),
                ({"second-build": self.directory / "build"}, "the build itself"), ({"version": "0.1.0-alpha.9"}, "are the same")):
            with self.subTest(reason=reason, changes=sorted(changes)):
                code, errors = self.main(**changes)
                self.assertEqual(code, 64)
                self.assertIn(reason, errors)
                self.assertFalse((self.directory / "work").exists() or (self.directory / "record.json").exists())

    def test_the_installed_host_itself_is_refused_for_a_session(self):
        host, _installed = self.stand_in_host()
        preflight = self.script("preflight.json", json.dumps(confirmed()))
        options = {"host": "claude-code", "run-host-sessions": True, "ledger": preflight, "preflight": preflight}
        code, errors = self.main(**options, **{"host-executable": self.home / ".local/bin/claude"})
        self.assertEqual((code, "installed host itself" in errors), (64, True), errors)
        project = self.folder("project")
        (project / "CLAUDE.md").write_text("x")
        code, errors = self.main(**options, **{"host-executable": host, "work": project / "work"})
        self.assertEqual((code, "CLAUDE.md" in errors), (64, True), errors)

    def test_on_linux_without_a_sign_in_the_command_is_accepted_and_only_the_sessions_are_not_run(self):
        self.stand_in_account()
        (self.home / ".claude/.credentials.json").unlink()
        some = self.script("some", "")
        args = module.parse_args(self.arguments(**{"host": "claude-code", "host-executable": some, "run-host-sessions": True, "ledger": some, "preflight": some}))
        with mock.patch.object(module.sys, "platform", "linux"):
            module.validate(args)

    def test_nothing_starts_inside_another_sandbox(self):
        host, _installed = self.stand_in_host()
        ledger = Ledger(self.directory / "ledger.jsonl")
        ledger.init()
        with mock.patch.object(module, "place_host", side_effect=module.Refused("inside another sandbox")) as placed:
            code, errors = self.main(**{"host": "claude-code", "run-host-sessions": True, "ledger": ledger.path, "host-executable": host,
                                        "preflight": self.script("preflight.json", json.dumps(confirmed()))})
        self.assertEqual((code, placed.call_count, "another sandbox" in errors), (64, 1, True), errors)
        self.assertEqual(ledger.summary()["sessions"]["claude-code"]["used"], 0)
        self.assertFalse((self.directory / "record.json").exists() or (self.directory / "log").exists())

    def test_the_list_says_what_would_run_and_starts_and_writes_nothing(self):
        host, _installed = self.stand_in_host()
        ledger = Ledger(self.directory / "ledger.jsonl")
        ledger.init()
        ready = {"host": "claude-code", "ledger": ledger.path, "host-executable": host, "list": True,
                 "preflight": self.script("preflight.json", json.dumps(confirmed()))}
        before = {path: path.read_bytes() for path in self.directory.rglob("*") if path.is_file()}
        (self.directory / "build").mkdir()
        (self.directory / "baseline").mkdir()
        for options, count in (({**ready, "run-host-sessions": True}, 4), (ready, 0), ({"list": True}, 0)):
            with self.subTest(options=sorted(options)):
                out = io.StringIO()
                with contextlib.redirect_stdout(out), mock.patch.object(module.subprocess, "run", side_effect=AssertionError), \
                        mock.patch.object(module.subprocess, "Popen", side_effect=AssertionError):
                    self.assertEqual(module.main(self.arguments(**options)), 0)
                shown = json.loads(out.getvalue())
                self.assertEqual((shown["sessionCount"], len(shown["sessions"])), (count, count))
                self.assertEqual([check["id"] for check in shown["checks"]], list(module.CHECKS))
                would = {check["id"] for check in shown["checks"] if check["wouldRun"]}
                self.assertEqual(would >= set(SESSION_CHECKS), bool(count))
                self.assertEqual("installer-fresh" in would, "host" in options)
                self.assertTrue(all(check["reason"] for check in shown["checks"] if not check["wouldRun"]))
                self.assertEqual({(row["purpose"], row["host"]) for row in shown["sessions"]}, {("qualification", "claude-code")} if count else set())
                self.assertNotIn(str(self.directory), out.getvalue())
        self.assertEqual({path: path.read_bytes() for path in self.directory.rglob("*") if path.is_file()}, before)

    def test_another_build_fails_its_check_and_no_other_check_runs_on_it(self):
        (self.folder("build") / "file").write_text("x")
        code, _errors = self.main()
        record = json.loads((self.directory / "record.json").read_text())
        self.assertEqual((code, record["exitCode"], record["status"]), (1, 1, "failed"))
        self.assertEqual(record["failed"], ["build-digest", "baseline-digest"])
        self.assertEqual(record["counts"]["pass"], 0)
        self.assertIsNone(record["parameters"]["variant"])
        self.assertEqual(len(record["checks"]), len(module.CHECKS))
        self.assertTrue(all(check["reason"] for check in record["checks"]))
        self.assertNotIn(str(self.directory), json.dumps(record))
        self.assertFalse((self.directory / "work").exists())

    def test_the_record_says_whether_the_build_is_the_candidate(self):
        with self.assertRaises(SystemExit):
            self.main(**{"candidate-run": "latest"})
        for run, start, candidate in ((None, self.main_with_accepted_builds, False), (123, self.main_with_accepted_builds, True),
                                      (123, self.main, False)):  # the last one has other bytes than the given digest
            with self.subTest(run=run, candidate=candidate):
                start(**{"candidate-run": run})
                record = json.loads((self.directory / "record.json").read_text())
                origin = record["parameters"]["buildOrigin"]
                self.assertEqual((origin["candidate"], origin.get("runId")), (candidate, run))
                self.assertEqual(record["parameters"]["variant"], None if start == self.main else "inbox")
                self.assertEqual(origin.get("artifact"), f"{module.CANDIDATE_ARTIFACT}-inbox" if candidate else None)
                self.assertEqual(any("not the candidate" in limit for limit in record["limits"]), not candidate)
                self.assertTrue(any("recovery of a real run" in limit for limit in record["limits"]))
                (self.directory / "record.json").unlink()

    def test_a_host_that_does_not_give_its_version_still_leaves_a_record(self):
        slow = "import sys\nsys.exit('no version')\n"
        for name, text in (("ends", f"#!{sys.executable}\n{slow}"), ("cannot-start", "#!/nonexistent/program\n")):
            with self.subTest(name):
                self.main(**{"host": "claude-code", "host-executable": self.script(name, text)})
                record = json.loads((self.directory / "record.json").read_text())
                self.assertIsNone(record["environment"]["host"]["version"])
                self.assertTrue(record["environment"]["reason"])
                self.assertIn("git version", record["environment"]["git"])
                (self.directory / "record.json").unlink()

    def main_with_accepted_builds(self, **changes: object) -> int:
        """The builds pass their checks, and the script stops before the next one."""
        def accept(record, name, _action, after=()):
            record.put(name, module.PASS, detail={"variant": "inbox"} if name == "build-digest" else None)
            return True
        with mock.patch.object(module.Record, "run", accept), \
                mock.patch.object(module, "unpack_source", side_effect=OSError(f"no space in {self.directory}/work")):
            return self.main(**changes)[0]

    def test_an_error_of_the_script_leaves_a_record_with_its_reason(self):
        code = self.main_with_accepted_builds()
        record = json.loads((self.directory / "record.json").read_text())
        self.assertEqual((code, record["counts"]["fail"]), (3, 0))
        reasons = {check["reason"] for check in record["checks"] if check["result"] == "not-run"}
        self.assertEqual(reasons, {"the script stopped before this check: OSError: no space in <work>"})


class BuildTests(Case):
    def test_the_digest_is_the_one_that_the_builder_prints(self):
        build = self.folder("build")
        (build / "file").write_text("text")
        (build / "link").symlink_to("file")
        self.assertEqual(module.tree_digest(build), tree_digest(build))

    def test_commands_get_nothing_from_the_caller(self):
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "x", "GIT_DIR": "x", "AGENT_BRAID_HOME": "x", "XDG_DATA_HOME": "x"}):
            env = module.base_environment(self.directory / "home", self.directory, self.directory / "tools")
        self.assertEqual(set(env), {"HOME", "TMPDIR", "PATH", "LANG", "CLAUDE_CONFIG_DIR", "DISABLE_AUTOUPDATER",
                                    "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC", "GIT_CONFIG_NOSYSTEM", "GIT_TERMINAL_PROMPT",
                                    "GIT_ALLOW_PROTOCOL"})
        self.assertNotIn(str(Path.home()), "".join(env.values()))

    @unittest.skipUnless(Path("/usr/bin/sandbox-exec").exists(), "only macOS has a Keychain and sandbox-exec")
    def test_a_host_command_without_a_session_gets_no_keychain_and_no_network(self):
        probe = self.script("host program", f"""#!{sys.executable}
import socket, subprocess, sys
try:
    subprocess.run(["/usr/bin/security", "help"], capture_output=True)
    keychain = "reached"
except PermissionError:
    keychain = "denied"
try:
    socket.create_connection(("192.0.2.1", 9), 1)
except PermissionError:
    network = "denied"
except OSError as exc:
    network = str(exc)
print(keychain, network, sys.argv[1:])
""")
        module.place_host(probe, self.folder("tools"))
        done = subprocess.run([str(self.directory / "tools/claude"), "plugin", "a b"], capture_output=True, text=True)
        self.assertEqual(done.stdout, "denied denied ['plugin', 'a b']\n", done.stderr)

    def test_a_shield_that_cannot_be_applied_or_tried_refuses(self):
        for number, answer in enumerate(({"return_value": mock.Mock(returncode=71, stderr="no")}, {"side_effect": OSError()},
                                         {"side_effect": subprocess.TimeoutExpired("x", 60)})):
            with self.subTest(answer), mock.patch.object(module.sys, "platform", "darwin"), \
                    mock.patch.object(module.subprocess, "run", **answer), self.assertRaises(module.Refused):
                module.place_host(Path("/bin/true"), self.folder(f"tools-{number}"))

    def test_another_second_build_fails_and_names_the_files(self):
        first, second = self.folder("first"), self.folder("second")
        for build, text in ((first, "one"), (second, "two")):
            (build / "same").write_text("same")
            (build / "other").write_text(text)
            (build / f"only-{text}").write_text("same")
        owner = mock.Mock(args=mock.Mock(build=first, build_sha256=module.tree_digest(first), second_build=second))
        with self.assertRaisesRegex(module.CheckFailed, "3 files differ: only-one, only-two, other$"):
            module.Qualification.build_identical(owner)
        owner.args.second_build = first
        self.assertEqual(module.Qualification.build_identical(owner), {"treeSha256": owner.args.build_sha256})

    def package(self, name: str, source: dict) -> Path:
        """What `check_build` reads of a build, with this record of its source."""
        build = self.folder(name)
        for path, value in (("provenance.json", {"version": VERSION, "sourceDirty": False, "sourceCommit": "c", "correspondingSource": source}),
                            ("package-inventory.json", {"version": VERSION, "files": {}}), ("plugin.json", {"version": VERSION}),
                            (".claude-plugin/plugin.json", {"version": VERSION}),
                            ("../../.claude-plugin/marketplace.json", {"plugins": [{"version": VERSION}]}),
                            ("runtime/macos-arm64/bin/python3.12", ""), ("README.md", f"source: {source.get('url')}")):
            target = Path(os.path.normpath(module.plugin_of(build) / path))
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(value))
        return build

    def check_package(self, build: Path, **options: object) -> dict:
        return module.check_build(build, module.tree_digest(build), VERSION, "macos-arm64", **options)

    def test_the_source_archive_must_be_the_one_of_the_record_and_outside_the_build(self):
        archive, other = self.script("source.tar.gz", "source"), self.script("other.tar.gz", "other")
        source = {"url": "https://example.invalid/source.tar.gz", "sha256": module.file_hash(archive)}
        build = self.package("good", source)
        self.assertEqual(self.check_package(build, source_archive=archive)["variant"], "none")
        with self.assertRaisesRegex(module.CheckFailed, "source archive differs"):
            self.check_package(build, source_archive=other)
        plugin = "plugins/agent-braid"
        for number, (name, text, reason) in enumerate((
                ("sources/source.tar.gz", "source", "archive inside"), (f"{plugin}/README.md", "no address", "where the source is"),
                (f"{plugin}/runtime/linux-x86_64/bin/python3", "", "copies of the interpreter: runtime/linux-x86_64/bin/python3$"),
                (f"{plugin}/runtime/macos-arm64/bin/python", "", "copies of the interpreter"),
                (f"{plugin}/runtime/linux-x86_64/lib/libpython3.12.so.1.0", "", "copies of the interpreter"))):
            build = self.package(f"bad-{number}", source)
            (build / name).parent.mkdir(parents=True, exist_ok=True)
            (build / name).write_text(text)
            with self.subTest(name), self.assertRaisesRegex(module.CheckFailed, reason):
                self.check_package(build, source_archive=archive)

    def test_a_baseline_passes_with_its_source_archive_inside_or_without_one(self):
        self.assertIsNone(self.check_package(self.package("new", {"url": "https://example.invalid/x", "sha256": "0" * 64}))["variant"])
        old = self.package("old", {"path": "sources/x.tar.gz", "sha256": hashlib.sha256(b"source").hexdigest()})
        (old / "sources").mkdir()
        for data, passes in ((b"source", True), (b"changed", False)):
            (old / "sources/x.tar.gz").write_bytes(data)
            with self.subTest(data), contextlib.nullcontext() if passes else self.assertRaisesRegex(module.CheckFailed, "source archive differs"):
                self.check_package(old)

    def test_the_slow_git_is_the_real_one_after_a_pause(self):
        folder = module.slow_git(self.directory, 1)
        started = time.monotonic()
        done = subprocess.run([str(folder / "git"), "--version"], capture_output=True, text=True, check=True)
        self.assertGreaterEqual(time.monotonic() - started, 1)
        self.assertTrue(done.stdout.startswith("git version"))

    def test_changed_data_is_seen(self):
        before = {"registry.json": ["0o600", "a"]}
        self.assertEqual(module.same_state(before, dict(before))["dataPaths"], 1)
        for after in ({}, {"registry.json": ["0o644", "a"]}, {**before, "new": ["0o600", "b"]}):
            with self.assertRaises(module.CheckFailed):
                module.same_state(before, after)


@unittest.skipIf(HERE is None, "no packaged runtime for this machine")
class KeptDataTests(Case):
    """The update and the rollback with a small product in place of the package, on the route without a host."""

    def results(self, *, new: str = "", old: str = "") -> dict:
        """NEW runs at each start of the candidate, and OLD at each start of the baseline."""
        root = Path(tempfile.mkdtemp(dir=self.directory))
        args = module.parse_args(self.arguments(build=root / "new", baseline=root / "old", work=root / "work"))
        for build, version, harm in ((args.build, args.version, new), (args.baseline, args.baseline_version, old)):
            package = build / "plugins/agent-braid"
            package.mkdir(parents=True)
            product(package, version, harm)
        args.work.mkdir()
        owner = module.Qualification(args)
        owner.tools.mkdir()
        self.git_without_identity(owner.tools)
        with contextlib.redirect_stderr(io.StringIO()):
            owner.update_and_rollback()
        return owner.record.results

    def test_reports_and_counters_that_only_grow_are_kept(self):
        results = self.results()
        self.assertEqual({name: value["result"] for name, value in results.items()},
                         {"update-keeps-data": "pass", "rollback-keeps-data": "pass"}, results)
        self.assertEqual(results["update-keeps-data"]["detail"]["newResults"], 2)
        self.assertEqual(results["rollback-keeps-data"]["detail"]["newResults"], 3)

    def test_a_version_that_harms_the_data_when_it_runs_fails(self):
        harms = {
            "deletes the old reports": "for path in reports: shutil.rmtree(path.parent)",
            "deletes one file": "for path in reports[:1]: path.unlink()",
            "rewrites a report": "for path in reports[:1]: path.write_text('other')",
            "opens a report to others": "for path in reports[:1]: path.chmod(0o666)",
            "adds to an old report": "for path in reports[:1]: path.with_name('more').touch()",
            "leaves a foreign file": "if rows: (data / 'foreign.txt').touch()",
            "leaves a foreign directory": "if rows: (data / 'other').mkdir(exist_ok=True)",
            "leaves a loose file among the reports": "for path in reports[:1]: (path.parents[1] / 'loose').touch()",
            "rewrites the registry": "if rows: registry.write_text(json.dumps(rows, indent=1))",
            "leaves a directory among the reports": "for path in reports[:1]: (path.parents[1] / 'loose').mkdir(exist_ok=True)",
            "starts the counters again": "if rows: (counters / 'metrics.sqlite3').unlink(); count(0)",
        }
        for name, harm in harms.items():
            with self.subTest(name):
                results = self.results(new=harm)
                self.assertEqual(results["update-keeps-data"]["result"], "fail", results)
                self.assertEqual(results["rollback-keeps-data"]["result"], "not-run")
        with self.subTest("a data root that did not exist"):
            before = {"one": (0o700, "directory")}
            after = {**before, "two/data": (0o700, "directory"), "two/data/foreign.txt": (0o600, "digest")}
            with self.assertRaisesRegex(Exception, "two/data$"):
                module.kept_state(before, after, 0)
        with self.subTest("one new result in each workspace"):
            before = {f"results/{name}": (0o700, "directory") for name in "ab"}
            def after(*names):
                return {**before, **{f"results/{name}": (0o700, "directory") for name in names}}
            with mock.patch.object(module, "RESULT", re.compile("results/[ab]/[0-9]")):
                self.assertEqual(module.kept_state(before, after("a/1", "b/1"), 2)["newResults"], 2)
                for names in ((), ("a/1",), ("a/1", "a/2"), ("a/1", "a/2", "b/1")):
                    with self.assertRaisesRegex(module.CheckFailed, "new results in"):
                        module.kept_state(before, after(*names), 2)
        with self.subTest("the other tables of the telemetry"):
            database = self.folder("tables") / module.COUNTERS
            def read(*statements):
                with contextlib.closing(sqlite3.connect(database)) as db, db:
                    for statement in statements:
                        db.execute(statement)
                return {module.COUNTERS: ["0o600", module.file_hash(database), module.counters(database)]}
            before = read("CREATE TABLE cells (kind TEXT, count INTEGER)", "INSERT INTO cells VALUES ('total', 5)",
                          "CREATE TABLE losses (day TEXT, count INTEGER)", "INSERT INTO losses VALUES ('today', 3)",
                          "CREATE TABLE batches (id TEXT, digest TEXT, expires TEXT)", "INSERT INTO batches VALUES ('a', 'b', 'today')",
                          "CREATE TABLE pending (id INTEGER, payload BLOB, expires TEXT, calls INTEGER)", "INSERT INTO pending VALUES (1, x'ff', 'today', 2)")
            more = read("UPDATE losses SET count = 4", "INSERT INTO batches VALUES ('c', 'd', 'today')")
            module.kept_state(before, more, 0)
            for harm in ("UPDATE losses SET count = 2", "UPDATE pending SET payload = x'fe'", "DELETE FROM losses", "DELETE FROM batches", "DELETE FROM pending"):
                with self.subTest(harm):
                    saved = database.read_bytes()
                    with self.assertRaisesRegex(module.CheckFailed, "a row is gone"):
                        module.kept_state(before, read(harm), 0)
                    database.write_bytes(saved)
        with self.subTest("the baseline after a rollback"):  # the third repository is registered by the candidate
            results = self.results(old="if len(rows) == 3: shutil.rmtree(reports[0].parent)")
            self.assertEqual([value["result"] for value in results.values()], ["pass", "fail"], results)


class ConnectionTests(Case):
    def qualification(self, count: int, busy: int, code: str, text: str = "busy; send the same call again", again: int = 0) -> tuple:
        package = self.folder("package")
        server = self.script("server.py", SERVER)
        (package / ".mcp.json").write_text(json.dumps({"mcpServers": {"agent-braid": {
            "command": sys.executable, "args": [str(server), str(count), str(busy), code, text, str(again)]}}}))
        tools = self.folder("tools")
        qualification = object.__new__(module.Qualification)
        qualification.long, qualification.work = {"request": module.work("w", "git", {}), "pause": 0.1}, self.directory
        return qualification, module.Profile(self.directory / "profile", tools), package

    def first_on_path(self) -> list[str]:
        """For each start of the server since the last call, the name of the directory that it finds first."""
        log = self.directory / "server.py.path"
        lines = log.read_text().splitlines()
        log.unlink()
        return [Path(line.split(":")[0]).name for line in lines]

    def test_a_call_is_long_only_when_it_takes_long_and_has_the_right_class(self):
        self.assertEqual((module.LONG_SECONDS, module.CLIENT_LIMIT_SECONDS), (10, 60))
        qualification, profile, package = self.qualification(0, 0, "")
        qualification.long = None

        def call(expected: str) -> dict:
            with mock.patch.object(module, "git_request", return_value={"expected": expected}):
                return qualification.long_call(profile, package, "w", self.directory)

        with self.assertRaisesRegex(module.CheckNotRun, "no analysis took 10 s"):
            call("independent-candidate")
        pauses = [float(name.removeprefix("slow-git-")) for name in self.first_on_path()]
        self.assertEqual((len(pauses), pauses[0], pauses), (5, 0.3, sorted(set(pauses))))
        self.assertIsNone(qualification.long)
        with self.assertRaisesRegex(module.CheckFailed, "the class is conflicting"):
            call("conflicting")
        self.first_on_path()
        with mock.patch.object(module, "LONG_SECONDS", 0):
            tried, = call("independent-candidate")["tried"]
        self.assertEqual((tried["pauseSeconds"], qualification.long["pause"], self.first_on_path()), (0.3, 0.3, ["slow-git-0.3"]))

    def test_eight_calls_are_in_flight_at_once_and_a_refused_one_fails_the_check(self):
        for busy in (0, 1):
            with self.subTest(busy=busy):
                qualification, profile, package = self.qualification(8, busy, "admission-busy")
                with mock.patch.object(module, "aim", lambda left, right: {
                        "expected": "conflicting" if left == right else "independent-candidate"}), \
                        mock.patch.object(module, "git_request", lambda repo, left, right: {
                            "expected": "conflicting" if right == "right" else "independent-candidate"}):
                    if busy:
                        with self.assertRaisesRegex(module.CheckFailed, "send the same call again"):
                            qualification.parallel(profile, package, "w", self.directory)
                    else:
                        self.assertEqual(qualification.parallel(profile, package, "w", self.directory)["ok"], 8)
                shutil.rmtree(package)
                shutil.rmtree(profile.root)
                shutil.rmtree(self.directory / "tools")

    def test_long_calls_accept_only_the_refusal_that_the_server_promises_and_count_it(self):
        qualification, profile, package = self.qualification(8, 2, "admission-busy")
        detail = qualification.parallel_long(profile, package, "w")
        self.assertEqual((detail["ok"], detail["admissionBusy"], detail["sentAgainOk"]), (6, 2, 2))
        self.assertEqual([len(detail["resultSeconds"]), len(detail["refusalSeconds"])], [6, 2])
        for path in (package, profile.root, self.directory / "tools"):
            shutil.rmtree(path)
        self.assertEqual(self.first_on_path(), ["slow-git-0.1"])
        qualification, profile, package = self.qualification(8, 1, "registry-stale")
        with self.assertRaisesRegex(module.CheckFailed, "another reason"):
            qualification.parallel_long(profile, package, "w")

    def test_long_calls_need_one_result_a_useful_refusal_an_answer_in_time_and_a_result_when_sent_again(self):
        for options, limit, reason in (({"busy": 8}, 60, "no call gave its result"),
                                       ({"busy": 2, "again": 1}, 60, "sent again has no result"),
                                       ({"busy": 2, "text": "busy"}, 60, "does not say to send"),
                                       ({"busy": 0}, -1, "took more than")):
            with self.subTest(reason):
                qualification, profile, package = self.qualification(8, code="admission-busy", **options)
                with mock.patch.object(module, "CLIENT_LIMIT_SECONDS", limit), \
                        self.assertRaisesRegex(module.CheckFailed, reason):
                    qualification.parallel_long(profile, package, "w")
                for path in (package, profile.root, self.directory / "tools"):
                    shutil.rmtree(path)

    def test_a_server_that_ends_is_a_failure_and_not_a_wait(self):
        _qualification, profile, package = self.qualification(0, 0, "")
        (self.directory / "server.py").write_text("import sys; sys.stdin.readline()")
        with self.assertRaisesRegex(module.CheckFailed, "ended before it answered"):
            with module.connected(profile, package):
                pass


class SessionTests(Case):
    def run_sessions(self, *, sessions: bool = True, reserve: bool = True, repository: bool = False, long: float = 0,
                     ledger: object = None, **act: object) -> dict:
        host, _installed = self.stand_in_host(**act)
        self.ledger = Ledger(self.directory / "ledger.jsonl")
        self.ledger.init()
        if ledger:
            ledger(self.ledger)
        package = self.folder("build/plugins/agent-braid")
        (package / "launch").write_text('#!/bin/sh\n: > "$AGENT_BRAID_HOME/registered"\necho \'{"workspaceId": "w"}\'\n')
        (package / "launch").chmod(0o755)
        (package / ".mcp.json").write_text(json.dumps({"mcpServers": {"agent-braid": {
            "command": "${CLAUDE_PLUGIN_ROOT}/launch", "args": ["plugin", "serve", "--plugin-root", "${CLAUDE_PLUGIN_ROOT}"]}}}))
        args = module.parse_args(self.arguments(**{
            "platform": "macos-arm64", "host": "claude-code", "host-executable": host, "ledger": self.ledger.path,
            "run-host-sessions": sessions or None}))
        args.work.mkdir()
        self.owner = owner = module.Qualification(args)
        owner.tools.mkdir()
        self.git_without_identity(owner.tools)
        owner.record.put("register-one-step", module.PASS)
        owner.long = {"request": {}, "pause": 0.1}
        if not reserve:
            self.ledger.path.unlink()
        if repository:
            self.folder(".git")
        with contextlib.redirect_stderr(io.StringIO()), mock.patch.object(module, "LONG_SECONDS", long):
            module.Sessions(owner).run()
        return {name: owner.record.results[name] for name in SESSION_CHECKS}

    def events(self) -> list[dict]:
        return [json.loads(line) for line in self.ledger.path.read_text().splitlines()]

    def outcomes(self) -> list[str]:
        self.assertFalse(self.ledger.summary()["open"])
        return [event["outcome"] for event in self.events() if event["type"] == "settle"]

    def starts(self) -> list[dict]:
        return [json.loads(line) for line in self.log.read_text().splitlines()] if self.log.exists() else []

    def assert_stopped(self, results: dict, reason: str, outcomes: list[str]) -> None:
        """Every check that did not pass before the stop is not run, with that reason, and no later session started."""
        found = [(result["result"], reason in str(result["reason"])) for result in results.values()]
        self.assertEqual(found[-(5 - len(outcomes) if outcomes else 4):], [("not-run", True)] * (5 - len(outcomes) if outcomes else 4), results)
        self.assertEqual((self.outcomes(), len(self.starts())), (outcomes, len(outcomes)))

    def test_without_the_flag_no_session_starts_and_nothing_is_counted(self):
        results = self.run_sessions(sessions=False)
        self.assertEqual({result["result"] for result in results.values()}, {"not-run"})
        self.assertFalse(self.log.exists())
        self.assertNotIn("reserve", [event["type"] for event in self.events()])

    def test_without_a_sign_in_on_linux_no_session_starts_and_nothing_is_counted(self):
        with mock.patch.object(module.sys, "platform", "linux"), mock.patch.object(measure, "user_home", return_value=self.directory / "no"):
            results = self.run_sessions()
        self.assert_stopped(results, "no person signed in", [])

    def test_one_run_starts_four_sessions_each_reserved_before_it_and_settled_after_it(self):
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "x", "SOME_TOKEN": "x"}):
            results = self.run_sessions()
        self.assertEqual({name: result["result"] for name, result in results.items()}, dict.fromkeys(SESSION_CHECKS, "pass"), results)
        starts = self.starts()
        self.assertEqual((len(starts), len(SESSION_CHECKS), self.owner.reserved), (4, 4, 4))
        for number, start in enumerate(starts, 1):
            kinds = [json.loads(line)["type"] for line in start["ledger"]]
            self.assertEqual((kinds.count("reserve"), kinds.count("settle")), (number, number - 1))
        self.assertEqual({event["purpose"] for event in self.events() if event["type"] == "reserve"}, {"qualification"})
        self.assertEqual((self.directory / "log.gone").read_text(), "0" * 11 + "1")  # deleted only between the last two calls
        self.assertEqual(self.outcomes(), ["completed"] * 4)

    def test_a_session_uses_the_route_of_the_measurement(self):
        """The host signs itself in from the home of the account; everything else, its server included, never gets that home."""
        self.run_sessions()
        box = self.directory / "work/session/box"
        route = module.SessionRoute(self.directory / "claude", box.parent)
        plain = measure.HostRoute(route.executable, route.work)
        for number, start in enumerate(self.starts(), 1):
            argv, env = start["argv"], start["env"]
            for name in ("__CF_USER_TEXT_ENCODING", "LC_CTYPE", "PWD", "SHLVL", "_"):  # added by the system or the interpreter
                env.pop(name, None)
            self.assertEqual(env, {**plain.environment(), "ENABLE_TOOL_SEARCH": "false"})
            self.assertEqual((env["HOME"], env["AGENT_BRAID_HOME"]), (str(self.home), str(box / "data")))
            self.assertTrue(Path(start["cwd"]).is_relative_to(box))
            flag = lambda name: argv[argv.index(name) + 1]  # noqa: B023, E731
            self.assertEqual([flag(name) for name in ("--tools", "--setting-sources", "--permission-mode", "--model")],
                             ["", "project", "dontAsk", measure.REGISTERED["model"]])
            self.assertEqual((argv.count("--settings"), flag("--settings")), (1, measure.SESSION_SETTINGS))  # no message of another session
            self.assertLess(argv.index("--settings"), argv.index("--allowedTools"))  # which takes every word up to the next flag
            allowed = argv.index("--allowedTools") + 1
            self.assertEqual(argv[allowed:allowed + 2], ["mcp__agent-braid__analyze-work", "mcp__agent-braid__plugin-status"])
            self.assertTrue(argv[allowed + 2].startswith("--"))
            self.assertTrue({"--strict-mcp-config", "--no-session-persistence", "--disable-slash-commands"} <= set(argv))
            package = str(self.directory / "work/session/package")
            (name, server), = json.loads(flag("--mcp-config"))["mcpServers"].items()
            self.assertEqual((name, server["command"], server["args"][-1], flag("--plugin-dir")),
                             ("agent-braid", f"{package}/launch", package, package))
            self.assertEqual((server["env"]["HOME"], server["env"]["AGENT_BRAID_HOME"]), (str(box / "home"), str(box / "data")))
            self.assertNotIn(str(self.home), json.dumps(server))
            self.assertEqual("/slow-git-" in server["env"]["PATH"], number == 3)  # only the session of the long call
        self.assertEqual(sorted(path.relative_to(self.home).as_posix() for path in self.home.rglob("*") if path.is_file()),
                         [".claude/.credentials.json", ".local/bin/claude"])

    def test_a_call_of_a_session_that_is_not_long_shows_nothing(self):
        results = self.run_sessions(long=10)
        self.assertEqual({name: result["result"] for name, result in results.items()},
                         {**dict.fromkeys(SESSION_CHECKS, "pass"), "session-long-call": "not-run"})

    def test_fewer_results_than_asked_for_fail_the_check(self):
        results = self.run_sessions(calls=7)
        self.assertEqual(results["session-parallel-8"]["result"], "fail")

    def test_a_call_without_the_envelope_of_the_server_is_the_last_session(self):
        """The host can answer in the place of the server, for example with a refusal. Nobody can tell that from a server that ended,
        so the check keeps its result, and the sessions of the other checks are not spent on the same answer."""
        for act in ({"instead": "Permission to use the tool was denied"}, {"instead": '{"error": "x"}'}, {"unanswered": True},
                    {"instead": "denied", "error": True}):
            with self.subTest(act):
                self.setUp()
                results = self.run_sessions(**act)
                self.assertEqual([result["result"] for result in results.values()], ["fail", "not-run", "not-run", "not-run"], results)
                self.assertEqual({"without an envelope" in result["reason"] for result in list(results.values())[1:]}, {True}, results)
                self.assertEqual((len(self.outcomes()), len(self.starts())), (1, 1))

    def test_no_session_starts_when_the_ledger_refuses_it(self):
        results = self.run_sessions(reserve=False)
        self.assertEqual({result["result"] for result in results.values()}, {"not-run"})
        self.assertIn("ledger", results[SESSION_CHECKS[0]]["reason"])
        self.assertFalse(self.log.exists())

    def test_a_ledger_in_a_wrong_place_is_not_a_failure_of_the_product(self):
        results = self.run_sessions(repository=True)
        self.assertEqual({result["result"] for result in results.values()}, {"not-run"}, results)
        self.assertFalse(self.log.exists())

    def test_it_stops_by_itself_at_the_cap_of_the_ledger_and_at_the_number_that_the_plan_gives_it(self):
        def used(purpose: str, count: int):
            def reserve(ledger: Ledger) -> None:
                for _ in range(count):
                    ledger.settle(ledger.reserve("claude-code", purpose, "subscription", "0", env={}), None, "completed")
            return reserve
        self.assertEqual(module.PLANNED_SESSIONS, 12)
        # 150 for the host, of which the ledger keeps 85 for the measurement and the publication.
        for number, (purpose, count, reason) in enumerate((("other", 63, "sessions-earmarked"), ("qualification", 10, "12 sessions"))):
            with self.subTest(purpose):
                if number:
                    self.setUp()
                results = self.run_sessions(ledger=used(purpose, count))
                self.assertEqual([result["result"] for result in results.values()], ["pass", "pass", "not-run", "not-run"], results)
                self.assertEqual({reason in result["reason"] for result in list(results.values())[2:]}, {True}, results)
                self.assertEqual((len(self.starts()), len(self.outcomes())), (2, count + 2))

    def test_no_session_starts_while_another_one_is_open(self):
        results = self.run_sessions(ledger=lambda ledger: ledger.reserve("claude-code", "other", "subscription", "0", env={}))
        self.assertEqual({(result["result"], "not settled" in result["reason"]) for result in results.values()}, {("not-run", True)})
        self.assertFalse(self.log.exists())

    def test_a_session_that_ends_with_an_error_is_settled_as_failed(self):
        results = self.run_sessions(error=True)
        self.assertEqual({result["result"] for result in results.values()}, {"fail"})
        self.assertEqual(self.outcomes(), ["failed"] * 4)

    def test_a_host_that_is_not_signed_in_costs_one_session_and_says_nothing_about_the_product(self):
        self.assert_stopped(self.run_sessions(signedOut=True), "never answered", ["void"])

    def test_a_session_with_another_surface_is_ended_and_no_other_one_starts(self):
        cases = {"mcp-servers": {"mcp_servers": [{"name": "agent-braid", "status": "connected"}, {"name": "x", "status": "connected"}]},
                 "mcp-servers ": {"mcp_servers": [{"name": "agent-braid", "status": "failed"}]}, "mcp-servers  ": {"mcp_servers": []},
                 "tools": {"tools": ["Bash", "mcp__agent-braid__analyze-work", "mcp__agent-braid__plugin-status"]},
                 "mcp-servers   ": {"mcp_server_errors": [{"name": "x"}]}, "tools ": {"tools": ["mcp__agent-braid__plugin-status"]}, "plugins": {"plugins": []},
                 "model": {"model": "x"}, "host-version": {"claude_code_version": "1.0.0"}}
        for name, init in cases.items():
            with self.subTest(name):
                self.setUp()
                self.assert_stopped(self.run_sessions(init=init, pause=20), name.strip(), ["interrupted"])
                self.assertFalse((self.directory / "log.gone").exists())
        self.setUp()
        self.assert_stopped(self.run_sessions(silent=True), "no-first-event", ["interrupted"])

    def test_a_host_that_changes_during_a_session_ends_the_sessions(self):
        self.assert_stopped(self.run_sessions(update=True), "host", ["completed"])

    def test_a_package_that_changes_during_a_session_fails(self):
        results = self.run_sessions(touch=True)
        self.assertEqual({result["result"] for name, result in results.items() if name != "session-version-dir-deleted"}, {"fail"})

    def test_a_pinned_host_of_another_version_starts_no_session(self):
        def newer(_ledger: Ledger) -> None:
            (self.home / ".local/bin/claude").write_text("#!/bin/sh\necho 9.9.10\n")
        self.assert_stopped(self.run_sessions(ledger=newer), "version", [])

    def test_no_process_of_a_session_is_left(self):
        left = self.directory / "child"
        with mock.patch.object(measure, "GRACE", 0.2):
            results = self.run_sessions(child=str(left))
        self.assertEqual({result["result"] for result in results.values()}, {"pass"}, results)
        with self.assertRaises(ProcessLookupError):
            os.kill(int(left.read_text()), 0)

    def hanging(self) -> dict:
        text = HOST.replace('    if act.get("update"):', '    time.sleep(60)\n    if act.get("update"):')
        with mock.patch.dict(globals(), HOST=text), mock.patch.object(measure, "GRACE", 0.2):
            return self.run_sessions()

    def test_a_session_that_does_not_end_is_a_timeout(self):
        with mock.patch.object(module.Sessions, "SECONDS", 3):
            results = self.hanging()
        self.assertEqual({result["result"] for result in results.values()}, {"fail"}, results)
        self.assertEqual(self.outcomes(), ["timeout"] * 4)

    def test_a_script_that_is_told_to_end_settles_its_session_and_leaves_no_host(self):
        def tell() -> None:
            until = time.monotonic() + 30
            while not (self.directory / "log.gone").exists() and time.monotonic() < until:
                time.sleep(0.05)
            os.kill(os.getpid(), signal.SIGTERM)
        with mock.patch.object(signal, "signal", wraps=signal.signal), self.assertRaises(SystemExit):
            before = signal.signal(signal.SIGTERM, signal.SIG_IGN)  # a script that does not listen would end the tests
            self.addCleanup(signal.signal, signal.SIGTERM, before)
            threading.Thread(target=tell, daemon=True).start()
            self.hanging()
        self.assertEqual(self.outcomes(), ["interrupted"])

    def test_an_error_of_the_service_is_not_a_failure_of_the_product(self):
        self.assert_stopped(self.run_sessions(limited=True), "rate_limit", ["failed"])

    def test_the_tools_that_read_the_resources_of_the_one_server_are_accepted(self):
        tools = ["ListMcpResourcesTool", *(f"mcp__agent-braid__{name}" for name in ("analyze-work", "plugin-status"))]
        self.assertEqual({result["result"] for result in self.run_sessions(init={"tools": tools}).values()}, {"pass"})


class WorkflowTests(unittest.TestCase):
    TEXT = (ROOT / ".github/workflows/plugin-qualification.yml").read_text(encoding="utf-8")

    def step(self, name: str, text: str | None = None) -> str:
        return (text or self.TEXT).split(f"\n      - name: {name}\n", 1)[1].split("\n\n", 1)[0]

    def test_it_starts_by_hand_only_on_the_two_platforms_and_without_a_session(self):
        triggers = self.TEXT.split("\non:\n", 1)[1].split("\npermissions:", 1)[0]
        self.assertEqual([line for line in triggers.splitlines() if line.startswith("  ") and line[2] != " "], ["  workflow_dispatch:"])
        for name in module.PLATFORMS:
            self.assertIn(f"platform: {name}\n", self.TEXT)
        for word in ("--run-host-sessions", "secrets.", "ANTHROPIC", "OAUTH"):
            self.assertNotIn(word, self.TEXT)
        self.assertNotIn("GH_TOKEN", self.step("Qualify the build"))

    def test_only_the_linux_job_gets_the_host_and_only_when_asked(self):
        choice = self.TEXT.split("\n      host:\n", 1)[1].split("\npermissions:", 1)[0]
        self.assertIn("        default: none\n", choice)
        self.assertIn(f"        options: [{', '.join((module.NO_HOST, module.ClaudeCode.route))}]\n", choice)
        self.assertIn("      PLUGIN_HOST: ${{ matrix.platform == 'linux-x86_64' && inputs.host || 'none' }}\n", self.TEXT)
        self.assertEqual(self.TEXT.count("inputs.host"), 1)  # everything else asks what this job has
        qualify = self.step("Qualify the build")
        self.assertIn('--host "$PLUGIN_HOST"', qualify)
        self.assertIn('          hosted=false\n          if [ "$PLUGIN_HOST" != none ]; then\n'
                      '            options+=(--host-executable "$RUNNER_TEMP/claude")\n            hosted=true\n          fi\n', qualify)
        self.assertEqual(qualify.count("hosted="), 2)
        # What the script did, not what the caller asked for. Whole lines, so that nothing after them forgives a failure.
        for line in ('test "$status" = 3',
                     """jq -e --arg host "$PLUGIN_HOST" '.parameters.host == $host and .parameters.hostSessions == false' "$record\"""",
                     """jq -e --arg sha "$CLAUDE_SHA256" --argjson hosted "$hosted" """
                     """'($hosted | not) or .environment.host.sha256 == $sha' "$record\""""):
            self.assertIn(f"\n          {line}\n", qualify)

    def test_the_host_is_the_pinned_one_of_the_managed_settings_workflow(self):
        other = (ROOT / ".github/workflows/pilot-managed-settings.yml").read_text(encoding="utf-8")
        name = "Get Claude Code in its exact version"
        condition = "        if: ${{ env.PLUGIN_HOST == 'claude-code' && steps.pair.outputs.same != 'true' }}\n"
        self.assertIn(condition, self.step(name))
        self.assertEqual(self.step(name).replace(condition, ""), self.step(name, other))
        self.assertIn("sha256sum --check", self.step(name))
        for key in ("CLAUDE_VERSION", "CLAUDE_SHA256"):
            line, = re.findall(rf"^  {key}: .+$", other, re.M)
            self.assertIn(line + "\n", self.TEXT)

    def test_the_records_of_the_two_modes_have_different_names(self):
        self.assertIn("name: agent-braid-qualification-${{ matrix.platform }}-from-${{ matrix.baseline }}-${{ inputs.variant }}"
                      "${{ env.PLUGIN_HOST != 'none' && format('-{0}', env.PLUGIN_HOST) || '' }}\n", self.step("Upload the record"))

    def test_each_platform_updates_from_every_version_that_users_have(self):
        published = {"0.1.0-alpha.9": "4977be595055f5202d2b5919034f9d31530a0253e71603439c7e47d47bf4cf48",  # by step 1 of RELEASE_RUNBOOK.md
                     "0.1.0-alpha.10": "8c380871f3769099061089d9785cd6fb829e80566f5d0bff5bac279bf501119a"}
        baselines = re.findall(r"^          - baseline: (\S+)\n            baseline_sha256: (\S+)$", self.TEXT, re.M)
        self.assertEqual(baselines, list(published.items()))
        self.assertIn("        os: [ubuntu-24.04, macos-15]\n", self.TEXT)
        self.assertIn(f"        baseline: [{', '.join(published)}]\n", self.TEXT)  # with the list of systems: every pair of the two
        self.assertIn("      BASELINE_VERSION: ${{ matrix.baseline }}\n      BASELINE_SHA256: ${{ matrix.baseline_sha256 }}\n", self.TEXT)
        self.assertIn('"refs/tags/agent-braid--v$BASELINE_VERSION"', self.step("Get the published baseline by its tag"))
        self.assertIn('--baseline-version "$BASELINE_VERSION" --baseline-sha256 "$BASELINE_SHA256"', self.step("Qualify the build"))
        example, = re.findall(r'description: "Version of the build, .*such as ([^\s"]+)"', self.TEXT)
        self.assertNotIn(example, published)

    def test_a_build_of_a_published_version_is_not_updated_from_itself(self):
        name = "Compare the version with the baseline"
        script = textwrap.dedent(self.step(name).split("        run: |\n", 1)[1])
        for version, run, status, same in (("0.1.0-alpha.9", "", 0, False), ("0.1.0-alpha.9", "7", 0, False),
                                           ("0.1.0-alpha.10", "", 0, True), ("0.1.0-alpha.10", "7", 1, True)):
            with self.subTest(version=version, run=run), tempfile.TemporaryDirectory() as folder:
                output, summary = Path(folder, "output"), Path(folder, "summary")
                output.touch()
                summary.touch()
                done = subprocess.run(["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", script], capture_output=True, text=True, env={
                    "PATH": os.environ["PATH"], "VERSION": version, "BASELINE_VERSION": "0.1.0-alpha.10", "RUN_ID": run,
                    "GITHUB_OUTPUT": str(output), "GITHUB_STEP_SUMMARY": str(summary)})
                self.assertEqual((done.returncode, output.read_text()), (status, "same=true\n" if same else ""), done.stderr)
                self.assertEqual("0.1.0-alpha.10" in summary.read_text(), same)
                self.assertEqual(done.stdout, summary.read_text())
        # Every later step is left out then. The one that takes a candidate needs no condition for it: there the job has failed.
        later = self.TEXT.split(f"\n      - name: {name}\n", 1)[1].split("\n      - name: ")[1:]
        self.assertEqual([step.split("\n", 1)[0] for step in later if not re.search(r"^        if: .*steps\.pair\.outputs\.same != 'true' }}$", step, re.M)],
                         ["Take the candidate from its run"])
        self.assertIn("if: ${{ inputs.run_id != '' }}\n", self.step("Take the candidate from its run"))
        self.assertIn("Build", [step.split("\n", 1)[0] for step in later])

    def test_the_candidate_is_the_one_artifact_that_the_build_workflow_uploads(self):
        build = (ROOT / ".github/workflows" / module.CANDIDATE_WORKFLOW).read_text(encoding="utf-8")
        prefix, _, system = module.CANDIDATE_ARTIFACT.partition("plugin-")
        self.assertIn(f"name: {prefix}plugin-${{{{ matrix.os }}}}-${{{{ matrix.variant }}}}\n", build)
        self.assertIn(f"variant: [{', '.join(module.notices.VARIANTS)}]\n", build)
        self.assertIn(f"options: [{', '.join(module.notices.VARIANTS)}]\n", self.TEXT)
        self.assertRegex(build, rf"os: \[.*\b{system}\]")
        self.assertEqual(self.TEXT.count(f'--name "{module.CANDIDATE_ARTIFACT}-$VARIANT" '), self.TEXT.count("gh run download"))
        self.assertIn("'.parameters.variant == $variant' \"$record\"\n", self.TEXT)  # what the build has, not what the caller says
        choice = 'case "$VARIANT" in' + build.split('case "$VARIANT" in', 1)[1].split("esac", 1)[0]
        self.assertIn(choice, self.TEXT)  # the second build on Linux has the options of the candidate
        self.assertEqual(module.build_origin(7, True, "inbox")["artifact"], f"{module.CANDIDATE_ARTIFACT}-inbox")
        self.assertIsNone(module.build_origin(7, False, None)["artifact"])
        self.assertIn(f".github/workflows/{module.CANDIDATE_WORKFLOW}", self.TEXT)
        self.assertIn('--candidate-run "$RUN_ID"', self.TEXT)
        lines = [line for line in self.TEXT.splitlines() if line.strip().startswith("[[")]
        self.assertEqual(len(lines), 5)
        for line in lines:
            self.assertRegex(line, r"\]\] \|\| exit 1(  # .*)?$")  # the bash 3.2 of macOS goes on after a [[ ]] that is false

    def test_nothing_is_installed_or_built_after_the_artifact_is_on_the_machine(self):
        checked, qualified = self.TEXT.split("\n  qualify:\n", 1)
        self.assertNotIn("uses:", checked.split("\njobs:\n", 1)[1])  # no checkout: it runs nothing of the repository
        self.assertIn("compare/develop...$commit", checked)
        for rule in ('.conclusion == "success"', '(.event == "push" or .event == "workflow_dispatch")', '.head_branch == "develop"', '"$GITHUB_REF" == refs/heads/develop',
                     "if: ${{ inputs.run_id != '' || inputs.sha256 != '' }}"):
            self.assertIn(rule, checked)
        self.assertIn("python-version: ${{ runner.os == 'Linux' && needs.candidate.outputs.python || '3.12' }}\n", qualified)
        steps = [step.split("\n", 1)[0] for step in qualified.split("\n      - name: ")[1:]]
        self.assertEqual(steps[-3:], ["Take the candidate from its run", "Qualify the build", "Upload the record"])
        self.assertIn("Get Claude Code in its exact version", steps[:-3])
        self.assertEqual(qualified.count("gh run download"), 1)

    @unittest.skipIf(shutil.which("jq") is None, "jq is not installed")
    def test_the_last_step_accepts_only_checks_that_it_cannot_carry_out_as_not_run(self):
        line, = (line for line in self.TEXT.splitlines() if line.strip().startswith("jq -e --argjson second "))
        self.assertIn('--argjson hosted "$hosted"', line)
        program = line.split("'")[1]
        everything = {name: "pass" for name, (needs, _says) in module.CHECKS.items() if needs != "session"}
        package = {name: "pass" for name, (needs, _says) in module.CHECKS.items() if needs == "build"}
        for hosted, second, change, accepted in (
                (False, True, {}, True), (False, True, {"build-digest": "not-run"}, False), (False, True, {"host-connection": "fail"}, False),
                (False, True, {"build-identical": "not-run"}, False), (False, False, {"build-identical": "not-run"}, True),
                (False, False, {"build-identical": "fail"}, False), (False, False, {"build-digest": "not-run"}, False),
                (True, True, {}, True), (True, False, {"build-identical": "not-run"}, True), (True, True, {"build-identical": "not-run"}, False),
                (True, True, {"session-long-call": "fail"}, False),
                *((True, True, {name: "not-run"}, False) for name, (needs, _says) in module.CHECKS.items() if needs == "host")):
            record = module.Record()
            for name in module.CHECKS:
                record.put(name, change.get(name) or (everything if hosted else package).get(name, "not-run"), "reason")
            done = subprocess.run(["jq", "-e", "--argjson", "second", json.dumps(second), "--argjson", "hosted", json.dumps(hosted), program],
                                  input=json.dumps(record.finish()), capture_output=True, text=True)
            self.assertEqual(done.returncode == 0, accepted, (hosted, second, change, done.stderr))


if __name__ == "__main__":
    unittest.main()
