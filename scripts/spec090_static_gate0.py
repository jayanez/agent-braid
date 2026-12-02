# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-090 T023 (REQ-044 / SC-052): static Gate 0 on the frozen gate A split, with zero rollouts.

Every split reference answer must score valid and each class's rule-violating null baseline
(`lightning_gate_a.CLASS_NULLS`) must miss the gate, scored through the real `analyze-work` service over the
SPEC-069 fixture workspace with the unchanged SPEC-069 scorer, as SPEC-078 Gate 0 did.

    python -m scripts.spec090_static_gate0            # print the report; exit 0 only if it passes
    python -m scripts.spec090_static_gate0 --write    # also write evidence/gate0-static-report.json
"""
from __future__ import annotations

import argparse
import json
import sys

from agent_braid import lightning_gate_a as gate_a
from agent_braid import lightning_runner as runner


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--write', action='store_true', help=f'write {gate_a.STATIC_REPORT}')
    args = parser.parse_args(argv)
    root = runner.checkout_root()
    try:
        report = gate_a.run_static_gate0(root)
    except gate_a.GateAError as exc:
        print(f'{exc.code}: {exc}', file=sys.stderr)
        return 1
    text = json.dumps(report, indent=1, sort_keys=True) + '\n'
    if args.write:
        (root / gate_a.STATIC_REPORT).write_text(text, encoding='utf-8')
    print(text, end='')
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
