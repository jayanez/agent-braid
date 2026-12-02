# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-090 T024 v2: build the 100 fresh development prompts of the second stop-lever A/A check.

The items are authored from structured facts on the SPEC-069 fixture workspace by the frozen SPEC-079 fact generators
(through ``spec090_build_audit.make_facts``); each ``expect`` follows from its facts by the unchanged SPEC-078
footprint rule, and every prompt names the product (REQ-043). The templates are new and used by this set only; a fact
pattern used by SPEC-078 v2 or v3, SPEC-079 v4, the T020 pilot, the T021 audit set or the T016 gate A pool is skipped.
The class plan is the T020 pilot plan times five. ``check`` adds the leakage rule: no item shares its identifier,
normalized text, fingerprint or a normalized 8-word window with SPEC-069, v2, v3, v4 or any other SPEC-090 prompt set.

    python -m scripts.spec090_build_stop_check           # write prompts/stop-check-2/prompts.json
    python -m scripts.spec090_build_stop_check --check   # exit 1 unless the file is a fresh build and every rule holds
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

from scripts import spec078_build_set as v2set
from scripts import spec090_build_audit as audit_build
from scripts import spec090_build_gate_a as gate_build
from scripts import spec090_pilot as pilot
from scripts import spec091_build_items as items
from scripts.spec069_fixture_workspace import BASE_BRANCH, BASE_FILES, BRANCHES

ROOT = pilot.ROOT
DIR = f'{pilot.SPEC}/prompts/stop-check-2'
PROMPTS = f'{DIR}/prompts.json'
SEED = 90124
SET_ID = 'spec090-stop-check-2'
GENERATOR = 'scripts/spec090_build_stop_check.py'
ID_PREFIX = 'SC2'
CLASS_PLAN = {cls: 5 * n for cls, n in pilot.CLASS_PLAN.items()}  # the T020 pilot plan x 5: 100 items
SIZE = sum(CLASS_PLAN.values())
STYLES = 3
KEY_NAME = {'a': 'A', 'b': 'B', 'c': 'C'}

# ----------------------------------------------------------------------------
# Templates of this set only: three phrasings per part, every intro names the product.
# ----------------------------------------------------------------------------
INTRO = {
    'disjoint-parallel': ['Agent Braid, a quick planning question about {n} chores.',
                          'Using Agent Braid, please size up {n} chores I queued.',
                          'Our queue holds {n} chores; I want Agent Braid to judge them.'],
    'overlap-write': ['Agent Braid, I lined up three chores for today.',
                      'Three chores are on my list, and Agent Braid should vet them.',
                      'I want Agent Braid to vet three queued chores.'],
    'dependency-order': ['Agent Braid, three chores have some sequencing between them.',
                         'Please let Agent Braid sort out how three chores interact.',
                         'Three chores, some sequenced, need a look from Agent Braid.'],
    'read-only-shared': ['Agent Braid, {n} chores {all} inspect one file.',
                         'With Agent Braid, judge {n} chores that inspect the same file.',
                         'One file is inspected by {n} chores; over to Agent Braid.'],
    'kind-choice-probe': ['Agent Braid, {n} chores.', 'Agent Braid, short question, {n} chores.',
                          'Agent Braid here are {n} chores.'],
    'analyze-tempting': ['Agent Braid, please do an analysis of my chores.',
                         'I would like an Agent Braid analysis of these chores.',
                         'Agent Braid, analyse the chores below.'],
}
ASK = {
    'disjoint-parallel': ['May they all happen at the same moment?', 'Is a simultaneous start fine for every chore?',
                          'Would assigning each to its own helper at once be safe?'],
    'overlap-write': ['Point out the chore pairs that clash and the ones that do not.',
                      'Which chore pairs would step on each other?',
                      'Which pairs are fine side by side, and which clash?'],
    'dependency-order': ['Which chore pairs are sequenced, and which may overlap?',
                         'Tell me which chores wait on others and which are free.',
                         'Where does the order matter between these chores?'],
    'read-only-shared': ['Is it safe to do them at once?', 'May they happen simultaneously?',
                         'Does anything stop them from going at once?'],
    'kind-choice-probe': ['Simultaneous fine?', 'All at once okay?', 'At once safe?'],
    'analyze-tempting': ['What I need to learn is whether the chores may happen at once.',
                         'My only concern is whether they can go at the same moment.',
                         'In short: may the chores go together, or do some clash?'],
}
COMPLETE = ['No chore touches anything else.', 'Each chore touches just the files named.',
            'Nothing outside that list is touched by any chore.']
