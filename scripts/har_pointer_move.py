#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-085 T009 (OD-3 (a)): the owner-run one-command script that moves a pointer label.

Run it yourself, in an interactive terminal, in the repository root, on a clean checkout of
``<remote>/<base>``; no agent, skill, MCP tool or plugin launch runs it. It prints its
precondition, working directory and the pull request it prepares before it writes anything. It
then applies the move in memory through every gate of ``agent_braid.harness_pointers`` and, only if
the gates pass, creates a branch, writes the journal and the move's inputs file, commits both,
pushes the branch and opens the pull request. The owner merges that pull request; the merge, and
the required check ``scripts/har_pointer_check.py`` that re-evaluates the move against the base,
are the authorization boundary (OD-2). A label grants nothing: ``executionAuthorization`` is false.

    python3 scripts/har_pointer_move.py --scope <scope> --label <label> --target <sha256> \\
        --registration <file> --reason <text> --owner <id> [--verdict <file>] [--registry <file>] \\
        [--decision <sha256> --required-strata <a,b>] [--rollback] [--private-store <file>]

``--verdict`` is a JSON object with the SPEC-083 ``registration`` and ``report`` (no
acknowledgement): the script shows the regression summary on the controlling terminal and asks the
owner to type the hard-regression count that stands after the confirmation trials; it reads the
count only from ``/dev/tty`` and refuses a non-interactive run. Titles of regressed private tasks
(``--private-store``: a JSON object of task reference to title) appear only on that terminal; a
reason, evidence path, journal, inputs file, commit message or pull request text that contains one
is refused with a code that does not repeat it. Refusals print one JSON object with a fixed
``reason`` (exit 2); no text of the input is echoed.
"""
from __future__ import annotations

import argparse
from collections.abc import Callable
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys
import time
from typing import Any, TextIO

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent_braid import harness_pointers as pointers  # noqa: E402
from agent_braid.system_one import InvalidDecision, canonical, digest, parse_json  # noqa: E402
from scripts import har_pointer_check as check  # noqa: E402

MAX_INPUT = check.MAX_BLOB
_HASH = re.compile(r"[0-9a-f]{64}\Z")
_COUNT = re.compile(r"[0-9]{1,12}\Z")
_SCOPE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}\Z")
_BRANCH_PART = re.compile(r"[^A-Za-z0-9._-]")

Runner = check.Runner


class Refusal(ValueError):
    """Sanitized refusal carrying a fixed reason code only."""

    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(reason)


def _require(condition: bool, reason: str) -> None:
    if not condition:
        raise Refusal(reason)


class Terminal:
    """The controlling terminal: the only place private titles are shown and the count is read."""

    def __init__(self, stream: TextIO):
        self.stream = stream

    def show(self, text: str) -> None:
        self.stream.write(text + "\n")
        self.stream.flush()

    def ask(self, prompt: str) -> str:
        self.stream.write(prompt)
        self.stream.flush()
        return self.stream.readline(64).strip()

    def close(self) -> None:
        self.stream.close()


def open_controlling_terminal() -> Terminal:
    try:
        return Terminal(open("/dev/tty", "r+", encoding="utf-8"))
    except OSError:
        raise Refusal("non-interactive") from None


def _read_json(path: Path) -> dict:
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as handle:
            raw = handle.read(MAX_INPUT + 1)
    except OSError:
        raise Refusal("input-unreadable") from None
    _require(len(raw) <= MAX_INPUT, "input-too-large")
    try:
        value = parse_json(raw)
    except InvalidDecision:
        raise Refusal("invalid-input") from None
    return value


def _branch(scope: str, label: str, kind: str, seq: int, target: str) -> str:
    return f"har-pointer/{_BRANCH_PART.sub('-', scope)}-{kind}-{label}-{seq:04d}-{target[:8]}"


def _git(runner: Runner, root: Path, *argv: str, reason: str) -> str:
    done = runner(["git", *argv], root)
    _require(done.returncode == 0, reason)
    return done.stdout.decode("utf-8", "replace").strip()


def _titles(summary: Any, store: dict | None) -> dict[str, str]:
    """Titles of regressed private tasks by task reference, from the private store only."""
    tasks = summary.get("tasks") if isinstance(summary, dict) else None
    refs = [t.get("taskRef") for t in tasks if isinstance(t, dict)] if isinstance(tasks, list) else []
    return {ref: store[ref] for ref in refs if store and isinstance(store.get(ref), str) and store[ref]}


def _plan(args: argparse.Namespace) -> bool:
    """Validate the arguments that need no file and no tty; True when the move carries a verdict gate."""
    _require(args.label in pointers.LABELS, "unknown-label")
    _require(bool(_HASH.fullmatch(args.target)), "invalid-hash")
    gated = args.label in check.GATED and not args.rollback
    _require(not gated or args.verdict is not None, "verdict-missing")
    _require(gated or args.verdict is None, "invalid-arguments")
    adopting = args.label == "adopted" and not args.rollback
    _require(adopting or not (args.decision or args.required_strata), "invalid-arguments")
    return gated


def run(argv: list[str], *, runner: Runner = check.run_git, tty_open: Callable[[], Terminal] = open_controlling_terminal,
        stdin_isatty: Callable[[], bool] = lambda: sys.stdin.isatty(), clock: Callable[[], int] = lambda: int(time.time()),
        root: Path | None = None, out: TextIO | None = None) -> int:
    out = out or sys.stdout
    try:
        result = _run(argv, runner, tty_open, stdin_isatty, clock, (root or Path.cwd()).resolve(), out)
    except (Refusal, check.CheckRefusal, pointers.PointerError) as exc:
        print(json.dumps({"status": "refused", "reason": exc.reason, "executionAuthorization": False},
                         sort_keys=True), file=out)
        return 2
    print(json.dumps({"status": "ok", "executionAuthorization": False, **result}, sort_keys=True), file=out)
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="har_pointer_move.py", description=__doc__.splitlines()[0])
    parser.add_argument("--scope", required=True)
    parser.add_argument("--label", required=True)
    parser.add_argument("--target", required=True, help="64-hex candidate hash")
    parser.add_argument("--registration", required=True, type=Path, help="SPEC-049 T003 registration (canonical JSON)")
    parser.add_argument("--reason", required=True)
    parser.add_argument("--owner", required=True, help="the human owner id recorded as the actor")
    parser.add_argument("--verdict", type=Path, help="SPEC-083 registration and report (candidate, adopted)")
    parser.add_argument("--registry", type=Path, help="same-scope SPEC-049 T013 registry (adopted, rollback)")
    parser.add_argument("--decision", help="approved SPEC-049 T013 decision hash (adopted)")
    parser.add_argument("--required-strata", help="comma-separated strata the decision must cover (adopted)")
    parser.add_argument("--rollback", action="store_true", help="repoint the label to a hash it held before")
    parser.add_argument("--private-store", type=Path, help="JSON object of task reference to private title")
    parser.add_argument("--remote", default="origin")
    parser.add_argument("--base", default="develop", help="branch the pull request targets")
    parser.add_argument("--at", type=int, help="tick; default: the current time in seconds")
    return parser


def _announce(out: TextIO, root: Path, args: argparse.Namespace, title: str, branch: str) -> None:
    """Precondition, working directory and the pull request, printed before the first write (REQ-003)."""
    print("Agent Braid pointer move (owner script; a label grants nothing; executionAuthorization false)", file=out)
    print(f"Precondition: you run this yourself, in an interactive terminal, in the repository root, on a clean "
          f"checkout of {args.remote}/{args.base}. No agent, skill or tool runs it.", file=out)
    print(f"Working directory: {root}", file=out)
    print(f"Pull request prepared: {title!r} from branch {branch} into {args.base}; you merge it.", file=out)
    print("Effects: a branch, one commit of the journal and the move inputs, a push and a pull request.", file=out)
    out.flush()


def _acknowledge(terminal: Terminal, args: argparse.Namespace, verdict: dict, titles: dict[str, str],
                 at: int) -> dict:
    """Show the summary on the terminal and build the owner's acknowledgement from the typed count."""
    report = verdict["report"]
    summary = report["regressionSummary"]
    terminal.show(f"Regression summary ({args.label} of {args.scope}, target {args.target[:12]}):")
    terminal.show(f"  hard regressions, initial count: {summary.get('hardInitialCount')}")
    terminal.show(f"  hard regressions standing after the confirmation trials: "
                  f"{summary.get('hardStandingAfterConfirmation')}")
    for ref, text in sorted(titles.items()):
        terminal.show(f"  regressed private task {ref[:12]}: {text}")
    typed = terminal.ask("Type the number of hard regressions standing after confirmation: ")
    _require(bool(_COUNT.fullmatch(typed)), "invalid-count")
    return {"format": pointers.REGRESSION_ACK, "registrationSha256": report.get("registrationSha256"),
            "verdictSha256": digest(report), "summarySha256": report.get("summarySha256"),
            "hardStandingAfterConfirmation": int(typed),
            "acknowledgedAt": datetime.fromtimestamp(at, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "owner": args.owner, "executionAuthorization": False}


def _run(argv, runner, tty_open, stdin_isatty, clock, root, out) -> dict:
    args = _parser().parse_args(argv)
    _require(bool(_SCOPE.fullmatch(args.scope)), "invalid-journal")
    gated = _plan(args)
    kind = "rollback" if args.rollback else "move"
    journal_file = root / check.journal_path(args.scope)
    base = pointers.load(journal_file) if journal_file.exists() else pointers.PointerJournal.empty(args.scope)
    _require(base.scope == args.scope, "scope-mismatch")
    seq = len(base.records)
    branch, at = _branch(args.scope, args.label, kind, seq, args.target), clock() if args.at is None else args.at
    title = f"harness pointer {kind}: {args.label} of {args.scope} to {args.target[:12]}"

    # Reads only, until the first write: inputs, titles and the text a title must not reach.
    inputs = {"format": check.INPUTS_FORMAT, "scope": args.scope, "kind": kind,
              "registration": _read_json(args.registration), "verdict": None,
              "registry": None if args.registry is None else _read_json(args.registry),
              "corpusManifest": check.CORPUS_MANIFEST if gated else None}
    verdict = _read_json(args.verdict) if gated else None
    if gated:
        _require("acknowledgement" not in verdict, "acknowledgement-supplied")
        _require(set(verdict) == {"registration", "report"} and isinstance(verdict["report"], dict)
                 and isinstance(verdict["report"].get("regressionSummary"), dict), "invalid-verdict")
    store = _read_json(args.private_store) if args.private_store else None
    titles = _titles(verdict["report"]["regressionSummary"], store) if gated else {}
    for title_text in titles.values():  # a title in text the script prepares is refused unrepeated
        _require(not any(title_text in text for text in (args.reason, args.scope, branch, title)),
                 "private-title-in-text")
    _announce(out, root, args, title, branch)

    _require(stdin_isatty(), "non-interactive")
    top = _git(runner, root, "rev-parse", "--show-toplevel", reason="not-a-repository")
    _require(Path(top).resolve() == root, "not-repository-root")
    _require(_git(runner, root, "status", "--porcelain", reason="git-failed") == "", "dirty-checkout")
    _require(_git(runner, root, "rev-parse", "HEAD", reason="git-failed")
             == _git(runner, root, "rev-parse", f"{args.remote}/{args.base}", reason="not-at-base"), "not-at-base")
    terminal = tty_open()  # the controlling terminal only; the count is never read from standard input
    try:
        if gated:
            inputs["verdict"] = {**verdict, "acknowledgement": _acknowledge(terminal, args, verdict, titles, at)}
    finally:
        terminal.close()

    corpus = root / check.CORPUS_MANIFEST if gated else None
    inputs_bytes, where = canonical(inputs), check.inputs_path(args.scope, seq)
    cited = [{"path": where, "sha256": sha256(inputs_bytes).hexdigest()}]
    if gated:
        cited.append({"path": check.CORPUS_MANIFEST, "sha256": pointers.corpus_sha256(corpus)})
    fields = {"label": args.label, "target": args.target, "actor": {"kind": "human", "id": args.owner},
              "reason": args.reason, "evidence": sorted(cited, key=lambda e: e["path"]), "at": at,
              "decision": args.decision,
              "strata": None if args.required_strata is None else args.required_strata.split(",")}
    moved = check.apply(base, inputs, fields, corpus)  # every gate runs here, before any write
    body = (f"Owner-run pointer {kind}: {args.label} of scope {args.scope} to {args.target}.\n\n"
            f"Journal tip {moved.tip}. The required check re-evaluates this move against the base. "
            f"A label grants nothing; executionAuthorization is false.")
    prepared = (moved.to_bytes() + inputs_bytes + f"{title}\n{body}".encode()).decode("utf-8", "replace")
    _require(not any(t in prepared for t in titles.values()), "private-title-in-text")

    # First write below this line.
    journal_rel = check.journal_path(args.scope)
    _git(runner, root, "checkout", "-b", branch, reason="git-failed")
    target_file = root / where
    target_file.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(target_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
    with os.fdopen(fd, "wb") as handle:
        handle.write(inputs_bytes)
    journal_file.parent.mkdir(parents=True, exist_ok=True)
    pointers.save(journal_file, moved)
    _git(runner, root, "add", "--", journal_rel, where, reason="git-failed")
    _git(runner, root, "commit", "-m", f"{title}\n\n{body}", reason="git-failed")
    _git(runner, root, "push", "-u", args.remote, branch, reason="push-failed")
    done = runner(["gh", "pr", "create", "--base", args.base, "--head", branch, "--title", title,
                   "--body", body], root)
    _require(done.returncode == 0, "pull-request-failed")
    return {"branch": branch, "journal": journal_rel, "inputs": where, "journalSha256": moved.sha256,
            "tip": moved.tip, "pullRequest": title}


if __name__ == "__main__":
    sys.exit(run(sys.argv[1:]))
