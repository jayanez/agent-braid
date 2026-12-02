# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-090 T024: A/A check of the stop-after-first-attempt lever (owner decision 2026-12-02), as a gated run.

Two arms run the same shipped build on the 20 T020 pilot development prompts, one repetition each, interleaved by the
drift schedule with OD-20 A/A anchors: ``full`` runs every rollout to its end; ``stop`` kills each rollout right after
its first ``analyze-work`` result (`lightning_hosts.FirstAttemptWatch`). Gate A scores only ``validFirstAttempt``, so
the lever is adopted for T022 and T017 only if this check passes (rule in ``prompts/stop-check/protocol.md``).

    freeze    write the frozen values into ``protocol.md`` and ``FREEZE.json`` (content hashes only). No rollout.
    rehearse  the whole check on fake hosts; no model is contacted.
    run       the gated session: refused without the freeze on ``origin/develop`` and a dated owner yes line naming
              this run and the protocol sha256. Run it again to resume.
    report    the check's result from the run store (``--write``: ``evidence/stop-check.json``).

This module never writes the owner yes line.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from agent_braid import lightning_runner as runner
from agent_braid import lightning_store as store_mod
from scripts import spec090_pilot as pilot
from scripts import spec090_pilot_run as pilot_run

ROOT = pilot.ROOT
DIR = f'{pilot.SPEC}/prompts/stop-check'
PROTOCOL = f'{DIR}/protocol.md'
FREEZE = f'{DIR}/FREEZE.json'
REPORT = f'{pilot.SPEC}/evidence/stop-check.json'
GATE = runner.RunGate('SPEC-090', 'T024', FREEZE)
SCHEMA = 'braid-lightning-stop-check-freeze/v0.1'
REPORT_SCHEMA = 'braid-lightning-stop-check/v0.1'
FULL, STOP = 'full', 'stop'
ARM_IDS = (FULL, STOP)
REPETITIONS = 1
# The code that implements the lever and its rule: frozen by sha256 and required on origin/develop at run time.
CODE = ('agent_braid/lightning_hosts.py', 'agent_braid/lightning_runner.py', 'scripts/spec090_stop_check.py')
SEED = 90024
ALPHA = 0.05
STATUS_DRAFT = '**Status: DRAFT, NOT FROZEN.**'
FROZEN_HEADING = '## Frozen values (*at freeze*)'


def blocks(root: Path = ROOT, limit: int | None = None) -> list[tuple[str, int]]:
    return [(case['id'], 1) for case in pilot.load_prompts(root)['cases'][:limit]]


def drift_value(*, host_cli_version: str, model: str, seed: int = SEED) -> dict:
    return pilot_run.drift_value(host_cli_version=host_cli_version, model=model, seed=seed)


def lab_arms(shipped: Path, packaged_sha256: str) -> dict[str, runner.LabArm]:
    return {FULL: runner.LabArm(shipped, packaged_sha256),
            STOP: runner.LabArm(shipped, packaged_sha256, stop_after_first_attempt=True)}


