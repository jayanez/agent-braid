# SPDX-License-Identifier: AGPL-3.0-only
"""T008 lab driver controls: records, window, expiry, reading parsing; nothing native runs."""
import contextlib
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import pwd
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import har_t008_unit as driver  # noqa: E402
import har_t014_cohort as t14  # noqa: E402
import har_t009_attempt as t9  # noqa: E402
from agent_braid import harness_hosts as hh  # noqa: E402
from agent_braid import harness_hosts_native as hn  # noqa: E402

from tests import test_harness_host_claude as host_fixtures  # noqa: E402

ISSUED = hn.issued_records((ROOT / driver.ISSUANCE).read_bytes(), **driver.TRUSTED)
QUALIFICATION = "specs/065-native-claude-containment/evidence/qualification/"
SUPERSEDED_ISSUANCE = QUALIFICATION + "issuance-2026-11-17.json"
SUPERSEDED_DECISIONS = "specs/048-harness-variant-laboratory/evidence/founder-decisions-20261215.json"
OLDER_DECISIONS = "specs/048-harness-variant-laboratory/evidence/founder-decisions-20261117.json"
OLDER_ISSUANCES = (QUALIFICATION + "issuance-2026-11-14.json", QUALIFICATION + "issuance-2026-11-13.json")
VOID_ISSUANCE = QUALIFICATION + "issuance-2026-11-06.json"


class _FakeObserver:
    """The reading source the cohort tests inject: the same observation every time, like the typed cards before."""

    def __init__(self, observation=None):
        self.observation, self.provenance = observation or mock.Mock(), []

    def __call__(self, role):
        return self.observation


def fake_reader_factory(observer=None):
    observer = observer or _FakeObserver()
    return lambda args, ask, say, clock: observer


class DriverTests(unittest.TestCase):
    def refused(self, when):
        with self.assertRaises(t9.AttemptRefused) as cm:
            driver.check_window(when, ISSUED)
        return cm.exception.reasons

    def test_units_are_limited_to_the_founders_window_and_the_issued_validity(self):
        self.assertEqual(self.refused(datetime(2026, 11, 10, 12, tzinfo=timezone.utc)), ["outside-founder-window"])
        self.assertEqual(self.refused(datetime(2026, 12, 15, 23, 59, tzinfo=timezone.utc)), ["outside-founder-window"])
        self.assertEqual(self.refused(datetime(2026, 12, 23, tzinfo=timezone.utc)), ["outside-founder-window"])
        driver.check_window(datetime(2026, 12, 16, tzinfo=timezone.utc), ISSUED)
        driver.check_window(datetime(2026, 12, 18, 12, tzinfo=timezone.utc), ISSUED)
        # founder T008-13 of 2026-12-15: 2026-12-16 00:00 to 2026-12-22 23:59 UTC
        self.assertEqual(driver.WINDOW, (datetime(2026, 12, 16, 0, 0, tzinfo=timezone.utc),
                                         datetime(2026, 12, 22, 23, 59, tzinfo=timezone.utc)))

    def test_the_cohort_is_capped_below_the_d2_maximum(self):
        self.assertEqual((driver.MAX_UNITS, driver.COHORT), (3, "2026-12"))
        self.assertEqual(driver.parser().get_default("units"), 3)

    def test_reset_instants_parse_or_are_refused(self):
        day = datetime(2026, 12, 17, 12, tzinfo=timezone.utc)
        self.assertIsNone(driver._local(day, "25:99", driver._CLOCK))
        self.assertIsNone(driver._local(day, "2026-13-40 10:00", driver._DATE_CLOCK))
        self.assertIsInstance(driver._local(day, "2026-12-23 21:00", driver._DATE_CLOCK), int)

    def test_the_pinned_founder_record_parses_to_claude_authorized_and_codex_refused(self):
        raw = (ROOT / driver.FOUNDER_DECISIONS).read_bytes()
        decisions = hh.parse_profile_decisions(raw, expected_sha256=driver.FOUNDER_DECISIONS_SHA256)
        self.assertTrue(decisions["claude"].authorized)
        self.assertEqual(decisions["codex"].reason, "not-qualified: not installed")


    def test_a_unit_must_be_able_to_end_inside_the_window(self):
        end = driver.WINDOW[1]
        self.assertEqual(self.refused(end - timedelta(minutes=29)), ["outside-founder-window"])
        driver.check_window(end - timedelta(minutes=30), ISSUED)


