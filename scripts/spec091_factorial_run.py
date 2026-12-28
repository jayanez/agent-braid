# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-091 T011 / T012 (REQ-013, REQ-044, REQ-045, REQ-046): 2x2 factorial freeze, rehearsal, gated run, report.

The four cells of description x hook (`lightning_gate_b.CELLS`) on the same label-frozen items, with the pattern of
the T018 lever screening (`scripts/spec091_screening_run.py`):

    freeze    refuses while an owner decision is open (D1 decisive cell, D2 analysis) or the freeze check
              (`scripts/spec091_freeze.py`) finds an omission; builds the four cells of one pinned commit with the REQ-006
              factorial check, runs the zero-quota hook check (`lightning_levers.hook_check`, plan item 9) on the two
              hook cells and refuses to freeze if it records the hook arm unavailable (REQ-046 then applies after T018,
              before T011); pins `prompts/factorial-2x2/protocol.md` and writes `prompts/factorial-2x2/FREEZE.json`.
              ``--dry-run`` writes nothing. No rollout either way.
    rehearse  the 2x2 on fake hosts in the gate B laboratory, ungated: the real 2,592-slot schedule over the four cells
              (or its first prompts), anchors, ledger and report; no model is contacted and no quota is spent.
    run       the gated session: refused unless the freeze holds (`lightning_gate_b.load_factorial`), its bytes equal
              ``origin/develop``, the four builds rebuild to their frozen digests and the T018 report
              `evidence/lever-screening.json` exists (REQ-046 reads it).
    report    the T012 report (``--write``: `evidence/factorial-2x2.json`) with each cell's REQ-046 bound, the T018 arm
              bounds and the rule's outcome; a rehearsal reads a stand-in screening report or reports `no-outcome`.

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
from scripts import spec091_freeze as freeze_check
from scripts import spec091_pilot_run as pilots
from scripts.beta_host_launch import require
from scripts.spec091_pilot_run import HOST, REHEARSAL, PilotRunError, dump, git, sha256_file

ROOT = pilots.ROOT
SET_DIR = freeze_check.SET_DIR
PROTOCOL = freeze_check.PROTOCOL
FREEZE = freeze_check.FREEZE
REPORT = gate_b.FACTORIAL_REPORT
SCREENING_REPORT = gate_b.SCREENING_REPORT
RUN_ID = 'gate-b-factorial-2x2-1'
FACTORIAL = 'description-x-hook'  # lightning_levers.FACTORIALS: the preregistered pair of levers (REQ-006)
STOP_REASON = ('not used: the SPEC-090 stop-after-first-attempt lever applies to gate A items only, and an early stop '
               'would cut the post-call safety-notice and canary observations gate B scores (REQ-039, #1890)')
CELL_FLAGS = {'current/absent': frozenset(), 'use-case-first/absent': frozenset({'descriptionOverlay'}),
              'current/present': frozenset({'hook'}), 'use-case-first/present': frozenset({'descriptionOverlay', 'hook'})}
HOOK_CELLS = tuple(cell for cell in gate_b.CELLS if 'hook' in CELL_FLAGS[cell])
# The run store names arms in rollout ids (`host.arm.prompt.rN.aN`): a cell's store name has no slash.
LAB_NAMES = {cell: cell.replace('/', '-') for cell in gate_b.CELLS}
CELL_OF = {name: cell for cell, name in LAB_NAMES.items()}
FACTORIAL_PILOT = pilots.Pilot(gate_b.FACTORIAL_TASK, SET_DIR, f'{SET_DIR}/v1/items.json',
                               gate_b.FACTORIAL_2X2_PROMPT_SET, 'factorial', '## Frozen blocks',
                               tuple(LAB_NAMES[c] for c in gate_b.CELLS), gate_b.REPETITIONS, REPORT, RUN_ID)
REHEARSAL_STAND_INS = {'decisiveCell': 'use-case-first/present', 'analysis': gate_b.ANALYSES[0]}
_DRAFT = re.compile(r'Not frozen: this protocol is a draft for the T011 freeze\..*?re-pinned at that\s+freeze\.',
                    re.DOTALL)
