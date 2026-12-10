# SPDX-License-Identifier: AGPL-3.0-only
"""Tests of the local pilot's session and form boundary."""
import copy
import unittest
from unittest.mock import patch

from agent_braid.switchboard import HostError, OpenCode, label, supported, valid_answers


def question():
    return {"id": "frm_test", "sessionID": "ses_a",
            "metadata": {"kind": "question", "tool": {"messageID": "msg_1", "id": "call_1"}},
            "fields": [{"key": "q0", "type": "string", "options": [{"value": "A", "label": "A"}]}]}


class SwitchboardTests(unittest.TestCase):
    def setUp(self):
        self.host = OpenCode(1, "fixture")
        self.form = question()

    def test_exact_session_and_positive_kind(self):
        self.assertTrue(supported(self.form, "ses_a"))
        self.assertFalse(supported(self.form, "ses_b"))
        for kind in ("permission", "grant", "", None):
            self.form["metadata"]["kind"] = kind
            self.assertFalse(supported(self.form, "ses_a"))

    def test_unsupported_field_or_missing_tool(self):
        for key in ("hidden", "when", "external"):
            self.form["fields"][0][key] = True
            self.assertFalse(supported(self.form, "ses_a"))
            del self.form["fields"][0][key]
        del self.form["metadata"]["tool"]
        self.assertFalse(supported(self.form, "ses_a"))

    def test_validate_single_and_multi(self):
        fields = self.form["fields"]
        self.assertTrue(valid_answers(fields, {"q0": "A"}))
        for bad in ({}, {"q0": ["A"]}, {"q0": "B"}, {"q0": "A", "q1": "A"}):
            self.assertFalse(valid_answers(fields, bad))
        fields[0]["type"] = "multiselect"
        self.assertTrue(valid_answers(fields, {"q0": ["A"]}))
        self.assertFalse(valid_answers(fields, {"q0": ["A", "A"]}))

    def test_changed_or_settled_never_posts(self):
        changed = copy.deepcopy(self.form)
        changed["fields"][0]["options"] = [{"value": "B", "label": "B"}]
        for listed in ([], [changed]):
            with patch.object(self.host, "request", return_value=listed) as request:
                with self.assertRaises(HostError):
                    self.host.reply(("ses_a", "frm_test"), self.form, {"q0": "A"})
                self.assertEqual(request.call_count, 1)
                self.assertEqual(request.call_args.args[0], "GET")

    def test_failed_delivery_does_not_retry(self):
        with patch.object(self.host, "request", side_effect=[[self.form], HostError("lost"), []]) as request:
            with self.assertRaises(HostError):
                self.host.reply(("ses_a", "frm_test"), self.form, {"q0": "A"})
            self.assertEqual(self.host.pending(["ses_a"]), {})
            self.assertEqual([c.args[0] for c in request.call_args_list], ["GET", "POST", "GET"])

    def test_terminal_control_characters_removed(self):
        self.assertEqual(label("A\x1b\n\u202eB"), "AB")
