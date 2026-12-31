# SPDX-License-Identifier: AGPL-3.0-only
"""The pending-attention inbox of the activity viewer: which agents wait for a person (SPEC-061, REQ-037 to REQ-045).

`Inbox.handle` is the ingest handler of `/hook/pending`, `Inbox.document` the read handler of `/pending`, and
`Inbox.observe` receives what `/hook/claude` accepted (`HookIngest.observer`), because the proof that a matter is
over arrives there. The contract is specs/061-activity-viewer/amendment-inbox-20261224.md:

* It only notifies. Nothing here answers, approves or denies, no row is ever "answered", and every document says
  `executionAuthorization: false`.
* Only the closed envelope is accepted. Anything else, a raw hook payload among them, is refused with 400 and counted.
* A row leaves on an event that proves its matter is over, never by age. Without proof it stays `pending` or becomes
  `unconfirmed`. A turn end is not proof for a question, an approval, an attention or a form row.
* Everything lives in this object: at most `MAX_ROWS` rows (the oldest are kept, the rest are counted) and at most
  `MAX_TEXT_LENGTH` characters of question text per row, discarded on arrival unless `show_text` is on. Line breaks and
  tabs in it become spaces; a text that still breaks the free-text rule, or has characters nobody sees, is not kept, and
  its row says so. A row that becomes `unconfirmed` loses its text.
"""
from __future__ import annotations

import json
import re
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable

from agent_braid import host_registry
from agent_braid.view_hooks import QUESTION_TOOL, _identifier, _text
from agent_braid.view_ingest import IngestRefusal

SCHEMA_VERSION = "agent-braid-view-pending/v0.1"
MAX_ROWS = 256
MAX_TEXT_LENGTH = 2000
MAX_SESSIONS = 256  # sessions remembered to say which ones never reported here
# Rows about a matter a person has to settle; the other row types are quiet and leave on any later event of the main agent.
MATTER_TYPES = ("question", "approval", "attention", "form")
ROW_TYPES = (*MATTER_TYPES, "idle", "turn-ended", "finished")
# The row each registered notification type opens; None opens nothing (the end of a form was never observed).
NOTIFICATION_ROWS = {
    "permission_prompt": "attention", "elicitation_dialog": "form", "elicitation_url_dialog": "form",
    "idle_prompt": "idle", "agent_needs_input": "idle", "agent_completed": "finished",
    "elicitation_complete": None, "elicitation_response": None,
}
# handler: (event, required fields, optional fields) beyond the common ones
_HANDLERS: dict[str, tuple[str, frozenset[str], frozenset[str]]] = {
    "H3": ("Stop", frozenset(), frozenset()),
    "H4": ("PreToolUse", frozenset({"toolName", "toolUseId"}), frozenset({"agentId", "text"})),
    "H5": ("PermissionRequest", frozenset({"toolName"}), frozenset()),
    "H6": ("Notification", frozenset({"notificationType"}), frozenset()),
}
_REQUIRED = frozenset({"v", "handler", "event", "sessionId"})
_TOOL_NAME = re.compile(r"[A-Za-z0-9_.-]{1,128}")
_LINE_BREAK_OR_TAB = re.compile(r"\r\n|[\r\n\t]")
# Characters nobody sees, which can change or hide what a question says. Not U+200C and U+200D: some scripts and emoji need them.
_UNSEEN = re.compile("[\u00ad\u061c\u200b\u200e\u200f\u2028\u2029\u2060-\u2064\u206a-\u206f\ufeff\U000e0000-\U000e007f]")

# What the inbox cannot see, as codes; the page holds the fixed wording (`inbox.say.<code>` in strings.js).
ALWAYS_STATED = ("sinceStart", "unregistered", "withoutHooks", "denial", "timing", "documented", "printMode", "noName")
EARLIER_HOOKS = "earlierHooks"  # stated once such a hook has come
OBSERVED_HOST_VERSION = "2.1.358"  # the host probe of SPEC-094
NOT_OBSERVED_ROW_TYPES = ("form", "finished")
HOSTS_NOT_REPORTED = tuple(item.id for item in host_registry.HOSTS if item.id != "claude-code")


