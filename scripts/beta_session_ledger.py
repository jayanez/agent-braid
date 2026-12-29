#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""One ledger of host sessions and euros, shared by every launcher of the pilot and beta plan.

Two caps, fixed here: 150 sessions per host and EUR 40 in total. Every host session a launcher starts to try or measure the
product counts, retries and probes included. A launcher reserves before it starts a session and settles after it:

    ledger = Ledger(path)
    session = ledger.reserve("codex", "measurement", "api", worst_case_eur="0.40")  # raises LedgerRefusal: do not start
    ...
    ledger.settle(session, "0.11", "completed", trusted=True)

- A reservation counts at once, at its worst case. If the launcher then crashes, the session stays counted and charged.
- A session on the ``api`` route is charged at least its worst case, unless the caller passes ``trusted=True`` with the amount
  really charged. That is the caller's word: the file records it, and only an amount of exactly 0 is refused, because OpenCode has
  reported 0 for sessions that were paid.
- A session on the ``subscription`` route costs EUR 0, so a reservation is refused while the environment holds a credential that
  the host could bill instead (``paid_credentials``). Claude is used only by subscription: Claude Code has no ``api`` route, and a
  paid Claude credential is refused for every host and route. Only the environment is checked. A key that a host saved at login, or
  that its settings name, is not seen, nor is a Claude model behind another provider's key.
- Earmarks keep sessions and euros for the measurement and the publication. Other purposes cannot use them. Nothing here limits who
  releases one: a release is a decision of the tech lead, with a dated line in the progress record of the plan.

The file is a chain of JSON lines, each with the SHA-256 of the line before it. It is read whole and checked against every rule
below before each write, and replaced atomically under a file lock. The lock file also keeps the length and digest of the last
state, so a deleted, shortened or restored ledger is refused while the lock file is intact, and a ledger whose lock file is missing
or empty is refused too. Nothing here repairs or resets a ledger.

Three limits. Deleting both files, by accident or not, lets ``init`` start again at 0, and a person can rewrite both; the progress
record of the plan repeats the counters so that a reset shows. Two ledgers at two paths do not know of each other: the plan uses one.
And only launchers that call this module are counted.

