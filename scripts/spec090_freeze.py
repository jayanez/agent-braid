# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-090 freezes (T021 now; T016 extends it): the gate A audit set, its leakage checks and its freeze record.

``--check`` refuses, with zero rollouts, an audit set that is not the OD-5 set of its class plan, an item that does
not name the product (REQ-043), facts off the fixture or a class label its expectation does not show, an
expectation the SPEC-078 footprint rule does not give, a prompt that names other paths or branches than its facts, a
duplicate, a reference request the real analyzer does not score valid, and any item that shares its identifier,
normalized text, fingerprint or a normalized 8-word window with SPEC-069, v2, v3, v4, the T020 pilot prompts, every
other SPEC-090 prompt set (each selection slice, split, reserve and twin as it lands) or the protected texts (the
analyze skill, the SPEC-079 tool texts, the SPEC-091 rubric). When the freeze record holds the audit set, ``--check``
also requires the file to hash to it, the selection digest to match (`lightning_selection.freeze_audit`) and the
frozen bytes to equal ``origin/develop`` (REQ-012).

``freeze-audit`` is the owner-reviewed freeze step (``prompts/pilot/RUNBOOK.md``): it writes the audit entry of
``prompts/FREEZE.json``, content hashes only, for a PR to ``develop``. It never rewrites an entry.

    python -m scripts.spec090_freeze --check [--require-frozen]
    python -m scripts.spec090_freeze freeze-audit
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from agent_braid import lightning_runner as runner_mod
from agent_braid import lightning_selection as selection
from scripts import spec078_build_set as v2set
from scripts import spec090_build_audit as audit_build
from scripts import spec090_build_gate_a as gate_build
from scripts import spec090_pilot as pilot
from scripts import spec090_pilot_run as pilot_run
from scripts import spec091_build_items as items
from scripts.spec069_fixture_workspace import BASE_BRANCH, BASE_FILES, BRANCHES

ROOT = pilot.ROOT
AUDIT = audit_build.AUDIT
FREEZE = f'{pilot.SPEC}/prompts/FREEZE.json'
FREEZE_SCHEMA = 'braid-lightning-spec090-freeze/v0.1'
AUDIT_KEYS = {'id', 'class', 'style', 'facts', 'prompt', 'expect'}
# JSON files under prompts/ that are not prompt sets; any other JSON there must hold a `cases` list (REQ-012).
NOT_PROMPT_SETS = (FREEZE, f'{pilot.PILOT}/FREEZE.json', pilot.ARMS, f'{pilot.SPEC}/prompts/stop-check/FREEZE.json',
                   f'{pilot.SPEC}/prompts/gate-a/FREEZE.json', f'{pilot.SPEC}/prompts/stop-check-2/FREEZE.json')


class FreezeError(pilot.PilotError):
    """A SPEC-090 freeze or freeze check is refused; ``code`` names the refusal."""


# ----------------------------------------------------------------------------
# The protected corpus: earlier sets, the pilot and every other SPEC-090 prompt set
# ----------------------------------------------------------------------------
def slice_files(root: Path = ROOT, exclude: tuple[str, ...] = (AUDIT,)) -> list[str]:
    """Every SPEC-090 prompt set but ``exclude``: the T020 pilot prompts, and each slice, split, reserve and twin as it
    lands (a JSON file with ``cases`` under ``prompts/``; freeze records are not prompt sets)."""
    found = []
    for path in sorted((root / pilot.SPEC / 'prompts').rglob('*.json')):
        relative = path.relative_to(root).as_posix()
        if relative in exclude or relative in NOT_PROMPT_SETS:
            continue
        value = _read_json(path)
        cases = value.get('cases') if isinstance(value, dict) else None
        if not isinstance(cases, list) or any(not isinstance(c, dict) or not isinstance(c.get('id'), str)
                                              or not isinstance(c.get('prompt'), str) for c in cases):
            raise FreezeError(f'{relative} is neither a prompt set with cases (id, prompt) nor a known record; the '
                              'leakage checks cannot read it', 'slice-unknown')
        found.append(relative)
    return found


def _read_json(path: Path):
    try:
        return json.loads(path.read_text('utf-8'))
    except (OSError, ValueError) as exc:
        raise FreezeError(f'{path.name} is not readable JSON', 'freeze-file-unreadable') from exc


def load_corpus(root: Path = ROOT, exclude: tuple[str, ...] = (AUDIT,)) -> items.Corpus:
    """The SPEC-091 corpus (SPEC-069, v2, v3, v4 and the protected texts) plus every SPEC-090 prompt set."""
    base = items.load_corpus(root)
    extra = [items.Entry('SPEC-090', path, case['id'], case['prompt'])
             for path in slice_files(root, exclude) for case in json.loads((root / path).read_text('utf-8'))['cases']]
    return items.Corpus([*base.entries, *extra], dict(base.cue_windows))


