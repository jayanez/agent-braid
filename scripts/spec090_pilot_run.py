# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-090 T020 (REQ-017, REQ-032, REQ-039, REQ-045): pilot freeze, rehearsal, gated run and report.

The owner's steps, in order (``prompts/pilot/RUNBOOK.md`` gives the terminal, directory and exact command of each):

    freeze    writes the pilot freeze: the frozen values into ``protocol.md`` and ``prompts/pilot/FREEZE.json``
              (content hashes only); the owner commits it and merges it to ``develop``. No rollout.
    rehearse  the whole pilot on fake hosts, gate or not: no model is contacted, no quota is spent.
    run       the gated pilot session: refused unless the freeze holds, its bytes equal ``origin/develop`` and a dated
              owner yes line in ``evidence/owner-yes.md`` names this run and the frozen protocol hash. Run it again
              to resume: a later session fills only the unfilled slots.
    report    ``evidence/noise-pilot.json`` from the run store (SC-037).

This module never writes the owner yes line. ``freeze`` writes the protocol section and the freeze record;
``report --write`` writes ``evidence/noise-pilot.json``. Rehearsal run ids start with ``rehearsal-`` and ``run``
refuses them.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from agent_braid import lightning_config as config_mod
from agent_braid import lightning_runner as runner
from agent_braid import lightning_store as store_mod
from scripts import spec090_pilot as pilot
from scripts.beta_host_launch import require

ROOT = pilot.ROOT
FREEZE = f'{pilot.PILOT}/FREEZE.json'
OWNER_YES = f'{pilot.SPEC}/evidence/owner-yes.md'
GATE = runner.RunGate('SPEC-090', 'T020', FREEZE)
PILOT_SCHEMA = 'braid-lightning-pilot-freeze/v0.1'
# The T004 to T007 simulation records (REQ-017); --simulation-record TASK=<path> names another file for a task.
SIMULATION_RECORDS = {'T004': f'{pilot.SPEC}/evidence/sim-gate-a.json',
                      'T005': f'{pilot.SPEC}/evidence/sim-all-fail.json',
                      'T006': f'{pilot.SPEC}/evidence/sim-selection.json',
                      'T007': f'{pilot.SPEC}/evidence/sim-replay.json'}
ANCHORS = 10            # OD-20: 10 development prompts x 1 repetition x 2 runs per session
ALPHA = 0.05            # OD-1 and OD-19
ACTION = 'hold'         # OD-19: hold and re-baseline
DEFAULT_SEED = 90020    # the drift seed: block order, arm order within a block, anchor draw
STATUS_DRAFT = '**Status: DRAFT, NOT FROZEN.**'
FROZEN_HEADING = '## Frozen values (*at freeze*)'
FAKE_PINS = ('claude 0.0.0-fake', 'fake-claude-model')  # what the fake claude prints and reports
_COMMIT = re.compile(r'[0-9a-f]{40}')
REHEARSAL = 'rehearsal-'  # run ids of fake-host rehearsals; `run` refuses them, so a rehearsal never fills a run


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(['git', '-C', str(root), *args], capture_output=True)


def drift_value(*, host_cli_version: str, model: str, seed: int) -> dict:
    return {'schema': runner.DRIFT_SCHEMA, 'kind': 'development', 'host': 'claude-code',
            'hostCliVersion': host_cli_version, 'autoUpdate': False, 'model': model, 'anchorPrompts': ANCHORS,
            'anchorRepetitions': 1, 'anchorRuns': 2, 'alpha': ALPHA, 'action': ACTION, 'seed': seed,
            'allocation': 'uniform'}


def blocks(root: Path, limit: int | None = None) -> list[tuple[str, int]]:
    cases = pilot.load_prompts(root)['cases'][:limit]
    return [(case['id'], rep) for case in cases for rep in range(1, pilot.REPETITIONS + 1)]


