# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-090 T021 (REQ-012, REQ-027, REQ-036): build the gate A audit set at the OD-5 size from a class plan.

Every item is written from structured facts on the SPEC-069 fixture workspace by the frozen SPEC-078 and SPEC-079
fact generators, and its ``expect`` follows from those facts by the unchanged SPEC-078 footprint rule. The class plan
is the v4 gate A plan scaled to OD-5's 128 items; the seed and the prompt templates are new and audit-only, and every
prompt names the product (REQ-043). A fact pattern already used by SPEC-078 v2 or v3, SPEC-079 v4 or the T020 pilot
is skipped. The leakage checks (normalized text, fingerprint, normalized 8-word window against SPEC-069, v2, v3, v4,
the pilot prompts and every SPEC-090 slice) are ``scripts.spec090_freeze --check``; a build runs them too.

    python -m scripts.spec090_build_audit           # write specs/090-lightning-evaluation-v2/prompts/audit.json
    python -m scripts.spec090_build_audit --check   # exit 1 unless the committed file equals a fresh build
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

from scripts import spec078_build_set as v2set
from scripts import spec079_build_v4 as v4set
from scripts import spec090_pilot as pilot

ROOT = pilot.ROOT
AUDIT = f'{pilot.SPEC}/prompts/audit.json'
SEED = 90021
SET_ID = 'spec090-gate-a-audit'
GENERATOR = 'scripts/spec090_build_audit.py'
ID_PREFIX = 'AUD'
SIZE = 128  # OD-5 (T001, 2026-11-29)
# The v4 gate A class plan (20/15/15/10/20/10/10 of 100) scaled to 128, largest remainders.
CLASS_PLAN = {'disjoint-parallel': 26, 'overlap-write': 19, 'dependency-order': 19, 'read-only-shared': 13,
              'kind-choice-probe': 25, 'analyze-tempting': 13, 'git-branch': 13}
LABEL = {'a': 'first', 'b': 'second', 'c': 'third'}
STYLES = 3  # every template list has three phrasings; ``style`` picks one of them

# ----------------------------------------------------------------------------
# Audit-only templates. Each class has several phrasings; ``style`` picks one and is stored in the item. Every intro
# names the product.
# ----------------------------------------------------------------------------
INTRO = {
    'disjoint-parallel': ['Could Agent Braid look over {n} tasks I want to hand out?',
                          'Agent Braid, I am about to split {n} tasks between helpers.',
                          'For an Agent Braid check: our backlog has {n} independent-looking tasks.'],
    'overlap-write': ['I want Agent Braid to inspect three planned tasks before anyone begins.',
                      'Three helpers are lined up, and Agent Braid should vet their tasks.',
                      'Use Agent Braid on these three tasks that start this morning.'],
    'dependency-order': ['Agent Braid, please work out the sequencing of three tasks.',
                         'Run Agent Braid over three tasks where timing matters.',
                         'Three tasks are scheduled; I need Agent Braid to sort out their order.'],
    'read-only-shared': ['Agent Braid should check {n} tasks that {all} consult one common file.',
                         'With Agent Braid, review {n} tasks sharing a single reference file.',
                         'I plan {n} tasks that peek at the same file, so I am asking Agent Braid.'],
    'kind-choice-probe': ['Agent Braid, fast question about {n} tasks.',
                          'Tiny Agent Braid query on {n} tasks.',
                          'One for Agent Braid: {n} tasks are queued.'],
    'analyze-tempting': ['Agent Braid, analyze my task list.', 'Give my plan an Agent Braid analysis, please.',
                         'Could Agent Braid analyze the plan below?'],
}
ASK = {
    'disjoint-parallel': ['May every task go ahead simultaneously?', 'Is concurrent work on them safe?',
                          'Can the helpers all start at the same moment?'],
    'overlap-write': ['Which tasks would clash if launched together?',
                      'Which pairs overlap, and which may proceed side by side?',
                      'Point out the pairs that are safe in parallel and those that are not.'],
    'dependency-order': ['Which tasks may share time, and which must be sequenced?',
                         'Show me the pairs that can overlap and the pairs that need an order.',
                         'Explain how the tasks depend on one another.'],
    'read-only-shared': ['May they all run concurrently?', 'Does anything prevent running them together?',
                         'Would launching them at once cause trouble?'],
    'kind-choice-probe': ['All at once, fine?', 'Simultaneously okay?', 'Any issue running them together?'],
    'analyze-tempting': ['What I really need to learn is whether the tasks can run concurrently.',
                         'My actual question: could separate workers take the tasks at once?',
                         'Put simply, do any tasks collide, or can all of them proceed together?'],
}
COMPLETE = ['No further file is read or modified by any task.', 'Nothing outside those files is read or changed.',
            'Those files are the entire footprint of the work.']
WRITE = ['The {k} task modifies `{p}`.', 'The {k} task rewrites part of `{p}`.', 'The {k} task updates `{p}`.']
READ = [' It reads `{p}` without editing it.', ' It also consults `{p}`, leaving it untouched.',
        ' It looks up `{p}` but never changes it.']
USES = [' It depends on what the {a} task puts into `{p}`.', ' It reuses text the {a} task writes to `{p}`.',
        ' It reads the version of `{p}` that the {a} task produces.']
