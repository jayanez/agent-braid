# SPDX-License-Identifier: AGPL-3.0-only
"""Offline tests for scripts/pi_host_capture.py with a fake pi binary: no model, credential or network.

The fake records its argv, stdin, environment and working directory, so a dry run that sends a prompt
or a run that reaches the real profile fails here. Distinct canaries sit in command metadata (the
binary's directory), JSON keys, session values, stdout and stderr; none may reach the committed summary.
"""

from datetime import datetime, timezone
import contextlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

from scripts import pi_host_capture as capture

CANARY_PATH = "CanaryPathQ7"
CANARY_KEY = "CanaryKeyZ3"
CANARY_VALUE = "CANARY-SESSION-VALUE-91"
CANARY_STDOUT = "CANARY-STDOUT-55"
CANARY_STDERR = "CANARY-STDERR-08"
CANARIES = (CANARY_PATH, CANARY_KEY, CANARY_VALUE, CANARY_STDOUT, CANARY_STDERR)

FAKE = r'''#!PYTHON
import json, os, subprocess, sys, time
here = os.path.dirname(os.path.abspath(__file__))
def read(name, default=""):
    path = os.path.join(here, name)
    return open(path).read().strip() if os.path.exists(path) else default
mode = read("mode", "ok").split(",")
args = sys.argv[1:]
stdin = sys.stdin.read() if not sys.stdin.isatty() else ""
with open(os.path.join(here, "calls.log"), "a") as f:
    f.write(json.dumps({"args": args, "stdin": stdin, "env": sorted(os.environ),
                        "home": os.environ.get("HOME"), "cwd": os.getcwd()}) + "\n")
home = os.environ["HOME"]
agent = os.path.join(home, ".pi", "agent")
if ("touchreal" in mode and args[:1] != ["--version"]) or ("touchversion" in mode and args == ["--version"]):
    real = read("realhome")
    os.makedirs(os.path.join(real, ".pi"), exist_ok=True)
    open(os.path.join(real, ".pi", "touched"), "w").write("x")
if args == ["--version"]:
    print("CANARY-VERSION 1" if "badversion" in mode else "0.70.2")
elif args[:1] == ["install"]:
    print("installing " + "CANARY-STDERR-08", file=sys.stderr)
    source = args[1]
    if source.startswith("git:") and "gitfail" in mode:
        sys.exit(1)
    kind = "git" if source.startswith("git:") else "local"
    target = os.path.join(agent, "packages", kind)
    os.makedirs(target, exist_ok=True)
    if kind == "local":
        with open(os.path.join(source, "package.json")) as f:
            open(os.path.join(target, "package.json"), "w").write(f.read())
    else:
        open(os.path.join(target, "package.json"), "w").write("{}")
elif "-p" in args:
    if "hang" in mode:
        time.sleep(30)
    config = os.path.join(agent, "mcp.json")
    if os.path.exists(config) and "nomcp" not in mode:
        server = json.load(open(config))["mcpServers"]["braid-capture-fixture"]
        process = subprocess.Popen([server["command"], *server["args"]], stdin=subprocess.PIPE,
                                   stdout=subprocess.DEVNULL)
        process.communicate(b"")
    names = ["braid-capture-probe"]
    if "echoall" in mode:
        names.append("braid-capture-absent")
    sessions = os.path.join(agent, "sessions", "--" + os.getcwd().replace("/", "-") + "--")
    os.makedirs(sessions, exist_ok=True)
    entries = [
        {"type": "session", "id": "0199-abc", "cwd": os.getcwd(), "timestamp": "2026-12-01T00:00:00Z"},
        {"type": "message", "message": {"role": "user", "content": [{"type": "text", "text": args[-1]}]}},
        {"type": "message", "message": {"role": "assistant",
                                         "content": [{"type": "text", "text": "\n".join(names) + " CANARY-SESSION-VALUE-91"}]},
         "CanaryKeyZ3": 1},
    ]
    with open(os.path.join(sessions, "2026-12-01T00-00-00_0199-abc.jsonl"), "w") as f:
        for entry in entries:
            f.write(json.dumps(entry) + "\n")
    for entry in entries:
        print(json.dumps(entry))
    print("CANARY-STDOUT-55" + (" sk-" + "a" * 24 if "leak" in mode else ""))
    print("prompt CANARY-STDERR-08", file=sys.stderr)
    sys.exit(3 if "fail" in mode else 0)
'''