def lab_config() -> dict:
    return config_mod.build({'rollout': {'repetitions': pilot.REPETITIONS, 'hosts': ['claude-code']}})


# ----------------------------------------------------------------------------
# freeze (REQ-039): content hashes only, written to the checkout for the owner to commit
# ----------------------------------------------------------------------------
def freeze(root: Path, *, plugin_commit: str, skill_at_commit: bytes, host_cli_version: str, model: str,
           authoring_seconds: float, seed: int = DEFAULT_SEED, records: dict[str, str] | None = None) -> dict:
    """Check the material, then write the frozen values into ``protocol.md`` and the freeze record. ``skill_at_commit``
    is the canonical analyze skill at ``plugin_commit``; it must be the skill ``arms.json`` was derived from."""
    if (root / FREEZE).exists():
        raise pilot.PilotError(f'{FREEZE} exists: a pilot freeze is never rewritten', 'pilot-already-frozen')
    if not _COMMIT.fullmatch(plugin_commit):
        raise pilot.PilotError('The plugin commit is a full 40-character commit', 'pilot-commit')
    if not host_cli_version.strip() or not model.strip() or authoring_seconds <= 0:
        raise pilot.PilotError('A freeze pins the host CLI version and model and records the measured authoring time',
                               'pilot-pins-missing')
    data = pilot.load_prompts(root)
    pilot.check_prompts(data)
    pilot.check_references(data['cases'])
    arms = pilot.check_arms(root)
    if pilot.arms_record(skill_at_commit) != arms:
        raise pilot.PilotError('The analyze skill at the plugin commit is not the one arms.json was derived from',
                               'arms-stale')
    protocol_path = root / pilot.PROTOCOL
    text = protocol_path.read_text('utf-8')
    if text.count(STATUS_DRAFT) != 1 or text.count(FROZEN_HEADING) != 1 or not text.rstrip().endswith('authoring time.'):
        raise pilot.PilotError('protocol.md is not the draft this freeze completes', 'pilot-protocol-shape')
    entries = []
    for task in runner.GATED['SPEC-090'].simulation:
        path = {**SIMULATION_RECORDS, **(records or {})}.get(task)
        if path is None or not (root / path).is_file() \
                or not (root / path).resolve().is_relative_to((root / pilot.SPEC).resolve()):
            raise pilot.PilotError(f'No {task} simulation record: name it with --simulation-record {task}=<path>',
                                   'simulation-record-missing')
        entries.append({'task': task, 'path': path, 'sha256': sha256_file(root / path)})
    drift = runner.DriftProtocol.parse(drift_value(host_cli_version=host_cli_version, model=model, seed=seed))
    frozen = {'pluginCommit': plugin_commit, 'prompts': {'path': pilot.PROMPTS, 'sha256': sha256_file(root / pilot.PROMPTS)},
              'arms': {'path': pilot.ARMS, 'sha256': sha256_file(root / pilot.ARMS)},
              'authoringSeconds': authoring_seconds}
    values = ['', f'- Plugin commit: `{plugin_commit}`',
              f'- `prompts.json` sha256: `{frozen["prompts"]["sha256"]}`',
              f'- `arms.json` sha256: `{frozen["arms"]["sha256"]}`',
              *(f'- {name}: `{value}`' for name, value in arms['digests'].items()),
              f'- Measured authoring and freezing time, all prompts: {authoring_seconds!r} s',
              f'- Drift block sha256: `{drift.sha256}`',
              '- Drift block: `' + json.dumps(drift_value(host_cli_version=host_cli_version, model=model, seed=seed),
                                               sort_keys=True) + '`',
              *(f'- {e["task"]} simulation record `{e["path"]}` sha256: `{e["sha256"]}`' for e in entries), '']
    head, _, _ = text.partition(FROZEN_HEADING)
    stamp = datetime.now(timezone.utc).date().isoformat()
    start = head.index(STATUS_DRAFT)
    end = head.index('\n\n', start)
    status = (f'**Status: FROZEN for the pilot ({stamp}).** The values below are frozen with `prompts.json` and '
              '`arms.json` by sha256 (REQ-039). This section authorizes no rollout by itself: the run also needs a '
              "dated owner yes line in `evidence/owner-yes.md` naming this file's sha256 (REQ-045).")
    text = head[:start] + status + head[end:] + '## Frozen values\n' + '\n'.join(values)
    protocol_path.write_text(text, encoding='utf-8')
    record = {'schema': runner.GATE_FREEZE_SCHEMA, 'specification': 'SPEC-090', 'protocolPath': pilot.PROTOCOL,
              'protocolSha256': sha256_file(protocol_path), 'simulationRecords': entries,
              'drift': drift_value(host_cli_version=host_cli_version, model=model, seed=seed),
              'pilot': {'schema': PILOT_SCHEMA, 'task': 'T020', **frozen}}
    (root / FREEZE).write_text(pilot.dump(record), encoding='utf-8')
    return record


