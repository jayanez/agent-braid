# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-086 T017: the owner-run bounded driver of native attempts for the H1 measurement (REQ-011 / SC-012).

Everything here uses fakes: a fake backend, a fake unit runner standing in for ``run_native_unit``, fake quota
readings, a fake terminal and a fake git. No native session, model, quota reading or network access happens, and
nothing here measures H1 on real records.
"""
from __future__ import annotations

import contextlib
from datetime import datetime, timedelta, timezone
import inspect
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import pwd
import subprocess
import tempfile
import types
import unittest
from unittest import mock

from agent_braid import harness_hosts as hh
from agent_braid import harness_hosts_native as hn
from agent_braid import harness_host_claude as hc
from agent_braid import harness_observation as obs
from agent_braid.harness_evaluation import REGISTRATION_FORMAT, REPORT_FORMAT
from agent_braid.system_one import canonical
from scripts import har_otel_capture as capture
from scripts import har_otel_h1 as h1
from scripts import har_otel_h1_run as drv
from scripts import har_t008_reading_answer as answers
from tests import spec065_records
from tests import test_har_t009_attempt as t9tests
from tests.test_harness_observation import make_inventory

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE_DIR = ROOT / "specs" / "086-harness-otel-telemetry" / "evidence"
EVIDENCE = EVIDENCE_DIR / "t017-driver.json"
COMMIT = "ab" * 20
NOW = datetime(2026, 12, 14, 9, 0, 0, tzinfo=timezone.utc)
EXPIRES = int(NOW.timestamp()) + 10**7
ISSUANCE_RAW = b'{"synthetic": "issuance"}'
ISSUANCE_ID = drv.issuance_id(ISSUANCE_RAW)


class Clock:
    """Strictly advancing fake clock: every call is one second later."""

    def __init__(self):
        self.value = NOW.timestamp()

    def __call__(self):
        self.value += 1
        return datetime.fromtimestamp(self.value, timezone.utc)


def observation(clock, weekly=1):
    stamp = int(clock().timestamp())
    return hh.QuotaObservation("claude", stamp, "max", "subscription", 5, stamp + 3600, weekly, stamp + 86400, False)


class Fake:
    """One synthetic driver environment: fake terminal, git, backend, unit runner and readings."""

    def __init__(self, base: Path, *, attempts=20, terminals=None, weekly_per_read=0, yes=None, tty=True,
                 dirty=False, stop_at=None, raise_at=None, commit_pin=None):
        self.base = Path(tempfile.mkdtemp(dir=base))
        base = self.base
        self.clock = Clock()
        self.launched, self.closed, self.readings, self.cleaned = [], [], [], []
        self.terminals = terminals or {}
        self.stop_at, self.raise_at = stop_at, raise_at
        self.weekly = 1
        self.weekly_per_read = weekly_per_read
        self.attempts = attempts
        self.yes = yes if yes is not None else drv.expected_yes(attempts, COMMIT, ISSUANCE_ID)
        self.tty, self.dirty = tty, dirty
        self.tty_opened = 0
        self.reader_calls = []
        self.provenance = []
        self.run_root = base / "run"
        self.run_root.mkdir(mode=0o700)
        self.lab = base / "lab"
        self.scratch = base / "scratch"
        self.scratch.mkdir(mode=0o700)
        self.args = drv.parser().parse_args([
            "--attempt", "h1-test", "--operator-account", "operator", "--claude", "/x/claude", "--interpreter", "/x/py",
            "--interpreter-root", "/x", "--config-dir", str(base / "cfg"), "--run-root", str(self.run_root),
            "--arena-parent", str(base / "arena"), "--out-dir", str(base / "out"), "--lab-root", str(self.lab),
            "--scratch-root", str(self.scratch), "--attempts", str(attempts)]
            + (["--commit", commit_pin] if commit_pin else []))

    # seams ----------------------------------------------------------------------------------------------------

    def git(self, *args):
        if args[0] == "status":
            return " M file\n" if self.dirty else ""
        return COMMIT + "\n"

    def open_tty(self):
        self.tty_opened += 1
        if not self.tty:
            raise OSError("no terminal")
        return io.StringIO(self.yes + "\n")

    def trusted(self, args):
        issued = hn.IssuedRecords(b"c", "a" * 64, b"h", "b" * 64, "e" * 64, EXPIRES)
        return issued, ISSUANCE_RAW, types.SimpleNamespace(claude_sha256="c" * 64), {}, hh.D2Caps("0" * 64)

    def preflight(self, args, system):
        return {"verdict": "ready", "failed": [], "observed": {"environmentSha256": "e" * 64,
                                                                    "session": {"kind": "Background"}}}

    def route_of(self, args):
        """The reading route check, synthetic here (the real one has its own tests)."""
        self.route_calls = getattr(self, "route_calls", 0) + 1
        return {"dropOwnerOk": True}

    def reader_of(self, args, say, clock):
        """The reading source of the run: a callable with ``provenance``, as ``DropReader`` is."""
        self.reader_calls.append(args.operator_account)
        fake = self

        class Reader:
            provenance = fake.provenance

            def __call__(self, role):
                fake.provenance.append({"seq": len(fake.provenance) + 1, "role": role,
                                        "source": "desktop-usage-api-agent-read", "observedAt": "x"})
                return fake.read(role)
        return Reader()

    def read(self, role):
        self.readings.append(role)
        if self.weekly_per_read:
            self.weekly += self.weekly_per_read
        stamp = int(self.clock().timestamp())
        return hh.QuotaObservation("claude", stamp, "max", "subscription", 5, stamp + 3600, self.weekly,
                                   stamp + 86400, False)

    def backend_factory(self, policy, **kwargs):
        fake = types.SimpleNamespace(qualification=types.SimpleNamespace(sha256="1" * 64),
                                     host_qualification=types.SimpleNamespace(sha256="2" * 64))
        fake.close = lambda: self.closed.append(True)
        return fake

    def workdirs(self, run_root):
        made = []

        def make():
            path = Path(tempfile.mkdtemp(prefix="work-", dir=run_root))
            made.append(path)
            return path

        def cleanup():
            self.cleaned.append(True)
            for path in made:
                os.rmdir(path)
        return make, cleanup

    def run_unit(self, *, run, manifest, attempt_id, on_launch, read_after, **kwargs):
        index = len(self.launched) + 1
        if self.stop_at == index:
            raise hh.HostGateError("weekly-stop")  # the quota gate refuses before anything launches
        on_launch()
        self.launched.append(attempt_id)
        if self.raise_at == index:
            raise hc.ClaudeHostError("host-failed")  # launched, then failed
        terminal = self.terminals.get(index, "completed")
        events = [{"seq": 0, "kind": "start"}, {"seq": 1, "kind": "message", "text": "assistant text"},
                  {"seq": 2, "kind": "terminal", "state": terminal}]
        record = obs.observe(events, manifest_sha256=manifest.sha256, attempt_id=attempt_id, source="host",
                             inventory=make_inventory(), now=int(self.clock().timestamp()), retention_seconds=60)
        read_after()
        result = hc.ClaudeHostResult(record, "native", "s", None, None, 0, False, False, True, False)
        return hn.UnitOutcome(types.SimpleNamespace(completed=terminal == "completed", breach=None), result)

    def start(self):
        with contextlib.redirect_stderr(io.StringIO()):  # the yes-line prompt goes to stderr
            return self._start()

    def _start(self):
        return drv.run_driver(
            self.args, None, say=lambda line: None, clock=self.clock, git=self.git, open_tty=self.open_tty,
            preflight=self.preflight, trusted=self.trusted, reader_of=self.reader_of, route_of=self.route_of,
            backend_factory=self.backend_factory,
            run_unit=self.run_unit, make_run=lambda *a: types.SimpleNamespace(stopped=None),
            workdirs=self.workdirs, inventory_of=lambda config: [], probe_runner_of=lambda **kw: None)


class Base(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        os.chmod(self.base, 0o700)

    def fake(self, **kwargs) -> Fake:
        return Fake(self.base, **kwargs)

    def refusal(self, fake: Fake, *reasons: str):
        with self.assertRaises(drv.Refused) as ctx:
            fake.start()
        self.assertEqual(ctx.exception.reasons, list(reasons))
        self.assertEqual(fake.launched, [])
        self.assertFalse(fake.lab.exists())  # a refusal creates nothing
        self.assertEqual(os.listdir(fake.run_root), [])


class RefusalTests(Base):
    def test_no_terminal(self):
        self.refusal(self.fake(tty=False), "no-terminal")

    def test_wrong_yes_line(self):
        for wrong in ("", "yes", "yes har-otel-h1 run 19 " + COMMIT[:12] + " " + ISSUANCE_ID,
                      drv.expected_yes(20, "0" * 40, ISSUANCE_ID), drv.expected_yes(20, COMMIT, "0" * 12),
                      drv.expected_yes(20, COMMIT, ISSUANCE_ID) + " "):
            with self.subTest(wrong=wrong):
                self.refusal(self.fake(yes=wrong), "no-yes-line")

    def test_dirty_checkout(self):
        self.refusal(self.fake(dirty=True), "checkout-not-clean")

    def test_count_over_max_and_invalid(self):
        self.refusal(self.fake(attempts=drv.MAX_ATTEMPTS + 1), "attempts-over-max")
        self.refusal(self.fake(attempts=0), "attempts-invalid")
        self.assertEqual(drv.check_attempts(drv.MAX_ATTEMPTS), 25)
        self.assertEqual(drv.parser().parse_args([
            "--attempt", "abc", "--operator-account", "o", "--claude", "/c", "--interpreter", "/i",
            "--interpreter-root", "/r", "--config-dir", "/f", "--run-root", "/u", "--arena-parent", "/a",
            "--out-dir", "/o", "--lab-root", "/l"]).attempts, 20)

    def test_missing_and_drifted_issuance(self):
        fake = self.fake()
        fake.args.issuance = str(self.base / "no-such-issuance.json")
        with self.assertRaises(drv.Refused) as ctx:
            drv.run_driver(fake.args, None, git=fake.git, open_tty=fake.open_tty, preflight=fake.preflight)
        self.assertEqual(ctx.exception.reasons, ["issuance-missing"])
        present = self.base / "issuance.json"
        present.write_bytes(ISSUANCE_RAW)
        fake.args.issuance, fake.args.issuance_sha256 = str(present), "0" * 64
        with self.assertRaises(drv.Refused) as ctx:
            drv.run_driver(fake.args, None, git=fake.git, open_tty=fake.open_tty, preflight=fake.preflight)
        self.assertEqual(ctx.exception.reasons, ["issuance-drift"])

    def test_expiring_qualification_and_lab_root(self):
        fake = self.fake()
        fake.trusted = lambda args: (hn.IssuedRecords(b"c", "a" * 64, b"h", "b" * 64, "e" * 64, int(NOW.timestamp())),
                                     ISSUANCE_RAW, None, {}, hh.D2Caps("0" * 64))
        self.refusal(fake, "qualification-expiring")
        occupied = self.fake()
        occupied.lab.mkdir()
        (occupied.lab / "x").write_text("x")
        with self.assertRaises(drv.Refused) as ctx:
            occupied.start()
        self.assertEqual(ctx.exception.reasons, ["lab-root-not-empty"])
        inside = self.fake()
        inside.args.lab_root = ROOT / "lab-inside"
        with self.assertRaises(drv.Refused) as ctx:
            inside.start()
        self.assertEqual(ctx.exception.reasons, ["lab-root-inside-checkout"])

    def test_failed_preflight_and_environment_drift(self):
        fake = self.fake()
        fake.preflight = lambda args, system: {"verdict": "refused", "failed": ["user-is-dedicated-account"], "observed": {}}
        self.refusal(fake, "user-is-dedicated-account")
        drift = self.fake()
        drift.preflight = lambda args, system: {"verdict": "ready", "failed": [],
                                                "observed": {"environmentSha256": "0" * 64}}
        self.refusal(drift, "environment-drift")

    def test_dry_run_runs_nothing_and_asks_nothing(self):
        fake = self.fake(tty=False)
        fake.args.dry_run = True
        result = fake.start()
        self.assertEqual((result["verdict"], result["cashEur"], result["issuanceId"]), ("dry-run-ready", 0, ISSUANCE_ID))
        self.assertEqual((fake.launched, fake.readings, fake.cleaned), ([], [], []))
        self.assertFalse(fake.lab.exists())

    def test_main_prints_refusal_without_values(self):
        stdout = io.StringIO()
        fake = self.fake(dirty=True)
        with contextlib.redirect_stdout(stdout):
            code = drv.main(["--attempt", "h1-test", "--operator-account", "o", "--claude", "/c", "--interpreter", "/i",
                             "--interpreter-root", "/r", "--config-dir", "/f", "--run-root", "/u", "--arena-parent", "/a",
                             "--out-dir", "/o", "--lab-root", str(fake.lab), "--attempts", "26"],
                            git=fake.git, trusted=fake.trusted, preflight=fake.preflight)
        self.assertEqual(code, 2)
        printed = json.loads(stdout.getvalue())
        self.assertEqual((printed["reasons"], printed["nativeRun"], printed["executionAuthorization"]),
                         (["attempts-over-max"], False, False))


class RunTests(Base):
    def run_ok(self, **kwargs):
        fake = self.fake(**kwargs)
        result = fake.start()
        return fake, result

    def test_records_are_accepted_by_the_capture_with_the_expected_bound_count(self):
        fake, result = self.run_ok(attempts=20)
        self.assertEqual(result["verdict"], "h1-run-finished")
        self.assertEqual((result["started"], len(fake.launched)), (20, 20))
        check = result["selfCheck"]
        self.assertEqual((check["accepted"], check["boundAttempts"], check["unboundAttempts"],
                          check["reportsWithoutRegistration"], check["refused"]), (True, 20, 0, 0, {}))
        self.assertEqual(check["records"], {"journal-end": 20, "journal-start": 20, "observation": 20,
                                            "registration": 1, "report": 1})
        out = self.base / "redacted"
        manifest = capture.capture(fake.lab, out)
        self.assertEqual(manifest["boundAttempts"], 20)
        records = capture.read_records(out)  # strict: allowlisted shape and record hashes
        ends = [r for r in records if r["kind"] == "journal-end"]
        self.assertEqual({r["fields"]["state"] for r in ends}, {"completed"})
        measured = h1.run_records(out)["measurement"]  # the registered measurement reads the same records
        self.assertNotIn("reason", measured)
        self.assertIs(measured["executionAuthorization"], False)

    def test_journals_observations_registration_and_report_on_disk(self):
        fake, result = self.run_ok(attempts=12)
        self.assertEqual(sorted(p.name for p in (fake.lab / "journals").iterdir()), ["segment-01", "segment-02"])
        self.assertEqual(len(list((fake.lab / "observations").iterdir())), 12)
        registration = json.loads((fake.lab / "registrations" / "registration.json").read_bytes())
        self.assertEqual((registration["format"], registration["cohort"], sorted(registration["arms"])),
                         (REGISTRATION_FORMAT, "native", ["A", "C"]))
        self.assertIs(registration["executionAuthorization"], False)
        self.assertNotEqual(registration["arms"]["A"]["candidateSha256"], registration["arms"]["C"]["candidateSha256"])
        report = json.loads((fake.lab / "reports" / "evaluation.json").read_bytes())
        self.assertEqual(report["format"], REPORT_FORMAT)
        self.assertEqual([r["attemptId"] for r in report["rows"]], [f"h1-test-{i:02d}" for i in range(1, 13)])
        self.assertEqual({(r["arm"], r["outcome"]) for r in report["rows"]}, {("C", "ungraded")})
        self.assertEqual(oct(os.stat(fake.lab).st_mode & 0o777), oct(0o700))
        self.assertEqual(fake.readings.count("BASELINE of segment 1 (before its first attempt)"), 1)
        self.assertEqual(len([r for r in fake.readings if r.startswith("BASELINE")]), 2)

    def test_not_completed_attempt_is_a_row_and_a_bound_attempt(self):
        fake, result = self.run_ok(attempts=3, terminals={2: "failed"})
        report = json.loads((fake.lab / "reports" / "evaluation.json").read_bytes())
        self.assertEqual([r["outcome"] for r in report["rows"]], ["ungraded", "not-completed", "ungraded"])
        self.assertEqual(result["selfCheck"]["boundAttempts"], 3)

    def test_quota_stop_keeps_what_ran_and_pads_not_attempted(self):
        fake = self.fake(attempts=5, stop_at=3)
        result = fake.start()
        self.assertEqual((result["verdict"], result["stopped"], result["started"]), ("h1-run-stopped", "weekly-stop", 2))
        report = json.loads((fake.lab / "reports" / "evaluation.json").read_bytes())
        self.assertEqual([r["outcome"] for r in report["rows"]],
                         ["ungraded", "ungraded", "not-attempted", "not-attempted", "not-attempted"])
        self.assertEqual(result["selfCheck"]["boundAttempts"], 2)  # fewer than 20 is inconclusive, never a pass

    def test_host_failure_after_launch_is_reconciled_not_completed(self):
        fake = self.fake(attempts=4, raise_at=2)
        result = fake.start()
        self.assertEqual((result["verdict"], result["stopped"], result["started"]), ("h1-run-stopped", "host-failed", 2))
        report = json.loads((fake.lab / "reports" / "evaluation.json").read_bytes())
        self.assertEqual([r["outcome"] for r in report["rows"]][:2], ["ungraded", "not-completed"])
        ends = [r for r in capture.read_records(self._capture(fake)) if r["kind"] == "journal-end"]
        self.assertEqual(sorted(r["fields"]["endKind"] for r in ends), ["reconciled", "terminal"])

    def test_run_weekly_cap_stops_across_segments(self):
        fake = self.fake(attempts=25, weekly_per_read=1)
        result = fake.start()
        self.assertEqual((result["verdict"], result["stopped"]), ("h1-run-stopped", "run-weekly-cap-reached"))
        self.assertLess(result["started"], 25)

    def test_cash_is_zero_and_nothing_is_authorized(self):
        fake, result = self.run_ok(attempts=2)
        self.assertEqual(result["cashEur"], 0)
        self.assertIs(result["executionAuthorization"], False)
        self.assertIn("python3 scripts/har_otel_capture.py --lab-root", result["next"]["capture"])
        self.assertEqual(result["next"]["measure"], f"python3 scripts/har_otel_h1.py --records {fake.lab}-redacted")
        self.assertTrue(any("not run by this driver" in n for n in result["notes"]))

    def test_teardown_leaves_no_residue(self):
        fake, result = self.run_ok(attempts=4)
        self.assertEqual((fake.closed, fake.cleaned), ([True], [True]))
        self.assertEqual(os.listdir(fake.run_root), [])
        self.assertEqual(os.listdir(fake.scratch), [])  # the capture self-check removed its own directory
        self.assertEqual(sorted(p.name for p in fake.lab.iterdir()),
                         ["journals", "observations", "registrations", "reports"])
        stopped = self.fake(attempts=2, stop_at=1)
        stopped.start()
        self.assertEqual((stopped.closed, stopped.cleaned, os.listdir(stopped.run_root)), ([True], [True], []))

    def test_interrupt_still_cleans_and_records(self):
        fake = self.fake(attempts=4)

        def interrupted(**kwargs):
            if len(fake.launched) == 1:
                raise KeyboardInterrupt
            return Fake.run_unit(fake, **kwargs)
        fake.run_unit = interrupted
        with self.assertRaises(KeyboardInterrupt):
            fake.start()
        self.assertEqual((fake.closed, fake.cleaned, os.listdir(fake.run_root)), ([True], [True], []))
        self.assertTrue((fake.lab / "reports" / "evaluation.json").exists())

    def _capture(self, fake: Fake) -> Path:
        out = self.base / "captured"
        capture.capture(fake.lab, out)
        return out


class ControlTests(Base):
    def test_mutation_control_unbound_without_the_report_rows(self):
        """Control: without per-attempt ids on the report rows the same journals are unbound."""
        fake = self.fake(attempts=3)
        fake.start()
        path = fake.lab / "reports" / "evaluation.json"
        report = json.loads(path.read_bytes())
        for row in report["rows"]:
            row["attemptId"] = None
            row["outcome"] = "not-attempted"
        path.write_bytes(canonical(report))
        manifest = capture.capture(fake.lab, self.base / "unbound")
        self.assertEqual((manifest["boundAttempts"], manifest["unboundAttempts"]), (0, 3))

    def test_fake_has_no_real_backend(self):
        """The driver reaches the SPEC-065 backend only through its factory and the public wiring entry points."""
        source = (ROOT / "scripts" / "har_otel_h1_run.py").read_text()
        for private in ("mac._", "_mac._probe", "hn._", "harness_transport_claude", "harness_quota."):
            self.assertNotIn(private, source.replace("harness_quota.COHORT_MAX_WEEKLY", ""))
        self.assertIn("hn.run_native_unit", source)

    def test_pinned_files_are_not_touched(self):
        names = ("harness_containment_macos.py", "harness_lab.py", "harness_host_claude.py",
                 "harness_transport_claude.py", "harness_quota.py", "harness_manifest.py", "harness_context.py",
                 "harness_observation.py", "system_one.py")
        done = subprocess.run(["git", "-C", str(ROOT), "diff", "--name-only", "HEAD", "--", "agent_braid"],
                              capture_output=True, text=True)
        self.assertFalse([n for n in done.stdout.split() if Path(n).name in names])


def _boom(*args):
    raise AssertionError("git must not run on an installed code copy")


class PinnedCommitTests(Base):
    """B3: the installed code copy has no ``.git``; the root launcher's pinned commit is attested by the install chain."""

    def copy(self, commit=COMMIT, name=None) -> Path:
        root = self.base / (name or f"repo-{commit[:7]}")
        root.mkdir()
        return root

    def test_pinned_commit_on_an_installed_copy_needs_no_git(self):
        self.assertEqual(drv.checkout(git=_boom, pinned=COMMIT, root=self.copy()), COMMIT)

    def test_pinned_commit_refusals(self):
        root = self.copy()
        for bad in (COMMIT[:39], COMMIT.upper(), COMMIT + "0", "g" * 40, ""):
            with self.subTest(bad=bad), self.assertRaises(drv.Refused) as ctx:
                drv.checkout(git=_boom, pinned=bad, root=root)
            self.assertEqual(ctx.exception.reasons, ["commit-pin-invalid"])
        with self.assertRaises(drv.Refused) as ctx:
            drv.checkout(git=_boom, pinned=COMMIT, root=self.copy(name="repo-0000000"))
        self.assertEqual(ctx.exception.reasons, ["commit-pin-mismatch"])
        with_git = self.base / f"repo-{('cd' * 20)[:7]}"
        with_git.mkdir()
        (with_git / ".git").mkdir()
        with self.assertRaises(drv.Refused) as ctx:
            drv.checkout(git=_boom, pinned="cd" * 20, root=with_git)
        self.assertEqual(ctx.exception.reasons, ["commit-pin-on-checkout"])
        link = self.base / f"repo-{COMMIT[:7]}-link"
        target = self.base / "target"
        target.mkdir()
        link.symlink_to(target)
        with self.assertRaises(drv.Refused) as ctx:
            drv.checkout(git=_boom, pinned=COMMIT, root=link)
        self.assertEqual(ctx.exception.reasons, ["commit-pin-on-checkout"])

    def test_without_a_pin_the_git_path_is_unchanged(self):
        calls = []
        self.assertEqual(drv.checkout(git=lambda *a: calls.append(a) or (COMMIT + "\n" if a[0] != "status" else "")),
                         COMMIT)
        self.assertEqual([c[0] for c in calls], ["status", "rev-parse"])

    def test_summary_and_yes_line_carry_the_pinned_commit(self):
        fake = self.fake(attempts=2, commit_pin=COMMIT)
        fake.git = _boom
        with mock.patch.object(drv, "ROOT", self.copy()):
            result = fake.start()
        self.assertEqual(result["commit"], COMMIT)
        self.assertEqual(fake.tty_opened, 1)
        wrong = self.fake(attempts=2, commit_pin=COMMIT, yes=drv.expected_yes(2, "0" * 40, ISSUANCE_ID))
        wrong.git = _boom
        with mock.patch.object(drv, "ROOT", self.base / f"repo-{COMMIT[:7]}"):
            self.refusal(wrong, "no-yes-line")

    def test_the_parser_takes_the_pin(self):
        self.assertEqual(self.fake(commit_pin=COMMIT).args.commit, COMMIT)
        self.assertIsNone(self.fake().args.commit)