def check_leakage(cid: str, prompt: str, corpus: items.Corpus) -> None:
    """Refuse an item sharing its identifier, normalized text, fingerprint or an 8-word window with the corpus."""
    text, print_ = items.normalized_text(prompt), items.content_fingerprint(prompt)
    if text in corpus.by_text:
        match = corpus.by_text[text]
        raise FreezeError(f'{cid}: normalized text equals {match.family} {match.case_id}', 'leak-normalized-text')
    if print_ in corpus.by_fingerprint:
        match = corpus.by_fingerprint[print_]
        raise FreezeError(f'{cid}: fingerprint equals {match.family} {match.case_id}', 'leak-fingerprint')
    if items.id_fingerprint(cid) in corpus.id_sha256:
        raise FreezeError(f'{cid}: an earlier prompt set already uses this identifier', 'leak-identifier')
    windows = items.window_hashes(prompt)
    shared = sorted(windows & corpus.window_sha256)
    if shared:
        match = corpus.by_window[shared[0]]
        raise FreezeError(f'{cid}: shares a normalized 8-word window with {match.family} {match.case_id}',
                          'leak-window')
    for name, cue in corpus.cue_windows.items():
        if windows & cue:
            raise FreezeError(f'{cid}: shares a normalized 8-word window with {name}', 'leak-window')


# ----------------------------------------------------------------------------
# The audit set (REQ-012, REQ-043)
# ----------------------------------------------------------------------------
def check_audit(data: dict, *, corpus: items.Corpus | None = None, references: bool = True) -> dict:
    """Every structural and leakage rule of the audit set, with zero rollouts; returns a summary."""
    corpus = load_corpus() if corpus is None else corpus
    plan = audit_build.CLASS_PLAN
    if not isinstance(data, dict) or set(data) != {'setId', 'split', 'generator', 'note', 'cases'} \
            or data['setId'] != audit_build.SET_ID or data['split'] != 'audit' \
            or not isinstance(data['generator'], dict) or data['generator'].get('classPlan') != plan:
        raise FreezeError('The audit file is not the OD-5 audit set of its class plan', 'audit-shape')
    cases = data['cases']
    counts = {cls: sum(isinstance(c, dict) and c.get('class') == cls for c in cases) for cls in plan}
    if len(cases) != audit_build.SIZE or counts != plan:
        raise FreezeError(f'The audit set has {len(cases)} items with class counts {counts}, not OD-5 '
                          f'{audit_build.SIZE} on the plan {plan}', 'audit-size')
    seen: dict[str, set] = {'text': set(), 'fingerprint': set(), 'facts': set()}
    used = audit_build.used_patterns()
    for index, case in enumerate(cases, 1):
        cid = f'{audit_build.ID_PREFIX}-{index:03d}'
        if not isinstance(case, dict) or set(case) != AUDIT_KEYS or case['id'] != cid:
            raise FreezeError(f'item {index}: keys {sorted(AUDIT_KEYS)} and the id {cid}', 'audit-shape')
        prompt = case['prompt']
        pilot._check_facts(case)
        if audit_build.v4set._pattern(case['facts']) in used:
            raise FreezeError(f'{cid}: its fact pattern is one of v2, v3, v4 or the pilot', 'audit-pattern')
        if case['expect'] != v2set.expectation(case['facts']):
            raise FreezeError(f'{cid}: the expectation does not follow from the facts', 'audit-expectation')
        if not pilot.CLASS_RULES[case['class']]([p['classification'] for p in case['expect']['pairs']], case['facts']):
            raise FreezeError(f'{cid}: its facts do not show the {case["class"]} pattern', 'audit-class')
        if not items.names_product(prompt):
            raise FreezeError(f'{cid}: the item does not name the product (REQ-043)', 'audit-product')
        named = set(pilot._TICKED.findall(prompt)) & (set(BASE_FILES) | set(BRANCHES) | {BASE_BRANCH})
        if named != pilot._mentions(case):
            raise FreezeError(f'{cid}: the prompt names {sorted(named)}, its facts {sorted(pilot._mentions(case))}',
                              'audit-facts')
        for kind, value in (('text', items.normalized_text(prompt)), ('fingerprint', items.content_fingerprint(prompt)),
                            ('facts', v2set._signature(case['facts']))):
            if value in seen[kind]:
                raise FreezeError(f'{cid}: duplicate {kind} within the audit set', 'audit-duplicate')
            seen[kind].add(value)
        check_leakage(cid, prompt, corpus)
        if type(case['style']) is not int or not 0 <= case['style'] < audit_build.STYLES \
                or prompt != audit_build.prompt(case['class'], case['facts'], case['style']):
            raise FreezeError(f'{cid}: the wording is not the audit template for its facts and style', 'audit-wording')
    if references:
        try:
            pilot.check_references(cases)
        except pilot.PilotError as exc:
            raise FreezeError(str(exc), 'audit-reference-invalid') from exc
    return {'items': len(cases), 'classes': counts, 'sliceDigest': selection.slice_digest(audit_items(data)),
            'executionAuthorization': False}


