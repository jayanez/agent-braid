# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-091 T024 (REQ-047 / SC-058): the OD-26 checkpoint packet after the noise pilot (T008) and the development
factorial (T009).

The packet is what the owner reads before the OD-26 checkpoint decision. It copies, and computes nothing from:

- (a) item-level recall of the use-case-first overlay arm and of the shipped build in the T008 report, with the exact
  two-sided interval that report gives (`lightning_gate_b.noise_pilot`);
- (b) each T009 cell's invocation rate with the exact interval of the T009 report (`lightning_gate_b.dev_factorial`),
  name-present and name-absent, and no further statistic;
- (c) the real-use count: sessions the owner labelled `tool-necessary` in which the user did not name the product, and
  how many of them called `analyze-work`. It is read only from SPEC-074 host-transcript traces whose content capture
  the owner consented to under ADR 0041 (`traces.contentConsent` `redacted` with `host-transcript` in
  `traces.sources` of the Agent Braid Lightning profile, as `lightning_adapter.gate` reads it), and only from an
  owner-labelled count record. Without that consent, or without such a record, the packet says the count is
  unavailable and gives none.

Real-use traces never become a reward, a label source or an item of any gate B set (REQ-047 (d)): this module reads
only the count record. It writes nothing unless asked (``--write``), spends no quota, runs no rollout, and the packet
carries no decision, recommendation, rule outcome or new statistic.

    python -m scripts.spec091_checkpoint [--noise PATH] [--factorial PATH] [--home DIR] [--real-use PATH] [--write]
"""
from __future__ import annotations

import argparse
import itertools
import json
import sys
from collections.abc import Mapping
from pathlib import Path

from agent_braid import lightning_adapter as adapter
from agent_braid import lightning_gate_b as gate_b

ROOT = Path(__file__).resolve().parents[1]
SPEC = 'specs/091-invocation-gate'
NOISE_REPORT = f'{SPEC}/evidence/noise-pilot.json'
FACTORIAL_REPORT = f'{SPEC}/evidence/dev-factorial.json'
PACKET = f'{SPEC}/evidence/checkpoint-packet.json'
SCHEMA = 'braid-lightning-gate-b-checkpoint-packet/v0.1'
REAL_USE_SCHEMA = 'braid-lightning-gate-b-real-use-count/v0.1'
TASK = 'T024'
TRACE_SOURCE = 'host-transcript'  # SPEC-074: real sessions are host transcripts
RECALL_ARMS = ('overlay', 'shipped')  # REQ-047 (a)
FACTORIAL_CELLS = frozenset(gate_b._cell_of(dict(zip(gate_b.FACTORIAL_LEVELS, levels)))
                            for levels in itertools.product(*gate_b.FACTORIAL_LEVELS.values()))  # REQ-047 (b)


class CheckpointError(ValueError):
    """A refusal with a stable ``code``."""

    def __init__(self, message: str, code: str):
        super().__init__(f'{code}: {message}')
        self.code = code


def _interval(value) -> list[float] | None:
    if value is None:
        return None
    if not isinstance(value, list) or len(value) != 2 or not all(type(v) in (int, float) for v in value):
        raise CheckpointError('An interval is a pair of numbers', 'report-invalid')
    return list(value)


def _report(value, schema: str, task: str, name: str) -> Mapping:
    if not isinstance(value, Mapping) or value.get('schema') != schema or value.get('task') != task \
            or value.get('specification') != gate_b.SPECIFICATION:
        raise CheckpointError(f'The {name} is not a {gate_b.SPECIFICATION} {task} report ({schema})', 'report-invalid')
    return value


def _source(report: Mapping) -> dict:
    return {key: report.get(key) for key in ('runId', 'protocolSha256', 'status')}


def noise_recall(report) -> dict:
    """REQ-047 (a): the overlay and shipped arms' item-level recall as the T008 report gives it."""
    report = _report(report, gate_b.PILOT_SCHEMA, gate_b.PILOT_TASK, 'noise pilot report')
    arms = report.get('arms')
    out = {}
    for name in RECALL_ARMS:
        arm = arms.get(name) if isinstance(arms, Mapping) else None
        recall = arm.get('recall') if isinstance(arm, Mapping) else None
        if not isinstance(recall, Mapping) or not {'items', 'calls', 'share', 'interval'} <= set(recall):
            raise CheckpointError(f'The noise pilot report has no recall for the {name} arm', 'report-invalid')
        out[name] = {'items': recall['items'], 'calls': recall['calls'], 'share': recall['share'],
                     'interval': _interval(recall['interval'])}
    # the interval is lightning_gate_b._two_sided (exact two-sided Clopper-Pearson); itemScoring is the OD-17 (d)
    # per-item outcome the report used, not a rule over the packet
    return {**_source(report), 'alpha': report.get('alpha'), 'interval': 'exact two-sided Clopper-Pearson',
            'itemScoring': report.get('outcomeRule'), 'arms': out}


