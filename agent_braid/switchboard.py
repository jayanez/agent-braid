"""Experimental, local OpenCode 2.1.4 question client. Run with python -m agent_braid.switchboard."""
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import argparse
import base64
import getpass
import http.client
import json
import re
import sys
import unicodedata


class HostError(Exception):
    """Report transport status without exposing host response content."""


class DeliveryUnknown(HostError):
    """The reply was sent but no confirmation arrived; the host may or may not have it."""


class OpenCode:
    def __init__(self, port, password):
        self.port = port
        self.authorization = "Basic " + base64.b64encode(("opencode:" + password).encode()).decode()

    def request(self, method, path, body=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=4)
        try:
            headers = {"Authorization": self.authorization, "Content-Type": "application/json"}
            conn.request(method, path, None if body is None else json.dumps(body), headers)
            response = conn.getresponse()
            if response.status not in (200, 204):
                raise HostError(f"OpenCode returned HTTP {response.status}")
            if response.status == 204:
                return None
            raw = response.read(1024 * 1024 + 1)
            if len(raw) > 1024 * 1024:
                raise HostError("Response exceeds the pilot limit")
            return json.loads(raw)["data"]
        except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError):
            raise HostError("Connection or response unavailable") from None
        finally:
            conn.close()

    def session_pending(self, session):
        forms = self.request("GET", f"/api/session/{session}/form")
        if not isinstance(forms, list):
            raise HostError("Invalid pending-form response")
        return {(session, form["id"]): form for form in forms if supported(form, session)}

    def pending(self, sessions):
        """Every supported form of every session; any failed read fails the whole call."""
        pending = {}
        for session in sessions:
            pending.update(self.session_pending(session))
        return pending

    def title(self, session):
        """The session's display title, or None when the host gives none; never fails the caller."""
        try:
            data = self.request("GET", f"/api/session/{session}")
        except HostError:
            return None
        value = data.get("title") if isinstance(data, dict) else None
        return value if isinstance(value, str) and value.strip() else None

    def survey(self, sessions):
        """Pending forms and titles of the sessions that answered, and the error of each that did not.

        A failed session contributes no forms, so nothing of it stays answerable, while the other
        attached sessions remain listed.
        """
        pending, titles, failures = {}, {}, {}
        for session in sessions:
            try:
                pending.update(self.session_pending(session))
            except HostError as error:
                failures[session] = error
                continue
            titles[session] = self.title(session)
        return pending, titles, failures

    def reply(self, target, original, answer):
        session, identifier = target
        current = self.pending([session]).get(target)
        if current != original or current is None:
            raise HostError("Question changed or settled. Refresh before answering")
        if not valid_answers(current["fields"], answer):
            raise HostError("Answer does not match the current question")
        try:
            self.request("POST", f"/api/session/{session}/form/{identifier}/reply", {"answer": answer})
        except HostError:
            raise DeliveryUnknown("No confirmation from OpenCode; delivery unknown") from None


def supported(form, session):
    if not isinstance(form, dict) or form.get("sessionID") != session:
        return False
    metadata = form.get("metadata")
    if not isinstance(metadata, dict) or metadata.get("kind") != "question":
        return False
    source = metadata.get("tool")
    if not isinstance(source, dict) or not all(isinstance(source.get(k), str) and source[k] for k in ("messageID", "id")):
        return False
    if not re.fullmatch(r"frm_[a-zA-Z0-9_-]+", str(form.get("id", ""))):
        return False
    fields = form.get("fields")
    if not isinstance(fields, list) or not fields:
        return False
    for i, field in enumerate(fields):
        if not isinstance(field, dict) or field.get("key") != f"q{i}":
            return False
        if field.get("type") not in ("string", "multiselect") or field.keys() - {
                "key", "type", "title", "description", "options", "custom"}:
            return False
        options = field.get("options")
        if not isinstance(options, list) or not options or not all(
                isinstance(opt, dict) and isinstance(opt.get("value"), str)
                and isinstance(opt.get("label"), str) for opt in options):
            return False
    return True


def valid_answers(fields, answer):
    if set(answer) != {f["key"] for f in fields}:
        return False
    for f in fields:
        value = answer[f["key"]]
        values = value if f["type"] == "multiselect" else [value]
        allowed = {o["value"] for o in f["options"]}
        if not isinstance(values, list) or not values or not all(isinstance(v, str) and v in allowed for v in values):
            return False
        if len(set(values)) != len(values):
            return False
    return True


