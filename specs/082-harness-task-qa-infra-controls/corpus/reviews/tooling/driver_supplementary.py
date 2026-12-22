#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-082 T012: preregistered supplementary blind Codex pass (2026-12-15).

Supplementary evidence for the owner adjudication only: it never replaces or changes a
canonical review (``corpus/reviews/codex/``). It reuses ``driver.py`` unchanged (same work
directory, same ``rules.md``, same ``schema.json``, same command audit) and differs from
the canonical runs only as preregistered in
``corpus/reviews/codex-supplementary/preregistration.json``:

- model ``gpt-6.2-sol`` with reasoning effort ``max`` (owner decision of 2026-12-15);
- the prompt adds one paragraph asking the reviewer to run the listed oracle tests in
  ``repo/`` for dynamic verification;
- so that the tests can run, the sandbox is ``workspace-write`` on the disposable work
  directory (a fresh copy built outside the repository for each task), with network
  access disabled;
- each task is built from the corpus commit its canonical record used.

Tasks run one at a time in the given order. The pass stops at the first task whose run
fails or whose event log reports an error (quota, limit, sign-in, model or other); it is
never retried and the model is never switched.

    python3 driver_supplementary.py --out ~/agent-braid-runs/082-t012-supp-20261215 \\
        --task pr-1013 --task pr-1026 ...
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

MODEL = "gpt-6.2-sol"
EFFORT = "max"
CANONICAL = driver.ROOT / driver.CORPUS_REL / "reviews" / "codex"

DYNAMIC = """
Supplementary pass, one addition to `rules.md`: you must also verify dynamically. In
`repo/`, run the listed oracle tests with `python3.13 -B -m unittest <ids>` (the
fail-to-pass and pass-to-pass ids of `_task/{task_id}.json`), first on the initial tree,
then with `_task/reference-solution.patch` applied (`git apply`), and compare the outcomes
with the record. The sandbox lets you write inside this work directory and the temporary
directory, with no network; writing there for test runs is allowed and overrides rule 3
of `rules.md` only for that purpose. Every other rule of `rules.md` stands. Report what you
ran and its results in `method` and the relevant rubric notes.
"""


def prompt(task_id: str) -> str:
    base = driver.PROMPT.format(task_id=task_id)
    head, tail = base.split("\nAnswer with one JSON object", 1)
    return head + DYNAMIC.format(task_id=task_id) + "\nAnswer with one JSON object" + tail


def codex_argv(work: Path, schema: Path, last: Path) -> list[str]:
    argv = [*driver.CODEX, "exec", "-m", MODEL, "-c", f"model_reasoning_effort={EFFORT}", "-c",
            "approval_policy=never", "-c", "web_search=disabled", "-c", "sandbox_workspace_write.network_access=false",
            "-s", "workspace-write", "--ephemeral", "--skip-git-repo-check", "--ignore-user-config"]
    for feature in driver.DISABLED_FEATURES:
        argv += ["--disable", feature]
    return argv + ["--output-schema", str(schema), "-o", str(last), "--json", "-C", str(work), "-"]


def canonical_commit(task_id: str) -> str:
    return json.loads((CANONICAL / f"{task_id}.json").read_text())["corpusCommit"]


def depth(events: bytes) -> dict:
    commands, usage, errors = 0, None, []
    for line in events.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        kind = event.get("type")
        if kind == "item.completed" and (event.get("item") or {}).get("type") == "command_execution":
            commands += 1
        elif kind == "turn.completed":
            usage = event.get("usage")
        elif kind in ("error", "turn.failed"):
            errors.append(event)
    return {"commandCount": commands, "usage": usage, "errors": errors}


def run_task(task_id: str, out: Path, codex_home: str) -> dict:
    commit = canonical_commit(task_id)
    task_out = out / task_id
    if task_out.exists():
        raise SystemExit(f"{task_out} exists; use a fresh output directory")
    task_out.mkdir(parents=True)
    record, record_bytes, files, addendum = driver.load_task(task_id, commit)
    work = task_out / "work"
    tree = driver.build_work(task_id, record, record_bytes, files, addendum, work, driver.HERE / "rules.md")
    text = prompt(task_id).encode("utf-8")
    (task_out / "prompt.md").write_bytes(text)
    schema = task_out / "schema.json"
    schema.write_bytes((driver.HERE / "schema.json").read_bytes())
    last, events_path, stderr_path = task_out / "raw-output.json", task_out / "events.jsonl", task_out / "stderr.txt"
    env = {**os.environ, "CODEX_HOME": codex_home}
    version = subprocess.run([*driver.CODEX, "--version"], capture_output=True, env=env, check=True).stdout.decode().strip()
    argv = codex_argv(work, schema, last)
    started = datetime.now(timezone.utc)
    with events_path.open("wb") as events, stderr_path.open("wb") as stderr:
        process = subprocess.run(argv, input=text, stdout=events, stderr=stderr, env=env, cwd=task_out, check=False)
    finished = datetime.now(timezone.utc)
    raw = last.read_bytes() if last.exists() else b""
    events_bytes = events_path.read_bytes()
    run = {
        "taskId": task_id, "corpusCommit": commit, "codexVersion": version, "argv": [shlex.quote(a) for a in argv],
        "codexHome": codex_home, "startedAt": started.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "finishedAt": finished.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "durationSeconds": round((finished - started).total_seconds(), 1), "exitCode": process.returncode,
        "taskRecordSha256": driver.digest(record_bytes),
        "taskFiles": {name: driver.digest(data) for name, data in sorted(files.items())},
        "addendumLines": len(addendum), "tree": tree,
        "inputs": {"promptSha256": driver.digest(text), "rulesSha256": driver.digest((driver.HERE / "rules.md").read_bytes()),
                   "schemaSha256": driver.digest((driver.HERE / "schema.json").read_bytes()),
                   "driverSha256": driver.digest((driver.HERE / "driver.py").read_bytes()),
                   "supplementaryDriverSha256": driver.digest(Path(__file__).read_bytes())},
        "rawOutputSha256": driver.digest(raw) if raw else None,
        "eventsSha256": driver.digest(events_bytes), "stderrSha256": driver.digest(stderr_path.read_bytes()),
        "depth": depth(events_bytes), "audit": driver.audit(events_bytes, work), "executionAuthorization": False,
    }
    (task_out / "run.json").write_text(json.dumps(run, indent=2) + "\n", encoding="utf-8")
    return run


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--task", action="append", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--codex-home", default=os.path.expanduser("~/agent-braid-auth/codex"))
    args = parser.parse_args(argv)
    for task_id in args.task:  # one at a time, in the preregistered order
        run = run_task(task_id, args.out.expanduser().resolve(), args.codex_home)
        print(json.dumps({"taskId": task_id, "exitCode": run["exitCode"], "rawOutputSha256": run["rawOutputSha256"],
                          "errors": len(run["depth"]["errors"])}), flush=True)
        if run["exitCode"] != 0 or not run["rawOutputSha256"] or run["depth"]["errors"]:
            print(json.dumps({"stoppedAt": task_id}), flush=True)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
