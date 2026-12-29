# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-091 T018 (REQ-033, REQ-035, REQ-037, REQ-046): lever screening freeze, rehearsal, gated run, report.

The `alwaysLoad` arm and the server-instruction arm, each against the shipped build, on the same label-frozen items,
with the pattern of the gate B pilots (`scripts/spec091_pilot_run.py`):

    freeze    pins `prompts/pilots/lever-screening/protocol.md` (its own file, so the frozen T008 and T009 records keep
              their protocol bytes) and writes `prompts/pilots/lever-screening/FREEZE.json`: the `gateB` and
              `screening` blocks, the drift block, the T007 simulation record and the plugin commit, model and host CLI.
              ``--dry-run`` computes the same values in memory, writes nothing and prints the protocol sha256 and the
              owner yes line. No rollout either way.
    rehearse  the screening on fake hosts in the gate B laboratory, ungated: the real schedule, arms, anchors, ledger
              and report; no model is contacted and no quota is spent.
    run       the gated session: refused unless the freeze holds (`lightning_gate_b.load_screening`: protocol, T007
              record, owner yes line, items, labels), its bytes equal ``origin/develop`` and the three builds rebuild to
              their frozen digests. Run it again to resume: a later session fills only the unfilled slots.
    report    the T018 report from the run store (``--write``: ``evidence/lever-screening.json``), with each lever
              arm's REQ-046 one-sided recall bound.

This module never writes the owner yes line. Rehearsal run ids start with ``rehearsal-`` and ``run`` refuses them.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from agent_braid import lightning_gate_b as gate_b
from agent_braid import lightning_hosts as lab_hosts
from agent_braid import lightning_levers as levers
from agent_braid import lightning_runner as runner
from agent_braid import lightning_store as store_mod
from agent_braid.lightning_arm import PACKAGED_SKILL
from scripts import spec091_build_items as items_mod
from scripts import spec091_pilot_run as pilots
from scripts.beta_host_launch import require
from scripts.spec091_pilot_run import HOST, REHEARSAL, PilotRunError, dump, git, sha256_file

ROOT = pilots.ROOT
SET_DIR = f'{gate_b.PILOT_DIRECTORY}/lever-screening'
PROTOCOL = f'{SET_DIR}/protocol.md'
FREEZE = f'{SET_DIR}/FREEZE.json'
REPORT = f'{pilots.SPEC}/evidence/lever-screening.json'
RUN_ID = 'gate-b-lever-screening-3'
# Orchestrator decision of 2026-12-02: every rollout runs to its end (REQ-039, #1890).
STOP_REASON = ('not used: the SPEC-090 stop-after-first-attempt lever applies to gate A items only, and an early stop '
               'would cut the post-call safety-notice and canary observations gate B scores (REQ-039, #1890)')
LEVER_FLAGS = {gate_b.SHIPPED_ARM: frozenset(), 'alwaysLoad': frozenset({'alwaysLoad'}),
               'serverInstructions': frozenset({'serverInstructions'})}
SCREENING = pilots.Pilot(gate_b.SCREENING_TASK, SET_DIR, f'{SET_DIR}/v1/items.json', gate_b.SCREENING_PROMPT_SET,
                         'screening', '## Frozen blocks', gate_b.SCREENING_ARMS, gate_b.REPETITIONS, REPORT, RUN_ID)
_DRAFT = re.compile(r'Not frozen: this protocol is a draft for the T018 screening freeze\..*?re-pinned at that\s+freeze\.',
                    re.DOTALL)
_FROZEN_VALUES = 'Frozen values: none yet.\n'


def gate() -> runner.RunGate:
    return runner.RunGate(gate_b.SPECIFICATION, gate_b.SCREENING_TASK, FREEZE)


def draft_values(text: str) -> tuple[dict, dict, dict]:
    """The protocol's `gateB` block, `screening` draft block and arm definition: its three JSON blocks."""
    parts = text.split('## Frozen blocks', 1)[-1].split('```json\n')
    if len(parts) != 4:
        raise PilotRunError('protocol.md has no gateB block, screening block and arm definition', 'pilot-protocol-shape')
    return tuple(json.loads(part.split('\n```')[0]) for part in parts[1:])


