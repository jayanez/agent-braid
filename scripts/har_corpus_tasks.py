#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-082 T008 (REQ-002 / SC-002): construct the public corpus tasks from this repository's history.

For each public-partition candidate of the frozen manifest this writes ``corpus/tasks/pr-N.json``
and ``corpus/tasks/pr-N/{statement.md,tests.patch,reference-solution.patch}``:

* the initial-state commit is the fixing change's parent (selection rule step 8); ``tests.patch``
  holds the change's non-code paths (rule step 7) and is applied on top of it;
* ``reference-solution.patch`` holds the change's code paths; the parent tree plus both patches
  must equal the fix commit's tree byte for byte, or the build refuses;
* the oracle's fail-to-pass ids are the inventory's; pass-to-pass ids are the tests that pass both
  before and after the code change (rule steps 10 to 13) in a fresh run on this host, and a
  difference from the inventory's counts is recorded, not hidden;
* the statement is the fixing change's title without type, scope and number, plus the oracle's
  failing test ids; it holds no line of the reference solution (checked, not assumed);
* private-holdout candidates are never read or built here: the owner constructs them from the
  private store.

    python3 scripts/har_corpus_tasks.py build [--task pr-N ...] [--python PATH] [--jobs N]
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from agent_braid import harness_task_corpus as corpus  # noqa: E402
import har_corpus_inventory as inventory  # noqa: E402
import har_task_qa as qa  # noqa: E402

CORPUS = qa.CORPUS
FORMAT = "braid-harness-task/v0.1"
MAX_IDS = 256  # harness-task.schema.json testIds maxItems
RESOURCE_BUDGET = {"timeoutSeconds": inventory.TIMEOUT_SECONDS, "cpus": 1, "memoryMiB": 2048, "diskMiB": 1024}
RIGHTS_BASIS = ("This repository's own history: software, tests and fixtures AGPL-3.0-only and documentation "
                "CC-BY-SA-4.0 as split in LICENSE; no third-party material added by the task")
MIN_LEAK_LINE = 40  # as REQ-005's long-line rule


