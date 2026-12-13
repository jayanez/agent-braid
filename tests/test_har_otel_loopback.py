# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-086 T013: loopback receipt listener and procedure (procedure_007, procedure_015)."""
from __future__ import annotations

import json
import unittest
from unittest import mock

from scripts import har_otel_loopback as lb

SECRET_NAMES = ("invoke_agent agent-braid-harness", "sha256:")


class ReceiverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.steps = lb.receipt()

    def test_derive_sends_nothing_and_ack_export_sends_once(self):
        steps = self.steps
        self.assertEqual(steps["deriveOnlySendsNothing"], {"requests": 0, "pending": 1})
        ack = steps["ackExport"]
        self.assertEqual((ack["firstPass"]["sent"], ack["secondPass"]["sent"], ack["pending"]), (1, 0, 0))
        self.assertEqual(ack["receiver"]["requests"], 1)
        self.assertEqual(ack["receiver"]["duplicateSpanIds"], 0)

    def test_withheld_acknowledgement_keeps_pending_and_counts_duplicates(self):
        withheld = self.steps["withheldAcknowledgement"]
        self.assertEqual([a["outcome"] for a in withheld["attempts"]], ["stopped", "stopped"])
        self.assertEqual(withheld["pending"], 1)
        receiver = withheld["receiver"]
        spans = self.steps["spansInFile"]
        self.assertEqual((receiver["requests"], receiver["bodiesStored"]), (2, 2))
        self.assertEqual((receiver["spanIdsReceived"], receiver["distinctSpanIds"],
                          receiver["duplicateSpanIds"]), (2 * spans, spans, spans))
        retry = self.steps["retryAfterWithheld"]
        self.assertTrue(retry["sameSpanIdsAsWithheld"])
        self.assertEqual((retry["pass"]["sent"], retry["pending"]), (1, 0))

    def test_refusal_redirect_and_host_name_leave_pending(self):
        for key in ("refuseListener", "redirectListener"):
            self.assertEqual(self.steps[key]["pending"], 1, key)
            self.assertEqual(self.steps[key]["receiver"]["requests"], 1, key)
        self.assertEqual(self.steps["redirectListener"]["receiver"]["statuses"], [307])
        name = self.steps["hostNameRefused"]
        self.assertEqual((name["pass"]["outcome"], name["receiverRequests"], name["pending"]), ("refused", 0, 1))

    def test_receipt_keeps_names_and_counts_only(self):
        text = json.dumps(self.steps)
        for value in lb.har_otel_h1.CANARIES:
            self.assertNotIn(value, text)
        for item in SECRET_NAMES:
            self.assertNotIn(item, text)
        receiver = self.steps["ackExport"]["receiver"]
        self.assertIn("agent_braid.execution_authorization", receiver["spanAttributeNames"])
        self.assertNotIn("agent_braid.score", receiver["spanAttributeNames"])


class ControlTests(unittest.TestCase):
    def test_listener_binds_loopback_and_unknown_mode_refuses(self):
        with lb.Receiver("ack") as receiver:
            self.assertEqual(receiver.server.server_address[0], "127.0.0.1")
        with self.assertRaises(ValueError):
            lb.Receiver("other")

    def test_control_a_receiver_that_acknowledges_would_clear_pending(self):
        """Control: the withheld-acknowledgement result depends on the missing response."""
        data = lb._fixture_bytes()
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            store = lb.SpanStore(Path(tmp) / "spans")
            store.write(data)
            with lb.Receiver("ack") as receiver:
                lb._export(receiver.url, store)
            self.assertEqual(lb._pending(store), 0)

    def test_sender_is_the_existing_export_path(self):
        with mock.patch.object(lb, "export", side_effect=lb.StoreError("endpoint-not-loopback")):
            self.assertEqual(lb._export("http://127.0.0.1:1/", None)["outcome"], "refused")


if __name__ == "__main__":
    unittest.main()
