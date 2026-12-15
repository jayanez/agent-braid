#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-082 T008 (REQ-002 / SC-002): construct the public corpus tasks from this repository's history.

For each public-partition candidate of the frozen manifest this writes ``corpus/tasks/pr-N.json``
and ``corpus/tasks/pr-N/{statement.md,tests.patch,reference-solution.patch}``:

Construction as amended by the owner on 2026-12-13 (OD-8, OD-9 in the SPEC-082 spec):

* the initial-state commit is the fixing change's parent; ``tests.patch`` holds only the change's
  test paths (under ``tests/``, plus other paths in a ``fixtures`` directory) and is applied on top of it;
* ``reference-solution.patch`` holds the change's code paths. Documentation, specification,
  evidence and changelog paths (non-code, non-test) are dropped from both patches and listed in
  the build report; parent + both patches must equal the fix commit's tree on every path except
  the dropped ones, or the build refuses;
* the oracle's fail-to-pass ids are the tests of every test module the change adds or modifies
  (union with the inventory's modules) that are counted-failing on the initial state and pass on
  the solved state, minus skip-guarded ids; pass-to-pass ids are those that pass on both. The
  inventory's fail-to-pass ids are recorded next to the observed ones; a difference is recorded,
  not hidden. OD-10: a ``test-error`` before and a pass after counts as fail-to-pass (``COUNTED`` here only;
  the frozen inventory is unchanged). OD-11: a dropped path whose SHA-256 at the fix commit appears in the
  solution patch stays in ``tests.patch`` as a fixture. OD-15: a dropped path that an inventory fail-to-pass
  test cannot pass without (the observed oracle lacks the test, and restoring the path restores it) also stays
  in ``tests.patch`` as a fixture;
* the statement lists the fixing change's title and the behaviours of its message body, the
  oracle's failing test ids and the per-task interface details of ``statement-addenda.json``; it
  holds no long line of the reference solution (checked, not assumed);
* private-holdout candidates are never read or built here: the owner constructs them from the
  private store.

    python3 scripts/har_corpus_tasks.py build [--task pr-N ...] [--python PATH] [--jobs N]
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
from pathlib import Path, PurePosixPath
import re
import secrets
import shutil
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


def is_fixture_path(path: str) -> bool:
    """A path with a ``fixtures`` directory component: data the tests read, not narrative."""
    return "fixtures" in PurePosixPath(path).parent.parts


COUNTED = ("assertion", "code-error", "test-error")  # OD-10; the frozen inventory counts the first two only


def pinned_fixtures(dropped: list[str], fix: str, solution_patch: bytes, repo: Path) -> list[str]:
    """Dropped paths whose SHA-256 at the fix commit appears literally in the solution patch (OD-11)."""
    pinned = []
    for path in dropped:
        process = subprocess.run(["git", "-C", str(repo), "show", f"{fix}:{path}"], capture_output=True, check=False)
        if process.returncode == 0 and corpus.file_sha256(process.stdout).encode() in solution_patch:
            pinned.append(path)
    return pinned


def restore_dropped(solved: Path, expected: Path, dropped: list[str], skip: str | None, target: Path) -> None:
    """``target`` = a copy of the solved tree with every dropped path at its fix-commit state except ``skip``."""
    qa.copy_tree(solved, target)
    for path in dropped:
        if path == skip:
            continue
        source, destination = expected / path, target / path
        if source.is_file():
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, destination)
        else:  # the fix removes it
            destination.unlink(missing_ok=True)


def read_fixtures(missing: list[str], dropped: list[str], solved: Path, expected: Path, modules: list[str],
                  guarded: set[str], python: str, timeout: int) -> list[str]:
    """OD-15: the dropped paths that an inventory fail-to-pass test cannot pass without.

    ``missing`` are the inventory's fail-to-pass ids that the observed oracle lacks. With every dropped path
    restored to its fix-commit state, the ids of ``missing`` that then pass depend on a dropped path (none: no path
    is kept). A dropped path is a fixture when restoring all the others but it makes one of those ids fail again:
    a test reads it and fails only for want of it. Deterministic (sorted paths, no model, no network). A path a
    test merely reads, whose parent version suffices, is not kept; neither is an unread one.
    """
    def passing(skip: str | None) -> set[str]:
        with tempfile.TemporaryDirectory() as scratch:
            tree = Path(scratch) / "tree"
            restore_dropped(solved, expected, dropped, skip, tree)
            run = qa.run_tests(tree, modules, python, timeout)
        if isinstance(run, tuple):
            raise BuildError("read-fixture-run-failed", f"{run}")
        return {t for t, c in inventory.unguarded(run["results"], guarded).items() if c == "pass"}

    depends = passing(None) & set(missing)
    if not depends:
        return []
    return [path for path in sorted(dropped) if depends - passing(path)]


