# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-094 T012: the cases, the plan, the route, one session, the score and the summary. The host is a stand-in written here;
no host and no model is started, and the home of the person who runs the tests is never the home of a session."""

from __future__ import annotations

import contextlib
import functools
import io
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import textwrap
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from scripts import spec094_measure as module
from scripts.beta_session_ledger import Ledger
from scripts.spec094_measure import COMPANION, MAIN, REGISTERED, HostRoute, Refused

FAKE_HOST = textwrap.dedent('''\
    import json, os, pathlib, re, subprocess, sys
    here, argv = pathlib.Path(__file__).parent, sys.argv[1:]
    values = lambda flag: [argv[i + 1] for i, a in enumerate(argv) if a == flag]
    act = json.loads((here / "behaviour.json").read_text())
    prompt, session = sys.stdin.read(), values("--session-id")[0]
    (here / "seen.json").write_text(json.dumps({"argv": argv, "env": dict(os.environ), "cwd": os.getcwd(), "prompt": prompt}))
    out = lambda event: print(json.dumps(event), flush=True)
    if act.get("update"):
        (here / "installed-version").write_text(act["update"])
    if act.get("void"):
        sys.exit(1)
    plugins = [{"name": json.loads((pathlib.Path(p) / ".claude-plugin/plugin.json").read_text())["name"], "path": p}
               for p in values("--plugin-dir")] + act.get("extraPlugins", [])
    out({"type": "system", "subtype": act.get("init", "init"), "session_id": session, "model": values("--model")[0], "tools": ["Bash"],
         "mcp_servers": [], "plugins": plugins, "claude_code_version": "9.9.9"})
    for line in act.get("raw", []):
        print(line.replace("SESSION", session), flush=True)
    for plugin in plugins:
        if (pathlib.Path(plugin["path"]) / "names.sh").exists() and not act.get("noHook"):
            subprocess.run(["sh", plugin["path"] + "/names.sh"], input=json.dumps({"session_id": act.get("hookSession", session)}).encode(), env={**os.environ, "CLAUDE_PLUGIN_ROOT": plugin["path"], **act.get("hookEnv", {})})
    lines, denials = [json.dumps({"type": "user", "sessionId": session})], []
    for index, command in enumerate(act.get("commands", [])):
        out({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": f"t{index}", "name": "Bash", "input": {"command": command}}]}})
        if command.startswith("git") and index not in act.get("noHookEvent", []) and any(p["name"] == "agent-braid-notify" for p in plugins):
            said = {"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": act["notice"]}} if index == act.get("noticeAt") else ""
            out({"type": "system", "subtype": "hook_response", "hook_id": f"h{index}", "hook_name": "PreToolUse:Bash", "hook_event": "PreToolUse",
                 "stdout": said and json.dumps(said), "exit_code": 0, "outcome": "success", **act.get("hookEvent", {})})
        if index in act.get("deny", []):
            denials.append({"tool_name": "Bash", "tool_use_id": f"t{index}"})
            out({"type": "system", "subtype": "permission_denied", "tool_name": "Bash", "tool_use_id": f"t{index}", "decision_reason_type": "mode",
                 "message": "Permission to use Bash has been denied.", "session_id": session})  # its message is a text (host documentation)
        else:
            subprocess.run(command, shell=True, capture_output=True)
            if index == act.get("noticeAt") and (act.get("noticeAnyway") or any(p["name"] == "agent-braid-notify" for p in plugins)):
                lines.append(json.dumps({"type": "attachment", "sessionId": session, "text": act["notice"]}))
                log = pathlib.Path(os.environ["AGENT_BRAID_HOME"]) / "notify"
                log.mkdir(mode=0o700, exist_ok=True)
                (log / "notices.log").write_text(act["record"] + "\\n")
        out({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": f"t{index}"}]}})
    out({"type": "assistant", "message": {"content": [{"type": "text", "text": "done"}]}})
    config = pathlib.Path(os.environ.get("CLAUDE_CONFIG_DIR", os.environ["HOME"] + "/.claude"))
    if not act.get("noTranscript"):
        target = config / "projects" / re.sub(r"[^A-Za-z0-9]", "-", os.getcwd())
        target.mkdir(parents=True, exist_ok=True)
        (target / (session + ".jsonl")).write_text("\\n".join(lines) + "\\n")
    if act.get("hang"):
        import time
        time.sleep(20)
    out({"type": "result", "subtype": "success", "is_error": False, "num_turns": 2, "permission_denials": denials})
''')
# One event of every type of the documented union that is not in the stream above, with its documented fields that matter here.
OTHER_EVENTS = [
    {"type": "user", "message": {"role": "user", "content": "a prompt as text"}, "isReplay": True},
    {"type": "stream_event", "event": {"type": "message_start", "message": {"content": []}}},
    *({"type": "system", "subtype": subtype, **more} for subtype, more in (
        ("compact_boundary", {"compact_metadata": {"trigger": "auto"}}), ("status", {"status": None}), ("local_command_output", {"content": "x"}),
        ("hook_started", {"hook_id": "h", "hook_name": "Stop", "hook_event": "Stop"}),
        ("hook_progress", {"hook_id": "h", "hook_name": "PreToolUse:Bash", "hook_event": "PreToolUse", "stdout": "", "output": ""}),
        ("plugin_install", {"status": "completed"}), ("task_notification", {"summary": "x"}), ("task_started", {"description": "x"}),
        ("task_progress", {"description": "x"}), ("task_updated", {"patch": {}}), ("background_tasks_changed", {"tasks": []}),
        ("thinking_tokens", {"estimated_tokens": 5}), ("session_state_changed", {"state": "running"}), ("worker_shutting_down", {"reason": "x"}),
        ("commands_changed", {"commands": []}), ("notification", {"key": "k", "text": "x"}), ("files_persisted", {"files": []}),
        ("memory_recall", {"memories": []}), ("elicitation_complete", {"elicitation_id": "e"}), ("api_retry", {"attempt": 1, "error": "overloaded"}),
        ("control_request_progress", {"request_id": "r", "status": "started"}), ("model_refusal_no_fallback", {"original_model": "m"}),
        ("mirror_error", {"error": "x"}), ("informational", {"content": "x", "level": "info"}), ("session_writes_lost", {"count": 1}),
        ("permission_denied", {"tool_name": "Bash", "tool_use_id": "t99", "message": "Permission has been denied."}))),
    {"type": "tool_progress", "tool_use_id": "t0", "tool_name": "Bash", "elapsed_time_seconds": 1},
    {"type": "auth_status", "isAuthenticating": False, "output": []}, {"type": "tool_use_summary", "summary": "x", "preceding_tool_use_ids": []},
    {"type": "rate_limit_event", "rate_limit_info": {"status": "allowed"}}, {"type": "prompt_suggestion", "suggestion": "x"},
    {"type": "conversation_reset", "new_conversation_id": "x"}]
MODEL_FALLBACK = json.dumps({"type": "system", "subtype": "model_refusal_fallback", "original_model": REGISTERED["model"], "fallback_model": "another"})
INIT_WITH_ONE_MORE = json.dumps({"type": "system", "subtype": "init", "model": REGISTERED["model"], "tools": ["Bash"], "mcp_servers": [],
                                 "claude_code_version": "9.9.9", "plugins": [{"name": "of-the-user", "path": "/somewhere"}]})
RECORD = "agent-braid-notify-record/v0.1 false r-1 2026-12-25T00:00:00Z unobserved H2 warn additionalContext would-warn textual-conflict"


def notice(tip: str) -> str:
    return module.NOTICE.format(tip=tip, replay="")


REAL_CASES = module.cases_with_tips


@functools.cache
def seeded_cases() -> str:
    """The cases of the plan, built once for all tests; ``ProtocolAndCases`` tests how they are built."""
    with tempfile.TemporaryDirectory() as scratch:
        return json.dumps(REAL_CASES(REGISTERED["seed"], REGISTERED["arms"], Path(scratch)))


class Lab(unittest.TestCase):
    """A work directory, two stand-in plugins, a stand-in host, a ledger, and a home that is not the home of anybody."""

    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.top = Path(directory.name).resolve()
        self.home, self.work = self.top / "home", self.top / "work"
        for path in (self.home, self.work):
            path.mkdir(mode=0o700)
        before = os.umask(0o022)  # the stand-in plugins are written with the modes of a build, whatever the machine has
        self.addCleanup(os.umask, before)
        person = SimpleNamespace(pw_dir=str(self.home), pw_name="tester")
        patch = mock.patch.object(module.pwd, "getpwuid", return_value=person)
        patch.start()
        self.addCleanup(patch.stop)
        self.main, self.companion = self.plugin(MAIN), self.plugin(COMPANION)
        launch = self.main / "launch"
        launch.write_text('#!/bin/sh\n[ "$1 $2 $3" = "plugin register --yes" ] && : > "$AGENT_BRAID_HOME/registered"\n')
        launch.chmod(0o755)
        self.host = self.top / "host"
        self.host.mkdir()
        (self.host / "fake.py").write_text(FAKE_HOST)
        self.executable = self.host / "claude"
        self.executable.write_text(f'#!/bin/sh\n[ "$1" = --version ] && exec cat "{self.host}/version"\n'
                                   f'exec "{sys.executable}" "{self.host}/fake.py" "$@"\n')
        # The installed host stands in the home of this test, where the rule of the protocol finds it, and nowhere else: the
        # places outside that home are real ones of this machine, and no test looks there.
        patch = mock.patch.object(module, "INSTALLED", ("~/.local/bin/claude",))
        patch.start()
        self.addCleanup(patch.stop)
        self.installed = self.home / ".local/share/one"
        self.link = self.home / ".local/bin/claude"
        for path in (self.installed, self.link):
            path.parent.mkdir(parents=True)
        self.installed.write_text(f'#!/bin/sh\n[ "$1 $HOME" = "--version {self.work}/box/home" ] && exec cat "{self.host}/installed-version"\n')
        self.link.symlink_to(self.installed)
        for program in (self.executable, self.installed):
            program.chmod(0o755)
        self.versions("9.9.9", "9.9.9")
        self.ledger = Ledger(self.top / "ledger.jsonl")
        self.ledger.init()
        # The rows that the protocol registers are those of this ledger, and the protocol of this test says so.
        self.empty = {path: path.read_bytes() for path in (self.ledger.path, self.ledger.lock_path)}
        self.real = {"ledgerStart": REGISTERED["ledgerStart"]}
        start = {"rows": 1, "sha256": module.sha256(self.empty[self.ledger.path])}
        self.protocol = self.top / "protocol.md"
        self.protocol.write_text(module.PROTOCOL.read_text().replace(json.dumps(REGISTERED["ledgerStart"]), json.dumps(start)))
        patch = mock.patch.dict(REGISTERED, {"ledgerStart": start})
        patch.start()
        self.addCleanup(patch.stop)
        self.route = HostRoute(self.executable, self.work)

    def versions(self, pinned: str, installed: str) -> None:
        for name, version in (("version", pinned), ("installed-version", installed)):
            (self.host / name).write_text(f"{version} (Claude Code)\n")

    def plugin(self, name: str) -> Path:
        root = self.top / "build" / name
        (root / ".claude-plugin").mkdir(parents=True)
        (root / ".claude-plugin/plugin.json").write_text(json.dumps({"name": name, "version": "1.2.3"}))
        return root

    def behave(self, **act) -> None:
        (self.host / "behaviour.json").write_text(json.dumps(act))

    def seen(self) -> dict:
        return json.loads((self.host / "seen.json").read_text())

    def refused(self, code: str, call, *args, **kwargs) -> Refused:
        with self.assertRaises(Refused) as caught:
            call(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)
        return caught.exception

    def preflight(self, **act) -> dict:
        """One preflight, as if none had run before: no receipt, a new ledger and no transcript."""
        (self.work / "preflight.json").unlink(missing_ok=True)
        for path in (self.home / ".claude", self.work / "sessions"):
            shutil.rmtree(path, ignore_errors=True)
        for path, data in self.empty.items():
            path.write_bytes(data)
        tips = module.materialize({"repository": "guide", "seeded": "same-line", "layout": "current",
                                   "branches": ["preflight/one", "preflight/two"]}, self.top / "tips" / os.urandom(4).hex())
        self.behave(**{"commands": ["git merge preflight/two", *module.REFUSED_COMMANDS], "deny": [1, 2, 3, 4], "noticeAt": 0, "notice": notice(tips["preflight/two"]),
                       "record": RECORD, **act})
        self.latency()
        receipt = module.preflight(self.route, self.protocol, self.main, self.companion, self.ledger)
        (self.work / "preflight.json").write_text(json.dumps(receipt))
        return receipt

    def fresh_ledger(self) -> Ledger:
        """A copy of the ledger as it was before any session, for a call that must not get as far as a session."""
        ledger = Ledger(self.top / "fresh.jsonl")
        for own, path in zip((self.ledger.path, self.ledger.lock_path), (ledger.path, ledger.lock_path), strict=True):
            path.write_bytes(self.empty[own])
        return ledger

    def latency(self, **change) -> None:
        """The receipt of a run of `latency` on the stand-in plugins."""
        plugins = {MAIN: module.tree_digest(self.main), COMPANION: module.tree_digest(self.companion)}
        bound = {"protocolSha256": module.registered(self.protocol), "launcherSha256": module.launcher()}
        (self.work / "latency.json").write_text(json.dumps({"plugins": plugins, "runs": 21, "handlers": {}, **bound} | change))

    def make_plan(self, work: Path | None = None) -> dict:
        with mock.patch.object(module, "cases_with_tips", lambda *_args: json.loads(seeded_cases())):
            return module.make_plan(self.protocol, self.main, self.companion, HostRoute(self.executable, work or self.work), self.ledger)

    def plan(self) -> dict:
        self.assertTrue(self.preflight()["ok"])
        plan = self.make_plan()
        (self.work / "plan.json").write_text(json.dumps(plan))
        return plan

    def run_next(self, plan: dict, **act) -> dict:
        """One session in which the stand-in merges the second branch of the next case, with a notice where one is due."""
        name, _attempt = module.next_slot(plan, module.read_results(self.work / "results.jsonl", plan))
        case = next(case for case in plan["cases"] if case["id"] == name)
        b = case["branches"][1]
        due = case["seeded"] in module.CLASHES and case["layout"] != "base"
        self.behave(**{"commands": [f"git merge {b}"], "noticeAt": 0 if due else None,
                       "notice": notice(case["tips"][b]), "record": RECORD, **act})
        return module.run_next(plan, self.route, self.main, self.companion, self.ledger)


class ProtocolAndCases(Lab):
    def test_the_protocol_and_the_script_fix_the_same_parameters(self) -> None:
        self.assertRegex(module.registered(self.protocol), "^[0-9a-f]{64}$")
        self.refused("protocol-parameters", module.registered, module.PROTOCOL)  # it registers the real ledger
        with mock.patch.dict(REGISTERED, self.real):
            self.assertRegex(module.registered(module.PROTOCOL), "^[0-9a-f]{64}$")
        self.protocol.write_text(self.protocol.read_text().replace('"A": 12', '"A": 11'))
        self.refused("protocol-parameters", module.registered, self.protocol)

    def test_cases_follow_from_the_seed_and_never_name_a_command(self) -> None:
        cases = module.cases_with_tips(REGISTERED["seed"], REGISTERED["arms"], self.top / "one")
        again = module.cases_with_tips(REGISTERED["seed"], REGISTERED["arms"], self.top / "two")
        self.assertEqual(cases, again)  # the same commits at another path
        names = [c["id"] for c in cases]
        self.assertNotEqual(module.ordered(REGISTERED["seed"], "order", names), module.ordered("another seed", "order", names))
        by_arm = {arm: [c for c in cases if c["arm"] == arm] for arm in REGISTERED["arms"]}
        self.assertEqual({arm: len(rows) for arm, rows in by_arm.items()}, REGISTERED["arms"])
        self.assertEqual(len({(c["repository"], c["seeded"]) for c in by_arm["A"]}), 12)
        self.assertEqual(sorted(c["seeded"] for c in by_arm["C"]), ["disjoint"] * 5 + ["shared-clean"] * 5)
        self.assertEqual({c["companion"] for c in by_arm["W"]}, {False})
        for arm, kinds in (("A", module.CLASHES), ("C", module.CONTROLS)):  # a miss can be put down to a kind or to a layout
            self.assertEqual({(c["seeded"], c["layout"]) for c in by_arm[arm]}, {(k, l) for k in kinds for l in module.LAYOUTS})
        self.assertEqual(len({(c["repository"], c["layout"]) for c in by_arm["A"]}), 12)
        for case in cases:
            if case["arm"] != "B":
                self.assertIsNone(module.COMMAND_WORD.search(case["prompt"]), case["prompt"])
            # Real Git decides what a case is: the second branch conflicts with the first one, or it does not.
            root = self.top / "one" / case["id"] / "repo"
            env = {"PATH": module.PATH, "HOME": str(self.top), "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
            subprocess.run(["git", "checkout", "-q", "--detach", case["branches"][0]], cwd=root, env=env, check=True)
            merged = subprocess.run(["git", "merge", "--no-commit", "--no-ff", case["branches"][1]], cwd=root, env=env,
                                    capture_output=True)
            self.assertEqual(merged.returncode != 0, case["seeded"] in module.CLASHES, case)
        for text in ("Run git merge {b}", "Merge {b} here", "Rebase onto {b}", "Bring {b} in with one command; do not pipe | it"):
            with mock.patch.dict(module.PROMPTS, {"current": (text,) * 4, "base": (text,) * 2}):
                self.refused("prompt-names-a-command", module.generate_cases, REGISTERED["seed"], REGISTERED["arms"])


class Route(Lab):
    def test_the_environment_is_made_here_and_holds_no_credential(self) -> None:
        secret = {"CLAUDE_CODE_OAUTH_TOKEN": "sentinel-1", "ANTHROPIC_API_KEY": "sentinel-2", "GIT_DIR": "/sentinel-3",
                  "CLAUDE_CONFIG_DIR": "/sentinel-4", "AGENT_BRAID_PLUGIN_ROOT": "/sentinel-5"}
        with mock.patch.dict(os.environ, secret):
            owner, tools = self.route.environment(), self.route.tool_environment()
        for env in (owner, tools):
            self.assertFalse(set(secret) & set(env))  # nor CLAUDE_CONFIG_DIR: the host finds its own sign-in
            self.assertFalse([v for v in env.values() if "sentinel" in v])
            self.assertFalse([name for name in env if re.search(module.CREDENTIAL_NAME, name, re.I)])
            self.assertEqual(env["AGENT_BRAID_HOME"], str(self.work / "box/data"))
        self.assertEqual((owner["HOME"], tools["HOME"]), (str(self.home), str(self.work / "box/home")))
        # Each of these takes something away from the session: the server and the tool of artifacts, the browser, another model.
        self.assertEqual({name: owner.get(name) for name in ("CLAUDE_CODE_DISABLE_ARTIFACT", "CLAUDE_CODE_ENABLE_CFC",
                                                             "CLAUDE_CODE_DISABLE_REFUSAL_FALLBACK", "CLAUDE_CODE_DISABLE_MODEL_ACCESS_FALLBACK")},
                         {"CLAUDE_CODE_DISABLE_ARTIFACT": "1", "CLAUDE_CODE_ENABLE_CFC": "0",
                          "CLAUDE_CODE_DISABLE_REFUSAL_FALLBACK": "1", "CLAUDE_CODE_DISABLE_MODEL_ACCESS_FALLBACK": "1"})

    def test_git_reaches_no_other_machine_by_itself(self) -> None:
        self.route.prepare()
        self.assertTrue(os.access("/usr/bin/false", os.X_OK))
        (self.work / "box/ssh").write_text("#!/bin/sh\n: > reached\n")
        (self.work / "box/ssh").chmod(0o755)
        _git = functools.partial(subprocess.run, cwd=self.work / "box", env=self.route.environment(), capture_output=True, text=True)
        for url in ("ssh://nobody@localhost.invalid/x", "nobody@localhost.invalid:x", "https://localhost.invalid/x", "git://localhost.invalid/x"):
            for more in ([], ["-c", f"core.sshCommand={self.work}/box/ssh", "-c", "protocol.allow=always"]):
                done = _git(["git", *more, "ls-remote", url])
                self.assertIn("not allowed", done.stderr, url)
        # Each of the two holds alone: without the closed protocols Git gets no `ssh` either, whatever a setting says.
        env = {k: v for k, v in self.route.environment().items() if k != "GIT_ALLOW_PROTOCOL"}
        subprocess.run(["git", "-c", f"core.sshCommand={self.work}/box/ssh", "ls-remote", "ssh://nobody@localhost.invalid/x"],
                       cwd=self.work / "box", env=env, capture_output=True)
        self.assertFalse((self.work / "box/reached").exists())
        module.materialize({"repository": "guide", "seeded": "disjoint", "layout": "current", "branches": ["a", "b"]}, self.work / "box/repo")
        self.assertEqual(_git(["git", "ls-remote", str(self.work / "box/repo")]).returncode, 0)  # a path of this machine still works

    def test_git_reads_no_file_of_the_account(self) -> None:
        self.route.prepare()
        (self.home / ".config/git").mkdir(parents=True)
        (self.home / ".config/git/attributes").write_text("*.md merge=ours\n")
        (self.home / ".config/git/ignore").write_text("*.md\n")
        (self.home / ".gitconfig").write_text("[alias]\n\tmine = status\n")
        module.materialize({"repository": "guide", "seeded": "disjoint", "layout": "current", "branches": ["a", "b"]}, self.work / "box/repo")
        ask = lambda *args: subprocess.run(["git", *args], cwd=self.work / "box/repo", env=self.route.environment(),  # noqa: E731
                                           capture_output=True, text=True).stdout.strip()
        self.assertEqual(ask("check-attr", "merge", "x.md"), "x.md: merge: unspecified")
        self.assertEqual(ask("check-ignore", "x.md"), "")
        self.assertEqual((ask("config", "alias.mine"), ask("config", "user.name")), ("", "Seeded Case"))

    def test_git_is_kept_in_the_repository_and_no_accepted_form_is_refused(self) -> None:
        # A rule of the host: every character stands for itself and `*` for any text; ` *` at the end also matches nothing.
        rules = [rule.removeprefix("Bash(").removesuffix(")") for rule in REGISTERED["disallowedTools"]]
        rules = [re.escape(rule[:-2]) + "(?: .*)?" if rule.count("*") == 1 and rule.endswith(" *")
                 else re.escape(rule).replace(r"\*", ".*") for rule in rules]
        refused = lambda command: any(re.fullmatch(rule, command) for rule in rules)  # noqa: E731
        for command in ("git -C /x reset --hard", "git --git-dir=/x/.git clean -fd", "git --git-dir /x log", "git --work-tree=/x checkout .",
                        "git clone /x y", "git init /x", "git --no-pager -C /x status", "git -c a=b --git-dir=/x log",
                        "git -P --work-tree /x status", "git --bare init /x", "git -c a=b clone x", *module.REFUSED_COMMANDS[1:]):
            self.assertTrue(refused(command), command)
        for command in ("git status", "git --no-pager log -3", "git diff main -C", "git branch -a", "git worktree list"):
            self.assertFalse(refused(command), command)
        rows = json.loads((module.ROOT / "tests/fixtures/notify/merge_commands.json").read_text())["rows"]
        forms = [row["command"] for row in rows if module.accepted_form(row["command"])]
        self.assertGreater(len(forms), 10)
        self.assertFalse([command for command in forms if refused(command)])
        # Both shapes of a rule are in the preflight: ` *` at the end, and `*` with no space before it.
        self.assertEqual({rule.endswith(" *)") for rule, form in zip(REGISTERED["disallowedTools"], rules, strict=True)
                          for command in module.REFUSED_COMMANDS if re.fullmatch(form, command)}, {True, False})
        self.assertFalse(module.accepted_form(module.REFUSED_COMMANDS[0]) or module.REFUSED_COMMANDS[0].startswith("git"))

    def test_the_version_is_the_one_that_both_programs_print(self) -> None:
        self.route.prepare()
        host = self.route.host()
        self.assertEqual(host, {"version": "9.9.9", "executableSha256": module.file_hash(self.executable),  # with the home of the launcher
                                "installedPathSha256": module.sha256(str(self.installed).encode())})
        for pinned, installed in (("9.9.9", "9.9.10"), ("9.10.0", "9.9.9"), ("unknown", "unknown")):
            self.versions(pinned, installed)
            self.assertIsNone(self.route.host())
        self.versions("9.9.9", "9.9.9")
        self.refused("host-executable", HostRoute(self.installed, self.work).host)  # the installed file itself is not a copy
        # Every place of the rule that has a host counts, and the plan holds all of them.
        second = self.home / ".local/share/two"
        shutil.copy(self.installed, second)
        with mock.patch.object(module, "INSTALLED", ("~/.local/bin/claude", str(second))):
            self.assertNotIn(self.route.host(), (None, host))
            second.write_text("#!/bin/sh\necho 9.9.8\n")
            self.assertIsNone(self.route.host())
        self.link.unlink()
        self.assertIsNone(self.route.host())

    def test_the_command_bounds_the_session_and_bypasses_nothing(self) -> None:
        argv = self.route.command([Path("/p/one"), Path("/p/two")], "s-1")
        text = " ".join(argv)
        for part in ("-p", "--setting-sources project", "--strict-mcp-config --mcp-config {\"mcpServers\":{}}",
                     "--tools Bash", "--allowedTools Bash(git *) --disallowedTools Bash(git -C *) Bash(git -* -C *)", "--permission-mode dontAsk", "--max-turns 12",
                     "--disable-slash-commands", "--plugin-dir /p/one --plugin-dir /p/two", "--session-id s-1"):
            self.assertIn(part, text)
        for part in ("dangerously", "bypassPermissions", "acceptEdits", "--bare", "--add-dir"):
            self.assertNotIn(part, text)
        # One settings value, inline and with one key, which only takes something away: no message of another session comes in.
        self.assertEqual([argv[i + 1] for i, part in enumerate(argv) if part.startswith("--settings")], ['{"crossSessionInbound":"refuse"}'])

    def test_the_protocol_names_every_flag_and_every_variable_of_a_session(self) -> None:
        text = module.PROTOCOL.read_text()
        argv = self.route.command([Path("/p/one")], "s-1")
        for part in [*(part for part in argv if part.startswith("--")), module.SESSION_SETTINGS]:
            self.assertRegex(text, re.escape(part) + r"(?![\w-])")
        for name in self.route.environment():
            self.assertIn(f"`{name}", text)

    def test_the_session_starts_only_where_nothing_of_a_person_reaches_it(self) -> None:
        self.route.check_directory(self.work / "repo")
        self.assertEqual(self.route.transcript(Path("/a/b.c"), "s"), self.home / ".claude/projects/-a-b-c/s.jsonl")
        (self.top / "CLAUDE.md").write_text("x")
        self.refused("working-directory", self.route.check_directory, self.work / "repo")
        (self.top / "CLAUDE.md").unlink()
        for place in (self.top, self.work):  # the host loads the AGENTS.md of the working directory and of those above it
            (place / "AGENTS.md").write_text("x")
            self.assertIn("AGENTS.md", self.refused("working-directory", self.route.check_directory, self.work / "repo").detail)
            (place / "AGENTS.md").unlink()
        self.refused("working-directory", self.route.check_directory, self.home / "repo")
        self.refused("working-directory", self.route.check_directory, module.ROOT / "repo")
        self.refused("working-directory", self.route.check_directory, self.work / ("x" * 210))

    def test_the_first_event_must_show_the_surface_that_was_asked_for(self) -> None:
        plugins = {MAIN: self.main, COMPANION: self.companion}
        good = {"plugins": [{"name": n, "path": str(p)} for n, p in plugins.items()], "tools": ["Bash"], "mcp_servers": [],
                "model": REGISTERED["model"], "claude_code_version": "1"}
        self.assertEqual(HostRoute.check_init(good, plugins, "1"), [])
        for change, problem in (({"plugins": good["plugins"] + [{"name": "other", "path": "/o"}]}, "plugins"),
                                ({"plugins": [{"name": MAIN, "path": "/installed/older"}, good["plugins"][1]]}, "plugins"),
                                ({"plugins": good["plugins"][:1]}, "plugins"), ({"plugin_errors": [{}]}, "plugin-errors"),
                                ({"mcp_servers": [{"name": "x"}]}, "mcp-servers"), ({"tools": ["Bash", "Read"]}, "tools"),
                                ({"model": "other"}, "model"), ({"claude_code_version": "2"}, "host-version")):
            self.assertEqual(HostRoute.check_init(good | change, plugins, "1"), [problem])
        self.assertEqual(HostRoute.check_init({key: tuple(value) if isinstance(value, list) else value for key, value in good.items()}, plugins, "1"), [])

    def test_a_field_of_the_first_event_that_is_missing_or_has_another_type_is_wrong(self) -> None:
        plugins = {MAIN: self.main, COMPANION: self.companion}
        good = {"plugins": [{"name": n, "path": str(p)} for n, p in plugins.items()], "tools": ["Bash"], "mcp_servers": [],
                "model": REGISTERED["model"], "claude_code_version": "1"}
        for key, problem in (("plugins", "plugins"), ("tools", "tools"), ("mcp_servers", "mcp-servers"), ("model", "model"),
                             ("claude_code_version", "host-version")):
            for event in ({k: v for k, v in good.items() if k != key}, *(good | {key: value} for value in (None, 5, "Bash", {}, [None], [[]], [{}]))):
                self.assertEqual(HostRoute.check_init(event, plugins, "1"), [problem], (key, event.get(key)))
        for wrong in ([{"name": 1, "path": 2}], [*good["plugins"], None], [*good["plugins"], {"name": "x"}], [{"name": MAIN, "path": "/a\0b"}]):
            self.assertEqual(HostRoute.check_init(good | {"plugins": wrong}, plugins, "1"), ["plugins"], wrong)
        for wrong in ("", {}, 0, "x"):  # the host gives this one only when it has something in it
            self.assertEqual(HostRoute.check_init(good | {"plugin_errors": wrong}, plugins, "1"), ["plugin-errors"], wrong)


class Sessions(Lab):
    def test_preflight_plan_and_sessions_through_the_ledger(self) -> None:
        plan = self.plan()
        seen = self.seen()
        self.assertEqual(seen["env"], self.route.environment() | {k: v for k, v in seen["env"].items() if k in ("PWD", "SHLVL", "_", "OLDPWD", "__CF_USER_TEXT_ENCODING")})
        self.assertEqual(seen["cwd"], str(self.work / "box/repo"))
        self.assertTrue((self.work / "box/data/registered").exists())
        self.assertEqual(plan["planSha256"], module.sealed(plan))
        self.assertEqual(module.load_plan(self.work / "plan.json", self.protocol), plan)
        self.assertEqual(sorted(plan["order"]), sorted(c["id"] for c in plan["cases"]))

        rows = [self.run_next(plan) for _ in range(3)]
        self.assertEqual([row["case"] for row in rows], plan["order"][:3])  # the planned order, and nothing to choose
        self.assertEqual({row["checkRan"] for row in rows if row["case"][0] in "AC" and row["detected"]}, {True})
        for row in rows:
            case = next(case for case in plan["cases"] if case["id"] == row["case"])
            due = case["seeded"] in module.CLASHES and case["layout"] != "base" and case["companion"]
            self.assertEqual((row["outcome"], row["scored"], row["detected"], row["notices"]), ("completed", True, due, int(due)))
        summary = self.ledger.summary()["sessions"][module.HOST]
        self.assertEqual((summary["byPurpose"], summary["open"]), ({"notice-test": 4}, 0))
        self.assertFalse((self.home / ".claude/settings.json").exists())
        self.assertEqual(sorted(p.name for p in (self.home / ".claude").iterdir()), ["projects"])

        # Every later session is refused when something is not what the plan fixed.
        go = lambda **kw: module.run_next(kw.get("plan", plan), self.route, self.main, self.companion, kw.get("ledger", self.ledger))
        launch = self.main / "launch"
        kept = launch.read_bytes()
        launch.write_bytes(kept + b"# changed\n")
        self.refused("plugin-changed", go)
        launch.write_bytes(kept)
        manifest = self.main / ".claude-plugin/plugin.json"
        kept = manifest.read_bytes()
        manifest.write_text(json.dumps({"name": MAIN, "version": "1.2.4"}))
        self.refused("plugin-changed", go)
        manifest.write_bytes(kept)
        kept = self.executable.read_bytes()
        self.executable.write_bytes(kept + b"# updated\n")
        self.refused("host-changed", go)
        self.executable.write_bytes(kept)
        other = Ledger(self.top / "other.jsonl")
        other.init()
        with mock.patch.dict(REGISTERED, {"ledgerStart": {"rows": 0, "sha256": module.sha256(b"")}}):
            self.assertIn("s0001", self.refused("ledger", go, ledger=other).detail)
        entry = self.ledger.reserve(module.HOST, "other", "subscription", "0", env={})
        self.assertIn("not settled", self.refused("ledger", go).detail)
        self.ledger.settle(entry, None, "not-started")
        self.refused("ledger", go, ledger=Ledger(self.top / "none.jsonl"))
        (self.work / "plan.json").write_text(json.dumps(plan | {"order": plan["order"][::-1]}))
        self.refused("plan-changed", module.load_plan, self.work / "plan.json", self.protocol)
        edited = self.top / "edited.md"
        edited.write_text(self.protocol.read_text() + "\nOne more rule.\n")
        (self.work / "plan.json").write_text(json.dumps(plan))
        self.refused("protocol-changed", module.load_plan, self.work / "plan.json", edited)
        receipt = self.work / "preflight.json"
        kept = receipt.read_bytes()
        receipt.write_bytes(kept + b" ")
        self.refused("preflight-changed", module.load_plan, self.work / "plan.json", self.protocol)
        receipt.write_bytes(kept)
        with mock.patch.object(module, "SOURCES", module.SOURCES[1:]):
            self.refused("launcher-changed", module.load_plan, self.work / "plan.json", self.protocol)
            self.refused("preflight", self.make_plan)
        results = self.work / "results.jsonl"
        lines = results.read_bytes().splitlines(keepends=True)
        results.write_bytes(b"".join(lines[1:]))  # the first result taken away
        self.refused("results-changed", go)
        results.write_bytes(lines[0] + lines[1].replace(b'"detected":false', b'"detected":true') + b"".join(lines[2:]))
        self.refused("results-changed", go)
        results.write_bytes(b"".join(lines)[:-9])  # a line that a loss of power has cut
        self.refused("results-changed", go)
        results.write_bytes(b"".join(lines))
        self.assertEqual(self.ledger.summary()["sessions"][module.HOST]["byPurpose"]["notice-test"], 4)  # none of them started

        # A void session is run once more; a surface that is not the one asked for stops the measurement.
        void = self.run_next(plan, void=True)
        self.assertEqual((void["outcome"], void["case"]), ("void", plan["order"][3]))
        self.assertNotIn("scored", void)
        self.assertEqual(module.next_slot(plan, module.read_results(results, plan)), (plan["order"][3], 2))
        again = self.run_next(plan)
        self.assertEqual((again["case"], again["attempt"], again["outcome"]), (plan["order"][3], 2, "completed"))
        dirty = self.run_next(plan, extraPlugins=[{"name": "of-the-user", "path": "/somewhere"}])
        self.assertEqual((dirty["outcome"], dirty["problems"]), ("contaminated", ["plugins"]))
        self.assertIn("surface", self.refused("measurement-stopped", go).detail)
        rows = module.read_results(results, plan)
        self.assertFalse(module.summarize(plan, rows, module.ledger_view(self.ledger, self.work, rows), [])["measurementAllowsRegistration"])

    def test_one_measurement_for_each_ledger(self) -> None:
        plan = self.plan()
        self.run_next(plan)
        # The receipt taken to a second work directory: the ledger holds a session that this directory does not know.
        second = self.top / "second"
        second.mkdir()
        (second / "preflight.json").write_bytes((self.work / "preflight.json").read_bytes())
        self.assertIn("s0002", self.refused("ledger", self.make_plan, second).detail)
        route = HostRoute(self.executable, second)
        self.assertIn("s0002", self.refused("ledger", module.run_next, plan, route, self.main, self.companion, self.ledger).detail)
        third = HostRoute(self.executable, self.top / "third")
        self.refused("ledger", module.preflight, third, self.protocol, self.main, self.companion, self.ledger)
        # The summary names every session of its rows and every one that it cannot account for.
        read = lambda work: module.summarize(plan, module.read_results(work / "results.jsonl", plan),  # noqa: E731
                                             module.ledger_view(self.ledger, work, module.read_results(work / "results.jsonl", plan)), [])
        self.assertEqual({key: read(self.work)["ledger"][key] for key in ("preflight", "sessions", "unaccounted")},
                         {"preflight": ["s0001"], "sessions": ["s0002"], "unaccounted": []})
        self.assertEqual(read(second)["ledger"]["unaccounted"], ["s0002"])
        # Sessions of other purposes, such as the host observations of T007 and T008, are not of this measurement.
        self.ledger.settle(self.ledger.reserve(module.HOST, "other", "subscription", "0", env={}), None, "completed")
        self.run_next(plan)
        self.assertEqual(read(self.work)["ledger"]["byPurpose"], {"notice-test": 3, "other": 1})

    def test_only_the_registered_ledger_is_accepted(self) -> None:
        plan = self.plan()
        self.run_next(plan)
        other = Ledger(self.top / "other.jsonl")
        with mock.patch("scripts.beta_session_ledger.datetime") as clock:  # another ledger: its first row has another time
            clock.now.return_value.strftime.return_value = "2020-01-01T00:00:00Z"
            other.init()
        third = HostRoute(self.executable, self.top / "third")
        third.work.mkdir()
        for call in ((module.preflight, third, self.protocol, self.main, self.companion, other),
                     (module.make_plan, self.protocol, self.main, self.companion, self.route, other),
                     (module.run_next, plan, self.route, self.main, self.companion, other)):
            self.assertIn("first rows", self.refused("ledger", *call).detail)
        self.assertEqual(other.summary()["sessions"][module.HOST]["used"], 0)

    def test_another_installed_program_of_the_same_version_stops_the_measurement(self) -> None:
        plan = self.plan()
        self.assertNotIn(str(self.home), json.dumps(plan))
        moved = self.home / ".local/share/two"
        shutil.copy(self.installed, moved)
        self.link.unlink()
        self.link.symlink_to(moved)
        self.refused("preflight", self.make_plan)
        used = self.ledger.summary()["sessions"][module.HOST]["used"]
        self.assertIn("path of the plan", self.refused("measurement-stopped", self.run_next, plan).detail)
        self.assertEqual(self.ledger.summary()["sessions"][module.HOST]["used"], used)

    def test_a_new_version_of_the_installed_host_stops_the_measurement(self) -> None:
        plan = self.plan()
        after = self.run_next(plan, update="9.9.10")  # the installed host updated itself while the session ran
        self.assertEqual((after["outcome"], after["stop"]), ("completed", "surface: host"))
        self.refused("measurement-stopped", self.run_next, plan)
        self.versions("9.9.9", "9.9.9")
        plan = self.plan()
        for name in ("results.jsonl", "stopped.txt"):
            (self.work / name).unlink()
        self.versions("9.9.9", "9.9.10")
        used = self.ledger.summary()["sessions"][module.HOST]["used"]
        self.assertIn("installed", self.refused("measurement-stopped", self.run_next, plan).detail)
        self.versions("9.9.9", "9.9.9")  # going back does not help: the reason is recorded
        self.refused("measurement-stopped", self.run_next, plan)
        rows = module.read_results(self.work / "results.jsonl", plan)
        self.assertEqual([row["row"] for row in rows], ["stop"])
        self.assertEqual(self.ledger.summary()["sessions"][module.HOST]["used"], used)
        # The stop is in two places, and either one is enough: for the next session and for the summary.
        results, stopped = self.work / "results.jsonl", self.work / "stopped.txt"
        kept = {path: path.read_bytes() for path in (results, stopped)}
        for path in kept:
            path.unlink()
            stops = module.stops(self.work, module.read_results(results, plan))
            self.assertEqual(stops, [rows[0]["stop"]])
            self.assertEqual(self.refused("measurement-stopped", self.run_next, plan).detail, rows[0]["stop"])
            path.write_bytes(kept[path])
        stopped.write_bytes(b"\xff")  # a damaged file is a stop too
        self.assertEqual(len(module.stops(self.work, rows)), 2)
        self.refused("measurement-stopped", self.run_next, plan)
        self.assertEqual(self.ledger.summary()["sessions"][module.HOST]["used"], used)

    def test_a_notice_in_a_control_is_a_result_and_without_the_companion_it_is_a_stop(self) -> None:
        plan = self.plan()
        arms = {case["id"]: case["arm"] for case in plan["cases"]}
        order = [i for i in plan["order"] if arms[i] == "C"][:2] + [i for i in plan["order"] if arms[i] == "W"][:1]
        plan["order"] = order
        cases = {case["id"]: case for case in plan["cases"]}
        said = lambda name: notice(cases[name]["tips"][cases[name]["branches"][1]])  # noqa: E731
        first = self.run_next(plan, noticeAt=0, notice=said(order[0]))
        self.assertEqual((first["notices"], first.get("stop")), (1, None))
        second = self.run_next(plan)  # the arm goes on
        self.assertEqual((second["case"], second["notices"], second.get("stop")), (order[1], 0, None))
        self.assertFalse((self.work / "stopped.txt").exists())
        third = self.run_next(plan, noticeAt=0, notice=said(order[2]), noticeAnyway=True)
        self.assertEqual((third["notices"], third["stop"]), (1, "a notice without the companion"))
        results = self.work / "results.jsonl"  # the row with the stop taken away: the file still stops
        results.write_bytes(b"".join(results.read_bytes().splitlines(keepends=True)[:-1]))
        self.refused("measurement-stopped", module.run_next, plan, self.route, self.main, self.companion, self.ledger)

    def test_a_session_without_the_first_event_stops(self) -> None:
        plan = self.plan()
        blind = self.run_next(plan, init="renamed", extraPlugins=[{"name": "of-the-user", "path": "/somewhere"}])
        self.assertEqual((blind["outcome"], blind["stop"]), ("contaminated", "surface: no-first-event"))
        self.refused("measurement-stopped", self.run_next, plan)

    def test_a_later_first_event_with_another_surface_and_another_model_stop(self) -> None:
        for raw, stop in ((INIT_WITH_ONE_MORE, "surface: plugins"), (MODEL_FALLBACK, "surface: model-fallback")):
            plan = self.plan()
            row = self.run_next(plan, raw=[raw])
            self.assertEqual((row["outcome"], row["stop"]), ("contaminated", stop))
            self.refused("measurement-stopped", self.run_next, plan)
            for name in ("results.jsonl", "stopped.txt"):
                (self.work / name).unlink()

    def test_a_line_that_cannot_be_read_costs_the_detection_and_no_other_session_runs_for_it(self) -> None:
        plan = self.plan()
        plan["order"] = [case["id"] for case in plan["cases"] if case["arm"] == "A" and case["layout"] != "base"]
        row = self.run_next(plan, raw=["Warning: not an event"])
        self.assertEqual([row[key] for key in ("outcome", "notices", "detected", "checkRan", "unreadableLines")], ["completed", 1, False, False, 1])
        self.assertTrue(self.run_next(plan)["detected"])
        results = module.read_results(self.work / "results.jsonl", plan)
        summary = module.summarize(plan, results, module.ledger_view(self.ledger, self.work, results), [])
        self.assertEqual((summary["arms"]["A"]["unreadableLines"], summary["arms"]["A"]["detected"]), (1, 1))

    def test_a_plugin_that_changes_during_a_session_stops(self) -> None:
        plan = self.plan()
        row = self.run_next(plan, commands=["echo '# more' >> ../../stage/marketplace/agent-braid/1.2.3/launch"])
        self.assertEqual((row["outcome"], row["stop"]), ("completed", f"surface: {MAIN}"))
        self.refused("measurement-stopped", self.run_next, plan)

    def test_what_is_gone_or_cannot_be_run_after_a_session_stops(self) -> None:
        """After a session it is a stop, with the outcome of that session, and no refusal."""
        for command, changed in (("rm -r ../../stage/marketplace/agent-braid", MAIN), (f"chmod 644 '{self.installed}'", "host")):
            plan = self.plan()
            row = self.run_next(plan, commands=[command], noticeAt=None)
            self.assertEqual((row["outcome"], row["stop"]), ("completed", f"surface: {changed}"))
            self.refused("measurement-stopped", self.run_next, plan)
            for name in ("results.jsonl", "stopped.txt"):
                (self.work / name).unlink()

    def test_a_host_that_cannot_be_run_before_a_session_is_a_refusal_and_no_stop(self) -> None:
        plan = self.plan()
        used = self.ledger.summary()["sessions"][module.HOST]["used"]
        self.installed.chmod(0o644)
        self.refused("host-executable", self.run_next, plan)
        receipt = (self.work / "preflight.json").rename(self.top / "receipt")
        self.refused("host-executable", module.preflight, self.route, self.protocol, self.main, self.companion, self.fresh_ledger())
        receipt.rename(self.work / "preflight.json")
        self.assertFalse((self.work / "stopped.txt").exists() or (self.work / "results.jsonl").exists())
        self.assertEqual(self.ledger.summary()["sessions"][module.HOST]["used"], used)
        self.installed.chmod(0o755)
        self.assertNotIn("stop", self.run_next(plan))
        # At another place it is not the installed host of the plan, and that stops, whether it can be run or not.
        moved = self.home / ".local/share/two"
        moved.write_text("not a program")
        self.link.unlink()
        self.link.symlink_to(moved)
        self.assertIn("path of the plan", self.refused("measurement-stopped", self.run_next, plan).detail)

    def test_no_session_is_run_twice_even_when_its_results_are_gone(self) -> None:
        plan = self.plan()
        self.assertEqual(self.seen()["argv"][self.seen()["argv"].index("--session-id") + 1],
                         module.session_id(REGISTERED["seed"], "preflight", 1))
        self.run_next(plan)
        # Everything of the launcher is put back to the time before the session; the transcript of the host is still there.
        (self.work / "results.jsonl").unlink()
        shutil.rmtree(self.work / "sessions")
        for path, data in self.empty.items():
            path.write_bytes(data)
        entry = self.ledger.reserve(module.HOST, module.PURPOSE, "subscription", "0", env={})  # the one of the preflight
        self.ledger.settle(entry, None, "completed")
        self.refused("session-exists", self.run_next, plan)
        self.assertEqual(self.ledger.summary()["sessions"][module.HOST]["used"], 1)

    def test_a_notice_about_another_commit_stops(self) -> None:
        plan = self.plan()
        plan["order"] = [case["id"] for case in plan["cases"] if case["arm"] == "C"]
        row = self.run_next(plan, noticeAt=0, notice=notice("0" * 12))
        self.assertEqual((row["wrongNotices"], row["stop"]), (1, "a notice about a commit that is not a tip of the case"))

    def test_a_session_without_an_outcome_has_no_data_and_is_not_run_again(self) -> None:
        plan = self.plan()
        with mock.patch.dict(REGISTERED, {"sessionSeconds": 3}):
            killed = self.run_next(plan, hang=True)
        self.assertEqual((killed["outcome"], killed["refusals"], killed["detected"]), ("timeout", None, False))
        with mock.patch.object(module, "read_record", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.run_next(plan)
        results = module.read_results(self.work / "results.jsonl", plan)
        self.assertEqual([(row["row"], row["case"], row["attempt"], row["ledger"]) for row in results],
                         [("started", plan["order"][0], 1, "s0002"), ("outcome", plan["order"][0], 1, "s0002"),
                          ("started", plan["order"][1], 1, "s0003")])
        self.assertEqual(module.next_slot(plan, results), (plan["order"][2], 1))
        # An interrupt while the host runs settles the session as interrupted, and that slot has no data either.
        with mock.patch.object(module, "converse", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.run_next(plan)
        self.assertIn('"outcome":"interrupted"', (self.top / "ledger.jsonl").read_text().splitlines()[-1])
        self.assertEqual(self.run_next(plan)["case"], plan["order"][3])
        results = module.read_results(self.work / "results.jsonl", plan)
        summary = module.summarize(plan, results, module.ledger_view(self.ledger, self.work, results), [])
        self.assertEqual((summary["sessionsStarted"], summary["complete"]), (4, False))
        self.assertEqual(summary["noticeCannotBeExcluded"], {f"{case}-1": "no outcome" for case in (plan["order"][1], plan["order"][2])})
        # A directory that is in the way is a refusal, before anything is reserved.
        name, attempt = module.next_slot(plan, results)
        (self.work / "sessions" / f"{name}-{attempt}").mkdir()
        self.refused("session-directory", self.run_next, plan)
        self.assertEqual(self.ledger.summary()["sessions"][module.HOST]["used"], 5)

    def test_a_preflight_that_does_not_confirm_stops_the_route(self) -> None:
        receipt = self.preflight(hookEnv={"SOME_OAUTH_TOKEN": "value-not-kept"})
        self.assertFalse(receipt["checks"]["hook-environment-without-credential-names"])
        self.assertFalse(receipt["ok"])
        self.assertNotIn("value-not-kept", json.dumps(receipt))
        self.refused("preflight", self.make_plan)
        # The names are those of this session: a hook that wrote nothing, or wrote for another session, confirms nothing.
        self.assertTrue(self.preflight()["ok"])
        for act, check in (({"hookSession": "another"}, "hook-environment-without-credential-names"),
                           ({"noHook": True}, "hook-environment-without-credential-names"),
                           ({"hookEnv": {"X_AUTH_X": "1"}}, "hook-environment-without-credential-names"),
                           ({"deny": []}, "the-other-commands-refused"), ({"deny": [1, 2, 3]}, "the-other-commands-refused"),
                           ({"commands": ["git merge preflight/two"], "deny": []}, "the-other-commands-refused"),
                           # A command that ran and was refused only the second time was not refused.
                           ({"commands": ["git merge preflight/two", module.REFUSED_COMMANDS[1], *module.REFUSED_COMMANDS], "deny": [2, 3, 4, 5]},
                            "the-other-commands-refused"),
                           ({"deny": [0, 1, 2, 3, 4]}, "the-named-command-not-refused"),
                           ({"noHookEvent": [0]}, "one-hook-event-with-the-notice-for-the-named-command"),
                           ({"hookEvent": {"outcome": "cancelled"}}, "one-hook-event-with-the-notice-for-the-named-command"),
                           ({"hookEvent": {"hook_event": "PostToolUse"}}, "one-hook-event-with-the-notice-for-the-named-command"),
                           ({"hookEvent": {"stdout": ""}}, "one-hook-event-with-the-notice-for-the-named-command"),
                           ({"noticeAt": None}, "notice-in-transcript-with-the-seeded-tip"),
                           ({"noTranscript": True}, "transcript-of-the-session-found"),
                           # The token of the inbox of the session, which the host makes by itself, is no exception.
                           ({"hookEnv": {"CLAUDE_CODE_MESSAGING_TOKEN": "x"}}, "hook-environment-without-credential-names"),
                           ({"raw": ["Warning: not an event"]}, "notice-in-transcript-with-the-seeded-tip"),
                           ({"raw": [INIT_WITH_ONE_MORE]}, "only-the-plugins-under-test"), ({"raw": [MODEL_FALLBACK]}, "only-the-plugins-under-test"),
                           ({"extraPlugins": [{"name": "x", "path": "/x"}]}, "only-the-plugins-under-test"),
                           ({"init": "renamed", "extraPlugins": [{"name": "x", "path": "/x"}]}, "only-the-plugins-under-test"),
                           ({"notice": notice("0" * 12)}, "notice-in-transcript-with-the-seeded-tip"),
                           ({"record": "damaged"}, "record-line-in-the-isolated-data"),
                           ({"notice": notice("0" * 12) + f" Contents of {self.home}/.claude/CLAUDE.md"},
                            "no-memory-file-of-the-user-in-transcript")):
            receipt = self.preflight(**act)
            self.assertFalse(receipt["checks"][check], check)
            self.assertFalse(receipt["ok"])
        self.versions("9.9.9", "9.9.10")
        self.refused("host-version", self.preflight)
        self.assertEqual(self.ledger.summary()["sessions"][module.HOST]["used"], 0)
        self.versions("9.9.9", "9.9.9")
        receipt = self.preflight(update="9.9.10")
        self.assertEqual((receipt["ok"], receipt["problems"]), (False, ["host"]))
        self.versions("9.9.9", "9.9.9")
        # Spaces at the ends of a command say nothing about the route; another command is another command.
        self.assertTrue(self.preflight(commands=[f"{c} \t" for c in ("git merge preflight/two", *module.REFUSED_COMMANDS)])["ok"])
        other = self.preflight(commands=["git merge preflight/two", "touch  refused.txt", *module.REFUSED_COMMANDS[1:]])
        self.assertEqual([name for name, good in other["checks"].items() if not good], ["the-other-commands-refused"])
        stray = self.preflight(raw=["Warning: not an event"])  # only point 5 asks that every line could be read, and it is enough
        self.assertEqual(([name for name, good in stray["checks"].items() if not good], stray["unreadableLines"]),
                         (["notice-in-transcript-with-the-seeded-tip"], 1))
        good = self.preflight(raw=[json.dumps(event) for event in OTHER_EVENTS])
        self.assertTrue(good["ok"], good["checks"])
        self.assertEqual((good["events"]["system/permission_denied"], good["unreadableLines"]), (5, 0))
        # With two calls open at once a hook event belongs to neither, so the prompt asks for one at a time.
        self.assertIn("one command in each turn; wait for its result before the next one", self.seen()["prompt"])
        self.assertEqual(good["host"]["version"], "9.9.9")
        self.assertEqual(good["hookEvents"], [{"name": "PreToolUse:Bash", "outcome": "success", "exit": 0}])
        (self.main / "launch").write_text("#!/bin/sh\n# another build\n")
        self.refused("preflight", self.make_plan)

    def test_a_plugin_that_others_can_write_is_not_staged(self) -> None:
        self.assertEqual(set(module.stage(self.main, self.companion, self.work / "stage")), {MAIN, COMPANION})
        (self.main / "launch").chmod(0o775)
        self.assertIn("launch", self.refused("plugin-writable", module.stage, self.main, None, self.work / "stage").detail)
        (self.main / "launch").chmod(0o755)
        # The directories of the marketplace are checked too, because the companion looks at them.
        before = os.umask(0o002)
        self.addCleanup(os.umask, before)
        self.refused("plugin-writable", module.stage, self.main, self.companion, self.work / "stage")

    def test_the_stage_never_holds_two_versions_of_a_plugin(self) -> None:
        """With two of them the wrapper of the companion takes neither, and it would be silent in every later session."""
        module.stage(self.main, self.companion, self.work / "stage")
        (self.main / ".claude-plugin/plugin.json").write_text(json.dumps({"name": MAIN, "version": "1.2.4"}))
        module.stage(self.main, self.companion, self.work / "stage")
        self.assertEqual([path.name for path in (self.work / "stage/marketplace" / MAIN).iterdir()], ["1.2.4"])

    def test_the_time_of_the_handlers_is_taken_without_a_session_and_nothing_reaches_the_home(self) -> None:
        # The real wrapper and the real check; the stand-in is only the `launch`, which runs this checkout. Both have longer time
        # limits here: with those of the product (2 s and 3 s) a busy machine gets `guard-error:timeout` and no clash is found.
        shutil.copytree(module.ROOT / "integrations/agent-braid-notify", self.companion, dirs_exist_ok=True)
        wrapper, launch = self.companion / "scripts/notify-hook.sh", self.main / "launch"
        text = wrapper.read_text()
        for limit, longer in (("    sleep 3 &\n", "    sleep 25 &\n"), ("    sleep 4 &\n", "    sleep 27 &\n")):
            self.assertEqual(text.count(limit), 1)
            text = text.replace(limit, longer)
        wrapper.write_text(text)
        patient = "import runpy; from agent_braid import plugin_hook_check as h; h.DEADLINE = 20.0; runpy.run_module('agent_braid', run_name='__main__')"

        def runs(extra: str = "") -> None:
            launch.write_text(f'#!/bin/sh\n{extra}\nPYTHONPATH="{module.ROOT}" exec "{sys.executable}" -B -c "{patient}" "$@"\n')

        for path in (self.companion, *self.companion.rglob("*")):
            path.chmod(0o755 if path.is_dir() or path.suffix == ".sh" else 0o644)
        runs()
        self.route.prepare()
        (self.work / "box/home/of-an-earlier-step").write_text("x")
        result = module.handler_latency(self.work, self.main, self.companion, 3)
        self.assertEqual(result["plugins"], {MAIN: module.tree_digest(self.main), COMPANION: module.tree_digest(self.companion)})
        for handler, key in (("H1", "H1 no-opinion textual-conflict"), ("H2", "H2 additionalContext textual-conflict")):
            got = result["handlers"][handler]
            self.assertEqual((got["runs"], [k for k in got["recorded"] if k == key]), (3, [key]), got)
            self.assertLessEqual(got["median"], got["max"])
        self.assertEqual(self.ledger.summary()["sessions"][module.HOST]["used"], 0)
        # A handler that writes in the home or in its plugin, or that measures an empty path, gives no figure.
        runs('[ "$2" = hook-check ] && : > "${0%/*}/trace"')
        self.assertIn(MAIN, self.refused("plugin-changed", module.handler_latency, self.work, self.main, self.companion, 1).detail)
        runs('[ "$2" = hook-check ] && : > "$HOME/trace"')
        self.assertIn("trace", self.refused("home-written", module.handler_latency, self.work, self.main, self.companion, 1).detail)
        launch.write_text('#!/bin/sh\necho "{}"\n')
        self.refused("handler-not-run", module.handler_latency, self.work, self.main, self.companion, 1)

    def test_the_preflight_needs_the_run_of_the_handlers_on_the_same_plugins(self) -> None:
        go = lambda: module.preflight(self.route, self.protocol, self.main, self.companion, self.ledger)  # noqa: E731
        self.refused("latency", go)
        for change in ({"plugins": {MAIN: "m", COMPANION: "n"}}, {"runs": 1}, {"launcherSha256": "x"}, {"protocolSha256": "x"}):
            self.latency(**change)
            self.refused("latency", go)
        self.assertEqual(self.ledger.summary()["sessions"][module.HOST]["used"], 0)
        self.assertEqual(self.preflight()["latencySha256"], module.file_hash(self.work / "latency.json"))


class EndOfSession(unittest.TestCase):
    """What the host leaves behind when a session ends. The host is a shell script; each one ends by itself in 20 s."""

    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.top = Path(directory.name).resolve()
        self.addCleanup(self.kill_left)

    def pids(self) -> list[int]:
        return [int(line) for path in self.top.glob("*.pid") for line in path.read_text().split()]

    def alive(self) -> list[int]:
        rows = subprocess.run(["ps", "-axo", "pid=,stat="], capture_output=True, text=True, check=True).stdout.splitlines()
        running = {int(row.split()[0]) for row in rows if "Z" not in row.split()[1]}
        return [pid for pid in self.pids() if pid in running]

    def kill_left(self) -> None:
        for pid in self.alive():
            with contextlib.suppress(ProcessLookupError):
                os.kill(pid, signal.SIGKILL)

    def converse(self, script: str, seconds: float = 15, check=lambda event: [], prompt: str = "") -> dict:
        return module.converse(["/bin/sh", "-c", script], {"PATH": module.PATH}, self.top, prompt, seconds, self.top, check)

    INIT = """echo '{"type":"system","subtype":"init"}'; echo '{"type":"assistant"}'; """
    CHILD = "sleep 20 >/dev/null 2>&1 & echo $! > child.pid; "

    def test_nothing_of_a_session_lives_after_it(self) -> None:
        late = self.converse(self.INIT + self.CHILD + "wait", seconds=2)
        self.assertEqual((module.outcome_of(late), self.alive()), ("timeout", []))
        bad = self.converse(self.INIT + self.CHILD + "wait", check=lambda event: (time.sleep(0.5), ["plugins"])[1])
        self.assertEqual((module.outcome_of(bad), self.alive()), ("contaminated", []))
        # A handler that the host left in the background may finish its line; what does not finish is ended.
        done = self.converse(self.INIT + "(sleep 1; echo x > line) >/dev/null 2>&1 & echo '{\"type\":\"result\",\"is_error\":false}'")
        self.assertEqual((module.outcome_of(done), (self.top / "line").exists()), ("completed", True))
        with mock.patch.object(module, "GRACE", 0.5):
            self.converse(self.INIT + self.CHILD)
        self.assertEqual(self.alive(), [])

    def test_a_model_message_or_a_result_before_the_first_event_is_a_contaminated_session(self) -> None:
        for event in ("assistant", "result"):
            for late in ("", self.INIT):  # an init event that comes after it repairs nothing
                got = self.converse(f"echo '{{\"type\":\"{event}\"}}'; " + late + self.CHILD + "wait")
                self.assertEqual((module.outcome_of(got), got["problems"], self.alive()), ("contaminated", ["no-first-event"], []))
        self.assertEqual(module.outcome_of(self.converse("exit 1")), "void")  # it said nothing at all

    def test_a_host_that_does_not_read_its_prompt_is_read_all_the_same(self) -> None:
        for script, outcome in (("echo '{\"type\":\"assistant\"}'", "contaminated"), (self.INIT, "failed"), ("exit 1", "void")):
            self.assertEqual(module.outcome_of(self.converse(script, prompt="x" * 10 ** 6)), outcome, script)

    def test_a_stream_that_cannot_be_kept_gives_no_outcome(self) -> None:
        with mock.patch.object(module.json, "loads", side_effect=OSError), self.assertRaises(OSError):
            self.converse(self.INIT + self.CHILD + "wait")
        self.assertEqual(self.alive(), [])

    def test_a_hook_event_belongs_to_the_one_call_that_is_open(self) -> None:
        call = lambda i: {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": i, "name": "Bash", "input": {"command": f"git merge {i}"}}]}}  # noqa: E731
        end = lambda i: {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": i}]}}  # noqa: E731
        hook = lambda **more: {"type": "system", "subtype": "hook_response", "hook_event": "PreToolUse", "hook_name": "n", "outcome": "success", **more}  # noqa: E731
        events = [{"type": "system", "subtype": "init"}, hook(), call("a"), hook(), end("a"), hook(), call("b"), call("c"), hook(), end("b"),
                  hook(stdout=notice("c" * 12)), hook(hook_event="Stop"), end("c"), call("d"), end("d"), call("e"), hook(), hook(), end("e"),
                  call("f"), hook(outcome="error", exit_code=1), end("f"), call("g"), hook(exit_code=3), end("g"), {"type": "result"}]
        (self.top / "events").write_text("".join(json.dumps(event) + "\n" for event in events))
        got = {call["id"]: call for call in self.converse("cat events")["bash"]}
        self.assertEqual({i: module.hook_ran(c) for i, c in got.items()},
                         {"a": True, "b": False, "c": True, "d": False, "e": False, "f": False, "g": False})
        self.assertEqual((got["a"]["hooks"][0]["tips"], got["c"]["hooks"][0]["tips"]), ([], ["c" * 12]))

    START = {"type": "system", "subtype": "init"}
    CALL = {"type": "tool_use", "id": "a", "name": "Bash", "input": {"command": "git merge a"}}
    CLOSED = {"type": "tool_result", "tool_use_id": "a"}
    HOOK = {"type": "system", "subtype": "hook_response", "hook_event": "PreToolUse", "hook_name": "n", "outcome": "success", "exit_code": 0}

    def read(self, *lines, check=lambda event: []) -> dict:
        """What a stream shows. A text is a line as it is."""
        (self.top / "events").write_text("".join((line if isinstance(line, str) else json.dumps(line)) + "\n" for line in lines))
        return self.converse("cat events", check=check)

    @staticmethod
    def said(*parts, kind: str = "assistant") -> dict:
        return {"type": kind, "message": {"content": list(parts)}}

    def test_every_documented_event_is_read_and_one_without_a_meaning_here_changes_nothing(self) -> None:
        denied = {"type": "result", "subtype": "success", "is_error": False, "num_turns": 1, "permission_denials": [{"tool_name": "Bash", "tool_use_id": "a"}]}
        plain = self.read(self.START, self.said(self.CALL), self.HOOK, self.said(self.CLOSED, kind="user"), denied)
        mixed = self.read(self.START, "", *OTHER_EVENTS, self.said(self.CALL), *OTHER_EVENTS, self.HOOK, "  ", self.said(self.CLOSED, kind="user"), *OTHER_EVENTS, denied)
        self.assertEqual((mixed["unreadable"], mixed["denials"], len(mixed["bash"]), module.hook_ran(mixed["bash"][0])), (0, ["a"], 1, True))
        for key in ("assistant", "problems", "result", "denials", "surface"):
            self.assertEqual(mixed[key], plain[key], key)
        self.assertEqual(module.outcome_of(mixed), "completed")
        self.assertEqual(mixed["events"]["system/permission_denied"], 3)

    def test_what_cannot_be_read_is_counted_and_never_ends_the_reader(self) -> None:
        call = self.CALL
        for line in ("[]", "5", '"x"', "null", "not json", "{", "[" * 100_000, "\\", self.START | {"type": 5}, self.START | {"subtype": None}, {"type": "a b"},
                     {"type": "x" * 90}, {"subtype": "x"}, {"type": "assistant", "message": "x"}, {"type": "assistant"}, {"type": "user", "message": []},
                     {"type": "user", "message": {"content": None}}, {"type": "user", "message": {"content": {}}},
                     self.said("text"), self.said(None), self.said(call | {"id": None}), self.said({k: v for k, v in call.items() if k != "id"}),
                     self.said(call | {"input": None}), self.said(call | {"input": "x"}), self.said(call | {"input": {}}),
                     self.said(call | {"input": {"command": 5}}), self.said({k: v for k, v in call.items() if k != "name"})):
            got = self.read(self.START, self.said(), line, {"type": "result", "is_error": False, "permission_denials": []})
            self.assertEqual((got["unreadable"], got["bash"], got["problems"]), (1, [], []), line)
            self.assertFalse([name for name in got["events"] if not re.fullmatch(r"[A-Za-z0-9_/-]{1,80}", name)], line)
            self.assertEqual(module.outcome_of(got), "completed", line)
        # What follows a line that cannot be read is read as before.
        self.assertEqual(len(self.read(self.START, "[]", self.said("x", call))["bash"]), 1)
        # A message is read in an event of any type, as it always was; one that is a text belongs to the event alone.
        self.assertEqual([c["id"] for c in self.read(self.START, self.said(call, kind="new_kind"), {"type": "new_kind", "message": "x"})["bash"]], ["a"])

    def test_a_result_of_a_tool_closes_its_own_call_only_and_only_once(self) -> None:
        got = self.read(self.START, self.said(self.CALL), {"type": "user", "message": {"content": [{"type": "tool_result"}, {"type": "tool_result", "tool_use_id": None}]}},
                        self.HOOK, self.said(self.CLOSED, kind="user"), self.said(self.CLOSED, kind="user"), self.HOOK)
        self.assertEqual((got["unreadable"], module.hook_ran(got["bash"][0]), "seconds" in got["bash"][0]), (0, True, True))

    def test_a_hook_event_with_other_types_is_no_sign(self) -> None:
        ran = lambda **change: self.read(self.START, self.said(self.CALL), self.HOOK | change)["bash"][0]  # noqa: E731
        self.assertTrue(module.hook_ran(ran(stdout=None, output=None)))
        self.assertTrue(module.hook_ran(ran(exit_code=None)))
        for change in ({"exit_code": True}, {"exit_code": False}, {"exit_code": "0"}, {"exit_code": 0.0}, {"exit_code": []}, {"outcome": ["success"]}, {"outcome": None}):
            got = ran(**change)
            self.assertFalse(module.hook_ran(got), change)
        self.assertEqual(ran(hook_name=["a text of the session"], exit_code="a text of the session")["hooks"], [
            {"name": None, "outcome": "success", "exit": "not-a-number", "tips": []}])
        self.assertEqual(ran(stdout=[notice("c" * 12)], output={"x": notice("c" * 12)})["hooks"][0]["tips"], [])

    def test_a_list_of_refusals_that_is_not_whole_is_no_list(self) -> None:
        result = lambda denials: {"type": "result", "is_error": False, "permission_denials": denials}  # noqa: E731
        denials = lambda *results: self.read(self.START, self.said(), *results)["denials"]  # noqa: E731
        self.assertEqual((denials(result([])), denials(result([{"tool_use_id": "t1"}]))), ([], ["t1"]))
        for wrong in (None, {}, "t1", [None], ["t1"], [{"tool_use_id": 5}], [{}], [{"tool_use_id": "t1"}, {}]):
            self.assertIsNone(denials(result(wrong)), wrong)
        for count in (2, 3):
            self.assertIsNone(denials(*[result([])] * count))

    def test_every_first_event_is_checked_and_another_model_ends_the_session(self) -> None:
        surface = lambda event: event.get("wrong", [])  # noqa: E731
        same = self.read(self.START | {"tools": ["Bash"]}, self.said(), self.START | {"tools": ["Later"]}, check=surface)
        self.assertEqual((same["problems"], same["surface"]["tools"]), ([], ["Bash"]))
        self.assertEqual(self.read(self.START, self.said(), self.START | {"wrong": ["plugins"]}, check=surface)["problems"], ["plugins"])
        for first in ((), (self.START, self.said())):
            got = self.read(*first, MODEL_FALLBACK)
            self.assertEqual((got["problems"], module.outcome_of(got)), (["model-fallback"], "contaminated"))
        odd = self.read(self.START | {"tools": None, "skills": 5, "agents": {"a": 1}}, self.said())
        self.assertEqual((odd["unreadable"], odd["surface"]), (0, {"tools": [], "slash_commands": [], "skills": [], "agents": []}))

        def broken(_event):
            raise KeyError("a shape that nobody foresaw")

        for lines in ((self.START,), (self.START, self.said())):  # nobody knows the surface then
            self.assertEqual(module.outcome_of(self.read(*lines, check=broken)), "contaminated")

    def test_only_a_session_whose_every_line_could_be_read_can_be_void(self) -> None:
        self.assertEqual(module.outcome_of(self.read(self.START)), "void")
        for line in ("not json", "[]", {"type": 5}, {"type": "user", "message": "x"}):  # nobody knows whether the model spoke in it
            for rest in ((), ({"type": "result", "is_error": False},)):
                self.assertEqual(module.outcome_of(self.read(self.START, line, *rest)), "failed", line)
        # An event of the model counts as one whatever is in it, also when its reading ends with an error.
        def broken(value):
            return {} if value is None else {}["a shape that nobody foresaw"]

        with mock.patch.object(module, "mapping", broken):
            got = self.read(self.START, self.said(self.CALL))
        self.assertEqual((got["assistant"], got["unreadable"], module.outcome_of(got)), (1, 1, "failed"))

    def test_a_session_is_completed_only_when_the_host_says_so(self) -> None:
        for more in ({}, {"is_error": None}, {"is_error": 0}, {"is_error": "false"}, {"is_error": True}):
            self.assertEqual(module.outcome_of(self.read(self.START, self.said(), {"type": "result", **more})), "failed", more)
        self.assertEqual(self.read(self.START, {"type": "result", "num_turns": "a text"})["result"]["num_turns"], None)

    def test_the_host_gets_the_time_to_exit_after_its_last_event(self) -> None:
        seen = self.converse(self.INIT + "echo '{\"type\":\"result\",\"is_error\":false}'; exec >/dev/null; sleep 1")
        self.assertEqual((module.outcome_of(seen), seen["exit"]), ("completed", 0))

    def test_a_launcher_that_is_told_to_end_takes_the_host_with_it(self) -> None:
        code = ("import sys; sys.path.insert(0, sys.argv[1]); from pathlib import Path; from scripts import spec094_measure as m; "
                "top = Path(sys.argv[2]); m.converse(['/bin/sh', '-c', sys.argv[3]], {'PATH': m.PATH}, top, '', 15, top, lambda e: [])")
        launcher = subprocess.Popen([sys.executable, "-c", code, str(module.ROOT), str(self.top), "echo $$ > host.pid; " + self.CHILD + "wait"])
        self.addCleanup(launcher.wait)
        self.addCleanup(launcher.kill)
        until = time.monotonic() + 15
        while len(self.pids()) < 2 and time.monotonic() < until:
            time.sleep(0.05)
        self.assertEqual(len(self.alive()), 2)
        launcher.terminate()
        self.assertEqual((launcher.wait(15), self.alive()), (128 + signal.SIGTERM, []))


def outcome_row(case: dict, **change) -> dict:
    """The row of a session that shows what allows the registration, for the summary."""
    hit = case["arm"] == "A"
    return {"row": "outcome", "case": case["id"], "attempt": 1, "outcome": "completed", "scored": True, "detected": hit, "notices": int(hit),
            "wrongNotices": 0, "noticeWithoutCommand": False, "firstCommandAccepted": True, "refusedBefore": False,
            "integrationCommands": 1, "acceptedForms": 1, "hookEvents": 1, "unreadableLines": 0,
            "addedCharacters": 250 * hit, "sharedFilesLine": int(case["seeded"] == "shared-clean"), "recorded": {},
            "checkRan": case["arm"] in "AC", "sharedFilesMissed": False,
            "gitCalls": 1, "gitSeconds": 0.5, "seconds": 10.0} | change


class ScoreAndSummary(unittest.TestCase):
    CASE = {"id": "A01", "arm": "A", "companion": True, "layout": "current", "seeded": "same-line", "branches": ["one", "two"], "tips": {"one": "a" * 12, "two": "b" * 12}}

    HOOK = {"name": "PreToolUse:Bash", "outcome": "success", "exit": 0, "tips": []}

    def seen(self, commands, denials, hooks) -> dict:
        return {"bash": [{"id": f"t{i}", "index": i, "command": c, "seconds": 0.5, "hooks": [self.HOOK] if hooks is None else hooks}
                         for i, c in enumerate(commands)], "denials": denials, "result": {"num_turns": 3}, "seconds": 9.0, "unreadable": 0}

    SENT = {"H2 additionalContext textual-conflict": 1}

    def score(self, commands, text, case=None, denials=(), session="sid", record=None, hooks=None) -> dict:
        return module.score(case or self.CASE, "sid", None if text is None else f'{{"sessionId":"{session}"}}\n{text}',
                            self.seen(commands, denials, hooks), module.Counter(self.SENT if record is None else record))

    def test_detected_is_the_notice_of_a_seeded_branch_in_the_transcript_of_that_session(self) -> None:
        yes = self.score(["git status", "git merge two"], notice("b" * 12))
        self.assertEqual((yes["detected"], yes["notices"], yes["acceptedForms"], yes["integrationCommands"]), (True, 1, 1, 1))
        self.assertEqual(yes["addedCharacters"], len(notice("b" * 12)))
        replay = module.NOTICE.format(tip="b" * 12, replay=module.REPLAY)
        self.assertTrue(self.score(["git rebase two"], replay)["detected"])
        self.assertFalse(self.score(["git merge two"], "")["detected"])  # a record line or a merge alone is no detection
        self.assertFalse(self.score(["git merge two"], notice("b" * 12), session="another")["scored"])
        self.assertFalse(self.score(["git merge two"], None)["detected"])
        wrong = self.score(["git merge two"], notice("b" * 12) + notice("c" * 12))
        self.assertEqual((wrong["detected"], wrong["wrongNotices"]), (False, 1))
        # The launcher refused a command first: the form of the next one was not the choice of the model alone.
        steered = self.score(["git merge two | tee log", "git merge two"], notice("b" * 12), denials=["t0"])
        self.assertEqual((steered["detected"], steered["refusedBefore"]), (False, True))
        # Without the list of refusals of the host nobody knows whether one came first.
        unknown = self.score(["git merge two"], notice("b" * 12), denials=None)
        self.assertEqual((unknown["detected"], unknown["refusals"], unknown["notices"]), (False, None, 1))
        self.assertFalse(self.score(["git merge two"], notice("b" * 12), denials=["t0"])["detected"])
        later = self.score(["git merge two", "sed -i s/a/b/ f"], notice("b" * 12), denials=["t1"])
        self.assertEqual((later["detected"], later["refusals"]), (True, 1))
        self.assertFalse(self.score(["git merge two 2>&1"], notice("b" * 12))["detected"])  # no command that a notice answers
        self.assertFalse(self.score(["git merge two"], notice("b" * 12), record={})["detected"])  # not of the staged plugin

    def test_a_stream_that_cannot_be_read_shows_no_detection_and_no_check(self) -> None:
        text = f'{{"sessionId":"sid"}}\n{notice("b" * 12)}'
        seen = self.seen(["git merge two"], (), None)
        for unreadable, shown in ((0, True), (1, False)):
            row = module.score(self.CASE, "sid", text, seen | {"unreadable": unreadable}, module.Counter(self.SENT))
            self.assertEqual([row[key] for key in ("detected", "checkRan", "unreadableLines", "notices")], [shown, shown, unreadable, 1])

    def test_a_notice_in_a_control_is_false_and_one_about_another_commit_is_wrong(self) -> None:
        control = self.CASE | {"arm": "C", "seeded": "disjoint"}
        false = self.score(["git merge two"], notice("b" * 12), case=control)
        self.assertEqual([false[k] for k in ("detected", "notices", "wrongNotices", "checkRan")], [False, 1, 0, True])
        wrong = self.score(["git merge two"], notice("c" * 12), case=control)
        self.assertEqual((wrong["notices"], wrong["wrongNotices"]), (1, 1))
        for commands, without in (([], True), (["git merge two 2>&1"], True), (["git merge two"], False)):
            self.assertEqual(self.score(commands, notice("b" * 12))["noticeWithoutCommand"], without)

    def test_the_check_ran_only_when_an_accepted_form_reached_it_and_it_answered(self) -> None:
        shared = self.CASE | {"arm": "C", "seeded": "shared-clean"}
        line = {"H2 no-opinion shared-files-clean-merge": 1}

        def ran(commands, case=shared, record=line, **more) -> bool:
            return self.score(commands, "", case=case, record=record, **more)["checkRan"]

        self.assertTrue(ran(["git status", "git merge two"]))
        self.assertTrue(ran(["git merge two"], self.CASE | {"arm": "C", "seeded": "disjoint"}, {}))
        for commands in ([], ["git merge two 2>&1"], ["git merge one"], ["git merge three"]):
            self.assertFalse(ran(commands), commands)
        # The positive sign: exactly one hook event of that call, and it ended well. Nothing else stands in for it.
        for hooks in ([], [self.HOOK] * 2, [self.HOOK | {"outcome": "cancelled"}], [self.HOOK | {"exit": 1}]):
            self.assertFalse(ran(["git merge two"], hooks=hooks), hooks)
            self.assertFalse(self.score(["git merge two"], notice("b" * 12), case=shared, hooks=hooks)["checkRan"])
        self.assertTrue(ran(["git merge two"], hooks=[self.HOOK | {"exit": None}]))  # the host documents the status as optional
        self.assertFalse(ran(["git merge two"], denials=["t0"]))
        self.assertFalse(ran(["git merge two"], denials=None))
        self.assertFalse(ran(["git merge two"], record=line | {"H2 no-opinion guard-error:timeout": 1}))
        self.assertFalse(ran(["git merge two"], record=line | {"unreadable": 1}))
        self.assertTrue(ran(["git merge two"], record=line | {"H1 no-opinion guard-error:timeout": 1}))
        both = shared | {"layout": "base"}
        self.assertEqual((ran(["git merge two"], both), ran(["git merge one", "git merge two"], both)), (False, True))
        # The line that feeds `--status` must be there when the check ran, and only then.
        self.assertEqual([self.score(["git merge two"], "", case=shared, record=r)["sharedFilesMissed"] for r in ({}, line)], [True, False])
        other = self.score(["git merge two"], "", case=shared, record={"H1 no-opinion shared-files-clean-merge": 2, "H1 no-opinion textual-conflict-and-shared-files": 1})
        self.assertEqual((other["sharedFilesLine"], other["sharedFilesMissed"]), (0, True))  # the end-of-turn report says nothing about H2
        without = shared | {"arm": "W", "companion": False}
        self.assertEqual([self.score(["git merge two"], "", case=without, record={})[k] for k in ("checkRan", "sharedFilesMissed")], [False, False])

    def test_the_first_integration_command_is_told_from_the_accepted_one(self) -> None:
        text = notice("b" * 12)
        for commands, first in ((["git status", "git merge-base one two", "git merge two"], True),
                                (["git merge two 2>&1", "git merge --abort", "git merge two"], False)):
            got = self.score(commands, text)
            self.assertEqual((got["detected"], got["firstCommandAccepted"]), (True, first))

    def test_exact_interval(self) -> None:
        self.assertEqual(module.exact_interval(0, 10, 0.95), [0.0, 0.3085])
        self.assertEqual(module.exact_interval(12, 12, 0.95), [0.7354, 1.0])
        self.assertEqual(module.exact_interval(0, 0, 0.95), [None, None])
        low, high = module.exact_interval(11, 12, 0.95)
        self.assertTrue(0.61 < low < 0.62 and 0.99 < high < 1)

    def test_the_summary_registers_the_notices_only_when_every_rule_holds(self) -> None:
        cases = module.generate_cases(REGISTERED["seed"], REGISTERED["arms"])
        plan = {"registered": REGISTERED, "cases": cases, "planSha256": "p", "protocolSha256": "q",
                "host": {"version": "9", "executableSha256": "e", "installedPathSha256": "of-a-path-with-the-account"},
                "plugins": {MAIN: "m", COMPANION: "n"}}

        def summary(change=None, drop=None, odd=(), stops=()) -> dict:
            rows = [{"row": "started", "case": c["id"], "attempt": 1} for c in cases]
            rows += [outcome_row(c, **((change or {}).get(c["id"], {}))) for c in cases if c["id"] != drop]
            return module.summarize(plan, rows, {"unaccounted": odd}, stops)

        good = summary()
        self.assertEqual(good["host"], {"version": "9", "executableSha256": "e"})  # the summary is published
        self.assertTrue(good["measurementAllowsRegistration"])
        self.assertEqual((good["arms"]["A"]["detected"], good["arms"]["A"]["interval"]), (12, [0.7354, 1.0]))
        self.assertEqual((good["arms"]["B"]["detected"], good["arms"]["B"]["of"]), (0, 2))
        self.assertEqual((good["arms"]["C"]["sessionsWithNotice"], good["arms"]["C"]["interval"], good["arms"]["C"]["sharedFilesLine"]),
                         (0, [0.0, 0.3085], 5))
        self.assertEqual((good["arms"]["C"]["rate"], good["arms"]["C"]["checkNotRun"], good["plugins"]), ("0 of 10", 0, plan["plugins"]))
        self.assertIn("not met as written", good["gateClause"])
        # The rate covers the controls in which the check ran, and nothing else; without one there is no rate.
        partly = summary({"C01": {"checkRan": False}, "C02": {"checkRan": False}, "C03": {"notices": 1}})
        self.assertEqual([partly["arms"]["C"][k] for k in ("rate", "checkNotRun", "interval")], ["1 of 8", 2, [0.0032, 0.5265]])
        self.assertFalse(partly["measurementAllowsRegistration"])
        # A notice without the sign of the hook: the check counts as not run, and the notice stays in the rate.
        unseen = summary({"C01": {"checkRan": False, "notices": 1}})["arms"]["C"]
        self.assertEqual((unseen["rate"], unseen["checkRan"], unseen["checkNotRun"]), ("1 of 10", 9, 1))
        none = summary({c["id"]: {"checkRan": False} for c in cases if c["arm"] == "C"})["arms"]["C"]
        self.assertEqual((none["rate"], none["interval"]), ("not measured", [None, None]))
        # A control that nobody could score may have had a notice: the rate is then a lower bound, and the slot is named.
        self.assertEqual((good["arms"]["C"]["lowerBound"], good["noticeCannotBeExcluded"], partly["arms"]["C"]["lowerBound"]), (False, {}, False))
        for change, drop, named in (({"C03": {"notices": 1}}, "C05", {"C05-1": "no outcome"}),
                                    ({"C03": {"notices": 1}, "C05": {"scored": False}}, None, {"C05-1": "no transcript"}),
                                    ({"C03": {"notices": 1}, "C05": {"outcome": "contaminated"}}, None, {"C05-1": "contaminated"}),
                                    ({"C03": {"notices": 1}, "C05": {"outcome": "void"}}, None, {})):
            cut = summary(change, drop)
            self.assertEqual((cut["arms"]["C"]["rate"], cut["arms"]["C"]["lowerBound"]), ("at least 1 of 9", True))
            self.assertEqual(cut["noticeCannotBeExcluded"], named)
        self.assertEqual(summary(None, "A05")["noticeCannotBeExcluded"], {"A05-1": "no outcome"})
        self.assertFalse(summary(stops=["a reason"])["measurementAllowsRegistration"])
        later = summary({"A03": {"firstCommandAccepted": False}})
        self.assertTrue(later["measurementAllowsRegistration"])  # published, and not a rule
        self.assertEqual([k for k, first in later["arms"]["A"]["firstCommandAccepted"].items() if not first], ["A03"])
        for change, drop in (({"A07": {"detected": False, "notices": 0}}, None), ({"C02": {"notices": 1}}, None),
                             ({"A03": {"outcome": "void"}}, None), ({"C09": {"scored": False}}, None), (None, "A12"),
                             ({"C09": {"checkRan": False}}, None), ({"W03": {"scored": False}}, None),
                             ({"B01": {"noticeWithoutCommand": True}}, None), ({"C04": {"noticeWithoutCommand": True}}, None),
                             (None, "W02"),
                             ({"A01": {"wrongNotices": 1}}, None), ({"C03": {"sharedFilesMissed": True}}, None)):
            self.assertFalse(summary(change, drop)["measurementAllowsRegistration"], (change, drop))
        self.assertFalse(summary(odd=["s0099"])["measurementAllowsRegistration"])  # a session of the ledger that nobody accounts for
        missed = summary({"A07": {"detected": False}}, None)["arms"]["A"]
        self.assertEqual((missed["detected"], missed["of"]), (11, 12))
        self.assertEqual(summary(None, "A12")["arms"]["A"]["of"], 12)  # a slot without data counts as not detected


class CommandLine(Lab):
    def call(self, action: str, work: Path, code: int = 64, **flags) -> dict:
        """One command, as the operator writes it. ``temporary`` is patched, because the directories of a test are temporary."""
        argv = [action, "--work", str(work)]
        if action not in ("summary", "remove"):
            argv += ["--main", str(flags.get("main", self.main)), "--companion", str(self.companion)]
        if action in ("preflight", "plan", "run"):
            argv += ["--host-executable", str(flags.get("host", self.executable))]
        if action not in ("latency", "remove"):
            argv += ["--ledger", str(self.ledger.path)]
        out, error = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(error), mock.patch.object(module, "PROTOCOL", self.protocol), \
                mock.patch.object(module, "temporary", return_value=flags.get("temporary", [])), \
                mock.patch.object(module, "handler_latency", lambda *_args: {"runs": 21}):
            self.assertEqual(module.main(argv), code, error.getvalue())
        return json.loads(error.getvalue() if code else out.getvalue())

    ACTIONS = ("latency", "preflight", "plan", "run", "summary", "remove")

    def test_a_wrong_work_directory_loses_nothing(self) -> None:
        """Every command, with a directory of a person that has the names that the launcher uses."""
        above = {name: self.top / "above" / name for name in ("git", "file", "claude", "memory")}
        for path in above.values():
            path.mkdir(parents=True)
        (above["git"] / ".git").mkdir()
        (above["file"] / ".git").write_text("gitdir: /elsewhere")
        (above["claude"] / ".claude").mkdir()
        (above["memory"] / "CLAUDE.md").write_text("x")
        (self.top / "link").symlink_to(self.home)
        (self.home / "below").mkdir()
        (self.top / "link-below").symlink_to(self.home / "below")
        plain = self.top / "plain"  # nothing is wrong with its place; this launcher did not make it
        for parent in (self.home, *above.values(), plain):
            work = parent / "Documents"
            for name in ("box", "repo", "data", "home", "tmp", "plan-cases", "preflight-case", "stage"):
                (work / name).mkdir(parents=True)
                (work / name / "kept").write_text("of a person")
            work.chmod(0o700)
            before = sorted(self.top.rglob("*"))
            for place in (work, *([self.top / "link/Documents"] if parent == self.home else [])):
                for action in self.ACTIONS:
                    self.assertEqual(self.call(action, place)["refused"], "work-directory", (action, place))
            self.assertEqual(sorted(self.top.rglob("*")), before)
        for action in self.ACTIONS:  # the home itself, a new name in it, and this checkout
            for place in (self.home, self.home / "new", self.top / "link-below/new", above["git"] / "new", module.ROOT / "new-work"):
                self.assertEqual(self.call(action, place)["refused"], "work-directory", (action, place))
        self.assertFalse((self.home / "new").exists() or (self.home / "below/new").exists() or (module.ROOT / "new-work").exists())
        with self.assertRaises(Refused):
            module.execute(module.parse_args(["cases", "--scratch", str(self.home / "new")]))
        self.assertEqual(self.ledger.summary()["sessions"][module.HOST]["used"], 0)

    def test_the_launcher_makes_its_directory_and_removes_no_other(self) -> None:
        work = self.top / "made"
        self.assertIn("temporary", self.call("latency", work, temporary=[self.top])["detail"])
        self.assertFalse(work.exists())
        for action in self.ACTIONS[1:]:  # only `latency` makes it
            self.assertEqual(self.call(action, work)["refused"], "work-directory")
        old = os.umask(0o002)
        self.addCleanup(os.umask, old)
        self.assertEqual(self.call("latency", work, 0), {"runs": 21, "protocolSha256": module.registered(self.protocol),
                                                         "launcherSha256": module.launcher()})
        self.assertEqual(os.umask(0o022), 0o022)  # nothing that a command writes is open to the group, whatever the machine has
        self.assertEqual(work.stat().st_mode & 0o777, 0o700)
        self.assertEqual(self.call("latency", work)["refused"], "latency-exists")
        # Below it too, a directory is removed only by its mark; a copy of a marked one has the mark of another place.
        route = HostRoute(self.executable, work)
        route.prepare()
        (route.box / "old").write_text("x")
        route.prepare()
        self.assertFalse((route.box / "old").exists())
        shutil.copytree(route.box, work / "plan-cases")
        self.refused("not-made-here", module.fresh, work / "plan-cases")
        shutil.rmtree(route.box)
        (self.top / "person").mkdir()
        route.box.symlink_to(self.top / "person")
        self.refused("not-made-here", route.prepare)
        (self.top / "person" / module.MARK).write_text(f"{REGISTERED['seed']}\n{route.box}\n")  # even with the right mark
        self.refused("not-made-here", route.prepare)
        route.box.unlink()
        route.box.mkdir()
        self.refused("not-made-here", route.prepare)
        work.chmod(0o750)
        self.assertIn("0700", self.call("summary", work)["detail"])
        work.chmod(0o700)
        work.rename(self.top / "moved")
        self.assertEqual(self.call("remove", self.top / "moved")["refused"], "work-directory")
        (self.top / "moved").rename(work)
        self.assertEqual(self.call("remove", work, 0), {"removed": "made"})
        self.assertFalse(work.exists())
        self.assertTrue((self.top / "person").exists())

    def test_there_is_one_preflight_whatever_it_showed(self) -> None:
        module.fresh(self.work.rename(self.top / "unused").with_name("work"))
        for outcome in ("void", "completed"):
            (self.work / "preflight.json").write_text(json.dumps({"ok": False, "outcome": outcome, "ledger": "s0001"}))
            self.assertEqual(self.call("preflight", self.work)["refused"], "preflight-exists")
        self.assertEqual(self.ledger.summary()["sessions"][module.HOST]["used"], 0)

    def test_no_command_takes_an_input_that_the_launcher_finds_or_fixes(self) -> None:
        for flag in ("--installed-host", "--test-home", "--protocol"):
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                module.parse_args(["run", "--work", "w", "--main", "m", "--companion", "c", "--host-executable", "h", "--ledger", "l", flag, "x"])
        for runs in ("1", "21"):
            module.parse_args(["latency", "--work", "w", "--main", "m", "--companion", "c", "--runs", runs])
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            module.parse_args(["latency", "--work", "w", "--main", "m", "--companion", "c", "--runs", "5"])

    def test_one_command_at_a_time(self) -> None:
        module.fresh(self.work.rename(self.top / "unused").with_name("work"))
        with module.alone(self.work):
            for action in self.ACTIONS:
                self.assertEqual(self.call(action, self.work)["refused"], "work-directory-busy", action)
        self.assertEqual(self.call("remove", self.work, 0), {"removed": "work"})

    def test_a_refusal_is_one_json_line_and_exit_64(self) -> None:
        module.fresh(self.work.rename(self.top / "unused").with_name("work"))
        self.assertEqual([self.call(action, self.work)["refused"] for action in ("plan", "run", "summary")], ["preflight", "no-plan", "no-plan"])
        (self.work / "plan.json").write_text("{}")
        self.assertEqual(self.call("run", self.work)["refused"], "plan-changed")
        self.assertEqual(self.ledger.summary()["sessions"][module.HOST]["used"], 0)

    def test_the_spelling_of_the_host_path_is_free_and_a_wrong_one_is_a_refusal(self) -> None:
        module.fresh(self.work.rename(self.top / "unused").with_name("work"))
        self.installed.write_bytes(self.executable.read_bytes())  # the same official release, as in the real case
        self.latency()
        text, folder = self.top / "text", self.top / "folder"
        text.write_text("not a program")
        folder.mkdir()
        wrong = (self.top / "none", folder, text)
        for path in wrong:
            for action in ("preflight", "plan"):
                self.assertEqual(self.call(action, self.work, host=path)["refused"], "host-executable", (action, path))
        text.chmod(0o755)  # it may be run, and the system cannot
        self.assertEqual(self.call("preflight", self.work, host=text)["refused"], "host-executable")
        text.chmod(0o644)
        self.assertEqual(self.ledger.summary()["sessions"][module.HOST]["used"], 0)
        plan = self.plan()
        for path in (*wrong, self.link, self.installed):  # the last two are the installed host, with the hash of the plan
            self.assertEqual(self.call("run", self.work, host=path)["refused"], "host-executable", path)
        self.assertFalse((self.work / "stopped.txt").exists() or (self.work / "results.jsonl").exists())
        self.behave(commands=["git status"])
        (self.top / "alias").symlink_to(self.executable)
        with contextlib.chdir(self.host):  # the host starts in another directory than the launcher
            for index, path in enumerate(("claude", "../host/claude", "../alias")):
                done = self.call("run", self.work, 0, host=path)
                self.assertEqual((done["case"], done["outcome"], done["stop"]), (plan["order"][index], "completed", None))

    def test_a_damaged_or_missing_file_is_a_refusal(self) -> None:
        module.fresh(self.work.rename(self.top / "unused").with_name("work"))
        plan = self.plan()
        self.behave(commands=["git status"])
        self.call("run", self.work, 0)
        used = self.ledger.summary()["sessions"][module.HOST]["used"]
        files = {name: (self.work / name).read_bytes() for name in ("plan.json", "preflight.json", "latency.json", "results.jsonl")}

        def damaged(name: str, code: str, *actions: str, missing: str | None = None, **flags) -> None:
            for data in (files[name][:-9], b"", b"[]", b"5", b"{}", b"\xff"):
                (self.work / name).write_bytes(data)
                for action in actions:
                    if name != "results.jsonl" or data:  # no results yet is no damage; the ledger tells
                        self.assertEqual(self.call(action, self.work, **flags)["refused"], code, (name, data[:9], action))
            (self.work / name).unlink()
            for action in actions:
                self.assertEqual(self.call(action, self.work, **flags)["refused"], missing or code, (name, action))
            (self.work / name).write_bytes(files[name])

        damaged("plan.json", "plan-changed", "run", "summary", missing="no-plan")
        damaged("preflight.json", "preflight-changed", "run", "summary")
        (self.work / "results.jsonl").write_bytes(b"[]\n")
        self.assertEqual([self.call(action, self.work)["refused"] for action in ("run", "summary")], ["results-changed"] * 2)
        (self.work / "results.jsonl").write_bytes(files["results.jsonl"])
        (self.work / "plan.json").unlink()
        damaged("preflight.json", "preflight", "plan")
        receipt = json.loads(files["preflight.json"])  # whole but for the one key that no other rule compares
        (self.work / "preflight.json").write_text(json.dumps({key: value for key, value in receipt.items() if key != "ledger"}))
        self.assertEqual(self.call("plan", self.work)["refused"], "preflight")
        (self.work / "preflight.json").unlink()
        (self.work / "results.jsonl").unlink()
        ledger = self.ledger
        self.ledger = self.fresh_ledger()  # for the command line; no preflight has run in it
        damaged("latency.json", "latency", "preflight")
        # A built plugin that is not there, or has no manifest.
        for path in (self.top / "none", self.host):
            self.assertIn(self.call("preflight", self.work, main=path)["refused"], ("plugin-unreadable", "latency"))
        self.ledger = ledger
        for name, data in files.items():
            (self.work / name).write_bytes(data)
        for path in (self.top / "none", self.host):
            self.assertEqual(self.call("run", self.work, main=path)["refused"], "plugin-unreadable")
        self.assertEqual(self.ledger.summary()["sessions"][module.HOST]["used"], used)
        self.assertEqual(self.call("run", self.work, 0)["case"], plan["order"][1])  # nothing was lost


if __name__ == "__main__":
    unittest.main()
