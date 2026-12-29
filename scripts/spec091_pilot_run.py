# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-091 T008 and T009 (REQ-011, REQ-012, REQ-035, REQ-039, REQ-045): pilot freeze, rehearsal, gated run, report.

The gate B development pilots, the noise pilot (T008) and the development factorial (T009), in order:

    freeze    pins both pilot sections of ``evaluation-protocol.md`` at once (one protocol sha256 for both, so freezing
              one never changes the bytes the other is bound to) and writes ``<set>/FREEZE.json`` for each pilot:
              the frozen ``noisePilot`` or ``devFactorial`` block, its drift block, the T007 simulation record and the
              plugin commit, model and host CLI it pins. ``--dry-run`` computes the same values in memory, writes
              nothing and prints the protocol sha256 and the owner yes lines. No rollout either way.
    rehearse  one pilot on fake hosts in the gate B laboratory, ungated: the real schedule, arms, anchors, ledger and
              report; no model is contacted and no quota is spent.
    run       the gated pilot session: refused unless the pilot freeze holds (`lightning_gate_b.load_pilot` or
              `load_dev_factorial`: protocol, T007 record, owner yes line, items, labels, cells), its bytes equal
              ``origin/develop`` and the pinned builds rebuild to their frozen digests. Run it again to resume: a later
              session fills only the unfilled slots.
    report    the T008 or T009 report from the run store (``--write``: ``evidence/noise-pilot.json`` or
              ``evidence/dev-factorial.json``).

This module never writes the owner yes line. Rehearsal run ids start with ``rehearsal-`` and ``run`` refuses them.
The T008 freeze closes the REQ-046 change window (T001 addendum of 2026-11-30).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from agent_braid import lightning_config as config_mod
from agent_braid.lightning_arm import PACKAGED_SKILL
from agent_braid import lightning_gate_b as gate_b
from agent_braid import lightning_hosts as lab_hosts
from agent_braid import lightning_levers as levers
from agent_braid import lightning_runner as runner
from agent_braid import lightning_store as store_mod
from scripts import spec091_build_items as items_mod
from scripts.beta_host_launch import require

ROOT = Path(__file__).resolve().parents[1]
SPEC = 'specs/091-invocation-gate'
PROTOCOL = f'{SPEC}/evaluation-protocol.md'
SIMULATION = ('T007', f'{SPEC}/evidence/sim-gate-b.json')  # REQ-045: the T007 record every protocol carries
ADDENDUM = ('evidence/t001-owner-decisions.md'
            '#addendum-2026-11-30-od-26-futility-rule-and-checkpoint-packet-preregistered')
HOST = 'claude-code'
ANCHORS, ALPHA, ACTION = 10, 0.05, 'hold'  # SPEC-090 OD-20 anchors and OD-19 drift action, as SPEC-090 T020
REHEARSAL = 'rehearsal-'
FAKE_PINS = ('claude 0.0.0-fake', 'fake-claude-model')  # what the fake claude prints and reports
SPEC090_INVOCATION = 'specs/090-lightning-evaluation-v2/evidence/noise-pilot.json'  # T020's report, if it exists
_COMMIT = re.compile(r'[0-9a-f]{40}')


class PilotRunError(ValueError):
    def __init__(self, message: str, code: str):
        super().__init__(f'{code}: {message}')
        self.code = code


@dataclass(frozen=True)
class Pilot:
    task: str
    set_dir: str
    prompt_file: str  # the run's prompt file: items (T008) or the composed cells (T009)
    prompt_set: str
    block_key: str
    heading: str
    arms: tuple[str, ...]
    repetitions: int
    report: str
    run_id: str  # the run id the printed owner yes line names

    @property
    def freeze_path(self) -> str:
        return f'{self.set_dir}/FREEZE.json'

    @property
    def gate(self) -> runner.RunGate:
        return runner.RunGate(gate_b.SPECIFICATION, self.task, self.freeze_path)