# ----------------------------------------------------------------------------
# freeze
# ----------------------------------------------------------------------------
def freeze(root: Path, *, plugin_commit: str, skill_at_commit: bytes, host_cli_version: str, model: str,
           seed: int = SEED) -> dict:
    """Check the material, then write the frozen values into ``protocol.md`` and the freeze record."""
    if (root / FREEZE).exists():
        raise pilot.PilotError(f'{FREEZE} exists: a freeze is never rewritten', 'stop-check-already-frozen')
    if not pilot_run._COMMIT.fullmatch(plugin_commit):
        raise pilot.PilotError('The plugin commit is a full 40-character commit', 'pilot-commit')
    if not host_cli_version.strip() or not model.strip():
        raise pilot.PilotError('A freeze pins the host CLI version and model', 'pilot-pins-missing')
    pilot_freeze = pilot_run.load_freeze(root)
    if pilot_run.sha256_file(root / pilot.PROMPTS) != pilot_freeze['pilot']['prompts']['sha256']:
        raise pilot.PilotError('The pilot prompts differ from the T020 freeze', 'pilot-prompts-changed')
    arms = pilot.check_arms(root)
    if pilot.arms_record(skill_at_commit) != arms:
        raise pilot.PilotError('The analyze skill at the plugin commit is not the one arms.json was derived from',
                               'arms-stale')
    text = (root / PROTOCOL).read_text('utf-8')
    if text.count(STATUS_DRAFT) != 1 or text.count(FROZEN_HEADING) != 1:
        raise pilot.PilotError('protocol.md is not the draft this freeze completes', 'stop-check-protocol-shape')
    entries = []
    for task in runner.GATED['SPEC-090'].simulation:
        path = pilot_run.SIMULATION_RECORDS[task]
        entries.append({'task': task, 'path': path, 'sha256': pilot_run.sha256_file(root / path)})
    value = drift_value(host_cli_version=host_cli_version, model=model, seed=seed)
    drift = runner.DriftProtocol.parse(value)
    frozen = {'pluginCommit': plugin_commit, 'packagedSha256': arms['digests']['packagedSha256'],
              'code': {path: pilot_run.sha256_file(root / path) for path in CODE},
              'prompts': {'path': pilot.PROMPTS, 'sha256': pilot_run.sha256_file(root / pilot.PROMPTS)}}
    values = ['', f'- Plugin commit: `{plugin_commit}`',
              f'- Packaged analyze skill sha256 (both arms): `{frozen["packagedSha256"]}`',
              f'- Prompts `{pilot.PROMPTS}` sha256: `{frozen["prompts"]["sha256"]}`',
              *(f'- Code `{path}` sha256: `{digest}`' for path, digest in frozen['code'].items()),
              f'- Drift block sha256: `{drift.sha256}`', '- Drift block: `' + json.dumps(value, sort_keys=True) + '`',
              *(f'- {e["task"]} simulation record `{e["path"]}` sha256: `{e["sha256"]}`' for e in entries), '']
    head, _, _ = text.partition(FROZEN_HEADING)
    start = head.index(STATUS_DRAFT)
    end = head.index('\n\n', start)
    status = (f'**Status: FROZEN ({datetime.now(timezone.utc).date().isoformat()}).** This section authorizes no '
              "rollout by itself: the run also needs a dated owner yes line in `evidence/owner-yes.md` naming this "
              "file's sha256 (REQ-045).")
    (root / PROTOCOL).write_text(head[:start] + status + head[end:] + '## Frozen values\n' + '\n'.join(values),
                                 encoding='utf-8')
    record = {'schema': runner.GATE_FREEZE_SCHEMA, 'specification': 'SPEC-090', 'protocolPath': PROTOCOL,
              'protocolSha256': pilot_run.sha256_file(root / PROTOCOL), 'simulationRecords': entries,
              'drift': value, 'stopCheck': {'schema': SCHEMA, 'task': 'T024', **frozen}}
    (root / FREEZE).write_text(pilot.dump(record), encoding='utf-8')
    return record


def load_freeze(root: Path = ROOT) -> dict:
    path = root / FREEZE
    if not path.is_file():
        raise pilot.PilotError(f'{FREEZE} is missing: freeze first', 'stop-check-not-frozen')
    record = json.loads(path.read_text('utf-8'))
    frozen = record.get('stopCheck') if isinstance(record, dict) else None
    if not isinstance(frozen, dict) or frozen.get('schema') != SCHEMA or frozen.get('task') != 'T024':
        raise pilot.PilotError(f'{FREEZE} is not a T024 freeze record', 'stop-check-not-frozen')
    if pilot_run.sha256_file(root / pilot.PROMPTS) != frozen['prompts']['sha256']:
        raise pilot.PilotError(f'{pilot.PROMPTS} differs from the T024 freeze', 'pilot-prompts-changed')
    return record


# ----------------------------------------------------------------------------
# run and rehearsal
# ----------------------------------------------------------------------------
def run(home, run_id: str, *, root: Path = ROOT, environ: dict[str, str] | None = None) -> dict:
    if run_id.startswith(pilot_run.REHEARSAL):
        raise pilot.PilotError(f'{pilot_run.REHEARSAL} run ids are rehearsals', 'pilot-run-id')
    gate_record = runner.check_run_gate(root, GATE, run_id)
    record = load_freeze(root)
    frozen = record['stopCheck']
    pilot_run.check_on_develop(root, [FREEZE, PROTOCOL, pilot.PROMPTS, *CODE,
                                      *(e['path'] for e in record['simulationRecords'])])
    if frozen.get('code') != {path: pilot_run.sha256_file(root / path) for path in CODE}:
        raise pilot.PilotError('The lever code differs from its frozen sha256', 'stop-check-code-changed')
    drift = runner.load_drift(root, GATE)
    with tempfile.TemporaryDirectory(prefix='spec090-stop-check-') as work:
        shipped = runner.build_pinned_plugin(frozen['pluginCommit'], Path(work), Path(work) / 'build-cache')
        if pilot.sha256((shipped / pilot.PACKAGED).read_bytes()) != frozen['packagedSha256']:
            raise pilot.PilotError('The shipped build does not carry the frozen packaged skill', 'skill-hash-mismatch')
        status = runner.run_lab_session(home, run_id, GATE, arms=lab_arms(shipped, frozen['packagedSha256']),
                                        prompt_file=pilot.PROMPTS, blocks=blocks(root), prompt_set=pilot.PROMPT_SET,
                                        config=pilot_run.lab_config(), model=drift.model, environ=environ)
    return dict(status, gateChecked=gate_record['protocolSha256'])