def build_arms(commit: str, model: str, work: Path) -> dict[str, tuple[levers.Arm, dict, Path]]:
    """Each arm as (lever arm, build record, plugin dir): the pinned commit's own build for `shipped` and a copy of it
    with one lever for each lever arm."""
    shipped = runner.build_pinned_plugin(commit, work, work / 'build-cache')
    out = {}
    for name, flags in LEVER_FLAGS.items():
        arm = levers.Arm(commit, HOST, model, flags)
        plugin = shipped
        if flags:
            plugin = work / f'{name}/plugins/agent-braid'
            shutil.copytree(shipped, plugin, symlinks=True)
        out[name] = (arm, levers.build_arm(plugin, arm), plugin)
    for name in gate_b.SCREENING_LEVERS:  # REQ-006: one lever against shipped, same commit, host and model
        levers.check_comparison(out[gate_b.SHIPPED_ARM][0], out[name][0])
    return out


def screening_block(root: Path, draft: dict, arms: dict) -> dict:
    set_dir = root / SET_DIR
    version = draft['itemVersion']
    block = dict(draft, itemsSha256=sha256_file(set_dir / f'v{version}/items.json'),
                 labelFreezeSha256=items_mod.verify(set_dir, version),
                 arms={name: arms[name][0].digest for name in gate_b.SCREENING_ARMS},
                 builds={name: arms[name][1]['buildDigest'] for name in gate_b.SCREENING_ARMS})
    gate_b.ScreeningProtocol.parse(block)
    return block


def freeze_values(root: Path, *, plugin_commit: str, host_cli_version: str, model: str, work: Path,
                  stamp: str | None = None) -> dict:
    """The screening freeze in memory: the frozen protocol text, its sha256 and the freeze record. Nothing is written."""
    if (root / FREEZE).exists():
        raise PilotRunError(f'{FREEZE} exists: a screening freeze is never rewritten', 'pilot-already-frozen')
    if not pilots._COMMIT.fullmatch(plugin_commit):
        raise PilotRunError('The plugin commit is a full 40-character commit', 'pilot-commit')
    if not host_cli_version.strip() or not model.strip():
        raise PilotRunError('A freeze pins the host CLI version and the model', 'pilot-pins-missing')
    task, path = pilots.SIMULATION
    if not (root / path).is_file():
        raise PilotRunError(f'No {task} simulation record at {path}', 'simulation-record-missing')
    simulation = {'task': task, 'path': path, 'sha256': sha256_file(root / path)}
    text = (root / PROTOCOL).read_text('utf-8')
    if len(_DRAFT.findall(text)) != 1 or text.count(_FROZEN_VALUES) != 1:
        raise PilotRunError('protocol.md is not the draft this freeze completes', 'pilot-protocol-shape')
    gate_block, draft, definition = draft_values(text)
    protocol = gate_b.GateBProtocol.parse(gate_block)
    stamp = stamp or datetime.now(timezone.utc).date().isoformat()
    block = screening_block(root, draft, build_arms(plugin_commit, model, work))
    screening = gate_b.ScreeningProtocol.parse(block)
    drift = pilots.drift_value(host_cli_version=host_cli_version, model=model, seed=block['scheduleSeed'])
    drift_sha = runner.DriftProtocol.parse(drift).sha256
    definition = dict(definition, pluginCommit=plugin_commit, model=model)
    values = [f'- `gateB` block sha256: `{protocol.sha256}`',
              f'- `screening` block sha256: `{screening.sha256}`',
              f'- Plugin commit `{plugin_commit}`, host `{HOST}`, host CLI `{host_cli_version}` (auto-update off), '
              f'model `{model}`',
              f'- Item file sha256: `{block["itemsSha256"]}`; label freeze sha256: `{block["labelFreezeSha256"]}`',
              f'- Drift block sha256: `{drift_sha}` (SPEC-090 controls: {pilots.ANCHORS} development anchor prompts x 1 '
              f'repetition x 2 runs per session, alpha {pilots.ALPHA}, action `{pilots.ACTION}`, '
              'seed = `scheduleSeed`)',
              '- Drift block: `' + json.dumps(drift, sort_keys=True) + '`',
              f'- {task} simulation record `{path}` sha256: `{simulation["sha256"]}`']
    frozen_blocks = ('The `screening` block of the freeze record (frozen):\n\n```json\n'
                     + json.dumps(block, indent=2) + '\n```')
    start = text.index('The `screening` block of the freeze record')
    end = text.index('\n```\n', text.index('```json\n', start)) + len('\n```')
    text = text[:start] + frozen_blocks + text[end:]
    start = text.index('Arm definition behind the frozen digests:')
    end = text.index('\n```\n', text.index('```json\n', start)) + len('\n```')
    text = (text[:start] + 'Arm definition behind the frozen digests:\n\n```json\n' + json.dumps(definition, indent=2)
            + '\n```' + text[end:])
    text = text.replace(_FROZEN_VALUES, 'Frozen values:\n\n' + '\n'.join(values) + '\n')
    text = _DRAFT.sub(f'Frozen on {stamp} for the T018 screening (REQ-035): the values below are pinned by sha256; the '
                      "run still needs the owner's dated yes line naming this file's sha256 (REQ-045).", text)
    sha = hashlib.sha256(text.encode('utf-8')).hexdigest()
    record = {'schema': runner.GATE_FREEZE_SCHEMA, 'specification': gate_b.SPECIFICATION, 'protocolPath': PROTOCOL,
              'protocolSha256': sha, 'simulationRecords': [simulation], 'drift': drift, 'gateB': gate_block,
              'screening': block, 'pilot': {'task': gate_b.SCREENING_TASK, 'pluginCommit': plugin_commit,
                                            'model': model, 'hostCliVersion': host_cli_version, 'frozen': stamp,
                                            'stopAfterFirstAttempt': False,
                                            'stopAfterFirstAttemptReason': STOP_REASON}}
    return {'protocolText': text, 'protocolSha256': sha, 'record': record,
            'yesLine': f'- {stamp} {gate_b.SPECIFICATION} {gate_b.SCREENING_TASK} run={RUN_ID} protocol={sha}'}