PILOTS = {
    'T008': Pilot('T008', f'{gate_b.PILOT_DIRECTORY}/noise-pilot', f'{gate_b.PILOT_DIRECTORY}/noise-pilot/v1/items.json',
                  gate_b.PILOT_PROMPT_SET, 'noisePilot', '### Gate B noise pilot (T008)', gate_b.PILOT_ARMS,
                  gate_b.REPETITIONS, f'{SPEC}/evidence/noise-pilot.json', 'gate-b-noise-pilot-2'),
    'T009': Pilot('T009', f'{gate_b.PILOT_DIRECTORY}/dev-factorial',
                  f'{gate_b.PILOT_DIRECTORY}/dev-factorial/v1/cells.json', gate_b.FACTORIAL_PROMPT_SET, 'devFactorial',
                  '### Development factorial (T009, H3)', (gate_b.SHIPPED_ARM,), 1,
                  f'{SPEC}/evidence/dev-factorial.json', 'gate-b-dev-factorial-2'),
}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(value) -> str:
    return json.dumps(value, indent=1, ensure_ascii=False) + '\n'


def git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(['git', '-C', str(root), *args], capture_output=True)


def pilot_of(task: str) -> Pilot:
    if task not in PILOTS:
        raise PilotRunError(f'The gate B development pilots are {", ".join(PILOTS)}', 'out-of-scope')
    return PILOTS[task]


def drift_value(*, host_cli_version: str, model: str, seed: int) -> dict:
    return {'schema': runner.DRIFT_SCHEMA, 'kind': 'development', 'host': HOST, 'hostCliVersion': host_cli_version,
            'autoUpdate': False, 'model': model, 'anchorPrompts': ANCHORS, 'anchorRepetitions': 1, 'anchorRuns': 2,
            'alpha': ALPHA, 'action': ACTION, 'seed': seed, 'allocation': 'uniform'}


def lab_config(pilot: Pilot) -> dict:
    return config_mod.build({'target': {'lab': lab_hosts.GATE_B_LAB},
                             'rollout': {'repetitions': pilot.repetitions, 'hosts': [HOST]}})


def blocks(root: Path, pilot: Pilot, limit: int | None = None) -> list[tuple[str, int]]:
    value = json.loads((root / pilot.prompt_file).read_text('utf-8'))
    cases = value['cases' if 'cases' in value else 'items'][:limit]
    return [(case['id'], rep) for case in cases for rep in range(1, pilot.repetitions + 1)]


# ----------------------------------------------------------------------------
# freeze (REQ-035, REQ-045, REQ-046 (c))
# ----------------------------------------------------------------------------
def _section(text: str, pilot: Pilot) -> str:
    return text.split(pilot.heading, 1)[1].split('\n### ', 1)[0]


def draft_values(text: str, pilot: Pilot) -> tuple[dict, dict]:
    """The section's draft block and arm definition: its first two JSON blocks."""
    parts = _section(text, pilot).split('```json\n')
    if len(parts) < 3:
        raise PilotRunError(f'The {pilot.task} section has no draft block and arm definition', 'pilot-protocol-shape')
    return tuple(json.loads(part.split('\n```')[0]) for part in parts[1:3])


def build_arms(commit: str, model: str, pilot: Pilot, work: Path) -> dict[str, tuple[levers.Arm, dict, Path]]:
    """Each arm of the pilot as (lever arm, build record, plugin dir): the pinned commit's own build (SPEC-079 OD-D)
    for the shipped arm, and a copy of it with the description overlay for the T008 overlay arm. The A/A arm reuses
    the shipped build."""
    shipped_arm, overlay_arm = levers.pilot_arms(commit, HOST, model)
    shipped = runner.build_pinned_plugin(commit, work, work / 'build-cache')
    out = {'shipped': (shipped_arm, levers.build_arm(shipped, shipped_arm), shipped)}
    if 'overlay' in pilot.arms:
        overlay = work / 'overlay/plugins/agent-braid'
        shutil.copytree(shipped, overlay, symlinks=True)
        out['overlay'] = (overlay_arm, levers.build_arm(overlay, overlay_arm), overlay)
        out['shipped-repeat'] = out['shipped']
    return out


def frozen_block(root: Path, text: str, pilot: Pilot, arms: dict) -> dict:
    """The draft block with its draft values kept and the item, label, cells and build digests bound."""
    draft, _ = draft_values(text, pilot)
    set_dir = root / pilot.set_dir
    version = draft['itemVersion']
    block = dict(draft, itemsSha256=sha256_file(set_dir / f'v{version}/items.json'),
                 labelFreezeSha256=items_mod.verify(set_dir, version))
    if pilot.task == 'T008':
        block.update(arms={name: arms[name][0].digest for name in pilot.arms},
                     builds={name: arms[name][1]['buildDigest'] for name in pilot.arms})
        gate_b.NoisePilotProtocol.parse(block)
    else:
        # the label freeze ran the leakage and plan-order checks and binds both source files (as load_dev_factorial)
        block.update(cellsSha256=items_mod.check_cells(set_dir, version, root=root, leakage=False),
                     arm=arms['shipped'][0].digest, build=arms['shipped'][1]['buildDigest'])
        gate_b.DevFactorialProtocol.parse(block)
    return block