class HostSummaryTests(unittest.TestCase):
    FIELDS = {"terminal", "streamErrors", "transportErrors", "exitCode", "timedOut", "cancelled", "settled",
              "outputTruncated", "hostVersion", "hostModel"}

    def test_a_completed_alias_run_reports_fixed_fields_only(self):
        f = host_fixtures
        result = f.run((f.init(model="claude-haiku-4-5-20251001"),
                        f.assistant({"type": "text", "text": "ASSISTANT-WORDS " + f.SECRET}), f.result()),
                       request=driver.hc.ClaudeRequest(f.SESSION, model="haiku"))
        summary = driver.host_summary(result, "haiku")
        self.assertEqual(set(summary), self.FIELDS)
        self.assertEqual((summary["terminal"], summary["streamErrors"], summary["hostModel"]),
                         ("completed", [], "claude-haiku-4-5-20251001"))
        self.assertTrue(summary["settled"])
        text = json.dumps(summary)
        for leaked in ("ASSISTANT-WORDS", f.SECRET, f.SESSION, "reading"):
            self.assertNotIn(leaked, text)

    def test_host_model_is_published_only_if_requested_or_a_resolved_family_id(self):
        f = host_fixtures
        for model, request, shown in (("claude-haiku-4-5-20251001", "haiku", True), ("claude-test", "claude-test", True),
                                      ("claude-sonnet-4-5", "haiku", False), ("claude-haiku-evil", "haiku", False)):
            result = f.run((f.init(model=model), f.result()), request=driver.hc.ClaudeRequest(f.SESSION, model=request))
            self.assertEqual(driver.host_summary(result, request)["hostModel"], model if shown else None)

    def test_a_model_drift_names_its_fixed_code(self):
        f = host_fixtures
        result = f.run((f.init(model="claude-sonnet-4-5"), f.result()),
                       request=driver.hc.ClaudeRequest(f.SESSION, model="haiku"))
        summary = driver.host_summary(result)
        self.assertEqual((summary["terminal"], summary["streamErrors"]), ("failed", ["model-drift"]))

    def test_transport_errors_are_listed_and_the_report_carries_the_runs(self):
        f = host_fixtures
        result = f.run((f.init(model="bad model"), f.result()))
        self.assertIn("model-invalid", driver.host_summary(result)["transportErrors"])
        report = driver._report(mock.Mock(attempt="a"), mock.Mock(**{"verdict.return_value.to_dict.return_value":
                                {"units": 1}}), mock.Mock(), None, "cohort-finished", [{"unit": 1}])
        self.assertEqual(report["hostRuns"], [{"unit": 1}])


class RecordTests(unittest.TestCase):
    """SPEC-065 T016 superseded the 2026-11-17 issuance (#1981 moved the containment and host modules and the probe
    catalog), which had superseded the 2026-11-14 one (#1397), the 2026-11-13 one (#1363) and, before them, the
    2026-11-06 one (void on macOS 26B131); the T008-6 terms were bound to the 2026-12-15 records
    (founder-decisions-20261215.json), and T008-12/T008-13 open a new cohort on the same records
    (founder-decisions-20261215-cohort.json). The driver names only those."""

    def test_the_driver_names_the_2026_12_15_records(self):
        self.assertEqual(driver.ISSUANCE, QUALIFICATION + "issuance-2026-12-15.json")
        self.assertEqual(driver.ISSUANCE_SHA256, sha256((ROOT / driver.ISSUANCE).read_bytes()).hexdigest())
        self.assertEqual(driver.ENVIRONMENT, QUALIFICATION + "t009-20261215b/environment.json")
        self.assertEqual(driver.TRUSTED, {
            "containment_sha256": "1c5b514bd798ad50fd7b01d4a8e25c24c6381dcfd83cb533c30bbbb0a742809b",
            "host_sha256": "aa0cc4695df1118b962167e3d0f460fe740944a65b4e933e93cac84fe855d98e"})
        self.assertEqual(driver.FOUNDER_DECISIONS,
                         "specs/048-harness-variant-laboratory/evidence/founder-decisions-20261215-cohort.json")
        self.assertEqual(driver.FOUNDER_DECISIONS_SHA256,
                         "e5d1f9c793e784f6bf14aea7457d4a65d555f8ffb5277a8046e8d9aecc4f5d97")
        self.assertEqual(sha256((ROOT / driver.FOUNDER_DECISIONS).read_bytes()).hexdigest(),
                         driver.FOUNDER_DECISIONS_SHA256)
        self.assertEqual(ISSUED.environment_sha256, json.loads((ROOT / driver.ENVIRONMENT).read_bytes())
                         ["environmentSha256"])
        self.assertEqual(ISSUED.expires_at, 1799938263)  # 2027-01-14T14:51:03Z

    def test_the_superseded_issuances_are_refused(self):
        for record in (SUPERSEDED_ISSUANCE, *OLDER_ISSUANCES, VOID_ISSUANCE):
            with self.subTest(record=record):
                with self.assertRaises(hn.NativeWiringError) as cm:
                    hn.issued_records((ROOT / record).read_bytes(), **driver.TRUSTED)
                self.assertEqual(cm.exception.reason, "qualification-drift")
                with mock.patch.object(driver, "ISSUANCE", record), \
                        self.assertRaises(hn.NativeWiringError) as cm:
                    driver.trusted_inputs(None)
                self.assertEqual(cm.exception.reason, "issuance-drift")

    def test_the_superseded_founder_records_are_refused(self):
        for record in (SUPERSEDED_DECISIONS, OLDER_DECISIONS):
            with self.subTest(record=record), mock.patch.object(driver, "FOUNDER_DECISIONS", record), \
                    self.assertRaises(hh.HostGateError) as cm:
                driver.decision_inputs()
            self.assertEqual(cm.exception.reason, "record-drift")

    def test_the_founder_record_names_exactly_the_records_the_driver_trusts(self):
        bound = json.loads((ROOT / driver.FOUNDER_DECISIONS).read_bytes())["qualificationRecords"]
        self.assertEqual(bound, {
            "issuance": driver.ISSUANCE, "issuanceSha256": driver.ISSUANCE_SHA256,
            "bundle": QUALIFICATION + "t009-20261215b/",
            "bundleSha256": "a17b8af3b3a7e1798290ab3cc47416adba30c8cd10017387c76a8065ea2e8697",
            "containmentSha256": driver.TRUSTED["containment_sha256"], "hostSha256": driver.TRUSTED["host_sha256"],
            "environmentSha256": ISSUED.environment_sha256, "expiresAt": ISSUED.expires_at})

    def test_the_founder_record_keeps_the_terms_and_grants_nothing(self):
        value = json.loads((ROOT / driver.FOUNDER_DECISIONS).read_bytes())
        self.assertEqual(value["supersedes"].split(" ")[0], SUPERSEDED_DECISIONS)
        for key in ("executionAuthorization", "nativeAdmission", "promotionAuthorization"):
            self.assertIs(value[key], False)
        answers = {a["id"]: a for a in value["founderAnswers"]}
        self.assertEqual(answers["T008-6"]["answer"], "Mismos términos, nuevos registros (Recommended)")
        self.assertEqual(answers["T008-7"]["answer"], "Lanzador root sin GUI (Recommended)")
        self.assertEqual(answers["T008-8"]["answer"], "Confirm, same terms (Recommended)")
        self.assertEqual(answers["T008-10"]["answer"], "2 units, cap 6 (Recommended)")
        self.assertEqual(answers["T016-ISSUE"]["answer"], "Sí, emito (Recomendado)")
        self.assertEqual(answers["T008-12"]["answer"], "Histórico + cohorte nueva (Recomendado)")
        self.assertEqual(answers["T008-13"]["answer"], "3 unidades, 16 al 22-dic (Recomendado)")
        self.assertIn("2026-12-16T00:00Z to 2026-12-22T23:59Z", answers["T008-13"]["terms"])


