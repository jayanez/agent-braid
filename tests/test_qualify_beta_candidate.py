# SPDX-License-Identifier: AGPL-3.0-only
"""The qualification script: results, exit status, isolation, stdio client and session ledger. No host and no real package."""

from __future__ import annotations

import contextlib
import io
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from scripts import qualify_beta_candidate as module
from scripts.beta_session_ledger import Ledger
from scripts.build_native_plugin import tree_digest

ROOT = Path(__file__).resolve().parents[1]
HERE = next((name for name, system in module.PLATFORMS.items() if system == (platform.system(), platform.machine())), None)
SESSION_CHECKS = [name for name, (needs, _says) in module.CHECKS.items() if needs == "session"]

# A server that answers only when it has read COUNT calls, in the opposite order, so that a client that waits for each
# answer never finishes. The first BUSY calls are refused with CODE. After that round every call is answered at once.
SERVER = """import json, sys
count, busy, code = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
held = []
def answer(message, refused):
    params = message["params"]
    pair = params["arguments"]["request"].get("expected", "conflicting")
    value = {"status": "refused", "summary": "busy; send the same call again", "result": {"code": code}} if refused else {
        "status": "ok", "summary": "", "result": {"report": {"executionAuthorization": False,
                                                             "interactions": [{"classification": pair}]}}}
    print(json.dumps({"jsonrpc": "2.0", "id": message["id"], "result": {"structuredContent": value}}), flush=True)
for line in sys.stdin:
    message = json.loads(line)
    if message["method"] == "initialize":
        print(json.dumps({"jsonrpc": "2.0", "id": message["id"], "result": {}}), flush=True)
    elif message["method"] == "tools/call":
        if count == 0:
            answer(message, False)
            continue
        held.append(message)
        if len(held) == count:
            for index, item in reversed(list(enumerate(held))):
                answer(item, index < busy)
            count = 0
"""

# A host in print mode. Each prompt gives the number of tool calls that it asks for; the log has the state of the ledger.
HOST = """#!{python}
import json, os, sys
from pathlib import Path
with open({log!r}, "a") as log:
    log.write(json.dumps({{"argv": sys.argv[1:], "home": os.environ["HOME"], "names": sorted(os.environ),
                          "ledger": Path({ledger!r}).read_text().splitlines()}}) + "\\n")
package = sys.argv[sys.argv.index("--plugin-dir") + 1]
number = 0
for line in sys.stdin:
    text = json.loads(line)["message"]["content"]
    for _ in range({calls} if "eight times" in text else 1):
        number += 1
        with open({log!r} + ".gone", "a") as log:
            log.write(str(int(not os.path.exists(package))))
        name = "mcp__plugin_agent-braid_agent-braid__analyze-work"
        value = {{"status": "ok", "summary": "", "result": {{"report": {{
            "executionAuthorization": False,
            "interactions": [{{"classification": "independent-candidate" if "wide-" in text else "conflicting"}}]}}}}}}
        for kind, part in (("assistant", {{"type": "tool_use", "id": str(number), "name": name, "input": {{}}}}),
                           ("user", {{"type": "tool_result", "tool_use_id": str(number),
                                     "content": [{{"type": "text", "text": json.dumps(value)}}]}})):
            print(json.dumps({{"type": kind, "message": {{"content": [part]}}}}), flush=True)
    print(json.dumps({{"type": "result", "is_error": False}}), flush=True)
"""