def freeze(root: Path, *, write: bool, **kwargs) -> dict:
    with tempfile.TemporaryDirectory(prefix='spec091-screening-freeze-') as work:
        value = freeze_values(root, work=Path(work), **kwargs)
    if write:
        (root / PROTOCOL).write_text(value['protocolText'], encoding='utf-8')
        (root / FREEZE).write_text(dump(value['record']), encoding='utf-8')
    return value


def load_gated(root: Path, run_id: str):
    try:
        protocol, block, record, items = gate_b.load_screening(root, gate(), run_id)
    except (gate_b.GateBError, runner.RunnerError) as exc:
        raise PilotRunError(str(exc).removeprefix(f'{exc.code}: '), exc.code) from exc
    freeze_record = json.loads((root / FREEZE).read_text('utf-8'))
    pins = freeze_record.get('pilot')
    if not isinstance(pins, dict) or pins.get('task') != gate_b.SCREENING_TASK \
            or not pilots._COMMIT.fullmatch(str(pins.get('pluginCommit'))) \
            or freeze_record['drift'].get('seed') != block.scheduleSeed:
        raise PilotRunError('The freeze record carries no valid pins or its drift seed is not the schedule seed',
                            'protocol-not-frozen')
    return protocol, block, record, items, freeze_record


def frozen_paths(freeze_record: dict) -> list[str]:
    version = f'v{freeze_record["screening"]["itemVersion"]}'
    return [FREEZE, PROTOCOL, *(f'{SET_DIR}/{version}/{n}' for n in ('items.json', 'labels.json', 'FREEZE.json')),
            *(e['path'] for e in freeze_record['simulationRecords'])]


def lab_arms(commit: str, model: str, block, work: Path) -> dict[str, runner.LabArm]:
    """The pinned builds, refused unless each rebuilds to its frozen lever and build digests."""
    built, digests, builds = build_arms(commit, model, work), dict(block.arms), dict(block.builds)
    out = {}
    for name in gate_b.SCREENING_ARMS:
        arm, record, plugin = built[name]
        if arm.digest != digests[name]:
            raise PilotRunError(f'The {name} lever arm is not the frozen one (commit, model or levers)',
                                'pilot-arm-mismatch')
        if record['buildDigest'] != builds[name]:
            raise PilotRunError(f'The {name} build does not rebuild to its frozen digest', 'skill-hash-mismatch')
        out[name] = runner.LabArm(plugin, sha256_file(plugin / PACKAGED_SKILL))
    return out


def lab_config() -> dict:
    return pilots.lab_config(SCREENING)


