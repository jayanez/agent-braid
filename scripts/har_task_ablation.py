#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-082 OD-13: descriptive ungraded-hunk measurement of the public corpus tasks.

For each task the reference solution is split into hunks (git's default diff hunks, one per ``@@``; a binary
file patch counts as one hunk). Each hunk is removed alone from the solution, the reduced solution is applied to
a seeded initial tree (OD-12b: task-only history, one seed commit after ``tests.patch``, leak check) and every
oracle test (fail-to-pass and pass-to-pass) runs once. A hunk is

* ``graded`` when at least one oracle test fails without it;
* ``ungraded`` when every oracle test still passes;
* ``graded-by-import`` when a test module fails to load without it (kept apart: the whole module is lost);
* ``inapplicable`` when the reduced patch does not apply;
* ``run-error`` when the run timed out or produced no result.

The per-task ungraded fraction is ungraded hunks over all hunks (over the sampled hunks when a task has more
than 200). It is descriptive: it never changes a QA status or rejects a task, and hunk-level ablation is a lower
bound on gaps, because a hunk can mix graded and ungraded code. No model, container or network.

    python3 scripts/har_task_ablation.py run [--task pr-N ...] [--jobs 2] [--output PATH]
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile
import time
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from agent_braid import harness_task_corpus as corpus  # noqa: E402
import har_task_qa as qa  # noqa: E402

