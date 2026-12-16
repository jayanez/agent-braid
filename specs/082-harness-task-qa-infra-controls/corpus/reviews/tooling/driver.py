#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-082 T012 (REQ-008): blind Codex review of one corpus task, one task at a time.

Reconstructed on 2026-12-15 after the original driver was lost (see README.md); it is not
byte-identical to the script that produced the 2026-12-14 records.

For each task the driver:

1. reads the task record and its files from git at the pinned corpus commit and checks
   every listed SHA-256;
2. builds a disposable work directory outside the repository holding only
   ``repo/`` (the initial commit with ``tests.patch`` applied, seeded with the real history
   up to the initial commit plus one seed commit, OD-12b, via ``scripts/har_task_qa.py``;
   the leak check fails closed), ``_task/`` (record, statement, addendum lines,
   tests.patch, reference-solution.patch) and ``rules.md``;
3. runs ``codex exec -s read-only --ephemeral`` in that directory with the blind prompt
   and ``schema.json`` as the output schema, approvals off, user config ignored, plugins,
   apps, browser and computer use and hooks disabled, and web search disabled;
4. keeps the raw final message, the JSONL event log and stderr, and writes ``run.json``
   with every input and output hash, the leak check, the codex version and an audit of
   the shell commands the reviewer ran (any absolute path outside the work directory is
   flagged).

It never reads a review, a cross-critique, a QA record, the evidence folder or an owner
decision, and it never writes into the repository. It grants nothing
(``executionAuthorization`` false).

    python3 driver.py --task pr-1134 --corpus-commit <sha> --out <scratch dir>
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = next(p for p in HERE.parents if (p / "scripts" / "har_task_qa.py").is_file())
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
import har_task_qa as qa  # noqa: E402
import har_corpus_inventory as inventory  # noqa: E402

CORPUS_REL = "specs/082-harness-task-qa-infra-controls/corpus"
CODEX = ["npx", "-y", "@openai/codex@0.177.4"]
MODEL = "gpt-6.1-terra"
EFFORT = "high"
DISABLED_FEATURES = ("plugins", "apps", "browser_use", "computer_use", "hooks")

PROMPT = """You are a blind reviewer of one benchmark task ({task_id}) for SPEC-082 T012.

Your current directory is a disposable work directory. Read `rules.md` first and follow it
exactly: read only files inside this directory, do not use the network, do not look for
the fix commit or for any other review, critique, QA record or decision about this task,
and do not modify anything.

Then review the task in `_task/` against the initial tree in `repo/`: the record
`_task/{task_id}.json`, `_task/statement.md`, `_task/addendum.json`, `_task/tests.patch`,
`_task/reference-solution.patch`, the bodies of the listed oracle tests and the code they
exercise. Judge every rubric criterion of `rules.md`, then give the verdict.

Answer with one JSON object that matches the output schema: `read` (every file you read,
relative to this directory), `method`, `rubric` (the seven criteria, each with
`judgement` and `notes`), `commonObservations`, `verdict` (`accept` or `reject`) and
`reasons`. Write in English.
"""


def digest(data: bytes) -> str:
    return sha256(data).hexdigest()


def git_show(commit: str, path: str) -> bytes:
    return subprocess.run(["git", "show", f"{commit}:{path}"], cwd=ROOT, capture_output=True,
                          check=True).stdout


def load_task(task_id: str, commit: str) -> tuple[dict, bytes, dict[str, bytes], list]:
    record_bytes = git_show(commit, f"{CORPUS_REL}/tasks/{task_id}.json")
    record = json.loads(record_bytes)
    files = {}
    for entry in record["files"]:
        data = git_show(commit, f"{CORPUS_REL}/{entry['path']}")
        if digest(data) != entry["sha256"]:
            raise SystemExit(f"{task_id}: hash mismatch for {entry['path']}")
        files[entry["path"].rsplit("/", 1)[1]] = data
    addenda = json.loads(git_show(commit, f"{CORPUS_REL}/statement-addenda.json"))
    return record, record_bytes, files, list(addenda.get(task_id, []))


def build_work(task_id: str, record: dict, record_bytes: bytes, files: dict[str, bytes], addendum: list,
               work: Path, rules: Path) -> dict:
    work.mkdir(parents=True)
    task_dir = work / "_task"
    task_dir.mkdir()
    (task_dir / f"{task_id}.json").write_bytes(record_bytes)
    for name in ("statement.md", "tests.patch", "reference-solution.patch"):
        (task_dir / name).write_bytes(files[name])
    (task_dir / "addendum.json").write_text(
        json.dumps({"taskId": task_id, "requiredInterfaceDetails": addendum}, indent=2) + "\n", encoding="utf-8")
    (work / "rules.md").write_bytes(rules.read_bytes())
    repo = work / "repo"
    base = record["initialStateCommit"]
    fix = record["provenance"]["fixCommit"]
    with qa.task_history(ROOT, base) as history:
        repo.mkdir()
        inventory.export(base, repo, ROOT)
        qa.apply_patch(files["tests.patch"], repo)
        qa.git_seed(repo, history, base, dissociate=True)
        leak = qa.git_leak_check(repo, history, base, fix)
    return {"gitLeakCheck": leak, "seedCommit": qa._git(repo, "rev-parse", "HEAD").strip(),
            "treeDigest": qa.tree_digest(repo, {".git"})}