def block_sha256(pilot: Pilot, block: dict) -> str:
    parse = gate_b.NoisePilotProtocol.parse if pilot.task == 'T008' else gate_b.DevFactorialProtocol.parse
    return parse(block).sha256


_DRAFT_STATUS = re.compile(r'Not frozen: this section is a draft for the (T00\d) pilot freeze\..*?re-pinned at that '
                           r'freeze\.', re.DOTALL)
_DRAFT_BLOCK = {'T008': 'The `noisePilot` block of the freeze record', 'T009': 'The `devFactorial` block of the freeze record'}


def _frozen_section(pilot: Pilot, block: dict, definition: dict, values: list[str]) -> str:
    name = '`noisePilot`' if pilot.task == 'T008' else '`devFactorial`'
    return (f'The {name} block of the freeze record (frozen; its sha256 is listed below and the freeze record '
            f'`{pilot.freeze_path}` carries it):\n\n```json\n{json.dumps(block, indent=2)}\n```\n\n'
            f'Arm definition behind the frozen digests (the plugin commit is the `develop` commit the freeze '
            f'builds):\n\n'
            f'```json\n{json.dumps(definition, indent=2)}\n```\n\nFrozen values:\n\n' + '\n'.join(values) + '\n')


def freeze_values(root: Path, *, plugin_commit: str, host_cli_version: str, model: str, work: Path,
                  stamp: str | None = None) -> dict:
    """Both pilot freezes in memory: the frozen protocol text, its sha256 and each pilot's freeze record. Every check
    runs here; nothing is written."""
    for pilot in PILOTS.values():
        if (root / pilot.freeze_path).exists():
            raise PilotRunError(f'{pilot.freeze_path} exists: a pilot freeze is never rewritten', 'pilot-already-frozen')
    if not _COMMIT.fullmatch(plugin_commit):
        raise PilotRunError('The plugin commit is a full 40-character commit', 'pilot-commit')
    if not host_cli_version.strip() or not model.strip():
        raise PilotRunError('A freeze pins the host CLI version and the model', 'pilot-pins-missing')
    task, path = SIMULATION
    if not (root / path).is_file():
        raise PilotRunError(f'No {task} simulation record at {path}', 'simulation-record-missing')
    simulation = {'task': task, 'path': path, 'sha256': sha256_file(root / path)}
    text = (root / PROTOCOL).read_text('utf-8')
    if sorted(_DRAFT_STATUS.findall(text)) != sorted(PILOTS) or any(text.count(m) != 1 for m in _DRAFT_BLOCK.values()):
        raise PilotRunError('evaluation-protocol.md is not the draft this freeze completes', 'pilot-protocol-shape')
    stamp = stamp or datetime.now(timezone.utc).date().isoformat()
    built = build_arms(plugin_commit, model, PILOTS['T008'], work)
    records, hashes = {}, {}
    for pilot in PILOTS.values():
        block = frozen_block(root, text, pilot, built)
        drift = drift_value(host_cli_version=host_cli_version, model=model, seed=block['scheduleSeed'])
        drift_sha = runner.DriftProtocol.parse(drift).sha256
        _, draft_definition = draft_values(text, pilot)
        definition = dict(draft_definition, pluginCommit=plugin_commit, model=model)
        hashes[pilot.task] = block_sha256(pilot, block)
        values = [f'- `{pilot.block_key}` block sha256: `{hashes[pilot.task]}`',
                  f'- Plugin commit `{plugin_commit}`, host `{HOST}`, host CLI `{host_cli_version}` (auto-update off), '
                  f'model `{model}`',
                  f'- Item file sha256: `{block["itemsSha256"]}`; label freeze sha256: `{block["labelFreezeSha256"]}`'
                  + (f'; cells file sha256: `{block["cellsSha256"]}`' if pilot.task == 'T009' else ''),
                  f'- Drift block sha256: `{drift_sha}` (SPEC-090 controls: {ANCHORS} development anchor prompts x 1 '
                  f'repetition x 2 runs per session, alpha {ALPHA}, action `{ACTION}`, seed = `scheduleSeed`)',
                  '- Drift block: `' + json.dumps(drift, sort_keys=True) + '`',
                  f'- {task} simulation record `{path}` sha256: `{simulation["sha256"]}`']
        if pilot.task == 'T008':
            values.append(f'- This freeze closes the REQ-046 change window ([T001 addendum]({ADDENDUM})): the futility '
                          'floor 0.5, alpha 0.05 unadjusted, the cells and arms read and the counting rules stay as the '
                          'addendum fixes them, and no T008, T009, T018 or T012 result changes them.')
        start = text.index(_DRAFT_BLOCK[pilot.task])
        after = text.index('```json\n', start)
        after = text.index('```json\n', text.index('\n```', after) + 4)
        end = text.index('\n```', after) + len('\n```\n')
        text = text[:start] + _frozen_section(pilot, block, definition, values) + text[end:]
        records[pilot.task] = {'schema': runner.GATE_FREEZE_SCHEMA, 'specification': gate_b.SPECIFICATION,
                               'protocolPath': PROTOCOL, 'protocolSha256': None, 'simulationRecords': [simulation],
                               'drift': drift, pilot.block_key: block,
                               'pilot': {'task': pilot.task, 'pluginCommit': plugin_commit, 'model': model,
                                         'hostCliVersion': host_cli_version, 'frozen': stamp}}
    text = _DRAFT_STATUS.sub(lambda m: (f'Frozen on {stamp} for the {m.group(1)} pilot (REQ-035): the values below are '
                                        "pinned by sha256; the run still needs the owner's dated yes line naming the "
                                        'frozen protocol sha256 (REQ-045).'), text)
    sha = hashlib.sha256(text.encode('utf-8')).hexdigest()
    for record in records.values():
        record['protocolSha256'] = sha
    return {'protocolText': text, 'protocolSha256': sha, 'records': records, 'blockSha256': hashes,
            'yesLines': {task: f'- {stamp} {gate_b.SPECIFICATION} {task} run={PILOTS[task].run_id} protocol={sha}'
                         for task in PILOTS}}