def factorial_rates(report) -> dict:
    """REQ-047 (b): each development factorial cell's invocation rate with its exact interval, nothing else."""
    report = _report(report, gate_b.FACTORIAL_SCHEMA_REPORT, gate_b.DEV_FACTORIAL_TASK, 'development factorial report')
    cells = report.get('cells')
    if not isinstance(cells, Mapping) or set(cells) != FACTORIAL_CELLS:
        raise CheckpointError('The development factorial report has its 8 cells, name-present and name-absent',
                              'report-invalid')
    out = {}
    for cell, value in sorted(cells.items()):
        name = cell.split('/', 1)[0]
        if name not in ('name-present', 'name-absent') or not isinstance(value, Mapping) \
                or not {'items', 'calls', 'rate', 'interval'} <= set(value):
            raise CheckpointError(f'Cell {cell!r} is not a development factorial cell rate', 'report-invalid')
        out[cell] = {'name': name.removeprefix('name-'), 'items': value['items'], 'calls': value['calls'],
                     'rate': value['rate'], 'interval': _interval(value['interval'])}
    return {**_source(report), 'alpha': report.get('alpha'), 'interval': 'exact two-sided Clopper-Pearson',
            'cells': out}


def real_use(home: Path | None, record=None) -> dict:
    """REQ-047 (c): the owner-labelled real-use count, only behind ADR 0041 consent for host transcripts."""
    consent = adapter.gate(home, TRACE_SOURCE)
    base = {'traceSource': TRACE_SOURCE, 'contentConsent': consent['contentConsent']}
    if not consent['content']:
        return {**base, 'available': False, 'count': None,
                'statement': 'The real-use count is unavailable: no consent to capture host-transcript content is '
                             f'recorded under ADR 0041 ({consent["refusal"]}).'}
    if record is None:
        return {**base, 'available': False, 'count': None,
                'statement': 'The real-use count is unavailable: consent is recorded, but no owner-labelled count of '
                             'consented SPEC-074 traces exists.'}
    if not isinstance(record, Mapping) or set(record) != {'schema', 'traceRuns', 'sessions', 'analyzeWorkCalled'} \
            or record['schema'] != REAL_USE_SCHEMA or not isinstance(record['traceRuns'], list) \
            or not record['traceRuns'] or not all(isinstance(r, str) and r for r in record['traceRuns']) \
            or type(record['sessions']) is not int or type(record['analyzeWorkCalled']) is not int \
            or not 0 <= record['analyzeWorkCalled'] <= record['sessions']:
        raise CheckpointError(f'The real-use count is a {REAL_USE_SCHEMA} record: the consented trace runs, the '
                              'tool-necessary sessions without the product name and how many called analyze-work',
                              'real-use-invalid')
    return {**base, 'available': True, 'traceRuns': list(record['traceRuns']),
            'count': {'sessions': record['sessions'], 'analyzeWorkCalled': record['analyzeWorkCalled']},
            'statement': 'Sessions the owner labelled tool-necessary in which the user did not name the product, '
                         'from consented SPEC-074 host-transcript traces. The count rests on the owner\'s record; '
                         'this packet does not re-read the traces.'}


def packet(noise, factorial, *, home: Path | None = None, real_use_record=None) -> dict:
    """The checkpoint packet (SC-058): descriptive, with no decision or recommendation computed from it."""
    return {'schema': SCHEMA, 'specification': gate_b.SPECIFICATION, 'task': TASK,
            'noisePilotRecall': noise_recall(noise), 'developmentFactorialRates': factorial_rates(factorial),
            'realUse': real_use(home, real_use_record),
            'use': 'Descriptive input to the owner OD-26 checkpoint decision; real-use traces are never a reward, a '
                   'label source or an item of any gate B set (REQ-047 (d)).',
            'descriptive': True, 'executionAuthorization': False}


def _load(path: Path):
    try:
        text = path.read_text('utf-8')
    except OSError as exc:
        raise CheckpointError(f'{path} is missing', 'report-missing') from exc
    try:
        return json.loads(text)
    except ValueError as exc:
        raise CheckpointError(f'{path} is not JSON', 'report-unreadable') from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--noise', type=Path, default=ROOT / NOISE_REPORT)
    parser.add_argument('--factorial', type=Path, default=ROOT / FACTORIAL_REPORT)
    parser.add_argument('--home', type=Path, default=None, help='the Agent Braid home whose Lightning profile holds '
                                                                 'the trace consent')
    parser.add_argument('--real-use', type=Path, default=None, help=f'an owner-labelled {REAL_USE_SCHEMA} record')
    parser.add_argument('--write', action='store_true', help=f'write {PACKET}')
    args = parser.parse_args(argv)
    try:
        value = packet(_load(args.noise), _load(args.factorial), home=args.home,
                       real_use_record=None if args.real_use is None else _load(args.real_use))
    except CheckpointError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    text = json.dumps(value, indent=2, sort_keys=True) + '\n'
    if args.write:
        (ROOT / PACKET).write_text(text, encoding='utf-8')
    print(text, end='')
    return 0


if __name__ == '__main__':
    sys.exit(main())