def rehearse(home, run_id: str, *, root: Path = ROOT, prompts: int | None = None,
             environ: dict[str, str] | None = None) -> dict:
    if not run_id.startswith(pilot_run.REHEARSAL):
        raise pilot.PilotError(f'A rehearsal run id starts with {pilot_run.REHEARSAL!r}', 'pilot-run-id')
    drift = runner.DriftProtocol.parse(drift_value(host_cli_version=pilot_run.FAKE_PINS[0],
                                                   model=pilot_run.FAKE_PINS[1]))
    return runner.run_lab_session(home, run_id, None, arms=lab_arms(Path('/nonexistent'), '0' * 64),
                                  prompt_file=pilot.PROMPTS, blocks=blocks(root, prompts), prompt_set=pilot.PROMPT_SET,
                                  config=pilot_run.lab_config(), model=drift.model, drift=drift, fake_hosts=True,
                                  environ=environ)


# ----------------------------------------------------------------------------
# report
# ----------------------------------------------------------------------------
def mcnemar_two_sided(b: int, c: int) -> float:
    """Exact two-sided McNemar p-value on the discordant pairs (b, c)."""
    n = b + c
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, k) for k in range(min(b, c) + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def _mean(values: list) -> float | None:
    present = [v for v in values if v is not None]
    return round(sum(present) / len(present), 3) if present else None


def report(home, run_id: str, *, root: Path = ROOT, record: dict | None = None, prompts: int | None = None,
           label: str = 'host-run') -> dict:
    """The pre-registered rule: pass iff the run is complete with no drift hold, every stopped rollout recorded its
    first attempt, the first-attempt presence matches in every pair, and the exact two-sided McNemar test on paired
    ``validFirstAttempt`` does not reject at α = 0.05. Usage and duration per arm are reported, not tested."""
    record = load_freeze(root) if record is None else record
    prompt_ids = [c['id'] for c in pilot.load_prompts(root)['cases'][:prompts]]
    store = store_mod.RunStore(home, run_id)
    entries = store.read_sessions()
    filled = runner.filled_slots(entries)
    last = {r.value['rolloutId']: r.value for r in store.read('result')}
    meta = {m['rolloutId']: m for m in store.read_meta()}
    anchors = json.loads((root / runner.PROMPT_FILES['development']).read_text('utf-8'))['cases']
    slots = runner.schedule(runner.DriftProtocol.parse(record['drift']), list(ARM_IDS), blocks(root, prompts),
                            sorted(c['id'] for c in anchors), 'development')
    verdict = runner.drift_verdict(entries, slots)
    rows, usage = [], {arm: {'outputTokens': [], 'inputTokens': [], 'durationSeconds': []} for arm in ARM_IDS}
    unrecorded_stop = unstopped = 0
    for prompt in prompt_ids:
        row = {'prompt': prompt}
        for arm in ARM_IDS:
            slot = runner.Slot(arm, prompt, 1)
            rollout_id = runner.lab_rollout_id('claude-code', slot)
            result = last.get(rollout_id) if slot.key in filled else None
            if result is not None and (result['label'] != label
                                       or meta.get(rollout_id, {}).get('protocolSha256') != record['protocolSha256']):
                raise pilot.PilotError(f'{rollout_id} was not recorded by this {label} run', 'pilot-store-mixed')
            entry = meta.get(rollout_id, {})
            stopped = bool(entry.get('stoppedAfterFirstAttempt'))
            row[arm] = {'valid': bool(filled.get(slot.key, {}).get('valid')),
                        'firstAttempt': bool(result and result['parsedAttempts']), 'stopped': stopped}
            if arm == STOP and stopped and not row[arm]['firstAttempt']:
                unrecorded_stop += 1
            if arm == STOP and row[arm]['firstAttempt'] and not stopped:
                unstopped += 1
            if arm == FULL and stopped:
                raise pilot.PilotError(f'{rollout_id}: the full arm was stopped', 'stop-check-arm-mixed')
            used = entry.get('usage') or {}
            usage[arm]['outputTokens'].append(used.get('outputTokens'))
            usage[arm]['inputTokens'].append(used.get('inputTokens'))
            usage[arm]['durationSeconds'].append(result['durationSeconds'] if result else None)
        rows.append(row)
    b = sum(r[FULL]['valid'] and not r[STOP]['valid'] for r in rows)
    c = sum(r[STOP]['valid'] and not r[FULL]['valid'] for r in rows)
    presence = sum(r[FULL]['firstAttempt'] != r[STOP]['firstAttempt'] for r in rows)
    p_value = mcnemar_two_sided(b, c)
    checks = {'complete': verdict is None and all(slot.key in filled for slot in slots if not slot.anchor),
              'stoppedAfterRecordedAttempt': unrecorded_stop == 0,
              'stopEffective': unstopped == 0 and any(r[STOP]['stopped'] for r in rows),
              'firstAttemptPresenceMatches': presence == 0,
              'mcnemarNotRejected': p_value >= ALPHA}
    return {'schema': REPORT_SCHEMA, 'specification': 'SPEC-090', 'task': 'T024', 'runId': run_id, 'label': label,
            'protocolSha256': record['protocolSha256'], 'driftVerdict': verdict,
            'validFirstAttempt': {FULL: sum(r[FULL]['valid'] for r in rows), STOP: sum(r[STOP]['valid'] for r in rows),
                                  'prompts': len(rows), 'discordant': {'fullOnly': b, 'stopOnly': c},
                                  'mcnemarTwoSidedP': round(p_value, 6)},
            'firstAttemptPresenceMismatches': presence, 'stoppedRollouts': sum(r[STOP]['stopped'] for r in rows),
            'usageMeans': {arm: {k: _mean(v) for k, v in values.items()} for arm, values in usage.items()},
            'checks': checks, 'passed': all(checks.values()), 'rows': rows,
            'claim': 'A/A check of a measurement lever; supports no hypothesis', 'executionAuthorization': False}


# ----------------------------------------------------------------------------
# CLI
# ----------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)
    fz = sub.add_parser('freeze', help='write the T024 freeze for a PR to develop (no rollout)')
    fz.add_argument('--plugin-commit', required=True)
    fz.add_argument('--host-cli-version', required=True)
    fz.add_argument('--model', required=True)
    for name in ('rehearse', 'run', 'report'):
        cmd = sub.add_parser(name)
        cmd.add_argument('--run-id', required=True)
        cmd.add_argument('--home', type=Path, default=None)
        if name == 'rehearse':
            cmd.add_argument('--prompts', type=int, default=None)
        if name == 'report':
            cmd.add_argument('--write', action='store_true', help=f'write {REPORT}')
    args = parser.parse_args(argv)
    try:
        if args.command == 'freeze':
            commit = pilot_run.git(ROOT, 'rev-parse', '--verify', f'{args.plugin_commit}^{{commit}}').stdout.decode().strip()
            if pilot_run.git(ROOT, 'merge-base', '--is-ancestor', commit or 'x', 'origin/develop').returncode != 0:
                raise pilot.PilotError('The plugin commit is not on origin/develop', 'pilot-commit')
            skill = pilot_run.git(ROOT, 'show', f'{commit}:{pilot.SKILL}')
            if skill.returncode != 0:
                raise pilot.PilotError('The plugin commit has no canonical analyze skill', 'pilot-commit')
            value = freeze(ROOT, plugin_commit=commit, skill_at_commit=skill.stdout,
                           host_cli_version=args.host_cli_version, model=args.model)
            print(f'T024 freeze written: protocol sha256 {value["protocolSha256"]}. Commit {PROTOCOL} and {FREEZE}, '
                  'open a PR and merge it to develop. The owner yes line, after the merge:\n'
                  f'- YYYY-MM-DD SPEC-090 T024 run=<run-id> protocol={value["protocolSha256"]}')
        elif args.command == 'rehearse':
            print(pilot.dump(rehearse(args.home, args.run_id, prompts=args.prompts)), end='')
        elif args.command == 'run':
            print(pilot.dump(run(args.home, args.run_id)), end='')
        else:
            value = report(args.home, args.run_id)
            if args.write:
                (ROOT / REPORT).write_text(pilot.dump(value), encoding='utf-8')
            print(pilot.dump(value), end='')
        return 0
    except (pilot.PilotError, runner.RunnerError) as exc:
        print(f'{exc.code}: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