class LedgerTests(unittest.TestCase):
    """The founder's cap (T008-13: three units) holds for the whole 2026-12 cohort: every attempt counts its started
    units in its own directory, tagged with the cohort, and a new label never resets the count. Ledgers of the
    2026-11 cohort (no tag) are checked but not counted."""

    def setUp(self):
        self.parent = Path(tempfile.mkdtemp(prefix="braid-t008-ledger-"))
        self.addCleanup(shutil.rmtree, self.parent, True)

    def test_units_are_summed_over_every_attempt_and_a_label_is_used_once(self):
        self.assertEqual(driver.units_started(self.parent), 0)
        self.assertEqual(driver.units_started(self.parent / "missing"), 0)
        driver.write_ledger(self.parent / "t008-20261114a", 0, create=True)
        driver.write_ledger(self.parent / "t008-20261114a", 3)
        (self.parent / "t008-20261114b").mkdir()  # a crash before its ledger: counts nothing
        self.assertEqual(driver.units_started(self.parent), 3)
        with self.assertRaises(t9.AttemptRefused) as cm:
            driver.write_ledger(self.parent / "t008-20261114a", 0, create=True)
        self.assertEqual(cm.exception.reasons, ["attempt-label-used"])
        self.assertEqual(json.loads((self.parent / "t008-20261114a" / driver.LEDGER).read_text()),
                         {"cohort": "2026-12", "unitsStarted": 3})

    def test_legacy_ledgers_are_checked_but_not_counted(self):
        for name, units in (("t008-20261114a", 4), ("t008-20261117a", 2)):  # the 2026-11 cohort: 6 units, no tag
            (self.parent / name).mkdir()
            (self.parent / name / driver.LEDGER).write_text(json.dumps({"unitsStarted": units}))
        other = self.parent / "t008-other"
        other.mkdir()
        (other / driver.LEDGER).write_text(json.dumps({"cohort": "2026-11", "unitsStarted": 9}))
        self.assertEqual(driver.units_started(self.parent), 0)
        driver.write_ledger(self.parent / "t008-20261216a", 1, create=True)
        self.assertEqual(driver.units_started(self.parent), 1)
        # a malformed legacy ledger still refuses
        (self.parent / "t008-20261114a" / driver.LEDGER).write_text(json.dumps({"unitsStarted": -1}))
        with self.assertRaises(t9.AttemptRefused) as cm:
            driver.units_started(self.parent)
        self.assertEqual(cm.exception.reasons, ["unit-ledger-unreadable"])

    def test_a_ledger_with_a_tag_that_is_not_a_string_refuses(self):
        for cohort in (202612, ["2026-12"], {"c": "2026-12"}, True):
            with self.subTest(cohort=cohort):
                entry = self.parent / "t008-planted"
                entry.mkdir()
                (entry / driver.LEDGER).write_text(json.dumps({"cohort": cohort, "unitsStarted": 0}))
                with self.assertRaises(t9.AttemptRefused) as cm:
                    driver.units_started(self.parent)
                self.assertEqual(cm.exception.reasons, ["unit-ledger-unreadable"])
                shutil.rmtree(entry)

    def test_an_unreadable_or_planted_ledger_refuses(self):
        cases = {"bad-json": "{", "negative": '{"unitsStarted": -1}', "text": '{"unitsStarted": "4"}', "list": "[]"}
        for name, content in cases.items():
            with self.subTest(case=name):
                entry = self.parent / name
                entry.mkdir()
                (entry / driver.LEDGER).write_text(content)
                with self.assertRaises(t9.AttemptRefused) as cm:
                    driver.units_started(self.parent)
                self.assertEqual(cm.exception.reasons, ["unit-ledger-unreadable"])
                shutil.rmtree(entry)
        (self.parent / "link").symlink_to(self.parent)
        with self.assertRaises(t9.AttemptRefused):
            driver.units_started(self.parent)