def split_paths(changed: list[tuple[str, str, str]]) -> tuple[list[str], list[str], list[str]]:
    """(test paths, code paths, dropped paths) of a change.

    Test paths are under ``tests/`` plus any other non-code path with a ``fixtures`` directory component (a
    fixture the tests read, such as ``specs/NNN-x/fixtures/...``). Code paths are the inventory's. Every other
    path (docs, specs, evidence, changelogs, markdown outside ``tests/``) is dropped from both patches.
    """
    paths = sorted({path for _, path, _ in changed})
    code = [p for p in paths if inventory.is_code_path(p)]
    tests = [p for p in paths if inventory.is_test_path(p) or (p not in code and is_fixture_path(p))]
    return tests, code, [p for p in paths if p not in tests and p not in code]


def title(subject: str) -> str:
    """The subject without the conventional type and scope and the trailing pull request number."""
    text = re.sub(r"\s*\(#[0-9]+\)\Z", "", subject)
    return re.sub(r"\Afix(\([^)]*\))?!?:\s*", "", text).strip()


def family(subject: str) -> str:
    match = re.match(r"fix\(([^)]*)\)", subject)
    scope = re.sub(r"[^A-Za-z0-9_.:-]+", "-", match.group(1).strip().lower()).strip("-") if match else ""
    return scope[:64] or "unscoped"


BULLET = re.compile(r"\A\s*[*-]\s+(.*\S)\s*\Z")
CONVENTIONAL = re.compile(r"\A([a-z]+)(\([^)]*\))?!?:\s*")
NON_BEHAVIOUR_TYPES = {"chore", "docs", "test", "ci", "style", "build"}
PATHISH = re.compile(r"[\w./-]+\.(?:py|md|json|toml|yml|yaml|sh|txt|cfg|ini|js|ts)\b")
MAX_BEHAVIOURS = 8  # the title and at most seven bullets
MAX_BEHAVIOUR_CHARS = 200


def bullets(body: str) -> list[str]:
    """Each bullet of a message body (``*`` or ``-`` in column 0) with its indented continuation lines joined."""
    items: list[list[str]] = []
    for raw in body.splitlines():
        match = BULLET.match(raw)
        if match and not raw[:1].isspace():
            items.append([match.group(1).strip()])
        elif items and items[-1] and raw[:1].isspace() and raw.strip():
            items[-1].append(raw.strip())
        elif raw.strip():
            items.append([])  # a paragraph that is not a bullet ends the previous bullet
    return [" ".join(item) for item in items if item]


def behaviours(entry: dict, body: str, solution_patch: bytes, solution_paths: list[str]) -> list[str]:
    """The title first, then the first sentence of each behaviour bullet of the fix commit's message body.

    A ``chore``, ``docs``, ``test``, ``ci``, ``style`` or ``build`` entry, one that names a file (a solution path
    or any text ending in a file extension), repeats a solution line of 40 characters or more or exceeds 200
    characters, and a duplicate are left out; at most 8 are kept, the title included.
    """
    out = [title(entry["subject"])]
    head = out[0].rstrip(".;:! ").lower()
    names = {PurePosixPath(p).name for p in solution_paths} | set(solution_paths)
    for text in bullets(body):
        if head and CONVENTIONAL.sub("", text, count=1).rstrip(".;:! ").lower().startswith(head):
            continue  # a bullet that repeats the title (or starts with it) adds no behaviour
        kind = CONVENTIONAL.match(text)
        if kind and kind.group(1) in NON_BEHAVIOUR_TYPES:
            continue
        text = CONVENTIONAL.sub("", text, count=1)
        text = re.split(r"(?<=[.;:])\s+", text.strip())[0].rstrip(".;:").strip()
        if (not text or len(text) > MAX_BEHAVIOUR_CHARS or text in out or PATHISH.search(text)
                or any(name in text for name in names) or leaked_lines(text, solution_patch)):
            continue
        out.append(text)
        if len(out) >= MAX_BEHAVIOURS:
            break
    return out


def load_addenda(corpus_dir: Path) -> dict[str, list[str]]:
    """Per-task lines of ``statement-addenda.json`` (task id to a list of lines); an absent file means none."""
    path = corpus_dir / "statement-addenda.json"
    if not path.is_file():
        return {}
    data = json.loads(path.read_bytes())
    if not isinstance(data, dict) or any(
            not isinstance(v, list) or not all(isinstance(x, str) and x for x in v) for v in data.values()):
        raise BuildError("addenda-invalid", path.name)
    return data