def label(value):
    return "".join(char for char in str(value) if not unicodedata.category(char).startswith("C"))[:500]


def choose(form):
    answer = {}
    for field in form["fields"]:
        print(label(field.get("description") or field.get("title", "")))
        for index, option in enumerate(field["options"], 1):
            print(f"  {index}. {label(option['label'])}  {label(option.get('description', ''))}")
        raw = input("Option number(s), separated by commas; Enter to cancel: ").strip()
        if not raw:
            return None
        indices = [int(item.strip()) for item in raw.split(",")]
        if not all(1 <= i <= len(field["options"]) for i in indices):
            raise ValueError
        values = [field["options"][i - 1]["value"] for i in indices]
        if (field["type"] == "string" and len(values) != 1) or len(set(values)) != len(values):
            raise ValueError
        answer[field["key"]] = values if field["type"] == "multiselect" else values[0]
    return answer


def name(session, titles):
    title = titles.get(session)
    return f"{label(title)} ({label(session)})" if title else label(session)


def reconcile(uncertain, forms, titles, failures):
    """Notices for replies whose delivery is unknown; drop each once a session-scoped read settles it.

    Still pending only means it was pending when read: the earlier reply may still arrive, so delivery stays
    unknown and the target stays tracked. Gone means the question was settled, by this reply or by someone
    else: absence never identifies who answered.
    """
    notices = []
    for target in list(uncertain):
        session = target[0]
        if session in failures:
            notices.append(f"{name(session, titles)}: delivery still unknown; the session cannot be read.")
            continue
        if target in forms:
            notices.append(f"{name(session, titles)}: delivery still unknown; the question was still pending when read, "
                           "so your earlier reply has not settled it yet but may still arrive.")
            continue
        uncertain.discard(target)
        notices.append(f"{name(session, titles)}: the question is no longer pending. Delivery stays unknown: "
                       "it may have been settled by your reply or by someone else.")
    return notices


def run(host, sessions):
    # One foreground submission at a time. Every loop refreshes pending state before any retry.
    order = {}
    uncertain = set()
    notice = ""
    while True:
        print("\033[2J\033[HSwitchboard · Questions awaiting your reply")
        if notice:
            print(notice)
        notice = ""
        forms, titles, failures = host.survey(sessions)
        for line in reconcile(uncertain, forms, titles, failures):
            print(line)
        for session, error in failures.items():
            print(f"{name(session, titles)}: {error}")
        order = {k: None for k in order if k in forms}
        order.update(dict.fromkeys(forms))
        targets = list(order)
        for i, target in enumerate(targets, 1):
            question = forms[target]["fields"][0]
            unknown = " · earlier reply's delivery unknown" if target in uncertain else ""
            print(f"{i}. {name(target[0], titles)} · {label(question.get('description') or question.get('title', ''))}{unknown}")
        choice = input("Number to inspect, Enter to refresh, q to disconnect: ").strip()
        if choice == "q":
            return
        if not choice:
            continue
        try:
            if not 1 <= int(choice) <= len(targets):
                raise ValueError
            target = targets[int(choice) - 1]
            answer = choose(forms[target])
            prompt = ("Your earlier reply may still arrive and race this one. "
                      "Send these choices anyway? [y/N] " if target in uncertain else "Send these choices? [y/N] ")
            if answer is not None and input(prompt).strip().lower() == "y":
                host.reply(target, forms[target], answer)
                uncertain.discard(target)
                notice = "OpenCode confirmed receipt."
        except ValueError:
            notice = "Invalid choice. No answer sent."
        except DeliveryUnknown as error:
            uncertain.add(target)
            notice = f"{error}. Refreshing checks this session before any new attempt."
        except HostError as error:
            notice = f"{error}. Check pending state before another attempt."


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--session", required=True, action="append", help="explicitly attach one session; repeatable")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535 or not all(re.fullmatch(r"ses_[a-zA-Z0-9_-]+", i) for i in args.session):
        parser.error("Expected a loopback port and OpenCode session identifiers")
    if not all(f.isatty() for f in (sys.stdin, sys.stdout, sys.stderr)):
        parser.error("An interactive terminal is required")
    host = OpenCode(args.port, getpass.getpass("OpenCode server password: "))
    print("\033[?1049h", end="", flush=True)
    try:
        run(host, list(dict.fromkeys(args.session)))
    except (KeyboardInterrupt, EOFError):
        pass
    finally:
        print("\033[2J\033[H\033[?1049l", end="", flush=True)


if __name__ == "__main__":
    main()