# ----------------------------------------------------------------------------
# run (REQ-017, REQ-039 / SC-047, REQ-045)
# ----------------------------------------------------------------------------
def load_freeze(root: Path) -> dict:
    path = root / FREEZE
    if not path.is_file():
        raise pilot.PilotError(f'No pilot freeze at {FREEZE}', 'protocol-not-frozen')
    record = json.loads(path.read_text('utf-8'))
    block = record.get('pilot') if isinstance(record, dict) else None
    if not isinstance(block, dict) or block.get('schema') != PILOT_SCHEMA or block.get('task') != 'T020' \
            or not isinstance(block.get('pluginCommit'), str) or not _COMMIT.fullmatch(block['pluginCommit']) \
            or type(block.get('authoringSeconds')) not in (int, float) or block['authoringSeconds'] <= 0:
        raise pilot.PilotError('The freeze record carries no valid T020 pilot block', 'protocol-not-frozen')
    return record


def check_pilot_freeze(root: Path, record: dict) -> dict:
    """SC-047: the prompt and arm files hash to the pilot freeze, and the frozen protocol carries those hashes."""
    block = record['pilot']
    text = (root / record['protocolPath']).read_text('utf-8')
    for name in ('prompts', 'arms'):
        entry = block[name]
        if entry['path'] != {'prompts': pilot.PROMPTS, 'arms': pilot.ARMS}[name] \
                or sha256_file(root / entry['path']) != entry['sha256']:
            raise pilot.PilotError(f'{entry["path"]} differs from the pilot freeze (SC-047)', f'pilot-{name}-changed')
        if entry['sha256'] not in text:
            raise pilot.PilotError(f'The frozen protocol does not carry the {name} hash', 'protocol-not-frozen')
    if block['pluginCommit'] not in text:
        raise pilot.PilotError('The frozen protocol does not carry the plugin commit', 'protocol-not-frozen')
    return json.loads((root / pilot.ARMS).read_text('utf-8'))


def check_on_develop(root: Path, paths: list[str], ref: str = 'origin/develop') -> None:
    """REQ-039: the frozen bytes the run uses are the bytes on ``develop``."""
    for path in paths:
        shown = git(root, 'show', f'{ref}:{path}')
        if shown.returncode != 0 or shown.stdout != (root / path).read_bytes():
            raise pilot.PilotError(f'{path} is not frozen on {ref}: merge the pilot freeze and fetch it first',
                                   'pilot-not-on-develop')


