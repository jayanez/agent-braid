# SPDX-License-Identifier: AGPL-3.0-only
"""Tests of the local pilot's session and form boundary."""
import copy
import unittest
from unittest.mock import patch

from agent_braid.switchboard import (DeliveryUnknown, HostError, OpenCode, choose, label, name, reconcile, supported,
                                     valid_answers)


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

    def test_a_failing_session_does_not_hide_the_others(self):
        other = dict(question(), sessionID="ses_b", id="frm_b")

        def respond(method, path, body=None):
            if "/ses_a" in path:
                raise HostError("OpenCode returned HTTP 404")
            return [other] if path.endswith("/form") else {"title": "Review\x1b plan"}

        with patch.object(self.host, "request", side_effect=respond):
            pending, titles, failures = self.host.survey(["ses_a", "ses_b"])
            self.assertEqual(list(pending), [("ses_b", "frm_b")])
            self.assertEqual(list(failures), ["ses_a"])
            self.assertEqual(name("ses_b", titles), "Review plan (ses_b)")
            with self.assertRaises(HostError):  # the strict read used before a reply still fails as a whole
                self.host.pending(["ses_a", "ses_b"])

    def test_repeated_options_are_an_invalid_choice_before_any_request(self):
        self.form["fields"][0]["type"] = "multiselect"
        self.form["fields"][0]["options"].append({"value": "B", "label": "B"})
        with patch("builtins.input", return_value="1,1"), patch("builtins.print"):
            with self.assertRaises(ValueError):
                choose(self.form)
        with patch("builtins.input", return_value="1,2"), patch("builtins.print"):
            self.assertEqual(choose(self.form), {"q0": ["A", "B"]})

    def test_a_missing_title_falls_back_to_the_identifier(self):
        for answer in (HostError("x"), {"title": ""}, {"title": None}, {}, []):
            with patch.object(self.host, "request", side_effect=[answer] if isinstance(answer, Exception) else [answer]):
                self.assertIsNone(self.host.title("ses_a"))
        self.assertEqual(name("ses_a", {"ses_a": None}), "ses_a")

    def test_a_lost_reply_is_delivery_unknown_only_after_sending(self):
        with patch.object(self.host, "request", side_effect=[[self.form], HostError("lost")]):
            with self.assertRaises(DeliveryUnknown):
                self.host.reply(("ses_a", "frm_test"), self.form, {"q0": "A"})
        with patch.object(self.host, "request", side_effect=HostError("down")):
            with self.assertRaises(HostError) as caught:
                self.host.reply(("ses_a", "frm_test"), self.form, {"q0": "A"})
            self.assertNotIsInstance(caught.exception, DeliveryUnknown)

    def test_reconcile_keeps_unknown_until_a_session_read_settles_it(self):
        target = ("ses_a", "frm_test")
        uncertain = {target}
        notes = reconcile(uncertain, {}, {}, {"ses_a": HostError("down")})
        self.assertEqual(uncertain, {target})
        self.assertIn("delivery still unknown", notes[0])
        notes = reconcile(uncertain, {target: self.form}, {"ses_a": "Plan"}, {})
        self.assertEqual(uncertain, {target})  # pending when read does not settle a reply still in flight
        self.assertIn("delivery still unknown", notes[0])
        self.assertIn("may still arrive", notes[0])
        self.assertNotIn("did not arrive", notes[0])
        self.assertIn("Plan (ses_a)", notes[0])
        uncertain = {target}
        notes = reconcile(uncertain, {}, {}, {})
        self.assertEqual(uncertain, set())
        self.assertIn("no longer pending", notes[0])
        self.assertIn("someone else", notes[0])