@dataclass
class _Row:
    id: int
    type: str
    session: str
    opened: int
    branch: str | None
    tool_name: str | None = None
    agent: str | None = None
    tool_use: str | None = None
    text: str | None = None
    text_not_kept: bool = False
    state: str = "pending"

    def unconfirm(self) -> None:
        """Later activity, and no proof. The row stays (REQ-039); its text does not, because nothing may ever prove that it is over."""
        self.state, self.text = "unconfirmed", None


class Inbox:
    """The rows in process memory. `digest(kind, value)` is `HookIngest.digest`, so both routes salt alike."""

    def __init__(self, digest: Callable[[str, str], str], *, show_text: bool = False,
                 clock: Callable[[], int] = time.monotonic_ns) -> None:
        self._digest = digest
        self._show_text = show_text
        self._clock = clock
        self._lock = threading.Lock()
        self._rows: list[_Row] = []  # in arrival order, so oldest first
        self._sessions: dict[str, bool] = {}  # salted session -> whether it has reported here
        self._sessions_not_tracked = False
        self._reported = False
        self._next_id = 1
        self._not_held = 0
        self._refused = 0
        self._earlier_hooks = False

    def earlier_hook(self) -> None:
        """A hook of an earlier version posted to the port, where it is refused: the page says what to do."""
        with self._lock:
            self._earlier_hooks = True

    def handle(self, envelope: Any) -> None:
        """Take one envelope. Raises IngestRefusal(400) for anything outside the closed shape."""
        try:
            fields = self._parse(envelope)
        except IngestRefusal:
            with self._lock:
                self._refused += 1
            raise
        with self._lock:
            self._reported = True
            self._remember(fields["session"], True)
            if fields["agent"] is None:
                self._drop_quiet(fields["session"])
            self._apply(envelope["handler"], envelope.get("notificationType"), fields)

    def observe(self, event: str, session: str, tool_use: str | None, subagent: bool = False) -> None:
        """An event `/hook/claude` accepted, with identifiers already salted: the only proof that ends a matter. A subagent's
        event proves nothing about the main agent, so its quiet rows stay: the host's internal agents stop after the turn has ended."""
        with self._lock:
            if event == "SessionEnd":
                self._rows = [row for row in self._rows if row.session != session]
                self._sessions.pop(session, None)
                return
            self._remember(session, False)
            if not subagent:
                self._drop_quiet(session)
            if event == "PostToolUse" and tool_use is not None:
                self._rows = [row for row in self._rows if (row.session, row.tool_use) != (session, tool_use)]

    def document(self) -> tuple[bytes, str]:
        """The body of `GET /pending` and its content type."""
        with self._lock:
            now = self._clock()
            value = {
                "schemaVersion": SCHEMA_VERSION, "executionAuthorization": False,
                "rows": [self._public(row, now) for row in self._rows],
                "maxRows": MAX_ROWS, "notHeld": self._not_held, "refused": self._refused, "questionText": self._show_text,
                "reported": self._reported,
                "statements": [*((EARLIER_HOOKS,) if self._earlier_hooks else ()),
                               *(() if self._reported else ("noneReported",)), *ALWAYS_STATED],
                "sessionsWithoutInbox": [session for session, reported in self._sessions.items() if not reported],
                "sessionsNotTracked": self._sessions_not_tracked,
                "notObservedRowTypes": NOT_OBSERVED_ROW_TYPES, "observedHostVersion": OBSERVED_HOST_VERSION,
                "hostsNotReported": HOSTS_NOT_REPORTED,
            }
        return json.dumps(value).encode("ascii"), "application/json"

    # -- internals ---------------------------------------------------------------------------

    def _parse(self, envelope: Any) -> dict[str, Any]:
        """The salted and bounded fields of a valid envelope."""
        if not isinstance(envelope, dict) or type(envelope.get("v")) is not int or envelope["v"] != 1:
            raise IngestRefusal(400)
        handler = envelope.get("handler")
        if not isinstance(handler, str) or handler not in _HANDLERS:
            raise IngestRefusal(400)
        event, required, optional = _HANDLERS[handler]
        if envelope.get("event") != event or not _REQUIRED | required <= set(envelope) \
                or not set(envelope) <= _REQUIRED | required | optional | {"branch"}:
            raise IngestRefusal(400)
        # The sender always states a branch, but a detached worktree has none: the row matters more than its label.
        branch, tool, kind = envelope.get("branch"), envelope.get("toolName"), envelope.get("notificationType")
        text = envelope.get("text", "")
        if not isinstance(branch, (str, type(None))) or not isinstance(text, str) \
                or "toolName" in required and not (isinstance(tool, str) and _TOOL_NAME.fullmatch(tool)) \
                or handler == "H4" and tool != QUESTION_TOOL \
                or handler == "H6" and not (isinstance(kind, str) and kind in NOTIFICATION_ROWS):
            raise IngestRefusal(400)
        # With the switch off the text is discarded here, before anything looks at it.
        text = _LINE_BREAK_OR_TAB.sub(" ", text).strip(" ")[:MAX_TEXT_LENGTH] if self._show_text else ""
        kept = None if _UNSEEN.search(text) else _text(text, MAX_TEXT_LENGTH)
        return {
            "session": self._salted("session", envelope["sessionId"]), "branch": _text(branch), "tool_name": tool,
            "tool_use": self._salted("tool-use", envelope["toolUseId"]) if "toolUseId" in envelope else None,
            "agent": self._salted("agent", envelope["agentId"]) if "agentId" in envelope else None,
            "text": kept, "text_not_kept": bool(text) and kept is None,
        }

    def _salted(self, kind: str, value: Any) -> str:
        identifier = _identifier(value)
        if identifier is None:
            raise IngestRefusal(400)
        return self._digest(kind, identifier)

    def _apply(self, handler: str, notification: str | None, fields: dict[str, Any]) -> None:
        own = [row for row in self._rows if row.session == fields["session"]]
        if handler == "H3":
            for row in own:  # `_drop_quiet` left only matters: activity that proves nothing about them
                row.unconfirm()
            self._open("turn-ended", fields)
        elif handler == "H4":
            if any(row.tool_use == fields["tool_use"] for row in own):
                return  # the same call reported twice
            for row in own:
                if row.type == "question" and row.agent == fields["agent"]:
                    row.unconfirm()
            self._open("question", fields)
        elif handler == "H5":
            self._open("approval", fields)
        else:
            row_type = NOTIFICATION_ROWS[notification or ""]
            if row_type == "attention" and any(row.state == "pending" and row.type in ("approval", "question", "attention")
                                               for row in own):
                return  # the host's own notice about a matter that already has a row, or one more of the same notice
            if row_type is not None:
                self._open(row_type, fields)

    def _open(self, row_type: str, fields: dict[str, Any]) -> None:
        if len(self._rows) >= MAX_ROWS:
            self._not_held += 1
            return
        self._rows.append(_Row(id=self._next_id, type=row_type, opened=self._clock(), **fields))
        self._next_id += 1

    def _drop_quiet(self, session: str) -> None:
        self._rows = [row for row in self._rows if row.session != session or row.type in MATTER_TYPES]

    def _remember(self, session: str, reported: bool) -> None:
        if session in self._sessions or len(self._sessions) < MAX_SESSIONS:
            self._sessions[session] = reported or self._sessions.get(session, False)
        else:
            self._sessions_not_tracked = True

    @staticmethod
    def _public(row: _Row, now: int) -> dict[str, Any]:
        value = {"id": row.id, "type": row.type, "state": row.state, "toolName": row.tool_name,
                 "sessionId": row.session, "branch": row.branch, "waitingMs": max(0, now - row.opened) // 1_000_000}
        if row.text_not_kept:
            value["textNotKept"] = True
        return value if row.text is None else {**value, "text": row.text}


__all__ = ["ALWAYS_STATED", "EARLIER_HOOKS", "Inbox", "MAX_ROWS", "MAX_SESSIONS", "MAX_TEXT_LENGTH", "NOTIFICATION_ROWS", "ROW_TYPES"]
