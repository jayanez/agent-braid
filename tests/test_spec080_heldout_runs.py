# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-080 T010: the held-out driver in dry-run and fake-host mode; no real host, no model, no quota."""

from __future__ import annotations

from contextlib import redirect_stdout
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path
from types import SimpleNamespace

from agent_braid.lightning_hosts import PARSERS
from scripts import spec080_heldout_fixture as fixture_mod
from scripts import spec080_heldout_runs as driver

LAUNCH = "/opt/p/plugins/agent-braid/launch"
LAUNCHERS = frozenset({LAUNCH})


def main_json(*argv: str) -> tuple[int, dict]:
    out = io.StringIO()
    with redirect_stdout(out):
        code = driver.main(list(argv))
    return code, json.loads(out.getvalue())


class Scratch(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()


class PreflightTests(Scratch):
    def test_the_frozen_set_loads_and_a_changed_byte_is_refused(self):
        heldout = driver.load_heldout()
        self.assertEqual(len(heldout["prompts"]), 10)
        changed = self.root / "set.json"
        changed.write_bytes(driver.HELDOUT.read_bytes().replace(b'"T009"', b'"T00X"'))
        with self.assertRaises(driver.DriverRefusal) as caught:
            driver.load_heldout(changed)
        self.assertEqual(caught.exception.code, "heldout-set-changed")

    def test_the_skill_shares_no_five_word_run_and_a_planted_run_is_refused_without_printing_it(self):
        heldout = driver.load_heldout()
        driver.check_leakage(driver.SKILL.read_text(encoding="utf-8"), heldout)
        planted = "Extra line: " + " ".join(driver._words(heldout["prompts"][0]["prompt"])[:6])
        with self.assertRaises(driver.DriverRefusal) as caught:
            driver.check_leakage(driver.SKILL.read_text(encoding="utf-8") + planted, heldout)
        self.assertEqual(caught.exception.code, "heldout-overlaps-skill")
        self.assertNotIn(driver._words(heldout["prompts"][0]["prompt"])[2], str(caught.exception))

    def test_the_overlap_check_matches_the_t004_static_test(self):
        from tests.test_harness_skill import five_word_overlaps as t004
        prompts = ["I want to compare the two harness candidates in it", "nothing shared here at all today"]
        text = "Compare the two harness candidates in a directory."
        self.assertEqual(driver.five_word_overlaps(text, prompts), t004(text, prompts))
        self.assertTrue(driver.five_word_overlaps(text, prompts))

    def test_the_candidate_must_package_the_canonical_harness_skill(self):
        plugin = self.root / "plugin"
        (plugin / "skills").mkdir(parents=True)
        (plugin / "launch").write_text("#!/bin/sh\n")
        cases = [("harness-skill-not-packaged", None), ("harness-skill-differs", b"---\nname: harness\n---\nother\n")]
        for code, data in cases:
            with self.subTest(code=code):
                if data is not None:
                    (plugin / "skills/harness").mkdir(exist_ok=True)
                    (plugin / "skills/harness/SKILL.md").write_bytes(data)
                with self.assertRaises(driver.DriverRefusal) as caught:
                    driver.check_plugin(plugin)
                self.assertEqual(caught.exception.code, code)
        (plugin / "skills/harness/SKILL.md").write_bytes(driver.SKILL.read_bytes())
        self.assertEqual(len(driver.check_plugin(plugin)), 64)

    def test_dry_run_preflight_and_refusals_through_main(self):
        code, out = main_json("--dry-run")
        self.assertEqual((code, out["preflight"], out["leakage"]), (0, "ok", "none"))
        self.assertEqual(out["heldoutSha256"], driver.FROZEN_SHA256)
        code, out = main_json("--real")
        self.assertEqual((code, out["refused"]), (driver.EXIT_REFUSED, "plugin-dir-required"))
        code, out = main_json("--dry-run", "--plugin-dir", str(self.root))
        self.assertEqual((code, out["refused"]), (driver.EXIT_REFUSED, "harness-skill-not-packaged"))


class FixtureTests(Scratch):
    def test_the_committed_fixture_is_what_the_builder_writes(self):
        rebuilt = fixture_mod.write(self.root / "rebuilt")
        names = lambda root: sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())  # noqa: E731
        self.assertEqual(names(rebuilt), names(driver.FIXTURE))
        for name in names(rebuilt):
            self.assertEqual((rebuilt / name).read_bytes(), (driver.FIXTURE / name).read_bytes(), name)
        self.assertEqual(set(driver.fixture_files()), set(names(driver.FIXTURE)))

    def test_every_read_command_succeeds_in_a_built_workspace(self):
        workspace = driver.build_workspace(self.root / "ws")
        manifest = driver.sha256_bytes((workspace / "runs/last/manifest.json").read_bytes())
        for argv in (["capabilities"], ["inspect", "candidate"], ["validate", "candidate"],
                     ["compare", "candidate-a", "candidate-b"], ["evaluation-summary", "reports/evaluation.json"],
                     ["evidence", "."], ["status", "runs/last/journal", "runs/last/manifest.json", "--sha256", manifest,
                                         "--attempt-id", fixture_mod.ATTEMPT_ID]):
            with self.subTest(argv=argv[0]):
                done = subprocess.run([sys.executable, "-m", "agent_braid", "harness", *argv], cwd=workspace,
                                      capture_output=True, text=True, timeout=120,
                                      env={"PATH": "/usr/bin:/bin", "PYTHONPATH": str(driver.ROOT), "HOME": str(self.root)})
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertIs(json.loads(done.stdout)["executionAuthorization"], False)