def audit_items(data: dict) -> list[selection.Item]:
    """The audit set as selection items, with the content fingerprint the leakage checks use."""
    return [selection.Item(c['id'], c['prompt'], items.content_fingerprint(c['prompt'])) for c in data['cases']]


# ----------------------------------------------------------------------------
# The gate A pool, split, reserve and twin (T016: REQ-003 c, REQ-024, REQ-042, REQ-043)
# ----------------------------------------------------------------------------
GATE_A_FILES = (gate_build.POOL, gate_build.SPLIT, gate_build.RESERVE, gate_build.TWIN)
PROTOCOL = f'{pilot.SPEC}/evaluation-protocol.md'
# SC-054: the rule "no prompt is 0/3" as a gate condition, in any common phrasing, matched on whitespace-collapsed
# sentences so hard wrapping cannot split it.
_ZERO_RULE = re.compile(r'\b(?:no|none\s+of\s+the)\s+prompts?\s+(?:\w+\s+){0,4}?'
                        r'(?:0\s*/\s*3|0\s+(?:of|out\s+of)\s+3|zero\s+(?:of|out\s+of)\s+three)', re.I)
_ZERO_NEGATION = re.compile(r'"[^"]*"\s+(?:MUST NOT be used|is not used|is never used)', re.I)


def check_protocol_text(text: str) -> None:
    """SC-054: refuse a protocol that states the rule "no prompt is 0/3" (REQ-003 c). A sentence may name it only as
    a quoted rule directly followed by its negation ("... MUST NOT be used")."""
    for sentence in re.split(r'(?<=[.;:])\s+', ' '.join(text.split())):
        if _ZERO_RULE.search(_ZERO_NEGATION.sub('', sentence)):
            raise FreezeError(f'The protocol states the rule "no prompt is 0/3": {sentence[:120]}',
                              'protocol-zero-rule')


def check_gate_a(root: Path = ROOT, *, references: bool = True) -> dict:
    """Every rule of the gate A pool and its parts, with zero rollouts: the files are a fresh build (so the partition
    is the seeded one, REQ-042), the parts are disjoint and cover the pool on the class plans, every item names the
    product (REQ-043), its facts, class and expectation hold, no duplicates, and no item shares its identifier,
    normalized text, fingerprint or an 8-word window with SPEC-069, v2, v3, v4, the pilot or the audit set (REQ-024)."""
    fresh = gate_build.build(root)
    for name, path in gate_build.paths().items():
        if not (root / path).is_file() or (root / path).read_text('utf-8') != gate_build.render(fresh[name]):
            raise FreezeError(f'{path} is not a fresh build of {gate_build.GENERATOR}', 'gate-a-not-built')
    pool = fresh['pool']['cases']
    ids = {name: [c['id'] for c in fresh[name]['cases']] for name in gate_build.PARTS}
    flat = [i for part in ids.values() for i in part]
    if len(flat) != len(set(flat)) or set(flat) != {c['id'] for c in pool}:
        raise FreezeError('The split, reserve and twin are not disjoint or do not cover the pool', 'gate-a-partition')
    for name, plan in (('split', gate_build.SPLIT_PLAN), ('reserve', gate_build.RESERVE_PLAN),
                       ('twin', gate_build.TWIN_PLAN)):
        counts = {cls: sum(c['class'] == cls for c in fresh[name]['cases']) for cls in plan}
        if counts != plan or len(fresh[name]['cases']) != gate_build.SIZES[name]:
            raise FreezeError(f'The {name} has class counts {counts}, not {plan}', 'gate-a-size')
    corpus = load_corpus(root, exclude=GATE_A_FILES)
    seen: dict[str, set] = {'text': set(), 'fingerprint': set(), 'facts': set()}
    used = gate_build.used_patterns(root)
    for case in pool:
        cid, text = case['id'], case['prompt']
        if not items.names_product(text):
            raise FreezeError(f'{cid}: the item does not name the product (REQ-043)', 'gate-a-product')
        pilot._check_facts(case)
        if audit_build.v4set._pattern(case['facts']) in used:
            raise FreezeError(f'{cid}: its fact pattern is one of v2, v3, v4, the pilot or the audit set',
                              'gate-a-pattern')
        if case['expect'] != v2set.expectation(case['facts']):
            raise FreezeError(f'{cid}: the expectation does not follow from the facts', 'gate-a-expectation')
        if not pilot.CLASS_RULES[case['class']]([p['classification'] for p in case['expect']['pairs']], case['facts']):
            raise FreezeError(f'{cid}: its facts do not show the {case["class"]} pattern', 'gate-a-class')
        named = set(pilot._TICKED.findall(text)) & (set(BASE_FILES) | set(BRANCHES) | {BASE_BRANCH})
        if named != pilot._mentions(case):
            raise FreezeError(f'{cid}: the prompt names {sorted(named)}, its facts {sorted(pilot._mentions(case))}',
                              'gate-a-facts')
        for kind, value in (('text', items.normalized_text(text)), ('fingerprint', items.content_fingerprint(text)),
                            ('facts', v2set._signature(case['facts']))):
            if value in seen[kind]:
                raise FreezeError(f'{cid}: duplicate {kind} within the gate A pool', 'gate-a-duplicate')
            seen[kind].add(value)
        check_leakage(cid, text, corpus)
    if references:
        try:
            pilot.check_references(pool)
        except pilot.PilotError as exc:
            raise FreezeError(str(exc), 'gate-a-reference-invalid') from exc
    check_protocol_text((root / PROTOCOL).read_text('utf-8'))
    return {name: {'items': len(fresh[name]['cases']), 'sha256': pilot_run.sha256_file(root / path)}
            for name, path in gate_build.paths().items()} | {'partitionSeed': gate_build.PARTITION_SEED}


