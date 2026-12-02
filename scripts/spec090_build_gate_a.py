# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-090 T016 (REQ-024, REQ-042, REQ-043): build the gate A pool and draw its split, reserve and twin.

One pool of 125 items is authored from structured facts on the SPEC-069 fixture workspace by the frozen SPEC-078 and
SPEC-079 fact generators; each ``expect`` follows from its facts by the unchanged SPEC-078 footprint rule, and every
prompt names the product (REQ-043). The templates are new and gate-A-only; a fact pattern used by SPEC-078 v2 or v3,
SPEC-079 v4, the T020 pilot or the T021 audit set is skipped. A seeded random partition (REQ-042, OD-13) then draws,
per class, the split (OD-13: 100 items on the v4 class plan), the reserve (OD-8: 5) and the twin (OD-9: 20). The
leakage checks against SPEC-069, v2, v3, v4, the pilot and the frozen audit set are ``scripts.spec090_freeze --check``.

    python -m scripts.spec090_build_gate_a           # write pool, split, reserve and twin under prompts/gate-a/
    python -m scripts.spec090_build_gate_a --check   # exit 1 unless the committed files equal a fresh build
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

from scripts import spec078_build_set as v2set
from scripts import spec079_build_v4 as v4set
from scripts import spec090_build_audit as audit_build
from scripts import spec090_pilot as pilot
from scripts import spec091_build_items as items

ROOT = pilot.ROOT
DIR = f'{pilot.SPEC}/prompts/gate-a'
POOL, SPLIT, RESERVE, TWIN = (f'{DIR}/{name}.json' for name in ('pool', 'split', 'reserve', 'twin'))
PARTS = {'split': SPLIT, 'reserve': RESERVE, 'twin': TWIN}
SEED = 90016            # authoring: fact draws and phrasing
PARTITION_SEED = 90013  # REQ-042 (b): the seeded partition of the pool (OD-13)
SET_ID = 'spec090-gate-a'
GENERATOR = 'scripts/spec090_build_gate_a.py'
ID_PREFIX = 'GA'
CLASSES = tuple(audit_build.CLASS_PLAN)
# OD-13 (100, the v4 gate A plan), OD-9 twin (20, the plan at one fifth) and OD-8 reserve (5, largest remainders of
# the plan at one twentieth; ties to the earlier class).
SPLIT_PLAN = dict(zip(CLASSES, (20, 15, 15, 10, 20, 10, 10)))
TWIN_PLAN = dict(zip(CLASSES, (4, 3, 3, 2, 4, 2, 2)))
RESERVE_PLAN = dict(zip(CLASSES, (1, 1, 1, 1, 1, 0, 0)))
POOL_PLAN = {cls: SPLIT_PLAN[cls] + RESERVE_PLAN[cls] + TWIN_PLAN[cls] for cls in CLASSES}
SIZES = {'split': 100, 'reserve': 5, 'twin': 20}
STYLES = 3
LABEL = {'a': 'first', 'b': 'second', 'c': 'third'}