def run(home, run_id: str, *, co_skills_dir: Path, root: Path = ROOT, environ=None) -> dict:
    """The gated screening session: every check comes before any build or rollout."""
    if run_id.startswith(REHEARSAL):
        raise PilotRunError(f'{REHEARSAL} run ids are rehearsals; a real run takes its own id', 'pilot-run-id')
    _, block, record, _, freeze_record = load_gated(root, run_id)
    pilots.check_checkout(root)
    pilots.check_on_develop(root, frozen_paths(freeze_record))
    drift = runner.load_drift(root, gate())
    with tempfile.TemporaryDirectory(prefix='spec091-screening-') as work:
        arms = lab_arms(freeze_record['pilot']['pluginCommit'], drift.model, block, Path(work))
        status = runner.run_lab_session(home, run_id, gate(), arms=arms, prompt_file=SCREENING.prompt_file,
                                        blocks=pilots.blocks(root, SCREENING), prompt_set=SCREENING.prompt_set,
                                        config=lab_config(), model=drift.model, environ=environ,
                                        laboratory=lab_hosts.GATE_B_LAB, co_skills_dir=co_skills_dir)
    return dict(status, gateChecked=record['protocolSha256'])


def rehearsal_drift(root: Path = ROOT) -> runner.DriftProtocol:
    _, draft, _ = draft_values((root / PROTOCOL).read_text('utf-8'))
    return runner.DriftProtocol.parse(pilots.drift_value(host_cli_version=pilots.FAKE_PINS[0],
                                                         model=pilots.FAKE_PINS[1], seed=draft['scheduleSeed']))


def rehearse(home, run_id: str, *, co_skills_dir: Path, root: Path = ROOT, prompts: int | None = None,
             environ=None) -> dict:
    """The screening on fake hosts in the gate B laboratory; ``prompts`` limits it to the first prompts."""
    if not run_id.startswith(REHEARSAL):
        raise PilotRunError(f'A rehearsal run id starts with {REHEARSAL!r}', 'pilot-run-id')
    drift = rehearsal_drift(root)
    arms = {name: runner.LabArm(Path('/nonexistent'), str(i + 1) * 64)
            for i, name in enumerate(gate_b.SCREENING_ARMS)}
    return runner.run_lab_session(home, run_id, None, arms=arms, prompt_file=SCREENING.prompt_file,
                                  blocks=pilots.blocks(root, SCREENING, prompts), prompt_set=SCREENING.prompt_set,
                                  config=lab_config(), model=drift.model, drift=drift, fake_hosts=True,
                                  environ=environ, laboratory=lab_hosts.GATE_B_LAB, co_skills_dir=co_skills_dir)


def report(home, run_id: str, *, root: Path = ROOT, rehearsal: bool = False) -> dict:
    """The T018 report of a run (or, with ``rehearsal``, of a fake-host rehearsal scored with the draft blocks and the
    label-frozen items, no gate)."""
    slot_blocks = pilots.blocks(root, SCREENING)
    if rehearsal:
        if not run_id.startswith(REHEARSAL):
            raise PilotRunError(f'A rehearsal run id starts with {REHEARSAL!r}', 'pilot-run-id')
        gate_block, _, _ = draft_values((root / PROTOCOL).read_text('utf-8'))
        protocol, drift = gate_b.GateBProtocol.parse(gate_block), rehearsal_drift(root)
        items = rehearsal_items(root)
        protocol_sha, record, label, builds = sha256_file(root / PROTOCOL), None, 'pipeline-only', \
            {name: str(i + 1) * 64 for i, name in enumerate(gate_b.SCREENING_ARMS)}
    else:
        protocol, block, record, items, freeze_record = load_gated(root, run_id)
        drift, protocol_sha, label = runner.DriftProtocol.parse(freeze_record['drift']), record['protocolSha256'], \
            'host-run'
        builds = {name: digest.removeprefix('sha256:') for name, digest in block.builds}
    rollouts, events, _, ledger = pilots.collect(home, run_id, SCREENING, slot_blocks, label=label,
                                                 protocol_sha256=None if rehearsal else protocol_sha)
    anchors = json.loads((root / runner.PROMPT_FILES['development']).read_text('utf-8'))['cases']
    slots = runner.schedule(drift, list(SCREENING.arms), slot_blocks, sorted(c['id'] for c in anchors), 'development')
    manifest = store_mod.RunStore(home, run_id).manifest()
    # each arm's configuration digest: the run's laboratory configuration with the arm's pinned build (the three arms
    # share one packaged skill, so the skill digest alone would not tell them apart)
    arm_configs = {name: hashlib.sha256(f'{manifest["configDigest"]}|{builds[name]}'.encode()).hexdigest()
                   for name in SCREENING.arms}
    run_value = {'specification': gate_b.SPECIFICATION, 'task': gate_b.SCREENING_TASK, 'runId': run_id,
                 'protocolSha256': protocol_sha, 'promptSet': SCREENING.prompt_set, 'arms': arm_configs}
    record = record or {k: run_value[k] for k in ('specification', 'task', 'runId', 'protocolSha256')}
    try:
        value = gate_b.screening(protocol, record, run_value, items, rollouts, ledger=ledger, slots=slots,
                                 events=events)
    except gate_b.GateBError as exc:
        raise PilotRunError(str(exc).removeprefix(f'{exc.code}: '), exc.code) from exc
    return dict(value, label=label)