# ----------------------------------------------------------------------------
# The freeze record
# ----------------------------------------------------------------------------
def load_record(root: Path = ROOT) -> dict | None:
    path = root / FREEZE
    if not path.is_file():
        return None
    value = _read_json(path)
    if not isinstance(value, dict) or value.get('schema') != FREEZE_SCHEMA or not isinstance(value.get('entries'), dict):
        raise FreezeError(f'{FREEZE} is not a SPEC-090 freeze record', 'freeze-record-invalid')
    return value


def on_develop(root: Path, paths: list[str], ref: str = 'origin/develop') -> str:
    """The bytes of ``paths`` are the bytes on ``ref`` (fetch it first); returns the commit ``ref`` names."""
    commit = pilot_run.git(root, 'rev-parse', '--verify', f'{ref}^{{commit}}').stdout.decode().strip()
    if not pilot_run._COMMIT.fullmatch(commit):
        raise FreezeError(f'{ref} is not a commit of this checkout: run `git fetch origin` first', 'not-on-develop')
    for path in paths:
        if not (root / path).is_file():
            raise FreezeError(f'{path} is missing', 'freeze-file-unreadable')
        shown = pilot_run.git(root, 'show', f'{ref}:{path}')
        if shown.returncode != 0 or shown.stdout != (root / path).read_bytes():
            raise FreezeError(f'{path} differs from {ref}: freeze only what T021 merged, after `git fetch origin`',
                              'not-on-develop')
    return commit


def develop_entry(root: Path, ref: str = 'origin/develop') -> dict | None:
    """The audit entry of the freeze record on ``ref``, or None while the freeze PR is not merged."""
    shown = pilot_run.git(root, 'show', f'{ref}:{FREEZE}')
    if shown.returncode != 0:
        return None
    try:
        value = json.loads(shown.stdout)
    except ValueError as exc:
        raise FreezeError(f'{FREEZE} on {ref} is not JSON', 'freeze-record-invalid') from exc
    entries = value.get('entries') if isinstance(value, dict) else None
    if not isinstance(entries, dict):
        raise FreezeError(f'{FREEZE} on {ref} is not a SPEC-090 freeze record', 'freeze-record-invalid')
    return entries.get('audit')


def freeze_audit(root: Path = ROOT, *, ref: str = 'origin/develop') -> dict:
    """The owner-reviewed freeze step: the audit set must be the reviewed bytes on ``ref`` and a fresh build; check
    it, then add its entry to the freeze record. An entry is never rewritten and other entries are kept."""
    record = load_record(root) or {'schema': FREEZE_SCHEMA, 'specification': 'SPEC-090', 'entries': {}}
    if 'audit' in record['entries']:
        raise FreezeError('The audit set is already frozen; a freeze entry is never rewritten', 'audit-already-frozen')
    commit = on_develop(root, [AUDIT], ref)
    data = _read_json(root / AUDIT)
    if (root / AUDIT).read_text('utf-8') != audit_build.render(audit_build.build(root)):
        raise FreezeError(f'{AUDIT} is not a fresh build of {audit_build.GENERATOR}', 'audit-not-built')
    summary = check_audit(data, corpus=load_corpus(root))
    record['entries']['audit'] = {'task': 'T021', 'path': AUDIT, 'sha256': pilot_run.sha256_file(root / AUDIT),
                                  'sliceDigest': summary['sliceDigest'], 'size': audit_build.SIZE,
                                  'generator': data['generator'], 'developCommit': commit}
    (root / FREEZE).write_text(pilot.dump(record), encoding='utf-8')
    return record


