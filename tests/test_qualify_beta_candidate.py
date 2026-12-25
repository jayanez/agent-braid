# SPDX-License-Identifier: AGPL-3.0-only
"""The qualification script: results, exit status, isolation, stdio client and session ledger. No host and no real package."""

from __future__ import annotations

import contextlib
import io
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from scripts import qualify_beta_candidate as module
from scripts.beta_session_ledger import Ledger
from scripts.build_native_plugin import tree_digest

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

# A host in print mode. Each prompt gives the number of tool calls that it asks for; the log has the state of the ledger.
HOST = """#!{python}
import json, os, sys
from pathlib import Path
with open({log!r}, "a") as log:
    log.write(json.dumps({{"argv": sys.argv[1:], "home": os.environ["HOME"], "git": os.environ["GIT_CONFIG_GLOBAL"], "path": os.environ["PATH"], "names": sorted(os.environ),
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
            "interactions": [{{"classification": "independent-candidate" if "apart" in text else "conflicting"}}]}}}}}}
        for kind, part in (("assistant", {{"type": "tool_use", "id": str(number), "name": name, "input": {{}}}}),
                           ("user", {{"type": "tool_result", "tool_use_id": str(number),
                                     "content": [{{"type": "text", "text": json.dumps(value)}}]}})):
            print(json.dumps({{"type": kind, "message": {{"content": [part]}}}}), flush=True)
    print(json.dumps({{"type": "result", "is_error": {error}}}), flush=True)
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
        if message["method"] == "tools/call":
            result = data / "results" / message["params"]["arguments"]["workspaceId"] / uuid.uuid4().hex
            result.mkdir(parents=True)
            (result / "report.json").write_text(result.name)
            count(1)
        if "id" in message:
            print(json.dumps({{"jsonrpc": "2.0", "id": message["id"], "result": {{"structuredContent": {{
                "status": "ok", "summary": "", "result": {{"report": {{"executionAuthorization": False, "interactions": [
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

    def git_without_identity(self, tools: Path) -> None:
        """Git as on a machine whose account names nobody: it uses a configured identity or none."""
        (tools / "git").write_text(f'#!/bin/sh\nexec "{shutil.which("git")}" -c user.useConfigOnly=true "$@"\n')
        (tools / "git").chmod(0o755)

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
            record.put(name, module.PASS)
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
            data = "Library/Application Support/AgentBraid" if sys.platform == "darwin" else ".local/share/agent-braid"
            (package / "launch").write_text(PRODUCT.format(python=sys.executable, data=data, version=version, harm=harm))
            (package / "launch").chmod(0o755)
            (package / ".mcp.json").write_text(json.dumps({"mcpServers": {"agent-braid": {
                "command": "${CLAUDE_PLUGIN_ROOT}/launch", "args": ["serve"]}}}))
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
    def run_sessions(self, *, sessions: bool = True, calls: int = 8, reserve: bool = True, repository: bool = False,
                     error: bool = False, long: float = 0) -> dict:
        self.log, self.ledger = self.directory / "log", self.directory / "ledger.jsonl"
        Ledger(self.ledger).init()
        package = self.folder("build/plugins/agent-braid")
        (package / "launch").write_text('#!/bin/sh\necho \'{"workspaceId": "w"}\'\n')
        (package / "launch").chmod(0o755)
        host = self.script("claude", HOST.format(python=sys.executable, log=str(self.log), ledger=str(self.ledger), calls=calls, error=error))
        args = module.parse_args(self.arguments(**{
            "platform": "macos-arm64", "host": "claude-code", "host-executable": host, "ledger": self.ledger,
            "session-home": self.folder("session-home"), "run-host-sessions": sessions or None}))
        args.work.mkdir()
        owner = module.Qualification(args)
        owner.tools.mkdir()
        self.git_without_identity(owner.tools)
        owner.record.put("register-one-step", module.PASS)
        owner.long = {"request": {}, "pause": 0.1}
        if not reserve:
            self.ledger.unlink()
        if repository:
            self.folder(".git")
        with contextlib.redirect_stderr(io.StringIO()), mock.patch.object(module, "LONG_SECONDS", long):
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
            self.assertEqual(start["git"], str(self.directory / "work/session/home/.gitconfig"))
            self.assertFalse({name for name in start["names"] if "KEY" in name or "TOKEN" in name})
            self.assertEqual(start["argv"][start["argv"].index("--tools") + 1], "")
            self.assertEqual("/slow-git-" in start["path"], number == 3)  # only the session of the long call
        self.assertEqual((self.directory / "log.gone").read_text(), "0" * 11 + "1")  # deleted only between the last two calls
        self.assertEqual([event["outcome"] for event in self.events() if event["type"] == "settle"], ["completed"] * 4)

    def test_a_call_of_a_session_that_is_not_long_shows_nothing(self):
        results = self.run_sessions(long=10)
        self.assertEqual({name: result["result"] for name, result in results.items()},
                         {**dict.fromkeys(SESSION_CHECKS, "pass"), "session-long-call": "not-run"})

    def test_fewer_results_than_asked_for_fail_the_check(self):
        results = self.run_sessions(calls=7)
        self.assertEqual(results["session-parallel-8"]["result"], "fail")

    def test_no_session_starts_when_the_ledger_refuses_it(self):
        results = self.run_sessions(reserve=False)
        self.assertEqual({result["result"] for result in results.values()}, {"not-run"})
        self.assertIn("ledger", results[SESSION_CHECKS[0]]["reason"])
        self.assertFalse(self.log.exists())

    def test_a_ledger_in_a_wrong_place_is_not_a_failure_of_the_product(self):
        results = self.run_sessions(repository=True)
        self.assertEqual({result["result"] for result in results.values()}, {"not-run"}, results)
        self.assertIn("ledger-inside-repository", results[SESSION_CHECKS[0]]["reason"])
        self.assertFalse(self.log.exists())

    def test_a_session_that_ends_with_an_error_is_settled_as_failed(self):
        results = self.run_sessions(error=True)
        self.assertEqual({result["result"] for result in results.values()}, {"fail"})
        self.assertEqual([event["outcome"] for event in self.events() if event["type"] == "settle"], ["failed"] * 4)


class WorkflowTests(unittest.TestCase):
    TEXT = (ROOT / ".github/workflows/plugin-qualification.yml").read_text(encoding="utf-8")

    def test_it_starts_by_hand_only_on_the_two_platforms_without_a_host(self):
        triggers = self.TEXT.split("\non:\n", 1)[1].split("\npermissions:", 1)[0]
        self.assertEqual([line for line in triggers.splitlines() if line.startswith("  ") and line[2] != " "], ["  workflow_dispatch:"])
        for name in module.PLATFORMS:
            self.assertIn(f"platform: {name}\n", self.TEXT)
        self.assertIn("--host none", self.TEXT)
        self.assertNotIn("--run-host-sessions", self.TEXT)
        self.assertNotIn("secrets.", self.TEXT)

    def test_the_candidate_is_the_one_artifact_that_the_build_workflow_uploads(self):
        build = (ROOT / ".github/workflows" / module.CANDIDATE_WORKFLOW).read_text(encoding="utf-8")
        prefix, _, system = module.CANDIDATE_ARTIFACT.partition("plugin-")
        self.assertIn(f"name: {prefix}plugin-${{{{ matrix.os }}}}\n", build)
        self.assertRegex(build, rf"os: \[.*\b{system}\]")
        self.assertIn(f"--name {module.CANDIDATE_ARTIFACT} ", self.TEXT)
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
        self.assertEqual(qualified.count("gh run download"), 1)

    @unittest.skipIf(shutil.which("jq") is None, "jq is not installed")
    def test_the_last_step_accepts_only_checks_that_it_cannot_carry_out_as_not_run(self):
        line, = (line for line in self.TEXT.splitlines() if line.strip().startswith("jq -e --argjson second "))
        program = line.split("'")[1]
        for change, second, accepted in (({}, True, True), ({"build-digest": "not-run"}, True, False),
                                         ({"host-connection": "fail"}, True, False), ({"build-identical": "not-run"}, True, False),
                                         ({"build-identical": "not-run"}, False, True), ({"build-identical": "fail"}, False, False),
                                         ({"build-digest": "not-run"}, False, False)):
            record = module.Record()
            for name, (needs, _says) in module.CHECKS.items():
                record.put(name, change.get(name, "pass" if needs == "build" else "not-run"), "reason")
            done = subprocess.run(["jq", "-e", "--argjson", "second", json.dumps(second), program],
                                  input=json.dumps(record.finish()), capture_output=True, text=True)
            self.assertEqual(done.returncode == 0, accepted, (change, second, done.stderr))


if __name__ == "__main__":
    unittest.main()
