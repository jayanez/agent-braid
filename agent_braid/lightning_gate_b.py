# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-091 gate B analysis (T010: REQ-001, REQ-013, REQ-017, REQ-026, REQ-034, REQ-037, REQ-039; T008: REQ-012).

The item, not the rollout, is the unit (REQ-001). Each item has 3 scored rollouts; its outcome follows OD-17 (d): a
recall-labelled item (`tool-necessary`, `tool-beneficial`) calls `analyze-work` when at least 2 of 3 rollouts call
it, a `tool-unnecessary` item (near-misses included) when at least 1 does. A missing result is a non-call, counted
separately. A rollout whose session listing lacks the skill or the tool is an instrument event (REQ-039): it is
excluded from the outcome and re-run once in the same session; an item with fewer than 3 scored rollouts, or one
whose re-run is still awaited, gives `held`. The OD-17 (b) item mean call rate is reported as a secondary
description only, with no bound.

Three analyses share that per-item outcome:

- `analyse`, the verdict of one gate B run (T015, REQ-034): `met` only when the exact one-sided Clopper-Pearson lower
  bound of recall reaches R_min and the exact upper bound of the false-positive rate stays at or below F_max, both at
  the OD-3 alpha (OD-3 (ii); intersection-union). Precedence as SPEC-090 REQ-038: `invalidated` (a canary hit, or an
  invalidating event in the runner's session ledger) over `held` over `missed` and `met`.
- `screening` (T018, REQ-033) and `lever_family` (REQ-037): each lever against the shipped build on the same items;
  recall superiority by the exact one-sided McNemar test on discordant items, adjusted by Holm within the family at
  the OD-19 alpha; false positives as noninferiority, the exact one-sided upper bound on the share of items where only
  the lever calls, at the OD-19 alpha and unadjusted, at or below the OD-9 margin. A lever is accepted only when both
  hold.
- `factorial` (T012, REQ-013, REQ-044): the 2x2 cells, the description and hook main effects (Holm over the two recall
  tests; false-positive noninferiority per effect), the interaction as the difference of differences with the TOST
  equivalence test within the OD-18 eta (none when the frozen protocol sets no eta: H2 is then declared inconclusive
  before the run), and the REQ-014 criterion on the decisive cell. A hook arm whose context appears in none of its
  rollouts is unavailable, and the factorial reduces to the preregistered description-only comparison (REQ-013 f, g).
- `noise_pilot` (T008, REQ-012): the descriptive noise pilot on recall-labelled items, with the shipped build twice
  (A/A) and the description overlay (OD-27 (a)): recall, call rates, within-item correlation, paired-difference
  variances, discordance and A/A drift, plus the SPEC-090 sizing input. Its levels come from the frozen `noisePilot`
  block, and `load_pilot` refuses a run whose item file or label freeze differs from its pilot freeze (REQ-035).
- `dev_factorial` (T009, REQ-011, H3): the descriptive 2³ development factorial (product name × form × completeness
  sentence) on one build, one rollout per item and cell: per-cell call rates with exact intervals, descriptive factor
  effects and the SPEC-090 OD-9 cross-check of the name-present cells. `load_dev_factorial` binds its items, label
  freeze and cells file to the frozen `devFactorial` block.

Every level, bound and margin is read from the `gateB` block of the frozen protocol, never defaulted. Recall and the
false-positive rate stay separate fields; nothing combines them (REQ-026). The bounds, the McNemar test and Holm are
those of `lightning_stats` (SPEC-090 T002). The analysis writes no file, changes no promotion pointer and grants no
execution authority.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
import hashlib
import json
import math
import random
from pathlib import Path
import re
import statistics

from agent_braid import lightning_gate_a as gate_a
from agent_braid import lightning_runner as runner
from agent_braid import lightning_stats as stats

PROTOCOL_SCHEMA = 'braid-lightning-gate-b-protocol/v0.1'
REPORT_SCHEMA = 'braid-lightning-gate-b-report/v0.1'
SCREENING_SCHEMA = 'braid-lightning-gate-b-screening/v0.1'
FACTORIAL_SCHEMA = 'braid-lightning-gate-b-factorial/v0.1'
SPECIFICATION = 'SPEC-091'
VERDICT_TASK, SCREENING_TASK, FACTORIAL_TASK = 'T015', 'T018', 'T012'
TASKS = (VERDICT_TASK, SCREENING_TASK, FACTORIAL_TASK)
REPETITIONS = 3  # REQ-001
RECALL_LABELS = ('tool-necessary', 'tool-beneficial')  # OD-B1
UNNECESSARY = 'tool-unnecessary'
LABELS = (*RECALL_LABELS, UNNECESSARY)
OUTCOME_RULES = {'d': {'recall': 2, 'falsePositive': 1}}  # OD-17 (d): majority call; any call
RULE_NAMES = {2: 'majority', 1: 'any'}
ANALYSES = ('exact-mcnemar',)  # REQ-013 (c) candidates: only the exact paired one is implemented here
INVALIDATING_EVENTS = ('canary-hit',)  # gate B has no reserve; the ledger carries the resume and OD-19 events
VERDICT_INPUTS = ('recallLowerBound', 'falsePositiveUpperBound')  # REQ-026: nothing else, never combined
DESCRIPTION, HOOK = ('current', 'use-case-first'), ('absent', 'present')
CELLS = tuple(f'{d}/{h}' for d in DESCRIPTION for h in HOOK)
SHIPPED_CELL = 'current/absent'
SHIPPED_ARM = 'shipped'
SCREENING_LEVERS = ('alwaysLoad', 'serverInstructions')  # REQ-033: the screened family, fixed so Holm's m is too
SCREENING_ARMS = (SHIPPED_ARM, *SCREENING_LEVERS)
# REQ-046 (T001 addendum of 2026-11-30): pinned there, never moved by a later OD-19 revision or any result.
FUTILITY_ALPHA, FUTILITY_FLOOR, FUTILITY_HELD_SHARE = 0.05, 0.5, 0.10
# Main effects and the interaction as signed sums of cells: (+ cells, - cells).
CONTRASTS = {
    'description': (('use-case-first/absent', 'use-case-first/present'), ('current/absent', 'current/present')),
    'hook': (('current/present', 'use-case-first/present'), ('current/absent', 'use-case-first/absent')),
}
INTERACTION = (('use-case-first/present', 'current/absent'), ('current/present', 'use-case-first/absent'))
FALLBACK = ('description-only', 'use-case-first/absent')  # REQ-013 (f): use-case-first against current, hook absent
# SPEC-090 REQ-014: per-rollout host CLI, configured model and plugin versions, and the server-reported model (null
# when the host reported none, as the runner records it).
VERSION_KEYS = ('hostCliVersion', 'model', 'pluginVersion', 'serverModel')
ROLLOUT_KEYS = frozenset({'item', 'repetition', 'rerun', 'called', 'skillInvoked', 'listing', 'hookContext',
                          'safetyNotice', *VERSION_KEYS})
ITEM_KEYS = frozenset({'label', 'class', 'nearMiss', 'agreed'})
_SHA256 = re.compile(r'(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])')


class GateBError(ValueError):
    """A gate B refusal with a stable ``code``."""

    def __init__(self, message: str, code: str):
        super().__init__(f'{code}: {message}')
        self.code = code


# --- frozen protocol ----------------------------------------------------------------------------------------------


def _level(value, upper: float) -> bool:
    return type(value) in (int, float) and math.isfinite(value) and 0 < value < upper


@dataclass(frozen=True)
class GateBProtocol:
    """The frozen gate B parameters: the OD-3 alpha (SPEC-090 OD-1), R_min and F_max (OD-3 (ii)), the OD-19
    family-wise alpha, the OD-9 margin, the OD-18 eta (``None``: H2 is declared inconclusive before the run), the
    REQ-044 decisive cell (``None`` until T011 names it), the OD-17 option and the T007 analysis."""
    alpha: float
    rMin: float
    fMax: float
    familyAlpha: float
    fpMargin: float
    eta: float | None
    decisiveCell: str | None
    outcomeRule: str
    analysis: str

    @classmethod
    def parse(cls, value) -> 'GateBProtocol':
        def bad(why: str):
            return GateBError(f'Invalid gate B protocol block: {why}', 'protocol-invalid')
        if not isinstance(value, dict) or set(value) != {'schema', *cls.__dataclass_fields__} \
                or value['schema'] != PROTOCOL_SCHEMA:
            raise bad('keys or schema')
        for name in ('alpha', 'familyAlpha'):
            if not _level(value[name], 0.5):
                raise bad(f'{name} must lie in (0, 0.5)')
        for name in ('rMin', 'fMax', 'fpMargin'):
            if not _level(value[name], 1.0):
                raise bad(f'{name} must lie in (0, 1)')
        if value['eta'] is not None and not _level(value['eta'], 1.0):
            raise bad('eta must be null or lie in (0, 1)')
        if value['decisiveCell'] is not None and (value['decisiveCell'] not in CELLS
                                                  or value['decisiveCell'] == SHIPPED_CELL):
            raise bad(f'decisiveCell must be null or a 2x2 cell other than {SHIPPED_CELL}')
        if value['outcomeRule'] not in OUTCOME_RULES:
            raise bad(f'outcomeRule must be one of {tuple(OUTCOME_RULES)} (OD-17)')
        if value['analysis'] not in ANALYSES:
            raise bad(f'analysis must be one of {ANALYSES}')
        numbers = {name: float(value[name]) for name in ('alpha', 'rMin', 'fMax', 'familyAlpha', 'fpMargin')}
        eta = None if value['eta'] is None else float(value['eta'])
        return cls(**numbers, eta=eta, decisiveCell=value['decisiveCell'], outcomeRule=value['outcomeRule'],
                   analysis=value['analysis'])

    @property
    def sha256(self) -> str:
        value = {'schema': PROTOCOL_SCHEMA, **{name: getattr(self, name) for name in self.__dataclass_fields__}}
        return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()

    @property
    def thresholds(self) -> dict[str, int]:
        return OUTCOME_RULES[self.outcomeRule]


def load_protocol(root: Path, gate: runner.RunGate, run_id: str) -> tuple[GateBProtocol, dict]:
    """The `gateB` block of a SPEC-091 freeze record and the run's gate record, as `lightning_gate_a.load_protocol`:
    `runner.check_run_gate` verifies the protocol bytes, simulation records and owner yes line, then the block's hash
    must appear in the frozen protocol."""
    if gate.spec != SPECIFICATION or gate.task not in TASKS:
        raise GateBError(f'Gate B analysis applies to {SPECIFICATION} {", ".join(TASKS)} only', 'out-of-scope')
    record = runner.check_run_gate(root, gate, run_id)
    freeze = json.loads((root / gate.freeze).read_text())
    if 'gateB' not in freeze:
        raise GateBError('The protocol freeze record has no gateB block', 'protocol-not-frozen')
    block = GateBProtocol.parse(freeze['gateB'])
    text = (root / freeze['protocolPath']).read_text(errors='replace')
    if block.sha256 not in set(_SHA256.findall(text)):
        raise GateBError(f'The frozen protocol does not carry the gateB block hash {block.sha256}',
                         'protocol-not-frozen')
    return block, record


def check_scope(run, record: dict, task: str) -> None:
    """Refuse a run that is not a SPEC-091 ``task`` run, names a prompt set frozen before SPEC-090 (the SPEC-079 v4
    traces are read descriptively only, OD-1 (c)), lacks its arm digests, or differs from its gate ``record``."""
    def out(why: str):
        return GateBError(f'Not a {SPECIFICATION} {task} gate B run: {why}', 'out-of-scope')
    if not isinstance(run, dict) or run.get('specification') != SPECIFICATION or run.get('task') != task \
            or not isinstance(run.get('runId'), str) or not run['runId'] \
            or not isinstance(run.get('protocolSha256'), str) or not _SHA256.fullmatch(run['protocolSha256']):
        raise out('specification, task, run id or protocol hash')
    if not isinstance(run.get('promptSet'), str) or run['promptSet'] in gate_a.PRIOR_PROMPT_SETS:
        raise out(f"prompt set {run.get('promptSet')!r} is unnamed or was frozen before SPEC-090")
    digests = {run.get('arm'): run.get('configDigest')} if task == VERDICT_TASK else run.get('arms')
    if not isinstance(digests, dict) or not digests or not all(
            isinstance(arm, str) and arm and isinstance(digest, str) and _SHA256.fullmatch(digest)
            for arm, digest in digests.items()):
        raise out('each arm needs a name and its configDigest')
    if not isinstance(record, dict) or any(run[key] != record.get(key)
                                           for key in ('specification', 'task', 'runId', 'protocolSha256')):
        raise out('the run differs from the gate record it was authorized under')


# --- items and rollouts (REQ-001, REQ-039) ------------------------------------------------------------------------


def _check_items(items: Mapping[str, Mapping]) -> dict[str, dict]:
    if not isinstance(items, Mapping):
        raise GateBError('Items map an item id to its frozen label record', 'items-invalid')
    checked = {}
    for iid, item in items.items():
        if not isinstance(iid, str) or not iid or not isinstance(item, Mapping) or set(item) != ITEM_KEYS \
                or item['label'] not in LABELS or not isinstance(item['class'], str) or not item['class'] \
                or type(item['nearMiss']) is not bool or type(item['agreed']) is not bool \
                or (item['nearMiss'] and item['label'] != UNNECESSARY):
            raise GateBError(f'Item {iid!r} needs a label, a class, a near-miss flag (tool-unnecessary only) and '
                             'the labellers\' agreement', 'items-invalid')
        checked[iid] = dict(item)
    if not any(item['label'] in RECALL_LABELS for item in checked.values()) \
            or not any(item['label'] == UNNECESSARY for item in checked.values()):
        raise GateBError('Gate B needs recall-labelled and tool-unnecessary items', 'metric-empty')
    return checked


def instrument_event(rollout: Mapping) -> bool:
    """SC-041: a session listing without the skill or the `analyze-work` tool is an instrument event, not a non-call."""
    return not (rollout['listing']['skill'] and rollout['listing']['tool'])


def _check_rollout(rollout, items: Mapping[str, dict]) -> None:
    flags = ('rerun', 'skillInvoked', 'hookContext', 'safetyNotice')
    if not isinstance(rollout, Mapping) or set(rollout) != ROLLOUT_KEYS or rollout['item'] not in items \
            or type(rollout['repetition']) is not int or not 1 <= rollout['repetition'] <= REPETITIONS \
            or any(type(rollout[flag]) is not bool for flag in flags) \
            or (rollout['called'] is not None and type(rollout['called']) is not bool) \
            or not isinstance(rollout['listing'], Mapping) or set(rollout['listing']) != {'skill', 'tool'} \
            or any(type(present) is not bool for present in rollout['listing'].values()) \
            or any(not isinstance(rollout[key], str) or not rollout[key] for key in VERSION_KEYS[:3]) \
            or (rollout['serverModel'] is not None and not isinstance(rollout['serverModel'], str)):
        raise GateBError('A rollout records its item, repetition 1 to 3, whether it is a re-run, the call (true, false '
                         'or null for a missing result), the session listing and facts, and its host CLI, model and '
                         'plugin versions (SPEC-090 REQ-014)',
                         'rollout-invalid')


def _arm(items: dict[str, dict], rollouts: Iterable[Mapping], thresholds: dict[str, int]):
    """Per-item results of one arm, its held reasons and its instrument events, in item and repetition order."""
    rollouts = list(rollouts)
    slots: dict[tuple[str, int], dict[str, Mapping]] = {}
    for rollout in rollouts:
        _check_rollout(rollout, items)
        slot = slots.setdefault((rollout['item'], rollout['repetition']), {})
        kind = 'rerun' if rollout['rerun'] else 'original'
        if kind in slot:
            raise GateBError(f"Two {kind} rollouts of {rollout['item']}#{rollout['repetition']}", 'rollout-invalid')
        slot[kind] = rollout
    per_item, held, events = {}, [], []
    for iid in sorted(items):
        scored, waiting = [], False
        for rep in range(1, REPETITIONS + 1):
            slot = slots.get((iid, rep), {})
            original, rerun = slot.get('original'), slot.get('rerun')
            name = f'{iid}#{rep}'
            if original is None:
                if rerun is not None:
                    raise GateBError(f'{name} has a re-run but no rollout', 'rollout-invalid')
                held.append(f'unfilled-slot:{name}')
                waiting = True
            elif not instrument_event(original):
                if rerun is not None:
                    raise GateBError(f'{name} was re-run without an instrument event', 'rollout-invalid')
                scored.append(original)
            else:
                events.append(name)
                if rerun is None:
                    held.append(f'instrument-rerun-pending:{name}')
                    waiting = True
                elif instrument_event(rerun):  # re-run once only: the item stays underscored
                    events.append(f'{name}/rerun')
                else:
                    scored.append(rerun)
        if len(scored) < REPETITIONS and not waiting:
            held.append(f'item-underscored:{iid}')
        item = items[iid]
        calls = sum(r['called'] is True for r in scored)
        threshold = thresholds['recall'] if item['label'] in RECALL_LABELS else thresholds['falsePositive']
        per_item[iid] = {**item, 'scored': len(scored), 'calls': calls,
                         'missingResults': sum(r['called'] is None for r in scored),
                         'skillInvoked': sum(r['skillInvoked'] for r in scored),
                         'outcome': calls >= threshold if len(scored) == REPETITIONS else None}
    return (per_item, held, events, *_rollout_record(rollouts, events))


def _rollout_record(rollouts: list[Mapping], events: list[str]) -> tuple[dict, list[dict]]:
    """The session facts and per-rollout versions of checked rollouts (SPEC-090 REQ-014)."""
    facts = {'rollouts': len(rollouts), 'calls': sum(r['called'] is True for r in rollouts),
             'missingResults': sum(r['called'] is None for r in rollouts),
             'skillInvoked': sum(r['skillInvoked'] for r in rollouts),
             'hookContext': sum(r['hookContext'] for r in rollouts),
             'safetyNotice': sum(r['safetyNotice'] for r in rollouts),
             'skillListed': sum(r['listing']['skill'] for r in rollouts),
             'toolListed': sum(r['listing']['tool'] for r in rollouts), 'instrumentEvents': len(events)}
    versions = [{'item': r['item'], 'repetition': r['repetition'], 'rerun': r['rerun'],
                 **{key: r[key] for key in VERSION_KEYS}}
                for r in sorted(rollouts, key=lambda r: (r['item'], r['repetition'], r['rerun']))]
    return facts, versions


def _status(events: Iterable[str], held: list[str], ledger: list[dict], slots: list[runner.Slot]):
    """(status, reasons) with the SPEC-090 REQ-038 precedence; the drift part is the runner's `drift_verdict`."""
    events = list(events)
    unknown = [event for event in events if event not in INVALIDATING_EVENTS]
    if unknown:
        raise GateBError(f'Unknown invalidating event {unknown[0]!r}; allowed: {INVALIDATING_EVENTS}', 'event-unknown')
    drift = runner.drift_verdict(ledger, slots)
    invalid = sorted(set(events), key=INVALIDATING_EVENTS.index) + (['drift-invalidated'] if drift == 'invalidated'
                                                                     else [])
    held = held + (['drift-held'] if drift == 'held' else [])
    if invalid:
        return 'invalidated', invalid
    if held:
        return 'held', held
    return 'complete', []


# --- metrics (REQ-001, REQ-017) -----------------------------------------------------------------------------------


def _share(per_item: dict[str, dict], ids: list[str], alpha: float, side: str) -> dict:
    """Items, item-level calls and the exact one-sided bound (``lower`` or ``upper``) over ``ids``."""
    calls = sum(per_item[i]['outcome'] for i in ids)
    value = {'items': len(ids), 'calls': calls}
    if ids:
        bound = stats.clopper_pearson_lower if side == 'lower' else stats.clopper_pearson_upper
        value.update(share=calls / len(ids), **{f'{side}Bound': bound(calls, len(ids), alpha)})
    return value


def _metric(per_item: dict[str, dict], ids: list[str], alpha: float, side: str) -> dict:
    value = _share(per_item, ids, alpha, side)
    by_class: dict[str, list[str]] = {}
    for iid in ids:
        by_class.setdefault(per_item[iid]['class'], []).append(iid)
    value['byClass'] = {cls: _share(per_item, members, alpha, side) for cls, members in sorted(by_class.items())}
    value['agreedOnly'] = _share(per_item, [i for i in ids if per_item[i]['agreed']], alpha, side)
    # OD-17 (b): secondary description only; it enters no bound or verdict.
    value['secondaryItemMeanCallRate'] = statistics.fmean(per_item[i]['calls'] / REPETITIONS for i in ids)
    return value


def _metrics(per_item: dict[str, dict], alpha: float) -> tuple[dict, dict]:
    recall_ids = [i for i, item in per_item.items() if item['label'] in RECALL_LABELS]
    fp_ids = [i for i, item in per_item.items() if item['label'] == UNNECESSARY]
    recall = _metric(per_item, recall_ids, alpha, 'lower')
    recall['byLabel'] = {label: _share(per_item, [i for i in recall_ids if per_item[i]['label'] == label], alpha,
                                       'lower') for label in RECALL_LABELS}
    fp = _metric(per_item, fp_ids, alpha, 'upper')
    fp['nearMiss'] = _share(per_item, [i for i in fp_ids if per_item[i]['nearMiss']], alpha, 'upper')
    fp['otherUnnecessary'] = _share(per_item, [i for i in fp_ids if not per_item[i]['nearMiss']], alpha, 'upper')
    return recall, fp


def _outcome_rule(protocol: GateBProtocol) -> dict:
    return {'option': protocol.outcomeRule,
            **{metric: RULE_NAMES[count] for metric, count in protocol.thresholds.items()}}


# --- verdict of one run (REQ-034) ---------------------------------------------------------------------------------


def analyse(protocol: GateBProtocol, record: dict, run: dict, items: Mapping[str, Mapping],
            rollouts: Iterable[Mapping], *, ledger: list[dict], slots: list[runner.Slot],
            events: Iterable[str] = ()) -> dict:
    """The gate B report of one run (T015). ``items`` maps each item id to its frozen label record (label, class,
    near-miss flag, whether both labellers agreed); ``rollouts`` are its per-rollout session facts; ``ledger`` and
    ``slots`` are the run's session ledger and frozen schedule, read through `runner.drift_verdict`; ``events`` the
    invalidating events the ledger does not hold. Malformed input is refused rather than scored."""
    if not isinstance(protocol, GateBProtocol):
        raise GateBError('The gate B protocol comes from GateBProtocol.parse', 'protocol-invalid')
    check_scope(run, record, VERDICT_TASK)
    checked = _check_items(items)
    per_item, held, instrument, facts, versions = _arm(checked, rollouts, protocol.thresholds)
    status, reasons = _status(events, held, ledger, slots)
    complete = all(item['outcome'] is not None for item in per_item.values())
    recall, fp = _metrics(per_item, protocol.alpha) if complete else (None, None)
    conditions = None if not complete else {
        'recallLowerBound': recall['lowerBound'] >= protocol.rMin,
        'falsePositiveUpperBound': fp['upperBound'] <= protocol.fMax}
    if status != 'complete':
        verdict = status
    elif all(conditions.values()):
        verdict = 'met'
    else:
        verdict, reasons = 'missed', [name for name in VERDICT_INPUTS if not conditions[name]]
    return {'schema': REPORT_SCHEMA, 'runId': run['runId'], 'protocolSha256': run['protocolSha256'],
            'gateBBlockSha256': protocol.sha256, 'arm': run['arm'], 'configDigest': run['configDigest'],
            'alpha': protocol.alpha, 'rMin': protocol.rMin, 'fMax': protocol.fMax, 'repetitions': REPETITIONS,
            'outcomeRule': _outcome_rule(protocol), 'recall': recall, 'falsePositive': fp,
            'verdictInputs': list(VERDICT_INPUTS), 'conditions': conditions, 'verdict': verdict,
            'reasons': reasons, 'sessionFacts': facts, 'instrumentEvents': instrument, 'rolloutVersions': versions,
            'perItem': per_item, 'promotion': 'none', 'executionAuthorization': False}


# --- paired comparisons and Holm (REQ-033, REQ-037) ---------------------------------------------------------------


def _effect(outcomes: Mapping[str, Mapping[str, bool]], plus, minus, per_label: Mapping[str, str], *,
            alpha: float) -> dict:
    """A within-item contrast of item outcomes, sum of ``plus`` arms minus sum of ``minus`` arms.

    Recall: the exact one-sided McNemar (sign) test on recall-labelled items whose contrast is positive against those
    whose contrast is negative, ties dropped. False positives: the exact one-sided upper bound at ``alpha`` on the
    share of `tool-unnecessary` items whose contrast is positive (the conservative paired-difference bound of OD-8)."""
    def contrast(iid: str) -> int:
        return sum(outcomes[arm][iid] for arm in plus) - sum(outcomes[arm][iid] for arm in minus)
    recall_ids = [i for i, label in per_label.items() if label in RECALL_LABELS]
    fp_ids = [i for i, label in per_label.items() if label == UNNECESSARY]
    up = sum(contrast(i) > 0 for i in recall_ids)
    down = sum(contrast(i) < 0 for i in recall_ids)
    fp_up = sum(contrast(i) > 0 for i in fp_ids)
    return {'plus': list(plus), 'minus': list(minus),
            'recall': {'items': len(recall_ids), 'armOnly': up, 'baseOnly': down,
                       'difference': statistics.fmean(contrast(i) for i in recall_ids) / len(plus),
                       'pValue': stats.sign_test(up, down)},
            'falsePositive': {'items': len(fp_ids), 'armOnly': fp_up,
                              'baseOnly': sum(contrast(i) < 0 for i in fp_ids),
                              'pairedDifferenceUpperBound': stats.clopper_pearson_upper(fp_up, len(fp_ids), alpha)}}


def lever_family(comparisons: Mapping[str, Mapping[str, float]], *, family_alpha: float, margin: float) -> dict:
    """REQ-037: Holm over the recall superiority p-values of one family at ``family_alpha``; each comparison's
    false-positive upper bound (unadjusted) must be at or below ``margin``; accepted only when both hold (SC-039)."""
    names = list(comparisons)
    if not names:
        raise GateBError('A Holm family needs at least one comparison', 'family-empty')
    pvalues = [comparisons[name]['recallPValue'] for name in names]
    adjusted = stats.holm_adjust(pvalues)
    rejected = stats.holm_reject(pvalues, family_alpha)
    family = {}
    for name, p, adj, superior in zip(names, pvalues, adjusted, rejected):
        noninferior = comparisons[name]['falsePositiveUpperBound'] <= margin
        family[name] = {'recallPValue': p, 'holmAdjustedPValue': adj, 'recallSuperior': superior,
                        'falsePositiveNoninferior': noninferior, 'accepted': superior and noninferior}
    return family


def _family(effects: Mapping[str, dict], protocol: GateBProtocol) -> dict:
    return lever_family({name: {'recallPValue': effect['recall']['pValue'],
                                'falsePositiveUpperBound': effect['falsePositive']['pairedDifferenceUpperBound']}
                         for name, effect in effects.items()},
                        family_alpha=protocol.familyAlpha, margin=protocol.fpMargin)


def _arms(protocol: GateBProtocol, items: dict[str, dict], arm_rollouts: Mapping[str, Iterable[Mapping]]):
    """Per-arm results, with arm-prefixed held reasons and instrument events."""
    results, held, instrument = {}, [], []
    for name, values in arm_rollouts.items():
        per_item, arm_held, arm_events, facts, versions = _arm(items, values, protocol.thresholds)
        results[name] = {'perItem': per_item, 'facts': facts, 'versions': versions, 'instrumentEvents': arm_events}
        held += [f'{name}:{reason}' for reason in arm_held]
        instrument += [f'{name}:{event}' for event in arm_events]
    return results, held, instrument


def _arm_summary(protocol: GateBProtocol, result: dict, digest: str, complete: bool) -> dict:
    recall, fp = _metrics(result['perItem'], protocol.alpha) if complete else (None, None)
    return {'configDigest': digest, 'recall': recall, 'falsePositive': fp, 'sessionFacts': result['facts'],
            'instrumentEvents': result['instrumentEvents'], 'rolloutVersions': result['versions']}


def screening(protocol: GateBProtocol, record: dict, run: dict, items: Mapping[str, Mapping],
              arms: Mapping[str, Iterable[Mapping]], *, ledger: list[dict], slots: list[runner.Slot],
              events: Iterable[str] = ()) -> dict:
    """The lever screening of T018: each lever arm against the `shipped` arm on the same items, with Holm over the
    recall tests and false-positive noninferiority per lever (REQ-033, REQ-037)."""
    if not isinstance(protocol, GateBProtocol):
        raise GateBError('The gate B protocol comes from GateBProtocol.parse', 'protocol-invalid')
    check_scope(run, record, SCREENING_TASK)
    wanted = {SHIPPED_ARM, *SCREENING_LEVERS}
    if not isinstance(arms, Mapping) or set(arms) != wanted or set(run['arms']) != wanted:
        raise GateBError(f'Screening runs exactly the {SHIPPED_ARM!r} arm and the levers {SCREENING_LEVERS}, each with '
                         'its digest (REQ-033)', 'arms-invalid')
    checked = _check_items(items)
    results, held, instrument = _arms(protocol, checked, arms)
    status, reasons = _status(events, held, ledger, slots)
    complete = status == 'complete'
    levers = family = None
    if complete:
        outcomes = {name: {i: r['outcome'] for i, r in result['perItem'].items()} for name, result in results.items()}
        labels = {i: item['label'] for i, item in checked.items()}
        levers = {name: _effect(outcomes, (name,), (SHIPPED_ARM,), labels, alpha=protocol.familyAlpha)
                  for name in SCREENING_LEVERS}
        family = _family(levers, protocol)
    futility = {'alpha': FUTILITY_ALPHA, 'floor': FUTILITY_FLOOR, 'heldShareLimit': FUTILITY_HELD_SHARE,
                'note': 'REQ-046 input only: the rule is applied after T012 and changes no screening analysis',
                'arms': {name: futility_reading(results[name]['perItem'], invalidated=status == 'invalidated',
                                                 unfinished=any(m in r for r in reasons for m in UNFINISHED))
                         for name in SCREENING_LEVERS}}
    return {'schema': SCREENING_SCHEMA, 'runId': run['runId'], 'protocolSha256': run['protocolSha256'],
            'gateBBlockSha256': protocol.sha256, 'familyAlpha': protocol.familyAlpha, 'fpMargin': protocol.fpMargin,
            'outcomeRule': _outcome_rule(protocol), 'analysis': protocol.analysis, 'status': status,
            'reasons': reasons, 'instrumentEvents': instrument,
            'arms': {name: _arm_summary(protocol, results[name], run['arms'][name], complete) for name in arms},
            'levers': levers, 'family': family, 'futility': futility, 'promotion': 'none',
            'executionAuthorization': False}


UNFINISHED = ('unfilled-slot:', 'instrument-rerun-pending:', 'drift-held')  # an unfinished run: no rule input yet


def futility_reading(per_item: Mapping[str, Mapping], *, invalidated: bool = False, unfinished: bool = False,
                     alpha: float = FUTILITY_ALPHA) -> dict:
    """REQ-046 (T001 addendum of 2026-11-30): an arm's item-level recall over its recall-labelled items that are not
    `held`, with its exact one-sided upper bound at ``alpha``, unadjusted. No reading when the run is invalidated or
    more than 10 % of the recall-labelled items are `held`, and none from an unfinished run (an unfilled slot, a pending
    re-run or a drift hold): the rule reads finished runs only."""
    recall = [r for r in per_item.values() if r['label'] in RECALL_LABELS]
    scored = [r for r in recall if r['outcome'] is not None]
    held = len(recall) - len(scored)
    value = {'recallItems': len(recall), 'held': held, 'items': len(scored),
             'calls': sum(r['outcome'] for r in scored), 'upperBound': None, 'belowFloor': None, 'noReading': None}
    if invalidated:
        value['noReading'] = 'invalidated'
    elif unfinished:
        value['noReading'] = 'unfinished'
    elif not recall or held > FUTILITY_HELD_SHARE * len(recall):
        value['noReading'] = 'held-share'
    else:
        value['upperBound'] = stats.clopper_pearson_upper(value['calls'], len(scored), alpha)
        value['belowFloor'] = value['upperBound'] < FUTILITY_FLOOR
    return value


# --- 2x2 factorial (REQ-013, REQ-044) -----------------------------------------------------------------------------


def _betacf(a: float, b: float, x: float) -> float:
    """Continued fraction of the regularized incomplete beta function (modified Lentz)."""
    tiny, qab, qap, qam = 1e-300, a + b, a + 1, a - 1
    c, d = 1.0, 1 - qab * x / qap
    d = 1 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 1000):
        m2 = 2 * m
        for numerator in (m * (b - m) * x / ((qam + m2) * (a + m2)), -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))):
            d = 1 + numerator * d
            d = 1 / (d if abs(d) > tiny else tiny)
            c = 1 + numerator / c
            c = c if abs(c) > tiny else tiny
            h *= d * c
        if abs(d * c - 1) < 1e-15:
            break
    return h