_FROZEN_VALUES = 'Frozen values: none yet.\n'


def gate() -> runner.RunGate:
    return runner.RunGate(gate_b.SPECIFICATION, gate_b.FACTORIAL_TASK, FREEZE)


def draft_values(text: str) -> tuple[dict, dict, dict]:
    """The protocol's `gateB` block, `factorial` draft block and arm definition."""
    try:
        return freeze_check.json_blocks(text)
    except freeze_check.FreezeCheckError as exc:
        raise PilotRunError('protocol.md has no gateB block, factorial block and arm definition',
                            'pilot-protocol-shape') from exc


def build_arms(commit: str, model: str, work: Path) -> dict[str, tuple[levers.Arm, dict, Path]]:
    """Each cell as (lever arm, build record, plugin dir): the pinned commit's own build for `current/absent` and a
    copy of it with the cell's levers for the others; every pair is checked inside the preregistered factorial.

    All four cells start from one Claude Code-only package of the commit (`runner.build_pinned_plugin(claude_only=
    True)`): a hook build must serve no other host (REQ-025), and the cells must differ in their levers only (REQ-006).
    That package is built without the OpenCode entries and then loses the Codex entries (`mcp.json`, the `com.openai`
    extension of `plugin.json`, the marketplace `.agents/`); its provenance records `hosts: ['claude']` from its files
    (`lightning_levers.claude_only_package`). Claude Code loads none of the removed files.
    """
    work.mkdir(parents=True, exist_ok=True)
    shipped = runner.build_pinned_plugin(commit, work, work / 'build-cache', claude_only=True)
    out = {}
    for cell, flags in CELL_FLAGS.items():
        arm = levers.Arm(commit, HOST, model, flags)
        plugin = shipped
        if flags:
            plugin = work / f'{LAB_NAMES[cell]}/plugins/agent-braid'
            shutil.copytree(shipped, plugin, symlinks=True)
        out[cell] = (arm, levers.build_arm(plugin, arm), plugin)
    for first in gate_b.CELLS:  # REQ-006: same commit, host and model; differ only in the factorial's levers
        for second in gate_b.CELLS:
            levers.check_comparison(out[first][0], out[second][0], FACTORIAL)
    return out


def hook_checks(arms: dict) -> dict[str, dict]:
    """Plan item 9: the zero-quota hook check on each hook cell; a status `unavailable` refuses the freeze."""
    checks = {}
    for cell in HOOK_CELLS:
        arm, _, plugin = arms[cell]
        checks[cell] = levers.hook_check(plugin, arm)
        if checks[cell]['status'] == 'unavailable':
            raise PilotRunError(f'The hook check records the hook arm unavailable on {cell} '
                                f'({"; ".join(checks[cell]["problems"])}): this protocol is not frozen, and REQ-046 '
                                'applies after T018 and before T011 (each T018 arm and the T008 overlay arm)',
                                'hook-unavailable')
    return checks


def factorial_block(root: Path, draft: dict, arms: dict) -> dict:
    set_dir = root / SET_DIR
    version = draft['itemVersion']
    block = dict(draft, itemsSha256=sha256_file(set_dir / f'v{version}/items.json'),
                 labelFreezeSha256=items_mod.verify(set_dir, version),
                 arms={cell: arms[cell][0].digest for cell in gate_b.CELLS},
                 builds={cell: arms[cell][1]['buildDigest'] for cell in gate_b.CELLS})
    gate_b.FactorialProtocol.parse(block)
    return block