class Case(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name).resolve()

    def folder(self, name: str) -> Path:
        (self.directory / name).mkdir(parents=True)
        return self.directory / name

    def script(self, name: str, text: str) -> Path:
        path = self.directory / name
        path.write_text(text, encoding="utf-8")
        path.chmod(0o755)
        return path

    def arguments(self, **changes: object) -> list[str]:
        for name in ("build", "baseline"):
            (self.directory / name).mkdir(exist_ok=True)
        values = {"version": "0.1.0-alpha.10", "platform": HERE, "host": "none", "build": self.directory / "build",
                  "build-sha256": "0" * 64, "baseline": self.directory / "baseline", "baseline-sha256": "1" * 64,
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
        for changes, reason in (
                ({"platform": other}, "not this machine"), ({"host": "codex"}, "not written yet"),
                ({"host": "claude-code"}, "needs --host-executable"), ({"run-host-sessions": True}, "no sessions"),
                (sessions, "needs --ledger"), ({**sessions, "ledger": ledger, "session-home": Path.home()}, "home of the user"),
                ({**sessions, "ledger": ledger, "session-home": Path.home().parent}, "home of the user"),
                ({"build": self.directory / "missing"}, "does not exist"), ({"work": self.directory}, "already exists"),
                ({"output": self.directory / "work/record.json"}, "directory of --output"),
                ({"second-build": self.directory / "build"}, "the build itself"), ({"version": "0.1.0-alpha.9"}, "are the same")):
            with self.subTest(reason=reason, changes=sorted(changes)):
                code, errors = self.main(**changes)
                self.assertEqual(code, 64)
                self.assertIn(reason, errors)
                self.assertFalse((self.directory / "work").exists() or (self.directory / "record.json").exists())

    def test_another_build_fails_its_check_and_no_other_check_runs_on_it(self):
        (self.folder("build") / "file").write_text("x")
        code, _errors = self.main()
        record = json.loads((self.directory / "record.json").read_text())
        self.assertEqual((code, record["exitCode"], record["status"]), (1, 1, "failed"))
        self.assertEqual(record["failed"], ["build-digest", "baseline-digest"])
        self.assertEqual(record["counts"]["pass"], 0)
        self.assertEqual(len(record["checks"]), len(module.CHECKS))
        self.assertTrue(all(check["reason"] for check in record["checks"]))
        self.assertNotIn(str(self.directory), json.dumps(record))
        self.assertFalse((self.directory / "work").exists())

    def test_an_error_of_the_script_leaves_a_record_with_its_reason(self):
        def accept(self, name, action, after=()):
            self.put(name, module.PASS)
            return True
        with mock.patch.object(module.Record, "run", accept), \
                mock.patch.object(module, "unpack_source", side_effect=OSError(f"no space in {self.directory}/work")):
            code, _errors = self.main()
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

    def test_changed_data_is_seen(self):
        before = {"registry.json": ["0o600", "a"]}
        self.assertEqual(module.same_state(before, dict(before))["dataPaths"], 1)
        for after in ({}, {"registry.json": ["0o644", "a"]}, {**before, "new": ["0o600", "b"]}):
            with self.assertRaises(module.CheckFailed):
                module.same_state(before, after)


class ConnectionTests(Case):
    def qualification(self, count: int, busy: int, code: str) -> tuple:
        package = self.folder("package")
        server = self.script("server.py", SERVER)
        (package / ".mcp.json").write_text(json.dumps({"mcpServers": {"agent-braid": {
            "command": sys.executable, "args": [str(server), str(count), str(busy), code]}}}))
        tools = self.folder("tools")
        qualification = object.__new__(module.Qualification)
        qualification.long = {"request": module.work("w", "git", {}), "files": 1}
        return qualification, module.Profile(self.directory / "profile", tools), package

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
        for path in (package, profile.root, self.directory / "tools"):
            shutil.rmtree(path)
        qualification, profile, package = self.qualification(8, 1, "registry-stale")
        with self.assertRaisesRegex(module.CheckFailed, "another reason"):
            qualification.parallel_long(profile, package, "w")

    def test_a_server_that_ends_is_a_failure_and_not_a_wait(self):
        _qualification, profile, package = self.qualification(0, 0, "")
        (self.directory / "server.py").write_text("import sys; sys.stdin.readline()")
        with self.assertRaisesRegex(module.CheckFailed, "ended before it answered"):
            with module.connected(profile, package):
                pass


class SessionTests(Case):
    def run_sessions(self, *, sessions: bool = True, calls: int = 8, reserve: bool = True) -> dict:
        self.log, self.ledger = self.directory / "log", self.directory / "ledger.jsonl"
        Ledger(self.ledger).init()
        package = self.folder("build/plugins/agent-braid")
        (package / "launch").write_text('#!/bin/sh\necho \'{"workspaceId": "w"}\'\n')
        (package / "launch").chmod(0o755)
        host = self.script("claude", HOST.format(python=sys.executable, log=str(self.log), ledger=str(self.ledger), calls=calls))
        args = module.parse_args(self.arguments(**{
            "platform": "macos-arm64", "host": "claude-code", "host-executable": host, "ledger": self.ledger,
            "session-home": self.folder("session-home"), "run-host-sessions": sessions or None}))
        args.work.mkdir()
        owner = module.Qualification(args)
        owner.tools.mkdir()
        (owner.tools / "git").symlink_to(shutil.which("git"))
        (owner.tools / "claude").symlink_to(host)
        owner.record.put("register-one-step", module.PASS)
        owner.long = {"request": {}, "files": 2}
        if not reserve:
            self.ledger.unlink()
        with contextlib.redirect_stderr(io.StringIO()), mock.patch.object(module, "LONG_SECONDS", 0):
            module.Sessions(owner).run()
        return {name: owner.record.results[name] for name in SESSION_CHECKS}

    def events(self) -> list[dict]:
        return [json.loads(line) for line in self.ledger.read_text().splitlines()]

    def test_without_the_flag_no_session_starts_and_nothing_is_counted(self):
        results = self.run_sessions(sessions=False)
        self.assertEqual({result["result"] for result in results.values()}, {"not-run"})
        self.assertFalse(self.log.exists())
        self.assertNotIn("reserve", [event["type"] for event in self.events()])

    def test_each_session_is_reserved_before_it_starts_and_settled_after_it(self):
        results = self.run_sessions()
        self.assertEqual({name: result["result"] for name, result in results.items()}, dict.fromkeys(SESSION_CHECKS, "pass"), results)
        starts = [json.loads(line) for line in self.log.read_text().splitlines()]
        self.assertEqual(len(starts), 4)
        for number, start in enumerate(starts, 1):
            kinds = [json.loads(line)["type"] for line in start["ledger"]]
            self.assertEqual((kinds.count("reserve"), kinds.count("settle")), (number, number - 1))
            self.assertEqual(start["home"], str(self.directory / "session-home"))
            self.assertFalse({name for name in start["names"] if "KEY" in name or "TOKEN" in name})
            self.assertEqual(start["argv"][start["argv"].index("--tools") + 1], "")
        self.assertEqual((self.directory / "log.gone").read_text(), "0" * 11 + "1")  # deleted only between the last two calls
        self.assertEqual([event["outcome"] for event in self.events() if event["type"] == "settle"], ["completed"] * 4)

    def test_fewer_results_than_asked_for_fail_the_check(self):
        results = self.run_sessions(calls=7)
        self.assertEqual(results["session-parallel-8"]["result"], "fail")

    def test_no_session_starts_when_the_ledger_refuses_it(self):
        results = self.run_sessions(reserve=False)
        self.assertEqual({result["result"] for result in results.values()}, {"not-run"})
        self.assertIn("ledger", results[SESSION_CHECKS[0]]["reason"])
        self.assertFalse(self.log.exists())


class WorkflowTests(unittest.TestCase):
    TEXT = (ROOT / ".github/workflows/plugin-qualification.yml").read_text(encoding="utf-8")

    def test_it_starts_by_hand_only_on_the_fixed_linux_without_a_host(self):
        triggers = self.TEXT.split("\non:\n", 1)[1].split("\npermissions:", 1)[0]
        self.assertEqual([line for line in triggers.splitlines() if line.startswith("  ") and line[2] != " "], ["  workflow_dispatch:"])
        self.assertIn("runs-on: ubuntu-24.04", self.TEXT)
        self.assertIn("--host none", self.TEXT)
        self.assertNotIn("--run-host-sessions", self.TEXT)
        self.assertNotIn("secrets.", self.TEXT)

    @unittest.skipIf(shutil.which("jq") is None, "jq is not installed")
    def test_the_last_step_accepts_only_checks_that_need_a_host_as_not_run(self):
        line, = (line for line in self.TEXT.splitlines() if line.strip().startswith("jq -e "))
        program = line.split("'")[1]
        for change, accepted in (({}, True), ({"build-digest": "not-run"}, False), ({"host-connection": "fail"}, False)):
            record = module.Record()
            for name, (needs, _says) in module.CHECKS.items():
                record.put(name, change.get(name, "pass" if needs == "build" else "not-run"), "reason")
            done = subprocess.run(["jq", "-e", program], input=json.dumps(record.finish()), capture_output=True, text=True)
            self.assertEqual(done.returncode == 0, accepted, change)


if __name__ == "__main__":
    unittest.main()
