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
import sys
from pathlib import Path

from agent_braid import lightning_selection as selection
from scripts import spec078_build_set as v2set
from scripts import spec090_build_audit as audit_build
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
NOT_PROMPT_SETS = (FREEZE, f'{pilot.PILOT}/FREEZE.json', pilot.ARMS, f'{pilot.SPEC}/prompts/stop-check/FREEZE.json')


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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--check', action='store_true', help='check the audit set and, when frozen, its freeze')
    parser.add_argument('--require-frozen', action='store_true', help='with --check: refuse an unfrozen audit set')
    parser.add_argument('command', nargs='?', choices=['freeze-audit'])
    args = parser.parse_args(argv)
    try:
        if args.command == 'freeze-audit':
            record = freeze_audit()
            entry = record['entries']['audit']
            print(f'Audit freeze entry written to {FREEZE}: sha256 {entry["sha256"]}, {entry["sliceDigest"]}. '
                  'Commit it, open a PR and merge it to develop.')
            return 0
        if not args.check:
            parser.error('give --check or freeze-audit')
        print(pilot.dump(check(require_frozen=args.require_frozen)), end='')
        return 0
    except pilot.PilotError as exc:
        print(f'{exc.code}: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