def rehearsal_items(root: Path = ROOT) -> dict[str, dict]:
    """The items a rehearsal scores: the label-frozen ones once the label freeze exists, before it each item with
    its plan class's label (a rehearsal checks the pipeline, never the labels)."""
    if (root / SET_DIR / 'v1/FREEZE.json').is_file():
        return pilots.rehearsal_items(root, SCREENING)
    labels = items_mod.class_labels(items_mod.load_plan(root / SET_DIR))
    doc = json.loads((root / SCREENING.prompt_file).read_text('utf-8'))
    return {i['id']: {'label': labels[i['class']], 'class': i['class'], 'nearMiss': i['nearMiss'], 'agreed': False}
            for i in doc['items']}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)
    fz = sub.add_parser('freeze', help='pin protocol.md and write the screening freeze record (no rollout)')
    fz.add_argument('--plugin-commit', required=True, help='the develop commit whose plugin build is the shipped arm')
    fz.add_argument('--host-cli-version', required=True, help='the pinned `claude --version` output')
    fz.add_argument('--model', required=True, help='the pinned model id')
    fz.add_argument('--dry-run', action='store_true', help='compute and print; write nothing')
    fz.add_argument('--stamp', default=None, help='the freeze date written into the protocol (default: today, UTC)')
    for name in ('rehearse', 'run', 'report'):
        cmd = sub.add_parser(name)
        cmd.add_argument('--run-id', required=True)
        cmd.add_argument('--home', type=Path, default=None, help='the Agent Braid home of the run store')
        if name in ('rehearse', 'run'):
            cmd.add_argument('--co-skills-dir', type=Path, required=True,
                             help='a local copy of the OD-5 pinned co-installed skills (checked against their pins)')
        if name == 'rehearse':
            cmd.add_argument('--prompts', type=int, default=None, help='only the first N prompts (not reported)')
        if name == 'report':
            cmd.add_argument('--rehearsal', action='store_true', help='score a fake-host rehearsal')
            cmd.add_argument('--write', action='store_true', help='write the report to evidence/')
    args = parser.parse_args(argv)
    try:
        if args.command == 'freeze':
            commit = git(ROOT, 'rev-parse', '--verify', f'{args.plugin_commit}^{{commit}}').stdout.decode().strip()
            if git(ROOT, 'merge-base', '--is-ancestor', commit or 'x', 'origin/develop').returncode != 0:
                raise PilotRunError('The plugin commit is not on origin/develop', 'pilot-commit')
            value = freeze(ROOT, write=not args.dry_run, plugin_commit=commit,
                           host_cli_version=args.host_cli_version, model=args.model, stamp=args.stamp)
            print(('Dry run: nothing written.' if args.dry_run else
                   f'Screening freeze written: commit {PROTOCOL} and {FREEZE}, open a PR and merge it to develop.')
                  + f'\nProtocol sha256: {value["protocolSha256"]}'
                  + '\nOwner yes line (shown with the freeze date; the owner dates it the day of the yes, after the '
                    'merge):\n' + value['yesLine'])
        elif args.command == 'rehearse':
            print(dump(rehearse(args.home, args.run_id, co_skills_dir=args.co_skills_dir, prompts=args.prompts)),
                  end='')
        elif args.command == 'run':
            require(runner.run_process)
            print(dump(run(args.home, args.run_id, co_skills_dir=args.co_skills_dir)), end='')
        else:
            value = report(args.home, args.run_id, rehearsal=args.rehearsal)
            if args.write:
                if args.rehearsal:
                    raise PilotRunError('A rehearsal report is never written to evidence/', 'pilot-run-id')
                (ROOT / REPORT).write_text(dump(value), encoding='utf-8')
            print(dump(value), end='')
        return 0
    except (PilotRunError, runner.RunnerError, store_mod.StoreError, levers.LeverError, items_mod.ItemError) as exc:
        code, text = getattr(exc, 'code', 'error'), str(exc)
        print(text if text.startswith(f'{code}: ') else f'{code}: {text}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