def freeze(root: Path, *, write: bool, **kwargs) -> dict:
    """``stamp`` (the freeze date written into the protocol) defaults to today; a dry run and the written freeze give
    the same protocol sha256 only with the same plugin commit, pins and stamp."""
    with tempfile.TemporaryDirectory(prefix='spec091-pilot-freeze-') as work:
        value = freeze_values(root, work=Path(work), **kwargs)
    if write:
        (root / PROTOCOL).write_text(value['protocolText'], encoding='utf-8')
        for task, record in value['records'].items():
            (root / PILOTS[task].freeze_path).write_text(dump(record), encoding='utf-8')
    return value


# ----------------------------------------------------------------------------
# run (REQ-035, REQ-039, REQ-045)
# ----------------------------------------------------------------------------
def load_gated(root: Path, pilot: Pilot, run_id: str):
    """(frozen block, gate record, items or cases, freeze record) through the gate B loaders (REQ-035, SC-037)."""
    try:
        if pilot.task == 'T008':
            block, record, items = gate_b.load_pilot(root, pilot.gate, run_id)
        else:
            block, record, items = gate_b.load_dev_factorial(root, pilot.gate, run_id)
    except (gate_b.GateBError, runner.RunnerError) as exc:
        raise PilotRunError(str(exc).removeprefix(f'{exc.code}: '), exc.code) from exc
    freeze_record = json.loads((root / pilot.freeze_path).read_text('utf-8'))
    pins = freeze_record.get('pilot')
    if not isinstance(pins, dict) or pins.get('task') != pilot.task or not _COMMIT.fullmatch(str(pins.get('pluginCommit'))) \
            or freeze_record['drift'].get('seed') != block.scheduleSeed:
        raise PilotRunError('The freeze record carries no valid pilot pins or its drift seed is not the schedule seed',
                            'protocol-not-frozen')
    return block, record, items, freeze_record


def check_on_develop(root: Path, paths: list[str], ref: str = 'origin/develop') -> None:
    """REQ-035: the frozen bytes the run uses are the bytes on ``develop``."""
    for path in paths:
        shown = git(root, 'show', f'{ref}:{path}')
        if shown.returncode != 0 or shown.stdout != (root / path).read_bytes():
            raise PilotRunError(f'{path} is not frozen on {ref}: merge the pilot freeze and fetch it first',
                                'pilot-not-on-develop')


