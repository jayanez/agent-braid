# SPDX-License-Identifier: AGPL-3.0-only
"""Agent Braid analyzer and explicitly authorized private Git runtime CLI."""

from __future__ import annotations

import argparse
import errno
import json
import os
from pathlib import Path
import signal
import stat
import tempfile
import threading

from research.lab.certificates import verify
from research.lab.model import Invalid, loads, require

from .git_runtime import InvalidGitRuntime, prepare_run, execute_run, recover_run, verify_run
from .runtime_scheduler import InvalidRuntimeSchedule
from .runtime_policy import (InvalidRuntimePolicy, prepare_policy_run, verify_policy_plan,
                             issue_operator_grant, execute_policy_run, recover_policy_run, inspect_policy_run)
from .trace_adapter import InvalidTrace, import_trace, read_trace, validate_destination
from .analysis import InvalidAnalysis, analyze, render_text
from . import git_place
from .git_adapter import InvalidGitAnalysis, _repo_root, analyze_git_with_provenance
from .git_analysis_env import analysis_environment, asked_once, git_refusal
from .git_process import GitCommandBudget, GitExecutionCancelled, GitInfrastructureFailure
from .git_integration_prototype import (
    InvalidGitIntegrationPrototype,
    run_prototype as run_git_integration_prototype,
)
from .git_replay import (
    InvalidGitReplay,
    produce as produce_git_replay,
    verify as verify_git_replay,
    verify_plan as verify_git_plan,
)
from .structured_exchange import (
    InvalidExchange, produce as propose_exchange, verify as verify_exchange,
)


def _read(path: Path) -> object:
    require(path.stat().st_size <= 8_000_000, "input exceeds 8 MB")
    return loads(path.read_text(encoding="utf-8"))


def _refuse_unsafe_git(data: object, cancellation: threading.Event) -> None:
    """The questions that the other tools ask in their own modules; the bytes of the prototype are bound by the M2 evidence.

    It resolves the path of the repository first and answers with the commit of a branch before its analysis asks for the
    place, so that is asked here, for the path as it was typed."""
    repository = data.get("repository") if isinstance(data, dict) else None
    if not isinstance(repository, str) or not repository.strip():
        return  # the prototype refuses the request before it starts Git
    env, budget = analysis_environment(), GitCommandBudget(temp_root=Path(os.devnull), cancel_event=cancellation)
    refusal = git_refusal(env, budget, fetch_from=Path(repository).expanduser().resolve())
    if refusal is not None:
        raise InvalidGitIntegrationPrototype(refusal)
    _repo_root(Path(repository), env, budget, pointer="/repository")


def _reason(exc: BaseException) -> str:
    """The text of a refusal and, for a checkout that is not accepted, the place and what its owner can do."""
    cause = exc
    while cause is not None and not isinstance(cause, git_place.Elsewhere):
        cause = cause.__cause__
    if cause is None:
        return str(exc)
    from .plugin_registry import place_remedy
    return str(exc) + place_remedy(cause)


@asked_once()
def _run_cancellable_prototype(data: object) -> dict:
    cancellation = threading.Event()
    if threading.current_thread() is not threading.main_thread():
        _refuse_unsafe_git(data, cancellation)
        return run_git_integration_prototype(data, cancel_event=cancellation)
    previous = {}
    try:
        for signum in (signal.SIGINT, signal.SIGTERM):
            previous[signum] = signal.getsignal(signum)
            signal.signal(signum, lambda _signum, _frame: cancellation.set())
        _refuse_unsafe_git(data, cancellation)
        report = run_git_integration_prototype(data, cancel_event=cancellation)
        if cancellation.is_set():
            raise GitExecutionCancelled("Git integration prototype was cancelled")
        return report
    finally:
        for signum, handler in previous.items():
            signal.signal(signum, handler)


def _ask_output(path: Path) -> None:
    try:
        git_place.new_entry(path)
    except git_place.Elsewhere as exc:
        raise Invalid(str(exc)) from exc