class SupervisorTests(Base):
    """B2: the real SPEC-065 pre-flight refuses a driver that is not started isolated, through ``run_driver``."""

    def test_preflight_supervisor_refusal_reaches_the_owner(self):
        machine = t9tests.good_machine()
        machine.isolated = False
        fake = self.fake()
        fake.preflight = lambda args, system: drv.t9.preflight(t9tests.arguments(), machine)
        with mock.patch.object(drv.t9, "ROOT", Path(t9tests.REPO)):
            self.refusal(fake, "supervisor-isolated-no-bytecode")
            machine.isolated, machine.no_bytecode = True, False
            self.refusal(fake, "supervisor-isolated-no-bytecode")
            machine.no_bytecode = True
            self.refusal(fake, "environment-drift")  # control: with -B -I the pre-flight is ready


class ReadingTests(Base):
    """B4: the usage readings of the run are agent-read; the owner types only the yes line."""

    def test_owner_types_only_the_yes_line(self):
        fake = self.fake(attempts=2)
        result = fake.start()
        self.assertEqual(fake.tty_opened, 1)
        self.assertNotIn("ask", inspect.signature(drv.run_driver).parameters)
        self.assertNotIn("UsageCardReader", (ROOT / "scripts" / "har_otel_h1_run.py").read_text())
        provenance = result["readingProvenance"]
        self.assertEqual(provenance["source"], "desktop-usage-api-agent-read")
        self.assertEqual(provenance["decision"], {"path": drv.READING_DECISION, "sha256": drv.READING_DECISION_SHA256})
        self.assertEqual([r["role"] for r in provenance["readings"]], fake.readings)
        self.assertEqual((result["environmentSha256"], result["sessionKind"]), ("e" * 64, "Background"))

    def test_dry_run_shows_the_environment_and_the_session_kind_and_reads_nothing(self):
        fake = self.fake(tty=False)
        fake.args.dry_run = True
        result = fake.start()
        self.assertEqual((result["environmentSha256"], result["sessionKind"], result["commit"]),
                         ("e" * 64, "Background", COMMIT))
        self.assertEqual((fake.tty_opened, fake.reader_calls, fake.readings), (0, [], []))

    def test_readings_through_a_real_drop_reader(self):
        fake = self.fake(attempts=2)
        drop, requests = self.base / "drop", self.base / "requests"
        for path in (drop, requests):
            path.mkdir(mode=0o755)
            os.chmod(path, 0o755)
        fake.args.operator_account = pwd.getpwuid(os.getuid()).pw_name
        fake.args.reading_drop, fake.args.reading_requests = str(drop), str(requests)

        def instant(now, seconds):
            return (now + timedelta(seconds=seconds)).strftime("%Y-%m-%dT%H:%M:%S.000Z")

        def sleep(_):  # the orchestrator answers the pending request
            seq = json.loads((requests / "request.json").read_text())["seq"]
            now = fake.clock()
            usage = {"plan": {"status": "ok", "plan": "Max", "windows": [
                {"label": answers.FIVE_HOUR, "percentUsed": 5, "resetsAt": instant(now, 3600)},
                {"label": answers.WEEKLY, "percentUsed": 1, "resetsAt": instant(now, 86400)}],
                "extraUsage": {"enabled": False}}}
            answers.write_answer(drop, answers.build_answer(usage, seq, now))

        fake.reader_of = lambda args, say, clock: drv.drop_reader(args, say, clock, sleep=sleep)
        result = fake.start()
        self.assertEqual((result["verdict"], result["started"]), ("h1-run-finished", 2))
        readings = result["readingProvenance"]["readings"]
        self.assertEqual([r["seq"] for r in readings], list(range(1, len(readings) + 1)))
        self.assertEqual(len(readings), 4)  # a baseline, the first before and after, the second after
        self.assertEqual({r["source"] for r in readings}, {"desktop-usage-api-agent-read"})
        self.assertIsInstance(drv.drop_reader(fake.args, print, fake.clock), drv.t14.DropReader)

    def test_reading_decision_missing_drift_invalid_refuse_before_the_yes_line(self):
        record = json.loads((ROOT / drv.READING_DECISION).read_bytes())
        cases = []
        with mock.patch.object(drv, "READING_DECISION", str(self.base / "absent.json")):
            cases.append(("reading-decision-missing", self.fake()))
            self.refusal(cases[-1][1], "reading-decision-missing")
        with mock.patch.object(drv, "READING_DECISION_SHA256", "0" * 64):
            cases.append(("reading-decision-drift", self.fake()))
            self.refusal(cases[-1][1], "reading-decision-drift")
        for change in ({"recordVersion": "spec086-owner-readings-v0"}, {"executionAuthorization": True},
                       {"readingSource": "typed"}):
            wrong = self.base / "wrong.json"
            wrong.write_text(json.dumps(record | change))
            with mock.patch.object(drv, "READING_DECISION", str(wrong)), \
                    mock.patch.object(drv, "READING_DECISION_SHA256", sha256(wrong.read_bytes()).hexdigest()):
                cases.append(("reading-decision-invalid", self.fake()))
                self.refusal(cases[-1][1], "reading-decision-invalid")
        self.assertEqual([c[1].tty_opened for c in cases], [0] * len(cases))

    def test_yes_line_ends_with_the_subscription_route(self):
        line = drv.expected_yes(20, COMMIT, ISSUANCE_ID)
        self.assertEqual(line, f"yes har-otel-h1 run 20 {COMMIT[:12]} {ISSUANCE_ID} subscription")
        self.refusal(self.fake(yes=line.rsplit(" ", 1)[0]), "no-yes-line")
        self.refusal(self.fake(yes=line.replace("subscription", "api")), "no-yes-line")

    def test_unknown_operator_refuses(self):
        fake = self.fake()
        fake.args.operator_account = "no-such-account-t018"
        fake.reader_of = drv.drop_reader
        fake.route_of = lambda args: {"dropOwnerOk": True}  # a route that passed: the reader still refuses
        self.refusal(fake, "reading-drop-operator-unknown")
        self.assertEqual(fake.tty_opened, 1)

    def drop_case(self, **over):
        """A real directory as the drop of a fake whose operator is the running account."""
        fake = self.fake(attempts=2)
        drop = fake.base / "drop"
        drop.mkdir(mode=0o755)
        os.chmod(drop, 0o755)
        fake.args.operator_account = pwd.getpwuid(os.getuid()).pw_name
        fake.args.reading_drop = str(drop)
        fake.route_of = drv.reading_route  # the real check
        return fake, drop

    def test_the_reading_route_is_reported_in_the_dry_run(self):
        fake, drop = self.drop_case()
        fake.args.dry_run = True
        result = fake.start()
        self.assertEqual(result["readingRoute"], {"dropOwnerOk": True, "dropClosed": True,
                                                  "dropIsRealDirectory": True})
        self.assertNotIn(str(drop), json.dumps(result))
        self.assertEqual(fake.tty_opened, 0)

    def test_an_unusable_reading_route_refuses_before_the_yes_line_and_in_the_dry_run(self):
        for dry in (True, False):
            with self.subTest(dry=dry, case="unknown operator"):
                fake, drop = self.drop_case()
                fake.args.dry_run = dry
                fake.args.operator_account = "no-such-account-t018"
                self.refusal(fake, "reading-drop-operator-unknown")
                self.assertEqual(fake.tty_opened, 0)
            with self.subTest(dry=dry, case="missing"):
                fake, drop = self.drop_case()
                fake.args.dry_run = dry
                drop.rmdir()
                self.refusal(fake, "reading-drop-unsafe")
                self.assertEqual(fake.tty_opened, 0)
            with self.subTest(dry=dry, case="symlink"):
                fake, drop = self.drop_case()
                fake.args.dry_run = dry
                real = fake.base / "real"
                drop.rename(real)
                drop.symlink_to(real)
                self.refusal(fake, "reading-drop-unsafe")
                self.assertEqual(fake.tty_opened, 0)
            for mode in (0o775, 0o757):
                with self.subTest(dry=dry, case=f"mode {mode:o}"):
                    fake, drop = self.drop_case()
                    fake.args.dry_run = dry
                    os.chmod(drop, mode)
                    self.refusal(fake, "reading-drop-unsafe")
                    self.assertEqual(fake.tty_opened, 0)
            with self.subTest(dry=dry, case="not a directory"):
                fake, drop = self.drop_case()
                fake.args.dry_run = dry
                drop.rmdir()
                drop.write_text("x")
                self.refusal(fake, "reading-drop-unsafe")
                self.assertEqual(fake.tty_opened, 0)
            with self.subTest(dry=dry, case="wrong owner"):
                fake, drop = self.drop_case()
                fake.args.dry_run = dry
                real_lstat = os.lstat

                def foreign(path, *a, **k):
                    info = real_lstat(path, *a, **k)
                    if str(path) == str(drop):
                        return os.stat_result((info.st_mode, info.st_ino, info.st_dev, info.st_nlink,
                                               info.st_uid + 1, info.st_gid, info.st_size, 0, 0, 0))
                    return info
                with mock.patch.object(drv.os, "lstat", foreign):
                    self.refusal(fake, "reading-drop-unsafe")
                self.assertEqual(fake.tty_opened, 0)

    def test_reading_decision_record_is_pinned(self):
        raw = (ROOT / drv.READING_DECISION).read_bytes()
        self.assertEqual(sha256(raw).hexdigest(), drv.READING_DECISION_SHA256)
        value = json.loads(raw)
        self.assertEqual((value["recordVersion"], value["readingSource"], value["executionAuthorization"]),
                         (drv.READING_VERSION, drv.t14.AGENT_SOURCE, False))
        self.assertEqual(drv.reading_decision(), value)
        self.assertEqual(value["directories"], {"drop": drv.READING_DROP, "requests": drv.READING_REQUESTS})
        self.assertEqual((drv.READING_DROP, drv.READING_REQUESTS),
                         ("/Users/Shared/braid-h1-reading", "/Users/Shared/braid-h1-lab"))
        defaults = drv.parser().parse_args([
            "--attempt", "h1-x", "--operator-account", "o", "--claude", "/c", "--interpreter", "/i",
            "--interpreter-root", "/r", "--config-dir", "/f", "--run-root", "/u", "--arena-parent", "/a",
            "--out-dir", "/o", "--lab-root", "/l"])
        self.assertEqual((defaults.reading_drop, defaults.reading_requests, defaults.commit),
                         (drv.READING_DROP, drv.READING_REQUESTS, None))
        decisions = (EVIDENCE_DIR / "owner-decisions-20261216.md").read_text()
        for label in ("Sí, lectura automática (Recomendado)", "Aprobar el diseño tal cual (Recomendado)",
                      "Construir la vía de lanzamiento ya (Recomendado)", "real-records-<fecha>/ (Recomendado)"):
            self.assertIn(f'"{label}"', decisions)