MAX_HUNKS = 200
STATUSES = ("graded", "ungraded", "graded-by-import", "inapplicable", "run-error")
HUNK_HEADER = re.compile(rb"\A@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def split_patch(patch: bytes) -> list[dict]:
    """File sections of a git patch: ``{"path", "header", "hunks": [bytes, ...], "ranges": [...]}``.

    A section's header runs up to its first ``@@`` line. A section without ``@@`` (a binary patch) has one hunk,
    its whole body after the header. A section with neither (a mode change) has no hunk.
    """
    sections: list[list[bytes]] = []
    for line in patch.splitlines(keepends=True):
        if line.startswith(b"diff --git "):
            sections.append([line])
        elif sections:
            sections[-1].append(line)
    out = []
    for lines in sections:
        header: list[bytes] = []
        hunks: list[list[bytes]] = []
        for line in lines:
            if line.startswith(b"@@ "):
                hunks.append([line])
            elif hunks:
                hunks[-1].append(line)
            else:
                header.append(line)
        match = re.match(rb"diff --git a/(.*) b/(.*)\n", header[0])
        path = (match.group(2) if match else b"?").decode("utf-8", "replace")
        if not hunks:
            body_at = next((i for i, line in enumerate(header) if line.startswith(b"GIT binary patch")), None)
            if body_at is not None:
                hunks, header = [header[body_at:]], header[:body_at]
        ranges = []
        for hunk in hunks:
            found = HUNK_HEADER.match(hunk[0])
            ranges.append({"old": f"{found.group(1).decode()},{(found.group(2) or b'1').decode()}",
                           "new": f"{found.group(3).decode()},{(found.group(4) or b'1').decode()}"} if found
                          else {"old": "binary", "new": "binary"})
        out.append({"path": path, "header": b"".join(header), "hunks": [b"".join(h) for h in hunks],
                    "ranges": ranges})
    return out


def hunk_index(sections: list[dict]) -> list[tuple[int, int]]:
    return [(s, h) for s, section in enumerate(sections) for h in range(len(section["hunks"]))]


def reduced_patch(sections: list[dict], drop: tuple[int, int]) -> bytes:
    """The patch without one hunk; a section left without hunks is dropped whole (its file is untouched)."""
    chunks = []
    for s, section in enumerate(sections):
        kept = [hunk for h, hunk in enumerate(section["hunks"]) if (s, h) != drop]
        if section["hunks"] and not kept:
            continue
        chunks.append(section["header"] + b"".join(kept))
    return b"".join(chunks)


def sample(indexes: list[tuple[int, int]], cap: int = MAX_HUNKS) -> list[tuple[int, int]]:
    """Deterministic index-stride sample of at most ``cap`` hunks."""
    if len(indexes) <= cap:
        return indexes
    stride = -(-len(indexes) // cap)
    return indexes[::stride]


def classify(results: dict, required: list[str]) -> tuple[str, list[str]]:
    """(status, failing ids) of one reduced run."""
    failing = [i for i in required if results.get(i) != "pass"]
    if failing and (any(cls == "collection-setup" for cls in results.values())
                    or any(i not in results for i in required)):
        return "graded-by-import", failing
    return ("graded" if failing else "ungraded"), failing


def ablate(bundle: qa.Bundle, python: str, timeout: int = qa.TIMEOUT_SECONDS, cap: int = MAX_HUNKS) -> dict:
    """The per-task record of the ablation run."""
    started = time.time()
    sections = split_patch(bundle.solution_patch)
    everything = hunk_index(sections)
    chosen = sample(everything, cap)
    required = bundle.fail_to_pass + bundle.pass_to_pass
    fix = bundle.record["provenance"]["fixCommit"]
    rows = []
    with qa.task_history(bundle.repo, bundle.initial_commit) as history, tempfile.TemporaryDirectory() as name:
        base = Path(name)
        pristine = base / "pristine"
        qa.prepare_initial(bundle, pristine, history)
        for number, drop in enumerate(chosen):
            section = sections[drop[0]]
            row: dict[str, Any] = {"file": section["path"], **section["ranges"][drop[1]]}
            workspace = base / f"h{number}"
            qa.copy_tree(pristine, workspace)
            try:
                qa.git_leak_check(workspace, history, bundle.initial_commit, fix)
                try:
                    reduced = reduced_patch(sections, drop)
                    if reduced:  # an empty reduction is the initial tree itself (the no-op)
                        qa.apply_patch(reduced, workspace)
                except qa.QaError:
                    row.update(status="inapplicable", failing=[])
                else:
                    data = qa.run_tests(workspace, bundle.modules, python, timeout)
                    if isinstance(data, tuple):
                        row.update(status="run-error", failing=[], reason=data[0])
                    else:
                        status, failing = classify(data["results"], required)
                        row.update(status=status, failing=failing[:5], failingCount=len(failing))
            finally:
                shutil.rmtree(workspace, ignore_errors=True)
            rows.append(row)
    counts = {status: sum(1 for r in rows if r["status"] == status) for status in STATUSES}
    evaluated = len(rows)
    return {"taskId": bundle.task_id, "hunks": len(everything), "evaluated": evaluated,
            "sampled": evaluated < len(everything), "counts": counts,
            "ungradedFraction": round(counts["ungraded"] / evaluated, 4) if evaluated else None,
            "ungradedHunks": [{k: r[k] for k in ("file", "old", "new")} for r in rows if r["status"] == "ungraded"],
            "runErrors": [{k: r[k] for k in ("file", "old", "new", "reason")} for r in rows if r["status"] == "run-error"],
            "seconds": round(time.time() - started, 1), "oracleTests": len(required)}


def _one(args: tuple) -> dict:
    task_id, python, timeout, scratch = args
    out = Path(scratch) / f"{task_id}.json"
    if out.is_file():
        return json.loads(out.read_text())
    bundle = qa.load_bundle(qa.CORPUS / "tasks" / f"{task_id}.json")
    record = ablate(bundle, python, timeout)
    out.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
    return record


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="ablate the named tasks (default: every qa-incomplete task)")
    run.add_argument("--task", action="append", default=[])
    run.add_argument("--python", default=sys.executable)
    run.add_argument("--jobs", type=int, default=2)
    run.add_argument("--timeout", type=int, default=qa.TIMEOUT_SECONDS)
    run.add_argument("--scratch", type=Path, required=True, help="directory for per-task results (resumable)")
    run.add_argument("--output", type=Path, help="write the aggregated evidence here")
    args = parser.parse_args(argv)
    manifest = json.loads((qa.CORPUS / "manifest.json").read_bytes())
    tasks = args.task or sorted(e["taskId"] for e in manifest["tasks"] if e["qaStatus"] == "qa-incomplete")
    args.scratch.mkdir(parents=True, exist_ok=True)
    started = time.time()
    with concurrent.futures.ProcessPoolExecutor(max_workers=min(2, max(1, args.jobs))) as pool:
        records = list(pool.map(_one, [(t, args.python, args.timeout, str(args.scratch)) for t in tasks]))
    for record in records:
        print(record["taskId"], record["hunks"], record["counts"], record["ungradedFraction"], flush=True)
    if args.output:
        fractions = sorted(r["ungradedFraction"] for r in records if r["ungradedFraction"] is not None)
        middle = len(fractions) // 2
        median = fractions[middle] if len(fractions) % 2 else (fractions[middle - 1] + fractions[middle]) / 2
        data = {"spec": "082-harness-task-qa-infra-controls", "task": "SPEC-082/T009 (OD-13)", "date": "2026-12-13",
                "executionAuthorization": False,
                "method": "Hunk-level ablation of reference-solution.patch: each hunk removed alone from an OD-12b seeded initial tree, every oracle test run once; descriptive, never changes qaStatus; a lower bound on gaps because a hunk can mix graded and ungraded code",
                "scriptSha256": corpus.file_sha256(Path(__file__).read_bytes()),
                "verifierSha256": corpus.file_sha256((ROOT / "scripts/har_task_qa.py").read_bytes()),
                "executedChecks": [{"command": "python3 scripts/har_task_ablation.py run --jobs 2 --scratch <scratch> --output evidence/t009-ablation.json", "exitCode": 0,
                                    "scope": "Linux, Python 3.13, at most 2 jobs; no model, container or network"}],
                "caps": {"maxHunksPerTask": MAX_HUNKS, "sampling": "deterministic index stride above the cap"},
                "counts": {"tasks": len(records), "hunks": sum(r["hunks"] for r in records),
                           "byStatus": {s: sum(r["counts"][s] for r in records) for s in STATUSES},
                           "ungradedFractionMedian": median, "ungradedFractionMax": max(fractions),
                           "tasksSampled": [r["taskId"] for r in records if r["sampled"]]},
                "tasks": sorted(records, key=lambda r: (r["ungradedFraction"] or 0, r["taskId"])),
                "runtimeSeconds": {"taskSecondsTotal": round(sum(r["seconds"] for r in records), 1),
                                   "note": "sum of per-task seconds; at most 2 tasks ran at once, so wall time is about half"},
                "limits": "Descriptive only: no task is rejected and no status changes. Hunk-level ablation is a lower bound on gaps. A graded hunk may be graded by one test only. Hunk headers list file and line ranges, no code."}
        args.output.write_text(json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
