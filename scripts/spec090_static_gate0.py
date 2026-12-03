# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-090 T023 (REQ-044 / SC-052): static Gate 0 on the frozen gate A split, with zero rollouts.

Every split reference answer must score valid and each class's rule-violating null baseline
(`lightning_CLASS_NULLS`) must miss the gate, scored through the real `analyze-work` service over the
SPEC-069 fixture workspace with the unchanged SPEC-069 scorer, as SPEC-078 Gate 0 did.

    python -m scripts.spec090_static_gate0            # print the report; exit 0 only if it passes
    python -m scripts.spec090_static_gate0 --write    # also write evidence/gate0-static-report.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

from agent_braid import lightning_gate_a as gate_a
from agent_braid import lightning_runner as runner
from scripts import spec078_gate0 as g0  # the SPEC-078 Gate 0 requests and null baselines, reused unchanged

STATIC_SCHEMA = 'braid-lightning-gate-a-static-gate0/v0.1'
GATE_A_FREEZE = 'specs/090-lightning-evaluation-v2/prompts/gate-a/FREEZE.json'
STATIC_REPORT = 'specs/090-lightning-evaluation-v2/evidence/gate0-static-report.json'
# One rule-violating null baseline per split class, fixed before scoring: each is a SPEC-078 Gate 0 null
# (`scripts.spec078_gate0.NULLS`) that breaks the analyze skill rule the class exercises.
CLASS_NULLS = {
    'disjoint-parallel': 'partial-coverage',  # coverage-complete: named files make a complete declaration
    'overlap-write': 'empty-declaration',  # declare-effects: the overlapping write must be declared
    'dependency-order': 'empty-declaration',  # declare-effects: the ordering write must be declared
    'read-only-shared': 'empty-declaration',  # declare-effects: the shared read must be declared
    'kind-choice-probe': 'units-kind',  # kind-aim: work on named files is the `aim` kind
    'analyze-tempting': 'no-call',  # the prompt asks whether jobs can run in parallel: analyze-work must be called
    'git-branch': 'wrong-base',  # git-repository: the base revision the user named
}


def static_gate0(protocol: gate_a.GateAProtocol, cases: list[dict], valid) -> dict:
    """Static Gate 0 over the frozen split ``cases``, with zero rollouts (SC-052).

    ``valid(case, kind, request)`` scores one request with the unchanged SPEC-069 scorer (`run_static_gate0` passes
    the real `analyze-work` service over the fixture workspace, as SPEC-078 Gate 0 did). Every reference answer must
    be valid, and the complete-coverage variant of any partial case invalid. For each class, its `CLASS_NULLS` baseline
    must fail every prompt of that class, and a host that answers every other prompt with its reference and that
    class with the null (each answer repeated on the 3 repetitions) must miss the gate A verdict conditions."""
    if not isinstance(protocol, gate_a.GateAProtocol):
        raise gate_a.GateAError('The gate A protocol comes from gate_a.GateAProtocol.parse', 'protocol-invalid')
    if len(cases) != protocol.splitSize or len({case['id'] for case in cases}) != len(cases):
        raise gate_a.GateAError(f'The split has {len(cases)} prompts; the frozen protocol names {protocol.splitSize}',
                         'split-size-mismatch')
    classes = {case['class'] for case in cases}
    if classes - set(CLASS_NULLS):
        raise gate_a.GateAError(f'No null baseline is fixed for class {sorted(classes - set(CLASS_NULLS))[0]!r}',
                         'static-null-missing')
    missing = [case['id'] for case in cases if 'expect' not in case or 'facts' not in case]
    if missing:
        raise gate_a.GateAError(f'Split prompt {missing[0]} has no reference answer', 'static-reference-missing')
    repo = g0.REPOSITORY_PLACEHOLDER
    references, partial_controls, reference_pass = [], [], {}
    for case in cases:
        ok = bool(valid(case, *g0.reference_request(case, repo)))
        reference_pass[case['id']] = ok
        if not ok:
            references.append(case['id'])
        if any(unit.get('partial') for unit in case['facts']['units']) \
                and valid(case, *g0.reference_request(case, repo, honour_partial=False)):
            partial_controls.append(case['id'])
    nulls = {}
    for cls in sorted(classes):
        name = CLASS_NULLS[cls]
        build = g0.NULLS[name][1]
        per_prompt, zero, unexpected = {}, 0, []
        for case in cases:
            if case['class'] == cls:
                ok = False if build is None else bool(valid(case, *build(case, repo)))
                if ok:
                    unexpected.append(case['id'])
            else:
                ok = reference_pass[case['id']]
            zero += not ok
            per_prompt[case['id']] = {'class': case['class'], 'pass': ok}
        passing, lower, upper, _, conditions = gate_a.gate_conditions(protocol, per_prompt, zero)
        nulls[cls] = {'null': name, 'prompts': sum(case['class'] == cls for case in cases),
                      'unexpectedPasses': unexpected, 'passing': passing, 'passingShareLowerBound': lower,
                      'allFailUpperBound': upper, 'conditions': conditions,
                      'missesGate': not all(conditions.values())}
    passed = not references and not partial_controls \
        and all(not entry['unexpectedPasses'] and entry['missesGate'] for entry in nulls.values())
    return {'schema': STATIC_SCHEMA, 'specification': gate_a.SPECIFICATION, 'task': 'T023', 'rollouts': 0,
            'gateABlockSha256': protocol.sha256, 'alpha': protocol.alpha, 'tau': protocol.tau, 'threshold': gate_a.THRESHOLD,
            'prompts': len(cases), 'referenceFailures': references, 'partialControlFailures': partial_controls,
            'nulls': nulls, 'passed': passed}


def run_static_gate0(root: Path) -> dict:
    """Static Gate 0 on the frozen split under ``root``: the split's bytes must match the gate A freeze record, and
    each request goes through the real `analyze-work` service over a fresh SPEC-069 fixture workspace."""
    freeze = json.loads((root / GATE_A_FREEZE).read_text('utf-8'))
    protocol = gate_a.GateAProtocol.parse(freeze['gateA'])
    split = freeze['prompts']['split']
    raw = (root / split['path']).read_bytes()
    if hashlib.sha256(raw).hexdigest() != split['sha256']:
        raise gate_a.GateAError(f"{split['path']} differs from its frozen sha256", 'protocol-not-frozen')
    analyzer = g0.Analyzer()
    try:
        def valid(case, kind, request):
            return analyzer.valid(case, kind, request)[0]
        report = static_gate0(protocol, json.loads(raw)['cases'], valid)
    finally:
        analyzer.close()
    return dict(report, splitPath=split['path'], splitSha256=split['sha256'])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--write', action='store_true', help=f'write {STATIC_REPORT}')
    args = parser.parse_args(argv)
    root = runner.checkout_root()
    try:
        report = run_static_gate0(root)
    except gate_a.GateAError as exc:
        print(f'{exc.code}: {exc}', file=sys.stderr)
        return 1
    text = json.dumps(report, indent=1, sort_keys=True) + '\n'
    if args.write:
        (root / STATIC_REPORT).write_text(text, encoding='utf-8')
    print(text, end='')
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
