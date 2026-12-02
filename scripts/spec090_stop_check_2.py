# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-090 T024 v2: the corrected, better-powered A/A check of the stop-after-first-attempt lever (owner decision
2026-12-02, option B), as a gated run. The first check (``scripts.spec090_stop_check``, run
``spec090-stop-check-1``) is a recorded outcome and is never rescored.

Two arms run the same shipped build on 100 fresh development prompts (``prompts/stop-check-2/prompts.json``), one
repetition each, interleaved by the drift schedule with OD-20 A/A anchors. ``full`` runs every rollout to its end and
also replays the stop on its finished stdout (``lightning_runner.LabArm.audit_first_attempt_cut``); ``stop`` kills
each rollout right after its first ``analyze-work`` result. The pre-registered rule is ``report`` below and
``prompts/stop-check-2/protocol.md``.

    freeze    write the frozen values into ``protocol.md`` and ``FREEZE.json`` (content hashes only). No rollout.
    rehearse  the whole check on fake hosts; no model is contacted.
    run       the gated session: refused without the freeze on ``origin/develop`` and a dated owner yes line naming
              this run and the protocol sha256. Run it again to resume.
    report    the check's result from the run store (``--write``: ``evidence/stop-check-2.json``).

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
from statistics import NormalDist

from agent_braid import lightning_runner as runner
from agent_braid import lightning_store as store_mod
from scripts import spec090_build_stop_check as build
from scripts import spec090_pilot as pilot
from scripts import spec090_pilot_run as pilot_run

ROOT = pilot.ROOT
DIR = build.DIR
PROTOCOL = f'{DIR}/protocol.md'
FREEZE = f'{DIR}/FREEZE.json'
PROMPTS = build.PROMPTS
REPORT = f'{pilot.SPEC}/evidence/stop-check-2.json'
GATE = runner.RunGate('SPEC-090', 'T024', FREEZE)
PROMPT_SET = 'spec090-stop-check'
RUN_ID = 'spec090-stop-check-2'
SCHEMA = 'braid-lightning-stop-check-freeze/v0.2'
REPORT_SCHEMA = 'braid-lightning-stop-check/v0.2'
FULL, STOP = 'full', 'stop'
ARM_IDS = (FULL, STOP)
# The code that implements the lever, its audit and this rule: frozen by sha256 and required on origin/develop.
CODE = ('agent_braid/lightning_hosts.py', 'agent_braid/lightning_runner.py', 'agent_braid/lightning_store.py',
        'agent_braid/lightning_schema.py', 'agent_braid/lightning_reward.py',
        'scripts/spec090_build_stop_check.py', 'scripts/spec090_stop_check_2.py')
SEED = 90025
# The pre-registered decision rule (protocol.md, "Pre-registered rule").
PAIRS = build.SIZE          # 100 paired prompts
ALPHA = 0.05                # each one-sided test of the TOST
MARGIN = 0.15               # equivalence margin on the paired difference of validFirstAttempt rates
CRITICAL = 2.08             # `calibrated_critical(PAIRS, MARGIN, ALPHA)`: exact worst-case size <= ALPHA
SIZE_GRID = 0.005           # discordance grid of the exact size computation
STATUS_DRAFT = '**Status: DRAFT, NOT FROZEN.**'
FROZEN_HEADING = '## Frozen values (*at freeze*)'


def blocks(root: Path = ROOT, limit: int | None = None) -> list[tuple[str, int]]:
    return [(case['id'], 1) for case in load_prompts(root)['cases'][:limit]]


def load_prompts(root: Path = ROOT) -> dict:
    return json.loads((root / PROMPTS).read_text('utf-8'))


def drift_value(*, host_cli_version: str, model: str, seed: int = SEED) -> dict:
    return pilot_run.drift_value(host_cli_version=host_cli_version, model=model, seed=seed)


def lab_arms(shipped: Path, packaged_sha256: str) -> dict[str, runner.LabArm]:
    return {FULL: runner.LabArm(shipped, packaged_sha256, audit_first_attempt_cut=True),
            STOP: runner.LabArm(shipped, packaged_sha256, stop_after_first_attempt=True)}


