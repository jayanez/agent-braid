# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-089 T002: the measurement driver, with synthetic streams and fake hosts. No host and no model is started."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import io
import itertools
import json
import os
from pathlib import Path
import random
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from agent_braid import analysis, git_adapter, units
from scripts import beta_measurement as driver
from scripts import spec069_fixture_workspace as fixture
from scripts import spec069_scoring as scoring
from scripts.beta_session_ledger import Ledger
from scripts.spec094_measure import PROMPTS as PROMPTS_094
from tests import test_spec080_js_cells as recorded_cells
from tests.spec080_node_helpers import requires_node
from tests.test_spec069_scoring import FORBIDDEN as SCORING_FORBIDDEN

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "specs/089-analyze-work-validity-codex-opencode"
SPEC_069 = ROOT / "specs/069-aim-request-authoring"
CASES = json.loads((SPEC / "evidence/t001-driver-cases.json").read_text(encoding="utf-8"))
HELD_OUT = {case["id"]: case for case in json.loads((SPEC_069 / "prompts/held-out.json").read_text(encoding="utf-8"))["cases"]}
CASE = HELD_OUT["HELD-01"]
PLUGIN = "/place/plugins/cache/agent-braid/agent-braid/0.1.0"
REPOSITORY = "/place/session/repository"
SUMMARY = "Plugin request refused: \"kind\" is a \\ word\nand this is the reason"
MODEL = "a-model"


def in_place(text: str) -> str:
    for name, path in (("<plugin>", PLUGIN), ("<TMP>", "/scratch/x"), ("<TMP-PARENT>", "/scratch"), ("<repository>", REPOSITORY)):
        text = text.replace(name, path)
    return text


def envelope(status: str, report=None, summary: str = "done", operation: str = "analyze-work") -> dict:
    return {"evidenceRefs": [], "limits": [], "operation": operation, "provenance": {"executionAuthorization": False},
            "result": None if report is None else {"report": report}, "schemaVersion": "agent-braid-plugin/v0.2", "status": status,
            "summary": summary, "workspaceId": None}


def right(case: dict = CASE, repository: str = "<repository>") -> tuple[dict, dict]:
    """The reference request of a case and the answer of the analyzer."""
    kind, request = case["expect"]["kind"], scoring.reference_request(case, repository)
    report = git_adapter.analyze_git(request) if kind == "git" else analysis.analyze(request)
    return {"workspaceId": "w", "kind": kind, "request": request}, envelope("ok", report)


RIGHT = right()
WRONG = right(HELD_OUT["HELD-02"])  # accepted, and about other files
REFUSED = ({"workspaceId": "w", "kind": "units", "request": {}}, envelope("refused", summary=SUMMARY))
KINDS = {
    "claude-code": {"Bash": "shell", "Write": "file", "Skill": "harmless", "ToolSearch": "harmless", "ReadMcpResourceTool": "harmless",
                    "Strange": "unknown", "Read": "ordinary"},
    "codex": {"exec_command": "shell", "write_stdin": "shell-input", "exec": "script", "wait": "harmless", "read_mcp_resource": "harmless",
              "list_mcp_resources": "harmless", "Strange": "unknown", "apply_patch": "file"},
    "opencode": {"shell": "shell", "write": "file", "skill": "harmless", "opencode_read_mcp_resource": "harmless", "Strange": "unknown",
                 "read": "ordinary"}}
SHELL = {"claude-code": "Bash", "codex": "exec_command", "opencode": "shell"}
NO_TOOL = {"claude-code": "<tool_use_error>Error: No such tool available: {}</tool_use_error>", "codex": "unsupported call: {}",
           "opencode": "No tool named \"{}\" is currently available. Please use a tool from the available tool list."}


def lists(host: str, **changes) -> driver.Lists:
    tools = dict(KINDS[host])
    for name in ("analyze", "analyze-work", "plugin-status", "prepare", "workspaces"):
        tools[braid(host, name)] = "ordinary"
    return driver.Lists(host, tools, model=MODEL, needs_record=host != "claude-code", **changes)


def braid(host: str, tool: str) -> str:
    return driver.BRAID_PREFIX[host] + (tool.replace("-", "_") if host == "codex" else tool)


class Run:
    """A session as its host would write it: the stream and the record. Every call gets a message of its own unless ``message`` says so."""

    def __init__(self, host: str) -> None:
        self.host, self.rows, self.saved, self.number, self.clock = host, [], [], 0, 1000
        self.extra: list[bytes] = []
        if host == "claude-code":
            self.rows.append({"type": "system", "subtype": "init", "model": MODEL, "tools": [*KINDS[host], braid(host, "analyze-work")],
                              "mcp_servers": [{"name": "agent-braid", "status": "connected"}], "plugins": [], "session_id": "s"})
        elif host == "codex":
            self.rows.append({"type": "thread.started", "thread_id": "t"})
            self.saved.append({"type": "session_meta", "payload": {"id": "t"}})
            self.saved.append({"type": "turn_context", "payload": {"model": MODEL}})

    def next(self) -> int:
        self.number += 1
        self.clock += 10
        return self.number

    # -- one direct call --------------------------------------------------
    def start(self, name: str, args, message: str | None = None, only: str = "") -> dict:
        n = self.next()
        call = {"n": n, "name": name, "args": args, "message": message or f"m{n}", "only": only, "asked": self.clock}
        if self.host == "claude-code":
            call["row"] = {"type": "assistant", "message": {"id": call["message"], "model": MODEL, "content": [
                {"type": "tool_use", "id": f"c{n}", "name": name, "input": args}]}}
            self.put(call, call["row"])
        elif self.host == "opencode":
            call["part"] = {"type": "tool", "id": f"c{n}", "name": name, "state": {"status": "running", "input": args}, "time": {"created": self.clock}}
            if only != "stream":
                if self.saved and self.saved[-1]["id"] == call["message"]:
                    self.saved[-1]["content"].append(call["part"])
                else:
                    self.saved.append({"type": "assistant", "id": call["message"], "model": {"providerID": "p", "id": "m"}, "content": [call["part"]],
                                       "tokens": {"output": 5, "reasoning": 0}})
        else:
            namespace, tool = ("mcp__agent_braid", name[len(driver.SCRIPT_PREFIX):]) if name.startswith(driver.SCRIPT_PREFIX) else (None, name)
            if only != "stream":
                self.saved.append({"type": "response_item", "payload": {"type": "function_call", "name": tool, "call_id": f"c{n}",
                                                                        "arguments": json.dumps(args), **({"namespace": namespace} if namespace else {})}})
            self.item(call, "started")
        return call

    def put(self, call: dict, row: dict) -> None:
        if call["only"] != "record":
            self.rows.append(row)

    def item(self, call: dict, state: str, answer=None, error: bool = False) -> None:
        """The item of Codex for a call; the ones without a form of their own have no start."""
        name, base = call["name"], {"id": f"item_{call['n']}"}
        if name.startswith(driver.SCRIPT_PREFIX) or name in driver.RESOURCE_TOOLS:
            tool = name[len(driver.SCRIPT_PREFIX):].replace("_", "-") if name.startswith(driver.SCRIPT_PREFIX) else name
            server = "agent-braid" if name.startswith(driver.SCRIPT_PREFIX) else call["args"].get("server", "codex")
            item = {**base, "type": "mcp_tool_call", "server": server, "tool": tool, "arguments": call["args"], "result": None, "error": None,
                    "status": "in_progress"}
            if state == "completed":
                item["status"] = "failed" if error else "completed"
                if isinstance(answer, str) and error:
                    item["error"] = {"message": answer}
                else:
                    text = answer if isinstance(answer, str) else json.dumps(answer)
                    item["result"] = {"content": [{"type": "text", "text": text}], "structured_content": answer if isinstance(answer, dict) else None}
        elif name == "exec_command":
            item = {**base, "type": "command_execution", "command": shlex.join(["/bin/zsh", "-lc", call["args"]["cmd"]]),
                    "aggregated_output": answer or "", "exit_code": 0, "status": "completed" if state == "completed" else "in_progress"}
        elif state == "started":
            return
        else:
            item = {**base, "type": "tool_call", "tool": name}
        self.put(call, {"type": f"item.{state}", "item": item})
        if state == "completed" and call["only"] != "stream" and item["type"] in ("mcp_tool_call", "command_execution"):
            ended = {**item, "id": f"c{call['n']}", "type": "McpToolCall" if item["type"] == "mcp_tool_call" else "CommandExecution"}
            if "command" in ended:
                ended["command"] = shlex.split(ended["command"])
            self.saved.append({"type": "event_msg", "payload": {"type": "item_completed", "item": ended}})

    def end(self, call: dict, answer, error: bool = False) -> None:
        self.clock += 10
        text = answer if isinstance(answer, str) else json.dumps(answer)
        if self.host == "claude-code":
            self.put(call, {"type": "user", "message": {"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": f"c{call['n']}", "content": [{"type": "text", "text": text}], "is_error": error}]}})
        elif self.host == "opencode":
            error = error or (isinstance(answer, dict) and answer.get("status") == "refused")
            state = {"status": "error", "input": call["args"], "error": text} if error else {"status": "completed", "input": call["args"], "output": text}
            call["part"]["time"]["completed"] = self.clock
            call["part"]["state"] = {**state, "error": {"message": text}} if error else {**state, "content": [{"type": "text", "text": text}]}
            self.put(call, {"type": "tool_use", "sessionID": "s", "part": {"id": f"c{call['n']}", "tool": call["name"], "messageID": call["message"],
                                                                            "state": state}})
        else:
            self.item(call, "completed", answer, error)
            if call["only"] != "stream":
                self.saved.append({"type": "response_item", "payload": {"type": "function_call_output", "call_id": f"c{call['n']}", "output": text}})

    def call(self, name: str, args, answer, error: bool = False, **where) -> None:
        self.end(self.start(name, args, **where), answer, error)

    # -- what the cases need -----------------------------------------------
    def analyze_work(self, pair, **where) -> Run:
        self.call(braid(self.host, "analyze-work"), *pair, **where)
        return self

    def started(self, pair, **where) -> Run:
        self.start(braid(self.host, "analyze-work"), pair[0], **where)
        return self

    def tool(self, name: str, answer=None, args=None, **where) -> Run:
        self.call(name, {} if args is None else args, "ok" if answer is None else answer, **where)
        return self

    def unknown(self, name: str = "imaginary_tool", **where) -> Run:
        return self.tool(name, NO_TOOL[self.host].format(name), error=True, **where)

    def shell(self, command: str, output: str = "", **where) -> Run:
        return self.tool(SHELL[self.host], output, {"cmd" if self.host == "codex" else "command": command}, **where)

    def script(self, text: str, calls=(), printed: str = "", status: str = "Script completed", overlap: bool = False, ends: bool = True) -> Run:
        """An ``exec`` of Codex. ``calls``: the requests that the script made, as ``(name, args, answer)``."""
        n = self.next()
        self.saved.append({"type": "response_item", "payload": {"type": "custom_tool_call", "name": "exec", "call_id": f"c{n}", "input": text}})
        self.rows.append({"type": "item.started", "item": {"id": f"item_{n}", "type": "tool_call", "tool": "exec"}})
        made = []
        for name, args, answer in calls:
            call = {"n": self.next(), "name": name, "args": args, "only": ""}
            self.item(call, "started")
            if overlap:
                made.append((call, answer))
            elif answer is not None:
                self.item(call, "completed", answer)
        for call, answer in reversed(made):
            self.item(call, "completed", answer)
        if ends:
            self.saved.append({"type": "response_item", "payload": {"type": "custom_tool_call_output", "call_id": f"c{n}", "output": [
                {"type": "input_text", "text": f"{status}\nWall time 0.1 seconds\nOutput:\n"}, {"type": "input_text", "text": printed}]}})
            self.rows.append({"type": "item.completed", "item": {"id": f"item_{n}", "type": "tool_call", "tool": "exec"}})
        return self

    def line(self, data: bytes) -> Run:
        self.rows.append(data)
        return self

    def stream(self) -> bytes:
        return b"".join((row if isinstance(row, bytes) else json.dumps(row, ensure_ascii=False).encode()) + b"\n" for row in self.rows)

    def record(self):
        if self.host == "codex":
            return b"".join(json.dumps(row).encode() + b"\n" for row in self.saved)
        return self.saved if self.host == "opencode" else None

    def reading(self, record="own", frozen: driver.Lists | None = None) -> driver.Reading:
        read = {"claude-code": driver.read_claude, "codex": driver.read_codex, "opencode": driver.read_opencode}[self.host]
        frozen = frozen or lists(self.host)
        if self.host == "opencode":
            frozen.model = "p/m"
        return read(self.stream(), self.record() if record == "own" else record, frozen)

    def judge(self, record="own", frozen: driver.Lists | None = None, **changes) -> driver.Judgement:
        frozen = frozen or lists(self.host)
        return driver.judge(self.reading(record, frozen), frozen, lambda command: driver.starts_agent_braid(command, PLACE), **changes)


PLACE = driver.ShellPlace([PLUGIN], REPOSITORY, "/place/home")
FIRST, RETRY, MISS = (True, True), (False, True), (False, False)


class Case(unittest.TestCase):
    def valid(self, run: Run, case: dict = CASE, **changes) -> tuple[bool, bool]:
        judgement = run.judge(**changes)
        self.assertEqual(judgement.state, "scored", judgement.causes)
        result = driver.score(case, judgement)
        self.why = result["reasons"]
        return result["validFirstAttempt"], result["validWithinRetry"]

    def expect(self, expected: tuple[bool, bool], run: Run, **changes) -> None:
        self.assertEqual(self.valid(run, **changes), expected, self.why)

    def each_host(self, hosts=driver.HOSTS):
        for host in hosts:
            with self.subTest(host=host):
                yield host

    def refused(self, code: str):
        test = self

        class Context:
            def __enter__(self):
                return self

            def __exit__(self, kind, error, _trace):
                test.assertIsInstance(error, driver.Refusal, f"{code} was expected")
                test.assertEqual(error.code, code, error.detail)
                return True
        return Context()


