# SPDX-License-Identifier: AGPL-3.0-only
"""Native Claude transport controls (procedure_002) with a fake contained launcher only.

Nothing here runs the real ``claude`` binary or a real sandbox: the launcher is a Python
object that replays scripted stdout chunks, and the "executable" is a temporary file whose
hash is pinned. The macOS backend is never constructed: ``MacLaunchSignature`` borrows only
its real ``launch`` entry point and replaces the supervision below it with the same fake.
"""
import contextlib
import errno
import inspect
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import os
from pathlib import Path
import shutil
import tempfile
import threading
import types
import unittest
from unittest import mock

from agent_braid import harness_containment_macos as mac
from agent_braid import harness_context as ctx
from agent_braid import harness_host_claude as hc
from agent_braid import harness_lab as lab
from agent_braid import harness_manifest as manifests
from agent_braid import harness_transport_claude as tc
from agent_braid.system_one import canonical, freeze, parse_json
from tests.test_harness_host_claude import (
    SESSION, Posing, assistant, init as host_init, make_inventory, make_manifest_and_context, qualification_wire, result)
from tests.test_harness_lab import SaysEqual
from tests.test_harness_manifest import forged_views, make_native_manifest, unparsed_view

NOW = 1_800_000_000
CLOCK = datetime(2026, 11, 1, 12, 0, tzinfo=timezone.utc)
BUILD_TEXT = "2.1.292 (Claude Code)"  # `--version` output
INIT_VERSION = "2.1.292"  # the init event reports the bare version
MODEL, MODEL_ID = "haiku", "claude-haiku-4-5-20251001"  # what the native manifest requests, and its resolved id
BACKEND = "macos-dedicated-user-sandbox-exec"
FAKE_CLAUDE = b"#!/bin/sh\necho fake claude, never executed\n"
NOTE = b"owned note\n"
WINDOW = hc.CompatibilityWindow((2, 1, 0), (2, 2, 0))


def line(event):
    return canonical(dict(event)) + b"\n"


def init(**over):
    return host_init(**({"model": MODEL_ID} | over))


def good_chunks(**init_over):
    return [line(init(claude_code_version=INIT_VERSION, **init_over)),
            line(assistant({"type": "text", "text": "reading"})), line(result())]


def reading(**over):
    value = {"source": "claude-desktop-usage-card", "observedAt": "2026-11-01T11:59:00Z",
             "fiveHourPercent": 10, "weeklyPercent": 20, "extraUsageEnabled": False}
    value.update(over)
    return value


class FakePolicy:
    def __init__(self, path, digest, run_root):
        self.claude, self.claude_sha256, self.claude_version = path, digest, "2.1.292"
        self.run_root = str(run_root)


class FakeLauncher(lab.ContainmentBackend):
    """Replays scripted stdout through ``on_output`` and honours ``cancel`` like the backend.

    ``calls`` are the launches that started. ``fail`` refuses before ``on_start``, as a check of the backend does, and
    ``crash`` ends the launch after it.
    """

    kind = "native"

    def __init__(self, policy, qualification, host_qualification, *, chunks=(), honour_kill=True,
                 version_text=BUILD_TEXT, fail=None, crash=None, during=None):
        self.policy, self.qualification, self.host_qualification = policy, qualification, host_qualification
        self.chunks, self.honour_kill, self.version_text = list(chunks), honour_kill, version_text
        self.fail, self.crash, self.during = fail, crash, during
        self.calls, self.killed = [], False

    def launch(self, argv, stdin, *, cwd, wall_seconds, max_output_bytes, cancel, on_output=None, on_start=None):
        call = dict(argv=argv, stdin=stdin, cwd=cwd, wall=wall_seconds, cancel=cancel)
        if argv[1:] == ("--version",):
            self.calls.append(call)
            return hc.HostRun(self.version_text.encode() + b"\n", 0)
        if self.fail is not None:
            raise lab.LabError(self.fail)
        if on_start is not None:
            try:
                on_start()
            except hc.ClaudeHostError as exc:
                raise lab.LabError(exc.reason) from None
        self.calls.append(call)
        if self.crash is not None:
            raise self.crash
        out = b""
        for chunk in self.chunks:
            if self.during is not None:
                self.during(cancel)
            if cancel.is_set() and self.honour_kill:
                self.killed = True
                return hc.HostRun(out, None, cancelled=True)
            out += chunk
            if on_output is not None:
                on_output(chunk)
        if cancel.is_set():
            self.killed = True
            return hc.HostRun(out, None, cancelled=True)
        return hc.HostRun(out, 0)

    @property
    def run_calls(self):
        return [c for c in self.calls if c["argv"][1:] != ("--version",)]


class MacLaunchSignature(mac.MacOSContainment):
    """The real ``MacOSContainment.launch`` (validation, signature, hook plumbing) over a fake
    supervisor: no policy file, sandbox, account or process is involved."""

    def __init__(self, fake):  # deliberately skips the real constructor
        self.fake = fake
        self.policy, self.qualification, self.host_qualification = (
            fake.policy, fake.qualification, fake.host_qualification)
        self.run_evidence = []
        self._proxy = types.SimpleNamespace(refuse_all=False)

    def close(self):
        pass

    def _exclusive(self, entry):
        return contextlib.nullcontext()

    def _pre_session(self, entry, workdir, *, probes):
        return {}, "candidate", 0

    def _spawn(self, entry, target, evidence, *, candidate, uid, wall, cpu, max_output, cancel, stdin,
               on_output=None, capture_stderr=False, on_start=None):
        return self.fake.launch(tuple(target), stdin, cwd=candidate, wall_seconds=wall,
                                max_output_bytes=max_output, cancel=cancel, on_output=on_output, on_start=on_start)


def make_launcher_without_hook(policy, qualification, host_qualification, *, output=False):
    class NoHook(lab.ContainmentBackend):
        kind = "native"

        def launch(self, argv, stdin, *, cwd, wall_seconds, max_output_bytes, cancel):
            raise AssertionError("never launched")

    class NoStart(NoHook):
        def launch(self, argv, stdin, *, cwd, wall_seconds, max_output_bytes, cancel, on_output=None):
            raise AssertionError("never launched")

    backend = NoStart() if output else NoHook()
    backend.policy, backend.qualification, backend.host_qualification = policy, qualification, host_qualification
    return backend


