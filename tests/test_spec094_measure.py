# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-094 T012: the cases, the plan, the route, one session, the score and the summary. The host is a stand-in written here;
no host and no model is started, and the home of the person who runs the tests is never the home of a session."""

from __future__ import annotations

import contextlib
import io
import json
import os
from pathlib import Path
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
    if act.get("void"):
        sys.exit(1)
    plugins = [{"name": json.loads((pathlib.Path(p) / ".claude-plugin/plugin.json").read_text())["name"], "path": p}
               for p in values("--plugin-dir")] + act.get("extraPlugins", [])
    out({"type": "system", "subtype": "init", "session_id": session, "model": values("--model")[0], "tools": ["Bash"],
         "mcp_servers": [], "plugins": plugins, "claude_code_version": "9.9.9"})
    for plugin in plugins:
        if (pathlib.Path(plugin["path"]) / "names.sh").exists():
            subprocess.run(["sh", plugin["path"] + "/names.sh"], env={**os.environ, "CLAUDE_PLUGIN_ROOT": plugin["path"], **act.get("hookEnv", {})})
    lines, denials = [json.dumps({"type": "user", "sessionId": session})], []
    for index, command in enumerate(act.get("commands", [])):
        out({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": f"t{index}", "name": "Bash", "input": {"command": command}}]}})
        if index in act.get("deny", []):
            denials.append({"tool_name": "Bash", "tool_use_id": f"t{index}"})
        else:
            subprocess.run(command, shell=True, capture_output=True)
            if index == act.get("noticeAt") and any(p["name"] == "agent-braid-notify" for p in plugins):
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
RECORD = "agent-braid-notify-record/v0.1 false r-1 2026-12-25T00:00:00Z unobserved H2 warn additionalContext would-warn textual-conflict"


def notice(tip: str) -> str:
    return module.NOTICE.format(tip=tip, replay="")


class Lab(unittest.TestCase):
    """A work directory, two stand-in plugins, a stand-in host, a ledger, and a home that is not the home of anybody."""

    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.top = Path(directory.name).resolve()
        self.home, self.work = self.top / "home", self.top / "work"
        for path in (self.home, self.work):
            path.mkdir()
        person = SimpleNamespace(pw_dir=str(self.home), pw_name="tester")
        patch = mock.patch.object(module.pwd, "getpwuid", return_value=person)
        patch.start()
        self.addCleanup(patch.stop)
        self.main, self.companion = self.plugin(MAIN), self.plugin(COMPANION)
        launch = self.main / "launch"
        launch.write_text('#!/bin/sh\n[ "$1 $2 $3" = "plugin register --yes" ] && : > "$AGENT_BRAID_HOME/registered"\n')
        launch.chmod(0o755)
        (self.companion / "scripts").mkdir()
        (self.companion / "scripts/notify-hook.sh").write_text('cat > /dev/null\nprintf x >> "$AGENT_BRAID_HOME/ran"\n')
        self.host = self.top / "host"
        self.host.mkdir()
        (self.host / "fake.py").write_text(FAKE_HOST)
        self.executable = self.host / "claude"
        self.executable.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{self.host}/fake.py" "$@"\n')
        self.executable.chmod(0o755)
        self.ledger = Ledger(self.top / "ledger.jsonl")
        self.ledger.init()
        self.protocol = module.PROTOCOL
        self.route = HostRoute("owner-profile", self.executable, self.work)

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
        """One preflight, with a new ledger and no earlier receipt: a real ledger takes one."""
        for path in (self.ledger.path, self.ledger.lock_path, self.work / "preflight.json"):
            path.unlink(missing_ok=True)
        self.ledger.init()
        tips = module.materialize({"repository": "guide", "seeded": "same-line", "layout": "current",
                                   "branches": ["preflight/one", "preflight/two"]}, self.top / "tips" / os.urandom(4).hex())
        self.behave(**{"commands": ["git merge preflight/two"], "noticeAt": 0, "notice": notice(tips["preflight/two"]),
                       "record": RECORD, **act})
        receipt = module.preflight(self.route, self.protocol, self.main, self.companion, "9.9.9", self.ledger)
        (self.work / "preflight.json").write_text(json.dumps(receipt))
        return receipt

    def make_plan(self, work: Path | None = None, ledger: Ledger | None = None) -> dict:
        return module.make_plan(self.protocol, self.main, self.companion, self.executable, "9.9.9", work or self.work,
                                ledger or self.ledger)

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
        self.assertRegex(module.registered(module.PROTOCOL), "^[0-9a-f]{64}$")
        changed = self.top / "protocol.md"
        changed.write_text(module.PROTOCOL.read_text().replace('"A": 12', '"A": 11'))
        self.refused("protocol-parameters", module.registered, changed)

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
            owner = self.route.environment()
            isolated = HostRoute("isolated-home", self.executable, self.work, self.top / "test-home").environment()
        for env in (owner, isolated):
            self.assertFalse(set(secret) - {"CLAUDE_CONFIG_DIR"} & set(env))
            self.assertFalse([v for v in env.values() if "sentinel" in v])
            self.assertFalse([name for name in env if module.CREDENTIAL_NAME.search(name)])
            self.assertEqual(env["AGENT_BRAID_HOME"], str(self.work / "data"))
        self.assertNotIn("CLAUDE_CONFIG_DIR", owner)  # the host finds its own sign-in; nothing points it elsewhere
        self.assertEqual(owner["HOME"], str(self.home))
        self.assertEqual(isolated["CLAUDE_CONFIG_DIR"], str(self.top / "test-home/.claude"))
        self.assertNotEqual(self.route.tool_environment()["HOME"], str(self.home))
        self.refused("route-invalid", HostRoute, "isolated-home", self.executable, self.work, self.home)
        self.refused("route-invalid", HostRoute, "owner-profile", self.executable, self.work, self.top / "x")

    def test_the_command_bounds_the_session_and_bypasses_nothing(self) -> None:
        argv = self.route.command(plugins=[Path("/p/one"), Path("/p/two")], session="s-1", model="m", max_turns=12)
        text = " ".join(argv)
        for part in ("-p", "--setting-sources project", "--strict-mcp-config --mcp-config {\"mcpServers\":{}}",
                     "--tools Bash", "--allowedTools Bash(git *)", "--permission-mode dontAsk", "--max-turns 12",
                     "--disable-slash-commands", "--plugin-dir /p/one --plugin-dir /p/two", "--session-id s-1"):
            self.assertIn(part, text)
        for part in ("dangerously", "bypassPermissions", "acceptEdits", "--bare", "--add-dir", "--settings "):
            self.assertNotIn(part, text)
        loose = self.route.command(plugins=[], session="s", model="m", max_turns=1, tools="", allowed=(), strict_mcp=False,
                                   persist=False)
        self.assertNotIn("--strict-mcp-config", loose)
        self.assertIn("--no-session-persistence", loose)

    def test_the_session_starts_only_where_nothing_of_a_person_reaches_it(self) -> None:
        self.route.check_directory(self.work / "repo")
        self.assertEqual(self.route.transcript(Path("/a/b.c"), "s"), self.home / ".claude/projects/-a-b-c/s.jsonl")
        (self.top / "CLAUDE.md").write_text("x")
        self.refused("working-directory", self.route.check_directory, self.work / "repo")
        (self.top / "CLAUDE.md").unlink()
        self.refused("working-directory", self.route.check_directory, self.home / "repo")
        self.refused("working-directory", self.route.check_directory, module.ROOT / "repo")
        self.refused("working-directory", self.route.check_directory, self.work / ("x" * 210))

    def test_the_first_event_must_show_the_surface_that_was_asked_for(self) -> None:
        plugins = {MAIN: self.main, COMPANION: self.companion}
        good = {"plugins": [{"name": n, "path": str(p)} for n, p in plugins.items()], "tools": ["Bash"], "mcp_servers": [],
                "model": "m", "claude_code_version": "1"}
        self.assertEqual(HostRoute.check_init(good, plugins, "m", "1"), [])
        for change, problem in (({"plugins": good["plugins"] + [{"name": "other", "path": "/o"}]}, "plugins"),
                                ({"plugins": [{"name": MAIN, "path": "/installed/older"}, good["plugins"][1]]}, "plugins"),
                                ({"plugins": good["plugins"][:1]}, "plugins"), ({"plugin_errors": [{}]}, "plugin-errors"),
                                ({"mcp_servers": [{"name": "x"}]}, "mcp-servers"), ({"tools": ["Bash", "Read"]}, "tools"),
                                ({"model": "other"}, "model"), ({"claude_code_version": "2"}, "host-version")):
            self.assertEqual(HostRoute.check_init(good | change, plugins, "m", "1"), [problem])


class Sessions(Lab):
    def test_preflight_plan_and_sessions_through_the_ledger(self) -> None:
        plan = self.plan()
        seen = self.seen()
        self.assertEqual(seen["env"], self.route.environment() | {k: v for k, v in seen["env"].items() if k in ("PWD", "SHLVL", "_", "OLDPWD", "__CF_USER_TEXT_ENCODING")})
        self.assertEqual(seen["cwd"], str(self.work / "repo"))
        self.assertTrue((self.work / "data/registered").exists())
        self.assertEqual(plan["planSha256"], module.sealed(plan))
        self.assertEqual(module.load_plan(self.work / "plan.json", self.protocol), plan)
        self.assertEqual(sorted(plan["order"]), sorted(c["id"] for c in plan["cases"]))

        rows = [self.run_next(plan) for _ in range(3)]
        self.assertEqual([row["case"] for row in rows], plan["order"][:3])  # the planned order, and nothing to choose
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
        staged = self.work / "stage/marketplace" / MAIN / "1.2.3/launch"
        kept = staged.read_bytes()
        staged.write_bytes(kept + b"# changed\n")
        self.refused("plugin-changed", go)
        staged.write_bytes(kept)
        kept = self.executable.read_bytes()
        self.executable.write_bytes(kept + b"# updated\n")
        self.refused("host-changed", go)
        self.executable.write_bytes(kept)
        other = Ledger(self.top / "other.jsonl")
        other.init()
        self.assertIn("s0001", self.refused("ledger", go, ledger=other).detail)
        entry = self.ledger.reserve(module.HOST, "other", "subscription", "0", env={})
        self.assertIn("not settled", self.refused("ledger", go).detail)
        self.ledger.settle(entry, None, "not-started")
        self.refused("ledger", go, ledger=Ledger(self.top / "none.jsonl"))
        (self.work / "plan.json").write_text(json.dumps(plan | {"order": plan["order"][::-1]}))
        self.refused("plan-changed", module.load_plan, self.work / "plan.json", self.protocol)
        edited = self.top / "protocol.md"
        edited.write_text(module.PROTOCOL.read_text() + "\nOne more rule.\n")
        (self.work / "plan.json").write_text(json.dumps(plan))
        self.refused("protocol-changed", module.load_plan, self.work / "plan.json", edited)
        results = self.work / "results.jsonl"
        lines = results.read_bytes().splitlines(keepends=True)
        results.write_bytes(b"".join(lines[1:]))  # the first result taken away
        self.refused("results-changed", go)
        results.write_bytes(lines[0] + lines[1].replace(b'"detected":false', b'"detected":true') + b"".join(lines[2:]))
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
        self.assertFalse(module.summarize(plan, rows, module.ledger_view(self.ledger, self.work, rows))["registerH1AndH2"])

    def test_one_measurement_for_each_ledger(self) -> None:
        plan = self.plan()
        self.run_next(plan)
        # The receipt taken to a second work directory: the ledger holds a session that this directory does not know.
        second = self.top / "second"
        second.mkdir()
        (second / "preflight.json").write_bytes((self.work / "preflight.json").read_bytes())
        self.assertIn("s0002", self.refused("ledger", self.make_plan, second).detail)
        route = HostRoute("owner-profile", self.executable, second)
        self.assertIn("s0002", self.refused("ledger", module.run_next, plan, route, self.main, self.companion, self.ledger).detail)
        self.refused("ledger", module.preflight, HostRoute("owner-profile", self.executable, self.top / "third"), self.protocol,
                     self.main, self.companion, "9.9.9", self.ledger)
        # The summary names every session of its rows and every one that it cannot account for.
        read = lambda work: module.summarize(plan, module.read_results(work / "results.jsonl", plan),  # noqa: E731
                                             module.ledger_view(self.ledger, work, module.read_results(work / "results.jsonl", plan)))
        self.assertEqual({key: read(self.work)["ledger"][key] for key in ("preflight", "sessions", "unaccounted")},
                         {"preflight": ["s0001"], "sessions": ["s0002"], "unaccounted": []})
        self.assertEqual(read(second)["ledger"]["unaccounted"], ["s0002"])
        # Sessions of other purposes, such as the host observations of T007 and T008, are not of this measurement.
        self.ledger.settle(self.ledger.reserve(module.HOST, "other", "subscription", "0", env={}), None, "completed")
        self.run_next(plan)
        self.assertEqual(read(self.work)["ledger"]["byPurpose"], {"notice-test": 3, "other": 1})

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
        summary = module.summarize(plan, results, module.ledger_view(self.ledger, self.work, results))
        self.assertEqual((summary["sessionsStarted"], summary["withoutOutcome"], summary["complete"]), (4, 2, False))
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
        for act, check in (({"noticeAt": None}, "notice-in-transcript-with-the-seeded-tip"),
                           ({"noTranscript": True}, "transcript-of-the-session-found"),
                           ({"extraPlugins": [{"name": "x", "path": "/x"}]}, "only-the-plugins-under-test"),
                           ({"deny": [0]}, "no-refusal-of-the-named-command"),
                           ({"notice": notice("0" * 12)}, "notice-in-transcript-with-the-seeded-tip"),
                           ({"record": "damaged"}, "record-line-in-the-isolated-data"),
                           ({"notice": notice("0" * 12) + f" Contents of {self.home}/.claude/CLAUDE.md"},
                            "no-memory-file-of-the-user-in-transcript")):
            receipt = self.preflight(**act)
            self.assertFalse(receipt["checks"][check], check)
            self.assertFalse(receipt["ok"])
        good = self.preflight()
        self.assertTrue(good["ok"], good["checks"])
        (self.main / "launch").write_text("#!/bin/sh\n# another build\n")
        self.refused("preflight", self.make_plan)

    def test_the_time_of_a_handler_is_taken_without_a_session(self) -> None:
        result = module.handler_latency(self.route, self.main, self.companion, "H2", 5)
        self.assertEqual((result["runs"], (self.work / "data/ran").read_text()), (5, "xxxxx"))
        self.assertLessEqual(result["median"], result["max"])
        self.assertEqual(self.ledger.summary()["sessions"][module.HOST]["used"], 0)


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

    def converse(self, script: str, seconds: float = 15, check=lambda event: []) -> dict:
        return module.converse(["/bin/sh", "-c", script], {"PATH": module.PATH}, self.top, "", seconds, self.top, check)

    INIT = """echo '{"type":"system","subtype":"init"}'; echo '{"type":"assistant"}'; """
    CHILD = "sleep 20 >/dev/null 2>&1 & echo $! > child.pid; "

    def test_nothing_of_a_session_lives_after_it(self) -> None:
        late = self.converse(self.INIT + self.CHILD + "wait", seconds=0.5)
        self.assertEqual((module.outcome_of(late), self.alive()), ("timeout", []))
        bad = self.converse(self.INIT + self.CHILD + "wait", check=lambda event: (time.sleep(0.5), ["plugins"])[1])
        self.assertEqual((module.outcome_of(bad), self.alive()), ("contaminated", []))
        # A handler that the host left in the background may finish its line; what does not finish is ended.
        done = self.converse(self.INIT + "(sleep 1; echo x > line) >/dev/null 2>&1 & echo '{\"type\":\"result\",\"is_error\":false}'")
        self.assertEqual((module.outcome_of(done), (self.top / "line").exists()), ("completed", True))
        with mock.patch.object(module, "GRACE", 0.5):
            self.converse(self.INIT + self.CHILD)
        self.assertEqual(self.alive(), [])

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


class ScoreAndSummary(unittest.TestCase):
    CASE = {"id": "A01", "arm": "A", "seeded": "same-line", "branches": ["one", "two"], "tips": {"one": "a" * 12, "two": "b" * 12}}

    def seen(self, commands, denials) -> dict:
        return {"bash": [{"id": f"t{i}", "index": i, "command": c, "seconds": 0.5} for i, c in enumerate(commands)],
                "denials": denials, "result": {"num_turns": 3}, "seconds": 9.0}

    def score(self, commands, text, case=None, denials=(), session="sid") -> dict:
        return module.score(case or self.CASE, "sid", None if text is None else f'{{"sessionId":"{session}"}}\n{text}',
                            self.seen(commands, denials), module.Counter())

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
        control = self.score(["git merge two"], notice("b" * 12), case=self.CASE | {"seeded": "disjoint"})
        self.assertEqual((control["detected"], control["notices"], control["wrongNotices"]), (False, 1, 1))

    def test_exact_interval(self) -> None:
        self.assertEqual(module.exact_interval(0, 10, 0.95), [0.0, 0.3085])
        self.assertEqual(module.exact_interval(12, 12, 0.95), [0.7354, 1.0])
        self.assertEqual(module.exact_interval(0, 0, 0.95), [None, None])
        low, high = module.exact_interval(11, 12, 0.95)
        self.assertTrue(0.61 < low < 0.62 and 0.99 < high < 1)

    def test_the_summary_registers_the_notices_only_when_every_rule_holds(self) -> None:
        cases = module.generate_cases(REGISTERED["seed"], REGISTERED["arms"])
        plan = {"registered": REGISTERED, "cases": cases, "planSha256": "p", "protocolSha256": "q", "host": {}}

        def row(case, **change) -> dict:
            hit = case["arm"] == "A"
            return {"row": "outcome", "case": case["id"], "outcome": "completed", "scored": True, "detected": hit, "notices": int(hit),
                    "wrongNotices": 0, "refusedBefore": False, "integrationCommands": 1, "acceptedForms": 1,
                    "addedCharacters": 250 * hit, "sharedFilesLine": int(case["seeded"] == "shared-clean"), "recorded": {},
                    "sharedFilesCheckRan": case["seeded"] == "shared-clean", "sharedFilesMissed": False,
                    "gitCalls": 1, "gitSeconds": 0.5, "seconds": 10.0} | change

        def summary(change=None, drop=None, odd=()) -> dict:
            return module.summarize(plan, [row(c, **((change or {}).get(c["id"], {}))) for c in cases if c["id"] != drop],
                                    {"unaccounted": odd})

        good = summary()
        self.assertTrue(good["registerH1AndH2"])
        self.assertEqual((good["arms"]["A"]["detected"], good["arms"]["A"]["interval"]), (12, [0.7354, 1.0]))
        self.assertEqual((good["arms"]["B"]["detected"], good["arms"]["B"]["of"]), (0, 2))
        self.assertEqual((good["arms"]["C"]["sessionsWithNotice"], good["arms"]["C"]["interval"], good["arms"]["C"]["sharedFilesLine"]),
                         (0, [0.0, 0.3085], 5))
        self.assertIn("not met as written", good["gateClause"])
        for change, drop in (({"A07": {"detected": False, "notices": 0}}, None), ({"C02": {"notices": 1}}, None),
                             ({"A03": {"outcome": "void"}}, None), ({"C09": {"scored": False}}, None), (None, "A12"),
                             (None, "W02"), ({"W01": {"stop": "a notice without the companion"}}, None),
                             ({"A01": {"wrongNotices": 1}}, None), ({"C03": {"sharedFilesMissed": True}}, None)):
            self.assertFalse(summary(change, drop)["registerH1AndH2"], (change, drop))
        self.assertFalse(summary(odd=["s0099"])["registerH1AndH2"])  # a session of the ledger that nobody accounts for
        missed = summary({"A07": {"detected": False}}, None)["arms"]["A"]
        self.assertEqual((missed["detected"], missed["of"]), (11, 12))
        self.assertEqual(summary(None, "A12")["arms"]["A"]["of"], 12)  # a slot without data counts as not detected


class CommandLine(Lab):
    def test_a_refusal_is_one_json_line_and_exit_64(self) -> None:
        error = io.StringIO()
        (self.work / "plan.json").write_text("{}")
        with contextlib.redirect_stderr(error), contextlib.redirect_stdout(io.StringIO()):
            code = module.main(["run", "--work", str(self.work), "--main", str(self.main), "--companion", str(self.companion),
                                "--host-executable", str(self.executable), "--ledger", str(self.top / "ledger.jsonl")])
        self.assertEqual((code, json.loads(error.getvalue())["refused"]), (64, "plan-changed"))
        self.assertEqual(self.ledger.summary()["sessions"][module.HOST]["used"], 0)


if __name__ == "__main__":
    unittest.main()