def _write_output(path: Path, value: object) -> None:
    """Write the artifact at the path that the user gave, also over an earlier one of his.

    Never where another user can exchange it, nor through what he put at that name in a directory with the sticky bit."""
    try:
        place = git_place.output(path)
    except git_place.Elsewhere as exc:
        raise Invalid(str(exc)) from exc
    serialized = json.dumps(value, sort_keys=True, indent=2) + "\n"
    if isinstance(place, int):  # such as /dev/stdout: open already, so it is written where it stands and nothing is cut off
        with os.fdopen(os.dup(place), "w", encoding="utf-8") as stream:
            stream.write(serialized)
        return
    found = os.lstat(place) if os.path.lexists(place) else None
    # The pipe of another user must not make the open wait for a reader; one of this user waits for his.
    waits = found is not None and stat.S_ISFIFO(found.st_mode) and found.st_uid == os.getuid()
    flags = getattr(os, "O_NOFOLLOW", 0) | (0 if waits else getattr(os, "O_NONBLOCK", 0))
    try:
        descriptor = os.open(place, os.O_WRONLY | os.O_CREAT | flags, 0o600)
    except OSError as exc:
        if exc.errno == errno.ELOOP:  # put there after the look
            raise Invalid(git_place.OPEN_LINK) from exc
        raise
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        if hasattr(os, "O_NONBLOCK"):
            os.set_blocking(descriptor, True)  # a terminal takes a long text in parts
        info = os.fstat(descriptor)
        if not stat.S_ISCHR(info.st_mode):  # such as /dev/null
            require(not hasattr(os, "getuid") or info.st_uid == os.getuid(), "the output file belongs to another user")
        if stat.S_ISREG(info.st_mode):
            require(info.st_nlink == 1, "the output file has a second name (a hard link); give another path")
            os.ftruncate(descriptor, 0)
        stream.write(serialized)