class Fixture:
    """A pinned fake executable, matching records, a native manifest and a transport."""

    def __init__(self, test, **launcher_kw):
        self.tmp = Path(tempfile.mkdtemp(prefix="braid-t006-"))
        test.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.exe = self.tmp / "claude"
        self.exe.write_bytes(FAKE_CLAUDE)
        self.exe_sha = sha256(FAKE_CLAUDE).hexdigest()
        self.env_sha = "7" * 64
        self.run_root = self.tmp / "run"
        self.run_root.mkdir(mode=0o700)
        self.policy = FakePolicy(str(self.exe), self.exe_sha, self.run_root)
        self.qualification = self.backend_qualification()
        self.host_qualification = self.host_record()
        self.launcher = FakeLauncher(self.policy, self.qualification, self.host_qualification,
                                     chunks=launcher_kw.pop("chunks", good_chunks()), **launcher_kw)

    def backend_qualification(self, **over):
        wire = {"format": lab.QUALIFICATION_FORMAT, "backend": BACKEND, "kind": "native",
                "environmentSha256": self.env_sha, "enforced": list(lab.ENFORCED_EFFECTS),
                "expiresAt": NOW + 100, "evidenceSha256": "e" * 64} | over
        raw = canonical(wire)
        return lab.verify_qualification(raw, expected_sha256=sha256(raw).hexdigest())

    def host_record(self, **over):
        raw = canonical(qualification_wire(environmentSha256=self.env_sha) | over)
        return hc.verify_host_qualification(raw, expected_sha256=sha256(raw).hexdigest())

    def manifest(self, setters=()):
        value = make_native_manifest()
        value["context"] = [{"id": "note", "path": "a/note.txt", "sha256": sha256(NOTE).hexdigest(),
                             "sizeBytes": len(NOTE), "trust": "untrusted-evidence", "selected": True}]
        value["effects"]["read"] = ["base/guidance/main.md", "candidate/guidance/main.md",
                                    "context/a/note.txt", "source/task.txt"]
        value["environment"]["sha256"] = self.env_sha
        value["host"]["executableSha256"] = self.exe_sha
        value["host"]["requested"]["effort"] = None  # no launch plan sends one (T012-07)
        value["containment"] = {"backend": BACKEND, "qualificationSha256": self.qualification.sha256}
        value["hostQualificationSha256"] = self.host_qualification.sha256
        for setter in setters:
            setter(value)
        manifest = manifests.parse_manifest(canonical(value))
        budget = ctx.ContextBudget(max_entries=4, max_entry_bytes=1024, max_total_bytes=2048,
                                   excerpt_bytes=128)
        return manifest, ctx.assemble_context(manifest, {"a/note.txt": NOTE}, budget=budget)

    def transport(self, *, pre=None, quota=("cohort", {"unitsUsed": 0, "cohortWeeklyPercent": 0}),
                  environ=None, backend=None, clock=lambda: CLOCK):
        return tc.NativeClaudeTransport(
            backend or self.launcher, workdir=self.tmp, pre_reading=reading() if pre is None else pre,
            quota=quota, clock=clock, environ={} if environ is None else environ)

    def claims(self):
        folder = self.run_root / ".claims"
        return sorted(folder.iterdir()) if folder.is_dir() else []


class InitWatchTests(unittest.TestCase):
    def test_a_non_string_key_source_is_a_route_violation_not_an_error(self):
        # F5: an unhashable apiKeySource must not escape feed() as a TypeError
        for value in (["x"], {"a": 1}, 1, None, True):
            stop = threading.Event()
            watch = tc._InitWatch(stop)
            line = canonical({"type": "system", "subtype": "init", "apiKeySource": value}) + b"\n"
            watch.feed(line)
            self.assertEqual((watch.violation, watch.done, stop.is_set()), ("route", True, True), value)

    def test_subscription_key_sources_pass(self):
        for value in sorted(hc.SUBSCRIPTION_KEY_SOURCES):
            watch = tc._InitWatch(threading.Event())
            watch.feed(canonical({"type": "system", "subtype": "init", "apiKeySource": value}) + b"\n")
            self.assertEqual((watch.violation, watch.started, watch.done), (None, True, False))

    def test_an_event_without_its_line_end_is_judged_as_soon_as_it_is_complete(self):
        # R8, second half: the program writes a whole event, no line end, and goes on running
        paid = canonical({"type": "system", "subtype": "init", "apiKeySource": "ANTHROPIC_API_KEY"})
        early = canonical({"type": "assistant", "message": {"content": []}})
        hook = canonical({"type": "system", "subtype": "hook_started"}) + b"\n"
        for label, text, violation, keep in (("paid init", paid, "route", len(paid)),
                                             ("paid init after a line", hook + paid, "route", len(hook + paid)),
                                             ("assistant first", hook + early, "no-init", len(hook))):
            for size in (1, 7, len(text)):  # whatever the pieces are
                with self.subTest(label, size=size):
                    stop = threading.Event()
                    watch = tc._InitWatch(stop)
                    for at in range(0, len(text), size):
                        self.assertFalse(stop.is_set())
                        watch.feed(text[at:at + size])
                    self.assertEqual((watch.violation, watch.keep, stop.is_set()), (violation, keep, True))

    def test_an_unfinished_event_waits_and_the_same_event_with_its_line_end_changes_nothing(self):
        good = canonical({"type": "system", "subtype": "init", "apiKeySource": "oauth", "x": {"y": {}}})
        watch = tc._InitWatch(threading.Event())
        for at in range(len(good) - 1):
            watch.feed(good[at:at + 1])
            self.assertFalse(watch.started or watch.done)
        watch.feed(good[-1:])
        self.assertFalse(watch.started or watch.done)  # more text can follow on its line (W1)
        watch.feed(b"\n" + line(assistant({"type": "text", "text": "x"})) + line(result()))
        self.assertEqual((watch.violation, watch.started, watch.done), (None, True, False))

    def test_more_text_on_the_line_of_a_good_init_makes_it_no_init(self):
        # W1: the first init was accepted without its line end, and the rest of its line was not judged with it
        good = canonical({"type": "system", "subtype": "init", "apiKeySource": "oauth"})
        paid = canonical({"type": "system", "subtype": "init", "apiKeySource": "ANTHROPIC_API_KEY"})
        early = line(assistant({"type": "text", "text": "x"}))
        for label, more in (("paid init", paid), ("good init", good), ("half an event", b'{"type":')):
            text = good + more + b"\n" + early
            for name, pieces in (("one feed", [text]), ("each part", [good, more, b"\n", early]),
                                 ("each byte", [text[at:at + 1] for at in range(len(text))])):
                with self.subTest(label, pieces=name):
                    stop = threading.Event()
                    watch = tc._InitWatch(stop)
                    for piece in pieces:
                        watch.feed(piece)
                    self.assertEqual((watch.violation, watch.keep, stop.is_set()),
                                     ("no-init", len(good + more) + 1, True))

    def test_a_later_init_with_a_paid_source_stops_the_session(self):
        # CRED-05: only the first init was read
        first = canonical({"type": "system", "subtype": "init", "apiKeySource": "oauth"}) + b"\n"
        paid = canonical({"type": "system", "subtype": "init", "apiKeySource": "apiKey"})
        long = canonical({"type": "assistant", "message": "x" * (tc.MAX_INIT_BYTES + 1)}) + b"\n"
        for between in (b"", long):  # after the first init the size of a line decides nothing
            stop = threading.Event()
            watch = tc._InitWatch(stop)
            watch.feed(first + between)
            watch.feed(first)  # another subscription one: run_claude reports it as duplicate-init
            self.assertFalse(stop.is_set())
            watch.feed(paid)
            self.assertEqual((watch.violation, stop.is_set()), ("route", True))

    def test_many_lines_and_events_change_no_result_whatever_the_pieces_are(self):
        good = canonical({"type": "system", "subtype": "init", "apiKeySource": "oauth"}) + b"\n"
        paid = canonical({"type": "system", "subtype": "init", "apiKeySource": "apiKey"}) + b"\n"
        for filler in (b"\n" * (1 << 20), b'{"type":"x"}\n' * 20_000):
            text = good + filler + paid
            for size in (1009, 65_536, len(text) + 1):
                with self.subTest(filler=filler[:12], size=size):
                    watch = tc._InitWatch(threading.Event())
                    for at in range(0, len(text), size):
                        watch.feed(text[at:at + size])
                    watch.feed(b"after")
                    self.assertEqual((watch.violation, watch.keep, watch.received),
                                     ("route", len(text), len(text) + 5))

    def test_a_long_event_is_not_read_again_for_each_piece(self):
        # each piece ends like a complete event, so the whole of a long line was parsed at each of them
        read = []

        def spy(raw):
            read.append(len(raw))
            return parse_json(raw)
        good = canonical({"type": "system", "subtype": "init", "apiKeySource": "oauth"}) + b"\n"
        paid = canonical({"type": "system", "subtype": "init", "apiKeySource": "apiKey"})
        watch = tc._InitWatch(threading.Event())
        with mock.patch.object(tc, "parse_json", spy):
            watch.feed(good + b'{"type":"x","a":[{}')
            for _ in range(64):
                watch.feed(b",{}" * 10_000)
            self.assertLess(sum(read), 2 * tc.MAX_INIT_BYTES)
            watch.feed(b"]}\n" + paid)  # its line end judges it, and the watch goes on after it
        self.assertEqual((read[-2] > 64 * 30_000, watch.violation), (True, "route"))


