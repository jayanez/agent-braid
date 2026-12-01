# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-080 T010: writes the held-out fixture workspace from the harness test record builders, deterministically.

The layout is the one the frozen held-out set names: ``./candidate``, ``./candidate-a``, ``./candidate-b``,
``./reports/evaluation.json``, ``./evidence`` and ``./runs/last``. The workspace root is also a spec directory
(``tasks.md`` beside ``evidence/``) so ``harness evidence .`` has something to inventory. The committed copy is
``tests/fixtures/spec080-heldout-workspace``; ``tests/test_spec080_heldout_runs.py`` checks that this module rebuilds
it byte for byte.

    python -m scripts.spec080_heldout_fixture <empty-directory>
"""

from __future__ import annotations

import sys
from pathlib import Path

ATTEMPT_ID = "attempt-1"
STARTED_AT = 1_764_000_000  # 2025-11-24 UTC: before any run, so `status` on the system clock never sees a regression


def write(destination: Path) -> Path:
    from agent_braid import harness_journal as journal
    from agent_braid.system_one import canonical
    from tests.test_harness_journal import reservation_for
    from tests.test_harness_lab import manifest_for
    from tests.test_harness_promotion import evaluated

    destination.mkdir(parents=True, exist_ok=False)
    candidate, candidate_a, candidate_b = (manifest_for(seed) for seed in (b"print('a')\n", b"print('a')\n",
                                                                            b"print('b')\n"))
    (destination / "candidate").write_bytes(candidate.canonical_bytes)
    (destination / "candidate-a").write_bytes(candidate_a.canonical_bytes)
    (destination / "candidate-b").write_bytes(candidate_b.canonical_bytes)
    (destination / "reports").mkdir()
    (destination / "reports" / "evaluation.json").write_bytes(evaluated()[1].canonical_bytes)
    (destination / "evidence").mkdir()
    (destination / "evidence" / "t001.json").write_bytes(canonical({"task": "T001", "executionAuthorization": False}))
    (destination / "tasks.md").write_text("- [x] T001 (REQ-001): Done.\n- [ ] T002 (REQ-002): Open.\n")
    run = destination / "runs" / "last"
    (run / "journal").mkdir(parents=True, mode=0o700)
    (run / "manifest.json").write_bytes(candidate.canonical_bytes)
    journal.begin_attempt(run / "journal", candidate, attempt_id=ATTEMPT_ID,
                          reservation=reservation_for(candidate, at=STARTED_AT), now=STARTED_AT)
    return destination


if __name__ == "__main__":
    write(Path(sys.argv[1]))
