#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Runs an older host launcher with every session reserved in the shared ledger before its host starts (#2054).

    python3 -m scripts.beta_host_launch --ledger LEDGER --purpose rehearsal --route subscription -- \\
        scripts.spec069_native_runs ARGS...

The launchers in ``LAUNCHERS`` start their hosts through one function each. This module puts in its place a function that reserves
the session in ``beta_session_ledger.py``, starts the host and settles, and then calls ``main`` of the launcher in this process. So
the bytes of a launcher that a measurement record pins do not change. A launcher that is not pinned calls ``require`` itself and
refuses to start without this module. A pinned one does not: started directly, it reserves nothing.

- One start is one session: a resumed turn, a retry, a sign-in check and an optimizer call count too, and so does a fake host.
- A start that is neither a known session nor a known command without one (``--version``, ``plugin``) is refused.
- Refused before the launcher is loaded: no usable ledger, or a paid Claude credential in the environment. The environment that each
  host gets is checked again at its reservation, which also sees a key that the launcher took from elsewhere.
- On the ``api`` route every session is charged ``--worst-case-eur``: nothing here knows what it cost.

At a refusal the launcher ends with exit code 97, and a JSON line on stderr says why. What had run before stays counted.

A launcher that starts one session for each run needs nothing from here: ``beta_session_ledger.py run`` counts it.
``tests/test_beta_host_launch.py`` lists every script that can start a host, and how it is counted or why it does not start.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Mapping, Sequence
import functools
import importlib
import json
import os
from pathlib import Path
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.beta_session_ledger import (  # noqa: E402
    EXIT_REFUSED, PURPOSES, ROUTES, Ledger, LedgerRefusal, paid_credentials, refuse)

# Launcher -> the module and name of the function that starts its hosts; its first arguments are the command line and the environment.
RUN_PROCESS = ("agent_braid.lightning_hosts", "run_process")
LAUNCHERS = {
    "agent_braid.cli": RUN_PROCESS,  # lightning run
    "scripts.har_codex_capture": ("scripts.har_codex_capture", "run_once"),
    "scripts.spec069_host_probe": RUN_PROCESS,
    "scripts.spec069_native_runs": RUN_PROCESS,
    "scripts.spec071_real_baseline": RUN_PROCESS,
    "scripts.spec072_development_arms": RUN_PROCESS,
    "scripts.spec072_heldout": RUN_PROCESS,
    "scripts.spec080_codex_offline_check": RUN_PROCESS,  # Codex talks to a local stub, with a placeholder key: use the api route
    "scripts.spec080_cycle2": RUN_PROCESS,
    "scripts.spec080_heldout_runs": RUN_PROCESS,
    "scripts.spec090_gate_a_run": RUN_PROCESS,
    "scripts.spec090_pilot_run": RUN_PROCESS,
    "scripts.spec090_stop_check": RUN_PROCESS,
    "scripts.spec090_stop_check_2": RUN_PROCESS,
    "scripts.spec091_factorial_run": RUN_PROCESS,
    "scripts.spec091_pilot_run": RUN_PROCESS,
    "scripts.spec091_screening_run": RUN_PROCESS,
}
SESSION = {"-p": "claude-code", "exec": "codex", "run": "opencode"}  # the first argument of every session that they start


def stop(code: str, detail: str = "") -> SystemExit:
    """What to raise at a refusal. ``SystemExit``, because the launchers catch ``Exception`` and would go on to the next prompt."""
    print(json.dumps({"refused": code, "detail": detail}), file=sys.stderr)
    return SystemExit(EXIT_REFUSED)


def require(start: Callable[..., Any], why: str = "start it through scripts/beta_host_launch.py") -> None:
    """For a launcher, before its first session: ends it unless ``start``, its start function, reserves in the ledger."""
    if not getattr(start, "reserves", False):
        raise stop("ledger-needed", why)