def codex_argv(work: Path, schema: Path, last: Path) -> list[str]:
    argv = [*CODEX, "exec", "-m", MODEL, "-c", f"model_reasoning_effort={EFFORT}", "-c", "approval_policy=never",
            "-c", "web_search=disabled", "-s", "read-only", "--ephemeral", "--skip-git-repo-check",
            "--ignore-user-config"]
    for feature in DISABLED_FEATURES:
        argv += ["--disable", feature]
    return argv + ["--output-schema", str(schema), "-o", str(last), "--json", "-C", str(work), "-"]


SHELL_WRAPPER = re.compile(r"^/bin/(?:zsh|bash|sh) -l?c ")
ABS_PATH = re.compile(r"(?<![\w.])(/[^\s'\"|;&<>()]+|~[^\s'\"|;&<>()]*)")


def audit(events: bytes, work: Path) -> dict:
    """Shell commands the reviewer ran, and any absolute path in them outside the work directory."""
    allowed = {str(work), str(work.resolve())}
    commands, outside = [], []
    for line in events.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        item = event.get("item") or {}
        if event.get("type") == "item.completed" and item.get("type") == "command_execution":
            command = item.get("command", "")
            commands.append(command)
            body = SHELL_WRAPPER.sub("", command)  # codex runs every command as `/bin/zsh -lc '...'`
            if re.search(r"(^|[\s/'\"=])\.\.(/|\s|$|['\"])", body):
                outside.append({"command": command, "path": ".."})
            for path in ABS_PATH.findall(body):
                if path.startswith("/dev/") or any(path == a or path.startswith(a + "/") for a in allowed):
                    continue
                outside.append({"command": command, "path": path})
    return {"commandCount": len(commands), "pathsOutsideWorkDirectory": outside}


def run_task(task_id: str, commit: str, out: Path, codex_home: str) -> dict:
    task_out = out / task_id
    if task_out.exists():
        raise SystemExit(f"{task_out} exists; use a fresh output directory")
    task_out.mkdir(parents=True)
    rules, schema = HERE / "rules.md", HERE / "schema.json"
    record, record_bytes, files, addendum = load_task(task_id, commit)
    work = task_out / "work"
    tree = build_work(task_id, record, record_bytes, files, addendum, work, rules)
    prompt = PROMPT.format(task_id=task_id).encode("utf-8")
    (task_out / "prompt.md").write_bytes(prompt)
    schema_copy = task_out / "schema.json"
    schema_copy.write_bytes(schema.read_bytes())
    last, events_path, stderr_path = task_out / "raw-output.json", task_out / "events.jsonl", task_out / "stderr.txt"
    env = {**os.environ, "CODEX_HOME": codex_home}
    version = subprocess.run([*CODEX, "--version"], capture_output=True, env=env, check=True).stdout.decode().strip()
    argv = codex_argv(work, schema_copy, last)
    started = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with events_path.open("wb") as events, stderr_path.open("wb") as stderr:
        process = subprocess.run(argv, input=prompt, stdout=events, stderr=stderr, env=env, cwd=task_out,
                                 check=False)
    finished = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    raw = last.read_bytes() if last.exists() else b""
    run = {
        "taskId": task_id, "corpusCommit": commit, "codexVersion": version, "argv": [shlex.quote(a) for a in argv],
        "codexHome": codex_home, "startedAt": started, "finishedAt": finished, "exitCode": process.returncode,
        "taskRecordSha256": digest(record_bytes),
        "taskFiles": {name: digest(data) for name, data in sorted(files.items())},
        "addendumLines": len(addendum), "tree": tree,
        "inputs": {"promptSha256": digest(prompt), "rulesSha256": digest(rules.read_bytes()),
                   "schemaSha256": digest(schema.read_bytes()), "driverSha256": digest(Path(__file__).read_bytes())},
        "rawOutputSha256": digest(raw) if raw else None,
        "eventsSha256": digest(events_path.read_bytes()), "stderrSha256": digest(stderr_path.read_bytes()),
        "audit": audit(events_path.read_bytes(), work), "executionAuthorization": False,
    }
    (task_out / "run.json").write_text(json.dumps(run, indent=2) + "\n", encoding="utf-8")
    return run


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--task", action="append", required=True)
    parser.add_argument("--corpus-commit", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--codex-home", default=os.path.expanduser("~/agent-braid-auth/codex"))
    args = parser.parse_args(argv)
    commit = subprocess.run(["git", "rev-parse", "--verify", f"{args.corpus_commit}^{{commit}}"], cwd=ROOT,
                            capture_output=True, check=True, text=True).stdout.strip()
    for task_id in args.task:  # one task at a time, never in parallel
        run = run_task(task_id, commit, args.out.resolve(), args.codex_home)
        print(json.dumps({k: run[k] for k in ("taskId", "exitCode", "codexVersion", "rawOutputSha256")}))
        if run["exitCode"] != 0 or not run["rawOutputSha256"]:
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