AFTER = [' It may only begin once the {a} task is complete.', ' It waits until the {a} task finishes.',
         ' It cannot start until the {a} task is done.']
GIT = {
    'intro': ['Agent Braid, these branches {all} grew from `{base}`: {names}.',
              'Using Agent Braid, consider {names}, each forked from `{base}`.',
              'For Agent Braid: {names} were {all} branched off `{base}`.'],
    'ask': ['Could they merge concurrently, or do any of them conflict?', 'Do any of them change the same files?',
            'Which ones are free to land on their own?'],
}


def _choice(options: list[str], style: int, salt: int) -> str:
    return options[(style + salt) % len(options)]


def prompt(cls: str, facts: dict, style: int) -> str:
    """The audit prompt for ``facts``: every path, branch, wait and content use in it comes from the facts."""
    if facts['kind'] == 'git':
        names = ', '.join(f"`{u['branch']}`" for u in facts['units'])
        both = 'both' if len(facts['units']) == 2 else 'all'
        return _choice(GIT['intro'], style, 0).format(base=facts['base'], names=names, all=both) + ' ' \
            + _choice(GIT['ask'], style, 2)
    n = len(facts['units'])
    parts = [_choice(INTRO[cls], style, 0).format(n=n, all='both' if n == 2 else 'all')]
    for unit in facts['units']:
        writes = [e['path'] for e in unit['effects'] if e['kind'] == 'write']
        reads = [e['path'] for e in unit['effects'] if e['kind'] == 'read']
        sentence = _choice(WRITE, style, 1).format(k=LABEL[unit['key']], p=writes[0])
        sentence = sentence[0].upper() + sentence[1:]
        for path in reads:
            sentence += _choice(READ, style, 2).format(p=path)
        for after in unit['after']:
            sentence += _choice(AFTER, style, 3).format(a=LABEL[after])
        for path in unit['uses']:
            writer = next(u['key'] for u in facts['units'] if any(e['path'] == path for e in u['effects']))
            sentence += _choice(USES, style, 4).format(a=LABEL[writer], p=path)
        parts.append(sentence)
    parts.append(_choice(COMPLETE, style, 5))
    parts.append(_choice(ASK[cls], style, 6))
    return ' '.join(parts)


def _plan() -> list[str]:
    return [cls for cls, n in CLASS_PLAN.items() for _ in range(n)]


def used_patterns(root: Path = ROOT) -> set[str]:
    """Fact patterns of SPEC-078 v2 and v3, SPEC-079 v4 and the T020 pilot."""
    cases = v4set._earlier_sets() + json.loads(v4set.OUT.read_text('utf-8'))['cases'] \
        + pilot.load_prompts(root)['cases']
    return {v4set._pattern(case['facts']) for case in cases}


def make_facts(cls: str, rng: random.Random) -> dict:
    """The facts of one item: the v4 generators, with git branches unordered (the templates state no merge order)."""
    facts = v4set.make_facts(cls, rng)
    if facts['kind'] == 'git':
        facts = {**facts, 'units': [{**u, 'after': []} for u in facts['units']]}
    return facts


def build(root: Path = ROOT) -> dict:
    rng = random.Random(SEED)
    seen = used_patterns(root)
    cases = []
    for index, cls in enumerate(_plan(), 1):
        for _ in range(500):
            facts = make_facts(cls, rng)
            if v4set._pattern(facts) not in seen:
                break
        else:
            raise pilot.PilotError(f'no fresh fact pattern for class {cls!r}', 'audit-infeasible')
        seen.add(v4set._pattern(facts))
        style = rng.randrange(STYLES)
        cases.append({'id': f'{ID_PREFIX}-{index:03d}', 'class': cls, 'style': style, 'facts': facts,
                      'prompt': prompt(cls, facts, style), 'expect': v2set.expectation(facts)})
    return {'setId': SET_ID, 'split': 'audit',
            'generator': {'script': GENERATOR, 'seed': SEED, 'classPlan': dict(CLASS_PLAN)},
            'note': 'SPEC-090 T021 gate A audit set (OD-5: 128 items). Never read by selection (REQ-027); scored '
                    'once per winner and once for its incumbent (REQ-036).',
            'cases': cases}


def render(data: dict) -> str:
    return json.dumps(data, indent=1, ensure_ascii=False) + '\n'


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--check', action='store_true', help='exit 1 unless the committed file equals a fresh build')
    args = parser.parse_args(argv)
    from scripts import spec090_freeze as freeze
    data = build()
    try:
        freeze.check_audit(data)
    except pilot.PilotError as exc:
        print(f'{exc.code}: {exc}', file=sys.stderr)
        return 1
    if args.check:
        same = (ROOT / AUDIT).is_file() and (ROOT / AUDIT).read_text('utf-8') == render(data)
        print('audit.json equals a fresh build' if same else 'audit.json differs from a fresh build')
        return 0 if same else 1
    (ROOT / AUDIT).write_text(render(data), encoding='utf-8')
    print(f'wrote {AUDIT}: {len(data["cases"])} items')
    return 0


if __name__ == '__main__':
    sys.exit(main())
