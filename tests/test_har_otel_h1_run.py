# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-086 T017: the owner-run bounded driver of native attempts for the H1 measurement (REQ-011 / SC-012).

Everything here uses fakes: a fake backend, a fake unit runner standing in for ``run_native_unit``, fake quota
readings, a fake terminal and a fake git. No native session, model, quota reading or network access happens, and
nothing here measures H1 on real records.
"""
from __future__ import annotations

import contextlib
from datetime import datetime, timezone
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import types
import unittest

from agent_braid import harness_hosts as hh
from agent_braid import harness_hosts_native as hn
from agent_braid import harness_host_claude as hc
from agent_braid import harness_observation as obs
from agent_braid.harness_evaluation import REGISTRATION_FORMAT, REPORT_FORMAT
from agent_braid.system_one import canonical
from scripts import har_otel_capture as capture
from scripts import har_otel_h1 as h1
from scripts import har_otel_h1_run as drv
from tests.test_harness_observation import make_inventory

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "har_otel_h1_run.sh"
EVIDENCE = ROOT / "specs" / "086-harness-otel-telemetry" / "evidence" / "t017-driver.json"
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
                 dirty=False, stop_at=None, raise_at=None):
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
        self.run_root = base / "run"
        self.run_root.mkdir(mode=0o700)
        self.lab = base / "lab"
        self.scratch = base / "scratch"
        self.scratch.mkdir(mode=0o700)
        self.args = drv.parser().parse_args([
            "--attempt", "h1-test", "--operator-account", "operator", "--claude", "/x/claude", "--interpreter", "/x/py",
            "--interpreter-root", "/x", "--config-dir", str(base / "cfg"), "--run-root", str(self.run_root),
            "--arena-parent", str(base / "arena"), "--out-dir", str(base / "out"), "--lab-root", str(self.lab),
            "--scratch-root", str(self.scratch), "--attempts", str(attempts)])

    # seams ----------------------------------------------------------------------------------------------------

    def git(self, *args):
        if args[0] == "status":
            return " M file\n" if self.dirty else ""
        return COMMIT + "\n"

    def open_tty(self):
        if not self.tty:
            raise OSError("no terminal")
        return io.StringIO(self.yes + "\n")

    def trusted(self, args):
        issued = hn.IssuedRecords(b"c", "a" * 64, b"h", "b" * 64, "e" * 64, EXPIRES)
        return issued, ISSUANCE_RAW, types.SimpleNamespace(claude_sha256="c" * 64), {}, hh.D2Caps("0" * 64)

    def preflight(self, args, system):
        return {"verdict": "ready", "failed": [], "observed": {"environmentSha256": "e" * 64}}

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
            self.args, None, ask=input, say=lambda line: None, clock=self.clock, git=self.git, open_tty=self.open_tty,
            preflight=self.preflight, trusted=self.trusted, read=self.read, backend_factory=self.backend_factory,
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
        drift.preflight = lambda args, system: {"verdict": "ready", "failed": [], "observed": {"environmentSha256": "0" * 64}}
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


class LauncherTests(unittest.TestCase):
    def sh(self, *args, tty=False):
        return subprocess.run(["bash", str(SCRIPT), *args], capture_output=True, text=True, timeout=60,
                              stdin=subprocess.DEVNULL, start_new_session=True)

    def test_syntax_and_structure(self):
        self.assertEqual(subprocess.run(["bash", "-n", str(SCRIPT)]).returncode, 0)
        text = SCRIPT.read_text()
        for needle in ("trap cleanup EXIT", "mktemp -d", "git -C \"$REPO\" status --porcelain", "rm -rf \"$WORK\"",
                       "har_otel_h1_run.py", "--scratch-root"):
            self.assertIn(needle, text)
        self.assertNotIn("har_otel_h1.py", text.replace("har_otel_h1.py --records", ""))  # never runs the measurement

    def test_refusals_before_anything_is_created(self):
        for args, message in (((), "usage"), (("bogus",), "usage"), (("run", "--attempts", "26"), "1 to 25"),
                              (("run", "--attempts", "0"), "1 to 25"), (("run", "--attempts=x"), "1 to 25"),
                              (("run", "--dry-run"), "set by this script"),
                              (("run", "--scratch-root", "/x"), "set by this script")):
            with self.subTest(args=args):
                done = self.sh(*args)
                self.assertEqual(done.returncode, 2, done.stderr)
                self.assertIn("STOP:", done.stderr)
                self.assertIn(message, done.stderr)
                self.assertNotIn("temp root", done.stderr)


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