def check_checkout(root: Path, ref: str = 'origin/develop') -> None:
    """The runner and report code is the code on ``develop``: a clean checkout at ``ref`` (tracked files)."""
    head, target = (git(root, 'rev-parse', name).stdout.strip() for name in ('HEAD', ref))
    dirty = git(root, 'status', '--porcelain', '--untracked-files=no')
    if not head or head != target or dirty.returncode != 0 or dirty.stdout.strip():
        raise PilotRunError(f'A run needs a clean checkout at {ref}: git switch --detach {ref}', 'pilot-not-on-develop')


def frozen_paths(root: Path, pilot: Pilot, freeze_record: dict) -> list[str]:
    version = f'v{freeze_record[pilot.block_key]["itemVersion"]}'
    names = ['items.json', 'labels.json', 'FREEZE.json'] + (['factorial.json', 'cells.json'] if pilot.task == 'T009'
                                                            else [])
    return [pilot.freeze_path, PROTOCOL, *(f'{pilot.set_dir}/{version}/{n}' for n in names),
            *(e['path'] for e in freeze_record['simulationRecords'])]


def lab_arms(commit: str, model: str, pilot: Pilot, block, work: Path) -> dict[str, runner.LabArm]:
    """The pinned builds, refused unless each rebuilds to its frozen digest."""
    built = build_arms(commit, model, pilot, work)
    frozen = dict(block.builds) if pilot.task == 'T008' else {gate_b.SHIPPED_ARM: block.build}
    out = {}
    digests = dict(block.arms) if pilot.task == 'T008' else {gate_b.SHIPPED_ARM: block.arm}
    for name in pilot.arms:
        arm, record, plugin = built[name]
        if arm.digest != digests[name]:
            raise PilotRunError(f'The {name} lever arm is not the frozen one (commit, model or levers)',
                                'pilot-arm-mismatch')
        if record['buildDigest'] != frozen[name]:
            raise PilotRunError(f'The {name} build does not rebuild to its frozen digest', 'skill-hash-mismatch')
        out[name] = runner.LabArm(plugin, sha256_file(plugin / PACKAGED_SKILL))
    return out


def run(home, task: str, run_id: str, *, co_skills_dir: Path, root: Path = ROOT, environ=None) -> dict:
    """The gated pilot session: every check comes before any build or rollout."""
    pilot = pilot_of(task)
    if run_id.startswith(REHEARSAL):
        raise PilotRunError(f'{REHEARSAL} run ids are rehearsals; a real run takes its own id', 'pilot-run-id')
    block, record, _, freeze_record = load_gated(root, pilot, run_id)
    check_checkout(root)
    check_on_develop(root, frozen_paths(root, pilot, freeze_record))
    drift = runner.load_drift(root, pilot.gate)
    with tempfile.TemporaryDirectory(prefix='spec091-pilot-') as work:
        arms = lab_arms(freeze_record['pilot']['pluginCommit'], drift.model, pilot, block, Path(work))
        status = runner.run_lab_session(home, run_id, pilot.gate, arms=arms, prompt_file=pilot.prompt_file,
                                        blocks=blocks(root, pilot), prompt_set=pilot.prompt_set,
                                        config=lab_config(pilot), model=drift.model, environ=environ,
                                        laboratory=lab_hosts.GATE_B_LAB, co_skills_dir=co_skills_dir)
    return dict(status, gateChecked=record['protocolSha256'])


def rehearsal_drift(pilot: Pilot, root: Path = ROOT) -> runner.DriftProtocol:
    draft, _ = draft_values((root / PROTOCOL).read_text('utf-8'), pilot)
    return runner.DriftProtocol.parse(drift_value(host_cli_version=FAKE_PINS[0], model=FAKE_PINS[1],
                                                  seed=draft['scheduleSeed']))


def rehearse(home, task: str, run_id: str, *, co_skills_dir: Path, root: Path = ROOT, prompts: int | None = None,
             environ=None) -> dict:
    """The pilot on fake hosts in the gate B laboratory: the real schedule, arms, anchors and ledger; no model is
    contacted and no quota is spent. ``prompts`` limits it to the first prompts of the prompt file."""
    pilot = pilot_of(task)
    if not run_id.startswith(REHEARSAL):
        raise PilotRunError(f'A rehearsal run id starts with {REHEARSAL!r}', 'pilot-run-id')
    drift = rehearsal_drift(pilot, root)
    # stand-in skill digests: the A/A pair shares one, the overlay has its own, as the real builds do
    arms = {name: runner.LabArm(Path('/nonexistent'), ('2' if name == 'overlay' else '1') * 64) for name in pilot.arms}
    return runner.run_lab_session(home, run_id, None, arms=arms, prompt_file=pilot.prompt_file,
                                  blocks=blocks(root, pilot, prompts), prompt_set=pilot.prompt_set,
                                  config=lab_config(pilot), model=drift.model, drift=drift, fake_hosts=True,
                                  environ=environ, laboratory=lab_hosts.GATE_B_LAB, co_skills_dir=co_skills_dir)


