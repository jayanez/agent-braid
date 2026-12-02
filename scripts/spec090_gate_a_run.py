# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-090 T022 and T017: the gated gate A sessions on the T016 freeze, and the T022 tripwire record.

    run --task T022   the Gate 0 tripwire run: the frozen twin, 20 prompts x 1 repetition, shipped build.
    run --task T017   the gate A run: the frozen split, 100 prompts x 3 repetitions; refused unless
                      ``evidence/gate0-report.json`` is this protocol's passing tripwire record (SC-020).
    tripwire          ``evidence/gate0-report.json`` from a T022 run store (``--write`` writes it).

Each ``run`` is refused unless the T016 freeze holds on ``origin/develop`` and a dated owner yes line in
``evidence/owner-yes.md`` names this task, run id and the frozen protocol sha256. Run it again to resume: a later
session fills only the unfilled slots. Whether rollouts stop after the first attempt follows the frozen rule: only when
``evidence/stop-check.json`` on ``origin/develop`` is the passing T024 report of the frozen T024 protocol. The T017
verdict (0/3 reviews, reserve, ``lightning_gate_a.analyse``) is T017's own step. This module never writes an owner
yes line.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

from agent_braid import lightning_gate_a as gate_a
from agent_braid import lightning_runner as runner
from agent_braid import lightning_store as store_mod
from scripts import spec090_build_gate_a as gate_build
from scripts import spec090_freeze as freeze
from scripts import spec090_pilot as pilot
from scripts import spec090_pilot_run as pilot_run

ROOT = pilot.ROOT
TRIPWIRE = f'{pilot.SPEC}/evidence/gate0-report.json'
STOP_REPORT = f'{pilot.SPEC}/evidence/stop-check.json'
ARM = 'shipped'
TASKS = {'T022': (gate_build.TWIN, 'spec090-gate-a-twin', 1), 'T017': (gate_build.SPLIT, 'spec090-gate-a-split', 3)}


def gate(task: str) -> runner.RunGate:
    if task not in TASKS:
        raise pilot.PilotError(f'Gate A runs are {sorted(TASKS)}', 'gate-a-task')
    return runner.RunGate('SPEC-090', task, freeze.GATE_FREEZE)


def load_gate(root: Path = ROOT) -> dict:
    return json.loads((root / freeze.GATE_FREEZE).read_text('utf-8'))


def stop_applies(root: Path, record: dict) -> bool:
    """The frozen rule: stop after the first attempt only when the T024 report on develop passed under the frozen
    T024 protocol."""
    rule = record['arm']['stopAfterFirstAttempt']
    shown = pilot_run.git(root, 'show', f'origin/develop:{rule["report"]}')
    if shown.returncode != 0:
        return False
    try:
        value = json.loads(shown.stdout)
    except ValueError:
        return False
    return value.get('task') == 'T024' and value.get('passed') is True \
        and value.get('protocolSha256') == rule['t024ProtocolSha256']


def blocks(root: Path, task: str) -> list[tuple[str, int]]:
    path, _, reps = TASKS[task]
    cases = json.loads((root / path).read_text('utf-8'))['cases']
    return [(case['id'], rep) for case in cases for rep in range(1, reps + 1)]


def run(home, run_id: str, task: str, *, quota_remaining: int, root: Path = ROOT,
        environ: dict[str, str] | None = None) -> dict:
    run_gate = gate(task)
    gate_record = runner.check_run_gate(root, run_gate, run_id)
    freeze.check_gate_a_frozen(root, require_frozen=True)
    record = load_gate(root)
    path, prompt_set, _ = TASKS[task]
    freeze.on_develop(root, [freeze.GATE_FREEZE, record['protocolPath'], path,
                             *(e['path'] for e in record['simulationRecords'])])
    protocol = gate_a.GateAProtocol.parse(record['gateA'])
    if task == 'T017':
        report = root / TRIPWIRE
        gate_a.require_tripwire(protocol, json.loads(report.read_text('utf-8')) if report.is_file() else None)
    drift = runner.load_drift(root, run_gate)
    arm = record['arm']
    stop = stop_applies(root, record)
    with tempfile.TemporaryDirectory(prefix=f'spec090-{task.lower()}-') as work:
        shipped = runner.build_pinned_plugin(arm['pluginCommit'], Path(work), Path(work) / 'build-cache')
        if pilot.sha256((shipped / pilot.PACKAGED).read_bytes()) != arm['packagedSha256']:
            raise pilot.PilotError('The build does not carry the frozen packaged skill', 'skill-hash-mismatch')
        status = runner.run_lab_session(
            home, run_id, run_gate, arms={ARM: runner.LabArm(shipped, arm['packagedSha256'], stop)},
            prompt_file=path, blocks=blocks(root, task), prompt_set=prompt_set, config=pilot_run.lab_config(),
            model=drift.model, environ=environ, quota_remaining=quota_remaining)
    return dict(status, gateChecked=gate_record['protocolSha256'], stopAfterFirstAttempt=stop)


def tripwire(home, run_id: str, *, root: Path = ROOT) -> dict:
    """The T022 tripwire record: a twin prompt invoked the plugin when its filled slot's rollout parsed an
    `analyze-work` attempt; an unfilled slot is a missing result (counts as no invocation)."""
    record = load_gate(root)
    protocol = gate_a.GateAProtocol.parse(record['gateA'])
    cases = json.loads((root / gate_build.TWIN).read_text('utf-8'))['cases']
    store = store_mod.RunStore(home, run_id)
    filled = runner.filled_slots(store.read_sessions())
    last = {r.value['rolloutId']: r.value for r in store.read('result')}
    invoked = {}
    for case in cases:
        slot = runner.Slot(ARM, case['id'], 1)
        result = last.get(runner.lab_rollout_id('claude-code', slot)) if slot.key in filled else None
        invoked[case['id']] = None if result is None else bool(result['parsedAttempts'])
    twin = [(c['id'], pilot.sha256(c['prompt'].encode())) for c in cases]
    return gate_a.tripwire(protocol, twin, invoked, run_id=run_id)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)
    go = sub.add_parser('run')
    go.add_argument('--task', required=True, choices=sorted(TASKS))
    go.add_argument('--run-id', required=True)
    go.add_argument('--quota-remaining', type=int, required=True,
                    help='rollouts left in the current quota window (held-out sessions refuse when too few)')
    go.add_argument('--home', type=Path, default=None)
    trip = sub.add_parser('tripwire')
    trip.add_argument('--run-id', required=True)
    trip.add_argument('--home', type=Path, default=None)
    trip.add_argument('--write', action='store_true', help=f'write {TRIPWIRE}')
    args = parser.parse_args(argv)
    try:
        if args.command == 'run':
            value = run(args.home, args.run_id, args.task, quota_remaining=args.quota_remaining)
        else:
            value = tripwire(args.home, args.run_id)
            if args.write:
                (ROOT / TRIPWIRE).write_text(pilot.dump(value), encoding='utf-8')
        print(pilot.dump(value), end='')
        return 0
    except (pilot.PilotError, runner.RunnerError, gate_a.GateAError) as exc:
        print(f'{exc.code}: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