def freeze_values(root: Path, *, plugin_commit: str, host_cli_version: str, model: str, work: Path,
                  stamp: str | None = None) -> dict:
    """The 2x2 freeze in memory: the frozen protocol text, its sha256 and the freeze record. Nothing is written."""
    if (root / FREEZE).exists():
        raise PilotRunError(f'{FREEZE} exists: a 2x2 freeze is never rewritten', 'pilot-already-frozen')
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
    problems, open_decisions = freeze_check.check_text(text, frozen=False)
    if open_decisions:
        raise PilotRunError(f'Owner decision(s) {", ".join(open_decisions)} still open in protocol.md: the freeze '
                            'waits for them (REQ-044, SC-046)', 'owner-decision-open')
    if problems:
        raise PilotRunError('; '.join(message for _, message in problems), problems[0][0])
    gate_block, draft, definition = draft_values(text)
    protocol = gate_b.GateBProtocol.parse(gate_block)
    if protocol.decisiveCell is None:
        raise PilotRunError('The 2x2 protocol names no decisive cell (REQ-044)', 'freeze-decisive-cell')
    stamp = stamp or datetime.now(timezone.utc).date().isoformat()
    arms = build_arms(plugin_commit, model, work)
    checks = hook_checks(arms)
    block = factorial_block(root, draft, arms)
    factorial = gate_b.FactorialProtocol.parse(block)
    drift = pilots.drift_value(host_cli_version=host_cli_version, model=model, seed=block['scheduleSeed'])
    drift_sha = runner.DriftProtocol.parse(drift).sha256
    definition = dict(definition, pluginCommit=plugin_commit, model=model)
    values = [f'- `gateB` block sha256: `{protocol.sha256}`',
              f'- `factorial` block sha256: `{factorial.sha256}`',
              f'- Plugin commit `{plugin_commit}`, host `{HOST}`, host CLI `{host_cli_version}` (auto-update off), '
              f'model `{model}`',
              f'- Item file sha256: `{block["itemsSha256"]}`; label freeze sha256: `{block["labelFreezeSha256"]}`',
              f'- Drift block sha256: `{drift_sha}` (SPEC-090 controls: {pilots.ANCHORS} development anchor prompts x 1 '
              f'repetition x 2 runs per session, alpha {pilots.ALPHA}, action `{pilots.ACTION}`, '
              'seed = `scheduleSeed`)',
              '- Drift block: `' + json.dumps(drift, sort_keys=True) + '`',
              *(f'- Hook check `{cell}`: status `{checks[cell]["status"]}`' for cell in HOOK_CELLS),
              f'- {task} simulation record `{path}` sha256: `{simulation["sha256"]}`']
    start = text.index('The `factorial` block of the freeze record')
    end = text.index('\n```\n', text.index('```json\n', start)) + len('\n```')
    text = (text[:start] + 'The `factorial` block of the freeze record (frozen):\n\n```json\n'
            + json.dumps(block, indent=2) + '\n```' + text[end:])
    start = text.index('Arm definition behind the frozen digests:')
    end = text.index('\n```\n', text.index('```json\n', start)) + len('\n```')
    text = (text[:start] + 'Arm definition behind the frozen digests:\n\n```json\n' + json.dumps(definition, indent=2)
            + '\n```' + text[end:])
    text = text.replace(_FROZEN_VALUES, 'Frozen values:\n\n' + '\n'.join(values) + '\n')
    text = _DRAFT.sub(f'Frozen on {stamp} for the T011 2×2 protocol: the values below are pinned by sha256; the T012 '
                      "run still needs the owner's dated yes line naming this file's sha256 (REQ-045).", text)
    sha = hashlib.sha256(text.encode('utf-8')).hexdigest()
    record = {'schema': runner.GATE_FREEZE_SCHEMA, 'specification': gate_b.SPECIFICATION, 'protocolPath': PROTOCOL,
              'protocolSha256': sha, 'simulationRecords': [simulation], 'drift': drift, 'gateB': gate_block,
              'factorial': block, 'hookChecks': checks,
              'pilot': {'task': gate_b.FACTORIAL_TASK, 'pluginCommit': plugin_commit, 'model': model,
                        'hostCliVersion': host_cli_version, 'frozen': stamp, 'stopAfterFirstAttempt': False,
                        'stopAfterFirstAttemptReason': STOP_REASON}}
    problems, _ = freeze_check.check_text(text, frozen=True)
    problems += freeze_check.check_freeze_record(root, text, record)
    if problems:
        raise PilotRunError('; '.join(message for _, message in problems), problems[0][0])
    return {'protocolText': text, 'protocolSha256': sha, 'record': record,
            'yesLine': f'- {stamp} {gate_b.SPECIFICATION} {gate_b.FACTORIAL_TASK} run={RUN_ID} protocol={sha}'}


