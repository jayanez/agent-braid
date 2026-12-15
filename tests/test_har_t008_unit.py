# SPDX-License-Identifier: AGPL-3.0-only
"""T008 lab driver controls: records, window, expiry, reading parsing; nothing native runs."""
import contextlib
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import har_t008_unit as driver  # noqa: E402
import har_t009_attempt as t9  # noqa: E402
from agent_braid import harness_hosts as hh  # noqa: E402
from agent_braid import harness_hosts_native as hn  # noqa: E402

from tests import test_harness_host_claude as host_fixtures  # noqa: E402

ISSUED = hn.issued_records((ROOT / driver.ISSUANCE).read_bytes(), **driver.TRUSTED)
QUALIFICATION = "specs/065-native-claude-containment/evidence/qualification/"
SUPERSEDED_ISSUANCE = QUALIFICATION + "issuance-2026-11-17.json"
SUPERSEDED_DECISIONS = "specs/048-harness-variant-laboratory/evidence/founder-decisions-20261117.json"
OLDER_ISSUANCES = (QUALIFICATION + "issuance-2026-11-14.json", QUALIFICATION + "issuance-2026-11-13.json")
VOID_ISSUANCE = QUALIFICATION + "issuance-2026-11-06.json"


class DriverTests(unittest.TestCase):
    def refused(self, when):
        with self.assertRaises(t9.AttemptRefused) as cm:
            driver.check_window(when, ISSUED)
        return cm.exception.reasons

    def test_units_are_limited_to_the_founders_window_and_the_issued_validity(self):
        self.assertEqual(self.refused(datetime(2026, 11, 6, 12, tzinfo=timezone.utc)), ["outside-founder-window"])
        self.assertEqual(self.refused(datetime(2026, 12, 1, tzinfo=timezone.utc)), ["outside-founder-window"])
        driver.check_window(datetime(2026, 11, 10, 12, tzinfo=timezone.utc), ISSUED)
        # the founder's terms of 2026-11-13 are those of 2026-11-06: same window, same cap
        self.assertEqual(driver.WINDOW, (datetime(2026, 11, 9, 20, 30, tzinfo=timezone.utc),
                                         datetime(2026, 11, 30, 23, 59, tzinfo=timezone.utc)))

    def test_the_cohort_is_capped_below_the_d2_maximum(self):
        self.assertEqual(driver.MAX_UNITS, 6)
        self.assertEqual(driver.parser().get_default("units"), 6)

    def test_reset_instants_parse_or_are_refused(self):
        day = datetime(2026, 11, 10, 12, tzinfo=timezone.utc)
        self.assertIsNone(driver._local(day, "25:99", driver._CLOCK))
        self.assertIsNone(driver._local(day, "2026-13-40 10:00", driver._DATE_CLOCK))
        self.assertIsInstance(driver._local(day, "2026-11-16 21:00", driver._DATE_CLOCK), int)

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
    2026-11-06 one (void on macOS 26B131); the T008-6 terms are bound to the 2026-12-15 records
    (founder-decisions-20261215.json). The driver names only those."""

    def test_the_driver_names_the_2026_12_15_records(self):
        self.assertEqual(driver.ISSUANCE, QUALIFICATION + "issuance-2026-12-15.json")
        self.assertEqual(driver.ISSUANCE_SHA256, sha256((ROOT / driver.ISSUANCE).read_bytes()).hexdigest())
        self.assertEqual(driver.ENVIRONMENT, QUALIFICATION + "t009-20261215b/environment.json")
        self.assertEqual(driver.TRUSTED, {
            "containment_sha256": "1c5b514bd798ad50fd7b01d4a8e25c24c6381dcfd83cb533c30bbbb0a742809b",
            "host_sha256": "aa0cc4695df1118b962167e3d0f460fe740944a65b4e933e93cac84fe855d98e"})
        self.assertEqual(driver.FOUNDER_DECISIONS,
                         "specs/048-harness-variant-laboratory/evidence/founder-decisions-20261215.json")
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

    def test_the_superseded_founder_record_is_refused(self):
        with mock.patch.object(driver, "FOUNDER_DECISIONS", SUPERSEDED_DECISIONS), \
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


class LedgerTests(unittest.TestCase):
    """The founder's cap of four units holds for the whole cohort: every attempt counts its started units in its own
    directory, and a new label never resets the count."""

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
                         {"unitsStarted": 3})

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

    NOW = datetime(2026, 11, 14, 12, tzinfo=timezone.utc)

    def setUp(self):
        self.parent = Path(tempfile.mkdtemp(prefix="braid-t008-dry-"))
        self.addCleanup(shutil.rmtree, self.parent, True)
        self.argv = ["--attempt", "t008-20261114a", "--operator-account", "founder", "--claude", "/c",
                     "--interpreter", "/p", "--interpreter-root", "/r", "--config-dir", "/cfg", "--run-root", "/run",
                     "--arena-parent", "/arena", "--out-dir", str(self.parent / "t008-20261114a")]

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
        self.assertEqual((report["issuedExpiresAt"], report["unitsRemaining"]), (ISSUED.expires_at, 6))
        self.assertIs(report["executionAuthorization"], False)

    def test_another_environment_or_none_refuses(self):
        for observed in ({"environmentSha256": "e91007d8626998d49ccb574bc241752bccc5134616598dd76b8f63630f9d818a"},
                         {}):
            with self.subTest(observed=observed):
                code, report = self.dry_run(observed)
                self.assertEqual((code, report["verdict"], report["wiring"]), (2, "refused", "environment-drift"))

    def test_outside_the_window_refuses(self):
        code, report = self.dry_run(now=datetime(2026, 12, 1, tzinfo=timezone.utc))
        self.assertEqual((code, report["wiring"]), (2, "outside-founder-window"))

    def test_a_superseded_founder_record_refuses(self):
        with mock.patch.object(driver, "FOUNDER_DECISIONS", SUPERSEDED_DECISIONS):
            code, report = self.dry_run()
        self.assertEqual((code, report["wiring"]), (2, "decision-record:record-drift"))

    def test_spent_units_are_carried_over_and_exhaust_the_cohort(self):
        driver.write_ledger(self.parent / "t008-20261113a", 5, create=True)
        self.assertEqual(self.dry_run()[1]["unitsRemaining"], 1)
        driver.write_ledger(self.parent / "t008-20261113a", 6)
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
        driver.write_ledger(self.parent / "t008-20261113a", 6, create=True)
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


class CohortLedgerTests(_LabDirCase):
    """A unit is counted only once the host may launch: a pre-launch refusal spends nothing, while an error or a
    crash after the launch point, or a completed unit, counts exactly once. ``run_native_unit`` is a double that
    calls ``on_launch`` where the real one calls it, right before the host session."""

    def cohort(self, unit, *, units=6, raises=None):
        stack, report = self.patched()
        out_dir = Path(self.argv[self.argv.index("--out-dir") + 1])
        run = mock.MagicMock(stopped=None)
        run.verdict.return_value.to_dict.return_value = {"units": []}
        answers = iter([out_dir.name])
        with stack:
            stack.enter_context(mock.patch.object(driver.t9, "preflight", return_value=report))
            stack.enter_context(mock.patch.object(driver, "trusted_inputs", return_value=(ISSUED, {}, mock.Mock())))
            stack.enter_context(mock.patch.object(driver, "read_observation", return_value=mock.Mock()))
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
                                             clock=lambda: self.NOW, backend_factory=mock.Mock())
            if raises is None:
                result = call()
            else:
                with self.assertRaises(raises), contextlib.redirect_stdout(io.StringIO()):
                    call()
                result = None
        return driver.units_started(self.parent), result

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
        driver.write_ledger(self.parent / "t008-20261113d", 5, create=True)
        seen = []

        def complete(*, on_launch, **_):
            on_launch()
            seen.append(1)
            return mock.Mock(result=None)
        self.assertEqual(self.cohort(complete)[0], 6)
        self.assertEqual(seen, [1])  # only the one unit left was attempted


if __name__ == "__main__":
    unittest.main()