def _write_prototype_report(path: Path, serialized: str) -> None:
    _ask_output(path)
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent,
            prefix=f".{path.name}.", suffix=".tmp", delete=False,
        ) as stream:
            temporary = Path(stream.name)
            stream.write(serialized)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    from .tooling_cli import add_parser
    add_parser(subparsers)
    from .tooling_telemetry_cli import add_parser as add_telemetry_parser
    add_telemetry_parser(subparsers)
    from .plugin_cli import add_parser as add_plugin_parser
    add_plugin_parser(subparsers)
    from .forecast_cli import add_parser as add_forecast_parser
    add_forecast_parser(subparsers)
    from .harness_cli import add_parser as add_harness_parser
    add_harness_parser(subparsers)
    from .harness_otel_store import add_parser as add_trace_parser
    add_trace_parser(subparsers)
    from .ownership_cli import add_parser as add_ownership_parser
    add_ownership_parser(subparsers)
    from .view_cli import add_parser as add_view_parser
    add_view_parser(subparsers)
    from .lightning_cli import add_parser as add_lightning_parser
    add_lightning_parser(subparsers)
    decision_parser = subparsers.add_parser("system-one", help="opt-in offline synthetic decision diagnostics")
    decision_commands = decision_parser.add_subparsers(dest="decision_command", required=True)
    decision_commands.add_parser("capabilities", help="list local immutable reference capabilities")
    decide_parser = decision_commands.add_parser("decide", help="evaluate a bounded local synthetic request")
    decide_parser.add_argument("input", type=Path)
    report_parser = decision_commands.add_parser("report", help="count retained System One shadow episodes")
    report_parser.add_argument("--format", choices=("text", "json"), default="text")
    purge_parser = decision_commands.add_parser("purge", help="delete the local System One shadow store")
    purge_parser.add_argument("--yes", action="store_true", help="skip the confirmation prompt")
    promote_parser = decision_commands.add_parser("promote", help="owner decision: promote DP-1 advice or roll it back")
    promote_parser.add_argument("--decision-point", choices=("DP-1",), required=True)
    direction = promote_parser.add_mutually_exclusive_group(required=True)
    direction.add_argument("--go", action="store_true", help="pin the current shadow evidence and rule manifest")
    direction.add_argument("--rollback", action="store_true", help="demote the decision point to off")
    promote_parser.add_argument("--confirm", metavar="PREVIEW_DIGEST", help="record the decision previewed with this digest")
    decision_parser.add_argument("--telemetry", choices=("off", "local"), default="off", help="explicit local numeric telemetry; default off")
    for decision_command in decision_commands.choices.values():
        decision_command.add_argument("--telemetry", choices=("off", "local"), default=argparse.SUPPRESS, help="same as the group option")
    analyze_parser = subparsers.add_parser("analyze", help="analyze AIM 0.2 records")
    analyze_parser.add_argument("input", type=Path)
    analyze_parser.add_argument("--format", choices=("json", "text"), default="json")
    analyze_parser.add_argument("--telemetry", choices=("off", "local"), default="off", help="explicit local numeric telemetry; default off")
    trace_parser = subparsers.add_parser("analyze-trace", help="analyze synthetic recorded metadata with explicit loss")
    trace_parser.add_argument("input", type=Path)
    trace_parser.add_argument("--mapper", choices=("generic-metadata-v1",), required=True)
    trace_parser.add_argument("--provenance-output", type=Path, required=True)
    trace_parser.add_argument("--format", choices=("json", "text"), default="json")
    git_parser = subparsers.add_parser("analyze-git", help="analyze stable Git snapshots")
    git_parser.add_argument("input", type=Path)
    git_parser.add_argument("--format", choices=("json", "text"), default="json")
    git_parser.add_argument("--provenance-output", type=Path, required=True,
                            help="explicit path for the required Git provenance artifact")
    git_parser.add_argument("--telemetry", choices=("off", "local"), default="off", help="explicit local numeric telemetry; default off")
    git_parser.add_argument("--allow-moved-base", action="store_true",
                            help="analysis only: compare each source from its merge base with the base revision")
    git_parser.add_argument("--textual-merge", action="store_true",
                            help="add a Git textual merge result to every pair")
    verify_parser = subparsers.add_parser("verify", help="verify a bounded certificate bundle")
    verify_parser.add_argument("input", type=Path)
    plan_git_parser = subparsers.add_parser(
        "plan-git", help="replay immutable Git commits and emit an advisory preparation plan"
    )
    plan_git_parser.add_argument("input", type=Path, help="M1 Git analysis request JSON")
    plan_git_parser.add_argument("--evidence-output", type=Path, required=True,
                                 help="explicit path for the replay evidence bundle")
    verify_git_parser = subparsers.add_parser(
        "verify-git", help="replay and verify a bounded Git evidence bundle"
    )
    verify_git_parser.add_argument("input", type=Path, help="Git replay evidence JSON")
    verify_git_parser.add_argument("--repository", type=Path, required=True,
                                   help="local source repository containing the bound commits")
    verify_plan_parser = subparsers.add_parser(
        "verify-plan", help="verify a plan against independently replayed Git evidence"
    )
    verify_plan_parser.add_argument("input", type=Path, help="consultative Git plan JSON")
    verify_plan_parser.add_argument("--evidence", type=Path, required=True,
                                    help="Git replay evidence JSON bound by the plan")
    verify_plan_parser.add_argument("--repository", type=Path, required=True,
                                    help="local source repository containing the bound commits")
    prototype_parser = subparsers.add_parser(
        "prototype-git",
        help="compare bounded parallel Git patch preparation with a serial scratch integration",
    )
    prototype_parser.add_argument("input", type=Path, help="parallel integration prototype request JSON")
    prototype_parser.add_argument("--report-output", type=Path, required=True,
                                  help="explicit path for the local prototype report")
    exchange_parser = subparsers.add_parser(
        "propose-exchange", help="produce consultative anchored-sequence exchange evidence"
    )
    exchange_parser.add_argument("input", type=Path)
    exchange_parser.add_argument("--evidence-output", type=Path, required=True)
    exchange_verify_parser = subparsers.add_parser(
        "verify-exchange", help="regenerate bounded structured exchange paths"
    )
    exchange_verify_parser.add_argument("input", type=Path)
    for command in ("prepare-git-run", "execute-git-run", "recover-git-run", "verify-git-run"):
        runtime_parser = subparsers.add_parser(command, help="bounded private local Git runtime")
        runtime_parser.add_argument("input", type=Path)
        runtime_parser.add_argument("--run-directory", type=Path, required=True)
        if command in {"execute-git-run", "recover-git-run"}:
            runtime_parser.add_argument("--authorize", required=True, help="explicit prepared manifest digest")
        if command == "recover-git-run":
            runtime_parser.add_argument("--action", choices=("resume", "abort"), required=True)
    for command in ("prepare-policy-run", "verify-policy-plan", "grant-policy-run",
                    "execute-policy-run", "recover-policy-run", "inspect-policy-run"):
        policy_parser = subparsers.add_parser(command, help="verified local operator policy")
        policy_parser.add_argument("input", type=Path)
        if command == "prepare-policy-run":
            policy_parser.add_argument("--run-directory", type=Path, required=True)
            policy_parser.add_argument("--evidence", type=Path, required=True)
            policy_parser.add_argument("--advisory-plan", type=Path, required=True)
            policy_parser.add_argument("--mode", choices=("serial", "parallel"), default="serial")
        if command in {"grant-policy-run", "execute-policy-run", "recover-policy-run", "inspect-policy-run"}:
            policy_parser.add_argument("--grant-store", type=Path, required=True)
        if command == "grant-policy-run":
            policy_parser.add_argument("--acknowledge", required=True,
                                       help="operator acknowledgement of exact policy plan digest")
            policy_parser.add_argument("--action", choices=("execute", "resume", "abort"), default="execute")
            policy_parser.add_argument("--ttl-seconds", type=int, default=300)
        if command in {"execute-policy-run", "recover-policy-run"}:
            policy_parser.add_argument("--grant-id", required=True)
        if command == "recover-policy-run":
            policy_parser.add_argument("--action", choices=("resume", "abort"), required=True)
    args = parser.parse_args(argv)
    from .git_analysis_env import absolute_search_path
    os.environ["PATH"] = absolute_search_path(os.environ.get("PATH"))
    if args.command == "telemetry":
        from .tooling_telemetry_cli import run
        return run(args)
    if args.command == "plugin":
        from .plugin_cli import run as run_plugin
        return run_plugin(args)
    if args.command == "tooling":
        from .tooling_cli import run
        return run(args)
    if args.command == "forecast":
        from .forecast_cli import run
        return run(args)
    if args.command == "view":
        from .view_cli import run as run_view
        return run_view(args)
    if args.command == "lightning":
        from .lightning_cli import run as run_lightning
        return run_lightning(args)
    if args.command == "trace":
        # SPEC-086: top-level, outside every SPEC-047 wrapper; records no telemetry operation.
        from .harness_otel_store import run as run_trace
        return run_trace(args)
    if args.command == "harness":
        from .harness_cli import run as run_harness
        from .tooling_telemetry import observe
        with observe(args.telemetry, "cli", f"harness-{args.harness_command}") as observation:
            result = run_harness(args)
            # Exit 2 is the sanitized refusal envelope; anything else nonzero is an error.
            observation.outcome = "ok" if result == 0 else "refused" if result == 2 else "error"
            return result
    if args.command in {"expand-ownership", "check-ownership", "audit-isolation", "report-recovery"}:
        from .ownership_cli import run as run_ownership
        return run_ownership(args)
    if args.command == "system-one" or (args.command in {"analyze", "analyze-git"} and args.telemetry == "local"):
        from .tooling_telemetry import observe
        with observe(args.telemetry, "cli", args.command) as observation:
            if args.command == "system-one":
                from .system_one_cli import run
                result = run(args)
            else:
                result = _run_command(args, observation)
            observation.outcome = _outcome(args, result)
            return result
    return _run_command(args)