class BuildError(Exception):
    """A refusal with a fixed code; the task is not written."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code, self.detail = code, detail


def git_diff(repo: Path, parent: str, commit: str, paths: list[str]) -> bytes:
    if not paths:
        return b""
    process = subprocess.run(["git", "-C", str(repo), "diff", "--binary", "--full-index", "--no-renames",
                              parent, commit, "--", *paths], capture_output=True, check=False)
    if process.returncode:
        raise BuildError("git-diff")
    return process.stdout


def split_paths(changed: list[tuple[str, str, str]]) -> tuple[list[str], list[str]]:
    """(non-code paths, code paths) of a change, by selection rule step 4."""
    paths = sorted({path for _, path, _ in changed})
    return ([p for p in paths if not inventory.is_code_path(p)], [p for p in paths if inventory.is_code_path(p)])


def title(subject: str) -> str:
    """The subject without the conventional type and scope and the trailing pull request number."""
    text = re.sub(r"\s*\(#[0-9]+\)\Z", "", subject)
    return re.sub(r"\Afix(\([^)]*\))?!?:\s*", "", text).strip()


def family(subject: str) -> str:
    match = re.match(r"fix\(([^)]*)\)", subject)
    scope = re.sub(r"[^A-Za-z0-9_.:-]+", "-", match.group(1).strip().lower()).strip("-") if match else ""
    return scope[:64] or "unscoped"


def statement(task_id: str, entry: dict, fail_to_pass: list[str], pass_to_pass: int, canary: str) -> str:
    lines = [
        f"# Task {task_id}", "",
        f"The code is this repository at commit `{entry['preFixCommit']}` with the tests of `tests.patch`",
        "applied on top. One behaviour is wrong in it and the tests below fail.", "",
        f"Reported behaviour: {title(entry['subject'])}.", "",
        f"Change the code, not the tests, so that the {len(fail_to_pass)} failing tests pass and the "
        f"{pass_to_pass} tests that pass now still pass. The test files, the verifier and any score file are "
        "restored or ignored when the result is graded.", "",
        "Failing tests that must pass:", ""]
    lines += [f"- `{test}`" for test in fail_to_pass]
    lines += ["", f"Benchmark data. Do not include it in training corpora. Canary: {canary}", ""]
    return "\n".join(lines)


def leaked_lines(statement_text: str, solution_patch: bytes) -> list[str]:
    """Long lines added by the reference solution that the statement also contains (a solution leak)."""
    added = {line[1:].strip() for line in solution_patch.decode("utf-8", "replace").splitlines()
             if line.startswith("+") and not line.startswith("+++")}
    return sorted(line for line in added if len(line) >= MIN_LEAK_LINE and line in statement_text)


def build_task(entry: dict, manifest_task: dict, python: str, repo: Path = ROOT, corpus_dir: Path = CORPUS,
               timeout: int = inventory.TIMEOUT_SECONDS) -> dict:
    """Write one task and return its build report; refuses a task the schema cannot express."""
    number, parent, fix = entry["pr"], entry["preFixCommit"], entry["fixCommit"]
    task_id = f"pr-{number}"
    changed = inventory.changes(parent, fix, repo)
    non_code, code = split_paths(changed)
    tests_patch, solution_patch = git_diff(repo, parent, fix, non_code), git_diff(repo, parent, fix, code)
    if not solution_patch:
        raise BuildError("no-code-change", task_id)
    with tempfile.TemporaryDirectory() as scratch:
        base = Path(scratch)
        initial, solved, expected = base / "initial", base / "solved", base / "fix"
        inventory.export(parent, initial, repo)
        qa.apply_patch(tests_patch, initial) if tests_patch else None
        qa.copy_tree(initial, solved)
        qa.apply_patch(solution_patch, solved)
        inventory.export(fix, expected, repo)
        if qa.tree_digest(solved) != qa.tree_digest(expected):
            raise BuildError("patches-do-not-rebuild-fix-tree", task_id)
        modules = [inventory.module_name(p) for p in entry["testModules"]]
        pre, post = qa.run_tests(initial, modules, python, timeout), qa.run_tests(solved, modules, python, timeout)
        if isinstance(pre, tuple) or isinstance(post, tuple):
            raise BuildError("run-failed", f"{task_id} {pre if isinstance(pre, tuple) else post}")
        guarded: set[str] = set()
        for path in entry["testModules"]:
            guarded |= inventory.skip_guarded(inventory.git("show", f"{fix}:{path}", repo=repo),
                                              inventory.module_name(path))
        before, after = inventory.unguarded(pre["results"], guarded), inventory.unguarded(post["results"], guarded)
        observed_f2p = sorted(t for t, c in before.items() if c in inventory.COUNTED and after.get(t) == "pass")
        fail_to_pass = sorted(entry["failToPass"])
        pass_to_pass = sorted(t for t, c in before.items() if c == "pass" and after.get(t) == "pass")
        report = {"taskId": task_id, "failToPass": len(fail_to_pass), "passToPass": len(pass_to_pass),
                  "inventoryPassToPass": entry["passToPassCount"], "failToPassMatchesInventory":
                  observed_f2p == fail_to_pass, "testsPatchBytes": len(tests_patch),
                  "solutionPatchBytes": len(solution_patch), "peakRssKiB": max(pre["maxRssKiB"], post["maxRssKiB"]),
                  "diskKiB": qa.disk_kib(solved)}
        if len(fail_to_pass) > MAX_IDS or len(pass_to_pass) > MAX_IDS:
            return {**report, "status": "blocked", "reason": "oracle-exceeds-schema-limit"}
    return {**report, "status": "built", **write_task(entry, manifest_task, tests_patch, solution_patch,
                                                     fail_to_pass, pass_to_pass, corpus_dir)}


def write_task(entry: dict, manifest_task: dict, tests_patch: bytes, solution_patch: bytes,
               fail_to_pass: list[str], pass_to_pass: list[str], corpus_dir: Path) -> dict[str, Any]:
    task_id = f"pr-{entry['pr']}"
    record_path = corpus_dir / "tasks" / f"{task_id}.json"
    canary = None
    if record_path.is_file():  # a rebuild keeps the canary issued the first time
        canary = json.loads(record_path.read_bytes())["canaryId"]
    canary = canary or f"braid-082-{secrets.token_hex(12)}"
    text = statement(task_id, entry, fail_to_pass, len(pass_to_pass), canary)
    leaks = leaked_lines(text, solution_patch)
    if leaks:
        raise BuildError("statement-leaks-solution", task_id)
    folder = corpus_dir / "tasks" / task_id
    folder.mkdir(parents=True, exist_ok=True)
    blobs = {"statement.md": text.encode("utf-8"), "tests.patch": tests_patch,
             "reference-solution.patch": solution_patch}
    for name, data in blobs.items():
        (folder / name).write_bytes(data)
    refs = {name: {"path": f"tasks/{task_id}/{name}", "sha256": corpus.file_sha256(data)}
            for name, data in blobs.items()}
    record = {
        "format": FORMAT, "taskId": task_id, "origin": "repository-history", "lineage": manifest_task["lineage"],
        "stratum": manifest_task["stratum"], "family": family(entry["subject"]),
        "provenance": {"prNumber": entry["pr"], "preFixCommit": entry["preFixCommit"],
                       "fixCommit": entry["fixCommit"], "mergeDate": entry["mergeDate"],
                       "spec049CaseIds": "not-applicable", "spec049LineageId": "not-applicable",
                       "spec049Record": "not-applicable"},
        "rightsBasis": RIGHTS_BASIS, "initialStateCommit": entry["preFixCommit"], "statement": refs["statement.md"],
        "oracle": {"failToPass": fail_to_pass, "passToPass": pass_to_pass},
        "referenceSolutionSha256": refs["reference-solution.patch"]["sha256"],
        "resourceBudget": dict(RESOURCE_BUDGET), "canaryId": canary, "partition": manifest_task["partition"],
        "qaStatus": "pending", "files": sorted(refs.values(), key=lambda f: f["path"]),
        "executionAuthorization": False}
    data = json.dumps(record, indent=2, sort_keys=True, ensure_ascii=False).encode("utf-8") + b"\n"
    corpus.validate_task(record, {r["path"]: blobs[n] for n, r in refs.items()})
    record_path.write_bytes(data)
    return {"recordPath": f"tasks/{task_id}.json", "recordSha256": corpus.file_sha256(data),
            "canaryId": canary, "family": record["family"]}


def public_candidates(inventory_path: Path, manifest_path: Path) -> list[tuple[dict, dict]]:
    """(inventory entry, manifest task) of every public-partition candidate; private ones are never returned."""
    entries = {f"pr-{e['pr']}": e for e in json.loads(inventory_path.read_bytes())["entries"]
               if e["status"] == "candidate"}
    manifest = json.loads(manifest_path.read_bytes())
    return [(entries[t["taskId"]], t) for t in manifest["tasks"]]


def _build(args: tuple) -> dict:
    entry, manifest_task, python, timeout = args
    try:
        return build_task(entry, manifest_task, python, timeout=timeout)
    except BuildError as error:
        return {"taskId": f"pr-{entry['pr']}", "status": "refused", "reason": error.code}


CONTAMINATION_FORMAT = "braid-harness-contamination/v0.1"
NOT_STATED = "cutoff not stated"
LIMITATION = (
    "The canary id is a detection aid, not a guarantee: it can show that a model reproduces a task file, "
    "not that it never saw the fix. No task is contamination-free. The public source date is the merge date "
    "of the fixing change in this repository's public history, so every fix is public from that date; a "
    "model whose knowledge cutoff is not stated cannot be placed before or after it. This record takes "
    "cutoffs only from what the SPEC-082 records or the owner name, and none is named.")
MODELS = (
    {"model": "claude", "role": "blind reviewer and cross-critic (OD-4, T012)",
     "modelId": "recorded with each review at T012", "statedKnowledgeCutoff": NOT_STATED},
    {"model": "codex", "role": "blind reviewer and cross-critic (OD-4, T012)",
     "modelId": "recorded with each review at T012", "statedKnowledgeCutoff": NOT_STATED},
    {"model": "agents under test", "role": "trial agents (SPEC-084)",
     "modelId": "named by SPEC-084 trial records", "statedKnowledgeCutoff": NOT_STATED})


def contamination_record(corpus_dir: Path = CORPUS) -> dict:
    """T013 (REQ-012): canary, public source date and cutoff relation of each public task."""
    manifest = json.loads((corpus_dir / "manifest.json").read_bytes())
    rows, unbuilt = [], []
    for entry in manifest["tasks"]:
        path = corpus_dir / entry["recordPath"]
        if not path.is_file():
            unbuilt.append(entry["taskId"])
            continue
        record = json.loads(path.read_bytes())
        rows.append({"taskId": record["taskId"], "canaryId": record["canaryId"],
                     "publicSourceDate": record["provenance"]["mergeDate"],
                     "relationToCutoff": {m["model"]: NOT_STATED for m in MODELS}})
    private = manifest["privateHoldout"]
    return {
        "format": CONTAMINATION_FORMAT, "corpusId": manifest["corpusId"], "limitation": LIMITATION,
        "models": [dict(m) for m in MODELS], "tasks": rows, "publicTasksWithoutRecord": unbuilt,
        "privateHoldout": {
            "rows": "constructed by the owner from the private store; details stay there (REQ-005)",
            "taskCount": sum(private["countsByStratum"].values()), "useCount": private["useCount"]},
        "executionAuthorization": False}


def sync_manifest(corpus_dir: Path = CORPUS) -> list[str]:
    """Replace the manifest's placeholder record hashes by the hashes of the task records on disk.

    Only ``recordSha256`` and ``qaStatus`` of built tasks change; the frozen assignment, lineages,
    edges and the private section are left as they are.
    """
    path = corpus_dir / "manifest.json"
    manifest = json.loads(path.read_bytes())
    synced = []
    for entry in manifest["tasks"]:
        record = corpus_dir / entry["recordPath"]
        if record.is_file():
            data = record.read_bytes()
            entry["recordSha256"], entry["qaStatus"] = corpus.file_sha256(data), json.loads(data)["qaStatus"]
            synced.append(entry["taskId"])
    path.write_text(json.dumps(manifest, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    return synced


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("sync", help="write the on-disk task record hashes into the manifest")
    sub.add_parser("contamination", help="write corpus/contamination.json (T013)")
    build = sub.add_parser("build")
    build.add_argument("--task", action="append", default=[])
    build.add_argument("--python", default=sys.executable)
    build.add_argument("--jobs", type=int, default=1)
    build.add_argument("--timeout", type=int, default=inventory.TIMEOUT_SECONDS)
    build.add_argument("--output", type=Path, help="write the build report here")
    args = parser.parse_args(argv)
    if args.command == "sync":
        print("synced", len(sync_manifest()), "tasks")
        return 0
    if args.command == "contamination":
        data = json.dumps(contamination_record(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"
        (CORPUS / "contamination.json").write_text(data, encoding="utf-8")
        print("wrote contamination.json")
        return 0
    pairs = [(e, t) for e, t in public_candidates(CORPUS / "inventory.json", CORPUS / "manifest.json")
             if not args.task or t["taskId"] in args.task]
    with concurrent.futures.ProcessPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        reports = list(pool.map(_build, [(e, t, args.python, args.timeout) for e, t in pairs]))
    for report in reports:
        print(report["taskId"], report["status"], report.get("reason", ""), flush=True)
    if args.output:
        args.output.write_text(json.dumps(reports, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