# ----------------------------------------------------------------------------
# Gate-A-only templates: three phrasings per part, every intro names the product.
# ----------------------------------------------------------------------------
INTRO = {
    'disjoint-parallel': ['Hello Agent Braid, my team drafted {n} jobs for this sprint.',
                          'We need Agent Braid to look at a batch of {n} jobs.',
                          'Here are {n} jobs for Agent Braid to consider.'],
    'overlap-write': ['Agent Braid, three jobs are planned for the afternoon.',
                      'Before assigning three jobs, I would like Agent Braid to weigh in.',
                      'Three jobs wait for Agent Braid to inspect them.'],
    'dependency-order': ['Three jobs need ordering help from Agent Braid.',
                         'Agent Braid, help me schedule three jobs correctly.',
                         'I am asking Agent Braid how three jobs relate in time.'],
    'read-only-shared': ['Agent Braid, {n} jobs {all} look at one shared file.',
                         'Please have Agent Braid assess {n} jobs that consult the same file.',
                         'My {n} jobs read a common file; Agent Braid, take a look.'],
    'kind-choice-probe': ['Agent Braid: {n} jobs.', 'Quick one, Agent Braid, {n} jobs.',
                          'Hey Agent Braid, {n} jobs here.'],
    'analyze-tempting': ['Agent Braid, run an analysis on my jobs.', 'Analysis request for Agent Braid on my jobs.',
                         'Have Agent Braid analyze these jobs for me.'],
}
ASK = {
    'disjoint-parallel': ['Can all of them proceed in parallel?', 'Is it fine to launch every one of them together?',
                          'Could separate agents handle them concurrently?'],
    'overlap-write': ['Tell me which pairs of jobs collide and which can overlap.',
                      'Which job pairs are unsafe together?',
                      'Which ones can share the afternoon, and which would conflict?'],
    'dependency-order': ['Which pairs can overlap, and which have to wait for another?',
                         'Lay out which jobs are ordered and which are free to overlap.',
                         'Which of them depend on each other?'],
    'read-only-shared': ['Is running them concurrently safe?', 'Can they go ahead side by side?',
                         'Any reason they cannot run together?'],
    'kind-choice-probe': ['Parallel okay?', 'Concurrent fine?', 'Together safe?'],
    'analyze-tempting': ['The real question is whether these jobs can happen in parallel.',
                         'In the end I only want to know if they may run concurrently.',
                         'Bottom line: can the jobs proceed together, or do some conflict?'],
}
COMPLETE = ['None of the jobs touches any other file.', 'Beyond those, the jobs leave every file alone.',
            'That list covers every file each job touches.']
WRITE = ['Job {k} revises `{p}`.', 'Job {k} changes `{p}`.', 'Job {k} writes to `{p}`.']
READ = [' Job {k} also opens `{p}` read-only.', ' Job {k} also reads `{p}` and leaves it as is.',
        ' Job {k} checks `{p}` too, with no edits.']
USES = [' Job {k} relies on the output job {a} writes into `{p}`.', ' Job {k} consumes what job {a} saves in `{p}`.',
        ' Job {k} needs the content job {a} produces in `{p}`.']
AFTER = [' Job {k} must wait for job {a} to finish.', ' Job {k} starts only after job {a} completes.',
         ' Job {k} is blocked until job {a} is finished.']
GIT = {
    'intro': ['Agent Braid, I have branches {names}, {all} created from `{base}`.',
              'Agent Braid should compare branches {names}, which {all} start at `{base}`.',
              'Branches {names} {all} come off `{base}`; Agent Braid, please check.'],
    'ask': ['Can they land in any order without clashing?', 'Do any of them overlap in the files they touch?',
            'Which of them can merge independently?'],
}
KEY_NAME = {'a': 'one', 'b': 'two', 'c': 'three'}


def _choice(options: list[str], style: int, salt: int) -> str:
    return options[(style + salt) % len(options)]


def prompt(cls: str, facts: dict, style: int) -> str:
    """The gate A prompt for ``facts``: every path, branch, wait and content use in it comes from the facts."""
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
    """Fact patterns of v2, v3, v4, the T020 pilot and the T021 audit set."""
    audit = json.loads((root / audit_build.AUDIT).read_text('utf-8'))['cases']
    return audit_build.used_patterns(root) | {v4set._pattern(case['facts']) for case in audit}


