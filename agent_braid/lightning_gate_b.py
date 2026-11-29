# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-091 gate B analysis (T010: REQ-001, REQ-013, REQ-017, REQ-026, REQ-034, REQ-037, REQ-039).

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
    return per_item, held, events, facts, versions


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
    return {'schema': SCREENING_SCHEMA, 'runId': run['runId'], 'protocolSha256': run['protocolSha256'],
            'gateBBlockSha256': protocol.sha256, 'familyAlpha': protocol.familyAlpha, 'fpMargin': protocol.fpMargin,
            'outcomeRule': _outcome_rule(protocol), 'analysis': protocol.analysis, 'status': status,
            'reasons': reasons, 'instrumentEvents': instrument,
            'arms': {name: _arm_summary(protocol, results[name], run['arms'][name], complete) for name in arms},
            'levers': levers, 'family': family, 'promotion': 'none', 'executionAuthorization': False}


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
              events: Iterable[str] = ()) -> dict:
    """The 2x2 report of T012: both metrics per cell, the two main effects with Holm over their recall tests and
    false-positive noninferiority per effect, the interaction with TOST and H2, and the REQ-014 criterion on the
    decisive cell against the shipped-build cell, or on the description-only comparison when the hook arm is
    unavailable (REQ-013 f, g; SC-049)."""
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
            'heldOutCriterion': criterion, 'promotion': 'none', 'executionAuthorization': False}