class NativeTransportTests(unittest.TestCase):
    def setUp(self):
        self.fx = Fixture(self)

    def go(self, *, fx=None, transport=None, manifest_over=None, qualification="default", **over):
        fx = fx or self.fx
        manifest, context = fx.manifest(manifest_over or ())
        args = dict(transport=transport or fx.transport(), request=hc.ClaudeRequest(SESSION, model=MODEL),
                    compatibility=WINDOW, attempt_id="attempt-1", inventory=make_inventory(),
                    now=NOW, retention_seconds=60,
                    qualification=fx.host_qualification if qualification == "default" else qualification)
        args.update(over)
        return hc.run_claude(manifest, context, **args)

    def refuses(self, reason, **kw):
        with self.assertRaises(hc.ClaudeHostError) as cm:
            self.go(**kw)
        self.assertEqual(cm.exception.reason, reason)

    def state(self, outcome):
        return outcome.observation.to_dict()["terminal"]

    def kinds(self, outcome):
        return [e["kind"] for e in outcome.observation.to_dict()["events"]]

    # --- positive control ---

    def test_complete_run_through_the_launcher_is_native_host_evidence_without_authority(self):
        transport = self.fx.transport()
        outcome = self.go(transport=transport)
        self.assertEqual((outcome.transport, outcome.observation.to_dict()["source"]), ("native", "host"))
        self.assertEqual(self.state(outcome), "completed")
        self.assertFalse(outcome.executionAuthorization)
        version_call, run_call = self.fx.launcher.calls
        self.assertEqual(version_call["argv"], (str(self.fx.exe), "--version"))
        self.assertEqual(run_call["argv"][0], str(self.fx.exe))  # absolute pinned path (K4)
        self.assertEqual(run_call["argv"][1:4], ("-p", "--output-format", "stream-json"))
        self.assertEqual(run_call["cwd"], self.fx.tmp)
        self.assertGreater(len(run_call["stdin"]), 0)  # the prompt travels on stdin
        evidence, = transport.run_evidence
        self.assertEqual((evidence["qualificationSha256"], evidence["hostQualificationSha256"],
                          evidence["executableSha256"]),
                         (self.fx.qualification.sha256, self.fx.host_qualification.sha256, self.fx.exe_sha))
        self.assertEqual((evidence["quotaProceed"], evidence["quotaReason"]), (True, "within-caps"))
        self.assertFalse(evidence["executionAuthorization"])

    def test_native_env_policy_has_config_and_tmp_and_no_secret_or_denied_variable(self):
        self.assertEqual(tc.NATIVE_ENV_ALLOW, ("CLAUDE_CONFIG_DIR", "HOME", "PATH", "TMPDIR"))
        self.assertFalse(set(tc.NATIVE_ENV_ALLOW) & set(hc.ENV_DENY))

    def test_session_wall_bound_is_native_only_and_reaches_the_launcher(self):
        outcome = self.go(limits=hc.HostLimits(wall_seconds=1800))
        self.assertEqual(self.state(outcome), "completed")
        self.assertEqual(self.fx.launcher.run_calls[0]["wall"], 1800)
        with self.assertRaises(hc.ClaudeHostError):
            hc.HostLimits(wall_seconds=1801)

    # --- qualification controls ---

    def test_missing_expired_drifted_or_foreign_qualification_never_launches(self):
        for label, qualification in (
                ("missing", None),
                ("expired", self.fx.host_record(expiresAt=NOW)),
                ("drifted", self.fx.host_record(environmentSha256="8" * 64)),
                ("object", object())):
            with self.subTest(label):
                self.refuses("native-host-unqualified", qualification=qualification)
        with self.assertRaises(hc.ClaudeHostError) as cm:  # a Codex record cannot even be parsed
            self.fx.host_record(host="codex")
        self.assertEqual(cm.exception.reason, "host-mismatch")
        self.assertEqual(self.fx.launcher.calls, [])

    def test_a_host_qualification_that_does_not_say_what_its_bytes_say_never_launches(self):
        class Lookalike(hc.HostQualification):
            def __eq__(self, other):
                return True
        good = self.fx.host_record()
        cases = {"made without the constructor": object.__new__(hc.HostQualification),
                 "subclass": Lookalike(good.environment_sha256, good.expires_at, good.evidence_sha256,
                                       good.canonical_bytes)}
        for label, parsed, field, value in (
                ("expired bytes, later expiry", self.fx.host_record(expiresAt=NOW), "expires_at", 1 << 40),
                ("expired bytes, expiry that compares as equal", self.fx.host_record(expiresAt=NOW), "expires_at",
                 SaysEqual(1 << 40)),
                ("another environment", self.fx.host_record(environmentSha256="8" * 64), "environment_sha256",
                 self.fx.env_sha),
                ("another environment that compares as equal", self.fx.host_record(environmentSha256="8" * 64),
                 "environment_sha256", Posing("8" * 64, self.fx.env_sha)),
                ("valid bytes, later expiry", good, "expires_at", 1 << 40)):
            object.__setattr__(parsed, field, value)
            cases[label] = parsed
        for label, record in cases.items():
            with self.subTest(label):
                if label != "made without the constructor":  # the manifest and the backend name the same record
                    self.fx.host_qualification = self.fx.launcher.host_qualification = record
                self.refuses("native-host-unqualified", qualification=record)
        self.assertEqual((self.fx.launcher.calls, self.fx.claims()), ([], []))

    def test_passed_qualification_must_be_the_backends_verified_record(self):
        other = self.fx.host_record(evidenceSha256="d" * 64)
        self.refuses("qualification-mismatch", qualification=other)
        self.assertEqual(self.fx.launcher.calls, [])

    def test_unqualified_backend_never_launches(self):
        fx = self.fx
        for label, change in (
                ("expired", {"expiresAt": NOW}),
                ("other environment", {"environmentSha256": "8" * 64})):
            with self.subTest(label):
                fx.launcher.qualification = fx.backend_qualification(**change)
                self.refuses("containment-unqualified")
        fx.launcher.qualification = None  # a backend without a verified record is not even wrapped
        with self.assertRaises(hc.ClaudeHostError) as cm:
            fx.transport()
        self.assertEqual(cm.exception.reason, "invalid-backend")
        self.assertEqual(fx.launcher.calls, [])

    def test_missing_wrong_or_hookless_backend_is_refused_at_construction(self):
        fx = self.fx
        for label, backend, reason in (
                ("missing", None, "invalid-backend"),
                ("simulated", lab.SimulatedContainment(), "invalid-backend"),
                ("no live hook", make_launcher_without_hook(fx.policy, fx.qualification, fx.host_qualification),
                 "live-init-unsupported"),
                ("no start hook", make_launcher_without_hook(fx.policy, fx.qualification, fx.host_qualification,
                                                             output=True), "live-init-unsupported")):
            with self.subTest(label), self.assertRaises(hc.ClaudeHostError) as cm:
                fx.transport(backend=backend) if backend is not None else tc.NativeClaudeTransport(
                    None, workdir=fx.tmp, pre_reading=reading(), quota=("probe", 0), clock=lambda: CLOCK)
            self.assertEqual(cm.exception.reason, reason)

    def test_manifest_declarations_must_equal_the_trusted_values(self):
        controls = {
            "containment qualification": ("qualification-mismatch", lambda v: v["containment"].update(
                qualificationSha256="1" * 64)),
            "host qualification": ("qualification-mismatch", lambda v: v.update(
                hostQualificationSha256="1" * 64)),
            "containment backend": ("qualification-mismatch", lambda v: v["containment"].update(
                backend="other-backend")),
            "executable": ("executable-mismatch", lambda v: v["host"].update(executableSha256="1" * 64)),
        }
        for label, (reason, setter) in controls.items():
            with self.subTest(label):
                self.refuses(reason, manifest_over=[setter])
        with self.subTest("build"):
            self.fx.policy.claude_version = "2.1.291"
            self.refuses("build-mismatch")
        self.assertEqual(self.fx.launcher.calls, [])

    def test_offline_manifest_cannot_use_the_native_transport(self):
        manifest, context = make_manifest_and_context()
        data = manifest.to_dict()
        data["host"]["kind"] = "claude"  # no parser accepts this one
        with self.assertRaises(hc.ClaudeHostError) as cm:
            hc.run_claude(unparsed_view(data), context, transport=self.fx.transport(),
                          request=hc.ClaudeRequest(SESSION), compatibility=WINDOW, attempt_id="a1",
                          inventory=make_inventory(), now=NOW, retention_seconds=60,
                          qualification=self.fx.host_qualification)
        self.assertIn(cm.exception.reason, ("containment-unqualified", "native-host-unqualified"))
        self.assertEqual(self.fx.launcher.calls, [])

    # --- credentials and route ---

    def test_api_key_variables_refuse_before_any_launch(self):
        for name in hc.ENV_DENY:
            with self.subTest(name):
                self.refuses("env-deny-present", transport=self.fx.transport(environ={name: "x"}))
        self.assertEqual(self.fx.launcher.calls, [])

    def test_non_subscription_key_source_kills_at_init_and_no_result_is_accepted(self):
        for label, chunks in (
                ("one chunk", [b"".join(good_chunks(apiKeySource="ANTHROPIC_API_KEY"))]),
                ("line by line", good_chunks(apiKeySource="ANTHROPIC_API_KEY")),
                ("split mid-line", [line(init(claude_code_version=INIT_VERSION, apiKeySource="apiKey"))[:20],
                                    line(init(claude_code_version=INIT_VERSION, apiKeySource="apiKey"))[20:]
                                    + line(result())])):
            for honour in (True, False):
                with self.subTest(label, honour_kill=honour):
                    fx = Fixture(self, chunks=chunks, honour_kill=honour)
                    outcome = self.go(fx=fx, transport=fx.transport())
                    self.assertTrue(fx.launcher.killed)
                    self.assertEqual(self.state(outcome), "refused")
                    self.assertNotIn("message", self.kinds(outcome))
                    self.assertTrue(outcome.cancelled)
                    self.assertIsNone(outcome.exit_code)

    def test_a_stop_for_the_route_keeps_what_the_backend_measured(self):
        # R7: the result was made new, so a survivor, a failed clean-up and the connections were lost
        measured = dict(escaped_processes=2, surviving_processes=1, cleanup_failed=True, egress={"denied": 3},
                        output_truncated=True, settled=False)
        original = self.fx.launcher.launch
        self.fx.launcher.chunks = good_chunks(apiKeySource="ANTHROPIC_API_KEY")

        def launch(argv, stdin, *, on_output=None, on_start=None, **over):
            run = original(argv, stdin, on_output=on_output, on_start=on_start, **over)
            return run if argv[1:] == ("--version",) else mac.ContainedHostRun(run.stdout, 0, timed_out=True, **measured)
        self.fx.launcher.launch = launch
        transport, kept = self.fx.transport(), []
        original_run = transport.run
        transport.run = lambda *args: kept.append(original_run(*args)) or kept[0]
        self.assertEqual(self.state(self.go(transport=transport)), "unobserved")  # cut and not settled
        self.assertEqual({name: getattr(kept[0], name) for name in measured}, measured)
        self.assertEqual((kept[0].exit_code, kept[0].cancelled, kept[0].timed_out), (None, True, False))

    def test_kill_is_requested_before_later_events_are_streamed(self):
        seen = []
        fx = Fixture(self, chunks=good_chunks(apiKeySource="ANTHROPIC_API_KEY"),
                     during=lambda cancel: seen.append(cancel.is_set()))
        self.go(fx=fx, transport=fx.transport())
        self.assertEqual(seen, [False, True])  # stopped at the second chunk, never fed the third

    def test_subscription_key_sources_proceed(self):
        for source in sorted(hc.SUBSCRIPTION_KEY_SOURCES):
            with self.subTest(source):
                fx = Fixture(self, chunks=good_chunks(apiKeySource=source))
                self.assertEqual(self.state(self.go(fx=fx, transport=fx.transport())), "completed")

    def test_assistant_or_result_before_init_and_oversized_lines_kill_and_refuse(self):
        for label, chunks in (("assistant first", [line(assistant({"type": "text", "text": "x"}))]
                               + good_chunks()),
                              ("result first", [line(result())] + good_chunks()),
                              ("junk without newline", [b"x" * (tc.MAX_INIT_BYTES + 1)] + good_chunks()),
                              # R8: a line that came whole was judged whatever its size
                              ("whole init over the size", [line(init(claude_code_version=INIT_VERSION, model=MODEL,
                                                                      pad="x" * tc.MAX_INIT_BYTES))] + good_chunks())):
            with self.subTest(label):
                fx = Fixture(self, chunks=chunks)
                with self.assertRaises(hc.ClaudeHostError) as cm:
                    self.go(fx=fx, transport=fx.transport())
                self.assertEqual(cm.exception.reason, "init-missing")
                self.assertTrue(fx.launcher.killed)

    def test_launcher_that_never_streams_gets_the_same_decision_on_the_bytes(self):
        class Silent(FakeLauncher):
            def launch(self, argv, stdin, *, cwd, wall_seconds, max_output_bytes, cancel, on_output=None,
                       on_start=None):
                return super().launch(argv, stdin, cwd=cwd, wall_seconds=wall_seconds,
                                      max_output_bytes=max_output_bytes, cancel=cancel, on_output=None,
                                      on_start=on_start)

        fx = self.fx
        silent = Silent(fx.policy, fx.qualification, fx.host_qualification,
                        chunks=[b"".join(good_chunks(apiKeySource="ANTHROPIC_API_KEY"))])
        outcome = self.go(transport=fx.transport(backend=silent))
        self.assertEqual(self.state(outcome), "refused")
        self.assertNotIn("message", self.kinds(outcome))

    def test_the_real_macos_launch_signature_is_accepted_and_a_streamed_bad_init_stops_the_group(self):
        for label, chunks, state in (
                ("API key source", good_chunks(apiKeySource="ANTHROPIC_API_KEY"), "refused"),
                ("subscription", good_chunks(), "completed")):
            with self.subTest(label):
                fx = Fixture(self, chunks=chunks)
                backend = MacLaunchSignature(fx.launcher)
                self.assertIn("on_output", inspect.signature(mac.MacOSContainment.launch).parameters)
                outcome = self.go(fx=fx, transport=fx.transport(backend=backend))  # no live-init-unsupported
                self.assertEqual(self.state(outcome), state)
                self.assertEqual(fx.launcher.killed, state == "refused")
                if state == "refused":
                    self.assertNotIn("message", self.kinds(outcome))

    # --- executable pin, PATH, version ---

    def test_executable_hash_drift_missing_or_symlinked_never_launches(self):
        fx = self.fx
        fx.exe.write_bytes(FAKE_CLAUDE + b"tampered")
        self.refuses("executable-drift")
        fx.exe.unlink()
        self.refuses("executable-unavailable")
        target = fx.tmp / "real-claude"
        target.write_bytes(FAKE_CLAUDE)
        fx.exe.symlink_to(target)
        self.refuses("executable-unavailable")
        fx.policy.claude = "claude"
        self.refuses("executable-unavailable")
        self.assertEqual(fx.launcher.calls, [])

    def test_hash_is_checked_again_at_the_run_launch(self):
        original = self.fx.launcher.launch

        def tamper_after_version(argv, stdin, *, cwd, wall_seconds, max_output_bytes, cancel,
                                 on_output=None, on_start=None):
            result_ = original(argv, stdin, cwd=cwd, wall_seconds=wall_seconds,
                               max_output_bytes=max_output_bytes, cancel=cancel, on_output=on_output,
                               on_start=on_start)
            if argv[1:] == ("--version",):
                self.fx.exe.write_bytes(FAKE_CLAUDE + b"swapped")
            return result_

        self.fx.launcher.launch = tamper_after_version
        self.refuses("executable-drift")
        self.assertEqual(self.fx.launcher.run_calls, [])

    def test_path_shadowing_cannot_replace_the_pinned_executable(self):
        shadow = self.fx.tmp / "shadow"
        shadow.mkdir()
        (shadow / "claude").write_bytes(b"#!/bin/sh\nexit 0\n")
        os.chmod(shadow / "claude", 0o755)
        with mock.patch.dict(os.environ, {"PATH": f"{shadow}{os.pathsep}{os.environ.get('PATH', '')}"}):
            self.assertEqual(self.state(self.go()), "completed")
        for call in self.fx.launcher.calls:
            self.assertEqual(call["argv"][0], str(self.fx.exe))
            self.assertNotEqual(call["argv"][0], str(shadow / "claude"))

    def test_version_drift_is_refused_before_launch_and_init_drift_fails_the_run(self):
        fx = Fixture(self, version_text="2.1.293 (Claude Code)")
        self.refuses("version-drift", fx=fx, transport=fx.transport())
        self.assertEqual(fx.launcher.run_calls, [])
        for text in ("garbage", "2.1.292 extra"):
            with self.subTest(text):
                fx = Fixture(self, version_text=text)
                with self.assertRaises(hc.ClaudeHostError):
                    self.go(fx=fx, transport=fx.transport())
                self.assertEqual(fx.launcher.run_calls, [])
        drifted = [line(init(claude_code_version="2.1.291")), line(result())]
        fx = Fixture(self, chunks=drifted)
        outcome = self.go(fx=fx, transport=fx.transport())
        self.assertEqual(self.state(outcome), "failed")

    # --- quota, cancellation, single attempt ---

    def test_quota_stop_refuses_before_the_session_launch(self):
        controls = {"weekly above stop": reading(weeklyPercent=81),
                    "extra usage": reading(extraUsageEnabled=True),
                    "stale": reading(observedAt="2026-11-01T11:00:00Z"),
                    "missing": False}
        for label, pre in controls.items():
            with self.subTest(label):
                fx = Fixture(self)
                transport = fx.transport(pre=pre) if pre is not False else tc.NativeClaudeTransport(
                    fx.launcher, workdir=fx.tmp, pre_reading=None, quota=("cohort", {
                        "unitsUsed": 0, "cohortWeeklyPercent": 0}), clock=lambda: CLOCK, environ={})
                self.refuses("quota-stop", fx=fx, transport=transport)
                self.assertEqual(fx.launcher.run_calls, [])
                self.assertFalse(transport.run_evidence[0]["quotaProceed"])
        fx = Fixture(self)
        transport = fx.transport(quota=("probe", 3))
        self.refuses("quota-stop", fx=fx, transport=transport)
        self.assertEqual(transport.run_evidence[0]["quotaReason"], "probe-session-cap-reached")
        fx = Fixture(self)
        self.refuses("quota-stop", fx=fx, transport=fx.transport(quota=("cohort", {"unitsUsed": 16,
                                                                                   "cohortWeeklyPercent": 0})))

    def test_invalid_quota_mode_is_refused_at_construction(self):
        for mode in ("free", Posing("cohort", "probe"), Posing("free", "cohort")):
            with self.subTest(mode), self.assertRaises(hc.ClaudeHostError) as cm:
                self.fx.transport(quota=(mode, None))
            self.assertEqual(cm.exception.reason, "invalid-quota")

    def test_cancel_before_launch_starts_nothing(self):
        cancel = threading.Event()
        cancel.set()
        self.refuses("cancelled-before-launch", cancel=cancel)
        self.assertEqual(self.fx.launcher.calls, [])

    def test_cancel_during_the_run_reaches_the_launcher_and_is_interrupted(self):
        cancel = threading.Event()

        def trigger(stop):
            cancel.set()
            stop.wait(2)  # the relay must forward the caller's cancel to the launcher

        fx = Fixture(self, during=trigger)
        outcome = self.go(fx=fx, transport=fx.transport(), cancel=cancel)
        self.assertTrue(fx.launcher.killed)
        self.assertEqual(self.state(outcome), "interrupted")

    def test_launcher_refusal_surfaces_its_reason_and_a_second_attempt_is_refused(self):
        fx = Fixture(self, fail="self-check-allowed")  # the NC-11 F4 check failing inside launch
        transport = fx.transport()
        self.refuses("self-check-allowed", fx=fx, transport=transport)
        fx.launcher.fail = None
        self.refuses("attempt-exhausted", fx=fx, transport=transport)
        self.assertEqual(fx.launcher.run_calls, [])  # no retry, no alternative route

    def test_second_attempt_after_success_is_refused_too(self):
        transport = self.fx.transport()
        self.assertEqual(self.state(self.go(transport=transport)), "completed")
        self.refuses("attempt-exhausted", transport=transport)
        self.assertEqual(len(self.fx.launcher.run_calls), 1)

    def test_tampered_plan_is_refused(self):
        transport = self.fx.transport()
        plan = hc.build_plan(hc.ClaudeRequest(SESSION), b"prompt")
        cancel, limits = threading.Event(), hc.HostLimits()
        for bad_plan, prompt in ((replace(plan, argv=("/bin/sh", *plan.argv[1:])), b"prompt"),
                                 (replace(plan, env_deny=()), b"prompt"),
                                 (plan, b"different prompt")):
            with self.assertRaises(hc.ClaudeHostError) as cm:
                tc.NativeClaudeTransport.run(self.fx.transport(), bad_plan, prompt, limits, cancel)
            self.assertEqual(cm.exception.reason, "invalid-launch-plan")
        self.assertEqual(transport.run_evidence, [])
        self.assertEqual(self.fx.launcher.calls, [])

    # --- one session for each manifest (R2) ---

    def test_a_second_transport_with_the_same_manifest_and_attempt_id_is_refused(self):
        self.assertEqual(self.state(self.go()), "completed")
        self.refuses("attempt-exhausted")  # go() makes a new transport each time
        self.assertEqual(len(self.fx.launcher.run_calls), 1)

    def test_a_manifest_starts_one_session_whatever_the_attempt_id_says(self):
        # maxNativeSessions of the native profile is 1: three attempt ids were three sessions
        manifest, _ = self.fx.manifest()
        self.assertEqual(manifest.data["limits"]["maxNativeSessions"], 1)
        self.assertEqual(self.state(self.go(attempt_id="t008-x-u0")), "completed")
        for attempt in ("t008-x-u1", "t008-x-u2"):
            self.refuses("attempt-exhausted", attempt_id=attempt)
        self.assertEqual((len(self.fx.launcher.run_calls), len(self.fx.claims())), (1, 1))
        # the units of a cohort need a manifest each
        change = [lambda v: v["policy"].update(version="other-v1")]
        self.assertEqual(self.state(self.go(attempt_id="t008-x-u1", manifest_over=change)), "completed")

    def test_a_backend_that_refuses_before_any_process_uses_nothing(self):
        self.refuses("workspace-unsafe", transport=self.fx.transport(backend=FakeLauncher(
            self.fx.policy, self.fx.qualification, self.fx.host_qualification, fail="workspace-unsafe")))
        self.assertEqual(self.fx.claims(), [])
        self.assertEqual(self.state(self.go()), "completed")
        self.assertEqual((len(self.fx.launcher.run_calls), len(self.fx.claims())), (1, 1))

    def test_a_launcher_that_never_asks_for_the_claim_gives_no_result(self):
        original = self.fx.launcher.launch

        def launch(argv, stdin, *, cwd, wall_seconds, max_output_bytes, cancel, on_output=None, on_start=None):
            return original(argv, stdin, cwd=cwd, wall_seconds=wall_seconds, max_output_bytes=max_output_bytes,
                            cancel=cancel, on_output=on_output)
        self.fx.launcher.launch = launch
        self.refuses("invalid-transport-result")

    def test_a_claim_of_an_earlier_process_refuses_whatever_it_holds(self):
        manifest, _ = self.fx.manifest()
        name = canonical({"manifestSha256": manifest.sha256})
        folder = self.fx.run_root / ".claims"
        folder.mkdir(mode=0o700)
        claim = folder / sha256(name).hexdigest()
        for content in (b"", b"cut off by a cra", canonical({"claimedAt": "2099-01-01T00:00:00Z"})):
            claim.write_bytes(content)
            self.refuses("attempt-exhausted")
            self.assertEqual(claim.read_bytes(), content)  # a record: nothing rewrites it
        self.assertEqual(self.fx.launcher.run_calls, [])
        claim.unlink()
        claim.symlink_to(self.fx.tmp / "elsewhere")
        self.refuses("attempt-exhausted")
        self.assertFalse((self.fx.tmp / "elsewhere").exists())

    def test_a_launcher_that_fails_after_the_claim_leaves_it_and_the_next_try_is_refused(self):
        for label, crash in (("domain error", lab.LabError("supervisor-failed")), ("crash", KeyboardInterrupt())):
            with self.subTest(label):
                fx = Fixture(self, crash=crash)
                with self.assertRaises((hc.ClaudeHostError, KeyboardInterrupt)):
                    self.go(fx=fx)
                self.assertEqual((len(fx.launcher.run_calls), len(fx.claims())), (1, 1))
                fx.launcher.crash = None
                self.refuses("attempt-exhausted", fx=fx)
                self.assertEqual(len(fx.launcher.run_calls), 1)

    def test_a_refusal_before_the_launch_leaves_no_claim(self):
        self.refuses("quota-stop", transport=self.fx.transport(pre=reading(weeklyPercent=81)))
        self.refuses("env-deny-present", transport=self.fx.transport(environ={hc.ENV_DENY[0]: "x"}))
        self.fx.exe.write_bytes(FAKE_CLAUDE + b"tampered")
        self.refuses("executable-drift")
        self.assertFalse((self.fx.run_root / ".claims").exists())
        self.fx.exe.write_bytes(FAKE_CLAUDE)
        self.assertEqual(self.state(self.go()), "completed")  # the attempt id was not used up

    def test_an_unsafe_or_unwritable_claims_directory_refuses_and_launches_nothing(self):
        def link(folder):
            (folder.parent / "real").mkdir(mode=0o700)
            folder.symlink_to(folder.parent / "real")

        def shared(folder):
            folder.mkdir()
            folder.chmod(0o755)

        def closed(folder):
            folder.mkdir()
            folder.chmod(0o500)
        cases = {"link": link, "dangling link": lambda f: f.symlink_to(f.parent / "nowhere"),
                 "file": lambda f: f.write_bytes(b""), "mode 0755": shared, "mode 0500": closed,
                 "no run root": lambda f: f.parent.rmdir()}
        for label, prepare in cases.items():
            with self.subTest(label):
                fx = Fixture(self)
                prepare(fx.run_root / ".claims")
                self.refuses("invalid-launch-plan", fx=fx)
                self.assertEqual(fx.launcher.run_calls, [])
                self.assertFalse((fx.run_root / "nowhere").exists())
                if (fx.run_root / "real").exists():
                    self.assertEqual(list((fx.run_root / "real").iterdir()), [])
        fx = Fixture(self)
        with mock.patch.object(tc.os, "geteuid", return_value=os.geteuid() + 1):  # another owner
            self.refuses("invalid-launch-plan", fx=fx)
        self.assertEqual(fx.launcher.run_calls, [])

    def test_a_full_disk_refuses_and_the_attempt_id_is_used_up(self):
        full = OSError(errno.ENOSPC, "No space left on device")
        for label, name in (("write", "write"), ("sync", "_sync")):
            with self.subTest(label):
                fx = Fixture(self)
                owner = tc.os if name == "write" else tc
                with mock.patch.object(owner, name, side_effect=full):
                    self.refuses("invalid-launch-plan", fx=fx)
                self.assertEqual(fx.launcher.run_calls, [])
        # the write failed after the file was made: no code clears it, so the safe answer is "used"
        fx = Fixture(self)
        with mock.patch.object(tc.os, "write", side_effect=full):
            self.refuses("invalid-launch-plan", fx=fx)
        self.refuses("attempt-exhausted", fx=fx)
        self.refuses("attempt-exhausted", fx=fx, attempt_id="attempt-2")

    def test_a_clock_that_goes_back_does_not_bring_an_attempt_back(self):
        self.assertEqual(self.state(self.go()), "completed")
        for moved in (CLOCK - timedelta(days=400), CLOCK + timedelta(days=400)):
            stamp = (moved - timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
            self.refuses("attempt-exhausted", transport=self.fx.transport(
                pre=reading(observedAt=stamp), clock=lambda moved=moved: moved))
        self.assertEqual(len(self.fx.launcher.run_calls), 1)

    def test_at_the_same_moment_one_transport_wins(self):
        rounds, width = 10, 6
        for number in range(rounds):
            transports = [self.fx.transport() for _ in range(width)]
            for index, transport in enumerate(transports):  # one manifest, another attempt id each
                transport.bind_attempt(sha256(b"race-%d" % number).hexdigest(), f"race-{number}-{index}")
            gate, outcomes = threading.Barrier(width), []

            def claim(transport, gate=gate, outcomes=outcomes):
                gate.wait()
                try:
                    transport._claim()
                    outcomes.append("claimed")
                except hc.ClaudeHostError as exc:
                    outcomes.append(exc.reason)
            threads = [threading.Thread(target=claim, args=(t,)) for t in transports]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            self.assertEqual(sorted(outcomes), ["attempt-exhausted"] * (width - 1) + ["claimed"])

    def test_a_cohort_run_without_a_bound_attempt_is_refused(self):
        plan = hc.build_plan(hc.ClaudeRequest(SESSION, model=MODEL), b"prompt")
        with self.assertRaises(hc.ClaudeHostError) as cm:
            self.fx.transport().run(plan, b"prompt", hc.HostLimits(), threading.Event())
        self.assertEqual(cm.exception.reason, "invalid-launch-plan")
        self.assertEqual((self.fx.launcher.calls, self.fx.claims()), ([], []))
        for pair in ((None, "a"), ("a" * 64, None), ("short", "a"), ("a" * 64, "")):
            with self.subTest(pair=pair), self.assertRaises(hc.ClaudeHostError):
                self.fx.transport().bind_attempt(*pair)

    def test_the_claim_names_the_attempt_and_holds_no_path_and_no_secret(self):
        self.go()
        claim, = self.fx.claims()
        manifest, _ = self.fx.manifest()
        raw = claim.read_bytes()
        value = parse_json(raw)
        self.assertEqual(value, {"format": tc.CLAIM_FORMAT, "manifestSha256": manifest.sha256, "attemptId": "attempt-1",
                                 "qualificationSha256": self.fx.qualification.sha256, "claimedAt": "2026-11-01T12:00:00Z"})
        self.assertEqual(raw, canonical(value))
        self.assertNotRegex(raw.decode(), r"(^|\")/|sk-|home|work")
        self.assertEqual((claim.stat().st_mode & 0o777, claim.parent.stat().st_mode & 0o777), (0o600, 0o700))

    def test_the_backend_neither_counts_nor_accepts_the_claims_directory(self):
        self.go()
        backend = MacLaunchSignature(self.fx.launcher)
        self.assertFalse(backend._leftovers())
        with self.assertRaises(lab.LabError) as cm:
            backend._candidate(self.fx.run_root / ".claims", os.getuid())
        self.assertEqual(cm.exception.reason, "workdir-outside-run-root")

    def test_probe_mode_takes_no_claim_because_nc_10_allows_three_sessions_for_an_attempt(self):
        # the T009 runner drives the transport without run_claude, so there is no manifest and no attempt id; it counts
        # the sessions itself
        plan = hc.build_plan(hc.ClaudeRequest(SESSION, model=MODEL), b"prompt")
        for started in range(3):
            run = self.fx.transport(quota=("probe", started)).run(plan, b"prompt", hc.HostLimits(), threading.Event())
            self.assertEqual(run.exit_code, 0)
        self.assertEqual((len(self.fx.launcher.run_calls), (self.fx.run_root / ".claims").exists()), (3, False))
        # a run that has an attempt id takes its claim in this mode too: the mode is no way around the rule
        self.go(transport=self.fx.transport(quota=("probe", 0)))
        self.refuses("attempt-exhausted", transport=self.fx.transport(quota=("probe", 0)))

    # --- the plan is the one of build_plan (R3) and the model is the one of the manifest (T012-07) ---

    def test_any_argument_that_build_plan_did_not_make_is_refused(self):
        plan = hc.build_plan(hc.ClaudeRequest(SESSION, model=MODEL), b"prompt")
        forged = hc.ClaudeRequest(SESSION, model=MODEL)
        object.__setattr__(forged, "allowed_tools", ("Bash",))
        argv = plan.argv
        cases = {"permissions skipped": replace(plan, argv=(*argv, "--dangerously-skip-permissions")),
                 "settings read": replace(plan, argv=(*argv, "--setting-sources", "user")),
                 "no plan mode": replace(plan, argv=tuple("acceptEdits" if a == "plan" else a for a in argv)),
                 "tool added": replace(plan, argv=tuple("Bash,Read" if a == "Read" else a for a in argv)),
                 "deny list shorter": replace(plan, argv=tuple(a.replace("Bash,", "") for a in argv)),
                 "argument removed": replace(plan, argv=tuple(a for a in argv if a != "--strict-mcp-config")),
                 "order": replace(plan, argv=(*argv[:-2], argv[-1], argv[-2])),
                 "other request": replace(plan, request=hc.ClaudeRequest(SESSION, model="opus")),
                 "no request": replace(plan, request=None),
                 "request changed after its checks": hc.build_plan(forged, b"prompt"),
                 "environment": replace(plan, env_allow=("HOME", "PATH", "ANTHROPIC_API_KEY"))}
        for label, bad in cases.items():
            for quota in (("cohort", {"unitsUsed": 0, "cohortWeeklyPercent": 0}), ("probe", 0)):
                with self.subTest(label, mode=quota[0]):
                    transport = self.fx.transport(quota=quota)
                    transport.bind_attempt("a" * 64, "attempt-1")
                    with self.assertRaises(hc.ClaudeHostError) as cm:
                        transport.run(bad, b"prompt", hc.HostLimits(), threading.Event())
                    self.assertEqual(cm.exception.reason, "invalid-launch-plan")
        self.assertEqual((self.fx.launcher.calls, self.fx.claims()), ([], []))

    def test_a_mode_or_a_tool_that_only_compares_as_an_allowed_one_never_reaches_the_launcher(self):
        # F3, on the way of a real session: the launcher received ``--tools Agent --allowedTools Agent``
        for change in (dict(permission_mode=Posing("bypassPermissions", "plan")),
                       dict(allowed_tools=(Posing("Agent", "Read"),))):
            with self.subTest(change), self.assertRaises(hc.ClaudeHostError) as cm:
                self.go(request=hc.ClaudeRequest(SESSION, model=MODEL, **change))
            self.assertEqual(cm.exception.reason, "permission-refused")
        self.assertEqual((self.fx.launcher.calls, self.fx.claims()), ([], []))

    def test_limits_that_were_not_checked_never_reach_the_launcher(self):
        # the T009 runner calls ``run`` without ``run_claude``, so the transport checks them too
        class Unchecked(hc.HostLimits):
            def __post_init__(self):
                pass
        changed = hc.HostLimits()
        object.__setattr__(changed, "wall_seconds", 99_999)
        plan = hc.build_plan(hc.ClaudeRequest(SESSION, model=MODEL), b"prompt")
        for limits in (Unchecked(99_999), changed):
            with self.assertRaises(hc.ClaudeHostError) as cm:
                self.fx.transport(quota=("probe", 0)).run(plan, b"prompt", limits, threading.Event())
            self.assertEqual(cm.exception.reason, "invalid-launch-plan")
        self.assertEqual(self.fx.launcher.calls, [])

    def test_the_session_must_ask_for_the_model_of_its_manifest(self):
        for label, model, over in (("none", None, ()), ("another", "opus", ()), ("its resolved id", MODEL_ID, ()),
                                   ("manifest without one", MODEL, [lambda v: v["host"]["requested"].update(model=None)]),
                                   ("both without one", None, [lambda v: v["host"]["requested"].update(model=None)])):
            with self.subTest(label):
                self.refuses("invalid-model", request=hc.ClaudeRequest(SESSION, model=model), manifest_over=over)
        self.assertEqual((self.fx.launcher.calls, self.fx.claims()), ([], []))

    def test_a_forged_manifest_view_starts_no_session(self):
        # F1: ``opus`` was launched under the hash of a manifest that names ``haiku``
        honest, context = self.fx.manifest()

        def go(view):
            with self.assertRaises(hc.ClaudeHostError) as cm:
                hc.run_claude(view, context, transport=self.fx.transport(),
                              request=hc.ClaudeRequest(SESSION, model="opus"), compatibility=WINDOW,
                              attempt_id="attempt-1", inventory=make_inventory(), now=NOW, retention_seconds=60,
                              qualification=self.fx.host_qualification)
            return cm.exception.reason
        self.assertEqual(go(honest), "invalid-model")
        data = honest.to_dict()
        for label, model in (("another text", "opus"), ("compares as another", Posing(MODEL, "opus"))):
            data["host"]["requested"]["model"] = model
            for way, view in forged_views(honest, data).items():
                with self.subTest(label, way=way):
                    self.assertEqual(go(view), "invalid-host-request")

        class Any(str):
            def __eq__(self, other):
                return True
            __hash__ = str.__hash__
        data["host"]["requested"]["model"] = Any(MODEL)
        view, _ = self.fx.manifest()
        object.__setattr__(view, "data", freeze(data))
        self.assertEqual(go(view), "invalid-model")  # it compares as the bytes too, and the bytes decide
        self.assertEqual((self.fx.launcher.calls, self.fx.claims()), ([], []))

    def test_the_containment_check_reads_the_bytes_of_the_manifest(self):
        # Called by itself it accepted a view that says the right hashes under the bytes of another manifest
        good, _ = self.fx.manifest()
        transport = self.fx.transport()
        transport.verify_containment(good, self.fx.host_qualification, NOW)
        other, _ = self.fx.manifest([lambda value: value["host"].update(executableSha256="0" * 64)])
        for way, view in ({"honest": other} | forged_views(other, good.to_dict())).items():
            with self.subTest(way):
                with self.assertRaises(hc.ClaudeHostError) as cm:
                    transport.verify_containment(view, self.fx.host_qualification, NOW)
                self.assertEqual(cm.exception.reason, "executable-mismatch" if way == "honest" else "invalid-host-request")

    def test_a_manifest_that_asks_for_an_effort_is_refused_because_no_plan_sends_one(self):
        for effort in ("low", "high"):
            self.refuses("invalid-host-request", manifest_over=[
                lambda v, effort=effort: v["host"]["requested"].update(effort=effort)])
        self.assertEqual((self.fx.launcher.calls, self.fx.claims()), ([], []))
        self.assertNotIn("effort", " ".join(hc.build_plan(hc.ClaudeRequest(SESSION, model=MODEL), b"p").argv))

    def test_a_resource_stop_is_named_in_the_result(self):
        for limit in ("cpu", "memory"):
            with self.subTest(limit):
                fx = Fixture(self, chunks=[good_chunks()[0]])
                original = fx.launcher.launch

                def launch(argv, stdin, *, cwd, wall_seconds, max_output_bytes, cancel, on_output=None,
                           on_start=None, limit=limit, original=original):
                    run = original(argv, stdin, cwd=cwd, wall_seconds=wall_seconds, max_output_bytes=max_output_bytes,
                                   cancel=cancel, on_output=on_output, on_start=on_start)
                    if argv[1:] == ("--version",):
                        return run
                    return mac.ContainedHostRun(run.stdout, None, limit_exceeded=limit)

                fx.launcher.launch = launch
                outcome = self.go(fx=fx)
                self.assertEqual((outcome.limit_exceeded, outcome.to_dict()["limitExceeded"]), (limit, limit))
                self.assertNotEqual(self.state(outcome), "completed")

    def test_module_starts_no_process_itself(self):
        source = Path(tc.__file__).read_text()
        for forbidden in ("subprocess", "Popen", "os.exec", "os.system", "os.spawn"):
            self.assertNotIn(forbidden, source)


if __name__ == "__main__":
    unittest.main()