# ----------------------------------------------------------------------------
# the equivalence test: TOST on the paired difference, Agresti-Min interval, exact size calibration
# ----------------------------------------------------------------------------
def interval(b: int, c: int, n: int, critical: float = CRITICAL) -> tuple[float, float]:
    """Agresti-Min adjusted Wald interval for d = p_stop - p_full on n pairs with b full-only and c stop-only
    valid pairs (0.5 added to each cell)."""
    b2, c2, n2 = b + 0.5, c + 0.5, n + 2
    d = (c2 - b2) / n2
    half = critical * math.sqrt(max((b2 + c2) / n2 - d * d, 0.0) / n2)
    return d - half, d + half


def equivalent(b: int, c: int, n: int, margin: float = MARGIN, critical: float = CRITICAL) -> bool:
    low, high = interval(b, c, n, critical)
    return -margin < low and high < margin


def acceptance(n: int, p_full_only: float, p_stop_only: float, margin: float = MARGIN,
               critical: float = CRITICAL) -> float:
    """Exact probability that the rule declares equivalence when discordant pairs fall full-only and stop-only with
    these probabilities (multinomial over (b, c, concordant))."""
    rest = 1.0 - p_full_only - p_stop_only
    total = 0.0
    for b in range(n + 1):
        for c in range(n + 1 - b):
            if equivalent(b, c, n, margin, critical):
                total += math.comb(n, b) * math.comb(n - b, c) * p_full_only ** b * p_stop_only ** c \
                    * rest ** (n - b - c)
    return total


def worst_size(n: int, margin: float, critical: float, grid: float = SIZE_GRID) -> float:
    """The largest acceptance probability at a true difference of exactly +-margin, over discordance rates q from
    margin to 1 on ``grid`` (symmetric in sign)."""
    steps = int(round((1 - margin) / grid))
    return max(acceptance(n, (q - margin) / 2, (q + margin) / 2, margin, critical)
               for q in (margin + k * grid for k in range(steps + 1)))


def calibrated_critical(n: int, margin: float, alpha: float) -> float:
    """The smallest critical value, from the nominal z(1 - alpha) up in steps of 0.01, whose exact worst-case size is
    at most alpha."""
    critical = round(NormalDist().inv_cdf(1 - alpha), 2)
    while worst_size(n, margin, critical) > alpha:
        critical = round(critical + 0.01, 2)
    return critical