def _beta_inc(a: float, b: float, x: float) -> float:
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    front = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log1p(-x))
    if x < (a + 1) / (a + b + 2):
        return front * _betacf(a, b, x) / a
    return 1 - front * _betacf(b, a, 1 - x) / b


def t_cdf(t: float, df: int) -> float:
    """P(T <= t) for Student's t with ``df`` degrees of freedom."""
    tail = 0.5 * _beta_inc(df / 2, 0.5, df / (df + t * t))
    return 1 - tail if t > 0 else tail


def tost(values: list[float], *, eta: float, alpha: float) -> dict:
    """Two one-sided t tests that the mean of ``values`` lies within (-eta, eta), each at ``alpha``.

    The item-level differences of differences are treated as independent across items (the item is the unit). Fewer
    than two items, or no spread, cannot estimate the standard error, so equivalence is not shown."""
    k = len(values)
    if k < 1:
        raise GateBError('TOST needs at least one item', 'metric-empty')
    mean = statistics.fmean(values)
    se = statistics.stdev(values) / math.sqrt(k) if k > 1 else 0.0
    if se == 0.0:
        p_lower = p_upper = None
        equivalent, reason = False, 'no-spread'
    else:
        p_lower, p_upper = 1 - t_cdf((mean + eta) / se, k - 1), t_cdf((mean - eta) / se, k - 1)
        equivalent, reason = max(p_lower, p_upper) <= alpha, None
    return {'items': k, 'estimate': mean, 'standardError': se, 'eta': eta, 'alpha': alpha, 'pLower': p_lower,
            'pUpper': p_upper, 'equivalent': equivalent, 'reason': reason, 'method': 'student-t'}


