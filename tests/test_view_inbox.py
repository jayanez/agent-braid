# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-061 inbox amendment (REQ-037 to REQ-045): the pending-attention inbox, with synthetic envelopes.

No host runs here: the envelopes are written by hand in the closed shape of the amendment, and the proof events
are the recorded hook fixtures with their identifiers replaced.
"""
import contextlib
import io
import json
import re
import tempfile
import threading
import unittest
from pathlib import Path

from agent_braid import view_inbox, view_serve
from agent_braid.view_hooks import HookIngest
from agent_braid.view_inbox import Inbox
from agent_braid.view_ingest import IngestRefusal
from agent_braid.view_serve import ViewServer
from agent_braid.view_store import LoomStore
from tests.view_http_helpers import JSON, http_request, read_headers

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures/view/hooks"
WEB = ROOT / "integrations/agent-braid-view/web"
SECOND = 1_000_000_000
SENTINEL = "SENTINEL-inbox-text"


def turn_end(session="s1", **changes):
    return {"v": 1, "handler": "H3", "event": "Stop", "sessionId": session, "branch": "feature/a", **changes}


def question(session="s1", call="call-1", **changes):
    return {"v": 1, "handler": "H4", "event": "PreToolUse", "sessionId": session, "branch": "feature/a",
            "toolName": "AskUserQuestion", "toolUseId": call, **changes}


def approval(session="s1", tool="Bash", **changes):
    return {"v": 1, "handler": "H5", "event": "PermissionRequest", "sessionId": session, "branch": "feature/a",
            "toolName": tool, **changes}


def notification(kind, session="s1", **changes):
    return {"v": 1, "handler": "H6", "event": "Notification", "sessionId": session, "branch": "feature/a",
            "notificationType": kind, **changes}


def hook(event, session="s1", call=None, **changes):
    payload = {"hook_event_name": event, "session_id": session, **changes}
    if event == "PostToolUse":
        payload = {"tool_name": "AskUserQuestion", **payload}
    if call is not None:
        payload["tool_use_id"] = call
    return payload


class InboxCase(unittest.TestCase):
    show_text = False

    def setUp(self):
        self.now = 0
        self.store = LoomStore()
        self.hooks = HookIngest(self.store)
        self.inbox = Inbox(self.hooks.digest, show_text=self.show_text, clock=lambda: self.now)
        self.hooks.observer = self.inbox.observe

    def post(self, *envelopes):
        for envelope in envelopes:
            self.inbox.handle(envelope)

    def document(self):
        body, content_type = self.inbox.document()
        self.assertEqual(content_type, "application/json")
        return json.loads(body)

    def rows(self):
        return self.document()["rows"]

    def states(self):
        return [(row["type"], row["state"]) for row in self.rows()]

    def refused(self, envelope):
        with self.assertRaises(IngestRefusal) as caught:
            self.inbox.handle(envelope)
        self.assertEqual(caught.exception.status, 400)


class EnvelopeTests(InboxCase):
    """REQ-037 / SC-037: only the closed envelope is accepted."""

    def test_the_four_handlers_open_their_row_types(self):
        cases = [
            (question(), "question"), (approval(), "approval"), (turn_end(), "turn-ended"),
            (notification("permission_prompt"), "attention"), (notification("elicitation_dialog"), "form"),
            (notification("elicitation_url_dialog"), "form"), (notification("idle_prompt"), "idle"),
            (notification("agent_needs_input"), "idle"), (notification("agent_completed"), "finished"),
        ]
        for index, (envelope, row_type) in enumerate(cases):
            with self.subTest(row_type=row_type, index=index):
                self.post({**envelope, "sessionId": f"session-{index}"})
                self.assertEqual(self.states()[-1], (row_type, "pending"))
        self.assertEqual(set(view_inbox.ROW_TYPES), {row_type for _, row_type in cases})

    def test_the_two_elicitation_ends_are_accepted_and_open_nothing(self):
        self.post(notification("elicitation_complete"), notification("elicitation_response"))
        self.assertEqual(self.rows(), [])
        self.assertTrue(self.document()["reported"])

    def test_anything_outside_the_closed_shape_is_refused_and_counted(self):
        without = lambda envelope, name: {key: value for key, value in envelope.items() if key != name}
        bad = [
            None, [], "text", {}, json.loads((FIXTURES / "decision-pre-tool-use.json").read_text()),
            {**turn_end(), "cwd": "x"}, {**approval(), "message": "x"}, {**question(), "tool_input": {}},
            {**approval(), "toolUseId": "call-1"}, {**notification("idle_prompt"), "agentId": "a"},
            {**approval(), "text": "x"}, turn_end(v=2), turn_end(v=True), turn_end(v="1"),
            turn_end(handler="H1"), turn_end(handler=["H3"]), turn_end(event="SubagentStop"), question(event="PostToolUse"),
            turn_end(sessionId=""), turn_end(sessionId=7), turn_end(sessionId="x" * 257), turn_end(branch=7),
            question(toolName="Bash"), question(toolUseId=None), question(agentId=3), question(text=["x"]),
            approval(tool="a b"), approval(tool="x" * 129), approval(tool="../x"), approval(tool=None),
            notification("auth_success"), notification(None), notification(["idle_prompt"]),
            without(turn_end(), "sessionId"), without(question(), "toolUseId"), without(approval(), "toolName"),
            without(notification("idle_prompt"), "notificationType"),
        ]
        for index, envelope in enumerate(bad):
            with self.subTest(index=index):
                self.refused(envelope)
        self.assertEqual((self.rows(), self.document()["refused"]), ([], len(bad)))
        self.assertFalse(self.document()["reported"])

    def test_a_missing_or_unusable_branch_keeps_the_row_without_a_branch(self):
        envelopes = [turn_end("s0", branch=None), turn_end("s1", branch="a\nb"), turn_end("s2", branch="x" * 257),
                     {key: value for key, value in turn_end("s3").items() if key != "branch"}]
        self.post(*envelopes, turn_end("s4"))
        self.assertEqual([row["branch"] for row in self.rows()], [None, None, None, None, "feature/a"])


class LifecycleTests(InboxCase):
    """REQ-039 / SC-039: a row leaves only on proof, and nothing is ever answered."""

    def test_a_question_leaves_on_the_post_tool_use_of_the_same_call_and_session(self):
        self.post(question(call="call-1"))
        self.hooks.handle(hook("PostToolUse", call="call-2"))
        self.hooks.handle(hook("PostToolUse"))
        self.hooks.handle(hook("PostToolUse", session="s2", call="call-1"))
        self.assertEqual(self.states(), [("question", "pending")])
        self.hooks.handle(hook("PostToolUse", call="call-1"))
        self.assertEqual(self.rows(), [])

    def test_a_post_tool_use_without_a_usable_call_id_removes_nothing(self):
        self.post(question(), approval("s2"), notification("permission_prompt", "s3"), notification("elicitation_dialog", "s4"))
        before = self.states()
        for session in ("s1", "s2", "s3", "s4"):
            self.hooks.handle(hook("PostToolUse", session))
            for call in (7, "", ["call-1"]):
                self.hooks.handle(hook("PostToolUse", session, call=call))
        self.assertEqual(self.states(), before)

    def test_a_question_envelope_that_arrives_after_its_own_proof_opens_a_row_that_stays(self):
        self.hooks.handle(hook("PostToolUse", call="call-1"))
        self.post(question(call="call-1"))
        self.hooks.handle(hook("PostToolUse", call="call-2"))
        self.assertEqual(self.states(), [("question", "pending")])  # a known limit, stated in the implementation notes
        self.hooks.handle(hook("SessionEnd"))
        self.assertEqual(self.rows(), [])

    def test_an_unconfirmed_question_still_leaves_on_its_proof(self):
        self.post(question(), turn_end())
        self.hooks.handle(hook("PostToolUse", call="call-1"))
        self.assertEqual(self.rows(), [])

    def test_a_turn_end_makes_the_open_matters_unconfirmed_and_removes_none(self):
        self.post(question(), approval(), notification("elicitation_dialog"), approval("s2"))
        self.post(turn_end())
        self.assertEqual(self.states(), [("question", "unconfirmed"), ("approval", "unconfirmed"),
                                         ("form", "unconfirmed"), ("approval", "pending"), ("turn-ended", "pending")])

    def test_a_turn_end_makes_an_attention_row_unconfirmed(self):
        self.post(notification("permission_prompt"), turn_end())
        self.assertEqual(self.states(), [("attention", "unconfirmed"), ("turn-ended", "pending")])

    def test_another_question_of_the_same_agent_makes_the_earlier_one_unconfirmed(self):
        self.post(question(call="c1"), question(call="c2", agentId="agent-1"), question("s2", call="c3"))
        self.assertEqual([state for _, state in self.states()], ["pending"] * 3)
        self.post(question(call="c4"))
        self.assertEqual([state for _, state in self.states()], ["unconfirmed", "pending", "pending", "pending"])
        self.post(question(call="c5", agentId="agent-1"))
        self.assertEqual([state for _, state in self.states()],
                         ["unconfirmed", "unconfirmed", "pending", "pending", "pending"])

    def test_the_same_question_posted_twice_is_one_row(self):
        self.post(question(), question())
        self.assertEqual(self.states(), [("question", "pending")])

    def test_host_notifications_never_change_an_open_matter(self):
        self.post(question(), approval("s2"), notification("elicitation_dialog", "s3"),
                  notification("permission_prompt", "s4"))
        before = self.states()
        for session in ("s1", "s2", "s3", "s4"):
            self.post(notification("idle_prompt", session))
        self.assertEqual(self.states()[:4], before)
        self.post(notification("permission_prompt", "s1"), notification("permission_prompt", "s2"))
        self.assertEqual([item for item in self.states() if item[0] != "idle"], before)

    def test_a_permission_prompt_opens_a_row_only_without_an_open_approval_or_question(self):
        self.post(approval(), notification("permission_prompt"))
        self.assertEqual(self.states(), [("approval", "pending")])
        self.post(turn_end(), notification("permission_prompt"))
        self.assertEqual(self.states(), [("approval", "unconfirmed"), ("attention", "pending")])

    def test_a_session_holds_one_pending_attention_row(self):
        self.post(notification("permission_prompt"))
        self.now += 5 * SECOND
        self.post(notification("permission_prompt"), notification("permission_prompt"), notification("permission_prompt", "s2"))
        self.assertEqual(self.states(), [("attention", "pending")] * 2)
        self.assertEqual(self.rows()[0]["waitingMs"], 5_000)  # the first one stays, with its waiting time
        self.post(turn_end(), notification("permission_prompt"), notification("permission_prompt"))
        self.assertEqual(self.states(), [("attention", "unconfirmed"), ("attention", "pending"), ("attention", "pending")])

    def test_age_alone_changes_nothing(self):
        self.post(question())
        self.now += 3600 * SECOND
        self.assertEqual(self.states(), [("question", "pending")])
        self.assertEqual(self.rows()[0]["waitingMs"], 3_600_000)

    def test_an_approval_stays_after_a_post_tool_use_and_leaves_at_the_session_end(self):
        self.post(approval(), notification("elicitation_dialog"), turn_end(), approval("s2"))
        self.hooks.handle(hook("PostToolUse", call="call-1"))
        self.assertEqual(self.states(), [("approval", "unconfirmed"), ("form", "unconfirmed"), ("approval", "pending")])
        self.hooks.handle(hook("SessionEnd"))
        self.assertEqual(self.states(), [("approval", "pending")])

    def test_quiet_rows_leave_on_any_later_event_of_their_session_on_either_route(self):
        openers = (turn_end(), notification("idle_prompt"), notification("agent_completed"))
        for opener in openers:
            for later in (lambda: self.post(approval()), lambda: self.hooks.handle(hook("SessionStart")),
                          lambda: self.hooks.handle(hook("PostToolUse"))):
                self.setUp()
                self.post(opener, turn_end("s2"))
                later()
                kept = [row["type"] for row in self.rows() if row["type"] != "approval"]
                self.assertEqual(kept, ["turn-ended"], opener)  # only the other session's row

    def test_an_event_of_a_subagent_does_not_remove_the_rows_of_the_main_agent(self):
        later = (lambda: self.hooks.handle(hook("SubagentStart", agent_id="a1")),
                 lambda: self.hooks.handle(hook("SubagentStop", agent_id="a1")),
                 lambda: self.hooks.handle(hook("PostToolUse", agent_id="a1")),
                 lambda: self.post(question(agentId="a1")))
        for index, event in enumerate(later):
            with self.subTest(index):
                self.setUp()
                self.post(turn_end())
                event()
                self.assertIn(("turn-ended", "pending"), self.states())

    def test_the_answer_of_a_subagents_question_still_removes_its_row(self):
        self.post(turn_end(), question(agentId="a1", toolUseId="call-9"))
        self.hooks.handle(hook("PostToolUse", call="call-9", agent_id="a1"))
        self.assertEqual(self.states(), [("turn-ended", "pending")])

    def test_a_session_holds_one_turn_ended_row(self):
        self.post(turn_end(), turn_end())
        self.assertEqual(self.states(), [("turn-ended", "pending")])

    def test_only_the_two_states_exist_and_nothing_says_answered(self):
        self.post(question(), approval(), turn_end(), notification("agent_completed", "s2"))
        self.assertLessEqual({state for _, state in self.states()}, {"pending", "unconfirmed"})
        self.assertNotIn("answered", self.inbox.document()[0].decode())


class DocumentTests(InboxCase):
    """REQ-038, REQ-041, REQ-043, REQ-044, REQ-045, server half."""

    def test_rows_are_oldest_first_with_type_session_and_waiting_time(self):
        self.post(question("a"))
        self.now += 5 * SECOND
        self.post(approval("b"))
        self.now += 7 * SECOND
        self.post(turn_end("c"))
        self.now += SECOND
        rows = self.rows()
        self.assertEqual([(row["type"], row["waitingMs"], row["sessionId"]) for row in rows], [
            ("question", 13_000, self.hooks.digest("session", "a")),
            ("approval", 8_000, self.hooks.digest("session", "b")),
            ("turn-ended", 1_000, self.hooks.digest("session", "c"))])
        self.assertEqual([row["toolName"] for row in rows], ["AskUserQuestion", "Bash", None])
        self.assertEqual(len({row["id"] for row in rows}), 3)
        self.assertEqual(set(rows[0]), {"id", "type", "state", "toolName", "sessionId", "branch", "waitingMs"})

    def test_the_inbox_holds_256_rows_keeps_the_oldest_and_counts_the_rest(self):
        self.post(*(approval(f"s{index}", tool=f"tool-{index}") for index in range(300)))
        document = self.document()
        self.assertEqual((len(document["rows"]), document["notHeld"]), (256, 44))
        self.assertEqual((document["rows"][0]["toolName"], document["rows"][-1]["toolName"]), ("tool-0", "tool-255"))

    def test_the_document_states_what_it_cannot_see(self):
        empty = self.document()
        self.assertIs(empty["executionAuthorization"], False)
        self.assertFalse(empty["reported"])
        self.assertEqual(empty["notObservedRowTypes"], ["form", "finished"])
        self.assertEqual(empty["observedHostVersion"], "2.1.358")
        self.assertEqual(empty["hostsNotReported"], ["codex", "opencode"])
        self.assertEqual(empty["statements"], ["noneReported", *view_inbox.ALWAYS_STATED])
        self.post(turn_end())
        self.assertEqual(self.document()["statements"], list(view_inbox.ALWAYS_STATED))

    def test_a_session_known_only_from_viewer_events_has_no_inbox_connection(self):
        self.hooks.handle(hook("PostToolUse", session="known"))
        self.post(turn_end("reporting"))
        self.hooks.handle(hook("SessionStart", session="reporting"))
        self.assertEqual(self.document()["sessionsWithoutInbox"], [self.hooks.digest("session", "known")])
        self.post(turn_end("known"))
        self.assertEqual(self.document()["sessionsWithoutInbox"], [])
        self.hooks.handle(hook("PostToolUse", session="third"))
        self.hooks.handle(hook("SessionEnd", session="third"))
        self.assertEqual(self.document()["sessionsWithoutInbox"], [])

    def test_the_known_sessions_are_bounded_and_a_reporting_one_is_never_listed(self):
        limit = view_inbox.MAX_SESSIONS
        for index in range(limit):
            self.inbox.observe("PostToolUse", f"{index:016x}", None)
        self.post(turn_end("late"))
        self.inbox.observe("PostToolUse", self.hooks.digest("session", "late"), None)
        document = self.document()
        self.assertEqual((len(document["sessionsWithoutInbox"]), document["sessionsNotTracked"]), (limit, True))
        self.assertNotIn(self.hooks.digest("session", "late"), document["sessionsWithoutInbox"])

    def test_identifiers_are_salted_like_the_hook_route_and_differ_between_runs(self):
        self.post(question("raw-session", call="raw-call", agentId="raw-agent"))
        self.hooks.handle(hook("PostToolUse", session="raw-session"))
        body = self.inbox.document()[0].decode()
        for raw in ("raw-session", "raw-call", "raw-agent"):
            self.assertNotIn(raw, body)
        lane = next(event["data"]["strandId"] for event in self.store.replay() if event["kind"] == "strand.open")
        self.assertEqual(self.rows()[0]["sessionId"], lane)
        other = Inbox(HookIngest(LoomStore()).digest)
        other.handle(question("raw-session"))
        self.assertNotEqual(json.loads(other.document()[0])["rows"][0]["sessionId"], lane)

    def test_text_is_discarded_while_the_switch_is_off(self):
        self.post(question(text=SENTINEL), question("s2", call="c2", text="a\x00b"))
        self.assertEqual([row for row in self.rows() if "textNotKept" in row], [])
        self.assertNotIn(SENTINEL, repr(vars(self.inbox)) + repr(self.inbox._rows) + self.inbox.document()[0].decode())
        self.assertFalse(self.document()["questionText"])

    def test_concurrent_posts_are_all_counted(self):
        def work(prefix):
            self.post(*(approval(f"{prefix}-{index}") for index in range(50)))
        threads = [threading.Thread(target=work, args=(name,)) for name in "abcdefgh"]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        document = self.document()
        self.assertEqual((len(document["rows"]), document["notHeld"]), (256, 144))


class QuestionTextTests(InboxCase):
    """The viewer half of REQ-040: text only with `serve --inbox-text`, bounded, gone with its row."""
    show_text = True

    def test_text_is_returned_bounded_and_leaves_with_its_row(self):
        self.post(question(text="q" * 5000), question("s2", call="c2"))
        rows = self.rows()
        self.assertEqual((rows[0]["text"], "text" in rows[1]), ("q" * 2000, False))
        self.assertTrue(self.document()["questionText"])
        self.hooks.handle(hook("PostToolUse", call="call-1"))
        self.assertNotIn("qqq", repr(self.inbox._rows))

    def test_line_breaks_and_tabs_become_spaces(self):
        self.post(question(text="One?\nTwo?\r\nThree?\rFour?\tFive?\n"), question("s2", call="c2", text="\n" + "q" * 2001))
        self.assertEqual([row["text"] for row in self.rows()], ["One? Two? Three? Four? Five?", "q" * 2000])

    def test_text_that_breaks_the_free_text_rule_is_dropped_and_its_row_says_so(self):
        for index, text in enumerate(("a\u202eb", "\ud800", "a\x00b", "a\x1b[31mb", "a\x0bb", "\x1ca", "a\x85b")):
            self.post(question(f"s{index}", call=f"c{index}", text=text))
        rows = self.rows()
        self.assertEqual([(row["type"], "text" in row, row.get("textNotKept")) for row in rows], [("question", False, True)] * 7)

    def test_a_text_with_characters_nobody_sees_is_not_kept(self):
        unseen = "\u00ad\u061c\u200b\u200e\u200f\u2028\u2029\u2060\u2064\u206a\ufeff\U000e0001\U000e007f"
        for index, character in enumerate(unseen):
            self.post(question(f"s{index}", call=f"c{index}", text=f"Allow{character}it?"))
        self.assertEqual([(row["type"], "text" in row, row.get("textNotKept")) for row in self.rows()], [("question", False, True)] * len(unseen))

    def test_the_joiners_that_scripts_and_emoji_need_are_kept(self):
        text = "\U0001f469\u200d\U0001f4bb \u0645\u06cc\u200c\u062e\u0648\u0627\u0647\u0645?"
        self.post(question(text=text))
        self.assertEqual(self.rows()[0]["text"], text)

    def test_a_text_leaves_when_its_row_becomes_unconfirmed_and_the_row_stays(self):
        """REQ-039 keeps the row without proof. Its text would otherwise stay until the viewer stops."""
        self.post(question(text=SENTINEL), question(call="c2", text="next"))
        self.assertEqual([(row["state"], row.get("text")) for row in self.rows()], [("unconfirmed", None), ("pending", "next")])
        self.post(turn_end())
        self.assertEqual([(row["type"], row["state"], row.get("text")) for row in self.rows()],
                         [("question", "unconfirmed", None), ("question", "unconfirmed", None), ("turn-ended", "pending", None)])
        self.assertNotIn(SENTINEL, repr(self.inbox._rows))

    def test_a_row_without_a_question_text_does_not_say_that_one_was_lost(self):
        self.post(question("s1"), question("s2", call="c2", text=""), question("s3", call="c3", text=" \n "), approval("s4"))
        self.assertEqual([("text" in row, "textNotKept" in row) for row in self.rows()], [(False, False)] * 4)


class ServerCase(unittest.TestCase):
    show_text = False

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = LoomStore()
        self.hooks = HookIngest(self.store)
        self.inbox = Inbox(self.hooks.digest, show_text=self.show_text)
        self.hooks.observer = self.inbox.observe
        self.counted = []
        self.server = ViewServer(
            self.store, Path(self.tmp.name) / "run", names_inventory=self.hooks.dropped_names,
            ingest_handlers={view_serve.HOOK_PATH: self.hooks.handle, view_serve.INBOX_HOOK_PATH: self.inbox.handle},
            read_handlers={view_serve.INBOX_PATH: self.inbox.document},
            earlier_hook=self.inbox.earlier_hook,
            usage=lambda *item: self.counted.append(item))
        thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        thread.start()
        self.addCleanup(self.stop, thread)
        self.bearer = {**JSON, "Authorization": f"Bearer {self.server.token_path.read_text()}"}

    def stop(self, thread):
        self.server.shutdown()
        self.server.server_close()
        thread.join(5)

    def request(self, method, path, headers=None, body=None):
        return http_request(self.server.port, method, path, headers, body, runtime=self.server.token_path.parent)

    def post(self, payload, path=view_serve.INBOX_HOOK_PATH, headers=None):
        body = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        status, _, data = self.request("POST", path, headers or self.bearer, body)
        return status, data


class RouteTests(ServerCase):
    def test_only_a_valid_envelope_opens_a_row_and_every_body_is_empty(self):
        raw = json.loads((FIXTURES / "decision-pre-tool-use.json").read_text())
        oversized = {**question("s2"), "text": "x" * view_serve.INBOX_BODY_LIMIT}
        results = [self.post(item) for item in (
            question(), {**question("s2"), "cwd": "/x"}, oversized, turn_end(event="SubagentStop"), raw, b"not json")]
        self.assertEqual(results, [(204, b""), (400, b""), (413, b""), (400, b""), (400, b""), (400, b"")])
        self.assertEqual(self.post(raw, view_serve.HOOK_PATH), (403, b""))
        document = json.loads(self.request("GET", "/pending", read_headers(self.server.port, self.server.open_url))[2])
        self.assertEqual((len(document["rows"]), document["refused"]), (1, 3))
        self.assertEqual(self.store.stats()["headSeq"], 0)

    def test_the_existing_checks_hold_on_both_routes(self):
        cookie = read_headers(self.server.port, self.server.open_url)
        body = json.dumps(question()).encode()
        host = f"127.0.0.1:{self.server.port}"
        cases = [
            ("POST", "/hook/pending", JSON, 404), ("POST", "/hook/pending", {**JSON, **cookie}, 404),
            ("POST", "/hook/pending", {**JSON, "Authorization": "Bearer wrong"}, 404),
            ("PUT", "/hook/pending", self.bearer, 405),
            ("POST", "/hook/pending", {**self.bearer, "Host": "example.test"}, 403),
            ("POST", "/hook/pending", {**self.bearer, "Origin": "http://example.test"}, 403),
            ("POST", "/hook/pending", {**self.bearer, "Sec-Fetch-Site": "cross-site"}, 403),
            ("POST", "/hook/pending", {**self.bearer, "Content-Type": "text/plain"}, 415),
            ("GET", "/pending", {}, 404), ("GET", "/pending", self.bearer, 404),
            ("POST", "/pending", {**JSON, **cookie}, 405), ("DELETE", "/pending", cookie, 405),
            ("GET", "/pending", {**cookie, "Origin": "http://example.test"}, 403),
            ("GET", "/pending", {**cookie, "Sec-Fetch-Site": "cross-site"}, 403),
            ("GET", "/pending", {**cookie, "Origin": f"http://{host}"}, 200),
        ]
        for method, path, headers, expected in cases:
            with self.subTest(method=method, path=path, headers=sorted(headers)):
                status, _, data = self.request(method, path, headers, body if method in ("POST", "PUT") else None)
                self.assertEqual(status, expected)
                if path == "/hook/pending":
                    self.assertEqual(data, b"")
        self.assertEqual(json.loads(self.inbox.document()[0])["rows"], [])

    def test_a_pending_answer_is_not_stored_by_the_browser_and_authorizes_nothing(self):
        cookie = read_headers(self.server.port, self.server.open_url)
        status, response, data = self.request("GET", "/pending", cookie)
        self.assertEqual((status, response.getheader("Cache-Control"), response.getheader("Content-Type")),
                         (200, "no-store", "application/json"))
        self.assertIs(json.loads(data)["executionAuthorization"], False)

    def test_a_handler_failure_is_a_refusal_status_with_an_empty_body(self):
        self.server.ingest_handlers[view_serve.INBOX_HOOK_PATH] = lambda envelope: 1 / 0
        self.assertEqual(self.post(question()), (503, b""))

    def test_the_inbox_routes_add_no_usage_count(self):
        self.counted.clear()
        self.post(question())
        self.post({})
        self.assertEqual(self.counted, [])

    def test_no_route_answers_or_decides(self):
        routes = [route for _, route, _ in view_serve.ROUTES]
        self.assertEqual([route for route in routes if re.search("answer|approve|deny|grant|reply|decide", route)], [])
        self.assertIn(("POST", "/hook/pending", "ingest token"), view_serve.ROUTES)
        self.assertIn(("GET", "/pending", "read cookie and view key"), view_serve.ROUTES)


class SentinelMixin:
    def test_the_sentinel_is_only_in_the_pending_answer_and_only_with_the_switch(self):
        cookie = read_headers(self.server.port, self.server.open_url)
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            self.assertEqual(self.post(question(text=SENTINEL)), (204, b""))
            self.assertEqual(self.post({**question("s2"), "options": [SENTINEL]}), (400, b""))
            pending = self.request("GET", "/pending", cookie)[2].decode()
            snapshot = self.request("GET", "/snapshot", cookie)[2].decode()
            alone = self.request("GET", "/pending", {"Cookie": cookie["Cookie"]})
        self.assertEqual(SENTINEL in pending, self.show_text)
        self.assertEqual((alone[0], alone[2]), (404, b""))  # another local web server can hold the cookie, and not the key
        self.assertNotIn(SENTINEL, snapshot + output.getvalue() + json.dumps(self.store.replay()) + repr(self.counted))
        for path in Path(self.tmp.name).rglob("*"):
            if path.is_file():
                self.assertNotIn(SENTINEL.encode(), path.read_bytes())


class SentinelOffTests(SentinelMixin, ServerCase):
    pass


class SentinelOnTests(SentinelMixin, ServerCase):
    show_text = True


if __name__ == "__main__":
    unittest.main()