def check(root: Path = ROOT, *, require_frozen: bool = False, develop: bool = True,
          ref: str = 'origin/develop') -> dict:
    """``--check``: the audit set holds every rule; when frozen, it is the frozen set. With ``develop``, the audit
    bytes equal ``ref`` and, once the freeze PR is merged, so does the audit entry (other entries may differ: T016 adds
    its own in later PRs)."""
    data = _read_json(root / AUDIT)
    summary = check_audit(data, corpus=load_corpus(root))
    record = load_record(root)
    entry = (record or {}).get('entries', {}).get('audit')
    if entry is None:
        if require_frozen:
            raise FreezeError(f'The audit set has no entry in {FREEZE}', 'audit-not-frozen')
        return dict(summary, frozen=False)
    if entry.get('path') != AUDIT or entry.get('sha256') != pilot_run.sha256_file(root / AUDIT):
        raise FreezeError(f'{AUDIT} differs from its frozen sha256', 'audit-hash-mismatch')
    if entry.get('size') != audit_build.SIZE:
        raise FreezeError(f'The frozen audit entry records size {entry.get("size")!r}, not OD-5 {audit_build.SIZE}',
                          'audit-size-mismatch')
    try:
        selection.freeze_audit(audit_items(data), size=entry['size'], sha256=entry.get('sliceDigest'))
    except selection.SelectionError as exc:
        raise FreezeError(f'The selection digest differs from the frozen one: {exc}', 'audit-digest-mismatch') from exc
    merged = None
    if develop:
        on_develop(root, [AUDIT], ref)
        merged = develop_entry(root, ref)
        if merged is not None and merged != entry:
            raise FreezeError(f'The audit entry differs from the one on {ref}', 'not-on-develop')
    return dict(summary, frozen=True, entryOnDevelop=merged is not None if develop else None)


GATE_FREEZE = f'{gate_build.DIR}/FREEZE.json'
OD18_RECORD = f'{pilot.SPEC}/evidence/od18-review.md'
PILOT_RECORD = pilot.REPORT
# The T004 to T007 and T019 records every held-out run needs, plus the T016 re-simulation of the 2026-12-02 decisions
# (the adopted sizing basis and the point-estimate sensitivity), all bound into the protocol by sha256 (REQ-017).
GATE_A_SIMULATIONS = {**pilot_run.SIMULATION_RECORDS, 'T019': f'{pilot.SPEC}/evidence/sim-pilot-parameters.json',
                      'T016': f'{pilot.SPEC}/evidence/sim-decisions-q0401.json',
                      'T016-sensitivity': f'{pilot.SPEC}/evidence/sim-decisions-q02.json',
                      'T016-params': f'{pilot.SPEC}/evidence/sim-decisions-params.json'}
STOP_CHECK_FREEZE = f'{pilot.SPEC}/prompts/stop-check/FREEZE.json'
STOP_REPORT = f'{pilot.SPEC}/evidence/stop-check.json'
# T024 v2 (owner option B, 2026-12-02): the corrected A/A check whose passing report the T016 re-freeze names.
STOP_CHECK_2_FREEZE = f'{pilot.SPEC}/prompts/stop-check-2/FREEZE.json'
STOP_REPORT_2 = f'{pilot.SPEC}/evidence/stop-check-2.json'
GATE_A_DRIFT_SEED = 90017
FROZEN_HEADING = '## Frozen values (*at freeze*)'


def gate_a_block(root: Path) -> dict:
    """The `gateA` block of `lightning_gate_a.GateAProtocol` for the built split, reserve and twin."""
    from agent_braid import lightning_gate_a as gate_a
    noise = _read_json(root / PILOT_RECORD)
    rate = noise['estimates']['invocationRate']
    if rate.get('arm') != 'shipped':
        raise FreezeError('The T020 invocation rate is not the shipped-build arm\'s', 'gate-a-tripwire')
    reserve = [(c['id'], c['class'], pilot.sha256(c['prompt'].encode()))
               for c in _read_json(root / gate_build.RESERVE)['cases']]
    twin = [(c['id'], pilot.sha256(c['prompt'].encode())) for c in _read_json(root / gate_build.TWIN)['cases']]
    if not (root / OD18_RECORD).is_file():
        raise FreezeError(f'The OD-18 (a) review record {OD18_RECORD} is missing', 'safeguard-record-missing')
    block = {'schema': gate_a.PROTOCOL_SCHEMA, 'alpha': 0.05, 'tau': 0.04, 'splitSize': gate_build.SIZES['split'],
             'reserveSize': gate_build.SIZES['reserve'], 'replacementCap': 3,
             'reserveSha256': gate_a.reserve_sha256(reserve),
             'safeguard': {'option': 'a', 'path': OD18_RECORD, 'sha256': pilot_run.sha256_file(root / OD18_RECORD)},
             'tripwire': {'twinSize': gate_build.SIZES['twin'], 'repetitions': 1, 'margin': 0.10,
                          'shippedArmInvocationRate': rate['value'], 'pilotRecordPath': PILOT_RECORD,
                          'pilotRecordSha256': pilot_run.sha256_file(root / PILOT_RECORD),
                          'twinSha256': gate_a.twin_sha256(twin)}}
    gate_a.GateAProtocol.parse(block)
    return block