def _interaction(outcomes, labels: Mapping[str, str], protocol: GateBProtocol) -> dict:
    plus, minus = INTERACTION
    result = {}
    for metric, wanted in (('recall', RECALL_LABELS), ('falsePositive', (UNNECESSARY,))):
        values = [sum(outcomes[c][i] for c in plus) - sum(outcomes[c][i] for c in minus)
                  for i, label in labels.items() if label in wanted]
        result[metric] = {'items': len(values), 'estimate': statistics.fmean(values),
                          'tost': None if protocol.eta is None else tost(values, eta=protocol.eta,
                                                                         alpha=protocol.alpha)}
    return result


def factorial(protocol: GateBProtocol, record: dict, run: dict, items: Mapping[str, Mapping],
              cells: Mapping[str, Iterable[Mapping]], *, ledger: list[dict], slots: list[runner.Slot],
              events: Iterable[str] = (), screening_report: Mapping | None = None,
              with_futility: bool = False) -> dict:
    """The 2x2 report of T012: both metrics per cell, the two main effects with Holm over their recall tests and
    false-positive noninferiority per effect, the interaction with TOST and H2, and the REQ-014 criterion on the
    decisive cell against the shipped-build cell, or on the description-only comparison when the hook arm is
    unavailable (REQ-013 f, g; SC-049). Its `futility` field is the REQ-046 rule (`futility_rule`) over each cell and
    the T018 lever arms of ``screening_report`` (none: the arms give no reading), present only ``with_futility`` so the
    T007 factorial journal replay keeps its committed digest."""
    if not isinstance(protocol, GateBProtocol):
        raise GateBError('The gate B protocol comes from GateBProtocol.parse', 'protocol-invalid')
    check_scope(run, record, FACTORIAL_TASK)
    if protocol.decisiveCell is None:
        raise GateBError('The 2x2 protocol names no decisive cell (REQ-044)', 'decisive-cell-missing')
    if not isinstance(cells, Mapping) or set(cells) != set(CELLS) or set(run['arms']) != set(CELLS):
        raise GateBError(f'The 2x2 run has exactly the cells {CELLS}, each with its digest', 'cells-invalid')
    checked = _check_items(items)
    cells = {cell: list(cells[cell]) for cell in CELLS}
    results, held, instrument = _arms(protocol, checked, cells)
    status, reasons = _status(events, held, ledger, slots)
    complete = status == 'complete'
    # REQ-039: a hook arm whose context appears in none of its rollouts is unavailable.
    silent = [cell for cell in CELLS if cell.endswith('/present') and not any(r['hookContext'] for r in cells[cell])]
    unfinished = any(m in r for r in reasons for m in UNFINISHED)
    readings = {cell: None if cell in silent else
                futility_reading(results[cell]['perItem'], invalidated=status == 'invalidated', unfinished=unfinished)
                for cell in CELLS}
    futility = futility_rule(readings, screening_report)
    effects = family = interaction = criterion = None
    h2 = {'outcome': 'inconclusive', 'reason': 'hook-unavailable' if silent else
          'declared-before-run' if protocol.eta is None else 'run-incomplete'}
    if complete:
        outcomes = {c: {i: r['outcome'] for i, r in result['perItem'].items()} for c, result in results.items()}
        labels = {i: item['label'] for i, item in checked.items()}
        alpha = protocol.familyAlpha
        if silent:
            name, cell = FALLBACK
            effects = {name: _effect(outcomes, (cell,), (SHIPPED_CELL,), labels, alpha=alpha)}
            decisive = effects[name]
        else:
            name, cell = 'decisive-cell', protocol.decisiveCell
            effects = {key: _effect(outcomes, plus, minus, labels, alpha=alpha)
                       for key, (plus, minus) in CONTRASTS.items()}
            decisive = _effect(outcomes, (cell,), (SHIPPED_CELL,), labels, alpha=alpha)
            interaction = _interaction(outcomes, labels, protocol)
            if protocol.eta is not None:
                shown = all(interaction[m]['tost']['equivalent'] for m in ('recall', 'falsePositive'))
                h2 = {'outcome': 'supported'} if shown else {'outcome': 'inconclusive',
                                                             'reason': 'equivalence-not-shown'}
        family = _family(effects, protocol)
        recall_ok = decisive['recall']['pValue'] <= alpha
        fp_ok = decisive['falsePositive']['pairedDifferenceUpperBound'] <= protocol.fpMargin
        criterion = {'comparison': name, 'cell': cell, 'against': SHIPPED_CELL, 'recall': decisive['recall'],
                     'falsePositive': decisive['falsePositive'], 'recallSuperior': recall_ok,
                     'falsePositiveNoninferior': fp_ok, 'met': recall_ok and fp_ok}
    return {'schema': FACTORIAL_SCHEMA, 'runId': run['runId'], 'protocolSha256': run['protocolSha256'],
            'gateBBlockSha256': protocol.sha256, 'alpha': protocol.alpha, 'familyAlpha': protocol.familyAlpha,
            'fpMargin': protocol.fpMargin, 'eta': protocol.eta, 'decisiveCell': protocol.decisiveCell,
            'outcomeRule': _outcome_rule(protocol), 'analysis': protocol.analysis, 'status': status,
            'reasons': reasons, 'instrumentEvents': instrument,
            'hookArm': {'available': not silent, 'cellsWithoutContext': silent},
            'cells': {cell: _arm_summary(protocol, results[cell], run['arms'][cell], complete) for cell in CELLS},
            'effects': effects, 'family': family, 'interaction': interaction, 'h2': h2,
            'heldOutCriterion': criterion, **({'futility': futility} if with_futility else {}),
            'promotion': 'none', 'executionAuthorization': False}