Host, purpose, route and outcome are closed lists, so that no prompt, secret or path can enter the file. It lives outside any Git
checkout. Amounts are whole millionths of a euro, rounded up; the caller converts other currencies.
"""

from __future__ import annotations

import argparse
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import ROUND_CEILING, Context, Decimal, InvalidOperation
import errno
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import time
from typing import Any, NoReturn


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agent_braid.host_registry import IDENTIFIERS as HOSTS  # noqa: E402

SCHEMA = "agent-braid-beta-session-ledger/v1"
MICRO = 1_000_000

EUR = "eur"
CAPS = {**dict.fromkeys(HOSTS, 150), EUR: 40 * MICRO}
ROUTES = ("subscription", "api")
PURPOSES = ("probe", "login-check", "install-smoke", "qualification", "notice-test", "inbox-test", "rehearsal", "system-one",
            "measurement", "publication", "other")
OUTCOMES = ("completed", "failed", "timeout", "interrupted", "void", "not-started")

# Kept from the first line of every ledger. The measurement needs 30 sessions per host and cycle and has at most two cycles; 10 more
# cover voided sessions. The publication is checked on every host. ``earmark`` changes them later, and the file keeps the change.
EARMARKS = {
    "measurement": {**dict.fromkeys(HOSTS, 70), EUR: 24 * MICRO},
    "publication": {**dict.fromkeys(HOSTS, 15), EUR: 4 * MICRO},
}

# What Claude Code uses before a subscription login (its documentation on authentication and environment variables, 2026-12-24).
CLAUDE_PAID_ENV = re.compile(
    r"ANTHROPIC_(API_KEY|AUTH_TOKEN|CUSTOM_HEADERS|PROFILE|FEDERATION_RULE_ID|AWS_API_KEY|FOUNDRY_API_KEY|FOUNDRY_AUTH_TOKEN)"
    r"|CLAUDE_CODE_USE_(BEDROCK|MANTLE|VERTEX|FOUNDRY|GATEWAY|ANTHROPIC_AWS|ANTHROPIC_GOOGLE_CLOUD)")
# OpenCode takes a key for any of some 300 providers from the environment, and Codex from any name that its configuration gives. So
# for them every name that looks like a credential counts, with the AWS and Google Cloud names that need no key. Unset the harmless
# ones for the launch (``env -u NAME``).
OTHER_PAID_ENV = re.compile(
    r"(\w+_)?(API)?(KEY|TOKEN|PAT|SECRET|PASSWORD|CREDENTIALS)|AWS_(ACCESS_KEY_ID|PROFILE|BEARER_TOKEN_BEDROCK|WEB_IDENTITY_TOKEN_FILE|CONTAINER_CREDENTIALS_\w+)"
    r"|GOOGLE_APPLICATION_CREDENTIALS|(GOOGLE_VERTEX|GOOGLE_CLOUD|GCP|GCLOUD)_PROJECT")
# This product's own, Claude Code's own and the ChatGPT subscription's.
NOT_PAID_ENV = re.compile(r"(AGENT_BRAID|CLAUDE_CODE)_.*|CODEX_ACCESS_TOKEN")

LOCK_SECONDS = 30.0
EXIT_REFUSED = 97  # unlikely as the exit code of a host; the JSON line on stderr is what tells a refusal
EXIT_NOT_STARTED = 126

FIELDS = {
    "init": {"schema", "caps", "earmarks"},
    "reserve": {"id", "host", "purpose", "route", "worstCaseMicroEur"},
    "settle": {"id", "outcome", "reportedMicroEur", "trusted"},
    "earmark": {"purpose", "resource", "amount", "release"},
}
COMMON = {"type", "at", "previous"}
TIMESTAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")


class LedgerRefusal(Exception):
    """The operation was not done. ``code`` is stable; after a refused ``reserve`` the session must not start."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code, self.detail = code, detail


def refuse(code: str, detail: str = "") -> NoReturn:
    raise LedgerRefusal(code, detail)


def micro_eur(value: Any) -> int:
    """Euros as whole millionths, rounded up so that a charge is never understated."""
    try:
        amount = Decimal(str(value))
    except InvalidOperation:
        refuse("amount-invalid")
    if not amount.is_finite() or not 0 <= amount <= 1_000_000:
        refuse("amount-invalid")
    return int(Context(rounding=ROUND_CEILING).multiply(amount, MICRO).to_integral_value(ROUND_CEILING))


def paid_credentials(host: str, route: str, env: Mapping[str, str]) -> list[str]:
    """The names, never the values, of what in ``env`` could be billed outside the ledger."""
    def paid(name: str) -> bool:
        if CLAUDE_PAID_ENV.fullmatch(name):
            return True
        return (host != "claude-code" and route == "subscription"
                and bool(OTHER_PAID_ENV.fullmatch(name)) and not NOT_PAID_ENV.fullmatch(name))
    return sorted(name for name, value in env.items() if value and paid(name))


def is_amount(value: Any) -> bool:
    return type(value) is int and value >= 0


# ----------------------------------------------------------------------------
# The rules. They are the same for a new event and for every event read back.
# ----------------------------------------------------------------------------
@dataclass
class Session:
    id: str
    host: str
    purpose: str
    route: str
    worst: int
    at: str
    charged: int
    outcome: str | None = None  # None: reserved and not settled