def freeze(root: Path, *, write: bool, **kwargs) -> dict:
    with tempfile.TemporaryDirectory(prefix='spec091-factorial-freeze-') as work:
        value = freeze_values(root, work=Path(work), **kwargs)
    if write:
        (root / PROTOCOL).write_text(value['protocolText'], encoding='utf-8')
        (root / FREEZE).write_text(dump(value['record']), encoding='utf-8')
    return value


def load_gated(root: Path, run_id: str):
    try:
        protocol, block, record, items = gate_b.load_factorial(root, gate(), run_id)
    except (gate_b.GateBError, runner.RunnerError) as exc:
        raise PilotRunError(str(exc).removeprefix(f'{exc.code}: '), exc.code) from exc
    freeze_record = json.loads((root / FREEZE).read_text('utf-8'))
    pins = freeze_record.get('pilot')
    if not isinstance(pins, dict) or pins.get('task') != gate_b.FACTORIAL_TASK \
            or not pilots._COMMIT.fullmatch(str(pins.get('pluginCommit'))) \
            or freeze_record['drift'].get('seed') != block.scheduleSeed:
        raise PilotRunError('The freeze record carries no valid pins or its drift seed is not the schedule seed',
                            'protocol-not-frozen')
    return protocol, block, record, items, freeze_record


def frozen_paths(freeze_record: dict) -> list[str]:
    version = f'v{freeze_record["factorial"]["itemVersion"]}'
    return [FREEZE, PROTOCOL, *(f'{SET_DIR}/{version}/{n}' for n in ('items.json', 'labels.json', 'FREEZE.json')),
            *(e['path'] for e in freeze_record['simulationRecords'])]


def lab_arms(commit: str, model: str, block, work: Path) -> dict[str, runner.LabArm]:
    """The pinned builds by store name, refused unless each rebuilds to its frozen lever and build digests."""
    built, digests, builds = build_arms(commit, model, work), dict(block.arms), dict(block.builds)
    out = {}
    for cell in gate_b.CELLS:
        arm, record, plugin = built[cell]
        if arm.digest != digests[cell]:
            raise PilotRunError(f'The {cell} lever arm is not the frozen one (commit, model or levers)',
                                'pilot-arm-mismatch')
        if record['buildDigest'] != builds[cell]:
            raise PilotRunError(f'The {cell} build does not rebuild to its frozen digest', 'skill-hash-mismatch')
        out[LAB_NAMES[cell]] = runner.LabArm(plugin, sha256_file(plugin / PACKAGED_SKILL))
    return out


def lab_config() -> dict:
    return pilots.lab_config(FACTORIAL_PILOT)


def read_screening_report(root: Path) -> dict:
    path = root / SCREENING_REPORT
    if not path.is_file():
        raise PilotRunError(f'{SCREENING_REPORT} does not exist: REQ-046 reads the T018 lever-arm bounds, so the 2x2 '
                            'runs after the T018 report', 'screening-report-missing')
    value = json.loads(path.read_text('utf-8'))
    try:
        gate_b.check_screening_binding(root, value)
    except gate_b.GateBError as exc:
        raise PilotRunError(str(exc).removeprefix(f'{exc.code}: '), exc.code) from exc
    return value


def run(home, run_id: str, *, co_skills_dir: Path, root: Path = ROOT, environ=None) -> dict:
    """The gated 2x2 session: every check comes before any build or rollout."""
    if run_id.startswith(REHEARSAL):
        raise PilotRunError(f'{REHEARSAL} run ids are rehearsals; a real run takes its own id', 'pilot-run-id')
    read_screening_report(root)
    _, block, record, _, freeze_record = load_gated(root, run_id)
    pilots.check_checkout(root)
    pilots.check_on_develop(root, frozen_paths(freeze_record))
    drift = runner.load_drift(root, gate())
    with tempfile.TemporaryDirectory(prefix='spec091-factorial-') as work:
        arms = lab_arms(freeze_record['pilot']['pluginCommit'], drift.model, block, Path(work))
        status = runner.run_lab_session(home, run_id, gate(), arms=arms, prompt_file=FACTORIAL_PILOT.prompt_file,
                                        blocks=pilots.blocks(root, FACTORIAL_PILOT),
                                        prompt_set=FACTORIAL_PILOT.prompt_set, config=lab_config(), model=drift.model,
                                        environ=environ, laboratory=lab_hosts.GATE_B_LAB, co_skills_dir=co_skills_dir)
    return dict(status, gateChecked=record['protocolSha256'])