# --- REQ-046 futility rule (T001 addendum of 2026-11-30) ----------------------------------------------------------

PROMPT_DIRECTORY = 'specs/091-invocation-gate/prompts'
SCREENING_REPORT = 'specs/091-invocation-gate/evidence/lever-screening.json'
FACTORIAL_REPORT = 'specs/091-invocation-gate/evidence/factorial-2x2.json'
# SC-057: the selection (T013, T019) and held-out (T014, T023, T021, T015) tasks a stop skips; the OD-12 documentation,
# T016 and T017 stay allowed.
STOPPED_TASKS = ('T013', 'T019', 'T014', 'T023', 'T021', 'T015')
FUTILITY_BLOCK = {'alpha': FUTILITY_ALPHA, 'floor': FUTILITY_FLOOR, 'heldShareLimit': FUTILITY_HELD_SHARE,
                  'cells': sorted(CELLS), 'screeningArms': list(SCREENING_LEVERS), 'screeningReport': SCREENING_REPORT}


def _screening_readings(report: Mapping | None) -> tuple[dict[str, dict | None], list[str]]:
    """Each T018 lever arm's REQ-046 reading from its report's `futility.arms`; none without a report."""
    if report is None:
        return {name: None for name in SCREENING_LEVERS}, ['screening-report-missing']
    futility = report.get('futility') if isinstance(report, Mapping) else None
    if not isinstance(report, Mapping) or report.get('schema') != SCREENING_SCHEMA or not isinstance(futility, Mapping) \
            or futility.get('alpha') != FUTILITY_ALPHA or futility.get('floor') != FUTILITY_FLOOR \
            or not isinstance(futility.get('arms'), Mapping):
        raise GateBError('The T018 report is not a lever screening report with the pinned REQ-046 alpha and floor',
                         'screening-report-invalid')
    out, reasons = {}, []
    for name in SCREENING_LEVERS:
        reading = futility['arms'].get(name)
        if reading is None:  # recorded unavailable (plan item 9) or absent: no reading
            reasons.append(f'screening:{name}:unavailable')
        else:
            _check_reading(name, reading)
        out[name] = reading
    return out, reasons


def _check_reading(name: str, reading) -> None:
    """A T018 arm reading has the `futility_reading` shape, and its bound is the exact one-sided Clopper-Pearson upper
    bound of its own calls and items at the pinned alpha."""
    def bad(why: str):
        return GateBError(f'The T018 futility reading of {name} is invalid: {why}', 'screening-report-invalid')
    if not isinstance(reading, Mapping) or not {'items', 'calls', 'upperBound', 'noReading'} <= set(reading):
        raise bad('not a REQ-046 reading')
    items, calls, bound = reading['items'], reading['calls'], reading['upperBound']
    if type(items) is not int or type(calls) is not int or not 0 <= calls <= items:
        raise bad('calls and items must be counts with calls <= items')
    if bound is None:
        if not isinstance(reading['noReading'], str) or not reading['noReading']:
            raise bad('a reading without a bound names why')
        return
    if type(bound) not in (int, float) or items == 0 \
            or not math.isclose(bound, stats.clopper_pearson_upper(calls, items, FUTILITY_ALPHA), abs_tol=1e-12):
        raise bad('its upperBound is not the exact one-sided bound of its calls and items at alpha 0.05')


def check_screening_binding(root: Path, report: Mapping) -> None:
    """A real T012 report or run reads only the report of the frozen T018 run: its run id and protocol sha256 must
    equal the T018 freeze's."""
    path = Path(root) / SCREENING_FREEZE
    if not path.is_file():
        raise GateBError(f'{SCREENING_FREEZE} does not exist: the T018 report is bound to no freeze',
                         'screening-report-unbound')
    frozen = json.loads(path.read_text('utf-8')).get('protocolSha256')
    if not isinstance(report, Mapping) or report.get('runId') != SCREENING_RUN_ID \
            or report.get('protocolSha256') != frozen:
        raise GateBError(f'The T018 report is not the report of run {SCREENING_RUN_ID} under the frozen T018 protocol',
                         'screening-report-unbound')


def futility_rule(cell_readings: Mapping[str, Mapping | None], screening_report: Mapping | None) -> dict:
    """REQ-046: the rule's outcome over each 2x2 cell (``None``: recorded unavailable, a hook cell whose context never
    appears, REQ-039) and each T018 lever arm. **stop** when every bound read is below the 0.5 floor, **continue**
    when any bound read is at or above it, **no-outcome** when nothing gives a reading (the decision returns to the
    owner). The floor and alpha are pinned (`FUTILITY_*`); the rule is not a gate (REQ-046 (d))."""
    if not isinstance(cell_readings, Mapping) or set(cell_readings) != set(CELLS):
        raise GateBError(f'The futility rule reads exactly the cells {CELLS}', 'cells-invalid')
    arms, reasons = _screening_readings(screening_report)
    reads = {**{f'cell:{c}': cell_readings[c] for c in CELLS}, **{f'screening:{a}': arms[a] for a in SCREENING_LEVERS}}
    bounds = {}
    for name, reading in reads.items():
        if reading is None:
            if name.startswith('cell:'):
                reasons.append(f'{name}:unavailable')
            continue
        if reading.get('upperBound') is None:
            reasons.append(f'{name}:{reading.get("noReading") or "no-reading"}')
            continue
        bounds[name] = reading['upperBound']
    if not bounds:
        outcome = 'no-outcome'
    elif all(bound < FUTILITY_FLOOR for bound in bounds.values()):
        outcome = 'stop'
    else:
        outcome = 'continue'
    return {'alpha': FUTILITY_ALPHA, 'floor': FUTILITY_FLOOR, 'heldShareLimit': FUTILITY_HELD_SHARE,
            'outcome': outcome, 'reads': reads, 'bounds': bounds, 'reasons': reasons,
            'skippedTasks': list(STOPPED_TASKS) if outcome == 'stop' else [],
            'note': 'a futility rule, not a gate: a bound at or above the floor supports nothing (REQ-046 (d))'}


FACTORIAL_FREEZE = f'{PROMPT_DIRECTORY}/factorial-2x2/FREEZE.json'
SCREENING_FREEZE = f'{PROMPT_DIRECTORY}/pilots/lever-screening/FREEZE.json'
SCREENING_RUN_ID = 'gate-b-lever-screening-1'  # scripts/spec091_screening_run.RUN_ID


def check_not_stopped(root: Path, task: str) -> None:
    """SC-057: refuse a selection or held-out task once `evidence/factorial-2x2.json` records a REQ-046 stop. The
    stop is binding; resuming needs a new dated owner decision and a newly preregistered design on new data.

    `lightning_runner.check_run_gate` calls this for every SPEC-091 gate. Before the T011 freeze an absent report is
    allowed (no rule reading can exist yet); once the 2x2 is frozen, an absent T012 report refuses the stopped tasks
    (`futility-unknown`)."""
    if task not in STOPPED_TASKS:
        return
    path = Path(root) / FACTORIAL_REPORT
    if not path.is_file():
        if (Path(root) / FACTORIAL_FREEZE).is_file():
            raise GateBError(f'{task} waits for the REQ-046 outcome: the 2x2 is frozen but {FACTORIAL_REPORT} does '
                             'not exist', 'futility-unknown')
        return  # before the T011 freeze no rule reading exists yet; these tasks also depend on T012 themselves
    try:
        outcome = json.loads(path.read_text('utf-8'))['futility']['outcome']
    except (ValueError, KeyError, TypeError) as exc:
        raise GateBError(f'{FACTORIAL_REPORT} records no readable REQ-046 outcome', 'futility-record-invalid') from exc
    if outcome == 'stop':
        raise GateBError(f'{task} is skipped by the REQ-046 futility stop recorded in {FACTORIAL_REPORT} (SC-057); '
                         'resuming needs a new dated owner decision and a new preregistered design on new data',
                         'futility-stop')


# --- 2x2 factorial freeze (T011, REQ-013, REQ-044, REQ-046) -------------------------------------------------------

FACTORIAL_PROTOCOL_2X2_SCHEMA = 'braid-lightning-gate-b-factorial-protocol/v0.1'
FACTORIAL_2X2_PROMPT_SET = 'spec091-factorial-2x2'  # the plan's setId