def power_table(n: int = PAIRS, margin: float = MARGIN, critical: float = CRITICAL) -> dict[str, float]:
    """Acceptance probability with no true difference, by discordance rate."""
    return {f'{q:.2f}': round(acceptance(n, q / 2, q / 2, margin, critical), 3) for q in (0.05, 0.10, 0.15, 0.20,
                                                                                           0.30)}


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
    summary = build.check(root)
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
    rule = {'pairs': PAIRS, 'alpha': ALPHA, 'margin': MARGIN, 'critical': CRITICAL,
            'worstCaseSize': round(worst_size(PAIRS, MARGIN, CRITICAL), 4), 'power': power_table()}
    frozen = {'runId': RUN_ID, 'pluginCommit': plugin_commit, 'packagedSha256': arms['digests']['packagedSha256'],
              'code': {path: pilot_run.sha256_file(root / path) for path in CODE},
              'prompts': {'path': PROMPTS, 'sha256': summary['sha256'], 'items': summary['items']}, 'rule': rule}
    values = ['', f'- Run id: `{RUN_ID}`', f'- Plugin commit: `{plugin_commit}`',
              f'- Packaged analyze skill sha256 (both arms): `{frozen["packagedSha256"]}`',
              f'- Prompts `{PROMPTS}` sha256: `{summary["sha256"]}` ({summary["items"]} items)',
              *(f'- Code `{path}` sha256: `{digest}`' for path, digest in frozen['code'].items()),
              '- Rule: `' + json.dumps(rule, sort_keys=True) + '`',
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
        raise pilot.PilotError(f'{FREEZE} is not a T024 v2 freeze record', 'stop-check-not-frozen')
    if pilot_run.sha256_file(root / PROMPTS) != frozen['prompts']['sha256']:
        raise pilot.PilotError(f'{PROMPTS} differs from the T024 v2 freeze', 'stop-check-prompts-changed')
    rule = frozen['rule']
    if (rule['pairs'], rule['alpha'], rule['margin'], rule['critical']) != (PAIRS, ALPHA, MARGIN, CRITICAL):
        raise pilot.PilotError('The decision rule in the code differs from the frozen one', 'stop-check-rule-changed')
    return record


# ----------------------------------------------------------------------------
# run and rehearsal
# ----------------------------------------------------------------------------
def run(home, run_id: str, *, root: Path = ROOT, environ: dict[str, str] | None = None) -> dict:
    if run_id != RUN_ID:
        raise pilot.PilotError(f'The T024 v2 run id is {RUN_ID!r}', 'pilot-run-id')
    gate_record = runner.check_run_gate(root, GATE, run_id)
    record = load_freeze(root)
    frozen = record['stopCheck']
    pilot_run.check_on_develop(root, [FREEZE, PROTOCOL, PROMPTS, *CODE,
                                      *(e['path'] for e in record['simulationRecords'])])
    if frozen.get('code') != {path: pilot_run.sha256_file(root / path) for path in CODE}:
        raise pilot.PilotError('The lever code differs from its frozen sha256', 'stop-check-code-changed')
    drift = runner.load_drift(root, GATE)
    with tempfile.TemporaryDirectory(prefix='spec090-stop-check-2-') as work:
        shipped = runner.build_pinned_plugin(frozen['pluginCommit'], Path(work), Path(work) / 'build-cache')
        if pilot.sha256((shipped / pilot.PACKAGED).read_bytes()) != frozen['packagedSha256']:
            raise pilot.PilotError('The shipped build does not carry the frozen packaged skill', 'skill-hash-mismatch')
        status = runner.run_lab_session(home, run_id, GATE, arms=lab_arms(shipped, frozen['packagedSha256']),
                                        prompt_file=PROMPTS, blocks=blocks(root), prompt_set=PROMPT_SET,
                                        config=pilot_run.lab_config(), model=drift.model, environ=environ)
    return dict(status, gateChecked=gate_record['protocolSha256'])


def rehearse(home, run_id: str, *, root: Path = ROOT, prompts: int | None = None,
             environ: dict[str, str] | None = None) -> dict:
    if not run_id.startswith(pilot_run.REHEARSAL):
        raise pilot.PilotError(f'A rehearsal run id starts with {pilot_run.REHEARSAL!r}', 'pilot-run-id')
    drift = runner.DriftProtocol.parse(drift_value(host_cli_version=pilot_run.FAKE_PINS[0],
                                                   model=pilot_run.FAKE_PINS[1]))
    return runner.run_lab_session(home, run_id, None, arms=lab_arms(Path('/nonexistent'), '0' * 64),
                                  prompt_file=PROMPTS, blocks=blocks(root, prompts), prompt_set=PROMPT_SET,
                                  config=pilot_run.lab_config(), model=drift.model, drift=drift, fake_hosts=True,
                                  environ=environ)


def expected_rollouts(root: Path = ROOT, record: dict | None = None) -> int:
    """Scored slots plus OD-20 anchors of one complete session schedule."""
    record = load_freeze(root) if record is None else record
    anchors = json.loads((root / runner.PROMPT_FILES['development']).read_text('utf-8'))['cases']
    return len(runner.schedule(runner.DriftProtocol.parse(record['drift']), list(ARM_IDS), blocks(root),
                               sorted(c['id'] for c in anchors), 'development'))


# ----------------------------------------------------------------------------
# report
# ----------------------------------------------------------------------------
def _mean(values: list) -> float | None:
    present = [v for v in values if v is not None]
    return round(sum(present) / len(present), 3) if present else None


def decide(rows: list[dict], *, complete: bool, pairs: int = PAIRS) -> dict:
    """The pre-registered pass rule on per-prompt rows (``protocol.md``): every check must hold."""
    unrecorded_stop = sum(r[STOP]['stopped'] and not r[STOP]['firstAttempt'] for r in rows)
    unstopped = sum(r[STOP]['firstAttempt'] and not r[STOP]['stopped'] for r in rows)
    audited = [r[FULL]['cut'] for r in rows if r[FULL]['firstAttempt']]
    b = sum(r[FULL]['valid'] and not r[STOP]['valid'] for r in rows)
    c = sum(r[STOP]['valid'] and not r[FULL]['valid'] for r in rows)
    low, high = interval(b, c, len(rows))
    checks = {'complete': complete and len(rows) == pairs,
              'stoppedAfterRecordedAttempt': unrecorded_stop == 0,
              'stopEffective': unstopped == 0 and any(r[STOP]['stopped'] for r in rows),
              'fullArmCutUnchanged': all(cut is not None and cut['fired'] and cut['firstAttemptEqual'] and cut['validEqual']
                                         for cut in audited),
              'equivalent': equivalent(b, c, len(rows))}
    return {'validFirstAttempt': {FULL: sum(r[FULL]['valid'] for r in rows),
                                  STOP: sum(r[STOP]['valid'] for r in rows), 'pairs': len(rows),
                                  'discordant': {'fullOnly': b, 'stopOnly': c},
                                  'difference': round((c - b) / len(rows), 4) if rows else None,
                                  'interval': [round(low, 4), round(high, 4)], 'margin': MARGIN,
                                  'critical': CRITICAL},
            'fullArmCutAudited': len(audited),
            'fullArmCutNotFired': sum(bool(cut) and not cut['fired'] for cut in audited), 'checks': checks, 'passed': all(checks.values())}


def report(home, run_id: str, *, root: Path = ROOT, record: dict | None = None, prompts: int | None = None,
           label: str = 'host-run') -> dict:
    """Rows per prompt from the run store, then ``decide``. Usage and duration per arm are reported, not tested."""
    record = load_freeze(root) if record is None else record
    prompt_ids = [c['id'] for c in load_prompts(root)['cases'][:prompts]]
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
    for prompt in prompt_ids:
        row = {'prompt': prompt}
        for arm in ARM_IDS:
            slot = runner.Slot(arm, prompt, 1)
            rollout_id = runner.lab_rollout_id('claude-code', slot)
            result = last.get(rollout_id) if slot.key in filled else None
            if result is not None and (result['label'] != label
                                       or meta.get(rollout_id, {}).get('protocolSha256') != record['protocolSha256']):
                raise pilot.PilotError(f'{rollout_id} was not recorded by this {label} run', 'pilot-store-mixed')
            entry = meta.get(rollout_id, {}) if result is not None else {}
            stopped = bool(entry.get('stoppedAfterFirstAttempt'))
            if arm == FULL and stopped:
                raise pilot.PilotError(f'{rollout_id}: the full arm was stopped', 'stop-check-arm-mixed')
            # A prompt where an arm made no analyze-work call counts as invalid for that arm (valid is False).
            row[arm] = {'valid': bool(filled.get(slot.key, {}).get('valid')),
                        'firstAttempt': bool(result and result['parsedAttempts']), 'stopped': stopped}
            if arm == FULL:
                row[arm]['cut'] = entry.get('firstAttemptCut')
            used = entry.get('usage') or {}
            usage[arm]['outputTokens'].append(used.get('outputTokens'))
            usage[arm]['inputTokens'].append(used.get('inputTokens'))
            usage[arm]['durationSeconds'].append(result['durationSeconds'] if result else None)
        rows.append(row)
    complete = verdict is None and all(slot.key in filled for slot in slots if not slot.anchor)
    decision = decide(rows, complete=complete, pairs=len(prompt_ids) if prompts is not None else PAIRS)
    return {'schema': REPORT_SCHEMA, 'specification': 'SPEC-090', 'task': 'T024', 'runId': run_id, 'label': label,
            'protocolSha256': record['protocolSha256'], 'driftVerdict': verdict, **decision,
            'stoppedRollouts': sum(r[STOP]['stopped'] for r in rows),
            'usageMeans': {arm: {k: _mean(v) for k, v in values.items()} for arm, values in usage.items()},
            'rows': rows, 'claim': 'A/A check of a measurement lever; supports no hypothesis',
            'executionAuthorization': False}


# ----------------------------------------------------------------------------
# CLI
# ----------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)
    fz = sub.add_parser('freeze', help='write the T024 v2 freeze for a PR to develop (no rollout)')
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
            print(f'T024 v2 freeze written: protocol sha256 {value["protocolSha256"]}; '
                  f'{expected_rollouts(ROOT, value)} rollouts per complete session. Commit {PROTOCOL} and {FREEZE}, '
                  'open a PR and merge it to develop. The owner yes line, after the merge:\n'
                  f'- YYYY-MM-DD SPEC-090 T024 run={RUN_ID} protocol={value["protocolSha256"]}')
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