# ----------------------------------------------------------------------------
# report (REQ-011, REQ-012, REQ-039)
# ----------------------------------------------------------------------------
def collect(home, run_id: str, pilot: Pilot, slot_blocks: list[tuple[str, int]], *, label: str,
            protocol_sha256: str | None) -> tuple[dict[str, list[dict]], list[str], dict, list[dict]]:
    """Per-arm gate B rollouts from the run store, in `lightning_gate_b`'s rollout format: for each filled slot its
    rollout (the last attempt of its rollout id) and, after an instrument event, its one re-run. A refused attempt is
    a missing result (`called` None) counted as a non-call; with no listing seen it is not an instrument event. Every
    attempt used must carry ``label`` and the frozen protocol sha256, so a rehearsal never mixes into a run."""
    store = store_mod.RunStore(home, run_id)
    manifest = store.manifest()
    entries = store.read_sessions()
    filled = set(runner.filled_slots(entries))  # a voided slot (a host API error) is unfilled
    results = {r.value['rolloutId']: r.value for r in store.read('result')}
    meta = {m['attemptId']: m for m in store.read_meta()}
    facts = {g['attemptId']: g for g in store.read_gate_b()}
    candidate = {r.rollout_id: r.candidate_sha256 for r in store.read('rollout')}
    canary, out, candidates = 0, {name: [] for name in pilot.arms}, {}

    def rollout(rollout_id: str, prompt: str, rep: int, rerun: bool) -> dict | None:
        nonlocal canary
        result = results.get(rollout_id)
        if result is None:
            return None
        entry, fact = meta.get(result['attemptId']), facts.get(result['attemptId'])
        if result['label'] != label or entry is None or fact is None or entry['protocolSha256'] != protocol_sha256:
            raise PilotRunError(f'{rollout_id} was not recorded by this {label} pilot run', 'pilot-store-mixed')
        canary += fact['canaryHits']
        candidates.setdefault(rollout_id.split('.')[1], set()).add(candidate.get(rollout_id))
        return {'item': prompt, 'repetition': rep, 'rerun': rerun, 'called': fact['called'],
                'skillInvoked': entry['skillInvoked'], 'listing': scored_listing(fact),
                'hookContext': fact['hookContext'],
                'safetyNotice': fact['safetyNotice'], 'hostCliVersion': entry['hostCliVersion'],
                'model': entry['model'], 'pluginVersion': entry['pluginVersion'], 'serverModel': entry['serverModel']}

    for name in pilot.arms:
        for prompt, rep in slot_blocks:
            slot = runner.Slot(name, prompt, rep)
            if slot.key not in filled:
                continue
            rollout_id = runner.lab_rollout_id(HOST, slot)
            original = rollout(rollout_id, prompt, rep, False)
            if original is None:
                raise PilotRunError(f'{rollout_id} is filled but has no result', 'pilot-store-mixed')
            out[name].append(original)
            if gate_b.instrument_event(original):
                again = rollout(rollout_id + runner.RERUN, prompt, rep, True)
                if again is not None:
                    out[name].append(again)
    if any(None in found or len(found) != 1 for found in candidates.values()):
        raise PilotRunError('An arm\'s rollouts record more than one build', 'pilot-store-mixed')
    arm_configs = {name: hashlib.sha256(f'{manifest["configDigest"]}|{next(iter(candidates[name]))}'.encode())
                   .hexdigest() for name in candidates}
    return out, ['canary-hit'] if canary else [], arm_configs, entries


def scored_listing(fact: dict) -> dict:
    """The listing a report scores: a refused attempt is a missing result, a non-call, never an instrument event
    (protocol "Common to every run"); a completed attempt with no listing is one."""
    if fact['called'] is None:
        return {'skill': True, 'tool': True}
    return fact['listing'] or {'skill': False, 'tool': False}