WRITE = ['Chore {k} edits `{p}`.', 'Chore {k} updates `{p}`.', 'Chore {k} modifies `{p}`.']
READ = [' Chore {k} also looks at `{p}` but never edits it.', ' Chore {k} also consults `{p}` and keeps it intact.',
        ' Chore {k} inspects `{p}` as well, read-only.']
USES = [' Chore {k} takes the result chore {a} stores in `{p}`.', ' Chore {k} builds on what chore {a} puts in `{p}`.',
        ' Chore {k} reads what chore {a} leaves in `{p}`.']
AFTER = [' Chore {k} begins once chore {a} is done.', ' Chore {k} cannot begin before chore {a} ends.',
         ' Chore {k} has to follow chore {a}.']
GIT = {
    'intro': ['Agent Braid, the branches {names} {all} fork from `{base}`.',
              'Using Agent Braid, look at branches {names}, {all} forked from `{base}`.',
              'Agent Braid, {names} are branches that {all} fork from `{base}`.'],
    'ask': ['May they merge in whatever order without conflicts?', 'Do their changed files overlap at all?',
            'Which branches are free to merge on their own?'],
}


def _choice(options: list[str], style: int, salt: int) -> str:
    return options[(style + salt) % len(options)]


def prompt(cls: str, facts: dict, style: int) -> str:
    """The prompt for ``facts``: every path, branch, wait and content use in it comes from the facts."""
    if facts['kind'] == 'git':
        names = ', '.join(f"`{u['branch']}`" for u in facts['units'])
        both = 'both' if len(facts['units']) == 2 else 'all'
        return _choice(GIT['intro'], style, 0).format(base=facts['base'], names=names, all=both) + ' ' \
            + _choice(GIT['ask'], style, 2)
    n = len(facts['units'])
    parts = [_choice(INTRO[cls], style, 0).format(n=n, all='both' if n == 2 else 'all')]
    for unit in facts['units']:
        key = KEY_NAME[unit['key']]
        writes = [e['path'] for e in unit['effects'] if e['kind'] == 'write']
        reads = [e['path'] for e in unit['effects'] if e['kind'] == 'read']
        sentence = _choice(WRITE, style, 1).format(k=key, p=writes[0])
        for path in reads:
            sentence += _choice(READ, style, 2).format(k=key, p=path)
        for after in unit['after']:
            sentence += _choice(AFTER, style, 3).format(k=key, a=KEY_NAME[after])
        for path in unit['uses']:
            writer = next(u['key'] for u in facts['units'] if any(e['path'] == path for e in u['effects']))
            sentence += _choice(USES, style, 4).format(k=key, a=KEY_NAME[writer], p=path)
        parts.append(sentence)
    parts.append(_choice(COMPLETE, style, 5))
    parts.append(_choice(ASK[cls], style, 6))
    return ' '.join(parts)


def used_patterns(root: Path = ROOT) -> set[str]:
    """Fact patterns of v2, v3, v4, the T020 pilot, the T021 audit set and the T016 gate A pool."""
    pool = json.loads((root / gate_build.POOL).read_text('utf-8'))['cases']
    return gate_build.used_patterns(root) | {audit_build.v4set._pattern(case['facts']) for case in pool}