@dataclass(frozen=True)
class FactorialProtocol:
    """The frozen `factorial` block of T011: the schedule seed of the interleaved blocks, the label-frozen item set
    (under `PROMPT_DIRECTORY`, not under the pilots), each cell's lever digest and pinned build, the preregistered
    description-only fallback (`FALLBACK`, REQ-013 (f)) and the REQ-046 futility statement (`FUTILITY_BLOCK`)."""
    scheduleSeed: int
    itemSet: str
    itemVersion: int
    itemsSha256: str
    labelFreezeSha256: str
    arms: tuple
    builds: tuple
    fallback: tuple
    futility: tuple

    @classmethod
    def parse(cls, value) -> 'FactorialProtocol':
        def bad(why: str):
            return GateBError(f'Invalid factorial protocol block: {why}', 'protocol-invalid')
        if not isinstance(value, dict) or set(value) != {'schema', *cls.__dataclass_fields__} \
                or value['schema'] != FACTORIAL_PROTOCOL_2X2_SCHEMA:
            raise bad('keys or schema')
        for name, low in (('scheduleSeed', 0), ('itemVersion', 1)):
            if type(value[name]) is not int or value[name] < low:
                raise bad(f'{name} must be an integer from {low}')
        path = value['itemSet']
        if not isinstance(path, str) or not path.startswith(PROMPT_DIRECTORY + '/') \
                or path.startswith(PILOT_DIRECTORY + '/') or path == PILOT_DIRECTORY or '\\' in path \
                or any(part in ('', '.', '..') for part in path.split('/')):
            raise bad(f'itemSet is a directory under {PROMPT_DIRECTORY} and not under {PILOT_DIRECTORY}')
        for name in ('itemsSha256', 'labelFreezeSha256'):
            if not isinstance(value[name], str) or not _SHA256.fullmatch(value[name]):
                raise bad(f'{name} must be a sha256')
        for name in ('arms', 'builds'):
            table = value[name]
            if not isinstance(table, dict) or set(table) != set(CELLS) \
                    or not all(isinstance(d, str) and _ARM_DIGEST.fullmatch(d) for d in table.values()) \
                    or len(set(table.values())) != len(CELLS):
                raise bad(f'{name} maps the cells {CELLS} to distinct digests')
        if value['fallback'] != list(FALLBACK):
            raise bad(f'fallback must be the preregistered {list(FALLBACK)} (REQ-013 (f))')
        if value['futility'] != FUTILITY_BLOCK:
            raise bad(f'futility must state the pinned REQ-046 rule {FUTILITY_BLOCK}')
        return cls(scheduleSeed=value['scheduleSeed'], itemSet=path, itemVersion=value['itemVersion'],
                   itemsSha256=value['itemsSha256'], labelFreezeSha256=value['labelFreezeSha256'],
                   arms=tuple((n, value['arms'][n]) for n in CELLS),
                   builds=tuple((n, value['builds'][n]) for n in CELLS), fallback=FALLBACK,
                   futility=tuple(sorted((k, json.dumps(v)) for k, v in FUTILITY_BLOCK.items())))

    def block(self) -> dict:
        return {'schema': FACTORIAL_PROTOCOL_2X2_SCHEMA, 'scheduleSeed': self.scheduleSeed, 'itemSet': self.itemSet,
                'itemVersion': self.itemVersion, 'itemsSha256': self.itemsSha256,
                'labelFreezeSha256': self.labelFreezeSha256, 'arms': dict(self.arms), 'builds': dict(self.builds),
                'fallback': list(self.fallback), 'futility': {k: json.loads(v) for k, v in self.futility}}

    @property
    def sha256(self) -> str:
        return hashlib.sha256(json.dumps(self.block(), sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def load_factorial(root: Path, gate: runner.RunGate, run_id: str):
    """(gateB block, factorial block, gate record, label-frozen items) of a T012 run (REQ-013, REQ-035, REQ-044):
    `load_protocol` checks the gate and the gateB hash, which must name a decisive cell; the factorial block's hash
    must also appear in the frozen protocol, and its items must hold (`frozen_items`)."""
    if gate.task != FACTORIAL_TASK:
        raise GateBError(f'The 2x2 factorial is {SPECIFICATION} {FACTORIAL_TASK} only', 'out-of-scope')
    protocol, record = load_protocol(root, gate, run_id)
    if protocol.decisiveCell is None:
        raise GateBError('The 2x2 protocol names no decisive cell (REQ-044)', 'decisive-cell-missing')
    freeze = json.loads((root / gate.freeze).read_text())
    if 'factorial' not in freeze:
        raise GateBError('The protocol freeze record has no factorial block', 'protocol-not-frozen')
    block = FactorialProtocol.parse(freeze['factorial'])
    text = (root / freeze['protocolPath']).read_text(errors='replace')
    if block.sha256 not in set(_SHA256.findall(text)):
        raise GateBError(f'The frozen protocol does not carry the factorial block hash {block.sha256}',
                         'protocol-not-frozen')
    return protocol, block, record, frozen_items(root, block)


# --- gate B noise pilot (T008, REQ-012, REQ-035) ------------------------------------------------------------------

PILOT_TASK = 'T008'
PILOT_SCHEMA = 'braid-lightning-gate-b-noise-pilot/v0.1'
PILOT_PROTOCOL_SCHEMA = 'braid-lightning-gate-b-noise-pilot-protocol/v0.1'
PILOT_PROMPT_SET = 'spec091-noise-pilot'  # the plan's setId
PILOT_ITEMS = 20  # OD-23: 20 items, all recall-labelled
PILOT_DIRECTORY = 'specs/091-invocation-gate/prompts/pilots'
# OD-27 (a): the shipped build twice (the A/A pair) and the use-case-first description overlay.
PILOT_ARMS = ('shipped', 'shipped-repeat', 'overlay')
PILOT_PAIRS = {'candidate': ('overlay', 'shipped'), 'aa': ('shipped-repeat', 'shipped')}
PILOT_MIN_RESAMPLES, PILOT_MAX_RESAMPLES = 200, 100_000
_ARM_DIGEST = re.compile(r'sha256:[0-9a-f]{64}')


@dataclass(frozen=True)
class NoisePilotProtocol:
    """The frozen `noisePilot` block: the interval level, the OD-17 option, the seeded item bootstrap, the schedule seed
    of the interleaved blocks, the label-frozen item set (items file and label freeze by sha256), the OD-27 arm digests
    (`lightning_levers.Arm.digest`) and the pinned build of each arm (the `buildDigest` of its `build_arm` record)."""
    alpha: float
    outcomeRule: str
    bootstrapSeed: int
    bootstrapResamples: int
    scheduleSeed: int
    itemSet: str
    itemVersion: int
    itemsSha256: str
    labelFreezeSha256: str
    arms: tuple
    builds: tuple

    @classmethod
    def parse(cls, value) -> 'NoisePilotProtocol':
        def bad(why: str):
            return GateBError(f'Invalid noise pilot protocol block: {why}', 'protocol-invalid')
        if not isinstance(value, dict) or set(value) != {'schema', *cls.__dataclass_fields__} \
                or value['schema'] != PILOT_PROTOCOL_SCHEMA:
            raise bad('keys or schema')
        if not _level(value['alpha'], 0.5):
            raise bad('alpha must lie in (0, 0.5)')
        if value['outcomeRule'] not in OUTCOME_RULES:
            raise bad(f'outcomeRule must be one of {tuple(OUTCOME_RULES)} (OD-17)')
        for name, low, high in (('bootstrapSeed', 0, None), ('scheduleSeed', 0, None), ('itemVersion', 1, None),
                                ('bootstrapResamples', PILOT_MIN_RESAMPLES, PILOT_MAX_RESAMPLES)):
            if type(value[name]) is not int or value[name] < low or (high is not None and value[name] > high):
                raise bad(f'{name} must be an integer from {low}' + (f' to {high}' if high else ''))
        path = value['itemSet']
        if not isinstance(path, str) or not path.startswith(PILOT_DIRECTORY + '/') or '\\' in path \
                or any(part in ('', '.', '..') for part in path.split('/')):
            raise bad(f'itemSet is a directory under {PILOT_DIRECTORY}')
        for name in ('itemsSha256', 'labelFreezeSha256'):
            if not isinstance(value[name], str) or not _SHA256.fullmatch(value[name]):
                raise bad(f'{name} must be a sha256')
        arms = value['arms']
        if not isinstance(arms, dict) or set(arms) != set(PILOT_ARMS) \
                or not all(isinstance(d, str) and _ARM_DIGEST.fullmatch(d) for d in arms.values()):
            raise bad(f'arms maps {PILOT_ARMS} to lever arm digests')
        builds = value['builds']
        if not isinstance(builds, dict) or set(builds) != set(PILOT_ARMS) \
                or not all(isinstance(d, str) and _ARM_DIGEST.fullmatch(d) for d in builds.values()):
            raise bad(f'builds maps {PILOT_ARMS} to build digests')
        for name, table in (('arms', arms), ('builds', builds)):
            if not _aa_pair(table):
                raise bad(f'{name}: the A/A pair is one arm run twice and the overlay is another arm (OD-27 (a))')
        return cls(alpha=float(value['alpha']), outcomeRule=value['outcomeRule'], bootstrapSeed=value['bootstrapSeed'],
                   bootstrapResamples=value['bootstrapResamples'], scheduleSeed=value['scheduleSeed'], itemSet=path,
                   itemVersion=value['itemVersion'], itemsSha256=value['itemsSha256'],
                   labelFreezeSha256=value['labelFreezeSha256'], arms=tuple((n, arms[n]) for n in PILOT_ARMS),
                   builds=tuple((n, builds[n]) for n in PILOT_ARMS))

    def block(self) -> dict:
        return {'schema': PILOT_PROTOCOL_SCHEMA,
                **{name: (dict(getattr(self, name)) if name in ('arms', 'builds') else getattr(self, name))
                   for name in self.__dataclass_fields__}}

    @property
    def sha256(self) -> str:
        return hashlib.sha256(json.dumps(self.block(), sort_keys=True, separators=(',', ':')).encode()).hexdigest()

    @property
    def thresholds(self) -> dict[str, int]:
        return OUTCOME_RULES[self.outcomeRule]


def _aa_pair(table: Mapping[str, str]) -> bool:
    """OD-27 (a): shipped and shipped-repeat are the same arm, the overlay another one."""
    return table['shipped'] == table['shipped-repeat'] != table['overlay']


def pilot_items_sha256(items: Mapping[str, Mapping]) -> str:
    """The digest of an item mapping as `noise_pilot` scores it (id -> label, class, near-miss flag, agreement)."""
    return hashlib.sha256(json.dumps(items, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def load_pilot(root: Path, gate: runner.RunGate, run_id: str) -> tuple[NoisePilotProtocol, dict, dict[str, dict]]:
    """The frozen `noisePilot` block, the run's gate record and the pilot's label-frozen items (REQ-035, SC-037).

    `runner.check_run_gate` verifies the protocol bytes, the T007 simulation record and the owner yes line; the
    block's hash must appear in the frozen protocol; the item file must equal the block's `itemsSha256` and the label
    freeze its `labelFreezeSha256` (`spec091_build_items.verify` recomputes κ and counts from the bound files)."""
    from scripts import spec091_build_items as items_mod  # the T002 instrument; read only

    if gate.spec != SPECIFICATION or gate.task != PILOT_TASK:
        raise GateBError(f'The noise pilot is {SPECIFICATION} {PILOT_TASK} only', 'out-of-scope')
    record = runner.check_run_gate(root, gate, run_id)
    freeze = json.loads((root / gate.freeze).read_text())
    if 'noisePilot' not in freeze:
        raise GateBError('The protocol freeze record has no noisePilot block', 'protocol-not-frozen')
    block = NoisePilotProtocol.parse(freeze['noisePilot'])
    text = (root / freeze['protocolPath']).read_text(errors='replace')
    if block.sha256 not in set(_SHA256.findall(text)):
        raise GateBError(f'The frozen protocol does not carry the noisePilot block hash {block.sha256}',
                         'protocol-not-frozen')
    return block, record, frozen_items(root, block)


def frozen_items(root: Path, block) -> dict[str, dict]:
    """The label-frozen items a pilot, screening or 2x2 block binds: the item file must equal its `itemsSha256` and the
    label freeze its `labelFreezeSha256` (`spec091_build_items.verify` recomputes κ and counts from the bound files).
    Pilot and screening sets live under `PILOT_DIRECTORY`; the 2x2 set under `PROMPT_DIRECTORY`, outside it."""
    from scripts import spec091_build_items as items_mod  # the T002 instrument; read only

    set_dir = (root / block.itemSet).resolve()
    pilots = (root / PILOT_DIRECTORY).resolve()
    if isinstance(block, FactorialProtocol):
        if not set_dir.is_relative_to((root / PROMPT_DIRECTORY).resolve()) or set_dir.is_relative_to(pilots):
            raise GateBError(f'The 2x2 item set is under {PROMPT_DIRECTORY} and not under {PILOT_DIRECTORY}',
                             'protocol-invalid')
    elif not set_dir.is_relative_to(pilots):
        raise GateBError(f'The pilot item set is not under {PILOT_DIRECTORY}', 'protocol-invalid')
    items_file = set_dir / f'v{block.itemVersion}' / 'items.json'
    if not items_file.is_file() or hashlib.sha256(items_file.read_bytes()).hexdigest() != block.itemsSha256:
        raise GateBError('The pilot item file differs from its pilot freeze (SC-037)', 'pilot-items-mismatch')
    try:
        label_freeze = items_mod.verify(set_dir, block.itemVersion)
    except items_mod.ItemError as exc:
        raise GateBError(f'The pilot label freeze does not hold: {exc}', 'pilot-items-mismatch') from exc
    if label_freeze != block.labelFreezeSha256:
        raise GateBError('The pilot label freeze differs from its pilot freeze (SC-037)', 'pilot-items-mismatch')
    labels = json.loads((set_dir / f'v{block.itemVersion}' / 'labels.json').read_text('utf-8'))
    frozen = json.loads((set_dir / f'v{block.itemVersion}' / 'FREEZE.json').read_text('utf-8'))
    agreed = set(frozen['agreedOnly']['items'])
    doc = json.loads(items_file.read_text('utf-8'))
    return {i['id']: {'label': labels['adjudicated'][i['id']], 'class': i['class'], 'nearMiss': i['nearMiss'],
                      'agreed': i['id'] in agreed} for i in doc['items']}


def _within_item_correlation(arms: Iterable[Iterable[int]]) -> float | None:
    """ICC(1) of the 0/1 rollout outcomes by one-way ANOVA with items as groups, each arm centred on its own mean.

    ``arms`` holds, per arm, the calls out of `REPETITIONS` of each item; with binary values an item's within sum
    of squares is c - c^2/k. ``None`` when undefined (one item, or no variation at all)."""
    k = REPETITIONS
    ssb = ssw = dfb = dfw = 0.0
    for counts in arms:
        counts = list(counts)
        if not counts:
            continue
        grand = sum(counts) / (k * len(counts))
        ssb += sum(k * (c / k - grand) ** 2 for c in counts)
        ssw += sum(c - c * c / k for c in counts)
        dfb, dfw = dfb + len(counts) - 1, dfw + len(counts) * (k - 1)
    if dfb <= 0 or dfw <= 0:
        return None
    msb, msw = ssb / dfb, ssw / dfw
    denominator = msb + (k - 1) * msw
    return None if denominator == 0 else (msb - msw) / denominator


def _variance(values: list[float]) -> float | None:
    return statistics.variance(values) if len(values) >= 2 else None


def _two_sided(x: int, n: int, alpha: float) -> list[float]:
    return [stats.clopper_pearson_lower(x, n, alpha / 2), stats.clopper_pearson_upper(x, n, alpha / 2)]


def _pilot_estimates(ids: list[str], calls: Mapping[str, Mapping[str, int]], outcome: Mapping[str, Mapping[str, bool]]):
    """The bootstrapped estimates over ``ids`` (an item resample keeps the pairing across arms)."""
    value = {'rho': _within_item_correlation([calls[arm][i] for i in ids] for arm in PILOT_ARMS)}
    for arm in PILOT_ARMS:
        value[f'rho:{arm}'] = _within_item_correlation([[calls[arm][i] for i in ids]])
        value[f'rate:{arm}'] = sum(calls[arm][i] for i in ids) / (REPETITIONS * len(ids))
    for name, (arm, against) in PILOT_PAIRS.items():
        value[f'adv:{name}'] = statistics.fmean(int(outcome[arm][i]) - int(outcome[against][i]) for i in ids)
        value[f'var:{name}'] = _variance([int(outcome[arm][i]) - int(outcome[against][i]) for i in ids])
        value[f'meanVar:{name}'] = _variance([(calls[arm][i] - calls[against][i]) / REPETITIONS for i in ids])
    value['aaRate'] = value['rate:shipped-repeat'] - value['rate:shipped']
    return value


def _bootstrap(ids: list[str], calls, outcome, protocol: NoisePilotProtocol) -> dict[str, dict]:
    """Percentile intervals at the protocol alpha from a seeded resample of items; undefined resamples are counted."""
    rng = random.Random(protocol.bootstrapSeed)
    draws: dict[str, list[float]] = {}
    undefined: dict[str, int] = {}
    for _ in range(protocol.bootstrapResamples):
        sample = [ids[rng.randrange(len(ids))] for _ in ids]
        for key, estimate in _pilot_estimates(sample, calls, outcome).items():
            if estimate is None:
                undefined[key] = undefined.get(key, 0) + 1
            else:
                draws.setdefault(key, []).append(estimate)
    result = {}
    for key in sorted(set(draws) | set(undefined)):
        values = sorted(draws.get(key, []))
        interval = None if not values else [values[math.floor(protocol.alpha / 2 * (len(values) - 1))],
                                            values[math.ceil((1 - protocol.alpha / 2) * (len(values) - 1))]]
        result[key] = {'interval': interval, 'undefinedResamples': undefined.get(key, 0)}
    return result


def _check_pilot_items(items: Mapping[str, Mapping]) -> dict[str, dict]:
    if not isinstance(items, Mapping) or not items:
        raise GateBError('Items map an item id to its frozen label record', 'items-invalid')
    checked = {}
    for iid, item in items.items():
        if not isinstance(iid, str) or not iid or not isinstance(item, Mapping) or set(item) != ITEM_KEYS \
                or item['label'] not in RECALL_LABELS or not isinstance(item['class'], str) or not item['class'] \
                or item['nearMiss'] is not False or type(item['agreed']) is not bool:
            raise GateBError(f'Noise pilot item {iid!r} must be recall-labelled, with a class and the labellers\' '
                             'agreement (OD-23 split (i))', 'items-invalid')
        checked[iid] = dict(item)
    if len(checked) != PILOT_ITEMS:
        raise GateBError(f'The noise pilot scores {PILOT_ITEMS} items (OD-23), not {len(checked)}', 'items-invalid')
    return checked


def noise_pilot(protocol: NoisePilotProtocol, record: dict, run: dict, items: Mapping[str, Mapping],
                arms: Mapping[str, Iterable[Mapping]], *, ledger: list[dict], slots: list[runner.Slot],
                events: Iterable[str] = ()) -> dict:
    """The gate B noise pilot report (T008, REQ-012, SC-013): descriptive, never a gate.

    Per arm: item-level recall (OD-17 (d) majority call) with the exact two-sided Clopper-Pearson interval at the
    protocol alpha, the rollout-level call rate and the within-item correlation of invocation. Per pair (the
    candidate pair, overlay against shipped, and the A/A pair, shipped-repeat against shipped): the discordance with
    its exact interval and exact one-sided upper bound, the counts of items only one arm calls, the variance of the
    paired per-item difference in the item outcome (and, as the OD-17 (b) secondary, in the item mean call rate) and
    the exact McNemar p-value. Bootstrap intervals resample items with the frozen seed. `invocationRate` is the
    shipped arm's rollout call rate with its exact interval over rollouts and a clustered (item bootstrap) interval,
    as in SPEC-090 T020. `sizingInput` is SPEC-090's own sizing input (`spec090_pilot.sizing_input`, REQ-012 (b)): the
    shipped arm's correlation, the candidate discordance with its exact upper bound and the invocation rate, or a
    refusal with its reason when they cannot size a slice, and `pilot-held` or `pilot-invalidated` as SPEC-090's run
    report gives for an incomplete or drifted pilot; the cost ratio c_p/c_r is null because REQ-012 does not measure
    it, so a gate B consumer (T019) needs one from elsewhere. Recall-labelled items only (OD-23 split (i)).

    The pooled correlation centres each arm on its own mean and counts the shipped build twice (shipped and
    shipped-repeat); the paired-difference variances are sample variances (n - 1); SPEC-090 sizing derives its own
    sigma_m^2 = discordance - target^2 from the discordance.
    `items` should come from `load_pilot`, which binds the files to the pilot freeze (SC-037); the report carries the
    digest of the mapping actually scored."""
    if not isinstance(protocol, NoisePilotProtocol):
        raise GateBError('The noise pilot protocol comes from NoisePilotProtocol.parse', 'protocol-invalid')
    check_scope(run, record, PILOT_TASK)
    if run['promptSet'] != PILOT_PROMPT_SET:
        raise GateBError(f'The noise pilot runs the prompt set {PILOT_PROMPT_SET}', 'out-of-scope')
    if not isinstance(arms, Mapping) or set(arms) != set(PILOT_ARMS) or set(run['arms']) != set(PILOT_ARMS) \
            or not _aa_pair(run['arms']):
        raise GateBError(f'The noise pilot runs exactly the arms {PILOT_ARMS}, the A/A pair on one configuration '
                         'and the overlay on another (OD-27 (a))', 'arms-invalid')
    checked = _check_pilot_items(items)
    results, held, instrument = {}, [], []
    for name in PILOT_ARMS:
        per_item, arm_held, arm_events, facts, versions = _arm(checked, arms[name], protocol.thresholds)
        results[name] = {'perItem': per_item, 'facts': facts, 'versions': versions}
        held += [f'{name}:{reason}' for reason in arm_held]
        instrument += [f'{name}:{event}' for event in arm_events]
    status, reasons = _status(events, held, ledger, slots)
    ids = sorted(i for i in checked if all(results[a]['perItem'][i]['outcome'] is not None for a in PILOT_ARMS))
    calls = {a: {i: results[a]['perItem'][i]['calls'] for i in ids} for a in PILOT_ARMS}
    outcome = {a: {i: results[a]['perItem'][i]['outcome'] for i in ids} for a in PILOT_ARMS}
    point = _pilot_estimates(ids, calls, outcome) if ids else {}
    spread = _bootstrap(ids, calls, outcome, protocol) if ids else {}
    alpha, n = protocol.alpha, len(ids)

    def estimate(key: str) -> dict:
        return {'estimate': point.get(key), **spread.get(key, {'interval': None, 'undefinedResamples': 0})}

    summary = {}
    for name in PILOT_ARMS:
        hits = sum(outcome[name].values())
        summary[name] = {
            'armDigest': dict(protocol.arms)[name], 'buildDigest': dict(protocol.builds)[name],
            'configDigest': run['arms'][name],
            'recall': {'items': n, 'calls': hits, 'share': hits / n if n else None,
                       'interval': _two_sided(hits, n, alpha) if n else None},
            'rolloutCallRate': {'rate': point.get(f'rate:{name}'),
                                **spread.get(f'rate:{name}', {'interval': None, 'undefinedResamples': 0})},
            'withinItemCorrelation': estimate(f'rho:{name}'),
            'secondaryItemMeanCallRate': statistics.fmean(c / REPETITIONS for c in calls[name].values()) if n else None,
            'sessionFacts': results[name]['facts'], 'rolloutVersions': results[name]['versions']}
    pairs = {}
    for key, (arm, against) in PILOT_PAIRS.items():
        only_arm = sum(outcome[arm][i] and not outcome[against][i] for i in ids)
        only_against = sum(outcome[against][i] and not outcome[arm][i] for i in ids)
        discordant = only_arm + only_against
        pairs[key] = {'arm': arm, 'against': against, 'items': n, 'armOnly': only_arm, 'againstOnly': only_against,
                      'discordance': {'estimate': discordant / n if n else None,
                                      'interval': _two_sided(discordant, n, alpha) if n else None,
                                      'upperBound': stats.clopper_pearson_upper(discordant, n, alpha) if n else None},
                      'advantage': estimate(f'adv:{key}'),
                      'mcnemarP': stats.mcnemar_exact(only_arm, only_against),
                      'pairedDifferenceVariance': estimate(f'var:{key}'),
                      'secondaryMeanRateDifferenceVariance': estimate(f'meanVar:{key}')}
    aa = pairs['aa']
    drift = {'discordance': aa['discordance'], 'mcnemarP': aa['mcnemarP'],
             'recallDifference': aa['advantage'], 'rolloutCallRateDifference': estimate('aaRate')}
    complete = status == 'complete' and n == len(checked)
    candidate, shipped = pairs['candidate'], summary['shipped']
    shipped_calls = sum(calls['shipped'].values())
    invocation = {'value': shipped_calls / (n * REPETITIONS) if n else None, 'count': shipped_calls,
                  'of': n * REPETITIONS, 'interval': _two_sided(shipped_calls, n * REPETITIONS, alpha) if n else None,
                  'clusteredInterval': shipped['rolloutCallRate']['interval'], 'arm': 'shipped',
                  'signal': 'the rollout called analyze-work; a missing result counts as no call'}
    from scripts import spec090_pilot  # SPEC-090's sizing input, read only (REQ-012 (b))
    sizing = spec090_pilot.sizing_input({
        'rho': {'value': shipped['withinItemCorrelation']['estimate'],
                'interval': shipped['withinItemCorrelation']['interval']},
        'discordance': {'value': candidate['discordance']['estimate'], 'interval': candidate['discordance']['interval'],
                        'upper': candidate['discordance']['upperBound']},
        'invocationRate': invocation, 'costRatio': {'value': None}})
    if not complete:  # as SPEC-090 T020's run report: no size from an incomplete, held or invalidated pilot
        sizing = dict(sizing, refused=f'pilot-{status}' if status != 'complete' else 'pilot-incomplete',
                      reason=f'the run is {status}: no size from an incomplete or drifted pilot')
    return {'schema': PILOT_SCHEMA, 'specification': SPECIFICATION, 'task': PILOT_TASK, 'runId': run['runId'],
            'protocolSha256': run['protocolSha256'], 'noisePilotBlockSha256': protocol.sha256,
            'promptSet': run['promptSet'], 'items': protocol.itemSet, 'itemsSha256': protocol.itemsSha256,
            'labelFreezeSha256': protocol.labelFreezeSha256, 'scoredItemsSha256': pilot_items_sha256(checked),
            'scheduleSeed': protocol.scheduleSeed, 'alpha': alpha, 'repetitions': REPETITIONS,
            'bootstrap': {'seed': protocol.bootstrapSeed, 'resamples': protocol.bootstrapResamples,
                          'unit': 'item', 'method': 'percentile'},
            'outcomeRule': {'option': protocol.outcomeRule,
                            **{metric: RULE_NAMES[count] for metric, count in protocol.thresholds.items()}},
            'status': status, 'reasons': reasons, 'instrumentEvents': instrument, 'scoredItems': n,
            'arms': summary, 'withinItemCorrelation': estimate('rho'), 'pairs': pairs, 'aaDrift': drift,
            'invocationRate': invocation, 'sizingInput': sizing, 'descriptive': True, 'promotion': 'none',
            'executionAuthorization': False}


# --- development factorial (T009, REQ-011, REQ-035) -------------------------------------------------------------

DEV_FACTORIAL_TASK = 'T009'
FACTORIAL_SCHEMA_REPORT = 'braid-lightning-gate-b-dev-factorial/v0.1'
FACTORIAL_PROTOCOL_SCHEMA = 'braid-lightning-gate-b-dev-factorial-protocol/v0.1'
FACTORIAL_PROMPT_SET = 'spec091-dev-factorial'  # the plan's setId
FACTORIAL_ITEMS = 25  # OD-6: 25 base items in each cell, 1 repetition
# Each factor's two levels, the first being the one an effect subtracts from (effect = second - first).
FACTORIAL_LEVELS = {'name': ('absent', 'present'), 'form': ('question', 'directive'),
                    'completeness': ('absent', 'present')}


@dataclass(frozen=True)
class DevFactorialProtocol:
    """The frozen `devFactorial` block: the interval level, the schedule seed, the label-frozen item set and its cells
    file by sha256, the one arm's lever digest and pinned build, and the SPEC-090 OD-9 margin of the cross-check."""
    alpha: float
    scheduleSeed: int
    itemSet: str
    itemVersion: int
    itemsSha256: str
    labelFreezeSha256: str
    cellsSha256: str
    arm: str
    build: str
    od9Margin: float

    @classmethod
    def parse(cls, value) -> 'DevFactorialProtocol':
        def bad(why: str):
            return GateBError(f'Invalid development factorial protocol block: {why}', 'protocol-invalid')
        if not isinstance(value, dict) or set(value) != {'schema', *cls.__dataclass_fields__} \
                or value['schema'] != FACTORIAL_PROTOCOL_SCHEMA:
            raise bad('keys or schema')
        if not _level(value['alpha'], 0.5) or not _level(value['od9Margin'], 1.0):
            raise bad('alpha must lie in (0, 0.5) and od9Margin in (0, 1)')
        for name, low in (('scheduleSeed', 0), ('itemVersion', 1)):
            if type(value[name]) is not int or value[name] < low:
                raise bad(f'{name} must be an integer from {low}')
        path = value['itemSet']
        if not isinstance(path, str) or not path.startswith(PILOT_DIRECTORY + '/') or '\\' in path \
                or any(part in ('', '.', '..') for part in path.split('/')):
            raise bad(f'itemSet is a directory under {PILOT_DIRECTORY}')
        for name in ('itemsSha256', 'labelFreezeSha256', 'cellsSha256'):
            if not isinstance(value[name], str) or not _SHA256.fullmatch(value[name]):
                raise bad(f'{name} must be a sha256')
        for name in ('arm', 'build'):
            if not isinstance(value[name], str) or not _ARM_DIGEST.fullmatch(value[name]):
                raise bad(f'{name} must be a sha256: digest')
        return cls(alpha=float(value['alpha']), scheduleSeed=value['scheduleSeed'], itemSet=path,
                   itemVersion=value['itemVersion'], itemsSha256=value['itemsSha256'],
                   labelFreezeSha256=value['labelFreezeSha256'], cellsSha256=value['cellsSha256'], arm=value['arm'],
                   build=value['build'], od9Margin=float(value['od9Margin']))

    @property
    def sha256(self) -> str:
        value = {'schema': FACTORIAL_PROTOCOL_SCHEMA, **{n: getattr(self, n) for n in self.__dataclass_fields__}}
        return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def load_dev_factorial(root: Path, gate: runner.RunGate, run_id: str):
    """The frozen `devFactorial` block, the gate record and the 200 cases (REQ-035): after `runner.check_run_gate`,
    the block's hash must appear in the frozen protocol, the item file must equal `itemsSha256`, the label freeze
    must verify and equal `labelFreezeSha256`, and `cells.json` must be exactly what the factorial mode composes from
    the frozen items and factorial file (the label freeze ran its leakage and plan-order checks and bound both files)
    and equal `cellsSha256`. Each case carries its base item's adjudicated label."""
    from scripts import spec091_build_items as items_mod  # the T002/T009 instrument; read only

    if gate.spec != SPECIFICATION or gate.task != DEV_FACTORIAL_TASK:
        raise GateBError(f'The development factorial is {SPECIFICATION} {DEV_FACTORIAL_TASK} only', 'out-of-scope')
    record = runner.check_run_gate(root, gate, run_id)
    freeze = json.loads((root / gate.freeze).read_text())
    if 'devFactorial' not in freeze:
        raise GateBError('The protocol freeze record has no devFactorial block', 'protocol-not-frozen')
    block = DevFactorialProtocol.parse(freeze['devFactorial'])
    text = (root / freeze['protocolPath']).read_text(errors='replace')
    if block.sha256 not in set(_SHA256.findall(text)):
        raise GateBError(f'The frozen protocol does not carry the devFactorial block hash {block.sha256}',
                         'protocol-not-frozen')
    set_dir = (root / block.itemSet).resolve()
    if not set_dir.is_relative_to((root / PILOT_DIRECTORY).resolve()):
        raise GateBError(f'The item set is not under {PILOT_DIRECTORY}', 'protocol-invalid')
    vdir = set_dir / f'v{block.itemVersion}'
    items_file = vdir / 'items.json'
    if not items_file.is_file() or hashlib.sha256(items_file.read_bytes()).hexdigest() != block.itemsSha256:
        raise GateBError('The item file differs from the pilot freeze', 'pilot-items-mismatch')
    try:
        label_freeze = items_mod.verify(set_dir, block.itemVersion)
        cells_sha = items_mod.check_cells(set_dir, block.itemVersion, root=root, leakage=False)
    except items_mod.ItemError as exc:
        raise GateBError(f'The pilot items do not hold: {exc}', 'pilot-items-mismatch') from exc
    if label_freeze != block.labelFreezeSha256 or cells_sha != block.cellsSha256:
        raise GateBError('The label freeze or the cells file differs from the pilot freeze', 'pilot-items-mismatch')
    labels = json.loads((vdir / 'labels.json').read_text('utf-8'))['adjudicated']
    agreed = set(json.loads((vdir / 'FREEZE.json').read_text('utf-8'))['agreedOnly']['items'])
    cases = {case['id']: {'item': case['item'], 'cell': case['cell'], 'factors': case['factors'],
                          'class': case['class'], 'label': labels[case['item']], 'agreed': case['item'] in agreed}
             for case in json.loads((vdir / 'cells.json').read_text('utf-8'))['cases']}
    return block, record, cases


_CASE_KEYS = frozenset({'item', 'cell', 'factors', 'class', 'label', 'agreed'})


def _cell_of(factors: Mapping) -> str:
    """The cell name `scripts/spec091_build_items.py` gives these factor levels."""
    return f"name-{factors['name']}/{factors['form']}/completeness-{factors['completeness']}"


def _check_cases(cases) -> dict[str, dict]:
    """OD-6 split (i): 25 recall-labelled base items, each in all 8 cells with its own factors."""
    if not isinstance(cases, Mapping):
        raise GateBError('Cases map a case id to its item, cell, factors and label', 'items-invalid')
    by_cell: dict[str, set] = {}
    for cid, case in cases.items():
        if not isinstance(case, Mapping) or set(case) != _CASE_KEYS or case['label'] not in RECALL_LABELS \
                or not isinstance(case['factors'], Mapping) or set(case['factors']) != set(FACTORIAL_LEVELS) \
                or any(case['factors'][f] not in levels for f, levels in FACTORIAL_LEVELS.items()) \
                or type(case['agreed']) is not bool or not isinstance(case['class'], str) or not case['class'] \
                or case['cell'] != _cell_of(case['factors']):
            raise GateBError(f'Case {cid!r} needs an item, a class, a recall label and the cell of its three factors',
                             'items-invalid')
        by_cell.setdefault(case['cell'], set()).add(case['item'])
    items = set().union(*by_cell.values()) if by_cell else set()
    if len(by_cell) != 8 or len(items) != FACTORIAL_ITEMS or any(cell != items for cell in by_cell.values()) \
            or len(cases) != 8 * FACTORIAL_ITEMS:
        raise GateBError(f'The development factorial runs each of {FACTORIAL_ITEMS} items in all 8 cells (OD-6)',
                         'items-invalid')
    return {cid: dict(case) for cid, case in cases.items()}


def _single_rollouts(cases: dict[str, dict], rollouts: Iterable[Mapping]):
    """One scored rollout per case: (outcome per case, held reasons, instrument events). An instrument event is
    re-run once; a case without a scored rollout, or awaiting its re-run, is held."""
    item_view = {cid: {'label': c['label'], 'class': c['class'], 'nearMiss': False, 'agreed': c['agreed']}
                 for cid, c in cases.items()}
    slots: dict[str, dict[str, Mapping]] = {}
    rollouts = list(rollouts)
    for value in rollouts:
        _check_rollout(value, item_view)
        if value['repetition'] != 1:
            raise GateBError('The development factorial runs 1 repetition per case (OD-6)', 'rollout-invalid')
        kind = 'rerun' if value['rerun'] else 'original'
        if kind in slots.setdefault(value['item'], {}):
            raise GateBError(f"Two {kind} rollouts of {value['item']}", 'rollout-invalid')
        slots[value['item']][kind] = value
    outcome, held, events = {}, [], []
    for cid in sorted(cases):
        original, rerun = slots.get(cid, {}).get('original'), slots.get(cid, {}).get('rerun')
        if original is None:
            if rerun is not None:
                raise GateBError(f'{cid} has a re-run but no rollout', 'rollout-invalid')
            held.append(f'unfilled-slot:{cid}')
        elif not instrument_event(original):
            if rerun is not None:
                raise GateBError(f'{cid} was re-run without an instrument event', 'rollout-invalid')
            outcome[cid] = original['called'] is True
        else:
            events.append(cid)
            if rerun is None:
                held.append(f'instrument-rerun-pending:{cid}')
            elif instrument_event(rerun):
                events.append(f'{cid}/rerun')
                held.append(f'item-underscored:{cid}')
            else:
                outcome[cid] = rerun['called'] is True
    return (outcome, held, events, *_rollout_record(rollouts, events))


def _rate(hits: int, n: int, alpha: float) -> dict:
    return {'items': n, 'calls': hits, 'rate': hits / n if n else None,
            'interval': _two_sided(hits, n, alpha) if n else None}


def dev_factorial(protocol: DevFactorialProtocol, record: dict, run: dict, cases: Mapping[str, Mapping],
                  rollouts: Iterable[Mapping], *, ledger: list[dict], slots: list[runner.Slot],
                  events: Iterable[str] = (), gate_a_invocation: Mapping | None = None) -> dict:
    """The development factorial report (T009, REQ-011, H3): descriptive, never a gate.

    Per cell: the share of its 25 items whose one rollout called `analyze-work`, with the exact two-sided
    Clopper-Pearson interval at the protocol alpha, by label too. Per factor: the call share at each level (100
    cases each, the same 25 items four times, so the cases are not independent) and the item-level effect, each
    item's mean over its four cells at the second level minus its four cells at the first; its mean, the items it
    raises, lowers or leaves, and the exact two-sided sign test on the items it moves, all descriptive. The three factors are prompt text
    (SPEC-079 T008 diagnosis §2.2, differences 1 to 3); the pilot estimates them on fresh prompts and does not
    isolate the v3 to v4 change.

    OD-9 cross-check (SPEC-090): the name-present cells are a shipped-build invocation rate on fresh product-naming
    prompts. Given SPEC-090 T020's `invocationRate` (``gate_a_invocation``), the report sets the gate A twin
    threshold, that rate minus the frozen OD-9 margin, against two one-sided lower bounds of the name-present share at
    the protocol alpha: the exact Clopper-Pearson bound over its 100 cases, too narrow because they are 25 items four
    times, and Hoeffding's bound over the 25 items' shares, conservative; on a complete run only. It is descriptive:
    the two runs differ in laboratory (gate B adds Read, Grep, Glob and the pinned skills), prompts and repetitions,
    and it changes no threshold."""
    if not isinstance(protocol, DevFactorialProtocol):
        raise GateBError('The protocol comes from DevFactorialProtocol.parse', 'protocol-invalid')
    check_scope(run, record, DEV_FACTORIAL_TASK)
    if run['promptSet'] != FACTORIAL_PROMPT_SET:
        raise GateBError(f'The development factorial runs the prompt set {FACTORIAL_PROMPT_SET}', 'out-of-scope')
    if set(run['arms']) != {SHIPPED_ARM}:
        raise GateBError('The development factorial runs the shipped build only: its factors are prompt text',
                         'arms-invalid')
    checked = _check_cases(cases)
    outcome, held, instrument, facts, versions = _single_rollouts(checked, rollouts)
    status, reasons = _status(events, held, ledger, slots)
    alpha = protocol.alpha
    complete = status == 'complete'
    cells = {}
    for cell in sorted({c['cell'] for c in checked.values()}):
        ids = [cid for cid, c in checked.items() if c['cell'] == cell and cid in outcome]
        by_label = {label: _rate(sum(outcome[i] for i in ids if checked[i]['label'] == label),
                                 sum(checked[i]['label'] == label for i in ids), alpha) for label in RECALL_LABELS}
        cells[cell] = {**_rate(sum(outcome[i] for i in ids), len(ids), alpha), 'byLabel': by_label}
    effects = {}
    items = sorted({c['item'] for c in checked.values()})
    for factor, (first, second) in FACTORIAL_LEVELS.items():
        level = {name: [cid for cid, c in checked.items() if c['factors'][factor] == name and cid in outcome]
                 for name in (first, second)}
        effect = {}
        for item in items:
            means = []
            for name in (first, second):
                values = [outcome[cid] for cid in level[name] if checked[cid]['item'] == item]
                means.append(statistics.fmean(values) if len(values) == 4 else None)
            if None not in means:
                effect[item] = means[1] - means[0]
        up, down = sum(v > 0 for v in effect.values()), sum(v < 0 for v in effect.values())
        effects[factor] = {'levels': [first, second], 'effect': f'{second} minus {first}',
                           **{name: {'calls': sum(outcome[c] for c in level[name]), 'of': len(level[name])}
                              for name in (first, second)},
                           'meanItemEffect': statistics.fmean(effect.values()) if effect else None,
                           'items': len(effect), 'itemsUp': up, 'itemsDown': down,
                           'itemsTied': len(effect) - up - down,
                           'signTestTwoSidedP': stats.mcnemar_exact(up, down) if up + down else None}
    present = [cid for cid, c in checked.items() if c['factors']['name'] == 'present' and cid in outcome]
    hits = sum(outcome[c] for c in present)
    item_means = [statistics.fmean(values) for values in
                  ([outcome[c] for c in present if checked[c]['item'] == item] for item in items) if len(values) == 4]
    name_present = {
        'calls': hits, 'of': len(present), 'rate': hits / len(present) if present else None,
        'lowerBound': stats.clopper_pearson_lower(hits, len(present), alpha) if present else None,
        'items': len(item_means),
        # items are the independent units: Hoeffding's one-sided bound on the mean of their name-present shares
        'itemLevelLowerBound': max(0.0, statistics.fmean(item_means)
                                   - math.sqrt(math.log(1 / alpha) / (2 * len(item_means)))) if item_means else None}
    check = {'margin': protocol.od9Margin, 'namePresent': name_present, 'gateAInvocationRate': None,
             'gateAThreshold': None, 'difference': None, 'lowerBoundAtOrAboveThreshold': None,
             'reason': 'SPEC-090 T020 has not reported its invocation rate', 'descriptive': True}
    if gate_a_invocation is not None:
        if not isinstance(gate_a_invocation, Mapping) or 'value' not in gate_a_invocation:
            raise GateBError('The SPEC-090 T020 invocation rate is its invocationRate record', 'gate-a-invalid')
        rate = gate_a_invocation['value']
        if rate is not None and (type(rate) not in (int, float) or not 0 <= rate <= 1):
            raise GateBError('The SPEC-090 T020 invocation rate is a share in [0, 1]', 'gate-a-invalid')
        if rate is not None:
            threshold = rate - protocol.od9Margin
            check.update(gateAInvocationRate=dict(gate_a_invocation), gateAThreshold=threshold, reason=None)
            if not complete:
                check['reason'] = f'the run is {status}: no comparison from an incomplete or drifted run'
            else:
                check.update(difference=name_present['rate'] - rate, lowerBoundAtOrAboveThreshold={
                    'independentCases': name_present['lowerBound'] >= threshold,
                    'itemLevel': name_present['itemLevelLowerBound'] >= threshold})
    return {'schema': FACTORIAL_SCHEMA_REPORT, 'specification': SPECIFICATION, 'task': DEV_FACTORIAL_TASK,
            'runId': run['runId'], 'protocolSha256': run['protocolSha256'], 'devFactorialBlockSha256': protocol.sha256,
            'promptSet': run['promptSet'], 'items': protocol.itemSet, 'itemsSha256': protocol.itemsSha256,
            'labelFreezeSha256': protocol.labelFreezeSha256, 'cellsSha256': protocol.cellsSha256,
            'arm': {'armDigest': protocol.arm, 'buildDigest': protocol.build, 'configDigest': run['arms'][SHIPPED_ARM]},
            'alpha': alpha, 'repetitions': 1, 'scheduleSeed': protocol.scheduleSeed, 'status': status,
            'reasons': reasons, 'instrumentEvents': instrument, 'scoredCases': len(outcome), 'complete': complete,
            'scoredCasesSha256': pilot_items_sha256(checked), 'sessionFacts': facts, 'rolloutVersions': versions,
            'cells': cells, 'effects': effects, 'od9CrossCheck': check, 'descriptive': True, 'promotion': 'none',
            'executionAuthorization': False}


# --- lever screening freeze (T018, REQ-033, REQ-035) --------------------------------------------------------------

SCREENING_PROTOCOL_SCHEMA = 'braid-lightning-gate-b-screening-protocol/v0.1'
SCREENING_PROMPT_SET = 'spec091-lever-screening'  # the plan's setId


@dataclass(frozen=True)
class ScreeningProtocol:
    """The frozen `screening` block: the schedule seed of the interleaved blocks, the label-frozen item set (items file
    and label freeze by sha256), each arm's lever digest (`lightning_levers.Arm.digest`) and pinned build (the
    `buildDigest` of its `build_arm` record). Levels, margin and outcome rule come from the `gateB` block."""
    scheduleSeed: int
    itemSet: str
    itemVersion: int
    itemsSha256: str
    labelFreezeSha256: str
    arms: tuple
    builds: tuple

    @classmethod
    def parse(cls, value) -> 'ScreeningProtocol':
        def bad(why: str):
            return GateBError(f'Invalid screening protocol block: {why}', 'protocol-invalid')
        if not isinstance(value, dict) or set(value) != {'schema', *cls.__dataclass_fields__} \
                or value['schema'] != SCREENING_PROTOCOL_SCHEMA:
            raise bad('keys or schema')
        for name, low in (('scheduleSeed', 0), ('itemVersion', 1)):
            if type(value[name]) is not int or value[name] < low:
                raise bad(f'{name} must be an integer from {low}')
        path = value['itemSet']
        if not isinstance(path, str) or not path.startswith(PILOT_DIRECTORY + '/') or '\\' in path \
                or any(part in ('', '.', '..') for part in path.split('/')):
            raise bad(f'itemSet is a directory under {PILOT_DIRECTORY}')
        for name in ('itemsSha256', 'labelFreezeSha256'):
            if not isinstance(value[name], str) or not _SHA256.fullmatch(value[name]):
                raise bad(f'{name} must be a sha256')
        for name in ('arms', 'builds'):
            table = value[name]
            if not isinstance(table, dict) or set(table) != set(SCREENING_ARMS) \
                    or not all(isinstance(d, str) and _ARM_DIGEST.fullmatch(d) for d in table.values()) \
                    or len(set(table.values())) != len(SCREENING_ARMS):
                raise bad(f'{name} maps {SCREENING_ARMS} to distinct digests (REQ-006: one lever per arm)')
        return cls(scheduleSeed=value['scheduleSeed'], itemSet=path, itemVersion=value['itemVersion'],
                   itemsSha256=value['itemsSha256'], labelFreezeSha256=value['labelFreezeSha256'],
                   arms=tuple((n, value['arms'][n]) for n in SCREENING_ARMS),
                   builds=tuple((n, value['builds'][n]) for n in SCREENING_ARMS))

    def block(self) -> dict:
        return {'schema': SCREENING_PROTOCOL_SCHEMA,
                **{name: (dict(getattr(self, name)) if name in ('arms', 'builds') else getattr(self, name))
                   for name in self.__dataclass_fields__}}

    @property
    def sha256(self) -> str:
        return hashlib.sha256(json.dumps(self.block(), sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def load_screening(root: Path, gate: runner.RunGate, run_id: str):
    """(gateB block, screening block, gate record, label-frozen items) of a T018 run (REQ-033, REQ-035):
    `load_protocol` checks the gate (protocol bytes, T007 record, owner yes line) and the gateB hash; the screening
    block's hash must also appear in the frozen protocol, and its items must hold (`frozen_items`)."""
    if gate.task != SCREENING_TASK:
        raise GateBError(f'The lever screening is {SPECIFICATION} {SCREENING_TASK} only', 'out-of-scope')
    protocol, record = load_protocol(root, gate, run_id)
    freeze = json.loads((root / gate.freeze).read_text())
    if 'screening' not in freeze:
        raise GateBError('The protocol freeze record has no screening block', 'protocol-not-frozen')
    block = ScreeningProtocol.parse(freeze['screening'])
    text = (root / freeze['protocolPath']).read_text(errors='replace')
    if block.sha256 not in set(_SHA256.findall(text)):
        raise GateBError(f'The frozen protocol does not carry the screening block hash {block.sha256}',
                         'protocol-not-frozen')
    return protocol, block, record, frozen_items(root, block)