@dataclass
class State:
    sessions: dict[str, Session] = field(default_factory=dict)
    earmarks: dict[str, dict[str, int]] = field(default_factory=dict)

    def used(self, resource: str, purpose: str | None = None) -> int:
        """Sessions of one host, or millionths of a euro."""
        rows = [s for s in self.sessions.values() if purpose in (None, s.purpose)]
        return sum(s.charged for s in rows) if resource == EUR else sum(s.host == resource for s in rows)

    def held(self, resource: str, other_than: str | None = None) -> int:
        """What the earmarks still keep from ``other_than``."""
        return sum(max(0, amounts[resource] - self.used(resource, purpose))
                   for purpose, amounts in self.earmarks.items() if purpose != other_than)

    def admit(self, resource: str, purpose: str, amount: int) -> None:
        name = "budget" if resource == EUR else "session"
        used = self.used(resource)
        if used + amount > CAPS[resource]:
            refuse(f"{name}-cap-reached", resource)
        if used + amount + self.held(resource, purpose) > CAPS[resource]:
            refuse(f"{name}s-earmarked", resource)

    def apply(self, event: dict) -> None:
        kind = event["type"]
        if (kind == "init") == bool(self.earmarks):
            refuse("event-order")
        if kind == "init":
            if event["schema"] != SCHEMA or event["caps"] != CAPS or event["earmarks"] != EARMARKS:
                refuse("ledger-version")
            self.earmarks = {purpose: dict(amounts) for purpose, amounts in EARMARKS.items()}
        elif kind == "reserve":
            self._reserve(event)
        elif kind == "settle":
            self._settle(event)
        else:
            self._earmark(event)

    def _reserve(self, event: dict) -> None:
        host, purpose, route, worst = (event[k] for k in ("host", "purpose", "route", "worstCaseMicroEur"))
        for value, allowed, code in ((host, HOSTS, "host-unknown"), (purpose, PURPOSES, "purpose-unknown"), (route, ROUTES, "route-unknown")):
            if value not in allowed:
                refuse(code)
        if event["id"] != self.next_id():
            refuse("session-id")
        if route == "api" and host == "claude-code":
            refuse("claude-subscription-only")
        if not is_amount(worst) or (route == "api") != (worst > 0):
            refuse("worst-case-invalid", "above 0 on the api route, 0 on a subscription")
        self.admit(host, purpose, 1)
        if worst:
            self.admit(EUR, purpose, worst)
        self.sessions[event["id"]] = Session(event["id"], host, purpose, route, worst, event["at"], charged=worst)

    def _settle(self, event: dict) -> None:
        session, reported, trusted = self.sessions.get(event["id"]), event["reportedMicroEur"], event["trusted"]
        if session is None:
            refuse("session-unknown")
        if session.outcome is not None:
            refuse("session-already-settled")
        if event["outcome"] not in OUTCOMES:
            refuse("outcome-unknown")
        if type(trusted) is not bool or not (reported is None or is_amount(reported)):
            refuse("cost-invalid")
        if trusted and (reported is None or (reported == 0 and session.route == "api")):
            refuse("cost-not-trustworthy", "a trusted cost needs an amount, above 0 on the api route")
        if trusted:
            session.charged = reported
        elif session.route == "api":
            session.charged = max(session.worst, reported or 0)
        session.outcome = event["outcome"]

    def _earmark(self, event: dict) -> None:
        purpose, resource, amount = event["purpose"], event["resource"], event["amount"]
        if purpose not in self.earmarks or resource not in CAPS or not is_amount(amount) or type(event["release"]) is not bool:
            refuse("earmark-invalid")
        before = self.earmarks[purpose][resource]
        if amount < before and not event["release"]:
            refuse("earmark-release-needed", "lowering an earmark must be asked for by name")
        self.earmarks[purpose][resource] = amount
        if amount > before and self.used(resource) + self.held(resource) > CAPS[resource]:
            refuse("earmark-above-cap", resource)

    def next_id(self) -> str:
        return f"s{len(self.sessions) + 1:04d}"

    def summary(self) -> dict:
        def resource(name: str) -> dict:
            used, held = self.used(name), self.held(name)
            row = {"cap": CAPS[name], "used": used, "earmarked": held, "free": max(0, CAPS[name] - used - held),
                   "byPurpose": {p: n for p in PURPOSES if (n := self.used(name, p))}}
            if name == EUR:
                return {k: {p: n / MICRO for p, n in v.items()} if isinstance(v, dict) else v / MICRO for k, v in row.items()}
            return row | {"open": sum(s.host == name and s.outcome is None for s in self.sessions.values())}
        return {"schema": SCHEMA, "sessions": {host: resource(host) for host in HOSTS}, "eur": resource(EUR),
                "open": [{"id": s.id, "host": s.host, "purpose": s.purpose, "at": s.at, "chargedEur": s.charged / MICRO}
                         for s in self.sessions.values() if s.outcome is None]}