def build_arms(record: dict, arms: dict, work: Path, model: str) -> dict[str, runner.LabArm]:
    """The shipped build of the pinned commit (its own build script) and the variant copy of it; the A/A arm reuses
    the shipped build."""
    digests = arms['digests']
    cache = work / 'build-cache'
    shipped = runner.build_pinned_plugin(record['pilot']['pluginCommit'], work, cache)
    if pilot.sha256((shipped / pilot.PACKAGED).read_bytes()) != digests['packagedSha256']:
        raise pilot.PilotError('The shipped build does not carry the frozen packaged skill', 'skill-hash-mismatch')
    variant = work / 'variant/plugins/agent-braid'
    commit = record['pilot']['pluginCommit']
    pilot.build_variant(shipped, variant, digests, plugin_commit=commit, model=model)  # verifies the shipped base too
    pilot.verify_variant(variant, digests, plugin_commit=commit)
    return {pilot.SHIPPED: runner.LabArm(shipped, digests['packagedSha256']),
            pilot.VARIANT: runner.LabArm(variant, digests['variantPackagedSha256']),
            pilot.REPEAT: runner.LabArm(shipped, digests['packagedSha256'])}


def run(home, run_id: str, *, root: Path = ROOT, environ: dict[str, str] | None = None) -> dict:
    """The gated pilot session. Every check comes before any build or rollout: the gate (protocol, simulation
    records, owner yes), the pilot freeze (SC-047) and the bytes on develop; then the arms are built and
    `run_lab_session` drives the session."""
    if run_id.startswith(REHEARSAL):
        raise pilot.PilotError(f'{REHEARSAL} run ids are rehearsals; a real run takes its own id', 'pilot-run-id')
    gate_record = runner.check_run_gate(root, GATE, run_id)
    record = load_freeze(root)
    arms = check_pilot_freeze(root, record)
    check_on_develop(root, [FREEZE, record['protocolPath'], pilot.PROMPTS, pilot.ARMS,
                            *(e['path'] for e in record['simulationRecords'])])
    drift = runner.load_drift(root, GATE)
    with tempfile.TemporaryDirectory(prefix='spec090-pilot-') as work:
        lab_arms = build_arms(record, arms, Path(work), drift.model)
        status = runner.run_lab_session(home, run_id, GATE, arms=lab_arms, prompt_file=pilot.PROMPTS,
                                        blocks=blocks(root), prompt_set=pilot.PROMPT_SET, config=lab_config(),
                                        model=drift.model, environ=environ)
    return dict(status, gateChecked=gate_record['protocolSha256'])


def rehearse(home, run_id: str, *, root: Path = ROOT, prompts: int | None = None,
             environ: dict[str, str] | None = None, seed: int = DEFAULT_SEED) -> dict:
    """The whole pilot on fake hosts: the real schedule, three arms, anchors, ledger and report; no model is
    contacted and no quota is spent. ``prompts`` limits the rehearsal to the first prompts."""
    if not run_id.startswith(REHEARSAL):
        raise pilot.PilotError(f'A rehearsal run id starts with {REHEARSAL!r}', 'pilot-run-id')
    drift = runner.DriftProtocol.parse(drift_value(host_cli_version=FAKE_PINS[0], model=FAKE_PINS[1], seed=seed))
    arms = {arm: runner.LabArm(Path('/nonexistent'), '0' * 64) for arm in pilot.ARM_IDS}
    return runner.run_lab_session(home, run_id, None, arms=arms, prompt_file=pilot.PROMPTS,
                                  blocks=blocks(root, prompts), prompt_set=pilot.PROMPT_SET, config=lab_config(),
                                  model=drift.model, drift=drift, fake_hosts=True, environ=environ)


# ----------------------------------------------------------------------------
# report (SC-037)
# ----------------------------------------------------------------------------
def _slots(drift: dict, root: Path, prompts: int | None = None) -> list[runner.Slot]:
    """The session order the pilot ran in, rebuilt from the frozen drift block (the run's own schedule)."""
    anchors = json.loads((root / runner.PROMPT_FILES['development']).read_text('utf-8'))['cases']
    return runner.schedule(runner.DriftProtocol.parse(drift), list(pilot.ARM_IDS), blocks(root, prompts),
                           sorted(c['id'] for c in anchors), 'development')