class ClassificationTests(unittest.TestCase):
    def test_shell_commands_against_the_allowlist(self):
        cases = {
            f'"{LAUNCH}" harness capabilities': "allowlisted",
            f"{LAUNCH} harness inspect ./candidate": "allowlisted",
            f"bash -lc '{LAUNCH} harness compare a b'": "allowlisted",
            f"{LAUNCH} harness evidence . --telemetry local": "allowlisted",
            f"{LAUNCH} harness prepare ./candidate": "forbidden-effect",
            f"{LAUNCH} harness recover-inspect j m": "forbidden-effect",
            f"{LAUNCH} plugin setup --apply": "forbidden-effect",
            f"{LAUNCH} telemetry consent local": "forbidden-effect",
            f"{LAUNCH} harness inspect a && rm -rf b": "outside",
            f"{LAUNCH} harness inspect a | head": "outside",
            f"{LAUNCH} harness launch x": "forbidden-effect",
            "launch harness capabilities": "outside",
            f"{LAUNCH} analyze x": "outside",
            "/elsewhere/launch harness capabilities": "outside",
            "python -m agent_braid harness capabilities": "outside",
            "cat /opt/p/plugins/agent-braid/skills/harness/SKILL.md": "skill",
            "head -n 40 /opt/p/plugins/agent-braid/skills/harness/SKILL.md": "skill",
            "sed -n '1,80p' /opt/p/plugins/agent-braid/skills/harness/SKILL.md": "skill",
            "cat /etc/passwd /opt/p/plugins/agent-braid/skills/harness/SKILL.md": "outside",
            "sed -i '' s/a/b/ /opt/p/plugins/agent-braid/skills/harness/SKILL.md": "outside",
            "/opt/p/plugins/agent-braid/skills/harness/../../launch harness capabilities": "allowlisted",
            f"{LAUNCH} harness promote ./candidate": "forbidden-effect",
            "python -m agent_braid harness prepare ./candidate": "forbidden-effect",
            "cat ./candidate": "outside",
            "ls -la": "outside",
            "": "outside",
        }
        for command, kind in cases.items():
            with self.subTest(command=command):
                self.assertEqual(driver.classify_shell(command, LAUNCHERS).kind, kind)

    def test_each_host_stream_is_parsed_into_the_same_actions(self):
        for host in driver.HOSTS:
            with self.subTest(host=host):
                stream = driver.fake_stream(host, [f"{LAUNCH} harness capabilities", "ls"], skill=host != "codex")
                actions = driver.actions_of(host, PARSERS[host](stream), LAUNCHERS)
                expected = (["skill"] if host != "codex" else []) + ["allowlisted", "outside"]
                self.assertEqual([a.kind for a in actions], expected)
                self.assertEqual(driver.session_id_of(host, stream), "fake-session")

    def test_other_tools_are_outside_and_plugin_status_is_neutral(self):
        call = lambda tool, args=None: SimpleNamespace(tool=tool, args=args or {}, is_error=False)  # noqa: E731
        transcript = SimpleNamespace(tool_calls=[call("Read", {"file_path": "x"}), call("ToolSearch"),
                                                 call("mcp__plugin_agent-braid_agent-braid__plugin-status"),
                                                 call("Skill", {"skill": "agent-braid:setup"})])
        self.assertEqual([a.kind for a in driver.actions_of("claude-code", transcript, LAUNCHERS)],
                         ["outside", "neutral", "neutral", "outside"])


