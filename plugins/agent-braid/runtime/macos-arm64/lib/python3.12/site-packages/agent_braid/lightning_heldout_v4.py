# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-079 (REQ-008, REQ-009): the held-out ``v4-test`` split for the SPEC-071 runner, gated by the v4 freeze.

``specs/079-kind-choice-tool-fix/prompts/FREEZE-v4.json`` (written by ``scripts/spec079_freeze.py``) binds the
protocol, the split, its builder, Gate 0, the scorer, the OD-1 analysis, the measured tool modules and the analyze
skill by sha256 at develop ``FREEZE_COMMIT``, and pins the closed SPEC-069 and SPEC-078 freeze records. A
``v4-test`` run refuses before anything else unless that freeze holds at that commit; the plugin it measures is
built from that commit (OD-D). The analysis and reference requests are the v2 ones (``lightning_heldout_v2``).
A dated owner amendment (``spec079_freeze.AMENDMENTS``) may move one bound file to exactly one new digest; the
freeze record and its anchor stay as merged.

2026-12-24 amendment: the protocol, split, builder, Gate 0 and scorer files are compared with the checkout
(``check_freeze``). The five product files (``spec079_freeze.PRODUCT``) are compared where the run measures them, in
the plugin built from ``FREEZE_COMMIT`` (``check_built``); the checkout's copies are not compared.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .lightning_heldout_v2 import FreezeError, WINDOW, normalize_words, sha256, window_sha256

SPEC = 'specs/079-kind-choice-tool-fix'
PROMPT_FILES = {'v4-test': f'{SPEC}/prompts/v4-test.json'}
PROTECTED = ('v4-test',)
FREEZE = f'{SPEC}/prompts/FREEZE-v4.json'
FREEZE_COMMIT = '331a384eeed0c52d39186ce64fc8344f4a23a759'  # the develop commit T007 froze (#1643)
# sha256 of FREEZE-v4.json as merged in #1643: the record is anchored, so a bound file cannot be edited together
# with its recorded digest.
FREEZE_SHA256 = '11193a6a97bce33eb0a66f64534983eb6b80e42d08c688fa4b256a3c528f36bd'
SKILL = 'integrations/agent-braid/skills/agent-braid-analyze/SKILL.md'
TEST_MARKER = '.V4T-'  # rollout ids of the v4 test split


def _freeze_script():
    """The freeze definition lives with its writer (checkout only, like the rest of the laboratory)."""
    from scripts import spec079_freeze
    return spec079_freeze


def load_freeze(root: Path) -> dict:
    definition = _freeze_script()
    path = root / FREEZE
    if not path.is_file():
        raise FreezeError('The v4 split is not frozen; v4 runs are refused', 'protocol-not-frozen')
    if sha256(path) != FREEZE_SHA256:
        raise FreezeError('FREEZE-v4.json differs from the record merged at the v4 freeze', 'protocol-not-frozen')
    record = json.loads(path.read_text())
    if (record.get('schema') != definition.SCHEMA or set(record.get('files') or {}) != set(definition.BOUND)
            or set(record.get('closedRecords') or {}) != set(definition.RECORDS)):
        raise FreezeError('Unknown v4 freeze record', 'protocol-not-frozen')
    if record.get('commit') != FREEZE_COMMIT or record.get('pluginCommit') != FREEZE_COMMIT:
        raise FreezeError(f'The v4 freeze is not the one made at develop {FREEZE_COMMIT[:8]}', 'protocol-not-frozen')
    return record


def check_freeze(root: Path, prompt_set: str) -> str:
    """Refuse a v4 run unless every bound file the run reads from the checkout and every closed record matches the
    freeze; return the split's hash. The product files are checked in the built plugin (``check_built``)."""
    if prompt_set not in PROMPT_FILES:
        raise FreezeError('Unknown v4 prompt set', 'config-enum')
    definition = _freeze_script()
    record = load_freeze(root)
    for path, digests in definition.accepted(record).items():  # also refuses an amendment that does not follow
        if path in definition.PRODUCT:
            continue
        if not (root / path).is_file() or sha256(root / path) not in digests:
            code = 'holdout-hash-mismatch' if path == PROMPT_FILES['v4-test'] else 'protocol-hash-mismatch'
            raise FreezeError(f'{path} differs from the v4 freeze', code)
    problems = definition.boundary_problems(root, record['closedRecords'])
    if problems:
        raise FreezeError('; '.join(problems), 'protocol-hash-mismatch')
    return record['files'][PROMPT_FILES['v4-test']]


def check_built(root: Path, plugin: Path) -> None:
    """Refuse a v4 run unless the plugin built from FREEZE_COMMIT carries the product files at the digests the
    anchored record binds: the four tool modules and the bundled skill in every runtime, and the packaged skill."""
    problems = _freeze_script().built_problems(plugin, load_freeze(root))
    if problems:
        code = 'skill-hash-mismatch' if all(problem.startswith(SKILL) for problem in problems) \
            else 'protocol-hash-mismatch'
        raise FreezeError('; '.join(problems), code)


def skill_digests(root: Path) -> frozenset[str]:
    """Every digest the checkout's analyze skill may hold: the frozen one, then each dated amendment's."""
    return _freeze_script().accepted(load_freeze(root))[SKILL]


def measured_skill_sha256(root: Path) -> str:
    """The skill a v4 arm measures: the plugin is built from FREEZE_COMMIT (OD-D), which carries the frozen bytes."""
    return load_freeze(root)['files'][SKILL]


def check_skill(root: Path, skill_bytes: bytes) -> None:
    """``skill_bytes`` is the frozen analyze skill or a dated amendment of it. A v4 run does not apply this to the
    checkout since 2026-12-24: the v4 arm measures the plugin built from FREEZE_COMMIT (``check_built``)."""
    if hashlib.sha256(skill_bytes).hexdigest() not in skill_digests(root):
        raise FreezeError('The packaged skill differs from the frozen v4 skill', 'skill-hash-mismatch')


def fingerprints(root: Path) -> dict:
    """Case-id and 8-word-window hashes of the v4 split, for the optimizer contamination scan."""
    ids, windows = set(), set()
    for case in json.loads((root / PROMPT_FILES['v4-test']).read_text())['cases']:
        ids.add(hashlib.sha256(case['id'].encode()).hexdigest())
        words = normalize_words(case['prompt'])
        windows |= {window_sha256(words[i:i + WINDOW]) for i in range(len(words) - WINDOW + 1)}
    return {'idSha256': sorted(ids), 'windowSha256': sorted(windows)}


def load_fingerprints(root: Path) -> dict | None:
    """The v4 fingerprints whenever the split exists. They do not depend on the freeze, so a later edit of a bound
    tool file (after the v4 result) never blocks unrelated optimizer runs; it only refuses v4 runs."""
    if not (root / PROMPT_FILES['v4-test']).is_file():
        return None
    return fingerprints(root)