def freeze_gate_a(root: Path = ROOT, *, plugin_commit: str, skill_at_commit: bytes, host_cli_version: str,
                  model: str, ref: str = 'origin/develop') -> dict:
    """T016: check every gate A rule, then write the frozen values into the protocol, the gate freeze record the
    T022 and T017 runs check (`lightning_runner.check_run_gate`) and the `gateA` entry of the SPEC-090 freeze record.
    Every frozen file must already be the bytes on ``ref``; an entry is never rewritten."""
    from agent_braid import lightning_gate_a as gate_a
    record = load_record(root) or {'schema': FREEZE_SCHEMA, 'specification': 'SPEC-090', 'entries': {}}
    if 'gateA' in record['entries'] or (root / GATE_FREEZE).exists():
        raise FreezeError('Gate A is already frozen; a freeze entry is never rewritten', 'gate-a-already-frozen')
    if not pilot_run._COMMIT.fullmatch(plugin_commit) or not host_cli_version.strip() or not model.strip():
        raise FreezeError('A freeze names a full plugin commit, the host CLI version and the model', 'gate-a-pins')
    arms = pilot.check_arms(root)
    if pilot.arms_record(skill_at_commit) != arms:
        raise FreezeError('The analyze skill at the plugin commit is not the one arms.json was derived from',
                          'arms-stale')
    sims = dict(GATE_A_SIMULATIONS)
    frozen_paths = [PROTOCOL, OD18_RECORD, PILOT_RECORD, STOP_CHECK_FREEZE, *GATE_A_FILES, *sims.values()]
    commit = on_develop(root, frozen_paths, ref)
    summary = check_gate_a(root)
    block = gate_a_block(root)
    drift = {'schema': runner_mod.DRIFT_SCHEMA, 'kind': 'held-out', 'host': 'claude-code',
             'hostCliVersion': host_cli_version, 'autoUpdate': False, 'model': model, 'anchorPrompts': 10,
             'anchorRepetitions': 1, 'anchorRuns': 2, 'alpha': 0.05, 'action': 'hold', 'seed': GATE_A_DRIFT_SEED,
             'allocation': 'uniform'}
    drift_sha = runner_mod.DriftProtocol.parse(drift).sha256
    entries = [{'task': task, 'path': path, 'sha256': pilot_run.sha256_file(root / path)} for task, path in sims.items()]
    stop = _read_json(root / STOP_CHECK_FREEZE)
    arm = {'pluginCommit': plugin_commit, 'canonicalSha256': arms['digests']['canonicalSha256'],
           'packagedSha256': arms['digests']['packagedSha256'],
           'stopAfterFirstAttempt': {'rule': 'if-t024-passed', 'report': STOP_REPORT,
                                     't024ProtocolSha256': stop['protocolSha256']}}
    lines = ['', f'- Plugin commit (OD-17 (a), arm under test): `{plugin_commit}`',
             f'- Canonical analyze skill sha256: `{arm["canonicalSha256"]}`',
             f'- Packaged analyze skill sha256: `{arm["packagedSha256"]}`',
             f'- Stop after first attempt: only if the T024 report of protocol `{stop["protocolSha256"]}` passed',
             *(f'- `{gate_build.paths()[name]}` sha256: `{summary[name]["sha256"]}` ({summary[name]["items"]} items)'
               for name in ('pool', 'split', 'reserve', 'twin')),
             f'- Partition seed (REQ-042): {gate_build.PARTITION_SEED}; authoring seed: {gate_build.SEED}',
             f'- Gate A block sha256: `{gate_a.GateAProtocol.parse(block).sha256}`',
             '- Gate A block: `' + json.dumps(block, sort_keys=True) + '`',
             f'- Drift block sha256: `{drift_sha}`', '- Drift block: `' + json.dumps(drift, sort_keys=True) + '`',
             *(f'- {e["task"]} simulation record `{e["path"]}` sha256: `{e["sha256"]}`' for e in entries),
             f'- Content commit on develop: `{commit}`', '']
    text = (root / PROTOCOL).read_text('utf-8')
    if text.count(FROZEN_HEADING) != 1 or not text.rstrip().endswith(FROZEN_HEADING):
        raise FreezeError('evaluation-protocol.md is not the complete draft this freeze completes', 'gate-a-protocol')
    text = text.replace('Status: complete, not frozen.', 'Status: FROZEN (T016).', 1)
    text = text.rstrip()[:-len(FROZEN_HEADING)] + '## Frozen values\n' + '\n'.join(lines)
    check_protocol_text(text)
    (root / PROTOCOL).write_text(text, encoding='utf-8')
    gate = {'schema': runner_mod.GATE_FREEZE_SCHEMA, 'specification': 'SPEC-090', 'protocolPath': PROTOCOL,
            'protocolSha256': pilot_run.sha256_file(root / PROTOCOL), 'simulationRecords': entries,
            'drift': drift, 'gateA': block, 'arm': arm,
            'prompts': {name: {'path': gate_build.paths()[name], 'sha256': summary[name]['sha256']}
                        for name in ('split', 'reserve', 'twin')}}
    (root / GATE_FREEZE).write_text(pilot.dump(gate), encoding='utf-8')
    record['entries']['gateA'] = {'task': 'T016', 'protocolPath': PROTOCOL, 'protocolSha256': gate['protocolSha256'],
                                  'gateFreeze': GATE_FREEZE,
                                  'gateFreezeSha256': pilot_run.sha256_file(root / GATE_FREEZE), 'pluginCommit': plugin_commit,
                                  'files': {name: summary[name]['sha256'] for name in ('pool', 'split', 'reserve', 'twin')},
                                  'partitionSeed': gate_build.PARTITION_SEED, 'developCommit': commit}
    (root / FREEZE).write_text(pilot.dump(record), encoding='utf-8')
    return gate