# ----------------------------------------------------------------------------
# The file
# ----------------------------------------------------------------------------
def encode(event: dict) -> bytes:
    return json.dumps(event, sort_keys=True, separators=(",", ":")).encode()


def digest(line: bytes) -> str:
    return hashlib.sha256(line).hexdigest()


def replay(raw: bytes) -> tuple[State, list[bytes]]:
    """The state and the lines of a ledger. Anything that this module could not have written is refused."""
    *lines, rest = raw.split(b"\n")
    state, previous = State(), "0" * 64
    try:
        if rest or not lines:
            refuse("incomplete")
        for line in lines:
            event = json.loads(line)
            if set(event) != COMMON | FIELDS[event["type"]] or encode(event) != line or event["previous"] != previous:
                refuse("chain")
            if not TIMESTAMP.fullmatch(event["at"]):
                refuse("timestamp")
            state.apply(event)
            previous = digest(line)
    except LedgerRefusal as error:
        refuse("ledger-corrupt", error.code)
    except (ValueError, KeyError, TypeError, RecursionError):
        refuse("ledger-corrupt", "shape")
    return state, lines


class Ledger:
    """The ledger at ``path``. Every call takes the file lock, so any number of processes and threads can share one path."""

    def __init__(self, path: str | os.PathLike[str]) -> None:
        self.path = Path(os.path.realpath(path))
        if self.path.is_relative_to(ROOT) or any((parent / ".git").exists() for parent in self.path.parents):
            refuse("ledger-inside-repository")
        self.lock_path = self.path.with_name(self.path.name + ".lock")

    def init(self) -> None:
        """Creates the ledger once. It never replaces one, nor one that was deleted: its lock file remains."""
        if not self.path.parent.is_dir():
            refuse("ledger-directory-missing")
        with self._locked(create=True) as lock:
            if self.path.exists() or os.pread(lock, 1, 0):
                refuse("ledger-exists")
            self._append(lock, State(), [], {"type": "init", "schema": SCHEMA, "caps": CAPS, "earmarks": EARMARKS})

    def reserve(self, host: str, purpose: str, route: str, worst_case_eur: Any, *, env: Mapping[str, str] | None = None) -> str:
        """Counts one session, at its worst case, and returns its id. Raises LedgerRefusal: then nothing may start.

        ``env`` is the environment that the host will get, when it is not the one of this process."""
        worst = micro_eur(worst_case_eur)
        if paid := paid_credentials(host, route, os.environ if env is None else env):
            refuse("paid-credential", ", ".join(paid))
        with self._locked() as lock:
            state, lines = self._load(lock)
            session = state.next_id()
            self._append(lock, state, lines, {"type": "reserve", "id": session, "host": host, "purpose": purpose, "route": route,
                                              "worstCaseMicroEur": worst})
        return session

    def settle(self, session_id: str, reported_cost_eur: Any, outcome: str, *, trusted: bool = False) -> None:
        """Closes a session, once. ``trusted``: the amount is what was really charged, not what a host printed."""
        reported = None if reported_cost_eur is None else micro_eur(reported_cost_eur)
        self._write({"type": "settle", "id": session_id, "outcome": outcome, "reportedMicroEur": reported, "trusted": trusted})

    def earmark(self, purpose: str, resource: str, amount: Any, *, release: bool = False) -> None:
        """Sets what is kept for ``measurement`` or ``publication``: sessions of a host, or euros when ``resource`` is ``eur``."""
        self._write({"type": "earmark", "purpose": purpose, "resource": resource,
                     "amount": micro_eur(amount) if resource == EUR else amount, "release": release})

    def summary(self) -> dict:
        with self._locked() as lock:
            return self._load(lock)[0].summary()

    def _write(self, event: dict) -> None:
        with self._locked() as lock:
            self._append(lock, *self._load(lock), event)

    @contextmanager
    def _locked(self, create: bool = False) -> Iterator[int]:
        try:
            lock = os.open(self.lock_path, os.O_RDWR | os.O_NOFOLLOW | (os.O_CREAT if create else 0), 0o600)
        except FileNotFoundError:
            refuse("ledger-missing", "run init only if no session was ever counted here; a ledger without its lock file is not used")
        try:
            deadline = time.monotonic() + LOCK_SECONDS
            while True:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() > deadline:
                        refuse("ledger-busy")
                    time.sleep(0.02)
            yield lock
        finally:
            os.close(lock)

    def _load(self, lock: int) -> tuple[State, list[bytes]]:
        try:
            state, lines = replay(self.path.read_bytes())
        except FileNotFoundError:
            refuse("ledger-missing", "it was created and is gone")
        # The ledger may be one line ahead, after a crash between the two writes. It is never behind. An empty lock file is refused as
        # well: a crash inside init leaves one, before anything was counted, and then both files can be deleted.
        match = re.fullmatch(rb"(\d{8}) ([0-9a-f]{64})\n", os.pread(lock, 100, 0))
        count = int(match[1]) if match else 0
        if not 0 < count <= len(lines) or digest(lines[count - 1]).encode() != match[2]:
            refuse("ledger-rolled-back")
        return state, lines

    def _append(self, lock: int, state: State, lines: list[bytes], event: dict) -> None:
        event = event | {"at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                         "previous": digest(lines[-1]) if lines else "0" * 64}
        state.apply(event)
        line = encode(event)
        temporary = self.path.with_name(self.path.name + ".tmp")
        with open(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600), "wb") as file:
            file.write(b"\n".join([*lines, line, b""]))
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, self.path)
        directory = os.open(self.path.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
        os.pwrite(lock, f"{len(lines) + 1:08d} {digest(line)}\n".encode(), 0)  # always the same length
        os.fsync(lock)


# ----------------------------------------------------------------------------
# The command line
# ----------------------------------------------------------------------------
def run(ledger: Ledger, host: str, purpose: str, route: str, worst_case_eur: Any, command: Sequence[str]) -> int:
    """Reserves, runs ``command`` as one session and settles. Returns its exit code, or 128 + n when signal n ended it.

    The wrapper does not know the cost, so a session on the ``api`` route stays at its worst case. A launcher that starts several
    sessions must reserve each one itself: this counts one, and refuses the launchers that ``beta_host_launch.py`` knows, if an
    argument of ``command`` names one. It does not look inside a shell string or a script.

    The last line on stderr is JSON and says what happened: ``refused``, or ``session`` with its ``outcome``. The exit code alone does
    not: a host can end with the same codes, and with 0 after a signal.

    The command gets a session of its own, so that a Ctrl-C in the terminal reaches it once, from here, and not twice. The price: a
    SIGKILL to the group of the wrapper does not reach it, and it has no controlling terminal, so this is for headless sessions."""
    if not command or shutil.which(command[0]) is None:
        refuse("command-not-found")
    from scripts.beta_host_launch import starts_several  # here, because that module imports this one
    if launcher := starts_several(command):
        refuse("several-sessions", f"start {launcher} through scripts/beta_host_launch.py")
    child: subprocess.Popen | None = None
    received: list[int] = []

    def forward(number: int, _frame: Any) -> None:
        received.append(number)
        if child is not None:
            child.send_signal(number)

    # Before the reservation, so that no signal can end the wrapper between the two and leave a session that nobody waits for.
    signals = [n for n in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP) if signal.getsignal(n) != signal.SIG_IGN]
    before = {number: signal.signal(number, forward) for number in signals}
    try:
        session = ledger.reserve(host, purpose, route, worst_case_eur)
        outcome, code = "not-started", EXIT_NOT_STARTED
        try:
            if not received:
                child = subprocess.Popen(command, start_new_session=True)
                if received:
                    child.send_signal(received[-1])
                code = child.wait()
                outcome = "interrupted" if received else "failed" if code else "completed"
        except (OSError, ValueError):  # ValueError: an argument that no process can get, such as one with a NUL
            pass  # it could not be started; the session stays counted
        report = {"session": session, "outcome": outcome}
        try:
            ledger.settle(session, None, outcome)
        except (LedgerRefusal, OSError) as error:  # the command did run: not a refusal, and the session stays counted
            report["notSettled"] = error.code if isinstance(error, LedgerRefusal) else "ledger-io"
        print(json.dumps(report), file=sys.stderr)
        return code if code >= 0 else 128 - code
    finally:
        for number, handler in before.items():
            signal.signal(number, handler)


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="The shared ledger of host sessions and euros.")
    parser.add_argument("--ledger", type=Path, required=True, help="the ledger file, outside any Git checkout")
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("init", help="create the ledger, once")
    commands.add_parser("summary", help="print the counters as JSON")
    for name, text in (("reserve", "count a session before starting it; prints its id. Checks this environment for paid "
                                   "credentials: call it with the one that the host will get"),
                       ("run", "reserve, run the command after --, and settle; read the last line on stderr, not the exit code")):
        sub = commands.add_parser(name, help=text)
        sub.add_argument("--host", choices=HOSTS, required=True)
        sub.add_argument("--purpose", choices=PURPOSES, required=True)
        sub.add_argument("--route", choices=ROUTES, required=True)
        sub.add_argument("--worst-case-eur", default="0", help="the most the session can cost; needed on the api route")
    sub = commands.add_parser("settle", help="close a session")
    sub.add_argument("--id", required=True)
    sub.add_argument("--outcome", choices=OUTCOMES, required=True)
    sub.add_argument("--reported-cost-eur")
    sub.add_argument("--trusted-cost", action="store_true", help="the amount is what was really charged")
    sub = commands.add_parser("earmark", help="change what is kept for a purpose")
    sub.add_argument("--purpose", choices=tuple(EARMARKS), required=True)
    amount = sub.add_mutually_exclusive_group(required=True)
    amount.add_argument("--sessions", type=int, help="with --host")
    amount.add_argument("--eur")
    sub.add_argument("--host", choices=HOSTS)
    sub.add_argument("--release", action="store_true", help="allow a lower amount than now: the tech lead decides, on record")
    argv = list(argv)
    split = argv.index("--") if "--" in argv else len(argv)
    args = parser.parse_args(argv[:split])
    args.command = argv[split + 1:]
    if (args.action == "run") != bool(args.command):
        parser.error("run, and only run, needs a command after --")
    if args.action == "earmark" and (args.sessions is None) == (args.host is not None):
        parser.error("--sessions and --host go together")
    return args


def execute(args: argparse.Namespace) -> int:
    ledger = Ledger(args.ledger)
    if args.action == "run":
        return run(ledger, args.host, args.purpose, args.route, args.worst_case_eur, args.command)
    out: dict = {"ok": True}
    if args.action == "init":
        ledger.init()
    elif args.action == "reserve":
        out = {"session": ledger.reserve(args.host, args.purpose, args.route, args.worst_case_eur)}
    elif args.action == "settle":
        ledger.settle(args.id, args.reported_cost_eur, args.outcome, trusted=args.trusted_cost)
    elif args.action == "earmark":
        ledger.earmark(args.purpose, args.host or EUR, args.eur if args.host is None else args.sessions, release=args.release)
    else:
        out = ledger.summary()
    print(json.dumps(out, indent=2))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    try:
        return execute(args)
    except LedgerRefusal as refused:
        out = {"refused": refused.code, "detail": refused.detail}
    except OSError as error:  # its text holds a path
        out = {"refused": "ledger-io", "detail": errno.errorcode.get(error.errno or 0, "unknown")}
    print(json.dumps(out), file=sys.stderr)
    return EXIT_REFUSED


if __name__ == "__main__":
    sys.exit(main())