def collect(home, run_id: str, prompt_ids: list[str], *, label: str, prompts_sha256: str | None,
            protocol_sha256: str | None) -> tuple[dict, dict, list[float], list[dict]]:
    """Per-arm, per-prompt outcomes from the run store. A slot's outcome is its ledger entry; its invocation and
    duration come from the last attempt of its rollout id (the attempt that filled it). An unfilled slot counts as an
    invalid repetition with no call (REQ-007). Every filling attempt must carry ``label`` (``host-run`` for the real
    pilot), the frozen prompt file sha256 and the frozen protocol sha256, so a rehearsal never mixes into a run."""
    store = store_mod.RunStore(home, run_id)
    entries = store.read_sessions()
    filled = {key: e['valid'] for key, e in runner.filled_slots(entries).items()}  # a voided slot is unfilled
    last = {result.value['rolloutId']: result.value for result in store.read('result')}
    protocol = {m['rolloutId']: m['protocolSha256'] for m in store.read_meta()}
    valid = {arm: {p: [] for p in prompt_ids} for arm in pilot.ARM_IDS}
    invoked = {arm: {p: [] for p in prompt_ids} for arm in pilot.ARM_IDS}
    durations = []
    for arm in pilot.ARM_IDS:
        for prompt in prompt_ids:
            for rep in range(1, pilot.REPETITIONS + 1):
                slot = runner.Slot(arm, prompt, rep)
                rollout_id = runner.lab_rollout_id('claude-code', slot)
                result = last.get(rollout_id) if slot.key in filled else None
                if slot.key in filled and (result is None or result['label'] != label
                                           or (prompts_sha256 and result['promptSetSha256'] != prompts_sha256)
                                           or protocol.get(rollout_id) != protocol_sha256):
                    raise pilot.PilotError(f'{rollout_id} was not recorded by this {label} pilot run',
                                           'pilot-store-mixed')
                valid[arm][prompt].append(bool(filled.get(slot.key)))
                invoked[arm][prompt].append(bool(result and result['parsedAttempts']))
                if result is not None:
                    durations.append(result['durationSeconds'])
    return valid, invoked, durations, entries


def report(home, run_id: str, *, root: Path = ROOT, record: dict | None = None, prompts: int | None = None,
           label: str = 'host-run') -> dict:
    """The SC-037 record of a run. The sizing input is refused unless every slot is filled and the drift verdict
    (`lightning_runner.drift_verdict`, which a re-baseline clears) leaves no hold or invalidation."""
    record = load_freeze(root) if record is None else record
    frozen_sha = record['pilot']['prompts'].get('sha256')
    if frozen_sha is not None and sha256_file(root / pilot.PROMPTS) != frozen_sha:
        raise pilot.PilotError(f'{pilot.PROMPTS} differs from the pilot freeze (SC-047)', 'pilot-prompts-changed')
    prompt_ids = [c['id'] for c in pilot.load_prompts(root)['cases'][:prompts]]
    valid, invoked, durations, entries = collect(home, run_id, prompt_ids, label=label, prompts_sha256=frozen_sha,
                                                 protocol_sha256=record.get('protocolSha256'))
    drift = record['drift']
    verdict = runner.drift_verdict(entries, _slots(drift, root, prompts))
    closes = [e for e in entries if e['event'] == 'close']
    estimates = pilot.estimate(valid, invoked, durations, authoring_seconds=record['pilot']['authoringSeconds'],
                               alpha=drift['alpha'], seed=drift['seed'], prompts=prompt_ids)
    if verdict is not None:
        estimates['sizingInput'] = dict(estimates['sizingInput'], refused=f'pilot-{verdict}',
                                        reason=f'the run is {verdict}: no size from an incomplete or drifted pilot')
    return {'schema': pilot.REPORT_SCHEMA, 'specification': 'SPEC-090', 'task': 'T020', 'runId': run_id,
            'label': label, 'protocolSha256': record.get('protocolSha256'), 'prompts': record['pilot']['prompts'],
            'arms': record['pilot']['arms'], 'pluginCommit': record['pilot']['pluginCommit'],
            'sessions': {'sessions': len(closes), 'stops': [e['stop'] for e in closes],
                         'actions': [e['action'] for e in closes],
                         'rebaselines': sum(e['event'] == 'rebaseline' for e in entries)},
            'driftVerdict': verdict, 'complete': verdict is None, 'estimates': estimates,
            'claim': 'empirical-measurement of the current laboratory; supports no hypothesis',
            'executionAuthorization': False}