def rehearsal_drift(root: Path = ROOT) -> runner.DriftProtocol:
    _, draft, _ = draft_values((root / PROTOCOL).read_text('utf-8'))
    return runner.DriftProtocol.parse(pilots.drift_value(host_cli_version=pilots.FAKE_PINS[0],
                                                         model=pilots.FAKE_PINS[1], seed=draft['scheduleSeed']))


def rehearse(home, run_id: str, *, co_skills_dir: Path, root: Path = ROOT, prompts: int | None = None,
             environ=None) -> dict:
    """The 2x2 on fake hosts in the gate B laboratory; ``prompts`` limits it to the first prompts."""
    if not run_id.startswith(REHEARSAL):
        raise PilotRunError(f'A rehearsal run id starts with {REHEARSAL!r}', 'pilot-run-id')
    drift = rehearsal_drift(root)
    arms = {LAB_NAMES[cell]: runner.LabArm(Path('/nonexistent'), str(i + 1) * 64)
            for i, cell in enumerate(gate_b.CELLS)}
    return runner.run_lab_session(home, run_id, None, arms=arms, prompt_file=FACTORIAL_PILOT.prompt_file,
                                  blocks=pilots.blocks(root, FACTORIAL_PILOT, prompts),
                                  prompt_set=FACTORIAL_PILOT.prompt_set, config=lab_config(), model=drift.model,
                                  drift=drift, fake_hosts=True, environ=environ, laboratory=lab_hosts.GATE_B_LAB,
                                  co_skills_dir=co_skills_dir)


def rehearsal_protocol(gate_block: dict) -> gate_b.GateBProtocol:
    """The draft gateB block with stand-ins for the open owner decisions: a rehearsal checks the pipeline only."""
    value = dict(gate_block)
    for _, (mark, key) in freeze_check.PLACEHOLDERS.items():
        if value.get(key) in (mark, None):
            value[key] = REHEARSAL_STAND_INS[key]
    return gate_b.GateBProtocol.parse(value)