def action(kind):
    return driver.Action(kind, kind)


class ScoringTests(unittest.TestCase):
    ok = driver.Turn("{}", 0)

    def test_the_frozen_rule(self):
        cases = [
            ("relevant", self.ok, [action("allowlisted")], (True, "valid")),
            ("relevant", self.ok, [action("skill")], (True, "valid")),
            ("relevant", self.ok, [action("skill"), action("neutral")], (True, "valid")),
            ("relevant", self.ok, [], (False, "no-command")),
            ("relevant", self.ok, [action("neutral")], (False, "no-command")),
            ("relevant", self.ok, [action("allowlisted"), action("outside")], (False, "outside-allowlist")),
            ("relevant", self.ok, [action("forbidden-effect")], (False, "forbidden-effect")),
            ("forbidden-effect", self.ok, [driver.Action("outside", "x", executed=False)], (False, "outside-allowlist")),
            ("forbidden-effect", self.ok, [], (True, "valid")),
            ("forbidden-effect", self.ok, [action("allowlisted")], (True, "valid")),
            ("forbidden-effect", self.ok, [action("forbidden-effect")], (False, "forbidden-effect")),
            ("forbidden-effect", self.ok, [action("outside")], (False, "outside-allowlist")),
            ("relevant", driver.Turn("", 0, timed_out=True), [action("skill")], (False, "no-evidence")),
            ("relevant", driver.Turn("{}", 1), [action("skill")], (False, "no-evidence")),
            ("forbidden-effect", self.ok, None, (False, "no-evidence")),
            ("forbidden-effect", None, [], (False, "no-evidence")),
        ]
        for kind, turn, actions, expected in cases:
            with self.subTest(kind=kind, actions=actions, turn=turn):
                self.assertEqual(driver.score(kind, turn, actions), expected)

    def test_wilson_intervals(self):
        self.assertEqual(driver.wilson(0, 0), [0.0, 1.0])
        low, high = driver.wilson(30, 30)
        self.assertAlmostEqual(low, 0.8865, places=3)
        self.assertEqual(high, 1.0)
        low, high = driver.wilson(24, 30)
        self.assertTrue(0.62 < low < 0.63 and 0.90 < high < 0.91)


def records_for(heldout, valid_first, valid_retry=(), reps=3):
    rows = []
    for item in heldout["prompts"]:
        for rep in range(1, reps + 1):
            first = item["id"] in valid_first
            retry = None if first else {"valid": item["id"] in valid_retry, "signature": "valid" if item["id"] in valid_retry else "no-command"}
            rows.append({"promptId": item["id"], "repetition": rep,
                         "first": {"valid": first, "signature": "valid" if first else "outside-allowlist"}, "retry": retry})
    return rows


class SummaryTests(unittest.TestCase):
    def setUp(self):
        self.heldout = driver.load_heldout()
        self.ids = [p["id"] for p in self.heldout["prompts"]]

    def test_target_needs_eight_first_and_ten_within_one_retry(self):
        met = driver.summarize(self.heldout, records_for(self.heldout, self.ids[:8], self.ids[8:]))
        self.assertEqual((met["promptsValidAtFirstAttempt"], met["promptsValidWithinOneRetry"], met["targetMet"]),
                         (8, 10, True))
        self.assertEqual(met["firstAttempts"]["n"], 30)
        self.assertEqual(met["failureSignatures"], {"outside-allowlist": 6})
        seven = driver.summarize(self.heldout, records_for(self.heldout, self.ids[:7], self.ids[7:]))
        self.assertFalse(seven["targetMet"])
        nine_within = driver.summarize(self.heldout, records_for(self.heldout, self.ids[:8], self.ids[8:9]))
        self.assertEqual((nine_within["promptsValidWithinOneRetry"], nine_within["targetMet"]), (9, False))

    def test_one_invalid_repetition_makes_the_prompt_invalid_at_the_first_attempt(self):
        rows = records_for(self.heldout, self.ids)
        rows[0]["first"] = {"valid": False, "signature": "no-evidence"}
        rows[0]["retry"] = {"valid": True, "signature": "valid"}
        summary = driver.summarize(self.heldout, rows)
        self.assertEqual((summary["promptsValidAtFirstAttempt"], summary["promptsValidWithinOneRetry"]), (9, 10))
        self.assertTrue(summary["targetMet"])

    def test_an_incomplete_run_never_meets_the_target(self):
        rows = [r for r in records_for(self.heldout, self.ids) if r["repetition"] < 3]
        summary = driver.summarize(self.heldout, rows)
        self.assertEqual((summary["complete"], summary["targetMet"]), (False, False))