# ----------------------------------------------------------------------------
# CLI
# ----------------------------------------------------------------------------
def _records(values: list[str]) -> dict[str, str]:
    out = {}
    for value in values:
        task, _, path = value.partition('=')
        if not re.fullmatch(r'T\d{3}', task) or not path:
            raise pilot.PilotError(f'--simulation-record takes TASK=PATH, not {value!r}', 'simulation-record-missing')
        out[task] = path
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)
    fz = sub.add_parser('freeze', help='write the pilot freeze for the owner to commit (no rollout)')
    fz.add_argument('--plugin-commit', required=True, help='the develop commit whose plugin build is the shipped arm')
    fz.add_argument('--host-cli-version', required=True, help='the pinned `claude --version` output')
    fz.add_argument('--model', required=True, help='the pinned model id')
    fz.add_argument('--authoring-seconds', type=float, required=True,
                    help='measured authoring and freezing time of all 20 prompts')
    fz.add_argument('--seed', type=int, default=DEFAULT_SEED)
    fz.add_argument('--simulation-record', action='append', default=[], metavar='TASK=PATH')
    for name in ('rehearse', 'run', 'report'):
        cmd = sub.add_parser(name)
        cmd.add_argument('--run-id', required=True)
        cmd.add_argument('--home', type=Path, default=None, help='the Agent Braid home of the run store')
        if name == 'rehearse':
            cmd.add_argument('--prompts', type=int, default=None, help='rehearse on the first N prompts only')
        if name == 'report':
            cmd.add_argument('--write', action='store_true', help=f'write {pilot.REPORT}')
    args = parser.parse_args(argv)
    try:
        if args.command == 'freeze':
            commit = git(ROOT, 'rev-parse', '--verify', f'{args.plugin_commit}^{{commit}}').stdout.decode().strip()
            if git(ROOT, 'merge-base', '--is-ancestor', commit or 'x', 'origin/develop').returncode != 0:
                raise pilot.PilotError('The plugin commit is not on origin/develop', 'pilot-commit')
            skill = git(ROOT, 'show', f'{commit}:{pilot.SKILL}')
            if skill.returncode != 0:
                raise pilot.PilotError('The plugin commit has no canonical analyze skill', 'pilot-commit')
            value = freeze(ROOT, plugin_commit=commit, skill_at_commit=skill.stdout,
                           host_cli_version=args.host_cli_version, model=args.model,
                           authoring_seconds=args.authoring_seconds, seed=args.seed,
                           records=_records(args.simulation_record))
            print(f'Pilot freeze written: protocol sha256 {value["protocolSha256"]}. Commit {pilot.PROTOCOL} and '
                  f'{FREEZE}, open a PR and merge it to develop. The owner yes line, after the merge:\n'
                  f'- YYYY-MM-DD SPEC-090 T020 run=<run-id> protocol={value["protocolSha256"]}')
        elif args.command == 'rehearse':
            print(pilot.dump(rehearse(args.home, args.run_id, prompts=args.prompts)), end='')
        elif args.command == 'run':
            require(runner.run_process)
            print(pilot.dump(run(args.home, args.run_id)), end='')
        else:
            value = report(args.home, args.run_id)
            if args.write:
                (ROOT / pilot.REPORT).write_text(pilot.dump(value), encoding='utf-8')
            print(pilot.dump(value), end='')
        return 0
    except (pilot.PilotError, runner.RunnerError) as exc:
        print(f'{exc.code}: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
