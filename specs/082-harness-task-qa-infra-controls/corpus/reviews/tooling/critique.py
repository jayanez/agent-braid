#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-082 T012 (REQ-008): Codex cross-critique of one Claude blind review.

Reconstructed on 2026-12-15 after the original script was lost (see README.md), from the
records in ``cross-critiques/codex-on-claude/``; it is not byte-identical to the script
that produced them. It was NOT run on 2026-12-15.

A cross-critique runs only after both blind reviews of the task are recorded with their
hashes (SC-008). The work directory holds what the recorded critiques cite: ``repo/`` and
``_task/`` built as in ``driver.py``, ``rules.md`` (the blind rules), ``policy.md`` (the
owner's construction and acceptance rulings that bind the critique; the caller supplies
it), and ``_reviews/claude.json`` (the critiqued review) and ``_reviews/codex.json`` (the
critic's own blind review), each checked against the hash passed on the command line.
Codex classifies every claim of the Claude review as ``verified-true``, ``false``,
``policy`` or ``unverifiable`` with evidence, lists what its own review missed, and
recommends ``accept``, ``reject`` or ``needs-owner`` (with an owner question). The
recommendation is not a decision: the owner adjudicates every disagreement.

    python3 critique.py --task pr-1013 --corpus-commit <sha> --policy policy.md \\
        --claude-review <path> --claude-sha256 <hex> --codex-review <path> --codex-sha256 <hex> --out <dir>
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shlex
import subprocess

import driver

PROMPT = """You are Codex, writing a cross-critique for SPEC-082 T012 task {task_id}.

Your current directory is a disposable work directory. Read `rules.md` and `policy.md`
first. `_reviews/claude.json` is the blind Claude review of this task (SHA-256
{claude_sha256}); `_reviews/codex.json` is your own earlier blind review (SHA-256
{codex_sha256}). Read only files inside this directory and do not use the network.

Check every claim of the Claude review against `_task/` and `repo/`. Classify each as
`verified-true`, `false` (refuted by a file you cite), `policy` (the facts are agreed and
the weight depends on the acceptance bar) or `unverifiable`, with evidence citing file
and line. List in `codexReviewMissed` what the Claude review found that your own review
missed. Recommend `accept`, `reject` or `needs-owner`; for `needs-owner` give the
`ownerQuestion` and your `recommendation`, otherwise null. List every file you read in
`readFiles`. Answer with one JSON object matching the output schema, in English.
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--task", required=True)
    parser.add_argument("--corpus-commit", required=True)
    parser.add_argument("--policy", type=Path, required=True)
    parser.add_argument("--claude-review", type=Path, required=True)
    parser.add_argument("--claude-sha256", required=True)
    parser.add_argument("--codex-review", type=Path, required=True)
    parser.add_argument("--codex-sha256", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--codex-home", default=os.path.expanduser("~/agent-braid-auth/codex"))
    args = parser.parse_args(argv)
    claude, codex = args.claude_review.read_bytes(), args.codex_review.read_bytes()
    if driver.digest(claude) != args.claude_sha256 or driver.digest(codex) != args.codex_sha256:
        raise SystemExit("review hash mismatch")
    commit = subprocess.run(["git", "rev-parse", "--verify", f"{args.corpus_commit}^{{commit}}"], cwd=driver.ROOT,
                            capture_output=True, check=True, text=True).stdout.strip()
    task_out = args.out.resolve() / args.task
    if task_out.exists():
        raise SystemExit(f"{task_out} exists; use a fresh output directory")
    task_out.mkdir(parents=True)
    record, record_bytes, files, addendum = driver.load_task(args.task, commit)
    work = task_out / "work"
    tree = driver.build_work(args.task, record, record_bytes, files, addendum, work, driver.HERE / "rules.md")
    (work / "policy.md").write_bytes(args.policy.read_bytes())
    (work / "_reviews").mkdir()
    (work / "_reviews" / "claude.json").write_bytes(claude)
    (work / "_reviews" / "codex.json").write_bytes(codex)
    prompt = PROMPT.format(task_id=args.task, claude_sha256=args.claude_sha256,
                           codex_sha256=args.codex_sha256).encode("utf-8")
    (task_out / "prompt.md").write_bytes(prompt)
    schema = task_out / "critique_schema.json"
    schema.write_bytes((driver.HERE / "critique_schema.json").read_bytes())
    last, events_path, stderr_path = task_out / "raw-output.json", task_out / "events.jsonl", task_out / "stderr.txt"
    env = {**os.environ, "CODEX_HOME": args.codex_home}
    argv_codex = driver.codex_argv(work, schema, last)
    started = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with events_path.open("wb") as events, stderr_path.open("wb") as stderr:
        process = subprocess.run(argv_codex, input=prompt, stdout=events, stderr=stderr, env=env, cwd=task_out,
                                 check=False)
    raw = last.read_bytes() if last.exists() else b""
    run = {"taskId": args.task, "corpusCommit": commit, "argv": [shlex.quote(a) for a in argv_codex],
           "startedAt": started, "exitCode": process.returncode, "tree": tree,
           "critiqued": {"name": "claude", "sha256": args.claude_sha256},
           "ownReview": {"name": "codex", "sha256": args.codex_sha256},
           "policySha256": driver.digest(args.policy.read_bytes()), "promptSha256": driver.digest(prompt),
           "rawOutputSha256": driver.digest(raw) if raw else None,
           "audit": driver.audit(events_path.read_bytes(), work), "executionAuthorization": False}
    (task_out / "run.json").write_text(json.dumps(run, indent=2) + "\n", encoding="utf-8")
    return 0 if process.returncode == 0 and raw else 1


if __name__ == "__main__":
    raise SystemExit(main())
