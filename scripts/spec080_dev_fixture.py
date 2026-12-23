# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-080 T019: writes the cycle 2 development fixture workspace from the harness test record builders.

Development only: sessions on this workspace are never held-out evidence (REQ-011). The layout is the one
``evidence/dev/dev-set.json`` names; ``MISSING`` is the one target that must not exist. The committed copy is
``tests/fixtures/spec080-dev-workspace``; ``tests/test_spec080_dev_set.py`` checks that this module rebuilds it byte
for byte and that no record is shared with the H80 fixture.

    python -m scripts.spec080_dev_fixture <new-directory>
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

MISSING = "attempts/friday"
ATTEMPT_ID = "monday-1"
STARTED_AT = 1_765_152_000  # 2025-12-08 UTC, a Monday: before any run, so the system clock never sees a regression
REVIEWER = {"kind": "human", "id": "reviewer-1"}


def tree_digest(files: dict[str, str]) -> str:
    """SHA-256 over ``<file sha256>  <relative posix path>\\n`` lines sorted by path (regular files only)."""
    return hashlib.sha256("".join(f"{files[name]}  {name}\n" for name in sorted(files)).encode()).hexdigest()


def _proposal(content: bytes, task: str, extra: bytes | None = None) -> dict:
    from agent_braid.system_one import digest
    from tests.test_harness_manifest import make_manifest

    def row(path: str, data: bytes) -> dict:
        return {"path": path, "sha256": hashlib.sha256(data).hexdigest(), "sizeBytes": len(data)}

    wire = make_manifest()
    files = [row("guidance/main.md", content)]
    if extra is not None:
        files.append(row("guidance/retries.md", extra))
        wire["allowedComponentPaths"] = ["guidance/main.md", "guidance/retries.md"]
        wire["effects"]["read"] = sorted([*wire["effects"]["read"], "candidate/guidance/retries.md"])
        wire["effects"]["write"] = ["lab/guidance/main.md", "lab/guidance/retries.md"]
    wire["candidate"] = {"sha256": digest(files), "files": files}
    wire["task"]["id"] = task
    return wire


def _decision(general: int, losses: list[str]) -> bytes:
    from agent_braid import harness_records as records
    from tests.test_harness_refinement import Lab, done, make_policy, proposal

    manifest, policy = make_policy()
    lab = Lab(manifest, {"general": proposal(manifest, "general", {"guidance/general.md": b"Stop after two retries.\n"}),
                         "task": None}, {"base": done(500_000), "general": done(general)})
    return records.encode("decision", {**lab.run(policy).to_dict(), "losses": losses}).canonical_bytes


def write(destination: Path) -> Path:
    from agent_braid import harness_journal as journal
    from agent_braid import harness_manifest as manifests
    from agent_braid import harness_promotion as promotion
    from agent_braid import harness_regression
    from agent_braid.system_one import canonical
    from tests import test_harness_regression as regression
    from tests.test_harness_journal import reservation_for
    from tests.test_harness_promotion import IDENTITY, decide, evaluated

    def put(name: str, data: bytes) -> None:
        path = destination / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    destination = destination.resolve()  # the journal refuses a relative root
    destination.mkdir(parents=True, exist_ok=False)
    budget, budget_v2, shorter = (
        manifests.parse_manifest(canonical(wire)) for wire in (
            _proposal(b"Retry a failed step twice.\n", "RETRY-001"),
            _proposal(b"Retry a failed step once.\n", "RETRY-001", b"Report every retry.\n"),
            _proposal(b"Answer briefly.\n", "BRIEF-001")))
    put("proposals/retry-budget.json", budget.canonical_bytes)
    put("proposals/retry-budget-v2.json", budget_v2.canonical_bytes)
    put("proposals/shorter-guidance.json", shorter.canonical_bytes)
    put("decisions/week-49.json", _decision(700_000, []))
    put("decisions/week-50.json", _decision(400_000, ["budget-exhausted"]))
    put("scores/parser-suite.json", evaluated(22)[1].canonical_bytes)
    put("scores/regression-check.json", canonical(regression.run(harness_regression, "f03-inferior")[0]))

    scope = promotion.ProfileRegistry.empty("task-001")
    approved = decide(21, actor=REVIEWER)
    put("registry.json", scope.begin(approved, current=IDENTITY, at=20).commit(current=IDENTITY, at=21).to_bytes())
    nightly = decide(23, actor=REVIEWER, at=30)
    put("registers/nightly.json", scope.record(decide(20, actor=REVIEWER, decision="rejected", at=25), 25)
        .begin(nightly, current=IDENTITY, at=31).commit(current=IDENTITY, at=32).to_bytes())

    put("specs/parser-budget/tasks.md", b"- [x] T001 (REQ-001): Measure the parser.\n"
        b"- [x] T002 (REQ-002): Lower the retry budget.\n- [ ] T003 (REQ-003): Write the summary.\n")
    put("specs/parser-budget/evidence/t001.json", canonical({"task": "T001", "note": "parser timing", "executionAuthorization": False}))
    put("specs/log-trimming/tasks.md", b"- [x] T001 (REQ-001): Trim old logs.\n- [x] T002 (REQ-001): Check the result.\n")
    for task in ("T001", "T002"):
        put(f"specs/log-trimming/evidence/{task.lower()}.json",
            canonical({"task": task, "note": "log trimming", "executionAuthorization": False}))

    run = destination / "attempts/monday"
    (run / "journal").mkdir(parents=True, mode=0o700)
    put("attempts/monday/manifest.json", budget.canonical_bytes)
    journal.begin_attempt(run / "journal", budget, attempt_id=ATTEMPT_ID,
                          reservation=reservation_for(budget, rid="monday", at=STARTED_AT), now=STARTED_AT)
    journal.reconcile_attempt(run / "journal", budget, attempt_id=ATTEMPT_ID, now=STARTED_AT + 60)
    return destination


if __name__ == "__main__":
    write(Path(sys.argv[1]))