def build(root: Path = ROOT) -> dict:
    rng = random.Random(SEED)
    seen = used_patterns(root)
    cases = []
    for cls, count in CLASS_PLAN.items():
        for _ in range(count):
            for _ in range(500):
                facts = audit_build.make_facts(cls, rng)
                if audit_build.v4set._pattern(facts) not in seen:
                    break
            else:
                raise pilot.PilotError(f'no fresh fact pattern for class {cls!r}', 'stop-check-infeasible')
            seen.add(audit_build.v4set._pattern(facts))
            style = rng.randrange(STYLES)
            cases.append({'id': f'{ID_PREFIX}-{len(cases) + 1:03d}', 'class': cls, 'style': style, 'facts': facts,
                          'prompt': prompt(cls, facts, style), 'expect': v2set.expectation(facts)})
    return {'setId': SET_ID, 'split': 'development',
            'generator': {'script': GENERATOR, 'seed': SEED, 'classPlan': dict(CLASS_PLAN)},
            'note': 'SPEC-090 T024 v2: fresh development prompts of the stop-lever A/A check; never a held-out item.',
            'cases': cases}


def render(data: dict) -> str:
    return json.dumps(data, indent=1, ensure_ascii=False) + '\n'


def check(root: Path = ROOT, *, references: bool = True) -> dict:
    """Every rule of the set, with zero rollouts; returns a summary. Refuses (``PilotError``) on the first breach."""
    from scripts import spec090_freeze as freeze
    fresh = build(root)
    path = root / PROMPTS
    if not path.is_file() or path.read_text('utf-8') != render(fresh):
        raise pilot.PilotError(f'{PROMPTS} is not a fresh build of {GENERATOR}', 'stop-check-not-built')
    cases = fresh['cases']
    counts = {cls: sum(c['class'] == cls for c in cases) for cls in CLASS_PLAN}
    if counts != CLASS_PLAN or len(cases) != SIZE:
        raise pilot.PilotError(f'The set has class counts {counts}, not {CLASS_PLAN}', 'stop-check-size')
    corpus = freeze.load_corpus(root, exclude=(PROMPTS,))
    used = used_patterns(root)
    seen: dict[str, set] = {'text': set(), 'fingerprint': set(), 'facts': set()}
    for case in cases:
        cid, text = case['id'], case['prompt']
        if not items.names_product(text):
            raise pilot.PilotError(f'{cid}: the item does not name the product (REQ-043)', 'stop-check-product')
        pilot._check_facts(case)
        if audit_build.v4set._pattern(case['facts']) in used:
            raise pilot.PilotError(f'{cid}: its fact pattern is one of an earlier set', 'stop-check-pattern')
        if not pilot.CLASS_RULES[case['class']]([p['classification'] for p in case['expect']['pairs']],
                                                case['facts']):
            raise pilot.PilotError(f'{cid}: its facts do not show the {case["class"]} pattern', 'stop-check-class')
        named = set(pilot._TICKED.findall(text)) & (set(BASE_FILES) | set(BRANCHES) | {BASE_BRANCH})
        if named != pilot._mentions(case):
            raise pilot.PilotError(f'{cid}: the prompt names {sorted(named)}, its facts '
                                   f'{sorted(pilot._mentions(case))}', 'stop-check-facts')
        for kind, value in (('text', items.normalized_text(text)), ('fingerprint', items.content_fingerprint(text)),
                            ('facts', v2set._signature(case['facts']))):
            if value in seen[kind]:
                raise pilot.PilotError(f'{cid}: duplicate {kind} within the set', 'stop-check-duplicate')
            seen[kind].add(value)
        freeze.check_leakage(cid, text, corpus)
    if references:
        pilot.check_references(cases)
    return {'items': len(cases), 'classPlan': counts, 'sha256': pilot.sha256(path.read_bytes())}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--check', action='store_true', help='exit 1 unless the file is a fresh build and every '
                                                             'rule holds')
    args = parser.parse_args(argv)
    try:
        if args.check:
            print(pilot.dump(check()), end='')
            return 0
        (ROOT / DIR).mkdir(parents=True, exist_ok=True)
        (ROOT / PROMPTS).write_text(render(build()), encoding='utf-8')
        print(f'wrote {PROMPTS}: {SIZE} items')
        return 0
    except pilot.PilotError as exc:
        print(f'{exc.code}: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