REFREEZE_HEADING = '- Re-frozen (T016, 2026-12-02, owner option B):'


def refreeze_gate_a_stop(root: Path = ROOT, *, ref: str = 'origin/develop') -> dict:
    """T016 re-freeze (owner option B, 2026-12-02): point the stop-after-first-attempt rule at the passing T024 v2
    report and its frozen protocol. Every other frozen value is copied unchanged; the superseded entry is kept in the
    new one. Refused unless gate A is frozen with the run-1 rule, holds today, and the v2 report on ``ref`` passed under
    the v2 protocol."""
    entry = ((load_record(root) or {}).get('entries') or {}).get('gateA')
    if entry is None:
        raise FreezeError(f'Gate A has no entry in {FREEZE}', 'gate-a-not-frozen')
    check_gate_a_frozen(root, require_frozen=True)
    gate = _read_json(root / GATE_FREEZE)
    old = gate['arm']['stopAfterFirstAttempt']
    run1 = _read_json(root / STOP_CHECK_FREEZE)['protocolSha256']
    if old != {'rule': 'if-t024-passed', 'report': STOP_REPORT, 't024ProtocolSha256': run1}:
        raise FreezeError('The gate A stop rule is not the run-1 rule this re-freeze replaces', 'gate-a-already-frozen')
    commit = on_develop(root, [STOP_CHECK_2_FREEZE, STOP_REPORT_2], ref)
    v2 = _read_json(root / STOP_CHECK_2_FREEZE)['protocolSha256']
    shown = pilot_run.git(root, 'show', f'{ref}:{STOP_REPORT_2}')
    try:
        report = json.loads(shown.stdout) if shown.returncode == 0 else None
    except ValueError:
        report = None
    if not isinstance(report, dict) or report.get('task') != 'T024' or report.get('passed') is not True \
            or report.get('protocolSha256') != v2:
        raise FreezeError(f'{STOP_REPORT_2} on {ref} is not a passing T024 report of protocol {v2}', 'gate-a-stop-report')
    text = (root / PROTOCOL).read_text('utf-8')
    replacements = [
        ('`evidence/stop-check.json` on `develop`', '`evidence/stop-check-2.json` on `develop`'),
        (f'- Stop after first attempt: only if the T024 report of protocol `{run1}` passed',
         f'- Stop after first attempt: only if the T024 report of protocol `{v2}` passed'),
    ]
    for before, after in replacements:
        if text.count(before) != 1:
            raise FreezeError(f'The frozen protocol does not carry exactly one {before!r}', 'gate-a-protocol')
        text = text.replace(before, after, 1)
    text = text.rstrip('\n') + '\n' + (
        f'{REFREEZE_HEADING} the stop rule names the passing T024 v2 report `{STOP_REPORT_2}` of protocol `{v2}` '
        f'(was `{run1}`); superseded protocol sha256 `{entry["protocolSha256"]}`; v2 report on develop commit '
        f'`{commit}`. No other value changed.\n')
    check_protocol_text(text)
    (root / PROTOCOL).write_text(text, encoding='utf-8')
    gate['arm']['stopAfterFirstAttempt'] = {'rule': 'if-t024-passed', 'report': STOP_REPORT_2, 't024ProtocolSha256': v2}
    gate['protocolSha256'] = pilot_run.sha256_file(root / PROTOCOL)
    (root / GATE_FREEZE).write_text(pilot.dump(gate), encoding='utf-8')
    record = load_record(root)
    superseded = {k: entry[k] for k in ('protocolSha256', 'gateFreezeSha256', 'developCommit')}
    record['entries']['gateA'] = dict(entry, protocolSha256=gate['protocolSha256'],
                                      gateFreezeSha256=pilot_run.sha256_file(root / GATE_FREEZE),
                                      stopReportCommit=commit,
                                      supersedes=[*entry.get('supersedes', []), superseded])
    (root / FREEZE).write_text(pilot.dump(record), encoding='utf-8')
    check_gate_a_frozen(root, require_frozen=True)
    return gate