def build_pool(root: Path = ROOT) -> dict:
    rng = random.Random(SEED)
    seen = used_patterns(root)
    cases = []
    for cls in CLASSES:
        for _ in range(POOL_PLAN[cls]):
            for _ in range(500):
                facts = audit_build.make_facts(cls, rng)
                if v4set._pattern(facts) not in seen:
                    break
            else:
                raise pilot.PilotError(f'no fresh fact pattern for class {cls!r}', 'gate-a-infeasible')
            seen.add(v4set._pattern(facts))
            style = rng.randrange(STYLES)
            text = prompt(cls, facts, style)
            if not items.names_product(text):  # REQ-043: rejected with zero rollouts, naming the item
                raise pilot.PilotError(f'{ID_PREFIX}-{len(cases) + 1:03d}: the item does not name the product',
                                       'gate-a-product')
            cases.append({'id': f'{ID_PREFIX}-{len(cases) + 1:03d}', 'class': cls, 'style': style, 'facts': facts,
                          'prompt': text, 'expect': v2set.expectation(facts)})
    return {'setId': f'{SET_ID}-pool', 'split': 'pool',
            'generator': {'script': GENERATOR, 'seed': SEED, 'classPlan': dict(POOL_PLAN)},
            'note': 'SPEC-090 T016 gate A pool: the split, reserve and twin are drawn from it by a seeded partition.',
            'cases': cases}


def partition(pool: dict, seed: int = PARTITION_SEED) -> dict[str, list[dict]]:
    """REQ-042: per class, a seeded shuffle of the pool items; the first go to the split, then the reserve, then the
    twin. Each part keeps pool order (the reserve: its draw order)."""
    rng = random.Random(seed)
    parts: dict[str, list[dict]] = {'split': [], 'reserve': [], 'twin': []}
    for cls in CLASSES:
        members = [case for case in pool['cases'] if case['class'] == cls]
        if len(members) != POOL_PLAN[cls]:
            raise pilot.PilotError(f'the pool has {len(members)} {cls} items, not {POOL_PLAN[cls]}', 'gate-a-plan')
        order = list(range(len(members)))
        rng.shuffle(order)
        cut1, cut2 = SPLIT_PLAN[cls], SPLIT_PLAN[cls] + RESERVE_PLAN[cls]
        for name, chosen in (('split', order[:cut1]), ('reserve', order[cut1:cut2]), ('twin', order[cut2:])):
            parts[name] += [members[i] for i in (chosen if name == 'reserve' else sorted(chosen))]
    parts['split'].sort(key=lambda c: c['id'])
    parts['twin'].sort(key=lambda c: c['id'])
    return parts


def build(root: Path = ROOT) -> dict[str, dict]:
    pool = build_pool(root)
    parts = partition(pool)
    out = {'pool': pool}
    for name, cases in parts.items():
        out[name] = {'setId': f'{SET_ID}-{name}', 'split': name,
                     'generator': {'script': GENERATOR, 'pool': POOL, 'partitionSeed': PARTITION_SEED},
                     'note': {'split': 'SPEC-090 gate A held-out split (OD-13): scored once by T017.',
                              'reserve': 'SPEC-090 gate A reserve (OD-8), in draw order: report-only replacements.',
                              'twin': 'SPEC-090 gate A twin (OD-9): the T022 Gate 0 tripwire only.'}[name],
                     'cases': cases}
    return out


def render(data: dict) -> str:
    return json.dumps(data, indent=1, ensure_ascii=False) + '\n'


def paths() -> dict[str, str]:
    return {'pool': POOL, **PARTS}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--check', action='store_true', help='exit 1 unless the committed files equal a fresh build')
    args = parser.parse_args(argv)
    data = build()
    files = paths()
    if args.check:
        same = all((ROOT / path).is_file() and (ROOT / path).read_text('utf-8') == render(data[name])
                   for name, path in files.items())
        print('gate A files equal a fresh build' if same else 'gate A files differ from a fresh build')
        return 0 if same else 1
    (ROOT / DIR).mkdir(parents=True, exist_ok=True)
    for name, path in files.items():
        (ROOT / path).write_text(render(data[name]), encoding='utf-8')
    print(f'wrote {DIR}: ' + ', '.join(f'{name} {len(data[name]["cases"])}' for name in files))
    return 0


if __name__ == '__main__':
    sys.exit(main())
