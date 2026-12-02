# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-091 T011 freeze check (REQ-013, REQ-044, REQ-046 / SC-014, SC-046, SC-057): the 2x2 protocol.

    python -m scripts.spec091_freeze --check [--require-frozen]

reads `prompts/factorial-2x2/protocol.md` and, when present, its `FREEZE.json`, its item plan, items and label freeze.
It refuses, each with its own code and a nonzero exit, a protocol that omits any element the T011 task line names:
the within-item design, seeded interleaved blocks, the three named contrasts, a decisive cell (REQ-044; SC-046: a null
or placeholder cell is refused at the freeze), the preregistered description-only fallback, the T007 analysis (one of
`lightning_gate_b.ANALYSES`, with the T007 simulation record's sha256 pinned at the freeze), Holm over the two recall
main effects, false-positive noninferiority per effect, TOST on the interaction, H1 and H2, the REQ-046 futility
statement (floor 0.5, alpha 0.05, each 2x2 cell and the T018 lever-arm bounds read, the counting rules) and the SC-057
runner refusal.

On the draft (no `FREEZE.json`) the owner decisions still open (D1 decisive cell, D2 analysis) are reported with "not
frozen" and the check passes; ``--require-frozen`` fails until the freeze. Nothing here starts a host or a rollout.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

from agent_braid import lightning_gate_b as gate_b

ROOT = Path(__file__).resolve().parents[1]
SPEC = 'specs/091-invocation-gate'
SET_DIR = f'{SPEC}/prompts/factorial-2x2'
PROTOCOL = f'{SET_DIR}/protocol.md'
FREEZE = f'{SET_DIR}/FREEZE.json'
SIMULATION = ('T007', f'{SPEC}/evidence/sim-gate-b.json')
# Owner decisions the draft leaves open, as placeholders the freeze must replace.
PLACEHOLDERS = {'D1': ('DECISIVE-CELL-D1', 'decisiveCell'), 'D2': ('ANALYSIS-D2', 'analysis')}
DRAFT_MARK = 'Not frozen: this protocol is a draft for the T011 freeze.'


def contrast_text(plus, minus) -> str:
    return ' + '.join(f'`{c}`' for c in plus) + ' − ' + ' − '.join(f'`{c}`' for c in minus)


# Each element: (code, why, phrases that must all appear in the protocol text).
ELEMENTS = (
    ('freeze-within-item', 'the within-item design (REQ-013 (a))',
     ('**Within-item design.**', 'Every item runs in all four cells')),
    ('freeze-seeded-blocks', 'seeded interleaved blocks (REQ-013 (a))',
     ('**Seeded interleaved blocks.**', '`scheduleSeed`')),
    ('freeze-contrasts', 'the three named contrasts (REQ-013 (b))',
     ('## Named contrasts', '**Description main effect:**', contrast_text(*gate_b.CONTRASTS['description']),
      '**Hook main effect:**', contrast_text(*gate_b.CONTRASTS['hook']), '**Interaction:**',
      contrast_text(*gate_b.INTERACTION))),
    ('freeze-decisive-cell', 'the decisive cell (REQ-044)', ('## Decisive cell (REQ-044)', 'The decisive cell is')),
    ('freeze-fallback', 'the preregistered description-only fallback (REQ-013 (f))',
     ('## Description-only fallback', 'Preregistered here, before any data', f'`{gate_b.FALLBACK[1]}` against '
      f'`{gate_b.SHIPPED_CELL}`')),
    ('freeze-analysis', 'the T007 analysis (REQ-013 (c), REQ-018)', ('**T007 analysis.**', 'evidence/sim-gate-b.json')),
    ('freeze-holm', 'Holm over the two recall main effects (REQ-013 (c))',
     ('**Recall main effects, Holm.**', 'with Holm over the two')),
    ('freeze-fp-noninferiority', 'false-positive noninferiority per effect (REQ-037)',
     ('**False-positive noninferiority per effect.**', 'margin 0.10')),
    ('freeze-tost', 'TOST on the interaction (REQ-013 (d))', ('**Interaction, TOST.**', 'Two one-sided tests')),
    ('freeze-hypotheses', 'H1 and H2', ('## H1 and H2', '- **H1**', '- **H2**')),
    ('freeze-futility', 'the REQ-046 futility statement (floor, alpha, what is read, counting rules)',
     ('## REQ-046 futility rule', '**Floor:** 0.5', 'α = 0.05, unadjusted', '**Counting rules:**',
      '**Stop** if every bound read is below 0.5', '**continue** if any bound read is at or above 0.5',
      '**no outcome** if nothing gives a reading', 'a hook cell whose context never appears',
      *(f'`{c}`' for c in gate_b.CELLS), *(f'`{a}`' for a in gate_b.SCREENING_LEVERS),
      f'`{gate_b.SCREENING_REPORT.removeprefix(SPEC + "/")}`', 'its `futility.arms`', 'more than 10 %')),
    ('freeze-futility-refusal', 'the runner refusal after a stop (SC-057)',
     ('**Binding stop:**', 'the runner refuses each selection and held-out task (SC-057)',
      *gate_b.STOPPED_TASKS)),
)


class FreezeCheckError(ValueError):
    def __init__(self, message: str, code: str):
        super().__init__(f'{code}: {message}')
        self.code = code


def json_blocks(text: str) -> tuple[dict, dict, dict]:
    """The `gateB` block, the `factorial` block and the arm definition: the JSON blocks after `## Frozen blocks`."""
    parts = text.split('## Frozen blocks', 1)
    chunks = parts[-1].split('```json\n')[1:] if len(parts) == 2 else []
    if len(chunks) != 3:
        raise FreezeCheckError('protocol.md has no gateB block, factorial block and arm definition', 'freeze-shape')
    try:
        return tuple(json.loads(chunk.split('\n```')[0]) for chunk in chunks)
    except ValueError as exc:
        raise FreezeCheckError(f'a frozen block is not JSON: {exc}', 'freeze-shape') from exc


def check_text(text: str, *, frozen: bool) -> tuple[list[tuple[str, str]], list[str]]:
    """(problems as (code, message), owner decisions still open) of a 2x2 protocol text. ``frozen``: placeholders
    and null decisions are problems; otherwise they are reported open."""
    flat = ' '.join(text.split())  # phrases may wrap across lines
    problems = [(code, f'protocol.md omits {why}: missing {phrase!r}')
                for code, why, phrases in ELEMENTS for phrase in phrases if ' '.join(phrase.split()) not in flat]
    problems = list(dict.fromkeys(problems))
    try:
        gate_block, factorial, definition = json_blocks(text)
    except FreezeCheckError as exc:
        return problems + [(exc.code, str(exc))], []
    open_decisions = []
    stand_in = dict(gate_block)
    for decision, (mark, key) in PLACEHOLDERS.items():
        if gate_block.get(key) == mark or mark in text:
            open_decisions.append(decision)
        if gate_block.get(key) in (mark, None):
            code = 'freeze-decisive-cell' if key == 'decisiveCell' else 'freeze-analysis'
            if frozen or gate_block.get(key) is None:  # SC-046: a null decisive cell is refused even in the draft
                problems.append((code, f'gateB {key} is {gate_block.get(key)!r}: owner decision {decision} is '
                                       'not made (REQ-044, SC-046)' if key == 'decisiveCell' else
                                       f'gateB {key} is {gate_block.get(key)!r}: owner decision {decision} is not made'))
            stand_in[key] = 'use-case-first/present' if key == 'decisiveCell' else gate_b.ANALYSES[0]
    try:
        gate_b.GateBProtocol.parse(stand_in)
    except gate_b.GateBError as exc:
        code = ('freeze-analysis' if 'analysis' in str(exc) else
                'freeze-decisive-cell' if 'decisiveCell' in str(exc) else 'freeze-gate-block')
        problems.append((code, str(exc)))
    if not isinstance(factorial, dict) or factorial.get('schema') != gate_b.FACTORIAL_PROTOCOL_2X2_SCHEMA:
        problems.append(('freeze-factorial-block', 'the factorial block has not the 2x2 schema'))
        return problems, open_decisions
    if type(factorial.get('scheduleSeed')) is not int:
        problems.append(('freeze-seeded-blocks', 'the factorial block has no integer scheduleSeed'))
    if factorial.get('fallback') != list(gate_b.FALLBACK):
        problems.append(('freeze-fallback', f'the factorial fallback is not {list(gate_b.FALLBACK)}'))
    if factorial.get('futility') != gate_b.FUTILITY_BLOCK:
        problems.append(('freeze-futility', f'the factorial futility block is not {gate_b.FUTILITY_BLOCK}'))
    cells = definition.get('cells') if isinstance(definition, dict) else None
    if not isinstance(cells, dict) or set(cells) != set(gate_b.CELLS):
        problems.append(('freeze-arm-definition', f'the arm definition does not name the cells {gate_b.CELLS}'))
    if frozen:
        try:
            gate_b.FactorialProtocol.parse(factorial)
        except gate_b.GateBError as exc:
            problems.append(('freeze-factorial-block', str(exc)))
        if DRAFT_MARK in text:
            problems.append(('freeze-not-frozen', 'a frozen protocol still carries the draft status line'))
    return problems, open_decisions


def check_freeze_record(root: Path, text: str, record: dict) -> list[tuple[str, str]]:
    """The freeze record binds this text, its blocks and the T007 record (REQ-045)."""
    problems = []
    if record.get('protocolSha256') != hashlib.sha256(text.encode('utf-8')).hexdigest():
        problems.append(('freeze-protocol-sha', 'FREEZE.json does not pin these protocol bytes'))
    shas = set(re.findall(r'[0-9a-f]{64}', text))
    for key, parser in (('gateB', gate_b.GateBProtocol.parse), ('factorial', gate_b.FactorialProtocol.parse)):
        try:
            block = parser(record.get(key))
        except gate_b.GateBError as exc:
            problems.append(('freeze-decisive-cell' if 'decisiveCell' in str(exc) else f'freeze-{key.lower()}-block',
                             str(exc)))
            continue
        if block.sha256 not in shas:
            problems.append((f'freeze-{key.lower()}-block', f'the protocol does not carry the {key} block hash'))
        if key == 'gateB' and block.decisiveCell is None:
            problems.append(('freeze-decisive-cell', 'the frozen gateB block names no decisive cell (SC-046)'))
    task, path = SIMULATION
    sims = [e for e in record.get('simulationRecords') or () if isinstance(e, dict) and e.get('task') == task]
    sim_file = root / path
    if not sims or not sim_file.is_file() or sims[0].get('sha256') != hashlib.sha256(sim_file.read_bytes()).hexdigest() \
            or sims[0]['sha256'] not in shas:
        problems.append(('freeze-analysis', f'the freeze does not pin the {task} simulation record {path} sha256'))
    return problems


def check_items(root: Path) -> tuple[list[tuple[str, str]], list[str]]:
    """The item plan, items and label freeze via the T002 builder, when present."""
    from scripts import spec091_build_items as items_mod

    set_dir, notes, problems = root / SET_DIR, [], []
    try:
        items_mod.load_plan(set_dir)
        if (set_dir / 'v1/FREEZE.json').is_file():
            notes.append(f'label freeze {items_mod.verify(set_dir, 1)}')
        elif (set_dir / 'v1/items.json').is_file():
            notes.append(f'{len(items_mod.check_items(set_dir, 1, root=root)["items"])} items checked; '
                         'labels not frozen')
        else:
            notes.append('no items yet')
    except items_mod.ItemError as exc:
        problems.append(('freeze-items', str(exc)))
    return problems, notes


def check(root: Path = ROOT, *, require_frozen: bool = False, items: bool = True) -> dict:
    text = (root / PROTOCOL).read_text('utf-8')
    record_path = root / FREEZE
    frozen = record_path.is_file()
    problems, open_decisions = check_text(text, frozen=frozen)
    if frozen:
        problems += check_freeze_record(root, text, json.loads(record_path.read_text('utf-8')))
    elif require_frozen:
        problems.append(('freeze-not-frozen', f'{FREEZE} does not exist: the 2x2 protocol is not frozen'))
    notes = []
    if items:
        item_problems, notes = check_items(root)
        problems += item_problems
    return {'frozen': frozen, 'openDecisions': open_decisions, 'problems': problems, 'items': notes}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--check', action='store_true', required=True, help='check the 2x2 protocol (no rollout)')
    parser.add_argument('--require-frozen', action='store_true', help='fail unless the protocol is frozen')
    args = parser.parse_args(argv)
    value = check(ROOT, require_frozen=args.require_frozen)
    for code, message in value['problems']:
        print(message if message.startswith(f'{code}: ') else f'{code}: {message}', file=sys.stderr)
    state = 'frozen' if value['frozen'] else 'not frozen'
    decisions = ', '.join(value['openDecisions']) or 'none'
    print(f'{PROTOCOL}: {state}; owner decisions open: {decisions}; items: {"; ".join(value["items"]) or "-"}')
    if value['problems']:
        print(f'{len(value["problems"])} problem(s)', file=sys.stderr)
        return 1
    print('Structure checks pass.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