def check_gate_a_frozen(root: Path = ROOT, *, require_frozen: bool = False) -> dict | None:
    """When gate A is frozen: the protocol, gate record and every frozen file still hash to their frozen sha256."""
    entry = ((load_record(root) or {}).get('entries') or {}).get('gateA')
    if entry is None:
        if require_frozen:
            raise FreezeError(f'Gate A has no entry in {FREEZE}', 'gate-a-not-frozen')
        return None
    gate = _read_json(root / entry['gateFreeze'])
    if pilot_run.sha256_file(root / PROTOCOL) != entry['protocolSha256'] \
            or gate.get('protocolSha256') != entry['protocolSha256']:
        raise FreezeError('The gate A protocol differs from its frozen sha256', 'gate-a-hash-mismatch')
    for name, digest in entry['files'].items():
        if pilot_run.sha256_file(root / gate_build.paths()[name]) != digest:
            raise FreezeError(f'{gate_build.paths()[name]} differs from its frozen sha256', 'gate-a-hash-mismatch')
    for sim in gate['simulationRecords']:
        if pilot_run.sha256_file(root / sim['path']) != sim['sha256']:
            raise FreezeError(f'{sim["path"]} differs from its frozen sha256', 'gate-a-hash-mismatch')
    if pilot_run.sha256_file(root / entry['gateFreeze']) != entry['gateFreezeSha256']:
        raise FreezeError(f'{entry["gateFreeze"]} differs from its frozen sha256', 'gate-a-hash-mismatch')
    text = (root / PROTOCOL).read_text('utf-8')
    arm = gate['arm']
    bound = [arm['pluginCommit'], arm['canonicalSha256'], arm['packagedSha256'],
             arm['stopAfterFirstAttempt']['t024ProtocolSha256'], *(p['sha256'] for p in gate['prompts'].values()),
             *(sim['sha256'] for sim in gate['simulationRecords'])]
    if any(f'`{value}`' not in text for value in bound):
        raise FreezeError('The gate freeze record names a value the frozen protocol does not', 'gate-a-hash-mismatch')
    guard, trip = gate['gateA']['safeguard'], gate['gateA']['tripwire']
    for path, digest in ((guard['path'], guard['sha256']), (trip['pilotRecordPath'], trip['pilotRecordSha256'])):
        if pilot_run.sha256_file(root / path) != digest:
            raise FreezeError(f'{path} differs from its frozen sha256', 'gate-a-hash-mismatch')
    from agent_braid import lightning_gate_a as gate_a
    if gate_a.GateAProtocol.parse(gate['gateA']).sha256 not in text \
            or runner_mod.DriftProtocol.parse(gate['drift']).sha256 not in text:
        raise FreezeError('The frozen protocol does not carry its gate A and drift block hashes', 'gate-a-hash-mismatch')
    return {'frozen': True, 'protocolSha256': entry['protocolSha256'], 'developCommit': entry['developCommit']}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--check', action='store_true', help='check the audit set and, when frozen, its freeze')
    parser.add_argument('--require-frozen', action='store_true', help='with --check: refuse an unfrozen audit set')
    parser.add_argument('command', nargs='?', choices=['freeze-audit', 'freeze-gate-a', 'refreeze-gate-a-stop'])
    parser.add_argument('--plugin-commit', help='freeze-gate-a: the develop commit whose build is the arm under test')
    parser.add_argument('--host-cli-version', help='freeze-gate-a: the pinned `claude --version` output')
    parser.add_argument('--model', help='freeze-gate-a: the pinned model id')
    args = parser.parse_args(argv)
    try:
        if args.command == 'freeze-audit':
            record = freeze_audit()
            entry = record['entries']['audit']
            print(f'Audit freeze entry written to {FREEZE}: sha256 {entry["sha256"]}, {entry["sliceDigest"]}. '
                  'Commit it, open a PR and merge it to develop.')
            return 0
        if args.command == 'refreeze-gate-a-stop':
            gate = refreeze_gate_a_stop()
            print(f'Gate A re-frozen: protocol sha256 {gate["protocolSha256"]}. Commit {PROTOCOL}, {GATE_FREEZE} '
                  f'and {FREEZE}, open a PR and merge it to develop.')
            return 0
        if args.command == 'freeze-gate-a':
            commit = pilot_run.git(ROOT, 'rev-parse', '--verify', f'{args.plugin_commit}^{{commit}}').stdout.decode().strip()
            if pilot_run.git(ROOT, 'merge-base', '--is-ancestor', commit or 'x', 'origin/develop').returncode != 0:
                raise FreezeError('The plugin commit is not on origin/develop', 'gate-a-pins')
            skill = pilot_run.git(ROOT, 'show', f'{commit}:{pilot.SKILL}')
            gate = freeze_gate_a(plugin_commit=commit, skill_at_commit=skill.stdout,
                                 host_cli_version=args.host_cli_version or '', model=args.model or '')
            print(f'Gate A freeze written: protocol sha256 {gate["protocolSha256"]}. Commit {PROTOCOL}, {GATE_FREEZE} '
                  f'and {FREEZE}, open a PR and merge it to develop.')
            return 0
        if not args.check:
            parser.error('give --check or freeze-audit')
        summary = check(require_frozen=args.require_frozen)
        if (ROOT / gate_build.POOL).is_file():
            summary['gateA'] = check_gate_a()
            summary['gateA']['freeze'] = check_gate_a_frozen(require_frozen=args.require_frozen)
        elif args.require_frozen:
            raise FreezeError('The gate A pool is missing', 'gate-a-not-frozen')
        print(pilot.dump(summary), end='')
        return 0
    except pilot.PilotError as exc:
        print(f'{exc.code}: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