def statement(task_id: str, entry: dict, fail_to_pass: list[str], pass_to_pass: int, canary: str,
              reported: list[str] | None = None, addendum: list[str] | None = None) -> str:
    reported = reported or [title(entry["subject"])]
    lines = [
        f"# Task {task_id}", "",
        f"The code is this repository at commit `{entry['preFixCommit']}` with the tests of `tests.patch`",
        "applied on top. The tests below fail; make them pass.", ""]
    if len(reported) > 1:
        lines += ["Reported behaviours:", ""] + [f"- {text}" for text in reported]
    else:
        lines += [f"Reported behaviour: {reported[0]}."]
    if addendum:
        lines += ["", "Required interface details:", ""] + [f"- {text}" for text in addendum]
    lines += [
        "", f"Change the code, not the tests, so that the {len(fail_to_pass)} failing tests pass and the "
        f"{pass_to_pass} tests that pass now still pass. The test files, the verifier and any score file are "
        "restored or ignored when the result is graded.", "",
        "Failing tests that must pass:", ""]
    lines += [f"- `{test}`" for test in fail_to_pass]
    lines += ["", f"Benchmark data. Do not include it in training corpora. Canary: {canary}", ""]
    return "\n".join(lines)


def commit_body(repo: Path, commit: str) -> str:
    """The fixing change's message without its subject line."""
    return inventory.git("log", "-1", "--format=%b", commit, repo=repo).decode("utf-8", "replace")


def leaked_lines(statement_text: str, solution_patch: bytes) -> list[str]:
    """Long lines added by the reference solution that the statement also contains (a solution leak)."""
    added = {line[1:].strip() for line in solution_patch.decode("utf-8", "replace").splitlines()
             if line.startswith("+") and not line.startswith("+++")}
    return sorted(line for line in added if len(line) >= MIN_LEAK_LINE and line in statement_text)


def rebuild_matches(solved: Path, expected: Path, dropped: list[str]) -> bool:
    """Whether the solved tree equals the fix tree on every path except the dropped ones."""
    ignore = set(dropped)
    return qa.tree_digest(solved, ignore) == qa.tree_digest(expected, ignore)


def build_task(entry: dict, manifest_task: dict, python: str, repo: Path = ROOT, corpus_dir: Path = CORPUS,
               timeout: int = inventory.TIMEOUT_SECONDS) -> dict:
    """Write one task and return its build report; refuses a task the schema cannot express."""
    number, parent, fix = entry["pr"], entry["preFixCommit"], entry["fixCommit"]
    task_id = f"pr-{number}"
    changed = inventory.changes(parent, fix, repo)
    test_paths, code, dropped = split_paths(changed)
    solution_patch = git_diff(repo, parent, fix, code)
    if not solution_patch:
        raise BuildError("no-code-change", task_id)
    pinned = pinned_fixtures(dropped, fix, solution_patch, repo)
    test_paths, dropped = sorted(test_paths + pinned), [p for p in dropped if p not in pinned]
    module_paths = sorted(set(entry["testModules"]) | set(inventory.test_modules(changed)))
    read: list[str] = []
    built = observe(entry, test_paths, dropped, solution_patch, module_paths, python, repo, timeout, search=True)
    if built["read"]:  # OD-15: rebuild once with the fixtures a test cannot pass without
        read = built["read"]
        test_paths, dropped = sorted(test_paths + read), [p for p in dropped if p not in read]
        built = observe(entry, test_paths, dropped, solution_patch, module_paths, python, repo, timeout,
                        search=False)
    report, tests_patch, fail_to_pass, pass_to_pass = (built[k] for k in
                                                       ("report", "testsPatch", "failToPass", "passToPass"))
    report.update({"testModules": module_paths, "droppedPaths": dropped, "pinnedFixtures": pinned,
                   "readFixtures": read})
    if len(fail_to_pass) > MAX_IDS or len(pass_to_pass) > MAX_IDS:
        return {**report, "status": "blocked", "reason": "oracle-exceeds-schema-limit"}
    reported = behaviours(entry, commit_body(repo, fix), solution_patch, code)
    return {**report, "status": "built", "reportedBehaviours": len(reported),
            **write_task(entry, manifest_task, tests_patch, solution_patch, fail_to_pass, pass_to_pass, corpus_dir,
                         reported)}