def _outcome(args, result: int) -> str:
    """Telemetry outcome: System One `decide` abstain/defer (exit 1) is a valid answer."""
    if result == 0 or (result == 1 and getattr(args, "decision_command", None) == "decide"):
        return "ok"
    # A cancelled purge (exit 1) declined to act; exit 2 is a refusal.
    return "refused" if result == 2 or getattr(args, "decision_command", None) == "purge" else "error"


def _run_command(args, observation=None) -> int:
    try:
        if args.command == "analyze-trace":
            destination = validate_destination(args.input, args.provenance_output)
            artifacts = import_trace(read_trace(args.input), mapper=args.mapper)
            descriptor = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            try:
                with os.fdopen(descriptor, "wb") as stream:
                    stream.write(artifacts.provenance_bytes)
                    stream.flush()
                    os.fsync(stream.fileno())
            except BaseException:
                destination.unlink(missing_ok=True)
                raise
            print(render_text(artifacts.report) if args.format == "text" else artifacts.report_bytes.decode("utf-8"), end="\n" if args.format == "text" else "")
            return 0
        data = _read(args.input)
        if args.command in {"prepare-policy-run", "verify-policy-plan", "grant-policy-run",
                            "execute-policy-run", "recover-policy-run", "inspect-policy-run"}:
            cancellation = threading.Event()
            previous = {}
            try:
                if threading.current_thread() is threading.main_thread():
                    for signum in (signal.SIGINT, signal.SIGTERM):
                        previous[signum] = signal.getsignal(signum)
                        signal.signal(signum, lambda _signum, _frame: cancellation.set())
                if args.command == "prepare-policy-run":
                    result = prepare_policy_run(data, args.run_directory,
                                                replay_evidence=_read(args.evidence),
                                                advisory_plan=_read(args.advisory_plan), mode=args.mode,
                                                cancel_event=cancellation)
                elif args.command == "verify-policy-plan":
                    result = verify_policy_plan(data, cancel_event=cancellation)
                elif args.command == "inspect-policy-run":
                    result = inspect_policy_run(data, args.grant_store, cancel_event=cancellation)
                elif args.command == "grant-policy-run":
                    result = issue_operator_grant(data, args.grant_store,
                                                 acknowledge=args.acknowledge, action=args.action,
                                                 ttl_seconds=args.ttl_seconds, cancel_event=cancellation)
                elif args.command == "execute-policy-run":
                    result = execute_policy_run(data, args.grant_store, args.grant_id,
                                                cancel_event=cancellation)
                else:
                    result = recover_policy_run(data, args.grant_store, args.grant_id,
                                                action=args.action, cancel_event=cancellation)
            finally:
                for signum, callback in previous.items():
                    signal.signal(signum, callback)
            print(json.dumps(result, sort_keys=True, indent=2))
            return 0
        if args.command.endswith("-git-run"):
            if args.command == "verify-git-run":
                result = verify_run(data, args.run_directory)
            else:
                cancellation = threading.Event()
                previous = {}
                try:
                    if threading.current_thread() is threading.main_thread():
                        for signum in (signal.SIGINT, signal.SIGTERM):
                            previous[signum] = signal.getsignal(signum)
                            signal.signal(signum, lambda _signum, _frame: cancellation.set())
                    if args.command == "prepare-git-run":
                        result = prepare_run(data, args.run_directory, cancel_event=cancellation)
                    elif args.command == "execute-git-run":
                        result = execute_run(data, args.run_directory, args.authorize,
                                             cancel_event=cancellation)
                    else:
                        result = recover_run(data, args.run_directory, args.authorize, args.action,
                                             cancel_event=cancellation)
                finally:
                    for signum, handler in previous.items():
                        signal.signal(signum, handler)
            print(json.dumps(result, sort_keys=True, indent=2))
            return 0
        if args.command == "propose-exchange":
            bundle = propose_exchange(data)
            _write_output(args.evidence_output, bundle)
            print(json.dumps({"status": "proposed", "proposal": bundle["proposal"],
                              "requestHash": bundle["requestHash"],
                              "executionAuthorization": False}, sort_keys=True))
            return 0
        if args.command == "verify-exchange":
            result = verify_exchange(data)
            print(json.dumps(result, sort_keys=True, indent=2))
            return 0 if result["status"] == "verified-bounded" else 1
        if args.command == "plan-git":
            bundle, plan = produce_git_replay(data)
            _write_output(args.evidence_output, bundle)
            print(json.dumps(plan, sort_keys=True, indent=2))
            return 0
        if args.command == "verify-git":
            result = verify_git_replay(data, str(args.repository))
            print(json.dumps(result, sort_keys=True, indent=2))
            return 0 if result["status"] == "verified" else 1
        if args.command == "verify-plan":
            result = verify_git_plan(data, _read(args.evidence), str(args.repository))
            print(json.dumps(result, sort_keys=True, indent=2))
            return 0 if result["status"] == "verified" else 1
        if args.command == "prototype-git":
            report = _run_cancellable_prototype(data)
            serialized = json.dumps(report, sort_keys=True, indent=2) + "\n"
            _write_prototype_report(args.report_output, serialized)
            print(serialized, end="")
            return 0
        if args.command in {"analyze", "analyze-git"}:
            if args.command == "analyze":
                report = analyze(data)
            else:
                report, provenance = analyze_git_with_provenance(
                    data, allow_moved_base=args.allow_moved_base, textual_merge=args.textual_merge)
                _write_output(args.provenance_output, provenance)
            if observation is not None:
                observation.summary(report)
            print(render_text(report) if args.format == "text" else
                  json.dumps(report, sort_keys=True, indent=2))
            return 0
        result = verify(data)
        print(json.dumps(result, sort_keys=True, indent=2))
        return 0 if result["status"] == "verified" else 1
    except InvalidTrace as exc:
        print(json.dumps({"status": "rejected", "reason": str(exc), "executionAuthorization": False}, sort_keys=True))
        return 2
    except OSError as exc:
        if args.command == "analyze-trace":
            print(json.dumps({"status": "rejected", "reason": "trace-io-failed", "executionAuthorization": False}, sort_keys=True))
            return 2
        print(json.dumps({"status": "rejected", "reason": str(exc)}, sort_keys=True))
        return 2
    except GitInfrastructureFailure as exc:
        print(json.dumps({"status": "infrastructure-failure", "category": exc.category,
                          "reason": str(exc)}, sort_keys=True))
        return 3
    except (Invalid, InvalidAnalysis, InvalidGitAnalysis, InvalidGitReplay, InvalidExchange,
            InvalidGitIntegrationPrototype, InvalidGitRuntime, InvalidRuntimePolicy, InvalidRuntimeSchedule, OSError, UnicodeError) as exc:
        print(json.dumps({"status": "rejected", "reason": _reason(exc)}, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