def session_host(argv: Sequence[str]) -> str | None:
    """The host whose session ``argv`` starts, or None for a command without a session. Refuses what it does not know."""
    arguments = list(argv[1:])
    if arguments == ["--version"] or arguments[:1] == ["plugin"]:
        return None
    if not arguments or arguments[0] not in SESSION:
        refuse("start-unknown", "neither a known session nor a known command without one")
    return SESSION[arguments[0]]


def outcome_of(done: Any) -> str:
    """Of a ``CompletedProcess`` of ``run_process``, or of the tuple of ``run_once``, whose first item is the code or "timeout"."""
    code = done[0] if isinstance(done, tuple) else done.returncode
    if code == "timeout" or getattr(done, "timed_out", False):
        return "timeout"
    return "completed" if code == 0 or getattr(done, "stopped", False) else "failed"  # stopped: the launcher had what it wanted


def reserving(start: Callable[..., Any], ledger: Ledger, purpose: str, route: str, worst_case_eur: Any) -> Callable[..., Any]:
    """``start``, but every session is reserved first and settled after. If the reservation is refused, nothing starts."""
    @functools.wraps(start)
    def counted(argv: Sequence[str], env: Mapping[str, str], *args: Any, **kwargs: Any) -> Any:
        try:
            host = session_host(argv)
            session = host and ledger.reserve(host, purpose, route, worst_case_eur, env=env)
        except LedgerRefusal as error:
            raise stop(error.code, error.detail) from None
        except OSError:
            raise stop("ledger-io") from None
        if not session:
            return start(argv, env, *args, **kwargs)
        outcome = "interrupted"
        try:
            done = start(argv, env, *args, **kwargs)
            outcome = outcome_of(done)
            return done
        except Exception:
            outcome = "failed"
            raise
        finally:
            try:
                ledger.settle(session, None, outcome)
            except (LedgerRefusal, OSError) as error:  # it did start: it stays counted, at its worst case
                print(json.dumps({"session": session, "notSettled": getattr(error, "code", "ledger-io")}), file=sys.stderr)

    counted.reserves = True  # type: ignore[attr-defined]
    return counted


def load(launcher: str, ledger: Ledger, purpose: str, route: str, worst_case_eur: Any) -> Any:
    """The module of ``launcher``, with the reserving function in the place of its start function. For a process that has not loaded it."""
    if launcher not in LAUNCHERS:
        refuse("launcher-unknown", "not in LAUNCHERS of scripts/beta_host_launch.py")
    module_name, name = LAUNCHERS[launcher]
    owner = importlib.import_module(module_name)
    # Before the launcher is imported, because it copies the name.
    setattr(owner, name, reserving(getattr(owner, name), ledger, purpose, route, worst_case_eur))
    return importlib.import_module(launcher)


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run an older host launcher through the shared session ledger.")
    parser.add_argument("--ledger", type=Path, required=True, help="the ledger file, outside any Git checkout")
    parser.add_argument("--purpose", choices=PURPOSES, required=True)
    parser.add_argument("--route", choices=ROUTES, required=True)
    parser.add_argument("--worst-case-eur", default="0", help="the most that one session can cost; needed on the api route")
    argv = list(argv)
    split = argv.index("--") if "--" in argv else len(argv)
    args = parser.parse_args(argv[:split])
    args.command = argv[split + 1:]
    if not args.command:
        parser.error("a launcher and its arguments are needed after --: " + ", ".join(LAUNCHERS))
    return args


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    try:
        if paid := paid_credentials("claude-code", "subscription", os.environ):
            refuse("paid-credential", ", ".join(paid))
        ledger = Ledger(args.ledger)
        ledger.summary()  # a ledger that cannot be read ends it here, before a build or a sign-in
        launcher = load(args.command[0], ledger, args.purpose, args.route, args.worst_case_eur)
    except LedgerRefusal as error:
        raise stop(error.code, error.detail) from None
    except OSError:  # its text holds a path
        raise stop("ledger-io") from None
    return launcher.main(args.command[1:]) or 0


if __name__ == "__main__":
    sys.exit(main())