class _LabDirCase(unittest.TestCase):
    """A temporary attempt parent and the patched pre-flight report shared by the dry-run and cohort tests."""

    NOW = datetime(2026, 12, 17, 12, tzinfo=timezone.utc)

    def setUp(self):
        self.parent = Path(tempfile.mkdtemp(prefix="braid-t008-dry-"))
        self.addCleanup(shutil.rmtree, self.parent, True)
        self.argv = ["--attempt", "t008-20261217a", "--operator-account", "founder", "--claude", "/c",
                     "--interpreter", "/p", "--interpreter-root", "/r", "--config-dir", "/cfg", "--run-root", "/run",
                     "--arena-parent", "/arena", "--out-dir", str(self.parent / "t008-20261217a")]

    def patched(self, observed=None):
        observed = {"environmentSha256": ISSUED.environment_sha256} if observed is None else observed
        report = {"verdict": "ready", "checks": [], "failed": [], "observed": observed,
                  "executionAuthorization": False}
        return contextlib.ExitStack(), report


class DryRunTests(_LabDirCase):
    """The dry run (the launcher's passwordless check) runs every no-quota check the cohort runs: the environment
    hash recomputed in the lab's own session against the issued one, the window, the records and the unit ledger."""

    def dry_run(self, observed=None, now=_LabDirCase.NOW):
        stack, report = self.patched(observed)
        out = io.StringIO()
        with stack:
            stack.enter_context(mock.patch.object(driver.t9, "preflight", return_value=report))
            stack.enter_context(mock.patch.object(driver, "trusted_inputs", return_value=(ISSUED, {}, None)))
            stack.enter_context(contextlib.redirect_stdout(out))
            code = driver.main(self.argv + ["--dry-run"], system=object(), clock=lambda: now)
        return code, json.loads(out.getvalue())

    def test_the_issued_environment_is_ready(self):
        code, report = self.dry_run()
        self.assertEqual((code, report["verdict"], report["wiring"]), (0, "ready", "ok"))
        self.assertEqual((report["issuedExpiresAt"], report["unitsRemaining"]), (ISSUED.expires_at, 3))
        self.assertIs(report["executionAuthorization"], False)

    def test_another_environment_or_none_refuses(self):
        for observed in ({"environmentSha256": "e91007d8626998d49ccb574bc241752bccc5134616598dd76b8f63630f9d818a"},
                         {}):
            with self.subTest(observed=observed):
                code, report = self.dry_run(observed)
                self.assertEqual((code, report["verdict"], report["wiring"]), (2, "refused", "environment-drift"))

    def test_outside_the_window_refuses(self):
        code, report = self.dry_run(now=datetime(2026, 12, 23, tzinfo=timezone.utc))
        self.assertEqual((code, report["wiring"]), (2, "outside-founder-window"))

    def test_a_superseded_founder_record_refuses(self):
        with mock.patch.object(driver, "FOUNDER_DECISIONS", SUPERSEDED_DECISIONS):
            code, report = self.dry_run()
        self.assertEqual((code, report["wiring"]), (2, "decision-record:record-drift"))

    def test_a_missing_drifted_or_invalid_reading_decision_refuses(self):
        tmp = Path(tempfile.mkdtemp(prefix="braid-t008-decision-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        wrong = tmp / "wrong-source.json"
        record = json.loads((ROOT / driver.READING_DECISION).read_bytes())
        record["readingSource"] = "operator-typed"
        wrong.write_text(json.dumps(record))
        with mock.patch.object(driver, "READING_DECISION", str(tmp / "absent.json")):
            self.assertEqual(self.dry_run()[1]["wiring"], "reading-decision-missing")
        with mock.patch.object(driver, "READING_DECISION_SHA256", "0" * 64):
            code, report = self.dry_run()
            self.assertEqual((code, report["wiring"]), (2, "reading-decision-drift"))
        with mock.patch.object(driver, "READING_DECISION", str(wrong)), \
                mock.patch.object(driver, "READING_DECISION_SHA256", sha256(wrong.read_bytes()).hexdigest()):
            self.assertEqual(self.dry_run()[1]["wiring"], "reading-decision-invalid")

    def test_a_cohort_on_a_drifted_reading_decision_refuses_before_any_prompt(self):
        with mock.patch.object(driver, "READING_DECISION_SHA256", "0" * 64):
            self.assertEqual(self.run_cohort(), ["reading-decision-drift"])

    def test_spent_units_are_carried_over_and_exhaust_the_cohort(self):
        legacy = self.parent / "t008-20261117a"  # the 2026-11 cohort spent all of its 6 units
        legacy.mkdir()
        (legacy / driver.LEDGER).write_text(json.dumps({"unitsStarted": 6}))
        self.assertEqual(self.dry_run()[1]["unitsRemaining"], 3)
        driver.write_ledger(self.parent / "t008-20261216a", 2, create=True)
        self.assertEqual(self.dry_run()[1]["unitsRemaining"], 1)
        driver.write_ledger(self.parent / "t008-20261216a", 3)
        code, report = self.dry_run()
        self.assertEqual((code, report["wiring"]), (2, "cohort-units-exhausted"))

    def run_cohort(self, **patches):
        stack, report = self.patched()
        ask = mock.Mock(side_effect=AssertionError("asked the operator"))
        with stack:
            stack.enter_context(mock.patch.object(driver.t9, "preflight", return_value=report))
            stack.enter_context(mock.patch.object(driver, "trusted_inputs", return_value=(ISSUED, {}, None)))
            for name, value in patches.items():
                stack.enter_context(mock.patch.object(driver, name, value))
            with self.assertRaises(t9.AttemptRefused) as cm:
                driver.run_cohort(driver.parser().parse_args(self.argv + ["--founder-go"]), object(), ask=ask,
                                  say=lambda _: None, clock=lambda: self.NOW)
        ask.assert_not_called()
        return cm.exception.reasons

    def test_a_cohort_on_a_superseded_record_refuses_before_any_prompt(self):
        self.assertEqual(self.run_cohort(FOUNDER_DECISIONS=SUPERSEDED_DECISIONS), ["decision-record:record-drift"])

    def test_an_exhausted_cohort_refuses_before_any_prompt(self):
        driver.write_ledger(self.parent / "t008-20261216a", 3, create=True)
        self.assertEqual(self.run_cohort(), ["cohort-units-exhausted"])

    def test_ctrl_c_before_the_units_still_prints_one_report(self):
        for reported, printed in ((False, True), (True, False)):
            interrupt = KeyboardInterrupt()
            if reported:
                interrupt.t008_reported = True
            out = io.StringIO()
            with self.subTest(reported=reported), mock.patch.object(driver, "run_cohort", side_effect=interrupt), \
                    contextlib.redirect_stdout(out):
                self.assertEqual(driver.main(self.argv + ["--founder-go"], system=object()), 130)
                self.assertEqual(bool(out.getvalue()), printed)
                if printed:
                    self.assertEqual(json.loads(out.getvalue())["verdict"], "cohort-aborted")


class ReadingDecisionTests(unittest.TestCase):
    def test_the_committed_record_is_agent_read_and_pinned(self):
        raw = (ROOT / driver.READING_DECISION).read_bytes()
        self.assertEqual(sha256(raw).hexdigest(), driver.READING_DECISION_SHA256)
        value = json.loads(raw)
        self.assertEqual(value["readingSource"], t14.AGENT_SOURCE)
        self.assertEqual(driver.reading_decision(), value)
        for key in ("executionAuthorization", "nativeAdmission", "promotionAuthorization"):
            self.assertIs(value[key], False)
        amended = value["amends"]
        self.assertEqual(sha256((ROOT / amended["record"]).read_bytes()).hexdigest(), amended["sha256"])
        self.assertEqual(amended["record"], driver.FOUNDER_DECISIONS)
        self.assertEqual(driver.FOUNDER_DECISIONS_SHA256, amended["sha256"])


class ReadingSourceTests(unittest.TestCase):
    def args(self, **over):
        argv = ["--attempt", "t008-20261217a", "--operator-account", pwd.getpwuid(os.getuid()).pw_name,
                "--claude", "/c", "--interpreter", "/p", "--interpreter-root", "/r", "--config-dir", "/cfg",
                "--run-root", "/run", "--arena-parent", "/arena", "--out-dir", "/o",
                "--reading-drop", "/drop", "--reading-requests", "/req"]
        args = driver.parser().parse_args(argv)
        for key, value in over.items():
            setattr(args, key, value)
        return args

    def argv_without_reading(self):
        return ["--attempt", "t008-20261217a", "--operator-account", "founder", "--claude", "/c",
                "--interpreter", "/p", "--interpreter-root", "/r", "--config-dir", "/cfg", "--run-root", "/run",
                "--arena-parent", "/arena", "--out-dir", "/o"]

    def test_it_builds_a_drop_reader_for_the_operator(self):
        asked = []
        clock = lambda: datetime(2026, 12, 17, tzinfo=timezone.utc)  # noqa: E731
        reader = driver.reading_source(self.args(), lambda q: asked.append(q) or " Subscription ", print, clock)
        self.assertIsInstance(reader, t14.DropReader)
        self.assertEqual((reader.drop, reader.requests, reader.uid, reader.route),
                         (Path("/drop"), Path("/req"), os.getuid(), "subscription"))
        self.assertEqual(len(asked), 1)  # the route, once; no usage card
        self.assertIs(reader.clock, clock)

    def test_defaults_are_the_published_directories(self):
        args = driver.parser().parse_args(self.argv_without_reading())
        self.assertEqual((args.reading_drop, args.reading_requests), (driver.READING_DROP, driver.READING_REQUESTS))

    def test_an_unknown_operator_account_refuses(self):
        with self.assertRaises(t9.AttemptRefused) as cm:
            driver.reading_source(self.args(operator_account="no-such-account-t008"), lambda _: "x", print, None)
        self.assertEqual(cm.exception.reasons, ["reading-drop-operator-unknown"])


class _CohortCase(_LabDirCase):
    """``run_cohort`` with every native piece doubled. ``run_native_unit`` is a double that calls ``on_launch``
    where the real one calls it, right before the host session."""

    def cohort(self, unit, *, units=3, raises=None, backend=None, out=None, reader_factory=None):
        stack, report = self.patched()
        out_dir = Path(self.argv[self.argv.index("--out-dir") + 1])
        run = mock.MagicMock(stopped=None)
        run.verdict.return_value.to_dict.return_value = {"units": []}
        answers = iter([out_dir.name])
        with stack:
            stack.enter_context(mock.patch.object(driver.t9, "preflight", return_value=report))
            stack.enter_context(mock.patch.object(driver, "trusted_inputs", return_value=(ISSUED, {}, mock.Mock())))
            stack.enter_context(mock.patch.object(driver.hh, "HostQualificationRun", return_value=run))
            stack.enter_context(mock.patch.object(driver.t9, "_workdirs", return_value=(lambda: "/w", lambda: None)))
            stack.enter_context(mock.patch.object(driver.t9, "refusal_evidence", return_value=[]))
            stack.enter_context(mock.patch.object(driver._probes, "credential_inventory", return_value=[]))
            stack.enter_context(mock.patch.object(driver._probes, "make_f4_probe_runner", return_value=None))
            stack.enter_context(mock.patch.object(driver.hn, "unit_inputs", return_value=(None, None)))
            stack.enter_context(mock.patch.object(driver, "verify_inventory", return_value=None))
            stack.enter_context(mock.patch.object(driver.hn, "run_native_unit", side_effect=unit))
            args = driver.parser().parse_args(self.argv + ["--founder-go", "--units", str(units)])
            call = lambda: driver.run_cohort(args, object(), ask=lambda _: next(answers), say=lambda _: None,  # noqa: E731
                                             clock=lambda: self.NOW,
                                             backend_factory=backend or mock.Mock(),
                                             reader_factory=reader_factory or fake_reader_factory())
            if raises is None:
                result = call()
            else:
                with self.assertRaises(raises), contextlib.redirect_stdout(out or io.StringIO()):
                    call()
                result = None
        return driver.units_started(self.parent), result


class CohortLedgerTests(_CohortCase):
    """A unit is counted only once the host may launch: a pre-launch refusal spends nothing, while an error or a
    crash after the launch point, or a completed unit, counts exactly once."""

    def test_a_pre_launch_refusal_leaves_the_ledger_unchanged(self):
        for reason in ("five-hour-start", "weekly-stop", "window-reset-imminent", "cohort-cap"):
            with self.subTest(reason=reason):
                self.setUp()

                def refuse(**_):
                    raise hh.HostGateError(reason)
                started, result = self.cohort(refuse)
                self.assertEqual((started, result["stopped"]), (0, reason))

    def test_an_error_after_the_launch_point_counts_the_unit(self):
        for error in (hn.hc.ClaudeHostError("transport-failed"), RuntimeError("bug"), KeyboardInterrupt()):
            with self.subTest(error=type(error).__name__):
                self.setUp()

                def fail(*, on_launch, **_):
                    on_launch()
                    raise error
                raises = None if isinstance(error, hn.hc.ClaudeHostError) else type(error)
                self.assertEqual(self.cohort(fail, raises=raises)[0], 1)

    def test_a_completed_unit_counts_once(self):
        def complete(*, on_launch, **_):
            on_launch()
            return mock.Mock(result=None)
        started, result = self.cohort(complete, units=2)
        self.assertEqual((started, result["verdict"]), (2, "cohort-finished"))

    def test_the_cap_holds_across_labels(self):
        driver.write_ledger(self.parent / "t008-20261216a", 2, create=True)
        seen = []

        def complete(*, on_launch, **_):
            on_launch()
            seen.append(1)
            return mock.Mock(result=None)
        self.assertEqual(self.cohort(complete)[0], 3)
        self.assertEqual(seen, [1])  # only the one unit left was attempted


def _launch(pre, pre_names, purged, names, *, failed=False, skipped=None, **extra):
    return {"entry": "launch", "configPrePurged": pre, "configPrePurgedNames": pre_names, "configPurged": purged,
            "configPurgedNames": names, "configPurgeFailed": failed, "configPurgeSkipped": skipped, **extra}


class PurgeSummaryTests(unittest.TestCase):
    """The per-unit config_dir purge outcome: counts, flags and the fixed session-state names only."""

    def test_names_are_filtered_to_the_fixed_lists(self):
        record = _launch(3, ["projects", "/Users/someone/.claude/projects", "oauth-token", "history.jsonl"],
                         2, ["todos", "../projects", "deadbeef" * 8, 7, "debug"])
        summary = driver.purge_summary(1, [record])
        self.assertEqual(summary, {"unit": 1, "prePurged": 3, "prePurgedNames": ["projects", "history.jsonl"],
                                   "purged": 2, "purgedNames": ["todos", "debug"], "purgeFailed": False,
                                   "purgeSkipped": None})
        for leaked in ("/Users", "oauth-token", "../", "deadbeef"):
            self.assertNotIn(leaked, json.dumps(summary))

    def test_every_fixed_name_passes(self):
        names = list(driver._mac.CONFIG_SESSION_DIRS + driver._mac.CONFIG_SESSION_FILES)
        self.assertEqual(driver.purge_summary(1, [_launch(0, names, 0, names)])["purgedNames"], names)

    def test_skip_reasons_are_the_fixed_ones_or_other(self):
        # the reasons the backend can produce are exactly the driver's fixed list
        produced = {driver._mac._purge_skip_reason(started, failed, state)
                    for started in (False, True) for failed in (False, True)
                    for state in ({}, {"settled": True, "survivingProcesses": 0}, {"settled": True})} - {None}
        self.assertEqual(produced, set(driver.PURGE_SKIP_REASONS))
        for skipped, shown in (("unsettled", "unsettled"), ("child-not-started", "child-not-started"),
                               (None, None), ("/private/var/secret", "other"), (["unsettled"], "other"), (1, "other")):
            with self.subTest(skipped=skipped):
                self.assertEqual(driver.purge_summary(1, [_launch(0, [], 0, [], skipped=skipped)])["purgeSkipped"],
                                 shown)

    def test_integers_and_flags_must_have_their_types(self):
        summary = driver.purge_summary(2, [_launch(True, "projects", 1.0, None, failed="no")])
        self.assertEqual(summary, {"unit": 2, "prePurged": None, "prePurgedNames": [], "purged": None,
                                   "purgedNames": [], "purgeFailed": None, "purgeSkipped": None})
        self.assertIsNone(driver.purge_summary(2, [_launch(0, [], False, [])])["purged"])

    def test_the_last_launch_record_counts_and_none_is_empty(self):
        records = [{"entry": "launch-probe", "configPurged": 9}, _launch(1, ["projects"], 0, []), "junk",
                   _launch(0, [], 4, ["projects"], failed=True), {"entry": "fixture", "configPurged": 7}]
        summary = driver.purge_summary(3, records)
        self.assertEqual((summary["prePurged"], summary["purged"], summary["purgeFailed"]), (0, 4, True))
        self.assertEqual(driver.purge_summary(4, [{"entry": "launch-probe"}]),
                         {"unit": 4, "prePurged": None, "prePurgedNames": [], "purged": None, "purgedNames": [],
                          "purgeFailed": None, "purgeSkipped": None})


class CohortPurgeTests(_CohortCase):
    """``run_cohort`` reports one purge entry per unit from that unit's own backend records, also for a unit that
    raised a caught error and in the aborted report."""

    def backend(self):
        backend = mock.Mock()
        backend.run_evidence = []
        return backend

    def test_one_entry_per_unit_from_its_own_records(self):
        backend, calls = self.backend(), []

        def complete(*, on_launch, **_):
            on_launch()
            calls.append(1)
            n = len(calls)
            # unit 1 finds leftovers before its launch; later units find none (unit k purged after itself)
            backend.run_evidence.append(_launch(5 if n == 1 else 0, ["projects", "/x/y"] if n == 1 else [],
                                                n, ["todos"], account="someone"))
            return mock.Mock(result=None)
        _, result = self.cohort(complete, units=2, backend=lambda *a, **k: backend)
        self.assertEqual(result["configPurge"], [
            {"unit": 1, "prePurged": 5, "prePurgedNames": ["projects"], "purged": 1, "purgedNames": ["todos"],
             "purgeFailed": False, "purgeSkipped": None},
            {"unit": 2, "prePurged": 0, "prePurgedNames": [], "purged": 2, "purgedNames": ["todos"],
             "purgeFailed": False, "purgeSkipped": None}])
        self.assertNotIn("someone", json.dumps(result))

    def test_a_unit_that_raised_a_caught_error_has_its_entry(self):
        backend = self.backend()
        backend.run_evidence.append(_launch(7, ["projects"], 7, ["projects"]))  # earlier, not this unit's

        def fail(*, on_launch, **_):
            on_launch()
            backend.run_evidence.append(_launch(0, [], 0, [], failed=True, skipped="unsettled"))
            raise driver._mac.LabError("config-purge-failed")
        _, result = self.cohort(fail, backend=lambda *a, **k: backend)
        self.assertEqual(result["stopped"], "config-purge-failed")
        self.assertEqual(result["configPurge"], [
            {"unit": 1, "prePurged": 0, "prePurgedNames": [], "purged": 0, "purgedNames": [], "purgeFailed": True,
             "purgeSkipped": "unsettled"}])

    def test_a_refusal_before_the_launch_has_an_empty_entry(self):
        def refuse(**_):
            raise hh.HostGateError("five-hour-start")
        _, result = self.cohort(refuse, backend=lambda *a, **k: self.backend())
        self.assertEqual(result["configPurge"], [driver.purge_summary(1, [])])

    def test_the_aborted_report_carries_the_entry(self):
        backend = self.backend()

        def crash(*, on_launch, **_):
            on_launch()
            backend.run_evidence.append(_launch(0, [], 1, ["debug"]))
            raise RuntimeError("bug")
        out = io.StringIO()
        self.cohort(crash, raises=RuntimeError, backend=lambda *a, **k: backend, out=out)
        report = json.loads(out.getvalue())
        self.assertEqual(report["verdict"], "cohort-aborted")
        self.assertEqual([(p["unit"], p["purged"], p["purgedNames"]) for p in report["configPurge"]],
                         [(1, 1, ["debug"])])

    def test_a_unit_never_reports_an_earlier_units_record(self):
        backend, calls = self.backend(), []

        def complete(*, on_launch, **_):
            on_launch()
            calls.append(1)
            if len(calls) == 1:  # only the first unit leaves a launch record
                backend.run_evidence.append(_launch(2, ["projects"], 3, ["todos"]))
            else:
                backend.run_evidence.append({"entry": "launch-probe", "configPurged": 8})
            return mock.Mock(result=None)
        _, result = self.cohort(complete, units=2, backend=lambda *a, **k: backend)
        self.assertEqual([p["purged"] for p in result["configPurge"]], [3, None])

    def test_a_backend_without_records_reports_empty_entries(self):
        def complete(*, on_launch, **_):
            on_launch()
            return mock.Mock(result=None)
        _, result = self.cohort(complete, units=1)
        self.assertEqual(result["configPurge"], [driver.purge_summary(1, [])])


class CohortReadingTests(_CohortCase):
    """The readings come from the orchestrator's drop and the report marks them agent-read."""

    def complete(self, *, on_launch, **_):
        on_launch()
        return mock.Mock(result=None)

    def test_the_aborted_report_carries_the_reading_provenance(self):
        observer = _FakeObserver()
        observer.provenance.append({"seq": 1, "role": "BASELINE", "source": t14.AGENT_SOURCE})

        def crash(*, on_launch, **_):
            on_launch()
            raise RuntimeError("bug")
        out = io.StringIO()
        self.cohort(crash, raises=RuntimeError, out=out, reader_factory=fake_reader_factory(observer))
        report = json.loads(out.getvalue())
        self.assertEqual(report["verdict"], "cohort-aborted")
        self.assertEqual(report["readingProvenance"]["readings"], observer.provenance)
        self.assertEqual(report["readingProvenance"]["source"], t14.AGENT_SOURCE)

    def test_the_provenance_has_the_t014_shape_and_may_have_no_readings_for_fakes(self):
        _, result = self.cohort(self.complete, units=1)
        self.assertEqual(result["readingProvenance"], {
            "source": t14.AGENT_SOURCE,
            "decision": {"path": driver.READING_DECISION, "sha256": driver.READING_DECISION_SHA256},
            "readings": []})

    def test_a_cohort_with_the_real_drop_reader_reports_agent_read_readings(self):
        base = Path(tempfile.mkdtemp(prefix="braid-t008-drop-"))
        self.addCleanup(shutil.rmtree, base, True)
        drop, requests = base / "drop", base / "requests"
        drop.mkdir(mode=0o700)
        requests.mkdir()
        os.chmod(drop, 0o700)
        observed = (self.NOW - timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M:%SZ")

        def answer(_seconds):  # the orchestrator: answer the pending request, as this test's own uid
            seq = json.loads((requests / "request.json").read_text())["seq"]
            path = drop / "answer.json"
            path.write_text(json.dumps({
                "seq": seq, "source": t14.AGENT_SOURCE, "observedAt": observed, "plan": "max",
                "fiveHourPercent": 10, "fiveHourResetsAt": (self.NOW + timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "weeklyPercent": 20, "weeklyResetsAt": (self.NOW + timedelta(days=3)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "extraUsageEnabled": False}))
            os.chmod(path, 0o600)

        def factory(args, ask, say, clock):
            reader = driver.reading_source(args, ask, say, clock)
            reader.sleep = answer
            return reader

        def unit_with_after(*, on_launch, read_after, **_):  # the real unit reads AFTER once it has settled
            on_launch()
            read_after()
            return mock.Mock(result=None)
        self.argv[self.argv.index("founder")] = pwd.getpwuid(os.getuid()).pw_name
        self.argv += ["--reading-drop", str(drop), "--reading-requests", str(requests)]
        answers = iter([Path(self.argv[self.argv.index("--out-dir") + 1]).name, "subscription"])
        stack, report = self.patched()
        run = mock.MagicMock(stopped=None)
        run.verdict.return_value.to_dict.return_value = {"units": []}
        with stack:
            for target, kw in ((driver.t9, ("preflight", report)), (driver, ("trusted_inputs", (ISSUED, {}, mock.Mock())))):
                stack.enter_context(mock.patch.object(target, kw[0], return_value=kw[1]))
            stack.enter_context(mock.patch.object(driver.hh, "HostQualificationRun", return_value=run))
            stack.enter_context(mock.patch.object(driver.t9, "_workdirs", return_value=(lambda: "/w", lambda: None)))
            stack.enter_context(mock.patch.object(driver.t9, "refusal_evidence", return_value=[]))
            stack.enter_context(mock.patch.object(driver._probes, "credential_inventory", return_value=[]))
            stack.enter_context(mock.patch.object(driver._probes, "make_f4_probe_runner", return_value=None))
            stack.enter_context(mock.patch.object(driver.hn, "unit_inputs", return_value=(None, None)))
            stack.enter_context(mock.patch.object(driver, "verify_inventory", return_value=None))
            stack.enter_context(mock.patch.object(driver.hn, "run_native_unit", side_effect=unit_with_after))
            args = driver.parser().parse_args(self.argv + ["--founder-go", "--units", "1"])
            result = driver.run_cohort(args, object(), ask=lambda _: next(answers), say=lambda _: None,
                                       clock=lambda: self.NOW, backend_factory=mock.Mock(), reader_factory=factory)
        provenance = result["readingProvenance"]
        self.assertEqual(provenance["source"], "desktop-usage-api-agent-read")
        self.assertEqual(provenance["decision"], {"path": driver.READING_DECISION,
                                                  "sha256": driver.READING_DECISION_SHA256})
        readings = provenance["readings"]
        self.assertEqual([r["role"] for r in readings],
                         ["BASELINE (before the cohort)", "BEFORE unit 1 of 1", "AFTER unit 1"])
        self.assertEqual({r["source"] for r in readings}, {"desktop-usage-api-agent-read"})


if __name__ == "__main__":
    unittest.main()
