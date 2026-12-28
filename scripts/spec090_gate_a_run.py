# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-090 T022 and T017: the gated gate A sessions on the T016 freeze, and the T022 tripwire record.

    run --task T022   the Gate 0 tripwire run: the frozen twin, 20 prompts x 1 repetition, shipped build.
    run --task T017   the gate A run: the frozen split, 100 prompts x 3 repetitions; refused unless
                      ``evidence/gate0-report.json`` is this protocol's passing tripwire record (SC-020).
    tripwire          ``evidence/gate0-report.json`` from a T022 run store (``--write`` writes it).

Each ``run`` is refused unless the T016 freeze holds on ``origin/develop`` and a dated owner yes line in
``evidence/owner-yes.md`` names this task, run id and the frozen protocol sha256. Run it again to resume: a later
session fills only the unfilled slots. Whether rollouts stop after the first attempt follows the frozen rule: only when
the T024 report the frozen rule names (since the 2026-12-02 re-freeze, ``evidence/stop-check-2.json``) passed on
``origin/develop`` under the T024 protocol it names. The T017 verdict (0/3 reviews, reserve, ``lightning_gate_a.analyse``) is T017's own step. This module never writes an owner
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
from scripts.beta_host_launch import require

ROOT = pilot.ROOT
TRIPWIRE = f'{pilot.SPEC}/evidence/gate0-report.json'
STOP_REPORT = freeze.STOP_REPORT
ARM = 'shipped'
TASKS = {'T022': (gate_build.TWIN, 'spec090-gate-a-twin', 1), 'T017': (gate_build.SPLIT, 'spec090-gate-a-split', 3)}


def gate(task: str) -> runner.RunGate:
    if task not in TASKS:
        raise pilot.PilotError(f'Gate A runs are {sorted(TASKS)}', 'gate-a-task')
    return runner.RunGate('SPEC-090', task, freeze.GATE_FREEZE)


def load_gate(root: Path = ROOT) -> dict:
    return json.loads((root / freeze.GATE_FREEZE).read_text('utf-8'))


def stop_applies(root: Path, record: dict) -> bool:
    """The frozen rule: stop after the first attempt only when the T024 report the rule names (on develop) passed under
    the T024 protocol the rule names. Since the T016 re-freeze of 2026-12-02 that is the v2 report and protocol."""
    rule = record['arm']['stopAfterFirstAttempt']
    if rule.get('rule') != 'if-t024-passed' or rule.get('report') not in (freeze.STOP_REPORT, freeze.STOP_REPORT_2):
        return False
    shown = pilot_run.git(root, 'show', f'origin/develop:{rule["report"]}')
    if shown.returncode != 0:
        return False
    try:
        value = json.loads(shown.stdout)
    except ValueError:
        return False
    return isinstance(value, dict) and value.get('task') == 'T024' and value.get('passed') is True \
        and value.get('protocolSha256') == rule['t024ProtocolSha256']


def _run_stop_decision(home, run_id: str, stop: bool) -> bool:
    """The stop rule is decided once per run, before its first session, and kept beside the run store, not in it (the store refuses
    any entry that is not a run): a resume whose rule now gives another answer is refused, so one held-out run never
    mixes stopped and full rollouts."""
    store = store_mod.RunStore(home, run_id)
    folder = store.root.parent.parent / 'gate-a-stop'
    path = folder / f'{run_id}.json'
    if path.is_file():
        recorded = json.loads(path.read_text('utf-8')).get('stopAfterFirstAttempt')
        if recorded is not stop:
            raise pilot.PilotError(f'This run started with stop={recorded}; the frozen rule now gives {stop}',
                                   'gate-a-stop-mixed')
        return stop
    if store.root.exists():
        raise pilot.PilotError('This run has rollouts but no recorded stop decision', 'gate-a-stop-mixed')
    for directory in (store.home, store.root.parent.parent, folder):
        store_mod._private_dir(directory)
    path.write_text(json.dumps({'runId': run_id, 'stopAfterFirstAttempt': stop}) + '\n', encoding='utf-8')
    path.chmod(0o600)
    return stop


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
    freeze.on_develop(root, [freeze.GATE_FREEZE, record['protocolPath'], *freeze.GATE_A_FILES, freeze.OD18_RECORD,
                             freeze.PILOT_RECORD, freeze.STOP_CHECK_FREEZE, freeze.STOP_CHECK_2_FREEZE,
                             *(e['path'] for e in record['simulationRecords'])])
    protocol = gate_a.GateAProtocol.parse(record['gateA'])
    if task == 'T017':
        report = root / TRIPWIRE
        gate_a.require_tripwire(protocol, json.loads(report.read_text('utf-8')) if report.is_file() else None)
    drift = runner.load_drift(root, run_gate)
    arm = record['arm']
    stop = _run_stop_decision(home, run_id, stop_applies(root, record))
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
    frozen = freeze.check_gate_a_frozen(root, require_frozen=True)
    record = load_gate(root)
    protocol = gate_a.GateAProtocol.parse(record['gateA'])
    cases = json.loads((root / gate_build.TWIN).read_text('utf-8'))['cases']
    twin_sha = pilot_run.sha256_file(root / gate_build.TWIN)
    store = store_mod.RunStore(home, run_id)
    meta = {m['rolloutId']: m for m in store.read_meta()}
    filled = runner.filled_slots(store.read_sessions())
    last = {r.value['rolloutId']: r.value for r in store.read('result')}
    invoked = {}
    for case in cases:
        slot = runner.Slot(ARM, case['id'], 1)
        rollout_id = runner.lab_rollout_id('claude-code', slot)
        result = last.get(rollout_id) if slot.key in filled else None
        if result is not None and (result['label'] != 'host-run' or result['promptSetSha256'] != twin_sha
                                   or meta.get(rollout_id, {}).get('protocolSha256') != frozen['protocolSha256']):
            raise pilot.PilotError(f'{rollout_id} is not a T022 rollout under the frozen protocol', 'twin-provenance')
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
            require(runner.run_process)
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