def observe(entry: dict, test_paths: list[str], dropped: list[str], solution_patch: bytes,
            module_paths: list[str], python: str, repo: Path, timeout: int, search: bool) -> dict:
    """Seed the trees, run the test modules before and after the solution and derive the oracle.

    With ``search`` the result also names, in ``read``, the dropped paths OD-15 keeps as fixtures (the caller
    rebuilds with them in ``tests.patch``); the oracle of that first pass is then not used.
    """
    parent, fix = entry["preFixCommit"], entry["fixCommit"]
    task_id = f"pr-{entry['pr']}"
    tests_patch = git_diff(repo, parent, fix, test_paths)
    with tempfile.TemporaryDirectory() as scratch, qa.task_history(repo, parent) as history:
        base = Path(scratch)
        initial, solved, expected = base / "initial", base / "solved", base / "fix"
        inventory.export(parent, initial, repo)
        qa.apply_patch(tests_patch, initial) if tests_patch else None
        # OD-12b: real history up to the parent plus one deterministic seed commit after tests.patch; the
        # solution stays uncommitted. The leak check fails closed in both trees.
        qa.git_seed(initial, history, parent)
        qa.copy_tree(initial, solved)
        leak = {name: qa.git_leak_check(tree, history, parent, fix)
                for name, tree in (("initial", initial), ("solved", solved))}
        qa.apply_patch(solution_patch, solved)
        inventory.export(fix, expected, repo)
        if not rebuild_matches(solved, expected, dropped):
            raise BuildError("patches-do-not-rebuild-fix-tree", task_id)
        modules = [inventory.module_name(p) for p in module_paths]
        pre, post = qa.run_tests(initial, modules, python, timeout), qa.run_tests(solved, modules, python, timeout)
        if isinstance(pre, tuple) or isinstance(post, tuple):
            raise BuildError("run-failed", f"{task_id} {pre if isinstance(pre, tuple) else post}")
        guarded: set[str] = set()
        for path in module_paths:
            guarded |= inventory.skip_guarded(inventory.git("show", f"{fix}:{path}", repo=repo),
                                              inventory.module_name(path))
        before, after = inventory.unguarded(pre["results"], guarded), inventory.unguarded(post["results"], guarded)
        fail_to_pass = sorted(t for t, c in before.items() if c in COUNTED and after.get(t) == "pass")
        inventory_f2p = sorted(entry["failToPass"])
        read: list[str] = []
        missing = sorted(set(inventory_f2p) - set(fail_to_pass) - guarded)
        if search and missing and dropped:
            read = read_fixtures(missing, dropped, solved, expected, modules, guarded, python, timeout)
        if not fail_to_pass and not read:
            raise BuildError("no-fail-to-pass", task_id)
        pass_to_pass = sorted(t for t, c in before.items() if c == "pass" and after.get(t) == "pass")
        report = {"taskId": task_id, "failToPass": len(fail_to_pass), "passToPass": len(pass_to_pass),
                  "inventoryFailToPass": len(inventory_f2p), "inventoryPassToPass": entry["passToPassCount"],
                  "failToPassMatchesInventory": fail_to_pass == inventory_f2p,
                  "failToPassOnlyObserved": sorted(set(fail_to_pass) - set(inventory_f2p)),
                  "failToPassOnlyInventory": sorted(set(inventory_f2p) - set(fail_to_pass)),
                  "gitLeakCheck": leak, "testsPatchBytes": len(tests_patch),
                  "solutionPatchBytes": len(solution_patch), "peakRssKiB": max(pre["maxRssKiB"], post["maxRssKiB"]),
                  "diskKiB": qa.disk_kib(solved)}
    return {"read": read, "report": report, "testsPatch": tests_patch, "failToPass": fail_to_pass,
            "passToPass": pass_to_pass}


def write_task(entry: dict, manifest_task: dict, tests_patch: bytes, solution_patch: bytes,
               fail_to_pass: list[str], pass_to_pass: list[str], corpus_dir: Path,
               reported: list[str] | None = None) -> dict[str, Any]:
    task_id = f"pr-{entry['pr']}"
    record_path = corpus_dir / "tasks" / f"{task_id}.json"
    canary = None
    if record_path.is_file():  # a rebuild keeps the canary issued the first time
        canary = json.loads(record_path.read_bytes())["canaryId"]
    canary = canary or f"braid-082-{secrets.token_hex(12)}"
    text = statement(task_id, entry, fail_to_pass, len(pass_to_pass), canary, reported,
                     load_addenda(corpus_dir).get(task_id))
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
