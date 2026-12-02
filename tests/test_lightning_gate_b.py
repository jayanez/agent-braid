# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-091 T010: gate B analysis (REQ-001, REQ-013, REQ-017, REQ-026, REQ-034, REQ-037, REQ-039).

No host, no rollout: rollouts are given as the per-rollout session facts the gate B laboratory records.
"""
import math
from pathlib import Path
import statistics
import tempfile
import unittest

from agent_braid import lightning_gate_b as gate_b
from agent_braid import lightning_stats as stats
from tests.test_lightning_runner import RunGateFixture

ROOT = Path(__file__).resolve().parents[1]
RUN_ID = 'gate-b-run-1'
NORMAL = statistics.NormalDist()
DIGEST = 'd' * 64
# The T001 values (OD-3 (ii), OD-9, OD-17 (d), OD-18 at OD-7 = 156, OD-19), as the frozen protocol would give them.
BLOCK = {'schema': gate_b.PROTOCOL_SCHEMA, 'alpha': 0.05, 'rMin': 0.6, 'fMax': 0.10, 'familyAlpha': 0.05,
         'fpMargin': 0.10, 'eta': None, 'decisiveCell': 'use-case-first/present', 'outcomeRule': 'd',
         'analysis': 'exact-mcnemar'}
CLOSE = {'hold': [{'event': 'close', 'action': 'hold'}], 'invalidate': [{'event': 'close', 'action': 'invalidate'}],
         'spent': [{'event': 'spent', 'reason': 'invalidated'}],
         'cleared': [{'event': 'close', 'action': 'hold'}, {'event': 'rebaseline'}]}


def protocol(**override):
    return gate_b.GateBProtocol.parse({**BLOCK, **override})


def run_record(task='T015', protocol_sha='a' * 64, **override):
    value = {'specification': 'SPEC-091', 'task': task, 'runId': RUN_ID, 'protocolSha256': protocol_sha,
             'promptSet': 'spec091-gate-b'}
    if task == 'T015':
        value.update(arm='decisive-cell', configDigest=DIGEST)
    elif task == 'T012':
        value['arms'] = {cell: DIGEST for cell in gate_b.CELLS}
    else:
        value['arms'] = {'shipped': DIGEST, 'alwaysLoad': 'e' * 64, 'serverInstructions': 'f' * 64}
    return {**value, **override}


def record_of(run):
    return {key: run[key] for key in ('specification', 'task', 'runId', 'protocolSha256')}


def items(necessary=0, beneficial=0, unnecessary=0, near=0, disagree=()):
    """Item ids n*, b*, u* and near-misses m*, each with its frozen label, a class and whether both labellers agreed."""
    value = {}
    for prefix, label, count, near_miss in (('n', 'tool-necessary', necessary, False),
                                            ('b', 'tool-beneficial', beneficial, False),
                                            ('u', 'tool-unnecessary', unnecessary, False),
                                            ('m', 'tool-unnecessary', near, True)):
        for i in range(count):
            iid = f'{prefix}{i:03d}'
            value[iid] = {'label': label, 'class': f'c{i % 2}', 'nearMiss': near_miss, 'agreed': iid not in disagree}
    return value


def rollout(item, repetition, called, *, rerun=False, tool=True, skill=True, hook=False, notice=False,
            invoked=None):
    return {'item': item, 'repetition': repetition, 'rerun': rerun, 'called': called,
            'skillInvoked': bool(called) if invoked is None else invoked, 'listing': {'skill': skill, 'tool': tool},
            'hookContext': hook, 'safetyNotice': notice, 'hostCliVersion': '2.1.0', 'model': 'model', 'pluginVersion': '0.1.0-alpha.8',
            'serverModel': 'model-20261101'}


def rollouts(item_set, calls=None, *, hook=False, skip=()):
    """Three rollouts per item; the first ``calls[item]`` call analyze-work (default 0); (item, rep) in ``skip``
    stay unfilled."""
    calls = calls or {}
    return [rollout(iid, rep, rep <= calls.get(iid, 0), hook=hook)
            for iid in sorted(item_set) for rep in (1, 2, 3) if (iid, rep) not in skip]


def verdict_run(item_set, values, *, proto=None, events=(), ledger=(), run=None):
    run = run or run_record()
    return gate_b.analyse(proto or protocol(), record_of(run), run, item_set, values, ledger=list(ledger),
                          slots=[], events=events)


def code_of(test, function, *args, **kwargs):
    with test.assertRaises(gate_b.GateBError) as caught:
        function(*args, **kwargs)
    return caught.exception.code


def keys(value):
    if isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from keys(item)
    elif isinstance(value, list):
        for item in value:
            yield from keys(item)


def factorial(item_set, cell_calls, *, hook_seen=True, proto=None, events=(), run=None):
    """A 2×2 run: ``cell_calls`` maps a cell to its per-item call counts; hook-present cells show the hook context
    unless ``hook_seen`` is false."""
    run = run or run_record('T012')
    cells = {cell: rollouts(item_set, cell_calls.get(cell, {}), hook=hook_seen and cell.endswith('/present'))
             for cell in gate_b.CELLS}
    return gate_b.factorial(proto or protocol(), record_of(run), run, item_set, cells, ledger=[], slots=[],
                            events=events)


class GateBTests(unittest.TestCase):
    def test_two_metrics(self):  # SC-001, OD-17 (d)
        item_set = items(necessary=6, beneficial=4, unnecessary=7, near=3)
        recall_calls = [3, 3, 2, 2, 1, 1, 0, 0, 3, 2]
        calls = dict(zip(sorted(i for i in item_set if i[0] in 'nb'), recall_calls))
        calls.update({'u002': 1, 'm001': 2})
        report = verdict_run(item_set, rollouts(item_set, calls))
        recall, fp = report['recall'], report['falsePositive']
        self.assertEqual((recall['items'], recall['calls']), (10, 6))  # majority call: not 17 of 30 rollouts
        self.assertEqual((fp['items'], fp['calls']), (10, 2))  # any call: a 1-of-3 call counts
        self.assertEqual(recall['lowerBound'], stats.clopper_pearson_lower(6, 10, 0.05))
        self.assertEqual(fp['upperBound'], stats.clopper_pearson_upper(2, 10, 0.05))
        self.assertEqual(report['outcomeRule'], {'recall': 'majority', 'falsePositive': 'any', 'option': 'd'})
        self.assertFalse(any('rollout' in key.lower() and 'bound' in key.lower() for key in keys(report)))
        self.assertEqual(report['sessionFacts']['calls'], sum(recall_calls) + 3)  # a count, never a bound
        # OD-17 (b), secondary: the item mean call rate, which never enters the verdict
        self.assertAlmostEqual(recall['secondaryItemMeanCallRate'], sum(recall_calls) / 30)
        self.assertNotIn('secondaryItemMeanCallRate', report['verdictInputs'])

    def test_missing_result_counts_as_non_call_and_is_reported(self):
        item_set = items(necessary=1, unnecessary=1)
        values = rollouts(item_set, {'n000': 1})
        values[1]['called'] = None  # n000 repetition 2: a missing result
        values[2]['called'] = True
        report = verdict_run(item_set, values)
        self.assertEqual(report['perItem']['n000']['calls'], 2)
        self.assertEqual(report['perItem']['n000']['missingResults'], 1)
        self.assertTrue(report['perItem']['n000']['outcome'])
        self.assertEqual(report['sessionFacts']['missingResults'], 1)
        values[2]['called'] = False
        self.assertFalse(verdict_run(item_set, values)['perItem']['n000']['outcome'])

    def test_report_fields(self):  # SC-018
        item_set = items(necessary=4, beneficial=4, unnecessary=6, near=2, disagree=('n000', 'm000'))
        report = verdict_run(item_set, rollouts(item_set, {'n000': 3, 'n001': 2, 'b000': 3, 'm000': 1}))
        for field in ('schema', 'runId', 'protocolSha256', 'gateBBlockSha256', 'arm', 'configDigest', 'alpha', 'rMin',
                      'fMax', 'repetitions', 'outcomeRule', 'recall', 'falsePositive', 'sessionFacts',
                      'rolloutVersions', 'instrumentEvents', 'verdictInputs', 'conditions', 'verdict', 'reasons',
                      'perItem', 'promotion', 'executionAuthorization'):
            self.assertIn(field, report)
        recall, fp = report['recall'], report['falsePositive']
        self.assertEqual(set(recall['byLabel']), {'tool-necessary', 'tool-beneficial'})
        self.assertEqual(recall['byLabel']['tool-necessary']['calls'], 2)
        self.assertEqual(set(recall['byClass']), {'c0', 'c1'})
        self.assertEqual((fp['nearMiss']['items'], fp['nearMiss']['calls']), (2, 1))  # separately (REQ-017)
        self.assertEqual((fp['otherUnnecessary']['items'], fp['otherUnnecessary']['calls']), (6, 0))
        self.assertEqual(recall['agreedOnly']['items'], 7)  # n000 disagreed
        self.assertEqual(fp['agreedOnly']['items'], 7)  # m000 disagreed
        self.assertEqual(recall['agreedOnly']['calls'], 2)
        for field in ('rollouts', 'calls', 'skillInvoked', 'hookContext', 'safetyNotice', 'skillListed',
                      'toolListed', 'missingResults'):
            self.assertIn(field, report['sessionFacts'])
        self.assertEqual(len(report['rolloutVersions']), 16 * 3)
        self.assertEqual(report['rolloutVersions'][0], {'item': 'b000', 'repetition': 1, 'rerun': False,
                                                        'hostCliVersion': '2.1.0', 'model': 'model',
                                                        'pluginVersion': '0.1.0-alpha.8',
                                                        'serverModel': 'model-20261101'})
        self.assertEqual((report['arm'], report['configDigest']), ('decisive-cell', DIGEST))
        self.assertEqual((report['promotion'], report['executionAuthorization']), ('none', False))

    def test_no_combined_score(self):  # SC-027
        item_set = items(necessary=4, unnecessary=4)
        report = verdict_run(item_set, rollouts(item_set, {'n000': 3}))
        for key in keys(report):
            lowered = key.lower()
            self.assertFalse(('recall' in lowered and ('false' in lowered or 'fp' in lowered))
                             or any(word in lowered.replace('scored', '') for word in (
                                 'f1', 'score', 'youden', 'balanced', 'combined', 'accuracy', 'auc')), key)
        self.assertEqual(gate_b.VERDICT_INPUTS, ('recallLowerBound', 'falsePositiveUpperBound'))
        self.assertEqual(set(report['conditions']), set(gate_b.VERDICT_INPUTS))
        run = run_record('T018')
        arms = {name: rollouts(item_set, {'n000': 3} if name != 'shipped' else {}) for name in run['arms']}
        others = [gate_b.screening(protocol(), record_of(run), run, item_set, arms, ledger=[], slots=[]),
                  factorial(item_set, {'use-case-first/present': {'n000': 3, 'n001': 3}}, proto=protocol(eta=0.2))]
        for other in others:
            for key in keys(other):
                lowered = key.lower().replace('scored', '')
                self.assertFalse(('recall' in lowered and ('false' in lowered or 'fp' in lowered))
                                 or any(word in lowered for word in ('f1', 'score', 'youden', 'balanced',
                                                                     'combined', 'accuracy', 'auc')), key)

    def test_conjunctive_verdict(self):  # SC-035
        recall_items = {f'n{i:03d}': 3 for i in range(60)}
        missed = items(necessary=60, unnecessary=20)
        report = verdict_run(missed, rollouts(missed, recall_items))
        self.assertTrue(report['conditions']['recallLowerBound'])  # 0.05^(1/60) = 0.951 >= R_min
        self.assertFalse(report['conditions']['falsePositiveUpperBound'])  # 1 - 0.05^(1/20) = 0.139 > F_max
        self.assertEqual((report['verdict'], report['reasons']), ('missed', ['falsePositiveUpperBound']))
        met = items(necessary=60, unnecessary=60)
        self.assertEqual(verdict_run(met, rollouts(met, recall_items))['verdict'], 'met')  # 0.0487 <= 0.10
        weak = verdict_run(met, rollouts(met, {f'n{i:03d}': 3 for i in range(36)}))  # 36/60: lower bound < 0.6
        self.assertEqual((weak['verdict'], weak['reasons']), ('missed', ['recallLowerBound']))
        # R_min and F_max come from the frozen protocol, never from a constant
        self.assertEqual(verdict_run(missed, rollouts(missed, recall_items), proto=protocol(fMax=0.20))['verdict'],
                         'met')
        self.assertEqual(verdict_run(met, rollouts(met, recall_items), proto=protocol(rMin=0.96))['verdict'], 'missed')

    def test_verdict_precedence(self):  # SC-036
        item_set = items(necessary=60, unnecessary=60)
        values = rollouts(item_set, {f'n{i:03d}': 3 for i in range(60)})
        values[0]['listing']['tool'] = False  # n000#1: an instrument event awaiting its re-run
        first = verdict_run(item_set, values, events=['canary-hit'])
        self.assertEqual((first['verdict'], first['reasons']), ('invalidated', ['canary-hit']))
        second = verdict_run(item_set, values)
        self.assertEqual((second['verdict'], second['reasons']), ('held', ['instrument-rerun-pending:n000#1']))
        self.assertIsNone(second['recall'])  # no bound is reported over an item still awaiting its re-run
        values.append(rollout('n000', 1, True, rerun=True))
        self.assertEqual(verdict_run(item_set, values)['verdict'], 'met')

    def test_unfilled_slot_and_drift_are_held_or_invalidated(self):  # REQ-034 (b, c), SPEC-090 REQ-038
        item_set = items(necessary=60, unnecessary=60)
        calls = {f'n{i:03d}': 3 for i in range(60)}
        held = verdict_run(item_set, rollouts(item_set, calls, skip={('u010', 2)}))
        self.assertEqual((held['verdict'], held['reasons']), ('held', ['unfilled-slot:u010#2']))
        self.assertEqual(verdict_run(item_set, rollouts(item_set, calls), ledger=CLOSE['hold'])['verdict'], 'held')
        self.assertEqual(verdict_run(item_set, rollouts(item_set, calls), ledger=CLOSE['cleared'])['verdict'], 'met')
        for name in ('invalidate', 'spent'):
            report = verdict_run(item_set, rollouts(item_set, calls, skip={('u010', 2)}), ledger=CLOSE[name])
            self.assertEqual((report['verdict'], report['reasons']), ('invalidated', ['drift-invalidated']))
        self.assertEqual(code_of(self, verdict_run, item_set, rollouts(item_set, calls), events=['quota']),
                         'event-unknown')

    def test_listing_absence_is_instrument(self):  # SC-041, REQ-039
        item_set = items(necessary=1, unnecessary=1)
        values = rollouts(item_set, {'n000': 2})
        values[0]['listing']['tool'] = False  # n000#1 called nothing visible: not a non-call
        values[0]['called'] = False
        values.append(rollout('n000', 1, False, rerun=True))
        report = verdict_run(item_set, values)
        self.assertEqual(report['instrumentEvents'], ['n000#1'])
        self.assertEqual(report['perItem']['n000']['scored'], 3)
        self.assertEqual(report['perItem']['n000']['calls'], 1)  # repetition 2 only: the re-run did not call
        values[-1]['called'] = True
        self.assertTrue(verdict_run(item_set, values)['perItem']['n000']['outcome'])
        values[3]['listing']['skill'] = False  # a missing skill is an instrument event too (u000#1)
        self.assertEqual(verdict_run(item_set, values)['reasons'], ['instrument-rerun-pending:u000#1'])

    def test_twice_instrument_item_is_held(self):  # REQ-039: fewer than 3 scored rollouts gives held
        item_set = items(necessary=1, unnecessary=1)
        values = rollouts(item_set, {'n000': 3})
        values[0]['listing']['tool'] = False
        values.append(rollout('n000', 1, True, rerun=True, tool=False))
        report = verdict_run(item_set, values)
        self.assertEqual(report['instrumentEvents'], ['n000#1', 'n000#1/rerun'])
        self.assertEqual((report['verdict'], report['reasons']), ('held', ['item-underscored:n000']))
        self.assertEqual(report['perItem']['n000']['scored'], 2)
        self.assertIsNone(report['perItem']['n000']['outcome'])

    def test_malformed_rollouts_refused(self):
        item_set = items(necessary=1, unnecessary=1)
        base = rollouts(item_set)
        cases = {
            'duplicate': base + [rollout('n000', 1, False)],
            'rerun-without-event': base + [rollout('n000', 1, True, rerun=True)],
            'rerun-without-original': base[1:] + [rollout('n000', 1, True, rerun=True)],
            'unknown-item': base + [rollout('x999', 1, False)],
            'repetition-4': base + [rollout('n000', 4, False)],
            'called-string': [{**base[0], 'called': 'yes'}] + base[1:],
            'listing-shape': [{**base[0], 'listing': {'tool': True}}] + base[1:],
            'extra-key': [{**base[0], 'transcript': 'x'}] + base[1:],
            'null-host-version': [{**base[0], 'hostCliVersion': None}] + base[1:],
            'empty-plugin-version': [{**base[0], 'pluginVersion': ''}] + base[1:],
            'no-model': [{k: v for k, v in base[0].items() if k != 'model'}] + base[1:],
        }
        for name, values in cases.items():
            with self.subTest(name):
                self.assertEqual(code_of(self, verdict_run, item_set, values), 'rollout-invalid')

    def test_items_refused(self):
        for name, item_set in {'no-recall': items(unnecessary=2), 'no-unnecessary': items(necessary=2),
                               'near-miss-recall': {**items(necessary=1, unnecessary=1),
                                                    'n000': {'label': 'tool-necessary', 'class': 'c', 'nearMiss': True,
                                                             'agreed': True}},
                               'bad-label': {**items(necessary=1, unnecessary=1),
                                             'z': {'label': 'maybe', 'class': 'c', 'nearMiss': False, 'agreed': True}}
                               }.items():
            with self.subTest(name):
                self.assertIn(code_of(self, verdict_run, item_set, rollouts(item_set)), ('items-invalid', 'metric-empty'))

    def test_holm_levers(self):  # SC-039, REQ-037
        family = gate_b.lever_family({'a': {'recallPValue': 0.01, 'falsePositiveUpperBound': 0.05},
                                      'b': {'recallPValue': 0.04, 'falsePositiveUpperBound': 0.15}},
                                     family_alpha=0.05, margin=0.10)
        self.assertEqual([family[n]['recallSuperior'] for n in 'ab'], [True, True])
        self.assertEqual([family[n]['accepted'] for n in 'ab'], [True, False])
        self.assertEqual([family[n]['holmAdjustedPValue'] for n in 'ab'], [0.02, 0.04])
        # Holm, not the unadjusted test: 0.03 and 0.04 are each below 0.05, but neither survives the adjustment
        tight = gate_b.lever_family({'a': {'recallPValue': 0.03, 'falsePositiveUpperBound': 0.0},
                                     'b': {'recallPValue': 0.04, 'falsePositiveUpperBound': 0.0}},
                                    family_alpha=0.05, margin=0.10)
        self.assertEqual([tight[n]['accepted'] for n in 'ab'], [False, False])
        boundary = gate_b.lever_family({'a': {'recallPValue': 0.01, 'falsePositiveUpperBound': 0.10}},
                                       family_alpha=0.05, margin=0.10)
        self.assertTrue(boundary['a']['falsePositiveNoninferior'])  # at the margin is noninferior

    def test_screening_compares_each_lever_with_shipped(self):  # REQ-033, REQ-037 on run data (T018)
        item_set = items(necessary=30, unnecessary=60)
        lever = {f'n{i:03d}': 3 for i in range(15)}
        run = run_record('T018')
        arms = {'shipped': rollouts(item_set), 'alwaysLoad': rollouts(item_set, lever),
                'serverInstructions': rollouts(item_set, {**lever, 'u000': 1, 'u001': 1, 'u002': 1, 'u003': 1})}
        report = gate_b.screening(protocol(), record_of(run), run, item_set, arms, ledger=[], slots=[])
        always, server = report['levers']['alwaysLoad'], report['levers']['serverInstructions']
        self.assertEqual((always['recall']['armOnly'], always['recall']['baseOnly']), (15, 0))
        self.assertEqual(always['recall']['pValue'], stats.sign_test(15, 0))
        self.assertEqual(server['falsePositive']['armOnly'], 4)
        self.assertEqual(server['falsePositive']['pairedDifferenceUpperBound'],
                         stats.clopper_pearson_upper(4, 60, 0.05))  # unadjusted, at the OD-19 alpha
        self.assertEqual([report['family'][n]['accepted'] for n in ('alwaysLoad', 'serverInstructions')],
                         [True, False])  # 4 of 60: upper bound 0.146 > 0.10
        self.assertEqual(report['status'], 'complete')
        # the Holm family is the preregistered pair (REQ-033): dropping or adding an arm changes m and is refused
        for drop, extra in (('serverInstructions', None), ('shipped', None), (None, 'dummy')):
            changed = {k: v for k, v in arms.items() if k != drop}
            changed_run = dict(run, arms={k: v for k, v in run['arms'].items() if k != drop})
            if extra:
                changed[extra] = rollouts(item_set)
                changed_run['arms'][extra] = DIGEST
            with self.subTest(drop=drop, extra=extra):
                self.assertEqual(code_of(self, gate_b.screening, protocol(), record_of(changed_run), changed_run,
                                         item_set, changed, ledger=[], slots=[]), 'arms-invalid')

    def test_screening_reports_each_lever_arm_req046_bound(self):  # REQ-046 input (T001 addendum 2026-11-30)
        item_set = items(necessary=30, beneficial=30, unnecessary=60)
        lever = {f'n{i:03d}': 3 for i in range(20)}
        run = run_record('T018')
        arms = {'shipped': rollouts(item_set), 'alwaysLoad': rollouts(item_set, lever),
                'serverInstructions': rollouts(item_set)}
        report = gate_b.screening(protocol(), record_of(run), run, item_set, arms, ledger=[], slots=[])
        futility = report['futility']
        self.assertEqual((futility['alpha'], futility['floor']), (0.05, 0.5))
        self.assertEqual(set(futility['arms']), {'alwaysLoad', 'serverInstructions'})  # lever arms only
        always = futility['arms']['alwaysLoad']
        self.assertEqual((always['items'], always['calls']), (60, 20))
        self.assertEqual(always['upperBound'], stats.clopper_pearson_upper(20, 60, 0.05))  # one-sided, unadjusted
        self.assertTrue(always['belowFloor'])
        # an arm with every recall item called is far above the floor
        all_called = {i: 3 for i, item in item_set.items() if item['label'] in gate_b.RECALL_LABELS}
        report = gate_b.screening(protocol(), record_of(run), run, item_set,
                                  dict(arms, serverInstructions=rollouts(item_set, all_called)), ledger=[], slots=[])
        self.assertFalse(report['futility']['arms']['serverInstructions']['belowFloor'])

    def test_futility_reading_counting_rules(self):  # REQ-046 counting: held share and invalidation
        def per_item(scored, held):
            out = {f'n{i}': {'label': 'tool-necessary', 'outcome': False} for i in range(scored)}
            out.update({f'h{i}': {'label': 'tool-necessary', 'outcome': None} for i in range(held)})
            out['u'] = {'label': 'tool-unnecessary', 'outcome': True}  # never read by the rule
            return out
        self.assertIsNotNone(gate_b.futility_reading(per_item(54, 6))['upperBound'])  # 10 % held: still a reading
        reading = gate_b.futility_reading(per_item(53, 7))
        self.assertEqual((reading['noReading'], reading['upperBound']), ('held-share', None))
        self.assertEqual(gate_b.futility_reading(per_item(60, 0), invalidated=True)['noReading'], 'invalidated')
        self.assertEqual(gate_b.futility_reading(per_item(60, 0))['items'], 60)

    def test_screening_block_parse(self):  # REQ-033, REQ-035: three distinct arms and builds, items by sha256
        good = {'schema': gate_b.SCREENING_PROTOCOL_SCHEMA, 'scheduleSeed': 91018,
                'itemSet': f'{gate_b.PILOT_DIRECTORY}/lever-screening', 'itemVersion': 1, 'itemsSha256': 'a' * 64,
                'labelFreezeSha256': 'b' * 64,
                'arms': {n: f'sha256:{c * 64}' for n, c in zip(gate_b.SCREENING_ARMS, '123')},
                'builds': {n: f'sha256:{c * 64}' for n, c in zip(gate_b.SCREENING_ARMS, '456')}}
        block = gate_b.ScreeningProtocol.parse(good)
        self.assertEqual(block.block(), good)
        for bad in ({'itemSet': 'specs/elsewhere'}, {'itemVersion': 0},
                    {'arms': dict(good['arms'], alwaysLoad=good['arms']['shipped'])},
                    {'builds': {k: v for k, v in good['builds'].items() if k != 'serverInstructions'}},
                    {'extra': 1}):
            with self.subTest(bad=bad):
                self.assertEqual(code_of(self, gate_b.ScreeningProtocol.parse, {**good, **bad}), 'protocol-invalid')

    def test_factorial_main_effects_and_decisive_cell(self):  # REQ-013 (b, d), REQ-044, OD-9
        item_set = items(necessary=20, unnecessary=60)
        helped = {f'n{i:03d}': 3 for i in range(12)}
        report = factorial(item_set, {'use-case-first/absent': helped, 'use-case-first/present': helped})
        effects = report['effects']
        self.assertEqual(effects['description']['recall']['armOnly'], 12)
        self.assertEqual(effects['description']['recall']['pValue'], stats.sign_test(12, 0))
        self.assertEqual(effects['hook']['recall']['pValue'], 1.0)  # no item differs
        self.assertEqual(report['family']['description']['recallSuperior'], True)
        self.assertEqual(report['family']['hook']['recallSuperior'], False)
        self.assertEqual(set(report['family']), {'description', 'hook'})  # Holm over the two recall main effects
        self.assertTrue(report['family']['description']['accepted'])
        self.assertEqual(set(report['cells']), set(gate_b.CELLS))
        self.assertEqual(report['cells']['use-case-first/present']['recall']['calls'], 12)
        criterion = report['heldOutCriterion']
        self.assertEqual((criterion['comparison'], criterion['cell']), ('decisive-cell', 'use-case-first/present'))
        self.assertTrue(criterion['met'])
        fp_heavy = {**helped, **{f'u{i:03d}': 1 for i in range(8)}}
        report = factorial(item_set, {'use-case-first/absent': helped, 'use-case-first/present': fp_heavy})
        self.assertFalse(report['heldOutCriterion']['met'])  # 8 of 60 extra calls: above the 0.10 margin
        # the criterion is the decisive cell against the shipped cell, not a main effect
        absent_only = factorial(item_set, {'use-case-first/absent': helped})
        self.assertTrue(absent_only['family']['description']['accepted'])
        self.assertEqual(absent_only['heldOutCriterion']['recall']['armOnly'], 0)
        self.assertFalse(absent_only['heldOutCriterion']['met'])
        named = factorial(item_set, {'use-case-first/absent': helped}, proto=protocol(decisiveCell='use-case-first/absent'))
        self.assertTrue(named['heldOutCriterion']['met'])
        self.assertEqual(code_of(self, factorial, item_set, {}, proto=protocol(decisiveCell=None)),
                         'decisive-cell-missing')

    def test_interaction_tost_and_h2(self):  # REQ-013 (e), OD-18
        item_set = items(necessary=200, unnecessary=200)
        # +1 interaction on 20 items of each metric, -1 on 20 more, 0 on the rest: mean 0 with spread
        up = {f'{p}{i:03d}': 3 for p in 'nu' for i in range(20)}
        down = {f'{p}{i:03d}': 3 for p in 'nu' for i in range(20, 40)}
        additive = {'use-case-first/present': up, 'use-case-first/absent': down}
        declared = factorial(item_set, additive)  # eta null: OD-7 = 156 is below the OD-18 size
        self.assertEqual(declared['h2'], {'outcome': 'inconclusive', 'reason': 'declared-before-run'})
        self.assertIsNone(declared['interaction']['recall']['tost'])
        self.assertEqual(declared['interaction']['recall']['estimate'], 0.0)  # reported descriptively
        supported = factorial(item_set, additive, proto=protocol(eta=0.20))
        self.assertTrue(supported['interaction']['recall']['tost']['equivalent'])
        self.assertTrue(supported['interaction']['falsePositive']['tost']['equivalent'])
        self.assertEqual(supported['h2']['outcome'], 'supported')
        synergy = factorial(item_set, {'use-case-first/present': {f'n{i:03d}': 3 for i in range(100)}},
                            proto=protocol(eta=0.20))
        self.assertAlmostEqual(synergy['interaction']['recall']['estimate'], 0.5)
        self.assertEqual(synergy['interaction']['falsePositive']['tost']['reason'], 'no-spread')
        self.assertFalse(synergy['interaction']['recall']['tost']['equivalent'])
        self.assertEqual(synergy['h2'], {'outcome': 'inconclusive', 'reason': 'equivalence-not-shown'})

    def test_tost_is_two_one_sided_t_tests(self):
        self.assertAlmostEqual(gate_b.t_cdf(2.228, 10), 0.975, places=3)  # Student t table values
        self.assertAlmostEqual(gate_b.t_cdf(-1.812, 10), 0.05, places=3)
        self.assertAlmostEqual(gate_b.t_cdf(2.0, 100000), NORMAL.cdf(2.0), places=4)
        self.assertEqual(gate_b.t_cdf(0.0, 5), 0.5)
        values = [0.0, 1.0, -1.0, 0.0] * 50
        result = gate_b.tost(values, eta=0.20, alpha=0.05)
        se = result['standardError']
        self.assertAlmostEqual(se, statistics.stdev(values) / math.sqrt(len(values)))
        self.assertAlmostEqual(result['pLower'], 1 - gate_b.t_cdf(0.20 / se, 199))
        self.assertAlmostEqual(result['pUpper'], gate_b.t_cdf(-0.20 / se, 199))
        self.assertTrue(result['equivalent'])
        self.assertFalse(gate_b.tost([v + 0.19 for v in values], eta=0.20, alpha=0.05)['equivalent'])
        # no spread, or one item, cannot estimate the standard error: equivalence is not shown
        for values in ([0.1] * 5, [0.0], [0.0] * 400):
            with self.subTest(values=len(values)):
                result = gate_b.tost(values, eta=0.20, alpha=0.05)
                self.assertEqual((result['equivalent'], result['reason']), (False, 'no-spread'))
        # a small sample is judged on the t distribution, not the normal one
        small = [0.0, 0.3, -0.3, 0.1, -0.1]
        result = gate_b.tost(small, eta=0.30, alpha=0.05)
        z = (statistics.fmean(small) + 0.30) / result['standardError']
        self.assertGreater(result['pLower'], 1 - NORMAL.cdf(z))

    def test_each_alpha_is_used_where_the_protocol_says(self):  # OD-3 alpha vs OD-19 family alpha
        proto = protocol(alpha=0.10, familyAlpha=0.20, eta=0.20)
        item_set = items(necessary=10, unnecessary=60)
        report = verdict_run(item_set, rollouts(item_set, {'n000': 3, 'n001': 3}), proto=proto)
        self.assertEqual(report['recall']['lowerBound'], stats.clopper_pearson_lower(2, 10, 0.10))
        self.assertEqual(report['falsePositive']['upperBound'], stats.clopper_pearson_upper(0, 60, 0.10))
        run = run_record('T018')
        arms = {'shipped': rollouts(item_set), 'alwaysLoad': rollouts(item_set, {'u000': 1}),
                'serverInstructions': rollouts(item_set)}
        screened = gate_b.screening(proto, record_of(run), run, item_set, arms, ledger=[], slots=[])
        self.assertEqual(screened['levers']['alwaysLoad']['falsePositive']['pairedDifferenceUpperBound'],
                         stats.clopper_pearson_upper(1, 60, 0.20))
        four = {f'n{i:03d}': 3 for i in range(4)}  # 4 discordant items: p = 1/16 = 0.0625
        cells = {'use-case-first/present': four, 'use-case-first/absent': {f'n{i:03d}': 3 for i in range(5)}}
        loose = factorial(item_set, cells, proto=protocol(familyAlpha=0.10, eta=0.20))  # alpha stays 0.05
        self.assertTrue(loose['heldOutCriterion']['recallSuperior'])  # 0.0625 <= the family alpha 0.10
        self.assertFalse(factorial(item_set, cells)['heldOutCriterion']['recallSuperior'])  # > 0.05
        self.assertEqual(loose['interaction']['recall']['tost']['alpha'], 0.05)  # TOST at the OD-3 alpha
        self.assertEqual(loose['effects']['description']['falsePositive']['pairedDifferenceUpperBound'],
                         stats.clopper_pearson_upper(0, 60, 0.10))

    def test_hook_unavailable_fallback(self):  # SC-049, REQ-013 (f, g), REQ-039
        item_set = items(necessary=20, unnecessary=60)
        helped = {f'n{i:03d}': 3 for i in range(12)}
        report = factorial(item_set, {'use-case-first/absent': helped}, hook_seen=False, proto=protocol(eta=0.20))
        self.assertEqual(report['hookArm'], {'available': False, 'cellsWithoutContext': ['current/present',
                                                                                      'use-case-first/present']})
        self.assertEqual(set(report['effects']), {'description-only'})
        self.assertEqual(set(report['family']), {'description-only'})
        self.assertEqual(report['effects']['description-only']['recall']['armOnly'], 12)
        criterion = report['heldOutCriterion']
        self.assertEqual((criterion['comparison'], criterion['cell']), ('description-only', 'use-case-first/absent'))
        self.assertTrue(criterion['met'])
        self.assertIsNone(report['interaction'])
        self.assertEqual(report['h2'], {'outcome': 'inconclusive', 'reason': 'hook-unavailable'})
        # one hook-present cell showing the context is not enough: the other arm is still unavailable
        cells = {cell: rollouts(item_set, helped if cell.startswith('use') else {}, hook=cell == 'current/present')
                 for cell in gate_b.CELLS}
        run = run_record('T012')
        partial = gate_b.factorial(protocol(), record_of(run), run, item_set, cells, ledger=[], slots=[])
        self.assertEqual(partial['hookArm']['cellsWithoutContext'], ['use-case-first/present'])
        self.assertEqual(partial['heldOutCriterion']['comparison'], 'description-only')

    def test_factorial_held_and_invalidated(self):
        item_set = items(necessary=4, unnecessary=4)
        invalid = factorial(item_set, {}, events=['canary-hit'])
        self.assertEqual((invalid['status'], invalid['reasons']), ('invalidated', ['canary-hit']))
        run = run_record('T012')
        cells = {cell: rollouts(item_set, skip={('n000', 1)} if cell == 'current/absent' else ()) for cell in gate_b.CELLS}
        held = gate_b.factorial(protocol(), record_of(run), run, item_set, cells, ledger=[], slots=[])
        self.assertEqual((held['status'], held['reasons']), ('held', ['current/absent:unfilled-slot:n000#1']))
        self.assertIsNone(held['effects'])
        self.assertIsNone(held['heldOutCriterion'])
        del cells['current/absent']
        self.assertEqual(code_of(self, gate_b.factorial, protocol(), record_of(run), run, item_set, cells, ledger=[],
                                 slots=[]), 'cells-invalid')


class ProtocolTests(unittest.TestCase):
    def test_parse_refuses_bad_blocks(self):
        self.assertEqual(protocol().alpha, 0.05)
        for override in ({'schema': 'x'}, {'alpha': 0.5}, {'alpha': True}, {'rMin': 0}, {'fMax': 1.0},
                         {'familyAlpha': 0}, {'fpMargin': -0.1}, {'eta': 0}, {'eta': '0.2'},
                         {'decisiveCell': 'current/absent'}, {'decisiveCell': 'x'}, {'outcomeRule': 'a'},
                         {'analysis': 'mixed-model'}, {'extra': 1}):
            with self.subTest(override):
                self.assertEqual(code_of(self, protocol, **override), 'protocol-invalid')
        missing = dict(BLOCK)
        del missing['eta']
        self.assertEqual(code_of(self, gate_b.GateBProtocol.parse, missing), 'protocol-invalid')
        self.assertNotEqual(protocol().sha256, protocol(fMax=0.2).sha256)

    def test_load_protocol(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = RunGateFixture(Path(tmp), 'SPEC-091', ('T007',))
            sha = protocol().sha256
            fx.write_protocol([r['sha256'] for r in fx.records] + [sha])
            fx.write_freeze(gateB=BLOCK)
            fx.yes(fx.line(task='T015', run_id=RUN_ID))
            loaded, record = gate_b.load_protocol(fx.root, fx.gate('T015'), RUN_ID)
            self.assertEqual(loaded, protocol())
            gate_b.check_scope(run_record(protocol_sha=record['protocolSha256']), record, 'T015')
            fx.write_freeze(gateB={**BLOCK, 'fMax': 0.2})  # an edited block no longer matches the frozen hash
            self.assertEqual(code_of(self, gate_b.load_protocol, fx.root, fx.gate('T015'), RUN_ID),
                             'protocol-not-frozen')
            fx.write_freeze()
            self.assertEqual(code_of(self, gate_b.load_protocol, fx.root, fx.gate('T015'), RUN_ID),
                             'protocol-not-frozen')
            self.assertEqual(code_of(self, gate_b.load_protocol, fx.root, fx.gate('T008'), RUN_ID), 'out-of-scope')

    def test_scope(self):
        run = run_record()
        record = record_of(run)
        gate_b.check_scope(run, record, 'T015')
        for bad in ({'specification': 'SPEC-090'}, {'task': 'T012'}, {'promptSet': 'v4-test'},
                    {'promptSet': 'held-out'}, {'configDigest': 'x'}, {'arm': ''}):
            with self.subTest(bad):
                self.assertEqual(code_of(self, gate_b.check_scope, {**run, **bad}, record, 'T015'), 'out-of-scope')
        self.assertEqual(code_of(self, gate_b.check_scope, run, {**record, 'runId': 'other'}, 'T015'), 'out-of-scope')
        self.assertEqual(code_of(self, verdict_run, items(necessary=1, unnecessary=1), [],
                                 run=run_record('T012')), 'out-of-scope')


if __name__ == '__main__':
    unittest.main()
