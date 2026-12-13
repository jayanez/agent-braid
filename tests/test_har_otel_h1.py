# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-086 T012: H1 fixture check script (procedure_004, procedure_005)."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from scripts import har_otel_h1 as h1  # noqa: F401  (scripts has no __init__; namespace package)

ROOT = Path(__file__).resolve().parents[1]


class CommittedSetTests(unittest.TestCase):
    def test_committed_048_049_set_has_no_converter_inputs(self):
        scan = h1.survey(ROOT)
        self.assertEqual(scan["converterInputRecords"], 0)
        self.assertGreater(scan["jsonFiles"], 0)
        block = h1.committed_a(ROOT)
        self.assertFalse(block["procedure004Precondition"]["atLeastOneBoundAttempt"])
        self.assertIsNone(block["identityRetention"]["overBoundRecords"]["rate"])
        self.assertEqual(block["boundAttempts"], 0)

    def test_cohort_report_rows_are_counted_without_attempt_ids(self):
        rows = h1.cohort_rows(ROOT)
        self.assertEqual(rows["rows"], 15)
        self.assertFalse(rows["attemptIdOnRows"])
        self.assertEqual(rows["rowOutcomeClassRetention"]["numerator"], 15)

    def test_survey_detects_a_converter_input_record(self):
        """Control: the zero above comes from the survey, not from a blind spot."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "specs/048-harness-variant-laboratory/evidence"
            target.mkdir(parents=True)
            (target / "start.json").write_text(json.dumps({"format": "braid-harness-journal/v0.1"}))
            for command in (["init", "-q"], ["add", "-A"],
                            ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "x"]):
                subprocess.run(["git", "-C", tmp, *command], check=True, capture_output=True)
            self.assertEqual(h1.survey(root)["converterInputRecords"], 1)


class SyntheticTests(unittest.TestCase):
    def test_synthetic_rates_and_labels(self):
        result = h1.synthetic_c()
        self.assertIn("not committed SPEC-048/049", result["label"])
        self.assertTrue(result["byteIdenticalRepeat"])
        self.assertEqual(result["identityRetention"]["overBoundRecords"]["rate"], 1.0)
        self.assertEqual(result["identityRetention"]["unboundWithValueOrUnflagged"], 0)
        self.assertEqual(result["outcomeClassRetention"]["boundJournalAttempts"]["rate"], 1.0)
        self.assertEqual(result["outcomeClassRetention"]["infraErrorSeparation"]["denominator"], 6)
        self.assertEqual(result["redaction"]["canariesFoundInOutput"], 0)
        self.assertEqual(result["redaction"]["scoreOrVerdictKeys"], 0)
        self.assertIs(result["executionAuthorization"], False)

    def test_redaction_control_counts_a_leaked_string(self):
        """Control: a string that is in the output bytes is counted as a leak."""
        result = h1.measure(h1.synthetic_fixtures(), canaries=(*h1.CANARIES, "agent-braid-harness"))
        self.assertEqual(result["redaction"]["canariesFoundInOutput"], 1)

    def test_identity_control_counts_a_wrong_candidate(self):
        """Control: an expected candidate that differs from the span value is a miss."""
        fixtures = h1.synthetic_fixtures()
        bound = fixtures["expected"]["bound"]
        name = next(iter(bound))
        bound[name] = ("f" * 64, bound[name][1])
        result = h1.measure(fixtures)
        self.assertEqual(result["identityRetention"]["overBoundRecords"]["numerator"], 3)

    def test_outcome_control_counts_a_wrong_class(self):
        fixtures = h1.synthetic_fixtures()
        bound = fixtures["expected"]["bound"]
        name = next(iter(bound))
        bound[name] = (bound[name][0], "incorrect" if bound[name][1] != "incorrect" else "correct")
        result = h1.measure(fixtures)
        self.assertEqual(result["outcomeClassRetention"]["boundJournalAttempts"]["numerator"], 3)


if __name__ == "__main__":
    unittest.main()