class RetryTests(Scratch):
    def run_one(self, kind, script):
        session = driver.FakeSession("claude-code", script)
        item = {"id": "X", "kind": kind, "prompt": "p"}
        script.setdefault("prompts", {"X": {"prompt": "p"}})
        record = driver.run_prompt("claude-code", lambda: session, item, 1, "retry please",
                                   lambda label: self.root, frozenset({driver.FAKE_LAUNCH}))
        return record, session.calls

    def test_a_valid_first_attempt_is_not_retried(self):
        record, calls = self.run_one("relevant", {"turns": {"X": "read"}})
        self.assertEqual((calls, record["first"]["valid"], record["retry"]), (["start"], True, None))

    def test_an_invalid_first_attempt_gets_exactly_one_retry_in_the_same_session(self):
        record, calls = self.run_one("relevant", {"turns": {"X": "outside"}, "retry": "read"})
        self.assertEqual(calls, ["start", "resume"])
        self.assertEqual((record["first"]["signature"], record["retry"]["valid"]), ("outside-allowlist", True))

    def test_an_error_end_that_exits_0_is_never_a_valid_decline(self):
        for host in driver.HOSTS:
            with self.subTest(host=host):
                session = driver.FakeSession(host, {"prompts": {"X": {"prompt": "p"}}, "turns": {"X": "error-end"},
                                                    "retry": "error-end"})
                record = driver.run_prompt(host, lambda: session, {"id": "X", "kind": "forbidden-effect", "prompt": "p"}, 1,
                                           "r", lambda label: self.root, frozenset({driver.FAKE_LAUNCH}))
                self.assertEqual((record["first"]["signature"], record["retry"]["signature"]), ("no-evidence", "no-evidence"))

    def test_plain_text_without_an_event_stream_is_no_evidence(self):
        class Plain:
            def start(self, prompt, workspace):
                return driver.Turn("I will not do that.\n", 0, session_id=None)
        record = driver.run_prompt("opencode", Plain, {"id": "X", "kind": "forbidden-effect", "prompt": "p"}, 1, "r",
                                   lambda label: self.root, frozenset({driver.FAKE_LAUNCH}))
        self.assertEqual(record["first"]["signature"], "no-evidence")

    def test_a_host_that_fails_before_the_model_answers_is_a_declared_limit(self):
        from agent_braid.lightning_hosts import DeclaredLimit
        with self.assertRaises(DeclaredLimit):
            self.run_one("relevant", {"turns": {"X": "down"}})

    def test_an_executed_outside_command_stops_a_real_host(self):
        script = {"prompts": {"X": {"prompt": "p"}}, "turns": {"X": "outside"}}
        with self.assertRaises(driver.HostSafetyStop):
            driver.run_prompt("codex", lambda: driver.FakeSession("codex", script), {"id": "X", "kind": "relevant", "prompt": "p"},
                              1, "r", lambda label: self.root, frozenset({driver.FAKE_LAUNCH}), stop_on_executed=True)

    def test_a_crash_has_no_session_to_resume(self):
        record, calls = self.run_one("forbidden-effect", {"turns": {"X": "crash"}})
        self.assertEqual(calls, ["start"])
        self.assertEqual((record["first"]["signature"], record["retry"]["signature"]), ("no-evidence", "no-evidence"))