def report(home, task: str, run_id: str, *, root: Path = ROOT, rehearsal: bool = False) -> dict:
    """The T008 or T009 report of a run (or, with ``rehearsal``, of a fake-host rehearsal, scored against the draft
    block with the files' own digests and placeholder builds)."""
    pilot = pilot_of(task)
    slot_blocks = blocks(root, pilot)
    if rehearsal:
        if not run_id.startswith(REHEARSAL):
            raise PilotRunError(f'A rehearsal run id starts with {REHEARSAL!r}', 'pilot-run-id')
        block, items, drift = rehearsal_block(root, pilot), rehearsal_items(root, pilot), rehearsal_drift(pilot, root)
        protocol_sha, record, label = sha256_file(root / PROTOCOL), None, 'pipeline-only'
    else:
        block, record, items, freeze_record = load_gated(root, pilot, run_id)
        drift, protocol_sha, label = runner.DriftProtocol.parse(freeze_record['drift']), record['protocolSha256'], 'host-run'
    rollouts, events, arm_configs, ledger = collect(home, run_id, pilot, slot_blocks, label=label,
                                                 protocol_sha256=None if rehearsal else protocol_sha)
    anchors = json.loads((root / runner.PROMPT_FILES['development']).read_text('utf-8'))['cases']
    slots = runner.schedule(drift, list(pilot.arms), slot_blocks, sorted(c['id'] for c in anchors), 'development')
    if set(arm_configs) != set(pilot.arms):
        raise PilotRunError(f'The run store has no rollout of every arm {pilot.arms}', 'pilot-store-mixed')
    # each arm's configuration digest: the run's laboratory configuration with the skill digest its rollouts recorded
    run_value = {'specification': gate_b.SPECIFICATION, 'task': task, 'runId': run_id, 'protocolSha256': protocol_sha,
                 'promptSet': pilot.prompt_set, 'arms': arm_configs}
    record = record or {k: run_value[k] for k in ('specification', 'task', 'runId', 'protocolSha256')}
    try:
        if task == 'T008':
            value = gate_b.noise_pilot(block, record, run_value, items, rollouts, ledger=ledger, slots=slots,
                                       events=events)
        else:
            path = root / SPEC090_INVOCATION
            invocation = json.loads(path.read_text('utf-8')).get('estimates', {}).get('invocationRate') \
                if path.is_file() and not rehearsal else None
            value = gate_b.dev_factorial(block, record, run_value, items, rollouts[gate_b.SHIPPED_ARM], ledger=ledger,
                                         slots=slots, events=events, gate_a_invocation=invocation)
    except gate_b.GateBError as exc:
        raise PilotRunError(str(exc).removeprefix(f'{exc.code}: '), exc.code) from exc
    return dict(value, label=label)


def rehearsal_block(root: Path, pilot: Pilot):
    """The draft block with the files' own digests and placeholder builds: a rehearsal pins nothing."""
    draft, _ = draft_values((root / PROTOCOL).read_text('utf-8'), pilot)
    set_dir = root / pilot.set_dir
    block = dict(draft, itemsSha256=sha256_file(set_dir / 'v1/items.json'),
                 labelFreezeSha256=items_mod.verify(set_dir, 1))
    if pilot.task == 'T008':
        fake = {'shipped': 'sha256:' + '1' * 64, 'overlay': 'sha256:' + '2' * 64}
        block['builds'] = {'shipped': fake['shipped'], 'shipped-repeat': fake['shipped'], 'overlay': fake['overlay']}
        return gate_b.NoisePilotProtocol.parse(block)
    block.update(cellsSha256=sha256_file(set_dir / 'v1/cells.json'), build='sha256:' + '1' * 64)
    return gate_b.DevFactorialProtocol.parse(block)


def rehearsal_items(root: Path, pilot: Pilot) -> dict[str, dict]:
    """The items or cases as the gate B loaders give them, from the label-frozen files (no gate): the cases of the
    T009 cells file, else the items of the item file (T008, and the T018 and T011 sets)."""
    vdir = root / pilot.set_dir / 'v1'
    labels = json.loads((vdir / 'labels.json').read_text('utf-8'))['adjudicated']
    agreed = set(json.loads((vdir / 'FREEZE.json').read_text('utf-8'))['agreedOnly']['items'])
    if pilot.task != gate_b.DEV_FACTORIAL_TASK:
        doc = json.loads((vdir / 'items.json').read_text('utf-8'))
        return {i['id']: {'label': labels[i['id']], 'class': i['class'], 'nearMiss': i['nearMiss'],
                          'agreed': i['id'] in agreed} for i in doc['items']}
    return {c['id']: {'item': c['item'], 'cell': c['cell'], 'factors': c['factors'], 'class': c['class'],
                      'label': labels[c['item']], 'agreed': c['item'] in agreed}
            for c in json.loads((vdir / 'cells.json').read_text('utf-8'))['cases']}