class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name).resolve()
        self.bindir = base / CANARY_PATH / "bin"
        self.bindir.mkdir(parents=True)
        self.pi = self.bindir / "pi"
        self.pi.write_text(FAKE.replace("PYTHON", sys.executable))
        self.pi.chmod(0o755)
        self.real_home = base / "realhome"
        (self.real_home / ".pi" / "agent").mkdir(parents=True)
        (self.real_home / ".pi" / "agent" / "settings.json").write_text('{"real": true}')
        (self.real_home / ".claude" / "skills" / "mine").mkdir(parents=True)
        (self.real_home / ".claude" / "skills" / "mine" / "SKILL.md").write_text("mine")
        (self.bindir / "realhome").write_text(str(self.real_home))
        self.auth = self.real_home / "agent-braid-auth" / "pi"
        auth_file = self.auth / capture.AUTH_FILE
        auth_file.parent.mkdir(parents=True)
        auth_file.write_text('{"token": "never-read"}')
        self.auth.chmod(0o700)
        self.private = self.real_home / "agent-braid-private" / "pi-capture"
        self.evidence = base / "evidence"
        counted = mock.patch.object(capture.run, "reserves", True, create=True)  # without it the prompt is refused
        counted.start()
        self.addCleanup(counted.stop)

    def tearDown(self):
        self.tmp.cleanup()

    def run_main(self, *argv, pi=None):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = capture.main(["--pi", str(pi or self.pi), *argv], auth_dir=self.auth,
                                private_base=self.private, evidence_dir=self.evidence,
                                real_home=self.real_home,
                                now=datetime(2026, 12, 1, tzinfo=timezone.utc))
        return code, out.getvalue(), err.getvalue()

    def calls(self):
        log = self.bindir / "calls.log"
        return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []

    def mode(self, *values):
        (self.bindir / "mode").write_text(",".join(values))

    def record(self):
        [path] = list(self.evidence.iterdir())
        return path.read_text(), json.loads(path.read_text())

    def rows(self, record):
        return {row["row"]: row for row in record["rows"]}

    def test_dry_run_sends_no_prompt_and_touches_no_real_profile(self):
        before = capture.snapshot(self.real_home)
        code, out, _ = self.run_main("--dry-run")
        self.assertEqual(code, 0, out)
        self.assertIn("no prompt was sent", out)
        calls = self.calls()
        self.assertEqual([c["args"] for c in calls], [["--version"]])
        self.assertEqual(calls[0]["stdin"], "")
        self.assertNotEqual(calls[0]["home"], str(self.real_home))
        self.assertFalse(Path(calls[0]["home"]).is_relative_to(self.real_home))
        self.assertFalse(self.private.exists())
        self.assertFalse(self.evidence.exists())
        self.assertEqual(capture.snapshot(self.real_home), before)

    def test_capture_writes_redacted_summary_and_private_raw(self):
        before = capture.snapshot(self.real_home)
        code, out, err = self.run_main()
        self.assertEqual(code, 0, out + err)
        calls = self.calls()
        for call in calls:
            self.assertEqual(call["stdin"], "")
            self.assertFalse(Path(call["home"]).is_relative_to(self.real_home))
            env = [k for k in call["env"] if not k.startswith("__CF_")]  # added by macOS at exec
            self.assertEqual(env, ["HOME", "LANG", "NO_COLOR", "PATH", "TMPDIR"])
        prompts = [c for c in calls if "-p" in c["args"]]
        self.assertEqual(len(prompts), 1)
        text, record = self.record()
        for canary in CANARIES:
            self.assertNotIn(canary, text)
        for forbidden in (str(self.real_home), self.tmp.name, str(capture.ROOT), "sk-aaaa", "never-read"):
            self.assertNotIn(forbidden, text)
        self.assertFalse(record["executionAuthorization"])
        self.assertEqual(record["binary"]["version"], "0.70.2")
        self.assertEqual(record["binary"]["sha256"], capture.hashlib.sha256(self.pi.read_bytes()).hexdigest())
        rows = self.rows(record)
        self.assertEqual(set(rows), set(capture.ROWS))
        for name in ("install-local", "install-git", "skill-loading", "mcp-core", "config-paths",
                     "session-jsonl-shape"):
            self.assertEqual(rows[name]["status"], "observed", name)
        self.assertEqual(rows["install-npm"]["status"], "unobserved")
        for name in capture.THINKRAIL_ROWS:
            self.assertEqual(rows[name]["status"], "unobserved")
        self.assertTrue(rows["skill-loading"]["observation"]["probeSkillListed"])
        self.assertTrue(rows["mcp-core"]["observation"]["coreReadsMcpJson"])
        self.assertTrue(rows["mcp-core"]["control"]["passed"])
        shapes = rows["session-jsonl-shape"]["observation"]["shapes"]
        self.assertIn({"count": 1, "shape": {"cwd": "string", "id": "string", "timestamp": "string",
                                             "type": "=session"}}, shapes)
        self.assertTrue(any("<key:" in json.dumps(s) for s in shapes))
        self.assertEqual(record["realConfiguration"]["changed"], [])
        self.assertEqual(capture.snapshot(self.real_home), before)
        raw_dir = self.private / "20261201T000000Z"
        self.assertEqual(os.stat(raw_dir).st_mode & 0o777, 0o700)
        raw = b"".join(p.read_bytes() for p in raw_dir.rglob("*") if p.is_file())
        for canary in (CANARY_VALUE, CANARY_STDOUT, CANARY_STDERR):
            self.assertIn(canary.encode(), raw)
        self.assertEqual(record["rawSecretScan"]["hits"], 0)
        self.assertIn("sha256 ", out)

    def test_secret_in_raw_output_is_counted_not_copied_and_exits_two(self):
        self.mode("leak")
        code, _, err = self.run_main()
        self.assertEqual(code, 2)
        self.assertIn("matches a secret pattern", err)
        self.assertNotIn("sk-aaaa", err)
        self.assertFalse(self.evidence.exists())
        raw = b"".join(p.read_bytes() for p in self.private.rglob("*") if p.is_file())
        self.assertIn(b"sk-aaaa", raw)

    def test_absent_core_mcp_reader_is_observed_only_with_passing_control(self):
        self.mode("nomcp")
        self.run_main()
        row = self.rows(self.record()[1])["mcp-core"]
        self.assertEqual(row["status"], "observed")
        self.assertFalse(row["observation"]["coreReadsMcpJson"])

    def test_failed_mcp_control_leaves_row_unobserved(self):
        self.mode("nomcp")
        with mock.patch.object(capture, "FIXTURE_SERVER", "import sys\nsys.exit(0)\n"):
            code, _, _ = self.run_main()
        self.assertEqual(code, 2)
        row = self.rows(self.record()[1])["mcp-core"]
        self.assertEqual(row["status"], "unobserved")
        self.assertFalse(row["control"]["passed"])
        self.assertNotIn("observation", row)

    def test_skill_row_unobserved_when_negative_control_fails(self):
        self.mode("echoall")
        code, _, _ = self.run_main()
        self.assertEqual(code, 2)
        row = self.rows(self.record()[1])["skill-loading"]
        self.assertEqual(row["status"], "unobserved")
        self.assertFalse(row["control"]["passed"])

    def test_failed_probe_leaves_row_unobserved_and_exits_two(self):
        self.mode("gitfail")
        code, _, _ = self.run_main()
        self.assertEqual(code, 2)
        row = self.rows(self.record()[1])["install-git"]
        self.assertEqual(row["status"], "unobserved")
        self.assertEqual(row["exit"], 1)

    def test_failed_prompt_leaves_prompt_rows_unobserved(self):
        self.mode("fail")
        code, _, _ = self.run_main()
        self.assertEqual(code, 2)
        rows = self.rows(self.record()[1])
        for name in ("skill-loading", "mcp-core", "session-jsonl-shape"):
            self.assertEqual(rows[name]["status"], "unobserved", name)

    def test_timeout_kills_the_prompt(self):
        self.mode("hang")
        with mock.patch.object(capture, "RUN_TIMEOUT_SECONDS", 1):
            code, _, _ = self.run_main()
        self.assertEqual(code, 2)
        self.assertEqual(self.rows(self.record()[1])["session-jsonl-shape"]["exit"], "timeout")

    def test_write_to_real_configuration_is_reported(self):
        self.mode("touchreal")
        code, _, err = self.run_main()
        self.assertEqual(code, 2)
        self.assertIn("real configuration changed (pi-config)", err)
        self.assertFalse(self.evidence.exists())

    def test_write_to_symlinked_real_root_is_reported(self):
        target = self.real_home.parent / "dotfiles-pi"
        (self.real_home / ".pi").rename(target)
        (self.real_home / ".pi").symlink_to(target)
        self.mode("touchreal")
        code, _, err = self.run_main()
        self.assertEqual(code, 2)
        self.assertIn("pi-config", err)

    def test_dry_run_detects_a_real_configuration_write(self):
        self.mode("touchversion")
        code, _, err = self.run_main("--dry-run")
        self.assertEqual(code, 2)
        self.assertIn("changed during the dry run: pi-config", err)

    def test_crash_mid_capture_still_compares_and_writes_no_evidence(self):
        with mock.patch.object(capture, "make_fixtures", side_effect=OSError("disk")):
            code, _, err = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("real configuration changed: none", err)
        self.assertFalse(self.evidence.exists())

    def assert_stops(self, reason, *argv, pi=None):
        code, _, err = self.run_main(*argv, pi=pi)
        self.assertEqual(code, 1)
        self.assertIn(reason, err)
        self.assertFalse(self.evidence.exists())
        self.assertFalse(any("-p" in c["args"] for c in self.calls()))

    def test_missing_sign_in_refused(self):
        (self.auth / capture.AUTH_FILE).unlink()
        self.assert_stops("no sign-in")
        self.assert_stops("no sign-in", "--dry-run")

    def test_open_auth_dir_refused(self):
        self.auth.chmod(0o755)
        self.assert_stops("mode 0700")

    def test_real_pi_configuration_as_auth_dir_refused(self):
        self.auth = self.real_home
        self.assert_stops("never the real home")

    def test_bad_version_refused(self):
        self.mode("badversion")
        self.assert_stops("did not report a version")

    def test_relative_binary_refused(self):
        self.assert_stops("absolute", pi=Path("pi"))

    def test_writable_binary_refused(self):
        self.pi.chmod(0o777)
        self.assert_stops("non-writable")

    def test_symlinked_launcher_is_hashed_at_its_target(self):
        link = self.bindir / "pi-link"
        link.symlink_to(self.pi)
        code, out, _ = self.run_main("--dry-run", pi=link)
        self.assertEqual(code, 0)
        self.assertIn(capture.hashlib.sha256(self.pi.read_bytes()).hexdigest(), out)

    def test_private_destination_inside_checkout_refused(self):
        self.private = capture.ROOT / "tmp-pi-capture-never-created"
        self.assert_stops("outside the checkout")
        self.assertFalse(self.private.exists())

    def test_summary_scan_blocks_secrets_and_absolute_paths(self):
        home = str(self.real_home)
        self.assertEqual(capture.scan_summary('{"a": "ok"}', [home]), [])
        self.assertTrue(capture.scan_summary(json.dumps({"a": home + "/x"}), [home]))
        self.assertTrue(capture.scan_summary('{"a": "sk-' + "b" * 30 + '"}', [home]))
        self.assertTrue(capture.scan_summary('{"a": "-----BEGIN PRIVATE KEY-----"}', [home]))

    def test_failed_summary_scan_writes_no_evidence(self):
        with mock.patch.object(capture, "scan_summary", return_value=["planted"]):
            code, _, err = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("planted", err)
        self.assertFalse(self.evidence.exists())

    def test_unlisted_enum_value_is_hashed(self):
        shaped = capture.shape({"type": "canaryenumvalue", "role": "user"})
        self.assertNotIn("canaryenumvalue", json.dumps(shaped))
        self.assertEqual(shaped["role"], "=user")

    def test_bare_user_name_in_summary_is_blocked(self):
        self.assertTrue(capture.scan_summary('{"k": ".pi/agent/realhome"}', ["realhome"]))

    def test_auth_dir_under_real_pi_refused(self):
        self.auth = self.real_home / ".pi" / "agent"
        self.assert_stops("never the real home")

    def test_shape_redacts_data_keys_and_free_text(self):
        value = {"type": "message", "role": "assistant", "text": "free text", "CanaryKeyZ3": 1,
                 "/Users/x": {"nested": [1, "a"]}, "parentId": None}
        shaped = capture.shape(value)
        dumped = json.dumps(shaped)
        for leak in ("free text", "CanaryKeyZ3", "/Users/x"):
            self.assertNotIn(leak, dumped)
        self.assertEqual(shaped["type"], "=message")
        self.assertEqual(shaped["role"], "=assistant")
        self.assertEqual(shaped["parentId"], "null")

    def test_profile_paths_are_redacted(self):
        self.assertEqual(capture.redact_path(Path(".pi/agent/settings.json")), ".pi/agent/settings.json")
        redacted = capture.redact_path(Path(".pi/agent/sessions/--Users-juan-x--/f.jsonl"))
        self.assertTrue(redacted.startswith(".pi/agent/sessions/<id:"))
        self.assertNotIn("juan", redacted)

    def test_canonical_constants(self):
        self.assertEqual(capture.AUTH_DIR, Path.home() / "agent-braid-auth" / "pi")
        self.assertEqual(capture.PRIVATE_DIR, Path.home() / "agent-braid-private" / "pi-capture")
        self.assertFalse(capture.EVIDENCE_DIR.is_relative_to(capture.PRIVATE_DIR))
        self.assertTrue(set(capture.THINKRAIL_ROWS) <= set(capture.ROWS))


if __name__ == "__main__":
    unittest.main()