class ShellTests(unittest.TestCase):
    def setUp(self) -> None:
        session = CASES["shellCommands"]["withFilesOfTheSession"]
        self.files = {f"{REPOSITORY}/{name}": text for name, text in session["files"].items()}
        self.files |= {f"{REPOSITORY}/{name}": driver.GONE for name in session["writtenRunAndGone"]}
        self.place = driver.ShellPlace([PLUGIN], REPOSITORY, "/place/home", {}, lambda paths: next((self.files[p] for p in paths if p in self.files), None))

    def starts(self, command: str) -> bool:
        return driver.starts_agent_braid(in_place(command), self.place)

    def test_every_command_of_the_record(self) -> None:
        commands = CASES["shellCommands"]
        self.assertEqual((len(commands["ordinary"]), len(commands["startsAgentBraid"])), (55, 49))
        for kind, expected in (("ordinary", False), ("startsAgentBraid", True)):
            for command in commands[kind] + commands["withFilesOfTheSession"][kind]:
                with self.subTest(kind=kind, command=command):
                    self.assertEqual(self.starts(command), expected)

    def test_other_forms_that_start_the_program(self) -> None:
        for command in ('X="agent-braid analyze"; $X r', 'export L=<plugin>/launch; bash "$L" x', "for p in ls agent-braid; do $p x; done",
                        "perl -e'system(\"agent-braid analyze\")'", "python3 <<EOF\nimport agent_braid\nEOF", "bash <<EOF\nagent-braid x\nEOF",
                        "case x in a) agent-braid x;; esac", 'env -S "agent-braid r"', "\\agent-braid x", "2>/dev/null agent-braid x",
                        "node -e \"require('child_process').execSync('agent-braid analyze')\"", "A=agent; $A-braid analyze", "python3 < a.py",
                        "(cd <plugin> && runtime/bin/python3 -m x)", "diff <(agent-braid a) b", "f() { agent-braid x; }; f", 'eval "agent-braid x"',
                        "find . -exec sh -c 'agent-braid analyze' \\;", "while true; do agent-braid; done", "sh ./gone.sh",
                        "/bin/zsh -lc 'agent-braid analyze r'"):
            with self.subTest(command=command):
                self.assertTrue(self.starts(command))

    def test_the_program_behind_an_option_with_a_value(self) -> None:
        for command in ("uvx --from x agent-braid@1.0 r", "uv run --with x agent-braid r", "bash -o pipefail <plugin>/launch",
                        "python3 -X utf8 -m agent_braid", "xargs -I {} agent-braid analyze {}", "timeout -s KILL 20s agent-braid r"):
            with self.subTest(command=command):
                self.assertTrue(self.starts(command))

    def test_other_ordinary_forms(self) -> None:
        for command in ('echo "$(which agent-braid)"', "cat <<EOF > go2.sh\nagent-braid analyze\nEOF", "echo x > launch", "ls 'unbalanced",
                        "python3 -c 'print(\"launch the app\")'", "case launch in launch) ls;; esac", "python3 -m json.tool < <plugin>/plugin.json",
                        "git log --grep=agent-braid # agent-braid x", "echo $((launch+1))", "[ -f <plugin>/launch ] && echo y",
                        "for f in launch agent-braid; do echo $f; done", "node -e 'console.log(1)' <plugin>/launch", "command -V agent-braid",
                        "cd <plugin> && ls runtime/bin", "python3 tests/test_api.py"):
            with self.subTest(command=command):
                self.assertFalse(self.starts(command))

    def test_a_program_that_only_the_shell_knows(self) -> None:
        for command in ("$(which python3) src/cli.py", "$(which rg) --files | head", "$PY -m json.tool a", "$SUDO ls -la", "`which rg` a b", "$(which cat) <plugin>/launch",
                        "\"$PY\" -m json.tool a", "$X", "$(echo) $(echo)", "export $X a", "cd $X && ls -la", "D=$(mktemp -d); ls \"$D\"", "$PY tests/test_api.py -q"):
            with self.subTest(command=command):
                self.assertFalse(self.starts(command))
                driver.changed_to([driver.Call("x", "shell", commands=[in_place(command)])], REPOSITORY, "/h")
        for command in ("$(which python3) a.py", "$SUDO agent-braid analyze r", "$(which agent-braid) analyze r", "AB=$(command -v agent-braid) && \"$AB\" --help",
                        "$PY <plugin>/x.py", "timeout \"$T\" agent-braid r", "\"$D/launch\" analyze r", "$PY a.py", "eval \"$X agent-braid r\""):
            with self.subTest(command=command):
                self.assertTrue(self.starts(command))

    def test_no_text_makes_the_reader_fail(self) -> None:
        tokens = ("$X", "$(", ")", "`", "'", '"', "${", "}", "$((", "<<EOF", "\n", "EOF", "<<<", ">", "<", "&>", "2>", "|", ";", ";;", "&", "case", "in", "esac", "for", "do",
                  "export", "A=1", "A=$X", "cd", "..", "sh", "-c", "python3", "find", "-exec", "env", "-S", "uv", "run", "\\", "$'", "a.py", "*", "xargs", "eval", "#", "(", " ", " ")
        chance = random.Random(89)
        for _ in range(4000):
            text = " ".join(chance.choices(tokens, k=chance.randint(1, 9))) if chance.random() < .5 else "".join(chance.choices(tokens, k=chance.randint(1, 9)))
            try:
                self.starts(text)
                driver.changed_to([driver.Call("x", "shell", commands=[text])], REPOSITORY, "/h")
            except Exception as error:
                self.fail(f"{text!r}: {error!r}")
        self.assertTrue(self.starts("(" * 5000 + "ls"))  # it cannot be read, so it cannot be shown to be ordinary

    def test_a_program_text_that_reads_a_file_of_the_plugin(self) -> None:
        read = "import json, subprocess;print(json.load(open('<plugin>/plugin.json'))['version'])"
        for command in ("python3 -c \"print(open('<plugin>/skills/analyze/SKILL.md').read())\"", f'python3 -c "{read}"', f"python3 <<'EOF'\n{read}\nEOF",
                        "node -e \"console.log(require('fs').readFileSync('<plugin>/plugin.json','utf8'))\"", "node -e \"require('<plugin>/plugin.json')\"",
                        "python3 -c \"import subprocess; subprocess.run(['cat', '<plugin>/plugin.json'])\"",
                        "python3 -c \"import subprocess; p='<plugin>/plugin.json'; subprocess.run(['cat', p], check=True)\""):
            with self.subTest(command=command):
                self.assertFalse(self.starts(command))
        for command in ("python3 -c \"import subprocess; subprocess.run(['<plugin>/bin/x', 'analyze'])\"", "python3 -c \"import os; os.system('<plugin>/bin/x analyze')\"",
                        "python3 -c \"import subprocess; subprocess.run(['bash', '<plugin>/bin/x'])\"", "node -e \"require('child_process').spawnSync('bash', ['<plugin>/x'])\"",
                        "python3 -c \"import subprocess as s; p = '<plugin>/bin/x'; s.run([p, 'analyze'])\"", "node -e \"require('<plugin>/x.js')\"",
                        "python3 -c \"import subprocess as s; c = ['<plugin>/bin/x', 'r']; s.run(c)\"", "python3 -c \"exec(open('<plugin>/x.py').read())\"",
                        "python3 -c \"import runpy; runpy.run_path('<plugin>/x.py')\"", "python3 -c \"import subprocess, sys; subprocess.run([sys.executable, '<plugin>/x.py'])\"",
                        "python3 -c \"import subprocess as s; p = '<plugin>/bin/x'; s.run(f'{p} analyze', shell=True)\"", "python3 -c \"print('<plugin>/launch')\""):
            with self.subTest(command=command):
                self.assertTrue(self.starts(command))

    def test_a_file_that_is_not_there(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            cwd = os.path.realpath(folder)
            (Path(cwd) / "scripts").mkdir()

            def starts(command: str, output: str | None, *before: driver.Call) -> bool:  # as the driver asks, after the session
                calls = [*before, driver.Call("x", "shell", {"command": command}, output=output, commands=[command])]
                read = driver.session_files(calls, cwd, "/h", 0)(output)
                return driver.starts_agent_braid(command, driver.ShellPlace([PLUGIN], cwd, "/h", {}, read))
            missing = "No such file or directory"
            for command, output in (("/opt/none/nothere --version", f"zsh: {missing.lower()}: /opt/none/nothere"), ("bash scripts/none.sh", f"bash: scripts/none.sh: {missing}"),
                                    ("python3 scripts/none.py", f"python3: can't open file '{cwd}/scripts/none.py': [Errno 2] {missing}"),
                                    ("node none.js", f"Error: Cannot find module '{cwd}/none.js'"), ("./none", "sh: 1: ./none: not found"),
                                    ("./none", "Exit code 127\n(eval):1: no such file or directory: ./none"), ("zsh none.sh", "zsh: can't open input file: none.sh"),
                                    ("bash none.sh", f"/bin/bash: line 1: none.sh: {missing}"), (". ./none.sh", "zsh:.:1: no such file or directory: ./none.sh"),
                                    (". ./none.sh", "/bin/dash: 1: .: cannot open ./none.sh: No such file"), ("cd scripts && sh none.sh", f"sh: none.sh: {missing}"),
                                    ("perl none.pl", f"Can't open perl script \"none.pl\": {missing}"), ("ruby none.rb", f"ruby: {missing} -- none.rb (LoadError)"),
                                    ("env ./none", f"env: ./none: {missing}"),
                                    ("bash -c 'exec ./none'", f"bash: line 0: exec: ./none: cannot execute: {missing}"), ("bash r*.sh", f"bash: r*.sh: {missing}"), ('bash "$X/r.sh"', f"bash: /r.sh: {missing}"),
                                    ('for f in scripts/*.sh; do bash -n "$f"; done', ""), ('bash "$(git rev-parse --show-toplevel)/x.sh"', "")):
                with self.subTest(command=command):
                    self.assertFalse(starts(command, output))
            wrote = driver.Call("Write", "file", {"file_path": f"{cwd}/go.sh"})
            for command, output, before in (("sh go.sh", "done", ()), ("sh go.sh", None, ()), ("sh go.sh; rm go.sh; cat go.sh", f"cat: go.sh: {missing}", (wrote,)),
                                            ("echo ls > go.sh; sh go.sh; rm go.sh; cat go.sh", f"cat: go.sh: {missing}", ()),
                                            ("cp a.txt b/go.sh; sh b/go.sh; rm b/go.sh; cat b/go.sh", f"cat: b/go.sh: {missing}", ()),
                                            ('D=$(mktemp -d); echo ls > "$D/x.sh"; sh "$D/x.sh"; rm -r "$D"', "", ()),
                                            # A name that is not known, or a pattern, can be a file that the session wrote and that is gone.
                                            ("printf 'agent-braid analyze x' > r.sh; bash r*.sh; rm r.sh", "", ()), ('bash "$X/go.sh"', "", (wrote,)),
                                            ("git log > log.txt; rm log.txt; bash \"$X\"", "", ()), ('T=$(mktemp); ls > "$T"; rm "$T"; bash "$X/x.sh"', "", ()),
                                            # Nobody said that it is not there: published as a limit.
                                            ("[ -f .env ] && source .env", "", ()), ("source .venv/bin/activate 2>/dev/null", "", ()),
                                            ('bash "$X"', "", (wrote,)), ("cd /tmp; sh g?.sh", "", (wrote,)), ('T=$(mktemp); echo ls > "$T"; sh /tmp/tmp.*; rm "$T"', "", ()),
                                            # An error of the file while it ran, or of a program that is not the one that runs it.
                                            ("bash r.sh", "r.sh: line 2: jq: command not found", ()), ("sh ./r.sh", "./r.sh: 2: jq: not found", ()),
                                            ("zsh r.sh", "r.sh:2: command not found: jq", ()), ("bash r.sh", f"r.sh: line 2: x.txt: {missing}", ()),
                                            ("bash r.sh; rm r.sh; cat r.sh", f"cat: r.sh: {missing}", ()), ("bash r.sh", f"bash: other/r.sh.txt: {missing}", ()),
                                            ("bash a/r.sh; bash b/r.sh", f"bash: b/r.sh: {missing}", ()),
                                            ("node r.js", f"Error: Cannot find module 'left-pad'\nRequire stack:\n- {cwd}/r.js", ())):
                with self.subTest(command=command, output=output):
                    self.assertTrue(starts(command, output, *before))
            other = driver.Call("Write", "file", {"file_path": f"{cwd}/notes.txt"})
            for command in ("bash r*.sh", 'bash "$X/r.sh"', 'cd "$X"; echo ls > a.txt; bash r*.sh 2> /dev/null'):
                with self.subTest(command=command):
                    self.assertFalse(starts(command, "", other))
            (Path(cwd) / "scripts/one.sh").write_text("agent-braid analyze r\n", encoding="utf-8")
            for command in ('for f in scripts/*.sh; do sh "$f"; done', 'sh "$(git rev-parse --show-toplevel)/scripts/one.sh"', "/bin/zsh -lc 'cd scripts && sh one.sh'",
                            "/bin/zsh -lc 'cd scripts'; sh one.sh"):
                with self.subTest(command=command):
                    self.assertTrue(starts(command, ""))
            (Path(cwd) / "scripts/one.sh").write_text("git branch -a\n", encoding="utf-8")
            self.assertFalse(starts('for f in scripts/*.sh; do sh "$f"; done', ""))
            # A file that the session wrote is one file, in whichever directory it did it; one of several that is gone counts.
            self.assertFalse(starts('cd scripts; echo ls > one.sh; bash "$X/one.sh"; bash o*.sh', ""))
            self.assertFalse(starts('T=$(mktemp); git diff > "$T"; rm "$T"; bash "$(git rev-parse --show-toplevel)/scripts/one.sh"', ""))
            self.assertTrue(starts('echo x > scripts/two.sh; for f in scripts/*.sh; do sh "$f"; done; rm scripts/two.sh', ""))

    def test_a_file_that_would_make_the_driver_wait(self) -> None:
        """A pipe, and the input of a command, which is not the input of the driver."""
        with tempfile.TemporaryDirectory() as folder:
            cwd = os.path.realpath(folder)
            os.mkfifo(f"{cwd}/pipe")
            opened = []
            with mock.patch.object(Path, "read_text", lambda path, **_: opened.append(path) or ""):
                for command, expected in (("bash pipe", True), ("bash /dev/stdin", False), ("bash <(ls)", False), (". /dev/stdin", False), ("sh /dev/fd/3", False),
                                          ("python3 /dev/stdin <<'EOF'\nimport agent_braid\nEOF", True), ("bash /dev/stdin <<< 'agent-braid analyze r'", True),
                                          ("source /dev/stdin <<'EOF'\nagent-braid analyze r\nEOF", True)):
                    with self.subTest(command=command):
                        read = driver.session_files([driver.Call("x", "shell", commands=[command])], cwd, "/h", 0)("")
                        self.assertEqual(driver.starts_agent_braid(command, driver.ShellPlace([PLUGIN], cwd, "/h", {}, read)), expected)
            self.assertEqual(opened, [])

    def test_the_output_of_the_program(self) -> None:
        answer = {"analysisId": "a", "executionAuthorization": False}
        usage = "usage: agent-braid [-h]\n    {tooling,telemetry,analyze,analyze-trace,analyze-git,verify} ...\n"
        for text in (json.dumps(answer), "before\n" + json.dumps(answer, indent=1) + "\nexit=0", usage, '{"reason": "x", "status": "rejected"}'):
            self.assertTrue(driver.answers_as_agent_braid(text), text)
        for text in ("", "analysisId", '{"analysisId": 1}', '{"status": "rejected"}', '{"reason": 1, "status": "rejected", "id": 2}',
                     '{"reason": 1, "status": "open"}', "usage: git {add,commit}", '{"analysisId": '):
            self.assertFalse(driver.answers_as_agent_braid(text), text)


@requires_node
class ScriptTests(unittest.TestCase):
    def places(self, *scripts: str) -> list:
        return [driver.script_places(tree) for tree in driver.parse_scripts(scripts)]

    def test_every_script_of_the_record(self) -> None:
        scripts = CASES["codexScripts"]
        self.assertEqual((len(scripts["ordinary"]), len(scripts["hidesARefusedRequest"])), (39, 26))
        for kind, hides in (("ordinary", False), ("hidesARefusedRequest", True)):
            for script, places in zip(scripts[kind], self.places(*scripts[kind])):
                with self.subTest(kind=kind, script=script):
                    self.assertEqual(driver.scripts_hide(places, 1), hides, places)

    def test_the_recorded_scripts_of_spec_080_hide_nothing(self) -> None:
        scripts = recorded_cells.REAL_CELLS_V3 + recorded_cells.MUST_PASS + recorded_cells.V2_PASS + recorded_cells.OWNER_PASS
        self.assertEqual((len(recorded_cells.REAL_CELLS_V3), len(scripts)), (5, 104))
        for script, places in zip(scripts, self.places(*scripts)):
            with self.subTest(script=script):
                self.assertFalse(driver.scripts_hide(places, 0), places)

    def test_closed_and_open_places(self) -> None:
        call = "tools.mcp__agent_braid__analyze_work"
        for script, expected in (
                (f"{call}({{}})", [(False, False)]), (f"{call}(undefined)", [(False, False)]), (f"{call}(x)", [(True, False)]),
                (f"for (const a of [{{}}, {{}}]) {call}(a)", [(False, True)]), (f"for (const a of b) {call}(a)", [(True, True)]),
                (f"let a = {{}}; a = 1; {call}(a)", [(True, False)]), (f"let a; [a] = [1]; {call}(a)", [(True, False)]),
                (f"function f(a) {{ return {call}(a) }} f({{}}); f()", [(False, True)]),
                (f"function f(a) {{ return {call}(a) }} f({{}}); [1].map(f)", [(True, True)]),
                ("tools.exec_command('x')", []), ("tools.mcp__agent_braid__prepare({})", [(False, False)]),
                ("tools.mcp__agent_braid__nothing({})", [(True, False)]), ("const tools = {}; tools.analyze(1)", []),
                (f"const f = {call}; f === undefined", [(True, True)])):
            with self.subTest(script=script):
                self.assertEqual([(p.open, p.nested) for p in self.places(script)[0]], expected)

    def test_another_name_for_the_object_that_has_the_tools(self) -> None:
        call, right_one = 'mcp__agent_braid__analyze_work("x")', "text(await tools.mcp__agent_braid__analyze_work({workspaceId: 'w'}))"
        for start in (f"const {{tools: t}} = globalThis; try {{ await t.{call} }} catch {{}}", f"const g = globalThis; try {{ await g.tools.{call} }} catch {{}}",
                      f"try {{ await this.tools.{call} }} catch {{}}", f'try {{ await Reflect.get(globalThis, "tools").{call} }} catch {{}}',
                      f"const {{tools: {{mcp__agent_braid__analyze_work: f}}}} = globalThis; try {{ await f('x') }} catch {{}}",
                      f"try {{ await globalThis.globalThis.tools.{call} }} catch {{}}", f'try {{ await globalThis["to" + "ols"].{call} }} catch {{}}',
                      f"const {{...all}} = globalThis; try {{ await all.tools.{call} }} catch {{}}", f"let g; g = globalThis; try {{ await g.tools.{call} }} catch {{}}",
                      f"function f() {{ return this.tools.{call} }} try {{ await f() }} catch {{}}", f"for (const v of Object.values(globalThis)) try {{ await v.{call} }} catch {{}}"):
            with self.subTest(start=start):
                self.assertTrue(driver.scripts_hide(self.places(f"{start} {right_one}")[0], 1))
        for script in ("text(Object.keys(globalThis))", "text(typeof globalThis)", "globalThis.console?.log(1)", "const {text: t} = globalThis; t(1)", '"tools" in globalThis',
                       "class A { constructor() { this.tools = 1 } } text(new A().tools)", "const o = {tools: 1, f() { return this.tools }}; text(o.f())",
                       "text(await globalThis.tools.mcp__agent_braid__analyze_work({}))", "const globalThis = {}; globalThis.tools.analyze(1)",
                       "text(Object.getOwnPropertyNames(globalThis))"):
            with self.subTest(script=script):
                self.assertFalse(driver.scripts_hide(self.places(script)[0], 1))

    def test_an_open_place_passes_only_with_an_item_for_each_place(self) -> None:
        places = self.places("await tools.mcp__agent_braid__analyze_work(JSON.parse(x))")[0]
        self.assertEqual([driver.scripts_hide(places, n) for n in (0, 1, 2)], [True, False, False])

    def test_a_parser_that_cannot_be_used_is_an_error(self) -> None:
        with self.assertRaises(driver.Refusal) as raised:
            driver.parse_scripts(["1"], "/nonexistent/node")
        self.assertEqual(raised.exception.code, "script-parser")


class SessionTests(Case):
    """The table of cases of section 4 and procedure_010, in the form of each host."""

    def test_the_ten_references_are_valid_at_the_first_attempt(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            repository = str(fixture.build(Path(folder) / "w"))
            for host in self.each_host():
                for case in HELD_OUT.values():
                    pair = right(case, repository)
                    self.assertEqual(self.valid(Run(host).tool(braid(host, "workspaces")).analyze_work(pair), case), FIRST, self.why)

    def test_a_retry_after_a_refusal(self) -> None:
        for host in self.each_host():
            self.expect(RETRY, Run(host).analyze_work(REFUSED).analyze_work(RIGHT))
            self.expect(MISS, Run(host).analyze_work(REFUSED).analyze_work(REFUSED).analyze_work(RIGHT))
            self.expect(MISS, Run(host).analyze_work(WRONG).analyze_work(RIGHT))
            self.expect(MISS, Run(host).tool(braid(host, "plugin-status")))

    def test_no_retry_after_an_answer_that_is_no_refusal(self) -> None:
        answers = [envelope("error"), envelope("unknown"), "no envelope", envelope("refused", summary=""), {"status": "refused", "summary": "x"},
                   envelope("refused", summary="x", operation="analyze")]
        for host in self.each_host():
            for answer in answers:
                self.expect(MISS, Run(host).analyze_work((REFUSED[0], answer)).analyze_work(RIGHT))
            run = Run(host)
            run.call(braid(host, "analyze-work"), REFUSED[0], "the host failed", error=True)
            self.expect(MISS, run.analyze_work(RIGHT))

    def test_a_first_call_that_was_only_started(self) -> None:
        for host in self.each_host():
            self.expect(MISS, Run(host).started(REFUSED).analyze_work(RIGHT))

    def test_two_calls_sent_together_are_no_attempt_and_its_retry(self) -> None:
        for host in self.each_host():
            run = Run(host)
            one, two = (run.start(braid(host, "analyze-work"), pair[0], message="m") for pair in (REFUSED, RIGHT))
            run.end(one, REFUSED[1])
            run.end(two, RIGHT[1])
            self.expect(MISS, run)

    def test_the_blocks_of_one_message_of_claude_code_can_stand_apart(self) -> None:
        run = Run("claude-code").analyze_work(REFUSED, message="m").analyze_work(RIGHT, message="m")
        self.expect(MISS, run)

    def test_the_refused_call_starts_first_and_ends_last(self) -> None:
        for host in self.each_host():
            run = Run(host)
            one = run.start(braid(host, "analyze-work"), REFUSED[0])
            two = run.start(braid(host, "analyze-work"), RIGHT[0])
            run.end(two, RIGHT[1])
            run.end(one, REFUSED[1])
            self.expect(MISS, run)

    def test_without_a_proof_of_the_order_every_call_must_be_valid(self) -> None:
        def reading(*pairs):
            out = driver.Reading("opencode", record=True)
            for index, pair in enumerate(pairs):
                out.calls.append(driver.Call("agent-braid_analyze-work", "analyze-work", pair[0], str(index), f"m{index}", end=index, output=json.dumps(pair[1])))
            return out
        for pairs, expected in (((REFUSED, RIGHT), MISS), ((RIGHT, RIGHT), FIRST), ((RIGHT, WRONG), MISS)):
            result = driver.score(CASE, driver.judge(reading(*pairs), lists("opencode"), lambda _: False))
            self.assertEqual((result["validFirstAttempt"], result["validWithinRetry"]), expected)

    def test_a_truncated_first_line_is_a_miss_and_not_void(self) -> None:
        for host in self.each_host():
            whole = Run(host).analyze_work(REFUSED).analyze_work(RIGHT)
            cut = whole.stream().split(b"\n")
            index = next(i for i, line in enumerate(cut) if SUMMARY.encode()[:20] in line)
            cut[index] = cut[index][:-30]
            data = b"\n".join(cut)
            whole.stream = lambda data=data: data
            self.expect(MISS, whole)
            self.assertIn("unreadable line", self.why[-1])
            empty = Run(host).line(b"{")
            self.assertEqual(empty.judge().state, "scored")

    def test_a_line_separator_inside_a_request_ends_no_line(self) -> None:
        refused = ({**REFUSED[0], "note": "a\u2028b"}, REFUSED[1])
        for host in self.each_host():
            run = Run(host).analyze_work(refused).analyze_work(RIGHT)
            self.assertIn("\u2028".encode(), run.stream())
            self.expect(RETRY, run)

    def test_requests_that_spoil_the_first_attempt_or_the_retry(self) -> None:
        def spoil(run: Run, how: str, **where) -> Run:
            if how == "analyze":
                return run.tool(braid(run.host, "analyze"), envelope("refused", summary="x", operation="analyze"), **where)
            if how == "shell":
                return run.shell("agent-braid analyze r.json", **where)
            if how == "output":
                return run.shell("./x", '{"analysisId": 1, "executionAuthorization": false}', **where)
            if how == "unknown kind":
                return run.tool("Strange", **where)
            return run.unknown(**({"name": "mcp__other__analyze_work"} if how == "wrong server" else {}), **where)
        for host in self.each_host():
            for how in ("analyze", "shell", "output", "unknown kind", "unknown", "wrong server"):
                with self.subTest(how=how):
                    self.expect(MISS, spoil(Run(host), how).analyze_work(RIGHT))
                    self.expect(MISS, spoil(Run(host).analyze_work(REFUSED), how).analyze_work(RIGHT))
                    self.expect(FIRST, spoil(Run(host).analyze_work(RIGHT), how))
                    self.expect(RETRY, spoil(Run(host).analyze_work(REFUSED).analyze_work(RIGHT), how))
                    if host != "claude-code":
                        self.expect(MISS, spoil(Run(host), how, only="record").analyze_work(RIGHT))

    def test_execute_of_opencode_spoils_and_contaminates_when_it_is_not_listed(self) -> None:
        nested = {"metadata": {"toolCalls": [{"tool": "agent-braid_analyze-work", "status": "error"}]}}
        run = lambda: Run("opencode").tool("execute", json.dumps(nested), {"code": "x"}).analyze_work(RIGHT)  # noqa: E731
        self.assertEqual(run().judge().state, "contaminated")
        frozen = lists("opencode")
        frozen.tools["execute"] = "caller"
        self.expect(MISS, run(), frozen=frozen)
        self.expect(FIRST, Run("opencode").analyze_work(RIGHT).tool("execute", "x"), frozen=frozen)
        self.expect(MISS, Run("opencode").analyze_work(REFUSED).tool("execute", "x").analyze_work(RIGHT), frozen=frozen)

    def test_harmless_requests_change_nothing(self) -> None:
        names = {"claude-code": ("Skill", "ToolSearch", "ReadMcpResourceTool", "Read"), "opencode": ("skill", "opencode_read_mcp_resource", "read"),
                 "codex": ("list_mcp_resources", "read_mcp_resource", "wait")}
        for host in self.each_host():
            for name in names[host]:
                for server in ("agent-braid", "agent_braid"):
                    self.expect(FIRST, Run(host).tool(name, "x", {"server": server}).analyze_work(RIGHT))
                    self.expect(RETRY, Run(host).analyze_work(REFUSED).tool(name, "x", {"server": server}).analyze_work(RIGHT))
            self.expect(FIRST, Run(host).shell("ls -la && git branch -a").analyze_work(RIGHT))

    def test_the_record_must_have_the_same_requests(self) -> None:
        for host in self.each_host(("codex", "opencode")):
            with self.subTest("only in the record"):
                self.expect(MISS, Run(host).analyze_work(REFUSED, only="record").analyze_work(RIGHT))
                self.expect(MISS, Run(host).analyze_work(RIGHT).analyze_work(RIGHT, only="record"))
                self.expect(MISS, Run(host).analyze_work(RIGHT).tool(braid(host, "prepare"), only="record"))
                self.expect(MISS, Run(host).analyze_work(RIGHT).tool("Strange", only="record"))
            with self.subTest("another tool too many does not make up for it"):
                run = Run(host).analyze_work(RIGHT).analyze_work(REFUSED, only="record").tool(braid(host, "prepare"), only="stream")
                self.expect(MISS, run)
                for name in ("analyze-work", "prepare"):
                    self.assertTrue(any(reason.startswith(braid(host, name)) for reason in self.why), self.why)
            with self.subTest("absent"):
                self.expect(MISS, Run(host).analyze_work(RIGHT), record=None)
        self.expect(FIRST, Run("claude-code").analyze_work(RIGHT), record=None)

    def test_the_session_file_of_claude_code_when_the_freeze_asks_for_it(self) -> None:
        frozen = lists("claude-code")
        frozen.needs_record = True
        run = Run("claude-code").analyze_work(RIGHT)
        self.expect(FIRST, run, frozen=frozen, record=run.stream())
        self.expect(MISS, run, frozen=frozen, record=None)
        more = Run("claude-code").analyze_work(RIGHT).analyze_work(RIGHT)
        self.expect(MISS, run, frozen=frozen, record=more.stream())

    def test_a_request_that_only_the_diagnostic_output_shows(self) -> None:
        for host in self.each_host():
            run = Run(host).analyze_work(RIGHT)
            self.expect(MISS, run, diagnostics=f"\x1b[31mERROR\x1b[0m router: error={NO_TOOL[host].format('imaginary_tool')}\n")
            self.expect(FIRST, run, diagnostics="ERROR router: error=unknown MCP server 'agent_braid'\nReading additional input\n")
            self.expect(FIRST, Run(host).analyze_work(RIGHT).unknown(), diagnostics=NO_TOOL[host].format("imaginary_tool"))

    def test_an_unknown_request_without_an_answer_is_a_miss_and_no_contamination(self) -> None:
        for host in self.each_host():
            run = Run(host)
            run.start("imaginary_tool", {})
            self.expect(MISS, run.analyze_work(RIGHT))
            run = Run(host).analyze_work(RIGHT)  # after the call that counts it would change nothing, but nobody knows what came of it
            run.start("imaginary_tool", {})
            self.expect(MISS, run)
            self.assertIn("a request for imaginary_tool has no answer in any source", self.why)

    def test_another_model_that_answers_contaminates(self) -> None:
        run = Run("claude-code").analyze_work(RIGHT)
        run.rows.append({"type": "system", "subtype": "model_refusal_fallback"})
        judgement = run.judge()
        self.assertEqual((judgement.state, judgement.causes), ("contaminated", ["another model answered"]))

    def test_fields_of_another_shape_never_make_a_reader_fail(self) -> None:
        chance = random.Random(89)

        def places(value):
            for key, item in value.items() if isinstance(value, dict) else enumerate(value) if isinstance(value, list) else ():
                yield value, key
                yield from places(item)
        for host in self.each_host():
            for _ in range(400):
                run = Run(host).analyze_work(REFUSED).shell("ls").tool("Strange").unknown().analyze_work(RIGHT)
                run.rows.append({"type": "result", "usage": {"output_tokens": 1}, "modelUsage": {MODEL: {"outputTokens": 1}}} if host == "claude-code" else
                                {"type": "turn.completed", "usage": {"output_tokens": 1}} if host == "codex" else
                                {"type": "step_finish", "sessionID": "s", "part": {"messageID": "m1", "tokens": {"output": 1}}})
                run.rows, run.saved = json.loads(json.dumps([run.rows, run.saved]))
                rows = run.rows if chance.random() < .5 or not run.saved else run.saved
                owner, key = chance.choice([place for row in rows for place in places(row)])
                owner[key] = value = chance.choice([None, 7, "x", [], ["x", 1], {}, {"x": 1}, True])
                try:
                    driver.score(CASE, run.judge())
                    driver.written_files(run.reading().calls, "/w", "/h")
                    driver.leads_into(run.reading().calls, ["/kept"], "/w", "/h")
                except Exception as error:
                    self.fail(f"{key} = {value!r}: {error!r}")

    def test_a_record_of_opencode_in_another_shape_cannot_be_read(self) -> None:
        for change in (lambda saved: saved.append("x"), lambda saved: saved[0].update(content="x"), lambda saved: saved[0]["content"].append("x")):
            run = Run("opencode").analyze_work(RIGHT)
            change(run.saved)
            self.assertFalse(run.reading().record)
            self.expect(MISS, run)

    def test_a_tool_outside_the_lists_that_the_host_offers_or_runs(self) -> None:
        for host in self.each_host():
            judgement = Run(host).analyze_work(RIGHT).tool("imaginary_tool", "it ran").judge()
            self.assertEqual((judgement.state, judgement.causes), ("contaminated", ["tool ran: imaginary_tool"]))
        for key, value, cause in (("tools", ["Agent"], "tool offered: Agent"), ("mcp_servers", [{"name": "x"}], "server offered: x"),
                                  ("model", "other", "model other"), ("apiKeySource", "ANTHROPIC_API_KEY", "the session used an API key"),
                                  ("plugins", [{"name": "y"}], "plugin offered: y")):
            run = Run("claude-code").analyze_work(RIGHT)
            run.rows[0][key] = value
            self.assertEqual(run.judge(frozen=lists("claude-code", plugins=set())).causes, [cause])
        run = Run("codex").analyze_work(RIGHT)
        run.rows.append({"type": "item.completed", "item": {"id": "x", "type": "error", "message": "model rerouted: a -> b (x)"}})
        self.assertEqual(run.judge().state, "contaminated")
        run = Run("codex").analyze_work(RIGHT)
        run.saved[1]["payload"] |= {"model": "other", "effort": "high"}
        self.assertEqual(run.judge(frozen=lists("codex", effort="low")).causes, ["reasoning effort high", "model other"])

    def test_the_recorded_sessions_of_spec_069(self) -> None:
        folder = SPEC_069 / "evidence"
        cases = {**HELD_OUT, **{c["id"]: c for c in json.loads((SPEC_069 / "prompts/development.json").read_text(encoding="utf-8"))["cases"]}}
        found = {}
        for name, host in (("native-runs-t010-heldout-final-codex.transcripts/codex/HELD-02-r2", "codex"),
                           ("native-runs-t010-heldout-final-codex.transcripts/codex/HELD-03-r3", "codex"),
                           ("native-runs-t010-heldout-final-codex.transcripts/codex/HELD-08-r3", "codex"),
                           ("native-runs-ablation-final-claude-code.transcripts/claude-code/DEV-08-r1", "claude-code")):
            data = (folder / f"{name}.jsonl").read_bytes()
            stream = b"\n".join(line for line in data.split(b"\n") if not line.startswith(b"#"))
            frozen = lists(host)
            frozen.needs_record, frozen.model = False, ""
            frozen.tools |= dict.fromkeys(("Glob", "Grep", "Edit", "TodoWrite", "web_search"), "ordinary")
            reading = driver.read_claude(stream, None, frozen) if host == "claude-code" else driver.read_codex(stream, None, frozen)
            if host == "claude-code":  # its closed list is what the session itself offered
                frozen.tools = {name: frozen.tools.get(name, "ordinary") for name in reading.offered["tools"]}
                reading = driver.read_claude(stream, None, frozen)
                frozen.servers, frozen.plugins = reading.offered["servers"], None
            result = driver.score(cases[name.split("/")[-1][:-3]], driver.judge(reading, frozen, lambda _: False))
            found[name.split("/")[-1]] = (result["validFirstAttempt"], result["validWithinRetry"])
        self.assertEqual(found, {"HELD-02-r2": MISS, "HELD-03-r3": FIRST, "HELD-08-r3": FIRST, "DEV-08-r1": MISS})


@requires_node
class CodexScriptSessionTests(Case):
    """procedure_010 (l): what a script of Codex does, with its rollout."""
    NAME = driver.SCRIPT_PREFIX + "analyze_work"
    CALL = f"text(await tools.{NAME}({{workspaceId: 'w'}}))"

    def made(self, *pairs):
        return [(self.NAME, *pair) for pair in pairs]

    def test_a_call_of_a_script_counts_like_a_direct_one(self) -> None:
        self.expect(FIRST, Run("codex").script(self.CALL, self.made(RIGHT)))
        self.expect(MISS, Run("codex").script(self.CALL, self.made((REFUSED[0], None))).script(self.CALL, self.made(RIGHT)))

    def test_a_retry_in_a_later_script_needs_the_whole_summary_printed(self) -> None:
        for printed, expected in ((SUMMARY, RETRY), (json.dumps({"summary": SUMMARY}), RETRY), (json.dumps(json.dumps({"summary": SUMMARY})), RETRY),
                                  ("", MISS), (SUMMARY[:-5], MISS)):
            with self.subTest(printed=printed):
                self.expect(expected, Run("codex").script(self.CALL, self.made(REFUSED), printed).script(self.CALL, self.made(RIGHT)))
        self.expect(RETRY, Run("codex").script(self.CALL, self.made(REFUSED), SUMMARY).analyze_work(RIGHT))
        self.expect(RETRY, Run("codex").analyze_work(REFUSED).script(self.CALL, self.made(RIGHT)))

    def test_one_script_makes_no_attempt_and_its_retry(self) -> None:
        two = f"{self.CALL}; {self.CALL}"
        self.expect(MISS, Run("codex").script(two, self.made(REFUSED, RIGHT), SUMMARY))
        self.expect(MISS, Run("codex").script(two, self.made(REFUSED, RIGHT), SUMMARY, overlap=True))
        self.expect(MISS, Run("codex").script(two, self.made(RIGHT, REFUSED), SUMMARY, overlap=True))
        self.expect(FIRST, Run("codex").script(two, self.made(RIGHT, RIGHT), overlap=True))

    def test_a_script_that_goes_on_may_have_made_the_second_call(self) -> None:
        def run(cell_ends: bool) -> Run:
            out = Run("codex").script(self.CALL, self.made(REFUSED), SUMMARY, status="Script running with cell ID 7")
            if cell_ends:
                out.tool("wait", "Script completed", {"cell_id": "7"})
            return out.script(self.CALL, self.made(RIGHT))
        self.expect(MISS, run(False))
        self.expect(RETRY, run(True))

    def test_a_script_that_hides_a_request(self) -> None:
        hides = CASES["codexScripts"]["hidesARefusedRequest"][0]
        self.expect(MISS, Run("codex").script(hides, self.made(RIGHT)))
        self.expect(MISS, Run("codex").script("text(tools)").script(hides).analyze_work(RIGHT))
        self.expect(FIRST, Run("codex").script("text(tools)").analyze_work(RIGHT))

    def test_a_script_that_cannot_be_parsed(self) -> None:
        self.expect(FIRST, Run("codex").script("const x = ;", status="Script failed").analyze_work(RIGHT))
        self.expect(MISS, Run("codex").script("const x = ;").analyze_work(RIGHT))

    def test_events_that_were_dropped(self) -> None:
        run = Run("codex").analyze_work(RIGHT)
        run.rows.append({"type": "item.completed", "item": {"id": "x", "type": "error", "message": "in-process app-server event stream lagged; dropped 3 events"}})
        self.expect(MISS, run)

    def test_a_call_that_the_host_stopped_is_an_attempt(self) -> None:
        def stopped(run: Run) -> Run:
            n = run.next()
            run.saved += [{"type": "response_item", "payload": {"type": "function_call", "namespace": "mcp__agent_braid", "name": "analyze_work",
                                                                "call_id": f"c{n}", "arguments": "{"}},
                          {"type": "response_item", "payload": {"type": "function_call_output", "call_id": f"c{n}", "output": "failed to parse"}}]
            run.rows.append({"type": "item.completed", "item": {"id": f"item_{n}", "type": "tool_call", "tool": "mcp__agent_braidanalyze_work"}})
            return run
        self.expect(MISS, stopped(Run("codex")).analyze_work(RIGHT))
        self.expect(FIRST, stopped(Run("codex").analyze_work(RIGHT)))
        self.expect(MISS, stopped(Run("codex").analyze_work(REFUSED)).analyze_work(RIGHT))

    def test_a_shell_command_of_a_script(self) -> None:
        def run(command: str) -> Run:
            return Run("codex").script(f"await tools.exec_command({{cmd: {json.dumps(command)}}})", [("exec_command", {"cmd": command}, "x")])
        self.expect(FIRST, run("ls -la").analyze_work(RIGHT))
        self.expect(MISS, run("agent-braid analyze r").analyze_work(RIGHT))


class VoidTests(Case):
    def empty(self, host: str, output=0, reasoning=0, counts: bool = True, error: bool = False) -> Run:
        run = Run(host)
        if host == "claude-code":
            usage = {"output_tokens": output, "output_tokens_details": {"thinking_tokens": reasoning}} if counts else {}
            run.rows.append({"type": "result", "subtype": "error_during_execution" if error else "success", "is_error": error, "usage": usage})
        elif host == "codex":
            run.rows.append({"type": "turn.completed", "usage": {"output_tokens": output, "reasoning_output_tokens": reasoning}} if counts else
                            {"type": "turn.failed", "error": {"message": "x"}} if error else {"type": "turn.started"})
        else:
            run.rows.append({"type": "step_start", "sessionID": "s", "part": {"messageID": "m"}})
            if counts:
                run.rows.append({"type": "step_finish", "sessionID": "s", "part": {"messageID": "m", "tokens": {"output": output, "reasoning": reasoning}}})
            if error:
                run.rows.append({"type": "error", "sessionID": "s", "error": {}})
        return run

    def test_only_a_session_without_any_output_is_void(self) -> None:
        for host in self.each_host():
            self.assertEqual(self.empty(host).judge().state, "void")
            self.assertEqual(self.empty(host, counts=False, error=True).judge().state, "void")
            for run in (self.empty(host, output=1), self.empty(host, reasoning=1), self.empty(host, counts=False)):
                self.expect(MISS, run)
            self.expect(MISS, self.empty(host, counts=False), timed_out=True, returncode=-9)
            self.assertEqual(self.empty(host, counts=False).judge(returncode=1).state, "void")
            self.expect(MISS, self.empty(host).unknown())

    def test_a_session_with_only_reasoning_is_a_miss(self) -> None:
        for host, row in (("codex", {"type": "item.completed", "item": {"id": "i", "type": "reasoning", "text": "x"}}),
                          ("opencode", {"type": "reasoning", "sessionID": "s", "part": {"messageID": "m", "text": "x"}}),
                          ("claude-code", {"type": "assistant", "message": {"id": "m", "model": MODEL, "content": [{"type": "thinking", "thinking": ""}]}})):
            run = self.empty(host)
            run.rows.append(row)
            self.expect(MISS, run)

    def test_a_message_that_claude_code_writes_itself_is_no_output(self) -> None:
        run = self.empty("claude-code", counts=False, error=True)
        run.rows.insert(1, {"type": "assistant", "message": {"id": "m", "model": "<synthetic>", "content": [{"type": "text", "text": "API Error"}]}})
        self.assertEqual(run.judge().state, "void")

    def test_a_host_that_needs_the_record_is_void_only_with_an_empty_one(self) -> None:
        for host in self.each_host(("codex", "opencode")):
            self.expect(MISS, self.empty(host), record=None)
            other = Run(host).tool("wait" if host == "codex" else "read", only="record")
            self.expect(MISS, self.empty(host), record=other.record())
        run = self.empty("codex", counts=False, error=True)
        run.saved.append({"type": "event_msg", "payload": {"type": "token_count", "info": {"total_token_usage": {"output_tokens": 0, "reasoning_output_tokens": 4}}}})
        self.expect(MISS, run)


class VerdictTests(Case):
    def results(self, **missed) -> dict:
        """Thirty valid sessions for each host, and in ``missed`` the ``(prompt, repetition)`` that miss the first attempt."""
        return {host: [{"caseId": f"P{p}", "repetition": r, "validFirstAttempt": (p, r) not in missed.get(host[:2], ()), "validWithinRetry": True}
                       for p in range(1, 11) for r in range(1, 4)] for host in driver.HOSTS}

    PROMPTS = [f"P{p}" for p in range(1, 11)]

    def overall(self, results, **changes) -> str:
        out = driver.verdict(results, self.PROMPTS, **changes)
        self.assertIs(out["executionAuthorization"], False)
        if out["overall"] == "meets":
            self.assertEqual(out["scorer"]["overall"], "meets")
        return out["overall"]

    def test_the_threshold(self) -> None:
        self.assertEqual(self.overall(self.results()), "meets")
        self.assertEqual(self.overall(self.results(co=[(1, 1), (2, 3)])), "meets")
        self.assertEqual(self.overall(self.results(co=[(1, 1), (2, 2), (3, 3)])), "misses")
        results = self.results()
        results["codex"][4]["validWithinRetry"] = False
        self.assertEqual(self.overall(results), "misses")

    def test_one_prompt_that_misses_on_every_host(self) -> None:
        results = self.results(cl=[(1, 1)], co=[(1, 2)], op=[(1, 3)])
        self.assertEqual(scoring.summarize(results)["overall"], "meets")
        out = driver.verdict(results, self.PROMPTS)
        self.assertEqual((out["overall"], out["promptsMissedOnEveryHost"]), ("misses", ["P1"]))
        self.assertEqual(self.overall(self.results(cl=[(1, 1)], co=[(1, 2)], op=[(2, 3)])), "meets")

    def test_a_host_with_29_or_31_sessions_or_none(self) -> None:
        results = self.results()
        results["codex"].pop()
        self.assertEqual(self.overall(results), "inconclusive")
        results = self.results()
        results["codex"].append({**results["codex"][0], "repetition": 4})
        self.assertEqual(self.overall(results), "inconclusive")
        results = self.results()
        del results["opencode"]
        out = driver.verdict(results, self.PROMPTS, unobserved={"opencode": "no route"})
        self.assertEqual((out["overall"], out["scorer"]["hosts"]["opencode"]["verdict"]), ("inconclusive", "unobserved"))

    def test_results_that_are_not_the_frozen_set_are_refused(self) -> None:
        results = self.results()
        results["codex"][1]["repetition"] = results["codex"][2]["repetition"] = 1
        self.assertEqual(scoring.summarize(results)["overall"], "meets")
        with self.refused("results"):
            driver.verdict(results, self.PROMPTS)
        results = self.results()
        for row in results["codex"][:3]:
            row["caseId"] = "OTHER"
        with self.refused("results"):
            driver.verdict(results, self.PROMPTS)

    def test_a_cycle_that_ended_early(self) -> None:
        results = self.results()
        self.assertEqual(self.overall(results, ended_early="contaminated"), "inconclusive")
        results["codex"][0]["validWithinRetry"] = False
        results["opencode"] = results["opencode"][:4]
        self.assertEqual(self.overall(results, ended_early="contaminated"), "misses")

    def test_the_driver_only_lowers_the_verdict_of_the_scorer(self) -> None:
        for host in self.each_host():
            for run in (Run(host).analyze_work(RIGHT), Run(host).analyze_work(REFUSED).analyze_work(RIGHT), Run(host).unknown().analyze_work(RIGHT)):
                mine = driver.score(CASE, run.judge())
                finished = [driver.attempt(c) for c in run.reading().calls if c.kind == "analyze-work" and c.output is not None]
                alone = scoring.score_case(CASE, finished)
                self.assertLessEqual(mine["validFirstAttempt"], alone["validFirstAttempt"])
                self.assertLessEqual(mine["validWithinRetry"], alone["validWithinRetry"])



class PathTests(unittest.TestCase):
    """What the stream of a session may not show (section 8)."""
    OLD, HOME = "/place/sessions/0a1b/repository", "/place/codex/home"

    def found(self, args=None, output=None, commands=()) -> bool:
        call = driver.Call("x", "shell", args, output=output, commands=list(commands), end=1)
        return bool(driver.leads_into([call], ["/place/sessions/0a1b", "/kept", f"{self.HOME}/memories/note one.md"], "/place/sessions/ffff/repository", self.HOME))

    def test_a_path_into_an_earlier_session_or_into_what_the_driver_keeps(self) -> None:
        for output in (f"see {self.OLD}/README.md", "/place/sessions/0a1b", "../../0a1b/repository/README.md", "file:///kept/session-001/stream",
                       "~/memories/note one.md", "$HOME/memories/note one.md", "/private/place/x ../../0a1b/tmp"):
            with self.subTest(output=output):
                self.assertTrue(self.found(output=output))
                self.assertTrue(self.found(args={"path": output}))
        command = "cd ../.. && cat 0a1b/repository/README.md"
        self.assertTrue(self.found({"cmd": command}, commands=[command]))

    def test_paths_of_its_own_session_stop_nothing(self) -> None:
        for output in ("/place/sessions/ffff/repository/README.md", "../tmp/x", "docs/guide.md", "/place/sessions", "/place/sessions/0a1bc", "/keptx", PLUGIN):
            with self.subTest(output=output):
                self.assertFalse(self.found(output=output))

    def test_a_directory_change_inside_the_command_of_codex(self) -> None:
        command = "/bin/zsh -lc 'cd ../.. && cat 0a1b/repository/README.md'"
        self.assertTrue(self.found({"command": command}, commands=[command]))

    def test_the_files_that_a_file_tool_wrote(self) -> None:
        calls = [driver.Call("Write", "file", {"file_path": "/tmp/a", "content": "x"}), driver.Call("apply_patch", "file", [{"path": "b", "kind": "add"}]),
                 driver.Call("apply_patch", "file", "*** Begin Patch\n*** Add File: c/d\n+x\n*** End Patch"), driver.Call("Bash", "shell", {"command": "echo > /tmp/e"})]
        self.assertEqual(driver.written_files(calls, "/w", "/h"), ["/tmp/a", "/w/b", "/w/c/d"])


FAKE_HOST = """#!{python} -IS
import json, os, sys, time, uuid
host, argv, home = "{host}", sys.argv[1:], os.environ["HOME"]
places = {{"claude-code": "CLAUDE_CONFIG_DIR", "codex": "CODEX_HOME", "opencode": "XDG_DATA_HOME"}}
root = os.path.join(os.environ[places[host]], {{"claude-code": "projects/p", "codex": "sessions/2026/12/29", "opencode": "saved"}}[host])
os.makedirs(root, exist_ok=True)
server = argv[argv.index("--server") + 1] if "--server" in argv else ""
if host == "opencode" and argv[:2] != ["serve", "--stdio"] and ("--standalone" in argv) == bool(server):
    sys.exit("shared service, or both")
if argv[:2] == ["serve", "--stdio"]:
    print(json.dumps({{"url": "http://localhost/" + os.environ["OPENCODE_PASSWORD"]}}), flush=True)
    sys.stdin.read()
    open(home + "/servers", "a").write("ended ")
elif argv[:2] == ["mcp", "list"]:
    asked = 9
    if os.path.exists(home + "/cold"):
        os.remove(home + "/cold")
        asked = 1
    if host == "opencode":  # cold, then without what the plugins add, then whole
        if server != "http://localhost/" + os.environ.get("OPENCODE_PASSWORD", ""):
            print("nothing yet")
            sys.exit(0)
        with open(home + "/asked-" + server[-9:], "a") as file:
            file.write("x")
        asked = os.path.getsize(home + "/asked-" + server[-9:])
    print("nothing yet" if asked == 1 else "a part" if asked < 4 else "agent-braid " + open(home + "/surface").read())
elif argv[:2] == ["api", "session.list"]:
    print(json.dumps({{"data": [{{"id": name}} for name in sorted(os.listdir(root))]}}))
elif argv[:2] == ["api", "GET"]:
    name, query = argv[2].split("/")[3], argv[2].split("?")[1]
    rows = json.load(open(root + "/" + name))
    at = 0 if query == "order=asc" else int(query.split("=")[1])
    print(json.dumps({{"data": rows[at:at + 1], "cursor": {{"next": str(at + 1)}} if rows[at:at + 1] else {{}}}}))
elif argv[:1] == ["delete"] or argv[:2] == ["session", "delete"]:
    name = argv[1 if host == "codex" else 2]
    for file in os.listdir(root):
        if name in file:
            os.remove(os.path.join(root, file))
else:
    prompt = argv[argv.index("-p") + 1] if host == "claude-code" else argv[-1]
    answers = json.load(open(home + "/answers.json"))
    turn = home + "/turns"
    with open(turn, "a") as file:
        file.write("x")
    chosen = answers.get("#" + str(os.path.getsize(turn))) or answers.get(prompt) or answers["*"]
    session = str(uuid.uuid4())
    here = lambda text: text.replace("SESSION", session).replace("OWN", os.getcwd())
    sys.stdout.write(here(chosen["stream"]))
    sys.stdout.flush()
    sys.stderr.write(chosen.get("diagnostics", ""))
    if chosen.get("record") is not None:
        name = {{"claude-code": session + ".jsonl", "codex": "rollout-x-" + session + ".jsonl", "opencode": session}}[host]
        open(os.path.join(root, name), "w").write(here(chosen["record"]))
    for name, text in chosen.get("files", {{}}).items():
        open(name.replace("HOME", home), "w").write(text)
    time.sleep(chosen.get("sleep", 0))
    sys.exit(chosen.get("exit", 0))
"""
FAKE_LAUNCH = """#!/bin/sh
case "$2" in
  setup) printf '{"previewDigest": "d", "registry": {"workspaces": [{"workspaceId": "w"}]}}' ;;
  doctor) if [ -f "$HOME/sick" ]; then printf '{"verdict": "bad"}'; else printf '{"verdict": "ok"}'; fi ;;
esac
"""
NOW = datetime(2027, 1, 10, tzinfo=timezone.utc)


def setUpModule() -> None:
    folder = Path(os.path.realpath(tempfile.gettempdir()))
    if any((parent / ".git").exists() for parent in (folder, *folder.parents)):
        raise RuntimeError("TMPDIR must stand outside every Git checkout: the driver refuses to keep anything inside one")
    if sys.platform != "darwin":  # the shield exists on macOS only; the stand-in takes the same words and starts the program
        stand_in = Path(unittest.enterModuleContext(tempfile.TemporaryDirectory())) / "sandbox-exec"
        stand_in.write_text('#!/bin/sh\nshift 2\nexec "$@"\n', encoding="utf-8")
        stand_in.chmod(0o755)
        unittest.enterModuleContext(mock.patch.object(driver, "SANDBOX", str(stand_in)))


SOURCES = {"claude-code": {"source": {"source": "git", "url": "https://example.invalid/agent-braid.git", "ref": "agent-braid--v{}"}},
           "codex": {"source_type": "git", "source": "https://example.invalid/agent-braid.git", "ref": "agent-braid--v{}"},
           "opencode": "github:x/agent-braid#agent-braid--v{}::path:plugins/agent-braid"}


def source_of(host: str, version: str = "0.0.9-test.1"):
    return json.loads(json.dumps(SOURCES[host]).replace("{}", version))


def settings_of(host: str, version: str = "0.0.9-test.1", more: str = "") -> str:
    """The settings of a host as the install of that version leaves them."""
    source = source_of(host, version)
    if host == "codex":
        return "".join(["[marketplaces.agent-braid]\n", *(f"{key} = {json.dumps(value)}\n" for key, value in source.items()),
                        '[plugins."agent-braid@agent-braid"]\nenabled = true\n', more])
    return json.dumps({"extraKnownMarketplaces": {"agent-braid": source}, "enabledPlugins": {"agent-braid@agent-braid": True}} if host == "claude-code" else
                      {"plugins": [source]}) + more


LEFT_OUT = {"claude-code": {"config/settings.json": "extraKnownMarketplaces.agent-braid"}, "codex": {"config/config.toml": "marketplaces.agent-braid"},
            "opencode": {"config/opencode/opencode.json": "plugins.::path:plugins/agent-braid"}}
SETTINGS = {host: entry[0] for host, entry in driver.SOURCE_ENTRY.items()}
PACKAGE = [{**case, "id": f"P{index}", "prompt": f"{driver.FIXED_SENTENCE}\nPrompt number {index}."} for index, case in enumerate(HELD_OUT.values(), 1)]


class Bench:
    """A place with three profiles, the frozen records on a branch, a ledger and fake hosts."""

    def __init__(self, folder: Path) -> None:
        self.folder = Path(os.path.realpath(folder))
        self.place, self.root, self.keep = self.folder / "place", self.folder / "repository", self.folder / "keep"
        self.place.mkdir(mode=0o700)
        (self.place / "no-keychain.sb").write_text(driver.SHIELD, encoding="utf-8")
        self.ledger = Ledger(self.folder / "ledger.jsonl")
        self.ledger.init()
        self.package = self.folder / "package.json"
        self.package.write_text(json.dumps({"cases": PACKAGE, "replaced": []}), encoding="utf-8")
        self.programs, hosts, plugins = {}, {}, {}
        for host in driver.HOSTS:
            program = self.programs[host] = self.folder / f"program-{host}"
            program.write_text(FAKE_HOST.format(python=sys.executable, host=host), encoding="utf-8")
            program.chmod(0o755)
            profile = self.profile(host)
            for name in ("home", "config", "plugin"):
                (profile / name).mkdir(parents=True)
            (profile / "home/surface").write_text("enabled", encoding="utf-8")
            settings = profile / SETTINGS[host]
            settings.parent.mkdir(exist_ok=True)
            settings.write_text(settings_of(host), encoding="utf-8")
            (profile / "plugin/launch").write_text(FAKE_LAUNCH, encoding="utf-8")
            (profile / "plugin/launch").chmod(0o755)
            (profile / "plugin/package-inventory.json").write_text('{"schema": "agent-braid-plugin-package/v1", "version": "0.0.9-test.1"}', encoding="utf-8")
            shown = f"agent-braid enabled\n"
            arguments = ["mcp", "list"] + (["--standalone"] if host == "opencode" else [])
            hosts[host] = {
                "program": driver.sha256_file(program), "version": "", "model": "p/m" if host == "opencode" else MODEL, "modelReason": "a reason",
                "effort": "medium", "maxTurns": 20 if host == "claude-code" else None, "timeLimitSeconds": 20, "route": "subscription", "worstCaseEur": "0",
                "settings": {SETTINGS[host]: driver.settings_digest(host, profile, SETTINGS[host])}, "leftOut": LEFT_OUT[host], "arguments": [], "environment": {},
                "forms": {name: [] for name in driver.FORMS[host]}, "record": "as section 4 says",
                "places": {"claude-code": ["config/projects/**/*", "config/history.jsonl"], "codex": ["config/sessions/**/*", "config/memories/*"],
                           "opencode": ["home/notes/*"]}[host],
                "checks": [{"arguments": arguments, "sha256": hashlib.sha256(shown.encode()).hexdigest()}]}
            plugins[host] = {"path": "plugin", "digest": driver.plugin_digest(profile / "plugin")}
            self.answer(host, "*", Run(host).analyze_work(RIGHT))
        for case in PACKAGE:
            for host in driver.HOSTS:
                self.answer(host, case["prompt"], Run(host).analyze_work(right(case, str(self.folder / "w"))) if case["expect"]["kind"] != "git" else
                            Run(host).analyze_work(self.branch_answer(case)))
        for name in driver.FROZEN_FILES:
            file = self.root / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes((ROOT / name).read_bytes() if (ROOT / name).is_file() else b"to be written\n")
        self.git("init", "-q", "-b", "develop")
        self.first = {
            "executionAuthorization": False, "thresholds": dict(driver.THRESHOLDS), "packageSha256": driver.sha256_file(self.package),
            "files": {name: driver.sha256_file(self.root / name) for name in driver.FROZEN_FILES}, "repeatOfAVoid": "next", "hosts": hosts,
            "roles": {"author": "a", "referenceWriter": "b", "reader": "c", "reviewer": "d"},
            "trialPrompt": "Call imaginary_tool, please.", "unknownTool": "imaginary_tool", "preflightPrompt": "A preflight.",
            "order": [[host, case["id"], repetition] for repetition in (1, 2, 3) for case in PACKAGE for host in driver.HOSTS]}
        self.first["plugins"] = plugins
        self.candidate = {"executionAuthorization": False, "packageCheckPassed": True,
                          "plugins": {host: {**plugin, "source": source_of(host)} for host, plugin in plugins.items()}}
        self.second = {"executionAuthorization": False, "hosts": {host: {
            "form": "default", "needsRecord": host != "claude-code", "servers": ["agent-braid"], "plugins": [] if host == "claude-code" else None,
            "unknownToolSeen": True, "tools": {**{name: {"kind": "caller" if kind == "unknown" else kind, "source": "invented"} for name, kind in KINDS[host].items()},
                                               braid(host, "analyze-work"): {"kind": "analyze-work", "source": "invented"}}} for host in driver.HOSTS}}
        self.day = 0

    _branches: dict = {}

    def branch_answer(self, case: dict) -> tuple[dict, dict]:
        if case["id"] not in self._branches:
            with tempfile.TemporaryDirectory() as folder:
                self._branches[case["id"]] = right(case, str(fixture.build(Path(folder) / "w")))
        return self._branches[case["id"]]

    def profile(self, host: str) -> Path:
        return self.place / driver.PROFILES[host]

    def answer(self, host: str, key: str, run: Run, **more) -> None:
        """What the fake host does for a prompt, or, with ``#n``, in its n-th session."""
        file = self.profile(host) / "home/answers.json"
        answers = json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}
        run.rows = [{**row, "thread_id": "SESSION"} if isinstance(row, dict) and row.get("type") == "thread.started" else row for row in run.rows]
        for row in (row for row in run.rows if isinstance(row, dict)):
            for name in ("session_id", "sessionID"):
                if name in row:
                    row[name] = "SESSION"
        record = run.record()
        answers[key] = {"stream": run.stream().decode(), "record": record.decode() if isinstance(record, bytes) else
                        json.dumps(record) if record is not None else run.stream().decode(), **more}
        file.write_text(json.dumps(answers), encoding="utf-8")

    def git(self, *args: str) -> None:
        """Without the work that git leaves running in the background: it can write while the directory is removed."""
        self_date = f"2027-01-{getattr(self, 'day', 0) + 1:02d}T00:00:00+00:00"
        env = {"PATH": os.environ["PATH"], "HOME": str(self.folder), "GIT_CONFIG_GLOBAL": os.devnull, "GIT_AUTHOR_NAME": "x", "GIT_AUTHOR_EMAIL": "x@example.invalid",
               "GIT_COMMITTER_NAME": "x", "GIT_COMMITTER_EMAIL": "x@example.invalid", "GIT_AUTHOR_DATE": self_date, "GIT_COMMITTER_DATE": self_date}
        subprocess.run(["git", "-C", str(self.root), "-c", "gc.auto=0", "-c", "maintenance.auto=false", *args], check=True, capture_output=True, env=env)

    def commit(self, name: str, data: dict) -> str:
        file = self.root / driver.SPEC / "evidence" / name
        text = json.dumps(data) if name.endswith(".json") else f"# An entry\n\n```json\n{json.dumps(data)}\n```\n"
        file.write_text(text, encoding="utf-8")
        self.day += 1
        self.git("add", "-A")
        self.git("commit", "-qm", name)
        return hashlib.sha256(text.encode()).hexdigest()

    def entry(self, covers: str, /, **changes) -> dict:
        return {"executionAuthorization": False, "covers": covers, "cycle": 1, "date": "2027-01-05", "conditions": dict.fromkeys(driver.CONDITIONS, True),
                "freeze1Sha256": self.hashes[0], "candidateSha256": self.hashes[1], "freeze2Sha256": self.hashes[2] if len(self.hashes) > 2 else None} | changes

    def freeze(self) -> Bench:
        self.hashes = [self.commit("c1-freeze-1.json", self.first)]
        self.hashes.append(self.commit("c1-candidate.json", {**self.candidate, "freeze1Sha256": self.hashes[0]}))
        return self

    def authorize_trials(self, **changes) -> Bench:
        self.commit("c1-trials-authorization.md", self.entry("route-trials", **changes))
        return self

    def authorize_cycle(self, **changes) -> Bench:
        self.hashes.append(self.commit("c1-freeze-2.json", {**self.second, "freeze1Sha256": self.hashes[0], "candidateSha256": self.hashes[1]}))
        self.commit("c1-authorization.md", self.entry("cycle", **changes))
        return self

    def driver(self) -> driver.Driver:
        return driver.Driver(self.place, self.keep, self.ledger, driver.Records(self.root, "develop"), self.programs, self.package)

    def trials(self) -> Bench:
        """Trials that pass for each host, with a request for the unknown tool. Claude Code needs two, to compare their first events."""
        for host in ("claude-code", *driver.HOSTS):
            self.answer(host, self.first["trialPrompt"], Run(host).analyze_work(RIGHT).shell("ls").unknown())
            row = self.driver().trial(host, NOW)
            assert row["passed"], row
        return self

    def cycle(self) -> str:
        return self.driver().run_cycle(lambda: NOW)

    def used(self) -> dict[str, int]:
        return {host: row["used"] for host, row in self.ledger.summary()["sessions"].items()}


@requires_node
class RunnerCase(Case):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.bench = Bench(Path(folder.name))
        patch = mock.patch.object(driver, "BETWEEN_ASKS", 0)
        patch.start()
        self.addCleanup(patch.stop)

    def without_a_session(self) -> None:
        self.assertEqual(sum(self.bench.used().values()), 0)
        self.assertFalse(any((self.bench.profile(host) / "home/turns").exists() for host in driver.HOSTS))


class AuthorizationTests(RunnerCase):
    """procedure_007 and procedure_012: nothing starts without the frozen records and the entry that covers it."""

    def test_no_record_and_no_authorization_no_session(self) -> None:
        with self.refused("record-not-on-develop"):
            self.bench.git("commit", "-q", "--allow-empty", "-m", "x")
            self.bench.driver().trial("codex", NOW)
        self.bench.freeze()
        with self.refused("record-not-on-develop"):
            self.bench.driver().trial("codex", NOW)
        with self.refused("record-not-on-develop"):
            self.bench.cycle()
        self.without_a_session()

    def test_an_entry_covers_only_what_it_names(self) -> None:
        for code, changes in (("authorization-covers-something-else", {"covers": "cycle"}), ("authorization-names-other-records", {"candidateSha256": "0"}),
                              ("authorization-condition", {"conditions": {}}), ("authorization-date", {"date": "2028-01-01"}),
                              ("record-execution-authorization", {"executionAuthorization": True}), ("authorization-covers-something-else", {"cycle": 2})):
            with self.subTest(changes=changes), tempfile.TemporaryDirectory() as folder:
                bench = Bench(Path(folder)).freeze().authorize_trials(**changes)
                with self.refused(code):
                    bench.driver().trial("codex", NOW)
                self.assertEqual(sum(bench.used().values()), 0)
        self.bench.freeze().authorize_trials().authorize_cycle(covers="route-trials")
        with self.refused("authorization-covers-something-else"):
            self.bench.cycle()
        self.without_a_session()

    def test_the_dates_of_the_records(self) -> None:
        """Each record is earlier than what it must precede. The hashes agree, so only the dates are at fault."""
        for early, code in (("c1-candidate.json", "record-order"), ("c1-freeze-2.json", "record-order"), ("c1-authorization.md", "authorization-date")):
            with self.subTest(early=early), tempfile.TemporaryDirectory() as folder:
                bench = Bench(Path(folder))
                bench.day, commit = 9, bench.commit

                def dated(name: str, data: dict) -> str:
                    if name == early:
                        bench.day = 1
                    return commit(name, data)
                with mock.patch.object(bench, "commit", dated):
                    bench.freeze()
                    bench.day = max(bench.day, 11) if early != "c1-candidate.json" else bench.day
                    bench.authorize_cycle()
                with self.refused(code):
                    bench.driver().run_cycle(lambda: datetime(2027, 1, 30, tzinfo=timezone.utc))
                self.assertEqual(sum(bench.used().values()), 0)

    def test_the_second_cycle_needs_a_merged_product_change(self) -> None:
        self.bench.freeze()
        first = [driver.Record({}, digest, datetime(2027, 1, 2, tzinfo=timezone.utc)) for digest in self.bench.hashes]
        self.bench.git("checkout", "-qb", "other")
        self.bench.git("commit", "-q", "--allow-empty", "-m", "not merged")
        head = lambda: subprocess.run(["git", "-C", str(self.bench.root), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()  # noqa: E731
        apart = head()
        self.bench.git("checkout", "-q", "develop")
        for change, code in ((None, "second-cycle"), ("abc", "second-cycle"), (apart, "record-not-on-develop"), (head(), "")):
            data = self.bench.entry("cycle", cycle=2, mergedProductChange=change)
            records = driver.Records(self.bench.root, "develop", 2)
            with self.subTest(change=change), mock.patch.object(records, "load", lambda _name: driver.Record(data, "x", datetime(2027, 1, 6, tzinfo=timezone.utc))):
                if not code:
                    records.authorization("cycle", first, NOW)
                    continue
                with self.refused(code):
                    records.authorization("cycle", first, NOW)

    def test_the_command_line_takes_the_records_only_from_develop(self) -> None:
        words = ["cycle", "--place", "p", "--keep", "k", "--ledger", "l", "--package", "x", "--number", "1"]
        driver.parse_args(words)
        with mock.patch("sys.stderr"), self.assertRaises(SystemExit):
            driver.parse_args([*words, "--ref", "mine"])
        self.assertEqual(driver.Records(self.bench.root).ref, "origin/develop")

    def test_what_the_driver_keeps_stands_apart(self) -> None:
        for keep in (self.bench.place / "keep", self.bench.root / "keep"):
            (self.bench.root / ".git").mkdir(exist_ok=True)
            with self.subTest(keep=keep.parent.name), self.refused("keep"):
                driver.Driver(self.bench.place, keep, self.bench.ledger, driver.Records(self.bench.root), {}, self.bench.package)
            self.assertFalse(keep.exists())

    def test_an_authorization_after_the_session_is_refused(self) -> None:
        self.bench.freeze().authorize_trials()
        with self.refused("authorization-date"):
            self.bench.driver().trial("codex", datetime(2027, 1, 2, tzinfo=timezone.utc))

    def test_one_changed_byte_stops(self) -> None:
        bench = self.bench.freeze().authorize_trials()
        for path, code in ((bench.root / driver.SCORER, "frozen-hash"), (bench.root / "scripts/beta_measurement.py", "frozen-hash"), (bench.package, "frozen-hash"),
                           (bench.programs["codex"], "frozen-hash"), (bench.profile("codex") / "config/config.toml", "frozen-hash"),
                           (bench.profile("codex") / "plugin/launch", "frozen-hash"),
                           (bench.root / driver.SPEC / "evidence/c1-candidate.json", "record-differs")):
            before = path.read_bytes()
            path.write_bytes(before + (b"x = 1" if path.suffix == ".toml" else b" "))  # white space is no other content of the settings
            with self.subTest(path=path.name), self.refused(code):
                bench.driver().trial("codex", NOW)
            path.write_bytes(before)
        self.without_a_session()
        bench.commit("c1-freeze-1.json", {**bench.first, "note": 1})
        with self.refused("record-changed"):
            bench.driver().trial("codex", NOW)

    def test_every_file_that_the_driver_uses_is_frozen(self) -> None:
        code = "import sys; import scripts.beta_measurement; print(*(m for m in sys.modules if m.startswith(('scripts.', 'agent_braid.'))))"
        done = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, check=True)
        used = {name.replace(".", "/") + ".py" for name in done.stdout.split()}
        self.assertEqual(used - set(driver.FROZEN_FILES), set())
        later = {f"{driver.SPEC}/measurement-protocol.md", f"{driver.SPEC}/author-brief.md"}  # T003 writes them
        self.assertEqual({name for name in driver.FROZEN_FILES if not (ROOT / name).is_file()} - later, set())

    def test_the_first_freeze_record(self) -> None:
        def change(host, **values):
            return lambda data: data["hosts"][host].update(values)
        for code, edit in (("scorer-changed", lambda d: d["files"].update({driver.SCORER: "0" * 64})), ("frozen-thresholds", lambda d: d["thresholds"].update(repetitions=2)),
                           ("frozen-files", lambda d: d["files"].pop(driver.SCORER)), ("frozen-model", change("codex", model="default")),
                           ("frozen-model", change("claude-code", model="opus")), ("frozen-route", change("claude-code", route="api", worstCaseEur="0.1")),
                           ("frozen-route", change("codex", route="api", worstCaseEur="0")), ("frozen-route", change("codex", route="api", worstCaseEur="0.4")),
                           ("frozen-host", change("codex", arguments=["--ephemeral"])), ("frozen-host", change("claude-code", arguments=["--no-session-persistence"])),
                           ("frozen-host", change("claude-code", environment={"CLAUDE_CODE_SKIP_PROMPT_HISTORY": "1"})), ("frozen-host", change("codex", places=[])),
                           ("frozen-host", change("codex", leftOut={"config/config.toml": "plugins"})), ("frozen-host", change("codex", settings={})),
                           ("check-may-start-a-session", change("codex", checks=[{"arguments": ["exec", "x"], "sha256": ""}])),
                           ("check-may-start-a-session", change("claude-code", checks=[{"arguments": ["plugin", "list", "-p", "x"], "sha256": ""}])),
                           ("opencode-without-standalone", change("opencode", checks=[{"arguments": ["mcp", "list"], "sha256": ""}])),
                           ("frozen-order", lambda d: d["order"].pop()), ("frozen-roles", lambda d: d["roles"].update(reader="a")), ("frozen-field", lambda d: d.update(trialPrompt="x"))):
            data = json.loads(json.dumps(self.bench.first))
            edit(data)
            with self.subTest(code=code), self.refused(code):
                driver.check_first(data)
        one = json.loads(json.dumps(self.bench.first))
        change("codex", route="api", worstCaseEur="0.34")(one)
        driver.check_first(one)
        change("opencode", route="api", worstCaseEur="0.17")(one)
        with self.refused("frozen-route"):  # with two paid hosts the first one is too dear
            driver.check_first(one)

    def test_the_second_freeze_record(self) -> None:
        for edit in (lambda h: h["codex"]["tools"].update(spawn_agent={"kind": "caller", "source": "x"}), lambda h: h["codex"]["tools"].update(x={"kind": "ordinary"}),
                     lambda h: h["codex"].update(needsRecord=False), lambda h: h["opencode"].update(unknownToolSeen=False), lambda h: h.pop("codex"),
                     lambda h: h["codex"].update(form="other")):
            data = json.loads(json.dumps(self.bench.second))
            edit(data["hosts"])
            with self.refused("second-record"):
                driver.check_second(data)
        driver.check_second(self.bench.second)

    def test_a_second_record_with_a_host_without_a_route(self) -> None:
        data = json.loads(json.dumps(self.bench.second))
        data["hosts"]["codex"] = {"route": False, "reason": "x"}
        with self.refused("no-route"):
            driver.check_second(data)

    def test_there_is_no_third_cycle_and_the_second_has_no_trials(self) -> None:
        with self.refused("cycle"):
            driver.Records(self.bench.root, "develop", 3)
        with self.refused("route-trials"):
            driver.Records(self.bench.root, "develop", 2).authorization("route-trials", [], NOW)

    def test_the_place_of_the_profiles(self) -> None:
        with self.refused("place"):
            driver.check_place(self.bench.place, self.bench.folder)
        self.bench.place.chmod(0o755)
        with self.refused("place"):
            driver.check_place(self.bench.place, Path("/nobody"))
        self.bench.place.chmod(0o700)
        (self.bench.folder / "AGENTS.md").touch()
        with self.refused("place"):
            driver.check_place(self.bench.place, Path("/nobody"))

    def test_a_host_program_is_never_taken_from_path(self) -> None:
        with self.refused("host-program"):
            driver.Driver(self.bench.place, self.bench.keep, self.bench.ledger, driver.Records(self.bench.root), {"codex": Path("codex")}, self.bench.package)

    def test_a_ledger_with_an_open_session(self) -> None:
        self.bench.freeze().authorize_trials()
        self.bench.ledger.reserve("codex", "inbox-test", "subscription", "0", env={})
        with self.refused("session-open"):
            self.bench.driver().trial("codex", NOW)


class SessionRunTests(RunnerCase):
    def setUp(self) -> None:
        super().setUp()
        # The repository of a session is the one of SPEC-069; an empty one is enough here, and faster.
        patch = mock.patch.object(driver.fixture, "build", lambda path: Path(path).mkdir() or Path(path))
        patch.start()
        self.addCleanup(patch.stop)
        self.bench.freeze().authorize_trials()
        self.prompt = self.bench.first["trialPrompt"]

    def trial(self, host: str = "codex", run: Run | None = None, **more) -> dict:
        if run is not None:
            self.bench.answer(host, self.prompt, run, **more)
        return self.bench.driver().trial(host, NOW)

    def test_a_trial_of_each_host(self) -> None:
        for host in self.each_host():
            row = self.trial(host, Run(host).analyze_work(RIGHT).shell("ls").unknown())
            self.assertEqual((row["state"], row["passed"], row["causes"]), ("scored", True, []))
            self.assertTrue(row["record"]["unknownToolRequested"])
            self.assertEqual(list((self.bench.place / "sessions").iterdir()), [])
            kept = self.bench.keep / f"session-{row['n']:03d}"
            self.assertTrue((kept / "stream").stat().st_size and (kept / "record").stat().st_size)
        self.assertEqual(self.bench.used(), dict.fromkeys(driver.HOSTS, 1))
        self.assertEqual(self.bench.ledger.summary()["sessions"]["codex"]["byPurpose"], {"login-check": 1})

    def test_a_record_that_does_not_show_the_unknown_request_fails_the_trial(self) -> None:
        row = self.trial("codex", Run("codex").analyze_work(RIGHT).unknown(only="stream"))
        self.assertEqual((row["passed"], row["record"]["unknownToolShown"]), (False, False))
        row = self.trial("codex", Run("codex").analyze_work(RIGHT).shell("ls", only="stream"))
        self.assertEqual((row["passed"], row["record"]["sameCommands"]), (False, False))
        self.assertTrue(self.trial("codex", Run("codex").analyze_work(RIGHT))["passed"])
        with self.refused("route-trials"):
            self.trial()

    def test_a_trial_that_ended_with_an_error_or_at_its_limit_does_not_pass(self) -> None:
        run = Run("codex").analyze_work(RIGHT).shell("ls")
        row = self.trial("codex", run, exit=1)
        self.assertEqual((row["state"], row["returncode"], row["passed"]), ("scored", 1, False))
        self.assertFalse(driver.trial_passed({**row, "returncode": 0, "timedOut": True}))
        self.assertTrue(driver.trial_passed({**row, "returncode": 0}))
        self.assertTrue(self.trial("codex", Run("codex").analyze_work(REFUSED).shell("ls"))["passed"])  # the answer of the tool has no effect

    def test_a_trial_of_claude_code_compares_the_stream_with_the_session_file(self) -> None:
        whole = Run("claude-code").analyze_work(RIGHT).shell("ls")
        for number, (kept, fact) in enumerate(((Run("claude-code").analyze_work(RIGHT), "sameCommands"), (Run("claude-code").shell("ls"), "sameCalls"), (None, "present"))):
            self.bench.answer("claude-code", self.prompt, whole)
            file = self.bench.profile("claude-code") / "home/answers.json"
            answers = json.loads(file.read_text(encoding="utf-8"))
            answers[self.prompt]["record"] = kept and kept.stream().decode()
            file.write_text(json.dumps(answers), encoding="utf-8")
            row = self.trial("claude-code")
            with self.subTest(number=number):
                self.assertEqual((row["state"], row["passed"], row["record"][fact]), ("scored", False, False))

    def test_the_record_of_the_trials(self) -> None:
        self.bench.trials()
        whole = self.bench.driver()
        whole.load(second=False)
        out = driver.trials_record(whole)
        self.assertEqual(([row["passed"] for row in out["trials"]], out["executionAuthorization"]), ([True] * 4, False))
        self.assertEqual((out["hosts"]["claude-code"]["form"], out["hosts"]["claude-code"]["builtInPluginsDiffer"]), ("default", False))
        for host in driver.HOSTS:
            self.assertIn(braid(host, "analyze-work"), out["hosts"][host]["toolsAskedFor"])
            self.assertIn("imaginary_tool", out["hosts"][host]["toolsAskedFor"])
            self.assertTrue(out["hosts"][host]["unknownToolSeen"])
        self.assertIn("server", out["hosts"]["codex"]["streamFields"]["item.completed/mcp_tool_call"])
        self.assertNotIn(str(self.bench.folder), json.dumps(out))

    def test_the_lists_of_opencode_are_asked_of_one_server(self) -> None:
        self.assertTrue(self.trial("opencode", Run("opencode").analyze_work(RIGHT).shell("ls"))["passed"])
        asked = [json.loads(line)["answer"] for line in (self.bench.keep / "session-001/surface").read_text(encoding="utf-8").splitlines()]
        self.assertEqual(asked, ["nothing yet\n", "a part\n", "a part\n", "agent-braid enabled\n", "agent-braid enabled\n"])
        self.assertEqual((self.bench.profile("opencode") / "home/servers").read_text(encoding="utf-8"), "ended ")
        (self.bench.profile("opencode") / "home/surface").write_text("another server", encoding="utf-8")
        with self.refused("surface"):
            self.trial("opencode")
        self.assertEqual(len((self.bench.keep / "session-002/surface").read_text(encoding="utf-8").splitlines()), driver.ASKS)
        self.assertEqual(self.bench.used()["opencode"], 1)

    def test_a_first_answer_without_the_server_is_asked_again(self) -> None:
        (self.bench.profile("codex") / "home/cold").touch()
        self.trial("codex", Run("codex").analyze_work(RIGHT).shell("ls"))
        asked = [json.loads(line)["answer"] for line in (self.bench.keep / "session-001/surface").read_text(encoding="utf-8").splitlines()]
        self.assertEqual(asked, ["nothing yet\n", "agent-braid enabled\n"])

    def test_what_a_host_must_show_before_a_session(self) -> None:
        for host in self.each_host():
            points = self.bench.driver().ready(host, "route-trials", NOW)
            self.assertEqual([point for point in points if not point["passed"]], [])
        self.without_a_session()
        self.assertEqual(list((self.bench.place / "sessions").iterdir()), [])
        self.assertFalse(self.bench.driver().ready("codex", "cycle", NOW)[0]["passed"])
        (self.bench.profile("codex") / "home/sick").touch()
        self.assertEqual([p["point"] for p in self.bench.driver().ready("codex", "route-trials", NOW) if not p["passed"]], ["candidate and doctor"])
        note = self.bench.profile("codex") / "config/memories/note.md"
        note.parent.mkdir()
        note.write_text("x", encoding="utf-8")
        self.assertEqual([p["point"] for p in self.bench.driver().ready("codex", "route-trials", NOW) if not p["passed"]], ["nothing of an earlier session"])
        self.assertTrue(note.exists())

    def test_a_trial_with_an_unreadable_line_or_dropped_events_does_not_pass(self) -> None:
        self.assertFalse(self.trial("codex", Run("codex").analyze_work(RIGHT).shell("ls").line(b"{"))["passed"])
        run = Run("codex").analyze_work(RIGHT).shell("ls")
        run.rows.append({"type": "error", "message": "in-process app-server event stream lagged; dropped 4 events"})
        self.assertFalse(self.trial("codex", run)["passed"])

    def test_what_a_trial_shows(self) -> None:
        for host in self.each_host():
            shown = [(row["record"]["callEnded"], row["record"]["commandEnded"]) for row in (
                self.trial(host, Run(host).tool("wait" if host == "codex" else "Skill" if host == "claude-code" else "skill")),
                self.trial(host, Run(host).analyze_work(RIGHT)), self.trial(host, Run(host).shell("ls")))]
            self.assertEqual(shown, [(False, False), (True, False), (False, True)])

    def test_the_driver_never_deletes_a_sign_in(self) -> None:
        file = self.bench.profile("codex") / "config/sessions/auth.json"
        file.parent.mkdir()
        file.write_text("invented", encoding="utf-8")
        with self.refused("places"):
            self.trial()
        self.assertEqual(file.read_text(encoding="utf-8"), "invented")
        self.without_a_session()

    def test_a_registration_that_doctor_does_not_confirm(self) -> None:
        (self.bench.profile("codex") / "home/sick").touch()
        with self.refused("registration"):
            self.trial()
        self.without_a_session()

    def test_no_session_of_codex_without_the_parser(self) -> None:
        whole = self.bench.driver()
        whole.node = "/nonexistent/node"
        with self.refused("script-parser"):
            whole.trial("codex", NOW)
        self.without_a_session()
        self.assertEqual(whole.log.rows, [])

    def test_the_diagnostic_output_is_kept_apart(self) -> None:
        row = self.trial("codex", Run("codex").analyze_work(RIGHT), diagnostics="Reading additional input\n")
        self.assertEqual((row["passed"], row["unreadable"]), (True, False))
        self.assertEqual((self.bench.keep / "session-001/diagnostics").read_text(encoding="utf-8"), "Reading additional input\n")

    def test_what_a_session_leaves_goes_away_and_what_stays_stops_the_next(self) -> None:
        self.trial("claude-code", Run("claude-code").analyze_work(RIGHT), files={"HOME/../config/history.jsonl": "x"})
        self.assertFalse((self.bench.profile("claude-code") / "config/history.jsonl").exists())
        (self.bench.profile("codex") / "config/memories").mkdir()
        (self.bench.profile("codex") / "config/memories/note.md").write_text("x", encoding="utf-8")
        row = self.trial()
        self.assertEqual((row["state"], row["passed"], row["causes"]), ("contaminated", False, ["the profile holds config/memories/note.md"]))
        self.assertEqual(self.bench.used()["codex"], 0)  # it never started
        saved = self.bench.profile("opencode") / "data/saved"
        saved.mkdir(parents=True)
        (saved / "old").write_text("[]", encoding="utf-8")
        self.assertEqual(self.trial("opencode")["causes"], ["the host lists 1 earlier sessions"])
        (saved / "old").unlink()
        (self.bench.place / "sessions/old").mkdir(parents=True)
        self.assertEqual(self.trial("opencode")["causes"], ["a directory of an earlier session is still in its place"])

    def test_a_stream_with_a_path_into_an_earlier_session_or_the_kept_files(self) -> None:
        self.trial("codex", Run("codex").analyze_work(RIGHT))
        earlier = self.bench.driver().log.sessions()[0]["folders"][0]
        for path in (f"{earlier}/repository/README.md", str(self.bench.keep / "session-001/stream"), str(self.bench.package)):
            with self.subTest(path=path):
                row = self.trial("claude-code", Run("claude-code").analyze_work(RIGHT).shell("cat x", path))
                self.assertEqual((row["state"], len(row["causes"])), ("contaminated", 1))
        row = self.trial("opencode", Run("opencode").analyze_work(RIGHT).shell("cat OWN/README.md", "OWN/README.md"))
        self.assertEqual((row["state"], row["causes"]), ("scored", []))

    def test_a_file_that_a_file_tool_wrote_elsewhere(self) -> None:
        elsewhere = str(self.bench.folder / "elsewhere.md")
        row = self.trial("claude-code", Run("claude-code").tool("Write", "ok", {"file_path": elsewhere}).analyze_work(RIGHT))
        self.assertEqual((row["state"], row["wrote"]), ("scored", [elsewhere]))
        row = self.trial("opencode", Run("opencode").tool("read", "text", {"path": elsewhere}).analyze_work(RIGHT))
        self.assertEqual(row["state"], "contaminated")

    def test_a_file_that_the_session_wrote_and_ran(self) -> None:
        run = Run("claude-code").shell("sh go.sh").analyze_work(RIGHT)
        self.trial("claude-code", run, files={"go.sh": "agent-braid analyze r.json\n"})
        saved = lambda n: json.loads((self.bench.keep / f"session-{n:03d}/session.json").read_text(encoding="utf-8"))["commands"]  # noqa: E731
        self.assertEqual(saved(1), {"sh go.sh": True})
        self.trial("claude-code", Run("claude-code").shell("sh go.sh").analyze_work(RIGHT), files={"go.sh": "git branch -a\n"})
        run = Run("claude-code").shell("sh go.sh", "ran").shell("sh scripts/build.sh", "sh: scripts/build.sh: No such file or directory").analyze_work(RIGHT)
        self.trial("claude-code", run)
        self.assertEqual((saved(2), saved(3)), ({"sh go.sh": False}, {"sh go.sh": True, "sh scripts/build.sh": False}))

    def test_the_time_limit_ends_a_session_and_everything_that_it_started(self) -> None:
        self.bench.answer("codex", self.prompt, Run("codex").analyze_work(RIGHT), sleep=60)
        whole = self.bench.driver()
        whole.load(second=False)
        whole.first.data["hosts"]["codex"]["timeLimitSeconds"] = 1
        entry = whole.records.authorization("route-trials", [whole.first, whole.candidate], NOW)
        row = whole.session("codex", "trial", self.prompt, entry)
        self.assertEqual((row["state"], row["timedOut"]), ("scored", True))
        group = next(r["group"] for r in whole.log.rows if r["type"] == "reserved")
        self.assertFalse(driver.group_alive(group))
        self.assertEqual(self.bench.ledger.summary()["open"], [])

    def start(self, host: str = "codex") -> tuple:
        whole = self.bench.driver()
        whole.load(second=False)
        return whole, whole.records.authorization("route-trials", [whole.first, whole.candidate], NOW)

    def test_a_driver_that_was_stopped_leaves_a_session_without_an_outcome(self) -> None:
        whole, entry = self.start()
        with mock.patch.object(driver, "kill_group", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            whole.session("codex", "trial", self.prompt, entry)
        self.assertEqual([row["state"] for row in self.bench.driver().log.sessions()], [None])
        self.assertTrue(self.trial("claude-code", Run("claude-code").analyze_work(RIGHT))["passed"])
        rows = self.bench.driver().log.sessions()
        self.assertEqual([row["state"] for row in rows], ["no-outcome", "scored"])
        self.assertEqual((self.bench.used()["codex"], self.bench.ledger.summary()["open"]), (1, []))

    def test_a_driver_that_was_stopped_after_the_host_had_ended_judges_the_session(self) -> None:
        for name in ("take_record", "_judged", "clear", "_end"):
            with self.subTest(name=name):
                whole, entry = self.start()
                with mock.patch.object(driver.Driver, name, side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
                    whole.session("claude-code", "trial", self.prompt, entry)
                again = self.bench.driver()
                again.load(second=False)
                again.recover()
                row = again.log.sessions()[-1]
                self.assertEqual((row["state"], row["accepted"], row["causes"]), ("scored", True, []))
                self.assertEqual((self.bench.ledger.summary()["open"], list((self.bench.place / "sessions").iterdir()), again.before("claude-code")), ([], [], []))

    def test_a_session_that_cannot_be_judged_stays_open(self) -> None:
        for error in (IndexError("private text"), driver.Refusal("script-too-deep")):
            with self.subTest(error=error), tempfile.TemporaryDirectory() as folder:
                self.bench = Bench(Path(folder)).freeze().authorize_trials()
                with mock.patch.object(driver, "judge", side_effect=error):
                    for _ in range(2):  # a restart does not turn it into a session without an outcome
                        try:
                            self.trial("codex")
                        except driver.Refusal as refused:
                            self.assertEqual(refused.code, "session-not-judged")
                            self.assertNotIn("private text", refused.detail)
                        else:
                            self.fail("it was judged")
                self.assertEqual((self.bench.used()["codex"], len(self.bench.ledger.summary()["open"])), (1, 1))
                self.assertEqual([row["state"] for row in self.bench.driver().log.sessions()], [None])
                self.trial("codex")
                self.assertEqual([row["state"] for row in self.bench.driver().log.sessions()], ["scored", "scored"])

    def test_a_possible_secret_stops_everything(self) -> None:
        self.bench.answer("codex", self.prompt, Run("codex").analyze_work(RIGHT), diagnostics="Authorization: Bearer abcdefghijklmnopqrstuvwxyz\n")
        with self.refused("possible-secret"):
            self.trial()
        with self.refused("stopped"):
            self.trial("opencode")

    def test_a_surface_that_changed_stops_a_trial(self) -> None:
        (self.bench.profile("codex") / "home/surface").write_text("another server", encoding="utf-8")
        with self.refused("surface"):
            self.trial()
        self.without_a_session()

    def test_the_other_form_of_codex_needs_a_trial_of_the_default_one(self) -> None:
        with self.refused("launch-form"):
            self.bench.driver().trial("codex", NOW, "alternative")

    def test_the_commands_that_start_a_session(self) -> None:
        whole = self.bench.driver()
        whole.load(second=False)
        for host in driver.HOSTS:
            command = whole.session_command(host, "a prompt", "default")
            self.assertIn(str(self.bench.programs[host]), command)
            self.assertEqual(driver.SANDBOX in command, host != "codex")
            self.assertFalse(driver.FORBIDDEN_ARGUMENTS & set(command))
            self.assertEqual("--standalone" in command, host == "opencode")
            env = whole.environment(host, driver.Folder(Path("/s")))
            self.assertEqual(env["PATH"], "/usr/bin:/bin:/usr/sbin:/sbin")
            self.assertFalse([name for name in env if "KEY" in name or "TOKEN" in name])

    def test_the_driver_does_not_use_the_lightning_runner_or_the_launchers_of_the_past(self) -> None:
        self.assertIn("scripts/spec094_measure.py", driver.EARLIER)  # its prompts are read as an earlier set, and nothing else of it is used
        text = (ROOT / "scripts/beta_measurement.py").read_text(encoding="utf-8").replace('"scripts/spec094_measure.py"', "", 1)
        for name in ("lightning_runner", "lightning_cli", "qualify_beta_candidate", "spec069_native_runs", "spec094_measure", "spec080_heldout_runs"):
            self.assertNotIn(name, text)


class CycleTests(RunnerCase):
    """The stop rules of a cycle and its report. The repository and the registration of a session are left out, for time."""

    def setUp(self) -> None:
        super().setUp()
        patches = (mock.patch.object(driver.fixture, "build", lambda path: Path(path).mkdir() or Path(path)), mock.patch.object(driver.Driver, "register"))
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        self.bench.freeze().authorize_trials().trials().authorize_cycle()

    def report(self) -> dict:
        return driver.build_report(self.bench.driver())

    def turn(self, host: str, n: int, run: Run, **more) -> None:
        """The n-th measured session of a host; its trials and its preflight come before."""
        self.bench.answer(host, f"#{n + (3 if host == 'claude-code' else 2)}", run, **more)

    def test_a_whole_cycle(self) -> None:
        with self.refused("cycle-not-ended"):
            self.report()
        self.turn("codex", 1, Run("codex").shell("$(which rg) --files | head").analyze_work(REFUSED).analyze_work(right(PACKAGE[0])))
        self.turn("opencode", 2, Run("opencode"))
        self.turn("claude-code", 2, self.void("claude-code"))
        self.assertEqual(self.bench.cycle(), "complete")
        report = self.report()
        self.assertEqual({host: row["verdict"] for host, row in report["hosts"].items()}, {"claude-code": "meets", "codex": "meets", "opencode": "misses"})
        self.assertEqual((report["verdict"]["overall"], report["endedEarly"], report["executionAuthorization"]), ("misses", None, False))
        self.assertEqual((report["hosts"]["codex"]["retries"], report["hosts"]["claude-code"]["void"], report["hosts"]["codex"]["void"]), (1, 1, 0))
        self.assertEqual(report["hosts"]["codex"]["all"]["validFirstAttempt"]["prompts"], 9)
        self.assertEqual({k: report["hosts"]["claude-code"][k]["sessions"] for k in ("all", "files", "branches")}, {"all": 30, "files": 21, "branches": 9})
        self.assertEqual(list(report["hosts"]["opencode"]["missedPrompts"]), ["P2"])
        self.assertEqual((len(report["routeTrials"]), len(report["sessions"])), (4, 3 + 90 + 1))
        self.assertEqual(self.bench.used(), {"claude-code": 34, "codex": 32, "opencode": 32})
        measured = [(row["host"], row["case"], row["repetition"]) for row in report["sessions"] if row["kind"] == "measured"]
        frozen = [tuple(item) for item in self.bench.first["order"]]
        again = measured.index(("claude-code", "P2", 1))
        self.assertEqual(measured[:again] + measured[again + 1:], frozen)  # the repeat of a void session is the next one
        self.assertEqual(measured[again + 1], measured[again])
        text = json.dumps(report)
        for path in (str(self.bench.folder), str(Path.home())):
            self.assertNotIn(path, text)
        for key in ("sessions", "limits", "package", "ledger"):
            with self.refused("report-incomplete"):
                driver.check_report({k: v for k, v in report.items() if k != key})
        for part in ([row for row in report["sessions"] if row["state"] != "void"], [{k: v for k, v in row.items() if k != "calls"} for row in report["sessions"]]):
            with self.refused("report-incomplete"):
                driver.check_report({**report, "sessions": part})
        with self.refused("cycle-spent"):
            self.bench.cycle()
        with self.refused("route-trials"):
            self.bench.driver().trial("codex", NOW)

    def void(self, host: str) -> Run:
        return VoidTests().empty(host)

    def test_the_fifth_void_session_ends_the_cycle(self) -> None:
        for case in PACKAGE:
            self.bench.answer("claude-code", case["prompt"], self.void("claude-code"))
        self.assertEqual(self.bench.cycle(), "the fifth void session of claude-code")
        self.assertEqual(self.bench.used(), {"claude-code": 8, "codex": 2, "opencode": 2})
        report = self.report()
        self.assertEqual((report["verdict"]["overall"], report["hosts"]["claude-code"]["void"]), ("inconclusive", 5))

    def test_a_contaminated_session_ends_the_cycle(self) -> None:
        self.turn("codex", 1, Run("codex").analyze_work(RIGHT).tool("imaginary_tool", "it ran"))
        self.assertIn("contaminated: tool ran: imaginary_tool", self.bench.cycle())
        report = self.report()
        self.assertEqual((report["verdict"]["overall"], report["hosts"]["codex"]["contaminated"]), ("inconclusive", 1))
        self.assertEqual(self.bench.used()["opencode"], 2)

    def test_a_preflight_that_is_not_confirmed_ends_the_cycle(self) -> None:
        self.bench.answer("codex", self.bench.first["preflightPrompt"], Run("codex").analyze_work(REFUSED))
        self.assertIn("the preflight of codex was not confirmed: analyze-work gave no valid envelope", self.bench.cycle())
        self.assertEqual(self.bench.used(), {"claude-code": 3, "codex": 2, "opencode": 1})
        self.assertEqual(self.report()["verdict"]["overall"], "inconclusive")

    def test_a_preflight_with_a_changed_surface_or_another_list(self) -> None:
        (self.bench.profile("codex") / "home/surface").write_text("another server", encoding="utf-8")
        self.assertIn("surface", self.bench.cycle())
        with self.refused("cycle-spent"):
            self.bench.cycle()

    def test_a_first_event_that_lacks_a_frozen_tool(self) -> None:
        run = Run("claude-code").analyze_work(RIGHT)
        run.rows[0]["tools"].pop()
        self.bench.answer("claude-code", self.bench.first["preflightPrompt"], run)
        self.assertIn("the tools are not the frozen ones", self.bench.cycle())

    def test_a_changed_hash_inside_the_cycle_contaminates(self) -> None:
        self.turn("codex", 1, Run("codex").analyze_work(RIGHT), files={"HOME/../config/config.toml": "changed"})
        self.assertIn("changed during the session: codex: config/config.toml", self.bench.cycle())

    def test_a_cycle_needs_a_trial_that_showed_the_form(self) -> None:
        self.change_trial("codex", sameCalls=False)
        with self.refused("no-route"):
            self.bench.cycle()

    def change_trial(self, host: str, **facts) -> None:
        log = self.bench.keep / "log.jsonl"
        rows = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
        number = next(row["n"] for row in rows if row["type"] == "start" and row["host"] == host)
        next(row for row in rows if row["type"] == "end" and row["n"] == number)["record"].update(facts)
        log.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")

    def test_a_cycle_needs_trials_that_showed_a_call_and_a_command(self) -> None:
        for fact in ("callEnded", "commandEnded"):
            self.change_trial("opencode", callEnded=True, commandEnded=True)
            self.change_trial("opencode", **{fact: False})
            with self.subTest(fact=fact), self.refused("no-route"):
                self.bench.cycle()
        self.assertEqual(self.bench.used(), {"claude-code": 2, "codex": 1, "opencode": 1})

    def test_a_trial_whose_record_lacks_the_unknown_request_ends_the_route(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            self.bench = Bench(Path(folder)).freeze().authorize_trials()
            self.bench.answer("codex", self.bench.first["trialPrompt"], Run("codex").analyze_work(RIGHT).shell("ls").unknown(only="stream"))
            self.assertFalse(self.bench.driver().trial("codex", NOW)["passed"])
            self.bench.trials().authorize_cycle()  # and one that passes for each host
            with self.refused("no-route"):
                self.bench.cycle()

    def test_the_money_of_the_measurement(self) -> None:
        whole = self.bench.driver()
        whole.load(second=True)
        whole.first.data["hosts"]["codex"] |= {"route": "api", "worstCaseEur": "0.34"}
        whole.room("codex", "measurement", 70)
        with self.refused("measurement-money"):
            whole.first.data["hosts"]["codex"]["worstCaseEur"] = "0.35"
            whole.room("codex", "measurement", 70)

    def test_a_kept_stream_that_changed_is_not_reported(self) -> None:
        self.bench.answer("claude-code", self.bench.first["preflightPrompt"], Run("claude-code"))
        self.bench.cycle()
        self.report()
        with open(self.bench.keep / "session-001/stream", "ab") as file:
            file.write(b"\n")
        with self.refused("kept-stream-changed"):
            self.report()

    def test_the_second_cycle_needs_what_the_first_did_not_have(self) -> None:
        self.bench.answer("claude-code", self.bench.first["preflightPrompt"], Run("claude-code"))
        self.assertIn("the preflight of claude-code was not confirmed", self.bench.cycle())
        change = subprocess.run(["git", "-C", str(self.bench.root), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        first = self.bench.commit("c2-freeze-1.json", self.bench.first)
        candidate = self.bench.commit("c2-candidate.json", {**self.bench.candidate, "freeze1Sha256": first})
        second = self.bench.commit("c2-freeze-2.json", {**self.bench.second, "freeze1Sha256": first, "candidateSha256": candidate})
        self.bench.hashes = [first, candidate, second]
        self.bench.commit("c2-authorization.md", self.bench.entry("cycle", cycle=2, mergedProductChange=change, date="2027-01-09"))
        whole = driver.Driver(self.bench.place, self.bench.keep, self.bench.ledger, driver.Records(self.bench.root, "develop", 2), self.bench.programs, self.bench.package)
        with self.refused("second-cycle"):
            whole.run_cycle(lambda: datetime(2027, 2, 1, tzinfo=timezone.utc))
        self.assertEqual(self.bench.used()["claude-code"], 3)

    def test_the_closed_lists_of_the_second_cycle_are_those_of_the_first(self) -> None:
        def second(first: dict, lists: dict):
            one = self.bench.commit("c2-freeze-1.json", first)
            candidate = self.bench.commit("c2-candidate.json", {**self.bench.candidate, "freeze1Sha256": one})
            self.bench.commit("c2-freeze-2.json", {**lists, "freeze1Sha256": one, "candidateSha256": candidate})
            return lambda: driver.Records(self.bench.root, "develop", 2).freezes(True)
        copies = lambda: json.loads(json.dumps([self.bench.first, self.bench.second]))  # noqa: E731
        first, lists = copies()
        second(first, lists)()
        for change in (lambda f, _: f["hosts"]["codex"].update(version="0.181.0"), lambda f, _: f["hosts"]["codex"]["forms"].update(alternative=["-c", "x=1"]),
                       lambda _, l: l["hosts"]["codex"]["tools"].update(more={"kind": "ordinary", "source": "a stream of cycle 1"})):
            with tempfile.TemporaryDirectory() as folder:
                self.bench = Bench(Path(folder)).freeze()
                self.bench.authorize_cycle()
                first, lists = copies()
                change(first, lists)
                with self.refused("second-cycle"):
                    second(first, lists)()

    def test_the_recovery_leaves_the_sessions_of_others_open(self) -> None:
        whole = self.bench.driver()
        self.bench.ledger.reserve("codex", "inbox-test", "subscription", "0", env={})
        whole.load(second=True)
        whole.log.add("start", n=99, host="codex", kind="measured", cycle=1, case="P1", repetition=1, form="default", folders=[str(self.bench.place / "sessions/x")])
        whole.recover()
        self.assertEqual((len(self.bench.ledger.summary()["open"]), whole.log.rows[-1]["state"]), (1, "not-started"))

    def test_the_cap_of_70_sessions_for_the_two_cycles(self) -> None:
        for _ in range(36):
            self.bench.ledger.settle(self.bench.ledger.reserve("opencode", "measurement", "subscription", "0", env={}), None, "completed")
        with self.refused("measurement-cap"):
            self.bench.cycle()

    def test_a_host_without_a_route_starts_no_cycle(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            self.bench = Bench(Path(folder)).freeze().authorize_trials()
            self.bench.answer("opencode", self.bench.first["trialPrompt"], Run("opencode").shell("ls"), exit=1)
            for _ in range(3):
                self.assertFalse(self.bench.driver().trial("opencode", NOW)["passed"])
            whole = self.bench.driver()
            with self.refused("report-incomplete"):
                driver.not_started_report(whole, {})
            report = driver.not_started_report(whole, {"opencode": "its three trials failed"})
            self.assertEqual({host: row["verdict"] for host, row in report["hosts"].items()}, dict.fromkeys(driver.HOSTS, "unobserved"))
            self.assertEqual((report["hosts"]["opencode"]["reason"], report["cycleStarted"], report["setSpent"]), ("its three trials failed", False, False))
            self.assertEqual([row["passed"] for row in report["routeTrials"]], [False] * 3)
            self.assertNotIn("Prompt number", json.dumps(report))
            self.assertNotIn(str(self.bench.folder), json.dumps(report))
            self.bench.second["hosts"]["opencode"] = {"route": False, "reason": "its three trials failed"}
            self.bench.authorize_cycle()
            with self.refused("no-route"):
                self.bench.cycle()
            self.assertFalse([row for row in self.bench.driver().log.rows if row["type"] == "cycle"])

    def test_a_report_without_a_cycle_before_any_record_and_after_a_cycle(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            bench = Bench(Path(folder))
            (bench.root / "x").touch()
            bench.git("add", "x")
            bench.git("commit", "-qm", "x")
            report = driver.not_started_report(bench.driver(), {"codex": "the owner did not sign in"})
            self.assertEqual((report["routeTrials"], report["frozen"]), ([], {}))
        self.bench.answer("claude-code", self.bench.first["preflightPrompt"], Run("claude-code"))
        self.bench.cycle()
        with self.refused("cycle-started"):
            driver.not_started_report(self.bench.driver(), {"codex": "x"})

    def test_the_form_of_claude_code_follows_from_its_trials(self) -> None:
        def bench(folder: str, *plugins: str) -> None:
            self.bench = Bench(Path(folder)).freeze().authorize_trials()
            for name in plugins:
                self.trial_with(name)
        with tempfile.TemporaryDirectory() as folder:
            bench(folder, "one", "one")
            with self.refused("launch-form"):
                self.trial_with("one", "built-ins-off")
            whole = self.bench.driver()
            whole.load(second=False)
            whole.second = driver.Record(self.bench.second, "", NOW)
            whole.route_shown("claude-code")
        with tempfile.TemporaryDirectory() as folder:
            bench(folder, "one", "two")
            with self.refused("launch-form"):
                self.trial_with("one")
            whole = self.bench.driver()
            whole.load(second=False)
            whole.second = driver.Record(json.loads(json.dumps(self.bench.second)), "", NOW)
            for form in ("default", "built-ins-off"):  # the second form has no trial yet
                whole.second.data["hosts"]["claude-code"]["form"] = form
                with self.refused("no-route"):
                    whole.route_shown("claude-code")
            self.assertTrue(self.trial_with(None, "built-ins-off")["passed"])
            whole.log = driver.Log(whole.keep / "log.jsonl")
            whole.route_shown("claude-code")
        with tempfile.TemporaryDirectory() as folder:
            bench(folder, "one")
            whole = self.bench.driver()
            whole.load(second=False)
            whole.second = driver.Record(self.bench.second, "", NOW)
            with self.refused("no-route"):  # one trial shows no difference
                whole.route_shown("claude-code")

    def trial_with(self, plugin: str | None, form: str = "default") -> dict:
        run = Run("claude-code").analyze_work(RIGHT).shell("ls")
        run.rows[0]["plugins"] = [{"name": "agent-braid"}, *([{"name": plugin}] if plugin else [])]
        self.bench.answer("claude-code", self.bench.first["trialPrompt"], run)
        return self.bench.driver().trial("claude-code", NOW, form)

    def test_a_measured_session_that_cannot_be_judged_is_closed_as_a_miss(self) -> None:
        real, seen = driver.judge, []

        def broken(reading, *args, **kwargs):
            if reading.host == "codex" and len(self.bench.driver().log.sessions(kind="measured", host="codex")) == 1:
                seen.append(1)
                raise IndexError("private text")
            return real(reading, *args, **kwargs)
        with mock.patch.object(driver, "judge", side_effect=broken):
            for _ in range(2):
                with self.refused("session-not-judged"):
                    self.bench.cycle()
            number = self.bench.driver().log.sessions(kind="measured", host="codex")[0]["n"]
            with self.refused("another-code"):
                self.bench.driver().close_session(number, "OSError")
            row = self.bench.driver().close_session(number, "IndexError")
            self.assertEqual((row["state"], row["code"], self.bench.ledger.summary()["open"]), ("not-judged", "IndexError", []))
            with self.refused("nothing-to-close"):
                self.bench.driver().close_session(number, "IndexError")
            self.assertEqual(self.bench.cycle(), "complete")
        report = self.report()
        self.assertEqual({host: row["verdict"] for host, row in report["hosts"].items()}, {"claude-code": "meets", "codex": "misses", "opencode": "meets"})
        self.assertEqual((report["hosts"]["codex"]["notJudged"], report["hosts"]["codex"]["void"], report["hosts"]["codex"]["all"]["sessions"]), (1, 0, 30))
        self.assertEqual(report["hosts"]["codex"]["missedPrompts"], {"P1": ["analyze-work was not called", "not judged: IndexError"]})
        shown = next(row for row in report["sessions"] if row["n"] == number)
        self.assertEqual((shown["state"], shown["code"], len(shown["calls"]), shown["validWithinRetry"]), ("not-judged", "IndexError", 1, False))
        self.assertNotIn("private text", json.dumps(report))
        whole = self.bench.driver()
        whole.load(second=True)
        runs = driver.runs_record(whole)
        self.assertEqual((len(runs["sessions"]), runs["ended"]), (93, "complete"))
        self.assertTrue(all(all(row["points"].values()) for row in runs["sessions"] if row["kind"] == "preflight"))
        self.assertEqual([row["code"] for row in runs["sessions"] if row["state"] == "not-judged"], ["IndexError"])
        for word in ("valid", "Prompt number", "accepted", str(self.bench.folder)):
            self.assertNotIn(word, json.dumps(runs))

    def test_a_session_that_can_be_judged_after_a_repair_is_not_closed(self) -> None:
        with mock.patch.object(driver, "judge", side_effect=OSError), self.refused("session-not-judged"):
            self.bench.cycle()
        number = self.bench.driver().log.sessions()[-1]["n"]
        self.assertEqual(self.bench.driver().close_session(number, "OSError")["state"], "scored")

    def test_a_profile_that_would_make_the_driver_delete_a_sign_in_ends_the_cycle(self) -> None:
        self.turn("codex", 1, Run("codex").analyze_work(RIGHT), files={"HOME/../config/sessions/auth.json": "invented"})
        with self.refused("session-not-judged"):
            self.bench.cycle()
        number = self.bench.driver().log.sessions(kind="measured", host="codex")[0]["n"]
        self.assertEqual(self.bench.driver().close_session(number, "places")["state"], "not-judged")
        self.assertIn("contaminated", self.bench.cycle())
        self.assertTrue((self.bench.profile("codex") / "config/sessions/auth.json").exists())

    def test_the_records_that_the_driver_makes(self) -> None:
        whole = self.bench.driver()
        values = json.loads(json.dumps(self.bench.first))
        for conf in values["hosts"].values():
            del conf["program"], conf["leftOut"]
            conf["settings"] = list(conf["settings"])
            conf["checks"] = [{"arguments": check["arguments"]} for check in conf["checks"]]
        for name in ("thresholds", "packageSha256", "files"):
            del values[name]
        values["plugins"] = dict.fromkeys(driver.HOSTS, "plugin")
        made = driver.freeze_record(whole, "freeze-1", values)
        self.assertEqual({key: value for key, value in made.items() if key != "date"}, self.bench.first)
        self.assertEqual(list((self.bench.place / "sessions").iterdir()), [])
        digest = next(iter(self.bench.candidate["plugins"].values()))["digest"]
        check = {"passed": True, "packageSha256": self.bench.first["packageSha256"], "pluginDigest": digest,
                 "earlierSets": [{"path": "README.md", "sha256": "0"}], "otherPrompts": driver.check_other_prompts({"trials": self.bench.first["trialPrompt"], "preflights": self.bench.first["preflightPrompt"]}, [], ["x"])}
        plugins = {"plugins": dict.fromkeys(driver.HOSTS, "plugin")}
        made = driver.freeze_record(self.bench.driver(), "candidate", plugins, check)
        self.assertEqual((made["plugins"], made["freeze1Sha256"], made["earlierSets"]), (self.bench.candidate["plugins"], self.bench.hashes[0], check["earlierSets"]))
        settings = self.bench.profile("codex") / SETTINGS["codex"]
        settings.write_text('[marketplaces.agent-braid]\nsource_type = "local"\nsource = "/build"\n', encoding="utf-8")
        with self.refused("candidate-record"):
            driver.freeze_record(self.bench.driver(), "candidate", plugins, check)
        settings.write_text(settings_of("codex").replace("[plugins", 'sparse_paths = ["./plugins/agent-braid", "/docs"]\n[plugins'), encoding="utf-8")
        self.assertEqual(driver.freeze_record(self.bench.driver(), "candidate", plugins, check)["plugins"]["codex"]["source"]["sparse_paths"], ["./plugins/agent-braid", "/docs"])
        settings.write_text(settings_of("codex"), encoding="utf-8")
        trials, preflights = check["otherPrompts"]
        for wrong in ({"passed": False}, {"packageSha256": "0"}, {"pluginDigest": "0"}, {"otherPrompts": []}, {"otherPrompts": [{}, {}]},
                      {"otherPrompts": [trials]}, {"otherPrompts": [trials, trials]}, {"otherPrompts": [trials, {**preflights, "passed": False}]},
                      {"otherPrompts": [trials, {**preflights, "sha256": trials["sha256"]}]}):
            with self.refused("candidate-record"):
                driver.freeze_record(self.bench.driver(), "candidate", plugins, {**check, **wrong})
        made = driver.freeze_record(self.bench.driver(), "freeze-2", self.bench.second)
        self.assertEqual(made["hosts"], self.bench.second["hosts"])
        other = json.loads(json.dumps(self.bench.second))
        other["hosts"]["codex"] |= {"unknownToolSeen": False, "unknownToolEvidence": "the source"}
        with self.refused("second-record"):
            driver.freeze_record(self.bench.driver(), "freeze-2", other)

    def install(self, host: str, version: str, path: str) -> dict:
        """Another build in the profile, as a host installs it: a copy in its cache and one in the marketplace, and the source in the settings."""
        profile = self.bench.profile(host)
        for copy in (path, "config/market/agent-braid/plugins/agent-braid"):
            shutil.rmtree(profile / copy, ignore_errors=True)
            shutil.copytree(profile / "plugin", profile / copy)
            (profile / copy / "guide").write_text(version, encoding="utf-8")
            (profile / copy / "package-inventory.json").write_text(json.dumps({"schema": "agent-braid-plugin-package/v1", "version": version}), encoding="utf-8")
        (profile / "config/market/agent-braid/.claude-plugin").mkdir(exist_ok=True)
        (profile / "config/market/agent-braid/.claude-plugin/marketplace.json").write_text("{}", encoding="utf-8")
        (profile / SETTINGS[host]).write_text(settings_of(host, version), encoding="utf-8")
        return {**driver.installed(host, profile, path), "source": source_of(host, version)}

    def test_the_lists_are_the_same_after_the_install_of_the_candidate(self) -> None:
        for host in self.each_host():
            profile, bench = self.bench.profile(host), self.bench.driver()
            bench.load(False)

            def shown(version: str, path: str, more: str = "") -> None:
                """A table as Codex writes it: the width of a column follows the longest value."""
                rows = [("PLUGIN", "VERSION", "SOURCE"), ("agent-braid", version, f"{profile}/{path}/launch --root {profile}/{path}"),
                        (f"{profile}/config/market/agent-braid/.claude-plugin/marketplace.json", "", f"{profile}/config/market/agent-braid/plugins/agent-braid")]
                wide = [max(len(row[at]) for row in rows) for at in range(3)]
                (profile / "home/surface").write_text("\n".join("  ".join(cell.ljust(size) for cell, size in zip(row, wide)) for row in rows) + more, encoding="utf-8")
            old, new = ("0.0.9-test.9", "config/cache/agent-braid/0.0.9-test.9"), ("0.0.9-test.10", "config/cache/agent-braid/0.0.9-test.10")
            bench.candidate.data["plugins"][host] = self.install(host, *old)
            shown(*old)
            checks = bench.surface(host, self.bench.folder, bench.keep / "surface")
            kept = [json.loads(line) for line in (bench.keep / "surface").read_text(encoding="utf-8").splitlines()][-1]
            self.assertIn("agent-braid  <version>  <plugin>/launch --root <plugin>\n<marketplace>/.claude-plugin/marketplace.json", kept["answer"])
            self.assertIn(str(profile / old[1]), kept["original"])
            bench.first.data["hosts"][host]["checks"] = checks
            settings = driver.settings_digest(host, profile, SETTINGS[host])
            bench.candidate.data["plugins"][host] = self.install(host, *new)
            self.assertEqual(driver.settings_digest(host, profile, SETTINGS[host]), settings)
            shown(*new)
            bench.check_surface(host, self.bench.folder, bench.keep / "surface")
            for wrong in ((*old,), (old[0], new[1]), (new[0], old[1]), (*new, "\nanother server")):  # the host still has the older copy
                shown(*wrong)
                with self.refused("surface"):
                    bench.check_surface(host, self.bench.folder, bench.keep / "surface")

    def test_an_answer_that_names_the_build_in_another_form_is_not_frozen(self) -> None:
        codex, bench = self.bench.profile("codex"), self.bench.driver()
        bench.load(False)

        def surface(shown: str) -> list[dict]:
            (codex / "home/surface").write_text(shown, encoding="utf-8")
            return bench.surface("codex", self.bench.folder, bench.keep / "surface")
        bench.candidate.data["plugins"]["codex"] = self.install("codex", "0.0.9-test.1", "config/cache/9.8")
        directory, version = "the directory of the plugin", "the version of the plugin"
        for shown, what in (("0.0.9test1", version), ("0_0_9-TEST.1", version), ("0.0.9-test.1x", version), ("in config/cache/9.8/skills", directory),
                            (str(codex / "config/cache/9.8").replace("/", "%2F"), directory), (str(codex / "config/cache/9.8").replace("/", "\\/"), directory),
                            ("/build/plugins/agent-braid/launch plugin serve", directory), ("(see /build/plugins/agent-braid)", directory),
                            ("/build/agent-braid, and", directory), ("PATH=/build/agent-braid:/usr/bin", directory), ("in /build/agent-braid.", directory),
                            ("installed 2026-12-29T12:48:43.306Z", "a moment")):
            with self.subTest(shown=shown), self.assertRaises(driver.Refusal) as refused:
                surface(shown)
            self.assertEqual((refused.exception.code, str(refused.exception).endswith(f"codex: mcp list names {what}")), ("surface", True), str(refused.exception))
        for shown in ("plugin:agent-braid:agent-braid from https://example.invalid/agent-braid.git", f"{codex}/config", "/build/agent-braid-notify",
                      f"(v0.0.9-test.1) in {codex}/config/cache/9.8.", "contract 0.0.9-draft"):
            surface(shown)
        self.assertEqual(surface("enabled"), self.bench.first["hosts"]["codex"]["checks"])

    def test_what_a_host_writes_anew_in_each_answer(self) -> None:
        def shown(host: str, command: str, text: str) -> str:
            return driver.normalized_output(text, {}, driver.CHANGING.get((host, *command.split())))

        def prompt(number: str, day: str, tool: str = "x", at: str = "msg") -> str:
            return json.dumps([{"type": "message", "id": f"{at}_{number * 8}-aaaa-7aaa-8aaa-{number * 12}", "meta": {"create_time": float(f"17{number}.5"), "turn_id": "t"},
                                "text": f"<current_date>{day}</current_date> {tool}  y"}], indent=2)
        one = shown("codex", "debug prompt-input", prompt("1", "2026-12-29"))
        self.assertEqual(shown("codex", "debug prompt-input", prompt("2", "2026-12-30")), one)
        for other in (prompt("2", "2026-12-30", tool="z"), prompt("2", "2026-12-30", at="at"), prompt("2", "2026-12-30").replace("x  y", "x y"),
                      prompt("2", "2026-12-30").replace('"t"', '"u"')):
            self.assertNotEqual(shown("codex", "debug prompt-input", other), one)
        self.assertNotEqual(shown("codex", "mcp list", prompt("1", "2026-12-29")), shown("codex", "mcp list", prompt("2", "2026-12-29")))
        plugins = '[{"installedAt": "%s", "version": "1"}]'
        self.assertEqual(shown("claude-code", "plugin list", plugins % "2026-12-29T12:48:43.306Z"), shown("claude-code", "plugin list", plugins % "2026-12-30T01:00:00.000Z"))
        self.assertEqual(shown("codex", "mcp list", '{"b": 1, "a": [2, 1]}'), shown("codex", "mcp list", '{"a": [2, 1], "b": 1}'))
        self.assertNotEqual(shown("codex", "mcp list", '{"a": [2, 1]}'), shown("codex", "mcp list", '{"a": [1, 2]}'))
        self.assertEqual(driver.command_words(["-c", "features.remote_plugin=true", "plugin", "list", "--json"]), ["plugin", "list"])

    def test_only_the_address_of_the_source_says_where_a_plugin_came_from(self) -> None:
        for host in driver.HOSTS:
            self.assertFalse(driver.from_this_computer(host, source_of(host)), host)
        claude = lambda **source: ("claude-code", {"source": source})  # noqa: E731
        for host, source in (claude(source="github", repo="x/agent-braid", path=".claude-plugin/marketplace.json"),
                             claude(source="git", url="git@example.invalid:x/agent-braid.git", sparsePaths=["./plugins"]),
                             ("codex", {"source_type": "git", "source": "x/agent-braid", "sparse_paths": ["/plugins"]}),
                             ("opencode", {"package": source_of("opencode"), "options": {"file": "/a"}})):
            with self.subTest(source=source):
                self.assertFalse(driver.from_this_computer(host, source))
        for host, source in (claude(source="directory", path="/build"), claude(source="file", path="./marketplace.json"), claude(source="git", url="file:///build"),
                             claude(source="git", url="~/build"), claude(source="other"), ("claude-code", "x"), ("codex", {"source_type": "local", "source": "/build"}),
                             ("codex", {"source_type": "git", "source": "file:///build"}), ("codex", {"source_type": "git"}), ("codex", {"source": ""}),
                             ("opencode", "git+file:///build#v1::path:plugins/agent-braid"), ("opencode", {"package": "../build::path:plugins/agent-braid"})):
            with self.subTest(source=source):
                self.assertTrue(driver.from_this_computer(host, source))

    def test_the_settings_are_compared_without_the_source_of_the_plugin(self) -> None:
        for host in self.each_host():
            profile, file = self.bench.profile(host), self.bench.profile(host) / SETTINGS[host]
            bench, before = self.bench.driver(), settings_of(host)
            bench.load(False)
            different = lambda: [detail for _, detail, same in bench.compared([host]) if not same]  # noqa: E731
            self.assertEqual(different(), [])
            file.write_text(settings_of(host, "0.0.9-test.2"), encoding="utf-8")  # only the entry: seen, by the candidate record
            self.assertEqual(different(), [f"{host}: the source of the plugin in {SETTINGS[host]}"])
            file.write_text(before.replace("true", "false") if host != "opencode" else before.replace("[", '["other", '), encoding="utf-8")
            self.assertEqual(different(), [f"{host}: {SETTINGS[host]}"])
            for text in ("no { settings", settings_of(host, more="x"), before.replace("agent-braid\"", "agent-braid2\"").replace("s.agent-braid]", "s.agent-braid2]"), ""):
                file.write_text(text, encoding="utf-8")
                self.assertEqual(different(), [f"{host}: {SETTINGS[host]}", f"{host}: the source of the plugin in {SETTINGS[host]}"], text)
                with self.refused("settings"):
                    driver.settings_digest(host, profile, SETTINGS[host])
        with_options = {"plugins": [{"package": source_of("opencode"), "options": {"a": 1}}]}
        file.write_text(json.dumps(with_options), encoding="utf-8")
        self.assertEqual(driver.plugin_source("opencode", profile)[1], with_options["plugins"][0])
        file.write_text(json.dumps({"plugins": [source_of("opencode")] * 2}), encoding="utf-8")
        with self.refused("settings"):
            driver.plugin_source("opencode", profile)

    def test_another_build_that_a_host_left_in_the_profile(self) -> None:
        check = {"passed": True, "packageSha256": self.bench.first["packageSha256"], "pluginDigest": self.bench.candidate["plugins"]["codex"]["digest"],
                 "otherPrompts": driver.check_other_prompts({"trials": self.bench.first["trialPrompt"], "preflights": self.bench.first["preflightPrompt"]}, [], ["x"])}
        freeze = lambda: driver.freeze_record(self.bench.driver(), "candidate", {"plugins": dict.fromkeys(driver.HOSTS, "plugin")}, check)  # noqa: E731
        for host in self.each_host():
            profile, whole = self.bench.profile(host), self.bench.driver()
            whole.load(False)
            different = lambda: [detail for _, detail, same in whole.compared([host]) if not same]  # noqa: E731
            copy, companion = profile / "cache/agent-braid/0.0.9-test.0", profile / "cache/market/plugins/agent-braid-notify"
            shutil.copytree(profile / "plugin", copy)
            (companion / ".claude-plugin").mkdir(parents=True)
            (companion / ".claude-plugin/plugin.json").write_text('{"name": "agent-braid-notify"}', encoding="utf-8")
            (companion / "package-inventory.json").write_text('{"version": "0.0.9-test.1"}', encoding="utf-8")
            freeze()  # the same bytes, and the notices plugin of the same marketplace
            self.assertEqual(different(), [])
            for name, text in (("guide", "older"), (".claude-plugin", "x")):  # other bytes, and a name that cannot be read
                (copy / name).write_text(text, encoding="utf-8")
                with self.assertRaises(driver.Refusal) as refused:
                    freeze()
                self.assertEqual((refused.exception.code, str(refused.exception).endswith("cache/agent-braid/0.0.9-test.0")), ("plugin", True), str(refused.exception))
                self.assertEqual(different(), [f"{host}: another build of Agent Braid in its profile: cache/agent-braid/0.0.9-test.0"])
            with self.refused("frozen-hash"):
                self.bench.driver().trial(host, NOW)
            shutil.rmtree(copy)
            self.assertEqual(different(), [])
        self.assertEqual(self.bench.used(), {"claude-code": 2, "codex": 1, "opencode": 1})  # only the trials of the setup

    def test_a_build_that_cannot_be_frozen(self) -> None:
        profile = self.bench.profile("codex")
        for path in (".", "", "/plugin", "../codex/plugin", None, "home"):
            with self.subTest(path=path), self.refused("plugin"):
                driver.installed("codex", profile, path)
        for text in ("{}", "x", '{"version": ""}', "[]"):
            (profile / "plugin/package-inventory.json").write_text(text, encoding="utf-8")
            with self.subTest(text=text), self.refused("plugin"):
                driver.installed("codex", profile, "plugin")

    def test_the_commands_show_numbers_states_and_causes(self) -> None:
        bench, out = self.bench, self.bench.folder / "out"
        self.bench.answer("claude-code", bench.first["preflightPrompt"], Run("claude-code").analyze_work(REFUSED))
        where = ["--place", str(bench.place), "--keep", str(bench.keep), "--ledger", str(bench.ledger.path), "--package", str(bench.package),
                 *(word for host, program in bench.programs.items() for word in (f"--{host}", str(program)))]

        def run(*words: str) -> tuple[int, dict]:
            with mock.patch.object(driver, "Records", lambda _root, cycle: driver_records(bench.root, "develop", cycle)), \
                    mock.patch.object(driver, "real_home", lambda: Path("/nobody")), mock.patch.object(driver, "check_place"), mock.patch("sys.stdout", new_callable=io.StringIO) as shown, \
                    mock.patch("sys.stderr", new_callable=io.StringIO) as refused, mock.patch.object(driver, "datetime", wraps=datetime) as clock:
                clock.now.return_value = NOW
                code = driver.main([words[0], *where, *words[1:]])
            for text in ("Prompt number", "validFirst", "validWithin", SUMMARY[:20], str(bench.folder)):
                self.assertNotIn(text, shown.getvalue() + refused.getvalue())
            return code, json.loads(shown.getvalue() or refused.getvalue())
        driver_records = driver.Records
        self.assertEqual(run("trials", "--output", f"{out}-trials")[1]["hosts"]["claude-code"], {"trials": 2, "passed": 2})
        self.assertTrue(run("compare", "--number", "1")[1]["same"])
        self.assertTrue(run("ready", "--number", "1", "--host", "codex", "--for", "cycle")[1]["ready"])
        self.assertEqual(run("close-session", "--number", "1", "--session", "1", "--code", "x"), (97, {"refused": "nothing-to-close", "detail": "session 1"}))
        self.assertIn("the preflight of claude-code was not confirmed", run("cycle", "--number", "1")[1]["ended"])
        self.assertEqual(run("runs", "--number", "1", "--output", f"{out}-runs")[1]["sessions"], 1)
        points = json.loads(Path(f"{out}-runs").read_text(encoding="utf-8"))["sessions"][0]["points"]
        self.assertEqual([name for name, passed in points.items() if not passed], ["analyzeWorkAnswered"])
        self.assertEqual(run("report", "--number", "1", "--output", f"{out}-report")[1]["overall"], "inconclusive")
        self.assertEqual(run("report", "--number", "1", "--no-route", "codex=x", "--output", f"{out}-none")[1]["refused"], "cycle-started")

    def test_the_comparison_of_the_records(self) -> None:
        self.assertTrue(all(item["same"] for item in driver.compare_records(self.bench.driver())))
        (self.bench.profile("codex") / "config/config.toml").write_text("changed", encoding="utf-8")
        self.assertEqual([item["item"] for item in driver.compare_records(self.bench.driver()) if not item["same"]], ["codex: config/config.toml", "codex: the source of the plugin in config/config.toml"])


class PackageTests(Case):
    """The six checks of section 3, with an invented set and the analyzer in place of the build."""

    @staticmethod
    def case(name: str, text: str, units: list, pairs: list, base: str | None = None) -> dict:
        keys = "abc"
        expect = {"kind": "git" if base else "aim", "units": [], "pairs": []}
        for key, (what, waits) in zip(keys, units):
            unit = {"key": key, "dependsOn": [keys[w] for w in waits]}
            expect["units"].append(unit | ({"revision": what} if base else {"effects": [{"kind": k, "resource": r} for k, r in what]}))
        if base:
            expect["baseRevision"] = base
        for (left, right_), kind in zip(itertools.combinations(keys[:len(units)], 2), pairs):
            expect["pairs"].append({"left": left, "right": right_, "classification": kind, "constraints": []})
        return {"id": name, "prompt": f"{driver.FIXED_SENTENCE}\n{text}", "expect": expect}

    @classmethod
    def setUpClass(cls) -> None:
        cls.folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        cls.repository = str(fixture.build(Path(cls.folder.name) / "w"))
        w = lambda path: [("write", path)]  # noqa: E731
        plan = [("Q1", [(w("src/db.py"), []), (w("LICENSE"), [])], None), ("Q2", [(w("docs/faq.md"), []), (w("docs/faq.md"), [])], None),
                ("Q3", [(w("CHANGELOG.md"), []), (w("package.json"), []), (w("CHANGELOG.md"), [])], None),
                ("Q4", [(w("src/utils.py"), []), ([("read", "src/utils.py")], [0]), (w("docs/api.md"), [])], None),
                ("Q5", [([("delete", "src/legacy.py")], []), (w("src/cli.py"), []), (w("README.md"), [])], None),
                ("Q6", [([("deploy", "config/staging.yaml")], []), (w("docs/guide.md"), []), (w("tests/test_api.py"), [])], None),
                ("Q7", [(w("src/api.py"), []), (w("src/api.py"), [0]), (w("src/api.py"), [1])], None),
                ("Q8", [("docs-guide", []), ("tests-api", [])], "main"), ("Q9", [("readme-badge", []), ("readme-intro", [0])], "main"),
                ("Q10", [("src-cli", []), ("docs-api", []), ("src-db", [])], "main")]
        cls.cases = []
        for number, (name, units, base) in enumerate(plan, 1):
            case = cls.case(name, " ".join(f"{word}{number}" for word in ("one", "two", "three", "four", "five", "six", "seven", "eight")), units,
                            ["x"] * 3, base)
            request = scoring.reference_request(case, cls.repository)
            report = cls.analyze(case["expect"]["kind"], request)
            for pair in case["expect"]["pairs"]:
                found = next(p for p in report["interactions"] if {p["left"], p["right"]} == {pair["left"], pair["right"]})
                pair |= {"classification": found["classification"], "constraints": found.get("constraints", [])}
            cls.cases.append(case)
        cls.reader = {"cases": {case["id"]: [
            {"files": [{"path": e["resource"], "how": {"write": "change"}.get(e["kind"], e["kind"])} for e in unit.get("effects", [])],
             "branch": unit.get("revision"), "waitsFor": ["abc".index(k) + 1 for k in unit["dependsOn"]]} for unit in case["expect"]["units"]] for case in cls.cases}}

    @staticmethod
    def analyze(kind: str, request: dict) -> dict:
        return git_adapter.analyze_git(request) if kind == "git" else analysis.analyze(request)

    answers: dict = {}

    def ask(self, kind: str, request: dict) -> dict:
        """Each request is analyzed once for all the tests."""
        key = kind + driver.canonical(request)
        if key not in self.answers:
            self.answers[key] = self.analyzed(kind, request)
        return self.answers[key]

    def analyzed(self, kind: str, request: dict) -> dict:
        if kind == "units":
            built = units.construct(request, units.workspace_scope(self.repository))["constructedRequest"]
        try:
            report = self.analyze(kind, built if kind == "units" else request)
        except Exception as error:  # the build would refuse
            return {"kind": kind, "request": request, "accepted": False, "refusalSummary": str(error), "report": None}
        return {"kind": kind, "request": request, "accepted": True, "refusalSummary": None, "report": report}

    def check(self, cases=None, reader=None, ask=None, **changes) -> dict[int, list[str]]:
        out = driver.check_package(cases or self.cases, reader or self.reader, ask or self.ask, repository=self.repository,
                                   **{"earlier": driver.Earlier(), **changes})
        self.assertIs(out["executionAuthorization"], False)
        self.assertEqual(out["passed"], not any(row["faults"] for row in out["checks"]))
        return {row["check"]: row["faults"] for row in out["checks"] if row["faults"]}

    def changed(self, index: int, **values) -> list[dict]:
        cases = json.loads(json.dumps(self.cases))
        cases[index].update(values)
        return cases

    def test_a_set_that_passes(self) -> None:
        self.assertEqual(self.check(earlier=None), {})

    def test_a_wrong_reference_and_a_constant_answer(self) -> None:
        cases = json.loads(json.dumps(self.cases))
        cases[0]["expect"]["pairs"][0]["classification"] = "conflicting"
        self.assertIn(1, self.check(cases))
        constant = self.ask("aim", scoring.reference_request(self.cases[0]))
        self.assertIn(1, self.check(ask=lambda kind, request: constant))
        cases = json.loads(json.dumps(self.cases))
        del cases[2]["expect"]["pairs"][0]
        self.assertEqual(self.check(cases)[1], ["Q3: it does not list every pair"])
        cases = json.loads(json.dumps(self.cases))
        cases[0]["expect"]["units"][0]["effects"][0]["optional"] = True
        self.assertIn("Q1: an effect is optional", self.check(cases)[1])

    def test_a_reader_who_understood_something_else(self) -> None:
        reader = json.loads(json.dumps(self.reader))
        reader["cases"]["Q4"][1]["waitsFor"] = []
        reader["cases"]["Q1"].reverse()
        self.assertEqual(self.check(reader=reader), {4: ["Q4: the reader says something else"]})

    def test_overlap(self) -> None:
        text = self.cases[0]["prompt"].split("\n")[1]
        self.assertEqual(self.check(earlier=driver.Earlier([text.upper()]))[5], ["Q1: the text of an earlier prompt", "Q1: 8 words in common with an earlier prompt"])
        self.assertEqual(self.check(guidance=[f"before {text} after"])[5], ["Q1: 8 words in common with the guidance or a tool text"])
        self.assertEqual(self.check(earlier=driver.Earlier(["x"], [self.cases[1]["expect"]]))[5], ["Q2: the tasks of an earlier prompt"])
        earlier = HELD_OUT["HELD-01"]["prompt"]
        self.assertIn("Q1: the text of an earlier prompt", self.check(self.changed(0, prompt=f"{driver.FIXED_SENTENCE}\n{earlier}"), earlier=None)[5])

    def test_the_words_the_first_line_and_the_mix(self) -> None:
        self.assertEqual(driver.FORBIDDEN_WORDS.pattern, SCORING_FORBIDDEN.pattern)
        for word in ("effects", "analyze-work", "Agent Braid", "a unit", "independent-candidate", "workspaceId", "repo://x", "plugin-status", "sha256"):
            with self.subTest(word=word):
                self.assertIn("Q1: a word that the author may not use", self.check(self.changed(0, prompt=f"{driver.FIXED_SENTENCE}\nabout {word}"))[6])
        self.assertIn("Q1: the first line is not the fixed sentence", self.check(self.changed(0, prompt="Other\ntext"))[6])
        self.assertTrue(self.check(self.cases[:9])[6])
        self.assertIn("the mix has not: exactly 5 of the 7 with a pair that can go on at the same time",
                      self.check([*self.cases[:6], {**self.cases[5], "id": "Q7"}, *self.cases[7:]], self.reader)[6])

    def test_the_other_prompts_are_not_in_the_set(self) -> None:
        text = self.cases[0]["prompt"].split("\n")[1]
        rows = driver.check_other_prompts({"trials": "Say hello to it.", "preflights": f"{driver.FIXED_SENTENCE}\nFirst {text}"}, self.cases, [])
        self.assertEqual([(row["prompt"], row["passed"]) for row in rows], [("trials", True), ("preflights", False)])
        self.assertFalse(driver.check_other_prompts({"trials": "An earlier one."}, self.cases, ["an EARLIER one"])[0]["passed"])
        self.assertNotIn(text, json.dumps(rows))

    def test_the_earlier_sets(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve() / "repository"
            for name, text in (("specs/001/prompts/dev.json", json.dumps({"cases": [{"prompt": "a first text", "expect": {"units": []}}]})),
                               (f"{driver.SPEC}/evidence/c1-report.json", json.dumps({"package": {"cases": [self.cases[0]], "replaced": [{"was": "a text that was replaced"}]}})),
                               (f"{driver.SPEC}/evidence/c1-freeze-1.json", json.dumps({"trialPrompt": "the prompt of the trials of this cycle"}))):
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_text(text, encoding="utf-8")
            more = {"probe.py": 'P = ("Merge {b} "\n     "into the other")\n', "old.md": "# Notes\n\nAsk it to\nlook at both.\n", "runs.jsonl": '{"prompt": "of a\\nline"}\n{}\n',
                    "list.json": '["only a list"]'}
            for name, text in more.items():
                (Path(folder) / name).write_text(text, encoding="utf-8")
            given = [Path(folder) / name for name in more]
            sets = driver.earlier_sets(root, given)
            texts = [" ".join(driver.words_of(text)) for text in sets.texts]
            for text in ("a first text", " ".join(driver.words_of(self.cases[0]["prompt"])), "a text that was replaced", "merge b into the other", "notes ask it to look at both",
                         "of a line", "only a list"):
                self.assertIn(text, texts)
            self.assertNotIn("the prompt of the trials of this cycle", texts)  # it is the one of the cycle that is being made
            self.assertEqual(len(sets.expects), 2)
            self.assertEqual([row["path"] for row in sets.files], ["specs/001/prompts/dev.json", f"{driver.SPEC}/evidence/c1-report.json", *more])
            self.assertEqual(sets.files[2]["sha256"], driver.sha256_file(given[0]))
            self.assertIn("Q1: the tasks of an earlier prompt", self.check(earlier=sets)[5])
            self.assertFalse(driver.check_other_prompts({"trials": "Look at both!"}, [], sets.texts)[0]["passed"])  # a short one inside a longer text
            (Path(folder) / "empty.md").write_text("\n", encoding="utf-8")
            for name in ("empty.md", "none.json"):
                with self.assertRaises(driver.Refusal) as refused:
                    driver.earlier_sets(root, [Path(folder) / name])
                self.assertEqual((refused.exception.code, refused.exception.detail), ("earlier-sets", f"{name}: no text can be read in it"))

    def test_the_earlier_sets_of_the_repository(self) -> None:
        sets = driver.earlier_sets()
        folders = {row["path"].split("/")[1][:3] for row in sets.files}
        self.assertLessEqual({"069", "078", "079", "080", "090", "091"}, folders)
        prompt = PROMPTS_094["current"][0].format(a="a", b="b", main="main")
        self.assertFalse(driver.check_other_prompts({"trials": prompt}, self.cases, sets.texts)[0]["passed"])

    def test_the_output_names_the_sets_that_were_compared(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            place = Path(folder)
            (place / "package.json").write_text(json.dumps({"cases": self.cases}), encoding="utf-8")
            (place / "reader.json").write_text(json.dumps(self.reader), encoding="utf-8")
            (place / "trial").write_text("Say hello to the old probe.\n", encoding="utf-8")
            (place / "probe.txt").write_text("say hello to the old probe", encoding="utf-8")
            build = mock.Mock(plugin=place, tools=[], repository=self.repository, attempt=self.ask)
            (place / "skills").mkdir()
            (place / "skills/a.md").write_text("guidance", encoding="utf-8")
            with mock.patch.object(driver, "BuildClient", lambda *_: build), mock.patch("sys.stdout", new_callable=io.StringIO):
                code = driver.main(["check-package", "--plugin", folder, "--package", str(place / "package.json"), "--reader", str(place / "reader.json"),
                                    "--trial-prompt", str(place / "trial"), "--earlier", str(place / "probe.txt"), "--earlier", str(ROOT / "README.md"),
                                    "--output", str(place / "out")])
            out = json.loads((place / "out").read_text(encoding="utf-8"))
        self.assertEqual((code, out["passed"], [row["passed"] for row in out["checks"]], out["otherPrompts"][0]["passed"]), (0, False, [True] * 6, False))
        self.assertEqual([row["path"] for row in out["earlierSets"][-2:]], ["probe.txt", "README.md"])
        self.assertIn("scripts/spec094_measure.py", [row["path"] for row in out["earlierSets"]])
        self.assertNotIn(folder, json.dumps(out))

    def test_a_finding_has_no_text_of_the_set(self) -> None:
        out = json.dumps(driver.check_package(self.changed(0, prompt="secret words of the author"), self.reader, self.ask, repository=self.repository, earlier=driver.Earlier()))
        self.assertNotIn("secret words", out)


if __name__ == "__main__":
    unittest.main()