class GuardTests(unittest.TestCase):
    def test_spec065_inputs_equal_t016(self):
        record = json.loads((ROOT / "specs" / "065-native-claude-containment" / "evidence" / "t016.json").read_text())
        self.assertEqual(len(record["inputs"]), 8)
        # The launcher is an input of the attempt but of neither hash the issuance binds. The founder had it fixed on
        # 2026-12-22 while the issuance was valid. Since the withdrawal of 2026-12-29 every other input equals the record
        # or the newest one of evidence/post-withdrawal/.
        fixes = json.loads((ROOT / "specs" / "082-harness-task-qa-infra-controls" / "evidence" /
                            "reference-fixes-20261222.json").read_text())
        launcher = "scripts/har_t009_attempt.py"
        self.assertEqual(fixes["file"]["path"], launcher)
        self.assertEqual(fixes["file"]["sha256Before"], record["inputs"][launcher])
        current = spec065_records.current_hashes()
        self.assertEqual(current[launcher], fixes["file"]["sha256After"])
        for name in record["inputs"]:
            expected = current[name]
            with self.subTest(name=name):
                self.assertEqual(sha256((ROOT / name).read_bytes()).hexdigest(), expected)
        for name in hn.UNHASHED:
            with self.subTest(name=name):
                self.assertEqual(sha256((ROOT / "agent_braid" / name).read_bytes()).hexdigest(),
                                 current[f"agent_braid/{name}"])

    def test_driver_amendment_records_current_hashes(self):
        record = json.loads((EVIDENCE_DIR / "t017-driver-amendment-20261217.json").read_text())
        self.assertEqual((record["task"], record["amendedBy"], record["executionAuthorization"]),
                         ("T017", "T018", False))
        unchanged = record["registrationUnchanged"]
        registration = (EVIDENCE_DIR / "h1-real-registration-20261213.json").read_text()
        self.assertIn(unchanged["criterionBlockSha256"], registration)
        for name in ("scripts/har_otel_h1.py", "scripts/har_otel_capture.py"):
            self.assertEqual(unchanged[name], sha256((ROOT / name).read_bytes()).hexdigest())
        history = record["history"]
        original = json.loads(EVIDENCE.read_text())["files"]
        self.assertEqual(history[0]["sha256"], original["scripts/har_otel_h1_run.py"])
        self.assertEqual(history[0]["commit"], "ac978d04")
        self.assertEqual(history[1]["commit"], "5646dc7c")
        current = history[2]
        self.assertEqual((current["file"], current["commit"]), ("scripts/har_otel_h1_run.py",
                                                                "<squash merge of this PR>"))
        self.assertEqual(current["sha256"], sha256((ROOT / "scripts" / "har_otel_h1_run.py").read_bytes()).hexdigest())
        removed = history[3]
        self.assertEqual((removed["file"], removed["sha256"]), ("scripts/har_otel_h1_run.sh", None))
        self.assertFalse((ROOT / removed["file"]).exists())
        self.assertIn(original["scripts/har_otel_h1_run.sh"][:8], removed["note"])


class EvidenceTests(unittest.TestCase):
    def test_committed_synthetic_evidence_matches_a_fresh_synthetic_run(self):
        record = json.loads(EVIDENCE.read_text())
        self.assertIs(record["executionAuthorization"], False)
        self.assertIs(record["synthetic"], True)
        self.assertIs(record["realRun"], False)
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp).resolve()
            os.chmod(base, 0o700)
            fake = Fake(base, attempts=20)
            result = fake.start()
        self.assertEqual(record["syntheticRun"]["boundAttempts"], result["selfCheck"]["boundAttempts"])
        self.assertEqual(record["syntheticRun"]["records"], result["selfCheck"]["records"])


if __name__ == "__main__":
    unittest.main()