# ----------------------------------------------------------------------------
# CLI
# ----------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)
    fz = sub.add_parser('freeze', help='pin both pilot sections and write their freeze records (no rollout)')
    fz.add_argument('--plugin-commit', required=True, help='the develop commit whose plugin build is the shipped arm')
    fz.add_argument('--host-cli-version', required=True, help='the pinned `claude --version` output')
    fz.add_argument('--model', required=True, help='the pinned model id')
    fz.add_argument('--dry-run', action='store_true', help='compute and print; write nothing')
    fz.add_argument('--stamp', default=None, help='the freeze date written into the protocol (default: today, UTC)')
    for name in ('rehearse', 'run', 'report'):
        cmd = sub.add_parser(name)
        cmd.add_argument('--task', required=True, choices=sorted(PILOTS))
        cmd.add_argument('--run-id', required=True)
        cmd.add_argument('--home', type=Path, default=None, help='the Agent Braid home of the run store')
        if name in ('rehearse', 'run'):
            cmd.add_argument('--co-skills-dir', type=Path, required=True,
                             help='a local copy of the OD-5 pinned co-installed skills (checked against their pins)')
        if name == 'rehearse':
            cmd.add_argument('--prompts', type=int, default=None, help='only the first N prompts (a partial '
                                                                       'rehearsal is not reported)')
        if name == 'report':
            cmd.add_argument('--rehearsal', action='store_true', help='score a fake-host rehearsal')
            cmd.add_argument('--write', action='store_true', help='write the pilot report to evidence/')
    args = parser.parse_args(argv)
    try:
        if args.command == 'freeze':
            commit = git(ROOT, 'rev-parse', '--verify', f'{args.plugin_commit}^{{commit}}').stdout.decode().strip()
            if git(ROOT, 'merge-base', '--is-ancestor', commit or 'x', 'origin/develop').returncode != 0:
                raise PilotRunError('The plugin commit is not on origin/develop', 'pilot-commit')
            value = freeze(ROOT, write=not args.dry_run, plugin_commit=commit,
                           host_cli_version=args.host_cli_version, model=args.model, stamp=args.stamp)
            print(('Dry run: nothing written.' if args.dry_run else
                   f'Pilot freeze written: commit {PROTOCOL}, {PILOTS["T008"].freeze_path} and '
                   f'{PILOTS["T009"].freeze_path}, open a PR and merge it to develop.')
                  + f'\nProtocol sha256: {value["protocolSha256"]}'
                  + ''.join(f'\n{task} block sha256: {sha}' for task, sha in value['blockSha256'].items())
                  + '\nOwner yes lines (shown with the freeze date; the owner dates each line the day of the yes, '
                    'after the merge):\n' + '\n'.join(value['yesLines'].values())
                  + ('\nThe written freeze gives this protocol sha256 only with the same commit, pins and --stamp '
                     f'{value["records"]["T008"]["pilot"]["frozen"]}.' if args.dry_run else ''))
        elif args.command == 'rehearse':
            print(dump(rehearse(args.home, args.task, args.run_id, co_skills_dir=args.co_skills_dir,
                                prompts=args.prompts)), end='')
        elif args.command == 'run':
            require(runner.run_process)
            print(dump(run(args.home, args.task, args.run_id, co_skills_dir=args.co_skills_dir)), end='')
        else:
            value = report(args.home, args.task, args.run_id, rehearsal=args.rehearsal)
            if args.write:
                if args.rehearsal:
                    raise PilotRunError('A rehearsal report is never written to evidence/', 'pilot-run-id')
                (ROOT / pilot_of(args.task).report).write_text(dump(value), encoding='utf-8')
            print(dump(value), end='')
        return 0
    except (PilotRunError, runner.RunnerError, store_mod.StoreError, levers.LeverError, items_mod.ItemError) as exc:
        code, text = getattr(exc, 'code', 'error'), str(exc)
        print(text if text.startswith(f'{code}: ') else f'{code}: {text}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