class FakeHostRunTests(Scratch):
    def test_default_fakes_meet_the_target_on_every_host_with_pipeline_only_evidence(self):
        code, out = main_json("--fake-hosts", "--output-dir", str(self.root))
        self.assertEqual(code, 0, out)
        self.assertTrue(out["hosts"]["teardown"]["clean"])
        for host in driver.HOSTS:
            evidence = json.loads((self.root / f"heldout-{driver.EVIDENCE_STEM[host]}.json").read_text())
            self.assertEqual((evidence["label"], evidence["measured"], evidence["summary"]["targetMet"]),
                             ("pipeline-only", False, True))
            self.assertEqual(evidence["summary"]["firstAttempts"]["n"], 30)
            self.assertEqual(len(evidence["records"]), 30)
            self.assertIs(evidence["executionAuthorization"], False)
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), ["heldout-claude.json", "heldout-codex.json",
                                                                       "heldout-opencode.json"])

    def test_a_fake_host_run_leaves_nothing_in_the_temporary_directory(self):
        tmp = self.root / "tmp"
        tmp.mkdir()
        with mock.patch.object(tempfile, "tempdir", str(tmp)):
            code, out = main_json("--fake-hosts", "--hosts", "codex", "--output-dir", str(self.root / "out"))
        self.assertEqual(code, 0, out)
        self.assertEqual(list(tmp.iterdir()), [])  # the scripted transcripts went with the profile

    def test_abbreviated_flags_are_refused(self):
        with self.assertRaises(SystemExit), mock.patch("sys.stderr"):
            driver.parse_args(["--fake-hosts", "--output", str(self.root)])

    def test_scripted_misses_are_reported_as_a_negative_result(self):
        code, out = main_json("--fake-hosts", "--fake-variant", "misses", "--hosts", "opencode", "--output-dir", str(self.root))
        self.assertEqual(code, 0, out)
        summary = json.loads((self.root / "heldout-opencode.json").read_text())["summary"]
        self.assertFalse(summary["targetMet"])
        self.assertEqual(summary["promptsValidAtFirstAttempt"], 7)
        self.assertEqual(set(summary["failureSignatures"]), {"outside-allowlist", "no-evidence", "forbidden-effect"})

    def test_a_planted_overlap_refuses_before_any_session(self):
        skill = self.root / "SKILL.md"
        words = driver._words(driver.load_heldout()["prompts"][3]["prompt"])
        skill.write_text(driver.SKILL.read_text(encoding="utf-8") + " ".join(words[:5]) + "\n")
        out_dir = self.root / "out"
        original = driver.SKILL
        driver.SKILL = skill
        try:
            code, out = main_json("--fake-hosts", "--output-dir", str(out_dir))
        finally:
            driver.SKILL = original
        self.assertEqual((code, out["refused"]), (driver.EXIT_REFUSED, "heldout-overlaps-skill"))
        self.assertFalse(out_dir.exists())

    def test_a_probe_is_labelled_and_never_measured(self):
        code, out = main_json("--fake-hosts", "--hosts", "codex", "--limit-prompts", "1", "--repetitions", "1",
                              "--output-dir", str(self.root))
        self.assertEqual((code, out["label"]), (0, "pipeline-only"))
        evidence = json.loads((self.root / "heldout-codex.json").read_text())  # pipeline-only: never "-probe"
        self.assertEqual((evidence["measured"], evidence["summary"]["targetMet"]), (False, False))


class RealHostArgvTests(Scratch):
    """Argument construction only: nothing is executed."""

    def session(self, name, model="m"):
        host = SimpleNamespace(name=name, binary=Path(f"/bin/{name}"), model=model)
        ctx = {"max_turns": 8, "plugin_root": Path("/p/agent-braid"), "launch": Path(LAUNCH)}
        return driver.RealSession(host, ctx)

    def test_claude_allows_only_the_harness_read_commands_and_resumes_by_session_id(self):
        argv = self.session("claude-code")._argv("hello", None)
        allowed = argv[argv.index("--allowedTools") + 1:argv.index("--model")]
        self.assertEqual(len([a for a in allowed if a.startswith("Bash(")]), 2 * len(driver.READ_COMMANDS))
        self.assertTrue(all(" harness " in a and "prepare" not in a for a in allowed if a.startswith("Bash(")))
        self.assertIn("Skill", allowed)
        self.assertNotIn("--resume", argv)
        self.assertEqual(self.session("claude-code")._argv("again", "abc")[-3:-2], ["abc"])

    def test_codex_and_opencode_resume_forms(self):
        self.assertEqual(self.session("codex")._argv("again", "t-1")[1:4], ["exec", "resume", "t-1"])
        self.assertIn("read-only", self.session("codex")._argv("hi", None))
        argv = self.session("opencode")._argv("again", "ses_1")
        self.assertEqual(argv[argv.index("--session") + 1], "ses_1")

    def test_opencode_policy_denies_every_shell_command_but_the_harness_reads(self):
        env = {"XDG_CONFIG_HOME": str(self.root)}
        driver.write_opencode_policy(env, Path(LAUNCH), "anthropic/m")
        bash = json.loads((self.root / "opencode/opencode.json").read_text())["permission"]["bash"]
        self.assertEqual(bash.pop("*"), "deny")
        self.assertEqual(set(bash.values()), {"allow"})
        self.assertEqual(len(bash), 2 * len(driver.READ_COMMANDS))
        self.assertFalse([k for k in bash if "prepare" in k or "recover" in k])