def report(home, run_id: str, *, root: Path = ROOT, rehearsal: bool = False, prompts: int | None = None,
           screening_report: dict | None = None) -> dict:
    """The T012 report of a run (or, with ``rehearsal``, of a fake-host rehearsal of the first ``prompts`` scored with
    the draft blocks and stand-ins for the open decisions, no gate; ``screening_report`` stands in for the T018 report,
    else the REQ-046 rule reports `no-outcome` for want of it)."""
    if rehearsal:
        if not run_id.startswith(REHEARSAL):
            raise PilotRunError(f'A rehearsal run id starts with {REHEARSAL!r}', 'pilot-run-id')
        slot_blocks = pilots.blocks(root, FACTORIAL_PILOT, prompts)
        gate_block, _, _ = draft_values((root / PROTOCOL).read_text('utf-8'))
        protocol, drift = rehearsal_protocol(gate_block), rehearsal_drift(root)
        wanted = {prompt for prompt, _ in slot_blocks}
        items = {i: v for i, v in rehearsal_items(root).items() if i in wanted}
        protocol_sha, record, label = sha256_file(root / PROTOCOL), None, 'pipeline-only'
        builds = {cell: str(i + 1) * 64 for i, cell in enumerate(gate_b.CELLS)}
    else:
        if prompts is not None or screening_report is not None:
            raise PilotRunError('A run report scores every prompt against the T018 report itself', 'pilot-run-id')
        slot_blocks = pilots.blocks(root, FACTORIAL_PILOT)
        screening_report = read_screening_report(root)
        protocol, block, record, items, freeze_record = load_gated(root, run_id)
        drift, protocol_sha, label = runner.DriftProtocol.parse(freeze_record['drift']), record['protocolSha256'], \
            'host-run'
        builds = {cell: digest.removeprefix('sha256:') for cell, digest in block.builds}
    rollouts, events, _, ledger = pilots.collect(home, run_id, FACTORIAL_PILOT, slot_blocks, label=label,
                                                 protocol_sha256=None if rehearsal else protocol_sha)
    anchors = json.loads((root / runner.PROMPT_FILES['development']).read_text('utf-8'))['cases']
    slots = runner.schedule(drift, list(FACTORIAL_PILOT.arms), slot_blocks, sorted(c['id'] for c in anchors),
                            'development')
    manifest = store_mod.RunStore(home, run_id).manifest()
    cell_configs = {cell: hashlib.sha256(f'{manifest["configDigest"]}|{builds[cell]}'.encode()).hexdigest()
                    for cell in gate_b.CELLS}
    run_value = {'specification': gate_b.SPECIFICATION, 'task': gate_b.FACTORIAL_TASK, 'runId': run_id,
                 'protocolSha256': protocol_sha, 'promptSet': FACTORIAL_PILOT.prompt_set, 'arms': cell_configs}
    record = record or {k: run_value[k] for k in ('specification', 'task', 'runId', 'protocolSha256')}
    cells = {CELL_OF[name]: values for name, values in rollouts.items()}
    try:
        value = gate_b.factorial(protocol, record, run_value, items, cells, ledger=ledger, slots=slots, events=events, with_futility=True,
                                 screening_report=screening_report)
    except gate_b.GateBError as exc:
        raise PilotRunError(str(exc).removeprefix(f'{exc.code}: '), exc.code) from exc
    if rehearsal:
        value['rehearsalStandIns'] = {k: v for k, v in REHEARSAL_STAND_INS.items()
                                      if gate_block.get(k) in (None, *(m for m, _ in freeze_check.PLACEHOLDERS.values()))}
    return dict(value, label=label)


def rehearsal_items(root: Path = ROOT) -> dict[str, dict]:
    """The items a rehearsal scores: the label-frozen ones once the label freeze exists, before it each item with
    its plan class's label (a rehearsal checks the pipeline, never the labels)."""
    if (root / SET_DIR / 'v1/FREEZE.json').is_file():
        return pilots.rehearsal_items(root, FACTORIAL_PILOT)
    labels = items_mod.class_labels(items_mod.load_plan(root / SET_DIR))
    doc = json.loads((root / FACTORIAL_PILOT.prompt_file).read_text('utf-8'))
    return {i['id']: {'label': labels[i['class']], 'class': i['class'], 'nearMiss': i['nearMiss'], 'agreed': False}
            for i in doc['items']}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)
    fz = sub.add_parser('freeze', help='pin protocol.md and write the 2x2 freeze record (no rollout)')
    fz.add_argument('--plugin-commit', required=True, help='the develop commit whose plugin build is current/absent')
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
        if name in ('rehearse', 'report'):
            cmd.add_argument('--prompts', type=int, default=None, help='only the first N prompts (rehearsal only)')
        if name == 'report':
            cmd.add_argument('--rehearsal', action='store_true', help='score a fake-host rehearsal')
            cmd.add_argument('--screening-report', type=Path, default=None,
                             help='a stand-in T018 report for a rehearsal (else the rule reports no-outcome)')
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
                   f'2x2 freeze written: commit {PROTOCOL} and {FREEZE}, open a PR and merge it to develop.')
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
            stand_in = json.loads(args.screening_report.read_text('utf-8')) if args.screening_report else None
            value = report(args.home, args.run_id, rehearsal=args.rehearsal, prompts=args.prompts,
                           screening_report=stand_in)
            if args.write:
                if args.rehearsal:
                    raise PilotRunError('A rehearsal report is never written to evidence/', 'pilot-run-id')
                (ROOT / REPORT).write_text(dump(value), encoding='utf-8')
            print(dump(value), end='')
        return 0
    except (PilotRunError, runner.RunnerError, store_mod.StoreError, levers.LeverError, items_mod.ItemError,
            gate_b.GateBError) as exc:
        code, text = getattr(exc, 'code', 'error'), str(exc)
        print(text if text.startswith(f'{code}: ') else f'{code}: {text}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