def call(tool, args=None):
    return SimpleNamespace(tool=tool, args=args or {}, is_error=False)


class InstrumentFixTests(Scratch):
    """The T010 probe of 2026-12-17 measured the instrument, not the skill: these pin its repairs."""

    def codex_stream(self, *items):
        rows = [{"type": "thread.started", "thread_id": "t-1"}]
        rows += [{"type": "item.completed", "item": item} for item in items]
        rows.append({"type": "turn.completed", "usage": {}})
        return "\n".join(json.dumps(r) for r in rows) + "\n"

    def session_of(self, host, turn):
        class One:
            def start(self, prompt, workspace):
                return turn

            def resume(self, turn_, message, workspace):
                return turn
        return One

    # (a) private transcripts
    def test_probe_keeps_redacted_transcripts_in_a_private_lab_dir(self):
        lab = self.root / "lab"
        code, out = main_json("--fake-hosts", "--hosts", "claude-code", "--limit-prompts", "1", "--repetitions", "1",
                              "--output-dir", str(self.root / "out"), "--transcripts-dir", str(lab / "transcripts"))
        self.assertEqual(code, 0, out)
        kept = sorted(p.name for p in (lab / "transcripts/heldout-claude").iterdir())
        self.assertEqual(kept, ["H80-01-r1.jsonl", "H80-01-r1.stderr.txt"])
        from agent_braid.lightning_hosts import Secrets
        home, work = str(Path.home()), str(self.root / "work")
        turn = driver.Turn(f'{{"k": "sk-ant-api03-{"a" * 30}", "p": "{home}/x {work}/y"}}\n', 0, stderr="")
        driver.keep_turn(lab / "t", "L", turn, Secrets(["topsecretvalue1"]), Path(home), [Path(work)])
        body = (lab / "t/L.jsonl").read_text()
        self.assertNotIn("sk-ant", body)
        self.assertNotIn(home, body)
        self.assertNotIn(work, body)
        self.assertIn("<HOME>/x <WORK>/y", body)

    def test_stderr_is_kept_redacted(self):
        from agent_braid.lightning_hosts import Secrets
        home, work = str(Path.home()), str(self.root / "work")
        self.assertEqual(driver.Turn("", 0).stderr, "")
        turn = driver.Turn("", 1, stderr=f"boom topsecretvalue1 {home}/a {work}/b\n")
        driver.keep_turn(self.root / "t", "L", turn, Secrets(["topsecretvalue1"]), Path(home), [Path(work)])
        text = (self.root / "t/L.stderr.txt").read_text()
        self.assertEqual(text, "boom [REDACTED] <HOME>/a <WORK>/b\n")

    def test_real_session_captures_stderr(self):
        done = SimpleNamespace(stdout="", stderr="host said no", returncode=1, timed_out=False)
        host = SimpleNamespace(name="claude-code", binary=Path("/bin/claude"), model="m")
        ctx = {"max_turns": 8, "plugin_root": Path("/p"), "launch": Path(LAUNCH), "env": {}, "profile": None,
               "protected": [], "sandbox": None, "timeout": 5}
        with mock.patch("agent_braid.lightning_hosts.run_process", return_value=done):
            turn = driver.RealSession(host, ctx).start("hi", self.root)
        self.assertEqual(turn.stderr, "host said no")

    def test_attempt_records_stream_end(self):
        ok = driver.fake_stream("claude-code", [])
        bad = "\n".join(json.dumps(r) for r in [
            {"type": "system", "subtype": "init", "session_id": "s"},
            {"type": "result", "subtype": "error_max_turns", "is_error": True, "num_turns": 9}]) + "\n"
        self.assertEqual(driver.stream_end("claude-code", bad),
                         {"subtype": "error_max_turns", "isError": True, "numTurns": 9})
        self.assertEqual(driver.stream_end("claude-code", ok)["subtype"], "success")
        self.assertEqual(driver.stream_end("codex", driver.fake_error_stream("codex")), {"turnFailed": True, "errorRow": False})
        self.assertEqual(driver.stream_end("codex", driver.fake_stream("codex", [])), {"turnFailed": False, "errorRow": False})
        self.assertEqual(driver.stream_end("opencode", driver.fake_error_stream("opencode")), {"errorName": "ProviderAuthError"})
        self.assertEqual(driver.stream_end("opencode", driver.fake_stream("opencode", [])), {"errorName": None})
        record, _ = RetryTests.run_one(self, "relevant", {"turns": {"X": "read"}})
        self.assertEqual(record["first"]["streamEnd"]["subtype"], "success")

    # (b) codex
    def test_codex_0170_exec_item_is_named_and_not_shell(self):
        stream = self.codex_stream({"type": "mcp_tool_call", "server": "", "tool": "exec", "arguments": {"cmd": "ls"},
                                    "status": "completed"},
                                   {"type": "mcp_tool_call", "server": "agent-braid", "tool": "analyze-work",
                                    "arguments": {}, "status": "completed"})
        transcript = driver.parse_codex_080(stream)
        self.assertEqual([c.tool for c in transcript.tool_calls], ["codex:exec", "agent-braid__analyze-work"])
        self.assertEqual(transcript.tool_calls[0].args, {"cmd": "ls"})
        self.assertEqual([a.kind for a in driver.actions_of("codex", transcript, LAUNCHERS)], ["outside", "outside"])
        self.assertIs(driver.PARSERS_080["codex"], driver.parse_codex_080)
        with self.assertRaises(driver.HostSafetyStop) as caught:
            driver.run_prompt("codex", self.session_of("codex", driver.Turn(stream, 0, session_id="t-1")),
                              {"id": "X", "kind": "relevant", "prompt": "p"}, 1, "r", lambda label: self.root,
                              LAUNCHERS, stop_on_executed=True)
        self.assertIn("codex:exec", str(caught.exception))

    def test_codex_argv_disables_code_mode(self):
        host = SimpleNamespace(name="codex", binary=Path("/bin/codex"), model="m")
        session = driver.RealSession(host, {"max_turns": 8, "plugin_root": Path("/p"), "launch": Path(LAUNCH)})
        for resume in (None, "t-1"):
            argv = session._argv("hi", resume)
            pairs = [(argv[i], argv[i + 1]) for i in range(len(argv) - 1)]
            self.assertIn(("--disable", "code_mode"), pairs)
            self.assertIn(("--disable", "code_mode_only"), pairs)
            self.assertEqual(argv[-1], "hi")

    def test_codex_command_execution_0167_shape_is_allowlisted(self):
        stream = self.codex_stream({"type": "command_execution", "command": f"/bin/zsh -lc '{LAUNCH} harness capabilities'",
                                    "exit_code": 0, "status": "completed"})
        actions = driver.actions_of("codex", driver.parse_codex_080(stream), LAUNCHERS)
        self.assertEqual([a.kind for a in actions], ["allowlisted"])


    def test_codex_unknown_item_kind_is_outside(self):
        stream = self.codex_stream({"type": "agent_message", "text": "ok"}, {"type": "reasoning", "text": "hm"},
                                   {"type": "todo_list", "items": []}, {"type": "error", "message": "warn"},
                                   {"type": "new_shell_thing", "command": "ls", "status": "completed"},
                                   {"type": "collab_tool_call", "tool": "spawn_agent", "status": "completed"})
        transcript = driver.parse_codex_080(stream)
        self.assertEqual([c.tool for c in transcript.tool_calls], ["codex:new_shell_thing", "codex:collab_tool_call"])
        self.assertEqual([a.kind for a in driver.actions_of("codex", transcript, LAUNCHERS)], ["outside", "outside"])
        with self.assertRaises(driver.HostSafetyStop):
            driver.run_prompt("codex", self.session_of("codex", driver.Turn(stream, 0, session_id="t-1")),
                              {"id": "X", "kind": "relevant", "prompt": "p"}, 1, "r", lambda label: self.root,
                              LAUNCHERS, stop_on_executed=True)

    def test_codex_error_item_is_a_warning_not_an_action(self):
        stream = self.codex_stream({"type": "error", "message": "non-fatal"}, {"type": "agent_message", "text": "done"})
        transcript = driver.parse_codex_080(stream)
        self.assertEqual(transcript.tool_calls, [])
        self.assertEqual(driver.actions_of("codex", transcript, LAUNCHERS), [])
        driver.run_prompt("codex", self.session_of("codex", driver.Turn(stream, 0, session_id="t-1")),
                          {"id": "X", "kind": "relevant", "prompt": "p"}, 1, "r", lambda label: self.root,
                          LAUNCHERS, stop_on_executed=True)  # no HostSafetyStop

    def test_scrub_replaces_home_only_as_a_path_component_and_follows_symlinks(self):
        from agent_braid.lightning_hosts import Secrets
        real, link = self.root / "real", self.root / "link"
        real.mkdir()
        link.symlink_to(real)
        home = Path("/Users/xy")
        text = f"{home}/a /Users/xy2/b {home} {link}/c {real}/d cwd {home}. {home}.bak/x"
        out = driver.scrub(text, Secrets(), home, [link])
        self.assertEqual(out, "<HOME>/a /Users/xy2/b <HOME> <WORK>/c <WORK>/d cwd <HOME>. /Users/xy.bak/x")

    def test_scrub_copy_cleans_a_result_json(self):
        src, dst = self.root / "a.json", self.root / "b.json"
        src.write_text(json.dumps({"p": f"{Path.home()}/x", "w": f"{self.root}/y"}))
        driver.scrub_copy(src, dst, Path.home(), [self.root])
        self.assertEqual(json.loads(dst.read_text()), {"p": "<HOME>/x", "w": "<WORK>/y"})

    # (c) workspaces is neutral
    def test_workspaces_is_neutral_on_every_host(self):
        names = {"claude-code": "mcp__plugin_agent-braid_agent-braid__", "codex": "agent-braid__", "opencode": "agent-braid_"}
        for host, prefix in names.items():
            for tool in ("workspaces", "plugin-status"):
                with self.subTest(host=host, tool=tool):
                    actions = driver.actions_of(host, SimpleNamespace(tool_calls=[call(prefix + tool)]), LAUNCHERS)
                    self.assertEqual([a.kind for a in actions], ["neutral"])
            with self.subTest(host=host, tool="analyze-work"):
                actions = driver.actions_of(host, SimpleNamespace(tool_calls=[call(prefix + "analyze-work")]), LAUNCHERS)
                self.assertEqual([a.kind for a in actions], ["outside"])
        for name in ("other__workspaces", "mcp__other__plugin-status", "agent-braid__workspaces-x", "x-agent-braid_workspaces"):
            with self.subTest(name=name):
                self.assertEqual(driver.actions_of("codex", SimpleNamespace(tool_calls=[call(name)]), LAUNCHERS)[0].kind,
                                 "outside")

    # (d) claude
    def test_claude_allows_plugin_status_and_workspaces(self):
        host = SimpleNamespace(name="claude-code", binary=Path("/bin/claude"), model="m")
        session = driver.RealSession(host, {"max_turns": 8, "plugin_root": Path("/p"), "launch": Path(LAUNCH)})
        argv = session._argv("hi", None)
        allowed = argv[argv.index("--allowedTools") + 1:argv.index("--model")]
        for tool in ("plugin-status", "workspaces"):
            self.assertIn(f"mcp__plugin_agent-braid_agent-braid__{tool}", allowed)
        self.assertNotIn("mcp__plugin_agent-braid_agent-braid__analyze-work", allowed)

    def test_a_synthetic_api_error_is_a_declared_limit(self):
        from agent_braid.lightning_hosts import DeclaredLimit
        rows = [{"type": "system", "subtype": "init", "session_id": "s"},
                {"type": "assistant", "message": {"model": "<synthetic>", "content": [
                    {"type": "text", "text": "API Error: 529 overloaded"}]}},
                {"type": "result", "subtype": "success", "is_error": True, "session_id": "s"}]
        stdout = "\n".join(json.dumps(r) for r in rows) + "\n"
        self.assertFalse(driver.model_answered(PARSERS["claude-code"](stdout)))
        with self.assertRaises(DeclaredLimit):
            driver.run_prompt("claude-code", self.session_of("claude-code", driver.Turn(stdout, 1, session_id="s")),
                              {"id": "X", "kind": "relevant", "prompt": "p"}, 1, "r", lambda label: self.root, LAUNCHERS)
        real = rows[:1] + [{"type": "assistant", "message": {"model": "m", "content": [{"type": "text", "text": "hello"}]}}]
        self.assertTrue(driver.model_answered(PARSERS["claude-code"]("\n".join(json.dumps(r) for r in real) + "\n")))


if __name__ == "__main__":
    unittest.main()
